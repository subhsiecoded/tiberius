"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MarketNow from "./market-now";

const HORIZONS = [
    ["intraday", "Intraday", "Today, out by 15:15"],
    ["swing", "Swing", "3-15 days"],
    ["positional", "Positional", "1-6 months"],
    ["longterm", "Long term", "3+ years"]
];
const HORIZON_KEY = "tiberius.advisor.horizon.v1";

const inr = (value, digits = 0) => (Number.isFinite(Number(value))
    ? `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits })}`
    : "-");
const price = (value) => (Number.isFinite(Number(value))
    ? Number(value).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "-");

function marketOpenNow(now = new Date()) {
    const ist = new Date(now.getTime() + (now.getTimezoneOffset() + 330) * 60000);
    const day = ist.getDay();
    const minutes = ist.getHours() * 60 + ist.getMinutes();
    return day !== 0 && day !== 6 && minutes >= 555 && minutes < 940;
}

function readHorizon() {
    if (typeof window === "undefined") return "intraday";
    try {
        const value = window.localStorage.getItem(HORIZON_KEY);
        return HORIZONS.some(([key]) => key === value) ? value : "intraday";
    } catch {
        return "intraday";
    }
}

function settingsFrom(profile) {
    const capital = Number(profile?.trading_capital || profile?.lump_sum || 100000);
    const risk = Number(profile?.risk_per_trade);
    const positions = Number(profile?.max_positions || 5);
    return {
        capital: Number.isFinite(capital) && capital >= 1000 ? capital : 100000,
        riskPct: Number.isFinite(risk) && risk > 0 ? risk : null,
        appetite: ["low", "medium", "high"].includes(profile?.risk) ? profile.risk : "medium",
        maxPositions: Number.isFinite(positions) && positions >= 1 ? Math.min(20, Math.round(positions)) : 5
    };
}

function ProfileBar({ profile, onSave }) {
    const current = settingsFrom(profile);
    const [draft, setDraft] = useState(() => ({
        capital: String(current.capital), risk: current.riskPct ? String(current.riskPct) : "", appetite: current.appetite, positions: String(current.maxPositions)
    }));
    const [note, setNote] = useState("");
    function save(event) {
        event.preventDefault();
        const capital = Number(String(draft.capital).replace(/[,₹\s]/g, ""));
        const risk = Number(draft.risk);
        const positions = Number(draft.positions);
        if (!Number.isFinite(capital) || capital < 1000) return setNote("Capital must be at least ₹1,000");
        if (draft.risk && (!Number.isFinite(risk) || risk < 0.1 || risk > 5)) return setNote("Risk per trade must be 0.1-5%");
        const next = { ...profile, trading_capital: capital, risk: draft.appetite, max_positions: Number.isFinite(positions) && positions >= 1 ? Math.min(20, Math.round(positions)) : 5 };
        if (draft.risk) next.risk_per_trade = risk;
        else delete next.risk_per_trade;
        onSave(next);
        setNote("Saved - ideas re-sized");
    }
    return <form className="desk-profile" onSubmit={save} aria-label="Your trading profile">
      <label><span>Capital</span><input inputMode="decimal" value={draft.capital} onChange={(e) => { setNote(""); setDraft({ ...draft, capital: e.target.value }); }}/></label>
      <label><span>Risk per trade %</span><input inputMode="decimal" placeholder="auto" value={draft.risk} onChange={(e) => { setNote(""); setDraft({ ...draft, risk: e.target.value }); }}/></label>
      <label><span>Appetite</span><select value={draft.appetite} onChange={(e) => { setNote(""); setDraft({ ...draft, appetite: e.target.value }); }}>
        <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label>
      <label><span>Max positions</span><input inputMode="numeric" value={draft.positions} onChange={(e) => { setNote(""); setDraft({ ...draft, positions: e.target.value }); }}/></label>
      <button type="submit">Update</button>
      {note && <span className="desk-note" role="status">{note}</span>}
    </form>;
}

