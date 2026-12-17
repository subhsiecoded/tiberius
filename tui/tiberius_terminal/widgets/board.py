import time

from rich.console import Group
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Static

from ..explain import board_readings, term_text
from ..fmt import (CYAN, DIM, DOWN, FLASH, GOLD, MUTED, PAPER, UP, WHITE, ago, bar, compact, display_symbol, heat, ist_clock,
                   num, range_bar, signed, to_float, tone)


def clickable(symbol: str | None, style: str = PAPER) -> Style:
    base = Style.parse(style)
    if not symbol:
        return base
    return base + Style(meta={"symbol": symbol})


def _pct(value, digits: int = 2) -> Text:
    return Text(signed(value, digits, "%"), style=tone(value))


def render_indices(board: dict, state: dict | None, width: int) -> Table:
    rows = board.get("headline") or (state or {}).get("indices") or []
    wide = width >= 96
    table = Table(box=None, expand=True, show_header=True, header_style=MUTED, padding=(0, 1), pad_edge=False)
    table.add_column(term_text("Index"), no_wrap=True, min_width=12)
    table.add_column(term_text("Last"), justify="right", no_wrap=True)
    table.add_column(term_text("Chg"), justify="right", no_wrap=True)
    table.add_column(term_text("%Chg"), justify="right", no_wrap=True)
    if wide:
        table.add_column(term_text("Low"), justify="right", no_wrap=True, style=MUTED)
        span = max(10, min(30, width - 78))
        table.add_column(term_text("Day range"), no_wrap=True, width=span)
        table.add_column(term_text("High"), justify="right", no_wrap=True, style=MUTED)
    now = time.time()
    for row in rows:
        symbol = row.get("symbol") or row.get("label")
        FLASH.see(f"ix:{symbol}", row.get("ltp"), now)
        name = Text(str(row.get("label") or display_symbol(symbol)), style=clickable(row.get("symbol"), f"bold {PAPER}"))
        if row.get("live"):
            name.append(" ●", style=UP)
        cells = [name, Text(num(row.get("ltp")), style=FLASH.style(f"ix:{symbol}", f"bold {WHITE}", now)),
                 Text(signed(row.get("change")), style=tone(row.get("change_pct"))), _pct(row.get("change_pct"))]
        if wide:
            cells += [num(row.get("low")), range_bar(row.get("low"), row.get("high"), row.get("ltp"), span), num(row.get("high"))]
        table.add_row(*cells)
    return table


def _kv(table: Table, label: str, value, style: str = PAPER) -> None:
    table.add_row(Text(label, style=MUTED), value if isinstance(value, Text) else Text(str(value), style=style))


