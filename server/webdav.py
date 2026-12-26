r"""
Built-in lightweight WebDAV (RFC 4918) LAN file-sharing router for MusicAlive.
Allows Windows File Explorer (\\<host>@<port>\DavWWWRoot\webdav) and macOS Finder
(http://<host>:<port>/webdav/) to mount and copy audio files directly into MUSIC_ROOT
with zero external Samba/port-445 conflicts.
"""
import asyncio
import email.utils
import hashlib
import mimetypes
import os
import shutil
import threading
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import quote, unquote, urlparse

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from server.library_scanner import LibraryManager

DAV_METHODS = ["OPTIONS", "GET", "HEAD", "PUT", "DELETE", "MKCOL", "COPY", "MOVE", "PROPFIND", "PROPPATCH", "LOCK", "UNLOCK"]


class LanShareState:
    def __init__(self, library: LibraryManager, enabled: bool = False, read_only: bool = False):
        self.library = library
        self.enabled = enabled
        self.read_only = read_only
        self._lock = threading.Lock()
        self._rescan_timer: Optional[threading.Timer] = None

    def set_state(self, enabled: bool, read_only: Optional[bool] = None) -> Dict[str, Any]:
        with self._lock:
            self.enabled = enabled
            if read_only is not None:
                self.read_only = read_only
            return {"enabled": self.enabled, "read_only": self.read_only}

    def schedule_rescan(self, delay_sec: float = 2.0) -> None:
        """Debounce library rescan after WebDAV file writes/deletes/moves."""
        with self._lock:
            if self._rescan_timer is not None:
                self._rescan_timer.cancel()
            timer = threading.Timer(delay_sec, self._run_rescan)
            timer.daemon = True
            self._rescan_timer = timer
            timer.start()

    def _run_rescan(self) -> None:
        try:
            self.library.scan()
        except Exception:
            pass


def _safe_resolve(music_root: Path, rel_path: str) -> Path:
    root = music_root.resolve()
    cleaned = unquote(rel_path or "").replace("\\", "/").lstrip("/")
    target = (root / cleaned).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=403, detail="禁止访问曲库目录之外的路径")
    return target


def _rfc1123(ts: float) -> str:
    return email.utils.formatdate(ts, usegmt=True)


def _etag(st: os.stat_result) -> str:
    raw = f"{st.st_mtime_ns}-{st.st_size}".encode("utf-8")
    return f'"{hashlib.md5(raw).hexdigest()}"'


def _href_for(prefix: str, rel_posix: str, is_dir: bool) -> str:
    base = prefix.rstrip("/")
    if not rel_posix or rel_posix == ".":
        return f"{base}/"
    encoded = "/".join(quote(part, safe="") for part in rel_posix.split("/") if part)
    return f"{base}/{encoded}/" if is_dir else f"{base}/{encoded}"


def _build_propfind_xml(music_root: Path, target: Path, prefix: str, depth: str) -> bytes:
    ns = "DAV:"
    ET.register_namespace("D", ns)
    multistatus = ET.Element(f"{{{ns}}}multistatus")

    entries = [target]
    if target.is_dir() and depth != "0":
        try:
            children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            entries.extend(children)
        except OSError:
            pass

    root_resolved = music_root.resolve()
    for item in entries:
        try:
            st = item.stat()
        except OSError:
            continue
        is_dir = item.is_dir()
        rel = item.resolve().relative_to(root_resolved).as_posix()
        href_val = _href_for(prefix, "" if rel == "." else rel, is_dir)

        resp_el = ET.SubElement(multistatus, f"{{{ns}}}response")
        href_el = ET.SubElement(resp_el, f"{{{ns}}}href")
        href_el.text = href_val

        propstat = ET.SubElement(resp_el, f"{{{ns}}}propstat")
        prop = ET.SubElement(propstat, f"{{{ns}}}prop")

        disp = ET.SubElement(prop, f"{{{ns}}}displayname")
        disp.text = "MusicAlive" if rel == "." else item.name

        rtype = ET.SubElement(prop, f"{{{ns}}}resourcetype")
        if is_dir:
            ET.SubElement(rtype, f"{{{ns}}}collection")

        lastmod = ET.SubElement(prop, f"{{{ns}}}getlastmodified")
        lastmod.text = _rfc1123(st.st_mtime)

        etag = ET.SubElement(prop, f"{{{ns}}}getetag")
        etag.text = _etag(st)

        if not is_dir:
            clen = ET.SubElement(prop, f"{{{ns}}}getcontentlength")
            clen.text = str(st.st_size)
            ctype = ET.SubElement(prop, f"{{{ns}}}getcontenttype")
            mime, _ = mimetypes.guess_type(item.name)
            if item.suffix.lower() == ".flac":
                mime = "audio/flac"
            ctype.text = mime or "application/octet-stream"

        status_el = ET.SubElement(propstat, f"{{{ns}}}status")
        status_el.text = "HTTP/1.1 200 OK"

    return ET.tostring(multistatus, encoding="utf-8", xml_declaration=True)


