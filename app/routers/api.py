"""Bandcamp Hub REST & SSE API router.

API Response Shapes (Quick Reference):
- GET /api/releases -> {weeks: [{week, releases: [{id, url, title, artist, release_date, iso_week, is_listened, is_starred, starred_track_count, source, analysis_completeness, tracks: [{track_num, title, duration, stream_url, track_url, is_starred, playlist_ids, bpm, bpm_locked, key1, key2, key_locked, waveform}]}]}], total_weeks, displayed_weeks, uncategorized_playlist_id}
- GET /api/playlists -> {playlists: [{id, name, is_system, position, track_count, playable_track_count}], uncategorized_playlist_id, total_starred_tracks}
- GET /api/playlists/all-starred | GET /api/playlists/{id} -> {playlist: {id, name, is_system, is_all_starred?, position, track_count, playable_track_count}, items: [{item_id, position, added_at, release_id, track_index, track, release}]}
- PATCH /api/releases/{id}/tracks/{idx}/star | PUT /api/releases/{id}/tracks/{idx}/playlists -> {release_id, track_index, track_is_starred, is_starred, is_listened, starred_track_count, removed_playlist_ids, tracks, playlist_ids, uncategorized_playlist_id}
- PUT /api/releases/{id}/playlists -> {status, release_id, is_starred, starred_track_count, is_listened, removed_playlist_ids, tracks}
"""

import asyncio
import io
import random
import re
import csv
import json
import sqlite3
from urllib.parse import quote
import httpx
from datetime import datetime, timezone
from fastapi import APIRouter, UploadFile, File, HTTPException, Query, Request
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel
from app.config import CREDENTIALS_PATH, TOKEN_PATH, DB_PATH  # noqa: F401 (patched by test fixtures)
from app.database import (
    UNCATEGORIZED_PLAYLIST_NORMALIZED,
    backup_and_reset_database,
    build_synthetic_single_track,
    compact_playlist_positions,
    enforce_track_uncategorized_invariant,
    ensure_uncategorized_playlist,
    get_db_connection,
    get_track_playlist_map,
    merge_tracks_json_preserving_metadata,
    compute_starred_track_count,
    normalize_playlist_name,
    normalize_release_source,
    parse_tracks_list,
    reconcile_playlist_tracks_for_release,
    remove_track_from_all_playlists,
)
from app.services.gmail_service import get_oauth_flow, get_credentials, disconnect_account
from app.services import bandcamp_auth_service
from app.services import bandcamp_feed_service
from app.services.sync_pipeline import run_sync_pipeline
from app.services.scraper_service import BandcampRateLimitError, scrape_bandcamp_metadata
from app.services.bandcamp_url_utils import is_fallback_scrape_meta

router = APIRouter(prefix="/api")

VALID_CAMELOT_RE = re.compile(r"^(?:[1-9]|1[0-2])[AB]$")
CAMELOT_TO_MUSICAL = {
    "1A": "Abm",  "1B": "B",
    "2A": "Ebm",  "2B": "F#",
    "3A": "Bbm",  "3B": "Db",
    "4A": "Fm",   "4B": "Ab",
    "5A": "Cm",   "5B": "Eb",
    "6A": "Gm",   "6B": "Bb",
    "7A": "Dm",   "7B": "F",
    "8A": "Am",   "8B": "C",
    "9A": "Em",   "9B": "G",
    "10A": "Bm",  "10B": "D",
    "11A": "F#m", "11B": "A",
    "12A": "C#m", "12B": "E",
}
VALID_CONFIDENCE = {"high", "medium", "low"}
VALID_ANALYSIS_STATUS = {"complete", "partial", "failed", "pending"}
MAX_WAVEFORM_BUCKETS = 512
BACKFILL_DATE_JITTER_RANGE = (1.5, 2.5)
BACKFILL_DATE_LOCK = asyncio.Lock()

def get_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

class ResetRequest(BaseModel):
    confirmation: str


class BandcampConnectRequest(BaseModel):
    raw_input: str

class BulkListenedRequest(BaseModel):
    release_ids: list[int] | None = None
    iso_week: str | None = None

def validate_bpm_value(bpm: float | None):
    if bpm is not None and (bpm < 40.0 or bpm > 300.0):
        raise HTTPException(status_code=400, detail="BPM 數值必須在合理範圍內 (40.0 ~ 300.0)")


def parse_release_tracks(row) -> list[dict]:
    row_dict = dict(row) if hasattr(row, "keys") else (row if isinstance(row, dict) else {})
    try:
        tracks = json.loads(row_dict.get("tracks_json") or "[]")
    except Exception:
        tracks = []
    if not tracks and row_dict.get("stream_url"):
        tracks = [build_synthetic_single_track(
            row_dict.get("title"),
            row_dict["stream_url"],
            row_dict.get("entity_id"),
            is_starred=bool(row_dict.get("is_starred")),
        )]
    return tracks


def to_persisted_analysis_status(completeness_state: str) -> str:
    return "pending" if completeness_state == "unanalyzed" else completeness_state


class BpmUpdateRequest(BaseModel):
    bpm: float | None = None

    def validate_bpm_range(self):
        validate_bpm_value(self.bpm)

class TrackAnalysisUpdateRequest(BaseModel):
    bpm: float | None = None
    bpm_confidence: str | None = None
    bpm_locked: bool | None = None
    key1: str | None = None
    key1_confidence: str | None = None
    key2: str | None = None
    key2_confidence: str | None = None
    key_locked: bool | None = None
    waveform: dict | None = None
    analysis_status: str | None = None
    analysis_error: str | None = None
    is_auto: bool = False
    force_override: bool = False

    def validate_payload(self):
        validate_bpm_value(self.bpm)
        for key_field in (self.key1, self.key2):
            if key_field is not None and key_field != "":
                if not VALID_CAMELOT_RE.match(key_field.strip().upper()):
                    raise HTTPException(status_code=400, detail=f"無效的調性格式: {key_field}")
        for conf_field in (self.bpm_confidence, self.key1_confidence, self.key2_confidence):
            if conf_field is not None and conf_field not in VALID_CONFIDENCE:
                raise HTTPException(status_code=400, detail=f"無效的信心度分級: {conf_field}")
        if self.analysis_status is not None and self.analysis_status not in VALID_ANALYSIS_STATUS:
            raise HTTPException(status_code=400, detail=f"無效的分析狀態: {self.analysis_status}")
        if self.waveform is not None:
            if not isinstance(self.waveform, dict):
                raise HTTPException(status_code=400, detail="波形格式不正確")
            wf_version = self.waveform.get("v")
            if wf_version is not None:
                if isinstance(wf_version, bool) or not isinstance(wf_version, int) or wf_version < 1:
                    raise HTTPException(status_code=400, detail="波形版本號必須為正整數")
            require_ints = isinstance(wf_version, int) and wf_version >= 3
            for band in ("low", "mid", "high"):
                arr = self.waveform.get(band)
                if not isinstance(arr, list) or len(arr) > MAX_WAVEFORM_BUCKETS:
                    raise HTTPException(status_code=400, detail=f"波形頻段 {band} 長度超過上限 ({MAX_WAVEFORM_BUCKETS})")
                for v in arr:
                    if isinstance(v, bool) or not isinstance(v, int if require_ints else (int, float)) or v < 0 or v > 255:
                        msg = "v3 波形數值必須為 0 ~ 255 整數" if require_ints else "波形數值必須介於 0 ~ 255"
                        raise HTTPException(status_code=400, detail=msg)


def compute_track_completeness(track: dict) -> str:
    if not isinstance(track, dict):
        return "unanalyzed"
    status = track.get("analysis_status")
    has_bpm = track.get("bpm") is not None
    has_key = bool(track.get("key1"))
    has_wf = isinstance(track.get("waveform"), dict) and bool(track["waveform"].get("low"))
    if status == "complete" and has_bpm and has_wf:
        return "complete"
    if status == "failed":
        return "failed"
    if has_bpm or has_key or has_wf or status == "partial":
        return "partial"
    return "unanalyzed"


def compute_release_completeness(tracks: list[dict], legacy_bpm=None, legacy_key=None) -> dict:
    playable = [t for t in (tracks or []) if isinstance(t, dict) and t.get("stream_url")]
    total = len(playable)
    completed = 0
    partial = 0
    failed = 0
    for t in playable:
        state = compute_track_completeness(t)
        if state == "complete":
            completed += 1
        elif state == "partial":
            partial += 1
        elif state == "failed":
            failed += 1

    if total > 0 and completed == total:
        state = "complete"
    elif completed > 0 or partial > 0:
        state = "partial"
    elif failed > 0:
        state = "failed"
    elif legacy_bpm is not None or bool(legacy_key):
        state = "partial"
    else:
        state = "unanalyzed"

    return {
        "state": state,
        "completed": completed,
        "partial": partial,
        "failed": failed,
        "total": total,
    }


def pick_representative_track_meta(tracks: list[dict], preferred_idx: int | None = None) -> tuple[float | None, str | None]:
    playable_indices = [i for i, t in enumerate(tracks or []) if isinstance(t, dict) and t.get("stream_url")]
    order = []
    if preferred_idx is not None and 0 <= preferred_idx < len(tracks or []):
        order.append(preferred_idx)
    for i in playable_indices:
        if i not in order:
            order.append(i)
    for i in range(len(tracks or [])):
        if i not in order:
            order.append(i)

    # Respect manually locked per-track Base BPM / Key first when deriving representative Release metadata
    rep_bpm = None
    rep_key = None
    for idx in order:
        t = tracks[idx]
        if not isinstance(t, dict):
            continue
        if rep_bpm is None and t.get("bpm_locked") and t.get("bpm") is not None:
            rep_bpm = float(t["bpm"])
        if rep_key is None and t.get("key_locked") and t.get("key1"):
            rep_key = str(t["key1"])

    for idx in order:
        t = tracks[idx]
        if not isinstance(t, dict):
            continue
        if rep_bpm is None and t.get("bpm") is not None:
            rep_bpm = float(t["bpm"])
        if rep_key is None and t.get("key1"):
            rep_key = str(t["key1"])
        if rep_bpm is not None and rep_key is not None:
            break
    return rep_bpm, rep_key


