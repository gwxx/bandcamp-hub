import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from scripts import check_repo_hygiene, cleanup_404_shells, export_review_diff


class TestRepoHygieneAndMaintenance(unittest.TestCase):
    def test_worker_js_semantics_catches_dead_function(self):
        self.assertEqual(check_repo_hygiene.check_worker_js_semantics(), [])
        errs = check_repo_hygiene.check_worker_js_semantics(
            "function liveHelper() { return 1; }\nfunction deadWorkerFn() { return 2; }\nmodule.exports = { liveHelper };\n"
        )
        self.assertEqual(len(errs), 1)
        self.assertIn("deadWorkerFn", errs[0])

    def test_inline_script_semantics_catches_undeclared_assign_dead_vars_and_eager_iife(self):
        # Live index.html must pass with zero semantic hygiene errors
        self.assertEqual(check_repo_hygiene.check_inline_script_semantics(), [])

        synthetic_html = """
        <html><body>
        <button onclick="liveHandler()">Go</button>
        <script>
            let knownVar = 1;
            let writeOnlyStaleVar = null;
            let serializeChain = Promise.resolve();
            function escapeSample(s) {
                return String(s).replace(/"/g, '&quot;').replace(/'/g, '&#39;');
            }
            function liveHandler() {
                knownVar = 2;
                writeOnlyStaleVar = 99;
                deletedStaleVar = null;
                const eagerJob = (async () => escapeSample(`${knownVar}`))();
                serializeChain = serializeChain.then(() => eagerJob, () => eagerJob);
                return serializeChain;
            }
            function deadHelperFn() {
                return 42;
            }
            function intentionalCompatFn() { // @compat-alias
                return liveHandler();
            }
        </script>
        </body></html>
        """
        errs = check_repo_hygiene.check_inline_script_semantics(html_text=synthetic_html, harness_text="")
        joined = "\n".join(errs)
        self.assertIn("deletedStaleVar", joined)
        self.assertIn("deadHelperFn", joined)
        self.assertIn("writeOnlyStaleVar", joined)
        self.assertIn("eagerJob", joined)
        self.assertNotIn("knownVar", joined)
        self.assertNotIn("liveHandler", joined)
        self.assertNotIn("intentionalCompatFn", joined)

    def test_domain_glossary_copy_check_catches_banned_terms_and_passes_live_code(self):
        self.assertEqual(check_repo_hygiene.check_domain_glossary_copy(), [])

        errs = check_repo_hygiene.check_domain_glossary_copy([
            ("sample.html", "<div>搜尋藝人與作品</div>\n<!-- 作品註解不攔截 -->\n<div>共 3 首歌曲</div>\n"),
        ])
        joined = "\n".join(errs)
        self.assertIn("作品", joined)
        self.assertIn("歌曲", joined)
        self.assertEqual(len(errs), 2)

    def test_check_files_flags_stale_staged_spec_when_all_issues_resolved(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            scratch = root / ".scratch"
            feature = scratch / "demo-feature"
            issues = feature / "issues"
            issues.mkdir(parents=True)
            spec = feature / "spec.md"
            spec.write_text("# Demo\n\nStatus: ready-for-agent\n", encoding="utf-8")
            (issues / "01-task.md").write_text("# 01\n\n**Status:** resolved\n", encoding="utf-8")

            with patch.object(check_repo_hygiene, "REPO_ROOT", root), \
                 patch.object(check_repo_hygiene, "SCRATCH_ROOT", scratch):
                errs = check_repo_hygiene.check_files([spec], staged_only=True)
                self.assertEqual(len(errs), 1)
                self.assertIn("stale Status 'ready-for-agent'", errs[0])
                # Non-staged full scan does not break historical archives
                self.assertEqual(check_repo_hygiene.check_files([spec], staged_only=False), [])

    def test_deck_harness_session_supports_context_manager(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "ctx.db"
            with patch("app.database.DB_PATH", db_path), patch("app.routers.api.DB_PATH", db_path):
                from app.database import init_db
                from app.main import app
                from tests.test_floating_deck_behavior import DeckHarnessSession

                init_db()
                client = TestClient(app)
                with DeckHarnessSession(client) as session:
                    self.assertFalse(session._closed)
                    self.assertIn("cards", session.state)
                    # Unknown harness actions must fail loudly instead of silently returning stale state
                    with self.assertRaises(AssertionError) as ctx:
                        session.act("nonexistent_typo_action")
                    self.assertIn("Unknown harness action", str(ctx.exception))
                self.assertTrue(session._closed)

    def test_export_review_diff_writes_outside_scratch_and_refuses_scratch_target(self):
        repo_root = Path(__file__).resolve().parent.parent
        with self.assertRaises(ValueError):
            export_review_diff.export_review_diffs("HEAD~1", out_dir=repo_root / ".scratch" / "bad-target")

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            info = export_review_diff.export_review_diffs("HEAD~1", out_dir=out_dir)
            full_path = Path(info["review_diff_path"])
            prod_path = Path(info["review_prod_diff_path"])
            self.assertTrue(full_path.is_file())
            self.assertTrue(prod_path.is_file())
            self.assertGreater(info["full_lines"], 0)
            self.assertIn("diff --git", full_path.read_text(encoding="utf-8"))
            self.assertIn("tests/", export_review_diff.PROD_DIFF_PATHS)
            for root_launcher in ("run.py", "start_hub.bat", "start_hub.command"):
                self.assertIn(root_launcher, export_review_diff.PROD_DIFF_PATHS)

    def test_export_review_diff_working_tree_includes_untracked_and_root_launchers(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            out_dir = Path(td) / "out"
            repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            (repo / "run.py").write_text("print('v1')\n", encoding="utf-8")
            subprocess.run(["git", "add", "run.py"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

            (repo / "run.py").write_text("print('v2')\n", encoding="utf-8")
            (repo / "tests").mkdir()
            (repo / "tests" / "test_new.py").write_text("assert True\n", encoding="utf-8")
            (repo / "notes.tmp").write_text("scratch\n", encoding="utf-8")

            info = export_review_diff.export_review_diffs(
                "HEAD",
                out_dir=out_dir,
                repo_root=repo,
                working_tree=True,
            )
            full_text = Path(info["review_diff_path"]).read_text(encoding="utf-8")
            prod_text = Path(info["review_prod_diff_path"]).read_text(encoding="utf-8")

            self.assertTrue(info["working_tree"])
            self.assertIn("print('v2')", full_text)
            self.assertIn("NEW UNTRACKED FILE: tests/test_new.py", full_text)
            self.assertIn("NEW UNTRACKED FILE: notes.tmp", full_text)
            self.assertIn("print('v2')", prod_text)
            self.assertIn("NEW UNTRACKED FILE: tests/test_new.py", prod_text)
            self.assertNotIn("notes.tmp", prod_text)

    def test_cleanup_404_shells_dry_run_and_execute_skips_fk_referenced_rows(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "shells.db"
            with patch("app.database.DB_PATH", db_path):
                from app.database import init_db
                init_db()

            conn = sqlite3.connect(db_path)
            try:
                conn.execute(
                    """INSERT INTO releases (id, url, title, artist, iso_week, stream_url, tracks_json, first_synced_at, updated_at)
                       VALUES
                       (2125, 'https://mollonobass.bandcamp.com/album/seeds-of-tomorrow-part-2', 'Bandcamp Release', 'Bandcamp', '2026-W51', '', '[]', '2026-12-01', '2026-12-01'),
                       (2126, 'https://linked.bandcamp.com/album/kept', 'Bandcamp Release', 'Bandcamp', '2026-W51', '', '[]', '2026-12-01', '2026-12-01'),
                       (2127, 'https://valid.bandcamp.com/album/ok', 'Real Album', 'Artist', '2026-W51', 'https://s/1.mp3', '[]', '2026-12-01', '2026-12-01');"""
                )
                pl_id = conn.execute("SELECT id FROM playlists WHERE is_system = 1;").fetchone()[0]
                conn.execute(
                    """INSERT INTO playlist_tracks (playlist_id, release_id, track_index, track_entity_id, track_num, track_title, position, added_at)
                       VALUES (?, 2126, 0, '', 1, '', 0, '2026-12-01');""",
                    (pl_id,),
                )
                conn.commit()
            finally:
                conn.close()

            # Dry-run finds only unreferenced shell 2125 and deletes nothing
            dry = cleanup_404_shells.cleanup_404_shells(db_path, execute=False)
            self.assertEqual([r["id"] for r in dry], [2125])
            conn = sqlite3.connect(db_path)
            try:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM releases;").fetchone()[0], 3)
            finally:
                conn.close()

            # Execute deletes only 2125, leaving FK-referenced 2126 and valid 2127 intact
            deleted = cleanup_404_shells.cleanup_404_shells(db_path, execute=True)
            self.assertEqual([r["id"] for r in deleted], [2125])
            conn = sqlite3.connect(db_path)
            try:
                remaining = [r[0] for r in conn.execute("SELECT id FROM releases ORDER BY id;").fetchall()]
            finally:
                conn.close()
            self.assertEqual(remaining, [2126, 2127])


if __name__ == "__main__":
    unittest.main()
