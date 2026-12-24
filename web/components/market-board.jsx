"use client";

import { useEffect, useRef, useState } from "react";
import { displaySymbol } from "../lib/symbols";

const POLL_MS = 1500;
const clampPoll = (ms) => Math.min(30000, Math.max(800, Number(ms) || POLL_MS));

function fmt(value, digits = 2) {
    const n = Number(value);
    if (value == null || !Number.isFinite(n)) return "-";
    return n.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
function pct(value) {
    const n = Number(value);
    if (value == null || !Number.isFinite(n)) return "-";
    return `${n > 0 ? "+" : ""}${n.toFixed(2)}%`;
}
function tone(value) {
    return value > 0 ? "positive" : value < 0 ? "negative" : "dim";
}
function compact(value) {
    const n = Number(value) || 0;
    if (n >= 1e7) return `₹${(n / 1e7).toLocaleString("en-IN", { maximumFractionDigits: n >= 1e9 ? 0 : 1 })} Cr`;
    if (n >= 1e5) return `₹${(n / 1e5).toLocaleString("en-IN", { maximumFractionDigits: 1 })} L`;
    return `₹${Math.round(n).toLocaleString("en-IN")}`;
}
function istTime(ts) {
    const n = Number(ts);
    if (!Number.isFinite(n) || n <= 0) return "";
    return new Date(n * 1000).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false });
}
function heat(change) {
    const p = Math.max(-3, Math.min(3, Number(change) || 0));
    const alpha = 0.08 + (0.55 * Math.abs(p)) / 3;
    return `color-mix(in srgb, var(${p >= 0 ? "--up" : "--down"}) ${(alpha * 62).toFixed(1)}%, transparent)`;
}
function short(symbol) {
    return displaySymbol(symbol);
}
const SEGMENT_LABELS = { NORMAL_OPEN: "Open", NORMAL_CLOSE: "Closed", PRE_OPEN_START: "Pre-open", PRE_OPEN_END: "Pre-open ended", CLOSING_START: "Closing", CLOSING_END: "Closed" };
const SEGMENT_NAMES = { NSE_EQ: "NSE equity", BSE_EQ: "BSE equity", NSE_INDEX: "NSE indices", BSE_INDEX: "BSE indices", NSE_FO: "NSE F&O", BSE_FO: "BSE F&O" };

function IndexCard({ row, flash, open }) {
    const hasRange = Number.isFinite(Number(row.high)) && Number.isFinite(Number(row.low)) && Number(row.high) > Number(row.low);
    const position = hasRange ? Math.max(0, Math.min(100, ((row.ltp - row.low) / (row.high - row.low)) * 100)) : null;
    return <article className="index-card" data-symbol={row.symbol}>
      <header><span>{row.label}</span>{row.live && open && <em className="live-pill">Live</em>}</header>
      <strong key={`${row.symbol}-${row.ltp}`} className={flash ? `flash-${flash}` : ""}>{fmt(row.ltp)}</strong>
      <span className={tone(row.change_pct)}>{row.change != null ? `${row.change > 0 ? "+" : ""}${fmt(row.change)}` : ""} {pct(row.change_pct)}</span>
      {position != null && <div className="day-range" aria-label={`Day range ${fmt(row.low)} to ${fmt(row.high)}`}>
        <i style={{ left: `${position}%` }}/>
        <small>{fmt(row.low, 0)}</small><small>{fmt(row.high, 0)}</small>
      </div>}
    </article>;
}

function Breadth({ label, data }) {
    if (!data || !data.total) return null;
    const share = (n) => `${((n / data.total) * 100).toFixed(1)}%`;
    return <div className="breadth">
      <div className="breadth-head"><span>{label}</span><span><b className="positive">{data.advancers}</b> up · <b className="negative">{data.decliners}</b> down{data.unchanged ? ` · ${data.unchanged} flat` : ""}</span></div>
      <div className="breadth-bar" role="img" aria-label={`${data.advancers} advancing, ${data.decliners} declining`}>
        <i className="adv" style={{ width: share(data.advancers) }}/><i className="unch" style={{ width: share(data.unchanged) }}/><i className="dec" style={{ width: share(data.decliners) }}/>
      </div>
    </div>;
}

