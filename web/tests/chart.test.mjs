import assert from "node:assert/strict";
import test from "node:test";
import { NO_LIVE, advanceLive, barCountdown, bollinger, clampView, cleanCandles, ema, followsLatest, heikinAshi, indexAtTime, latestView, macd, measure, mergeLive, niceTicks, priceScale, rsi, segmentDistance, sma, snapPrice, spanText, timeAtIndex, validDrawing, visibleRange, vwap, zoomView } from "../lib/chart-math.js";
import { dayClosed, marketPhase, marketSession, phaseLabel, rememberStatus } from "../lib/market-clock.js";

const ist = (text) => Date.parse(`${text}+05:30`) / 1000;
const near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e, `${a} vs ${b}`);
const bar = (t, o, h, l, c, v = 100) => ({ t, open: o, high: h, low: l, close: c, volume: v });

test("the market clock follows the December 2026 timetable in any browser time zone", () => {
    const at = (h, m) => new Date(ist(`2026-12-24T${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:00`) * 1000);
    assert.equal(marketPhase(at(9, 5)), "pre-open");
    assert.equal(marketPhase(at(15, 29)), "open");
    assert.equal(marketPhase(at(15, 35)), "closing-auction");
    assert.equal(marketSession(at(15, 35)), "open");
    assert.equal(marketPhase(at(15, 47)), "closed");
    assert.equal(marketPhase(at(15, 55)), "post-close");
    assert.equal(marketPhase(new Date(ist("2026-12-26T11:00:00") * 1000)), "closed");
});

test("an exchange holiday from the server closes the day", () => {
    const christmas = new Date(ist("2026-12-25T11:00:00") * 1000);
    assert.equal(marketPhase(christmas), "open");
    rememberStatus({ date: "2026-12-25", day_closed: "Christmas" });
    assert.equal(marketPhase(christmas), "closed");
    assert.equal(dayClosed(christmas), "Christmas");
    assert.equal(phaseLabel(christmas), "Closed: Christmas");
    rememberStatus({ date: "2026-12-25" });
    assert.equal(marketPhase(christmas), "open");
});

test("a forming intraday candle keeps every high and low it has seen", () => {
    const history = [bar(ist("2026-12-24T10:00:00"), 100, 101, 99, 100)];
    let live = NO_LIVE;
    const ticks = [["10:05:10", 100.5, 1000], ["10:06:00", 103, 1100], ["10:07:00", 98, 1300], ["10:08:00", 99, 1350]];
    for (const [time, ltp, volume] of ticks)
        live = advanceLive(live, "X:5m", { ltp, volume, ts: ist(`2026-12-24T${time}`) }, "5m");
    const rows = mergeLive(history, live, "5m");
    assert.equal(rows.length, 2);
    assert.deepEqual([rows[1].open, rows[1].high, rows[1].low, rows[1].close, rows[1].volume], [100.5, 103, 98, 99, 350]);
    assert.equal(rows[1].t, ist("2026-12-24T10:05:00"));
    assert.equal(advanceLive(live, "X:5m", live.quote, "5m"), live);
    assert.equal(advanceLive(live, "Y:5m", { ltp: 5, ts: ist("2026-12-24T10:09:00") }, "5m").bars.length, 1);
});

test("hourly live bars line up with the 9:15 open", () => {
    const live = advanceLive(NO_LIVE, "X:1h", { ltp: 100, ts: ist("2026-12-24T11:40:00") }, "1h");
    assert.equal(live.bars[0].t, ist("2026-12-24T11:15:00"));
});

test("a daily chart adds today even after the close and never mixes two days", () => {
    const history = [bar(ist("2026-12-23T09:15:00"), 100, 105, 99, 104, 5000)];
    const preOpen = { ltp: 107, open: 0, ts: ist("2026-12-24T09:04:00") };
    let rows = mergeLive(history, advanceLive(NO_LIVE, "X:1d", preOpen, "1d"), "1d");
    assert.equal(rows.length, 2);
    assert.equal(rows[0].close, 104);
    const afterClose = { ltp: 103, open: 106, high: 108, low: 102, volume: 9000, ts: ist("2026-12-24T15:29:59") };
    rows = mergeLive(history, advanceLive(NO_LIVE, "X:1d", afterClose, "1d"), "1d");
    assert.deepEqual([rows[1].open, rows[1].high, rows[1].low, rows[1].close, rows[1].volume], [106, 108, 102, 103, 9000]);
    const sameDay = { ltp: 106, high: 106.5, low: 98.5, open: 100, volume: 7000, ts: ist("2026-12-23T14:00:00") };
    rows = mergeLive(history, advanceLive(NO_LIVE, "X:1d", sameDay, "1d"), "1d");
    assert.deepEqual([rows.length, rows[0].high, rows[0].low, rows[0].close, rows[0].volume], [1, 106.5, 98.5, 106, 7000]);
});

test("a weekly bar stays open until Monday", () => {
    const history = [bar(ist("2026-12-21T09:15:00"), 100, 105, 99, 104)];
    const at = (d, ltp) => mergeLive(history, advanceLive(NO_LIVE, "X:1w", { ltp, ts: ist(`${d}T10:00:00`) }, "1w"), "1w");
    assert.equal(at("2026-12-24", 108).length, 1);
    assert.equal(at("2026-12-28", 108).length, 2);
});

test("candles are cleaned, ordered and de-duplicated", () => {
    const rows = cleanCandles([{ ts: 100, close: 5 }, null, { ts: 100, open: 4, high: 3, low: 6, close: 5 }, { ts: 50, close: 9 }, { ts: 160, close: "x" }, { ts: "1970-01-01T00:05:00Z", close: 7 }]);
    assert.deepEqual(rows.map((r) => [r.t, r.low, r.high, r.close]), [[100, 4, 5, 5], [300, 7, 7, 7]]);
});

