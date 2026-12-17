import statistics

from rich.style import Style
from rich.table import Table
from rich.text import Text

from . import glossary
from .fmt import DOWN, GOLD, MUTED, PAPER, UP, display_symbol, inr, num, signed, to_float

GOOD, BAD, NEUTRAL = "good", "bad", "neutral"
TONE = {GOOD: UP, BAD: DOWN, NEUTRAL: GOLD}
INFO = "#b48ead"


def term_style(label: str, base: str = MUTED, key: str | None = None) -> Style:
    style = Style.parse(base)
    found = key or glossary.lookup(label)
    return style + Style(meta={"term": found}) if found else style


def term_text(label: str, base: str = MUTED, key: str | None = None) -> Text:
    return Text(label, style=term_style(label, base, key))


def rsi_reading(rsi) -> tuple[str, str] | None:
    r = to_float(rsi)
    if r is None:
        return None
    if r >= 70:
        return f"RSI {r:.0f} is overbought: buyers have pushed hard, so a pause or pullback is common", NEUTRAL
    if r >= 55:
        return f"RSI {r:.0f} shows healthy buying momentum without being stretched", GOOD
    if r > 45:
        return f"RSI {r:.0f} is neutral: no strong push either way", NEUTRAL
    if r > 30:
        return f"RSI {r:.0f} shows weak momentum: sellers have the upper hand", BAD
    return f"RSI {r:.0f} is oversold: heavy selling, a bounce is possible but the trend is down", BAD


def vix_reading(vix) -> tuple[str, str] | None:
    v = to_float(vix)
    if v is None:
        return None
    if v < 12:
        return f"India VIX {v:.1f}: very calm, traders expect small moves", GOOD
    if v < 18:
        return f"India VIX {v:.1f}: normal levels of fear", GOOD
    if v < 25:
        return f"India VIX {v:.1f}: nervous, expect bigger swings", NEUTRAL
    return f"India VIX {v:.1f}: fearful, very large swings likely", BAD


def pcr_reading(pcr) -> tuple[str, str] | None:
    p = to_float(pcr)
    if p is None:
        return None
    if p < 0.7:
        return f"PCR {p:.2f}: call-heavy, options traders expect weakness", BAD
    if p <= 1.3:
        return f"PCR {p:.2f}: balanced options bets", NEUTRAL
    return f"PCR {p:.2f}: put-heavy, traders bet the market holds up", GOOD


def breadth_reading(adv, dec) -> tuple[str, str] | None:
    a, d = to_float(adv), to_float(dec)
    if not a and not d:
        return None
    ratio = (a or 0) / d if d else 9.9
    share = 100 * (a or 0) / ((a or 0) + (d or 0))
    if ratio >= 1.5:
        return f"{a:,.0f} up vs {d:,.0f} down ({share:.0f}%): broad buying", GOOD
    if ratio >= 1.05:
        return f"{a:,.0f} up vs {d:,.0f} down: slightly more buyers than sellers", GOOD
    if ratio > 0.95:
        return f"{a:,.0f} up vs {d:,.0f} down: an evenly split market", NEUTRAL
    if ratio > 0.67:
        return f"{a:,.0f} up vs {d:,.0f} down: more stocks falling than rising", BAD
    return f"Only {a:,.0f} rose while {d:,.0f} fell: broad selling", BAD


def regime_reading(regime: dict | None) -> tuple[str, str] | None:
    if not regime or regime.get("score") is None:
        return None
    score = regime["score"]
    label = regime.get("label") or ""
    if score >= 45:
        return f"Regime {score:+.0f} ({label}): strong risk appetite, breakouts tend to work", GOOD
    if score >= 15:
        return f"Regime {score:+.0f} ({label}): leaning positive, buying pullbacks in leaders works best", GOOD
    if score > -15:
        return f"Regime {score:+.0f} ({label}): no clear direction, be picky and trade smaller", NEUTRAL
    if score > -45:
        return f"Regime {score:+.0f} ({label}): defensive market, cut size and protect capital", BAD
    return f"Regime {score:+.0f} ({label}): capital protection first, most new buys fail here", BAD


