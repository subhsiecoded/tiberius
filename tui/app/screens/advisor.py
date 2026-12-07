"""Full-screen chat with Tiberius AI."""

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Markdown, Static

from ..client import ApiClient, ApiError

_TOOL_LABELS = {
    "quant_model": "quant model",
    "quotes": "quotes",
    "price_history": "price history",
    "nse_screener": "NSE screener",
    "run_quant_model": "quant model",
    "get_quotes": "quotes",
    "get_price_history_stats": "price history",
    "screen_nse": "NSE screener",
    "search_instruments": "symbol search",
    "get_company_news": "news",
    "web_search": "web research",
    "search_news": "news research",
    "tiberius_research": "Tiberius engine",
    "market_knowledge": "knowledge base",
    "investment_calculator": "calculator",
}


def footer_lines(payload: dict) -> str:
    """Engine, tools-used, sources and follow-up lines under an answer (pure; testable)."""
    lines = []
    steps = [s for s in payload.get("reasoning") or [] if isinstance(s, dict)]
    if steps:
        ms = payload.get("elapsed_ms")
        lines.append(f"how Tiberius reasoned ({len(steps)} steps" + (f", {ms / 1000:.1f} s)" if isinstance(ms, (int, float)) else ")"))
        for i, step in enumerate(steps[:12], 1):
            detail = str(step.get("detail", "")).replace("**", "")
            lines.append(f"  {i}. {step.get('title', '')}: {detail[:240]}")
    tools = [_TOOL_LABELS.get(t.get("tool"), str(t.get("tool"))) for t in payload.get("tools_used") or [] if not t.get("error")]
    if tools:
        lines.append("used: " + " · ".join(dict.fromkeys(tools)))
    for suggestion in (payload.get("suggestions") or [])[:3]:
        lines.append(f"try: {suggestion}")
    for source in (payload.get("sources") or [])[:8]:
        url = str(source.get("url", ""))
        if url.startswith(("https://", "http://")):
            lines.append(f"↗ {str(source.get('title') or url)[:80]}  {url}")
    return "\n".join(lines)


class AdvisorScreen(ModalScreen[None]):
    """`history` is owned by the app, so the conversation survives closing
    and reopening the screen within one session (it is never written to disk).
    """

    BINDINGS = [
        Binding("escape", "close", "Close"),
        Binding("ctrl+l", "clear", "New chat"),
        Binding("ctrl+b", "briefing", "Briefing"),
    ]

    DEFAULT_CSS = """
    AdvisorScreen { align: center middle; background: #000000 70%; }
    #advisor-window { width: 96%; height: 94%; border: heavy #00ff41; background: #000; }
    #advisor-title { height: 1; background: #00341a; color: #00ff41; text-style: bold; padding: 0 1; }
    #advisor-log { height: 1fr; padding: 0 1; }
    #advisor-log Markdown { margin: 0 0 1 0; background: #000; color: #d2ffd9; }
    .advisor-you { color: #ffb000; margin: 1 0 0 0; }
    .advisor-meta { color: #006622; margin: 0 0 1 0; }
    .advisor-busy { color: #ffb000; }
    #advisor-input { dock: bottom; border: tall #006622; background: #00120a; color: #00ff41; }
    #advisor-help { dock: bottom; height: 1; color: #006622; padding: 0 1; }
    """

    def __init__(self, api: ApiClient, history: list[dict], first_question: str | None = None,
                 profile: dict | None = None, mode: str = "auto", briefing: bool = False):
        super().__init__()
        self.api = api
        self.history = history
        self.first_question = first_question
        self.profile = profile or {}
        self.mode = mode
        self.open_briefing = briefing
        self.busy = False

    def compose(self) -> ComposeResult:
        with Vertical(id="advisor-window"):
            yield Static("TIBERIUS AI" + (" · QUICK ANSWERS" if self.mode == "instant" else "")
                         + (" · profile on" if self.profile else ""), id="advisor-title")
            yield VerticalScroll(id="advisor-log")
            yield Static("Enter: ask · Ctrl+B: briefing · Esc: back · Ctrl+L: new chat · research, not SEBI-registered advice",
                         id="advisor-help")
            yield Input(placeholder="Ask anything, e.g. I have ₹2 lakh for 3 years, moderate risk - how should I invest?",
                        id="advisor-input")

    def on_mount(self) -> None:
        log = self.query_one("#advisor-log", VerticalScroll)
        for turn in self.history:
            if turn["role"] == "user":
                log.mount(Static(Text(f"YOU › {turn['content']}"), classes="advisor-you"))
            else:
                log.mount(Markdown(turn["content"]))
        self.query_one("#advisor-input", Input).focus()
        if self.open_briefing:
            self.action_briefing()
        elif self.first_question:
            self._ask(self.first_question)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        question = event.value.strip()
        event.input.value = ""
        if question:
            self._ask(question)

    def _ask(self, question: str) -> None:
        if self.busy:
            return
        self.busy = True
        log = self.query_one("#advisor-log", VerticalScroll)
        log.mount(Static(Text(f"YOU › {question}"), classes="advisor-you"))
        busy = Static("thinking - reading your question, scanning the market, running the model… (up to a minute)", classes="advisor-busy")
        log.mount(busy)
        log.scroll_end(animate=False)
        prior = [dict(t) for t in self.history][-12:]
        self.run_worker(self._fetch(question, prior, busy), exclusive=True)

    async def _fetch(self, question: str, prior: list[dict], busy: Static) -> None:
        log = self.query_one("#advisor-log", VerticalScroll)
        try:
            payload = await self.api.ask(question, prior, self.profile, self.mode)
            answer = str(payload.get("answer") or "")
            self.history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": answer}])
            await busy.remove()
            await log.mount(Markdown(answer))
            meta = footer_lines(payload)
            if meta:
                await log.mount(Static(Text(meta), classes="advisor-meta"))
        except ApiError as exc:
            await busy.remove()
            await log.mount(Static(Text(f"Couldn't answer: {exc}"), classes="advisor-busy"))
        finally:
            self.busy = False
            log.scroll_end(animate=False)

    def action_briefing(self) -> None:
        if self.busy:
            return
        self.busy = True
        log = self.query_one("#advisor-log", VerticalScroll)
        busy = Static("preparing today's briefing…", classes="advisor-busy")
        log.mount(busy)
        self.run_worker(self._fetch_briefing(busy), exclusive=True)

    async def _fetch_briefing(self, busy: Static) -> None:
        log = self.query_one("#advisor-log", VerticalScroll)
        try:
            payload = await self.api.briefing(self.profile)
            await busy.remove()
            await log.mount(Markdown(str(payload.get("answer") or "")))
        except ApiError as exc:
            await busy.remove()
            await log.mount(Static(Text(f"Couldn't build the briefing: {exc}"), classes="advisor-busy"))
        finally:
            self.busy = False
            log.scroll_end(animate=False)

    def action_clear(self) -> None:
        if self.busy:
            return
        self.history.clear()
        self.query_one("#advisor-log", VerticalScroll).remove_children()

    def action_close(self) -> None:
        self.dismiss()
