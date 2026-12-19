from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    CompOff,
    CoverageRequirement,
    Employee,
    EmployeeAvailability,
    EmployeeBrandProcessAssignment,
    LeaveRequest,
    MandatoryWeeklyRest,
    OperatingCalendar,
    PublicHoliday,
    RosterAssignment,
    RosterEmployeeDay,
    RosterPeriod,
    SchedulingConflict,
    ShiftDefinition,
)


def shift_time_window(target_date: date, shift_def: ShiftDefinition) -> tuple[datetime, datetime]:
    """Return [start_dt, end_dt) for a shift, handling overnight wrap-around."""
    start_dt = datetime.combine(target_date, shift_def.start_time)
    end_date = target_date + timedelta(days=1) if shift_def.is_overnight else target_date
    end_dt = datetime.combine(end_date, shift_def.end_time)
    return start_dt, end_dt


def intervals_overlap(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def is_brand_process_open(db: Session, brand_id: int, process_id: int, target_date: date) -> bool:
    """
    Determine if a (brand, process) pair operates on target_date.
    Process-specific OperatingCalendar takes precedence over brand-level calendar.
    """
    cal = (
        db.query(OperatingCalendar)
        .filter(
            OperatingCalendar.brand_id == brand_id,
            OperatingCalendar.process_id == process_id,
        )
        .first()
    )
    if cal is None:
        cal = (
            db.query(OperatingCalendar)
            .filter(
                OperatingCalendar.brand_id == brand_id,
                OperatingCalendar.process_id.is_(None),
            )
            .first()
        )
    if cal is None:
        return True  # Default open if no calendar configured

    if target_date.weekday() not in (cal.working_days or []):
        return False

    is_holiday = db.query(PublicHoliday).filter(PublicHoliday.date == target_date).first() is not None
    if is_holiday and not cal.operates_on_holidays:
        return False

    return True


def check_employee_day_availability(
    db: Session, employee_id: int, target_date: date, roster_period_id: Optional[int] = None
) -> tuple[bool, Optional[str]]:
    """Check employee-level availability, approved leaves, comp-offs, and day status."""
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if emp is None or emp.employment_status != "active":
        return False, "Employee is not active"

    approved_leave = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= target_date,
            LeaveRequest.end_date >= target_date,
        )
        .first()
    )
    if approved_leave:
        return False, f"Employee has approved {approved_leave.leave_type} leave on {target_date}"

    used_comp_off = (
        db.query(CompOff)
        .filter(
            CompOff.employee_id == employee_id,
            CompOff.status == "used",
            CompOff.used_date == target_date,
        )
        .first()
    )
    if used_comp_off:
        return False, f"Employee is on comp-off on {target_date}"

    avail = (
        db.query(EmployeeAvailability)
        .filter(
            EmployeeAvailability.employee_id == employee_id,
            EmployeeAvailability.date == target_date,
            EmployeeAvailability.is_available.is_(False),
        )
        .first()
    )
    if avail:
        return False, avail.reason or f"Employee marked unavailable on {target_date}"

    if roster_period_id is not None:
        emp_day = (
            db.query(RosterEmployeeDay)
            .filter(
                RosterEmployeeDay.roster_period_id == roster_period_id,
                RosterEmployeeDay.employee_id == employee_id,
                RosterEmployeeDay.date == target_date,
            )
            .first()
        )
        if emp_day and emp_day.day_status != "working":
            return False, f"Employee day status is '{emp_day.day_status}' on {target_date}"

    return True, None