@router.get("/auth/status")
def auth_status():
    return {
        "has_credentials": CREDENTIALS_PATH.exists(),
        "is_connected": get_credentials() is not None,
        **bandcamp_auth_service.get_bandcamp_auth_status(),
    }


@router.post("/auth/bandcamp/connect")
async def connect_bandcamp(payload: BandcampConnectRequest):
    try:
        identity_token = bandcamp_auth_service.extract_bandcamp_identity_token(payload.raw_input)
    except bandcamp_auth_service.BandcampSmartPasteError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not bandcamp_auth_service.is_secure_keyring_available():
        raise HTTPException(
            status_code=503,
            detail="目前系統無法存取作業系統安全憑證管理員（Keychain / Credential Manager），已依安全規範拒絕儲存。",
        )

    try:
        verified = await bandcamp_auth_service.verify_bandcamp_identity(identity_token)
    except bandcamp_auth_service.BandcampAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    try:
        bandcamp_auth_service.save_bandcamp_session(identity_token, verified["fan_id"], verified["username"])
    except bandcamp_auth_service.KeyringUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return {
        "status": "ok",
        "username": verified["username"],
        "fan_id": verified["fan_id"],
    }


@router.post("/auth/bandcamp/disconnect")
def disconnect_bandcamp():
    bandcamp_auth_service.disconnect_bandcamp_session()
    return {"status": "ok"}

@router.post("/auth/upload-credentials")
async def upload_credentials(file: UploadFile = File(...)):
    content = await file.read()
    try:
        data = json.loads(content)
        if not ("installed" in data or "web" in data):
            raise ValueError("缺少 installed 或 web 用戶端節點")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"無效的 OAuth 憑證 JSON: {e}")
    with open(CREDENTIALS_PATH, "wb") as f:
        f.write(content)
    return {"status": "ok", "message": "憑證上傳成功"}

@router.get("/auth/url")
def get_auth_url(port: int = Query(8000)):
    redirect_uri = f"http://127.0.0.1:{port}/api/auth/callback"
    flow = get_oauth_flow(redirect_uri)
    auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline", include_granted_scopes="true")
    return {"auth_url": auth_url}

@router.get("/auth/callback")
def auth_callback(code: str, port: int = 8000):
    redirect_uri = f"http://127.0.0.1:{port}/api/auth/callback"
    flow = get_oauth_flow(redirect_uri)
    flow.fetch_token(code=code)
    creds = flow.credentials
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    return Response(content="<script>window.opener ? window.opener.location.reload() : window.location.href='/'; window.close();</script>", media_type="text/html")

@router.post("/auth/disconnect")
def disconnect():
    disconnect_account()
    return {"status": "ok"}

@router.get("/sync/stream")
async def sync_stream(
    force_rescan: bool = False,
    limit: int = 50,
    source: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
):
    effective_limit = 200 if force_rescan else min(200, max(1, limit))
    source_norm = (source or "all").strip().lower()
    if source_norm not in ("all", "mail", "feed"):
        raise HTTPException(status_code=400, detail="無效的同步來源參數，僅允許 all、mail 或 feed。")
    if start_date is not None or end_date is not None:
        try:
            bandcamp_feed_service.resolve_feed_date_window(start_date=start_date, end_date=end_date)
        except bandcamp_feed_service.FeedWindowValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    if source_norm == "all" and start_date is None and end_date is None:
        stream = run_sync_pipeline(force_rescan=force_rescan, limit=effective_limit)
    else:
        stream = run_sync_pipeline(
            force_rescan=force_rescan,
            limit=effective_limit,
            source=source_norm,
            start_date=start_date,
            end_date=end_date,
        )
    return StreamingResponse(stream, media_type="text/event-stream")

@router.get("/releases")
def get_releases(
    response: Response,
    filter: str = "all",
    source: str = "all",
    q: str = "",
    limit_weeks: int = 12,
):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    source_norm = (source or "all").strip().lower()
    with get_db_connection() as conn:
        cur = conn.cursor()
        
        sql = "SELECT * FROM releases WHERE 1=1"
        params = []
        
        if filter == "unlistened":
            sql += " AND is_listened = 0"
        elif filter == "starred":
            sql += " AND is_starred = 1"

        if source_norm in ("feed", "bandcamp feed", "bandcamp_feed"):
            sql += " AND source = ?"
            params.append("Bandcamp Feed")
        elif source_norm == "mail":
            sql += " AND source = ?"
            params.append("Mail")
            
        if q.strip():
            sql += " AND (title LIKE ? OR artist LIKE ?)"
            keyword = f"%{q.strip()}%"
            params.extend([keyword, keyword])
            
        sql += " ORDER BY iso_week DESC, CASE WHEN release_date IS NULL OR release_date = '' THEN 1 ELSE 0 END ASC, release_date DESC, id DESC"
        cur.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
        uncat_id = ensure_uncategorized_playlist(conn)
        playlist_map = get_track_playlist_map(conn, [int(r["id"]) for r in rows])

    weeks_map = {}
    for r in rows:
        w = r["iso_week"]
        if w not in weeks_map:
            weeks_map[w] = []

        r["source"] = normalize_release_source(r.get("source"))
        tracks = parse_release_tracks(r)
        r["tracks"] = _attach_playlist_ids_to_tracks(tracks, int(r["id"]), playlist_map)
        r["starred_track_count"] = compute_starred_track_count(r["tracks"])
        r["analysis_completeness"] = compute_release_completeness(
            r["tracks"], legacy_bpm=r.get("bpm"), legacy_key=r.get("key")
        )
        weeks_map[w].append(r)

    all_weeks = list(weeks_map.keys())
    total_weeks = len(all_weeks)
    
    if not q.strip() and filter != "starred":
        all_weeks = all_weeks[:limit_weeks]

    result = [{"week": w, "releases": weeks_map[w]} for w in all_weeks if w in weeks_map]
    return {
        "weeks": result,
        "total_weeks": total_weeks,
        "displayed_weeks": len(result),
        "uncategorized_playlist_id": uncat_id,
    }

class ListenedUpdateRequest(BaseModel):
    is_listened: bool | None = None


@router.patch("/releases/{release_id}/listened")
def toggle_listened(release_id: int, payload: ListenedUpdateRequest | None = None):
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT is_listened, is_starred FROM releases WHERE id = ?;", (release_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Release not found")
        if payload is not None and payload.is_listened is not None:
            new_listened = 1 if payload.is_listened else 0
        else:
            new_listened = 1 - row["is_listened"]
        now_iso = get_now_iso()
        # ADR 0005: Marking as unlistened retains starred tracks and derived is_starred
        conn.execute("UPDATE releases SET is_listened = ?, updated_at = ? WHERE id = ?;", (new_listened, now_iso, release_id))
        conn.commit()
    return {"status": "ok", "is_listened": new_listened, "is_starred": row["is_starred"]}

class TrackStarRequest(BaseModel):
    is_starred: bool | None = None


class PlaylistCreateRequest(BaseModel):
    name: str


class PlaylistUpdateRequest(BaseModel):
    name: str


class PlaylistTrackAddRequest(BaseModel):
    release_id: int
    track_index: int


class PlaylistReorderRequest(BaseModel):
    item_ids: list[int]


class PlaylistsOrderRequest(BaseModel):
    playlist_ids: list[int]


class TrackPlaylistsSetRequest(BaseModel):
    playlist_ids: list[int]


class ReleaseBatchPlaylistsRequest(BaseModel):
    add_playlist_ids: list[int] = []
    remove_playlist_ids: list[int] = []
    set_uncategorized: bool = False
    unstar_all: bool = False


def _attach_playlist_ids_to_tracks(
    tracks: list[dict],
    release_id: int,
    playlist_map: dict[tuple[int, int], list[int]],
) -> list[dict]:
    enriched = []
    for idx, tr in enumerate(tracks or []):
        if isinstance(tr, dict):
            item = dict(tr)
            item["playlist_ids"] = list(playlist_map.get((release_id, idx), []))
            enriched.append(item)
        else:
            enriched.append(tr)
    return enriched


def _compute_playlist_track_counts(conn, playlist_id: int | None = None) -> dict[int, tuple[int, int]]:
    sql = """
        SELECT pt.playlist_id, pt.release_id, pt.track_index,
               r.title, r.stream_url, r.entity_id, r.tracks_json, r.is_starred
        FROM playlist_tracks pt
        JOIN releases r ON r.id = pt.release_id
    """
    params: list = []
    if playlist_id is not None:
        sql += " WHERE pt.playlist_id = ?"
        params.append(playlist_id)
    sql += " ORDER BY pt.playlist_id ASC, pt.position ASC, pt.id ASC;"

    release_tracks_cache: dict[int, list[dict]] = {}
    counts: dict[int, list[int]] = {}
    for ir in conn.execute(sql, params).fetchall():
        pid = int(ir["playlist_id"])
        rid = int(ir["release_id"])
        tidx = int(ir["track_index"])
        if rid not in release_tracks_cache:
            release_tracks_cache[rid] = parse_release_tracks(ir)
        tracks = release_tracks_cache[rid]
        pair = counts.setdefault(pid, [0, 0])
        pair[0] += 1
        if 0 <= tidx < len(tracks) and isinstance(tracks[tidx], dict) and tracks[tidx].get("stream_url"):
            pair[1] += 1
    return {pid: (pair[0], pair[1]) for pid, pair in counts.items()}


def _build_playlist_summary_rows(conn) -> tuple[list[dict], int]:
    uncat_id = ensure_uncategorized_playlist(conn)
    playlist_rows = conn.execute(
        "SELECT id, name, is_system, position, created_at, updated_at FROM playlists ORDER BY is_system DESC, position ASC, id ASC;"
    ).fetchall()
    if not playlist_rows:
        return [], uncat_id
    counts = _compute_playlist_track_counts(conn)
    rows = [
        {
            "id": int(pr["id"]),
            "name": pr["name"],
            "is_system": bool(pr["is_system"]),
            "position": int(pr["position"]),
            "track_count": counts.get(int(pr["id"]), (0, 0))[0],
            "playable_track_count": counts.get(int(pr["id"]), (0, 0))[1],
            "created_at": pr["created_at"],
            "updated_at": pr["updated_at"],
        }
        for pr in playlist_rows
    ]
    return rows, uncat_id


