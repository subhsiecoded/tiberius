import asyncio
import json
import random
from dataclasses import dataclass
from typing import Awaitable, Callable
from urllib.parse import quote

import httpx

from . import config
from .session import AuthRequired, SiteSession


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class Target:
    mode: str
    site: str = config.DEFAULT_SITE
    api_base: str = config.API_BASE
    ws_base: str = config.WS_BASE
    token: str = config.BACKEND_TOKEN

    @property
    def remote(self) -> bool:
        return self.mode == "remote"

    @property
    def label(self) -> str:
        return self.site.removeprefix("https://") if self.remote else self.api_base.removeprefix("http://")


OnProgress = Callable[[str], Awaitable[None] | None]
TRANSIENT = {502, 503, 504}


def parse_sse(buffer: str) -> tuple[list[tuple[str, dict]], str]:
    events = []
    while "\n\n" in buffer:
        block, buffer = buffer.split("\n\n", 1)
        name = "message"
        data = []
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        if data:
            try:
                events.append((name, json.loads("\n".join(data))))
            except ValueError:
                pass
    return events, buffer


class ApiClient:
    def __init__(self, target: Target | None = None, session: SiteSession | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.target = target or Target(mode="local")
        self.session = session
        if self.target.remote:
            if session is None:
                raise ValueError("Remote mode needs a signed-in site session")
            self._client = session.client
            self._prefix = "/api/backend/"
            self._owns_client = False
        else:
            headers = {"User-Agent": config.USER_AGENT}
            if self.target.token:
                headers["X-Terminal-Server-Token"] = self.target.token
            self._client = httpx.AsyncClient(base_url=self.target.api_base, timeout=12.0, headers=headers, transport=transport)
            self._prefix = "/api/"
            self._owns_client = True

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _url(self, path: str) -> str:
        clean = path.lstrip("/").removeprefix("api/")
        return self._prefix + clean

    def _headers(self, post: bool) -> dict:
        if post and self.target.remote and self.session:
            return self.session.origin_headers()
        return {"Content-Type": "application/json"} if post else {}

    @staticmethod
    def _error(response: httpx.Response) -> ApiError:
        detail = response.text
        try:
            data = response.json()
            detail = data.get("detail", detail) if isinstance(data, dict) else detail
        except ValueError:
            pass
        if isinstance(detail, list):
            detail = "; ".join(str(item.get("msg", item)) if isinstance(item, dict) else str(item) for item in detail)
        return ApiError(str(detail)[:400] or f"Request failed ({response.status_code})", status_code=response.status_code)

    async def _request(self, method: str, path: str, *, params: dict | None = None, body: dict | None = None,
                       timeout: float | None = None, attempts: int = 3):
        url = self._url(path)
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        last: Exception | None = None
        for attempt in range(attempts):
            try:
                response = await self._client.request(
                    method, url, params=clean or None,
                    content=json.dumps(body).encode() if body is not None else None,
                    headers=self._headers(method == "POST"),
                    timeout=timeout if timeout is not None else 12.0,
                )
            except httpx.TimeoutException as exc:
                last = ApiError("The request timed out.")
                if method == "POST":
                    raise last from exc
            except httpx.TransportError as exc:
                where = self.target.label
                last = ApiError(f"Can't reach {where} - check your connection.")
                _ = exc
            else:
                if response.status_code == 401 and self.target.remote:
                    if self.session:
                        self.session.forget()
                    raise AuthRequired("Your session ended - sign in again.")
                if response.status_code in TRANSIENT and attempt + 1 < attempts and method == "GET":
                    last = self._error(response)
                elif not response.is_success:
                    raise self._error(response)
                else:
                    return response.json()
            await asyncio.sleep(min(4.0, 0.4 * 2 ** attempt) * (0.75 + random.random() / 2))
        raise last or ApiError("Request failed")

    async def _get(self, path: str, _request_timeout: float | None = None, **params):
        return await self._request("GET", path, params=params, timeout=_request_timeout)

    async def _post(self, path: str, body: dict, _request_timeout: float | None = None):
        return await self._request("POST", path, body=body, timeout=_request_timeout, attempts=1)

    async def ask(self, prompt: str, history: list[dict] | None = None, profile: dict | None = None, mode: str = "auto") -> dict:
        return await self._post("ai/ask", {"prompt": prompt[:4000], "history": history or [], "profile": profile or None, "mode": mode},
                                _request_timeout=config.AI_REQUEST_TIMEOUT_SECONDS)

    async def ask_stream(self, prompt: str, history: list[dict] | None = None, profile: dict | None = None, mode: str = "auto",
                         on_progress: OnProgress | None = None) -> dict:
        body = {"prompt": prompt[:4000], "history": history or [], "profile": profile or None, "mode": mode}
        try:
            async with self._client.stream("POST", self._url("ai/ask/stream"), content=json.dumps(body).encode(),
                                           headers=self._headers(True), timeout=httpx.Timeout(config.AI_REQUEST_TIMEOUT_SECONDS, connect=10.0)) as response:
                if response.status_code == 401 and self.target.remote:
                    if self.session:
                        self.session.forget()
                    raise AuthRequired("Your session ended - sign in again.")
                if response.status_code == 404:
                    return await self.ask(prompt, history, profile, mode)
                if not response.is_success:
                    await response.aread()
                    raise self._error(response)
                if "text/event-stream" not in response.headers.get("content-type", ""):
                    await response.aread()
                    return response.json()
                buffer, answer, failure = "", None, None
                async for chunk in response.aiter_text():
                    events, buffer = parse_sse(buffer + chunk.replace("\r\n", "\n"))
                    for name, data in events:
                        if name == "progress" and on_progress:
                            result = on_progress(str(data.get("label") or ""))
                            if asyncio.iscoroutine(result):
                                await result
                        elif name == "answer":
                            answer = data
                        elif name == "error":
                            failure = ApiError(str(data.get("detail") or "tiberius AI couldn't answer"))
                if failure:
                    raise failure
                if not answer:
                    raise ApiError("The answer stream ended early - try again.")
                return answer
        except httpx.TimeoutException as exc:
            raise ApiError("tiberius AI took too long - try a narrower question.") from exc
        except httpx.TransportError as exc:
            raise ApiError(f"Can't reach {self.target.label}.") from exc

    async def briefing(self, profile: dict | None = None) -> dict:
        return await self._post("ai/briefing", {"profile": profile or None}, _request_timeout=config.AI_REQUEST_TIMEOUT_SECONDS)

    async def ai_status(self) -> dict:
        return await self._get("ai/status")

    async def board(self) -> dict:
        return await self._get("market/board", _request_timeout=20.0)

    async def tape(self, since: int = 0) -> dict:
        return await self._get("market/tape", _request_timeout=30.0, since=since)

    async def market_state(self) -> dict:
        return await self._get("ai/market-state", _request_timeout=75.0)

    async def advisor(self, horizon: str, capital: float | None = None, risk_pct: float | None = None,
                      appetite: str = "medium", max_positions: int = 5) -> dict:
        return await self._get("ai/advisor", _request_timeout=100.0, horizon=horizon, capital=capital, risk_pct=risk_pct,
                               appetite=appetite, max_positions=max_positions)

    async def get_quote(self, symbol: str) -> dict:
        return await self._get(f"market/quote/{quote(symbol, safe='')}")

    async def get_quotes_batch(self, symbols: list[str]) -> list[dict]:
        if not symbols:
            return []
        return await self._get("market/quotes", symbols=",".join(symbols[:50]))

    async def get_candles(self, symbol: str, interval: str) -> list[dict]:
        return await self._get(f"market/candles/{quote(symbol, safe='')}", interval=interval)

    async def stock_detail(self, symbol: str) -> dict:
        return await self._get(f"market/stock/{quote(symbol, safe='')}", _request_timeout=40.0)

    async def get_indicators(self, symbol: str, interval: str) -> dict:
        return await self._get(f"market/indicators/{quote(symbol, safe='')}", interval=interval)

    async def get_movers(self, category: str) -> list[dict]:
        return await self._get("market/movers", category=category)

    async def get_india_screener(self, **params) -> dict:
        return await self._get("market/india/screener", _request_timeout=95.0, **params)

    async def news_top(self, hours: int = 24) -> dict:
        return await self._get("research/news/top", hours=hours, limit=25)

    async def news_trends(self, hours: int = 24) -> dict:
        return await self._get("research/news/trends", hours=hours)

    async def news_company(self, symbol: str) -> dict:
        return await self._get(f"research/news/company/{quote(symbol, safe='')}")

    async def brief(self) -> dict:
        return await self._get("research/brief", _request_timeout=60.0)

    async def compare(self, symbols: list[str], range_: str = "1y") -> dict:
        return await self._get("research/compare", symbols=",".join(symbols), range=range_)

    async def backtest(self, symbol: str, strategy: str, params: dict, range_: str = "5y", cost: float = 0.1) -> dict:
        return await self._get(f"research/backtest/{quote(symbol, safe='')}", strategy=strategy, range=range_, cost=cost, **params)

    async def portfolio(self, holdings: str, range_: str = "1y") -> dict:
        return await self._get("research/portfolio", holdings=holdings, range=range_)

    async def get_news(self, symbol: str) -> dict:
        return await self._get(f"market/news/{quote(symbol, safe='')}")

    async def get_ipos(self) -> dict:
        return await self._get("market/ipos")

    async def search(self, query: str) -> list[dict]:
        return await self._get("instruments/search", q=query)

    async def search_india(self, query: str | None = None, limit: int = 20, offset: int = 0) -> dict:
        return await self._get("instruments/india", q=query, limit=limit, offset=offset)

    async def ai_suggest(self, symbols: list[str] | None = None, universe: str = "custom", horizon: int = 10,
                         risk: str = "medium", top: int = 5) -> dict:
        return await self._get("ai/suggest", _request_timeout=config.AI_REQUEST_TIMEOUT_SECONDS,
                               symbols=",".join(symbols) if symbols else None, universe=universe, horizon=horizon, risk=risk, top=top)

    async def ws_ticket(self) -> dict:
        if not self.target.remote or not self.session:
            return {"wsBaseUrl": self.target.ws_base, "ticket": None}
        try:
            response = await self.session.client.get("/api/ws-ticket", timeout=12.0)
        except httpx.HTTPError as exc:
            raise ApiError("Couldn't get a live-stream ticket.") from exc
        if response.status_code == 401:
            self.session.forget()
            raise AuthRequired("Your session ended - sign in again.")
        if not response.is_success:
            raise self._error(response)
        return response.json()
