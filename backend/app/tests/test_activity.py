import pytest
from sqlalchemy import select

from app.models import ActivityEvent

pytestmark = pytest.mark.api


@pytest.fixture()
def proj(client, api):
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=api.h("owner")).json()["data"]["id"]
    api.user("bob")
    return pid


def actions(client, api, pid, who="owner", **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    r = client.get(f"/api/projects/{pid}/activity?{qs}", headers=api.h(who))
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_timeline_records_each_required_event_newest_first(client, api, proj):
    h = api.h("owner")
    client.post(f"/api/projects/{proj}/members", json={"user_id": api.uid("bob")}, headers=h)
    t = client.post(f"/api/projects/{proj}/tasks", json={"title": "Ship", "assignee_id": api.uid("bob")}, headers=h).json()["data"]
    client.patch(f"/api/tasks/{t['id']}", json={"status": "In Progress"}, headers=api.h("bob"))
    data = actions(client, api, proj)
    acts = [e["action"] for e in data["items"]]
    assert acts == ["task.status_changed", "task.assigned", "task.created", "member.added", "project.created"]
    status_evt = data["items"][0]
    assert status_evt["details"] == {"from": "Todo", "to": "In Progress"}
    assert status_evt["actor"]["id"] == api.uid("bob") and "Bob" in status_evt["message"]


def test_unassign_update_delete_and_member_removal_are_recorded(client, api, proj):
    h = api.h("owner")
    client.post(f"/api/projects/{proj}/members", json={"user_id": api.uid("bob")}, headers=h)
    t = client.post(f"/api/projects/{proj}/tasks", json={"title": "A", "assignee_id": api.uid("bob")}, headers=h).json()["data"]
    client.patch(f"/api/tasks/{t['id']}", json={"assignee_id": None, "title": "B"}, headers=h)
    client.delete(f"/api/tasks/{t['id']}", headers=h)
    client.delete(f"/api/projects/{proj}/members/{api.uid('bob')}", headers=h)
    acts = [e["action"] for e in actions(client, api, proj)["items"]]
    assert acts[:4] == ["member.removed", "task.deleted", "task.updated", "task.assigned"]


def test_noop_updates_do_not_create_events(client, api, proj):
    h = api.h("owner")
    t = client.post(f"/api/projects/{proj}/tasks", json={"title": "A", "description": "d", "priority": "High"}, headers=h).json()["data"]
    before = actions(client, api, proj)["total"]
    client.put(f"/api/tasks/{t['id']}", json={"title": "A", "description": "d", "priority": "High", "status": "Todo"}, headers=h)
    client.patch(f"/api/projects/{proj}".replace("/projects/", "/tasks/").replace(str(proj), str(t["id"])), json={}, headers=h)
    assert actions(client, api, proj)["total"] == before


def test_project_update_recorded(client, api, proj):
    client.put(f"/api/projects/{proj}", json={"name": "Apollo 2"}, headers=api.h("owner"))
    assert actions(client, api, proj)["items"][0]["action"] == "project.updated"


def test_timeline_is_members_only(client, api, proj):
    assert client.get(f"/api/projects/{proj}/activity", headers=api.h("bob")).status_code == 403
    assert client.get("/api/projects/999/activity", headers=api.h("owner")).status_code == 404
    assert client.get(f"/api/projects/{proj}/activity").status_code == 401


def test_timeline_pagination_and_validation(client, api, proj):
    h = api.h("owner")
    for i in range(5):
        client.post(f"/api/projects/{proj}/tasks", json={"title": f"T{i}"}, headers=h)
    d = actions(client, api, proj, page=2, limit=2)
    assert (d["page"], d["total"], d["total_pages"], len(d["items"])) == (2, 6, 3, 2)
    for bad in ("page=0", "limit=0", "limit=101"):
        assert client.get(f"/api/projects/{proj}/activity?{bad}", headers=h).status_code == 422


def test_audit_log_records_account_events(client, api, db_session):
    api.user("alice")  # registers + logs in
    client.post("/api/auth/logout", headers=api.h("alice"))
    acts = set(db_session.scalars(select(ActivityEvent.action).where(ActivityEvent.project_id.is_(None))))
    assert {"user.registered", "user.login", "user.logout"} <= acts


def test_deleting_project_removes_its_timeline(client, api, proj, db_session):
    client.delete(f"/api/projects/{proj}", headers=api.h("owner"))
    assert db_session.scalars(select(ActivityEvent).where(ActivityEvent.project_id == proj)).first() is None
