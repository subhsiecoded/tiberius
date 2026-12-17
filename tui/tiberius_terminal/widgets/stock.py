import time
from datetime import datetime

from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Static

from ..explain import pivot_reading, render_summary, term_text
from ..fmt import (CYAN, DIM, DOWN, FLASH, GOLD, IST, MUTED, PAPER, UP, WHITE, big_money, compact, display_symbol, ist_clock, num,
                   pct_of_range, range_bar, signed, to_float, tone)
from ..plot import line_chart, volume_bars

RANGES = [("1", "1D", "1m", 1), ("2", "5D", "5m", 5), ("3", "1M", "1h", 31), ("4", "6M", "1d", 183), ("5", "1Y", "1d", 365),
          ("6", "5Y", "1w", 0)]


def candle_ts(candle: dict) -> float:
    ts = candle.get("ts")
    if isinstance(ts, (int, float)):
        return float(ts)
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def window(candles: list[dict], label: str, days: int) -> list[dict]:
    rows = sorted((c for c in candles if to_float(c.get("close")) is not None), key=candle_ts)
    if not rows:
        return []
    if label in ("1D", "5D"):
        sessions = []
        for c in rows:
            day = datetime.fromtimestamp(candle_ts(c), IST).date()
            if not sessions or sessions[-1] != day:
                sessions.append(day)
        keep = set(sessions[-days:])
        return [c for c in rows if datetime.fromtimestamp(candle_ts(c), IST).date() in keep]
    if days:
        cutoff = candle_ts(rows[-1]) - days * 86400
        return [c for c in rows if candle_ts(c) >= cutoff]
    return rows


def x_labels(rows: list[dict], label: str, count: int = 5) -> list[tuple[float, str]]:
    if len(rows) < 2:
        return []
    out = []
    fmt = "%H:%M" if label == "1D" else "%d %b" if label in ("5D", "1M", "6M") else "%b %y"
    for i in range(count):
        idx = round(i * (len(rows) - 1) / (count - 1))
        moment = datetime.fromtimestamp(candle_ts(rows[idx]), IST)
        out.append((idx / (len(rows) - 1), moment.strftime(fmt)))
    return out


def section(title: str) -> Text:
    return Text(title, style=f"bold {GOLD}")


