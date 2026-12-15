import asyncio
import json
import math
import socket
import threading
import time

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

CODE = "K7P2QX9MTB4Z"
COOKIE = "tiberius_session"
TOKEN = "fake-session-token"
NOW = time.time()


def quote(symbol: str, i: int = 0) -> dict:
    base = 1000 + 137 * (sum(map(ord, symbol)) % 40)
    change = round(math.sin(i + len(symbol)) * 1.8, 2)
    return {"symbol": symbol, "ltp": round(base * (1 + change / 100), 2), "change": round(base * change / 100, 2), "change_pct": change,
            "open": base, "high": base * 1.02, "low": base * 0.98, "prev_close": base, "volume": 1234567, "bid": base - 0.5,
            "ask": base + 0.5, "total_buy_qty": 52000, "total_sell_qty": 41000, "ts": NOW}


BOARD = {
    "headline": [
        {"label": "Nifty 50", "symbol": "^NSEI", "ltp": 24912.4, "change": 104.2, "change_pct": 0.42, "live": True},
        {"label": "Sensex", "symbol": "^BSESN", "ltp": 82011.7, "change": 301.5, "change_pct": 0.37, "live": True},
        {"label": "Nifty Bank", "symbol": "^NSEBANK", "ltp": 53980.1, "change": -97.3, "change_pct": -0.18, "live": True},
        {"label": "India VIX", "symbol": "^INDIAVIX", "ltp": 13.12, "change": -0.32, "change_pct": -2.4, "live": True},
    ],
    "sectors": [{"label": f"Nifty {n}", "symbol": f"^CNX{n.upper()}", "ltp": 10000 + i * 900, "change_pct": round(1.4 - i * 0.45, 2)}
                for i, n in enumerate(["IT", "Auto", "Pharma", "FMCG", "Metal", "Realty"])],
    "global": [{"label": "S&P 500", "symbol": "^GSPC", "ltp": 6123.4, "change_pct": -0.21}, {"label": "USD/INR", "symbol": "USDINR=X", "ltp": 84.92, "change_pct": 0.05}],
    "heatmap": [
        {"industry": "Information Technology", "avg_change_pct": 1.1, "tiles": [{"symbol": s, "change_pct": c} for s, c in
                                                                              [("TCS.NS", 1.6), ("INFY.NS", 1.2), ("HCLTECH.NS", 0.9), ("WIPRO.NS", -0.4)]]},
        {"industry": "Financial Services", "avg_change_pct": -0.3, "tiles": [{"symbol": s, "change_pct": c} for s, c in
                                                                            [("HDFCBANK.NS", -0.2), ("ICICIBANK.NS", 0.4), ("KOTAKBANK.NS", -1.1), ("SBIN.NS", -0.6)]]},
    ],
    "breadth": {"nifty50": {"advancers": 31, "decliners": 19, "unchanged": 0, "total": 50}, "market": {"advancers": 1342, "decliners": 801, "total": 2214}},
    "movers": {"gainers": [{"symbol": "TCS.NS", "ltp": 4210.5, "change_pct": 1.6}], "losers": [{"symbol": "KOTAKBANK.NS", "ltp": 1702.0, "change_pct": -1.1}],
               "active": [{"symbol": "HDFCBANK.NS", "ltp": 1720.0, "turnover": 21_000_000_000}]},
    "market_status": {"label": "Open", "open": True}, "refresh_ms": 1000, "as_of": NOW, "served_at": NOW,
}

STATE = {
    "as_of": NOW, "session": "open", "narrative": "Nifty 24,912.40 (+0.42%); 1,342 advancing vs 801 declining.",
    "regime": {"score": 31, "label": "Constructive", "key": "constructive", "components": [
        {"key": "trend", "label": "Trend", "score": 38, "note": "Nifty +0.42% today"},
        {"key": "breadth", "label": "Breadth", "score": 55, "note": "1,342 up vs 801 down"},
        {"key": "volatility", "label": "Volatility", "score": 41, "note": "India VIX 13.12"},
        {"key": "flows", "label": "Institutional flows", "score": -18, "note": "FII -1,204 cr"}]},
    "playbook": {"intraday": "Lean long on pullbacks in Capital Goods; take quick profits on gap-ups.", "swing": "Selective buying of leaders."},
    "indices": BOARD["headline"], "breadth": {"total": 2214, "advancers": 1342, "decliners": 801},
    "industries": [{"industry": n, "median_change_pct": m} for n, m in [("Capital Goods", 1.34), ("IT", 0.88), ("FMCG", -0.12), ("Realty", -0.92)]],
    "derivatives": {"nifty": {"pcr_oi": 1.0}}, "flows": {"fii": {"net_cr": -1204}, "dii": {"net_cr": 1880}}, "coverage": {"stocks": 2214, "live_overlay": 500},
}


