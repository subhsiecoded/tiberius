"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import TapePanel from "./tape-panel";
import LineChart, { inrCompact } from "./line-chart";
import { CommandInput } from "../terminal-cursor";
import { displaySymbol } from "../../lib/symbols";
import { FUNCTIONS, STRATEGIES, backtestQuery, describeAlert, holdingsParam, normalizeSymbol, parseAlert, parseBacktest, parseCompare, parseFunction, parseHoldingLine } from "../../lib/functions";

const PORT_KEY = "tiberius.portfolio.v1";

function fmt(v, d = 2) {
    return typeof v === "number" && Number.isFinite(v) ? v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }) : "-";
}
function signed(v, d = 2, suffix = "%") {
    return typeof v === "number" && Number.isFinite(v) ? `${v > 0 ? "+" : ""}${fmt(v, d)}${suffix}` : "-";
}
function rupees(v, d = 0) {
    return typeof v === "number" && Number.isFinite(v) ? `${v < 0 ? "-" : ""}₹${fmt(Math.abs(v), d)}` : "-";
}
function tone(v) {
    return typeof v === "number" && v !== 0 ? (v > 0 ? "positive" : "negative") : "";
}
function ago(iso) {
    const t = Date.parse(iso);
    if (!Number.isFinite(t))
        return "";
    const m = Math.max(0, Math.round((Date.now() - t) / 60000));
    return m < 60 ? `${m}m ago` : m < 1440 ? `${Math.round(m / 60)}h ago` : `${Math.round(m / 1440)}d ago`;
}
function readJson(key, fallback) {
    try {
        const raw = window.localStorage.getItem(key);
        return raw ? JSON.parse(raw) : fallback;
    }
    catch {
        return fallback;
    }
}
function writeJson(key, value) {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    }
    catch {
    }
}

function useLoad(load, path) {
    const [state, setState] = useState({ data: null, error: "", busy: Boolean(path) });
    const seq = useRef(0);
    const run = useCallback(async () => {
        if (!path)
            return;
        const id = ++seq.current;
        setState((s) => ({ ...s, busy: true, error: "" }));
        try {
            const data = await load(path);
            if (id === seq.current)
                setState({ data, error: "", busy: false, at: new Date() });
        }
        catch (error) {
            if (id === seq.current)
                setState((s) => ({ ...s, busy: false, error: error instanceof Error ? error.message : "Request failed" }));
        }
    }, [load, path]);
    useEffect(() => {
        void run();
    }, [run]);
    return { ...state, reload: run };
}

function Status({ state, children }) {
    if (state.busy && !state.data)
        return <div className="fn-empty"><span className="loading-pulse"/> Loading…</div>;
    if (state.error && !state.data)
        return <div className="fn-empty fn-error"><strong>Could not load this</strong><span>{state.error}</span><button type="button" onClick={state.reload}>Try again</button></div>;
    return children;
}

