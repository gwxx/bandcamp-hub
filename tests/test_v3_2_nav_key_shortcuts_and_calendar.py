import csv
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


class TestNavCleanupMusicalKeyShortcutsAndCalendar(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_ticket03.db"
        self.p_db = patch("app.database.DB_PATH", self.db_path)
        self.p_data = patch("app.database.DATA_DIR", self.data_dir)
        self.p_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.p_db.start()
        self.p_data.start()
        self.p_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES ('https://k.bandcamp.com/album/keyed', 'Keyed EP', 'Key Artist', '2026-W51', 1, 'https://s/k1.mp3', ?, '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z');""",
                (json.dumps([{
                    "track_num": 1,
                    "title": "Minor Groove",
                    "duration": 210,
                    "stream_url": "https://s/k1.mp3",
                    "bpm": 128.0,
                    "key1": "8A",
                    "key1_confidence": "high",
                    "key2": "8B",
                    "key2_confidence": "medium",
                    "is_starred": True,
                    "analysis_status": "complete",
                }]),),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.p_api_db.stop()
        self.p_data.stop()
        self.p_db.stop()
        self.temp_dir.cleanup()

    def test_sys01_progress_overview_removed_while_weeks_and_filters_intact(self):
        session = DeckHarnessSession(self.client)
        try:
            st = session.state
            self.assertIs(st.get("hasProgressOverviewCard"), False)
            self.assertEqual(len(st["sidebarWeekItems"]), 1)
            self.assertEqual(st["sidebarWeekItems"][0]["week"], "2026-W51")
        finally:
            session.close()

    def test_sys03_settings_musical_key_shorthand_syncs_ui_and_csv(self):
        # Backend CSV shorthand musical notation
        resp = self.client.get("/api/export/csv?filter=starred&key_notation=musical")
        self.assertEqual(resp.status_code, 200)
        rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
        headers = rows[0]
        k1_idx = headers.index("Primary Key")
        k2_idx = headers.index("Alt Key")
        self.assertEqual(rows[1][k1_idx], "Am")
        self.assertEqual(rows[1][k2_idx], "C")

        # UI settings modal switch syncs with Deck and persists across reload
        session = DeckHarnessSession(self.client)
        try:
            session.act("click_card", releaseId=1)
            self.assertEqual(session.state["deckKey1Text"], "8A")
            session.act("open_settings")
            session.act("click_settings_key_notation", mode="musical")
            self.assertEqual(session.state["deckKey1Text"], "Am")
            self.assertEqual(session.state["deckKey2Text"], "C")
            self.assertEqual(session.state["localStorageSnapshot"].get("bc_hub_key_notation"), "musical")
        finally:
            session.close()

    def test_sys05_removed_global_shortcuts_do_nothing_while_input_enter_works(self):
        session = DeckHarnessSession(self.client)
        try:
            # Select release 1 with J/ArrowDown
            session.act("press_key", key="ArrowDown")
            self.assertFalse(session.state["dockOpen"])

            # Enter must NOT play or expand selected release
            session.act("press_key", key="Enter")
            self.assertFalse(session.state["dockOpen"])

            # O, L, S, P must NOT open Bandcamp, toggle listened, toggle star, or open playlist popup
            session.act("press_key", key="o")
            self.assertEqual(session.state["openedUrls"], [])
            session.act("press_key", key="l")
            self.assertFalse(session.state["cards"][0]["isChecked"])
            session.act("press_key", key="s")
            self.assertTrue(session.state["cards"][0]["tracks"][0]["isStarred"])
            session.act("press_key", key="p")
            self.assertFalse(session.state["playlistPopupOpen"])

            # Form input Enter still submits custom BPM inside Deck
            session.act("click_card", releaseId=1)
            session.act("click_bpm_toggle")
            session.act("click_tempo_tab", tab="calibrate")
            session.act("set_custom_bpm_input", value="131", submitEnter=True)
            self.assertEqual(session.state["baseBpmText"], "131")
        finally:
            session.close()

    def test_sync01_single_calendar_range_picker_supports_single_day_and_range(self):
        with patch("app.routers.api.get_credentials", return_value=None), \
             patch("app.routers.api.bandcamp_auth_service.get_bandcamp_auth_status", return_value={
                 "bandcamp_connected": True,
                 "bandcamp_username": "djtest",
                 "bandcamp_fan_id": "123",
                 "bandcamp_keyring_available": True,
             }):
            session = DeckHarnessSession(self.client)
            try:
                session.act("click_sync")
                session.act("click_feed_calendar_toggle")
                self.assertTrue(session.state.get("feedCalendarOpen"))

                today = date.today()
                start_d = (today - timedelta(days=3)).isoformat()
                end_d = today.isoformat()

                # Single-day selection (click same date twice)
                session.act("click_feed_calendar_day", date=end_d)
                session.act("click_feed_calendar_day", date=end_d)
                self.assertEqual(session.state["bcFeedStartDate"], end_d)
                self.assertEqual(session.state["bcFeedEndDate"], end_d)
                self.assertFalse(session.state.get("feedCalendarOpen"))

                # Multi-day range selection (click start, then end)
                session.act("click_feed_calendar_toggle")
                session.act("click_feed_calendar_day", date=start_d)
                session.act("click_feed_calendar_day", date=end_d)
                self.assertEqual(session.state["bcFeedStartDate"], start_d)
                self.assertEqual(session.state["bcFeedEndDate"], end_d)
            finally:
                session.close()


if __name__ == "__main__":
    unittest.main()
