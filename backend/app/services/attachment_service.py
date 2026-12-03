import logging
import mimetypes

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.authorization.policy_engine import authorize, is_allowed
from app.core import storage
from app.core.config import settings
from app.core.exceptions import AppError, BusinessValidationError, NotFoundError
from app.models import Attachment, Task, User
from app.schemas.attachment import AttachmentOut
from app.services import activity_service
from app.services.task_service import get_or_404 as get_task_or_404

logger = logging.getLogger("app.attachments")


class PayloadTooLarge(AppError):
    status_code = 413
    default_message = "File is too large"


def to_out(att: Attachment, user: User) -> AttachmentOut:
    out = AttachmentOut.model_validate(
        {"id": att.id, "task_id": att.task_id, "filename": att.filename, "content_type": att.content_type,
         "size": att.size, "uploader": att.uploader, "created_at": att.created_at},
        from_attributes=True,
    )
    out.can_delete = is_allowed(user, "attachment.delete", att)
    return out


def get_or_404(db: Session, attachment_id: int) -> Attachment:
    att = db.get(Attachment, attachment_id)
    if not att:
        raise NotFoundError("Attachment not found")
    return att


def list_for_task(db: Session, user: User, task_id: int) -> list[AttachmentOut]:
    task = get_task_or_404(db, task_id)
    authorize(user, "attachment.view", task)
    rows = db.scalars(
        select(Attachment).where(Attachment.task_id == task_id)
        .options(joinedload(Attachment.uploader)).order_by(Attachment.created_at.desc(), Attachment.id.desc())
    ).unique().all()
    return [to_out(a, user) for a in rows]


def upload(db: Session, user: User, task_id: int, file: UploadFile) -> AttachmentOut:
    task = get_task_or_404(db, task_id)
    authorize(user, "attachment.upload", task)

    name = storage.clean_filename(file.filename or "")
    ext = storage.extension(name)
    if not name:
        raise BusinessValidationError("Validation failed", [{"field": "file", "message": "A file name is required"}])
    if ext not in storage.allowed_extensions():
        raise BusinessValidationError(
            "Validation failed",
            [{"field": "file", "message": f"File type '.{ext}' is not allowed. Allowed: {', '.join(sorted(storage.allowed_extensions()))}"}],
        )
    try:
        stored, size = storage.save(file)
    except storage.FileTooLarge:
        raise PayloadTooLarge(f"File is larger than the {settings.MAX_UPLOAD_MB} MB limit")
    if size == 0:
        storage.delete_files([stored])
        raise BusinessValidationError("Validation failed", [{"field": "file", "message": "The file is empty"}])

    try:
        att = Attachment(
            task_id=task.id, uploaded_by=user.id, filename=name, stored_name=stored, size=size,
            content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
        )
        db.add(att)
        db.flush()
        ev = activity_service.record(
            db, user, "attachment.added", "task", task.id, f"{user.name} attached \"{name}\" to \"{task.title}\"",
            project_id=task.project_id, details={"attachment_id": att.id, "filename": name, "size": size},
        )
        db.commit()
    except Exception:
        db.rollback()
        storage.delete_files([stored])  # never leave orphaned bytes behind
        raise
    activity_service.after_commit(task.project, ev)
    logger.info("Attachment %s added to task %s by %s (%s bytes)", att.id, task.id, user.id, size)
    return to_out(att, user)


def get_for_download(db: Session, user: User, attachment_id: int) -> tuple[Attachment, str]:
    att = get_or_404(db, attachment_id)
    authorize(user, "attachment.view", att)
    path = storage.path_for(att.stored_name)
    if not path.exists():
        raise NotFoundError("The file is no longer available")
    return att, str(path)


def delete(db: Session, user: User, attachment_id: int) -> None:
    att = get_or_404(db, attachment_id)
    authorize(user, "attachment.delete", att)
    task, stored, name = att.task, att.stored_name, att.filename
    ev = activity_service.record(
        db, user, "attachment.deleted", "task", task.id, f"{user.name} removed \"{name}\" from \"{task.title}\"",
        project_id=task.project_id, details={"attachment_id": att.id, "filename": name},
    )
    db.delete(att)
    db.commit()
    storage.delete_files([stored])
    activity_service.after_commit(task.project, ev)
