import asyncio
import json
import random
import time
from typing import Awaitable, Callable
from urllib.parse import urlencode, urlsplit

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, InvalidURI, WebSocketException

from . import config
from .client import ApiClient, ApiError
from .session import AuthRequired
from .storage import _clean_symbols

OnTick = Callable[[dict], Awaitable[None]]
OnBoard = Callable[[dict], Awaitable[None]]
OnStatus = Callable[[str], Awaitable[None]]
FATAL_CLOSE = {1002, 1003, 1007, 1008}


def stream_url(ticket: dict) -> str:
    base = str(ticket.get("wsBaseUrl") or "").rstrip("/")
    parts = urlsplit(base)
    if parts.scheme not in ("ws", "wss") or not parts.hostname:
        raise ApiError("The site didn't provide a valid live-stream address.")
    url = f"{base}/ws/ticks"
    if ticket.get("ticket"):
        url += "?" + urlencode({"ticket": ticket["ticket"]})
    return url


class TickStream:
    def __init__(self, api: ApiClient, symbols: list[str] | None = None, board: bool = True):
        self.api = api
        self._wanted: set[str] = set(_clean_symbols(symbols or []))
        self._subscribed: set[str] = set()
        self._ws = None
        self._stopped = False
        self._board = board
        target = getattr(api, "target", None)
        self.origin = target.site.rstrip("/") if target is not None and target.remote else None
        self.last_message = 0.0
        self.status = "connecting"

    def update_symbols(self, symbols: list[str]) -> None:
        self._wanted = set(_clean_symbols(symbols))
        if self._ws is not None:
            asyncio.get_running_loop().create_task(self._sync())

    async def _sync(self) -> None:
        ws = self._ws
        if ws is None:
            return
        add = sorted(self._wanted - self._subscribed)
        drop = sorted(self._subscribed - self._wanted)
        try:
            if add:
                await ws.send(json.dumps({"subscribe": add}))
                self._subscribed |= set(add)
            if drop:
                await ws.send(json.dumps({"unsubscribe": drop}))
                self._subscribed -= set(drop)
        except ConnectionClosed:
            pass

    def stop(self) -> None:
        self._stopped = True
        ws = self._ws
        if ws is not None:
            asyncio.get_running_loop().create_task(ws.close())

    async def _set(self, on_status: OnStatus, status: str) -> None:
        self.status = status
        await on_status(status)

    async def run(self, on_tick: OnTick, on_status: OnStatus, on_board: OnBoard | None = None) -> None:
        backoff = 1.0
        while not self._stopped:
            await self._set(on_status, "reconnecting" if backoff > 1.0 else "connecting")
            try:
                url = stream_url(await self.api.ws_ticket())
                async with connect(url, origin=self.origin, user_agent_header=config.USER_AGENT, open_timeout=12, ping_interval=20,
                                   ping_timeout=20, close_timeout=3, max_size=2 ** 21) as ws:
                    self._ws = ws
                    self._subscribed = set()
                    backoff = 1.0
                    await ws.send(json.dumps({"subscribe": sorted(self._wanted), "board": self._board}))
                    self._subscribed = set(self._wanted)
                    await self._set(on_status, "live")
                    self.last_message = time.time()
                    while not self._stopped:
                        remaining = config.HEARTBEAT_TIMEOUT_SECONDS - (time.time() - self.last_message)
                        if remaining <= 0:
                            await self._set(on_status, "stale")
                            break
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
                        except asyncio.TimeoutError:
                            continue
                        self.last_message = time.time()
                        try:
                            message = json.loads(raw)
                        except ValueError:
                            continue
                        kind = message.get("type")
                        if kind == "heartbeat":
                            continue
                        if kind == "board" and isinstance(message.get("board"), dict):
                            if on_board:
                                await on_board(message["board"])
                            continue
                        if isinstance(message.get("symbol"), str):
                            await on_tick(message)
            except AuthRequired:
                await self._set(on_status, "signed-out")
                return
            except ConnectionClosed as exc:
                code = exc.rcvd.code if exc.rcvd else None
                if code in FATAL_CLOSE:
                    await self._set(on_status, "blocked")
                    backoff = 300.0
            except ApiError:
                await self._set(on_status, "polling")
                backoff = max(backoff, 30.0)
            except (InvalidStatus, InvalidURI, WebSocketException, OSError, asyncio.TimeoutError):
                pass
            finally:
                self._ws = None
            if self._stopped:
                break
            await self._set(on_status, "reconnecting" if backoff < 300 else "blocked")
            await asyncio.sleep(min(backoff, config.RECONNECT_MAX_BACKOFF_SECONDS if backoff < 300 else 300) * (0.8 + random.random() * 0.4))
            backoff = min(backoff * 2, 300.0 if backoff >= 300 else config.RECONNECT_MAX_BACKOFF_SECONDS)
