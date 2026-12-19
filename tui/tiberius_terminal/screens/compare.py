import asyncio

from rich.console import Group
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from ..client import ApiClient
from ..explain import term_style
from ..fmt import CYAN, DIM, DOWN, GOLD, MUTED, PAPER, UP, big_money, display_symbol, num, signed, to_float, tone
from ..session import AuthRequired


def _q(d: dict) -> dict:
    return d.get("quote") or {}


def _p(d: dict, section: str) -> dict:
    return (d.get("profile") or {}).get(section) or {}


def _ret(d: dict, key: str):
    return ((d.get("stats") or {}).get("return_pct") or {}).get(key)


def _upside(d: dict):
    target = to_float(_p(d, "analysts").get("target_mean"))
    ltp = to_float(_q(d).get("ltp"))
    return 100 * (target / ltp - 1) if target and ltp and 0.3 <= target / ltp <= 2.5 else None


def _pe(d: dict):
    value = to_float(_p(d, "valuation").get("trailing_pe") or (d.get("snapshot") or {}).get("trailing_pe"))
    return value if value and value > 0 else None


ROWS = [
    ("Price", "ltp", lambda d: _q(d).get("ltp"), lambda v: num(v), None),
    ("Today", "change", lambda d: _q(d).get("change_pct"), lambda v: signed(v, 2, "%"), None),
    ("1Y return", "returns", lambda d: _ret(d, "1y"), lambda v: signed(v, 1, "%"), "high"),
    ("3Y return", "returns", lambda d: _ret(d, "3y"), lambda v: signed(v, 1, "%"), "high"),
    ("Mkt cap", "market_cap", lambda d: (d.get("snapshot") or {}).get("market_cap") or (d.get("profile") or {}).get("market_cap"),
     lambda v: big_money(v), None),
    ("P/E", "pe", _pe, lambda v: num(v, 1), "low"),
    ("P/B", "pb", lambda d: _p(d, "valuation").get("price_to_book") or (d.get("snapshot") or {}).get("price_to_book"), lambda v: num(v, 1), "low"),
    ("PEG", "peg", lambda d: _p(d, "valuation").get("peg"), lambda v: num(v, 2), "low"),
    ("ROE", "roe", lambda d: _p(d, "profitability").get("roe_pct"), lambda v: f"{num(v, 1)}%", "high"),
    ("Net margin", "margins", lambda d: _p(d, "profitability").get("profit_margin_pct"), lambda v: f"{num(v, 1)}%", "high"),
    ("Rev growth", "growth", lambda d: _p(d, "growth").get("revenue_growth_pct"), lambda v: signed(v, 1, "%"), "high"),
    ("EPS growth", "growth", lambda d: _p(d, "growth").get("earnings_growth_pct"), lambda v: signed(v, 1, "%"), "high"),
    ("Debt/Equity", "debt_equity", lambda d: _p(d, "balance_sheet").get("debt_to_equity"), lambda v: num(v, 2), "low"),
    ("Div yield", "dividend_yield", lambda d: _p(d, "per_share").get("dividend_yield_pct"), lambda v: f"{num(v, 2)}%", "high"),
    ("Volatility 1Y", "volatility", lambda d: (d.get("stats") or {}).get("annualised_volatility_pct_1y"), lambda v: f"{num(v, 1)}%", "low"),
    ("Max drawdown 1Y", "drawdown", lambda d: (d.get("stats") or {}).get("max_drawdown_pct_1y"), lambda v: signed(v, 1, "%"), "high"),
    ("Beta", "beta", lambda d: _p(d, "risk").get("beta"), lambda v: num(v, 2), None),
    ("RSI 14", "rsi", lambda d: (d.get("technicals") or {}).get("rsi14"), lambda v: num(v, 1), None),
    ("Trend", "trend", lambda d: (d.get("technicals") or {}).get("trend"), lambda v: str(v), None),
    ("Analyst upside", "analyst_target", _upside, lambda v: signed(v, 1, "%"), "high"),
]

PLAIN = {"1Y return": "better 1-year return", "3Y return": "better 3-year return", "P/E": "cheaper on P/E", "P/B": "cheaper on book value",
         "PEG": "cheaper for its growth", "ROE": "higher ROE", "Net margin": "fatter margins", "Rev growth": "faster sales growth",
         "EPS growth": "faster profit growth", "Debt/Equity": "less debt", "Div yield": "higher dividend", "Volatility 1Y": "steadier price",
         "Max drawdown 1Y": "smaller worst fall", "Analyst upside": "more analyst upside"}


