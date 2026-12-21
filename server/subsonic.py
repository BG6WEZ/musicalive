"""
Built-in OpenSubsonic / Subsonic v1.16.1 REST API for MusicAlive.
Allows mobile & desktop Subsonic clients (Yinliu / Symfonium / Amperfy / Substreamer / Feishin)
to connect directly to MusicAlive without running a separate Navidrome container.
"""
import asyncio
import hashlib
import io
import mimetypes
import random
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image, ImageOps

from server.library_scanner import LibraryManager

SUBSONIC_API_VERSION = "1.16.1"
SUBSONIC_XMLNS = "http://subsonic.org/restapi"
SERVER_TYPE = "MusicAlive"
SERVER_VERSION = "1.2.1"

_MIME_BY_SUFFIX = {
    ".flac": "audio/flac",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".alac": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".ape": "audio/x-ape",
}


def _iso_time(ts: float) -> str:
    if not ts:
        return "2025-01-01T00:00:00Z"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _index_letter(name: str) -> str:
    s = (name or "").strip()
    if not s:
        return "#"
    ch = s[0].upper()
    if "A" <= ch <= "Z":
        return ch
    return "#"


def _guess_mime(rel_path: str) -> str:
    ext = "." + rel_path.rsplit(".", 1)[-1].lower() if "." in rel_path else ""
    if ext in _MIME_BY_SUFFIX:
        return _MIME_BY_SUFFIX[ext]
    mime, _ = mimetypes.guess_type(rel_path)
    return mime or "application/octet-stream"


def _subsonic_error(code: int, message: str, fmt: str = "xml", callback: str = "") -> Response:
    return _format_response(
        payload={"error": {"code": code, "message": message}},
        status="failed",
        fmt=fmt,
        callback=callback,
    )


def _dict_to_xml(parent: ET.Element, key: str, value: Any) -> None:
    if value is None:
        return
    if isinstance(value, list):
        for item in value:
            _dict_to_xml(parent, key, item)
    elif isinstance(value, dict):
        el = ET.SubElement(parent, key)
        for k, v in value.items():
            if v is None:
                continue
            if k == "value" and not isinstance(v, (dict, list)):
                el.text = str(v)
            elif isinstance(v, bool):
                el.set(k, "true" if v else "false")
            elif isinstance(v, (str, int, float)):
                el.set(k, str(v))
            else:
                _dict_to_xml(el, k, v)
    else:
        el = ET.SubElement(parent, key)
        el.text = "true" if isinstance(value, bool) and value else ("false" if isinstance(value, bool) else str(value))


def _format_response(
    payload: Optional[Dict[str, Any]] = None,
    status: str = "ok",
    fmt: str = "xml",
    callback: str = "",
) -> Response:
    fmt_lower = (fmt or "xml").strip().lower()
    base: Dict[str, Any] = {
        "status": status,
        "version": SUBSONIC_API_VERSION,
        "type": SERVER_TYPE,
        "serverVersion": SERVER_VERSION,
        "openSubsonic": True,
    }
    if payload:
        base.update(payload)

    if fmt_lower == "json":
        return JSONResponse(content={"subsonic-response": base})

    if fmt_lower == "jsonp":
        import json

        cb = callback or "callback"
        body = f"{cb}({json.dumps({'subsonic-response': base}, ensure_ascii=False)})"
        return Response(content=body, media_type="application/javascript; charset=utf-8")

    # XML response
    root = ET.Element(
        "subsonic-response",
        attrib={
            "xmlns": SUBSONIC_XMLNS,
            "status": status,
            "version": SUBSONIC_API_VERSION,
            "type": SERVER_TYPE,
            "serverVersion": SERVER_VERSION,
            "openSubsonic": "true",
        },
    )
    if payload:
        for k, v in payload.items():
            if k == "openSubsonicExtensions" and isinstance(v, list):
                wrap = ET.SubElement(root, "openSubsonicExtensions")
                for ext in v:
                    if isinstance(ext, dict):
                        el = ET.SubElement(wrap, "openSubsonicExtension", attrib={"name": str(ext.get("name", ""))})
                        vers = ET.SubElement(el, "versions")
                        for ver in ext.get("versions") or []:
                            ve = ET.SubElement(vers, "version")
                            ve.text = str(ver)
            else:
                _dict_to_xml(root, k, v)
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return Response(content=xml_bytes, media_type="application/xml; charset=utf-8")


