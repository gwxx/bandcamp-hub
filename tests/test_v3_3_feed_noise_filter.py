import gc
import io
import json
import logging
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from tests.test_bandcamp_feed_integration import (
    _InMemoryKeyringBackend,
    _make_mock_async_http_client,
)


def _parse_sse_events(sse_text: str) -> list[dict]:
    return [
        json.loads(line[5:].strip())
        for line in sse_text.splitlines()
        if line.startswith("data:")
    ]


class TestV33FeedNoiseFilter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_v33_feed.db"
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
        save_bandcamp_session("7%09SECRET_V33_IDENTITY_TOKEN", "82985", "synth_listener")

    def tearDown(self):
        for p in reversed(self.patchers):
            p.stop()
        gc.collect()
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def _run_feed_sync(self, pages_by_call: list[dict], scrape_handler, raw_resp_handler=None):
        from app.main import app

        client = TestClient(app)
        call_idx = 0

        async def _post(url, client_kw, req_kw):
            nonlocal call_idx
            idx = call_idx
            call_idx += 1
            if raw_resp_handler is not None:
                return raw_resp_handler(idx)
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            payload = pages_by_call[min(idx, len(pages_by_call) - 1)]
            resp.json.return_value = payload
            resp.text = json.dumps(payload)
            return resp

        async def _noop_sleep(_delay):
            return None

        with patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=_make_mock_async_http_client(post_handler=_post)), \
             patch("app.services.bandcamp_feed_service.asyncio.sleep", side_effect=_noop_sleep), \
             patch("app.services.bandcamp_feed_service.scrape_bandcamp_metadata", side_effect=scrape_handler):
            resp = client.get("/api/sync/stream?source=feed")
            self.assertEqual(resp.status_code, 200)
            return client, _parse_sse_events(resp.text), call_idx

    def test_fx01_to_fx15_four_gate_whitelist_noise_defense_and_anti_false_positive(self):
        from app.config import logger

        now_ts = int(datetime.now(timezone.utc).timestamp()) - 3600
        entries = [
            # FX-01: Valid nr new album on *.bandcamp.com (also includes feed-owner fan_id which must NOT reject nr)
            {
                "story_type": "nr",
                "story_date": now_ts,
                "fan_id": 82985,
                "band_id": 1001,
                "band_name": "Northern Label",
                "item_title": "Deep Horizon EP",
                "item_url": "https://northern.bandcamp.com/album/deep-horizon-ep?from=feed",
                "tralbum_type": "a",
                "tralbum_id": 10001,
            },
            # FX-02: Valid np single on custom independent domain
            {
                "story_type": "np",
                "story_date": now_ts - 60,
                "band_id": 1002,
                "band_name": "Indie Producer",
                "item_title": "Pulse Single",
                "item_url": "https://music.label.example/track/pulse-single",
                "tralbum_type": "t",
                "tralbum_id": 10002,
            },
            # FX-03: Valid artist/label announcement with valid release URL (including Degraded Release without stream)
            {
                "story_type": "post",
                "story_date": now_ts - 120,
                "band_id": 1003,
                "band_name": "Vinyl House",
                "body": "<p>New vinyl-only edition out now: https://vinylhouse.bandcamp.com/album/vinyl-pre-order</p>",
            },
            # FX-04: Fan purchase (p)
            {
                "story_type": "p",
                "story_date": now_ts - 180,
                "fan_id": 77701,
                "item_url": "https://old.bandcamp.com/album/fx04-fan-purchase",
                "tralbum_type": "a",
                "tralbum_id": 20004,
            },
            # FX-05: Fan pick / recommendation (fp)
            {
                "story_type": "fp",
                "story_date": now_ts - 240,
                "fan_id": 77702,
                "item_url": "https://old.bandcamp.com/track/fx05-fan-pick",
                "tralbum_type": "t",
                "tralbum_id": 20005,
            },
            # FX-06: Co-purchase ("also purchased") with today's story timestamp
            {
                "story_type": "nr",
                "story_date": now_ts - 300,
                "action_text": "synth_fan_99 also purchased Old Classic EP",
                "item_url": "https://old.bandcamp.com/album/fx06-also-purchased",
                "tralbum_type": "a",
                "tralbum_id": 20006,
            },
            # FX-07: Co-purchase HTML variant ("also bought" / "bought a track")
            {
                "story_type": "post",
                "story_date": now_ts - 360,
                "band_name": "Some Label",
                "rendered_html": '<div class="story-header">user_y also bought a track</div><a href="https://old.bandcamp.com/track/fx07-bought-track">listen</a>',
                "item_url": "https://old.bandcamp.com/track/fx07-bought-track",
            },
            # FX-08: Buyer short comment / supported by card (HTML in JSON)
            {
                "story_type": "post",
                "story_date": now_ts - 420,
                "band_name": "Archive Label",
                "rendered_html": '<div class="supported-by">supported by buyer_alpha: Amazing 2019 record!</div>',
                "item_url": "https://old.bandcamp.com/album/fx08-supported-by",
            },
            # FX-09: Self-purchase receipt
            {
                "story_type": "receipt",
                "story_date": now_ts - 480,
                "item_url": "https://old.bandcamp.com/album/fx09-self-receipt",
                "tralbum_type": "a",
                "tralbum_id": 20009,
            },
            # FX-10: Merch-only post
            {
                "story_type": "post",
                "story_date": now_ts - 540,
                "band_id": 1010,
                "band_name": "Merch Label",
                "body": "Limited tote bag: https://merchlabel.bandcamp.com/merch/tote-bag",
            },
            # FX-11: Text-only post
            {
                "story_type": "post",
                "story_date": now_ts - 600,
                "band_id": 1011,
                "band_name": "Touring Artist",
                "body": "See you all in Berlin this Friday night!",
            },
            # FX-12a: Unknown future story_type
            {
                "story_type": "zz_new_type",
                "story_date": now_ts - 660,
                "band_name": "Mystery",
                "item_url": "https://mystery.bandcamp.com/album/fx12-unknown",
            },
            # FX-12b: Empty/missing story_type (previously whitelisted -> must now Fail-Closed!)
            {
                "story_type": "",
                "story_date": now_ts - 680,
                "band_name": "NoType",
                "item_url": "https://notype.bandcamp.com/album/fx12-empty-type",
            },
            # FX-12c: Announcement missing artist/label publisher
            {
                "story_type": "post",
                "story_date": now_ts - 700,
                "body": "Check out https://nopub.bandcamp.com/album/fx12-missing-publisher",
            },
            # FX-13: Announcement shell wrapping inner fan card with supported by / fan actor
            {
                "story_type": "announcement",
                "story_date": now_ts - 720,
                "band_id": 1013,
                "band_name": "Wrapper Label",
                "story_text": '<div class="fan-card" data-actor="fan"><span>fan_z also bought this</span><span class="supported-by">supported by fan_z</span></div>',
                "item_url": "https://wrapper.bandcamp.com/album/fx13-wrapped-fan-card",
            },
            # FX-14: Pre-ordered / already-purchased valid new Release (R2)
            {
                "story_type": "nr",
                "story_date": now_ts - 780,
                "band_id": 1014,
                "band_name": "Preorder Artist",
                "item_title": "Early Supporter EP",
                "item_url": "https://preorder.bandcamp.com/album/early-supporter-ep",
                "tralbum_type": "a",
                "tralbum_id": 10014,
            },
            # FX-15: Title & track title contain "Bought" / "Also Bought" / "Purchased" (R3 anti-false-positive)
            {
                "story_type": "nr",
                "story_date": now_ts - 840,
                "band_id": 1015,
                "band_name": "Supported By",
                "item_title": "Things I Bought Last Night (Also Purchased)",
                "track_title": "Also Bought",
                "item_url": "https://wordplay.bandcamp.com/album/things-i-bought",
                "tralbum_type": "a",
                "tralbum_id": 10015,
            },
        ]

        scraped_urls = []

        async def _scrape(url, **kw):
            scraped_urls.append(url)
            if "vinyl-pre-order" in url:
                # Degraded Release (no stream_url) must still be ingested cleanly
                return {
                    "url": url,
                    "title": "Vinyl Pre-Order",
                    "artist": "Vinyl House",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "10003",
                    "stream_url": "",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Side A", "duration": 0, "stream_url": ""},
                    ]),
                }
            if "early-supporter-ep" in url:
                # Simulate scraped data carrying tralbum_collect_info.is_purchased = True
                return {
                    "url": url,
                    "title": "Early Supporter EP",
                    "artist": "Preorder Artist",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "10014",
                    "stream_url": "https://stream.mock/10014.mp3",
                    "tracks_json": json.dumps([
                        {"track_num": 1, "title": "Track 1", "duration": 210, "stream_url": "https://stream.mock/10014.mp3"},
                    ]),
                    "tralbum_collect_info": {"is_purchased": True},
                }
            return {
                "url": url,
                "title": "Things I Bought Last Night" if "things-i-bought" in url else "Valid Release",
                "artist": "Supported By" if "things-i-bought" in url else "Valid Artist",
                "cover_image_url": "",
                "entity_type": "track" if "/track/" in url else "album",
                "entity_id": str(len(scraped_urls) + 9000),
                "stream_url": f"https://stream.mock/{len(scraped_urls)}.mp3",
                "tracks_json": json.dumps([
                    {
                        "track_num": 1,
                        "title": "Also Bought" if "things-i-bought" in url else "Track 1",
                        "duration": 240,
                        "stream_url": f"https://stream.mock/{len(scraped_urls)}.mp3",
                    }
                ]),
            }

        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        logger.addHandler(handler)
        try:
            page_payload = {
                "stories": {
                    "entries": entries,
                    "oldest_story_date": now_ts - 840,
                    "more_available": False,
                }
            }
            client, events, _ = self._run_feed_sync([page_payload], _scrape)
        finally:
            logger.removeHandler(handler)

        expected_urls = {
            "https://northern.bandcamp.com/album/deep-horizon-ep",
            "https://music.label.example/track/pulse-single",
            "https://vinylhouse.bandcamp.com/album/vinyl-pre-order",
            "https://preorder.bandcamp.com/album/early-supporter-ep",
            "https://wordplay.bandcamp.com/album/things-i-bought",
        }
        self.assertEqual(set(scraped_urls), expected_urls)

        rels_resp = client.get("/api/releases?filter=all")
        all_rels = [r for w in rels_resp.json()["weeks"] for r in w["releases"]]
        self.assertEqual({r["url"] for r in all_rels}, expected_urls)
        self.assertTrue(all(r["source"] == "Bandcamp Feed" for r in all_rels))

        complete_evt = next(e for e in events if e["status"] == "complete")
        self.assertEqual(complete_evt["added"], 5)
        self.assertEqual(complete_evt["scanned"], len(entries))
        self.assertEqual(complete_evt["filtered_out"], len(entries) - 5)
        self.assertIn("zz_new_type", complete_evt.get("unknown_story_types") or {})
        self.assertEqual(complete_evt["unknown_story_types"]["zz_new_type"], 1)

        # R5: Zero credential/cookie/PII leakage in logs
        logs = log_stream.getvalue()
        self.assertNotIn("SECRET_V33_IDENTITY_TOKEN", logs)
        self.assertNotIn("synth_fan_99", logs)
        self.assertNotIn("buyer_alpha", logs)

    def test_fx16_all_noise_first_page_continues_to_second_page(self):
        now_ts = int(datetime.now(timezone.utc).timestamp()) - 1800
        page1_entries = [
            {
                "story_type": "p" if i % 3 == 0 else ("fp" if i % 3 == 1 else "nr"),
                "action_text": "someone also bought old album" if i % 3 == 2 else "",
                "story_date": now_ts - i * 60,
                "item_url": f"https://noise.bandcamp.com/album/noise-{i}",
                "tralbum_type": "a",
                "tralbum_id": 50000 + i,
            }
            for i in range(20)
        ]
        page2_entries = [
            {
                "story_type": "nr",
                "story_date": now_ts - 3600,
                "band_id": 2001,
                "band_name": "Page Two Label",
                "item_title": "Survivor On Page Two",
                "item_url": "https://pagetwo.bandcamp.com/album/survivor-on-page-two",
                "tralbum_type": "a",
                "tralbum_id": 60001,
            }
        ]
        pages = [
            {
                "stories": {
                    "entries": page1_entries,
                    "oldest_story_date": now_ts - 19 * 60,
                    "more_available": True,
                }
            },
            {
                "stories": {
                    "entries": page2_entries,
                    "oldest_story_date": now_ts - 3600,
                    "more_available": False,
                }
            },
        ]

        async def _scrape(url, **kw):
            return {
                "url": url,
                "title": "Survivor On Page Two",
                "artist": "Page Two Label",
                "cover_image_url": "",
                "entity_type": "album",
                "entity_id": "60001",
                "stream_url": "https://stream.mock/60001.mp3",
                "tracks_json": json.dumps([
                    {"track_num": 1, "title": "Track 1", "duration": 200, "stream_url": "https://stream.mock/60001.mp3"},
                ]),
            }

        client, events, calls = self._run_feed_sync(pages, _scrape)
        self.assertEqual(calls, 2, "All-noise Page 1 must NOT terminate pagination prematurely")
        complete_evt = next(e for e in events if e["status"] == "complete")
        self.assertEqual(complete_evt["added"], 1)
        self.assertEqual(complete_evt["scanned"], 21)
        self.assertEqual(complete_evt["filtered_out"], 20)

        rels = [r for w in client.get("/api/releases?filter=all").json()["weeks"] for r in w["releases"]]
        self.assertEqual(len(rels), 1)
        self.assertEqual(rels[0]["url"], "https://pagetwo.bandcamp.com/album/survivor-on-page-two")

    def test_fx17_excluded_copurchase_never_mutates_existing_mail_release_or_creates_iso_week(self):
        from app.database import get_db_connection, upsert_release_preserving_state

        with get_db_connection() as conn:
            upsert_release_preserving_state(
                conn,
                meta={
                    "url": "https://classic.bandcamp.com/album/mail-vault-ep",
                    "title": "Mail Vault EP",
                    "artist": "Classic Artist",
                    "cover_image_url": "",
                    "entity_type": "album",
                    "entity_id": "77777",
                    "release_date": "2024-05-01",
                    "stream_url": "https://stream.mock/77777.mp3",
                    "tracks_json": json.dumps([
                        {
                            "track_num": 1,
                            "title": "Vault Cut",
                            "duration": 280,
                            "stream_url": "https://stream.mock/77777.mp3",
                            "is_starred": True,
                            "bpm": 126.0,
                            "bpm_locked": True,
                            "key1": "8A",
                            "key_locked": True,
                        }
                    ]),
                },
                incoming_source="Mail",
                iso_week="2024-W18",
                now_iso="2024-05-02T00:00:00+00:00",
            )
            conn.execute("UPDATE releases SET is_listened = 1, is_starred = 1 WHERE entity_id = '77777';")
            conn.commit()

        now_ts = int(datetime.now(timezone.utc).timestamp()) - 300
        pages = [
            {
                "stories": {
                    "entries": [
                        {
                            "story_type": "p",
                            "story_date": now_ts,
                            "action_text": "buyer_x also purchased Mail Vault EP",
                            "item_url": "https://classic.bandcamp.com/album/mail-vault-ep",
                            "tralbum_type": "a",
                            "tralbum_id": 77777,
                        }
                    ],
                    "oldest_story_date": now_ts,
                    "more_available": False,
                }
            }
        ]
        scraped = []

        async def _scrape(url, **kw):
            scraped.append(url)
            return None

        client, events, _ = self._run_feed_sync(pages, _scrape)
        self.assertEqual(scraped, [])

        rels_payload = client.get("/api/releases?filter=all").json()
        self.assertEqual([w["week"] for w in rels_payload["weeks"]], ["2024-W18"])
        rel = rels_payload["weeks"][0]["releases"][0]
        self.assertEqual(rel["source"], "Mail")
        self.assertEqual(rel["iso_week"], "2024-W18")
        self.assertEqual(rel["release_date"], "2024-05-01")
        self.assertEqual(rel["is_listened"], 1)
        self.assertEqual(rel["is_starred"], 1)
        self.assertEqual(rel["tracks"][0]["bpm"], 126.0)
        self.assertTrue(rel["tracks"][0]["bpm_locked"])

    def test_fx18_gate0_http200_error_payload_and_login_redirect_abort_explicitly(self):
        # Case A: HTTP 200 {"error": true, "message": "..."} on page 1 -> explicit abort, NOT "同步完成" and no "作品"
        def _resp_error_json(_idx):
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            resp.json.return_value = {"error": True, "message": "Temporary feed error"}
            resp.text = '{"error": true, "message": "Temporary feed error"}'
            return resp

        async def _never_scrape(url, **kw):
            raise AssertionError("Scrape should not be called on Gate 0 error")

        _, events_a, _ = self._run_feed_sync([], _never_scrape, raw_resp_handler=_resp_error_json)
        complete_a = next(e for e in events_a if e["status"] == "complete")
        self.assertEqual(complete_a["added"], 0)
        self.assertTrue(len(complete_a.get("warnings") or []) > 0)
        self.assertNotIn("同步完成", complete_a["message"])
        self.assertNotIn("作品", complete_a["message"])
        self.assertIn("中止", complete_a["message"])

        # Case B: Login / CAPTCHA HTML redirect -> explicit bandcamp_auth_expired abort
        def _resp_login_html(_idx):
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {"content-type": "text/html"}
            resp.json.side_effect = ValueError("not json")
            resp.text = "<html><body>Please sign in to Bandcamp (g-recaptcha)</body></html>"
            return resp

        _, events_b, _ = self._run_feed_sync([], _never_scrape, raw_resp_handler=_resp_login_html)
        complete_b = next(e for e in events_b if e["status"] == "complete")
        self.assertIn("bandcamp_auth_expired", complete_b.get("warning_codes") or [])
        self.assertNotIn("同步完成", complete_b["message"])
        self.assertNotIn("作品", complete_b["message"])

        # Case C: Mid-run abort on page 2 preserves page 1 added count
        now_ts = int(datetime.now(timezone.utc).timestamp()) - 1200

        def _resp_mid_abort(idx):
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            if idx == 0:
                payload = {
                    "stories": {
                        "entries": [
                            {
                                "story_type": "nr",
                                "story_date": now_ts,
                                "band_id": 3001,
                                "band_name": "Before Abort",
                                "item_url": "https://before-abort.bandcamp.com/album/ep-1",
                                "tralbum_type": "a",
                                "tralbum_id": 30001,
                            }
                        ],
                        "oldest_story_date": now_ts,
                        "more_available": True,
                    }
                }
                resp.json.return_value = payload
                resp.text = json.dumps(payload)
            else:
                resp.json.return_value = {"error": True, "error_message": "session expired"}
                resp.text = '{"error": true, "error_message": "session expired"}'
            return resp

        async def _scrape_one(url, **kw):
            return {
                "url": url,
                "title": "Before Abort EP",
                "artist": "Before Abort",
                "cover_image_url": "",
                "entity_type": "album",
                "entity_id": "30001",
                "stream_url": "https://stream.mock/30001.mp3",
                "tracks_json": json.dumps([
                    {"track_num": 1, "title": "Cut 1", "duration": 180, "stream_url": "https://stream.mock/30001.mp3"},
                ]),
            }

        _, events_c, _ = self._run_feed_sync([], _scrape_one, raw_resp_handler=_resp_mid_abort)
        complete_c = next(e for e in events_c if e["status"] == "complete")
        self.assertEqual(complete_c["added"], 1)
        self.assertIn("bandcamp_auth_expired", complete_c.get("warning_codes") or [])
        self.assertNotIn("作品", complete_c["message"])

    def test_review_regressions_supported_by_grant_also_collected_and_non_error_page_cap(self):
        from app.services.bandcamp_feed_service import classify_feed_story

        # 1. Verified 'nr' artist release mentioning grant support in body must NOT be false-positived
        cand_ok, reason_ok = classify_feed_story({
            "story_type": "nr",
            "band_id": 5001,
            "band_name": "Grant Artist",
            "body": "Supported by Arts Council grant — new LP out now.",
            "item_url": "https://grantartist.bandcamp.com/album/new-lp",
            "tralbum_type": "a",
            "tralbum_id": 50001,
        })
        self.assertIsNotNone(cand_ok)
        self.assertIsNone(reason_ok)

        # 2. 'also collected' co-purchase phrasing MUST be filtered out in Gate 2
        cand_col, reason_col = classify_feed_story({
            "story_type": "post",
            "band_name": "Some Label",
            "story_action": "dj_beta also collected this record",
            "item_url": "https://old.bandcamp.com/album/co-collected",
        })
        self.assertIsNone(cand_col)
        self.assertEqual(reason_col, "gate2_noise_pattern")

        # 3. Clean 25-page scan hitting page cap with 0 new releases must NOT emit '同步中止'
        now_ts = int(datetime.now(timezone.utc).timestamp()) - 100
        pages = [
            {
                "stories": {
                    "entries": [
                        {
                            "story_type": "p",
                            "story_date": now_ts - p * 10,
                            "fan_id": 99000 + p,
                            "item_url": f"https://noise.bandcamp.com/album/p-{p}",
                        }
                    ],
                    "oldest_story_date": now_ts - p * 10,
                    "more_available": True,
                }
            }
            for p in range(25)
        ]

        async def _never_scrape(url, **kw):
            raise AssertionError(f"Should not scrape {url}")

        _, events_cap, _ = self._run_feed_sync(pages, _never_scrape)
        complete_cap = next(e for e in events_cap if e["status"] == "complete")
        self.assertIn("bandcamp_page_cap_reached", complete_cap.get("warning_codes") or [])
        self.assertNotIn("同步中止", complete_cap["message"])
        self.assertIn("已是最新狀態", complete_cap["message"])

        # 4. UI Harness: standalone Feed sync aborting on HTTP 429 with 0 touched displays '同步中止' on #sync-text & toast
        from app.main import app
        from tests.test_floating_deck_behavior import DeckHarnessSession

        async def _post_429(url, client_kw, req_kw):
            resp = MagicMock()
            resp.status_code = 429
            resp.headers = {"Retry-After": "15"}
            return resp

        with patch("app.routers.api.get_credentials", return_value=None), \
             patch("app.services.sync_pipeline.build_gmail_service", return_value=None), \
             patch("app.services.bandcamp_feed_service.httpx.AsyncClient", side_effect=_make_mock_async_http_client(post_handler=_post_429)):
            with DeckHarnessSession(TestClient(app), initial_storage={"bc_hub_auto_preload": "false"}) as s:
                s.act("click_sync")
                st_sync_abort = s.act("click_sync_submit")
                self.assertIn("同步中止", st_sync_abort["syncBtnText"])
                self.assertNotIn("已是最新", st_sync_abort["syncBtnText"])
                self.assertTrue(st_sync_abort["syncToastVisible"])
                self.assertTrue(st_sync_abort["syncToastText"].startswith("同步中止："))


if __name__ == "__main__":
    unittest.main()
