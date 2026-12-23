import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import config, database
from app.main import app
from tests.test_floating_deck_behavior import DeckHarnessSession


class TestV33ExportIconAndReleaseListView(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_v33_ui_t02_t03.db"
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

    def _new_session(self, initial_storage=None):
        s = DeckHarnessSession(self.client, initial_storage=initial_storage)
        self.sessions.append(s)
        return s

    def _seed_releases(self):
        now = "2026-12-18T10:00:00+00:00"
        with database.get_db_connection() as conn:
            # Release 1: 4 tracks (3 playable, 1 unplayable named track), 1 starred
            conn.execute(
                """INSERT INTO releases (
                    id, url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (1, 'https://a.bandcamp.com/album/night-shift', 'Night Shift EP Very Long Release Title For Ellipsis Check', 'DJ Example', '', 'https://s/1.mp3', ?, '2026-W51', '2026-12-18', ?, ?, 0, 1, 'Bandcamp Feed');""",
                (
                    json.dumps([
                        {"track_num": 1, "title": "A1", "duration": 240, "stream_url": "https://s/1.mp3", "bpm": 128, "key1": "8A", "waveform": {"v": 2, "low": [100] * 16, "mid": [100] * 16, "high": [100] * 16}, "analysis_status": "complete", "is_starred": True},
                        {"track_num": 2, "title": "A2", "duration": 260, "stream_url": "https://s/2.mp3", "is_starred": False},
                        {"track_num": 3, "title": "B1", "duration": 250, "stream_url": "https://s/3.mp3", "is_starred": False},
                        {"track_num": 4, "title": "Vinyl Bonus", "duration": 0, "stream_url": "", "is_starred": False},
                    ]),
                    now,
                    now,
                ),
            )
            # Release 2: 3 named unplayable tracks (0 playable -> total track count = 3, progress = 無試聽)
            conn.execute(
                """INSERT INTO releases (
                    id, url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (2, 'https://b.bandcamp.com/album/vinyl-preorder', 'Limited Vinyl Pre-Order', 'Label Name', '', '', ?, '2026-W51', '2026-12-15', ?, ?, 0, 0, 'Mail');""",
                (
                    json.dumps([
                        {"track_num": 1, "title": "Wax 1", "duration": 0, "stream_url": ""},
                        {"track_num": 2, "title": "Wax 2", "duration": 0, "stream_url": ""},
                        {"track_num": 3, "title": "Wax 3", "duration": 0, "stream_url": ""},
                    ]),
                    now,
                    now,
                ),
            )
            # Release 3: Trackless Degraded Release (tracks = [], stream_url = '' -> track count = '—')
            conn.execute(
                """INSERT INTO releases (
                    id, url, title, artist, cover_image_url, stream_url, tracks_json,
                    iso_week, release_date, first_synced_at, updated_at, is_listened, is_starred, source
                ) VALUES (3, 'https://c.bandcamp.com/album/trackless-degraded', 'Trackless Degraded', 'Ghost Artist', '', '', '[]', '2026-W51', '2026-12-14', ?, ?, 0, 0, 'Bandcamp Feed');""",
                (now, now),
            )
            conn.commit()
        database.init_db()

    def test_ticket02_distinct_export_svg_icon_and_uncategorized_accessibility(self):
        self._seed_releases()
        s = self._new_session()
        st = s.act("click_filter", filter="starred")

        # Sidebar export button uses inline SVG + short text "匯出" (NO 📥 emoji) and accessible attributes
        sb = st["sidebarExportBtn"]
        self.assertIsNotNone(sb)
        self.assertTrue(sb["hasSvg"])
        self.assertFalse(sb["hasInboxEmoji"])
        self.assertIn("匯出", sb["text"])
        self.assertEqual(sb["title"], "匯出播放清單 CSV")
        self.assertEqual(sb["ariaLabel"], "匯出播放清單 CSV")

        # Mobile export button matches
        mb = st["mobileExportBtn"]
        self.assertIsNotNone(mb)
        self.assertTrue(mb["hasSvg"])
        self.assertFalse(mb["hasInboxEmoji"])
        self.assertIn("匯出", mb["text"])
        self.assertEqual(mb["title"], "匯出播放清單 CSV")
        self.assertEqual(mb["ariaLabel"], "匯出播放清單 CSV")

        # System Uncategorized Playlist retains 📥 with full accessibility title & aria-label
        uncat = next(p for p in st["sidebarPlaylistItems"] if p["isSystem"])
        self.assertTrue(uncat["hasInboxEmoji"])
        self.assertEqual(uncat["title"], "未分類（預設清單）")
        self.assertEqual(uncat["ariaLabel"], "未分類（預設清單）")

        # Export modal header and confirm button use inline SVG (no 📥 in heading) while checklist Uncategorized keeps 📥
        st_modal = s.act("click_sidebar_export_playlists")
        self.assertTrue(st_modal["exportModalOpen"])
        self.assertTrue(st_modal["exportModalHeading"]["hasSvg"])
        self.assertFalse(st_modal["exportModalHeading"]["hasInboxEmoji"])
        self.assertTrue(st_modal["exportModalConfirmHasSvg"])
        uncat_export_item = next(it for it in st_modal["exportModalItems"] if "未分類" in it["text"])
        self.assertIn("📥", uncat_export_item["text"])

    def test_ticket03_release_list_view_three_zone_grid_headers_counts_divider_and_isolation(self):
        self._seed_releases()
        s = self._new_session(initial_storage={"bc_hub_view_mode": "list"})
        st = s.state

        # Non-sticky column header exists beneath each ISO Week section
        self.assertEqual(len(st["listColumnHeaders"]), 1)
        col_hdr = st["listColumnHeaders"][0]
        self.assertNotIn("sticky", col_hdr["classes"])
        for label in ("發行日期", "來源", "曲數", "分析進度", "已聽", "原站"):
            self.assertIn(label, col_hdr["text"])

        by_id = {r["id"]: r for r in st["listReleases"]}
        # Release 1: 4 total tracks (3 playable + 1 unplayable), analysis completeness 1/3, Feed source, divider, Bandcamp logo
        self.assertEqual(by_id[1]["releaseDateText"], "2026-12-18")
        self.assertEqual(by_id[1]["sourceBadgeText"], "Feed")
        self.assertEqual(by_id[1]["trackCountText"], "4")
        self.assertIn("1/3", by_id[1]["completenessText"])
        self.assertTrue(by_id[1]["hasVerticalDivider"])
        self.assertTrue(by_id[1]["bandcampHasLogoSvg"])
        self.assertEqual(by_id[1]["bandcampHref"], "https://a.bandcamp.com/album/night-shift")
        self.assertIn("4 曲", by_id[1]["narrowMetaText"])

        # Release 2: 3 named unplayable tracks -> total track count = "3", progress = 無試聽 (with .list-degraded-badge)
        self.assertEqual(by_id[2]["trackCountText"], "3")
        self.assertTrue(by_id[2]["hasDegradedBadge"])
        self.assertIn("無試聽", by_id[2]["headerText"])

        # Release 3: trackless Degraded Release -> track count = "—"
        self.assertEqual(by_id[3]["trackCountText"], "—")
        self.assertTrue(by_id[3]["hasDegradedBadge"])

        # Clicking Listened button on collapsed Release 2 must NOT toggle expansion
        st_listen = s.act("click_card_listen", releaseId=2)
        self.assertFalse(any(r["id"] == 2 and r["isExpanded"] for r in st_listen["listReleases"]))

        # Expanding Release 1 and resizing window keeps mini waveform redraw active
        st_exp = s.act("click_list_header", releaseId=1)
        r1_exp = next(r for r in st_exp["listReleases"] if r["id"] == 1)
        self.assertTrue(r1_exp["isExpanded"])
        ops_before = r1_exp["tracks"][0]["miniWaveformDrawOps"]
        st_resized = s.act("resize_window", width=1100, height=800)
        r1_after = next(r for r in st_resized["listReleases"] if r["id"] == 1)
        self.assertGreaterEqual(r1_after["tracks"][0]["miniWaveformDrawOps"], ops_before)

        # Review regression: both @container (max-width: 559px) and @media (max-width: 767px) hide .release-list-meta-mid
        # so 592px–767px viewports never render both .release-list-meta-mid and .release-list-meta-narrow at once
        import re
        html_text = (Path(__file__).resolve().parent.parent / "app" / "templates" / "index.html").read_text(encoding="utf-8")
        c559 = re.search(r"@container\s+release-list\s*\(max-width:\s*559px\)\s*\{([\s\S]*?)\n\s*\}", html_text)
        m767 = re.search(r"@media\s*\(max-width:\s*767px\)\s*\{([\s\S]*?)\n\s*\}", html_text)
        self.assertIsNotNone(c559)
        self.assertIsNotNone(m767)
        self.assertIn(".release-list-meta-mid", c559.group(1))
        self.assertIn(".release-list-meta-mid", m767.group(1))


if __name__ == "__main__":
    unittest.main()
