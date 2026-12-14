import io
import re
import csv
import json
import httpx
from datetime import datetime, timezone
from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel
from app.config import CREDENTIALS_PATH, TOKEN_PATH, DB_PATH  # noqa: F401 (patched by test fixtures)
from app.database import (
    backup_and_reset_database,
    build_synthetic_single_track,
    get_db_connection,
    merge_tracks_json_preserving_metadata,
    compute_starred_track_count,
    normalize_release_source,
)
from app.services.gmail_service import get_oauth_flow, get_credentials, disconnect_account
from app.services import bandcamp_auth_service
from app.services import bandcamp_feed_service
from app.services.sync_pipeline import run_sync_pipeline
from app.services.scraper_service import scrape_bandcamp_metadata

router = APIRouter(prefix="/api")

VALID_CAMELOT_RE = re.compile(r"^(?:[1-9]|1[0-2])[AB]$")
CAMELOT_TO_MUSICAL = {
    "1A": "Ab minor",  "1B": "B major",
    "2A": "Eb minor",  "2B": "F# major",
    "3A": "Bb minor",  "3B": "Db major",
    "4A": "F minor",   "4B": "Ab major",
    "5A": "C minor",   "5B": "Eb major",
    "6A": "G minor",   "6B": "Bb major",
    "7A": "D minor",   "7B": "F major",
    "8A": "A minor",   "8B": "C major",
    "9A": "E minor",   "9B": "G major",
    "10A": "B minor",  "10B": "D major",
    "11A": "F# minor", "11B": "A major",
    "12A": "C# minor", "12B": "E major",
}
VALID_CONFIDENCE = {"high", "medium", "low"}
VALID_ANALYSIS_STATUS = {"complete", "partial", "failed", "pending"}
MAX_WAVEFORM_BUCKETS = 512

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
            for band in ("low", "mid", "high"):
                arr = self.waveform.get(band)
                if not isinstance(arr, list) or len(arr) > MAX_WAVEFORM_BUCKETS:
                    raise HTTPException(status_code=400, detail=f"波形頻段 {band} 長度超過上限 ({MAX_WAVEFORM_BUCKETS})")
                for v in arr:
                    if not isinstance(v, (int, float)) or v < 0 or v > 255:
                        raise HTTPException(status_code=400, detail="波形數值必須介於 0 ~ 255")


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
            
        sql += " ORDER BY iso_week DESC, is_listened ASC, id DESC"
        cur.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]

    weeks_map = {}
    for r in rows:
        w = r["iso_week"]
        if w not in weeks_map:
            weeks_map[w] = []

        r["source"] = normalize_release_source(r.get("source"))
        r["tracks"] = parse_release_tracks(r)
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
        "displayed_weeks": len(result)
    }

@router.patch("/releases/{release_id}/listened")
def toggle_listened(release_id: int):
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT is_listened, is_starred FROM releases WHERE id = ?;", (release_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Release not found")
        new_listened = 1 - row["is_listened"]
        now_iso = get_now_iso()
        # ADR 0005: Marking as unlistened retains starred tracks and derived is_starred
        conn.execute("UPDATE releases SET is_listened = ?, updated_at = ? WHERE id = ?;", (new_listened, now_iso, release_id))
        conn.commit()
    return {"status": "ok", "is_listened": new_listened, "is_starred": row["is_starred"]}

