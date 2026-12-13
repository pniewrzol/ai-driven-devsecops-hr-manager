from datetime import date, datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EmployeeIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)


class EmployeeOut(EmployeeIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    manager_account_id: int | None = None


class LeaveType(str, Enum):
    VACATION = "VACATION"
    SICK = "SICK"
    OTHER = "OTHER"
    REMOTE_WORK = "REMOTE_WORK"


class LeaveIn(BaseModel):
    employee_id: int = Field(gt=0)
    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class LeaveStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    CANCELLED = "CANCELLED"


class StatusPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: LeaveStatus
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("status")
    @classmethod
    def final_status_only(cls, value: LeaveStatus) -> LeaveStatus:
        if value not in (LeaveStatus.APPROVED, LeaveStatus.REJECTED):
            raise ValueError("Only APPROVED or REJECTED are valid status updates")
        return value


class LeaveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    employee_id: int
    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: str | None
    status: LeaveStatus
    created_at: datetime


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    leave_id: int
    original_filename: str
    uploaded_at: datetime

class CancellationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=1000)

class CancellationDecision(CancellationIn):
    accept: bool = Field(strict=True)
