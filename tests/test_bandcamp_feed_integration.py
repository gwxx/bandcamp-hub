import asyncio
import csv
import gc
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


def _make_mock_async_http_client(get_handler=None, post_handler=None):
    """Shared async httpx.AsyncClient context-manager stub factory for Bandcamp network boundary tests."""
    def _factory(*args, **kwargs):
        mock_http = MagicMock()
        if get_handler is not None:
            async def _get(url, **req_kw):
                return await get_handler(url, kwargs, req_kw)
            mock_http.get.side_effect = _get
        if post_handler is not None:
            async def _post(url, **req_kw):
                return await post_handler(url, kwargs, req_kw)
            mock_http.post.side_effect = _post

        class _Ctx:
            async def __aenter__(self_inner):
                return mock_http

            async def __aexit__(self_inner, *exc):
                return False

        return _Ctx()

    return _factory


class TestTicket01ReleaseSourceAndLosslessUpsert(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_feed_t01.db"
        self.patcher_db = patch("app.database.DB_PATH", self.db_path)
        self.patcher_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.patcher_sync_db = patch("app.services.sync_pipeline.DB_PATH", self.db_path)
        self.patcher_bc_session = patch("app.services.bandcamp_auth_service.load_bandcamp_session", return_value=None)
        self.patcher_db.start()
        self.patcher_api_db.start()
        self.patcher_sync_db.start()
        self.patcher_bc_session.start()
        self.sessions = []

    def tearDown(self):
        for s in self.sessions:
            s.close()
        self.patcher_bc_session.stop()
        self.patcher_sync_db.stop()
        self.patcher_api_db.stop()
        self.patcher_db.stop()
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def _new_session(self, client, initial_audition_history=None, initial_storage=None):
        s = DeckHarnessSession(
            client,
            initial_audition_history=initial_audition_history,
            initial_storage=initial_storage,
        )
        self.sessions.append(s)
        return s

    def test_startup_migration_assigns_mail_source_to_preexisting_releases(self):
        # Create a pre-existing legacy releases table WITHOUT the `source` column
        with sqlite3.connect(self.db_path) as raw_conn:
            raw_conn.execute(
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
                """
            )
            raw_conn.execute(
                """
                INSERT INTO releases (url, title, artist, iso_week, stream_url, tracks_json, first_synced_at, updated_at)
                VALUES ('https://legacy.bandcamp.com/album/one', 'Legacy One', 'Old Artist', '2026-W48', 'https://s/1.mp3', '[]', '2026-11-25', '2026-11-25');
                """
            )
            raw_conn.commit()

        from app.database import init_db
        from app.main import app

        init_db()
        # Running init_db() a second time must be idempotent
        init_db()

        client = TestClient(app)
        resp = client.get("/api/releases?filter=all")
        self.assertEqual(resp.status_code, 200)
        releases = resp.json()["weeks"][0]["releases"]
        self.assertEqual(len(releases), 1)
        self.assertEqual(releases[0]["source"], "Mail")

        csv_resp = client.get("/api/export/csv?filter=all")
        self.assertEqual(csv_resp.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Source"], "Mail")

    def test_url_canonicalization_cross_domain_entity_merge_priority_and_state_preservation(self):
        from app.database import get_db_connection, init_db, upsert_release_preserving_state
        from app.main import app
        from app.services.bandcamp_url_utils import canonicalize_bandcamp_url
        from app.services.sync_pipeline import run_sync_pipeline

        init_db()
        client = TestClient(app)

        # 1. URL canonicalization strips tracking params, fragments, trailing slashes, and normalizes scheme/host
        self.assertEqual(
            canonicalize_bandcamp_url("http://Label.Bandcamp.COM/album/deep-signal/?from=email&utm_source=notify#t2"),
            "https://label.bandcamp.com/album/deep-signal",
        )

        # 2. Initial ingestion from Mail on *.bandcamp.com subdomain
        mail_tracks = [
            {"track_num": 1, "title": "Pulse A", "duration": 310, "stream_url": "https://s/a1.mp3", "entity_id": "t1"},
            {"track_num": 2, "title": "Pulse B", "duration": 295, "stream_url": "https://s/b1.mp3", "entity_id": "t2"},
        ]
        with get_db_connection() as conn:
            res_mail = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "http://Label.Bandcamp.com/album/deep-signal/?from=email#t1",
                    "title": "Deep Signal EP",
                    "artist": "Kanding",
                    "cover_image_url": "https://img/old.jpg",
                    "entity_type": "album",
                    "entity_id": "99001",
                    "stream_url": "https://s/a1.mp3",
                    "tracks_json": json.dumps(mail_tracks),
                },
                incoming_source="Mail",
                iso_week="2026-W49",
                now_iso="2026-12-01T10:00:00+00:00",
            )
            conn.commit()

        initial_id = res_mail["id"]

        # Curate Release via public HTTP endpoints: star Track 1, lock Base BPM & Key + waveform, mark Listened
        self.assertEqual(client.patch(f"/api/releases/{initial_id}/tracks/0/star").status_code, 200)
        self.assertEqual(
            client.patch(
                f"/api/releases/{initial_id}/tracks/0/analysis",
                json={
                    "bpm": 128.5,
                    "bpm_confidence": "high",
                    "bpm_locked": True,
                    "key1": "8A",
                    "key1_confidence": "high",
                    "key2": "8B",
                    "key2_confidence": "medium",
                    "key_locked": True,
                    "waveform": {"low": [20, 180], "mid": [15, 130], "high": [8, 70]},
                    "analysis_status": "complete",
                },
            ).status_code,
            200,
        )
        self.assertEqual(client.patch(f"/api/releases/{initial_id}/listened").status_code, 200)

        # 3. Standalone single track with identical numeric entity_id ('99001') but entity_type='track' MUST NOT merge into the album
        with get_db_connection() as conn:
            res_single = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://music.label.com/track/bonus-single?from=feed",
                    "title": "Bonus Single",
                    "artist": "Kanding",
                    "cover_image_url": "https://img/single.jpg",
                    "entity_type": "track",
                    "entity_id": "99001",
                    "stream_url": "https://s/single.mp3",
                    "tracks_json": json.dumps(
                        [{"track_num": 1, "title": "Bonus Single", "duration": 240, "stream_url": "https://s/single.mp3", "entity_id": "99001"}]
                    ),
                },
                incoming_source="Bandcamp Feed",
                iso_week="2026-W50",
                now_iso="2026-12-08T12:00:00+00:00",
            )
            conn.commit()
        self.assertNotEqual(res_single["id"], initial_id)

        # 4. Cross-custom-domain Bandcamp Feed arrival for the same album (entity_type='album', entity_id='99001')
        feed_tracks = [
            {"track_num": 1, "title": "Pulse A", "duration": 310, "stream_url": "https://s/a2_fresh.mp3", "entity_id": "t1"},
            {"track_num": 2, "title": "Pulse B", "duration": 295, "stream_url": "https://s/b2_fresh.mp3", "entity_id": "t2"},
        ]
        with get_db_connection() as conn:
            res_feed_merge = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://MUSIC.label.com/album/deep-signal/?utm_source=feed/",
                    "title": "Deep Signal EP (Remastered)",
                    "artist": "Kanding",
                    "cover_image_url": "https://img/new.jpg",
                    "entity_type": "album",
                    "entity_id": "99001",
                    "stream_url": "https://s/a2_fresh.mp3",
                    "tracks_json": json.dumps(feed_tracks),
                },
                incoming_source="Bandcamp Feed",
                iso_week="2026-W50",
                now_iso="2026-12-09T12:00:00+00:00",
            )
            conn.commit()

        self.assertEqual(res_feed_merge["id"], initial_id)

        # 5. Reverse arrival: delayed Gmail message arrives in W51 for the already-Feed-promoted Release
        async def _run_delayed_mail():
            fake_service = MagicMock()
            fake_service.users().messages().get().execute.return_value = {
                "internalDate": str(int(datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc).timestamp() * 1000)),
                "payload": {},
            }
            scraped_from_mail = {
                "url": "https://label.bandcamp.com/album/deep-signal",
                "title": "Deep Signal EP (Remastered)",
                "artist": "Kanding",
                "cover_image_url": "https://img/new.jpg",
                "entity_type": "album",
                "entity_id": "99001",
                "stream_url": "https://s/a3_mail.mp3",
                "tracks_json": json.dumps(feed_tracks),
            }
            with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_service), \
                 patch("app.services.sync_pipeline.fetch_messages_paginated", return_value=[{"id": "m_delayed"}]), \
                 patch("app.services.sync_pipeline.extract_email_html", return_value='<a href="https://label.bandcamp.com/album/deep-signal?from=email">ep</a>'), \
                 patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=scraped_from_mail):
                async for _ in run_sync_pipeline(force_rescan=False, limit=10):
                    pass

        asyncio.run(_run_delayed_mail())

        # Verify through public API: still 2 distinct Releases (1 album + 1 standalone track), Source stayed 'Bandcamp Feed', all states preserved!
        all_resp = client.get("/api/releases?filter=all")
        self.assertEqual(all_resp.status_code, 200)
        flat_releases = [r for w in all_resp.json()["weeks"] for r in w["releases"]]
        self.assertEqual(len(flat_releases), 2)

        merged_album = next(r for r in flat_releases if r["id"] == initial_id)
        self.assertEqual(merged_album["source"], "Bandcamp Feed")
        self.assertEqual(merged_album["iso_week"], "2026-W49")
        self.assertEqual(merged_album["first_synced_at"], "2026-12-01T10:00:00+00:00")
        self.assertEqual(merged_album["is_listened"], 1)
        self.assertEqual(merged_album["is_starred"], 1)
        self.assertEqual(merged_album["starred_track_count"], 1)
        t0 = merged_album["tracks"][0]
        self.assertTrue(t0["is_starred"])
        self.assertEqual(t0["bpm"], 128.5)
        self.assertTrue(t0["bpm_locked"])
        self.assertEqual(t0["key1"], "8A")
        self.assertTrue(t0["key_locked"])
        self.assertEqual(t0["waveform"]["low"], [20, 180])

    def test_source_filter_badges_audition_history_retention_and_starred_csv_source_column(self):
        from app.database import get_db_connection, init_db, upsert_release_preserving_state
        from app.main import app

        init_db()
        with get_db_connection() as conn:
            # Release 1: Mail (later upgraded in place to Bandcamp Feed to verify Audition History retention)
            upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://a.bandcamp.com/album/mail-first",
                    "title": "Mail First Album",
                    "artist": "Hypnus",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "101",
                    "stream_url": "https://s/101_1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Mist 1", "duration": 240, "stream_url": "https://s/101_1.mp3", "is_starred": True},
                        {"track_num": 2, "title": "Mist 2", "duration": 260, "stream_url": "https://s/101_2.mp3", "is_starred": False},
                    ]),
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-10T08:00:00+00:00",
            )
            # Release 2: Mail only
            upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://b.bandcamp.com/album/mail-only",
                    "title": "Mail Exclusive",
                    "artist": "Northern Electronics",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "202",
                    "stream_url": "https://s/202_1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Ice", "duration": 300, "stream_url": "https://s/202_1.mp3", "is_starred": True},
                    ]),
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-11T08:00:00+00:00",
            )
            conn.commit()

            # Upgrade Release 1 in place from Mail -> Bandcamp Feed
            upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://a.bandcamp.com/album/mail-first",
                    "title": "Mail First Album",
                    "artist": "Hypnus",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "101",
                    "stream_url": "https://s/101_1_new.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Mist 1", "duration": 240, "stream_url": "https://s/101_1_new.mp3"},
                        {"track_num": 2, "title": "Mist 2", "duration": 260, "stream_url": "https://s/101_2_new.mp3"},
                    ]),
                },
                incoming_source="Bandcamp Feed",
                iso_week="2026-W50",
                now_iso="2026-12-12T08:00:00+00:00",
            )
            conn.commit()

        client = TestClient(app)

        # Verify Starred Export CSV carries Source for both Bandcamp Feed and Mail starred tracks
        csv_resp = client.get("/api/export/csv?filter=starred")
        self.assertEqual(csv_resp.status_code, 200)
        csv_rows = list(csv.DictReader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
        by_track = {r["Track Title"]: r for r in csv_rows}
        self.assertEqual(by_track["Mist 1"]["Source"], "Bandcamp Feed")
        self.assertEqual(by_track["Ice"]["Source"], "Mail")

        # Verify Full-Stack UI via DeckHarnessSession: badges in Card View & List View, Audition History retention, and composable Source filter
        s = self._new_session(client, initial_audition_history=["1_0"], initial_storage={"bc_hub_auto_preload": "false"})
        st_card = s.state
        self.assertEqual(st_card["sourceFilterValue"], "all")
        self.assertEqual(st_card["sourceFilterFeedOptionText"], "Feed")
        cards_by_id = {c["id"]: c for c in st_card["cards"]}
        self.assertEqual(cards_by_id[1]["releaseSource"], "Bandcamp Feed")
        self.assertEqual(cards_by_id[1]["sourceBadgeText"], "Feed")
        self.assertIn("bg-bc-500/15", cards_by_id[1]["sourceBadgeClasses"])
        self.assertIn("text-bc-300", cards_by_id[1]["sourceBadgeClasses"])
        self.assertEqual(cards_by_id[2]["releaseSource"], "Mail")
        self.assertEqual(cards_by_id[2]["sourceBadgeText"], "Mail")
        self.assertIn("bg-violet-500/15", cards_by_id[2]["sourceBadgeClasses"])
        self.assertIn("text-violet-300", cards_by_id[2]["sourceBadgeClasses"])
        self.assertIn("border-violet-500/35", cards_by_id[2]["sourceBadgeClasses"])
        # Track 0 on Release 1 was in Audition History ("1_0") before Mail -> Bandcamp Feed merge; id=1 stayed stable so it remains dimmed!
        self.assertTrue(cards_by_id[1]["tracks"][0]["isDimmed"])

        # Switch to Release List View and verify badges render on list rows too
        st_list = s.act("click_view_list")
        list_by_id = {r["id"]: r for r in st_list["listReleases"]}
        self.assertEqual(list_by_id[1]["releaseSource"], "Bandcamp Feed")
        self.assertEqual(list_by_id[1]["sourceBadgeText"], "Feed")
        self.assertEqual(list_by_id[2]["releaseSource"], "Mail")
        self.assertEqual(list_by_id[2]["sourceBadgeText"], "Mail")
        self.assertIn("bg-violet-500/15", list_by_id[2]["sourceBadgeClasses"])
        self.assertIn("text-violet-300", list_by_id[2]["sourceBadgeClasses"])

        # Filter by Source = Bandcamp Feed
        st_feed_only = s.act("set_source_filter", source="feed")
        self.assertEqual([r["id"] for r in st_feed_only["listReleases"]], [1])

        # Filter by Source = Mail
        st_mail_only = s.act("set_source_filter", source="mail")
        self.assertEqual([r["id"] for r in st_mail_only["listReleases"]], [2])

        # Compose Source = All + Starred filter (flat Favorites view in v3.2.0) + Keyword search
        s.act("set_source_filter", source="all")
        s.act("click_filter", filter="starred")
        st_composed = s.act("set_search", query="Hypnus")
        self.assertEqual([r["releaseId"] for r in st_composed["playlistTrackRows"]], [1])


class _InMemoryKeyringBackend:
    priority = 10

    def __init__(self):
        self.store = {}

    def get_password(self, service, username):
        return self.store.get((service, username))

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def delete_password(self, service, username):
        import keyring.errors
        if (service, username) not in self.store:
            raise keyring.errors.PasswordDeleteError("not found")
        del self.store[(service, username)]


class _UnavailableKeyringBackend:
    priority = 0

    def get_password(self, service, username):
        raise RuntimeError("No OS keyring")

    def set_password(self, service, username, password):
        raise RuntimeError("No OS keyring")

    def delete_password(self, service, username):
        raise RuntimeError("No OS keyring")


class TestTicket02BandcampCookieKeyringAuth(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name) / "data"
        self.auth_dir = Path(self.temp_dir.name) / ".auth"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.auth_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "test_feed_t02.db"

        self.keyring_backend = _InMemoryKeyringBackend()
        self.patchers = [
            patch("app.database.DB_PATH", self.db_path),
            patch("app.database.DATA_DIR", self.data_dir),
            patch("app.routers.api.DB_PATH", self.db_path),
            patch("keyring.get_keyring", side_effect=lambda: self.keyring_backend),
            patch("keyring.get_password", side_effect=self.keyring_backend.get_password),
            patch("keyring.set_password", side_effect=self.keyring_backend.set_password),
            patch("keyring.delete_password", side_effect=self.keyring_backend.delete_password),
        ]
        for p in self.patchers:
            p.start()

        from app.database import init_db
        init_db()
        self.sessions = []

    def tearDown(self):
        for s in self.sessions:
            s.close()
        for p in reversed(self.patchers):
            p.stop()
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_smart_paste_formats_live_verification_zero_secret_leak_and_reset_preservation(self):
        import logging
        from app.config import logger
        from app.main import app

        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        logger.addHandler(handler)
        client = TestClient(app)
        try:
            # Initially disconnected
            st0 = client.get("/api/auth/status").json()
            self.assertFalse(st0["bandcamp_connected"])
            self.assertIsNone(st0["bandcamp_username"])
            self.assertTrue(st0["bandcamp_keyring_available"])

            # Mock external Bandcamp HTTP boundary (collection_summary endpoint)
            async def _verify_get(url, client_kw, req_kw):
                tok = (client_kw.get("cookies") or {}).get("identity", "")
                resp = MagicMock()
                resp.headers = {}
                if tok.startswith("7%09VALID_SECRET_") or tok.startswith("7%09UI_TOKEN_"):
                    resp.status_code = 200
                    resp.json.return_value = {
                        "fan_id": 82985,
                        "collection_summary": {"fan_id": 82985, "username": "dj_selector"},
                    }
                else:
                    resp.status_code = 401
                    resp.json.return_value = {"error": True}
                return resp

            with patch("app.services.bandcamp_auth_service.httpx.AsyncClient", side_effect=_make_mock_async_http_client(get_handler=_verify_get)):
                # Format 1: Multi-line Copy as cURL with extraneous cookies & headers
                curl_snippet = (
                    "curl 'https://bandcamp.com/api/fan/2/collection_summary' \\\n"
                    "  -H 'accept: application/json' \\\n"
                    "  -b 'client_id=AAA111; identity=7%09VALID_SECRET_CURL%09xyz; js_logged_in=1'"
                )
                r1 = client.post("/api/auth/bandcamp/connect", json={"raw_input": curl_snippet})
                self.assertEqual(r1.status_code, 200)
                self.assertEqual(r1.json()["username"], "dj_selector")
                self.assertEqual(r1.json()["fan_id"], "82985")

                # Verify ONLY the extracted identity token (not client_id/curl) is stored in OS keyring
                self.assertEqual(len(self.keyring_backend.store), 1)
                stored_payload = json.loads(next(iter(self.keyring_backend.store.values())))
                self.assertEqual(stored_payload["identity"], "7%09VALID_SECRET_CURL%09xyz")
                self.assertNotIn("client_id", json.dumps(stored_payload))

                # Format 2: Cookie: header line
                header_snippet = "Cookie: foo=bar; identity=7%09VALID_SECRET_HDR%09abc; baz=1"
                r2 = client.post("/api/auth/bandcamp/connect", json={"raw_input": header_snippet})
                self.assertEqual(r2.status_code, 200)
                stored_payload2 = json.loads(next(iter(self.keyring_backend.store.values())))
                self.assertEqual(stored_payload2["identity"], "7%09VALID_SECRET_HDR%09abc")

                # Format 3: Raw identity value
                r3 = client.post("/api/auth/bandcamp/connect", json={"raw_input": "7%09VALID_SECRET_RAW%09999"})
                self.assertEqual(r3.status_code, 200)

                # Invalid/expired token rejected with 401 and does NOT overwrite or leak
                r_bad = client.post("/api/auth/bandcamp/connect", json={"raw_input": "7%09EXPIRED_TOKEN"})
                self.assertEqual(r_bad.status_code, 401)

                # Malformed cURL without identity cookie rejected with 400
                r_malformed = client.post(
                    "/api/auth/bandcamp/connect",
                    json={"raw_input": "curl 'https://bandcamp.com/' -H 'Cookie: js_logged_in=1'"},
                )
                self.assertEqual(r_malformed.status_code, 400)

            # Status endpoint reports connection & username, NEVER returning raw identity secret
            st_conn = client.get("/api/auth/status")
            self.assertEqual(st_conn.status_code, 200)
            self.assertTrue(st_conn.json()["bandcamp_connected"])
            self.assertEqual(st_conn.json()["bandcamp_username"], "dj_selector")
            self.assertNotIn("VALID_SECRET", st_conn.text)

            # Danger Zone database RESET preserves OS keyring credential
            rst = client.post("/api/database/reset", json={"confirmation": "RESET"})
            self.assertEqual(rst.status_code, 200)
            self.assertTrue(client.get("/api/auth/status").json()["bandcamp_connected"])

            # Zero plaintext leakage on disk (.auth/, data/) or in logs
            for secret_piece in ("VALID_SECRET_CURL", "VALID_SECRET_HDR", "VALID_SECRET_RAW", "EXPIRED_TOKEN"):
                self.assertNotIn(secret_piece, log_stream.getvalue())
                for folder in (self.data_dir, self.auth_dir):
                    for file_p in folder.rglob("*"):
                        if file_p.is_file():
                            raw_bytes = file_p.read_bytes()
                            self.assertNotIn(secret_piece.encode("utf-8"), raw_bytes)

            # Disconnect removes credential from OS keyring
            disc = client.post("/api/auth/bandcamp/disconnect")
            self.assertEqual(disc.status_code, 200)
            self.assertEqual(len(self.keyring_backend.store), 0)
            self.assertFalse(client.get("/api/auth/status").json()["bandcamp_connected"])
        finally:
            logger.removeHandler(handler)

    def test_fail_closed_when_os_keyring_is_unavailable(self):
        from app.main import app

        self.keyring_backend = _UnavailableKeyringBackend()
        client = TestClient(app)

        st = client.get("/api/auth/status")
        self.assertEqual(st.status_code, 200)
        self.assertFalse(st.json()["bandcamp_connected"])
        self.assertFalse(st.json()["bandcamp_keyring_available"])

        async def fake_verify(identity_token: str):
            return {"fan_id": "82985", "username": "dj_selector"}

        with patch("app.services.bandcamp_auth_service.verify_bandcamp_identity", side_effect=fake_verify):
            resp = client.post("/api/auth/bandcamp/connect", json={"raw_input": "7%09SECRET_NO_KEYRING"})
            self.assertIn(resp.status_code, (400, 503))
            # Confirm zero fallback files were created in .auth/
            self.assertEqual(list(self.auth_dir.glob("*")), [])

    def test_settings_modal_bandcamp_connect_and_disconnect_ui_flow(self):
        from app.main import app

        client = TestClient(app)

        async def _ui_verify_get(url, client_kw, req_kw):
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            resp.json.return_value = {
                "fan_id": 82985,
                "collection_summary": {"fan_id": 82985, "username": "techno_curator"},
            }
            return resp

        with patch("app.services.bandcamp_auth_service.httpx.AsyncClient", side_effect=_make_mock_async_http_client(get_handler=_ui_verify_get)):
            s = DeckHarnessSession(client, initial_storage={"bc_hub_auto_preload": "false"})
            self.sessions.append(s)

            st_open = s.act("open_settings")
            self.assertTrue(st_open["settingsModalOpen"])
            self.assertEqual(st_open["bcCookieInputType"], "password")
            self.assertTrue(st_open["bcConnectFormVisible"])
            self.assertFalse(st_open["bcDisconnectVisible"])
            self.assertIn("未連結", st_open["bcAuthBadgeText"])

            s.act("set_bc_cookie_input", value="Cookie: identity=7%09UI_TOKEN_123; js_logged_in=1")
            st_connected = s.act("click_bc_connect")
            self.assertIn("techno_curator", st_connected["bcAuthBadgeText"])
            self.assertFalse(st_connected["bcConnectFormVisible"])
            self.assertTrue(st_connected["bcDisconnectVisible"])
            # Password input must be cleared immediately after connect so secret doesn't linger in DOM
            self.assertEqual(st_connected["bcCookieInputValue"], "")

            st_disc = s.act("click_bc_disconnect")
            self.assertIn("未連結", st_disc["bcAuthBadgeText"])
            self.assertTrue(st_disc["bcConnectFormVisible"])
            self.assertFalse(st_disc["bcDisconnectVisible"])

    def test_upgrade_guide_documents_adr_0006_os_credential_manager_behavior(self):
        upgrade_text = (Path(__file__).resolve().parent.parent / "docs" / "UPGRADE.md").read_text(encoding="utf-8")
        self.assertIn("ADR 0006", upgrade_text)
        self.assertIn("Bandcamp Feed", upgrade_text)


class TestTicket03RoutineFeedSyncAndDualSourceIsolation(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_feed_t03.db"
        self.keyring_backend = _InMemoryKeyringBackend()
        self.patchers = [
            patch("app.database.DB_PATH", self.db_path),
            patch("app.routers.api.DB_PATH", self.db_path),
            patch("app.services.sync_pipeline.DB_PATH", self.db_path),
            patch("keyring.get_keyring", side_effect=lambda: self.keyring_backend),
            patch("keyring.get_password", side_effect=self.keyring_backend.get_password),
            patch("keyring.set_password", side_effect=self.keyring_backend.set_password),
            patch("keyring.delete_password", side_effect=self.keyring_backend.delete_password),
        ]
        for p in self.patchers:
            p.start()

        from app.database import init_db
        init_db()
        self.sessions = []

    def tearDown(self):
        for s in self.sessions:
            s.close()
        for p in reversed(self.patchers):
            p.stop()
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def _seed_bandcamp_credential(self, identity="7%09FEED_LIVE_TOK", fan_id="82985", username="feed_dj"):
        from app.services.bandcamp_auth_service import save_bandcamp_session
        save_bandcamp_session(identity, fan_id, username)

    def test_standalone_feed_sync_story_timestamp_boundary_noise_filter_jitter_and_differential_scraping(self):
        """Feed-only sync (no Gmail): verifies story_timestamp boundary (not back-catalog release date), noise filtering, 1.5-3.5s jitter, and skipping redundant album HTML fetches on repeat scan."""
        from app.main import app

        self._seed_bandcamp_credential()
        client = TestClient(app)

        now_ts = int(datetime.now(timezone.utc).timestamp())
        two_days_ago_ts = now_ts - 2 * 86400
        three_days_ago_ts = now_ts - 3 * 86400
        ten_days_ago_ts = now_ts - 10 * 86400

        # Page 1 starts with a fan purchase of a 2018 back-catalog album (story_date = today, release_date = 2018):
        # MUST be filtered out as noise AND MUST NOT terminate pagination prematurely!
        page_1_payload = {
            "stories": {
                "entries": [
                    {
                        "story_type": "p",
                        "story_date": now_ts - 120,
                        "item_url": "https://oldlabel.bandcamp.com/album/2018-classic?from=fan_purchase",
                        "tralbum_type": "a",
                        "tralbum_id": 201801,
                        "album_release_date": "10 Jan 2018 00:00:00 GMT",
                    },
                    {
                        "story_type": "fp",
                        "story_date": now_ts - 300,
                        "item_url": "https://oldlabel.bandcamp.com/album/fan-pick-noise",
                        "tralbum_type": "a",
                        "tralbum_id": 201902,
                    },
                    {
                        "story_type": "nr",
                        "story_date": two_days_ago_ts,
                        "item_url": "https://semantica.bandcamp.com/album/new-ep-01?from=feed",
                        "tralbum_type": "a",
                        "tralbum_id": 5001,
                        "item_title": "New EP 01",
                        "band_name": "Svreca",
                    },
                    {
                        "story_type": "post",
                        "story_date": two_days_ago_ts - 60,
                        "body": "T-shirt merch drop only https://semantica.bandcamp.com/merch/shirt",
                    },
                    {
                        "story_type": "comment",
                        "story_date": two_days_ago_ts - 90,
                        "body": "Love this album https://semantica.bandcamp.com/album/fan-comment-noise",
                    },
                    {
                        "story_type": "post",
                        "story_date": two_days_ago_ts - 100,
                        "fan_id": 82985,
                        "item_url": "https://ownpurchase.bandcamp.com/album/own-fan-activity",
                        "tralbum_type": "a",
                        "tralbum_id": 99991,
                    },
                ],
                "oldest_story_date": two_days_ago_ts - 100,
                "more_available": True,
            }
        }
        # Page 2 has a valid new track ('np'), an artist announcement with a valid release URL in body, and an entry older than 7 days (ten_days_ago_ts) which MUST stop pagination before Page 3!
        page_2_payload = {
            "stories": {
                "entries": [
                    {
                        "story_type": "np",
                        "story_date": three_days_ago_ts,
                        "item_url": "https://polegroup.bandcamp.com/track/acid-tool-7?utm_source=feed#play",
                        "tralbum_type": "t",
                        "tralbum_id": 6002,
                        "item_title": "Acid Tool 7",
                        "band_name": "Oscar Mulero",
                    },
                    {
                        "story_type": "post",
                        "story_date": three_days_ago_ts - 120,
                        "band_name": "Delsin",
                        "body": "Out now! Listen to our new EP at https://delsin.bandcamp.com/album/announcement-ep?from=post",
                    },
                    {
                        "story_type": "nr",
                        "story_date": ten_days_ago_ts,
                        "item_url": "https://too-old.bandcamp.com/album/should-stop-here",
                        "tralbum_type": "a",
                        "tralbum_id": 7003,
                    },
                ],
                "oldest_story_date": ten_days_ago_ts,
                "more_available": True,
            }
        }

        feed_page_calls = []
        sleep_delays = []
        scraped_urls = []

        async def _feed_post(url, client_kw, req_kw):
            feed_page_calls.append((url, req_kw))
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            resp.json.return_value = page_1_payload if len(feed_page_calls) == 1 else page_2_payload
            return resp

        fake_feed_http_factory = _make_mock_async_http_client(post_handler=_feed_post)

        async def fake_sleep(delay):
            sleep_delays.append(delay)

        async def fake_scrape(url, **kw):
            scraped_urls.append(url)
            if "new-ep-01" in url:
                return {
                    "url": "https://semantica.bandcamp.com/album/new-ep-01",
                    "title": "New EP 01",
                    "artist": "Svreca",
                    "cover_image_url": "https://img/5001.jpg",
                    "entity_type": "album",
                    "entity_id": "5001",
                    "stream_url": "https://stream.mock/5001_1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Intro", "duration": 210, "stream_url": "https://stream.mock/5001_1.mp3"},
                        {"track_num": 2, "title": "Vortex", "duration": 340, "stream_url": "https://stream.mock/5001_2.mp3"},
                    ]),
                }
            if "announcement-ep" in url:
                return {
                    "url": "https://delsin.bandcamp.com/album/announcement-ep",
                    "title": "Announcement EP",
                    "artist": "Delsin",
                    "cover_image_url": "https://img/7009.jpg",
                    "entity_type": "album",
                    "entity_id": "7009",
                    "stream_url": "https://stream.mock/7009_1.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Signal", "duration": 270, "stream_url": "https://stream.mock/7009_1.mp3"},
                    ]),
                }
            return {
                "url": "https://polegroup.bandcamp.com/track/acid-tool-7",
                "title": "Acid Tool 7",
                "artist": "Oscar Mulero",
                "cover_image_url": "https://img/6002.jpg",
                "entity_type": "track",
                "entity_id": "6002",
                "stream_url": "https://stream.mock/6002_1.mp3",
                "tracks_json": json.dumps([
                    {"track_num": 1, "title": "Acid Tool 7", "duration": 365, "stream_url": "https://stream.mock/6002_1.mp3"},
                ]),
            }

        with patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_feed_http_factory), \
             patch("app.services.bandcamp_feed_service.asyncio.sleep", side_effect=fake_sleep), \
             patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", side_effect=fake_scrape):
            sse_resp = client.get("/api/sync/stream")
            self.assertEqual(sse_resp.status_code, 200)
            events = [
                json.loads(line[5:].strip())
                for line in sse_resp.text.splitlines()
                if line.startswith("data:")
            ]

        complete_evt = next(e for e in events if e["status"] == "complete")
        self.assertEqual(complete_evt["added"], 3)
        # Stopped at Page 2 upon seeing ten_days_ago_ts < start_date (never fetched Page 3!)
        self.assertEqual(len(feed_page_calls), 2)
        # Randomized jitter between Page 1 and Page 2 is strictly within [1.5, 3.5] seconds
        self.assertEqual(len(sleep_delays), 1)
        self.assertGreaterEqual(sleep_delays[0], 1.5)
        self.assertLessEqual(sleep_delays[0], 3.5)
        # Strictly the 3 valid releases (nr, np, release-URL announcement) were scraped; fan purchase, fan pick, own fan_id activity, merch post, fan comment, and >7d old item skipped!
        self.assertEqual(len(scraped_urls), 3)

        # Verify persisted Releases have Source = 'Bandcamp Feed'
        rels_resp = client.get("/api/releases?filter=all")
        all_rels = [r for w in rels_resp.json()["weeks"] for r in w["releases"]]
        self.assertEqual(len(all_rels), 3)
        self.assertTrue(all(r["source"] == "Bandcamp Feed" for r in all_rels))

        # Run overlapping routine sync a second time: playable 'Bandcamp Feed' items MUST skip redundant album HTML scraping!
        feed_page_calls.clear()
        scraped_urls.clear()
        with patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_feed_http_factory), \
             patch("app.services.bandcamp_feed_service.asyncio.sleep", side_effect=fake_sleep), \
             patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", side_effect=fake_scrape):
            sse_resp_2 = client.get("/api/sync/stream")
            self.assertEqual(sse_resp_2.status_code, 200)

        self.assertEqual(len(scraped_urls), 0, "Playable Bandcamp Feed rows must skip re-scraping HTML on overlapping routine scan")

    def test_dual_source_isolation_commits_gmail_when_feed_hits_429_or_auth_expiry_without_blocking_alert(self):
        """Dual-source sync: when Gmail succeeds and Bandcamp Feed hits HTTP 429 or 401/CAPTCHA, Gmail releases persist & render, Deck playback stays unpaused with zero alert(), and #sync-toast-banner shows the recovery notice."""
        from app.database import get_db_connection, upsert_release_preserving_state
        from app.main import app

        self._seed_bandcamp_credential()
        # Seed 1 initial playable release so we can start Floating Deck playback BEFORE clicking Immediate Sync
        with get_db_connection() as conn:
            upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://seed.bandcamp.com/album/playing-now",
                    "title": "Playing Now",
                    "artist": "Deck Artist",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "111",
                    "stream_url": "https://stream.mock/seed.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Playing Track", "duration": 240, "stream_url": "https://stream.mock/seed.mp3"},
                    ]),
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-10T00:00:00+00:00",
            )
            conn.commit()

        client = TestClient(app)

        fake_gmail = MagicMock()
        fake_gmail.users().messages().get().execute.return_value = {
            "internalDate": str(int(datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)),
            "payload": {},
        }
        gmail_scraped = {
            "url": "https://healthy-mail.bandcamp.com/album/mail-survivor",
            "title": "Mail Survivor EP",
            "artist": "Healthy Mail Artist",
            "cover_image_url": "",
            "entity_type": "album",
            "entity_id": "222",
            "stream_url": "https://stream.mock/mail222.mp3",
            "tracks_json": json.dumps([
                {"track_num": 1, "title": "Survivor", "duration": 200, "stream_url": "https://stream.mock/mail222.mp3"},
            ]),
        }

        feed_call_count = 0

        async def _post_429(url, client_kw, req_kw):
            nonlocal feed_call_count
            feed_call_count += 1
            resp = MagicMock()
            resp.status_code = 429
            resp.headers = {"Retry-After": "30"}
            return resp

        fake_429_feed_http_factory = _make_mock_async_http_client(post_handler=_post_429)

        with patch("app.routers.api.get_credentials", return_value=MagicMock()):
            s = DeckHarnessSession(client, initial_storage={"bc_hub_auto_preload": "false"})
            self.sessions.append(s)

            # Start playing Release 1 in Floating Deck
            st_playing = s.act("click_card", releaseId=1)
            self.assertFalse(st_playing["audioPaused"])

            # Open Sync Popover and submit unified sync while Gmail succeeds (+1 release) and Feed returns HTTP 429 on page 1
            st_popover = s.act("click_sync")
            self.assertTrue(st_popover["syncPopoverOpen"])
            self.assertTrue(st_popover["syncMailChecked"])
            self.assertTrue(st_popover["syncFeedChecked"])
            with patch("app.services.sync_pipeline.build_gmail_service", return_value=fake_gmail), \
                 patch("app.services.sync_pipeline.fetch_messages_paginated", return_value=[{"id": "gm_1"}]), \
                 patch("app.services.sync_pipeline.extract_email_html", return_value='<a href="https://healthy-mail.bandcamp.com/album/mail-survivor">ep</a>'), \
                 patch("app.services.sync_pipeline.scrape_bandcamp_metadata", return_value=gmail_scraped), \
                 patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_429_feed_http_factory):
                st_after_sync = s.act("click_sync_submit")

        # 1. Popover auto-closed and Feed stopped immediately on first 429 response
        self.assertFalse(st_after_sync["syncPopoverOpen"])
        self.assertEqual(feed_call_count, 1)
        # 2. Zero blocking browser alert() dialogs; Floating Deck audio stays playing!
        self.assertEqual(st_after_sync["alerts"], [])
        self.assertFalse(st_after_sync["audioPaused"])
        # 3. Healthy Gmail Release was committed and rendered in the timeline!
        self.assertEqual(len(st_after_sync["cards"]), 2)
        # 4. Non-blocking #sync-toast-banner is visible with the Feed 429 warning
        self.assertTrue(st_after_sync["syncToastVisible"])
        self.assertIn("429", st_after_sync["syncToastText"])

    def test_reverse_isolation_gmail_failure_does_not_block_feed_and_25_page_cap_stops_gracefully(self):
        from app.main import app

        client = TestClient(app)

        # Case A: Neither Gmail nor Feed connected -> Sync Popover disables submit and exposes quick Settings CTA, zero alert()
        with patch("app.routers.api.get_credentials", return_value=None), \
             patch("app.services.sync_pipeline.build_gmail_service", return_value=None):
            s = DeckHarnessSession(client, initial_storage={"bc_hub_auto_preload": "false"})
            self.sessions.append(s)
            st_none = s.act("click_sync")
            self.assertEqual(st_none["alerts"], [])
            self.assertTrue(st_none["syncPopoverOpen"])
            self.assertTrue(st_none["syncMailDisabled"])
            self.assertTrue(st_none["syncFeedDisabled"])
            self.assertTrue(st_none["syncSubmitDisabled"])
            self.assertTrue(st_none["syncUnconnectedNoticeVisible"])
            st_settings = s.act("click_sync_open_settings")
            self.assertFalse(st_settings["syncPopoverOpen"])
            self.assertTrue(st_settings["settingsModalOpen"])

        # Case B: Gmail raises exception mid-query, Bandcamp Feed is healthy and hits 25-page hard ceiling
        self._seed_bandcamp_credential()
        now_ts = int(datetime.now(timezone.utc).timestamp())
        page_counter = 0

        async def _post_25_pages(url, client_kw, req_kw):
            nonlocal page_counter
            page_counter += 1
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            entries = []
            if page_counter == 1:
                entries.append({
                    "story_type": "nr",
                    "story_date": now_ts - 600,
                    "item_url": "https://feed-survives.bandcamp.com/album/resilient-ep",
                    "tralbum_type": "a",
                    "tralbum_id": 8801,
                })
            else:
                # Still inside the 7-day window so only the 25-page ceiling stops the loop
                entries.append({
                    "story_type": "p",
                    "story_date": now_ts - page_counter * 1800,
                    "item_url": "https://noise.bandcamp.com/album/fan-purchase",
                })
            resp.json.return_value = {
                "stories": {
                    "entries": entries,
                    "oldest_story_date": now_ts - page_counter * 1800,
                    "more_available": True,
                }
            }
            return resp

        fake_25_page_feed_factory = _make_mock_async_http_client(post_handler=_post_25_pages)

        broken_gmail = MagicMock()
        async def _boom_fetch(*a, **kw):
            raise RuntimeError("Gmail 503 Unavailable")

        scraped_feed_ep = {
            "url": "https://feed-survives.bandcamp.com/album/resilient-ep",
            "title": "Resilient EP",
            "artist": "Feed Survivor",
            "cover_image_url": "",
            "entity_type": "album",
            "entity_id": "8801",
            "stream_url": "https://stream.mock/8801.mp3",
            "tracks_json": json.dumps([
                {"track_num": 1, "title": "Still Standing", "duration": 220, "stream_url": "https://stream.mock/8801.mp3"},
            ]),
        }

        async def _noop_sleep(_d):
            return None

        with patch("app.services.sync_pipeline.build_gmail_service", return_value=broken_gmail), \
             patch("app.services.sync_pipeline.fetch_messages_paginated", side_effect=RuntimeError("Gmail 503 Unavailable")), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_25_page_feed_factory), \
             patch("app.services.bandcamp_feed_service.asyncio.sleep", side_effect=_noop_sleep), \
             patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", return_value=scraped_feed_ep):
            sse_resp = client.get("/api/sync/stream")
            self.assertEqual(sse_resp.status_code, 200)
            events = [json.loads(line[5:].strip()) for line in sse_resp.text.splitlines() if line.startswith("data:")]

        self.assertEqual(page_counter, 25, "Cursor pagination must stop strictly at 25 pages")
        complete_evt = next(e for e in events if e["status"] == "complete")
        self.assertEqual(complete_evt["added"], 1)
        warnings_joined = " | ".join(complete_evt.get("warnings") or [])
        self.assertIn("Gmail", warnings_joined)
        self.assertIn("25", warnings_joined)


