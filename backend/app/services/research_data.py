"""Extra data sources for Tiberius AI, so it can answer anything about the market.

- Company fundamentals, profile, results dates and corporate actions (Yahoo).
- Mutual funds: search, NAV history analysis, best-in-category (mfapi.in, free).
- Option chains with PCR, max pain, OI walls and expected move (Upstox, with the
  NSE website as a best-effort fallback).
- Exchange holidays (Upstox).
- The market's pulse: what is moving today and why (board + headlines).
- General web lookup (DuckDuckGo + Wikipedia) for everything else.

Every function returns plain dicts and raises on failure; callers decide how to
degrade. Short in-process caches keep repeat questions fast.
"""

from __future__ import annotations

import asyncio
import html
import math
import re
import statistics
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, unquote

import httpx

from app.config import get_settings

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0 Safari/537.36", "Accept-Language": "en-IN,en;q=0.9"}
IST = timezone(timedelta(hours=5, minutes=30))
_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, ttl: float):
    hit = _cache.get(key)
    return hit[1] if hit and time.time() - hit[0] < ttl else None


def _store(key: str, value):
    if len(_cache) > 400:
        _cache.clear()
    _cache[key] = (time.time(), value)
    return value


def _raw(node):
    """Yahoo wraps numbers as {"raw": 1.2, "fmt": "1.2"}."""
    if isinstance(node, dict):
        node = node.get("raw")
    if isinstance(node, (int, float)) and not isinstance(node, bool) and math.isfinite(node):
        return node
    return None


# ──────────────────────────────────────────────────────────────────────────
# Company fundamentals, profile and corporate actions (Yahoo)
# ──────────────────────────────────────────────────────────────────────────
SUMMARY_MODULES = "assetProfile,financialData,defaultKeyStatistics,summaryDetail,calendarEvents,price"


async def company_profile(symbol: str) -> dict:
    key = f"profile:{symbol}"
    if (hit := _cached(key, 6 * 3600)) is not None:
        return hit
    from app.services import yahoo_client  # session + crumb live there

    client = yahoo_client._session_client()
    crumb = await yahoo_client._get_crumb()
    url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{quote(symbol)}"
    response = await client.get(url, params={"modules": SUMMARY_MODULES, "crumb": crumb})
    if response.status_code == 401:
        crumb = await yahoo_client._get_crumb(force=True, stale_crumb=crumb)
        response = await client.get(url, params={"modules": SUMMARY_MODULES, "crumb": crumb})
    response.raise_for_status()
    result = ((response.json().get("quoteSummary") or {}).get("result") or [None])[0] or {}
    return _store(key, parse_profile(symbol, result))


def parse_profile(symbol: str, r: dict) -> dict:
    prof, fin, stats = r.get("assetProfile") or {}, r.get("financialData") or {}, r.get("defaultKeyStatistics") or {}
    summ, cal, price = r.get("summaryDetail") or {}, r.get("calendarEvents") or {}, r.get("price") or {}

    def pct(node):
        v = _raw(node)
        return round(100 * v, 2) if v is not None else None

    earnings = (cal.get("earnings") or {}).get("earningsDate") or []
    officers = [{"name": o.get("name"), "title": o.get("title")} for o in (prof.get("companyOfficers") or [])[:4] if o.get("name")]
    debt_eq = _raw(fin.get("debtToEquity"))
    return {
        "symbol": symbol,
        "name": price.get("longName") or price.get("shortName"),
        "sector": prof.get("sector"), "industry": prof.get("industry"),
        "employees": prof.get("fullTimeEmployees"), "website": prof.get("website"),
        "about": (prof.get("longBusinessSummary") or "")[:900] or None,
        "officers": officers,
        "market_cap": _raw(price.get("marketCap")) or _raw(summ.get("marketCap")),
        "currency": price.get("currency"),
        "valuation": {"trailing_pe": _raw(summ.get("trailingPE")), "forward_pe": _raw(summ.get("forwardPE")),
                      "price_to_book": _raw(stats.get("priceToBook")), "ev_to_ebitda": _raw(stats.get("enterpriseToEbitda")),
                      "peg": _raw(stats.get("pegRatio")), "price_to_sales": _raw(summ.get("priceToSalesTrailing12Months"))},
        "profitability": {"roe_pct": pct(fin.get("returnOnEquity")), "roa_pct": pct(fin.get("returnOnAssets")),
                          "operating_margin_pct": pct(fin.get("operatingMargins")), "profit_margin_pct": pct(fin.get("profitMargins")),
                          "gross_margin_pct": pct(fin.get("grossMargins"))},
        "growth": {"revenue_growth_pct": pct(fin.get("revenueGrowth")), "earnings_growth_pct": pct(fin.get("earningsGrowth")),
                   "quarterly_earnings_growth_pct": pct(stats.get("earningsQuarterlyGrowth"))},
        "balance_sheet": {"debt_to_equity": round(debt_eq / 100, 2) if debt_eq is not None else None,
                          "current_ratio": _raw(fin.get("currentRatio")), "total_cash": _raw(fin.get("totalCash")),
                          "total_debt": _raw(fin.get("totalDebt")), "free_cash_flow": _raw(fin.get("freeCashflow"))},
        "per_share": {"eps_ttm": _raw(stats.get("trailingEps")), "book_value": _raw(stats.get("bookValue")),
                      "dividend_rate": _raw(summ.get("dividendRate")), "dividend_yield_pct": pct(summ.get("dividendYield")),
                      "payout_ratio_pct": pct(summ.get("payoutRatio"))},
        "risk": {"beta": _raw(summ.get("beta")), "held_by_insiders_pct": pct(stats.get("heldPercentInsiders")),
                 "held_by_institutions_pct": pct(stats.get("heldPercentInstitutions"))},
        "analysts": {"recommendation": fin.get("recommendationKey"), "analyst_count": _raw(fin.get("numberOfAnalystOpinions")),
                     "target_mean": _raw(fin.get("targetMeanPrice")), "target_low": _raw(fin.get("targetLowPrice")),
                     "target_high": _raw(fin.get("targetHighPrice"))},
        "events": {"next_results": [datetime.fromtimestamp(_raw(d), timezone.utc).date().isoformat() for d in earnings if _raw(d)][:2],
                   "ex_dividend": (lambda v: datetime.fromtimestamp(v, timezone.utc).date().isoformat() if v else None)(_raw(cal.get("exDividendDate")))},
    }


