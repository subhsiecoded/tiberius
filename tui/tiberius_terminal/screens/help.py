from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from ..fmt import GOLD, MUTED, PAPER

KEYS = [
    ("F1", "Market - indices, market pulse, sectors, heatmap, movers, world markets, news"),
    ("F2", "Advisor - whole-market read and trade ideas by holding period"),
    ("F3", "Charts - watchlist, chart with volume, live quote and depth"),
    ("F4", "tiberius AI chat"),
    ("F5", "Stock - the full page for the last stock you opened"),
    ("Click", "Any stock name on the board opens its full page"),
    ("/", "Type a command"),
    ("?", "This help"),
    ("Ctrl+R", "Refresh everything now"),
    ("Ctrl+Q", "Quit"),
]
STOCK_KEYS = [
    ("1 2 3 4 5 6", "Chart range: 1D 5D 1M 6M 1Y 5Y"),
    ("w", "Add to your watchlist"),
    ("a", "Ask tiberius AI for a full analysis"),
    ("c", "Open in the Charts view"),
    ("r", "Refresh the page"),
]
DESK_KEYS = [
    ("i s p l", "Intraday, swing, positional, long term"),
    ("e", "Edit capital, risk and positions"),
    ("r", "Rescan"),
    ("Enter", "Open the idea's chart"),
    ("w", "Add the idea to your watchlist"),
    ("a", "Ask tiberius AI about the idea"),
]
COMMANDS = [
    ("RELIANCE", "Open a stock's full page (a bare ticker works)"),
    ("chart TCS", "Chart a stock in the Charts view"),
    ("add TCS INFY / rm TCS", "Edit the watchlist"),
    ("interval 5m", "Chart resolution: 1m 5m 15m 1h 1d 1w"),
    ("search tata / india reliance", "Find a ticker"),
    ("india-movers gainers [min_change=2]", "NSE-wide screener"),
    ("news / ipo / movers gainers", "Side panel views"),
    ("ask <question> or just type a question", "tiberius AI"),
    ("briefing", "Today's market briefing"),
    ("board / advisor / chart / stock TCS", "Switch views"),
    ("desk capital=2L risk=1 positions=5", "Set advisor capital and risk"),
    ("profile amount=2L sip=10k horizon=5 risk=medium", "Long-term investing profile for the AI"),
    ("logout", "Sign out of this computer"),
    ("quit", "Exit"),
]


def _table(title: str, rows: list[tuple[str, str]]) -> Table:
    table = Table(box=None, show_header=False, padding=(0, 2), title=title, title_style=f"bold {PAPER}", title_justify="left")
    table.add_column(style=GOLD, no_wrap=True, min_width=14, max_width=48)
    table.add_column(style=PAPER, ratio=1)
    for key, text in rows:
        table.add_row(key, text)
    return table


class HelpScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape", "dismiss", "Close"), Binding("question_mark", "dismiss", "Close")]
    DEFAULT_CSS = """
    HelpScreen { align: center middle; background: #000000 60%; }
    #help-body { width: 90; max-width: 96%; height: 85%; border: round #2b2b2b; background: #0c0c0c; padding: 1 2; }
    """

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="help-body"):
            yield Static(_table("Keys", KEYS))
            yield Static("")
            yield Static(_table("Stock page", STOCK_KEYS))
            yield Static("")
            yield Static(_table("Advisor", DESK_KEYS))
            yield Static("")
            yield Static(_table("Commands", COMMANDS))
            yield Static(Text("\nResearch, not SEBI-registered investment advice. Esc closes.", style=MUTED))

    def action_dismiss(self) -> None:
        self.dismiss(None)
