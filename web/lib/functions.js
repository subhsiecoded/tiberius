export const FUNCTIONS = [
    { code: "TOP", name: "Top stories", group: "News", usage: "TOP", about: "The biggest market stories right now, grouped across publishers and ranked by how widely they are covered." },
    { code: "BRIEF", name: "Morning brief", group: "News", usage: "BRIEF", about: "One page before the open: indices, global cues, FII and DII flows, options positioning, what to watch, top stories and IPOs." },
    { code: "TRENDS", name: "News trends", group: "News", usage: "TRENDS", about: "Which Nifty 500 companies and topics are getting the most coverage, how that compares with before, and the tone of the headlines." },
    { code: "CN", name: "Company news", group: "News", usage: "CN RELIANCE", about: "Latest stories about one company from Indian business publishers." },
    { code: "COMP", name: "Compare", group: "Charts", usage: "COMP TCS INFY WIPRO 1y", about: "Rebase up to six stocks or indices to 100 and compare returns, volatility, drawdowns and correlation." },
    { code: "BT", name: "Backtest", group: "Charts", usage: "BT RELIANCE sma 20 50 5y", about: "Test a trading rule on years of daily prices, with costs, against simply buying and holding." },
    { code: "PORT", name: "Portfolio", group: "Portfolio", usage: "PORT", about: "Your holdings with P&L, weights, sectors, beta, volatility, value at risk, stress tests and risk contribution." },
    { code: "ALRT", name: "Alerts", group: "Portfolio", usage: "ALRT RELIANCE above 1500", about: "Price and move alerts that notify you while tiberius is open." },
    { code: "GP", name: "Price chart", group: "Charts", usage: "GP HDFCBANK", about: "Open the live chart for a symbol." },
    { code: "ALL", name: "All stocks live", group: "Markets", usage: "ALL", about: "Live prices for every listed Indian stock in one table. Search, sort and filter, then click a row to open its chart." },
    { code: "MOST", name: "Most active", group: "Markets", usage: "MOST", about: "Gainers, losers and most traded stocks on the market board." },
    { code: "EQS", name: "Screener", group: "Markets", usage: "EQS", about: "Screen every NSE stock by move, volume and turnover." },
    { code: "IPO", name: "IPO calendar", group: "Markets", usage: "IPO", about: "Open, upcoming and recently listed IPOs." },
    { code: "LEARN", name: "Course", group: "Learn", usage: "LEARN", about: "The full stock market course and glossary." },
    { code: "FUNC", name: "All functions", group: "Help", usage: "FUNC", about: "This list." }
];

const ALIASES = {
    TOP: "TOP", N: "TOP", NEWS: "TOP", HEADLINES: "TOP",
    BRIEF: "BRIEF", AM: "BRIEF", MORNING: "BRIEF",
    TRENDS: "TRENDS", TREND: "TRENDS", NT: "TRENDS",
    CN: "CN", COMPANYNEWS: "CN",
    COMP: "COMP", COMPARE: "COMP", VS: "COMP",
    BT: "BT", BACKTEST: "BT",
    PORT: "PORT", PORTFOLIO: "PORT", PF: "PORT",
    ALRT: "ALRT", ALERT: "ALRT", ALERTS: "ALRT",
    GP: "GP", CHART: "GP",
    ALL: "ALL", TAPE: "ALL", STOCKS: "ALL",
    MOST: "MOST", MOVERS: "MOST",
    EQS: "EQS", SCREEN: "EQS",
    IPO: "IPO", IPOS: "IPO",
    LEARN: "LEARN",
    FUNC: "FUNC", FUNCTIONS: "FUNC", MENU: "FUNC", HELP: "FUNC"
};

const INDEX_NAMES = { NIFTY: "^NSEI", NIFTY50: "^NSEI", BANKNIFTY: "^NSEBANK", SENSEX: "^BSESN", NIFTYIT: "^CNXIT", VIX: "^INDIAVIX", INDIAVIX: "^INDIAVIX" };
const RANGES = new Set(["6m", "1y", "2y", "5y", "10y"]);
export const STRATEGIES = {
    sma: { label: "Moving-average crossover", params: ["fast", "slow"], defaults: { fast: 20, slow: 50 } },
    ema: { label: "EMA crossover", params: ["fast", "slow"], defaults: { fast: 12, slow: 26 } },
    rsi: { label: "RSI mean reversion", params: ["period", "low", "high"], defaults: { period: 14, low: 30, high: 70 } },
    breakout: { label: "Channel breakout", params: ["entry", "exit"], defaults: { entry: 55, exit: 20 } },
    macd: { label: "MACD trend", params: [], defaults: {} },
    buyhold: { label: "Buy and hold", params: [], defaults: {} }
};

export function normalizeSymbol(raw) {
    const s = String(raw || "").trim().toUpperCase();
    if (!s || !/^[A-Z0-9^][A-Z0-9.^=&_-]{0,31}$/.test(s))
        return null;
    if (INDEX_NAMES[s])
        return INDEX_NAMES[s];
    if (s.startsWith("^") || s.includes(".") || s.includes("=") || /-USD$/.test(s))
        return s;
    return `${s}.NS`;
}

export function parseFunction(raw) {
    const parts = String(raw || "").trim().split(/\s+/).filter(Boolean);
    if (!parts.length)
        return null;
    const code = ALIASES[parts[0].toUpperCase()];
    return code ? { code, args: parts.slice(1) } : null;
}

