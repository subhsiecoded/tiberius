from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import statistics
import time
from datetime import datetime, timedelta

from app.services import market_data, research_data as rd
from app.services.advisor import nlu, progress
from app.services.advisor.reasoning import Reasoning, inr
from app.services.advisor.universes import display_name

logger = logging.getLogger("tiberius.advisor")


async def bounded(coro, seconds: float, label: str, trace: list[dict]):
    progress.notify(label)
    started = time.monotonic()
    try:
        result = await asyncio.wait_for(coro, timeout=seconds)
        trace.append({"tool": label, "ms": int((time.monotonic() - started) * 1000)})
        return result
    except Exception as exc:
        trace.append({"tool": label, "error": type(exc).__name__})
        logger.info(json.dumps({"event": "desk_step_failed", "step": label, "error": type(exc).__name__}))
        return None


def pct(value, digits: int = 1, sign: bool = True) -> str:
    if value is None:
        return "-"
    return f"{value:+.{digits}f}%" if sign else f"{value:.{digits}f}%"


def num(value, digits: int = 2) -> str:
    return "-" if value is None else f"{value:,.{digits}f}"


def table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def crore(value) -> str:
    if value is None:
        return "-"
    return f"₹{value / 1e7:,.0f} Cr" if abs(value) >= 1e7 else f"₹{value:,.0f}"


def sources_from(items: list[dict], trace: list[dict], limit: int = 6) -> None:
    links = [{"title": i.get("title"), "url": i.get("url") or i.get("link")} for i in items if (i.get("url") or i.get("link"))]
    if links:
        trace.append({"tool": "sources", "sources": links[:limit]})


def headline_lines(items: list[dict], limit: int = 6) -> str:
    out = []
    for h in items[:limit]:
        title = (h.get("title") or "").strip()
        link = h.get("url") or h.get("link")
        src = h.get("source")
        if title:
            out.append(f"- [{title}]({link})" + (f" - {src}" if src else "") if link else f"- {title}")
    return "\n".join(out)


