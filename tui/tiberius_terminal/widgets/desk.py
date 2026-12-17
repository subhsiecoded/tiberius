from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import DataTable, Static

from ..explain import idea_plain, regime_reading, term_text
from ..fmt import DIM, DOWN, GOLD, MUTED, PAPER, UP, ago, bar, display_symbol, inr, num, signed, to_float, tone

HORIZONS = [("intraday", "Intraday"), ("swing", "Swing"), ("positional", "Positional"), ("longterm", "Long term")]
HORIZON_LABEL = dict(HORIZONS)
SORTS = [("rank", "tiberius rank"), ("score", "best score"), ("conf", "confidence"), ("rr", "risk:reward"), ("name", "name")]
SIDES = [("all", "all"), ("long", "buys"), ("short", "sells")]
VERDICTS = {"edge": ("edge", UP), "weak_edge": ("weak edge", GOLD), "no_edge": ("no edge", DOWN),
            "insufficient_history": ("too little history", MUTED)}


def idea_score(idea: dict) -> float:
    conf = to_float(idea.get("confidence")) or 40
    rr = to_float(idea.get("rr"))
    return conf * (0.6 + 0.4 * min(rr, 3) / 3) if rr else conf * 0.8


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


def render_market(state: dict | None, horizon: str, width: int = 100, compact: bool = False, explain: bool = False) -> Group:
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
        comps.add_row(term_text(str(c.get("label", ""))), Text(b, style=color), Text(signed(c.get("score"), 0), style=tone(c.get("score"))),
                      Text(str(c.get("note", "")), style=MUTED))
    stats = Text()
    idx = {i.get("label"): i for i in state.get("indices") or []}
    for name in ("Nifty 50", "Nifty Bank", "Sensex", "India VIX"):
        row = idx.get(name)
        if row:
            stats.append_text(term_text(f"{name} "))
            stats.append(f"{num(row.get('ltp'))} ", style=PAPER)
            stats.append(f"{signed(row.get('change_pct'), 2, '%')}   ", style=tone(-row["change_pct"] if name == "India VIX" and row.get("change_pct") is not None else row.get("change_pct")))
    breadth = state.get("breadth") or {}
    if breadth.get("total"):
        stats.append_text(term_text("Breadth ", PAPER, "breadth"))
        stats.append(f"{breadth.get('advancers', 0):,}↑ {breadth.get('decliners', 0):,}↓   ", style=PAPER)
    deriv = (state.get("derivatives") or {}).get("nifty") or {}
    if deriv.get("pcr_oi") is not None:
        stats.append_text(term_text("PCR ", PAPER))
        stats.append(f"{num(deriv.get('pcr_oi'))}   ", style=PAPER)
    flows = state.get("flows") or {}
    if (flows.get("fii") or {}).get("net_cr") is not None:
        fii = flows["fii"]["net_cr"]
        stats.append_text(term_text("FII "))
        stats.append(f"{signed(fii, 0)} cr", style=tone(fii))
    industries = state.get("industries") or []
    half = min(4, len(industries) // 2)
    rotation = Text()
    if half:
        rotation.append_text(term_text("Leading ", key="rotation"))
        rotation.append(", ".join(f"{g['industry']} {signed(g.get('median_change_pct'), 2, '%')}" for g in industries[:half]), style=UP)
        rotation.append_text(term_text("   Lagging ", key="rotation"))
        rotation.append(", ".join(f"{g['industry']} {signed(g.get('median_change_pct'), 2, '%')}" for g in industries[-half:][::-1]), style=DOWN)
    extra = []
    if explain:
        hit = regime_reading(regime)
        if hit:
            line = Text()
            line.append("ⓘ ", style=UP if hit[1] == "good" else DOWN if hit[1] == "bad" else GOLD)
            line.append(hit[0] + ".", style=PAPER)
            extra.append(line)
    if compact:
        return Group(head, stats, rotation, play, *extra)
    return Group(head, meta, stats, narrative, rotation, play, *extra, comps)


def render_model(status: dict | None) -> Text:
    line = Text(no_wrap=True, overflow="ellipsis")
    line.append_text(term_text("Quant model ", f"bold {PAPER}", "quant_model"))
    horizons = (status or {}).get("horizons") or {}
    if not horizons:
        line.append("report card loads with the advisor", style=MUTED)
        return line
    best = None
    for h in ("5", "10", "20"):
        record = (horizons.get(h) or {}).get("track_record") or {}
        verdict = record.get("verdict") or "insufficient_history"
        label, color = VERDICTS.get(verdict, (verdict, MUTED))
        line.append(f" {h}d ", style=MUTED)
        line.append("● " if verdict in ("edge", "weak_edge") else "○ ", style=color)
        line.append(label, style=f"bold {color}" if verdict == "edge" else color)
        if verdict in ("edge", "weak_edge") and (best is None or (record.get("ic_t_stat") or 0) > (best[1].get("ic_t_stat") or 0)):
            best = (h, record)
    if best:
        h, r = best
        line.append("   best ", style=DIM)
        line.append_text(term_text(f"{h}d IC ", MUTED, "edge"))
        line.append(f"{num(r.get('mean_rank_ic'), 3)} ", style=PAPER)
        line.append_text(term_text("t ", MUTED, "edge"))
        line.append(f"{num(r.get('ic_t_stat'), 1)} ", style=PAPER)
        line.append_text(term_text("hit ", MUTED, "hit_rate"))
        line.append(f"{(to_float(r.get('top_pick_hit_rate')) or 0) * 100:.0f}%", style=PAPER)
    else:
        line.append("   no proven edge: model doesn't drive picks", style=MUTED)
    return line


def render_head(data: dict | None, horizon: str, settings: dict, loading: bool, mode: str = "horizon", sort: str = "rank",
                side: str = "all", model: dict | None = None) -> Group:
    tabs = Text()
    for key, label in HORIZONS:
        active = mode == "horizon" and key == horizon
        tabs.append(f" {label} ", style=f"bold #000000 on {GOLD}" if active else MUTED)
        tabs.append(" ")
    tabs.append(" ★ Best of all ", style=f"bold #000000 on {GOLD}" if mode == "best" else MUTED)
    tabs.append("   i/s/p/l/b view · o sort · f side · m how · e edit · r rescan", style=DIM)
    line2 = Text()
    line2.append_text(term_text("Capital ", MUTED, "position_size"))
    line2.append(f"{inr(settings.get('capital', 100000))}", style=PAPER)
    line2.append_text(term_text(" · risk ", MUTED, "position_size"))
    line2.append(f"{settings.get('risk_pct', 1)}% a trade · {settings.get('appetite', 'medium')} appetite · {settings.get('max_positions', 5)} positions",
                 style=PAPER)
    line2.append(f"   sorted by {dict(SORTS)[sort]}" + ("" if side == "all" else f" · {dict(SIDES)[side]} only"), style=DIM)
    if loading:
        line2.append("   scanning…", style=GOLD)
    elif data and data.get("generated_at"):
        line2.append(f"   {data.get('session_label') or ''} · scanned {ago(data['generated_at'])}", style=MUTED)
        if data.get("stale"):
            line2.append("  (showing the last good scan)", style=GOLD)
    lines = [tabs, line2, render_model(model)]
    exposure = (data or {}).get("exposure") or {}
    if mode == "horizon" and exposure.get("positions"):
        cap = to_float(settings.get("capital")) or 0
        line = Text(no_wrap=True, overflow="ellipsis")
        line.append_text(term_text("Exposure ", MUTED, "exposure"))
        line.append(f"top {exposure['positions']}: {inr(exposure.get('capital'))} invested", style=PAPER)
        if exposure.get("risk"):
            line.append(f" · {inr(exposure['risk'])} at risk", style=PAPER)
            if cap:
                line.append(f" ({100 * exposure['risk'] / cap:.1f}% of capital)", style=MUTED)
        if exposure.get("slots_note"):
            line.append(f" · {exposure['slots_note']}", style=GOLD)
        lines.append(line)
    plan = (data or {}).get("plan")
    if mode == "horizon" and plan and plan.get("note"):
        line = Text()
        line.append_text(term_text("Plan ", f"bold {GOLD}", "core_satellite"))
        line.append(str(plan["note"]), style=PAPER)
        lines.append(line)
    return Group(*lines)


def render_detail(idea: dict | None, data: dict | None, quote: dict | None, show_method: bool = False, explain: bool = True) -> Group:
    if not data:
        return Group(Text(""))
    method = [str(m) for m in data.get("method") or []]
    if not idea or show_method:
        lines = []
        if not idea:
            lines.append(Text(str(data.get("summary") or "No setups pass the filters right now."), style=PAPER))
        if method:
            lines.append(Text("How this scan works", style=f"bold {GOLD}"))
            lines += [Text(f"{i}. {m}", style=MUTED) for i, m in enumerate(method, 1)]
        if data.get("disclaimer"):
            lines.append(Text(str(data["disclaimer"]), style=DIM))
        if idea:
            lines.append(Text("press m to go back to the idea", style=DIM))
        return Group(*lines)
    lines = []
    head = Text()
    head.append(f"{idea.get('name') or display_symbol(idea.get('symbol'))}", style=f"bold {PAPER}")
    if idea.get("_horizon"):
        head.append(f"  {HORIZON_LABEL.get(idea['_horizon'], idea['_horizon'])}", style=f"bold {GOLD}")
    head.append(f"  {idea.get('setup', '')}", style=GOLD)
    if idea.get("industry"):
        head.append(f"  · {idea['industry']}", style=MUTED)
    track = track_idea(idea, quote)
    if track:
        head.append(f"   live {num(track['ltp'])} · {track['label']}", style=UP if track["key"] in ("active", "target") else DOWN if track["key"] == "stopped" else MUTED)
    lines.append(head)
    facts = Text()
    conf = to_float(idea.get("confidence"))
    if conf is not None:
        facts.append_text(term_text("Confidence ", MUTED, "confidence"))
        facts.append("█" * round(conf / 10), style=UP if conf >= 60 else GOLD)
        facts.append("░" * (10 - round(conf / 10)), style=DIM)
        facts.append(f" {conf:.0f}   ", style=PAPER)
    if idea.get("risk_amount"):
        facts.append_text(term_text("Risk ", MUTED, "position_size"))
        facts.append(f"{inr(idea['risk_amount'])}   ", style=PAPER)
    if idea.get("weight_pct"):
        facts.append(f"{idea['weight_pct']}% of capital   ", style=MUTED)
    metrics = idea.get("metrics") or {}
    for key, label, fmt in (("rvol", "Rel volume", lambda v: f"{v:.1f}x"), ("vs_vwap_pct", "vs VWAP", lambda v: signed(v, 2, "%")),
                            ("gap_pct", "Gap", lambda v: signed(v, 1, "%")), ("range_position", "In day range", lambda v: f"{v * 100:.0f}%")):
        if to_float(metrics.get(key)) is not None:
            facts.append_text(term_text(f"{label} ", MUTED))
            facts.append(f"{fmt(float(metrics[key]))}   ", style=PAPER)
    if facts.plain:
        lines.append(facts)
    if explain:
        plain = idea_plain(idea)
        if plain is not None:
            lines.append(plain)
    elif idea.get("entry_note"):
        lines.append(Text(str(idea["entry_note"]) + (f" · exit by {idea['time_exit']}" if idea.get("time_exit") else ""), style=PAPER))
    for reason in (idea.get("reasons") or [])[:4]:
        lines.append(Text(f"+ {reason}", style=UP))
    for risk in (idea.get("risks") or [])[:3]:
        lines.append(Text(f"! {risk}", style=GOLD))
    if idea.get("size_note"):
        lines.append(Text(str(idea["size_note"]), style=MUTED))
    lines.append(Text("Enter chart · d full stock page · w watch · a ask tiberius AI · m how the scan works", style=DIM))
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
        Binding("b", "best", "Best of all"),
        Binding("o", "sort", "Sort"),
        Binding("f", "side", "Buys/sells", show=False),
        Binding("m", "method", "How", show=False),
        Binding("e", "edit", "Edit risk"),
        Binding("r", "rescan", "Rescan"),
        Binding("w", "idea('watch')", "Watch", show=False),
        Binding("a", "idea('ask')", "Ask AI", show=False),
        Binding("d", "idea('stock')", "Stock page", show=False),
    ]

    COLUMNS = [("#", 2), ("Stock", 20), ("Setup", 24), ("Side", 4), ("Entry", 9), ("Stop", 9), ("Targets", 19), ("R:R", 4),
               ("Qty", 5), ("Capital", 10), ("Conf", 9), ("Live", 30)]

    def __init__(self, **kwargs):
        super().__init__(id="desk-view", **kwargs)
        self.data: dict | None = None
        self.state: dict | None = None
        self.horizon = "intraday"
        self.settings: dict = {}
        self.loading = False
        self.quotes: dict = {}
        self.mode = "horizon"
        self.best: dict[str, dict] = {}
        self.sort = "rank"
        self.side = "all"
        self.show_method = False
        self.model: dict | None = None
        self.explain = True

    def compose(self):
        yield Static("", id="desk-market")
        yield Static("", id="desk-head")
        yield DataTable(id="desk-table", cursor_type="row", zebra_stripes=False)
        with VerticalScroll(id="desk-detail"):
            yield Static("", id="desk-detail-body")

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        for label, width in self.COLUMNS:
            table.add_column(term_text(label) if label not in ("#", "Stock", "Live") else label, key=label, width=width)
        self.render_all()

    def _raw_ideas(self) -> list[dict]:
        if self.mode == "best":
            out = []
            for key, _ in HORIZONS:
                ideas = sorted((self.best.get(key) or {}).get("ideas") or [], key=idea_score, reverse=True)[:3]
                out += [{**i, "_horizon": key} for i in ideas]
            seen: set = set()
            unique = []
            for idea in sorted(out, key=idea_score, reverse=True):
                if idea.get("symbol") not in seen:
                    seen.add(idea.get("symbol"))
                    unique.append(idea)
            return unique
        return list((self.data or {}).get("ideas") or [])

    @property
    def ideas(self) -> list[dict]:
        ideas = self._raw_ideas()
        if self.side != "all":
            ideas = [i for i in ideas if (i.get("side") or "long") == self.side]
        if self.sort == "score":
            ideas.sort(key=idea_score, reverse=True)
        elif self.sort == "conf":
            ideas.sort(key=lambda i: to_float(i.get("confidence")) or 0, reverse=True)
        elif self.sort == "rr":
            ideas.sort(key=lambda i: to_float(i.get("rr")) or 0, reverse=True)
        elif self.sort == "name":
            ideas.sort(key=lambda i: str(i.get("name") or i.get("symbol") or ""))
        return ideas

    def _data_for(self, idea: dict | None) -> dict | None:
        if self.mode == "best":
            if idea and idea.get("_horizon"):
                return self.best.get(idea["_horizon"])
            return next((d for d in self.best.values() if d), None)
        return self.data

    def selected_idea(self) -> dict | None:
        table = self.query_one(DataTable)
        ideas = self.ideas
        if not ideas or table.cursor_row is None or table.cursor_row >= len(ideas):
            return None
        return ideas[table.cursor_row]

    def _head(self) -> Group:
        data = self._data_for(None) if self.mode == "best" else self.data
        return render_head(data, self.horizon, self.settings, self.loading, self.mode, self.sort, self.side, self.model)

    def render_all(self) -> None:
        self.query_one("#desk-market", Static).update(render_market(self.state, self.horizon, self.size.width, self.size.height < 36, self.explain))
        self.query_one("#desk-head", Static).update(self._head())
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

    @staticmethod
    def _conf_cell(idea: dict) -> Text:
        conf = to_float(idea.get("confidence"))
        if conf is None:
            return Text("-", style=DIM)
        cell = Text()
        filled = round(conf / 20)
        cell.append("▮" * filled, style=UP if conf >= 60 else GOLD)
        cell.append("▯" * (5 - filled), style=DIM)
        cell.append(f" {conf:.0f}", style=PAPER)
        return cell

    def _fill_table(self) -> None:
        table = self.query_one(DataTable)
        cursor = table.cursor_row
        table.clear()
        for i, idea in enumerate(self.ideas, 1):
            short = idea.get("side") == "short"
            targets = " / ".join(num(t) for t in idea.get("targets") or []) or "-"
            setup = str(idea.get("setup") or "")
            if idea.get("_horizon"):
                setup = f"{HORIZON_LABEL.get(idea['_horizon'], '')[:5]} · {setup}"
            table.add_row(
                str(i),
                Text(str(idea.get("name") or display_symbol(idea.get("symbol")))[:20], style=PAPER),
                Text(setup[:24], style=GOLD),
                Text("Sell" if short else "Buy", style=DOWN if short else UP),
                num(idea.get("entry")), num(idea.get("stop")), targets,
                f"{idea['rr']:.1f}" if isinstance(idea.get("rr"), (int, float)) else "-",
                str(idea.get("qty") or "-"), inr(idea.get("capital")) if idea.get("capital") else "-",
                self._conf_cell(idea), self._live_cell(idea),
                key=str(idea.get("symbol")) + str(idea.get("_horizon") or "") + str(i),
            )
        if self.ideas:
            table.move_cursor(row=min(cursor or 0, len(self.ideas) - 1))

    def _render_detail(self) -> None:
        idea = self.selected_idea()
        quote = self.quotes.get(idea.get("symbol")) if idea else None
        self.query_one("#desk-detail-body", Static).update(render_detail(idea, self._data_for(idea), quote, self.show_method, self.explain))

    def update_quotes(self, quotes: dict) -> None:
        self.quotes = quotes
        table = self.query_one(DataTable)
        for i, idea in enumerate(self.ideas, 1):
            key = str(idea.get("symbol")) + str(idea.get("_horizon") or "") + str(i)
            if key in table.rows:
                table.update_cell(key, "Live", self._live_cell(idea))
        self._render_detail()

    def on_resize(self) -> None:
        if self.state:
            self.query_one("#desk-market", Static).update(render_market(self.state, self.horizon, self.size.width, self.size.height < 36, self.explain))

    def set_state(self, state: dict | None) -> None:
        if state:
            self.state = state
            self.query_one("#desk-market", Static).update(render_market(self.state, self.horizon, self.size.width, self.size.height < 36, self.explain))

    def set_model(self, status: dict | None) -> None:
        if isinstance(status, dict) and status.get("horizons"):
            self.model = status
            self.query_one("#desk-head", Static).update(self._head())

    def set_explain(self, on: bool) -> None:
        self.explain = on
        self.render_all()

    def set_data(self, data: dict | None) -> None:
        self.data = data
        self.mode = "horizon"
        self.loading = False
        self.render_all()

    def set_best(self, results: dict[str, dict]) -> None:
        self.best = {k: v for k, v in results.items() if isinstance(v, dict)}
        self.mode = "best"
        self.loading = False
        self.render_all()

    def set_loading(self, loading: bool) -> None:
        self.loading = loading
        self.query_one("#desk-head", Static).update(self._head())

    def action_horizon(self, horizon: str) -> None:
        self.app.set_horizon(horizon)

    def action_best(self) -> None:
        self.app.load_best()

    def action_sort(self) -> None:
        keys = [k for k, _ in SORTS]
        self.sort = keys[(keys.index(self.sort) + 1) % len(keys)]
        self.render_all()
        self.app.feedback(f"Advisor sorted by {dict(SORTS)[self.sort]} · o to change")

    def action_side(self) -> None:
        keys = [k for k, _ in SIDES]
        self.side = keys[(keys.index(self.side) + 1) % len(keys)]
        self.render_all()
        self.app.feedback(f"Showing {dict(SIDES)[self.side]} · f to change")

    def action_method(self) -> None:
        self.show_method = not self.show_method
        self._render_detail()

    def action_edit(self) -> None:
        self.app.edit_desk_settings()

    def action_rescan(self) -> None:
        if self.mode == "best":
            self.app.load_best()
        else:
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
