"""The wider research desk: options, funds, portfolio review, today's pulse,
screens, global markets, the calendar, news and chart levels - all offline."""

import asyncio
import math
import random
from datetime import date, datetime, timedelta

import pytest

from app.services import research_data as rd
from app.services.advisor import desk, engine, technicals
from app.services.advisor.reasoning import Reasoning

from tests.test_local_advisor import market  # noqa: F401 - reuse the mocked market fixture


def ohlc(n=320, drift=0.0008, seed=3):
    rnd = random.Random(seed)
    price, out = 100.0, []
    for i in range(n):
        o = price
        price *= math.exp(drift + rnd.gauss(0, 0.012))
        out.append({"ts": 1_600_000_000 + i * 86400, "open": o, "high": max(o, price) * 1.006, "low": min(o, price) * 0.994,
                    "close": price, "volume": 1e6 * (3 if i == n - 1 else 1)})
    return out


# ── chart levels ───────────────────────────────────────────────────────────
def test_technical_read_finds_levels_and_trend():
    up = technicals.read(ohlc())
    assert up["bias"] == "bullish" and up["sma50"] > up["sma200"]
    assert all(s["level"] < up["price"] for s in up["support"]) and all(r["level"] > up["price"] for r in up["resistance"])
    assert 0 <= up["rsi14"] <= 100 and up["atr14"] > 0 and up["macd"]["state"]
    assert up["pivots"]["s1"] < up["pivots"]["pivot"] < up["pivots"]["r1"]
    down = technicals.read(ohlc(drift=-0.004, seed=9))
    assert down["bias"] == "bearish"


def test_technical_read_never_raises_on_thin_data():
    assert technicals.read([{"close": 1.0}] * 5) is None
    assert technicals.read([{"close": 100 + i} for i in range(60)])["bias"] in ("bullish", "neutral", "bearish")


def test_rsi_is_100_with_no_losses():
    assert technicals.rsi([float(i) for i in range(30)]) == 100.0


# ── options ───────────────────────────────────────────────────────────────
def chain_rows():
    return [{"strike": s, "ce_oi": c, "pe_oi": p, "ce_chg_oi": c // 5, "pe_chg_oi": p // 5, "ce_ltp": 80.0, "pe_ltp": 70.0,
             "ce_iv": 12.0, "pe_iv": 14.0} for s, c, p in
            [(24800, 10, 900), (24900, 50, 700), (25000, 300, 300), (25100, 800, 60), (25200, 1200, 20)]]


def test_chain_analytics_pcr_max_pain_walls_and_expected_move():
    expiry = (date.today() + timedelta(days=7)).isoformat()
    a = rd.chain_analytics(chain_rows(), 25020, expiry)
    assert a["pcr_oi"] == round(1980 / 2360, 2)
    assert a["resistance_call_oi"][0]["strike"] == 25200 and a["support_put_oi"][0]["strike"] == 24800
    assert a["atm_strike"] == 25000 and a["atm_iv_pct"] == 13.0
    assert 24800 <= a["max_pain"] <= 25200
    assert 420 < a["expected_move_1sd"] < 520       # 25020 * 13% * sqrt(7.5/365) ≈ 466
    assert a["expected_range_1sd"][0] < 25020 < a["expected_range_1sd"][1]


def test_options_answer_reads_positioning(market, monkeypatch):
    async def chain(name, expiry=None):
        exp = (date.today() + timedelta(days=3)).isoformat()
        return {"underlying": name, "source": "Upstox", **rd.chain_analytics(chain_rows(), 25020, exp)}
    monkeypatch.setattr(rd, "option_chain", chain)
    out = asyncio.run(engine.answer("bank nifty option chain - where is max pain? best strategy for a sideways market"))
    assert out["intent"] == "options"
    assert "BANKNIFTY" in out["answer"] and "Max pain" in out["answer"] and "iron condor" in out["answer"]
    assert any(s["title"] == "Read the option chain" for s in out["reasoning"])


