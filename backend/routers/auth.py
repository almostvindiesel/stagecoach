from fastapi import APIRouter, Depends, Response
from fastapi.responses import RedirectResponse
from spotipy.oauth2 import SpotifyOAuth

from backend.config import settings
from backend.session import get_current_session, get_session, save_session

router = APIRouter()

SPOTIFY_SCOPES = (
    "user-top-read "
    "playlist-modify-public "
    "playlist-modify-private "
    "user-follow-read"
)


def _make_oauth(state: str = None) -> SpotifyOAuth:
    return SpotifyOAuth(
        client_id=settings.spotify_client_id,
        client_secret=settings.spotify_client_secret,
        redirect_uri=settings.spotify_redirect_uri,
        scope=SPOTIFY_SCOPES,
        state=state,
        cache_handler=None,
        show_dialog=False,
    )


@router.get("/api/auth/spotify")
async def spotify_login(
    response: Response,
    session: tuple = Depends(get_current_session),
):
    session_id, _ = session
    oauth = _make_oauth(state=session_id)
    auth_url = oauth.get_authorize_url()
    return RedirectResponse(auth_url)


@router.get("/api/auth/callback")
async def spotify_callback(code: str, state: str):
    """Exchange auth code for tokens and store in the session identified by state."""
    oauth = _make_oauth(state=state)
    token_info = oauth.get_access_token(code, check_cache=False)

    session_data = await get_session(state)
    session_data["spotify_token"] = token_info
    await save_session(state, session_data)

    # Redirect to frontend; session_id cookie was already set earlier
    redirect = RedirectResponse(url="/?spotify=connected")
    redirect.set_cookie(
        key="session_id",
        value=state,
        httponly=True,
        samesite="lax",
        max_age=settings.session_ttl_seconds,
    )
    return redirect
