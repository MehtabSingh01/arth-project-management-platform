import logging

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core import cache, storage
from app.core.realtime import manager
from app.authorization.policy_engine import authorize, is_allowed
from app.authorization.scopes import visible_project_ids
from app.core.exceptions import ConflictError, NotFoundError
from app.models import Attachment, Project, ProjectMember, Task, TaskStatus, User
from app.schemas.project import (
    AddMember, MemberOut, ProjectCreate, ProjectOut, ProjectPermissions, ProjectUpdate,
)
from app.schemas.user import UserBrief
from app.services import activity_service, notification_service

logger = logging.getLogger("app.projects")


def _counts(db: Session, project_ids: list[int]) -> dict[int, tuple[int, int, int]]:
    """project_id -> (members, tasks, completed_tasks) in two grouped queries."""
    if not project_ids:
        return {}
    members = dict(
        db.execute(
            select(ProjectMember.project_id, func.count())
            .where(ProjectMember.project_id.in_(project_ids))
            .group_by(ProjectMember.project_id)
        ).all()
    )
    tasks = {
        pid: (total, done or 0)
        for pid, total, done in db.execute(
            select(
                Task.project_id,
                func.count(),
                func.sum(case((Task.status == TaskStatus.COMPLETED.value, 1), else_=0)),
            )
            .where(Task.project_id.in_(project_ids))
            .group_by(Task.project_id)
        ).all()
    }
    return {pid: (members.get(pid, 0), *tasks.get(pid, (0, 0))) for pid in project_ids}


def to_out(project: Project, counts: tuple[int, int, int], user: User) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        name=project.name,
        description=project.description,
        owner=UserBrief.model_validate(project.owner),
        member_count=counts[0],
        task_count=counts[1],
        completed_task_count=counts[2],
        created_at=project.created_at,
        updated_at=project.updated_at,
        permissions=ProjectPermissions(
            can_update=is_allowed(user, "project.update", project),
            can_delete=is_allowed(user, "project.delete", project),
            can_manage_members=is_allowed(user, "project.manage_members", project),
            can_create_task=is_allowed(user, "task.create", project),
        ),
    )


def get_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise NotFoundError("Project not found")
    return project


def create_project(db: Session, user: User, data: ProjectCreate) -> ProjectOut:
    project = Project(name=data.name, description=data.description, owner_id=user.id)
    project.members.append(ProjectMember(user_id=user.id))  # owner is always a member
    db.add(project)
    db.flush()
    ev = activity_service.record(
        db, user, "project.created", "project", project.id,
        f"{user.name} created the project \"{project.name}\"", project_id=project.id,
    )
    db.commit()
    manager.subscribe_user(project.id, user.id)  # creator's already-open sockets join the new room
    activity_service.after_commit(project, ev)
    logger.info("Project created id=%s owner=%s", project.id, user.id)
    return to_out(project, (1, 0, 0), user)


def list_projects(db: Session, user: User) -> list[ProjectOut]:
    projects = db.scalars(
        select(Project)
        .where(Project.id.in_(visible_project_ids(user)))
        .options(joinedload(Project.owner), joinedload(Project.members))
        .order_by(Project.created_at.desc(), Project.id.desc())
    ).unique().all()
    counts = _counts(db, [p.id for p in projects])
    return [to_out(p, counts[p.id], user) for p in projects]


def get_project(db: Session, user: User, project_id: int) -> ProjectOut:
    project = get_or_404(db, project_id)
    authorize(user, "project.view", project)
    return to_out(project, _counts(db, [project.id])[project.id], user)


def update_project(db: Session, user: User, project_id: int, data: ProjectUpdate) -> ProjectOut:
    project = get_or_404(db, project_id)
    authorize(user, "project.update", project)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if getattr(project, k) != v}
    for field, value in changes.items():
        setattr(project, field, value)
    ev = None
    if changes:
        ev = activity_service.record(
            db, user, "project.updated", "project", project.id,
            f"{user.name} updated the project ({', '.join(sorted(changes))})",
            project_id=project.id, details={"fields": sorted(changes)},
        )
    db.commit()
    if ev:
        activity_service.after_commit(project, ev)
    return to_out(project, _counts(db, [project.id])[project.id], user)