export function parseCompare(args) {
    let range = "1y";
    const symbols = [];
    for (const a of args) {
        if (RANGES.has(a.toLowerCase()))
            range = a.toLowerCase();
        else {
            const s = normalizeSymbol(a.replace(/,$/, ""));
            if (!s)
                return { error: `'${a}' is not a symbol` };
            if (!symbols.includes(s))
                symbols.push(s);
        }
    }
    if (symbols.length < 2)
        return { error: "Give at least two symbols, like COMP TCS INFY" };
    if (symbols.length > 6)
        return { error: "Compare at most six symbols" };
    return { symbols, range };
}

export function parseBacktest(args) {
    if (!args.length)
        return { error: "Give a symbol, like BT RELIANCE sma 20 50" };
    const symbol = normalizeSymbol(args[0]);
    if (!symbol)
        return { error: `'${args[0]}' is not a symbol` };
    let strategy = "sma";
    let range = "5y";
    let cost = 0.1;
    const numbers = [];
    for (let i = 1; i < args.length; i += 1) {
        const a = args[i].toLowerCase();
        if (STRATEGIES[a])
            strategy = a;
        else if (RANGES.has(a) && a !== "6m")
            range = a;
        else if (a === "cost" && i + 1 < args.length) {
            cost = Number(args[i + 1]);
            i += 1;
            if (!Number.isFinite(cost) || cost < 0 || cost > 2)
                return { error: "Cost must be between 0 and 2 percent per side" };
        }
        else if (Number.isFinite(Number(a)))
            numbers.push(Number(a));
        else
            return { error: `Did not understand '${args[i]}'. Strategies: ${Object.keys(STRATEGIES).join(", ")}` };
    }
    const spec = STRATEGIES[strategy];
    const params = { ...spec.defaults };
    spec.params.forEach((name, i) => {
        if (numbers[i] !== undefined)
            params[name] = numbers[i];
    });
    if ((strategy === "sma" || strategy === "ema") && !(params.fast < params.slow))
        return { error: "The fast average must be shorter than the slow one" };
    if (strategy === "rsi" && !(params.low > 0 && params.low < params.high && params.high < 100))
        return { error: "RSI levels must satisfy 0 < low < high < 100" };
    return { symbol, strategy, params, range, cost };
}

export function backtestQuery({ strategy, params, range, cost }) {
    const q = new URLSearchParams({ strategy, range, cost: String(cost) });
    Object.entries(params || {}).forEach(([k, v]) => q.set(k, String(v)));
    return q.toString();
}

export function holdingsParam(holdings) {
    return holdings
        .filter((h) => h.symbol && Number(h.qty) > 0)
        .map((h) => `${h.symbol}:${Number(h.qty)}${Number(h.avg) > 0 ? `:${Number(h.avg)}` : ""}`)
        .join(",");
}

export function parseHoldingLine(text) {
    const bits = String(text || "").trim().split(/[\s,:]+/).filter(Boolean);
    if (bits.length < 2)
        return { error: "Write a symbol and quantity, optionally the average price: RELIANCE 10 1420" };
    const symbol = normalizeSymbol(bits[0]);
    const qty = Number(bits[1]);
    const avg = bits[2] !== undefined ? Number(bits[2]) : null;
    if (!symbol)
        return { error: `'${bits[0]}' is not a symbol` };
    if (!(qty > 0))
        return { error: "Quantity must be a positive number" };
    if (avg !== null && !(avg > 0))
        return { error: "Average price must be a positive number" };
    return { symbol, qty, avg };
}

export function parseAlert(args) {
    if (args.length < 3)
        return { error: "Write ALRT SYMBOL above|below PRICE, or ALRT SYMBOL move PERCENT" };
    const symbol = normalizeSymbol(args[0]);
    const kind = args[1].toLowerCase();
    const value = Number(String(args[2]).replace(/[%,]/g, ""));
    if (!symbol)
        return { error: `'${args[0]}' is not a symbol` };
    if (!["above", "below", "move"].includes(kind))
        return { error: "Alert type must be above, below or move" };
    if (!(value > 0))
        return { error: "The level must be a positive number" };
    return { symbol, kind, value };
}

export function evaluateAlerts(alerts, quotes, now = Date.now()) {
    const fired = [];
    const next = alerts.map((alert) => {
        if (alert.firedAt)
            return alert;
        const q = quotes[alert.symbol];
        const ltp = Number(q?.ltp);
        if (!Number.isFinite(ltp))
            return alert;
        const change = Number(q?.change_pct);
        const hit = alert.kind === "above" ? ltp >= alert.value
            : alert.kind === "below" ? ltp <= alert.value
                : Number.isFinite(change) && Math.abs(change) >= alert.value;
        if (!hit)
            return alert;
        const done = { ...alert, firedAt: now, firedPrice: ltp, firedChange: Number.isFinite(change) ? change : null };
        fired.push(done);
        return done;
    });
    return { fired, next };
}

export function describeAlert(alert, display = (s) => s) {
    const name = display(alert.symbol);
    if (alert.kind === "move")
        return `${name} moves ${alert.value}% or more in a day`;
    return `${name} ${alert.kind === "above" ? "at or above" : "at or below"} ${alert.value.toLocaleString("en-IN")}`;
}
