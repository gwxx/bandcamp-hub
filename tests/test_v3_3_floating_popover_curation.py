import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import config, database
from app.main import app
from tests.test_floating_deck_behavior import DeckHarnessSession


class TestV33FloatingPopoverSingleTrackCuration(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_v33_popover.db"
        self.patcher_config = patch.object(config, "DB_PATH", self.test_db)
        self.patcher_db = patch.object(database, "DB_PATH", self.test_db)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.test_db)
        self.patcher_config.start()
        self.patcher_db.start()
        self.patcher_api_db.start()
        database.init_db()
        self.client = TestClient(app)
        self.sessions = []

    def tearDown(self):
        for s in self.sessions:
            s.close()
        self.patcher_api_db.stop()
        self.patcher_db.stop()
        self.patcher_config.stop()
        self.tmpdir.cleanup()

    def _new_session(self):
        s = DeckHarnessSession(self.client, initial_storage={"bc_hub_auto_preload": "false"})
        self.sessions.append(s)
        return s

    def _seed_releases(self):
        now = "2026-12-18T10:00:00+00:00"
        with database.get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (
                    id, url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (1, 'https://a.bandcamp.com/album/ep1', 'Multi Cut EP', 'Artist A', '', 'https://s/a1.mp3', ?, '2026-W51', '2026-12-18', ?, ?, 0, 0, 'Bandcamp Feed');""",
                (
                    json.dumps([
                        {"track_num": 1, "title": "Opening Cut", "duration": 210, "stream_url": "https://s/a1.mp3"},
                        {"track_num": 2, "title": "Deep Cut", "duration": 230, "stream_url": "https://s/a2.mp3"},
                        {"track_num": 3, "title": "Vinyl Locked", "duration": 0, "stream_url": ""},
                    ]),
                    now,
                    now,
                ),
            )
            conn.execute(
                """INSERT INTO releases (
                    id, url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (2, 'https://b.bandcamp.com/track/solo', 'Solo Single', 'Artist B', '', 'https://s/b1.mp3', ?, '2026-W51', '2026-12-17', ?, ?, 0, 0, 'Mail');""",
                (
                    json.dumps([
                        {"track_num": 1, "title": "Solo Single", "duration": 200, "stream_url": "https://s/b1.mp3"},
                    ]),
                    now,
                    now,
                ),
            )
            conn.commit()
        database.init_db()

    def test_left_click_floating_popover_precheck_uncategorized_cancel_inline_create_and_search(self):
        self._seed_releases()
        uncat_id = self.client.get("/api/playlists").json()["uncategorized_playlist_id"]
        s = self._new_session()

        # Right-click no longer opens custom playlist popup (browser default restored)
        st_ctx = s.act("contextmenu_card_track_star", releaseId=1, trackIndex=0)
        self.assertFalse(st_ctx["playlistPopupOpen"])

        # Left-click '+' on unstarred track opens non-blocking Floating Popover (no dim backdrop) with 📥 未分類 pre-checked
        st_open = s.act("click_card_track_star", releaseId=1, trackIndex=0)
        self.assertTrue(st_open["playlistPopupOpen"])
        self.assertFalse(st_open["playlistPopupHasBackdrop"])
        self.assertEqual(st_open["playlistPopupMode"], "track")
        self.assertFalse(st_open["playlistPopupUnstarVisible"])
        self.assertFalse(st_open["playlistPopupDoneDisabled"])
        uncat_item = next(it for it in st_open["playlistPopupItems"] if it["id"] == uncat_id)
        self.assertTrue(uncat_item["isSystem"])
        self.assertEqual(uncat_item["checkState"], "checked")

        # Cancel writes NOTHING to DB
        st_cancel = s.act("click_playlist_popup_cancel")
        self.assertFalse(st_cancel["playlistPopupOpen"])
        c1 = next(c for c in st_cancel["cards"] if c["id"] == 1)
        self.assertFalse(c1["tracks"][0]["isStarred"])

        # Re-open '+' -> click '完成' (2-click commit into 未分類, multi-track does NOT promote Listened)
        s.act("click_card_track_star", releaseId=1, trackIndex=0)
        st_done = s.act("click_playlist_popup_done")
        self.assertFalse(st_done["playlistPopupOpen"])
        c1_done = next(c for c in st_done["cards"] if c["id"] == 1)
        self.assertTrue(c1_done["tracks"][0]["isStarred"])
        self.assertFalse(c1_done["isChecked"])
        self.assertEqual(self.client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 1)

        # Inline create on Enter persists empty playlist immediately & checks it in draft;
        # pressing Cancel discards assignment write while KEEPING the newly created empty playlist (Q8)!
        s.act("click_card_track_star", releaseId=1, trackIndex=1)
        st_tog = s.act("click_playlist_popup_inline_create_toggle")
        self.assertTrue(st_tog["playlistPopupInlineCreateOpen"])

        # Esc while inline create input is focused collapses ONLY the inline input, keeping popover open!
        s.act("focus_element", id="playlist-add-create-input")
        st_esc1 = s.act("press_key", key="Escape", code="Escape")
        self.assertTrue(st_esc1["playlistPopupOpen"])
        self.assertFalse(st_esc1["playlistPopupInlineCreateOpen"])

        # Re-open inline create, submit "Keep Empty Set" on Enter, then click Cancel
        s.act("click_playlist_popup_inline_create_toggle")
        st_created = s.act("set_playlist_popup_create_input", value="Keep Empty Set", submitEnter=True)
        self.assertTrue(st_created["playlistPopupOpen"])
        self.assertIn("Keep Empty Set", st_created["playlistPopupFeedback"])
        created_pl = next(it for it in st_created["playlistPopupItems"] if "Keep Empty Set" in it["text"])
        self.assertEqual(created_pl["checkState"], "checked")
        # Uncategorized was auto-unchecked when custom playlist was checked
        uncat_after = next(it for it in st_created["playlistPopupItems"] if it["id"] == uncat_id)
        self.assertEqual(uncat_after["checkState"], "unchecked")

        st_cancel2 = s.act("click_outside_playlist_popup")
        self.assertFalse(st_cancel2["playlistPopupOpen"])
        # Track 1 remains unstarred, while "Keep Empty Set" persists with 0 tracks!
        c1_after_cancel = next(c for c in st_cancel2["cards"] if c["id"] == 1)
        self.assertFalse(c1_after_cancel["tracks"][1]["isStarred"])
        pls_after = self.client.get("/api/playlists").json()["playlists"]
        keep_pl = next((p for p in pls_after if p["name"] == "Keep Empty Set"), None)
        self.assertIsNotNone(keep_pl)
        self.assertEqual(keep_pl["track_count"], 0)

        # Search filtering & no-match quick create (+ 建立「<kw>」並加入) on single-track Release 2 -> promotes Listened!
        s.act("click_card_track_star", releaseId=2, trackIndex=0)
        st_search = s.act("set_playlist_popup_search", value="Dub Techno")
        self.assertTrue(st_search["playlistPopupSearchCreateVisible"])
        self.assertIn("Dub Techno", st_search["playlistPopupSearchCreateText"])
        st_qcreate = s.act("click_playlist_popup_search_create")
        dub_item = next(it for it in st_qcreate["playlistPopupItems"] if "Dub Techno" in it["text"])
        self.assertEqual(dub_item["checkState"], "checked")
        st_commit_r2 = s.act("click_playlist_popup_done")
        # Single-track Release 2 auto-promotes Listened and leaves unlistened view!
        self.assertNotIn(2, [c["id"] for c in st_commit_r2["cards"]])

    def test_favorites_table_removes_clipboard_button_and_keeps_custom_remove_and_unstar_guard(self):
        self._seed_releases()
        pl = self.client.post("/api/playlists", json={"name": "Peak Hour"}).json()["playlist"]
        uncat_id = self.client.get("/api/playlists").json()["uncategorized_playlist_id"]
        self.client.put(f"/api/releases/1/tracks/0/playlists", json={"playlist_ids": [pl["id"]]})
        self.client.patch("/api/releases/1/tracks/1/star")  # in Uncategorized

        s = self._new_session()
        st_all = s.act("click_filter", filter="starred")
        # All Starred view: NO 📋 button, YES [✓] popover button, NO separate [✕] remove button
        self.assertEqual(len(st_all["playlistTrackRows"]), 2)
        for row in st_all["playlistTrackRows"]:
            self.assertFalse(row["hasAssignClipboardBtn"])
            self.assertTrue(row["hasStarPopoverBtn"])
            self.assertFalse(row["hasRemoveBtn"])

        # Custom playlist view ("Peak Hour"): NO 📋 button, YES [✓] popover button AND YES [✕] remove-from-playlist button
        st_pl = s.act("click_playlist_nav_item", playlistId=pl["id"])
        self.assertEqual(len(st_pl["playlistTrackRows"]), 1)
        row_pl = st_pl["playlistTrackRows"][0]
        self.assertFalse(row_pl["hasAssignClipboardBtn"])
        self.assertTrue(row_pl["hasStarPopoverBtn"])
        self.assertTrue(row_pl["hasRemoveBtn"])

        # Left-clicking [✓] in custom playlist opens single-track Floating Popover with 取消收藏 visible
        st_pop = s.act("click_playlist_row_star", releaseId=1, trackIndex=0)
        self.assertTrue(st_pop["playlistPopupOpen"])
        self.assertTrue(st_pop["playlistPopupUnstarVisible"])

        # Unchecking last custom playlist auto-checks 📥 未分類 with inline notice
        st_uncheck = s.act("click_playlist_popup_item", playlistId=pl["id"])
        uncat_row = next(it for it in st_uncheck["playlistPopupItems"] if it["id"] == uncat_id)
        self.assertEqual(uncat_row["checkState"], "checked")
        self.assertIn("未分類", st_uncheck["playlistPopupFeedback"])

        # Clicking 取消收藏 for track belonging to custom playlist prompts confirm()
        s.act("set_next_confirm", result=False)
        st_unstar_no = s.act("click_playlist_popup_unstar")
        self.assertEqual(len(st_unstar_no["confirms"]), 1)
        self.assertTrue(st_unstar_no["playlistPopupOpen"])

        s.act("set_next_confirm", result=True)
        st_unstar_yes = s.act("click_playlist_popup_unstar")
        self.assertFalse(st_unstar_yes["playlistPopupOpen"])
        self.assertEqual(len(st_unstar_yes["playlistTrackRows"]), 0)

        # Track 1 (ONLY in Uncategorized) unstars immediately via popover 取消收藏 with NO extra confirm!
        s.act("click_playlist_nav_item", playlistId=uncat_id)
        s.act("click_playlist_row_star", releaseId=1, trackIndex=1)
        st_uncat_unstar = s.act("click_playlist_popup_unstar")
        self.assertFalse(st_uncat_unstar["playlistPopupOpen"])
        self.assertEqual(len(st_uncat_unstar["confirms"]), 2)  # unchanged from the 2 confirms above!
        self.assertEqual(len(st_uncat_unstar["playlistTrackRows"]), 0)

    def test_ticket05_atomic_release_batch_api_invariants_and_system_policy(self):
        self._seed_releases()
        # Seed a trackless Degraded Release (id=3)
        with database.get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (
                    id, url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (3, 'https://c.bandcamp.com/album/deg', 'Trackless', 'Ghost', '', '', '[]', '2026-W51', '2026-12-16', '2026-12-18', '2026-12-18', 0, 0, 'Mail');"""
            )
            conn.commit()
        uncat_id = self.client.get("/api/playlists").json()["uncategorized_playlist_id"]
        pl_a = self.client.post("/api/playlists", json={"name": "Set A"}).json()["playlist"]
        pl_b = self.client.post("/api/playlists", json={"name": "Set B"}).json()["playlist"]

        # 1. Trackless Degraded Release rejected with 400
        self.assertEqual(
            self.client.put("/api/releases/3/playlists", json={"set_uncategorized": True}).status_code,
            400,
        )
        # 2. System playlist ID in add/remove rejected with 400
        self.assertEqual(
            self.client.put("/api/releases/1/playlists", json={"add_playlist_ids": [uncat_id]}).status_code,
            400,
        )
        # 3. Initial partial state on 3-track Release 1 (incl. named unplayable Track 2):
        # Track 0 in Set A, Track 1 in Uncategorized, Track 2 UNSTARRED
        self.client.put(f"/api/releases/1/tracks/0/playlists", json={"playlist_ids": [pl_a["id"]]})
        self.client.patch("/api/releases/1/tracks/1/star")

        # 4. Q11 Case B: Remove-only Set A MUST return Track 0 to Uncategorized, keep Track 1 in Uncategorized,
        # and MUST NOT star previously unstarred Track 2!
        r_rem = self.client.put("/api/releases/1/playlists", json={"remove_playlist_ids": [pl_a["id"]]})
        self.assertEqual(r_rem.status_code, 200)
        d_rem = r_rem.json()
        self.assertEqual(d_rem["is_listened"], 0, "Multi-track Release must never auto-promote Listened")
        self.assertEqual(d_rem["starred_track_count"], 2)
        self.assertEqual(d_rem["tracks"][0]["playlist_ids"], [uncat_id])
        self.assertEqual(d_rem["tracks"][1]["playlist_ids"], [uncat_id])
        self.assertFalse(d_rem["tracks"][2]["is_starred"])
        self.assertEqual(d_rem["tracks"][2]["playlist_ids"], [])

        # 5. Re-assign Track 0 -> Set A, then add Set B across whole Release:
        # Track 0 -> [Set A, Set B] (untouched Set A preserved!), Track 1 -> [Set B], Track 2 (unplayable) -> [Set B]!
        self.client.put(f"/api/releases/1/tracks/0/playlists", json={"playlist_ids": [pl_a["id"]]})
        r_add_b = self.client.put("/api/releases/1/playlists", json={"add_playlist_ids": [pl_b["id"]]})
        self.assertEqual(r_add_b.status_code, 200)
        d_add_b = r_add_b.json()
        self.assertEqual(d_add_b["starred_track_count"], 3)
        self.assertEqual(d_add_b["is_listened"], 0)
        self.assertEqual(set(d_add_b["tracks"][0]["playlist_ids"]), {pl_a["id"], pl_b["id"]})
        self.assertEqual(d_add_b["tracks"][1]["playlist_ids"], [pl_b["id"]])
        self.assertEqual(d_add_b["tracks"][2]["playlist_ids"], [pl_b["id"]])

        # 6. set_uncategorized moves all 3 tracks to Uncategorized and evicts custom playlists
        r_unc = self.client.put("/api/releases/1/playlists", json={"set_uncategorized": True})
        self.assertEqual(r_unc.status_code, 200)
        for tr in r_unc.json()["tracks"]:
            self.assertEqual(tr["playlist_ids"], [uncat_id])

        # 7. Single-track Release 2 promotes Listened=1 on batch star; unstar_all retains Listened=1!
        r_s2 = self.client.put("/api/releases/2/playlists", json={"set_uncategorized": True})
        self.assertEqual(r_s2.status_code, 200)
        self.assertEqual(r_s2.json()["is_listened"], 1)
        r_u2 = self.client.put("/api/releases/2/playlists", json={"unstar_all": True})
        self.assertEqual(r_u2.status_code, 200)
        self.assertEqual(r_u2.json()["starred_track_count"], 0)
        self.assertEqual(r_u2.json()["is_listened"], 1)

    def test_ticket05_deck_header_tristate_release_batch_popover_and_playlist_queue_mode(self):
        self._seed_releases()
        uncat_id = self.client.get("/api/playlists").json()["uncategorized_playlist_id"]
        pl_a = self.client.post("/api/playlists", json={"name": "Set A"}).json()["playlist"]
        pl_b = self.client.post("/api/playlists", json={"name": "Set B"}).json()["playlist"]

        s = self._new_session()
        # Play 3-track Release 1 (0/3 starred -> dockStarState='none', text='+')
        st0 = s.act("click_card", releaseId=1)
        self.assertEqual(st0["dockStarState"], "none")
        self.assertEqual(st0["dockStarText"], "+")

        # Click Deck header '+' -> Release Batch Mode with 📥 未分類 pre-checked (0/3 starred)!
        st_open = s.act("click_dock_star")
        self.assertTrue(st_open["playlistPopupOpen"])
        self.assertEqual(st_open["playlistPopupMode"], "release")
        self.assertIn("共 3 首", st_open["playlistPopupTrackLabel"])
        self.assertFalse(st_open["playlistPopupDoneDisabled"])
        uncat_row = next(it for it in st_open["playlistPopupItems"] if it["id"] == uncat_id)
        self.assertEqual(uncat_row["checkState"], "checked")

        # Cancel, then star ONLY Track 0 into Set A via single-track popover -> Deck header reflects partial state!
        s.act("click_playlist_popup_cancel")
        s.act("click_deck_track_star", trackIndex=0)
        s.act("click_playlist_popup_item", playlistId=pl_a["id"])
        st_refresh = s.act("click_playlist_popup_done")
        self.assertEqual(st_refresh["dockStarState"], "partial")

        # Open Deck header batch popover -> Set A is indeterminate ('−'), Set B is unchecked ('○'), Done disabled until changed
        st_batch = s.act("click_dock_star")
        self.assertTrue(st_batch["playlistPopupDoneDisabled"])
        row_a = next(it for it in st_batch["playlistPopupItems"] if it["id"] == pl_a["id"])
        row_b = next(it for it in st_batch["playlistPopupItems"] if it["id"] == pl_b["id"])
        self.assertEqual(row_a["checkState"], "indeterminate")
        self.assertEqual(row_b["checkState"], "unchecked")

        # Leave Set A untouched ('−'), check Set B ('✓') -> commit non-destructively!
        st_chk_b = s.act("click_playlist_popup_item", playlistId=pl_b["id"])
        self.assertFalse(st_chk_b["playlistPopupDoneDisabled"])
        st_done = s.act("click_playlist_popup_done")
        self.assertEqual(st_done["dockStarState"], "all")
        self.assertEqual(st_done["dockStarText"], "✓")
        rel1_tracks = self.client.get("/api/releases?filter=all").json()["weeks"][0]["releases"][0]["tracks"]
        self.assertEqual(set(rel1_tracks[0]["playlist_ids"]), {pl_a["id"], pl_b["id"]})
        self.assertEqual(rel1_tracks[1]["playlist_ids"], [pl_b["id"]])
        self.assertEqual(rel1_tracks[2]["playlist_ids"], [pl_b["id"]])

        # Verify tri-state click cycle (− -> ✓ -> ○) and Uncategorized inline warning
        st_reopen = s.act("click_dock_star")
        # Set A is '−' (Track 0 only) -> click 1 -> '✓' -> click 2 -> '○'
        st_c1 = s.act("click_playlist_popup_item", playlistId=pl_a["id"])
        self.assertEqual(next(it for it in st_c1["playlistPopupItems"] if it["id"] == pl_a["id"])["checkState"], "checked")
        st_c2 = s.act("click_playlist_popup_item", playlistId=pl_a["id"])
        self.assertEqual(next(it for it in st_c2["playlistPopupItems"] if it["id"] == pl_a["id"])["checkState"], "unchecked")
        # Click Uncategorized -> '✓' with inline warning, and test inline create in Release Batch Mode
        st_unc_warn = s.act("click_playlist_popup_item", playlistId=uncat_id)
        self.assertIn("未分類", st_unc_warn["playlistPopupFeedback"])
        s.act("click_playlist_popup_inline_create_toggle")
        st_batch_created = s.act("set_playlist_popup_create_input", value="Batch New", submitEnter=True)
        new_pl = next(it for it in st_batch_created["playlistPopupItems"] if "Batch New" in it["text"])
        self.assertEqual(new_pl["checkState"], "checked")
        s.act("click_playlist_popup_cancel")
        # Inline-created playlist stays persisted even after Cancel!
        names_after_cancel = [p["name"] for p in self.client.get("/api/playlists").json()["playlists"]]
        self.assertIn("Batch New", names_after_cancel)

        # Release-level 取消收藏 prompts confirm when any track is in custom playlist
        s.act("click_dock_star")
        s.act("set_next_confirm", result=True)
        st_unstar_all = s.act("click_playlist_popup_unstar")
        self.assertEqual(st_unstar_all["dockStarState"], "none")
        self.assertEqual(len(st_unstar_all["confirms"]), 1)

        # In Playlist Queue Mode (activePlaylistQueue), Deck header '+'/'✓' still opens Release Batch Mode for Active Release
        self.client.put(f"/api/releases/1/tracks/0/playlists", json={"playlist_ids": [pl_a["id"]]})
        s.act("click_filter", filter="starred")
        s.act("click_playlist_nav_item", playlistId=pl_a["id"])
        st_q = s.act("click_playlist_play_all")
        self.assertTrue(st_q["deckPlaylistBadgeVisible"])
        self.assertEqual(st_q["dockStarState"], "partial")
        st_q_pop = s.act("click_dock_star")
        self.assertEqual(st_q_pop["playlistPopupMode"], "release")
        # Review regression: toggling an initially-unchecked playlist ○ -> ✓ -> ○ must return Done to disabled (zero net diff)
        self.assertTrue(st_q_pop["playlistPopupDoneDisabled"])
        st_tog1 = s.act("click_playlist_popup_item", playlistId=pl_b["id"])
        self.assertFalse(st_tog1["playlistPopupDoneDisabled"])
        st_tog2 = s.act("click_playlist_popup_item", playlistId=pl_b["id"])
        self.assertTrue(st_tog2["playlistPopupDoneDisabled"])
        s.act("click_playlist_popup_cancel")

        # Review regression: playing All Starred queue, switching away from Starred filter, then unstarring via popover must prune activePlaylistQueue
        s.act("click_playlist_nav_all")
        st_all_q = s.act("click_playlist_play_all")
        self.assertEqual(len(st_all_q["deckQueueRows"]), 1)
        s.act("click_filter", filter="all")
        s.act("click_dock_star")
        s.act("set_next_confirm", result=True)
        st_after_unstar = s.act("click_playlist_popup_unstar")
        self.assertEqual(len(st_after_unstar["deckQueueRows"]), 0)

        # Review regression: single-track mode '取消收藏' (Uncategorized only -> no confirm) also prunes All Starred queue via data.track_is_starred
        s.act("click_card_track_star", releaseId=1, trackIndex=1)
        s.act("click_playlist_popup_done")
        s.act("click_filter", filter="starred")
        s.act("click_playlist_nav_all")
        st_single_q = s.act("click_playlist_play_all")
        self.assertEqual(len(st_single_q["deckQueueRows"]), 1)
        s.act("click_filter", filter="all")
        s.act("click_card_track_star", releaseId=1, trackIndex=1)
        st_single_unstar = s.act("click_playlist_popup_unstar")
        self.assertEqual(len(st_single_unstar["deckQueueRows"]), 0)


if __name__ == "__main__":
    unittest.main()
