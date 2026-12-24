import assert from "node:assert/strict";
import test from "node:test";
import { TapeStore, windowed } from "../lib/tape.js";
import { matchRoute } from "../lib/gateway.js";

const full = {
    seq: 1000, full: true, source: "exchange", refresh_ms: 500, stats: { advancers: 2, decliners: 1, total: 3 },
    rows: [["TCS.NS", 100, 1.5, 9000000, 10], ["INFY.NS", 50, -2, 4000000, 10], ["ONLY.BO", 5, 3, 100, 10]],
    names: { "TCS.NS": ["Tata Consultancy", "NSE", "EQ"], "INFY.NS": ["Infosys", "NSE", "EQ"], "ONLY.BO": ["Only BSE", "BSE", "X"] }
};

test("deltas update prices and mark the direction", () => {
    const store = new TapeStore();
    let calls = 0;
    const off = store.subscribe(() => { calls += 1; });
    assert.equal(store.apply(full, 5), 3);
    assert.equal(store.apply({ seq: 1001, rows: [["TCS.NS", 101, 2.5, 9000100, 11]] }, 6), 1);
    assert.deepEqual([store.get("TCS.NS").ltp, store.get("TCS.NS").move, store.get("TCS.NS").movedAt], [101, 1, 6]);
    assert.equal(store.apply({ seq: 1002, rows: [["TCS.NS", 99, 0, 1, 4]] }, 7), 0);
    assert.equal(store.get("TCS.NS").ltp, 101);
    assert.equal(calls, 3);
    off();
    assert.equal(store.apply({ rows: "x" }), 0);
    assert.equal(store.apply({ seq: 1, rows: [["BAD", 0, 1, 1, 1], null, [5, 5]] }), 0);
});

test("search, filters and sorting cover both exchanges", () => {
    const store = new TapeStore();
    store.apply(full);
    assert.deepEqual(store.list().map((r) => r.symbol), ["TCS.NS", "INFY.NS", "ONLY.BO"]);
    assert.deepEqual(store.list({ sort: "change", desc: false }).map((r) => r.symbol), ["INFY.NS", "TCS.NS", "ONLY.BO"]);
    assert.deepEqual(store.list({ query: "only" }).map((r) => r.exchange), ["BSE"]);
    assert.deepEqual(store.list({ move: "down" }).map((r) => r.symbol), ["INFY.NS"]);
    const { up, down } = store.movers();
    assert.deepEqual([up.map((r) => r.symbol), down.map((r) => r.symbol)], [["TCS.NS"], ["INFY.NS"]]);
});

test("only the rows on screen are drawn", () => {
    const w = windowed(5000, 2800, 560, 28, 5);
    assert.deepEqual([w.first, w.last, w.before], [95, 125, 95 * 28]);
    assert.equal(w.before + (w.last - w.first) * 28 + w.after, 5000 * 28);
    assert.deepEqual(windowed(3, 0, 560, 28), { first: 0, last: 3, before: 0, after: 0 });
});

test("the whole-market feed is for the owner only", () => {
    assert.equal(matchRoute(["market", "tape"]).owner, true);
    assert.equal(Boolean(matchRoute(["market", "quotes"]).owner), false);
});
