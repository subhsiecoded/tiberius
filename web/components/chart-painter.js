import { FIB_LEVELS, indexAtTime, niceTicks, priceScale, visibleRange } from "../lib/chart-math";
import { istParts } from "../lib/market-clock";

const FALLBACK = {
    up: "#3f6b4a", down: "#9b4a32", paper: "#262016", muted: "#756a54", label: "#d9cdb0", bg: "#eae2cf", accent: "#6e5b3e",
    sma: "#8a6a1e", ema12: "#3d6a8a", ema26: "#7a4f7f"
};

export function alpha(color, a) {
    const hex = String(color).trim().replace("#", "");
    if (!/^[0-9a-f]{6}$/i.test(hex))
        return color;
    const n = parseInt(hex, 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
}

export function readTheme(element) {
    const css = getComputedStyle(element);
    const v = (name, key) => css.getPropertyValue(name).trim() || FALLBACK[key];
    return {
        up: v("--up", "up"), down: v("--down", "down"), paper: v("--paper", "paper"), muted: v("--paper-3", "muted"), label: v("--ink-3", "label"),
        bg: v("--ink-0", "bg"), accent: v("--marigold", "accent"), sma: v("--sma", "sma"), ema12: v("--ema12", "ema12"), ema26: v("--ema26", "ema26"),
        font: css.fontFamily || "system-ui, sans-serif", crisp: document.documentElement.dataset.theme === "terminal"
    };
}

export const price = (value) => (Number.isFinite(value) ? value.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "-");
export function compactNumber(value) {
    if (!Number.isFinite(value))
        return "-";
    const n = Math.abs(value);
    if (n >= 1e7)
        return `${(value / 1e7).toFixed(2)} Cr`;
    if (n >= 1e5)
        return `${(value / 1e5).toFixed(2)} L`;
    if (n >= 1e3)
        return `${(value / 1e3).toFixed(1)}K`;
    return Math.round(value).toLocaleString("en-IN");
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const isIntraday = (interval) => !["1d", "1w"].includes(interval);

export function timeText(t, interval, long = false) {
    if (!Number.isFinite(t))
        return "-";
    const { date, minutes } = istParts(new Date(t * 1000));
    const [y, m, d] = date.split("-");
    const day = `${Number(d)} ${MONTHS[Number(m) - 1]}`;
    const clock = `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
    if (isIntraday(interval))
        return long ? `${day} ${y}, ${clock}` : `${day} ${clock}`;
    return long ? `${day} ${y}` : `${day} '${y.slice(2)}`;
}

function axisTicks(bars, from, to, interval, room) {
    const marks = [];
    let previous = null;
    for (let i = Math.max(0, from); i < Math.min(bars.length, to); i += 1) {
        const { date, minutes } = istParts(new Date(bars[i].t * 1000));
        const [y, m, d] = date.split("-");
        const now = { y, m, date, slot: Math.floor(minutes / 60) };
        if (previous) {
            if (now.y !== previous.y)
                marks.push({ i, text: y, rank: 4 });
            else if (now.m !== previous.m)
                marks.push({ i, text: MONTHS[Number(m) - 1], rank: 3 });
            else if (now.date !== previous.date)
                marks.push({ i, text: `${Number(d)}`, rank: isIntraday(interval) ? 2.5 : 1, session: isIntraday(interval) });
            else if (now.slot !== previous.slot)
                marks.push({ i, text: `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`, rank: 1 });
        }
        previous = now;
    }
    const kept = [];
    for (const mark of [...marks].sort((a, b) => b.rank - a.rank || a.i - b.i))
        if (kept.every((k) => Math.abs(k.i - mark.i) >= room))
            kept.push(mark);
    return { kept, sessions: marks.filter((m) => m.session || (m.rank >= 3 && isIntraday(interval))) };
}

export function layout(width, height, options) {
    const right = width < 480 ? 68 : 74;
    const bottom = 24;
    const panes = [];
    const free = height - bottom - 8;
    const indicatorHeight = Math.max(44, Math.min(92, free * 0.17));
    let floor = height - bottom;
    for (const key of ["macd", "rsi"]) {
        if (options[key]) {
            panes.push({ key, top: floor - indicatorHeight + 8, height: indicatorHeight - 12 });
            floor -= indicatorHeight;
        }
    }
    const volume = options.volume ? { top: floor - Math.max(30, Math.min(64, free * 0.14)), bottom: floor - 2 } : null;
    const priceBottom = volume ? volume.top - 6 : floor - 6;
    return { width, height, left: 0, right, plotWidth: Math.max(60, width - right), top: 12, priceBottom, plotHeight: Math.max(60, priceBottom - 12), panes, volume, axisY: height - bottom };
}

function path(ctx, points) {
    let open = false;
    ctx.beginPath();
    for (const point of points) {
        if (!point) {
            open = false;
            continue;
        }
        if (open)
            ctx.lineTo(point[0], point[1]);
        else
            ctx.moveTo(point[0], point[1]);
        open = true;
    }
}

function series(ctx, values, from, to, x, y, color, width = 1.4, dash = []) {
    const points = [];
    for (let i = Math.max(0, from - 1); i < Math.min(values.length, to + 1); i += 1)
        points.push(values[i] === null || !Number.isFinite(values[i]) ? null : [x(i), y(values[i])]);
    path(ctx, points);
    ctx.setLineDash(dash);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineJoin = "round";
    ctx.stroke();
    ctx.setLineDash([]);
}

function tag(ctx, theme, box, y, text, background, color, sub) {
    const height = sub ? 30 : 18;
    const top = Math.max(0, Math.min(box.height - height, y - 9));
    ctx.fillStyle = background;
    ctx.fillRect(box.plotWidth + 1, top, box.right - 1, height);
    ctx.fillStyle = color;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(text, box.plotWidth + 7, top + 9.5);
    if (sub)
        ctx.fillText(sub, box.plotWidth + 7, top + 22);
}

export function fitCanvas(canvas, width, height) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    const w = Math.round(width * dpr);
    const h = Math.round(height * dpr);
    if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
    }
    const ctx = canvas.getContext("2d");
    if (ctx)
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return ctx;
}

