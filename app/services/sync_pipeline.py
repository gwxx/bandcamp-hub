import json
import base64
import asyncio
import sqlite3
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from app.config import DB_PATH, logger  # noqa: F401 (DB_PATH patched by test fixtures)
from app.database import (
    ensure_sync_watermark_schema,
    get_db_connection,
    normalize_sync_watermark,
    upsert_release_preserving_state,
)
from app.services.gmail_service import build_gmail_service, disconnect_account
from app.services import bandcamp_auth_service
from app.services import bandcamp_feed_service
from app.services.bandcamp_url_utils import (
    canonicalize_bandcamp_url,
    compute_iso_week_utc,
    is_bandcamp_release_candidate_url,
)
from app.services.scraper_service import scrape_bandcamp_metadata

SYNC_LOCK = asyncio.Lock()

def fetch_messages_paginated(service, query: str, max_cap: int = 200) -> list[dict]:
    all_messages = []
    page_token = None
    while len(all_messages) < max_cap:
        page_size = min(50, max_cap - len(all_messages))
        req = service.users().messages().list(userId="me", q=query, maxResults=page_size, pageToken=page_token)
        resp = req.execute()
        msgs = resp.get("messages", [])
        if not msgs:
            break
        all_messages.extend(msgs)
        if len(all_messages) >= max_cap:
            break
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return all_messages[:max_cap]

def extract_email_html(payload: dict) -> str:
    if "parts" in payload:
        for part in payload["parts"]:
            if part.get("mimeType") == "text/html":
                raw = part.get("body", {}).get("data", "")
                if raw:
                    return base64.urlsafe_b64decode(raw).decode("utf-8", errors="ignore")
    elif "body" in payload and payload["body"].get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")
    return ""


