"""
Native Apple iPod Classic (6th / 6.5 / 7th Gen) ArtworkDB + RGB565 LE .ithmb writer.
Matches the exact on-device ArtworkDB schema (formats 1055=128x128, 1060=320x320, 1061=55x55/stride 56).
"""
import io
import os
import shutil
import struct
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageOps

# (format_id, width, height, row_bytes, total_bytes, ithmb_filename)
CLASSIC_FORMATS: List[Tuple[int, int, int, int, int, str]] = [
    (1055, 128, 128, 256, 32768, ":F1055_1.ithmb"),
    (1060, 320, 320, 640, 204800, ":F1060_1.ithmb"),
    (1061, 55, 55, 112, 6160, ":F1061_1.ithmb"),
]


def _backup_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    root = Path(base) / "MusicAlive" / "backups"
    root.mkdir(parents=True, exist_ok=True)
    return root


def backup_artworkdb(art_db_path: Path, firewire_guid: str) -> Optional[Path]:
    if not art_db_path.is_file():
        return None
    ts = f"{time.strftime('%Y%m%d_%H%M%S')}_{int(time.time() * 1_000_000) % 1_000_000:06d}"
    dest = _backup_root() / f"{firewire_guid}_{ts}_ArtworkDB"
    shutil.copy2(art_db_path, dest)
    existing = sorted(_backup_root().glob(f"{firewire_guid}_*_ArtworkDB"), reverse=True)
    for old in existing[20:]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