function Confidence({ value }) {
    const v = Math.max(0, Math.min(100, Number(value) || 0));
    return <span className="desk-confidence" title={`${v}% confidence`}><i><s style={{ width: `${v}%` }}/></i><b>{v}%</b></span>;
}

export function trackIdea(idea, quote) {
    const ltp = Number(quote?.ltp);
    if (!Number.isFinite(ltp) || ltp <= 0 || idea.stop == null || !Number.isFinite(Number(idea.entry))) return null;
    const short = idea.side === "short";
    const dir = short ? -1 : 1;
    const entry = Number(idea.entry);
    const stop = Number(idea.stop);
    const [t1, t2] = (idea.targets || []).map(Number);
    const beyond = (level) => Number.isFinite(level) && dir * (ltp - level) >= 0;
    const pnlPct = (100 * dir * (ltp - entry)) / entry;
    if (dir * (ltp - stop) <= 0) return { key: "stopped", label: "Stop hit", ltp, pnlPct };
    if (beyond(t2)) return { key: "target", label: "Target 2 hit", ltp, pnlPct };
    if (beyond(t1)) return { key: "target", label: "Target 1 hit", ltp, pnlPct };
    if (beyond(entry)) return { key: "active", label: "Triggered", ltp, pnlPct };
    const away = Math.abs((100 * (entry - ltp)) / ltp);
    return { key: "waiting", label: `${away.toFixed(2)}% to entry`, ltp, pnlPct: null };
}

function IdeaRow({ idea, index, open, onToggle, onChart, onAsk, onWatch, longterm, quote }) {
    const short = idea.side === "short";
    const targets = (idea.targets || []).map(price).join(" / ") || "-";
    const track = longterm ? null : trackIdea(idea, quote);
    const liveChange = Number(quote?.change_pct);
    return <li className={`desk-idea ${open ? "open" : ""}`}>
      <button type="button" className="desk-idea-main" aria-expanded={open} onClick={onToggle}>
        <span className="desk-rank">{index + 1}</span>
        <span className="desk-stock"><b>{idea.name}</b><small>{idea.symbol?.replace(/\.NS$/, "")}{quote?.ltp ? ` · ${price(quote.ltp)}` : ""}{Number.isFinite(liveChange) ? ` ${liveChange >= 0 ? "+" : ""}${liveChange.toFixed(2)}%` : idea.change_pct != null ? ` · ${idea.change_pct >= 0 ? "+" : ""}${Number(idea.change_pct).toFixed(2)}% today` : ""}</small>
          {track && <em className={`desk-track ${track.key}`}>{track.label}{track.pnlPct != null ? ` ${track.pnlPct >= 0 ? "+" : ""}${track.pnlPct.toFixed(2)}%` : ""}</em>}</span>
        <span className="desk-setup"><em className={short ? "negative" : "positive"}>{short ? "Sell" : "Buy"}</em> {idea.setup}</span>
        <span className="desk-num" data-label="Entry">{price(idea.entry)}</span>
        <span className="desk-num" data-label="Stop">{idea.stop != null ? price(idea.stop) : "-"}</span>
        <span className="desk-num" data-label="Targets">{longterm ? "-" : targets}</span>
        <span className="desk-num" data-label="R:R">{idea.rr ?? "-"}</span>
        <span className="desk-num" data-label="Qty">{idea.qty ? idea.qty.toLocaleString("en-IN") : "-"}</span>
        <span className="desk-num" data-label="Amount">{idea.capital ? inr(idea.capital) : "-"}</span>
        <span className="desk-num" data-label="Confidence"><Confidence value={idea.confidence}/></span>
      </button>
      {open && <div className="desk-detail">
        {(idea.industry || idea.size_note) && <p className="desk-meta">{idea.industry ? `Industry: ${idea.industry}` : ""}{idea.industry && idea.size_note ? " · " : ""}{idea.size_note || ""}</p>}
        <p className="desk-entry">{idea.entry_note}{idea.stop != null ? `; stop ${price(idea.stop)}` : ""}{idea.time_exit ? `; time limit ${idea.time_exit}` : ""}.
          {idea.risk_amount ? ` At ${idea.qty} shares you risk ${inr(idea.risk_amount)} if the stop is hit.` : ""}</p>
        <div className="desk-columns">
          <div><h4>Why</h4><ul>{(idea.reasons || []).map((r) => <li key={r}>{r}</li>)}</ul></div>
          <div><h4>Watch out</h4><ul>{(idea.risks || []).map((r) => <li key={r}>{r}</li>)}</ul></div>
        </div>
        <div className="desk-actions">
          <button type="button" onClick={onChart}>Open chart</button>
          <button type="button" onClick={onWatch}>Add to watchlist</button>
          <button type="button" onClick={onAsk}>Ask tiberius AI about it</button>
        </div>
      </div>}
    </li>;
}