def _get_single_playlist_counts(conn, playlist_id: int) -> tuple[int, int]:
    return _compute_playlist_track_counts(conn, playlist_id).get(playlist_id, (0, 0))


def _compute_total_starred_tracks_count(conn) -> int:
    rows = conn.execute(
        "SELECT title, stream_url, entity_id, tracks_json, is_starred FROM releases WHERE is_starred = 1;"
    ).fetchall()
    return sum(compute_starred_track_count(parse_release_tracks(r)) for r in rows)


def _fetch_release_for_star(conn, release_id: int):
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, stream_url, entity_id, tracks_json, is_starred, is_listened FROM releases WHERE id = ?;",
        (release_id,),
    )
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Release not found")
    return row


def _apply_track_star_update(
    conn,
    row,
    track_index: int,
    explicit_starred: bool | None = None,
    tracks: list[dict] | None = None,
    commit: bool = True,
) -> dict:
    tracks = parse_release_tracks(row) if tracks is None else tracks
    if len(tracks) == 0:
        raise HTTPException(status_code=400, detail="此發行無曲目資料，無法單曲收藏")
    if track_index < 0 or track_index >= len(tracks):
        raise HTTPException(status_code=404, detail="Track index out of range")

    current_starred = bool(tracks[track_index].get("is_starred"))
    next_track_starred = (not current_starred) if explicit_starred is None else bool(explicit_starred)

    updated_tracks = []
    for idx, tr in enumerate(tracks):
        item = {k: v for k, v in tr.items() if k != "playlist_ids"} if isinstance(tr, dict) else {}
        item["is_starred"] = next_track_starred if idx == track_index else bool(item.get("is_starred"))
        updated_tracks.append(item)

    starred_count = compute_starred_track_count(updated_tracks)
    derived_release_starred = 1 if starred_count > 0 else 0
    new_listened = row["is_listened"]
    # ADR 0005: Starring sole track of a single-track Release (false -> true) promotes is_listened = 1;
    # multi-track starring or idempotent true -> true does not auto-promote; unstarring always retains is_listened.
    if len(updated_tracks) == 1 and next_track_starred and not current_starred:
        new_listened = 1

    now_iso = get_now_iso()
    conn.execute(
        """UPDATE releases
           SET tracks_json = ?, is_starred = ?, is_listened = ?, updated_at = ?
           WHERE id = ?;""",
        (json.dumps(updated_tracks, ensure_ascii=False), derived_release_starred, new_listened, now_iso, row["id"]),
    )

    removed_playlist_ids: list[int] = []
    # ADR 0008: Starring enters Uncategorized if no custom playlist; unstarring cascades removal from all playlists.
    if current_starred and not next_track_starred:
        removed_playlist_ids = remove_track_from_all_playlists(conn, int(row["id"]), track_index)
    elif next_track_starred:
        enforce_track_uncategorized_invariant(
            conn,
            int(row["id"]),
            track_index,
            is_starred=True,
            track_obj=updated_tracks[track_index],
            added_at=now_iso,
        )

    if commit:
        conn.commit()

    playlist_map = get_track_playlist_map(conn, [int(row["id"])])
    enriched_tracks = _attach_playlist_ids_to_tracks(updated_tracks, int(row["id"]), playlist_map)
    return {
        "status": "ok",
        "release_id": row["id"],
        "track_index": track_index,
        "track_is_starred": next_track_starred,
        "is_starred": derived_release_starred,
        "starred_track_count": starred_count,
        "is_listened": new_listened,
        "removed_playlist_ids": removed_playlist_ids,
        "tracks": enriched_tracks,
    }


