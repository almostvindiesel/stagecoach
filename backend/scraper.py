import json
import re
from typing import Optional

import anthropic
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from backend.config import settings

MAX_PAGE_TEXT_CHARS = 12_000

_anthropic_client: Optional[anthropic.AsyncAnthropic] = None


def get_anthropic_client() -> anthropic.AsyncAnthropic:
    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    return _anthropic_client


class ScraperError(Exception):
    pass


async def fetch_page_text(url: str) -> str:
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle", timeout=30_000)
            text = await page.inner_text("body")
            await browser.close()
            return text
    except PlaywrightTimeoutError as e:
        raise ScraperError(f"Page timed out loading {url}: {e}") from e
    except Exception as e:
        raise ScraperError(f"Failed to fetch {url}: {e}") from e


async def extract_artists_with_llm(page_text: str) -> dict:
    """Returns {"artists": [...], "festival_name": "..."}"""
    truncated = page_text[:MAX_PAGE_TEXT_CHARS]
    client = get_anthropic_client()

    response = await client.messages.create(
        model="claude-opus-4-6",
        max_tokens=4096,
        system=(
            "You are an assistant that extracts information from festival website text. "
            "Return ONLY a valid JSON object with two keys:\n"
            "  'festival_name': the full human-readable name of the festival (e.g. 'Beyond Wonderland SoCal')\n"
            "  'artists': an array of all artist/performer name strings\n"
            "Do not include placeholder names like 'TBA' or 'TBD'.\n"
            'Example: {"festival_name": "Coachella", "artists": ["Taylor Swift", "The Weeknd"]}'
        ),
        messages=[
            {
                "role": "user",
                "content": f"Extract the festival name and all artist names from this festival website text:\n\n{truncated}",
            }
        ],
    )

    raw = next(block.text for block in response.content if block.type == "text")
    decoder = json.JSONDecoder()
    start = raw.find('{')
    if start == -1:
        return {"festival_name": "Festival", "artists": []}
    parsed, _ = decoder.raw_decode(raw, start)

    artists_raw = parsed.get("artists", [])
    seen: set[str] = set()
    artists: list[str] = []
    for name in artists_raw:
        if not isinstance(name, str):
            continue
        cleaned = name.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            artists.append(cleaned)

    return {
        "festival_name": parsed.get("festival_name", "Festival").strip(),
        "artists": artists,
    }


async def scrape_festival_artists(url: str) -> dict:
    page_text = await fetch_page_text(url)
    return await extract_artists_with_llm(page_text)
