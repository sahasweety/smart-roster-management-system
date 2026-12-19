from datetime import date, time

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import (
    Brand,
    CompOff,
    CoverageRequirement,
    Employee,
    EmployeeBrandProcessAssignment,
    LeaveRequest,
    OperatingCalendar,
    Process,
    RosterAssignment,
    RosterPeriod,
    ShiftDefinition,
)
from app.services.roster_validation import validate_roster_period
from app.services.scheduling.engine import (
    generate_monthly_roster,
    publish_roster_period,
    regenerate_affected_roster,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()
    Base.metadata.drop_all(bind=engine)


def _base_shift(db, code="DAY", start=time(9, 0), end=time(18, 0), overnight=False):
    s = ShiftDefinition(
        name=f"Shift {code}",
        code=code,
        start_time=start,
        end_time=end,
        is_overnight=overnight,
        max_concurrent_processes=2,
    )
    db.add(s)
    db.flush()
    return s


def test_1_single_resource_brand_weekly_closure(db):
    _base_shift(db)
    b = Brand(name="Solo", code="SOLO")
    p = Process(name="CS", code="CS")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io", mandatory_rest_days_per_week=1)
    db.add_all([b, p, e])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id),
        OperatingCalendar(
            brand_id=b.id,
            calendar_type="exclude_sundays_and_holidays",
            working_days=[0, 1, 2, 3, 4, 5],
            operates_on_holidays=False,
        ),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=1),
    ])
    db.commit()

    res = generate_monthly_roster(db, month=3, year=2027)
    assert res.solver_status in ("OPTIMAL", "FEASIBLE")
    assert res.mandatory_conflicts == 0
    assert res.roster_period.status == "validated"


def test_2_seven_day_brand_with_sufficient_backups(db):
    _base_shift(db)
    b = Brand(name="AlwaysOn", code="AO")
    p = Process(name="CS", code="CS")
    emps = [Employee(employee_code=f"E{i}", name=f"Emp {i}", email=f"e{i}@t.io") for i in range(3)]
    db.add_all([b, p, *emps])
    db.flush()
    for e in emps:
        db.add(EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id))
    db.add_all([
        OperatingCalendar(brand_id=b.id, calendar_type="365_days", working_days=[0, 1, 2, 3, 4, 5, 6], operates_on_holidays=True),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=1),
    ])
    db.commit()

    res = generate_monthly_roster(db, month=3, year=2027)
    assert res.mandatory_conflicts == 0
    assert res.roster_period.status == "validated"


def test_3_8_9_two_person_coverage_insufficient_staff_infeasible_stays_draft_and_blocks_publish(db):
    _base_shift(db)
    b = Brand(name="TwoStaff", code="TWO")
    p = Process(name="CS", code="CS")
    e = Employee(employee_code="E1", name="Only One", email="e1@t.io")
    db.add_all([b, p, e])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=2),
    ])
    db.commit()

    res = generate_monthly_roster(db, month=3, year=2027)
    assert res.roster_period.status == "draft"
    assert res.mandatory_conflicts >= 1

    with pytest.raises(HTTPException) as exc:
        publish_roster_period(db, res.roster_period.id)
    assert exc.value.status_code == 422


def test_4_approved_leave_and_comp_off_respected(db):
    s = _base_shift(db)
    b = Brand(name="B", code="B")
    p = Process(name="CS", code="CS")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io")
    db.add_all([b, p, e])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id),
        LeaveRequest(employee_id=e.id, start_date=date(2027, 3, 5), end_date=date(2027, 3, 5), status="approved"),
        CompOff(employee_id=e.id, earned_date=date(2027, 2, 20), used_date=date(2027, 3, 6), status="used"),
    ])
    db.commit()

    rp = RosterPeriod(month=3, year=2027, version=1, status="draft")
    db.add(rp)
    db.flush()
    db.add_all([
        RosterAssignment(roster_period_id=rp.id, employee_id=e.id, brand_id=b.id, process_id=p.id, shift_definition_id=s.id, date=date(2027, 3, 5)),
        RosterAssignment(roster_period_id=rp.id, employee_id=e.id, brand_id=b.id, process_id=p.id, shift_definition_id=s.id, date=date(2027, 3, 6)),
    ])
    db.commit()

    conflicts = validate_roster_period(db, rp.id)
    leave_confs = [c for c in conflicts if c.conflict_type == "leave_conflict"]
    assert len(leave_confs) == 2


