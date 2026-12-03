import io
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import storage
from app.models import ActivityEvent, Attachment

pytestmark = pytest.mark.api


@pytest.fixture()
def task(client, api):
    h = api.h("owner")
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=h).json()["data"]["id"]
    api.user("bob"), api.user("eve")
    client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=h)
    tid = client.post(f"/api/projects/{pid}/tasks", json={"title": "Spec", "description": "d"}, headers=h).json()["data"]["id"]
    return {"pid": pid, "id": tid}


def up(client, api, tid, who="owner", name="notes.txt", data=b"hello world", ctype="text/plain"):
    return client.post(f"/api/tasks/{tid}/attachments", files={"file": (name, io.BytesIO(data), ctype)}, headers=api.h(who))


def files_on_disk():
    return {p.name for p in storage.root().iterdir()}


def test_upload_list_download_roundtrip(client, api, task):
    r = up(client, api, task["id"], data=b"hello world")
    assert r.status_code == 201, r.text
    a = r.json()["data"]
    assert (a["filename"], a["size"], a["content_type"]) == ("notes.txt", 11, "text/plain")
    assert a["uploader"]["id"] == api.uid("owner") and a["can_delete"] is True

    listing = client.get(f"/api/tasks/{task['id']}/attachments", headers=api.h("bob")).json()["data"]
    assert [x["id"] for x in listing] == [a["id"]] and listing[0]["can_delete"] is False  # bob: not uploader/owner

    d = client.get(f"/api/attachments/{a['id']}/download", headers=api.h("bob"))
    assert d.status_code == 200 and d.content == b"hello world"
    assert "attachment" in d.headers["content-disposition"] and "notes.txt" in d.headers["content-disposition"]
    assert d.headers["x-content-type-options"] == "nosniff"


def test_only_members_can_see_upload_or_download(client, api, task):
    a = up(client, api, task["id"]).json()["data"]
    assert up(client, api, task["id"], who="eve").status_code == 403
    assert client.get(f"/api/tasks/{task['id']}/attachments", headers=api.h("eve")).status_code == 403
    assert client.get(f"/api/attachments/{a['id']}/download", headers=api.h("eve")).status_code == 403
    assert client.get(f"/api/attachments/{a['id']}/download").status_code == 401
    assert up(client, api, task["id"], who="bob").status_code == 201  # any member may attach


def test_unknown_task_and_attachment(client, api, task):
    assert up(client, api, 9999).status_code == 404
    assert client.get("/api/attachments/9999/download", headers=api.h("owner")).status_code == 404
    assert client.delete("/api/attachments/9999", headers=api.h("owner")).status_code == 404


def test_size_limit_enforced_and_nothing_left_on_disk(client, api, task):
    before = files_on_disk()
    r = up(client, api, task["id"], name="big.pdf", data=b"x" * (1024 * 1024 + 1))  # limit is 1 MB in tests
    assert r.status_code == 413 and "limit" in r.json()["message"]
    assert files_on_disk() == before
    assert up(client, api, task["id"], name="ok.pdf", data=b"x" * 1024 * 1024).status_code == 201  # exactly at the limit


@pytest.mark.parametrize("name", ["evil.exe", "page.html", "image.svg", "script.js", "noextension", "archive.tar.gz.sh"])
def test_disallowed_extensions_rejected(client, api, task, name):
    before = files_on_disk()
    r = up(client, api, task["id"], name=name)
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "file"
    assert files_on_disk() == before


def test_empty_file_and_missing_file_rejected(client, api, task):
    before = files_on_disk()
    assert up(client, api, task["id"], data=b"").status_code == 422
    assert files_on_disk() == before
    assert client.post(f"/api/tasks/{task['id']}/attachments", headers=api.h("owner")).status_code == 422


def test_filename_is_sanitised_and_never_used_as_a_path(client, api, task, db_session):
    r = up(client, api, task["id"], name="../../etc/passwd.txt")
    assert r.status_code == 201
    assert r.json()["data"]["filename"] == "passwd.txt"
    row = db_session.scalars(select(Attachment)).one()
    assert len(row.stored_name) == 32 and "/" not in row.stored_name
    assert row.stored_name in files_on_disk()
    assert storage.clean_filename("a\x00b\\c\\d.pdf") == "d.pdf"
    assert storage.clean_filename("x" * 300 + ".pdf").endswith(".pdf") and len(storage.clean_filename("x" * 300 + ".pdf")) <= 255
    with pytest.raises(ValueError):
        storage.path_for("../../etc/passwd")


def test_delete_permissions_uploader_or_project_owner(client, api, task):
    bobs = up(client, api, task["id"], who="bob").json()["data"]
    assert client.delete(f"/api/attachments/{bobs['id']}", headers=api.h("eve")).status_code == 403   # outsider
    owners = up(client, api, task["id"], who="owner").json()["data"]
    assert client.delete(f"/api/attachments/{owners['id']}", headers=api.h("bob")).status_code == 403  # member, not uploader/owner
    assert client.delete(f"/api/attachments/{bobs['id']}", headers=api.h("owner")).status_code == 200  # project owner
    again = up(client, api, task["id"], who="bob").json()["data"]
    assert client.delete(f"/api/attachments/{again['id']}", headers=api.h("bob")).status_code == 200   # uploader


def test_delete_removes_bytes_from_disk(client, api, task, db_session):
    a = up(client, api, task["id"]).json()["data"]
    stored = db_session.scalars(select(Attachment.stored_name)).one()
    assert stored in files_on_disk()
    client.delete(f"/api/attachments/{a['id']}", headers=api.h("owner"))
    assert stored not in files_on_disk()
    assert client.get(f"/api/attachments/{a['id']}/download", headers=api.h("owner")).status_code == 404


def test_deleting_task_or_project_removes_files(client, api, task, db_session):
    up(client, api, task["id"])
    t2 = client.post(f"/api/projects/{task['pid']}/tasks", json={"title": "Two"}, headers=api.h("owner")).json()["data"]["id"]
    up(client, api, t2, name="two.txt")
    names = set(db_session.scalars(select(Attachment.stored_name)))
    assert len(names) == 2 and names <= files_on_disk()
    client.delete(f"/api/tasks/{t2}", headers=api.h("owner"))                  # task delete (Todo + owner)
    assert len(names & files_on_disk()) == 1
    client.delete(f"/api/projects/{task['pid']}", headers=api.h("owner"))      # project delete
    assert not (names & files_on_disk())
    assert db_session.scalars(select(Attachment)).first() is None


def test_missing_file_on_disk_gives_404_not_500(client, api, task, db_session):
    a = up(client, api, task["id"]).json()["data"]
    Path(storage.path_for(db_session.scalars(select(Attachment.stored_name)).one())).unlink()
    assert client.get(f"/api/attachments/{a['id']}/download", headers=api.h("owner")).status_code == 404


def test_events_recorded_and_pushed_live(client, api, task, db_session):
    a = up(client, api, task["id"], who="bob").json()["data"]
    client.delete(f"/api/attachments/{a['id']}", headers=api.h("bob"))
    acts = [e["action"] for e in client.get(f"/api/projects/{task['pid']}/activity", headers=api.h("owner")).json()["data"]["items"]]
    assert acts[:2] == ["attachment.deleted", "attachment.added"]

    with client.websocket_connect(f"/api/ws?token={api.h('owner')['Authorization'].split()[1]}") as ws:
        ws.receive_json()
        up(client, api, task["id"], who="bob")
        m = ws.receive_json()
        assert m["action"] == "attachment.added" and m["entity_id"] == task["id"] and m["entity_type"] == "task"
