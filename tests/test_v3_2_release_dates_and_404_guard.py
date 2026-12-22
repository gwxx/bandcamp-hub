import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from tests.test_floating_deck_behavior import DeckHarnessSession


class TestReleaseDateScrapingSortingAnd404Guard(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_rel_dates.db"
        self.p_db = patch("app.database.DB_PATH", self.db_path)
        self.p_data = patch("app.database.DATA_DIR", self.data_dir)
        self.p_api_db = patch("app.routers.api.DB_PATH", self.db_path)
        self.p_db.start()
        self.p_data.start()
        self.p_api_db.start()

        from app.database import init_db
        init_db()

    def tearDown(self):
        self.p_api_db.stop()
        self.p_data.stop()
        self.p_db.stop()
        self.temp_dir.cleanup()

    def test_scraper_extracts_release_date_and_skips_http_404_and_410(self):
        import asyncio
        from app.services.scraper_service import scrape_bandcamp_metadata

        sample_tralbum = json.dumps({
            "current": {
                "title": "Seeds Of Tomorrow - Part 1",
                "artist": "Mollono.Bass",
                "release_date": "27 Nov 2026 00:00:00 GMT",
                "publish_date": "23 Oct 2026 06:30:05 GMT",
                "id": 111,
            },
            "item_type": "album",
            "id": 111,
            "art_id": 999,
            "trackinfo": [
                {
                    "id": 222,
                    "track_num": 1,
                    "title": "Wunder",
                    "title_link": "/track/wunder",
                    "duration": 263.0,
                    "file": {"mp3-128": "https://t4.bcbits.com/stream/test.mp3"},
                }
            ],
        }).replace('"', "&quot;")
        html_200 = f'<html><head><meta property="og:site_name" content="Bandcamp"></head><body data-tralbum="{sample_tralbum}"></body></html>'

        async def _run():
            mock_resp_200 = MagicMock(status_code=200, text=html_200, url="https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-1")
            mock_resp_404 = MagicMock(status_code=404, text="Not Found", url="https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-2")
            mock_resp_410 = MagicMock(status_code=410, text="Gone", url="https://example.bandcamp.com/album/gone")

            with patch("app.services.scraper_service.asyncio.sleep", new=AsyncMock()):
                mock_client = AsyncMock()
                mock_client.__aenter__.return_value = mock_client

                mock_client.get.return_value = mock_resp_200
                with patch("app.services.scraper_service.httpx.AsyncClient", return_value=mock_client):
                    meta_ok = await scrape_bandcamp_metadata("https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-1")
                self.assertIsNotNone(meta_ok)
                self.assertEqual(meta_ok.get("release_date"), "2026-11-27")

                mock_client.get.reset_mock()
                mock_client.get.return_value = mock_resp_404
                with patch("app.services.scraper_service.httpx.AsyncClient", return_value=mock_client):
                    meta_404 = await scrape_bandcamp_metadata("https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-2")
                self.assertIsNone(meta_404)
                self.assertEqual(mock_client.get.call_count, 1)

                mock_client.get.reset_mock()
                mock_client.get.return_value = mock_resp_410
                with patch("app.services.scraper_service.httpx.AsyncClient", return_value=mock_client):
                    meta_410 = await scrape_bandcamp_metadata("https://example.bandcamp.com/album/gone")
                self.assertIsNone(meta_410)
                self.assertEqual(mock_client.get.call_count, 1)

        asyncio.run(_run())

    def test_intra_week_sorting_orders_by_release_date_desc_with_nulls_last_ignoring_listened(self):
        from app.database import get_db_connection, upsert_release_preserving_state
        from app.main import app

        with get_db_connection() as conn:
            # Older release date, unlistened
            r_old = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://a.bandcamp.com/album/older",
                    "title": "Older Release",
                    "artist": "Artist A",
                    "release_date": "2026-12-01",
                    "tracks_json": json.dumps([{"track_num": 1, "title": "T1", "duration": 100, "stream_url": "https://s/1.mp3"}]),
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-10T00:00:00+00:00",
            )
            # Missing release date, unlistened -> must be placed last in week
            r_missing = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://b.bandcamp.com/album/no-date",
                    "title": "Dateless Release",
                    "artist": "Artist B",
                    "tracks_json": json.dumps([{"track_num": 2, "title": "B2", "duration": 100, "stream_url": "https://s/b2.mp3"}, {"track_num": 1, "title": "B1", "duration": 100, "stream_url": "https://s/b1.mp3"}]),
                },
                incoming_source="Mail",
                iso_week="2026-W50",
                now_iso="2026-12-11T00:00:00+00:00",
            )
            # Newest release date, ALREADY LISTENED -> must still appear FIRST in 'all' view!
            r_new = upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://c.bandcamp.com/album/newest",
                    "title": "Newest Listened Release",
                    "artist": "Artist C",
                    "release_date": "2026-12-14",
                    "tracks_json": json.dumps([{"track_num": 1, "title": "C1", "duration": 120, "stream_url": "https://s/c1.mp3"}, {"track_num": 2, "title": "C2", "duration": 130, "stream_url": "https://s/c2.mp3"}]),
                },
                incoming_source="Bandcamp Feed",
                iso_week="2026-W50",
                now_iso="2026-12-12T00:00:00+00:00",
            )
            conn.execute("UPDATE releases SET is_listened = 1 WHERE id = ?;", (r_new["id"],))
            conn.commit()

        client = TestClient(app)
        resp_all = client.get("/api/releases?filter=all")
        self.assertEqual(resp_all.status_code, 200)
        w50 = resp_all.json()["weeks"][0]["releases"]
        self.assertEqual([r["id"] for r in w50], [r_new["id"], r_old["id"], r_missing["id"]])
        # Track order inside newest release remains natural 1, 2
        self.assertEqual([t["track_num"] for t in w50[0]["tracks"]], [1, 2])

        # UI rendering check in Card and List views (release_date display, '—' fallback, and 32x32 expand button)
        session = DeckHarnessSession(client)
        try:
            session.act("click_filter", filter="all")
            st_card = session.state
            self.assertEqual([c["id"] for c in st_card["cards"]], [r_new["id"], r_old["id"], r_missing["id"]])
            self.assertEqual(st_card["cards"][0].get("releaseDateText"), "2026-12-14")
            self.assertEqual(st_card["cards"][1].get("releaseDateText"), "2026-12-01")
            self.assertEqual(st_card["cards"][2].get("releaseDateText"), "—")

            session.act("click_view_list")
            st_list = session.state
            self.assertEqual([r["id"] for r in st_list["listReleases"]], [r_new["id"], r_old["id"], r_missing["id"]])
            self.assertEqual(st_list["listReleases"][0].get("releaseDateText"), "2026-12-14")
            self.assertEqual(st_list["listReleases"][2].get("releaseDateText"), "—")
            self.assertIn("w-8", st_list["listReleases"][0].get("expandBtnClasses", ""))
            self.assertIn("h-8", st_list["listReleases"][0].get("expandBtnClasses", ""))
        finally:
            session.close()

    def test_backfill_release_dates_stream_updates_missing_and_pauses_on_429(self):
        from app.database import get_db_connection
        from app.main import app
        from app.services.scraper_service import BandcampRateLimitError

        with get_db_connection() as conn:
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, is_starred, tracks_json, first_synced_at, updated_at)
                   VALUES (?, ?, ?, '2026-W49', 1, ?, '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');""",
                (
                    "https://one.bandcamp.com/album/one",
                    "Album One",
                    "Artist One",
                    json.dumps([{"track_num": 1, "title": "Starred Cut", "duration": 180, "stream_url": "https://s/1.mp3", "is_starred": True, "bpm": 130.0, "bpm_locked": True}]),
                ),
            )
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, first_synced_at, updated_at)
                   VALUES ('https://dead.bandcamp.com/album/dead', 'Dead', 'Artist', '2026-W49', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');"""
            )
            conn.execute(
                """INSERT INTO releases (url, title, artist, iso_week, first_synced_at, updated_at)
                   VALUES ('https://ratelimited.bandcamp.com/album/rl', 'RL', 'Artist', '2026-W48', '2026-11-25T00:00:00Z', '2026-11-25T00:00:00Z');"""
            )
            conn.commit()

        async def fake_scrape(url, raise_on_rate_limit=False):
            if "one.bandcamp.com" in url:
                return {
                    "url": url,
                    "title": "Album One",
                    "artist": "Artist One",
                    "release_date": "2026-11-30",
                    "tracks_json": json.dumps([{"track_num": 1, "title": "Starred Cut", "duration": 180, "stream_url": "https://s/1-new.mp3"}]),
                }
            if "dead.bandcamp.com" in url:
                return None
            raise BandcampRateLimitError("HTTP 429")

        client = TestClient(app)
        with patch("app.routers.api.BACKFILL_DATE_JITTER_RANGE", (0.0, 0.0)), \
             patch("app.routers.api.scrape_bandcamp_metadata", side_effect=fake_scrape):
            resp = client.get("/api/releases/backfill-dates/stream")
            self.assertEqual(resp.status_code, 200)
            frames = [
                json.loads(line[5:].strip())
                for line in resp.text.splitlines()
                if line.startswith("data:")
            ]
            final = frames[-1]
            self.assertEqual(final["status"], "rate_limited")
            self.assertEqual(final["updated"], 1)
            self.assertEqual(final["skipped"], 1)

        session = DeckHarnessSession(client)
        try:
            with patch("app.routers.api.BACKFILL_DATE_JITTER_RANGE", (0.0, 0.0)), \
                 patch("app.routers.api.scrape_bandcamp_metadata", new=AsyncMock(return_value={"url": "https://dead.bandcamp.com/album/dead", "release_date": "2026-11-29", "tracks_json": "[]"})):
                session.act("open_settings")
                session.act("click_backfill_release_dates")
                self.assertIn("完成", session.state.get("backfillDatesFeedbackText", ""))
                self.assertTrue(session.state.get("backfillDatesProgressVisible"))
                self.assertEqual(session.state.get("backfillDatesProgressWidth"), "100%")
        finally:
            session.close()

        with get_db_connection() as conn:
            r1 = conn.execute("SELECT release_date, is_starred, tracks_json FROM releases WHERE url = 'https://one.bandcamp.com/album/one';").fetchone()
            self.assertEqual(r1["release_date"], "2026-11-30")
            self.assertEqual(r1["is_starred"], 1)
            t0 = json.loads(r1["tracks_json"])[0]
            self.assertTrue(t0["is_starred"])
            self.assertTrue(t0["bpm_locked"])
            self.assertEqual(t0["bpm"], 130.0)


if __name__ == "__main__":
    unittest.main()
