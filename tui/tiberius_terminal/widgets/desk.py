from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import DataTable, Static

from ..fmt import DOWN, GOLD, MUTED, PAPER, UP, ago, bar, display_symbol, inr, num, signed, tone

HORIZONS = [("intraday", "Intraday"), ("swing", "Swing"), ("positional", "Positional"), ("longterm", "Long term")]


def track_idea(idea: dict, quote: dict | None) -> dict | None:
    try:
        ltp = float((quote or {}).get("ltp"))
        entry = float(idea.get("entry"))
    except (TypeError, ValueError):
        return None
    if idea.get("stop") is None or ltp <= 0 or entry <= 0 or abs(ltp - entry) / entry > 0.4:
        return None
    short = idea.get("side") == "short"
    sign = -1 if short else 1
    stop = float(idea["stop"])
    targets = [float(t) for t in (idea.get("targets") or []) if t is not None]
    pnl = 100 * sign * (ltp - entry) / entry
    if sign * (ltp - stop) <= 0:
        return {"key": "stopped", "label": "Stop hit", "ltp": ltp, "pnl": pnl}
    if len(targets) > 1 and sign * (ltp - targets[1]) >= 0:
        return {"key": "target", "label": "Target 2 hit", "ltp": ltp, "pnl": pnl}
    if targets and sign * (ltp - targets[0]) >= 0:
        return {"key": "target", "label": "Target 1 hit", "ltp": ltp, "pnl": pnl}
    if sign * (ltp - entry) >= 0:
        return {"key": "active", "label": "Triggered", "ltp": ltp, "pnl": pnl}
    return {"key": "waiting", "label": f"{abs(100 * (entry - ltp) / ltp):.2f}% to entry", "ltp": ltp, "pnl": None}