def render_pulse(board: dict, state: dict | None) -> Group:
    state = state or {}
    parts = []
    regime = state.get("regime") or {}
    if regime.get("score") is not None:
        text, color = bar(regime["score"], 18)
        line = Text()
        line.append_text(term_text("Regime "))
        line.append(f"{regime['score']:+.0f} ", style=f"bold {color}")
        line.append(text, style=color)
        line.append(f" {regime.get('label', '')}", style=f"bold {color}")
        parts.append(line)
    b = state.get("breadth") or (board.get("breadth") or {}).get("market") or {}
    grid = Table.grid(padding=(0, 1), expand=True)
    grid.add_column(no_wrap=True, width=9)
    grid.add_column(justify="right", no_wrap=True, ratio=1)
    grid.add_column(no_wrap=True, width=9)
    grid.add_column(justify="right", no_wrap=True, ratio=1)
    cells = []
    if b.get("total"):
        adv = Text()
        adv.append(f"{b.get('advancers', 0):,}", style=UP)
        adv.append(" / ", style=DIM)
        adv.append(f"{b.get('decliners', 0):,}", style=DOWN)
        ratio = to_float(b.get("ad_ratio")) or (b.get("advancers", 0) / b["decliners"] if b.get("decliners") else None)
        cells += [("Adv/Dec", adv), ("A/D", Text(num(ratio), style=tone((ratio or 1) - 1)))]
    if b.get("new_52w_highs") is not None:
        hl = Text()
        hl.append(f"{b['new_52w_highs']}", style=UP)
        hl.append(" / ", style=DIM)
        hl.append(f"{b.get('new_52w_lows', 0)}", style=DOWN)
        cells.append(("52W H/L", hl))
    if b.get("up_3pct") is not None:
        big = Text()
        big.append(f"{b['up_3pct']}", style=UP)
        big.append(" / ", style=DIM)
        big.append(f"{b.get('down_3pct', 0)}", style=DOWN)
        cells.append(("±3%", big))
    for key, label in (("pct_above_50dma", ">50 DMA"), ("pct_above_200dma", ">200 DMA")):
        if b.get(key) is not None:
            cells.append((label, Text(f"{b[key]:.0f}%", style=tone(b[key] - 50))))
    if b.get("median_change_pct") is not None:
        cells.append(("Median", _pct(b["median_change_pct"])))
    if b.get("turnover_cr"):
        cells.append(("Turnover", Text(f"₹{b['turnover_cr']:,} cr", style=PAPER)))
    deriv = (state.get("derivatives") or {}).get("nifty") or {}
    if deriv.get("pcr_oi") is not None:
        cells.append(("PCR", Text(num(deriv["pcr_oi"]), style=tone(deriv["pcr_oi"] - 1))))
    if deriv.get("max_pain"):
        cells.append(("Max pain", Text(num(deriv["max_pain"], 0), style=PAPER)))
    if deriv.get("atm_iv_pct"):
        cells.append(("ATM IV", Text(f"{deriv['atm_iv_pct']:.1f}%", style=PAPER)))
    rng = deriv.get("expected_range_1sd")
    if rng and len(rng) == 2:
        cells.append(("1σ range", Text(f"{num(rng[0], 0)}-{num(rng[1], 0)}", style=PAPER)))
    calls, puts = deriv.get("resistance_call_oi") or [], deriv.get("support_put_oi") or []
    if calls and puts:
        walls = Text()
        walls.append(f"{to_float(puts[0].get('strike')) or 0:.0f}", style=UP)
        walls.append("/", style=DIM)
        walls.append(f"{to_float(calls[0].get('strike')) or 0:.0f}", style=DOWN)
        cells.append(("Walls", walls))
    flows = state.get("flows") or {}
    for key, label in (("fii", "FII"), ("dii", "DII")):
        net = (flows.get(key) or {}).get("net_cr")
        if net is not None:
            cells.append((label, Text(f"{signed(net, 0)} cr", style=tone(net))))
    for i in range(0, len(cells), 2):
        pair = cells[i:i + 2]
        row = []
        for label, value in pair:
            row += [term_text(label), value]
        while len(row) < 4:
            row.append(Text(""))
        grid.add_row(*row)
    parts.append(grid)
    segments = state.get("segments") or []
    if segments:
        line = Text()
        for seg in segments:
            line.append_text(term_text(f"{str(seg.get('segment', '')).title()} ", key="cap_segments"))
            line.append(f"{signed(seg.get('median_change_pct'), 2, '%')}  ", style=tone(seg.get("median_change_pct")))
        parts.append(line)
    if len(parts) == 1 and not cells:
        parts.append(Text("Reading the whole market…", style=MUTED))
    return Group(*parts)


def render_sectors(board: dict, state: dict | None, width: int) -> Group:
    rows = board.get("sectors") or []
    span = max(6, min(14, width - 26))
    top = max([abs(to_float(r.get("change_pct")) or 0) for r in rows] + [0.5])
    table = Table(box=None, expand=True, show_header=False, padding=(0, 1), pad_edge=False)
    table.add_column(no_wrap=True, ratio=1)
    table.add_column(justify="right", no_wrap=True)
    table.add_column(no_wrap=True, width=span)
    for row in rows:
        change = to_float(row.get("change_pct")) or 0
        cells = round(abs(change) / top * span)
        bar_text = Text("█" * cells, style=UP if change >= 0 else DOWN)
        table.add_row(Text(str(row.get("label", "")).replace("Nifty ", ""), style=clickable(row.get("symbol"))), _pct(change), bar_text)
    parts = [table]
    industries = [i for i in (state or {}).get("industries") or [] if i.get("median_change_pct") is not None]
    if industries:
        ranked = sorted(industries, key=lambda i: i["median_change_pct"], reverse=True)
        parts.append(Text(""))
        parts.append(term_text("Nifty 500 industries", f"bold {GOLD}", key="rotation"))
        picks = ranked[:4] + ([None] if len(ranked) > 8 else []) + ranked[-4:] if len(ranked) > 8 else ranked
        for item in picks:
            if item is None:
                parts.append(Text("  ···", style=DIM))
                continue
            line = Text()
            line.append(f"{str(item.get('industry', ''))[:width - 10]:<{max(8, width - 10)}}", style=PAPER)
            line.append(f"{signed(item['median_change_pct'], 2, '%'):>8}", style=tone(item["median_change_pct"]))
            parts.append(line)
    return Group(*parts)


