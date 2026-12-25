import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.config as config
import app.database as database
import app.main as main_module
from tests.test_floating_deck_behavior import DeckHarnessSession, make_mock_httpx_client_factory
from tests.waveform_fixtures import make_sample_waveform

WF_V3 = {
    **make_sample_waveform([90, 120, 100, 130] * 4, [50, 70, 60, 65] * 4, [30, 40, 35, 45] * 4),
    "bins": 16,
}


class TestV33FloatingDeckPolish(unittest.TestCase):
    """Ticket 06: 400px/320px shell, Release-level header links, ● X/Y active retry, 7-col polish, BPM readout & playhead."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.orig_data_dir = config.DATA_DIR
        self.orig_db_path = config.DB_PATH
        self.orig_db_module_path = database.DB_PATH

        config.DATA_DIR = self.data_dir
        config.DB_PATH = self.data_dir / "test_deck_polish.db"
        database.DB_PATH = config.DB_PATH
        os.makedirs(config.DATA_DIR, exist_ok=True)
        database.init_db()
        self.client = TestClient(main_module.app)
        self._sessions = []

    def tearDown(self):
        for s in self._sessions:
            try:
                s.close()
            except Exception:
                pass
        config.DATA_DIR = self.orig_data_dir
        config.DB_PATH = self.orig_db_path
        database.DB_PATH = self.orig_db_module_path
        self.temp_dir.cleanup()

    def _new_session(self, initial_storage=None, mock_worker_config=None):
        s = DeckHarnessSession(
            self.client,
            initial_storage=initial_storage,
            mock_worker_config=mock_worker_config,
        )
        self._sessions.append(s)
        return s

    def _seed_releases(self):
        r1_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Analyzed Opener",
                "duration": 245,
                "stream_url": "https://stream.test/r1-1.mp3",
                "track_url": "https://artist.bandcamp.com/track/analyzed-opener",
                "bpm": 128.0,
                "bpm_confidence": "high",
                "bpm_locked": True,
                "key1": "11A",
                "key1_confidence": "high",
                "key2": "12A",
                "key_locked": True,
                "waveform": WF_V3,
                "analysis_status": "complete",
            },
            {
                "track_num": 2,
                "title": "Failed Groove",
                "duration": 310,
                "stream_url": "https://stream.test/r1-2.mp3",
                "track_url": "https://artist.bandcamp.com/track/failed-groove",
                "bpm": 132.0,
                "bpm_locked": True,
                "key1": "8A",
                "key2": "9A",
                "key_locked": False,
                "analysis_status": "failed",
            },
            {
                "track_num": 3,
                "title": "Unanalyzed Cut",
                "duration": 195,
                "stream_url": "https://stream.test/r1-3.mp3",
                "analysis_status": "unanalyzed",
            },
            {
                "track_num": 4,
                "title": "Vinyl Only Dub",
                "duration": 220,
                "stream_url": "",
            },
        ])
        with database.get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES (1, 'https://artist.bandcamp.com/album/deck-polish-ep', 'Deck Polish EP', 'Studio Artist',
                           '2026-W50', 0, 0, 'https://stream.test/r1-1.mp3', ?, '2026-12-10', '2026-12-10');""",
                (r1_tracks,),
            )
            conn.commit()

    def test_ticket06_width_modes_header_links_bpm_readout_and_playhead_glow(self):
        self._seed_releases()
        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})

        st_full = s.act("click_card", releaseId=1)
        # 1. Width shell: Full & Compact = w-[400px], Mini Pill = w-[320px], restore -> w-[400px]
        self.assertIn("w-[400px]", st_full["dockClasses"])
        self.assertNotIn("w-[320px]", st_full["dockClasses"])

        st_compact = s.act("click_deck_compact")
        self.assertEqual(st_compact["deckMode"], "compact")
        self.assertIn("w-[400px]", st_compact["dockClasses"])
        self.assertNotIn("w-[320px]", st_compact["dockClasses"])

        st_mini = s.act("click_deck_minimize")
        self.assertEqual(st_mini["deckMode"], "mini")
        self.assertIn("w-[320px]", st_mini["dockClasses"])
        self.assertNotIn("w-[400px]", st_mini["dockClasses"])

        st_restored = s.act("click_deck_restore")
        self.assertIn("w-[400px]", st_restored["dockClasses"])
        self.assertNotIn("w-[320px]", st_restored["dockClasses"])
        s.act("click_deck_compact")  # back to full

        # 2. Header Bandcamp link always targets whole Release URL, while row link targets individual track_url;
        #    artist, title, and vinyl cover buttons all scroll back to Active Release without opening external URLs.
        self.assertEqual(st_full["dockCoverHref"], "https://artist.bandcamp.com/album/deck-polish-ep")
        self.assertIn("點擊展開全曲目清單並捲動至卡片", st_full["dockArtistTooltip"])
        self.assertIn("點擊展開全曲目清單並捲動至卡片", st_full["dockVinylTooltip"])
        self.assertIn("點擊展開全曲目清單並捲動至卡片", st_full["dockTitleTooltip"])
        for action in ("click_dock_artist", "click_dock_vinyl", "click_dock_title"):
            s.act("clear_scroll_log")
            st_jump = s.act(action)
            self.assertEqual(st_jump["openedUrls"], [])
            self.assertTrue(len(st_jump["scrollLog"]) >= 1, f"{action} should scroll to Active Release")
        self.assertEqual(st_full["deckTrackRows"][0]["bcLinkHref"], "https://artist.bandcamp.com/track/analyzed-opener")
        self.assertTrue(st_full["deckTrackRows"][0]["bcLinkDirectTrack"])
        self.assertEqual(st_full["deckTrackRows"][2]["bcLinkHref"], "https://artist.bandcamp.com/album/deck-polish-ep")
        self.assertFalse(st_full["deckTrackRows"][2]["bcLinkDirectTrack"])

        # 3. Shortened BPM readout: no duplicate 'BPM' inside #dock-bpm-text
        self.assertEqual(st_full["dockBpmText"], "128")
        st_pitched = s.act("set_pitch", value=1.05)
        self.assertEqual(st_pitched["dockBpmText"], "134.4 (1.05x)")
        s.act("click_pitch_reset")

        # 4. Main RGB waveform playhead renders cyan glow + top inverted triangle near 0:00-0:05 in dark & light themes
        st_dark = s.act("seek_to_pct", pct=0.004, duration=245)
        self.assertIn("#22d3ee", st_dark["waveformPathFills"])
        self.assertTrue(any("rgba(34, 211, 238" in r["fill"] for r in st_dark["waveformRects"]))

        st_light = s.act("toggle_deck_theme")
        st_light = s.act("seek_to_pct", pct=0.004, duration=245)
        self.assertIn("#0891b2", st_light["waveformPathFills"])
        self.assertTrue(any("rgba(6, 182, 212" in r["fill"] for r in st_light["waveformRects"]))

    def test_ticket06_tracklist_grid_declutter_lock_badges_sort_and_playlist_queue_parity(self):
        self._seed_releases()
        pl = self.client.post("/api/playlists", json={"name": "Club Queue"}).json()["playlist"]
        self.client.put("/api/releases/1/tracks/0/playlists", json={"playlist_ids": [pl["id"]]})
        self.client.put("/api/releases/1/tracks/1/playlists", json={"playlist_ids": [pl["id"]]})

        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false", "bc_hub_key_notation": "musical"})
        st = s.act("click_card", releaseId=1)

        # 7-col grid + matched horizontal padding on header and rows
        expected_grid = "grid-cols-[28px_minmax(0,1fr)_44px_46px_38px_28px_28px]"
        self.assertIn(expected_grid, st["deckTrackHeaderClasses"])
        self.assertIn("px-1.5", st["deckTrackHeaderClasses"])
        for row in st["deckTrackRows"]:
            self.assertIn(expected_grid, row["rowClasses"])
            self.assertIn("px-1.5", row["rowClasses"])

        # Playing complete Track 0: play icon shown, NO permanent green dot, F#m fits cleanly with corner lock badges on KEY & BPM
        r0 = st["deckTrackRows"][0]
        self.assertTrue(r0["hasPlayIcon"])
        self.assertFalse(r0["hasGreenDot"])
        self.assertEqual(r0["keyText"], "F#m")
        self.assertTrue(r0["hasKeyLockBadge"])
        self.assertTrue(r0["hasBpmLockBadge"])
        self.assertEqual(r0["durationText"], "4:05")

        # Failed Track 1: low-contrast ↻ -- retry button (never ⚠️重試), unlocked key keeps K2 in tooltip
        r1 = st["deckTrackRows"][1]
        self.assertTrue(r1["hasRetryBtn"])
        self.assertEqual(r1["retryBtnText"], "↻ --")
        self.assertNotIn("⚠️重試", r1["text"])
        self.assertFalse(r1["hasKeyLockBadge"])
        self.assertIn("次選參考", r1["keyTooltip"])

        # Unplayable Track 3: duration displays '--', star button stays present
        r3 = st["deckTrackRows"][3]
        self.assertEqual(r3["durationText"], "--")
        self.assertTrue(r3["hasStarBtn"])

        # Sort headers show tiny ▲ / ▼ ONLY on active column
        self.assertIn("▲", st["deckTrackHeaderText"])
        self.assertFalse(st["deckSortDisabled"]["num"])
        st_sort_bpm = s.act("click_sort_column", col="bpm")
        self.assertIn("BPM ▲", st_sort_bpm["deckTrackHeaderText"])
        self.assertNotIn("# ▲", st_sort_bpm["deckTrackHeaderText"])

        # Playlist Queue Mode (activePlaylistQueue): sorting disabled, unified 7-col grid, failed track still shows ↻ --
        s.act("click_filter", filter="starred")
        s.act("click_playlist_nav_item", playlistId=pl["id"])
        st_q = s.act("click_playlist_play_all")
        self.assertTrue(st_q["deckPlaylistBadgeVisible"])
        self.assertTrue(st_q["deckSortDisabled"]["num"])
        self.assertTrue(st_q["deckSortDisabled"]["key1"])
        self.assertTrue(st_q["deckSortDisabled"]["bpm"])
        self.assertNotIn("▲", st_q["deckTrackHeaderText"])
        self.assertNotIn("▼", st_q["deckTrackHeaderText"])
        self.assertEqual(len(st_q["deckQueueRows"]), 2)
        self.assertIn(expected_grid, st_q["deckQueueRows"][0]["rowClasses"])
        self.assertTrue(st_q["deckQueueRows"][1]["hasRetryBtn"])
        self.assertEqual(st_q["deckQueueRows"][1]["retryBtnText"], "↻ --")

    @patch("httpx.AsyncClient")
    def test_ticket06_header_batch_retry_and_single_track_retry_with_preload_off_429_and_locks(self, mock_client_cls):
        self._seed_releases()
        # 1st req (Track 1 single retry ↻ --) -> 200; 2nd req (Track 2 via ● X/Y) -> 429; 3rd req (after cooldown) -> 200
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[200, 429, 200])
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={
                "delayMs": 30,
                "defaultResult": {
                    "bpm": 140.0,
                    "bpm_confidence": "high",
                    "key1": "7A",
                    "key1_confidence": "high",
                    "waveform": WF_V3,
                    "analysis_status": "complete",
                },
            },
        )
        st0 = s.act("click_card", releaseId=1)
        # 1/3 playable tracks complete -> header badge is clickable
        self.assertTrue(st0["deckSummaryCompletenessClickable"])
        self.assertIn("1/3", st0["deckSummaryCompletenessText"])

        # 1. Single-track ↻ -- retry on Failed Track 1 (which has bpm_locked=True at 132.0):
        #    runs full analysis & preserves locked BPM (132.0, NOT overwritten by worker's 140.0)
        s.act("click_deck_track_retry", trackIndex=1, releaseId=1)
        st_after_t1 = s.act("advance_time", ms=200)
        self.assertEqual(st_after_t1["deckTrackRows"][1]["completeness"], "complete")
        self.assertIn("2/3", st_after_t1["deckSummaryCompletenessText"])
        rel1 = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"][0]
        self.assertEqual(rel1["tracks"][1]["bpm"], 132.0)
        self.assertEqual(rel1["tracks"][1]["key1"], "7A")

        # 2. Header ● 2/3 click with autoPreloadEnabled === false enqueues Track 2 (skipping complete Track 0/1 & unplayable Track 3),
        #    encounters HTTP 429 cooldown backoff, then succeeds after cooldown -> 3/3 becomes non-clickable!
        st_batch = s.act("click_deck_completeness_retry")
        st_429 = s.act("advance_time", ms=120)
        self.assertTrue(st_429["rateLimitBannerVisible"])

        # After clicking retry on 429 banner (or cooldown), Track 2 completes -> 3/3 non-clickable!
        s.act("click_ratelimit_retry")
        st_done = s.act("advance_time", ms=200)
        self.assertIn("3/3", st_done["deckSummaryCompletenessText"])
        self.assertFalse(st_done["deckSummaryCompletenessClickable"])


if __name__ == "__main__":
    unittest.main()
