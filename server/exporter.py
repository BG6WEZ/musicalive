"""
Audio export & local download engine for MusicAlive.
Supports single track, album, or multi-select batch export with format conversion,
consistent metadata tagging, and unified 600x600 JPEG album cover embedding.
"""
import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TPE1, TPE2, TIT2, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover
from PIL import Image, ImageOps

from server.library_scanner import LibraryManager

EXPORT_FORMATS = {
    "original": {"label": "原格式无损（FLAC/MP3/M4A 内嵌 600×600 封面；WAV/APE 原样导出）", "ext": None},
    "flac": {"label": "FLAC 无损", "ext": ".flac"},
    "alac": {"label": "ALAC 无损 (.m4a · Apple/iPod)", "ext": ".m4a"},
    "mp3_320": {"label": "MP3 320 kbps（通用）", "ext": ".mp3"},
    "aac_256": {"label": "AAC 256 kbps (.m4a)", "ext": ".m4a"},
}

COVER_SIZE = (600, 600)


def _ffmpeg_threads() -> str:
    raw = os.environ.get("FFMPEG_THREADS", "2").strip()
    try:
        val = int(raw)
        if val >= 0:
            return str(val)
    except ValueError:
        pass
    return "2"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().strip(".")
    return cleaned or "track"


def render_cover_600(raw_bytes: bytes) -> Optional[bytes]:
    """Resize/crop any cover image cleanly to 600x600 RGB JPEG."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fitted = ImageOps.fit(img.convert("RGB"), COVER_SIZE, method=Image.Resampling.LANCZOS)
            out = io.BytesIO()
            fitted.save(out, format="JPEG", quality=92, optimize=True)
            return out.getvalue()
    except Exception:
        return None


def _get_track_cover_600(library: LibraryManager, track_id: str) -> Optional[bytes]:
    cov = library.get_cover_data(track_id)
    if not cov:
        return None
    path, raw_bytes, _mime = cov
    data = raw_bytes
    if data is None and path is not None and path.is_file():
        try:
            data = path.read_bytes()
        except OSError:
            return None
    if not data:
        return None
    return render_cover_600(data)


def _embed_tags_and_cover(
    audio_path: Path,
    track: Dict[str, Any],
    cover_600: Optional[bytes],
) -> None:
    """Write normalized Title/Artist/Album tags and 600x600 Front Cover into FLAC, MP3, or M4A."""
    ext = audio_path.suffix.lower()
    title = track.get("title") or audio_path.stem
    artist = track.get("artist") or "未知歌手"
    album = track.get("album") or "未知专辑"

    if ext == ".flac":
        audio = FLAC(str(audio_path))
        audio["TITLE"] = [title]
        audio["ARTIST"] = [artist]
        audio["ALBUM"] = [album]
        audio["ALBUMARTIST"] = [artist]
        if cover_600:
            audio.clear_pictures()
            pic = Picture()
            pic.type = 3  # Front cover
            pic.mime = "image/jpeg"
            pic.desc = "Cover (front)"
            pic.width = COVER_SIZE[0]
            pic.height = COVER_SIZE[1]
            pic.depth = 24
            pic.data = cover_600
            audio.add_picture(pic)
        audio.save()

    elif ext == ".mp3":
        try:
            tags = ID3(str(audio_path))
        except ID3NoHeaderError:
            tags = ID3()
        tags.delall("TIT2")
        tags.delall("TPE1")
        tags.delall("TALB")
        tags.delall("TPE2")
        tags.add(TIT2(encoding=3, text=title))
        tags.add(TPE1(encoding=3, text=artist))
        tags.add(TALB(encoding=3, text=album))
        tags.add(TPE2(encoding=3, text=artist))
        if cover_600:
            tags.delall("APIC")
            tags.add(
                APIC(
                    encoding=3,
                    mime="image/jpeg",
                    type=3,
                    desc="Cover",
                    data=cover_600,
                )
            )
        tags.save(str(audio_path), v2_version=3)

    elif ext in {".m4a", ".alac"}:
        audio = MP4(str(audio_path))
        if audio.tags is None:
            audio.add_tags()
        audio.tags["\xa9nam"] = [title]
        audio.tags["\xa9ART"] = [artist]
        audio.tags["\xa9alb"] = [album]
        audio.tags["aART"] = [artist]
        if cover_600:
            audio.tags["covr"] = [MP4Cover(cover_600, imageformat=MP4Cover.FORMAT_JPEG)]
        audio.save()


def _transcode_audio(src_path: Path, dst_path: Path, fmt: str) -> None:
    if fmt == "original":
        shutil.copy2(src_path, dst_path)
        return

    src_ext = src_path.suffix.lower()
    if fmt == "flac" and src_ext == ".flac":
        shutil.copy2(src_path, dst_path)
        return

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("服务器未安装 ffmpeg，无法进行格式转换")

    base = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-threads", _ffmpeg_threads(),
        "-fflags", "+genpts+discardcorrupt",
        "-i", str(src_path),
        "-map", "0:a:0", "-vn", "-sn", "-dn",
    ]

    if fmt == "flac":
        cmd = base + ["-c:a", "flac", "-compression_level", "5", "-map_metadata", "0", str(dst_path)]
    elif fmt == "alac":
        cmd = base + [
            "-c:a", "alac", "-sample_fmt", "s16p", "-ar", "44100", "-ac", "2",
            "-map_metadata", "0", "-movflags", "+faststart", "-f", "ipod", str(dst_path),
        ]
    elif fmt == "mp3_320":
        cmd = base + [
            "-c:a", "libmp3lame", "-b:a", "320k", "-ar", "44100", "-ac", "2",
            "-id3v2_version", "3", "-map_metadata", "0", str(dst_path),
        ]
    elif fmt == "aac_256":
        cmd = base + [
            "-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2",
            "-map_metadata", "0", "-movflags", "+faststart", "-f", "ipod", str(dst_path),
        ]
    else:
        raise ValueError(f"不支持的导出格式: {fmt}")

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    except subprocess.TimeoutExpired:
        raise RuntimeError("FFmpeg 转换超时（超过 180 秒），请检查源文件是否损坏")
    if res.returncode != 0 or not dst_path.is_file() or dst_path.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg 转换失败: {res.stderr.strip() or '未知错误'}")


def prepare_export_file(
    library: LibraryManager,
    track_ids: List[str],
    fmt: str = "original",
    archive_name: str = "MusicAlive_Export",
    include_lrc: bool = True,
) -> Tuple[Path, str, str, Path]:
    """
    Prepare either a single exported audio file (if len == 1) or a ZIP archive (if len > 1).
    Returns (file_path, download_filename, media_type, temp_dir_to_cleanup).
    """
    if fmt not in EXPORT_FORMATS:
        raise ValueError(f"不支持的格式: {fmt}")

    resolved: List[Tuple[Dict[str, Any], Path]] = []
    for tid in dict.fromkeys(track_ids):
        t = library.get_track(tid)
        p = library.get_track_path(tid)
        if t and p and p.is_file():
            resolved.append((t, p))

    if not resolved:
        raise FileNotFoundError("未找到可导出的音频文件")

    tmp_dir = Path(tempfile.mkdtemp(prefix="musicalive_export_"))
    try:
        # Cache 600x600 cover by (artist, album) so albums only resize once
        cover_cache: Dict[str, Optional[bytes]] = {}

        def process_one(track: Dict[str, Any], src_path: Path, out_dir: Path) -> Tuple[Path, str]:
            out_ext = EXPORT_FORMATS[fmt]["ext"] or src_path.suffix.lower()
            base_name = _safe_filename(f"{track['title']} - {track['artist']}")
            out_name = f"{base_name}{out_ext}"
            out_path = out_dir / out_name
            # Ensure unique filename if duplicate title+artist in batch
            counter = 2
            while out_path.exists():
                out_name = f"{base_name} ({counter}){out_ext}"
                out_path = out_dir / out_name
                counter += 1

            _transcode_audio(src_path, out_path, fmt)

            akey = f"{track.get('artist', '')}::{track.get('album', '')}"
            if akey not in cover_cache:
                cover_cache[akey] = _get_track_cover_600(library, track["id"])
            _embed_tags_and_cover(out_path, track, cover_cache[akey])
            return out_path, out_name

        if len(resolved) == 1:
            track, src_path = resolved[0]
            out_path, out_name = process_one(track, src_path, tmp_dir)
            ext = out_path.suffix.lower()
            mime = {
                ".flac": "audio/flac",
                ".mp3": "audio/mpeg",
                ".m4a": "audio/mp4",
            }.get(ext, "application/octet-stream")
            return out_path, out_name, mime, tmp_dir

        # Batch / Album ZIP export (ZIP_STORED for fast streaming without wasted recompression)
        zip_name = f"{_safe_filename(archive_name)}.zip"
        zip_path = tmp_dir / zip_name
        work_dir = tmp_dir / "files"
        work_dir.mkdir(exist_ok=True)

        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
            for track, src_path in resolved:
                out_path, out_name = process_one(track, src_path, work_dir)
                album_folder = _safe_filename(track.get("album") or "Music")
                arc_audio = f"{album_folder}/{out_name}"
                zf.write(out_path, arcname=arc_audio)
                out_path.unlink(missing_ok=True)
                if include_lrc:
                    lrc_src = src_path.with_suffix(".lrc")
                    if lrc_src.is_file():
                        arc_lrc = f"{album_folder}/{Path(out_name).stem}.lrc"
                        zf.write(lrc_src, arcname=arc_lrc)

        return zip_path, zip_name, "application/zip", tmp_dir
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