def test_5_weekly_rest_across_month_boundary(db):
    s = _base_shift(db)
    b = Brand(name="B", code="B")
    p = Process(name="CS", code="CS")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io", mandatory_rest_days_per_week=1)
    db.add_all([b, p, e])
    db.flush()
    db.add(EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id))

    prev_rp = RosterPeriod(month=2, year=2027, version=1, status="published", is_current_published=True)
    curr_rp = RosterPeriod(month=3, year=2027, version=1, status="draft")
    db.add_all([prev_rp, curr_rp])
    db.flush()

    # Worked Feb 23..28 (6 days) + Mar 1 (7th consecutive day)
    for day_num in range(23, 29):
        db.add(RosterAssignment(roster_period_id=prev_rp.id, employee_id=e.id, brand_id=b.id, process_id=p.id, shift_definition_id=s.id, date=date(2027, 2, day_num)))
    db.add(RosterAssignment(roster_period_id=curr_rp.id, employee_id=e.id, brand_id=b.id, process_id=p.id, shift_definition_id=s.id, date=date(2027, 3, 1)))
    db.commit()

    conflicts = validate_roster_period(db, curr_rp.id)
    assert any(c.conflict_type == "mandatory_rest_violation" for c in conflicts)


def test_6_overnight_shift_overlap_detected(db):
    s_night = _base_shift(db, "NIGHT", time(22, 0), time(7, 0), overnight=True)
    s_day = _base_shift(db, "DAY", time(6, 0), time(15, 0), overnight=False)
    b = Brand(name="B", code="B")
    p = Process(name="CS", code="CS")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io")
    db.add_all([b, p, e])
    db.flush()
    db.add(EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id))

    rp = RosterPeriod(month=3, year=2027, version=1, status="draft")
    db.add(rp)
    db.flush()
    db.add_all([
        RosterAssignment(roster_period_id=rp.id, employee_id=e.id, brand_id=b.id, process_id=p.id, shift_definition_id=s_night.id, date=date(2027, 3, 10)),
        RosterAssignment(roster_period_id=rp.id, employee_id=e.id, brand_id=b.id, process_id=p.id, shift_definition_id=s_day.id, date=date(2027, 3, 11)),
    ])
    db.commit()

    conflicts = validate_roster_period(db, rp.id)
    assert any(c.conflict_type == "overlapping_shift" for c in conflicts)


def test_7_fallback_uses_multiple_shifts(db):
    s1 = _base_shift(db, "DAY", time(9, 0), time(18, 0), overnight=False)
    s2 = _base_shift(db, "EVE", time(19, 0), time(23, 0), overnight=False)
    s1.max_concurrent_processes = 1
    s2.max_concurrent_processes = 1

    b = Brand(name="B", code="B")
    p1 = Process(name="CS", code="CS")
    p2 = Process(name="ACC", code="ACC")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io", max_processes_per_shift=2)
    db.add_all([b, p1, p2, e])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p1.id),
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p2.id),
        CoverageRequirement(brand_id=b.id, process_id=p1.id, min_daily_staff=1),
        CoverageRequirement(brand_id=b.id, process_id=p2.id, min_daily_staff=1),
    ])
    db.commit()

    # Call fallback directly to verify multi-shift allocation
    from app.services.scheduling.engine import _deterministic_fallback_assign
    rp = RosterPeriod(month=3, year=2027, version=1, status="draft")
    db.add(rp)
    db.flush()
    reqs = db.query(CoverageRequirement).all()
    eligs = db.query(EmployeeBrandProcessAssignment).all()
    dates = [date(2027, 3, d) for d in range(1, 32)]
    _deterministic_fallback_assign(db, rp, [e], eligs, [s1, s2], reqs, dates, set())
    db.commit()
    used_shifts = {
        a.shift_definition_id
        for a in db.query(RosterAssignment).filter(RosterAssignment.roster_period_id == rp.id).all()
    }
    assert len(used_shifts) == 2