async def run_sync_pipeline(
    force_rescan: bool = False,
    limit: int = 50,
    source: str = "all",
    start_date: str | None = None,
    end_date: str | None = None,
):
    if SYNC_LOCK.locked():
        yield f"data: {json.dumps({'status': 'conflict', 'message': '同步作業已在執行中'})}\n\n"
        return

    effective_limit = 200 if force_rescan else min(200, max(1, limit))
    source_norm = (source or "all").strip().lower()

    async with SYNC_LOCK:
        run_mail = source_norm in ("all", "mail")
        run_feed = source_norm in ("all", "feed")

        gmail_service = build_gmail_service() if run_mail else None
        bc_session = bandcamp_auth_service.load_bandcamp_session() if run_feed else None

        if run_feed and not run_mail and not bc_session:
            yield f"data: {json.dumps({'status': 'auth_expired', 'message': 'Feed 尚未連結或憑證已失效，請先至設定貼上 Session Cookie'})}\n\n"
            return
        if run_mail and not run_feed and not gmail_service:
            yield f"data: {json.dumps({'status': 'auth_expired', 'message': 'Gmail 尚未授權或授權已過期'})}\n\n"
            return
        if not gmail_service and not bc_session:
            yield f"data: {json.dumps({'status': 'auth_required', 'message': '尚未連結 Gmail 或 Feed 帳號，請先至設定完成連結'})}\n\n"
            return

        total_added = 0
        total_updated = 0
        feed_scanned = 0
        feed_filtered_out = 0
        feed_unknown_story_types: dict[str, int] = {}
        warnings: list[str] = []
        warning_codes: list[str] = []
        gmail_hit_cap = False
        mail_aborted = False

        # Phase 1: Isolated Gmail Notification Sync
        if gmail_service is not None:
            yield f"data: {json.dumps({'status': 'start', 'source': 'Mail', 'message': '正在連線 Gmail 查詢發行通知...'})}\n\n"
            query = 'from:(Bandcamp OR "noreply@bandcamp.com") ("New Release" OR "released" OR "out now" OR "pre-order") -merch -"t-shirt" -receipt -purchased -community -ticket -campaign'
            watermark = None
            if not force_rescan:
                try:
                    with get_db_connection() as conn:
                        cur = conn.cursor()
                        cur.execute("SELECT last_successful_sync FROM sync_watermark WHERE id = 1;")
                        row = cur.fetchone()
                        watermark = normalize_sync_watermark(row[0]) if row else None
                except sqlite3.OperationalError:
                    try:
                        with get_db_connection() as conn:
                            ensure_sync_watermark_schema(conn)
                            cur = conn.cursor()
                            cur.execute("SELECT last_successful_sync FROM sync_watermark WHERE id = 1;")
                            row = cur.fetchone()
                            watermark = normalize_sync_watermark(row[0]) if row else None
                    except sqlite3.Error as db_err:
                        logger.error(f"Sync Watermark 讀取異常，退回 30 天查詢視窗: {db_err}")
                        warning_codes.append("sync_watermark_error")
                        warnings.append(f"同步水位線讀取失敗（已退回 30 天視窗）: {db_err}")
                except sqlite3.Error as db_err:
                    logger.error(f"Sync Watermark 讀取異常，退回 30 天查詢視窗: {db_err}")
                    warning_codes.append("sync_watermark_error")
                    warnings.append(f"同步水位線讀取失敗（已退回 30 天視窗）: {db_err}")

            if watermark:
                query += f" after:{watermark}"
            else:
                query += " newer_than:30d"

            total_msgs = 0
            now_iso = datetime.now(timezone.utc).isoformat()
            mail_query_succeeded = False
            try:
                messages = await asyncio.to_thread(fetch_messages_paginated, gmail_service, query, effective_limit)
                mail_query_succeeded = True
                total_msgs = len(messages)
                yield f"data: {json.dumps({'status': 'progress', 'source': 'Mail', 'current': 0, 'total': total_msgs, 'message': f'發現 {total_msgs} 封候選通知信件'})}\n\n"

                if total_msgs > 0:
                    for idx, msg_meta in enumerate(messages, 1):
                        try:
                            mid = msg_meta["id"]
                            msg = await asyncio.to_thread(
                                lambda m_id=mid: gmail_service.users().messages().get(userId="me", id=m_id, format="full").execute()
                            )
                            internal_date = int(msg.get("internalDate", 0)) / 1000.0
                            iso_week = compute_iso_week_utc(internal_date)
                            body_html = extract_email_html(msg.get("payload", {}))

                            soup = BeautifulSoup(body_html, "html.parser")
                            candidate_urls = set()
                            for a in soup.find_all("a", href=True):
                                href = a["href"]
                                clean_url = canonicalize_bandcamp_url(href)
                                if not clean_url:
                                    continue
                                if is_bandcamp_release_candidate_url(clean_url, allow_email_redirect=True):
                                    candidate_urls.add(clean_url)

                            for url in candidate_urls:
                                meta = await scrape_bandcamp_metadata(url)
                                if not meta:
                                    continue
                                with get_db_connection() as conn:
                                    upsert_res = upsert_release_preserving_state(
                                        conn,
                                        meta=meta,
                                        incoming_source="Mail",
                                        iso_week=iso_week,
                                        now_iso=now_iso,
                                    )
                                    conn.commit()
                                    if upsert_res.get("created"):
                                        total_added += 1
                                    else:
                                        total_updated += 1
                        except Exception as ex:
                            logger.error(f"信件 {msg_meta['id']} 處理異常: {ex}")

                        yield f"data: {json.dumps({'status': 'progress', 'source': 'Mail', 'current': idx, 'total': total_msgs, 'message': f'正在處理第 {idx}/{total_msgs} 封信件...'})}\n\n"
            except Exception as e:
                logger.error(f"Gmail API 查詢異常: {e}")
                if "invalid_grant" in str(e).lower() or "401" in str(e):
                    disconnect_account()
                    mail_warn = "Google 授權已失效，請至設定重新連結 Gmail"
                    mail_warn_code = "gmail_auth_expired"
                else:
                    mail_warn = f"Gmail 同步失敗: {e}"
                    mail_warn_code = "gmail_sync_error"
                if bc_session is None:
                    status_key = "auth_expired" if mail_warn_code == "gmail_auth_expired" else "error"
                    yield f"data: {json.dumps({'status': status_key, 'warning_codes': [mail_warn_code], 'message': mail_warn})}\n\n"
                    return
                warning_codes.append(mail_warn_code)
                warnings.append(mail_warn)
                mail_aborted = True

            if mail_query_succeeded and total_msgs > 0:
                if total_msgs >= effective_limit and not force_rescan:
                    gmail_hit_cap = True
                new_watermark = str(int(datetime.now(timezone.utc).timestamp()))
                watermark_sql = """
                    INSERT INTO sync_watermark (id, last_successful_sync, updated_at)
                    VALUES (1, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        last_successful_sync = excluded.last_successful_sync,
                        updated_at = excluded.updated_at;
                """
                try:
                    with get_db_connection() as conn:
                        try:
                            conn.execute(watermark_sql, (new_watermark, now_iso))
                            conn.commit()
                        except sqlite3.OperationalError:
                            ensure_sync_watermark_schema(conn)
                            conn.execute(watermark_sql, (new_watermark, now_iso))
                            conn.commit()
                except sqlite3.Error as db_err:
                    logger.error(f"Sync Watermark 寫入異常: {db_err}")
                    warning_codes.append("sync_watermark_error")
                    warnings.append(f"同步水位線寫入失敗: {db_err}")

        # Phase 2: Isolated Personal Bandcamp Feed Sync
        feed_aborted = False
        if bc_session is not None:
            try:
                default_feed_days = 30 if force_rescan else 7
                start_ts, end_ts, start_label, end_label = bandcamp_feed_service.resolve_feed_date_window(
                    start_date=start_date,
                    end_date=end_date,
                    default_days=default_feed_days,
                )
                yield f"data: {json.dumps({'status': 'start', 'source': 'Bandcamp Feed', 'message': f'正在掃描 Feed ({start_label} ~ {end_label})...'})}\n\n"

                async for evt in bandcamp_feed_service.scan_bandcamp_feed_stream(
                    session=bc_session,
                    start_ts=start_ts,
                    end_ts=end_ts,
                    force_rescan=force_rescan,
                ):
                    if evt["type"] == "progress":
                        yield f"data: {json.dumps({'status': 'progress', 'source': 'Bandcamp Feed', 'current': evt['current'], 'total': evt['total'], 'message': evt['message']})}\n\n"
                    elif evt["type"] == "done":
                        total_added += int(evt.get("added") or 0)
                        total_updated += int(evt.get("updated") or 0)
                        feed_scanned += int(evt.get("scanned") or 0)
                        feed_filtered_out += int(evt.get("filtered_out") or 0)
                        if evt.get("aborted"):
                            feed_aborted = True
                        for code, cnt in (evt.get("unknown_story_types") or {}).items():
                            feed_unknown_story_types[code] = feed_unknown_story_types.get(code, 0) + int(cnt)
                        warnings.extend(evt.get("warnings") or [])
                        warning_codes.extend(evt.get("warning_codes") or [])
            except bandcamp_feed_service.FeedWindowValidationError as exc:
                feed_aborted = True
                warning_codes.append("bandcamp_window_invalid")
                warnings.append(str(exc))
            except Exception as exc:
                feed_aborted = True
                logger.error(f"Bandcamp Feed 擷取異常: {exc}")
                warning_codes.append("bandcamp_feed_error")
                warnings.append(f"Feed 同步失敗: {exc}")

        total_touched = total_added + total_updated
        source_aborted = feed_aborted or mail_aborted
        if total_touched == 0 and source_aborted and warnings and not gmail_hit_cap:
            complete_msg = f"同步中止：{'；'.join(warnings)}"
        elif total_touched == 0 and warnings and not gmail_hit_cap:
            complete_msg = f"已是最新狀態，無新發行（注意：{'；'.join(warnings)}）"
        elif total_touched == 0 and not warnings and not gmail_hit_cap:
            complete_msg = "已是最新狀態，無新發行"
        elif gmail_hit_cap:
            complete_msg = f"同步完成！已收納/更新 {total_touched} 部發行（已達單次上限 {effective_limit} 封；若需補齊更早歷史可至設定執行強制重掃）"
            if warnings:
                complete_msg = f"{complete_msg}（注意：{'；'.join(warnings)}）"
        else:
            complete_msg = f"同步完成！已收納/更新 {total_touched} 部發行"
            if warnings:
                complete_msg = f"{complete_msg}（注意：{'；'.join(warnings)}）"

        yield f"data: {json.dumps({'status': 'complete', 'added': total_added, 'updated': total_updated, 'scanned': feed_scanned, 'filtered_out': feed_filtered_out, 'unknown_story_types': feed_unknown_story_types, 'warnings': warnings, 'warning_codes': warning_codes, 'message': complete_msg})}\n\n"

