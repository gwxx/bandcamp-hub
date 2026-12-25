import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
UPGRADE_GUIDE_PATH = REPO_ROOT / "docs" / "UPGRADE.md"
README_PATH = REPO_ROOT / "README.md"
IMAGE_LINK_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class TestUpgradeGuideContract(unittest.TestCase):
    """Contract regression tests for the standalone upgrade guide, visual assets, and README entry links."""

    longMessage = False
    _upgrade_text = None
    _readme_text = None

    @classmethod
    def setUpClass(cls):
        if not UPGRADE_GUIDE_PATH.exists():
            raise AssertionError(f"Missing upgrade guide: {UPGRADE_GUIDE_PATH}")
        cls._upgrade_text = UPGRADE_GUIDE_PATH.read_text(encoding="utf-8")
        cls._readme_text = README_PATH.read_text(encoding="utf-8")

    def test_upgrade_guide_covers_dual_os_side_by_side_workflow_and_git_appendix(self):
        text = self._upgrade_text
        required_tokens = (
            # Upfront answer & directory table
            "Download ZIP",
            "Releases",
            "data/",
            ".auth/",
            ".venv/",
            "並存遷移法",
            # Stop old server before copy (WAL flush)
            "SQLite WAL",
            "Ctrl + C",
            # Dual-OS copy & launch steps
            "Windows",
            "macOS",
            "⌘ Command + ⇧ Shift + .",
            "cp -R",
            "start_hub.bat",
            "chmod +x start_hub.command",
            "start_hub.command",
            # Post-upgrade verification checkpoints
            "⊞ 專輯",
            "☰ 清單",
            "ISO WEEKS",
            "中斷連結",
            # Upgrade FAQs (ADR 0005, 7-day OAuth, first-launch wait, rollback)
            "ADR 0005",
            "7 天",
            "1～2 分鐘",
            "回復到舊版",
            # Git pull appendix
            "git pull origin main",
        )
        for token in required_tokens:
            self.assertIn(token, text, f"Missing required upgrade guide content: {token!r}")

    def test_upgrade_guide_image_assets_exist_and_are_valid_pngs(self):
        links = IMAGE_LINK_RE.findall(self._upgrade_text)
        self.assertEqual(len(links), 7, f"Expected 7 embedded visuals (6 upgrade steps + 1 mobile preview), found {len(links)}: {links}")

        for rel_path in links:
            asset_path = (UPGRADE_GUIDE_PATH.parent / rel_path).resolve()
            self.assertTrue(asset_path.is_file(), f"Embedded image does not exist: {rel_path}")
            raw = asset_path.read_bytes()
            self.assertGreater(len(raw), 1024, f"Embedded image is unexpectedly small: {rel_path}")
            self.assertTrue(raw.startswith(PNG_MAGIC), f"Embedded image is not a valid PNG: {rel_path}")

    def test_upgrade_guide_glossary_and_active_adr_discipline(self):
        text = self._upgrade_text
        self.assertIn("Studio Edition v3.3.0", text)
        self.assertIn("ADR 0005", text)
        self.assertIn("ADR 0006", text)
        self.assertIn("ADR 0008", text)
        self.assertIn("ADR 0009", text)
        self.assertIn("播放清單", text)
        for forbidden in (
            "ADR 0004",
            "ADR-0004",
            "ADR 0007",
            "ADR-0007",
            "Studio Pro",
            "專輯名稱",
            "多軌專輯",
            "歌曲",
            "立即同步",
        ):
            self.assertNotIn(forbidden, text, f"Retired or barred term {forbidden!r} found in docs/UPGRADE.md")

    def test_readme_links_to_upgrade_guide_from_toc_and_faqs(self):
        readme = self._readme_text
        self.assertIn("(docs/UPGRADE.md)", readme)

        toc_end = readme.find("## 1.")
        self.assertNotEqual(toc_end, -1, "Missing Chapter 1 heading in README.md")
        toc_section = readme[:toc_end]
        q10_start = readme.find("### Q10：")
        q11_start = readme.find("### Q11：")
        q14_start = readme.find("### Q14：")
        q15_start = readme.find("### Q15：")

        self.assertNotEqual(q10_start, -1, "Missing FAQ Q10 in README.md")
        self.assertNotEqual(q11_start, -1, "Missing FAQ Q11 in README.md")
        self.assertNotEqual(q14_start, -1, "Missing FAQ Q14 in README.md")

        q14_section = readme[q14_start:q15_start] if q15_start != -1 else readme[q14_start:]
        self.assertIn("docs/UPGRADE.md", toc_section, "README TOC must link to docs/UPGRADE.md")
        self.assertIn("docs/UPGRADE.md", readme[q10_start:q11_start], "README FAQ Q10 must link to docs/UPGRADE.md")
        self.assertIn("docs/UPGRADE.md", q14_section, "README FAQ Q14 must link to docs/UPGRADE.md")


if __name__ == "__main__":
    unittest.main()
