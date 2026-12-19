from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import (
    Brand,
    Employee,
    LeaveRequest,
    Pod,
    Process,
    RosterAssignment,
    RosterPeriod,
    SchedulingConflict,
)
from app.models.organization import User

router = APIRouter(prefix="/overview", tags=["Overview"])


@router.get("/metrics")
def get_overview_metrics(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    month: int = Query(default=12, ge=1, le=12),
    year: int = Query(default=2026, ge=2020, le=2100),
) -> dict:
    total_employees = db.query(Employee).filter(Employee.employment_status == "active").count()
    total_brands = db.query(Brand).filter(Brand.is_active.is_(True)).count()
    total_pods = db.query(Pod).count()
    active_processes = db.query(Process).count()

    period = (
        db.query(RosterPeriod)
        .filter(RosterPeriod.month == month, RosterPeriod.year == year)
        .order_by(RosterPeriod.version.desc())
        .first()
    )
    today = date(year, month, 18)
    working_today = 0
    open_conflicts = 0
    critical_conflicts = 0
    if period:
        working_today = (
            db.query(func.count(func.distinct(RosterAssignment.employee_id)))
            .filter(RosterAssignment.roster_period_id == period.id, RosterAssignment.date == today)
            .scalar()
            or 0
        )
        open_conflicts = (
            db.query(SchedulingConflict)
            .filter(SchedulingConflict.roster_period_id == period.id, SchedulingConflict.is_resolved.is_(False))
            .count()
        )
        critical_conflicts = (
            db.query(SchedulingConflict)
            .filter(
                SchedulingConflict.roster_period_id == period.id,
                SchedulingConflict.is_resolved.is_(False),
                SchedulingConflict.is_mandatory_violation.is_(True),
            )
            .count()
        )

    pending_leaves = db.query(LeaveRequest).filter(LeaveRequest.status == "pending").count()
    on_leave_today = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= today,
            LeaveRequest.end_date >= today,
        )
        .count()
    )

    return {
        "total_employees": total_employees,
        "total_brands": total_brands,
        "total_pods": total_pods,
        "active_processes": active_processes,
        "roster_status": period.status if period else "not_generated",
        "roster_period_id": period.id if period else None,
        "working_today": working_today,
        "on_leave_today": on_leave_today,
        "pending_leaves": pending_leaves,
        "open_conflicts": open_conflicts,
        "critical_conflicts": critical_conflicts,
    }
