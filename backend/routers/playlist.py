import asyncio
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response

from backend.session import get_current_session, save_session
from backend.spotify import add_tracks_to_playlist, create_playlist, get_spotify_client

router = APIRouter()


def _build_playlist(sp, ranked_artists: list[dict], festival_url: str, playlist_name: str):
    all_uris = []
    for artist in ranked_artists:
        all_uris.extend(artist.get("track_uris", []))

    if not all_uris:
        raise ValueError("No tracks available to add to playlist")

    playlist_id, playlist_url = create_playlist(
        sp,
        name=playlist_name,
        description=f"Artists from {festival_url} matched to your taste · Made by Stage Coach",
    )
    add_tracks_to_playlist(sp, playlist_id, all_uris)
    return playlist_url


@router.post("/api/playlist")
async def create_playlist_endpoint(
    response: Response,
    session: tuple = Depends(get_current_session),
):
    session_id, session_data = session

    token_info = session_data.get("spotify_token")
    if not token_info:
        raise HTTPException(status_code=401, detail="Spotify not connected")

    ranked_artists = session_data.get("ranked_artists")
    if not ranked_artists:
        raise HTTPException(status_code=400, detail="No ranked artists — run /api/analyze first")

    festival_name = session_data.get("festival_name", "Festival")
    year = datetime.now().year
    playlist_name = f"{festival_name} - {year} [StageCoach]"
    festival_url = session_data.get("festival_url", "")
    sp = get_spotify_client(token_info)

    try:
        playlist_url = await asyncio.to_thread(
            _build_playlist, sp, ranked_artists, festival_url, playlist_name
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    session_data["playlist_url"] = playlist_url
    await save_session(session_id, session_data)

    return {"playlist_url": playlist_url}
