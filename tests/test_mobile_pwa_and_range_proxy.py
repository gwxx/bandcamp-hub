import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient


class TestMobilePwaAndRangeProxy(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_mobile_pwa.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        tracks_json = json.dumps([
            {
                "track_num": 1,
                "title": "Submersion",
                "duration": 288,
                "stream_url": "https://stream.mock/t1.mp3",
                "entity_id": "101",
            }
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES (1, 'https://bc.test/album/1', 'On Board 10', 'Luigi Tozzi', '2026-W52', 0, 0, 'https://stream.mock/t1.mp3', ?, '2026-12-21', '2026-12-21');""",
                (tracks_json,),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def _mock_httpx_stream(self, payload: bytes, status_code: int = 200, headers: dict | None = None, resolver=None):
        class FakeStreamResp:
            def __init__(self, code, data, hdrs):
                self.status_code = code
                self._data = data
                self.headers = hdrs or {}

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def aiter_bytes(self, chunk_size=65536):
                if self._data:
                    yield self._data

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            def stream(self, method, url):
                if resolver:
                    code, data, hdrs = resolver(url)
                    return FakeStreamResp(code, data, hdrs)
                return FakeStreamResp(status_code, payload, headers)

        return FakeAsyncClient

    def test_stream_proxy_without_range_returns_200_full_bytes(self):
        audio = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        with patch("app.routers.api.httpx.AsyncClient", self._mock_httpx_stream(audio)):
            resp = self.client.get("/api/releases/1/stream-proxy?track_index=0")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, audio)
        self.assertEqual(resp.headers.get("accept-ranges"), "bytes")
        self.assertEqual(resp.headers.get("content-length"), str(len(audio)))

    def test_stream_proxy_closed_and_open_ranges_return_206(self):
        audio = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        with patch("app.routers.api.httpx.AsyncClient", self._mock_httpx_stream(audio)):
            r1 = self.client.get("/api/releases/1/stream-proxy?track_index=0", headers={"Range": "bytes=0-9"})
            r2 = self.client.get("/api/releases/1/stream-proxy?track_index=0", headers={"Range": "bytes=20-"})
            r3 = self.client.get("/api/releases/1/stream-proxy?track_index=0", headers={"Range": "bytes=10-999"})

        self.assertEqual(r1.status_code, 206)
        self.assertEqual(r1.content, b"ABCDEFGHIJ")
        self.assertEqual(r1.headers.get("content-range"), "bytes 0-9/26")
        self.assertEqual(r1.headers.get("content-length"), "10")
        self.assertEqual(r1.headers.get("accept-ranges"), "bytes")

        self.assertEqual(r2.status_code, 206)
        self.assertEqual(r2.content, b"UVWXYZ")
        self.assertEqual(r2.headers.get("content-range"), "bytes 20-25/26")
        self.assertEqual(r2.headers.get("content-length"), "6")

        self.assertEqual(r3.status_code, 206)
        self.assertEqual(r3.content, b"KLMNOPQRSTUVWXYZ")
        self.assertEqual(r3.headers.get("content-range"), "bytes 10-25/26")
        self.assertEqual(r3.headers.get("content-length"), "16")

    def test_stream_proxy_invalid_range_returns_416(self):
        audio = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        with patch("app.routers.api.httpx.AsyncClient", self._mock_httpx_stream(audio)):
            for bad in ("bytes=100-200", "bytes=10-5", "bytes=abc-def", "items=0-5"):
                resp = self.client.get("/api/releases/1/stream-proxy?track_index=0", headers={"Range": bad})
                self.assertEqual(resp.status_code, 416, f"Expected 416 for Range: {bad}")
                self.assertEqual(resp.headers.get("content-range"), "bytes */26")

    def test_stream_proxy_403_refresh_and_range_returns_206(self):
        audio = b"0123456789ABCDEF"
        calls = []

        def resolver(url):
            calls.append(url)
            if "fresh" in url:
                return 200, audio, {}
            return 403, b"", {}

        refreshed = {
            "stream_url": "https://stream.mock/fresh-t1.mp3",
            "tracks": [{"track_num": 1, "title": "Submersion", "stream_url": "https://stream.mock/fresh-t1.mp3"}],
        }
        with patch("app.routers.api.httpx.AsyncClient", self._mock_httpx_stream(b"", resolver=resolver)), patch(
            "app.routers.api._refresh_release_stream_preserving_cache",
            new=AsyncMock(return_value=refreshed),
        ):
            resp = self.client.get("/api/releases/1/stream-proxy?track_index=0", headers={"Range": "bytes=4-7"})

        self.assertEqual(resp.status_code, 206)
        self.assertEqual(resp.content, b"4567")
        self.assertEqual(resp.headers.get("content-range"), "bytes 4-7/16")
        self.assertEqual(len(calls), 2)

    def test_stream_proxy_429_preserves_retry_after_with_range(self):
        with patch(
            "app.routers.api.httpx.AsyncClient",
            self._mock_httpx_stream(b"", status_code=429, headers={"Retry-After": "12"}),
        ):
            resp = self.client.get("/api/releases/1/stream-proxy?track_index=0", headers={"Range": "bytes=0-10"})
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.headers.get("retry-after"), "12")

    def test_mobile_route_manifest_sw_and_desktop_link(self):
        from app.config import APP_VERSION

        m_resp = self.client.get("/m")
        self.assertEqual(m_resp.status_code, 200)
        self.assertIn("text/html", m_resp.headers.get("content-type", ""))
        self.assertIn("/m/manifest.webmanifest", m_resp.text)
        self.assertIn("/static/mobile.js", m_resp.text)
        self.assertIn(f"v{APP_VERSION}", m_resp.text)
        self.assertIn("Weekly", m_resp.text)
        self.assertIn("Playlists", m_resp.text)

        js_resp = self.client.get("/static/mobile.js")
        self.assertEqual(js_resp.status_code, 200)
        self.assertIn("/m/sw.js", js_resp.text)

        man_resp = self.client.get("/m/manifest.webmanifest")
        self.assertEqual(man_resp.status_code, 200)
        self.assertIn("manifest+json", man_resp.headers.get("content-type", ""))
        manifest = man_resp.json()
        self.assertEqual(manifest["start_url"], "/m")
        self.assertEqual(manifest["scope"], "/m")
        self.assertEqual(manifest["display"], "standalone")
        self.assertTrue(manifest.get("icons"))

        sw_resp = self.client.get("/m/sw.js")
        self.assertEqual(sw_resp.status_code, 200)
        self.assertIn("javascript", sw_resp.headers.get("content-type", ""))
        self.assertEqual(sw_resp.headers.get("service-worker-allowed"), "/m")
        self.assertIn("/api/", sw_resp.text)
        self.assertIn("url.origin !== self.location.origin", sw_resp.text)

        root_resp = self.client.get("/")
        self.assertEqual(root_resp.status_code, 200)
        self.assertIn('href="/m"', root_resp.text)
        self.assertNotIn("location.href = '/m'", root_resp.text)

    def test_root_redirects_phone_user_agents_to_mobile_with_desktop_escape_hatch(self):
        phone_uas = [
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/126.0.0.0 Mobile Safari/537.36",
        ]
        for ua in phone_uas:
            r = self.client.get("/", headers={"User-Agent": ua}, follow_redirects=False)
            self.assertEqual(r.status_code, 302, f"Expected 302 for UA: {ua}")
            self.assertEqual(r.headers.get("location"), "/m")
            self.assertEqual(r.headers.get("vary"), "User-Agent")

            r_escape = self.client.get("/?desktop=1", headers={"User-Agent": ua}, follow_redirects=False)
            self.assertEqual(r_escape.status_code, 200, f"Expected 200 for ?desktop=1 UA: {ua}")
            self.assertEqual(r_escape.headers.get("vary"), "User-Agent")

        desktop_uas = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
            "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1",
            "mozilla/5.0 (ipad; cpu os 17_0 like mac os x) mobile/15e148 safari/604.1",
        ]
        for ua in desktop_uas:
            r = self.client.get("/", headers={"User-Agent": ua}, follow_redirects=False)
            self.assertEqual(r.status_code, 200, f"Expected 200 for non-phone UA: {ua}")
            self.assertEqual(r.headers.get("vary"), "User-Agent")


if __name__ == "__main__":
    unittest.main()
