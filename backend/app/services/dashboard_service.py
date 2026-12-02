from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core import cache
from app.core.config import settings
from app.authorization.scopes import visible_project_ids
from app.models import Project, Task, TaskStatus, User
from app.services import project_service, task_service


def get_stats(db: Session, user: User) -> dict:
    key = cache.dashboard_key(user.id)
    cached = cache.get_json(key)
    if cached is not None:
        return cached
    stats = jsonable_encoder(_compute_stats(db, user))
    cache.set_json(key, stats, settings.DASHBOARD_CACHE_TTL_SECONDS)
    return stats


def _compute_stats(db: Session, user: User) -> dict:
    """All figures are scoped to projects the user is a member of.

    Definitions (documented in the README):
      active project  = visible project with at least one task that is not Completed
      pending task    = task whose status is not Completed
    """
    visible = visible_project_ids(user)
    done = TaskStatus.COMPLETED.value

    total_projects = db.scalar(select(func.count()).select_from(Project).where(Project.id.in_(visible))) or 0
    active_projects = db.scalar(
        select(func.count(func.distinct(Task.project_id))).where(
            Task.project_id.in_(visible), Task.status != done
        )
    ) or 0
    total_tasks = db.scalar(select(func.count()).select_from(Task).where(Task.project_id.in_(visible))) or 0
    completed = db.scalar(
        select(func.count()).select_from(Task).where(Task.project_id.in_(visible), Task.status == done)
    ) or 0

    recent_projects = db.scalars(
        select(Project).where(Project.id.in_(visible)).options(joinedload(Project.owner))
        .order_by(Project.created_at.desc(), Project.id.desc()).limit(5)
    ).unique().all()
    counts = project_service._counts(db, [p.id for p in recent_projects])
    recent_tasks = task_service.search_tasks(db, user, page=1, limit=5)["items"]

    return {
        "total_projects": total_projects,
        "active_projects": active_projects,
        "total_tasks": total_tasks,
        "completed_tasks": completed,
        "pending_tasks": total_tasks - completed,
        "recent_projects": [project_service.to_out(p, counts[p.id], user) for p in recent_projects],
        "recent_tasks": recent_tasks,
    }
