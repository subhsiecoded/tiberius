# tiberius terminal

tiberius in your terminal: a live market monitor, full stock pages, the advisor desk, charts and tiberius AI, streaming in real time just like the website. It runs in Windows Terminal, PowerShell, cmd, macOS Terminal, iTerm and any Linux terminal.

## Install

Windows (PowerShell):

```powershell
irm https://tiberius.vercel.app/terminal/install.ps1 | iex
```

Windows (cmd):

```bat
powershell -ExecutionPolicy Bypass -c "irm https://tiberius.vercel.app/terminal/install.ps1 | iex"
```

macOS and Linux:

```bash
curl -fsSL https://tiberius.vercel.app/terminal/install.sh | sh
```

The installer sets up an isolated Python if you don't have one, checks the package's SHA-256 against the site and adds a `tiberius` command. Open a new terminal window and run:

```bash
tiberius
```

To update, run the same install command again.

## Sign in

tiberius asks for the same access code the website uses. Open the latest tiberius email, copy the code and paste it into the box (dashes and spaces are fine, and you can paste the whole email line). Press Ctrl+E to have a fresh code emailed. If the site has an authenticator code turned on, a second box appears for it.

Your session lasts as long as a website session and is stored only on your computer: encrypted with your Windows account (DPAPI) on Windows, and readable only by you elsewhere. Every sign-in sends an alert email that names the terminal app. `tiberius logout` signs out and deletes it.

## Views

| Key | View |
|---|---|
| F1 | Market: indices with day ranges, market pulse (regime, breadth, 52-week highs and lows, PCR, max pain, option walls, FII/DII flows), sectors and Nifty 500 industries, Nifty 50 heatmap, movers, world markets and news. Prices flash green or red as they tick |
| F2 | Advisor: the whole-market read, the quant model's report card, and trade ideas for intraday, swing, positional and long term, each tracked live against its entry, stop and targets, with a plain-English trade plan |
| F3 | Charts: watchlist, price chart with volume, live quote with market depth |
| F4 | tiberius AI chat, with the steps it took while it thinks |
| F5 | Stock: the full page for a stock (see below) |
| F6 | Learn: the full stock market course (12 modules, 69 lessons, quizzes) and a searchable glossary of every term |
| F7 | Functions: ALL listed stocks live, TOP stories, morning BRIEF, news TRENDS, company news (CN), COMP compare, BT backtest, PORT portfolio risk, ALRT alerts |
| x | Explain mode: a plain-English reading on every panel |
| Ctrl+P | Find anything: views, actions, lessons, terms and stocks |
| [ ] | Previous / next view |
| / | Command bar (Esc returns to the view) |
| ? | Help |
| Ctrl+R | Refresh everything |
| Ctrl+Q | Quit |

Type any stock (`RELIANCE`, `TCS`, `HDFCBANK`) or click its name anywhere on the board to open its full page: live price, day and 52-week ranges, quote and order book, returns from 1 day to 5 years, risk, chart for 1D 5D 1M 6M 1Y 5Y (keys 1 to 6) with volume, technicals (trend, RSI, MACD, moving averages, ATR, Bollinger bands, pivot levels), valuation, financials, analyst targets, results and dividend dates, industry peers, news and a company profile. An "In plain English" block sums the stock up: trend, momentum, valuation against peers, quality, debt, risk, income and analyst views. On that page `w` adds it to your watchlist, `a` asks tiberius AI for a full analysis, `c` opens it in Charts, `v` compares it with its closest peers, and `,` `.` step through your watchlist.

Click any label (P/E, RSI, PCR, VWAP...) anywhere to see what it means.

In Learn, `n` and `b` move to the next and previous lesson, `m` jumps to the next module, `1` to `4` answer the quiz, `r` retakes it, `s` searches lessons and terms and `g` opens the glossary. Your progress and quiz scores are saved, and the same course is on the website at /learn (type `learn` or `define vwap` in its command bar).

The course runs from what a share is to options Greeks and portfolio construction:

| Module | Covers |
|---|---|
| 1 Foundations | Shares, IPOs, who runs the market, how an order travels, market hours, indices |
| 2 Prices, orders and costs | Order book, order types, quotes, every charge and tax, corporate actions |
| 3 Market mood and the economy | Bull and bear, breadth, FII and DII flows, rates, inflation, rupee, global cues, sectors |
| 4 Reading a company | Income statement, balance sheet, cash flow, ratios, results season |
| 5 Valuation | P/E and PEG, other multiples, DCF, peers, moats and governance |
| 6 and 7 Technical analysis | Trends, support and resistance, volume, moving averages, patterns, RSI, MACD, ATR, VWAP, rules-based setups |
| 8 Trading | Trade plans, position sizing, expectancy, psychology, leverage |
| 9 Derivatives | Futures, options, Greeks, the option chain, strategies, expiry |
| 10 Investing | Styles, mutual funds and ETFs, SIPs and XIRR, allocation, risk, tax |
| 11 Advanced | Microstructure, factors, backtesting traps, event-driven trades, IPOs, scams, bonds, gold and REITs |
| 12 Putting it together | A daily routine, a full stock analysis, portfolio review, judging any tip, your own process |

