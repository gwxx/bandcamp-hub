import csv
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

import app.database as database_mod
import app.routers.api as api_mod
from app.main import app


REPO_ROOT = Path(__file__).resolve().parent.parent
CHANGELOG_VERSION_HEADING_RE = re.compile(r"^(## \[v([^\]]+)\].*)$", re.MULTILINE)


def extract_help_modal_html(full_html: str) -> str:
    match = re.search(
        r'<div[^>]*id="help-modal"[^>]*>([\s\S]*?)<!--\s*JavaScript',
        full_html,
    )
    if not match:
        raise AssertionError("Could not locate #help-modal block in rendered index HTML")
    return match.group(0)


class _V3DocsContractTestCase(unittest.TestCase):
    """Shared read-only fixtures for v3.0.0 app/documentation contract tests."""

    longMessage = False
    _shared_client = None
    _shared_readme_text = None
    _shared_changelog_text = None

    @classmethod
    def setUpClass(cls):
        if _V3DocsContractTestCase._shared_client is None:
            _V3DocsContractTestCase._shared_client = TestClient(app)
        if _V3DocsContractTestCase._shared_readme_text is None:
            _V3DocsContractTestCase._shared_readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        if _V3DocsContractTestCase._shared_changelog_text is None:
            _V3DocsContractTestCase._shared_changelog_text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        cls.client = _V3DocsContractTestCase._shared_client
        cls.readme_text = _V3DocsContractTestCase._shared_readme_text
        cls.changelog_text = _V3DocsContractTestCase._shared_changelog_text


