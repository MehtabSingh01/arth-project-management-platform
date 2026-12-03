from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas.attachment import AttachmentOut
from app.schemas.common import ApiResponse, ok
from app.services import attachment_service

router = APIRouter(tags=["Attachments"])


@router.post("/api/tasks/{task_id}/attachments", status_code=201, response_model=ApiResponse[AttachmentOut])
def upload_attachment(
    task_id: int, file: UploadFile = File(...),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Attach a file (multipart/form-data, field `file`). Limited by size and extension."""
    return ok(attachment_service.upload(db, user, task_id, file), "File attached")


@router.get("/api/tasks/{task_id}/attachments", response_model=ApiResponse[list[AttachmentOut]])
def list_attachments(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(attachment_service.list_for_task(db, user, task_id))


@router.get("/api/attachments/{attachment_id}/download")
def download_attachment(attachment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    att, path = attachment_service.get_for_download(db, user, attachment_id)
    return FileResponse(
        path, media_type=att.content_type, filename=att.filename,  # Content-Disposition: attachment
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.delete("/api/attachments/{attachment_id}", response_model=ApiResponse[None])
def delete_attachment(attachment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    attachment_service.delete(db, user, attachment_id)
    return ok(None, "Attachment deleted")