## Functions (F7)

Type a function in the function bar (F8 jumps there, Esc leaves it) or in the main command bar:

| Function | What it does |
|---|---|
| `TOP` / `TOP 6h` | The biggest market stories, grouped across Indian business publishers and ranked by how widely they are covered |
| `BRIEF` | Morning brief: indices, global cues, FII and DII flows, Nifty options positioning, what to watch, stories, IPOs |
| `TRENDS` | Which Nifty 500 companies and topics are most in the news, against before, with a word-based headline tone |
| `CN HDFCBANK` | Latest stories about one company |
| `COMP TCS INFY WIPRO 1y` | Up to six symbols rebased to 100: return, CAGR, volatility, max drawdown, correlation |
| `BT RELIANCE sma 20 50 5y cost 0.1` | Backtest `sma`, `ema`, `rsi`, `breakout`, `macd` or `buyhold` on daily prices with costs, against buy and hold |
| `PORT`, `PORT ADD HDFCBANK 20 1650`, `PORT DEL HDFCBANK` | Portfolio P&L, weights, sectors, beta, volatility, historical VaR, stress tests, risk contribution, correlation |
| `ALRT TCS above 4200`, `ALRT ITC move 3`, `ALRT DEL 2` | Alerts checked every 15 seconds while tiberius runs; you get a notification and a bell |

| `ALL`, `ALL gainers`, `ALL tata` | Live prices for every listed stock, by traded value, movers, volume or name |

### Charts

Point at a chart to read the time, open, high, low, close and volume of any bar. Drag to move through history and use the wheel to zoom at the pointer. On the keyboard, `←` `→` move the crosshair, `+` `-` zoom, `0` resets and `k` switches between a line and candles. The last bar moves with every tick.

### Font

`py -m tiberius_terminal font` installs tiberius Mono for your account (rupee sign, chart dots and session meter drawn to fit the grid). On Windows it also adds a ready-made tiberius profile to Windows Terminal. `py -m tiberius_terminal font --remove` undoes both.

Click a headline to open the story in your browser, or a company to open its page. `theme terminal` switches to an all-amber look (`theme classic` switches back); restart to recolour every panel. Holdings, alerts and the theme are saved only on this computer.

On the advisor desk: `i` `s` `p` `l` switch the holding period, `b` shows the best ideas across all four, `o` changes the sort, `f` shows buys or sells only, `m` explains how the scan picked them, `e` edits capital and risk, `r` rescans, Enter opens the idea's chart, `d` its full stock page, `w` adds it to your watchlist and `a` asks tiberius AI about it.

## Commands

| Command | Effect |
|---|---|
| `RELIANCE` | Open a stock's full page (a bare ticker works) |
| `what is P/E?` / `define vwap` | Explain a term |
| `compare TCS INFY HCLTECH` | Side-by-side comparison with a plain-English verdict |
| `best` | Best advisor ideas across all holding periods |
| `explain` / `learn` | Toggle explain mode / open Learn |
| `chart TCS` | Chart a stock in the Charts view |
| `add TCS INFY` / `rm TCS` | Edit the watchlist |
| `interval 5m` | Chart resolution: 1m 5m 15m 1h 1d 1w |
| `search tata` / `india reliance` | Find a ticker |
| `india-movers gainers` | NSE-wide screener |
| `news` / `ipo` / `movers gainers` | Side panel views |
| `ask <question>` or just type a question | tiberius AI |
| `briefing` | Today's market briefing |
| `board` / `advisor` / `chart` / `stock TCS` | Switch views |
| `desk capital=2L risk=1 positions=5` | Advisor capital and risk |
| `profile amount=2L sip=10k horizon=5 risk=medium` | Long-term investing profile for the AI |
| `logout` | Sign out of this computer |
| `quit` | Exit |

## Options

```bash
tiberius --site https://your-deployment.vercel.app
tiberius logout
tiberius where
tiberius --version
```

`TIBERIUS_SITE` sets the default site. Settings, the watchlist and the session live in `%APPDATA%\tiberius` on Windows, `~/Library/Application Support/tiberius` on macOS and `~/.config/tiberius` on Linux (`TIBERIUS_HOME` overrides it).

To run against your own backend without the website, use local mode:

```bash
tiberius --local --api http://localhost:8000 --ws ws://localhost:8000
```

`MARKET_TERMINAL_API_BASE`, `MARKET_TERMINAL_WS_BASE` and `MARKET_TERMINAL_BACKEND_TOKEN` work too.

## Develop

```bash
cd tui
pip install -e .
pip install pytest pytest-asyncio starlette uvicorn
python -m pytest -q
python main.py
```

The course lives in `learn/course/*.md`. After editing a lesson, rebuild it for both the terminal and the website (from the repo root):

```bash
python learn/build.py
```

Rebuild the installable package after changes (from the repo root):

```bash
python tui/build_release.py
```

That writes the wheel, `latest.json` and its checksum into `web/public/terminal/`, which the installers download from.

Research, not SEBI-registered investment advice.