def encode_rgb565_le(image_bytes: bytes, width: int, height: int, row_bytes: int) -> bytes:
    """Render cover JPEG/PNG into raw little-endian RGB565 bitmap with exact row stride."""
    with Image.open(io.BytesIO(image_bytes)) as raw:
        img = ImageOps.fit(raw.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
        pixels = list(img.getdata())

    pad_len = row_bytes - width * 2
    pad = b"\x00" * max(pad_len, 0)
    out = bytearray(row_bytes * height)
    dst = 0
    for y in range(height):
        row_start = y * width
        for x in range(width):
            r, g, b = pixels[row_start + x]
            val = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            out[dst] = val & 0xFF
            out[dst + 1] = (val >> 8) & 0xFF
            dst += 2
        if pad_len > 0:
            out[dst:dst + pad_len] = pad
            dst += pad_len
    return bytes(out)


def _build_mhod_type3_filename(ithmb_name: str) -> bytes:
    """Build mhod type 3 (UTF-16LE filename child inside mhni), exact Classic layout."""
    encoded = ithmb_name.encode("utf-16-le")
    mhod_hdr = 24
    # Classic ArtworkDB mhod type 3 body: u32 str_len, u32 encoding (2=UTF-16LE), u32 unk(0), bytes
    body = struct.pack("<III", len(encoded), 2, 0) + encoded
    # Pad to 4-byte alignment
    rem = len(body) % 4
    if rem:
        body += b"\x00" * (4 - rem)
    total_len = mhod_hdr + len(body)
    hdr = b"mhod" + struct.pack("<IIIII", mhod_hdr, total_len, 3, 0, 0)
    return hdr + body


def _build_mhod_type2_mhni(
    fmt_id: int,
    ithmb_offset: int,
    img_size: int,
    width: int,
    height: int,
    ithmb_name: str,
) -> bytes:
    fn_mhod = _build_mhod_type3_filename(ithmb_name)
    mhni_hdr_len = 76
    mhni_total = mhni_hdr_len + len(fn_mhod)
    mhni = bytearray(mhni_hdr_len)
    mhni[0:4] = b"mhni"
    struct.pack_into("<I", mhni, 4, mhni_hdr_len)
    struct.pack_into("<I", mhni, 8, mhni_total)
    struct.pack_into("<I", mhni, 12, 1)  # 1 child mhod (type 3)
    struct.pack_into("<I", mhni, 16, fmt_id)
    struct.pack_into("<I", mhni, 20, ithmb_offset)
    struct.pack_into("<I", mhni, 24, img_size)
    struct.pack_into("<hhHH", mhni, 28, 0, 0, height, width)  # vpad, hpad, height, width
    struct.pack_into("<I", mhni, 40, img_size)  # unk40 = img_size on Classic

    mhni_blob = bytes(mhni) + fn_mhod
    mhod_hdr = 24
    mhod_total = mhod_hdr + len(mhni_blob)
    mhod = b"mhod" + struct.pack("<IIIII", mhod_hdr, mhod_total, 2, 0, 0)
    return mhod + mhni_blob


def _build_mhii(
    img_id: int,
    song_dbid: int,
    src_img_size: int,
    thumbs: List[Tuple[int, int, int, int, int, str]],
) -> bytes:
    """
    Build a Classic 6/7G mhii record (152-byte header) containing mhod type 2 children.
    thumbs: list of (fmt_id, ithmb_offset, img_size, width, height, ithmb_name).
    """
    children = [
        _build_mhod_type2_mhni(fmt_id, off, sz, w, h, name)
        for (fmt_id, off, sz, w, h, name) in thumbs
    ]
    children_blob = b"".join(children)
    mhii_hdr_len = 152
    total_len = mhii_hdr_len + len(children_blob)

    hdr = bytearray(mhii_hdr_len)
    hdr[0:4] = b"mhii"
    struct.pack_into("<I", hdr, 4, mhii_hdr_len)
    struct.pack_into("<I", hdr, 8, total_len)
    struct.pack_into("<I", hdr, 12, len(children))
    struct.pack_into("<I", hdr, 16, img_id)
    struct.pack_into("<Q", hdr, 20, song_dbid)
    struct.pack_into("<I", hdr, 48, src_img_size)
    struct.pack_into("<I", hdr, 60, 1)  # ref count = 1
    struct.pack_into("<I", hdr, 76, 0x7FF80000)  # Apple Classic NaN sentinel
    struct.pack_into("<I", hdr, 84, 0x7FF80000)
    return bytes(hdr) + children_blob


def _build_empty_classic_artworkdb() -> bytes:
    """
    Build a fresh, Apple-spec iPod Classic (6/6.5/7G) ArtworkDB from scratch
    for factory-restored iPods that do not yet have iPod_Control/Artwork/ArtworkDB.
    Structure matches real Apple Classic ArtworkDB:
      mhfd (hdr=132, version=6, mhsd_cnt=3, next_id=100)
        mhsd type 1 -> mhli (0 images)
        mhsd type 2 -> mhla (0 albums)
        mhsd type 3 -> mhlf (3 mhif format entries: 1055, 1060, 1061)
    """
    # mhsd type 1: mhli
    mhli = bytearray(92)
    mhli[0:4] = b"mhli"
    struct.pack_into("<II", mhli, 4, 92, 0)
    mhsd1 = bytearray(96)
    mhsd1[0:4] = b"mhsd"
    struct.pack_into("<III", mhsd1, 4, 96, 96 + len(mhli), 1)
    mhsd1.extend(mhli)

    # mhsd type 2: mhla
    mhla = bytearray(92)
    mhla[0:4] = b"mhla"
    struct.pack_into("<II", mhla, 4, 92, 0)
    mhsd2 = bytearray(96)
    mhsd2[0:4] = b"mhsd"
    struct.pack_into("<III", mhsd2, 4, 96, 96 + len(mhla), 2)
    mhsd2.extend(mhla)

    # mhsd type 3: mhlf + mhif entries for CLASSIC_FORMATS
    mhifs = bytearray()
    for fmt_id, _w, _h, _rb, total_sz, _name in CLASSIC_FORMATS:
        mhif = bytearray(124)
        mhif[0:4] = b"mhif"
        struct.pack_into("<IIIII", mhif, 4, 124, 124, 0, fmt_id, total_sz)
        mhifs.extend(mhif)
    mhlf = bytearray(92)
    mhlf[0:4] = b"mhlf"
    struct.pack_into("<II", mhlf, 4, 92, len(CLASSIC_FORMATS))
    mhlf.extend(mhifs)
    mhsd3 = bytearray(96)
    mhsd3[0:4] = b"mhsd"
    struct.pack_into("<III", mhsd3, 4, 96, 96 + len(mhlf), 3)
    mhsd3.extend(mhlf)

    mhfd = bytearray(132)
    mhfd[0:4] = b"mhfd"
    total_len = 132 + len(mhsd1) + len(mhsd2) + len(mhsd3)
    struct.pack_into("<I", mhfd, 4, 132)
    struct.pack_into("<I", mhfd, 8, total_len)
    struct.pack_into("<I", mhfd, 16, 6)   # Classic ArtworkDB version = 6
    struct.pack_into("<I", mhfd, 20, 3)   # 3 mhsd datasets
    struct.pack_into("<I", mhfd, 28, 100) # next_id starts at 100
    struct.pack_into("<I", mhfd, 48, 2)   # standard Classic flag
    mhfd.extend(mhsd1)
    mhfd.extend(mhsd2)
    mhfd.extend(mhsd3)
    return bytes(mhfd)


def append_artworks_to_ipod(
    drive_root: Path,
    firewire_guid: str,
    entries: List[Dict[str, Any]],
) -> Dict[str, Dict[str, int]]:
    """
    Append unique album cover artworks to iPod_Control/Artwork/F1055/F1060/F1061_1.ithmb
    and register them inside ArtworkDB (bootstrapping a fresh ArtworkDB if the iPod was factory-reset).
    Each entry: {"album_key": str, "song_dbid": int, "image_bytes": bytes}.
    Returns: {album_key: {"mhii_link": int, "artwork_size": int}}.
    """
    if not entries:
        return {}

    art_dir = drive_root / "iPod_Control" / "Artwork"
    art_dir.mkdir(parents=True, exist_ok=True)
    art_db_path = art_dir / "ArtworkDB"
    if art_db_path.is_file():
        raw_db = art_db_path.read_bytes()
        if len(raw_db) < 132 or raw_db[:4] != b"mhfd":
            raw_db = _build_empty_classic_artworkdb()
        else:
            backup_artworkdb(art_db_path, firewire_guid)
    else:
        raw_db = _build_empty_classic_artworkdb()

    mhfd_hdr_len = struct.unpack_from("<I", raw_db, 4)[0]
    mhsd_cnt = struct.unpack_from("<I", raw_db, 20)[0]
    next_id = struct.unpack_from("<I", raw_db, 28)[0]

    # Current append offsets for each .ithmb file
    ithmb_offsets: Dict[int, int] = {}
    ithmb_buffers: Dict[int, bytearray] = {}
    for fmt_id, _w, _h, _rb, total_sz, ithmb_name in CLASSIC_FORMATS:
        fpath = art_dir / ithmb_name.lstrip(":")
        cur_sz = fpath.stat().st_size if fpath.is_file() else 0
        # Align offset cleanly to thumbnail block size
        if cur_sz % total_sz != 0:
            pad_needed = total_sz - (cur_sz % total_sz)
            ithmb_buffers[fmt_id] = bytearray(pad_needed)
            cur_sz += pad_needed
        else:
            ithmb_buffers[fmt_id] = bytearray()
        ithmb_offsets[fmt_id] = cur_sz

    new_mhii_chunks: List[bytes] = []
    result_map: Dict[str, Dict[str, int]] = {}

    for item in entries:
        album_key = item["album_key"]
        if album_key in result_map:
            continue
        img_bytes: bytes = item["image_bytes"]
        song_dbid: int = item["song_dbid"]
        if not img_bytes:
            continue

        thumbs_meta: List[Tuple[int, int, int, int, int, str]] = []
        rendered_ok = True
        per_fmt_data: Dict[int, bytes] = {}
        try:
            for fmt_id, w, h, rb, total_sz, ithmb_name in CLASSIC_FORMATS:
                raw_pixels = encode_rgb565_le(img_bytes, w, h, rb)
                if len(raw_pixels) != total_sz:
                    raise ValueError(f"Format {fmt_id} size mismatch: {len(raw_pixels)} != {total_sz}")
                per_fmt_data[fmt_id] = raw_pixels
        except Exception:
            rendered_ok = False

        if not rendered_ok:
            continue

        img_id = next_id
        next_id += 1

        for fmt_id, w, h, _rb, total_sz, ithmb_name in CLASSIC_FORMATS:
            off = ithmb_offsets[fmt_id]
            ithmb_buffers[fmt_id].extend(per_fmt_data[fmt_id])
            ithmb_offsets[fmt_id] = off + total_sz
            thumbs_meta.append((fmt_id, off, total_sz, w, h, ithmb_name))

        new_mhii_chunks.append(_build_mhii(img_id, song_dbid, len(img_bytes), thumbs_meta))
        result_map[album_key] = {"mhii_link": img_id, "artwork_size": len(img_bytes)}

    if not new_mhii_chunks:
        return {}

    # 1. Append rendered RGB565 blocks to .ithmb files first (with fsync)
    for fmt_id, _w, _h, _rb, _total_sz, ithmb_name in CLASSIC_FORMATS:
        buf = ithmb_buffers[fmt_id]
        if not buf:
            continue
        fpath = art_dir / ithmb_name.lstrip(":")
        with open(fpath, "ab") as f:
            f.write(buf)
            f.flush()
            os.fsync(f.fileno())

    # 2. Rebuild ArtworkDB mhfd with appended mhii chunks inside mhsd type 1 (mhli)
    new_mhii_blob = b"".join(new_mhii_chunks)
    pos = mhfd_hdr_len
    rebuilt_mhsds: List[bytes] = []
    for _ in range(mhsd_cnt):
        sh, sl, st = struct.unpack_from("<III", raw_db, pos + 4)
        chunk = bytearray(raw_db[pos:pos + sl])
        if st == 1 and chunk[sh:sh + 4] == b"mhli":
            old_cnt = struct.unpack_from("<I", chunk, sh + 8)[0]
            struct.pack_into("<I", chunk, sh + 8, old_cnt + len(new_mhii_chunks))
            chunk.extend(new_mhii_blob)
            struct.pack_into("<I", chunk, 8, len(chunk))
        rebuilt_mhsds.append(bytes(chunk))
        pos += sl

    new_mhfd = bytearray(raw_db[:mhfd_hdr_len])
    for ds in rebuilt_mhsds:
        new_mhfd.extend(ds)
    struct.pack_into("<I", new_mhfd, 8, len(new_mhfd))
    struct.pack_into("<I", new_mhfd, 28, next_id)

    tmp_art = art_db_path.with_suffix(".tmp")
    with open(tmp_art, "wb") as f:
        f.write(new_mhfd)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_art, art_db_path)

    return result_map
