import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


class TestUnifiedCurationAndUncategorizedPlaylist(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_adr0008.db"
        self.p_db = patch("app.database.DB_PATH", self.db_path)
        self.p_data = patch("app.database.DATA_DIR", self.data_dir)
        self.p_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.p_db.start()
        self.p_data.start()
        self.p_api_db.start()

    def tearDown(self):
        self.p_api_db.stop()
        self.p_data.stop()
        self.p_db.stop()
        self.temp_dir.cleanup()

    def test_legacy_unassigned_starred_tracks_migrate_to_uncategorized_with_first_synced_at(self):
        # Seed a pre-v3.2 DB with an unassigned starred track and no is_system column
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE releases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                artist TEXT NOT NULL,
                cover_image_url TEXT,
                entity_type TEXT DEFAULT 'album',
                entity_id TEXT,
                stream_url TEXT,
                tracks_json TEXT,
                bpm REAL,
                key TEXT,
                iso_week TEXT NOT NULL,
                is_listened INTEGER DEFAULT 0,
                is_starred INTEGER DEFAULT 0,
                source TEXT NOT NULL DEFAULT 'Mail',
                first_synced_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE playlists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_normalized TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE playlist_tracks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                playlist_id INTEGER NOT NULL,
                release_id INTEGER NOT NULL,
                track_index INTEGER NOT NULL,
                track_entity_id TEXT DEFAULT '',
                track_num INTEGER DEFAULT 0,
                track_title TEXT DEFAULT '',
                position INTEGER NOT NULL,
                added_at TEXT NOT NULL
            );
        """)
        conn.execute(
            """INSERT INTO releases (url, title, artist, iso_week, is_starred, stream_url, tracks_json, first_synced_at, updated_at)
               VALUES ('https://old.bandcamp.com/album/a', 'Old EP', 'Old Artist', '2026-W40', 1, 'https://s/1.mp3', ?, '2026-10-05T12:00:00+00:00', '2026-10-05T12:00:00+00:00');""",
            (json.dumps([{"track_num": 1, "title": "Legacy Gem", "duration": 180, "stream_url": "https://s/1.mp3", "is_starred": True}]),),
        )
        conn.commit()
        conn.close()

        from app.database import init_db
        from app.main import app
        init_db()
        # Running init_db twice must stay idempotent
        init_db()

        client = TestClient(app)
        pl_res = client.get("/api/playlists").json()
        uncat = next((p for p in pl_res["playlists"] if p.get("is_system")), None)
        self.assertIsNotNone(uncat)
        self.assertEqual(uncat["name"], "未分類")
        self.assertEqual(uncat["track_count"], 1)

        detail = client.get(f"/api/playlists/{uncat['id']}").json()
        self.assertEqual(len(detail["items"]), 1)
        self.assertEqual(detail["items"][0]["added_at"], "2026-10-05T12:00:00+00:00")

        # Uncategorized cannot be renamed or deleted
        self.assertEqual(client.patch(f"/api/playlists/{uncat['id']}", json={"name": "Nope"}).status_code, 400)
        self.assertEqual(client.delete(f"/api/playlists/{uncat['id']}").status_code, 400)

    def test_single_toggle_and_two_way_checklist_enforce_partition_invariant(self):
        from app.database import init_db, get_db_connection
        from app.main import app
        init_db()
        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, stream_url, tracks_json, first_synced_at, updated_at)
                   VALUES ('https://u.bandcamp.com/album/ep', 'Dual Cut EP', 'Artist U', '2026-W51', 'https://s/u1.mp3', ?, '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z');""",
                (json.dumps([
                    {"track_num": 1, "title": "Cut One", "duration": 180, "stream_url": "https://s/u1.mp3"},
                    {"track_num": 2, "title": "Cut Two", "duration": 200, "stream_url": "https://s/u2.mp3"},
                ]),),
            )
            conn.commit()

        client = TestClient(app)
        p1 = client.post("/api/playlists", json={"name": "PSYTECH"}).json()["playlist"]
        p2 = client.post("/api/playlists", json={"name": "HiTech"}).json()["playlist"]
        uncat_id = client.get("/api/playlists").json()["uncategorized_playlist_id"]

        session = DeckHarnessSession(client)
        try:
            # Initially unstarred: single button shows '+', no separate '+' playlist button
            t0 = session.state["cards"][0]["tracks"][0]
            self.assertFalse(t0["isStarred"])
            self.assertFalse(t0["hasPlaylistBtn"])

            # ADR-0009: Left-click '+' opens Floating Popover with 📥 未分類 pre-checked; Done commits into Uncategorized
            session.act("click_card_track_star", releaseId=1, trackIndex=0)
            self.assertTrue(session.state["playlistPopupOpen"])
            session.act("click_playlist_popup_done")
            self.assertTrue(session.state["cards"][0]["tracks"][0]["isStarred"])
            self.assertFalse(session.state["playlistPopupOpen"])
            self.assertEqual(client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 1)

            # Left-click '✓' -> Popover '取消收藏' while ONLY in Uncategorized -> immediately unstars with NO confirm prompt!
            session.act("click_card_track_star", releaseId=1, trackIndex=0)
            session.act("click_playlist_popup_unstar")
            self.assertFalse(session.state["cards"][0]["tracks"][0]["isStarred"])
            self.assertEqual(len(session.state["confirms"]), 0)
            self.assertEqual(client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 0)

            # Right-click '+' MUST NOT hijack browser context menu (ADR-0009)
            session.act("contextmenu_card_track_star", releaseId=1, trackIndex=0)
            self.assertFalse(session.state["playlistPopupOpen"])

            # Left-click '+' -> check PSYTECH -> Done auto-stars track and keeps it OUT of Uncategorized
            session.act("click_card_track_star", releaseId=1, trackIndex=0)
            self.assertTrue(session.state["playlistPopupOpen"])
            session.act("click_playlist_popup_item", playlistId=p1["id"])
            session.act("click_playlist_popup_done")
            self.assertEqual(client.get(f"/api/playlists/{p1['id']}").json()["playlist"]["track_count"], 1)
            self.assertEqual(client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 0)

            # Re-open, uncheck PSYTECH -> stays starred and automatically returns to Uncategorized on Done!
            session.act("click_card_track_star", releaseId=1, trackIndex=0)
            session.act("click_playlist_popup_item", playlistId=p1["id"])
            session.act("click_playlist_popup_done")
            self.assertEqual(client.get(f"/api/playlists/{p1['id']}").json()["playlist"]["track_count"], 0)
            self.assertEqual(client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 1)

            # Check PSYTECH & HiTech, Done, then re-open & click 取消收藏 -> MUST prompt confirm!
            session.act("click_card_track_star", releaseId=1, trackIndex=0)
            session.act("click_playlist_popup_item", playlistId=p1["id"])
            session.act("click_playlist_popup_item", playlistId=p2["id"])
            session.act("click_playlist_popup_done")
            session.act("click_card_track_star", releaseId=1, trackIndex=0)
            session.act("set_next_confirm", result=False)
            session.act("click_playlist_popup_unstar")
            self.assertEqual(len(session.state["confirms"]), 1)
            self.assertTrue(session.state["cards"][0]["tracks"][0]["isStarred"])
            session.act("click_playlist_popup_cancel")

            # Delete p1 & p2 -> track automatically returns to Uncategorized!
            client.delete(f"/api/playlists/{p1['id']}")
            self.assertEqual(client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 0)
            client.delete(f"/api/playlists/{p2['id']}")
            self.assertEqual(client.get(f"/api/playlists/{uncat_id}").json()["playlist"]["track_count"], 1)

            # Verify right-click does NOT hijack List view, Deck tracklist, or Dock header; left-click opens Popover on all
            session.act("click_view_list")
            session.act("click_list_expand", releaseId=1)
            session.act("contextmenu_list_track_star", releaseId=1, trackIndex=0)
            self.assertFalse(session.state["playlistPopupOpen"])
            session.act("click_list_track_star", releaseId=1, trackIndex=0)
            self.assertTrue(session.state["playlistPopupOpen"])
            session.act("click_playlist_popup_close")

            session.act("click_list_cover_play", releaseId=1)
            session.act("contextmenu_deck_track_star", trackIndex=0)
            self.assertFalse(session.state["playlistPopupOpen"])
            session.act("click_deck_track_star", trackIndex=0)
            self.assertTrue(session.state["playlistPopupOpen"])
            session.act("click_playlist_popup_close")

            # GET /api/releases must include uncategorized_playlist_id to avoid initial load-order race
            rel_payload = client.get("/api/releases?filter=unlistened").json()
            self.assertEqual(rel_payload.get("uncategorized_playlist_id"), uncat_id)

            # Direct POST to system 未分類 playlist must be rejected (HTTP 400, never 500 or invariant violation)
            res_sys_post = client.post(
                f"/api/playlists/{uncat_id}/tracks",
                json={"release_id": 1, "track_index": 0},
            )
            self.assertEqual(res_sys_post.status_code, 400)

            # Assign to a new custom playlist, view it in ⭐, delete it via UI confirm ->
            # in-memory track must immediately fall back to 未分類 so dockPlaylistCount == 0
            p3 = client.post("/api/playlists", json={"name": "Ephemeral Set"}).json()["playlist"]
            client.put("/api/releases/1/tracks/0/playlists", json={"playlist_ids": [p3["id"]]})
            session.act("click_filter", filter="starred")
            session.act("click_playlist_nav_item", playlistId=p3["id"])
            session.act("set_next_confirm", result=True)
            session.act("click_playlist_delete", playlistId=p3["id"])
            self.assertEqual(session.state["dockPlaylistCount"], 0)

            session.act("contextmenu_dock_star")
            self.assertFalse(session.state["playlistPopupOpen"])
            session.act("click_dock_star")
            self.assertTrue(session.state["playlistPopupOpen"])
            session.act("click_playlist_popup_close")
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
