import asyncio
import mimetypes
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from urllib.parse import quote, urlparse

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask

from server.dlna import DlnaMediaServer, create_dlna_router
from server.exporter import EXPORT_FORMATS, prepare_export_file
from server.library_scanner import LibraryManager
from server.sqmusic_client import SqMusicClient, sanitize_music_url
from server.subsonic import create_subsonic_router
from server.webdav import LanShareState, _safe_resolve, create_webdav_root_router, create_webdav_router

def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


MUSIC_ROOT = os.environ.get("MUSIC_ROOT", "/music")
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
STORAGE_LABEL = os.environ.get("STORAGE_LABEL", "曲库存储").strip() or "曲库存储"
MUSIC_DISPLAY_PATH = os.environ.get("MUSIC_DISPLAY_PATH", MUSIC_ROOT).strip() or MUSIC_ROOT

_raw_enable_acquire = os.environ.get("ENABLE_ACQUIRE")
if _raw_enable_acquire is None or not _raw_enable_acquire.strip():
    # Backward-compatible: if SQMUSIC_URL is explicitly configured, enable acquisition
    ACQUIRE_ENABLED = bool(os.environ.get("SQMUSIC_URL", "").strip())
else:
    ACQUIRE_ENABLED = _env_bool("ENABLE_ACQUIRE", False)

SQMUSIC_URL = os.environ.get("SQMUSIC_URL", "http://sqmusic:8099")
SQMUSIC_USER = os.environ.get("SQMUSIC_USER", "admin")
SQMUSIC_PASSWORD = os.environ.get("SQMUSIC_PASSWORD", "admin")
SUBSONIC_ENABLED = _env_bool("ENABLE_SUBSONIC", True)
SUBSONIC_USER = os.environ.get("SUBSONIC_USER", "admin")
SUBSONIC_PASSWORD = os.environ.get("SUBSONIC_PASSWORD", "musicalive")
BRIDGE_DOWNLOAD_URL = os.environ.get("BRIDGE_DOWNLOAD_URL", "").strip()
ENABLE_LAN_SHARE = _env_bool("ENABLE_LAN_SHARE", False)
ENABLE_DLNA = _env_bool("ENABLE_DLNA", True)
DLNA_NAME = os.environ.get("DLNA_NAME", "MusicAlive").strip() or "MusicAlive"
DLNA_ADVERTISE_HOST = os.environ.get("DLNA_ADVERTISE_HOST", "").strip()
SERVER_PORT = int(os.environ.get("PORT", "8090") or "8090")
API_TOKEN = os.environ.get("API_TOKEN", "").strip()
_raw_cors = os.environ.get("CORS_ORIGINS", "*").strip()
CORS_ORIGINS = [o.strip() for o in _raw_cors.split(",") if o.strip()] or ["*"]
STATIC_DIR = Path(os.environ.get("STATIC_DIR", "/app/static"))

app = FastAPI(title="MusicAlive Gateway", version="1.2.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _require_write_auth(
    authorization: Optional[str] = Header(default=None),
    x_api_token: Optional[str] = Header(default=None),
) -> None:
    """When API_TOKEN is configured, protect destructive/mutating REST APIs."""
    if not API_TOKEN:
        return
    token = (x_api_token or "").strip()
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if token != API_TOKEN:
        raise HTTPException(status_code=401, detail="缺少或无效的 API_TOKEN 认证凭据")

library = LibraryManager(MUSIC_ROOT, DATA_DIR)
sqmusic = SqMusicClient(SQMUSIC_URL, SQMUSIC_USER, SQMUSIC_PASSWORD) if ACQUIRE_ENABLED else None
lan_share = LanShareState(library, enabled=ENABLE_LAN_SHARE, read_only=False)
dlna_server = DlnaMediaServer(
    library=library,
    enabled=ENABLE_DLNA,
    friendly_name=DLNA_NAME,
    advertise_host=DLNA_ADVERTISE_HOST,
    port=SERVER_PORT,
)

app.include_router(create_webdav_root_router(lan_share))
app.include_router(create_webdav_router(lan_share))
app.include_router(create_dlna_router(dlna_server))

