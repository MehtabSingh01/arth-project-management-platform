"""Runs only when a real Redis is available:  REDIS_TEST_URL=redis://localhost:6379/15 pytest -m integration"""
import os

import pytest

from app.core import cache

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("REDIS_TEST_URL"), reason="REDIS_TEST_URL not set"),
]


@pytest.fixture()
def real_redis():
    import redis

    client = redis.Redis.from_url(os.environ["REDIS_TEST_URL"])
    client.flushdb()
    cache.set_client(client)
    yield client
    client.flushdb()
    cache.set_client(None)


def test_dashboard_cache_roundtrip_ttl_and_invalidation_on_real_redis(client, api, real_redis):
    h = api.h("owner")
    key = cache.dashboard_key(api.uid("owner"))
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=h).json()["data"]["id"]
    assert client.get("/api/dashboard/stats", headers=h).json()["data"]["total_projects"] == 1
    assert real_redis.exists(key) and 0 < real_redis.ttl(key) <= 60
    client.post(f"/api/projects/{pid}/tasks", json={"title": "T"}, headers=h)
    assert not real_redis.exists(key)  # invalidated by the mutation
    assert client.get("/api/dashboard/stats", headers=h).json()["data"]["total_tasks"] == 1
