"""
MusicAlive Desktop Device Bridge — System Tray Application.
Hosts the local FastAPI/WebSocket bridge on 127.0.0.1:19527 in a background thread
and provides a system tray icon with live device status, web launch, Windows
startup toggle, and clean exit.
"""
import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

import uvicorn
from PIL import Image, ImageDraw

from bridge.device_watcher import load_bridge_config, scan_devices
from bridge.main import app as bridge_app, _last_snapshot

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 19527
AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "MusicAliveBridge"


def _is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex((host, port)) == 0


def _create_tray_icon_image(connected: bool = False) -> Image.Image:
    """Render a crisp 64x64 Archival Jacket vinyl disc icon for the system tray."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer vinyl body (Steel Blue #1F4E79)
    draw.ellipse((4, 4, 60, 60), fill=(31, 78, 121, 255), outline=(22, 56, 89, 255), width=2)
    # Subtle groove ring
    draw.ellipse((12, 12, 52, 52), outline=(66, 114, 158, 180), width=1)
    # Center label (Warm archival paper #F3F2EE)
    draw.ellipse((22, 22, 42, 42), fill=(243, 242, 238, 255))
    # Spindle hole
    draw.ellipse((29, 29, 35, 35), fill=(31, 78, 121, 255))

    # Green status dot at bottom-right when a portable player is connected
    if connected:
        draw.ellipse((44, 44, 60, 60), fill=(243, 242, 238, 255))
        draw.ellipse((47, 47, 57, 57), fill=(34, 139, 87, 255))
    return img


def _autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    script = Path(__file__).resolve()
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pythonw) if pythonw.is_file() else sys.executable
    return f'"{exe}" "{script}"'


def is_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return bool(val)
    except OSError:
        return False


def set_autostart_enabled(enabled: bool) -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, _autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def _resolve_web_url() -> str:
    env_url = os.environ.get("MUSICALIVE_WEB_URL", "").strip()
    if env_url:
        return env_url
    cfg = load_bridge_config()
    saved = (cfg.get("web_url") or "").strip()
    if saved:
        return saved
    return "http://127.0.0.1:8090"


class BridgeServerThread(threading.Thread):
    def __init__(self, host: str = BRIDGE_HOST, port: int = BRIDGE_PORT):
        super().__init__(daemon=True)
        self.config = uvicorn.Config(
            app=bridge_app,
            host=host,
            port=port,
            log_level="warning",
            access_log=False,
            log_config=None,
        )
        self.server = uvicorn.Server(self.config)
        # Prevent uvicorn from installing signal handlers inside a worker thread
        self.server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    def run(self) -> None:
        self.server.run()

    def stop(self) -> None:
        self.server.should_exit = True


def _run_tray(server_thread: BridgeServerThread) -> None:
    import pystray

    stop_event = threading.Event()

    def _status_text(_item: object) -> str:
        devs = _last_snapshot.get("devices") or []
        if not devs:
            return "状态：已就绪（等待接入 iPod / 飞傲）"
        names = "、".join(d.get("name", "便携设备") for d in devs[:2])
        return f"状态：已连接 {len(devs)} 台（{names}）"

    def _on_open_web(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        webbrowser.open(_resolve_web_url())

    def _on_copy_token(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        token = (os.environ.get("BRIDGE_PAIR_TOKEN") or load_bridge_config().get("pair_token") or "").strip()
        if not token:
            return
        copied = False
        try:
            if os.name == "nt":
                res = subprocess.run(
                    ["clip"],
                    input=token,
                    text=True,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                copied = res.returncode == 0
            elif sys.platform == "darwin":
                res = subprocess.run(["pbcopy"], input=token, text=True, check=False)
                copied = res.returncode == 0
            else:
                import shutil

                for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
                    if shutil.which(cmd[0]):
                        res = subprocess.run(cmd, input=token, text=True, check=False)
                        copied = res.returncode == 0
                        break
            if copied:
                icon.notify(f"已复制配对令牌：{token[:6]}…（粘贴到网页弹窗即可）", "MusicAlive 同步助手")
            else:
                icon.notify(f"请从 ~/MusicAlive/bridge_config.json 查看 pair_token（前缀 {token[:6]}…）", "MusicAlive 同步助手")
        except Exception:
            pass

    def _on_rescan(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        threading.Thread(target=scan_devices, daemon=True).start()

    def _on_toggle_autostart(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        set_autostart_enabled(not is_autostart_enabled())
        icon.update_menu()

    def _on_quit(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        stop_event.set()
        server_thread.stop()
        icon.stop()

    menu_items = [
        pystray.MenuItem("MusicAlive 便携设备同步助手", None, enabled=False),
        pystray.MenuItem(_status_text, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("打开 MusicAlive 工作台", _on_open_web, default=True),
        pystray.MenuItem("复制配对令牌", _on_copy_token),
        pystray.MenuItem("重新扫描 USB 设备", _on_rescan),
    ]
    if os.name == "nt":
        menu_items.append(
            pystray.MenuItem(
                "开机自动启动",
                _on_toggle_autostart,
                checked=lambda _item: is_autostart_enabled(),
            )
        )
    menu_items.extend([
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出", _on_quit),
    ])

    icon = pystray.Icon(
        name="MusicAliveBridge",
        icon=_create_tray_icon_image(False),
        title=f"MusicAlive 同步助手 ({BRIDGE_HOST}:{BRIDGE_PORT})",
        menu=pystray.Menu(*menu_items),
    )

    def _icon_refresh_loop() -> None:
        last_connected: Optional[bool] = None
        while not stop_event.is_set():
            devs = _last_snapshot.get("devices") or []
            connected = any(d.get("status") == "ready" for d in devs)
            if connected != last_connected:
                last_connected = connected
                try:
                    icon.icon = _create_tray_icon_image(connected)
                    icon.update_menu()
                except Exception:
                    pass
            stop_event.wait(3.0)

    threading.Thread(target=_icon_refresh_loop, daemon=True).start()
    icon.run()


def _ensure_stdio() -> None:
    """In PyInstaller --windowed builds on Windows, sys.stdout/stderr are None."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        log_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MusicAlive"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            sys.stderr = open(log_dir / "bridge.log", "a", encoding="utf-8")
        except OSError:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main() -> None:
    _ensure_stdio()
    parser = argparse.ArgumentParser(description="MusicAlive Local Device Sync Bridge")
    parser.add_argument("--headless", action="store_true", help="Run without system tray icon")
    parser.add_argument("--port", type=int, default=BRIDGE_PORT, help="Local listen port (default: 19527)")
    args = parser.parse_args()

    if _is_port_in_use(BRIDGE_HOST, args.port):
        # Already running — avoid duplicate tray instance
        sys.exit(0)

    server_thread = BridgeServerThread(host=BRIDGE_HOST, port=args.port)
    server_thread.start()

    if args.headless:
        try:
            while server_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server_thread.stop()
        return

    try:
        _run_tray(server_thread)
    except Exception:
        # Fallback to headless wait if desktop tray is unavailable
        try:
            while server_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server_thread.stop()


if __name__ == "__main__":
    main()
