import json
import uuid

from typing import Optional

import redis.asyncio as aioredis
from fastapi import Cookie, Depends, Response

from backend.config import settings

_redis_client: Optional[aioredis.Redis] = None


def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


async def create_session() -> str:
    session_id = str(uuid.uuid4())
    r = get_redis()
    await r.setex(session_id, settings.session_ttl_seconds, json.dumps({}))
    return session_id


async def get_session(session_id: str) -> dict:
    r = get_redis()
    raw = await r.get(session_id)
    if raw is None:
        return {}
    return json.loads(raw)


async def save_session(session_id: str, data: dict) -> None:
    r = get_redis()
    await r.setex(session_id, settings.session_ttl_seconds, json.dumps(data))


async def get_current_session(
    response: Response,
    session_id: Optional[str] = Cookie(default=None),
) -> tuple:
    if session_id is None:
        session_id = await create_session()
        response.set_cookie(
            key="session_id",
            value=session_id,
            httponly=True,
            samesite="lax",
            max_age=settings.session_ttl_seconds,
        )
        return session_id, {}

    data = await get_session(session_id)
    if not data and data != {}:
        # Session expired or missing — create new one
        session_id = await create_session()
        response.set_cookie(
            key="session_id",
            value=session_id,
            httponly=True,
            samesite="lax",
            max_age=settings.session_ttl_seconds,
        )
        return session_id, {}

    return session_id, data
