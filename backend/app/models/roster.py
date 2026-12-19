from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RosterPeriod(Base):
    __tablename__ = "roster_periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_version_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("roster_periods.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    is_current_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("month >= 1 AND month <= 12", name="ck_roster_month"),
        CheckConstraint("year >= 2020 AND year <= 2100", name="ck_roster_year"),
        CheckConstraint("version >= 1", name="ck_roster_version"),
        CheckConstraint(
            "status IN ('draft', 'validated', 'published', 'archived')",
            name="ck_roster_status",
        ),
        UniqueConstraint("month", "year", "version", name="uq_roster_month_year_version"),
        Index(
            "uq_current_published_roster",
            "month",
            "year",
            unique=True,
            postgresql_where=text("is_current_published = TRUE"),
            sqlite_where=text("is_current_published = 1"),
        ),
    )


class RosterEmployeeDay(Base):
    """
    Separates employee-level daily availability/rest status from individual
    brand-process allocations to prevent contradictory statuses.
    """

    __tablename__ = "roster_employee_days"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    roster_period_id: Mapped[int] = mapped_column(
        ForeignKey("roster_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    day_status: Mapped[str] = mapped_column(String(20), nullable=False, default="working")
    is_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        UniqueConstraint(
            "roster_period_id", "employee_id", "date", name="uq_roster_emp_day"
        ),
        CheckConstraint(
            "day_status IN ('working', 'weekly_rest', 'leave', 'comp_off', 'unavailable')",
            name="ck_roster_emp_day_status",
        ),
    )


class RosterAssignment(Base):
    """Individual brand-process-shift allocation for an employee on a working day."""

    __tablename__ = "roster_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    roster_period_id: Mapped[int] = mapped_column(
        ForeignKey("roster_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_id: Mapped[int] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shift_definition_id: Mapped[int] = mapped_column(
        ForeignKey("shift_definitions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "roster_period_id",
            "employee_id",
            "brand_id",
            "process_id",
            "date",
            "shift_definition_id",
            name="uq_roster_assignment_slot",
        ),
        Index("ix_ra_brand_process_date", "roster_period_id", "brand_id", "process_id", "date"),
    )


class RosterEditAudit(Base):
    __tablename__ = "roster_edit_audits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    roster_period_id: Mapped[int] = mapped_column(
        ForeignKey("roster_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assignment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("roster_assignments.id", ondelete="SET NULL"), nullable=True
    )
    edited_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    previous_state: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    new_state: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SchedulingConflict(Base):
    __tablename__ = "scheduling_conflicts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    roster_period_id: Mapped[int] = mapped_column(
        ForeignKey("roster_periods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    brand_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=True
    )
    process_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=True
    )
    employee_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=True
    )
    conflict_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="critical")
    is_mandatory_violation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    suggested_resolution: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "severity IN ('critical', 'warning')",
            name="ck_conflict_severity",
        ),
        CheckConstraint(
            "conflict_type IN ("
            "'coverage_gap', 'leave_conflict', 'mandatory_rest_violation', "
            "'weekly_off_preference_miss', 'overlapping_shift', 'capacity_exceeded', "
            "'ineligible_assignment', 'unresolved_rest_boundary'"
            ")",
            name="ck_conflict_type",
        ),
    )


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    roster_period_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("roster_periods.id", ondelete="CASCADE"), nullable=True, index=True
    )
    capability: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