function Stamp({ state, note }) {
    return <div className="fn-stamp">
      {note && <span>{note}</span>}
      {state.at && <span>Updated {state.at.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</span>}
      <button type="button" onClick={state.reload} disabled={state.busy}>{state.busy ? "Refreshing…" : "Refresh"}</button>
    </div>;
}

function Chips({ symbols, onPick }) {
    if (!symbols?.length)
        return null;
    return <span className="fn-chips">{symbols.map((s) => <button key={s.symbol} type="button" onClick={() => onPick(s.symbol)}>{s.name || displaySymbol(s.symbol)}</button>)}</span>;
}

function Story({ item, onPick }) {
    return <article className="fn-story">
      <a href={item.url} target="_blank" rel="noopener noreferrer">{item.title}</a>
      {item.summary && <p>{item.summary}</p>}
      <div className="fn-meta">
        <span>{item.outlets?.length > 1 ? item.outlets.join(", ") : item.publisher}</span>
        <span>{ago(item.latest || item.published)}</span>
        {item.tone && item.tone !== "neutral" && <span className={item.tone === "positive" ? "positive" : "negative"}>{item.tone} tone</span>}
        <Chips symbols={item.symbols} onPick={onPick}/>
      </div>
      {item.also?.length > 0 && <details className="fn-also"><summary>{item.also.length} more {item.also.length === 1 ? "report" : "reports"}</summary>
        {item.also.map((a) => <a key={a.url} href={a.url} target="_blank" rel="noopener noreferrer">{a.publisher}: {a.title}</a>)}
      </details>}
    </article>;
}

function TopPanel({ load, onPick }) {
    const [hours, setHours] = useState(24);
    const state = useLoad(load, `research/news/top?hours=${hours}&limit=25`);
    return <>
      <div className="fn-tools"><span>Window</span>{[6, 24, 72].map((h) => <button key={h} type="button" aria-pressed={hours === h} onClick={() => setHours(h)}>{h}h</button>)}</div>
      <Status state={state}>
        {state.data && <><Stamp state={state} note={`${state.data.items_scanned} stories from ${state.data.outlets.join(", ")}`}/>
          {!state.data.stories.length && <div className="fn-empty">No stories in this window yet.</div>}
          <div className="fn-stories">{state.data.stories.map((s) => <Story key={s.id} item={s} onPick={onPick}/>)}</div></>}
      </Status>
    </>;
}

function BriefPanel({ load, onPick }) {
    const state = useLoad(load, "research/brief");
    const b = state.data;
    return <Status state={state}>
      {b && <><Stamp state={state} note={`${b.market_status?.label || b.session || ""} · ${b.date}`}/>
        {b.regime?.headline && <p className="fn-lede">{b.regime.headline}</p>}
        {b.narrative && <p className="fn-body">{b.narrative}</p>}
        <div className="fn-grid-2">
          <section><h3>What to watch</h3>{b.watch?.length ? <ul className="fn-list">{b.watch.map((w) => <li key={w}>{w}</li>)}</ul> : <div className="fn-empty">Nothing flagged.</div>}</section>
          <section><h3>Indices</h3><table className="fn-table"><tbody>{(b.indices || []).map((i) => <tr key={i.label}><th>{i.label}</th><td>{fmt(i.ltp)}</td><td className={tone(i.change_pct)}>{signed(i.change_pct)}</td></tr>)}</tbody></table></section>
          <section><h3>Global cues</h3><table className="fn-table"><tbody>{(b.global || []).map((g) => <tr key={g.label}><th>{g.label}</th><td>{fmt(g.ltp)}</td><td className={tone(g.change_pct)}>{signed(g.change_pct)}</td></tr>)}</tbody></table></section>
          <section><h3>Money and options</h3><table className="fn-table"><tbody>
            {b.flows?.fii && <tr><th>FII net (cash)</th><td colSpan={2} className={tone(b.flows.fii.net_cr)}>{rupees(b.flows.fii.net_cr)} cr</td></tr>}
            {b.flows?.dii && <tr><th>DII net (cash)</th><td colSpan={2} className={tone(b.flows.dii.net_cr)}>{rupees(b.flows.dii.net_cr)} cr</td></tr>}
            {b.flows?.date && <tr><th>Flows date</th><td colSpan={2}>{b.flows.date}</td></tr>}
            {b.derivatives?.nifty && <>
              <tr><th>Nifty expiry</th><td colSpan={2}>{b.derivatives.nifty.expiry} ({b.derivatives.nifty.days_to_expiry} days)</td></tr>
              <tr><th>Put-call ratio</th><td colSpan={2}>{fmt(b.derivatives.nifty.pcr_oi)}</td></tr>
              <tr><th>Max pain</th><td colSpan={2}>{fmt(b.derivatives.nifty.max_pain, 0)}</td></tr>
              <tr><th>Call wall / put wall</th><td colSpan={2}>{fmt(b.derivatives.nifty.resistance_call_oi, 0)} / {fmt(b.derivatives.nifty.support_put_oi, 0)}</td></tr>
            </>}
          </tbody></table></section>
        </div>
        <section><h3>Top stories</h3><div className="fn-stories">{(b.stories || []).map((s) => <Story key={s.id} item={s} onPick={onPick}/>)}</div></section>
        <div className="fn-grid-2">
          <section><h3>Most covered companies</h3><table className="fn-table"><tbody>{(b.trending || []).map((t) => <tr key={t.symbol}><th><button type="button" className="fn-link" onClick={() => onPick(t.symbol)}>{t.name}</button></th><td>{t.stories} stories</td><td className={t.tone_label === "positive" ? "positive" : t.tone_label === "negative" ? "negative" : ""}>{t.tone_label}</td></tr>)}</tbody></table></section>
          <section><h3>IPOs</h3>{b.ipos?.length ? <table className="fn-table"><tbody>{b.ipos.map((i) => <tr key={i.name}><th>{i.name}</th><td>{i.status}</td><td>{i.price_high ? `₹${fmt(i.price_low, 0)}-${fmt(i.price_high, 0)}` : i.segment}</td></tr>)}</tbody></table> : <div className="fn-empty">No open or upcoming IPOs.</div>}</section>
        </div></>}
    </Status>;
}

function TrendsPanel({ load, onPick }) {
    const [hours, setHours] = useState(24);
    const state = useLoad(load, `research/news/trends?hours=${hours}`);
    const t = state.data;
    return <>
      <div className="fn-tools"><span>Window</span>{[12, 24, 48].map((h) => <button key={h} type="button" aria-pressed={hours === h} onClick={() => setHours(h)}>{h}h</button>)}</div>
      <Status state={state}>
        {t && <><Stamp state={state} note={`${t.items_scanned} stories scanned`}/>
          <div className="fn-table-wrap"><table className="fn-table fn-wide">
            <thead><tr><th>Company</th><th>Stories</th><th>Outlets</th><th>vs before</th><th>Tone</th><th>Latest headline</th></tr></thead>
            <tbody>{t.companies.map((r) => <tr key={r.symbol}>
              <th><button type="button" className="fn-link" onClick={() => onPick(r.symbol)}>{r.name}</button><small>{r.industry}</small></th>
              <td>{r.stories}</td><td>{r.outlets}</td>
              <td>{r.change ? `${fmt(r.change, 1)}x` : r.previous_rate === 0 ? "new" : "-"}</td>
              <td className={r.tone_label === "positive" ? "positive" : r.tone_label === "negative" ? "negative" : ""}>{r.tone_label} ({r.positive}+ / {r.negative}-)</td>
              <td><a href={r.latest.url} target="_blank" rel="noopener noreferrer">{r.latest.title}</a><small>{r.latest.publisher}, {ago(r.latest.published)}</small></td>
            </tr>)}</tbody>
          </table></div>
          {!t.companies.length && <div className="fn-empty">No company names in the news window yet.</div>}
          <section><h3>Topics</h3><table className="fn-table"><tbody>{t.topics.map((r) => <tr key={r.topic}><th>{r.topic}</th><td>{r.stories} stories</td><td className={r.tone_label === "positive" ? "positive" : r.tone_label === "negative" ? "negative" : ""}>{r.tone_label}</td><td className="fn-dim">{r.latest}</td></tr>)}</tbody></table></section>
          <p className="fn-note">{t.method}</p></>}
      </Status>
    </>;
}

function CompanyNewsPanel({ load, symbol, onPick, onChart }) {
    const state = useLoad(load, symbol ? `research/news/company/${encodeURIComponent(symbol)}` : null);
    if (!symbol)
        return <div className="fn-empty">Type CN followed by a symbol, for example CN HDFCBANK.</div>;
    return <Status state={state}>
      {state.data && <><Stamp state={state} note={state.data.name || displaySymbol(symbol)}/>
        <div className="fn-tools"><button type="button" onClick={() => onChart(symbol)}>Open chart</button></div>
        {!state.data.items.length && <div className="fn-empty">No recent stories found for {displaySymbol(symbol)}.</div>}
        <div className="fn-stories">{state.data.items.map((s) => <Story key={s.id} item={s} onPick={onPick}/>)}</div></>}
    </Status>;
}

function Matrix({ data }) {
    if (!data)
        return null;
    return <div className="fn-table-wrap"><table className="fn-table fn-matrix">
      <thead><tr><th/>{data.symbols.map((s) => <th key={s}>{displaySymbol(s)}</th>)}</tr></thead>
      <tbody>{data.symbols.map((a, i) => <tr key={a}><th>{displaySymbol(a)}</th>{data.matrix[i].map((v, j) => <td key={j} style={{ "--heat": v === null ? 0 : Math.abs(v) }} className={i === j ? "fn-dim" : v > 0 ? "fn-heat-up" : "fn-heat-down"}>{v === null ? "-" : fmt(v, 2)}</td>)}</tr>)}</tbody>
    </table></div>;
}

function ComparePanel({ load, args, onRun }) {
    const parsed = args.length ? parseCompare(args) : { symbols: ["^NSEI", "^NSEBANK", "^CNXIT"], range: "1y" };
    const path = parsed.error ? null : `research/compare?symbols=${encodeURIComponent(parsed.symbols.join(","))}&range=${parsed.range}`;
    const state = useLoad(load, path);
    const d = state.data;
    if (parsed.error)
        return <div className="fn-empty fn-error"><span>{parsed.error}</span></div>;
    return <>
      <div className="fn-tools"><span>Range</span>{["6m", "1y", "2y", "5y", "10y"].map((r) => <button key={r} type="button" aria-pressed={parsed.range === r} onClick={() => onRun(`COMP ${parsed.symbols.join(" ")} ${r}`)}>{r}</button>)}</div>
      <Status state={state}>
        {d && <><Stamp state={state} note={`${d.from} to ${d.to}, ${d.days} trading days, rebased to 100`}/>
          <LineChart label="Rebased comparison" baseline={100} format={(v) => v.toFixed(1)} series={Object.entries(d.series).map(([k, points]) => ({ label: displaySymbol(k), points }))}/>
          <div className="fn-table-wrap"><table className="fn-table fn-wide">
            <thead><tr><th>Symbol</th><th>Return</th><th>CAGR</th><th>Volatility</th><th>Max drawdown</th><th>Best day</th><th>Worst day</th></tr></thead>
            <tbody>{d.rows.map((r) => <tr key={r.symbol}><th>{displaySymbol(r.symbol)}</th><td className={tone(r.return_pct)}>{signed(r.return_pct)}</td><td className={tone(r.cagr_pct)}>{signed(r.cagr_pct)}</td><td>{fmt(r.vol_pct)}%</td><td className="negative">{fmt(r.max_drawdown.pct)}%<small>{r.max_drawdown.peak} to {r.max_drawdown.trough}</small></td><td className="positive">{signed(r.best_day_pct)}</td><td className="negative">{signed(r.worst_day_pct)}</td></tr>)}</tbody>
          </table></div>
          <section><h3>Correlation of daily returns</h3><Matrix data={d.correlation}/></section>
          <p className="fn-note">Prices are split-adjusted closes; dividends are not included. Volatility is annualised from daily returns.</p></>}
      </Status>
    </>;
}

function BacktestPanel({ load, args, onRun }) {
    const parsed = parseBacktest(args.length ? args : ["NIFTY"]);
    const [form, setForm] = useState(parsed.error ? null : parsed);
    const path = parsed.error ? null : `research/backtest/${encodeURIComponent(parsed.symbol)}?${backtestQuery(parsed)}`;
    const state = useLoad(load, path);
    const d = state.data;
    if (parsed.error)
        return <div className="fn-empty fn-error"><span>{parsed.error}</span></div>;
    const run = (event) => {
        event.preventDefault();
        const nums = STRATEGIES[form.strategy].params.map((p) => form.params[p] ?? STRATEGIES[form.strategy].defaults[p]);
        onRun(["BT", form.symbol, form.strategy, ...nums, form.range, "cost", form.cost].join(" "));
    };
    const set = (patch) => setForm((f) => ({ ...f, ...patch }));
    const s = d?.stats;
    const bh = d?.buy_hold;
    const rows = s && [["Total return", signed(s.return_pct), signed(bh.return_pct)], ["CAGR", signed(s.cagr_pct), signed(bh.cagr_pct)],
        ["Volatility", `${fmt(s.vol_pct)}%`, `${fmt(bh.vol_pct)}%`], ["Sharpe (0% risk-free)", fmt(s.sharpe), fmt(bh.sharpe)],
        ["Sortino", fmt(s.sortino), fmt(bh.sortino)], ["Max drawdown", `${fmt(s.max_drawdown.pct)}%`, `${fmt(bh.max_drawdown.pct)}%`],
        ["Final value", rupees(s.final_value), rupees(bh.final_value)]];
    return <>
      {form && <form className="fn-form" onSubmit={run}>
        <label>Symbol<input value={displaySymbol(form.symbol)} onChange={(e) => set({ symbol: normalizeSymbol(e.target.value) || e.target.value.toUpperCase() })}/></label>
        <label>Rule<select value={form.strategy} onChange={(e) => set({ strategy: e.target.value, params: { ...STRATEGIES[e.target.value].defaults } })}>{Object.entries(STRATEGIES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></label>
        {STRATEGIES[form.strategy].params.map((p) => <label key={p}>{p}<input type="number" value={form.params[p] ?? ""} onChange={(e) => set({ params: { ...form.params, [p]: Number(e.target.value) } })}/></label>)}
        <label>History<select value={form.range} onChange={(e) => set({ range: e.target.value })}>{["1y", "2y", "5y", "10y"].map((r) => <option key={r}>{r}</option>)}</select></label>
        <label>Cost per side %<input type="number" step="0.01" min="0" max="2" value={form.cost} onChange={(e) => set({ cost: Number(e.target.value) })}/></label>
        <button type="submit">Run backtest</button>
      </form>}
      <Status state={state}>
        {d && <><Stamp state={state} note={`${displaySymbol(d.symbol)} · ${d.description} · ${d.from} to ${d.to}`}/>
          <LineChart label="Strategy equity against buy and hold" format={(v) => `₹${Math.round(v).toLocaleString("en-IN")}`} tickFormat={inrCompact} series={[{ label: "Strategy", points: d.equity }, { label: "Buy and hold", points: d.benchmark }]}/>
          <div className="fn-grid-2">
            <table className="fn-table"><thead><tr><th/><th>Strategy</th><th>Buy and hold</th></tr></thead><tbody>{rows.map(([k, a, b]) => <tr key={k}><th>{k}</th><td>{a}</td><td>{b}</td></tr>)}</tbody></table>
            <table className="fn-table"><tbody>
              <tr><th>Trades</th><td>{s.trades}</td></tr><tr><th>Win rate</th><td>{s.win_rate_pct === null ? "-" : `${fmt(s.win_rate_pct, 1)}%`}</td></tr>
              <tr><th>Average trade</th><td className={tone(s.avg_trade_pct)}>{signed(s.avg_trade_pct)}</td></tr>
              <tr><th>Average win / loss</th><td>{signed(s.avg_win_pct)} / {signed(s.avg_loss_pct)}</td></tr>
              <tr><th>Profit factor</th><td>{fmt(s.profit_factor)}</td></tr><tr><th>Average days held</th><td>{fmt(s.avg_days_held, 1)}</td></tr>
              <tr><th>Time in the market</th><td>{fmt(s.exposure_pct, 1)}%</td></tr>
              {d.open_trade && <tr><th>Open trade</th><td>since {d.open_trade.entry} at {fmt(d.open_trade.entry_px)}, {signed(d.open_trade.return_pct)}</td></tr>}
            </tbody></table>
          </div>
          {d.trades.length > 0 && <details className="fn-also"><summary>Last {d.trades.length} trades</summary><div className="fn-table-wrap"><table className="fn-table fn-wide"><thead><tr><th>Entry</th><th>Exit</th><th>Buy</th><th>Sell</th><th>Return</th><th>Days</th></tr></thead>
            <tbody>{[...d.trades].reverse().map((t) => <tr key={t.entry + t.exit}><td>{t.entry}</td><td>{t.exit}</td><td>{fmt(t.entry_px)}</td><td>{fmt(t.exit_px)}</td><td className={tone(t.return_pct)}>{signed(t.return_pct)}</td><td>{t.days}</td></tr>)}</tbody></table></div></details>}
          <p className="fn-note">{d.method} Past results do not predict future returns.</p></>}
      </Status>
    </>;
}

function PortfolioPanel({ load, onPick }) {
    const [holdings, setHoldings] = useState(() => readJson(PORT_KEY, []));
    const [line, setLine] = useState("");
    const [problem, setProblem] = useState("");
    const save = (next) => {
        setHoldings(next);
        writeJson(PORT_KEY, next);
    };
    const add = (event) => {
        event.preventDefault();
        const h = parseHoldingLine(line);
        if (h.error)
            return setProblem(h.error);
        setProblem("");
        setLine("");
        save([...holdings.filter((x) => x.symbol !== h.symbol), h]);
    };
    const param = holdingsParam(holdings);
    const state = useLoad(load, param ? `research/portfolio?holdings=${encodeURIComponent(param)}` : null);
    const d = state.data;
    const r = d?.risk;
    return <>
      <form className="fn-form" onSubmit={add}>
        <label className="fn-grow">Add or update a holding<input value={line} onChange={(e) => setLine(e.target.value)} placeholder="Symbol, quantity, average price: HDFCBANK 20 1650"/></label>
        <button type="submit">Add</button>
      </form>
      {problem && <div className="fn-error-line">{problem}</div>}
      {!holdings.length && <div className="fn-empty">Add your holdings to see P&L and risk. They are saved only in this browser.</div>}
      {holdings.length > 0 && <Status state={state}>
        {d && <><Stamp state={state} note="Holdings are saved only in this browser"/>
          <div className="fn-kpis">
            <div><span>Value</span><b>{rupees(d.summary.value)}</b></div>
            <div><span>Unrealised P&L</span><b className={tone(d.summary.pnl)}>{rupees(d.summary.pnl)} {d.summary.pnl_pct !== null && `(${signed(d.summary.pnl_pct)})`}</b></div>
            <div><span>Today</span><b className={tone(d.summary.day_pnl)}>{rupees(d.summary.day_pnl)}</b></div>
            {r?.available && <><div><span>Beta to {r.benchmark}</span><b>{fmt(r.beta)}</b></div>
              <div><span>Volatility</span><b>{fmt(r.vol_pct)}%</b></div>
              <div><span>1-day VaR (95%)</span><b>{rupees(r.var_95.amount)}</b></div></>}
          </div>
          <div className="fn-table-wrap"><table className="fn-table fn-wide">
            <thead><tr><th>Holding</th><th>Qty</th><th>Avg</th><th>Price</th><th>Value</th><th>Weight</th><th>P&L</th><th>Today</th><th/></tr></thead>
            <tbody>{d.holdings.map((h) => <tr key={h.symbol}>
              <th><button type="button" className="fn-link" onClick={() => onPick(h.symbol)}>{displaySymbol(h.symbol)}</button><small>{h.sector}</small></th>
              <td>{fmt(h.qty, 0)}</td><td>{fmt(h.avg)}</td><td>{fmt(h.ltp)}</td><td>{rupees(h.value)}</td><td>{fmt(h.weight_pct, 1)}%</td>
              <td className={tone(h.pnl)}>{rupees(h.pnl)}<small>{signed(h.pnl_pct)}</small></td><td className={tone(h.day_pnl)}>{rupees(h.day_pnl)}</td>
              <td><button type="button" className="fn-x" aria-label={`Remove ${displaySymbol(h.symbol)}`} onClick={() => save(holdings.filter((x) => x.symbol !== h.symbol))}>×</button></td>
            </tr>)}</tbody>
          </table></div>
          {d.missing?.length > 0 && <div className="fn-error-line">No price for {d.missing.map(displaySymbol).join(", ")}; left out of the totals.</div>}
          {r?.available && <>
            <LineChart label="Portfolio against benchmark" baseline={100} format={(v) => v.toFixed(1)} series={[{ label: "Your holdings", points: r.series }, { label: r.benchmark, points: r.benchmark_series }]}/>
            <div className="fn-grid-2">
              <section><h3>Risk</h3><table className="fn-table"><tbody>
                <tr><th>Value at risk, 1 day 95%</th><td>{rupees(r.var_95.amount)} ({fmt(r.var_95.pct)}%)</td></tr>
                <tr><th>Value at risk, 1 day 99%</th><td>{rupees(r.var_99.amount)} ({fmt(r.var_99.pct)}%)</td></tr>
                {r.cvar_95 && <tr><th>Average loss on the worst 5% of days</th><td>{rupees(r.cvar_95.amount)} ({fmt(r.cvar_95.pct)}%)</td></tr>}
                <tr><th>Max drawdown</th><td>{fmt(r.max_drawdown.pct)}% ({r.max_drawdown.peak} to {r.max_drawdown.trough})</td></tr>
                {r.worst_day && <tr><th>Worst day</th><td>{signed(r.worst_day.pct)} on {r.worst_day.to}</td></tr>}
                {r.worst_month && <tr><th>Worst month</th><td>{signed(r.worst_month.pct)} ({r.worst_month.from} to {r.worst_month.to})</td></tr>}
                <tr><th>Tracking error</th><td>{fmt(r.tracking_error_pct)}%</td></tr>
                <tr><th>Correlation to {r.benchmark}</th><td>{fmt(r.correlation_to_benchmark)}</td></tr>
                <tr><th>Effective number of holdings</th><td>{fmt(d.summary.effective_holdings, 1)}</td></tr>
              </tbody></table></section>
              <section><h3>Stress tests</h3><table className="fn-table"><tbody>{r.stress.map((x) => <tr key={x.scenario}><th>{x.scenario}</th><td className="negative">{rupees(x.amount)}</td><td className="negative">{signed(x.pct)}</td></tr>)}</tbody></table>
                <h3>Against {r.benchmark}</h3><table className="fn-table"><thead><tr><th/><th>You</th><th>{r.benchmark}</th><th>Difference</th></tr></thead><tbody>{Object.entries(r.performance).map(([k, p]) => <tr key={k}><th>{k}</th><td className={tone(p.portfolio_pct)}>{signed(p.portfolio_pct)}</td><td className={tone(p.benchmark_pct)}>{signed(p.benchmark_pct)}</td><td className={tone(p.difference_pct)}>{signed(p.difference_pct)}</td></tr>)}</tbody></table></section>
              <section><h3>Where the risk comes from</h3><table className="fn-table"><thead><tr><th/><th>Weight</th><th>Share of risk</th></tr></thead><tbody>{r.risk_contribution.map((x) => <tr key={x.symbol}><th>{displaySymbol(x.symbol)}</th><td>{fmt(x.weight_pct, 1)}%</td><td>{fmt(x.risk_pct, 1)}%</td></tr>)}</tbody></table></section>
              <section><h3>Sectors</h3><table className="fn-table"><tbody>{d.sectors.map((x) => <tr key={x.sector}><th>{x.sector}</th><td>{fmt(x.weight_pct, 1)}%</td></tr>)}</tbody></table></section>
            </div>
            {r.correlation.symbols.length > 1 && <section><h3>Correlation between holdings</h3><Matrix data={r.correlation}/></section>}
          </>}
          {r && !r.available && <div className="fn-empty">Risk figures need at least 60 days of shared price history for every holding.</div>}
          <p className="fn-note">{d.method}</p></>}
      </Status>}
    </>;
}

function AlertsPanel({ alerts, setAlerts, initial }) {
    const [text, setText] = useState(initial.length >= 3 ? "" : initial.join(" "));
    const [problem, setProblem] = useState("");
    const [permission, setPermission] = useState(() => (typeof Notification === "undefined" ? "unsupported" : Notification.permission));
    const add = (event) => {
        event?.preventDefault();
        const a = parseAlert(text.trim().split(/\s+/));
        if (a.error)
            return setProblem(a.error);
        setProblem("");
        setText("");
        const now = new Date().getTime();
        setAlerts([...alerts, { ...a, id: `${now}`, createdAt: now }]);
    };
    return <>
      <form className="fn-form" onSubmit={add}>
        <label className="fn-grow">New alert<input value={text} onChange={(e) => setText(e.target.value)} placeholder="RELIANCE above 1500 · INFY below 1400 · ITC move 3"/></label>
        <button type="submit">Add alert</button>
      </form>
      {problem && <div className="fn-error-line">{problem}</div>}
      {permission === "default" && <div className="fn-tools"><button type="button" onClick={() => Notification.requestPermission().then(setPermission)}>Also notify me on this device</button></div>}
      {!alerts.length && <div className="fn-empty">No alerts yet. Alerts are checked every 15 seconds while tiberius is open in this browser.</div>}
      {alerts.length > 0 && <table className="fn-table fn-wide"><thead><tr><th>Alert</th><th>Status</th><th/></tr></thead><tbody>
        {alerts.map((a) => <tr key={a.id}><th>{describeAlert(a, displaySymbol)}</th>
          <td>{a.firedAt ? `Triggered ${new Date(a.firedAt).toLocaleString("en-IN")} at ${fmt(a.firedPrice)}` : "Watching"}</td>
          <td>{a.firedAt && <button type="button" onClick={() => setAlerts(alerts.map((x) => (x.id === a.id ? { ...x, firedAt: null, firedPrice: null } : x)))}>Re-arm</button>}
            <button type="button" className="fn-x" aria-label="Delete alert" onClick={() => setAlerts(alerts.filter((x) => x.id !== a.id))}>×</button></td></tr>)}
      </tbody></table>}
      <p className="fn-note">Alerts compare the latest traded price with your level, or today&apos;s % change with your move size. They run in this browser only, so keep a tab open.</p>
    </>;
}

function FuncPanel({ onRun }) {
    const groups = [...new Set(FUNCTIONS.map((f) => f.group))];
    return <div className="fn-func">{groups.map((g) => <section key={g}><h3>{g}</h3>
      {FUNCTIONS.filter((f) => f.group === g).map((f) => <button key={f.code} type="button" className="fn-func-row" onClick={() => onRun(f.usage)}>
        <b>{f.code}</b><span>{f.name}</span><small>{f.about}</small><code>{f.usage}</code></button>)}
    </section>)}</div>;
}

export default function FunctionsDesk({ load, trial, command, onCommand, alerts, setAlerts, onOpenChart, onBoard, onScreener, onIpo, onLearn }) {
    const [text, setText] = useState("");
    const [problem, setProblem] = useState("");
    const input = useRef(null);
    const current = parseFunction(command) || { code: "TOP", args: [] };
    const meta = FUNCTIONS.find((f) => f.code === current.code);
    const run = (raw) => {
        const f = parseFunction(raw);
        if (!f) {
            setProblem(`'${raw.trim().split(/\s+/)[0] || ""}' is not a function. Type FUNC to see them all.`);
            return;
        }
        setProblem("");
        if (f.code === "GP") {
            const s = normalizeSymbol(f.args[0] || "");
            return s ? onOpenChart(s) : setProblem("Write GP and a symbol, for example GP TCS");
        }
        if (f.code === "MOST")
            return onBoard();
        if (f.code === "EQS")
            return onScreener();
        if (f.code === "IPO")
            return onIpo();
        if (f.code === "LEARN")
            return onLearn();
        onCommand(raw.trim());
    };
    const pick = (symbol) => run(`CN ${symbol}`);
    const submit = (event) => {
        event.preventDefault();
        if (text.trim())
            run(text);
        setText("");
    };
    useEffect(() => {
        const onKey = (event) => {
            if (event.key === "F8") {
                event.preventDefault();
                input.current?.focus();
            }
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, []);
    return <section className="fn-desk">
      <nav className="fn-rail" aria-label="Functions">
        {FUNCTIONS.filter((f) => !["FUNC"].includes(f.code)).map((f) => <button key={f.code} type="button" aria-current={current.code === f.code ? "page" : undefined} onClick={() => run(f.code === "CN" || f.code === "GP" ? `${f.code} ${current.args[0] || "RELIANCE"}` : f.code)}><b>{f.code}</b><span>{f.name}</span></button>)}
        <button type="button" aria-current={current.code === "FUNC" ? "page" : undefined} onClick={() => run("FUNC")}><b>FUNC</b><span>All functions</span></button>
      </nav>
      <div className="fn-main">
        <form className="fn-bar" onSubmit={submit}>
          <span className="fn-prompt" aria-hidden="true">›</span>
          <CommandInput inputRef={input} value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a function and press Enter, for example BT RELIANCE sma 20 50" aria-label="Function"/>
          <button type="submit">Go</button>
        </form>
        {problem && <div className="fn-error-line">{problem}</div>}
        <header className="fn-head"><h2><b>{current.code}</b> {meta?.name}{current.args.length > 0 && <span> {current.code === "CN" ? displaySymbol(normalizeSymbol(current.args[0]) || current.args[0]) : current.args.join(" ")}</span>}</h2><p>{meta?.about}</p></header>
        <div className="fn-panel">
          {current.code === "TOP" && <TopPanel load={load} onPick={pick}/>}
          {current.code === "BRIEF" && <BriefPanel load={load} onPick={pick}/>}
          {current.code === "TRENDS" && <TrendsPanel load={load} onPick={pick}/>}
          {current.code === "CN" && <CompanyNewsPanel load={load} symbol={normalizeSymbol(current.args[0] || "")} onPick={pick} onChart={onOpenChart}/>}
          {current.code === "COMP" && <ComparePanel load={load} args={current.args} onRun={run}/>}
          {current.code === "BT" && <BacktestPanel key={command} load={load} args={current.args} onRun={run}/>}
          {current.code === "PORT" && <PortfolioPanel load={load} onPick={pick}/>}
          {current.code === "ALRT" && <AlertsPanel key={command} alerts={alerts} setAlerts={setAlerts} initial={current.args}/>}
          {current.code === "ALL" && <TapePanel key={command} trial={trial} onOpenChart={onOpenChart} initial={current.args.join(" ")}/>}
          {current.code === "FUNC" && <FuncPanel onRun={run}/>}
        </div>
      </div>
    </section>;
}
