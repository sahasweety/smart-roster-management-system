from datetime import date, time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import (
    Brand,
    CoverageRequirement,
    Employee,
    EmployeeBrandProcessAssignment,
    Pod,
    Process,
    RosterAssignment,
    RosterPeriod,
    SchedulingConflict,
    ShiftDefinition,
    User,
)
from app.services.roster_validation import validate_roster_period


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture()
def client_and_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = Session()
    db.add(
        User(
            email="admin@rosterflow.io",
            full_name="Admin",
            hashed_password=hash_password("admin123"),
            role="admin",
        )
    )
    db.commit()

    def _override():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c, db
    app.dependency_overrides.clear()
    db.close()
    Base.metadata.drop_all(bind=engine)


def test_idempotent_conflict_persistence_and_global_search(client_and_db):
    client, db = client_and_db
    token = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@rosterflow.io", "password": "admin123"},
    ).json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}

    pod = Pod(name="Pod 1")
    b1 = Brand(name="AuraSkin", code="AURA01")
    b2 = Brand(name="VedaGlow", code="VEDA02")
    p_cs = Process(name="Customer Support", code="CS")
    s_day = ShiftDefinition(name="Day", code="DAY", start_time=time(9, 0), end_time=time(18, 0))
    db.add_all([pod, b1, b2, p_cs, s_day])
    db.flush()

    e1 = Employee(employee_code="EMP-1001", name="Aarav Patel", email="aarav@t.io", pod_id=pod.id)
    db.add(e1)
    db.flush()
    db.add(EmployeeBrandProcessAssignment(employee_id=e1.id, brand_id=b1.id, process_id=p_cs.id))
    db.add_all([
        CoverageRequirement(brand_id=b1.id, process_id=p_cs.id, min_daily_staff=1),
        CoverageRequirement(brand_id=b2.id, process_id=p_cs.id, min_daily_staff=1),
    ])
    rp = RosterPeriod(month=12, year=2026, version=1, status="draft")
    db.add(rp)
    db.flush()
    db.add(
        RosterAssignment(
            roster_period_id=rp.id,
            employee_id=e1.id,
            brand_id=b1.id,
            process_id=p_cs.id,
            shift_definition_id=s_day.id,
            date=date(2026, 12, 10),
        )
    )
    db.commit()

    # 1. Repeated validation must NOT duplicate conflicts
    c1 = validate_roster_period(db, rp.id)
    count_after_first = db.query(SchedulingConflict).filter(SchedulingConflict.roster_period_id == rp.id).count()
    c2 = validate_roster_period(db, rp.id)
    count_after_second = db.query(SchedulingConflict).filter(SchedulingConflict.roster_period_id == rp.id).count()
    assert count_after_first == count_after_second
    assert len(c1) == len(c2)

    # 2. Enriched conflicts endpoint + filtering
    resp = client.get(f"/api/v1/rosters/{rp.id}/conflicts?brand_id={b1.id}", headers=hdr)
    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"]["total_active"] == count_after_second
    assert all(item["brand_code"] == "AURA01" for item in data["items"])

    # 3. Global search for brand returns eligible & assigned employees
    s_resp = client.get("/api/v1/search?q=AURA01", headers=hdr)
    assert s_resp.status_code == 200
    s_data = s_resp.json()
    assert len(s_data["brands"]) == 1
    assert s_data["brands"][0]["eligible_employees"][0]["name"] == "Aarav Patel"
    assert s_data["brands"][0]["assigned_employees"][0]["name"] == "Aarav Patel"

    # 4. Pod details endpoint & 404
    pod_resp = client.get(f"/api/v1/pods/{pod.id}/details", headers=hdr)
    assert pod_resp.status_code == 200
    pod_data = pod_resp.json()
    assert pod_data["member_count"] == 1
    assert pod_data["members"][0]["name"] == "Aarav Patel"
    assert "AURA01" in pod_data["members"][0]["assigned_brands"]

    assert client.get("/api/v1/pods/99999/details", headers=hdr).status_code == 404
