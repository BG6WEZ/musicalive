import os
from pathlib import Path
from typing import Any, Callable, Dict, List

import httpx

from bridge.device_watcher import resolve_drive_root


def preview_fiio_sync(drive_letter: str, tracks: List[Dict[str, Any]]) -> Dict[str, Any]:
    root = resolve_drive_root(drive_letter)
    music_root = root / "Music"
    to_add = []
    skipped = []
    total_add_bytes = 0

    for t in tracks:
        rel = t["rel_path"].replace("/", os.sep)
        target = music_root / rel
        if target.is_file() and target.stat().st_size == t.get("size_bytes", -1):
            skipped.append(t["id"])
        else:
            to_add.append(t)
            total_add_bytes += int(t.get("size_bytes", 0))

    return {
        "to_add_count": len(to_add),
        "skipped_count": len(skipped),
        "transcode_count": 0,
        "estimated_bytes": total_add_bytes,
        "to_add_ids": [t["id"] for t in to_add],
    }


def sync_to_fiio(
    server_url: str,
    drive_letter: str,
    tracks: List[Dict[str, Any]],
    playlist_name: str,
    on_progress: Callable[[Dict[str, Any]], None],
) -> Dict[str, Any]:
    root = resolve_drive_root(drive_letter)
    music_root = root / "Music"
    playlists_root = root / "Playlists"
    music_root.mkdir(parents=True, exist_ok=True)
    playlists_root.mkdir(parents=True, exist_ok=True)

    copied = 0
    skipped = 0
    m3u_lines = ["#EXTM3U"]
    total = len(tracks)

    with httpx.Client(timeout=120.0) as client:
        for idx, t in enumerate(tracks, start=1):
            rel_posix = t["rel_path"].lstrip("/")
            target = music_root / rel_posix.replace("/", os.sep)
            target.parent.mkdir(parents=True, exist_ok=True)
            m3u_lines.append(f"#EXTINF:{int(t.get('duration', 0))},{t.get('artist', '')} - {t.get('title', '')}")
            m3u_lines.append(f"../Music/{rel_posix}")

            if target.is_file() and target.stat().st_size == t.get("size_bytes", -1):
                skipped += 1
                on_progress({
                    "current": idx,
                    "total": total,
                    "title": t["title"],
                    "stage": "skipped",
                    "percent": round(idx / max(total, 1) * 100, 1),
                })
                continue

            on_progress({
                "current": idx,
                "total": total,
                "title": t["title"],
                "stage": "downloading",
                "percent": round((idx - 0.5) / max(total, 1) * 100, 1),
            })

            with client.stream("GET", f"{server_url.rstrip('/')}/api/stream/{t['id']}") as resp:
                resp.raise_for_status()
                tmp = target.with_suffix(target.suffix + ".part")
                with open(tmp, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        f.write(chunk)
                os.replace(tmp, target)

            # Copy matching .lrc if present
            if t.get("has_lrc"):
                try:
                    lrc_resp = client.get(f"{server_url.rstrip('/')}/api/lrc-raw/{t['id']}")
                    if lrc_resp.status_code == 200:
                        target.with_suffix(".lrc").write_bytes(lrc_resp.content)
                except Exception:
                    pass

            copied += 1
            on_progress({
                "current": idx,
                "total": total,
                "title": t["title"],
                "stage": "copied",
                "percent": round(idx / max(total, 1) * 100, 1),
            })

    if playlist_name:
        safe_name = "".join(c for c in playlist_name if c not in '<>:"/\\|?*').strip() or "MusicAlive"
        (playlists_root / f"{safe_name}.m3u8").write_text("\n".join(m3u_lines) + "\n", encoding="utf-8")

    return {"copied": copied, "skipped": skipped, "playlist_written": bool(playlist_name)}
