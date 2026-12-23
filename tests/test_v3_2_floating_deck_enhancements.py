import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import config, database
from app.main import app
from app.services.scraper_service import _resolve_track_url
from tests.test_floating_deck_behavior import DeckHarnessSession


class TestFloatingDeckEnhancements(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_deck_v32.db"
        self.patcher_config = patch.object(config, "DB_PATH", self.test_db)
        self.patcher_db = patch.object(database, "DB_PATH", self.test_db)
        self.patcher_config.start()
        self.patcher_db.start()
        database.init_db()
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_db.stop()
        self.patcher_config.stop()
        self.tmpdir.cleanup()

    def _seed_release(self):
        now = "2026-12-20T12:00:00+00:00"
        tracks = [
            {
                "track_num": 1,
                "title": "Cut With Link",
                "stream_url": "https://t4.bcbits.com/stream/cut1",
                "track_url": "https://artist.bandcamp.com/track/cut-with-link",
                "duration": 220,
                "bpm": 128,
                "bpm_locked": True,
                "bpm_confidence": "high",
                "key1": "8A",
                "key_locked": True,
                "key1_confidence": "high",
                "waveform": {"v": 2, "low": [120] * 32, "mid": [150] * 32, "high": [130] * 32},
                "analysis_status": "complete",
            },
            {
                "track_num": 2,
                "title": "Legacy Cut No Link",
                "stream_url": "https://t4.bcbits.com/stream/cut2",
                "duration": 200,
                "bpm": 130,
                "key1": "10B",
                "waveform": {"v": 2, "low": [120] * 32, "mid": [150] * 32, "high": [130] * 32},
                "analysis_status": "complete",
            },
        ]
        with database.get_db_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO releases (
                    url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    "https://artist.bandcamp.com/album/deck-test-ep",
                    "Deck Test EP",
                    "Deck Artist",
                    "https://f4.bcbits.com/img/a1.jpg",
                    tracks[0]["stream_url"],
                    json.dumps(tracks, ensure_ascii=False),
                    "2026-W51",
                    "2026-12-18",
                    now,
                    now,
                    0,
                    0,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def test_resolve_track_url_handles_relative_absolute_and_single_track_fallback(self):
        self.assertEqual(
            _resolve_track_url("https://mollonobass.bandcamp.com/album/seeds", "/track/seed-one"),
            "https://mollonobass.bandcamp.com/track/seed-one",
        )
        self.assertEqual(
            _resolve_track_url("https://mollonobass.bandcamp.com/album/seeds", "https://custom.domain.com/track/seed-two"),
            "https://custom.domain.com/track/seed-two",
        )
        self.assertEqual(
            _resolve_track_url("https://mollonobass.bandcamp.com/track/solo-cut", ""),
            "https://mollonobass.bandcamp.com/track/solo-cut",
        )
        self.assertEqual(
            _resolve_track_url("https://mollonobass.bandcamp.com/album/seeds", ""),
            "",
        )

    def test_deck_focus_ring_header_cleanup_and_per_track_bandcamp_links(self):
        rel_id = self._seed_release()
        session = DeckHarnessSession(self.client)
        try:
            state = session.act("click_card", releaseId=rel_id)
            # PLY-02: duplicate #drawer-release-title removed
            self.assertFalse(state["hasDrawerReleaseTitle"])

            # v3.3.0: deck header Bandcamp link always targets whole Active Release URL (while track rows link to individual track_url)
            self.assertEqual(state["dockCoverHref"], "https://artist.bandcamp.com/album/deck-test-ep")
            # Deck track rows carry Bandcamp external link (direct track_url vs album fallback)
            rows = state["deckTrackRows"]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["bcLinkHref"], "https://artist.bandcamp.com/track/cut-with-link")
            self.assertTrue(rows[0]["bcLinkDirectTrack"])
            self.assertEqual(rows[1]["bcLinkHref"], "https://artist.bandcamp.com/album/deck-test-ep")
            self.assertFalse(rows[1]["bcLinkDirectTrack"])

            # Clicking track 2's Bandcamp link stops propagation and does NOT switch active track
            state = session.act("click_deck_track_bc_link", trackIndex=1)
            self.assertIn("cut1", state["audioSrc"])

            # PLY-01: Focus ring activates on click inside #player-dock, clears on outside click (not hover)
            state = session.act("click_outside_deck")
            self.assertFalse(state["deckFocused"])

            state = session.act("click_inside_deck")
            self.assertTrue(state["deckFocused"])

            state = session.act("click_outside_deck")
            self.assertFalse(state["deckFocused"])

            # Also works in Mini Pill mode
            state = session.act("click_deck_minimize")
            state = session.act("click_outside_deck")
            self.assertFalse(state["deckFocused"])
            state = session.act("click_inside_deck", targetId="deck-mini-pill")
            self.assertTrue(state["deckFocused"])
        finally:
            session.close()

    def test_key_editor_reanalyze_bypasses_key_lock_preserves_bpm_and_handles_failure_safely(self):
        rel_id = self._seed_release()

        # 1. Simulate HTTP 429 failure first -> inline error, old locked key (8A) & BPM (128) preserved!
        with patch("app.routers.api._refresh_release_stream_preserving_cache", return_value=None), \
             patch("app.routers.api.httpx.AsyncClient") as mock_http_429:
            class _Resp429:
                status_code = 429
                headers = {"retry-after": "15"}
                async def __aenter__(self): return self
                async def __aexit__(self, *a): return False
                async def aiter_bytes(self, chunk_size=65536):
                    if False:
                        yield b""
            class _Client429:
                def __init__(self, *a, **kw): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *a): return False
                def stream(self, *a, **kw): return _Resp429()
            mock_http_429.return_value = _Client429()

            session = DeckHarnessSession(self.client)
            try:
                session.act("click_card", releaseId=rel_id)
                session.act("click_key_editor_toggle")
                state = session.act("click_reanalyze_key")
                self.assertIn("429", state["keyReanalyzeFeedback"])
                self.assertIn("8A", state["deckKey1Text"])
                self.assertFalse(state["reanalyzeKeyBtnDisabled"])
            finally:
                session.close()

        # 2. Simulate successful re-analysis returning key1=11A, key2=11B, bpm=145
        # Must update Key to 11A + unlock key_locked=False, while STRICTLY preserving bpm=128 & bpm_locked=True!
        with patch("app.routers.api._refresh_release_stream_preserving_cache", return_value=None), \
             patch("app.routers.api.httpx.AsyncClient") as mock_http_ok:
            class _RespOk:
                status_code = 200
                headers = {"content-type": "audio/mpeg"}
                async def __aenter__(self): return self
                async def __aexit__(self, *a): return False
                async def aiter_bytes(self, chunk_size=65536):
                    yield b"ID3fakeaudio"
            class _ClientOk:
                def __init__(self, *a, **kw): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *a): return False
                def stream(self, *a, **kw): return _RespOk()
            mock_http_ok.return_value = _ClientOk()

            session = DeckHarnessSession(
                self.client,
                mock_worker_config={
                    "defaultResult": {
                        "bpm": 145,
                        "bpm_confidence": "high",
                        "key1": "11A",
                        "key1_confidence": "high",
                        "key2": "11B",
                        "key2_confidence": "medium",
                        "waveform": {"v": 2, "low": [100] * 32, "mid": [100] * 32, "high": [100] * 32},
                        "analysis_status": "complete",
                        "analysis_error": None,
                    }
                },
            )
            try:
                session.act("click_card", releaseId=rel_id)
                session.act("click_key_editor_toggle")
                state = session.act("click_reanalyze_key")
                self.assertEqual(state["keyReanalyzeFeedback"], "")
                self.assertEqual(state["deckKey1Text"], "11A")
                self.assertEqual(state["deckKey2Text"], "11B")
                # Verify persisted DB state: key updated & unlocked, BPM & bpm_locked UNTOUCHED
                tr = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"][0]["tracks"][0]
                self.assertEqual(tr["key1"], "11A")
                self.assertEqual(tr["key2"], "11B")
                self.assertFalse(tr["key_locked"])
                self.assertEqual(tr["bpm"], 128)
                self.assertTrue(tr["bpm_locked"])
            finally:
                session.close()


if __name__ == "__main__":
    unittest.main()
