"""
Safe iTunesDB reader, backup manager, and incremental track writer for stock-firmware
Apple iPod Classic (6th / 6.5 / 7th Gen).
"""
import os
import random
import shutil
import string
import struct
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from bridge.ipod_hash58 import sign_itunesdb, verify_hash58

MAC_EPOCH_OFFSET = 2082844800  # seconds between 1904-01-01 and 1970-01-01


def _backup_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    root = Path(base) / "MusicAlive" / "backups"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _read_u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _parse_mhod_string(buf: bytes, off: int) -> Tuple[int, str, int]:
    """Parse an mhod atom. Returns (mhod_type, string_value, total_length)."""
    if buf[off:off + 4] != b"mhod":
        return -1, "", 0
    hdr_len = _read_u32(buf, off + 4)
    total_len = _read_u32(buf, off + 8)
    mhod_type = _read_u32(buf, off + 12)
    value = ""
    if mhod_type in {1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 13, 14} and total_len >= hdr_len + 16:
        str_len = _read_u32(buf, off + hdr_len + 4)
        raw = buf[off + hdr_len + 16: off + hdr_len + 16 + str_len]
        try:
            value = raw.decode("utf-16-le", errors="ignore").rstrip("\x00")
        except Exception:
            value = ""
    return mhod_type, value, total_len


def read_itunesdb_tracks(db_path: Path) -> List[Dict[str, Any]]:
    """Parse existing track entries (mhit + mhod) from iPod_Control/iTunes/iTunesDB."""
    if not db_path.is_file():
        return []
    buf = db_path.read_bytes()
    if len(buf) < 0x6C or buf[0:4] != b"mhbd":
        return []

    tracks: List[Dict[str, Any]] = []
    mhbd_hdr = _read_u32(buf, 4)
    mhsd_count = _read_u32(buf, 20)
    pos = mhbd_hdr

    for _ in range(mhsd_count):
        if pos + 16 > len(buf) or buf[pos:pos + 4] != b"mhsd":
            break
        mhsd_hdr = _read_u32(buf, pos + 4)
        mhsd_len = _read_u32(buf, pos + 8)
        mhsd_type = _read_u32(buf, pos + 12)
        if mhsd_type == 1:
            # Track list dataset (mhlt)
            mhlt_pos = pos + mhsd_hdr
            if mhlt_pos + 12 <= len(buf) and buf[mhlt_pos:mhlt_pos + 4] == b"mhlt":
                mhlt_hdr = _read_u32(buf, mhlt_pos + 4)
                track_count = _read_u32(buf, mhlt_pos + 8)
                tpos = mhlt_pos + mhlt_hdr
                for _t in range(track_count):
                    if tpos + 48 > len(buf) or buf[tpos:tpos + 4] != b"mhit":
                        break
                    mhit_hdr = _read_u32(buf, tpos + 4)
                    mhit_len = _read_u32(buf, tpos + 8)
                    mhod_count = _read_u32(buf, tpos + 12)
                    track_id = _read_u32(buf, tpos + 16)
                    size_bytes = _read_u32(buf, tpos + 36)
                    duration_ms = _read_u32(buf, tpos + 40)
                    bitrate = _read_u32(buf, tpos + 56) if mhit_hdr >= 60 else 0
                    dbid = struct.unpack_from("<Q", buf, tpos + 112)[0] if mhit_hdr >= 120 else 0
                    has_artwork = buf[tpos + 164] if mhit_hdr >= 165 else 0
                    mhii_link = _read_u32(buf, tpos + 352) if mhit_hdr >= 356 else 0

                    meta: Dict[int, str] = {}
                    mpos = tpos + mhit_hdr
                    for _m in range(mhod_count):
                        if mpos + 16 > tpos + mhit_len:
                            break
                        mt, mv, ml = _parse_mhod_string(buf, mpos)
                        if ml <= 0:
                            break
                        if mv:
                            meta[mt] = mv
                        mpos += ml

                    tracks.append({
                        "ipod_track_id": track_id,
                        "title": meta.get(1, ""),
                        "location": meta.get(2, ""),
                        "album": meta.get(3, ""),
                        "artist": meta.get(4, ""),
                        "filetype": meta.get(6, ""),
                        "size_bytes": size_bytes,
                        "duration": round(duration_ms / 1000.0, 2),
                        "bitrate": bitrate,
                        "dbid": dbid,
                        "has_artwork": has_artwork == 1 and mhii_link > 0,
                        "mhii_link": mhii_link,
                    })
                    tpos += mhit_len
            break
        pos += mhsd_len
    return tracks