function SectorBars({ rows }) {
    if (!rows.length) return <p className="board-empty">Sector indices appear once prices load.</p>;
    const max = Math.max(1, ...rows.map((r) => Math.abs(Number(r.change_pct) || 0)));
    return <ul className="sector-bars">
      {rows.map((r) => {
            const value = Number(r.change_pct) || 0;
            const width = `${(Math.abs(value) / max) * 50}%`;
            return <li key={r.symbol}><span>{r.label}</span>
              <div className="sector-track"><i className={value >= 0 ? "up" : "down"} style={value >= 0 ? { left: "50%", width } : { right: "50%", width }}/></div>
              <em className={tone(value)}>{pct(value)}</em></li>;
        })}
    </ul>;
}

function MoverTable({ title, rows, onSelect, selected, turnover }) {
    return <section className="board-panel">
      <h3>{title}</h3>
      {rows.length ? <table className="mover-table"><tbody>
        {rows.map((r) => <tr key={r.symbol} data-symbol={r.symbol} className={r.symbol === selected ? "selected" : ""} onClick={() => onSelect(r.symbol)}>
          <th scope="row">{short(r.symbol)}</th><td>{fmt(r.ltp)}</td><td className={tone(r.change_pct)}>{turnover ? compact(r.turnover) : pct(r.change_pct)}</td>
        </tr>)}
      </tbody></table> : <p className="board-empty">Waiting for prices.</p>}
    </section>;
}

function Depth({ quote, open }) {
    const depth = (Array.isArray(quote?.depth) ? quote.depth.slice(0, 5) : []).filter((d) => Number(d.bid) > 0 || Number(d.ask) > 0);
    if (!depth.length) {
        return <p className="board-empty">{open ? "No bids or offers are showing for this stock right now." : "The order book is empty while the market is closed. Bids and offers return at the 09:00 IST pre-open."}</p>;
    }
    const max = Math.max(1, ...depth.flatMap((d) => [d.bid_qty || 0, d.ask_qty || 0]));
    const buy = Number(quote.total_buy_qty) || 0;
    const sell = Number(quote.total_sell_qty) || 0;
    return <>
      <table className="depth-table">
        <thead><tr><th>Bid qty</th><th>Bid</th><th>Ask</th><th>Ask qty</th></tr></thead>
        <tbody>{depth.map((d, i) => <tr key={i}>
          <td><i className="bid-bar" style={{ width: `${((d.bid_qty || 0) / max) * 100}%` }}/>{(d.bid_qty || 0).toLocaleString("en-IN")}</td>
          <td className="positive">{Number(d.bid) > 0 ? fmt(d.bid) : "-"}</td><td className="negative">{Number(d.ask) > 0 ? fmt(d.ask) : "-"}</td>
          <td><i className="ask-bar" style={{ width: `${((d.ask_qty || 0) / max) * 100}%` }}/>{(d.ask_qty || 0).toLocaleString("en-IN")}</td>
        </tr>)}</tbody>
      </table>
      {buy + sell > 0 && <div className="imbalance">
        <div className="breadth-bar"><i className="adv" style={{ width: `${(buy / (buy + sell)) * 100}%` }}/><i className="dec" style={{ width: `${(sell / (buy + sell)) * 100}%` }}/></div>
        <span>Total buy {buy.toLocaleString("en-IN")} · sell {sell.toLocaleString("en-IN")}{quote.avg_price ? ` · avg price ${fmt(quote.avg_price)}` : ""}</span>
      </div>}
    </>;
}

