from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Input, Static


def parse_command(raw: str) -> tuple[str, list[str]]:
    parts = raw.strip().split()
    if not parts:
        return "", []
    verb, *args = parts
    verb = verb.lower()
    known_verbs = {
        "add", "watch", "rm", "remove", "unwatch", "select", "sel",
        "search", "find", "india", "movers", "india-movers", "screener", "nse", "news", "interval", "int",
        "ai-suggest", "ai", "ask", "chat", "research", "deep", "instant", "briefing", "profile", "ipo", "ipos", "quit", "exit", "help", "?",
        "board", "advisor", "desk", "terminal", "market", "logout", "refresh", "des", "stock", "quote", "chart", "cht", "gp",
        "define", "term", "glossary", "learn", "explain", "compare", "vs", "best",
        "top", "brief", "am", "morning", "trends", "trend", "nt", "cn", "comp", "bt", "backtest", "port", "portfolio", "pf",
        "alrt", "alert", "alerts", "func", "functions", "menu", "theme",
    }
    if verb not in known_verbs:
        if len(parts) >= 3 or raw.rstrip().endswith("?"):
            return "ask", parts
        return "select", [parts[0].upper()]
    keep_case = ("search", "find", "india", "ai-suggest", "ai", "ask", "chat", "research", "deep", "instant", "profile", "desk", "advisor",
                 "define", "term", "glossary", "learn", "explain")
    return verb, [a if verb in keep_case else a.upper() for a in args]


_AI_KEYWORDS = {"india", "nse", "watchlist", "wl"}


def looks_like_question(args: list[str]) -> bool:
    import re
    return any(re.search(r'[?"]', a) for a in args) or any(
        re.fullmatch(r"[a-z][a-z',]*", a) and a not in _AI_KEYWORDS for a in args
    )


class CommandBar(Vertical):
    BINDINGS = [Binding("escape", "leave", "Back to view", show=False)]

    class CommandSubmitted(Message):
        def __init__(self, verb: str, args: list[str]) -> None:
            self.verb = verb
            self.args = args
            super().__init__()

    def compose(self):
        with Horizontal(id="command-row"):
            yield Static("›", id="command-prompt")
            yield Input(placeholder="RELIANCE opens a stock · compare TCS INFY · what is P/E? · ask anything · Ctrl+P finds everything · ? help",
                        id="command-input")
        yield Static("", id="command-output")

    def set_feedback(self, text: str) -> None:
        self.query_one("#command-output", Static).update(Text(text))
        if getattr(self, "_clear_timer", None):
            self._clear_timer.stop()
        self._clear_timer = self.set_timer(15, lambda: self.query_one("#command-output", Static).update(""))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        raw = event.value
        event.input.value = ""
        if not raw.strip():
            return
        verb, args = parse_command(raw)
        self.post_message(self.CommandSubmitted(verb, args))

    def action_leave(self) -> None:
        self.query_one("#command-input", Input).value = ""
        view = getattr(self.app, "view", None)
        if view and hasattr(self.app, "action_view"):
            self.app.action_view(view)
        else:
            self.app.set_focus(None)
