"""
Built-in DLNA / UPnP MediaServer:1 (SSDP + ContentDirectory:1 + ConnectionManager:1)
for MusicAlive. Allows Hi-Fi apps & network players (FiiO Music, HiBy Music,
BubbleUPnP, WiiM, Sonos, AV receivers) to auto-discover MusicAlive on the LAN
and stream lossless FLAC/ALAC/WAV/MP3 directly without manual configuration.
"""
import html
import mimetypes
import socket
import struct
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from server.library_scanner import LibraryManager

SSDP_ADDR = "239.255.255.250"
SSDP_PORT = 1900

_MIME_MAP = {
    ".flac": "audio/flac",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".alac": "audio/mp4",
    ".wav": "audio/wav",
    ".ape": "audio/x-ape",
    ".ogg": "audio/ogg",
    ".aac": "audio/aac",
}

_PROTOCOL_INFO_LIST = ",".join([
    "http-get:*:audio/flac:*",
    "http-get:*:audio/mpeg:DLNA.ORG_PN=MP3",
    "http-get:*:audio/mp4:*",
    "http-get:*:audio/wav:*",
    "http-get:*:audio/x-wav:*",
    "http-get:*:audio/x-ape:*",
    "http-get:*:audio/ogg:*",
    "http-get:*:audio/aac:*",
])


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def _format_dlna_duration(seconds: float) -> str:
    total = max(0, int(round(seconds or 0)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h}:{m:02d}:{s:02d}.000"


def _mime_for_track(track: Dict[str, Any]) -> str:
    rel = track.get("rel_path", "")
    ext = "." + rel.rsplit(".", 1)[-1].lower() if "." in rel else ""
    if ext in _MIME_MAP:
        return _MIME_MAP[ext]
    mime, _ = mimetypes.guess_type(rel)
    return mime or "audio/mpeg"


class DlnaMediaServer:
    def __init__(
        self,
        library: LibraryManager,
        enabled: bool = True,
        friendly_name: str = "MusicAlive",
        advertise_host: str = "",
        port: int = 8090,
    ):
        self.library = library
        self.friendly_name = friendly_name.strip() or "MusicAlive"
        self.advertise_host = advertise_host.strip()
        self.port = port
        self.udn = f"uuid:{uuid.uuid5(uuid.NAMESPACE_DNS, f'musicalive-dlna-{self.friendly_name}')}"
        self._lock = threading.Lock()
        self._enabled = False
        self._stop_event = threading.Event()
        self._threads: List[threading.Thread] = []
        self._ssdp_active = False
        self._ssdp_error: Optional[str] = None
        if enabled:
            self.start()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def get_base_url(self, request_host: Optional[str] = None) -> str:
        if request_host:
            return f"http://{request_host}"
        host = self.advertise_host or _detect_lan_ip()
        return f"http://{host}:{self.port}"

    def status(self, request_host: Optional[str] = None) -> Dict[str, Any]:
        base = self.get_base_url(request_host)
        return {
            "enabled": self._enabled,
            "ssdp_active": self._ssdp_active,
            "ssdp_error": self._ssdp_error,
            "friendly_name": self.friendly_name,
            "udn": self.udn,
            "device_url": f"{base}/dlna/device.xml",
            "advertise_host": self.advertise_host or _detect_lan_ip(),
            "port": self.port,
        }

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self._enabled:
                return self.status()
            self._enabled = True
            self._stop_event.clear()
            self._ssdp_error = None
            t_listen = threading.Thread(target=self._ssdp_listen_loop, name="dlna-ssdp-listen", daemon=True)
            t_notify = threading.Thread(target=self._ssdp_notify_loop, name="dlna-ssdp-notify", daemon=True)
            self._threads = [t_listen, t_notify]
            t_listen.start()
            t_notify.start()
            return self.status()

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if not self._enabled:
                return self.status()
            self._enabled = False
            self._stop_event.set()
            self._ssdp_active = False
            self._send_notify("ssdp:byebye")
            return self.status()

    def _service_types(self) -> List[Tuple[str, str]]:
        return [
            ("upnp:rootdevice", f"{self.udn}::upnp:rootdevice"),
            (self.udn, self.udn),
            ("urn:schemas-upnp-org:device:MediaServer:1", f"{self.udn}::urn:schemas-upnp-org:device:MediaServer:1"),
            (
                "urn:schemas-upnp-org:service:ContentDirectory:1",
                f"{self.udn}::urn:schemas-upnp-org:service:ContentDirectory:1",
            ),
            (
                "urn:schemas-upnp-org:service:ConnectionManager:1",
                f"{self.udn}::urn:schemas-upnp-org:service:ConnectionManager:1",
            ),
        ]

    def _send_notify(self, nts: str = "ssdp:alive") -> None:
        location = f"{self.get_base_url()}/dlna/device.xml"
        bind_ip = self.advertise_host or _detect_lan_ip()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                if bind_ip and not bind_ip.startswith("127."):
                    try:
                        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(bind_ip))
                    except OSError:
                        pass
                for nt, usn in self._service_types():
                    if nts == "ssdp:alive":
                        msg = (
                            "NOTIFY * HTTP/1.1\r\n"
                            f"HOST: {SSDP_ADDR}:{SSDP_PORT}\r\n"
                            "CACHE-CONTROL: max-age=1800\r\n"
                            f"LOCATION: {location}\r\n"
                            f"NT: {nt}\r\n"
                            f"NTS: {nts}\r\n"
                            "SERVER: Linux/5.15 UPnP/1.0 MusicAlive/1.3\r\n"
                            f"USN: {usn}\r\n\r\n"
                        )
                    else:
                        msg = (
                            "NOTIFY * HTTP/1.1\r\n"
                            f"HOST: {SSDP_ADDR}:{SSDP_PORT}\r\n"
                            f"NT: {nt}\r\n"
                            f"NTS: {nts}\r\n"
                            f"USN: {usn}\r\n\r\n"
                        )
                    sock.sendto(msg.encode("utf-8"), (SSDP_ADDR, SSDP_PORT))
        except OSError:
            pass

    def _ssdp_notify_loop(self) -> None:
        while not self._stop_event.is_set():
            self._send_notify("ssdp:alive")
            self._stop_event.wait(60.0)

    def _ssdp_listen_loop(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.bind(("", SSDP_PORT))
            joined = False
            bind_ip = self.advertise_host or _detect_lan_ip()
            if bind_ip and not bind_ip.startswith("127."):
                try:
                    mreq_lan = struct.pack("4s4s", socket.inet_aton(SSDP_ADDR), socket.inet_aton(bind_ip))
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq_lan)
                    joined = True
                except OSError:
                    pass
            if not joined:
                mreq = struct.pack("4sl", socket.inet_aton(SSDP_ADDR), socket.INADDR_ANY)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            sock.settimeout(1.5)
            self._ssdp_active = True
            self._ssdp_error = None
        except OSError as exc:
            self._ssdp_active = False
            self._ssdp_error = str(exc)
            sock.close()
            return

        try:
            while not self._stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                text = data.decode("utf-8", errors="ignore")
                if not text.upper().startswith("M-SEARCH"):
                    continue
                st_val = ""
                for line in text.splitlines():
                    if line.lower().startswith("st:"):
                        st_val = line.split(":", 1)[1].strip()
                        break
                if not st_val:
                    continue
                location = f"{self.get_base_url()}/dlna/device.xml"
                targets = (
                    self._service_types()
                    if st_val == "ssdp:all"
                    else [(st, usn) for st, usn in self._service_types() if st == st_val]
                )
                for st, usn in targets:
                    reply = (
                        "HTTP/1.1 200 OK\r\n"
                        "CACHE-CONTROL: max-age=1800\r\n"
                        "EXT:\r\n"
                        f"LOCATION: {location}\r\n"
                        "SERVER: Linux/5.15 UPnP/1.0 MusicAlive/1.3\r\n"
                        f"ST: {st}\r\n"
                        f"USN: {usn}\r\n\r\n"
                    )
                    try:
                        sock.sendto(reply.encode("utf-8"), addr)
                    except OSError:
                        pass
        finally:
            self._ssdp_active = False
            sock.close()