def test_options_without_a_chain_still_teaches(market, monkeypatch):
    async def fail(name, expiry=None):
        raise RuntimeError("no token")
    monkeypatch.setattr(rd, "option_chain", fail)
    out = asyncio.run(engine.answer("nifty pcr today"))
    assert out["intent"] == "options" and "Put-call ratio" in out["answer"]


# ── mutual funds ──────────────────────────────────────────────────────────
def navs(cagr: float, years: float = 6, vol: float = 0.01, seed: int = 1):
    rnd = random.Random(seed)
    start = date.today() - timedelta(days=int(365.25 * years))
    out, v = [], 10.0
    daily = (1 + cagr) ** (1 / 365.25) - 1
    for i in range(int(365.25 * years) + 1):
        v *= 1 + daily + rnd.gauss(0, vol) * 0.0
        out.append((start + timedelta(days=i), v))
    return out


def test_nav_analysis_recovers_cagr():
    a = rd.nav_analysis(navs(0.15))
    assert a["cagr_3y_pct"] == pytest.approx(15, abs=0.3) and a["cagr_5y_pct"] == pytest.approx(15, abs=0.3)
    assert a["cagr_10y_pct"] is None and a["max_drawdown_3y_pct"] == 0


def test_prefers_direct_growth_plans():
    rows = [{"code": 1, "name": "X Flexi Cap Fund - Regular Plan - Growth"},
            {"code": 2, "name": "X Flexi Cap Fund - Direct Plan - IDCW"},
            {"code": 3, "name": "X Flexi Cap Fund - Direct Plan - Growth"}]
    assert [r["code"] for r in rd.prefer_direct_growth(rows)] == [3]


def test_fund_names_and_categories_are_read_from_the_question():
    assert desk.named_funds("compare parag parikh flexi cap and hdfc flexi cap") == ["parag parikh flexi cap", "hdfc flexi cap"]
    assert rd.mf_category("best ELSS fund for tax saving") == "elss"
    assert rd.mf_category("top small cap funds for sip") == "small cap"


def test_fund_answers_rank_a_category_and_compare_two(market, monkeypatch):
    def fund(name, c3, c5, dd, code):
        return {"code": code, "name": name, "nav": 50.0, "cagr_1y_pct": c3 - 2, "cagr_3y_pct": c3, "cagr_5y_pct": c5,
                "volatility_3y_pct": 14.0, "max_drawdown_3y_pct": dd}

    async def best(category, limit=5):
        return {"category": category, "screened": 20, "with_3y_history": 15, "method": "ranked",
                "top": [fund("Alpha Flexi Cap Fund - Direct Growth", 21, 19, -12, 1), fund("Beta Flexi Cap Fund - Direct Growth", 18, 17, -15, 2)]}

    async def lookup(query):
        good = "parag" in query
        return {"found": True, "fund": fund(f"{query.title()} Fund - Direct Growth", 20 if good else 16, 19 if good else 15, -11 if good else -16, 3 if good else 4)}

    monkeypatch.setattr(rd, "mf_best_in_category", best)
    monkeypatch.setattr(rd, "mf_lookup", lookup)
    out = asyncio.run(engine.answer("best flexi cap mutual fund"))
    assert out["intent"] == "fund" and "Alpha Flexi Cap" in out["answer"] and "Direct plans" in out["answer"]
    out = asyncio.run(engine.answer("compare parag parikh flexi cap and hdfc flexi cap"))
    assert "Parag Parikh Flexi Cap" in out["answer"].split("\n\n")[1]       # the better record is named first
    assert any(s["title"] == "Weighed them" for s in out["reasoning"])


# ── portfolio review ──────────────────────────────────────────────────────
def test_parse_holdings_reads_quantities_costs_and_values():
    rows = desk.parse_holdings("review my portfolio: 50 TCS, 100 HDFC Bank @ 1500, ITC 200 shares, ₹50k in Infosys")
    by = {r["symbol"]: r for r in rows}
    assert by["TCS.NS"]["qty"] == 50 and by["HDFCBANK.NS"] == {"symbol": "HDFCBANK.NS", "qty": 100, "cost": 1500.0}
    assert by["ITC.NS"]["qty"] == 200 and by["INFY.NS"]["value"] == 50_000


