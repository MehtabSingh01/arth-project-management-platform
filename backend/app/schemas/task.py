from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from app.models.enums import TaskPriority, TaskStatus
from app.schemas.user import UserBrief


def _utc(v: datetime | None) -> datetime | None:
    """Store due dates as UTC; naive input is taken to be UTC."""
    if v is None:
        return v
    return v.astimezone(timezone.utc) if v.tzinfo else v.replace(tzinfo=timezone.utc)


def _clean_title(v: str) -> str:
    v = v.strip()
    if not 1 <= len(v) <= 200:
        raise ValueError("Title must be between 1 and 200 characters")
    return v


class TaskCreate(BaseModel):
    title: str
    description: str = Field(default="", max_length=5000)
    assignee_id: int | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: datetime | None = None

    _t = field_validator("title")(_clean_title)
    _d = field_validator("due_date")(_utc)

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        return v.strip()


class TaskReplace(TaskCreate):
    """PUT body: full replacement of the editable fields."""

    status: TaskStatus


class TaskPatch(BaseModel):
    """PATCH body: only the supplied fields change (null assignee/due_date clears them)."""

    title: str | None = None
    description: str | None = Field(default=None, max_length=5000)
    assignee_id: int | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due_date: datetime | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        if v is None:
            raise ValueError("Title cannot be null")
        return _clean_title(v)

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        return v.strip() if v is not None else v

    _d = field_validator("due_date")(_utc)

    @field_validator("priority", "status")
    @classmethod
    def _not_null(cls, v):
        if v is None:
            raise ValueError("This field cannot be null")
        return v


class TaskPermissions(BaseModel):
    can_update: bool
    can_delete: bool


class TaskOut(BaseModel):
    id: int
    project_id: int
    project_name: str
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_date: datetime | None
    creator: UserBrief
    assignee: UserBrief | None
    created_at: datetime
    updated_at: datetime
    permissions: TaskPermissions | None = None
