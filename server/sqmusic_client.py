import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import httpx


def sanitize_music_url(raw_url: str, _depth: int = 0) -> str:
    """Clean QQ Music share links so SqMusic v3's parser never crashes on ?ADTAG query params."""
    url = raw_url.strip()
    if not url or _depth >= 3:
        return url

    # Extract embedded http(s) URL if user pasted share text like "分享歌单 https://..."
    m = re.search(r"https?://[^\s]+", url)
    if m:
        url = m.group(0)

    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()

    if "y.qq.com" in host:
        # Case 1: https://i2.y.qq.com/n3/other/pages/details/playlist.html?id=8876833836...
        if "playlist.html" in parsed.path or "taoge.html" in parsed.path:
            qs = parse_qs(parsed.query)
            pid = (qs.get("id") or qs.get("tid") or [None])[0]
            if pid and re.fullmatch(r"\d+", pid.strip()):
                return f"https://y.qq.com/n/ryqq_v2/playlist/{pid.strip()}"
        # Case 2: https://y.qq.com/n/ryqq_v2/playlist/8876833836?ADTAG=...
        m_pl = re.search(r"/playlist/(\d+)", parsed.path)
        if m_pl:
            return f"https://y.qq.com/n/ryqq_v2/playlist/{m_pl.group(1)}"
        # Case 3: https://c6.y.qq.com/base/fcgi-bin/u?__=xxx (short share link) -> resolve redirect first
        if "fcgi-bin/u" in parsed.path or host.startswith("c6.y.qq.com"):
            try:
                with httpx.Client(follow_redirects=True, timeout=8.0) as client:
                    resp = client.get(
                        url,
                        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                    )
                    final_url = str(resp.url)
                    if final_url != url:
                        return sanitize_music_url(final_url, _depth + 1)
            except Exception:
                pass
    return url


class SqMusicClient:
    def __init__(self, base_url: str, username: str = "admin", password: str = "admin"):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self._token: Optional[str] = None
        self._token_ts: float = 0.0

    def _login(self) -> str:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.base_url}/api/config/login",
                headers={"Host": "localhost:8099"},
                json={"username": self.username, "password": self.password, "device": "web"},
            )
            resp.raise_for_status()
            body = resp.json()
            data = body.get("data") or {}
            token = (data.get("tokenValue") or data.get("token")) if isinstance(data, dict) else None
            if not token:
                raise RuntimeError(body.get("msg") or "SqMusic 登录失败")
            self._token = token
            self._token_ts = time.time()
            return token

    def _headers(self, force_login: bool = False) -> Dict[str, str]:
        if force_login or not self._token or (time.time() - self._token_ts) > 3600 * 12:
            self._login()
        return {
            "Host": "localhost:8099",
            "Authorization": f"Bearer {self._token}",
            "sqmusic": self._token or "",
        }

    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=45.0) as client:
            resp = client.request(method, url, headers=self._headers(), **kwargs)
            if resp.status_code == 401:
                resp = client.request(method, url, headers=self._headers(force_login=True), **kwargs)
            resp.raise_for_status()
            body = resp.json()
            if isinstance(body, dict) and body.get("code") == 401:
                resp = client.request(method, url, headers=self._headers(force_login=True), **kwargs)
                resp.raise_for_status()
                body = resp.json()
            return body

    def get_version(self) -> Dict[str, Any]:
        try:
            return self._request("GET", "/api/config/version")
        except Exception as exc:
            return {"code": 500, "msg": str(exc), "data": None}

    def get_options(self) -> Dict[str, Any]:
        return self._request("GET", "/api/config/getOption")

    def search_songs(self, keyword: str, plug_name: str = "qqvip", page: int = 1, size: int = 20) -> Dict[str, Any]:
        return self._request(
            "GET",
            "/api/music/searchSong",
            params={
                "keyword": keyword,
                "plugName": plug_name,
                "pageIndex": page,
                "pageSize": size,
            },
        )

    def search_albums(self, keyword: str, plug_name: str = "qqvip", page: int = 1, size: int = 20) -> Dict[str, Any]:
        return self._request(
            "GET",
            "/api/music/searchAlbum",
            params={
                "keyword": keyword,
                "plugName": plug_name,
                "pageIndex": page,
                "pageSize": size,
            },
        )

    def download_song(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/download/downloadSong", json=payload)

    def download_album(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/download/downloadAlbum", json=payload)

    def parse_url(self, raw_url: str, is_audio_book: bool = False, artist: str = "") -> Dict[str, Any]:
        clean_url = sanitize_music_url(raw_url)
        body = self._request(
            "POST",
            "/api/download/downloadParserUrl",
            json={
                "url": clean_url,
                "isAudioBook": is_audio_book,
                "artist": artist,
            },
        )
        return {"cleaned_url": clean_url, "original_url": raw_url, "result": body}

    def confirm_url_download(self, music_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        return self._request("POST", "/api/download/downloadParserUrlResult", json=music_list)

    def list_tasks(self, page: int = 1, size: int = 30, status: str = "") -> Dict[str, Any]:
        payload: Dict[str, Any] = {"pageIndex": page, "pageSize": size}
        if status:
            payload["downloadStatus"] = status
        return self._request("POST", "/api/task/list", json=payload)

    def retry_task(self, task_id: int) -> Dict[str, Any]:
        return self._request("POST", "/api/task/refreshTask", json={"id": task_id})

    def delete_task(self, task_id: int) -> Dict[str, Any]:
        return self._request("POST", "/api/task/del", json={"id": task_id})

    def clear_success_tasks(self) -> Dict[str, Any]:
        return self._request("GET", "/api/task/delSuccessTask")
