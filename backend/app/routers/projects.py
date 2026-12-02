from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models import User
from app.routers.deps import get_current_user
from app.schemas.common import ApiResponse, ok
from app.schemas.project import AddMember, MemberOut, ProjectCreate, ProjectOut, ProjectUpdate
from app.schemas.task import TaskCreate, TaskOut
from app.authorization.policy_engine import authorize
from app.schemas.activity import ActivityOut
from app.services import activity_service, project_service, task_service

router = APIRouter(prefix="/api/projects", tags=["Projects"])


@router.post("", status_code=201, response_model=ApiResponse[ProjectOut])
def create_project(data: ProjectCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(project_service.create_project(db, user, data), "Project created")


@router.get("", response_model=ApiResponse[list[ProjectOut]])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Only projects the caller is a member of."""
    return ok(project_service.list_projects(db, user))


@router.get("/{project_id}", response_model=ApiResponse[ProjectOut])
def get_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(project_service.get_project(db, user, project_id))


@router.put("/{project_id}", response_model=ApiResponse[ProjectOut])
@router.patch("/{project_id}", response_model=ApiResponse[ProjectOut], include_in_schema=False)
def update_project(
    project_id: int, data: ProjectUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return ok(project_service.update_project(db, user, project_id, data), "Project updated")


@router.delete("/{project_id}", response_model=ApiResponse[None])
def delete_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project_service.delete_project(db, user, project_id)
    return ok(None, "Project deleted")


# --- members -------------------------------------------------------------

@router.get("/{project_id}/members", response_model=ApiResponse[list[MemberOut]])
def list_members(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(project_service.list_members(db, user, project_id))


@router.post("/{project_id}/members", status_code=201, response_model=ApiResponse[MemberOut])
def add_member(
    project_id: int, data: AddMember, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return ok(project_service.add_member(db, user, project_id, data), "Member added")


@router.delete("/{project_id}/members/{user_id}", response_model=ApiResponse[dict])
def remove_member(
    project_id: int, user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    unassigned = project_service.remove_member(db, user, project_id, user_id)
    return ok({"unassigned_tasks": unassigned}, "Member removed")


# --- tasks nested under a project --------------------------------------------

@router.post("/{project_id}/tasks", status_code=201, response_model=ApiResponse[TaskOut])
def create_task(
    project_id: int, data: TaskCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return ok(task_service.create_task(db, user, project_id, data), "Task created")


@router.get("/{project_id}/tasks", response_model=ApiResponse[dict])
def list_project_tasks(
    project_id: int,
    search: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    page: int = 1,
    limit: int = 10,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ok(
        task_service.search_tasks(
            db, user, project_id=project_id, search=search, status=status,
            priority=priority, page=page, limit=limit,
        )
    )


# --- activity timeline ----------------------------------------------------------------

@router.get("/{project_id}/activity", response_model=ApiResponse[dict])
def project_activity(
    project_id: int, page: int = 1, limit: int = 20,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Project activity timeline (newest first). Members only (`project.view`)."""
    authorize(user, "project.view", project_service.get_or_404(db, project_id))
    return ok(activity_service.timeline(db, project_id, page, limit))
