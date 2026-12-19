from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PodCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    lead_id: Optional[int] = None


class PodUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    lead_id: Optional[int] = None


class PodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str]
    lead_id: Optional[int]


class BrandCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30)
    is_active: bool = True


class BrandUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    is_active: Optional[bool] = None


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    is_active: bool


class ProcessCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30)
    default_min_staffing: int = Field(default=1, ge=0)
    operating_rules: dict = Field(default_factory=dict)


class ProcessUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    default_min_staffing: Optional[int] = Field(default=None, ge=0)
    operating_rules: Optional[dict] = None


class ProcessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    default_min_staffing: int
    operating_rules: dict


class EmployeeAssignmentInput(BaseModel):
    brand_id: int
    process_id: int
    is_primary: bool = True
    proficiency_level: Literal["primary", "backup", "trainee"] = "primary"


class EmployeeAssignmentOut(EmployeeAssignmentInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int


class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    pod_id: Optional[int] = None
    employment_status: Literal["active", "inactive", "on_notice"] = "active"
    max_processes_per_shift: int = Field(default=2, ge=1)
    mandatory_rest_days_per_week: int = Field(default=1, ge=1, le=3)
    skills: list[str] = Field(default_factory=list)


class EmployeeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    pod_id: Optional[int] = None
    employment_status: Optional[Literal["active", "inactive", "on_notice"]] = None
    max_processes_per_shift: Optional[int] = Field(default=None, ge=1)
    mandatory_rest_days_per_week: Optional[int] = Field(default=None, ge=1, le=3)
    skills: Optional[list[str]] = None


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_code: str
    name: str
    email: EmailStr
    pod_id: Optional[int]
    employment_status: str
    max_processes_per_shift: int
    mandatory_rest_days_per_week: int
    skills: list
