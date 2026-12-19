from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.seed.seed_data import seed_database
from app.services.ai.intelligence import (
    ask_your_roster,
    explain_conflict,
    get_predictive_insights,
    recommend_backups,
)
from app.services.scheduling.engine import SolverConfig, generate_monthly_roster


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture()
def seeded_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    seed_database(db)
    yield db
    db.close()
    Base.metadata.drop_all(bind=engine)


def test_all_four_ai_capabilities_grounded(seeded_db):
    # Generate roster to create real conflicts
    res = generate_monthly_roster(
        seeded_db, month=12, year=2026, config=SolverConfig(time_limit_seconds=2.0)
    )
    assert res.mandatory_conflicts >= 1

    # 1. AI Conflict Explainer (with deterministic fallback when no API key)
    from app.models import SchedulingConflict
    conflict = seeded_db.query(SchedulingConflict).first()
    explained = explain_conflict(seeded_db, conflict.id)
    assert explained["conflict_id"] == conflict.id
    assert len(explained["confirmed_facts"]) >= 3
    assert isinstance(explained["used_llm"], bool)

    # 2. Smart Backup Recommendations (2-tier: exact vs cross-brand)
    backups = recommend_backups(seeded_db, brand_id=1, process_id=1, target_date=date(2026, 12, 20))
    assert "assignable_backups" in backups
    assert "reassignment_suggestions" in backups
    for sug in backups["reassignment_suggestions"]:
        assert sug["requires_eligibility_update"] is True
        assert sug["requires_manager_approval"] is True

    # 3. Predictive Staffing Insights
    insights = get_predictive_insights(seeded_db, start_date=date(2026, 12, 18), days=14)
    assert insights["methodology"] == "Deterministic rule-based risk analysis"
    assert insights["total_risks"] >= 1

    # 4. Ask Your Roster (predefined read-only tools + hallucination resistance)
    pod_ans = ask_your_roster(seeded_db, "Show me the pod summary")
    assert pod_ans["tool_used"] == "get_pod_summary"
    assert len(pod_ans["references"]) == 4

    unknown_ans = ask_your_roster(seeded_db, "What is the stock price of DataStraw?")
    assert unknown_ans["tool_used"] == "none"
    assert "unavailable" in unknown_ans["answer"].lower()


def test_llm_provider_timeout_and_fallback(monkeypatch):
    import httpx
    from app.core.config import settings
    from app.services.ai.provider import generate_llm_explanation

    # 1. Missing API keys -> deterministic fallback
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    text, used = generate_llm_explanation("prompt", "fallback-ok")
    assert text == "fallback-ok"
    assert used is False

    # 2. Provider timeout -> deterministic fallback
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-key")

    def _raise_timeout(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(httpx.Client, "post", _raise_timeout)
    text2, used2 = generate_llm_explanation("prompt", "fallback-timeout")
    assert text2 == "fallback-timeout"
    assert used2 is False
