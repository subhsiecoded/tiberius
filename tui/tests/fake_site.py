import asyncio
import json
import math
import socket
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

RESEARCH = json.loads((Path(__file__).parent / "fixtures" / "research.json").read_text())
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
        {"label": "Nifty 50", "symbol": "^NSEI", "ltp": 24912.4, "change": 104.2, "change_pct": 0.42, "high": 24960.0, "low": 24790.5, "live": True},
        {"label": "Sensex", "symbol": "^BSESN", "ltp": 82011.7, "change": 301.5, "change_pct": 0.37, "high": 82100.0, "low": 81650.2, "live": True},
        {"label": "Nifty Bank", "symbol": "^NSEBANK", "ltp": 53980.1, "change": -97.3, "change_pct": -0.18, "high": 54210.0, "low": 53890.0, "live": True},
        {"label": "Fin Service", "symbol": "^CNXFIN", "ltp": 25640.2, "change": -40.1, "change_pct": -0.16, "high": 25720.0, "low": 25590.0, "live": True},
        {"label": "Midcap 50", "symbol": "^NSEMDCP50", "ltp": 16020.8, "change": 88.3, "change_pct": 0.55, "high": 16044.0, "low": 15901.0, "live": True},
        {"label": "Bankex", "symbol": "^BSEBANKEX", "ltp": 61200.4, "change": -120.0, "change_pct": -0.2, "high": 61420.0, "low": 61100.0, "live": True},
        {"label": "India VIX", "symbol": "^INDIAVIX", "ltp": 13.12, "change": -0.32, "change_pct": -2.4, "high": 13.6, "low": 12.9, "live": True},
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
    "derivatives": {"nifty": {"pcr_oi": 1.12, "max_pain": 24900, "atm_iv_pct": 11.8, "expected_range_1sd": [24610.0, 25215.0],
                              "resistance_call_oi": [{"strike": 25200, "oi": 9e6}], "support_put_oi": [{"strike": 24700, "oi": 8e6}]}},
    "flows": {"fii": {"net_cr": -1204}, "dii": {"net_cr": 1880}}, "coverage": {"stocks": 2214, "live_overlay": 500},
    "segments": [{"segment": "large", "median_change_pct": 0.31}, {"segment": "mid", "median_change_pct": 0.52}, {"segment": "small", "median_change_pct": -0.12}],
    "leaders": {"gainers": [{"symbol": "SUZLON.NS", "name": "Suzlon", "ltp": 61.2, "change_pct": 7.9}],
                "losers": [{"symbol": "PAYTM.NS", "name": "Paytm", "ltp": 912.0, "change_pct": -5.1}]},
    "global": [{"label": l, "symbol": s, "group": g, "ltp": p, "change_pct": c} for l, s, g, p, c in [
        ("S&P 500", "^GSPC", "us", 6123.4, -0.21), ("Nasdaq", "^IXIC", "us", 19876.2, -0.44), ("Dow Jones", "^DJI", "us", 44110.0, 0.12),
        ("Nikkei 225", "^N225", "asia", 39880.1, 0.8), ("Hang Seng", "^HSI", "asia", 20110.5, -1.1), ("FTSE 100", "^FTSE", "europe", 8301.0, 0.2),
        ("DAX", "^GDAXI", "europe", 20112.0, 0.35), ("USD/INR", "USDINR=X", "fx", 84.92, 0.05), ("US 10Y yield", "^TNX", "rates", 4.41, 0.6),
        ("Brent crude", "BZ=F", "commodity", 74.1, 0.9), ("Gold", "GC=F", "commodity", 2650.0, -0.3), ("Bitcoin", "BTC-USD", "crypto", 98000.0, 1.4)]],
    "news": [{"title": "Sensex, Nifty open higher as IT stocks gain; Infosys, TCS lead", "source": "Economic Times"},
             {"title": "FIIs turn net sellers for third straight session", "source": "Mint"}],
}

