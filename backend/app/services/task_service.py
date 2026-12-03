import logging
import math
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.authorization.policy_engine import TaskView, authorize, is_allowed
from app.authorization.scopes import visible_project_ids
from app.core import storage
from app.core.exceptions import BusinessValidationError, NotFoundError
from app.models import Project, Task, TaskPriority, TaskStatus, User
from app.schemas.task import TaskCreate, TaskOut, TaskPatch, TaskPermissions, TaskReplace
from app.services import activity_service, notification_service
from app.services.project_service import get_or_404 as get_project_or_404

logger = logging.getLogger("app.tasks")
MAX_LIMIT = 100


def to_out(task: Task, user: User) -> TaskOut:
    out = TaskOut.model_validate(
        {
            "id": task.id, "project_id": task.project_id, "project_name": task.project.name,
            "title": task.title, "description": task.description, "status": task.status,
            "priority": task.priority, "due_date": task.due_date, "creator": task.creator,
            "assignee": task.assignee, "created_at": task.created_at, "updated_at": task.updated_at,
        },
        from_attributes=True,
    )
    out.permissions = TaskPermissions(
        can_update=is_allowed(user, "task.update", task),
        can_delete=is_allowed(user, "task.delete", task),
    )
    return out


def get_or_404(db: Session, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found")
    return task


def _check_assignee(project: Project, assignee_id: int | None) -> None:
    """Data rule (not an access rule): an assignee must belong to the task's project."""
    if assignee_id is not None and not any(m.user_id == assignee_id for m in project.members):
        raise BusinessValidationError(
            "Validation failed", [{"field": "assignee_id", "message": "Assignee must be a member of the project"}]
        )


def create_task(db: Session, user: User, project_id: int, data: TaskCreate) -> TaskOut:
    project = get_project_or_404(db, project_id)
    authorize(user, "task.create", project)
    _check_assignee(project, data.assignee_id)
    task = Task(
        project_id=project.id, title=data.title, description=data.description,
        created_by=user.id, assignee_id=data.assignee_id, priority=data.priority.value,
        status=TaskStatus.TODO.value, due_date=data.due_date,
    )
    db.add(task)
    db.flush()
    events = [activity_service.record(
        db, user, "task.created", "task", task.id, f"{user.name} created the task \"{task.title}\"",
        project_id=project.id, details={"title": task.title, "priority": task.priority},
    )]
    assignee = db.get(User, task.assignee_id) if task.assignee_id else None
    if assignee:
        events.append(_assigned_event(db, user, task, assignee))
    db.commit()
    activity_service.after_commit(project, *events)
    if assignee:
        notification_service.task_assigned(task, assignee, user)
    logger.info("Task created id=%s project=%s by=%s", task.id, project.id, user.id)
    return to_out(task, user)


def get_task(db: Session, user: User, task_id: int) -> TaskOut:
    task = get_or_404(db, task_id)
    authorize(user, "task.view", task)
    return to_out(task, user)


def _assigned_event(db: Session, actor: User, task: Task, assignee: User | None):
    msg = (
        f"{actor.name} assigned \"{task.title}\" to {assignee.name}" if assignee
        else f"{actor.name} unassigned \"{task.title}\""
    )
    return activity_service.record(
        db, actor, "task.assigned", "task", task.id, msg, project_id=task.project_id,
        details={"assignee_id": assignee.id if assignee else None},
    )


def _naive_utc(v):
    if isinstance(v, datetime):
        return (v.astimezone(timezone.utc) if v.tzinfo else v).replace(tzinfo=None)
    return v


def _differs(old, new) -> bool:
    return _naive_utc(old) != _naive_utc(new)


def _apply_update(db: Session, user: User, task: Task, changes: dict) -> TaskOut:
    authorize(user, "task.update", task)
    if "assignee_id" in changes:
        _check_assignee(task.project, changes["assignee_id"])
    # Judge the *resulting* state: completion rules must hold for what will be saved.
    proposed = TaskView.of(task, **changes)
    if proposed.status == TaskStatus.COMPLETED.value:
        authorize(user, "task.complete", proposed)
    changes = {k: v for k, v in changes.items() if _differs(getattr(task, k), v)}  # only real changes
    old_status, old_assignee = task.status, task.assignee_id
    for field, value in changes.items():
        setattr(task, field, value)
    if "due_date" in changes:
        task.reminder_sent_at = None  # new deadline -> eligible for a fresh reminder

    events, new_assignee = [], None
    if "status" in changes:
        events.append(activity_service.record(
            db, user, "task.status_changed", "task", task.id,
            f"{user.name} moved \"{task.title}\" from {old_status} to {task.status}",
            project_id=task.project_id, details={"from": old_status, "to": task.status},
        ))
    if "assignee_id" in changes:
        new_assignee = db.get(User, task.assignee_id) if task.assignee_id else None
        events.append(_assigned_event(db, user, task, new_assignee))
    other = sorted(set(changes) - {"status", "assignee_id"})
    if other:
        events.append(activity_service.record(
            db, user, "task.updated", "task", task.id,
            f"{user.name} updated \"{task.title}\" ({', '.join(other)})",
            project_id=task.project_id, details={"fields": other},
        ))
    db.commit()
    if events:
        activity_service.after_commit(task.project, *events)
    if new_assignee:
        notification_service.task_assigned(task, new_assignee, user)
    logger.info("Task updated id=%s by=%s fields=%s", task.id, user.id, sorted(changes))
    return to_out(task, user)


def replace_task(db: Session, user: User, task_id: int, data: TaskReplace) -> TaskOut:
    task = get_or_404(db, task_id)
    changes = {
        "title": data.title, "description": data.description, "assignee_id": data.assignee_id,
        "priority": data.priority.value, "status": data.status.value, "due_date": data.due_date,
    }
    return _apply_update(db, user, task, changes)


def patch_task(db: Session, user: User, task_id: int, data: TaskPatch) -> TaskOut:
    task = get_or_404(db, task_id)
    changes = data.model_dump(exclude_unset=True)
    for key in ("priority", "status"):
        if key in changes:
            changes[key] = changes[key].value
    return _apply_update(db, user, task, changes)


def delete_task(db: Session, user: User, task_id: int) -> None:
    task = get_or_404(db, task_id)
    authorize(user, "task.delete", task)
    project, title = task.project, task.title
    stored_files = [a.stored_name for a in task.attachments]
    ev = activity_service.record(
        db, user, "task.deleted", "task", task.id, f"{user.name} deleted the task \"{title}\"",
        project_id=project.id, details={"title": title},
    )
    db.delete(task)
    db.commit()
    storage.delete_files(stored_files)  # remove the bytes too
    activity_service.after_commit(project, ev)
    logger.info("Task deleted id=%s by=%s", task_id, user.id)


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_tasks(
    db: Session,
    user: User,
    *,
    project_id: int | None = None,
    search: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    assigned_to_me: bool = False,
    page: int = 1,
    limit: int = 10,
) -> dict:
    errors = []
    if page < 1:
        errors.append({"field": "page", "message": "page must be a positive integer"})
    if not 1 <= limit <= MAX_LIMIT:
        errors.append({"field": "limit", "message": f"limit must be between 1 and {MAX_LIMIT}"})
    if status and status not in {s.value for s in TaskStatus}:
        errors.append({"field": "status", "message": f"status must be one of {[s.value for s in TaskStatus]}"})
    if priority and priority not in {p.value for p in TaskPriority}:
        errors.append({"field": "priority", "message": f"priority must be one of {[p.value for p in TaskPriority]}"})
    if errors:
        raise BusinessValidationError("Validation failed", errors)

    if project_id is not None:  # explicit project: use the policy so non-members get a clear 403
        authorize(user, "project.view", get_project_or_404(db, project_id))

    # Every task query is scoped to projects the user can view.
    stmt = select(Task).where(Task.project_id.in_(visible_project_ids(user)))
    if project_id is not None:
        stmt = stmt.where(Task.project_id == project_id)
    if status:
        stmt = stmt.where(Task.status == status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    if assigned_to_me:
        stmt = stmt.where(Task.assignee_id == user.id)
    if search and search.strip():
        like = f"%{_escape_like(search.strip().lower())}%"
        stmt = stmt.where(
            or_(func.lower(Task.title).like(like, escape="\\"), func.lower(Task.description).like(like, escape="\\"))
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    tasks = db.scalars(
        stmt.options(joinedload(Task.project), joinedload(Task.creator), joinedload(Task.assignee))
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    ).unique().all()
    return {
        "items": [to_out(t, user) for t in tasks],
        "page": page,
        "limit": limit,
        "total": total,
        "total_pages": math.ceil(total / limit) if total else 0,
    }
