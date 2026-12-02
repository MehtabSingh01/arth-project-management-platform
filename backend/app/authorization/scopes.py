"""Query-level counterpart of the `project.view` policy.

Collection endpoints (list projects, search tasks, dashboard) cannot call
authorize() once per row without N+1 queries, so they filter in SQL with the
same rule: *a user sees only projects they are a member of*. It lives here, next
to the policies, so the rule has a single home. A test asserts both agree.
"""
from sqlalchemy import select
from sqlalchemy.sql import Select

from app.models import ProjectMember, User


def visible_project_ids(user: User) -> Select:
    return select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