async def corporate_actions(symbol: str, years: int = 5) -> dict:
    key = f"actions:{symbol}"
    if (hit := _cached(key, 12 * 3600)) is not None:
        return hit
    async with httpx.AsyncClient(headers=UA, timeout=10.0, follow_redirects=True) as client:
        response = await client.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol)}",
                                    params={"interval": "1mo", "range": f"{years}y", "events": "div,split"})
        response.raise_for_status()
        result = ((response.json().get("chart") or {}).get("result") or [None])[0] or {}
    return _store(key, parse_actions(symbol, result))


def parse_actions(symbol: str, result: dict) -> dict:
    events = result.get("events") or {}
    divs = sorted(({"date": datetime.fromtimestamp(int(v["date"]), timezone.utc).date().isoformat(), "amount": round(float(v["amount"]), 4)}
                   for v in (events.get("dividends") or {}).values() if v.get("date") and v.get("amount") is not None),
                  key=lambda d: d["date"], reverse=True)
    splits = sorted(({"date": datetime.fromtimestamp(int(v["date"]), timezone.utc).date().isoformat(),
                      "ratio": f"{v.get('numerator')}:{v.get('denominator')}"}
                     for v in (events.get("splits") or {}).values() if v.get("date")), key=lambda d: d["date"], reverse=True)
    by_year: dict[str, float] = {}
    for d in divs:
        by_year[d["date"][:4]] = round(by_year.get(d["date"][:4], 0) + d["amount"], 4)
    return {"symbol": symbol, "dividends": divs[:20], "dividends_by_year": dict(sorted(by_year.items(), reverse=True)),
            "splits_and_bonus": splits}


# ──────────────────────────────────────────────────────────────────────────
# Mutual funds (mfapi.in - AMFI NAVs, free, no key)
# ──────────────────────────────────────────────────────────────────────────
MF_BASE = "https://api.mfapi.in/mf"
MF_CATEGORIES = {
    "flexi cap": ["flexi cap"], "large cap": ["large cap", "bluechip"], "mid cap": ["mid cap", "midcap"],
    "small cap": ["small cap", "smallcap"], "multi cap": ["multi cap", "multicap"], "large and mid cap": ["large & mid", "large and mid"],
    "elss": ["elss", "tax saver", "taxsaver", "long term equity"], "index": ["nifty 50 index", "index fund"],
    "value": ["value fund", "value"], "focused": ["focused"], "contra": ["contra"], "dividend yield": ["dividend yield"],
    "aggressive hybrid": ["aggressive hybrid", "equity hybrid", "equity & debt"], "balanced advantage": ["balanced advantage", "dynamic asset"],
    "multi asset": ["multi asset"], "liquid": ["liquid"], "gilt": ["gilt"], "corporate bond": ["corporate bond"],
    "short duration": ["short duration", "short term"], "banking and psu": ["banking & psu", "banking and psu"],
    "gold": ["gold"], "international": ["us equity", "nasdaq", "global", "international"], "arbitrage": ["arbitrage"],
}
_MF_SKIP = re.compile(r"\b(idcw|dividend payout|dividend reinvest|bonus|segregated|fmp|fixed maturity|interval|"
                      r"retail|institutional|weekly|monthly|daily|quarterly|annual)\b", re.IGNORECASE)


