import pytest
from starlette.websockets import WebSocketDisconnect

pytestmark = pytest.mark.api


def connect(client, api, who):
    ws = client.websocket_connect(f"/api/ws?token={api.h(who)['Authorization'].split()[1]}")
    return ws


def drain_until_pong(ws):
    """Collect everything queued before a ping round-trip (proves nothing else is pending)."""
    ws.send_json({"action": "ping"})
    seen = []
    while True:
        m = ws.receive_json()
        if m["type"] == "pong":
            return seen
        seen.append(m)


@pytest.fixture()
def proj(client, api):
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=api.h("owner")).json()["data"]["id"]
    api.user("bob"), api.user("eve")
    client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=api.h("owner"))
    return pid


def test_rejects_missing_or_bad_token(client, api):
    for url in ("/api/ws", "/api/ws?token=garbage"):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(url):
                pass


def test_revoked_token_is_rejected(client, api):
    token = api.h("owner")["Authorization"].split()[1]
    client.post("/api/auth/logout", headers=api.h("owner"))
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/ws?token={token}"):
            pass


def test_ready_message_lists_only_member_projects(client, api, proj):
    with connect(client, api, "bob") as ws:
        assert ws.receive_json() == {"type": "ready", "projects": [proj]}
    with connect(client, api, "eve") as ws:
        assert ws.receive_json() == {"type": "ready", "projects": []}


def test_members_receive_live_task_events_outsiders_do_not(client, api, proj):
    with connect(client, api, "bob") as bob, connect(client, api, "eve") as eve:
        bob.receive_json(), eve.receive_json()  # ready
        client.post(f"/api/projects/{proj}/tasks", json={"title": "Live!"}, headers=api.h("owner"))
        msg = bob.receive_json()
        assert msg["type"] == "event" and msg["action"] == "task.created" and msg["project_id"] == proj
        assert msg["actor"]["id"] == api.uid("owner") and "Live!" in msg["message"]
        assert drain_until_pong(eve) == []  # non-member got nothing


def test_status_change_is_pushed(client, api, proj):
    t = client.post(f"/api/projects/{proj}/tasks", json={"title": "T"}, headers=api.h("owner")).json()["data"]
    with connect(client, api, "bob") as bob:
        bob.receive_json()
        client.patch(f"/api/tasks/{t['id']}", json={"status": "In Progress"}, headers=api.h("owner"))
        m = bob.receive_json()
        assert m["action"] == "task.status_changed" and m["entity_id"] == t["id"] and m["details"]["to"] == "In Progress"


def test_new_member_is_subscribed_live_and_removed_member_is_cut_off(client, api, proj):
    h = api.h("owner")
    with connect(client, api, "eve") as eve:
        eve.receive_json()
        client.post(f"/api/projects/{proj}/members", json={"user_id": api.uid("eve")}, headers=h)
        assert eve.receive_json()["action"] == "member.added"  # joined the room without reconnecting
        client.post(f"/api/projects/{proj}/tasks", json={"title": "after join"}, headers=h)
        assert eve.receive_json()["action"] == "task.created"

        client.delete(f"/api/projects/{proj}/members/{api.uid('eve')}", headers=h)
        assert eve.receive_json()["action"] == "member.removed"  # told, then unsubscribed
        client.post(f"/api/projects/{proj}/tasks", json={"title": "secret"}, headers=h)
        assert drain_until_pong(eve) == []


def test_project_deletion_is_broadcast_then_room_closed(client, api, proj):
    with connect(client, api, "bob") as bob:
        bob.receive_json()
        client.delete(f"/api/projects/{proj}", headers=api.h("owner"))
        assert bob.receive_json()["action"] == "project.deleted"


def test_subscribe_message_is_authorised_by_policy(client, api, proj):
    with connect(client, api, "eve") as eve:
        eve.receive_json()
        eve.send_json({"action": "subscribe", "project_id": proj})
        assert eve.receive_json()["type"] == "error"
        client.post(f"/api/projects/{proj}/tasks", json={"title": "x"}, headers=api.h("owner"))
        assert drain_until_pong(eve) == []
    with connect(client, api, "bob") as bob:
        bob.receive_json()
        bob.send_json({"action": "subscribe", "project_id": proj})
        assert bob.receive_json() == {"type": "subscribed", "project_id": proj}


def test_unknown_messages_get_an_error_not_a_crash(client, api, proj):
    with connect(client, api, "bob") as bob:
        bob.receive_json()
        bob.send_json({"hello": "world"})
        assert bob.receive_json()["type"] == "error"
        assert drain_until_pong(bob) == []


def test_creator_connected_before_creating_project_gets_live_updates(client, api):
    """Regression: sockets opened before a project existed must join its room on creation."""
    with connect(client, api, "owner") as owner:
        assert owner.receive_json() == {"type": "ready", "projects": []}
        pid = client.post("/api/projects", json={"name": "Fresh"}, headers=api.h("owner")).json()["data"]["id"]
        assert owner.receive_json()["action"] == "project.created"
        api.user("bob")
        client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=api.h("owner"))
        assert owner.receive_json()["action"] == "member.added"
        client.post(f"/api/projects/{pid}/tasks", json={"title": "mine"}, headers=api.h("bob"))
        assert owner.receive_json()["action"] == "task.created"
