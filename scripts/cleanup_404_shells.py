"""Parameterized, idempotent maintenance helper for removing 404 fallback shell releases.

Safely inspects `releases` rows matching the Bandcamp 404 fallback shell signature
(`title = 'Bandcamp Release'`, empty `stream_url`, empty `tracks_json`, and zero
foreign-key references in `playlist_tracks`) before deleting them.

Usage:
    python scripts/cleanup_404_shells.py --dry-run
    python scripts/cleanup_404_shells.py --execute --ids 2125 1916
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "bandcamp.db"


def find_safe_404_shells(
    conn: sqlite3.Connection,
    *,
    ids: list[int] | None = None,
    urls: list[str] | None = None,
) -> list[dict]:
    """Return unreferenced Bandcamp Release empty-shell rows matching optional ID/URL filters."""
    conn.row_factory = sqlite3.Row
    sql = """
        SELECT r.id, r.url, r.title, r.artist, r.iso_week,
               (SELECT COUNT(*) FROM playlist_tracks pt WHERE pt.release_id = r.id) AS playlist_refs
        FROM releases r
        WHERE LOWER(COALESCE(r.title, '')) = 'bandcamp release'
          AND COALESCE(TRIM(r.stream_url), '') = ''
          AND COALESCE(TRIM(r.tracks_json), '[]') IN ('', '[]')
    """
    params: list[object] = []
    if ids:
        placeholders = ",".join("?" for _ in ids)
        sql += f" AND r.id IN ({placeholders})"
        params.extend(int(i) for i in ids)
    if urls:
        placeholders = ",".join("?" for _ in urls)
        sql += f" AND r.url IN ({placeholders})"
        params.extend(str(u).strip() for u in urls)
    sql += " ORDER BY r.id ASC;"

    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return [r for r in rows if int(r["playlist_refs"]) == 0]


def cleanup_404_shells(
    db_path: Path,
    *,
    ids: list[int] | None = None,
    urls: list[str] | None = None,
    execute: bool = False,
) -> list[dict]:
    """Inspect (and when execute=True, delete) verified unreferenced 404 shell rows."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    conn = sqlite3.connect(db_path)
    try:
        candidates = find_safe_404_shells(conn, ids=ids, urls=urls)
        if execute and candidates:
            target_ids = [int(c["id"]) for c in candidates]
            placeholders = ",".join("?" for _ in target_ids)
            conn.execute(f"DELETE FROM releases WHERE id IN ({placeholders});", target_ids)
            conn.commit()
    finally:
        conn.close()
    return candidates


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely inspect or remove unreferenced Bandcamp 404 shell rows.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Path to bandcamp.db")
    parser.add_argument("--ids", type=int, nargs="*", default=None, help="Optional release IDs to restrict deletion")
    parser.add_argument("--urls", type=str, nargs="*", default=None, help="Optional release URLs to restrict deletion")
    parser.add_argument("--execute", action="store_true", help="Actually delete matched rows (default is dry-run)")
    args = parser.parse_args()

    matched = cleanup_404_shells(args.db, ids=args.ids, urls=args.urls, execute=args.execute)
    mode = "DELETED" if args.execute else "DRY-RUN"
    print(f"[{mode}] Matched {len(matched)} unreferenced 404 shell row(s).")
    for row in matched:
        print(f"  - id={row['id']} week={row['iso_week']} url={row['url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
