"use client";
import { useEffect, useRef, useState } from "react";

// ── Minimal, safe Markdown → React renderer ──────────────────────────────
// Builds React elements only (never innerHTML), so model output can't inject
// markup or script. Links are limited to http(s) and open in a new tab.

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((?:https?:\/\/)[^)\s]+\)|(?<![\w*])\*[^*\n]+\*(?!\w)|(?<![\w_])_[^_\n]+_(?!\w))/g;

function renderInline(text, keyPrefix) {
    const parts = String(text).split(INLINE).filter((part) => part !== "");
    return parts.map((part, index) => {
        const key = `${keyPrefix}-${index}`;
        if (part.startsWith("**") && part.endsWith("**") && part.length > 4)
            return <strong key={key}>{part.slice(2, -2)}</strong>;
        if (part.startsWith("`") && part.endsWith("`") && part.length > 2)
            return <code key={key}>{part.slice(1, -1)}</code>;
        const link = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(part);
        if (link)
            return <a key={key} href={link[2]} target="_blank" rel="noopener noreferrer nofollow">{link[1]}</a>;
        if ((part.startsWith("*") && part.endsWith("*")) || (part.startsWith("_") && part.endsWith("_")))
            if (part.length > 2) return <em key={key}>{part.slice(1, -1)}</em>;
        return <span key={key}>{part}</span>;
    });
}

function splitRow(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

export function Markdown({ text }) {
    const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
    const blocks = [];
    let i = 0;
    while (i < lines.length) {
        const line = lines[i];
        const key = `b${i}`;
        if (/^```/.test(line.trim())) {
            const body = [];
            i += 1;
            while (i < lines.length && !/^```/.test(lines[i].trim())) body.push(lines[i++]);
            i += 1;
            blocks.push(<pre key={key}>{body.join("\n")}</pre>);
            continue;
        }
        if (/^\s*\|.*\|\s*$/.test(line)) {
            const rows = [];
            while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
            const cells = rows.filter((row) => !/^\s*\|[\s:|-]+\|\s*$/.test(row)).map(splitRow);
            const [head, ...body] = cells;
            blocks.push(<div className="md-table" key={key}><table>
              {head && <thead><tr>{head.map((cell, c) => <th key={c}>{renderInline(cell, `${key}h${c}`)}</th>)}</tr></thead>}
              <tbody>{body.map((row, r) => <tr key={r}>{row.map((cell, c) => <td key={c}>{renderInline(cell, `${key}${r}-${c}`)}</td>)}</tr>)}</tbody>
            </table></div>);
            continue;
        }
        if (/^\s*>\s?/.test(line)) {
            const quoted = [];
            while (i < lines.length && /^\s*>\s?/.test(lines[i])) quoted.push(lines[i++].replace(/^\s*>\s?/, ""));
            blocks.push(<blockquote key={key}>{renderInline(quoted.join(" "), key)}</blockquote>);
            continue;
        }
        const heading = /^(#{1,6})\s+(.*)$/.exec(line);
        if (heading) {
            blocks.push(<h4 key={key} className={`md-h${heading[1].length}`}>{renderInline(heading[2], key)}</h4>);
            i += 1;
            continue;
        }
        if (/^\s*[-*•]\s+/.test(line)) {
            const items = [];
            while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*•]\s+/, ""));
            blocks.push(<ul key={key}>{items.map((item, n) => <li key={n}>{renderInline(item, `${key}${n}`)}</li>)}</ul>);
            continue;
        }
        if (/^\s*\d+[.)]\s+/.test(line)) {
            const items = [];
            while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+[.)]\s+/, ""));
            blocks.push(<ol key={key}>{items.map((item, n) => <li key={n}>{renderInline(item, `${key}${n}`)}</li>)}</ol>);
            continue;
        }
        if (/^\s*(---|\*\*\*)\s*$/.test(line)) {
            blocks.push(<hr key={key}/>);
            i += 1;
            continue;
        }
        if (!line.trim()) {
            i += 1;
            continue;
        }
        const para = [];
        while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|\s*[-*•]\s+|\s*\d+[.)]\s+|\s*\||\s*>)/.test(lines[i])) para.push(lines[i++]);
        if (!para.length) para.push(lines[i++]);
        blocks.push(<p key={key}>{renderInline(para.join(" "), key)}</p>);
    }
    return <div className="md">{blocks}</div>;
}

// ── Chat overlay ─────────────────────────────────────────────────────────

