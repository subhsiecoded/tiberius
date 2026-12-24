import { istParts } from "./market-clock.js";

export const INTERVAL_SECONDS = { "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400, "1w": 604800 };
export const MIN_BARS = 8;
export const MAX_BARS = 1500;
export const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];

export function seconds(ts) {
    if (ts === null || ts === undefined || ts === "")
        return NaN;
    const n = Number(ts);
    if (Number.isFinite(n))
        return n > 1e11 ? n / 1000 : n;
    const parsed = Date.parse(ts);
    return Number.isFinite(parsed) ? parsed / 1000 : NaN;
}

const num = (v) => (v === null || v === undefined || v === "" ? NaN : Number(v));

export function cleanCandles(candles) {
    if (!Array.isArray(candles))
        return [];
    const out = [];
    for (const row of candles) {
        if (!row || typeof row !== "object")
            continue;
        const t = seconds(row.ts);
        const close = num(row.close);
        if (!Number.isFinite(t) || !Number.isFinite(close))
            continue;
        const open = Number.isFinite(num(row.open)) ? num(row.open) : close;
        const high = Number.isFinite(num(row.high)) ? num(row.high) : Math.max(open, close);
        const low = Number.isFinite(num(row.low)) ? num(row.low) : Math.min(open, close);
        const bar = { t, open, high: Math.max(high, open, close), low: Math.min(low, open, close), close, volume: Math.max(0, num(row.volume) || 0) };
        const last = out.at(-1);
        if (last && last.t === t)
            out[out.length - 1] = bar;
        else if (!last || t > last.t)
            out.push(bar);
    }
    return out;
}

function istDate(t) {
    return istParts(new Date(t * 1000)).date;
}

function istWeek(t) {
    const { date, day } = istParts(new Date(t * 1000));
    const monday = Date.parse(`${date}T00:00:00Z`) - ((day + 6) % 7) * 86400000;
    return new Date(monday).toISOString().slice(0, 10);
}

export function samePeriod(a, b, interval) {
    if (interval === "1d")
        return istDate(a) === istDate(b);
    if (interval === "1w")
        return istWeek(a) === istWeek(b);
    return false;
}

export const NO_LIVE = { key: "", quote: null, bars: [], dayVolume: 0 };

export function advanceLive(state, key, quote, interval) {
    const base = state.key === key ? state : { ...NO_LIVE, key };
    if (!quote || quote === base.quote)
        return base;
    const price = num(quote.ltp);
    const t = seconds(quote.ts);
    if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(t))
        return { ...base, quote };
    const step = INTERVAL_SECONDS[interval] || 86400;
    if (step >= 86400)
        return { ...base, quote };
    const anchor = 9 * 3600 + 15 * 60 - 330 * 60;
    const start = Math.floor((t - anchor) / step) * step + anchor;
    const dayVolume = num(quote.volume) || 0;
    const traded = base.dayVolume && dayVolume > base.dayVolume ? dayVolume - base.dayVolume : 0;
    const last = base.bars.at(-1);
    let bars = base.bars;
    if (!last || start > last.t)
        bars = [...bars, { t: start, open: price, high: price, low: price, close: price, volume: traded, partial: !last }].slice(-240);
    else if (start === last.t)
        bars = [...bars.slice(0, -1), { ...last, high: Math.max(last.high, price), low: Math.min(last.low, price), close: price, volume: last.volume + traded }];
    return { ...base, quote, bars, dayVolume: Math.max(dayVolume, base.dayVolume) };
}

export function mergeLive(history, live, interval) {
    const quote = live?.quote;
    if (!history.length || !quote)
        return history;
    const price = num(quote.ltp);
    const t = seconds(quote.ts);
    if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(t))
        return history;
    const step = INTERVAL_SECONDS[interval] || 86400;
    const last = history.at(-1);
    if (step >= 86400) {
        const high = num(quote.high) || price;
        const low = num(quote.low) || price;
        if (samePeriod(last.t, t, interval)) {
            const daily = interval === "1d";
            return [...history.slice(0, -1), {
                ...last,
                open: daily && num(quote.open) > 0 ? num(quote.open) : last.open,
                close: price,
                high: Math.max(last.high, high, price),
                low: Math.min(last.low, low, price),
                volume: daily ? Math.max(last.volume, num(quote.volume) || 0) : last.volume
            }];
        }
        if (t <= last.t)
            return history;
        const open = num(quote.open) || price;
        return [...history, { t, open, high: Math.max(high, open, price), low: Math.min(low, open, price), close: price, volume: num(quote.volume) || 0 }];
    }
    const out = history.slice();
    for (const bar of live.bars) {
        const index = out.length - 1;
        const tail = out[index];
        if (Math.abs(bar.t - tail.t) < step / 2)
            out[index] = { ...tail, high: Math.max(tail.high, bar.high), low: Math.min(tail.low, bar.low), close: bar.close, volume: Math.max(tail.volume, bar.volume) };
        else if (bar.t > tail.t)
            out.push({ ...bar });
    }
    return out;
}