def _xml_esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def _container_xml(
    cid: str,
    parent_id: str,
    title: str,
    child_count: int,
    upnp_class: str = "object.container.storageFolder",
    art_url: str = "",
) -> str:
    art_xml = (
        f'<upnp:albumArtURI dlna:profileID="JPEG_MED">{_xml_esc(art_url)}</upnp:albumArtURI>'
        if art_url
        else ""
    )
    return (
        f'<container id="{_xml_esc(cid)}" parentID="{_xml_esc(parent_id)}" '
        f'restricted="1" childCount="{child_count}">'
        f"<dc:title>{_xml_esc(title)}</dc:title>"
        f"{art_xml}"
        f"<upnp:class>{upnp_class}</upnp:class>"
        "</container>"
    )


def _track_item_xml(track: Dict[str, Any], parent_id: str, base_url: str) -> str:
    tid = track["id"]
    rel = track.get("rel_path", "")
    ext = rel.rsplit(".", 1)[-1].lower() if "." in rel else (track.get("format") or "flac").lower()
    mime = _mime_for_track(track)
    dur = _format_dlna_duration(float(track.get("duration") or 0))
    size = int(track.get("size_bytes") or 0)
    sr = int(track.get("sample_rate") or 44100)
    bits = int(track.get("bits_per_sample") or 16)
    stream_url = f"{base_url}/dlna/stream/{tid}.{ext}"
    cover_url = f"{base_url}/dlna/cover/{tid}.jpg"
    art_xml = (
        f'<upnp:albumArtURI dlna:profileID="JPEG_MED">{_xml_esc(cover_url)}</upnp:albumArtURI>'
        if track.get("has_cover")
        else ""
    )
    return (
        f'<item id="track:{_xml_esc(tid)}" parentID="{_xml_esc(parent_id)}" restricted="1">'
        f"<dc:title>{_xml_esc(track.get('title'))}</dc:title>"
        f"<dc:creator>{_xml_esc(track.get('artist'))}</dc:creator>"
        f"<upnp:artist>{_xml_esc(track.get('artist'))}</upnp:artist>"
        f"<upnp:album>{_xml_esc(track.get('album'))}</upnp:album>"
        f"<upnp:genre>{_xml_esc(track.get('genre') or '未分类')}</upnp:genre>"
        f"{art_xml}"
        "<upnp:class>object.item.audioItem.musicTrack</upnp:class>"
        f'<res protocolInfo="http-get:*:{mime}:DLNA.ORG_OP=01;DLNA.ORG_CI=0" size="{size}" duration="{dur}" '
        f'sampleFrequency="{sr}" bitsPerSample="{bits}" nrAudioChannels="2">'
        f"{_xml_esc(stream_url)}</res>"
        "</item>"
    )


