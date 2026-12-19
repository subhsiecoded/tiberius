import base64
import hashlib
import hmac
import json
import time
from urllib.parse import urlparse

from app.config import get_settings

TTL_SECONDS = 14 * 24 * 3600


def _key() -> bytes:
    s = get_settings()
    secret = s.terminal_backend_token or s.app_secret_key or "dev-only-change-me"
    return hashlib.sha256(("linkguard:" + secret).encode()).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(url: str, home: str | None = None, ttl: int = TTL_SECONDS) -> str:
    body = {"u": url, "x": int(time.time()) + ttl}
    if home:
        body["h"] = home
    raw = json.dumps(body, separators=(",", ":")).encode()
    mac = hmac.new(_key(), raw, hashlib.sha256).digest()[:18]
    return f"{_b64(raw)}.{_b64(mac)}"


def verify(token: str) -> dict | None:
    try:
        raw_part, mac_part = token.split(".", 1)
        raw = _unb64(raw_part)
        if not hmac.compare_digest(hmac.new(_key(), raw, hashlib.sha256).digest()[:18], _unb64(mac_part)):
            return None
        body = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(body, dict) or not isinstance(body.get("u"), str) or int(body.get("x") or 0) < time.time():
        return None
    return body


def safe_http_url(url: str | None) -> bool:
    if not isinstance(url, str) or len(url) > 2000:
        return False
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme == "https" and bool(p.hostname) and "." in (p.hostname or "") and not p.username and not p.password
