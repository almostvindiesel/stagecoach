"""
Synchronous Redis cache for Spotify data that doesn't change often.
Used from within threads (asyncio.to_thread) where async Redis isn't available.
"""
import json

import redis

from backend.config import settings

_client: redis.Redis = None

ARTIST_TTL = 60 * 60 * 24      # 24h — artist metadata barely changes
TRACKS_TTL = 60 * 60 * 24      # 24h — top tracks stable enough


def _r() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


def get_artist(name: str):
    raw = _r().get(f"artist:{name.lower().strip()}")
    return json.loads(raw) if raw else None


def set_artist(name: str, data: dict) -> None:
    _r().setex(f"artist:{name.lower().strip()}", ARTIST_TTL, json.dumps(data))


def get_artist_tracks(artist_id: str):
    raw = _r().get(f"tracks:{artist_id}")
    return json.loads(raw) if raw else None


def set_artist_tracks(artist_id: str, tracks: list) -> None:
    _r().setex(f"tracks:{artist_id}", TRACKS_TTL, json.dumps(tracks))
