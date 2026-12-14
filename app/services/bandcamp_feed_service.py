import asyncio
import email.utils
import json
import random
import re
from datetime import date, datetime, time, timedelta, timezone
import httpx
from app.config import logger
from app.database import (
    find_existing_release,
    get_db_connection,
    upsert_release_preserving_state,
)
from app.services.bandcamp_auth_service import (
    BANDCAMP_API_HEADERS,
    BandcampAuthError,
    is_bandcamp_auth_challenge_response,
)
from app.services.bandcamp_url_utils import (
    FALLBACK_PLACEHOLDER_ARTIST,
    FALLBACK_PLACEHOLDER_TITLE,
    UNKNOWN_ARTIST,
    UNKNOWN_TITLE,
    canonicalize_bandcamp_url,
    compute_iso_week_utc,
    is_bandcamp_release_candidate_url,
    is_fallback_scrape_meta,
)
from app.services.scraper_service import BandcampRateLimitError, scrape_bandcamp_metadata

MAX_FEED_RANGE_DAYS = 30
MAX_FEED_LOOKBACK_DAYS = 90
MAX_FEED_CURSOR_PAGES = 25
FEED_PAGE_JITTER_MIN_SEC = 1.5
FEED_PAGE_JITTER_MAX_SEC = 3.5

EXCLUDED_STORY_TYPES = {
    "p",
    "fp",
    "fan_purchase",
    "fan_pick",
    "purchase",
    "collection",
    "c",
    "comment",
    "fan_comment",
    "merch",
}
RELEASE_STORY_TYPES = {"nr", "np", "new_release", "new_track"}
ANNOUNCEMENT_STORY_TYPES = {"", "post", "community", "msg", "announcement", "ba", "b"}
URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>'\"]+", re.IGNORECASE)


class FeedWindowValidationError(ValueError):
    """Raised when start_date / end_date violate the 30-day width or 90-day lookback guardrails."""


def resolve_feed_date_window(
    start_date: str | None = None,
    end_date: str | None = None,
    default_days: int = 7,
    today_override: date | None = None,
) -> tuple[float, float, str, str]:
    local_tz = datetime.now().astimezone().tzinfo or timezone.utc
    today = today_override or datetime.now(local_tz).date()

    if not start_date and not end_date:
        clamped_default = min(MAX_FEED_RANGE_DAYS, max(0, int(default_days)))
        end_d = today
        start_d = today - timedelta(days=clamped_default)
    else:
        if not start_date or not end_date:
            raise FeedWindowValidationError("自訂日期區間必須同時提供起始日期 (start_date) 與結束日期 (end_date)。")
        try:
            start_d = date.fromisoformat(start_date.strip())
            end_d = date.fromisoformat(end_date.strip())
        except ValueError:
            raise FeedWindowValidationError("日期格式無效，請使用 YYYY-MM-DD 格式。")

    if start_d > end_d:
        raise FeedWindowValidationError("起始日期 (start_date) 不可晚於結束日期 (end_date)。")
    if end_d > today:
        raise FeedWindowValidationError("結束日期 (end_date) 不可晚於今天。")
    if (end_d - start_d).days > MAX_FEED_RANGE_DAYS:
        raise FeedWindowValidationError(f"單次掃描日期區間不可超過 {MAX_FEED_RANGE_DAYS} 天。")
    if (today - start_d).days > MAX_FEED_LOOKBACK_DAYS:
        raise FeedWindowValidationError(f"起始日期最早僅支援回溯至過去 {MAX_FEED_LOOKBACK_DAYS} 天內。")

    start_dt = datetime.combine(start_d, time.min, tzinfo=local_tz)
    end_dt = datetime.combine(end_d, time.max, tzinfo=local_tz)
    return (start_dt.timestamp(), end_dt.timestamp(), start_d.isoformat(), end_d.isoformat())


