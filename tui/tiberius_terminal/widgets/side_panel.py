from ..fmt import DOWN, UP
from rich.text import Text
from textual.widgets import Static


def render_topbook(symbol: str, quote: dict | None) -> Text:
    from ..fmt import MUTED, PAPER, compact, display_symbol, market_session, num, signed, tone
    text = Text(f"{display_symbol(symbol)}\n", style=f"bold {PAPER}")
    if not quote:
        text.append("Waiting for a quote…", style=MUTED)
        return text
    text.append(f"{num(quote.get('ltp'))}  ", style=f"bold {PAPER}")
    text.append(f"{signed(quote.get('change'))} ({signed(quote.get('change_pct'), 2, '%')})\n\n", style=tone(quote.get("change_pct")))
    rows = [("Open", "open"), ("Day high", "high"), ("Day low", "low"), ("Prev close", "prev_close"), ("Avg price", "avg_price"),
            ("Upper circuit", "upper_circuit"), ("Lower circuit", "lower_circuit")]
    for label, key in rows:
        value = quote.get(key)
        if isinstance(value, (int, float)) and value > 0:
            text.append(f"{label:<14}", style=MUTED)
            text.append(f"{num(value):>14}\n", style=PAPER)
    if isinstance(quote.get("volume"), (int, float)) and quote["volume"] > 0:
        text.append(f"{'Volume':<14}", style=MUTED)
        text.append(f"{compact(quote['volume']):>14}\n", style=PAPER)
    depth = [d for d in (quote.get("depth") or []) if (d.get("bid") or 0) > 0 or (d.get("ask") or 0) > 0]
    bid, ask = quote.get("bid"), quote.get("ask")
    text.append("\n")
    if depth:
        text.append(f"{'Bid qty':>9}{'Bid':>10}{'Ask':>10}{'Ask qty':>9}\n", style=MUTED)
        for d in depth[:5]:
            text.append(f"{compact(d.get('bid_qty')):>9}", style=MUTED)
            text.append(f"{num(d.get('bid')) if (d.get('bid') or 0) > 0 else '-':>10}", style=UP)
            text.append(f"{num(d.get('ask')) if (d.get('ask') or 0) > 0 else '-':>10}", style=DOWN)
            text.append(f"{compact(d.get('ask_qty')):>9}\n", style=MUTED)
    elif (bid or 0) > 0 or (ask or 0) > 0:
        text.append(f"Best bid {num(bid) if (bid or 0) > 0 else '-'}", style=UP)
        text.append(f"    Best ask {num(ask) if (ask or 0) > 0 else '-'}\n", style=DOWN)
    else:
        session = market_session()
        text.append("No bids or offers right now.\n" if session == "open" else "The order book is empty while the market is closed.\nBids and offers return at the 09:00 IST pre-open.\n", style=MUTED)
    buys, sells = quote.get("total_buy_qty") or 0, quote.get("total_sell_qty") or 0
    if buys or sells:
        width = 28
        share = round(width * buys / (buys + sells)) if buys + sells else width // 2
        text.append("\n" + "█" * share, style=UP)
        text.append("█" * (width - share) + "\n", style=DOWN)
        text.append(f"Buyers {compact(buys)} · Sellers {compact(sells)}", style=MUTED)
    return text


def render_movers(category: str, items: list[dict]) -> Text:
    text = Text(f"Movers · {category}\n", style="bold #e8e8e8")
    if not items:
        text.append("No data - provider unreachable or empty.", style="#8a8a8a")
        return text
    for item in items[:12]:
        up = item.get("change_pct", 0) >= 0
        from ..fmt import display_symbol
        text.append(f"{display_symbol(item['symbol']):<12}", style="#e8e8e8")
        text.append(f"{item.get('price', 0):>10.2f}  ", style="#c4c4c4")
        text.append(f"{item.get('change_pct', 0):+.2f}%\n", style=UP if up else DOWN)
    return text


def render_india(query: str | None, payload: dict) -> Text:
    heading = f"NSE INDIA · '{query}'" if query else "NSE INDIA · browse"
    text = Text(f"{heading}\n", style="bold #e8e8e8")
    results = payload.get("results", [])
    total = payload.get("total", 0)
    if not results:
        text.append("No matches." if query else "No data - NSE unreachable.", style="#8a8a8a")
        return text
    for item in results[:15]:
        text.append(f"{item['symbol']:<12}", style="#e8e8e8")
        text.append(f"{item.get('ticker', ''):<14}", style="#8a8a8a")
        text.append(f"{item.get('name', '')}\n", style="#c4c4c4")
    if total > len(results):
        text.append(f"\n({total} total - select a symbol or refine the search to narrow it down)", style="#8a8a8a")
    return text


def render_news(symbol: str, payload: dict) -> Text:
    text = Text(f"NEWS · {symbol}\n", style="bold #e8e8e8")
    if not payload.get("configured", True):
        text.append("Set FINNHUB_API_KEY to enable news.", style="#8a8a8a")
        return text
    items = payload.get("items", [])
    if not items:
        text.append("No recent news found.", style="#8a8a8a")
        return text
    for item in items[:10]:
        text.append(f"• {item['headline']}\n", style="#e8e8e8")
        if item.get("source"):
            text.append(f"  {item['source']}\n", style="#8a8a8a")
    return text