def flows_reading(fii, dii) -> tuple[str, str] | None:
    f, d = to_float(fii), to_float(dii)
    if f is None and d is None:
        return None
    parts = []
    if f is not None:
        parts.append(f"FIIs {'bought' if f >= 0 else 'sold'} ₹{abs(f):,.0f} cr")
    if d is not None:
        parts.append(f"DIIs {'bought' if d >= 0 else 'sold'} ₹{abs(d):,.0f} cr")
    net = (f or 0) + (d or 0)
    return ", ".join(parts), GOOD if net > 0 else BAD if net < 0 else NEUTRAL


def _line(icon: str, text: str, tone: str) -> Text:
    out = Text()
    out.append(f"{icon} ", style=TONE.get(tone, GOLD))
    out.append(text, style=PAPER)
    return out


def reading(text: str, tone: str = NEUTRAL) -> Text:
    return _line("ⓘ", text, tone)


def board_readings(board: dict, state: dict | None) -> dict[str, Text]:
    board, state = board or {}, state or {}
    out: dict[str, Text] = {}
    rows = {r.get("label"): r for r in board.get("headline") or state.get("indices") or []}
    nifty = rows.get("Nifty 50") or {}
    if nifty.get("change_pct") is not None:
        c = nifty["change_pct"]
        mood = "a strong day" if c >= 1 else "a positive day" if c > 0.15 else "a flat day" if c >= -0.15 else "a weak day" if c > -1 else "a sharp fall"
        text = f"Nifty 50 {signed(c, 2, '%')}: {mood} for India's biggest companies."
        bank = rows.get("Nifty Bank") or {}
        if bank.get("change_pct") is not None and (bank["change_pct"] >= 0) != (c >= 0):
            text += f" Banks are going the other way ({signed(bank['change_pct'], 2, '%')})."
        vix = vix_reading((rows.get("India VIX") or {}).get("ltp"))
        if vix:
            text += f" {vix[0]}."
        out["indices"] = reading(text, GOOD if c > 0.15 else BAD if c < -0.15 else NEUTRAL)
    b = state.get("breadth") or (board.get("breadth") or {}).get("market") or {}
    pulse_parts = []
    tone = NEUTRAL
    br = breadth_reading(b.get("advancers"), b.get("decliners"))
    if br:
        pulse_parts.append(br[0])
        tone = br[1]
    pcr = pcr_reading(((state.get("derivatives") or {}).get("nifty") or {}).get("pcr_oi"))
    if pcr:
        pulse_parts.append(pcr[0])
    flows = flows_reading(((state.get("flows") or {}).get("fii") or {}).get("net_cr"), ((state.get("flows") or {}).get("dii") or {}).get("net_cr"))
    if flows:
        pulse_parts.append(flows[0])
    if pulse_parts:
        out["pulse"] = reading(". ".join(pulse_parts) + ".", tone)
    sectors = [s for s in board.get("sectors") or [] if s.get("change_pct") is not None]
    if sectors:
        ranked = sorted(sectors, key=lambda s: s["change_pct"], reverse=True)
        top, low = ranked[0], ranked[-1]
        name = lambda s: str(s.get("label", "")).replace("Nifty ", "")
        up = sum(1 for s in sectors if s["change_pct"] > 0)
        out["sectors"] = reading(f"{name(top)} leads ({signed(top['change_pct'], 2, '%')}), {name(low)} lags ({signed(low['change_pct'], 2, '%')}). "
                                 f"{up} of {len(sectors)} sectors are up.", GOOD if up > len(sectors) / 2 else BAD if up < len(sectors) / 2 else NEUTRAL)
    n50 = (board.get("breadth") or {}).get("nifty50") or {}
    groups = [g for g in board.get("heatmap") or [] if g.get("avg_change_pct") is not None]
    if n50.get("total") or groups:
        text = ""
        if n50.get("total"):
            text = f"{n50.get('advancers', 0)} of {n50['total']} Nifty stocks are green. "
        if groups:
            best = max(groups, key=lambda g: g["avg_change_pct"])
            worst = min(groups, key=lambda g: g["avg_change_pct"])
            text += f"Strongest group: {best.get('industry')} ({signed(best['avg_change_pct'], 1, '%')}); weakest: {worst.get('industry')} " \
                    f"({signed(worst['avg_change_pct'], 1, '%')}). Deeper colour = bigger move; click a tile."
        out["heatmap"] = reading(text.strip(), GOOD if n50.get("advancers", 0) > n50.get("decliners", 0) else BAD)
    gainers = ((board.get("movers") or {}).get("gainers") or [])[:1]
    if gainers:
        g = gainers[0]
        out["movers"] = reading(f"Top Nifty gainer {display_symbol(g.get('symbol'))} {signed(g.get('change_pct'), 2, '%')}. Big one-day jumps often "
                                f"come from news; check it before chasing.", NEUTRAL)
    world = state.get("global") or board.get("global") or []
    if world:
        by = {str(r.get("label", "")).lower(): r for r in world}
        bits = []
        us = [r for r in world if r.get("group") == "us" and r.get("change_pct") is not None]
        if us:
            avg = statistics.mean(r["change_pct"] for r in us)
            bits.append(f"US markets {'up' if avg > 0 else 'down'} overnight ({signed(avg, 2, '%')} avg)")
        asia = [r for r in world if r.get("group") == "asia" and r.get("change_pct") is not None]
        if asia:
            ups = sum(1 for r in asia if r["change_pct"] > 0)
            bits.append(f"Asia {ups} of {len(asia)} up")
        crude = by.get("brent crude") or by.get("crude oil") or by.get("brent")
        if crude and crude.get("change_pct") is not None:
            bits.append(f"oil {signed(crude['change_pct'], 1, '%')} ({'costlier oil hurts India, a big importer' if crude['change_pct'] > 0 else 'cheaper oil helps India'})")
        fx = by.get("usd/inr")
        if fx and fx.get("change_pct") is not None and abs(fx["change_pct"]) >= 0.1:
            bits.append(f"rupee {'weaker' if fx['change_pct'] > 0 else 'stronger'} (helps {'IT exporters' if fx['change_pct'] > 0 else 'importers'})")
        if bits:
            text = "; ".join(bits)
            out["world"] = reading(text[:1].upper() + text[1:] + ".", NEUTRAL)
    if state.get("news"):
        out["news"] = reading("Market headlines. Ask tiberius AI (F4) how a headline affects a stock.", NEUTRAL)
    return out


