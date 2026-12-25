import unittest
import tempfile
import sqlite3
from pathlib import Path
from unittest.mock import patch

class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp_dir.name)
        self.db_path = self.data_dir / "test_bandcamp.db"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_get_db_connection_enables_wal_mode(self):
        with patch("app.database.DB_PATH", self.db_path):
            from app.database import get_db_connection
            conn = get_db_connection()
            try:
                cur = conn.cursor()
                mode = cur.execute("PRAGMA journal_mode;").fetchone()[0]
                self.assertEqual(mode.lower(), "wal")
            finally:
                conn.close()

    def test_backup_and_reset_uses_native_backup(self):
        with patch("app.database.DB_PATH", self.db_path), patch("app.database.DATA_DIR", self.data_dir):
            from app.database import init_db, get_db_connection, backup_and_reset_database
            init_db()
            with get_db_connection() as conn:
                conn.execute(
                    """INSERT INTO releases (url, title, artist, iso_week, first_synced_at, updated_at)
                       VALUES ('https://test.bandcamp.com/album/test', 'Test Title', 'Test Artist', '2026-W36', '2026-09-03', '2026-09-03');"""
                )
                conn.commit()

            backup_name = backup_and_reset_database()
            backup_file = self.data_dir / backup_name
            self.assertTrue(backup_file.exists())

            # Verify backup has the data
            with sqlite3.connect(backup_file) as b_conn:
                count = b_conn.execute("SELECT COUNT(*) FROM releases;").fetchone()[0]
                self.assertEqual(count, 1)

            # Verify main DB was reset
            with get_db_connection() as conn:
                count = conn.execute("SELECT COUNT(*) FROM releases;").fetchone()[0]
                self.assertEqual(count, 0)

    def test_get_db_connection_closes_handle_on_context_exit(self):
        with patch("app.database.DB_PATH", self.db_path):
            from app.database import get_db_connection
            with get_db_connection() as conn:
                self.assertEqual(conn.execute("SELECT 1;").fetchone()[0], 1)
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1;")
            # File handle must be released immediately on Windows without waiting for GC
            self.db_path.unlink()
            self.assertFalse(self.db_path.exists())

    def test_init_db_migrates_legacy_tables_to_match_fresh_schema_columns(self):
        """Contract guard: every column created on a fresh DB for core tables must be backfilled by init_db() from minimal legacy schemas."""
        fresh_db = self.data_dir / "fresh_schema.db"
        legacy_db = self.data_dir / "legacy_schema.db"

        with patch("app.database.DB_PATH", fresh_db):
            from app.database import init_db
            init_db()

        conn = sqlite3.connect(fresh_db)
        try:
            fresh_cols = {
                tbl: {r[1] for r in conn.execute(f"PRAGMA table_info({tbl});").fetchall()}
                for tbl in ("releases", "playlists", "sync_watermark")
            }
        finally:
            conn.close()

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
                    iso_week TEXT NOT NULL,
                    is_listened INTEGER DEFAULT 0,
                    first_synced_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE playlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    name_normalized TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE sync_watermark (
                    id INTEGER PRIMARY KEY
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

        with patch("app.database.DB_PATH", legacy_db):
            from app.database import init_db
            init_db()
            init_db()

        conn = sqlite3.connect(legacy_db)
        try:
            for tbl, expected in fresh_cols.items():
                actual = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl});").fetchall()}
                missing = expected - actual
                self.assertEqual(missing, set(), f"init_db() failed to migrate missing columns on '{tbl}': {sorted(missing)}")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
