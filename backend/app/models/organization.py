from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="ops_manager")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'ops_manager', 'pod_lead', 'viewer')",
            name="ck_users_role",
        ),
    )


class Pod(Base):
    __tablename__ = "pods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    lead_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL", use_alter=True, name="fk_pods_lead_id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    employees: Mapped[list["Employee"]] = relationship(
        back_populates="pod",
        foreign_keys="Employee.pod_id",
    )
    lead: Mapped[Optional["Employee"]] = relationship(
        foreign_keys=[lead_id],
        post_update=True,
    )


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    pod_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("pods.id", ondelete="SET NULL"), nullable=True, index=True
    )
    employment_status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    max_processes_per_shift: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    mandatory_rest_days_per_week: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    skills: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    pod: Mapped[Optional["Pod"]] = relationship(
        back_populates="employees",
        foreign_keys=[pod_id],
    )
    brand_process_assignments: Mapped[list["EmployeeBrandProcessAssignment"]] = relationship(
        back_populates="employee", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "employment_status IN ('active', 'inactive', 'on_notice')",
            name="ck_employees_status",
        ),
        CheckConstraint("max_processes_per_shift >= 1", name="ck_employees_max_processes"),
        CheckConstraint("mandatory_rest_days_per_week >= 1", name="ck_employees_rest_days"),
    )


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    brand_process_assignments: Mapped[list["EmployeeBrandProcessAssignment"]] = relationship(
        back_populates="brand", cascade="all, delete-orphan"
    )


class Process(Base):
    __tablename__ = "processes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    default_min_staffing: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    operating_rules: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("default_min_staffing >= 0", name="ck_processes_min_staffing"),
    )


class EmployeeBrandProcessAssignment(Base):
    __tablename__ = "employee_brand_process_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_id: Mapped[int] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    proficiency_level: Mapped[str] = mapped_column(String(20), nullable=False, default="primary")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    employee: Mapped["Employee"] = relationship(back_populates="brand_process_assignments")
    brand: Mapped["Brand"] = relationship(back_populates="brand_process_assignments")
    process: Mapped["Process"] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "employee_id",
            "brand_id",
            "process_id",
            name="uq_emp_brand_process",
        ),
        Index("ix_ebpa_brand_process", "brand_id", "process_id"),
        CheckConstraint(
            "proficiency_level IN ('primary', 'backup', 'trainee')",
            name="ck_ebpa_proficiency",
        ),
    )
