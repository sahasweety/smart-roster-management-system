from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.organization import Employee, User
from app.models.roster import (
    RosterAssignment,
    RosterEditAudit,
    RosterEmployeeDay,
    RosterPeriod,
    SchedulingConflict,
)
from app.schemas.roster import (
    RosterAssignmentCreate,
    RosterAssignmentOut,
    RosterEditAuditOut,
    RosterEmployeeDayOut,
    RosterEmployeeDayUpsert,
    RosterGenerateRequest,
    RosterGenerationOut,
    RosterPeriodCreate,
    RosterPeriodOut,
    RosterRegenerateRequest,
    SchedulingConflictOut,
)
from app.services.roster_validation import validate_assignment_candidate, validate_roster_period
from app.services.scheduling.engine import (
    generate_monthly_roster,
    publish_roster_period,
    regenerate_affected_roster,
)

router = APIRouter(prefix="/rosters", tags=["Rosters"])


@router.get("/versions", response_model=list[RosterPeriodOut])
def list_roster_versions(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    month: Optional[int] = Query(default=None, ge=1, le=12),
    year: Optional[int] = Query(default=None, ge=2020, le=2100),
):
    q = db.query(RosterPeriod)
    if month is not None:
        q = q.filter(RosterPeriod.month == month)
    if year is not None:
        q = q.filter(RosterPeriod.year == year)
    return q.order_by(RosterPeriod.year.desc(), RosterPeriod.month.desc(), RosterPeriod.version.desc()).all()


