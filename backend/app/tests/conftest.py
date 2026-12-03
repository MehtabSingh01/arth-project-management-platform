import os

# Must be set before the app is imported.
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "sqlite://")  # set to a Postgres URL to test against it
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-1234"
os.environ["ENVIRONMENT"] = "test"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["BACKGROUND_SYNC"] = "true"  # run jobs inline so tests are deterministic
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["REDIS_URL"] = ""
import tempfile  # noqa: E402

_UPLOAD_TMP = tempfile.mkdtemp(prefix="arth-uploads-")
os.environ["UPLOAD_DIR"] = _UPLOAD_TMP
os.environ["MAX_UPLOAD_MB"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database.base import Base  # noqa: E402
from app.database.connection import build_engine, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_state():
    from app.core import cache, email
    from app.core.realtime import manager

    email.outbox.clear()
    cache.set_client(None)
    manager.rooms.clear()
    manager.sockets.clear()
    yield


@pytest.fixture()
def db_session():
    engine = build_engine(TEST_DB_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


class Api:
    """Small helper that registers/logs in users and keeps their auth headers."""

    def __init__(self, client: TestClient):
        self.client = client
        self.users: dict[str, dict] = {}

    def user(self, key: str) -> dict:
        if key not in self.users:
            email = f"{key}@example.com"
            r = self.client.post(
                "/api/auth/register", json={"name": key.title() + " User", "email": email, "password": "Passw0rdX"}
            )
            assert r.status_code == 201, r.text
            r = self.client.post("/api/auth/login", json={"email": email, "password": "Passw0rdX"})
            data = r.json()["data"]
            self.users[key] = {
                "id": data["user"]["id"],
                "email": email,
                "headers": {"Authorization": f"Bearer {data['access_token']}"},
            }
        return self.users[key]

    def h(self, key: str) -> dict:
        return self.user(key)["headers"]

    def uid(self, key: str) -> int:
        return self.user(key)["id"]


@pytest.fixture()
def api(client):
    return Api(client)