def mf_category(text: str) -> str | None:
    low = (text or "").lower()
    for name, keys in sorted(MF_CATEGORIES.items(), key=lambda kv: -max(len(k) for k in kv[1])):
        if any(k in low for k in keys) or name in low:
            return name
    return None


async def _mf_get(client: httpx.AsyncClient, url: str, params: dict | None = None):
    response = await client.get(url, params=params)
    response.raise_for_status()
    return response.json()


async def mf_search(query: str, client: httpx.AsyncClient | None = None) -> list[dict]:
    own = client is None
    client = client or httpx.AsyncClient(headers=UA, timeout=12.0)
    try:
        rows = await _mf_get(client, f"{MF_BASE}/search", {"q": query})
    finally:
        if own:
            await client.aclose()
    return [{"code": r.get("schemeCode"), "name": r.get("schemeName")} for r in rows or [] if r.get("schemeCode")]


def prefer_direct_growth(rows: list[dict]) -> list[dict]:
    good = [r for r in rows if re.search(r"direct", r["name"], re.I) and re.search(r"growth", r["name"], re.I)
            and not _MF_SKIP.search(r["name"])]
    return good or [r for r in rows if not _MF_SKIP.search(r["name"])] or rows


def nav_analysis(navs: list[tuple[date, float]]) -> dict:
    """navs oldest first. Returns CAGR by window, volatility, worst fall, rolling consistency."""
    if len(navs) < 30:
        return {}
    last_d, last_v = navs[-1]

    def value_at(years: float):
        target = last_d - timedelta(days=int(365.25 * years))
        if navs[0][0] > target + timedelta(days=10):
            return None
        best = min(navs, key=lambda x: abs((x[0] - target).days))
        return best[1]

    out = {"nav": round(last_v, 4), "nav_date": last_d.isoformat(), "history_years": round((last_d - navs[0][0]).days / 365.25, 1)}
    for label, yrs in (("1y", 1), ("3y", 3), ("5y", 5), ("10y", 10)):
        start = value_at(yrs)
        out[f"cagr_{label}_pct"] = round(100 * ((last_v / start) ** (1 / yrs) - 1), 2) if start else None
    recent = [v for d, v in navs if d >= last_d - timedelta(days=3 * 365)]
    rets = [b / a - 1 for a, b in zip(recent, recent[1:]) if a > 0]
    out["volatility_3y_pct"] = round(100 * statistics.pstdev(rets) * math.sqrt(250), 2) if len(rets) > 30 else None
    peak, worst = recent[0] if recent else 0, 0.0
    for v in recent:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    out["max_drawdown_3y_pct"] = round(100 * worst, 2) if recent else None
    if out.get("cagr_3y_pct") is not None and out.get("volatility_3y_pct"):
        out["return_per_risk"] = round(out["cagr_3y_pct"] / out["volatility_3y_pct"], 2)
    return out


async def mf_scheme(code: int | str, client: httpx.AsyncClient | None = None) -> dict:
    key = f"mf:{code}"
    if (hit := _cached(key, 6 * 3600)) is not None:
        return hit
    own = client is None
    client = client or httpx.AsyncClient(headers=UA, timeout=15.0)
    try:
        payload = await _mf_get(client, f"{MF_BASE}/{code}")
    finally:
        if own:
            await client.aclose()
    meta = payload.get("meta") or {}
    navs = []
    for row in payload.get("data") or []:
        try:
            navs.append((datetime.strptime(row["date"], "%d-%m-%Y").date(), float(row["nav"])))
        except (KeyError, ValueError, TypeError):
            continue
    navs.sort()
    return _store(key, {"code": code, "name": meta.get("scheme_name"), "fund_house": meta.get("fund_house"),
                        "category": meta.get("scheme_category"), "type": meta.get("scheme_type"), **nav_analysis(navs)})


def mf_score(f: dict) -> float | None:
    c3, c5, dd, vol = f.get("cagr_3y_pct"), f.get("cagr_5y_pct"), f.get("max_drawdown_3y_pct"), f.get("volatility_3y_pct")
    if c3 is None:
        return None
    long_run = c5 if c5 is not None else c3
    return 0.45 * c3 + 0.35 * long_run + 0.2 * (c3 / vol * 10 if vol else 0) + 0.15 * (dd or 0)


