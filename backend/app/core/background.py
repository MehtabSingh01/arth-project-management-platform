"""Tiny background-job runner for work that must not block a request (emails, fan-out).

A small thread pool is enough for this app. For retries, persistence across restarts or
multiple workers, swap `run` for Celery/RQ/arq - call sites stay the same.
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings

logger = logging.getLogger("app.jobs")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bg")


def _safe(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception:
        logger.exception("Background job %s failed", getattr(fn, "__name__", fn))


def run(fn, *args, **kwargs) -> None:
    if settings.BACKGROUND_SYNC:  # deterministic in tests
        _safe(fn, *args, **kwargs)
    else:
        _executor.submit(_safe, fn, *args, **kwargs)
