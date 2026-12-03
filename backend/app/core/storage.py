"""Local-disk file storage for attachments (mount a volume at UPLOAD_DIR in production).

Swap this module for S3/GCS by keeping the same four functions.
"""
import logging
import os
import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings

logger = logging.getLogger("app.storage")
CHUNK = 64 * 1024


class FileTooLarge(Exception):
    pass


def root() -> Path:
    p = Path(settings.UPLOAD_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


def allowed_extensions() -> set[str]:
    return {e.strip().lower().lstrip(".") for e in settings.ALLOWED_UPLOAD_EXTENSIONS.split(",") if e.strip()}


def clean_filename(name: str) -> str:
    """Display name only: no directories, no control characters, bounded length."""
    name = os.path.basename((name or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip().strip(".")
    if len(name) > 255:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 250 - len(ext)] + dot + ext) if dot else name[:255]
    return name


def extension(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def save(upload: UploadFile) -> tuple[str, int]:
    """Stream to disk under a random name, enforcing the size limit while reading.
    Returns (stored_name, size). Partial files are removed on failure."""
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    stored = uuid.uuid4().hex
    path = root() / stored
    size = 0
    try:
        with open(path, "wb") as out:
            while chunk := upload.file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise FileTooLarge
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return stored, size


def path_for(stored_name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", stored_name):  # defence in depth vs path tricks
        raise ValueError("invalid stored name")
    return root() / stored_name


def delete_files(stored_names) -> None:
    for name in stored_names:
        try:
            path_for(name).unlink(missing_ok=True)
        except Exception:
            logger.warning("Could not delete stored file %s", name, exc_info=True)