AMFI_NAV_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"
# AMFI category text for each category the AI understands (matched as a substring).
AMFI_CATEGORY = {
    "flexi cap": "flexi cap fund", "large cap": "large cap fund", "mid cap": "mid cap fund", "small cap": "small cap fund",
    "multi cap": "multi cap fund", "large and mid cap": "large & mid cap fund", "elss": "elss", "value": "value fund",
    "focused": "focused fund", "contra": "contra fund", "dividend yield": "dividend yield fund",
    "aggressive hybrid": "aggressive hybrid fund", "balanced advantage": "balanced advantage", "multi asset": "multi asset",
    "liquid": "liquid fund", "gilt": "gilt fund", "corporate bond": "corporate bond fund", "short duration": "short duration fund",
    "banking and psu": "banking and psu fund", "arbitrage": "arbitrage fund", "index": "index funds",
    "gold": "gold", "international": "fof overseas",
}


def parse_amfi(text: str) -> list[dict]:
    """AMFI's NAVAll.txt -> active schemes with category, fund house, plan and option."""
    rows, category, house = [], "", ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("Scheme Code"):
            continue
        if ";" not in line:
            m = re.match(r".*?Schemes?\((.*)\)\s*$", line)
            if m:
                category = m.group(1)
            else:
                house = line
            continue
        f = line.split(";")
        if len(f) >= 8:      # code;isin;isin;name;plan;option;nav;date
            code, name, plan, option, nav, day = f[0], f[3], f[4], f[5], f[6], f[7]
            full = f"{name} - {plan} - {option}"
        elif len(f) >= 6:    # older format: code;isin;isin;name;nav;date
            code, full, nav, day = f[0], f[3], f[4], f[5]
        else:
            continue
        try:
            rows.append({"code": int(code), "name": full.strip(), "category": category, "fund_house": house,
                         "nav": float(nav), "date": datetime.strptime(day.strip(), "%d-%b-%Y").date()})
        except ValueError:
            continue
    return rows


async def amfi_schemes() -> list[dict]:
    if (hit := _cached("amfi", 6 * 3600)) is not None:
        return hit
    async with httpx.AsyncClient(headers=UA, timeout=20.0, follow_redirects=True) as client:
        response = await client.get(AMFI_NAV_URL)
        response.raise_for_status()
    rows = await asyncio.to_thread(parse_amfi, response.text)
    newest = max((r["date"] for r in rows), default=None)
    if newest:   # schemes that stopped publishing NAVs are closed or merged
        rows = [r for r in rows if (newest - r["date"]).days <= 10]
    return _store("amfi", rows)


def category_candidates(rows: list[dict], category: str) -> list[dict]:
    key = AMFI_CATEGORY.get(category, category)
    out = []
    for r in rows:
        cat, name = r["category"].lower(), r["name"].lower()
        if category == "gold":
            hit = "gold" in name and ("fof" in cat or "gold etf" in cat or "fund of fund" in cat)
        elif category == "index":
            hit = "index" in cat and re.search(r"nifty 50 index|sensex index", name) and "next" not in name
        else:
            hit = key in cat
        if hit and "direct" in name and "growth" in name and not _MF_SKIP.search(name):
            out.append(r)
    return out


async def mf_best_in_category(category: str, limit: int = 5) -> dict:
    key = f"mfbest:{category}"
    if (hit := _cached(key, 6 * 3600)) is not None:
        return hit
    try:
        candidates = category_candidates(await amfi_schemes(), category)
    except (httpx.HTTPError, ValueError):
        candidates = []
    if not candidates:   # AMFI unreachable: fall back to mfapi's (smaller) name search
        found: dict = {}
        for term in MF_CATEGORIES.get(category, [category])[:2]:
            for r in prefer_direct_growth(await mf_search(term)):
                found.setdefault(r["code"], r)
        candidates = list(found.values())
    candidates = candidates[:45]
    async with httpx.AsyncClient(headers=UA, timeout=15.0) as client:
        sem = asyncio.Semaphore(10)

        async def one(r):
            async with sem:
                try:
                    return await mf_scheme(r["code"], client)
                except (httpx.HTTPError, ValueError):
                    return None

        funds = [f for f in await asyncio.gather(*(one(r) for r in candidates)) if f and f.get("cagr_3y_pct") is not None]
    for f in funds:
        f["score"] = round(mf_score(f) or 0, 2)
    funds.sort(key=lambda f: f["score"], reverse=True)
    return _store(key, {"category": category, "screened": len(candidates), "with_3y_history": len(funds), "top": funds[:limit],
                        "method": "Every active direct-growth plan in the AMFI category, ranked on 3y and 5y CAGR, return per unit "
                                  "of risk and the worst fall over 3 years (needs 3+ years of NAVs)."})


