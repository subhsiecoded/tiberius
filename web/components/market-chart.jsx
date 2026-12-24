"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import ChartEngine from "./chart-engine";
import { compactNumber, isIntraday, price, timeText } from "./chart-painter";
import Icon from "./icons";
import { bollinger, ema, heikinAshi, macd, rsi, sma, validDrawing, vwap } from "../lib/chart-math";

const SETTINGS_KEY = "tiberius.chart.v2";
const DRAWINGS_KEY = "tiberius.drawings.v1";
const DEFAULTS = { type: "candles", volume: true, sma: true, ema12: false, ema26: false, vwap: false, bands: false, rsi: false, macd: false, log: false };
const TYPES = [["candles", "Candles"], ["hollow", "Hollow candles"], ["bars", "Bars"], ["heikin", "Heikin Ashi"], ["line", "Line"], ["area", "Area"]];
const STUDIES = [["volume", "Volume"], ["sma", "SMA 20"], ["ema12", "EMA 12"], ["ema26", "EMA 26"], ["vwap", "VWAP"], ["bands", "Bollinger"], ["rsi", "RSI"], ["macd", "MACD"]];
const TOOLS = [["cursor", "Crosshair: drag to move, scroll to zoom"], ["trend", "Trend line"], ["level", "Price level"], ["fib", "Fibonacci retracement"], ["measure", "Measure (or hold Shift and drag)"]];

function read(key, fallback) {
    try {
        const raw = window.localStorage.getItem(key);
        return raw ? JSON.parse(raw) : fallback;
    }
    catch {
        return fallback;
    }
}
function write(key, value) {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    }
    catch {
    }
}
function savedSettings() {
    if (typeof window === "undefined")
        return DEFAULTS;
    const raw = read(SETTINGS_KEY, {});
    const out = { ...DEFAULTS };
    for (const [key, value] of Object.entries(DEFAULTS))
        if (typeof raw?.[key] === typeof value)
            out[key] = raw[key];
    if (!TYPES.some(([type]) => type === out.type))
        out.type = "candles";
    return out;
}
function savedDrawings(symbol) {
    if (typeof window === "undefined")
        return [];
    const all = read(DRAWINGS_KEY, {});
    return Array.isArray(all?.[symbol]) ? all[symbol].filter(validDrawing).slice(0, 60) : [];
}
function saveDrawings(symbol, list) {
    const all = read(DRAWINGS_KEY, {});
    const next = { ...(all && typeof all === "object" ? all : {}), [symbol]: list };
    if (!list.length)
        delete next[symbol];
    write(DRAWINGS_KEY, next);
}

function Readout({ data, options, interval, name }) {
    if (!data)
        return null;
    const tone = (data.change ?? data.close - data.open) >= 0 ? "positive" : "negative";
    const extra = [
        options.sma && ["SMA", data.sma, "sma-key"], options.ema12 && ["EMA12", data.ema12, "ema12-key"], options.ema26 && ["EMA26", data.ema26, "ema26-key"],
        options.vwap && ["VWAP", data.vwap, ""], options.bands && data.upper !== null && ["Bands", `${price(data.lower)} to ${price(data.upper)}`, ""],
        options.rsi && data.rsi !== null && ["RSI", data.rsi.toFixed(1), "ema26-key"], options.macd && data.macd !== null && ["MACD", data.macd.toFixed(2), "ema12-key"]
    ].filter((row) => row && row[1] !== null && row[1] !== undefined);
    return <div className="chart-readout">
      <div><b>{name}</b> <time>{timeText(data.t, interval, true)}</time></div>
      <div className="chart-ohlc">
        <span>O <b>{price(data.open)}</b></span><span>H <b>{price(data.high)}</b></span><span>L <b>{price(data.low)}</b></span><span>C <b className={tone}>{price(data.close)}</b></span>
        {data.change !== null && <span className={tone}>{data.change >= 0 ? "+" : ""}{price(data.change)} ({data.pct >= 0 ? "+" : ""}{data.pct.toFixed(2)}%)</span>}
        {data.volume > 0 && <span>Vol <b>{compactNumber(data.volume)}</b></span>}
      </div>
      {extra.length > 0 && <div className="chart-ohlc">{extra.map(([label, value, key]) => <span key={label} className={key}>{label} <b>{typeof value === "number" ? price(value) : value}</b></span>)}</div>}
    </div>;
}

