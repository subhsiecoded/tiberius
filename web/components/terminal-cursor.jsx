"use client";
import { useEffect, useRef, useState } from "react";
import { displaySymbol, exchangeOf } from "../lib/symbols";
import { tapeStore } from "../lib/tape";

const DWELL_MS = 220;
const CARD = { width: 232, height: 150 };
const money = (v) => (Number.isFinite(Number(v)) && Number(v) > 0 ? Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "-");
const inTerminalTheme = () => document.documentElement.dataset.theme === "terminal";

export function CommandInput({ inputRef, value, onChange, ...rest }) {
    const own = useRef(null);
    const [caret, setCaret] = useState({ at: 0, scroll: 0, focused: false });
    const ref = inputRef || own;
    const sync = () => {
        const element = ref.current;
        if (element)
            setCaret({ at: element.selectionEnd ?? element.value.length, scroll: element.scrollLeft, focused: document.activeElement === element });
    };
    return <span className="command-cell">
      <input {...rest} ref={ref} value={value} autoComplete="off" spellCheck={false} onChange={(event) => { onChange(event); sync(); }} onSelect={sync} onFocus={sync} onBlur={sync} onScroll={sync} onKeyUp={sync}/>
      <i className={`command-caret${caret.focused ? " on" : ""}`} aria-hidden="true" style={{ transform: `translateX(calc(${Math.min(caret.at, value.length)} * 1ch - ${caret.scroll}px))` }}>{value[Math.min(caret.at, value.length)] || " "}</i>
    </span>;
}

function QuoteCard({ hover, quote }) {
    const { symbol, x, y } = hover;
    const row = tapeStore.get(symbol);
    const info = tapeStore.names.get(symbol);
    const fresher = row && (!quote || (row.ts && Date.parse(quote.ts) / 1000 < row.ts));
    const last = fresher ? row.ltp : quote?.ltp;
    const change = Number(fresher ? row.pct : quote?.change_pct);
    const low = Number(quote?.low);
    const high = Number(quote?.high);
    const ranged = low > 0 && high > low && last > 0;
    const volume = quote?.volume ?? row?.volume;
    const left = x + 18 + CARD.width > window.innerWidth ? x - CARD.width - 14 : x + 18;
    const top = y + 18 + CARD.height > window.innerHeight ? y - CARD.height - 10 : y + 18;
    return <div className="hover-quote" role="status" style={{ transform: `translate(${Math.max(4, left)}px, ${Math.max(4, top)}px)` }}>
      <header><b>{displaySymbol(symbol)}</b><span>{info?.exchange || exchangeOf(symbol)}</span></header>
      {info?.name && <p>{info.name}</p>}
      <div><strong>{money(last)}</strong><em className={change > 0 ? "positive" : change < 0 ? "negative" : "dim"}>{Number.isFinite(change) ? `${change > 0 ? "+" : ""}${change.toFixed(2)}%` : ""}</em></div>
      {ranged && <div className="hover-range"><span>{money(low)}</span><i><u style={{ left: `${Math.max(0, Math.min(100, ((last - low) / (high - low)) * 100))}%` }}/></i><span>{money(high)}</span></div>}
      {volume > 0 && <footer>Volume {Number(volume).toLocaleString("en-IN")}</footer>}
    </div>;
}

export default function TerminalCursor({ quotes, load }) {
    const [hover, setHover] = useState(null);
    const [extra, setExtra] = useState({});
    const target = useRef(null);
    useEffect(() => {
        if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches)
            return undefined;
        let timer = null;
        const close = () => {
            window.clearTimeout(timer);
            target.current = null;
            setHover(null);
        };
        const onMove = (event) => {
            const cell = event.target instanceof Element ? event.target.closest("[data-symbol]") : null;
            if (!cell || !inTerminalTheme()) {
                if (target.current)
                    close();
                return;
            }
            const next = { symbol: cell.dataset.symbol, x: event.clientX, y: event.clientY };
            if (target.current === cell) {
                setHover((h) => (h ? { ...h, x: next.x, y: next.y } : h));
                return;
            }
            target.current = cell;
            window.clearTimeout(timer);
            setHover((h) => (h ? next : h));
            timer = window.setTimeout(() => {
                if (target.current === cell)
                    setHover(next);
            }, DWELL_MS);
        };
        const onKey = (event) => {
            const cell = event.target instanceof Element ? event.target.closest("[data-symbol]") : null;
            const list = cell?.closest("[data-cursor-list]");
            if (event.key === "Escape")
                close();
            if (!list || !["ArrowDown", "ArrowUp"].includes(event.key))
                return;
            const cells = [...list.querySelectorAll("[data-symbol]")];
            const next = cells[cells.indexOf(cell) + (event.key === "ArrowDown" ? 1 : -1)];
            if (next) {
                event.preventDefault();
                next.focus();
            }
        };
        document.addEventListener("pointermove", onMove, { passive: true });
        document.addEventListener("pointerdown", close);
        document.addEventListener("keydown", onKey);
        document.addEventListener("scroll", close, { capture: true, passive: true });
        document.documentElement.addEventListener("pointerleave", close);
        return () => {
            window.clearTimeout(timer);
            document.removeEventListener("pointermove", onMove);
            document.removeEventListener("pointerdown", close);
            document.removeEventListener("keydown", onKey);
            document.removeEventListener("scroll", close, { capture: true });
            document.documentElement.removeEventListener("pointerleave", close);
        };
    }, []);
    const symbol = hover?.symbol;
    const known = Boolean(symbol && quotes[symbol]?.high);
    useEffect(() => {
        if (!symbol || known)
            return undefined;
        let live = true;
        const timer = window.setTimeout(async () => {
            try {
                const [quote] = await load(`market/quotes?symbols=${encodeURIComponent(symbol)}`);
                if (live && quote)
                    setExtra({ [symbol]: quote });
            }
            catch {
            }
        }, 250);
        return () => {
            live = false;
            window.clearTimeout(timer);
        };
    }, [symbol, known, load]);
    return hover ? <QuoteCard hover={hover} quote={known ? quotes[symbol] : extra[symbol] || quotes[symbol]}/> : null;
}