def create_webdav_root_router(state: LanShareState, prefix: str = "/webdav") -> APIRouter:
    """
    Windows WebClient (mrxdav.sys) ALWAYS probes OPTIONS / and PROPFIND / at the server root
    before opening \\\\<host>@<port>\\DavWWWRoot\\webdav.
    This lightweight router answers ONLY OPTIONS and PROPFIND at '/', leaving GET '/' for the SPA.
    """
    root_router = APIRouter(tags=["LanShareWebDAVRoot"])

    @root_router.api_route("/", methods=["OPTIONS", "PROPFIND"])
    async def webdav_server_root(request: Request) -> Response:
        if not state.enabled:
            return Response(status_code=405)
        method = request.method.upper()
        if method == "OPTIONS":
            return Response(
                status_code=200,
                headers={
                    "DAV": "1, 2",
                    "MS-Author-Via": "DAV",
                    "Allow": ", ".join(DAV_METHODS),
                    "Public": ", ".join(DAV_METHODS),
                },
            )
        # PROPFIND / -> declare root collection and child /webdav/ collection
        depth = (request.headers.get("depth") or "1").strip()
        ns = "DAV:"
        ET.register_namespace("D", ns)
        multistatus = ET.Element(f"{{{ns}}}multistatus")
        now = _rfc1123(os.path.getmtime(state.library.music_root)) if state.library.music_root.exists() else _rfc1123(0)

        def _add_col(href: str, name: str) -> None:
            resp_el = ET.SubElement(multistatus, f"{{{ns}}}response")
            ET.SubElement(resp_el, f"{{{ns}}}href").text = href
            ps = ET.SubElement(resp_el, f"{{{ns}}}propstat")
            prop = ET.SubElement(ps, f"{{{ns}}}prop")
            ET.SubElement(prop, f"{{{ns}}}displayname").text = name
            rt = ET.SubElement(prop, f"{{{ns}}}resourcetype")
            ET.SubElement(rt, f"{{{ns}}}collection")
            ET.SubElement(prop, f"{{{ns}}}getlastmodified").text = now
            ET.SubElement(ps, f"{{{ns}}}status").text = "HTTP/1.1 200 OK"

        _add_col("/", "root")
        if depth != "0":
            _add_col(f"{prefix.rstrip('/')}/", prefix.strip("/"))
        xml_bytes = ET.tostring(multistatus, encoding="utf-8", xml_declaration=True)
        return Response(
            content=xml_bytes,
            status_code=207,
            media_type="application/xml; charset=utf-8",
            headers={"DAV": "1, 2"},
        )

    return root_router


