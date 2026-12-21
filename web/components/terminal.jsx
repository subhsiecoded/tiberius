"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MarketChart from "./market-chart";
import AdvisorChat from "./advisor-chat";
import { askStream } from "../lib/advisor-stream";
import FunctionsDesk from "./functions/functions-desk";
import Icon, { IconLabel } from "./icons";
import { evaluateAlerts, describeAlert, parseAlert, parseFunction } from "../lib/functions";
import MarketBoard from "./market-board";
import ThemeSwitch from "./theme-switch";
import AdvisorDesk from "./advisor-desk";
import PanelBoundary from "./panel-boundary";
import BrandMark from "./brand-mark";
import { displaySymbol, exchangeOf } from "../lib/symbols";
const DEFAULT_SYMBOLS = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "^NSEI", "^NSEBANK", "BTC-USD", "AAPL"];
const INTERVALS = ["1m", "5m", "15m", "1h", "1d", "1w"];
const CATEGORIES = ["gainers", "losers", "active", "turnover", "unusual-volume", "all"];
const RESERVED = new Set(["INDIA-MOVERS", "INDIA", "SCREENER", "NSE", "MOVERS", "GAINERS", "LOSERS", "ACTIVE", "TURNOVER", "UNUSUAL-VOLUME"]);
const SYMBOL_ALIASES = { NVIDIA: "NVDA", "NVIDIA CORP": "NVDA", "NVIDIA CORPORATION": "NVDA" };
const SYMBOL_RE = /^[A-Z0-9^][A-Z0-9.^=_-]{0,31}$/;
const BLOCKS = " ▁▂▃▄▅▆▇█";
async function api(path, init) {
    const endpoint = `/api/backend/${path.replace(/^\//, "")}`;
    let response;
    try {
        response = await fetch(endpoint, {
            ...init,
            cache: "no-store",
            headers: { ...(init?.headers || {}) },
        });
    } catch (error) {
        const message = error instanceof Error ? error.message : "Network request failed";
        throw new Error(message || "Market-data backend is unreachable");
    }

    let payload;
    try {
        payload = await response.json();
    } catch {
        payload = null;
    }
    if (!response.ok) {
        const detail = payload && typeof payload === "object" && "detail" in payload
            ? String(payload.detail)
            : `Request failed (${response.status})`;
        throw new Error(detail);
    }
    return payload;
}
const fetchBoard = () => api("market/board");
function cleanSymbols(values) {
    const cleaned = [];
    for (const value of values) {
        const raw = value.trim().toUpperCase();
        const symbol = SYMBOL_ALIASES[raw] || raw;
        if (symbol && !RESERVED.has(symbol) && SYMBOL_RE.test(symbol) && !cleaned.includes(symbol))
            cleaned.push(symbol);
    }
    return cleaned;
}
function resample(values, width) {
    if (!values.length)
        return Array(width).fill(0);
    if (width <= 1)
        return [values[values.length - 1]];
    if (values.length >= width) {
        return Array.from({ length: width }, (_, i) => values[Math.round(i * (values.length - 1) / (width - 1))]);
    }
    return Array.from({ length: width }, (_, i) => values[Math.min(Math.floor(i * values.length / width), values.length - 1)]);
}
function renderChart(prices, width, height) {
    if (!prices.length)
        return { lines: [], directions: [], lo: 0, hi: 0 };
    const sampled = resample(prices, width);
    if (!sampled.length)
        return { lines: [], directions: [], lo: 0, hi: 0 };
    const lo = Math.min(...sampled);
    const hi = Math.max(...sampled);
    const range = (hi - lo) || 1;
    const levels = sampled.map((price) => Math.min(Math.max(Math.round((price - lo) / range * height * 8), 0), height * 8));
    const lines = [];
    for (let row = 0; row < height; row += 1) {
        const fromBottom = height - 1 - row;
        const base = fromBottom * 8;
        lines.push(levels.map((level) => BLOCKS[Math.min(Math.max(level - base, 0), 8)]));
    }
    const directions = sampled.map((price, index) => index === 0 || price >= sampled[index - 1]);
    return { lines, directions, lo, hi };
}
function number(value, decimals = 2, fallback = "-") {
    if (value === null || value === undefined || value === "")
        return fallback;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed.toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) : fallback;
}
function compact(value) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed))
        return "-";
    for (const [unit, divisor] of [["Cr", 10000000], ["L", 100000], ["K", 1000]]) {
        if (Math.abs(parsed) >= divisor)
            return `${(parsed / divisor).toFixed(2)}${unit}`;
    }
    return parsed.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}