def backup_itunesdb(db_path: Path, firewire_guid: str) -> Optional[Path]:
    if not db_path.is_file():
        return None
    ts = f"{time.strftime('%Y%m%d_%H%M%S')}_{int(time.time() * 1_000_000) % 1_000_000:06d}"
    dest = _backup_root() / f"{firewire_guid}_{ts}_iTunesDB"
    shutil.copy2(db_path, dest)
    # Keep last 20 backups per device
    existing = sorted(_backup_root().glob(f"{firewire_guid}_*_iTunesDB"), reverse=True)
    for old in existing[20:]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


def list_backups(firewire_guid: str) -> List[Dict[str, Any]]:
    items = []
    for p in sorted(_backup_root().glob(f"{firewire_guid}_*_iTunesDB"), reverse=True):
        st = p.stat()
        items.append({
            "filename": p.name,
            "path": str(p),
            "size_bytes": st.st_size,
            "mtime": int(st.st_mtime),
        })
    return items


def allocate_ipod_music_path(drive_root: Path, ext: str = ".m4a") -> Tuple[Path, str]:
    """Allocate a short 4-char filename inside iPod_Control/Music/F00..F49."""
    music_dir = drive_root / "iPod_Control" / "Music"
    music_dir.mkdir(parents=True, exist_ok=True)
    folder_idx = random.randint(0, 49)
    folder_name = f"F{folder_idx:02d}"
    folder = music_dir / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(200):
        code = "MA" + "".join(random.choices(alphabet, k=2))
        filename = f"{code}{ext.lower()}"
        full = folder / filename
        if not full.exists():
            ipod_loc = f":iPod_Control:Music:{folder_name}:{filename}"
            return full, ipod_loc
    raise RuntimeError("无法在 iPod_Control/Music 中分配唯一文件名")


def _build_mhod_string(mhod_type: int, text: str) -> bytes:
    encoded = (text or "").encode("utf-16-le")
    hdr_len = 24
    body = struct.pack("<IIII", 1, len(encoded), 1, 0) + encoded
    total_len = hdr_len + len(body)
    header = b"mhod" + struct.pack("<IIIII", hdr_len, total_len, mhod_type, 0, 0)
    return header + body


def _build_mhit(
    track_id: int,
    title: str,
    artist: str,
    album: str,
    ipod_location: str,
    size_bytes: int,
    duration_ms: int,
    bitrate: int,
    sample_rate: int,
    filetype_label: str,
    dbid: Optional[int] = None,
    mhii_link: int = 0,
    artwork_size: int = 0,
) -> bytes:
    mhods = [
        _build_mhod_string(1, title),
        _build_mhod_string(2, ipod_location),
        _build_mhod_string(3, album),
        _build_mhod_string(4, artist),
        _build_mhod_string(6, filetype_label),
    ]
    mhod_blob = b"".join(mhods)
    mhit_hdr_len = 0x184  # Standard Classic 6/7G mhit header size (388 bytes)
    total_len = mhit_hdr_len + len(mhod_blob)
    mac_now = int(time.time()) + MAC_EPOCH_OFFSET
    resolved_dbid = dbid if dbid else random.getrandbits(64)

    hdr = bytearray(mhit_hdr_len)
    hdr[0:4] = b"mhit"
    struct.pack_into("<I", hdr, 4, mhit_hdr_len)
    struct.pack_into("<I", hdr, 8, total_len)
    struct.pack_into("<I", hdr, 12, len(mhods))
    struct.pack_into("<I", hdr, 16, track_id)
    struct.pack_into("<I", hdr, 20, 1)  # visible = 1
    hdr[24:28] = b" M4A" if ipod_location.lower().endswith(".m4a") else b" MP3"
    hdr[28] = 0  # type1
    hdr[29] = 1  # type2 (VBR/ALAC)
    struct.pack_into("<I", hdr, 32, mac_now)  # last modified
    struct.pack_into("<I", hdr, 36, size_bytes)
    struct.pack_into("<I", hdr, 40, duration_ms)
    struct.pack_into("<I", hdr, 56, bitrate)
    struct.pack_into("<I", hdr, 60, sample_rate << 16)
    struct.pack_into("<I", hdr, 104, mac_now)  # date added
    struct.pack_into("<Q", hdr, 112, resolved_dbid)
    if mhii_link > 0:
        struct.pack_into("<H", hdr, 124, 1)  # artwork_count = 1
        struct.pack_into("<I", hdr, 128, artwork_size)
        hdr[164] = 1  # has_artwork = 1
        struct.pack_into("<I", hdr, 352, mhii_link)
    struct.pack_into("<I", hdr, 208, 1)  # media_type = Audio (0x00000001)
    return bytes(hdr) + mhod_blob


