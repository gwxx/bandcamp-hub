import json
import sqlite3
import shutil
from datetime import datetime
from app.config import DB_PATH, DATA_DIR, logger

PRESERVED_TRACK_FIELDS = (
    "bpm",
    "bpm_confidence",
    "bpm_locked",
    "key1",
    "key1_confidence",
    "key2",
    "key2_confidence",
    "key_locked",
    "waveform",
    "analysis_status",
    "analysis_error",
    "analyzed_at",
    "is_starred",
)


def compute_starred_track_count(tracks: list[dict] | None) -> int:
    return sum(1 for t in (tracks or []) if isinstance(t, dict) and bool(t.get("is_starred")))


def build_synthetic_single_track(
    title: str | None,
    stream_url: str,
    entity_id: str | None = "",
    is_starred: bool = False,
) -> dict:
    return {
        "track_num": 1,
        "title": title or "",
        "duration": 0,
        "stream_url": stream_url,
        "entity_id": entity_id or "",
        "is_starred": bool(is_starred),
    }


def merge_tracks_preserving_metadata(existing_tracks: list[dict], fresh_tracks: list[dict]) -> list[dict]:
    by_entity = {}
    by_num = {}
    by_title = {}
    for idx, t in enumerate(existing_tracks or []):
        if not isinstance(t, dict):
            continue
        eid = str(t.get("entity_id") or "").strip()
        if eid:
            by_entity[eid] = t
        tnum = t.get("track_num") or (idx + 1)
        by_num[tnum] = t
        title_key = str(t.get("title") or "").strip().lower()
        if title_key and title_key not in by_title:
            by_title[title_key] = t

    merged = []
    for idx, ft in enumerate(fresh_tracks or []):
        item = dict(ft)
        eid = str(item.get("entity_id") or "").strip()
        tnum = item.get("track_num") or (idx + 1)
        title_key = str(item.get("title") or "").strip().lower()
        prev = (
            (by_entity.get(eid) if eid else None)
            or by_num.get(tnum)
            or (by_title.get(title_key) if title_key else None)
        )
        if prev is None and idx < len(existing_tracks or []):
            prev = existing_tracks[idx]
        if isinstance(prev, dict):
            for field in PRESERVED_TRACK_FIELDS:
                if field == "is_starred":
                    if "is_starred" in prev and "is_starred" not in item:
                        item["is_starred"] = bool(prev["is_starred"])
                elif field in prev and prev[field] is not None and field not in item:
                    item[field] = prev[field]
        merged.append(item)
    return merged


def merge_tracks_json_preserving_metadata(
    existing_tracks_json: str | None,
    fresh_tracks_json: str | None,
) -> tuple[list[dict], str, int]:
    try:
        prev_tracks = json.loads(existing_tracks_json or "[]")
    except Exception:
        prev_tracks = []
    try:
        fresh_tracks = json.loads(fresh_tracks_json or "[]")
    except Exception:
        fresh_tracks = []
    merged_tracks = merge_tracks_preserving_metadata(prev_tracks, fresh_tracks)
    merged_json = json.dumps(merged_tracks, ensure_ascii=False)
    derived_starred = 1 if compute_starred_track_count(merged_tracks) > 0 else 0
    return merged_tracks, merged_json, derived_starred


def migrate_legacy_release_stars(conn):
    """Idempotently migrate legacy Release-level is_starred=1 rows to Track-level is_starred=True (ADR-0005)."""
    cur = conn.cursor()
    rows = cur.execute(
        "SELECT id, title, stream_url, entity_id, tracks_json FROM releases WHERE is_starred = 1;"
    ).fetchall()
    migrated_count = 0
    for r in rows:
        try:
            tracks = json.loads(r["tracks_json"] or "[]")
        except Exception:
            tracks = []
        if not isinstance(tracks, list):
            tracks = []

        if not tracks:
            if r["stream_url"]:
                tracks = [build_synthetic_single_track(r["title"], r["stream_url"], r["entity_id"], is_starred=True)]
                conn.execute(
                    "UPDATE releases SET tracks_json = ? WHERE id = ?;",
                    (json.dumps(tracks, ensure_ascii=False), r["id"]),
                )
                migrated_count += 1
            else:
                conn.execute("UPDATE releases SET is_starred = 0 WHERE id = ?;", (r["id"],))
                migrated_count += 1
            continue

        already_track_level = any(isinstance(t, dict) and "is_starred" in t for t in tracks)
        if not already_track_level:
            updated = [
                {**t, "is_starred": True} if isinstance(t, dict) else t
                for t in tracks
            ]
            conn.execute(
                "UPDATE releases SET tracks_json = ? WHERE id = ?;",
                (json.dumps(updated, ensure_ascii=False), r["id"]),
            )
            migrated_count += 1
    if migrated_count:
        conn.commit()
        logger.info(f"已完成 {migrated_count} 筆舊版收藏發行至單曲層級收藏之平滑遷移。")

class _ClosingConnection(sqlite3.Connection):
    """sqlite3 Connection that deterministically closes its file handle when leaving a `with` block."""

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            return super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0, factory=_ClosingConnection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn

def get_db():
    conn = get_db_connection()
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    with get_db_connection() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS releases (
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
        """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS sync_watermark (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_successful_sync TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)
        conn.commit()

        cur = conn.cursor()
        cur.execute("PRAGMA table_info(releases);")
        columns = [row[1] for row in cur.fetchall()]
        required_cols = {
            "entity_type": "TEXT DEFAULT 'album'",
            "entity_id": "TEXT",
            "stream_url": "TEXT",
            "tracks_json": "TEXT",
            "bpm": "REAL",
            "key": "TEXT",
            "is_starred": "INTEGER DEFAULT 0"
        }
        for col, col_def in required_cols.items():
            if col not in columns:
                conn.execute(f"ALTER TABLE releases ADD COLUMN {col} {col_def};")
                logger.info(f"自動補齊資料庫欄位: {col}")
        conn.commit()
        migrate_legacy_release_stars(conn)
    logger.info("資料庫結構初始化與平滑檢查完成。")

def backup_and_reset_database() -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = DATA_DIR / f"bandcamp_backup_{timestamp}.db"
    
    if DB_PATH.exists():
        with get_db_connection() as src_conn:
            with sqlite3.connect(backup_file, factory=_ClosingConnection) as dst_conn:
                src_conn.backup(dst_conn)
        logger.info(f"已建立資料庫自動備份快照：{backup_file.name}")
    
    with get_db_connection() as conn:
        conn.execute("DELETE FROM releases;")
        conn.execute("DELETE FROM sync_watermark;")
        conn.commit()
    
    logger.warning("資料庫已清空重設（保留 Gmail 驗證態）。")
    return backup_file.name