def delete_project(db: Session, user: User, project_id: int) -> None:
    project = get_or_404(db, project_id)
    authorize(user, "project.delete", project)
    member_ids = {m.user_id for m in project.members}
    name = project.name
    stored_files = list(db.scalars(
        select(Attachment.stored_name).join(Task, Attachment.task_id == Task.id).where(Task.project_id == project_id)
    ))
    db.delete(project)  # cascades to members, tasks and the project's activity events
    db.commit()
    storage.delete_files(stored_files)
    cache.invalidate_dashboards(member_ids)
    manager.publish(project_id, {
        "type": "event", "project_id": project_id, "action": "project.deleted", "entity_type": "project",
        "entity_id": project_id, "message": f"{user.name} deleted the project \"{name}\"",
        "actor": {"id": user.id, "name": user.name, "email": user.email}, "details": None,
    })
    manager.close_room(project_id)
    logger.info("Project deleted id=%s by=%s", project_id, user.id)


def list_members(db: Session, user: User, project_id: int) -> list[MemberOut]:
    project = get_or_404(db, project_id)
    authorize(user, "project.view", project)
    return [
        MemberOut(
            user=UserBrief.model_validate(m.user),
            joined_at=m.joined_at,
            is_owner=m.user_id == project.owner_id,
        )
        for m in sorted(project.members, key=lambda m: (m.user_id != project.owner_id, m.joined_at))
    ]


def add_member(db: Session, user: User, project_id: int, data: AddMember) -> MemberOut:
    project = get_or_404(db, project_id)
    authorize(user, "project.manage_members", project)
    if data.user_id is not None:
        target = db.get(User, data.user_id)
    else:
        target = db.scalar(select(User).where(User.email == str(data.email).lower()))
    if not target:
        raise NotFoundError("User not found")
    if any(m.user_id == target.id for m in project.members):
        raise ConflictError("User is already a member of this project")
    member = ProjectMember(user_id=target.id)
    project.members.append(member)  # keep the loaded collection in sync
    ev = activity_service.record(
        db, user, "member.added", "user", target.id,
        f"{user.name} added {target.name} to the project", project_id=project.id,
        details={"user_id": target.id},
    )
    db.commit()
    manager.subscribe_user(project.id, target.id)  # new member starts receiving live updates
    activity_service.after_commit(project, ev)
    notification_service.member_added(project, target, user)
    logger.info("Member added project=%s user=%s by=%s", project.id, target.id, user.id)
    return MemberOut(user=UserBrief.model_validate(target), joined_at=member.joined_at, is_owner=False)


def remove_member(db: Session, user: User, project_id: int, user_id: int) -> int:
    """Remove a member. Returns how many of their tasks were unassigned."""
    project = get_or_404(db, project_id)
    authorize(user, "project.manage_members", project)
    if user_id == project.owner_id:
        raise ConflictError("The project owner cannot be removed")
    membership = next((m for m in project.members if m.user_id == user_id), None)
    if not membership:
        raise NotFoundError("User is not a member of this project")
    # Keep data consistent: tasks assigned to the removed member become unassigned.
    result = db.execute(
        update(Task).where(Task.project_id == project.id, Task.assignee_id == user_id).values(assignee_id=None)
    )
    removed = membership.user
    project.members.remove(membership)  # delete-orphan removes the row
    ev = activity_service.record(
        db, user, "member.removed", "user", user_id,
        f"{user.name} removed {removed.name} from the project", project_id=project.id,
        details={"user_id": user_id, "unassigned_tasks": result.rowcount},
    )
    db.commit()
    activity_service.after_commit(project, ev, extra_user_ids=[user_id])
    manager.unsubscribe_user(project.id, user_id)  # live updates stop with REST access
    logger.info("Member removed project=%s user=%s unassigned=%s", project.id, user_id, result.rowcount)
    return result.rowcount
