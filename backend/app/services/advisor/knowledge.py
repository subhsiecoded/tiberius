from __future__ import annotations

import re

TOPICS: dict[str, dict] = {
    "stock market": {
        "keys": ["stock market", "share market", "how does the market work", "what are stocks", "what is a share", "what is a stock", "what is stock", "what are shares", "equity market"],
        "text": "A **stock** (share) is a small piece of ownership in a company. Companies list on an exchange - in India the **NSE** and **BSE** - so investors can buy and sell those pieces. Prices move with supply and demand, which in the long run tracks the company's earnings and in the short run tracks news, sentiment and money flows. Owning a share entitles you to a slice of profits (dividends) and of the company's growth in value.",
    },
    "start investing": {
        "keys": ["start investing", "how to invest", "beginner", "first time", "new to investing", "where do i start", "how do i begin", "demat", "trading account", "broker"],
        "text": "**Getting started in India:** (1) build an emergency fund of ~6 months' expenses and get health and term insurance; (2) open a **demat + trading account** with a SEBI-registered broker (KYC needs PAN, Aadhaar and a bank account); (3) start with a **Nifty 50 index fund or ETF via a monthly SIP** - cheap, diversified, no stock-picking needed; (4) add debt and a little gold for stability; (5) only then add individual stocks as a small, capped satellite. Ask me *\"build me a plan for ₹5,000 a month\"* for a concrete version.",
    },
    "nse bse": {
        "keys": ["nse vs bse", "nse and bse", "difference between nse", "what is nse", "what is bse", "stock exchange"],
        "text": "**NSE** (National Stock Exchange) and **BSE** (Bombay Stock Exchange) are India's two main exchanges. Most large companies list on both; NSE handles most equity and derivatives volume, BSE is Asia's oldest exchange. Prices are nearly identical across them - for investors the choice rarely matters. Their benchmark indices are the **Nifty 50** (NSE) and the **Sensex** (BSE).",
    },
    "index": {
        "keys": ["nifty", "sensex", "what is an index", "benchmark index", "nifty 50", "bank nifty"],
        "text": "An **index** tracks a basket of stocks to show how a market or sector is doing. The **Nifty 50** covers the 50 largest, most liquid NSE companies; the **Sensex** the 30 largest on BSE; **Nifty Bank**, **Nifty IT** etc. track sectors. They are weighted by free-float market cap, so giants like Reliance and HDFC Bank move them most. Buying an index fund or ETF is the simplest way to own the whole market.",
    },
    "bull bear": {
        "keys": ["bull market", "bear market", "bullish", "bearish", "correction", "market crash", "crash"],
        "text": "A **bull market** is a sustained rise (often defined as 20%+ from a low); a **bear market** a sustained fall of 20%+. A **correction** is a 10-20% drop. Indian markets have had all of these repeatedly; long-term investors who kept SIPs running through falls have historically been rewarded, while those who sold in panic locked in losses. Nobody times these turns reliably.",
    },
    "ipo": {
        "keys": ["ipo", "initial public offering", "listing gains", "grey market", "gmp"],
        "text": "An **IPO** is when a company first sells shares to the public. You apply through your broker/UPI; if oversubscribed, allotment is by lottery for retail. Listing-day pops get the headlines, but many IPOs trade below their issue price a year later. Read the offer document (business, use of proceeds, valuation vs listed peers) and don't rely on 'grey market premium' chatter.",
    },
    "sip": {
        "keys": ["sip", "systematic investment"],
        "text": "**SIP (Systematic Investment Plan)** - investing a fixed amount every month into a fund or ETF. You buy more units when prices are low and fewer when high (rupee-cost averaging), and it builds discipline. Best for long horizons (5+ years); step it up ~10% a year as income grows. Ask *\"SIP of 10k for 20 years at 12%\"* to see the maths.",
    },
    "lump sum": {
        "keys": ["lump sum", "lumpsum", "one time investment", "all at once"],
        "text": "**Lump sum vs SIP** - investing everything at once wins on average in rising markets, but staggering over 3-6 months sharply reduces the regret (and risk) of buying at a peak. For most people with a large sum, park it in a liquid fund and move it into equity in tranches (an STP).",
    },
    "stp swp": {
        "keys": ["stp", "systematic transfer", "swp", "systematic withdrawal"],
        "text": "**STP (Systematic Transfer Plan)** moves money from a liquid/debt fund into an equity fund in fixed instalments - the cleanest way to stagger a lump sum. **SWP (Systematic Withdrawal Plan)** is the reverse: withdrawing a fixed amount monthly from a fund, often used for retirement income.",
    },
    "mutual fund": {
        "keys": ["mutual fund", "mutual funds", "amc", "large cap fund", "flexi cap", "small cap fund", "hybrid fund", "types of funds"],
        "text": "A **mutual fund** pools money from many investors and is run by an AMC under SEBI rules. Main families: **equity** (large/mid/small/flexi-cap, sectoral), **debt** (liquid, short-duration, gilt), **hybrid** (mix), **index funds** and **ETFs**. Choose **direct plans** (lower fees), check the expense ratio and the fund's consistency versus its benchmark, and prefer index funds for core equity.",
    },
    "index fund": {
        "keys": ["index fund", "passive fund", "passive investing"],
        "text": "An **index fund** simply copies an index such as the Nifty 50. Very low fees, no fund-manager risk, and over long periods most actively managed large-cap funds have struggled to beat their index after costs. Ideal for the core of a long-term portfolio.",
    },
    "etf": {
        "keys": ["etf", "exchange traded fund", "niftybees", "goldbees"],
        "text": "**ETF (Exchange-Traded Fund)** - a fund holding a basket (e.g. all Nifty 50 companies) that trades on the exchange like a share, at live prices. Low cost and instantly diversified; needs a demat account. tiberius uses NIFTYBEES (Nifty 50), JUNIORBEES (Next 50), GOLDBEES (gold), LIQUIDBEES (cash-like) and sector ETFs as building blocks. Check liquidity (volume) and tracking error.",
    },
    "elss": {
        "keys": ["elss", "tax saving fund", "tax saver", "80c"],
        "text": "**ELSS** (Equity Linked Savings Scheme) is an equity mutual fund with a **3-year lock-in** that qualifies for a tax deduction under the old tax regime. It has the shortest lock-in among tax-saving options but full equity risk. If you use the new tax regime, the deduction doesn't apply - check which regime suits you.",
    },
    "expense ratio": {
        "keys": ["expense ratio", "ter", "fund fees", "direct plan", "regular plan", "direct vs regular"],
        "text": "The **expense ratio** is the annual fee a fund deducts from your money. **Direct plans** skip distributor commission and are cheaper than **regular plans** of the same fund; over 15-20 years a 1% difference compounds into a large gap. For index funds, look for the lowest expense ratio with small tracking error.",
    },
    "nav": {
        "keys": ["nav", "net asset value"],
        "text": "**NAV (Net Asset Value)** is a mutual fund's per-unit price, calculated once a day. A 'low NAV' fund is not cheaper - what matters is how the underlying holdings perform, not the unit price.",
    },
    "ppf nps fd": {
        "keys": ["ppf", "nps", "fixed deposit", "fd", "fd vs", "debt fund", "bonds", "government bonds", "rbi bonds"],
        "text": "**Safe-side options:** **PPF** - government-backed, 15-year lock-in, tax-free returns; good long-term debt. **NPS** - retirement account mixing equity and debt with extra tax benefits but restricted withdrawals. **Bank FDs** - simple and safe (deposit insurance covers a limited amount per bank), interest taxed at your slab. **Debt funds** - more flexible and diversified than FDs, with some interest-rate and credit risk. Use them for stability and goals under ~3 years.",
    },
    "gold": {
        "keys": ["gold", "sovereign gold bond", "sgb", "gold etf", "silver"],
        "text": "**Gold** tends to hold value when equities, the rupee or confidence fall, so 5-15% of a portfolio is a common diversifier - not a growth engine. The cleanest routes are **gold ETFs** (e.g. GOLDBEES) or gold mutual funds; avoid jewellery as an investment (making charges). Silver is far more volatile.",
    },
    "reit": {
        "keys": ["reit", "invit", "real estate investment trust"],
        "text": "**REITs** own rent-yielding commercial property and **InvITs** own infrastructure (roads, power lines); both trade on exchanges and pay out most of their cash flow. They offer income and diversification, with sensitivity to interest rates and occupancy.",
    },
    "crypto": {
        "keys": ["crypto", "bitcoin", "ethereum", "cryptocurrency"],
        "text": "**Crypto** is extremely volatile (falls of 50-80% have happened repeatedly), has no earnings or cash flows to anchor value, and in India carries heavy taxation and evolving regulation. If you hold any, keep it a small slice you could lose entirely - never emergency or goal money.",
    },
    "fno": {
        "keys": ["f&o", "fno", "futures and options", "derivatives", "options trading", "option trading", "call option", "put option", "futures"],
        "text": "**F&O (futures & options)** are leveraged contracts on stocks and indices. A **future** obliges you to buy/sell at a set price on expiry; an **option** gives the right (call = buy, put = sell) for a premium. Leverage magnifies losses as much as gains, and SEBI's own studies have found that around 9 in 10 individual F&O traders lose money. Treat derivatives as a hedging tool for experienced investors, not a way to grow wealth.",
    },
    "intraday": {
        "keys": ["intraday", "day trading", "margin trading", "mtf", "short selling", "short sell"],
        "text": "**Intraday trading** means buying and selling within the same day, often on margin; **short selling** profits from falls but has theoretically unlimited loss. Costs, slippage and leverage make consistent profits rare. Long-term investing in diversified funds and quality companies is far more reliable for building wealth.",
    },
    "circuit": {
        "keys": ["circuit", "upper circuit", "lower circuit", "circuit breaker", "price band"],
        "text": "**Circuits** are price limits. Individual stocks have bands (2%, 5%, 10%, 20%) after which trading freezes in that direction for the day; illiquid small caps hitting repeated upper circuits are often a red flag, not a buy signal. Index-wide circuit breakers halt the whole market at 10%, 15% and 20% moves.",
    },
    "pe": {
        "keys": ["p/e", "pe ratio", "price to earnings", "price-to-earnings", "valuation", "overvalued", "undervalued", "expensive stock"],
        "text": "**P/E (price-to-earnings)** = share price ÷ earnings per share: what investors pay for ₹1 of yearly profit. Compare it with the company's own history, its peers and its growth (a fast grower deserves a higher P/E). A low P/E can mean value - or a business in decline. **P/B** (price-to-book) matters most for banks and financials.",
    },
    "eps roe": {
        "keys": ["eps", "earnings per share", "roe", "return on equity", "roce", "debt to equity", "debt-to-equity", "fundamentals", "balance sheet"],
        "text": "**Key fundamentals:** **EPS** (profit per share) - look for steady growth; **ROE / ROCE** - how efficiently the company earns on capital (consistently above ~15% is strong); **debt-to-equity** - leverage (lower is safer outside banks); **operating cash flow** - profits should turn into cash. tiberius's built-in engine works from prices; ask in research mode for company financials.",
    },
    "dividend": {
        "keys": ["dividend", "dividend yield", "payout"],
        "text": "A **dividend** is a share of profit paid to shareholders; **dividend yield** = annual dividend ÷ share price. Steady payers (PSUs, FMCG, utilities) tend to be mature businesses. Dividends are taxed at your income-tax slab in India, so for wealth building, total return matters more than yield.",
    },
    "market cap": {
        "keys": ["market cap", "large cap", "mid cap", "small cap", "midcap", "smallcap", "largecap", "penny stock"],
        "text": "**Market capitalisation** = share price × shares outstanding. SEBI classes the top 100 companies as **large caps**, the next 150 as **mid caps** and the rest as **small caps**. Small and mid caps can grow faster but fall much harder (40-60% drawdowns happen) - keep them a measured slice. **Penny stocks** are illiquid and prone to manipulation; avoid them.",
    },
    "fundamental technical": {
        "keys": ["fundamental analysis", "technical analysis", "fundamental vs technical", "chart analysis"],
        "text": "**Fundamental analysis** values the business (earnings, growth, balance sheet, management, valuation) - it drives long-run returns. **Technical analysis** studies price and volume patterns (trends, moving averages, RSI, support/resistance) - useful for timing and risk control, weaker as a predictor on its own. tiberius combines long-run price behaviour with a learning model and shows its own track record.",
    },
    "support resistance": {
        "keys": ["support", "resistance", "breakout", "breakdown", "trendline"],
        "text": "**Support** is a price zone where buying has repeatedly stopped falls; **resistance** where selling has capped rises. A **breakout** above resistance on strong volume often signals a new trend; a breakdown below support the opposite. These are probabilities, not guarantees - always size positions so a failed signal can't hurt much.",
    },
    "moving average": {
        "keys": ["moving average", "sma", "ema", "200 dma", "50 dma", "golden cross", "death cross", "macd"],
        "text": "A **moving average** smooths price over N days (SMA = simple, EMA = weights recent days more). Price above a rising 50- or 200-day average signals an uptrend. A **golden cross** (50-day crossing above 200-day) is a classic bullish signal, a **death cross** the reverse. **MACD** is the gap between the 12- and 26-day EMAs, used to spot momentum shifts.",
    },
    "rsi": {
        "keys": ["rsi", "relative strength index", "overbought", "oversold"],
        "text": "**RSI (Relative Strength Index)** is a 0-100 momentum gauge over 14 periods. Above 70 is called overbought and below 30 oversold, but strong trends can stay extreme for weeks - use it to avoid chasing or to time staggered buys, not as a standalone signal.",
    },
    "volume candles": {
        "keys": ["volume", "candlestick", "candle", "doji", "hammer", "ohlc"],
        "text": "**Volume** is how many shares traded - big moves on high volume carry more conviction. **Candlesticks** show each period's open, high, low and close (OHLC); patterns like doji or hammer hint at indecision or reversal but are unreliable in isolation. tiberius's chart shows OHLC candles with volume and moving averages.",
    },
    "volatility beta": {
        "keys": ["volatility", "beta", "standard deviation", "risk measure", "how risky"],
        "text": "**Volatility** measures how much a price swings, shown annualised in % - a stock at 35% volatility can easily move ±35% in a year. **Beta** compares a stock's moves with the market: beta 1.3 means ~30% bigger swings than the index. Higher volatility should mean smaller position sizes.",
    },
    "drawdown": {
        "keys": ["drawdown", "max drawdown", "worst fall", "peak to trough"],
        "text": "**Drawdown** is the fall from a previous peak. Max drawdown is the worst loss a buyer at the top would have sat through. Before buying, ask whether you could hold through that fall without selling - if not, the position is too big or too risky for you.",
    },
    "diversification": {
        "keys": ["diversif", "concentration", "how many stocks", "eggs in one basket"],
        "text": "**Diversification** spreads money across asset classes (equity, debt, gold), sectors and companies so one bad outcome can't sink you. A practical structure: an index-fund core, 8-15 quality stocks at most as a capped satellite, plus debt and a little gold. Owning 40 random stocks isn't diversification - it's an expensive index fund.",
    },
    "asset allocation": {
        "keys": ["asset allocation", "portfolio mix", "equity debt ratio", "how much in equity", "100 minus age"],
        "text": "**Asset allocation** - how you split money between equity, debt, gold and cash - drives most of a portfolio's risk and return. Set it by **horizon** (money needed within 3 years shouldn't depend on stocks) and **risk tolerance**. tiberius's planner starts from conservative/moderate/aggressive equity levels of roughly 35/60/80% and adjusts for horizon.",
    },
    "rebalancing": {
        "keys": ["rebalanc"],
        "text": "**Rebalancing** brings the portfolio back to its target mix - selling some of what ran up and adding to what lagged. Once a year, or when an asset drifts 5+ percentage points, is typical. It enforces 'buy low, sell high' without forecasting.",
    },
    "compounding": {
        "keys": ["compounding", "compound interest", "power of compounding", "rule of 72"],
        "text": "**Compounding** is earning returns on past returns. At 12% a year money doubles roughly every 6 years (**rule of 72**: 72 ÷ rate ≈ years to double), so time in the market matters more than timing. Ask *\"₹10k a month for 25 years at 12%\"* to see it.",
    },
    "cagr xirr": {
        "keys": ["cagr", "xirr", "annualised return", "annualized return", "absolute return"],
        "text": "**CAGR** is the steady yearly growth rate that turns a start value into an end value. **XIRR** is the right measure for SIPs and irregular cash flows, since each instalment is invested for a different time. **Absolute return** ignores time and flatters long holding periods. Ask *\"CAGR from 1 lakh to 3 lakh in 7 years\"*.",
    },
    "inflation": {
        "keys": ["inflation", "real return", "purchasing power", "cpi"],
        "text": "**Inflation** erodes purchasing power - at ~6% a year, prices double in about 12 years. Your **real return** is roughly return minus inflation, which is why long-term money left in savings accounts or low-yield deposits quietly loses value, and why equity is needed for long goals.",
    },
    "interest rates": {
        "keys": ["repo rate", "rbi policy", "interest rate", "rate cut", "rate hike", "monetary policy"],
        "text": "The **RBI's repo rate** sets the cost of money. **Rate cuts** generally help banks' loan growth, rate-sensitive sectors (autos, real estate) and bond prices; **hikes** do the reverse and can pressure valuations. Markets usually move on expectations before the decision itself.",
    },
    "fii dii": {
        "keys": ["fii", "fpi", "dii", "foreign investors", "foreign flows"],
        "text": "**FIIs/FPIs** (foreign portfolio investors) and **DIIs** (domestic institutions such as mutual funds and insurers) are the big money flows in Indian markets. Heavy FII selling often pressures large caps and the rupee; steady domestic SIP inflows have increasingly cushioned those falls.",
    },
    "rupee": {
        "keys": ["rupee", "usd inr", "dollar", "currency", "forex"],
        "text": "A **weaker rupee** helps exporters (IT services, pharma) whose revenue is in dollars, and hurts importers and companies with dollar debt (oil marketing, some airlines). tiberius's briefing shows USD/INR so you can see this link day to day.",
    },
    "budget": {
        "keys": ["budget", "union budget", "fiscal deficit", "government spending"],
        "text": "The **Union Budget** shifts sector fortunes through spending (infrastructure, defence, railways), taxes and subsidies. Markets often react sharply on budget day, but long-run returns depend on earnings, not one day's announcements - avoid trading on budget-day moves.",
    },
    "capital gains tax": {
        "keys": ["capital gains", "ltcg", "stcg", "tax on shares", "tax on mutual funds", "how are gains taxed"],
        "text": "**Capital gains tax** in India: listed equity and equity funds held for **more than 12 months** are taxed as long-term gains at a concessional rate above an annual exemption; shorter holdings are short-term gains at a higher rate. Debt funds and other assets follow different rules. Rates and thresholds change in budgets - check the current rules or a tax adviser before selling.",
    },
    "tax harvesting": {
        "keys": ["tax harvesting", "tax loss harvesting", "harvest gains"],
        "text": "**Tax harvesting** means booking gains (or losses) deliberately to use the yearly long-term exemption or offset gains, then reinvesting. It can save tax every year for long-term investors - mind transaction costs and the current rules.",
    },
    "emergency fund": {
        "keys": ["emergency fund", "contingency fund", "rainy day"],
        "text": "An **emergency fund** of ~6 months' expenses (more if your income is unstable) in a savings account, sweep FD or liquid fund comes **before** investing. It stops a job loss or medical bill from forcing you to sell investments at a bad time. Pair it with adequate health and term insurance.",
    },
    "stop loss": {
        "keys": ["stop loss", "stop-loss", "trailing stop", "exit strategy", "when to sell"],
        "text": "A **stop-loss** is a pre-set exit price that caps a loss; a trailing stop moves up with the price. Useful for trading. For long-term investing, good reasons to sell are: the business thesis broke, the stock grew far beyond its target weight, or you need the money - not a temporary dip.",
    },
    "position sizing": {
        "keys": ["position size", "position sizing", "how much to invest in one stock", "how much per stock", "risk reward", "risk-reward"],
        "text": "**Position sizing** decides how much of your portfolio goes into one idea. Keeping single stocks to a few percent each (tiberius uses 4/7/10% caps for low/medium/high risk) means one mistake can't derail you. **Risk-reward** compares potential gain with potential loss; aim for ideas where the upside clearly outweighs the downside.",
    },
    "behaviour": {
        "keys": ["fomo", "panic", "emotions", "psychology", "behavioural", "mistakes investors make", "common mistakes"],
        "text": "**Common investor mistakes:** chasing last month's winners (FOMO), panic-selling in crashes, checking prices daily, over-trading, concentrating in a few 'tips', ignoring costs, and stopping SIPs when markets fall. A written plan, automatic SIPs and annual rebalancing beat most clever ideas.",
    },
    "option greeks": {
        "keys": ["greeks", "greek", "delta", "gamma", "theta", "vega", "option greeks"],
        "text": "**Option greeks** measure how an option's price reacts: **delta** - change per ₹1 move in the underlying (≈ the odds of expiring in the money); **gamma** - how fast delta changes, highest near the money close to expiry; **theta** - value lost per day to time decay (option buyers pay it, sellers earn it); **vega** - change per 1-point move in implied volatility. Buyers want a big, fast move; sellers want time to pass quietly. Ask me *\"Nifty option chain\"* to see today's levels.",
    },
    "open interest": {
        "keys": ["open interest", "what is oi", " oi ", "pcr", "put call ratio", "put-call ratio", "max pain", "option chain"],
        "text": "**Open interest (OI)** is the number of futures or option contracts still open. Rising price with rising OI signals fresh positions behind the move; rising price with falling OI is short-covering. In an option chain, the strike with the most **call OI** often acts as resistance and the most **put OI** as support, because option writers defend them. The **put-call ratio** (put OI ÷ call OI) gauges sentiment - above ~1.2 leans bullish, below ~0.7 bearish, and extremes often reverse. **Max pain** is the strike where option buyers lose the most at expiry. Ask *\"Nifty option chain\"* for live numbers.",
    },
    "option strategies": {
        "keys": ["option strategy", "options strategy", "straddle", "strangle", "iron condor", "bull call spread", "bear put spread", "covered call", "protective put", "option selling", "option buying"],
        "text": "**Common option strategies:** a *bull call spread* (buy a call, sell a higher one) or *bear put spread* expresses a direction with capped cost; an *iron condor* (sell an OTM call and put, buy further-out wings) earns time decay if the market stays in a range; a *long straddle* profits from a big move either way; a *covered call* earns income on shares you hold; a *protective put* insures a holding. Prefer defined-risk spreads: naked option selling has unlimited risk, and SEBI's studies show most retail F&O traders lose money.",
    },
    "trading costs": {
        "keys": ["stt", "securities transaction tax", "brokerage", "stamp duty", "dp charges", "transaction charges", "trading charges", "cost of trading"],
        "text": "**Costs on an Indian equity trade:** *STT* (securities transaction tax, charged by the government on buys and sells of delivery trades and on the sell side of intraday/F&O), exchange transaction charges, SEBI turnover fees, *stamp duty* on buys, 18% GST on brokerage and charges, and *DP charges* when shares leave your demat. Delivery trades with discount brokers often carry zero brokerage, but STT and the rest still apply. Rates change with budgets - your broker's contract note lists every charge.",
    },
    "settlement and timings": {
        "keys": ["t+1", "t+0", "settlement", "market timings", "market hours", "trading hours", "pre-open", "pre open", "closing session", "muhurat"],
        "text": "**Indian market hours:** pre-open auction from 09:00, continuous trading **09:15-15:30 IST**, then a closing auction to 15:45 that sets the official close of stocks with derivatives, and a post-close session 15:50-16:00. Most F&O contracts trade to 15:45 (contracts expiring that day stop at 15:30); currency derivatives to 17:00 and MCX commodities till late evening. Equity trades settle **T+1** - shares bought today reach your demat the next working day, and sale proceeds arrive then too (an optional T+0 cycle runs for a limited set of stocks). Ask *\"is the market open tomorrow?\"* for holidays.",
    },
    "portfolio in loss": {
        "keys": ["portfolio is down", "portfolio down", "in loss", "losing money", "my stocks are down", "portfolio in red"],
        "text": "**When your portfolio is down:** (1) separate the market from your picks - if the Nifty fell as much, it's the cycle, not your choices; (2) check each holding's *reason*: sell only where the business thesis broke, not because the price fell; (3) don't average down blindly - add to quality names, not to falling stories; (4) keep SIPs running - falls are when they buy the most units; (5) rebalance towards your target mix rather than chasing what rose; (6) use losses for tax-loss harvesting before March. Share your holdings (\"review my portfolio: 50 TCS, 100 ITC...\") and I'll check concentration, risk and what's in a downtrend.",
    },
    "technical indicators": {
        "keys": ["macd", "bollinger", "atr", "adx", "vwap", "fibonacci", "candlestick pattern", "chart pattern", "head and shoulders", "double top"],
        "text": "**Common indicators:** *MACD* (12-day EMA minus 26-day EMA, with a 9-day signal line) shows momentum shifts when it crosses its signal; *Bollinger Bands* (20-day average ± 2 standard deviations) flag stretched prices and quiet periods before big moves; *ATR* measures the typical daily range - useful for setting stop-losses (2-3× ATR); *VWAP* is the day's volume-weighted average price, a benchmark for intraday traders. Indicators describe the past; combine them with trend and volume, never use one alone. Ask *\"support and resistance for Reliance\"* for a live read.",
    },
    "crude and markets": {
        "keys": ["crude oil", "oil price", "brent", "crude impact"],
        "text": "**Why crude matters for India:** India imports most of its oil, so higher crude widens the trade deficit, weakens the rupee, lifts inflation and can delay rate cuts. Oil marketing companies, paints, tyres, airlines and chemicals feel it first; upstream producers (ONGC, Oil India) benefit. Cheaper crude is a tailwind for the whole market. Ask *\"crude oil price\"* for the live level.",
    },
    "sgb": {
        "keys": ["sgb", "is sgb", "sgbs", "sovereign gold bond", "sovereign gold", "gold bond"],
        "text": "**Sovereign Gold Bonds (SGBs)** were RBI-issued bonds tracking the gold price, paying 2.5% a year interest, with capital gains tax-free at maturity (8 years). The government has stopped fresh issues, but existing SGBs trade on the NSE/BSE - often at a discount to gold, though volumes are thin. For new money, gold ETFs or gold funds are the simplest route; keep gold to 5-10% of a portfolio.",
    },
    "gift nifty": {
        "keys": ["gift nifty", "sgx nifty", "gift city"],
        "text": "**GIFT Nifty** is a Nifty 50 futures contract traded at NSE International Exchange in GIFT City, Gujarat, for nearly 21 hours a day (it replaced SGX Nifty in 2023). Because it trades while Indian markets are shut, its level before 09:15 IST is the market's best guess of where the Nifty will open - a gap between GIFT Nifty and the previous Nifty close usually becomes the opening gap. It reflects overnight US and Asian moves, not Indian news after the close.",
    },
    "trading styles": {
        "keys": ["intraday trading", "what is intraday", "swing trading", "is swing trading", "btst", "stbt", "positional trading", "day trading", "trading vs investing"],
        "text": "**Trading styles by holding period:** *intraday* - positions opened and closed the same session (brokers auto-square-off around 15:20 IST); fastest feedback, highest cost drag, and SEBI's studies show most intraday traders lose money. *BTST/STBT* - buy today, sell tomorrow (or the reverse in F&O), riding overnight gaps. *Swing* - 3 to 15 trading days, built on daily-chart breakouts and pullbacks. *Positional* - 1 to 6 months, following relative-strength leaders with a trailing stop. *Investing* - years, built on business quality and compounding. Shorter horizons need stricter stops and smaller size: risk about 0.5-1% of capital per trade. Ask *\"intraday ideas\"*, *\"swing trades\"* or *\"positional picks\"* for today's scan.",
    },
    "tiberius model": {
        "keys": ["how does tiberius", "how does the model", "how does ai-suggest", "quant model", "rank ic", "how do you work", "how does this ai work", "your model"],
        "text": "**How tiberius AI decides:** a reinforcement-learning quant agent learns from up to 5 years of daily prices with delayed rewards and no look-ahead, in 5, 10 and 20-day versions, and keeps an out-of-sample track record (rank IC, t-stat, hit rate). It only influences advice when that record shows an edge. Long-run picks blend this with risk-adjusted multi-year returns, weighted by your horizon, and a rules-based planner sizes positions within strict caps.",
    },
}


def match(text: str) -> tuple[str, dict] | None:
    low = " " + re.sub(r"\s+", " ", (text or "").lower()) + " "
    best: tuple[int, int, str] | None = None
    for name, topic in TOPICS.items():
        hits = [k for k in topic["keys"] if re.search(r"(?<![a-z])" + re.escape(k), low)]
        if hits:
            score = (max(len(k) for k in hits), len(hits))
            if best is None or score > best[:2]:
                best = (*score, name)
    return (best[2], TOPICS[best[2]]) if best else None


def search(text: str, limit: int = 3) -> list[dict]:
    low = " " + re.sub(r"\s+", " ", (text or "").lower()) + " "
    scored = []
    for name, topic in TOPICS.items():
        hits = [k for k in topic["keys"] if re.search(r"(?<![a-z])" + re.escape(k), low)]
        if hits:
            scored.append((max(len(k) for k in hits), len(hits), name))
    scored.sort(reverse=True)
    return [{"topic": name, "explanation": TOPICS[name]["text"]} for *_, name in scored[:limit]]
