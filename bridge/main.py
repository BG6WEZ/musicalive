import asyncio
import ipaddress
import json
import os
import random
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from bridge.device_watcher import load_bridge_config, resolve_drive_root, save_bridge_config, scan_devices
from bridge.fiio_sync import preview_fiio_sync, sync_to_fiio
from bridge.ipod_artwork import append_artworks_to_ipod
from bridge.ipod_itunesdb import (
    allocate_ipod_music_path,
    append_tracks_to_itunesdb,
    patch_track_artworks,
    read_itunesdb_tracks,
)
from bridge.transcoder import resolve_ffmpeg, transcode_for_ipod

_LAN_ORIGIN_REGEX = (
    r"^https?://("
    r"localhost|127\.0\.0\.1|\[::1\]|"
    r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|"
    r"192\.168\.\d{1,3}\.\d{1,3}|"
    r"[a-zA-Z0-9-]+\.local"
    r")(:\d+)?$"
)
_EXTRA_ORIGINS = [
    o.strip()
    for o in os.environ.get("BRIDGE_ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]

app = FastAPI(title="MusicAlive Local Device Bridge", version="1.2.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_EXTRA_ORIGINS,
    allow_origin_regex=_LAN_ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_local_or_lan_url(raw_url: str) -> bool:
    parsed = urlparse((raw_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "::1"} or host.endswith(".local"):
        return True
    if any(urlparse(o).hostname == host for o in _EXTRA_ORIGINS):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private
    except ValueError:
        return False


def _require_bridge_auth(request: Request) -> str:
    """Require both a valid local/LAN Origin header and the local bridge pair token."""
    origin = (request.headers.get("origin") or "").strip()
    if not origin or not _is_local_or_lan_url(origin):
        raise HTTPException(
            status_code=403,
            detail="拒绝未授权来源的写入请求（仅允许来自本机或局域网 MusicAlive 网页发起）",
        )
    expected = (os.environ.get("BRIDGE_PAIR_TOKEN") or load_bridge_config().get("pair_token") or "").strip()
    provided = (request.headers.get("x-bridge-token") or "").strip()
    if not expected or not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="缺少或无效的同步助手配对令牌（请在系统托盘菜单中点击「复制配对令牌」）",
        )
    return origin


def _remember_web_origin(origin: Optional[str]) -> None:
    if not origin or not _is_local_or_lan_url(origin):
        return
    try:
        cfg = load_bridge_config()
        if not cfg.get("web_url_locked") and cfg.get("web_url") != origin:
            cfg["web_url"] = origin
            save_bridge_config(cfg)
    except Exception:
        pass

_clients: Set[WebSocket] = set()
_last_snapshot: Dict[str, Any] = {"devices": [], "removable_candidates": []}
_sync_state: Dict[str, Any] = {
    "running": False,
    "device_id": None,
    "stage": "idle",
    "current": 0,
    "total": 0,
    "percent": 0.0,
    "title": "",
    "error": None,
    "result": None,
    "updated_at": 0,
}


async def _broadcast(event: str, data: Any) -> None:
    dead = []
    payload = json.dumps({"event": event, "data": data}, ensure_ascii=False)
    for ws in list(_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _clients.discard(ws)


async def _device_poll_loop() -> None:
    global _last_snapshot
    prev_sig = ""
    while True:
        try:
            snap = await asyncio.to_thread(scan_devices)
            _last_snapshot = snap
            sig = json.dumps(
                [(d["id"], d["status"], d["drive_letter"], d["track_count"]) for d in snap["devices"]]
                + [(c["drive_letter"], c["label"]) for c in snap["removable_candidates"]],
                sort_keys=True,
            )
            if sig != prev_sig:
                prev_sig = sig
                await _broadcast("devices", snap)
        except Exception:
            pass
        await asyncio.sleep(3.0)


@app.on_event("startup")
async def _on_startup() -> None:
    asyncio.create_task(_device_poll_loop())


@app.get("/health")
def health() -> Dict[str, Any]:
    ffmpeg_path = resolve_ffmpeg()
    return {
        "status": "ok",
        "version": "1.2.1",
        "pair_required": True,
        "ffmpeg_available": bool(ffmpeg_path),
        "ffmpeg_path": ffmpeg_path,
        "device_count": len(_last_snapshot.get("devices") or []),
    }


@app.get("/devices")
def get_devices(refresh: bool = False) -> Dict[str, Any]:
    global _last_snapshot
    if refresh or not _last_snapshot.get("devices"):
        _last_snapshot = scan_devices()
    return _last_snapshot


class BindFiioPayload(BaseModel):
    drive_letter: str
    unbind: bool = False


@app.post("/devices/bind-fiio")
def bind_fiio_drive(payload: BindFiioPayload, request: Request) -> Dict[str, Any]:
    _require_bridge_auth(request)
    raw_dl = payload.drive_letter.strip()
    if os.name == "nt":
        dl = raw_dl.rstrip(":\\/").upper()
        if not dl or len(dl) != 1 or dl == "C":
            raise HTTPException(status_code=400, detail="无效盘符")
        root = resolve_drive_root(dl)
    else:
        dl = raw_dl
        root = resolve_drive_root(dl)
        if not dl or not root.is_dir():
            raise HTTPException(status_code=400, detail="无效挂载路径")
    cfg = load_bridge_config()
    drives = set(cfg.get("fiio_drives") or [])
    marker = root / ".musicalive-fiio.json"
    if payload.unbind:
        drives.discard(dl)
        if marker.is_file():
            try:
                marker.unlink()
            except OSError:
                pass
    else:
        drives.add(dl)
        try:
            marker.write_text(json.dumps({"device": "fiio_x5iii", "bound_at": int(time.time())}), encoding="utf-8")
        except OSError:
            pass
    cfg["fiio_drives"] = sorted(drives)
    save_bridge_config(cfg)
    global _last_snapshot
    _last_snapshot = scan_devices()
    return _last_snapshot


class SyncPreviewPayload(BaseModel):
    device_id: str
    codec: str = "alac"
    tracks: List[Dict[str, Any]]


def _find_device(device_id: str) -> Dict[str, Any]:
    snap = scan_devices()
    for d in snap["devices"]:
        if d["id"] == device_id:
            return d
    raise HTTPException(status_code=404, detail="目标设备未连接")


@app.post("/sync/preview")
def sync_preview(payload: SyncPreviewPayload) -> Dict[str, Any]:
    dev = _find_device(payload.device_id)
    if dev["status"] != "ready" or not dev.get("drive_letter"):
        raise HTTPException(status_code=409, detail="设备尚未就绪（未分配盘符或驱动异常）")

    if dev["type"] == "fiio_x5iii":
        res = preview_fiio_sync(dev["drive_letter"], payload.tracks)
        res["free_bytes"] = dev["free_bytes"]
        res["fits"] = res["estimated_bytes"] < dev["free_bytes"]
        return res

    # iPod Classic preview: deduplicate against existing (title, artist) in iTunesDB
    existing_keys = {
        (t.get("title", "").strip().lower(), t.get("artist", "").strip().lower())
        for t in (dev.get("tracks") or [])
    }
    to_add = []
    skipped = []
    transcode_count = 0
    est_bytes = 0
    for t in payload.tracks:
        key = (t.get("title", "").strip().lower(), t.get("artist", "").strip().lower())
        if key in existing_keys:
            skipped.append(t["id"])
        else:
            to_add.append(t)
            if t.get("needs_ipod_transcode", True):
                transcode_count += 1
            ratio = 0.28 if payload.codec == "aac" else 0.95
            est_bytes += int(t.get("size_bytes", 25 * 1024 * 1024) * ratio)

    return {
        "to_add_count": len(to_add),
        "skipped_count": len(skipped),
        "transcode_count": transcode_count,
        "estimated_bytes": est_bytes,
        "free_bytes": dev["free_bytes"],
        "fits": est_bytes < dev["free_bytes"],
        "to_add_ids": [t["id"] for t in to_add],
    }


class SyncStartPayload(BaseModel):
    device_id: str
    server_url: str
    codec: str = "alac"
    playlist_name: str = ""
    tracks: List[Dict[str, Any]]


def _run_sync_worker(payload: SyncStartPayload, dev: Dict[str, Any], loop: asyncio.AbstractEventLoop) -> None:
    global _sync_state
    def emit(update: Dict[str, Any]) -> None:
        _sync_state.update(update)
        _sync_state["updated_at"] = int(time.time())
        asyncio.run_coroutine_threadsafe(_broadcast("sync_progress", dict(_sync_state)), loop)

    written_audio_files: List[Path] = []
    committed = False
    try:
        if dev["type"] == "fiio_x5iii":
            result = sync_to_fiio(
                server_url=payload.server_url,
                drive_letter=dev["drive_letter"],
                tracks=payload.tracks,
                playlist_name=payload.playlist_name,
                on_progress=emit,
            )
            emit({"running": False, "stage": "done", "percent": 100.0, "result": result, "error": None})
            return

        # Stock iPod Classic sync (download -> FFmpeg 16-bit ALAC/AAC -> append iTunesDB -> Hash58 sign)
        drive_root = resolve_drive_root(dev["drive_letter"])
        db_path = drive_root / "iPod_Control" / "iTunes" / "iTunesDB"
        guid = dev.get("firewire_guid")
        if not guid:
            raise RuntimeError("未能读取 iPod FirewireGuid，中止写入以保护 iTunesDB")

        existing_tracks = read_itunesdb_tracks(db_path)
        existing_by_key = {
            (t.get("title", "").strip().lower(), t.get("artist", "").strip().lower()): t
            for t in existing_tracks
        }
        existing_keys = set(existing_by_key.keys())

        art_db_exists = (drive_root / "iPod_Control" / "Artwork" / "ArtworkDB").is_file()
        missing_art_existing = []
        for t in payload.tracks:
            key = (t.get("title", "").strip().lower(), t.get("artist", "").strip().lower())
            et = existing_by_key.get(key)
            if et and t.get("has_cover") and (not art_db_exists or not et.get("has_artwork")):
                missing_art_existing.append((t, et))

        pending = [
            t for t in payload.tracks
            if (t.get("title", "").strip().lower(), t.get("artist", "").strip().lower()) not in existing_keys
        ]
        total = len(pending)
        if total == 0 and not missing_art_existing:
            emit({"running": False, "stage": "done", "percent": 100.0, "result": {"added_count": 0, "skipped": len(payload.tracks)}, "error": None})
            return

        # Backfill missing covers on already-synced iPod tracks (e.g., after factory reset before ArtworkDB existed)
        patched_art_count = 0
        if missing_art_existing:
            emit({"stage": "rendering_artwork", "title": f"正在为 {len(missing_art_existing)} 首已同步曲目补全专辑封面…", "percent": 15.0 if total else 40.0})
            backfill_entries: List[Dict[str, Any]] = []
            seen_bf: Set[str] = set()
            with httpx.Client(timeout=60.0) as client:
                for srv_t, ipod_t in missing_art_existing:
                    album_key = f"{srv_t.get('artist', '').strip().lower()}::{srv_t.get('album', '').strip().lower()}"
                    if album_key in seen_bf:
                        continue
                    try:
                        cov_resp = client.get(f"{payload.server_url.rstrip('/')}/api/cover/{srv_t['id']}")
                        if cov_resp.status_code == 200 and cov_resp.content:
                            seen_bf.add(album_key)
                            backfill_entries.append({
                                "album_key": album_key,
                                "song_dbid": int(ipod_t.get("dbid") or random.getrandbits(64)),
                                "image_bytes": cov_resp.content,
                            })
                    except Exception:
                        pass
            if backfill_entries:
                art_map = append_artworks_to_ipod(drive_root, guid, backfill_entries)
                updates: Dict[int, Dict[str, int]] = {}
                for srv_t, ipod_t in missing_art_existing:
                    album_key = f"{srv_t.get('artist', '').strip().lower()}::{srv_t.get('album', '').strip().lower()}"
                    info = art_map.get(album_key)
                    if info and ipod_t.get("ipod_track_id"):
                        updates[int(ipod_t["ipod_track_id"])] = info
                if updates:
                    patch_res = patch_track_artworks(db_path, guid, updates)
                    patched_art_count = int(patch_res.get("patched", 0))

        if total == 0:
            emit({
                "running": False,
                "stage": "done",
                "percent": 100.0,
                "result": {
                    "added_count": 0,
                    "skipped": len(payload.tracks),
                    "artworks_written": patched_art_count,
                    "hash58_verified": True,
                },
                "error": None,
            })
            return

        prepared: List[Dict[str, Any]] = []
        artwork_entries: List[Dict[str, Any]] = []
        seen_album_art: Set[str] = set()
        with tempfile.TemporaryDirectory(prefix="musicalive_") as tmpdir:
            tmp_path = Path(tmpdir)
            with httpx.Client(timeout=180.0) as client:
                for idx, t in enumerate(pending, start=1):
                    emit({
                        "current": idx,
                        "total": total,
                        "title": t["title"],
                        "stage": "downloading",
                        "percent": round((idx - 0.7) / total * 100, 1),
                    })
                    ext = "." + (t.get("format") or "flac").lower()
                    src_file = tmp_path / f"{t['id']}{ext}"
                    with client.stream("GET", f"{payload.server_url.rstrip('/')}/api/stream/{t['id']}") as resp:
                        resp.raise_for_status()
                        with open(src_file, "wb") as f:
                            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                                f.write(chunk)

                    emit({
                        "current": idx,
                        "total": total,
                        "title": t["title"],
                        "stage": "transcoding",
                        "percent": round((idx - 0.3) / total * 100, 1),
                    })
                    dst_full, ipod_loc = allocate_ipod_music_path(drive_root, ".m4a")
                    tc = transcode_for_ipod(src_file, dst_full, codec=payload.codec)
                    written_audio_files.append(dst_full)
                    song_dbid = random.getrandbits(64)
                    album_key = f"{t.get('artist', '').strip().lower()}::{t.get('album', '').strip().lower()}"

                    if t.get("has_cover") and album_key not in seen_album_art:
                        try:
                            cov_resp = client.get(f"{payload.server_url.rstrip('/')}/api/cover/{t['id']}")
                            if cov_resp.status_code == 200 and cov_resp.content:
                                seen_album_art.add(album_key)
                                artwork_entries.append({
                                    "album_key": album_key,
                                    "song_dbid": song_dbid,
                                    "image_bytes": cov_resp.content,
                                })
                        except Exception:
                            pass

                    prepared.append({
                        "title": t["title"],
                        "artist": t["artist"],
                        "album": t["album"],
                        "album_key": album_key,
                        "dbid": song_dbid,
                        "duration": t.get("duration", 0),
                        "ipod_location": ipod_loc,
                        "size_bytes": tc["size_bytes"],
                        "sample_rate": tc["sample_rate"],
                        "bitrate": tc["bitrate"],
                        "filetype_label": tc["filetype_label"],
                    })

        if artwork_entries:
            emit({"stage": "rendering_artwork", "title": f"正在渲染并写入 {len(artwork_entries)} 张 iPod 专辑封面…", "percent": 95.0})
            art_map = append_artworks_to_ipod(drive_root, guid, artwork_entries)
            for p_item in prepared:
                art_info = art_map.get(p_item["album_key"])
                if art_info:
                    p_item["mhii_link"] = art_info["mhii_link"]
                    p_item["artwork_size"] = art_info["artwork_size"]

        emit({"stage": "signing_hash58", "title": "正在备份并签写 iTunesDB (Hash58)…", "percent": 98.0})
        db_res = append_tracks_to_itunesdb(db_path, guid, prepared)
        committed = True
        db_res["artworks_written"] = patched_art_count + len([p for p in prepared if p.get("mhii_link")])
        emit({"running": False, "stage": "done", "percent": 100.0, "result": db_res, "error": None})
    except Exception as exc:
        if not committed and written_audio_files:
            for orphan in written_audio_files:
                try:
                    orphan.unlink(missing_ok=True)
                except OSError:
                    pass
        emit({"running": False, "stage": "error", "error": str(exc)})
    finally:
        snap = scan_devices()
        asyncio.run_coroutine_threadsafe(_broadcast("devices", snap), loop)


@app.post("/sync/start")
async def sync_start(payload: SyncStartPayload, request: Request) -> Dict[str, Any]:
    global _sync_state
    origin = _require_bridge_auth(request)
    if _sync_state.get("running"):
        raise HTTPException(status_code=409, detail="已有同步任务正在运行")
    if not _is_local_or_lan_url(payload.server_url):
        raise HTTPException(status_code=400, detail="出于安全限制，仅允许从本机或局域网 MusicAlive 服务同步")
    dev = await asyncio.to_thread(_find_device, payload.device_id)
    if dev["status"] != "ready" or not dev.get("drive_letter"):
        raise HTTPException(status_code=409, detail="设备尚未就绪")

    # Enforce free-space check before writing to portable player
    if dev.get("free_bytes", 0) > 0 and payload.tracks:
        ratio = 0.28 if (dev["type"] == "ipod_classic" and payload.codec == "aac") else 0.95
        est_bytes = sum(int(t.get("size_bytes", 0) * ratio) for t in payload.tracks)
        if est_bytes >= dev["free_bytes"]:
            raise HTTPException(status_code=400, detail="目标设备剩余空间不足，请精简曲目或改用 AAC 256k")

    _remember_web_origin(origin)

    _sync_state = {
        "running": True,
        "device_id": payload.device_id,
        "stage": "starting",
        "current": 0,
        "total": len(payload.tracks),
        "percent": 0.0,
        "title": "准备同步…",
        "error": None,
        "result": None,
        "updated_at": int(time.time()),
    }
    loop = asyncio.get_running_loop()
    threading.Thread(target=_run_sync_worker, args=(payload, dev, loop), daemon=True).start()
    return {"ok": True, "state": _sync_state}


class OpenSharePayload(BaseModel):
    webdav_url: str
    windows_unc: str = ""


@app.post("/share/open")
def open_share_folder(payload: OpenSharePayload, request: Request) -> Dict[str, Any]:
    """Open the MusicAlive LAN shared WebDAV folder directly in Windows Explorer / macOS Finder."""
    _require_bridge_auth(request)
    if not _is_local_or_lan_url(payload.webdav_url):
        raise HTTPException(status_code=400, detail="出于安全限制，仅允许打开本机或局域网共享目录")

    parsed = urlparse(payload.webdav_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    if os.name == "nt":
        unc = payload.windows_unc.strip()
        if not unc.startswith("\\\\"):
            if parsed.scheme == "https":
                unc = f"\\\\{host}@SSL@{port}\\DavWWWRoot\\webdav" if port != 443 else f"\\\\{host}@SSL\\DavWWWRoot\\webdav"
            else:
                unc = f"\\\\{host}@{port}\\DavWWWRoot\\webdav" if port != 80 else f"\\\\{host}\\DavWWWRoot\\webdav"
        # Ensure Windows WebClient service is started if possible (non-fatal if already running or restricted)
        try:
            subprocess.run(
                ["sc", "start", "WebClient"],
                capture_output=True,
                timeout=3,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass
        subprocess.Popen(["explorer.exe", unc])
        return {"ok": True, "opened": unc}

    if sys.platform == "darwin":
        subprocess.Popen(["open", payload.webdav_url])
        return {"ok": True, "opened": payload.webdav_url}

    dav_url = payload.webdav_url.replace("https://", "davs://", 1).replace("http://", "dav://", 1)
    subprocess.Popen(["xdg-open", dav_url])
    return {"ok": True, "opened": dav_url}


@app.get("/sync/status")
def sync_status() -> Dict[str, Any]:
    return _sync_state


@app.websocket("/ws/events")
async def ws_events(websocket: WebSocket) -> None:
    await websocket.accept()
    _clients.add(websocket)
    try:
        await websocket.send_text(json.dumps({"event": "devices", "data": _last_snapshot}, ensure_ascii=False))
        await websocket.send_text(json.dumps({"event": "sync_progress", "data": _sync_state}, ensure_ascii=False))
        while True:
            msg = await websocket.receive_text()
            if msg == "refresh":
                snap = await asyncio.to_thread(scan_devices)
                await websocket.send_text(json.dumps({"event": "devices", "data": snap}, ensure_ascii=False))
    except WebSocketDisconnect:
        _clients.discard(websocket)
    except Exception:
        _clients.discard(websocket)