class TrackStarRequest(BaseModel):
    is_starred: bool | None = None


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
        item = dict(tr) if isinstance(tr, dict) else {}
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
    conn.commit()
    return {
        "status": "ok",
        "release_id": row["id"],
        "track_index": track_index,
        "track_is_starred": next_track_starred,
        "is_starred": derived_release_starred,
        "starred_track_count": starred_count,
        "is_listened": new_listened,
        "tracks": updated_tracks,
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


@router.get("/export/csv")
def export_csv(filter: str = "starred", key_notation: str = Query(default="camelot")):
    notation = (key_notation or "camelot").strip().lower()
    if notation not in ("camelot", "musical"):
        raise HTTPException(status_code=422, detail="key_notation 必須為 'camelot' 或 'musical'")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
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
    ])

    with get_db_connection() as conn:
        sql = "SELECT * FROM releases"
        if filter == "starred":
            sql += " WHERE is_starred = 1"
        sql += " ORDER BY iso_week DESC, id DESC;"

        for r in conn.execute(sql):
            tracks = parse_release_tracks(r)
            has_playable = any(isinstance(t, dict) and bool(t.get("stream_url")) for t in tracks)
            listened_text = "Yes" if r["is_listened"] else "No"
            release_source = normalize_release_source(r["source"] if "source" in r.keys() else "Mail")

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
                        r["iso_week"],
                        r["artist"],
                        r["title"],
                        "",
                        "(No preview tracks)",
                        r["bpm"] if r["bpm"] is not None else "",
                        format_key_for_export(r["key"], notation),
                        "",
                        "",
                        listened_text,
                        r["url"],
                        r["first_synced_at"],
                        release_source,
                    ])
                    continue
                indexed_tracks = [
                    (idx, t) for idx, t in enumerate(tracks) if isinstance(t, dict)
                ]

            indexed_tracks.sort(key=lambda pair: (int(pair[1].get("track_num") or (pair[0] + 1)), pair[0]))
            single_track = len(tracks) == 1

            for idx, tr in indexed_tracks:
                track_num = tr.get("track_num") or (idx + 1)
                bpm = tr.get("bpm")
                if bpm is None and single_track and r["bpm"] is not None:
                    bpm = r["bpm"]
                k1 = tr.get("key1")
                if not k1 and single_track and r["key"]:
                    k1 = r["key"]
                k2 = None if tr.get("key_locked") else tr.get("key2")
                writer.writerow([
                    r["iso_week"],
                    r["artist"],
                    r["title"],
                    track_num,
                    tr.get("title") or "",
                    bpm if bpm is not None else "",
                    format_key_for_export(k1, notation),
                    format_key_for_export(k2, notation),
                    format_duration_for_export(tr.get("duration")),
                    listened_text,
                    r["url"],
                    r["first_synced_at"],
                    release_source,
                ])

    output.seek(0)
    filename = f"bandcamp_{filter}_{datetime.now().strftime('%Y%m%d')}.csv"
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

        track = dict(tracks[track_index])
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

    completeness = compute_release_completeness(tracks, legacy_bpm=next_release_bpm, legacy_key=next_release_key)
    return {
        "status": "ok",
        "id": release_id,
        "track_index": track_index,
        "track": track,
        "release_bpm": next_release_bpm,
        "release_key": next_release_key,
        "completeness": completeness,
    }


async def _refresh_release_stream_preserving_cache(release_id: int) -> dict | None:
    with get_db_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, url, title, artist, tracks_json FROM releases WHERE id = ?;", (release_id,))
        row = cur.fetchone()
        if not row:
            return None
        rel_url = row["url"]
        existing_tracks_json = row["tracks_json"]

    meta = await scrape_bandcamp_metadata(rel_url)
    if not meta:
        return None

    stream_url = meta.get("stream_url", "")
    cover_image_url = meta.get("cover_image_url", "")
    merged_tracks, merged_tracks_json, derived_starred = merge_tracks_json_preserving_metadata(
        existing_tracks_json,
        meta.get("tracks_json", "[]"),
    )
    now_iso = get_now_iso()

    with get_db_connection() as conn:
        conn.execute("""
            UPDATE releases
            SET stream_url = ?,
                tracks_json = ?,
                is_starred = ?,
                cover_image_url = CASE WHEN ? != '' THEN ? ELSE cover_image_url END,
                updated_at = ?
            WHERE id = ?;
        """, (stream_url, merged_tracks_json, derived_starred, cover_image_url, cover_image_url, now_iso, release_id))
        conn.commit()

    return {
        "stream_url": stream_url,
        "tracks": merged_tracks,
        "tracks_json": merged_tracks_json,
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


def _resolve_track_stream_url(stream_url: str | None, tracks: list[dict], track_index: int) -> str | None:
    if tracks and 0 <= track_index < len(tracks) and tracks[track_index].get("stream_url"):
        return tracks[track_index]["stream_url"]
    return stream_url


@router.get("/releases/{release_id}/stream-proxy")
async def stream_proxy(release_id: int, track_index: int = 0):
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

    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={
            "Accept-Ranges": "bytes",
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "public, max-age=3600"
        }
    )

