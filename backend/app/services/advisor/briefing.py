"""Daily pre-planned briefing: market dashboard, sector heatmap, model picks,
long-run leaders and a plan around the user's saved profile.

The market part is computed once and cached for 30 minutes, so opening the
briefing is instant for everyone after the first request; the personal plan
is added per request (it is pure arithmetic).
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone

from app.services import market_data
from app.services.advisor import engine, nlu, planner
from app.services.advisor.universes import CORE, MARKET_DASHBOARD, SECTORS, display_name
from app.services.memory_store import store

CACHE_KEY = "advisor:briefing:market"
CACHE_TTL_S = 30 * 60
_lock = asyncio.Lock()


async def _quotes_chunked(symbols: list[str], trace: list[dict]) -> dict[str, dict]:
    chunks = [symbols[i:i + 40] for i in range(0, len(symbols), 40)]
    results = await asyncio.gather(*(engine._quotes(chunk, trace) for chunk in chunks))
    merged: dict[str, dict] = {}
    for part in results:
        merged.update(part)
    return merged


def _market_tone(nifty_chg: float | None, breadth: float | None) -> tuple[str, str]:
    if nifty_chg is None:
        return "unclear", "Index data is unavailable right now - stick to your plan."
    if nifty_chg <= -1.5:
        return "risk-off", ("A sharp down day. Don't panic-sell long-term holdings; if you are deploying a lump sum in "
                            "tranches, today's weakness is a reasonable day for the next scheduled tranche. SIPs continue as usual.")
    if nifty_chg <= -0.5:
        return "soft", "A mild pullback - normal noise. Keep SIPs running; no action needed on long-term holdings."
    if nifty_chg >= 1.5:
        return "risk-on", ("A strong up day. Avoid chasing stocks that have just jumped; stick to planned tranches "
                           "and consider trimming any position that has grown well past its target weight.")
    if nifty_chg >= 0.5:
        return "firm", "A steady positive session. Stay on plan; no reason to change allocations."
    tone = "flat"
    if breadth is not None and breadth < 0.4:
        return tone, "The index is flat but most stocks fell - selective pressure under the surface; be patient with new buys."
    return tone, "A quiet session. Nothing in today's tape calls for portfolio changes."


async def _market_section() -> dict:
    trace: list[dict] = []
    dashboard_symbols = [s for _, s in MARKET_DASHBOARD]
    sector_symbols = sorted({s for sec in SECTORS.values() for s in sec["symbols"]} | set(CORE))
    quotes_task = _quotes_chunked(dashboard_symbols + sector_symbols, trace)
    stats_task = engine._stats(CORE, trace)
    quant_task = engine._quant(CORE, nlu.Query(text="", horizon_years=1.0, risk="medium"), trace)
    quotes, stats, quant = await asyncio.gather(quotes_task, stats_task, quant_task)

    dash_rows = []
    for label, symbol in MARKET_DASHBOARD:
        q = quotes.get(symbol)
        if q:
            dash_rows.append([label, engine._price(q.get("ltp")), engine._pct(q.get("change_pct"), 2)])

    sector_rows = []
    advancers = decliners = 0
    for key, sec in SECTORS.items():
        rows = [quotes[s] for s in sec["symbols"] if s in quotes and quotes[s].get("change_pct") is not None]
        if not rows:
            continue
        avg = sum(r["change_pct"] for r in rows) / len(rows)
        best = max(rows, key=lambda r: r["change_pct"])
        worst = min(rows, key=lambda r: r["change_pct"])
        advancers += sum(1 for r in rows if r["change_pct"] > 0)
        decliners += sum(1 for r in rows if r["change_pct"] < 0)
        sector_rows.append((avg, [sec["label"], engine._pct(avg, 2),
                                  f"{display_name(best['symbol'])} {engine._pct(best['change_pct'], 1)}",
                                  f"{display_name(worst['symbol'])} {engine._pct(worst['change_pct'], 1)}"]))
    sector_rows.sort(key=lambda item: item[0], reverse=True)
    breadth = advancers / (advancers + decliners) if (advancers + decliners) else None
    nifty = quotes.get("^NSEI", {}).get("change_pct")
    tone, tone_text = _market_tone(nifty, breadth)

    ranked = engine.score_universe(CORE, stats, quant, 5.0)
    return {
        "generated_at": time.time(),
        "dashboard": dash_rows,
        "sectors": [row for _, row in sector_rows],
        "breadth": breadth,
        "tone": tone,
        "tone_text": tone_text,
        "leaders": ranked[:5],
        "model_line": engine._model_line(quant),
        "picks": (quant or {}).get("picks", []),
        "proven": engine._model_proven(quant),
        "consensus": [c for c in (quant or {}).get("consensus", []) if c.get("conviction") in ("high", "medium")][:5],
    }


async def market_snapshot() -> dict:
    cached = store.get(CACHE_KEY)
    if cached:
        return json.loads(cached)
    async with _lock:  # one rebuild at a time; others wait and reuse it
        cached = store.get(CACHE_KEY)
        if cached:
            return json.loads(cached)
        data = await _market_section()
        if data["dashboard"] or data["sectors"]:
            store.set(CACHE_KEY, json.dumps(data, default=str), CACHE_TTL_S)
        return data


async def build_briefing(profile: dict | None = None) -> str:
    data = await market_snapshot()
    generated = datetime.fromtimestamp(data["generated_at"], tz=timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    parts = [f"# Tiberius daily briefing\n_Prepared {generated} · refreshes every 30 minutes._"]
    breadth = data.get("breadth")
    parts.append(f"## Market tone: **{data['tone'].upper()}**\n{data['tone_text']}"
                 + (f"\n\nBreadth across Tiberius's sector baskets: **{breadth:.0%} of stocks up**." if breadth is not None else ""))
    if data["dashboard"]:
        parts.append("## Dashboard\n" + engine._table(["Market", "Level", "Today"], data["dashboard"]))
    if data["sectors"]:
        parts.append("## Sector heatmap\n" + engine._table(["Sector", "Avg move", "Best", "Worst"], data["sectors"]))
    if data["leaders"]:
        lines = [f"{i}. **{r['name']}** - {engine._why(r)}" for i, r in enumerate(data["leaders"], 1)]
        parts.append("## Long-run leaders among Nifty large caps\n" + "\n".join(lines) + f"\n\n{data['model_line']}")
    if data["consensus"]:
        parts.append("## Model conviction (5/10/20-day agents agree)\n" + ", ".join(
            f"**{display_name(c['symbol'])}** ({c['conviction']})" for c in data["consensus"]))

    q = nlu.merge_profile(nlu.Query(text="", intent="plan"), profile)
    if q.amount or q.monthly or (profile and (profile.get("risk") or profile.get("horizon_years"))):
        plan = planner.build_plan(q.risk, q.horizon_years, q.amount, q.monthly, None,
                                  data.get("picks"), bool(data.get("proven")))
        parts.append("## Your plan for today\n" + planner.plan_markdown(plan))
    else:
        parts.append("## Your plan for today\nSave your amount, monthly SIP, horizon and risk in **Profile** and this "
                     "section becomes a rupee-by-rupee plan built around you.")
    parts.append("## Today's checklist\n- SIPs: continue as scheduled - no market view changes that.\n"
                 "- Lump sums: deploy only the tranche that is due; don't accelerate or delay based on one day.\n"
                 "- Holdings: rebalance only if a position has drifted 5+ points from its target weight.\n"
                 f"\n---\n{engine.DISCLAIMER}")
    return "\n\n".join(parts)