if SUBSONIC_ENABLED:
    app.include_router(create_subsonic_router(library, SUBSONIC_USER, SUBSONIC_PASSWORD))


def _require_acquire() -> SqMusicClient:
    if not ACQUIRE_ENABLED or sqmusic is None:
        raise HTTPException(
            status_code=503,
            detail="在线采集模块未启用（请配置 ENABLE_ACQUIRE=true 并使用 --profile acquire 启动）",
        )
    return sqmusic


async def _storage_recovery_loop() -> None:
    """Detect external USB / NAS remounts (st_dev change or files reappearing) and auto-rescan."""
    last_dev: Optional[int] = None
    root = Path(MUSIC_ROOT)
    try:
        if root.exists():
            last_dev = root.stat().st_dev
    except OSError:
        last_dev = None

    while True:
        await asyncio.sleep(10.0)
        try:
            if not root.exists():
                last_dev = None
                continue
            cur_dev = root.stat().st_dev
            cur_tracks = library.get_stats()["total_tracks"]
            dev_changed = last_dev is not None and cur_dev != last_dev
            recovered_from_empty = cur_tracks == 0 and any(root.iterdir())
            last_dev = cur_dev
            if dev_changed or recovered_from_empty:
                await asyncio.to_thread(library.scan)
        except Exception:
            pass


@app.on_event("startup")
async def _startup() -> None:
    await asyncio.to_thread(library.scan)
    asyncio.create_task(_storage_recovery_loop())


def _disk_info(path: str) -> Dict[str, Any]:
    try:
        du = shutil.disk_usage(path)
        return {
            "total_bytes": du.total,
            "used_bytes": du.used,
            "free_bytes": du.free,
            "free_gb": round(du.free / (1024**3), 1),
            "total_gb": round(du.total / (1024**3), 1),
        }
    except OSError:
        return {"total_bytes": 0, "used_bytes": 0, "free_bytes": 0, "free_gb": 0.0, "total_gb": 0.0}


@app.get("/api/health")
def health() -> Dict[str, Any]:
    sq_online = False
    sq_version: Optional[str] = None
    if ACQUIRE_ENABLED and sqmusic is not None:
        sq_ver = sqmusic.get_version()
        sq_online = sq_ver.get("code") == 200
        sq_version = sq_ver.get("data")

    return {
        "status": "ok",
        "version": app.version,
        "auth_required": bool(API_TOKEN),
        "stats": library.get_stats(),
        "storage": {
            "label": STORAGE_LABEL,
            "music_path": MUSIC_DISPLAY_PATH,
            "music": _disk_info(MUSIC_ROOT),
            "data": _disk_info(DATA_DIR),
        },
        "modules": {
            "acquire_enabled": ACQUIRE_ENABLED,
            "subsonic_enabled": SUBSONIC_ENABLED,
            "lan_share_enabled": lan_share.enabled,
            "dlna_enabled": dlna_server.enabled,
        },
        "services": {
            "acquire": {
                "enabled": ACQUIRE_ENABLED,
                "online": sq_online,
                "version": sq_version,
                "engine": "SqMusic",
            },
            "subsonic": {
                "enabled": SUBSONIC_ENABLED,
                "online": SUBSONIC_ENABLED,
            },
            "dlna": dlna_server.status(),
        },
    }


@app.get("/api/library/tracks")
def list_tracks(
    q: str = Query(default=""),
    album: str = Query(default=""),
    artist: str = Query(default=""),
    genre: str = Query(default=""),
    fmt: str = Query(default=""),
) -> Dict[str, Any]:
    tracks = library.get_tracks(query=q, album=album, artist=artist, genre=genre, fmt=fmt)
    return {"tracks": tracks, "total": len(tracks), "stats": library.get_stats()}


@app.get("/api/library/albums")
def list_albums() -> Dict[str, Any]:
    albums = library.get_albums()
    return {"albums": albums, "total": len(albums)}


@app.get("/api/library/artists")
def list_artists() -> Dict[str, Any]:
    artists = library.get_artists()
    return {"artists": artists, "total": len(artists)}


@app.get("/api/library/genres")
def list_genres() -> Dict[str, Any]:
    genres = library.get_genres()
    return {"genres": genres, "total": len(genres)}


