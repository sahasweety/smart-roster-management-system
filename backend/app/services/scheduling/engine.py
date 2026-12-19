from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import logging
import time as time_mod
from typing import Optional

from fastapi import HTTPException, status
from ortools.sat.python import cp_model
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    CoverageRequirement,
    Employee,
    EmployeeBrandProcessAssignment,
    PreferredWeeklyOff,
    RosterAssignment,
    RosterEmployeeDay,
    RosterPeriod,
    SchedulingConflict,
    ShiftDefinition,
)
from app.services.roster_validation import (
    check_employee_day_availability,
    intervals_overlap,
    is_brand_process_open,
    shift_time_window,
    validate_roster_period,
)

logger = logging.getLogger("rosterflow.scheduling")


@dataclass(frozen=True)
class SolverConfig:
    time_limit_seconds: float = 15.0
    weight_preferred_off: int = 10
    weight_primary_assignment: int = 25
    weight_workload_fairness: int = 5
    random_seed: int = 42


@dataclass
class GenerationResult:
    roster_period: RosterPeriod
    solver_status: str
    used_fallback: bool
    execution_time_ms: float
    total_assignments: int
    mandatory_conflicts: int
    warning_conflicts: int


def _deterministic_fallback_assign(
    db: Session,
    period: RosterPeriod,
    employees: list[Employee],
    eligibilities: list[EmployeeBrandProcessAssignment],
    shifts: list[ShiftDefinition],
    reqs: list[CoverageRequirement],
    dates: list[date],
    preserved_keys: set[tuple[int, int, int, date]],
) -> None:
    """
    Deterministic multi-shift greedy fallback when CP-SAT returns INFEASIBLE or UNKNOWN.
    Respects eligibility, availability, shift-time overlaps (incl. overnight), capacity,
    and mandatory weekly rest. Never assumed valid on its own.
    """
    elig_by_bp: dict[tuple[int, int], list[EmployeeBrandProcessAssignment]] = {}
    for el in eligibilities:
        elig_by_bp.setdefault((el.brand_id, el.process_id), []).append(el)

    emp_map = {e.id: e for e in employees}
    work_counts: dict[int, int] = {e.id: 0 for e in employees}
    emp_work_dates: dict[int, set[date]] = {e.id: set() for e in employees}

    # Pre-populate with any preserved assignments
    existing_rows = (
        db.query(RosterAssignment)
        .filter(RosterAssignment.roster_period_id == period.id)
        .all()
    )
    for row in existing_rows:
        emp_work_dates.setdefault(row.employee_id, set()).add(row.date)
        work_counts[row.employee_id] = work_counts.get(row.employee_id, 0) + 1

    shift_map = {s.id: s for s in shifts}

    for d in dates:
        for req in reqs:
            if req.min_daily_staff <= 0 or not is_brand_process_open(db, req.brand_id, req.process_id, d):
                continue
            base_candidates = sorted(
                elig_by_bp.get((req.brand_id, req.process_id), []),
                key=lambda x: (not x.is_primary, x.employee_id),
            )
            # Stagger rest days across eligible employees when spare staff exist
            stagger_rest_day = {
                cand.employee_id: idx % 7 for idx, cand in enumerate(base_candidates)
            }
            def _cand_sort_key(cand: EmployeeBrandProcessAssignment) -> tuple:
                is_stagger_rest = (
                    len(base_candidates) > req.min_daily_staff
                    and d.weekday() == stagger_rest_day[cand.employee_id]
                )
                worked_6 = sum(
                    1
                    for k in range(1, 7)
                    if (d - timedelta(days=k)) in emp_work_dates.get(cand.employee_id, set())
                )
                return (
                    is_stagger_rest,
                    worked_6,
                    not cand.is_primary,
                    work_counts.get(cand.employee_id, 0),
                    cand.employee_id,
                )

            candidates = sorted(base_candidates, key=_cand_sort_key)
            assigned_today = 0
            for cand in candidates:
                if assigned_today >= req.min_daily_staff:
                    break
                emp = emp_map.get(cand.employee_id)
                if not emp:
                    continue
                avail, _ = check_employee_day_availability(db, emp.id, d)
                if not avail:
                    continue
                if (emp.id, req.brand_id, req.process_id, d) in preserved_keys:
                    assigned_today += 1
                    continue

                # Check mandatory weekly rest in any 7-day window ending on d
                rest_req = max(1, emp.mandatory_rest_days_per_week)
                worked_last_6 = sum(
                    1
                    for k in range(1, 7)
                    if (d - timedelta(days=k)) in emp_work_dates.get(emp.id, set())
                )
                if d not in emp_work_dates.get(emp.id, set()) and worked_last_6 >= 7 - rest_req:
                    continue

                # Check daily capacity across all shifts
                day_assigns = (
                    db.query(RosterAssignment)
                    .filter(
                        RosterAssignment.roster_period_id == period.id,
                        RosterAssignment.employee_id == emp.id,
                        RosterAssignment.date == d,
                    )
                    .all()
                )
                if len(day_assigns) >= emp.max_processes_per_shift:
                    continue

                # Pick first compatible non-overlapping shift
                adj_assigns = (
                    db.query(RosterAssignment)
                    .filter(
                        RosterAssignment.roster_period_id == period.id,
                        RosterAssignment.employee_id == emp.id,
                        RosterAssignment.date >= d - timedelta(days=1),
                        RosterAssignment.date <= d + timedelta(days=1),
                    )
                    .all()
                )
                chosen_shift: Optional[ShiftDefinition] = None
                for s in shifts:
                    same_s_count = sum(1 for a in day_assigns if a.shift_definition_id == s.id)
                    if same_s_count >= min(emp.max_processes_per_shift, s.max_concurrent_processes):
                        continue
                    s_start, s_end = shift_time_window(d, s)
                    overlaps = False
                    for a in adj_assigns:
                        if a.date == d and a.shift_definition_id == s.id:
                            continue
                        as_def = shift_map.get(a.shift_definition_id)
                        if not as_def:
                            continue
                        a_start, a_end = shift_time_window(a.date, as_def)
                        if intervals_overlap(s_start, s_end, a_start, a_end):
                            overlaps = True
                            break
                    if not overlaps:
                        chosen_shift = s
                        break

                if chosen_shift is None:
                    continue

                db.add(
                    RosterAssignment(
                        roster_period_id=period.id,
                        employee_id=emp.id,
                        brand_id=req.brand_id,
                        process_id=req.process_id,
                        shift_definition_id=chosen_shift.id,
                        date=d,
                        is_manual_override=False,
                    )
                )
                db.flush()
                emp_work_dates.setdefault(emp.id, set()).add(d)
                work_counts[emp.id] = work_counts.get(emp.id, 0) + 1
                assigned_today += 1
    db.flush()


