import html
import json
import re
import httpx
import keyring
import keyring.backends.fail
import keyring.backends.null
import keyring.errors
from bs4 import BeautifulSoup
from app.config import logger

KEYRING_SERVICE_NAME = "bandcamp-hub"
KEYRING_ACCOUNT_NAME = "bandcamp_session"

BANDCAMP_API_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9,zh-TW;q=0.8",
    "Origin": "https://bandcamp.com",
    "Referer": "https://bandcamp.com/",
}


class BandcampSmartPasteError(ValueError):
    """Raised when no valid Bandcamp identity token can be extracted from user input."""


class BandcampAuthError(Exception):
    """Raised when Bandcamp rejects or fails to authenticate an identity cookie."""


class KeyringUnavailableError(Exception):
    """Raised when no secure OS credential manager backend is available (ADR-0006 fail-closed)."""


def extract_bandcamp_identity_token(raw_input: str) -> str:
    text = (raw_input or "").strip()
    if not text:
        raise BandcampSmartPasteError("請貼上 Bandcamp identity Cookie、Cookie Header 或 Copy as cURL 內容。")

    match = re.search(r"(?:^|[;\s'\"^])identity=([^;\s'\"]+)", text)
    if match:
        candidate = match.group(1).strip().rstrip("\\^")
        if candidate:
            return candidate

    looks_like_structured_paste = (
        any(ch in text for ch in (" ", "\n", "\r", "\t", ";", ":", "=", "'", '"'))
        or text.lower().startswith("curl")
    )
    if looks_like_structured_paste:
        raise BandcampSmartPasteError(
            "未在貼上內容中找到 Bandcamp identity Cookie，請確認已於瀏覽器登入 Bandcamp 後再複製。"
        )
    return text


def is_secure_keyring_available() -> bool:
    try:
        backend = keyring.get_keyring()
    except Exception:
        return False
    if backend is None:
        return False
    if isinstance(backend, (keyring.backends.fail.Keyring, keyring.backends.null.Keyring)):
        return False
    priority = getattr(backend, "priority", 0)
    try:
        if float(priority) <= 0:
            return False
    except (TypeError, ValueError):
        return False
    return True


def save_bandcamp_session(identity_token: str, fan_id: str | int, username: str) -> None:
    if not is_secure_keyring_available():
        raise KeyringUnavailableError(
            "目前環境無法存取作業系統憑證管理員（Windows Credential Manager / macOS Keychain），已拒絕明文儲存。"
        )
    payload = json.dumps(
        {
            "identity": identity_token,
            "fan_id": str(fan_id),
            "username": str(username or f"fan-{fan_id}"),
        },
        ensure_ascii=False,
    )
    try:
        keyring.set_password(KEYRING_SERVICE_NAME, KEYRING_ACCOUNT_NAME, payload)
    except Exception:
        logger.error("寫入作業系統憑證管理員失敗（已拒絕降級為明文儲存）。")
        raise KeyringUnavailableError(
            "寫入作業系統憑證管理員失敗，請確認系統鑰匙圈／憑證管理員已解鎖。"
        )


def load_bandcamp_session() -> dict | None:
    if not is_secure_keyring_available():
        return None
    try:
        raw = keyring.get_password(KEYRING_SERVICE_NAME, KEYRING_ACCOUNT_NAME)
    except Exception:
        logger.warning("讀取作業系統憑證管理員中的 Bandcamp 憑證失敗。")
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, dict) or not data.get("identity") or not data.get("fan_id"):
        return None
    return {
        "identity": str(data["identity"]),
        "fan_id": str(data["fan_id"]),
        "username": str(data.get("username") or f"fan-{data['fan_id']}"),
    }


def disconnect_bandcamp_session() -> None:
    if not is_secure_keyring_available():
        return
    try:
        keyring.delete_password(KEYRING_SERVICE_NAME, KEYRING_ACCOUNT_NAME)
        logger.info("已自作業系統憑證管理員移除 Bandcamp 連結憑證。")
    except keyring.errors.PasswordDeleteError:
        pass
    except Exception:
        logger.warning("移除作業系統憑證管理員中的 Bandcamp 憑證時發生非預期狀況。")


