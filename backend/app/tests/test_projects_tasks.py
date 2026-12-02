
import pytest as _pytest

pytestmark = _pytest.mark.api
def mk_project(client, api, who="owner", name="Alpha"):
    r = client.post("/api/projects", json={"name": name, "description": "desc"}, headers=api.h(who))
    assert r.status_code == 201, r.text
    return r.json()["data"]


def mk_task(client, api, pid, who="owner", **body):
    body = {"title": "Task", "description": "Desc", **body}
    r = client.post(f"/api/projects/{pid}/tasks", json=body, headers=api.h(who))
    assert r.status_code == 201, r.text
    return r.json()["data"]


def test_requires_auth_everywhere(client):
    for method, url in [
        ("get", "/api/projects"), ("post", "/api/projects"), ("get", "/api/projects/1"),
        ("get", "/api/tasks"), ("get", "/api/tasks/1"), ("get", "/api/dashboard/stats"),
        ("get", "/api/projects/1/members"), ("get", "/api/projects/1/tasks"),
    ]:
        assert getattr(client, method)(url).status_code == 401, url


def test_project_create_makes_owner_member(client, api):
    p = mk_project(client, api)
    assert p["owner"]["id"] == api.uid("owner") and p["member_count"] == 1
    assert p["permissions"]["can_update"] is True
    members = client.get(f"/api/projects/{p['id']}/members", headers=api.h("owner")).json()["data"]
    assert [m["is_owner"] for m in members] == [True]


def test_project_validation_and_404(client, api):
    assert client.post("/api/projects", json={"name": "x"}, headers=api.h("owner")).status_code == 422
    assert client.post("/api/projects", json={}, headers=api.h("owner")).status_code == 422
    r = client.get("/api/projects/999", headers=api.h("owner"))
    assert r.status_code == 404 and r.json()["success"] is False


def test_project_list_only_shows_memberships(client, api):
    mk_project(client, api, "owner", "Mine")
    mk_project(client, api, "other", "Theirs")
    names = [p["name"] for p in client.get("/api/projects", headers=api.h("owner")).json()["data"]]
    assert names == ["Mine"]


def test_members_add_duplicate_unknown_and_by_email(client, api):
    p = mk_project(client, api)
    api.user("bob")
    h = api.h("owner")
    assert client.post(f"/api/projects/{p['id']}/members", json={"email": "bob@example.com"}, headers=h).status_code == 201
    assert client.post(f"/api/projects/{p['id']}/members", json={"user_id": api.uid("bob")}, headers=h).status_code == 409
    assert client.post(f"/api/projects/{p['id']}/members", json={"user_id": 9999}, headers=h).status_code == 404
    assert client.post(f"/api/projects/{p['id']}/members", json={}, headers=h).status_code == 422
    # the new member now sees the project
    assert client.get(f"/api/projects/{p['id']}", headers=api.h("bob")).status_code == 200


def test_cannot_remove_owner_and_removal_unassigns_tasks(client, api):
    p = mk_project(client, api)
    api.user("bob")
    h = api.h("owner")
    client.post(f"/api/projects/{p['id']}/members", json={"user_id": api.uid("bob")}, headers=h)
    t = mk_task(client, api, p["id"], assignee_id=api.uid("bob"))
    assert client.delete(f"/api/projects/{p['id']}/members/{api.uid('owner')}", headers=h).status_code == 409
    r = client.delete(f"/api/projects/{p['id']}/members/{api.uid('bob')}", headers=h)
    assert r.status_code == 200 and r.json()["data"]["unassigned_tasks"] == 1
    assert client.get(f"/api/tasks/{t['id']}", headers=h).json()["data"]["assignee"] is None
    assert client.get(f"/api/projects/{p['id']}", headers=api.h("bob")).status_code == 403
    assert client.delete(f"/api/projects/{p['id']}/members/{api.uid('bob')}", headers=h).status_code == 404


def test_assignee_must_be_project_member(client, api):
    p = mk_project(client, api)
    api.user("stranger")
    r = client.post(
        f"/api/projects/{p['id']}/tasks",
        json={"title": "T", "assignee_id": api.uid("stranger")}, headers=api.h("owner"),
    )
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "assignee_id"


def test_task_defaults_and_validation(client, api):
    p = mk_project(client, api)
    t = mk_task(client, api, p["id"])
    assert t["status"] == "Todo" and t["priority"] == "Medium" and t["creator"]["id"] == api.uid("owner")
    h = api.h("owner")
    assert client.post(f"/api/projects/{p['id']}/tasks", json={"title": "  "}, headers=h).status_code == 422
    assert client.post(f"/api/projects/{p['id']}/tasks", json={"title": "ok", "priority": "Urgent"}, headers=h).status_code == 422
    assert client.get("/api/tasks/999", headers=h).status_code == 404


