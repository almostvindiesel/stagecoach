from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, HttpUrl

from backend.scraper import ScraperError, scrape_festival_artists
from backend.session import get_current_session, save_session

router = APIRouter()


@router.get("/api/session")
async def get_session_state(
    response: Response,
    session: tuple = Depends(get_current_session),
):
    _, session_data = session
    return {
        "festival_url": session_data.get("festival_url"),
        "festival_artists": session_data.get("festival_artists", []),
        "spotify_connected": "spotify_token" in session_data,
        "has_ranked": "ranked_artists" in session_data,
    }


class ScrapeRequest(BaseModel):
    url: HttpUrl


class ScrapeResponse(BaseModel):
    artists: list[str]
    count: int


@router.post("/api/scrape", response_model=ScrapeResponse)
async def scrape_festival(
    body: ScrapeRequest,
    response: Response,
    session: tuple = Depends(get_current_session),
):
    session_id, session_data = session

    try:
        result = await scrape_festival_artists(str(body.url))
    except ScraperError as e:
        raise HTTPException(status_code=502, detail=str(e))

    artists = result["artists"]
    session_data["festival_url"] = str(body.url)
    session_data["festival_name"] = result["festival_name"]
    session_data["festival_artists"] = artists
    await save_session(session_id, session_data)

    return ScrapeResponse(artists=artists, count=len(artists))