@router.get("/playlists")
def list_playlists(response: Response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with get_db_connection() as conn:
        playlists, uncat_id = _build_playlist_summary_rows(conn)
        total_starred_tracks = _compute_total_starred_tracks_count(conn)
    return {
        "playlists": playlists,
        "uncategorized_playlist_id": uncat_id,
        "total_starred_tracks": total_starred_tracks,
    }


@router.post("/playlists", status_code=201)
def create_playlist(payload: PlaylistCreateRequest):
    try:
        clean_name, norm_name = normalize_playlist_name(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if norm_name == UNCATEGORIZED_PLAYLIST_NORMALIZED:
        raise HTTPException(status_code=409, detail=f"播放清單「{clean_name}」為系統預設名稱，請使用其他名稱")

    now_iso = get_now_iso()
    with get_db_connection() as conn:
        ensure_uncategorized_playlist(conn)
        existing = conn.execute(
            "SELECT id FROM playlists WHERE name_normalized = ?;",
            (norm_name,),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail=f"播放清單「{clean_name}」已存在")
        # Prepend newly created custom playlist at position 0 (directly beneath system Uncategorized)
        next_pos = 0
        try:
            conn.execute(
                "UPDATE playlists SET position = position + 1 WHERE is_system = 0;"
            )
            cur = conn.execute(
                """INSERT INTO playlists (name, name_normalized, is_system, position, created_at, updated_at)
                   VALUES (?, ?, 0, ?, ?, ?);""",
                (clean_name, norm_name, next_pos, now_iso, now_iso),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail=f"播放清單「{clean_name}」已存在")
        new_id = int(cur.lastrowid)

    return {
        "status": "ok",
        "playlist": {
            "id": new_id,
            "name": clean_name,
            "is_system": False,
            "position": next_pos,
            "track_count": 0,
            "playable_track_count": 0,
            "created_at": now_iso,
            "updated_at": now_iso,
        },
    }


def _build_playlist_detail_payload(conn, playlist_id: int) -> dict:
    pl_row = conn.execute(
        "SELECT id, name, is_system, position, created_at, updated_at FROM playlists WHERE id = ?;",
        (playlist_id,),
    ).fetchone()
    if not pl_row:
        raise HTTPException(status_code=404, detail="找不到指定的播放清單")

    joined_rows = conn.execute(
        """SELECT pt.id AS item_id, pt.position, pt.added_at, pt.release_id, pt.track_index,
                  r.id AS r_id, r.url, r.title, r.artist, r.cover_image_url, r.entity_type,
                  r.entity_id, r.stream_url, r.tracks_json, r.bpm, r.key, r.iso_week, r.release_date,
                  r.is_listened, r.is_starred, r.source, r.first_synced_at, r.updated_at AS r_updated_at
           FROM playlist_tracks pt
           JOIN releases r ON r.id = pt.release_id
           WHERE pt.playlist_id = ?
           ORDER BY pt.position ASC, pt.id ASC;""",
        (playlist_id,),
    ).fetchall()

    release_ids = sorted({int(r["release_id"]) for r in joined_rows})
    playlist_map = get_track_playlist_map(conn, release_ids)
    release_cache: dict[int, dict] = {}
    items = []
    playable_count = 0

    for jr in joined_rows:
        rid = int(jr["release_id"])
        tidx = int(jr["track_index"])
        if rid not in release_cache:
            rel_dict = {
                "id": rid,
                "url": jr["url"],
                "title": jr["title"],
                "artist": jr["artist"],
                "cover_image_url": jr["cover_image_url"],
                "entity_type": jr["entity_type"],
                "entity_id": jr["entity_id"],
                "stream_url": jr["stream_url"],
                "tracks_json": jr["tracks_json"],
                "bpm": jr["bpm"],
                "key": jr["key"],
                "iso_week": jr["iso_week"],
                "release_date": jr["release_date"],
                "is_listened": jr["is_listened"],
                "is_starred": jr["is_starred"],
                "source": normalize_release_source(jr["source"]),
                "first_synced_at": jr["first_synced_at"],
                "updated_at": jr["r_updated_at"],
            }
            raw_tracks = parse_release_tracks(rel_dict)
            rel_dict["tracks"] = _attach_playlist_ids_to_tracks(raw_tracks, rid, playlist_map)
            rel_dict["starred_track_count"] = compute_starred_track_count(rel_dict["tracks"])
            rel_dict["analysis_completeness"] = compute_release_completeness(
                rel_dict["tracks"], legacy_bpm=rel_dict.get("bpm"), legacy_key=rel_dict.get("key")
            )
            release_cache[rid] = rel_dict

        rel_obj = release_cache[rid]
        tracks = rel_obj["tracks"]
        if tidx < 0 or tidx >= len(tracks):
            continue
        track_obj = tracks[tidx]
        if isinstance(track_obj, dict) and track_obj.get("stream_url"):
            playable_count += 1
        items.append({
            "item_id": int(jr["item_id"]),
            "position": int(jr["position"]),
            "added_at": jr["added_at"],
            "release_id": rid,
            "track_index": tidx,
            "track": track_obj,
            "release": rel_obj,
        })

    return {
        "playlist": {
            "id": int(pl_row["id"]),
            "name": pl_row["name"],
            "is_system": bool(pl_row["is_system"]),
            "position": int(pl_row["position"]),
            "track_count": len(items),
            "playable_track_count": playable_count,
            "created_at": pl_row["created_at"],
            "updated_at": pl_row["updated_at"],
        },
        "items": items,
    }


def _build_all_starred_detail_payload(conn) -> dict:
    uncat_id = ensure_uncategorized_playlist(conn)
    rel_rows = conn.execute(
        """SELECT id, url, title, artist, cover_image_url, entity_type, entity_id,
                  stream_url, tracks_json, bpm, key, iso_week, release_date,
                  is_listened, is_starred, source, first_synced_at, updated_at
           FROM releases
           WHERE is_starred = 1
           ORDER BY id DESC;"""
    ).fetchall()
    if not rel_rows:
        return {
            "playlist": {
                "id": None,
                "name": "全部收藏",
                "is_system": True,
                "is_all_starred": True,
                "position": -1,
                "track_count": 0,
                "playable_track_count": 0,
                "uncategorized_playlist_id": uncat_id,
            },
            "items": [],
        }

    release_ids = [int(r["id"]) for r in rel_rows]
    playlist_map = get_track_playlist_map(conn, release_ids)
    placeholders = ",".join("?" for _ in release_ids)
    added_rows = conn.execute(
        f"""SELECT release_id, track_index, MIN(added_at) AS earliest_added_at
            FROM playlist_tracks
            WHERE release_id IN ({placeholders})
            GROUP BY release_id, track_index;""",
        release_ids,
    ).fetchall()
    earliest_map = {
        (int(ar["release_id"]), int(ar["track_index"])): ar["earliest_added_at"]
        for ar in added_rows
    }

    items = []
    playable_count = 0
    for r in rel_rows:
        rid = int(r["id"])
        rel_dict = {
            "id": rid,
            "url": r["url"],
            "title": r["title"],
            "artist": r["artist"],
            "cover_image_url": r["cover_image_url"],
            "entity_type": r["entity_type"],
            "entity_id": r["entity_id"],
            "stream_url": r["stream_url"],
            "tracks_json": r["tracks_json"],
            "bpm": r["bpm"],
            "key": r["key"],
            "iso_week": r["iso_week"],
            "release_date": r["release_date"],
            "is_listened": r["is_listened"],
            "is_starred": r["is_starred"],
            "source": normalize_release_source(r["source"]),
            "first_synced_at": r["first_synced_at"],
            "updated_at": r["updated_at"],
        }
        raw_tracks = parse_release_tracks(rel_dict)
        rel_dict["tracks"] = _attach_playlist_ids_to_tracks(raw_tracks, rid, playlist_map)
        rel_dict["starred_track_count"] = compute_starred_track_count(rel_dict["tracks"])
        rel_dict["analysis_completeness"] = compute_release_completeness(
            rel_dict["tracks"], legacy_bpm=rel_dict.get("bpm"), legacy_key=rel_dict.get("key")
        )
        has_explicit_track_stars = compute_starred_track_count(rel_dict["tracks"]) > 0
        for tidx, tr in enumerate(rel_dict["tracks"]):
            if not isinstance(tr, dict):
                continue
            if has_explicit_track_stars and not bool(tr.get("is_starred")):
                continue
            if tr.get("stream_url"):
                playable_count += 1
            added_at = earliest_map.get((rid, tidx)) or rel_dict["first_synced_at"] or ""
            items.append({
                "item_id": -(rid * 10000 + tidx + 1),
                "position": 0,
                "added_at": added_at,
                "release_id": rid,
                "track_index": tidx,
                "track": tr,
                "release": rel_dict,
            })

    items.sort(key=lambda it: (str(it.get("added_at") or ""), int(it["release_id"]), -int(it["track_index"])), reverse=True)
    for pos, it in enumerate(items):
        it["position"] = pos

    return {
        "playlist": {
            "id": None,
            "name": "全部收藏",
            "is_system": True,
            "is_all_starred": True,
            "position": -1,
            "track_count": len(items),
            "playable_track_count": playable_count,
            "uncategorized_playlist_id": uncat_id,
        },
        "items": items,
    }


@router.get("/playlists/all-starred")
def get_all_starred_tracks(response: Response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with get_db_connection() as conn:
        return _build_all_starred_detail_payload(conn)


@router.put("/playlists/order")
def reorder_custom_playlists(payload: PlaylistsOrderRequest):
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        ensure_uncategorized_playlist(conn)
        existing_rows = conn.execute(
            "SELECT id FROM playlists WHERE is_system = 0;"
        ).fetchall()
        existing_ids = {int(r["id"]) for r in existing_rows}
        requested = [int(x) for x in (payload.playlist_ids or [])]
        if len(requested) != len(existing_ids) or len(set(requested)) != len(existing_ids) or set(requested) != existing_ids:
            raise HTTPException(status_code=400, detail="排序清單必須完整包含所有自訂播放清單且不可重複或包含系統清單")

        for pos, pid in enumerate(requested, start=0):
            conn.execute(
                "UPDATE playlists SET position = ?, updated_at = ? WHERE id = ? AND is_system = 0;",
                (pos, now_iso, pid),
            )
        conn.commit()
    return {"status": "ok", "playlist_ids": requested}


@router.get("/playlists/{playlist_id}")
def get_playlist_detail(playlist_id: int, response: Response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with get_db_connection() as conn:
        return _build_playlist_detail_payload(conn, playlist_id)


@router.patch("/playlists/{playlist_id}")
def rename_playlist(playlist_id: int, payload: PlaylistUpdateRequest):
    try:
        clean_name, norm_name = normalize_playlist_name(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    now_iso = get_now_iso()
    with get_db_connection() as conn:
        existing = conn.execute(
            "SELECT id, is_system, position, created_at FROM playlists WHERE id = ?;",
            (playlist_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="找不到指定的播放清單")
        if existing["is_system"]:
            raise HTTPException(status_code=400, detail="系統預設「未分類」清單不可重新命名")
        if norm_name == UNCATEGORIZED_PLAYLIST_NORMALIZED:
            raise HTTPException(status_code=409, detail=f"播放清單「{clean_name}」為系統預設名稱")

        conflict = conn.execute(
            "SELECT id FROM playlists WHERE name_normalized = ? AND id != ?;",
            (norm_name, playlist_id),
        ).fetchone()
        if conflict:
            raise HTTPException(status_code=409, detail=f"播放清單「{clean_name}」已存在")

        conn.execute(
            "UPDATE playlists SET name = ?, name_normalized = ?, updated_at = ? WHERE id = ?;",
            (clean_name, norm_name, now_iso, playlist_id),
        )
        conn.commit()
        track_count, playable_track_count = _get_single_playlist_counts(conn, playlist_id)

    return {
        "status": "ok",
        "playlist": {
            "id": playlist_id,
            "name": clean_name,
            "is_system": False,
            "position": int(existing["position"]),
            "track_count": track_count,
            "playable_track_count": playable_track_count,
            "created_at": existing["created_at"],
            "updated_at": now_iso,
        },
    }


@router.delete("/playlists/{playlist_id}")
def delete_playlist(playlist_id: int):
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        existing = conn.execute("SELECT id, is_system FROM playlists WHERE id = ?;", (playlist_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="找不到指定的播放清單")
        if existing["is_system"]:
            raise HTTPException(status_code=400, detail="系統預設「未分類」清單不可刪除")

        # ADR 0008: Tracks belonging only to this deleted custom Playlist return to Uncategorized while staying Starred.
        affected_tracks = conn.execute(
            "SELECT release_id, track_index, added_at FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC, id ASC;",
            (playlist_id,),
        ).fetchall()
        conn.execute("DELETE FROM playlists WHERE id = ?;", (playlist_id,))

        rel_cache: dict[int, list[dict]] = {}
        for row in affected_tracks:
            rid = int(row["release_id"])
            tidx = int(row["track_index"])
            if rid not in rel_cache:
                rel_row = conn.execute("SELECT title, stream_url, entity_id, tracks_json, is_starred FROM releases WHERE id = ?;", (rid,)).fetchone()
                rel_cache[rid] = parse_release_tracks(rel_row) if rel_row else []
            tracks = rel_cache[rid]
            if 0 <= tidx < len(tracks) and isinstance(tracks[tidx], dict) and bool(tracks[tidx].get("is_starred")):
                enforce_track_uncategorized_invariant(
                    conn,
                    rid,
                    tidx,
                    is_starred=True,
                    track_obj=tracks[tidx],
                    added_at=row["added_at"] or now_iso,
                )
        conn.commit()
    return {"status": "ok", "deleted_playlist_id": playlist_id}


@router.delete("/playlists/{playlist_id}/tracks/{item_id}")
def remove_track_from_playlist(playlist_id: int, item_id: int):
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        pl_row = conn.execute("SELECT id, is_system FROM playlists WHERE id = ?;", (playlist_id,)).fetchone()
        if not pl_row:
            raise HTTPException(status_code=404, detail="找不到指定的播放清單")
        item_row = conn.execute(
            "SELECT id, release_id, track_index, added_at FROM playlist_tracks WHERE id = ? AND playlist_id = ?;",
            (item_id, playlist_id),
        ).fetchone()
        if not item_row:
            raise HTTPException(status_code=404, detail="找不到指定的播放清單項目")
        release_id = int(item_row["release_id"])
        track_index = int(item_row["track_index"])

        if pl_row["is_system"]:
            rel_row = _fetch_release_for_star(conn, release_id)
            _apply_track_star_update(conn, rel_row, track_index, explicit_starred=False, commit=False)
        else:
            conn.execute("DELETE FROM playlist_tracks WHERE id = ?;", (item_id,))
            compact_playlist_positions(conn, playlist_id)
            rel_row = conn.execute(
                "SELECT title, stream_url, entity_id, tracks_json, is_starred FROM releases WHERE id = ?;",
                (release_id,),
            ).fetchone()
            tracks = parse_release_tracks(rel_row) if rel_row else []
            if 0 <= track_index < len(tracks) and isinstance(tracks[track_index], dict) and bool(tracks[track_index].get("is_starred")):
                enforce_track_uncategorized_invariant(
                    conn,
                    release_id,
                    track_index,
                    is_starred=True,
                    track_obj=tracks[track_index],
                    added_at=item_row["added_at"] or now_iso,
                )
        conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?;", (now_iso, playlist_id))
        conn.commit()

        track_count, playable_track_count = _get_single_playlist_counts(conn, playlist_id)
        playlist_map = get_track_playlist_map(conn, [release_id])
        remaining_ids = playlist_map.get((release_id, track_index), [])

    return {
        "status": "ok",
        "playlist_id": playlist_id,
        "removed_item_id": item_id,
        "release_id": release_id,
        "track_index": track_index,
        "track_count": track_count,
        "playable_track_count": playable_track_count,
        "remaining_playlist_ids": remaining_ids,
    }


@router.put("/playlists/{playlist_id}/tracks/order")
def reorder_playlist_tracks(playlist_id: int, payload: PlaylistReorderRequest):
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        pl_row = conn.execute("SELECT id FROM playlists WHERE id = ?;", (playlist_id,)).fetchone()
        if not pl_row:
            raise HTTPException(status_code=404, detail="找不到指定的播放清單")

        existing_rows = conn.execute(
            "SELECT id FROM playlist_tracks WHERE playlist_id = ?;",
            (playlist_id,),
        ).fetchall()
        existing_ids = {int(r["id"]) for r in existing_rows}
        requested = [int(x) for x in payload.item_ids]
        if len(requested) != len(existing_ids) or len(set(requested)) != len(existing_ids) or set(requested) != existing_ids:
            raise HTTPException(status_code=400, detail="排序清單必須完整包含此播放清單所有曲目且不可重複")

        for pos, item_id in enumerate(requested):
            conn.execute(
                "UPDATE playlist_tracks SET position = ? WHERE id = ? AND playlist_id = ?;",
                (pos, item_id, playlist_id),
            )
        conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?;", (now_iso, playlist_id))
        conn.commit()

    return {"status": "ok", "playlist_id": playlist_id, "item_ids": requested}


@router.post("/playlists/{playlist_id}/tracks", status_code=201)
def add_track_to_playlist(playlist_id: int, payload: PlaylistTrackAddRequest):
    with get_db_connection() as conn:
        pl_row = conn.execute(
            "SELECT id, name, is_system FROM playlists WHERE id = ?;",
            (playlist_id,),
        ).fetchone()
        if not pl_row:
            raise HTTPException(status_code=404, detail="找不到指定的播放清單")
        if bool(pl_row["is_system"]):
            raise HTTPException(status_code=400, detail="系統預設「未分類」清單由系統自動管理，請直接收藏單曲或指派至自訂清單")

        rel_row = _fetch_release_for_star(conn, payload.release_id)
        tracks = parse_release_tracks(rel_row)
        if len(tracks) == 0:
            raise HTTPException(status_code=400, detail="此發行無曲目資料，無法加入播放清單")
        if payload.track_index < 0 or payload.track_index >= len(tracks):
            raise HTTPException(status_code=404, detail="Track index out of range")

        dup = conn.execute(
            "SELECT id FROM playlist_tracks WHERE playlist_id = ? AND release_id = ? AND track_index = ?;",
            (playlist_id, payload.release_id, payload.track_index),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"此單曲已在「{pl_row['name']}」中")

        # ADR 0008: Adding a Track to a custom Playlist ensures Starred=true and evicts it from Uncategorized.
        star_result = _apply_track_star_update(
            conn,
            rel_row,
            payload.track_index,
            explicit_starred=True,
            tracks=tracks,
            commit=False,
        )

        max_pos_row = conn.execute(
            "SELECT COALESCE(MAX(position), -1) AS max_pos FROM playlist_tracks WHERE playlist_id = ?;",
            (playlist_id,),
        ).fetchone()
        next_pos = int(max_pos_row["max_pos"]) + 1
        target_track = tracks[payload.track_index] if isinstance(tracks[payload.track_index], dict) else {}
        now_iso = get_now_iso()
        cur = conn.execute(
            """INSERT INTO playlist_tracks (
                   playlist_id, release_id, track_index,
                   track_entity_id, track_num, track_title,
                   position, added_at
               )
               VALUES (?, ?, ?, ?, ?, ?, ?, ?);""",
            (
                playlist_id,
                payload.release_id,
                payload.track_index,
                str(target_track.get("entity_id") or ""),
                int(target_track.get("track_num") or (payload.track_index + 1)),
                str(target_track.get("title") or ""),
                next_pos,
                now_iso,
            ),
        )
        item_id = int(cur.lastrowid)
        enforce_track_uncategorized_invariant(
            conn,
            payload.release_id,
            payload.track_index,
            is_starred=True,
            track_obj=target_track,
            added_at=now_iso,
        )
        conn.execute(
            "UPDATE playlists SET updated_at = ? WHERE id = ?;",
            (now_iso, playlist_id),
        )
        conn.commit()

        track_count, playable_track_count = _get_single_playlist_counts(conn, playlist_id)
        playlist_map = get_track_playlist_map(conn, [payload.release_id])
        enriched_tracks = _attach_playlist_ids_to_tracks(star_result["tracks"], payload.release_id, playlist_map)

    return {
        "status": "ok",
        "playlist_id": playlist_id,
        "playlist_name": pl_row["name"],
        "item_id": item_id,
        "position": next_pos,
        "track_count": track_count,
        "playable_track_count": playable_track_count,
        "release_id": payload.release_id,
        "track_index": payload.track_index,
        "track_is_starred": star_result["track_is_starred"],
        "is_starred": star_result["is_starred"],
        "starred_track_count": star_result["starred_track_count"],
        "is_listened": star_result["is_listened"],
        "tracks": enriched_tracks,
    }


@router.put("/releases/{release_id}/tracks/{track_index}/playlists")
def set_track_custom_playlists(release_id: int, track_index: int, payload: TrackPlaylistsSetRequest):
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        uncat_id = ensure_uncategorized_playlist(conn)
        rel_row = _fetch_release_for_star(conn, release_id)
        tracks = parse_release_tracks(rel_row)
        if len(tracks) == 0:
            raise HTTPException(status_code=400, detail="此發行無曲目資料，無法指派播放清單")
        if track_index < 0 or track_index >= len(tracks):
            raise HTTPException(status_code=404, detail="Track index out of range")

        desired_custom_ids = sorted({int(pid) for pid in (payload.playlist_ids or []) if int(pid) != uncat_id})
        if desired_custom_ids:
            placeholders = ",".join("?" for _ in desired_custom_ids)
            valid_rows = conn.execute(
                f"SELECT id FROM playlists WHERE is_system = 0 AND id IN ({placeholders});",
                desired_custom_ids,
            ).fetchall()
            valid_set = {int(r["id"]) for r in valid_rows}
            if valid_set != set(desired_custom_ids):
                raise HTTPException(status_code=404, detail="包含無效的自訂播放清單 ID")

        star_result = _apply_track_star_update(
            conn,
            rel_row,
            track_index,
            explicit_starred=True,
            tracks=tracks,
            commit=False,
        )
        target_track = tracks[track_index] if isinstance(tracks[track_index], dict) else {}

        existing_custom_rows = conn.execute(
            """SELECT pt.id, pt.playlist_id, pt.added_at
               FROM playlist_tracks pt
               JOIN playlists p ON p.id = pt.playlist_id
               WHERE pt.release_id = ? AND pt.track_index = ? AND p.is_system = 0;""",
            (release_id, track_index),
        ).fetchall()
        existing_custom_map = {int(r["playlist_id"]): r for r in existing_custom_rows}
        desired_set = set(desired_custom_ids)

        earliest_added = None
        for r in existing_custom_rows:
            if r["added_at"] and (earliest_added is None or r["added_at"] < earliest_added):
                earliest_added = r["added_at"]

        # Remove unchecked custom playlists
        for pid, row in existing_custom_map.items():
            if pid not in desired_set:
                conn.execute("DELETE FROM playlist_tracks WHERE id = ?;", (row["id"],))
                compact_playlist_positions(conn, pid)
                conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?;", (now_iso, pid))

        # Add newly checked custom playlists
        for pid in desired_custom_ids:
            if pid not in existing_custom_map:
                max_pos_row = conn.execute(
                    "SELECT COALESCE(MAX(position), -1) AS max_pos FROM playlist_tracks WHERE playlist_id = ?;",
                    (pid,),
                ).fetchone()
                next_pos = int(max_pos_row["max_pos"]) + 1
                conn.execute(
                    """INSERT INTO playlist_tracks (
                           playlist_id, release_id, track_index,
                           track_entity_id, track_num, track_title,
                           position, added_at
                       )
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?);""",
                    (
                        pid,
                        release_id,
                        track_index,
                        str(target_track.get("entity_id") or ""),
                        int(target_track.get("track_num") or (track_index + 1)),
                        str(target_track.get("title") or ""),
                        next_pos,
                        now_iso,
                    ),
                )
                conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?;", (now_iso, pid))

        enforce_track_uncategorized_invariant(
            conn,
            release_id,
            track_index,
            is_starred=True,
            track_obj=target_track,
            added_at=earliest_added or now_iso,
        )
        conn.commit()

        playlist_map = get_track_playlist_map(conn, [release_id])
        enriched_tracks = _attach_playlist_ids_to_tracks(star_result["tracks"], release_id, playlist_map)

    return {
        "status": "ok",
        "release_id": release_id,
        "track_index": track_index,
        "track_is_starred": True,
        "is_starred": star_result["is_starred"],
        "starred_track_count": star_result["starred_track_count"],
        "is_listened": star_result["is_listened"],
        "custom_playlist_ids": desired_custom_ids,
        "playlist_ids": playlist_map.get((release_id, track_index), []),
        "tracks": enriched_tracks,
    }


@router.put("/releases/{release_id}/playlists")
def batch_update_release_playlists(release_id: int, payload: ReleaseBatchPlaylistsRequest):
    """ADR 0009: Atomic Release-level tri-state playlist curation preserving ADR 0008 partition & ADR 0005 selective Listened promotion."""
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        uncat_id = ensure_uncategorized_playlist(conn)
        rel_row = _fetch_release_for_star(conn, release_id)
        tracks = parse_release_tracks(rel_row)
        if len(tracks) == 0:
            raise HTTPException(status_code=400, detail="此發行無曲目資料，無法批次管理播放清單")

        raw_add = [int(pid) for pid in (payload.add_playlist_ids or [])]
        raw_rem = [int(pid) for pid in (payload.remove_playlist_ids or [])]
        if uncat_id in raw_add or uncat_id in raw_rem:
            raise HTTPException(
                status_code=400,
                detail="系統預設「未分類」清單不可直接以自訂清單 ID 批次指派，請改用 set_uncategorized",
            )
        add_ids = sorted(set(raw_add))
        rem_ids = sorted(set(raw_rem))
        add_set = set(add_ids)
        rem_set = set(rem_ids)
        if add_set & rem_set:
            raise HTTPException(status_code=400, detail="加入與移出的播放清單 ID 不可重疊")

        all_target_ids = sorted(add_set | rem_set)
        if all_target_ids:
            placeholders = ",".join("?" for _ in all_target_ids)
            valid_rows = conn.execute(
                f"SELECT id FROM playlists WHERE is_system = 0 AND id IN ({placeholders});",
                all_target_ids,
            ).fetchall()
            valid_set = {int(r["id"]) for r in valid_rows}
            if valid_set != set(all_target_ids):
                raise HTTPException(status_code=404, detail="包含無效的自訂播放清單 ID")

        prev_single_starred = len(tracks) == 1 and bool(tracks[0].get("is_starred"))
        updated_tracks = [
            {k: v for k, v in tr.items() if k != "playlist_ids"} if isinstance(tr, dict) else {}
            for tr in tracks
        ]
        touched_playlist_ids: set[int] = set()
        removed_playlist_ids: set[int] = set()

        if payload.unstar_all:
            for idx, tr in enumerate(updated_tracks):
                tr["is_starred"] = False
                for pid in remove_track_from_all_playlists(conn, release_id, idx):
                    removed_playlist_ids.add(int(pid))
                    touched_playlist_ids.add(int(pid))
        else:
            existing_custom_rows = conn.execute(
                """SELECT pt.id, pt.playlist_id, pt.track_index, pt.added_at
                   FROM playlist_tracks pt
                   JOIN playlists p ON p.id = pt.playlist_id
                   WHERE pt.release_id = ? AND p.is_system = 0;""",
                (release_id,),
            ).fetchall()

            if payload.set_uncategorized:
                earliest_by_track: dict[int, str] = {}
                for r in existing_custom_rows:
                    tidx = int(r["track_index"])
                    pid = int(r["playlist_id"])
                    conn.execute("DELETE FROM playlist_tracks WHERE id = ?;", (r["id"],))
                    removed_playlist_ids.add(pid)
                    touched_playlist_ids.add(pid)
                    if r["added_at"] and (tidx not in earliest_by_track or r["added_at"] < earliest_by_track[tidx]):
                        earliest_by_track[tidx] = r["added_at"]
                for pid in touched_playlist_ids:
                    compact_playlist_positions(conn, pid)
                    conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?;", (now_iso, pid))
                for idx, tr in enumerate(updated_tracks):
                    tr["is_starred"] = True
                    enforce_track_uncategorized_invariant(
                        conn,
                        release_id,
                        idx,
                        is_starred=True,
                        track_obj=tr,
                        added_at=earliest_by_track.get(idx) or now_iso,
                    )
            else:
                existing_by_track: dict[int, dict[int, object]] = {}
                for r in existing_custom_rows:
                    existing_by_track.setdefault(int(r["track_index"]), {})[int(r["playlist_id"])] = r

                for idx, tr in enumerate(updated_tracks):
                    was_starred = bool(tr.get("is_starred"))
                    cur_map = existing_by_track.get(idx, {})
                    earliest_added = None
                    for r in cur_map.values():
                        if r["added_at"] and (earliest_added is None or r["added_at"] < earliest_added):
                            earliest_added = r["added_at"]

                    # Remove requested custom playlists
                    for pid in rem_ids:
                        if pid in cur_map:
                            conn.execute("DELETE FROM playlist_tracks WHERE id = ?;", (cur_map[pid]["id"],))
                            removed_playlist_ids.add(pid)
                            touched_playlist_ids.add(pid)

                    # Add requested custom playlists
                    for pid in add_ids:
                        if pid not in cur_map:
                            max_pos_row = conn.execute(
                                "SELECT COALESCE(MAX(position), -1) AS max_pos FROM playlist_tracks WHERE playlist_id = ?;",
                                (pid,),
                            ).fetchone()
                            next_pos = int(max_pos_row["max_pos"]) + 1
                            conn.execute(
                                """INSERT INTO playlist_tracks (
                                       playlist_id, release_id, track_index,
                                       track_entity_id, track_num, track_title,
                                       position, added_at
                                   )
                                   VALUES (?, ?, ?, ?, ?, ?, ?, ?);""",
                                (
                                    pid,
                                    release_id,
                                    idx,
                                    str(tr.get("entity_id") or ""),
                                    int(tr.get("track_num") or (idx + 1)),
                                    str(tr.get("title") or ""),
                                    next_pos,
                                    now_iso,
                                ),
                            )
                            touched_playlist_ids.add(pid)

                    # Key invariant: adding playlists stars all tracks; remove-only NEVER stars previously unstarred tracks
                    next_starred = True if add_ids else was_starred
                    tr["is_starred"] = next_starred
                    if next_starred:
                        enforce_track_uncategorized_invariant(
                            conn,
                            release_id,
                            idx,
                            is_starred=True,
                            track_obj=tr,
                            added_at=earliest_added or now_iso,
                        )

                for pid in touched_playlist_ids:
                    compact_playlist_positions(conn, pid)
                    conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?;", (now_iso, pid))

        starred_count = compute_starred_track_count(updated_tracks)
        derived_release_starred = 1 if starred_count > 0 else 0
        new_listened = rel_row["is_listened"]
        if len(updated_tracks) == 1 and not prev_single_starred and bool(updated_tracks[0].get("is_starred")):
            new_listened = 1

        conn.execute(
            """UPDATE releases
               SET tracks_json = ?, is_starred = ?, is_listened = ?, updated_at = ?
               WHERE id = ?;""",
            (json.dumps(updated_tracks, ensure_ascii=False), derived_release_starred, new_listened, now_iso, release_id),
        )
        conn.commit()
        playlist_map = get_track_playlist_map(conn, [release_id])
        enriched_tracks = _attach_playlist_ids_to_tracks(updated_tracks, release_id, playlist_map)

    return {
        "status": "ok",
        "release_id": release_id,
        "is_starred": derived_release_starred,
        "starred_track_count": starred_count,
        "is_listened": new_listened,
        "removed_playlist_ids": sorted(removed_playlist_ids),
        "tracks": enriched_tracks,
    }


@router.patch("/releases/{release_id}/tracks/{track_index}/star")
def toggle_track_star(release_id: int, track_index: int, payload: TrackStarRequest | None = None):
    with get_db_connection() as conn:
        row = _fetch_release_for_star(conn, release_id)
        explicit = payload.is_starred if payload is not None else None
        return _apply_track_star_update(conn, row, track_index, explicit_starred=explicit)


@router.patch("/releases/{release_id}/star")
def toggle_star(release_id: int):
    with get_db_connection() as conn:
        row = _fetch_release_for_star(conn, release_id)
        tracks = parse_release_tracks(row)
        if len(tracks) == 1:
            return _apply_track_star_update(conn, row, 0, tracks=tracks)
        raise HTTPException(
            status_code=400,
            detail="收藏已改為單曲層級，請改用單曲收藏端點 /api/releases/{id}/tracks/{track_index}/star",
        )

@router.post("/releases/bulk-listened")
def bulk_listened(payload: BulkListenedRequest):
    now_iso = get_now_iso()
    with get_db_connection() as conn:
        if payload.release_ids:
            placeholders = ",".join("?" for _ in payload.release_ids)
            conn.execute(
                f"UPDATE releases SET is_listened = 1, updated_at = ? WHERE id IN ({placeholders});",
                [now_iso] + payload.release_ids
            )
        elif payload.iso_week:
            conn.execute(
                "UPDATE releases SET is_listened = 1, updated_at = ? WHERE iso_week = ?;",
                (now_iso, payload.iso_week)
            )
        conn.commit()
    return {"status": "ok"}


def format_key_for_export(key_code: str | None, key_notation: str) -> str:
    if not key_code:
        return ""
    norm = str(key_code).strip().upper()
    if key_notation == "musical":
        return CAMELOT_TO_MUSICAL.get(norm, norm)
    return norm


def format_duration_for_export(duration_sec) -> str:
    if duration_sec is None:
        return ""
    try:
        val = float(duration_sec)
    except (TypeError, ValueError):
        return ""
    if val <= 0:
        return ""
    total = int(round(val))
    return f"{total // 60}:{total % 60:02d}"


CSV_EXPORT_HEADERS = [
    "Playlist",
    "ISO Week",
    "Artist",
    "Release",
    "Track #",
    "Track Title",
    "BPM",
    "Primary Key",
    "Alt Key",
    "Duration",
    "Listened",
    "Bandcamp URL",
    "First Synced At",
    "Source",
]


def _build_csv_track_row(rel_dict: dict, tr: dict, idx: int, single_track: bool, notation: str, playlist_name: str = "") -> list:
    track_num = tr.get("track_num") or (idx + 1)
    bpm = tr.get("bpm")
    if bpm is None and single_track and rel_dict.get("bpm") is not None:
        bpm = rel_dict["bpm"]
    k1 = tr.get("key1")
    if not k1 and single_track and rel_dict.get("key"):
        k1 = rel_dict["key"]
    k2 = None if tr.get("key_locked") else tr.get("key2")
    listened_text = "Yes" if rel_dict.get("is_listened") else "No"
    release_source = normalize_release_source(rel_dict.get("source"))
    return [
        playlist_name,
        rel_dict["iso_week"],
        rel_dict["artist"],
        rel_dict["title"],
        track_num,
        tr.get("title") or "",
        bpm if bpm is not None else "",
        format_key_for_export(k1, notation),
        format_key_for_export(k2, notation),
        format_duration_for_export(tr.get("duration")),
        listened_text,
        rel_dict["url"],
        rel_dict["first_synced_at"],
        release_source,
    ]


def _build_playlist_csv_content_disposition(playlist_name: str, playlist_id: int, date_str: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(playlist_name or "").strip())
    cleaned = re.sub(r"[\s_]+", "_", cleaned).strip("_.-")[:50]
    utf8_slug = cleaned or f"playlist_{playlist_id}"
    ascii_only = re.sub(r"[^A-Za-z0-9_-]+", "_", utf8_slug).strip("_.-")
    ascii_slug = ascii_only or f"playlist_{playlist_id}"
    ascii_filename = f"bandcamp_playlist_{ascii_slug}_{date_str}.csv"
    utf8_filename = f"bandcamp_playlist_{utf8_slug}_{date_str}.csv"
    return f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{quote(utf8_filename)}"


@router.get("/export/csv")
def export_csv(
    filter: str = "starred",
    key_notation: str = Query(default="camelot"),
    playlist_id: int | None = Query(default=None),
    playlist_ids: str | None = Query(default=None),
):
    notation = (key_notation or "camelot").strip().lower()
    if notation not in ("camelot", "musical"):
        raise HTTPException(status_code=422, detail="key_notation 必須為 'camelot' 或 'musical'")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CSV_EXPORT_HEADERS)
    date_str = datetime.now().strftime("%Y%m%d")

    if playlist_ids is not None or playlist_id is not None:
        ordered_pids: list[int] = []
        if playlist_ids is not None:
            raw_parts = [p.strip() for p in str(playlist_ids).split(",") if p.strip()]
            if not raw_parts:
                raise HTTPException(status_code=400, detail="請至少勾選一份播放清單")
            seen_pids: set[int] = set()
            for part in raw_parts:
                try:
                    pid = int(part)
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"無效的播放清單 ID: {part}")
                if pid not in seen_pids:
                    seen_pids.add(pid)
                    ordered_pids.append(pid)
            empty_msg = "勾選的播放清單尚無單曲可匯出"
        else:
            ordered_pids = [int(playlist_id)]
            empty_msg = "此播放清單尚無單曲可匯出"

        total_rows = 0
        single_detail = None
        with get_db_connection() as conn:
            for pid in ordered_pids:
                detail = _build_playlist_detail_payload(conn, pid)
                if len(ordered_pids) == 1:
                    single_detail = detail
                pl_name = detail["playlist"]["name"]
                for item in detail["items"]:
                    rel_dict = item["release"]
                    tr = item["track"] if isinstance(item.get("track"), dict) else {}
                    tidx = int(item["track_index"])
                    single_track = len(rel_dict.get("tracks") or []) == 1
                    writer.writerow(_build_csv_track_row(rel_dict, tr, tidx, single_track, notation, playlist_name=pl_name))
                    total_rows += 1

        if total_rows == 0:
            raise HTTPException(status_code=400, detail=empty_msg)

        output.seek(0)
        if single_detail is not None:
            cd_header = _build_playlist_csv_content_disposition(single_detail["playlist"]["name"], ordered_pids[0], date_str)
        else:
            cd_header = f"attachment; filename=bandcamp_playlists_{len(ordered_pids)}lists_{date_str}.csv"
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode("utf-8-sig")),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": cd_header},
        )

    with get_db_connection() as conn:
        pl_name_map = {
            int(pr["id"]): pr["name"]
            for pr in conn.execute("SELECT id, name FROM playlists;").fetchall()
        }
        sql = "SELECT * FROM releases"
        if filter == "starred":
            sql += " WHERE is_starred = 1"
        sql += " ORDER BY iso_week DESC, id DESC;"
        rel_rows = conn.execute(sql).fetchall()
        rel_ids = [int(r["id"]) for r in rel_rows]
        playlist_map = get_track_playlist_map(conn, rel_ids)

        for r in rel_rows:
            rel_dict = dict(r)
            rid = int(rel_dict["id"])
            tracks = parse_release_tracks(rel_dict)
            has_playable = any(isinstance(t, dict) and bool(t.get("stream_url")) for t in tracks)
            listened_text = "Yes" if rel_dict["is_listened"] else "No"
            release_source = normalize_release_source(rel_dict.get("source"))

            if filter == "starred":
                indexed_tracks = [
                    (idx, t) for idx, t in enumerate(tracks)
                    if isinstance(t, dict) and bool(t.get("is_starred"))
                ]
                if not indexed_tracks:
                    continue
            else:
                if not has_playable:
                    writer.writerow([
                        "",
                        rel_dict["iso_week"],
                        rel_dict["artist"],
                        rel_dict["title"],
                        "",
                        "(No preview tracks)",
                        rel_dict["bpm"] if rel_dict["bpm"] is not None else "",
                        format_key_for_export(rel_dict["key"], notation),
                        "",
                        "",
                        listened_text,
                        rel_dict["url"],
                        rel_dict["first_synced_at"],
                        release_source,
                    ])
                    continue
                indexed_tracks = [
                    (idx, t) for idx, t in enumerate(tracks) if isinstance(t, dict)
                ]

            indexed_tracks.sort(key=lambda pair: (int(pair[1].get("track_num") or (pair[0] + 1)), pair[0]))
            single_track = len(tracks) == 1

            for idx, tr in indexed_tracks:
                pids = playlist_map.get((rid, idx), [])
                if filter == "starred" and pids:
                    for pid in pids:
                        writer.writerow(_build_csv_track_row(rel_dict, tr, idx, single_track, notation, playlist_name=pl_name_map.get(pid, "")))
                else:
                    pl_label = ", ".join(pl_name_map[pid] for pid in pids if pid in pl_name_map)
                    writer.writerow(_build_csv_track_row(rel_dict, tr, idx, single_track, notation, playlist_name=pl_label))

    output.seek(0)
    filename = f"bandcamp_{filter}_{date_str}.csv"
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.post("/database/reset")
def reset_db(payload: ResetRequest):
    if payload.confirmation.strip() != "RESET":
        raise HTTPException(status_code=400, detail="請手動輸入 RESET 確認重設。")
    backup_name = backup_and_reset_database()
    return {"status": "ok", "backup": backup_name}


@router.patch("/releases/{release_id}/bpm")
def update_bpm(release_id: int, payload: BpmUpdateRequest):
    payload.validate_bpm_range()
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, title, stream_url, entity_id, tracks_json, key FROM releases WHERE id = ?;",
            (release_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Release not found")
        now_iso = get_now_iso()
        row_dict = dict(row) if hasattr(row, "keys") else {}
        tracks = parse_release_tracks(row_dict)
        if tracks:
            t0 = dict(tracks[0])
            t0["bpm"] = payload.bpm
            t0["bpm_locked"] = payload.bpm is not None
            if payload.bpm is not None:
                t0["bpm_confidence"] = "high"
                t0["analyzed_at"] = now_iso
            t0["analysis_status"] = to_persisted_analysis_status(compute_track_completeness(t0))
            tracks[0] = t0
            conn.execute(
                "UPDATE releases SET bpm = ?, tracks_json = ?, updated_at = ? WHERE id = ?;",
                (payload.bpm, json.dumps(tracks, ensure_ascii=False), now_iso, release_id),
            )
        else:
            conn.execute("UPDATE releases SET bpm = ?, updated_at = ? WHERE id = ?;", (payload.bpm, now_iso, release_id))
        conn.commit()
    completeness = compute_release_completeness(tracks, legacy_bpm=payload.bpm, legacy_key=row_dict.get("key"))
    return {"status": "ok", "id": release_id, "bpm": payload.bpm, "completeness": completeness}


def _apply_guarded_track_fields(track: dict, payload: TrackAnalysisUpdateRequest, fields_set: set[str], respect_locks: bool):
    if "bpm_locked" in fields_set and payload.bpm_locked is not None and not respect_locks:
        track["bpm_locked"] = bool(payload.bpm_locked)
    if "key_locked" in fields_set and payload.key_locked is not None and not respect_locks:
        track["key_locked"] = bool(payload.key_locked)

    guarded_specs = (
        ("bpm", "bpm_locked", lambda v: v),
        ("bpm_confidence", "bpm_locked", lambda v: v),
        ("key1", "key_locked", lambda v: v.strip().upper() if v else None),
        ("key1_confidence", "key_locked", lambda v: v),
        ("key2", "key_locked", lambda v: v.strip().upper() if v else None),
        ("key2_confidence", "key_locked", lambda v: v),
    )
    for field_name, lock_flag, transform in guarded_specs:
        if field_name in fields_set and not (respect_locks and track.get(lock_flag)):
            track[field_name] = transform(getattr(payload, field_name))


@router.patch("/releases/{release_id}/tracks/{track_index}/analysis")
def update_track_analysis(release_id: int, track_index: int, payload: TrackAnalysisUpdateRequest):
    payload.validate_payload()
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, title, stream_url, entity_id, tracks_json, bpm, key FROM releases WHERE id = ?;",
            (release_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Release not found")

        tracks = parse_release_tracks(row)

        if track_index < 0 or track_index >= len(tracks):
            raise HTTPException(status_code=404, detail="Track not found")

        track = {k: v for k, v in tracks[track_index].items() if k != "playlist_ids"} if isinstance(tracks[track_index], dict) else {}
        fields_set = payload.model_fields_set
        respect_locks = payload.is_auto and not payload.force_override
        _apply_guarded_track_fields(track, payload, fields_set, respect_locks)

        if "waveform" in fields_set:
            track["waveform"] = payload.waveform
        if "analysis_error" in fields_set:
            track["analysis_error"] = payload.analysis_error
        if "analysis_status" in fields_set and payload.analysis_status is not None:
            track["analysis_status"] = payload.analysis_status
        else:
            track["analysis_status"] = to_persisted_analysis_status(compute_track_completeness(track))

        now_iso = get_now_iso()
        track["analyzed_at"] = now_iso
        tracks[track_index] = track

        preferred = track_index if (not payload.is_auto and (track.get("bpm") is not None or track.get("key1"))) else None
        rep_bpm, rep_key = pick_representative_track_meta(tracks, preferred_idx=preferred)
        next_release_bpm = rep_bpm if rep_bpm is not None else row["bpm"]
        next_release_key = rep_key if rep_key is not None else row["key"]

        conn.execute(
            """UPDATE releases
               SET tracks_json = ?,
                   bpm = ?,
                   key = ?,
                   updated_at = ?
               WHERE id = ?;""",
            (json.dumps(tracks, ensure_ascii=False), next_release_bpm, next_release_key, now_iso, release_id),
        )
        conn.commit()
        playlist_map = get_track_playlist_map(conn, [release_id])

    response_track = dict(track)
    response_track["playlist_ids"] = list(playlist_map.get((release_id, track_index), []))
    completeness = compute_release_completeness(tracks, legacy_bpm=next_release_bpm, legacy_key=next_release_key)
    return {
        "status": "ok",
        "id": release_id,
        "track_index": track_index,
        "track": response_track,
        "release_bpm": next_release_bpm,
        "release_key": next_release_key,
        "completeness": completeness,
    }


async def _refresh_release_stream_preserving_cache(release_id: int) -> dict | None:
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, url, title, artist, stream_url, tracks_json, is_starred FROM releases WHERE id = ?;",
            (release_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        rel_url = row["url"]
        existing_stream_url = row["stream_url"] or ""
        existing_tracks_json = row["tracks_json"]

    meta = await scrape_bandcamp_metadata(rel_url)
    if not meta:
        return None

    fresh_raw_json = meta.get("tracks_json", "[]")
    fresh_parsed = parse_tracks_list(fresh_raw_json)

    stream_url = meta.get("stream_url", "") or existing_stream_url
    cover_image_url = meta.get("cover_image_url", "")
    fresh_release_date = (meta.get("release_date") or "").strip()
    now_iso = get_now_iso()

    if fresh_parsed:
        merged_tracks, merged_tracks_json, derived_starred = merge_tracks_json_preserving_metadata(
            existing_tracks_json,
            fresh_raw_json,
        )
        with get_db_connection() as conn:
            conn.execute("""
                UPDATE releases
                SET stream_url = ?,
                    tracks_json = ?,
                    is_starred = ?,
                    cover_image_url = CASE WHEN ? != '' THEN ? ELSE cover_image_url END,
                    release_date = CASE WHEN ? != '' THEN ? ELSE release_date END,
                    updated_at = ?
                WHERE id = ?;
            """, (stream_url, merged_tracks_json, derived_starred, cover_image_url, cover_image_url, fresh_release_date, fresh_release_date, now_iso, release_id))
            reconcile_playlist_tracks_for_release(conn, release_id, merged_tracks)
            conn.commit()
            playlist_map = get_track_playlist_map(conn, [release_id])
        enriched_tracks = _attach_playlist_ids_to_tracks(merged_tracks, release_id, playlist_map)
        return {
            "stream_url": stream_url,
            "tracks": enriched_tracks,
            "tracks_json": merged_tracks_json,
        }

    # Guard against fallback/empty scrapes wiping existing tracks, stars, analysis, or playlist references
    existing_tracks = parse_tracks_list(existing_tracks_json)
    with get_db_connection() as conn:
        playlist_map = get_track_playlist_map(conn, [release_id])
    enriched_tracks = _attach_playlist_ids_to_tracks(existing_tracks, release_id, playlist_map)
    return {
        "stream_url": stream_url,
        "tracks": enriched_tracks,
        "tracks_json": existing_tracks_json or "[]",
    }


@router.post("/releases/{release_id}/refresh-stream")
async def refresh_stream(release_id: int):
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id FROM releases WHERE id = ?;", (release_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Release not found")

    refreshed = await _refresh_release_stream_preserving_cache(release_id)
    if not refreshed:
        raise HTTPException(status_code=502, detail="無法自 Bandcamp 擷取最新串流資料")

    return {
        "status": "ok",
        "id": release_id,
        "stream_url": refreshed["stream_url"],
        "tracks": refreshed["tracks"]
    }


@router.get("/releases/backfill-dates/stream")
async def backfill_release_dates_stream():
    async def _stream():
        if BACKFILL_DATE_LOCK.locked():
            yield f"data: {json.dumps({'status': 'conflict', 'message': '歷史發行日期回填已在執行中'})}\n\n"
            return

        async with BACKFILL_DATE_LOCK:
            with get_db_connection() as conn:
                rows = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT id, url, title, artist, stream_url, tracks_json, is_starred
                           FROM releases
                           WHERE (release_date IS NULL OR release_date = '')
                           ORDER BY iso_week DESC, id DESC;"""
                    ).fetchall()
                ]

            candidates = [
                r for r in rows
                if r.get("url") and not is_fallback_scrape_meta({
                    "title": r.get("title"),
                    "artist": r.get("artist"),
                    "stream_url": r.get("stream_url"),
                })
            ]
            total = len(candidates)
            if total == 0:
                yield f"data: {json.dumps({'status': 'complete', 'updated': 0, 'skipped': 0, 'total': 0, 'message': '所有發行皆已有發行日期，無須補齊'})}\n\n"
                return

            updated = 0
            skipped = 0
            yield f"data: {json.dumps({'status': 'start', 'current': 0, 'total': total, 'updated': 0, 'skipped': 0, 'message': f'準備補齊 {total} 部歷史發行之發行日期...'})}\n\n"

            for idx, rel_row in enumerate(candidates, start=1):
                if idx > 1:
                    lo, hi = BACKFILL_DATE_JITTER_RANGE
                    if hi > 0:
                        await asyncio.sleep(random.uniform(max(0.0, lo), max(lo, hi)))

                try:
                    meta = await scrape_bandcamp_metadata(rel_row["url"], raise_on_rate_limit=True)
                except BandcampRateLimitError:
                    msg = f"遇到 Bandcamp HTTP 429 限速，已安全暫停（本次已補齊 {updated} 部、略過 {skipped} 部）"
                    yield f"data: {json.dumps({'status': 'rate_limited', 'current': idx - 1, 'total': total, 'updated': updated, 'skipped': skipped, 'message': msg})}\n\n"
                    return

                rel_date = (meta.get("release_date") or "").strip() if isinstance(meta, dict) else ""
                if not meta or is_fallback_scrape_meta(meta) or not rel_date:
                    skipped += 1
                    yield f"data: {json.dumps({'status': 'progress', 'current': idx, 'total': total, 'updated': updated, 'skipped': skipped, 'message': f'正在處理 ({idx}/{total}) · 已補齊 {updated} 部'})}\n\n"
                    continue

                now_iso = get_now_iso()
                fresh_raw_json = meta.get("tracks_json") or "[]"
                fresh_parsed = parse_tracks_list(fresh_raw_json)
                with get_db_connection() as conn:
                    if fresh_parsed:
                        merged_tracks, merged_tracks_json, derived_starred = merge_tracks_json_preserving_metadata(
                            rel_row.get("tracks_json"),
                            fresh_raw_json,
                        )
                        conn.execute(
                            """UPDATE releases
                               SET release_date = ?, tracks_json = ?, is_starred = ?, updated_at = ?
                               WHERE id = ?;""",
                            (rel_date, merged_tracks_json, derived_starred, now_iso, rel_row["id"]),
                        )
                        reconcile_playlist_tracks_for_release(conn, int(rel_row["id"]), merged_tracks)
                    else:
                        conn.execute(
                            "UPDATE releases SET release_date = ?, updated_at = ? WHERE id = ?;",
                            (rel_date, now_iso, rel_row["id"]),
                        )
                    conn.commit()
                updated += 1
                yield f"data: {json.dumps({'status': 'progress', 'current': idx, 'total': total, 'updated': updated, 'skipped': skipped, 'message': f'正在處理 ({idx}/{total}) · 已補齊 {updated} 部'})}\n\n"

            done_msg = f"歷史發行日期補齊完成！共更新 {updated} 部（略過 {skipped} 部）"
            yield f"data: {json.dumps({'status': 'complete', 'current': total, 'total': total, 'updated': updated, 'skipped': skipped, 'message': done_msg})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


def _resolve_track_stream_url(stream_url: str | None, tracks: list[dict], track_index: int) -> str | None:
    if tracks and 0 <= track_index < len(tracks) and tracks[track_index].get("stream_url"):
        return tracks[track_index]["stream_url"]
    return stream_url


def _parse_byte_range(range_header: str, total_size: int) -> tuple[int, int] | None:
    if total_size <= 0:
        return None
    raw = (range_header or "").strip()
    m = re.match(r"^bytes=(\d*)-(\d*)$", raw)
    if not m:
        return None
    start_str, end_str = m.group(1), m.group(2)
    if not start_str and not end_str:
        return None
    if not start_str:
        suffix_len = int(end_str)
        if suffix_len <= 0:
            return None
        return max(0, total_size - suffix_len), total_size - 1
    start = int(start_str)
    if start >= total_size:
        return None
    if not end_str:
        return start, total_size - 1
    end = min(int(end_str), total_size - 1)
    if end < start:
        return None
    return start, end


@router.get("/releases/{release_id}/stream-proxy")
async def stream_proxy(release_id: int, request: Request, track_index: int = 0):
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, stream_url, tracks_json FROM releases WHERE id = ?;", (release_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Release not found")

    try:
        tracks = json.loads(row["tracks_json"] or "[]")
    except Exception:
        tracks = []

    target_url = _resolve_track_stream_url(row["stream_url"], tracks, track_index)
    if not target_url:
        raise HTTPException(status_code=404, detail="No audio stream available")

    async def fetch_upstream_bytes(url: str) -> tuple[int, dict, bytes]:
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
                async with client.stream("GET", url) as resp:
                    status_code = resp.status_code
                    headers = dict(resp.headers) if getattr(resp, "headers", None) else {}
                    if status_code >= 400:
                        return status_code, headers, b""
                    buf = bytearray()
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        buf.extend(chunk)
                    return status_code, headers, bytes(buf)
        except httpx.HTTPError:
            return 502, {}, b""

    status_code, resp_headers, audio_bytes = await fetch_upstream_bytes(target_url)

    # Upstream 403/410: Bandcamp signed stream URL expired -> refresh once transparently
    if status_code in (403, 410):
        refreshed = await _refresh_release_stream_preserving_cache(release_id)
        if refreshed:
            fresh_url = _resolve_track_stream_url(refreshed["stream_url"], refreshed["tracks"], track_index)
            if fresh_url:
                status_code, resp_headers, audio_bytes = await fetch_upstream_bytes(fresh_url)

    if status_code == 429:
        out_headers = {"Access-Control-Allow-Origin": "*"}
        retry_after = resp_headers.get("Retry-After") or resp_headers.get("retry-after")
        if retry_after:
            out_headers["Retry-After"] = str(retry_after)
        return Response(
            content=json.dumps({"detail": "Bandcamp rate limited"}),
            status_code=429,
            media_type="application/json",
            headers=out_headers,
        )

    if status_code >= 400:
        raise HTTPException(status_code=status_code, detail="Upstream stream fetch failed")

    total_len = len(audio_bytes)
    base_headers = {
        "Accept-Ranges": "bytes",
        "Access-Control-Allow-Origin": "*",
        "Cache-Control": "public, max-age=3600",
    }
    range_header = request.headers.get("range")
    if range_header:
        parsed = _parse_byte_range(range_header, total_len)
        if parsed is None:
            return Response(
                content=b"",
                status_code=416,
                headers={
                    **base_headers,
                    "Content-Range": f"bytes */{total_len}",
                },
            )
        start, end = parsed
        chunk = audio_bytes[start : end + 1]
        return Response(
            content=chunk,
            status_code=206,
            media_type="audio/mpeg",
            headers={
                **base_headers,
                "Content-Range": f"bytes {start}-{end}/{total_len}",
                "Content-Length": str(len(chunk)),
            },
        )

    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={
            **base_headers,
            "Content-Length": str(total_len),
        },
    )

