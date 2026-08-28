import asyncio
import logging
import traceback

from fastapi import APIRouter, Depends, HTTPException, Response

from backend.scoring import fetch_taste_profile, rank_festival_artists
from backend.session import get_current_session, save_session
from backend.spotify import get_spotify_client

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/api/analyze")
async def analyze(
    response: Response,
    session: tuple = Depends(get_current_session),
):
    session_id, session_data = session

    token_info = session_data.get("spotify_token")
    if not token_info:
        raise HTTPException(status_code=401, detail="Spotify not connected")

    festival_artists = session_data.get("festival_artists")
    if not festival_artists:
        raise HTTPException(status_code=400, detail="No festival artists — run /api/scrape first")

    sp = get_spotify_client(token_info)

    # Fetch taste profile once and store in session — skips 4 Spotify calls on retry
    taste_profile = session_data.get("taste_profile")
    if not taste_profile:
        try:
            taste_profile = await asyncio.to_thread(_fetch_and_build_profile, sp)
        except Exception as e:
            logger.error("Failed to fetch taste profile:\n%s", traceback.format_exc())
            _raise_spotify_error(e)
        session_data["taste_profile"] = taste_profile
        await save_session(session_id, session_data)

    logger.info(
        "[analyze] Running rank for %d festival artists", len(festival_artists)
    )
    try:
        ranked = await asyncio.to_thread(
            rank_festival_artists, sp, festival_artists, taste_profile
        )
    except Exception as e:
        logger.error("Analysis failed:\n%s", traceback.format_exc())
        _raise_spotify_error(e)

    logger.info(
        "[analyze] Ranked %d artists, %d total tracks",
        len(ranked), sum(len(r["track_uris"]) for r in ranked),
    )
    session_data["ranked_artists"] = ranked
    await save_session(session_id, session_data)

    return {"artists": ranked, "count": len(ranked)}


def _fetch_and_build_profile(sp) -> dict:
    from backend.spotify import fetch_top_artists, fetch_top_tracks
    from backend.scoring import _dedup_tracks, build_taste_profile

    top_short, top_medium = fetch_top_artists(sp)
    top_tracks = _dedup_tracks(fetch_top_tracks(sp))
    short_ids, medium_ids, track_artist_ids, user_genres = build_taste_profile(
        top_short, top_medium, top_tracks
    )
    return {
        "top_short": top_short,
        "top_medium": top_medium,
        "top_tracks": top_tracks,
        "short_ids": list(short_ids.keys()),
        "medium_ids": list(medium_ids.keys()),
        "track_artist_ids": list(track_artist_ids),
        "user_genres": list(user_genres),
    }


def _raise_spotify_error(e: Exception):
    msg = str(e)
    if "429" in msg or "rate" in msg.lower():
        raise HTTPException(
            status_code=429,
            detail="Spotify rate limit hit. Please wait a few minutes and try again.",
        )
    raise HTTPException(status_code=500, detail=msg)