def render_heatmap(board: dict, width: int) -> Group:
    parts = []
    tile_width = 15
    per_line = max(1, (width + 1) // (tile_width + 1))
    for group in board.get("heatmap") or []:
        header = Text()
        header.append(f"{group.get('industry', '')}", style=f"bold {GOLD}")
        header.append(f"  {signed(group.get('avg_change_pct'), 2, '%')}", style=tone(group.get("avg_change_pct")))
        parts.append(header)
        tiles = group.get("tiles") or []
        for start in range(0, len(tiles), per_line):
            line = Text()
            for tile in tiles[start:start + per_line]:
                symbol = tile.get("symbol")
                name = display_symbol(symbol)[:8]
                label = f" {name:<8}{signed(tile.get('change_pct'), 1, '%'):>6}"[:tile_width].ljust(tile_width)
                line.append(label, style=clickable(symbol, f"{WHITE} on {heat(tile.get('change_pct'))}"))
                line.append(" ")
            parts.append(line)
    if not parts:
        parts.append(Text("Waiting for the first prices…", style=MUTED))
    return Group(*parts)


def render_movers(board: dict, state: dict | None) -> Group:
    parts = []
    movers = board.get("movers") or {}
    now = time.time()
    leaders = (state or {}).get("leaders") or {}
    blocks = [("gainers", "Nifty 50 gainers", movers.get("gainers")), ("losers", "Nifty 50 losers", movers.get("losers")),
              ("active", "Most traded", movers.get("active")),
              ("gainers", "NSE gainers", leaders.get("gainers")), ("losers", "NSE losers", leaders.get("losers"))]
    for key, label, rows in blocks:
        rows = [r for r in rows or [] if r.get("symbol")][:5]
        if not rows:
            continue
        parts.append(Text(label, style=f"bold {GOLD}"))
        for row in rows:
            symbol = row["symbol"]
            FLASH.see(f"mv:{symbol}", row.get("ltp"), now)
            line = Text()
            line.append(f"{display_symbol(symbol):<12}", style=clickable(symbol, CYAN))
            line.append(f"{num(row.get('ltp')):>10}", style=FLASH.style(f"mv:{symbol}", PAPER, now))
            if key == "active" and row.get("turnover"):
                line.append(f"  ₹{compact(row.get('turnover')):>9}", style=MUTED)
            else:
                line.append(f"  {signed(row.get('change_pct'), 2, '%'):>9}", style=tone(row.get("change_pct")))
            parts.append(line)
        parts.append(Text(""))
    return Group(*parts) if parts else Group(Text("Waiting for movers…", style=MUTED))


GROUPS = [("us", "Americas"), ("asia", "Asia"), ("europe", "Europe"), ("fx", "FX & rates"), ("rates", None), ("commodity", "Commodities"),
          ("crypto", None)]


def render_world(board: dict, state: dict | None, width: int) -> Table:
    rows = (state or {}).get("global") or board.get("global") or []
    order = {g: i for i, (g, _) in enumerate(GROUPS)}
    rows = sorted(rows, key=lambda r: order.get(r.get("group"), 99))
    columns = 3 if width >= 120 else 2 if width >= 70 else 1
    grid = Table.grid(expand=True, padding=(0, 2))
    for _ in range(columns):
        grid.add_column(ratio=1, no_wrap=True)
    cells = []
    for row in rows:
        symbol = row.get("symbol")
        FLASH.see(f"gl:{symbol}", row.get("ltp"))
        cell = Text()
        cell.append(f"{str(row.get('label', ''))[:15]:<15}", style=PAPER)
        cell.append(f"{num(row.get('ltp')):>11}", style=FLASH.style(f"gl:{symbol}", MUTED))
        cell.append(f" {signed(row.get('change_pct'), 2, '%'):>7}", style=tone(row.get("change_pct")))
        cells.append(cell)
    per_col = max(1, -(-len(cells) // columns))
    for r in range(per_col):
        grid.add_row(*[cells[c * per_col + r] if c * per_col + r < len(cells) else Text("") for c in range(columns)])
    return grid


def render_news(state: dict | None, width: int) -> Group:
    items = (state or {}).get("news") or []
    if not items:
        return Group(Text("Headlines load with the market read…", style=MUTED))
    parts = []
    for item in items[:8]:
        line = Text()
        title = str(item.get("title") or "").strip()
        source = str(item.get("source") or "")
        room = max(20, width - len(source) - 4)
        line.append("▪ ", style=GOLD)
        line.append(title[:room - 1] + ("…" if len(title) > room else ""), style=PAPER)
        if source:
            line.append(f"  {source}", style=DIM)
        parts.append(line)
    return Group(*parts)


class Panel(VerticalScroll):
    def __init__(self, title: str, body_id: str, **kwargs):
        super().__init__(**kwargs)
        self.border_title = title
        self.body_id = body_id

    def compose(self):
        yield Static("", id=self.body_id)


PANELS = {"indices": "#board-indices-body", "pulse": "#board-pulse-body", "sectors": "#board-sectors-body", "heatmap": "#board-heatmap-body",
          "movers": "#board-movers-body", "world": "#board-world-body", "news": "#board-news-body"}


class BoardView(Vertical):
    def __init__(self, explain: bool = False, **kwargs):
        super().__init__(id="board-view", **kwargs)
        self.board: dict = {}
        self.state: dict | None = None
        self.explain = explain
        self._readings: dict = {}

    def _put(self, panel: str, renderable) -> None:
        reading = self._readings.get(panel) if self.explain else None
        self.query_one(PANELS[panel], Static).update(Group(reading, renderable) if reading is not None else renderable)

    def _reread(self) -> None:
        self._readings = board_readings(self.board, self.state) if self.explain else {}

    def set_explain(self, on: bool) -> None:
        self.explain = on
        if self.board or self.state:
            self._reread()
            if self.board:
                self.set_board(self.board)
            if self.state:
                self.set_state(self.state)

    def compose(self):
        with Horizontal(id="board-top"):
            yield Panel("INDICES", "board-indices-body", id="board-indices")
            yield Panel("MARKET PULSE", "board-pulse-body", id="board-pulse")
        with Horizontal(id="board-main"):
            yield Panel("SECTORS", "board-sectors-body", id="board-sectors")
            yield Panel("NIFTY 50 HEATMAP", "board-heatmap-body", id="board-heatmap")
            yield Panel("MOVERS", "board-movers-body", id="board-movers")
        with Horizontal(id="board-bottom"):
            yield Panel("WORLD", "board-world-body", id="board-world")
            yield Panel("NEWS", "board-news-body", id="board-news")

    def on_mount(self) -> None:
        self.query_one("#board-indices-body", Static).update(Text("Loading the market board…", style=MUTED))
        self.set_interval(0.3, self._flash_tick)

    _flashing = False

    def _flash_tick(self) -> None:
        active = FLASH.active()
        if self.board and (active or self._flashing):
            self.render_fast()
        self._flashing = active

    def _inner(self, selector: str) -> int:
        try:
            return max(20, self.query_one(selector).content_region.width - 1)
        except Exception:
            return 60

    def set_board(self, board: dict) -> None:
        if not isinstance(board, dict) or not board:
            return
        self.board = board
        self._reread()
        self.render_fast()
        self._put("heatmap", render_heatmap(board, self._inner("#board-heatmap")))
        self._put("sectors", render_sectors(board, self.state, self._inner("#board-sectors")))
        stamp = board.get("as_of") or board.get("served_at")
        self.query_one("#board-indices").border_subtitle = f"prices {ago(stamp)}" if stamp else ""
        self.query_one("#board-heatmap").border_subtitle = self._breadth_label(board)
        if not self.state:
            self._put("pulse", render_pulse(board, None))
            self._put("world", render_world(board, None, self._inner("#board-world")))

    def render_fast(self) -> None:
        board = self.board
        self._put("indices", render_indices(board, self.state, self._inner("#board-indices")))
        self._put("movers", render_movers(board, self.state))

    @staticmethod
    def _breadth_label(board: dict) -> str:
        b = (board.get("breadth") or {}).get("nifty50") or {}
        if not b.get("total"):
            return ""
        return f"{b.get('advancers', 0)} up  {b.get('decliners', 0)} down"

    def set_state(self, state: dict | None) -> None:
        if not isinstance(state, dict) or not state:
            return
        self.state = state
        board = self.board
        self._reread()
        self._put("pulse", render_pulse(board, state))
        self.query_one("#board-pulse").border_subtitle = f"read {ist_clock(state.get('as_of'), seconds=False)}" if state.get("as_of") else ""
        self._put("world", render_world(board, state, self._inner("#board-world")))
        self._put("news", render_news(state, self._inner("#board-news")))
        self._put("sectors", render_sectors(board, state, self._inner("#board-sectors")))
        if board:
            self.render_fast()

    def on_resize(self) -> None:
        if self.board:
            self.set_board(self.board)
        if self.state:
            self.set_state(self.state)

    def show_error(self, message: str) -> None:
        if not self.board:
            self.query_one("#board-indices-body", Static).update(Text(message, style=GOLD))