class TestTicket04CustomDateRangeFeedBackfillAndGuardrails(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_feed_t04.db"
        self.keyring_backend = _InMemoryKeyringBackend()
        self.patchers = [
            patch("app.database.DB_PATH", self.db_path),
            patch("app.routers.api.DB_PATH", self.db_path),
            patch("app.services.sync_pipeline.DB_PATH", self.db_path),
            patch("keyring.get_keyring", side_effect=lambda: self.keyring_backend),
            patch("keyring.get_password", side_effect=self.keyring_backend.get_password),
            patch("keyring.set_password", side_effect=self.keyring_backend.set_password),
            patch("keyring.delete_password", side_effect=self.keyring_backend.delete_password),
        ]
        for p in self.patchers:
            p.start()

        from app.database import init_db
        from app.services.bandcamp_auth_service import save_bandcamp_session

        init_db()
        save_bandcamp_session("7%09BACKFILL_TOK", "82985", "backfill_dj")
        self.sessions = []

    def tearDown(self):
        for s in self.sessions:
            s.close()
        for p in reversed(self.patchers):
            p.stop()
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_three_layer_date_guardrails_boundaries_and_historical_fast_forward_backfill(self):
        from datetime import timedelta
        from app.main import app
        from app.services.bandcamp_feed_service import compute_iso_week_utc

        client = TestClient(app)
        local_tz = datetime.now().astimezone().tzinfo or timezone.utc
        today = datetime.now(local_tz).date()

        # 1. Rejections: start > end, end > today, > 30-day span (31d), > 90-day lookback (91d), incomplete params
        self.assertEqual(
            client.get(f"/api/sync/stream?source=feed&start_date={today.isoformat()}&end_date={(today - timedelta(days=1)).isoformat()}").status_code,
            400,
        )
        self.assertEqual(
            client.get(f"/api/sync/stream?source=feed&start_date={today.isoformat()}&end_date={(today + timedelta(days=1)).isoformat()}").status_code,
            400,
        )
        self.assertEqual(
            client.get(f"/api/sync/stream?source=feed&start_date={(today - timedelta(days=31)).isoformat()}&end_date={today.isoformat()}").status_code,
            400,
        )
        self.assertEqual(
            client.get(
                f"/api/sync/stream?source=feed&start_date={(today - timedelta(days=91)).isoformat()}&end_date={(today - timedelta(days=70)).isoformat()}"
            ).status_code,
            400,
        )
        self.assertEqual(
            client.get(f"/api/sync/stream?source=feed&start_date={today.isoformat()}").status_code,
            400,
        )

        # 2. Valid exact edge boundaries: 0-day same-day, exact 30-day span, exact 90-day lookback (90d..60d ago)
        target_start = today - timedelta(days=90)
        target_end = today - timedelta(days=60)  # exact 30-day span AND exact 90-day lookback!

        newer_than_window_ts = datetime.combine(today - timedelta(days=10), datetime.min.time(), tzinfo=local_tz).timestamp() + 3600
        inside_window_ts = datetime.combine(today - timedelta(days=75), datetime.min.time(), tzinfo=local_tz).timestamp() + 7200
        older_than_window_ts = datetime.combine(today - timedelta(days=95), datetime.min.time(), tzinfo=local_tz).timestamp() + 3600

        scraped_urls = []

        calls = []

        async def _post_backfill(url, client_kw, req_kw):
            calls.append(1)
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            if len(calls) == 1:
                # Page 1 contains items newer than end_date -> MUST fast-forward without scraping album HTML!
                resp.json.return_value = {
                    "stories": {
                        "entries": [
                            {
                                "story_type": "nr",
                                "story_date": newer_than_window_ts,
                                "item_url": "https://too-new.bandcamp.com/album/skip-me",
                                "tralbum_type": "a",
                                "tralbum_id": 1111,
                            }
                        ],
                        "oldest_story_date": newer_than_window_ts,
                        "more_available": True,
                    }
                }
            else:
                # Page 2 contains 1 item inside [90d..60d] window and 1 item older than 90d (terminates loop)
                resp.json.return_value = {
                    "stories": {
                        "entries": [
                            {
                                "story_type": "nr",
                                "story_date": inside_window_ts,
                                "item_url": "https://historical.bandcamp.com/album/deep-archive",
                                "tralbum_type": "a",
                                "tralbum_id": 2222,
                            },
                            {
                                "story_type": "nr",
                                "story_date": older_than_window_ts,
                                "item_url": "https://older-than-90d.bandcamp.com/album/stop",
                                "tralbum_type": "a",
                                "tralbum_id": 3333,
                            },
                        ],
                        "oldest_story_date": older_than_window_ts,
                        "more_available": True,
                    }
                }
            return resp

        fake_backfill_feed_http = _make_mock_async_http_client(post_handler=_post_backfill)

        async def _fake_scrape(url, **kw):
            scraped_urls.append(url)
            return {
                "url": "https://historical.bandcamp.com/album/deep-archive",
                "title": "Deep Archive LP",
                "artist": "Archive Master",
                "cover_image_url": "",
                "entity_type": "album",
                "entity_id": "2222",
                "stream_url": "https://stream.mock/2222.mp3",
                "tracks_json": json.dumps([
                    {"track_num": 1, "title": "Vault Cut", "duration": 320, "stream_url": "https://stream.mock/2222.mp3"},
                ]),
            }

        async def _noop_sleep(_d):
            return None

        with patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_backfill_feed_http), \
             patch("app.services.bandcamp_feed_service.asyncio.sleep", side_effect=_noop_sleep), \
             patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", side_effect=_fake_scrape):
            # Exact 90-day lookback + exact 30-day span
            r_ok = client.get(
                f"/api/sync/stream?source=feed&start_date={target_start.isoformat()}&end_date={target_end.isoformat()}"
            )
            self.assertEqual(r_ok.status_code, 200)
            # Same-day 0-day window also valid
            r_same = client.get(
                f"/api/sync/stream?source=feed&start_date={today.isoformat()}&end_date={today.isoformat()}"
            )
            self.assertEqual(r_same.status_code, 200)

        # Strictly the 1 release inside [target_start, target_end] was scraped (newer-than-end_date entry was fast-forwarded with zero HTML scrapes!)
        self.assertEqual(scraped_urls, ["https://historical.bandcamp.com/album/deep-archive"])

        rels = client.get("/api/releases?filter=all").json()["weeks"]
        self.assertEqual(len(rels), 1)
        expected_week = compute_iso_week_utc(inside_window_ts)
        self.assertEqual(rels[0]["week"], expected_week)
        self.assertEqual(rels[0]["releases"][0]["iso_week"], expected_week)
        self.assertEqual(rels[0]["releases"][0]["source"], "Bandcamp Feed")

    def test_settings_ui_custom_date_range_validation_and_backfill_execution(self):
        from datetime import timedelta
        from app.main import app

        client = TestClient(app)
        local_tz = datetime.now().astimezone().tzinfo or timezone.utc
        today = datetime.now(local_tz).date()

        with patch("app.routers.api.get_credentials", return_value=None):
            s = DeckHarnessSession(client, initial_storage={"bc_hub_auto_preload": "false"})
            self.sessions.append(s)
            st_open = s.act("click_sync")

            # Sync Popover opened; only Feed is connected so Mail is disabled and Feed is checked
            self.assertTrue(st_open["syncPopoverOpen"])
            self.assertTrue(st_open["syncMailDisabled"])
            self.assertFalse(st_open["syncMailChecked"])
            self.assertTrue(st_open["syncLimitDisabled"])
            self.assertFalse(st_open["syncFeedDisabled"])
            self.assertTrue(st_open["syncFeedChecked"])
            self.assertFalse(st_open["syncSubmitDisabled"])

            # Initialized to [today - 7 days, today]
            self.assertEqual(st_open["bcFeedEndDate"], today.isoformat())
            self.assertEqual(st_open["bcFeedStartDate"], (today - timedelta(days=7)).isoformat())

            # Quick presets adjust Feed date range accurately
            st_p14 = s.act("click_feed_preset", days=14)
            self.assertEqual(st_p14["bcFeedStartDate"], (today - timedelta(days=14)).isoformat())
            self.assertEqual(st_p14["bcFeedEndDate"], today.isoformat())

            # Client-side validation rejects > 30 days span, keeps popover open, and does NOT fire /api/sync/stream
            before_fetches = len(st_p14["fetchLog"])
            s.act(
                "set_bc_feed_dates",
                startDate=(today - timedelta(days=40)).isoformat(),
                endDate=today.isoformat(),
            )
            st_invalid = s.act("click_sync_submit")
            self.assertTrue(st_invalid["syncPopoverOpen"])
            self.assertIn("30", st_invalid["bcFeedRangeFeedbackText"])
            sync_calls = [u for u in st_invalid["fetchLog"][before_fetches:] if "/api/sync/stream" in str(u)]
            self.assertEqual(sync_calls, [])

            # Valid 14-day window triggers custom Feed backfill, closes popover, refreshes releases, and resets dates back to 7d
            valid_start = (today - timedelta(days=20)).isoformat()
            valid_end = (today - timedelta(days=6)).isoformat()
            story_ts = datetime.combine(today - timedelta(days=12), datetime.min.time(), tzinfo=local_tz).timestamp() + 3600

            async def _post_ui_feed(url, client_kw, req_kw):
                resp = MagicMock()
                resp.status_code = 200
                resp.headers = {}
                resp.json.return_value = {
                    "stories": {
                        "entries": [
                            {
                                "story_type": "nr",
                                "story_date": story_ts,
                                "item_url": "https://ui-backfill.bandcamp.com/album/custom-window-ep",
                                "tralbum_type": "a",
                                "tralbum_id": 7744,
                            }
                        ],
                        "oldest_story_date": story_ts,
                        "more_available": False,
                    }
                }
                return resp

            fake_ui_feed_http = _make_mock_async_http_client(post_handler=_post_ui_feed)

            scraped_custom = {
                "url": "https://ui-backfill.bandcamp.com/album/custom-window-ep",
                "title": "Custom Window EP",
                "artist": "Window Selector",
                "cover_image_url": "",
                "entity_type": "album",
                "entity_id": "7744",
                "stream_url": "https://stream.mock/7744.mp3",
                "tracks_json": json.dumps([
                    {"track_num": 1, "title": "Backfilled Track", "duration": 250, "stream_url": "https://stream.mock/7744.mp3"},
                ]),
            }

            with patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_ui_feed_http), \
                 patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", return_value=scraped_custom):
                s.act("set_bc_feed_dates", startDate=valid_start, endDate=valid_end)
                st_scanned = s.act("click_sync_submit")

        self.assertFalse(st_scanned["syncPopoverOpen"])
        self.assertEqual(len(st_scanned["cards"]), 1)
        self.assertEqual(st_scanned["cards"][0]["releaseSource"], "Bandcamp Feed")
        self.assertEqual(st_scanned["cards"][0]["sourceBadgeText"], "Feed")
        # After completion, Feed date window auto-resets back to default last 7 days
        self.assertEqual(st_scanned["bcFeedStartDate"], (today - timedelta(days=7)).isoformat())
        self.assertEqual(st_scanned["bcFeedEndDate"], today.isoformat())

    def test_code_review_regressions_fallback_merge_preserves_tracks_and_mid_run_abort_counts_earlier_commits(self):
        """Regression guard for code review findings:
        1. Transient fallback scrape (tracks_json='[]') on Mail -> Bandcamp Feed promotion preserves existing tracks, per-track stars, and locked analysis.
        2. Mid-run 401/CAPTCHA abort on page 2 retains page-1 added/updated counts and emits bandcamp_auth_expired warning_code.
        3. Neither source connected emits status='auth_required'.
        """
        from app.database import get_db_connection, upsert_release_preserving_state
        from app.main import app
        from app.services.bandcamp_auth_service import disconnect_bandcamp_session

        client = TestClient(app)

        # 1. Seed a curated Mail Release (starred track + locked BPM/Key + waveform)
        with get_db_connection() as conn:
            seeded = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://curated.bandcamp.com/album/gold-ep",
                    "title": "Gold EP",
                    "artist": "Curator",
                    "cover_image_url": "https://img/gold.jpg",
                    "entity_type": "album",
                    "entity_id": "5551",
                    "stream_url": "https://s/gold1.mp3",
                    "tracks_json": json.dumps([
                        {
                            "track_num": 1,
                            "title": "Golden Cut",
                            "duration": 290,
                            "stream_url": "https://s/gold1.mp3",
                            "is_starred": True,
                            "bpm": 130.0,
                            "bpm_locked": True,
                            "key1": "7A",
                            "key_locked": True,
                            "waveform": {"low": [12, 99], "mid": [8, 77], "high": [5, 55]},
                        }
                    ]),
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-10T00:00:00+00:00",
            )
            conn.commit()

        # Simulate Page 1 returning 1 brand-new Feed Release + 1 existing Mail Release (whose scrape hits transient fallback),
        # followed by Page 2 returning HTTP 401 (Session expired / CAPTCHA)
        now_ts = int(datetime.now(timezone.utc).timestamp())
        page_idx = 0

        async def _post_partial_abort(url, client_kw, req_kw):
            nonlocal page_idx
            page_idx += 1
            resp = MagicMock()
            if page_idx == 1:
                resp.status_code = 200
                resp.headers = {}
                resp.json.return_value = {
                    "stories": {
                        "entries": [
                            {
                                "story_type": "nr",
                                "story_date": now_ts - 1200,
                                "item_url": "https://curated.bandcamp.com/album/gold-ep",
                                "tralbum_type": "a",
                                "tralbum_id": 5551,
                            },
                            {
                                "story_type": "nr",
                                "story_date": now_ts - 2400,
                                "item_url": "https://fresh.bandcamp.com/album/page-one-new",
                                "tralbum_type": "a",
                                "tralbum_id": 5552,
                            },
                        ],
                        "oldest_story_date": now_ts - 2400,
                        "more_available": True,
                    }
                }
            else:
                resp.status_code = 401
                resp.headers = {}
            return resp

        fake_partial_abort_feed = _make_mock_async_http_client(post_handler=_post_partial_abort)

        async def _fake_scrape(url, **kw):
            if "gold-ep" in url:
                # Transient fallback placeholder with empty tracks_json
                return {
                    "url": "https://curated.bandcamp.com/album/gold-ep",
                    "title": "Bandcamp Release",
                    "artist": "Various Artists",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "",
                    "stream_url": "",
                    "tracks_json": "[]",
                }
            return {
                "url": "https://fresh.bandcamp.com/album/page-one-new",
                "title": "Page One New",
                "artist": "Fresh Artist",
                "cover_image_url": "",
                "entity_type": "album",
                "entity_id": "5552",
                "stream_url": "https://s/5552.mp3",
                "tracks_json": json.dumps([
                    {"track_num": 1, "title": "Fresh Cut", "duration": 210, "stream_url": "https://s/5552.mp3"},
                ]),
            }

        async def _noop_sleep(_d):
            return None

        with patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=fake_partial_abort_feed), \
             patch("app.services.bandcamp_feed_service.asyncio.sleep", side_effect=_noop_sleep), \
             patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", side_effect=_fake_scrape):
            sse_resp = client.get("/api/sync/stream")
            self.assertEqual(sse_resp.status_code, 200)
            events = [json.loads(line[5:].strip()) for line in sse_resp.text.splitlines() if line.startswith("data:")]

        complete_evt = next(e for e in events if e["status"] == "complete")
        # Earlier-page commits accurately reported as added=1 (fresh) and updated=1 (gold-ep promoted Mail -> Bandcamp Feed)
        self.assertEqual(complete_evt["added"], 1)
        self.assertEqual(complete_evt["updated"], 1)
        self.assertIn("bandcamp_auth_expired", complete_evt.get("warning_codes") or [])

        # Curated Mail Release was promoted to Bandcamp Feed WITHOUT losing its tracklist, star, or locked BPM/Key/waveform!
        rels = [r for w in client.get("/api/releases?filter=all").json()["weeks"] for r in w["releases"]]
        gold = next(r for r in rels if r["id"] == seeded["id"])
        self.assertEqual(gold["source"], "Bandcamp Feed")
        self.assertEqual(gold["title"], "Gold EP")
        self.assertEqual(gold["is_starred"], 1)
        self.assertEqual(len(gold["tracks"]), 1)
        self.assertTrue(gold["tracks"][0]["is_starred"])
        self.assertEqual(gold["tracks"][0]["bpm"], 130.0)
        self.assertEqual(gold["tracks"][0]["key1"], "7A")
        self.assertEqual(gold["tracks"][0]["waveform"]["low"], [12, 99])

        # 3. HTTP 200 unauthenticated payloads ({error: true} without message or not_signed_in) MUST emit bandcamp_auth_expired
        #    and UI toast Settings shortcut button opens Settings modal directly!
        for err_payload in ({"error": True}, {"error": True, "error_message": "not_signed_in"}):
            async def _post_unauth_200(url, client_kw, req_kw, _p=err_payload):
                resp = MagicMock()
                resp.status_code = 200
                resp.headers = {}
                resp.json.return_value = _p
                return resp

            with patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
                 patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=_make_mock_async_http_client(post_handler=_post_unauth_200)):
                r_unauth = client.get("/api/sync/stream")
                evts_unauth = [json.loads(l[5:].strip()) for l in r_unauth.text.splitlines() if l.startswith("data:")]
            comp_unauth = next(e for e in evts_unauth if e["status"] == "complete")
            self.assertIn("bandcamp_auth_expired", comp_unauth.get("warning_codes") or [])

        # Verify clicking #sync-toast-action-btn after bandcamp_auth_expired warning opens Settings and dismisses toast
        async def _post_200_expired(url, client_kw, req_kw):
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            resp.json.return_value = {"error": True, "error_message": "not_signed_in"}
            return resp

        with patch("app.routers.api.get_credentials", return_value=None), \
             patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=_make_mock_async_http_client(post_handler=_post_200_expired)):
            s = DeckHarnessSession(client, initial_storage={"bc_hub_auto_preload": "false"})
            self.sessions.append(s)
            s.act("click_sync")
            st_warn = s.act("click_sync_submit")
        self.assertTrue(st_warn["syncToastVisible"])
        self.assertIn("更新憑證", st_warn["syncToastActionText"])
        self.assertFalse(st_warn["settingsModalOpen"])
        st_opened = s.act("click_sync_toast_action")
        self.assertTrue(st_opened["settingsModalOpen"])
        self.assertFalse(st_opened["syncToastVisible"])

        # 4. Neither Gmail nor Bandcamp connected emits status='auth_required'
        disconnect_bandcamp_session()
        with patch("app.services.sync_pipeline.build_gmail_service", return_value=None):
            none_resp = client.get("/api/sync/stream")
            none_events = [json.loads(line[5:].strip()) for line in none_resp.text.splitlines() if line.startswith("data:")]
        self.assertEqual(none_events[0]["status"], "auth_required")


if __name__ == "__main__":
    unittest.main()