async def pulse(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    focus = None
    if q.sectors:
        from app.services.advisor.universes import SECTORS
        focus = SECTORS.get(q.sectors[0], {}).get("label")
    from app.services.advisor import market_state
    data, state = await asyncio.gather(bounded(rd.market_pulse(focus), 20, "market_pulse", trace),
                                       bounded(market_state.snapshot(), 25, "market_state", trace))
    if not data:
        return ("I couldn't read the market right now (the quote feed didn't answer in time). Try again in a minute, or "
                "ask for *today's briefing*."), ["Today's briefing", "Top gainers today"]
    n, s, bn = data.get("nifty") or {}, data.get("sensex") or {}, data.get("bank_nifty") or {}
    br = data.get("breadth") or {}
    rs.add("Read the tape", f"Nifty {pct(n.get('change_pct'), 2)}, Sensex {pct(s.get('change_pct'), 2)}, Bank Nifty "
           f"{pct(bn.get('change_pct'), 2)}; breadth {br.get('advancers', '-')} up vs {br.get('decliners', '-')} down"
           + (f" ({br['tone']})" if br.get("tone") else "") + ".")
    drivers = data.get("drivers_from_data") or []
    if drivers:
        rs.add("Found the drivers in the data", "; ".join(drivers) + ".")
    heads = data.get("headlines") or []
    rs.add("Read the news", f"Scanned {len(heads)} headlines from the last two days for the reasons behind the move."
           if heads else "No fresh headlines came back, so the explanation rests on the numbers alone.")
    sources_from(heads, trace)
    direction = n.get("change_pct")
    if focus and data.get("sectors"):
        sec = next((x for x in data["sectors"] if focus.lower().startswith(x["sector"].lower()) or x["sector"].lower() in focus.lower()), None)
        lead = (f"**{focus}** is {pct(sec['change_pct'], 2)} today" if sec else f"**{focus}** today") + \
               f", against {pct(direction, 2)} for the Nifty."
    elif direction is None:
        lead = "The index quotes didn't load, so here's what the rest of the board shows."
    else:
        word = "up" if direction > 0.15 else "down" if direction < -0.15 else "flat"
        lead = (f"The **Nifty is {word} {abs(direction):.2f}%** ({num(n.get('ltp'))}), the Sensex {pct(s.get('change_pct'), 2)} and "
                f"Bank Nifty {pct(bn.get('change_pct'), 2)}." + (f" Breadth says **{br['tone']}**." if br.get("tone") else ""))
    parts = [f"## What's moving the market\n{lead}"]
    if state and (state.get("regime") or {}).get("score") is not None:
        rs.add("Read the whole market", f"Scored the market {state['regime']['score']:+d}/100 ({state['regime']['label']}) from "
               f"{(state.get('coverage') or {}).get('stocks', 0):,} NSE stocks, options positioning, flows and global cues.")
        parts += state_sections(state)
    why = []
    if drivers:
        why += [f"- {d[:1].upper()}{d[1:]}." for d in drivers]
    if data.get("top_gainers"):
        why.append("- **Leaders:** " + ", ".join(f"{g['symbol']} {pct(g['change_pct'], 2)}" for g in data["top_gainers"][:4]))
    if data.get("top_losers"):
        why.append("- **Laggards:** " + ", ".join(f"{g['symbol']} {pct(g['change_pct'], 2)}" for g in data["top_losers"][:4]))
    if why:
        parts.append("## What the numbers show\n" + "\n".join(why))
    if data.get("sectors"):
        parts.append("## Sectors today\n" + table(["Sector", "Change"], [[x["sector"], pct(x["change_pct"], 2)] for x in data["sectors"]]))
    g = data.get("global") or {}
    if g:
        parts.append("## Global cues\n" + table(["", "Level", "Change"], [[k, num(v.get("ltp")), pct(v.get("change_pct"), 2)] for k, v in g.items()]))
    if heads:
        parts.append("## In the news\n" + headline_lines(heads) +
                     "\n\n_Headlines explain the mood; the moves above are what actually happened. One day's swing rarely "
                     "changes a long-term plan._")
    session = data.get("session") or {}
    if session.get("label"):
        parts.append(f"_Session: {session['label']}._")
    follow = ["Top gainers today", "Which sector looks strongest for the long run?", "Nifty option chain - where are the big positions?"]
    return "\n\n".join(parts), follow


def market_state_split(state: dict):
    from app.services.advisor.market_state import split_industries
    return split_industries(state, 3)


def state_sections(state: dict) -> list[str]:
    r = state.get("regime") or {}
    out = [f"## Market regime: {r.get('label')} ({r.get('score'):+d}/100)\n"
           + table(["Signal", "Read", "Score"], [[c["label"], c["note"], f"{c['score']:+d}"] for c in r.get("components") or []])]
    b = state.get("breadth") or {}
    lines = []
    if b.get("total"):
        lines.append(f"- **Whole market:** {b['advancers']:,} up, {b['decliners']:,} down of {b['total']:,} stocks; "
                     f"{b.get('pct_above_200dma')}% above the 200-day average; {b.get('new_52w_highs')} at 52-week highs, "
                     f"{b.get('new_52w_lows')} at lows.")
    if state.get("segments"):
        lines.append("- **By size:** " + "; ".join(f"{x['label']} {pct(x['median_change_pct'], 2)}" for x in state["segments"]))
    lead, lag = market_state_split(state)
    if lead:
        lines.append("- **Strongest industries:** " + ", ".join(f"{g['industry']} {pct(g['median_change_pct'], 2)}" for g in lead))
        lines.append("- **Weakest industries:** " + ", ".join(f"{g['industry']} {pct(g['median_change_pct'], 2)}" for g in lag))
    shock = ((state.get("leaders") or {}).get("volume_shockers") or [])[:4]
    if shock:
        lines.append("- **Unusual volume:** " + ", ".join(f"{x['name']} {pct(x['change_pct'], 2)} ({x['relative_volume']:.1f}x)" for x in shock
                                                          if x.get("relative_volume")))
    if lines:
        out.append("\n".join(lines))
    pb = state.get("playbook") or {}
    if pb:
        out.append("## Playbook right now\n" + "\n".join(f"- **{t}:** {pb[k]}" for k, t in (("intraday", "Intraday"), ("swing", "Swing"), ("longterm", "Long term")) if pb.get(k)))
    return out


def underlying_from(q: nlu.Query) -> str:
    low = q.text.lower()
    if re.search(r"bank ?nifty|nifty bank", low):
        return "BANKNIFTY"
    if re.search(r"fin ?nifty|nifty fin", low):
        return "FINNIFTY"
    if re.search(r"midcp ?nifty|midcap nifty|nifty mid ?select", low):
        return "MIDCPNIFTY"
    if re.search(r"\bsensex\b", low):
        return "SENSEX"
    stock = next((s for s in q.symbols if s.endswith(".NS")), None)
    return rd.underlying_name(stock) if stock else "NIFTY"


async def options(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    name = underlying_from(q)
    chain = await bounded(rd.option_chain(name), 20, "option_chain", trace)
    low = q.text.lower()
    strategy = re.search(r"strateg|straddle|strangle|iron condor|spread|hedg|covered call|protective put|sideways|range[- ]?bound|"
                         r"buy (nifty |bank ?nifty )?(calls?|puts?|ce|pe)|sell (calls?|puts?)|should i (buy|sell) .*(call|put|ce|pe|option)", low)
    if not chain:
        rs.add("Tried the option chain", f"The live {name} chain didn't load (it needs the server's exchange data token, and NSE's own "
               "site often blocks cloud servers).")
        body = (f"I couldn't load the live **{name}** option chain right now, so I can't read today's positioning.\n\n"
                + OPTIONS_PRIMER)
        return body, ["Explain option greeks", "What is open interest?", "Today's briefing"]
    spot, exp = chain.get("spot"), chain.get("expiry")
    rs.add("Read the option chain", f"{name} {chain.get('source')} chain for the {exp} expiry: spot {num(spot)}, put-call ratio "
           f"{chain.get('pcr_oi')}, max pain {num(chain.get('max_pain'), 0)}.")
    res = chain.get("resistance_call_oi") or []
    sup = chain.get("support_put_oi") or []
    if res and sup:
        rs.add("Found the OI walls", f"Heaviest call open interest at {', '.join(num(r['strike'], 0) for r in res[:2])} (where writers expect "
               f"a ceiling); heaviest put OI at {', '.join(num(r['strike'], 0) for r in sup[:2])} (where they expect a floor).")
    if chain.get("expected_move_1sd"):
        rs.add("Sized the expected move", f"ATM implied volatility {chain['atm_iv_pct']}% over {chain['days_to_expiry']:.1f} days implies "
               f"about ±{num(chain['expected_move_1sd'], 0)} points (one standard deviation, ~68% odds).")
    lead = (f"**{name}** at **{num(spot)}** for the **{datetime.fromisoformat(exp).strftime('%d %b')}** expiry: "
            f"put-call ratio **{chain.get('pcr_oi')}** ({chain.get('positioning')}), max pain **{num(chain.get('max_pain'), 0)}**.")
    if res and sup:
        lead += (f" Option writers are defending **{num(sup[0]['strike'], 0)}** below and capping **{num(res[0]['strike'], 0)}** above.")
    parts = [f"## {name} options - what positioning says\n{lead}"]
    facts = [["Put-call ratio (OI)", chain.get("pcr_oi")], ["Max pain", num(chain.get("max_pain"), 0)],
             ["ATM strike", num(chain.get("atm_strike"), 0)], ["ATM IV", pct(chain.get("atm_iv_pct"), 1, sign=False)],
             ["ATM straddle", num(chain.get("atm_straddle"))],
             ["Expected range (1σ)", " - ".join(num(x, 0) for x in chain["expected_range_1sd"]) if chain.get("expected_range_1sd") else "-"],
             ["Call OI walls", ", ".join(num(r["strike"], 0) for r in res[:3]) or "-"],
             ["Put OI walls", ", ".join(num(r["strike"], 0) for r in sup[:3]) or "-"]]
    parts.append("## The numbers\n" + table(["Measure", "Value"], facts))
    near = chain.get("near_atm") or []
    if near:
        parts.append("## Strikes near the money\n" + table(
            ["Call LTP", "Call OI", "Strike", "Put OI", "Put LTP"],
            [[num(r.get("ce_ltp")), f"{(r.get('ce_oi') or 0):,.0f}", f"**{num(r['strike'], 0)}**", f"{(r.get('pe_oi') or 0):,.0f}", num(r.get("pe_ltp"))]
             for r in near]))
    read = ["- **PCR** above ~1.2 means more puts written than calls - writers expect support; below ~0.7 the opposite. Extreme "
            "readings often precede reversals, so treat it as a sentiment gauge, not a signal.",
            "- **Max pain** is where option buyers lose the most at expiry; prices drift toward it only loosely, mostly on expiry day.",
            "- **OI walls** shift during the session - a wall that's being unwound is weaker than it looks."]
    parts.append("## How to read it\n" + "\n".join(read))
    if strategy:
        parts.append(strategy_note(chain, low))
    parts.append("_Options are leveraged and most retail option buyers lose money (SEBI's own studies). This is a read of "
                 "positioning, not a trade recommendation._")
    sources_from([{"title": f"{chain.get('source')} option chain", "url": "https://www.nseindia.com/option-chain"}], trace)
    return "\n\n".join(parts), [f"{'Bank Nifty' if name == 'NIFTY' else 'Nifty'} option chain", "Explain option greeks",
                                "Best option strategy for a sideways market"]


def strategy_note(chain: dict, low: str) -> str:
    spot, move = chain.get("spot"), chain.get("expected_move_1sd")
    iv = chain.get("atm_iv_pct")
    lines = []
    if re.search(r"sideways|range|iron condor|strangle|straddle", low):
        lines.append("- **Range view:** an *iron condor* (sell an OTM call and put near the OI walls, buy further-out wings) "
                     "earns time decay with capped risk. A *short straddle/strangle* has unlimited risk - avoid without hedges.")
    if re.search(r"buy .*(call|ce)|bullish|upside", low):
        lines.append("- **Bullish:** a *bull call spread* (buy ATM call, sell one near the call wall) costs less than a naked call "
                     "and isn't crushed as badly when volatility falls.")
    if re.search(r"buy .*(put|pe)|bearish|downside|hedg|protect", low):
        lines.append("- **Bearish / hedge:** a *bear put spread*, or a *protective put* on a portfolio, defines the cost up front.")
    if not lines:
        lines.append("- Match the structure to the view: directional → debit spreads; range → iron condor; event → long straddle "
                     "only when implied volatility is low relative to the expected move.")
    if iv:
        lines.append(f"- **Volatility now:** ATM IV is {iv:.1f}%. " + ("That's elevated - selling premium (with hedges) is better paid than buying it."
                     if iv >= 18 else "That's subdued - option buying is relatively cheaper, but needs a quick move to pay off."))
    if spot and move:
        lines.append(f"- The market prices a ~68% chance {chain.get('underlying', '')} ends between "
                     f"{num(spot - move, 0)} and {num(spot + move, 0)} at expiry; strikes outside that are cheaper for a reason.")
    lines.append("- Size so the worst case is a small part of your capital, and exit by a pre-set loss rather than hoping.")
    return "## If you're trading it\n" + "\n".join(lines)


OPTIONS_PRIMER = ("**How to read an option chain when it loads:**\n"
                  "- **Open interest (OI)** is the number of open contracts at a strike; the heaviest call OI often acts as resistance "
                  "and the heaviest put OI as support, because writers defend those levels.\n"
                  "- **Put-call ratio** = total put OI ÷ total call OI; above ~1.2 leans bullish, below ~0.7 bearish (contrarian at extremes).\n"
                  "- **Max pain** is the strike where option buyers lose the most at expiry.\n"
                  "- **Implied volatility** prices the expected move: move ≈ spot × IV × √(days/365).\n\n"
                  "_Most retail option buyers lose money; prefer defined-risk spreads over naked positions._")


def fund_row(f: dict) -> list:
    return [f"**{f.get('name')}**", pct(f.get("cagr_1y_pct")), pct(f.get("cagr_3y_pct")), pct(f.get("cagr_5y_pct")),
            pct(f.get("volatility_3y_pct"), sign=False), pct(f.get("max_drawdown_3y_pct")), num(f.get("nav"))]


FUND_HEAD = ["Fund (direct, growth)", "1y", "3y a yr", "5y a yr", "Volatility", "Worst fall (3y)", "NAV"]


def named_funds(text: str) -> list[str]:
    t = re.sub(r"(?i)\b(compare|vs\.?|versus|which is better|better|between|or|nav of|nav|returns? of|tell me about|"
               r"what is the|how is|how has|performed|performance|mutual funds?|fund\b|should i invest in|is)\b", "|", text)
    parts = [p.strip(" ,.?!") for p in re.split(r"\||,|\band\b", t)]
    houses = r"parag|ppfas|hdfc|icici|sbi|axis|kotak|nippon|mirae|quant|uti|dsp|tata|motilal|aditya|bandhan|canara|franklin|" \
             r"edelweiss|invesco|pgim|hsbc|sundaram|lic|baroda|navi|groww|zerodha|whiteoak|360 one|bajaj|helios|jm|mahindra|union|quantum"
    return [p for p in parts if len(p) > 3 and re.search(houses, p, re.I)][:4]


async def funds(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    names = named_funds(q.text)
    category = rd.mf_category(q.text)
    if names:
        looked = await bounded(asyncio.gather(*(rd.mf_lookup(n) for n in names)), 25, "mutual_funds", trace) or []
        found = [x["fund"] for x in looked if x and x.get("found")]
        if not found:
            return (f"I couldn't find {', '.join(names)} in AMFI's scheme list. Try the fund house and category, e.g. "
                    "*\"Parag Parikh Flexi Cap\"*."), ["Best flexi cap mutual funds", "Index fund vs active fund"]
        rs.add("Found the schemes", "Matched " + "; ".join(f"'{n}' → {f['name']}" for n, f in zip(names, found)) +
               " (direct, growth plans - lower costs than regular plans).")
        rs.add("Measured each fund", "Computed returns over 1, 3 and 5 years from daily NAVs, 3-year volatility and the worst fall.")
        parts = [("## " + " vs ".join(f["name"].split(" - ")[0] for f in found)) if len(found) > 1 else f"## {found[0]['name']}"]
        parts.append(table(FUND_HEAD, [fund_row(f) for f in found]))
        if len(found) > 1:
            ranked = sorted(found, key=lambda f: rd.mf_score(f) or -1e9, reverse=True)
            best, other = ranked[0], ranked[1]
            why = []
            if (best.get("cagr_3y_pct") or 0) > (other.get("cagr_3y_pct") or 0):
                why.append(f"higher 3-year returns ({pct(best.get('cagr_3y_pct'))} vs {pct(other.get('cagr_3y_pct'))} a year)")
            if (best.get("max_drawdown_3y_pct") or -100) > (other.get("max_drawdown_3y_pct") or -100):
                why.append("a smaller worst fall")
            if (best.get("volatility_3y_pct") or 99) < (other.get("volatility_3y_pct") or 99):
                why.append("a smoother ride")
            rs.add("Weighed them", f"{best['name']} comes out ahead on " + (", ".join(why) or "the overall return-for-risk score") + ".")
            parts.insert(1, f"**{best['name'].split(' - ')[0]}** has the better record here" + (": " + ", ".join(why) if why else "")
                         + ". Past returns don't persist reliably among funds, so also weigh cost (expense ratio), the fund manager's tenure "
                           "and how it fits what you already own.")
        parts.append("_NAVs from AMFI via mfapi.in. Check each scheme's expense ratio and portfolio on the AMC's factsheet before investing._")
        sources_from([{"title": "AMFI NAV history (mfapi.in)", "url": f"https://api.mfapi.in/mf/{found[0]['code']}"}], trace)
        return "\n\n".join(parts), ["Best flexi cap mutual funds", "Index fund vs active fund", "₹10k a month for 15 years - what will it become?"]

    category = category or "flexi cap"
    data = await bounded(rd.mf_best_in_category(category), 30, "mutual_funds", trace)
    if not data or not data.get("top"):
        return (f"I couldn't load {category} fund NAVs right now. For a long-term core holding, a low-cost **Nifty 50 index fund** "
                "is hard to beat; ask me again in a minute for the category ranking."), ["Index fund vs active fund", "What is an expense ratio?"]
    top = data["top"]
    rs.add("Screened the category", f"Looked at {data['screened']} direct-growth {category} schemes; {data['with_3y_history']} have 3+ years of NAVs.")
    rs.add("Ranked them", data["method"])
    rs.add("Reached a conclusion", f"{top[0]['name']} leads on {pct(top[0].get('cagr_3y_pct'))} a year over 3 years "
           f"with a worst fall of {pct(top[0].get('max_drawdown_3y_pct'))}.")
    parts = [f"## Strongest {category} funds by track record\n**{top[0]['name']}** leads the category on risk-adjusted "
             f"returns, followed by " + ", ".join(f"**{f['name'].split(' - ')[0]}**" for f in top[1:3]) + ".",
             table(FUND_HEAD, [fund_row(f) for f in top])]
    parts.append("## How to choose between them\n"
                 "- **Pick one or two funds per category**, not five - funds in the same category hold many of the same stocks.\n"
                 "- **Direct plans** cost 0.5-1% a year less than regular plans; over 15 years that's a large difference.\n"
                 "- **Past performance is a weak predictor** among active funds; a cheap index fund is a sound default for the core.\n"
                 "- Invest via a **monthly SIP** and review once a year, not every month.")
    parts.append("_Ranked from AMFI NAVs (mfapi.in). Confirm expense ratio, fund size and manager on the AMC factsheet._")
    return "\n\n".join(parts), [f"Compare {top[0]['name'].split(' - ')[0]} and {top[1]['name'].split(' - ')[0]}" if len(top) > 1 else "Index fund vs active fund",
                                "Best ELSS funds for tax saving", "₹10k a month for 15 years - what will it become?"]


def parse_holdings(text: str) -> list[dict]:
    body = re.sub(r"(?i)^.*?(portfolio|holdings?|i (hold|own|have))\s*(is|are|:)?", "", text, count=1) or text
    out = []
    for seg in re.split(r"[,;\n]|\band\b|\+", body):
        seg = seg.strip()
        if not seg:
            continue
        parsed = nlu.parse(seg)
        sym = next((s for s in parsed.symbols if not s.startswith("^")), None)
        if not sym:
            continue
        cost = re.search(r"(?:@|\bat\b|avg\.?|average|bought at|cost)\s*(?:₹|rs\.?)?\s*([\d,]+(?:\.\d+)?)", seg, re.I)
        value = re.search(r"(?:₹|rs\.?|inr)\s*([\d,.]+)\s*(k|lakh|lakhs|l|cr|crore)?", seg, re.I)
        seg_wo = re.sub(r"(?:@|\bat\b|avg\.?|average|bought at|cost)\s*(?:₹|rs\.?)?\s*[\d,]+(?:\.\d+)?", " ", seg, flags=re.I)
        seg_wo = re.sub(r"(?:₹|rs\.?|inr)\s*[\d,.]+\s*(k|lakh|lakhs|l|cr|crore)?", " ", seg_wo, flags=re.I)
        qty = re.search(r"(?<![\w.])(\d{1,7})(?![\w.%])", seg_wo)
        row = {"symbol": sym}
        if qty:
            row["qty"] = int(qty.group(1))
        if cost:
            row["cost"] = float(cost.group(1).replace(",", ""))
        if value and not qty:
            unit = {"k": 1e3, "lakh": 1e5, "lakhs": 1e5, "l": 1e5, "cr": 1e7, "crore": 1e7}.get((value.group(2) or "").lower(), 1)
            row["value"] = float(value.group(1).replace(",", "")) * unit
        if any(k in row for k in ("qty", "value")) and sym not in {r["symbol"] for r in out}:
            out.append(row)
    return out


def portfolio_metrics(holdings: list[dict], closes: dict[str, list[float]]) -> dict:
    syms = [h["symbol"] for h in holdings if len(closes.get(h["symbol"]) or []) > 60]
    if len(syms) < 1:
        return {}
    n = min(len(closes[s]) for s in syms)
    rets = {s: [b / a - 1 for a, b in zip(closes[s][-n:], closes[s][-n + 1:])] for s in syms}
    total = sum(h["value"] for h in holdings if h["symbol"] in syms) or 1
    w = {h["symbol"]: h["value"] / total for h in holdings if h["symbol"] in syms}
    port = [sum(w[s] * rets[s][i] for s in syms) for i in range(n - 1)]
    vol = statistics.pstdev(port) * math.sqrt(250) * 100 if len(port) > 20 else None
    level, peak, worst = 1.0, 1.0, 0.0
    for r in port:
        level *= 1 + r
        peak = max(peak, level)
        worst = min(worst, level / peak - 1)
    corrs = []
    for i, a in enumerate(syms):
        for b in syms[i + 1:]:
            try:
                corrs.append(statistics.correlation(rets[a], rets[b]))
            except statistics.StatisticsError:
                pass
    solo = statistics.mean(statistics.pstdev(rets[s]) * math.sqrt(250) * 100 for s in syms)
    return {"volatility_pct": vol, "worst_fall_pct": 100 * worst, "return_pct": 100 * (level - 1), "avg_corr": statistics.mean(corrs) if corrs else None,
            "solo_vol_pct": solo, "days": n}


async def portfolio(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    from app.services.advisor import engine as E
    from app.services.advisor.universes import SECTORS

    holdings = parse_holdings(q.text)
    if not holdings:
        return ("Tell me what you hold and I'll review it - for example: *\"review my portfolio: 50 TCS, 100 HDFC Bank @ 1500, "
                "200 ITC, ₹40k in Nifty BeES\"*. Quantities (and optionally your buy price) are enough."), \
               ["How should I rebalance my portfolio?", "What is asset allocation?"]
    symbols = [h["symbol"] for h in holdings]
    quotes, stats = await asyncio.gather(E._quotes(symbols, trace), E._stats(symbols, trace))
    for h in holdings:
        price = (quotes.get(h["symbol"]) or {}).get("ltp") or (stats.get(h["symbol"]) or {}).get("last_close")
        h["price"] = price
        h["value"] = h.get("value") or ((h.get("qty") or 0) * (price or 0))
        if h.get("cost") and price:
            h["pnl_pct"] = 100 * (price / h["cost"] - 1)
    holdings = [h for h in holdings if h["value"]]
    if not holdings:
        return "I recognised the holdings but couldn't price them right now - try again in a minute.", ["Today's briefing"]
    total = sum(h["value"] for h in holdings)
    for h in holdings:
        h["weight"] = h["value"] / total
        st = stats.get(h["symbol"]) or {}
        h["trend"] = (st.get("technicals") or {}).get("trend") or E.trend_label(st) if st else "-"
        h["ret_1y"] = (st.get("return_pct") or {}).get("1y")
        h["sector"] = next((SECTORS[k]["label"] for k, v in SECTORS.items() if h["symbol"] in v["symbols"]), "Other")
    rs.add("Read your holdings", f"Recognised {len(holdings)} positions worth {inr(total)} at today's prices: "
           + ", ".join(f"{display_name(h['symbol'])} {h['weight']:.0%}" for h in sorted(holdings, key=lambda h: -h['weight'])) + ".")
    closes = {s: v.get("_closes") or [] for s, v in stats.items()}
    m = portfolio_metrics(holdings, closes)
    by_sector: dict[str, float] = {}
    for h in holdings:
        by_sector[h["sector"]] = by_sector.get(h["sector"], 0) + h["weight"]
    top_sector = max(by_sector.items(), key=lambda kv: kv[1])
    cap = 0.10 if len(holdings) <= 10 else 0.07
    heavy = [h for h in holdings if h["weight"] > max(cap, 1.5 / len(holdings))]
    issues = []
    if heavy:
        issues.append("**Concentration:** " + ", ".join(f"{display_name(h['symbol'])} is {h['weight']:.0%}" for h in heavy)
                      + " of the portfolio - one bad quarter there moves everything.")
    if top_sector[1] >= 0.4 and len(by_sector) > 1:
        issues.append(f"**Sector tilt:** {top_sector[1]:.0%} sits in {top_sector[0]}.")
    if m.get("avg_corr") is not None and m["avg_corr"] > 0.5:
        issues.append(f"**Overlap:** your holdings move together (average correlation {m['avg_corr']:.2f}), so they diversify less than it looks.")
    weak = [h for h in holdings if h.get("trend") == "downtrend"]
    if weak:
        issues.append("**In downtrends:** " + ", ".join(display_name(h["symbol"]) for h in weak) + " - review the thesis for each.")
    if len(holdings) < 5:
        issues.append(f"**Few holdings:** {len(holdings)} stocks is a concentrated portfolio; a Nifty index fund as the core spreads the risk.")
    if m:
        rs.add("Measured the risk", f"As a mix, it swung {m['volatility_pct']:.0f}% a year versus {m['solo_vol_pct']:.0f}% for a typical "
               f"holding alone, with a worst fall of {m['worst_fall_pct']:.0f}% over the last {m['days']} trading days.")
    rs.add("Looked for problems", "; ".join(re.sub(r"\*\*", "", i) for i in issues) + "." if issues else "No glaring concentration or overlap.")
    parts = [f"## Your portfolio - {inr(total)} across {len(holdings)} holdings\n"
             + (f"The main thing to fix: {issues[0][0].lower() + issues[0][1:] if issues else ''}" if issues else
                "It's reasonably balanced - no single stock or sector dominates.")]
    parts.append(table(["Holding", "Qty", "Price", "Value", "Weight", "Your P&L", "1y", "Trend", "Sector"],
                       [[f"**{display_name(h['symbol'])}**", h.get("qty") or "-", num(h.get("price")), inr(h["value"]), f"{h['weight']:.0%}",
                         pct(h.get("pnl_pct")) if h.get("pnl_pct") is not None else "-", pct(h.get("ret_1y")), h.get("trend") or "-", h["sector"]]
                        for h in sorted(holdings, key=lambda h: -h["value"])]))
    if m:
        parts.append(f"## Risk as a whole\nOver the last year this exact mix would have moved **{pct(m['return_pct'])}**, with "
                     f"**{m['volatility_pct']:.0f}%** volatility (a typical holding alone: {m['solo_vol_pct']:.0f}%) and a worst fall of "
                     f"**{m['worst_fall_pct']:.0f}%**.")
    if issues:
        parts.append("## What to look at\n" + "\n".join(f"- {i}" for i in issues))
    act = [f"- Keep any single stock under ~{cap:.0%} and any sector under ~35%; trim winners back rather than selling losers in a panic."]
    if heavy:
        act.append(f"- Trimming {display_name(heavy[0]['symbol'])} to {cap:.0%} would free about {inr(max(0, heavy[0]['value'] - cap * total))}.")
    act.append("- Put new money into what's under-weight (or a Nifty 50 index fund) instead of selling - it rebalances without tax.")
    act.append("- Selling within 12 months is short-term capital gain; after 12 months, long-term rates apply - check before trimming.")
    parts.append("## What I'd do\n" + "\n".join(act))
    worst = min(holdings, key=lambda h: h.get("ret_1y") if h.get("ret_1y") is not None else 1e9)
    return "\n\n".join(parts), [f"Should I sell {display_name(worst['symbol'])}?", "How should I rebalance my portfolio?",
                                "Best stocks based on the last 1 year"]


async def screen(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    from app.services.india_screener import market_rows

    snapshot = await bounded(market_rows("EQ"), 25, "nse_screener", trace) or {}
    rows = snapshot.get("rows") or []
    low = q.text.lower()
    lows = bool(re.search(r"52[- ]?w(ee)?k low|near (their |the )?lows?|new lows?|lowest", low))
    picked = []
    for r in rows:
        ltp, hi, lo = r.get("ltp"), r.get("fifty_two_week_high"), r.get("fifty_two_week_low")
        turnover = r.get("turnover") or 0
        if not (ltp and hi and lo) or turnover < 5e7 or ltp < 20:
            continue
        gap = (ltp / lo - 1) * 100 if lows else (1 - ltp / hi) * 100
        if gap <= 2:
            picked.append({**r, "gap": gap})
    picked.sort(key=lambda r: -(r.get("turnover") or 0))
    what = "52-week lows" if lows else "52-week highs"
    rs.add("Screened the market", f"Checked {len(rows):,} NSE stocks with turnover above ₹5 Cr; {len(picked)} are within 2% of their {what}.")
    if not picked:
        return (f"No liquid NSE stock is within 2% of its {what} right now" + ("" if rows else " (or the market scan didn't load)") + "."), \
               ["Top gainers today", "What's moving the market today?"]
    body = [f"## Stocks at {what} ({len(picked)})\nSorted by today's trading value - the most liquid first.",
            table(["Stock", "Price", "Today", f"{'Above' if lows else 'Below'} the {what[8:-1]}", "52w range", "Turnover"],
                  [[f"**{r.get('name') or r['symbol']}** ({r['symbol']})", num(r.get("ltp")), pct(r.get("change_pct"), 2), pct(r["gap"], 1, sign=False),
                    f"{num(r.get('fifty_two_week_low'), 0)} - {num(r.get('fifty_two_week_high'), 0)}", crore(r.get("turnover"))] for r in picked[:20]])]
    body.append("**Reading this:** " + ("new highs on strong volume tend to keep going for a while (momentum), but buying the "
                                       "day after a big jump often means a better entry comes later." if not lows else
                                       "new lows mean every recent buyer is losing money; wait for the fall to stop (a higher low) "
                                       "before treating it as cheap."))
    return "\n\n".join(body), [f"Should I buy {picked[0].get('name') or picked[0]['symbol']}?", "Top gainers today", "What's moving the market today?"]


GLOBAL_SETS = {
    "us": [("S&P 500", "^GSPC"), ("Nasdaq", "^IXIC"), ("Dow Jones", "^DJI"), ("US 10y yield", "^TNX"), ("Dollar index", "DX-Y.NYB")],
    "asia": [("Nikkei 225", "^N225"), ("Hang Seng", "^HSI"), ("Shanghai", "000001.SS"), ("Kospi", "^KS11")],
    "europe": [("FTSE 100", "^FTSE"), ("DAX", "^GDAXI"), ("CAC 40", "^FCHI")],
    "commodities": [("Gold ($/oz)", "GC=F"), ("Silver ($/oz)", "SI=F"), ("Brent crude", "BZ=F"), ("WTI crude", "CL=F"),
                    ("Natural gas", "NG=F"), ("Copper", "HG=F")],
    "india_metals": [("Gold ETF (GOLDBEES)", "GOLDBEES.NS"), ("Silver ETF (SILVERBEES)", "SILVERBEES.NS")],
    "fx": [("USD/INR", "USDINR=X"), ("EUR/INR", "EURINR=X"), ("GBP/INR", "GBPINR=X"), ("JPY/INR", "JPYINR=X")],
    "crypto": [("Bitcoin", "BTC-USD"), ("Ethereum", "ETH-USD"), ("Solana", "SOL-USD")],
}


def global_sets_for(text: str) -> list[str]:
    low = text.lower()
    keys = []
    if re.search(r"\b(us|u\.s\.|american|wall street|s&p|nasdaq|dow)\b", low):
        keys.append("us")
    if re.search(r"\b(asia|asian|japan|nikkei|hang seng|china|chinese|korea)\b", low):
        keys.append("asia")
    if re.search(r"\b(europe|european|ftse|dax|uk market)\b", low):
        keys.append("europe")
    if re.search(r"\b(gold|silver|crude|oil|brent|commodit|copper|natural gas)\b", low):
        keys += ["commodities", "india_metals"] if re.search(r"gold|silver", low) else ["commodities"]
    if re.search(r"\b(usd|dollar|rupee|inr|euro|forex|currency|exchange rate|pound|yen)\b", low):
        keys.append("fx")
    if re.search(r"\b(bitcoin|btc|ethereum|eth|crypto|solana)\b", low):
        keys.append("crypto")
    if re.search(r"global|world markets?|international markets?|overseas", low) and not keys:
        keys = ["us", "asia", "europe"]
    return list(dict.fromkeys(keys))


async def global_markets(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    keys = global_sets_for(q.text) or ["us", "asia"]
    pairs = [p for k in keys for p in GLOBAL_SETS[k]]
    quotes = await bounded(market_data.get_quotes([s for _, s in pairs]), 10, "quotes", trace) or {}
    rows = [[label, num((quotes.get(sym) or {}).get("ltp")), pct((quotes.get(sym) or {}).get("change_pct"), 2)] for label, sym in pairs]
    got = [r for r in rows if r[1] != "-"]
    rs.add("Pulled live quotes", f"{len(got)} of {len(rows)} instruments quoted (" + ", ".join(keys) + ").")
    titles = {"us": "US markets", "asia": "Asia", "europe": "Europe", "commodities": "Commodities", "fx": "Currencies", "crypto": "Crypto",
              "india_metals": "Gold and silver in India"}
    parts = [f"## {' · '.join(titles[k] for k in keys if k != 'india_metals' or len(keys) == 1)}\n" + table(["", "Level", "Today"], rows)]
    notes = []
    if "us" in keys:
        notes.append("- **Why it matters for India:** US markets set the overnight mood (GIFT Nifty trades on it), and US yields and the "
                     "dollar drive foreign (FII) flows into Indian stocks.")
    if "commodities" in keys:
        notes.append("- **Crude** is India's biggest import: higher oil widens the trade deficit, weakens the rupee and lifts inflation; "
                     "OMCs, paints, tyres and airlines feel it first.")
    if "india_metals" in keys:
        notes.append("- **Gold in India** tracks the dollar price × USD/INR plus import duty; the simplest way to hold it is a gold ETF or fund "
                     "(5-10% of a portfolio as a diversifier).")
    if "fx" in keys:
        notes.append("- **A weaker rupee** helps IT and pharma exporters and hurts importers (oil, electronics) and foreign-travel budgets.")
    if "crypto" in keys:
        notes.append("- **Crypto** in India: gains are taxed at a flat 30% with 1% TDS on transfers and no loss set-off; prices swing 60-80% "
                     "a year - keep it a small, speculative slice.")
    if notes:
        parts.append("## Context\n" + "\n".join(notes))
    return "\n\n".join(parts), ["What's moving the Indian market today?", "Should I buy gold or silver?", "Today's briefing"]


async def calendar(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    holidays = await bounded(rd.market_holidays(), 10, "market_calendar", trace) or []
    now = datetime.now(rd.IST)
    low = q.text.lower()
    day = now.date() + timedelta(days=1 if "tomorrow" in low else 0)
    m = re.search(r"\bon (monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low)
    if m:
        target = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].index(m.group(1))
        day = now.date() + timedelta(days=(target - now.weekday()) % 7 or 7)
    s = rd.session_on(day, holidays)
    when = "Today" if day == now.date() else "Tomorrow" if day == now.date() + timedelta(days=1) else day.strftime("%A %d %b")
    rs.add("Checked the exchange calendar", (f"Loaded {len(holidays)} exchange holidays. " if holidays else
                                             "The holiday list didn't load, so I can only check weekends. ") + f"{when}: {s['why']}.")
    upcoming = [h for h in holidays if h.get("date") and h["date"] >= now.date().isoformat() and h.get("type") == "TRADING_HOLIDAY"][:6]
    parts = [f"## {when} ({day.strftime('%a %d %b')}): market {'open' if s['open'] else 'closed'}\n" +
             ("Equity trades **09:15-15:30 IST** after a pre-open auction from 09:00. Stocks with derivatives then set their closing price "
              "in an auction from 15:30 to 15:45, and a post-close session runs 15:50-16:00. Most F&O contracts trade to 15:45. "
              "Currency derivatives run to 17:00 and MCX commodities to 23:30." if s["open"] else f"Reason: {s['why']}.")]
    if upcoming:
        parts.append("## Next trading holidays\n" + table(["Date", "Holiday"], [[datetime.fromisoformat(h["date"]).strftime("%a %d %b %Y"), h.get("name") or "-"] for h in upcoming]))
    elif not holidays:
        parts.append("_The holiday list didn't load - check NSE's 'Trading holidays' page for festival closures._")
    parts.append("_Trades settle **T+1**: shares bought today reach your demat account the next working day._")
    return "\n\n".join(parts), ["What's moving the market today?", "What is T+1 settlement?"]


def string_title(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return " ".join(w if w.isupper() else w[:1].upper() + w[1:] for w in text.split(" "))


async def news(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    subject = display_name(q.symbols[0]) if q.symbols else string_title(re.sub(
        r"(?i)\b(latest|news|on|about|what is|what's|whats|happening|going on|with|update|updates|today|recent|the)\b", " ", q.text).strip(" ?.")) or "Indian stock market"
    heads = await bounded(rd.news_headlines(f"{subject} stock" if q.symbols else subject, 10), 10, "news", trace) or []
    rs.add("Read the news", f"Found {len(heads)} headlines on {subject} from the last two days." if heads else f"No recent headlines on {subject}.")
    sources_from(heads, trace)
    if not heads:
        return f"I found no headlines on **{subject}** from the last two days.", [f"Should I buy {subject}?" if q.symbols else "Today's briefing"]
    body = f"## {subject} - latest news\n" + headline_lines(heads, 10)
    if q.symbols:
        body += (f"\n\n_Headlines say what's being discussed, not what it's worth - ask **\"should I buy {subject}?\"** for "
                 "the price, valuation and peer picture._")
    return body, [f"Should I buy {subject}?" if q.symbols else "What's moving the market today?", "Today's briefing"]


async def lookup(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]] | None:
    data = await bounded(rd.web_lookup(q.text), 12, "web_lookup", trace)
    if not data:
        return None
    wiki, results = data.get("encyclopedia"), data.get("results") or []
    rs.add("Looked it up", f"Searched the web ({len(results)} results)" + (f" and read the encyclopedia entry on {wiki['title']}" if wiki else "") + ".")
    sources_from(([{"title": wiki["title"], "url": wiki.get("url")}] if wiki else []) + results, trace)
    parts = []
    if wiki and wiki.get("summary"):
        parts.append(f"**{wiki['title']}:** {wiki['summary']}")
    if results:
        parts.append("## From the web\n" + "\n".join(f"- [{r['title']}]({r['url']})" + (f" - {r['snippet']}" if r.get("snippet") else "")
                                                     for r in results[:5]))
    parts.append("_Summarised from the sources linked above - check the original for anything you act on._")
    return "\n\n".join(parts), ["Today's briefing", "What's moving the market today?"]


def technical_section(t: dict | None) -> str | None:
    if not t:
        return None
    lines = [f"- **Bias:** {t['bias']}" + (f" - {'; '.join(t['notes'][:3])}" if t.get("notes") else "") + "."]
    if t.get("support"):
        lines.append("- **Support:** " + ", ".join(f"{num(x['level'])}" + (f" (turned {x['touches']}×)" if x["touches"] > 1 else "") for x in t["support"]))
    if t.get("resistance"):
        lines.append("- **Resistance:** " + ", ".join(f"{num(x['level'])}" + (f" (turned {x['touches']}×)" if x["touches"] > 1 else "") for x in t["resistance"]))
    if t.get("pivots"):
        p = t["pivots"]
        lines.append(f"- **Pivots (from the last session):** S2 {num(p['s2'])} · S1 {num(p['s1'])} · P {num(p['pivot'])} · R1 {num(p['r1'])} · R2 {num(p['r2'])}")
    ind = []
    if t.get("rsi14") is not None:
        ind.append(f"RSI(14) {t['rsi14']:.0f}")
    if t.get("macd"):
        ind.append(f"MACD {t['macd']['state']}")
    if t.get("bollinger"):
        b = t["bollinger"]
        ind.append(f"Bollinger position {b['position']:.0%} of the band")
    if t.get("atr_pct"):
        ind.append(f"ATR {num(t['atr14'])} ({t['atr_pct']:.1f}% a day - a sensible stop is 2-3× that)")
    if t.get("volume_vs_20d"):
        ind.append(f"volume {t['volume_vs_20d']:.1f}× its 20-day average")
    if ind:
        lines.append("- **Indicators:** " + "; ".join(ind) + ".")
    avgs = [f"{k} {num(t[v])}" for k, v in (("20-day", "sma20"), ("50-day", "sma50"), ("200-day", "sma200")) if t.get(v)]
    if avgs:
        lines.append("- **Moving averages:** " + " · ".join(avgs) + ".")
    return "## Chart levels\n" + "\n".join(lines)


def fundamentals_section(p: dict | None) -> str | None:
    if not p:
        return None
    v, pr, g, b, ps, an, ev = (p.get(k) or {} for k in ("valuation", "profitability", "growth", "balance_sheet", "per_share", "analysts", "events"))
    rows = []

    def add(label, value):
        if value not in (None, "-", "-%"):
            rows.append([label, value])
    add("P/E (trailing / forward)", f"{num(v.get('trailing_pe'), 1)} / {num(v.get('forward_pe'), 1)}" if v.get("trailing_pe") or v.get("forward_pe") else None)
    add("Price / book", num(v.get("price_to_book"), 1) if v.get("price_to_book") else None)
    add("EV / EBITDA", num(v.get("ev_to_ebitda"), 1) if v.get("ev_to_ebitda") else None)
    add("Return on equity", pct(pr.get("roe_pct"), sign=False) if pr.get("roe_pct") is not None else None)
    add("Operating margin", pct(pr.get("operating_margin_pct"), sign=False) if pr.get("operating_margin_pct") is not None else None)
    add("Revenue growth (yoy)", pct(g.get("revenue_growth_pct")) if g.get("revenue_growth_pct") is not None else None)
    add("Earnings growth (yoy)", pct(g.get("earnings_growth_pct")) if g.get("earnings_growth_pct") is not None else None)
    add("Debt / equity", num(b.get("debt_to_equity")) if b.get("debt_to_equity") is not None else None)
    add("Dividend yield", pct(ps.get("dividend_yield_pct"), sign=False) if ps.get("dividend_yield_pct") is not None else None)
    add("Market cap", crore(p.get("market_cap")) if p.get("market_cap") else None)
    if not rows:
        return None
    reads = []
    roe, de = pr.get("roe_pct"), b.get("debt_to_equity")
    if roe is not None:
        reads.append("high-return business (ROE above 18%)" if roe >= 18 else "middling returns on capital" if roe >= 10 else "weak returns on capital")
    if de is not None and not (p.get("sector") or "").lower().startswith("financial"):
        reads.append("low debt" if de < 0.5 else "moderate debt" if de < 1.5 else "heavily indebted")
    if g.get("earnings_growth_pct") is not None:
        reads.append("earnings growing" if g["earnings_growth_pct"] > 5 else "earnings shrinking" if g["earnings_growth_pct"] < -5 else "flat earnings")
    out = "## Fundamentals\n" + table(["Measure", "Value"], rows)
    if reads:
        out += "\n\n**In short:** " + ", ".join(reads) + "."
    if an.get("analyst_count") and an.get("target_mean"):
        out += (f" {int(an['analyst_count'])} analysts' average target is {num(an['target_mean'])} (range {num(an.get('target_low'))}-"
                f"{num(an.get('target_high'))}); treat targets as opinions, not forecasts.")
    if ev.get("next_results"):
        out += f"\n\n**Next results:** around {datetime.fromisoformat(ev['next_results'][0]).strftime('%d %b %Y')}."
    if ev.get("ex_dividend"):
        out += f" Last ex-dividend date: {datetime.fromisoformat(ev['ex_dividend']).strftime('%d %b %Y')}."
    return out


def dividends_section(a: dict | None) -> str | None:
    if not a or not (a.get("dividends") or a.get("splits_and_bonus")):
        return None
    out = "## Dividends and corporate actions\n"
    if a.get("dividends_by_year"):
        out += table(["Year", "Dividend per share"], [[y, f"₹{v:,.2f}"] for y, v in list(a["dividends_by_year"].items())[:6]])
    if a.get("splits_and_bonus"):
        out += "\n\n**Splits / bonus:** " + ", ".join(f"{s['ratio']} on {s['date']}" for s in a["splits_and_bonus"][:4]) + "."
    return out


def profile_section(p: dict | None) -> str | None:
    if not p or not (p.get("about") or p.get("officers")):
        return None
    out = "## About the company\n"
    if p.get("about"):
        out += p["about"].split(". ")[0] + ". " + (". ".join(p["about"].split(". ")[1:3]) + "." if len(p["about"].split(". ")) > 1 else "")
    facts = [x for x in (p.get("sector"), p.get("industry")) if x]
    if facts:
        out += f"\n\n**Sector:** {' / '.join(facts)}."
    if p.get("employees"):
        out += f" **Employees:** {p['employees']:,}."
    if p.get("officers"):
        out += "\n\n**Leadership:** " + "; ".join(f"{o['name']} ({o.get('title') or '-'})" for o in p["officers"][:3]) + "."
    return out


ASPECT_RULES = (
    ("technical", r"support|resistance|technical|chart|breakout|breakdown|\brsi\b|macd|bollinger|pivot|moving average|\bdma\b|\bema\b|\bsma\b|"
                  r"stop ?loss|target price|entry|swing|trend ?line|overbought|oversold"),
    ("fundamental", r"fundamental|\broe\b|\broce\b|debt|margin|revenue|profit|earnings growth|balance sheet|valuation|overvalued|undervalued|"
                    r"cheap|expensive|\bp/?e\b|price to book|ev/ebitda|cash flow|analyst|target"),
    ("dividend", r"dividend|payout|\byield\b|bonus|split|corporate action"),
    ("results", r"results?|earnings date|quarter(ly)?|\bq[1-4]\b"),
    ("profile", r"\bceo\b|\bmd\b|chairman|found(er|ed|ers)|who (runs|owns|is)|what does .* do|business|about the company|management|headquarter"),
    ("news", r"\bnews\b|happening|latest|why .* (fall|fell|drop|down|rise|rose|up|rall|jump|crash)"),
)


def aspects_for(text: str) -> list[str]:
    low = text.lower()
    return [name for name, pattern in ASPECT_RULES if re.search(pattern, low)]


async def stock_extras(symbol: str, aspects: list[str], candles_tech: dict | None, trace: list[dict], rs: Reasoning,
                       question: str = "") -> list[str]:
    want_profile = True
    jobs = {"profile": bounded(rd.company_profile(symbol), 8, "fundamentals", trace) if want_profile else None}
    if "dividend" in aspects:
        jobs["actions"] = bounded(rd.corporate_actions(symbol), 8, "corporate_actions", trace)
    if "news" in aspects:
        jobs["news"] = bounded(rd.news_headlines(f"{display_name(symbol)} stock", 6), 8, "news", trace)
    keys = [k for k, v in jobs.items() if v is not None]
    got = dict(zip(keys, await asyncio.gather(*(jobs[k] for k in keys))))
    prof = got.get("profile")
    out: list[str] = []
    order = aspects or []
    sections = {
        "technical": technical_section(candles_tech),
        "fundamental": fundamentals_section(prof),
        "dividend": dividends_section(got.get("actions")),
        "profile": profile_section(prof),
    }
    if candles_tech:
        rs.add("Read the chart", f"Bias {candles_tech['bias']}; " + (f"nearest support {num(candles_tech['support'][0]['level'])}" if candles_tech.get("support") else "no nearby support")
               + (f", nearest resistance {num(candles_tech['resistance'][0]['level'])}" if candles_tech.get("resistance") else "") + ".")
    if prof:
        pr = prof.get("profitability") or {}
        rs.add("Checked the business", "Pulled valuation, profitability, growth and balance-sheet figures"
               + (f" (ROE {pr['roe_pct']:.0f}%" if pr.get("roe_pct") is not None else " (")
               + (f", debt/equity {prof['balance_sheet']['debt_to_equity']}" if (prof.get("balance_sheet") or {}).get("debt_to_equity") is not None else "")
               + ").")
    for name in order + ["technical", "fundamental"]:
        if name in sections and sections[name] and sections[name] not in out:
            out.append(sections[name])
    if "profile" in aspects and not sections["profile"] and question:
        looked = await bounded(rd.web_lookup(question), 10, "web_lookup", trace)
        if looked and (looked.get("results") or looked.get("encyclopedia")):
            wiki, res = looked.get("encyclopedia"), looked.get("results") or []
            sources_from(([{"title": wiki["title"], "url": wiki.get("url")}] if wiki else []) + res, trace)
            body = (f"{wiki['summary']}\n\n" if wiki and wiki.get("summary") else "") + "\n".join(
                f"- [{r['title']}]({r['url']})" + (f" - {r['snippet']}" if r.get("snippet") else "") for r in res[:4])
            out.insert(0, "## About the company\n" + body)
            rs.add("Looked it up", "The company data feed had no profile, so I searched the web for your question.")
    if got.get("news"):
        sources_from(got["news"], trace)
        out.append("## In the news\n" + headline_lines(got["news"], 5))
    return out


SECTOR_INDICES = [("IT", "^CNXIT", "it"), ("Banks", "^NSEBANK", "bank"), ("Financial services", "^CNXFIN", "finance"),
                  ("Auto", "^CNXAUTO", "auto"), ("Pharma", "^CNXPHARMA", "pharma"), ("FMCG", "^CNXFMCG", "fmcg"),
                  ("Metals", "^CNXMETAL", "metal"), ("Energy", "^CNXENERGY", "energy"), ("Realty", "^CNXREALTY", None),
                  ("PSU banks", "^CNXPSUBANK", "bank"), ("Infrastructure", "^CNXINFRA", "infra"), ("Media", "^CNXMEDIA", None),
                  ("Consumption", "^CNXCONSUM", None), ("Commodities", "^CNXCMDT", None)]


def rank_sectors(stats: dict[str, dict], lookback: float | None) -> list[dict]:
    rows = []
    for label, sym, key in SECTOR_INDICES:
        st = stats.get(sym)
        if not st:
            continue
        r = st.get("return_pct") or {}
        rows.append({"label": label, "symbol": sym, "key": key, "1m": r.get("1m"), "3m": r.get("3m"), "6m": r.get("6m"),
                     "1y": r.get("1y"), "3y": r.get("3y"), "vol": st.get("annualised_volatility_pct_1y"),
                     "trend": (st.get("_tech") or {}).get("bias"), "from_high": st.get("pct_below_52w_high")})
    if not rows:
        return []
    window = "1y" if (lookback or 0) >= 1 else "6m"

    def rank(key):
        vals = sorted((r[key] for r in rows if r.get(key) is not None))
        return {id(r): (vals.index(r[key]) / max(len(vals) - 1, 1) if r.get(key) is not None else 0.5) for r in rows}
    r3, r6, rw = rank("3m"), rank("6m"), rank(window)
    for r in rows:
        r["score"] = 0.35 * r3[id(r)] + 0.35 * r6[id(r)] + 0.3 * rw[id(r)] + (0.1 if r.get("trend") == "bullish" else -0.1 if r.get("trend") == "bearish" else 0)
    return sorted(rows, key=lambda r: -r["score"])


async def sectors(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    from app.services.advisor import engine as E

    stats = await E._stats([s for _, s, _ in SECTOR_INDICES], trace)
    ranked = rank_sectors(stats, q.lookback_years)
    if not ranked:
        return "I couldn't load sector index history right now - try again in a minute.", ["Today's briefing"]
    rs.add("Measured every sector", f"Pulled up to 5 years of prices for {len(ranked)} NSE sector indices and compared their "
           "3-month, 6-month and 1-year returns, plus each chart's trend.")
    rs.add("Ranked them", "Score = 35% three-month strength, 35% six-month, 30% one-year, nudged up for a bullish chart and down for a bearish one "
           "- sector leadership tends to persist for a few months, then rotate.")
    lead, lag = ranked[:3], ranked[-2:]
    rs.add("Reached a conclusion", f"Leading: {', '.join(r['label'] for r in lead)}. Lagging: {', '.join(r['label'] for r in lag)}.")
    parts = [f"## Sector leadership right now\n**{lead[0]['label']}**, **{lead[1]['label']}** and **{lead[2]['label']}** have the strongest "
             f"recent momentum; **{lag[-1]['label']}** and **{lag[0]['label']}** are the weakest.",
             table(["#", "Sector", "1m", "3m", "6m", "1y", "3y", "Chart", "Below 52w high"],
                   [[i, f"**{r['label']}**", pct(r["1m"]), pct(r["3m"]), pct(r["6m"]), pct(r["1y"]), pct(r["3y"]), r.get("trend") or "-",
                     pct(r.get("from_high"))] for i, r in enumerate(ranked, 1)])]
    parts.append("## How to use this\n"
                 "- **Momentum** (the leaders) has historically persisted for 3-12 months; a *core* index fund plus a small tilt to "
                 "1-2 leading sectors captures it without betting the house.\n"
                 "- **Laggards** can be value opportunities for patient money, but wait for the trend to turn (price back above its "
                 "200-day average) rather than catching a falling knife.\n"
                 "- Sector funds and ETFs (e.g. an IT or bank ETF) are simpler than picking single stocks within a sector.")
    follow = [f"Best {r['label']} stocks for the long run" for r in lead[:2] if r.get("key")] + ["What's moving the market today?"]
    return "\n\n".join(parts), follow



async def horizon(q: nlu.Query, trace: list[dict], rs: Reasoning) -> tuple[str, list[str]]:
    from app.services.advisor import horizons

    kind = q.term if q.term in horizons.HORIZONS else "swing"
    profile = horizons.Profile.from_params(q.amount or q.budget, None, q.risk or "medium", q.count or 5)
    progress.notify("market_scan")
    started = time.monotonic()
    result = await horizons.advise(kind, profile)
    trace.append({"tool": f"{kind}_scan", "ms": int((time.monotonic() - started) * 1000)})
    for step in result.get("method") or []:
        rs.add("Scanned" if not rs.steps else "Checked", step)
    if result.get("ideas"):
        top = result["ideas"][0]
        rs.add("Reached a conclusion", f"Strongest {kind} setup: {top['name']} ({top['setup'].lower()}), confidence {top['confidence']}%.")
    body = horizons.markdown(result)
    others = [h for h in ("intraday", "swing", "positional") if h != kind]
    return body, [f"{horizons.HORIZONS[o]['label']} ideas" for o in others] + ["Best stocks for the long run"]
