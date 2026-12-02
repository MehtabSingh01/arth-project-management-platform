import json

import pytest

from app.core import cache

pytestmark = pytest.mark.api


class FakeRedis:
    def __init__(self):
        self.store, self.ttls, self.reads = {}, {}, 0

    def get(self, k):
        self.reads += 1
        return self.store.get(k)

    def setex(self, k, ttl, v):
        self.store[k], self.ttls[k] = v, ttl

    def delete(self, *keys):
        for k in keys:
            self.store.pop(k, None)


@pytest.fixture()
def redis():
    r = FakeRedis()
    cache.set_client(r)
    return r


def stats(client, api, who="owner"):
    return client.get("/api/dashboard/stats", headers=api.h(who)).json()["data"]


def test_dashboard_is_cached_per_user_with_ttl(client, api, redis):
    uid = api.uid("owner")
    client.post("/api/projects", json={"name": "A1"}, headers=api.h("owner"))
    first = stats(client, api)
    key = cache.dashboard_key(uid)
    assert key in redis.store and redis.ttls[key] == 60
    assert json.loads(redis.store[key])["total_projects"] == 1
    assert stats(client, api) == first  # served from cache


def test_cache_hit_skips_the_database(client, api, redis, monkeypatch):
    stats(client, api)  # warm
    from app.services import dashboard_service

    monkeypatch.setattr(dashboard_service, "_compute_stats", lambda *a: pytest.fail("DB was queried"))
    stats(client, api)


def test_mutations_invalidate_all_affected_members(client, api, redis):
    h = api.h("owner")
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=h).json()["data"]["id"]
    api.user("bob")
    client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=h)
    assert stats(client, api, "bob")["total_tasks"] == 0 and stats(client, api)["total_tasks"] == 0

    client.post(f"/api/projects/{pid}/tasks", json={"title": "T"}, headers=h)  # owner changes data
    assert cache.dashboard_key(api.uid("bob")) not in redis.store  # bob's cache was dropped too
    assert stats(client, api, "bob")["total_tasks"] == 1


def test_member_removal_and_project_deletion_invalidate(client, api, redis):
    h = api.h("owner")
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=h).json()["data"]["id"]
    api.user("bob")
    client.post(f"/api/projects/{pid}/members", json={"user_id": api.uid("bob")}, headers=h)
    assert stats(client, api, "bob")["total_projects"] == 1
    client.delete(f"/api/projects/{pid}/members/{api.uid('bob')}", headers=h)
    assert stats(client, api, "bob")["total_projects"] == 0  # removed member sees fresh data immediately
    assert stats(client, api)["total_projects"] == 1
    client.delete(f"/api/projects/{pid}", headers=h)
    assert stats(client, api)["total_projects"] == 0


def test_task_status_change_updates_cached_stats(client, api, redis):
    h = api.h("owner")
    pid = client.post("/api/projects", json={"name": "Apollo"}, headers=h).json()["data"]["id"]
    t = client.post(f"/api/projects/{pid}/tasks", json={"title": "T", "description": "d", "assignee_id": api.uid("owner")}, headers=h).json()["data"]
    assert stats(client, api)["completed_tasks"] == 0
    client.patch(f"/api/tasks/{t['id']}", json={"status": "Completed"}, headers=h)
    assert stats(client, api)["completed_tasks"] == 1


def test_users_never_share_cache_entries(client, api, redis):
    client.post("/api/projects", json={"name": "Private"}, headers=api.h("owner"))
    stats(client, api)
    assert stats(client, api, "other")["total_projects"] == 0


def test_redis_outage_falls_back_to_database(client, api):
    class Broken:
        def get(self, *a):
            raise ConnectionError("down")

        setex = delete = get

    cache.set_client(Broken())
    client.post("/api/projects", json={"name": "A1"}, headers=api.h("owner"))
    assert stats(client, api)["total_projects"] == 1  # still correct, just uncached


def test_caching_disabled_without_redis_url(client, api):
    cache.set_client(None)
    assert stats(client, api)["total_projects"] == 0