STOCK = {
    "symbol": "TCS.NS", "name": "Tata Consultancy Services Limited", "index_industry": "Information Technology", "in_nifty500": True,
    "snapshot": {"market_cap": 1.52e13, "average_volume": 2100000, "relative_volume": 1.6, "fifty_two_week_high": 4592.0, "fifty_two_week_low": 3056.0,
                 "trailing_pe": 31.2, "price_to_book": 15.4},
    "profile": {"name": "Tata Consultancy Services Limited", "sector": "Technology", "industry": "Information Technology Services",
                "about": "Tata Consultancy Services provides IT services, consulting and business solutions worldwide.", "employees": 607354,
                "valuation": {"trailing_pe": 31.2, "forward_pe": 27.9, "price_to_book": 15.4, "ev_to_ebitda": 22.1},
                "profitability": {"roe_pct": 51.6, "operating_margin_pct": 24.6, "profit_margin_pct": 19.3},
                "growth": {"revenue_growth_pct": 5.6, "earnings_growth_pct": 7.4}, "balance_sheet": {"debt_to_equity": 0.09, "total_cash": 4.4e11},
                "per_share": {"eps_ttm": 134.2, "book_value": 271.0, "dividend_yield_pct": 1.8}, "risk": {"beta": 0.62},
                "analysts": {"recommendation": "buy", "analyst_count": 38, "target_mean": 4420.0, "target_low": 3500.0, "target_high": 5100.0},
                "events": {"next_results": ["2027-01-09"], "ex_dividend": "2026-10-17"}},
    "stats": {"return_pct": {"1w": 1.2, "1m": 3.4, "3m": -2.1, "6m": 5.5, "1y": 12.3, "3y": 31.0, "5y": 88.0}, "annualised_volatility_pct_1y": 21.4,
              "max_drawdown_pct_1y": -18.2, "pct_below_52w_high": -8.3, "high_52w": 4592.0, "low_52w": 3056.0, "last_close": 4180.0},
    "technicals": {"trend": "uptrend", "rsi14": 61.2, "rsi_label": "strong", "macd": 12.4, "macd_signal": 9.1, "macd_label": "bullish",
                   "sma20": 4120.0, "sma50": 4060.0, "sma200": 3900.0, "vs_sma20_pct": 1.4, "vs_sma50_pct": 2.9, "vs_sma200_pct": 7.1,
                   "atr14": 62.0, "atr14_pct": 1.48, "bb_lower": 4010.0, "bb_upper": 4250.0},
    "pivots": {"pivot": 4170.0, "r1": 4210.0, "r2": 4250.0, "r3": 4290.0, "s1": 4130.0, "s2": 4090.0, "s3": 4050.0},
    "actions": {"dividends": [{"date": "2026-10-17", "amount": 11.0}], "splits_and_bonus": []},
    "peers": [{"symbol": "INFY.NS", "ltp": 1620.0, "change_pct": 1.2, "pe": 24.1, "return_1y_pct": 9.0},
              {"symbol": "HCLTECH.NS", "ltp": 1810.0, "change_pct": 0.9, "pe": 27.0, "return_1y_pct": 21.0}],
    "news": [{"title": "TCS bags multi-year deal from European insurer", "source": "Business Standard"}], "errors": {},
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
                      "industry": "Information Technology", "weight_pct": 51.4,
                      "metrics": {"rvol": 2.4, "vs_vwap_pct": 0.62, "range_position": 0.91, "gap_pct": 0.4}})
    return {"horizon": horizon, "label": horizon.title(), "session_label": "Market open", "generated_at": NOW, "ideas": ideas,
            "summary": "Best setup: Persistent Systems - opening-range breakout.", "market_state": STATE["regime"],
            "exposure": {"positions": 3, "capital": 150000, "risk": 2900, "slots": 3, "slots_note": None},
            "method": ["Read all 2,214 listed NSE stocks for breadth and unusual volume", "Kept stocks breaking their 15-minute range on 1.5x volume"],
            "plan": {"core_index_pct": 55, "stocks_pct": 45, "note": "Put about 55% in a Nifty 50 index fund as the core."} if horizon == "longterm" else None,
            "disclaimer": "Research, not personalised advice."}