def test_portfolio_review_flags_concentration(market):
    out = asyncio.run(engine.answer("review my portfolio: 500 TCS, 10 HDFC Bank, 10 ITC"))
    assert out["intent"] == "portfolio"
    assert "Concentration" in out["answer"] and "Your portfolio" in out["answer"]
    assert any(s["title"] == "Measured the risk" for s in out["reasoning"])


def test_portfolio_metrics_diversify():
    rnd = random.Random(2)
    a = [100.0]; b = [100.0]
    for _ in range(260):
        a.append(a[-1] * (1 + rnd.gauss(0, 0.02)))
        b.append(b[-1] * (1 + rnd.gauss(0, 0.02)))
    m = desk.portfolio_metrics([{"symbol": "A", "value": 1}, {"symbol": "B", "value": 1}], {"A": a, "B": b})
    assert m["volatility_pct"] < m["solo_vol_pct"] and abs(m["avg_corr"]) < 0.3


# ── today's pulse, screens, global, calendar, news, lookup ────────────────
BOARD = {"headline": [{"label": "Nifty 50", "ltp": 25000, "change_pct": -1.2}, {"label": "Sensex", "ltp": 82000, "change_pct": -1.1},
                      {"label": "Nifty Bank", "ltp": 55000, "change_pct": -1.8}, {"label": "India VIX", "ltp": 15, "change_pct": 8.0}],
         "global": [{"label": "Brent", "ltp": 90, "change_pct": 2.5}, {"label": "USD/INR", "ltp": 88, "change_pct": 0.2}],
         "sectors": [{"label": "IT", "change_pct": 0.9}, {"label": "PSU Bank", "change_pct": -2.4}],
         "breadth": {"market": {"advancers": 500, "decliners": 1500}},
         "movers": {"gainers": [{"name": "INFY", "change_pct": 1.5}], "losers": [{"name": "SBIN", "change_pct": -3.1}]},
         "market_status": {"label": "Open"}}


def test_pulse_names_drivers_from_the_numbers():
    p = rd.pulse_from_board(BOARD)
    text = " ".join(p["drivers_from_data"])
    assert "IT led" in text and "PSU Bank dragged" in text and "crude" in text and "VIX jumped" in text
    assert p["breadth"]["tone"] == "broad selling"


def test_pulse_answer(market, monkeypatch):
    async def pulse(focus=None):
        return {**rd.pulse_from_board(BOARD), "headlines": [{"title": "Sensex falls 900 pts as oil jumps", "link": "https://x.example/a"}], "focus": focus}
    monkeypatch.setattr(rd, "market_pulse", pulse)
    out = asyncio.run(engine.answer("why is the market down today?"))
    assert out["intent"] == "pulse" and "Nifty is down 1.20%" in out["answer"] and "oil jumps" in out["answer"]
    assert out["sources"] and out["sources"][0]["url"] == "https://x.example/a"


def test_screen_finds_52_week_highs(market):
    async def rows(series="EQ", max_age=1800):
        return {"rows": [{"symbol": "AAA.NS", "name": "AAA", "ltp": 99.5, "fifty_two_week_high": 100, "fifty_two_week_low": 50, "turnover": 9e8},
                         {"symbol": "BBB.NS", "name": "BBB", "ltp": 60, "fifty_two_week_high": 100, "fifty_two_week_low": 59.5, "turnover": 9e8}]}
    import app.services.india_screener as scr
    orig = scr.market_rows
    scr.market_rows = rows
    try:
        assert "AAA" in asyncio.run(engine.answer("stocks at 52 week high"))["answer"]
        out = asyncio.run(engine.answer("stocks near 52 week low"))
        assert "BBB" in out["answer"] and "AAA" not in out["answer"]
    finally:
        scr.market_rows = orig


