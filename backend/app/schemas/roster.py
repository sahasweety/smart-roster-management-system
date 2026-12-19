from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class RosterPeriodCreate(BaseModel):
    month: int = Field(ge=1, le=12)
    year: int = Field(ge=2020, le=2100)


class RosterPeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    month: int
    year: int
    version: int
    parent_version_id: Optional[int]
    status: str
    is_current_published: bool
    generated_at: Optional[datetime]
    published_at: Optional[datetime]


class RosterAssignmentCreate(BaseModel):
    employee_id: int
    brand_id: int
    process_id: int
    shift_definition_id: int
    date: date
    reason: Optional[str] = Field(default="Manual assignment", max_length=255)


class RosterAssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    roster_period_id: int
    employee_id: int
    brand_id: int
    process_id: int
    shift_definition_id: int
    date: date
    is_manual_override: bool


class RosterEmployeeDayUpsert(BaseModel):
    employee_id: int
    date: date
    day_status: Literal["working", "weekly_rest", "leave", "comp_off", "unavailable"]


class RosterEmployeeDayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    roster_period_id: int
    employee_id: int
    date: date
    day_status: str
    is_manual_override: bool


class RosterEditAuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    roster_period_id: int
    assignment_id: Optional[int]
    edited_by: Optional[int]
    previous_state: dict
    new_state: dict
    reason: Optional[str]
    created_at: datetime


class SchedulingConflictOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    roster_period_id: int
    date: date
    brand_id: Optional[int]
    process_id: Optional[int]
    employee_id: Optional[int]
    conflict_type: str
    severity: str
    is_mandatory_violation: bool
    description: str
    suggested_resolution: Optional[str]
    is_resolved: bool


class RosterGenerateRequest(BaseModel):
    month: int = Field(ge=1, le=12)
    year: int = Field(ge=2020, le=2100)


class RosterRegenerateRequest(BaseModel):
    affected_dates: list[date]
    preserve_manual_overrides: bool = True


class RosterGenerationOut(BaseModel):
    roster_period: RosterPeriodOut
    solver_status: str
    used_fallback: bool
    execution_time_ms: float
    total_assignments: int
    mandatory_conflicts: int
    warning_conflicts: int