def _ipo_price(row: dict) -> str:
    low, high = row.get("price_min"), row.get("price_max")
    if not low and not high:
        return "TBA"
    if not high or low == high:
        return f"₹{low:,.0f}"
    return f"₹{low:,.0f}-{high:,.0f}"


def render_ipos(payload: dict) -> Text:
    text = Text("IPOS · OPEN AND UPCOMING\n", style="bold #e8e8e8")
    rows = payload.get("ipos") or []
    if not rows:
        text.append("No open or upcoming IPOs right now.", style="#8a8a8a")
        return text
    for status, label in (("open", "OPEN FOR BIDDING"), ("upcoming", "UPCOMING")):
        group = [row for row in rows if row.get("status") == status]
        if not group:
            continue
        text.append(f"\n{label} ({len(group)})\n", style="bold #ffa028")
        for row in group[:12]:
            segment = "SME" if row.get("segment") == "sme" else "Mainboard"
            text.append(f"• {row.get('name', '')}", style="#e8e8e8")
            text.append(f"  {segment}\n", style="#8a8a8a")
            dates = f"{row.get('open_date') or 'TBA'} to {row.get('close_date') or 'TBA'}"
            extra = ""
            if status == "open" and row.get("subscription_x") is not None:
                extra = f" · {row['subscription_x']:.2f}x subscribed"
            elif row.get("issue_size_cr"):
                extra = f" · ₹{row['issue_size_cr']:,.0f} Cr"
            text.append(f"  {_ipo_price(row)} · {dates}{extra}\n", style="#00b83a")
    text.append(f"\nSource: {payload.get('source', 'exchange feeds')}. Read the RHP before applying.", style="#8a8a8a")
    return text


_VERDICT_STYLES = {
    "edge": ("EDGE CONFIRMED", "bold #e8e8e8"),
    "weak_edge": ("WEAK EDGE", "bold #ffa028"),
    "no_edge": ("NO EDGE", "bold #ff4d4d"),
    "insufficient_history": ("UNPROVEN", "bold #ffa028"),
}


def render_ai(payload: dict) -> Text:
    horizon = payload.get("horizon_days", "?")
    risk = str(payload.get("risk_profile", "medium")).upper()
    text = Text(f"AI SUGGEST · {horizon}D · {risk} RISK\n", style="bold #e8e8e8")
    track = payload.get("track_record") or {}
    label, style = _VERDICT_STYLES.get(track.get("verdict"), ("UNKNOWN", "bold #ffa028"))
    text.append(f"{label}  ", style=style)
    text.append(f"{track.get('verdict_text', '')}\n", style="#c4c4c4")
    if track.get("scored_days"):
        text.append(
            f"rank IC {track.get('mean_rank_ic', 0):+.3f} · t {track.get('ic_t_stat', 0):.1f} · "
            f"top-pick hit {track.get('top_pick_hit_rate', 0) * 100:.0f}% · {track.get('scored_days')} days scored\n",
            style="#8a8a8a",
        )
    text.append(f"\n{payload.get('action', '')}\n\n", style="#e8e8e8")
    for row in (payload.get("ranking") or [])[:10]:
        expected = float(row.get("expected_return_pct") or 0)
        weight = float(row.get("suggested_weight_pct") or 0)
        text.append(f"{str(row.get('symbol', '')):<13}", style="#e8e8e8")
        text.append(f"{expected:+6.2f}%", style=UP if expected >= 0 else DOWN)
        text.append(f"  {weight:4.1f}%\n" if weight else "\n", style="bold #e8e8e8")
        reasons = row.get("reasons") or []
        if reasons:
            text.append(f"  {' · '.join(map(str, reasons))}\n", style="#8a8a8a")
    for item in payload.get("skipped") or []:
        text.append(f"skipped {item.get('symbol')}: {item.get('reason')}\n", style="#8a8a8a")
    text.append(f"\n{payload.get('disclaimer', '')}", style="#8a8a8a")
    return text


class SidePanel(Static):

    def __init__(self, **kwargs):
        super().__init__(id="side-panel", **kwargs)
        self.border_title = "QUOTE"
        self.mode = "topbook"
        self._last_symbol = ""
        self._last_quote: dict | None = None

    def show_topbook(self, symbol: str, quote: dict | None) -> None:
        self.mode = "topbook"
        self._last_symbol = symbol
        self._last_quote = quote
        self.update(render_topbook(symbol, quote))

    def show_movers(self, category: str, items: list[dict]) -> None:
        self.mode = "movers"
        self.update(render_movers(category, items))

    def show_news(self, symbol: str, payload: dict) -> None:
        self.mode = "news"
        self.update(render_news(symbol, payload))

    def show_ipos(self, payload: dict) -> None:
        self.mode = "ipo"
        self.update(render_ipos(payload))

    def show_india(self, query: str | None, payload: dict) -> None:
        self.mode = "india"
        self.update(render_india(query, payload))

    def show_ai(self, payload: dict) -> None:
        self.mode = "ai"
        self.update(render_ai(payload))

    def refresh_if_topbook(self, symbol: str, quote: dict) -> None:
        if self.mode == "topbook" and symbol.upper() == self._last_symbol.upper():
            self.show_topbook(symbol, quote)