def test_10_manual_override_preserved_on_selective_regeneration(db):
    _base_shift(db)
    b = Brand(name="B", code="B")
    p = Process(name="CS", code="CS")
    e1 = Employee(employee_code="E1", name="Emp 1", email="e1@t.io")
    e2 = Employee(employee_code="E2", name="Emp 2", email="e2@t.io")
    db.add_all([b, p, e1, e2])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e1.id, brand_id=b.id, process_id=p.id),
        EmployeeBrandProcessAssignment(employee_id=e2.id, brand_id=b.id, process_id=p.id),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=1),
    ])
    db.commit()

    res = generate_monthly_roster(db, month=4, year=2027)
    ov = db.query(RosterAssignment).filter(
        RosterAssignment.roster_period_id == res.roster_period.id,
        RosterAssignment.date == date(2027, 4, 10),
    ).first()
    ov.is_manual_override = True
    db.commit()

    regen = regenerate_affected_roster(db, res.roster_period.id, [date(2027, 4, 10), date(2027, 4, 11)])
    kept = db.query(RosterAssignment).filter(
        RosterAssignment.roster_period_id == regen.roster_period.id,
        RosterAssignment.date == date(2027, 4, 10),
        RosterAssignment.is_manual_override.is_(True),
    ).first()
    assert kept is not None


def test_11_three_employees_two_daily_seven_days_feasible(db):
    _base_shift(db)
    b = Brand(name="VelvetCart", code="VELV13")
    p = Process(name="CS", code="CS")
    emps = [Employee(employee_code=f"E{i}", name=f"Emp {i}", email=f"e{i}@t.io") for i in range(3)]
    db.add_all([b, p, *emps])
    db.flush()
    for idx, e in enumerate(emps):
        db.add(
            EmployeeBrandProcessAssignment(
                employee_id=e.id,
                brand_id=b.id,
                process_id=p.id,
                is_primary=(idx < 2),
                proficiency_level="primary" if idx < 2 else "backup",
            )
        )
    db.add_all([
        OperatingCalendar(
            brand_id=b.id,
            calendar_type="365_days",
            working_days=[0, 1, 2, 3, 4, 5, 6],
            operates_on_holidays=True,
        ),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=2),
    ])
    db.commit()

    res = generate_monthly_roster(db, month=12, year=2026)
    assert res.solver_status in ("OPTIMAL", "FEASIBLE")
    assert not res.used_fallback
    assert res.mandatory_conflicts == 0


