from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.auth as auth_module
from app.core.database import Base, get_db
from app.main import app


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture()
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override
    monkeypatch.setattr(auth_module, "_bootstrap_completed", False)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_bootstrap_missing_secret_returns_404(client, monkeypatch):
    monkeypatch.delenv("BOOTSTRAP_SECRET", raising=False)
    resp = client.post("/api/v1/auth/bootstrap-demo-users")
    assert resp.status_code == 404


def test_bootstrap_invalid_secret_returns_403(client, monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_SECRET", "super-secret")
    resp = client.post(
        "/api/v1/auth/bootstrap-demo-users",
        headers={"X-Bootstrap-Secret": "wrong-secret"},
    )
    assert resp.status_code == 403


def test_bootstrap_missing_passwords_returns_422_and_allows_retry(client, monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_SECRET", "super-secret")
    monkeypatch.delenv("DEMO_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_MANAGER_PASSWORD", raising=False)

    resp1 = client.post(
        "/api/v1/auth/bootstrap-demo-users",
        headers={"X-Bootstrap-Secret": "super-secret"},
    )
    assert resp1.status_code == 422

    # Now set passwords and succeed on retry
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "AdminPass!123")
    monkeypatch.setenv("DEMO_MANAGER_PASSWORD", "ManagerPass!123")
    resp2 = client.post(
        "/api/v1/auth/bootstrap-demo-users",
        headers={"X-Bootstrap-Secret": "super-secret"},
    )
    assert resp2.status_code == 200
    data = resp2.json()
    assert len(data["accounts"]) == 2
    assert all(a["verified"] is True for a in data["accounts"])

    # Repeated execution must be rejected (409)
    resp3 = client.post(
        "/api/v1/auth/bootstrap-demo-users",
        headers={"X-Bootstrap-Secret": "super-secret"},
    )
    assert resp3.status_code == 409
