import re
from dataclasses import dataclass, field

CATEGORIES = ["Basics", "Price and volume", "Market mood", "Valuation", "Company health", "Technicals", "Trading", "Derivatives",
              "Risk", "tiberius AI"]


@dataclass(frozen=True)
class Term:
    key: str
    name: str
    cat: str
    short: str
    body: str
    read: str = ""
    where: str = ""
    related: tuple = ()
    aliases: tuple = field(default_factory=tuple)


_RAW = [
    ("stock", "Stock / share", "Basics",
     "A small piece of ownership in a company.",
     "When you buy one share of a company you own a tiny slice of it. If the business grows and earns more, the share usually becomes "
     "worth more over time, and many companies also pay part of their profit to shareholders as dividends.",
     "A share price on its own tells you nothing about whether a stock is cheap. ₹50 can be expensive and ₹5,000 can be cheap; "
     "what matters is the price compared with what the business earns and owns.",
     "Everywhere: type any ticker such as RELIANCE to open its full page (F5).", ("market_cap", "pe", "dividend", "exchange"),
     ("share", "shares", "equity", "stocks", "company")),
    ("exchange", "Stock exchange (NSE, BSE)", "Basics",
     "The marketplace where shares are bought and sold.",
     "India has two main exchanges: the National Stock Exchange (NSE) and the BSE (Bombay Stock Exchange). Most trading volume is on "
     "NSE. Your broker sends your order to the exchange, which matches it with someone selling or buying.",
     "A symbol ending in .NS is the NSE listing and .BO is the BSE listing of the same company.",
     "Stock page header shows the exchange.", ("ticker", "market_hours", "sebi"), ("nse", "bse", "stock market", "share market", "market")),
    ("ticker", "Ticker / symbol", "Basics",
     "The short code that identifies a stock, like TCS or HDFCBANK.",
     "Every listed company has a symbol. tiberius adds .NS for NSE listings. Index symbols start with ^, for example ^NSEI is the "
     "Nifty 50.",
     "Type a ticker in the command bar to open its page. Use 'search tata' if you don't know the exact symbol.",
     "Command bar (/).", ("exchange", "index"), ("symbol",)),
    ("sebi", "SEBI", "Basics",
     "The Securities and Exchange Board of India, the market regulator.",
     "SEBI writes the rules for exchanges, brokers, mutual funds and listed companies, and acts against fraud. Only SEBI-registered "
     "investment advisers may give personalised investment advice for a fee.",
     "tiberius shows research, not SEBI-registered advice. Always decide for yourself.",
     "", ("exchange",), ()),
    ("demat", "Demat and trading account", "Basics",
     "The two accounts you need to invest in shares in India.",
     "A demat account holds your shares electronically, like a bank account for shares. A trading account, opened with a broker, is "
     "what you use to place buy and sell orders. Most brokers open both together.",
     "", "", ("settlement", "brokerage"), ("demat account", "trading account", "broker")),
    ("market_hours", "Market hours", "Basics",
     "Indian equity markets trade 9:15 am to 3:30 pm IST, Monday to Friday.",
     "A pre-open session runs from 9:00 to 9:15 am, where orders are collected and the opening price is discovered. Normal trading "
     "is 9:15 am to 3:30 pm. Markets are shut on weekends and exchange holidays.",
     "The banner shows whether the market is open and how much of the session is left.",
     "Banner at the top of every screen.", ("pre_open", "intraday"), ("session", "trading hours", "market timing")),
    ("pre_open", "Pre-open session", "Basics",
     "The 9:00 to 9:15 am window that sets each stock's opening price.",
     "Orders placed in pre-open are matched at one price per stock, which becomes the day's open. It reduces wild swings at the "
     "opening bell.",
     "Big gaps between the pre-open price and yesterday's close show overnight news being priced in.",
     "Banner shows Pre-open.", ("gap", "market_hours"), ("preopen",)),
    ("settlement", "T+1 settlement", "Basics",
     "Shares and money change hands one working day after the trade.",
     "In India, equity trades settle on T+1: buy on Monday and the shares reach your demat account on Tuesday. Sell on Monday and the "
     "money is credited on Tuesday.",
     "", "", ("demat",), ("t+1", "t1")),
    ("index", "Index", "Basics",
     "A basket of stocks whose combined price shows how a part of the market is doing.",
     "An index tracks a fixed group of stocks, weighted mostly by size. When people say 'the market is up', they usually mean an "
     "index such as the Nifty 50 or Sensex rose.",
     "Compare a stock with its index: if Nifty is up 1% and your stock is up 3%, it is outperforming.",
     "F1 Market › Indices.", ("nifty50", "sensex", "bank_nifty", "index_fund"), ("indices", "benchmark")),
    ("nifty50", "Nifty 50", "Basics",
     "NSE's main index of 50 large Indian companies.",
     "The Nifty 50 holds 50 of the biggest and most traded companies on NSE across sectors. It is the most common yardstick for the "
     "Indian stock market.",
     "A 1% daily move in the Nifty is a big day; most days it moves less than 1%.",
     "F1 Market › Indices, and the top banner.", ("index", "sensex", "bank_nifty"), ("nifty", "nifty 50", "nsei")),
    ("sensex", "Sensex", "Basics",
     "BSE's index of 30 large Indian companies.",
     "The Sensex is the oldest Indian stock index. It holds 30 large companies and usually moves almost in step with the Nifty 50.",
     "", "F1 Market › Indices.", ("nifty50", "index"), ()),
    ("bank_nifty", "Nifty Bank", "Basics",
     "An index of the largest listed banks.",
     "Nifty Bank tracks India's biggest bank stocks. Banks are a large part of the Nifty 50, so Bank Nifty often leads the whole "
     "market. It is also one of the most traded index option contracts.",
     "", "F1 Market › Indices.", ("index", "sector"), ("banknifty", "bank nifty")),
    ("sector", "Sector and industry", "Basics",
     "Groups of companies that do similar business, like IT, banks or pharma.",
     "Stocks in the same sector tend to move together because the same news affects them, for example rupee moves for IT exporters "
     "or interest rates for banks. Industry is a finer grouping inside a sector.",
     "If a whole sector is falling, a single stock in it rarely escapes for long.",
     "F1 Market › Sectors and Nifty 500 industries.", ("rotation", "heatmap", "peers"), ("sectors", "industry", "industries")),
    ("market_cap", "Market capitalisation", "Basics",
     "The total value of a company's shares: price × number of shares.",
     "Market cap tells you how big a company is in the eyes of the market. In India, the top 100 companies by market cap are called "
     "large caps, the next 150 mid caps, and the rest small caps.",
     "Large caps are steadier; small caps can grow faster but swing much more and can be harder to sell.",
     "F5 Stock › Quote › Mkt cap.", ("cap_segments", "stock"), ("mkt cap", "market cap", "mcap")),
    ("cap_segments", "Large, mid and small cap", "Basics",
     "Size buckets for companies: top 100, next 150, and the rest.",
     "This classification follows SEBI's rules for mutual funds. Small caps are often less researched, so they can offer bigger "
     "gains, but they also fall harder in bad markets and trade less.",
     "When small caps rise more than large caps, investors are feeling bold (risk-on).",
     "F1 Market › Market pulse shows how each size bucket is doing today.", ("market_cap", "risk_on"),
     ("large cap", "mid cap", "small cap", "largecap", "midcap", "smallcap", "segments")),
    ("dividend", "Dividend", "Basics",
     "Cash a company pays its shareholders out of profits.",
     "Companies may pay dividends once or several times a year. To receive one you must hold the share before the ex-dividend date.",
     "A steady, growing dividend usually signals a stable business.",
     "F5 Stock › Company › Events.", ("dividend_yield", "payout", "ex_dividend"), ("dividends", "last dividends")),
    ("ex_dividend", "Ex-dividend date", "Basics",
     "The cut-off date: buy before it to get the upcoming dividend.",
     "On the ex-date the share price usually drops by roughly the dividend amount, because new buyers no longer get that payment.",
     "", "F5 Stock › Company › Events.", ("dividend",), ("ex-dividend", "ex date", "record date")),
    ("split_bonus", "Split and bonus", "Basics",
     "Ways a company increases its share count without changing its total value.",
     "In a 1:5 split, each share becomes five shares at one fifth of the price. In a 1:1 bonus, you get one free share for each held "
     "and the price roughly halves. Your total holding value doesn't change.",
     "", "F5 Stock › Company › Events.", ("stock",), ("split", "bonus", "split / bonus")),
    ("ipo", "IPO", "Basics",
     "Initial Public Offering: when a company first sells shares to the public.",
     "In an IPO you apply during a short window at a fixed price band. If it is oversubscribed, shares are allotted by lottery. "
     "Listing day prices can jump or fall sharply.",
     "Look at the business, not just the listing gain buzz.",
     "Command: ipo.", ("stock",), ("ipos",)),
    ("index_fund", "Index fund and ETF", "Basics",
     "A low-cost fund that simply buys every stock in an index.",
     "An index fund or ETF copies an index such as the Nifty 50, so you own all 50 companies at once with low fees. ETFs trade on the "
     "exchange like a share; index funds are bought through a mutual fund platform.",
     "For most beginners, an index fund is a sensible core holding.",
     "F2 Advisor › Long term plan suggests a core index share.", ("sip", "diversification", "core_satellite"),
     ("etf", "index funds", "mutual fund", "mutual funds")),
    ("sip", "SIP", "Basics",
     "Systematic Investment Plan: investing a fixed amount every month.",
     "A SIP buys more units when prices are low and fewer when they are high, which averages out your cost and builds the habit of "
     "investing regularly.",
     "Time in the market matters more than timing the market for long-term SIPs.",
     "Command: profile sip=10k tells tiberius AI your monthly amount.", ("index_fund", "compounding", "cagr"),
     ("systematic investment plan", "sips")),
    ("brokerage", "Brokerage and charges", "Basics",
     "Fees and taxes paid on every trade.",
     "Besides the broker's fee, each trade carries exchange charges, securities transaction tax (STT), GST and stamp duty. Frequent "
     "trading adds up; small intraday profits can be eaten by charges. Capital gains are also taxed, and the rates change with "
     "budgets, so check the current rules.",
     "Check your broker's charge calculator before trading often.",
     "", ("intraday", "slippage"), ("charges", "stt", "fees", "taxes")),

    ("ltp", "LTP (last traded price)", "Price and volume",
     "The price of the most recent trade.",
     "The LTP is what people mean by 'the price'. It changes with every trade during market hours. After 3:30 pm it stays at the last "
     "trade until the next session.",
     "A flash of green or red on a price in tiberius means it just traded higher or lower.",
     "Every price on screen; big number on F5 Stock.", ("change", "prev_close"), ("price", "last", "last price", "ltp")),
    ("change", "Change and % change", "Price and volume",
     "How far the price has moved since yesterday's close.",
     "Change is in rupees, % change is that move as a percentage of the previous close. Green means up, red means down.",
     "Compare % changes, not rupee changes: ₹10 on a ₹100 stock is 10%, on a ₹4,000 stock it is 0.25%.",
     "Next to every price.", ("prev_close", "ltp"), ("chg", "%chg", "change %", "percent change", "1d")),
    ("prev_close", "Previous close", "Price and volume",
     "Yesterday's official closing price.",
     "Today's change is measured from the previous close. On the 1D chart it is the dashed reference line.",
     "", "F5 Stock › Quote › Prev close.", ("change", "ohlc"), ("prev close", "pc", "previous close", "close")),
    ("ohlc", "Open, high, low, close", "Price and volume",
     "The four prices that summarise a trading period.",
     "Open is the first price, high and low the extremes, close the last. A candle on a chart is drawn from these four numbers.",
     "A close near the high shows buyers in control; a close near the low shows sellers won the day.",
     "F5 Stock › Quote.", ("candle", "day_range"), ("open", "high", "low", "o", "h", "l")),
    ("day_range", "Day range", "Price and volume",
     "Today's low to high, with a marker for the current price.",
     "The bar shows where the price sits inside today's range. Near the right edge means it is trading near the day's high.",
     "Strong stocks often hold the top third of their day range into the close.",
     "F1 Indices and F5 Stock header.", ("ohlc", "range_52w"), ("day range", "day")),
    ("range_52w", "52-week high and low", "Price and volume",
     "The highest and lowest prices of the past year.",
     "It shows where today's price sits in the last 12 months. tiberius also shows the % of the range, where 100% is at the high.",
     "Stocks making new 52-week highs are often in strong uptrends; near the low, ask why before buying.",
     "F5 Stock header and Risk › From 52W high.", ("day_range", "drawdown", "highs_lows"),
     ("52w", "52 week", "52-week", "52 week high", "from 52w high", "52w range")),
    ("volume", "Volume", "Price and volume",
     "How many shares changed hands.",
     "Volume measures interest. A price move on heavy volume carries more weight than the same move on thin volume.",
     "Rising price + rising volume is healthy; rising price on falling volume is weaker.",
     "F5 Stock › Quote and bars under the chart.", ("avg_volume", "rel_volume", "turnover"), ("vol", "qty traded")),
    ("avg_volume", "Average volume", "Price and volume",
     "The typical daily volume over recent weeks.",
     "It is the baseline to compare today's volume with.",
     "", "F5 Stock › Quote › Avg volume.", ("volume", "rel_volume"), ("avg volume", "average volume")),
    ("rel_volume", "Relative volume (RVOL)", "Price and volume",
     "Today's volume divided by normal volume.",
     "1.0x is a normal day. tiberius adjusts intraday RVOL for the time of day, so 2x at 11 am means twice the usual volume for 11 am.",
     "Above 1.5x means unusual interest, often news. Breakouts on high RVOL are more reliable.",
     "F5 Stock › Quote › Rel volume; F2 Advisor idea details.", ("volume", "breakout"), ("rvol", "rel volume", "relative volume")),
    ("turnover", "Traded value / turnover", "Price and volume",
     "Rupee value of all shares traded: price × volume.",
     "Turnover shows how much money is flowing through a stock or the whole market. It is a good measure of liquidity.",
     "", "F5 Stock › Quote › Traded value; F1 pulse › Turnover.", ("liquidity", "volume"),
     ("traded value", "value traded", "most traded")),
    ("vwap", "VWAP", "Price and volume",
     "Volume-weighted average price: the average price paid today, weighted by volume.",
     "VWAP shows the 'fair' price of the day so far. Many traders and institutions judge their buys against it.",
     "Price above VWAP means today's buyers are in profit (bullish tone); below VWAP is bearish.",
     "F5 Stock › Quote › VWAP; intraday advisor setups.", ("intraday", "opening_range"), ("vwap", "avg price", "average price")),
    ("circuit", "Upper and lower circuit", "Price and volume",
     "The maximum a stock is allowed to move in one day.",
     "Exchanges set price bands (commonly 2%, 5%, 10% or 20%) for many stocks. At the upper circuit there are only buyers and no "
     "sellers, so you may not be able to buy; at the lower circuit you may not be able to sell. Indices also have market-wide "
     "circuit breakers.",
     "Stocks stuck at circuits are hard to trade. Be careful with them.",
     "F5 Stock › Quote › Upper / Lower circuit.", ("liquidity",), ("upper circuit", "lower circuit", "price band", "circuits")),
    ("order_book", "Order book (bid, ask, depth)", "Price and volume",
     "The queue of buy and sell orders waiting at each price.",
     "The bid is the best price a buyer is offering; the ask is the lowest price a seller wants. Depth shows the next few levels with "
     "quantities. The gap between bid and ask is the spread.",
     "A tight spread and big quantities mean a liquid stock. More total buy quantity than sell can hint at demand, but large orders "
     "can be cancelled, so don't rely on it alone.",
     "F5 Stock › Quote › Order book.", ("liquidity", "slippage"),
     ("bid", "ask", "depth", "spread", "market depth", "order book", "buy qty", "sell qty")),
    ("gap", "Gap up / gap down", "Price and volume",
     "When a stock opens well above or below yesterday's close.",
     "Gaps happen when news arrives while the market is shut. Big gaps often partly 'fill' as the day goes on.",
     "Be careful chasing a stock that gapped up more than 3%.",
     "F2 Advisor idea risks.", ("pre_open",), ("gaps", "gap up", "gap down")),
    ("candle", "Candlestick", "Price and volume",
     "A chart bar showing a period's open, high, low and close.",
     "The thick body runs from open to close (green if close > open, red if lower). Thin wicks show the high and low.",
     "Long upper wicks mean sellers pushed the price back down from the high.",
     "F3 Charts.", ("ohlc", "trend"), ("candles", "candlestick chart")),

    ("breadth", "Market breadth (advance / decline)", "Market mood",
     "How many stocks are rising versus falling.",
     "An index can rise because a few giant stocks rise while most others fall. Breadth counts every stock to show whether the move "
     "is broad. tiberius reads every listed NSE equity.",
     "More advancers than decliners means a healthy, broad move. An index up with poor breadth is a warning.",
     "F1 Market › Market pulse › Adv/Dec.", ("ad_ratio", "highs_lows", "dma_breadth"),
     ("adv/dec", "advance decline", "advancers", "decliners", "advances")),
    ("ad_ratio", "A/D ratio", "Market mood",
     "Advancing stocks divided by declining stocks.",
     "1.0 means equal numbers rose and fell.",
     "Above 1.5 is a strong day for most stocks; below 0.7 is broad selling.",
     "F1 Market › Market pulse › A/D.", ("breadth",), ("a/d", "advance decline ratio")),
    ("highs_lows", "New 52-week highs / lows", "Market mood",
     "How many stocks hit a one-year high or low today.",
     "Many new highs and few new lows is the sign of a healthy bull market. The reverse shows widespread weakness.",
     "", "F1 Market › Market pulse › 52W H/L.", ("range_52w", "breadth"), ("52w h/l", "new highs", "new lows")),
    ("dma_breadth", "% above 50 / 200 DMA", "Market mood",
     "Share of stocks trading above their 50-day or 200-day average.",
     "It shows how many stocks are in uptrends. 200-day is the long-term picture, 50-day the medium-term.",
     "Above 60% is broadly healthy; under 30% means most stocks are in downtrends.",
     "F1 Market › Market pulse › >50 DMA, >200 DMA.", ("sma", "breadth"), (">50 dma", ">200 dma", "above 200 dma", "dma")),
    ("median_change", "Median change", "Market mood",
     "The middle stock's % change today.",
     "Unlike the index, the median isn't skewed by a few giant companies, so it shows how the typical stock did.",
     "", "F1 Market › Market pulse › Median.", ("breadth",), ("median",)),
    ("india_vix", "India VIX", "Market mood",
     "The market's 'fear gauge': expected Nifty volatility over the next 30 days.",
     "VIX is calculated from Nifty option prices. It rises when traders pay more for protection, usually when markets fall or big "
     "events are near.",
     "Roughly: under 12 calm, 12 to 18 normal, 18 to 25 nervous, above 25 fearful. A falling VIX is good for the market.",
     "F1 Market › Indices › India VIX.", ("iv", "volatility", "regime"), ("vix", "fear index", "fear gauge")),
    ("regime", "Market regime score", "Market mood",
     "tiberius's -100 to +100 score for the market's overall mood.",
     "tiberius combines breadth, trend, size segments, sectors, options positioning, FII/DII flows, VIX and world markets into one "
     "score. Each part is listed with its own score on F2.",
     "Above +45 risk-on, +15 to +45 constructive, -15 to +15 mixed, -45 to -15 cautious, below -45 risk-off. In weaker regimes the "
     "advisor cuts risk per trade and the number of positions.",
     "F1 pulse › Regime; F2 Advisor top.", ("risk_on", "breadth", "fii_dii"), ("regime", "market regime", "risk score")),
    ("risk_on", "Risk-on / risk-off", "Market mood",
     "Whether investors are eager to take risks or are hiding in safety.",
     "Risk-on markets favour small caps, cyclical sectors and breakouts. Risk-off markets favour cash, large caps and defensive "
     "sectors like FMCG and pharma.",
     "", "F2 Advisor regime label.", ("regime", "cap_segments"), ("risk on", "risk off", "risk-off", "constructive", "cautious")),
    ("fii_dii", "FII and DII flows", "Market mood",
     "Net buying or selling by foreign and domestic institutions, in ₹ crore.",
     "FIIs (foreign institutional investors, now called FPIs) and DIIs (Indian mutual funds, insurers, pension funds) move large sums. "
     "Positive means they bought more than they sold.",
     "Sustained FII selling often weighs on large caps; strong DII buying can cushion it. One day's figure is noisy.",
     "F1 Market › Market pulse › FII, DII.", ("regime",), ("fii", "dii", "fpi", "flows", "institutional flows")),
    ("rotation", "Sector rotation", "Market mood",
     "Money moving from one sector to another.",
     "Leading sectors are rising most; lagging sectors fall most. Following leadership is a common swing-trading approach.",
     "", "F1 Sectors; F2 Advisor 'Leading / Lagging'.", ("sector",), ("leading", "lagging", "leaders", "laggards")),
    ("heatmap", "Heatmap", "Market mood",
     "A grid of stocks coloured by today's move.",
     "Green tiles rose, red fell; deeper colour means a bigger move. Stocks are grouped by industry so you can see which groups are "
     "driving the market.",
     "Click any tile to open that stock.",
     "F1 Market › Nifty 50 heatmap.", ("sector", "breadth"), ("heat map",)),

    ("pe", "P/E ratio", "Valuation",
     "Price ÷ earnings per share: how many years of today's profit you pay for.",
     "A P/E of 25 means investors pay ₹25 for every ₹1 of yearly profit. Trailing P/E uses the last 12 months of profit.",
     "Compare with peers and the company's own history, not with a fixed number. A high P/E is fine if profits grow fast; a very low "
     "P/E can mean trouble. Loss-making companies have no meaningful P/E.",
     "F5 Stock › Company › Valuation and Peers.", ("forward_pe", "eps", "peg", "peers"),
     ("p/e", "pe ratio", "price to earnings", "trailing pe", "price earnings")),
    ("forward_pe", "Forward P/E", "Valuation",
     "P/E using analysts' estimate of next year's earnings.",
     "If forward P/E is lower than trailing P/E, analysts expect profits to grow.",
     "Estimates can be wrong; treat forward numbers with caution.",
     "F5 Stock › Company › Valuation.", ("pe", "eps"), ("fwd p/e", "forward pe")),
    ("eps", "EPS", "Valuation",
     "Earnings per share: net profit divided by the number of shares.",
     "EPS is the profit belonging to each share. Growing EPS over years is one of the strongest drivers of a rising share price.",
     "", "F5 Stock › Company › EPS (TTM).", ("pe", "growth"), ("eps (ttm)", "earnings per share", "ttm", "earnings")),
    ("pb", "P/B and book value", "Valuation",
     "Price ÷ book value per share. Book value is assets minus liabilities.",
     "P/B is most useful for banks and asset-heavy businesses. P/B of 1 means you pay exactly what the company's net assets are worth "
     "on paper.",
     "Banks often trade between 1 and 4 times book; high-quality consumer and IT firms can trade far higher.",
     "F5 Stock › Company › P/B, Book value.", ("pe", "roe"), ("p/b", "price to book", "book value", "pbv")),
    ("ev_ebitda", "EV/EBITDA", "Valuation",
     "Company value including debt, divided by operating profit.",
     "EV (enterprise value) is market cap plus debt minus cash. EBITDA is profit before interest, tax, depreciation and amortisation. "
     "It lets you compare companies with different debt levels.",
     "Lower is cheaper; compare within the same industry.",
     "F5 Stock › Company › Valuation.", ("pe", "debt_equity"), ("ev/ebitda", "ebitda", "enterprise value")),
    ("peg", "PEG ratio", "Valuation",
     "P/E divided by the earnings growth rate.",
     "PEG adjusts P/E for growth. A P/E of 30 with 30% growth gives PEG 1.",
     "Around 1 or below can mean growth is fairly priced; well above 2 is expensive for the growth.",
     "F5 Stock › Company › PEG.", ("pe", "growth"), ("peg",)),
    ("ps", "P/S ratio", "Valuation",
     "Market cap divided by yearly revenue.",
     "Useful for young or low-profit companies where P/E doesn't work.",
     "", "F5 Stock › Company › P/S.", ("pe",), ("p/s", "price to sales")),
    ("dividend_yield", "Dividend yield", "Valuation",
     "Yearly dividend as a % of the share price.",
     "A ₹1,000 share paying ₹30 a year yields 3%.",
     "1% to 4% is common. A very high yield can mean the price fell because the dividend may be cut.",
     "F5 Stock › Company › Div yield.", ("dividend", "payout"), ("div yield", "yield")),
    ("payout", "Payout ratio", "Valuation",
     "The share of profit paid out as dividends.",
     "A company paying 40% of profit as dividend keeps 60% to reinvest.",
     "Payouts above 100% can't last unless profits rise.",
     "F5 Stock › Company › Payout.", ("dividend_yield",), ("payout ratio",)),
    ("analyst_target", "Analyst target and rating", "Valuation",
     "Where professional analysts expect the price to be in about a year.",
     "tiberius shows the average target, the range from lowest to highest, the number of analysts and the overall recommendation.",
     "Targets are opinions and are often revised after the price moves. A wide range means analysts disagree.",
     "F5 Stock › Company › Analysts.", ("pe",), ("analysts", "target", "price target", "recommendation", "rating")),
    ("peers", "Peers", "Valuation",
     "Similar companies in the same industry.",
     "Comparing P/E, returns and growth with peers tells you whether a stock is cheap or expensive relative to its group.",
     "Use the 'compare' command to put two or three stocks side by side.",
     "F5 Stock › Company › Peers.", ("pe", "sector"), ("peer", "competitors")),

    ("roe", "ROE", "Company health",
     "Return on equity: profit as a % of shareholders' money.",
     "ROE shows how well management turns shareholder capital into profit.",
     "Above 15% is good, above 20% excellent if debt is low. High ROE driven by heavy debt is riskier.",
     "F5 Stock › Company › Financials.", ("roa", "debt_equity", "margins"), ("roe", "return on equity")),
    ("roa", "ROA", "Company health",
     "Return on assets: profit as a % of everything the company owns.",
     "Useful for banks, where 1% to 2% ROA is considered good.",
     "", "F5 Stock › Company › Financials.", ("roe",), ("return on assets",)),
    ("margins", "Operating and net margin", "Company health",
     "How much of each rupee of sales becomes profit.",
     "Operating margin is profit from the core business before interest and tax. Net margin is the final profit after everything.",
     "Compare with peers; stable or rising margins signal pricing power.",
     "F5 Stock › Company › Op margin, Net margin.", ("roe", "growth"),
     ("op margin", "net margin", "operating margin", "profit margin", "margin")),
    ("growth", "Revenue and EPS growth", "Company health",
     "How fast sales and profit per share are rising, year on year.",
     "Long-term share prices follow earnings growth. Revenue growth shows demand; EPS growth shows whether it turns into profit.",
     "Consistent double-digit growth over several years is what long-term investors look for.",
     "F5 Stock › Company › Rev growth, EPS growth.", ("eps", "peg"), ("rev growth", "eps growth", "revenue growth", "earnings growth")),
    ("debt_equity", "Debt to equity", "Company health",
     "Borrowings compared with shareholders' money.",
     "It measures how much a company relies on loans. Debt magnifies profits in good times and losses in bad times.",
     "Under 0.5 is comfortable for most non-financial companies; above 1.5 deserves a closer look. Not meaningful for banks.",
     "F5 Stock › Company › Debt/Equity.", ("current_ratio", "roe", "free_cash_flow"), ("debt/equity", "d/e", "debt", "leverage")),
    ("current_ratio", "Current ratio", "Company health",
     "Short-term assets ÷ short-term liabilities.",
     "It shows whether the company can pay bills due in the next year.",
     "Above 1 is generally safe.", "F5 Stock › Company › Current ratio.", ("debt_equity",), ("current ratio", "liquidity ratio")),
    ("free_cash_flow", "Free cash flow", "Company health",
     "Cash left after running the business and investing in it.",
     "Profit can be shaped by accounting; free cash flow is harder to fake. It funds dividends, buybacks and debt repayment.",
     "Positive and growing free cash flow is a strong quality signal.",
     "F5 Stock › Company › Free cash flow, Cash.", ("debt_equity",), ("fcf", "free cash flow", "cash")),
    ("ownership", "Institutional and insider holding", "Company health",
     "The share of a company owned by funds and by insiders.",
     "Insiders include promoters (founders or parent groups) and management. In India, promoter holding and whether promoters have "
     "pledged shares are watched closely. High institutional holding means professional investors are involved.",
     "Falling promoter holding or rising pledges can be a warning.",
     "F5 Stock › Company › Institutions, Insiders.", (), ("institutions", "insiders", "promoter", "promoters", "holding")),
    ("results", "Quarterly results", "Company health",
     "The company's financial report every three months.",
     "Listed Indian companies publish results each quarter. Prices often move sharply on results day when profits beat or miss "
     "expectations.",
     "Avoid opening new short-term trades just before results unless you accept that risk.",
     "F5 Stock › Company › Events › Next results.", ("eps", "growth"), ("next results", "earnings date", "quarterly")),

    ("trend", "Trend", "Technicals",
     "The general direction of the price over time.",
     "An uptrend makes higher highs and higher lows; a downtrend makes lower highs and lower lows. tiberius labels the trend from where "
     "the price sits against its moving averages.",
     "'The trend is your friend': buying in uptrends works more often than catching falling stocks.",
     "F5 Stock › Chart › Trend.", ("sma", "support_resistance"), ("uptrend", "downtrend", "sideways")),
    ("sma", "Moving average (SMA, EMA, DMA)", "Technicals",
     "The average closing price over the last N days, updated daily.",
     "A 20-day SMA averages the last 20 closes. EMA gives more weight to recent days so it reacts faster. 'DMA' means daily moving "
     "average. The 200-day average is the classic long-term trend line.",
     "Price above a rising 200-day average = long-term uptrend. The % next to each average shows how far the price is above or below "
     "it.",
     "F5 Stock › Chart › SMA 20 / 50 / 200, EMA 12 / 26.", ("trend", "golden_cross", "dma_breadth"),
     ("sma 20", "sma 50", "sma 200", "ema 12", "ema 26", "ema", "moving average", "200 dma", "50 dma", "sma20", "sma50", "sma200")),
    ("golden_cross", "Golden cross / death cross", "Technicals",
     "When the 50-day average crosses above (golden) or below (death) the 200-day.",
     "These crossovers mark big trend changes. They are slow signals and confirm a trend rather than predict it.",
     "", "F5 Stock › Chart › SMA 50 vs SMA 200.", ("sma",), ("golden cross", "death cross")),
    ("rsi", "RSI", "Technicals",
     "Relative Strength Index: momentum on a 0 to 100 scale.",
     "RSI 14 compares the size of up days with down days over the last 14 sessions.",
     "Above 70 overbought (strong, but may pause), below 30 oversold (weak, may bounce). 50 to 70 is healthy strength. In strong "
     "trends RSI can stay overbought for weeks.",
     "F5 Stock › Chart › RSI 14.", ("macd", "momentum"), ("rsi 14", "rsi14", "relative strength index")),
    ("macd", "MACD", "Technicals",
     "A momentum indicator built from two moving averages.",
     "MACD is the 12-day EMA minus the 26-day EMA. The signal line is a 9-day average of MACD. MACD above its signal is labelled "
     "bullish, below it bearish.",
     "Crossovers are more meaningful when they agree with the bigger trend.",
     "F5 Stock › Chart › MACD.", ("rsi", "sma"), ("macd signal",)),
    ("bollinger", "Bollinger bands", "Technicals",
     "A band two standard deviations above and below the 20-day average.",
     "About 95% of closes fall inside the bands in normal conditions. Bands widen when volatility rises and squeeze when it falls.",
     "A squeeze often comes before a big move. Touching the upper band in an uptrend is normal, not an automatic sell.",
     "F5 Stock › Chart › BB band.", ("volatility", "sma"), ("bb", "bb band", "bands", "bollinger bands")),
    ("atr", "ATR", "Technicals",
     "Average True Range: how much a stock typically moves in a day.",
     "ATR 14 averages the daily range over 14 days, including gaps. The % figure is ATR divided by price.",
     "Use it to set stops: a stop tighter than one ATR will often be hit by normal noise.",
     "F5 Stock › Chart › ATR 14.", ("stop_loss", "volatility"), ("atr 14", "atr14", "average true range")),
    ("pivots", "Pivot points (S1-S3, R1-R3)", "Technicals",
     "Support and resistance levels calculated from yesterday's high, low and close.",
     "The pivot is the average of yesterday's high, low and close. S1 to S3 are support levels below it, R1 to R3 resistance above. "
     "Many intraday traders watch them, which is partly why they work.",
     "Above the pivot = bullish tone for the day; below = bearish.",
     "F5 Stock › Chart › pivot row.", ("support_resistance", "intraday"), ("pivot", "s1", "s2", "s3", "r1", "r2", "r3", "pivot points")),
    ("support_resistance", "Support and resistance", "Technicals",
     "Price zones where buying (support) or selling (resistance) has appeared before.",
     "Support is a floor where buyers stepped in; resistance is a ceiling where sellers did. Once broken, old resistance often becomes "
     "new support.",
     "", "F5 Stock pivots; F2 Advisor entries and stops.", ("pivots", "breakout"), ("support", "resistance", "walls")),
    ("breakout", "Breakout / breakdown", "Technicals",
     "When the price moves above resistance (breakout) or below support (breakdown).",
     "Breakouts on high volume suggest a new move is starting. Failed breakouts that slip back are common, which is why every idea has "
     "a stop.",
     "", "F2 Advisor setups.", ("support_resistance", "rel_volume", "opening_range"), ("breakouts", "breakdown", "setup", "setups")),
    ("opening_range", "Opening range", "Technicals",
     "The high and low of the first 15 minutes of trading.",
     "An opening-range breakout (ORB) buys when price clears the first 15-minute high, with a stop near the low.",
     "", "F2 Advisor › Intraday.", ("breakout", "vwap", "intraday"), ("orb", "opening range breakout", "or high")),
    ("relative_strength", "Relative strength", "Technicals",
     "How a stock performs compared with the market.",
     "If Nifty is up 0.4% and a stock is up 2.1%, its relative strength is +1.7 points. Leaders tend to keep leading for a while.",
     "Not the same as RSI.",
     "F2 Advisor idea reasons.", ("rsi", "momentum"), ("rs", "vs nifty")),
    ("momentum", "Momentum", "Technicals",
     "The tendency of strong stocks to keep rising and weak ones to keep falling, for a while.",
     "Momentum is one of the most studied effects in markets. tiberius's model uses 1-week to 6-month returns as momentum features.",
     "", "F2 Advisor; tiberius AI model.", ("rsi", "relative_strength"), ()),

    ("horizons", "Holding periods", "Trading",
     "Intraday, swing, positional and long-term investing.",
     "Intraday: buy and sell the same day. Swing: a few days to two weeks. Positional: weeks to a few months. Long term: years. Each "
     "needs a different approach, and tiberius's advisor has a tab for each (keys i, s, p, l on F2).",
     "Beginners usually do best starting with long-term investing and small swing trades, not intraday.",
     "F2 Advisor.", ("intraday", "stop_loss", "core_satellite"),
     ("holding period", "swing", "positional", "long term", "longterm", "horizon")),
    ("intraday", "Intraday trading", "Trading",
     "Buying and selling within the same session.",
     "Intraday positions must be closed before the market shuts; brokers auto square-off open positions around 3:15 to 3:20 pm. "
     "It needs fast decisions and strict stops, and most beginners lose money at it.",
     "If you try it, risk a tiny amount per trade and stop after a set daily loss.",
     "F2 Advisor › Intraday (key i).", ("square_off", "vwap", "stop_loss"), ("day trading", "mis")),
    ("square_off", "Square off", "Trading",
     "Closing a position by doing the opposite trade.",
     "If you bought, you square off by selling; if you sold short, by buying back.",
     "", "", ("intraday", "long_short"), ("square-off", "squared off")),
    ("long_short", "Long and short", "Trading",
     "Long = bought, hoping it rises. Short = sold first, hoping to buy back lower.",
     "In India, short selling shares is possible intraday, or longer using futures. Shorts can lose more than you put in if the price "
     "keeps rising.",
     "", "F2 Advisor Side column: Buy or Sell.", ("intraday", "futures"), ("long", "short", "side", "buy", "sell")),
    ("entry", "Entry / trigger", "Trading",
     "The price at which a trade idea says to buy (or sell short).",
     "'Buy above 5,412' means wait until the price trades above 5,412. If it never gets there, there is no trade.",
     "Never chase far beyond the entry; the risk-reward gets worse.",
     "F2 Advisor › Entry.", ("stop_loss", "target"), ("trigger", "buy above", "entry price")),
    ("stop_loss", "Stop loss", "Trading",
     "The price where you exit to cap a loss.",
     "A stop turns an unknown loss into a planned one. Decide it before you enter, place it, and don't move it further away.",
     "The difference between entry and stop is your risk per share.",
     "F2 Advisor › Stop.", ("risk_reward", "position_size", "atr"), ("stop", "sl", "stoploss", "stop-loss")),
    ("target", "Target", "Trading",
     "The price where the idea expects to take profit.",
     "Many traders sell part at target 1 and move the stop to entry, then let the rest run to target 2.",
     "", "F2 Advisor › Targets.", ("risk_reward", "stop_loss"), ("targets", "t1", "t2", "take profit")),
    ("risk_reward", "Risk:reward (R:R)", "Trading",
     "Potential profit compared with potential loss.",
     "If you risk ₹50 per share (entry to stop) to make ₹100 (entry to target), R:R is 2.0.",
     "Aim for 1.5 or more. With R:R of 2 you can be right only 40% of the time and still make money.",
     "F2 Advisor › R:R column.", ("stop_loss", "target"), ("r:r", "rr", "risk reward", "reward to risk")),
    ("position_size", "Position size and risk per trade", "Trading",
     "How many shares to buy so a stop-out loses only a set % of capital.",
     "tiberius sizes each idea so hitting the stop costs about your 'risk %' of capital (1% by default). Quantity = (capital × risk %) "
     "÷ (entry - stop).",
     "Risking 0.5% to 1% per trade means a string of losses won't wipe you out.",
     "F2 Advisor › Qty and Capital; press e to change capital and risk.", ("stop_loss", "exposure"),
     ("qty", "quantity", "risk per trade", "risk %", "sizing", "position sizing")),
    ("exposure", "Exposure and slots", "Trading",
     "How much money is in trades and how many positions are open.",
     "tiberius limits the number of positions in weak markets ('slots') and shows the total capital and total risk if you took every "
     "listed idea.",
     "", "F2 Advisor header.", ("position_size", "regime"), ("slots", "capital deployed", "total risk", "capital")),
    ("core_satellite", "Core and satellite", "Trading",
     "A long-term plan: a big core in index funds plus a few chosen stocks.",
     "The core (for example a Nifty 50 index fund) gives broad, cheap market returns. The satellite is a smaller share in individual "
     "stocks you research. tiberius's long-term tab suggests the split for your risk appetite.",
     "", "F2 Advisor › Long term (key l).", ("index_fund", "diversification"), ("core", "satellite", "core-satellite")),
    ("slippage", "Slippage", "Trading",
     "The difference between the price you expected and the price you got.",
     "Market orders in thinly traded stocks can fill well away from the last price. Limit orders avoid this at the risk of not "
     "filling.",
     "", "", ("liquidity", "order_book"), ("market order", "limit order")),
    ("averaging_down", "Averaging down", "Trading",
     "Buying more of a falling stock to lower your average price.",
     "It can work for quality long-term holdings bought in planned instalments, but in trades it turns small losses into big ones.",
     "Never average down on a trade that has hit its stop.",
     "", ("stop_loss", "sip"), ("average down",)),
    ("watchlist", "Watchlist", "Trading",
     "Your personal list of stocks to follow.",
     "tiberius streams live prices for watchlist stocks. Add with 'add TCS' or w on a stock page; remove with 'rm TCS'.",
     "", "F3 Charts › Watchlist.", (), ("watch list",)),

    ("fno", "F&O (derivatives)", "Derivatives",
     "Futures and options: contracts whose value comes from a stock or index.",
     "Derivatives let traders bet on price moves with leverage or hedge positions. SEBI studies have found most individual F&O traders "
     "lose money.",
     "Learn the basics, but avoid trading F&O until you are experienced.",
     "F1 Market pulse shows Nifty options data.", ("futures", "options", "lot_size"), ("f&o", "derivatives", "fo")),
    ("futures", "Futures", "Derivatives",
     "An agreement to buy or sell at a set price on a future date.",
     "Futures move almost one-for-one with the underlying but need only a margin deposit, so gains and losses are magnified.",
     "", "", ("fno", "lot_size"), ("future",)),
    ("options", "Options, calls and puts", "Derivatives",
     "The right, not the obligation, to buy (call) or sell (put) at a set strike price.",
     "Buyers pay a premium. A call gains when the price rises above the strike; a put gains when it falls below. Options expire on "
     "set dates and lose value as expiry nears.",
     "", "F1 Market pulse (PCR, max pain, IV).", ("pcr", "open_interest", "iv", "max_pain"),
     ("option", "call", "put", "calls", "puts", "strike", "premium", "expiry", "ce", "pe option")),
    ("lot_size", "Lot size", "Derivatives",
     "The fixed number of shares in one F&O contract.",
     "You can't buy one Nifty option; you buy one lot, set by the exchange.",
     "", "", ("fno",), ("lot", "lots")),
    ("open_interest", "Open interest (OI)", "Derivatives",
     "The number of option or futures contracts still open.",
     "OI shows where traders have positions. Strikes with very high call OI often act as resistance ('call wall'); high put OI as "
     "support ('put wall').",
     "", "F1 Market pulse › Walls.", ("pcr", "max_pain", "options"), ("oi", "call wall", "put wall", "walls")),
    ("pcr", "PCR (put-call ratio)", "Derivatives",
     "Open interest in puts ÷ open interest in calls.",
     "In India, option sellers dominate, so a high PCR usually means traders are writing puts, betting the market holds up.",
     "Roughly: under 0.7 call-heavy and bearish, 0.7 to 1.3 balanced, above 1.3 put-heavy, often read as support but sometimes "
     "over-optimistic.",
     "F1 Market › Market pulse › PCR.", ("open_interest", "options", "max_pain"), ("put call ratio", "put-call ratio")),
    ("max_pain", "Max pain", "Derivatives",
     "The expiry price at which option buyers would lose the most.",
     "Some traders believe the index drifts toward max pain near expiry because option writers are large. Treat it as a weak hint.",
     "", "F1 Market › Market pulse › Max pain.", ("pcr", "options"), ("max pain",)),
    ("iv", "Implied volatility (IV)", "Derivatives",
     "The yearly volatility the option market is pricing in.",
     "High IV means options are expensive because traders expect big moves. ATM IV is the IV of the at-the-money strike.",
     "", "F1 Market › Market pulse › ATM IV.", ("india_vix", "expected_range"), ("atm iv", "implied volatility")),
    ("expected_range", "Expected range (1σ)", "Derivatives",
     "The band the Nifty is likely to stay within until expiry, about two times in three.",
     "Calculated from ATM IV and days left. 1σ (one standard deviation) covers roughly 68% of outcomes.",
     "", "F1 Market › Market pulse › 1σ range.", ("iv", "volatility"), ("1σ range", "1 sigma", "sigma", "expected move")),

    ("volatility", "Volatility", "Risk",
     "How much a price swings up and down.",
     "tiberius shows annualised volatility from the last year of daily returns. A stock with 30% volatility swings much more than one "
     "with 15%.",
     "Large caps are often 15% to 30%; small caps often 35% or more. Size positions smaller in more volatile stocks.",
     "F5 Stock › Risk › Volatility 1Y.", ("beta", "drawdown", "atr"), ("volatility 1y", "vol", "std dev", "standard deviation")),
    ("beta", "Beta", "Risk",
     "How much a stock tends to move when the market moves.",
     "Beta 1 moves with the market; 1.5 tends to move 50% more; 0.6 moves less.",
     "High-beta stocks shine in rallies and hurt in falls.",
     "F5 Stock › Risk › Beta.", ("volatility",), ()),
    ("drawdown", "Drawdown", "Risk",
     "The fall from a peak to a later low, in %.",
     "Max drawdown over a year is the worst peak-to-trough fall. It shows the pain a holder had to sit through.",
     "A 50% drawdown needs a 100% gain to recover, which is why limiting losses matters.",
     "F5 Stock › Risk › Max drawdown 1Y, From 52W high.", ("volatility", "stop_loss"),
     ("max drawdown", "max drawdown 1y", "drawdowns")),
    ("diversification", "Diversification", "Risk",
     "Spreading money across stocks and sectors so one failure doesn't sink you.",
     "Owning 10 to 20 stocks from different sectors, or an index fund, removes most single-company risk.",
     "Ten stocks in one sector is not diversified.",
     "", ("correlation", "index_fund"), ("diversify",)),
    ("correlation", "Correlation", "Risk",
     "How closely two prices move together, from -1 to +1.",
     "Highly correlated holdings rise and fall together, so they add less diversification. tiberius avoids picking long-term stocks "
     "that move too closely together.",
     "", "", ("diversification",), ()),
    ("liquidity", "Liquidity", "Risk",
     "How easily you can buy or sell without moving the price.",
     "Liquid stocks trade crores of rupees a day with tight spreads. Illiquid ones may trap you when you need to sell.",
     "", "F5 Stock › Quote › Traded value, Order book.", ("turnover", "order_book", "circuit"), ("illiquid", "liquid")),
    ("cagr", "CAGR", "Risk",
     "Compound annual growth rate: the steady yearly return that turns a start value into an end value.",
     "Doubling in 5 years is a CAGR of about 14.9%, not 20%, because returns compound.",
     "", "F5 Stock › Returns (3Y, 5Y); calculators in tiberius AI.", ("compounding", "sip"), ("annualised return", "annual return")),
    ("compounding", "Compounding", "Risk",
     "Earning returns on your past returns.",
     "₹1 lakh growing 12% a year becomes about ₹3.1 lakh in 10 years and about ₹9.6 lakh in 20. Time is the biggest ingredient.",
     "", "", ("cagr", "sip"), ("compound interest",)),
    ("returns", "Returns (1W to 5Y)", "Risk",
     "How much the price changed over each period.",
     "tiberius shows price returns for 1 week up to 5 years. They exclude dividends.",
     "Look at several periods: a stock up 80% in a year but down 10% this month may be cooling off.",
     "F5 Stock › Quote › Returns.", ("cagr", "momentum"), ("1w", "1m", "3m", "6m", "1y", "3y", "5y", "return")),

    ("quant_model", "tiberius quant model", "tiberius AI",
     "A model trained on years of NSE prices that ranks stocks for the next 5, 10 and 20 trading days.",
     "It reads 10 features per stock (momentum, RSI, trend, volatility, volume, drawdown) and learns which combinations tended to beat "
     "other stocks. It is only allowed to influence advice after proving an edge on data it hadn't seen.",
     "The model ranks stocks against each other; it does not predict whether the whole market rises.",
     "F2 Advisor header › Quant model.", ("edge", "confidence", "momentum"), ("model", "ai model", "trained model", "quant")),
    ("edge", "Edge, rank IC and t-stat", "tiberius AI",
     "The model's report card: is its ranking better than chance?",
     "Rank IC measures how well the model's ranking matched what actually happened (0 = random). The t-stat checks whether that is "
     "bigger than luck; 2 or more is the usual bar. Verdicts: edge, weak edge, no edge, or not enough history.",
     "Without an edge, tiberius says 'hold, no new positions' from the model and relies on its other analysis.",
     "F2 Advisor header › Quant model.", ("quant_model", "hit_rate"), ("rank ic", "ic", "t-stat", "t stat", "verdict", "weak edge")),
    ("hit_rate", "Hit rate", "tiberius AI",
     "How often the model's top pick beat the average stock.",
     "50% is a coin flip. Small edges above 50% can add up over many decisions, but no model is right every time.",
     "", "F2 Advisor header › Quant model.", ("edge",), ("hit", "win rate")),
    ("confidence", "Confidence score", "tiberius AI",
     "tiberius's 0 to 100 rating of how well an idea's signals line up.",
     "It combines strength versus the market, volume, trend and the market regime. It is a ranking aid, not a probability of profit.",
     "Prefer ideas above 60, and still use the stop.",
     "F2 Advisor › Conf column.", ("regime", "relative_strength"), ("conf",)),
    ("explain_mode", "Explain mode", "tiberius AI",
     "Press x to add plain-English readings to every panel.",
     "With explain mode on, the market board, stock page and advisor show one-line readings of what the numbers mean right now. Click "
     "any label (like P/E or PCR) to see its definition.",
     "", "Press x anywhere.", ("stock",), ("explain", "plain english")),
]

