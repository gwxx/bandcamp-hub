import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient


class PlayerHarnessSession:
    """Drives the real single-page player script in Node vm bridged to FastAPI TestClient."""

    def __init__(self, client: TestClient, initial_audition_history=None):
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
            {"type": "init", "html": html, "initialAuditionHistory": initial_audition_history}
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
                    "body": resp.text,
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

    def card_by_id(self, release_id: int) -> dict | None:
        for c in self.state["cards"]:
            if c["id"] == release_id:
                return c
        return None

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


class TestPlaybackCurationBehavior(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_playback_behavior.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db
        init_db()

        from app.main import app
        self.client = TestClient(app)
        self.sessions: list[PlayerHarnessSession] = []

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

    def _seed_releases(self, rows: list[dict]):
        from app.database import get_db_connection
        with get_db_connection() as conn:
            for r in rows:
                tracks = r.get("tracks")
                if tracks is None:
                    tracks = [{"track_num": 1, "title": r["title"], "duration": r.get("duration", 120), "stream_url": r["stream_url"]}]
                conn.execute(
                    """INSERT INTO releases
                       (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, first_synced_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '2026-10-01', '2026-10-01');""",
                    (
                        r["id"],
                        r.get("url", f"https://test.bandcamp.com/album/{r['id']}"),
                        r["title"],
                        r.get("artist", "Artist"),
                        r.get("iso_week", "2026-W40"),
                        r.get("is_listened", 0),
                        r.get("is_starred", 0),
                        r["stream_url"],
                        json.dumps(tracks),
                    ),
                )
            conn.commit()

    def _open_player_session(self, initial_audition_history=None) -> PlayerHarnessSession:
        session = PlayerHarnessSession(self.client, initial_audition_history=initial_audition_history)
        self.sessions.append(session)
        return session

    def test_auto_advance_anchors_active_release_and_never_skips_next_release(self):
        """When Release A archives on auto-advance to Release B, highlight stays on B and subsequent advance plays C."""
        # Ordered by id DESC in timeline: Release A (3), Release B (2), Release C (1)
        self._seed_releases([
            {"id": 3, "title": "Release A", "stream_url": "https://stream.test/a.mp3"},
            {"id": 2, "title": "Release B", "stream_url": "https://stream.test/b.mp3"},
            {"id": 1, "title": "Release C", "stream_url": "https://stream.test/c.mp3"},
        ])
        ui = self._open_player_session()

        # Play Release A for 31s so it meets threshold, then let it end to auto-advance to Release B
        ui.act("click_card", releaseId=3)
        ui.act("advance_time", ms=31000, duration=60)
        ui.act("audio_ended")

        # Release A has been archived from unlistened view; remaining cards are [Release B (2), Release C (1)]
        self.assertEqual([c["id"] for c in ui.state["cards"]], [2, 1])
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/b.mp3")

        # Active highlight must be on Release B (2) at 100% brightness, NOT drifted to Release C (1)
        self.assertTrue(ui.card_by_id(2)["isActiveHighlight"])
        self.assertFalse(ui.card_by_id(2)["isDimmed"])
        self.assertFalse(ui.card_by_id(1)["isActiveHighlight"])

        # When Release B finishes, playback must advance to Release C (1) rather than skipping it
        ui.act("advance_time", ms=31000, duration=60)
        ui.act("audio_ended")
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/c.mp3")
        self.assertTrue(ui.card_by_id(1)["isActiveHighlight"])

    def test_starring_or_listening_active_release_keeps_card_bright_and_mounted_until_leaving(self):
        """Clicking Starred or Listened on Active Release updates badges in place at 100% brightness and defers removal until transition or close."""
        self._seed_releases([
            {"id": 3, "title": "Release A", "stream_url": "https://stream.test/a.mp3"},
            {"id": 2, "title": "Release B", "stream_url": "https://stream.test/b.mp3"},
        ])
        ui = self._open_player_session()

        ui.act("click_card", releaseId=3)
        ui.act("click_card_star", releaseId=3)

        # Card 3 must stay mounted in unlistened view at 100% brightness with both Star and Listened indicators active
        self.assertEqual([c["id"] for c in ui.state["cards"]], [3, 2])
        card_a = ui.card_by_id(3)
        self.assertTrue(card_a["isActiveHighlight"])
        self.assertFalse(card_a["isDimmed"])
        self.assertTrue(card_a["isStarred"])
        self.assertTrue(card_a["isChecked"])
        self.assertTrue(ui.state["dockStarred"])
        self.assertTrue(ui.state["dockChecked"])

        # Advancing to Release B now refreshes the unlistened list and removes Release A
        ui.act("click_next")
        self.assertEqual([c["id"] for c in ui.state["cards"]], [2])
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/b.mp3")

        # Clicking Listened on Active Release B keeps it 100% bright until closing the player
        ui.act("click_dock_listen")
        card_b = ui.card_by_id(2)
        self.assertIsNotNone(card_b)
        self.assertFalse(card_b["isDimmed"])
        self.assertTrue(card_b["isChecked"])

        # Closing player via Escape flushes the deferred refresh so unlistened list becomes empty
        ui.act("press_key", key="Escape", code="Escape")
        self.assertEqual(ui.state["cards"], [])

    def test_all_view_reordering_cursor_independence_and_filter_switch_fallback(self):
        """Verify all-view reordering anchor, independent browsing cursor without scroll hijack, and filter-switch progression fallback."""
        self._seed_releases([
            {"id": 4, "title": "Unstarred A", "stream_url": "https://stream.test/4.mp3", "is_starred": 0, "is_listened": 0},
            {"id": 3, "title": "Unstarred B", "stream_url": "https://stream.test/3.mp3", "is_starred": 0, "is_listened": 0},
            {"id": 2, "title": "Unstarred C", "stream_url": "https://stream.test/2.mp3", "is_starred": 0, "is_listened": 0},
            {"id": 1, "title": "Starred Gem", "stream_url": "https://stream.test/1.mp3", "is_starred": 1, "is_listened": 1},
        ])
        ui = self._open_player_session()
        ui.act("click_filter", filter="all")
        # In all view, unlistened [4, 3, 2] precede listened [1]
        self.assertEqual([c["id"] for c in ui.state["cards"]], [4, 3, 2, 1])

        # Play 4, then move browsing cursor (J twice) onto card 2 while 4 is still playing
        ui.act("click_card", releaseId=4)
        ui.act("press_key", key="j")
        ui.act("press_key", key="j")
        self.assertTrue(ui.card_by_id(4)["isActiveHighlight"])
        self.assertTrue(ui.card_by_id(2)["isSelectedHighlight"])
        self.assertFalse(ui.card_by_id(2)["isActiveHighlight"])

        # Clear scroll log; let 4 finish (>30s) so 4 sinks to listened section [3, 2, 4, 1] while advancing to 3
        ui.act("clear_scroll_log")
        ui.act("advance_time", ms=31000, duration=60)
        ui.act("audio_ended")

        self.assertEqual([c["id"] for c in ui.state["cards"]], [3, 2, 4, 1])
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/3.mp3")
        # Active highlight anchored on 3, Selected cursor preserved on 2, and NO scroll hijack occurred!
        self.assertTrue(ui.card_by_id(3)["isActiveHighlight"])
        self.assertTrue(ui.card_by_id(2)["isSelectedHighlight"])
        self.assertEqual(ui.state["scrollLog"], [])

        # Now switch filter to Starred (excludes Active Release 3); when 3 ends, auto-advance plays first playable in view (1)
        ui.act("click_filter", filter="starred")
        self.assertEqual([c["id"] for c in ui.state["cards"]], [1])
        ui.act("audio_ended")
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/1.mp3")
        self.assertTrue(ui.card_by_id(1)["isActiveHighlight"])

    def test_pausing_halts_timer_while_cue_jumps_accumulate_actual_playing_seconds(self):
        """Paused idle time must not count toward 30s, while cue seeks preserve and accumulate real unpaused playback time."""
        self._seed_releases([
            {"id": 1, "title": "Deep Cut", "stream_url": "https://stream.test/deep.mp3", "duration": 240},
        ])
        ui = self._open_player_session()
        ui.act("click_card", releaseId=1)
        ui.act("set_duration", duration=240)

        # Play 5s, pause, and sit paused for 40s -> must NOT trigger pending Listened
        ui.act("advance_time", ms=5000)
        ui.act("click_play_pause")
        self.assertTrue(ui.state["audioPaused"])
        ui.act("advance_time", ms=40000)
        self.assertFalse(ui.card_by_id(1)["isChecked"])
        self.assertFalse(ui.state["dockChecked"])

        # Resume and audition three segments via 1/3 (10s) + 1/2 (10s) + 2/3 (6s) -> cumulative 5+10+10+6 = 31s
        ui.act("click_play_pause")
        ui.act("click_cue", cueLabel="1/3")
        ui.act("advance_time", ms=10000)
        self.assertFalse(ui.card_by_id(1)["isChecked"])

        ui.act("click_cue", cueLabel="1/2")
        ui.act("advance_time", ms=10000)
        self.assertFalse(ui.card_by_id(1)["isChecked"])

        ui.act("click_cue", cueLabel="2/3")
        ui.act("advance_time", ms=6000)
        self.assertTrue(ui.card_by_id(1)["isChecked"])
        self.assertTrue(ui.state["dockChecked"])
        self.assertFalse(ui.card_by_id(1)["isDimmed"])

    def test_short_track_under_30s_completes_on_natural_end_while_tail_scrubbed_long_track_does_not(self):
        """Genuinely played <30s track qualifies on ended, whereas scrubbing a >=30s track to its last 5s does not."""
        self._seed_releases([
            {"id": 2, "title": "Short Grind", "stream_url": "https://stream.test/short.mp3", "duration": 18},
            {"id": 1, "title": "Long Dub", "stream_url": "https://stream.test/long.mp3", "duration": 240},
        ])
        ui = self._open_player_session()

        # Play 18s short track through to natural ended -> commits as Listened when advancing to Long Dub
        ui.act("click_card", releaseId=2)
        ui.act("advance_time", ms=18000, duration=18)
        ui.act("audio_ended")

        self.assertEqual([c["id"] for c in ui.state["cards"]], [1])
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/long.mp3")

        # On 240s Long Dub, scrub to 98% and play only 5s until ended -> must NOT become Listened
        ui.act("seek_to_pct", pct=0.98, duration=240)
        ui.act("advance_time", ms=5000, duration=240)
        ui.act("audio_ended")
        self.assertEqual([c["id"] for c in ui.state["cards"]], [1])
        self.assertFalse(ui.card_by_id(1)["isChecked"])

    def test_multitrack_release_requires_all_playable_tracks_audited_ignoring_locked_tracks(self):
        """Multi-track Release must not mark Listened after Track 1; promotes only when all playable (unlocked) Tracks are audited."""
        self._seed_releases([
            {
                "id": 2,
                "title": "Club EP",
                "stream_url": "https://stream.test/ep1.mp3",
                "tracks": [
                    {"track_num": 1, "title": "Opener", "duration": 90, "stream_url": "https://stream.test/ep1.mp3"},
                    {"track_num": 2, "title": "Vinyl Exclusive", "duration": 180, "stream_url": ""},
                    {"track_num": 3, "title": "Peak Roller", "duration": 90, "stream_url": "https://stream.test/ep3.mp3"},
                    {"track_num": 4, "title": "Sunrise Outro", "duration": 90, "stream_url": "https://stream.test/ep4.mp3"},
                ],
            },
            {"id": 1, "title": "Next Single", "stream_url": "https://stream.test/next.mp3"},
        ])
        ui = self._open_player_session()

        # Start EP (Track 1) and play 35s (>30s) -> must NOT mark whole Release as Listened!
        ui.act("click_card", releaseId=2)
        ui.act("advance_time", ms=35000, duration=90)
        self.assertFalse(ui.card_by_id(2)["isChecked"])
        self.assertFalse(ui.state["dockChecked"])

        # Track 1 finishes -> auto-skips locked Track 2 onto Track 3; Track 1 dims, Release still unlistened
        ui.act("audio_ended")
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/ep3.mp3")
        ep_card = ui.card_by_id(2)
        self.assertFalse(ep_card["isChecked"])
        self.assertTrue(ep_card["tracks"][0]["isDimmed"])
        self.assertTrue(ep_card["tracks"][2]["isCurrent"])

        # Rapidly sample Track 3 for 8s and advance to Track 4 -> all playable tracks [0,2,3] are now in Audition History,
        # but Track 4 has 0s played so Release is STILL not Listened yet
        ui.act("advance_time", ms=8000, duration=90)
        ui.act("click_next")
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/ep4.mp3")
        self.assertFalse(ui.card_by_id(2)["isChecked"])

        # Once Track 4 plays for 31s, full playable Release coverage + threshold are both met -> promotes to pending Listened!
        ui.act("advance_time", ms=31000, duration=90)
        self.assertTrue(ui.card_by_id(2)["isChecked"])
        self.assertTrue(ui.state["dockChecked"])
        self.assertFalse(ui.card_by_id(2)["isDimmed"])

        # Finishing Track 4 advances to Next Single and archives Club EP
        ui.act("audio_ended")
        self.assertEqual([c["id"] for c in ui.state["cards"]], [1])
        self.assertEqual(ui.state["audioSrc"], "https://stream.test/next.mp3")

    def test_jumping_directly_to_last_track_leaves_multitrack_release_unlistened(self):
        """Clicking directly on the closing Track without sampling earlier Tracks must leave the Release unlistened."""
        self._seed_releases([
            {
                "id": 2,
                "title": "Four Tracker",
                "stream_url": "https://stream.test/ft1.mp3",
                "tracks": [
                    {"track_num": 1, "title": "A1", "duration": 90, "stream_url": "https://stream.test/ft1.mp3"},
                    {"track_num": 2, "title": "A2", "duration": 90, "stream_url": "https://stream.test/ft2.mp3"},
                    {"track_num": 3, "title": "B1 Remix", "duration": 90, "stream_url": "https://stream.test/ft3.mp3"},
                ],
            },
            {"id": 1, "title": "After", "stream_url": "https://stream.test/after.mp3"},
        ])
        ui = self._open_player_session()

        # Jump straight to Track 3 (index 2), play 35s, and let it end into Release 1
        ui.act("click_track", releaseId=2, trackIndex=2)
        ui.act("advance_time", ms=35000, duration=90)
        self.assertFalse(ui.card_by_id(2)["isChecked"])
        ui.act("audio_ended")

        # Release 2 must remain unlistened in the unlistened view because A1 and A2 were never audited
        self.assertEqual([c["id"] for c in ui.state["cards"]], [2, 1])
        self.assertFalse(ui.card_by_id(2)["isChecked"])

    def test_resetting_listened_release_to_unlistened_clears_audition_history_and_prevents_relapse(self):
        """Manually marking a Listened Release back to unlistened clears its Audition History and undims its Tracks."""
        self._seed_releases([
            {
                "id": 1,
                "title": "Replay EP",
                "stream_url": "https://stream.test/r1.mp3",
                "is_listened": 1,
                "tracks": [
                    {"track_num": 1, "title": "Cut 1", "duration": 90, "stream_url": "https://stream.test/r1.mp3"},
                    {"track_num": 2, "title": "Cut 2", "duration": 90, "stream_url": "https://stream.test/r2.mp3"},
                ],
            },
        ])
        ui = self._open_player_session(initial_audition_history=["1_0", "1_1"])
        ui.act("click_filter", filter="all")

        # Initially both tracks are dimmed in Audition History
        ep = ui.card_by_id(1)
        self.assertTrue(ep["isChecked"])
        self.assertTrue(ep["tracks"][0]["isDimmed"])
        self.assertTrue(ep["tracks"][1]["isDimmed"])

        # Toggle Release 1 back to unlistened -> clears Audition History and restores track brightness
        ui.act("click_card_listen", releaseId=1)
        self.assertEqual(ui.state["auditionHistory"], [])
        ep_after = ui.card_by_id(1)
        self.assertFalse(ep_after["isChecked"])
        self.assertFalse(ep_after["tracks"][0]["isDimmed"])
        self.assertFalse(ep_after["tracks"][1]["isDimmed"])

        # Re-playing Cut 1 past 30s must NOT prematurely mark Replay EP as Listened
        ui.act("click_card", releaseId=1)
        ui.act("advance_time", ms=35000, duration=90)
        self.assertFalse(ui.card_by_id(1)["isChecked"])
        self.assertFalse(ui.state["dockChecked"])

    def test_follow_scroll_targets_live_mounted_card_and_shortcuts_route_by_player_state(self):
        """Auto-advance follow-scroll must scroll the newly mounted Active Release card, and L/S/O route to Active when open vs Selected when closed."""
        self._seed_releases([
            {"id": 3, "title": "First", "stream_url": "https://stream.test/3.mp3", "url": "https://bc.test/3"},
            {"id": 2, "title": "Second", "stream_url": "https://stream.test/2.mp3", "url": "https://bc.test/2"},
            {"id": 1, "title": "Third", "stream_url": "https://stream.test/1.mp3", "url": "https://bc.test/1"},
        ])
        ui = self._open_player_session()

        # When player is closed, J selects First (3) and O/S/L target Selected Release (3)
        ui.act("press_key", key="j")
        self.assertTrue(ui.card_by_id(3)["isSelectedHighlight"])
        ui.act("press_key", key="o")
        self.assertEqual(ui.state["openedUrls"], ["https://bc.test/3"])

        # Play First (3), keep cursor on 3, clear scroll log, let First archive & auto-advance to Second (2)
        ui.act("click_card", releaseId=3)
        ui.act("clear_scroll_log")
        ui.act("advance_time", ms=31000, duration=60)
        ui.act("audio_ended")

        # Follow-scroll must have scrolled the live, connected DOM element for Second (2)
        connected_scrolls = [s for s in ui.state["scrollLog"] if s["id"] == 2 and s["isConnected"]]
        self.assertEqual(len(connected_scrolls), 1)
        self.assertTrue(ui.card_by_id(2)["isSelectedHighlight"])

        # While player is open on Second (2), moving cursor via J to Third (1) still routes S/O to Active Release (2)
        ui.act("press_key", key="j")
        self.assertTrue(ui.card_by_id(1)["isSelectedHighlight"])
        ui.act("press_key", key="o")
        self.assertEqual(ui.state["openedUrls"][-1], "https://bc.test/2")

    def test_short_track_tail_scrub_rejected_relative_seeks_accumulate_and_pending_toggle_unchecks(self):
        """Scrubbing a <30s track to its last 2s must not promote; +/-10s seeks preserve time; toggling pending Listened unchecks & purges history."""
        self._seed_releases([
            {"id": 2, "title": "Twenty Sec", "stream_url": "https://stream.test/20s.mp3", "duration": 20},
            {"id": 1, "title": "Club Tool", "stream_url": "https://stream.test/tool.mp3", "duration": 120},
        ])
        ui = self._open_player_session()

        # Scrub 20s short track to 90% and play only 2s (< 10s half-duration) before ended -> must NOT become Listened!
        ui.act("click_card", releaseId=2)
        ui.act("seek_to_pct", pct=0.90, duration=20)
        ui.act("advance_time", ms=2000, duration=20)
        ui.act("audio_ended")
        self.assertEqual([c["id"] for c in ui.state["cards"]], [2, 1])
        self.assertFalse(ui.card_by_id(2)["isChecked"])

        # Now on Club Tool (1), play 16s, click +10s and -10s relative seeks, play 15s (total 31s) while hidden -> waits until visible
        ui.act("set_duration", duration=120)
        ui.act("advance_time", ms=16000)
        ui.act("click_seek_forward")
        ui.act("click_seek_backward")
        ui.act("set_document_hidden", hidden=True)
        ui.act("advance_time", ms=15000)
        self.assertFalse(ui.card_by_id(1)["isChecked"])

        # Becoming visible immediately evaluates and promotes Club Tool to pending Listened
        ui.act("set_document_hidden", hidden=False)
        self.assertTrue(ui.card_by_id(1)["isChecked"])
        self.assertTrue(ui.state["dockChecked"])

        # Pausing and clicking Listen on pending-Listened Club Tool (id=1) must UNCHECK back to unlistened and purge 1_* while preserving other releases (2_0)
        ui.act("click_play_pause")
        ui.act("click_dock_listen")
        self.assertFalse(ui.card_by_id(1)["isChecked"])
        self.assertFalse(ui.state["dockChecked"])
        self.assertEqual(ui.state["auditionHistory"], ["2_0"])

    def test_resetting_playing_release_to_unlistened_does_not_rearm_or_redim_track(self):
        """Resetting an actively playing Release to unlistened must keep Audition History clear and not silently re-promote after 30s."""
        self._seed_releases([
            {
                "id": 2,
                "title": "Two Track EP",
                "artist": "Duo Artist",
                "stream_url": "https://stream.test/t1.mp3",
                "tracks": [
                    {"track_num": 1, "title": "Opening Cut", "duration": 90, "stream_url": "https://stream.test/t1.mp3"},
                    {"track_num": 2, "title": "Closing Cut", "duration": 90, "stream_url": "https://stream.test/t2.mp3"},
                ],
            },
            {"id": 1, "title": "Solo Single", "artist": "Solo Artist", "stream_url": "https://stream.test/solo.mp3", "duration": 90},
        ])
        ui = self._open_player_session()

        # Verify dynamic dock tooltips include full Track/Release and Artist metadata on playback
        ui.act("click_track", releaseId=2, trackIndex=0)
        self.assertIn("Opening Cut (Two Track EP)", ui.state["dockTitleTooltip"])
        self.assertIn("Duo Artist", ui.state["dockArtistTooltip"])

        # Audition Track 1 then Track 2 until pending Listened triggers
        ui.act("advance_time", ms=31000, duration=90)
        ui.act("click_track", releaseId=2, trackIndex=1)
        ui.act("advance_time", ms=31000, duration=90)
        self.assertTrue(ui.card_by_id(2)["isChecked"])

        # While Track 2 is STILL PLAYING, reset Release 2 back to unlistened
        ui.act("click_dock_listen")
        self.assertFalse(ui.card_by_id(2)["isChecked"])
        self.assertEqual(ui.state["auditionHistory"], [])

        # Restart from Track 1 -> Track 2 must stay undimmed and 35s on Track 1 must NOT prematurely promote
        ui.act("click_track", releaseId=2, trackIndex=0)
        self.assertFalse(ui.card_by_id(2)["tracks"][1]["isDimmed"])
        ui.act("advance_time", ms=35000, duration=90)
        self.assertFalse(ui.card_by_id(2)["isChecked"])

        # Single-track Release: promote, reset while playing, advance 35s -> must NOT silently re-promote
        ui.act("click_card", releaseId=1)
        self.assertIn("Solo Single", ui.state["dockTitleTooltip"])
        self.assertIn("Solo Artist", ui.state["dockArtistTooltip"])
        ui.act("advance_time", ms=31000, duration=90)
        self.assertTrue(ui.card_by_id(1)["isChecked"])
        ui.act("click_dock_listen")
        self.assertFalse(ui.card_by_id(1)["isChecked"])
        self.assertEqual([k for k in ui.state["auditionHistory"] if k.startswith("1_")], [])
        ui.act("advance_time", ms=35000, duration=90)
        self.assertFalse(ui.card_by_id(1)["isChecked"])

    def test_active_release_remains_anchored_when_other_cards_trigger_refetch(self):
        """Manually starring/listening Active Release keeps it anchored at 100% brightness even if curating another card triggers fetchReleases."""
        self._seed_releases([
            {"id": 3, "title": "Active Release", "stream_url": "https://stream.test/3.mp3"},
            {"id": 2, "title": "Neighbor Release", "stream_url": "https://stream.test/2.mp3"},
            {"id": 1, "title": "Next Release", "stream_url": "https://stream.test/1.mp3"},
        ])
        ui = self._open_player_session()

        # Start playing Release 3 and star it (marks is_listened=1 on backend)
        ui.act("click_card", releaseId=3)
        ui.act("click_dock_star")
        self.assertIsNotNone(ui.card_by_id(3))
        self.assertTrue(ui.card_by_id(3)["isStarred"])
        self.assertFalse(ui.card_by_id(3)["isDimmed"])

        # Curating Neighbor Release (2) triggers fetchReleases() in unlistened view -> Active Release (3) must stay anchored!
        ui.act("click_card_listen", releaseId=2)
        self.assertIsNone(ui.card_by_id(2))
        self.assertIsNotNone(ui.card_by_id(3))
        self.assertTrue(ui.card_by_id(3)["isActiveHighlight"])
        self.assertFalse(ui.card_by_id(3)["isDimmed"])

        # Transitioning playback to Next Release (1) finally archives Active Release (3)
        ui.act("click_card", releaseId=1)
        self.assertIsNone(ui.card_by_id(3))
        self.assertTrue(ui.card_by_id(1)["isActiveHighlight"])


if __name__ == "__main__":
    unittest.main()