def test_12_staggered_fallback_covers_mondays_with_three_employees(db):
    from app.services.scheduling.engine import _deterministic_fallback_assign

    s = _base_shift(db)
    b = Brand(name="ApexGear", code="APEX14")
    p = Process(name="CS", code="CS")
    emps = [Employee(employee_code=f"E{i}", name=f"Emp {i}", email=f"e{i}@t.io") for i in range(3)]
    db.add_all([b, p, *emps])
    db.flush()
    eligs = []
    for idx, e in enumerate(emps):
        el = EmployeeBrandProcessAssignment(
            employee_id=e.id,
            brand_id=b.id,
            process_id=p.id,
            is_primary=(idx < 2),
            proficiency_level="primary" if idx < 2 else "backup",
        )
        eligs.append(el)
        db.add(el)
    req = CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=2)
    db.add_all([
        OperatingCalendar(brand_id=b.id, calendar_type="365_days", working_days=[0, 1, 2, 3, 4, 5, 6], operates_on_holidays=True),
        req,
    ])
    rp = RosterPeriod(month=12, year=2026, version=1, status="draft")
    db.add(rp)
    db.commit()

    dates = [date(2026, 12, d) for d in range(1, 32)]
    _deterministic_fallback_assign(db, rp, emps, eligs, [s], [req], dates, set())
    db.commit()

    conflicts = validate_roster_period(db, rp.id)
    cov_gaps = [c for c in conflicts if c.conflict_type == "coverage_gap"]
    rest_vios = [c for c in conflicts if c.conflict_type == "mandatory_rest_violation"]
    assert len(cov_gaps) == 0
    assert len(rest_vios) == 0


def test_13_repair_backup_cs_eligibility_is_idempotent(db):
    from app.seed.repair_seed import repair_backup_cs_eligibility

    p = Process(id=1, name="CS", code="CS")
    db.add(p)
    for bid in (13, 14, 15):
        db.add(Brand(id=bid, name=f"Brand {bid}", code=f"B{bid}"))
    for eid in (14, 17, 20):
        db.add(Employee(id=eid, employee_code=f"EMP-{eid}", name=f"Emp {eid}", email=f"e{eid}@t.io"))
    db.commit()

    r1 = repair_backup_cs_eligibility(db)
    assert r1["eligibility_inserted"] == 3
    r2 = repair_backup_cs_eligibility(db)
    assert r2["eligibility_inserted"] == 0


def test_14_assessment_change_handling_workflow(db):
    from app.models import EmployeeAvailability, RosterEditAudit
    from app.services.ai.intelligence import recommend_backups

    s = _base_shift(db)
    b = Brand(name="AuraSkin", code="AURA01")
    p = Process(name="CS", code="CS")
    e1 = Employee(employee_code="E1", name="Primary Emp", email="e1@t.io")
    e2 = Employee(employee_code="E2", name="Backup Emp", email="e2@t.io")
    db.add_all([b, p, e1, e2])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e1.id, brand_id=b.id, process_id=p.id, is_primary=True, proficiency_level="primary"),
        EmployeeBrandProcessAssignment(employee_id=e2.id, brand_id=b.id, process_id=p.id, is_primary=False, proficiency_level="backup"),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=1),
    ])
    db.commit()

    # 1. Generate roster
    res = generate_monthly_roster(db, month=5, year=2027)
    assert res.mandatory_conflicts == 0

    # 2. Make assigned employee on May 10 unavailable
    target_d = date(2027, 5, 10)
    assigned_row = db.query(RosterAssignment).filter_by(roster_period_id=res.roster_period.id, date=target_d).first()
    assert assigned_row is not None
    db.add(EmployeeAvailability(employee_id=assigned_row.employee_id, date=target_d, is_available=False, reason="Emergency"))
    db.commit()

    # 3-4. Validate -> reports conflict
    conflicts = validate_roster_period(db, res.roster_period.id)
    assert any(c.date == target_d and c.is_mandatory_violation for c in conflicts)

    # 5. Backup recommendation finds the other eligible employee
    backups = recommend_backups(db, brand_id=b.id, process_id=p.id, target_date=target_d)
    assert len(backups["assignable_backups"]) == 1
    backup_id = backups["assignable_backups"][0]["employee_id"]
    assert backup_id != assigned_row.employee_id

    # 6. Manager replaces unavailable assignment with backup & logs audit
    old_emp_id = assigned_row.employee_id
    db.delete(assigned_row)
    db.flush()
    existing_backup = db.query(RosterAssignment).filter_by(
        roster_period_id=res.roster_period.id,
        employee_id=backup_id,
        brand_id=b.id,
        process_id=p.id,
        date=target_d,
    ).first()
    if existing_backup is None:
        new_assign = RosterAssignment(
            roster_period_id=res.roster_period.id,
            employee_id=backup_id,
            brand_id=b.id,
            process_id=p.id,
            shift_definition_id=s.id,
            date=target_d,
            is_manual_override=True,
        )
        db.add(new_assign)
        db.flush()
        assign_id = new_assign.id
    else:
        existing_backup.is_manual_override = True
        assign_id = existing_backup.id
    db.add(RosterEditAudit(
        roster_period_id=res.roster_period.id,
        assignment_id=assign_id,
        previous_state={"employee_id": old_emp_id},
        new_state={"employee_id": backup_id},
        reason="Replaced unavailable employee",
    ))
    db.commit()

    # 7. Revalidate -> no mandatory conflict on May 10, audit preserved
    conflicts_after = validate_roster_period(db, res.roster_period.id)
    assert not any(c.date == target_d and c.is_mandatory_violation for c in conflicts_after)
    assert db.query(RosterEditAudit).filter_by(roster_period_id=res.roster_period.id).count() == 1


