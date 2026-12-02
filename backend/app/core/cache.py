"""Redis cache with graceful degradation.

If REDIS_URL is empty or Redis is down, every call becomes a no-op / miss and the app
keeps working off the database. Cache problems must never become request failures.
"""
import json
import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger("app.cache")

_client: Any = None
_initialised = False


def _get_client():
    global _client, _initialised
    if not _initialised:
        _initialised = True
        if settings.REDIS_URL:
            try:
                import redis

                _client = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=1, socket_connect_timeout=1)
            except Exception:
                logger.exception("Could not create Redis client; caching disabled")
    return _client


def set_client(client: Any) -> None:
    """Inject a client (tests)."""
    global _client, _initialised
    _client, _initialised = client, True


def get_json(key: str) -> Any | None:
    client = _get_client()
    if client is None:
        return None
    try:
        raw = client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        logger.warning("Cache read failed for %s", key, exc_info=True)
        return None


def set_json(key: str, value: Any, ttl: int) -> None:
    client = _get_client()
    if client is None:
        return
    try:
        client.setex(key, ttl, json.dumps(value))
    except Exception:
        logger.warning("Cache write failed for %s", key, exc_info=True)


def delete(*keys: str) -> None:
    client = _get_client()
    if client is None or not keys:
        return
    try:
        client.delete(*keys)
    except Exception:
        logger.warning("Cache delete failed", exc_info=True)


def dashboard_key(user_id: int) -> str:
    return f"dashboard:stats:{user_id}"


def invalidate_dashboards(user_ids) -> None:
    """Dashboard numbers depend on every project a user belongs to, so any change in a
    project invalidates the dashboard of all of its members."""
    delete(*[dashboard_key(u) for u in set(user_ids)])