def _track_to_song(
    track: Dict[str, Any],
    album_id_map: Dict[Tuple[str, str], str],
    artist_id_map: Dict[str, str],
) -> Dict[str, Any]:
    rel = track.get("rel_path", "")
    suffix = rel.rsplit(".", 1)[-1].lower() if "." in rel else track.get("format", "flac").lower()
    alb_id = album_id_map.get((track.get("artist", ""), track.get("album", "")), "")
    art_id = artist_id_map.get(track.get("artist", ""), "")
    song: Dict[str, Any] = {
        "id": track["id"],
        "parent": alb_id or "1",
        "isDir": False,
        "title": track.get("title") or "Unknown",
        "album": track.get("album") or "Unknown Album",
        "artist": track.get("artist") or "Unknown Artist",
        "genre": track.get("genre") or "未分类",
        "size": int(track.get("size_bytes") or 0),
        "contentType": _guess_mime(rel),
        "suffix": suffix,
        "duration": max(0, int(round(float(track.get("duration") or 0)))),
        "bitRate": int(track.get("bitrate") or 0),
        "samplingRate": int(track.get("sample_rate") or 44100),
        "bitDepth": int(track.get("bits_per_sample") or 16),
        "path": rel,
        "isVideo": False,
        "created": _iso_time(track.get("mtime") or 0),
        "albumId": alb_id,
        "artistId": art_id,
        "type": "music",
        "mediaType": "song",
    }
    if track.get("has_cover"):
        song["coverArt"] = track["id"]
    return song


def _album_to_entry(
    alb: Dict[str, Any],
    artist_id_map: Dict[str, str],
) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "id": alb["id"],
        "name": alb["album"],
        "artist": alb["artist"],
        "artistId": artist_id_map.get(alb["artist"], ""),
        "songCount": int(alb["track_count"]),
        "duration": max(0, int(round(float(alb["total_duration"] or 0)))),
        "created": _iso_time(alb.get("latest_mtime") or 0),
    }
    if alb.get("has_cover") and alb.get("cover_track_id"):
        entry["coverArt"] = f"al-{alb['id']}"
    return entry


def _artist_to_entry(art: Dict[str, Any]) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "id": art["id"],
        "name": art["name"],
        "albumCount": int(art["album_count"]),
    }
    if art.get("has_cover") and art.get("cover_track_id"):
        entry["coverArt"] = f"ar-{art['id']}"
    return entry


def _verify_auth(params: Dict[str, str], expected_user: str, expected_password: str) -> bool:
    u = params.get("u", "")
    if u != expected_user:
        return False

    # Token-based auth (Subsonic 1.13+): t = md5(password + s)
    token = params.get("t", "")
    salt = params.get("s", "")
    if token and salt:
        expected_token = hashlib.md5((expected_password + salt).encode("utf-8")).hexdigest()
        return token.lower() == expected_token.lower()

    # Plain or hex-encoded password auth
    p = params.get("p", "")
    if not p:
        return False
    if p.startswith("enc:"):
        try:
            decoded = bytes.fromhex(p[4:]).decode("utf-8")
        except Exception:
            return False
        return decoded == expected_password
    return p == expected_password


def _int_param(params: Dict[str, str], name: str, default: int, min_val: int = 0, max_val: int = 10000) -> int:
    raw = params.get(name)
    if raw is None or raw == "":
        return default
    try:
        val = int(raw)
        return max(min_val, min(max_val, val))
    except ValueError:
        return default


