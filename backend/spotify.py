from typing import Optional

import spotipy

import backend.cache as cache


def get_spotify_client(token_info: dict) -> spotipy.Spotify:
    # retries=0 → fail fast on rate limits instead of waiting hours
    return spotipy.Spotify(auth=token_info["access_token"], retries=0)


def fetch_top_artists(sp: spotipy.Spotify) -> tuple[list[dict], list[dict]]:
    short = sp.current_user_top_artists(limit=50, time_range="short_term").get("items", [])
    medium = sp.current_user_top_artists(limit=50, time_range="medium_term").get("items", [])
    return short, medium


def fetch_top_tracks(sp: spotipy.Spotify) -> list[dict]:
    short = sp.current_user_top_tracks(limit=50, time_range="short_term").get("items", [])
    medium = sp.current_user_top_tracks(limit=50, time_range="medium_term").get("items", [])
    return short + medium


import logging
import re

_log = logging.getLogger(__name__)


def _normalize(s: str) -> str:
    """Lowercase, strip accents loosely, remove non-alphanumeric for comparison."""
    s = s.lower()
    # drop anything in parentheses/brackets (e.g. "(K-Pop Set)", "B2B Øtta")
    s = re.sub(r"[\(\[].*?[\)\]]", "", s)
    # keep only letters and digits
    s = re.sub(r"[^a-z0-9]", "", s)
    return s.strip()


def _names_match(festival_name: str, spotify_name: str) -> bool:
    """Return True if either name contains enough of the other to be a plausible match."""
    fn = _normalize(festival_name)
    sn = _normalize(spotify_name)
    if not fn or not sn:
        return False
    # accept if one is a substring of the other, or they share ≥4-char prefix
    return fn in sn or sn in fn or (len(fn) >= 4 and fn[:4] == sn[:4])


def search_artist(sp: spotipy.Spotify, name: str) -> Optional[dict]:
    cached = cache.get_artist(name)
    if cached is not None:
        return cached or None  # empty dict means "not found"

    # Search with more candidates so we can pick the best name match
    result = sp.search(q=name, type="artist", limit=5)
    items = result.get("artists", {}).get("items", [])

    artist = None
    for candidate in items:
        if _names_match(name, candidate.get("name", "")):
            artist = candidate
            break

    if artist is None:
        _log.warning("[search] No name-matched artist for %r (top result: %s)",
                     name, items[0]["name"] if items else "none")

    cache.set_artist(name, artist if artist else {})
    return artist


def get_artist_top_tracks(sp: spotipy.Spotify, artist_id: str) -> list[dict]:
    cached = cache.get_artist_tracks(artist_id)
    if cached is not None:
        return cached

    tracks = []
    try:
        # artist_top_tracks is deprecated — use search instead
        result = sp.search(
            q=f"artist:{artist_id}",
            type="track",
            limit=10,
            market="US",
        )
        tracks = result.get("tracks", {}).get("items", [])
        # filter to tracks where this artist actually appears
        tracks = [
            t for t in tracks
            if any(a["id"] == artist_id for a in t.get("artists", []))
        ]
    except Exception as e:
        _log.warning("[tracks] search tracks for %s failed: %s", artist_id, e)

    if not tracks:
        # fallback: grab tracks from artist's most recent album
        try:
            albums = sp.artist_albums(artist_id, album_type="album,single", limit=5, country="US")
            for album in (albums.get("items") or []):
                album_tracks = sp.album_tracks(album["id"], limit=5)
                for t in (album_tracks.get("items") or []):
                    if any(a["id"] == artist_id for a in t.get("artists", [])):
                        tracks.append(t)
                    if len(tracks) >= 10:
                        break
                if len(tracks) >= 10:
                    break
        except Exception as e:
            _log.warning("[tracks] album fallback for %s failed: %s", artist_id, e)

    _log.info("[tracks] got %d tracks for artist_id=%s", len(tracks), artist_id)
    cache.set_artist_tracks(artist_id, tracks)
    return tracks


def create_playlist(sp: spotipy.Spotify, name: str, description: str) -> tuple:
    payload = {"name": name, "public": True, "description": description}
    playlist = sp._post("me/playlists", payload=payload)
    return playlist["id"], playlist["external_urls"]["spotify"]


def add_tracks_to_playlist(sp: spotipy.Spotify, playlist_id: str, track_uris: list[str]) -> None:
    for i in range(0, len(track_uris), 100):
        sp.playlist_add_items(playlist_id, track_uris[i:i + 100])
