const ALIASES = {
    "^NSEI": "NIFTY 50",
    "^NSEBANK": "BANK NIFTY",
    "^BSESN": "SENSEX",
    "^CNXIT": "NIFTY IT",
    "^CNXAUTO": "NIFTY AUTO",
    "^CNXPHARMA": "NIFTY PHARMA",
    "^CNXFMCG": "NIFTY FMCG",
    "^CNXMETAL": "NIFTY METAL",
    "^CNXREALTY": "NIFTY REALTY",
    "^CNXENERGY": "NIFTY ENERGY",
    "^CNXPSUBANK": "NIFTY PSU BANK",
    "^CNXFIN": "NIFTY FIN SERVICES",
    "^NSMIDCP": "NIFTY NEXT 50",
    "^INDIAVIX": "INDIA VIX",
    "NIFTY_FIN_SERVICE.NS": "NIFTY FIN SERVICES",
    "^GSPC": "S&P 500",
    "^IXIC": "NASDAQ",
    "^DJI": "DOW JONES",
    "^N225": "NIKKEI 225",
    "^HSI": "HANG SENG",
    "^FTSE": "FTSE 100",
    "GC=F": "GOLD",
    "SI=F": "SILVER",
    "CL=F": "CRUDE OIL",
    "BZ=F": "BRENT",
    "INR=X": "USD/INR",
    "USDINR=X": "USD/INR",
};

export function displaySymbol(symbol) {
    const raw = String(symbol || "").trim();
    if (!raw) return "";
    const upper = raw.toUpperCase();
    if (ALIASES[upper]) return ALIASES[upper];
    if (/\.(NS|BO)$/.test(upper)) return upper.slice(0, -3);
    if (/^[A-Z]+-USD$/.test(upper)) return upper.replace("-USD", "");
    if (upper.startsWith("^")) return upper.slice(1);
    return upper;
}

export function exchangeOf(symbol) {
    const upper = String(symbol || "").toUpperCase();
    if (upper.endsWith(".BO") || upper === "^BSESN") return "BSE";
    if (upper.endsWith(".NS") || upper.startsWith("^NSE") || upper.startsWith("^CNX") || upper === "^NSEI" || upper === "^INDIAVIX") return "NSE";
    if (upper.endsWith("-USD")) return "Crypto";
    if (upper.endsWith("=F")) return "Commodity";
    if (upper.endsWith("=X")) return "Currency";
    return "";
}
