"use client";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { displaySymbol } from "../lib/symbols";
import { tapeStore } from "../lib/tape";

const noop = () => 0;

export function useTape() {
    return useSyncExternalStore(tapeStore.subscribe, tapeStore.snapshot, noop);
}

const money = (v) => (Number.isFinite(Number(v)) ? Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "-");

function Item({ symbol, quote, onSelect, hidden }) {
    const change = Number(quote?.change_pct);
    const known = Number.isFinite(change) && quote;
    return <button type="button" data-symbol={symbol} tabIndex={hidden ? -1 : 0} aria-hidden={hidden || undefined} onClick={() => onSelect(symbol)}>
      <b>{displaySymbol(symbol)}</b><span key={quote?.ltp} className={quote?.move ? (quote.move > 0 ? "tick-up" : "tick-down") : ""}>{quote ? money(quote.ltp) : "-"}</span>
      <em className={known ? (change >= 0 ? "positive" : "negative") : "dim"}>{known ? `${change >= 0 ? "▲" : "▼"} ${Math.abs(change).toFixed(2)}%` : "…"}</em>
    </button>;
}

function Track({ groups, find, onSelect, copy }) {
    return <div className="ticker-track" aria-hidden={copy || undefined}>
      {groups.map((group) => <span className="ticker-group" key={group.label}><i>{group.label}</i>
        {group.symbols.map((symbol) => <Item key={symbol} symbol={symbol} quote={find(symbol)} onSelect={onSelect} hidden={copy}/>)}</span>)}
    </div>;
}

export default function Ticker({ symbols, quotes, onSelect }) {
    const version = useTape();
    const view = useRef(null);
    const [picks, setPicks] = useState({ up: [], down: [], active: [] });
    const [moves, setMoves] = useState(false);
    const ready = version > 0 && tapeStore.rows.size > 0;
    useEffect(() => {
        if (!ready)
            return undefined;
        const choose = () => {
            const m = tapeStore.movers(10);
            setPicks({ up: m.up.map((r) => r.symbol), down: m.down.map((r) => r.symbol), active: m.active.map((r) => r.symbol) });
        };
        const first = window.setTimeout(choose, 0);
        const id = window.setInterval(choose, 45000);
        return () => {
            window.clearTimeout(first);
            window.clearInterval(id);
        };
    }, [ready]);
    const groups = useMemo(() => [
        { label: "Watchlist", symbols }, { label: "Most traded", symbols: picks.active }, { label: "Gainers", symbols: picks.up }, { label: "Losers", symbols: picks.down }
    ].filter((g) => g.symbols.length), [symbols, picks]);
    const count = groups.reduce((n, g) => n + g.symbols.length, 0);
    useEffect(() => {
        const element = view.current;
        if (!element)
            return undefined;
        const measure = () => setMoves(element.firstElementChild.firstElementChild.scrollWidth > element.clientWidth);
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        measure();
        return () => observer.disconnect();
    }, [count]);
    const find = (symbol) => {
        const live = tapeStore.get(symbol);
        const quote = quotes[symbol];
        if (live && (!quote || (live.ts && quote.ts && Date.parse(quote.ts) / 1000 < live.ts)))
            return { ltp: live.ltp, change_pct: live.pct, move: live.move };
        return quote ? { ltp: quote.ltp, change_pct: quote.change_pct, move: live?.move || 0 } : null;
    };
    return <div className={`ticker-tape${moves ? " is-moving" : ""}`} aria-label="Live prices" ref={view}>
      <div className="ticker-lane" style={{ "--ticker-time": `${Math.max(30, count * 3.4)}s` }}>
        <Track groups={groups} find={find} onSelect={onSelect}/>
        {moves && <Track groups={groups} find={find} onSelect={onSelect} copy/>}
      </div>
    </div>;
}
