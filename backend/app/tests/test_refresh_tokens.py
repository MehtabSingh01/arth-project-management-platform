from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import RefreshToken

pytestmark = pytest.mark.api


def login(client, api, who="alice"):
    api.user(who)
    r = client.post("/api/auth/login", json={"email": f"{who}@example.com", "password": "Passw0rdX"})
    assert r.status_code == 200
    return r.json()["data"]


def test_login_returns_refresh_token_and_hides_it_in_db(client, api, db_session):
    data = login(client, api)
    assert data["refresh_token"] and data["refresh_expires_at"]
    stored = db_session.scalars(select(RefreshToken)).all()
    assert all(t.token_hash != data["refresh_token"] for t in stored)  # only a hash is stored


def test_refresh_rotates_and_new_access_token_works(client, api):
    data = login(client, api)
    r = client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 200
    new = r.json()["data"]
    assert new["refresh_token"] != data["refresh_token"]
    h = {"Authorization": f"Bearer {new['access_token']}"}
    assert client.get("/api/auth/me", headers=h).status_code == 200


def test_reusing_a_rotated_token_revokes_the_whole_family(client, api):
    first = login(client, api)
    second = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]}).json()["data"]
    # attacker (or buggy client) replays the old token
    replay = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert replay.status_code == 401 and "already been used" in replay.json()["message"]
    # the legitimately rotated token is now dead too
    assert client.post("/api/auth/refresh", json={"refresh_token": second["refresh_token"]}).status_code == 401


def test_invalid_and_expired_refresh_tokens(client, api, db_session):
    assert client.post("/api/auth/refresh", json={"refresh_token": "nope"}).status_code == 401
    assert client.post("/api/auth/refresh", json={}).status_code == 422
    data = login(client, api)
    for row in db_session.scalars(select(RefreshToken)):
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    r = client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 401 and "expired" in r.json()["message"]


def test_logout_with_refresh_token_revokes_it(client, api):
    data = login(client, api)
    h = {"Authorization": f"Bearer {data['access_token']}"}
    assert client.post("/api/auth/logout", json={"refresh_token": data["refresh_token"]}, headers=h).status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]}).status_code == 401


def test_logout_cannot_revoke_someone_elses_refresh_token(client, api):
    alice, bob = login(client, api, "alice"), login(client, api, "bob")
    h = {"Authorization": f"Bearer {bob['access_token']}"}
    client.post("/api/auth/logout", json={"refresh_token": alice["refresh_token"]}, headers=h)
    assert client.post("/api/auth/refresh", json={"refresh_token": alice["refresh_token"]}).status_code == 200


def test_sessions_are_independent_families(client, api):
    a, b = login(client, api), login(client, api)  # two devices
    client.post("/api/auth/refresh", json={"refresh_token": a["refresh_token"]})
    assert client.post("/api/auth/refresh", json={"refresh_token": b["refresh_token"]}).status_code == 200