export default function MarketChart({ bars, symbol, name, interval, loading = false, livePrice, prevClose, alerts, onAlert }) {
    const rootRef = useRef(null);
    const stageRef = useRef(null);
    const baseRef = useRef(null);
    const overlayRef = useRef(null);
    const plusRef = useRef(null);
    const engineRef = useRef(null);
    const symbolRef = useRef(symbol);
    const [settings, setSettings] = useState(savedSettings);
    const [book, setBook] = useState(() => ({ symbol, list: savedDrawings(symbol) }));
    const [tool, setTool] = useState("cursor");
    const [selected, setSelected] = useState(null);
    const [auto, setAuto] = useState(true);
    const [readout, setReadout] = useState(null);
    const [expanded, setExpanded] = useState(false);
    if (book.symbol !== symbol)
        setBook({ symbol, list: savedDrawings(symbol) });

    const studies = useMemo(() => {
        const closes = bars.map((b) => b.close);
        return {
            sma: sma(closes, 20), ema12: ema(closes, 12), ema26: ema(closes, 26), bands: bollinger(closes), rsi: rsi(closes), macd: macd(closes),
            vwap: vwap(bars), heikin: heikinAshi(bars)
        };
    }, [bars]);
    const options = useMemo(() => ({ ...settings, vwap: settings.vwap && isIntraday(interval) }), [settings, interval]);

    useEffect(() => {
        symbolRef.current = symbol;
    }, [symbol]);

    useEffect(() => {
        const engine = new ChartEngine({
            stage: stageRef.current, base: baseRef.current, overlay: overlayRef.current, plus: plusRef.current,
            onReadout: setReadout, onSelect: setSelected, onTool: setTool, onAuto: setAuto,
            onDrawings: (list) => {
                saveDrawings(symbolRef.current, list);
                setBook({ symbol: symbolRef.current, list });
            }
        });
        engineRef.current = engine;
        return () => {
            engine.destroy();
            engineRef.current = null;
        };
    }, []);

    useEffect(() => {
        engineRef.current?.update({
            bars, studies, options, interval, key: `${symbol}:${interval}`, drawings: book.symbol === symbol ? book.list : [], alerts: alerts || [],
            live: Number(livePrice), prevClose: Number(prevClose)
        });
    }, [bars, studies, options, interval, symbol, book, alerts, livePrice, prevClose]);

    useEffect(() => {
        if (!expanded)
            return undefined;
        const onKey = (event) => {
            if (event.key === "Escape")
                setExpanded(false);
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [expanded]);

    const change = (patch) => {
        const next = { ...settings, ...patch };
        setSettings(next);
        write(SETTINGS_KEY, next);
    };
    const pick = (next) => {
        setTool(next);
        engineRef.current?.setTool(next);
        stageRef.current?.focus({ preventScroll: true });
    };
    const clear = () => {
        saveDrawings(symbol, []);
        setSelected(null);
        setBook({ symbol, list: [] });
    };
    const download = async () => {
        const blob = await engineRef.current?.png(`${name || symbol}  ${interval}`);
        if (!blob)
            return;
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = `${(name || symbol).replace(/[^A-Za-z0-9]+/g, "-")}-${interval}.png`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 2000);
    };

    return <div className={`market-chart${expanded ? " is-expanded" : ""}`} ref={rootRef}>
      <div className="market-chart-controls">
        <label className="chart-type"><span className="sr-only">Chart type</span>
          <select value={settings.type} onChange={(event) => change({ type: event.target.value })}>{TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
        </label>
        <div className="chart-control-group" role="group" aria-label="Indicators">
          {STUDIES.map(([key, label]) => <button key={key} type="button" aria-pressed={settings[key]} disabled={key === "vwap" && !isIntraday(interval)} title={key === "vwap" && !isIntraday(interval) ? "VWAP needs an intraday interval" : undefined} className={settings[key] ? `active ${key}-key` : ""} onClick={() => change({ [key]: !settings[key] })}>{label}</button>)}
        </div>
        <div className="chart-control-group chart-tools" role="group" aria-label="Drawing tools">
          {TOOLS.map(([key, label]) => <button key={key} type="button" title={label} aria-label={label} aria-pressed={tool === key} className={tool === key ? "active" : ""} onClick={() => pick(key)}><Icon name={key} size={17}/></button>)}
          <button type="button" title={selected ? "Delete the selected drawing" : "Clear all drawings"} aria-label={selected ? "Delete the selected drawing" : "Clear all drawings"} disabled={!book.list.length} onClick={() => (selected ? engineRef.current?.remove(selected) : clear())}><Icon name="erase" size={17}/></button>
        </div>
        <div className="chart-control-group chart-tools" role="group" aria-label="View">
          <button type="button" title="Zoom in" aria-label="Zoom in" onClick={() => engineRef.current?.zoom(0.75)}><Icon name="plus" size={17}/></button>
          <button type="button" title="Zoom out" aria-label="Zoom out" onClick={() => engineRef.current?.zoom(1.33)}><Icon name="minus" size={17}/></button>
          <button type="button" title="Back to the latest candles" aria-label="Back to the latest candles" onClick={() => engineRef.current?.latest()}><Icon name="latest" size={17}/></button>
          <button type="button" title="Show all history" aria-label="Show all history" onClick={() => engineRef.current?.all()}><Icon name="fit" size={17}/></button>
          <button type="button" title="Fit prices automatically" aria-label="Fit prices automatically" aria-pressed={auto} className={auto ? "active text" : "text"} onClick={() => engineRef.current?.auto()}>Auto</button>
          <button type="button" title="Logarithmic price scale" aria-label="Logarithmic price scale" aria-pressed={settings.log} className={settings.log ? "active text" : "text"} onClick={() => change({ log: !settings.log })}>Log</button>
          <button type="button" title="Save as an image" aria-label="Save as an image" onClick={() => void download()}><Icon name="download" size={17}/></button>
          <button type="button" title={expanded ? "Exit full screen" : "Full screen"} aria-label={expanded ? "Exit full screen" : "Full screen"} aria-pressed={expanded} onClick={() => setExpanded(!expanded)}><Icon name={expanded ? "shrink" : "expand"} size={17}/></button>
        </div>
      </div>
      <Readout data={bars.length ? readout : null} options={options} interval={interval} name={name || symbol}/>
      <div className="market-chart-stage" ref={stageRef} tabIndex={0} role="application" data-tool="cursor"
        aria-label={`${name || symbol} ${interval} chart. Arrow keys move the crosshair, plus and minus zoom, End returns to the latest candle.`}>
        <canvas ref={baseRef} className="market-chart-canvas"/>
        <canvas ref={overlayRef} className="market-chart-overlay"/>
        <button type="button" ref={plusRef} hidden className="chart-alert-add" aria-label="Set a price alert here" tabIndex={-1}
          onDoubleClick={(event) => event.stopPropagation()}
          onClick={() => {
              const at = engineRef.current?.cursor?.price;
              if (at > 0)
                  onAlert?.(Number(at.toFixed(2)));
          }}><Icon name="plus" size={14}/></button>
        {!bars.length && <div className="chart-empty-overlay">{loading ? "Loading price history…" : "No price data yet. Check that the market data service is running."}</div>}
      </div>
    </div>;
}
