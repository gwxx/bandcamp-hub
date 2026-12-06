import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient


def make_mock_httpx_client_factory(statuses=None, chunk_bytes=b"MOCK_MP3_BYTES"):
    queue = list(statuses) if statuses is not None else None

    def make_resp(code):
        r = MagicMock()
        r.status_code = code
        r.headers = {"Retry-After": "15"} if code == 429 else {}
        async def fake_chunks(chunk_size=65536):
            yield chunk_bytes
        r.aiter_bytes = fake_chunks
        return r

    class StreamCtx:
        def __init__(self, code):
            self._code = code
        async def __aenter__(self):
            return make_resp(self._code)
        async def __aexit__(self, *args):
            pass

    mock_client = MagicMock()
    mock_client.stream.side_effect = lambda m, u: StreamCtx(queue.pop(0) if queue else 200)

    class ClientCtx:
        async def __aenter__(self):
            return mock_client
        async def __aexit__(self, *args):
            pass

    return ClientCtx()


class DeckHarnessSession:
    """Drives index.html inside Node vm bridged to FastAPI TestClient with storage persistence."""

    def __init__(self, client: TestClient, initial_audition_history=None, initial_storage=None, mock_worker_config=None):
        self.client = client
        self._cmd_id = 0
        harness_path = Path(__file__).parent / "js_player_harness.js"
        self.proc = subprocess.Popen(
            ["node", str(harness_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        html = self.client.get("/").text
        self.state = self._send_cmd(
            {
                "type": "init",
                "html": html,
                "initialAuditionHistory": initial_audition_history,
                "initialStorage": initial_storage,
                "mockWorkerConfig": mock_worker_config,
            }
        )

    def _send_cmd(self, payload: dict) -> dict:
        self._cmd_id += 1
        cmd_id = self._cmd_id
        payload["cmdId"] = cmd_id
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

        while True:
            line = self.proc.stdout.readline()
            if not line:
                err = self.proc.stderr.read()
                raise RuntimeError(f"Node harness exited unexpectedly: {err}")
            msg = json.loads(line)
            if msg["type"] == "http_request":
                method = msg["method"]
                url = msg["url"]
                headers = msg.get("headers") or {}
                body = msg.get("body")
                resp = self.client.request(
                    method,
                    url,
                    content=body.encode("utf-8") if isinstance(body, str) else body,
                    headers=headers,
                )
                reply = {
                    "type": "http_response",
                    "rpcId": msg["rpcId"],
                    "status": resp.status_code,
                    "headers": dict(resp.headers),
                    "body": resp.content.decode("latin1") if "audio" in resp.headers.get("content-type", "") else resp.text,
                }
                self.proc.stdin.write(json.dumps(reply) + "\n")
                self.proc.stdin.flush()
            elif msg["type"] == "cmd_done" and msg["cmdId"] == cmd_id:
                self.state = msg["state"]
                return self.state
            elif msg["type"] == "cmd_error" and msg["cmdId"] == cmd_id:
                raise AssertionError(f"Player harness error: {msg['error']}")

    def act(self, action: str, **kwargs) -> dict:
        return self._send_cmd({"type": "action", "action": action, **kwargs})

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except Exception:
                self.proc.kill()
        if self.proc:
            for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
                try:
                    if stream:
                        stream.close()
                except Exception:
                    pass


class TestFloatingDeckShellBehavior(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_floating_deck.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        tracks_ep = json.dumps([
            {"track_num": 1, "title": "Opening Pulse", "duration": 300, "stream_url": "https://stream.mock/ep_t1.mp3"},
            {"track_num": 2, "title": "Deep Signal", "duration": 360, "stream_url": "https://stream.mock/ep_t2.mp3"},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES (1, 'https://bc.test/album/1', 'On Board 10', 'Luigi Tozzi', '2026-W40', 0, 0, 'https://stream.mock/ep_t1.mp3', ?, 128.0, '2026-10-01', '2026-10-01');""",
                (tracks_ep,),
            )
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES (2, 'https://bc.test/album/2', 'Mistress 17', 'Z.I.P.P.O', '2026-W40', 0, 0, 'https://stream.mock/r2_t1.mp3', '[]', 136.0, '2026-10-01', '2026-10-01');"""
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

    def test_floating_deck_replaces_bottom_dock_and_supports_three_stage_collapse(self):
        s = self._new_session()
        st = s.act("click_card", releaseId=1)

        self.assertTrue(st["dockOpen"])
        # Floating deck anchored bottom-right, not full-width bottom-0
        self.assertIn("right-6", st["dockClasses"])
        self.assertIn("bottom-6", st["dockClasses"])
        self.assertNotIn("inset-x-0", st["dockClasses"])
        self.assertEqual(st["deckMode"], "full")
        self.assertTrue(st["deckTracklistVisible"])
        self.assertFalse(st["deckMiniPillVisible"])

        # Compact mode folds tracklist
        st = s.act("click_deck_compact")
        self.assertEqual(st["deckMode"], "compact")
        self.assertFalse(st["deckTracklistVisible"])
        self.assertFalse(st["deckMiniPillVisible"])

        # Minimize collapses to Mini Pill; play/pause works from Mini Pill
        st = s.act("click_deck_minimize")
        self.assertEqual(st["deckMode"], "mini")
        self.assertTrue(st["deckMiniPillVisible"])
        self.assertFalse(st["audioPaused"])

        st = s.act("click_mini_play_pause")
        self.assertTrue(st["audioPaused"])

        # Restore returns from Mini Pill to previous Deck mode
        st = s.act("click_deck_restore")
        self.assertNotEqual(st["deckMode"], "mini")
        self.assertFalse(st["deckMiniPillVisible"])

        # Close stops playback and hides floating deck
        st = s.act("click_deck_close")
        self.assertFalse(st["dockOpen"])
        self.assertTrue(st["audioPaused"])

    def test_header_drag_persists_position_and_clamps_on_viewport_resize(self):
        s = self._new_session()
        st = s.act("click_card", releaseId=1)
        start_pos = st["deckPosition"]

        # Drag deck toward top-left
        st = s.act(
            "drag_deck",
            startX=start_pos["left"] + 40,
            startY=start_pos["top"] + 20,
            endX=140,
            endY=120,
        )
        moved = st["deckPosition"]
        self.assertLess(moved["left"], start_pos["left"])
        self.assertLess(moved["top"], start_pos["top"])
        self.assertIn("bc_hub_deck_pos", st["localStorageSnapshot"])

        # Reload with persisted storage keeps dragged position
        s2 = self._new_session(initial_storage=st["localStorageSnapshot"])
        st2 = s2.act("click_card", releaseId=1)
        self.assertAlmostEqual(st2["deckPosition"]["left"], moved["left"], delta=2)
        self.assertAlmostEqual(st2["deckPosition"]["top"], moved["top"], delta=2)

        # Drag far right then shrink viewport -> clamps inside visible viewport
        s2.act("drag_deck", startX=moved["left"] + 40, startY=moved["top"] + 20, endX=1100, endY=600)
        clamped = s2.act("resize_window", width=640, height=520)["deckPosition"]
        self.assertLessEqual(clamped["left"] + clamped["width"], 640)
        self.assertLessEqual(clamped["top"] + clamped["height"], 520)
        self.assertGreaterEqual(clamped["left"], 0)
        self.assertGreaterEqual(clamped["top"], 0)

    def test_mini_pill_drag_via_non_button_surface_ignores_micro_drag_and_buttons(self):
        s = self._new_session()
        s.act("click_card", releaseId=1)
        st = s.act("click_deck_minimize")
        self.assertEqual(st["deckMode"], "mini")
        initial_pos = st["deckPosition"]

        # Micro-movement (< 4px) on Mini Pill body must not initiate a drag or persist position
        st = s.act(
            "drag_deck",
            targetId="deck-mini-title",
            startX=initial_pos["left"] + 80,
            startY=initial_pos["top"] + 20,
            endX=initial_pos["left"] + 82,
            endY=initial_pos["top"] + 21,
        )
        self.assertEqual(st["deckPosition"]["left"], initial_pos["left"])
        self.assertEqual(st["deckPosition"]["top"], initial_pos["top"])
        self.assertNotIn("bc_hub_deck_pos", st["localStorageSnapshot"])

        # Dragging non-button area inside Mini Pill repositions deck and persists shared bc_hub_deck_pos
        st = s.act(
            "drag_deck",
            targetId="deck-mini-title",
            startX=initial_pos["left"] + 80,
            startY=initial_pos["top"] + 20,
            endX=260,
            endY=180,
        )
        moved = st["deckPosition"]
        self.assertNotEqual(moved["left"], initial_pos["left"])
        self.assertNotEqual(moved["top"], initial_pos["top"])
        self.assertIn("bc_hub_deck_pos", st["localStorageSnapshot"])

        # Pressing/dragging starting on Mini Pill interactive buttons must NOT move the deck
        for btn_id in ("deck-mini-play", "deck-btn-restore", "deck-mini-close"):
            st_btn = s.act(
                "drag_deck",
                targetId=btn_id,
                startX=moved["left"] + 15,
                startY=moved["top"] + 15,
                endX=520,
                endY=420,
            )
            self.assertEqual(st_btn["deckPosition"]["left"], moved["left"], f"{btn_id} should not drag")
            self.assertEqual(st_btn["deckPosition"]["top"], moved["top"], f"{btn_id} should not drag")

        # Reload with persisted storage preserves dragged coordinates across modes
        s2 = self._new_session(initial_storage=st["localStorageSnapshot"])
        st2 = s2.act("click_card", releaseId=1)
        self.assertEqual(st2["deckMode"], "mini")
        self.assertAlmostEqual(st2["deckPosition"]["left"], moved["left"], delta=2)
        self.assertAlmostEqual(st2["deckPosition"]["top"], moved["top"], delta=2)

        st2_full = s2.act("click_deck_restore")
        self.assertEqual(st2_full["deckMode"], "full")
        self.assertAlmostEqual(st2_full["deckPosition"]["left"], moved["left"], delta=2)
        self.assertAlmostEqual(st2_full["deckPosition"]["top"], moved["top"], delta=2)

    def test_expanding_mini_pill_from_corner_clamps_to_measured_full_deck_dimensions(self):
        s = self._new_session()
        s.act("set_mock_full_deck_height", height=620)
        s.act("click_card", releaseId=1)
        st = s.act("click_deck_minimize")
        mini_start = st["deckPosition"]

        # Drag Mini Pill to bottom-right corner on 1280x800 viewport
        st_corner = s.act(
            "drag_deck",
            targetId="deck-mini-pill",
            startX=mini_start["left"] + 120,
            startY=mini_start["top"] + 20,
            endX=1240,
            endY=780,
        )
        corner_pos = st_corner["deckPosition"]
        self.assertIn("bc_hub_deck_pos", st_corner["localStorageSnapshot"])
        self.assertGreater(corner_pos["left"], 960)
        self.assertGreater(corner_pos["top"], 725)

        # Expanding to tall Full Deck (400x620) must clamp fully inside 1280x800 viewport
        st_expanded = s.act("click_deck_restore")
        exp = st_expanded["deckPosition"]
        self.assertEqual(st_expanded["deckMode"], "full")
        self.assertGreaterEqual(exp["left"], 0)
        self.assertGreaterEqual(exp["top"], 0)
        self.assertLessEqual(exp["left"] + exp["width"], 1280)
        self.assertLessEqual(exp["top"] + exp["height"], 800)

        # Reload with off-edge persisted position while Full Deck starts hidden -> clamps on first play
        s2 = self._new_session(
            initial_storage={
                "bc_hub_deck_mode": "full",
                "bc_hub_deck_pos": json.dumps({"left": 1120, "top": 740}),
            }
        )
        s2.act("set_mock_full_deck_height", height=620)
        st_played = s2.act("click_card", releaseId=1)
        pos2 = st_played["deckPosition"]
        self.assertGreaterEqual(pos2["left"], 0)
        self.assertGreaterEqual(pos2["top"], 0)
        self.assertLessEqual(pos2["left"] + pos2["width"], 1280)
        self.assertLessEqual(pos2["top"] + pos2["height"], 800)

    def test_dual_frosted_glass_theme_toggle_persists_across_reloads(self):
        s = self._new_session()
        st = s.act("click_card", releaseId=1)
        self.assertEqual(st["deckTheme"], "dark")

        st = s.act("click_deck_settings")
        self.assertTrue(st["deckSettingsOpen"])

        st = s.act("toggle_deck_theme")
        self.assertEqual(st["deckTheme"], "light")
        self.assertEqual(st["localStorageSnapshot"].get("bc_hub_deck_theme"), "light")

        s2 = self._new_session(initial_storage=st["localStorageSnapshot"])
        st2 = s2.act("click_card", releaseId=1)
        self.assertEqual(st2["deckTheme"], "light")

    def test_starred_filter_shows_contextual_csv_export_button_with_active_key_notation(self):
        s = self._new_session()
        st_init = s.act("click_filter", filter="unlistened")
        self.assertFalse(st_init["starredExportBarVisible"])

        st_all = s.act("click_filter", filter="all")
        self.assertFalse(st_all["starredExportBarVisible"])

        st_starred = s.act("click_filter", filter="starred")
        self.assertTrue(st_starred["starredExportBarVisible"])

        st_exp_camelot = s.act("click_starred_export_csv")
        self.assertEqual(st_exp_camelot["locationHref"], "/api/export/csv?filter=starred&key_notation=camelot")

        s.act("toggle_key_notation")
        st_exp_musical = s.act("click_starred_export_csv")
        self.assertEqual(st_exp_musical["locationHref"], "/api/export/csv?filter=starred&key_notation=musical")

        st_exp_settings = s.act("click_settings_export_csv")
        self.assertEqual(st_exp_settings["locationHref"], "/api/export/csv?filter=starred&key_notation=musical")

        st_back = s.act("click_filter", filter="unlistened")
        self.assertFalse(st_back["starredExportBarVisible"])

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

        # Unanalyzed tracks in Release Card View render no cluttered BPM/Key placeholders
        card1_init = [c for c in st0["cards"] if c["id"] == 1][0]
        self.assertEqual(card1_init["tracks"][0]["inlineMetaText"], "")
        self.assertNotIn("---", card1_init["tracks"][0]["text"])
        self.assertEqual(card1_init["tracks"][1]["inlineMetaText"], "")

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

        # ArrowUp / ArrowDown move Selected Release (order is id DESC: [2, 1]) with preventDefault & scrollIntoView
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

    def test_tempo_adjust_key_lock_and_fine_range_preserve_pitch_across_tracks(self):
        s = self._new_session()
        st = s.act("click_card", releaseId=1)
        self.assertFalse(st["tempoDrawerOpen"])
        self.assertTrue(st["keyLock"])
        self.assertTrue(st["audioPreservesPitch"])

        # Open Tempo Adjust drawer
        st = s.act("click_deck_tempo")
        self.assertTrue(st["tempoDrawerOpen"])

        # Toggle Key Lock off -> audio.preservesPitch becomes false and persists
        st = s.act("toggle_key_lock")
        self.assertFalse(st["keyLock"])
        self.assertFalse(st["audioPreservesPitch"])
        self.assertEqual(st["localStorageSnapshot"].get("bc_hub_key_lock"), "false")

        # Set pitch to 1.15x in standard ±20% mode, then switch to fine ±8% -> clamps to 1.08x
        st = s.act("set_pitch", value=1.15)
        self.assertAlmostEqual(st["audioPlaybackRate"], 1.15, places=3)
        self.assertEqual(st["tempoRange"], "standard")

        st = s.act("set_tempo_range", mode="fine")
        self.assertEqual(st["tempoRange"], "fine")
        self.assertAlmostEqual(st["pitchSliderMin"], 0.92, places=2)
        self.assertAlmostEqual(st["pitchSliderMax"], 1.08, places=2)
        self.assertAlmostEqual(st["audioPlaybackRate"], 1.08, places=3)

        # Switching to next Track preserves playbackRate and Key Lock setting
        st = s.act("click_next")
        self.assertIn("ep_t2.mp3", st["audioSrc"])
        self.assertAlmostEqual(st["audioPlaybackRate"], 1.08, places=3)
        self.assertFalse(st["audioPreservesPitch"])

        # Reload preserves Key Lock = false and fine range
        s2 = self._new_session(initial_storage=st["localStorageSnapshot"])
        st2 = s2.act("click_card", releaseId=1)
        self.assertFalse(st2["keyLock"])
        self.assertFalse(st2["audioPreservesPitch"])
        self.assertEqual(st2["tempoRange"], "fine")

    @patch("httpx.AsyncClient")
    def test_active_track_auto_analysis_uses_proxy_persists_to_sqlite_and_reloads_from_cache(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory()

        # Disable sibling preload for this active-track tracer test
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={
                "delayMs": 500,
                "defaultResult": {
                    "bpm": 127,
                    "bpm_confidence": "high",
                    "key1": "8A",
                    "key1_confidence": "high",
                    "key2": "10B",
                    "key2_confidence": "medium",
                    "waveform": {"low": [120, 200], "mid": [90, 140], "high": [40, 80]},
                    "analysis_status": "complete",
                    "analysis_error": None,
                },
            },
        )
        # First play: starts download -> enters analyzing stage
        st = s.act("click_card", releaseId=1)
        self.assertTrue(st["deckStageVisible"])
        self.assertIn("分析", st["deckStageText"])

        # Advance time so Worker finishes and saves to SQLite
        st = s.act("advance_time", ms=600)
        self.assertFalse(st["deckStageVisible"])
        self.assertIn("127", st["dockBpmText"])
        self.assertEqual(st["deckKey1Text"], "8A")
        self.assertEqual(st["deckKey2Text"], "10B")

        # Must have used local stream-proxy, NEVER direct external CDN fetch
        urls = [entry["url"] for entry in st["fetchLog"]]
        self.assertTrue(any("/api/releases/1/stream-proxy?track_index=0" in u for u in urls))
        self.assertFalse(any("https://stream.mock/" in u for u in urls))
        self.assertTrue(any("/api/releases/1/tracks/0/analysis" in u for u in urls))

        # Revisit in a brand-new session -> instant load from SQLite cache with ZERO proxy fetches!
        s2 = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        st2 = s2.act("click_card", releaseId=1)
        self.assertIn("127", st2["dockBpmText"])
        self.assertEqual(st2["deckKey1Text"], "8A")
        self.assertEqual(st2["deckKey2Text"], "10B")
        urls2 = [entry["url"] for entry in st2["fetchLog"]]
        self.assertFalse(any("stream-proxy" in u for u in urls2))

    @patch("httpx.AsyncClient")
    def test_three_band_waveform_fallback_live_transition_seek_and_theme_redraw(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory()

        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={"delayMs": 500},
        )
        # While analyzing: fallback linear progress bar is visible and immediately seekable
        st = s.act("click_card", releaseId=1)
        self.assertFalse(st["waveformCanvasVisible"])
        self.assertTrue(st["fallbackProgressVisible"])
        self.assertFalse(st["audioPaused"])

        st = s.act("seek_to_pct", pct=0.5, duration=300)
        self.assertAlmostEqual(st["audioCurrentTime"], 150.0, delta=1.0)

        # Once worker finishes: 3-band canvas fades in and renders without interrupting playback
        st = s.act("advance_time", ms=600, duration=300)
        self.assertTrue(st["waveformCanvasVisible"])
        self.assertFalse(st["fallbackProgressVisible"])
        self.assertFalse(st["audioPaused"])
        self.assertGreater(st["waveformDrawOps"], 5)

        # Switching theme triggers a redraw on the waveform canvas
        ops_before = st["waveformDrawOps"]
        s.act("click_deck_settings")
        st_light = s.act("toggle_deck_theme")
        self.assertEqual(st_light["deckTheme"], "light")
        self.assertGreater(st_light["waveformDrawOps"], ops_before)

        # Seeking on the waveform updates playback position and redraws playhead
        ops_before_seek = st_light["waveformDrawOps"]
        st_seek = s.act("seek_to_pct", pct=0.25, duration=300)
        self.assertAlmostEqual(st_seek["audioCurrentTime"], 75.0, delta=1.0)
        self.assertGreater(st_seek["waveformDrawOps"], ops_before_seek)

    @patch("httpx.AsyncClient")
    def test_serial_sibling_preload_priority_cut_in_and_release_switch_cancellation(self, mock_client_cls):
        from app.database import get_db_connection

        # Add a 3-track Release (with a locked 4th track that must be ignored)
        tracks_4 = json.dumps([
            {"track_num": 1, "title": "T1", "duration": 200, "stream_url": "https://stream.mock/r3_t1.mp3"},
            {"track_num": 2, "title": "T2", "duration": 210, "stream_url": "https://stream.mock/r3_t2.mp3"},
            {"track_num": 3, "title": "T3", "duration": 220, "stream_url": "https://stream.mock/r3_t3.mp3"},
            {"track_num": 4, "title": "T4 Locked", "duration": 230, "stream_url": ""},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                   VALUES (3, 'https://bc.test/album/3', 'VA Pack', 'Various', '2026-W40', 0, 0, 'https://stream.mock/r3_t1.mp3', ?, NULL, '2026-10-01', '2026-10-01');""",
                (tracks_4,),
            )
            conn.commit()

        mock_client_cls.return_value = make_mock_httpx_client_factory()

        s = self._new_session(mock_worker_config={"delayMs": 300})
        # Open Release 3: Track 0 starts immediately, Tracks 1 and 2 are queued serially
        st = s.act("click_card", releaseId=3)
        proxy_calls_initial = [e["url"] for e in st["fetchLog"] if "stream-proxy" in e["url"]]
        self.assertEqual(len(proxy_calls_initial), 1)
        self.assertIn("releases/3/stream-proxy?track_index=0", proxy_calls_initial[0])

        # Click Track 2 (index 2) while Track 0 is running -> Track 2 jumps ahead of Track 1!
        st = s.act("click_deck_track", trackIndex=2)
        st = s.act("advance_time", ms=2000)
        proxy_order = [e["url"] for e in st["fetchLog"] if "releases/3/stream-proxy" in e["url"]]
        self.assertGreaterEqual(len(proxy_order), 2)
        self.assertIn("track_index=2", proxy_order[1])

        # Now open Release 1 then immediately switch to Release 2 -> Release 1's sibling Track 1 must be canceled!
        s.act("click_card", releaseId=1)
        st2 = s.act("click_card", releaseId=2)
        st2 = s.act("advance_time", ms=2500)
        r1_sibling_calls = [e["url"] for e in st2["fetchLog"] if "releases/1/stream-proxy?track_index=1" in e["url"]]
        self.assertEqual(len(r1_sibling_calls), 0)

    @patch("httpx.AsyncClient")
    def test_http_429_triggers_exponential_backoff_banner_without_interrupting_playback(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[200, 429, 200])

        s = self._new_session(mock_worker_config={"delayMs": 100})
        st = s.act("click_card", releaseId=1)
        # Advance past active track + throttle delay so sibling preload hits 429
        st = s.act("advance_time", ms=2000)

        self.assertFalse(st["audioPaused"])  # Playback never interrupted!
        self.assertTrue(st["rateLimitBannerVisible"])
        self.assertIn("限速", st["rateLimitBannerText"])
        self.assertIn("15s", st["rateLimitBannerText"])

        # Manual retry resumes immediately and clears banner
        st = s.act("click_ratelimit_retry")
        st = s.act("advance_time", ms=500)
        self.assertFalse(st["rateLimitBannerVisible"])
        r1_t1_calls = [e for e in st["fetchLog"] if "releases/1/stream-proxy?track_index=1" in e["url"] and e["status"] == 200]
        self.assertGreaterEqual(len(r1_t1_calls), 1)

    @patch("httpx.AsyncClient")
    def test_global_429_banner_replaces_deck_banner_and_stays_visible_when_minimized_or_closed(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[200, 429, 200])

        s = self._new_session(mock_worker_config={"delayMs": 100})
        s.act("click_card", releaseId=1)
        st = s.act("advance_time", ms=2000)

        self.assertFalse(st["hasDeckInternalRateLimitBanner"])
        self.assertTrue(st["rateLimitBannerVisible"])
        self.assertIn("15s", st["rateLimitBannerText"])

        # Minimize to Mini Pill -> global 429 banner stays visibly shown
        st_mini = s.act("click_deck_minimize")
        self.assertEqual(st_mini["deckMode"], "mini")
        self.assertTrue(st_mini["rateLimitBannerVisible"])

        # Close Floating Deck -> global 429 banner STILL stays visibly shown
        st_closed = s.act("click_deck_close")
        self.assertFalse(st_closed["dockOpen"])
        self.assertTrue(st_closed["rateLimitBannerVisible"])

        # Clicking retry while player is closed clears banner and completes the rate-limited track
        st_retried = s.act("click_ratelimit_retry")
        st_retried = s.act("advance_time", ms=500)
        self.assertFalse(st_retried["rateLimitBannerVisible"])
        r1_t1_ok = [e for e in st_retried["fetchLog"] if "releases/1/stream-proxy?track_index=1" in e["url"] and e["status"] == 200]
        self.assertEqual(len(r1_t1_ok), 1)

    @patch("httpx.AsyncClient")
    def test_manual_analysis_http_429_enqueues_track_and_recovers_on_retry(self, mock_client_cls):
        # 1st auto-analysis fails with 500 (no 429), 2nd manual click hits 429, 3rd retry succeeds with 200
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[500, 429, 200])

        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={"delayMs": 50},
        )
        s.act("click_card", releaseId=1)
        st_after_500 = s.act("advance_time", ms=300)
        self.assertFalse(st_after_500["rateLimitBannerVisible"])

        # User clicks manual analyze button -> hits 429 -> global banner appears
        s.act("click_manual_analyze_btn")
        st_429 = s.act("advance_time", ms=200)
        self.assertTrue(st_429["rateLimitBannerVisible"])
        t0_429_calls = [e for e in st_429["fetchLog"] if "releases/1/stream-proxy?track_index=0" in e["url"] and e["status"] == 429]
        self.assertEqual(len(t0_429_calls), 1)

        # Clicking Immediate Retry genuinely re-fetches track 0 and populates BPM
        s.act("click_ratelimit_retry")
        st_ok = s.act("advance_time", ms=300)
        self.assertFalse(st_ok["rateLimitBannerVisible"])
        t0_ok_calls = [e for e in st_ok["fetchLog"] if "releases/1/stream-proxy?track_index=0" in e["url"] and e["status"] == 200]
        self.assertEqual(len(t0_ok_calls), 1)
        self.assertIn("127", st_ok["dockBpmText"])

    @patch("httpx.AsyncClient")
    def test_dual_key_notation_manual_locking_and_four_color_completeness_indicators(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory()

        # Analyze Track 0 only (auto_preload disabled) -> Release 1 becomes partial (1/2) amber!
        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={
                "delayMs": 100,
                "defaultResult": {
                    "bpm": 140,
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
        st = s.act("click_card", releaseId=1)
        st = s.act("advance_time", ms=250)

        # Camelot default with Musical tooltip
        self.assertEqual(st["deckKey1Text"], "8A")
        self.assertEqual(st["deckKey2Text"], "10B")
        self.assertIn("A minor", st["deckKey1Tooltip"])

        # Release 1 card shows amber 'partial' completeness (1/2 analyzed)
        card1 = [c for c in st["cards"] if c["id"] == 1][0]
        self.assertEqual(card1["completenessState"], "partial")
        self.assertIn("1/2", card1["completenessTitle"])

        # Track 0 row is 'complete' (green), Track 1 row is 'unanalyzed' (gray)
        self.assertEqual(st["deckTrackRows"][0]["completeness"], "complete")
        self.assertEqual(st["deckTrackRows"][1]["completeness"], "unanalyzed")

        # Toggle Key notation to Musical -> displays Am / D and persists
        s.act("click_deck_settings")
        st = s.act("toggle_key_notation")
        self.assertEqual(st["deckKey1Text"], "Am")
        self.assertEqual(st["deckKey2Text"], "D")
        self.assertEqual(st["localStorageSnapshot"].get("bc_hub_key_notation"), "musical")

        # Toggle back to Camelot and test manual BPM half-time (140 -> 70) + K2 promotion (10B -> K1) locking!
        st = s.act("toggle_key_notation")
        s.act("click_bpm_toggle")
        st = s.act("click_bpm_octave", op="half")
        self.assertIn("70", st["dockBpmText"])

        st = s.act("click_promote_key2")
        self.assertEqual(st["deckKey1Text"], "10B")

        # Re-analyze current Track -> locked BPM (70) and locked Key (10B) MUST NOT be overwritten by auto result (140 / 8A)!
        s.act("click_reanalyze_track")
        st = s.act("advance_time", ms=300)
        self.assertIn("70", st["dockBpmText"])
        self.assertEqual(st["deckKey1Text"], "10B")

        # Now analyze Track 1 too -> Release 1 becomes 'complete' (green, 2/2)!
        st = s.act("click_deck_track", trackIndex=1)
        st = s.act("advance_time", ms=300)
        card1_done = [c for c in st["cards"] if c["id"] == 1][0]
        self.assertEqual(card1_done["completenessState"], "complete")

    def test_sortable_tracklist_steps_in_sorted_order_while_preserving_audition_history_and_listened_gate(self):
        from app.database import get_db_connection

        va_tracks = json.dumps([
            {"track_num": 1, "title": "Fast Track", "duration": 240, "stream_url": "https://stream.mock/va_0.mp3", "bpm": 139.0, "key1": "10B", "waveform": {"low": [10], "mid": [10], "high": [10]}, "analysis_status": "complete"},
            {"track_num": 2, "title": "Slow Track", "duration": 240, "stream_url": "https://stream.mock/va_1.mp3", "bpm": 127.0, "key1": "2A", "waveform": {"low": [10], "mid": [10], "high": [10]}, "analysis_status": "complete"},
            {"track_num": 3, "title": "Pending Track", "duration": 240, "stream_url": "https://stream.mock/va_2.mp3"},
            {"track_num": 4, "title": "Mid Track", "duration": 240, "stream_url": "https://stream.mock/va_3.mp3", "bpm": 134.0, "key1": "8A", "waveform": {"low": [10], "mid": [10], "high": [10]}, "analysis_status": "complete"},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES (4, 'https://bc.test/album/4', 'VA Comp', 'Various', '2026-W40', 0, 0, 'https://stream.mock/va_0.mp3', ?, 139.0, '10B', '2026-10-01', '2026-10-01');""",
                (va_tracks,),
            )
            conn.commit()

        s = self._new_session(initial_storage={"bc_hub_auto_preload": "false"})
        st = s.act("click_card", releaseId=4)
        self.assertEqual([r["origIdx"] for r in st["deckTrackRows"]], [0, 1, 2, 3])

        # Sort by BPM asc: 127 (1), 134 (3), 139 (0), unanalyzed pinned at bottom (2)
        st = s.act("click_sort_column", col="bpm")
        self.assertEqual([r["origIdx"] for r in st["deckTrackRows"]], [1, 3, 0, 2])

        # Click BPM again -> desc: 139 (0), 134 (3), 127 (1), unanalyzed STILL pinned at bottom (2)
        st = s.act("click_sort_column", col="bpm")
        self.assertEqual([r["origIdx"] for r in st["deckTrackRows"]], [0, 3, 1, 2])

        # Sort by K1 asc (Camelot clockwise: 2A (1), 8A (3), 10B (0), unanalyzed pinned at bottom (2))
        st = s.act("click_sort_column", col="key1")
        self.assertEqual([r["origIdx"] for r in st["deckTrackRows"]], [1, 3, 0, 2])

        # Start from sorted row 0 (origIdx 1: Slow Track) and step next -> origIdx 3 -> origIdx 0
        st = s.act("click_deck_track", trackIndex=1)
        self.assertIn("va_1.mp3", st["audioSrc"])
        st = s.act("click_next")
        self.assertIn("va_3.mp3", st["audioSrc"])
        st = s.act("click_prev")
        self.assertIn("va_1.mp3", st["audioSrc"])

        # Advance 31s on origIdx 1: origIdx 2 has NOT been audited yet -> must NOT falsely promote to Listened!
        st = s.act("advance_time", ms=31000, duration=240)
        self.assertIn("4_0", st["auditionHistory"])
        self.assertIn("4_1", st["auditionHistory"])
        self.assertIn("4_3", st["auditionHistory"])
        self.assertNotIn("4_2", st["auditionHistory"])
        self.assertFalse(st["dockChecked"])

        # Audit final remaining track (origIdx 2) for 31s -> now all 4 playable tracks audited -> Listened!
        st = s.act("click_deck_track", trackIndex=2)
        st = s.act("advance_time", ms=31000, duration=240)
        self.assertIn("4_2", st["auditionHistory"])
        self.assertTrue(st["dockChecked"])

    @patch("httpx.AsyncClient")
    def test_close_in_compact_mode_preserves_tracklist_and_reanalyze_release_runs_with_preload_off(self, mock_client_cls):
        mock_client_cls.return_value = make_mock_httpx_client_factory()

        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={"delayMs": 50},
        )
        # Switch to compact, close, reopen, and expand back to full -> tracklist rows MUST remain visible!
        s.act("click_card", releaseId=1)
        s.act("click_deck_compact")
        s.act("click_deck_close")
        s.act("click_card", releaseId=1)
        st = s.act("click_deck_compact")
        self.assertEqual(st["deckMode"], "full")
        self.assertTrue(st["deckTracklistVisible"])
        self.assertEqual(len(st["deckTrackRows"]), 2)

        # Explicit "Re-analyze entire Release" MUST analyze sibling Track 1 even when auto_preload is disabled!
        s.act("click_reanalyze_release")
        st = s.act("advance_time", ms=2000)
        t1_calls = [e for e in st["fetchLog"] if "releases/1/stream-proxy?track_index=1" in e["url"]]
        self.assertGreaterEqual(len(t1_calls), 1)

    @patch("httpx.AsyncClient")
    def test_multitrack_unanalyzed_sibling_does_not_inherit_bpm_or_key_and_deck_shows_summary_completeness(self, mock_client_cls):
        # Track 0 succeeds (127 BPM / 8A), Track 1 fails (502) -> Track 1 must NOT show Track 0's BPM/Key!
        mock_client_cls.return_value = make_mock_httpx_client_factory(statuses=[200, 502, 200])

        s = self._new_session(
            initial_storage={"bc_hub_auto_preload": "false"},
            mock_worker_config={"delayMs": 50},
        )
        st = s.act("click_card", releaseId=1)
        st = s.act("advance_time", ms=200)
        self.assertIn("127", st["dockBpmText"])
        self.assertEqual(st["deckKey1Text"], "8A")
        self.assertEqual(st["deckSummaryCompletenessState"], "partial")
        self.assertIn("1/2", st["deckSummaryCompletenessTitle"])

        # Switch to unanalyzed Track 1 (fails 502): must show -- BPM & --- Key with gray dots, NOT Track 0's 127 / 8A!
        st = s.act("click_deck_track", trackIndex=1)
        st = s.act("advance_time", ms=200)
        self.assertIn("-- BPM", st["dockBpmText"])
        self.assertEqual(st["deckKey1Text"], "---")
        self.assertIn("bg-zinc-500", st["deckBpmDotClass"])
        self.assertIn("bg-zinc-500", st["deckKey1DotClass"])
        self.assertEqual(st["deckTrackRows"][1]["completeness"], "failed")

        # Manual analyze button inside #bpm-panel routes through Web Worker pipeline & updates Deck summary to complete!
        s.act("click_bpm_toggle")
        st = s.act("click_manual_analyze_btn")
        st = s.act("advance_time", ms=200)
        self.assertEqual(st["deckKey1Text"], "8A")
        self.assertEqual(st["deckSummaryCompletenessState"], "complete")


if __name__ == "__main__":
    unittest.main()