class DeleteTracksPayload(BaseModel):
    track_ids: List[str]


@app.post("/api/library/tracks/delete", dependencies=[Depends(_require_write_auth)])
def delete_library_tracks(payload: DeleteTracksPayload) -> Dict[str, Any]:
    if not payload.track_ids:
        raise HTTPException(status_code=400, detail="请至少选择一首曲目")
    res = library.delete_tracks(payload.track_ids)
    if res["deleted_count"] == 0 and res.get("failed_ids"):
        raise HTTPException(status_code=500, detail="删除失败：无法移除目标音频文件（请检查目录权限）")
    return res


@app.post("/api/library/rescan", dependencies=[Depends(_require_write_auth)])
def rescan_library() -> Dict[str, Any]:
    return library.scan()


@app.get("/api/stream/{track_id}")
def stream_track(track_id: str) -> FileResponse:
    p = library.get_track_path(track_id)
    if not p or not p.is_file():
        raise HTTPException(status_code=404, detail="音频文件不存在")
    mime, _ = mimetypes.guess_type(str(p))
    if p.suffix.lower() == ".flac":
        mime = "audio/flac"
    return FileResponse(path=str(p), media_type=mime or "application/octet-stream")


@app.get("/api/lrc-raw/{track_id}")
def download_lrc_raw(track_id: str) -> FileResponse:
    p = library.get_track_path(track_id)
    if not p:
        raise HTTPException(status_code=404, detail="曲目不存在")
    lrc = p.with_suffix(".lrc")
    if not lrc.is_file():
        raise HTTPException(status_code=404, detail="无歌词文件")
    return FileResponse(path=str(lrc), media_type="text/plain; charset=utf-8", filename=lrc.name)


@app.get("/api/cover/{track_id}")
def get_cover(track_id: str) -> Response:
    cov = library.get_cover_data(track_id)
    if not cov:
        raise HTTPException(status_code=404, detail="无封面")
    path, raw_bytes, mime = cov
    if path is not None:
        return FileResponse(path=str(path), media_type=mime, headers={"Cache-Control": "public, max-age=86400"})
    return Response(content=raw_bytes or b"", media_type=mime, headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/lyrics/{track_id}")
def get_lyrics(track_id: str) -> Dict[str, Any]:
    return {"track_id": track_id, "lines": library.get_lyrics(track_id)}


# --- Playlists ---
class PlaylistPayload(BaseModel):
    name: str
    description: str = ""
    track_ids: List[str] = []


class PlaylistUpdatePayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    track_ids: Optional[List[str]] = None


@app.get("/api/playlists")
def get_playlists() -> Dict[str, Any]:
    return {"playlists": library.list_playlists()}


@app.post("/api/playlists", dependencies=[Depends(_require_write_auth)])
def create_playlist(payload: PlaylistPayload) -> Dict[str, Any]:
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="歌单名称不能为空")
    return {"playlist": library.create_playlist(payload.name, payload.track_ids, payload.description)}


@app.put("/api/playlists/{pid}", dependencies=[Depends(_require_write_auth)])
def update_playlist(pid: str, payload: PlaylistUpdatePayload) -> Dict[str, Any]:
    pl = library.update_playlist(pid, payload.name, payload.track_ids, payload.description)
    if not pl:
        raise HTTPException(status_code=404, detail="歌单不存在")
    return {"playlist": pl}


@app.delete("/api/playlists/{pid}", dependencies=[Depends(_require_write_auth)])
def delete_playlist(pid: str) -> Dict[str, Any]:
    if not library.delete_playlist(pid):
        raise HTTPException(status_code=404, detail="歌单不存在")
    return {"ok": True}


# --- Deduplication ---
@app.get("/api/dedup/scan")
def dedup_scan() -> Dict[str, Any]:
    return library.scan_duplicates()


@app.post("/api/dedup/clean", dependencies=[Depends(_require_write_auth)])
def dedup_clean(payload: DeleteTracksPayload) -> Dict[str, Any]:
    return library.delete_tracks(payload.track_ids)


