import { rememberStatus } from "./market-clock.js";

export const TAPE_SORTS = {
    symbol: (r) => r.symbol, name: (r) => r.name.toLowerCase(), ltp: (r) => r.ltp, change: (r) => r.pct ?? -Infinity,
    volume: (r) => r.volume, value: (r) => r.ltp * r.volume
};

export class TapeStore {
    constructor() {
        this.rows = new Map();
        this.names = new Map();
        this.listeners = new Set();
        this.version = 0;
        this.meta = { stats: null, source: "", streaming: false, status: null, seq: 0, at: 0, refreshMs: 5000 };
    }
    subscribe = (listener) => {
        this.listeners.add(listener);
        return () => this.listeners.delete(listener);
    };
    snapshot = () => this.version;
    get(symbol) {
        return this.rows.get(symbol) || null;
    }
    needsNames() {
        return this.rows.size > 0 && this.names.size === 0;
    }
    apply(payload, now = Date.now()) {
        if (!payload || !Array.isArray(payload.rows) || !Number.isFinite(payload.seq))
            return 0;
        if (payload.names && typeof payload.names === "object")
            for (const [symbol, info] of Object.entries(payload.names))
                if (Array.isArray(info))
                    this.names.set(symbol, { name: String(info[0] || symbol), exchange: String(info[1] || ""), series: String(info[2] || "") });
        let changed = 0;
        for (const raw of payload.rows) {
            if (!Array.isArray(raw) || typeof raw[0] !== "string" || !(Number(raw[1]) > 0))
                continue;
            const [symbol, ltp, pct, volume, ts] = raw;
            const before = this.rows.get(symbol);
            if (before && Number.isFinite(ts) && Number.isFinite(before.ts) && ts < before.ts)
                continue;
            if (before && before.ltp === ltp && before.pct === pct && before.volume === volume)
                continue;
            const moved = before && before.ltp !== ltp ? (ltp > before.ltp ? 1 : -1) : 0;
            this.rows.set(symbol, { ltp, pct, volume, ts, move: moved || before?.move || 0, movedAt: moved ? now : before?.movedAt || 0 });
            changed += 1;
        }
        if (payload.market_status)
            rememberStatus(payload.market_status);
        this.meta = {
            stats: payload.stats || this.meta.stats, source: payload.source || "", streaming: Boolean(payload.streaming),
            status: payload.market_status || this.meta.status, seq: payload.seq, at: now, refreshMs: Number(payload.refresh_ms) || 5000
        };
        this.version += 1;
        this.listeners.forEach((listener) => listener());
        return changed;
    }
    list({ query = "", sort = "value", desc = true, exchange = "", move = "" } = {}) {
        const q = query.trim().toLowerCase();
        const key = TAPE_SORTS[sort] || TAPE_SORTS.value;
        const out = [];
        for (const [symbol, row] of this.rows) {
            const info = this.names.get(symbol);
            const item = { symbol, name: info?.name || symbol, exchange: info?.exchange || (symbol.endsWith(".BO") ? "BSE" : "NSE"), series: info?.series || "", ...row };
            if (exchange && item.exchange !== exchange)
                continue;
            if (move === "up" && !(item.pct > 0))
                continue;
            if (move === "down" && !(item.pct < 0))
                continue;
            if (q && !symbol.toLowerCase().includes(q) && !item.name.toLowerCase().includes(q))
                continue;
            out.push(item);
        }
        const direction = desc ? -1 : 1;
        return out.sort((a, b) => {
            const x = key(a);
            const y = key(b);
            return x < y ? -direction : x > y ? direction : a.symbol < b.symbol ? -1 : 1;
        });
    }
    movers(count = 12, minValue = 5e7) {
        const liquid = this.list({ sort: "change", exchange: "NSE" }).filter((r) => r.pct !== null && r.ltp * r.volume >= minValue);
        const up = liquid.filter((r) => r.pct > 0).slice(0, count);
        const down = liquid.filter((r) => r.pct < 0).slice(-count).reverse();
        const active = this.list({ sort: "value", exchange: "NSE" }).slice(0, count);
        return { up, down, active };
    }
}

export const tapeStore = new TapeStore();

export function windowed(total, scrollTop, viewport, rowHeight, overscan = 8) {
    const first = Math.max(0, Math.floor(scrollTop / rowHeight) - overscan);
    const last = Math.min(total, Math.ceil((scrollTop + viewport) / rowHeight) + overscan);
    return { first, last: Math.max(first, last), before: first * rowHeight, after: Math.max(0, total - last) * rowHeight };
}
