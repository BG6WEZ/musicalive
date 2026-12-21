import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from bridge.ipod_itunesdb import list_backups, read_itunesdb_tracks

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def resolve_drive_root(mount_spec: str) -> Path:
    """Resolve either a Windows drive letter ('E:') or a POSIX mount path ('/Volumes/IPOD')."""
    s = (mount_spec or "").strip()
    if os.name == "nt" and len(s.rstrip(":\\/")) == 1 and s[0].isalpha():
        return Path(f"{s[0].upper()}:\\")
    return Path(s)

IPOD_MODELS = {
    "1261": "iPod Classic (6th / 6.5 / 7th Gen)",
    "1262": "iPod Nano (3rd Gen)",
    "1263": "iPod Nano (4th Gen)",
    "1265": "iPod Nano (5th Gen)",
    "1266": "iPod Nano (6th Gen)",
    "1209": "iPod Video (5th Gen)",
}

_PS_DISCOVERY = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$pnp = Get-CimInstance Win32_PnPEntity -Filter "PNPDeviceID LIKE '%VID_05AC%' OR Name LIKE '%iPod%' OR Name LIKE '%FiiO%'" -ErrorAction SilentlyContinue | ForEach-Object {
  $errCode = [int]$_.ConfigManagerErrorCode
  [PSCustomObject]@{
    FriendlyName = "$($_.Name)"
    Status = if ($errCode -eq 0) { "OK" } else { "Error" }
    Present = $true
    Problem = if ($errCode -eq 0) { "" } else { "Code $errCode" }
    ProblemDescription = if ($errCode -eq 10) { "设备无法启动 (代码 10 / CM_PROB_FAILED_START)" } elseif ($errCode -ne 0) { "Windows 设备管理器错误代码 $errCode" } else { "" }
    InstanceId = "$($_.PNPDeviceID)"
    Class = "$($_.PNPClass)"
  }
}

$vols = Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter -and $_.DriveLetter -ne 'C' } | ForEach-Object {
  $dl = $_.DriveLetter
  $hasIpod = Test-Path "${dl}:\iPod_Control"
  $hasFiioMarker = (Test-Path "${dl}:\.musicalive-fiio.json") -or ($_.FileSystemLabel -match 'FIIO|X5')
  [PSCustomObject]@{
    DriveLetter = "$dl"
    Label = "$($_.FileSystemLabel)"
    FileSystem = "$($_.FileSystem)"
    DriveType = "$($_.DriveType)"
    SizeBytes = [int64]$_.Size
    FreeBytes = [int64]$_.SizeRemaining
    HasIpodControl = $hasIpod
    HasFiioMarker = $hasFiioMarker
  }
}

