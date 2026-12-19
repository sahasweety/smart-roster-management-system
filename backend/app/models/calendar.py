from datetime import date, datetime, time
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
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ShiftDefinition(Base):
    __tablename__ = "shift_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    is_overnight: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_concurrent_processes: Mapped[int] = mapped_column(Integer, nullable=False, default=2)

    __table_args__ = (
        CheckConstraint("max_concurrent_processes >= 1", name="ck_shift_def_max_processes"),
    )


class OperatingCalendar(Base):
    """
    Operating calendar for a brand (process_id IS NULL) or specific brand+process.
    Precedence: process-specific calendar overrides brand-level calendar when present.
    """

    __tablename__ = "operating_calendars"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=True, index=True
    )
    calendar_type: Mapped[str] = mapped_column(String(40), nullable=False, default="365_days")
    working_days: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=lambda: [0, 1, 2, 3, 4, 5, 6]
    )
    operates_on_holidays: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint(
            "calendar_type IN ('365_days', 'exclude_public_holidays', 'exclude_sundays_and_holidays', 'custom')",
            name="ck_operating_calendar_type",
        ),
        Index(
            "uq_operating_cal_brand_only",
            "brand_id",
            unique=True,
            postgresql_where=text("process_id IS NULL"),
            sqlite_where=text("process_id IS NULL"),
        ),
        Index(
            "uq_operating_cal_brand_process",
            "brand_id",
            "process_id",
            unique=True,
            postgresql_where=text("process_id IS NOT NULL"),
            sqlite_where=text("process_id IS NOT NULL"),
        ),
    )


class CoverageRequirement(Base):
    __tablename__ = "coverage_requirements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    process_id: Mapped[int] = mapped_column(
        ForeignKey("processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    min_daily_staff: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    priority_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("brand_id", "process_id", name="uq_coverage_brand_process"),
        CheckConstraint("min_daily_staff >= 0", name="ck_coverage_min_staff"),
        CheckConstraint("priority_weight >= 1", name="ck_coverage_priority"),
    )


class PublicHoliday(Base):
    __tablename__ = "public_holidays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str] = mapped_column(String(50), nullable=False, default="IN")


class MandatoryWeeklyRest(Base):
    __tablename__ = "mandatory_weekly_rest"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    min_rest_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    __table_args__ = (
        CheckConstraint("min_rest_days >= 1 AND min_rest_days <= 3", name="ck_mandatory_rest_days"),
    )


class PreferredWeeklyOff(Base):
    __tablename__ = "preferred_weekly_offs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_preferred_off_dow"),
    )


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    leave_type: Mapped[str] = mapped_column(String(30), nullable=False, default="planned")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approved_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_date_range"),
        CheckConstraint(
            "leave_type IN ('planned', 'sick', 'casual', 'emergency')",
            name="ck_leave_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_leave_status",
        ),
    )


class CompOff(Base):
    __tablename__ = "comp_offs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    earned_date: Mapped[date] = mapped_column(Date, nullable=False)
    used_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available")

    __table_args__ = (
        CheckConstraint(
            "status IN ('available', 'used', 'expired')",
            name="ck_comp_off_status",
        ),
    )


class EmployeeAvailability(Base):
    __tablename__ = "employee_availability"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        UniqueConstraint("employee_id", "date", name="uq_emp_availability_date"),
    )