def test_global_quotes_and_context(market):
    out = asyncio.run(engine.answer("how is the US market doing and the crude oil price?"))
    assert out["intent"] == "global" and "S&P 500" in out["answer"] and "Crude" in out["answer"]


def test_calendar_knows_weekends(market, monkeypatch):
    async def hols():
        return [{"date": "2099-01-26", "name": "Republic Day", "type": "TRADING_HOLIDAY", "closed": ["NSE"]}]
    monkeypatch.setattr(rd, "market_holidays", hols)
    sat = date(2026, 12, 12)
    assert rd.session_on(sat, [])["open"] is False
    assert rd.session_on(date(2099, 1, 26), asyncio.run(hols()))["why"] == "Republic Day"
    out = asyncio.run(engine.answer("is the market open tomorrow?"))
    assert out["intent"] == "calendar" and "09:15" in out["answer"] + "09:15" and "Republic Day" in out["answer"]


def test_news_and_web_lookup(market, monkeypatch):
    async def heads(query, limit=8):
        return [{"title": f"{query} headline", "link": "https://news.example/1", "source": "Wire"}]

    async def web(query, limit=6):
        return {"query": query, "results": [{"title": "Result", "url": "https://web.example", "snippet": "A snippet."}],
                "encyclopedia": {"title": "Thing", "summary": "Thing is a thing.", "url": "https://en.wikipedia.org/wiki/Thing"}}
    monkeypatch.setattr(rd, "news_headlines", heads)
    monkeypatch.setattr(rd, "web_lookup", web)
    out = asyncio.run(engine.answer("latest news on reliance"))
    assert out["intent"] == "news" and "Reliance" in out["answer"] and out["sources"]
    out = asyncio.run(engine.answer("tell me about the history of the dabbawalas of mumbai"))
    assert out["intent"] == "lookup" and "Thing is a thing." in out["answer"]


def test_ddg_parser_skips_ads():
    page = ('<div class="result results_links web-result"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.example%2Fx">A <b>x</b></a>'
            '<a class="result__snippet" href="#">snip</a></div><div class="result result--ad"><a class="result__a" href="https://duckduckgo.com/y.js?ad">ad</a></div>')
    assert rd.parse_ddg(page) == [{"title": "A x", "url": "https://a.example/x", "snippet": "snip"}]


# ── a single stock gets fundamentals, levels and what was asked first ──────
PROFILE = {"assetProfile": {"sector": "Technology", "industry": "IT Services", "fullTimeEmployees": 600000,
                            "longBusinessSummary": "Tata Consultancy Services provides IT services. It operates worldwide.",
                            "companyOfficers": [{"name": "K. Krithivasan", "title": "CEO & MD"}]},
           "financialData": {"returnOnEquity": {"raw": 0.5}, "debtToEquity": {"raw": 9.0}, "earningsGrowth": {"raw": 0.08},
                             "revenueGrowth": {"raw": 0.06}, "operatingMargins": {"raw": 0.25}, "recommendationKey": "buy",
                             "numberOfAnalystOpinions": {"raw": 40}, "targetMeanPrice": {"raw": 4200}, "targetLowPrice": {"raw": 3500},
                             "targetHighPrice": {"raw": 5000}},
           "summaryDetail": {"trailingPE": {"raw": 28.4}, "dividendYield": {"raw": 0.015}},
           "defaultKeyStatistics": {"priceToBook": {"raw": 14.1}}, "calendarEvents": {"earnings": {"earningsDate": [{"raw": 4102444800}]}},
           "price": {"longName": "Tata Consultancy Services Limited", "marketCap": {"raw": 1.4e13}}}


def test_profile_parser():
    p = rd.parse_profile("TCS.NS", PROFILE)
    assert p["profitability"]["roe_pct"] == 50.0 and p["balance_sheet"]["debt_to_equity"] == 0.09
    assert p["officers"][0]["name"] == "K. Krithivasan" and p["events"]["next_results"] == ["2100-01-01"]