export const PRESETS = [
    "Why is the market moving today?",
    "Best stocks based on the last 1 year",
    "Should I buy Reliance?",
    "Nifty option chain - PCR and max pain",
    "Best flexi cap mutual funds",
    "Review my portfolio: 50 TCS, 100 HDFC Bank, 200 ITC",
    "Which sectors are leading?",
    "Support and resistance for Infosys",
    "₹10k a month for 20 years - what will it become?",
    "Is the market open tomorrow?"
];

const PROFILE_FIELDS = [
    ["lump_sum", "Lump sum to invest (₹)", "200000"],
    ["monthly", "Monthly SIP (₹)", "10000"],
    ["horizon_years", "Horizon (years)", "5"]
];

function ProfilePanel({ profile, onSave }) {
    const [draft, setDraft] = useState(() => ({ ...profile }));
    const [saved, setSaved] = useState(false);
    function update(key, value) {
        setSaved(false);
        setDraft((current) => ({ ...current, [key]: value }));
    }
    function save(event) {
        event.preventDefault();
        const clean = {};
        for (const [key] of PROFILE_FIELDS) {
            const value = Number(String(draft[key] ?? "").replace(/[,₹\s]/g, ""));
            if (Number.isFinite(value) && value > 0) clean[key] = value;
        }
        if (["low", "medium", "high"].includes(draft.risk)) clean.risk = draft.risk;
        if (typeof draft.goal === "string" && draft.goal.trim()) clean.goal = draft.goal.trim().slice(0, 200);
        onSave(clean);
        setSaved(true);
    }
    return <form className="chat-profile" onSubmit={save}>
      <p>Saved only in this browser and sent with your questions, so every answer and the daily briefing are sized for you.</p>
      {PROFILE_FIELDS.map(([key, label, placeholder]) => <label key={key}><span>{label}</span>
        <input inputMode="decimal" value={draft[key] ?? ""} placeholder={placeholder} onChange={(event) => update(key, event.target.value)}/></label>)}
      <label><span>Risk appetite</span>
        <select value={draft.risk || ""} onChange={(event) => update("risk", event.target.value)}>
          <option value="">Not set</option><option value="low">Low - protect capital</option>
          <option value="medium">Medium - balanced</option><option value="high">High - maximise growth</option>
        </select></label>
      <label><span>Goal (optional)</span>
        <input value={draft.goal ?? ""} maxLength={200} placeholder="e.g. house down-payment in 2031" onChange={(event) => update("goal", event.target.value)}/></label>
      <div className="chat-profile-actions">
        <button type="submit">Save profile</button>
        <button type="button" onClick={() => { setDraft({}); onSave({}); setSaved(true); }}>Clear</button>
        {saved && <span>Saved ✓</span>}
      </div>
    </form>;
}

function CopyButton({ text }) {
    const [copied, setCopied] = useState(false);
    async function copy() {
        try {
            await navigator.clipboard.writeText(text);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
        } catch {
            setCopied(false);
        }
    }
    return <button type="button" onClick={copy} aria-label="Copy answer">{copied ? "Copied" : "Copy"}</button>;
}

function Reasoning({ steps, elapsedMs }) {
    if (!Array.isArray(steps) || !steps.length) return null;
    const seconds = elapsedMs >= 100 ? ` in ${(elapsedMs / 1000).toFixed(1)} s` : "";
    return <details className="chat-reasoning">
      <summary>How Tiberius reasoned <span>{steps.length} steps{seconds}</span></summary>
      <ol>{steps.map((step, index) => <li key={`${index}-${step.title}`}><b>{String(step.title || "")}</b><span>{renderInline(String(step.detail || ""), `r${index}`)}</span></li>)}</ol>
    </details>;
}

function Progress({ steps }) {
    const shown = steps.length ? steps : ["Understanding your question"];
    return <ol className="chat-progress" aria-live="polite">
      {shown.map((label, index) => <li key={label} className={index === shown.length - 1 ? "active" : "done"}>{label}</li>)}
    </ol>;
}

