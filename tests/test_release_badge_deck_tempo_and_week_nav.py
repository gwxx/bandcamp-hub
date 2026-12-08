import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession, make_mock_httpx_client_factory


WF_SAMPLE = {"low": [120, 180, 200, 140], "mid": [90, 130, 150, 110], "high": [50, 80, 90, 60]}


class TestReleaseBadgeDeckTempoAndWeekNav(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_spec_suite.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        # Release 1: Multi-track Complete (2/2)
        tracks_r1 = json.dumps([
            {
                "track_num": 1, "title": "Pulse One", "duration": 240,
                "stream_url": "https://stream.mock/r1_t1.mp3",
                "bpm": 128.0, "bpm_confidence": "high", "key1": "8A", "key1_confidence": "high",
                "key2": "10B", "key2_confidence": "medium", "waveform": WF_SAMPLE,
                "analysis_status": "complete",
            },
            {
                "track_num": 2, "title": "Pulse Two", "duration": 260,
                "stream_url": "https://stream.mock/r1_t2.mp3",
                "bpm": 132.0, "bpm_confidence": "high", "key1": "9A", "key1_confidence": "high",
                "waveform": WF_SAMPLE, "analysis_status": "complete",
            },
        ])
        # Release 2: Multi-track Partial (1/2)
        tracks_r2 = json.dumps([
            {
                "track_num": 1, "title": "Half Analyzed A", "duration": 210,
                "stream_url": "https://stream.mock/r2_t1.mp3",
                "bpm": 134.0, "bpm_confidence": "high", "key1": "5A", "key1_confidence": "high",
                "waveform": WF_SAMPLE, "analysis_status": "complete",
            },
            {
                "track_num": 2, "title": "Unanalyzed B", "duration": 225,
                "stream_url": "https://stream.mock/r2_t2.mp3",
            },
        ])
        # Release 3: Multi-track Failed (0/2)
        tracks_r3 = json.dumps([
            {
                "track_num": 1, "title": "Broken A", "duration": 180,
                "stream_url": "https://stream.mock/r3_t1.mp3",
                "analysis_status": "failed",
            },
            {
                "track_num": 2, "title": "Broken B", "duration": 190,
                "stream_url": "https://stream.mock/r3_t2.mp3",
                "analysis_status": "failed",
            },
        ])
        # Release 4: Multi-track Unanalyzed (0/2)
        tracks_r4 = json.dumps([
            {"track_num": 1, "title": "Fresh A", "duration": 200, "stream_url": "https://stream.mock/r4_t1.mp3"},
            {"track_num": 2, "title": "Fresh B", "duration": 205, "stream_url": "https://stream.mock/r4_t2.mp3"},
        ])
        # Release 5: Single-track Complete (1/1)
        tracks_r5 = json.dumps([
            {
                "track_num": 1, "title": "Solo Anthem", "duration": 290,
                "stream_url": "https://stream.mock/r5_t1.mp3",
                "bpm": 140.0, "bpm_confidence": "high", "key1": "11B", "key1_confidence": "high",
                "waveform": WF_SAMPLE, "analysis_status": "complete",
            },
        ])

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (1, 'https://bc.test/album/1', 'Complete EP', 'Artist One', '2026-W49', 0, 1, 'https://stream.mock/r1_t1.mp3', ?, 128.0, '8A', '2026-12-01', '2026-12-01');""",
                (tracks_r1,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (2, 'https://bc.test/album/2', 'Partial EP', 'Artist Two', '2026-W49', 0, 0, 'https://stream.mock/r2_t1.mp3', ?, 134.0, '5A', '2026-12-02', '2026-12-02');""",
                (tracks_r2,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (3, 'https://bc.test/album/3', 'Failed EP', 'Artist Three', '2026-W48', 0, 0, 'https://stream.mock/r3_t1.mp3', ?, NULL, NULL, '2026-11-25', '2026-11-25');""",
                (tracks_r3,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (4, 'https://bc.test/album/4', 'Fresh EP', 'Artist Four', '2026-W48', 0, 0, 'https://stream.mock/r4_t1.mp3', ?, NULL, NULL, '2026-11-24', '2026-11-24');""",
                (tracks_r4,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (5, 'https://bc.test/album/5', 'Solo Single', 'Artist Five', '2026-W01', 0, 0, 'https://stream.mock/r5_t1.mp3', ?, 140.0, '11B', '2026-01-01', '2026-01-01');""",
                (tracks_r5,),
            )
            # Release 6: Degraded Release with legacy bpm/key columns populated
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (6, 'https://bc.test/album/6', 'Vinyl Only LP', 'Artist Six', '2026-W01', 0, 1, '', '[]', 125.0, '4A', '2026-01-02', '2026-01-02');"""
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

    # --- Ticket 01: Release Header Analysis Completeness Cleanup & Multi-Track BPM Isolation ---

    def test_release_headers_omit_bpm_and_key_across_card_and_list_views(self):
        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        st_card = s.act("click_view_card")
        cards_by_id = {c["id"]: c for c in st_card["cards"]}

        # Multi-track complete: shows '2/2' only, NEVER representative BPM/Key (128 / 8A)
        self.assertEqual(cards_by_id[1]["completenessState"], "complete")
        self.assertEqual(cards_by_id[1]["completenessText"], "2/2")
        self.assertNotIn("128", cards_by_id[1]["completenessText"])
        self.assertNotIn("8A", cards_by_id[1]["completenessText"])
        # Per-track inline metadata remains intact
        self.assertIn("128", cards_by_id[1]["tracks"][0]["inlineMetaText"])
        self.assertIn("8A", cards_by_id[1]["tracks"][0]["inlineMetaText"])
        self.assertIn("132", cards_by_id[1]["tracks"][1]["inlineMetaText"])
        self.assertIn("9A", cards_by_id[1]["tracks"][1]["inlineMetaText"])

        # Multi-track partial: shows '1/2' only, NEVER 134 / 5A
        self.assertEqual(cards_by_id[2]["completenessState"], "partial")
        self.assertEqual(cards_by_id[2]["completenessText"], "1/2")
        self.assertNotIn("134", cards_by_id[2]["completenessText"])
        self.assertNotIn("5A", cards_by_id[2]["completenessText"])

        # Failed: shows '0/2'
        self.assertEqual(cards_by_id[3]["completenessState"], "failed")
        self.assertEqual(cards_by_id[3]["completenessText"], "0/2")

        # Unanalyzed: dot only, no '0/2'
        self.assertEqual(cards_by_id[4]["completenessState"], "unanalyzed")
        self.assertEqual(cards_by_id[4]["completenessText"], "")

        # Single-track complete: header still omits BPM/Key (shows '1/1'), inline track row shows 140 / 11B
        self.assertEqual(cards_by_id[5]["completenessState"], "complete")
        self.assertEqual(cards_by_id[5]["completenessText"], "1/1")
        self.assertNotIn("140", cards_by_id[5]["completenessText"])
        self.assertNotIn("11B", cards_by_id[5]["completenessText"])
        self.assertIn("140", cards_by_id[5]["tracks"][0]["inlineMetaText"])
        self.assertIn("11B", cards_by_id[5]["tracks"][0]["inlineMetaText"])

        # Degraded Release (0 playable tracks): dot only (NEVER '0/0', NEVER legacy '125' / '4A')
        self.assertEqual(cards_by_id[6]["completenessState"], "unanalyzed")
        self.assertEqual(cards_by_id[6]["completenessText"], "")
        self.assertNotIn("0/0", cards_by_id[6]["completenessText"])
        self.assertNotIn("125", cards_by_id[6]["completenessText"])
        self.assertNotIn("4A", cards_by_id[6]["completenessText"])

        # Toggle key notation to Musical: per-track inline updates to 'Am', Release headers remain untouched
        st_mus = s.act("toggle_key_notation")
        mus_cards = {c["id"]: c for c in st_mus["cards"]}
        self.assertEqual(mus_cards[1]["completenessText"], "2/2")
        self.assertIn("Am", mus_cards[1]["tracks"][0]["inlineMetaText"])

        # Switch to Release List View and verify identical header badge contract
        st_list = s.act("click_view_list")
        list_by_id = {r["id"]: r for r in st_list["listReleases"]}
        self.assertEqual(list_by_id[1]["completenessText"], "2/2")
        self.assertNotIn("128", list_by_id[1]["headerText"])
        self.assertNotIn("Am", list_by_id[1]["headerText"])
        self.assertEqual(list_by_id[2]["completenessText"], "1/2")
        self.assertNotIn("134", list_by_id[2]["headerText"])
        self.assertEqual(list_by_id[3]["completenessText"], "0/2")
        self.assertEqual(list_by_id[4]["completenessText"], "")
        self.assertEqual(list_by_id[5]["completenessText"], "1/1")
        self.assertNotIn("140", list_by_id[5]["headerText"])
        self.assertEqual(list_by_id[6]["completenessState"], "unanalyzed")
        self.assertEqual(list_by_id[6]["completenessText"], "")
        self.assertNotIn("0/0", list_by_id[6]["headerText"])
        self.assertNotIn("125", list_by_id[6]["headerText"])

        # Expanding Release 1 in List View shows per-track Base BPM & single primary Key in active notation (with alt in tooltip)
        st_exp = s.act("click_list_expand", releaseId=1)
        r1_exp = {r["id"]: r for r in st_exp["listReleases"]}[1]
        self.assertEqual(r1_exp["tracks"][0]["bpmText"], "128")
        self.assertEqual(r1_exp["tracks"][0]["k1Text"], "Am")
        self.assertFalse(r1_exp["tracks"][0]["hasK2Pill"])
        self.assertIn("10B (D major)", r1_exp["tracks"][0]["k1Tooltip"])

    @patch("httpx.AsyncClient")
    def test_multitrack_unanalyzed_track_does_not_inherit_release_bpm_in_controls(self, mock_client_cls):
        # Delay worker analysis so Track 1 of Release 2 remains unanalyzed while inspected
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[502])
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={"delayMs": 50},
        )
        # Play unanalyzed Track 1 of Release 2 (whose Release.bpm is 134.0 from Track 0)
        st = s.act("click_track", releaseId=2, trackIndex=1)
        st = s.act("advance_time", ms=150)

        self.assertIn("-- BPM", st["dockBpmText"])
        self.assertNotIn("134", st["dockBpmText"])
        self.assertEqual(st["baseBpmText"], "--")
        # Analyze button text and tooltip must stay strictly Track-level (never stale Release wording)
        self.assertEqual(st["analyzeBtnText"], "分析目前播放曲目 BPM")
        self.assertNotIn("Release", st["analyzeBtnTooltip"])
        self.assertIn("曲目", st["analyzeBtnTooltip"])

        # Full catalog CSV export preserves Degraded Release legacy BPM/Key fallback
        csv_resp = self.client.get("/api/export/csv?filter=all&key_notation=camelot")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("(No preview tracks)", csv_resp.text)
        self.assertIn(",125.0,4A,", csv_resp.text)

    # --- Ticket 02: Floating Deck Mini Pill Interactive Time Scrubber ---

    def test_mini_pill_interactive_scrubber_click_drag_no_drag_isolation_and_tooltip_flip(self):
        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        s.act("click_card", releaseId=1)
        s.act("set_duration", duration=240)
        s.act("dispatch_loadedmetadata", duration=240)
        st_mini = s.act("click_deck_minimize")

        self.assertTrue(st_mini["deckMiniPillVisible"])
        self.assertTrue(st_mini["miniProgressNoDrag"])
        # Shows elapsed / duration
        self.assertEqual(st_mini["miniTimeText"], "0:00 / 4:00")

        # Drag Mini Pill to a known middle coordinate first via non-scrubber chrome
        st_moved = s.act("drag_deck", targetId="deck-mini-pill", startX=1000, startY=740, endX=500, endY=400)
        saved_pos = dict(st_moved["deckPosition"])

        # Click on Mini Pill progress bar at 50% -> jumps to 120s WITHOUT moving window!
        st_click = s.act("click_mini_progress", pct=0.5)
        self.assertAlmostEqual(st_click["audioCurrentTime"], 120.0, delta=0.5)
        self.assertEqual(st_click["miniTimeText"], "2:00 / 4:00")
        self.assertEqual(st_click["miniProgressFillWidth"], "50%")
        self.assertEqual(st_click["deckPosition"]["left"], saved_pos["left"])
        self.assertEqual(st_click["deckPosition"]["top"], saved_pos["top"])

        # Pause playback, then drag Mini Pill progress bar from 25% to 75% -> stays paused, seeks to 180s, does NOT move window!
        s.act("click_mini_play_pause")
        st_drag = s.act("drag_mini_progress", startPct=0.25, endPct=0.75)
        self.assertTrue(st_drag["audioPaused"])
        self.assertAlmostEqual(st_drag["audioCurrentTime"], 180.0, delta=0.5)
        self.assertEqual(st_drag["miniTimeText"], "3:00 / 4:00")
        self.assertEqual(st_drag["deckPosition"]["left"], saved_pos["left"])
        self.assertEqual(st_drag["deckPosition"]["top"], saved_pos["top"])

        # Keyboard seek shortcut in Mini Pill mode syncs progress & time readout
        st_key = s.act("press_key", key="1")
        self.assertAlmostEqual(st_key["audioCurrentTime"], 80.0, delta=0.5)
        self.assertEqual(st_key["miniTimeText"], "1:20 / 4:00")

        # Hover shows time preview tooltip above rail when plenty of clearance exists
        st_hover = s.act("hover_mini_progress", pct=0.25)
        self.assertTrue(st_hover["miniHoverTooltipVisible"])
        self.assertEqual(st_hover["miniHoverTooltipText"], "1:00")
        self.assertEqual(st_hover["miniHoverTooltipPlacement"], "top")

        # Drag Mini Pill to top edge of viewport -> hover tooltip flips below rail to prevent clipping
        s.act("drag_deck", targetId="deck-mini-pill", startX=saved_pos["left"] + 20, startY=saved_pos["top"] + 10, endX=saved_pos["left"] + 20, endY=10)
        st_top_hover = s.act("hover_mini_progress", pct=0.5)
        self.assertTrue(st_top_hover["miniHoverTooltipVisible"])
        self.assertEqual(st_top_hover["miniHoverTooltipText"], "2:00")
        self.assertEqual(st_top_hover["miniHoverTooltipPlacement"], "bottom")

        # Mouseleave hides tooltip
        st_leave = s.act("hover_mini_progress", pct=0.5, leave=True)
        self.assertFalse(st_leave["miniHoverTooltipVisible"])

    def test_mini_pill_scrubber_guards_unloaded_duration(self):
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={"deferAudioMetadata": True},
        )
        s.act("click_card", releaseId=1)
        s.act("click_deck_minimize")

        # Duration is NaN -> clicking, dragging, or hovering must be ignored cleanly
        st_click = s.act("click_mini_progress", pct=0.5)
        self.assertEqual(st_click["audioCurrentTime"], 0)
        st_drag = s.act("drag_mini_progress", startPct=0.1, endPct=0.8)
        self.assertEqual(st_drag["audioCurrentTime"], 0)
        st_hover = s.act("hover_mini_progress", pct=0.5)
        self.assertFalse(st_hover["miniHoverTooltipVisible"])

        # Once metadata loads, elapsed / duration updates immediately and seeking works
        st_ready = s.act("dispatch_loadedmetadata", duration=200)
        self.assertEqual(st_ready["miniTimeText"], "0:00 / 3:20")
        st_seek = s.act("click_mini_progress", pct=0.5)
        self.assertAlmostEqual(st_seek["audioCurrentTime"], 100.0, delta=0.5)
        self.assertEqual(st_seek["miniTimeText"], "1:40 / 3:20")

    # --- Ticket 03: Unified Floating Deck Tempo & BPM Panel ---

    @patch("httpx.AsyncClient")
    def test_unified_tempo_bpm_panel_single_entry_smart_tabs_mutual_exclusion_and_esc(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[502])
        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})

        # Play analyzed Track 0 of Release 1 (128 BPM / 8A)
        st = s.act("click_card", releaseId=1)
        # Standalone Tempo button, legacy separate drawer, and two-step save button are gone
        self.assertFalse(st["hasStandaloneTempoBtn"])
        self.assertFalse(st["hasLegacyTempoDrawer"])
        self.assertFalse(st["hasLegacySaveStagedBtn"])
        # At 1.00x native speed: concise '128 BPM' without '(1.00x)' in both Deck & Mini Pill
        self.assertEqual(st["dockBpmText"], "128 BPM")
        self.assertFalse(st["dockBpmPitched"])
        self.assertEqual(st["miniMetaText"], "128 BPM · 8A")
        self.assertEqual(st["bpmToggleChevron"], "▾")

        # Opening from closed on an analyzed Track defaults to 'tempo' tab
        st_open = s.act("click_bpm_toggle")
        self.assertTrue(st_open["bpmPanelOpen"])
        self.assertEqual(st_open["bpmPanelActiveTab"], "tempo")
        self.assertTrue(st_open["bpmTempoTabVisible"])
        self.assertFalse(st_open["bpmCalibrateTabVisible"])
        self.assertEqual(st_open["bpmToggleChevron"], "▴")

        # Pitch adjustment updates Effective BPM readout with highlight & NEVER writes to database
        patch_before = [f for f in st_open["fetchLog"] if f["method"] == "PATCH"]
        st_pitched = s.act("set_pitch", value=1.05)
        patch_after = [f for f in st_pitched["fetchLog"] if f["method"] == "PATCH"]
        self.assertEqual(len(patch_after), len(patch_before))
        self.assertEqual(st_pitched["dockBpmText"], "134.4 BPM (1.05x)")
        self.assertTrue(st_pitched["dockBpmPitched"])
        self.assertEqual(st_pitched["miniMetaText"], "134.4 BPM (1.05x) · 8A")
        self.assertIn("128", st_pitched["bpmToggleTooltip"])
        self.assertIn("1.05x", st_pitched["bpmToggleTooltip"])

        # Reset back to 1.0x restores concise format; +1/-1 BPM pitch nudge adjusts playbackRate with zero DB writes
        st_reset = s.act("click_pitch_reset")
        self.assertEqual(st_reset["dockBpmText"], "128 BPM")
        self.assertFalse(st_reset["dockBpmPitched"])
        st_nudge_up = s.act("click_pitch_nudge", delta=1)
        self.assertGreater(st_nudge_up["audioPlaybackRate"], 1.0)
        self.assertEqual(len([f for f in st_nudge_up["fetchLog"] if f["method"] == "PATCH"]), len(patch_before))
        s.act("click_pitch_nudge", delta=-1)
        s.act("click_pitch_reset")

        # Pressing Escape while focused inside #bpm-panel controls (slider / checkbox / input) closes #bpm-panel cleanly
        for ctrl_id in ("bpm-pitch-slider", "tempo-key-lock"):
            s.act("focus_element", id=ctrl_id)
            st_esc_ctrl = s.act("press_key", key="Escape")
            self.assertFalse(st_esc_ctrl["bpmPanelOpen"])
            self.assertTrue(st_esc_ctrl["dockOpen"])
            s.act("click_bpm_toggle")
        s.act("click_tempo_tab", tab="calibrate")
        s.act("focus_element", id="custom-bpm-input")
        st_esc_input = s.act("press_key", key="Escape")
        self.assertFalse(st_esc_input["bpmPanelOpen"])
        self.assertTrue(st_esc_input["dockOpen"])
        s.act("click_bpm_toggle")

        # Mutual exclusion: opening Key editor closes unified Tempo & BPM panel and vice versa
        st_key = s.act("click_key_editor_toggle")
        self.assertTrue(st_key["keyEditorOpen"])
        self.assertFalse(st_key["bpmPanelOpen"])
        self.assertEqual(st_key["bpmToggleChevron"], "▾")

        st_reopen = s.act("click_bpm_toggle")
        self.assertTrue(st_reopen["bpmPanelOpen"])
        self.assertFalse(st_reopen["keyEditorOpen"])

        # Tiered Esc: settings menu -> unified inline panel -> player dock
        s.act("click_deck_settings")
        st_e1 = s.act("press_key", key="Escape")
        self.assertFalse(st_e1["deckSettingsOpen"])
        self.assertTrue(st_e1["bpmPanelOpen"])
        self.assertTrue(st_e1["dockOpen"])

        st_e2 = s.act("press_key", key="Escape")
        self.assertFalse(st_e2["bpmPanelOpen"])
        self.assertTrue(st_e2["dockOpen"])

        # Switch to unanalyzed Track 1 of Release 2 -> opening panel defaults to 'calibrate' tab!
        s.act("click_track", releaseId=2, trackIndex=1)
        s.act("advance_time", ms=100)
        st_un = s.act("click_bpm_toggle")
        self.assertTrue(st_un["bpmPanelOpen"])
        self.assertEqual(st_un["bpmPanelActiveTab"], "calibrate")
        self.assertTrue(st_un["bpmCalibrateTabVisible"])
        self.assertFalse(st_un["bpmTempoTabVisible"])
        self.assertEqual(st_un["dockBpmText"], "-- BPM")

    def test_unified_panel_calibrate_tab_immediate_lock_tap_preview_and_apply(self):
        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        s.act("click_card", releaseId=1)
        s.act("click_bpm_toggle")
        st_cal = s.act("click_tempo_tab", tab="calibrate")
        self.assertEqual(st_cal["bpmPanelActiveTab"], "calibrate")
        self.assertEqual(st_cal["customBpmInputValue"], "128")

        # Tap Tempo (global T key on calibrate tab): updates preview input ONLY without writing DB!
        patch_before_tap = [f for f in st_cal["fetchLog"] if f["method"] == "PATCH"]
        s.act("press_key", key="t")
        s.act("advance_time", ms=500)
        st_tap = s.act("press_key", key="t")
        patch_after_tap = [f for f in st_tap["fetchLog"] if f["method"] == "PATCH"]
        self.assertEqual(len(patch_after_tap), len(patch_before_tap))
        self.assertEqual(st_tap["customBpmInputValue"], "120")
        self.assertEqual(st_tap["dockBpmText"], "128 BPM")

        # Clicking Apply persists & locks 120 BPM in one step
        st_apply = s.act("click_apply_custom_bpm")
        patch_after_apply = [f for f in st_apply["fetchLog"] if f["method"] == "PATCH"]
        self.assertEqual(len(patch_after_apply), len(patch_before_tap) + 1)
        self.assertEqual(st_apply["dockBpmText"], "120 BPM")

        # Enter inside custom BPM input saves & locks WITHOUT bubbling to global Enter (must not expand List row)
        s.act("click_view_list")
        s.act("click_bpm_toggle")  # toggle closed/open check: ensure panel is open on calibrate
        if not s.act("click_bpm_toggle")["bpmPanelOpen"]:
            s.act("click_bpm_toggle")
        s.act("click_tempo_tab", tab="calibrate")
        st_enter = s.act("set_custom_bpm_input", value="126.5", submitEnter=True)
        self.assertEqual(st_enter["dockBpmText"], "126.5 BPM")
        self.assertEqual(st_enter["customBpmInputValue"], "126.5")
        r1_list_state = {r["id"]: r for r in st_enter["listReleases"]}[1]
        self.assertFalse(r1_list_state["isExpanded"])

        # Pressing T inside custom BPM input fires Tap Tempo ONCE (must not double-fire via window keydown bubble)
        s.act("advance_time", ms=2500)
        st_input_t = s.act("set_custom_bpm_input", pressKey="t")
        self.assertEqual(st_input_t["tapTempoLabel"], "Tap (1)")

        # Pressing T while a top modal (Settings) is open over calibrate tab must be ignored
        s.act("open_settings")
        st_modal_t = s.act("press_key", key="t")
        self.assertEqual(st_modal_t["tapTempoLabel"], "Tap (1)")
        s.act("press_key", key="Escape")  # dismiss settings modal

        # Clicking Tap button directly also previews BPM without DB write
        s.act("advance_time", ms=2500)
        s.act("click_tap_tempo")
        s.act("advance_time", ms=500)
        st_btn_tap = s.act("click_tap_tempo")
        self.assertEqual(st_btn_tap["customBpmInputValue"], "120")

        # Pressing +1 / ÷2 saves & locks immediately as well
        st_plus = s.act("click_bpm_nudge", delta=1)
        self.assertEqual(st_plus["dockBpmText"], "127.5 BPM")

        # Minimizing to Mini Pill closes open inline panels so Escape closes Mini Pill in one step & T does not tap
        st_mini = s.act("click_deck_minimize")
        self.assertFalse(st_mini["bpmPanelOpen"])
        s.act("press_key", key="t")
        st_mini_esc = s.act("press_key", key="Escape")
        self.assertFalse(st_mini_esc["dockOpen"])

        # Pressing Escape while focused in Key Editor's <select> closes Key Editor cleanly without closing dock
        s.act("click_view_card")
        s.act("click_card", releaseId=1)
        s.act("click_deck_restore")
        s.act("click_key_editor_toggle")
        s.act("focus_element", id="deck-key-select")
        st_ke = s.act("press_key", key="Escape")
        self.assertFalse(st_ke["keyEditorOpen"])
        self.assertTrue(st_ke["dockOpen"])

    @patch("httpx.AsyncClient")
    def test_manual_reanalyze_respects_server_bpm_lock_and_guards_track_switch(self, mock_client_cls):
        # 1st=Track 0 locked re-analyze (200), 2nd=Track 0 mid-flight re-analyze (200), 3rd=Track 1 auto-analyze (502 so Track 1 stays unanalyzed)
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[200, 200, 502])
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={
                "delayMs": 120,
                "defaultResult": {
                    "bpm": 142.0,
                    "bpm_confidence": "high",
                    "key1": "8A",
                    "key1_confidence": "high",
                    "waveform": WF_SAMPLE,
                    "analysis_status": "complete",
                },
            },
        )
        # Lock Track 0 of Release 2 manually at 130 BPM
        s.act("click_card", releaseId=2)
        s.act("click_bpm_toggle")
        s.act("click_tempo_tab", tab="calibrate")
        st_locked = s.act("set_custom_bpm_input", value="130", submitEnter=True)
        self.assertEqual(st_locked["dockBpmText"], "130 BPM")

        # Re-analyze Track 0 (worker returns 142 BPM): server preserves bpm_locked=130 -> UI must stay 130 BPM!
        s.act("click_manual_analyze_btn")
        st_re = s.act("advance_time", ms=200)
        self.assertEqual(st_re["dockBpmText"], "130 BPM")
        self.assertEqual(st_re["baseBpmText"], "130")

        # Start manual analysis on Track 0, then switch to unanalyzed Track 1 mid-flight -> Track 1 must NOT leak Track 0's BPM!
        s.act("click_manual_analyze_btn")
        s.act("advance_time", ms=40)
        s.act("click_deck_track", trackIndex=1)
        st_switched = s.act("advance_time", ms=200)
        self.assertEqual(st_switched["dockBpmText"], "-- BPM")
        self.assertEqual(st_switched["baseBpmText"], "--")

    # --- Ticket 04: Complete ISO Week Date Range Layout ---

    def test_iso_week_sidebar_two_line_non_truncated_dates_and_responsive_headers(self):
        # Seed 105 releases into 2026-W49 to verify 3-digit counts alongside complete date range
        from app.database import get_db_connection
        with get_db_connection() as conn:
            for i in range(100, 203):
                conn.execute(
                    """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                       VALUES (?, ?, ?, 'Bulk Artist', '2026-W49', 0, 0, 'https://stream.mock/b.mp3', '[]', '2026-12-01', '2026-12-01');""",
                    (i, f"https://bc.test/album/{i}", f"Bulk Track {i}"),
                )
            conn.commit()

        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        st = s.act("click_view_list")

        # Left sidebar keeps slim 240px width (w-60)
        self.assertIn("w-60", st["sidebarClasses"])

        items_by_week = {item["week"]: item for item in st["sidebarWeekItems"]}
        self.assertIn("2026-W49", items_by_week)
        self.assertIn("2026-W01", items_by_week)

        # Standard week (2026-W49: 2026-11-30 ~ 2026-12-06) with 3-digit count '105/105'
        w49 = items_by_week["2026-W49"]
        self.assertTrue(w49["isTwoLine"])
        self.assertFalse(w49["hasTruncate"])
        self.assertEqual(w49["codeText"], "2026-W49")
        self.assertEqual(w49["datesText"], "11/30 ~ 12/06")
        self.assertIn("whitespace-nowrap", w49["datesClasses"])
        self.assertEqual(w49["title"], "2026-W49 (2026-11-30 ~ 2026-12-06)")
        self.assertEqual(w49["countText"], "105/105")
        self.assertIn("flex-shrink-0", w49["countClasses"])

        # Cross-year week (2026-W01: 2025-12-29 ~ 2026-01-04)
        w01 = items_by_week["2026-W01"]
        self.assertTrue(w01["isTwoLine"])
        self.assertFalse(w01["hasTruncate"])
        self.assertEqual(w01["datesText"], "12/29 ~ 01/04")
        self.assertEqual(w01["title"], "2026-W01 (2025-12-29 ~ 2026-01-04)")

        # Main-content week headers support flex-wrap and non-breaking full date range
        hdrs_by_week = {h["week"]: h for h in st["weekHeaders"]}
        self.assertIn("flex-wrap", hdrs_by_week["2026-W49"]["headerClasses"])
        self.assertEqual(hdrs_by_week["2026-W49"]["dateSpanText"], "(2026-11-30 ~ 2026-12-06)")
        self.assertIn("whitespace-nowrap", hdrs_by_week["2026-W49"]["dateSpanClasses"])

    # --- Ticket 05: Active ISO Week Indicator (Scroll-Spy & Sticky Week Headers) ---

    def test_active_iso_week_scroll_spy_click_lock_bottom_override_auto_follow_and_sticky_layering(self):
        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        # Configure 3 weeks vertically: W49 (80..980), W48 (1000..1800), W01 (1820..2020, short final section)
        # Set sidebar height to 100px so 3rd item (index 2, top=304) lies outside sidebar viewport (200..300)
        st = s.act(
            "set_mock_week_layout",
            weeks={
                "2026-W49": {"top": 80, "height": 900},
                "2026-W48": {"top": 1000, "height": 800},
                "2026-W01": {"top": 1820, "height": 200},
            },
            scrollHeight=2060,
            sidebarHeight=100,
        )

        # Sticky week header z-index contract: sticky top-[69px] z-20 strictly below z-40 header/banners and z-50 dock
        self.assertIn("z-40", st["topHeaderClasses"])
        self.assertIn("z-40", st["topBannersStackClasses"])
        self.assertIn("z-50", st["dockClasses"])
        for h in st["weekHeaders"]:
            self.assertIn("sticky", h["headerClasses"])
            self.assertIn("top-[69px]", h["headerClasses"])
            self.assertIn("z-20", h["headerClasses"])
            self.assertIn("scroll-mt-24", h["sectionClasses"])

        # At top of page: first week (2026-W49) is active with aria-current="true"
        self.assertEqual(st["activeSidebarWeek"], "2026-W49")
        self.assertEqual(st["activeSidebarWeeks"], ["2026-W49"])
        w49_item = [i for i in st["sidebarWeekItems"] if i["week"] == "2026-W49"][0]
        self.assertEqual(w49_item["ariaCurrent"], "true")

        # Scroll down into 2026-W48 -> Scroll-Spy switches active highlight to 2026-W48
        st_w48 = s.act("scroll_window", scrollY=960)
        self.assertEqual(st_w48["activeSidebarWeek"], "2026-W48")
        self.assertEqual(st_w48["activeSidebarWeeks"], ["2026-W48"])

        # Scroll near document bottom (scrollY=1260, scrollY+800=2060 >= scrollHeight-24):
        # short final week (2026-W01 at docTop=1820 -> rect.top=560 > reading line) STILL activates & auto-follows in sidebar!
        s.act("clear_scroll_log")
        st_bottom = s.act("scroll_window", scrollY=1260)
        self.assertEqual(st_bottom["activeSidebarWeek"], "2026-W01")
        sidebar_scrolls = [e for e in st_bottom["scrollLog"] if e["isSidebarWeek"] and e["id"] == "2026-W01"]
        self.assertGreaterEqual(len(sidebar_scrolls), 1)

        # Clicking 2026-W49 in sidebar highlights immediately & locks against intermediate W48 flicker during smooth scroll
        st_click = s.act("click_sidebar_week", week="2026-W49")
        self.assertEqual(st_click["activeSidebarWeek"], "2026-W49")
        st_mid = s.act("scroll_window", scrollY=960)
        self.assertEqual(st_mid["activeSidebarWeek"], "2026-W49")

        # User wheel event breaks click-lock immediately so manual scrolling resumes normal Scroll-Spy
        s.act("wheel_window")
        st_after_wheel = s.act("scroll_window", scrollY=960)
        self.assertEqual(st_after_wheel["activeSidebarWeek"], "2026-W48")

        # Subpixel landing tolerance: scroll-mt-24 landing at rect.top=97px (scrollY=903 for W48@1000) stays on 2026-W48
        st_subpx = s.act("scroll_window", scrollY=903)
        self.assertEqual(st_subpx["activeSidebarWeek"], "2026-W48")

        # View toggle (Card <-> List) and List expand/collapse re-evaluate active week cleanly
        st_list_toggle = s.act("click_view_list")
        self.assertEqual(st_list_toggle["activeSidebarWeek"], "2026-W48")
        st_list_exp = s.act("click_list_expand", releaseId=3)
        self.assertEqual(st_list_exp["activeSidebarWeek"], "2026-W48")
        s.act("click_view_card")

        # jumpToActiveReleaseCard syncs active week when jumping to an active release in another week
        s.act("click_card", releaseId=5)  # W01
        s.act("scroll_window", scrollY=0)  # scroll back to W49
        st_jump = s.act("click_dock_title")
        self.assertEqual(st_jump["activeSidebarWeek"], "2026-W01")

        # Keyboard navigation across week boundaries syncs active week
        s.act("scroll_window", scrollY=0)
        s.act("click_card", releaseId=2)  # select 2 (W49)
        s.act("press_key", key="ArrowDown")  # selects 1 (W49)
        st_kb = s.act("press_key", key="ArrowDown")  # crosses into 4 (W48)
        self.assertEqual(st_kb["activeSidebarWeek"], "2026-W48")

        # Switching to starred filter (only W49 and W01 remain) clears any active click-lock so subsequent scrolls follow Scroll-Spy
        s.act("click_sidebar_week", week="2026-W48")  # arms 650ms click-lock on W48
        s.act("scroll_window", scrollY=0)
        st_star = s.act("click_filter", filter="starred")
        self.assertEqual(st_star["activeSidebarWeek"], "2026-W49")
        # Scroll within the original 650ms window -> must NOT snap back to stale clicked W48!
        st_star_scroll = s.act("scroll_window", scrollY=1260)
        self.assertEqual(st_star_scroll["activeSidebarWeek"], "2026-W01")

        # Empty search result clears active week cleanly without error
        st_empty = s.act("set_search", query="NON_EXISTENT_XYZ_999")
        self.assertIsNone(st_empty["activeSidebarWeek"])
        self.assertEqual(st_empty["sidebarWeekItems"], [])

    def test_scroll_spy_recomputes_after_load_more_weeks(self):
        # Seed 14 distinct ISO Weeks so initial limit_weeks=12 renders Load More button
        from app.database import get_db_connection
        with get_db_connection() as conn:
            for wk_num in range(20, 34):
                wk = f"2025-W{wk_num:02d}"
                conn.execute(
                    """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                       VALUES (?, ?, ?, 'Archive Artist', ?, 0, 0, 'https://stream.mock/a.mp3', '[]', '2025-06-01', '2025-06-01');""",
                    (200 + wk_num, f"https://bc.test/album/{200 + wk_num}", f"Archive {wk}", wk),
                )
            conn.commit()

        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        st_before = s.act("click_filter", filter="all")
        self.assertEqual(len(st_before["sidebarWeekItems"]), 12)
        self.assertEqual(st_before["activeSidebarWeek"], "2026-W49")

        st_after = s.act("click_load_more")
        self.assertGreater(len(st_after["sidebarWeekItems"]), 12)
        self.assertEqual(st_after["activeSidebarWeek"], "2026-W49")


if __name__ == "__main__":
    unittest.main()
