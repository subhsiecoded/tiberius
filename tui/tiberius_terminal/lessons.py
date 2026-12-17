from dataclasses import dataclass


@dataclass(frozen=True)
class Lesson:
    id: str
    title: str
    minutes: int
    paragraphs: tuple
    terms: tuple
    try_it: tuple
    question: str
    answer: str


LESSONS = [
    Lesson("l1", "What a stock really is", 3, (
        "A company needs money to grow. One way to raise it is to sell small pieces of ownership, called shares, to the public. "
        "When you buy a share of TCS you own a tiny part of TCS: its offices, its contracts and its future profits.",
        "Share prices move every second because buyers and sellers keep changing their minds about what the company is worth. "
        "In the short run prices follow news and mood. Over many years they mostly follow the company's profits.",
        "You make money in two ways: the share price rises (a capital gain), or the company pays you part of its profit (a dividend). "
        "You can also lose money if the price falls; a company can even fail and its shares become nearly worthless.",
    ), ("stock", "dividend", "market_cap", "eps"), (
        "Type RELIANCE in the command bar and press Enter to open its full page.",
        "Look at the big price at the top: that is the last traded price.",
    ), "If a company's profits double over five years, what usually happens to its share price over that time?",
        "It usually rises a lot too, because over long periods prices follow profits. Not always, and not in a straight line."),
    Lesson("l2", "How the Indian market works", 3, (
        "Shares in India trade on two exchanges, NSE and BSE. You place orders through a broker using a trading account, and the "
        "shares you buy are kept in your demat account. SEBI regulates everyone involved.",
        "The market is open 9:15 am to 3:30 pm IST on weekdays, after a 9:00 to 9:15 pre-open session that sets the opening prices. "
        "Trades settle the next working day (T+1).",
        "To see how 'the market' is doing, people look at an index. The Nifty 50 tracks 50 large NSE companies and the Sensex tracks "
        "30 on BSE. Sector indices such as Nifty IT or Nifty Bank show how one industry is doing.",
    ), ("exchange", "demat", "market_hours", "settlement", "nifty50", "sector"), (
        "Press F1. The Indices panel shows Nifty 50, Sensex, Nifty Bank and India VIX.",
        "Watch the banner at the top: it shows whether the market is open and how much of the session is left.",
    ), "You buy shares on Monday morning. When do they arrive in your demat account?",
        "On Tuesday, the next working day, because Indian equities settle T+1."),
    Lesson("l3", "Reading a price quote", 4, (
        "Every stock page starts with the last traded price (LTP) and how far it has moved since yesterday's close, in rupees and %. "
        "Green means up, red means down.",
        "Open, high and low show the day's journey. The day-range bar places today's price between the low and the high, and the "
        "52-week bar does the same for the past year.",
        "Volume is how many shares changed hands. A big price move on heavy volume (relative volume above 1.5x) is more trustworthy "
        "than the same move on light volume. VWAP is the average price paid today; trading above it is a bullish sign for the day.",
    ), ("ltp", "change", "ohlc", "range_52w", "volume", "rel_volume", "vwap"), (
        "Open any stock (type its ticker). Read the Quote panel from top to bottom.",
        "Press x to switch on explain mode; the 'In plain English' block describes the stock for you.",
    ), "A stock is up 4% on 0.4x its normal volume. Is that a strong signal?",
        "Weaker than it looks: few shares traded, so a small number of buyers moved the price. Strong moves usually come with high volume."),
    Lesson("l4", "Charts and trends", 4, (
        "A chart shows price over time. tiberius draws a line chart of closing prices with volume bars underneath; press 1 to 6 on a "
        "stock page to switch between 1 day and 5 years.",
        "A trend is the general direction. An uptrend makes higher highs and higher lows. Moving averages smooth out the noise: the "
        "200-day average is the classic long-term trend line, and price above it means a long-term uptrend.",
        "Support is a price where buyers have stepped in before; resistance is where sellers have. When price breaks through resistance "
        "on high volume, traders call it a breakout.",
    ), ("trend", "sma", "support_resistance", "breakout", "candle"), (
        "On a stock page press 5 for the 1-year chart and compare the price with SMA 200 in the technicals row.",
    ), "Price is 8% above a rising 200-day average. Which way is the long-term trend?", "Up. Price above a rising 200-day average is the textbook long-term uptrend."),
    Lesson("l5", "Momentum indicators: RSI and MACD", 3, (
        "RSI measures the strength of recent buying versus selling on a 0 to 100 scale. Above 70 is overbought and below 30 oversold. "
        "Between 50 and 70 is usually healthy strength.",
        "MACD compares a fast and a slow moving average. When MACD is above its signal line momentum is improving (bullish); below it "
        "momentum is fading (bearish).",
        "Indicators describe what price has done. They are best used to confirm the trend, not to predict the future on their own.",
    ), ("rsi", "macd", "momentum", "bollinger", "atr"), (
        "On a stock page, find RSI 14: the dot sits on a red, grey or green zone.",
    ), "RSI is 78 in a strong uptrend. Must the stock fall now?",
        "No. Overbought means strong; prices can stay overbought for weeks in a powerful trend. It's a reason for caution, not a sell signal by itself."),
    Lesson("l6", "Is it cheap or expensive? Valuation", 4, (
        "The price alone says nothing about value. The P/E ratio does: price divided by yearly earnings per share. A P/E of 25 means you "
        "pay ₹25 for each ₹1 of annual profit.",
        "Compare P/E with similar companies (peers) and the company's own past. Fast-growing businesses deserve higher P/Es; PEG "
        "adjusts for growth. For banks, price-to-book (P/B) is more useful.",
        "Dividend yield tells you the cash return. Analyst targets give an outside opinion, but they are often revised after the price "
        "has already moved.",
    ), ("pe", "eps", "peers", "peg", "pb", "dividend_yield", "analyst_target"), (
        "Open a stock and look at Valuation and Peers in the Company panel.",
        "Type: compare TCS INFY HCLTECH to see three IT companies side by side.",
    ), "Company A has P/E 40 and profits growing 40% a year; company B has P/E 15 with shrinking profits. Which is 'cheaper'?",
        "Not obviously B. A's PEG is about 1 and it is growing fast; B's low P/E may reflect falling profits. Cheap needs context."),
    Lesson("l7", "Is the business healthy?", 4, (
        "ROE shows how much profit the company makes on shareholders' money; above 15% is good. Margins show how much of each rupee of "
        "sales becomes profit, and rising margins suggest pricing power.",
        "Debt magnifies everything. Debt-to-equity under 0.5 is comfortable for most non-financial companies. Free cash flow, the cash "
        "left after running and investing in the business, is hard to fake and pays for dividends.",
        "Watch who owns the company too: promoters (founders) and institutions. Promoters selling or pledging shares can be a warning.",
    ), ("roe", "margins", "debt_equity", "free_cash_flow", "growth", "ownership", "results"), (
        "Open a stock and read the Financials section, then the 'Quality' and 'Debt' lines in 'In plain English'.",
    ), "ROE is 30% but debt-to-equity is 3. Is that as good as it sounds?", "Less so. Heavy borrowing is inflating ROE, and that debt makes the company fragile in a downturn."),
    Lesson("l8", "Reading the market's mood", 4, (
        "An index can rise while most stocks fall, if a few giants carry it. Breadth fixes that by counting every stock: many more "
        "advancers than decliners means broad buying.",
        "India VIX measures how much movement options traders expect; low is calm, high is fearful. Options positioning (PCR, max pain, "
        "call and put walls) shows where traders are betting the Nifty will stay.",
        "Foreign (FII) and domestic (DII) institutions move huge sums. tiberius rolls all of this into one regime score from -100 to "
        "+100, and the advisor sizes trades smaller when the regime is weak.",
    ), ("breadth", "india_vix", "pcr", "fii_dii", "regime", "risk_on", "rotation"), (
        "Press F1 and read the Market pulse panel. With explain mode on (x), each panel gets a one-line reading.",
    ), "Nifty is up 0.5% but 600 stocks rose and 1,500 fell. What does that tell you?",
        "The rise is narrow: a few big stocks lifted the index while most stocks fell. It's a weaker market than the index suggests."),
    Lesson("l9", "Trading vs investing", 4, (
        "Holding period changes everything. Intraday trades close the same day; swing trades last days; positional trades weeks to "
        "months; investments years. tiberius's advisor has a tab for each (F2, keys i s p l).",
        "Long-term investing in good businesses and index funds, bought regularly through a SIP, has historically been the most reliable "
        "path for ordinary investors. Intraday trading is the hardest; most beginners lose money at it once charges are included.",
        "A sensible long-term plan is core and satellite: most money in a broad index fund (the core) and a smaller share in a few "
        "researched stocks (the satellite).",
    ), ("horizons", "intraday", "index_fund", "sip", "core_satellite", "brokerage"), (
        "Press F2, then l for the long-term tab. Read the plan line for the suggested core and satellite split.",
    ), "Why do intraday traders face higher costs than long-term investors?",
        "They trade far more often, paying brokerage, taxes and slippage every time, and need fast decisions with little room for error."),
    Lesson("l10", "Every trade needs a plan: stops, targets and size", 5, (
        "Before buying, decide three prices: the entry (where you get in), the stop loss (where you admit you're wrong) and the target "
        "(where you take profit). tiberius gives all three for every advisor idea.",
        "Risk:reward compares the two distances. Risking ₹50 to make ₹100 is an R:R of 2, which means you can be wrong more often "
        "than right and still come out ahead.",
        "Position size decides how much a stop-out costs. tiberius sizes each idea so hitting the stop loses about 1% of your capital "
        "by default. A run of losses then hurts, but can't wipe you out. Press e on F2 to set your capital and risk.",
    ), ("entry", "stop_loss", "target", "risk_reward", "position_size", "averaging_down"), (
        "Press F2, move to an idea with the arrow keys and read the plain-English line in the detail panel.",
    ), "Capital ₹2,00,000, risk 1% per trade, entry 500, stop 480. How many shares?",
        "₹2,000 at risk ÷ ₹20 per share = 100 shares (about ₹50,000 of stock)."),
    Lesson("l11", "Futures and options, briefly", 4, (
        "Derivatives are contracts based on a stock or index. Futures move almost one-for-one with the underlying but need only a "
        "margin deposit, so gains and losses are magnified. Options give the right to buy (call) or sell (put) at a strike price.",
        "You don't have to trade options to learn from them. Open interest shows where traders have positions; heavy put writing at a "
        "strike often acts as support and heavy call writing as resistance.",
        "SEBI studies have found that most individual F&O traders lose money. Learn the ideas first and build experience with shares.",
    ), ("fno", "futures", "options", "open_interest", "pcr", "max_pain", "iv", "expected_range"), (
        "Press F1 and find PCR, Max pain, ATM IV and Walls in the Market pulse panel. Click any of them for an explanation.",
    ), "The biggest put open interest is at 24,700 and the biggest call open interest at 25,200. What range are option writers betting on?",
        "Roughly 24,700 to 25,200 until expiry: they collect premium as long as the Nifty stays between those walls."),
    Lesson("l12", "Managing risk", 4, (
        "Volatility measures how much a stock swings; beta how much it moves with the market. A 50% fall needs a 100% gain to recover, "
        "so limiting big losses matters more than catching every gain.",
        "Diversify across 10 to 20 stocks in different sectors, or own an index fund. Stocks that move together (high correlation) add "
        "less protection than they seem to.",
        "Liquidity matters: thinly traded stocks can be hard to sell and may hit circuit limits. Never risk money you'll need soon.",
    ), ("volatility", "beta", "drawdown", "diversification", "correlation", "liquidity", "circuit"), (
        "On a stock page, read the Risk section: volatility, max drawdown and beta.",
    ), "A stock falls 50%. How much must it then rise to get back to where it started?", "100%. Losses hurt more than equal gains help, which is why stops exist."),
    Lesson("l13", "How tiberius AI picks ideas", 4, (
        "tiberius reads every listed NSE stock for breadth, sectors and volume, scores the market's mood, and runs a separate scan for "
        "each holding period. Each idea comes with reasons, risks, a confidence score, an entry, a stop and targets.",
        "Behind it sits a quant model trained on years of NSE prices that ranks stocks for the next 5, 10 and 20 trading days. It grades "
        "itself on data it never trained on; only with a proven edge is it allowed to influence suggestions.",
        "The AI chat (F4) can explain any idea, run calculators and answer questions in plain language. Everything is research, not "
        "personal advice; you decide.",
    ), ("quant_model", "edge", "hit_rate", "confidence", "regime", "explain_mode"), (
        "Press F2 and read the Quant model line in the header: it shows the model's current report card.",
        "Press F4 and ask: explain the top swing idea to a beginner.",
    ), "The model's 10-day verdict says 'no edge'. Should you trust its rankings for 10-day trades?",
        "No. 'No edge' means its rankings haven't beaten chance on unseen data; tiberius then doesn't let the model drive suggestions."),
]

BY_ID = {lesson.id: lesson for lesson in LESSONS}