export function barCountdown(interval, now = Date.now()) {
    const step = INTERVAL_SECONDS[interval];
    const { minutes, seconds: secs } = istParts(new Date(now));
    const intoDay = minutes * 60 + secs;
    const open = 555 * 60;
    const close = 930 * 60;
    if (!step || intoDay < open || intoDay >= close)
        return null;
    const left = step >= 86400 ? close - intoDay : Math.min(step - ((intoDay - open) % step), close - intoDay);
    const h = Math.floor(left / 3600);
    const m = Math.floor((left % 3600) / 60);
    const s = left % 60;
    return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

export function sma(values, period) {
    const out = Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i += 1) {
        sum += values[i];
        if (i >= period)
            sum -= values[i - period];
        if (i >= period - 1)
            out[i] = sum / period;
    }
    return out;
}

export function ema(values, period) {
    const out = Array(values.length).fill(null);
    if (values.length < period)
        return out;
    const k = 2 / (period + 1);
    let prev = values.slice(0, period).reduce((a, b) => a + b, 0) / period;
    out[period - 1] = prev;
    for (let i = period; i < values.length; i += 1) {
        prev = values[i] * k + prev * (1 - k);
        out[i] = prev;
    }
    return out;
}

export function bollinger(values, period = 20, width = 2) {
    const mid = sma(values, period);
    const upper = Array(values.length).fill(null);
    const lower = Array(values.length).fill(null);
    for (let i = period - 1; i < values.length; i += 1) {
        let sum = 0;
        for (let j = i - period + 1; j <= i; j += 1)
            sum += (values[j] - mid[i]) ** 2;
        const dev = Math.sqrt(sum / period) * width;
        upper[i] = mid[i] + dev;
        lower[i] = mid[i] - dev;
    }
    return { mid, upper, lower };
}

export function rsi(values, period = 14) {
    const out = Array(values.length).fill(null);
    if (values.length <= period)
        return out;
    let gain = 0;
    let loss = 0;
    for (let i = 1; i <= period; i += 1) {
        const d = values[i] - values[i - 1];
        gain += Math.max(d, 0);
        loss += Math.max(-d, 0);
    }
    gain /= period;
    loss /= period;
    const at = () => (loss === 0 ? (gain === 0 ? 50 : 100) : 100 - 100 / (1 + gain / loss));
    out[period] = at();
    for (let i = period + 1; i < values.length; i += 1) {
        const d = values[i] - values[i - 1];
        gain = (gain * (period - 1) + Math.max(d, 0)) / period;
        loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
        out[i] = at();
    }
    return out;
}

export function macd(values, fast = 12, slow = 26, signal = 9) {
    const a = ema(values, fast);
    const b = ema(values, slow);
    const line = values.map((_, i) => (a[i] === null || b[i] === null ? null : a[i] - b[i]));
    const first = line.findIndex((v) => v !== null);
    const signalLine = Array(values.length).fill(null);
    if (first >= 0)
        ema(line.slice(first), signal).forEach((v, i) => { signalLine[first + i] = v; });
    return { line, signal: signalLine, hist: line.map((v, i) => (v === null || signalLine[i] === null ? null : v - signalLine[i])) };
}

export function vwap(bars) {
    const out = Array(bars.length).fill(null);
    let day = "";
    let value = 0;
    let volume = 0;
    bars.forEach((bar, i) => {
        const date = istDate(bar.t);
        if (date !== day) {
            day = date;
            value = 0;
            volume = 0;
        }
        value += ((bar.high + bar.low + bar.close) / 3) * bar.volume;
        volume += bar.volume;
        out[i] = volume > 0 ? value / volume : null;
    });
    return out;
}

export function heikinAshi(bars) {
    const out = [];
    bars.forEach((bar, i) => {
        const close = (bar.open + bar.high + bar.low + bar.close) / 4;
        const open = i ? (out[i - 1].open + out[i - 1].close) / 2 : (bar.open + bar.close) / 2;
        out.push({ ...bar, open, close, high: Math.max(bar.high, open, close), low: Math.min(bar.low, open, close) });
    });
    return out;
}

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export function clampView(view, total) {
    const bars = clamp(view.bars, MIN_BARS, Math.max(MIN_BARS, Math.min(MAX_BARS, total * 1.15 + 4)));
    const start = clamp(view.start, -bars * 0.4, Math.max(-bars * 0.4, total - bars * 0.2));
    return { start, bars };
}

export function latestView(total, bars = 90) {
    const shown = Math.min(bars, Math.max(MIN_BARS, total));
    const pad = Math.max(2, shown * 0.05);
    return { start: total - shown, bars: shown + pad };
}

export function followsLatest(view, total) {
    return view.start + view.bars >= total;
}