def validate_assignment_candidate(
    db: Session,
    roster_period_id: int,
    employee_id: int,
    brand_id: int,
    process_id: int,
    shift_definition_id: int,
    target_date: date,
) -> None:
    """
    Validate a manual or API-submitted roster assignment.
    Raises HTTP 422 if any hard constraint is violated.
    """
    # 1. Exact employee-brand-process eligibility
    eligible = (
        db.query(EmployeeBrandProcessAssignment)
        .filter(
            EmployeeBrandProcessAssignment.employee_id == employee_id,
            EmployeeBrandProcessAssignment.brand_id == brand_id,
            EmployeeBrandProcessAssignment.process_id == process_id,
        )
        .first()
    )
    if not eligible:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Employee is not eligible for this exact brand-process combination.",
        )

    # 2. Employee availability & leave
    is_avail, reason = check_employee_day_availability(db, employee_id, target_date, roster_period_id)
    if not is_avail:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=reason,
        )

    # 3. Brand-process operating calendar
    if not is_brand_process_open(db, brand_id, process_id, target_date):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Brand-process is closed on this date per operating calendar.",
        )

    # 4. Shift definition & time-boundary overlap (including adjacent dates for overnight)
    shift_def = db.query(ShiftDefinition).filter(ShiftDefinition.id == shift_definition_id).first()
    if not shift_def:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shift definition not found")

    emp = db.query(Employee).filter(Employee.id == employee_id).one()
    new_start, new_end = shift_time_window(target_date, shift_def)

    adjacent_assignments = (
        db.query(RosterAssignment)
        .filter(
            RosterAssignment.roster_period_id == roster_period_id,
            RosterAssignment.employee_id == employee_id,
            RosterAssignment.date >= target_date - timedelta(days=1),
            RosterAssignment.date <= target_date + timedelta(days=1),
        )
        .all()
    )

    same_shift_count = 0
    for existing in adjacent_assignments:
        if existing.shift_definition_id == shift_definition_id and existing.date == target_date:
            same_shift_count += 1
            continue
        ex_shift = db.query(ShiftDefinition).filter(ShiftDefinition.id == existing.shift_definition_id).one()
        ex_start, ex_end = shift_time_window(existing.date, ex_shift)
        if intervals_overlap(new_start, new_end, ex_start, ex_end):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Shift overlaps with existing {ex_shift.name} on {existing.date}.",
            )

    max_allowed = min(emp.max_processes_per_shift, shift_def.max_concurrent_processes)
    if same_shift_count >= max_allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Employee capacity exceeded: max {max_allowed} processes per shift.",
        )


