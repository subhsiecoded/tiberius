from rich.text import Text
from textual.widgets import Static

# Pure render functions first - each takes plain data and returns a Rich
# Text, with no widget/mounting involved, so they're testable on their own
# without a running Textual app.


def render_topbook(symbol: str, quote: dict | None) -> Text:
    text = Text(f"TOP OF BOOK · {symbol}\n", style="bold #00ff41")
    if not quote:
        text.append("Waiting for a quote…", style="#006622")
        return text
    bid, ask = quote.get("bid"), quote.get("ask")
    if bid is None or ask is None:
        text.append("Not available for this symbol via the current feed.", style="#006622")
        return text
    bid_size, ask_size = quote.get("bid_size"), quote.get("ask_size")
    text.append(f"BID {bid:.2f}", style="#00ff41")
    if bid_size is not None:
        text.append(f" x{bid_size}", style="#006622")
    text.append("    ")
    text.append(f"ASK {ask:.2f}", style="#ff3b3b")
    if ask_size is not None:
        text.append(f" x{ask_size}", style="#006622")
    return text


def render_movers(category: str, items: list[dict]) -> Text:
    text = Text(f"MOVERS · {category.upper()}\n", style="bold #00ff41")
    if not items:
        text.append("No data - provider unreachable or empty.", style="#006622")
        return text
    for item in items[:12]:
        up = item.get("change_pct", 0) >= 0
        text.append(f"{item['symbol']:<8}", style="#00ff41")
        text.append(f"{item.get('price', 0):>10.2f}  ", style="#00b030")
        text.append(f"{item.get('change_pct', 0):+.2f}%\n", style="#00ff41" if up else "#ff3b3b")
    return text


def render_india(query: str | None, payload: dict) -> Text:
    """NSE's own published equity list (see backend/app/services/
    nse_universe.py), not a fuzzy third-party search - `total` here is
    the real count of matches (or of the whole exchange, with no query),
    not just how many are shown on this page.
    """
    heading = f"NSE INDIA · '{query}'" if query else "NSE INDIA · browse"
    text = Text(f"{heading}\n", style="bold #00ff41")
    results = payload.get("results", [])
    total = payload.get("total", 0)
    if not results:
        text.append("No matches." if query else "No data - NSE unreachable.", style="#006622")
        return text
    for item in results[:15]:
        text.append(f"{item['symbol']:<12}", style="#00ff41")
        text.append(f"{item.get('yahoo_symbol', ''):<14}", style="#006622")
        text.append(f"{item.get('name', '')}\n", style="#00b030")
    if total > len(results):
        text.append(f"\n({total} total - select a symbol or refine the search to narrow it down)", style="#006622")
    return text


def render_news(symbol: str, payload: dict) -> Text:
    text = Text(f"NEWS · {symbol}\n", style="bold #00ff41")
    if not payload.get("configured", True):
        text.append("Set FINNHUB_API_KEY to enable news.", style="#006622")
        return text
    items = payload.get("items", [])
    if not items:
        text.append("No recent news found.", style="#006622")
        return text
    for item in items[:10]:
        text.append(f"• {item['headline']}\n", style="#00ff41")
        if item.get("source"):
            text.append(f"  {item['source']}\n", style="#006622")
    return text


def _ipo_price(row: dict) -> str:
    low, high = row.get("price_min"), row.get("price_max")
    if not low and not high:
        return "TBA"
    if not high or low == high:
        return f"₹{low:,.0f}"
    return f"₹{low:,.0f}-{high:,.0f}"


