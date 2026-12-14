import re
import urllib.parse
from datetime import datetime, timezone

FALLBACK_PLACEHOLDER_TITLE = "Bandcamp Release"
FALLBACK_PLACEHOLDER_ARTIST = "Various Artists"
UNKNOWN_TITLE = "Unknown Title"
UNKNOWN_ARTIST = "Unknown Artist"

_DISALLOWED_FIRST_PATH_SEGMENTS = ("/merch", "/community", "/feed", "/subscribe")
_REDIRECT_WRAPPER_RE = re.compile(
    r"(?:url|q|dest|target|redirect)=((?:https?%3A%2F%2F|https?://)[^&\s]+)",
    re.IGNORECASE,
)


def compute_iso_week_utc(epoch_timestamp: float) -> str:
    dt_utc = datetime.fromtimestamp(epoch_timestamp, tz=timezone.utc)
    iso_year, iso_week, _ = dt_utc.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def canonicalize_bandcamp_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    curr = raw_url.strip()
    for _ in range(2):
        if "%" in curr:
            curr = urllib.parse.unquote(curr)

    match = _REDIRECT_WRAPPER_RE.search(raw_url)
    if match:
        target = match.group(1)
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
    return first_seg not in _DISALLOWED_FIRST_PATH_SEGMENTS


def is_fallback_scrape_meta(meta: dict) -> bool:
    if not isinstance(meta, dict):
        return False
    if meta.get("is_fallback") is True:
        return True
    return (
        meta.get("title") == FALLBACK_PLACEHOLDER_TITLE
        and meta.get("artist") == FALLBACK_PLACEHOLDER_ARTIST
        and not meta.get("stream_url")
    )