def _build_mhip(track_id: int, entry_id: int) -> bytes:
    mhip_hdr = 76
    hdr = bytearray(mhip_hdr)
    hdr[0:4] = b"mhip"
    struct.pack_into("<I", hdr, 4, mhip_hdr)
    struct.pack_into("<I", hdr, 8, mhip_hdr)
    struct.pack_into("<I", hdr, 12, 0)
    struct.pack_into("<I", hdr, 20, entry_id)
    struct.pack_into("<I", hdr, 24, track_id)
    return bytes(hdr)


def append_tracks_to_itunesdb(
    db_path: Path,
    firewire_guid: str,
    new_tracks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Safely backup existing iTunesDB, append new mhit + Master Playlist mhip entries,
    update all chunk lengths, compute & write Hash58, and verify before committing.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"未找到 iPod 数据库: {db_path}")

    original = db_path.read_bytes()
    if original[0:4] != b"mhbd":
        raise ValueError("iTunesDB 文件头损坏（非 mhbd）")

    # Mandatory pre-write safety gate: verify our Hash58 engine matches the untouched original DB
    scheme = struct.unpack_from("<H", original, 0x30)[0]
    if scheme == 1 and not verify_hash58(original, firewire_guid):
        raise RuntimeError(
            "写前安全校验未通过：现有 iTunesDB 的 Hash58 与 FirewireGuid 不匹配，已中止写入以保护原有曲库"
        )

    backup_file = backup_itunesdb(db_path, firewire_guid)

    existing_tracks = read_itunesdb_tracks(db_path)
    next_track_id = max([t["ipod_track_id"] for t in existing_tracks], default=100) + 1

    # Walk mhsd datasets and rebuild mhbd cleanly
    mhbd_hdr = _read_u32(original, 4)
    mhsd_count = _read_u32(original, 20)
    pos = mhbd_hdr
    rebuilt_datasets: List[bytes] = []
    added_ids: List[int] = []

    new_mhit_chunks: List[bytes] = []
    for item in new_tracks:
        tid = next_track_id
        next_track_id += 1
        added_ids.append(tid)
        new_mhit_chunks.append(
            _build_mhit(
                track_id=tid,
                title=item["title"],
                artist=item["artist"],
                album=item["album"],
                ipod_location=item["ipod_location"],
                size_bytes=item["size_bytes"],
                duration_ms=int(item["duration"] * 1000),
                bitrate=item.get("bitrate", 900),
                sample_rate=item.get("sample_rate", 44100),
                filetype_label=item.get("filetype_label", "Apple Lossless audio file"),
                dbid=item.get("dbid"),
                mhii_link=item.get("mhii_link", 0),
                artwork_size=item.get("artwork_size", 0),
            )
        )
    new_mhit_blob = b"".join(new_mhit_chunks)
    new_mhip_blob = b"".join(_build_mhip(tid, tid + 10000) for tid in added_ids)

    for _ in range(mhsd_count):
        mhsd_hdr = _read_u32(original, pos + 4)
        mhsd_len = _read_u32(original, pos + 8)
        mhsd_type = _read_u32(original, pos + 12)
        chunk = bytearray(original[pos: pos + mhsd_len])

        if mhsd_type == 1 and chunk[mhsd_hdr:mhsd_hdr + 4] == b"mhlt":
            old_count = _read_u32(chunk, mhsd_hdr + 8)
            struct.pack_into("<I", chunk, mhsd_hdr + 8, old_count + len(added_ids))
            chunk.extend(new_mhit_blob)
            struct.pack_into("<I", chunk, 8, len(chunk))
        elif mhsd_type in {2, 3} and chunk[mhsd_hdr:mhsd_hdr + 4] == b"mhlp":
            # Append new mhip entries to Master Playlist (first mhyp)
            mhlp_hdr = _read_u32(chunk, mhsd_hdr + 4)
            pl_count = _read_u32(chunk, mhsd_hdr + 8)
            if pl_count >= 1:
                mhyp_off = mhsd_hdr + mhlp_hdr
                if chunk[mhyp_off:mhyp_off + 4] == b"mhyp":
                    mhyp_len = _read_u32(chunk, mhyp_off + 8)
                    old_items = _read_u32(chunk, mhyp_off + 16)
                    insert_at = mhyp_off + mhyp_len
                    struct.pack_into("<I", chunk, mhyp_off + 8, mhyp_len + len(new_mhip_blob))
                    struct.pack_into("<I", chunk, mhyp_off + 16, old_items + len(added_ids))
                    chunk[insert_at:insert_at] = new_mhip_blob
                    struct.pack_into("<I", chunk, 8, len(chunk))
        rebuilt_datasets.append(bytes(chunk))
        pos += mhsd_len

    new_mhbd = bytearray(original[:mhbd_hdr])
    for ds in rebuilt_datasets:
        new_mhbd.extend(ds)
    struct.pack_into("<I", new_mhbd, 8, len(new_mhbd))

    signed = sign_itunesdb(bytes(new_mhbd), firewire_guid)
    if not verify_hash58(signed, firewire_guid):
        raise RuntimeError("Hash58 写前自检失败，已中止写入以保护 iPod 数据库")

    tmp_path = db_path.with_suffix(".tmp")
    with open(tmp_path, "wb") as wf:
        wf.write(signed)
        wf.flush()
        os.fsync(wf.fileno())
    # Read-back verification from disk before replacing live iTunesDB
    written_back = tmp_path.read_bytes()
    if len(written_back) != len(signed) or not verify_hash58(written_back, firewire_guid):
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError("iTunesDB 写盘回读校验失败，已中止替换以保护原库")
    os.replace(tmp_path, db_path)

    return {
        "added_count": len(added_ids),
        "backup_path": str(backup_file) if backup_file else None,
        "hash58_verified": True,
    }