function drawLine(ctx, box, a, b, color, width = 1.4, dash = []) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, box.top, box.plotWidth, box.plotHeight);
    ctx.clip();
    ctx.setLineDash(dash);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.stroke();
    ctx.restore();
}

function handle(ctx, theme, x, y) {
    ctx.fillStyle = theme.bg;
    ctx.strokeStyle = theme.accent;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.rect(x - 4, y - 4, 8, 8);
    ctx.fill();
    ctx.stroke();
}

export function paintDrawing(ctx, frame, d, active) {
    const { theme, box, scale, x, bars } = frame;
    const color = active ? theme.paper : theme.accent;
    const width = active ? 2 : 1.4;
    if (d.kind === "level") {
        const y = scale.y(d.a.price);
        if (y < box.top || y > box.priceBottom)
            return;
        drawLine(ctx, box, [0, y], [box.plotWidth, y], color, width);
        ctx.font = `11px ${theme.font}`;
        tag(ctx, theme, box, y, price(d.a.price), alpha(theme.accent, 1), theme.bg);
        if (active)
            handle(ctx, theme, box.plotWidth / 2, y);
        return;
    }
    const a = [x(indexAtTime(bars, d.a.t)), scale.y(d.a.price)];
    const b = [x(indexAtTime(bars, d.b.t)), scale.y(d.b.price)];
    drawLine(ctx, box, a, b, color, d.kind === "fib" ? 1 : width, d.kind === "fib" ? [4, 4] : []);
    if (d.kind === "fib") {
        const from = Math.min(a[0], b[0]);
        const to = Math.max(a[0], b[0]);
        ctx.font = `10.5px ${theme.font}`;
        FIB_LEVELS.forEach((level, i) => {
            const value = d.b.price + (d.a.price - d.b.price) * level;
            const y = scale.y(value);
            drawLine(ctx, box, [from, y], [Math.max(to, from + 60), y], alpha(color, 0.75), 1);
            if (i) {
                const above = scale.y(d.b.price + (d.a.price - d.b.price) * FIB_LEVELS[i - 1]);
                ctx.save();
                ctx.beginPath();
                ctx.rect(0, box.top, box.plotWidth, box.plotHeight);
                ctx.clip();
                ctx.fillStyle = alpha(theme.accent, i % 2 ? 0.05 : 0.1);
                ctx.fillRect(from, Math.min(above, y), Math.max(to - from, 60), Math.abs(above - y));
                ctx.restore();
            }
            if (y > box.top + 6 && y < box.priceBottom - 2) {
                ctx.fillStyle = theme.muted;
                ctx.textAlign = "left";
                ctx.textBaseline = "bottom";
                ctx.fillText(`${(level * 100).toFixed(1).replace(/\.0$/, "")}%  ${price(value)}`, Math.max(4, from + 4), y - 1);
            }
        });
    }
    if (active)
        [a, b].forEach((p) => handle(ctx, theme, p[0], p[1]));
}

