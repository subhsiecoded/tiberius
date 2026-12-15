from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Static

from ..fmt import DIM, DOWN, GOLD, MUTED, PAPER, UP, ago, compact, display_symbol, num, signed, tone


def _heat(change: float) -> str:
    c = max(-3.0, min(3.0, float(change or 0)))
    if c >= 0:
        k = c / 3
        r, g, b = int(0x22 + (0x3f - 0x22) * k), int(0x1f + (0x7d - 0x1f) * k), int(0x18 + (0x57 - 0x18) * k)
    else:
        k = -c / 3
        r, g, b = int(0x22 + (0xb4 - 0x22) * k), int(0x1f + (0x47 - 0x1f) * k), int(0x18 + (0x2f - 0x18) * k)
    return f"#{r:02x}{g:02x}{b:02x}"


def render_indices(board: dict, market_open: bool) -> Table:
    rows = board.get("headline") or []
    grid = Table.grid(expand=True, padding=(0, 2))
    count = max(1, min(6, len(rows)))
    for _ in range(count):
        grid.add_column(ratio=1)
    cells = []
    for row in rows[:6]:
        cell = Text()
        cell.append(f"{row.get('label', '')}", style=MUTED)
        if row.get("live") and market_open:
            cell.append("  live", style=UP)
        cell.append("\n")
        cell.append(num(row.get("ltp")), style=f"bold {PAPER}")
        cell.append("\n")
        cell.append(f"{signed(row.get('change'))}  {signed(row.get('change_pct'), 2, '%')}", style=tone(row.get("change_pct")))
        cells.append(cell)
    if cells:
        grid.add_row(*cells)
    return grid


def render_breadth(board: dict, width: int = 80) -> Text:
    breadth = board.get("breadth") or {}
    text = Text()
    for key, label in (("market", "NSE"), ("nifty50", "Nifty 50")):
        b = breadth.get(key) or {}
        total = b.get("total") or 0
        if not total:
            continue
        adv, dec = b.get("advancers", 0), b.get("decliners", 0)
        span = max(10, min(30, width // 4))
        up_cells = round(span * adv / total)
        text.append(f"{label} ", style=MUTED)
        text.append("█" * up_cells, style=UP)
        text.append("█" * (span - up_cells), style=DOWN)
        text.append(f" {adv:,} up · {dec:,} down   ", style=PAPER)
    status = board.get("market_status") or {}
    stamp = board.get("as_of") or board.get("served_at")
    text.append(f"{status.get('label', '')}", style=UP if status.get("open") else MUTED)
    if stamp:
        text.append(f" · prices {ago(stamp)}", style=MUTED)
    return text


def render_sectors(board: dict) -> Group:
    table = Table(box=None, expand=True, show_header=True, header_style=MUTED, padding=(0, 1))
    table.add_column("Sector", style=PAPER, no_wrap=True, ratio=1)
    table.add_column("Last", justify="right", style=PAPER, no_wrap=True)
    table.add_column("Chg", justify="right", no_wrap=True)
    for row in board.get("sectors") or []:
        table.add_row(str(row.get("label", "")).replace("Nifty ", ""), num(row.get("ltp"), 0), Text(signed(row.get("change_pct"), 2, "%"), style=tone(row.get("change_pct"))))
    return Group(Text("Sectors", style=f"bold {PAPER}"), table)


def render_heatmap(board: dict, width: int) -> Group:
    parts = [Text("Nifty 50 by industry", style=f"bold {PAPER}")]
    tile_width = 15
    per_line = max(1, (width - 1) // (tile_width + 1))
    for group in board.get("heatmap") or []:
        header = Text()
        header.append(f"{group.get('industry', '')}", style=MUTED)
        header.append(f"  {signed(group.get('avg_change_pct'), 2, '%')}", style=tone(group.get("avg_change_pct")))
        parts.append(header)
        tiles = group.get("tiles") or []
        for start in range(0, len(tiles), per_line):
            line = Text()
            for tile in tiles[start:start + per_line]:
                name = display_symbol(tile.get("symbol"))[:8]
                label = f"{name:<8}{signed(tile.get('change_pct'), 1, '%'):>6} "
                line.append(label[:tile_width].ljust(tile_width), style=f"{PAPER} on {_heat(tile.get('change_pct') or 0)}")
                line.append(" ")
            parts.append(line)
    if len(parts) == 1:
        parts.append(Text("Waiting for the first prices…", style=MUTED))
    return Group(*parts)


def render_side(board: dict) -> Group:
    parts = []
    movers = board.get("movers") or {}
    for key, label in (("gainers", "Top gainers"), ("losers", "Top losers"), ("active", "Most traded")):
        rows = movers.get(key) or []
        if not rows:
            continue
        parts.append(Text(label, style=f"bold {PAPER}"))
        for row in rows[:5]:
            line = Text()
            line.append(f"{display_symbol(row.get('symbol')):<12}", style=PAPER)
            line.append(f"{num(row.get('ltp')):>10}", style=MUTED)
            if key == "active":
                line.append(f"  ₹{compact(row.get('turnover'))}", style=MUTED)
            else:
                line.append(f"  {signed(row.get('change_pct'), 2, '%')}", style=tone(row.get("change_pct")))
            parts.append(line)
        parts.append(Text(""))
    rows = board.get("global") or []
    if rows:
        parts.append(Text("Global", style=f"bold {PAPER}"))
        for row in rows:
            line = Text()
            line.append(f"{str(row.get('label', '')):<14}", style=PAPER)
            line.append(f"{num(row.get('ltp')):>11}", style=MUTED)
            line.append(f"  {signed(row.get('change_pct'), 2, '%')}", style=tone(row.get("change_pct")))
            parts.append(line)
    return Group(*parts) if parts else Group(Text("", style=DIM))


class BoardView(Vertical):
    def __init__(self, **kwargs):
        super().__init__(id="board-view", **kwargs)
        self.board: dict = {}

    def compose(self):
        yield Static(Text("Loading the market board…", style=MUTED), id="board-indices")
        yield Static("", id="board-breadth")
        with Horizontal(id="board-main"):
            with VerticalScroll(id="board-sectors"):
                yield Static("", id="board-sectors-body")
            with VerticalScroll(id="board-heatmap"):
                yield Static("", id="board-heatmap-body")
            with VerticalScroll(id="board-side"):
                yield Static("", id="board-side-body")

    def set_board(self, board: dict) -> None:
        if not isinstance(board, dict) or not board:
            return
        self.board = board
        market_open = bool((board.get("market_status") or {}).get("open"))
        self.query_one("#board-indices", Static).update(render_indices(board, market_open))
        self.query_one("#board-breadth", Static).update(render_breadth(board, self.size.width))
        self.query_one("#board-sectors-body", Static).update(render_sectors(board))
        heat = self.query_one("#board-heatmap", VerticalScroll)
        self.query_one("#board-heatmap-body", Static).update(render_heatmap(board, max(30, heat.size.width - 2)))
        self.query_one("#board-side-body", Static).update(render_side(board))

    def show_error(self, message: str) -> None:
        if not self.board:
            self.query_one("#board-indices", Static).update(Text(message, style=GOLD))