async def mf_lookup(query: str) -> dict:
    """A named fund ('parag parikh flexi cap') -> its best-matching active direct-growth plan, analysed."""
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower())
             if w not in {"fund", "mutual", "the", "of", "plan", "direct", "growth", "nav", "mf"}]
    best = None
    try:
        rows = [r for r in await amfi_schemes() if "direct" in r["name"].lower() and "growth" in r["name"].lower()
                and not _MF_SKIP.search(r["name"])]
        scored = sorted(((sum(w in r["name"].lower() for w in words), -len(r["name"]), r) for r in rows), key=lambda x: x[:2], reverse=True)
        if scored and scored[0][0] >= max(2, len(words) - 1):
            best = {"code": scored[0][2]["code"], "name": scored[0][2]["name"]}
            others = [x[2]["name"] for x in scored[1:4] if x[0] >= scored[0][0] - 1]
    except (httpx.HTTPError, ValueError):
        pass
    if best is None:
        rows = prefer_direct_growth(await mf_search(query))
        if not rows:
            return {"query": query, "found": False}
        rows.sort(key=lambda r: -sum(w in r["name"].lower() for w in words))
        best, others = rows[0], [r["name"] for r in rows[1:4]]
    scheme = await mf_scheme(best["code"])
    return {"query": query, "found": True, "fund": scheme, "other_matches": others}


# ──────────────────────────────────────────────────────────────────────────
# Option chains (Upstox; NSE website as a best-effort fallback)
# ──────────────────────────────────────────────────────────────────────────
OPTION_UNDERLYINGS = {
    "NIFTY": ("NSE_INDEX|Nifty 50", "NIFTY", True), "BANKNIFTY": ("NSE_INDEX|Nifty Bank", "BANKNIFTY", True),
    "FINNIFTY": ("NSE_INDEX|Nifty Fin Service", "FINNIFTY", True), "MIDCPNIFTY": ("NSE_INDEX|NIFTY MID SELECT", "MIDCPNIFTY", True),
    "SENSEX": ("BSE_INDEX|SENSEX", None, True),
}
_UNDERLYING_ALIASES = {"^NSEI": "NIFTY", "NIFTY 50": "NIFTY", "NIFTY50": "NIFTY", "^NSEBANK": "BANKNIFTY", "BANK NIFTY": "BANKNIFTY",
                       "NIFTY BANK": "BANKNIFTY", "^CNXFIN": "FINNIFTY", "FIN NIFTY": "FINNIFTY", "^BSESN": "SENSEX"}


def underlying_name(text: str) -> str:
    t = (text or "NIFTY").upper().strip()
    t = _UNDERLYING_ALIASES.get(t, t)
    return t[:-3] if t.endswith(".NS") else t


