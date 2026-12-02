"""Email notifications. All sends go through the background runner (never inline)."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.core import background
from app.core.config import settings
from app.core.email import send_email
from app.models import Project, Task, TaskStatus, User

logger = logging.getLogger("app.notifications")


def _link(path: str) -> str:
    return f"{settings.APP_URL.rstrip('/')}{path}"


def member_added(project: Project, user: User, actor: User) -> None:
    if user.id == actor.id:
        return
    background.run(
        send_email, user.email, f"You were added to project \"{project.name}\"",
        f"Hi {user.name},\n\n{actor.name} added you to the project \"{project.name}\".\n\n"
        f"Open it: {_link(f'/projects/{project.id}')}\n",
    )


def task_assigned(task: Task, assignee: User, actor: User) -> None:
    if assignee.id == actor.id:
        return
    background.run(
        send_email, assignee.email, f"Task assigned to you: {task.title}",
        f"Hi {assignee.name},\n\n{actor.name} assigned you the task \"{task.title}\" "
        f"in \"{task.project.name}\" (priority: {task.priority}).\n\n"
        f"Open it: {_link(f'/tasks/{task.id}')}\n",
    )


def _deadline_email(task: Task, assignee: User) -> None:
    send_email(
        assignee.email, f"Deadline approaching: {task.title}",
        f"Hi {assignee.name},\n\nThe task \"{task.title}\" in \"{task.project.name}\" is due "
        f"{task.due_date:%Y-%m-%d %H:%M} UTC and is not completed yet.\n\n"
        f"Open it: {_link(f'/tasks/{task.id}')}\n",
    )


def send_deadline_reminders(db: Session, now: datetime | None = None) -> int:
    """Email assignees of open tasks due within REMINDER_WINDOW_HOURS. Returns emails sent.

    Each task is *claimed* with an atomic UPDATE ... WHERE reminder_sent_at IS NULL, so
    overlapping runs or several app instances can never send the same reminder twice.
    """
    now = now or datetime.now(timezone.utc)
    horizon = now + timedelta(hours=settings.REMINDER_WINDOW_HOURS)
    candidates = db.scalars(
        select(Task)
        .where(
            Task.status != TaskStatus.COMPLETED.value, Task.assignee_id.is_not(None),
            Task.reminder_sent_at.is_(None), Task.due_date > now, Task.due_date <= horizon,
        )
        .options(joinedload(Task.assignee), joinedload(Task.project))
    ).unique().all()
    sent = 0
    for task in candidates:
        claimed = db.execute(
            update(Task).where(Task.id == task.id, Task.reminder_sent_at.is_(None)).values(reminder_sent_at=now)
        ).rowcount
        db.commit()
        if claimed == 1 and task.assignee:
            background.run(_deadline_email, task, task.assignee)
            sent += 1
    if sent:
        logger.info("Queued %s deadline reminder(s)", sent)
    return sent