def compare_table(symbols: list[str], details: dict[str, dict]) -> tuple[Table, dict[str, list[str]]]:
    table = Table(box=None, expand=True, show_header=True, header_style=f"bold {CYAN}", padding=(0, 2), pad_edge=False)
    table.add_column("", no_wrap=True, min_width=16)
    for s in symbols:
        table.add_column(Text(display_symbol(s), style=Style.parse(f"bold {CYAN}") + Style(meta={"symbol": s})), justify="right", no_wrap=True)
    wins: dict[str, list[str]] = {s: [] for s in symbols}
    for label, key, getter, fmt, better in ROWS:
        raw = {s: getter(details.get(s) or {}) for s in symbols}
        nums = {s: to_float(v) for s, v in raw.items()}
        present = {s: v for s, v in nums.items() if v is not None}
        if all(v in (None, "") for v in raw.values()):
            continue
        best = None
        if better and len(present) >= 2 and len(set(present.values())) > 1:
            best = (max if better == "high" else min)(present, key=present.get)
            wins[best].append(label)
        cells = [Text(label, style=term_style(label, MUTED, key))]
        for s in symbols:
            value = raw[s]
            if value in (None, ""):
                cells.append(Text("-", style=DIM))
                continue
            style = PAPER
            if label in ("Today", "1Y return", "3Y return", "Rev growth", "EPS growth", "Analyst upside"):
                style = tone(value)
            if label == "Trend":
                style = UP if value == "uptrend" else DOWN if value == "downtrend" else GOLD
            text = Text(fmt(value), style=f"bold {UP}" if s == best else style)
            if s == best:
                text.append(" ★", style=GOLD)
            cells.append(text)
        table.add_row(*cells)
    return table, wins


def verdict(symbols: list[str], wins: dict[str, list[str]]) -> list[Text]:
    lines = []
    scored = sorted(symbols, key=lambda s: len(wins[s]), reverse=True)
    total = sum(len(w) for w in wins.values())
    for s in scored:
        line = Text()
        line.append(f"{display_symbol(s):<12}", style=f"bold {CYAN}")
        line.append(f"best on {len(wins[s])} of {total}", style=f"bold {PAPER}")
        if wins[s]:
            line.append(": " + ", ".join(PLAIN.get(w, w) for w in wins[s][:6]), style=MUTED)
        lines.append(line)
    return lines


class CompareScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape", "close", "Close"), Binding("q", "close", "Close", show=False)]
    DEFAULT_CSS = """
    CompareScreen { align: center middle; background: #000000 55%; }
    #compare-window { width: 110; max-width: 98%; height: 90%; border: round #2b2b2b; background: #000000; }
    #compare-title { height: 1; background: #101010; color: #ffa028; text-style: bold; padding: 0 1; }
    #compare-body { height: 1fr; padding: 0 1; }
    #compare-help { height: 1; color: $text-muted; padding: 0 1; background: #101010; }
    """

    def __init__(self, api: ApiClient, symbols: list[str]):
        super().__init__()
        self.api = api
        self.symbols = symbols[:4]
        self.details: dict[str, dict] = {}

    def compose(self) -> ComposeResult:
        with Vertical(id="compare-window"):
            yield Static("COMPARE  " + "  vs  ".join(display_symbol(s) for s in self.symbols), id="compare-title")
            with VerticalScroll(id="compare-body"):
                yield Static(Text(f"Fetching {len(self.symbols)} stocks…", style=GOLD), id="compare-content")
            yield Static(Text("★ best on that measure · click a label to learn it · click a ticker to open it · Esc close", style=MUTED),
                         id="compare-help")

    def on_mount(self) -> None:
        self.run_worker(self._load(), exclusive=True)

    async def _load(self) -> None:
        results = await asyncio.gather(*(self.api.stock_detail(s) for s in self.symbols), return_exceptions=True)
        failed = []
        for s, r in zip(self.symbols, results):
            if isinstance(r, AuthRequired):
                self.dismiss(None)
                self.app.call_later(self.app.require_sign_in)
                return
            if isinstance(r, BaseException) or not isinstance(r, dict):
                failed.append(display_symbol(s))
            else:
                self.details[s] = r
        shown = [s for s in self.symbols if s in self.details]
        if len(shown) < 2:
            self.query_one("#compare-content", Static).update(Text(
                "Need at least two stocks with data to compare" + (f" (couldn't load {', '.join(failed)})" if failed else "") + ".", style=GOLD))
            return
        table, wins = compare_table(shown, self.details)
        names = []
        for s in shown:
            line = Text()
            line.append(f"{display_symbol(s):<12}", style=f"bold {CYAN}")
            line.append(str(self.details[s].get("name") or ""), style=MUTED)
            names.append(line)
        parts = [*names, Text(""), table, Text(""), Text("In plain English", style=f"bold {GOLD}"), *verdict(shown, wins), Text(""),
                 Text("A star count is a starting point, not a verdict: a cheaper P/E can mean slower growth, and a higher return can mean "
                      "higher risk. Research, not advice.", style=MUTED)]
        if failed:
            parts.append(Text(f"Couldn't load: {', '.join(failed)}", style=DOWN))
        self.query_one("#compare-content", Static).update(Group(*parts))

    def action_close(self) -> None:
        self.dismiss(None)