def validate_roster_period(db: Session, roster_period_id: int) -> list[SchedulingConflict]:
    """
    Run full hard-constraint validation for a roster period:
    1. Unique-employee coverage gaps per open (brand, process, date)
    2. Eligibility, availability/leave/comp-off, shift-time overlaps (incl. overnight), and capacity
    3. Rolling 7-day mandatory weekly rest (including cross-month boundary when available)
    """
    period = db.query(RosterPeriod).filter(RosterPeriod.id == roster_period_id).one()
    existing_rows = (
        db.query(SchedulingConflict)
        .filter(SchedulingConflict.roster_period_id == roster_period_id)
        .all()
    )

    conflicts: list[SchedulingConflict] = []
    num_days = monthrange(period.year, period.month)[1]
    month_start = date(period.year, period.month, 1)
    month_end = date(period.year, period.month, num_days)

    # 1. Coverage validation (unique eligible employees per brand-process-date)
    reqs = db.query(CoverageRequirement).all()
    for day_offset in range(num_days):
        d = month_start + timedelta(days=day_offset)
        for req in reqs:
            if req.min_daily_staff <= 0:
                continue
            if not is_brand_process_open(db, req.brand_id, req.process_id, d):
                continue
            unique_count = (
                db.query(func.count(func.distinct(RosterAssignment.employee_id)))
                .filter(
                    RosterAssignment.roster_period_id == roster_period_id,
                    RosterAssignment.brand_id == req.brand_id,
                    RosterAssignment.process_id == req.process_id,
                    RosterAssignment.date == d,
                )
                .scalar()
                or 0
            )
            if unique_count < req.min_daily_staff:
                conflicts.append(
                    SchedulingConflict(
                        roster_period_id=roster_period_id,
                        date=d,
                        brand_id=req.brand_id,
                        process_id=req.process_id,
                        conflict_type="coverage_gap",
                        severity="critical",
                        is_mandatory_violation=True,
                        description=(
                            f"Coverage gap on {d}: {unique_count}/{req.min_daily_staff} "
                            f"unique staff assigned."
                        ),
                        suggested_resolution="Assign an eligible available backup employee.",
                    )
                )

    # 2. Assignment-level validation: eligibility, availability/leave, overlaps, capacity
    all_assignments = (
        db.query(RosterAssignment)
        .filter(RosterAssignment.roster_period_id == roster_period_id)
        .order_by(RosterAssignment.date, RosterAssignment.employee_id)
        .all()
    )
    elig_set = {
        (el.employee_id, el.brand_id, el.process_id)
        for el in db.query(EmployeeBrandProcessAssignment).all()
    }
    shift_map = {s.id: s for s in db.query(ShiftDefinition).all()}
    emp_map = {e.id: e for e in db.query(Employee).all()}

    by_emp_date: dict[tuple[int, date], list[RosterAssignment]] = {}
    for a in all_assignments:
        by_emp_date.setdefault((a.employee_id, a.date), []).append(a)

        if (a.employee_id, a.brand_id, a.process_id) not in elig_set:
            conflicts.append(
                SchedulingConflict(
                    roster_period_id=roster_period_id,
                    date=a.date,
                    brand_id=a.brand_id,
                    process_id=a.process_id,
                    employee_id=a.employee_id,
                    conflict_type="ineligible_assignment",
                    severity="critical",
                    is_mandatory_violation=True,
                    description=f"Employee #{a.employee_id} is not eligible for brand #{a.brand_id} / process #{a.process_id}.",
                    suggested_resolution="Remove assignment or update employee brand-process eligibility.",
                )
            )

        avail, reason = check_employee_day_availability(db, a.employee_id, a.date, roster_period_id)
        if not avail:
            conflicts.append(
                SchedulingConflict(
                    roster_period_id=roster_period_id,
                    date=a.date,
                    brand_id=a.brand_id,
                    process_id=a.process_id,
                    employee_id=a.employee_id,
                    conflict_type="leave_conflict",
                    severity="critical",
                    is_mandatory_violation=True,
                    description=reason or f"Employee #{a.employee_id} unavailable on {a.date}.",
                    suggested_resolution="Reassign shift to an available eligible backup.",
                )
            )

    # Check capacity and shift overlaps (including overnight across adjacent dates)
    for (emp_id, d), day_assigns in by_emp_date.items():
        emp = emp_map.get(emp_id)
        if emp and len(day_assigns) > emp.max_processes_per_shift:
            conflicts.append(
                SchedulingConflict(
                    roster_period_id=roster_period_id,
                    date=d,
                    employee_id=emp_id,
                    conflict_type="capacity_exceeded",
                    severity="critical",
                    is_mandatory_violation=True,
                    description=f"Employee #{emp_id} has {len(day_assigns)} processes on {d} (max {emp.max_processes_per_shift}).",
                    suggested_resolution="Reduce concurrent process allocations for this employee.",
                )
            )

        # Check overlaps against same-day and next-day assignments
        nearby = day_assigns + by_emp_date.get((emp_id, d + timedelta(days=1)), [])
        for i, a1 in enumerate(day_assigns):
            s1 = shift_map.get(a1.shift_definition_id)
            if not s1:
                continue
            w1_start, w1_end = shift_time_window(a1.date, s1)
            for a2 in nearby[i + 1 :]:
                if a1.date == a2.date and a1.shift_definition_id == a2.shift_definition_id:
                    continue
                s2 = shift_map.get(a2.shift_definition_id)
                if not s2:
                    continue
                w2_start, w2_end = shift_time_window(a2.date, s2)
                if intervals_overlap(w1_start, w1_end, w2_start, w2_end):
                    conflicts.append(
                        SchedulingConflict(
                            roster_period_id=roster_period_id,
                            date=a1.date,
                            employee_id=emp_id,
                            conflict_type="overlapping_shift",
                            severity="critical",
                            is_mandatory_violation=True,
                            description=f"Overlapping shifts for employee #{emp_id}: {s1.name} ({a1.date}) and {s2.name} ({a2.date}).",
                            suggested_resolution="Adjust shift assignment to eliminate time overlap.",
                        )
                    )
                    break

    # 3. Cross-month & in-month rolling 7-day mandatory weekly rest validation
    prev_month = 12 if period.month == 1 else period.month - 1
    prev_year = period.year - 1 if period.month == 1 else period.year
    prev_period = (
        db.query(RosterPeriod)
        .filter(
            RosterPeriod.month == prev_month,
            RosterPeriod.year == prev_year,
            RosterPeriod.is_current_published.is_(True),
        )
        .first()
    )

    prev_work_dates: set[tuple[int, date]] = set()
    if prev_period is None:
        conflicts.append(
            SchedulingConflict(
                roster_period_id=roster_period_id,
                date=month_start,
                conflict_type="unresolved_rest_boundary",
                severity="warning",
                is_mandatory_violation=False,
                description=(
                    f"No published roster found for {prev_year}-{prev_month:02d}; "
                    f"cross-month weekly rest boundary could not be verified."
                ),
                suggested_resolution="Verify first-week rest days manually or publish prior month.",
            )
        )
    else:
        boundary_start = month_start - timedelta(days=6)
        prev_rows = (
            db.query(RosterAssignment.employee_id, RosterAssignment.date)
            .filter(
                RosterAssignment.roster_period_id == prev_period.id,
                RosterAssignment.date >= boundary_start,
                RosterAssignment.date < month_start,
            )
            .distinct()
            .all()
        )
        prev_work_dates = {(r[0], r[1]) for r in prev_rows}

    curr_work_dates = {(a.employee_id, a.date) for a in all_assignments}
    all_work_dates = prev_work_dates | curr_work_dates

    active_employees = [e for e in emp_map.values() if e.employment_status == "active"]
    window_start_date = (month_start - timedelta(days=6)) if prev_period is not None else month_start
    total_check_days = (month_end - window_start_date).days + 1

    for emp in active_employees:
        rest_req = max(1, emp.mandatory_rest_days_per_week)
        for offset in range(max(0, total_check_days - 6)):
            w_start = window_start_date + timedelta(days=offset)
            w_dates = [w_start + timedelta(days=k) for k in range(7)]
            if w_dates[-1] > month_end:
                break
            worked = sum(1 for d in w_dates if (emp.id, d) in all_work_dates)
            if worked > 7 - rest_req:
                conflicts.append(
                    SchedulingConflict(
                        roster_period_id=roster_period_id,
                        date=w_dates[-1],
                        employee_id=emp.id,
                        conflict_type="mandatory_rest_violation",
                        severity="critical",
                        is_mandatory_violation=True,
                        description=(
                            f"Employee #{emp.id} worked {worked}/7 days ending {w_dates[-1]} "
                            f"(requires {rest_req} rest day(s))."
                        ),
                        suggested_resolution="Assign a weekly rest day within this 7-day window.",
                    )
                )
                break  # One violation per employee per validation pass is sufficient

    # Idempotent persistence: preserve resolved history, update matching unresolved,
    # insert new, and remove stale unresolved conflicts.
    def _key(c: SchedulingConflict) -> tuple:
        return (c.date, c.brand_id, c.process_id, c.employee_id, c.conflict_type)

    existing_unresolved: dict[tuple, SchedulingConflict] = {}
    for row in existing_rows:
        if not row.is_resolved:
            k = _key(row)
            if k not in existing_unresolved:
                existing_unresolved[k] = row
            else:
                db.delete(row)  # Clean up any pre-existing duplicate

    seen_keys: set[tuple] = set()
    final_conflicts: list[SchedulingConflict] = []
    for c in conflicts:
        k = _key(c)
        if k in seen_keys:
            continue
        seen_keys.add(k)
        if k in existing_unresolved:
            ex = existing_unresolved[k]
            ex.severity = c.severity
            ex.is_mandatory_violation = c.is_mandatory_violation
            ex.description = c.description
            ex.suggested_resolution = c.suggested_resolution
            final_conflicts.append(ex)
        else:
            db.add(c)
            final_conflicts.append(c)

    for k, ex in existing_unresolved.items():
        if k not in seen_keys:
            db.delete(ex)

    db.commit()
    return final_conflicts