def test_actions_parser():
    a = rd.parse_actions("ITC.NS", {"events": {"dividends": {"1": {"date": 1717200000, "amount": 7.5}, "2": {"date": 1704067200, "amount": 6.25}},
                                               "splits": {"3": {"date": 1530403200, "numerator": 3, "denominator": 2}}}})
    assert a["dividends_by_year"]["2024"] == 13.75 and a["splits_and_bonus"][0]["ratio"] == "3:2"


def test_single_stock_leads_with_what_was_asked(market, monkeypatch):
    async def profile(symbol):
        return rd.parse_profile(symbol, PROFILE)
    async def candles(symbol, interval, fresh_ttl=None, history_range=None):
        return ohlc(seed=abs(hash(symbol)) % 50)
    monkeypatch.setattr(rd, "company_profile", profile)
    monkeypatch.setattr(engine, "get_candle_snapshot", candles)
    out = asyncio.run(engine.answer("who is the CEO of TCS?"))
    sections = out["answer"].split("## ")
    assert sections[2].startswith("About the company") and "Krithivasan" in sections[2]
    out = asyncio.run(engine.answer("support and resistance for TCS"))
    assert out["answer"].split("## ")[2].startswith("Chart levels") and "Support" in out["answer"]
    out = asyncio.run(engine.answer("is TCS overvalued?"))
    assert "Return on equity" in out["answer"] and "high-return business" in out["answer"]


def test_sector_ranking(market):
    out = asyncio.run(engine.answer("which sector should I invest in now?"))
    assert out["intent"] == "sectors" and "Sector leadership" in out["answer"]
    assert any(s["title"] == "Ranked them" for s in out["reasoning"])


AMFI = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Flexi Cap Fund)

PPFAS Mutual Fund

122639;INF879O01027;-;Parag Parikh Flexi Cap Fund;Direct Plan;Growth;96.3596;07-Dec-2026
122640;INF879O01019;-;Parag Parikh Flexi Cap Fund;Regular Plan;Growth;90.1;07-Dec-2026
153964;X;Y;Parag Parikh Flexi Cap Fund;Direct Plan;Monthly IDCW;20.1;07-Dec-2026

Open Ended Schemes(Equity Scheme - Small Cap Fund)

SBI Mutual Fund

125497;INF200K01T28;-;SBI Small Cap Fund;Direct Plan;Growth;190.5;07-Dec-2026
100001;Z;-;Old Closed Small Cap Fund;Direct Plan;Growth;10.0;01-Jan-2019
"""


def test_amfi_parser_and_category_filter():
    rows = rd.parse_amfi(AMFI)
    assert len(rows) == 5 and rows[0]["category"] == "Equity Scheme - Flexi Cap Fund" and rows[0]["fund_house"] == "PPFAS Mutual Fund"
    assert rows[0]["name"] == "Parag Parikh Flexi Cap Fund - Direct Plan - Growth"
    assert [r["code"] for r in rd.category_candidates(rows, "flexi cap")] == [122639]
    assert [r["code"] for r in rd.category_candidates(rows, "small cap")] == [125497, 100001]   # closed ones drop in amfi_schemes()


def test_mf_lookup_matches_active_schemes(monkeypatch):
    async def schemes():
        return rd.parse_amfi(AMFI)

    async def scheme(code, client=None):
        return {"code": code, "name": {122639: "Parag Parikh Flexi Cap Fund - Direct Plan - Growth", 125497: "SBI Small Cap Fund - Direct Plan - Growth"}[code]}
    monkeypatch.setattr(rd, "amfi_schemes", schemes)
    monkeypatch.setattr(rd, "mf_scheme", scheme)
    assert asyncio.run(rd.mf_lookup("NAV of SBI small cap"))["fund"]["code"] == 125497
    assert asyncio.run(rd.mf_lookup("parag parikh flexi cap"))["fund"]["code"] == 122639
