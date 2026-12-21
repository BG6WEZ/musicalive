import hashlib
import json
import os
import re
import shutil
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mutagen import File as MutagenFile
from mutagen.flac import FLAC
from mutagen.id3 import APIC
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4

AUDIO_EXTS = {".flac", ".mp3", ".m4a", ".alac", ".ape", ".wav", ".ogg", ".aac"}
LRC_TIME_RE = re.compile(r"\[(\d{1,3}):(\d{2})(?:\.(\d{1,3}))?\]")


def _track_id(rel_path: str) -> str:
    return hashlib.sha1(rel_path.encode("utf-8")).hexdigest()[:16]


def _first_tag(tags: Any, keys: List[str], default: str = "") -> str:
    if not tags:
        return default
    for k in keys:
        if k in tags:
            val = tags[k]
            if isinstance(val, (list, tuple)) and val:
                v = str(val[0]).strip()
                if v:
                    return v
            elif hasattr(val, "text") and val.text:
                v = str(val.text[0]).strip()
                if v:
                    return v
            else:
                v = str(val).strip()
                if v:
                    return v
    return default


def _parse_filename_fallback(rel_path: str) -> Tuple[str, str, str]:
    p = Path(rel_path)
    stem = p.stem
    parts = p.parts
    artist = parts[0] if len(parts) >= 3 else ""
    album = parts[1] if len(parts) >= 3 else (parts[0] if len(parts) == 2 else "未知专辑")
    title = stem
    if " - " in stem:
        left, right = stem.split(" - ", 1)
        title = left.strip() or stem
        if not artist:
            artist = right.strip()
    return title, artist or "未知歌手", album or "未知专辑"


def _find_folder_cover(audio_path: Path) -> Optional[str]:
    parent = audio_path.parent
    preferred = ["cover.jpg", "cover.jpeg", "cover.png", "folder.jpg", "album.jpg"]
    try:
        entries = list(parent.iterdir())
    except OSError:
        return None
    lower_map = {e.name.lower(): e for e in entries if e.is_file()}
    for name in preferred:
        if name in lower_map:
            return str(lower_map[name])
    stem_jpg = (audio_path.stem + ".jpg").lower()
    if stem_jpg in lower_map:
        return str(lower_map[stem_jpg])
    for e in entries:
        if e.is_file() and e.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            return str(e)
    return None


def _extract_embedded_cover(audio_path: Path) -> Optional[Tuple[bytes, str]]:
    try:
        ext = audio_path.suffix.lower()
        if ext == ".flac":
            audio = FLAC(str(audio_path))
            if audio.pictures:
                pic = audio.pictures[0]
                return pic.data, pic.mime or "image/jpeg"
        elif ext == ".mp3":
            audio = MP3(str(audio_path))
            if audio.tags:
                for frame in audio.tags.values():
                    if isinstance(frame, APIC):
                        return frame.data, frame.mime or "image/jpeg"
        elif ext in {".m4a", ".alac"}:
            audio = MP4(str(audio_path))
            covr = audio.tags.get("covr") if audio.tags else None
            if covr:
                data = bytes(covr[0])
                mime = "image/png" if getattr(covr[0], "imageformat", 13) == 14 else "image/jpeg"
                return data, mime
    except Exception:
        return None
    return None


def parse_lrc(lrc_path: Path) -> List[Dict[str, Any]]:
    if not lrc_path.is_file():
        return []
    raw = None
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            raw = lrc_path.read_text(encoding=enc)
            break
        except Exception:
            continue
    if not raw:
        return []

    lines: List[Dict[str, Any]] = []
    for row in raw.splitlines():
        row = row.strip()
        if not row:
            continue
        matches = list(LRC_TIME_RE.finditer(row))
        if not matches:
            continue
        text = LRC_TIME_RE.sub("", row).strip()
        if not text:
            continue
        for m in matches:
            mins = int(m.group(1))
            secs = int(m.group(2))
            frac = m.group(3) or "0"
            ms = int(frac.ljust(3, "0")[:3])
            t = round(mins * 60 + secs + ms / 1000.0, 3)
            lines.append({"time": t, "text": text})
    lines.sort(key=lambda x: x["time"])
    return lines


