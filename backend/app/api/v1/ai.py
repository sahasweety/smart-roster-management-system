from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.organization import User
from app.services.ai.intelligence import (
    ask_your_roster,
    explain_conflict,
    get_predictive_insights,
    recommend_backups,
)

router = APIRouter(prefix="/ai", tags=["AI Intelligence"])


class ConflictExplainRequest(BaseModel):
    conflict_id: int


class BackupRecommendRequest(BaseModel):
    brand_id: int
    process_id: int
    date: date


class AskRosterRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.post("/explain-conflict")
def api_explain_conflict(
    payload: ConflictExplainRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    return explain_conflict(db, payload.conflict_id)


@router.post("/backup-recommendations")
def api_backup_recommendations(
    payload: BackupRecommendRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    return recommend_backups(db, payload.brand_id, payload.process_id, payload.date)


@router.get("/predictive-insights")
def api_predictive_insights(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    days: int = Query(default=30, ge=7, le=60),
):
    return get_predictive_insights(db, start_date=date(2026, 12, 18), days=days)


@router.post("/ask")
def api_ask_roster(
    payload: AskRosterRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    return ask_your_roster(db, payload.question)