function parseCommand(raw) {
    const parts = raw.trim().split(/\s+/).filter(Boolean);
    if (!parts.length)
        return { verb: "", args: [] };
    const verb = parts[0].toLowerCase();
    const known = new Set(["add", "watch", "rm", "remove", "unwatch", "select", "sel", "search", "find", "india", "movers", "india-movers", "screener", "nse", "news", "interval", "int", "ai-suggest", "ai", "ask", "research", "deep", "chat", "briefing", "profile", "ipo", "ipos", "board", "dashboard", "terminal", "quit", "exit", "help", "?", "learn", "course", "define", "glossary"]);
    if (!known.has(verb)) {
        if (parts.length >= 3 || /\?\s*$/.test(raw))
            return { verb: "ask", args: parts };
        return { verb: "select", args: [parts[0].toUpperCase()] };
    }
    const keepCase = ["search", "find", "india", "ai-suggest", "ai", "ask", "research", "deep", "chat", "learn", "course", "define", "glossary"];
    return { verb, args: parts.slice(1).map((value) => keepCase.includes(verb) ? value : value.toUpperCase()) };
}
const AI_KEYWORDS = new Set(["india", "nse", "watchlist", "wl"]);
function looksLikeQuestion(args) {
    return args.some((token) => /[?"]/.test(token))
        || args.some((token) => /^[a-z][a-z',]*$/.test(token) && !AI_KEYWORDS.has(token));
}
const AI_HORIZONS = ["5", "10", "20"];
const AI_RISKS = ["low", "medium", "high"];
function parseAiArgs(args, watchlist) {
    const options = { horizon: "10", risk: "medium", top: "5", universe: "custom", symbols: [] };
    const errors = [];
    for (const token of args) {
        const lower = token.toLowerCase();
        const [key, value] = lower.includes("=") ? lower.split("=", 2) : [lower, ""];
        if (["h", "horizon", "days"].includes(key) && value) {
            if (AI_HORIZONS.includes(value)) options.horizon = value; else errors.push(`horizon must be ${AI_HORIZONS.join("|")}`);
        } else if (key === "risk" && value) {
            if (AI_RISKS.includes(value)) options.risk = value; else errors.push(`risk must be ${AI_RISKS.join("|")}`);
        } else if (["top", "n"].includes(key) && value) {
            const n = Number(value);
            if (Number.isInteger(n) && n >= 1 && n <= 10) options.top = String(n); else errors.push("top must be 1-10");
        } else if (lower === "india" || lower === "nse") {
            options.universe = "india";
        } else if (lower === "watchlist" || lower === "wl") {
            options.symbols.push(...watchlist);
        } else {
            options.symbols.push(token);
        }
    }
    options.symbols = cleanSymbols(options.symbols);
    if (!options.symbols.length && options.universe !== "india") options.symbols = cleanSymbols(watchlist);
    return { options, errors };
}
const PROFILE_KEY = "tiberius.advisor.profile.v1";
const ALERTS_KEY = "tiberius.alerts.v1";
const FUNCTION_VERBS = new Set(["top", "brief", "am", "morning", "trends", "trend", "nt", "cn", "comp", "compare", "vs", "bt", "backtest", "port", "portfolio", "pf", "alrt", "alert", "alerts", "gp", "most", "eqs", "func", "functions", "menu"]);
function readStored(key, fallback) {
    if (typeof window === "undefined") return fallback;
    try {
        const raw = window.localStorage.getItem(key);
        return raw ? JSON.parse(raw) : fallback;
    } catch {
        return fallback;
    }
}
const CHAT_KEY = "tiberius.chat.v1";
let turnSequence = 0;
function nextTurnId() {
    turnSequence += 1;
    return `t${turnSequence}-${Math.round(clockMs())}`;
}
function clockMs() {
    return typeof performance !== "undefined" ? performance.timeOrigin + performance.now() : 0;
}
function readSession(key, fallback) {
    if (typeof window === "undefined") return fallback;
    try {
        const raw = window.sessionStorage.getItem(key);
        const value = raw ? JSON.parse(raw) : fallback;
        return Array.isArray(fallback) && !Array.isArray(value) ? fallback : value;
    } catch {
        return fallback;
    }
}
function dropLastAnswer(turns) {
    const copy = [...turns];
    while (copy.length && copy[copy.length - 1].role === "assistant") copy.pop();
    return copy;
}
function writeStored(key, value) {
    try {
        if (value === null || (typeof value === "object" && !Object.keys(value).length)) window.localStorage.removeItem(key);
        else window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
    }
}
function calculateIndicators(candles) {
    const closes = Array.isArray(candles)
        ? candles.map((row) => Number(row?.close)).filter(Number.isFinite)
        : [];
    if (!closes.length) return {};
    const average = (values) => values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
    const ema = (period) => {
        const multiplier = 2 / (period + 1);
        let value = closes[0];
        for (let index = 1; index < closes.length; index += 1) value = closes[index] * multiplier + value * (1 - multiplier);
        return value;
    };
    let rsi14 = null;
    if (closes.length >= 15) {
        const changes = closes.slice(-15).slice(1).map((value, index) => value - closes.slice(-15)[index]);
        const gains = changes.map((value) => Math.max(value, 0));
        const losses = changes.map((value) => Math.max(-value, 0));
        const avgGain = average(gains);
        const avgLoss = average(losses);
        rsi14 = avgGain === 0 && avgLoss === 0 ? 50 : avgLoss === 0 ? 100 : 100 - (100 / (1 + avgGain / avgLoss));
    }
    return {
        sma20: closes.length >= 20 ? average(closes.slice(-20)) : null,
        ema12: ema(12),
        ema26: ema(26),
        rsi14,
    };
}

export function marketSession(now = new Date()) {
    const ist = new Date(now.getTime() + (now.getTimezoneOffset() + 330) * 60000);
    const day = ist.getDay();
    const minutes = ist.getHours() * 60 + ist.getMinutes();
    if (day === 0 || day === 6) return "closed";
    if (minutes >= 540 && minutes < 555) return "pre-open";
    if (minutes >= 555 && minutes < 940) return "open";
    return "closed";
}
const INTERVAL_SECONDS = { "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400, "1w": 604800 };
function candleSeconds(ts) {
    if (typeof ts === "number") return ts > 1e11 ? ts / 1000 : ts;
    const parsed = Date.parse(ts);
    return Number.isFinite(parsed) ? parsed / 1000 : NaN;
}
export function withLiveBar(candles, quote, interval) {
    const last = candles.at(-1);
    const ltp = Number(quote?.ltp);
    if (!last || !Number.isFinite(ltp) || ltp <= 0) return candles;
    const step = INTERVAL_SECONDS[interval] || 86400;
    const lastStart = candleSeconds(last.ts);
    const quoteTs = candleSeconds(quote.ts) || Date.now() / 1000;
    if (!Number.isFinite(lastStart) || quoteTs < lastStart) return candles;
    if (quoteTs < lastStart + step || step >= 86400) {
        if (step >= 86400 && quoteTs >= lastStart + step && marketSession() !== "closed") {
            const open = Number(quote.open) || ltp;
            return [...candles, { ts: new Date(quoteTs * 1000).toISOString(), open, high: Math.max(Number(quote.high) || ltp, ltp), low: Math.min(Number(quote.low) || ltp, ltp), close: ltp, volume: Number(quote.volume) || 0 }];
        }
        const high = Math.max(Number(last.high) || ltp, ltp);
        const low = Math.min(Number(last.low) || ltp, ltp);
        if (last.close === ltp && last.high === high && last.low === low) return candles;
        return [...candles.slice(0, -1), { ...last, close: ltp, high, low }];
    }
    const start = lastStart + Math.floor((quoteTs - lastStart) / step) * step;
    return [...candles, { ts: new Date(start * 1000).toISOString(), open: ltp, high: ltp, low: ltp, close: ltp, volume: 0 }];
}
function formatUtcTime(date) {
    return `${date.toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour12: false })} IST`;
}
function formatMarketDate(value) {
    if (value === null || value === undefined || value === "") return "-";
    const numeric = Number(value);
    const date = new Date(Number.isFinite(numeric) && Math.abs(numeric) < 1e12 ? numeric * 1000 : value);
    return Number.isNaN(date.getTime()) ? "-" : date.toLocaleDateString();
}
function TrialBar({ trial }) {
    const [left, setLeft] = useState(() => Math.max(0, trial.endsAt - clockMs()));
    useEffect(() => {
        let done = false;
        const tick = () => {
            const remaining = Math.max(0, trial.endsAt - clockMs());
            setLeft(remaining);
            if (remaining <= 0 && !done) {
                done = true;
                fetch("/api/logout", { method: "POST" }).finally(() => window.location.replace("/login?trial=ended"));
            }
        };
        const id = window.setInterval(tick, 1000);
        return () => window.clearInterval(id);
    }, [trial.endsAt]);
    const minutes = Math.floor(left / 60000);
    const seconds = Math.floor((left % 60000) / 1000);
    return <div className={`trial-bar${left < 5 * 60000 ? " trial-ending" : ""}`} role="status">
      <span><b>Free trial</b> {minutes}:{String(seconds).padStart(2, "0")} left</span>
      <span className="trial-detail">Includes {trial.aiQuestions} AI questions. Read-only, nothing is saved to an account.</span>
      <Link href="/login">Sign in with an access code</Link>
    </div>;
}

export default function Terminal({ trial = null }) {
    const router = useRouter();
    const [watchlist, setWatchlist] = useState(DEFAULT_SYMBOLS);
    const [selected, setSelected] = useState("RELIANCE.NS");
    const [quotes, setQuotes] = useState({});
    const [tracked, setTracked] = useState([]);
    const [candles, setCandles] = useState([]);
    const [indicators, setIndicators] = useState({});
    const [interval, setIntervalValue] = useState("1d");
    const [status, setStatus] = useState("connecting");
    const [pollOk, setPollOk] = useState(false);
    const [clock, setClock] = useState(null);
    const [command, setCommand] = useState("");
    const [feedback, setFeedback] = useState("type help for commands · / to focus command bar");
    const [busy, setBusy] = useState(false);
    const [sideMode, setSideMode] = useState("topbook");
    const [sideTitle, setSideTitle] = useState("Quote");
    const [sideData, setSideData] = useState(null);
    const [activeSideTab, setActiveSideTab] = useState("topbook");
    const [lastSearchQuery, setLastSearchQuery] = useState("");
    const [sideLoading, setSideLoading] = useState(false);
    const [sideError, setSideError] = useState("");
    const [notices, setNotices] = useState([]);
    const [screenerOpen, setScreenerOpen] = useState(false);
    const [screener, setScreener] = useState(null);
    const [screenerCategory, setScreenerCategory] = useState("gainers");
    const [screenerFilter, setScreenerFilter] = useState("");
    const [screenerLive, setScreenerLive] = useState(true);
    const [screenerBusy, setScreenerBusy] = useState(false);
    const [detailRow, setDetailRow] = useState(null);
    const [showHelp, setShowHelp] = useState(false);
    const [chatOpen, setChatOpen] = useState(false);
    const [chatTurns, setChatTurns] = useState(() => readSession(CHAT_KEY, []).filter((turn) => !turn.pending));
    const chatAbort = useRef(null);
    const [chatBusy, setChatBusy] = useState(false);
    const [chatView, setChatView] = useState("chat");
    const [mobileView, setMobileView] = useState("chart");
    const [boardOpen, setBoardOpen] = useState(true);
    const [deskOpen, setDeskOpen] = useState(false);
    const [functionsOpen, setFunctionsOpen] = useState(false);
    const [fnCommand, setFnCommand] = useState("TOP");
    const [alerts, setAlertsState] = useState(() => readStored(ALERTS_KEY, []));
    const setAlerts = (next) => {
        setAlertsState(next);
        writeStored(ALERTS_KEY, next);
    };
    const showView = (view) => {
        setDeskOpen(view === "advisor");
        setBoardOpen(view === "board");
        setFunctionsOpen(view === "functions");
    };
    const openFunction = (raw) => {
        const f = parseFunction(raw);
        if (!f)
            return `'${raw}' is not a function`;
        if (f.code === "ALRT" && f.args.length) {
            const alert = parseAlert(f.args);
            if (alert.error)
                return alert.error;
            const current = readStored(ALERTS_KEY, []);
            setAlerts([...current, { ...alert, id: `${clockMs()}`, createdAt: clockMs() }]);
            setFnCommand("ALRT");
        }
        else
            setFnCommand(raw.trim());
        showView("functions");
        return "";
    };
    const [advisorProfile, setAdvisorProfile] = useState(() => readStored(PROFILE_KEY, {}));
    const commandInput = useRef(null);
    const chartViewport = useRef(null);
    const [chartWidth, setChartWidth] = useState(96);
    const wsRef = useRef(null);
    const chartRequestId = useRef(0);
    const sideRequestId = useRef(0);
    const wantedSymbols = useRef([...DEFAULT_SYMBOLS]);
    const previousSymbols = useRef([...DEFAULT_SYMBOLS]);
    const mounted = useRef(false);
    const manualDisconnect = useRef(false);
    const selectedQuote = quotes[selected];
    const historyCandles = useMemo(
        () => Array.isArray(candles)
            ? candles.filter((row) => row && typeof row === "object" && row.close !== null && row.close !== undefined && Number.isFinite(Number(row.close)))
                .map((row) => ({ ...row, close: Number(row.close) }))
            : [],
        [candles]
    );
    const safeCandles = useMemo(() => withLiveBar(historyCandles, selectedQuote, interval), [historyCandles, selectedQuote, interval]);
    const chart = useMemo(() => renderChart(safeCandles.map((row) => row.close), chartWidth, 15), [safeCandles, chartWidth]);
    const chartLast = safeCandles.at(-1)?.close ?? selectedQuote?.ltp;
    const visibleScreenerRows = useMemo(() => {
        const rows = screener?.results || [];
        const query = screenerFilter.trim().toLowerCase();
        return rows.filter((row) => !query || `${row.symbol} ${row.name || ""}`.toLowerCase().includes(query));
    }, [screener, screenerFilter]);
    useEffect(() => {
        const stored = localStorage.getItem("tiberius.watchlist.v1");
        if (stored) {
            try {
                const parsed = JSON.parse(stored);
                if (Array.isArray(parsed)) {
                    const cleaned = cleanSymbols(parsed.filter((item) => typeof item === "string"));
                    if (cleaned.length)
                        window.setTimeout(() => setWatchlist(cleaned), 0);
                }
            }
            catch {
                localStorage.removeItem("tiberius.watchlist.v1");
            }
        }
        mounted.current = true;
    }, []);
    useEffect(() => {
        if (mounted.current)
            localStorage.setItem("tiberius.watchlist.v1", JSON.stringify(watchlist));
        wantedSymbols.current = cleanSymbols([...watchlist, selected]);
        const ws = wsRef.current;
        if (ws?.readyState === WebSocket.OPEN) {
            const next = wantedSymbols.current;
            try {
                ws.send(JSON.stringify({
                    subscribe: next.filter((symbol) => !previousSymbols.current.includes(symbol)),
                    unsubscribe: previousSymbols.current.filter((symbol) => !next.includes(symbol))
                }));
            } catch {
                ws.close(4000, "subscription update failed");
            }
        }
        previousSymbols.current = [...wantedSymbols.current];
    }, [watchlist, selected]);
    useEffect(() => {
        const tick = () => setClock(new Date());
        const first = window.setTimeout(tick, 0);
        const id = window.setInterval(tick, 1000);
        return () => { window.clearTimeout(first); window.clearInterval(id); };
    }, []);
    useEffect(() => {
        const addNotice = (detail) => {
            const normalized = {
                id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
                createdAt: Date.now(),
                level: detail?.level || "error",
                title: detail?.title || "Application error",
                message: detail?.message || "Something went wrong.",
                detail: detail?.detail || "",
                source: detail?.source || "APPLICATION",
            };
            setNotices((current) => {
                const duplicate = current.some((item) => item.title === normalized.title && item.message === normalized.message && Date.now() - item.createdAt < 300000);
                if (duplicate) return current;
                return [...current, normalized].slice(-4);
            });
        };
        const onNotice = (event) => addNotice(event.detail || {});
        const onWindowError = (event) => addNotice({
            title: "Unexpected application error",
            message: "A frontend component encountered an unexpected error. You can continue using other terminal panels.",
            detail: `${event.message || "Unknown error"}${event.filename ? ` · ${event.filename}:${event.lineno || 0}` : ""}`,
            source: "BROWSER RUNTIME",
            level: "error",
        });
        const onUnhandledRejection = (event) => addNotice({
            title: "Background task failed",
            message: "A background operation did not complete successfully.",
            detail: event.reason instanceof Error ? event.reason.message : String(event.reason || "Unknown rejection"),
            source: "ASYNC RUNTIME",
            level: "error",
        });
        window.addEventListener("tiberius:notice", onNotice);
        window.addEventListener("error", onWindowError);
        window.addEventListener("unhandledrejection", onUnhandledRejection);
        return () => {
            window.removeEventListener("tiberius:notice", onNotice);
            window.removeEventListener("error", onWindowError);
            window.removeEventListener("unhandledrejection", onUnhandledRejection);
        };
    }, []);
    useEffect(() => {
        const armed = alerts.filter((a) => !a.firedAt);
        if (!armed.length) return undefined;
        let stopped = false;
        const check = async () => {
            const symbols = [...new Set(armed.map((a) => a.symbol))];
            try {
                const rows = await api(`market/quotes?symbols=${encodeURIComponent(symbols.join(","))}`);
                if (stopped || !Array.isArray(rows)) return;
                const map = Object.fromEntries(rows.map((q) => [q.symbol, q]));
                const { fired, next } = evaluateAlerts(readStored(ALERTS_KEY, []), map);
                if (!fired.length) return;
                setAlerts(next);
                fired.forEach((a) => {
                    const title = `Alert: ${describeAlert(a, displaySymbol)}`;
                    const message = `Last price ${number(a.firedPrice)}${a.firedChange !== null ? ` (${a.firedChange >= 0 ? "+" : ""}${number(a.firedChange)}% today)` : ""}.`;
                    window.dispatchEvent(new CustomEvent("tiberius:notice", { detail: { level: "warning", title, message, source: "ALERTS" } }));
                    try {
                        if (typeof Notification !== "undefined" && Notification.permission === "granted") new Notification(title, { body: message });
                    } catch {
                    }
                });
            } catch {
            }
        };
        void check();
        const id = window.setInterval(() => void check(), 15000);
        return () => { stopped = true; window.clearInterval(id); };
    }, [alerts]);
    useEffect(() => {
        if (!notices.length) return undefined;
        const timers = notices.map((notice) => window.setTimeout(() => {
            setNotices((current) => current.filter((item) => item.id !== notice.id));
        }, notice.level === "error" ? 12000 : 8000));
        return () => timers.forEach((timer) => window.clearTimeout(timer));
    }, [notices]);
    useEffect(() => {
        const element = chartViewport.current;
        if (!element)
            return;
        const observer = new ResizeObserver((entries) => {
            const width = entries[0]?.contentRect.width || element.clientWidth;
            setChartWidth(Math.max(36, Math.min(180, Math.floor(width / 8.7))));
        });
        observer.observe(element);
        return () => observer.disconnect();
    }, []);
    const refreshQuotes = useCallback(async () => {
        const symbols = cleanSymbols(deskOpen ? [...tracked, selected, ...watchlist] : [...watchlist, selected]).slice(0, 50);
        if (!symbols.length)
            return;
        try {
            const payload = await api(`market/quotes?symbols=${encodeURIComponent(symbols.join(","))}`);
            if (!Array.isArray(payload)) throw new Error("The market API returned an invalid quotes payload");
            setPollOk(true);
            setQuotes((current) => {
                const next = { ...current };
                for (const quote of payload) {
                    if (!quote || typeof quote.symbol !== "string") continue;
                    next[quote.symbol] = { ...next[quote.symbol], ...quote };
                }
                return next;
            });
        }
        catch (error) {
            setPollOk(false);
            setFeedback(`[quotes] ${error instanceof Error ? error.message : "Could not load quotes"}`);
        }
    }, [watchlist, selected, tracked, deskOpen]);
    const refreshChart = useCallback(async () => {
        const requestId = ++chartRequestId.current;
        setBusy(true);
        try {
            const history = await api(`market/candles/${encodeURIComponent(selected)}?interval=${interval}`);
            if (requestId !== chartRequestId.current) return;
            if (!Array.isArray(history)) throw new Error("The market API returned an invalid candle payload");
            const rows = history.filter((row) => row && typeof row === "object");
            setCandles(rows);
            setIndicators(calculateIndicators(rows));
            setFeedback(`chart updated · ${displaySymbol(selected)} · ${interval}`);
        }
        catch (error) {
            if (requestId !== chartRequestId.current) return;
            const message = error instanceof Error ? error.message : "Unable to load chart";
            setFeedback(`[chart] showing last available snapshot · ${message}`);
        }
        finally {
            if (requestId === chartRequestId.current) setBusy(false);
        }
    }, [selected, interval]);
    const streaming = status === "live";
    useEffect(() => {
        let timer;
        let alive = true;
        const loop = async () => {
            if (!alive) return;
            if (!document.hidden) await refreshQuotes();
            const session = marketSession();
            const wait = streaming && !deskOpen ? 60000 : session === "open" ? (boardOpen || deskOpen ? 3000 : 1000) : session === "pre-open" ? 2000 : 15000;
            if (alive) timer = window.setTimeout(loop, wait);
        };
        void loop();
        const wake = () => { if (!document.hidden) { window.clearTimeout(timer); void loop(); } };
        document.addEventListener("visibilitychange", wake);
        return () => { alive = false; window.clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
    }, [refreshQuotes, streaming, boardOpen, deskOpen]);
    useEffect(() => {
        const first = window.setTimeout(() => void refreshChart(), 0);
        const intraday = !["1d", "1w"].includes(interval);
        const id = window.setInterval(() => void refreshChart(), intraday && marketSession() === "open" ? 15000 : 60000);
        return () => { window.clearTimeout(first); window.clearInterval(id); };
    }, [refreshChart, interval]);
    useEffect(() => {
        let cancelled = false;
        manualDisconnect.current = false;
        let socket = null;
        let retryTimer = null;
        let heartbeatTimer = null;
        let connectionTimer = null;
        let backoff = 1000;
        let lastHeartbeat = Date.now();
        let ticketInFlight = false;
        let permanentlyBlocked = false;

        const clearHeartbeat = () => {
            if (heartbeatTimer !== null) {
                window.clearInterval(heartbeatTimer);
                heartbeatTimer = null;
            }
        };
        const clearConnectionTimer = () => {
            if (connectionTimer !== null) {
                window.clearTimeout(connectionTimer);
                connectionTimer = null;
            }
        };
        const scheduleReconnect = (minimumDelay = 0) => {
            if (cancelled || manualDisconnect.current || retryTimer !== null) return;
            if (typeof navigator !== "undefined" && !navigator.onLine) {
                setStatus("offline");
                return;
            }
            setStatus("reconnecting");
            const jitter = Math.floor(Math.random() * Math.min(1800, backoff * 0.2));
            const delay = Math.max(minimumDelay, backoff + jitter);
            retryTimer = window.setTimeout(() => {
                retryTimer = null;
                backoff = Math.min(Math.round(backoff * 1.8), 60000);
                void connect();
            }, delay);
        };

        const connect = async () => {
            if (cancelled || manualDisconnect.current || permanentlyBlocked || ticketInFlight) return;
            if (typeof navigator !== "undefined" && !navigator.onLine) {
                setStatus("offline");
                return;
            }
            if (socket && [WebSocket.CONNECTING, WebSocket.OPEN].includes(socket.readyState)) return;
            ticketInFlight = true;
            setStatus(backoff > 1000 ? "reconnecting" : "connecting");
            try {
                const response = await fetch("/api/ws-ticket", {
                    cache: "no-store",
                    signal: AbortSignal.timeout(12000),
                });
                const config = await response.json().catch(() => ({}));
                if (cancelled) return;

                if (response.status === 401) {
                    router.replace("/login");
                    return;
                }
                if (!response.ok) {
                    const message = typeof config.detail === "string" ? config.detail : `Live-stream setup failed (${response.status})`;
                    setStatus("error");
                    setFeedback(`[live stream] ${message}`);
                    if (response.status < 500 || response.status === 503) {
                        permanentlyBlocked = true;
                        return;
                    }
                    scheduleReconnect(response.status === 429 ? 30000 : 15000);
                    return;
                }

                if (typeof config.wsBaseUrl !== "string" || !config.wsBaseUrl.trim()) {
                    setStatus("error");
                    const message = "Backend WSS URL is missing. Configure MARKET_TERMINAL_WS_BASE_URL on the web deployment.";
                    setFeedback(`[live stream] ${message}`);
                    permanentlyBlocked = true;
                    return;
                }

                let baseUrl;
                try {
                    baseUrl = new URL(config.wsBaseUrl);
                } catch {
                    const message = "The configured backend WebSocket URL is invalid.";
                    setStatus("error");
                    setFeedback(`[live stream] ${message}`);
                    permanentlyBlocked = true;
                    return;
                }
                const securePage = window.location.protocol === "https:";
                if (!( ["ws:", "wss:"].includes(baseUrl.protocol) ) || (securePage && baseUrl.protocol !== "wss:") || baseUrl.username || baseUrl.password) {
                    const message = "An HTTPS website requires a valid public WSS backend URL.";
                    setStatus("error");
                    setFeedback(`[live stream] ${message}`);
                    permanentlyBlocked = true;
                    return;
                }

                const url = new URL("/ws/ticks", baseUrl.origin);
                if (typeof config.ticket === "string" && config.ticket) url.searchParams.set("ticket", config.ticket);
                const candidate = new WebSocket(url.toString());
                socket = candidate;
                wsRef.current = candidate;
                clearConnectionTimer();
                connectionTimer = window.setTimeout(() => {
                    if (candidate.readyState === WebSocket.CONNECTING) candidate.close(4000, "connection handshake timeout");
                }, 12000);

                candidate.onopen = () => {
                    clearConnectionTimer();
                    if (cancelled || wsRef.current !== candidate) {
                        candidate.close(1000, "stale connection");
                        return;
                    }
                    backoff = 1000;
                    lastHeartbeat = Date.now();
                    setStatus("live");
                    try {
                        candidate.send(JSON.stringify({ subscribe: wantedSymbols.current, board: true }));
                    } catch {
                        candidate.close(4000, "subscription send failed");
                    }
                };
                candidate.onmessage = (event) => {
                    if (cancelled || wsRef.current !== candidate) return;
                    try {
                        const message = JSON.parse(String(event.data));
                        if (message.type === "heartbeat") {
                            lastHeartbeat = Date.now();
                            return;
                        }
                        if (message.type === "board" && message.board && typeof message.board === "object") {
                            lastHeartbeat = Date.now();
                            window.dispatchEvent(new CustomEvent("tb-board", { detail: message.board }));
                            return;
                        }
                        if (typeof message.symbol === "string" && message.symbol.length <= 32) {
                            setQuotes((current) => ({
                                ...current,
                                [message.symbol]: { ...current[message.symbol], ...message },
                            }));
                        }
                    } catch {
                    }
                };
                candidate.onerror = () => {
                    if (!cancelled && wsRef.current === candidate) setStatus("reconnecting");
                };
                candidate.onclose = (event) => {
                    clearConnectionTimer();
                    clearHeartbeat();
                    if (wsRef.current === candidate) wsRef.current = null;
                    if (cancelled || manualDisconnect.current) return;

                    if ([1002, 1003, 1007, 1008].includes(event.code)) {
                        permanentlyBlocked = true;
                        setStatus("error");
                        const reason = event.reason || "The backend rejected this WebSocket handshake.";
                        setFeedback(`[live stream disabled] ${reason} · reload after backend configuration is fixed`);
                        return;
                    }
                    scheduleReconnect();
                };

                clearHeartbeat();
                heartbeatTimer = window.setInterval(() => {
                    if (wsRef.current === candidate && candidate.readyState === WebSocket.OPEN && Date.now() - lastHeartbeat > 35000) {
                        setStatus("stale");
                        candidate.close(4000, "heartbeat timeout");
                    }
                }, 5000);
            } catch (error) {
                if (cancelled || manualDisconnect.current) return;
                setStatus("reconnecting");
                const message = error instanceof Error ? error.message : "Could not obtain a live connection ticket";
                setFeedback(`[live stream] ${message}`);
                scheduleReconnect();
            } finally {
                ticketInFlight = false;
            }
        };

        const onOnline = () => {
            if (retryTimer !== null) window.clearTimeout(retryTimer);
            retryTimer = null;
            backoff = 1000;
            window.setTimeout(() => {
                if (!cancelled && (!socket || socket.readyState === WebSocket.CLOSED)) void connect();
            }, 250);
        };
        const onOffline = () => {
            setStatus("offline");
            socket?.close(1001, "browser offline");
        };
        const onVisibility = () => {
            if (document.visibilityState === "visible" && (!socket || socket.readyState === WebSocket.CLOSED)) void connect();
        };
        window.addEventListener("online", onOnline);
        window.addEventListener("offline", onOffline);
        document.addEventListener("visibilitychange", onVisibility);
        void connect();
        return () => {
            cancelled = true;
            window.removeEventListener("online", onOnline);
            window.removeEventListener("offline", onOffline);
            document.removeEventListener("visibilitychange", onVisibility);
            if (retryTimer !== null) window.clearTimeout(retryTimer);
            clearHeartbeat();
            clearConnectionTimer();
            socket?.close(1000, "component unmounted");
            if (wsRef.current === socket) wsRef.current = null;
        };
    }, [router]);
    useEffect(() => {
        const onKey = (event) => {
            if (event.key === "/" && !(event.target instanceof HTMLInputElement) && !(event.target instanceof HTMLTextAreaElement)) {
                event.preventDefault();
                commandInput.current?.focus();
            }
            if (event.key === "Escape" && screenerOpen) {
                setScreenerOpen(false);
                setDetailRow(null);
            }
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [screenerOpen]);
    async function selectSymbol(raw) {
        sideRequestId.current += 1;
        setSideLoading(false);
        setSideError("");
        const symbol = cleanSymbols([raw])[0];
        if (!symbol) {
            setFeedback(`'${raw}' is not a valid ticker symbol`);
            return;
        }
        setSelected(symbol);
        setSideMode("topbook");
        setActiveSideTab("topbook");
        setSideTitle("Quote");
        setFeedback(`→ ${symbol}`);
        if (!watchlist.includes(symbol)) {
            try {
                const quote = await api(`market/quote/${encodeURIComponent(symbol)}`);
                setQuotes((current) => ({ ...current, [symbol]: quote }));
            }
            catch {
            }
        }
    }
    function addWatchlist(rawSymbols) {
        const valid = cleanSymbols(rawSymbols);
        const added = valid.filter((symbol) => !watchlist.includes(symbol));
        if (!added.length) {
            setFeedback("all requested symbols are already in the watchlist, or were invalid");
            return;
        }
        setWatchlist((current) => [...current, ...added]);
        setFeedback(`watching: ${added.join(", ")}`);
        void api(`market/quotes?symbols=${encodeURIComponent([...added, selected].join(","))}`)
            .then((payload) => {
                if (!Array.isArray(payload)) throw new Error("The market API returned an invalid quotes payload");
                setQuotes((current) => {
                    const next = { ...current };
                    for (const quote of payload) {
                        if (!quote || typeof quote.symbol !== "string") continue;
                        next[quote.symbol] = { ...next[quote.symbol], ...quote };
                    }
                    return next;
                });
            })
            .catch((error) => setFeedback(`[watchlist] ${error instanceof Error ? error.message : "Unable to seed added symbols"}`));
    }
    function removeWatchlist(rawSymbols) {
        const remove = new Set(rawSymbols.map((symbol) => symbol.toUpperCase()));
        const next = watchlist.filter((symbol) => !remove.has(symbol));
        setWatchlist(next);
        setFeedback(`removed: ${[...remove].join(", ")}`);
    }
    async function openIndiaScreener(category, args) {
        setScreenerFilter("");
        const aliases = {
            "top-gainers": "gainers", "top-losers": "losers", volume: "active", "most-active": "active",
            "volume-spike": "unusual-volume", unusual: "unusual-volume"
        };
        const normalized = aliases[category] || category;
        if (!CATEGORIES.includes(normalized)) {
            setFeedback("usage: india-movers gainers|losers|active|turnover|unusual-volume|all [key=value ...]");
            return;
        }
        const params = new URLSearchParams({ category: normalized, series: "EQ", limit: "50", offset: "0" });
        const paramAliases = {
            min_change: "min_change_pct", max_change: "max_change_pct", min_rvol: "min_relative_volume", sort: "sort_by"
        };
        const integerKeys = new Set(["limit", "offset", "min_volume"]);
        const floatKeys = new Set(["min_price", "max_price", "min_change_pct", "max_change_pct", "min_turnover", "min_relative_volume"]);
        try {
            for (const token of args) {
                if (!token.includes("="))
                    continue;
                const [rawKey, rawValue] = token.split("=", 2);
                const key = paramAliases[rawKey.toLowerCase()] || rawKey.toLowerCase();
                if (integerKeys.has(key)) {
                    const parsed = Number(rawValue);
                    if (!Number.isInteger(parsed))
                        throw new Error("invalid integer filter");
                    params.set(key, String(parsed));
                }
                else if (floatKeys.has(key)) {
                    const parsed = Number(rawValue);
                    if (!Number.isFinite(parsed))
                        throw new Error("invalid numeric filter");
                    params.set(key, String(parsed));
                }
                else if (key === "min_turnover_cr") {
                    const parsed = Number(rawValue);
                    if (!Number.isFinite(parsed))
                        throw new Error("invalid turnover filter");
                    params.set("min_turnover", String(parsed * 10000000));
                }
                else if (key === "series") {
                    params.set(key, rawValue.toUpperCase());
                }
                else if (key === "sort_by" || key === "order") {
                    params.set(key, rawValue.toLowerCase());
                }
            }
        }
        catch {
            setFeedback("invalid filter value - use numbers, e.g. min_change=2 min_volume=100000");
            return;
        }
        if (normalized === "unusual-volume" && !params.has("min_relative_volume"))
            params.set("min_relative_volume", "1.5");
        await loadScreener(normalized, params);
    }
    async function loadScreener(category, params) {
        setScreenerBusy(true);
        setFeedback(`[NSE] scanning listed equities and ranking available quotes…`);
        setScreenerCategory(category);
        const query = params || new URLSearchParams({ category, series: "EQ", limit: "50", offset: "0" });
        try {
            const payload = await api(`market/india/screener?${query.toString()}`);
            setScreener(payload);
            setScreenerOpen(true);
            const meta = payload.meta || {};
            setFeedback(`NSE screener: ${payload.total} matches · ${meta.coverage_pct ?? 0}% quote coverage · use the table controls`);
        }
        catch (error) {
            setFeedback(`[NSE screener] ${error instanceof Error ? error.message : "Unable to load screener"}`);
        }
        finally {
            setScreenerBusy(false);
        }
    }
    useEffect(() => {
        try {
            const settled = chatTurns.filter((turn) => !turn.pending).slice(-40);
            if (settled.length) window.sessionStorage.setItem(CHAT_KEY, JSON.stringify(settled));
            else window.sessionStorage.removeItem(CHAT_KEY);
        } catch {
        }
    }, [chatTurns]);
    function openAdvisor(view = "chat") {
        setChatView(view);
        setChatOpen(true);
    }
    function saveProfile(value) {
        setAdvisorProfile(value);
        writeStored(PROFILE_KEY, value);
    }
    async function loadBriefing() {
        if (chatBusy) return;
        openAdvisor("chat");
        setChatTurns((current) => [...current, { role: "user", content: "Today's briefing" }]);
        setChatBusy(true);
        const started = clockMs();
        try {
            const payload = await api("ai/briefing", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ profile: advisorProfile })
            });
            setChatTurns((current) => [...current, { role: "assistant", content: String(payload.answer || ""), elapsedMs: clockMs() - started, suggestions: ["Best IT stocks for the long run", "Upcoming IPOs", "Build me a plan from my profile"] }]);
        }
        catch (error) {
            const message = error instanceof Error ? error.message : "Briefing unavailable";
            setChatTurns((current) => [...current, { role: "assistant", content: `**Couldn't build the briefing:** ${message}`, error: true }]);
        }
        finally {
            setChatBusy(false);
        }
    }
    async function askAdvisor(prompt, forcedMode, options = {}) {
        const question = String(prompt || "").trim();
        if (!chatOpen) openAdvisor("chat");
        if (!question || chatBusy) return;
        const base = options.replaceLast ? dropLastAnswer(chatTurns) : chatTurns;
        const history = base.filter((turn) => !turn.error && !turn.pending && !turn.stopped).slice(-12).map(({ role, content }) => ({ role, content }));
        const priorHistory = options.replaceLast ? history.slice(0, -1) : history;
        const id = nextTurnId();
        const pending = { id, role: "assistant", content: "", pending: true, progress: [], question };
        setChatTurns(options.replaceLast ? [...base, pending] : [...base, { role: "user", content: question }, pending]);
        setChatBusy(true);
        setFeedback("[ai] tiberius AI is working on it…");
        const controller = new AbortController();
        chatAbort.current = controller;
        const patch = (changes) => setChatTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, ...changes } : turn)));
        try {
            const payload = await askStream(
                { prompt: question.slice(0, 4000), history: priorHistory, profile: advisorProfile, mode: forcedMode || "auto" },
                { signal: controller.signal, onProgress: (label) => setChatTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, progress: [...turn.progress, label] } : turn))) }
            );
            patch({ pending: false, content: String(payload.answer || ""), sources: payload.sources, reasoning: Array.isArray(payload.reasoning) ? payload.reasoning.slice(0, 20) : [], elapsedMs: payload.elapsed_ms, suggestions: payload.suggestions });
            setFeedback("[ai] tiberius AI answered - Esc returns to the terminal");
        }
        catch (error) {
            if (controller.signal.aborted) {
                patch({ pending: false, stopped: true, content: "_Stopped._" });
                setFeedback("[ai] stopped");
            }
            else {
                const message = error instanceof Error ? error.message : "tiberius AI is unavailable";
                patch({ pending: false, error: true, content: `**Couldn't answer:** ${message}` });
                setFeedback(`[ai] ${message}`);
            }
        }
        finally {
            chatAbort.current = null;
            setChatBusy(false);
        }
    }
    function stopAdvisor() {
        chatAbort.current?.abort();
    }
    function regenerateAnswer() {
        const lastUser = [...chatTurns].reverse().find((turn) => turn.role === "user");
        if (lastUser && !chatBusy) void askAdvisor(lastUser.content, undefined, { replaceLast: true });
    }
    async function runAiSuggest(args, requestId) {
        if (looksLikeQuestion(args))
            return askAdvisor(args.join(" "));
        const { options, errors } = parseAiArgs(args, watchlist);
        if (errors.length)
            return setFeedback(`usage: ai-suggest [india] [SYMBOLS…] [h=5|10|20] [risk=low|medium|high] [top=1-10] · ${errors[0]}`);
        if (options.universe !== "india" && options.symbols.length < 3)
            return setFeedback("ai-suggest needs at least 3 symbols to compare - add more to the watchlist, list them, or use `ai-suggest india`");
        const params = new URLSearchParams({ horizon: options.horizon, risk: options.risk, top: options.top, universe: options.universe });
        if (options.symbols.length) params.set("symbols", options.symbols.slice(0, 40).join(","));
        setSideMode("ai");
        setActiveSideTab("ai");
        setSideTitle(`AI picks, ${options.horizon}-day horizon, ${options.risk} risk`);
        setSideData(null);
        setSideError("");
        setSideLoading(true);
        setFeedback("[ai] fetching history and running the walk-forward learner… (first run on a new universe takes longest)");
        try {
            const payload = await api(`ai/suggest?${params.toString()}`);
            if (requestId !== sideRequestId.current) return;
            setSideData(payload);
            setFeedback(`[ai] ${payload.action}`);
        }
        catch (error) {
            if (requestId !== sideRequestId.current) return;
            const message = error instanceof Error ? error.message : "AI suggestions unavailable";
            setSideError(message);
            setFeedback(`[ai] ${message}`);
        }
        finally {
            if (requestId === sideRequestId.current) setSideLoading(false);
        }
    }
    async function runCommand(event) {
        event.preventDefault();
        const raw = command.trim();
        if (!raw)
            return;
        setCommand("");
        if (FUNCTION_VERBS.has(raw.split(/\s+/)[0].toLowerCase())) {
            const verbOnly = raw.split(/\s+/)[0].toUpperCase();
            if (verbOnly === "GP") {
                const sym = raw.split(/\s+/)[1];
                if (sym) {
                    showView("terminal");
                    setMobileView("chart");
                    void selectSymbol(sym.toUpperCase().includes(".") || sym.startsWith("^") ? sym.toUpperCase() : `${sym.toUpperCase()}.NS`);
                }
                return;
            }
            if (verbOnly === "MOST") { showView("board"); return; }
            if (verbOnly === "EQS") { void activateSideTab("nse"); showView("terminal"); return; }
            const problem = openFunction(raw);
            setFeedback(problem ? `[functions] ${problem}` : `${raw.split(/\s+/)[0].toUpperCase()} - type FUNC to list every function, F8 jumps to the function bar`);
            return;
        }
        const { verb, args } = parseCommand(raw);
        const commandRequestId = ++sideRequestId.current;
        setSideLoading(false);
        setSideError("");
        if (["learn", "course", "define", "glossary"].includes(verb)) {
            const topic = args.join(" ").trim();
            window.location.assign(topic ? `/learn#search/${encodeURIComponent(topic)}` : verb === "glossary" ? "/learn#glossary" : "/learn");
            return;
        }
        if (["advisor", "ideas", "trades", "desk"].includes(verb)) {
            showView("advisor");
            setFeedback("advisor - intraday, swing, positional and long-term ideas sized for you");
            return;
        }
        if (["board", "dashboard"].includes(verb)) {
            showView("board");
            setFeedback("market board - click any stock for its live depth");
            return;
        }
        if (verb === "terminal") {
            showView("terminal");
            setFeedback("terminal view");
            return;
        }
        if (!["ask", "chat", "research", "deep", "briefing", "profile", "help", "?", "instant", "quit", "exit"].includes(verb))
            showView("terminal");
        if (["add", "watch"].includes(verb)) {
            if (!args.length)
                return setFeedback("usage: add SYMBOL");
            addWatchlist(args);
        }
        else if (["rm", "remove", "unwatch"].includes(verb)) {
            if (!args.length)
                return setFeedback("usage: rm SYMBOL");
            removeWatchlist(args);
        }
        else if (["select", "sel"].includes(verb)) {
            if (!args.length)
                return setFeedback("usage: select SYMBOL");
            await selectSymbol(args[0]);
        }
        else if (["search", "find"].includes(verb)) {
            const query = args.join(" ");
            if (!query)
                return setFeedback("usage: search QUERY");
            setLastSearchQuery(query);
            try {
                const results = await api(`instruments/search?q=${encodeURIComponent(query)}`);
                if (commandRequestId !== sideRequestId.current) return;
                setSideMode("search");
                setActiveSideTab("search");
                setLastSearchQuery(query);
                setSideTitle(`Search: ${query}`);
                setSideData(results);
                setFeedback(results.length ? `${results.length} search matches · select a result to open chart` : `no matches for '${query}'`);
            }
            catch (error) {
                setFeedback(`[search] ${error instanceof Error ? error.message : "Search failed"}`);
            }
        }
        else if (verb === "india") {
            const query = args.join(" ");
            try {
                const suffix = query ? `?q=${encodeURIComponent(query)}&limit=50` : "?limit=50&offset=0";
                const payload = await api(`instruments/india${suffix}`);
                if (commandRequestId !== sideRequestId.current) return;
                setSideMode("india");
                setActiveSideTab("nse");
                setSideTitle(query ? `NSE equities matching ${query}` : "All NSE equities");
                setSideData(payload);
                setFeedback(`browsing NSE (${payload.total} listed) · select a symbol to view chart`);
            }
            catch (error) {
                setFeedback(`[india] ${error instanceof Error ? error.message : "NSE list unavailable"}`);
            }
        }
        else if (verb === "movers") {
            const category = (args[0] || "gainers").toLowerCase();
            if (!["gainers", "losers", "active"].includes(category))
                return setFeedback("usage: movers gainers|losers|active");
            try {
                const payload = await api(`market/movers?category=${category}`);
                if (commandRequestId !== sideRequestId.current) return;
                setSideMode("movers");
                setActiveSideTab(category);
                setSideTitle(`Top ${category}`);
                setSideData(payload);
                setFeedback(`showing ${category} · select a symbol to switch back to top-of-book`);
            }
            catch (error) {
                setFeedback(`[movers] ${error instanceof Error ? error.message : "Mover list unavailable"}`);
            }
        }
        else if (["india-movers", "screener", "nse"].includes(verb)) {
            await openIndiaScreener((args[0] || "gainers").toLowerCase(), args.slice(1));
        }
        else if (verb === "news") {
            try {
                const payload = await api(`market/news/${encodeURIComponent(selected)}`);
                if (commandRequestId !== sideRequestId.current) return;
                setSideMode("news");
                setActiveSideTab("news");
                setSideTitle(`News for ${displaySymbol(selected)}`);
                setSideData(payload);
                setFeedback(`news for ${displaySymbol(selected)}`);
            }
            catch (error) {
                setFeedback(`[news] ${error instanceof Error ? error.message : "News unavailable"}`);
            }
        }
        else if (["interval", "int"].includes(verb)) {
            const value = (args[0] || "").toLowerCase();
            if (!INTERVALS.includes(value))
                return setFeedback(`usage: interval one of ${INTERVALS.join(" | ")}`);
            setIntervalValue(value);
            setFeedback(`interval → ${value}`);
        }
        else if (["ai-suggest", "ai"].includes(verb)) {
            await runAiSuggest(args, commandRequestId);
        }
        else if (["ipo", "ipos"].includes(verb)) {
            setMobileView("research");
            await activateSideTab("ipo");
            setFeedback("open and upcoming IPOs - ask tiberius AI about any of them");
        }
        else if (verb === "briefing") {
            await loadBriefing();
        }
        else if (verb === "profile") {
            openAdvisor("profile");
            setFeedback("advisor profile · saved in this browser only");
        }
        else if (["ask", "chat", "research", "deep"].includes(verb)) {
            if (!args.length) {
                openAdvisor("chat");
                setFeedback("advisor open · ask anything in plain language");
            }
            else await askAdvisor(args.join(" "));
        }
        else if (["help", "?"].includes(verb)) {
            setShowHelp(true);
            setFeedback("command reference opened");
        }
        else if (["quit", "exit"].includes(verb)) {
            manualDisconnect.current = true;
            wsRef.current?.close();
            setStatus("closed");
            setFeedback("live stream disconnected · reload the page to reconnect");
        }
        else {
            setFeedback(`unknown command '${verb}' · try help`);
        }
    }
    function clickResult(symbol) {
        setMobileView("chart");
        void selectSymbol(symbol);
    }
    async function activateSideTab(tab) {
        const requestId = ++sideRequestId.current;
        setActiveSideTab(tab);
        setSideError("");
        if (tab === "topbook") {
            setSideLoading(false);
            setSideMode("topbook");
            setSideTitle("Quote");
            return;
        }
        if (tab === "ai") {
            await runAiSuggest([], requestId);
            return;
        }
        if (tab === "search" && !lastSearchQuery.trim()) {
            setSideLoading(false);
            setSideMode("search");
            setSideTitle("Search");
            setSideData([]);
            setFeedback("enter `search COMPANY OR SYMBOL` in the command bar to populate Search results");
            return;
        }
        setSideLoading(true);
        try {
            if (tab === "search") {
                const payload = await api(`instruments/search?q=${encodeURIComponent(lastSearchQuery)}`);
                if (requestId !== sideRequestId.current) return;
                setSideMode("search");
                setSideTitle(`Search: ${lastSearchQuery}`);
                setSideData(Array.isArray(payload) ? payload : []);
            } else if (["gainers", "losers", "active"].includes(tab)) {
                const payload = await api(`market/movers?category=${tab}`);
                if (requestId !== sideRequestId.current) return;
                setSideMode("movers");
                setSideTitle(`Top ${tab}`);
                setSideData(Array.isArray(payload) ? payload : []);
            } else if (tab === "nse") {
                const payload = await api("instruments/india?limit=50&offset=0");
                if (requestId !== sideRequestId.current) return;
                setSideMode("india");
                setSideTitle("All NSE equities");
                setSideData(payload);
            } else if (tab === "ipo") {
                const payload = await api("market/ipos");
                if (requestId !== sideRequestId.current) return;
                setSideMode("ipo");
                setSideTitle("IPOs: open and upcoming");
                setSideData(payload);
            } else if (tab === "news") {
                const payload = await api(`market/news/${encodeURIComponent(selected)}`);
                if (requestId !== sideRequestId.current) return;
                setSideMode("news");
                setSideTitle(`News for ${displaySymbol(selected)}`);
                setSideData(payload);
            }
        } catch (error) {
            if (requestId === sideRequestId.current) {
                const message = error instanceof Error ? error.message : "Unable to load results";
                setSideError(message);
                setFeedback(`[${tab}] ${message}`);
            }
        } finally {
            if (requestId === sideRequestId.current) setSideLoading(false);
        }
    }

    async function refreshScreener() {
        const params = new URLSearchParams({ category: screenerCategory, series: "EQ", limit: "50", offset: "0", refresh: "true" });
        await loadScreener(screenerCategory, params);
    }
    async function signOut() {
        await fetch("/api/logout", { method: "POST" });
        router.replace("/login");
    }
    function handleCommandKey(event) {
        if (event.key === "ArrowUp" && commandInput.current) {
            event.preventDefault();
            commandInput.current.select();
        }
    }
    return (<main className="terminal-shell">
      {trial && <TrialBar trial={trial}/>}
      <header className="terminal-header">
        <div className="brand-lockup"><span className="brand-name"><BrandMark/>tiberius</span><span className="brand-tag">Indian markets research</span></div>
        <div className="view-switch iconable" role="tablist" aria-label="View"><button type="button" role="tab" title="Board" aria-selected={boardOpen && !deskOpen && !functionsOpen} onClick={() => showView("board")}><IconLabel name="board">Board</IconLabel></button><button type="button" role="tab" title="Advisor" aria-selected={deskOpen} onClick={() => showView("advisor")}><IconLabel name="advisor">Advisor</IconLabel></button><button type="button" role="tab" title="Terminal" aria-selected={!boardOpen && !deskOpen && !functionsOpen} onClick={() => showView("terminal")}><IconLabel name="terminal">Terminal</IconLabel></button><button type="button" role="tab" title="Functions" aria-selected={functionsOpen} onClick={() => showView("functions")}><IconLabel name="functions">Functions</IconLabel></button></div>
        <div className="header-right">{(() => {
            const session = marketSession(clock || new Date());
            const polled = status !== "live" && pollOk;
            const connected = status === "live" || polled;
            const cls = !connected ? status : session === "closed" ? "idle" : "live";
            const label = !connected ? status.charAt(0).toUpperCase() + status.slice(1) : session === "open" ? "Live" : session === "pre-open" ? "Pre-open" : "Market closed";
            return <><span className={`status-dot ${cls}`} title={connected ? (session === "closed" ? "Showing the last traded prices" : "Prices update in real time while the market is open") : undefined}/> <span className={`status-label ${cls}`}>{label}</span></>;
        })()}<span className="header-clock">{clock ? formatUtcTime(clock) : "--:--:-- IST"}</span><ThemeSwitch/><Link className="logout-button iconable icon-sm" href="/learn" title="Learn"><IconLabel name="learn">Learn</IconLabel></Link><button className="logout-button ask-button iconable" title="Ask tiberius AI" onClick={() => openAdvisor("chat")}><IconLabel name="ask">Ask tiberius AI</IconLabel></button><button className="logout-button iconable icon-sm" title="Sign out" onClick={signOut}><IconLabel name="signout">Sign out</IconLabel></button></div>
      </header>

      {functionsOpen ? <PanelBoundary name="functions"><FunctionsDesk load={api} command={fnCommand} onCommand={openFunction} alerts={alerts} setAlerts={setAlerts}
        onOpenChart={(symbol) => { showView("terminal"); setMobileView("chart"); void selectSymbol(symbol); }}
        onBoard={() => showView("board")} onScreener={() => { showView("terminal"); void activateSideTab("nse"); }}
        onIpo={() => { showView("terminal"); setMobileView("research"); void activateSideTab("ipo"); }}
        onLearn={() => router.push("/learn")}/></PanelBoundary> : deskOpen ? <PanelBoundary name="advisor"><AdvisorDesk load={api} profile={advisorProfile} onProfile={saveProfile}
        onOpenChart={(symbol) => { showView("terminal"); setMobileView("chart"); void selectSymbol(symbol); }}
        onWatch={(symbol) => addWatchlist([symbol])} onAsk={(prompt) => void askAdvisor(prompt)}
        quotes={quotes} onTrack={setTracked}/></PanelBoundary> : boardOpen ? <PanelBoundary name="market board"><MarketBoard load={fetchBoard} selected={selected} selectedQuote={quotes[selected]} onSelect={(symbol) => void selectSymbol(symbol)} onOpenChart={() => { showView("terminal"); setMobileView("chart"); }}/></PanelBoundary> : (
      <section className="terminal-body" data-view={mobileView}>
        <aside className="watchlist-panel">
          <div className="panel-heading"><span>Watchlist</span><span className="panel-count">{watchlist.length.toString().padStart(2, "0")}</span></div>
          <div className="watchlist-scroll">
            {watchlist.map((symbol) => {
            const quote = quotes[symbol];
            const positive = (quote?.change_pct || 0) >= 0;
            return (<button key={symbol} className={`watch-row ${selected === symbol ? "active" : ""}`} onClick={() => { setMobileView("chart"); void selectSymbol(symbol); }}>
                  <span className="watch-symbol">{displaySymbol(symbol)}</span>
                  <span className="watch-numbers"><span>{quote ? number(quote.ltp, 2) : "-"}</span><span className={quote ? (positive ? "positive" : "negative") : "dim"}>{quote ? `${positive ? "+" : ""}${number(quote.change_pct, 2)}%` : "…"}</span></span>
                </button>);
        })}
            {!watchlist.length && <div className="empty-hint">Watchlist empty.<br />Type add followed by a ticker, for example add TCS.NS</div>}
          </div>
          <div className="watchlist-foot"><span>Saved on this device</span><span>Press / to type</span></div>
        </aside>

        <section className="chart-panel">
          <div className="chart-topline">
            <div><span className="ticker-selected">{displaySymbol(selected)}</span><span className="chart-interval">[{interval}]</span></div>
            <div className="chart-range">{chartLast !== undefined ? `Last ${number(chartLast)}` : "Last -"}<span>{interval === "1d" ? "Period high" : "High"} {number(chart.hi)}</span><span>{interval === "1d" ? "Period low" : "Low"} {number(chart.lo)}</span></div>
          </div>
          <div className="chart-toolbar">
            <span className="section-kicker">Price history</span>
            <div className="interval-tabs">
              {INTERVALS.map((value) => <button key={value} className={interval === value ? "selected" : ""} onClick={() => setIntervalValue(value)}>{value}</button>)}
              <button className="refresh-chart" onClick={() => void refreshChart()} title="Refresh chart">↻</button>
            </div>
          </div>
          <div className="chart-viewport" ref={chartViewport}>
            <PanelBoundary name="chart">
            <MarketChart
              candles={safeCandles}
              symbol={selected}
              interval={interval}
              loading={busy}
              livePrice={selectedQuote?.ltp}
            />
            </PanelBoundary>
          </div>
          <div className="chart-axis"><span>{formatMarketDate(safeCandles[0]?.ts)}</span><span>{safeCandles.length ? `${safeCandles.length} bars, ${interval} interval` : "Waiting for data"}</span><span>{formatMarketDate(safeCandles.at(-1)?.ts)}</span></div>
          <div className="indicator-row">
            <span>SMA20 <b>{number(indicators.sma20)}</b></span><span>EMA12 <b>{number(indicators.ema12)}</b></span><span>EMA26 <b>{number(indicators.ema26)}</b></span><span>RSI14 <b>{number(indicators.rsi14)}</b></span>
          </div>
          <div className="chart-note">Indicators are calculated from price history. Prices come from market data providers and are not an execution feed.</div>
        </section>

        <aside className="side-panel" aria-label="Market results">
          <div className="panel-heading"><span>{sideTitle}</span><button className="panel-reset" title="Reset panel" aria-label="Show quote" onClick={() => void activateSideTab("topbook")}>↺</button></div>
          <nav className="side-tabs" role="tablist" aria-label="Market result tabs">
            {[["topbook", "Quote"], ["ipo", "IPOs"], ["gainers", "Gainers"], ["losers", "Losers"], ["active", "Active"], ["news", "News"], ["ai", "AI picks"], ["search", "Search"], ["nse", "All NSE"]].map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={activeSideTab === key} className={activeSideTab === key ? "active" : ""} onClick={() => void activateSideTab(key)}>{label}</button>)}
          </nav>
          <div className="side-panel-content" role="tabpanel">
            {sideLoading && <div className="side-empty side-loading"><span className="loading-pulse"/> Loading…</div>}
            {!sideLoading && sideError && <div className="side-empty side-error-state"><strong>Results unavailable</strong><span>{sideError}</span><button type="button" onClick={() => void activateSideTab(activeSideTab)}>Try again</button></div>}
            {!sideLoading && !sideError && sideMode === "topbook" && <TopBook quote={selectedQuote} symbol={selected} session={marketSession(clock || new Date())}/>}
            {!sideLoading && !sideError && sideMode === "search" && <InstrumentList items={sideData || []} onSelect={clickResult}/>}
            {!sideLoading && !sideError && sideMode === "india" && <IndiaList payload={sideData} onSelect={clickResult}/>}
            {!sideLoading && !sideError && sideMode === "movers" && <MoversList items={sideData || []} onSelect={clickResult}/>}
            {!sideLoading && !sideError && sideMode === "news" && <NewsList payload={sideData}/>}
            {!sideLoading && !sideError && sideMode === "ai" && <AiPanel payload={sideData} onSelect={clickResult}/>}
            {!sideLoading && !sideError && sideMode === "ipo" && <IpoList payload={sideData}/>}
          </div>
        </aside>
      </section>)}

      <div className="ticker-tape" aria-label="Live watchlist ticker">
        <span className="ticker-label">Watchlist</span>
        <div className="ticker-items">
          {cleanSymbols([...watchlist, selected]).map((symbol) => {
            const quote = quotes[symbol];
            const positive = (quote?.change_pct || 0) >= 0;
            return <button key={symbol} onClick={() => void selectSymbol(symbol)}><b>{displaySymbol(symbol)}</b><span>{quote ? number(quote.ltp) : "-"}</span><em className={quote ? (positive ? "positive" : "negative") : "dim"}>{quote ? `${positive ? "+" : ""}${number(quote.change_pct)}%` : "…"}</em></button>;
        })}
        </div>
      </div>

      <form className="command-area" onSubmit={runCommand}>
        <div className="command-input-line"><span className="prompt">›</span><input ref={commandInput} value={command} onChange={(event) => setCommand(event.target.value)} onKeyDown={handleCommandKey} placeholder="Type a command, like add TCS.NS or ipo, or ask a question" aria-label="Terminal command"/><button type="submit" disabled={!command.trim()}>Run</button></div>
        <div className="command-feedback"><span className="feedback-prefix">Output</span><span>{feedback}</span><button type="button" onClick={() => setShowHelp((value) => !value)}>Help</button></div>
      </form>

      <MobileNav view={functionsOpen ? "functions" : deskOpen ? "advisor" : boardOpen ? "board" : mobileView} onView={(view) => { if (view === "board" || view === "advisor" || view === "functions") showView(view); else { showView("terminal"); setMobileView(view); } }} onAsk={() => openAdvisor("chat")}/>

      {showHelp && <HelpOverlay onClose={() => setShowHelp(false)}/>}
      {chatOpen && <AdvisorChat key={chatView} initialView={chatView} turns={chatTurns} busy={chatBusy} onAsk={(prompt) => void askAdvisor(prompt)} onBriefing={() => void loadBriefing()} onClear={() => { stopAdvisor(); setChatTurns([]); }} onStop={stopAdvisor} onRegenerate={regenerateAnswer} onClose={() => setChatOpen(false)} profile={advisorProfile} onProfile={saveProfile}/>}
      {screenerOpen && screener && (<ScreenerOverlay payload={screener} category={screenerCategory} rows={visibleScreenerRows} filter={screenerFilter} live={screenerLive} busy={screenerBusy} onFilter={setScreenerFilter} onCategory={(value) => { setScreenerFilter(""); void loadScreener(value); }} onRefresh={() => void refreshScreener()} onLive={() => setScreenerLive((value) => !value)} onSelect={(row) => { setScreenerOpen(false); void selectSymbol(row.symbol); }} onWatch={(row) => addWatchlist([row.symbol])} onDetails={setDetailRow} onClose={() => { setScreenerOpen(false); setDetailRow(null); }}/>)}
      {detailRow && <DetailOverlay row={detailRow} onClose={() => setDetailRow(null)} onSelect={() => { setScreenerOpen(false); setDetailRow(null); void selectSymbol(detailRow.symbol); }} onWatch={() => addWatchlist([detailRow.symbol])}/>}
      <NotificationCenter notices={notices} onDismiss={(id) => setNotices((current) => current.filter((notice) => notice.id !== id))}/>
    </main>);
}
function MobileNav({ view, onView, onAsk }) {
    const items = [["board", "Board"], ["advisor", "Advisor"], ["functions", "Functions"], ["markets", "Watchlist"], ["chart", "Chart"], ["research", "Research"]];
    return <nav className="mobile-nav iconable" aria-label="Sections">
      {items.map(([key, label]) => <button key={key} type="button" title={label} aria-current={view === key ? "page" : undefined} onClick={() => onView(key)}><Icon name={key} size={22}/><span className="label">{label}</span></button>)}
      <button type="button" className="mobile-ask" title="Ask AI" onClick={onAsk}><Icon name="ask" size={22}/><span className="label">Ask AI</span></button>
    </nav>;
}
function formatIpoDate(value) {
    if (!value) return "TBA";
    const date = new Date(`${value}T00:00:00`);
    return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}
