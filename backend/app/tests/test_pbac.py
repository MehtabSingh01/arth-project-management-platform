"""Authorization matrix from the assignment (guide §5.7), exercised end-to-end through the API.

Users: owner, member, assignee, outsider.
"""
import pytest

import pytest as _pytest

pytestmark = _pytest.mark.api


@pytest.fixture()
def world(client, api):
    """Project owned by `owner`, with `member` and `assignee` as members; `outsider` is not."""
    pid = client.post("/api/projects", json={"name": "Apollo", "description": "d"}, headers=api.h("owner")).json()["data"]["id"]
    for who in ("member", "assignee"):
        r = client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid(who)}, headers=api.h("owner"))
        assert r.status_code == 201
    api.user("outsider")
    return pid


def make_task(client, api, pid, by="member", **over):
    body = {"title": "Write spec", "description": "Full spec", "assignee_id": api.uid("assignee"), **over}
    r = client.post(f"/api/projects/{pid}/tasks", json=body, headers=api.h(by))
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


# --- project policies -------------------------------------------------------

def test_member_views_project(client, api, world):
    assert client.get(f"/api/projects/{world}", headers=api.h("member")).status_code == 200


def test_non_member_cannot_view_project(client, api, world):
    assert client.get(f"/api/projects/{world}", headers=api.h("outsider")).status_code == 403


def test_non_member_project_listing_is_empty(client, api, world):
    assert client.get("/api/projects", headers=api.h("outsider")).json()["data"] == []


def test_owner_updates_project(client, api, world):
    r = client.put(f"/api/projects/{world}", json={"name": "Apollo 2"}, headers=api.h("owner"))
    assert r.status_code == 200 and r.json()["data"]["name"] == "Apollo 2"


def test_member_cannot_update_project(client, api, world):
    assert client.put(f"/api/projects/{world}", json={"name": "Hax"}, headers=api.h("member")).status_code == 403


def test_non_owner_cannot_delete_project(client, api, world):
    assert client.delete(f"/api/projects/{world}", headers=api.h("member")).status_code == 403
    assert client.delete(f"/api/projects/{world}", headers=api.h("outsider")).status_code == 403


def test_owner_deletes_project_and_cascades(client, api, world):
    tid = make_task(client, api, world)
    assert client.delete(f"/api/projects/{world}", headers=api.h("owner")).status_code == 200
    assert client.get(f"/api/projects/{world}", headers=api.h("owner")).status_code == 404
    assert client.get(f"/api/tasks/{tid}", headers=api.h("owner")).status_code == 404


def test_only_owner_manages_members(client, api, world):
    r = client.post(f"/api/projects/{world}/members", json={"user_id": api.uid("outsider")}, headers=api.h("member"))
    assert r.status_code == 403


# --- task creation ----------------------------------------------------------

def test_member_creates_task(client, api, world):
    make_task(client, api, world, by="member")


def test_non_member_cannot_create_task(client, api, world):
    r = client.post(f"/api/projects/{world}/tasks", json={"title": "x"}, headers=api.h("outsider"))
    assert r.status_code == 403


# --- task update ------------------------------------------------------------

def test_creator_updates_task(client, api, world):
    tid = make_task(client, api, world, by="member", assignee_id=None)
    assert client.patch(f"/api/tasks/{tid}", json={"title": "New"}, headers=api.h("member")).status_code == 200


def test_assignee_updates_task(client, api, world):
    tid = make_task(client, api, world, by="member")
    assert client.patch(f"/api/tasks/{tid}", json={"status": "In Progress"}, headers=api.h("assignee")).status_code == 200


def test_unrelated_user_cannot_update_task(client, api, world):
    tid = make_task(client, api, world, by="member")
    # owner is neither creator nor assignee -> denied (spec: not every member may update)
    assert client.patch(f"/api/tasks/{tid}", json={"title": "x"}, headers=api.h("owner")).status_code == 403
    assert client.patch(f"/api/tasks/{tid}", json={"title": "x"}, headers=api.h("outsider")).status_code == 403