def _peer_pe(detail: dict) -> float | None:
    values = [to_float(p.get("pe")) for p in detail.get("peers") or []]
    values = [v for v in values if v and v > 0]
    return statistics.median(values) if len(values) >= 2 else (values[0] if values else None)


def stock_summary(detail: dict, quote: dict | None) -> list[tuple[str, str, str, str | None]]:
    detail = detail or {}
    q = quote or detail.get("quote") or {}
    profile = detail.get("profile") or {}
    snap = detail.get("snapshot") or {}
    stats = detail.get("stats") or {}
    tech = detail.get("technicals") or {}
    out: list[tuple[str, str, str, str | None]] = []
    ltp = to_float(q.get("ltp"))
    change = to_float(q.get("change_pct"))
    if change is not None:
        text = f"{'Up' if change > 0 else 'Down' if change < 0 else 'Flat'} {abs(change):.2f}% today"
        lo, hi = to_float(q.get("low")), to_float(q.get("high"))
        if ltp and lo is not None and hi and hi > lo:
            pos = (ltp - lo) / (hi - lo)
            text += ", trading near the day's high" if pos >= 0.8 else ", trading near the day's low" if pos <= 0.2 else ", mid-way through today's range"
        out.append(("Today", text, GOOD if change > 0.2 else BAD if change < -0.2 else NEUTRAL, "change"))
    lo52 = to_float(snap.get("fifty_two_week_low") or stats.get("low_52w"))
    hi52 = to_float(snap.get("fifty_two_week_high") or stats.get("high_52w"))
    if ltp and lo52 and hi52 and hi52 > lo52:
        pos = 100 * (ltp - lo52) / (hi52 - lo52)
        if pos > 100:
            out.append(("1-year range", f"Trading above its 52-week high of ₹{num(hi52)}: a fresh 1-year high", GOOD, "range_52w"))
        elif pos < 0:
            out.append(("1-year range", f"Trading below its 52-week low of ₹{num(lo52)}: a fresh 1-year low", BAD, "range_52w"))
        else:
            where = "close to its 1-year high" if pos >= 85 else "in the upper half of its 1-year range" if pos >= 55 else \
                "in the lower half of its 1-year range" if pos >= 20 else "close to its 1-year low"
            out.append(("1-year range", f"{pos:.0f}% of the way from its 52-week low to high: {where}",
                        GOOD if pos >= 55 else BAD if pos < 20 else NEUTRAL, "range_52w"))
    trend = tech.get("trend")
    if trend:
        gap = to_float(tech.get("vs_sma200_pct"))
        text = {"uptrend": "Uptrend", "downtrend": "Downtrend"}.get(trend, "Sideways")
        if gap is not None:
            text += f": price is {abs(gap):.1f}% {'above' if gap >= 0 else 'below'} its 200-day average"
        out.append(("Trend", text, GOOD if trend == "uptrend" else BAD if trend == "downtrend" else NEUTRAL, "trend"))
    rsi = rsi_reading(tech.get("rsi14"))
    if rsi:
        out.append(("Momentum", rsi[0], rsi[1], "rsi"))
    val = profile.get("valuation") or {}
    pe = to_float(val.get("trailing_pe") or snap.get("trailing_pe"))
    peer = _peer_pe(detail)
    if pe and pe > 0:
        if peer:
            diff = 100 * (pe / peer - 1)
            verdict = "cheaper than" if diff < -10 else "pricier than" if diff > 10 else "in line with"
            out.append(("Valuation", f"P/E {pe:.1f} vs peers {peer:.1f}: {verdict} similar companies",
                        GOOD if diff < -10 else BAD if diff > 25 else NEUTRAL, "pe"))
        else:
            out.append(("Valuation", f"P/E {pe:.1f}: you pay ₹{pe:.0f} for each ₹1 of yearly profit", NEUTRAL, "pe"))
    elif pe is not None:
        out.append(("Valuation", "No meaningful P/E: the company made a loss over the last year", BAD, "pe"))
    roe = to_float((profile.get("profitability") or {}).get("roe_pct"))
    if roe is not None:
        verdict = "excellent" if roe >= 20 else "good" if roe >= 15 else "average" if roe >= 10 else "weak"
        out.append(("Quality", f"ROE {roe:.0f}%: {verdict} returns on shareholders' money", GOOD if roe >= 15 else BAD if roe < 10 else NEUTRAL, "roe"))
    de = to_float((profile.get("balance_sheet") or {}).get("debt_to_equity"))
    industry = f"{detail.get('index_industry') or ''} {profile.get('industry') or ''} {profile.get('sector') or ''}".lower()
    if de is not None and not any(w in industry for w in ("bank", "financ", "nbfc", "insurance")):
        verdict = "almost debt-free" if de < 0.1 else "low debt" if de < 0.5 else "moderate debt" if de < 1.5 else "heavy debt"
        out.append(("Debt", f"Debt/equity {de:.2f}: {verdict}", GOOD if de < 0.5 else BAD if de >= 1.5 else NEUTRAL, "debt_equity"))
    vol = to_float(stats.get("annualised_volatility_pct_1y"))
    dd = to_float(stats.get("max_drawdown_pct_1y"))
    if vol is not None:
        verdict = "steady" if vol < 20 else "moderate swings" if vol < 35 else "very volatile"
        text = f"Volatility {vol:.0f}% a year: {verdict}"
        if dd is not None:
            text += f"; worst fall in the past year {abs(dd):.0f}%"
        out.append(("Risk", text, GOOD if vol < 20 else BAD if vol >= 35 else NEUTRAL, "volatility"))
    dy = to_float((profile.get("per_share") or {}).get("dividend_yield_pct") or snap.get("dividend_yield_pct"))
    if dy:
        out.append(("Income", f"Dividend yield {dy:.1f}%: about ₹{dy * 1000:,.0f} a year per ₹1 lakh invested", GOOD if dy >= 1 else NEUTRAL,
                    "dividend_yield"))
    analysts = profile.get("analysts") or {}
    target = to_float(analysts.get("target_mean"))
    if target and ltp and 0.3 <= target / ltp <= 2.5:
        up = 100 * (target / ltp - 1)
        count = to_float(analysts.get("analyst_count"))
        who = f"{count:.0f} analysts" if count else "Analysts"
        out.append(("Analysts", f"{who} see ₹{num(target)} on average, {abs(up):.0f}% {'above' if up >= 0 else 'below'} today",
                    GOOD if up >= 10 else BAD if up < 0 else NEUTRAL, "analyst_target"))
    return out