function IpoList({ payload }) {
    const rows = Array.isArray(payload?.ipos) ? payload.ipos : [];
    if (!rows.length)
        return <div className="side-empty">No open or upcoming IPOs right now. New issues appear here as soon as they are announced.</div>;
    const groups = [["open", "Open for bidding"], ["upcoming", "Upcoming"]];
    const price = (row) => (!row.price_min && !row.price_max ? "TBA" : row.price_min === row.price_max || !row.price_max ? `₹${number(row.price_min, 0)}` : `₹${number(row.price_min, 0)}-${number(row.price_max, 0)}`);
    return <div className="ipo-list">
      {groups.map(([status, label]) => {
            const items = rows.filter((row) => row.status === status);
            if (!items.length) return null;
            return <section key={status}>
              <div className="ipo-group">{label} ({items.length})</div>
              {items.map((row) => <article className="ipo-card" key={`${row.symbol || row.name}-${status}`}>
                <b>{String(row.name || "")}</b>
                <span className={`ipo-segment ${row.segment === "sme" ? "sme" : ""}`}>{row.segment === "sme" ? "SME" : "Mainboard"}</span>
                {row.industry && <span className="ipo-industry">{String(row.industry)}</span>}
                <dl>
                  <div><dt>Price band</dt><dd>{price(row)}</dd></div>
                  <div><dt>Dates</dt><dd>{formatIpoDate(row.open_date)} to {formatIpoDate(row.close_date)}</dd></div>
                  <div><dt>{status === "open" ? "Subscribed" : "Size"}</dt><dd>{status === "open" && row.subscription_x != null ? `${number(row.subscription_x, 2)}×` : row.issue_size_cr ? `₹${number(row.issue_size_cr, 0)} Cr` : "TBA"}</dd></div>
                </dl>
              </article>)}
            </section>;
        })}
      <p className="ipo-source">Source: {({ exchange: "exchange data", nse: "NSE" })[String(payload?.source).toLowerCase()] || "exchange feeds"}. Read the red herring prospectus (RHP) before applying, and ask tiberius AI to walk you through any issue.</p>
    </div>;
}
function NotificationCenter({ notices, onDismiss }) {
    if (!notices.length) return null;
    return <div className="notification-stack" aria-live="assertive" aria-relevant="additions">
      {notices.map((notice) => <article className={`app-notice ${notice.level || "error"}`} role={notice.level === "warning" ? "status" : "alert"} key={notice.id}>
        <div className="notice-mark" aria-hidden="true">{notice.level === "warning" ? "!" : "×"}</div>
        <div className="notice-content">
          <div className="notice-heading"><strong>{notice.title}</strong><span>{(notice.level || "error").toUpperCase()}</span></div>
          <p>{notice.message}</p>
          {notice.detail && <details><summary>Diagnostic details</summary><code>{notice.detail}</code></details>}
          <small>{notice.source} · {new Date(notice.createdAt).toLocaleTimeString()}</small>
        </div>
        <button type="button" className="notice-close" onClick={() => onDismiss(notice.id)} aria-label="Dismiss notification">×</button>
      </article>)}
    </div>;
}

