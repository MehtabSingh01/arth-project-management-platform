"""Attribute predicates about attachments. `resource` is an Attachment."""
from app.models import User


def is_attachment_uploader(user: User, attachment, expected: bool = True) -> bool:
    return (attachment.uploaded_by is not None and attachment.uploaded_by == user.id) is expected
