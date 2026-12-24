import asyncio
import time

from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.theme import Theme
from textual.widgets import ContentSwitcher, DataTable, Footer, Input

from . import config, fmt, glossary, storage
from .client import ApiClient, ApiError, Target
from .commands import TiberiusCommands
from .fmt import display_symbol, market_session, remember_status
from .screens.advisor import AdvisorScreen
from .screens.compare import CompareScreen
from .screens.desk_settings import DeskSettingsScreen, parse_amount
from .screens.help import HelpScreen
from .screens.india_screener import IndiaScreenerScreen, IndiaStockDetailScreen
from .screens.login import LoginScreen
from .screens.term import TermScreen
from .session import AuthRequired, SiteSession
from .storage import _clean_symbols
from .tape import Tape
from .tickstream import TickStream
from .widgets.banner import Banner
from .widgets.board import BoardView
from .widgets.chart import ChartBody, ChartPanel
from .widgets.command_bar import CommandBar, looks_like_question
from .widgets.desk import HORIZONS, DeskView
from .widgets.learn import LearnView
from .widgets.functions import FunctionsView, render_alerts, render_backtest, render_brief, render_company, render_compare, render_func, render_portfolio, render_tape, render_top, render_trends
from . import functions as fn
from .widgets.side_panel import SidePanel
from .widgets.stock import RANGES, StockView
from .widgets.ticker_tape import TickerTape
from .widgets.watchlist import WatchlistPanel

NARROW_WIDTH = 110
VERY_NARROW_WIDTH = 70
def make_theme(name: str, paper: str, secondary: str, muted: str, dim: str) -> Theme:
    return Theme(
        name=name, primary="#ffa028", secondary=secondary, accent="#ffa028", warning="#ffa028", error="#ff4d4d",
        success="#2ee07a", foreground=paper, background="#000000", surface="#101010", panel="#161616", dark=True,
        variables={
            "block-cursor-background": "#3d2600", "block-cursor-foreground": paper,
            "footer-key-foreground": "#ffa028", "footer-description-foreground": muted,
            "input-selection-background": "#ffa028 35%", "scrollbar": "#2b2b2b", "scrollbar-hover": dim,
            "scrollbar-active": "#ffa028", "scrollbar-background": "#000000", "scrollbar-corner-color": "#000000",
            "markdown-h1-color": paper, "markdown-h2-color": paper, "markdown-h3-color": "#ffa028", "link-color": "#ffa028",
        },
    )


THEMES = {"classic": make_theme("tiberius", "#e8e8e8", "#c4c4c4", "#8a8a8a", "#4a4a4a"),
          "terminal": make_theme("tiberius-terminal", "#ffb340", "#e09a35", "#a77d3c", "#5a4520")}
THEME = THEMES["classic"]
FUNCTION_VERBS = {"top", "brief", "am", "morning", "trends", "trend", "nt", "cn", "comp", "bt", "backtest", "port", "portfolio", "pf",
                  "alrt", "alert", "alerts", "all", "tape", "stocks", "func", "functions", "menu"}
DESK_DEFAULTS = {"horizon": "intraday", "capital": 100000.0, "risk_pct": 1.0, "appetite": "medium", "max_positions": 5}


class Poller:
    def __init__(self):
        self.last: dict[str, float] = {}
        self.busy: set[str] = set()

    def due(self, name: str, every: float, now: float) -> bool:
        return name not in self.busy and now - self.last.get(name, 0.0) >= every

    def start(self, name: str, now: float) -> None:
        self.last[name] = now
        self.busy.add(name)

    def done(self, name: str) -> None:
        self.busy.discard(name)

    def reset(self, name: str) -> None:
        self.last.pop(name, None)