def _build_didl(elements: List[str]) -> str:
    return (
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/" '
        'xmlns:dlna="urn:schemas-dlna-org:metadata-1-0/">'
        + "".join(elements)
        + "</DIDL-Lite>"
    )


def _soap_envelope(action_response: str) -> bytes:
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f"<s:Body>{action_response}</s:Body>"
        "</s:Envelope>"
    )
    return xml.encode("utf-8")


def create_dlna_router(dlna: DlnaMediaServer) -> APIRouter:
    router = APIRouter(prefix="/dlna", tags=["DLNA"])

    @router.get("/device.xml")
    def device_xml() -> Response:
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<root xmlns="urn:schemas-upnp-org:device-1-0" xmlns:dlna="urn:schemas-dlna-org:device-1-0">'
            "<specVersion><major>1</major><minor>0</minor></specVersion>"
            "<device>"
            "<deviceType>urn:schemas-upnp-org:device:MediaServer:1</deviceType>"
            f"<friendlyName>{_xml_esc(dlna.friendly_name)}</friendlyName>"
            "<manufacturer>MusicAlive</manufacturer>"
            "<modelName>MusicAlive Lossless Media Server</modelName>"
            "<modelNumber>1.3</modelNumber>"
            f"<UDN>{_xml_esc(dlna.udn)}</UDN>"
            "<dlna:X_DLNADOC>DMS-1.50</dlna:X_DLNADOC>"
            "<serviceList>"
            "<service>"
            "<serviceType>urn:schemas-upnp-org:service:ContentDirectory:1</serviceType>"
            "<serviceId>urn:upnp-org:serviceId:ContentDirectory</serviceId>"
            "<SCPDURL>/dlna/cds.xml</SCPDURL>"
            "<controlURL>/dlna/control/cds</controlURL>"
            "<eventSubURL>/dlna/event/cds</eventSubURL>"
            "</service>"
            "<service>"
            "<serviceType>urn:schemas-upnp-org:service:ConnectionManager:1</serviceType>"
            "<serviceId>urn:upnp-org:serviceId:ConnectionManager</serviceId>"
            "<SCPDURL>/dlna/cms.xml</SCPDURL>"
            "<controlURL>/dlna/control/cms</controlURL>"
            "<eventSubURL>/dlna/event/cms</eventSubURL>"
            "</service>"
            "</serviceList>"
            "</device>"
            "</root>"
        )
        return Response(content=xml.encode("utf-8"), media_type="text/xml; charset=utf-8")

    @router.get("/cds.xml")
    def cds_scpd() -> Response:
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<scpd xmlns="urn:schemas-upnp-org:service-1-0">'
            "<specVersion><major>1</major><minor>0</minor></specVersion>"
            "<actionList>"
            "<action><name>Browse</name><argumentList>"
            "<argument><name>ObjectID</name><direction>in</direction><relatedStateVariable>A_ARG_TYPE_ObjectID</relatedStateVariable></argument>"
            "<argument><name>BrowseFlag</name><direction>in</direction><relatedStateVariable>A_ARG_TYPE_BrowseFlag</relatedStateVariable></argument>"
            "<argument><name>Filter</name><direction>in</direction><relatedStateVariable>A_ARG_TYPE_Filter</relatedStateVariable></argument>"
            "<argument><name>StartingIndex</name><direction>in</direction><relatedStateVariable>A_ARG_TYPE_Index</relatedStateVariable></argument>"
            "<argument><name>RequestedCount</name><direction>in</direction><relatedStateVariable>A_ARG_TYPE_Count</relatedStateVariable></argument>"
            "<argument><name>SortCriteria</name><direction>in</direction><relatedStateVariable>A_ARG_TYPE_SortCriteria</relatedStateVariable></argument>"
            "<argument><name>Result</name><direction>out</direction><relatedStateVariable>A_ARG_TYPE_Result</relatedStateVariable></argument>"
            "<argument><name>NumberReturned</name><direction>out</direction><relatedStateVariable>A_ARG_TYPE_Count</relatedStateVariable></argument>"
            "<argument><name>TotalMatches</name><direction>out</direction><relatedStateVariable>A_ARG_TYPE_Count</relatedStateVariable></argument>"
            "<argument><name>UpdateID</name><direction>out</direction><relatedStateVariable>A_ARG_TYPE_UpdateID</relatedStateVariable></argument>"
            "</argumentList></action>"
            "<action><name>GetSystemUpdateID</name><argumentList>"
            "<argument><name>Id</name><direction>out</direction><relatedStateVariable>SystemUpdateID</relatedStateVariable></argument>"
            "</argumentList></action>"
            "<action><name>GetSearchCapabilities</name><argumentList>"
            "<argument><name>SearchCaps</name><direction>out</direction><relatedStateVariable>SearchCapabilities</relatedStateVariable></argument>"
            "</argumentList></action>"
            "<action><name>GetSortCapabilities</name><argumentList>"
            "<argument><name>SortCaps</name><direction>out</direction><relatedStateVariable>SortCapabilities</relatedStateVariable></argument>"
            "</argumentList></action>"
            "</actionList>"
            "<serviceStateTable>"
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_ObjectID</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_BrowseFlag</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_Filter</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_Index</name><dataType>ui4</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_Count</name><dataType>ui4</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_SortCriteria</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_Result</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>A_ARG_TYPE_UpdateID</name><dataType>ui4</dataType></stateVariable>'
            '<stateVariable sendEvents="yes"><name>SystemUpdateID</name><dataType>ui4</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>SearchCapabilities</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="no"><name>SortCapabilities</name><dataType>string</dataType></stateVariable>'
            "</serviceStateTable>"
            "</scpd>"
        )
        return Response(content=xml.encode("utf-8"), media_type="text/xml; charset=utf-8")

    @router.get("/cms.xml")
    def cms_scpd() -> Response:
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<scpd xmlns="urn:schemas-upnp-org:service-1-0">'
            "<specVersion><major>1</major><minor>0</minor></specVersion>"
            "<actionList>"
            "<action><name>GetProtocolInfo</name><argumentList>"
            "<argument><name>Source</name><direction>out</direction><relatedStateVariable>SourceProtocolInfo</relatedStateVariable></argument>"
            "<argument><name>Sink</name><direction>out</direction><relatedStateVariable>SinkProtocolInfo</relatedStateVariable></argument>"
            "</argumentList></action>"
            "</actionList>"
            "<serviceStateTable>"
            '<stateVariable sendEvents="yes"><name>SourceProtocolInfo</name><dataType>string</dataType></stateVariable>'
            '<stateVariable sendEvents="yes"><name>SinkProtocolInfo</name><dataType>string</dataType></stateVariable>'
            "</serviceStateTable>"
            "</scpd>"
        )
        return Response(content=xml.encode("utf-8"), media_type="text/xml; charset=utf-8")

    def _browse_children(object_id: str, base_url: str) -> List[str]:
        lib = dlna.library
        if object_id == "0":
            stats = lib.get_stats()
            return [
                _container_xml("all", "0", "全部无损曲目", stats["total_tracks"]),
                _container_xml("albums", "0", "按专辑浏览", stats["total_albums"]),
                _container_xml("artists", "0", "按歌手浏览", stats["total_artists"]),
                _container_xml("genres", "0", "按风格浏览", len(lib.get_genres())),
                _container_xml("playlists", "0", "精选歌单", len(lib.list_playlists())),
            ]
        if object_id == "all":
            return [_track_item_xml(t, "all", base_url) for t in lib.get_tracks()]
        if object_id == "albums":
            return [
                _container_xml(
                    f"album:{a['id']}",
                    "albums",
                    f"{a['album']} — {a['artist']}",
                    a["track_count"],
                    upnp_class="object.container.album.musicAlbum",
                    art_url=f"{base_url}/dlna/cover/{a['cover_track_id']}.jpg" if a.get("has_cover") and a.get("cover_track_id") else "",
                )
                for a in lib.get_albums()
            ]
        if object_id.startswith("album:"):
            aid = object_id[6:]
            alb = next((a for a in lib.get_albums() if a["id"] == aid), None)
            if not alb:
                return []
            items = []
            for tid in alb["track_ids"]:
                t = lib.get_track(tid)
                if t:
                    items.append(_track_item_xml(t, object_id, base_url))
            return items
        if object_id == "artists":
            return [
                _container_xml(f"artist:{a['id']}", "artists", a["name"], a["track_count"])
                for a in lib.get_artists()
            ]
        if object_id.startswith("artist:"):
            aid = object_id[7:]
            art = next((a for a in lib.get_artists() if a["id"] == aid), None)
            if not art:
                return []
            items = []
            for tid in art["track_ids"]:
                t = lib.get_track(tid)
                if t:
                    items.append(_track_item_xml(t, object_id, base_url))
            return items
        if object_id == "genres":
            return [
                _container_xml(f"genre:{g['id']}", "genres", g["name"], g["track_count"])
                for g in lib.get_genres()
            ]
        if object_id.startswith("genre:"):
            gid = object_id[6:]
            gn = next((g for g in lib.get_genres() if g["id"] == gid), None)
            if not gn:
                return []
            items = []
            for tid in gn["track_ids"]:
                t = lib.get_track(tid)
                if t:
                    items.append(_track_item_xml(t, object_id, base_url))
            return items
        if object_id == "playlists":
            return [
                _container_xml(f"playlist:{p['id']}", "playlists", p["name"], len(p.get("track_ids") or []))
                for p in lib.list_playlists()
            ]
        if object_id.startswith("playlist:"):
            pid = object_id[9:]
            pl = next((p for p in lib.list_playlists() if p["id"] == pid), None)
            if not pl:
                return []
            items = []
            for tid in pl.get("track_ids") or []:
                t = lib.get_track(tid)
                if t:
                    items.append(_track_item_xml(t, object_id, base_url))
            return items
        return []

    @router.post("/control/cds")
    async def cds_control(request: Request) -> Response:
        if not dlna.enabled:
            return Response(status_code=403)
        soap_action = (request.headers.get("soapaction") or "").strip('"')
        raw_body = (await request.body()).decode("utf-8", errors="ignore")
        host_hdr = (request.headers.get("host") or "").strip()
        base_url = dlna.get_base_url(host_hdr or None)
        update_id = int(dlna.library.get_stats().get("last_scan") or 1)

        if "GetSystemUpdateID" in soap_action:
            body = (
                '<u:GetSystemUpdateIDResponse xmlns:u="urn:schemas-upnp-org:service:ContentDirectory:1">'
                f"<Id>{update_id}</Id>"
                "</u:GetSystemUpdateIDResponse>"
            )
            return Response(content=_soap_envelope(body), media_type="text/xml; charset=utf-8")

        if "GetSearchCapabilities" in soap_action:
            body = (
                '<u:GetSearchCapabilitiesResponse xmlns:u="urn:schemas-upnp-org:service:ContentDirectory:1">'
                "<SearchCaps></SearchCaps>"
                "</u:GetSearchCapabilitiesResponse>"
            )
            return Response(content=_soap_envelope(body), media_type="text/xml; charset=utf-8")

        if "GetSortCapabilities" in soap_action:
            body = (
                '<u:GetSortCapabilitiesResponse xmlns:u="urn:schemas-upnp-org:service:ContentDirectory:1">'
                "<SortCaps></SortCaps>"
                "</u:GetSortCapabilitiesResponse>"
            )
            return Response(content=_soap_envelope(body), media_type="text/xml; charset=utf-8")

        # Parse Browse parameters from SOAP XML
        object_id = "0"
        browse_flag = "BrowseDirectChildren"
        start_idx = 0
        req_count = 0
        try:
            root = ET.fromstring(raw_body)
            for el in root.iter():
                tag = el.tag.rsplit("}", 1)[-1]
                if tag == "ObjectID" and el.text is not None:
                    object_id = el.text.strip()
                elif tag == "BrowseFlag" and el.text is not None:
                    browse_flag = el.text.strip()
                elif tag == "StartingIndex" and el.text:
                    start_idx = max(0, int(el.text.strip()))
                elif tag == "RequestedCount" and el.text:
                    req_count = max(0, int(el.text.strip()))
        except Exception:
            pass

        if browse_flag == "BrowseMetadata":
            if object_id.startswith("track:"):
                t = dlna.library.get_track(object_id[6:])
                elements = [_track_item_xml(t, "all", base_url)] if t else []
            else:
                elements = [_container_xml(object_id, "-1" if object_id == "0" else "0", dlna.friendly_name if object_id == "0" else object_id, 5)]
            didl = _build_didl(elements)
            total = len(elements)
            returned = len(elements)
        else:
            all_items = _browse_children(object_id, base_url)
            total = len(all_items)
            sliced = all_items[start_idx : start_idx + req_count] if req_count > 0 else all_items[start_idx:]
            returned = len(sliced)
            didl = _build_didl(sliced)

        body = (
            '<u:BrowseResponse xmlns:u="urn:schemas-upnp-org:service:ContentDirectory:1">'
            f"<Result>{_xml_esc(didl)}</Result>"
            f"<NumberReturned>{returned}</NumberReturned>"
            f"<TotalMatches>{total}</TotalMatches>"
            f"<UpdateID>{update_id}</UpdateID>"
            "</u:BrowseResponse>"
        )
        return Response(content=_soap_envelope(body), media_type="text/xml; charset=utf-8")

    @router.post("/control/cms")
    async def cms_control() -> Response:
        if not dlna.enabled:
            return Response(status_code=403)
        body = (
            '<u:GetProtocolInfoResponse xmlns:u="urn:schemas-upnp-org:service:ConnectionManager:1">'
            f"<Source>{_xml_esc(_PROTOCOL_INFO_LIST)}</Source>"
            "<Sink></Sink>"
            "</u:GetProtocolInfoResponse>"
        )
        return Response(content=_soap_envelope(body), media_type="text/xml; charset=utf-8")

    @router.api_route("/stream/{track_id}.{ext}", methods=["GET", "HEAD"])
    def dlna_stream_track(track_id: str, ext: str, request: Request) -> Response:
        p = dlna.library.get_track_path(track_id)
        if not p or not p.is_file():
            raise HTTPException(status_code=404, detail="Audio not found")
        mime = _MIME_MAP.get(p.suffix.lower()) or mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        dlna_headers = {
            "transferMode.dlna.org": "Streaming",
            "contentFeatures.dlna.org": "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000",
            "Accept-Ranges": "bytes",
        }
        if request.method == "HEAD":
            return Response(
                status_code=200,
                media_type=mime,
                headers={**dlna_headers, "Content-Length": str(p.stat().st_size)},
            )
        return FileResponse(path=str(p), media_type=mime, headers=dlna_headers)

    @router.api_route("/cover/{track_id}.jpg", methods=["GET", "HEAD"])
    def dlna_cover_jpg(track_id: str, request: Request) -> Response:
        cov = dlna.library.get_cover_data(track_id)
        if not cov:
            raise HTTPException(status_code=404, detail="Cover not found")
        path, raw_bytes, mime = cov
        dlna_headers = {
            "Cache-Control": "public, max-age=86400",
            "transferMode.dlna.org": "Interactive",
            "contentFeatures.dlna.org": "DLNA.ORG_PN=JPEG_MED;DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=00F00000000000000000000000000000",
        }
        if request.method == "HEAD":
            size = path.stat().st_size if (path is not None and path.is_file()) else len(raw_bytes or b"")
            return Response(status_code=200, media_type=mime, headers={**dlna_headers, "Content-Length": str(size)})
        if path is not None:
            return FileResponse(path=str(path), media_type=mime, headers=dlna_headers)
        return Response(content=raw_bytes or b"", media_type=mime, headers=dlna_headers)

    @router.api_route("/event/{svc}", methods=["SUBSCRIBE", "UNSUBSCRIBE"])
    async def event_stub(svc: str) -> Response:
        return Response(
            status_code=200,
            headers={"SID": f"uuid:{uuid.uuid4()}", "TIMEOUT": "Second-1800"},
        )

    return router
