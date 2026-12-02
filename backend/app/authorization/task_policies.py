"""Attribute predicates about tasks. `resource` is a Task or a TaskView."""
from app.models import User


def is_task_creator(user: User, task, expected: bool = True) -> bool:
    return (task.created_by == user.id) is expected


def is_task_assignee(user: User, task, expected: bool = True) -> bool:
    return (task.assignee_id is not None and task.assignee_id == user.id) is expected


def task_status_in(user: User, task, statuses: list[str]) -> bool:
    return task.status in statuses


def task_has_assignee(user: User, task, expected: bool = True) -> bool:
    return (task.assignee_id is not None) is expected


def task_required_fields_filled(user: User, task, fields: list[str]) -> bool:
    for f in fields:
        value = getattr(task, f, None)
        if value is None or (isinstance(value, str) and not value.strip()):
            return False
    return True