# --- Local Export & Download (with 600x600 Cover + Normalized Tags) ---
class ExportPayload(BaseModel):
    track_ids: List[str]
    format: str = "original"
    archive_name: str = "MusicAlive_Export"
    include_lrc: bool = True


@app.get("/api/export/formats")
def export_formats() -> Dict[str, Any]:
    return {
        "formats": [
            {"id": k, "label": v["label"]}
            for k, v in EXPORT_FORMATS.items()
        ],
        "cover_size": "600x600",
    }


@app.post("/api/export/download")
def export_download(payload: ExportPayload) -> FileResponse:
    if not payload.track_ids:
        raise HTTPException(status_code=400, detail="请至少选择一首曲目")
    try:
        file_path, filename, media_type, tmp_dir = prepare_export_file(
            library=library,
            track_ids=payload.track_ids,
            fmt=payload.format,
            archive_name=payload.archive_name,
            include_lrc=payload.include_lrc,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"导出失败: {exc}")

    encoded_name = quote(filename)
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"export{file_path.suffix}\"; filename*=UTF-8''{encoded_name}",
            "X-Export-Filename": encoded_name,
        },
        background=BackgroundTask(shutil.rmtree, str(tmp_dir), True),
    )


# --- SqMusic Acquisition Proxy ---
class DownloadSongPayload(BaseModel):
    id: str
    plugName: str
    brType: Optional[str] = None


class ParseUrlPayload(BaseModel):
    url: str
    isAudioBook: bool = False
    artist: str = ""


class ConfirmUrlPayload(BaseModel):
    musicList: List[Dict[str, Any]]


@app.get("/api/acquire/plugins")
def acquire_plugins() -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.get_options()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"采集引擎不可达: {exc}")


@app.get("/api/acquire/search")
def acquire_search(
    keyword: str = Query(..., min_length=1),
    plugName: str = Query(default="qqvip"),
    pageIndex: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=50),
) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.search_songs(keyword=keyword, plug_name=plugName, page=pageIndex, size=pageSize)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"搜索失败: {exc}")


@app.get("/api/acquire/search-album")
def acquire_search_album(
    keyword: str = Query(..., min_length=1),
    plugName: str = Query(default="qqvip"),
    pageIndex: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=50),
) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.search_albums(keyword=keyword, plug_name=plugName, page=pageIndex, size=pageSize)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"搜索专辑失败: {exc}")


@app.post("/api/acquire/download", dependencies=[Depends(_require_write_auth)])
def acquire_download(payload: Dict[str, Any]) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.download_song(payload)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"下发下载任务失败: {exc}")


@app.post("/api/acquire/download-album", dependencies=[Depends(_require_write_auth)])
def acquire_download_album(payload: Dict[str, Any]) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.download_album(payload)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"下发整张专辑下载失败: {exc}")


_ALLOWED_IMG_SUFFIXES = (
    "gtimg.cn",
    "qq.com",
    "music.126.net",
    "126.net",
    "kuwo.cn",
    "migu.cn",
    "tidal.com",
    "kugou.com",
)


def _is_allowed_img_url(raw_url: str) -> bool:
    parsed = urlparse(raw_url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme in {"http", "https"} and any(
        host == s or host.endswith("." + s) for s in _ALLOWED_IMG_SUFFIXES
    )


@app.get("/api/acquire/image-proxy")
def acquire_image_proxy(url: str = Query(..., min_length=8)) -> Response:
    if not _is_allowed_img_url(url):
        raise HTTPException(status_code=400, detail="不支持的图片来源")
    # Upgrade QQ 180x180 thumbnails to 300x300 for sharper album cards
    target_url = url.replace("T002R180x180M000", "T002R300x300M000")
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            r = client.get(target_url, headers=headers)
            if r.is_redirect and r.headers.get("location"):
                loc = r.headers["location"]
                if not _is_allowed_img_url(loc):
                    raise HTTPException(status_code=400, detail="图片重定向目标不在白名单内")
                r = client.get(loc, headers=headers)
            if r.status_code != 200 and target_url != url:
                r = client.get(url, headers=headers)
            if r.status_code != 200:
                raise HTTPException(status_code=404, detail="封面获取失败")
            ctype = r.headers.get("content-type", "image/jpeg").split(";")[0]
            return Response(content=r.content, media_type=ctype, headers={"Cache-Control": "public, max-age=86400"})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"封面加载失败: {exc}")


