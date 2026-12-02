"""Integration tests: multi-step workflows and migrations against a real database."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

BACKEND = Path(__file__).resolve().parents[2]


def test_full_collaboration_workflow(client, api):
    """Register -> project -> invite -> task -> assign -> progress -> complete -> delete -> dashboard."""
    h_owner, h_bob = api.h("owner"), api.h("bob")

    pid = client.post("/api/projects", json={"name": "Launch", "description": "v1"}, headers=h_owner).json()["data"]["id"]
    assert client.get(f"/api/projects/{pid}", headers=h_bob).status_code == 403            # not yet invited

    assert client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com"}, headers=h_owner).status_code == 201
    assert client.get(f"/api/projects/{pid}", headers=h_bob).status_code == 200            # now visible

    t = client.post(f"/api/projects/{pid}/tasks", json={
        "title": "Ship it", "description": "Release build", "assignee_id": api.uid("bob"), "priority": "High",
    }, headers=h_owner).json()["data"]
    assert t["status"] == "Todo" and t["assignee"]["id"] == api.uid("bob")

    # owner is creator -> may update; bob is assignee -> may update
    assert client.patch(f"/api/tasks/{t['id']}", json={"status": "In Progress"}, headers=h_bob).status_code == 200
    # In Progress tasks cannot be deleted, even by the owner
    assert client.delete(f"/api/tasks/{t['id']}", headers=h_owner).status_code == 403
    done = client.patch(f"/api/tasks/{t['id']}", json={"status": "Completed"}, headers=h_bob)
    assert done.status_code == 200 and done.json()["data"]["status"] == "Completed"

    for h in (h_owner, h_bob):
        stats = client.get("/api/dashboard/stats", headers=h).json()["data"]
        assert (stats["total_projects"], stats["total_tasks"], stats["completed_tasks"], stats["pending_tasks"]) == (1, 1, 1, 0)
        assert stats["active_projects"] == 0  # nothing left to do

    # removing bob revokes access immediately and unassigns his task
    assert client.delete(f"/api/projects/{pid}/members/{api.uid('bob')}", headers=h_owner).json()["data"] == {"unassigned_tasks": 1}
    assert client.get(f"/api/tasks/{t['id']}", headers=h_bob).status_code == 403
    assert client.get("/api/tasks", headers=h_bob).json()["data"]["total"] == 0

    assert client.delete(f"/api/projects/{pid}", headers=h_owner).status_code == 200
    assert client.get("/api/dashboard/stats", headers=h_owner).json()["data"]["total_tasks"] == 0


def test_token_lifecycle_across_requests(client, api):
    h = api.h("alice")
    assert client.get("/api/projects", headers=h).status_code == 200
    client.post("/api/auth/logout", headers=h)
    assert client.get("/api/projects", headers=h).status_code == 401
    # logging in again issues a fresh, working token
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "Passw0rdX"})
    fresh = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
    assert client.get("/api/projects", headers=fresh).status_code == 200


def test_alembic_migrations_upgrade_match_models_and_downgrade(tmp_path):
    """Run the real migrations on a throwaway SQLite file; `alembic check` fails if models drifted."""
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'mig.db'}"}
    run = lambda *args: subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, capture_output=True, text=True
    )
    up = run("upgrade", "head")
    assert up.returncode == 0, up.stderr
    check = run("check")
    assert check.returncode == 0, check.stdout + check.stderr
    down = run("downgrade", "base")
    assert down.returncode == 0, down.stderr
