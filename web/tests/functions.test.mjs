import test from "node:test";
import assert from "node:assert/strict";
import { backtestQuery, describeAlert, evaluateAlerts, holdingsParam, normalizeSymbol, parseAlert, parseBacktest, parseCompare, parseFunction, parseHoldingLine } from "../lib/functions.js";

test("function codes and aliases", () => {
    assert.deepEqual(parseFunction("bt reliance sma 10 30"), { code: "BT", args: ["reliance", "sma", "10", "30"] });
    assert.equal(parseFunction("NT").code, "TRENDS");
    assert.equal(parseFunction("portfolio").code, "PORT");
    assert.equal(parseFunction("add TCS"), null);
    assert.equal(parseFunction("   "), null);
});

test("symbols default to NSE and index names map", () => {
    assert.equal(normalizeSymbol("reliance"), "RELIANCE.NS");
    assert.equal(normalizeSymbol("M&M"), "M&M.NS");
    assert.equal(normalizeSymbol("nifty"), "^NSEI");
    assert.equal(normalizeSymbol("TCS.BO"), "TCS.BO");
    assert.equal(normalizeSymbol("BTC-USD"), "BTC-USD");
    assert.equal(normalizeSymbol("bad symbol!"), null);
});

test("compare parsing", () => {
    assert.deepEqual(parseCompare(["tcs", "infy,", "nifty", "5y"]), { symbols: ["TCS.NS", "INFY.NS", "^NSEI"], range: "5y" });
    assert.match(parseCompare(["tcs"]).error, /two symbols/);
    assert.match(parseCompare("a b c d e f g".split(" ")).error, /six/);
});

test("backtest parsing fills defaults and validates", () => {
    assert.deepEqual(parseBacktest(["reliance"]), { symbol: "RELIANCE.NS", strategy: "sma", params: { fast: 20, slow: 50 }, range: "5y", cost: 0.1 });
    assert.deepEqual(parseBacktest(["tcs", "rsi", "14", "25", "75", "10y", "cost", "0.2"]),
        { symbol: "TCS.NS", strategy: "rsi", params: { period: 14, low: 25, high: 75 }, range: "10y", cost: 0.2 });
    assert.match(parseBacktest(["tcs", "sma", "50", "20"]).error, /shorter/);
    assert.match(parseBacktest(["tcs", "wat"]).error, /Did not understand/);
    assert.match(parseBacktest(["tcs", "cost", "9"]).error, /Cost/);
    assert.equal(backtestQuery({ strategy: "sma", params: { fast: 5, slow: 9 }, range: "2y", cost: 0.1 }), "strategy=sma&range=2y&cost=0.1&fast=5&slow=9");
});

test("holdings encode and parse", () => {
    assert.equal(holdingsParam([{ symbol: "RELIANCE.NS", qty: 10, avg: 1420.5 }, { symbol: "TCS.NS", qty: 3, avg: null }, { symbol: "X.NS", qty: 0 }]), "RELIANCE.NS:10:1420.5,TCS.NS:3");
    assert.deepEqual(parseHoldingLine("hdfcbank 12 1650"), { symbol: "HDFCBANK.NS", qty: 12, avg: 1650 });
    assert.deepEqual(parseHoldingLine("itc, 100"), { symbol: "ITC.NS", qty: 100, avg: null });
    assert.match(parseHoldingLine("itc").error, /quantity/);
    assert.match(parseHoldingLine("itc -3").error, /positive/);
});

test("alerts fire once with the price that triggered them", () => {
    const alerts = [{ id: 1, symbol: "TCS.NS", kind: "above", value: 3500 }, { id: 2, symbol: "INFY.NS", kind: "below", value: 1400 },
        { id: 3, symbol: "ITC.NS", kind: "move", value: 3 }, { id: 4, symbol: "SBIN.NS", kind: "above", value: 900 }];
    const quotes = { "TCS.NS": { ltp: 3501, change_pct: 1 }, "INFY.NS": { ltp: 1450, change_pct: 0 }, "ITC.NS": { ltp: 400, change_pct: -3.2 } };
    const { fired, next } = evaluateAlerts(alerts, quotes, 1000);
    assert.deepEqual(fired.map((a) => a.id), [1, 3]);
    assert.equal(next[0].firedPrice, 3501);
    assert.equal(next[2].firedChange, -3.2);
    assert.equal(evaluateAlerts(next, quotes, 2000).fired.length, 0);
    assert.deepEqual(parseAlert(["reliance", "below", "1,400"]), { symbol: "RELIANCE.NS", kind: "below", value: 1400 });
    assert.match(parseAlert(["x", "sideways", "1"]).error, /above, below or move/);
    assert.equal(describeAlert({ symbol: "ITC.NS", kind: "move", value: 3 }, (s) => s.replace(".NS", "")), "ITC moves 3% or more in a day");
});
