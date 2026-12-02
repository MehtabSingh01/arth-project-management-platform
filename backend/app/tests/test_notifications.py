from datetime import datetime, timedelta, timezone

import pytest

from app.core import email
from app.services import notification_service

pytestmark = pytest.mark.api


@pytest.fixture()
def proj(client, api):
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=api.h("owner")).json()["data"]["id"]
    api.user("bob")
    client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=api.h("owner"))
    return pid


def subjects(to=None):
    return [m["subject"] for m in email.outbox if to is None or m["to"] == to]


def test_added_to_project_sends_email_to_new_member_only(client, api):
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=api.h("owner")).json()["data"]["id"]
    api.user("bob")
    client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=api.h("owner"))
    assert subjects("bob@example.com") == ['You were added to project "Apollo"']
    assert "Owner User added you" in email.outbox[0]["body"]
    assert subjects("owner@example.com") == []


def test_task_assignment_emails_assignee_on_create_and_reassign(client, api, proj):
    h = api.h("owner")
    t = client.post(f"/api/projects/{proj}/tasks", json={"title": "Ship", "assignee_id": api.uid("bob")}, headers=h).json()["data"]
    assert "Task assigned to you: Ship" in subjects("bob@example.com")
    email.outbox.clear()
    client.patch(f"/api/tasks/{t['id']}", json={"assignee_id": api.uid("owner")}, headers=h)
    assert subjects() == []  # self-assignment is not worth an email
    client.patch(f"/api/tasks/{t['id']}", json={"assignee_id": api.uid("bob")}, headers=h)
    assert len(subjects("bob@example.com")) == 1


def test_no_email_for_non_assignment_changes(client, api, proj):
    t = client.post(f"/api/projects/{proj}/tasks", json={"title": "x", "assignee_id": api.uid("bob")}, headers=api.h("owner")).json()["data"]
    email.outbox.clear()
    client.patch(f"/api/tasks/{t['id']}", json={"title": "y", "priority": "High"}, headers=api.h("owner"))
    assert email.outbox == []


def test_email_failure_never_breaks_the_request(client, api, proj, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("smtp down")

    monkeypatch.setattr("app.services.notification_service.send_email", boom)
    r = client.post(f"/api/projects/{proj}/tasks", json={"title": "x", "assignee_id": api.uid("bob")}, headers=api.h("owner"))
    assert r.status_code == 201


def _task(client, api, proj, hours, **extra):
    due = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
    body = {"title": f"due in {hours}h", "assignee_id": api.uid("bob"), "due_date": due, **extra}
    return client.post(f"/api/projects/{proj}/tasks", json=body, headers=api.h("owner")).json()["data"]


def test_deadline_reminders_sent_once_for_open_assigned_tasks_in_window(client, api, proj, db_session):
    _task(client, api, proj, 5)                                  # due soon -> reminded
    _task(client, api, proj, 72)                                 # outside 24h window
    _task(client, api, proj, -3)                                 # overdue: not "approaching"
    client.post(f"/api/projects/{proj}/tasks", json={"title": "no assignee", "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()}, headers=api.h("owner"))
    done = _task(client, api, proj, 6, description="complete me")
    client.patch(f"/api/tasks/{done['id']}", json={"status": "Completed"}, headers=api.h("bob"))
    email.outbox.clear()

    assert notification_service.send_deadline_reminders(db_session) == 1
    assert subjects() == ["Deadline approaching: due in 5h"] and email.outbox[0]["to"] == "bob@example.com"
    assert notification_service.send_deadline_reminders(db_session) == 0  # idempotent: no duplicates


def test_changing_due_date_rearms_the_reminder(client, api, proj, db_session):
    t = _task(client, api, proj, 5)
    assert notification_service.send_deadline_reminders(db_session) == 1
    assert notification_service.send_deadline_reminders(db_session) == 0
    new_due = (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat()
    client.patch(f"/api/tasks/{t['id']}", json={"due_date": new_due}, headers=api.h("owner"))
    assert notification_service.send_deadline_reminders(db_session) == 1


def test_scheduler_run_once_uses_session_factory(monkeypatch):
    from app.core import scheduler

    calls = []

    class S:
        def close(self):
            calls.append("closed")

    monkeypatch.setattr(scheduler, "SessionLocal", lambda: S())
    monkeypatch.setattr(scheduler.notification_service, "send_deadline_reminders", lambda db: 3)
    assert scheduler.run_once() == 3 and calls == ["closed"]


def test_due_dates_are_normalised_to_utc(client, api, proj):
    r = client.post(f"/api/projects/{proj}/tasks", json={"title": "tz", "due_date": "2026-12-25T05:30:00+05:30"}, headers=api.h("owner"))
    assert r.json()["data"]["due_date"].startswith("2026-12-25T00:00:00")
