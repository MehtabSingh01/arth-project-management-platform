from datetime import datetime

from pydantic import BaseModel

from app.schemas.user import UserBrief


class AttachmentOut(BaseModel):
    id: int
    task_id: int
    filename: str
    content_type: str
    size: int
    uploader: UserBrief | None
    created_at: datetime
    can_delete: bool = False