export function paintChart(canvas, input) {
    const { bars, view, options, studies, interval, manual, live, prevClose, countdown, drawings, selected, alerts } = input;
    const rect = canvas.getBoundingClientRect();
    const width = Math.max(180, Math.floor(rect.width));
    const height = Math.max(160, Math.floor(rect.height));
    const ctx = fitCanvas(canvas, width, height);
    if (!ctx)
        return null;
    const theme = readTheme(canvas);
    ctx.fillStyle = theme.bg;
    ctx.fillRect(0, 0, width, height);
    if (!bars.length)
        return null;
    const box = layout(width, height, options);
    const overlays = [options.sma && studies.sma, options.ema12 && studies.ema12, options.ema26 && studies.ema26, options.vwap && studies.vwap,
        options.bands && studies.bands.upper, options.bands && studies.bands.lower].filter(Boolean);
    const seen = visibleRange(bars, view, overlays);
    if (!Number.isFinite(seen.min)) {
        seen.min = bars.at(-1).low;
        seen.max = bars.at(-1).high;
    }
    const span = Math.max(seen.max - seen.min, Math.abs(seen.max) * 0.001, 0.01);
    const limits = manual || { min: seen.min - span * 0.07, max: seen.max + span * 0.07 };
    const scale = priceScale({ ...limits, top: box.top, height: box.plotHeight, log: options.log });
    const step = box.plotWidth / view.bars;
    const x = (i) => (i - view.start + 0.5) * step;
    const frame = { ctx, theme, box, scale, x, step, bars, view, seen };

    ctx.font = `11px ${theme.font}`;
    const grid = alpha(theme.paper, theme.crisp ? 0.09 : 0.07);
    const { kept, sessions } = axisTicks(bars, seen.from, seen.to, interval, 64 / step);
    ctx.lineWidth = 1;
    if (sessions.length <= box.plotWidth / 24) {
        ctx.setLineDash([2, 4]);
        ctx.strokeStyle = alpha(theme.paper, 0.13);
        for (const s of sessions) {
            const at = Math.round(x(s.i) - step / 2) + 0.5;
            ctx.beginPath();
            ctx.moveTo(at, box.top);
            ctx.lineTo(at, box.axisY);
            ctx.stroke();
        }
        ctx.setLineDash([]);
    }
    ctx.textBaseline = "middle";
    for (const value of niceTicks(limits.min, limits.max, Math.max(3, Math.floor(box.plotHeight / 52)))) {
        const y = Math.round(scale.y(value)) + 0.5;
        if (y < box.top + 4 || y > box.priceBottom - 2)
            continue;
        ctx.strokeStyle = grid;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(box.plotWidth, y);
        ctx.stroke();
        ctx.fillStyle = theme.muted;
        ctx.textAlign = "left";
        ctx.fillText(price(value), box.plotWidth + 7, y);
    }
    ctx.textAlign = "center";
    for (const mark of kept) {
        const at = x(mark.i);
        if (at < 16 || at > box.plotWidth - 16)
            continue;
        ctx.strokeStyle = grid;
        ctx.beginPath();
        ctx.moveTo(Math.round(at) + 0.5, box.top);
        ctx.lineTo(Math.round(at) + 0.5, box.axisY);
        ctx.stroke();
        ctx.fillStyle = mark.rank >= 2.5 ? theme.paper : theme.muted;
        ctx.fillText(mark.text, at, box.axisY + 13);
    }

    const body = Math.max(1, Math.min(18, step * 0.68));
    if (box.volume) {
        const top = Math.max(1, seen.volume);
        for (let i = seen.from; i < seen.to; i += 1) {
            const b = bars[i];
            const h = (b.volume / top) * (box.volume.bottom - box.volume.top);
            ctx.fillStyle = alpha(b.close >= b.open ? theme.up : theme.down, 0.38);
            ctx.fillRect(x(i) - body / 2, box.volume.bottom - h, body, h);
        }
        if (options.volumeAverage)
            series(ctx, studies.volumeAverage, seen.from, seen.to, x, (v) => box.volume.bottom - (Math.min(v, top) / top) * (box.volume.bottom - box.volume.top), alpha(theme.muted, 0.8), 1);
    }

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, box.plotWidth, box.priceBottom + 4);
    ctx.clip();
    if (options.bands) {
        const { upper, lower } = studies.bands;
        ctx.beginPath();
        let begun = false;
        for (let i = Math.max(0, seen.from - 1); i < Math.min(bars.length, seen.to + 1); i += 1)
            if (upper[i] !== null) {
                if (begun)
                    ctx.lineTo(x(i), scale.y(upper[i]));
                else
                    ctx.moveTo(x(i), scale.y(upper[i]));
                begun = true;
            }
        for (let i = Math.min(bars.length, seen.to + 1) - 1; i >= Math.max(0, seen.from - 1); i -= 1)
            if (lower[i] !== null)
                ctx.lineTo(x(i), scale.y(lower[i]));
        ctx.closePath();
        ctx.fillStyle = alpha(theme.accent, 0.07);
        ctx.fill();
        series(ctx, upper, seen.from, seen.to, x, scale.y, alpha(theme.accent, 0.7), 1);
        series(ctx, lower, seen.from, seen.to, x, scale.y, alpha(theme.accent, 0.7), 1);
    }
    const shown = options.type === "heikin" ? studies.heikin : bars;
    if (options.type === "line" || options.type === "area") {
        const points = [];
        for (let i = Math.max(0, seen.from - 1); i < Math.min(bars.length, seen.to + 1); i += 1)
            points.push([x(i), scale.y(bars[i].close)]);
        if (options.type === "area" && points.length) {
            const fill = ctx.createLinearGradient(0, box.top, 0, box.priceBottom);
            fill.addColorStop(0, alpha(theme.accent, 0.26));
            fill.addColorStop(1, alpha(theme.accent, 0));
            path(ctx, points);
            ctx.lineTo(points.at(-1)[0], box.priceBottom);
            ctx.lineTo(points[0][0], box.priceBottom);
            ctx.closePath();
            ctx.fillStyle = fill;
            ctx.fill();
        }
        path(ctx, points);
        ctx.strokeStyle = theme.paper;
        ctx.lineWidth = 1.7;
        ctx.lineJoin = "round";
        ctx.stroke();
    }
    else {
        for (let i = seen.from; i < seen.to; i += 1) {
            const b = shown[i];
            const color = b.close >= b.open ? theme.up : theme.down;
            const cx = theme.crisp ? Math.round(x(i)) + 0.5 : x(i);
            ctx.strokeStyle = color;
            ctx.fillStyle = color;
            ctx.lineWidth = options.type === "bars" ? Math.max(1, Math.min(2, step * 0.2)) : 1;
            ctx.beginPath();
            ctx.moveTo(cx, scale.y(b.high));
            ctx.lineTo(cx, scale.y(b.low));
            if (options.type === "bars" && step > 3) {
                ctx.moveTo(cx - body / 2, scale.y(b.open));
                ctx.lineTo(cx, scale.y(b.open));
                ctx.moveTo(cx, scale.y(b.close));
                ctx.lineTo(cx + body / 2, scale.y(b.close));
            }
            ctx.stroke();
            if (options.type !== "bars") {
                const top = scale.y(Math.max(b.open, b.close));
                const h = Math.max(1, Math.abs(scale.y(b.open) - scale.y(b.close)));
                if (options.type === "hollow" && b.close >= b.open && body > 3) {
                    ctx.fillStyle = theme.bg;
                    ctx.fillRect(cx - body / 2, top, body, h);
                    ctx.strokeRect(cx - body / 2 + 0.5, top + 0.5, body - 1, Math.max(1, h - 1));
                }
                else
                    ctx.fillRect(cx - body / 2, top, body, h);
            }
        }
    }
    if (options.sma)
        series(ctx, studies.sma, seen.from, seen.to, x, scale.y, theme.sma);
    if (options.ema12)
        series(ctx, studies.ema12, seen.from, seen.to, x, scale.y, theme.ema12);
    if (options.ema26)
        series(ctx, studies.ema26, seen.from, seen.to, x, scale.y, theme.ema26);
    if (options.vwap)
        series(ctx, studies.vwap, seen.from, seen.to, x, scale.y, theme.paper, 1.3, [5, 3]);
    ctx.restore();

    for (const pane of box.panes) {
        const { top, height: h } = pane;
        ctx.strokeStyle = alpha(theme.paper, 0.16);
        ctx.beginPath();
        ctx.moveTo(0, Math.round(top - 5) + 0.5);
        ctx.lineTo(width, Math.round(top - 5) + 0.5);
        ctx.stroke();
        ctx.save();
        ctx.beginPath();
        ctx.rect(0, top - 2, box.plotWidth, h + 4);
        ctx.clip();
        if (pane.key === "rsi") {
            const y = (v) => top + ((100 - v) / 100) * h;
            ctx.fillStyle = alpha(theme.accent, 0.06);
            ctx.fillRect(0, y(70), box.plotWidth, y(30) - y(70));
            series(ctx, studies.rsi, seen.from, seen.to, x, y, theme.ema26, 1.3);
            ctx.restore();
            ctx.fillStyle = theme.muted;
            ctx.textAlign = "left";
            for (const v of [70, 30])
                ctx.fillText(String(v), box.plotWidth + 7, y(v));
        }
        else {
            const { line, signal, hist } = studies.macd;
            let peak = 1e-9;
            for (let i = seen.from; i < seen.to; i += 1)
                for (const v of [line[i], signal[i], hist[i]])
                    if (v !== null)
                        peak = Math.max(peak, Math.abs(v));
            const y = (v) => top + h / 2 - (v / peak) * (h / 2 - 1);
            for (let i = seen.from; i < seen.to; i += 1)
                if (hist[i] !== null) {
                    ctx.fillStyle = alpha(hist[i] >= 0 ? theme.up : theme.down, 0.45);
                    ctx.fillRect(x(i) - body / 2, Math.min(y(0), y(hist[i])), body, Math.max(1, Math.abs(y(hist[i]) - y(0))));
                }
            series(ctx, line, seen.from, seen.to, x, y, theme.ema12, 1.2);
            series(ctx, signal, seen.from, seen.to, x, y, theme.sma, 1.2);
            ctx.restore();
            ctx.fillStyle = theme.muted;
            ctx.textAlign = "left";
            ctx.fillText(price(peak), box.plotWidth + 7, top + 6);
        }
        ctx.fillStyle = theme.muted;
        ctx.textAlign = "left";
        ctx.fillText(pane.key === "rsi" ? "RSI 14" : "MACD 12 26 9", 6, top + 6);
    }

    ctx.strokeStyle = alpha(theme.paper, 0.2);
    ctx.beginPath();
    ctx.moveTo(box.plotWidth + 0.5, 0);
    ctx.lineTo(box.plotWidth + 0.5, box.axisY);
    ctx.lineTo(0, box.axisY);
    ctx.stroke();

    const inView = (p) => Number.isFinite(p) && p >= Math.min(limits.min, limits.max) && p <= Math.max(limits.min, limits.max);
    if (isIntraday(interval) && inView(prevClose)) {
        drawLine(ctx, box, [0, scale.y(prevClose)], [box.plotWidth, scale.y(prevClose)], alpha(theme.muted, 0.8), 1, [1, 4]);
        ctx.fillStyle = theme.muted;
        ctx.textAlign = "left";
        ctx.textBaseline = "bottom";
        ctx.fillText("Prev close", 6, scale.y(prevClose) - 2);
        ctx.textBaseline = "middle";
    }
    for (const alert of alerts || [])
        if (inView(alert.price)) {
            const y = scale.y(alert.price);
            drawLine(ctx, box, [0, y], [box.plotWidth, y], alpha(theme.paper, 0.55), 1, [8, 4, 2, 4]);
            ctx.fillStyle = theme.paper;
            ctx.textAlign = "left";
            ctx.textBaseline = "bottom";
            ctx.fillText(`Alert ${alert.op} ${price(alert.price)}`, 6, y - 2);
            ctx.textBaseline = "middle";
        }
    for (const d of drawings)
        paintDrawing(ctx, frame, d, d.id === selected);
    if (inView(live)) {
        const last = bars.at(-1);
        const color = last.close >= last.open ? theme.up : theme.down;
        const y = scale.y(live);
        drawLine(ctx, box, [0, y], [box.plotWidth, y], alpha(color, 0.75), 1, [2, 3]);
        ctx.font = `600 11px ${theme.font}`;
        tag(ctx, theme, box, y, price(live), color, theme.bg, countdown);
        ctx.font = `11px ${theme.font}`;
    }
    return frame;
}

