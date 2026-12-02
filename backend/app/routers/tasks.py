from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas.common import ApiResponse, ok
from app.schemas.task import TaskOut, TaskPatch, TaskReplace
from app.services import task_service

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.get("", response_model=ApiResponse[dict])
def search_tasks(
    search: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    project_id: int | None = None,
    assigned_to_me: bool = False,
    page: int = 1,
    limit: int = 10,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search/filter/paginate tasks across every project the caller belongs to."""
    return ok(
        task_service.search_tasks(
            db, user, project_id=project_id, search=search, status=status, priority=priority,
            assigned_to_me=assigned_to_me, page=page, limit=limit,
        )
    )


@router.get("/{task_id}", response_model=ApiResponse[TaskOut])
def get_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(task_service.get_task(db, user, task_id))


@router.put("/{task_id}", response_model=ApiResponse[TaskOut])
def replace_task(
    task_id: int, data: TaskReplace, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return ok(task_service.replace_task(db, user, task_id, data), "Task updated")


@router.patch("/{task_id}", response_model=ApiResponse[TaskOut])
def patch_task(
    task_id: int, data: TaskPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return ok(task_service.patch_task(db, user, task_id, data), "Task updated")


@router.delete("/{task_id}", response_model=ApiResponse[None])
def delete_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task_service.delete_task(db, user, task_id)
    return ok(None, "Task deleted")
