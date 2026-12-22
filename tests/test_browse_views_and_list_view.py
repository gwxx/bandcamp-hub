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
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (1, 'https://bc.test/album/1', 'On Board 10', 'Luigi Tozzi', '2026-W40', 0, 1, 'https://stream.mock/r1_t1.mp3', ?, NULL, NULL, '2026-10-01', '2026-10-01');""",
                (tracks_r1,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (2, 'https://bc.test/album/2', 'Mistress 17', 'Z.I.P.P.O', '2026-W40', 0, 0, 'https://stream.mock/r2_t1.mp3', ?, 136.0, '5A', '2026-10-02', '2026-10-02');""",
                (tracks_r2,),
            )
            # Release 3: Degraded Release (no preview streams)
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (3, 'https://bc.test/album/3', 'Vinyl Only Wax', 'Dorisburg', '2026-W40', 0, 1, '', '[]', NULL, NULL, '2026-10-03', '2026-10-03');"""
            )
            conn.commit()
        init_db()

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

    def test_starred_filter_shows_contextual_csv_export_button_with_active_key_notation(self):
        s = self._new_session()
        st_init = s.act("click_filter", filter="unlistened")
        self.assertFalse(st_init["sidebarPlaylistsPanelVisible"])

        st_all = s.act("click_filter", filter="all")
        self.assertFalse(st_all["sidebarPlaylistsPanelVisible"])

        st_starred = s.act("click_filter", filter="starred")
        self.assertTrue(st_starred["sidebarPlaylistsPanelVisible"])
        self.assertFalse(st_starred["hasStarredExportBar"])

        s.act("click_sidebar_export_playlists")
        st_exp_camelot = s.act("click_export_confirm")
        self.assertIn("/api/export/csv?playlist_ids=", st_exp_camelot["locationHref"])
        self.assertIn("key_notation=camelot", st_exp_camelot["locationHref"])

        s.act("toggle_key_notation")
        s.act("click_sidebar_export_playlists")
        st_exp_musical = s.act("click_export_confirm")
        self.assertIn("/api/export/csv?playlist_ids=", st_exp_musical["locationHref"])
        self.assertIn("key_notation=musical", st_exp_musical["locationHref"])
        self.assertFalse(st_exp_musical["hasSettingsExportBtn"])

        st_back = s.act("click_filter", filter="unlistened")
        self.assertFalse(st_back["sidebarPlaylistsPanelVisible"])

    @patch("httpx.AsyncClient")
    def test_card_view_inline_track_meta_live_notation_widescreen_layout_and_arrow_keys(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory()
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={
                "delayMs": 50,
                "defaultResult": {
                    "bpm": 134,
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
        # Widescreen layout container, narrowed sidebar, deferred 4-column grid breakpoint
        st0 = s.state
        self.assertIn("max-w-[1920px]", st0["workspaceClasses"])
        self.assertIn("w-60", st0["sidebarClasses"])
        self.assertIn("min-[1720px]:grid-cols-4", st0["firstGridClasses"])
        self.assertNotIn("2xl:grid-cols-4", st0["firstGridClasses"])

        # Unanalyzed multi-track release renders no cluttered placeholders; legacy single-track release shows release bpm/key
        card1_init = [c for c in st0["cards"] if c["id"] == 1][0]
        self.assertEqual(card1_init["tracks"][0]["inlineMetaText"], "")
        self.assertNotIn("---", card1_init["tracks"][0]["text"])
        self.assertEqual(card1_init["tracks"][1]["inlineMetaText"], "")
        card2_init = [c for c in st0["cards"] if c["id"] == 2][0]
        self.assertIn("136", card2_init["tracks"][0]["inlineMetaText"])
        self.assertIn("5A", card2_init["tracks"][0]["inlineMetaText"])

        # Analyze Track 0 only -> Track 0 shows BPM + K1 inline; Track 1 stays clean
        s.act("click_card", releaseId=1)
        st_analyzed = s.act("advance_time", ms=200)
        card1_an = [c for c in st_analyzed["cards"] if c["id"] == 1][0]
        self.assertIn("134", card1_an["tracks"][0]["inlineMetaText"])
        self.assertIn("8A", card1_an["tracks"][0]["inlineMetaText"])
        self.assertEqual(card1_an["tracks"][1]["inlineMetaText"], "")

        # Toggling notation updates card inline track K1 live (8A -> Am)
        st_mus = s.act("toggle_key_notation")
        card1_mus = [c for c in st_mus["cards"] if c["id"] == 1][0]
        self.assertIn("Am", card1_mus["tracks"][0]["inlineMetaText"])
        self.assertNotIn("8A", card1_mus["tracks"][0]["inlineMetaText"])

        # ArrowUp / ArrowDown move Selected Release (order is id DESC: [3, 2, 1]) with preventDefault & scrollIntoView
        s.act("clear_scroll_log")
        st_up = s.act("press_key", key="ArrowUp")
        self.assertTrue(st_up["lastKeyDefaultPrevented"])
        selected_after_up = [c["id"] for c in st_up["cards"] if c["isSelectedHighlight"]]
        self.assertEqual(selected_after_up, [2])
        self.assertTrue(any(e["id"] == 2 for e in st_up["scrollLog"]))

        s.act("clear_scroll_log")
        st_down = s.act("press_key", key="ArrowDown")
        self.assertTrue(st_down["lastKeyDefaultPrevented"])
        selected_after_down = [c["id"] for c in st_down["cards"] if c["isSelectedHighlight"]]
        self.assertEqual(selected_after_down, [1])
        self.assertTrue(any(e["id"] == 1 for e in st_down["scrollLog"]))

        # Focusing a <select> dropdown must NOT hijack ArrowUp / ArrowDown
        s.act("focus_element", id="sync-limit-select")
        st_select_up = s.act("press_key", key="ArrowUp")
        self.assertFalse(st_select_up["lastKeyDefaultPrevented"])
        self.assertEqual([c["id"] for c in st_select_up["cards"] if c["isSelectedHighlight"]], [1])

    def test_view_mode_switcher_persists_across_reloads_and_filters(self):
        s = self._new_session()
        self.assertEqual(s.state["browseViewMode"], "card")
        self.assertEqual(len(s.state["listReleases"]), 0)

        # Switch to Release List View
        st_list = s.act("click_view_list")
        self.assertEqual(st_list["browseViewMode"], "list")
        self.assertEqual(st_list["localStorageSnapshot"].get("bc_hub_view_mode"), "list")
        self.assertEqual(len(st_list["listReleases"]), 3)

        # ⭐ Favorites view uses flat single-track table (hides viewModeSwitcher & ISO weeks); unlistened/all preserve List View
        st_starred = s.act("click_filter", filter="starred")
        self.assertFalse(st_starred["viewModeSwitcherVisible"])
        self.assertEqual({r["releaseId"] for r in st_starred["playlistTrackRows"]}, {1})

        st_all = s.act("click_filter", filter="all")
        self.assertTrue(st_all["viewModeSwitcherVisible"])
        self.assertEqual(st_all["browseViewMode"], "list")
        self.assertEqual(len(st_all["listReleases"]), 3)

        # Reload restores List View from localStorage
        s2 = self._new_session(initial_storage=st_list["localStorageSnapshot"])
        self.assertEqual(s2.state["browseViewMode"], "list")
        self.assertEqual(len(s2.state["listReleases"]), 3)

        # Switch back to Card View
        st_card = s2.act("click_view_card")
        self.assertEqual(st_card["browseViewMode"], "card")
        self.assertEqual(st_card["localStorageSnapshot"].get("bc_hub_view_mode"), "card")
        self.assertEqual(len(st_card["listReleases"]), 0)

    def test_release_list_view_multi_expand_week_toggle_degraded_zero_fetch_and_session_lifecycle(self):
        s = self._new_session()
        st = s.act("click_view_list")

        # All Releases start collapsed; Degraded Release (3) is non-expandable with no chevron
        by_id = {r["id"]: r for r in st["listReleases"]}
        self.assertFalse(by_id[1]["isExpanded"])
        self.assertTrue(by_id[1]["isExpandable"])
        self.assertTrue(by_id[1]["hasExpandButton"])
        self.assertFalse(by_id[3]["isExpandable"])
        self.assertFalse(by_id[3]["hasExpandButton"])
        self.assertTrue(by_id[3]["hasDegradedBadge"])

        # Clicking Degraded Release header selects it but never expands it
        st = s.act("click_list_header", releaseId=3)
        by_id = {r["id"]: r for r in st["listReleases"]}
        self.assertFalse(by_id[3]["isExpanded"])
        self.assertEqual(len(by_id[3]["tracks"]), 0)

        # Expand Release 1 and Release 2 simultaneously
        st = s.act("click_list_header", releaseId=1)
        st = s.act("click_list_header", releaseId=2)
        by_id = {r["id"]: r for r in st["listReleases"]}
        self.assertTrue(by_id[1]["isExpanded"])
        self.assertTrue(by_id[2]["isExpanded"])

        # Legacy single-track Release 2 surfaces release-level BPM/Key on expanded track row
        self.assertEqual(by_id[2]["tracks"][0]["bpmText"], "136")
        self.assertEqual(by_id[2]["tracks"][0]["k1Text"], "5A")

        # Release 1 tracks appear in canonical track_num order (1 then 2), omit Release title column, show unanalyzed prompt
        r1_tracks = by_id[1]["tracks"]
        self.assertEqual([t["trackNum"] for t in r1_tracks], [1, 2])
        self.assertIn("Opening Pulse", r1_tracks[0]["text"])
        self.assertNotIn("On Board 10", r1_tracks[0]["text"])
        self.assertIn("點擊播放／分析", r1_tracks[0]["placeholderText"])

        # Per-week Expand All / Collapse All toggles all expandable Releases in 2026-W40
        self.assertIn("收合", st["weekExpandButtons"].get("2026-W40", ""))
        st_collapsed = s.act("click_week_expand_all", week="2026-W40")
        by_id = {r["id"]: r for r in st_collapsed["listReleases"]}
        self.assertFalse(by_id[1]["isExpanded"])
        self.assertFalse(by_id[2]["isExpanded"])

        st_expanded = s.act("click_week_expand_all", week="2026-W40")
        by_id = {r["id"]: r for r in st_expanded["listReleases"]}
        self.assertTrue(by_id[1]["isExpanded"])
        self.assertTrue(by_id[2]["isExpanded"])
        self.assertFalse(by_id[3]["isExpanded"])

        # Expanding Releases triggers ZERO audio proxy requests!
        proxy_calls = [e for e in st_expanded["fetchLog"] if "stream-proxy" in e["url"]]
        self.assertEqual(len(proxy_calls), 0)

        # Cover play button starts playback, syncs icon to pause, and clicking again pauses instead of restarting
        st_cov_play = s.act("click_list_cover_play", releaseId=2)
        self.assertFalse(st_cov_play["audioPaused"])
        self.assertEqual({r["id"]: r for r in st_cov_play["listReleases"]}[2]["coverPlayIcon"], "⏸")
        st_cov_pause = s.act("click_list_cover_play", releaseId=2)
        self.assertTrue(st_cov_pause["audioPaused"])
        self.assertEqual({r["id"]: r for r in st_cov_pause["listReleases"]}[2]["coverPlayIcon"], "▶")

        # Reload resets expanded state (session-memory only)
        s2 = self._new_session(initial_storage=st_expanded["localStorageSnapshot"])
        self.assertTrue(all(not r["isExpanded"] for r in s2.state["listReleases"]))

        # Continuous playback advancing to next Active Release does NOT force-expand it
        s2.act("click_list_header", releaseId=2)
        s2.act("click_list_track", releaseId=2, trackIndex=0)
        st_adv = s2.act("click_next")
        by_id2 = {r["id"]: r for r in st_adv["listReleases"]}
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
        r1 = [r for r in st["listReleases"] if r["id"] == 1][0]
        t_opening = [t for t in r1["tracks"] if t["origIdx"] == 1][0]
        self.assertEqual(t_opening["bpmText"], "128")
        self.assertEqual(t_opening["k1Text"], "8A")
        self.assertFalse(t_opening["hasK2Pill"])
        self.assertIn("10B", t_opening["k1Tooltip"])
        self.assertTrue(t_opening["hasWaveform"])

        # Toggle global key notation -> primary KEY updates live to shorthand Musical (Am) and tooltip keeps alternate ref
        st_mus = s.act("toggle_key_notation")
        r1_mus = [r for r in st_mus["listReleases"] if r["id"] == 1][0]
        t_mus = [t for t in r1_mus["tracks"] if t["origIdx"] == 1][0]
        self.assertEqual(t_mus["k1Text"], "Am")
        self.assertIn("D (10B)", t_mus["k1Tooltip"])

        # SYS-05: Global Enter shortcut is removed (mouse click still expands/collapses)
        st_up = s.act("press_key", key="ArrowUp")
        r2_sel = [r for r in st_up["listReleases"] if r["id"] == 2][0]
        self.assertTrue(r2_sel["isSelectedHighlight"])
        self.assertFalse(r2_sel["isExpanded"])

        st_enter_noop = s.act("press_key", key="Enter")
        r2_after_enter = [r for r in st_enter_noop["listReleases"] if r["id"] == 2][0]
        self.assertFalse(r2_after_enter["isExpanded"])
        self.assertFalse(r2_after_enter["isActiveHighlight"])

        st_click_expand = s.act("click_list_expand", releaseId=2)
        self.assertTrue([r for r in st_click_expand["listReleases"] if r["id"] == 2][0]["isExpanded"])
        st_click_collapse = s.act("click_list_expand", releaseId=2)
        self.assertFalse([r for r in st_click_collapse["listReleases"] if r["id"] == 2][0]["isExpanded"])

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
        r1 = [r for r in st["listReleases"] if r["id"] == 1][0]
        t0_ops_init = r1["tracks"][0]["miniWaveformDrawOps"]
        t1_ops_init = r1["tracks"][1]["miniWaveformDrawOps"]
        self.assertGreater(t0_ops_init, 0)
        self.assertGreater(t1_ops_init, 0)

        # Clicking inactive Track 1 while duration is initially NaN defers seek until loadedmetadata
        s.act("set_duration", duration=None)
        st_pending = s.act("click_list_waveform", releaseId=1, trackIndex=1, pct=0.5)
        self.assertFalse(st_pending["audioPaused"])
        t1_ops_before_meta = [r for r in st_pending["listReleases"] if r["id"] == 1][0]["tracks"][1]["miniWaveformDrawOps"]
        st_loaded = s.act("dispatch_loadedmetadata", duration=200)
        self.assertAlmostEqual(st_loaded["audioCurrentTime"], 100.0, delta=2.0)
        t1_ops_after_meta = [r for r in st_loaded["listReleases"] if r["id"] == 1][0]["tracks"][1]["miniWaveformDrawOps"]
        self.assertGreater(t1_ops_after_meta, t1_ops_before_meta)

        # Clicking active Track 1 mini waveform at 25% seeks directly to ~50s
        st_seek2 = s.act("click_list_waveform", releaseId=1, trackIndex=1, pct=0.25)
        self.assertAlmostEqual(st_seek2["audioCurrentTime"], 50.0, delta=2.0)

        r1_before = [r for r in st_seek2["listReleases"] if r["id"] == 1][0]
        t0_ops_before = r1_before["tracks"][0]["miniWaveformDrawOps"]
        t1_ops_before = r1_before["tracks"][1]["miniWaveformDrawOps"]

        # Advancing time updates ONLY the active Track 1 playhead canvas, leaving inactive Track 0 untouched
        st_after = s.act("advance_time", ms=600)
        r1_after = [r for r in st_after["listReleases"] if r["id"] == 1][0]
        self.assertGreater(r1_after["tracks"][1]["miniWaveformDrawOps"], t1_ops_before)
        self.assertEqual(r1_after["tracks"][0]["miniWaveformDrawOps"], t0_ops_before)

        # Off-screen active track invalidates wfDrawn on track switch so scrolling back clears ghost playhead
        st_off = s.act("trigger_waveform_intersect", releaseId=1, trackIndex=1, isIntersecting=False)
        t1_ops_off = [r for r in st_off["listReleases"] if r["id"] == 1][0]["tracks"][1]["miniWaveformDrawOps"]
        st_switched = s.act("click_list_track", releaseId=1, trackIndex=0)
        t1_ops_after_switch = [r for r in st_switched["listReleases"] if r["id"] == 1][0]["tracks"][1]["miniWaveformDrawOps"]
        self.assertEqual(t1_ops_after_switch, t1_ops_off)
        st_back_in_view = s.act("trigger_waveform_intersect", releaseId=1, trackIndex=1, isIntersecting=True)
        t1_ops_back = [r for r in st_back_in_view["listReleases"] if r["id"] == 1][0]["tracks"][1]["miniWaveformDrawOps"]
        self.assertGreater(t1_ops_back, t1_ops_off)

        # Off-screen canvas also invalidates on window resize and redraws when scrolled back in
        s.act("trigger_waveform_intersect", releaseId=1, trackIndex=1, isIntersecting=False)
        s.act("resize_window", width=1440, height=900)
        st_resized_back = s.act("trigger_waveform_intersect", releaseId=1, trackIndex=1, isIntersecting=True)
        t1_ops_resized = [r for r in st_resized_back["listReleases"] if r["id"] == 1][0]["tracks"][1]["miniWaveformDrawOps"]
        self.assertGreater(t1_ops_resized, t1_ops_back)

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

        self.assertEqual(len(st["listReleases"]), 22)
        self.assertTrue(all(r["isExpanded"] for r in st["listReleases"]))
        self.assertEqual(len([e for e in st["fetchLog"] if "stream-proxy" in e["url"]]), 0)

        # IntersectionObserver lazy gating: only first 4 visible rows drawn; remaining 18 off-screen rows skipped
        drawn_releases = [r for r in st["listReleases"] if r["tracks"][0]["miniWaveformDrawOps"] > 0]
        undrawn_releases = [r for r in st["listReleases"] if r["tracks"][0]["miniWaveformDrawOps"] == 0]
        self.assertEqual(len(drawn_releases), 4)
        self.assertEqual(len(undrawn_releases), 18)

        # Scrolling an off-screen Release into view triggers lazy draw for that row only
        offscreen_id = undrawn_releases[0]["id"]
        still_offscreen_id = undrawn_releases[1]["id"]
        st_scrolled = s.act("trigger_waveform_intersect", releaseId=offscreen_id, trackIndex=0, isIntersecting=True)
        by_id = {r["id"]: r for r in st_scrolled["listReleases"]}
        self.assertGreater(by_id[offscreen_id]["tracks"][0]["miniWaveformDrawOps"], 0)
        self.assertEqual(by_id[still_offscreen_id]["tracks"][0]["miniWaveformDrawOps"], 0)

        # Playing the first visible Release and advancing time only redraws the active row (isolated & throttled)
        active_id = drawn_releases[0]["id"]
        static_visible_id = drawn_releases[1]["id"]
        s.act("click_list_track", releaseId=active_id, trackIndex=0)
        st_play_start = s.act("advance_time", ms=100)
        by_id_start = {r["id"]: r for r in st_play_start["listReleases"]}
        active_ops_start = by_id_start[active_id]["tracks"][0]["miniWaveformDrawOps"]
        static_ops_start = by_id_start[static_visible_id]["tracks"][0]["miniWaveformDrawOps"]

        st_play_later = s.act("advance_time", ms=1000)
        by_id_later = {r["id"]: r for r in st_play_later["listReleases"]}
        self.assertGreater(by_id_later[active_id]["tracks"][0]["miniWaveformDrawOps"], active_ops_start)
        self.assertEqual(by_id_later[static_visible_id]["tracks"][0]["miniWaveformDrawOps"], static_ops_start)
        self.assertEqual(by_id_later[still_offscreen_id]["tracks"][0]["miniWaveformDrawOps"], 0)
