from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.user import UserBrief


class ProjectCreate(BaseModel):
    name: str
    description: str = Field(default="", max_length=2000)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not 2 <= len(v) <= 120:
            raise ValueError("Project name must be between 2 and 120 characters")
        return v

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        return v.strip()


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if v is None:
            raise ValueError("Project name cannot be null")
        v = v.strip()
        if not 2 <= len(v) <= 120:
            raise ValueError("Project name must be between 2 and 120 characters")
        return v

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        if v is None:
            raise ValueError("Description cannot be null")
        return v.strip()


class ProjectPermissions(BaseModel):
    """What the *current user* may do. Computed by the PBAC engine, so the UI never re-implements rules."""

    can_update: bool
    can_delete: bool
    can_manage_members: bool
    can_create_task: bool


class ProjectOut(BaseModel):
    id: int
    name: str
    description: str
    owner: UserBrief
    member_count: int
    task_count: int
    completed_task_count: int
    created_at: datetime
    updated_at: datetime
    permissions: ProjectPermissions | None = None


class MemberOut(BaseModel):
    user: UserBrief
    joined_at: datetime
    is_owner: bool


class AddMember(BaseModel):
    user_id: int | None = None
    email: EmailStr | None = None

    @model_validator(mode="after")
    def _one_of(self):
        if self.user_id is None and self.email is None:
            raise ValueError("Provide either user_id or email")
        return self
