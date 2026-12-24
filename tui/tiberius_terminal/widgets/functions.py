from datetime import datetime, timezone

from rich import box
from rich.console import Group
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from .. import functions as fn
from ..fmt import DIM, DOWN, GOLD, MUTED, PAPER, SECONDARY, UP, WHITE, display_symbol
from ..plot import line_chart, sparkline


def num(v, d: int = 2) -> str:
    return f"{v:,.{d}f}" if isinstance(v, (int, float)) else "-"


def signed(v, d: int = 2, suffix: str = "%") -> str:
    return f"{v:+,.{d}f}{suffix}" if isinstance(v, (int, float)) else "-"


def rupees(v, d: int = 0) -> str:
    if not isinstance(v, (int, float)):
        return "-"
    return f"{'-' if v < 0 else ''}₹{abs(v):,.{d}f}"


def color(v) -> str:
    return UP if isinstance(v, (int, float)) and v > 0 else DOWN if isinstance(v, (int, float)) and v < 0 else PAPER


def tone_color(label: str | None) -> str:
    return UP if label == "positive" else DOWN if label == "negative" else MUTED


def ago(iso: str | None) -> str:
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    m = max(0, int((datetime.now(timezone.utc) - t).total_seconds() // 60))
    return f"{m}m ago" if m < 60 else f"{m // 60}h ago" if m < 1440 else f"{m // 1440}d ago"


def heading(text: str) -> Text:
    return Text(f"\n{text}", style=f"bold {GOLD}")


def table(*cols: str, wide: bool = False) -> Table:
    t = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, header_style=MUTED, expand=wide)
    for c in cols:
        t.add_column(c, overflow="fold")
    return t


def render_tape(tape, args: list[str], limit: int = 120) -> Group:
    rows, order = tape.find(args)
    stats = tape.stats
    head = Text()
    head.append(f"{len(rows):,} of {len(tape.rows):,} stocks", style=PAPER)
    if stats.get("total"):
        head.append(f"   {stats['advancers']:,} up", style=UP)
        head.append(f"  {stats['decliners']:,} down", style=DOWN)
        head.append(f"  {stats['unchanged']:,} flat on NSE", style=MUTED)
    head.append(f"   {'exchange prices' if tape.source == 'exchange' else 'market prices, slower'}", style=MUTED)
    label = {"value": "by traded value", "gainers": "top gainers", "losers": "top losers", "volume": "by volume"}[order]
    head.append(f"   {label}", style=GOLD)
    t = table("Symbol", "Company")
    for name in ("Last", "Change", "Volume", "Value (cr)"):
        t.add_column(name, justify="right", no_wrap=True)
    for symbol, ltp, pct, volume, _ in rows[:limit]:
        meta = Style(color=GOLD, bold=True, meta={"symbol": symbol})
        t.add_row(Text(display_symbol(symbol) + (" BSE" if symbol.endswith(".BO") else ""), style=meta), Text(tape.name(symbol)[:38], style=SECONDARY),
                  Text(num(ltp), style=WHITE), Text(signed(pct), style=color(pct)), Text(f"{volume or 0:,}", style=PAPER),
                  Text(f"{ltp * (volume or 0) / 1e7:,.1f}", style=MUTED))
    note = Text(f"Showing the first {limit}. Narrow it with a name, for example ALL tata." if len(rows) > limit else "Click a symbol to open it.", style=DIM)
    return Group(head, Text(""), t, note)


def story(item: dict) -> Group:
    title = Text(item["title"], style=Style(color=WHITE, bold=True, link=item.get("url"), meta={"url": item.get("url")}))
    parts = [title]
    if item.get("summary"):
        parts.append(Text(item["summary"], style=SECONDARY))
    meta = Text(style=MUTED)
    outlets = item.get("outlets") or [item.get("publisher")]
    meta.append(", ".join(o for o in outlets if o))
    meta.append(f"  ·  {ago(item.get('latest') or item.get('published'))}")
    if item.get("tone") and item["tone"] != "neutral":
        meta.append(f"  ·  {item['tone']} tone", style=tone_color(item["tone"]))
    for s in item.get("symbols") or []:
        meta.append("  ")
        meta.append(s.get("name") or display_symbol(s["symbol"]), style=Style(color=GOLD, underline=True, meta={"symbol": s["symbol"]}))
    parts.append(meta)
    parts.append(Text(""))
    return Group(*parts)


def render_top(p: dict) -> Group:
    head = Text(f"{p.get('items_scanned', 0)} stories from {', '.join(p.get('outlets') or [])}. Click a headline to open it, a company to open its page.\n", style=MUTED)
    stories = [story(s) for s in p.get("stories") or []]
    return Group(head, *(stories or [Text("No stories in this window yet.", style=MUTED)]))


def render_trends(p: dict) -> Group:
    t = table("Company", "Stories", "Outlets", "vs before", "Tone", "Latest headline", wide=True)
    for r in p.get("companies") or []:
        name = Text(r["name"], style=Style(color=WHITE, meta={"symbol": r["symbol"]}))
        change = f"{r['change']:.1f}x" if r.get("change") else ("new" if r.get("previous_rate") == 0 else "-")
        t.add_row(name, str(r["stories"]), str(r["outlets"]), change,
                  Text(f"{r['tone_label']} ({r['positive']}+/{r['negative']}-)", style=tone_color(r["tone_label"])),
                  Text(r["latest"]["title"], style=Style(color=SECONDARY, link=r["latest"]["url"], meta={"url": r["latest"]["url"]})))
    topics = table("Topic", "Stories", "Tone", "Latest")
    for r in p.get("topics") or []:
        topics.add_row(r["topic"], str(r["stories"]), Text(r["tone_label"], style=tone_color(r["tone_label"])), Text(r["latest"], style=MUTED))
    return Group(Text(f"{p.get('items_scanned', 0)} stories scanned", style=MUTED), t, heading("Topics"), topics,
                 Text("\n" + (p.get("method") or ""), style=DIM))


def render_company(p: dict) -> Group:
    items = p.get("items") or []
    head = Text(f"{p.get('name') or display_symbol(p.get('symbol'))}\n", style=f"bold {WHITE}")
    return Group(head, *([story(i) for i in items] or [Text("No recent stories found.", style=MUTED)]))


def kv(rows: list[tuple[str, object]]) -> Table:
    t = Table(box=None, show_header=False, pad_edge=False)
    t.add_column(style=MUTED)
    t.add_column()
    for k, v in rows:
        t.add_row(k, v if isinstance(v, Text) else Text(str(v), style=PAPER))
    return t


def render_brief(b: dict) -> Group:
    parts = [Text(f"{(b.get('market_status') or {}).get('label') or b.get('session') or ''} · {b.get('date')}", style=MUTED)]
    if (b.get("regime") or {}).get("headline"):
        parts.append(Text(b["regime"]["headline"], style=f"bold {WHITE}"))
    if b.get("narrative"):
        parts.append(Text(b["narrative"], style=SECONDARY))
    parts.append(heading("What to watch"))
    parts += [Text(f"• {w}", style=PAPER) for w in b.get("watch") or []] or [Text("Nothing flagged.", style=MUTED)]
    idx = table("Index", "Level", "Change")
    for i in b.get("indices") or []:
        idx.add_row(i.get("label", ""), num(i.get("ltp")), Text(signed(i.get("change_pct")), style=color(i.get("change_pct"))))
    glob = table("Global", "Level", "Change")
    for g in b.get("global") or []:
        glob.add_row(g.get("label", ""), num(g.get("ltp")), Text(signed(g.get("change_pct")), style=color(g.get("change_pct"))))
    parts += [heading("Indices"), idx, heading("Global cues"), glob]
    flows, nifty = b.get("flows") or {}, (b.get("derivatives") or {}).get("nifty") or {}
    rows = []
    for key, label in (("fii", "FII net (cash)"), ("dii", "DII net (cash)")):
        net = (flows.get(key) or {}).get("net_cr")
        if net is not None:
            rows.append((label, Text(f"{rupees(net)} cr", style=color(net))))
    if flows.get("date"):
        rows.append(("Flows date", flows["date"]))
    if nifty:
        rows += [("Nifty expiry", f"{nifty.get('expiry')} ({nifty.get('days_to_expiry')} days)"), ("Put-call ratio", num(nifty.get("pcr_oi"))),
                 ("Max pain", num(nifty.get("max_pain"), 0)), ("Call wall / put wall", f"{num(nifty.get('resistance_call_oi'), 0)} / {num(nifty.get('support_put_oi'), 0)}")]
    if rows:
        parts += [heading("Money and options"), kv(rows)]
    parts.append(heading("Top stories"))
    parts += [story(s) for s in b.get("stories") or []]
    if b.get("trending"):
        tr = table("Most covered", "Stories", "Tone")
        for t in b["trending"]:
            tr.add_row(Text(t["name"], style=Style(color=WHITE, meta={"symbol": t["symbol"]})), str(t["stories"]), Text(t["tone_label"], style=tone_color(t["tone_label"])))
        parts.append(tr)
    if b.get("ipos"):
        ip = table("IPO", "Status", "Price band")
        for i in b["ipos"]:
            band = f"₹{num(i.get('price_low'), 0)}-{num(i.get('price_high'), 0)}" if i.get("price_high") else i.get("segment", "")
            ip.add_row(i["name"], i.get("status", ""), band)
        parts += [heading("IPOs"), ip]
    return Group(*parts)


def matrix(data: dict) -> Table:
    syms = data.get("symbols") or []
    t = table("", *[display_symbol(s) for s in syms])
    for i, a in enumerate(syms):
        row = [display_symbol(a)]
        for j, v in enumerate(data["matrix"][i]):
            style = MUTED if i == j or v is None else (UP if v >= 0.5 else DOWN if v <= -0.2 else PAPER)
            row.append(Text("-" if v is None else f"{v:.2f}", style=style))
        t.add_row(*row)
    return t


def render_compare(d: dict, width: int = 100) -> Group:
    t = table("Symbol", "Trend", "Return", "CAGR", "Volatility", "Max drawdown", "Best day", "Worst day", wide=True)
    for r in d.get("rows") or []:
        pts = [p[1] for p in d["series"].get(r["symbol"], [])]
        t.add_row(Text(display_symbol(r["symbol"]), style=f"bold {WHITE}"), sparkline(pts, 18),
                  Text(signed(r["return_pct"]), style=color(r["return_pct"])), Text(signed(r["cagr_pct"]), style=color(r["cagr_pct"])),
                  f"{num(r['vol_pct'])}%", Text(f"{num(r['max_drawdown']['pct'])}%", style=DOWN),
                  Text(signed(r["best_day_pct"]), style=UP), Text(signed(r["worst_day_pct"]), style=DOWN))
    return Group(Text(f"{d.get('from')} to {d.get('to')} · {d.get('days')} trading days · rebased to 100", style=MUTED), t,
                 heading("Correlation of daily returns"), matrix(d.get("correlation") or {}),
                 Text("\nSplit-adjusted closes; dividends not included. Volatility annualised from daily returns.", style=DIM))


def render_backtest(d: dict, width: int = 100) -> Group:
    s, bh = d["stats"], d["buy_hold"]
    eq = [p[1] for p in d.get("equity") or []]
    chart = line_chart(eq, max(40, width - 4), 10, ref=d.get("capital"))
    comp = table("", "Strategy", "Buy and hold")
    for label, a, b in (("Total return", signed(s["return_pct"]), signed(bh["return_pct"])), ("CAGR", signed(s["cagr_pct"]), signed(bh["cagr_pct"])),
                        ("Volatility", f"{num(s['vol_pct'])}%", f"{num(bh['vol_pct'])}%"), ("Sharpe (0% risk-free)", num(s["sharpe"]), num(bh["sharpe"])),
                        ("Sortino", num(s["sortino"]), num(bh["sortino"])), ("Max drawdown", f"{num(s['max_drawdown']['pct'])}%", f"{num(bh['max_drawdown']['pct'])}%"),
                        ("Final value", rupees(s["final_value"]), rupees(bh["final_value"]))):
        comp.add_row(label, a, b)
    trade_rows = [("Trades", s["trades"]), ("Win rate", f"{num(s['win_rate_pct'], 1)}%" if s["win_rate_pct"] is not None else "-"),
                  ("Average trade", Text(signed(s["avg_trade_pct"]), style=color(s["avg_trade_pct"]))),
                  ("Average win / loss", f"{signed(s['avg_win_pct'])} / {signed(s['avg_loss_pct'])}"), ("Profit factor", num(s["profit_factor"])),
                  ("Average days held", num(s["avg_days_held"], 1)), ("Time in the market", f"{num(s['exposure_pct'], 1)}%")]
    if d.get("open_trade"):
        o = d["open_trade"]
        trade_rows.append(("Open trade", f"since {o['entry']} at {num(o['entry_px'])}, {signed(o['return_pct'])}"))
    trades = table("Entry", "Exit", "Buy", "Sell", "Return", "Days")
    for t in list(reversed(d.get("trades") or []))[:12]:
        trades.add_row(t["entry"], t["exit"], num(t["entry_px"]), num(t["exit_px"]), Text(signed(t["return_pct"]), style=color(t["return_pct"])), str(t["days"]))
    return Group(Text(f"{display_symbol(d['symbol'])} · {d['description']} · {d['from']} to {d['to']} · cost {d['cost_pct_per_side']}% per side", style=MUTED),
                 Text("Strategy equity (dotted line = starting capital)", style=SECONDARY), *chart,
                 Text("Buy and hold  ", style=SECONDARY) + sparkline([p[1] for p in d.get("benchmark") or []], max(20, width - 20)),
                 comp, kv(trade_rows), heading("Latest trades"), trades, Text("\n" + d["method"] + " Past results do not predict future returns.", style=DIM))


def render_portfolio(d: dict, width: int = 100) -> Group:
    sm, r = d["summary"], d.get("risk") or {}
    kpis = Text()
    for label, value, c in (("Value", rupees(sm["value"]), WHITE), ("P&L", f"{rupees(sm['pnl'])} ({signed(sm['pnl_pct'])})", color(sm["pnl"])),
                            ("Today", rupees(sm["day_pnl"]), color(sm["day_pnl"]))):
        kpis.append(f"{label} ", style=MUTED)
        kpis.append(f"{value}    ", style=f"bold {c}")
    if r.get("available"):
        kpis.append("Beta ", style=MUTED)
        kpis.append(f"{num(r['beta'])}    ", style=f"bold {WHITE}")
        kpis.append("Volatility ", style=MUTED)
        kpis.append(f"{num(r['vol_pct'])}%    ", style=f"bold {WHITE}")
        kpis.append("1-day VaR 95% ", style=MUTED)
        kpis.append(rupees(r["var_95"]["amount"]), style=f"bold {WHITE}")
    h = table("Holding", "Qty", "Avg", "Price", "Value", "Weight", "P&L", "Today", wide=True)
    for x in d["holdings"]:
        h.add_row(Text(display_symbol(x["symbol"]), style=Style(color=WHITE, bold=True, meta={"symbol": x["symbol"]})), num(x["qty"], 0), num(x["avg"]),
                  num(x["ltp"]), rupees(x["value"]), f"{num(x['weight_pct'], 1)}%",
                  Text(f"{rupees(x['pnl'])} {signed(x['pnl_pct'])}", style=color(x["pnl"])), Text(rupees(x["day_pnl"]), style=color(x["day_pnl"])))
    parts = [kpis, h]
    if d.get("missing"):
        parts.append(Text(f"No price for {', '.join(display_symbol(m) for m in d['missing'])}; left out of totals.", style=DOWN))
    if r.get("available"):
        series = [p[1] for p in r["series"]]
        parts += [Text(f"\nYour holdings rebased to 100 ({r['from']} to {r['to']})", style=SECONDARY), *line_chart(series, max(40, width - 4), 8, ref=100),
                  Text(f"{r['benchmark']}  ", style=SECONDARY) + sparkline([p[1] for p in r["benchmark_series"]], max(20, width - 20))]
        risk = [("Value at risk, 1 day 95%", f"{rupees(r['var_95']['amount'])} ({num(r['var_95']['pct'])}%)"),
                ("Value at risk, 1 day 99%", f"{rupees(r['var_99']['amount'])} ({num(r['var_99']['pct'])}%)")]
        if r.get("cvar_95"):
            risk.append(("Average loss on worst 5% of days", f"{rupees(r['cvar_95']['amount'])} ({num(r['cvar_95']['pct'])}%)"))
        risk += [("Max drawdown", f"{num(r['max_drawdown']['pct'])}% ({r['max_drawdown'].get('peak')} to {r['max_drawdown'].get('trough')})"),
                 ("Tracking error", f"{num(r['tracking_error_pct'])}%"), ("Correlation to " + r["benchmark"], num(r["correlation_to_benchmark"])),
                 ("Effective number of holdings", num(sm.get("effective_holdings"), 1))]
        if r.get("worst_day"):
            risk.append(("Worst day", f"{signed(r['worst_day']['pct'])} on {r['worst_day']['to']}"))
        stress = table("Stress test", "Loss", "Change")
        for x in r.get("stress") or []:
            stress.add_row(x["scenario"], Text(rupees(x["amount"]), style=DOWN), Text(signed(x["pct"]), style=DOWN))
        perf = table("", "You", r["benchmark"], "Difference")
        for k, p in (r.get("performance") or {}).items():
            perf.add_row(k, Text(signed(p["portfolio_pct"]), style=color(p["portfolio_pct"])), Text(signed(p["benchmark_pct"]), style=color(p["benchmark_pct"])),
                         Text(signed(p["difference_pct"]), style=color(p["difference_pct"])))
        contrib = table("Holding", "Weight", "Share of risk")
        for x in r.get("risk_contribution") or []:
            contrib.add_row(display_symbol(x["symbol"]), f"{num(x['weight_pct'], 1)}%", f"{num(x['risk_pct'], 1)}%")
        sectors = table("Sector", "Weight")
        for x in d.get("sectors") or []:
            sectors.add_row(x["sector"], f"{num(x['weight_pct'], 1)}%")
        parts += [heading("Risk"), kv(risk), heading("Stress tests"), stress, heading(f"Against {r['benchmark']}"), perf,
                  heading("Where the risk comes from"), contrib, heading("Sectors"), sectors]
        if len(r["correlation"]["symbols"]) > 1:
            parts += [heading("Correlation between holdings"), matrix(r["correlation"])]
    elif r:
        parts.append(Text("Risk figures need at least 60 days of shared price history for every holding.", style=MUTED))
    parts.append(Text("\n" + d.get("method", ""), style=DIM))
    return Group(*parts)


def render_alerts(alerts: list[dict]) -> Group:
    if not alerts:
        return Group(Text("No alerts yet. Type ALRT RELIANCE above 1500, ALRT INFY below 1400 or ALRT ITC move 3.", style=MUTED),
                     Text("Alerts are checked every 15 seconds while tiberius is running.", style=DIM))
    t = table("#", "Alert", "Status", wide=True)
    for i, a in enumerate(alerts, 1):
        status = (Text(f"Triggered {datetime.fromtimestamp(a['fired_at']).strftime('%d %b %H:%M')} at {num(a['fired_price'])}", style=GOLD)
                  if a.get("fired_at") else Text("Watching", style=UP))
        t.add_row(str(i), fn.describe_alert(a, display_symbol), status)
    return Group(t, Text("Remove one with ALRT DEL 2, re-arm with ALRT ON 2, clear all with ALRT CLEAR.", style=MUTED),
                 Text("Alerts compare the latest price with your level, or today's % change with your move size.", style=DIM))


def render_func() -> Group:
    t = table("Code", "Function", "Example", "What it does", wide=True)
    for code, name, _group, usage, about in fn.FUNCTIONS:
        t.add_row(Text(code, style=f"bold {GOLD}"), name, Text(usage, style=SECONDARY), Text(about, style=MUTED))
    extra = Text("\nAlso: F1 market board · F2 advisor · F3 charts · F4 AI · F5 stock page · F6 learn · F7 functions. "
                 "In the portfolio: type PORT ADD HDFCBANK 20 1650, PORT DEL HDFCBANK, PORT CLEAR.", style=MUTED)
    return Group(t, extra)


class FunctionsView(Vertical):
    BINDINGS = [Binding("f8", "focus_input", "Function bar", show=False),
                Binding("escape", "leave_input", "Leave function bar", show=False)]

    def compose(self):
        with Horizontal(id="fn-wrap"):
            yield OptionList(*[Option(f"{code:<7}{name}", id=code) for code, name, *_ in fn.FUNCTIONS], id="fn-list")
            with Vertical(id="fn-main"):
                yield Input(placeholder="Type a function and press Enter, e.g. BT RELIANCE sma 20 50", id="fn-input")
                yield Static(id="fn-title")
                with VerticalScroll(id="fn-body"):
                    yield Static(id="fn-content")

    def action_focus_input(self) -> None:
        self.query_one("#fn-input", Input).focus()

    def action_leave_input(self) -> None:
        self.query_one("#fn-body", VerticalScroll).focus()

    def show(self, code: str, args: list[str], body, note: str = "") -> None:
        meta = next((f for f in fn.FUNCTIONS if f[0] == code), None)
        title = Text()
        title.append(f" {code} ", style=f"bold #000000 on {GOLD}")
        title.append(f"  {meta[1] if meta else ''}", style=f"bold {WHITE}")
        if args:
            title.append(f"  {' '.join(args)}", style=SECONDARY)
        if note:
            title.append(f"    {note}", style=MUTED)
        self.query_one("#fn-title", Static).update(title)
        self.last_body = body
        self.query_one("#fn-content", Static).update(body)
        self.query_one("#fn-body", VerticalScroll).scroll_home(animate=False)
        try:
            self.query_one("#fn-list", OptionList).highlighted = fn.CODES.index(code)
        except ValueError:
            pass

    def loading(self, code: str, args: list[str]) -> None:
        self.show(code, args, Text("Loading…", style=MUTED))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        code = event.option.id
        self.app.run_function(code if code not in ("CN",) else f"CN {getattr(self.app, 'selected', 'RELIANCE.NS')}")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "fn-input":
            return
        event.stop()
        value = event.value.strip()
        event.input.value = ""
        if value:
            self.app.run_function(value)