def create_webdav_router(state: LanShareState, prefix: str = "/webdav") -> APIRouter:
    router = APIRouter(prefix=prefix, tags=["LanShareWebDAV"])

    def _ensure_enabled(require_write: bool = False) -> None:
        if not state.enabled:
            raise HTTPException(status_code=403, detail="局域网共享未开启")
        if require_write and state.read_only:
            raise HTTPException(status_code=403, detail="当前局域网共享处于只读模式")

    async def _handle(request: Request, rel_path: str = "") -> Response:
        method = request.method.upper()
        _ensure_enabled(require_write=method in {"PUT", "DELETE", "MKCOL", "COPY", "MOVE", "PROPPATCH", "LOCK"})

        music_root = state.library.music_root
        target = _safe_resolve(music_root, rel_path)

        if method == "OPTIONS":
            return Response(
                status_code=200,
                headers={
                    "DAV": "1, 2",
                    "MS-Author-Via": "DAV",
                    "Allow": ", ".join(DAV_METHODS),
                    "Public": ", ".join(DAV_METHODS),
                },
            )

        if method == "PROPFIND":
            if not target.exists():
                return Response(status_code=404)
            depth = (request.headers.get("depth") or "1").strip()
            xml_bytes = await asyncio.to_thread(_build_propfind_xml, music_root, target, prefix, depth)
            return Response(
                content=xml_bytes,
                status_code=207,
                media_type="application/xml; charset=utf-8",
                headers={"DAV": "1, 2"},
            )

        if method == "PROPPATCH":
            if not target.exists():
                return Response(status_code=404)
            href = _href_for(prefix, rel_path, target.is_dir())
            body = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<D:multistatus xmlns:D="DAV:"><D:response>'
                f"<D:href>{href}</D:href>"
                "<D:propstat><D:prop/><D:status>HTTP/1.1 200 OK</D:status></D:propstat>"
                "</D:response></D:multistatus>"
            )
            return Response(content=body, status_code=207, media_type="application/xml; charset=utf-8")

        if method == "LOCK":
            token = f"opaquelocktoken:{uuid.uuid4()}"
            body = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock>'
                "<D:locktype><D:write/></D:locktype>"
                "<D:lockscope><D:exclusive/></D:lockscope>"
                "<D:depth>0</D:depth>"
                "<D:timeout>Second-600</D:timeout>"
                f"<D:locktoken><D:href>{token}</D:href></D:locktoken>"
                "</D:activelock></D:lockdiscovery></D:prop>"
            )
            return Response(
                content=body,
                status_code=200,
                media_type="application/xml; charset=utf-8",
                headers={"Lock-Token": f"<{token}>"},
            )

        if method == "UNLOCK":
            return Response(status_code=204)

        if method in {"GET", "HEAD"}:
            if not target.exists():
                return Response(status_code=404)
            if target.is_dir():
                return Response(status_code=200, content=b"", media_type="text/plain")
            mime, _ = mimetypes.guess_type(target.name)
            if target.suffix.lower() == ".flac":
                mime = "audio/flac"
            if method == "HEAD":
                st = target.stat()
                return Response(
                    status_code=200,
                    headers={
                        "Content-Type": mime or "application/octet-stream",
                        "Content-Length": str(st.st_size),
                        "Last-Modified": _rfc1123(st.st_mtime),
                        "ETag": _etag(st),
                        "Accept-Ranges": "bytes",
                    },
                )
            return FileResponse(path=str(target), media_type=mime or "application/octet-stream")

        if method == "MKCOL":
            if target.exists():
                return Response(status_code=405)
            if not target.parent.is_dir():
                return Response(status_code=409)
            target.mkdir(exist_ok=False)
            return Response(status_code=201)

        if method == "PUT":
            if target.is_dir():
                return Response(status_code=409)
            existed = target.exists()
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_file = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                with open(tmp_file, "wb") as wf:
                    async for chunk in request.stream():
                        if chunk:
                            wf.write(chunk)
                os.replace(tmp_file, target)
            except Exception:
                tmp_file.unlink(missing_ok=True)
                raise
            state.schedule_rescan()
            return Response(status_code=204 if existed else 201)

        if method == "DELETE":
            if not target.exists():
                return Response(status_code=404)
            if target == music_root.resolve():
                return Response(status_code=403)
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            state.schedule_rescan()
            return Response(status_code=204)

        if method in {"MOVE", "COPY"}:
            if not target.exists():
                return Response(status_code=404)
            dest_hdr = request.headers.get("destination") or ""
            if not dest_hdr:
                return Response(status_code=400)
            dest_parsed = urlparse(dest_hdr)
            dest_path = unquote(dest_parsed.path)
            pref = prefix.rstrip("/")
            if dest_path.startswith(pref + "/"):
                dest_rel = dest_path[len(pref) + 1 :]
            elif dest_path == pref:
                dest_rel = ""
            else:
                return Response(status_code=403)
            dest_target = _safe_resolve(music_root, dest_rel)
            if dest_target == music_root.resolve():
                return Response(status_code=403)
            overwrite = (request.headers.get("overwrite") or "T").upper() != "F"
            dest_existed = dest_target.exists()
            if dest_existed and not overwrite:
                return Response(status_code=412)
            dest_target.parent.mkdir(parents=True, exist_ok=True)
            if method == "MOVE":
                if dest_existed:
                    if dest_target.is_dir():
                        shutil.rmtree(dest_target)
                    else:
                        dest_target.unlink()
                shutil.move(str(target), str(dest_target))
            else:
                if target.is_dir():
                    shutil.copytree(target, dest_target, dirs_exist_ok=True)
                else:
                    shutil.copy2(target, dest_target)
            state.schedule_rescan()
            return Response(status_code=204 if dest_existed else 201)

        return Response(status_code=405)

    @router.api_route("", methods=DAV_METHODS)
    async def webdav_root(request: Request) -> Response:
        return await _handle(request, "")

    @router.api_route("/{rel_path:path}", methods=DAV_METHODS)
    async def webdav_item(rel_path: str, request: Request) -> Response:
        return await _handle(request, rel_path)

    return router