def generate_monthly_roster(
    db: Session,
    month: int,
    year: int,
    config: SolverConfig = SolverConfig(),
    existing_period: Optional[RosterPeriod] = None,
    preserved_override_dates: Optional[set[date]] = None,
) -> GenerationResult:
    """
    Generate a monthly roster using Google OR-Tools CP-SAT with deterministic fallback.
    """
    t0 = time_mod.perf_counter()
    num_days = monthrange(year, month)[1]
    dates = [date(year, month, d) for d in range(1, num_days + 1)]

    if existing_period is None:
        max_ver = (
            db.query(func.max(RosterPeriod.version))
            .filter(RosterPeriod.month == month, RosterPeriod.year == year)
            .scalar()
            or 0
        )
        period = RosterPeriod(
            month=month,
            year=year,
            version=max_ver + 1,
            status="draft",
            is_current_published=False,
            generated_at=datetime.now(timezone.utc),
        )
        db.add(period)
        db.flush()
    else:
        period = existing_period
        period.generated_at = datetime.now(timezone.utc)

    employees = db.query(Employee).filter(Employee.employment_status == "active").order_by(Employee.id).all()
    eligibilities = db.query(EmployeeBrandProcessAssignment).order_by(EmployeeBrandProcessAssignment.id).all()
    shifts = db.query(ShiftDefinition).order_by(ShiftDefinition.id).all()
    reqs = db.query(CoverageRequirement).all()
    pref_offs = {p.employee_id: p.day_of_week for p in db.query(PreferredWeeklyOff).all()}

    if not shifts or not employees:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot generate roster without active employees and shift definitions.",
        )

    preserved_keys: set[tuple[int, int, int, date]] = set()
    if existing_period is not None:
        existing_rows = (
            db.query(RosterAssignment)
            .filter(RosterAssignment.roster_period_id == period.id)
            .all()
        )
        for row in existing_rows:
            preserved_keys.add((row.employee_id, row.brand_id, row.process_id, row.date))

    model = cp_model.CpModel()
    # x[(e_id, b_id, p_id, s_id, d_idx)] in {0, 1}
    x: dict[tuple[int, int, int, int, int], cp_model.IntVar] = {}
    work_day: dict[tuple[int, int], cp_model.IntVar] = {}

    for e in employees:
        for d_idx, d in enumerate(dates):
            avail, _ = check_employee_day_availability(db, e.id, d)
            w_var = model.NewBoolVar(f"w_{e.id}_{d_idx}")
            if not avail:
                model.Add(w_var == 0)
            work_day[(e.id, d_idx)] = w_var

    for el in eligibilities:
        for d_idx, d in enumerate(dates):
            if not is_brand_process_open(db, el.brand_id, el.process_id, d):
                continue
            avail, _ = check_employee_day_availability(db, el.employee_id, d)
            if not avail:
                continue
            for s in shifts:
                var = model.NewBoolVar(f"x_{el.employee_id}_{el.brand_id}_{el.process_id}_{s.id}_{d_idx}")
                x[(el.employee_id, el.brand_id, el.process_id, s.id, d_idx)] = var
                model.Add(var <= work_day[(el.employee_id, d_idx)])

    # Hard Constraint 1 (with penalized slack for genuinely impossible days):
    # Unique-employee coverage per open (brand, process, date).
    # Massive penalty (-10000) ensures mandatory coverage is never sacrificed for preferences,
    # while preventing 1 unavoidable leave on a single-resource brand from making the
    # entire 36-employee CP-SAT model INFEASIBLE.
    shortfall_vars: list[cp_model.IntVar] = []
    for req in reqs:
        if req.min_daily_staff <= 0:
            continue
        for d_idx, d in enumerate(dates):
            if not is_brand_process_open(db, req.brand_id, req.process_id, d):
                continue
            emp_bp_vars = []
            for e in employees:
                s_vars = [
                    var
                    for (eid, bid, pid, sid, di), var in x.items()
                    if eid == e.id and bid == req.brand_id and pid == req.process_id and di == d_idx
                ]
                if s_vars:
                    eb_var = model.NewBoolVar(f"eb_{e.id}_{req.brand_id}_{req.process_id}_{d_idx}")
                    model.AddMaxEquality(eb_var, s_vars)
                    emp_bp_vars.append(eb_var)
            sf_var = model.NewIntVar(0, req.min_daily_staff, f"sf_{req.brand_id}_{req.process_id}_{d_idx}")
            shortfall_vars.append(sf_var)
            if emp_bp_vars:
                model.Add(sum(emp_bp_vars) + sf_var >= req.min_daily_staff)
            else:
                model.Add(sf_var == req.min_daily_staff)

    # Hard Constraint 2: Daily capacity across all shifts & per-shift capacity
    shift_active: dict[tuple[int, int, int], cp_model.IntVar] = {}
    for e in employees:
        for d_idx in range(len(dates)):
            day_vars = [
                var
                for (eid, bid, pid, sid, di), var in x.items()
                if eid == e.id and di == d_idx
            ]
            if day_vars:
                model.Add(sum(day_vars) <= e.max_processes_per_shift)
                model.Add(work_day[(e.id, d_idx)] <= sum(day_vars))
            else:
                model.Add(work_day[(e.id, d_idx)] == 0)
            for s in shifts:
                s_vars = [
                    var
                    for (eid, bid, pid, sid, di), var in x.items()
                    if eid == e.id and sid == s.id and di == d_idx
                ]
                if s_vars:
                    cap = min(e.max_processes_per_shift, s.max_concurrent_processes)
                    model.Add(sum(s_vars) <= cap)
                    sa_var = model.NewBoolVar(f"sa_{e.id}_{s.id}_{d_idx}")
                    model.AddMaxEquality(sa_var, s_vars)
                    shift_active[(e.id, s.id, d_idx)] = sa_var

    # Hard Constraint 2b: Prevent time-overlapping shifts (same-day & adjacent-date overnight)
    ref_d = date(2026, 1, 1)
    same_day_overlaps: list[tuple[int, int]] = []
    next_day_overlaps: list[tuple[int, int]] = []
    for i, s1 in enumerate(shifts):
        w1_start, w1_end = shift_time_window(ref_d, s1)
        for s2 in shifts[i + 1 :]:
            w2_start, w2_end = shift_time_window(ref_d, s2)
            if intervals_overlap(w1_start, w1_end, w2_start, w2_end):
                same_day_overlaps.append((s1.id, s2.id))
        for s2 in shifts:
            w2_next_start, w2_next_end = shift_time_window(ref_d + timedelta(days=1), s2)
            if intervals_overlap(w1_start, w1_end, w2_next_start, w2_next_end):
                next_day_overlaps.append((s1.id, s2.id))

    for e in employees:
        for d_idx in range(len(dates)):
            for s1_id, s2_id in same_day_overlaps:
                v1 = shift_active.get((e.id, s1_id, d_idx))
                v2 = shift_active.get((e.id, s2_id, d_idx))
                if v1 is not None and v2 is not None:
                    model.Add(v1 + v2 <= 1)
            if d_idx + 1 < len(dates):
                for s1_id, s2_id in next_day_overlaps:
                    v1 = shift_active.get((e.id, s1_id, d_idx))
                    v2 = shift_active.get((e.id, s2_id, d_idx + 1))
                    if v1 is not None and v2 is not None:
                        model.Add(v1 + v2 <= 1)

    # Hard Constraint 3: Mandatory weekly rest (at least 1 rest day in every 7-day window)
    for e in employees:
        rest_req = max(1, e.mandatory_rest_days_per_week)
        for start_idx in range(max(0, len(dates) - 6)):
            window = [work_day[(e.id, i)] for i in range(start_idx, min(len(dates), start_idx + 7))]
            model.Add(sum(window) <= len(window) - rest_req)

    # Stage 1: Minimize total coverage shortfall
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = config.time_limit_seconds
    solver.parameters.random_seed = config.random_seed
    solver.parameters.num_search_workers = 1  # Deterministic repeatability

    stage1_ok = True
    if shortfall_vars:
        model.Minimize(sum(shortfall_vars))
        s1_code = solver.Solve(model)
        if s1_code == cp_model.OPTIMAL:
            min_shortfall = int(round(solver.ObjectiveValue()))
            model.Add(sum(shortfall_vars) == min_shortfall)
        else:
            stage1_ok = False
            status_code = s1_code
            status_name = solver.StatusName(s1_code)

    # Stage 2: Optimize secondary soft preferences & fairness subject to proven min shortfall
    if stage1_ok:
        soft_terms = []
        for (eid, bid, pid, sid, d_idx), var in x.items():
            is_prim = any(
                el.employee_id == eid and el.brand_id == bid and el.process_id == pid and el.is_primary
                for el in eligibilities
            )
            if is_prim:
                soft_terms.append(config.weight_primary_assignment * var)
            if pref_offs.get(eid) == dates[d_idx].weekday():
                soft_terms.append(-config.weight_preferred_off * var)

        if employees:
            emp_loads = []
            for e in employees:
                load_var = model.NewIntVar(0, len(dates), f"load_{e.id}")
                model.Add(load_var == sum(work_day[(e.id, d_idx)] for d_idx in range(len(dates))))
                emp_loads.append(load_var)
            max_load = model.NewIntVar(0, len(dates), "max_load")
            min_load = model.NewIntVar(0, len(dates), "min_load")
            model.AddMaxEquality(max_load, emp_loads)
            model.AddMinEquality(min_load, emp_loads)
            soft_terms.append(-config.weight_workload_fairness * (max_load - min_load))

        if soft_terms:
            model.Maximize(sum(soft_terms))

        status_code = solver.Solve(model)
        status_name = solver.StatusName(status_code)

    used_fallback = False

    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for (eid, bid, pid, sid, d_idx), var in x.items():
            if solver.Value(var) == 1:
                d = dates[d_idx]
                if (eid, bid, pid, d) in preserved_keys:
                    continue
                db.add(
                    RosterAssignment(
                        roster_period_id=period.id,
                        employee_id=eid,
                        brand_id=bid,
                        process_id=pid,
                        shift_definition_id=sid,
                        date=d,
                        is_manual_override=False,
                    )
                )
        db.flush()
    else:
        used_fallback = True
        _deterministic_fallback_assign(
            db, period, employees, eligibilities, shifts, reqs, dates, preserved_keys
        )

    conflicts = validate_roster_period(db, period.id)
    mandatory_count = sum(1 for c in conflicts if c.is_mandatory_violation)
    warning_count = sum(1 for c in conflicts if not c.is_mandatory_violation)

    period.status = "validated" if (not used_fallback and mandatory_count == 0) else "draft"
    db.commit()
    db.refresh(period)

    elapsed_ms = round((time_mod.perf_counter() - t0) * 1000, 2)
    total_assign = db.query(RosterAssignment).filter(RosterAssignment.roster_period_id == period.id).count()

    logger.info(
        "Roster generation completed: period=%s-%s v%s status=%s fallback=%s time_ms=%.2f mandatory_conflicts=%d",
        year, month, period.version, status_name, used_fallback, elapsed_ms, mandatory_count,
    )

    return GenerationResult(
        roster_period=period,
        solver_status=status_name,
        used_fallback=used_fallback,
        execution_time_ms=elapsed_ms,
        total_assignments=total_assign,
        mandatory_conflicts=mandatory_count,
        warning_conflicts=warning_count,
    )