function FeedHealth({ feed, refreshMs }) {
    if (feed.mode === "rest" || feed.provider !== "exchange") {
        return <dl className="feed-list">
          <div><dt>Source</dt><dd><span className={`status-dot ${feed.connected ? "live" : "reconnecting"}`}/> {feed.label}</dd></div>
          <div><dt>Refresh</dt><dd>every {refreshMs >= 1000 ? `${(refreshMs / 1000).toFixed(refreshMs % 1000 ? 1 : 0)} s` : `${refreshMs} ms`}{feed.session === "closed" ? " (market closed)" : ""}</dd></div>
          {typeof feed.latency_ms === "number" && <div><dt>Round trip</dt><dd>{feed.latency_ms} ms to the exchange data API</dd></div>}
          {feed.instruments > 0 && <div><dt>Instruments</dt><dd>{feed.instruments} priced from the exchange</dd></div>}
          {feed.note && <p className="board-empty">{feed.note}</p>}
          {feed.error && <p className="negative">{feed.error}</p>}
        </dl>;
    }
    const segments = Object.entries(feed.segments || {}).filter(([key]) => SEGMENT_NAMES[key]);
    return <dl className="feed-list">
      <div><dt>Source</dt><dd><span className={`status-dot ${feed.connected ? "live" : "reconnecting"}`}/> {feed.label}</dd></div>
      <div><dt>Feed latency</dt><dd>{feed.latency_ms?.p50 != null ? `${feed.latency_ms.p50} ms median, ${feed.latency_ms.p95} ms p95` : "measuring…"}</dd></div>
      <div><dt>Throughput</dt><dd>{feed.ticks_per_second} ticks/s across {Number(feed.subscribed || 0).toLocaleString("en-IN")} instruments{feed.with_depth ? `, ${feed.with_depth} with depth` : ""}</dd></div>
      {segments.map(([key, value]) => <div key={key}><dt>{SEGMENT_NAMES[key]}</dt><dd>{SEGMENT_LABELS[value] || value}</dd></div>)}
      {feed.error && !feed.connected && <p className="negative">{feed.error}</p>}
    </dl>;
}

