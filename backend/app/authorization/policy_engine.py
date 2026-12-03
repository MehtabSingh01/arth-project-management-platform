"""Centralized Policy-Based Access Control.

    authorize(user, action, resource)         -> raises PolicyDenied on deny
    is_allowed(user, action, resource)        -> bool
    decide(user, action, resource)            -> Decision(allowed, reason)

Rules are data (policies.json), predicates are code (project_/task_policies.py).
Nothing outside this package decides who may do what; routers and services
only call authorize(). Unknown actions and unmatched rules are DENIED.
"""
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from app.authorization import attachment_policies, project_policies, task_policies
from app.authorization.authorization_errors import PolicyConfigError, PolicyDenied
from app.core.config import settings
from app.models import User

logger = logging.getLogger("app.authz")

CONDITIONS: dict[str, Callable[..., bool]] = {
    "is_project_owner": project_policies.is_project_owner,
    "is_project_member": project_policies.is_project_member,
    "is_attachment_uploader": attachment_policies.is_attachment_uploader,
    "is_task_creator": task_policies.is_task_creator,
    "is_task_assignee": task_policies.is_task_assignee,
    "task_status_in": task_policies.task_status_in,
    "task_has_assignee": task_policies.task_has_assignee,
    "task_required_fields_filled": task_policies.task_required_fields_filled,
}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""
    status_code: int = 403


@dataclass
class TaskView:
    """The *proposed* state of a task, so a policy can judge a change before it is saved."""

    project: Any
    project_id: int
    created_by: int
    assignee_id: int | None
    status: str
    title: str
    description: str
    priority: str
    due_date: datetime | None

    @classmethod
    def of(cls, task, **changes) -> "TaskView":
        base = dict(
            project=task.project, project_id=task.project_id, created_by=task.created_by,
            assignee_id=task.assignee_id, status=task.status, title=task.title,
            description=task.description, priority=task.priority, due_date=task.due_date,
        )
        base.update(changes)
        return cls(**base)


class PolicyEngine:
    def __init__(self, config: dict):
        self.default_effect = config.get("default_effect", "deny")
        self.policies: dict[str, dict] = config.get("policies", {})
        self._validate()

    @classmethod
    def from_file(cls, path: Path) -> "PolicyEngine":
        try:
            return cls(json.loads(Path(path).read_text()))
        except (OSError, json.JSONDecodeError) as exc:
            raise PolicyConfigError(f"Cannot load policy file {path}: {exc}") from exc

    def _validate(self) -> None:
        for action, policy in self.policies.items():
            for rule in policy.get("rules", []):
                for cond in rule.get("all", []):
                    for name in cond:
                        if name not in CONDITIONS:
                            raise PolicyConfigError(f"Policy '{action}' uses unknown condition '{name}'")

    def decide(self, user: User, action: str, resource: Any) -> Decision:
        policy = self.policies.get(action)
        if policy is None:
            return Decision(False, f"No policy defined for action '{action}' (default deny)")
        for rule in policy.get("rules", []):
            if all(
                CONDITIONS[name](user, resource, arg)
                for cond in rule.get("all", [])
                for name, arg in cond.items()
            ):
                return Decision(True)
        return Decision(
            False,
            policy.get("deny_message", "Access denied"),
            policy.get("deny_status", 403),
        )

    def authorize(self, user: User, action: str, resource: Any) -> None:
        decision = self.decide(user, action, resource)
        if not decision.allowed:
            logger.info("DENY user=%s action=%s reason=%s", user.id, action, decision.reason)
            raise PolicyDenied(decision.reason, decision.status_code)


@lru_cache
def get_engine() -> PolicyEngine:
    return PolicyEngine.from_file(settings.policy_path)


def authorize(user: User, action: str, resource: Any) -> None:
    get_engine().authorize(user, action, resource)


def is_allowed(user: User, action: str, resource: Any) -> bool:
    return get_engine().decide(user, action, resource).allowed
