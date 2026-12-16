import csv
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


class TestPlaylistPersistenceAndApi(unittest.TestCase):
    """SQLite playlists schema, pre-ADR-0007 upgrade, Starred superset API, reconciliation & RESET."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_playlists.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_data_dir = patch("app.database.DATA_DIR", self.data_dir)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_data_dir.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        multi_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Opening Pulse",
                "duration": 200,
                "stream_url": "https://test.stream/r1-t1.mp3",
                "entity_id": "1001",
                "bpm": 128.0,
                "key1": "8A",
                "key2": "8B",
                "analysis_status": "complete",
            },
            {
                "track_num": 2,
                "title": "Locked Groove",
                "duration": 240,
                "stream_url": "https://test.stream/r1-t2.mp3",
                "entity_id": "1002",
                "bpm": 132.0,
                "key1": "10A",
                "key_locked": True,
                "analysis_status": "complete",
            },
            {
                "track_num": 3,
                "title": "Vinyl Exclusive Cut",
                "duration": 210,
                "stream_url": "",
                "entity_id": "1003",
            },
        ], ensure_ascii=False)

        single_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Solo Acid",
                "duration": 180,
                "stream_url": "https://test.stream/r2-t1.mp3",
                "entity_id": "2001",
                "bpm": 136.0,
                "key1": "12A",
                "analysis_status": "complete",
            }
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/ep1', 'Night EP', 'Artist One', '2026-W50', 0, 0, 'Bandcamp Feed', 'https://test.stream/r1-t1.mp3', ?, 128.0, '8A', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00'),
                   (2, 'https://bc.test/track/solo', 'Solo Acid', 'Artist Two', '2026-W50', 0, 0, 'Mail', 'https://test.stream/r2-t1.mp3', ?, 136.0, '12A', '2026-12-09T00:00:00+00:00', '2026-12-09T00:00:00+00:00'),
                   (3, 'https://bc.test/album/vinyl-only', 'Vinyl Only', 'Artist Three', '2026-W50', 0, 0, 'Mail', NULL, '[]', NULL, NULL, '2026-12-08T00:00:00+00:00', '2026-12-08T00:00:00+00:00');""",
                (multi_tracks, single_tracks),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_data_dir.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_create_list_and_validate_playlist_names_newest_first(self):
        # Blank name rejected
        resp_blank = self.client.post("/api/playlists", json={"name": "   "})
        self.assertEqual(resp_blank.status_code, 400)

        # >60 chars rejected
        resp_long = self.client.post("/api/playlists", json={"name": "A" * 61})
        self.assertEqual(resp_long.status_code, 400)

        # Create first playlist (trimmed)
        resp1 = self.client.post("/api/playlists", json={"name": "  Warmup Techno  "})
        self.assertEqual(resp1.status_code, 201)
        p1 = resp1.json()["playlist"]
        self.assertEqual(p1["name"], "Warmup Techno")
        self.assertEqual(p1["track_count"], 0)
        self.assertEqual(p1["playable_track_count"], 0)

        # Case-insensitive duplicate rejected with 409
        resp_dup = self.client.post("/api/playlists", json={"name": "warmup techno"})
        self.assertEqual(resp_dup.status_code, 409)

        # Create second playlist (60 chars exact allowed)
        name_60 = "Peak Time " + "X" * 50
        resp2 = self.client.post("/api/playlists", json={"name": name_60})
        self.assertEqual(resp2.status_code, 201)
        p2 = resp2.json()["playlist"]

        # GET /api/playlists returns newest-first
        list_resp = self.client.get("/api/playlists")
        self.assertEqual(list_resp.status_code, 200)
        names = [p["name"] for p in list_resp.json()["playlists"]]
        self.assertEqual(names, [name_60, "Warmup Techno"])

    def test_add_track_auto_stars_promotes_single_track_blocks_duplicate_and_allows_many_to_many(self):
        p1 = self.client.post("/api/playlists", json={"name": "Set A"}).json()["playlist"]
        p2 = self.client.post("/api/playlists", json={"name": "Buy List"}).json()["playlist"]

        # Adding track from multi-track Release auto-stars track but does NOT promote Listened (ADR-0005/0007)
        r_add = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.assertEqual(r_add.status_code, 201)
        body = r_add.json()
        self.assertTrue(body["track_is_starred"])
        self.assertEqual(body["is_starred"], 1)
        self.assertEqual(body["is_listened"], 0)
        self.assertEqual(body["position"], 0)
        self.assertEqual(body["track_count"], 1)
        self.assertEqual(body["tracks"][0]["playlist_ids"], [p1["id"]])

        # Duplicate add into same playlist returns 409 with playlist name reminder and does NOT remove track
        r_dup = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.assertEqual(r_dup.status_code, 409)
        self.assertIn("Set A", r_dup.json()["detail"])

        # Same track can belong to a second playlist (many-to-many)
        r_m2m = self.client.post(f"/api/playlists/{p2['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.assertEqual(r_m2m.status_code, 201)
        self.assertEqual(set(r_m2m.json()["tracks"][0]["playlist_ids"]), {p1["id"], p2["id"]})

        # Named unplayable track (無試聽 🔒) can be added; playable_track_count stays accurate
        r_unplayable = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 2})
        self.assertEqual(r_unplayable.status_code, 201)
        self.assertEqual(r_unplayable.json()["track_count"], 2)
        self.assertEqual(r_unplayable.json()["playable_track_count"], 1)

        # Single-track Release auto-stars AND promotes Listened = 1 (ADR-0005 + ADR-0007)
        r_single = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 2, "track_index": 0})
        self.assertEqual(r_single.status_code, 201)
        self.assertEqual(r_single.json()["is_starred"], 1)
        self.assertEqual(r_single.json()["is_listened"], 1)

        # Trackless Degraded Release rejected with 400
        r_deg = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 3, "track_index": 0})
        self.assertEqual(r_deg.status_code, 400)

        # GET /api/releases exposes playlist_ids on every track
        rel_resp = self.client.get("/api/releases?filter=all")
        self.assertEqual(rel_resp.status_code, 200)
        all_rels = [r for w in rel_resp.json()["weeks"] for r in w["releases"]]
        rel1 = next(r for r in all_rels if r["id"] == 1)
        self.assertEqual(set(rel1["tracks"][0]["playlist_ids"]), {p1["id"], p2["id"]})
        self.assertEqual(rel1["tracks"][1]["playlist_ids"], [])
        self.assertEqual(rel1["tracks"][2]["playlist_ids"], [p1["id"]])

    def test_unstar_cascades_removal_from_all_playlists_compacts_positions_and_keeps_listened(self):
        p1 = self.client.post("/api/playlists", json={"name": "Cascade A"}).json()["playlist"]
        p2 = self.client.post("/api/playlists", json={"name": "Cascade B"}).json()["playlist"]

        # Add release 2 track 0 (single-track -> is_listened=1) and release 1 track 0 to p1; release 2 track 0 to p2
        self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 2, "track_index": 0})
        self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.client.post(f"/api/playlists/{p2['id']}/tracks", json={"release_id": 2, "track_index": 0})

        # Unstar release 2 track 0
        r_unstar = self.client.patch("/api/releases/2/tracks/0/star", json={"is_starred": False})
        self.assertEqual(r_unstar.status_code, 200)
        body = r_unstar.json()
        self.assertFalse(body["track_is_starred"])
        self.assertEqual(body["is_listened"], 1)  # Retained per ADR-0005
        self.assertEqual(set(body["removed_playlist_ids"]), {p1["id"], p2["id"]})
        self.assertEqual(body["tracks"][0]["playlist_ids"], [])

        # Playlist counts updated and remaining track position compacted to 0
        pl_list = {p["id"]: p for p in self.client.get("/api/playlists").json()["playlists"]}
        self.assertEqual(pl_list[p1["id"]]["track_count"], 1)
        self.assertEqual(pl_list[p2["id"]]["track_count"], 0)

        from app.database import get_db_connection
        with get_db_connection() as conn:
            row = conn.execute(
                "SELECT release_id, track_index, position FROM playlist_tracks WHERE playlist_id = ?;",
                (p1["id"],),
            ).fetchone()
            self.assertEqual((row["release_id"], row["track_index"], row["position"]), (1, 0, 0))

    def test_reconcile_playlist_tracks_across_sync_merge_refresh_fallback_and_reset(self):
        p1 = self.client.post("/api/playlists", json={"name": "Resilient Set"}).json()["playlist"]
        # Add track index 1 (entity_id=1002, 'Locked Groove') and index 0 (entity_id=1001, 'Opening Pulse')
        self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 1})
        self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 0})

        from app.database import get_db_connection, upsert_release_preserving_state
        # 1. Fallback empty scrape must NOT drop playlist memberships
        with get_db_connection() as conn:
            upsert_release_preserving_state(
                conn,
                {
                    "url": "https://bc.test/album/ep1",
                    "title": "Unknown Title",
                    "artist": "Unknown Artist",
                    "tracks_json": "[]",
                    "is_fallback": True,
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-11T00:00:00+00:00",
            )
            conn.commit()
        pl_after_fb = self.client.get("/api/playlists").json()["playlists"][0]
        self.assertEqual(pl_after_fb["track_count"], 2)

        # 2. Stream refresh where Bandcamp reordered tracks (1002 moved to index 0, 1001 moved to index 2, new intro at index 1)
        refreshed_tracks = json.dumps([
            {"track_num": 1, "title": "Locked Groove", "duration": 240, "stream_url": "https://fresh/t2.mp3", "entity_id": "1002"},
            {"track_num": 2, "title": "Bonus Interlude", "duration": 90, "stream_url": "https://fresh/t_new.mp3", "entity_id": "1099"},
            {"track_num": 3, "title": "Opening Pulse", "duration": 200, "stream_url": "https://fresh/t1.mp3", "entity_id": "1001"},
        ], ensure_ascii=False)
        mock_meta = {
            "url": "https://bc.test/album/ep1",
            "title": "Night EP",
            "artist": "Artist One",
            "stream_url": "https://fresh/t2.mp3",
            "cover_image_url": "",
            "tracks_json": refreshed_tracks,
        }
        with patch("app.routers.api.scrape_bandcamp_metadata", new=AsyncMock(return_value=mock_meta)):
            r_ref = self.client.post("/api/releases/1/refresh-stream")
            self.assertEqual(r_ref.status_code, 200)

        with get_db_connection() as conn:
            rows = conn.execute(
                "SELECT track_index, track_entity_id, position FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC;",
                (p1["id"],),
            ).fetchall()
            self.assertEqual(
                [(r["track_index"], r["track_entity_id"], r["position"]) for r in rows],
                [(0, "1002", 0), (2, "1001", 1)],
            )

        # 3. Database RESET backs up playlists and clears playlists + playlist_tracks
        r_reset = self.client.post("/api/database/reset", json={"confirmation": "RESET"})
        self.assertEqual(r_reset.status_code, 200)
        backup_name = r_reset.json()["backup"]
        self.assertTrue((self.data_dir / backup_name).exists())
        self.assertEqual(self.client.get("/api/playlists").json()["playlists"], [])

    def test_legacy_pre_playlist_schema_upgrades_cleanly_without_data_loss(self):
        legacy_db = self.data_dir / "legacy_pre_adr0007.db"
        legacy_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Legacy Starred Anthem",
                "duration": 215,
                "stream_url": "https://test.stream/legacy-1.mp3",
                "entity_id": "9001",
                "is_starred": True,
                "bpm": 127.0,
                "key1": "9A",
            }
        ], ensure_ascii=False)
        conn = sqlite3.connect(legacy_db)
        try:
            conn.executescript(
                """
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
                CREATE TABLE sync_watermark (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    last_synced_timestamp INTEGER
                );
                """
            )
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (10, 'https://bc.test/track/legacy', 'Legacy Single', 'Legacy Artist', '2026-W48', 1, 1, 'Mail',
                    'https://test.stream/legacy-1.mp3', ?, 127.0, '9A', '2026-11-26T00:00:00+00:00', '2026-11-26T00:00:00+00:00');""",
                (legacy_tracks,),
            )
            conn.execute("INSERT INTO sync_watermark (id, last_synced_timestamp) VALUES (1, 1732579200);")
            conn.commit()
        finally:
            conn.close()

        from app.database import init_db, get_db_connection
        with patch("app.database.DB_PATH", legacy_db), patch("app.routers.api.DB_PATH", legacy_db):
            # Idempotent repeated init_db() adds playlists + playlist_tracks and preserves legacy rows
            init_db()
            init_db()
            with get_db_connection() as upgraded:
                tables = {
                    r["name"]
                    for r in upgraded.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
                }
                self.assertIn("playlists", tables)
                self.assertIn("playlist_tracks", tables)
                rel_row = upgraded.execute("SELECT title, is_starred, tracks_json FROM releases WHERE id = 10;").fetchone()
                self.assertIsNotNone(rel_row)
                self.assertEqual(rel_row["title"], "Legacy Single")
                self.assertEqual(rel_row["is_starred"], 1)
                wm_row = upgraded.execute("SELECT last_synced_timestamp FROM sync_watermark WHERE id = 1;").fetchone()
                self.assertEqual(wm_row["last_synced_timestamp"], 1732579200)

            r_create = self.client.post("/api/playlists", json={"name": "Upgraded Set"})
            self.assertEqual(r_create.status_code, 201)
            pl_id = r_create.json()["playlist"]["id"]
            r_add = self.client.post(f"/api/playlists/{pl_id}/tracks", json={"release_id": 10, "track_index": 0})
            self.assertEqual(r_add.status_code, 201)
            self.assertEqual(r_add.json()["tracks"][0]["playlist_ids"], [pl_id])


class TestAddToPlaylistPopupAndUnstarCoupling(unittest.TestCase):
    """Add-to-playlist popup across Card/List/Deck, P/Esc shortcuts, duplicate warning, and unstar confirm cascade."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_ticket01_ui.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_data_dir = patch("app.database.DATA_DIR", self.data_dir)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_data_dir.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        multi_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Opening Pulse",
                "duration": 200,
                "stream_url": "https://test.stream/r1-t1.mp3",
                "entity_id": "1001",
                "bpm": 128.0,
                "key1": "8A",
                "analysis_status": "complete",
            },
            {
                "track_num": 2,
                "title": "Locked Groove",
                "duration": 240,
                "stream_url": "https://test.stream/r1-t2.mp3",
                "entity_id": "1002",
                "bpm": 132.0,
                "key1": "10A",
                "analysis_status": "complete",
            },
            {
                "track_num": 3,
                "title": "Vinyl Exclusive Cut",
                "duration": 210,
                "stream_url": "",
                "entity_id": "1003",
            },
        ], ensure_ascii=False)

        single_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Solo Acid",
                "duration": 180,
                "stream_url": "https://test.stream/r2-t1.mp3",
                "entity_id": "2001",
                "bpm": 136.0,
                "key1": "12A",
                "analysis_status": "complete",
            }
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/ep1', 'Night EP', 'Artist One', '2026-W50', 0, 0, 'Bandcamp Feed', 'https://test.stream/r1-t1.mp3', ?, 128.0, '8A', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00'),
                   (2, 'https://bc.test/track/solo', 'Solo Acid', 'Artist Two', '2026-W50', 0, 0, 'Mail', 'https://test.stream/r2-t1.mp3', ?, 136.0, '12A', '2026-12-09T00:00:00+00:00', '2026-12-09T00:00:00+00:00'),
                   (3, 'https://bc.test/album/vinyl-only', 'Vinyl Only', 'Artist Three', '2026-W50', 0, 0, 'Mail', NULL, '[]', NULL, NULL, '2026-12-08T00:00:00+00:00', '2026-12-08T00:00:00+00:00');""",
                (multi_tracks, single_tracks),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_data_dir.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_popup_create_add_duplicate_reminder_and_all_trigger_surfaces(self):
        s = DeckHarnessSession(self.client)
        try:
            # All tracks on Release Card View (including unplayable track 2) have + button; Degraded Release 3 has 0 tracks
            rel1_card = next(c for c in s.state["cards"] if c["id"] == 1)
            self.assertTrue(all(t["hasPlaylistBtn"] for t in rel1_card["tracks"]))
            rel3_card = next(c for c in s.state["cards"] if c["id"] == 3)
            self.assertEqual(rel3_card["tracks"], [])

            # 1. Click + on Release 1 Track 0 (must NOT start audio playback); popup opens with empty-state guide
            st = s.act("click_card_track_playlist", releaseId=1, trackIndex=0)
            self.assertTrue(st["playlistPopupOpen"])
            self.assertFalse(st["dockOpen"])
            self.assertIn("Opening Pulse", st["playlistPopupTrackLabel"])
            self.assertEqual(st["playlistPopupItems"], [])

            # Blank name stays open with inline validation error
            st = s.act("set_playlist_popup_create_input", value="   ", submitEnter=True)
            self.assertTrue(st["playlistPopupOpen"])
            self.assertTrue(bool(st["playlistPopupFeedback"]))

            # Inline create-and-add succeeds, auto-stars track 0, broadcasts state, and auto-closes popup
            st = s.act("set_playlist_popup_create_input", value="Warmup Set", submitEnter=True)
            self.assertFalse(st["playlistPopupOpen"])
            rel1_card = next(c for c in st["cards"] if c["id"] == 1)
            self.assertTrue(rel1_card["tracks"][0]["isStarred"])
            self.assertFalse(rel1_card["isChecked"])  # Multi-track Release does NOT promote Listened
            self.assertTrue(any(m.get("action") == "UPDATE_STATE" for m in st["broadcastMessages"]))

            # Close button and backdrop click both dismiss the popup cleanly
            st = s.act("click_card_track_playlist", releaseId=1, trackIndex=0)
            self.assertTrue(st["playlistPopupOpen"])
            st = s.act("click_playlist_popup_close")
            self.assertFalse(st["playlistPopupOpen"])
            st = s.act("click_card_track_playlist", releaseId=1, trackIndex=0)
            self.assertTrue(st["playlistPopupOpen"])
            st = s.act("click_outside_playlist_popup")
            self.assertFalse(st["playlistPopupOpen"])

            # 2. Re-open popup on Release 1 Track 0 -> Warmup Set shows ✓ 已加入; clicking it keeps popup open & reminds
            st = s.act("click_card_track_playlist", releaseId=1, trackIndex=0)
            self.assertTrue(st["playlistPopupOpen"])
            self.assertEqual(len(st["playlistPopupItems"]), 1)
            pl_id = st["playlistPopupItems"][0]["id"]
            self.assertTrue(st["playlistPopupItems"][0]["alreadyAdded"])

            # Duplicate name on create stays open with error
            st = s.act("set_playlist_popup_create_input", value="warmup set", submitEnter=True)
            self.assertTrue(st["playlistPopupOpen"])
            self.assertIn("已存在", st["playlistPopupFeedback"])

            # Clicking already-added playlist keeps popup open, reminds in popup + HUD, and does NOT remove track
            st = s.act("click_playlist_popup_item", playlistId=pl_id)
            self.assertTrue(st["playlistPopupOpen"])
            self.assertIn("Warmup Set", st["playlistPopupFeedback"])
            self.assertIn("Warmup Set", st["hudText"])
            self.assertTrue(st["playlistPopupItems"][0]["alreadyAdded"])

            # Esc closes popup cleanly
            st = s.act("press_key", key="Escape", code="Escape")
            self.assertFalse(st["playlistPopupOpen"])

            # 3. Release List View expanded tracks also have + button; click unplayable track 2 + button and add to Warmup Set
            st = s.act("click_view_list")
            st = s.act("click_list_expand", releaseId=1)
            rel1_list = next(r for r in st["listReleases"] if r["id"] == 1)
            self.assertTrue(all(t["hasPlaylistBtn"] for t in rel1_list["tracks"]))
            st = s.act("click_list_track_playlist", releaseId=1, trackIndex=2)
            self.assertTrue(st["playlistPopupOpen"])
            st = s.act("click_playlist_popup_item", playlistId=pl_id)
            self.assertFalse(st["playlistPopupOpen"])
            rel1_list = next(r for r in st["listReleases"] if r["id"] == 1)
            self.assertTrue(rel1_list["tracks"][2]["isStarred"])

            # 4. Floating Deck header + drawer rows have + button; playing single-track Release 2 + pressing P opens popup
            #    Adding Release 2 Track 0 promotes Listened=1 while anchoring Active Release in unlistened view!
            st = s.act("click_view_card")
            st = s.act("click_card", releaseId=2)
            self.assertTrue(st["dockOpen"])
            self.assertTrue(st["dockHasPlaylistBtn"])
            self.assertTrue(all(t["hasPlaylistBtn"] for t in st["deckTrackRows"]))

            st = s.act("press_key", key="p", code="KeyP")
            self.assertTrue(st["playlistPopupOpen"])
            self.assertIn("Solo Acid", st["playlistPopupTrackLabel"])

            st = s.act("click_playlist_popup_item", playlistId=pl_id)
            self.assertFalse(st["playlistPopupOpen"])
            self.assertTrue(st["dockStarred"])
            self.assertTrue(st["dockChecked"])
            # Anchored in unlistened view while still Active Release
            self.assertTrue(any(c["id"] == 2 for c in st["cards"]))

            # Clicking Deck drawer + button and submitting via Create button creates and adds cleanly
            st = s.act("click_deck_track_playlist", trackIndex=0)
            self.assertTrue(st["playlistPopupOpen"])
            st = s.act("set_playlist_popup_create_input", value="Afterhours Set", submitEnter=False)
            st = s.act("click_playlist_popup_create")
            self.assertFalse(st["playlistPopupOpen"])
            self.assertEqual(st["dockPlaylistCount"], 2)
        finally:
            s.close()

    def test_p_shortcut_without_deck_and_unstar_confirmation_cascade(self):
        s = DeckHarnessSession(self.client)
        try:
            # flatCards order (ORDER BY id DESC): [Release 3 (Degraded), Release 2 (Single), Release 1 (Multi)]
            # 1. Select Release 3 (Degraded) -> press P -> HUD warning
            st = s.act("press_key", key="j", code="KeyJ")
            st = s.act("press_key", key="p", code="KeyP")
            self.assertFalse(st["playlistPopupOpen"])
            self.assertIn("無曲目", st["hudText"])

            # 2. Move cursor to Release 2 (single-track) -> press P -> popup opens for Solo Acid
            st = s.act("press_key", key="j", code="KeyJ")
            st = s.act("press_key", key="p", code="KeyP")
            self.assertTrue(st["playlistPopupOpen"])
            self.assertIn("Solo Acid", st["playlistPopupTrackLabel"])
            st = s.act("set_playlist_popup_create_input", value="Guardrail Set", submitEnter=True)
            self.assertFalse(st["playlistPopupOpen"])

            # 3. Switch to filter=all: order (is_listened ASC, id DESC) is [Release 3 (0), Release 1 (0), Release 2 (1)].
            #    selectedReleaseId is Release 2 (idx 2); press K once to select Release 1 (multi-track) -> press P -> HUD guide!
            st = s.act("click_filter", filter="all")
            st = s.act("press_key", key="k", code="KeyK")
            st = s.act("press_key", key="p", code="KeyP")
            self.assertFalse(st["playlistPopupOpen"])
            self.assertIn("單曲", st["hudText"])

            # Unstar a track belonging to 0 playlists -> 1-click immediate without confirm
            st = s.act("click_card_track_star", releaseId=1, trackIndex=1)
            self.assertEqual(len(st["confirms"]), 0)
            st = s.act("click_card_track_star", releaseId=1, trackIndex=1)
            self.assertEqual(len(st["confirms"]), 0)

            # Unstar Release 2 Track 0 (belongs to 1 playlist): user cancels confirm -> stays starred & in playlist
            st = s.act("set_next_confirm", result=False)
            st = s.act("click_card_track_star", releaseId=2, trackIndex=0)
            self.assertEqual(len(st["confirms"]), 1)
            self.assertIn("1 份播放清單", st["confirms"][0])
            rel2_card = next(c for c in st["cards"] if c["id"] == 2)
            self.assertTrue(rel2_card["tracks"][0]["isStarred"])

            # User accepts confirm -> unstars track, cascades removal from playlist, retains Listened
            st = s.act("set_next_confirm", result=True)
            st = s.act("click_card_track_star", releaseId=2, trackIndex=0)
            self.assertEqual(len(st["confirms"]), 2)
            rel2_card = next(c for c in st["cards"] if c["id"] == 2)
            self.assertFalse(rel2_card["tracks"][0]["isStarred"])
            self.assertTrue(rel2_card["isChecked"])
            pl_summary = self.client.get("/api/playlists").json()["playlists"][0]
            self.assertEqual(pl_summary["track_count"], 0)
        finally:
            s.close()


class TestStarredPlaylistNavViewReorderAndFilter(unittest.TestCase):
    """Playlist rename/delete/get/remove/reorder APIs, ⭐ sidebar & mobile nav, specific playlist view, reorder & filter."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_ticket02.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_data_dir = patch("app.database.DATA_DIR", self.data_dir)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_data_dir.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        ep_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Deep Horizon",
                "duration": 210,
                "stream_url": "https://test.stream/r1-t1.mp3",
                "entity_id": "101",
                "bpm": 124.0,
                "key1": "8A",
                "key2": "8B",
                "analysis_status": "complete",
            },
            {
                "track_num": 2,
                "title": "Vinyl Secret",
                "duration": 195,
                "stream_url": "",
                "entity_id": "102",
            },
        ], ensure_ascii=False)

        mail_tracks = json.dumps([
            {
                "track_num": 1,
                "title": "Acid Runner",
                "duration": 250,
                "stream_url": "https://test.stream/r2-t1.mp3",
                "entity_id": "201",
                "bpm": 135.0,
                "key1": "11A",
                "key_locked": True,
                "analysis_status": "complete",
            }
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/horizon', 'Horizon EP', 'Feed Artist', '2026-W50', 0, 0, 'Bandcamp Feed', 'https://test.stream/r1-t1.mp3', ?, 124.0, '8A', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00'),
                   (2, 'https://bc.test/track/acid', 'Acid Single', 'Mail Producer', '2026-W49', 0, 0, 'Mail', 'https://test.stream/r2-t1.mp3', ?, 135.0, '11A', '2026-12-03T00:00:00+00:00', '2026-12-03T00:00:00+00:00');""",
                (ep_tracks, mail_tracks),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_data_dir.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_rename_delete_remove_and_reorder_api_contracts(self):
        p1 = self.client.post("/api/playlists", json={"name": "techno"}).json()["playlist"]
        p2 = self.client.post("/api/playlists", json={"name": "House"}).json()["playlist"]

        # Rename allows self-casing change, rejects colliding with another playlist, rejects blank/oversize
        r_case = self.client.patch(f"/api/playlists/{p1['id']}", json={"name": "  Techno  "})
        self.assertEqual(r_case.status_code, 200)
        self.assertEqual(r_case.json()["playlist"]["name"], "Techno")
        self.assertEqual(self.client.patch(f"/api/playlists/{p1['id']}", json={"name": "house"}).status_code, 409)
        self.assertEqual(self.client.patch(f"/api/playlists/{p1['id']}", json={"name": "  "}).status_code, 400)
        self.assertEqual(self.client.patch(f"/api/playlists/{p1['id']}", json={"name": "X" * 61}).status_code, 400)

        # Add 3 tracks to p1 in order: (1,0), (1,1), (2,0)
        i1 = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 0}).json()["item_id"]
        i2 = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 1}).json()["item_id"]
        i3 = self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 2, "track_index": 0}).json()["item_id"]

        # Reorder validation: incomplete/duplicate/foreign rejected with 400
        self.assertEqual(self.client.put(f"/api/playlists/{p1['id']}/tracks/order", json={"item_ids": [i1, i2]}).status_code, 400)
        self.assertEqual(self.client.put(f"/api/playlists/{p1['id']}/tracks/order", json={"item_ids": [i1, i1, i3]}).status_code, 400)

        # Valid reorder persists exact sequence [i3, i1, i2]
        r_ord = self.client.put(f"/api/playlists/{p1['id']}/tracks/order", json={"item_ids": [i3, i1, i2]})
        self.assertEqual(r_ord.status_code, 200)
        detail = self.client.get(f"/api/playlists/{p1['id']}").json()
        self.assertEqual([it["item_id"] for it in detail["items"]], [i3, i1, i2])
        self.assertEqual([it["position"] for it in detail["items"]], [0, 1, 2])

        # Removing an item retains Starred on the track and compacts remaining positions
        r_rem = self.client.delete(f"/api/playlists/{p1['id']}/tracks/{i1}")
        self.assertEqual(r_rem.status_code, 200)
        detail2 = self.client.get(f"/api/playlists/{p1['id']}").json()
        self.assertEqual([it["item_id"] for it in detail2["items"]], [i3, i2])
        self.assertEqual([it["position"] for it in detail2["items"]], [0, 1])

        rel_resp = self.client.get("/api/releases?filter=starred").json()
        rels = {r["id"]: r for w in rel_resp["weeks"] for r in w["releases"]}
        self.assertTrue(rels[1]["tracks"][0]["is_starred"])  # Retained Starred!

        # Deleting playlist deletes container but retains Starred on all its tracks
        r_del = self.client.delete(f"/api/playlists/{p1['id']}")
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(self.client.get(f"/api/playlists/{p1['id']}").status_code, 404)
        rels_after = {r["id"]: r for w in self.client.get("/api/releases?filter=starred").json()["weeks"] for r in w["releases"]}
        self.assertTrue(rels_after[2]["tracks"][0]["is_starred"])
        self.assertTrue(rels_after[1]["tracks"][1]["is_starred"])

    def test_starred_sidebar_specific_playlist_view_reorder_filter_and_delete(self):
        p_empty = self.client.post("/api/playlists", json={"name": "Empty Set"}).json()["playlist"]
        p_main = self.client.post("/api/playlists", json={"name": "Club Warmup"}).json()["playlist"]
        self.client.post(f"/api/playlists/{p_main['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.client.post(f"/api/playlists/{p_main['id']}/tracks", json={"release_id": 1, "track_index": 1})
        self.client.post(f"/api/playlists/{p_main['id']}/tracks", json={"release_id": 2, "track_index": 0})

        s = DeckHarnessSession(self.client)
        try:
            # Outside ⭐ filter: sidebar playlists panel hidden, view switcher visible
            self.assertFalse(s.state["sidebarPlaylistsPanelVisible"])
            self.assertTrue(s.state["viewModeSwitcherVisible"])

            # Switch to ⭐ filter: sidebar playlists panel & mobile bar visible, newest-first order, view switcher still visible in All Starred
            st = s.act("click_filter", filter="starred")
            self.assertTrue(st["sidebarPlaylistsPanelVisible"])
            self.assertTrue(st["mobilePlaylistsBarVisible"])
            self.assertTrue(st["viewModeSwitcherVisible"])
            self.assertTrue(st["timelineWeeksVisible"])
            self.assertEqual([p["id"] for p in st["sidebarPlaylistItems"]], [p_main["id"], p_empty["id"]])
            self.assertEqual([p["id"] for p in st["mobilePlaylistItems"]], [p_main["id"], p_empty["id"]])
            self.assertTrue(all(p["hasRenameBtn"] and p["hasDeleteBtn"] for p in st["mobilePlaylistItems"]))

            # Mobile bar rename & delete controls work directly
            st = s.act("click_mobile_playlist_rename", playlistId=p_empty["id"])
            self.assertTrue(st["playlistNameModalOpen"])
            st = s.act("set_playlist_name_input", value="Empty Set Mobile", submitEnter=True)
            self.assertFalse(st["playlistNameModalOpen"])
            self.assertTrue(any("Empty Set Mobile" in p["text"] for p in st["mobilePlaylistItems"]))
            st = s.act("set_next_confirm", result=True)
            st = s.act("click_mobile_playlist_delete", playlistId=p_empty["id"])
            self.assertEqual([p["id"] for p in st["mobilePlaylistItems"]], [p_main["id"]])

            # Sidebar ＋ 新增 modal: cancel leaves list unchanged; submit creates Empty Set directly
            st = s.act("click_sidebar_create_playlist")
            self.assertTrue(st["playlistNameModalOpen"])
            st = s.act("click_playlist_name_cancel")
            self.assertFalse(st["playlistNameModalOpen"])
            self.assertEqual([p["id"] for p in st["sidebarPlaylistItems"]], [p_main["id"]])

            st = s.act("click_sidebar_create_playlist")
            self.assertTrue(st["playlistNameModalOpen"])
            st = s.act("set_playlist_name_input", value="Empty Set", submitEnter=False)
            st = s.act("click_playlist_name_submit")
            self.assertFalse(st["playlistNameModalOpen"])
            p_empty2_id = next(p["id"] for p in st["sidebarPlaylistItems"] if "Empty Set" in p["text"])

            # Open empty playlist -> hides view switcher & ISO weeks, shows empty-state guide
            st = s.act("click_playlist_nav_item", playlistId=p_empty2_id)
            self.assertTrue(st["playlistViewActive"])
            self.assertFalse(st["viewModeSwitcherVisible"])
            self.assertFalse(st["timelineWeeksVisible"])
            self.assertIn("尚無單曲", st["playlistEmptyStateText"])

            # Open Club Warmup -> shows 3 ordered tracks across releases
            st = s.act("click_playlist_nav_item", playlistId=p_main["id"])
            self.assertEqual(st["playlistViewTitle"], "Club Warmup")
            self.assertEqual(len(st["playlistTrackRows"]), 3)
            self.assertEqual([r["releaseId"] for r in st["playlistTrackRows"]], [1, 1, 2])
            self.assertTrue(st["playlistTrackRows"][0]["moveUpDisabled"])
            self.assertFalse(st["playlistTrackRows"][2]["moveUpDisabled"])

            # Move 3rd track (Acid Runner) up -> becomes 2nd track, then move down and back up to verify both directions
            third_item_id = st["playlistTrackRows"][2]["itemId"]
            st = s.act("click_playlist_move_up", itemId=third_item_id)
            self.assertEqual([r["releaseId"] for r in st["playlistTrackRows"]], [1, 2, 1])
            st = s.act("click_playlist_move_down", itemId=third_item_id)
            self.assertEqual([r["releaseId"] for r in st["playlistTrackRows"]], [1, 1, 2])
            st = s.act("click_playlist_move_up", itemId=third_item_id)
            self.assertEqual([r["releaseId"] for r in st["playlistTrackRows"]], [1, 2, 1])

            # Search by track title filters live and disables manual reorder
            st = s.act("set_search", query="Acid Runner")
            self.assertEqual(len(st["playlistTrackRows"]), 1)
            self.assertEqual(st["playlistTrackRows"][0]["releaseId"], 2)
            self.assertTrue(st["playlistTrackRows"][0]["moveUpDisabled"])
            self.assertTrue(st["playlistTrackRows"][0]["moveDownDisabled"])

            # Clear search, filter by Release Source = feed -> shows only Feed tracks & pauses reorder
            st = s.act("set_search", query="")
            st = s.act("set_source_filter", source="feed")
            self.assertEqual(len(st["playlistTrackRows"]), 2)
            self.assertTrue(all(r["source"] == "Bandcamp Feed" for r in st["playlistTrackRows"]))
            self.assertTrue(all(r["moveUpDisabled"] and r["moveDownDisabled"] for r in st["playlistTrackRows"]))

            # Restore source=all -> reorder restored
            st = s.act("set_source_filter", source="all")
            self.assertEqual(len(st["playlistTrackRows"]), 3)
            self.assertFalse(st["playlistTrackRows"][1]["moveUpDisabled"])

            # Rename Club Warmup via modal
            st = s.act("click_playlist_rename", playlistId=p_main["id"])
            self.assertTrue(st["playlistNameModalOpen"])
            st = s.act("set_playlist_name_input", value="Club Warmup v2", submitEnter=True)
            self.assertFalse(st["playlistNameModalOpen"])
            self.assertEqual(st["playlistViewTitle"], "Club Warmup v2")

            # Remove track from playlist -> retains Starred in ⭐ All Starred
            st = s.act("click_playlist_remove_item", itemId=third_item_id)
            self.assertEqual(len(st["playlistTrackRows"]), 2)

            # Delete active playlist -> confirms, switches back to All Starred, restores view switcher & retains Starred tracks
            st = s.act("set_next_confirm", result=True)
            st = s.act("click_playlist_delete", playlistId=p_main["id"])
            self.assertFalse(st["playlistViewActive"])
            self.assertTrue(st["viewModeSwitcherVisible"])
            self.assertTrue(st["timelineWeeksVisible"])
            self.assertTrue(any(c["id"] == 2 for c in st["cards"]))
            self.assertTrue(any("Club Warmup v2" in c for c in st["confirms"]))
        finally:
            s.close()


class TestFloatingDeckPlaylistQueuePlayback(unittest.TestCase):
    """Floating Deck playlist queue mode, cross-release [/] & ended progression skipping unplayable tracks, drawer queue sync & auto-exit."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_ticket03.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_data_dir = patch("app.database.DATA_DIR", self.data_dir)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_data_dir.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        r1_tracks = json.dumps([
            {"track_num": 1, "title": "R1 Track A", "duration": 180, "stream_url": "https://test.stream/r1-a.mp3", "entity_id": "11", "bpm": 125.0, "key1": "8A", "analysis_status": "complete"},
            {"track_num": 2, "title": "R1 Unplayable", "duration": 200, "stream_url": "", "entity_id": "12"},
            {"track_num": 3, "title": "R1 Sibling Not In Playlist", "duration": 190, "stream_url": "https://test.stream/r1-c.mp3", "entity_id": "13", "bpm": 126.0, "key1": "9A"},
        ], ensure_ascii=False)
        r2_tracks = json.dumps([
            {"track_num": 1, "title": "R2 Closer", "duration": 210, "stream_url": "https://test.stream/r2-a.mp3", "entity_id": "21", "bpm": 130.0, "key1": "10A", "analysis_status": "complete"},
        ], ensure_ascii=False)
        r3_tracks = json.dumps([
            {"track_num": 1, "title": "R3 Encore", "duration": 220, "stream_url": "https://test.stream/r3-a.mp3", "entity_id": "31", "bpm": 134.0, "key1": "11A", "analysis_status": "complete"},
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/r1', 'Release One', 'Artist 1', '2026-W50', 0, 0, 'Bandcamp Feed', 'https://test.stream/r1-a.mp3', ?, 125.0, '8A', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00'),
                   (2, 'https://bc.test/track/r2', 'Release Two', 'Artist 2', '2026-W50', 0, 0, 'Mail', 'https://test.stream/r2-a.mp3', ?, 130.0, '10A', '2026-12-09T00:00:00+00:00', '2026-12-09T00:00:00+00:00'),
                   (3, 'https://bc.test/track/r3', 'Release Three', 'Artist 3', '2026-W49', 0, 0, 'Mail', 'https://test.stream/r3-a.mp3', ?, 134.0, '11A', '2026-12-02T00:00:00+00:00', '2026-12-02T00:00:00+00:00');""",
                (r1_tracks, r2_tracks, r3_tracks),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_data_dir.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_playlist_queue_playback_skips_unplayable_syncs_drawer_survives_removal_and_exits_on_release_play(self):
        # Playlist order: [R1 Track A (playable), R1 Unplayable (skip!), R2 Closer (playable), R3 Encore (playable)]
        pl = self.client.post("/api/playlists", json={"name": "Peak Hour Set"}).json()["playlist"]
        item1 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 1, "track_index": 0}).json()["item_id"]
        item2 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 1, "track_index": 1}).json()["item_id"]
        item3 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 2, "track_index": 0}).json()["item_id"]
        item4 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 3, "track_index": 0}).json()["item_id"]

        pl_unplayable_only = self.client.post("/api/playlists", json={"name": "Vinyl Wishlist"}).json()["playlist"]
        self.client.post(f"/api/playlists/{pl_unplayable_only['id']}/tracks", json={"release_id": 1, "track_index": 1})

        s = DeckHarnessSession(self.client)
        try:
            st = s.act("click_filter", filter="starred")

            # Unplayable-only playlist Play All shows clean HUD notice without opening Deck
            st = s.act("click_playlist_nav_item", playlistId=pl_unplayable_only["id"])
            st = s.act("click_playlist_play_all")
            self.assertFalse(st["dockOpen"])
            self.assertIn("無可試聽", st["hudText"])

            # Open Peak Hour Set and click ▶ 播放清單 -> plays item1 (R1 Track A), shows playlist badge & 4-item queue in Deck drawer
            st = s.act("click_playlist_nav_item", playlistId=pl["id"])
            st = s.act("click_playlist_play_all")
            self.assertTrue(st["dockOpen"])
            self.assertTrue(st["deckPlaylistBadgeVisible"])
            self.assertIn("Peak Hour Set", st["deckPlaylistBadgeText"])
            self.assertEqual(st["audioSrc"], "https://test.stream/r1-a.mp3")
            self.assertEqual([r["itemId"] for r in st["deckQueueRows"]], [item1, item2, item3, item4])
            self.assertTrue(st["deckQueueRows"][0]["isCurrent"])

            # Press ] -> skips R1 Unplayable (item2) and R1 Sibling (not in playlist!), jumps directly to R2 Closer (item3)!
            st = s.act("press_key", key="]", code="BracketRight")
            self.assertEqual(st["audioSrc"], "https://test.stream/r2-a.mp3")
            self.assertTrue(st["deckQueueRows"][2]["isCurrent"])

            # Press [ -> skips R1 Unplayable backward and returns directly to R1 Track A (item1)!
            st = s.act("press_key", key="[", code="BracketLeft")
            self.assertEqual(st["audioSrc"], "https://test.stream/r1-a.mp3")

            # Click item4 directly inside Deck drawer queue -> jumps to R3 Encore across Releases
            st = s.act("click_deck_queue_item", itemId=item4)
            self.assertEqual(st["audioSrc"], "https://test.stream/r3-a.mp3")
            self.assertTrue(st["deckQueueRows"][3]["isCurrent"])

            # Audio ended at end of playlist stops gracefully with boundary HUD (does NOT jump to unrelated releases)
            st = s.act("audio_ended")
            self.assertEqual(st["audioSrc"], "https://test.stream/r3-a.mp3")
            self.assertIn("最末首", st["hudText"])

            # Play item1, then remove item1 mid-playback -> audio MUST continue uninterrupted, then audio_ended advances to item3!
            st = s.act("click_playlist_row_play", itemId=item1)
            self.assertEqual(st["audioSrc"], "https://test.stream/r1-a.mp3")
            self.assertFalse(st["audioPaused"])
            st = s.act("click_playlist_remove_item", itemId=item1)
            self.assertEqual(st["audioSrc"], "https://test.stream/r1-a.mp3")
            self.assertFalse(st["audioPaused"])
            st = s.act("audio_ended")
            self.assertEqual(st["audioSrc"], "https://test.stream/r2-a.mp3")

            # Return to normal browse (filter=all) and play Release 1 -> exits Playlist Queue Mode & restores Release drawer!
            st = s.act("click_filter", filter="all")
            st = s.act("click_card", releaseId=1)
            self.assertFalse(st["deckPlaylistBadgeVisible"])
            self.assertEqual(st["deckQueueRows"], [])
            self.assertEqual(len(st["deckTrackRows"]), 3)
            self.assertIn("Release One", st["drawerTitleText"])
        finally:
            s.close()


class TestTargetedPlaylistCsvExportAndSingleEntry(unittest.TestCase):
    """Single CSV export entry in ⭐ view, target dropdown sync, playlist-ordered 13-col CSV, UTF-8 filename, search non-truncation & empty guard."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_ticket04.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_data_dir = patch("app.database.DATA_DIR", self.data_dir)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_data_dir.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        r1_tracks = json.dumps([
            {"track_num": 1, "title": "First Cut", "duration": 200, "stream_url": "https://test.stream/r1-t1.mp3", "entity_id": "101", "bpm": 128.0, "key1": "8A", "key2": "8B", "analysis_status": "complete"},
            {"track_num": 2, "title": "Vinyl Hidden", "duration": 190, "stream_url": "", "entity_id": "102"},
        ], ensure_ascii=False)
        r2_tracks = json.dumps([
            {"track_num": 1, "title": "Locked Anthem", "duration": 245, "stream_url": "https://test.stream/r2-t1.mp3", "entity_id": "201", "bpm": 134.0, "key1": "10A", "key2": "10B", "key_locked": True, "analysis_status": "complete"},
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/ep1', 'EP One', 'Artist One', '2026-W50', 0, 0, 'Bandcamp Feed', 'https://test.stream/r1-t1.mp3', ?, 128.0, '8A', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00'),
                   (2, 'https://bc.test/track/anthem', 'Anthem Single', 'Artist Two', '2026-W49', 0, 0, 'Mail', 'https://test.stream/r2-t1.mp3', ?, 134.0, '10A', '2026-12-03T00:00:00+00:00', '2026-12-03T00:00:00+00:00');""",
                (r1_tracks, r2_tracks),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_data_dir.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_playlist_csv_export_api_contract_13_cols_order_notation_filename_and_empty_guard(self):
        p_empty = self.client.post("/api/playlists", json={"name": "Empty List"}).json()["playlist"]
        p_set = self.client.post("/api/playlists", json={"name": "深夜暖場 / Warmup:01"}).json()["playlist"]

        # Add in deliberate cross-week order: Release 2 (W49) first, then Release 1 unplayable Track 2, then Release 1 Track 1
        self.client.post(f"/api/playlists/{p_set['id']}/tracks", json={"release_id": 2, "track_index": 0})
        self.client.post(f"/api/playlists/{p_set['id']}/tracks", json={"release_id": 1, "track_index": 1})
        self.client.post(f"/api/playlists/{p_set['id']}/tracks", json={"release_id": 1, "track_index": 0})

        # Missing playlist -> 404; empty playlist -> 400
        self.assertEqual(self.client.get("/api/export/csv?playlist_id=9999").status_code, 404)
        r_empty = self.client.get(f"/api/export/csv?playlist_id={p_empty['id']}")
        self.assertEqual(r_empty.status_code, 400)

        # Camelot export follows exact playlist order with 13 columns, blank Alt Key for locked track, and safe UTF-8 filename
        r_cam = self.client.get(f"/api/export/csv?playlist_id={p_set['id']}&key_notation=camelot")
        self.assertEqual(r_cam.status_code, 200)
        cd = r_cam.headers.get("content-disposition", "")
        self.assertIn("bandcamp_playlist_", cd)
        self.assertIn("filename*=UTF-8''", cd)
        self.assertIn("深夜暖場", unquote(cd))
        self.assertNotIn("/", cd.split("filename=")[-1].split(";")[0])

        rows = list(csv.reader(io.StringIO(r_cam.content.decode("utf-8-sig"))))
        expected_headers = [
            "ISO Week", "Artist", "Release", "Track #", "Track Title",
            "BPM", "Primary Key", "Alt Key", "Duration", "Listened",
            "Bandcamp URL", "First Synced At", "Source",
        ]
        self.assertEqual(rows[0], expected_headers)
        self.assertEqual([r[4] for r in rows[1:]], ["Locked Anthem", "Vinyl Hidden", "First Cut"])
        # Locked track omits Alt Key; unlocked track includes Alt Key; Source preserved
        self.assertEqual((rows[1][6], rows[1][7], rows[1][12]), ("10A", "", "Mail"))
        self.assertEqual((rows[3][6], rows[3][7], rows[3][12]), ("8A", "8B", "Bandcamp Feed"))

        # Musical notation converts Primary Key & Alt Key cleanly
        r_mus = self.client.get(f"/api/export/csv?playlist_id={p_set['id']}&key_notation=musical")
        self.assertEqual(r_mus.status_code, 200)
        mrows = list(csv.reader(io.StringIO(r_mus.content.decode("utf-8-sig"))))
        self.assertEqual((mrows[1][6], mrows[1][7]), ("B minor", ""))
        self.assertEqual((mrows[3][6], mrows[3][7]), ("A minor", "C major"))

    def test_single_export_entry_dropdown_auto_sync_search_non_truncation_and_empty_guard_ui(self):
        p_empty = self.client.post("/api/playlists", json={"name": "Zero Tracks"}).json()["playlist"]
        p_set = self.client.post("/api/playlists", json={"name": "DJ Export Set"}).json()["playlist"]
        self.client.post(f"/api/playlists/{p_set['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.client.post(f"/api/playlists/{p_set['id']}/tracks", json={"release_id": 2, "track_index": 0})

        s = DeckHarnessSession(self.client)
        try:
            # Settings modal no longer contains duplicate CSV export button
            self.assertFalse(s.state["hasSettingsExportBtn"])

            # In ⭐ All Starred: export selector defaults to 'all' and lists all playlists newest-first
            st = s.act("click_filter", filter="starred")
            self.assertTrue(st["starredExportBarVisible"])
            self.assertEqual(st["starredExportTargetValue"], "all")
            opt_values = [o["value"] for o in st["starredExportTargetOptions"]]
            self.assertEqual(opt_values, ["all", f"playlist:{p_set['id']}", f"playlist:{p_empty['id']}"])

            # Exporting All Starred preserves existing URL
            st = s.act("click_starred_export_csv")
            self.assertEqual(st["locationHref"], "/api/export/csv?filter=starred&key_notation=camelot")

            # Switching to specific playlist auto-preselects that playlist; temporary search filter does NOT affect exported URL
            st = s.act("click_playlist_nav_item", playlistId=p_set["id"])
            self.assertEqual(st["starredExportTargetValue"], f"playlist:{p_set['id']}")
            st = s.act("set_search", query="Locked Anthem")
            self.assertEqual(len(st["playlistTrackRows"]), 1)
            st = s.act("click_starred_export_csv")
            self.assertEqual(st["locationHref"], f"/api/export/csv?playlist_id={p_set['id']}&key_notation=camelot")

            # User can manually pick the empty playlist -> clicking Export warns and does NOT navigate!
            prev_href = st["locationHref"]
            st = s.act("set_starred_export_target", value=f"playlist:{p_empty['id']}")
            st = s.act("click_starred_export_csv")
            self.assertEqual(st["locationHref"], prev_href)
            self.assertIn("尚無單曲", st["hudText"])

            # Switching back to All Starred resets selector back to 'all'
            st = s.act("click_playlist_nav_all")
            self.assertEqual(st["starredExportTargetValue"], "all")
        finally:
            s.close()


class TestPlaylistSyncWaveformsAndCrossTabResilience(unittest.TestCase):
    """Playlist mini waveforms in card mode, row click playback, live Deck queue sync, track reconciliation & cross-tab deletion resilience."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_review_regs.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_data_dir = patch("app.database.DATA_DIR", self.data_dir)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_db.start()
        self.patcher_data_dir.start()
        self.patcher_api_db.start()

        from app.database import init_db, get_db_connection
        init_db()

        wf = {"low": [120, 200, 150], "mid": [90, 140, 110], "high": [50, 80, 60]}
        r1_tracks = json.dumps([
            {"track_num": 1, "title": "Track One", "duration": 180, "stream_url": "https://test.stream/r1-1.mp3", "entity_id": "1001", "bpm": 128.0, "key1": "8A", "waveform": wf, "analysis_status": "complete"},
            {"track_num": 2, "title": "Track Two", "duration": 200, "stream_url": "https://test.stream/r1-2.mp3", "entity_id": "1002", "bpm": 130.0, "key1": "10A", "waveform": wf, "analysis_status": "complete"},
            {"track_num": 3, "title": "Unplayable Cut", "duration": 190, "stream_url": "", "entity_id": "1003"},
        ], ensure_ascii=False)
        r2_tracks = json.dumps([
            {"track_num": 1, "title": "Mail Cut", "duration": 210, "stream_url": "https://test.stream/r2-1.mp3", "entity_id": "2001", "bpm": 134.0, "key1": "12A", "waveform": wf, "analysis_status": "complete"},
        ], ensure_ascii=False)

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases
                   (id, url, title, artist, iso_week, is_listened, is_starred, source, stream_url, tracks_json, bpm, key, first_synced_at, updated_at)
                   VALUES
                   (1, 'https://bc.test/album/r1', 'Release One', 'Artist One', '2026-W50', 0, 0, 'Bandcamp Feed', 'https://test.stream/r1-1.mp3', ?, 128.0, '8A', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00'),
                   (2, 'https://bc.test/track/r2', 'Release Two', 'Artist Two', '2026-W49', 0, 0, 'Mail', 'https://test.stream/r2-1.mp3', ?, 134.0, '12A', '2026-12-03T00:00:00+00:00', '2026-12-03T00:00:00+00:00');""",
                (r1_tracks, r2_tracks),
            )
            conn.commit()

        from app.main import app
        self.client = TestClient(app)

    def tearDown(self):
        self.patcher_api_db.stop()
        self.patcher_data_dir.stop()
        self.patcher_db.stop()
        import gc
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_reconcile_exact_entity_beats_deleted_track_num_and_empty_refresh_preserves_tracks(self):
        pl = self.client.post("/api/playlists", json={"name": "Reconcile Priority"}).json()["playlist"]
        # Add both track 0 (entity 1001, track_num 1) and track 1 (entity 1002, track_num 2)
        self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 1, "track_index": 1})

        # 1. Empty fallback stream refresh must NOT wipe tracks_json or playlist memberships
        empty_meta = {
            "url": "https://bc.test/album/r1",
            "title": "Unknown Title",
            "artist": "Unknown Artist",
            "stream_url": "",
            "cover_image_url": "",
            "tracks_json": "[]",
            "is_fallback": True,
        }
        with patch("app.routers.api.scrape_bandcamp_metadata", new=AsyncMock(return_value=empty_meta)):
            r_fb = self.client.post("/api/releases/1/refresh-stream")
            self.assertEqual(r_fb.status_code, 200)
            self.assertEqual(len(r_fb.json()["tracks"]), 3)
            self.assertEqual(r_fb.json()["tracks"][0]["playlist_ids"], [pl["id"]])

        # 2. Bandcamp deletes 1001 and renumbers survivor 1002 to track_num=1 (index 0):
        #    Pass 1 exact entity_id MUST match 1002 to index 0 and prune deleted 1001 (never steal 1002's slot!)
        shifted_tracks = json.dumps([
            {"track_num": 1, "title": "Track Two", "duration": 200, "stream_url": "https://fresh/t2.mp3", "entity_id": "1002"},
        ], ensure_ascii=False)
        shifted_meta = {
            "url": "https://bc.test/album/r1",
            "title": "Release One",
            "artist": "Artist One",
            "stream_url": "https://fresh/t2.mp3",
            "cover_image_url": "",
            "tracks_json": shifted_tracks,
        }
        with patch("app.routers.api.scrape_bandcamp_metadata", new=AsyncMock(return_value=shifted_meta)):
            r_sh = self.client.post("/api/releases/1/refresh-stream")
            self.assertEqual(r_sh.status_code, 200)
            self.assertEqual(r_sh.json()["tracks"][0]["playlist_ids"], [pl["id"]])

        detail = self.client.get(f"/api/playlists/{pl['id']}").json()
        self.assertEqual(len(detail["items"]), 1)
        self.assertEqual(detail["items"][0]["track"]["entity_id"], "1002")
        self.assertEqual(detail["items"][0]["track_index"], 0)

    def test_playlist_waveforms_in_card_mode_notation_unplayable_click_and_analysis_playlist_ids(self):
        pl = self.client.post("/api/playlists", json={"name": "Review Deck Set"}).json()["playlist"]
        i1 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 1, "track_index": 0}).json()["item_id"]
        i2 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 1, "track_index": 2}).json()["item_id"]
        i3 = self.client.post(f"/api/playlists/{pl['id']}/tracks", json={"release_id": 2, "track_index": 0}).json()["item_id"]

        # Backend analysis endpoint preserves playlist_ids in response
        r_ana = self.client.patch(
            "/api/releases/1/tracks/0/analysis",
            json={"bpm": 129.0, "bpm_locked": True, "is_auto": False, "force_override": True},
        )
        self.assertEqual(r_ana.status_code, 200)
        self.assertEqual(r_ana.json()["track"]["playlist_ids"], [pl["id"]])

        s = DeckHarnessSession(self.client)
        try:
            # Stay in default 'card' mode, enter ⭐ -> open specific playlist
            self.assertEqual(s.state["browseViewMode"], "card")
            st = s.act("click_filter", filter="starred")
            self.assertEqual(st["sidebarAllStarredCount"], 3)

            # Applying source filter does NOT shrink authoritative ⭐ 全部收藏 total count
            st = s.act("set_source_filter", source="feed")
            self.assertEqual(st["sidebarAllStarredCount"], 3)
            st = s.act("set_source_filter", source="all")

            st = s.act("click_playlist_nav_item", playlistId=pl["id"])
            # Mini waveforms MUST draw even when browseViewMode === 'card'!
            self.assertGreater(st["playlistTrackRows"][0]["miniWaveformDrawOps"], 0)

            # Clicking unplayable playlist row displays clear notice
            st = s.act("click_playlist_row", itemId=i2)
            self.assertIn("未開放試聽", st["hudText"])

            # Clicking playable playlist row body starts playback in Playlist Queue Mode directly
            st = s.act("click_playlist_row", itemId=i3)
            self.assertTrue(st["dockOpen"])
            self.assertTrue(st["deckPlaylistBadgeVisible"])
            self.assertEqual(st["audioSrc"], "https://test.stream/r2-1.mp3")
            self.assertTrue(st["playlistTrackRows"][2]["isCurrent"])

            # Clicking mini waveform inside playlist row launches/seeks inside Playlist Queue Mode (does NOT exit queue!)
            st = s.act("click_list_waveform", releaseId=1, trackIndex=0, pct=0.5)
            self.assertTrue(st["deckPlaylistBadgeVisible"])
            self.assertTrue(st["playlistTrackRows"][0]["isCurrent"])
            self.assertEqual(st["playlistTrackRows"][0]["playIcon"], "⏸")

            # Toggling key notation updates specific playlist row key live (8A -> Am)
            st = s.act("toggle_key_notation")
            self.assertEqual(st["playlistTrackRows"][0]["k1Text"], "Am")

            # Closing player resets playlist row play highlight & icon cleanly
            st = s.act("click_deck_close")
            self.assertFalse(st["playlistTrackRows"][0]["isCurrent"])
            self.assertEqual(st["playlistTrackRows"][0]["playIcon"], "▶")

            # Manual BPM edit via Deck preserves playlist_ids so subsequent unstar still prompts confirmation!
            st = s.act("click_playlist_play_all")
            st = s.act("click_bpm_toggle")
            st = s.act("click_tempo_tab", tab="calibrate")
            st = s.act("click_bpm_nudge", delta=1)
            st = s.act("set_next_confirm", result=False)
            st = s.act("click_dock_star")
            self.assertEqual(len(st["confirms"]), 1)
            self.assertTrue(st["dockStarred"])
        finally:
            s.close()

    def test_deck_queue_drawer_count_sync_on_cross_playlist_add_and_cross_tab_delete_isolation(self):
        p1 = self.client.post("/api/playlists", json={"name": "Playing Set"}).json()["playlist"]
        p2 = self.client.post("/api/playlists", json={"name": "Viewing Set"}).json()["playlist"]
        self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 1, "track_index": 0})
        self.client.post(f"/api/playlists/{p1['id']}/tracks", json={"release_id": 2, "track_index": 0})
        self.client.post(f"/api/playlists/{p2['id']}/tracks", json={"release_id": 1, "track_index": 0})

        s = DeckHarnessSession(self.client)
        try:
            st = s.act("click_filter", filter="starred")
            # Open P1 and start playing it in Playlist Queue Mode
            st = s.act("click_playlist_nav_item", playlistId=p1["id"])
            st = s.act("click_playlist_play_all")
            self.assertTrue(st["deckPlaylistBadgeVisible"])
            self.assertEqual(st["deckPlaylistBadgeText"], "📋 Playing Set")
            self.assertEqual(st["audioSrc"], "https://test.stream/r1-1.mp3")
            self.assertEqual(st["dockPlaylistCount"], 2)
            self.assertEqual(st["deckQueueRows"][0]["playlistCount"], 2)

            # While playing P1, add the active track to a NEW third playlist P3 via Deck popup:
            # Deck queue drawer + count and Dock + count MUST increment live from 2 -> 3!
            st = s.act("click_dock_playlist")
            self.assertTrue(st["playlistPopupOpen"])
            st = s.act("set_playlist_popup_create_input", value="Third Set", submitEnter=True)
            self.assertFalse(st["playlistPopupOpen"])
            self.assertEqual(st["dockPlaylistCount"], 3)
            self.assertEqual(st["deckQueueRows"][0]["playlistCount"], 3)

            # Switch main view to P2 while Deck is still playing P1
            st = s.act("click_playlist_nav_item", playlistId=p2["id"])
            self.assertTrue(st["playlistViewActive"])
            self.assertEqual(st["playlistViewTitle"], "Viewing Set")
            self.assertTrue(st["deckPlaylistBadgeVisible"])
            self.assertFalse(st["audioPaused"])

            # External tab deletes P1 (the playing playlist) and broadcasts UPDATE_STATE:
            # 1. Main view MUST remain on P2 (never clobbered by P1's 404!)
            # 2. Audio MUST keep playing uninterrupted
            # 3. Deck MUST exit deleted P1 queue, hide badge, restore Release drawer, and prune P1 from dockPlaylistCount (3 -> 2)
            r_del_p1 = self.client.delete(f"/api/playlists/{p1['id']}")
            self.assertEqual(r_del_p1.status_code, 200)
            st = s.act("trigger_broadcast", payload={"action": "UPDATE_STATE"})
            self.assertTrue(st["playlistViewActive"])
            self.assertEqual(st["playlistViewTitle"], "Viewing Set")
            self.assertEqual(st["audioSrc"], "https://test.stream/r1-1.mp3")
            self.assertFalse(st["audioPaused"])
            self.assertFalse(st["deckPlaylistBadgeVisible"])
            self.assertEqual(st["deckQueueRows"], [])
            self.assertEqual(len(st["deckTrackRows"]), 3)
            self.assertEqual(st["dockPlaylistCount"], 2)

            # External tab now deletes P2 (the viewed playlist) and broadcasts UPDATE_STATE:
            # Main view MUST cleanly fall back to ⭐ All Starred, pruning P2 from dockPlaylistCount (2 -> 1)
            r_del_p2 = self.client.delete(f"/api/playlists/{p2['id']}")
            self.assertEqual(r_del_p2.status_code, 200)
            st = s.act("trigger_broadcast", payload={"action": "UPDATE_STATE"})
            self.assertFalse(st["playlistViewActive"])
            self.assertTrue(st["viewModeSwitcherVisible"])
            self.assertEqual(st["dockPlaylistCount"], 1)
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
