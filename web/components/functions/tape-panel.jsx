"use client";
import { useEffect, useRef, useState } from "react";
import { useTape } from "../ticker";
import { displaySymbol } from "../../lib/symbols";
import { istParts, phaseLabel } from "../../lib/market-clock";
import { tapeStore, windowed } from "../../lib/tape";

const ROW = 30;
const COLUMNS = [["symbol", "Symbol"], ["name", "Company"], ["ltp", "Last"], ["change", "Change"], ["volume", "Volume"], ["value", "Traded value"]];

const money = (v) => v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const whole = (v) => Math.round(v).toLocaleString("en-IN");
const crore = (v) => (v >= 1e7 ? `₹${(v / 1e7).toLocaleString("en-IN", { maximumFractionDigits: v >= 1e9 ? 0 : 2 })} Cr` : v >= 1e5 ? `₹${(v / 1e5).toFixed(1)} L` : `₹${whole(v)}`);
function clock(seconds) {
    if (!seconds)
        return "-";
    const { minutes, seconds: s } = istParts(new Date(seconds * 1000));
    return [Math.floor(minutes / 60), minutes % 60, s].map((n) => String(n).padStart(2, "0")).join(":");
}

export default function TapePanel({ trial, onOpenChart, initial = "" }) {
    useTape();
    const box = useRef(null);
    const [query, setQuery] = useState(initial);
    const [sort, setSort] = useState({ key: "value", desc: true });
    const [exchange, setExchange] = useState("");
    const [move, setMove] = useState("");
    const [scroll, setScroll] = useState({ top: 0, height: 600 });
    useEffect(() => {
        const element = box.current;
        if (!element)
            return undefined;
        const observer = new ResizeObserver(() => setScroll((s) => ({ ...s, height: element.clientHeight })));
        observer.observe(element);
        return () => observer.disconnect();
    }, [trial]);
    if (trial)
        return <div className="fn-empty"><strong>Not part of the free trial</strong><span>Sign in with an access code to see live prices for every listed stock.</span></div>;
    const { meta } = tapeStore;
    const rows = tapeStore.list({ query, sort: sort.key, desc: sort.desc, exchange, move });
    const slice = windowed(rows.length, scroll.top, scroll.height, ROW);
    const top = () => {
        if (box.current)
            box.current.scrollTop = 0;
        setScroll((s) => ({ ...s, top: 0 }));
    };
    const stats = meta.stats;
    const nse = [...tapeStore.rows.keys()].filter((s) => s.endsWith(".NS")).length;
    const bse = tapeStore.rows.size - nse;
    const flashes = meta.at;
    return <>
      <div className="tape-tools">
        <input value={query} onChange={(event) => { setQuery(event.target.value); top(); }} placeholder="Find a company or symbol" aria-label="Find a company or symbol" autoComplete="off" spellCheck={false}/>
        <div className="fn-tools">
          {[["", "All"], ["up", "Rising"], ["down", "Falling"]].map(([key, label]) => <button key={label} type="button" aria-pressed={move === key} onClick={() => { setMove(key); top(); }}>{label}</button>)}
          {bse > 0 && [["NSE", "NSE"], ["BSE", "BSE only"]].map(([key, label]) => <button key={key} type="button" aria-pressed={exchange === key} onClick={() => { setExchange(exchange === key ? "" : key); top(); }}>{label}</button>)}
        </div>
      </div>
      <div className="fn-stamp">
        <span>{whole(rows.length)} of {whole(tapeStore.rows.size)} stocks</span>
        {stats?.total > 0 && <span><b className="positive">{whole(stats.advancers)}</b> up, <b className="negative">{whole(stats.decliners)}</b> down, {whole(stats.unchanged)} flat on NSE</span>}
        {stats?.turnover_cr > 0 && <span>₹{whole(stats.turnover_cr)} Cr traded</span>}
        <span>{phaseLabel()}{meta.source ? ` · ${meta.source === "exchange" ? "exchange prices" : "market prices, slower"}` : ""}{stats?.as_of ? ` · ${clock(stats.as_of)}` : ""}</span>
      </div>
      <div className="tape-table" role="table" aria-label="Every listed stock" aria-rowcount={rows.length + 1}>
        <div className="tape-row tape-head" role="row">{COLUMNS.map(([key, label]) => <button key={key} type="button" role="columnheader" aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"} onClick={() => { setSort({ key, desc: sort.key === key ? !sort.desc : !["symbol", "name"].includes(key) }); top(); }}>{label}{sort.key === key ? (sort.desc ? " ▼" : " ▲") : ""}</button>)}<span role="columnheader">Last trade</span></div>
        <div className="tape-scroll" ref={box} data-cursor-list onScroll={(event) => { const at = event.currentTarget.scrollTop; setScroll((s) => ({ ...s, top: at })); }}>
          {!tapeStore.rows.size && <div className="fn-empty"><span className="loading-pulse"/> Loading every listed stock…</div>}
          {tapeStore.rows.size > 0 && !rows.length && <div className="fn-empty">No stock matches that.</div>}
          <div style={{ height: slice.before }}/>
          {rows.slice(slice.first, slice.last).map((row) => <button type="button" role="row" key={row.symbol} data-symbol={row.symbol} className="tape-row" onClick={() => onOpenChart(row.symbol)}>
            <b role="cell">{displaySymbol(row.symbol)}{row.exchange === "BSE" && <small>BSE</small>}</b><span role="cell">{row.name}</span>
            <span role="cell" key={row.ltp} className={flashes - row.movedAt < 1200 ? (row.move > 0 ? "tick-up" : "tick-down") : ""}>{money(row.ltp)}</span>
            <span role="cell" className={row.pct > 0 ? "positive" : row.pct < 0 ? "negative" : "dim"}>{row.pct === null ? "-" : `${row.pct > 0 ? "+" : ""}${row.pct.toFixed(2)}%`}</span>
            <span role="cell">{row.volume ? whole(row.volume) : "-"}</span><span role="cell">{row.volume ? crore(row.ltp * row.volume) : "-"}</span><span role="cell">{clock(row.ts)}</span>
          </button>)}
          <div style={{ height: slice.after }}/>
        </div>
      </div>
    </>;
}