@app.post("/api/acquire/parse-url")
def acquire_parse_url(payload: ParseUrlPayload) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.parse_url(payload.url, payload.isAudioBook, payload.artist)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"解析歌单失败: {exc}")


@app.post("/api/acquire/parse-url/confirm", dependencies=[Depends(_require_write_auth)])
def acquire_confirm_url(payload: ConfirmUrlPayload) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.confirm_url_download(payload.musicList)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"批量加入下载失败: {exc}")


@app.get("/api/acquire/sanitize-url")
def acquire_sanitize_url(url: str = Query(...)) -> Dict[str, Any]:
    return {"original": url, "cleaned": sanitize_music_url(url)}


@app.get("/api/acquire/tasks")
def acquire_tasks(
    pageIndex: int = Query(default=1, ge=1),
    pageSize: int = Query(default=30, ge=1, le=100),
    status: str = Query(default=""),
) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.list_tasks(page=pageIndex, size=pageSize, status=status)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"获取下载队列失败: {exc}")


@app.post("/api/acquire/tasks/{task_id}/retry", dependencies=[Depends(_require_write_auth)])
def acquire_retry_task(task_id: int) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.retry_task(task_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"重试失败: {exc}")


@app.delete("/api/acquire/tasks/{task_id}", dependencies=[Depends(_require_write_auth)])
def acquire_delete_task(task_id: int) -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.delete_task(task_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"删除任务失败: {exc}")


@app.post("/api/acquire/tasks/clear-success", dependencies=[Depends(_require_write_auth)])
def acquire_clear_success() -> Dict[str, Any]:
    client = _require_acquire()
    try:
        return client.clear_success_tasks()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"清理失败: {exc}")


# --- LAN File Sharing (Built-in WebDAV + Browser Folder Upload) ---
def _share_status_payload(request: Request) -> Dict[str, Any]:
    host_hdr = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "127.0.0.1:8090").split(",")[0].strip()
    scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip()
    parsed = urlparse(f"{scheme}://{host_hdr}")
    hostname = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if scheme == "https" else 80)
    port_suffix = "" if (scheme == "http" and port == 80) or (scheme == "https" and port == 443) else f":{port}"
    webdav_url = f"{scheme}://{hostname}{port_suffix}/webdav/"
    if scheme == "https":
        windows_unc = f"\\\\{hostname}@SSL@{port}\\DavWWWRoot\\webdav" if port != 443 else f"\\\\{hostname}@SSL\\DavWWWRoot\\webdav"
    else:
        windows_unc = f"\\\\{hostname}@{port}\\DavWWWRoot\\webdav" if port != 80 else f"\\\\{hostname}\\DavWWWRoot\\webdav"
    return {
        "enabled": lan_share.enabled,
        "read_only": lan_share.read_only,
        "webdav_url": webdav_url,
        "windows_unc": windows_unc,
        "macos_url": webdav_url,
        "music_path": MUSIC_DISPLAY_PATH,
    }


class ShareTogglePayload(BaseModel):
    enabled: bool
    read_only: Optional[bool] = None


@app.get("/api/share/status")
def share_status(request: Request) -> Dict[str, Any]:
    return _share_status_payload(request)


@app.post("/api/share/toggle", dependencies=[Depends(_require_write_auth)])
def share_toggle(payload: ShareTogglePayload, request: Request) -> Dict[str, Any]:
    lan_share.set_state(enabled=payload.enabled, read_only=payload.read_only)
    return _share_status_payload(request)


@app.get("/api/share/open-script")
def share_open_script(request: Request) -> Response:
    info = _share_status_payload(request)
    unc = info["windows_unc"]
    bat = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        f"net use \"{unc}\" >nul 2>&1\r\n"
        f"start \"\" explorer.exe \"{unc}\"\r\n"
    )
    return Response(
        content=bat.encode("utf-8"),
        media_type="application/octet-stream",
        headers={"Content-Disposition": 'attachment; filename="MusicAlive_OpenShare.bat"'},
    )