def parse_bandcamp_story_timestamp(raw_val) -> float | None:
    if raw_val is None:
        return None
    if isinstance(raw_val, (int, float)):
        return float(raw_val)
    text = str(raw_val).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    try:
        iso_text = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(iso_text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def extract_valid_feed_candidate(entry: dict, authenticated_fan_id: str) -> dict | None:
    if not isinstance(entry, dict):
        return None
    story_type = str(entry.get("story_type") or "").strip().lower()
    if story_type in EXCLUDED_STORY_TYPES or entry.get("is_purchaser") is True:
        return None
    if story_type not in RELEASE_STORY_TYPES and story_type not in ANNOUNCEMENT_STORY_TYPES:
        return None

    # Exclude stories explicitly authored as the authenticated fan's own purchase/activity
    auth_fan_str = str(authenticated_fan_id)
    purchaser_fan = str(entry.get("purchaser_fan_id") or "").strip()
    if purchaser_fan and purchaser_fan == auth_fan_str:
        return None
    if story_type not in RELEASE_STORY_TYPES:
        actor_fan = str(entry.get("fan_id") or "").strip()
        if actor_fan and actor_fan == auth_fan_str:
            return None

    candidate_url = ""
    for key in ("item_url", "tralbum_url", "url", "album_url"):
        raw = entry.get(key)
        if isinstance(raw, str) and raw.strip():
            clean = canonicalize_bandcamp_url(raw)
            if is_bandcamp_release_candidate_url(clean, allow_email_redirect=False):
                candidate_url = clean
                break

    if not candidate_url:
        for text_key in ("body", "message", "story_text", "caption"):
            raw_text = entry.get(text_key)
            if isinstance(raw_text, str) and "http" in raw_text:
                for found in URL_IN_TEXT_RE.findall(raw_text):
                    clean = canonicalize_bandcamp_url(found.rstrip(".,;)"))
                    if is_bandcamp_release_candidate_url(clean, allow_email_redirect=False):
                        candidate_url = clean
                        break
            if candidate_url:
                break

    if not candidate_url:
        return None

    raw_ttype = str(entry.get("tralbum_type") or entry.get("item_type") or "").strip().lower()
    if raw_ttype in ("a", "album"):
        entity_type = "album"
    elif raw_ttype in ("t", "track"):
        entity_type = "track"
    else:
        entity_type = "album" if "/album/" in candidate_url else "track"

    entity_id = str(entry.get("tralbum_id") or entry.get("item_id") or "").strip()
    return {
        "url": candidate_url,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "title": str(entry.get("item_title") or entry.get("album_title") or "").strip(),
        "artist": str(entry.get("band_name") or entry.get("artist") or "").strip(),
    }


def _row_has_playable_stream(row) -> bool:
    if row["stream_url"]:
        return True
    try:
        tracks = json.loads(row["tracks_json"] or "[]")
    except Exception:
        tracks = []
    return any(isinstance(t, dict) and bool(t.get("stream_url")) for t in tracks)


def should_skip_feed_release_scrape(
    conn,
    clean_url: str,
    entity_type: str,
    entity_id: str,
    force_rescan: bool,
) -> bool:
    if force_rescan:
        return False
    existing = find_existing_release(conn, clean_url, entity_type=entity_type, entity_id=entity_id)
    if existing is None:
        return False
    if existing["source"] != "Bandcamp Feed":
        return False
    return _row_has_playable_stream(existing)


def _unpack_feed_response_payload(payload: dict) -> tuple[list[dict], float | None, bool]:
    if not isinstance(payload, dict):
        return ([], None, False)
    if payload.get("error"):
        err_msg = str(payload.get("error_message") or "").strip()
        err_lower = err_msg.lower()
        auth_tokens = ("auth", "login", "logged", "session", "permission", "sign", "unauth", "expired", "forbidden")
        if not err_lower or any(tok in err_lower for tok in auth_tokens):
            raise BandcampAuthError("Bandcamp Session 已過期或未登入，請至設定更新 Cookie。")
        raise RuntimeError(f"Bandcamp Feed 回傳錯誤: {err_msg}")

    stories = payload.get("stories")
    if isinstance(stories, dict):
        entries = stories.get("entries") if isinstance(stories.get("entries"), list) else []
        oldest_raw = stories.get("oldest_story_date") or payload.get("oldest_story_date")
        more = bool(
            stories.get("more_available")
            if "more_available" in stories
            else payload.get("more_available", payload.get("has_more", bool(entries)))
        )
    elif isinstance(stories, list):
        entries = stories
        oldest_raw = payload.get("oldest_story_date")
        more = bool(payload.get("has_more", payload.get("more_available", bool(entries))))
    else:
        entries = []
        oldest_raw = None
        more = False

    oldest_ts = parse_bandcamp_story_timestamp(oldest_raw)
    return (entries, oldest_ts, more)


async def scan_bandcamp_feed_stream(
    session: dict,
    start_ts: float,
    end_ts: float,
    force_rescan: bool = False,
):
    headers = {
        **BANDCAMP_API_HEADERS,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
    }
    cookies = {"identity": session["identity"]}
    fan_id = str(session["fan_id"])

    cursor_ts = int(datetime.now(timezone.utc).timestamp()) + 60
    seen_keys: set[str] = set()
    added_count = 0
    updated_count = 0
    reached_start_boundary = False
    has_more = True
    page_num = 0
    warnings: list[str] = []
    warning_codes: list[str] = []
    aborted = False

    try:
        async with httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=False,
            headers=headers,
            cookies=cookies,
        ) as client:
            while page_num < MAX_FEED_CURSOR_PAGES and has_more and not reached_start_boundary:
                if page_num > 0:
                    await asyncio.sleep(random.uniform(FEED_PAGE_JITTER_MIN_SEC, FEED_PAGE_JITTER_MAX_SEC))

                page_num += 1
                yield {
                    "type": "progress",
                    "current": page_num,
                    "total": MAX_FEED_CURSOR_PAGES,
                    "message": f"正在擷取 Bandcamp Feed 動態 (第 {page_num} 頁)...",
                }

                try:
                    resp = await client.post(
                        "https://bandcamp.com/fan_dash_feed_updates",
                        data={"fan_id": fan_id, "older_than": str(int(cursor_ts))},
                    )
                except httpx.HTTPError as exc:
                    logger.error(f"Bandcamp Feed 網路連線異常: {exc}")
                    raise RuntimeError("Bandcamp Feed 網路連線失敗，請檢查網路狀態。")

                if resp.status_code == 429:
                    logger.warning("Bandcamp Feed 分頁請求觸發 HTTP 429 速率限制，立即中止翻頁。")
                    raise BandcampRateLimitError("Bandcamp Feed 觸發速率限制 (HTTP 429)，已立即暫停擷取。")

                if is_bandcamp_auth_challenge_response(resp):
                    logger.warning("Bandcamp Feed Session 已過期或觸發驗證碼攔截，優雅中止擷取。")
                    raise BandcampAuthError("Bandcamp Session 已過期或觸發雙重驗證／CAPTCHA，請至設定更新 Cookie。")

                if resp.status_code != 200:
                    body_preview = (resp.text or "")[:300].lower()
                    if "captcha" in body_preview or "g-recaptcha" in body_preview:
                        logger.warning("Bandcamp Feed 回應包含 CAPTCHA 挑戰，優雅中止擷取。")
                        raise BandcampAuthError("Bandcamp 觸發圖形驗證碼 (CAPTCHA)，請於瀏覽器重新登入並更新 Cookie。")
                    raise RuntimeError(f"Bandcamp Feed 伺服器回應異常 (HTTP {resp.status_code})。")

                try:
                    payload = resp.json()
                except Exception:
                    body_lower = (resp.text or "")[:400].lower()
                    if any(k in body_lower for k in ("captcha", "login", "sign in")):
                        logger.warning("Bandcamp Feed 回傳登入或驗證碼頁面，優雅中止擷取。")
                        raise BandcampAuthError("Bandcamp Session 已失效或需完成驗證，請至設定更新 Cookie。")
                    raise RuntimeError("Bandcamp Feed 回傳格式無法解析。")

                entries, oldest_ts, more_flag = _unpack_feed_response_payload(payload)
                if not entries:
                    has_more = False
                    break

                min_entry_ts: float | None = None
                now_iso = datetime.now(timezone.utc).isoformat()

                for entry in entries:
                    story_ts = parse_bandcamp_story_timestamp(
                        entry.get("story_date") if isinstance(entry, dict) else None
                    )
                    if story_ts is None:
                        continue
                    if min_entry_ts is None or story_ts < min_entry_ts:
                        min_entry_ts = story_ts

                    if story_ts > end_ts:
                        continue
                    if story_ts < start_ts:
                        reached_start_boundary = True
                        break

                    cand = extract_valid_feed_candidate(entry, authenticated_fan_id=fan_id)
                    if not cand:
                        continue

                    dedup_token = (
                        f"{cand['entity_type']}:{cand['entity_id']}"
                        if cand["entity_id"]
                        else cand["url"]
                    )
                    if dedup_token in seen_keys or cand["url"] in seen_keys:
                        continue
                    seen_keys.add(dedup_token)
                    seen_keys.add(cand["url"])

                    with get_db_connection() as conn:
                        if should_skip_feed_release_scrape(
                            conn,
                            clean_url=cand["url"],
                            entity_type=cand["entity_type"],
                            entity_id=cand["entity_id"],
                            force_rescan=force_rescan,
                        ):
                            continue

                    meta = await scrape_bandcamp_metadata(cand["url"], raise_on_rate_limit=True)
                    if not meta:
                        continue
                    if not meta.get("entity_id") and cand["entity_id"]:
                        meta["entity_id"] = cand["entity_id"]
                    if (is_fallback_scrape_meta(meta) or meta.get("title") in (UNKNOWN_TITLE, FALLBACK_PLACEHOLDER_TITLE)) and cand["title"]:
                        meta["title"] = cand["title"]
                    if (is_fallback_scrape_meta(meta) or meta.get("artist") in (UNKNOWN_ARTIST, FALLBACK_PLACEHOLDER_ARTIST)) and cand["artist"]:
                        meta["artist"] = cand["artist"]

                    iso_week = compute_iso_week_utc(story_ts)
                    with get_db_connection() as conn:
                        upsert_res = upsert_release_preserving_state(
                            conn,
                            meta=meta,
                            incoming_source="Bandcamp Feed",
                            iso_week=iso_week,
                            now_iso=now_iso,
                        )
                        conn.commit()
                        if upsert_res.get("created"):
                            added_count += 1
                        else:
                            updated_count += 1

                next_cursor = oldest_ts if oldest_ts is not None else min_entry_ts
                if not more_flag or next_cursor is None or next_cursor >= cursor_ts:
                    has_more = False
                else:
                    cursor_ts = int(next_cursor)
    except BandcampAuthError as exc:
        aborted = True
        warning_codes.append("bandcamp_auth_expired")
        warnings.append(str(exc))
    except BandcampRateLimitError as exc:
        aborted = True
        warning_codes.append("bandcamp_rate_limited")
        warnings.append(str(exc))
    except Exception as exc:
        aborted = True
        logger.error(f"Bandcamp Feed 擷取異常: {exc}")
        warning_codes.append("bandcamp_feed_error")
        warnings.append(f"Bandcamp Feed 同步失敗: {exc}")

    if not aborted and page_num >= MAX_FEED_CURSOR_PAGES and has_more and not reached_start_boundary:
        warning_codes.append("bandcamp_page_cap_reached")
        warnings.append(
            f"Bandcamp Feed 已達單次安全翻頁上限 ({MAX_FEED_CURSOR_PAGES} 頁)，已保存目前已擷取之作品。"
        )

    yield {
        "type": "done",
        "added": added_count,
        "updated": updated_count,
        "pages": page_num,
        "warnings": warnings,
        "warning_codes": warning_codes,
    }
