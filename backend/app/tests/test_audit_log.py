import pytest

pytestmark = pytest.mark.api


def audit(client, api, who="alice", **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    r = client.get(f"/api/auth/audit?{qs}", headers=api.h(who))
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_audit_log_lists_own_actions_newest_first_with_paging(client, api):
    h = api.h("alice")  # register + login already recorded
    pid = client.post("/api/projects", json={"name": "Mine"}, headers=h).json()["data"]["id"]
    for i in range(3):
        client.post(f"/api/projects/{pid}/tasks", json={"title": f"T{i}"}, headers=h)
    everything = audit(client, api, limit=100)
    acts = [e["action"] for e in everything["items"]]
    assert acts[:4] == ["task.created"] * 3 + ["project.created"]
    assert {"user.registered", "user.login"} <= set(acts)
    page2 = audit(client, api, page=2, limit=3)
    assert (page2["page"], page2["total"], page2["total_pages"], len(page2["items"])) == (2, 6, 2, 3)


def test_audit_log_is_private_to_the_caller(client, api):
    client.post("/api/projects", json={"name": "Secret"}, headers=api.h("alice"))
    assert all(e["actor"]["email"] == "bob@example.com" for e in audit(client, api, "bob")["items"])
    assert "project.created" not in [e["action"] for e in audit(client, api, "bob")["items"]]


def test_audit_log_filter_validation_and_auth(client, api):
    api.user("alice")
    logins = audit(client, api, action="user.login")
    assert logins["total"] >= 1 and {e["action"] for e in logins["items"]} == {"user.login"}
    for bad in ("page=0", "limit=0", "limit=101"):
        assert client.get(f"/api/auth/audit?{bad}", headers=api.h("alice")).status_code == 422
    assert client.get("/api/auth/audit").status_code == 401