export function zoomView(view, factor, ratio, total) {
    const bars = clamp(view.bars * factor, MIN_BARS, Math.max(MIN_BARS, Math.min(MAX_BARS, total * 1.15 + 4)));
    const anchor = view.start + ratio * view.bars;
    return clampView({ bars, start: anchor - ratio * bars }, total);
}

export function niceTicks(min, max, count = 6) {
    const range = max - min;
    if (!(range > 0))
        return [min];
    const raw = range / Math.max(1, count);
    const power = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw) || 10 * power;
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-9; v += step)
        out.push(Number(v.toFixed(10)));
    return out;
}

export function priceScale({ min, max, top, height, log = false }) {
    const f = log ? Math.log : (v) => v;
    const g = log ? Math.exp : (v) => v;
    const lo = f(log ? Math.max(min, 1e-6) : min);
    const hi = f(Math.max(max, log ? 1e-5 : max));
    const span = hi - lo || 1;
    return {
        min, max, log,
        y: (price) => top + ((hi - f(log ? Math.max(price, 1e-6) : price)) / span) * height,
        price: (y) => g(hi - ((y - top) / height) * span)
    };
}

export function visibleRange(bars, view, extras = []) {
    const from = clamp(Math.floor(view.start), 0, bars.length);
    const to = clamp(Math.ceil(view.start + view.bars), 0, bars.length);
    let min = Infinity;
    let max = -Infinity;
    let volume = 0;
    for (let i = from; i < to; i += 1) {
        min = Math.min(min, bars[i].low);
        max = Math.max(max, bars[i].high);
        volume = Math.max(volume, bars[i].volume);
        for (const series of extras) {
            const v = series[i];
            if (v !== null && v !== undefined && Number.isFinite(v)) {
                min = Math.min(min, v);
                max = Math.max(max, v);
            }
        }
    }
    return { from, to, min, max, volume };
}

export function indexAtTime(bars, t) {
    if (!bars.length)
        return 0;
    let lo = 0;
    let hi = bars.length - 1;
    if (t <= bars[0].t) {
        const step = bars.length > 1 ? bars[1].t - bars[0].t : 86400;
        return (t - bars[0].t) / step;
    }
    if (t >= bars[hi].t) {
        const step = bars.length > 1 ? bars[hi].t - bars[hi - 1].t : 86400;
        return hi + (t - bars[hi].t) / step;
    }
    while (hi - lo > 1) {
        const mid = (lo + hi) >> 1;
        if (bars[mid].t <= t)
            lo = mid;
        else
            hi = mid;
    }
    return lo + (t - bars[lo].t) / (bars[hi].t - bars[lo].t);
}

export function timeAtIndex(bars, index) {
    if (!bars.length)
        return 0;
    const i = Math.round(index);
    if (i >= 0 && i < bars.length)
        return bars[i].t;
    const step = bars.length > 1 ? bars.at(-1).t - bars.at(-2).t : 86400;
    return i < 0 ? bars[0].t + i * step : bars.at(-1).t + (i - bars.length + 1) * step;
}

export function snapPrice(bar, price, yOf, reach = 9) {
    if (!bar)
        return price;
    let best = price;
    let distance = reach;
    for (const level of [bar.open, bar.high, bar.low, bar.close]) {
        const d = Math.abs(yOf(level) - yOf(price));
        if (d < distance) {
            distance = d;
            best = level;
        }
    }
    return best;
}

export function measure(a, b, bars) {
    const change = b.price - a.price;
    const from = Math.round(indexAtTime(bars, a.t));
    const to = Math.round(indexAtTime(bars, b.t));
    const lo = Math.max(0, Math.min(from, to));
    const hi = Math.min(bars.length - 1, Math.max(from, to));
    let volume = 0;
    for (let i = lo; i <= hi; i += 1)
        volume += bars[i].volume;
    return { change, pct: a.price ? (change / a.price) * 100 : 0, bars: to - from, seconds: b.t - a.t, volume };
}

export function spanText(secondsApart) {
    const s = Math.abs(secondsApart);
    if (s < 3600)
        return `${Math.round(s / 60)} min`;
    if (s < 86400)
        return `${(s / 3600).toFixed(1).replace(/\.0$/, "")} h`;
    const days = Math.round(s / 86400);
    return days === 1 ? "1 day" : `${days} days`;
}

export function segmentDistance(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const length = dx * dx + dy * dy;
    const u = length ? clamp(((px - x1) * dx + (py - y1) * dy) / length, 0, 1) : 0;
    return Math.hypot(px - (x1 + u * dx), py - (y1 + u * dy));
}

export function validDrawing(d) {
    const point = (p) => p && Number.isFinite(p.t) && Number.isFinite(p.price);
    if (!d || typeof d !== "object")
        return false;
    if (d.kind === "level")
        return Number.isFinite(d.a?.price);
    return ["trend", "fib"].includes(d.kind) && point(d.a) && point(d.b);
}

export function glide(velocity, elapsedMs) {
    return velocity * Math.exp(-elapsedMs / 180);
}
