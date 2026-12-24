import { barCountdown, clampView, followsLatest, glide, indexAtTime, latestView, measure, segmentDistance, snapPrice, spanText, timeAtIndex, zoomView } from "../lib/chart-math";
import { compactNumber, paintChart, paintOverlay, price } from "./chart-painter";

const HIT = 8;
let serial = 0;
const newId = () => `d${Date.now().toString(36)}${(serial += 1)}`;

export default class ChartEngine {
    constructor({ stage, base, overlay, plus, onReadout, onDrawings, onSelect, onTool, onAuto }) {
        Object.assign(this, { stage, base, overlay, plus, onReadout, onDrawings, onSelect, onTool, onAuto });
        this.input = { bars: [], options: {}, studies: null, interval: "1d", drawings: [], alerts: [], live: NaN, prevClose: NaN, key: "" };
        this.view = { start: 0, bars: 90 };
        this.manual = null;
        this.tool = "cursor";
        this.selected = null;
        this.cursor = null;
        this.draft = null;
        this.ruler = null;
        this.drag = null;
        this.frame = null;
        this.pointers = new Map();
        this.raf = null;
        this.overlayOnly = true;
        this.lastReadout = "";
        this.abort = new AbortController();
        this.calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
        const on = (type, handler, options = {}) => stage.addEventListener(type, handler, { signal: this.abort.signal, ...options });
        on("pointerdown", this.down);
        on("pointermove", this.move);
        on("pointerup", this.up);
        on("pointercancel", this.cancel);
        on("pointerleave", this.leave);
        on("dblclick", this.double);
        on("wheel", this.wheel, { passive: false });
        on("keydown", this.key);
        window.addEventListener("tb-theme", this.repaint, { signal: this.abort.signal });
        document.fonts?.ready.then(this.repaint);
        this.observer = new ResizeObserver(this.repaint);
        this.observer.observe(stage);
        this.clock = window.setInterval(() => {
            const next = barCountdown(this.input.interval);
            if (next !== this.countdown)
                this.repaint();
        }, 1000);
    }
    destroy() {
        this.abort.abort();
        this.observer.disconnect();
        window.clearInterval(this.clock);
        if (this.raf !== null)
            window.cancelAnimationFrame(this.raf);
        this.raf = null;
        this.dead = true;
    }
    update(next) {
        const before = this.input;
        const total = next.bars.length;
        if (next.key !== before.key || (!before.bars.length && total)) {
            this.view = latestView(total, this.stage.clientWidth < 520 ? 48 : 96);
            this.manual = null;
            this.cursor = null;
            this.ruler = null;
            this.draft = null;
            this.select(null);
            this.onAuto?.(true);
        }
        else if (total && before.bars.length && next.bars[0].t !== before.bars[0].t && !followsLatest(this.view, before.bars.length)) {
            const centre = timeAtIndex(before.bars, this.view.start);
            this.view = clampView({ ...this.view, start: indexAtTime(next.bars, centre) }, total);
        }
        else if (total !== before.bars.length && followsLatest(this.view, before.bars.length))
            this.view = clampView({ ...this.view, start: this.view.start + total - before.bars.length }, total);
        this.input = next;
        this.repaint();
    }
    setTool(tool) {
        this.tool = tool;
        this.draft = null;
        this.ruler = null;
        this.stage.dataset.tool = tool;
        this.repaint();
    }
    repaint = () => {
        this.overlayOnly = false;
        this.schedule();
    };
    schedule() {
        if (this.raf !== null || this.dead)
            return;
        this.raf = window.requestAnimationFrame(() => {
            this.raf = null;
            this.paint();
        });
    }
    paint() {
        const { input } = this;
        if (!this.overlayOnly) {
            this.countdown = barCountdown(input.interval);
            this.frame = paintChart(this.base, { ...input, view: this.view, manual: this.manual, countdown: this.countdown, selected: this.selected });
            this.overlayOnly = true;
        }
        if (this.cursor && this.frame)
            this.locate(this.cursor.x, this.cursor.y);
        paintOverlay(this.overlay, this.frame, { cursor: this.cursor, draft: this.draft, ruler: this.ruler, interval: input.interval });
        this.placePlus();
        this.readout();
    }
    placePlus() {
        const show = Boolean(this.plus && this.cursor && this.frame && this.cursor.mouse && !this.drag && this.tool === "cursor" && this.cursor.y <= this.frame.box.priceBottom);
        if (!this.plus)
            return;
        this.plus.hidden = !show;
        if (show) {
            this.plus.style.transform = `translate(${this.frame.box.plotWidth - 22}px, ${Math.round(this.cursor.y - 10)}px)`;
            this.plus.title = `Alert at ${price(this.cursor.price)}`;
        }
    }
    readout() {
        const { bars, studies, options } = this.input;
        if (!bars.length || !studies)
            return;
        const index = this.cursor && bars[this.cursor.index] ? this.cursor.index : bars.length - 1;
        const bar = bars[index];
        const before = bars[index - 1];
        const at = (values) => (values ? values[index] : null);
        const out = {
            t: bar.t, open: bar.open, high: bar.high, low: bar.low, close: bar.close, volume: bar.volume, hovering: Boolean(this.cursor),
            change: before ? bar.close - before.close : null, pct: before?.close ? (bar.close / before.close - 1) * 100 : null,
            sma: options.sma ? at(studies.sma) : null, ema12: options.ema12 ? at(studies.ema12) : null, ema26: options.ema26 ? at(studies.ema26) : null,
            vwap: options.vwap ? at(studies.vwap) : null, upper: options.bands ? at(studies.bands.upper) : null, lower: options.bands ? at(studies.bands.lower) : null,
            rsi: options.rsi ? at(studies.rsi) : null, macd: options.macd ? at(studies.macd.line) : null, signal: options.macd ? at(studies.macd.signal) : null
        };
        const text = JSON.stringify(out);
        if (text !== this.lastReadout) {
            this.lastReadout = text;
            this.onReadout?.(out);
        }
    }
    point(event) {
        const rect = this.stage.getBoundingClientRect();
        return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    }
    region({ x, y }) {
        if (!this.frame)
            return "plot";
        if (y > this.frame.box.axisY)
            return "time";
        return x > this.frame.box.plotWidth ? "price" : "plot";
    }
    locate(x, y, mouse = this.cursor?.mouse) {
        const { bars } = this.input;
        const { box, step, scale } = this.frame;
        const index = Math.max(0, Math.min(bars.length - 1, Math.floor(this.view.start + x / step)));
        const free = scale.price(Math.max(box.top, Math.min(box.priceBottom, y)));
        this.cursor = { x, y, mouse, index, price: free };
        return this.cursor;
    }
    anchor(x, y) {
        const { bars } = this.input;
        const { step, scale, box } = this.frame;
        const index = Math.round(this.view.start + x / step - 0.5);
        const raw = scale.price(Math.max(box.top, Math.min(box.priceBottom, y)));
        return { t: timeAtIndex(bars, index), price: Number(snapPrice(bars[index], raw, scale.y).toFixed(2)) };
    }
    pixel(point) {
        return [this.frame.x(indexAtTime(this.input.bars, point.t)), this.frame.scale.y(point.price)];
    }
    hit(x, y) {
        for (const d of [...this.input.drawings].reverse()) {
            if (d.kind === "level") {
                if (Math.abs(this.frame.scale.y(d.a.price) - y) <= HIT)
                    return { id: d.id, part: "all" };
                continue;
            }
            const a = this.pixel(d.a);
            const b = this.pixel(d.b);
            if (Math.hypot(a[0] - x, a[1] - y) <= HIT + 3)
                return { id: d.id, part: "a" };
            if (Math.hypot(b[0] - x, b[1] - y) <= HIT + 3)
                return { id: d.id, part: "b" };
            if (segmentDistance(x, y, a[0], a[1], b[0], b[1]) <= HIT)
                return { id: d.id, part: "all" };
        }
        return null;
    }
    select(id) {
        if (this.selected === id)
            return;
        this.selected = id;
        this.onSelect?.(id);
    }
    commit(drawing) {
        this.onDrawings?.([...this.input.drawings, { ...drawing, id: newId() }]);
        this.draft = null;
        this.tool = "cursor";
        this.stage.dataset.tool = "cursor";
        this.onTool?.("cursor");
    }
    remove(id) {
        this.select(null);
        this.onDrawings?.(this.input.drawings.filter((d) => d.id !== id));
    }
    measureTo(b) {
        const a = this.ruler.a;
        const m = measure(a, b, this.input.bars);
        const sign = m.change >= 0 ? "+" : "";
        this.ruler = { a, b, lines: [`${sign}${price(m.change)}  ${sign}${m.pct.toFixed(2)}%`, `${Math.abs(m.bars)} bars, ${spanText(m.seconds)}`, `Volume ${compactNumber(m.volume)}`] };
    }
    down = (event) => {
        if (event.button !== 0 || !this.frame || !this.input.bars.length || event.target.closest("button"))
            return;
        this.stage.focus({ preventScroll: true });
        window.cancelAnimationFrame(this.gliding);
        const p = this.point(event);
        this.pointers.set(event.pointerId, p);
        this.stage.setPointerCapture?.(event.pointerId);
        if (this.pointers.size === 2) {
            const [a, b] = [...this.pointers.values()];
            this.drag = { kind: "pinch", gap: Math.max(20, Math.hypot(a.x - b.x, a.y - b.y)), view: this.view };
            this.draft = null;
            return;
        }
        const region = this.region(p);
        if (region === "price") {
            const { min, max } = this.frame.scale;
            this.drag = { kind: "price", y: p.y, min, max };
            return;
        }
        if (region === "time") {
            this.drag = { kind: "time", x: p.x, view: this.view };
            return;
        }
        const at = this.anchor(p.x, p.y);
        if (this.tool === "measure" || (event.shiftKey && this.tool === "cursor")) {
            this.ruler = { a: at, b: at, lines: [] };
            this.measureTo(at);
            this.drag = { kind: "ruler" };
        }
        else if (this.tool === "level")
            this.commit({ kind: "level", a: at });
        else if (this.tool === "trend" || this.tool === "fib") {
            if (this.draft) {
                this.commit({ kind: this.tool, a: this.draft.a, b: at });
                return;
            }
            this.draft = { kind: this.tool, a: at, b: at };
            this.drag = { kind: "draw", x: p.x, y: p.y };
        }
        else {
            this.ruler = null;
            const found = this.hit(p.x, p.y);
            this.select(found ? found.id : null);
            if (found) {
                const drawing = this.input.drawings.find((d) => d.id === found.id);
                this.drag = { kind: "edit", part: found.part, drawing, from: at, x: p.x, y: p.y, moved: false };
            }
            else {
                this.drag = { kind: "pan", x: p.x, y: p.y, view: this.view, manual: this.manual, speed: 0, at: performance.now(), lastX: p.x, moved: false };
                this.stage.classList.add("is-dragging");
            }
        }
        this.repaint();
    };
    move = (event) => {
        if (!this.frame || !this.input.bars.length)
            return;
        const p = this.point(event);
        const mouse = event.pointerType !== "touch";
        if (this.pointers.has(event.pointerId))
            this.pointers.set(event.pointerId, p);
        const { drag, frame } = this;
        const total = this.input.bars.length;
        const region = this.region(p);
        if (!drag)
            this.stage.dataset.region = region === "plot" && this.tool === "cursor" && mouse && this.hit(p.x, p.y) ? "drawing" : region;
        if (mouse || this.draft || this.ruler) {
            if (region === "plot" || drag)
                this.locate(Math.min(p.x, frame.box.plotWidth), p.y, mouse);
            else
                this.cursor = null;
        }
        if (!drag) {
            if (this.draft) {
                this.draft = { ...this.draft, b: this.anchor(p.x, p.y) };
            }
            this.schedule();
            return;
        }
        if (drag.kind === "pinch" && this.pointers.size === 2) {
            const [a, b] = [...this.pointers.values()];
            const gap = Math.max(20, Math.hypot(a.x - b.x, a.y - b.y));
            this.view = zoomView(drag.view, drag.gap / gap, Math.min(1, (a.x + b.x) / 2 / frame.box.plotWidth), total);
        }
        else if (drag.kind === "pan") {
            const now = performance.now();
            const speed = (p.x - drag.lastX) / Math.max(1, now - drag.at);
            drag.speed = drag.speed * 0.6 + speed * 0.4;
            drag.lastX = p.x;
            drag.at = now;
            drag.moved ||= Math.hypot(p.x - drag.x, p.y - drag.y) > 4;
            if (drag.moved && !mouse)
                this.cursor = null;
            this.view = clampView({ ...drag.view, start: drag.view.start - ((p.x - drag.x) / frame.box.plotWidth) * drag.view.bars }, total);
            if (drag.manual) {
                const shift = frame.scale.price(drag.y) - frame.scale.price(p.y);
                this.manual = { min: drag.manual.min + shift, max: drag.manual.max + shift };
            }
        }
        else if (drag.kind === "price") {
            const factor = Math.exp((p.y - drag.y) / 180);
            const middle = (drag.min + drag.max) / 2;
            const half = ((drag.max - drag.min) / 2) * Math.max(0.05, Math.min(20, factor));
            this.manual = { min: this.input.options.log ? Math.max(middle * 0.02, middle - half) : middle - half, max: middle + half };
            this.onAuto?.(false);
        }
        else if (drag.kind === "time")
            this.view = zoomView(drag.view, Math.exp((drag.x - p.x) / 220), 1, total);
        else if (drag.kind === "ruler")
            this.measureTo(this.anchor(Math.min(p.x, frame.box.plotWidth), p.y));
        else if (drag.kind === "draw")
            this.draft = { ...this.draft, b: this.anchor(p.x, p.y) };
        else if (drag.kind === "edit") {
            drag.moved ||= Math.hypot(p.x - drag.x, p.y - drag.y) > 3;
            if (drag.moved)
                this.edit(drag, this.anchor(p.x, p.y));
        }
        if (drag.kind === "ruler" || drag.kind === "draw")
            this.schedule();
        else
            this.repaint();
    };
    edit(drag, to) {
        const { drawing, part, from } = drag;
        const next = { ...drawing };
        if (drawing.kind === "level")
            next.a = { ...drawing.a, price: to.price };
        else if (part === "a" || part === "b")
            next[part] = to;
        else {
            const bars = this.input.bars;
            const slide = Math.round(indexAtTime(bars, to.t) - indexAtTime(bars, from.t));
            const lift = to.price - from.price;
            for (const end of ["a", "b"])
                next[end] = { t: timeAtIndex(bars, indexAtTime(bars, drawing[end].t) + slide), price: Number((drawing[end].price + lift).toFixed(2)) };
        }
        this.input = { ...this.input, drawings: this.input.drawings.map((d) => (d.id === drawing.id ? next : d)) };
    }
    up = (event) => {
        const { drag } = this;
        const p = this.point(event);
        this.pointers.delete(event.pointerId);
        this.stage.classList.remove("is-dragging");
        this.drag = null;
        if (!drag)
            return;
        if (drag.kind === "draw") {
            if (Math.hypot(p.x - drag.x, p.y - drag.y) > 6 && this.draft)
                this.commit({ kind: this.draft.kind, a: this.draft.a, b: this.draft.b });
        }
        else if (drag.kind === "edit" && drag.moved)
            this.onDrawings?.(this.input.drawings);
        else if (drag.kind === "ruler" && this.ruler && this.ruler.a.t === this.ruler.b.t && this.ruler.a.price === this.ruler.b.price)
            this.ruler = null;
        else if (drag.kind === "pan") {
            if (!drag.moved && event.pointerType === "touch")
                this.locate(p.x, p.y, false);
            else if (drag.moved && performance.now() - drag.at < 60 && Math.abs(drag.speed) > 0.25 && !this.calm)
                this.coast(drag.speed);
        }
        this.repaint();
    };
    coast(speed) {
        const began = performance.now();
        let last = began;
        const step = (now) => {
            const v = glide(speed, now - began);
            const width = this.frame?.box.plotWidth;
            if (this.dead || this.drag || !width || Math.abs(v) < 0.02)
                return;
            this.view = clampView({ ...this.view, start: this.view.start - ((v * (now - last)) / width) * this.view.bars }, this.input.bars.length);
            last = now;
            this.repaint();
            this.gliding = window.requestAnimationFrame(step);
        };
        this.gliding = window.requestAnimationFrame(step);
    }
    cancel = (event) => {
        this.pointers.delete(event.pointerId);
        this.drag = null;
        this.stage.classList.remove("is-dragging");
        this.schedule();
    };
    leave = (event) => {
        if (this.drag || event.pointerType === "touch")
            return;
        this.cursor = null;
        this.schedule();
    };
    double = (event) => {
        if (!this.frame)
            return;
        const region = this.region(this.point(event));
        if (region === "price")
            this.auto();
        else if (this.tool === "cursor")
            this.latest();
    };
    wheel = (event) => {
        const total = this.input.bars.length;
        if (!total || !this.frame)
            return;
        event.preventDefault();
        window.cancelAnimationFrame(this.gliding);
        const unit = event.deltaMode === 1 ? 16 : 1;
        const dx = event.deltaX * unit;
        const dy = event.deltaY * unit;
        const p = this.point(event);
        if (Math.abs(dx) > Math.abs(dy) || event.shiftKey) {
            const shift = (event.shiftKey && !dx ? dy : dx) / this.frame.box.plotWidth;
            this.view = clampView({ ...this.view, start: this.view.start + shift * this.view.bars }, total);
        }
        else {
            const strength = event.ctrlKey ? 0.01 : 0.0016;
            this.view = zoomView(this.view, Math.exp(Math.max(-0.5, Math.min(0.5, dy * strength))), Math.max(0, Math.min(1, p.x / this.frame.box.plotWidth)), total);
        }
        this.repaint();
    };
    key = (event) => {
        const { bars } = this.input;
        if (!bars.length || !this.frame || event.metaKey || event.altKey)
            return;
        const total = bars.length;
        const jump = event.ctrlKey ? 10 : 1;
        const moveTo = (index) => {
            const next = Math.max(0, Math.min(total - 1, index));
            if (next < this.view.start + 1)
                this.view = clampView({ ...this.view, start: next - 2 }, total);
            else if (next > this.view.start + this.view.bars - 2)
                this.view = clampView({ ...this.view, start: next - this.view.bars + 3 }, total);
            const x = (next - this.view.start + 0.5) * (this.frame.box.plotWidth / this.view.bars);
            this.cursor = { x, y: this.frame.scale.y(bars[next].close), index: next, price: bars[next].close, mouse: false };
        };
        const from = this.cursor?.index ?? total - 1;
        const actions = {
            ArrowLeft: () => (event.shiftKey ? this.shift(-0.2) : moveTo(from - jump)),
            ArrowRight: () => (event.shiftKey ? this.shift(0.2) : moveTo(from + jump)),
            Home: () => moveTo(0),
            End: () => { this.latest(); moveTo(total - 1); },
            "+": () => this.zoom(0.8), "=": () => this.zoom(0.8), "-": () => this.zoom(1.25),
            Delete: () => this.selected && this.remove(this.selected),
            Backspace: () => this.selected && this.remove(this.selected),
            Escape: () => {
                this.draft = null;
                this.ruler = null;
                this.cursor = null;
                this.select(null);
                if (this.tool !== "cursor") {
                    this.setTool("cursor");
                    this.onTool?.("cursor");
                }
            }
        };
        const action = actions[event.key];
        if (!action)
            return;
        event.preventDefault();
        action();
        this.repaint();
    };
    shift(share) {
        this.view = clampView({ ...this.view, start: this.view.start + share * this.view.bars }, this.input.bars.length);
    }
    zoom(factor) {
        this.view = zoomView(this.view, factor, followsLatest(this.view, this.input.bars.length) ? 1 : 0.5, this.input.bars.length);
        this.repaint();
    }
    latest() {
        this.view = latestView(this.input.bars.length, this.stage.clientWidth < 520 ? 48 : 96);
        this.auto();
    }
    all() {
        this.view = latestView(this.input.bars.length, this.input.bars.length);
        this.auto();
    }
    auto() {
        this.manual = null;
        this.onAuto?.(true);
        this.repaint();
    }
    png(title) {
        this.cursor = null;
        this.overlayOnly = false;
        this.paint();
        const head = 34;
        const ratio = this.base.width / this.base.getBoundingClientRect().width;
        const out = document.createElement("canvas");
        out.width = this.base.width;
        out.height = this.base.height + head * ratio;
        const ctx = out.getContext("2d");
        ctx.fillStyle = this.frame.theme.bg;
        ctx.fillRect(0, 0, out.width, out.height);
        ctx.fillStyle = this.frame.theme.paper;
        ctx.font = `600 ${14 * ratio}px ${this.frame.theme.font}`;
        ctx.textBaseline = "middle";
        ctx.fillText(title, 10 * ratio, (head / 2) * ratio);
        ctx.textAlign = "right";
        ctx.fillText("tiberius", out.width - 10 * ratio, (head / 2) * ratio);
        ctx.drawImage(this.base, 0, head * ratio);
        return new Promise((resolve) => out.toBlob(resolve, "image/png"));
    }
}