# --- task delete ------------------------------------------------------------

def test_owner_deletes_todo_task(client, api, world):
    tid = make_task(client, api, world)
    assert client.delete(f"/api/tasks/{tid}", headers=api.h("owner")).status_code == 200


def test_owner_cannot_delete_in_progress_task(client, api, world):
    tid = make_task(client, api, world)
    client.patch(f"/api/tasks/{tid}", json={"status": "In Progress"}, headers=api.h("assignee"))
    assert client.delete(f"/api/tasks/{tid}", headers=api.h("owner")).status_code == 403


def test_non_owner_cannot_delete_todo_task(client, api, world):
    tid = make_task(client, api, world, by="member")
    assert client.delete(f"/api/tasks/{tid}", headers=api.h("member")).status_code == 403
    assert client.delete(f"/api/tasks/{tid}", headers=api.h("assignee")).status_code == 403


# --- task completion --------------------------------------------------------

def test_cannot_complete_without_assignee(client, api, world):
    tid = make_task(client, api, world, by="member", assignee_id=None)
    r = client.patch(f"/api/tasks/{tid}", json={"status": "Completed"}, headers=api.h("member"))
    assert r.status_code == 422
    assert "assignee" in r.json()["message"]


def test_cannot_complete_with_missing_required_fields(client, api, world):
    tid = make_task(client, api, world, by="member", description="")
    r = client.patch(f"/api/tasks/{tid}", json={"status": "Completed"}, headers=api.h("assignee"))
    assert r.status_code == 422


def test_can_complete_when_requirements_met(client, api, world):
    tid = make_task(client, api, world)
    r = client.patch(f"/api/tasks/{tid}", json={"status": "Completed"}, headers=api.h("assignee"))
    assert r.status_code == 200 and r.json()["data"]["status"] == "Completed"


def test_completion_judges_resulting_state(client, api, world):
    """Un-assigning in the same request as completing must be rejected."""
    tid = make_task(client, api, world, by="member")
    r = client.patch(f"/api/tasks/{tid}", json={"status": "Completed", "assignee_id": None}, headers=api.h("member"))
    assert r.status_code == 422


def test_completed_task_cannot_be_blanked(client, api, world):
    tid = make_task(client, api, world)
    client.patch(f"/api/tasks/{tid}", json={"status": "Completed"}, headers=api.h("assignee"))
    r = client.patch(f"/api/tasks/{tid}", json={"description": "  "}, headers=api.h("assignee"))
    assert r.status_code == 422


# --- engine behaviour -------------------------------------------------------

def test_unknown_action_is_denied_by_default():
    from app.authorization.policy_engine import get_engine

    class U:  # minimal stand-in
        id = 1

    assert get_engine().decide(U(), "project.explode", object()).allowed is False


def test_policy_file_rejects_unknown_conditions():
    from app.authorization.authorization_errors import PolicyConfigError
    from app.authorization.policy_engine import PolicyEngine

    with pytest.raises(PolicyConfigError):
        PolicyEngine({"policies": {"x": {"rules": [{"all": [{"is_wizard": True}]}]}}})


def test_policies_are_configurable_without_code_changes():
    """Bonus requirement: changing JSON changes behaviour (here: members may update projects)."""
    from app.authorization.policy_engine import PolicyEngine, get_engine
    import copy

    cfg = copy.deepcopy({"default_effect": "deny", "policies": get_engine().policies})
    cfg["policies"]["project.update"]["rules"] = [{"all": [{"is_project_member": True}]}]
    engine = PolicyEngine(cfg)

    class P:  # project with one member (id 2) owned by 1
        owner_id = 1
        members = [type("M", (), {"user_id": 2})()]

    class U:
        id = 2

    assert engine.decide(U(), "project.update", P()).allowed is True
    assert get_engine().decide(U(), "project.update", P()).allowed is False
