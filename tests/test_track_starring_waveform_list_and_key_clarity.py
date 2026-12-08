import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


class TestTrackStarringWaveformListAndKeyClarity(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_feature_suite.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        uniform_wf = {
            "low": [255, 255, 255, 255],
            "mid": [255, 255, 255, 255],
            "high": [255, 255, 255, 255],
        }
        multi_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Opening Pulse",
                "duration": 200,
                "stream_url": "https://test.stream/r1-t1.mp3",
                "bpm": 128.0,
                "bpm_confidence": "high",
                "key1": "8A",
                "key1_confidence": "high",
                "key2": "8B",
                "key2_confidence": "medium",
                "waveform": uniform_wf,
                "analysis_status": "complete",
            },
            {
                "track_num": 2,
                "title": "Locked Groove",
                "duration": 240,
                "stream_url": "https://test.stream/r1-t2.mp3",
                "bpm": 132.0,
                "bpm_confidence": "high",
                "key1": "10A",
                "key1_confidence": "high",
                "key2": "10B",
                "key2_confidence": "medium",
                "key_locked": True,
                "waveform": uniform_wf,
                "analysis_status": "complete",
            },
            {
                "track_num": 3,
                "title": "Vinyl Exclusive Cut",
                "duration": 210,
                "stream_url": "",
            },
        ], ensure_ascii=False)

        single_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Solo Acid",
                "duration": 180,
                "stream_url": "https://test.stream/r2-t1.mp3",
                "bpm": 136.0,
                "bpm_confidence": "high",
                "key1": "12A",
                "key1_confidence": "high",
                "waveform": uniform_wf,
                "analysis_status": "complete",
            }
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/ep1', 'Night EP', 'Artist One', '2026-W39', 0, 0, 'https://test.stream/r1-t1.mp3', ?, 128.0, '8A', '2026-09-24', '2026-09-24'),
                   (2, 'https://bc.test/track/solo', 'Solo Acid', 'Artist Two', '2026-W39', 0, 0, 'https://test.stream/r2-t1.mp3', ?, 136.0, '12A', '2026-09-23', '2026-09-23'),
                   (3, 'https://bc.test/album/vinyl-only', 'Vinyl Only', 'Artist Three', '2026-W39', 0, 0, NULL, '[]', NULL, NULL, '2026-09-22', '2026-09-22');""",
                (multi_tracks, single_tracks),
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

    def test_studio_ryb_waveform_dark_light_played_tint_and_proportions(self):
        """Ticket 01: Verify Studio RYB palette (Dark & Light), translucent played tint, 46/32/22 proportions, legend tooltip, and List View mini waveform."""
        s = DeckHarnessSession(self.client)
        try:
            # 1. Play Track 1 (uniform [255,255,255] waveform) at progress 0% in Dark theme
            st = s.act("click_card", releaseId=1)
            self.assertTrue(st["waveformCanvasVisible"])
            self.assertIn("低頻=紅", st["deckWaveformTooltip"])
            self.assertIn("中頻=黃", st["deckWaveformTooltip"])
            self.assertIn("高頻=青", st["deckWaveformTooltip"])

            dark_fills = set(st["waveformFillStyles"])
            self.assertTrue({"#f43f5e", "#fbbf24", "#22d3ee"}.issubset(dark_fills), f"Expected Dark RYB fills, got {dark_fills}")
            # Must not use legacy monochrome-cool palette
            self.assertFalse(dark_fills & {"#0e7490", "#06b6d4", "#818cf8"})

            # Verify 46% / 32% / 22% vertical height proportions on bar 0 (x == 0)
            bar0 = [r for r in st["waveformRects"] if abs(r["x"]) < 0.01 and r["fill"] in {"#f43f5e", "#fbbf24", "#22d3ee"}]
            by_fill = {r["fill"]: r["h"] for r in bar0}
            self.assertEqual(len(by_fill), 3)
            total_h = by_fill["#f43f5e"] + by_fill["#fbbf24"] + by_fill["#22d3ee"]
            self.assertAlmostEqual(by_fill["#f43f5e"] / total_h, 0.46, delta=0.03)
            self.assertAlmostEqual(by_fill["#fbbf24"] / total_h, 0.32, delta=0.03)
            self.assertAlmostEqual(by_fill["#22d3ee"] / total_h, 0.22, delta=0.03)

            # 2. Seek to 50% -> played bars must retain translucent RYB colors, not solid gray
            st_mid = s.act("seek_to_pct", pct=0.5, duration=200)
            mid_fills = set(st_mid["waveformFillStyles"])
            self.assertTrue(any(f.startswith("rgba(244, 63, 94,") for f in mid_fills), f"Expected played red rgba in {mid_fills}")
            self.assertTrue(any(f.startswith("rgba(251, 191, 36,") for f in mid_fills), f"Expected played amber rgba in {mid_fills}")
            self.assertTrue(any(f.startswith("rgba(34, 211, 238,") for f in mid_fills), f"Expected played cyan rgba in {mid_fills}")
            self.assertFalse(mid_fills & {"#3f3f46", "#52525b", "#71717a"})

            # 3. Switch to Light theme -> high-contrast deeper RYB counterparts + translucent played RYB
            st_light = s.act("toggle_deck_theme")
            self.assertEqual(st_light["deckTheme"], "light")
            light_fills = set(st_light["waveformFillStyles"])
            self.assertTrue({"#e11d48", "#d97706", "#0891b2"}.issubset(light_fills), f"Expected Light RYB fills, got {light_fills}")
            self.assertTrue(any(f.startswith("rgba(225, 29, 72,") for f in light_fills), f"Expected light played red rgba in {light_fills}")
            self.assertTrue(any(f.startswith("rgba(217, 119, 6,") for f in light_fills), f"Expected light played amber rgba in {light_fills}")
            self.assertTrue(any(f.startswith("rgba(8, 145, 178,") for f in light_fills), f"Expected light played cyan rgba in {light_fills}")
            self.assertFalse(light_fills & {"#4f3f69", "#7d6ba6", "#a99ad0"})

            # 4. Switch to Release List View and expand Release 1 -> mini waveform uses Dark RYB + translucent played
            s.act("click_view_list")
            st_list = s.act("click_list_header", releaseId=1)
            rel1 = next(r for r in st_list["listReleases"] if r["id"] == 1)
            t0 = rel1["tracks"][0]
            mini_fills = set(t0["miniWaveformFillStyles"])
            self.assertTrue({"#f43f5e", "#fbbf24", "#22d3ee"}.issubset(mini_fills), f"Expected List mini RYB fills, got {mini_fills}")
            self.assertTrue(any(f.startswith("rgba(244, 63, 94,") for f in mini_fills), f"Expected List mini played red rgba in {mini_fills}")
        finally:
            s.close()

    def test_dual_key_anti_confusion_across_list_deck_editor_and_notation_switch(self):
        """Ticket 02: Single primary KEY in List & Deck table, Deck muted 次選 chip hidden when locked, editor alt suggestion, and notation switch."""
        s = DeckHarnessSession(self.client)
        try:
            # 1. Play Release 1 Track 1 (unlocked: key1=8A, key2=8B)
            st = s.act("click_card", releaseId=1)
            self.assertEqual(st["deckKey1Text"], "8A")
            self.assertFalse(st["deckKey2HasDot"], "Secondary key chip must not render a duplicate confidence dot")
            self.assertTrue(st["deckKey2Visible"], "Unlocked track with key2 should show muted 次選 chip")
            self.assertIn("次選", st["deckKey2BtnText"])
            self.assertIn("8B", st["deckKey2BtnText"])
            self.assertIn("↗", st["deckKey2BtnText"])

            # Deck track table must merge K1/K2 into single KEY header & cell (with lock icon on Track 2)
            self.assertIn("KEY", st["deckTrackHeaderText"])
            self.assertNotIn("K1", st["deckTrackHeaderText"])
            self.assertNotIn("K2", st["deckTrackHeaderText"])
            t0_deck = next(r for r in st["deckTrackRows"] if r["origIdx"] == 0)
            t1_deck = next(r for r in st["deckTrackRows"] if r["origIdx"] == 1)
            self.assertEqual(t0_deck["keyText"], "8A")
            self.assertIn("次選參考", t0_deck["keyTooltip"])
            self.assertIn("8B", t0_deck["keyTooltip"])
            self.assertIn("10A", t1_deck["keyText"])
            self.assertIn("🔒", t1_deck["keyText"])
            self.assertNotIn("次選參考", t1_deck["keyTooltip"])

            # 2. Switch to Release List View and expand Release 1 -> single primary KEY only (no side-by-side K2 pill)
            s.act("click_view_list")
            st_list = s.act("click_list_header", releaseId=1)
            rel1 = next(r for r in st_list["listReleases"] if r["id"] == 1)
            lt0 = rel1["tracks"][0]
            lt1 = rel1["tracks"][1]
            self.assertFalse(lt0["hasK2Pill"], "List View must not render a side-by-side K2 pill")
            self.assertEqual(lt0["k1Text"], "8A")
            self.assertIn("8A (A minor)", lt0["k1Tooltip"])
            self.assertIn("次選參考", lt0["k1Tooltip"])
            self.assertIn("8B (C major)", lt0["k1Tooltip"])
            # Track 2 is locked -> shows 🔒 and omits secondary guess from tooltip
            self.assertIn("10A", lt1["k1Text"])
            self.assertIn("🔒", lt1["k1Text"])
            self.assertNotIn("次選參考", lt1["k1Tooltip"])

            # 3. Switch to Musical notation -> updates Deck summary, 次選 chip, List View, and Key editor suggestion
            st_mus = s.act("toggle_key_notation")
            self.assertEqual(st_mus["deckKey1Text"], "Am")
            self.assertIn("次選", st_mus["deckKey2BtnText"])
            self.assertIn("C", st_mus["deckKey2BtnText"])
            rel1_mus = next(r for r in st_mus["listReleases"] if r["id"] == 1)
            self.assertEqual(rel1_mus["tracks"][0]["k1Text"], "Am")

            # 4. Promote secondary key via Deck summary 次選 chip -> locks key1=8B and hides 次選 chip!
            st_prom = s.act("click_promote_key2")
            self.assertIn("C", st_prom["deckKey1Text"])
            self.assertIn("🔒", st_prom["deckKey1Text"])
            self.assertFalse(st_prom["deckKey2Visible"], "Locked track must automatically hide Deck summary 次選 chip")

            # 5. Open manual Key editor even while locked -> algorithmic alternate suggestion row is still visible & adoptable!
            st_ed = s.act("click_key_editor_toggle")
            self.assertTrue(st_ed["keyEditorOpen"])
            self.assertTrue(st_ed["keyEditorAltVisible"])
            self.assertIn("演算法次選建議", st_ed["keyEditorAltText"])
            self.assertIn("Am", st_ed["keyEditorAltText"])

            # Click 採用次選 inside editor -> promotes old K1 (8A/Am) back to K1 and locks
            st_adopted = s.act("click_adopt_alt_key")
            self.assertFalse(st_adopted["keyEditorOpen"])
            self.assertIn("Am", st_adopted["deckKey1Text"])
            self.assertIn("🔒", st_adopted["deckKey1Text"])
            self.assertFalse(st_adopted["deckKey2Visible"])

            # 6. Unlock key -> 次選 chip reappears on Deck summary
            s.act("click_key_editor_toggle")
            st_unlocked = s.act("click_unlock_key")
            self.assertEqual(st_unlocked["deckKey1Text"], "Am")
            self.assertNotIn("🔒", st_unlocked["deckKey1Text"])
            self.assertTrue(st_unlocked["deckKey2Visible"])
            self.assertIn("C", st_unlocked["deckKey2BtnText"])
        finally:
            s.close()

    def test_csv_export_uses_primary_and_alt_key_headers_and_blanks_alt_when_locked(self):
        """Ticket 02: CSV headers are Primary Key / Alt Key, and locked tracks emit blank Alt Key."""
        resp = self.client.get("/api/export/csv?filter=all&key_notation=camelot")
        self.assertEqual(resp.status_code, 200)
        rows = list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
        headers = rows[0]
        self.assertIn("Primary Key", headers)
        self.assertIn("Alt Key", headers)
        self.assertNotIn("Key (K1)", headers)
        self.assertNotIn("Key (K2)", headers)

        pk_idx = headers.index("Primary Key")
        ak_idx = headers.index("Alt Key")
        title_idx = headers.index("Track Title")
        by_title = {r[title_idx]: r for r in rows[1:]}

        # Track 1 (unlocked) retains both Primary Key and Alt Key
        self.assertEqual(by_title["Opening Pulse"][pk_idx], "8A")
        self.assertEqual(by_title["Opening Pulse"][ak_idx], "8B")
        # Track 2 (key_locked=True) exports Primary Key only; Alt Key is blank
        self.assertEqual(by_title["Locked Groove"][pk_idx], "10A")
        self.assertEqual(by_title["Locked Groove"][ak_idx], "")

    def test_track_star_api_adr0005_state_machine_and_degraded_guard(self):
        """Ticket 03: ADR-0005 selective Listened promotion, unplayable named track starring, derived releases.is_starred, and Degraded guard."""
        # 1. Multi-track Release 1: starring Track 0 does NOT promote is_listened
        r1_star0 = self.client.patch("/api/releases/1/tracks/0/star")
        self.assertEqual(r1_star0.status_code, 200)
        d0 = r1_star0.json()
        self.assertTrue(d0["track_is_starred"])
        self.assertEqual(d0["is_starred"], 1)
        self.assertEqual(d0["starred_track_count"], 1)
        self.assertEqual(d0["is_listened"], 0)

        # Named unplayable track (Track 2, stream_url="") CAN be starred
        r1_star2 = self.client.patch("/api/releases/1/tracks/2/star")
        self.assertEqual(r1_star2.status_code, 200)
        d2 = r1_star2.json()
        self.assertTrue(d2["track_is_starred"])
        self.assertEqual(d2["starred_track_count"], 2)
        self.assertEqual(d2["is_listened"], 0)

        # Unstarring both drops derived releases.is_starred back to 0
        self.client.patch("/api/releases/1/tracks/0/star")
        r1_unstar2 = self.client.patch("/api/releases/1/tracks/2/star")
        self.assertEqual(r1_unstar2.json()["is_starred"], 0)
        self.assertEqual(r1_unstar2.json()["starred_track_count"], 0)

        # 2. Single-track Release 2: starring sole track promotes is_listened = 1; unstarring retains is_listened = 1
        r2_star = self.client.patch("/api/releases/2/tracks/0/star")
        self.assertEqual(r2_star.status_code, 200)
        self.assertTrue(r2_star.json()["track_is_starred"])
        self.assertEqual(r2_star.json()["is_starred"], 1)
        self.assertEqual(r2_star.json()["is_listened"], 1)

        r2_unstar = self.client.patch("/api/releases/2/tracks/0/star")
        self.assertFalse(r2_unstar.json()["track_is_starred"])
        self.assertEqual(r2_unstar.json()["is_starred"], 0)
        self.assertEqual(r2_unstar.json()["is_listened"], 1)

        # Re-star single-track, then toggle listened back to 0 -> starred track is retained!
        self.client.patch("/api/releases/2/tracks/0/star")
        r2_unlisten = self.client.patch("/api/releases/2/listened")
        self.assertEqual(r2_unlisten.json()["is_listened"], 0)
        self.assertEqual(r2_unlisten.json()["is_starred"], 1)

        # Idempotent true -> true on an unlisted single-track Release MUST NOT re-promote is_listened
        r2_idempotent = self.client.patch("/api/releases/2/tracks/0/star", json={"is_starred": True})
        self.assertEqual(r2_idempotent.status_code, 200)
        self.assertEqual(r2_idempotent.json()["is_listened"], 0)
        self.assertTrue(r2_idempotent.json()["track_is_starred"])

        # 3. Trackless Degraded Release 3 -> rejected with 400; out-of-range track index -> 404
        r3_star = self.client.patch("/api/releases/3/tracks/0/star")
        self.assertEqual(r3_star.status_code, 400)
        r1_oob = self.client.patch("/api/releases/1/tracks/99/star")
        self.assertEqual(r1_oob.status_code, 404)

        # 4. Legacy release-level endpoint rejects multi-track to prevent drift
        legacy_multi = self.client.patch("/api/releases/1/star")
        self.assertEqual(legacy_multi.status_code, 400)

    def test_idempotent_legacy_star_migration_and_metadata_sync_preservation(self):
        """Ticket 03: init_db migrates legacy releases.is_starred=1 once without overwriting later unstarring; refresh/sync preserve track.is_starred."""
        from app.database import init_db, get_db_connection, merge_tracks_preserving_metadata

        # Seed legacy unmigrated starred multi-track release + legacy starred Degraded Release
        legacy_tracks = json.dumps([
            {"track_num": 1, "title": "Legacy A", "duration": 180, "stream_url": "https://s/a.mp3"},
            {"track_num": 2, "title": "Legacy B", "duration": 190, "stream_url": "https://s/b.mp3"},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES
                   (10, 'https://bc.test/album/leg1', 'Legacy EP', 'Art', '2026-W39', 1, 1, 'https://s/a.mp3', ?, '2026-09-20', '2026-09-20'),
                   (11, 'https://bc.test/album/leg-deg', 'Legacy Deg', 'Art', '2026-W39', 1, 1, NULL, '[]', '2026-09-20', '2026-09-20');""",
                (legacy_tracks,),
            )
            conn.commit()

        init_db()
        with get_db_connection() as conn:
            row10 = conn.execute("SELECT is_starred, tracks_json FROM releases WHERE id = 10;").fetchone()
            row11 = conn.execute("SELECT is_starred FROM releases WHERE id = 11;").fetchone()
        migrated = json.loads(row10["tracks_json"])
        self.assertEqual([t.get("is_starred") for t in migrated], [True, True])
        self.assertEqual(row10["is_starred"], 1)
        self.assertEqual(row11["is_starred"], 0, "Legacy trackless Degraded Release must reset derived is_starred=0")

        # User unstars Track 0, then restarts server (init_db runs again) -> Track 0 MUST remain False!
        self.client.patch("/api/releases/10/tracks/0/star")
        init_db()
        with get_db_connection() as conn:
            row10_after = conn.execute("SELECT is_starred, tracks_json FROM releases WHERE id = 10;").fetchone()
        tracks_after = json.loads(row10_after["tracks_json"])
        self.assertEqual([t.get("is_starred") for t in tracks_after], [False, True])
        self.assertEqual(row10_after["is_starred"], 1)

        # Fresh metadata merge preserves is_starred and analysis fields
        fresh = [
            {"track_num": 1, "title": "Legacy A", "duration": 180, "stream_url": "https://s/a_new.mp3"},
            {"track_num": 2, "title": "Legacy B", "duration": 190, "stream_url": "https://s/b_new.mp3"},
        ]
        merged = merge_tracks_preserving_metadata(tracks_after, fresh)
        self.assertEqual([t.get("is_starred") for t in merged], [False, True])

    def test_track_level_star_controls_badges_and_s_shortcut_end_to_end(self):
        """Ticket 03: Per-track star buttons across Card/List/Deck, read-only Release count badges, and S shortcut 4-branch behavior."""
        s = DeckHarnessSession(self.client)
        try:
            # 1. Release Card View (labeled 專輯版面) has no Release-level star toggle buttons; track rows have per-track star buttons
            c1 = next(c for c in s.state["cards"] if c["id"] == 1)
            self.assertFalse(c1["hasWholeReleaseStarControl"])
            self.assertFalse(c1["starBadgeVisible"])
            self.assertTrue(all(t["hasStarBtn"] for t in c1["tracks"]))

            # Cards are ordered by id DESC: [3 (Degraded), 2 (Single), 1 (Multi)]
            # 2. Closed Deck + S shortcut on trackless Degraded Release 3 -> shows warning HUD
            s.act("press_key", key="j")  # selects Release 3
            st_s_deg = s.act("press_key", key="s")
            self.assertIn("無曲目資料", st_s_deg["hudText"])

            # 3. Closed Deck + S shortcut on single-track Release 2 -> directly stars sole track & promotes Listened!
            s.act("press_key", key="j")  # selects Release 2
            st_s_single = s.act("press_key", key="s")
            # Release 2 is not active in unlistened view, so promoting Listened removes it from unlistened view
            self.assertNotIn(2, [c["id"] for c in st_s_single["cards"]])

            # 4. Closed Deck + S shortcut on multi-track Release 1 -> shows HUD hint, no mutation!
            s.act("press_key", key="j")  # selects Release 3 (first card after reload)
            s.act("press_key", key="j")  # selects Release 1
            st_s_multi = s.act("press_key", key="s")
            self.assertIn("請先播放或點選單曲進行收藏", st_s_multi["hudText"])
            c1_after_s = next(c for c in st_s_multi["cards"] if c["id"] == 1)
            self.assertFalse(c1_after_s["starBadgeVisible"])

            # 5. Click Card track star on Release 1 Track 0 -> does NOT start playback, shows read-only ⭐ badge, stays unlistened
            st_star0 = s.act("click_card_track_star", releaseId=1, trackIndex=0)
            self.assertFalse(st_star0["dockOpen"], "Clicking track star must stopPropagation and not open playback")
            c1_s1 = next(c for c in st_star0["cards"] if c["id"] == 1)
            self.assertTrue(c1_s1["starBadgeVisible"])
            self.assertEqual(c1_s1["starBadgeText"], "⭐")
            self.assertFalse(c1_s1["isChecked"], "Starring a track in multi-track Release must not mark Release listened")
            self.assertTrue(c1_s1["tracks"][0]["isStarred"])

            # 6. Switch to List View, expand Release 1 -> no Release star button, star unplayable Track 2 (無試聽 🔒) -> badge becomes ⭐ 2
            s.act("click_view_list")
            st_exp = s.act("click_list_header", releaseId=1)
            r1_list = next(r for r in st_exp["listReleases"] if r["id"] == 1)
            self.assertFalse(r1_list["hasWholeReleaseStarControl"])
            self.assertEqual(r1_list["starBadgeText"], "⭐")
            self.assertTrue(r1_list["tracks"][2]["hasStarBtn"], "Unplayable track row must include star button")

            st_star2 = s.act("click_list_track_star", releaseId=1, trackIndex=2)
            r1_list2 = next(r for r in st_star2["listReleases"] if r["id"] == 1)
            self.assertEqual(r1_list2["starBadgeText"], "⭐ 2")
            self.assertTrue(r1_list2["tracks"][2]["isStarred"])

            # 7. Play Release 1 Track 0 in Floating Deck -> dockStarred True, Deck track table shows star toggles; press S to unstar Track 0
            st_play = s.act("click_list_track", releaseId=1, trackIndex=0)
            self.assertTrue(st_play["dockStarred"])
            self.assertTrue(st_play["deckTrackRows"][0]["isStarred"])
            self.assertFalse(st_play["deckTrackRows"][1]["isStarred"])
            self.assertTrue(st_play["deckTrackRows"][2]["isStarred"])

            st_unstar0 = s.act("press_key", key="s")
            self.assertFalse(st_unstar0["dockStarred"])
            self.assertFalse(st_unstar0["deckTrackRows"][0]["isStarred"])
            r1_after_s = next(r for r in st_unstar0["listReleases"] if r["id"] == 1)
            self.assertEqual(r1_after_s["starBadgeText"], "⭐")

            # 8. Click Deck track star on Track 1 -> stars Track 1 without switching away from Track 0
            st_deck_star1 = s.act("click_deck_track_star", trackIndex=1)
            self.assertEqual(st_deck_star1["audioSrc"], "https://test.stream/r1-t1.mp3")
            self.assertTrue(st_deck_star1["deckTrackRows"][1]["isStarred"])
            r1_after_deck = next(r for r in st_deck_star1["listReleases"] if r["id"] == 1)
            self.assertEqual(r1_after_deck["starBadgeText"], "⭐ 2")
        finally:
            s.close()

    def test_starred_view_scoping_playback_targeting_full_deck_and_anchoring(self):
        """Ticket 04: ⭐ view renders only starred tracks, targets first starred playable track, keeps full Deck tracklist, anchors Active Release on last unstar, and warns on unplayable-only starred tracks."""
        # Pre-star Track 1 (Locked Groove) on Release 1 via API
        self.client.patch("/api/releases/1/tracks/1/star")

        s = DeckHarnessSession(self.client)
        try:
            # 1. Switch to ⭐ view -> Card View renders ONLY Track 1 inside Release 1;
            #    clicking card starts Track 1 and highlights the filtered .track-item using data-orig-track-idx (NOT DOM index 0!)
            s.act("click_card", releaseId=1)  # audits Track 0 first so Track 0 is in Audition History
            s.act("click_deck_close")
            st_star = s.act("click_filter", filter="starred")
            self.assertEqual([c["id"] for c in st_star["cards"]], [1])
            c1 = st_star["cards"][0]
            self.assertEqual(len(c1["tracks"]), 1)
            self.assertEqual(c1["tracks"][0]["origIdx"], 1)
            self.assertIn("Locked Groove", c1["tracks"][0]["text"])
            self.assertFalse(c1["tracks"][0]["isDimmed"], "Filtered Track 1 must not inherit Track 0's auditioned dimming")

            st_card_play = s.act("click_card", releaseId=1)
            self.assertEqual(st_card_play["audioSrc"], "https://test.stream/r1-t2.mp3")
            c1_playing = st_card_play["cards"][0]
            self.assertTrue(c1_playing["tracks"][0]["isCurrent"], "Filtered ⭐ Card track must highlight by origIdx=1")
            self.assertIn("⏸", c1_playing["tracks"][0]["text"])
            s.act("click_deck_close")

            # 2. Switch to List View in ⭐ filter & expand Release 1 -> renders ONLY Track 1
            s.act("click_view_list")
            st_list = s.act("click_list_header", releaseId=1)
            r1 = st_list["listReleases"][0]
            self.assertEqual(len(r1["tracks"]), 1)
            self.assertEqual(r1["tracks"][0]["origIdx"], 1)
            self.assertIn("Locked Groove", r1["tracks"][0]["text"])

            # 3. Click Release 1 cover play in ⭐ view -> starts directly on Track 1 (NOT unstarred Track 0!)
            st_play = s.act("click_list_cover_play", releaseId=1)
            self.assertEqual(st_play["audioSrc"], "https://test.stream/r1-t2.mp3")
            # Opened Floating Deck still exposes full parent Release tracklist (all 3 tracks) with Track 1 starred
            self.assertEqual(len(st_play["deckTrackRows"]), 3)
            self.assertEqual([r["isStarred"] for r in st_play["deckTrackRows"]], [False, True, False])

            # 4. Unstar last starred track while Release 1 is Active Release in ⭐ view -> remains anchored until Deck closes!
            st_unstar_active = s.act("click_dock_star")
            self.assertFalse(st_unstar_active["dockStarred"])
            self.assertEqual([r["id"] for r in st_unstar_active["listReleases"]], [1], "Active Release must remain anchored in ⭐ view until transition/close")

            # Close Deck -> flushes deferred timeline refresh and removes Release 1 from ⭐ view
            st_closed = s.act("click_deck_close")
            self.assertEqual(st_closed["listReleases"], [])

            # 5. Now star ONLY unplayable Track 2 (Vinyl Exclusive Cut) on Release 1 -> ⭐ view shows Track 2; clicking card warns and does NOT play unstarred Track 0
            self.client.patch("/api/releases/1/tracks/2/star")
            s.act("click_view_card")
            st_unplayable_view = s.act("click_filter", filter="starred")
            self.assertEqual([c["id"] for c in st_unplayable_view["cards"]], [1])
            self.assertEqual(len(st_unplayable_view["cards"][0]["tracks"]), 1)
            self.assertEqual(st_unplayable_view["cards"][0]["tracks"][0]["origIdx"], 2)

            st_click_card = s.act("click_card", releaseId=1)
            self.assertFalse(st_click_card["dockOpen"], "Must not play an unstarred track when all starred tracks are unplayable")
            self.assertIn("未開放試聽", st_click_card["hudText"])

            # Unstarring inactive Release's last starred track removes it immediately from ⭐ view
            st_removed = s.act("click_card_track_star", releaseId=1, trackIndex=2)
            self.assertEqual(st_removed["cards"], [])
        finally:
            s.close()

    def test_starred_csv_export_exports_strictly_starred_tracks_only(self):
        """Ticket 04: filter=starred CSV exports strictly starred tracks (including starred unplayable tracks), omitting unstarred sibling tracks and Degraded Releases."""
        # Star Track 1 (playable, key_locked=True) and Track 2 (unplayable) of Release 1
        self.client.patch("/api/releases/1/tracks/1/star")
        self.client.patch("/api/releases/1/tracks/2/star")

        resp_starred = self.client.get("/api/export/csv?filter=starred&key_notation=camelot")
        self.assertEqual(resp_starred.status_code, 200)
        rows = list(csv.reader(io.StringIO(resp_starred.content.decode("utf-8-sig"))))
        title_idx = rows[0].index("Track Title")
        exported_titles = [r[title_idx] for r in rows[1:]]
        self.assertEqual(exported_titles, ["Locked Groove", "Vinyl Exclusive Cut"])

        # filter=all retains full catalog including unstarred tracks & Degraded Release placeholder row
        resp_all = self.client.get("/api/export/csv?filter=all&key_notation=camelot")
        rows_all = list(csv.reader(io.StringIO(resp_all.content.decode("utf-8-sig"))))
        all_titles = [r[title_idx] for r in rows_all[1:]]
        self.assertIn("Opening Pulse", all_titles)
        self.assertIn("Solo Acid", all_titles)
        self.assertIn("(No preview tracks)", all_titles)

    def test_list_view_enlarged_bpm_key_typography_six_column_grid_and_card_view_label(self):
        """Ticket 05: Enlarged 16px bold BPM/KEY in List View, finalized 6-column grid across playable & unplayable rows, and ⊞ 專輯 view-switcher label."""
        s = DeckHarnessSession(self.client)
        try:
            # 1. View-switcher button uses ⊞ 專輯 / 專輯版面
            self.assertIn("專輯", s.state["viewCardBtnText"])
            self.assertNotIn("卡片", s.state["viewCardBtnText"])
            self.assertEqual(s.state["viewCardBtnTitle"], "專輯版面")

            # 2. Switch to Release List View & expand Release 1 -> check 6-column grid & 16px bold BPM/KEY
            s.act("click_view_list")
            st_exp = s.act("click_list_header", releaseId=1)
            r1 = next(r for r in st_exp["listReleases"] if r["id"] == 1)
            expected_grid = "grid-cols-[minmax(180px,1.5fr)_76px_minmax(140px,2fr)_88px_56px_32px]"
            for tr in r1["tracks"]:
                self.assertIn(expected_grid, tr["rowClasses"])
                self.assertIn("text-base", tr["bpmClasses"])
                self.assertIn("text-base", tr["k1Classes"])
            # Playable tracks use bold emphasis on enlarged BPM & KEY
            self.assertIn("font-bold", r1["tracks"][0]["bpmClasses"])
            self.assertIn("font-bold", r1["tracks"][0]["k1Classes"])
        finally:
            s.close()

    def test_review_regressions_sort_header_unplayable_expand_starred_sync_and_modal_s_guard(self):
        """Code-review regressions: KEY sort header stays KEY, unplayable named-track Release expands in List View, sibling Deck star syncs ⭐ view, ⭐ Active Release survives unrelated fetchReleases, and S is blocked by open top modal."""
        from app.database import get_db_connection
        unplayable_only_tracks = json.dumps([
            {"track_num": 1, "title": "Vinyl Only A1", "duration": 220, "stream_url": ""},
        ])
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES (4, 'https://bc.test/album/unplayable-named', 'Named Unplayable EP', 'Artist Four', '2026-W39', 0, 0, '', ?, '2026-09-25', '2026-09-25');""",
                (unplayable_only_tracks,),
            )
            conn.commit()

        s = DeckHarnessSession(self.client)
        try:
            # 1. Deck KEY sort header stays KEY (never reverts to K1) on sort click AND release switch
            s.act("click_card", releaseId=1)
            st_sorted = s.act("click_sort_column", col="key1")
            self.assertIn("KEY", st_sorted["deckTrackHeaderText"])
            self.assertNotIn("K1", st_sorted["deckTrackHeaderText"])
            st_switched = s.act("click_card", releaseId=2)
            self.assertIn("KEY", st_switched["deckTrackHeaderText"])
            self.assertNotIn("K1", st_switched["deckTrackHeaderText"])

            # 2. Pressing S while Settings modal is open MUST NOT toggle starring on active Track
            self.assertFalse(st_switched["dockStarred"])
            s.act("open_settings")
            st_modal_s = s.act("press_key", key="s")
            self.assertFalse(st_modal_s["dockStarred"], "S shortcut must be guarded when top modal is open")
            s.act("press_key", key="Escape")  # close settings modal

            # 3. Unplayable-only named-track Release 4 expands in Release List View and lets user star its track
            s.act("click_view_list")
            st_exp4 = s.act("click_list_header", releaseId=4)
            r4 = next(r for r in st_exp4["listReleases"] if r["id"] == 4)
            self.assertTrue(r4["isExpandable"])
            self.assertTrue(r4["isExpanded"])
            self.assertEqual(len(r4["tracks"]), 1)
            self.assertTrue(r4["tracks"][0]["hasStarBtn"])
            st_star4 = s.act("click_list_track_star", releaseId=4, trackIndex=0)
            # Release 4 is a single-track Release (not active) -> ADR-0005 promotes Listened & removes from unlistened view
            self.assertNotIn(4, [r["id"] for r in st_star4["listReleases"]])

            # 4. In ⭐ view: Release 4 appears with ⭐ badge & expands cleanly; starring a sibling track from Deck immediately renders it in browse view,
            #    and anchored Active Release survives fetchReleases triggered by unstarring an inactive Release!
            self.client.patch("/api/releases/1/tracks/0/star")
            st_star_view = s.act("click_filter", filter="starred")
            r4_in_star = next(r for r in st_star_view["listReleases"] if r["id"] == 4)
            self.assertEqual(r4_in_star["starBadgeText"], "⭐")
            s.act("click_list_header", releaseId=1)
            st_play1 = s.act("click_list_cover_play", releaseId=1)
            # Star sibling Track 1 from Deck track table -> List View immediately shows 2 starred tracks
            st_sib = s.act("click_deck_track_star", trackIndex=1)
            r1_sib = next(r for r in st_sib["listReleases"] if r["id"] == 1)
            self.assertEqual([t["origIdx"] for t in r1_sib["tracks"]], [0, 1])

            # Unstar both tracks of active Release 1 -> stays anchored; then unstar inactive Release 4 -> triggers fetchReleases()
            s.act("click_deck_track_star", trackIndex=1)
            s.act("click_deck_track_star", trackIndex=0)
            # Release 4 is already expanded from step 3; unstar its sole track -> Release 4 removed, Active Release 1 MUST STAY ANCHORED in valid ISO Week 2026-W39 (never week-undefined)!
            st_after_r4_unstar = s.act("click_list_track_star", releaseId=4, trackIndex=0)
            self.assertEqual([r["id"] for r in st_after_r4_unstar["listReleases"]], [1])
            self.assertEqual([h["week"] for h in st_after_r4_unstar["weekHeaders"]], ["2026-W39"])
            self.assertEqual([w["week"] for w in st_after_r4_unstar["sidebarWeekItems"]], ["2026-W39"])

            # Closing Deck flushes deferred refresh and removes Release 1 too
            st_final = s.act("click_deck_close")
            self.assertEqual(st_final["listReleases"], [])
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