def test_put_replaces_and_patch_is_partial(client, api):
    p = mk_project(client, api)
    t = mk_task(client, api, p["id"], priority="High")
    h = api.h("owner")
    r = client.put(
        f"/api/tasks/{t['id']}", json={"title": "Renamed", "status": "In Progress", "priority": "Low"}, headers=h
    )
    assert r.status_code == 200 and r.json()["data"]["title"] == "Renamed"
    assert r.json()["data"]["description"] == ""  # replaced with default
    assert client.put(f"/api/tasks/{t['id']}", json={"title": "x"}, headers=h).status_code == 422  # status required
    r = client.patch(f"/api/tasks/{t['id']}", json={"priority": "High"}, headers=h)
    assert r.json()["data"]["title"] == "Renamed" and r.json()["data"]["priority"] == "High"


def _seed_search(client, api):
    p = mk_project(client, api)
    mk_task(client, api, p["id"], title="Fix login bug", priority="High")
    mk_task(client, api, p["id"], title="Write docs", description="mention login flow", priority="Low")
    t3 = mk_task(client, api, p["id"], title="Deploy 100%_done", priority="High")
    client.patch(f"/api/tasks/{t3['id']}", json={"status": "In Progress"}, headers=api.h("owner"))
    return p


def test_search_filter_combine(client, api):
    _seed_search(client, api)
    h = api.h("owner")
    get = lambda q: client.get(f"/api/tasks?{q}", headers=h).json()["data"]
    assert get("search=login")["total"] == 2
    assert get("status=In Progress")["total"] == 1
    assert get("priority=High")["total"] == 2
    assert get("search=login&priority=High&status=Todo")["total"] == 1
    assert get("search=zzz")["total"] == 0
    assert get("search=100%25_")["total"] == 1  # wildcard chars are literal
    assert get("search=1_0")["total"] == 0


def test_pagination(client, api):
    p = mk_project(client, api)
    for i in range(7):
        mk_task(client, api, p["id"], title=f"T{i}")
    h = api.h("owner")
    d = client.get("/api/tasks?page=2&limit=3", headers=h).json()["data"]
    assert (d["page"], d["limit"], d["total"], d["total_pages"], len(d["items"])) == (2, 3, 7, 3, 3)
    assert len(client.get("/api/tasks?page=3&limit=3", headers=h).json()["data"]["items"]) == 1
    for bad in ("page=0", "limit=0", "limit=101", "status=Nope", "priority=Nope"):
        assert client.get(f"/api/tasks?{bad}", headers=h).status_code == 422, bad


def test_search_never_leaks_other_projects(client, api):
    p = mk_project(client, api, "owner")
    mk_task(client, api, p["id"], title="secret roadmap")
    api.user("spy")
    h = api.h("spy")
    assert client.get("/api/tasks?search=secret", headers=h).json()["data"]["total"] == 0
    assert client.get(f"/api/tasks?project_id={p['id']}", headers=h).status_code == 403
    assert client.get(f"/api/projects/{p['id']}/tasks", headers=h).status_code == 403
    assert client.get("/api/dashboard/stats", headers=h).json()["data"]["total_tasks"] == 0


def test_dashboard_stats(client, api):
    h = api.h("owner")
    empty = client.get("/api/dashboard/stats", headers=h).json()["data"]
    assert empty["total_projects"] == 0 and empty["recent_tasks"] == []
    a, b = mk_project(client, api, name="Proj A"), mk_project(client, api, name="Proj B")
    mk_project(client, api, "other", "Other")
    t1 = mk_task(client, api, a["id"], assignee_id=api.uid("owner"))
    mk_task(client, api, a["id"])
    mk_task(client, api, b["id"], assignee_id=api.uid("owner"))
    client.patch(f"/api/tasks/{t1['id']}", json={"status": "Completed"}, headers=h)
    d = client.get("/api/dashboard/stats", headers=h).json()["data"]
    assert (d["total_projects"], d["active_projects"], d["total_tasks"], d["completed_tasks"], d["pending_tasks"]) == (2, 2, 3, 1, 2)
    assert len(d["recent_projects"]) == 2 and len(d["recent_tasks"]) == 3


def test_task_permissions_flags(client, api):
    p = mk_project(client, api)
    t = mk_task(client, api, p["id"])
    d = client.get(f"/api/tasks/{t['id']}", headers=api.h("owner")).json()["data"]
    assert d["permissions"] == {"can_update": True, "can_delete": True}


def test_error_envelope_never_leaks_internals(client, api):
    r = client.get("/api/projects/abc", headers=api.h("owner"))
    assert r.status_code == 422 and set(r.json()) == {"success", "message", "errors"}
    assert client.get("/nope").status_code == 404