def test_15_lexicographic_minimizes_shortfall_before_preferences(db):
    from app.models import PreferredWeeklyOff

    _base_shift(db)
    b = Brand(name="LexBrand", code="LEX")
    p = Process(name="CS", code="CS")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io", mandatory_rest_days_per_week=1)
    db.add_all([b, p, e])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b.id, process_id=p.id, is_primary=True),
        PreferredWeeklyOff(employee_id=e.id, day_of_week=0),  # Prefers Monday off
        OperatingCalendar(
            brand_id=b.id,
            calendar_type="exclude_sundays_and_holidays",
            working_days=[0, 1, 2, 3, 4, 5],
            operates_on_holidays=False,
        ),
        CoverageRequirement(brand_id=b.id, process_id=p.id, min_daily_staff=1),
    ])
    db.commit()

    # Even though employee prefers Monday off, brand is open Mon-Sat (closed Sun),
    # so lexicographic Stage 1 must achieve 0 coverage gaps.
    res = generate_monthly_roster(db, month=3, year=2027)
    assert res.solver_status == "OPTIMAL"
    assert res.mandatory_conflicts == 0


def test_16_cpsat_prevents_overlapping_and_overnight_shifts(db):
    from app.models import SchedulingConflict

    s_day = _base_shift(db, "DAY", time(9, 0), time(18, 0), overnight=False)
    s_aft = _base_shift(db, "AFT", time(14, 0), time(23, 0), overnight=False)
    s_night = _base_shift(db, "NIGHT", time(22, 0), time(7, 0), overnight=True)
    s_day.max_concurrent_processes = 1
    s_aft.max_concurrent_processes = 1
    s_night.max_concurrent_processes = 1

    b1 = Brand(name="B1", code="B1")
    b2 = Brand(name="B2", code="B2")
    p1 = Process(name="CS", code="CS")
    p2 = Process(name="ACC", code="ACC")
    e = Employee(employee_code="E1", name="Emp 1", email="e1@t.io", max_processes_per_shift=2)
    db.add_all([b1, b2, p1, p2, e])
    db.flush()
    db.add_all([
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b1.id, process_id=p1.id),
        EmployeeBrandProcessAssignment(employee_id=e.id, brand_id=b2.id, process_id=p2.id),
        CoverageRequirement(brand_id=b1.id, process_id=p1.id, min_daily_staff=1),
        CoverageRequirement(brand_id=b2.id, process_id=p2.id, min_daily_staff=1),
    ])
    db.commit()

    res = generate_monthly_roster(db, month=3, year=2027)
    overlaps = (
        db.query(SchedulingConflict)
        .filter_by(roster_period_id=res.roster_period.id, conflict_type="overlapping_shift")
        .count()
    )
    assert overlaps == 0
