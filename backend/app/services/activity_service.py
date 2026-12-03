"""Activity timeline + audit log, and the post-commit fan-out (WebSocket + cache).

Pattern in services:
    ev = activity_service.record(db, actor, "task.created", "task", task.id, "...", project_id=...)
    db.commit()                                   # event is saved atomically with the change
    activity_service.after_commit(project, ev)    # live update + cache invalidation
"""
import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core import cache
from app.core.exceptions import BusinessValidationError
from app.core.realtime import manager
from app.models import ActivityEvent, Project, User
from app.schemas.activity import ActivityOut


def record(
    db: Session,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: int | None,
    message: str,
    *,
    project_id: int | None = None,
    details: dict | None = None,
) -> ActivityEvent:
    ev = ActivityEvent(
        project_id=project_id, actor_id=actor.id if actor else None, action=action,
        entity_type=entity_type, entity_id=entity_id, message=message[:500], details=details,
    )
    ev.actor = actor
    db.add(ev)
    return ev


def payload(ev: ActivityEvent) -> dict:
    return {"type": "event", **ActivityOut.model_validate(ev).model_dump(mode="json"), "project_id": ev.project_id}


def after_commit(project: Project, *events: ActivityEvent, extra_user_ids=()) -> None:
    """Invalidate dashboards of everyone affected and push the events to the project room."""
    cache.invalidate_dashboards({m.user_id for m in project.members} | set(extra_user_ids))
    for ev in events:
        manager.publish(project.id, payload(ev))


def _page(db: Session, base, page: int, limit: int) -> dict:
    errors = []
    if page < 1:
        errors.append({"field": "page", "message": "page must be a positive integer"})
    if not 1 <= limit <= 100:
        errors.append({"field": "limit", "message": "limit must be between 1 and 100"})
    if errors:
        raise BusinessValidationError("Validation failed", errors)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.options(joinedload(ActivityEvent.actor))
        .order_by(ActivityEvent.created_at.desc(), ActivityEvent.id.desc())
        .offset((page - 1) * limit).limit(limit)
    ).unique().all()
    return {
        "items": [ActivityOut.model_validate(r) for r in rows],
        "page": page, "limit": limit, "total": total,
        "total_pages": math.ceil(total / limit) if total else 0,
    }


def timeline(db: Session, project_id: int, page: int, limit: int) -> dict:
    return _page(db, select(ActivityEvent).where(ActivityEvent.project_id == project_id), page, limit)


def audit_log(db: Session, user: User, page: int, limit: int, action: str | None = None) -> dict:
    """The caller's own audit trail: everything *they* did (logins, project and task changes)."""
    base = select(ActivityEvent).where(ActivityEvent.actor_id == user.id)
    if action:
        base = base.where(ActivityEvent.action == action)
    return _page(db, base, page, limit)
