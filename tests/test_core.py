"""
Core regression & safety tests for MusicAlive server and hardware bridge primitives.
Run with: python -m unittest tests/test_core.py
"""
import hashlib
import importlib
import io
import os
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image


class MusicAliveCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="musicalive_test_"))
        self.music_dir = self.tmp / "music"
        self.data_dir = self.tmp / "data"
        self.music_dir.mkdir(parents=True)
        self.data_dir.mkdir(parents=True)

        # Album 1: Eason Chan / U87 with a personal note file to test safe deletion
        alb1 = self.music_dir / "Eason Chan" / "U87"
        alb1.mkdir(parents=True)
        (alb1 / "Fu Kua - Eason Chan.flac").write_bytes(b"fLaC" + b"\x00" * 2048)
        (alb1 / "Fu Kua - Eason Chan.lrc").write_text("[00:01.00]Line 1\n[00:04.50]Line 2\n", encoding="utf-8")
        (alb1 / "personal_notes.txt").write_text("DO NOT DELETE", encoding="utf-8")
        Image.new("RGB", (640, 640), color=(31, 78, 121)).save(alb1 / "cover.jpg", format="JPEG")

        # Album 2: Same song title & artist in a DIFFERENT album (Live) — must NOT be flagged as duplicate
        alb2 = self.music_dir / "Eason Chan" / "DUO Live"
        alb2.mkdir(parents=True)
        (alb2 / "Fu Kua - Eason Chan.flac").write_bytes(b"fLaC" + b"\x00" * 1024)

        # Album 3: True duplicate inside same album (FLAC + MP3)
        alb3 = self.music_dir / "Jay Chou" / "Fantasy"
        alb3.mkdir(parents=True)
        (alb3 / "Qing Tian - Jay Chou.flac").write_bytes(b"fLaC" + b"\x00" * 4096)
        (alb3 / "Qing Tian - Jay Chou.mp3").write_bytes(b"ID3\x03\x00" + b"\x00" * 512)

        os.environ["MUSIC_ROOT"] = str(self.music_dir)
        os.environ["DATA_DIR"] = str(self.data_dir)
        os.environ["ENABLE_ACQUIRE"] = "false"
        os.environ["ENABLE_SUBSONIC"] = "true"
        os.environ["SUBSONIC_USER"] = "admin"
        os.environ["SUBSONIC_PASSWORD"] = "testpass"
        os.environ["API_TOKEN"] = ""

        import server.main as srv_main

        importlib.reload(srv_main)
        self.srv_main = srv_main
        self.srv_main.library.scan()

        from fastapi.testclient import TestClient

        self.client = TestClient(self.srv_main.app)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_safe_delete_preserves_user_files(self) -> None:
        tracks = self.srv_main.library.get_tracks(album="U87")
        self.assertEqual(len(tracks), 1)
        tid = tracks[0]["id"]

        res = self.client.post("/api/library/tracks/delete", json={"track_ids": [tid]})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["deleted_count"], 1)

        # Audio and .lrc deleted, but user's personal_notes.txt and cover.jpg MUST remain intact
        alb1 = self.music_dir / "Eason Chan" / "U87"
        self.assertFalse((alb1 / "Fu Kua - Eason Chan.flac").exists())
        self.assertFalse((alb1 / "Fu Kua - Eason Chan.lrc").exists())
        self.assertTrue((alb1 / "personal_notes.txt").is_file())
        self.assertTrue((alb1 / "cover.jpg").is_file())

    def test_dedup_scoped_to_same_album(self) -> None:
        res = self.client.get("/api/dedup/scan").json()
        # Only Jay Chou / Fantasy (FLAC + MP3) should be flagged; Eason U87 vs DUO Live must NOT be flagged
        self.assertEqual(res["group_count"], 1)
        self.assertEqual(res["duplicate_groups"][0]["artist"], "Jay Chou")

    def test_stream_inline_and_range(self) -> None:
        tid = self.srv_main.library.get_tracks(album="U87")[0]["id"]
        r = self.client.get(f"/api/stream/{tid}")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("attachment", r.headers.get("content-disposition", "").lower())

        r_range = self.client.get(f"/api/stream/{tid}", headers={"Range": "bytes=0-15"})
        self.assertEqual(r_range.status_code, 206)
        self.assertEqual(len(r_range.content), 16)

    def test_opensubsonic_endpoints_and_directory(self) -> None:
        salt = "salt42"
        token = hashlib.md5(("testpass" + salt).encode("utf-8")).hexdigest()
        auth = {"u": "admin", "t": token, "s": salt, "v": "1.16.1", "c": "UnitTest"}

        # XML ping
        r_xml = self.client.get("/rest/ping.view", params=auth)
        self.assertEqual(r_xml.status_code, 200)
        root = ET.fromstring(r_xml.content)
        self.assertEqual(root.attrib["status"], "ok")

        # getArtists -> getMusicDirectory (artist -> album -> songs)
        artists = self.client.get("/rest/getArtists.view", params={**auth, "f": "json"}).json()["subsonic-response"]["artists"]["index"]
        artist_id = artists[0]["artist"][0]["id"]
        dir_art = self.client.get("/rest/getMusicDirectory.view", params={**auth, "id": artist_id, "f": "json"}).json()["subsonic-response"]["directory"]
        self.assertTrue(len(dir_art["child"]) >= 1)

        # getOpenSubsonicExtensions XML structure
        r_ext_xml = self.client.get("/rest/getOpenSubsonicExtensions.view", params={**auth, "f": "xml"})
        self.assertEqual(r_ext_xml.status_code, 200)
        self.assertIn(b"<openSubsonicExtension ", r_ext_xml.content)
        self.assertIn(b"<version>1</version>", r_ext_xml.content)

        # startScan (async non-blocking)
        scan_res = self.client.get("/rest/startScan.view", params={**auth, "f": "json"}).json()["subsonic-response"]["scanStatus"]
        self.assertEqual(scan_res["count"], 4)

    def test_ipod_hash58_roundtrip(self) -> None:
        from bridge.ipod_hash58 import sign_itunesdb, verify_hash58

        guid = "000A27001A2B3C4D"
        dummy_db = bytearray(b"mhbd" + b"\x00" * 256)
        signed = sign_itunesdb(bytes(dummy_db), guid)
        self.assertTrue(verify_hash58(signed, guid))
        self.assertFalse(verify_hash58(signed, "FFFFFFFFFFFFFFFF"))

    def test_bridge_lan_url_filter_and_write_guard(self) -> None:
        from fastapi.testclient import TestClient
        from bridge.main import _is_local_or_lan_url, app as bridge_app

        self.assertTrue(_is_local_or_lan_url("http://127.0.0.1:8090"))
        self.assertTrue(_is_local_or_lan_url("http://192.168.14.120:8090"))
        self.assertTrue(_is_local_or_lan_url("http://nas.local:8090"))
        self.assertFalse(_is_local_or_lan_url("https://evil.example.com/payload"))
        self.assertFalse(_is_local_or_lan_url("file:///C:/Windows/System32"))

        bc = TestClient(bridge_app)
        # Missing Origin or public Origin -> 403
        self.assertEqual(bc.post("/devices/bind-fiio", json={"drive_letter": "E"}).status_code, 403)
        self.assertEqual(
            bc.post(
                "/devices/bind-fiio",
                json={"drive_letter": "E"},
                headers={"Origin": "https://evil.example.com"},
            ).status_code,
            403,
        )
        # Forged LAN Origin without or with wrong X-Bridge-Token -> 401
        self.assertEqual(
            bc.post(
                "/devices/bind-fiio",
                json={"drive_letter": "E"},
                headers={"Origin": "http://192.168.1.50:8090"},
            ).status_code,
            401,
        )
        self.assertEqual(
            bc.post(
                "/devices/bind-fiio",
                json={"drive_letter": "E"},
                headers={"Origin": "http://192.168.1.50:8090", "X-Bridge-Token": "wrong-token"},
            ).status_code,
            401,
        )
        # Valid LAN Origin + valid X-Bridge-Token passes auth (drive C -> 400 validation, not 401/403)
        from bridge.device_watcher import load_bridge_config

        valid_token = load_bridge_config()["pair_token"]
        self.assertEqual(
            bc.post(
                "/devices/bind-fiio",
                json={"drive_letter": "C"},
                headers={"Origin": "http://192.168.1.50:8090", "X-Bridge-Token": valid_token},
            ).status_code,
            400,
        )

    def test_lan_share_webdav_and_upload(self) -> None:
        # Disabled by default -> 403
        self.assertEqual(self.client.request("PROPFIND", "/webdav/").status_code, 403)

        # Toggle ON
        st = self.client.post("/api/share/toggle", json={"enabled": True, "read_only": False})
        self.assertEqual(st.status_code, 200)
        info = st.json()
        self.assertTrue(info["enabled"])
        self.assertIn("/webdav/", info["webdav_url"])
        self.assertIn("DavWWWRoot\\webdav", info["windows_unc"])

        # OPTIONS & PROPFIND
        opt = self.client.options("/webdav/")
        self.assertEqual(opt.status_code, 200)
        self.assertEqual(opt.headers.get("ms-author-via"), "DAV")

        pf = self.client.request("PROPFIND", "/webdav/", headers={"Depth": "1"})
        self.assertEqual(pf.status_code, 207)
        self.assertIn(b"Eason%20Chan", pf.content)

        # MKCOL + LOCK + PUT + GET + DELETE
        self.assertEqual(self.client.request("MKCOL", "/webdav/NewFolder").status_code, 201)
        lk = self.client.request("LOCK", "/webdav/NewFolder/test.flac")
        self.assertEqual(lk.status_code, 200)
        self.assertIn("opaquelocktoken:", lk.headers.get("lock-token", ""))

        payload = b"fLaC" + b"\x01" * 128
        self.assertEqual(self.client.put("/webdav/NewFolder/test.flac", content=payload).status_code, 201)
        got = self.client.get("/webdav/NewFolder/test.flac")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.content, payload)

        # Browser upload endpoint
        up = self.client.put("/api/share/upload?rel_path=NewFolder/direct.flac", content=payload)
        self.assertEqual(up.status_code, 200)
        self.assertEqual(up.json()["size_bytes"], len(payload))

        # Open script (.bat)
        bat = self.client.get("/api/share/open-script")
        self.assertEqual(bat.status_code, 200)
        self.assertIn(b"explorer.exe", bat.content)

        # Read-only mode blocks writes
        self.assertEqual(self.client.post("/api/share/toggle", json={"enabled": True, "read_only": True}).status_code, 200)
        self.assertEqual(self.client.put("/webdav/NewFolder/blocked.flac", content=b"123").status_code, 403)
        self.assertEqual(self.client.put("/api/share/upload?rel_path=NewFolder/blocked.flac", content=b"123").status_code, 403)

        # Turn off -> 403 again
        self.assertEqual(self.client.post("/api/share/toggle", json={"enabled": False}).status_code, 200)
        self.assertEqual(self.client.request("PROPFIND", "/webdav/").status_code, 403)

    def test_dlna_device_and_soap_browse(self) -> None:
        # Ensure DLNA is enabled
        st = self.client.post("/api/dlna/toggle", json={"enabled": True})
        self.assertEqual(st.status_code, 200)
        self.assertTrue(st.json()["enabled"])

        # device.xml & cds.xml
        dev = self.client.get("/dlna/device.xml")
        self.assertEqual(dev.status_code, 200)
        self.assertIn(b"MediaServer:1", dev.content)
        self.assertIn(b"MusicAlive", dev.content)

        # SOAP Browse root ("0")
        soap_root = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
            '<s:Body><u:Browse xmlns:u="urn:schemas-upnp-org:service:ContentDirectory:1">'
            '<ObjectID>0</ObjectID><BrowseFlag>BrowseDirectChildren</BrowseFlag>'
            '<Filter>*</Filter><StartingIndex>0</StartingIndex><RequestedCount>10</RequestedCount>'
            '<SortCriteria></SortCriteria></u:Browse></s:Body></s:Envelope>'
        )
        r_root = self.client.post(
            "/dlna/control/cds",
            content=soap_root,
            headers={"SOAPACTION": '"urn:schemas-upnp-org:service:ContentDirectory:1#Browse"'},
        )
        self.assertEqual(r_root.status_code, 200)
        self.assertIn(b"BrowseResponse", r_root.content)
        self.assertIn(b"<NumberReturned>5</NumberReturned>", r_root.content)

        # SOAP Browse "all" tracks
        soap_all = soap_root.replace("<ObjectID>0</ObjectID>", "<ObjectID>all</ObjectID>")
        r_all = self.client.post(
            "/dlna/control/cds",
            content=soap_all,
            headers={"SOAPACTION": '"urn:schemas-upnp-org:service:ContentDirectory:1#Browse"'},
        )
        self.assertEqual(r_all.status_code, 200)
        self.assertIn(b"/dlna/stream/", r_all.content)
        self.assertIn(b".flac", r_all.content)
        self.assertIn(b"audio/flac", r_all.content)

        # ConnectionManager GetProtocolInfo
        r_cms = self.client.post("/dlna/control/cms")
        self.assertEqual(r_cms.status_code, 200)
        self.assertIn(b"audio/flac", r_cms.content)

        # Disable DLNA cleanly
        self.assertEqual(self.client.post("/api/dlna/toggle", json={"enabled": False}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
