from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.v1.auth as auth_module
from app.core.database import Base, get_db
from app.core.security import hash_password, verify_password
from app.main import app
from app.models.organization import Pod, User


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture()
def client_and_session(monkeypatch):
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
    monkeypatch.setattr(auth_module, "_bootstrap_data_completed", False)
    with TestClient(app) as c:
        yield c, Session
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_bootstrap_data_preserves_users_and_rejects_repeat(client_and_session, monkeypatch):
    client, Session = client_and_session
    monkeypatch.setenv("BOOTSTRAP_DATA_SECRET", "data-secret")

    # Pre-create both demo users with real bcrypt hashes
    db = Session()
    admin_hash = hash_password("RealAdmin!123")
    mgr_hash = hash_password("RealMgr!123")
    db.add_all([
        User(email="ops.director@rosterflow.io", full_name="Ananya Sharma", hashed_password=admin_hash, role="admin"),
        User(email="manager@rosterflow.io", full_name="Rohan Verma", hashed_password=mgr_hash, role="ops_manager"),
    ])
    db.commit()
    db.close()

    resp = client.post(
        "/api/v1/auth/bootstrap-demo-data",
        headers={"X-Bootstrap-Secret": "data-secret"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["employees"] == 36
    assert data["brands"] == 15

    # Verify existing user hashes were preserved
    db = Session()
    admin = db.query(User).filter_by(email="ops.director@rosterflow.io").one()
    assert verify_password("RealAdmin!123", admin.hashed_password)
    db.close()

    # Repeated execution rejected (409)
    resp2 = client.post(
        "/api/v1/auth/bootstrap-demo-data",
        headers={"X-Bootstrap-Secret": "data-secret"},
    )
    assert resp2.status_code == 409


def test_bootstrap_data_rejects_partial_state_without_changes(client_and_session, monkeypatch):
    client, Session = client_and_session
    monkeypatch.setenv("BOOTSTRAP_DATA_SECRET", "data-secret")

    db = Session()
    db.add(Pod(name="Existing Pod"))
    db.commit()
    db.close()

    resp = client.post(
        "/api/v1/auth/bootstrap-demo-data",
        headers={"X-Bootstrap-Secret": "data-secret"},
    )
    assert resp.status_code == 422

    db = Session()
    assert db.query(Pod).count() == 1
    db.close()


def test_bootstrap_data_rolls_back_on_failure(client_and_session, monkeypatch):
    from sqlalchemy.orm import Session as SASession
    from app.models.organization import Employee

    client, Session = client_and_session
    monkeypatch.setenv("BOOTSTRAP_DATA_SECRET", "data-secret")

    def _fail_commit(self):
        raise RuntimeError("Simulated DB commit failure")
    monkeypatch.setattr(SASession, "commit", _fail_commit)

    with pytest.raises(RuntimeError):
        client.post(
            "/api/v1/auth/bootstrap-demo-data",
            headers={"X-Bootstrap-Secret": "data-secret"},
        )

    monkeypatch.undo()
    db = Session()
    assert db.query(Employee).count() == 0
    assert db.query(Pod).count() == 0
    db.close()
