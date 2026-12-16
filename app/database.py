import json
import sqlite3
from datetime import datetime
from app.config import DB_PATH, DATA_DIR, logger
from app.services.bandcamp_url_utils import (
    canonicalize_bandcamp_url,
    is_fallback_scrape_meta,
)

ALLOWED_RELEASE_SOURCES = ("Mail", "Bandcamp Feed")
MAX_PLAYLIST_NAME_LEN = 60


def normalize_playlist_name(raw_name: str | None) -> tuple[str, str]:
    cleaned = str(raw_name or "").strip()
    if not cleaned:
        raise ValueError("播放清單名稱不可為空白")
    if len(cleaned) > MAX_PLAYLIST_NAME_LEN:
        raise ValueError(f"播放清單名稱不可超過 {MAX_PLAYLIST_NAME_LEN} 字元")
    return cleaned, cleaned.casefold()


def normalize_release_source(source: str | None) -> str:
    return source if source in ALLOWED_RELEASE_SOURCES else "Mail"


def _parse_tracks_list(tracks_json: str | None) -> list[dict]:
    try:
        parsed = json.loads(tracks_json or "[]")
    except Exception:
        return []
    return parsed if isinstance(parsed, list) else []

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
    prev_tracks = _parse_tracks_list(existing_tracks_json)
    fresh_tracks = _parse_tracks_list(fresh_tracks_json)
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
        conn.execute("""
        CREATE TABLE IF NOT EXISTS playlists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            name_normalized TEXT UNIQUE NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS playlist_tracks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            playlist_id INTEGER NOT NULL,
            release_id INTEGER NOT NULL,
            track_index INTEGER NOT NULL,
            track_entity_id TEXT DEFAULT '',
            track_num INTEGER DEFAULT 0,
            track_title TEXT DEFAULT '',
            position INTEGER NOT NULL,
            added_at TEXT NOT NULL,
            FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
            FOREIGN KEY (release_id) REFERENCES releases(id) ON DELETE CASCADE,
            UNIQUE (playlist_id, release_id, track_index)
        );
        """)
        conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_playlist_tracks_playlist_pos
            ON playlist_tracks (playlist_id, position);
        """)
        conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_playlist_tracks_release_track
            ON playlist_tracks (release_id, track_index);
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


def compact_playlist_positions(conn, playlist_id: int) -> None:
    rows = conn.execute(
        "SELECT id, position FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC, id ASC;",
        (playlist_id,),
    ).fetchall()
    for next_pos, row in enumerate(rows):
        if int(row["position"]) != next_pos:
            conn.execute(
                "UPDATE playlist_tracks SET position = ? WHERE id = ?;",
                (next_pos, row["id"]),
            )


def remove_track_from_all_playlists(conn, release_id: int, track_index: int) -> list[int]:
    affected_rows = conn.execute(
        "SELECT DISTINCT playlist_id FROM playlist_tracks WHERE release_id = ? AND track_index = ? ORDER BY playlist_id ASC;",
        (release_id, track_index),
    ).fetchall()
    affected_ids = [int(r["playlist_id"]) for r in affected_rows]
    if not affected_ids:
        return []
    conn.execute(
        "DELETE FROM playlist_tracks WHERE release_id = ? AND track_index = ?;",
        (release_id, track_index),
    )
    for pid in affected_ids:
        compact_playlist_positions(conn, pid)
    return affected_ids


def get_track_playlist_map(conn, release_ids: list[int] | None = None) -> dict[tuple[int, int], list[int]]:
    sql = """
        SELECT pt.release_id, pt.track_index, pt.playlist_id
        FROM playlist_tracks pt
        JOIN playlists p ON p.id = pt.playlist_id
    """
    params: list = []
    if release_ids is not None:
        if not release_ids:
            return {}
        placeholders = ",".join("?" for _ in release_ids)
        sql += f" WHERE pt.release_id IN ({placeholders})"
        params.extend(release_ids)
    sql += " ORDER BY p.created_at DESC, p.id DESC;"

    mapping: dict[tuple[int, int], list[int]] = {}
    for row in conn.execute(sql, params).fetchall():
        key = (int(row["release_id"]), int(row["track_index"]))
        mapping.setdefault(key, []).append(int(row["playlist_id"]))
    return mapping


def reconcile_playlist_tracks_for_release(conn, release_id: int, fresh_tracks: list[dict]) -> None:
    """Reconcile playlist_tracks indices/snapshots after tracks_json merges without dropping valid memberships (ADR-0007)."""
    if not fresh_tracks:
        return

    existing_rows = conn.execute(
        """SELECT id, playlist_id, track_index, track_entity_id, track_num, track_title
           FROM playlist_tracks
           WHERE release_id = ?
           ORDER BY playlist_id ASC, position ASC, id ASC;""",
        (release_id,),
    ).fetchall()
    if not existing_rows:
        return

    by_entity: dict[str, int] = {}
    by_num: dict[int, int] = {}
    by_title: dict[str, int] = {}
    for idx, tr in enumerate(fresh_tracks):
        if not isinstance(tr, dict):
            continue
        eid = str(tr.get("entity_id") or "").strip()
        if eid and eid not in by_entity:
            by_entity[eid] = idx
        tnum = int(tr.get("track_num") or (idx + 1))
        if tnum > 0 and tnum not in by_num:
            by_num[tnum] = idx
        title_key = str(tr.get("title") or "").strip().casefold()
        if title_key and title_key not in by_title:
            by_title[title_key] = idx

    # Temporarily negate track_index for this release so index swaps never collide on UNIQUE(playlist_id, release_id, track_index)
    conn.execute(
        "UPDATE playlist_tracks SET track_index = -id WHERE release_id = ?;",
        (release_id,),
    )

    by_playlist: dict[int, list] = {}
    for row in existing_rows:
        by_playlist.setdefault(int(row["playlist_id"]), []).append(row)

    for pid, rows in by_playlist.items():
        claimed: set[int] = set()
        resolved: dict[int, int] = {}

        def _has_entity_conflict(row_item, candidate_idx: int) -> bool:
            ft = fresh_tracks[candidate_idx] if isinstance(fresh_tracks[candidate_idx], dict) else {}
            row_eid = str(row_item["track_entity_id"] or "").strip()
            ft_eid = str(ft.get("entity_id") or "").strip()
            return bool(row_eid and ft_eid and row_eid != ft_eid)

        # Strict 4-pass priority reconciliation so fallback matches never steal an exact entity_id survivor's slot
        # Pass 1: exact track_entity_id
        for row in rows:
            row_id = int(row["id"])
            eid = str(row["track_entity_id"] or "").strip()
            if eid and eid in by_entity:
                idx = by_entity[eid]
                if idx not in claimed:
                    claimed.add(idx)
                    resolved[row_id] = idx

        # Pass 2: track_num (no entity_id contradiction)
        for row in rows:
            row_id = int(row["id"])
            if row_id in resolved:
                continue
            tnum = int(row["track_num"] or 0)
            if tnum > 0 and tnum in by_num:
                idx = by_num[tnum]
                if idx not in claimed and not _has_entity_conflict(row, idx):
                    claimed.add(idx)
                    resolved[row_id] = idx

        # Pass 3: case-insensitive track_title (no entity_id contradiction)
        for row in rows:
            row_id = int(row["id"])
            if row_id in resolved:
                continue
            title_key = str(row["track_title"] or "").strip().casefold()
            if title_key and title_key in by_title:
                idx = by_title[title_key]
                if idx not in claimed and not _has_entity_conflict(row, idx):
                    claimed.add(idx)
                    resolved[row_id] = idx

        # Pass 4: prior track_index fallback (in bounds, unclaimed, no entity_id contradiction)
        for row in rows:
            row_id = int(row["id"])
            if row_id in resolved:
                continue
            old_idx = int(row["track_index"])
            if 0 <= old_idx < len(fresh_tracks) and old_idx not in claimed and not _has_entity_conflict(row, old_idx):
                claimed.add(old_idx)
                resolved[row_id] = old_idx

        deleted_any = False
        for row in rows:
            row_id = int(row["id"])
            if row_id in resolved:
                new_idx = resolved[row_id]
                ft = fresh_tracks[new_idx] if isinstance(fresh_tracks[new_idx], dict) else {}
                conn.execute(
                    """UPDATE playlist_tracks
                       SET track_index = ?, track_entity_id = ?, track_num = ?, track_title = ?
                       WHERE id = ?;""",
                    (
                        new_idx,
                        str(ft.get("entity_id") or ""),
                        int(ft.get("track_num") or (new_idx + 1)),
                        str(ft.get("title") or ""),
                        row_id,
                    ),
                )
            else:
                conn.execute("DELETE FROM playlist_tracks WHERE id = ?;", (row_id,))
                deleted_any = True

        if deleted_any:
            compact_playlist_positions(conn, pid)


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
        fresh_parsed = _parse_tracks_list(fresh_tracks_json)

        if fresh_parsed:
            merged_tracks, merged_tracks_json, derived_starred = merge_tracks_json_preserving_metadata(
                existing["tracks_json"],
                fresh_tracks_json,
            )
            reconcile_playlist_tracks_for_release(conn, int(existing["id"]), merged_tracks)
        else:
            # Guard against transient fallback/degraded scrapes wiping existing tracks, stars, and locked analysis
            existing_parsed = _parse_tracks_list(existing["tracks_json"])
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

        is_fallback = is_fallback_scrape_meta(meta)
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

    parsed_tracks = _parse_tracks_list(fresh_tracks_json)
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
        conn.execute("DELETE FROM playlist_tracks;")
        conn.execute("DELETE FROM playlists;")
        conn.execute("DELETE FROM releases;")
        conn.execute("DELETE FROM sync_watermark;")
        conn.commit()
    
    logger.warning("資料庫已清空重設（保留 Gmail 驗證態）。")
    return backup_file.name
