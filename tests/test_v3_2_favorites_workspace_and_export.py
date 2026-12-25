import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import config, database
from app.main import app
from tests.test_floating_deck_behavior import DeckHarnessSession


class TestFavoritesWorkspaceAndMultiExport(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_fav_v32.db"
        self.patcher_config = patch.object(config, "DB_PATH", self.test_db)
        self.patcher_db = patch.object(database, "DB_PATH", self.test_db)
        self.patcher_config.start()
        self.patcher_db.start()
        database.init_db()
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_db.stop()
        self.patcher_config.stop()
        self.tmpdir.cleanup()

    def _seed_releases(self):
        with database.get_db_connection() as conn:
            cur1 = conn.execute(
                """
                INSERT INTO releases (
                    url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    "https://a.bandcamp.com/album/alpha",
                    "Alpha EP",
                    "Artist A",
                    "https://f4.bcbits.com/img/a1.jpg",
                    "https://t4.bcbits.com/stream/a1",
                    json.dumps([
                        {"track_num": 1, "title": "Track A1", "stream_url": "https://t4.bcbits.com/stream/a1", "duration": 210, "bpm": 128, "key1": "8A", "key2": "8B"},
                        {"track_num": 2, "title": "Track A2", "stream_url": "https://t4.bcbits.com/stream/a2", "duration": 240, "bpm": 132, "key1": "8B"},
                    ]),
                    "2026-W51",
                    "2026-12-18",
                    "2026-12-18T10:00:00+00:00",
                    "2026-12-18T10:00:00+00:00",
                    1,
                    0,
                    "Bandcamp Feed",
                ),
            )
            r1 = int(cur1.lastrowid)
            cur2 = conn.execute(
                """
                INSERT INTO releases (
                    url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    "https://b.bandcamp.com/album/beta",
                    "Beta LP",
                    "Artist B",
                    "https://f4.bcbits.com/img/b1.jpg",
                    "https://t4.bcbits.com/stream/b1",
                    json.dumps([
                        {"track_num": 1, "title": "Track B1", "stream_url": "https://t4.bcbits.com/stream/b1", "duration": 195, "bpm": 140, "key1": "11A"},
                    ]),
                    "2026-W50",
                    "2026-12-10",
                    "2026-12-10T10:00:00+00:00",
                    "2026-12-10T10:00:00+00:00",
                    0,
                    0,
                    "Mail",
                ),
            )
            r2 = int(cur2.lastrowid)
            conn.commit()
            return r1, r2

    def test_all_starred_endpoint_custom_playlist_order_and_14col_multi_playlist_csv_export(self):
        r1, r2 = self._seed_releases()
        pl_psy = self.client.post("/api/playlists", json={"name": "PSYTECH"}).json()["playlist"]
        pl_hi = self.client.post("/api/playlists", json={"name": "HiTech"}).json()["playlist"]
        uncat_id = self.client.get("/api/playlists").json()["uncategorized_playlist_id"]

        # Assign Track A1 -> PSYTECH & HiTech; Track A2 -> PSYTECH; Track B1 -> Uncategorized
        self.assertEqual(
            self.client.put(f"/api/releases/{r1}/tracks/0/playlists", json={"playlist_ids": [pl_psy["id"], pl_hi["id"]]}).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(f"/api/releases/{r1}/tracks/1/playlists", json={"playlist_ids": [pl_psy["id"]]}).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(f"/api/releases/{r2}/tracks/0/star").status_code,
            200,
        )

        # 1. GET /api/playlists/all-starred deduplicates Track A1 and includes added_at
        all_resp = self.client.get("/api/playlists/all-starred")
        self.assertEqual(all_resp.status_code, 200)
        all_data = all_resp.json()
        self.assertTrue(all_data["playlist"]["is_all_starred"])
        self.assertEqual(len(all_data["items"]), 3)
        for it in all_data["items"]:
            self.assertTrue(it.get("added_at"))

        # 2. PUT /api/playlists/order validates custom playlists only and persists order
        self.assertEqual(
            self.client.put("/api/playlists/order", json={"playlist_ids": [uncat_id, pl_psy["id"], pl_hi["id"]]}).status_code,
            400,
        )
        self.assertEqual(
            self.client.put("/api/playlists/order", json={"playlist_ids": [pl_hi["id"]]}).status_code,
            400,
        )
        ord_resp = self.client.put("/api/playlists/order", json={"playlist_ids": [pl_hi["id"], pl_psy["id"]]})
        self.assertEqual(ord_resp.status_code, 200)
        listed = self.client.get("/api/playlists").json()["playlists"]
        self.assertEqual([p["name"] for p in listed], ["未分類", "HiTech", "PSYTECH"])
        # 0-based position invariant for custom playlists (spec.md L96)
        self.assertEqual([p["position"] for p in listed if not p["is_system"]], [0, 1])

        # 3. 14-col CSV export with multi-playlist selection expands Track A1 into 2 rows
        csv_resp = self.client.get(
            f"/api/export/csv?playlist_ids={pl_hi['id']},{pl_psy['id']},{uncat_id}&key_notation=musical"
        )
        self.assertEqual(csv_resp.status_code, 200)
        raw_bytes = csv_resp.content
        self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(raw_bytes.decode("utf-8-sig"))))
        headers = rows[0]
        self.assertEqual(len(headers), 14)
        self.assertEqual(headers[0], "Playlist")
        self.assertEqual(headers[1], "ISO Week")
        self.assertEqual(headers[6], "BPM")
        self.assertEqual(headers[7], "Primary Key")
        data_rows = rows[1:]
        # HiTech: Track A1 | PSYTECH: Track A1, Track A2 | 未分類: Track B1 -> 4 rows total
        self.assertEqual([(r[0], r[5], r[7]) for r in data_rows], [
            ("HiTech", "Track A1", "Am"),
            ("PSYTECH", "Track A1", "Am"),
            ("PSYTECH", "Track A2", "C"),
            ("未分類", "Track B1", "F#m"),
        ])

        # Empty selection returns 400
        self.assertEqual(self.client.get("/api/export/csv?playlist_ids=").status_code, 400)

    def test_favorites_ui_flat_no_weeks_no_listened_dnd_added_date_sidebar_cleanup_and_export_modal(self):
        r1, r2 = self._seed_releases()
        pl_psy = self.client.post("/api/playlists", json={"name": "PSYTECH"}).json()["playlist"]
        pl_hi = self.client.post("/api/playlists", json={"name": "HiTech"}).json()["playlist"]
        uncat_id = self.client.get("/api/playlists").json()["uncategorized_playlist_id"]

        self.client.put(f"/api/releases/{r1}/tracks/0/playlists", json={"playlist_ids": [pl_psy["id"]]})
        self.client.put(f"/api/releases/{r1}/tracks/1/playlists", json={"playlist_ids": [pl_psy["id"]]})
        self.client.patch(f"/api/releases/{r2}/tracks/0/star")

        session = DeckHarnessSession(self.client)
        try:
            # Switch to ⭐ Favorites view
            state = session.act("click_filter", filter="starred")
            # FAV-02 & FAV-03: NO ISO weeks, NO timeline weeks, NO view switcher, NO listened icons
            self.assertEqual(state["weekHeaders"], [])
            self.assertFalse(state["timelineWeeksVisible"])
            self.assertFalse(state["viewModeSwitcherVisible"])
            self.assertFalse(state["hasStarredExportBar"])
            self.assertFalse(state["favoritesHasListenedToggle"])

            # FAV-04 & FAV-05: Sidebar has 未分類 + custom playlists, NO rename/delete icons in sidebar or mobile
            self.assertEqual([p["id"] for p in state["sidebarPlaylistItems"]], [uncat_id, pl_hi["id"], pl_psy["id"]])
            for item in state["sidebarPlaylistItems"]:
                self.assertFalse(item["hasRenameBtn"])
                self.assertFalse(item["hasDeleteBtn"])
            for item in state["mobilePlaylistItems"]:
                self.assertFalse(item["hasRenameBtn"])
                self.assertFalse(item["hasDeleteBtn"])

            # 全部收藏 flat table: 3 tracks, Added Date present, NO rename/delete in header, NO ↑/↓ buttons
            self.assertEqual(len(state["playlistTrackRows"]), 3)
            self.assertFalse(state["playlistHeaderHasRenameBtn"])
            self.assertFalse(state["playlistHeaderHasDeleteBtn"])
            for row in state["playlistTrackRows"]:
                self.assertRegex(row["addedDateText"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertFalse(row["hasMoveUpBtn"])
                self.assertFalse(row["hasMoveDownBtn"])

            # SYS-03: Key notation toggle must refresh 全部收藏 flat table live (8A -> Am -> 8A)
            state_mus = session.act("toggle_key_notation")
            self.assertIn("Am", {r["k1Text"] for r in state_mus["playlistTrackRows"]})
            state = session.act("toggle_key_notation")
            self.assertIn("8A", {r["k1Text"] for r in state["playlistTrackRows"]})

            # Click 未分類: header hides rename/delete; start playing 未分類 queue, switch view to 全部收藏,
            # then drag Track B1 onto PSYTECH in sidebar -> activePlaylistQueue (未分類) must sync immediately!
            state = session.act("click_playlist_nav_item", playlistId=uncat_id)
            self.assertFalse(state["playlistHeaderHasRenameBtn"])
            self.assertFalse(state["playlistHeaderHasDeleteBtn"])
            self.assertEqual(len(state["playlistTrackRows"]), 1)
            uncat_item_id = state["playlistTrackRows"][0]["itemId"]
            session.act("click_playlist_row_play", itemId=uncat_item_id)
            self.assertEqual(len(session.state["deckQueueRows"]), 1)

            state = session.act("click_playlist_nav_all")
            b1_all_row = next(r for r in state["playlistTrackRows"] if r["releaseId"] == r2)
            state = session.act("drag_playlist_row_to_sidebar", itemId=b1_all_row["itemId"], targetPlaylistId=pl_psy["id"])
            # Track B1 evicted from 未分類 (and its playing queue) and appended to PSYTECH
            self.assertEqual(len(state["deckQueueRows"]), 0)
            state = session.act("click_playlist_nav_item", playlistId=uncat_id)
            self.assertEqual(len(state["playlistTrackRows"]), 0)

            # Click PSYTECH: header SHOWS rename/delete; rows have ⠿ drag handle; drag reorder last -> first
            state = session.act("click_playlist_nav_item", playlistId=pl_psy["id"])
            self.assertTrue(state["playlistHeaderHasRenameBtn"])
            self.assertTrue(state["playlistHeaderHasDeleteBtn"])
            self.assertEqual(len(state["playlistTrackRows"]), 3)
            self.assertTrue(all(r["hasDragHandle"] for r in state["playlistTrackRows"]))
            first_id = state["playlistTrackRows"][0]["itemId"]
            last_id = state["playlistTrackRows"][2]["itemId"]

            state = session.act("drag_playlist_row", sourceItemId=last_id, targetItemId=first_id)
            self.assertEqual(state["playlistTrackRows"][0]["itemId"], last_id)

            # Drag custom sidebar playlist PSYTECH above HiTech (HiTech starts first as newest-created)
            state = session.act("drag_sidebar_playlist", sourcePlaylistId=pl_psy["id"], targetPlaylistId=pl_hi["id"])
            self.assertEqual([p["id"] for p in state["sidebarPlaylistItems"]], [uncat_id, pl_psy["id"], pl_hi["id"]])

            # FAV-06: Open export checklist modal from sidebar icon
            state = session.act("click_sidebar_export_playlists")
            self.assertTrue(state["exportModalOpen"])
            # Focus isolation: global shortcut '1' must not switch filter while export modal is open
            state = session.act("press_key", key="1")
            self.assertTrue(state["exportModalOpen"])
            self.assertTrue(state["sidebarPlaylistsPanelVisible"])
            self.assertTrue(state["playlistViewActive"])
            # Lists 未分類 + custom playlists only (NO 全部收藏)
            self.assertEqual([p["id"] for p in state["exportModalItems"]], [uncat_id, pl_psy["id"], pl_hi["id"]])

            # Deselect all -> confirm disabled; Select all -> confirm enabled
            state = session.act("click_export_deselect_all")
            self.assertTrue(state["exportConfirmDisabled"])
            state = session.act("click_export_select_all")
            self.assertFalse(state["exportConfirmDisabled"])
            state = session.act("click_export_deselect_all")
            self.assertTrue(state["exportConfirmDisabled"])

            # Check PSYTECH -> confirm enabled -> triggers 14-col CSV export URL with playlist_ids
            state = session.act("toggle_export_playlist_checkbox", playlistId=pl_psy["id"])
            self.assertFalse(state["exportConfirmDisabled"])
            state = session.act("click_export_confirm")
            self.assertIn(f"/api/export/csv?playlist_ids={pl_psy['id']}&key_notation=", state["locationHref"])

            # FAV-03 boundary protection: switch back to 'all' -> Release 1 is STILL listened in DB and UI!
            state = session.act("click_filter", filter="all")
            self.assertTrue(state["timelineWeeksVisible"])
            self.assertTrue(state["viewModeSwitcherVisible"])
            self.assertGreaterEqual(len(state["weekHeaders"]), 2)
            with database.get_db_connection() as conn:
                row = conn.execute("SELECT is_listened FROM releases WHERE id = ?;", (r1,)).fetchone()
                self.assertEqual(int(row["is_listened"]), 1)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