export default function MarketBoard({ load, selected, selectedQuote, onSelect, onOpenChart }) {
    const [board, setBoard] = useState(null);
    const [error, setError] = useState("");
    const [flash, setFlash] = useState({});
    const previous = useRef({});

    const pollMs = useRef(POLL_MS);
    const lastPush = useRef(0);
    useEffect(() => {
        let alive = true;
        let timer;
        function apply(data) {
            const changes = {};
            const rows = [...(data.headline || []), ...(data.sectors || []), ...(data.heatmap || []).flatMap((g) => g.tiles || [])];
            for (const row of rows) {
                const before = previous.current[row.symbol];
                if (before != null && row.ltp !== before) changes[row.symbol] = row.ltp > before ? "up" : "down";
                previous.current[row.symbol] = row.ltp;
            }
            pollMs.current = clampPoll(data.refresh_ms);
            setBoard(data);
            setFlash(changes);
            setError("");
        }
        const onPush = (event) => { if (alive && event.detail) { lastPush.current = Date.now(); apply(event.detail); } };
        window.addEventListener("tb-board", onPush);
        async function refresh() {
            const pushed = Date.now() - lastPush.current < 5000;
            if ((typeof document !== "undefined" && document.hidden) || pushed) {
                timer = setTimeout(refresh, pushed ? 5000 : pollMs.current);
                return;
            }
            try {
                const data = await load();
                if (!alive) return;
                apply(data);
            } catch (exc) {
                if (alive) setError(exc instanceof Error ? exc.message : "Board unavailable");
            }
            if (alive) timer = setTimeout(refresh, pollMs.current);
        }
        const wake = () => { if (!document.hidden) { clearTimeout(timer); void refresh(); } };
        document.addEventListener("visibilitychange", wake);
        void refresh();
        return () => {
            alive = false;
            clearTimeout(timer);
            document.removeEventListener("visibilitychange", wake);
            window.removeEventListener("tb-board", onPush);
        };
    }, [load]);

    if (!board) {
        return <section className="board" aria-label="Market board"><div className="board-loading">
          {error ? <><strong className="negative">Market board unavailable</strong><span>{error}</span></> : <><span className="loading-pulse"/>Loading the market board…</>}
        </div></section>;
    }
    const status = board.market_status || {};
    const feed = board.feed || {};
    const heatmap = board.heatmap || [];
    const breadth = board.breadth || {};
    return <section className="board" aria-label="Market board">
      <div className="board-status">
        <span className={`board-session ${status.open ? "open" : ""}`}>{status.label || "Market"}</span>
        <span>{feed.label}{feed.mode === "stream" && feed.latency_ms?.p50 != null ? ` · ${feed.latency_ms.p50} ms` : ""}
          {feed.mode === "rest" && status.open ? ` · updates every ${(clampPoll(board.refresh_ms) / 1000).toFixed(clampPoll(board.refresh_ms) % 1000 ? 1 : 0)} s` : ""}</span>
        {board.as_of && <span>Last tick {istTime(board.as_of)} IST</span>}
        {error && <span className="negative">Reconnecting…</span>}
      </div>

      <div className="board-headline">
        {(board.headline || []).map((row) => <IndexCard key={row.symbol} row={row} flash={flash[row.symbol]} open={Boolean(status.open)}/>)}
      </div>

      <div className="board-grid">
        <section className="board-panel board-heatmap">
          <h3>Nifty 50 by industry <small>{board.constituents_source === "NSE" ? "NSE's current constituent list" : "built-in constituent list"}</small></h3>
          {heatmap.length ? <div className="heat-groups">{heatmap.map((group) => <div className="heat-group" key={group.industry}
            style={{ flexGrow: group.tiles.length, flexBasis: `${Math.min(group.tiles.length, 6) * 102}px` }}>
            <div className="heat-group-head"><span>{group.industry}</span><em className={tone(group.avg_change_pct)}>{pct(group.avg_change_pct)}</em></div>
            <div className="heat-tiles">
              {group.tiles.map((t) => <button type="button" data-symbol={t.symbol} key={`${t.symbol}-${t.ltp}`}
                className={`heat-tile ${flash[t.symbol] ? `flash-${flash[t.symbol]}` : ""} ${t.symbol === selected ? "selected" : ""}`}
                style={{ background: heat(t.change_pct) }} onClick={() => onSelect(t.symbol)}
                title={`${t.name}: ₹${fmt(t.ltp)} (${pct(t.change_pct)})`}>
                <b>{short(t.symbol)}</b><span>{pct(t.change_pct)}</span>
              </button>)}
            </div>
          </div>)}</div> : <p className="board-empty">Waiting for Nifty 50 prices.</p>}
        </section>

        <aside className="board-side">
          <section className="board-panel"><h3>Breadth</h3>
            <Breadth label="Nifty 50" data={breadth.nifty50}/>
            <Breadth label="All NSE stocks" data={breadth.market}/>
          </section>
          <section className="board-panel"><h3>Sector rotation <small>today</small></h3><SectorBars rows={board.sectors || []}/></section>
          {(board.global || []).length > 0 && <section className="board-panel"><h3>Global</h3>
            <table className="mover-table"><tbody>{board.global.map((r) => <tr key={r.symbol}><th scope="row">{r.label}</th><td>{fmt(r.ltp)}</td><td className={tone(r.change_pct)}>{pct(r.change_pct)}</td></tr>)}</tbody></table>
          </section>}
        </aside>
      </div>

      <div className="board-lower">
        <MoverTable title="Nifty 50 gainers" rows={board.movers?.gainers || []} onSelect={onSelect} selected={selected}/>
        <MoverTable title="Nifty 50 losers" rows={board.movers?.losers || []} onSelect={onSelect} selected={selected}/>
        <MoverTable title="Most traded" rows={board.movers?.active || []} onSelect={onSelect} selected={selected} turnover/>
        <section className="board-panel board-depth">
          <h3>Depth · {short(selected)} <button type="button" onClick={onOpenChart}>Open chart</button></h3>
          {selectedQuote?.ltp != null && <p className="depth-quote"><strong>{fmt(selectedQuote.ltp)}</strong> <span className={tone(selectedQuote.change_pct)}>{pct(selectedQuote.change_pct)}</span>{selectedQuote.feed === "exchange" && status.open && <em className="live-pill">Live</em>}</p>}
          <Depth quote={selectedQuote} open={Boolean(status.open)}/>
        </section>
        <section className="board-panel board-feed"><h3>Data feed</h3><FeedHealth feed={feed} refreshMs={clampPoll(board.refresh_ms)}/></section>
      </div>
    </section>;
}
