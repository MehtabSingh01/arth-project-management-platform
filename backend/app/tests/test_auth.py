import jwt

from app.core.config import settings

import pytest as _pytest

pytestmark = _pytest.mark.api


def reg(client, **over):
    body = {"name": "Alice", "email": "alice@example.com", "password": "Passw0rdX", **over}
    return client.post("/api/auth/register", json=body)


def test_register_success_hides_hash(client):
    r = reg(client)
    assert r.status_code == 201
    body = r.json()
    assert body["success"] is True
    assert body["data"]["email"] == "alice@example.com"
    assert "password" not in body["data"] and "password_hash" not in body["data"]


def test_register_duplicate_email_conflict(client):
    reg(client)
    assert reg(client, email="ALICE@example.com").status_code == 409


def test_register_invalid_email(client):
    assert reg(client, email="not-an-email").status_code == 422


def test_register_missing_fields(client):
    r = client.post("/api/auth/register", json={"email": "a@b.co"})
    assert r.status_code == 422
    assert r.json()["success"] is False
    assert {e["field"] for e in r.json()["errors"]} >= {"name", "password"}


def test_register_weak_password(client):
    assert reg(client, password="short1").status_code == 422
    assert reg(client, password="onlyletters").status_code == 422
    assert reg(client, password="12345678").status_code == 422


def test_login_success_returns_jwt_without_sensitive_claims(client):
    reg(client)
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "Passw0rdX"})
    assert r.status_code == 200
    token = r.json()["data"]["access_token"]
    claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    assert set(claims) == {"sub", "iat", "exp", "jti"}


def test_login_wrong_password_and_unknown_user(client):
    reg(client)
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "Wrong123x"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "Passw0rdX"}).status_code == 401


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_me_with_valid_token(client, api):
    r = client.get("/api/auth/me", headers=api.h("alice"))
    assert r.status_code == 200
    assert r.json()["data"]["email"] == "alice@example.com"


def test_expired_token_rejected(client, api):
    api.user("alice")
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(api.uid("alice")), "iat": int((now - timedelta(hours=2)).timestamp()),
         "exp": int((now - timedelta(hours=1)).timestamp()), "jti": "x"},
        settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM,
    )
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert "expired" in r.json()["message"].lower()


def test_logout_revokes_token(client, api):
    h = api.h("alice")
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401