def render_summary(detail: dict, quote: dict | None, width: int = 60) -> list:
    rows = stock_summary(detail, quote)
    lines: list = []
    if rows:
        grid = Table.grid(padding=(0, 1), expand=True)
        grid.add_column(no_wrap=True, width=1)
        grid.add_column(no_wrap=True)
        grid.add_column(ratio=1)
        for label, text, tone, key in rows:
            grid.add_row(Text("●", style=TONE[tone]), Text(label, style=term_style(label, MUTED, key)), Text(text, style=PAPER))
        lines.append(grid)
    if rows:
        good = sum(1 for r in rows if r[2] == GOOD)
        bad = sum(1 for r in rows if r[2] == BAD)
        tally = Text()
        tally.append(f"{good} positives", style=UP)
        tally.append(" · ", style=MUTED)
        tally.append(f"{bad} concerns", style=DOWN)
        tally.append(" · not advice, click a label to learn it", style=MUTED)
        lines.append(tally)
    return lines


def pivot_reading(detail: dict, quote: dict | None) -> Text | None:
    piv = detail.get("pivots") or {}
    ltp = to_float((quote or detail.get("quote") or {}).get("ltp"))
    p = to_float(piv.get("pivot"))
    if ltp is None or p is None:
        return None
    above = ltp >= p
    nxt = to_float(piv.get("r1") if above else piv.get("s1"))
    text = f"Price is {'above' if above else 'below'} today's pivot ({num(p)}): {'a bullish' if above else 'a bearish'} tone for the day"
    if nxt:
        text += f". Next {'resistance R1' if above else 'support S1'} is {num(nxt)}"
    return reading(text + ".", GOOD if above else BAD)


