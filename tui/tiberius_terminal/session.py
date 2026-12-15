import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from . import config
from .secure_store import SessionStore

CODE_ALPHABET = re.compile(r"[0-9A-HJKMNP-TV-Z]{12}")


class AuthRequired(Exception):
    pass


class SignInError(Exception):
    def __init__(self, message: str, status: int | None = None, retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


@dataclass
class SignInSettings:
    totp: bool = False
    inbox: str = "your inbox"
    email_ready: bool = True
    session_hours: int = 12


def normalize_site(site: str) -> str:
    raw = site.strip()
    if not re.match(r"^https?://", raw):
        raw = "https://" + raw
    parts = urlsplit(raw)
    if not parts.hostname:
        raise ValueError(f"'{site}' is not a website address")
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not local:
        raise ValueError("The site must use https://")
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{parts.hostname}{port}"


GROUPED_CODE = re.compile(r"(?<![0-9A-Z])([0-9A-Z]{4})[\s-]?([0-9A-Z]{4})[\s-]?([0-9A-Z]{4})(?![0-9A-Z])")
LOOKALIKES = str.maketrans({"O": "0", "I": "1", "L": "1"})


def clean_code(raw: str) -> str:
    upper = raw.upper()
    letters = re.sub(r"[^0-9A-Z]", "", upper).translate(LOOKALIKES)
    if len(letters) > 12:
        for match in reversed(GROUPED_CODE.findall(upper)):
            candidate = "".join(match).translate(LOOKALIKES)
            if CODE_ALPHABET.fullmatch(candidate):
                return candidate
    return letters[:12]


def format_code(raw: str) -> str:
    code = clean_code(raw)
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def _detail(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict) and isinstance(data.get("detail"), str):
            return data["detail"]
    except ValueError:
        pass
    return f"The site answered {response.status_code}"


class SiteSession:
    def __init__(self, site: str, store: SessionStore | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.site = normalize_site(site)
        self.store = store or SessionStore(config.SESSION_FILE)
        self.host = urlsplit(self.site).hostname or ""
        self.client = httpx.AsyncClient(
            base_url=self.site,
            headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"},
            timeout=httpx.Timeout(20.0, connect=10.0),
            follow_redirects=False,
            transport=transport,
            http2=False,
        )
        self.cookie_name: str | None = None
        self.expires: float = 0.0
        saved = self.store.load(self.site)
        if saved:
            self._install_cookie(saved["name"], saved["value"])
            self.expires = float(saved["expires"])

    @property
    def signed_in(self) -> bool:
        return bool(self.cookie_name) and self.expires > time.time()

    def _install_cookie(self, name: str, value: str) -> None:
        self.client.cookies.set(name, value, domain=self.host, path="/")
        self.cookie_name = name

    def origin_headers(self) -> dict:
        return {"Origin": self.site, "Content-Type": "application/json"}

    async def settings(self) -> SignInSettings:
        try:
            response = await self.client.get("/api/auth/config")
        except httpx.HTTPError as exc:
            raise SignInError(f"Can't reach {self.site} - check your internet connection") from exc
        if response.status_code != 200:
            return SignInSettings()
        data = response.json()
        return SignInSettings(totp=bool(data.get("totp")), inbox=str(data.get("inbox") or "your inbox"),
                              email_ready=bool(data.get("email_ready", True)), session_hours=int(data.get("session_hours") or 12))

    async def request_code(self) -> str:
        try:
            response = await self.client.post("/api/auth/request-code", content=b"{}", headers=self.origin_headers())
        except httpx.HTTPError as exc:
            raise SignInError(f"Can't reach {self.site}") from exc
        if response.status_code != 200:
            raise SignInError(_detail(response), response.status_code, int(response.headers.get("Retry-After") or 0) or None)
        return str(response.json().get("detail") or "Code sent.")

    async def sign_in(self, code: str, otp: str = "", session_hours: int = 12) -> None:
        body = {"code": format_code(code), "otp": re.sub(r"\D", "", otp)}
        try:
            response = await self.client.post("/api/login", json=body, headers=self.origin_headers())
        except httpx.HTTPError as exc:
            raise SignInError(f"Can't reach {self.site}") from exc
        if response.status_code != 200:
            raise SignInError(_detail(response), response.status_code, int(response.headers.get("Retry-After") or 0) or None)
        cookie = next(((c.name, c.value, c.expires) for c in self.client.cookies.jar if c.name.endswith("tiberius_session") and c.value), None)
        if not cookie:
            raise SignInError("Signed in, but the site didn't return a session. Try again.")
        name, value, expires = cookie
        self.expires = float(expires) if expires else time.time() + session_hours * 3600
        self._install_cookie(name, value)
        self.store.save(self.site, name, value, self.expires)

    async def verify(self) -> bool:
        if not self.cookie_name:
            return False
        try:
            response = await self.client.get("/api/backend/ai/status")
        except httpx.HTTPError:
            return True
        if response.status_code == 401:
            self.forget()
            return False
        return True

    def forget(self) -> None:
        self.store.clear()
        self.client.cookies.clear()
        self.cookie_name = None
        self.expires = 0.0

    async def sign_out(self) -> None:
        try:
            await self.client.post("/api/logout", content=b"{}", headers=self.origin_headers())
        except httpx.HTTPError:
            pass
        self.forget()

    async def close(self) -> None:
        await self.client.aclose()