@router.post("/draft", response_model=RosterPeriodOut, status_code=status.HTTP_201_CREATED)
def create_draft_roster(
    payload: RosterPeriodCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    max_ver = (
        db.query(func.max(RosterPeriod.version))
        .filter(RosterPeriod.month == payload.month, RosterPeriod.year == payload.year)
        .scalar()
        or 0
    )
    period = RosterPeriod(
        month=payload.month,
        year=payload.year,
        version=max_ver + 1,
        status="draft",
        is_current_published=False,
    )
    db.add(period)
    db.commit()
    db.refresh(period)
    return period


@router.get("/{roster_period_id}/assignments", response_model=list[RosterAssignmentOut])
def list_roster_assignments(
    roster_period_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    employee_id: Optional[int] = None,
    pod_id: Optional[int] = None,
    brand_id: Optional[int] = None,
    process_id: Optional[int] = None,
):
    q = db.query(RosterAssignment).filter(RosterAssignment.roster_period_id == roster_period_id)
    if employee_id is not None:
        q = q.filter(RosterAssignment.employee_id == employee_id)
    if brand_id is not None:
        q = q.filter(RosterAssignment.brand_id == brand_id)
    if process_id is not None:
        q = q.filter(RosterAssignment.process_id == process_id)
    if pod_id is not None:
        q = q.join(Employee, Employee.id == RosterAssignment.employee_id).filter(Employee.pod_id == pod_id)
    return q.order_by(RosterAssignment.date, RosterAssignment.employee_id).all()


@router.post("/{roster_period_id}/assignments", response_model=RosterAssignmentOut, status_code=status.HTTP_201_CREATED)
def add_manual_assignment(
    roster_period_id: int,
    payload: RosterAssignmentCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    period = db.query(RosterPeriod).filter(RosterPeriod.id == roster_period_id).first()
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roster period not found")

    validate_assignment_candidate(
        db=db,
        roster_period_id=roster_period_id,
        employee_id=payload.employee_id,
        brand_id=payload.brand_id,
        process_id=payload.process_id,
        shift_definition_id=payload.shift_definition_id,
        target_date=payload.date,
    )

    assignment = RosterAssignment(
        roster_period_id=roster_period_id,
        employee_id=payload.employee_id,
        brand_id=payload.brand_id,
        process_id=payload.process_id,
        shift_definition_id=payload.shift_definition_id,
        date=payload.date,
        is_manual_override=True,
    )
    db.add(assignment)
    db.flush()

    db.add(
        RosterEditAudit(
            roster_period_id=roster_period_id,
            assignment_id=assignment.id,
            edited_by=current_user.id,
            previous_state={},
            new_state={
                "employee_id": payload.employee_id,
                "brand_id": payload.brand_id,
                "process_id": payload.process_id,
                "shift_definition_id": payload.shift_definition_id,
                "date": payload.date.isoformat(),
            },
            reason=payload.reason,
        )
    )
    db.commit()
    db.refresh(assignment)
    return assignment


@router.put("/{roster_period_id}/employee-day", response_model=RosterEmployeeDayOut)
def set_employee_day_status(
    roster_period_id: int,
    payload: RosterEmployeeDayUpsert,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    emp_day = (
        db.query(RosterEmployeeDay)
        .filter(
            RosterEmployeeDay.roster_period_id == roster_period_id,
            RosterEmployeeDay.employee_id == payload.employee_id,
            RosterEmployeeDay.date == payload.date,
        )
        .first()
    )
    if emp_day:
        emp_day.day_status = payload.day_status
        emp_day.is_manual_override = True
    else:
        emp_day = RosterEmployeeDay(
            roster_period_id=roster_period_id,
            employee_id=payload.employee_id,
            date=payload.date,
            day_status=payload.day_status,
            is_manual_override=True,
        )
        db.add(emp_day)
    db.commit()
    db.refresh(emp_day)
    return emp_day


@router.post("/{roster_period_id}/validate", response_model=list[SchedulingConflictOut])
def validate_roster(
    roster_period_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    if not db.query(RosterPeriod).filter(RosterPeriod.id == roster_period_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roster period not found")
    return validate_roster_period(db, roster_period_id)


@router.get("/{roster_period_id}/conflicts")
def list_roster_conflicts(
    roster_period_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    severity: Optional[str] = None,
    conflict_type: Optional[str] = None,
    brand_id: Optional[int] = None,
    process_id: Optional[int] = None,
    employee_id: Optional[int] = None,
    is_resolved: Optional[bool] = None,
    search: Optional[str] = None,
):
    from app.models import Brand, CoverageRequirement, Process
    from sqlalchemy import func

    all_rows = (
        db.query(SchedulingConflict)
        .filter(SchedulingConflict.roster_period_id == roster_period_id)
        .order_by(SchedulingConflict.is_mandatory_violation.desc(), SchedulingConflict.date)
        .all()
    )

    brand_map = {b.id: b for b in db.query(Brand).all()}
    proc_map = {p.id: p for p in db.query(Process).all()}
    emp_map = {e.id: e for e in db.query(Employee).all()}
    cov_map = {
        (c.brand_id, c.process_id): c.min_daily_staff
        for c in db.query(CoverageRequirement).all()
    }

    # Precompute actual unique coverage per (brand_id, process_id, date)
    actual_rows = (
        db.query(
            RosterAssignment.brand_id,
            RosterAssignment.process_id,
            RosterAssignment.date,
            func.count(func.distinct(RosterAssignment.employee_id)),
        )
        .filter(RosterAssignment.roster_period_id == roster_period_id)
        .group_by(RosterAssignment.brand_id, RosterAssignment.process_id, RosterAssignment.date)
        .all()
    )
    actual_map = {(r[0], r[1], r[2]): r[3] for r in actual_rows}

    summary = {
        "total_active": sum(1 for r in all_rows if not r.is_resolved),
        "critical": sum(1 for r in all_rows if not r.is_resolved and r.severity == "critical"),
        "warning": sum(1 for r in all_rows if not r.is_resolved and r.severity == "warning"),
        "resolved": sum(1 for r in all_rows if r.is_resolved),
    }

    items = []
    q_lower = search.lower().strip() if search else None
    for r in all_rows:
        if severity and r.severity != severity:
            continue
        if conflict_type and r.conflict_type != conflict_type:
            continue
        if brand_id is not None and r.brand_id != brand_id:
            continue
        if process_id is not None and r.process_id != process_id:
            continue
        if employee_id is not None and r.employee_id != employee_id:
            continue
        if is_resolved is not None and r.is_resolved != is_resolved:
            continue

        b = brand_map.get(r.brand_id) if r.brand_id else None
        p = proc_map.get(r.process_id) if r.process_id else None
        e = emp_map.get(r.employee_id) if r.employee_id else None
        req_cov = cov_map.get((r.brand_id, r.process_id)) if (r.brand_id and r.process_id) else None
        act_cov = actual_map.get((r.brand_id, r.process_id, r.date), 0) if (r.brand_id and r.process_id) else None

        if q_lower:
            haystack = " ".join(
                filter(
                    None,
                    [
                        r.description,
                        r.conflict_type,
                        b.name if b else None,
                        b.code if b else None,
                        p.name if p else None,
                        e.name if e else None,
                    ],
                )
            ).lower()
            if q_lower not in haystack:
                continue

        items.append(
            {
                "id": r.id,
                "roster_period_id": r.roster_period_id,
                "date": r.date.isoformat(),
                "brand_id": r.brand_id,
                "brand_name": b.name if b else None,
                "brand_code": b.code if b else None,
                "process_id": r.process_id,
                "process_name": p.name if p else None,
                "process_code": p.code if p else None,
                "employee_id": r.employee_id,
                "employee_name": e.name if e else None,
                "required_coverage": req_cov,
                "actual_coverage": act_cov,
                "conflict_type": r.conflict_type,
                "severity": r.severity,
                "is_mandatory_violation": r.is_mandatory_violation,
                "description": r.description,
                "suggested_resolution": r.suggested_resolution,
                "is_resolved": r.is_resolved,
            }
        )

    return {"summary": summary, "items": items}


@router.post("/conflicts/{conflict_id}/resolve")
def resolve_conflict(
    conflict_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    c = db.query(SchedulingConflict).filter(SchedulingConflict.id == conflict_id).first()
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found")
    if c.is_mandatory_violation:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Mandatory violations cannot be manually marked resolved; fix the underlying roster assignment and revalidate.",
        )
    c.is_resolved = True
    db.commit()
    return {"id": c.id, "is_resolved": c.is_resolved}


@router.get("/{roster_period_id}/audit-trail", response_model=list[RosterEditAuditOut])
def get_roster_audit_trail(
    roster_period_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    return (
        db.query(RosterEditAudit)
        .filter(RosterEditAudit.roster_period_id == roster_period_id)
        .order_by(RosterEditAudit.created_at.desc())
        .all()
    )


@router.post("/generate", response_model=RosterGenerationOut, status_code=status.HTTP_201_CREATED)
def generate_roster(
    payload: RosterGenerateRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    res = generate_monthly_roster(db, month=payload.month, year=payload.year)
    return RosterGenerationOut(
        roster_period=res.roster_period,
        solver_status=res.solver_status,
        used_fallback=res.used_fallback,
        execution_time_ms=res.execution_time_ms,
        total_assignments=res.total_assignments,
        mandatory_conflicts=res.mandatory_conflicts,
        warning_conflicts=res.warning_conflicts,
    )


@router.post("/{roster_period_id}/regenerate-affected", response_model=RosterGenerationOut)
def regenerate_affected(
    roster_period_id: int,
    payload: RosterRegenerateRequest,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    res = regenerate_affected_roster(
        db,
        roster_period_id=roster_period_id,
        affected_dates=payload.affected_dates,
        preserve_manual_overrides=payload.preserve_manual_overrides,
    )
    return RosterGenerationOut(
        roster_period=res.roster_period,
        solver_status=res.solver_status,
        used_fallback=res.used_fallback,
        execution_time_ms=res.execution_time_ms,
        total_assignments=res.total_assignments,
        mandatory_conflicts=res.mandatory_conflicts,
        warning_conflicts=res.warning_conflicts,
    )


@router.post("/{roster_period_id}/publish", response_model=RosterPeriodOut)
def publish_roster(
    roster_period_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    return publish_roster_period(db, roster_period_id)