TERMS: dict[str, Term] = {}
for _row in _RAW:
    _t = Term(*_row)
    TERMS[_t.key] = _t

_ALIASES: dict[str, str] = {}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9%/:&σ<>+.\- ]", " ", str(text).lower())).strip()


for _t in TERMS.values():
    for _name in (_t.key, _t.key.replace("_", " "), _t.name, *_t.name.split(" / "), *_t.aliases):
        _ALIASES.setdefault(_norm(_name), _t.key)
    _paren = re.sub(r"\s*\(.*\)", "", _t.name)
    _ALIASES.setdefault(_norm(_paren), _t.key)


def lookup(label: str | None) -> str | None:
    if not label:
        return None
    norm = _norm(label)
    if norm in _ALIASES:
        return _ALIASES[norm]
    stripped = re.sub(r"\s*\(.*\)", "", norm).strip()
    return _ALIASES.get(stripped)


def get(key: str | None) -> Term | None:
    return TERMS.get(key or "")


_QUESTION = re.compile(r"^(?:what(?:'s| is| are| does)?|whats|define|meaning of|explain|tell me about)\s+(?:an?\s+|the\s+)?(.+?)"
                       r"(?:\s+mean|\s+means|\s+stand for)?\s*\??$")


def match_question(text: str) -> str | None:
    norm = _norm(text).rstrip("?").strip()
    hit = _QUESTION.match(norm)
    if not hit:
        return None
    subject = hit.group(1).strip()
    subject = re.sub(r"\s+(?:in|on)\s+(?:the\s+)?(?:stock\s+)?market$", "", subject)
    subject = re.sub(r"\s+ratio$", "", subject) if lookup(subject) is None else subject
    return lookup(subject)


def search(query: str, limit: int = 60) -> list[Term]:
    q = _norm(query)
    if not q:
        return list(TERMS.values())
    scored = []
    for t in TERMS.values():
        names = [_norm(t.name), _norm(t.key.replace("_", " ")), *(_norm(a) for a in t.aliases)]
        if any(n == q for n in names):
            score = 0
        elif any(n.startswith(q) for n in names):
            score = 1
        elif any(q in n for n in names):
            score = 2
        elif q in _norm(t.short):
            score = 3
        elif q in _norm(t.body):
            score = 4
        else:
            continue
        scored.append((score, t.name, t))
    return [t for _, _, t in sorted(scored, key=lambda s: (s[0], s[1]))][:limit]


def by_category() -> list[tuple[str, list[Term]]]:
    return [(cat, [t for t in TERMS.values() if t.cat == cat]) for cat in CATEGORIES]