function TopBook({ quote, symbol, session }) {
    if (!quote)
        return <div className="side-empty">Waiting for a quote…</div>;
    const has = (v) => Number.isFinite(Number(v)) && Number(v) > 0;
    const levels = (Array.isArray(quote.depth) ? quote.depth : []).filter((d) => has(d.bid) || has(d.ask));
    const bookLive = has(quote.bid) || has(quote.ask) || levels.length > 0;
    const up = Number(quote.change_pct || 0) >= 0;
    const stats = [
        ["Open", has(quote.open) ? number(quote.open) : null],
        ["Day high", has(quote.high) ? number(quote.high) : null],
        ["Day low", has(quote.low) ? number(quote.low) : null],
        ["Prev close", has(quote.prev_close) ? number(quote.prev_close) : null],
        ["Volume", has(quote.volume) ? compact(quote.volume) : null],
        ["Avg price", has(quote.avg_price) ? number(quote.avg_price) : null],
        ["Upper circuit", has(quote.upper_circuit) ? number(quote.upper_circuit) : null],
        ["Lower circuit", has(quote.lower_circuit) ? number(quote.lower_circuit) : null],
    ].filter(([, v]) => v !== null);
    const buys = Number(quote.total_buy_qty || 0);
    const sells = Number(quote.total_sell_qty || 0);
    const where = exchangeOf(symbol) || quote.exchange || "";
    return <div className="quote-panel">
      <div className="quote-head"><b>{displaySymbol(symbol)}</b>{where && <small>{where}</small>}</div>
      <div className="quote-price"><strong>{number(quote.ltp)}</strong><span className={up ? "positive" : "negative"}>{up ? "+" : ""}{number(quote.change)} ({up ? "+" : ""}{number(quote.change_pct)}%)</span></div>
      {stats.length > 0 && <dl className="quote-stats">{stats.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
      {bookLive ? <>
        {levels.length > 0 ? <table className="quote-depth"><thead><tr><th>Bid qty</th><th>Bid</th><th>Ask</th><th>Ask qty</th></tr></thead><tbody>
          {levels.map((d, i) => <tr key={i}><td>{has(d.bid_qty) ? d.bid_qty.toLocaleString("en-IN") : "-"}</td><td className="positive">{has(d.bid) ? number(d.bid) : "-"}</td><td className="negative">{has(d.ask) ? number(d.ask) : "-"}</td><td>{has(d.ask_qty) ? d.ask_qty.toLocaleString("en-IN") : "-"}</td></tr>)}
        </tbody></table> : <div className="topbook-grid"><div><span>Best bid</span><strong className="positive">{has(quote.bid) ? number(quote.bid) : "-"}</strong></div><div><span>Best ask</span><strong className="negative">{has(quote.ask) ? number(quote.ask) : "-"}</strong></div></div>}
        {(buys > 0 || sells > 0) && <div className="quote-pressure"><span style={{ flexGrow: buys || 1 }} className="buy"/><span style={{ flexGrow: sells || 1 }} className="sell"/><small>Buyers {compact(buys)} · Sellers {compact(sells)}</small></div>}
      </> : <p className="quote-note">{session === "open" ? "No bids or offers are showing for this instrument right now." : "The order book is empty while the market is closed. Bids and offers return at 09:00 IST pre-open."}</p>}
    </div>;
}
function InstrumentList({ items, onSelect }) {
    if (!items.length)
        return <div className="side-empty">No results. Try a company name or ticker, such as Reliance.</div>;
    return <div className="side-list">{items.slice(0, 20).map((item) => <button key={`${item.symbol}-${item.exchange || ""}`} onClick={() => onSelect(item.symbol)}><b>{displaySymbol(item.symbol)}</b><span>{item.name || item.exchange || ""}</span><small>{item.exchange || item.type || "Instrument"}</small></button>)}</div>;
}
function IndiaList({ payload, onSelect }) {
    const items = payload?.results || [];
    if (!items.length)
        return <div className="side-empty">No NSE equities match. Try a company name, such as Reliance.</div>;
    return <div className="side-list"><div className="side-meta">{payload?.total || 0} NSE EQUITIES · FIRST {items.length}</div>{items.map((item) => <button key={item.symbol} onClick={() => onSelect(item.ticker || item.symbol)}><b>{item.symbol}</b><span>{item.name || ""}</span><small>{item.ticker || item.series || "NSE"}</small></button>)}</div>;
}
function MoversList({ items, onSelect }) {
    if (!items.length)
        return <div className="side-empty">No data right now. The market data provider may be unreachable.</div>;
    return <div className="side-list movers-list">{items.slice(0, 18).map((item, index) => {
            const symbol = String(item.symbol || item.ticker || "");
            const change = Number(item.change_pct || 0);
            return <button key={`${symbol}-${index}`} onClick={() => onSelect(symbol)}><b>{displaySymbol(symbol)}</b><span>{number(item.price ?? item.ltp)}</span><small className={change >= 0 ? "positive" : "negative"}>{change >= 0 ? "+" : ""}{number(change)}%</small></button>;
        })}</div>;
}
function NewsList({ payload }) {
    const items = payload?.items || [];
    if (!items.length)
        return <div className="side-empty">No recent news found.</div>;
    return <div className="side-news">{items.slice(0, 12).map((item, index) => {
            const rawUrl = typeof item.url === "string" ? item.url : "";
            const safeUrl = /^https?:\/\//i.test(rawUrl) ? rawUrl : "";
            return <article key={String(item.id || index)}><b>{String(item.headline || "Untitled headline")}</b><span>{String(item.source || "")}</span>{safeUrl && <a href={safeUrl} target="_blank" rel="noopener noreferrer">Read story</a>}</article>;
        })}</div>;
}
const VERDICT_LABELS = {
    edge: ["Edge confirmed", "positive"],
    weak_edge: ["Weak edge", "warn"],
    no_edge: ["No edge", "negative"],
    insufficient_history: ["Unproven", "warn"]
};
function AiPanel({ payload, onSelect }) {
    if (!payload)
        return <div className="side-empty">Run ai-suggest to rank your watchlist with the market-trained model.</div>;
    const track = payload.track_record || {};
    const [label, tone] = VERDICT_LABELS[track.verdict] || ["Unknown", "warn"];
    const ranking = Array.isArray(payload.ranking) ? payload.ranking : [];
    const skipped = Array.isArray(payload.skipped) ? payload.skipped : [];
    return <div className="ai-panel">
      <div className={`ai-verdict ${tone}`}><b>{label}</b><span>{String(track.verdict_text || "")}</span></div>
      <p className="ai-action">{String(payload.action || "")}</p>
      {track.scored_days > 0 && <div className="ai-track">
        <span>Rank IC <b>{number(track.mean_rank_ic, 3)}</b></span>
        <span>t-stat <b>{number(track.ic_t_stat, 2)}</b></span>
        <span>Top pick right <b>{number((track.top_pick_hit_rate || 0) * 100, 0)}%</b></span>
        <span>Scored <b>{track.scored_days}</b> days</span>
      </div>}
      {Array.isArray(payload.consensus) && payload.consensus.some((row) => row.conviction !== "none") && <div className="ai-consensus">
        <span className="ai-consensus-label">Where the 5, 10 and 20-day agents agree</span>
        {payload.consensus.filter((row) => row.conviction !== "none").slice(0, 6).map((row) => <button type="button" key={String(row.symbol)} className={`conviction-${row.conviction}`} onClick={() => onSelect(String(row.symbol))}>
          <b>{String(row.symbol)}</b><em>{String(row.conviction)}</em><small>{(row.favourable_horizons || []).map((h) => `${h}D`).join(" ")}</small>
        </button>)}
      </div>}
      <div className="side-list ai-list">{ranking.map((row) => {
            const weight = Number(row.suggested_weight_pct || 0);
            const expected = Number(row.expected_return_pct || 0);
            return <button key={String(row.symbol)} onClick={() => onSelect(String(row.symbol))}>
              <b>{String(row.symbol)}{weight > 0 && <em className="ai-weight">{number(weight, 1)}%</em>}</b>
              <strong className={expected >= 0 ? "positive" : "negative"}>{expected >= 0 ? "+" : ""}{number(expected)}%</strong>
              <span>{Array.isArray(row.reasons) && row.reasons.length ? row.reasons.map(String).join(" · ") : "no dominant driver"}</span>
              <small>{String(row.signal || "")}, typical range ±{number(row.typical_outcome_range_pct)}%, volatility {number(row.annual_volatility_pct, 1)}%</small>
            </button>;
        })}</div>
      {skipped.length > 0 && <div className="side-meta">Skipped: {skipped.map((item) => `${item.symbol} (${item.reason})`).join(" · ")}</div>}
      <div className="side-meta">{payload.horizon_days}-day horizon, {String(payload.mode || "").replaceAll("_", " ")}, {payload.learning?.total_samples ?? 0} samples learned</div>
      <p className="ai-disclaimer">{String(payload.disclaimer || "")}</p>
    </div>;
}
function HelpOverlay({ onClose }) {
    const commands = [
        ["AAPL / select AAPL", "Select a ticker and load its chart and top-of-book"],
        ["add AAPL / rm AAPL", "Add or remove symbols from your browser-local watchlist"],
        ["search tesla", "Search global equities, ETFs, indices and crypto"],
        ["india / india reliance", "Browse or search the NSE's published equity list"],
        ["movers gainers|losers|active", "Show global/US market movers in the side panel"],
        ["india-movers gainers", "Open the NSE-wide screener; categories include losers, active, turnover, unusual-volume and all"],
        ["news", "Latest news for the selected stock from Indian business publishers"],
        ["interval 1m|5m|15m|1h|1d|1w", "Change chart resolution"],
        ["ask <anything> / just type a question", "tiberius AI: stock picks, comparisons, plans, calculations, market explanations - in plain language"],
        ["briefing", "Today's pre-planned briefing: market tone, sector heatmap, model picks and your plan"],
        ["ipo", "Open and upcoming IPOs with price bands, dates and subscription"],
        ["board", "Market board: live NSE/BSE indices, Nifty 50 heatmap, breadth, sectors, movers, market depth"],
        ["terminal", "Back to the watchlist, chart and research panels"],
        ["learn [topic] / define <term>", "Open the stock market course: 69 lessons with quizzes and a glossary, e.g. `define vwap`"],
        ["profile", "Save your amount, SIP, horizon and risk so every answer is sized for you (stored in this browser)"],
        ["ai-suggest", "AI ranking of your watchlist with a risk-capped allocation, 5/10/20-day consensus and its out-of-sample track record"],
        ["ai-suggest <plain English>", "e.g. `ai-suggest I have 2 lakh for 3 years, what should I buy` - hands the question to the advisor"],
        ["ai-suggest india", "Same, over the most-traded NSE equities right now"],
        ["ai-suggest TCS.NS INFY.NS WIPRO.NS h=20 risk=low top=3", "Custom universe · horizon 5|10|20 days · risk low|medium|high"],
        ["TOP / BRIEF / TRENDS", "Functions: top stories across publishers, the morning brief, and which companies are in the news"],
        ["CN HDFCBANK", "Company news from Indian business publishers"],
        ["COMP TCS INFY WIPRO 1y", "Compare up to six symbols rebased to 100, with returns, volatility, drawdowns and correlation"],
        ["BT RELIANCE sma 20 50 5y", "Backtest a rule (sma, ema, rsi, breakout, macd, buyhold) with costs against buy and hold"],
        ["PORT", "Portfolio P&L and risk: beta, volatility, value at risk, stress tests, risk contribution"],
        ["ALRT RELIANCE above 1500", "Price alerts: above, below, or move PERCENT; checked every 15 seconds while tiberius is open"],
        ["FUNC", "Every function, with examples. F8 jumps to the function bar"],
        ["help / ?", "Show this command reference"]
    ];
    return <div className="overlay-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget)
        onClose(); }}><section className="help-window"><div className="overlay-title"><b>Command reference</b><button onClick={onClose}>Close</button></div>{commands.map(([command, description]) => <div className="help-row" key={command}><code>{command}</code><span>{description}</span></div>)}<p className="overlay-footnote">Your watchlist is saved in this browser. tiberius is a research terminal and does not place orders.</p></section></div>;
}
function ScreenerOverlay({ payload, category, rows, filter, live, busy, onFilter, onCategory, onRefresh, onLive, onSelect, onWatch, onDetails, onClose }) {
    const refreshRef = useRef(onRefresh);
    useEffect(() => { refreshRef.current = onRefresh; }, [onRefresh]);
    useEffect(() => {
        if (!live)
            return;
        const id = window.setInterval(() => refreshRef.current(), 60000);
        return () => window.clearInterval(id);
    }, [live]);
    const meta = payload.meta || {};
    const scanned = meta.scanned_at ? new Date(meta.scanned_at * 1000).toISOString().slice(11, 19) : "-";
    const names = { gainers: "Top gainers", losers: "Top losers", active: "Most active by volume", turnover: "Highest turnover", "unusual-volume": "Unusual volume", all: "All quoted NSE equities" };
    return <div className="overlay-backdrop screener-backdrop"><section className="screener-window">
    <div className="overlay-title"><b>NSE screener: {names[category]}</b><button onClick={onClose}>Close</button></div>
    <div className="screener-meta"><span>{meta.quote_count || 0} of {meta.universe_total || 0} symbols quoted</span><span>{meta.coverage_pct ?? 0}% coverage</span><span>Scanned {scanned} UTC</span><span>Up {meta.advancers ?? 0}, down {meta.decliners ?? 0}, flat {meta.unchanged ?? 0}</span><span>Prices are a market snapshot, not exchange-certified live data.</span></div>
    <div className="screener-tools"><input value={filter} onChange={(event) => onFilter(event.target.value)} placeholder="Filter by symbol or company"/><div className="screener-actions">{CATEGORIES.map((value) => <button key={value} className={value === category ? "active" : ""} onClick={() => onCategory(value)}>{value === "unusual-volume" ? "UNUSUAL" : value.toUpperCase()}</button>)}<button onClick={onRefresh} disabled={busy}>{busy ? "Scanning…" : "↻ REFRESH"}</button><button onClick={onLive}>{live ? "Ⅱ PAUSE" : "▶ LIVE"}</button></div></div>
    <div className="screener-table-wrap"><table className="screener-table"><thead><tr><th>#</th><th>Symbol</th><th>Company</th><th>LTP ₹</th><th>Chg %</th><th>Volume</th><th>Turnover ₹</th><th>RVOL</th><th>Actions</th></tr></thead><tbody>
      {rows.map((row, index) => <tr key={`${row.symbol}-${index}`}><td data-label="#">{index + 1}</td><td data-label="Symbol"><button className="table-symbol" onClick={() => onSelect(row)}>{row.nse_symbol || row.symbol}</button></td><td data-label="Company" className="company-cell">{row.name || "-"}</td><td data-label="LTP ₹">{number(row.ltp)}</td><td data-label="Chg %" className={Number(row.change_pct || 0) >= 0 ? "positive" : "negative"}>{Number(row.change_pct || 0) >= 0 ? "+" : ""}{number(row.change_pct)}%</td><td data-label="Volume">{compact(row.volume)}</td><td data-label="Turnover ₹">{compact(row.turnover)}</td><td data-label="RVOL">{number(row.relative_volume)}</td><td data-label="Actions" className="row-actions"><button onClick={() => onDetails(row)}>Detail</button><button onClick={() => onWatch(row)}>Watch</button></td></tr>)}
      {!rows.length && <tr><td colSpan={9} className="no-rows">No rows match this filter.</td></tr>}
    </tbody></table></div>
    <div className="screener-footer"><span>{rows.length} shown of {payload.total} matches</span><span>{meta.failed_batches ? `${meta.failed_batches} quote batches failed. ` : ""}{live ? "Refreshing every 60 s" : "Auto-refresh paused"}</span><span>Select a symbol to chart it, or open Detail for a quote snapshot. Press Esc to close.</span></div>
  </section></div>;
}
function DetailOverlay({ row, onClose, onSelect, onWatch }) {
    const up = Number(row.change_pct || 0) >= 0;
    return <div className="overlay-backdrop detail-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget)
        onClose(); }}><section className="detail-window"><div className="overlay-title"><b>{displaySymbol(row.nse_symbol || row.symbol)}</b><button onClick={onClose}>Close</button></div><h2>{row.name || row.symbol}</h2><div className="detail-price">₹{number(row.ltp)} <span className={up ? "positive" : "negative"}>{up ? "+" : ""}{number(row.change_pct)}%</span></div><div className="detail-stats"><div><small>Volume</small><b>{compact(row.volume)}</b></div><div><small>Turnover (indicative)</small><b>₹{compact(row.turnover)}</b></div><div><small>Relative volume</small><b>{number(row.relative_volume)}×</b></div><div><small>NSE series</small><b>{row.series || "EQ"}</b></div></div><p className="detail-disclaimer">Market data is a market snapshot. Turnover and relative volume are indicative screening metrics, not exchange-certified figures or trading signals.</p><div className="detail-actions"><button onClick={onWatch}>Add to watchlist</button><button className="primary" onClick={onSelect}>Open chart</button></div></section></div>;
}