class TestAppVersionAndHelpModalContract(_V3DocsContractTestCase):
    """Ticket 01: App version metadata and rendered in-app #help-modal contract."""

    def test_openapi_metadata_declares_v3_3_0(self):
        resp = self.client.get("/openapi.json")
        self.assertEqual(resp.status_code, 200)
        info = resp.json().get("info", {})
        self.assertEqual(info.get("title"), "Bandcamp-Hub")
        self.assertEqual(info.get("version"), "3.3.0")

    def test_rendered_help_modal_documents_v3_shortcuts_and_visual_legends(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        modal_html = extract_help_modal_html(resp.text)

        # Core shortcut key labels (O / P / L / Enter / S removed in v3.2.0)
        for key_label in (
            "Space",
            "[ / ]",
            "← / →",
            "1 / 2 / 3",
            "↑ / ↓ / J / K",
            "M",
            ">T<",
            "Esc",
            ">?<",
        ):
            self.assertIn(key_label, modal_html, f"Missing shortcut {key_label} in #help-modal")
        for removed_label in (">Enter<", ">L<", ">S<", ">P<", ">O<"):
            self.assertNotIn(removed_label, modal_html, f"Removed shortcut {removed_label} still in #help-modal")

        # Synchronized v3.3.0 shortcut & legend descriptions (ADR-0009 left-click popover, no right-click hint)
        self.assertIn("自動跨發行", modal_html)
        self.assertIn("基準校正", modal_html)
        self.assertIn("Tap Tempo", modal_html)
        self.assertIn("Deck", modal_html)
        self.assertIn("單曲收藏", modal_html)
        self.assertIn("播放清單", modal_html)
        self.assertIn("左鍵 ＋/✓ 開啟清單浮動視窗", modal_html)
        self.assertNotIn("右鍵勾選自訂清單", modal_html)

        # Visual color legends (RGB waveform + single-button curation + 4-state completeness + release source)
        self.assertIn("低頻=紅 · 中頻=綠 · 高頻=青藍", modal_html)
        self.assertIn("綠=完整 · 琥珀=部分 · 灰=未分析 · 紅=失敗", modal_html)
        self.assertIn("青=Feed · 紫=Mail", modal_html)

        # Strict terminology guardrail: #help-modal must never introduce '專輯'; UI template must never use '歌曲'
        self.assertNotIn("專輯", modal_html)
        self.assertNotIn("歌曲", resp.text)

    def test_playlist_glossary_avoids_barred_synonyms_across_docs_and_tests(self):
        crate_re = re.compile(r"\bcrate\b", re.IGNORECASE)
        for rel_path in (
            "README.md",
            "docs/UPGRADE.md",
            "tests/test_starred_playlists_and_export.py",
        ):
            text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
            self.assertIsNone(
                crate_re.search(text),
                f"Barred Playlist synonym 'Crate' found in {rel_path} (see CONTEXT.md)",
            )


class TestPrimaryUserGuideContract(_V3DocsContractTestCase):
    """Ticket 02: Primary user guide (README.md) v3.0.0 Studio Edition contract."""

    def test_header_version_branding_and_glossary_cleanliness(self):
        first_line = self.readme_text.splitlines()[0]
        self.assertIn("Studio Edition v3.3.0", first_line)

        # Retired version/branding/ADR and barred glossary prose terms must not appear
        for forbidden in (
            "v2.1.0",
            "Studio Pro",
            "ADR 0004",
            "ADR-0004",
            "ADR 0007",
            "ADR-0007",
            "專輯名稱",
            "多軌專輯",
            "歌曲",
            "立即同步",
        ):
            self.assertNotIn(
                forbidden,
                self.readme_text,
                f"Stale or barred term {forbidden!r} found in README.md",
            )

        self.assertIn("ADR 0005", self.readme_text)
        self.assertIn("ADR 0006", self.readme_text)
        self.assertIn("ADR 0008", self.readme_text)
        self.assertIn("ADR 0009", self.readme_text)

        # Every embedded image link in README.md must resolve to a valid, non-empty PNG asset
        png_magic = b"\x89PNG\r\n\x1a\n"
        image_links = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", self.readme_text)
        self.assertEqual(
            len(image_links),
            8,
            f"Expected 8 walkthrough/guide screenshots in README.md (4 Feed + 4 Guide), found {len(image_links)}: {image_links}",
        )
        for rel_link in image_links:
            img_path = (REPO_ROOT / rel_link).resolve()
            self.assertTrue(img_path.is_file(), f"Missing embedded README screenshot: {rel_link}")
            raw = img_path.read_bytes()
            self.assertGreater(len(raw), 1024, f"Embedded README screenshot is unexpectedly small: {rel_link}")
            self.assertTrue(raw.startswith(png_magic), f"Embedded README screenshot is not a valid PNG: {rel_link}")

    def test_six_chapter_skeleton_and_preserved_oauth_anchor(self):
        for chapter_prefix in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6."):
            self.assertIn(chapter_prefix, self.readme_text)

        self.assertIn("start_hub.bat", self.readme_text)
        self.assertIn("start_hub.command", self.readme_text)
        self.assertIn("Google Auth 平台", self.readme_text)
        self.assertIn("#q2匯入憑證後點擊連結帳號出現錯誤-400redirect_uri_mismatch", self.readme_text)
        self.assertIn("### Q2：匯入憑證後點擊「連結帳號」，出現「錯誤 400：redirect_uri_mismatch」？", self.readme_text)

    def test_v3_features_shortcuts_csv_columns_and_faq_coverage(self):
        required_features = (
            "⊞ 專輯",
            "☰ 清單",
            "Floating Deck",
            "Mini Pill",
            "Compact Deck",
            "🔧 Deck 設定",
            "淺色 Deck",
            "樂理",
            "無試聽軌",
            "重算本曲",
            "重算整張",
            "低頻=紅",
            "中頻=綠",
            "高頻=青藍",
            "播放變速 (Tempo)",
            "基準校正 (Base BPM)",
            "Key Lock",
            "±20%",
            "±8%",
            "÷2",
            "×2",
            "🔓 解鎖 BPM",
            "Tap (T)",
            "Camelot",
            "次選",
            "採用次選",
            "Scroll-Spy",
            "載入更多歷史週別",
            "HTTP 429",
            "立即重試",
            "關閉預載",
            "30 秒",
            "未分類",
            "重新判斷 Key",
            "新增日期",
            "播放清單",
            "Copy as cURL",
            "FEED 個人動態連結",
            "Story Timestamp",
            "14 欄",
            "單一日曆區間選擇器",
            "全部展開",
            "全部收合",
            "### 4.10 手機版外出聆聽",
            "Mobile Companion",
            "ADR 0010",
        )
        for token in required_features:
            self.assertIn(token, self.readme_text, f"Missing v3.0.0 feature token {token!r} in README.md")
        # Settings export button was retired in favor of single export entry inside ⭐ view
        self.assertNotIn("雙入口匯出", self.readme_text)
        self.assertNotIn("📥 匯出 ⭐ 收藏 (CSV)", self.readme_text)

        # All live Starred Export CSV columns must be documented in exact output order
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = Path(tmpdir) / "docs_contract.db"
            with patch.object(database_mod, "DB_PATH", tmp_db), patch.object(api_mod, "DB_PATH", tmp_db):
                database_mod.init_db()
                csv_resp = self.client.get("/api/export/csv?filter=starred")
        self.assertEqual(csv_resp.status_code, 200)
        live_csv_header = next(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
        csv_sec_start = self.readme_text.find("### 4.9 ")
        csv_sec_end = self.readme_text.find("## 5.", csv_sec_start)
        self.assertNotEqual(csv_sec_start, -1, "Missing Section 4.9 in README.md")
        csv_section = self.readme_text[csv_sec_start:csv_sec_end]
        prev_pos = -1
        for col in live_csv_header:
            token = f"`{col}`"
            pos = csv_section.find(token)
            self.assertNotEqual(pos, -1, f"Missing live CSV column {col!r} in README.md Section 4.9")
            self.assertGreater(
                pos,
                prev_pos,
                f"README.md CSV column order diverges from /api/export/csv at {col!r} (expected {live_csv_header})",
            )
            prev_pos = pos

        # Keyboard shortcut section includes arrows and list-view Enter behavior
        self.assertIn("↑", self.readme_text)
        self.assertIn("↓", self.readme_text)
        self.assertIn("展開／收合", self.readme_text)

        # FAQ preserves Q1..Q14, Q15..Q17 Feed troubleshooting, and Q18..Q20 v3.3 curation/list FAQs in ascending order
        last_pos = -1
        for num in range(1, 21):
            marker = f"### Q{num}："
            pos = self.readme_text.find(marker)
            self.assertNotEqual(pos, -1, f"Missing FAQ heading {marker}")
            self.assertGreater(pos, last_pos, f"FAQ heading {marker} is out of order")
            last_pos = pos


class TestChangelogAndCrossSurfaceParityContract(_V3DocsContractTestCase):
    """Ticket 03: Changelog v3.0.0 consolidation and cross-surface version/branding parity."""

    def test_changelog_leads_with_v3_3_and_preserves_history(self):
        version_entries = CHANGELOG_VERSION_HEADING_RE.findall(self.changelog_text)
        self.assertGreaterEqual(len(version_entries), 7, "Expected v3.3.0, v3.2.0, v3.1.0, v3.0.0, v2.1.0, v2.0.0, and v1.0.0 entries")
        self.assertEqual(
            version_entries[0][0],
            "## [v3.3.0] - Studio Edition (目前最新版本) - 2026-12",
            "CHANGELOG.md must lead with v3.3.0 Studio Edition (2026-12)",
        )
        # Only the top v3.3.0 entry should carry the '(目前最新版本)' marker
        self.assertEqual(self.changelog_text.count("(目前最新版本)"), 1, "Only v3.3.0 should be marked latest")
        self.assertIn("## [v3.2.0] - Studio Edition - 2026-12", self.changelog_text)
        self.assertIn("## [v3.1.0] - Studio Edition - 2026-12", self.changelog_text)
        self.assertIn("## [v3.0.0] - Studio Edition - 2026-12", self.changelog_text)
        self.assertIn("## [v2.1.0] - Studio Pro Edition - 2026-09", self.changelog_text)
        self.assertIn("## [v2.0.0] - Studio Edition - 2026-08", self.changelog_text)
        self.assertIn("## [v1.0.0] - 初期原型版 - 2026-08", self.changelog_text)

        # v3.3.0 entry covers 4-gate Feed filter, export SVG, List View 3-zone grid, ADR 0009 Popover & Release batch, Deck polish
        v33_end = self.changelog_text.find("## [v3.2.0]")
        v33_section = self.changelog_text[:v33_end]
        for expected in (
            "四關卡",
            "ADR 0009",
            "Floating Popover",
            "PUT /api/releases/{release_id}/playlists",
            "Container Queries",
            "320px",
            "↻ --",
        ):
            self.assertIn(expected, v33_section, f"Missing {expected!r} in CHANGELOG v3.3.0 section")

        # v3.2.0 entry covers RGB waveform, ADR 0008, flat favorites, 14-column CSV, release_date, Key reanalyze
        v32_end = self.changelog_text.find("## [v3.1.0]")
        v32_section = self.changelog_text[v33_end:v32_end]
        for expected in (
            "RGB Waveform",
            "ADR 0008",
            "未分類",
            "新增日期",
            "14 欄",
            "Playlist",
            "重新判斷 Key",
            "release_date",
        ):
            self.assertIn(expected, v32_section, f"Missing {expected!r} in CHANGELOG v3.2.0 section")

        # v3.1.0 entry preserves dual-source Feed/Mail sync, ADR 0006, 13-column CSV & upgrade guide
        v31_end = self.changelog_text.find("## [v3.0.0]")
        v31_section = self.changelog_text[v32_end:v31_end]
        for expected in (
            "ADR 0006",
            "ADR 0007",
            "播放清單",
            "Story Timestamp",
            "🔄 同步 ▾",
            "Feed",
            "Mail",
            "13 欄",
            "Source",
            "docs/UPGRADE.md",
        ):
            self.assertIn(expected, v31_section, f"Missing {expected!r} in CHANGELOG v3.1.0 section")

        # v3.0.0 entry preserves core milestones & v2.1.0 upgrade migration note
        v3_end = self.changelog_text.find("## [v2.1.0]")
        v3_section = self.changelog_text[v31_end:v3_end]
        for expected in (
            "Floating Deck",
            "Mini Pill",
            "Studio RYB",
            "Dual Key",
            "⊞ 專輯",
            "☰ 清單",
            "Scroll-Spy",
            "ADR 0005",
            "HTTP 429",
            "v2.1.0",
            "遷移",
        ):
            self.assertIn(expected, v3_section, f"Missing {expected!r} in CHANGELOG v3.0.0 section")

        # Historical v2.0.0 ADR 0004 line must note supersession by ADR 0005 in v3.0.0
        v2_section = self.changelog_text[self.changelog_text.find("## [v2.0.0]") : self.changelog_text.find("## [v1.0.0]")]
        self.assertIn("ADR 0004", v2_section)
        self.assertIn("ADR 0005", v2_section)

    def test_cross_surface_version_and_edition_parity(self):
        openapi_version = self.client.get("/openapi.json").json()["info"]["version"]
        readme_h1 = self.readme_text.splitlines()[0]
        latest_changelog_heading, changelog_latest_version = CHANGELOG_VERSION_HEADING_RE.findall(
            self.changelog_text
        )[0]
        index_html = self.client.get("/").text

        self.assertEqual(
            openapi_version,
            changelog_latest_version,
            "OpenAPI version must match latest CHANGELOG version",
        )
        self.assertIn(f"v{openapi_version}", readme_h1, "README.md H1 must match OpenAPI version")
        self.assertIn("Studio Edition", readme_h1)
        self.assertIn("Studio Edition", index_html)
        self.assertIn("Studio Edition", latest_changelog_heading)


if __name__ == "__main__":
    unittest.main()