class LibraryManager:
    def __init__(self, music_root: str, data_dir: str):
        self.music_root = Path(music_root)
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.playlists_file = self.data_dir / "playlists.json"
        self._lock = threading.RLock()
        self._tracks: Dict[str, Dict[str, Any]] = {}
        self._paths: Dict[str, Path] = {}
        self._cover_paths: Dict[str, Optional[str]] = {}
        self._last_scan: float = 0.0
        self._scanning: bool = False
        self._init_playlists()

    def _init_playlists(self) -> None:
        if not self.playlists_file.exists():
            self.playlists_file.write_text(json.dumps([], ensure_ascii=False, indent=2), encoding="utf-8")

    def scan(self) -> Dict[str, Any]:
        with self._lock:
            self._scanning = True
        started = time.time()
        tracks: Dict[str, Dict[str, Any]] = {}
        paths: Dict[str, Path] = {}
        covers: Dict[str, Optional[str]] = {}

        if self.music_root.exists():
            for dirpath, _, filenames in os.walk(self.music_root):
                for fn in filenames:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext not in AUDIO_EXTS:
                        continue
                    full = Path(dirpath) / fn
                    try:
                        rel = full.relative_to(self.music_root).as_posix()
                        st = full.stat()
                    except OSError:
                        continue

                    tid = _track_id(rel)
                    fb_title, fb_artist, fb_album = _parse_filename_fallback(rel)
                    title, artist, album = fb_title, fb_artist, fb_album
                    genre = ""
                    duration = 0.0
                    sample_rate = 44100
                    bits_per_sample = 16
                    bitrate = 0
                    has_embedded_cover = False

                    try:
                        mf = MutagenFile(str(full))
                        if mf is not None:
                            if getattr(mf, "info", None):
                                duration = float(getattr(mf.info, "length", 0.0) or 0.0)
                                sample_rate = int(getattr(mf.info, "sample_rate", 44100) or 44100)
                                bits_per_sample = int(getattr(mf.info, "bits_per_sample", 16) or 16)
                                br = getattr(mf.info, "bitrate", 0) or 0
                                bitrate = int(br // 1000) if br else 0
                            tags = getattr(mf, "tags", None)
                            title = _first_tag(tags, ["title", "TITLE", "TIT2", "\xa9nam"], fb_title)
                            artist = _first_tag(tags, ["artist", "ARTIST", "TPE1", "\xa9ART"], fb_artist)
                            album = _first_tag(tags, ["album", "ALBUM", "TALB", "\xa9alb"], fb_album)
                            genre = _first_tag(tags, ["genre", "GENRE", "TCON", "\xa9gen"], "")
                            if genre:
                                genre = re.sub(r"^\(\d+\)\s*", "", genre).strip()
                            if ext == ".flac" and getattr(mf, "pictures", None):
                                has_embedded_cover = True
                            elif ext == ".mp3" and tags:
                                has_embedded_cover = any(isinstance(v, APIC) for v in tags.values())
                    except Exception:
                        pass

                    lrc_path = full.with_suffix(".lrc")
                    folder_cover = _find_folder_cover(full)
                    fmt = ext.lstrip(".").upper()
                    khz = f"{sample_rate / 1000:.1f}".rstrip("0").rstrip(".")
                    spec_label = f"{fmt} {bits_per_sample}/{khz}" if fmt in {"FLAC", "ALAC", "WAV", "APE"} else f"{fmt} {bitrate}k"

                    tracks[tid] = {
                        "id": tid,
                        "title": title,
                        "artist": artist,
                        "album": album,
                        "genre": genre or "未分类",
                        "duration": round(duration, 2),
                        "format": fmt,
                        "sample_rate": sample_rate,
                        "bits_per_sample": bits_per_sample,
                        "bitrate": bitrate,
                        "spec_label": spec_label,
                        "is_lossless": fmt in {"FLAC", "ALAC", "WAV", "APE"},
                        "needs_ipod_transcode": fmt not in {"M4A", "ALAC", "MP3", "AAC"} or bits_per_sample > 16 or sample_rate > 48000,
                        "size_bytes": st.st_size,
                        "mtime": int(st.st_mtime),
                        "rel_path": rel,
                        "has_lrc": lrc_path.is_file(),
                        "has_cover": bool(folder_cover or has_embedded_cover),
                    }
                    paths[tid] = full
                    covers[tid] = folder_cover

        with self._lock:
            self._tracks = tracks
            self._paths = paths
            self._cover_paths = covers
            self._last_scan = time.time()
            self._scanning = False

        return {
            "total_tracks": len(tracks),
            "elapsed_ms": int((time.time() - started) * 1000),
            "last_scan": self._last_scan,
        }

    def ensure_scanned(self) -> None:
        if not self._tracks and not self._scanning:
            self.scan()

    def get_tracks(
        self,
        query: str = "",
        album: str = "",
        artist: str = "",
        genre: str = "",
        fmt: str = "",
    ) -> List[Dict[str, Any]]:
        self.ensure_scanned()
        q = query.strip().lower()
        with self._lock:
            items = list(self._tracks.values())
        if q:
            items = [
                t for t in items
                if q in t["title"].lower()
                or q in t["artist"].lower()
                or q in t["album"].lower()
                or q in t.get("genre", "").lower()
                or q in t["rel_path"].lower()
            ]
        if album:
            items = [t for t in items if t["album"] == album]
        if artist:
            items = [t for t in items if t["artist"] == artist]
        if genre:
            items = [t for t in items if t.get("genre", "未分类") == genre]
        if fmt:
            items = [t for t in items if t["format"].lower() == fmt.lower()]
        items.sort(key=lambda x: (-x["mtime"], x["artist"], x["album"], x["title"]))
        return items

    def get_track(self, tid: str) -> Optional[Dict[str, Any]]:
        self.ensure_scanned()
        with self._lock:
            return self._tracks.get(tid)

    def get_track_path(self, tid: str) -> Optional[Path]:
        self.ensure_scanned()
        with self._lock:
            return self._paths.get(tid)

    def get_cover_data(self, tid: str) -> Optional[Tuple[Optional[Path], Optional[bytes], str]]:
        self.ensure_scanned()
        with self._lock:
            folder_cover = self._cover_paths.get(tid)
            audio_path = self._paths.get(tid)
        if folder_cover and os.path.isfile(folder_cover):
            ext = os.path.splitext(folder_cover)[1].lower()
            mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
            return Path(folder_cover), None, mime
        if audio_path and audio_path.is_file():
            emb = _extract_embedded_cover(audio_path)
            if emb:
                return None, emb[0], emb[1]
        return None

    def get_lyrics(self, tid: str) -> List[Dict[str, Any]]:
        p = self.get_track_path(tid)
        if not p:
            return []
        return parse_lrc(p.with_suffix(".lrc"))

    def get_albums(self) -> List[Dict[str, Any]]:
        self.ensure_scanned()
        grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        with self._lock:
            for t in self._tracks.values():
                grouped[(t["album"], t["artist"])].append(t)
        albums = []
        for (alb, art), tracks in grouped.items():
            tracks.sort(key=lambda x: x["title"])
            cover_tid = next((t["id"] for t in tracks if t["has_cover"]), tracks[0]["id"])
            max_bits = max(t["bits_per_sample"] for t in tracks)
            max_sr = max(t["sample_rate"] for t in tracks)
            albums.append({
                "id": _track_id(f"{art}::{alb}"),
                "album": alb,
                "artist": art,
                "track_count": len(tracks),
                "total_duration": round(sum(t["duration"] for t in tracks), 2),
                "total_size_bytes": sum(t["size_bytes"] for t in tracks),
                "cover_track_id": cover_tid,
                "has_cover": any(t["has_cover"] for t in tracks),
                "spec_label": f"{tracks[0]['format']} {max_bits}/{str(max_sr / 1000).rstrip('0').rstrip('.')}",
                "latest_mtime": max(t["mtime"] for t in tracks),
                "track_ids": [t["id"] for t in tracks],
            })
        albums.sort(key=lambda x: (-x["latest_mtime"], x["album"]))
        return albums

    def get_artists(self) -> List[Dict[str, Any]]:
        self.ensure_scanned()
        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        with self._lock:
            for t in self._tracks.values():
                grouped[t["artist"]].append(t)
        artists = []
        for art, tracks in grouped.items():
            tracks.sort(key=lambda x: (-x["mtime"], x["album"], x["title"]))
            cover_tid = next((t["id"] for t in tracks if t["has_cover"]), tracks[0]["id"])
            album_set = {t["album"] for t in tracks}
            artists.append({
                "id": _track_id(f"artist::{art}"),
                "name": art,
                "track_count": len(tracks),
                "album_count": len(album_set),
                "total_size_bytes": sum(t["size_bytes"] for t in tracks),
                "cover_track_id": cover_tid,
                "has_cover": any(t["has_cover"] for t in tracks),
                "latest_mtime": max(t["mtime"] for t in tracks),
                "track_ids": [t["id"] for t in tracks],
            })
        artists.sort(key=lambda x: (-x["track_count"], x["name"]))
        return artists

    def get_genres(self) -> List[Dict[str, Any]]:
        self.ensure_scanned()
        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        with self._lock:
            for t in self._tracks.values():
                grouped[t.get("genre") or "未分类"].append(t)
        genres = []
        for g, tracks in grouped.items():
            tracks.sort(key=lambda x: (-x["mtime"], x["artist"], x["title"]))
            cover_tid = next((t["id"] for t in tracks if t["has_cover"]), tracks[0]["id"])
            album_set = {(t["artist"], t["album"]) for t in tracks}
            artist_set = {t["artist"] for t in tracks}
            genres.append({
                "id": _track_id(f"genre::{g}"),
                "name": g,
                "track_count": len(tracks),
                "album_count": len(album_set),
                "artist_count": len(artist_set),
                "total_size_bytes": sum(t["size_bytes"] for t in tracks),
                "cover_track_id": cover_tid,
                "has_cover": any(t["has_cover"] for t in tracks),
                "latest_mtime": max(t["mtime"] for t in tracks),
                "track_ids": [t["id"] for t in tracks],
            })
        genres.sort(key=lambda x: (x["name"] == "未分类", -x["track_count"], x["name"]))
        return genres

    def get_stats(self) -> Dict[str, Any]:
        self.ensure_scanned()
        with self._lock:
            items = list(self._tracks.values())
        lossless = sum(1 for t in items if t["is_lossless"])
        total_bytes = sum(t["size_bytes"] for t in items)
        artists = {t["artist"] for t in items}
        albums = {(t["artist"], t["album"]) for t in items}
        return {
            "total_tracks": len(items),
            "lossless_tracks": lossless,
            "lossless_ratio": round((lossless / len(items) * 100.0), 1) if items else 0.0,
            "total_albums": len(albums),
            "total_artists": len(artists),
            "total_size_bytes": total_bytes,
            "last_scan": self._last_scan,
        }

    def scan_duplicates(self) -> Dict[str, Any]:
        self.ensure_scanned()
        by_key: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        with self._lock:
            for t in self._tracks.values():
                # Include album in duplicate key so live/remix/different-album editions are not falsely grouped
                key = (
                    f"{t['title'].strip().lower()}::"
                    f"{t['artist'].strip().lower()}::"
                    f"{t['album'].strip().lower()}"
                )
                by_key[key].append(t)
        groups = []
        reclaim_bytes = 0
        for key, items in by_key.items():
            if len(items) > 1:
                items.sort(key=lambda x: (-int(x["is_lossless"]), -x["bits_per_sample"], -x["size_bytes"]))
                reclaim_bytes += sum(x["size_bytes"] for x in items[1:])
                groups.append({
                    "key": key,
                    "title": items[0]["title"],
                    "artist": items[0]["artist"],
                    "recommended_keep_id": items[0]["id"],
                    "items": items,
                })
        return {
            "duplicate_groups": groups,
            "group_count": len(groups),
            "reclaimable_bytes": reclaim_bytes,
        }

    def delete_tracks(self, track_ids: List[str]) -> Dict[str, Any]:
        deleted: List[str] = []
        failed: List[str] = []
        freed_bytes = 0
        removed_dirs: List[str] = []
        for tid in track_ids:
            p = self.get_track_path(tid)
            if not p or not p.is_file():
                failed.append(tid)
                continue
            try:
                freed_bytes += p.stat().st_size
                p.unlink()
                deleted.append(tid)
                lrc = p.with_suffix(".lrc")
                if lrc.is_file():
                    freed_bytes += lrc.stat().st_size
                    lrc.unlink()
                # Only remove parent directory if it is completely empty — never rmtree user files!
                parent = p.parent
                if parent != self.music_root and parent.is_dir():
                    try:
                        if not any(parent.iterdir()):
                            parent.rmdir()
                            removed_dirs.append(parent.relative_to(self.music_root).as_posix())
                    except OSError:
                        pass
            except OSError:
                failed.append(tid)
                continue
        if deleted:
            deleted_set = set(deleted)
            with self._lock:
                playlists = self.list_playlists()
                changed = False
                for pl in playlists:
                    orig = pl.get("track_ids") or []
                    cleaned = [tid for tid in orig if tid not in deleted_set]
                    if len(cleaned) != len(orig):
                        pl["track_ids"] = cleaned
                        pl["updated_at"] = int(time.time())
                        changed = True
                if changed:
                    self.save_playlists(playlists)
        self.scan()
        return {
            "deleted_count": len(deleted),
            "deleted_ids": deleted,
            "failed_ids": failed,
            "freed_bytes": freed_bytes,
            "removed_dirs": removed_dirs,
        }

    def list_playlists(self) -> List[Dict[str, Any]]:
        with self._lock:
            try:
                data = json.loads(self.playlists_file.read_text(encoding="utf-8"))
                return data if isinstance(data, list) else []
            except Exception:
                return []

    def save_playlists(self, playlists: List[Dict[str, Any]]) -> None:
        with self._lock:
            tmp = self.playlists_file.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(playlists, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.playlists_file)

    def create_playlist(self, name: str, track_ids: List[str], description: str = "") -> Dict[str, Any]:
        playlists = self.list_playlists()
        pl = {
            "id": hashlib.sha1(f"{name}-{time.time()}".encode("utf-8")).hexdigest()[:12],
            "name": name.strip(),
            "description": description.strip(),
            "track_ids": list(dict.fromkeys(track_ids)),
            "created_at": int(time.time()),
            "updated_at": int(time.time()),
        }
        playlists.insert(0, pl)
        self.save_playlists(playlists)
        return pl

    def update_playlist(self, pid: str, name: Optional[str], track_ids: Optional[List[str]], description: Optional[str]) -> Optional[Dict[str, Any]]:
        playlists = self.list_playlists()
        for pl in playlists:
            if pl["id"] == pid:
                if name is not None:
                    pl["name"] = name.strip()
                if description is not None:
                    pl["description"] = description.strip()
                if track_ids is not None:
                    pl["track_ids"] = list(dict.fromkeys(track_ids))
                pl["updated_at"] = int(time.time())
                self.save_playlists(playlists)
                return pl
        return None

    def delete_playlist(self, pid: str) -> bool:
        playlists = self.list_playlists()
        new_list = [p for p in playlists if p["id"] != pid]
        if len(new_list) == len(playlists):
            return False
        self.save_playlists(new_list)
        return True