def kv_table(pairs: list[tuple[str, object]], columns: int = 1) -> Table:
    grid = Table.grid(expand=True, padding=(0, 1))
    for _ in range(columns):
        grid.add_column(no_wrap=True, style=MUTED)
        grid.add_column(justify="right", no_wrap=True)
    pairs = [(k, v) for k, v in pairs if v is not None and v != "-"]
    per = max(1, -(-len(pairs) // columns))
    for r in range(per):
        row = []
        for c in range(columns):
            i = c * per + r
            if i < len(pairs):
                label, value = pairs[i]
                row += [term_text(label) if isinstance(label, str) else label, value if isinstance(value, Text) else Text(str(value), style=PAPER)]
            else:
                row += ["", ""]
        grid.add_row(*row)
    return grid


def pct_text(value, digits: int = 2) -> Text | None:
    if to_float(value) is None:
        return None
    return Text(signed(value, digits, "%"), style=tone(value))


def plain(value, digits: int = 2, suffix: str = "") -> str | None:
    number = to_float(value)
    return None if number is None else f"{num(number, digits)}{suffix}"


def render_head(symbol: str, detail: dict, quote: dict | None, width: int) -> Group:
    profile = detail.get("profile") or {}
    q = quote or detail.get("quote") or {}
    name = detail.get("name") or profile.get("name") or display_symbol(symbol)
    top = Text()
    top.append(f"{name}", style=f"bold {WHITE}")
    top.append(f"  {display_symbol(symbol)}", style=f"bold {CYAN}")
    exchange = q.get("exchange") or ("NSE" if symbol.endswith(".NS") else "BSE" if symbol.endswith(".BO") else "")
    meta = " · ".join(x for x in (exchange, detail.get("index_industry") or profile.get("sector"), profile.get("industry")) if x)
    if meta:
        top.append(f"   {meta}", style=MUTED)
    price = Text()
    ltp = q.get("ltp")
    FLASH.see(f"des:{symbol}", ltp)
    price.append(f" {num(ltp)} ", style=FLASH.style(f"des:{symbol}", f"bold {WHITE}"))
    change = to_float(q.get("change_pct"))
    arrow = "▲" if (change or 0) > 0 else "▼" if (change or 0) < 0 else "■"
    price.append(f" {arrow} {signed(q.get('change'))} ({signed(q.get('change_pct'), 2, '%')})", style=f"bold {tone(change)}")
    for label, key in (("O", "open"), ("H", "high"), ("L", "low"), ("PC", "prev_close")):
        if q.get(key) is not None:
            price.append(f"   {label} ", style=MUTED)
            price.append(num(q.get(key)), style=PAPER)
    if q.get("volume"):
        price.append("   Vol ", style=MUTED)
        price.append(compact(q.get("volume")), style=PAPER)
    stamp = to_float(q.get("ts")) if not isinstance(q.get("ts"), str) else None
    if stamp:
        price.append(f"   {ist_clock(stamp)} IST", style=DIM)
    elif isinstance(q.get("ts"), str):
        price.append("   live", style=DIM)
    ranges = Text()
    span = max(12, min(30, (width - 70) // 2))
    if q.get("low") is not None and q.get("high") is not None:
        ranges.append("Day  ", style=MUTED)
        ranges.append(f"{num(q.get('low'))} ", style=MUTED)
        ranges.append_text(range_bar(q.get("low"), q.get("high"), ltp, span))
        ranges.append(f" {num(q.get('high'))}", style=MUTED)
    stats = detail.get("stats") or {}
    snap = detail.get("snapshot") or {}
    lo52 = snap.get("fifty_two_week_low") or stats.get("low_52w")
    hi52 = snap.get("fifty_two_week_high") or stats.get("high_52w")
    if lo52 and hi52:
        ranges.append("     52W  ", style=MUTED)
        ranges.append(f"{num(lo52)} ", style=MUTED)
        ranges.append_text(range_bar(lo52, hi52, ltp or stats.get("last_close"), span))
        ranges.append(f" {num(hi52)}", style=MUTED)
        where = pct_of_range(lo52, hi52, ltp)
        if where is not None:
            ranges.append(f"  {where:.0f}% of range", style=DIM)
    return Group(top, price, ranges)


def render_quote(detail: dict, quote: dict | None) -> Group:
    q = quote or detail.get("quote") or {}
    snap = detail.get("snapshot") or {}
    stats = detail.get("stats") or {}
    value = None
    if to_float(q.get("ltp")) and to_float(q.get("volume")):
        value = q["ltp"] * q["volume"]
    rel = snap.get("relative_volume")
    pairs = [("Open", plain(q.get("open"))), ("High", plain(q.get("high"))), ("Low", plain(q.get("low"))),
             ("Prev close", plain(q.get("prev_close"))), ("VWAP", plain(q.get("avg_price"))),
             ("Volume", compact(q.get("volume")) if q.get("volume") else None),
             ("Avg volume", compact(snap.get("average_volume")) if snap.get("average_volume") else None),
             ("Rel volume", Text(f"{rel:.2f}x", style=UP if rel >= 1.5 else PAPER) if to_float(rel) else None),
             ("Traded value", big_money(value) if value else None),
             ("Upper circuit", plain(q.get("upper_circuit"))), ("Lower circuit", plain(q.get("lower_circuit"))),
             ("Mkt cap", big_money(snap.get("market_cap") or (detail.get("profile") or {}).get("market_cap"))
              if snap.get("market_cap") or (detail.get("profile") or {}).get("market_cap") else None)]
    parts = [section("Quote"), kv_table(pairs)]
    depth = [d for d in (q.get("depth") or []) if (d.get("bid") or 0) > 0 or (d.get("ask") or 0) > 0]
    if depth or q.get("bid") or q.get("ask"):
        parts += [Text(""), section("Order book")]
        book = Table(box=None, expand=True, show_header=True, header_style=DIM, padding=(0, 1), pad_edge=False)
        for col in ("Qty", "Bid", "Ask", "Qty"):
            book.add_column(term_text(col, DIM, "order_book"), justify="right", no_wrap=True)
        rows = depth[:5] or [{"bid": q.get("bid"), "bid_qty": q.get("bid_size"), "ask": q.get("ask"), "ask_qty": q.get("ask_size")}]
        for d in rows:
            book.add_row(Text(compact(d.get("bid_qty")), style=MUTED), Text(num(d.get("bid")) if d.get("bid") else "-", style=UP),
                         Text(num(d.get("ask")) if d.get("ask") else "-", style=DOWN), Text(compact(d.get("ask_qty")), style=MUTED))
        parts.append(book)
        buy, sell = to_float(q.get("total_buy_qty")), to_float(q.get("total_sell_qty"))
        if buy and sell:
            share = buy / (buy + sell)
            span = 30
            line = Text()
            line.append("█" * round(share * span), style=UP)
            line.append("█" * (span - round(share * span)), style=DOWN)
            line.append(f"  {share * 100:.0f}% buy", style=MUTED)
            parts.append(line)
    returns = stats.get("return_pct") or {}
    if returns:
        parts += [Text(""), section("Returns")]
        keys = [("1D", q.get("change_pct")), ("1W", returns.get("1w")), ("1M", returns.get("1m")), ("3M", returns.get("3m")),
                ("6M", returns.get("6m")), ("1Y", returns.get("1y")), ("3Y", returns.get("3y")), ("5Y", returns.get("5y"))]
        grid = Table(box=None, expand=True, show_header=False, padding=(0, 0), pad_edge=False)
        for _ in range(4):
            grid.add_column(justify="right", no_wrap=True, ratio=1)
        for half in (keys[:4], keys[4:]):
            grid.add_row(*[term_text(label, DIM, "returns") for label, _ in half])
            grid.add_row(*[Text(signed(v, 1, "%") if to_float(v) is not None else "-", style=f"bold {tone(v)}") for _, v in half])
        parts.append(grid)
    risk = [("Volatility 1Y", plain(stats.get("annualised_volatility_pct_1y"), 1, "%")),
            ("Max drawdown 1Y", pct_text(stats.get("max_drawdown_pct_1y"), 1)),
            ("From 52W high", pct_text(stats.get("pct_below_52w_high"), 1)),
            ("Beta", plain(((detail.get("profile") or {}).get("risk") or {}).get("beta")))]
    if any(v for _, v in risk):
        parts += [Text(""), section("Risk"), kv_table(risk)]
    return Group(*parts)


def render_technicals(detail: dict, quote: dict | None, width: int, explain: bool = False) -> Group:
    tech = detail.get("technicals") or {}
    piv = detail.get("pivots") or {}
    ltp = to_float((quote or detail.get("quote") or {}).get("ltp"))
    parts = []
    if tech:
        head = Text()
        trend = tech.get("trend")
        if trend:
            head.append_text(term_text("Trend "))
            head.append(f"{trend}    ", style=f"bold {UP if trend == 'uptrend' else DOWN if trend == 'downtrend' else GOLD}")
        rsi = to_float(tech.get("rsi14"))
        if rsi is not None:
            head.append_text(term_text("RSI 14 "))
            cells = 15
            pos = round(rsi / 100 * (cells - 1))
            for i in range(cells):
                zone = DOWN if i < 5 else UP if i >= 10 else DIM
                head.append("●" if i == pos else "─", style=f"bold {WHITE}" if i == pos else zone)
            head.append(f" {rsi:.1f} {tech.get('rsi_label', '')}    ", style=f"bold {PAPER}")
        parts.append(head)
        pairs = []
        if tech.get("macd") is not None:
            pairs.append(("MACD", Text(f"{tech.get('macd_label', '')} {num(tech.get('macd'))}/{num(tech.get('macd_signal'))}",
                                       style=UP if tech.get("macd_label") == "bullish" else DOWN)))
        for key, label in (("sma20", "SMA 20"), ("sma50", "SMA 50"), ("sma200", "SMA 200"), ("ema12", "EMA 12"), ("ema26", "EMA 26")):
            if tech.get(key) is None:
                continue
            value = Text(num(tech[key]), style=PAPER)
            gap = tech.get(f"vs_{key}_pct")
            if gap is not None:
                value.append(f" {'▲' if gap >= 0 else '▼'}{abs(gap):.1f}%", style=tone(gap))
            pairs.append((label, value))
        if tech.get("atr14") is not None:
            pairs.append(("ATR 14", Text(f"{num(tech['atr14'])} ({num(tech.get('atr14_pct'))}%)", style=PAPER)))
        if tech.get("bb_lower") is not None:
            pairs.append(("BB band", Text(f"{num(tech['bb_lower'], 0)}-{num(tech['bb_upper'], 0)}", style=PAPER)))
        if pairs:
            parts.append(kv_table(pairs, 3 if width >= 90 else 2))
    if piv:
        levels = [("S3", piv.get("s3"), UP), ("S2", piv.get("s2"), UP), ("S1", piv.get("s1"), UP), ("Pivot", piv.get("pivot"), GOLD),
                  ("R1", piv.get("r1"), DOWN), ("R2", piv.get("r2"), DOWN), ("R3", piv.get("r3"), DOWN)]
        levels = [lv for lv in levels if lv[1] is not None]
        table = Table(box=None, expand=True, show_header=True, header_style=MUTED, padding=(0, 1), pad_edge=False)
        for label, _, color in levels:
            table.add_column(term_text(label, color, "pivots"), justify="right", no_wrap=True, ratio=1)
        table.add_row(*[Text(num(value, 0 if value >= 1000 else 2), style=PAPER) for _, value, _ in levels])
        parts.append(table)
        if ltp is not None:
            below = [lv for lv in levels if lv[1] <= ltp]
            above = [lv for lv in levels if lv[1] > ltp]
            where = Text()
            where.append(f"Price {num(ltp)} ", style=f"bold {WHITE}")
            if below and above:
                where.append(f"is between {below[-1][0]} and {above[0][0]}", style=MUTED)
            elif above:
                where.append(f"is under {above[0][0]}", style=DOWN)
            elif below:
                where.append(f"is above {below[-1][0]}", style=UP)
            parts.append(where)
        if explain:
            hint = pivot_reading(detail, quote)
            if hint is not None:
                parts.append(hint)
    return Group(*parts) if parts else Group(Text("Technicals load with the price history…", style=MUTED))


def render_plain(detail: dict, quote: dict | None) -> Group | None:
    lines = render_summary(detail, quote)
    if not lines:
        return None
    return Group(term_text("In plain English", f"bold {GOLD}", "explain_mode"), *lines, Text(""))


def render_company(detail: dict, width: int, quote: dict | None = None) -> Group:
    profile = detail.get("profile") or {}
    snap = detail.get("snapshot") or {}
    parts = []
    plain_block = render_plain(detail, quote)
    if plain_block is not None:
        parts.append(plain_block)
    val, prof, growth = profile.get("valuation") or {}, profile.get("profitability") or {}, profile.get("growth") or {}
    bal, share, risk = profile.get("balance_sheet") or {}, profile.get("per_share") or {}, profile.get("risk") or {}
    valuation = [("P/E", plain(val.get("trailing_pe") or snap.get("trailing_pe"), 1)), ("Fwd P/E", plain(val.get("forward_pe") or snap.get("forward_pe"), 1)),
                 ("P/B", plain(val.get("price_to_book") or snap.get("price_to_book"))), ("EV/EBITDA", plain(val.get("ev_to_ebitda"), 1)),
                 ("PEG", plain(val.get("peg"))), ("P/S", plain(val.get("price_to_sales"))),
                 ("EPS (TTM)", plain(share.get("eps_ttm") or snap.get("eps_ttm"))), ("Book value", plain(share.get("book_value"))),
                 ("Div yield", plain(share.get("dividend_yield_pct") or snap.get("dividend_yield_pct"), 2, "%")),
                 ("Payout", plain(share.get("payout_ratio_pct"), 1, "%"))]
    if any(v for _, v in valuation):
        parts += [section("Valuation"), kv_table(valuation, 2)]
    quality = [("ROE", pct_text(prof.get("roe_pct"), 1)), ("ROA", pct_text(prof.get("roa_pct"), 1)),
               ("Op margin", pct_text(prof.get("operating_margin_pct"), 1)), ("Net margin", pct_text(prof.get("profit_margin_pct"), 1)),
               ("Rev growth", pct_text(growth.get("revenue_growth_pct"), 1)), ("EPS growth", pct_text(growth.get("earnings_growth_pct"), 1)),
               ("Debt/Equity", plain(bal.get("debt_to_equity"))), ("Current ratio", plain(bal.get("current_ratio"))),
               ("Cash", big_money(bal.get("total_cash")) if bal.get("total_cash") else None),
               ("Debt", big_money(bal.get("total_debt")) if bal.get("total_debt") else None),
               ("Free cash flow", big_money(bal.get("free_cash_flow")) if bal.get("free_cash_flow") else None),
               ("Institutions", plain(risk.get("held_by_institutions_pct"), 1, "%")), ("Insiders", plain(risk.get("held_by_insiders_pct"), 1, "%"))]
    if any(v for _, v in quality):
        parts += [Text(""), section("Financials"), kv_table(quality, 2)]
    analysts = profile.get("analysts") or {}
    if analysts.get("target_mean"):
        ltp = to_float((detail.get("quote") or {}).get("ltp"))
        parts += [Text(""), section("Analysts")]
        line = Text()
        rec = str(analysts.get("recommendation") or "").replace("_", " ")
        if rec:
            line.append(f"{rec.title()}  ", style=f"bold {UP if 'buy' in rec else DOWN if 'sell' in rec else GOLD}")
        if analysts.get("analyst_count"):
            line.append(f"{analysts['analyst_count']:.0f} analysts   ", style=MUTED)
        line.append_text(term_text("Target ", key="analyst_target"))
        line.append(num(analysts["target_mean"]), style=f"bold {PAPER}")
        if ltp:
            line.append(f" ({signed((analysts['target_mean'] / ltp - 1) * 100, 1, '%')})", style=tone(analysts["target_mean"] - ltp))
        parts.append(line)
        if analysts.get("target_low") and analysts.get("target_high"):
            rng = Text()
            rng.append(f"{num(analysts['target_low'])} ", style=MUTED)
            rng.append_text(range_bar(analysts["target_low"], analysts["target_high"], ltp, 22, "◆"))
            rng.append(f" {num(analysts['target_high'])}", style=MUTED)
            parts.append(rng)
    events = profile.get("events") or {}
    actions = detail.get("actions") or {}
    event_pairs = [("Next results", ", ".join(events.get("next_results") or []) or None), ("Ex-dividend", events.get("ex_dividend"))]
    divs = actions.get("dividends") or []
    if divs:
        event_pairs.append(("Last dividends", "  ".join(f"₹{d['amount']:g} {d['date'][2:]}" for d in divs[:3])))
    for split in (actions.get("splits_and_bonus") or [])[:2]:
        event_pairs.append(("Split / bonus", f"{split.get('ratio')} on {split.get('date')}"))
    if any(v for _, v in event_pairs):
        parts += [Text(""), section("Events"), kv_table(event_pairs)]
    peers = detail.get("peers") or []
    if peers:
        parts += [Text(""), term_text(f"Peers · {detail.get('index_industry') or profile.get('industry') or ''}", f"bold {GOLD}", "peers")]
        table = Table(box=None, expand=True, show_header=True, header_style=DIM, padding=(0, 1), pad_edge=False)
        table.add_column("Stock", no_wrap=True, ratio=1)
        table.add_column("Last", justify="right", no_wrap=True)
        table.add_column("Chg", justify="right", no_wrap=True)
        table.add_column(term_text("P/E", DIM), justify="right", no_wrap=True)
        table.add_column(term_text("1Y", DIM), justify="right", no_wrap=True)
        from .board import clickable
        for p in peers[:7]:
            table.add_row(Text(display_symbol(p.get("symbol")), style=clickable(p.get("symbol"), CYAN)), num(p.get("ltp")),
                          Text(signed(p.get("change_pct"), 2, "%"), style=tone(p.get("change_pct"))),
                          Text(num(p.get("pe"), 1), style=MUTED), Text(signed(p.get("return_1y_pct"), 0, "%"), style=tone(p.get("return_1y_pct"))))
        parts.append(table)
    news = detail.get("news") or []
    if news:
        parts += [Text(""), section("News")]
        for item in news[:6]:
            line = Text()
            title = str(item.get("title") or "")
            room = max(20, width - 2)
            line.append("▪ ", style=GOLD)
            line.append(title[:room] + ("…" if len(title) > room else ""), style=PAPER)
            if item.get("source"):
                line.append(f"  {item['source']}", style=DIM)
            parts.append(line)
    about = profile.get("about")
    if about:
        parts += [Text(""), section("About"), Text(about[:600] + ("…" if len(about) > 600 else ""), style=MUTED)]
        extra = [x for x in (f"{profile.get('employees'):,} employees" if profile.get("employees") else None, profile.get("website")) if x]
        if extra:
            parts.append(Text("  ".join(extra), style=DIM))
    if not parts:
        parts.append(Text("Company data loads in a few seconds…", style=MUTED))
    missing = detail.get("errors") or {}
    if missing:
        parts += [Text(""), Text("Not available right now: " + ", ".join(missing), style=DIM)]
    return Group(*parts)


class StockView(Vertical, can_focus=True):
    BINDINGS = [Binding(key, f"range('{label}')", label, show=False) for key, label, _, _ in RANGES] + [
        Binding("w", "act('watch')", "Watch"), Binding("a", "act('ask')", "Ask AI"), Binding("c", "act('chart')", "Chart"),
        Binding("r", "act('refresh')", "Refresh"), Binding("comma", "act('prev')", "Prev stock", show=False),
        Binding("full_stop", "act('next')", "Next stock", show=False), Binding("v", "act('compare')", "Vs peers", show=False)]

    class Action(Message):
        def __init__(self, action: str, symbol: str, extra: str | None = None) -> None:
            self.action = action
            self.symbol = symbol
            self.extra = extra
            super().__init__()

    def __init__(self, **kwargs):
        super().__init__(id="stock-view", **kwargs)
        self.symbol = ""
        self.detail: dict = {}
        self.quote: dict | None = None
        self.candles: list[dict] = []
        self.range_label = "1D"
        self.loaded_at = 0.0
        self.explain = False

    def set_explain(self, on: bool) -> None:
        self.explain = on
        if self.symbol:
            self.render_all()

    def compose(self):
        yield Static("", id="stock-head")
        with Horizontal(id="stock-body"):
            with VerticalScroll(id="stock-left") as left:
                left.border_title = "QUOTE"
                yield Static("", id="stock-quote")
            with Vertical(id="stock-center") as center:
                center.border_title = "CHART"
                yield Static("", id="stock-ranges")
                yield Static("", id="stock-chart")
                yield Static("", id="stock-tech")
            with VerticalScroll(id="stock-right") as right:
                right.border_title = "COMPANY"
                yield Static("", id="stock-company")

    def on_mount(self) -> None:
        self.set_interval(0.3, self._flash)
        self._render_ranges()

    _flashing = False

    def _flash(self) -> None:
        active = FLASH.active()
        if self.symbol and (active or self._flashing):
            self._render_head()
        self._flashing = active

    def interval(self) -> str:
        return next(i for _, label, i, _ in RANGES if label == self.range_label)

    def open(self, symbol: str) -> None:
        if symbol != self.symbol:
            self.detail, self.quote, self.candles = {}, None, []
        self.symbol = symbol
        self.query_one("#stock-head", Static).update(Text(f"Loading {display_symbol(symbol)}…", style=MUTED))
        self.render_all()

    def set_detail(self, symbol: str, detail: dict) -> None:
        if symbol != self.symbol:
            return
        self.detail = detail or {}
        if detail.get("quote") and not self.quote:
            self.quote = detail["quote"]
        self.loaded_at = time.time()
        self.render_all()

    def set_quote(self, symbol: str, quote: dict) -> None:
        if symbol != self.symbol or not quote:
            return
        self.quote = {**(self.quote or {}), **{k: v for k, v in quote.items() if v is not None}}
        self._render_head()
        self.query_one("#stock-quote", Static).update(render_quote(self.detail, self.quote))
        now = time.time()
        if self.has_class("narrow"):
            self.query_one("#stock-company", Static).update(Group(render_quote(self.detail, self.quote), Text(""),
                                                                  render_company(self.detail, self._width("#stock-company"), self.quote)))
        elif self.detail and now - getattr(self, "_company_at", 0.0) >= 5:
            self._company_at = now
            self.query_one("#stock-company", Static).update(render_company(self.detail, self._width("#stock-company"), self.quote))

    def set_candles(self, symbol: str, label: str, candles: list[dict]) -> None:
        if symbol != self.symbol or label != self.range_label:
            return
        self.candles = candles or []
        self._render_chart()

    def _width(self, selector: str) -> int:
        try:
            return max(20, self.query_one(selector).content_region.width)
        except Exception:
            return 60

    def _render_head(self) -> None:
        if self.symbol:
            self.query_one("#stock-head", Static).update(render_head(self.symbol, self.detail, self.quote, self.size.width))

    def _render_ranges(self) -> None:
        text = Text()
        for key, label, _, _ in RANGES:
            active = label == self.range_label
            text.append(f" {key} ", style=DIM)
            text.append(f"{label} ", style=f"bold #000000 on {GOLD}" if active else MUTED)
            text.append(" ")
        self.query_one("#stock-ranges", Static).update(text)

    def _render_chart(self) -> None:
        widget = self.query_one("#stock-chart", Static)
        days = next(d for _, label, _, d in RANGES if label == self.range_label)
        rows = window(self.candles, self.range_label, days)
        width = self._width("#stock-chart")
        height = max(4, widget.size.height - 3)
        if not rows:
            widget.update(Text("Loading the chart…" if not self.candles else "No trades in this range yet", style=MUTED))
            return
        closes = [float(c["close"]) for c in rows]
        q = self.quote or self.detail.get("quote") or {}
        ref = to_float(q.get("prev_close")) if self.range_label == "1D" else closes[0]
        lines = line_chart(closes, width, height, ref=ref, xlabels=x_labels(rows, self.range_label))
        vols = [float(c.get("volume") or 0) for c in rows]
        ups = [True] + [closes[i] >= closes[i - 1] for i in range(1, len(closes))]
        change = (closes[-1] / ref - 1) * 100 if ref else None
        caption = Text(no_wrap=True, overflow="ellipsis")
        caption.append(f"{self.range_label} ", style=f"bold {GOLD}")
        caption.append(f"{signed(change, 2, '%')}  ", style=tone(change))
        caption.append(f"H {num(max(c.get('high') or c['close'] for c in rows))}  L {num(min(c.get('low') or c['close'] for c in rows))}",
                       style=MUTED)
        if self.range_label == "1D" and ref:
            caption.append(f"  ┄ PC {num(ref)}", style=DIM)
        widget.update(Group(caption, *lines, volume_bars(vols, ups, width)))

    def render_all(self) -> None:
        self._render_head()
        self.query_one("#stock-quote", Static).update(render_quote(self.detail, self.quote))
        self.query_one("#stock-tech", Static).update(render_technicals(self.detail, self.quote, self._width("#stock-tech"), self.explain))
        company = render_company(self.detail, self._width("#stock-company"), self.quote)
        if self.has_class("narrow"):
            company = Group(render_quote(self.detail, self.quote), Text(""), company)
        self.query_one("#stock-company", Static).update(company)
        self._render_ranges()
        self._render_chart()

    def on_resize(self) -> None:
        if self.symbol:
            self.render_all()

    def action_range(self, label: str) -> None:
        self.range_label = label
        self.candles = []
        self._render_ranges()
        self._render_chart()
        self.post_message(self.Action("range", self.symbol, label))

    def action_act(self, action: str) -> None:
        if self.symbol:
            self.post_message(self.Action(action, self.symbol))
