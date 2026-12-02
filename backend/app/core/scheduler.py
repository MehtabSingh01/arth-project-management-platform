"""Periodic background job: deadline reminders.

Runs as an asyncio task started in the FastAPI lifespan; the blocking DB/email work is
pushed to a worker thread. Safe with several instances because reminders are claimed
atomically in the database (see notification_service.send_deadline_reminders).
"""
import asyncio
import logging

from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.database.connection import SessionLocal
from app.services import notification_service

logger = logging.getLogger("app.scheduler")


def run_once() -> int:
    db = SessionLocal()
    try:
        return notification_service.send_deadline_reminders(db)
    finally:
        db.close()


async def reminder_loop() -> None:
    await asyncio.sleep(10)  # let the app finish starting
    while True:
        try:
            await run_in_threadpool(run_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Deadline reminder run failed")
        await asyncio.sleep(settings.REMINDER_INTERVAL_SECONDS)