test("indicators match hand-worked values", () => {
    assert.deepEqual(sma([1, 2, 3, 4], 2), [null, 1.5, 2.5, 3.5]);
    assert.deepEqual(ema([1, 2, 3, 4], 3), [null, null, 2, 3]);
    const b = bollinger([2, 4, 4, 4, 5, 5, 7, 9], 8, 2);
    near(b.upper[7], 9);
    near(b.lower[7], 1);
    assert.equal(rsi(Array(20).fill(5))[19], 50);
    assert.equal(rsi(Array.from({ length: 20 }, (_, i) => i))[19], 100);
    const wilder = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00];
    near(rsi(wilder)[14], 70.46, 0.05);
    near(rsi(wilder)[15], 66.25, 0.1);
    const m = macd(Array.from({ length: 60 }, (_, i) => 100 + i));
    near(m.line[59], 7, 1e-6);
    near(m.hist[59], 0, 1e-6);
    assert.equal(m.line[24], null);
});

test("VWAP restarts every session", () => {
    const rows = [bar(ist("2026-12-23T15:00:00"), 10, 10, 10, 10, 100), bar(ist("2026-12-23T15:05:00"), 20, 20, 20, 20, 300), bar(ist("2026-12-24T09:15:00"), 50, 50, 50, 50, 10)];
    assert.deepEqual(vwap(rows), [10, 17.5, 50]);
    assert.deepEqual(vwap([bar(1, 1, 1, 1, 1, 0)]), [null]);
});

test("Heikin Ashi keeps highs and lows outside the body", () => {
    const [a, b] = heikinAshi([bar(1, 10, 12, 9, 11), bar(2, 11, 15, 10, 14)]);
    near(a.close, 10.5);
    near(b.open, (a.open + a.close) / 2);
    assert.ok(b.high >= Math.max(b.open, b.close) && b.low <= Math.min(b.open, b.close));
});

test("zoom keeps the bar under the cursor in place", () => {
    const view = { start: 100, bars: 80 };
    const next = zoomView(view, 0.5, 0.25, 500);
    near(next.start + 0.25 * next.bars, 120);
    near(next.bars, 40);
    assert.ok(zoomView(view, 1e6, 0.5, 500).bars <= 600);
    assert.ok(zoomView(view, 1e-6, 0.5, 500).bars >= 8);
    assert.ok(clampView({ start: 1e9, bars: 50 }, 100).start < 100);
    assert.ok(followsLatest(latestView(500), 500));
    assert.ok(!followsLatest({ start: 0, bars: 50 }, 500));
});

test("price scale round-trips in linear and log mode", () => {
    for (const log of [false, true]) {
        const s = priceScale({ min: 90, max: 210, top: 20, height: 400, log });
        near(s.y(210), 20);
        near(s.y(90), 420);
        near(s.price(s.y(133.7)), 133.7, 1e-6);
    }
    assert.deepEqual(niceTicks(0, 10, 5), [0, 2, 4, 6, 8, 10]);
    assert.ok(niceTicks(1322.1, 1345.5, 6).length >= 4);
    assert.deepEqual(niceTicks(5, 5), [5]);
});

test("drawings stay on their dates when history grows", () => {
    const rows = Array.from({ length: 10 }, (_, i) => bar(1000 + i * 60, 1, 1, 1, 1));
    near(indexAtTime(rows, 1000 + 4.5 * 60), 4.5);
    near(indexAtTime(rows, 1000 + 12 * 60), 12);
    near(indexAtTime(rows, 1000 - 120), -2);
    assert.equal(timeAtIndex(rows, 11), 1000 + 11 * 60);
    assert.equal(indexAtTime([bar(940, 1, 1, 1, 1), ...rows], timeAtIndex(rows, 3)), 4);
    assert.ok(validDrawing({ kind: "level", a: { price: 5 } }));
    assert.ok(!validDrawing({ kind: "trend", a: { t: 1, price: 5 } }));
    assert.ok(!validDrawing({ kind: "script", a: { t: 1, price: 5 }, b: { t: 1, price: 5 } }));
});

test("measuring, snapping and hit testing", () => {
    const rows = Array.from({ length: 5 }, (_, i) => bar(i * 86400, 100, 110, 90, 105, 10));
    const m = measure({ t: 0, price: 100 }, { t: 3 * 86400, price: 125 }, rows);
    assert.deepEqual([m.change, m.pct, m.bars, m.volume], [25, 25, 3, 40]);
    assert.equal(spanText(3 * 86400), "3 days");
    assert.equal(spanText(5400), "1.5 h");
    const y = (p) => 200 - p;
    assert.equal(snapPrice(rows[0], 108, y), 110);
    assert.equal(snapPrice(rows[0], 160, y), 160);
    assert.equal(segmentDistance(5, 5, 0, 0, 10, 0), 5);
    assert.equal(visibleRange(rows, { start: 1, bars: 2 }).from, 1);
});

test("the bar countdown stops at the close", () => {
    const at = (t) => ist(`2026-12-24T${t}`) * 1000;
    assert.equal(barCountdown("5m", at("09:16:30")), "3:30");
    assert.equal(barCountdown("1h", at("15:20:00")), "10:00");
    assert.equal(barCountdown("1d", at("14:00:00")), "1:30:00");
    assert.equal(barCountdown("5m", at("15:31:00")), null);
});
