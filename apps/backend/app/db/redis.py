from __future__ import annotations

import redis as sync_redis
import redis.asyncio as aioredis
from upstash_redis import Redis as UpstashRestRedis

from app.core.config import get_settings

_async_redis: aioredis.Redis | None = None
_sync_redis: sync_redis.Redis | None = None
_upstash_rest: UpstashRestRedis | None = None


def get_async_redis() -> aioredis.Redis:
    global _async_redis
    if _async_redis is None:
        settings = get_settings()
        _async_redis = aioredis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_timeout=5.0,
            max_connections=10,
        )
    return _async_redis


def get_sync_redis() -> sync_redis.Redis:
    global _sync_redis
    if _sync_redis is None:
        settings = get_settings()
        _sync_redis = sync_redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_timeout=5.0,
            max_connections=10,
        )
    return _sync_redis


def get_upstash_rest_redis() -> UpstashRestRedis | None:
    global _upstash_rest
    settings = get_settings()
    if not settings.UPSTASH_REDIS_REST_URL or not settings.UPSTASH_REDIS_REST_TOKEN:
        return None
    if _upstash_rest is None:
        _upstash_rest = UpstashRestRedis(
            url=settings.UPSTASH_REDIS_REST_URL,
            token=settings.UPSTASH_REDIS_REST_TOKEN,
        )
    return _upstash_rest


async def check_redis_health() -> bool:
    try:
        client = get_async_redis()
        return bool(await client.ping())
    except Exception:
        rest = get_upstash_rest_redis()
        if rest is not None:
            try:
                rest.set("evalops:health", "1", ex=10)
                return rest.get("evalops:health") == "1"
            except Exception:
                return False
        return False