class TiberiusApp(App):
    CSS_PATH = "terminal.tcss"
    TITLE = "tiberius"
    ENABLE_COMMAND_PALETTE = True
    COMMANDS = {TiberiusCommands}
    COMMAND_PALETTE_BINDING = "ctrl+p"
    VIEW_ORDER = ["board", "desk", "terminal", "stock", "learn", "functions"]

    BINDINGS = [
        Binding("f1", "view('board')", "Market", show=False),
        Binding("f2", "view('desk')", "Advisor", show=False),
        Binding("f3", "view('terminal')", "Charts", show=False),
        Binding("f4", "ai", "AI", show=False),
        Binding("f5", "view('stock')", "Stock", show=False),
        Binding("f6", "view('learn')", "Learn", show=False),
        Binding("f7", "view('functions')", "Functions", show=False),
        Binding("x", "toggle_explain", "Explain"),
        Binding("slash", "focus_command", "Command"),
        Binding("question_mark", "help", "Help"),
        Binding("left_square_bracket", "cycle_view(-1)", "Prev view", show=False),
        Binding("right_square_bracket", "cycle_view(1)", "Next view", show=False),
        Binding("ctrl+r", "refresh_all", "Refresh", show=False),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self, target: Target | None = None, session: SiteSession | None = None, api_client: ApiClient | None = None):
        super().__init__()
        self.target = target or Target(mode="local")
        self.session = session
        self.api = api_client or ApiClient(self.target, session)
        self.watched: list[str] = storage.load_watchlist()
        self.selected: str = self.watched[0] if self.watched else "^NSEI"
        self.interval = "1d"
        self.quotes: dict[str, dict] = {}
        self.chat_history: list[dict] = []
        self.desk_settings = {**DESK_DEFAULTS, **storage.load_desk()}
        self.view = "board"
        self.stock_symbol = ""
        self.poller = Poller()
        self.tick_stream: TickStream | None = None
        self._ws_task: asyncio.Task | None = None
        self.stream_status = "connecting"
        self.last_board_push = 0.0
        self.started = False
        self.signing_in = False
        self._scheduler_on = False
        self.ui = storage.load_ui()
        self.explain = bool(self.ui.get("explain", True))
        self.model_status: dict | None = None
        self.fn_last: str = ""
        self.tape = Tape()
        self.tape_view: list[str] | None = None
        self.last_state: dict | None = None

    def compose(self) -> ComposeResult:
        yield Banner(site_label=self.target.label, id="banner")
        with ContentSwitcher(initial="board-view", id="views"):
            yield BoardView(explain=self.explain)
            yield DeskView()
            with Horizontal(id="terminal-view"):
                yield WatchlistPanel(self.watched)
                yield ChartPanel()
                yield SidePanel()
            yield StockView()
            yield LearnView()
            yield FunctionsView(id="functions-view")
        yield TickerTape()
        yield CommandBar()
        yield Footer()

    def _main(self, selector, kind=None):
        root = self.screen_stack[0] if self.screen_stack else self
        return root.query_one(selector, kind) if kind else root.query_one(selector)

    def feedback(self, message: str) -> None:
        try:
            self._main(CommandBar).set_feedback(message)
        except Exception:
            pass

    async def on_mount(self) -> None:
        for theme in THEMES.values():
            self.register_theme(theme)
        self.theme = THEMES.get(self.ui.get("theme") or fmt.THEME_NAME, THEME).name
        desk = self._main(DeskView)
        desk.horizon = self.desk_settings["horizon"]
        desk.settings = self.desk_settings
        desk.explain = self.explain
        self._main(StockView).explain = self.explain
        self._main(Banner).explain = self.explain
        if self.target.remote and self.session and not self.session.signed_in:
            self.require_sign_in()
        else:
            self.verify_then_start()

    @work(exclusive=True, group="verify")
    async def verify_then_start(self) -> None:
        if self.target.remote and self.session and not await self.session.verify():
            self.require_sign_in()
            return
        self.start()

    def require_sign_in(self) -> None:
        if self.signing_in or not (self.target.remote and self.session):
            return
        self.signing_in = True
        self.stop_stream()
        self._main(Banner).status = "signed-out"
        self.push_screen(LoginScreen(self.session), self._after_sign_in)

    def _after_sign_in(self, ok: bool | None) -> None:
        self.signing_in = False
        if ok:
            self.feedback(f"Signed in to {self.target.label}. New to stocks? F6 Learn · x explain mode · Ctrl+P find anything · ? help")
            self.poller = Poller()
            self.start()

    def start(self) -> None:
        self.started = True
        self.start_stream()
        if not self._scheduler_on:
            self.set_interval(1.0, self._scheduler, name="scheduler")
            self._scheduler_on = True
        self._scheduler()

    def stream_symbols(self) -> list[str]:
        ideas = [i.get("symbol") for i in self._main(DeskView).ideas]
        extra = [self.stock_symbol] if self.stock_symbol else []
        return list(dict.fromkeys(_clean_symbols([*extra, *self.watched, self.selected, *[s for s in ideas if s]])))[:60]

    def start_stream(self) -> None:
        self.stop_stream()
        self.tick_stream = TickStream(self.api, self.stream_symbols(), board=True)
        self._ws_task = asyncio.create_task(self.tick_stream.run(self._on_tick, self._on_ws_status, self._on_board))

    def stop_stream(self) -> None:
        if self.tick_stream:
            self.tick_stream.stop()
        if self._ws_task:
            self._ws_task.cancel()
        self.tick_stream = None
        self._ws_task = None

    def resubscribe(self) -> None:
        if self.tick_stream:
            self.tick_stream.update_symbols(self.stream_symbols())

    async def on_unmount(self) -> None:
        self.stop_stream()
        await self.api.close()
        if self.session:
            await self.session.close()

    def on_resize(self, event: events.Resize) -> None:
        width, height = event.size.width, event.size.height
        for selector in ("#terminal-view", "#board-view", "#stock-view", "#learn-view"):
            try:
                node = self._main(selector)
            except Exception:
                continue
            node.set_class(width < (150 if selector == "#stock-view" else NARROW_WIDTH), "narrow")
            node.set_class(width < (100 if selector == "#stock-view" else VERY_NARROW_WIDTH), "very-narrow")
            node.set_class(height < 36, "short")

    def _scheduler(self) -> None:
        if not self.started or self.signing_in:
            return
        now = time.time()
        session = market_session()
        live = self.stream_status == "live"
        is_open = session in ("open", "pre-open")
        quote_every = 60 if live else (2 if session == "open" else 4 if session == "pre-open" else 20)
        if any(not a.get("fired_at") for a in self.ui.get("alerts") or []) and self.poller.due("alerts", 15, now):
            self.poller.start("alerts", now)
            self.run_worker(self._check_alerts(), group="alerts")
        if self.poller.due("quotes", quote_every, now):
            self.poller.start("quotes", now)
            self.run_worker(self._poll_quotes(), group="quotes")
        board_pushing = live and now - self.last_board_push < 6
        board_every = 30 if self.view != "board" else (8 if board_pushing else (2 if session == "open" else 30))
        if self.poller.due("board", board_every, now):
            self.poller.start("board", now)
            self.run_worker(self._poll_board(), group="board")
        watching = self.view == "functions" and self.tape_view is not None
        if self.poller.due("tape", (self.tape.refresh_seconds if watching else 45) if is_open else 120 if watching else 600, now):
            self.poller.start("tape", now)
            self.run_worker(self._poll_tape(), group="tape")
        if self.view == "terminal" and self.poller.due("chart", 15 if is_open else 90, now):
            self.poller.start("chart", now)
            self.run_worker(self._poll_chart(), group="chart")
        state_every = (15 if is_open else 120) if self.view in ("desk", "board") else 300
        if self.poller.due("state", state_every, now):
            self.poller.start("state", now)
            self.run_worker(self._poll_state(), group="state")
        if self.view == "stock" and self.stock_symbol:
            label = self._main(StockView).range_label
            if self.poller.due("stock-chart", (10 if label in ("1D", "5D") else 120) if is_open else 300, now):
                self.poller.start("stock-chart", now)
                self.run_worker(self._poll_stock_chart(), group="stock-chart")
            if self.poller.due("stock", 120 if is_open else 600, now):
                self.poller.start("stock", now)
                self.run_worker(self._poll_stock(), group="stock")
        if self.view == "desk" and self.poller.due("model", 1800, now):
            self.poller.start("model", now)
            self.run_worker(self._poll_model(), group="model")
        desk = self._main(DeskView)
        desk_every = (60 if self.desk_settings["horizon"] == "intraday" and session == "open" else 600)
        if self.view == "desk" and desk.mode == "best":
            if self.poller.due("best", 600, now) and "best" not in self.poller.busy:
                self.load_best()
        elif self.view == "desk" and (desk.data is None or self.poller.due("desk", desk_every, now)) and "desk" not in self.poller.busy:
            self.load_desk()

    async def _guard(self, name: str, coro) -> None:
        try:
            await coro
        except AuthRequired:
            self.require_sign_in()
        except ApiError as exc:
            if name in ("quotes", "chart"):
                self.feedback(f"[{name}] {exc}")
            elif name == "board":
                self._main(BoardView).show_error(str(exc))
            elif name == "stock":
                self.feedback(f"[{display_symbol(self.stock_symbol)}] {exc}")
        except Exception as exc:
            self.feedback(f"[{name}] {type(exc).__name__}: {exc}")
        finally:
            self.poller.done(name)

    async def _poll_tape(self) -> None:
        async def run():
            self.tape.apply(await self.api.tape(self.tape.since))
            strip = self._main(TickerTape)
            for symbol, price, pct, *_ in self.tape.movers():
                strip.push(display_symbol(symbol), price, (pct or 0) >= 0, pct)
            if self.tape_view is not None and self.view == "functions":
                self._main(FunctionsView).show("ALL", self.tape_view, render_tape(self.tape, self.tape_view))
        await self._guard("tape", run())

    async def _check_alerts(self) -> None:
        async def run():
            alerts = self.ui.get("alerts") or []
            symbols = sorted({a["symbol"] for a in alerts if not a.get("fired_at")})
            if not symbols:
                return
            quotes = {q["symbol"]: q for q in await self.api.get_quotes_batch(symbols)}
            fired, updated = fn.evaluate_alerts(alerts, quotes)
            if not fired:
                return
            self.ui["alerts"] = updated
            storage.save_ui(self.ui)
            for a in fired:
                change = f" ({a['fired_change']:+.2f}% today)" if a.get("fired_change") is not None else ""
                self.notify(f"Last price {a['fired_price']:,.2f}{change}", title=f"Alert: {fn.describe_alert(a, display_symbol)}",
                            severity="warning", timeout=20)
                self.bell()
            if self.fn_last.upper().startswith("ALRT"):
                self._main(FunctionsView).show("ALRT", [], render_alerts(self.ui["alerts"]))
        await self._guard("alerts", run())

    def run_function(self, raw: str) -> None:
        parsed = fn.parse_function(raw)
        if not parsed:
            self.feedback(f"'{raw.split()[0]}' is not a function - type FUNC to list them")
            return
        if self.view != "functions":
            self.view = "functions"
            self._main("#views", ContentSwitcher).current = "functions-view"
            self._main(Banner).view = "functions"
        code, args = parsed
        view = self._main(FunctionsView)
        self.tape_view = args if code == "ALL" else None
        try:
            if code == "ALRT":
                self.fn_last = "ALRT"
                view.show(code, [], render_alerts(self._alert_command(args)))
                return
            if code == "PORT" and args and args[0].upper() in ("ADD", "DEL", "REMOVE", "CLEAR"):
                self._portfolio_command(args)
                code, args, raw = "PORT", [], "PORT"
        except fn.FunctionError as exc:
            view.show(code, args, Text(str(exc), style="bold #ff4d4d"))
            return
        self.fn_last = raw
        self.run_worker(self._run_function(code, args), group="functions", exclusive=True)

    async def _run_function(self, code: str, args: list[str]) -> None:
        view = self._main(FunctionsView)
        width = max(60, view.size.width - 30)
        try:
            if code == "FUNC":
                view.show(code, [], render_func())
            else:
                view.loading(code, args)
                if code == "ALL":
                    if not self.tape.rows:
                        self.tape.apply(await self.api.tape(0))
                    view.show(code, args, render_tape(self.tape, args))
                elif code == "TOP":
                    view.show(code, args, render_top(await self.api.news_top(int(args[0].rstrip("hH")) if args and args[0].rstrip("hH").isdigit() else 24)))
                elif code == "TRENDS":
                    view.show(code, args, render_trends(await self.api.news_trends(int(args[0].rstrip("hH")) if args and args[0].rstrip("hH").isdigit() else 24)))
                elif code == "BRIEF":
                    view.show(code, args, render_brief(await self.api.brief()))
                elif code == "CN":
                    symbol = fn.normalize_symbol(args[0]) if args else self.selected
                    if not symbol:
                        raise fn.FunctionError(f"'{args[0]}' is not a symbol")
                    view.show(code, [display_symbol(symbol)], render_company(await self.api.news_company(symbol)))
                elif code == "COMP":
                    symbols, rng = fn.parse_compare(args or ["NIFTY", "BANKNIFTY", "NIFTYIT"])
                    view.show(code, args, render_compare(await self.api.compare(symbols, rng), width))
                elif code == "BT":
                    spec = fn.parse_backtest(args or ["NIFTY"])
                    data = await self.api.backtest(spec["symbol"], spec["strategy"], spec["params"], spec["range"], spec["cost"])
                    view.show(code, args, render_backtest(data, width))
                elif code == "PORT":
                    holdings = self.ui.get("portfolio") or []
                    if not holdings:
                        view.show(code, [], Text("No holdings yet. Add one with PORT ADD HDFCBANK 20 1650 (symbol, quantity, average price). "
                                                 "Holdings are saved only on this computer.", style="italic"))
                    else:
                        view.show(code, [], render_portfolio(await self.api.portfolio(fn.holdings_param(holdings)), width),
                                  note="saved only on this computer")
        except fn.FunctionError as exc:
            view.show(code, args, Text(str(exc), style="bold #ff4d4d"))
        except AuthRequired:
            self.require_sign_in()
        except ApiError as exc:
            view.show(code, args, Text(f"Could not load this: {exc}", style="bold #ff4d4d"))

    def _alert_command(self, args: list[str]) -> list[dict]:
        alerts = list(self.ui.get("alerts") or [])
        head = args[0].upper() if args else ""
        if head == "CLEAR":
            alerts = []
        elif head in ("DEL", "RM", "ON") and len(args) > 1 and args[1].isdigit():
            i = int(args[1]) - 1
            if not 0 <= i < len(alerts):
                raise fn.FunctionError(f"There is no alert number {args[1]}")
            if head == "ON":
                alerts[i] = {**alerts[i], "fired_at": None, "fired_price": None}
            else:
                alerts.pop(i)
        elif args:
            alerts.append(fn.parse_alert(args))
            self.feedback(f"Alert set: {fn.describe_alert(alerts[-1], display_symbol)}")
        self.ui["alerts"] = alerts
        storage.save_ui(self.ui)
        return alerts

    def _portfolio_command(self, args: list[str]) -> None:
        holdings = list(self.ui.get("portfolio") or [])
        head = args[0].upper()
        if head == "CLEAR":
            holdings = []
        elif head in ("DEL", "REMOVE"):
            sym = fn.normalize_symbol(args[1]) if len(args) > 1 else None
            holdings = [h for h in holdings if h["symbol"] != sym]
        else:
            h = fn.parse_holding(" ".join(args[1:]))
            holdings = [x for x in holdings if x["symbol"] != h["symbol"]] + [h]
            self.feedback(f"Saved {display_symbol(h['symbol'])}: {h['qty']:g} shares")
        self.ui["portfolio"] = holdings
        storage.save_ui(self.ui)

    def set_theme_name(self, name: str) -> None:
        self.ui["theme"] = name
        storage.save_ui(self.ui)
        self.theme = THEMES[name].name
        self.feedback(f"Theme set to {name}. Restart tiberius to recolour every panel.")

    async def _poll_quotes(self) -> None:
        async def run():
            symbols = self.stream_symbols()
            for start in range(0, len(symbols), 50):
                for quote in await self.api.get_quotes_batch(symbols[start:start + 50]):
                    self._merge_quote(quote)
            self._main(DeskView).update_quotes(self.quotes)
        await self._guard("quotes", run())

    async def _poll_board(self) -> None:
        async def run():
            board = await self.api.board()
            await self._on_board(board, pushed=False)
        await self._guard("board", run())

    async def _poll_chart(self) -> None:
        await self._guard("chart", self._refresh_chart())

    async def _poll_state(self) -> None:
        async def run():
            state = await self.api.market_state()
            if isinstance(state, dict) and state:
                self.last_state = state
            self._main(DeskView).set_state(state)
            self._main(BoardView).set_state(state)
            if self.view == "learn":
                self._main(LearnView).refresh_live()
        await self._guard("state", run())

    async def _poll_model(self) -> None:
        async def run():
            status = await self.api.ai_status()
            if isinstance(status, dict) and status.get("horizons"):
                self.model_status = status
                self._main(DeskView).set_model(status)
        await self._guard("model", run())

    async def _poll_stock(self) -> None:
        symbol = self.stock_symbol

        async def run():
            detail = await self.api.stock_detail(symbol)
            if detail.get("quote"):
                self._merge_quote(detail["quote"])
            self._main(StockView).set_detail(symbol, detail)
        await self._guard("stock", run())

    async def _poll_stock_chart(self) -> None:
        view = self._main(StockView)
        symbol, label = self.stock_symbol, view.range_label

        async def run():
            candles = await self.api.get_candles(symbol, view.interval())
            view.set_candles(symbol, label, candles)
        await self._guard("stock-chart", run())

    def open_stock(self, symbol: str) -> None:
        valid = _clean_symbols([symbol])
        if not valid:
            self.feedback(f"'{symbol}' isn't a ticker - try 'search {symbol.lower()}'")
            return
        symbol = valid[0]
        changed = symbol != self.stock_symbol
        self.stock_symbol = symbol
        view = self._main(StockView)
        view.open(symbol)
        if symbol in self.quotes:
            view.set_quote(symbol, self.quotes[symbol])
        self._main(Banner).stock_label = display_symbol(symbol)
        if changed:
            self.poller.reset("stock")
            self.poller.reset("stock-chart")
            self.resubscribe()
        self.action_view("stock")

    def action_des(self, symbol: str) -> None:
        self.open_stock(symbol)

    def on_click(self, event: events.Click) -> None:
        meta = event.style.meta if event.style else {}
        url = meta.get("url") if meta else None
        if url:
            event.stop()
            self.open_url(url)
            self.feedback("Opened the story in your browser")
            return
        symbol = meta.get("symbol") if meta else None
        term = meta.get("term") if meta else None
        lesson = meta.get("lesson") if meta else None
        if lesson:
            event.stop()
            if len(self.screen_stack) > 1 and not isinstance(self.screen, LoginScreen):
                self.pop_screen()
            self.open_lesson(lesson)
        elif term:
            event.stop()
            self.show_term(term)
        elif symbol:
            event.stop()
            if len(self.screen_stack) > 1 and not isinstance(self.screen, LoginScreen):
                self.pop_screen()
            self.open_stock(symbol)

    def learn_context(self) -> dict:
        stock = self._main(StockView)
        return {"state": self.last_state or self._main(BoardView).state, "board": self._main(BoardView).board, "detail": stock.detail,
                "quote": stock.quote, "symbol": stock.symbol}

    def board_symbols(self) -> list[str]:
        board = self._main(BoardView).board or {}
        return [t.get("symbol") for g in board.get("heatmap") or [] for t in g.get("tiles") or [] if t.get("symbol")]

    def show_term(self, key: str) -> None:
        if not glossary.get(key):
            return
        if isinstance(self.screen, TermScreen):
            self.screen.show(key)
            return
        if self.view == "learn" and len(self.screen_stack) == 1:
            self._main(LearnView).show_term(key)
            return

        def closed(result: str | None) -> None:
            if result:
                self.action_view("learn")
                self._main(LearnView).show_term(result)
        self.push_screen(TermScreen(key, self.learn_context()), closed)

    def open_lesson(self, lesson_id: str) -> None:
        self.action_view("learn")
        self._main(LearnView).show_lesson(lesson_id)

    def action_toggle_explain(self) -> None:
        self.explain = not self.explain
        self.ui["explain"] = self.explain
        storage.save_ui(self.ui)
        self._main(Banner).explain = self.explain
        self._main(BoardView).set_explain(self.explain)
        self._main(DeskView).set_explain(self.explain)
        self._main(StockView).set_explain(self.explain)
        self.feedback("Explain mode on: plain-English readings on every panel · click any label to learn it · x to hide"
                      if self.explain else "Explain mode off · x to turn it back on")

    def action_cycle_view(self, step: int) -> None:
        order = self.VIEW_ORDER
        current = self.view if self.view in order else "board"
        self.action_view(order[(order.index(current) + step) % len(order)])

    def palette_horizon(self, horizon: str) -> None:
        self.action_view("desk")
        self.set_horizon(horizon)

    def palette_best(self) -> None:
        self.action_view("desk")
        self.load_best()

    def watch_cycle(self, symbol: str, step: int) -> str | None:
        pool = [s for s in self.watched if not s.startswith("^") and not s.endswith("-USD")] or self.watched
        if not pool:
            return None
        if symbol in pool:
            return pool[(pool.index(symbol) + step) % len(pool)]
        return pool[0 if step > 0 else -1]

    def compare_with_peers(self, symbol: str) -> None:
        self.run_worker(self._compare_peers(symbol), group="compare", exclusive=True)

    async def _compare_peers(self, symbol: str) -> None:
        detail = self._main(StockView).detail if symbol == self.stock_symbol else {}
        if not detail.get("peers"):
            try:
                detail = await self.api.stock_detail(symbol)
            except AuthRequired:
                self.require_sign_in()
                return
            except ApiError as exc:
                self.feedback(f"[compare] {exc}")
                return
        peers = [p.get("symbol") for p in detail.get("peers") or [] if p.get("symbol") and p.get("symbol") != symbol][:2]
        if not peers:
            self.feedback(f"No peers found for {display_symbol(symbol)} - try: compare {display_symbol(symbol)} OTHER")
            return
        self.push_screen(CompareScreen(self.api, [symbol, *peers]))

    async def on_stock_view_action(self, event: StockView.Action) -> None:
        if event.action == "range":
            self.poller.reset("stock-chart")
            self._scheduler()
        elif event.action == "watch":
            await self._add_watchlist_symbols([event.symbol])
        elif event.action == "chart":
            await self.select_symbol(event.symbol)
        elif event.action == "refresh":
            self.poller.reset("stock")
            self.poller.reset("stock-chart")
            self._scheduler()
            self.feedback(f"Refreshing {display_symbol(event.symbol)}…")
        elif event.action == "ask":
            self._open_advisor(f"Give me a full analysis of {display_symbol(event.symbol)} ({event.symbol}) right now: "
                               "trend, valuation, key levels, risks, and whether it suits intraday, swing or long-term holding.")
        elif event.action in ("prev", "next"):
            target = self.watch_cycle(event.symbol, -1 if event.action == "prev" else 1)
            if target and target != event.symbol:
                self.open_stock(target)
                self.feedback(f"{display_symbol(target)} · , and . step through your watchlist")
        elif event.action == "compare":
            self.compare_with_peers(event.symbol)

    async def _refresh_chart(self) -> None:
        candles = await self.api.get_candles(self.selected, self.interval)
        indicators = await self.api.get_indicators(self.selected, self.interval)
        chart = self._main(ChartPanel)
        chart.set_data(self.selected, candles, self.interval)
        if self.selected in self.quotes:
            self._main(ChartBody).push(self.quotes[self.selected])
        chart.set_indicators(indicators)
        self._main(SidePanel).refresh_if_topbook(self.selected, self.quotes.get(self.selected))

    async def _on_tick(self, tick: dict) -> None:
        self._merge_quote(tick)
        if any(i.get("symbol") == tick.get("symbol") for i in self._main(DeskView).ideas):
            self._main(DeskView).update_quotes(self.quotes)

    async def _on_ws_status(self, status: str) -> None:
        self.stream_status = status
        self._main(Banner).status = status if status != "reconnecting" or market_session() == "open" else "polling"
        if status == "signed-out":
            self.require_sign_in()

    async def _on_board(self, board: dict, pushed: bool = True) -> None:
        if pushed:
            self.last_board_push = time.time()
        self._main(BoardView).set_board(board)
        status = board.get("market_status") or {}
        remember_status(status)
        if status.get("label"):
            self._main(Banner).market_label = f"Market {status['label'].lower()}" if not status["label"].lower().startswith("market") else status["label"]
        tape = self._main(TickerTape)
        banner = self._main(Banner)
        for row in board.get("headline") or []:
            if row.get("ltp") is not None:
                tape.push(display_symbol(row.get("symbol")), row["ltp"], (row.get("change_pct") or 0) >= 0, row.get("change_pct"))
                if row.get("symbol") == "^NSEI":
                    banner.nifty = (row["ltp"], row.get("change_pct") or 0.0)
        for row in board.get("global") or []:
            if row.get("ltp") is not None:
                tape.push(str(row.get("label") or display_symbol(row.get("symbol"))).upper(), row["ltp"], (row.get("change_pct") or 0) >= 0,
                          row.get("change_pct"))

    def _merge_quote(self, tick: dict) -> None:
        valid = _clean_symbols([tick.get("symbol") or ""])
        if not valid:
            return
        symbol = valid[0]
        merged = {**self.quotes.get(symbol, {}), **{k: v for k, v in tick.items() if v is not None}}
        self.quotes[symbol] = merged
        ltp, change_pct = merged.get("ltp"), merged.get("change_pct")
        if ltp is not None:
            if symbol in self.watched:
                chg = Text(f"{change_pct:+.2f}%", style="#2ee07a" if change_pct >= 0 else "#ff4d4d") if change_pct is not None else Text("-")
                self._main(WatchlistPanel).update_quote(symbol, f"{ltp:,.2f}", chg)
                self._main(TickerTape).push(display_symbol(symbol), ltp, (change_pct or 0) >= 0, change_pct)
        if symbol == self.selected:
            self._main(ChartBody).push(merged)
            self._main(SidePanel).refresh_if_topbook(symbol, merged)
        if symbol == self.stock_symbol:
            self._main(StockView).set_quote(symbol, merged)

    def action_view(self, view: str) -> None:
        self.view = view
        if view == "stock" and not self.stock_symbol:
            self.open_stock(self.selected or "^NSEI")
            return
        self._main("#views", ContentSwitcher).current = {"board": "board-view", "desk": "desk-view", "terminal": "terminal-view",
                                                         "stock": "stock-view", "learn": "learn-view", "functions": "functions-view"}[view]
        self._main(Banner).view = view
        if view == "desk":
            self._main(DeskView).query_one("#desk-table").focus()
            self.poller.reset("state")
        elif view == "terminal":
            self._main(WatchlistPanel).query_one(DataTable).focus()
            self.poller.reset("chart")
            self._main(SidePanel).show_topbook(self.selected, self.quotes.get(self.selected))
        elif view == "board":
            self.set_focus(None)
            self.poller.reset("board")
            self.poller.reset("state")
        elif view == "stock":
            self._main(StockView).focus()
        elif view == "learn":
            learn = self._main(LearnView)
            learn.focus_list()
            learn.refresh_live()
        elif view == "functions":
            self._main(FunctionsView).action_focus_input()
            if not self.fn_last:
                self.run_function("TOP")
        self._scheduler()

    def action_ai(self) -> None:
        self._open_advisor()

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def action_focus_command(self) -> None:
        self._main("#command-input", Input).focus()

    def action_refresh_all(self) -> None:
        self.poller = Poller()
        if self.view == "desk":
            self.load_desk(force=True)
        self._scheduler()
        self.feedback("Refreshing…")

    def set_horizon(self, horizon: str) -> None:
        self.desk_settings["horizon"] = horizon
        storage.save_desk(self.desk_settings)
        desk = self._main(DeskView)
        desk.horizon = horizon
        desk.mode = "horizon"
        desk.data = None
        desk.render_all()
        self.load_desk(force=True)

    def edit_desk_settings(self) -> None:
        def saved(result: dict | None) -> None:
            if result:
                self.apply_desk_settings(result)
        self.push_screen(DeskSettingsScreen(self.desk_settings), saved)

    def apply_desk_settings(self, values: dict) -> None:
        self.desk_settings.update(values)
        storage.save_desk(self.desk_settings)
        desk = self._main(DeskView)
        desk.settings = self.desk_settings
        desk.horizon = self.desk_settings["horizon"]
        desk.render_all()
        self.load_desk(force=True)

    @work(exclusive=True, group="desk")
    async def load_desk(self, force: bool = False) -> None:
        desk = self._main(DeskView)
        self.poller.start("desk", time.time())
        desk.set_loading(True)
        s = self.desk_settings
        try:
            data = await self.api.advisor(s["horizon"], capital=s["capital"], risk_pct=s["risk_pct"], appetite=s["appetite"],
                                          max_positions=int(s["max_positions"]))
        except AuthRequired:
            desk.set_loading(False)
            self.require_sign_in()
            return
        except ApiError as exc:
            desk.set_loading(False)
            self.feedback(f"[advisor] {exc}")
            return
        finally:
            self.poller.done("desk")
        desk.set_data(data)
        self.resubscribe()
        self.run_worker(self._poll_quotes(), group="quotes")
        self.feedback(str(data.get("summary") or "")[:200])

    @work(exclusive=True, group="desk")
    async def load_best(self) -> None:
        desk = self._main(DeskView)
        self.poller.start("best", time.time())
        desk.set_loading(True)
        self.feedback("Scanning all four holding periods for the strongest ideas…")
        s = self.desk_settings
        keys = [key for key, _ in HORIZONS]
        try:
            results = await asyncio.gather(*(self.api.advisor(h, capital=s["capital"], risk_pct=s["risk_pct"], appetite=s["appetite"],
                                                              max_positions=int(s["max_positions"])) for h in keys), return_exceptions=True)
        finally:
            self.poller.done("best")
        if any(isinstance(r, AuthRequired) for r in results):
            desk.set_loading(False)
            self.require_sign_in()
            return
        found = {h: r for h, r in zip(keys, results) if isinstance(r, dict)}
        if not found:
            desk.set_loading(False)
            error = next((r for r in results if isinstance(r, BaseException)), None)
            self.feedback(f"[advisor] {error or 'No scans completed'}")
            return
        desk.set_best(found)
        self.resubscribe()
        self.run_worker(self._poll_quotes(), group="quotes")
        top = desk.ideas[0] if desk.ideas else None
        self.feedback(f"Best of all horizons: {len(desk.ideas)} ideas" + (f" · top pick {top.get('name') or display_symbol(top.get('symbol'))}"
                                                                         if top else "") + " · i/s/p/l to go back")

    async def on_desk_view_idea_action(self, event: DeskView.IdeaAction) -> None:
        idea = event.idea
        symbol = idea.get("symbol")
        name = idea.get("name") or display_symbol(symbol)
        if event.action == "chart" and symbol:
            self.action_view("terminal")
            await self.select_symbol(symbol)
        elif event.action == "stock" and symbol:
            self.open_stock(symbol)
        elif event.action == "watch" and symbol:
            await self._add_watchlist_symbols([symbol])
        elif event.action == "ask":
            side = "sell" if idea.get("side") == "short" else "buy"
            horizon = idea.get("_horizon") or self.desk_settings["horizon"]
            self._open_advisor(f"Walk me through this {horizon} {side} idea on {name}: entry {idea.get('entry')}, "
                               f"stop {idea.get('stop')}, targets {idea.get('targets')}. Explain it simply: why this setup, what could go "
                               f"wrong and how should I manage it?")

    async def select_symbol(self, symbol: str) -> bool:
        valid = _clean_symbols([symbol])
        if not valid:
            self.feedback(f"'{symbol}' isn't a ticker - try 'search {symbol.lower()}'")
            return False
        self.selected = valid[0]
        self.resubscribe()
        if self.view != "terminal":
            self.action_view("terminal")
        try:
            if self.selected not in self.quotes:
                self._merge_quote(await self.api.get_quote(self.selected))
            await self._refresh_chart()
        except AuthRequired:
            self.require_sign_in()
            return False
        except ApiError as exc:
            self.feedback(f"[{display_symbol(self.selected)}] {exc}")
            return False
        self._main(SidePanel).show_topbook(self.selected, self.quotes.get(self.selected))
        return True

    async def resolve_symbol(self, raw: str) -> str:
        symbol = raw.strip().upper()
        if any(ch in symbol for ch in ".^=-") or not symbol.replace("&", "").isalnum():
            return symbol
        try:
            quote = await self.api.get_quote(f"{symbol}.NS")
            if quote.get("ltp"):
                self._merge_quote(quote)
                return f"{symbol}.NS"
        except ApiError:
            pass
        return symbol

    def on_watchlist_panel_symbol_selected(self, event: WatchlistPanel.SymbolSelected) -> None:
        self.run_worker(self.select_symbol(event.symbol), group="select", exclusive=True)

    async def _add_watchlist_symbols(self, symbols: list[str]) -> None:
        normalized = _clean_symbols(symbols)
        added = [s for s in normalized if s not in self.watched]
        if not added:
            self.feedback("Already on the watchlist.")
            return
        self.watched.extend(added)
        storage.save_watchlist(self.watched)
        self._main(WatchlistPanel).set_symbols(self.watched)
        self.resubscribe()
        self.poller.reset("quotes")
        self.feedback(f"Watching {', '.join(display_symbol(s) for s in added)}")

    def _open_advisor(self, question: str | None = None, mode: str = "auto", briefing: bool = False) -> None:
        self.push_screen(AdvisorScreen(self.api, self.chat_history, first_question=question,
                                       profile=storage.load_profile(), mode=mode, briefing=briefing))

    async def _open_india_screener(self, args: list[str], bar: CommandBar) -> None:
        category = args[0].lower() if args else "gainers"
        aliases = {"top-gainers": "gainers", "top-losers": "losers", "volume": "active", "most-active": "active",
                   "volume-spike": "unusual-volume", "unusual": "unusual-volume"}
        category = aliases.get(category, category)
        if category not in {"gainers", "losers", "active", "turnover", "unusual-volume", "all"}:
            bar.set_feedback("usage: india-movers gainers|losers|active|turnover|unusual-volume|all [key=value ...]")
            return
        names = {"min_change": "min_change_pct", "max_change": "max_change_pct", "min_rvol": "min_relative_volume", "sort": "sort_by"}
        ints = {"limit", "offset", "min_volume"}
        floats = {"min_price", "max_price", "min_change_pct", "max_change_pct", "min_turnover", "min_relative_volume"}
        params: dict = {"category": category, "series": "EQ", "limit": 50, "offset": 0}
        try:
            for token in args[1:]:
                if "=" not in token:
                    continue
                key, value = token.split("=", 1)
                key = names.get(key.lower(), key.lower())
                if key in ints:
                    params[key] = int(value)
                elif key == "min_turnover_cr":
                    params["min_turnover"] = float(value) * 1e7
                elif key in floats:
                    params[key] = float(value)
                elif key in {"series", "sort_by", "order"}:
                    params[key] = value.upper() if key == "series" else value.lower()
            if category == "unusual-volume":
                params.setdefault("min_relative_volume", 1.5)
        except ValueError:
            bar.set_feedback("Filters need numbers, e.g. min_change=2 min_volume=100000")
            return
        bar.set_feedback("Scanning every listed NSE equity…")
        try:
            payload = await self.api.get_india_screener(**params)
        except AuthRequired:
            self.require_sign_in()
            return
        except ApiError as exc:
            bar.set_feedback(f"[screener] {exc}")
            return
        self.push_screen(IndiaScreenerScreen(self.api, payload, category, params))
        meta = payload.get("meta", {})
        bar.set_feedback(f"NSE screener: {payload.get('total', 0)} matches · {meta.get('coverage_pct', 0)}% quote coverage · ↑/↓ Enter D W Space")

    async def _run_ai_suggest(self, args: list[str], bar: CommandBar) -> None:
        if looks_like_question(args):
            self._open_advisor(" ".join(args))
            return
        options = {"horizon": 10, "risk": "medium", "top": 5, "universe": "custom"}
        symbols: list[str] = []
        for token in args:
            lower = token.lower()
            key, _, value = lower.partition("=")
            if key in ("h", "horizon", "days") and value in ("5", "10", "20"):
                options["horizon"] = int(value)
            elif key == "risk" and value in ("low", "medium", "high"):
                options["risk"] = value
            elif key in ("top", "n") and value.isdigit() and 1 <= int(value) <= 10:
                options["top"] = int(value)
            elif lower in ("india", "nse"):
                options["universe"] = "india"
            elif lower in ("watchlist", "wl"):
                symbols.extend(self.watched)
            elif "=" not in lower:
                symbols.append(token)
        symbols = _clean_symbols(symbols) or (_clean_symbols(self.watched) if options["universe"] != "india" else [])
        if options["universe"] != "india" and len(symbols) < 3:
            bar.set_feedback("ai-suggest needs at least 3 symbols - add more, or use 'ai-suggest india'")
            return
        bar.set_feedback("Running the quant model on price history…")
        try:
            payload = await self.api.ai_suggest(symbols=symbols[:40] or None, **options)
        except AuthRequired:
            self.require_sign_in()
            return
        except ApiError as exc:
            bar.set_feedback(f"[ai] {exc}")
            return
        if self.view != "terminal":
            self.action_view("terminal")
        self._main(SidePanel).show_ai(payload)
        bar.set_feedback(str(payload.get("action", "")))

    def _desk_command(self, args: list[str], bar: CommandBar) -> None:
        values: dict = {}
        for token in args:
            key, _, value = token.partition("=")
            key = key.lower()
            if key in ("capital", "amount", "cap") and value:
                amount = parse_amount(value)
                if amount and 1000 <= amount <= 1e10:
                    values["capital"] = amount
            elif key in ("risk", "risk_pct") and value:
                try:
                    if 0.1 <= float(value) <= 5:
                        values["risk_pct"] = float(value)
                except ValueError:
                    pass
            elif key in ("appetite",) and value.lower() in ("low", "medium", "high"):
                values["appetite"] = value.lower()
            elif key in ("positions", "max_positions", "pos") and value.isdigit() and 1 <= int(value) <= 20:
                values["max_positions"] = int(value)
            elif key in ("horizon", "h") and value.lower() in ("intraday", "swing", "positional", "longterm"):
                values["horizon"] = value.lower()
            elif token.lower() in ("intraday", "swing", "positional", "longterm"):
                values["horizon"] = token.lower()
        self.action_view("desk")
        if values:
            self.apply_desk_settings(values)
            bar.set_feedback("Advisor settings saved: " + ", ".join(f"{k}={v}" for k, v in values.items()))

    async def on_command_bar_command_submitted(self, event: CommandBar.CommandSubmitted) -> None:
        verb, args = event.verb, event.args
        bar = self._main(CommandBar)
        try:
            await self._command(verb, args, bar)
        except AuthRequired:
            self.require_sign_in()
        except ApiError as exc:
            bar.set_feedback(f"[{verb}] {exc}")

    async def _command(self, verb: str, args: list[str], bar: CommandBar) -> None:
        if verb in ("add", "watch"):
            if not args:
                bar.set_feedback("usage: add SYMBOL")
                return
            await self._add_watchlist_symbols(args)
        elif verb in ("rm", "remove", "unwatch"):
            if not args:
                bar.set_feedback("usage: rm SYMBOL")
                return
            targets = set(_clean_symbols(args)) | {f"{a}.NS" for a in _clean_symbols(args)}
            self.watched = [s for s in self.watched if s not in targets]
            storage.save_watchlist(self.watched)
            self._main(WatchlistPanel).set_symbols(self.watched)
            self.resubscribe()
            bar.set_feedback(f"Removed {', '.join(args)}")
        elif verb in ("select", "sel", "des", "stock", "quote"):
            if args:
                symbol = await self.resolve_symbol(args[0])
                self.open_stock(symbol)
                bar.set_feedback(f"{display_symbol(symbol)}: 1-6 chart range · w watch · a ask AI · c full chart")
        elif verb in ("chart", "cht", "gp"):
            if args:
                symbol = await self.resolve_symbol(args[0])
                if await self.select_symbol(symbol):
                    bar.set_feedback(f"Charting {display_symbol(self.selected)}")
            else:
                self.action_view("terminal")
        elif verb in ("search", "find"):
            query = " ".join(args)
            results = await self.api.search(query) if query else []
            bar.set_feedback("  ".join(f"{r['symbol']}={r['name']}" for r in results[:6]) or f"No matches for '{query}'")
        elif verb == "india":
            query = " ".join(args) or None
            payload = await self.api.search_india(query=query)
            self.action_view("terminal")
            self._main(SidePanel).show_india(query, payload)
            bar.set_feedback(f"NSE: {payload.get('total', 0)} listed - type a symbol to open it")
        elif verb == "movers":
            category = args[0].lower() if args else "gainers"
            self.action_view("terminal")
            self._main(SidePanel).show_movers(category, await self.api.get_movers(category))
        elif verb in ("india-movers", "screener", "nse"):
            await self._open_india_screener(args, bar)
        elif verb == "news":
            self.action_view("terminal")
            self._main(SidePanel).show_news(self.selected, await self.api.get_news(self.selected))
        elif verb in ("ipo", "ipos"):
            self.action_view("terminal")
            self._main(SidePanel).show_ipos(await self.api.get_ipos())
        elif verb in ("interval", "int"):
            valid = {"1m", "5m", "15m", "1h", "1d", "1w"}
            if not args or args[0].lower() not in valid:
                bar.set_feedback("usage: interval 1m|5m|15m|1h|1d|1w")
                return
            self.interval = args[0].lower()
            self.action_view("terminal")
            await self._refresh_chart()
            bar.set_feedback(f"Chart interval {self.interval}")
        elif verb in ("ai-suggest", "ai"):
            await self._run_ai_suggest(args, bar)
        elif verb in ("ask", "chat", "research", "deep"):
            text = " ".join(args)
            key = glossary.match_question(text) if verb == "ask" else None
            if key:
                self.show_term(key)
                bar.set_feedback(f"{glossary.get(key).name}: {glossary.get(key).short}  · want more? ask tiberius AI with F4")
            else:
                self._open_advisor(text or None)
        elif verb in ("define", "term", "glossary", "learn", "explain"):
            text = " ".join(args)
            if verb == "explain" and not text:
                self.action_toggle_explain()
                return
            if verb == "learn" and not text:
                self.action_view("learn")
                return
            key = glossary.lookup(text) or glossary.match_question(f"what is {text}")
            if key:
                self.show_term(key)
            else:
                hits = glossary.search(text, limit=5)
                if hits:
                    self.show_term(hits[0].key)
                    if len(hits) > 1:
                        bar.set_feedback("Also: " + ", ".join(t.name for t in hits[1:]) + " · F6 to browse all terms")
                else:
                    bar.set_feedback(f"No glossary entry for '{text}' - ask tiberius AI: ask what is {text}")
        elif verb in ("compare", "vs"):
            symbols = [await self.resolve_symbol(a) for a in args[:4]]
            if not symbols and self.stock_symbol:
                self.compare_with_peers(self.stock_symbol)
            elif len(symbols) == 1:
                self.compare_with_peers(symbols[0])
            elif symbols:
                self.push_screen(CompareScreen(self.api, symbols))
                bar.set_feedback("Comparing " + " vs ".join(display_symbol(s) for s in symbols))
            else:
                bar.set_feedback("usage: compare TCS INFY [HCLTECH]  (one stock compares it with its peers)")
        elif verb == "best":
            self.palette_best()
        elif verb == "instant":
            self._open_advisor(" ".join(args) or None, mode="instant")
        elif verb == "briefing":
            self._open_advisor(briefing=True)
        elif verb == "board":
            self.action_view("board")
        elif verb in ("advisor", "desk"):
            self._desk_command(args, bar)
        elif verb in ("terminal", "market"):
            self.action_view("terminal")
        elif verb == "refresh":
            self.action_refresh_all()
        elif verb == "logout":
            if self.target.remote and self.session:
                await self.session.sign_out()
                self.require_sign_in()
            else:
                bar.set_feedback("Local mode has no sign-in.")
        elif verb == "profile":
            if args and args[0].lower() == "clear":
                storage.save_profile({})
                bar.set_feedback("Investing profile cleared")
            elif args:
                updated = {**storage.load_profile(), **storage.parse_profile_args(args)}
                storage.save_profile(updated)
                bar.set_feedback("Profile saved: " + ", ".join(f"{k}={v:g}" if isinstance(v, float) else f"{k}={v}" for k, v in updated.items()))
            else:
                current = storage.load_profile()
                bar.set_feedback("Profile: " + (", ".join(f"{k}={v}" for k, v in current.items()) or "(empty)")
                                 + " · set with: profile amount=2L sip=10k horizon=5 risk=medium")
        elif verb in FUNCTION_VERBS:
            self.run_function(" ".join([verb.upper(), *args]))
        elif verb == "theme":
            name = (args[0].lower() if args else "")
            if name in THEMES:
                self.set_theme_name(name)
            else:
                bar.set_feedback("usage: theme terminal | theme classic")
        elif verb in ("quit", "exit"):
            self.exit()
        elif verb in ("help", "?"):
            self.action_help()
        else:
            bar.set_feedback(f"Unknown command '{verb}' - press ? for help")

    async def on_india_screener_screen_symbol_selected(self, event: IndiaScreenerScreen.SymbolSelected) -> None:
        await self.select_symbol(event.symbol)

    async def on_india_screener_screen_add_to_watchlist(self, event: IndiaScreenerScreen.AddToWatchlist) -> None:
        await self._add_watchlist_symbols([event.symbol])

    async def on_india_stock_detail_screen_symbol_selected(self, event: IndiaStockDetailScreen.SymbolSelected) -> None:
        self.pop_screen()
        await self.select_symbol(event.symbol)

    async def on_india_stock_detail_screen_add_to_watchlist(self, event: IndiaStockDetailScreen.AddToWatchlist) -> None:
        await self._add_watchlist_symbols([event.symbol])


def run() -> None:
    from .cli import main
    main()