def patch_track_artworks(
    db_path: Path,
    firewire_guid: str,
    updates: Dict[int, Dict[str, int]],
) -> Dict[str, Any]:
    """Patch artwork_count/artwork_size/has_artwork/mhii_link in-place on existing mhit tracks and re-sign Hash58."""
    if not updates or not db_path.is_file():
        return {"patched": 0}
    original = db_path.read_bytes()
    if original[0:4] != b"mhbd":
        raise ValueError("iTunesDB 文件头损坏")
    scheme = struct.unpack_from("<H", original, 0x30)[0]
    if scheme == 1 and not verify_hash58(original, firewire_guid):
        raise RuntimeError("写前 Hash58 校验未通过，已中止修补")

    backup_file = backup_itunesdb(db_path, firewire_guid)
    buf = bytearray(original)
    mhbd_hdr = _read_u32(buf, 4)
    mhsd_cnt = _read_u32(buf, 20)
    pos = mhbd_hdr
    patched = 0

    for _ in range(mhsd_cnt):
        sh = _read_u32(buf, pos + 4)
        sl = _read_u32(buf, pos + 8)
        st = _read_u32(buf, pos + 12)
        if st == 1 and buf[pos + sh:pos + sh + 4] == b"mhlt":
            mhlt_p = pos + sh
            mhlt_h = _read_u32(buf, mhlt_p + 4)
            tcnt = _read_u32(buf, mhlt_p + 8)
            tp = mhlt_p + mhlt_h
            for _ in range(tcnt):
                th = _read_u32(buf, tp + 4)
                tl = _read_u32(buf, tp + 8)
                tid = _read_u32(buf, tp + 16)
                if tid in updates and th >= 356:
                    info = updates[tid]
                    struct.pack_into("<H", buf, tp + 124, 1)
                    struct.pack_into("<I", buf, tp + 128, info["artwork_size"])
                    buf[tp + 164] = 1
                    struct.pack_into("<I", buf, tp + 352, info["mhii_link"])
                    patched += 1
                tp += tl
            break
        pos += sl

    signed = sign_itunesdb(bytes(buf), firewire_guid)
    if not verify_hash58(signed, firewire_guid):
        raise RuntimeError("Hash58 写前自检失败")
    tmp_path = db_path.with_suffix(".tmp")
    with open(tmp_path, "wb") as f:
        f.write(signed)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, db_path)
    return {"patched": patched, "backup_path": str(backup_file) if backup_file else None, "hash58_verified": True}