MODEL_STATUS = {"updated_at": NOW, "horizons": {
    "5": {"samples_learned": 410000, "track_record": {"scored_days": 900, "mean_rank_ic": 0.012, "ic_t_stat": 1.3, "top_pick_hit_rate": 0.53,
                                                      "verdict": "weak_edge"}},
    "10": {"samples_learned": 400000, "track_record": {"scored_days": 890, "mean_rank_ic": 0.031, "ic_t_stat": 2.4, "top_pick_hit_rate": 0.56,
                                                       "verdict": "edge"}},
    "20": {"samples_learned": 390000, "track_record": {"scored_days": 870, "mean_rank_ic": -0.004, "ic_t_stat": -0.3, "top_pick_hit_rate": 0.49,
                                                       "verdict": "no_edge"}}},
    "advisor": {"name": "tiberius AI"}}


class FakeSite:
    def __init__(self):
        self.tape_calls: list[int] = []
        self.research: list = []
        self.port = _free_port()
        self.requested = 0
        self.logins = []
        self.asks = []
        self.ws_origins = []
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
            return JSONResponse(MODEL_STATUS)
        if path == "market/board":
            return JSONResponse(BOARD)
        if path == "ai/market-state":
            return JSONResponse(STATE)
        if path == "ai/advisor":
            return JSONResponse(advisor(q.get("horizon", "intraday")))
        if path == "market/tape":
            since = int(q.get("since", 0))
            self.tape_calls.append(since)
            rows = [["RELIANCE.NS", 1340.5, 0.8, 9_000_000, NOW], ["TCS.NS", 4180.0, -1.2, 2_000_000, NOW], ["M&M.NS", 3450.0, 2.4, 3_000_000, NOW],
                    ["ONLYBSE.BO", 52.0, 4.0, 900, NOW]]
            names = {"RELIANCE.NS": ["Reliance Industries", "NSE", "EQ"], "TCS.NS": ["Tata Consultancy Services", "NSE", "EQ"],
                     "M&M.NS": ["Mahindra & Mahindra", "NSE", "EQ"], "ONLYBSE.BO": ["Only BSE Limited", "BSE", "X"]}
            return JSONResponse({"seq": 1000 + len(self.tape_calls), "full": not since, "rows": rows if not since else [], "source": "exchange",
                                 "stats": {"advancers": 2, "decliners": 1, "unchanged": 0, "total": 3}, "refresh_ms": 5000,
                                 **({} if since else {"names": names})})
        if path == "market/quotes":
            return JSONResponse([quote(s, i) for i, s in enumerate(q.get("symbols", "").split(",")) if s])
        if path.startswith("market/quote/"):
            return JSONResponse(quote(path.split("/")[-1]))
        if path.startswith("market/candles/"):
            step = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400, "1w": 604800}.get(q.get("interval", "1d"), 86400)
            base = quote(path.split("/")[-1])["prev_close"]
            closes = [base * (1 + 0.0004 * i - 0.012 + 0.008 * math.sin(i / 9)) for i in range(240)]
            return JSONResponse([{"ts": datetime.fromtimestamp(NOW - (240 - i) * step, timezone.utc).isoformat(), "open": c,
                                  "high": c * 1.002, "low": c * 0.998, "close": c, "volume": 1000 + 400 * (i % 7)}
                                 for i, c in enumerate(closes)])
        if path.startswith("market/stock/"):
            symbol = path.split("/")[-1]
            return JSONResponse({**STOCK, "symbol": symbol, "quote": quote(symbol)})
        if path.startswith("market/indicators/"):
            return JSONResponse({"sma20": 150.1, "ema12": 151.2, "ema26": 149.8, "rsi14": 58.3})
        if path.startswith("research/"):
            self.research.append((path, dict(q)))
            key = {"research/news/top": "top", "research/news/trends": "trends", "research/brief": "brief",
                   "research/compare": "compare", "research/portfolio": "portfolio"}.get(path)
            if path.startswith("research/news/company/"):
                key = "company"
            elif path.startswith("research/backtest/"):
                key = "backtest"
            return JSONResponse(RESEARCH[key]) if key else JSONResponse({"detail": "not found"}, 404)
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
        self.ws_origins.append(websocket.headers.get("origin"))
        if websocket.query_params.get("ticket") != "t-123" or websocket.headers.get("origin") != self.url:
            await websocket.accept()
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
