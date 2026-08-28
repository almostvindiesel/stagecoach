import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.scraper import ScraperError, extract_artists_with_llm, scrape_festival_artists


# ── helpers ──────────────────────────────────────────────────────────────────

def _make_anthropic_response(artists: list[str]) -> MagicMock:
    content = json.dumps({"artists": artists})
    block = SimpleNamespace(type="text", text=content)
    response = MagicMock()
    response.content = [block]
    return response


# ── extract_artists_with_llm ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_extract_artists_basic():
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(
        return_value=_make_anthropic_response(["Radiohead", "Arcade Fire", "LCD Soundsystem"])
    )
    with patch("backend.scraper.get_anthropic_client", return_value=mock_client):
        result = await extract_artists_with_llm("some page text")
    assert result == ["Radiohead", "Arcade Fire", "LCD Soundsystem"]


@pytest.mark.asyncio
async def test_extract_artists_deduplication():
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(
        return_value=_make_anthropic_response(["Radiohead", "radiohead", "RADIOHEAD", "Arcade Fire"])
    )
    with patch("backend.scraper.get_anthropic_client", return_value=mock_client):
        result = await extract_artists_with_llm("some page text")
    assert result == ["Radiohead", "Arcade Fire"]
    assert len(result) == 2


@pytest.mark.asyncio
async def test_extract_artists_whitespace():
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(
        return_value=_make_anthropic_response(["  Tame Impala  ", "", "   ", "Beach House"])
    )
    with patch("backend.scraper.get_anthropic_client", return_value=mock_client):
        result = await extract_artists_with_llm("some page text")
    assert result == ["Tame Impala", "Beach House"]


@pytest.mark.asyncio
async def test_extract_artists_empty_response():
    mock_client = AsyncMock()
    mock_client.messages.create = AsyncMock(
        return_value=_make_anthropic_response([])
    )
    with patch("backend.scraper.get_anthropic_client", return_value=mock_client):
        result = await extract_artists_with_llm("some page text")
    assert result == []


# ── POST /api/scrape ─────────────────────────────────────────────────────────

@pytest.fixture
def client():
    with patch("backend.session.get_redis") as mock_get_redis:
        mock_redis = AsyncMock()
        mock_redis.ping = AsyncMock(return_value=True)
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.setex = AsyncMock(return_value=True)
        mock_get_redis.return_value = mock_redis

        from backend.main import app
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c


def test_scrape_success(client):
    artists = ["Kendrick Lamar", "SZA", "Tyler the Creator"]
    with patch("backend.routers.scrape.scrape_festival_artists", new=AsyncMock(return_value=artists)):
        response = client.post("/api/scrape", json={"url": "https://example-festival.com/lineup"})
    assert response.status_code == 200
    data = response.json()
    assert data["artists"] == artists
    assert data["count"] == 3


def test_scrape_invalid_url(client):
    response = client.post("/api/scrape", json={"url": "not-a-url"})
    assert response.status_code == 422


def test_scrape_502_on_scraper_error(client):
    with patch(
        "backend.routers.scrape.scrape_festival_artists",
        new=AsyncMock(side_effect=ScraperError("Page timed out")),
    ):
        response = client.post("/api/scrape", json={"url": "https://example-festival.com/lineup"})
    assert response.status_code == 502
    data = response.json()
    assert "detail" in data
    assert "Page timed out" in data["detail"]
