"""Rule-based understanding of investing questions - instant, offline, and
predictable. Extracts intent, sectors, instruments, amounts (₹, lakh, crore,
k), SIP amounts, horizon and risk appetite from plain English (and common
Hinglish shorthand like "2L", "50k pm").
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from app.services.advisor import calculators, knowledge
from app.services.advisor.universes import ALIASES, CORE, ETFS, SECTOR_KEYWORDS, SECTORS

_KNOWN_NSE = {s for sec in SECTORS.values() for s in sec["symbols"]} | set(CORE) | set(ETFS.values())
_NOT_TICKERS = {"IT", "I", "SIP", "ETF", "ETFS", "PE", "RSI", "SMA", "EMA", "NSE", "BSE", "USD", "INR", "LTCG",
                "STCG", "IPO", "FD", "FDS", "PPF", "NPS", "EPS", "AI", "STP", "OK", "US", "UK", "EV", "VS", "OR",
                "AND", "THE", "MF", "MFS", "GDP", "RBI", "SEBI", "CAGR", "ROI", "ROE", "YOY", "PM", "SWP", "ELSS",
                "NAV", "AMC", "IPOS", "Q1", "Q2", "Q3", "Q4", "FY", "TO", "IN", "ON", "IS", "MY", "ME", "A",
                # finance acronyms people type in capitals - never tickers
                "PCR", "MACD", "GMP", "STT", "CEO", "CFO", "CTO", "COO", "MD", "SGB", "SGBS", "OI", "IV", "ATM", "OTM", "ITM",
                "CE", "PE", "MCX", "FNO", "VIX", "EBITDA", "GST", "TDS", "KYC", "UPI", "EMI", "CPI", "WPI", "IIP", "PMI", "FII",
                "FIIS", "DII", "DIIS", "REIT", "REITS", "INVIT", "NFO", "OFS", "QIP", "FPO", "DRHP", "RHP", "SME", "PAT", "EBIT",
                "ROCE", "PB", "PEG", "DMA", "ATH", "YTD", "QOQ", "MOM", "HNI", "NRI", "SL", "TP", "BTST", "STBT", "MTF", "OHLC",
                "ATR", "ADX", "VWAP", "GIFT", "EV", "DCF", "FCF", "NPA", "CASA", "NIM", "AUM", "TER", "XIRR", "CAGR", "NIFTY", "SENSEX"}
from app.services.symbols import normalize_symbol

INTENTS = ("briefing", "ipo", "movers", "compare", "analyze", "calc", "plan", "pick", "learn", "help",
           "pulse", "options", "fund", "portfolio", "screen", "global", "calendar", "news", "lookup", "sectors")


@dataclass
class Query:
    text: str
    intent: str = "help"
    sectors: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)
    amount: float | None = None          # lump sum, INR
    amounts: list[float] = field(default_factory=list)  # every non-monthly money figure, in order
    monthly: float | None = None         # SIP per month, INR
    horizon_years: float | None = None   # how long the user will hold (the future)
    lookback_years: float | None = None  # how much past performance to judge by ("based on 1 year")
    scope: str | None = None             # market | largecap | midcap | smallcap | nifty50
    count: int | None = None             # how many picks were asked for
    risk: str | None = None              # low | medium | high
    today: bool = False                  # refers to today's moves / gainers
    direction: str = "gainers"           # gainers | losers (movers intent)
    term: str | None = None              # glossary term (learn intent)
    long_term: bool = False
    budget: float | None = None          # saved lump sum from the profile, for sizing picks
    corrected: list[str] = field(default_factory=list)  # typo fixes and fuzzy company matches, for the reasoning trace
    signals: list[str] = field(default_factory=list)    # why this intent was chosen, in plain words

    def to_dict(self) -> dict:
        return dict(self.__dict__)


_UNIT = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lac": 1e5, "lacs": 1e5, "lakh": 1e5, "lakhs": 1e5,
         "cr": 1e7, "crore": 1e7, "crores": 1e7, "m": 1e6, "mn": 1e6, "million": 1e6}
_AMOUNT_RE = re.compile(
    r"(?P<cur>₹|rs\.?|inr|rupees?)?\s*(?P<num>\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)\s*"
    r"(?P<unit>k|thousand|lakhs?|lacs?|l|crores?|cr|mn|million|m)?\b(?P<tail>\s*(?:rupees|rs|inr))?",
    re.IGNORECASE,
)
_MONTHLY_RE = re.compile(r"\b(per month|a month|every month|monthly|/\s?month|p\.?m\.?|sip|each month|/mo)\b",
                         re.IGNORECASE)
_GOAL_BEFORE_RE = re.compile(r"(reach|accumulate|corpus of|target of|goal of|to get|to make|to build|retire with|need|end up with|have)\s*(₹|rs\.?|inr)?\s*$",
                             re.IGNORECASE)
_DURATION_AFTER = re.compile(r"^\s*(?:years?|yrs?|y\b|months?|mos?|days?|weeks?|%|percent|x\b|times)", re.IGNORECASE)
_HORIZON_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to)?\s*(years?|yrs?|y\b|months?|mos?)", re.IGNORECASE)
_AGE_RE = re.compile(r"\b(?:i'?m|i am|aged?)\s+(\d{2})\b", re.IGNORECASE)



def _amounts(text: str) -> list[tuple[float, int, int]]:
    """(value, start, end) for every money-looking number in the text."""
    out = []
    for m in _AMOUNT_RE.finditer(text):
        raw = m.group("num").replace(",", "")
        try:
            value = float(raw)
        except ValueError:
            continue
        unit = (m.group("unit") or "").lower()
        has_marker = bool(m.group("cur") or m.group("tail"))
        if unit == "m" and not has_marker:
            continue  # "5m" is more likely minutes than million here
        if not unit and _DURATION_AFTER.match(text[m.end():]):
            continue  # "3 years", "10%", "2x"
        if unit:
            value *= _UNIT[unit]
        elif not has_marker and value < 1000:
            continue  # bare small numbers are ages, counts, horizons
        if 1900 <= value <= 2100 and not unit and not has_marker:
            continue  # a calendar year
        out.append((value, m.start(), m.end()))
    return out


# ── text clean-up ─────────────────────────────────────────────────────────
_TYPOS = {
    "stoks": "stocks", "stok": "stock", "stcks": "stocks", "stonks": "stocks", "shres": "shares", "shars": "shares",
    "shud": "should", "shld": "should", "shoud": "should", "invst": "invest", "invet": "invest", "investt": "invest",
    "reccomend": "recommend", "recomend": "recommend", "reccommend": "recommend", "sugest": "suggest", "suggst": "suggest",
    "whch": "which", "wich": "which", "wat": "what", "wht": "what", "wats": "what's", "u": "you", "ur": "your",
    "pls": "please", "plz": "please", "mkt": "market", "yr": "year", "yrs": "years", "mnths": "months", "mths": "months",
    "returnz": "returns", "gud": "good", "bst": "best", "nse's": "nse",
}
_NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
                 "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
                 "twenty": "20", "thirty": "30", "a couple of": "2", "couple of": "2"}

# Words people use in questions - never treated as misspelt company names.
_VOCAB = set("""
about above according advice after again against allocate allocation along already also always among amount
analyse analysis analyze another answer apply asset assets avoid based before behind being below best better
between beyond blend bonus bought brokerage build bullish bearish business buying capital careful cash change
chahiye cheap check choose chose close companies company compare comparison compound consider correct could
crore crores current daily decent decide define demat diversify dividend doing dollar during early earning
earnings either enough entire equity every example exchange expected explain falling first focus future gains
gainer gainers giving global going great growth guide having higher highest history holding horizon idea ideas
income index india indian inflation instead interest invest investing investment investments invested kharidna
largecap large lakhs later latest leave lena lender lending level limit listed listing listings little losers
lower lowest market markets maybe means medium might midcap minimum money month monthly months moving multiple
mutual nifty number options other overall parents passive people percent performance performed performing period
picks plan please point portfolio positive potential previous price prices profit profits property quality quick
rather ratio reach ready really reason recent recently recommend recommendation return returns right rising risky
rupees safely safest safer sector sectors securities sector select sell selling sensex share shares short should
since small smallcap someone something soon start stock stocks strategy strong stronger strongest suggest
suggestion sure target targets tell their there these thing things think those three through today tomorrow
total trading trend trends trust under upcoming value various versus wants wealth week weeks where which while
whole within without worth would years yearly young
rebalance rebalancing reliable relative release
""".split())


def _clean(raw: str) -> tuple[str, list[str]]:
    low = " " + re.sub(r"\s+", " ", raw.lower()) + " "
    fixes = []
    for wrong, right in _TYPOS.items():
        pattern = r"(?<![\w'])" + re.escape(wrong) + r"(?![\w'])"
        if re.search(pattern, low):
            low = re.sub(pattern, right, low)
            if len(wrong) > 2 and wrong not in ("yr", "yrs", "mkt", "pls", "plz"):
                fixes.append(f"read '{wrong}' as '{right}'")
    if re.search(r"\b(to|and|or|should i|will) by\b", low):
        low = re.sub(r"\b(to|and|or|should i|will) by\b", r"\1 buy", low)
        fixes.append("read 'by' as 'buy'")
    return low, fixes


# ── time periods: looking back (past performance) vs holding ahead ────────
_PERIOD_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to)?\s*(years?|yr|y\b|months?|mos?)(?![a-z])")
_LOOKBACK_BEFORE = re.compile(
    r"(last|past|previous|trailing|based on|on the basis of|basis of|performed|performance|did (best|well|great|good)|"
    r"returns? (over|in|of)|track record|history of|data of|grown|gained|rallied|rose|fell|over the|in the last|"
    r"in the past|during the|from the last)\s*(the\s+)?$")
_LOOKBACK_AFTER = re.compile(r"^\s*(of\s+)?(the\s+)?(data|returns?|performance|history|track record|price history|"
                             r"momentum|gains?|rally|charts?|of (the )?stocks|of (the )?market|of (the )?nse)")
_HOLD_BEFORE = re.compile(r"(for|hold|holding|keep|in|within|next|after|invest for|stay)\s*(the\s+)?(next\s+)?$")


def _periods(low: str) -> tuple[float | None, float | None]:
    """(horizon_years, lookback_years) from phrases like 'for 5 years' and 'based on 1 year'."""
    text = low
    for word, digit in _NUMBER_WORDS.items():
        text = re.sub(r"\b" + word + r"\b", digit, text)
    horizon = lookback = None
    for m in _PERIOD_RE.finditer(text):
        n = float(m.group(1))
        years = n / 12 if m.group(2).startswith("mo") else n
        before = text[max(0, m.start() - 32): m.start()]
        after = text[m.end(): m.end() + 30]
        if re.search(r"(i'?m|aged?|am)\s*$", before) or re.match(r"^\s*old", after):
            continue  # an age
        if not 0 < years <= 50:
            continue
        holds = bool(_HOLD_BEFORE.search(before))
        looks_back = bool(_LOOKBACK_BEFORE.search(before)) or (not holds and bool(_LOOKBACK_AFTER.match(after)))
        if not looks_back and re.search(r"\bover\s*$", before) and not re.search(r"(hold|keep|invest|stay)\w*\s+\S*\s*over\s*$", before):
            looks_back = True  # "compare A and B over 1 year"
        if looks_back:
            lookback = lookback or years
        elif not holds and lookback is None and re.search(r"(perform|returns|gain|did|momentum)", after[:25]):
            lookback = years
        else:
            horizon = horizon or years
    if lookback is None:
        m = re.search(r"\b(last|past|previous|trailing) (year|12 months|twelve months)\b|\b1y\b", text)
        if m:
            lookback = 1.0
        elif re.search(r"\b(last|past|previous) (6|six) months\b|\b(last|past) half[- ]year\b", text):
            lookback = 0.5
        elif re.search(r"\b(last|past|previous) (quarter|3 months|three months)\b", text):
            lookback = 0.25
        elif re.search(r"\b(last|past|previous) month\b", text):
            lookback = 1 / 12
        elif re.search(r"\bthis year\b|\bso far\b|\bytd\b", text) and re.search(r"momentum|perform|did|gain|rall|winners|returns|went up|up the most|rose|risen|top", text):
            lookback = 1.0
    return horizon, lookback


_SCOPES = (
    ("nifty50", r"nifty ?(50|fifty)\b"),
    ("largecap", r"large ?-?caps?\b|blue ?-?chips?\b|big companies"),
    ("midcap", r"mid ?-?caps?\b"),
    ("smallcap", r"small ?-?caps?\b|penny"),
    ("market", r"entire (indian )?(stock |share )?market|whole (indian )?(stock |share )?market|across (the )?(nse|bse|market|indian market|india)|"
               r"all (nse |indian |listed )?(stocks|shares|companies)|(indian|nse|bse|india'?s) (stock |share |equity )?market|"
               r"\b(on|in|from|of) (the )?(nse|bse)\b|\bnse stocks\b|every stock|full market|overall market"),
)

_STOCK_NOUN = re.compile(r"\b(stocks?|shares?|equit(y|ies)|scrips?|compan(y|ies)|picks?|counters?)\b")
_QUALITY = re.compile(r"\b(best|good|great|top|strong(est)?|safe(st)?|quality|winning|winners|undervalued|cheap|solid|"
                      r"promising|performing|momentum|dividend|multibaggers?|growth|blue ?chips?|better|accha|achha|"
                      r"acche|achhe|badhiya|high return)\b")
_BUY_ASK = re.compile(
    r"\b(what|which|where|kaunsa|kaunse|konsa|konse|kis|kya)\b.{0,45}\b(buy|invest|put (my )?money|purchase|lena|lene|"
    r"lu|loon|kharid\w*|pick|accumulate|go for)\b"
    r"|\b(suggest|recommend\w*|stock tips?|tips? (for|on)|ideas? (for|to)|(stock|share|investment|trade|trading) ideas?|shortlist)\b"
    r"|\bgive me .{0,20}(stocks|shares|list)\b|\blist of .{0,20}(stocks|shares)\b"
    r"|\bshould i (buy|invest|get)\b|\bworth (buying|investing)\b|\bstocks? (to|for) (buy|invest)\b"
    r"|\b(want|wanna|planning|plan|looking|thinking|keen|wish|like) to (buy|invest|purchase|own)\b"
    r"|\b(stocks?|shares?|companies) (i|we) (can|could|should) (buy|hold|own|keep|invest)\b|\bbatao\b|\bbataye?\b")
_DEFINE = re.compile(r"^\s*(what is|what's|whats|what are|what does|what do .{0,12}mean|define|explain|meaning of|"
                     r"how do(es)?|how to|difference between|diff between|tell me about|why (do|does|is|are|did)|is it better to)\b"
                     r"|\bmeaning\b|\bmeans\b|good idea|worth it|pros and cons|is it (safe|wise|risky)|\bis (crypto|gold|an? etf|sip|fd|ppf)\b")
_META = re.compile(r"^\s*(hi+|hello|hey+|yo|hola|namaste|namaskar|good (morning|evening|afternoon|night)|thanks?|thank you|"
                   r"thx|ty|ok(ay)?|cool|nice|great|bye)\b[\s!.,?a-z]{0,20}$"
                   r"|\b(who are you|what can you do|what do you do|how do you work|what are you|your features|"
                   r"how (can|do) i use (you|this|tiberius)|help me use|what is tiberius|are you (an? )?(ai|bot|human))\b")
_MARKET_ADVICE = re.compile(r"(good|right|best|bad|wrong) time to (invest|buy|enter|start|get in)|should i (invest|buy|enter) (now|today|at this level)|"
                            r"\b(crash|fall|correction|dip|selloff|sell-off)\b.{0,25}(what (to|should)|should i)|what (to|should i) do .{0,20}(crash|fall|correction|dip)|"
                            r"market (is )?(at|near) (an? )?(all[- ]time )?high|is the market (overvalued|expensive|cheap)")
_MOVERS = re.compile(r"gainers?|losers?|top movers?|\bmoving\b|\bmovers\b|falling|rising|\b(fell|rose|dropped|declined|slumped|"
                     r"gained|lost|plunged|soared|rallied)\b|biggest (rise|fall|jump|drop|gain|loss)|"
                     r"\b(up|down) (the )?most\b|crash(ing|ed)?|surg(ing|ed)|jump(ing|ed)|tank(ing|ed)|\bred\b|\bgreen\b")
_TODAY = re.compile(r"\btoday\b|right now|\bnow\b|this (session|morning|afternoon)|intraday|\blive\b|at the moment")
_BRIEFING = re.compile(r"briefing|morning (note|plan|report)|market (summary|today|update|outlook|wrap|view|mood|sentiment)|"
                       r"how('s| is| was) (the )?market|what happened in (the )?market|daily plan|market overview|state of the market|"
                       r"\boutlook\b|how are markets|how did (the )?markets? (do|close|end|perform|go)|markets? clos(e|ed|ing)|closing bell")
_PLAN_WORDS = re.compile(r"\b(build wealth|wealth creation|grow my (money|savings|wealth)|financial plan\w*|invest my (salary|savings|money)|"
                         r"allocate|allocation|plan|portfolio|sip|retire\w*|corpus|split|diversif\w*|what (should|do) i do with|"
                         r"how (should|do|can) i invest|how to invest|how do i build|where (should|can|do) i invest|park|emergency fund|bonus|savings)")
_OPTIONS = re.compile(r"option ?chain|\bpcr\b|put[- ]call|max ?pain|open interest|\boi\b|options? (strateg\w*|trading|data|positioning)|"
                      r"straddle|strangle|iron condor|(bull|bear) (call|put) spread|covered call|protective put|"
                      r"\b(buy|sell|short|write|writing) (\w+ ){0,2}(calls?|puts?|ce|pe)\b|\b(calls?|puts?) options?\b|"
                      r"\b(weekly|monthly) expiry|expiry (day|week)|\bgreeks?\b|implied volatility|\bf&o (data|positioning)")
_FUND_WORD = re.compile(r"mutual funds?|\bmfs?\b|\bfunds?\b|\bnav\b|\belss\b|flexi ?cap|index funds?|tax saver")
_FUND_HOUSE = re.compile(r"\b(parag parikh|ppfas|hdfc|icici pru\w*|sbi|axis|kotak|nippon|mirae|quant|uti|dsp|tata|motilal|aditya birla|"
                         r"bandhan|canara robeco|franklin|edelweiss|invesco|pgim|hsbc|sundaram|whiteoak|navi|groww|zerodha|bajaj finserv|helios|jm|"
                         r"mahindra manulife|quantum)\b")
_FUND_ASK = re.compile(r"\b(best|top|good|which|recommend|suggest|compare|vs\.?|versus|better|returns?|performance|performed|nav of|"
                       r"current nav|rank|ranking|for (sip|tax|long term)|invest in)\b")
_PULSE = re.compile(r"\bwhy (is|are|did|has|have|was|were)\b.{0,40}\b(down|up|fall\w*|fell|ris(e|ing)|rose|rall\w*|crash\w*|drop\w*|red|green|tank\w*|surg\w*|"
                    r"jump\w*|slump\w*|plung\w*|gain\w*|lose|losing|lost|bleed\w*|volatile|weak|strong)\b|"
                    r"what('s| is) (moving|driving|happening (in|to|with)) (the )?(market|nifty|sensex|stocks)|"
                    r"\b(market|nifty|sensex)\b.{0,20}\bwhy\b|\b(kyu|kyun|kyon)\b.{0,30}\b(gir|gira|giri|gir raha|chadh|badh|upar|neeche|down|up)|"
                    r"\b(gir|gira|chadh)\w* .{0,20}\b(kyu|kyun|kyon)\b|reason (for|behind) (today'?s|the) (fall|rally|move|crash|rise)")
_SCREEN = re.compile(r"52[- ]?w(ee)?k (high|low)s?|(new|fresh|all[- ]time) (highs?|lows?)|near (their |its |the )?(52[- ]?w(ee)?k )?(highs?|lows?)|"
                     r"breakout stocks|stocks (breaking out|at (their )?(highs?|lows?))")
_CALENDAR = re.compile(r"\b(is|will) (the )?(stock |share )?(market|nse|bse|exchange) (be )?(open|closed|shut)|market (timings?|hours)|"
                       r"trading (hours|timings?|holidays?)|(stock|share|market|nse|bse) holidays?|\bholiday list\b|"
                       r"when does (the )?market (open|close)|market (opening|closing|open|close) times?\b")
_NEWS = re.compile(r"\bnews\b|what('s| is) happening (with|to|at|in)|what('s| is) going on (with|at|in)|latest (on|about|with)|"
                   r"\bupdates? (on|about)|\bheadlines?\b")
_PORTFOLIO = re.compile(r"(review|check|analy[sz]e|rate|assess|audit|evaluate|look at) (my|our) (portfolio|holdings|stocks)|"
                        r"my (portfolio|holdings) (is|are|has|contains|:|-)|^\s*(portfolio|holdings)\s*:|\bi (hold|own|have)\b.{0,30}\d")
_CALC_EXTRA = re.compile(r"returns?\s*\??\s*$|what will i (get|have|make)|what do i get|how much (will|would|do|can)|\bbecome\b|grow(s)? to")


def _fuzzy_companies(low: str) -> list[tuple[int, str, str]]:
    """Misspelt single-word company names ('relaince', 'infosis') -> (offset, symbol, fix)."""
    keys = [k for k in ALIASES if " " not in k and len(k) >= 4 and k.isalpha()]
    out = []
    for m in re.finditer(r"[a-z]{5,}", low):
        token = m.group(0)
        if token in _VOCAB or token in ALIASES or token in _TYPOS.values():
            continue
        close = difflib.get_close_matches(token, [k for k in keys if k[0] == token[0]], n=1, cutoff=0.8)
        if close:
            out.append((m.start(), ALIASES[close[0]], f"read '{token}' as '{close[0].title()}'"))
    return out


def parse(text: str) -> Query:
    raw = (text or "").strip()
    q = Query(text=raw)
    low, q.corrected = _clean(raw)

    # ── money ──────────────────────────────────────────────────────────
    for value, start, end in _amounts(raw):
        window = raw[max(0, start - 25): end + 30]
        before = raw[max(0, start - 22): start]
        if re.search(r"\b(earn|earning|earns|salary|income|in-?hand|take home|ctc|paid|make|making)\s*(of|is|around|about)?\s*(₹|rs\.?|inr)?\s*$", before, re.IGNORECASE):
            continue  # income, not money to invest
        if _GOAL_BEFORE_RE.search(before):
            q.amount = q.amount or value  # a target ("reach 1 crore"), never the SIP itself
            q.amounts.append(value)
        elif _MONTHLY_RE.search(window):
            q.monthly = q.monthly or value
        else:
            q.amount = q.amount or value
            q.amounts.append(value)

    # ── time: holding period ahead vs performance window behind ────────
    q.horizon_years, q.lookback_years = _periods(low)
    if q.horizon_years is None:
        if re.search(r"long(er)?[- ]?(run|term|haul)|for years|decade|wealth creation|forever|lifetime|buy and hold", low):
            q.horizon_years, q.long_term = 7.0, True
        elif re.search(r"retire", low):
            age = _AGE_RE.search(raw)
            q.horizon_years = float(max(5, 60 - int(age.group(1)))) if age else 15.0
            q.long_term = True
        elif re.search(r"medium[- ]?term", low):
            q.horizon_years = 3.0
        elif re.search(r"short[- ]?term|quick (gains|money|profit)|next few (days|weeks)|swing|intraday", low):
            q.horizon_years = 0.5
    if q.horizon_years and q.horizon_years >= 5:
        q.long_term = True

    # ── risk ───────────────────────────────────────────────────────────
    if re.search(r"\b(low|minimal|less|little|no) risk|conservative|\bsafe(st|ly|r)?\b|capital protection|risk[- ]averse|my parents|retired", low):
        q.risk = "low"
    elif re.search(r"\b(high|very high|more) risk|aggressive|risky|high return|multibagger|penny", low):
        q.risk = "high"
    elif re.search(r"\b(moderate|medium|balanced|average) (risk|appetite)?|moderately", low):
        q.risk = "medium"

    # ── scope and how many ─────────────────────────────────────────────
    stock_noun = bool(_STOCK_NOUN.search(low) or re.search(r"\b(large|mid|small) ?-?caps\b|\bmidcaps\b|\bsmallcaps\b|\blargecaps\b|blue ?chips", low))
    for name, pattern in _SCOPES:
        if re.search(pattern, low) and (name != "nifty50" or stock_noun or re.search(r"\b(in|of|from) nifty", low)):
            q.scope = name
            break
    m = re.search(r"\btop (\d{1,2})\b|\b(\d{1,2}) (best |good |top |strong |safe |quality )?(stocks|shares|picks|names|companies)\b|"
                  r"\bgive me (\d{1,2})\b", low)
    if m:
        n = int(next(g for g in m.groups() if g and g.isdigit()))
        if 1 <= n <= 25:
            q.count = n

    # ── sectors ────────────────────────────────────────────────────────
    if re.search(r"\bIT\b", raw):  # upper-case IT is the sector; lower-case "it" is a pronoun
        q.sectors.append("it")
    for sector, keywords in SECTOR_KEYWORDS.items():
        if sector not in q.sectors and any(re.search(r"\b" + re.escape(k), low) for k in keywords):
            q.sectors.append(sector)

    # ── instruments (kept in the order the user wrote them) ────────────
    found: list[tuple[int, str]] = []
    masked = raw  # raw text with matched company names blanked out
    scan = low
    if q.scope == "nifty50":  # "nifty 50 stocks" is a universe, not the index itself
        scan = re.sub(r"nifty ?(50|fifty)", lambda m: " " * len(m.group(0)), scan)
    for alias in sorted(ALIASES, key=len, reverse=True):
        pattern = r"(?<![\w&])" + re.escape(alias) + r"(?![\w&])"
        match = re.search(pattern, scan)
        if match:
            found.append((match.start(), ALIASES[alias]))
            scan = re.sub(pattern, lambda m: " " * len(m.group(0)), scan)  # "hdfc bank" ≠ sector "bank"
            masked = re.sub(pattern, lambda m: " " * len(m.group(0)), masked, flags=re.IGNORECASE)
    for match in re.finditer(r"\^?[A-Za-z0-9][A-Za-z0-9.\-=]*\.(?:NS|BO|ns|bo)\b|\^[A-Za-z]{3,}|\b[A-Z]{2,12}-USD\b", raw):
        symbol = normalize_symbol(match.group(0))
        if symbol:
            found.append((match.start() + 1, symbol))
    for match in re.finditer(r"(?<![\w.^-])[A-Z][A-Z0-9]{1,11}(?![\w.-])", masked):  # typed-in-caps tickers: AAPL, INFY
        token = match.group(0)
        if token in _NOT_TICKERS:
            continue
        symbol = ALIASES.get(token.lower()) or (f"{token}.NS" if f"{token}.NS" in _KNOWN_NSE else normalize_symbol(token))
        if symbol:
            found.append((match.start() + 1, symbol))
    if not found:
        for offset, symbol, fix in _fuzzy_companies(scan):
            found.append((offset, symbol))
            q.corrected.append(fix)
    for _, symbol in sorted(found):
        if symbol not in q.symbols:
            q.symbols.append(symbol)

    # Sector words like "bank" that came only from a company name are dropped.
    if q.sectors and q.symbols and "bank" in q.sectors and not re.search(r"\bbank(s|ing)?\b", scan):
        q.sectors.remove("bank")
    companies = [s for s in q.symbols if not s.startswith("^")]

    # ── today / movers ─────────────────────────────────────────────────
    q.today = bool(_TODAY.search(low) or re.search(r"gainer|loser|top mover", low))
    if re.search(r"loser|fall|fell|drop|crash|decline|slump|plung|lost|red today|down (the )?most|tank", low) and not re.search(r"gainer", low):
        q.direction = "losers"

    # ── knowledge questions ────────────────────────────────────────────
    topic = knowledge.match(raw)
    defining = bool(_DEFINE.search(low)) or bool(re.search(r"\bvs\.?\b|versus", low) and topic and not companies)
    q.term = topic[0] if topic and defining else None

    # ── intent: decided from the strongest signal, most specific first ─
    buy_ask = bool(_BUY_ASK.search(low))
    quality = bool(_QUALITY.search(low))
    wants_picks = buy_ask or (quality and stock_noun) or (stock_noun and bool(q.lookback_years or q.scope or q.count or q.sectors)) \
        or (stock_noun and bool(re.search(r"\b(hold|own|keep|accumulate)\b", low)) and bool(q.horizon_years))
    plan_words = bool(_PLAN_WORDS.search(low))
    asks_ipo_list = re.search(r"\bipos?\b|public issues?|upcoming (issues?|listings?)|new listings?|\bsme issues?|\bgmp\b|listings? coming", low)
    money = bool(q.amount or q.monthly)

    def decide(intent: str, why: str) -> Query:
        q.intent = intent
        q.signals.append(why)
        return q

    if _META.search(low) and not companies and not stock_noun and not money:
        return decide("help", "a greeting or a question about Tiberius itself")
    fund_category = re.search(r"large ?cap|blue ?chip|flexi ?cap|mid ?cap|small ?cap|multi ?cap|elss|tax saver|value|focused|contra|hybrid|"
                              r"balanced advantage|liquid|gilt|index", low)
    fund_ask = bool((_FUND_WORD.search(low) and (_FUND_HOUSE.search(low) or _FUND_ASK.search(low)))
                    or (_FUND_HOUSE.search(low) and fund_category and not _STOCK_NOUN.search(low)
                        and not re.search(r"\b(bank|finance|life|securities|ltd|limited|motors|steel|power)\b", low)))
    explaining = bool(re.match(r"\s*(what is|what's|whats|what are|what does|explain|define|meaning of|how does|how do|difference between)\b", low))
    n_numbers = len(re.findall(r"(?<![\w.])\d{1,7}(?![\w.%])", low))
    if _PORTFOLIO.search(low) and len(companies) >= 1 and n_numbers >= 1 and (len(companies) >= 2 or re.search(r"portfolio|holdings", low)):
        return decide("portfolio", f"lists {len(companies)} holdings to review")
    about_underlying = bool(q.symbols or re.search(r"\b(of|for|on|in) (the )?(nifty|bank ?nifty|fin ?nifty|sensex|today|this (week|expiry))\b", low))
    if _OPTIONS.search(low) and (not explaining or about_underlying) and not re.search(r"\bwhat (is|are) (an? )?(option|call|put|greek)s?\b(?! of| for)", low):
        return decide("options", "asks about options positioning or an options trade")
    if fund_ask and (not explaining or _FUND_HOUSE.search(low)) and not (q.term and defining and not _FUND_HOUSE.search(low)) and not re.search(r"\bvs\.? (active|passive|index|direct|regular|etf|stocks?|fd|ppf)\b|"
                                                       r"\b(active|passive|index|direct|regular) (funds? )?vs\b", low):
        return decide("fund", "asks about specific mutual funds or the best funds in a category")
    if _CALENDAR.search(low) and not explaining:
        return decide("calendar", "asks when the market is open")
    if _PULSE.search(low) and not companies:
        return decide("pulse", "asks why the market (or a sector) is moving")
    if re.search(r"\brebalanc\w*", low) and not companies and not money:
        q.term = "rebalancing"
        return decide("learn", "asks how to rebalance")
    if re.search(r"\bmy (portfolio|investments?|holdings|stocks|mutual funds?)\b.{0,25}\b(down|lost|losing|falling|fallen|in (the )?(red|loss)|negative|crash\w*)", low) and not companies:
        q.term = "portfolio in loss"
        return decide("learn", "their portfolio is down and they're asking what to do")
    if re.search(r"\b(which|what|best|strongest|top|good) sectors?\b|\bsectors? (to|for) (invest|buy)|sector (outlook|rotation|ranking)|"
                 r"\bsectors? (are|is) (doing|performing|leading)", low) and not companies and not q.sectors:
        return decide("sectors", "asks which sectors look strongest")
    if _SCREEN.search(low) and not companies:
        return decide("screen", "asks for stocks at 52-week highs or lows")
    if _NEWS.search(low) and (not explaining or re.search(r"happening|going on|\bnews\b|latest", low)) and len(companies) <= 1:
        return decide("news", "asks for the latest news")
    if asks_ipo_list and not re.search(r"\b(what is|what's|what are|explain|meaning|how does|how do)\b.{0,15}\bipos?\b", low):
        return decide("ipo", "asks about IPOs / new listings")
    why = bool(re.match(r"\s*why\b", low))
    if q.term and defining and (not wants_picks or (why and not buy_ask)) and not money and not companies:
        return decide("learn", f"asks what '{q.term}' means, not what to buy")
    if money and q.horizon_years and (calculators.wants_calculation(raw) or _CALC_EXTRA.search(low)):
        return decide("calc", "a money amount, a time period and a 'how much will it become' question")
    if _MARKET_ADVICE.search(low) and not companies and not q.sectors:
        return decide("briefing", "asks whether now is a good time to be in the market")
    if _MOVERS.search(low) and (q.today or re.search(r"gainer|loser|mover", low)) and not companies \
            and not q.long_term and not q.lookback_years:
        return decide("movers", "asks about today's moves")
    if _BRIEFING.search(low) and not companies and not q.sectors and not wants_picks:
        return decide("briefing", "asks how the market is doing overall")
    from app.services.advisor import desk as _desk  # local: desk imports this module
    if re.search(r"\bhow much (gold|silver|crypto|bitcoin|equity|debt|cash|international)\b", low) and topic:
        q.term = topic[0]
        return decide("learn", f"asks how much to allocate - closest topic: {q.term}")
    if re.search(r"\bgold\b.{0,30}\bsilver\b|\bsilver\b.{0,30}\bgold\b", low) and not [c for c in companies if not c.startswith(("GOLDBEES", "SILVERBEES"))]:
        return decide("global", "weighs gold against silver")
    pricey = re.search(r"\bto (rupee|inr|dollar|usd)\b|convert|conversion|price|rate|today|right now|\bnow\b|level|quote|trading at|how (is|are|was)|doing|outlook|forecast|chart|"
                       r"heading|this week|movement|moving", low)
    multi = len(q.symbols) >= 2 and re.search(r"\bor\b|\bvs\.?\b|versus|compare|better|between", low)
    if _desk.global_sets_for(raw) and (pricey or not topic) and not multi and not [c for c in companies if c.endswith((".NS", ".BO")) and not c.startswith(("GOLDBEES", "SILVERBEES"))] \
            and not (q.term and defining):
        return decide("global", "asks about global markets, commodities, currencies or crypto")
    if len(companies) >= 2 or (len(q.symbols) >= 2 and re.search(r"\bor\b|\bvs\.?\b|versus|compare|better|between", low)):
        return decide("compare", f"names {len(q.symbols)} instruments to weigh against each other")
    if len(companies) == 1:
        return decide("analyze", "names one company")
    if wants_picks and stock_noun and not (plan_words and money):
        return decide("pick", "asks which stocks to buy")
    if money or plan_words:
        return decide("plan", "has an amount or asks how to invest/allocate money")
    if wants_picks or q.sectors or (stock_noun and q.symbols):
        return decide("pick", "asks for investment ideas")
    if q.symbols:
        return decide("analyze", "names an index or instrument")
    if q.term:
        return decide("learn", f"closest topic: {q.term}")
    if topic and len(low.split()) <= 6:
        q.term = topic[0]
        return decide("learn", f"closest topic: {q.term}")
    return decide("help", "no clear investing request")


def merge_profile(q: Query, profile: dict | None) -> Query:
    """Fill gaps from the user's saved profile; explicit words in the question win."""
    if not profile:
        return q
    def num(key: str) -> float | None:
        try:
            value = float(profile.get(key))
            return value if value > 0 else None
        except (TypeError, ValueError):
            return None
    q.budget = num("lump_sum")
    if q.risk is None and profile.get("risk") in ("low", "medium", "high"):
        q.risk = profile["risk"]
    if q.horizon_years is None:
        q.horizon_years = num("horizon_years")
        if q.horizon_years and q.horizon_years >= 5:
            q.long_term = True
    if q.intent == "plan" and q.amount is None and q.monthly is None:
        q.amount, q.monthly = num("lump_sum"), num("monthly")
    return q