def get_bandcamp_auth_status() -> dict:
    available = is_secure_keyring_available()
    session = load_bandcamp_session() if available else None
    connected = bool(session and session.get("identity") and session.get("fan_id"))
    return {
        "bandcamp_connected": connected,
        "bandcamp_username": session.get("username") if connected else None,
        "bandcamp_keyring_available": available,
    }


def _extract_fan_identity_from_summary_json(data: dict) -> tuple[str | None, str | None]:
    if not isinstance(data, dict) or data.get("error"):
        return (None, None)
    summary = data.get("collection_summary") if isinstance(data.get("collection_summary"), dict) else {}
    fan_data = data.get("fan_data") if isinstance(data.get("fan_data"), dict) else {}

    fan_id = data.get("fan_id") or summary.get("fan_id") or fan_data.get("fan_id")
    username = (
        data.get("username")
        or summary.get("username")
        or fan_data.get("username")
    )
    if not username:
        url = summary.get("url") or fan_data.get("trackpipe_url") or data.get("url") or ""
        if isinstance(url, str) and "bandcamp.com/" in url:
            slug = url.split("bandcamp.com/", 1)[1].strip("/").split("/", 1)[0]
            if slug:
                username = slug
    return (str(fan_id) if fan_id else None, str(username) if username else None)


def _extract_fan_identity_from_pagedata_html(html_text: str) -> tuple[str | None, str | None]:
    soup = BeautifulSoup(html_text or "", "html.parser")
    pagedata_el = soup.find(id="pagedata")
    blob_raw = pagedata_el.get("data-blob") if pagedata_el else None
    if not blob_raw:
        return (None, None)
    try:
        blob = json.loads(html.unescape(blob_raw))
    except Exception:
        return (None, None)
    identities = blob.get("identities") if isinstance(blob.get("identities"), dict) else {}
    fan = identities.get("fan") if isinstance(identities.get("fan"), dict) else {}
    fan_data = blob.get("fan_data") if isinstance(blob.get("fan_data"), dict) else {}
    fan_id = fan.get("id") or fan_data.get("fan_id")
    username = fan.get("username") or fan_data.get("username") or fan.get("name")
    return (str(fan_id) if fan_id else None, str(username) if username else None)


AUTH_CHALLENGE_REDIRECT_TOKENS = ("login", "captcha", "challenge", "2fa")


def is_bandcamp_auth_challenge_response(resp) -> bool:
    if resp.status_code in (401, 403):
        return True
    if resp.status_code in (301, 302, 303, 307, 308):
        location = (resp.headers.get("location") or "").lower()
        return any(token in location for token in AUTH_CHALLENGE_REDIRECT_TOKENS)
    return False


async def verify_bandcamp_identity(identity_token: str) -> dict:
    cookies = {"identity": identity_token}
    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            follow_redirects=False,
            headers=BANDCAMP_API_HEADERS,
            cookies=cookies,
        ) as client:
            resp = await client.get("https://bandcamp.com/api/fan/2/collection_summary")
            if is_bandcamp_auth_challenge_response(resp):
                raise BandcampAuthError("Bandcamp Session Cookie 已過期或遭拒絕，請重新登入並複製最新 Cookie。")

            fan_id = None
            username = None
            if resp.status_code == 200:
                try:
                    fan_id, username = _extract_fan_identity_from_summary_json(resp.json())
                except Exception:
                    pass

            if not fan_id or not username:
                home_resp = await client.get(
                    "https://bandcamp.com/",
                    headers={**BANDCAMP_API_HEADERS, "Accept": "text/html,application/xhtml+xml"},
                )
                if home_resp.status_code == 200:
                    fb_id, fb_user = _extract_fan_identity_from_pagedata_html(home_resp.text)
                    fan_id = fan_id or fb_id
                    username = username or fb_user

            if not fan_id:
                raise BandcampAuthError("無法驗證 Bandcamp 登入狀態（Cookie 可能已過期或非登入態）。")

            resolved_user = username or f"fan-{fan_id}"
            logger.info(f"Bandcamp 帳號驗證成功：@{resolved_user}")
            return {"fan_id": str(fan_id), "username": resolved_user}
    except BandcampAuthError:
        raise
    except httpx.HTTPError:
        logger.warning("連線至 Bandcamp 驗證端點時發生網路錯誤。")
        raise BandcampAuthError("無法連線至 Bandcamp 驗證伺服器，請稍後再試。")