export function paintOverlay(canvas, frame, input) {
    const rect = canvas.getBoundingClientRect();
    const ctx = fitCanvas(canvas, Math.max(180, Math.floor(rect.width)), Math.max(160, Math.floor(rect.height)));
    if (!ctx)
        return;
    ctx.clearRect(0, 0, rect.width, rect.height);
    if (!frame)
        return;
    const { theme, box, scale, x, bars, step } = frame;
    const { cursor, draft, ruler, interval } = input;
    ctx.font = `11px ${theme.font}`;
    if (draft)
        paintDrawing(ctx, { ...frame, ctx }, draft, true);
    if (ruler) {
        const a = [x(indexAtTime(bars, ruler.a.t)), scale.y(ruler.a.price)];
        const b = [x(indexAtTime(bars, ruler.b.t)), scale.y(ruler.b.price)];
        const color = ruler.b.price >= ruler.a.price ? theme.up : theme.down;
        ctx.fillStyle = alpha(color, 0.14);
        ctx.fillRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.strokeRect(Math.min(a[0], b[0]) + 0.5, Math.min(a[1], b[1]) + 0.5, Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));
        const lines = ruler.lines;
        const w = Math.max(...lines.map((l) => ctx.measureText(l).width)) + 16;
        const h = lines.length * 15 + 9;
        const lx = Math.max(4, Math.min(box.plotWidth - w - 4, (a[0] + b[0]) / 2 - w / 2));
        const below = ruler.b.price < ruler.a.price;
        const ly = Math.max(box.top, Math.min(box.priceBottom - h, below ? Math.max(a[1], b[1]) + 6 : Math.min(a[1], b[1]) - h - 6));
        ctx.fillStyle = color;
        ctx.fillRect(lx, ly, w, h);
        ctx.fillStyle = theme.bg;
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        lines.forEach((l, i) => ctx.fillText(l, lx + 8, ly + 12 + i * 15));
    }
    if (!cursor)
        return;
    const cx = x(cursor.index);
    if (theme.crisp && step > 3) {
        ctx.fillStyle = alpha(theme.paper, 0.1);
        ctx.fillRect(cx - step / 2, box.top, step, box.axisY - box.top);
    }
    ctx.setLineDash(theme.crisp ? [] : [3, 4]);
    ctx.strokeStyle = alpha(theme.paper, theme.crisp ? 0.6 : 0.45);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(Math.round(cx) + 0.5, box.top);
    ctx.lineTo(Math.round(cx) + 0.5, box.axisY);
    if (cursor.y <= box.priceBottom) {
        ctx.moveTo(0, Math.round(cursor.y) + 0.5);
        ctx.lineTo(box.plotWidth, Math.round(cursor.y) + 0.5);
    }
    ctx.stroke();
    ctx.setLineDash([]);
    if (cursor.y <= box.priceBottom) {
        const at = cursor.price;
        tag(ctx, theme, box, cursor.y, price(at), theme.paper, theme.bg);
    }
    const bar = bars[cursor.index];
    if (bar) {
        const text = timeText(bar.t, interval, true);
        const w = ctx.measureText(text).width + 14;
        const lx = Math.max(0, Math.min(box.plotWidth - w, cx - w / 2));
        ctx.fillStyle = theme.paper;
        ctx.fillRect(lx, box.axisY + 2, w, 19);
        ctx.fillStyle = theme.bg;
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(text, lx + 7, box.axisY + 12);
    }
}