def create_subsonic_router(
    library: LibraryManager,
    username: str,
    password: str,
) -> APIRouter:
    router = APIRouter(prefix="/rest", tags=["OpenSubsonic"])

    def _build_maps() -> Tuple[
        List[Dict[str, Any]],
        List[Dict[str, Any]],
        Dict[Tuple[str, str], str],
        Dict[str, str],
    ]:
        albums = library.get_albums()
        artists = library.get_artists()
        album_id_map = {(a["artist"], a["album"]): a["id"] for a in albums}
        artist_id_map = {a["name"]: a["id"] for a in artists}
        return albums, artists, album_id_map, artist_id_map

    def _resolve_cover_track_id(cover_id: str) -> Optional[str]:
        cid = (cover_id or "").strip()
        if not cid:
            return None
        # Prefixed IDs: al-<album_id>, ar-<artist_id>, pl-<playlist_id>, mf-<track_id>
        if cid.startswith("al-"):
            raw = cid[3:]
            for a in library.get_albums():
                if a["id"] == raw:
                    return a.get("cover_track_id")
            return None
        if cid.startswith("ar-"):
            raw = cid[3:]
            for a in library.get_artists():
                if a["id"] == raw:
                    return a.get("cover_track_id")
            return None
        if cid.startswith("pl-"):
            raw = cid[3:]
            for pl in library.list_playlists():
                if pl["id"] == raw:
                    for tid in pl.get("track_ids") or []:
                        t = library.get_track(tid)
                        if t and t.get("has_cover"):
                            return tid
            return None
        if cid.startswith("mf-"):
            cid = cid[3:]

        # Direct track ID
        if library.get_track(cid):
            return cid
        # Fallback: check unprefixed album/artist IDs
        for a in library.get_albums():
            if a["id"] == cid:
                return a.get("cover_track_id")
        for a in library.get_artists():
            if a["id"] == cid:
                return a.get("cover_track_id")
        return None

    async def _extract_params(request: Request) -> Dict[str, str]:
        params: Dict[str, str] = dict(request.query_params)
        if request.method == "POST":
            ctype = (request.headers.get("content-type") or "").lower()
            if "application/x-www-form-urlencoded" in ctype:
                try:
                    raw_body = (await request.body()).decode("utf-8", errors="ignore")
                    for k, v in parse_qsl(raw_body, keep_blank_values=True):
                        if k not in params:
                            params[k] = v
                except Exception:
                    pass
            elif "multipart/form-data" in ctype:
                try:
                    form = await request.form()
                    for k, v in form.items():
                        if isinstance(v, str) and k not in params:
                            params[k] = v
                except Exception:
                    pass
        return params

    @router.api_route("/{method_raw}", methods=["GET", "POST"])
    async def subsonic_dispatch(method_raw: str, request: Request) -> Response:
        params = await _extract_params(request)
        fmt = params.get("f", "xml")
        callback = params.get("callback", "")
        method = method_raw[:-5] if method_raw.endswith(".view") else method_raw

        if not _verify_auth(params, username, password):
            return _subsonic_error(40, "Wrong username or password.", fmt=fmt, callback=callback)

        # --- System ---
        if method == "ping":
            return _format_response(fmt=fmt, callback=callback)

        if method == "getLicense":
            return _format_response(
                payload={
                    "license": {
                        "valid": True,
                        "email": "selfhosted@musicalive.local",
                        "licenseExpires": "2099-12-31T23:59:59Z",
                    }
                },
                fmt=fmt,
                callback=callback,
            )

        if method == "getOpenSubsonicExtensions":
            return _format_response(
                payload={
                    "openSubsonicExtensions": [
                        {"name": "formPost", "versions": [1]},
                        {"name": "songLyrics", "versions": [1]},
                    ]
                },
                fmt=fmt,
                callback=callback,
            )

        if method == "getUser":
            req_user = params.get("username") or username
            return _format_response(
                payload={
                    "user": {
                        "username": req_user,
                        "email": "selfhosted@musicalive.local",
                        "scrobblingEnabled": False,
                        "adminRole": True,
                        "settingsRole": False,
                        "downloadRole": True,
                        "uploadRole": False,
                        "playlistRole": True,
                        "coverArtRole": True,
                        "commentRole": False,
                        "podcastRole": False,
                        "streamRole": True,
                        "jukeboxRole": False,
                        "shareRole": False,
                        "videoConversionRole": False,
                        "folder": [1],
                    }
                },
                fmt=fmt,
                callback=callback,
            )

        if method == "getMusicFolders":
            return _format_response(
                payload={"musicFolders": {"musicFolder": [{"id": 1, "name": "MusicAlive"}]}},
                fmt=fmt,
                callback=callback,
            )

        if method == "getScanStatus":
            stats = library.get_stats()
            return _format_response(
                payload={"scanStatus": {"scanning": False, "count": stats["total_tracks"]}},
                fmt=fmt,
                callback=callback,
            )

        if method == "startScan":
            res = await asyncio.to_thread(library.scan)
            return _format_response(
                payload={"scanStatus": {"scanning": False, "count": res["total_tracks"]}},
                fmt=fmt,
                callback=callback,
            )

        if method == "getMusicDirectory":
            dir_id = params.get("id", "")
            if not dir_id:
                return _subsonic_error(10, "Required parameter 'id' is missing.", fmt=fmt, callback=callback)
            albums, artists, album_id_map, artist_id_map = _build_maps()
            art = next((a for a in artists if a["id"] == dir_id), None)
            if art:
                children = [
                    {
                        "id": al["id"],
                        "parent": art["id"],
                        "isDir": True,
                        "title": al["album"],
                        "album": al["album"],
                        "artist": al["artist"],
                        **({"coverArt": f"al-{al['id']}"} if al.get("has_cover") else {}),
                    }
                    for al in albums
                    if al["artist"] == art["name"]
                ]
                return _format_response(
                    payload={"directory": {"id": art["id"], "name": art["name"], "child": children}},
                    fmt=fmt,
                    callback=callback,
                )
            alb = next((a for a in albums if a["id"] == dir_id), None)
            if alb:
                children = []
                for tid in alb["track_ids"]:
                    t = library.get_track(tid)
                    if t:
                        children.append(_track_to_song(t, album_id_map, artist_id_map))
                return _format_response(
                    payload={
                        "directory": {
                            "id": alb["id"],
                            "parent": artist_id_map.get(alb["artist"], "1"),
                            "name": alb["album"],
                            "child": children,
                        }
                    },
                    fmt=fmt,
                    callback=callback,
                )
            return _subsonic_error(70, "Directory not found.", fmt=fmt, callback=callback)

        # --- Artists & Indexes ---
        if method in {"getArtists", "getIndexes"}:
            _, artists, _, _ = _build_maps()
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            for art in sorted(artists, key=lambda x: x["name"].lower()):
                letter = _index_letter(art["name"])
                grouped.setdefault(letter, []).append(_artist_to_entry(art))
            index_list = [
                {"name": letter, "artist": grouped[letter]}
                for letter in sorted(grouped.keys(), key=lambda x: (x == "#", x))
            ]
            if method == "getIndexes":
                return _format_response(
                    payload={
                        "indexes": {
                            "lastModified": int(library.get_stats().get("last_scan", 0) * 1000),
                            "ignoredArticles": "The El La Los Las Le Les",
                            "index": index_list,
                        }
                    },
                    fmt=fmt,
                    callback=callback,
                )
            return _format_response(
                payload={
                    "artists": {
                        "ignoredArticles": "The El La Los Las Le Les",
                        "index": index_list,
                    }
                },
                fmt=fmt,
                callback=callback,
            )

        if method == "getArtist":
            artist_id = params.get("id", "")
            if not artist_id:
                return _subsonic_error(10, "Required parameter 'id' is missing.", fmt=fmt, callback=callback)
            albums, artists, _, artist_id_map = _build_maps()
            art = next((a for a in artists if a["id"] == artist_id), None)
            if not art:
                return _subsonic_error(70, "Artist not found.", fmt=fmt, callback=callback)
            art_albums = [
                _album_to_entry(al, artist_id_map)
                for al in albums
                if al["artist"] == art["name"]
            ]
            entry = _artist_to_entry(art)
            entry["album"] = art_albums
            return _format_response(payload={"artist": entry}, fmt=fmt, callback=callback)

        # --- Albums ---
        if method in {"getAlbumList2", "getAlbumList"}:
            list_type = (params.get("type") or "newest").strip()
            size = _int_param(params, "size", 10, 1, 500)
            offset = _int_param(params, "offset", 0, 0, 100000)
            genre_filter = (params.get("genre") or "").strip().lower()

            albums, _, _, artist_id_map = _build_maps()
            items = list(albums)

            if list_type == "byGenre" and genre_filter:
                genre_tracks = library.get_tracks()
                matching_albums = {
                    (t["artist"], t["album"])
                    for t in genre_tracks
                    if (t.get("genre") or "").lower() == genre_filter
                }
                items = [a for a in items if (a["artist"], a["album"]) in matching_albums]
            elif list_type == "starred":
                items = []
            elif list_type == "alphabeticalByName":
                items.sort(key=lambda x: x["album"].lower())
            elif list_type == "alphabeticalByArtist":
                items.sort(key=lambda x: (x["artist"].lower(), x["album"].lower()))
            elif list_type == "random":
                random.shuffle(items)
            else:
                # newest / recent / frequent / highest / default: latest_mtime desc
                items.sort(key=lambda x: (-x["latest_mtime"], x["album"].lower()))

            sliced = [_album_to_entry(a, artist_id_map) for a in items[offset : offset + size]]
            wrapper_key = "albumList2" if method == "getAlbumList2" else "albumList"
            return _format_response(payload={wrapper_key: {"album": sliced}}, fmt=fmt, callback=callback)

        if method == "getAlbum":
            album_id = params.get("id", "")
            if not album_id:
                return _subsonic_error(10, "Required parameter 'id' is missing.", fmt=fmt, callback=callback)
            albums, _, album_id_map, artist_id_map = _build_maps()
            alb = next((a for a in albums if a["id"] == album_id), None)
            if not alb:
                return _subsonic_error(70, "Album not found.", fmt=fmt, callback=callback)
            songs = []
            for tid in alb["track_ids"]:
                t = library.get_track(tid)
                if t:
                    songs.append(_track_to_song(t, album_id_map, artist_id_map))
            entry = _album_to_entry(alb, artist_id_map)
            entry["song"] = songs
            return _format_response(payload={"album": entry}, fmt=fmt, callback=callback)

        # --- Songs & Genres ---
        if method == "getSong":
            song_id = params.get("id", "")
            if not song_id:
                return _subsonic_error(10, "Required parameter 'id' is missing.", fmt=fmt, callback=callback)
            track = library.get_track(song_id)
            if not track:
                return _subsonic_error(70, "Song not found.", fmt=fmt, callback=callback)
            _, _, album_id_map, artist_id_map = _build_maps()
            return _format_response(
                payload={"song": _track_to_song(track, album_id_map, artist_id_map)},
                fmt=fmt,
                callback=callback,
            )

        if method == "getGenres":
            genres = library.get_genres()
            genre_entries = [
                {
                    "value": g["name"],
                    "songCount": int(g["track_count"]),
                    "albumCount": int(g["album_count"]),
                }
                for g in genres
            ]
            return _format_response(payload={"genres": {"genre": genre_entries}}, fmt=fmt, callback=callback)

        if method == "getSongsByGenre":
            genre_name = params.get("genre", "").strip()
            count = _int_param(params, "count", 10, 1, 500)
            offset = _int_param(params, "offset", 0, 0, 100000)
            tracks = library.get_tracks(genre=genre_name)
            _, _, album_id_map, artist_id_map = _build_maps()
            songs = [_track_to_song(t, album_id_map, artist_id_map) for t in tracks[offset : offset + count]]
            return _format_response(payload={"songsByGenre": {"song": songs}}, fmt=fmt, callback=callback)

        if method == "getRandomSongs":
            size = _int_param(params, "size", 10, 1, 500)
            genre_name = params.get("genre", "").strip()
            tracks = library.get_tracks(genre=genre_name) if genre_name else library.get_tracks()
            chosen = random.sample(tracks, min(size, len(tracks))) if tracks else []
            _, _, album_id_map, artist_id_map = _build_maps()
            songs = [_track_to_song(t, album_id_map, artist_id_map) for t in chosen]
            return _format_response(payload={"randomSongs": {"song": songs}}, fmt=fmt, callback=callback)

        # --- Search ---
        if method in {"search3", "search2"}:
            raw_q = (params.get("query") or "").strip()
            if len(raw_q) >= 2 and raw_q[0] == '"' and raw_q[-1] == '"':
                raw_q = raw_q[1:-1].strip()
            q = raw_q.lower()

            artist_count = _int_param(params, "artistCount", 20, 0, 500)
            artist_offset = _int_param(params, "artistOffset", 0, 0, 100000)
            album_count = _int_param(params, "albumCount", 20, 0, 500)
            album_offset = _int_param(params, "albumOffset", 0, 0, 100000)
            song_count = _int_param(params, "songCount", 20, 0, 500)
            song_offset = _int_param(params, "songOffset", 0, 0, 100000)

            albums, artists, album_id_map, artist_id_map = _build_maps()
            matched_artists = [
                _artist_to_entry(a)
                for a in artists
                if not q or q in a["name"].lower()
            ][artist_offset : artist_offset + artist_count]

            matched_albums = [
                _album_to_entry(a, artist_id_map)
                for a in albums
                if not q or q in a["album"].lower() or q in a["artist"].lower()
            ][album_offset : album_offset + album_count]

            matched_tracks = library.get_tracks(query=raw_q)
            matched_songs = [
                _track_to_song(t, album_id_map, artist_id_map)
                for t in matched_tracks[song_offset : song_offset + song_count]
            ]

            wrapper = "searchResult3" if method == "search3" else "searchResult2"
            return _format_response(
                payload={
                    wrapper: {
                        "artist": matched_artists,
                        "album": matched_albums,
                        "song": matched_songs,
                    }
                },
                fmt=fmt,
                callback=callback,
            )

        # --- Playlists ---
        if method == "getPlaylists":
            playlists = library.list_playlists()
            entries = []
            for pl in playlists:
                tids = pl.get("track_ids") or []
                total_dur = 0.0
                has_cov = False
                for tid in tids:
                    t = library.get_track(tid)
                    if t:
                        total_dur += float(t.get("duration") or 0)
                        if t.get("has_cover"):
                            has_cov = True
                item: Dict[str, Any] = {
                    "id": pl["id"],
                    "name": pl["name"],
                    "comment": pl.get("description") or "",
                    "owner": username,
                    "public": True,
                    "songCount": len(tids),
                    "duration": max(0, int(round(total_dur))),
                    "created": _iso_time(pl.get("created_at") or 0),
                    "changed": _iso_time(pl.get("updated_at") or pl.get("created_at") or 0),
                }
                if has_cov:
                    item["coverArt"] = f"pl-{pl['id']}"
                entries.append(item)
            return _format_response(payload={"playlists": {"playlist": entries}}, fmt=fmt, callback=callback)

        if method == "getPlaylist":
            pid = params.get("id", "")
            if not pid:
                return _subsonic_error(10, "Required parameter 'id' is missing.", fmt=fmt, callback=callback)
            pl = next((p for p in library.list_playlists() if p["id"] == pid), None)
            if not pl:
                return _subsonic_error(70, "Playlist not found.", fmt=fmt, callback=callback)
            _, _, album_id_map, artist_id_map = _build_maps()
            songs = []
            total_dur = 0.0
            for tid in pl.get("track_ids") or []:
                t = library.get_track(tid)
                if t:
                    songs.append(_track_to_song(t, album_id_map, artist_id_map))
                    total_dur += float(t.get("duration") or 0)
            entry: Dict[str, Any] = {
                "id": pl["id"],
                "name": pl["name"],
                "comment": pl.get("description") or "",
                "owner": username,
                "public": True,
                "songCount": len(songs),
                "duration": max(0, int(round(total_dur))),
                "created": _iso_time(pl.get("created_at") or 0),
                "changed": _iso_time(pl.get("updated_at") or pl.get("created_at") or 0),
                "entry": songs,
            }
            return _format_response(payload={"playlist": entry}, fmt=fmt, callback=callback)

        # --- Streaming, Download & Cover Art ---
        if method in {"stream", "download"}:
            song_id = params.get("id", "")
            if not song_id:
                return _subsonic_error(10, "Required parameter 'id' is missing.", fmt=fmt, callback=callback)
            p = library.get_track_path(song_id)
            if not p or not p.is_file():
                return _subsonic_error(70, "Song not found.", fmt=fmt, callback=callback)
            mime = _guess_mime(p.name)
            if method == "download":
                return FileResponse(path=str(p), media_type=mime, filename=p.name)
            return FileResponse(path=str(p), media_type=mime)

        if method == "getCoverArt":
            cover_id = params.get("id", "")
            tid = _resolve_cover_track_id(cover_id)
            if not tid:
                return _subsonic_error(70, "Cover art not found.", fmt=fmt, callback=callback)
            cov = library.get_cover_data(tid)
            if not cov:
                return _subsonic_error(70, "Cover art not found.", fmt=fmt, callback=callback)
            path, raw_bytes, mime = cov
            size = _int_param(params, "size", 0, 0, 2048)

            if size > 0:
                data = raw_bytes if raw_bytes is not None else (path.read_bytes() if path and path.is_file() else b"")
                if data:
                    try:
                        with Image.open(io.BytesIO(data)) as img:
                            fitted = ImageOps.fit(img.convert("RGB"), (size, size), method=Image.Resampling.LANCZOS)
                            buf = io.BytesIO()
                            fitted.save(buf, format="JPEG", quality=88, optimize=True)
                            return Response(
                                content=buf.getvalue(),
                                media_type="image/jpeg",
                                headers={"Cache-Control": "public, max-age=86400"},
                            )
                    except Exception:
                        pass

            if path is not None:
                return FileResponse(path=str(path), media_type=mime, headers={"Cache-Control": "public, max-age=86400"})
            return Response(
                content=raw_bytes or b"",
                media_type=mime,
                headers={"Cache-Control": "public, max-age=86400"},
            )

        # --- Lyrics ---
        if method == "getLyricsBySongId":
            song_id = params.get("id", "")
            track = library.get_track(song_id)
            if not track:
                return _format_response(payload={"lyricsList": {"structuredLyrics": []}}, fmt=fmt, callback=callback)
            lines = library.get_lyrics(song_id)
            if not lines:
                return _format_response(payload={"lyricsList": {"structuredLyrics": []}}, fmt=fmt, callback=callback)
            structured = [
                {
                    "displayArtist": track.get("artist") or "",
                    "displayTitle": track.get("title") or "",
                    "lang": "und",
                    "synced": True,
                    "line": [
                        {"start": int(round(line["time"] * 1000)), "value": line["text"]}
                        for line in lines
                    ],
                }
            ]
            return _format_response(
                payload={"lyricsList": {"structuredLyrics": structured}},
                fmt=fmt,
                callback=callback,
            )

        if method == "getLyrics":
            artist_q = (params.get("artist") or "").strip().lower()
            title_q = (params.get("title") or "").strip().lower()
            matched_id = None
            for t in library.get_tracks():
                if title_q and title_q in t["title"].lower() and (not artist_q or artist_q in t["artist"].lower()):
                    if t.get("has_lrc"):
                        matched_id = t["id"]
                        break
            if not matched_id:
                return _format_response(
                    payload={"lyrics": {"artist": params.get("artist", ""), "title": params.get("title", ""), "value": ""}},
                    fmt=fmt,
                    callback=callback,
                )
            lines = library.get_lyrics(matched_id)
            text = "\n".join(line["text"] for line in lines)
            return _format_response(
                payload={"lyrics": {"artist": params.get("artist", ""), "title": params.get("title", ""), "value": text}},
                fmt=fmt,
                callback=callback,
            )

        # --- Compatibility Stubs ---
        if method in {"getStarred2", "getStarred"}:
            key = "starred2" if method == "getStarred2" else "starred"
            return _format_response(
                payload={key: {"artist": [], "album": [], "song": []}},
                fmt=fmt,
                callback=callback,
            )

        if method == "getBookmarks":
            return _format_response(payload={"bookmarks": {"bookmark": []}}, fmt=fmt, callback=callback)

        if method == "getInternetRadioStations":
            return _format_response(
                payload={"internetRadioStations": {"internetRadioStation": []}},
                fmt=fmt,
                callback=callback,
            )

        if method in {"scrobble", "getPlayQueue", "savePlayQueue"}:
            return _format_response(fmt=fmt, callback=callback)

        return _subsonic_error(0, f"Unsupported OpenSubsonic endpoint: {method}", fmt=fmt, callback=callback)

    return router
