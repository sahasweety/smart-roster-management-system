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
    CoverageRequirement,
    Employee,
    EmployeeBrandProcessAssignment,
    Process,
    RosterAssignment,
    ShiftDefinition,
)
from app.seed.seed_data import seed_database
from app.services.scheduling.engine import (
    SolverConfig,
    generate_monthly_roster,
    publish_roster_period,
    regenerate_affected_roster,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_seeded_36_employees_roster_generation_and_publish_gate(db_session):
    stats = seed_database(db_session)
    assert stats["employees"] == 36
    assert stats["brands"] == 15

    res = generate_monthly_roster(
        db_session, month=12, year=2026, config=SolverConfig(time_limit_seconds=3.0)
    )
    assert res.total_assignments > 0
    assert res.mandatory_conflicts >= 1  # Seeded approved leave on single-resource brand
    assert res.roster_period.status == "draft"

    # Publishing must be blocked while mandatory conflicts exist
    with pytest.raises(HTTPException) as exc:
        publish_roster_period(db_session, res.roster_period.id)
    assert exc.value.status_code == 422


def test_feasible_multi_process_same_shift_and_publish(db_session):
    shift = ShiftDefinition(
        name="Day",
        code="DAY",
        start_time=time(9, 0),
        end_time=time(18, 0),
        is_overnight=False,
        max_concurrent_processes=2,
    )
    brand = Brand(name="SoloBrand", code="SOLO")
    cs = Process(name="CS", code="CS")
    acc = Process(name="ACC", code="ACC")
    emp1 = Employee(
        employee_code="E1",
        name="Emp One",
        email="e1@rosterflow.io",
        max_processes_per_shift=2,
        mandatory_rest_days_per_week=1,
    )
    emp2 = Employee(
        employee_code="E2",
        name="Emp Two",
        email="e2@rosterflow.io",
        max_processes_per_shift=2,
        mandatory_rest_days_per_week=1,
    )
    db_session.add_all([shift, brand, cs, acc, emp1, emp2])
    db_session.flush()

    for emp in (emp1, emp2):
        db_session.add_all([
            EmployeeBrandProcessAssignment(employee_id=emp.id, brand_id=brand.id, process_id=cs.id),
            EmployeeBrandProcessAssignment(employee_id=emp.id, brand_id=brand.id, process_id=acc.id),
        ])
    db_session.add_all([
        CoverageRequirement(brand_id=brand.id, process_id=cs.id, min_daily_staff=1),
        CoverageRequirement(brand_id=brand.id, process_id=acc.id, min_daily_staff=1),
    ])
    db_session.commit()

    res = generate_monthly_roster(db_session, month=1, year=2027)
    assert res.solver_status in ("OPTIMAL", "FEASIBLE")
    assert not res.used_fallback
    assert res.mandatory_conflicts == 0
    assert res.roster_period.status == "validated"

    pub = publish_roster_period(db_session, res.roster_period.id)
    assert pub.status == "published"
    assert pub.is_current_published is True


def test_selective_regeneration_preserves_manual_override(db_session):
    shift = ShiftDefinition(
        name="Day",
        code="DAY",
        start_time=time(9, 0),
        end_time=time(18, 0),
        is_overnight=False,
        max_concurrent_processes=2,
    )
    brand = Brand(name="B1", code="B1")
    cs = Process(name="CS", code="CS")
    emp1 = Employee(employee_code="E1", name="Emp 1", email="e1@test.io")
    emp2 = Employee(employee_code="E2", name="Emp 2", email="e2@test.io")
    db_session.add_all([shift, brand, cs, emp1, emp2])
    db_session.flush()
    db_session.add_all([
        EmployeeBrandProcessAssignment(employee_id=emp1.id, brand_id=brand.id, process_id=cs.id),
        EmployeeBrandProcessAssignment(employee_id=emp2.id, brand_id=brand.id, process_id=cs.id),
        CoverageRequirement(brand_id=brand.id, process_id=cs.id, min_daily_staff=1),
    ])
    db_session.commit()

    res = generate_monthly_roster(db_session, month=2, year=2027)
    # Mark Feb 10 as manual override
    ov = (
        db_session.query(RosterAssignment)
        .filter(
            RosterAssignment.roster_period_id == res.roster_period.id,
            RosterAssignment.date == date(2027, 2, 10),
        )
        .first()
    )
    ov.is_manual_override = True
    db_session.commit()

    regen = regenerate_affected_roster(
        db_session,
        roster_period_id=res.roster_period.id,
        affected_dates=[date(2027, 2, 10), date(2027, 2, 11)],
        preserve_manual_overrides=True,
    )
    preserved = (
        db_session.query(RosterAssignment)
        .filter(
            RosterAssignment.roster_period_id == regen.roster_period.id,
            RosterAssignment.date == date(2027, 2, 10),
            RosterAssignment.is_manual_override.is_(True),
        )
        .first()
    )
    assert preserved is not None
