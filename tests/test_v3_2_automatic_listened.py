import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


class TestAutomaticListenedPersistence(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_auto_listened.db"
        self.p_db = patch("app.database.DB_PATH", self.db_path)
        self.p_data = patch("app.database.DATA_DIR", self.data_dir)
        self.p_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.p_db.start()
        self.p_data.start()
        self.p_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()
        with get_db_connection() as conn:
            # Release 1: Single track (180s)
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES ('https://t.bandcamp.com/track/single', 'Single Cut', 'Artist 1', '2026-W51', 'https://s/1.mp3', ?, '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z');""",
                (json.dumps([{"track_num": 1, "title": "Single Cut", "duration": 180, "stream_url": "https://s/1.mp3"}]),),
            )
            # Release 2: Multi-track (2 playable + 1 unplayable)
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES ('https://t.bandcamp.com/album/ep', 'Two Track EP', 'Artist 2', '2026-W51', 'https://s/2a.mp3', ?, '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z');""",
                (json.dumps([
                    {"track_num": 1, "title": "Track A", "duration": 200, "stream_url": "https://s/2a.mp3"},
                    {"track_num": 2, "title": "Track B", "duration": 200, "stream_url": "https://s/2b.mp3"},
                    {"track_num": 3, "title": "Vinyl Bonus", "duration": 200, "stream_url": ""},
                ]),),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.p_api_db.stop()
        self.p_data.stop()
        self.p_db.stop()
        self.temp_dir.cleanup()

    def test_idempotent_listened_endpoint_accepts_explicit_boolean(self):
        r1 = self.client.patch("/api/releases/1/listened", json={"is_listened": True})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["is_listened"], 1)

        # Calling with is_listened=True again MUST remain 1 (idempotent, not toggle to 0!)
        r2 = self.client.patch("/api/releases/1/listened", json={"is_listened": True})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["is_listened"], 1)

        r3 = self.client.patch("/api/releases/1/listened", json={"is_listened": False})
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.json()["is_listened"], 0)

    def test_background_tab_natural_end_persists_single_immediately_and_survives_reload(self):
        session = DeckHarnessSession(self.client)
        try:
            session.act("click_card", releaseId=1)
            session.act("set_document_hidden", hidden=True)
            session.act("advance_time", ms=5000, duration=180)
            session.act("audio_ended")
        finally:
            session.close()

        # Immediately persisted in SQLite without switching release or closing player first
        unlistened = self.client.get("/api/releases?filter=unlistened").json()["weeks"]
        unlistened_ids = [r["id"] for w in unlistened for r in w["releases"]]
        self.assertNotIn(1, unlistened_ids)

    def test_progress_80pct_and_multitrack_completion_persists_immediately_with_active_anchor(self):
        session = DeckHarnessSession(self.client)
        try:
            # Play Track 1 of Release 2 and seek to 82% (< 30s wall clock)
            session.act("click_track", releaseId=2, trackIndex=0)
            session.act("seek_to_pct", pct=0.82, duration=200)
            session.act("advance_time", ms=1000, duration=200)

            # Only 1 of 2 playable tracks completed -> Release 2 still unlistened
            unlistened_mid = [r["id"] for w in self.client.get("/api/releases?filter=unlistened").json()["weeks"] for r in w["releases"]]
            self.assertIn(2, unlistened_mid)

            # Now play Track 2 in background tab and accumulate 30s -> all playable tracks completed!
            session.act("click_track", releaseId=2, trackIndex=1)
            session.act("set_document_hidden", hidden=True)
            session.act("advance_time", ms=30500, duration=200)

            # Still visually anchored on screen while active
            self.assertIn(2, [c["id"] for c in session.state["cards"]])
            # Already persisted in DB!
            unlistened_after = [r["id"] for w in self.client.get("/api/releases?filter=unlistened").json()["weeks"] for r in w["releases"]]
            self.assertNotIn(2, unlistened_after)

            # Manually unlistening clears completed tracks so re-listening works cleanly
            session.act("click_dock_listen")
            unlistened_reset = [r["id"] for w in self.client.get("/api/releases?filter=unlistened").json()["weeks"] for r in w["releases"]]
            self.assertIn(2, unlistened_reset)

            # Natural ended on single-track release 1 persists auto-listened BEFORE deferred fetchReleases() runs
            session.act("click_filter", filter="unlistened")
            session.act("click_card", releaseId=1)
            session.act("advance_time", ms=10000, duration=120)
            session.act("audio_ended")
            self.assertNotIn(1, [c["id"] for c in session.state["cards"]])
            unlistened_final = [r["id"] for w in self.client.get("/api/releases?filter=unlistened").json()["weeks"] for r in w["releases"]]
            self.assertNotIn(1, unlistened_final)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
