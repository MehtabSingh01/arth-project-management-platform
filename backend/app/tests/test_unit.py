"""Unit tests: pure logic, no database, no HTTP."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import jwt
import pytest
from pydantic import ValidationError

from app.authorization import project_policies as pp
from app.authorization import task_policies as tp
from app.authorization.policy_engine import Decision, PolicyEngine, TaskView, get_engine
from app.core.config import settings
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.schemas.project import AddMember, ProjectCreate
from app.schemas.task import TaskCreate, TaskPatch
from app.schemas.user import UserRegister

pytestmark = pytest.mark.unit

U = lambda i: NS(id=i)


def project(owner=1, members=(1, 2)):
    return NS(owner_id=owner, members=[NS(user_id=m) for m in members])


# --- security -----------------------------------------------------------------

def test_password_hash_is_salted_and_verifiable():
    h1, h2 = hash_password("Passw0rdX"), hash_password("Passw0rdX")
    assert h1 != h2 and h1 != "Passw0rdX"
    assert verify_password("Passw0rdX", h1) and not verify_password("wrong", h1)
    assert verify_password("x", "not-a-hash") is False


def test_jwt_roundtrip_and_tamper_detection():
    token, _ = create_access_token(42)
    assert decode_access_token(token)["sub"] == "42"
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(token[:-2] + "xx")
    forged = jwt.encode({"sub": "1", "exp": 9999999999, "iat": 1, "jti": "j"}, "other-key" * 5, algorithm="HS256")
    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(forged)


def test_jwt_without_required_claims_rejected():
    token = jwt.encode({"sub": "1"}, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)


# --- policy predicates ---------------------------------------------------------

def test_project_predicates():
    p = project(owner=1, members=(1, 2))
    assert pp.is_project_owner(U(1), p) and not pp.is_project_owner(U(2), p)
    assert pp.is_project_member(U(2), p) and not pp.is_project_member(U(3), p)
    assert pp.is_project_member(U(3), p, False)  # negated form
    assert pp.is_project_owner(U(1), NS(project=p))  # accepts anything with .project


def test_task_predicates():
    t = NS(created_by=1, assignee_id=2, status="Todo", title="T", description="  ")
    assert tp.is_task_creator(U(1), t) and not tp.is_task_creator(U(2), t)
    assert tp.is_task_assignee(U(2), t) and not tp.is_task_assignee(U(1), t)
    assert not tp.is_task_assignee(U(1), NS(assignee_id=None))
    assert tp.task_status_in(U(1), t, ["Todo"]) and not tp.task_status_in(U(1), t, ["Completed"])
    assert tp.task_has_assignee(U(1), t) and not tp.task_has_assignee(U(1), NS(assignee_id=None))
    assert tp.task_required_fields_filled(U(1), t, ["title"])
    assert not tp.task_required_fields_filled(U(1), t, ["title", "description"])  # blank = missing
    assert not tp.task_required_fields_filled(U(1), NS(title=None), ["title"])


# --- policy engine decisions (the assignment's authorization matrix) -------------

@pytest.mark.parametrize(
    "action,user,resource,allowed",
    [
        ("project.view", 2, project(), True),
        ("project.view", 9, project(), False),
        ("project.update", 1, project(), True),
        ("project.update", 2, project(), False),
        ("project.delete", 1, project(), True),
        ("project.delete", 2, project(), False),
        ("task.create", 2, project(), True),
        ("task.create", 9, project(), False),
        ("task.update", 3, NS(created_by=3, assignee_id=None, project=project()), True),   # creator
        ("task.update", 2, NS(created_by=3, assignee_id=2, project=project()), True),      # assignee
        ("task.update", 1, NS(created_by=3, assignee_id=2, project=project()), False),     # owner, unrelated
        ("task.delete", 1, NS(status="Todo", project=project()), True),
        ("task.delete", 1, NS(status="In Progress", project=project()), False),
        ("task.delete", 2, NS(status="Todo", project=project()), False),
        ("task.complete", 1, NS(assignee_id=2, title="T", description="D"), True),
        ("task.complete", 1, NS(assignee_id=None, title="T", description="D"), False),
        ("task.complete", 1, NS(assignee_id=2, title="T", description=""), False),
    ],
)
def test_authorization_matrix(action, user, resource, allowed):
    assert get_engine().decide(U(user), action, resource).allowed is allowed


def test_completion_denial_is_422_and_others_403():
    eng = get_engine()
    assert eng.decide(U(1), "task.complete", NS(assignee_id=None, title="T", description="D")).status_code == 422
    assert eng.decide(U(9), "project.view", project()).status_code == 403


def test_unknown_action_default_deny_and_bad_config_rejected():
    assert get_engine().decide(U(1), "nope", project()) == Decision(False, "No policy defined for action 'nope' (default deny)")
    from app.authorization.authorization_errors import PolicyConfigError

    with pytest.raises(PolicyConfigError):
        PolicyEngine.from_file("/does/not/exist.json")


def test_task_view_overlays_changes_without_mutating_original():
    task = NS(project=project(), project_id=1, created_by=1, assignee_id=2, status="Todo",
              title="T", description="D", priority="Low", due_date=None)
    view = TaskView.of(task, status="Completed", assignee_id=None)
    assert (view.status, view.assignee_id) == ("Completed", None)
    assert (task.status, task.assignee_id) == ("Todo", 2)


# --- schema validation -------------------------------------------------------------

@pytest.mark.parametrize("pw", ["short1", "nodigitshere", "12345678", "a1" * 40])
def test_register_rejects_bad_passwords(pw):
    with pytest.raises(ValidationError):
        UserRegister(name="Al", email="a@b.co", password=pw)


def test_register_normalises_email_and_name():
    u = UserRegister(name="  Alice  ", email="ALICE@Example.COM", password="Passw0rdX")
    assert (u.name, u.email) == ("Alice", "alice@example.com")


def test_project_and_task_schema_rules():
    with pytest.raises(ValidationError):
        ProjectCreate(name="x")
    with pytest.raises(ValidationError):
        TaskCreate(title="   ")
    with pytest.raises(ValidationError):
        TaskCreate(title="ok", priority="Urgent")
    with pytest.raises(ValidationError):
        TaskPatch(status=None)
    with pytest.raises(ValidationError):
        AddMember()
    assert TaskCreate(title=" ok ").title == "ok"
    assert TaskPatch(assignee_id=None).model_dump(exclude_unset=True) == {"assignee_id": None}


# --- bonus-feature building blocks ---------------------------------------------------

def test_refresh_tokens_are_random_and_hashed_deterministically():
    from app.core.security import generate_refresh_token, hash_refresh_token

    (raw1, h1), (raw2, h2) = generate_refresh_token(), generate_refresh_token()
    assert raw1 != raw2 and h1 != h2 and len(h1) == 64
    assert hash_refresh_token(raw1) == h1 != raw1


def test_email_backends(caplog):
    import logging

    from app.core import email
    from app.core.config import settings

    email.outbox.clear()
    email.send_email("a@b.co", "Hi", "body")  # memory backend in tests
    assert email.outbox == [{"to": "a@b.co", "subject": "Hi", "body": "body"}]
    object.__setattr__(settings, "EMAIL_BACKEND", "console")
    try:
        with caplog.at_level(logging.INFO, logger="app.email"):
            email.send_email("a@b.co", "Logged", "body")
        assert "Logged" in caplog.text and len(email.outbox) == 1
    finally:
        object.__setattr__(settings, "EMAIL_BACKEND", "memory")


def test_smtp_failure_is_swallowed(monkeypatch):
    import smtplib

    from app.core import email
    from app.core.config import settings

    def boom(*a, **k):
        raise OSError("connection refused")

    monkeypatch.setattr(smtplib, "SMTP", boom)
    object.__setattr__(settings, "EMAIL_BACKEND", "smtp")
    try:
        email.send_email("a@b.co", "x", "y")  # must not raise
    finally:
        object.__setattr__(settings, "EMAIL_BACKEND", "memory")


def test_cache_is_a_noop_without_a_client_and_swallows_errors():
    from app.core import cache

    cache.set_client(None)
    assert cache.get_json("k") is None
    cache.set_json("k", {"a": 1}, 5)
    cache.delete("k")

    class Down:
        def get(self, *a):
            raise ConnectionError

        setex = delete = get

    cache.set_client(Down())
    assert cache.get_json("k") is None
    cache.set_json("k", 1, 5)
    cache.invalidate_dashboards([1, 2])
    cache.set_client(None)


def test_background_runner_isolates_failures():
    from app.core import background

    ran = []
    background.run(lambda: 1 / 0)  # logged, never raised
    background.run(ran.append, "ok")
    assert ran == ["ok"]


def test_realtime_manager_without_loop_is_safe():
    from app.core.realtime import ConnectionManager

    m = ConnectionManager()
    m.publish(1, {"x": 1})  # no event loop yet -> silently ignored
    m.subscribe_user(1, 2), m.unsubscribe_user(1, 2), m.close_room(1)
