import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def resolve_ffmpeg() -> Optional[str]:
    # 1. Check bundled ffmpeg inside PyInstaller MEIPASS or next to executable
    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cand = Path(meipass) / exe_name
        if cand.is_file():
            return str(cand)
    if getattr(sys, "frozen", False):
        cand = Path(sys.executable).parent / exe_name
        if cand.is_file():
            return str(cand)

    # 2. Check imageio-ffmpeg bundled binary
    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass

    # 3. Fallback to system PATH
    return shutil.which("ffmpeg")


def _copy_to_usb_with_retry(src_file: Path, dst_path: Path, retries: int = 3) -> None:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            tmp_dst = dst_path.with_suffix(".tmp")
            with open(src_file, "rb") as rf, open(tmp_dst, "wb") as wf:
                while True:
                    chunk = rf.read(1024 * 512)
                    if not chunk:
                        break
                    wf.write(chunk)
                wf.flush()
                os.fsync(wf.fileno())
            os.replace(tmp_dst, dst_path)
            return
        except Exception as exc:
            last_err = exc
            try:
                if tmp_dst.exists():
                    tmp_dst.unlink()
            except OSError:
                pass
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"写入 iPod USB 存储失败（重试 {retries} 次）: {last_err}")


def transcode_for_ipod(
    src_path: Path,
    dst_path: Path,
    codec: str = "alac",
) -> Dict[str, object]:
    """
    Transcode lossless FLAC / 24-bit audio for stock iPod Classic (max 16-bit / 48kHz).
    Always transcodes on fast local temp storage first, then copies sequentially to iPod USB HDD
    to prevent FAT32/USB seek failures (-22 Invalid argument) during -movflags +faststart.
    """
    ffmpeg = resolve_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("未找到 FFmpeg，请先运行 pip install -r bridge/requirements.txt 安装内置 ffmpeg")

    with tempfile.TemporaryDirectory(prefix="musicalive_tc_") as local_tmp:
        local_out = Path(local_tmp) / "out.m4a"
        if codec == "aac":
            cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-fflags", "+genpts+discardcorrupt",
                "-i", str(src_path),
                "-map", "0:a:0", "-vn", "-sn", "-dn",
                "-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2",
                "-map_metadata", "0",
                "-movflags", "+faststart",
                "-f", "ipod",
                str(local_out),
            ]
            label = "AAC audio file"
            target_bitrate = 256
        else:
            cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-fflags", "+genpts+discardcorrupt",
                "-i", str(src_path),
                "-map", "0:a:0", "-vn", "-sn", "-dn",
                "-c:a", "alac", "-sample_fmt", "s16p", "-ar", "44100", "-ac", "2",
                "-map_metadata", "0",
                "-movflags", "+faststart",
                "-f", "ipod",
                str(local_out),
            ]
            label = "Apple Lossless audio file"
            target_bitrate = 950

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180, creationflags=_NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise RuntimeError("FFmpeg 转码超时（超过 180 秒），请检查源音频文件")
        if res.returncode != 0 or not local_out.is_file() or local_out.stat().st_size == 0:
            # Fallback: strip problematic metadata/timestamps via aresample & mp4 muxer
            fallback_cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-err_detect", "ignore_err", "-fflags", "+genpts+discardcorrupt",
                "-i", str(src_path),
                "-map", "0:a:0", "-vn", "-sn", "-dn",
                "-af", "aresample=async=1:first_pts=0",
                "-c:a", "aac" if codec == "aac" else "alac",
                *(["-b:a", "256k"] if codec == "aac" else ["-sample_fmt", "s16p"]),
                "-ar", "44100", "-ac", "2",
                "-map_metadata", "-1",
                "-movflags", "+faststart",
                "-f", "mp4",
                str(local_out),
            ]
            try:
                res2 = subprocess.run(fallback_cmd, capture_output=True, text=True, check=False, timeout=180, creationflags=_NO_WINDOW)
            except subprocess.TimeoutExpired:
                raise RuntimeError("FFmpeg 兜底转码超时（超过 180 秒）")
            if res2.returncode != 0 or not local_out.is_file() or local_out.stat().st_size == 0:
                raise RuntimeError(f"FFmpeg 转码失败: {(res2.stderr or res.stderr).strip() or '未知错误'}")

        size_bytes = local_out.stat().st_size
        _copy_to_usb_with_retry(local_out, dst_path)

    return {
        "output_path": str(dst_path),
        "size_bytes": size_bytes,
        "sample_rate": 44100,
        "bitrate": target_bitrate,
        "filetype_label": label,
    }
