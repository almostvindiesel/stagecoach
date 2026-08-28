import logging
import time
from typing import Optional

import spotipy

from backend.spotify import fetch_top_artists, fetch_top_tracks, get_artist_top_tracks, search_artist

logger = logging.getLogger(__name__)

SCORE_TOP_SHORT = 100
SCORE_TOP_MEDIUM = 60
SCORE_TOP_TRACK_ARTIST = 40
SCORE_GENRE_MATCH = 5
SEARCH_DELAY_S = 0.15  # 150ms between requests → ~20 req/s, well under Spotify's limit


def build_taste_profile(
    top_short: list[dict],
    top_medium: list[dict],
    top_tracks: list[dict],
) -> tuple[dict, dict, set, set]:
    short_ids = {a["id"]: a for a in top_short}
    medium_ids = {a["id"]: a for a in top_medium}
    track_artist_ids: set[str] = set()
    for track in top_tracks:
        for artist in track.get("artists", []):
            track_artist_ids.add(artist["id"])
    user_genres: set[str] = set()
    for a in top_short + top_medium:
        user_genres.update(a.get("genres", []))
    return short_ids, medium_ids, track_artist_ids, user_genres


def _dedup_tracks(tracks: list[dict]) -> list[dict]:
    seen: set[str] = set()
    result = []
    for t in tracks:
        uri = t.get("uri")
        if uri and uri not in seen:
            seen.add(uri)
            result.append(t)
    return result


def fetch_taste_profile(sp: spotipy.Spotify) -> dict:
    """Fetch and return user's listening data. Called once and cached in session."""
    top_short, top_medium = fetch_top_artists(sp)
    top_tracks = _dedup_tracks(fetch_top_tracks(sp))
    return {
        "top_short": top_short,
        "top_medium": top_medium,
        "top_tracks": top_tracks,
    }


def _score_artist(
    artist: dict,
    short_id_set: set,
    medium_id_set: set,
    track_artist_ids: set,
    user_genres: set,
) -> int:
    aid = artist["id"]
    score = 0
    if aid in short_id_set:
        score += SCORE_TOP_SHORT
    elif aid in medium_id_set:
        score += SCORE_TOP_MEDIUM
    if aid in track_artist_ids:
        score += SCORE_TOP_TRACK_ARTIST
    score += len(set(artist.get("genres", [])) & user_genres) * SCORE_GENRE_MATCH
    return score


def select_tracks_for_artist(
    sp: spotipy.Spotify,
    artist_id: str,
    artist_name: str,
    top_tracks: list[dict],
    used_uris: set,
    n: int = 3,
) -> list[str]:
    chosen: list[str] = []

    # Prefer tracks the user already knows where this artist is primary
    from_history = 0
    for t in top_tracks:
        if len(chosen) >= n:
            break
        artists = t.get("artists", [])
        if artists and artists[0]["id"] == artist_id and t["uri"] not in used_uris:
            chosen.append(t["uri"])
            used_uris.add(t["uri"])
            from_history += 1

    # Fill from artist's Spotify top tracks — no festival filter here since we
    # explicitly queried this artist; collabs where they aren't artists[0] are fine
    from_spotify = 0
    if len(chosen) < n:
        spotify_tracks = get_artist_top_tracks(sp, artist_id)
        logger.info(
            "[tracks] %s — Spotify returned %d top tracks", artist_name, len(spotify_tracks)
        )
        for t in spotify_tracks:
            if len(chosen) >= n:
                break
            uri = t.get("uri")
            if not uri or uri in used_uris:
                continue
            chosen.append(uri)
            used_uris.add(uri)
            from_spotify += 1

    logger.info(
        "[tracks] %s — picked %d/%d (history=%d, spotify=%d)",
        artist_name, len(chosen), n, from_history, from_spotify,
    )
    return chosen


def rank_festival_artists(
    sp: spotipy.Spotify,
    festival_artists: list[str],
    taste_profile: dict,
    max_artists: int = 30,
    tracks_per_artist: int = 3,
) -> list[dict]:
    top_short = taste_profile["top_short"]
    top_medium = taste_profile["top_medium"]
    top_tracks = taste_profile["top_tracks"]

    logger.info(
        "[rank] Starting — %d festival artists, taste profile: short=%d medium=%d tracks=%d",
        len(festival_artists), len(top_short), len(top_medium), len(top_tracks),
    )

    short_id_set = {a["id"] for a in top_short}
    medium_id_set = {a["id"] for a in top_medium}
    track_artist_ids: set[str] = set()
    for t in top_tracks:
        for a in t.get("artists", []):
            track_artist_ids.add(a["id"])
    user_genres: set[str] = set()
    for a in top_short + top_medium:
        user_genres.update(a.get("genres", []))

    # Search festival artists sequentially with a small delay.
    # Results are cached in Redis so subsequent runs cost 0 API calls.
    scored = []
    not_found = []
    for name in festival_artists:
        artist = search_artist(sp, name)
        if artist:
            s = _score_artist(artist, short_id_set, medium_id_set, track_artist_ids, user_genres)
            scored.append((s, name, artist))
            logger.info("[search] %-30s → found: %-30s (id=%s, score=%d)", name, artist["name"], artist["id"], s)
        else:
            not_found.append(name)
            logger.warning("[search] %-30s → NOT FOUND on Spotify", name)
        time.sleep(SEARCH_DELAY_S)

    logger.info(
        "[rank] Search complete — found=%d, not_found=%d: %s",
        len(scored), len(not_found), not_found,
    )

    scored.sort(key=lambda x: x[0], reverse=True)

    # Collect artists in score order until we have at least min_artists with tracks,
    # capping at max_artists total. Walk the full list so lower-scoring festival
    # artists still fill slots when top artists yield no tracks.
    min_artists = 20
    used_uris: set[str] = set()
    results = []
    skipped_no_tracks = []
    for s, name, artist in scored:
        if len(results) >= max_artists:
            break
        track_uris = select_tracks_for_artist(
            sp, artist["id"], name, top_tracks, used_uris,
            n=tracks_per_artist,
        )
        if not track_uris:
            skipped_no_tracks.append(name)
            logger.warning("[rank] %s — 0 tracks found, skipping", name)
            continue
        image_url = artist["images"][0]["url"] if artist.get("images") else None
        results.append({
            "name": name,
            "artist_id": artist["id"],
            "score": s,
            "track_uris": track_uris,
            "spotify_url": artist["external_urls"].get("spotify"),
            "image_url": image_url,
        })
        logger.info(
            "[rank] Added %s (score=%d, tracks=%d) — %d/%d artists so far",
            name, s, len(track_uris), len(results), max_artists,
        )

    logger.info(
        "[rank] Done — %d artists, %d total tracks, skipped %d with no tracks: %s",
        len(results),
        sum(len(r["track_uris"]) for r in results),
        len(skipped_no_tracks),
        skipped_no_tracks,
    )
    return results