def advisor(horizon: str) -> dict:
    ideas = []
    for i, (name, sym, setup, entry, stop, t1, t2, side) in enumerate([
            ("Persistent Systems", "PERSISTENT.NS", "Opening-range breakout", 5412.5, 5361.0, 5464.0, 5515.5, "long"),
            ("Bharat Electronics", "BEL.NS", "VWAP pullback", 418.35, 413.9, 422.8, 427.25, "long"),
            ("Kotak Mahindra Bank", "KOTAKBANK.NS", "Opening-range breakdown", 1702.0, 1716.4, 1687.6, 1673.2, "short")]):
        ideas.append({"symbol": sym, "name": name, "side": side, "setup": setup, "entry": entry, "stop": stop, "targets": [t1, t2], "rr": 2.0,
                      "qty": 19, "capital": round(19 * entry, 2), "risk_amount": 980.0, "confidence": 78 - i * 7, "entry_note": f"Buy above {entry}",
                      "reasons": ["Up 2.10% vs Nifty +0.42%", "Volume 2.4x normal"], "risks": ["Exit by 15:15 IST"], "time_exit": "15:15 IST",
                      "industry": "Information Technology"})
    return {"horizon": horizon, "label": horizon.title(), "session_label": "Market open", "generated_at": NOW, "ideas": ideas,
            "summary": "Best setup: Persistent Systems - opening-range breakout.", "market_state": STATE["regime"],
            "exposure": {"positions": 3, "capital": 150000, "risk": 2900}, "disclaimer": "Research, not personalised advice."}


class FakeSite:
    def __init__(self):
        self.port = _free_port()
        self.requested = 0
        self.logins = []
        self.asks = []
        routes = [
            Route("/api/auth/config", self.config), Route("/api/auth/request-code", self.request_code, methods=["POST"]),
            Route("/api/login", self.login, methods=["POST"]), Route("/api/logout", self.logout, methods=["POST"]),
            Route("/api/ws-ticket", self.ticket), Route("/api/backend/{path:path}", self.backend, methods=["GET", "POST"]),
            WebSocketRoute("/ws/ticks", self.ws),
        ]
        self.app = Starlette(routes=routes)
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="error", lifespan="off"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self):
        self.thread.start()
        while not self.server.started:
            time.sleep(0.02)
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=5)

    def authed(self, request: Request) -> bool:
        return request.cookies.get(COOKIE) == TOKEN and request.headers.get("user-agent", "").startswith("tiberius-terminal/")

    async def config(self, request):
        return JSONResponse({"totp": False, "inbox": "su••••2@gmail.com", "email_ready": True, "session_hours": 12})

    async def request_code(self, request):
        if request.headers.get("origin") != self.url:
            return JSONResponse({"detail": "Cross-site request refused."}, 403)
        self.requested += 1
        return JSONResponse({"ok": True, "detail": "Sent to su••••2@gmail.com. It's valid until 15:10 IST."})

    async def login(self, request):
        if request.headers.get("origin") != self.url:
            return JSONResponse({"detail": "Cross-site request refused."}, 403)
        body = await request.json()
        self.logins.append(body)
        if body.get("code", "").replace("-", "") != CODE:
            return JSONResponse({"detail": "That access code is wrong or has expired. Check the latest email."}, 401)
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE, TOKEN, max_age=43200, httponly=True, samesite="strict", path="/")
        return response

    async def logout(self, request):
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE)
        return response

    async def ticket(self, request):
        if not self.authed(request):
            return JSONResponse({"detail": "Unauthorized"}, 401)
        return JSONResponse({"ticket": "t-123", "wsBaseUrl": f"ws://127.0.0.1:{self.port}"})

    async def backend(self, request: Request):
        if not self.authed(request):
            return JSONResponse({"detail": "Unauthorized"}, 401)
        path = request.path_params["path"]
        q = request.query_params
        if path == "ai/status":
            return JSONResponse({"ok": True})
        if path == "market/board":
            return JSONResponse(BOARD)
        if path == "ai/market-state":
            return JSONResponse(STATE)
        if path == "ai/advisor":
            return JSONResponse(advisor(q.get("horizon", "intraday")))
        if path == "market/quotes":
            return JSONResponse([quote(s, i) for i, s in enumerate(q.get("symbols", "").split(",")) if s])
        if path.startswith("market/quote/"):
            return JSONResponse(quote(path.split("/")[-1]))
        if path.startswith("market/candles/"):
            return JSONResponse([{"time": NOW - (60 - i) * 86400, "open": 100 + i, "high": 102 + i, "low": 99 + i, "close": 100 + i + 3 * math.sin(i / 3), "volume": 1000}
                                 for i in range(60)])
        if path.startswith("market/indicators/"):
            return JSONResponse({"sma20": 150.1, "ema12": 151.2, "ema26": 149.8, "rsi14": 58.3})
        if path == "ai/ask/stream" and request.method == "POST":
            body = await request.json()
            self.asks.append(body)

            async def events():
                for label in ("Read the whole market live", "Scanned the market for trade setups"):
                    yield f"event: progress\ndata: {json.dumps({'label': label})}\n\n"
                    await asyncio.sleep(0.05)
                answer = {"answer": "## Verdict\nTCS looks **constructive** for a swing trade.\n\n- Buy near 4,180\n- Stop 4,090", "reasoning": [{"title": "Read the market", "detail": "Constructive +31"}], "tools_used": [{"tool": "market_state"}]}
                yield f"event: answer\ndata: {json.dumps(answer)}\n\n"
            return StreamingResponse(events(), media_type="text/event-stream")
        return JSONResponse({"detail": "not found"}, 404)

    async def ws(self, websocket: WebSocket):
        if websocket.query_params.get("ticket") != "t-123":
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            first = json.loads(await websocket.receive_text())
            await websocket.send_text(json.dumps({"type": "board", "board": BOARD}))
            for i in range(200):
                for sym in first.get("subscribe", [])[:5]:
                    await websocket.send_text(json.dumps({"type": "tick", **quote(sym, i)}))
                await websocket.send_text(json.dumps({"type": "heartbeat"}))
                await asyncio.sleep(0.2)
        except WebSocketDisconnect:
            pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


__all__ = ["FakeSite", "CODE", "Response"]
