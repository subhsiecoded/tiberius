from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from .. import glossary
from ..fmt import MUTED
from ..widgets.learn import render_term


class TermScreen(ModalScreen[str | None]):
    BINDINGS = [Binding("escape", "close", "Close"), Binding("l", "learn", "Open in Learn"), Binding("q", "close", "Close", show=False)]
    DEFAULT_CSS = """
    TermScreen { align: center middle; background: #000000 55%; }
    #term-window { width: 84; max-width: 96%; height: auto; max-height: 85%; border: round #ffa028; background: #0a0a0a; }
    #term-body { height: auto; max-height: 100%; padding: 1 2; }
    #term-help { height: 1; color: $text-muted; padding: 0 2; background: #101010; }
    """

    def __init__(self, key: str, ctx: dict | None = None):
        super().__init__()
        self.key = key
        self.ctx = ctx or {}

    def compose(self) -> ComposeResult:
        with Vertical(id="term-window"):
            with VerticalScroll(id="term-body"):
                yield Static("", id="term-content")
            yield Static(Text("Esc close · l open in the Learn tab · click a related term", style=MUTED), id="term-help")

    def on_mount(self) -> None:
        self.show(self.key)

    def show(self, key: str) -> None:
        term = glossary.get(key)
        if not term:
            return
        self.key = key
        self.query_one("#term-content", Static).update(render_term(term, self.ctx))
        self.query_one("#term-body", VerticalScroll).scroll_home(animate=False)

    def action_close(self) -> None:
        self.dismiss(None)

    def action_learn(self) -> None:
        self.dismiss(self.key)