def idea_plain(idea: dict) -> Text | None:
    entry, stop = to_float(idea.get("entry")), to_float(idea.get("stop"))
    if not entry:
        return None
    short = idea.get("side") == "short"
    qty = int(to_float(idea.get("qty")) or 0)
    targets = [to_float(t) for t in idea.get("targets") or [] if to_float(t)]
    if stop is None:
        text = f"Buy around ₹{num(entry)}" + (f": {qty} shares for about {inr(qty * entry)}" if qty else "") + \
               ". A long-term holding: review it after each quarterly result instead of using a tight stop."
        return reading(text, NEUTRAL)
    per = abs(entry - stop)
    verb = "Sell short" if short else "Buy"
    side = "below" if short else "above"
    text = f"{verb} only if the price trades {side} ₹{num(entry)}. If it then {'rises' if short else 'falls'} to ₹{num(stop)}, exit"
    if qty:
        text += f" and lose about {inr(per * qty)} (₹{num(per)} a share × {qty})"
    if targets and per:
        gain = abs(targets[0] - entry)
        text += f". Target 1 ₹{num(targets[0])} makes about {inr(gain * qty) if qty else f'₹{num(gain)} a share'}, {gain / per:.1f}x the risk"
    return reading(text + ".", NEUTRAL)


def term_example(key: str, ctx: dict) -> str | None:
    state = ctx.get("state") or {}
    board = ctx.get("board") or {}
    detail = ctx.get("detail") or {}
    quote = ctx.get("quote") or detail.get("quote") or {}
    symbol = display_symbol(ctx.get("symbol"))
    tech = detail.get("technicals") or {}
    profile = detail.get("profile") or {}
    snap = detail.get("snapshot") or {}
    stats = detail.get("stats") or {}
    deriv = (state.get("derivatives") or {}).get("nifty") or {}
    idx = {r.get("label"): r for r in board.get("headline") or state.get("indices") or []}
    b = state.get("breadth") or (board.get("breadth") or {}).get("market") or {}

    def stock(text: str | None) -> str | None:
        return f"{symbol}: {text}" if text and symbol else None

    if key in ("nifty50", "index") and idx.get("Nifty 50"):
        r = idx["Nifty 50"]
        return f"Nifty 50 is at {num(r.get('ltp'))}, {signed(r.get('change_pct'), 2, '%')} today."
    if key == "sensex" and idx.get("Sensex"):
        r = idx["Sensex"]
        return f"Sensex is at {num(r.get('ltp'))}, {signed(r.get('change_pct'), 2, '%')} today."
    if key == "bank_nifty" and idx.get("Nifty Bank"):
        r = idx["Nifty Bank"]
        return f"Nifty Bank is at {num(r.get('ltp'))}, {signed(r.get('change_pct'), 2, '%')} today."
    if key == "india_vix":
        hit = vix_reading((idx.get("India VIX") or {}).get("ltp"))
        return hit[0] + "." if hit else None
    if key in ("breadth", "ad_ratio"):
        hit = breadth_reading(b.get("advancers"), b.get("decliners"))
        return hit[0] + "." if hit else None
    if key == "pcr":
        hit = pcr_reading(deriv.get("pcr_oi"))
        return hit[0] + "." if hit else None
    if key == "max_pain" and deriv.get("max_pain"):
        return f"Nifty max pain for this expiry is {num(deriv['max_pain'], 0)}."
    if key == "iv" and deriv.get("atm_iv_pct"):
        return f"Nifty ATM IV is {deriv['atm_iv_pct']:.1f}% a year."
    if key == "expected_range" and deriv.get("expected_range_1sd"):
        lo, hi = deriv["expected_range_1sd"][:2]
        return f"The options market expects Nifty between {num(lo, 0)} and {num(hi, 0)} by expiry, about two times in three."
    if key == "open_interest" and deriv.get("support_put_oi") and deriv.get("resistance_call_oi"):
        return f"Biggest put wall {num(deriv['support_put_oi'][0].get('strike'), 0)}, call wall {num(deriv['resistance_call_oi'][0].get('strike'), 0)}."
    if key == "fii_dii":
        flows = state.get("flows") or {}
        hit = flows_reading((flows.get("fii") or {}).get("net_cr"), (flows.get("dii") or {}).get("net_cr"))
        return hit[0] + "." if hit else None
    if key == "regime":
        hit = regime_reading(state.get("regime"))
        return hit[0] + "." if hit else None
    if key == "dma_breadth" and b.get("pct_above_200dma") is not None:
        return f"{b['pct_above_200dma']:.0f}% of NSE stocks are above their 200-day average."
    if key == "highs_lows" and b.get("new_52w_highs") is not None:
        return f"{b['new_52w_highs']} stocks hit a 52-week high today and {b.get('new_52w_lows', 0)} a 52-week low."
    if key == "rotation" and state.get("industries"):
        ranked = sorted([i for i in state["industries"] if i.get("median_change_pct") is not None], key=lambda i: i["median_change_pct"])
        if ranked:
            return f"Leading: {ranked[-1]['industry']} {signed(ranked[-1]['median_change_pct'], 2, '%')}. Lagging: {ranked[0]['industry']} " \
                   f"{signed(ranked[0]['median_change_pct'], 2, '%')}."
    if not symbol:
        return None
    ltp = to_float(quote.get("ltp"))
    if key == "ltp" and ltp:
        return stock(f"last traded at ₹{num(ltp)}.")
    if key == "change" and quote.get("change_pct") is not None:
        return stock(f"{signed(quote.get('change'))} ({signed(quote.get('change_pct'), 2, '%')}) since yesterday's close of ₹{num(quote.get('prev_close'))}.")
    if key == "prev_close" and quote.get("prev_close"):
        return stock(f"previous close ₹{num(quote['prev_close'])}.")
    if key in ("ohlc", "day_range") and quote.get("high"):
        return stock(f"open {num(quote.get('open'))}, high {num(quote.get('high'))}, low {num(quote.get('low'))}, now {num(ltp)}.")
    if key == "volume" and quote.get("volume"):
        return stock(f"{to_float(quote['volume']):,.0f} shares traded so far today.")
    if key == "rel_volume" and to_float(snap.get("relative_volume")):
        return stock(f"trading {snap['relative_volume']:.1f}x its normal volume.")
    if key == "vwap" and quote.get("avg_price") and ltp:
        above = ltp >= quote["avg_price"]
        return stock(f"VWAP ₹{num(quote['avg_price'])}; price is {'above' if above else 'below'} it, a {'bullish' if above else 'bearish'} tone.")
    if key == "range_52w":
        rows = [r for r in stock_summary(detail, quote) if r[0] == "1-year range"]
        return stock(rows[0][1] + ".") if rows else None
    if key == "market_cap" and (snap.get("market_cap") or profile.get("market_cap")):
        from .fmt import big_money
        return stock(f"market cap {big_money(snap.get('market_cap') or profile.get('market_cap'))}.")
    if key in ("pe", "peers"):
        rows = [r for r in stock_summary(detail, quote) if r[0] == "Valuation"]
        return stock(rows[0][1] + ".") if rows else None
    if key == "forward_pe" and (profile.get("valuation") or {}).get("forward_pe"):
        return stock(f"forward P/E {(profile['valuation']['forward_pe']):.1f}.")
    if key == "eps" and (profile.get("per_share") or {}).get("eps_ttm"):
        return stock(f"EPS ₹{num(profile['per_share']['eps_ttm'])} over the last 12 months.")
    if key == "pb" and (profile.get("valuation") or {}).get("price_to_book"):
        return stock(f"P/B {profile['valuation']['price_to_book']:.1f}.")
    for label, k in (("Quality", "roe"), ("Debt", "debt_equity"), ("Risk", "volatility"), ("Income", "dividend_yield"),
                     ("Analysts", "analyst_target"), ("Trend", "trend"), ("Momentum", "rsi")):
        if key == k:
            rows = [r for r in stock_summary(detail, quote) if r[0] == label]
            return stock(rows[0][1] + ".") if rows else None
    if key == "macd" and tech.get("macd") is not None:
        return stock(f"MACD {num(tech['macd'])} vs signal {num(tech.get('macd_signal'))}: {tech.get('macd_label', '')}.")
    if key == "sma" and tech.get("sma50"):
        return stock(f"20-day {num(tech.get('sma20'))}, 50-day {num(tech.get('sma50'))}, 200-day {num(tech.get('sma200'))}.")
    if key == "atr" and tech.get("atr14"):
        return stock(f"moves about ₹{num(tech['atr14'])} ({num(tech.get('atr14_pct'))}%) on a typical day.")
    if key == "bollinger" and tech.get("bb_lower"):
        return stock(f"bands from {num(tech['bb_lower'])} to {num(tech.get('bb_upper'))}.")
    if key == "pivots":
        hit = pivot_reading(detail, quote)
        return stock(hit.plain[2:]) if hit else None
    if key == "beta" and (profile.get("risk") or {}).get("beta") is not None:
        beta = profile["risk"]["beta"]
        return stock(f"beta {beta:.2f}: tends to move {'more' if beta > 1.05 else 'less' if beta < 0.95 else 'about as much'} than the market.")
    if key == "drawdown" and stats.get("max_drawdown_pct_1y") is not None:
        return stock(f"worst fall in the past year {abs(stats['max_drawdown_pct_1y']):.0f}%.")
    if key == "returns" and (stats.get("return_pct") or {}).get("1y") is not None:
        return stock(f"{signed(stats['return_pct']['1y'], 1, '%')} over one year.")
    return None
