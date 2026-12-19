from datetime import date, time
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ShiftDefinitionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=2, max_length=30)
    start_time: time
    end_time: time
    is_overnight: bool = False
    max_concurrent_processes: int = Field(default=2, ge=1)


class ShiftDefinitionOut(ShiftDefinitionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class OperatingCalendarUpsert(BaseModel):
    brand_id: int
    process_id: Optional[int] = None
    calendar_type: Literal[
        "365_days", "exclude_public_holidays", "exclude_sundays_and_holidays", "custom"
    ] = "365_days"
    working_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    operates_on_holidays: bool = True


class OperatingCalendarOut(OperatingCalendarUpsert):
    model_config = ConfigDict(from_attributes=True)
    id: int


class CoverageRequirementUpsert(BaseModel):
    brand_id: int
    process_id: int
    min_daily_staff: int = Field(default=1, ge=0)
    priority_weight: int = Field(default=1, ge=1)


class CoverageRequirementOut(CoverageRequirementUpsert):
    model_config = ConfigDict(from_attributes=True)
    id: int


class PublicHolidayCreate(BaseModel):
    date: date
    name: str = Field(min_length=2, max_length=120)
    region: str = "IN"


class PublicHolidayOut(PublicHolidayCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class LeaveRequestCreate(BaseModel):
    employee_id: int
    start_date: date
    end_date: date
    leave_type: Literal["planned", "sick", "casual", "emergency"] = "planned"
    reason: Optional[str] = Field(default=None, max_length=255)


class LeaveStatusUpdate(BaseModel):
    status: Literal["approved", "rejected"]


class LeaveRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    start_date: date
    end_date: date
    leave_type: str
    status: str
    reason: Optional[str]
    approved_by: Optional[int]


class CompOffCreate(BaseModel):
    employee_id: int
    earned_date: date
    used_date: Optional[date] = None
    status: Literal["available", "used", "expired"] = "available"


class CompOffOut(CompOffCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class AvailabilityUpsert(BaseModel):
    employee_id: int
    date: date
    is_available: bool = True
    reason: Optional[str] = Field(default=None, max_length=255)


class AvailabilityOut(AvailabilityUpsert):
    model_config = ConfigDict(from_attributes=True)
    id: int