@app.put("/api/share/upload", dependencies=[Depends(_require_write_auth)])
async def share_upload_file(request: Request, rel_path: str = Query(..., min_length=1)) -> Dict[str, Any]:
    if not lan_share.enabled:
        raise HTTPException(status_code=403, detail="请先开启局域网共享")
    if lan_share.read_only:
        raise HTTPException(status_code=403, detail="当前局域网共享处于只读模式，无法上传")
    target = _safe_resolve(library.music_root, rel_path)
    if target.is_dir():
        raise HTTPException(status_code=400, detail="目标路径是目录")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_file = target.with_name(f".{target.name}.upload.tmp")
    written = 0
    try:
        with open(tmp_file, "wb") as wf:
            async for chunk in request.stream():
                if chunk:
                    wf.write(chunk)
                    written += len(chunk)
        os.replace(tmp_file, target)
    except Exception:
        tmp_file.unlink(missing_ok=True)
        raise
    lan_share.schedule_rescan()
    return {"ok": True, "rel_path": target.resolve().relative_to(library.music_root.resolve()).as_posix(), "size_bytes": written}


class DlnaTogglePayload(BaseModel):
    enabled: bool


@app.get("/api/dlna/status")
def dlna_status(request: Request) -> Dict[str, Any]:
    host_hdr = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    return dlna_server.status(host_hdr or None)


@app.post("/api/dlna/toggle", dependencies=[Depends(_require_write_auth)])
def dlna_toggle(payload: DlnaTogglePayload, request: Request) -> Dict[str, Any]:
    if payload.enabled:
        dlna_server.start()
    else:
        dlna_server.stop()
    host_hdr = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    return dlna_server.status(host_hdr or None)


# --- Bridge Executable Download Info ---
def _find_local_bridge_exe() -> Optional[Path]:
    candidates = [
        Path(DATA_DIR) / "downloads" / "MusicAliveBridge.exe",
        Path("/app/downloads/MusicAliveBridge.exe"),
        Path(__file__).resolve().parent.parent / "bridge" / "dist" / "MusicAliveBridge.exe",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


@app.get("/api/bridge/info")
def bridge_download_info() -> Dict[str, Any]:
    local_exe = _find_local_bridge_exe()
    if local_exe is not None:
        st = local_exe.stat()
        return {
            "available": True,
            "filename": local_exe.name,
            "size_bytes": st.st_size,
            "download_url": "/api/bridge/download",
            "external": False,
        }
    if BRIDGE_DOWNLOAD_URL:
        return {
            "available": True,
            "filename": "MusicAliveBridge.exe",
            "size_bytes": 0,
            "download_url": BRIDGE_DOWNLOAD_URL,
            "external": True,
        }
    return {
        "available": False,
        "filename": "MusicAliveBridge.exe",
        "size_bytes": 0,
        "download_url": None,
        "external": False,
    }


@app.get("/api/bridge/download")
def bridge_download_file() -> FileResponse:
    local_exe = _find_local_bridge_exe()
    if local_exe is None:
        raise HTTPException(
            status_code=404,
            detail="服务器尚未内置 MusicAliveBridge.exe，可先运行 bridge/build-win-exe.ps1 打包并放入 DATA_DIR/downloads/",
        )
    return FileResponse(
        path=str(local_exe),
        media_type="application/octet-stream",
        filename="MusicAliveBridge.exe",
    )


# --- SPA Static Hosting ---
if STATIC_DIR.is_dir():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    _static_root = STATIC_DIR.resolve()

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if (
            full_path.startswith("api/")
            or full_path.startswith("rest/")
            or full_path.startswith("webdav/")
            or full_path == "webdav"
            or full_path.startswith("dlna/")
            or full_path == "dlna"
        ):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if full_path:
            candidate = (_static_root / full_path).resolve()
            try:
                candidate.relative_to(_static_root)
            except ValueError:
                raise HTTPException(status_code=404, detail="Invalid path")
            if candidate.is_file():
                return FileResponse(str(candidate))
        index_html = _static_root / "index.html"
        if index_html.is_file():
            return FileResponse(str(index_html))
        raise HTTPException(status_code=404, detail="Frontend not built")