[PSCustomObject]@{
  pnp = @($pnp)
  volumes = @($vols)
} | ConvertTo-Json -Depth 4 -Compress
"""


def _parse_sysinfo_guid(drive_root: Path) -> Optional[str]:
    sysinfo = drive_root / "iPod_Control" / "Device" / "SysInfo"
    if sysinfo.is_file():
        try:
            text = sysinfo.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"FirewireGuid:\s*(?:0x)?([0-9a-fA-F]{16})", text)
            if m:
                return m.group(1).upper()
        except OSError:
            pass
    ext = drive_root / "iPod_Control" / "Device" / "SysInfoExtended"
    if ext.is_file():
        try:
            text = ext.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"<key>FireWireGUID</key>\s*<string>([0-9a-fA-F]{16})</string>", text)
            if m:
                return m.group(1).upper()
        except OSError:
            pass
    return None


def _extract_pid_and_guid(instance_id: str) -> tuple[str, str]:
    m_pid = re.search(r"PID_([0-9A-F]{4})", instance_id or "", re.IGNORECASE)
    pid = m_pid.group(1).upper() if m_pid else ""
    m_guid = re.search(r"\\([0-9A-F]{16})(?:&|$)", instance_id or "", re.IGNORECASE)
    guid = m_guid.group(1).upper() if m_guid else ""
    return pid, guid


def _config_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    p = Path(base) / "MusicAlive"
    p.mkdir(parents=True, exist_ok=True)
    return p / "bridge_config.json"


def load_bridge_config() -> Dict[str, Any]:
    f = _config_file()
    cfg: Dict[str, Any] = {"fiio_drives": []}
    if f.is_file():
        try:
            parsed = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                cfg.update(parsed)
        except Exception:
            pass
    if not cfg.get("pair_token"):
        cfg["pair_token"] = secrets.token_hex(12)
        try:
            save_bridge_config(cfg)
        except OSError:
            pass
    return cfg


def save_bridge_config(cfg: Dict[str, Any]) -> None:
    target = _config_file()
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)


def _scan_posix_volumes() -> List[Dict[str, Any]]:
    """Discover removable/external mounts on macOS (/Volumes) and Linux (/media, /run/media, /mnt)."""
    candidates: List[Path] = []
    if sys.platform == "darwin":
        vol_root = Path("/Volumes")
        if vol_root.is_dir():
            for child in vol_root.iterdir():
                if child.is_dir() and not child.is_symlink() and child.name != "Macintosh HD":
                    candidates.append(child)
    else:
        user = os.environ.get("USER") or ""
        search_roots = [Path("/mnt")]
        if user:
            search_roots.extend([Path("/media") / user, Path("/run/media") / user])
        else:
            search_roots.extend([Path("/media"), Path("/run/media")])
        for sr in search_roots:
            if sr.is_dir():
                try:
                    for child in sr.iterdir():
                        if child.is_dir():
                            candidates.append(child)
                except OSError:
                    continue

    volumes: List[Dict[str, Any]] = []
    for mount in candidates:
        try:
            du = shutil.disk_usage(mount)
        except OSError:
            continue
        has_ipod = (mount / "iPod_Control").is_dir()
        has_fiio = (mount / ".musicalive-fiio.json").is_file() or bool(re.search(r"FIIO|X5", mount.name, re.I))
        volumes.append({
            "DriveLetter": str(mount),
            "Label": mount.name,
            "FileSystem": "POSIX",
            "DriveType": "Removable",
            "SizeBytes": du.total,
            "FreeBytes": du.free,
            "HasIpodControl": has_ipod,
            "HasFiioMarker": has_fiio,
        })
    return volumes


def scan_devices() -> Dict[str, Any]:
    """Probe connected USB devices and removable volumes for iPod Classic and FiiO X5 III (Windows/macOS/Linux)."""
    raw = {"pnp": [], "volumes": []}
    if os.name == "nt":
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", _PS_DISCOVERY],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
                creationflags=_NO_WINDOW,
            )
            if res.returncode == 0 and res.stdout.strip():
                parsed = json.loads(res.stdout.strip())
                if isinstance(parsed, dict):
                    raw["pnp"] = parsed.get("pnp") or []
                    raw["volumes"] = parsed.get("volumes") or []
                    if isinstance(raw["pnp"], dict):
                        raw["pnp"] = [raw["pnp"]]
                    if isinstance(raw["volumes"], dict):
                        raw["volumes"] = [raw["volumes"]]
        except Exception:
            pass
    else:
        raw["volumes"] = _scan_posix_volumes()

    cfg = load_bridge_config()
    bound_fiio_drives = set(cfg.get("fiio_drives") or [])
    devices: List[Dict[str, Any]] = []
    removable_candidates: List[Dict[str, Any]] = []

    # 1. Check mounted iPod volumes first
    mounted_ipod_guids = set()
    for v in raw["volumes"]:
        dl = v.get("DriveLetter")
        if not dl:
            continue
        root = resolve_drive_root(dl)
        display_mount = f"{dl}:" if (os.name == "nt" and len(dl) == 1) else str(dl)
        if v.get("HasIpodControl"):
            guid = _parse_sysinfo_guid(root) or ""
            if not guid:
                for p in raw["pnp"]:
                    _, pg = _extract_pid_and_guid(p.get("InstanceId", ""))
                    if pg:
                        guid = pg
                        break
            if guid:
                mounted_ipod_guids.add(guid)
            db_path = root / "iPod_Control" / "iTunes" / "iTunesDB"
            tracks = read_itunesdb_tracks(db_path) if db_path.is_file() else []
            devices.append({
                "id": f"ipod-{guid or dl}",
                "type": "ipod_classic",
                "name": v.get("Label") or "iPod Classic",
                "model": "iPod Classic (6th / 6.5 / 7th Gen)",
                "status": "ready",
                "drive_letter": display_mount,
                "firewire_guid": guid,
                "size_bytes": v.get("SizeBytes", 0),
                "free_bytes": v.get("FreeBytes", 0),
                "track_count": len(tracks),
                "tracks": tracks,
                "sync_format": "ALAC 16-bit / 44.1kHz (Hash58)",
                "backups": list_backups(guid) if guid else [],
                "problem": None,
            })
        elif v.get("HasFiioMarker") or dl in bound_fiio_drives or display_mount in bound_fiio_drives:
            music_dir = root / "Music"
            existing_files = 0
            if music_dir.is_dir():
                for _, _, fns in os.walk(music_dir):
                    existing_files += sum(
                        1 for f in fns if os.path.splitext(f)[1].lower() in {".flac", ".mp3", ".m4a", ".ape", ".wav"}
                    )
            devices.append({
                "id": f"fiio-{dl}",
                "type": "fiio_x5iii",
                "name": v.get("Label") or f"飞傲 X5 III ({display_mount})",
                "model": "FiiO X5 III / TF Card",
                "status": "ready",
                "drive_letter": display_mount,
                "firewire_guid": None,
                "size_bytes": v.get("SizeBytes", 0),
                "free_bytes": v.get("FreeBytes", 0),
                "track_count": existing_files,
                "tracks": [],
                "sync_format": "FLAC 原样 + .lrc + .m3u8",
                "backups": [],
                "problem": None,
            })
        elif v.get("DriveType") in {"Removable", "Fixed"}:
            removable_candidates.append({
                "drive_letter": display_mount,
                "label": v.get("Label") or "可移动磁盘",
                "filesystem": v.get("FileSystem") or "",
                "size_gb": round((v.get("SizeBytes") or 0) / (1024**3), 1),
                "free_gb": round((v.get("FreeBytes") or 0) / (1024**3), 1),
            })

    # 2. Check physically connected iPods that failed to mount (e.g., Code 10!)
    seen_pnp_guids = set(mounted_ipod_guids)
    has_mounted_ipod = any(d["type"] == "ipod_classic" and d["status"] == "ready" for d in devices)
    for p in raw["pnp"]:
        if not p.get("Present"):
            continue
        inst = p.get("InstanceId") or ""
        pid, guid = _extract_pid_and_guid(inst)
        if not pid or (guid and guid in seen_pnp_guids):
            continue
        # Skip healthy composite USB child interfaces (e.g., VID_05AC&PID_1261&MI_00) when an iPod is already mounted
        if p.get("Status") == "OK" and has_mounted_ipod:
            continue
        if guid:
            seen_pnp_guids.add(guid)
        problem = p.get("Problem") or p.get("Status")
        devices.append({
            "id": f"ipod-{guid or pid}",
            "type": "ipod_classic",
            "name": p.get("FriendlyName") or "Apple iPod",
            "model": IPOD_MODELS.get(pid, f"Apple iPod (PID_{pid})"),
            "status": "driver_error" if p.get("Status") == "Error" else "unmounted",
            "drive_letter": None,
            "firewire_guid": guid,
            "size_bytes": 0,
            "free_bytes": 0,
            "track_count": 0,
            "tracks": [],
            "sync_format": "ALAC 16-bit / 44.1kHz (Hash58)",
            "backups": list_backups(guid) if guid else [],
            "problem": {
                "code": str(problem),
                "description": p.get("ProblemDescription") or "设备已连接但尚未分配盘符",
                "instance_id": inst,
                "recovery_steps": [
                    "将 iPod 30-pin 数据线改插主板原生 USB 2.0 接口（避开部分 USB 3.x xHCI 兼容问题）",
                    "长按 iPod 上的 Menu + 中间选择键 6 秒重启，出现苹果 Logo 后重新插入",
                    "如设备管理器仍报代码 10，右键卸载 Apple iPod 后点击「扫描检测硬件改动」或安装 Apple Mobile Device 驱动",
                ],
            },
        })

    return {
        "devices": devices,
        "removable_candidates": removable_candidates,
    }