def render_ipos(payload: dict) -> Text:
    text = Text("IPOS · OPEN AND UPCOMING\n", style="bold #00ff41")
    rows = payload.get("ipos") or []
    if not rows:
        text.append("No open or upcoming IPOs right now.", style="#006622")
        return text
    for status, label in (("open", "OPEN FOR BIDDING"), ("upcoming", "UPCOMING")):
        group = [row for row in rows if row.get("status") == status]
        if not group:
            continue
        text.append(f"\n{label} ({len(group)})\n", style="bold #ffb000")
        for row in group[:12]:
            segment = "SME" if row.get("segment") == "sme" else "Mainboard"
            text.append(f"• {row.get('name', '')}", style="#00ff41")
            text.append(f"  {segment}\n", style="#006622")
            dates = f"{row.get('open_date') or 'TBA'} to {row.get('close_date') or 'TBA'}"
            extra = ""
            if status == "open" and row.get("subscription_x") is not None:
                extra = f" · {row['subscription_x']:.2f}x subscribed"
            elif row.get("issue_size_cr"):
                extra = f" · ₹{row['issue_size_cr']:,.0f} Cr"
            text.append(f"  {_ipo_price(row)} · {dates}{extra}\n", style="#00b83a")
    text.append(f"\nSource: {payload.get('source', 'exchange feeds')}. Read the RHP before applying.", style="#006622")
    return text


_VERDICT_STYLES = {
    "edge": ("EDGE CONFIRMED", "bold #00ff41"),
    "weak_edge": ("WEAK EDGE", "bold #ffb000"),
    "no_edge": ("NO EDGE", "bold #ff3b3b"),
    "insufficient_history": ("UNPROVEN", "bold #ffb000"),
}


def render_ai(payload: dict) -> Text:
    """ai-suggest output: honesty verdict first, then the action, then the
    ranked universe with weights, expected return and the reasons behind it.
    """
    horizon = payload.get("horizon_days", "?")
    risk = str(payload.get("risk_profile", "medium")).upper()
    text = Text(f"AI SUGGEST · {horizon}D · {risk} RISK\n", style="bold #00ff41")
    track = payload.get("track_record") or {}
    label, style = _VERDICT_STYLES.get(track.get("verdict"), ("UNKNOWN", "bold #ffb000"))
    text.append(f"{label}  ", style=style)
    text.append(f"{track.get('verdict_text', '')}\n", style="#00b030")
    if track.get("scored_days"):
        text.append(
            f"rank IC {track.get('mean_rank_ic', 0):+.3f} · t {track.get('ic_t_stat', 0):.1f} · "
            f"top-pick hit {track.get('top_pick_hit_rate', 0) * 100:.0f}% · {track.get('scored_days')} days scored\n",
            style="#006622",
        )
    text.append(f"\n{payload.get('action', '')}\n\n", style="#00ff41")
    for row in (payload.get("ranking") or [])[:10]:
        expected = float(row.get("expected_return_pct") or 0)
        weight = float(row.get("suggested_weight_pct") or 0)
        text.append(f"{str(row.get('symbol', '')):<13}", style="#00ff41")
        text.append(f"{expected:+6.2f}%", style="#00ff41" if expected >= 0 else "#ff3b3b")
        text.append(f"  {weight:4.1f}%\n" if weight else "\n", style="bold #00ff41")
        reasons = row.get("reasons") or []
        if reasons:
            text.append(f"  {' · '.join(map(str, reasons))}\n", style="#006622")
    for item in payload.get("skipped") or []:
        text.append(f"skipped {item.get('symbol')}: {item.get('reason')}\n", style="#006622")
    text.append(f"\n{payload.get('disclaimer', '')}", style="#006622")
    return text


class SidePanel(Static):
    """One panel, several modes (topbook / movers / news), switched by
    command - keeps the layout simple instead of mounting/unmounting
    different widgets for each mode.
    """

    def __init__(self, **kwargs):
        super().__init__(id="side-panel", **kwargs)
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
        """Called on every tick for the selected symbol - only actually
        re-renders if the side panel is currently showing top-of-book for
        THIS symbol, so a tick doesn't yank the user out of a movers/news
        view they asked to see.
        """
        if self.mode == "topbook" and symbol.upper() == self._last_symbol.upper():
            self.show_topbook(symbol, quote)
