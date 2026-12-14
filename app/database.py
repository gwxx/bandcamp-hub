import json
import re
import sqlite3
import shutil
import urllib.parse
from datetime import datetime, timezone
from app.config import DB_PATH, DATA_DIR, logger

ALLOWED_RELEASE_SOURCES = ("Mail", "Bandcamp Feed")


def compute_iso_week_utc(epoch_timestamp: float) -> str:
    dt_utc = datetime.fromtimestamp(epoch_timestamp, tz=timezone.utc)
    iso_year, iso_week, _ = dt_utc.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def normalize_release_source(source: str | None) -> str:
    return "Bandcamp Feed" if source == "Bandcamp Feed" else "Mail"


def is_bandcamp_release_candidate_url(clean_url: str, allow_email_redirect: bool = False) -> bool:
    if not clean_url:
        return False
    if allow_email_redirect and "email_redirect" in clean_url:
        return True
    parsed = urllib.parse.urlsplit(clean_url)
    path_lower = (parsed.path or "").lower()
    if "/album/" not in path_lower and "/track/" not in path_lower:
        return False
    first_seg = "/" + path_lower.lstrip("/").split("/", 1)[0]
    if first_seg in ("/merch", "/community", "/feed", "/subscribe"):
        return False
    return True


def canonicalize_bandcamp_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    curr = raw_url.strip()
    for _ in range(2):
        if "%" in curr:
            curr = urllib.parse.unquote(curr)

    m = re.search(r"(?:url|q|dest|target|redirect)=((?:https?%3A%2F%2F|https?://)[^&\s]+)", raw_url, re.IGNORECASE)
    if m:
        target = m.group(1)
        for _ in range(2):
            if "%" in target:
                target = urllib.parse.unquote(target)
        curr = target.strip()

    if "email_redirect" in curr and not ("/album/" in curr or "/track/" in curr):
        return curr

    base = curr.split("#", 1)[0].split("?", 1)[0].strip()
    parsed = urllib.parse.urlsplit(base)
    if parsed.netloc:
        host = parsed.netloc.lower()
        clean_path = parsed.path.rstrip("/")
        return f"https://{host}{clean_path}"
    return base.rstrip("/")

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
            source TEXT NOT NULL DEFAULT 'Mail',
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
            "is_starred": "INTEGER DEFAULT 0",
            "source": "TEXT NOT NULL DEFAULT 'Mail'",
        }
        for col, col_def in required_cols.items():
            if col not in columns:
                conn.execute(f"ALTER TABLE releases ADD COLUMN {col} {col_def};")
                logger.info(f"自動補齊資料庫欄位: {col}")
        conn.commit()
        migrate_legacy_release_stars(conn)
    logger.info("資料庫結構初始化與平滑檢查完成。")


def find_existing_release(conn, clean_url: str, entity_type: str = "", entity_id: str = ""):
    existing = None
    if clean_url:
        existing = conn.execute(
            "SELECT * FROM releases WHERE url = ?;",
            (clean_url,),
        ).fetchone()
    if existing is None and entity_type and entity_id:
        existing = conn.execute(
            "SELECT * FROM releases WHERE entity_type = ? AND entity_id = ? ORDER BY id ASC LIMIT 1;",
            (entity_type, entity_id),
        ).fetchone()
    return existing


def upsert_release_preserving_state(
    conn,
    meta: dict,
    incoming_source: str,
    iso_week: str,
    now_iso: str,
) -> dict:
    norm_source = normalize_release_source(incoming_source)
    clean_url = canonicalize_bandcamp_url(meta.get("url") or "")
    entity_type = (meta.get("entity_type") or ("album" if "/album/" in clean_url else "track")).strip()
    entity_id = str(meta.get("entity_id") or "").strip()
    fresh_tracks_json = meta.get("tracks_json") or "[]"

    existing = find_existing_release(conn, clean_url, entity_type=entity_type, entity_id=entity_id)

    if existing is not None:
        prev_source = normalize_release_source(existing["source"] if "source" in existing.keys() else "Mail")
        merged_source = (
            "Bandcamp Feed"
            if (prev_source == "Bandcamp Feed" or norm_source == "Bandcamp Feed")
            else "Mail"
        )
        try:
            fresh_parsed = json.loads(fresh_tracks_json or "[]")
            if not isinstance(fresh_parsed, list):
                fresh_parsed = []
        except Exception:
            fresh_parsed = []

        if fresh_parsed:
            _, merged_tracks_json, derived_starred = merge_tracks_json_preserving_metadata(
                existing["tracks_json"],
                fresh_tracks_json,
            )
        else:
            # Guard against transient fallback/degraded scrapes wiping existing tracks, stars, and locked analysis
            try:
                existing_parsed = json.loads(existing["tracks_json"] or "[]")
                if not isinstance(existing_parsed, list):
                    existing_parsed = []
            except Exception:
                existing_parsed = []
            merged_tracks_json = existing["tracks_json"] or "[]"
            derived_starred = 1 if compute_starred_track_count(existing_parsed) > 0 else int(existing["is_starred"] or 0)

        next_url = existing["url"]
        if clean_url and clean_url != existing["url"]:
            url_conflict = conn.execute(
                "SELECT id FROM releases WHERE url = ? AND id != ?;",
                (clean_url, existing["id"]),
            ).fetchone()
            if not url_conflict:
                next_url = clean_url

        is_fallback = (
            meta.get("title") == "Bandcamp Release"
            and meta.get("artist") == "Various Artists"
            and not meta.get("stream_url")
        )
        next_title = existing["title"] if (is_fallback and existing["title"]) else (meta.get("title") or existing["title"])
        next_artist = existing["artist"] if (is_fallback and existing["artist"]) else (meta.get("artist") or existing["artist"])
        next_cover = meta.get("cover_image_url") or existing["cover_image_url"] or ""
        next_stream = meta.get("stream_url") or existing["stream_url"] or ""
        next_entity_id = entity_id or (existing["entity_id"] or "")

        conn.execute(
            """
            UPDATE releases
               SET url = ?,
                   title = ?,
                   artist = ?,
                   cover_image_url = ?,
                   entity_type = ?,
                   entity_id = ?,
                   stream_url = ?,
                   tracks_json = ?,
                   is_starred = ?,
                   source = ?,
                   updated_at = ?
             WHERE id = ?;
            """,
            (
                next_url,
                next_title,
                next_artist,
                next_cover,
                entity_type,
                next_entity_id,
                next_stream,
                merged_tracks_json,
                derived_starred,
                merged_source,
                now_iso,
                existing["id"],
            ),
        )
        return {"id": existing["id"], "created": False, "source": merged_source}

    try:
        parsed_tracks = json.loads(fresh_tracks_json)
        if not isinstance(parsed_tracks, list):
            parsed_tracks = []
    except Exception:
        parsed_tracks = []
    normalized_tracks_json = json.dumps(parsed_tracks, ensure_ascii=False)
    derived_starred = 1 if compute_starred_track_count(parsed_tracks) > 0 else 0

    cur = conn.execute(
        """
        INSERT INTO releases (
            url, title, artist, cover_image_url, entity_type, entity_id,
            stream_url, tracks_json, is_starred, source, iso_week, first_synced_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            clean_url,
            meta.get("title") or "Unknown Title",
            meta.get("artist") or "Unknown Artist",
            meta.get("cover_image_url") or "",
            entity_type,
            entity_id,
            meta.get("stream_url") or "",
            normalized_tracks_json,
            derived_starred,
            norm_source,
            iso_week,
            now_iso,
            now_iso,
        ),
    )
    return {"id": cur.lastrowid, "created": True, "source": norm_source}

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