export default function AdvisorChat({ turns, busy, onAsk, onBriefing, onClear, onClose, onStop, onRegenerate, profile, onProfile, initialView = "chat" }) {
    const [draft, setDraft] = useState("");
    const [view, setView] = useState(initialView);
    const scroller = useRef(null);
    const input = useRef(null);

    useEffect(() => {
        input.current?.focus();
    }, [view]);
    useEffect(() => {
        scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
    }, [turns, busy]);
    useEffect(() => {
        const onKey = (event) => { if (event.key === "Escape") onClose(); };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [onClose]);

    function submit(event) {
        event.preventDefault();
        const prompt = draft.trim();
        if (!prompt || busy) return;
        setDraft("");
        onAsk(prompt);
    }
    function onKeyDown(event) {
        if (event.key === "Enter" && !event.shiftKey) submit(event);
    }
    const hasProfile = Object.keys(profile || {}).length > 0;
    const lastAssistant = [...turns].reverse().find((turn) => turn.role === "assistant" && !turn.error && !turn.pending);

    return <div className="overlay-backdrop chat-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="chat-window" aria-label="Tiberius AI">
        <div className="overlay-title"><b>Tiberius AI</b><span className="chat-title-actions">
          <button type="button" className={view === "chat" ? "active" : ""} onClick={() => setView("chat")}>Chat</button>
          <button type="button" onClick={() => { setView("chat"); onBriefing(); }} disabled={busy}>Briefing</button>
          <button type="button" className={view === "profile" ? "active" : ""} onClick={() => setView("profile")}>Profile{hasProfile ? " ✓" : ""}</button>
          <button type="button" onClick={onClear} disabled={busy || !turns.length}>New</button>
          <button type="button" onClick={onClose}>Close</button></span></div>
        {view === "profile" ? <ProfilePanel profile={profile} onSave={(value) => { onProfile(value); }}/> : <>
        <div className="chat-scroll" ref={scroller}>
          {!turns.length && <div className="chat-empty">
            <p>Ask anything about markets, investing or money, in your own words. Tiberius AI works out what you mean, pulls the data it needs - live prices, five years of history, fundamentals, option chains, mutual-fund NAVs, the news - runs its market-trained model and shows you how it reached every answer.</p>
            <p className="chat-hint">Stocks and sectors · today&apos;s moves and why · options positioning · mutual funds · your portfolio · chart levels · global markets, gold, currencies and crypto · IPOs, holidays, tax and the basics.</p>
            {!hasProfile && <p className="chat-hint">Tip: fill in <button type="button" className="link-button" onClick={() => setView("profile")}>your profile</button> once and every answer is sized in rupees for you.</p>}
          </div>}
          {turns.map((turn, index) => <article key={turn.id || index} className={`chat-turn ${turn.role}${turn.error ? " error" : ""}${turn.pending ? " pending" : ""}`}>
            <div className="chat-role">{turn.role === "user" ? "You" : "Tiberius AI"}</div>
            {turn.role === "assistant" && !turn.pending && <Reasoning steps={turn.reasoning} elapsedMs={turn.elapsedMs}/>}
            {turn.role === "user" ? <p className="chat-user-text">{turn.content}</p> : turn.pending ? <Progress steps={turn.progress || []}/> : <Markdown text={turn.content}/>}
            {turn.role === "assistant" && !turn.pending && !turn.error && !turn.stopped && <div className="chat-actions">
              <CopyButton text={turn.content}/>
              {turn === lastAssistant && <button type="button" onClick={onRegenerate} disabled={busy}>Regenerate</button>}
            </div>}
            {Array.isArray(turn.sources) && turn.sources.length > 0 && <div className="chat-sources"><span>Sources</span>{turn.sources.slice(0, 8).map((source) => /^https?:\/\//i.test(source.url) && <a key={source.url} href={source.url} target="_blank" rel="noopener noreferrer nofollow">{String(source.title || source.url).slice(0, 90)}</a>)}</div>}
            {turn === lastAssistant && !busy && turn === turns[turns.length - 1] && Array.isArray(turn.suggestions) && turn.suggestions.length > 0 && <div className="chat-followups">{turn.suggestions.map((text) => <button type="button" key={text} onClick={() => onAsk(text)}>{text} ↵</button>)}</div>}
          </article>)}

        </div>
        <div className="chat-presets">{PRESETS.map((preset) => <button type="button" key={preset} disabled={busy} onClick={() => onAsk(preset)}>{preset}</button>)}</div>
        <form className="chat-input" onSubmit={submit}>
          <textarea ref={input} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={onKeyDown} maxLength={4000} rows={2} placeholder="Ask anything, e.g. what should I buy based on the last 1 year? I have ₹2 lakh, moderate risk" aria-label="Ask Tiberius AI"/>
          {busy ? <button type="button" className="chat-stop" onClick={onStop}>Stop</button>
                : <button type="submit" disabled={!draft.trim()}>Ask</button>}
        </form>
        </>}
        <p className="chat-foot">AI-generated research, not advice from a SEBI-registered adviser. Your conversation stays in this tab.</p>
      </section>
    </div>;
}