def chain_analytics(rows: list[dict], spot: float | None, expiry: str | None) -> dict:
    """rows: [{strike, ce_oi, pe_oi, ce_chg_oi, pe_chg_oi, ce_ltp, pe_ltp, ce_iv, pe_iv, ce_volume, pe_volume}]"""
    rows = sorted((r for r in rows if r.get("strike")), key=lambda r: r["strike"])
    if not rows:
        return {}
    ce_oi = sum(r.get("ce_oi") or 0 for r in rows)
    pe_oi = sum(r.get("pe_oi") or 0 for r in rows)
    strikes = [r["strike"] for r in rows]
    pain = {}
    for s in strikes:  # what option writers pay out if expiry settles at s
        pain[s] = sum(max(0, s - r["strike"]) * (r.get("ce_oi") or 0) + max(0, r["strike"] - s) * (r.get("pe_oi") or 0) for r in rows)
    max_pain = min(pain, key=pain.get)
    atm = min(rows, key=lambda r: abs(r["strike"] - spot)) if spot else rows[len(rows) // 2]
    ivs = [v for v in (atm.get("ce_iv"), atm.get("pe_iv")) if v]
    atm_iv = sum(ivs) / len(ivs) if ivs else None
    days = None
    if expiry:
        try:
            days = max(0.5, (datetime.fromisoformat(expiry).date() - datetime.now(IST).date()).days + 0.5)
        except ValueError:
            days = None
    move = spot * atm_iv / 100 * math.sqrt(days / 365) if spot and atm_iv and days else None
    straddle = (atm.get("ce_ltp") or 0) + (atm.get("pe_ltp") or 0) or None
    top = lambda key, n=3: [{"strike": r["strike"], "oi": r.get(key)} for r in sorted(rows, key=lambda r: -(r.get(key) or 0))[:n] if r.get(key)]
    pcr = round(pe_oi / ce_oi, 2) if ce_oi else None
    mood = None
    if pcr is not None:
        mood = ("put writers dominate - traders are positioned for support below (mildly bullish)" if pcr >= 1.2 else
                "call writers dominate - traders are positioned for a cap above (mildly bearish)" if pcr <= 0.7 else
                "balanced positioning")
    return {
        "expiry": expiry, "spot": spot, "days_to_expiry": days, "pcr_oi": pcr, "positioning": mood,
        "max_pain": max_pain, "atm_strike": atm["strike"], "atm_iv_pct": round(atm_iv, 2) if atm_iv else None,
        "atm_straddle": round(straddle, 2) if straddle else None,
        "expected_move_1sd": round(move, 1) if move else None,
        "expected_range_1sd": [round(spot - move, 1), round(spot + move, 1)] if move else None,
        "resistance_call_oi": top("ce_oi"), "support_put_oi": top("pe_oi"),
        "fresh_call_writing": top("ce_chg_oi"), "fresh_put_writing": top("pe_chg_oi"),
        "total_call_oi": ce_oi, "total_put_oi": pe_oi,
        "near_atm": [{k: r.get(k) for k in ("strike", "ce_ltp", "ce_oi", "ce_iv", "pe_ltp", "pe_oi", "pe_iv")}
                     for r in rows if spot and abs(r["strike"] - spot) <= 0.025 * spot][:11],
    }


async def _upstox_chain(name: str, expiry: str | None, token: str) -> dict:
    if name in OPTION_UNDERLYINGS:
        key = OPTION_UNDERLYINGS[name][0]
    else:
        from app.services.upstox import instruments

        resolver = await instruments.load()
        key = resolver.key_for(f"{name}.NS")
        if not key:
            raise ValueError(f"no F&O instrument found for {name}")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
        if not expiry:
            contracts = await client.get("https://api.upstox.com/v2/option/contract", params={"instrument_key": key})
            contracts.raise_for_status()
            today = datetime.now(IST).date().isoformat()
            expiries = sorted({c.get("expiry") for c in contracts.json().get("data") or [] if (c.get("expiry") or "") >= today})
            if not expiries:
                raise ValueError(f"{name} has no listed option expiries")
            expiry = expiries[0]
        response = await client.get("https://api.upstox.com/v2/option/chain", params={"instrument_key": key, "expiry_date": expiry})
        response.raise_for_status()
        data = response.json().get("data") or []
    rows, spot = [], None
    for item in data:
        spot = spot or item.get("underlying_spot_price")
        ce, pe = item.get("call_options") or {}, item.get("put_options") or {}
        cm, pm = ce.get("market_data") or {}, pe.get("market_data") or {}
        cg, pg = ce.get("option_greeks") or {}, pe.get("option_greeks") or {}
        rows.append({"strike": item.get("strike_price"), "ce_ltp": cm.get("ltp"), "pe_ltp": pm.get("ltp"),
                     "ce_oi": cm.get("oi"), "pe_oi": pm.get("oi"),
                     "ce_chg_oi": (cm.get("oi") or 0) - (cm.get("prev_oi") or 0), "pe_chg_oi": (pm.get("oi") or 0) - (pm.get("prev_oi") or 0),
                     "ce_iv": cg.get("iv"), "pe_iv": pg.get("iv"), "ce_volume": cm.get("volume"), "pe_volume": pm.get("volume"),
                     "ce_delta": cg.get("delta"), "pe_delta": pg.get("delta")})
    return {"underlying": name, "source": "Upstox", **chain_analytics(rows, spot, expiry)}


async def _nse_chain(name: str) -> dict:
    index = OPTION_UNDERLYINGS.get(name, (None, name, False))
    if index[1] is None:
        raise ValueError(f"NSE doesn't publish an option chain for {name}")
    kind = "indices" if index[2] else "equities"
    async with httpx.AsyncClient(headers={**UA, "Referer": "https://www.nseindia.com/option-chain"}, timeout=10.0,
                                 follow_redirects=True) as client:
        await client.get("https://www.nseindia.com/option-chain")
        response = await client.get(f"https://www.nseindia.com/api/option-chain-{kind}", params={"symbol": index[1]})
        response.raise_for_status()
        payload = response.json()
    records = payload.get("records") or {}
    expiry_raw = (records.get("expiryDates") or [None])[0]
    expiry = datetime.strptime(expiry_raw, "%d-%b-%Y").date().isoformat() if expiry_raw else None
    rows = []
    for item in records.get("data") or []:
        if item.get("expiryDate") != expiry_raw:
            continue
        ce, pe = item.get("CE") or {}, item.get("PE") or {}
        rows.append({"strike": item.get("strikePrice"), "ce_ltp": ce.get("lastPrice"), "pe_ltp": pe.get("lastPrice"),
                     "ce_oi": ce.get("openInterest"), "pe_oi": pe.get("openInterest"),
                     "ce_chg_oi": ce.get("changeinOpenInterest"), "pe_chg_oi": pe.get("changeinOpenInterest"),
                     "ce_iv": ce.get("impliedVolatility"), "pe_iv": pe.get("impliedVolatility")})
    return {"underlying": name, "source": "NSE", **chain_analytics(rows, records.get("underlyingValue"), expiry)}


async def option_chain(underlying: str = "NIFTY", expiry: str | None = None) -> dict:
    name = underlying_name(underlying)
    key = f"oc:{name}:{expiry}"
    if (hit := _cached(key, 60)) is not None:
        return hit
    token = get_settings().upstox_access_token
    errors = []
    if token:
        try:
            return _store(key, await _upstox_chain(name, expiry, token))
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            errors.append(f"Upstox: {type(exc).__name__}")
    try:
        return _store(key, await _nse_chain(name))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        errors.append(f"NSE: {type(exc).__name__}")
    raise RuntimeError("option chain unavailable (" + "; ".join(errors) + ")"
                       + ("" if token else " - set UPSTOX_ACCESS_TOKEN for a reliable chain"))


# ──────────────────────────────────────────────────────────────────────────
# Exchange calendar
# ──────────────────────────────────────────────────────────────────────────
async def market_holidays() -> list[dict]:
    if (hit := _cached("holidays", 12 * 3600)) is not None:
        return hit
    token = get_settings().upstox_access_token
    headers = {"Accept": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
        response = await client.get("https://api.upstox.com/v2/market/holidays")
        response.raise_for_status()
    rows = [{"date": h.get("date"), "name": h.get("description"), "type": h.get("holiday_type"),
             "closed": h.get("closed_exchanges") or []} for h in response.json().get("data") or []]
    return _store("holidays", rows)


def session_on(day: date, holidays: list[dict]) -> dict:
    hol = next((h for h in holidays if h.get("date") == day.isoformat() and h.get("type") == "TRADING_HOLIDAY"
                and ("NSE" in h.get("closed", []) or not h.get("closed"))), None)
    if day.weekday() >= 5:
        return {"date": day.isoformat(), "open": False, "why": "weekend"}
    if hol:
        return {"date": day.isoformat(), "open": False, "why": hol.get("name") or "exchange holiday"}
    return {"date": day.isoformat(), "open": True, "why": "regular session 09:15-15:30 IST (pre-open 09:00-09:08)"}


# ──────────────────────────────────────────────────────────────────────────
# Today's pulse: what is moving and why
# ──────────────────────────────────────────────────────────────────────────
async def news_headlines(query: str, limit: int = 8) -> list[dict]:
    key = f"news:{query}"
    if (hit := _cached(key, 600)) is not None:
        return hit
    from app.services.llm_advisor import parse_news_rss

    url = f"https://news.google.com/rss/search?q={quote(query)}+when:2d&hl=en-IN&gl=IN&ceid=IN:en"
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers=UA) as client:
        response = await client.get(url)
        response.raise_for_status()
        items = await asyncio.to_thread(parse_news_rss, response.text, limit)
    return _store(key, items)


def pulse_from_board(board: dict) -> dict:
    """Name the drivers of today's session from the board numbers."""
    by = {r["label"]: r for r in (board.get("headline") or []) + (board.get("global") or []) if r}
    sectors = sorted((s for s in board.get("sectors") or [] if s.get("change_pct") is not None), key=lambda s: -s["change_pct"])
    nifty, vix = by.get("Nifty 50"), by.get("India VIX")
    breadth = ((board.get("breadth") or {}).get("market") or (board.get("breadth") or {}).get("nifty50") or {})
    drivers = []
    if sectors:
        lead, lag = sectors[0], sectors[-1]
        if lead["change_pct"] > 0.5:
            drivers.append(f"{lead['label']} led ({lead['change_pct']:+.2f}%)")
        if lag["change_pct"] < -0.5:
            drivers.append(f"{lag['label']} dragged ({lag['change_pct']:+.2f}%)")
    for label, why_up, why_down in (("USD/INR", "a weaker rupee (helps IT exporters, hurts importers)", "a firmer rupee"),
                                    ("Brent", "costlier crude (a headwind for India, which imports most of its oil)", "cheaper crude (a tailwind for India)"),
                                    ("Gold", "a bid for gold (risk-off)", "softer gold")):
        row = by.get(label)
        if row and row.get("change_pct") is not None and abs(row["change_pct"]) >= 0.8:
            drivers.append(why_up if row["change_pct"] > 0 else why_down)
    if vix and vix.get("change_pct") is not None and abs(vix["change_pct"]) >= 4:
        drivers.append(f"India VIX {'jumped' if vix['change_pct'] > 0 else 'eased'} {vix['change_pct']:+.1f}% - "
                       f"{'traders paying up for protection' if vix['change_pct'] > 0 else 'nerves calming'}")
    adv, dec = breadth.get("advancers"), breadth.get("decliners")
    tone = None
    if adv is not None and dec:
        ratio = adv / dec
        tone = "broad buying" if ratio >= 1.5 else "broad selling" if ratio <= 0.67 else "mixed, stock-specific trade"
    movers = board.get("movers") or {}
    return {
        "nifty": nifty and {"ltp": nifty.get("ltp"), "change_pct": nifty.get("change_pct")},
        "sensex": by.get("Sensex") and {"ltp": by["Sensex"].get("ltp"), "change_pct": by["Sensex"].get("change_pct")},
        "bank_nifty": by.get("Nifty Bank") and {"ltp": by["Nifty Bank"].get("ltp"), "change_pct": by["Nifty Bank"].get("change_pct")},
        "vix": vix and {"ltp": vix.get("ltp"), "change_pct": vix.get("change_pct")},
        "breadth": {"advancers": adv, "decliners": dec, "tone": tone},
        "sectors": [{"sector": s["label"], "change_pct": s["change_pct"]} for s in sectors],
        "global": {k: {"ltp": by[k].get("ltp"), "change_pct": by[k].get("change_pct")} for k in ("USD/INR", "Brent", "Gold") if k in by},
        "top_gainers": [{"symbol": m.get("name"), "change_pct": m.get("change_pct")} for m in (movers.get("gainers") or [])[:5]],
        "top_losers": [{"symbol": m.get("name"), "change_pct": m.get("change_pct")} for m in (movers.get("losers") or [])[:5]],
        "drivers_from_data": drivers,
        "session": board.get("market_status"),
    }


async def market_pulse(focus: str | None = None) -> dict:
    from app.services.market_board import build_board

    board_task = asyncio.create_task(build_board())
    query = f"{focus} stocks India today" if focus else "Sensex Nifty stock market today"
    try:
        headlines = await news_headlines(query, 8)
    except (httpx.HTTPError, ValueError, Exception):  # noqa: BLE001 - headlines are a bonus
        headlines = []
    board = await board_task
    return {**pulse_from_board(board), "headlines": headlines, "focus": focus}


# ──────────────────────────────────────────────────────────────────────────
# Web lookup for everything else
# ──────────────────────────────────────────────────────────────────────────
_TITLE_RE = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_SNIPPET_RE = re.compile(r'class="result__snippet"[^>]*>(.*?)</a>', re.S)


def _strip(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment or "")).strip()


