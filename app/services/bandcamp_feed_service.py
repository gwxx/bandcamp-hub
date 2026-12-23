import asyncio
import email.utils
import json
import random
import re
from datetime import date, datetime, time, timedelta, timezone
import httpx
from bs4 import BeautifulSoup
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
    "receipt",
    "self_purchase",
    "fan_receipt",
    "also_bought",
    "also_purchased",
}
RELEASE_STORY_TYPES = {"nr", "np", "new_release", "new_track"}
ANNOUNCEMENT_STORY_TYPES = {"post", "community", "msg", "announcement", "ba", "b"}
URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>'\"]+", re.IGNORECASE)
GATE2_INSPECTED_FIELDS = (
    "action_text",
    "story_header",
    "story_action",
    "story_label",
    "header_text",
    "comment",
    "fan_comment",
    "body",
    "message",
    "story_text",
    "caption",
    "rendered_html",
)
GATE2_NOISE_PHRASE_RE = re.compile(
    r"\b(?:also\s+(?:bought|purchased|collected)|bought\s+a\s+track|bought\s+an\s+album|purchase\s+receipt)\b",
    re.IGNORECASE,
)
GATE2_SUPPORTED_BY_RE = re.compile(r"\bsupported\s+by\b", re.IGNORECASE)
GATE2_COMMENT_OR_HEADER_FIELDS = frozenset({
    "story_header",
    "story_action",
    "story_label",
    "header_text",
    "comment",
    "fan_comment",
    "rendered_html",
})
GATE2_FAN_DOM_CLASS_TOKENS = (
    "supported-by",
    "supported_by",
    "fan-card",
    "fan_card",
    "fan-comment",
    "buyer-comment",
    "also-bought",
    "also-purchased",
    "fan-purchase",
    "purchase-receipt",
)
FAN_ACTOR_TYPES = {"fan", "buyer", "purchaser", "supporter"}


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


def _has_gate2_noise_signal(entry: dict, is_release_story: bool = False) -> bool:
    """Gate 2 (R3-safe): inspect only action/header/body/comment metadata fields, never release/track/artist titles."""
    for field in GATE2_INSPECTED_FIELDS:
        raw_val = entry.get(field)
        if not isinstance(raw_val, str) or not raw_val.strip():
            continue
        text_to_check = raw_val
        if "<" in raw_val and ">" in raw_val:
            soup = BeautifulSoup(raw_val, "html.parser")
            for el in soup.find_all(True):
                data_actor = str(el.get("data-actor") or el.get("data-actor-type") or "").strip().lower()
                if data_actor in FAN_ACTOR_TYPES:
                    return True
                classes = el.get("class") or []
                if isinstance(classes, str):
                    classes = classes.split()
                for cls in classes:
                    cls_norm = str(cls).strip().lower()
                    if any(tok in cls_norm for tok in GATE2_FAN_DOM_CLASS_TOKENS):
                        return True
            text_to_check = soup.get_text(" ", strip=True)
        if GATE2_NOISE_PHRASE_RE.search(text_to_check):
            return True
        if GATE2_SUPPORTED_BY_RE.search(text_to_check):
            if not is_release_story or field in GATE2_COMMENT_OR_HEADER_FIELDS:
                return True
    return False


def classify_feed_story(entry: dict) -> tuple[dict | None, str | None]:
    """Four-gate (Gate 0–3) Fail-Closed Story-level classifier returning (candidate_dict, reject_reason)."""
    if not isinstance(entry, dict):
        return (None, "malformed_entry")

    # Gate 0: Story-level entry & type/actor whitelist (Fail-Closed)
    story_type = str(entry.get("story_type") or "").strip().lower()
    if not story_type:
        return (None, "missing_story_type")
    if story_type in EXCLUDED_STORY_TYPES:
        return (None, f"excluded_type:{story_type}")
    if entry.get("is_purchaser") is True or str(entry.get("purchaser_fan_id") or "").strip():
        return (None, "purchaser_marker")

    for actor_key in ("actor_type", "story_actor", "author_type"):
        actor_val = str(entry.get(actor_key) or "").strip().lower()
        if actor_val in FAN_ACTOR_TYPES:
            return (None, "fan_actor")

    is_release_story = story_type in RELEASE_STORY_TYPES
    is_announcement_story = story_type in ANNOUNCEMENT_STORY_TYPES
    if not is_release_story and not is_announcement_story:
        return (None, f"unknown_type:{story_type}")

    # Gate 1: Announcement publisher identity verification (reject fan-authored or publisher-less announcements)
    if is_announcement_story:
        for fan_key in ("fan_id", "fan_handle", "fan_username"):
            if str(entry.get(fan_key) or "").strip():
                return (None, "announcement_fan_actor")
        has_publisher = any(
            str(entry.get(pub_key) or "").strip()
            for pub_key in ("band_id", "band_name", "artist")
        )
        if not has_publisher:
            return (None, "missing_publisher")

    # Gate 2: Action/header/embedded-HTML noise defense (R3: never checks title/track/artist fields)
    if _has_gate2_noise_signal(entry, is_release_story=is_release_story):
        return (None, "gate2_noise_pattern")

    # Gate 3: Required valid music Release URL (/album/ or /track/, Fail-Closed)
    candidate_url = ""
    for key in ("item_url", "tralbum_url", "url", "album_url"):
        raw = entry.get(key)
        if isinstance(raw, str) and raw.strip():
            clean = canonicalize_bandcamp_url(raw)
            if is_bandcamp_release_candidate_url(clean, allow_email_redirect=False):
                candidate_url = clean
                break

    if not candidate_url:
        for text_key in ("body", "message", "story_text", "caption", "rendered_html"):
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
        return (None, "no_release_url")

    raw_ttype = str(entry.get("tralbum_type") or entry.get("item_type") or "").strip().lower()
    if raw_ttype in ("a", "album"):
        entity_type = "album"
    elif raw_ttype in ("t", "track"):
        entity_type = "track"
    else:
        entity_type = "album" if "/album/" in candidate_url else "track"

    entity_id = str(entry.get("tralbum_id") or entry.get("item_id") or "").strip()
    return (
        {
            "url": candidate_url,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "title": str(entry.get("item_title") or entry.get("album_title") or "").strip(),
            "artist": str(entry.get("band_name") or entry.get("artist") or "").strip(),
        },
        None,
    )


