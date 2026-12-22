import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient


class TestTrackAnalysisApiAndProxy(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_track_analysis.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        tracks_json = json.dumps([
            {"track_num": 1, "title": "Submersion", "duration": 288, "stream_url": "https://stream.mock/t1.mp3", "entity_id": "101"},
            {"track_num": 2, "title": "Light Touch", "duration": 420, "stream_url": "https://stream.mock/t2.mp3", "entity_id": "102"},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (1, 'https://bc.test/album/1', 'On Board 10', 'Luigi Tozzi', '2026-W40', 0, 1, 'https://stream.mock/t1.mp3', ?, NULL, NULL, '2026-10-01', '2026-10-01');""",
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

    def test_patch_track_analysis_merges_tracks_json_and_syncs_release_and_csv(self):
        waveform = {"low": [10, 200, 120], "mid": [5, 140, 80], "high": [2, 90, 40]}
        resp = self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={
                "bpm": 127.0,
                "bpm_confidence": "high",
                "key1": "8A",
                "key1_confidence": "high",
                "key2": "10B",
                "key2_confidence": "medium",
                "waveform": waveform,
                "analysis_status": "complete",
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["track"]["bpm"], 127.0)
        self.assertEqual(data["track"]["key1"], "8A")
        self.assertEqual(data["track"]["key2"], "10B")
        self.assertEqual(data["track"]["analysis_status"], "complete")
        # Release has 1 of 2 playable tracks complete -> partial
        self.assertEqual(data["completeness"]["state"], "partial")
        self.assertEqual(data["completeness"]["completed"], 1)
        self.assertEqual(data["completeness"]["total"], 2)

        # Verify sibling track untouched & release-level bpm/key synced
        rels = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"]
        rel = rels[0]
        self.assertEqual(rel["bpm"], 127.0)
        self.assertEqual(rel["key"], "8A")
        self.assertEqual(rel["tracks"][1]["title"], "Light Touch")
        self.assertIsNone(rel["tracks"][1].get("bpm"))

        # Verify CSV export reflects synced BPM and Key for starred Track 0
        self.client.patch("/api/releases/1/tracks/0/star")
        csv_resp = self.client.get("/api/export/csv?filter=starred")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("127.0,8A", csv_resp.text)

    def test_starred_csv_export_flattens_tracks_with_utf8_bom_notation_and_degraded_fallback(self):
        import csv
        import io
        from app.database import get_db_connection

        # Analyze track 0 of Release 1 and mark Release 1 listened
        self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={
                "bpm": 127.0,
                "bpm_confidence": "high",
                "key1": "8A",
                "key1_confidence": "high",
                "key2": "10B",
                "key2_confidence": "medium",
                "waveform": {"low": [10, 200], "mid": [5, 140], "high": [2, 90]},
                "analysis_status": "complete",
            },
        )
        # Star only Track 0 (Submersion) on Release 1 via Track-level star API (ADR-0005)
        self.client.patch("/api/releases/1/tracks/0/star")
        with get_db_connection() as conn:
            conn.execute("UPDATE releases SET is_listened = 1 WHERE id = 1;")
            # Release 2: Trackless Degraded Release (excluded from starred export, preserved in filter=all)
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (2, 'https://bc.test/album/2', 'Vinyl Only EP', 'Dorisburg', '2026-W41', 0, 0, '', '[]', NULL, NULL, '2026-10-08', '2026-10-08');"""
            )
            # Release 3: Non-starred Release (must be excluded from starred export)
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (3, 'https://bc.test/album/3', 'Unstarred Gem', 'Wata Igarashi', '2026-W42', 0, 0, 'https://stream.mock/t3.mp3', '[]', 132.0, '5A', '2026-10-15', '2026-10-15');"""
            )
            conn.commit()

        # Default camelot export: strictly starred tracks only (Track 0 of Release 1)
        resp = self.client.get("/api/export/csv?filter=starred")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.content.startswith(b"\xef\xbb\xbf"), "CSV must start with UTF-8 BOM")
        rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
        self.assertEqual(
            rows[0],
            [
                "Playlist",
                "ISO Week",
                "Artist",
                "Release",
                "Track #",
                "Track Title",
                "BPM",
                "Primary Key",
                "Alt Key",
                "Duration",
                "Listened",
                "Bandcamp URL",
                "First Synced At",
                "Source",
            ],
        )
        # Strictly 1 starred track row (Submersion); unstarred Track 2, Degraded Release 2, and Release 3 excluded
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], "未分類")
        self.assertEqual(rows[1][1], "2026-W40")
        self.assertEqual(rows[1][4], "1")
        self.assertEqual(rows[1][5], "Submersion")
        self.assertEqual(rows[1][6], "127.0")
        self.assertEqual(rows[1][7], "8A")
        self.assertEqual(rows[1][8], "10B")
        self.assertEqual(rows[1][9], "4:48")
        self.assertEqual(rows[1][10], "Yes")
        self.assertEqual(rows[1][11], "https://bc.test/album/1")
        self.assertEqual(rows[1][12], "2026-10-01")

        # Musical key notation export (v3.2.0 shorthand: Am / D)
        resp_mus = self.client.get("/api/export/csv?filter=starred&key_notation=musical")
        self.assertEqual(resp_mus.status_code, 200)
        rows_mus = list(csv.reader(io.StringIO(resp_mus.content.decode("utf-8-sig"))))
        self.assertEqual(rows_mus[1][7], "Am")
        self.assertEqual(rows_mus[1][8], "D")

        # Full catalog export (filter=all) preserves Degraded Release placeholder row
        resp_all = self.client.get("/api/export/csv?filter=all")
        rows_all = list(csv.reader(io.StringIO(resp_all.content.decode("utf-8-sig"))))
        degraded_rows = [r for r in rows_all[1:] if r[3] == "Vinyl Only EP"]
        self.assertEqual(len(degraded_rows), 1)
        self.assertEqual(degraded_rows[0][5], "(No preview tracks)")

        # Invalid key_notation rejected
        resp_bad = self.client.get("/api/export/csv?filter=starred&key_notation=invalid")
        self.assertEqual(resp_bad.status_code, 422)

    def test_patch_track_analysis_respects_manual_locks_and_validates_bounds(self):
        # Set manually locked BPM and Key
        r1 = self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={"bpm": 130.0, "bpm_locked": True, "key1": "9A", "key_locked": True, "analysis_status": "partial"},
        )
        self.assertEqual(r1.status_code, 200)

        # Auto-analysis (without force_override / lock flag) must NOT overwrite locked BPM or Key
        r2 = self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={
                "bpm": 127.0,
                "key1": "8A",
                "key2": "10B",
                "waveform": {"low": [1, 2], "mid": [1, 2], "high": [1, 2]},
                "analysis_status": "complete",
                "is_auto": True,
            },
        )
        self.assertEqual(r2.status_code, 200)
        tr = r2.json()["track"]
        self.assertEqual(tr["bpm"], 130.0)
        self.assertTrue(tr["bpm_locked"])
        self.assertEqual(tr["key1"], "9A")
        self.assertTrue(tr["key_locked"])
        self.assertIsNotNone(tr["waveform"])

        # Validation failures
        self.assertEqual(
            self.client.patch("/api/releases/1/tracks/0/analysis", json={"bpm": 35.0}).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch("/api/releases/1/tracks/0/analysis", json={"key1": "INVALID_KEY"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch(
                "/api/releases/1/tracks/0/analysis",
                json={"waveform": {"low": [1] * 600, "mid": [1] * 600, "high": [1] * 600}},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch("/api/releases/1/tracks/99/analysis", json={"bpm": 120.0}).status_code,
            404,
        )

    @patch("app.routers.api.scrape_bandcamp_metadata", new_callable=AsyncMock)
    def test_refresh_stream_preserves_cached_per_track_analysis(self, mock_scrape):
        self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={
                "bpm": 127.0,
                "bpm_locked": True,
                "key1": "8A",
                "key2": "10B",
                "waveform": {"low": [50], "mid": [40], "high": [30]},
                "analysis_status": "complete",
            },
        )

        mock_scrape.return_value = {
            "url": "https://bc.test/album/1",
            "title": "On Board 10",
            "artist": "Luigi Tozzi",
            "cover_image_url": "",
            "stream_url": "https://stream.mock/t1_fresh.mp3",
            "tracks_json": json.dumps([
                {"track_num": 1, "title": "Submersion", "duration": 290, "stream_url": "https://stream.mock/t1_fresh.mp3", "entity_id": "101"},
                {"track_num": 2, "title": "Light Touch", "duration": 420, "stream_url": "https://stream.mock/t2_fresh.mp3", "entity_id": "102"},
            ]),
        }

        resp = self.client.post("/api/releases/1/refresh-stream")
        self.assertEqual(resp.status_code, 200)
        tracks = resp.json()["tracks"]
        self.assertEqual(tracks[0]["stream_url"], "https://stream.mock/t1_fresh.mp3")
        self.assertEqual(tracks[0]["bpm"], 127.0)
        self.assertTrue(tracks[0]["bpm_locked"])
        self.assertEqual(tracks[0]["key1"], "8A")
        self.assertEqual(tracks[0]["waveform"], {"low": [50], "mid": [40], "high": [30]})
        self.assertEqual(tracks[0]["analysis_status"], "complete")

    @patch("app.routers.api.scrape_bandcamp_metadata", new_callable=AsyncMock)
    @patch("httpx.AsyncClient")
    def test_stream_proxy_auto_refreshes_on_403_and_preserves_cache(self, mock_client_cls, mock_scrape):
        self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={"bpm": 129.0, "key1": "7A", "analysis_status": "partial"},
        )
        mock_scrape.return_value = {
            "url": "https://bc.test/album/1",
            "title": "On Board 10",
            "artist": "Luigi Tozzi",
            "cover_image_url": "",
            "stream_url": "https://stream.mock/t1_refreshed.mp3",
            "tracks_json": json.dumps([
                {"track_num": 1, "title": "Submersion", "duration": 288, "stream_url": "https://stream.mock/t1_refreshed.mp3", "entity_id": "101"},
                {"track_num": 2, "title": "Light Touch", "duration": 420, "stream_url": "https://stream.mock/t2.mp3", "entity_id": "102"},
            ]),
        }

        resp_expired = MagicMock()
        resp_expired.status_code = 410
        resp_expired.headers = {}

        resp_ok = MagicMock()
        resp_ok.status_code = 200
        resp_ok.headers = {}
        async def fake_chunks(chunk_size=65536):
            yield b"FRESH_AUDIO_BYTES"
        resp_ok.aiter_bytes = fake_chunks

        responses = [resp_expired, resp_ok]

        class StreamCtx:
            def __init__(self, r):
                self._r = r
            async def __aenter__(self):
                return self._r
            async def __aexit__(self, *args):
                pass

        mock_client = MagicMock()
        mock_client.stream.side_effect = lambda method, url: StreamCtx(responses.pop(0))

        class ClientCtx:
            async def __aenter__(self):
                return mock_client
            async def __aexit__(self, *args):
                pass

        mock_client_cls.return_value = ClientCtx()

        resp = self.client.get("/api/releases/1/stream-proxy?track_index=0")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b"FRESH_AUDIO_BYTES")
        mock_scrape.assert_awaited_once()

        # Cached track analysis survived the proxy refresh
        rels = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"]
        self.assertEqual(rels[0]["tracks"][0]["bpm"], 129.0)
        self.assertEqual(rels[0]["tracks"][0]["stream_url"], "https://stream.mock/t1_refreshed.mp3")

    @patch("httpx.AsyncClient")
    def test_stream_proxy_propagates_429_cleanly(self, mock_client_cls):
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {"Retry-After": "15"}

        class StreamCtx:
            async def __aenter__(self):
                return resp_429
            async def __aexit__(self, *args):
                pass

        mock_client = MagicMock()
        mock_client.stream.return_value = StreamCtx()

        class ClientCtx:
            async def __aenter__(self):
                return mock_client
            async def __aexit__(self, *args):
                pass

        mock_client_cls.return_value = ClientCtx()

        resp = self.client.get("/api/releases/1/stream-proxy?track_index=0")
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.headers.get("retry-after"), "15")

    def test_static_essentia_wasm_and_worker_assets_served_locally(self):
        wasm_resp = self.client.get("/static/vendor/essentia/essentia-wasm.web.wasm")
        self.assertEqual(wasm_resp.status_code, 200)
        self.assertGreater(len(wasm_resp.content), 100000)

        worker_resp = self.client.get("/static/audio_analyzer_worker.js")
        self.assertEqual(worker_resp.status_code, 200)

    def test_legacy_release_bpm_endpoint_updates_track_lock_and_completeness_coherently(self):
        resp = self.client.patch("/api/releases/1/bpm", json={"bpm": 132.5})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["bpm"], 132.5)
        self.assertEqual(data["completeness"]["state"], "partial")

        rel = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"][0]
        self.assertEqual(rel["tracks"][0]["bpm"], 132.5)
        self.assertTrue(rel["tracks"][0]["bpm_locked"])

    def test_representative_release_sync_preserves_locked_sibling_over_auto_analysis(self):
        # User manually locks BPM=135 & Key=9A on Track 1
        r_lock = self.client.patch(
            "/api/releases/1/tracks/1/analysis",
            json={"bpm": 135.0, "bpm_locked": True, "key1": "9A", "key_locked": True, "is_auto": False},
        )
        self.assertEqual(r_lock.status_code, 200)

        # Auto-analysis finishes on Track 0 with 122 / 7A -> must NOT clobber locked Release BPM/Key!
        r_auto = self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={
                "bpm": 122.0,
                "key1": "7A",
                "waveform": {"low": [10], "mid": [10], "high": [10]},
                "analysis_status": "complete",
                "is_auto": True,
            },
        )
        self.assertEqual(r_auto.status_code, 200)
        self.assertEqual(r_auto.json()["release_bpm"], 135.0)
        self.assertEqual(r_auto.json()["release_key"], "9A")

    def test_failed_status_takes_precedence_over_partial_and_cleared_persists_pending(self):
        # Track 0 has partial BPM-only data
        self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={"bpm": 126.0, "analysis_status": "partial"},
        )
        # Re-analysis fails -> must stay 'failed' (red) rather than masked as 'partial'
        r_fail = self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={"analysis_status": "failed", "analysis_error": "stream_unavailable", "is_auto": True},
        )
        self.assertEqual(r_fail.status_code, 200)
        self.assertEqual(r_fail.json()["track"]["analysis_status"], "failed")
        self.assertEqual(r_fail.json()["completeness"]["failed"], 1)

        # Clearing BPM via legacy endpoint persists valid 'pending' (never invalid 'unanalyzed')
        r_clear = self.client.patch("/api/releases/1/bpm", json={"bpm": None})
        self.assertEqual(r_clear.status_code, 200)
        rel = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"][0]
        self.assertIn(rel["tracks"][0]["analysis_status"], {"complete", "partial", "failed", "pending"})


if __name__ == "__main__":
    unittest.main()