export default function AdvisorDesk({ load, profile, onProfile, onOpenChart, onAsk, onWatch, quotes = {}, onTrack }) {
    const [horizon, setHorizon] = useState(readHorizon);
    const [results, setResults] = useState({});
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [openRow, setOpenRow] = useState(null);
    const [editing, setEditing] = useState(false);
    const request = useRef(0);
    const settings = useMemo(() => settingsFrom(profile), [profile]);
    const data = results[horizon];

    const refresh = useCallback(async (which = horizon) => {
        const id = ++request.current;
        setLoading(true);
        setError("");
        const params = new URLSearchParams({ horizon: which, capital: String(settings.capital), appetite: settings.appetite, max_positions: String(settings.maxPositions) });
        if (settings.riskPct) params.set("risk_pct", String(settings.riskPct));
        try {
            const payload = await load(`ai/advisor?${params}`);
            if (id !== request.current) return;
            if (!payload || typeof payload !== "object" || !Array.isArray(payload.ideas)) throw new Error("The advisor returned an unexpected response");
            setResults((current) => ({ ...current, [which]: payload }));
        } catch (exc) {
            if (id === request.current) setError(exc instanceof Error ? exc.message : "The scan failed");
        } finally {
            if (id === request.current) setLoading(false);
        }
    }, [horizon, load, settings]);

    useEffect(() => {
        try { window.localStorage.setItem(HORIZON_KEY, horizon); } catch { }
        const id = window.setTimeout(() => void refresh(horizon), 0);
        return () => window.clearTimeout(id);
    }, [horizon, refresh]);

    useEffect(() => {
        const every = horizon === "intraday" ? 60000 : 600000;
        const id = window.setInterval(() => {
            if (document.hidden) return;
            if (horizon === "intraday" && !marketOpenNow()) return;
            void refresh(horizon);
        }, every);
        return () => window.clearInterval(id);
    }, [horizon, refresh]);

    const trackKey = (data?.ideas || []).map((i) => i.symbol).join(",");
    useEffect(() => {
        if (!onTrack) return;
        const id = window.setTimeout(() => onTrack(trackKey ? trackKey.split(",") : []), 0);
        return () => window.clearTimeout(id);
    }, [trackKey, onTrack]);
    useEffect(() => () => onTrack?.([]), [onTrack]);

    const updated = data?.generated_at ? new Date(data.generated_at * 1000).toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" }) : null;
    const market = data?.market;
    const longterm = horizon === "longterm";
    const ideas = data?.ideas || [];

    return <section className="desk" aria-label="Personal advisor">
      <header className={editing ? "desk-head editing" : "desk-head"}>
        <div>
          <h2>Your advisor</h2>
          <p>Reads the whole Indian market live and turns it into what to do now, by how long you want to hold - sized for your capital, your risk and today&apos;s conditions.</p>
          <button type="button" className="desk-profile-toggle" aria-expanded={editing} onClick={() => setEditing(!editing)}>
            {inr(settings.capital)} · {settings.appetite} risk · {settings.maxPositions} positions <u>{editing ? "Done" : "Edit"}</u>
          </button>
        </div>
        <ProfileBar key={`${settings.capital}-${settings.riskPct}-${settings.appetite}-${settings.maxPositions}`} profile={profile} onSave={(next) => { onProfile(next); setEditing(false); }}/>
      </header>

      <nav className="desk-tabs" role="tablist" aria-label="Holding period">
        {HORIZONS.map(([key, label, hint]) => <button key={key} type="button" role="tab" aria-selected={horizon === key} onClick={() => { setOpenRow(null); setHorizon(key); }}>
          <b>{label}</b><small>{hint}</small></button>)}
      </nav>

      <MarketNow load={load} horizon={horizon} onPick={onOpenChart}/>

      <div className="desk-context">
        <span>{data?.session_label || "-"}</span>
        {!data?.market_state && market?.nifty_change_pct != null && <span>Nifty <b className={market.nifty_change_pct >= 0 ? "positive" : "negative"}>{market.nifty_change_pct >= 0 ? "+" : ""}{Number(market.nifty_change_pct).toFixed(2)}%</b></span>}
        {!data?.market_state && market?.advancers != null && <span>{market.advancers} up · {market.decliners} down</span>}
        {updated && <span>Scanned {updated} IST{data?.stale ? " (last good scan)" : ""}</span>}
        <button type="button" className="link-button" onClick={() => void refresh(horizon)} disabled={loading}>{loading ? "Scanning…" : "Rescan"}</button>
      </div>

      {data?.summary && <p className="desk-summary">{data.summary}</p>}
      {data?.regime && <p className="desk-regime">{data.regime}</p>}

      {error && !data && <div className="desk-empty" role="alert"><p>{error}</p><button type="button" onClick={() => void refresh(horizon)}>Try again</button></div>}
      {error && data && <p className="desk-warning" role="alert">{error} - showing the last scan.</p>}
      {loading && !data && <div className="desk-loading" aria-live="polite">
        <span className="loading-pulse"/>Scanning the market - {horizon === "intraday" ? "live quotes and 5-minute charts" : horizon === "longterm" ? "five years of history and the businesses behind it" : "daily charts and the trained model"}. This takes up to a minute the first time.
      </div>}

      {ideas.length > 0 && <>
        <div className="desk-grid-head" aria-hidden="true">
          <span>#</span><span>Stock</span><span>Setup</span><span>Entry</span><span>Stop</span><span>Targets</span><span>R:R</span><span>Qty</span><span>Amount</span><span>Confidence</span>
        </div>
        <ol className="desk-list">
          {ideas.map((idea, index) => <IdeaRow key={`${idea.symbol}-${idea.side}`} idea={idea} index={index} longterm={longterm}
            quote={quotes[idea.symbol]} open={openRow === idea.symbol} onToggle={() => setOpenRow(openRow === idea.symbol ? null : idea.symbol)}
            onChart={() => onOpenChart(idea.symbol)} onWatch={() => onWatch(idea.symbol)}
            onAsk={() => onAsk(`Should I ${idea.side === "short" ? "short" : "buy"} ${idea.name}? It's a ${idea.setup.toLowerCase()} on the ${horizon} scan - entry ${price(idea.entry)}${idea.stop != null ? `, stop ${price(idea.stop)}` : ""}.`)}/>)}
        </ol>
      </>}
      {!loading && data && !ideas.length && !error && <div className="desk-empty"><p>{data.summary || "No setups right now."}</p></div>}

      {data?.plan && <p className="desk-plan">{data.plan.note}</p>}
      {data?.exposure && ideas.length > 0 && !longterm && <p className="desk-exposure">Taking the top {data.exposure.positions} uses {inr(data.exposure.capital)} of your {inr(settings.capital)} and risks {inr(data.exposure.risk)} in total if every stop is hit.{data.exposure.slots_note ? ` ${data.exposure.slots_note}.` : ""}</p>}

      {data?.method?.length > 0 && <details className="desk-method"><summary>How this scan works</summary><ul>{data.method.map((m) => <li key={m}>{m}</li>)}</ul></details>}
      <p className="desk-disclaimer">{data?.disclaimer || "Research ideas, not personalised advice from a SEBI-registered adviser. Use the stops."}</p>
    </section>;
}