def parse_ddg(page: str, limit: int = 6) -> list[dict]:
    out = []
    for block in re.split(r'<div[^>]+class="[^"]*\bresult\b[^"]*"', page)[1:]:
        title = _TITLE_RE.search(block)
        if not title:
            continue
        href, text = title.groups()
        m = re.search(r"uddg=([^&]+)", href)
        url = unquote(m.group(1)) if m else html.unescape(href)
        if not url.startswith("http") or "duckduckgo.com/y.js" in url:
            continue  # ads
        snippet = _SNIPPET_RE.search(block)
        out.append({"title": _strip(text)[:160], "url": url[:300], "snippet": _strip(snippet.group(1) if snippet else "")[:400]})
        if len(out) >= limit:
            break
    return out


async def web_lookup(query: str, limit: int = 6) -> dict:
    query = (query or "").strip()[:200]
    if not query:
        raise ValueError("empty query")
    key = f"web:{query.lower()}"
    if (hit := _cached(key, 1800)) is not None:
        return hit
    results, wiki = [], None
    async with httpx.AsyncClient(headers=UA, timeout=10.0, follow_redirects=True) as client:
        async def ddg():
            r = await client.post("https://html.duckduckgo.com/html/", data={"q": query, "kl": "in-en"})
            r.raise_for_status()
            return parse_ddg(r.text, limit)

        async def wikipedia():
            s = await client.get("https://en.wikipedia.org/w/api.php",
                                 params={"action": "opensearch", "search": query, "limit": 1, "namespace": 0, "format": "json"})
            s.raise_for_status()
            titles = (s.json() or [None, []])[1]
            if not titles:
                return None
            page = await client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(titles[0].replace(' ', '_'))}")
            page.raise_for_status()
            data = page.json()
            return {"title": data.get("title"), "summary": (data.get("extract") or "")[:1200],
                    "url": ((data.get("content_urls") or {}).get("desktop") or {}).get("page")}

        got = await asyncio.gather(ddg(), wikipedia(), return_exceptions=True)
    results = got[0] if isinstance(got[0], list) else []
    wiki = got[1] if isinstance(got[1], dict) else None
    if not results and not wiki:
        raise RuntimeError("web lookup returned nothing")
    return _store(key, {"query": query, "results": results, "encyclopedia": wiki})
