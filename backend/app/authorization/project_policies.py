"""Attribute predicates about projects. Rules combining them live in policies.json.

`resource` is a Project, or any object exposing `.project` (e.g. a Task).
"""
from app.models import User


def _project(resource):
    return getattr(resource, "project", resource)


def is_project_owner(user: User, resource, expected: bool = True) -> bool:
    return (_project(resource).owner_id == user.id) is expected


def is_project_member(user: User, resource, expected: bool = True) -> bool:
    project = _project(resource)
    member = any(m.user_id == user.id for m in project.members)
    return member is expected
