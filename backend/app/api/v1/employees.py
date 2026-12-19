from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.organization import Employee, EmployeeBrandProcessAssignment, User
from app.schemas.common import PaginatedResponse
from app.schemas.organization import (
    EmployeeAssignmentInput,
    EmployeeAssignmentOut,
    EmployeeCreate,
    EmployeeOut,
    EmployeeUpdate,
)

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.get("", response_model=PaginatedResponse[EmployeeOut])
def list_employees(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    pod_id: Optional[int] = None,
    employment_status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[EmployeeOut]:
    query = db.query(Employee)
    if pod_id is not None:
        query = query.filter(Employee.pod_id == pod_id)
    if employment_status is not None:
        query = query.filter(Employee.employment_status == employment_status)
    if search:
        pattern = f"%{search}%"
        query = query.filter(Employee.name.ilike(pattern) | Employee.employee_code.ilike(pattern))

    total = query.count()
    items = query.order_by(Employee.id).offset(offset).limit(limit).all()
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
) -> Employee:
    if db.query(Employee).filter(
        (Employee.email == payload.email) | (Employee.employee_code == payload.employee_code)
    ).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Employee with this email or code already exists",
        )
    emp = Employee(**payload.model_dump())
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> Employee:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    return emp


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager", "pod_lead"))],
) -> Employee:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(emp, k, v)
    db.commit()
    db.refresh(emp)
    return emp


@router.delete("/{employee_id}", response_model=EmployeeOut)
def deactivate_employee(
    employee_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
) -> Employee:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    emp.employment_status = "inactive"
    db.commit()
    db.refresh(emp)
    return emp


@router.put("/{employee_id}/assignments", response_model=list[EmployeeAssignmentOut])
def replace_employee_assignments(
    employee_id: int,
    assignments: list[EmployeeAssignmentInput],
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_roles("admin", "ops_manager"))],
) -> list[EmployeeBrandProcessAssignment]:
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

    db.query(EmployeeBrandProcessAssignment).filter(
        EmployeeBrandProcessAssignment.employee_id == employee_id
    ).delete()
    new_rows = [
        EmployeeBrandProcessAssignment(employee_id=employee_id, **item.model_dump())
        for item in assignments
    ]
    db.add_all(new_rows)
    db.commit()
    for row in new_rows:
        db.refresh(row)
    return new_rows