def render_market(state: dict | None, horizon: str, width: int = 100, compact: bool = False) -> Group:
    if not state:
        return Group(Text("Reading the whole market - every NSE stock, sectors, options, flows and global cues…", style=MUTED))
    regime = state.get("regime") or {}
    score = regime.get("score")
    head = Text()
    live = state.get("session") == "open"
    head.append("● " if live else "○ ", style=UP if live else MUTED)
    head.append("Market now  " if live else "Market at the last close  ", style=MUTED)
    label_style = UP if regime.get("key") in ("risk_on", "constructive") else DOWN if regime.get("key") in ("cautious", "risk_off") else GOLD
    head.append(f"{regime.get('label') or 'Unclear'}", style=f"bold {label_style}")
    if score is not None:
        head.append(f"  {score:+d}/100  ", style=PAPER)
        gauge_width = 30
        pos = round((score + 100) / 200 * (gauge_width - 1))
        gauge = "".join("┃" if i == pos else "─" for i in range(gauge_width))
        head.append("risk-off ", style=MUTED)
        head.append(gauge[:pos], style=DOWN)
        head.append(gauge[pos], style=f"bold {PAPER}")
        head.append(gauge[pos + 1:], style=UP)
        head.append(" risk-on", style=MUTED)
    coverage = state.get("coverage") or {}
    meta = Text()
    if coverage.get("stocks"):
        meta.append(f"{coverage['stocks']:,} NSE stocks read", style=MUTED)
    if coverage.get("live_overlay"):
        meta.append(f" · {coverage['live_overlay']} on live ticks", style=MUTED)
    if state.get("as_of"):
        meta.append(f" · updated {ago(state['as_of'])}", style=MUTED)
    narrative = Text(str(state.get("narrative") or ""), style=PAPER)
    playbook = (state.get("playbook") or {}).get(horizon) or (state.get("playbook") or {}).get("swing")
    play = Text()
    if playbook:
        play.append("What to do: ", style=f"bold {GOLD}")
        play.append(str(playbook), style=PAPER)
    comps = Table.grid(padding=(0, 1))
    comps.add_column(no_wrap=True)
    comps.add_column(no_wrap=True)
    comps.add_column(justify="right", no_wrap=True)
    comps.add_column(ratio=1, overflow="ellipsis", no_wrap=True)
    for c in regime.get("components") or []:
        b, color = bar(c.get("score"), 16)
        comps.add_row(Text(str(c.get("label", "")), style=MUTED), Text(b, style=color), Text(signed(c.get("score"), 0), style=tone(c.get("score"))),
                      Text(str(c.get("note", "")), style=MUTED))
    stats = Text()
    idx = {i.get("label"): i for i in state.get("indices") or []}
    for name in ("Nifty 50", "Nifty Bank", "Sensex", "India VIX"):
        row = idx.get(name)
        if row:
            stats.append(f"{name} ", style=MUTED)
            stats.append(f"{num(row.get('ltp'))} ", style=PAPER)
            stats.append(f"{signed(row.get('change_pct'), 2, '%')}   ", style=tone(-row["change_pct"] if name == "India VIX" and row.get("change_pct") is not None else row.get("change_pct")))
    breadth = state.get("breadth") or {}
    if breadth.get("total"):
        stats.append(f"Breadth {breadth.get('advancers', 0):,}↑ {breadth.get('decliners', 0):,}↓   ", style=PAPER)
    deriv = (state.get("derivatives") or {}).get("nifty") or {}
    if deriv.get("pcr_oi") is not None:
        stats.append(f"PCR {num(deriv.get('pcr_oi'))}   ", style=PAPER)
    flows = state.get("flows") or {}
    if (flows.get("fii") or {}).get("net_cr") is not None:
        fii = flows["fii"]["net_cr"]
        stats.append("FII ", style=MUTED)
        stats.append(f"{signed(fii, 0)} cr", style=tone(fii))
    industries = state.get("industries") or []
    half = min(4, len(industries) // 2)
    rotation = Text()
    if half:
        rotation.append("Leading ", style=MUTED)
        rotation.append(", ".join(f"{g['industry']} {signed(g.get('median_change_pct'), 2, '%')}" for g in industries[:half]), style=UP)
        rotation.append("   Lagging ", style=MUTED)
        rotation.append(", ".join(f"{g['industry']} {signed(g.get('median_change_pct'), 2, '%')}" for g in industries[-half:][::-1]), style=DOWN)
    if compact:
        return Group(head, stats, rotation, play)
    return Group(head, meta, stats, narrative, rotation, play, comps)


def render_head(data: dict | None, horizon: str, settings: dict, loading: bool) -> Text:
    text = Text()
    for key, label in HORIZONS:
        active = key == horizon
        text.append(f" {label} ", style=f"bold #000000 on {GOLD}" if active else MUTED)
        text.append(" ")
    text.append("   i/s/p/l switch · e edit · r rescan", style=MUTED)
    text.append("\n")
    text.append(f"Capital {inr(settings.get('capital', 100000))} · risk {settings.get('risk_pct', 1)}% a trade · "
                f"{settings.get('appetite', 'medium')} appetite · {settings.get('max_positions', 5)} positions", style=PAPER)
    if loading:
        text.append("   scanning…", style=GOLD)
    elif data and data.get("generated_at"):
        text.append(f"   {data.get('session_label') or ''} · scanned {ago(data['generated_at'])}", style=MUTED)
    return text


def render_detail(idea: dict | None, data: dict | None, quote: dict | None) -> Group:
    if not data:
        return Group(Text(""))
    if not idea:
        lines = [Text(str(data.get("summary") or "No setups pass the filters right now."), style=PAPER)]
        if data.get("disclaimer"):
            lines.append(Text(str(data["disclaimer"]), style=MUTED))
        return Group(*lines)
    lines = []
    head = Text()
    head.append(f"{idea.get('name') or display_symbol(idea.get('symbol'))}", style=f"bold {PAPER}")
    head.append(f"  {idea.get('setup', '')}", style=GOLD)
    if idea.get("industry"):
        head.append(f"  · {idea['industry']}", style=MUTED)
    track = track_idea(idea, quote)
    if track:
        head.append(f"   live {num(track['ltp'])} · {track['label']}", style=UP if track["key"] in ("active", "target") else DOWN if track["key"] == "stopped" else MUTED)
    lines.append(head)
    if idea.get("entry_note"):
        lines.append(Text(str(idea["entry_note"]) + (f" · exit by {idea['time_exit']}" if idea.get("time_exit") else ""), style=PAPER))
    for reason in (idea.get("reasons") or [])[:4]:
        lines.append(Text(f"+ {reason}", style=UP))
    for risk in (idea.get("risks") or [])[:3]:
        lines.append(Text(f"! {risk}", style=GOLD))
    if idea.get("size_note"):
        lines.append(Text(str(idea["size_note"]), style=MUTED))
    lines.append(Text("Enter open chart · w watch · a ask tiberius AI", style=MUTED))
    return Group(*lines)


class DeskView(Vertical):
    class IdeaAction(Message):
        def __init__(self, action: str, idea: dict) -> None:
            self.action = action
            self.idea = idea
            super().__init__()

    BINDINGS = [
        Binding("i", "horizon('intraday')", "Intraday"),
        Binding("s", "horizon('swing')", "Swing"),
        Binding("p", "horizon('positional')", "Positional"),
        Binding("l", "horizon('longterm')", "Long term"),
        Binding("e", "edit", "Edit risk"),
        Binding("r", "rescan", "Rescan"),
        Binding("w", "idea('watch')", "Watch", show=False),
        Binding("a", "idea('ask')", "Ask AI", show=False),
    ]

    COLUMNS = [("#", 2), ("Stock", 20), ("Setup", 20), ("Side", 4), ("Entry", 9), ("Stop", 9), ("Targets", 19), ("R:R", 4),
               ("Qty", 5), ("Capital", 10), ("Conf", 4), ("Live", 34)]

    def __init__(self, **kwargs):
        super().__init__(id="desk-view", **kwargs)
        self.data: dict | None = None
        self.state: dict | None = None
        self.horizon = "intraday"
        self.settings: dict = {}
        self.loading = False
        self.quotes: dict = {}

    def compose(self):
        yield Static("", id="desk-market")
        yield Static("", id="desk-head")
        yield DataTable(id="desk-table", cursor_type="row", zebra_stripes=False)
        with VerticalScroll(id="desk-detail"):
            yield Static("", id="desk-detail-body")

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        for label, width in self.COLUMNS:
            table.add_column(label, key=label, width=width)
        self.render_all()

    @property
    def ideas(self) -> list[dict]:
        return list((self.data or {}).get("ideas") or [])

    def selected_idea(self) -> dict | None:
        table = self.query_one(DataTable)
        ideas = self.ideas
        if not ideas or table.cursor_row is None or table.cursor_row >= len(ideas):
            return None
        return ideas[table.cursor_row]

    def render_all(self) -> None:
        self.query_one("#desk-market", Static).update(render_market(self.state, self.horizon, self.size.width, self.size.height < 36))
        self.query_one("#desk-head", Static).update(render_head(self.data, self.horizon, self.settings, self.loading))
        self._fill_table()
        self._render_detail()

    def _live_cell(self, idea: dict) -> Text:
        track = track_idea(idea, self.quotes.get(idea.get("symbol")))
        if idea.get("stop") is None:
            q = self.quotes.get(idea.get("symbol")) or {}
            return Text(f"{num(q.get('ltp'))} {signed(q.get('change_pct'), 2, '%')}" if q.get("ltp") else "", style=tone(q.get("change_pct")))
        if not track:
            return Text("")
        style = UP if track["key"] in ("active", "target") else DOWN if track["key"] == "stopped" else MUTED
        pnl = f" {signed(track['pnl'], 2, '%')}" if track["pnl"] is not None else ""
        return Text(f"{num(track['ltp'])} {track['label']}{pnl}", style=style)

    def _fill_table(self) -> None:
        table = self.query_one(DataTable)
        cursor = table.cursor_row
        table.clear()
        for i, idea in enumerate(self.ideas, 1):
            short = idea.get("side") == "short"
            targets = " / ".join(num(t) for t in idea.get("targets") or []) or "-"
            table.add_row(
                str(i),
                Text(str(idea.get("name") or display_symbol(idea.get("symbol")))[:20], style=PAPER),
                Text(str(idea.get("setup") or "")[:20], style=GOLD),
                Text("Sell" if short else "Buy", style=DOWN if short else UP),
                num(idea.get("entry")), num(idea.get("stop")), targets,
                f"{idea['rr']:.1f}" if isinstance(idea.get("rr"), (int, float)) else "-",
                str(idea.get("qty") or "-"), inr(idea.get("capital")) if idea.get("capital") else "-",
                f"{idea.get('confidence', '-')}", self._live_cell(idea),
                key=str(idea.get("symbol")) + str(i),
            )
        if self.ideas:
            table.move_cursor(row=min(cursor or 0, len(self.ideas) - 1))

    def _render_detail(self) -> None:
        idea = self.selected_idea()
        quote = self.quotes.get(idea.get("symbol")) if idea else None
        self.query_one("#desk-detail-body", Static).update(render_detail(idea, self.data, quote))

    def update_quotes(self, quotes: dict) -> None:
        self.quotes = quotes
        table = self.query_one(DataTable)
        for i, idea in enumerate(self.ideas, 1):
            key = str(idea.get("symbol")) + str(i)
            if key in table.rows:
                table.update_cell(key, "Live", self._live_cell(idea))
        self._render_detail()

    def on_resize(self) -> None:
        if self.state:
            self.query_one("#desk-market", Static).update(render_market(self.state, self.horizon, self.size.width, self.size.height < 36))

    def set_state(self, state: dict | None) -> None:
        if state:
            self.state = state
            self.query_one("#desk-market", Static).update(render_market(self.state, self.horizon, self.size.width, self.size.height < 36))

    def set_data(self, data: dict | None) -> None:
        self.data = data
        self.loading = False
        self.render_all()

    def set_loading(self, loading: bool) -> None:
        self.loading = loading
        self.query_one("#desk-head", Static).update(render_head(self.data, self.horizon, self.settings, self.loading))

    def action_horizon(self, horizon: str) -> None:
        self.app.set_horizon(horizon)

    def action_edit(self) -> None:
        self.app.edit_desk_settings()

    def action_rescan(self) -> None:
        self.app.load_desk(force=True)

    def action_idea(self, action: str) -> None:
        idea = self.selected_idea()
        if idea:
            self.post_message(self.IdeaAction(action, idea))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self._render_detail()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        idea = self.selected_idea()
        if idea:
            self.post_message(self.IdeaAction("chart", idea))