def extract_valid_feed_candidate(entry: dict, authenticated_fan_id: str = "") -> dict | None:
    cand, _reason = classify_feed_story(entry)
    return cand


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
        err_msg = str(payload.get("error_message") or payload.get("message") or "").strip()
        err_lower = err_msg.lower()
        auth_tokens = ("auth", "login", "logged", "session", "permission", "sign", "unauth", "expired", "forbidden")
        if not err_lower or any(tok in err_lower for tok in auth_tokens):
            raise BandcampAuthError("Bandcamp Session 已過期或未登入，請至設定更新 Cookie。")
        raise RuntimeError(f"Feed 回傳錯誤: {err_msg}")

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
    scanned_count = 0
    filtered_out_count = 0
    unknown_story_types: dict[str, int] = {}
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
                    "message": f"正在擷取 Feed 動態 (第 {page_num} 頁)...",
                }

                try:
                    resp = await client.post(
                        "https://bandcamp.com/fan_dash_feed_updates",
                        data={"fan_id": fan_id, "older_than": str(int(cursor_ts))},
                    )
                except httpx.HTTPError as exc:
                    logger.error(f"Bandcamp Feed 網路連線異常: {exc}")
                    raise RuntimeError("Feed 網路連線失敗，請檢查網路狀態。")

                if resp.status_code == 429:
                    logger.warning("Bandcamp Feed 分頁請求觸發 HTTP 429 速率限制，立即中止翻頁。")
                    raise BandcampRateLimitError("Feed 觸發速率限制 (HTTP 429)，已立即暫停擷取。")

                if is_bandcamp_auth_challenge_response(resp):
                    logger.warning("Bandcamp Feed Session 已過期或觸發驗證碼攔截，優雅中止擷取。")
                    raise BandcampAuthError("Bandcamp Session 已過期或觸發雙重驗證／CAPTCHA，請至設定更新 Cookie。")

                if resp.status_code != 200:
                    body_preview = (resp.text or "")[:300].lower()
                    if "captcha" in body_preview or "g-recaptcha" in body_preview:
                        logger.warning("Bandcamp Feed 回應包含 CAPTCHA 挑戰，優雅中止擷取。")
                        raise BandcampAuthError("Bandcamp 觸發圖形驗證碼 (CAPTCHA)，請於瀏覽器重新登入並更新 Cookie。")
                    raise RuntimeError(f"Feed 伺服器回應異常 (HTTP {resp.status_code})。")

                try:
                    payload = resp.json()
                except Exception:
                    body_lower = (resp.text or "")[:400].lower()
                    if any(k in body_lower for k in ("captcha", "login", "sign in")):
                        logger.warning("Bandcamp Feed 回傳登入或驗證碼頁面，優雅中止擷取。")
                        raise BandcampAuthError("Bandcamp Session 已失效或需完成驗證，請至設定更新 Cookie。")
                    raise RuntimeError("Feed 回傳格式無法解析。")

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

                    scanned_count += 1
                    cand, reject_reason = classify_feed_story(entry)
                    if not cand:
                        filtered_out_count += 1
                        if reject_reason and reject_reason.startswith("unknown_type:"):
                            u_code = reject_reason.split(":", 1)[1][:32]
                            unknown_story_types[u_code] = unknown_story_types.get(u_code, 0) + 1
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
        warnings.append(f"Feed 同步失敗: {exc}")

    if not aborted and page_num >= MAX_FEED_CURSOR_PAGES and has_more and not reached_start_boundary:
        warning_codes.append("bandcamp_page_cap_reached")
        warnings.append(
            f"Feed 已達單次安全翻頁上限 ({MAX_FEED_CURSOR_PAGES} 頁)，已保存目前已擷取之發行。"
        )

    logger.info(
        "Bandcamp Feed 掃描摘要: pages=%d, scanned=%d, added=%d, updated=%d, filtered_out=%d, unknown_story_types=%s",
        page_num,
        scanned_count,
        added_count,
        updated_count,
        filtered_out_count,
        unknown_story_types,
    )

    yield {
        "type": "done",
        "added": added_count,
        "updated": updated_count,
        "scanned": scanned_count,
        "filtered_out": filtered_out_count,
        "unknown_story_types": unknown_story_types,
        "aborted": aborted,
        "pages": page_num,
        "warnings": warnings,
        "warning_codes": warning_codes,
    }
