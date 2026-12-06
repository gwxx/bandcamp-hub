import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession, make_mock_httpx_client_factory


class TestBrowseViewsAndListView(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_browse_views.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        # Deliberately place track_num 2 before track_num 1 in tracks_json to verify canonical track_num ordering
        tracks_r1 = json.dumps([
            {"track_num": 2, "title": "Deep Signal", "duration": 360, "stream_url": "https://stream.mock/r1_t2.mp3"},
            {"track_num": 1, "title": "Opening Pulse", "duration": 300, "stream_url": "https://stream.mock/r1_t1.mp3"},
        ])
        tracks_r2 = json.dumps([
            {"track_num": 1, "title": "Mistress Dub", "duration": 245, "stream_url": "https://stream.mock/r2_t1.mp3"},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES (1, 'https://bc.test/album/1', 'On Board 10', 'Luigi Tozzi', '2026-W40', 0, 1, 'https://stream.mock/r1_t1.mp3', ?, NULL, '2026-10-01', '2026-10-01');""",
                (tracks_r1,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES (2, 'https://bc.test/album/2', 'Mistress 17', 'Z.I.P.P.O', '2026-W40', 0, 0, 'https://stream.mock/r2_t1.mp3', ?, 136.0, '2026-10-02', '2026-10-02');""",
                (tracks_r2,),
            )
            # Release 3: Degraded Release (no preview streams)
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES (3, 'https://bc.test/album/3', 'Vinyl Only Wax', 'Dorisburg', '2026-W40', 0, 1, '', '[]', NULL, '2026-10-03', '2026-10-03');"""
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)
        self.sessions = []

    def tearDown(self):
        for s in self.sessions:
            s.close()
        self.patcher_api_db.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def _new_session(self, initial_storage=None, mock_worker_config=None):
        s = DeckHarnessSession(self.client, initial_storage=initial_storage, mock_worker_config=mock_worker_config)
        self.sessions.append(s)
        return s

    def test_view_mode_switcher_persists_across_reloads_and_filters(self):
        s = self._new_session()
        self.assertEqual(s.state["browseViewMode"], "card")
        self.assertEqual(len(s.state["listItems"]), 0)

        # Switch to Release List View
        st_list = s.act("click_view_list")
        self.assertEqual(st_list["browseViewMode"], "list")
        self.assertEqual(st_list["localStorageSnapshot"].get("bc_hub_view_mode"), "list")
        self.assertEqual(len(st_list["listItems"]), 3)

        # Applies across all 3 filters (all / starred / unlistened) while preserving Starred export bar
        st_starred = s.act("click_filter", filter="starred")
        self.assertEqual(st_starred["browseViewMode"], "list")
        self.assertTrue(st_starred["starredExportBarVisible"])
        self.assertEqual({item["id"] for item in st_starred["listItems"]}, {1, 3})

        st_all = s.act("click_filter", filter="all")
        self.assertEqual(st_all["browseViewMode"], "list")
        self.assertEqual(len(st_all["listItems"]), 3)

        # Reload restores List View from localStorage
        s2 = self._new_session(initial_storage=st_list["localStorageSnapshot"])
        self.assertEqual(s2.state["browseViewMode"], "list")
        self.assertEqual(len(s2.state["listItems"]), 3)

        # Switch back to Card View
        st_card = s2.act("click_view_card")
        self.assertEqual(st_card["browseViewMode"], "card")
        self.assertEqual(st_card["localStorageSnapshot"].get("bc_hub_view_mode"), "card")
        self.assertEqual(len(st_card["listItems"]), 0)

    def test_release_list_view_multi_expand_week_toggle_degraded_zero_fetch_and_session_lifecycle(self):
        s = self._new_session()
        st = s.act("click_view_list")

        # All Releases start collapsed; Degraded Release (3) is non-expandable with no chevron
        by_id = {item["id"]: item for item in st["listItems"]}
        self.assertFalse(by_id[1]["isExpanded"])
        self.assertTrue(by_id[1]["isExpandable"])
        self.assertTrue(by_id[1]["hasExpandButton"])
        self.assertFalse(by_id[3]["isExpandable"])
        self.assertFalse(by_id[3]["hasExpandButton"])
        self.assertTrue(by_id[3]["hasDegradedBadge"])

        # Clicking Degraded Release header selects it but never expands it
        st = s.act("click_list_header", releaseId=3)
        by_id = {item["id"]: item for item in st["listItems"]}
        self.assertFalse(by_id[3]["isExpanded"])
        self.assertEqual(len(by_id[3]["tracks"]), 0)

        # Expand Release 1 and Release 2 simultaneously
        st = s.act("click_list_header", releaseId=1)
        st = s.act("click_list_header", releaseId=2)
        by_id = {item["id"]: item for item in st["listItems"]}
        self.assertTrue(by_id[1]["isExpanded"])
        self.assertTrue(by_id[2]["isExpanded"])

        # Release 1 tracks appear in canonical track_num order (1 then 2), omit Release title column, show unanalyzed prompt
        r1_tracks = by_id[1]["tracks"]
        self.assertEqual([t["trackNum"] for t in r1_tracks], [1, 2])
        self.assertIn("Opening Pulse", r1_tracks[0]["text"])
        self.assertNotIn("On Board 10", r1_tracks[0]["text"])
        self.assertIn("點擊播放／分析", r1_tracks[0]["placeholderText"])

        # Per-week Expand All / Collapse All toggles all expandable Releases in 2026-W40
        self.assertIn("收合", st["weekExpandButtons"].get("2026-W40", ""))
        st_collapsed = s.act("click_week_expand_all", week="2026-W40")
        by_id = {item["id"]: item for item in st_collapsed["listItems"]}
        self.assertFalse(by_id[1]["isExpanded"])
        self.assertFalse(by_id[2]["isExpanded"])

        st_expanded = s.act("click_week_expand_all", week="2026-W40")
        by_id = {item["id"]: item for item in st_expanded["listItems"]}
        self.assertTrue(by_id[1]["isExpanded"])
        self.assertTrue(by_id[2]["isExpanded"])
        self.assertFalse(by_id[3]["isExpanded"])

        # Expanding Releases triggers ZERO audio proxy requests!
        proxy_calls = [e for e in st_expanded["fetchLog"] if "stream-proxy" in e["url"]]
        self.assertEqual(len(proxy_calls), 0)

        # Reload resets expanded state (session-memory only)
        s2 = self._new_session(initial_storage=st_expanded["localStorageSnapshot"])
        self.assertTrue(all(not item["isExpanded"] for item in s2.state["listItems"]))

        # Continuous playback advancing to next Active Release does NOT force-expand it
        s2.act("click_list_header", releaseId=2)
        s2.act("click_list_track", releaseId=2, trackIndex=0)
        st_adv = s2.act("click_next")
        by_id2 = {item["id"]: item for item in st_adv["listItems"]}
        self.assertTrue(by_id2[1]["isActiveHighlight"])
        self.assertFalse(by_id2[1]["isExpanded"])

    @patch("httpx.AsyncClient")
    def test_release_list_view_click_unanalyzed_analyzes_updates_dual_key_and_enter_branches(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory()
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false", "bc_hub_view_mode": "list"},
            mock_worker_config={
                "delayMs": 50,
                "defaultResult": {
                    "bpm": 128,
                    "bpm_confidence": "high",
                    "key1": "8A",
                    "key1_confidence": "high",
                    "key2": "10B",
                    "key2_confidence": "medium",
                    "waveform": {"low": [120, 180], "mid": [90, 140], "high": [40, 80]},
                    "analysis_status": "complete",
                    "analysis_error": None,
                },
            },
        )
        # Expand Release 1 -> zero proxy fetches
        st = s.act("click_list_header", releaseId=1)
        self.assertEqual(len([e for e in st["fetchLog"] if "stream-proxy" in e["url"]]), 0)

        # Click unanalyzed Track 1 (origIdx=1 is track_num=1 "Opening Pulse") -> plays & analyzes immediately
        s.act("click_list_track", releaseId=1, trackIndex=1)
        st = s.act("advance_time", ms=250)
        self.assertFalse(st["audioPaused"])
        r1 = [item for item in st["listItems"] if item["id"] == 1][0]
        t_opening = [t for t in r1["tracks"] if t["origIdx"] == 1][0]
        self.assertEqual(t_opening["bpmText"], "128")
        self.assertEqual(t_opening["k1Text"], "8A")
        self.assertEqual(t_opening["k2Text"], "10B")
        self.assertTrue(t_opening["hasWaveform"])

        # Toggle global key notation -> K1 & K2 update live to Musical (Am / D)
        st_mus = s.act("toggle_key_notation")
        r1_mus = [item for item in st_mus["listItems"] if item["id"] == 1][0]
        t_mus = [t for t in r1_mus["tracks"] if t["origIdx"] == 1][0]
        self.assertEqual(t_mus["k1Text"], "Am")
        self.assertEqual(t_mus["k2Text"], "D")

        # Enter key in List View toggles expand/collapse on Selected Release instead of playing
        # Order is id DESC: [3, 2, 1]; Release 1 is currently selected -> ArrowUp selects Release 2
        st_up = s.act("press_key", key="ArrowUp")
        r2_sel = [item for item in st_up["listItems"] if item["id"] == 2][0]
        self.assertTrue(r2_sel["isSelectedHighlight"])
        self.assertFalse(r2_sel["isExpanded"])

        st_enter_expand = s.act("press_key", key="Enter")
        r2_after_enter = [item for item in st_enter_expand["listItems"] if item["id"] == 2][0]
        self.assertTrue(r2_after_enter["isExpanded"])
        self.assertFalse(r2_after_enter["isActiveHighlight"], "Enter in List View must expand, not play")

        st_enter_collapse = s.act("press_key", key="Enter")
        r2_after_collapse = [item for item in st_enter_collapse["listItems"] if item["id"] == 2][0]
        self.assertFalse(r2_after_collapse["isExpanded"])

        # Switch to Card View -> Enter plays Selected Release (Release 2)
        s.act("click_view_card")
        st_card_enter = s.act("press_key", key="Enter")
        card2 = [c for c in st_card_enter["cards"] if c["id"] == 2][0]
        self.assertTrue(card2["isActiveHighlight"])

    def test_list_view_mini_waveform_draws_three_bands_supports_click_seek_and_active_playhead(self):
        from app.database import get_db_connection

        wf = {"low": [120, 200, 160, 90], "mid": [80, 150, 110, 60], "high": [40, 90, 70, 30]}
        tracks_r1 = json.dumps([
            {
                "track_num": 1, "title": "Opening Pulse", "duration": 180,
                "stream_url": "https://stream.mock/r1_t1.mp3",
                "bpm": 128.0, "key1": "8A", "key2": "10B",
                "waveform": wf, "analysis_status": "complete",
            },
            {
                "track_num": 2, "title": "Deep Signal", "duration": 180,
                "stream_url": "https://stream.mock/r1_t2.mp3",
                "bpm": 130.0, "key1": "9A", "key2": "11B",
                "waveform": wf, "analysis_status": "complete",
            },
        ])
        with get_db_connection() as conn:
            conn.execute("UPDATE releases SET tracks_json = ?, bpm = 128.0, key = '8A' WHERE id = 1;", (tracks_r1,))
            conn.commit()

        s = self._new_session(initial_storage={"bc_hub_view_mode": "list", "bc_hub_auto_preload": "false"})
        st = s.act("click_list_header", releaseId=1)

        # Uses persisted tracks_json without re-fetching audio
        self.assertEqual(len([e for e in st["fetchLog"] if "stream-proxy" in e["url"]]), 0)
        r1 = [item for item in st["listItems"] if item["id"] == 1][0]
        t0_ops_init = r1["tracks"][0]["miniWaveformDrawOps"]
        t1_ops_init = r1["tracks"][1]["miniWaveformDrawOps"]
        self.assertGreater(t0_ops_init, 0)
        self.assertGreater(t1_ops_init, 0)

        # Clicking inactive Track 1 mini waveform at 50% immediately plays Track 1 and seeks to ~90s
        st_seek = s.act("click_list_waveform", releaseId=1, trackIndex=1, pct=0.5)
        self.assertFalse(st_seek["audioPaused"])
        self.assertAlmostEqual(st_seek["audioCurrentTime"], 90.0, delta=2.0)

        # Clicking active Track 1 mini waveform at 25% seeks directly to ~45s
        st_seek2 = s.act("click_list_waveform", releaseId=1, trackIndex=1, pct=0.25)
        self.assertAlmostEqual(st_seek2["audioCurrentTime"], 45.0, delta=2.0)

        r1_before = [item for item in st_seek2["listItems"] if item["id"] == 1][0]
        t0_ops_before = r1_before["tracks"][0]["miniWaveformDrawOps"]
        t1_ops_before = r1_before["tracks"][1]["miniWaveformDrawOps"]

        # Advancing time updates ONLY the active Track 1 playhead canvas, leaving inactive Track 0 untouched
        st_after = s.act("advance_time", ms=600)
        r1_after = [item for item in st_after["listItems"] if item["id"] == 1][0]
        self.assertGreater(r1_after["tracks"][1]["miniWaveformDrawOps"], t1_ops_before)
        self.assertEqual(r1_after["tracks"][0]["miniWaveformDrawOps"], t0_ops_before)

    def test_list_view_20_plus_expanded_releases_lazy_observes_and_throttles_redraws(self):
        from app.database import get_db_connection

        wf = {"low": [100, 180, 140], "mid": [70, 120, 90], "high": [30, 60, 45]}
        with get_db_connection() as conn:
            conn.execute("DELETE FROM releases;")
            for rid in range(1, 23):
                tr_json = json.dumps([{
                    "track_num": 1,
                    "title": f"Bulk Track {rid}",
                    "duration": 180,
                    "stream_url": f"https://stream.mock/bulk_{rid}.mp3",
                    "bpm": 126.0,
                    "key1": "8A",
                    "waveform": wf,
                    "analysis_status": "complete",
                }])
                conn.execute(
                    """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                       VALUES (?, ?, ?, ?, '2026-W40', 0, 0, ?, ?, 126.0, '8A', '2026-10-01', '2026-10-01');""",
                    (rid, f"https://bc.test/album/{rid}", f"Bulk EP {rid}", f"Artist {rid}", f"https://stream.mock/bulk_{rid}.mp3", tr_json),
                )
            conn.commit()

        s = self._new_session(initial_storage={"bc_hub_view_mode": "list", "bc_hub_auto_preload": "false"})
        st = s.act("click_week_expand_all", week="2026-W40")

        self.assertEqual(len(st["listItems"]), 22)
        self.assertTrue(all(item["isExpanded"] for item in st["listItems"]))
        self.assertEqual(len([e for e in st["fetchLog"] if "stream-proxy" in e["url"]]), 0)

        # IntersectionObserver lazy gating: only first 4 visible rows drawn; remaining 18 off-screen rows skipped
        drawn_items = [item for item in st["listItems"] if item["tracks"][0]["miniWaveformDrawOps"] > 0]
        undrawn_items = [item for item in st["listItems"] if item["tracks"][0]["miniWaveformDrawOps"] == 0]
        self.assertEqual(len(drawn_items), 4)
        self.assertEqual(len(undrawn_items), 18)

        # Scrolling an off-screen Release into view triggers lazy draw for that row only
        offscreen_id = undrawn_items[0]["id"]
        still_offscreen_id = undrawn_items[1]["id"]
        st_scrolled = s.act("trigger_waveform_intersect", releaseId=offscreen_id, trackIndex=0, isIntersecting=True)
        by_id = {item["id"]: item for item in st_scrolled["listItems"]}
        self.assertGreater(by_id[offscreen_id]["tracks"][0]["miniWaveformDrawOps"], 0)
        self.assertEqual(by_id[still_offscreen_id]["tracks"][0]["miniWaveformDrawOps"], 0)

        # Playing the first visible Release and advancing time only redraws the active row (isolated & throttled)
        active_id = drawn_items[0]["id"]
        static_visible_id = drawn_items[1]["id"]
        s.act("click_list_track", releaseId=active_id, trackIndex=0)
        st_play_start = s.act("advance_time", ms=100)
        by_id_start = {item["id"]: item for item in st_play_start["listItems"]}
        active_ops_start = by_id_start[active_id]["tracks"][0]["miniWaveformDrawOps"]
        static_ops_start = by_id_start[static_visible_id]["tracks"][0]["miniWaveformDrawOps"]

        st_play_later = s.act("advance_time", ms=1000)
        by_id_later = {item["id"]: item for item in st_play_later["listItems"]}
        self.assertGreater(by_id_later[active_id]["tracks"][0]["miniWaveformDrawOps"], active_ops_start)
        self.assertEqual(by_id_later[static_visible_id]["tracks"][0]["miniWaveformDrawOps"], static_ops_start)
        self.assertEqual(by_id_later[still_offscreen_id]["tracks"][0]["miniWaveformDrawOps"], 0)
