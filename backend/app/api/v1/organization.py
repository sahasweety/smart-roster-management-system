from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.organization import Brand, Pod, Process, User
from app.schemas.common import PaginatedResponse
from app.schemas.organization import (
    BrandCreate,
    BrandOut,
    BrandUpdate,
    PodCreate,
    PodOut,
    PodUpdate,
    ProcessCreate,
    ProcessOut,
    ProcessUpdate,
)

router = APIRouter(tags=["Organization"])


# --- Pods ---
@router.get("/pods", response_model=PaginatedResponse[PodOut])
def list_pods(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    q = db.query(Pod)
    return PaginatedResponse(items=q.order_by(Pod.id).offset(offset).limit(limit).all(), total=q.count(), limit=limit, offset=offset)


@router.post("/pods", response_model=PodOut, status_code=status.HTTP_201_CREATED)
def create_pod(
    payload: PodCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    pod = Pod(**payload.model_dump())
    db.add(pod)
    db.commit()
    db.refresh(pod)
    return pod


@router.patch("/pods/{pod_id}", response_model=PodOut)
def update_pod(
    pod_id: int,
    payload: PodUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    pod = db.query(Pod).filter(Pod.id == pod_id).first()
    if not pod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pod not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pod, k, v)
    db.commit()
    db.refresh(pod)
    return pod


@router.get("/pods/{pod_id}/details")
def get_pod_details(
    pod_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    from app.models import Employee, EmployeeBrandProcessAssignment

    pod = db.query(Pod).filter(Pod.id == pod_id).first()
    if not pod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pod not found")

    members = (
        db.query(Employee)
        .filter(Employee.pod_id == pod_id)
        .order_by(Employee.id)
        .all()
    )
    lead = db.query(Employee).filter(Employee.id == pod.lead_id).first() if pod.lead_id else None

    brand_map = {b.id: b for b in db.query(Brand).all()}
    proc_map = {p.id: p for p in db.query(Process).all()}
    member_ids = [m.id for m in members]
    eligs = (
        db.query(EmployeeBrandProcessAssignment)
        .filter(EmployeeBrandProcessAssignment.employee_id.in_(member_ids))
        .all()
        if member_ids
        else []
    )

    brands_by_emp: dict[int, set[str]] = {}
    procs_by_emp: dict[int, set[str]] = {}
    for el in eligs:
        b = brand_map.get(el.brand_id)
        p = proc_map.get(el.process_id)
        if b:
            brands_by_emp.setdefault(el.employee_id, set()).add(b.code)
        if p:
            procs_by_emp.setdefault(el.employee_id, set()).add(p.name)

    return {
        "id": pod.id,
        "name": pod.name,
        "description": pod.description,
        "lead_name": lead.name if lead else None,
        "member_count": len(members),
        "members": [
            {
                "id": m.id,
                "employee_code": m.employee_code,
                "name": m.name,
                "email": m.email,
                "employment_status": m.employment_status,
                "max_processes_per_shift": m.max_processes_per_shift,
                "assigned_brands": sorted(brands_by_emp.get(m.id, set())),
                "assigned_processes": sorted(procs_by_emp.get(m.id, set())),
            }
            for m in members
        ],
    }


# --- Brands ---
@router.get("/brands", response_model=PaginatedResponse[BrandOut])
def list_brands(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    q = db.query(Brand)
    return PaginatedResponse(items=q.order_by(Brand.id).offset(offset).limit(limit).all(), total=q.count(), limit=limit, offset=offset)


@router.post("/brands", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(
    payload: BrandCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    brand = Brand(**payload.model_dump())
    db.add(brand)
    db.commit()
    db.refresh(brand)
    return brand


@router.patch("/brands/{brand_id}", response_model=BrandOut)
def update_brand(
    brand_id: int,
    payload: BrandUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(brand, k, v)
    db.commit()
    db.refresh(brand)
    return brand


@router.get("/brands/{brand_id}/details")
def get_brand_details(
    brand_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    from app.models import (
        CoverageRequirement,
        Employee,
        EmployeeBrandProcessAssignment,
        OperatingCalendar,
        Pod,
        RosterAssignment,
        RosterPeriod,
    )

    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")

    pod_map = {p.id: p.name for p in db.query(Pod).all()}
    emp_map = {e.id: e for e in db.query(Employee).all()}
    proc_map = {p.id: p for p in db.query(Process).all()}

    eligs = (
        db.query(EmployeeBrandProcessAssignment)
        .filter(EmployeeBrandProcessAssignment.brand_id == brand_id)
        .all()
    )
    elig_by_emp: dict[int, set[str]] = {}
    for el in eligs:
        p = proc_map.get(el.process_id)
        if p:
            elig_by_emp.setdefault(el.employee_id, set()).add(p.name)

    eligible_employees = []
    for eid, pnames in elig_by_emp.items():
        e = emp_map.get(eid)
        if e:
            eligible_employees.append(
                {
                    "id": e.id,
                    "employee_code": e.employee_code,
                    "name": e.name,
                    "pod_name": pod_map.get(e.pod_id),
                    "employment_status": e.employment_status,
                    "processes": sorted(pnames),
                }
            )

    latest_period = (
        db.query(RosterPeriod)
        .order_by(RosterPeriod.year.desc(), RosterPeriod.month.desc(), RosterPeriod.version.desc())
        .first()
    )
    sched_by_emp: dict[int, set[str]] = {}
    if latest_period:
        assigns = (
            db.query(RosterAssignment)
            .filter(
                RosterAssignment.roster_period_id == latest_period.id,
                RosterAssignment.brand_id == brand_id,
            )
            .all()
        )
        for a in assigns:
            p = proc_map.get(a.process_id)
            if p:
                sched_by_emp.setdefault(a.employee_id, set()).add(p.name)

    assigned_employees = []
    for eid, pnames in sched_by_emp.items():
        e = emp_map.get(eid)
        if e:
            assigned_employees.append(
                {
                    "id": e.id,
                    "employee_code": e.employee_code,
                    "name": e.name,
                    "pod_name": pod_map.get(e.pod_id),
                    "employment_status": e.employment_status,
                    "processes": sorted(pnames),
                }
            )

    calendars = [
        {
            "id": c.id,
            "process_name": proc_map[c.process_id].name if c.process_id in proc_map else "Brand-wide",
            "calendar_type": c.calendar_type,
            "working_days": c.working_days or [],
            "operates_on_holidays": c.operates_on_holidays,
        }
        for c in db.query(OperatingCalendar).filter(OperatingCalendar.brand_id == brand_id).all()
    ]
    coverage = [
        {
            "id": req.id,
            "process_name": proc_map[req.process_id].name if req.process_id in proc_map else str(req.process_id),
            "min_daily_staff": req.min_daily_staff,
        }
        for req in db.query(CoverageRequirement).filter(CoverageRequirement.brand_id == brand_id).all()
    ]

    return {
        "id": brand.id,
        "name": brand.name,
        "code": brand.code,
        "is_active": brand.is_active,
        "eligible_employees": eligible_employees,
        "assigned_employees": assigned_employees,
        "operating_calendars": calendars,
        "coverage_requirements": coverage,
    }


# --- Processes ---
@router.get("/processes", response_model=PaginatedResponse[ProcessOut])
def list_processes(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    q = db.query(Process)
    return PaginatedResponse(items=q.order_by(Process.id).offset(offset).limit(limit).all(), total=q.count(), limit=limit, offset=offset)


@router.post("/processes", response_model=ProcessOut, status_code=status.HTTP_201_CREATED)
def create_process(
    payload: ProcessCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    proc = Process(**payload.model_dump())
    db.add(proc)
    db.commit()
    db.refresh(proc)
    return proc


@router.patch("/processes/{process_id}", response_model=ProcessOut)
def update_process(
    process_id: int,
    payload: ProcessUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
):
    proc = db.query(Process).filter(Process.id == process_id).first()
    if not proc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Process not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(proc, k, v)
    db.commit()
    db.refresh(proc)
    return proc
