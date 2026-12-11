"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { displaySymbol } from "../lib/symbols";

const signed = (value, digits = 2) => {
    const n = Number(value);
    if (!Number.isFinite(n)) return "-";
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)}`;
};
const tone = (value) => (Number(value) > 0 ? "positive" : Number(value) < 0 ? "negative" : "");
const crore = (value) => {
    const n = Number(value);
    if (!Number.isFinite(n)) return "-";
    return `${n > 0 ? "+" : n < 0 ? "−" : ""}₹${Math.abs(n).toLocaleString("en-IN", { maximumFractionDigits: 0 })} cr`;
};

function ago(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) return "";
    if (seconds < 5) return "just now";
    if (seconds < 60) return `${Math.round(seconds)}s ago`;
    if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
    return `${Math.round(seconds / 3600)} h ago`;
}

function Gauge({ score }) {
    const n = Math.max(-100, Math.min(100, Number(score) || 0));
    return <div className="mn-gauge" role="img" aria-label={`Market score ${n} out of 100`}>
      <span className="mn-gauge-track"><i style={{ left: `${(n + 100) / 2}%` }}/></span>
      <span className="mn-gauge-scale"><small>Risk-off</small><small>Mixed</small><small>Risk-on</small></span>
    </div>;
}

function Bar({ score }) {
    const n = Math.max(-100, Math.min(100, Number(score) || 0));
    const width = Math.abs(n) / 2;
    return <span className="mn-bar" aria-hidden="true"><i className={n >= 0 ? "up" : "down"} style={n >= 0 ? { left: "50%", width: `${width}%` } : { left: `${50 - width}%`, width: `${width}%` }}/></span>;
}

function Movers({ title, rows, onPick, showVolume }) {
    if (!rows?.length) return null;
    return <div className="mn-movers">
      <h4>{title}</h4>
      <ul>{rows.slice(0, 5).map((r) => <li key={r.symbol}>
        <button type="button" onClick={() => onPick?.(r.symbol)}><b>{r.name || displaySymbol(r.symbol)}</b>
          <span className={tone(r.change_pct)}>{signed(r.change_pct)}%</span>
          {showVolume && r.relative_volume ? <small>{Number(r.relative_volume).toFixed(1)}x vol</small> : null}</button>
      </li>)}</ul>
    </div>;
}

export default function MarketNow({ load, horizon, onPick }) {
    const [state, setState] = useState(null);
    const [error, setError] = useState("");
    const [now, setNow] = useState(() => Date.now());
    const [more, setMore] = useState(false);
    const busy = useRef(false);
    const session = useRef(null);

    const refresh = useCallback(async () => {
        if (busy.current) return;
        busy.current = true;
        try {
            const payload = await load("ai/market-state");
            if (!payload || typeof payload !== "object" || !payload.regime) throw new Error("Live market data is unavailable right now");
            session.current = payload.session;
            setState(payload);
            setError("");
        } catch (exc) {
            setError(exc instanceof Error ? exc.message : "Live market data is unavailable right now");
        } finally {
            busy.current = false;
        }
    }, [load]);

    useEffect(() => {
        let timer;
        let alive = true;
        const loop = async () => {
            if (!alive) return;
            if (!document.hidden) await refresh();
            const live = !session.current || session.current === "open" || session.current === "pre-open";
            if (alive) timer = window.setTimeout(loop, live ? 15000 : 120000);
        };
        timer = window.setTimeout(loop, 0);
        const wake = () => { if (!document.hidden) { window.clearTimeout(timer); timer = window.setTimeout(loop, 0); } };
        document.addEventListener("visibilitychange", wake);
        return () => { alive = false; window.clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
    }, [refresh]);

    useEffect(() => {
        const id = window.setInterval(() => setNow(Date.now()), 1000);
        return () => window.clearInterval(id);
    }, []);

    if (!state) {
        return <section className="mn mn-loading" aria-live="polite">
          {error ? <p>{error}</p> : <p><span className="loading-pulse"/>Reading the whole market - every NSE stock, sectors, options, flows and global cues…</p>}
        </section>;
    }

    const r = state.regime || {};
    const idx = Object.fromEntries((state.indices || []).map((i) => [i.label, i]));
    const b = state.breadth || {};
    const nifty = state.derivatives?.nifty || {};
    const flows = state.flows || {};
    const inds = state.industries || [];
    const half = Math.min(4, Math.floor(inds.length / 2));
    const leaders = inds.slice(0, half);
    const laggards = inds.slice(inds.length - half).reverse();
    const playbook = state.playbook?.[horizon] || state.playbook?.swing;
    const age = state.as_of ? (now / 1000 - state.as_of) : NaN;
    const live = state.session === "open";
    const advShare = b.total ? (100 * b.advancers) / b.total : 50;
    const leadersMap = state.leaders || {};

    return <section className={`mn mn-${r.key || "mixed"}`} aria-label="The market right now">
      <div className="mn-top">
        <div className="mn-regime">
          <span className="mn-eyebrow">{live ? <><span className="mn-dot"/>Market now</> : "Market at the last close"}</span>
          <h3>{r.label || "Unclear"} <span>{r.score != null ? `${signed(r.score, 0)}/100` : ""}</span></h3>
          {r.score != null && <Gauge score={r.score}/>}
          <p>{state.narrative}</p>
          {leaders.length > 0 && <p className="mn-rotation">
            <span><b>Leading</b> {leaders.map((g, i) => <span key={g.industry}>{i ? ", " : ""}{g.industry} <em className={tone(g.median_change_pct)}>{signed(g.median_change_pct)}%</em></span>)}</span>
            <span><b>Lagging</b> {laggards.map((g, i) => <span key={g.industry}>{i ? ", " : ""}{g.industry} <em className={tone(g.median_change_pct)}>{signed(g.median_change_pct)}%</em></span>)}</span>
          </p>}
          {playbook && <p className="mn-playbook"><b>What to do:</b> {playbook}</p>}
        </div>
        <ul className="mn-components" aria-label="What drives the score">
          {(r.components || []).map((c) => <li key={c.key} title={c.note}>
            <span>{c.label}</span><Bar score={c.score}/><b className={tone(c.score)}>{signed(c.score, 0)}</b>
            <small>{c.note}</small>
          </li>)}
        </ul>
      </div>

      <dl className="mn-stats">
        {["Nifty 50", "Nifty Bank", "Sensex"].filter((k) => idx[k]).map((k) => <div key={k}>
          <dt>{k}</dt><dd>{Number(idx[k].ltp).toLocaleString("en-IN", { maximumFractionDigits: 2 })} <span className={tone(idx[k].change_pct)}>{signed(idx[k].change_pct)}%</span></dd></div>)}
        {idx["India VIX"] && <div><dt>India VIX</dt><dd>{Number(idx["India VIX"].ltp).toFixed(2)} <span className={tone(-idx["India VIX"].change_pct)}>{signed(idx["India VIX"].change_pct, 1)}%</span></dd></div>}
        {b.total > 0 && <div className="mn-breadth"><dt>Breadth · {b.total.toLocaleString("en-IN")} stocks</dt>
          <dd><span className="mn-ad"><i style={{ width: `${advShare}%` }}/></span>{b.advancers.toLocaleString("en-IN")} up · {b.decliners.toLocaleString("en-IN")} down</dd></div>}
        {b.pct_above_200dma != null && <div><dt>Above 200-day avg</dt><dd>{Math.round(b.pct_above_200dma)}%</dd></div>}
        {nifty.pcr_oi != null && <div><dt>Nifty PCR</dt><dd>{Number(nifty.pcr_oi).toFixed(2)}{nifty.max_pain ? <small> · pain {Number(nifty.max_pain).toLocaleString("en-IN")}</small> : null}</dd></div>}
        {flows.fii?.net_cr != null && <div><dt>FII / DII{flows.date ? ` · ${flows.date}` : ""}</dt>
          <dd><span className={tone(flows.fii.net_cr)}>{crore(flows.fii.net_cr)}</span>{flows.dii?.net_cr != null && <> / <span className={tone(flows.dii.net_cr)}>{crore(flows.dii.net_cr)}</span></>}</dd></div>}
      </dl>

      {more && leaders.length > 0 && <div className="mn-industries">
        <div><h4>Leading industries</h4><ul>{inds.slice(0, Math.ceil(inds.length / 2)).map((g) => <li key={g.industry}><span>{g.industry}</span><b className={tone(g.median_change_pct)}>{signed(g.median_change_pct)}%</b><small>{Math.round(g.pct_advancing)}% up</small></li>)}</ul></div>
        <div><h4>Lagging industries</h4><ul>{inds.slice(Math.ceil(inds.length / 2)).reverse().map((g) => <li key={g.industry}><span>{g.industry}</span><b className={tone(g.median_change_pct)}>{signed(g.median_change_pct)}%</b><small>{Math.round(g.pct_advancing)}% up</small></li>)}</ul></div>
      </div>}

      {more && <div className="mn-more">
        {state.segments?.length > 0 && <div className="mn-segments"><h4>By company size</h4><ul>{state.segments.map((s) => <li key={s.segment}><span>{s.label}</span><b className={tone(s.median_change_pct)}>{signed(s.median_change_pct)}%</b><small>{Math.round(s.pct_advancing)}% up</small></li>)}</ul></div>}
        <Movers title="Unusual volume" rows={leadersMap.volume_shockers} onPick={onPick} showVolume/>
        <Movers title="At 52-week highs" rows={leadersMap.breakouts_52w} onPick={onPick}/>
        <Movers title="Top gainers" rows={leadersMap.gainers} onPick={onPick}/>
        <Movers title="Top losers" rows={leadersMap.losers} onPick={onPick}/>
        <Movers title="Most traded" rows={leadersMap.most_active} onPick={onPick}/>
        {state.global?.length > 0 && <div className="mn-movers"><h4>Global cues</h4><ul>{state.global.slice(0, 9).map((g) => <li key={g.symbol}><span className="mn-plain"><b>{g.label}</b><span className={tone(g.change_pct)}>{signed(g.change_pct)}%</span></span></li>)}</ul></div>}
        {state.news?.length > 0 && <div className="mn-news"><h4>Headlines</h4><ul>{state.news.slice(0, 5).map((n) => <li key={n.url || n.title}>{n.url ? <a href={n.url} target="_blank" rel="noreferrer">{n.title}</a> : n.title}{n.source ? <small> · {n.source}</small> : null}</li>)}</ul></div>}
      </div>}

      <footer className="mn-foot">
        <span>{state.coverage?.stocks ? `${state.coverage.stocks.toLocaleString("en-IN")} NSE stocks read` : ""}{state.coverage?.live_overlay ? ` · ${state.coverage.live_overlay} on live exchange ticks` : ""}{Number.isFinite(age) ? ` · updated ${ago(age)}` : ""}{state.stale ? " · last good read" : ""}</span>
        <button type="button" className="link-button" onClick={() => setMore(!more)} aria-expanded={more}>{more ? "Less" : "Every industry, movers, sizes, global cues and news"}</button>
      </footer>
      {error && <p className="desk-warning" role="status">{error} - showing the last read.</p>}
    </section>;
}
