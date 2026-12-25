import unittest
import base64
from datetime import datetime, timezone
from unittest.mock import MagicMock
from app.services.sync_pipeline import fetch_messages_paginated, extract_email_html, compute_iso_week_utc

class TestSyncPipeline(unittest.TestCase):
    def test_fetch_messages_paginated_multiple_pages(self):
        service = MagicMock()
        mock_list = service.users().messages().list

        # Mock page 1 and page 2 responses
        page1 = {
            "messages": [{"id": f"msg_{i}"} for i in range(50)],
            "nextPageToken": "token_page_2"
        }
        page2 = {
            "messages": [{"id": f"msg_{i}"} for i in range(50, 75)],
            "nextPageToken": None
        }
        mock_list.return_value.execute.side_effect = [page1, page2]

        msgs = fetch_messages_paginated(service, "query", max_cap=200)
        self.assertEqual(len(msgs), 75)
        self.assertEqual(msgs[0]["id"], "msg_0")
        self.assertEqual(msgs[-1]["id"], "msg_74")

    def test_fetch_messages_paginated_respects_max_cap(self):
        service = MagicMock()
        mock_list = service.users().messages().list
        page1 = {
            "messages": [{"id": f"msg_{i}"} for i in range(50)],
            "nextPageToken": "token_2"
        }
        mock_list.return_value.execute.return_value = page1

        msgs = fetch_messages_paginated(service, "query", max_cap=30)
        self.assertEqual(len(msgs), 30)

    def test_extract_email_html_multipart(self):
        html_sample = "<p>New Release!</p>"
        b64_data = base64.urlsafe_b64encode(html_sample.encode("utf-8")).decode("utf-8")
        payload = {
            "parts": [
                {"mimeType": "text/plain", "body": {"data": "plain"}},
                {"mimeType": "text/html", "body": {"data": b64_data}}
            ]
        }
        result = extract_email_html(payload)
        self.assertEqual(result, html_sample)

    def test_compute_iso_week_utc(self):
        # Sunday 2026-08-30 23:30:00 UTC is in 2026-W35
        # In UTC+8 (Taiwan), this would be Monday 2026-08-31 07:30:00 (which is 2026-W36)
        dt_sunday_utc = datetime(2026, 8, 30, 23, 30, 0, tzinfo=timezone.utc)
        timestamp = dt_sunday_utc.timestamp()
        
        iso_week = compute_iso_week_utc(timestamp)
        self.assertEqual(iso_week, "2026-W35")

    def test_run_sync_pipeline_signature_and_defaults(self):
        import inspect
        from app.services.sync_pipeline import run_sync_pipeline
        sig = inspect.signature(run_sync_pipeline)
        self.assertIn("limit", sig.parameters)
        self.assertEqual(sig.parameters["limit"].default, 50)
        self.assertEqual(sig.parameters["force_rescan"].default, False)

    def test_run_sync_pipeline_custom_limit_with_cap_notice(self):
        import asyncio
        import json
        from unittest.mock import patch
        from app.services.sync_pipeline import run_sync_pipeline

        async def _run():
            with self._mock_sync_pipeline(messages=[{"id": f"m{i}"} for i in range(20)]) as mock_fetch:
                with patch("app.services.sync_pipeline.extract_email_html", return_value=""), \
                     patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=None):
                    
                    events = []
                    async for event in run_sync_pipeline(force_rescan=False, limit=20):
                        if event.startswith("data: "):
                            events.append(json.loads(event[6:].strip()))

                    complete_event = next(e for e in events if e.get("status") == "complete")
                    self.assertIn("已達單次上限 20 封", complete_event["message"])
                    self.assertIn("強制重掃", complete_event["message"])
                    mock_fetch.assert_called_once()
                    self.assertEqual(mock_fetch.call_args[0][2], 20)

        asyncio.run(_run())

    def test_run_sync_pipeline_force_rescan_forces_200(self):
        import asyncio
        from app.services.sync_pipeline import run_sync_pipeline

        async def _run():
            with self._mock_sync_pipeline(messages=[]) as mock_fetch:
                async for _ in run_sync_pipeline(force_rescan=True, limit=20):
                    pass

                mock_fetch.assert_called_once()
                self.assertEqual(mock_fetch.call_args[0][2], 200)

        asyncio.run(_run())

    def test_run_sync_pipeline_clamps_limits(self):
        import asyncio
        from app.services.sync_pipeline import run_sync_pipeline

        async def _run():
            # Test negative/zero limit clamps to 1
            with self._mock_sync_pipeline(messages=[]) as mock_fetch:
                async for _ in run_sync_pipeline(force_rescan=False, limit=-10):
                    pass
                self.assertEqual(mock_fetch.call_args[0][2], 1)

            # Test oversized limit clamps to 200
            with self._mock_sync_pipeline(messages=[]) as mock_fetch:
                async for _ in run_sync_pipeline(force_rescan=False, limit=999):
                    pass
                self.assertEqual(mock_fetch.call_args[0][2], 200)

        asyncio.run(_run())

    def test_sync_stream_endpoint_forwards_limit(self):
        from starlette.testclient import TestClient
        from unittest.mock import patch
        from app.main import app

        client = TestClient(app)
        async def dummy_pipeline(force_rescan=False, limit=50):
            yield f"data: {{\"status\": \"test\", \"limit\": {limit}}}\n\n"

        with patch("app.routers.api.run_sync_pipeline", side_effect=dummy_pipeline) as mock_pipe:
            resp = client.get("/api/sync/stream?limit=100")
            self.assertEqual(resp.status_code, 200)
            mock_pipe.assert_called_once_with(force_rescan=False, limit=100)

    def test_sync_stream_endpoint_boundary_clamping(self):
        from starlette.testclient import TestClient
        from unittest.mock import patch
        from app.main import app

        client = TestClient(app)
        async def dummy_pipeline(force_rescan=False, limit=50):
            yield f"data: {{\"status\": \"test\", \"limit\": {limit}}}\n\n"

        with patch("app.routers.api.run_sync_pipeline", side_effect=dummy_pipeline) as mock_pipe:
            # Negative limit clamped to 1
            resp_neg = client.get("/api/sync/stream?limit=-10")
            self.assertEqual(resp_neg.status_code, 200)
            mock_pipe.assert_called_with(force_rescan=False, limit=1)

            # Zero limit clamped to 1
            resp_zero = client.get("/api/sync/stream?limit=0")
            self.assertEqual(resp_zero.status_code, 200)
            mock_pipe.assert_called_with(force_rescan=False, limit=1)

            # Oversized limit clamped to 200
            resp_over = client.get("/api/sync/stream?limit=999")
            self.assertEqual(resp_over.status_code, 200)
            mock_pipe.assert_called_with(force_rescan=False, limit=200)

    def test_bpm_update_pydantic_validation(self):
        from starlette.testclient import TestClient
        from unittest.mock import patch
        from app.main import app

        client = TestClient(app)
        with patch("app.routers.api.get_db_connection") as mock_db:
            mock_conn = MagicMock()
            mock_db.return_value.__enter__.return_value = mock_conn
            mock_cur = mock_conn.cursor.return_value
            mock_cur.fetchone.return_value = {"id": 1}

            # Out of bounds: < 40.0
            resp_low = client.patch("/api/releases/1/bpm", json={"bpm": 35.0})
            self.assertEqual(resp_low.status_code, 400)

            # Out of bounds: > 300.0
            resp_high = client.patch("/api/releases/1/bpm", json={"bpm": 350.0})
            self.assertEqual(resp_high.status_code, 400)

            # Valid BPM: 124.5
            resp_ok = client.patch("/api/releases/1/bpm", json={"bpm": 124.5})
            self.assertEqual(resp_ok.status_code, 200)
            self.assertEqual(resp_ok.json()["bpm"], 124.5)

    def test_run_sync_pipeline_preserves_track_is_starred_and_analysis_on_upsert(self):
        import asyncio
        import gc
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from app.services.sync_pipeline import run_sync_pipeline

        tmp = tempfile.TemporaryDirectory()
        db_path = Path(tmp.name) / "sync_preserve.db"
        try:
            with patch("app.database.DB_PATH", db_path):
                from app.database import init_db, get_db_connection
                init_db()
                seeded_tracks = json.dumps([
                    {
                        "track_num": 1,
                        "title": "Fav Track",
                        "duration": 200,
                        "stream_url": "https://old/1.mp3",
                        "bpm": 128.0,
                        "key1": "8A",
                        "is_starred": True,
                    },
                    {
                        "track_num": 2,
                        "title": "Other Track",
                        "duration": 180,
                        "stream_url": "https://old/2.mp3",
                        "is_starred": False,
                    },
                ])
                with get_db_connection() as conn:
                    conn.execute(
                        """INSERT INTO releases (url, title, artist, cover_image_url, entity_type, entity_id, stream_url, tracks_json, is_starred, iso_week, first_synced_at, updated_at)
                           VALUES ('https://artist.bandcamp.com/album/ep', 'Old EP', 'Artist', '', 'album', '1', 'https://old/1.mp3', ?, 1, '2026-W39', '2026-09-20', '2026-09-20');""",
                        (seeded_tracks,),
                    )
                    conn.commit()

                fresh_meta = {
                    "url": "https://artist.bandcamp.com/album/ep",
                    "title": "Updated EP",
                    "artist": "Artist",
                    "cover_image_url": "https://img/new.jpg",
                    "entity_type": "album",
                    "entity_id": "1",
                    "stream_url": "https://new/1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Fav Track", "duration": 200, "stream_url": "https://new/1.mp3"},
                        {"track_num": 2, "title": "Other Track", "duration": 180, "stream_url": "https://new/2.mp3"},
                    ]),
                }

                async def _run():
                    fake_service = MagicMock()
                    fake_service.users().messages().get().execute.return_value = {
                        "internalDate": str(int(datetime(2026, 9, 24, tzinfo=timezone.utc).timestamp() * 1000)),
                        "payload": {},
                    }
                    with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_service), \
                         patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
                         patch("app.services.sync_pipeline.fetch_messages_paginated", return_value=[{"id": "m1"}]), \
                         patch("app.services.sync_pipeline.extract_email_html", return_value='<a href="https://artist.bandcamp.com/album/ep">link</a>'), \
                         patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=fresh_meta):
                        async for _ in run_sync_pipeline(force_rescan=False, limit=10):
                            pass

                asyncio.run(_run())
                with get_db_connection() as conn:
                    row = conn.execute(
                        "SELECT title, is_starred, tracks_json FROM releases WHERE url = ?;",
                        (fresh_meta["url"],),
                    ).fetchone()
                self.assertEqual(row["title"], "Updated EP")
                self.assertEqual(row["is_starred"], 1)
                merged = json.loads(row["tracks_json"])
                self.assertEqual([t.get("is_starred") for t in merged], [True, False])
                self.assertEqual(merged[0].get("bpm"), 128.0)
                self.assertEqual(merged[0].get("key1"), "8A")
                self.assertEqual(merged[0].get("stream_url"), "https://new/1.mp3")
        finally:
            gc.collect()
            try:
                tmp.cleanup()
            except Exception:
                pass

    def test_legacy_sync_watermark_missing_updated_at_migrates_and_advances_incremental_query(self):
        """Reproduces live pre-v2.1.0 sync_watermark schema (missing updated_at): init_db() migrates idempotently and routine sync transitions from newer_than:30d to after:<watermark>."""
        import asyncio
        import gc
        import json
        import sqlite3
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from app.services.sync_pipeline import run_sync_pipeline

        tmp = tempfile.TemporaryDirectory()
        db_path = Path(tmp.name) / "legacy_pre_v2_1.db"
        try:
            conn = sqlite3.connect(db_path)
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
                        first_synced_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE sync_watermark (
                        id INTEGER PRIMARY KEY,
                        last_successful_sync TIMESTAMP,
                        last_sync_count INTEGER DEFAULT 0,
                        sync_status TEXT NOT NULL DEFAULT 'idle'
                    );
                    """
                )
                conn.commit()
            finally:
                conn.close()

            with patch("app.database.DB_PATH", db_path), patch("app.services.sync_pipeline.DB_PATH", db_path):
                from app.database import get_db_connection, init_db
                init_db()
                init_db()

                with get_db_connection() as upgraded:
                    wm_cols = {
                        row[1]
                        for row in upgraded.execute("PRAGMA table_info(sync_watermark);").fetchall()
                    }
                self.assertTrue({"id", "last_successful_sync", "updated_at", "last_sync_count", "sync_status"}.issubset(wm_cols))

                observed_queries: list[str] = []
                scraped_meta = {
                    "url": "https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-1",
                    "title": "Seeds of Tomorrow Part 1",
                    "artist": "Mollono.Bass",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "7701",
                    "stream_url": "https://stream.test/1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Tomorrow", "duration": 320, "stream_url": "https://stream.test/1.mp3"}
                    ]),
                }

                def fake_fetch_first(_svc, q, _cap):
                    observed_queries.append(q)
                    return [{"id": "msg_1"}]

                def fake_fetch_second(_svc, q, _cap):
                    observed_queries.append(q)
                    return []

                fake_service = MagicMock()
                fake_service.users().messages().get().execute.return_value = {
                    "internalDate": str(int(datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc).timestamp() * 1000)),
                    "payload": {},
                }

                async def _run_two_cycles():
                    first_events = []
                    with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_service), \
                         patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
                         patch("app.services.sync_pipeline.fetch_messages_paginated", side_effect=fake_fetch_first), \
                         patch("app.services.sync_pipeline.extract_email_html", return_value='<a href="https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-1">release</a>'), \
                         patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=scraped_meta):
                        async for raw in run_sync_pipeline(force_rescan=False, limit=20):
                            if raw.startswith("data: "):
                                first_events.append(json.loads(raw[6:].strip()))

                    second_events = []
                    with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_service), \
                         patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
                         patch("app.services.sync_pipeline.fetch_messages_paginated", side_effect=fake_fetch_second):
                        async for raw in run_sync_pipeline(force_rescan=False, limit=20):
                            if raw.startswith("data: "):
                                second_events.append(json.loads(raw[6:].strip()))
                    return first_events, second_events

                first_evts, second_evts = asyncio.run(_run_two_cycles())

                first_complete = next(e for e in first_evts if e.get("status") == "complete")
                self.assertEqual(first_complete["added"], 1)
                self.assertEqual(first_complete["warnings"], [])
                self.assertEqual(first_complete["warning_codes"], [])

                with get_db_connection() as conn:
                    wm_row = conn.execute(
                        "SELECT last_successful_sync, updated_at, sync_status FROM sync_watermark WHERE id = 1;"
                    ).fetchone()
                self.assertIsNotNone(wm_row)
                self.assertTrue(str(wm_row["last_successful_sync"]).isdigit())
                self.assertTrue(bool(str(wm_row["updated_at"]).strip()))
                self.assertEqual(wm_row["sync_status"], "idle")

                self.assertEqual(len(observed_queries), 2)
                self.assertIn("newer_than:30d", observed_queries[0])
                self.assertNotIn("after:", observed_queries[0])
                self.assertIn(f"after:{wm_row['last_successful_sync']}", observed_queries[1])
                self.assertNotIn("newer_than:30d", observed_queries[1])
                second_complete = next(e for e in second_evts if e.get("status") == "complete")
                self.assertEqual(second_complete["warnings"], [])
        finally:
            gc.collect()
            try:
                tmp.cleanup()
            except Exception:
                pass

    def test_legacy_last_synced_timestamp_and_iso_string_watermarks_backfill_and_self_heal(self):
        """Legacy last_synced_timestamp and ISO datetime strings normalize into Unix epoch queries, and runtime sync self-heals even without prior init_db()."""
        import asyncio
        import gc
        import json
        import sqlite3
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from app.services.sync_pipeline import run_sync_pipeline

        tmp = tempfile.TemporaryDirectory()
        db_legacy_ts = Path(tmp.name) / "legacy_synced_ts.db"
        db_uninit_iso = Path(tmp.name) / "uninit_iso_wm.db"
        try:
            # Case A: Legacy `last_synced_timestamp` table upgraded via init_db()
            conn_a = sqlite3.connect(db_legacy_ts)
            try:
                conn_a.execute("CREATE TABLE sync_watermark (id INTEGER PRIMARY KEY CHECK (id = 1), last_synced_timestamp INTEGER);")
                conn_a.execute("INSERT INTO sync_watermark (id, last_synced_timestamp) VALUES (1, 1732579200);")
                conn_a.commit()
            finally:
                conn_a.close()

            with patch("app.database.DB_PATH", db_legacy_ts), patch("app.services.sync_pipeline.DB_PATH", db_legacy_ts):
                from app.database import init_db
                init_db()
                captured_a: list[str] = []
                with patch("app.services.sync_pipeline.build_gmail_service", return_value=MagicMock()), \
                     patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
                     patch("app.services.sync_pipeline.fetch_messages_paginated", side_effect=lambda _s, q, _c: (captured_a.append(q) or [])):
                    async def _run_a():
                        async for _ in run_sync_pipeline(force_rescan=False, limit=10):
                            pass
                    asyncio.run(_run_a())
                self.assertEqual(len(captured_a), 1)
                self.assertIn("after:1732579200", captured_a[0])

            # Case B: Uninitialized DB missing updated_at and storing an ISO timestamp string self-heals at runtime
            iso_dt = "2026-12-20T08:30:00Z"
            expected_epoch = str(int(datetime(2026, 12, 20, 8, 30, tzinfo=timezone.utc).timestamp()))
            conn_b = sqlite3.connect(db_uninit_iso)
            try:
                conn_b.executescript(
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
                        release_date TEXT,
                        is_listened INTEGER DEFAULT 0,
                        is_starred INTEGER DEFAULT 0,
                        source TEXT NOT NULL DEFAULT 'Mail',
                        first_synced_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE sync_watermark (
                        id INTEGER PRIMARY KEY,
                        last_successful_sync TIMESTAMP
                    );
                    """
                )
                conn_b.execute("INSERT INTO sync_watermark (id, last_successful_sync) VALUES (1, ?);", (iso_dt,))
                conn_b.commit()
            finally:
                conn_b.close()

            with patch("app.database.DB_PATH", db_uninit_iso), patch("app.services.sync_pipeline.DB_PATH", db_uninit_iso):
                from app.database import get_db_connection
                captured_b: list[str] = []
                fake_service = MagicMock()
                fake_service.users().messages().get().execute.return_value = {
                    "internalDate": str(int(datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc).timestamp() * 1000)),
                    "payload": {},
                }
                async def _run_b():
                    evts = []
                    with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_service), \
                         patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
                         patch("app.services.sync_pipeline.fetch_messages_paginated", side_effect=lambda _s, q, _c: (captured_b.append(q) or [{"id": "m_iso"}])), \
                         patch("app.services.sync_pipeline.extract_email_html", return_value=""), \
                         patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=None):
                        async for raw in run_sync_pipeline(force_rescan=False, limit=10):
                            if raw.startswith("data: "):
                                evts.append(json.loads(raw[6:].strip()))
                    return evts

                evts_b = asyncio.run(_run_b())
                self.assertIn(f"after:{expected_epoch}", captured_b[0])
                comp_b = next(e for e in evts_b if e.get("status") == "complete")
                self.assertEqual(comp_b["warnings"], [])
                with get_db_connection() as conn:
                    wm_b = conn.execute("SELECT last_successful_sync, updated_at FROM sync_watermark WHERE id = 1;").fetchone()
                self.assertTrue(str(wm_b["last_successful_sync"]).isdigit())
                self.assertNotEqual(str(wm_b["updated_at"]).strip(), "")
        finally:
            gc.collect()
            try:
                tmp.cleanup()
            except Exception:
                pass

    def test_persistent_watermark_sqlite_error_is_isolated_from_gmail_auth_and_preserves_added_count(self):
        """Local SQLite watermark failure (even containing '401') never logs 'Gmail API 查詢異常', never revokes OAuth token, and preserves single-source added counts & cap notice."""
        import asyncio
        import gc
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from app.services.sync_pipeline import run_sync_pipeline

        tmp = tempfile.TemporaryDirectory()
        db_path = Path(tmp.name) / "watermark_trigger_fail.db"
        try:
            with patch("app.database.DB_PATH", db_path), patch("app.services.sync_pipeline.DB_PATH", db_path):
                from app.database import get_db_connection, init_db
                init_db()
                with get_db_connection() as conn:
                    conn.execute(
                        """
                        CREATE TRIGGER block_watermark_write
                        BEFORE INSERT ON sync_watermark
                        BEGIN
                            SELECT RAISE(ABORT, 'SQLite error 401: watermark write blocked');
                        END;
                        """
                    )
                    conn.commit()

                fake_service = MagicMock()
                fake_service.users().messages().get().execute.return_value = {
                    "internalDate": str(int(datetime(2026, 12, 24, 18, 0, tzinfo=timezone.utc).timestamp() * 1000)),
                    "payload": {},
                }
                scraped_meta = {
                    "url": "https://artist.bandcamp.com/album/preserved-release",
                    "title": "Preserved Release",
                    "artist": "Test Artist",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "8801",
                    "stream_url": "https://stream.test/p1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Track 1", "duration": 210, "stream_url": "https://stream.test/p1.mp3"}
                    ]),
                }

                async def _run():
                    evts = []
                    with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_service), \
                         patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
                         patch("app.services.sync_pipeline.disconnect_account") as mock_disconnect, \
                         patch("app.services.sync_pipeline.logger") as mock_logger, \
                         patch("app.services.sync_pipeline.fetch_messages_paginated", return_value=[{"id": "m1"}]), \
                         patch("app.services.sync_pipeline.extract_email_html", return_value='<a href="https://artist.bandcamp.com/album/preserved-release">ep</a>'), \
                         patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=scraped_meta):
                        async for raw in run_sync_pipeline(force_rescan=False, limit=1):
                            if raw.startswith("data: "):
                                evts.append(json.loads(raw[6:].strip()))
                        return evts, mock_disconnect, mock_logger

                events, mock_disconnect, mock_logger = asyncio.run(_run())

                mock_disconnect.assert_not_called()
                logged_errors = [str(c.args[0]) for c in mock_logger.error.call_args_list if c.args]
                self.assertTrue(any("Sync Watermark 寫入異常" in msg for msg in logged_errors))
                self.assertFalse(any("Gmail API 查詢異常" in msg for msg in logged_errors))

                statuses = [e.get("status") for e in events]
                self.assertIn("complete", statuses)
                self.assertNotIn("error", statuses)
                self.assertNotIn("auth_expired", statuses)

                complete_evt = next(e for e in events if e.get("status") == "complete")
                self.assertEqual(complete_evt["added"], 1)
                self.assertIn("sync_watermark_error", complete_evt["warning_codes"])
                self.assertIn("已達單次上限 1 封", complete_evt["message"])

                with get_db_connection() as conn:
                    rel_count = conn.execute("SELECT COUNT(*) FROM releases;").fetchone()[0]
                self.assertEqual(rel_count, 1)
        finally:
            gc.collect()
            try:
                tmp.cleanup()
            except Exception:
                pass

    def test_watermark_read_failure_falls_back_to_30d_and_does_not_abort_or_revoke_auth(self):
        """Non-schema SQLite error on watermark read logs dedicated error, emits sync_watermark_error, falls back to newer_than:30d, continues Bandcamp Feed scan, and skips schema migration retry."""
        import asyncio
        import json
        import sqlite3
        from unittest.mock import patch
        from app.services.sync_pipeline import run_sync_pipeline

        mock_conn = MagicMock()
        mock_conn.execute.side_effect = sqlite3.OperationalError("database is locked (401)")
        captured_queries: list[str] = []
        feed_called = False

        async def _fake_feed_stream(**_kwargs):
            nonlocal feed_called
            feed_called = True
            yield {"type": "done", "added": 1, "updated": 0, "scanned": 2, "filtered_out": 1}

        async def _run():
            evts = []
            with patch("app.services.sync_pipeline.build_gmail_service", return_value=MagicMock()), \
                 patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value="fake-session"), \
                 patch("app.services.bandcamp_feed_service.scan_bandcamp_feed_stream", side_effect=_fake_feed_stream), \
                 patch("app.services.sync_pipeline.disconnect_account") as mock_disconnect, \
                 patch("app.services.sync_pipeline.ensure_sync_watermark_schema") as mock_migrate, \
                 patch("app.services.sync_pipeline.logger") as mock_logger, \
                 patch("app.services.sync_pipeline.get_db_connection") as mock_get_db, \
                 patch("app.services.sync_pipeline.fetch_messages_paginated", side_effect=lambda _s, q, _c: (captured_queries.append(q) or [])):
                mock_get_db.return_value.__enter__.return_value = mock_conn
                async for raw in run_sync_pipeline(force_rescan=False, limit=10):
                    if raw.startswith("data: "):
                        evts.append(json.loads(raw[6:].strip()))
            return evts, mock_disconnect, mock_migrate, mock_logger

        events, mock_disconnect, mock_migrate, mock_logger = asyncio.run(_run())

        mock_disconnect.assert_not_called()
        mock_migrate.assert_not_called()
        self.assertTrue(feed_called, "Bandcamp Feed scan must continue after watermark read error")
        self.assertEqual(len(captured_queries), 1)
        self.assertIn("newer_than:30d", captured_queries[0])
        self.assertNotIn("after:", captured_queries[0])

        logged_errors = [str(c.args[0]) for c in mock_logger.error.call_args_list if c.args]
        self.assertTrue(any("Sync Watermark 讀取異常" in msg for msg in logged_errors))
        self.assertFalse(any("Gmail API 查詢異常" in msg for msg in logged_errors))

        complete_evt = next(e for e in events if e.get("status") == "complete")
        self.assertEqual(complete_evt["added"], 1)
        self.assertIn("sync_watermark_error", complete_evt["warning_codes"])

    def test_normalize_sync_watermark_rejects_unicode_digits_and_non_finite_floats(self):
        import sqlite3
        from app.database import ensure_sync_watermark_schema, normalize_sync_watermark

        for bad in ("²", "١٢٣", float("nan"), float("inf"), float("-inf"), True, False, 0, -5, ""):
            self.assertIsNone(normalize_sync_watermark(bad), f"Expected None for {bad!r}")
        self.assertEqual(normalize_sync_watermark("1732579200"), "1732579200")
        self.assertEqual(normalize_sync_watermark(1732579200.9), "1732579200")

        # Raw sqlite3.Connection without row_factory=sqlite3.Row must also work safely
        raw_conn = sqlite3.connect(":memory:")
        try:
            raw_conn.execute("CREATE TABLE sync_watermark (id INTEGER PRIMARY KEY, last_successful_sync TEXT);")
            raw_conn.execute("INSERT INTO sync_watermark (id, last_successful_sync) VALUES (1, '2026-12-20T08:30:00Z');")
            raw_conn.commit()
            ensure_sync_watermark_schema(raw_conn)
            row = raw_conn.execute("SELECT last_successful_sync, updated_at FROM sync_watermark WHERE id = 1;").fetchone()
            self.assertTrue(str(row[0]).isdigit())
            self.assertTrue(bool(str(row[1]).strip()))
        finally:
            raw_conn.close()

    from contextlib import contextmanager
    @contextmanager
    def _mock_sync_pipeline(self, messages=None):
        from unittest.mock import patch
        with patch("app.services.sync_pipeline.build_gmail_service") as mock_auth, \
             patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None), \
             patch("app.services.sync_pipeline.get_db_connection") as mock_db, \
             patch("app.services.sync_pipeline.fetch_messages_paginated") as mock_fetch:
            mock_auth.return_value = MagicMock()
            mock_db.return_value.__enter__.return_value = MagicMock()
            mock_fetch.return_value = messages if messages is not None else []
            yield mock_fetch

if __name__ == "__main__":
    unittest.main()


