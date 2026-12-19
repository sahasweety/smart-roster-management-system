from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.calendar import (
    CompOff,
    CoverageRequirement,
    EmployeeAvailability,
    LeaveRequest,
    OperatingCalendar,
    PublicHoliday,
    ShiftDefinition,
)
from app.models.organization import User
from app.schemas.calendar import (
    AvailabilityOut,
    AvailabilityUpsert,
    CompOffCreate,
    CompOffOut,
    CoverageRequirementOut,
    CoverageRequirementUpsert,
    LeaveRequestCreate,
    LeaveRequestOut,
    LeaveStatusUpdate,
    OperatingCalendarOut,
    OperatingCalendarUpsert,
    PublicHolidayCreate,
    PublicHolidayOut,
    ShiftDefinitionCreate,
    ShiftDefinitionOut,
)
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["Calendars & Availability"])


# --- Shift Definitions ---
@router.get("/shifts", response_model=list[ShiftDefinitionOut])
def list_shifts(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    return db.query(ShiftDefinition).order_by(ShiftDefinition.id).all()


@router.post("/shifts", response_model=ShiftDefinitionOut, status_code=status.HTTP_201_CREATED)
def create_shift(
    payload: ShiftDefinitionCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    shift = ShiftDefinition(**payload.model_dump())
    db.add(shift)
    db.commit()
    db.refresh(shift)
    return shift


# --- Operating Calendars ---
@router.get("/operating-calendars", response_model=list[OperatingCalendarOut])
def list_operating_calendars(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    brand_id: Optional[int] = None,
):
    q = db.query(OperatingCalendar)
    if brand_id is not None:
        q = q.filter(OperatingCalendar.brand_id == brand_id)
    return q.all()


@router.put("/operating-calendars", response_model=OperatingCalendarOut)
def upsert_operating_calendar(
    payload: OperatingCalendarUpsert,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    q = db.query(OperatingCalendar).filter(OperatingCalendar.brand_id == payload.brand_id)
    if payload.process_id is None:
        q = q.filter(OperatingCalendar.process_id.is_(None))
    else:
        q = q.filter(OperatingCalendar.process_id == payload.process_id)
    cal = q.first()
    if cal:
        cal.calendar_type = payload.calendar_type
        cal.working_days = payload.working_days
        cal.operates_on_holidays = payload.operates_on_holidays
    else:
        cal = OperatingCalendar(**payload.model_dump())
        db.add(cal)
    db.commit()
    db.refresh(cal)
    return cal


# --- Coverage Requirements ---
@router.get("/coverage-requirements", response_model=list[CoverageRequirementOut])
def list_coverage_requirements(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    brand_id: Optional[int] = None,
):
    q = db.query(CoverageRequirement)
    if brand_id is not None:
        q = q.filter(CoverageRequirement.brand_id == brand_id)
    return q.all()


@router.put("/coverage-requirements", response_model=CoverageRequirementOut)
def upsert_coverage_requirement(
    payload: CoverageRequirementUpsert,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    req = (
        db.query(CoverageRequirement)
        .filter(
            CoverageRequirement.brand_id == payload.brand_id,
            CoverageRequirement.process_id == payload.process_id,
        )
        .first()
    )
    if req:
        req.min_daily_staff = payload.min_daily_staff
        req.priority_weight = payload.priority_weight
    else:
        req = CoverageRequirement(**payload.model_dump())
        db.add(req)
    db.commit()
    db.refresh(req)
    return req


# --- Public Holidays ---
@router.get("/holidays", response_model=list[PublicHolidayOut])
def list_holidays(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    return db.query(PublicHoliday).order_by(PublicHoliday.date).all()


@router.post("/holidays", response_model=PublicHolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    payload: PublicHolidayCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    holiday = PublicHoliday(**payload.model_dump())
    db.add(holiday)
    db.commit()
    db.refresh(holiday)
    return holiday


# --- Leaves ---
@router.get("/leaves", response_model=PaginatedResponse[LeaveRequestOut])
def list_leaves(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    employee_id: Optional[int] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    q = db.query(LeaveRequest)
    if employee_id is not None:
        q = q.filter(LeaveRequest.employee_id == employee_id)
    if status_filter is not None:
        q = q.filter(LeaveRequest.status == status_filter)
    return PaginatedResponse(
        items=q.order_by(LeaveRequest.start_date.desc()).offset(offset).limit(limit).all(),
        total=q.count(),
        limit=limit,
        offset=offset,
    )


@router.post("/leaves", response_model=LeaveRequestOut, status_code=status.HTTP_201_CREATED)
def create_leave(
    payload: LeaveRequestCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    leave = LeaveRequest(**payload.model_dump(), status="pending")
    if payload.end_date < payload.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="End date must be on or after start date.",
        )
    overlap = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.employee_id == payload.employee_id,
            LeaveRequest.status.in_(["pending", "approved"]),
            LeaveRequest.start_date <= payload.end_date,
            LeaveRequest.end_date >= payload.start_date,
        )
        .first()
    )
    if overlap:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Employee already has a pending or approved leave overlapping these dates.",
        )
    db.add(leave)
    db.commit()
    db.refresh(leave)
    return leave


@router.patch("/leaves/{leave_id}/status", response_model=LeaveRequestOut)
def update_leave_status(
    leave_id: int,
    payload: LeaveStatusUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    leave = db.query(LeaveRequest).filter(LeaveRequest.id == leave_id).first()
    if not leave:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Leave request not found")
    leave.status = payload.status
    leave.approved_by = current_user.id
    db.commit()
    db.refresh(leave)
    return leave


# --- Comp-offs & Availability ---
@router.get("/comp-offs", response_model=list[CompOffOut])
def list_comp_offs(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    employee_id: Optional[int] = None,
):
    q = db.query(CompOff)
    if employee_id is not None:
        q = q.filter(CompOff.employee_id == employee_id)
    return q.all()


@router.post("/comp-offs", response_model=CompOffOut, status_code=status.HTTP_201_CREATED)
def create_comp_off(
    payload: CompOffCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    co = CompOff(**payload.model_dump())
    db.add(co)
    db.commit()
    db.refresh(co)
    return co


@router.put("/availability", response_model=AvailabilityOut)
def upsert_availability(
    payload: AvailabilityUpsert,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    avail = (
        db.query(EmployeeAvailability)
        .filter(
            EmployeeAvailability.employee_id == payload.employee_id,
            EmployeeAvailability.date == payload.date,
        )
        .first()
    )
    if avail:
        avail.is_available = payload.is_available
        avail.reason = payload.reason
    else:
        avail = EmployeeAvailability(**payload.model_dump())
        db.add(avail)
    db.commit()
    db.refresh(avail)
    return avail


@router.get("/availability", response_model=list[AvailabilityOut])
def list_availability(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    employee_id: Optional[int] = None,
):
    q = db.query(EmployeeAvailability)
    if employee_id is not None:
        q = q.filter(EmployeeAvailability.employee_id == employee_id)
    return q.order_by(EmployeeAvailability.date.desc()).all()


@router.patch("/comp-offs/{comp_off_id}/use", response_model=CompOffOut)
def use_comp_off(
    comp_off_id: int,
    used_date: str,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    from datetime import date as date_cls

    co = db.query(CompOff).filter(CompOff.id == comp_off_id).first()
    if not co:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comp-off not found")
    if co.status != "available":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Comp-off is already '{co.status}' and cannot be used.",
        )
    co.used_date = date_cls.fromisoformat(used_date)
    co.status = "used"
    db.commit()
    db.refresh(co)
    return co


@router.get("/weekly-offs")
def list_weekly_offs(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    from app.models import Employee, PreferredWeeklyOff

    emps = db.query(Employee).filter(Employee.employment_status == "active").order_by(Employee.id).all()
    prefs = {p.employee_id: p.day_of_week for p in db.query(PreferredWeeklyOff).all()}
    return [
        {
            "employee_id": e.id,
            "employee_code": e.employee_code,
            "name": e.name,
            "mandatory_rest_days_per_week": e.mandatory_rest_days_per_week,
            "preferred_day_of_week": prefs.get(e.id),
        }
        for e in emps
    ]


@router.put("/weekly-offs/{employee_id}")
def upsert_weekly_off(
    employee_id: int,
    preferred_day_of_week: int,
    mandatory_rest_days_per_week: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
):
    from app.models import Employee, PreferredWeeklyOff

    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    if mandatory_rest_days_per_week < 1 or mandatory_rest_days_per_week > 3:
        raise HTTPException(status_code=422, detail="Mandatory rest days must be between 1 and 3.")
    if preferred_day_of_week < 0 or preferred_day_of_week > 6:
        raise HTTPException(status_code=422, detail="Preferred day of week must be 0-6.")

    emp.mandatory_rest_days_per_week = mandatory_rest_days_per_week
    pref = db.query(PreferredWeeklyOff).filter(PreferredWeeklyOff.employee_id == employee_id).first()
    if pref:
        pref.day_of_week = preferred_day_of_week
    else:
        db.add(PreferredWeeklyOff(employee_id=employee_id, day_of_week=preferred_day_of_week))
    db.commit()
    return {
        "employee_id": emp.id,
        "mandatory_rest_days_per_week": emp.mandatory_rest_days_per_week,
        "preferred_day_of_week": preferred_day_of_week,
    }
