"use client";
import { useEffect, useMemo, useRef, useState } from "react";

const COLORS = ["var(--paper)", "var(--ema12)", "var(--ema26)", "var(--up)", "var(--sma)", "var(--down)"];
const PAD = { l: 62, r: 12, t: 12, b: 26 };

function niceTicks(lo, hi, count = 5) {
    const span = hi - lo || Math.abs(hi) || 1;
    const raw = span / count;
    const mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step)
        out.push(Number(v.toFixed(10)));
    return out;
}

export function inrCompact(v) {
    const a = Math.abs(v);
    const sign = v < 0 ? "-" : "";
    if (a >= 1e7)
        return `${sign}₹${(a / 1e7).toFixed(a >= 1e9 ? 0 : 2)}Cr`;
    if (a >= 1e5)
        return `${sign}₹${(a / 1e5).toFixed(a >= 1e6 ? 1 : 2)}L`;
    return `${sign}₹${Math.round(a).toLocaleString("en-IN")}`;
}

export default function LineChart({ series, label = "Chart", baseline = null, format = (v) => v.toFixed(0), tickFormat = null }) {
    const [hover, setHover] = useState(null);
    const box = useRef(null);
    const [W, setW] = useState(800);
    useEffect(() => {
        const el = box.current;
        if (!el || typeof ResizeObserver === "undefined")
            return undefined;
        const ro = new ResizeObserver(([entry]) => setW(Math.max(300, Math.round(entry.contentRect.width))));
        ro.observe(el);
        return () => ro.disconnect();
    }, []);
    const H = W < 560 ? 220 : 280;
    const model = useMemo(() => {
        const clean = (series || []).filter((s) => s.points?.length > 1);
        if (!clean.length)
            return null;
        const dates = clean[0].points.map((p) => p[0]);
        const values = clean.flatMap((s) => s.points.map((p) => p[1])).concat(baseline !== null ? [baseline] : []);
        let lo = Math.min(...values);
        let hi = Math.max(...values);
        const pad = (hi - lo) * 0.06 || 1;
        lo -= pad;
        hi += pad;
        const x = (i, n) => PAD.l + (i / Math.max(1, n - 1)) * (W - PAD.l - PAD.r);
        const y = (v) => PAD.t + (1 - (v - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
        const lines = clean.map((s, k) => ({
            label: s.label,
            color: COLORS[k % COLORS.length],
            d: s.points.map((p, i) => `${i ? "L" : "M"}${x(i, s.points.length).toFixed(1)},${y(p[1]).toFixed(1)}`).join(""),
            points: s.points
        }));
        return { lines, dates, ticks: niceTicks(lo, hi, H < 250 ? 4 : 5), x, y, lo, hi };
    }, [series, baseline, W, H]);
    if (!model)
        return <div className="fn-empty" ref={box}>Not enough data to draw this chart.</div>;
    const n = model.dates.length;
    const onMove = (event) => {
        const rect = event.currentTarget.getBoundingClientRect();
        const px = ((event.clientX - rect.left) / rect.width) * W;
        const i = Math.round(((px - PAD.l) / (W - PAD.l - PAD.r)) * (n - 1));
        setHover(i >= 0 && i < n ? i : null);
    };
    return <figure className="fn-chart" ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {model.ticks.map((t) => <g key={t}><line x1={PAD.l} x2={W - PAD.r} y1={model.y(t)} y2={model.y(t)} className="fn-grid"/><text x={PAD.l - 6} y={model.y(t) + 4} textAnchor="end" className="fn-tick">{(tickFormat || format)(t)}</text></g>)}
        {baseline !== null && <line x1={PAD.l} x2={W - PAD.r} y1={model.y(baseline)} y2={model.y(baseline)} className="fn-baseline"/>}
        {model.lines.map((l) => <path key={l.label} d={l.d} fill="none" stroke={l.color} strokeWidth="1.6" vectorEffect="non-scaling-stroke"/>)}
        {hover !== null && <line x1={model.x(hover, n)} x2={model.x(hover, n)} y1={PAD.t} y2={H - PAD.b} className="fn-cursor"/>}
        <text x={PAD.l} y={H - 6} className="fn-tick">{model.dates[0]}</text>
        <text x={W - PAD.r} y={H - 6} textAnchor="end" className="fn-tick">{model.dates[n - 1]}</text>
      </svg>
      <figcaption className="fn-legend">
        {hover !== null && <span className="fn-legend-date">{model.dates[hover]}</span>}
        {model.lines.map((l) => {
            const p = l.points[hover ?? l.points.length - 1];
            return <span key={l.label}><i style={{ background: l.color }}/>{l.label} <b>{p ? format(p[1]) : "-"}</b></span>;
        })}
      </figcaption>
    </figure>;
}