def regenerate_affected_roster(
    db: Session,
    roster_period_id: int,
    affected_dates: list[date],
    preserve_manual_overrides: bool = True,
) -> GenerationResult:
    """
    Selectively regenerate affected dates while preserving unaffected manual overrides,
    then revalidate the entire roster period.
    """
    period = db.query(RosterPeriod).filter(RosterPeriod.id == roster_period_id).first()
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roster period not found")

    q = db.query(RosterAssignment).filter(
        RosterAssignment.roster_period_id == roster_period_id,
        RosterAssignment.date.in_(affected_dates),
    )
    if preserve_manual_overrides:
        q = q.filter(RosterAssignment.is_manual_override.is_(False))
    q.delete(synchronize_session=False)
    db.flush()

    return generate_monthly_roster(
        db=db,
        month=period.month,
        year=period.year,
        existing_period=period,
        preserved_override_dates=None if preserve_manual_overrides else set(),
    )


def publish_roster_period(db: Session, roster_period_id: int) -> RosterPeriod:
    """
    Validate and publish a roster period.
    Blocks publishing if any mandatory conflict exists, and archives prior published version.
    """
    period = db.query(RosterPeriod).filter(RosterPeriod.id == roster_period_id).first()
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roster period not found")

    conflicts = validate_roster_period(db, roster_period_id)
    mandatory = [c for c in conflicts if c.is_mandatory_violation]
    if mandatory:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Cannot publish roster: {len(mandatory)} mandatory conflict(s) remain.",
        )

    # Archive previous published version for this month/year
    db.query(RosterPeriod).filter(
        RosterPeriod.month == period.month,
        RosterPeriod.year == period.year,
        RosterPeriod.is_current_published.is_(True),
    ).update({"status": "archived", "is_current_published": False})

    period.status = "published"
    period.is_current_published = True
    period.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(period)
    return period
