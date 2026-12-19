from datetime import date, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.organization import User


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


SQLALCHEMY_TEST_URL = "sqlite://"
engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    db.add_all([
        User(
            email="admin@rosterflow.io",
            full_name="Admin User",
            hashed_password=hash_password("admin123"),
            role="admin",
        ),
        User(
            email="viewer@rosterflow.io",
            full_name="Viewer User",
            hashed_password=hash_password("viewer123"),
            role="viewer",
        ),
    ])
    db.commit()
    db.close()

    def _override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def _auth_header(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_auth_and_rbac(client: TestClient):
    admin_hdr = _auth_header(client, "admin@rosterflow.io", "admin123")
    viewer_hdr = _auth_header(client, "viewer@rosterflow.io", "viewer123")

    me = client.get("/api/v1/auth/me", headers=admin_hdr)
    assert me.status_code == 200
    assert me.json()["role"] == "admin"

    # Viewer cannot create employees
    forbidden = client.post(
        "/api/v1/employees",
        headers=viewer_hdr,
        json={"employee_code": "E-99", "name": "Test", "email": "t@rosterflow.io"},
    )
    assert forbidden.status_code == 403


def test_crud_eligibility_overlap_and_coverage_validation(client: TestClient):
    hdr = _auth_header(client, "admin@rosterflow.io", "admin123")

    # Create Pod, Brand, Processes, Employee, Shifts
    pod = client.post("/api/v1/pods", headers=hdr, json={"name": "Pod Alpha"}).json()
    brand = client.post("/api/v1/brands", headers=hdr, json={"name": "AuraSkin", "code": "AURA"}).json()
    proc_cs = client.post("/api/v1/processes", headers=hdr, json={"name": "Customer Support", "code": "CS"}).json()
    proc_acc = client.post("/api/v1/processes", headers=hdr, json={"name": "Abandoned Cart", "code": "ACC"}).json()

    emp = client.post(
        "/api/v1/employees",
        headers=hdr,
        json={
            "employee_code": "EMP-01",
            "name": "Aarav Patel",
            "email": "aarav@rosterflow.io",
            "pod_id": pod["id"],
            "max_processes_per_shift": 1,
        },
    ).json()

    shift_day = client.post(
        "/api/v1/shifts",
        headers=hdr,
        json={
            "name": "Day Shift",
            "code": "DAY",
            "start_time": "09:00:00",
            "end_time": "18:00:00",
            "is_overnight": False,
            "max_concurrent_processes": 2,
        },
    ).json()
    shift_night = client.post(
        "/api/v1/shifts",
        headers=hdr,
        json={
            "name": "Night Shift",
            "code": "NIGHT",
            "start_time": "22:00:00",
            "end_time": "07:00:00",
            "is_overnight": True,
            "max_concurrent_processes": 2,
        },
    ).json()

    # Assign eligibility ONLY for (brand, proc_cs)
    client.put(
        f"/api/v1/employees/{emp['id']}/assignments",
        headers=hdr,
        json=[{"brand_id": brand["id"], "process_id": proc_cs["id"], "is_primary": True}],
    )

    # Set coverage requirement & draft roster
    client.put(
        "/api/v1/coverage-requirements",
        headers=hdr,
        json={"brand_id": brand["id"], "process_id": proc_cs["id"], "min_daily_staff": 1},
    )
    roster = client.post("/api/v1/rosters/draft", headers=hdr, json={"month": 12, "year": 2026}).json()

    # 1. Ineligible brand-process must fail (422)
    bad_elig = client.post(
        f"/api/v1/rosters/{roster['id']}/assignments",
        headers=hdr,
        json={
            "employee_id": emp["id"],
            "brand_id": brand["id"],
            "process_id": proc_acc["id"],
            "shift_definition_id": shift_day["id"],
            "date": "2026-12-10",
        },
    )
    assert bad_elig.status_code == 422

    # 2. Valid overnight shift on Dec 10 (22:00 -> Dec 11 07:00)
    ok_night = client.post(
        f"/api/v1/rosters/{roster['id']}/assignments",
        headers=hdr,
        json={
            "employee_id": emp["id"],
            "brand_id": brand["id"],
            "process_id": proc_cs["id"],
            "shift_definition_id": shift_night["id"],
            "date": "2026-12-10",
        },
    )
    assert ok_night.status_code == 201

    # 3. Audit trail recorded
    audits = client.get(f"/api/v1/rosters/{roster['id']}/audit-trail", headers=hdr).json()
    assert len(audits) == 1

    # 4. Validate roster detects coverage gaps and unresolved_rest_boundary
    conflicts = client.post(f"/api/v1/rosters/{roster['id']}/validate", headers=hdr).json()
    conflict_types = {c["conflict_type"] for c in conflicts}
    assert "coverage_gap" in conflict_types
    assert "unresolved_rest_boundary" in conflict_types
