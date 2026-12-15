# tiberius

A FastAPI market-data engine with two clients: a keyboard-first Python Textual
TUI and a responsive Next.js website that works on desktops, tablets and phones. Both clients use the same quote,
candle, indicator, screener and live-tick APIs. Global tickers; no broker
account is required for market research.

```
backend/   FastAPI market-data engine; no database required for market data
tui/       Python Textual terminal for a local terminal emulator
web/       Next.js browser terminal (JavaScript/JSX only; no TypeScript)
api_keys.md  Provider keys: what's wired in, what's optional, and what's not used
```

## AI suggestions: `ai-suggest`

Type `ai-suggest` in either client (web or TUI) to have tiberius's learning
agent rank your watchlist - or `ai-suggest india` for the most-traded NSE
shares - and propose a risk-capped allocation. Full usage is in
`commands.md` §9a; the engine is `backend/app/services/ai_advisor.py`.

**The mechanism.** A reinforcement-learning agent in the contextual-bandit
setting. Each trading day it observes 10 causal features per instrument
(1-week/1-month/3-month/6-month momentum, RSI, trend vs. 50-day average,
short vs. long trend, volatility, volume surge, drawdown), ranks them, and
later receives the delayed reward: the realised, volatility-adjusted return
over the horizon relative to the rest of the universe.

- **Delayed rewards, no look-ahead.** A day's outcome is only learned once
  it has actually happened. A test in `backend/tests/test_ai_advisor.py`
  proves that on a pure random walk the agent finds no edge - any leak of
  future data would show up there as fake skill.
- **Walk-forward, then continual ("recursive") learning.** The first run
  replays years of history: predict -> wait -> learn. Every later run learns
  only the days completed since, so its own past suggestions become its next
  training data. Learning is order-invariant, so staged learning produces
  exactly the same model as one big batch (also tested).
- **Recency-weighted memory** (1-year half-life) so it adapts when market
  regimes change.
- **Full-information updates.** Markets reveal every instrument's outcome,
  not just the ones picked, so the agent learns from all of them and never
  has to "explore" with real money.
- **Bayesian value model with pessimistic ranking.** Closed-form ridge
  regression gives an expected reward *and* an uncertainty; suggestions are
  ranked by expected reward minus a risk-profile multiple of uncertainty.
- **Honesty gate.** It keeps an out-of-sample track record (rank IC,
  overlap-corrected t-stat, top-pick hit rate). If that record does not show
  an edge, it says so and proposes no allocation.
- **Explainable.** Every suggestion lists the feature contributions that
  drove it.
- **Tamper-evident persistence.** The model file is HMAC-signed with a key
  derived from `APP_SECRET_KEY`; an edited or swapped file is rejected.

Plainly: no model can promise market-beating returns, and this one only
sees price and volume. Treat its output as research, not advice.

Deployment notes: the first `ai-suggest` on a new universe fetches up to 5
years of daily bars per symbol (cached for an hour) and replays them, which
typically takes 5-20 seconds; later runs are much faster. On Vercel the
filesystem is read-only, so set `AI_MODEL_PATH=/tmp/tiberius_ai_model.json`
(or leave it - the model then lives in memory per instance). With Docker
Compose the model persists in the `tiberius-ai` volume.

## tiberius AI: ask in plain language

Type a question straight into the command bar - `what should I invest in
based on the last 1 year?`, `₹10k a month for 20 years at 12%`, `how do I
start investing?` - or press **Ask tiberius AI** in the web header (`ask ...`
in the TUI). There is one assistant, **tiberius AI**, with no modes to pick.
No provider name appears anywhere in the UI, in error messages or in API
responses.

### What it can answer

| Ask about | Example | Data behind it |
|---|---|---|
| What to buy | *best stocks based on the last 1 year*, *best pharma stocks for 5 years* | whole-NSE scan, 5y prices, trained quant model |
| One stock | *should I buy Reliance?*, *support and resistance for Infosys*, *who is the CEO of TCS?*, *is Zomato overvalued?*, *dividend history of ITC* | prices, chart levels (support/resistance, pivots, RSI, MACD, ATR), fundamentals (ROE, debt, margins, growth, analyst targets, results date), dividends, news |
| Today | *why is the market down today?*, *why did IT rally?*, *top gainers*, *stocks at 52-week highs* | live board, breadth, sectors, rupee/crude/gold, headlines |
| Sectors | *which sectors are leading?* | 14 NSE sector indices, 3m/6m/1y momentum and chart trend |
| Options | *Nifty option chain*, *Bank Nifty max pain*, *strategy for a sideways market* | Upstox option chain (PCR, max pain, OI walls, IV, expected range); needs `UPSTOX_ACCESS_TOKEN` |
| Mutual funds | *best flexi cap funds*, *Parag Parikh vs HDFC Flexi Cap*, *NAV of SBI Small Cap* | AMFI's active scheme list and NAV history (mfapi.in): 1/3/5/10y CAGR, volatility, worst fall |
| Your portfolio | *review my portfolio: 50 TCS, 100 HDFC Bank @ 1500, 200 ITC* | value, weights, P&L, sector mix, risk of the actual mix, concentration and overlap |
| Global | *how is the US market doing?*, *gold price*, *USD/INR*, *bitcoin* | live quotes plus what each means for India |
| Calendar | *is the market open tomorrow?* | exchange holiday list (Upstox), session times |
| Plans and maths | *₹2 lakh for 3 years, moderate risk*, *₹10k a month for 20 years* | planner and calculators |
| Concepts | *explain option greeks*, *what is STT?*, *what is GIFT Nifty?* | 60+ topic knowledge base |
| Anything else | *history of the dabbawalas* | web and encyclopedia lookup, with sources |

With a language model connected it gets the same data as tools (only the ones a
question needs, to stay inside free-tier token limits) and writes the final answer;
without one, the built-in engine answers on its own.

### How it answers - and shows its reasoning
Every question goes through the same pipeline (`backend/app/services/advisor/`),
and every step it takes is listed under the answer as **How tiberius
reasoned** - so you can check the thinking, not just the conclusion.

1. **Understands** the question (`nlu.py`): a scored reading of what you
   want (picks, one stock, a comparison, a plan, a calculation, today's
   movers, a briefing, IPOs or an explanation), plus companies (typo-tolerant:
   "relaince" → Reliance), sectors, **the period to judge by** ("based on the
   last 1 year" - not to be confused with how long you'll hold), the universe
   (whole market, large/mid/small caps, Nifty 50), how many picks, amounts
   (₹, lakh, crore, "50k a month"), horizon and risk appetite, in English or
   Hinglish ("kaunsa stock lena chahiye"). Your saved **profile** fills the
   gaps. 170 real-world questions in `tests/advisor_eval_cases.py` are
   checked on every test run.
2. **Researches** (`market_scan.py`, `engine.py`). For "what should I buy" it
   scans **every NSE equity**: filters for liquidity, size and trend, ranks
   on the period you asked about, then pulls up to 5 years of daily prices
   for the best ~36 and scores return per unit of risk, raw return,
   volatility, worst fall, 3-5 year consistency and trend, with weights set
   by your risk appetite. The market-trained quant model votes only when its
   own out-of-sample record shows an edge.
3. **Builds a diversified answer**: picks are taken best-first, skipping any
   stock that moves in lockstep with one already chosen (daily-return
   correlation above 0.75).
4. **Writes like an analyst**: bottom line first, the evidence table, watch-
   outs, position sizes in rupees, a core-and-satellite plan, what the
   lookback period can and can't tell you, and what would change the view.

**Answers are written from the data, never from templates** (`insight.py`).
The same question gives a different answer when the market or your situation
changes, and the same answer when they haven't:

- the **market backdrop** (breadth above the 200-day average, how many stocks
  sit near their highs, median P/E) changes the timing advice, entry period
  and how much to keep in the index core;
- each pick is described by **what sets it apart** from the others (fastest
  compounder, steadiest, cheapest on earnings...) and its **type** (steady
  compounder, momentum leader, recovery candidate, defensive...);
- **valuation**: P/E against the shortlist or sector median; loss-makers are
  marked down (excluded at low risk);
- the picks are **tested as a portfolio**: last year's equal-weight return,
  volatility, worst fall and correlation;
- every answer states its **confidence** and **the case against itself**;
- "should I sell" gets a hold/trim/exit answer, "why is it falling" separates
  a company-specific move from a sector-wide one (and says plainly that
  prices show *that* it moved, not *why*), comparisons say when the
  runner-up is the better choice;
- with an amount, positions are sized in rupees **and shares**, consistently
  with the plan table;
- ask the same market question again later and it tells you **what changed
  since the last scan** (new picks, dropped, re-ranked).

Plus exact **calculators** (SIP, lump sum, goal-based SIP, CAGR,
inflation-adjusted), a **knowledge base** of 50+ topics, preset questions,
follow-up suggestions, a **daily briefing** and a **saved investor profile**
(kept in the browser / `~/.tiberius/profile.json`, never on the server).

### Connect a language model for open-ended questions (optional, free options)
`backend/app/services/llm_advisor.py` adds a large language model *on top of*
the engine. The engine always analyses first; the model receives that whole
analysis (data, picks, reasoning), thinks it through step by step - what
exactly is being asked, which evidence answers it, checking every figure,
the strongest case against - and writes the final answer, adding news,
context and anything the engine doesn't cover. It can also call tiberius's
tools itself (quotes, history, the screener, the quant model, news, IPOs,
calculators).

If the model is missing, out of credit, rate-limited or failing, the
engine's own answer is returned **silently** and the model is rested for a
while - users never see a provider error.

| Provider | Setting | Notes |
|---|---|---|
| **Groq (free tier)** | `LLM_PROVIDER=openai` + `https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-120b`, `LLM_REASONING_EFFORT=medium` | No card needed; a reasoning model; very fast |
| Google Gemini (free tier) | `LLM_PROVIDER=openai` + Gemini's OpenAI-compatible URL | Key from Google AI Studio |
| Anthropic | `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` | Paid; needs account credit |
| Ollama (local) | `LLM_PROVIDER=openai` + `http://localhost:11434/v1` | Free and private; needs your own machine |
| Any OpenAI-compatible API | `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | OpenAI, OpenRouter, Together, LM Studio... |

Free tiers have daily limits; check the provider's console for your current
numbers. `instant <question>` (TUI) or `mode: "instant"` (API) skips the
language model for the quickest reply.

Honest scope: no language model is trained on stock prices here, and none is
built from scratch - that takes data-centre budgets. What *is* trained on the
whole market is the quant model (below), and the language model's numbers
always come from tiberius's data, never from memory. Every investment answer
is labelled as AI-generated research, not advice from a SEBI-registered
adviser.

The quant engine runs the 5, 10 and 20-day agents together and reports a
**consensus conviction** per symbol - high only when at least two horizons
with a proven out-of-sample edge independently agree.

## Security

Defence in depth across both tiers:

| Layer | Protection |
|---|---|
| Web login | No static password. A 12-character access code (60 random bits, HMAC-derived per 30-minute window) is emailed from and to the owner's Gmail every 30 minutes by a Vercel Schedule; the previous code stays valid for 10 minutes. "Email me a code now" on the sign-in page sends the current code to the owner only (3 per client per 15 min, 8 per hour overall). Optional second factor: a 6-digit authenticator (TOTP) code with replay protection (`TERMINAL_TOTP_SECRET`). Constant-time checks; per-client exponential lockout after 5 failures plus a global brake; email alerts for every sign-in and for lockouts. |
| Web sessions | HMAC-signed, `__Host-` prefixed, `HttpOnly`, `Secure`, `SameSite=Strict`; bound to the browser that signed in (a copied cookie fails elsewhere); lifetime `TERMINAL_SESSION_HOURS` (default 12). Bumping `TERMINAL_SESSION_VERSION` signs every device out and changes every future access code. Purpose-separated sub-keys. |
| CSRF | Login/logout refuse any request whose `Origin` / `Sec-Fetch-Site` is not same-origin. |
| Browser hardening | Per-request nonce Content-Security-Policy with `strict-dynamic` (`web/proxy.js`); HSTS, `X-Frame-Options`, COOP/CORP, `nosniff`, strict Permissions-Policy (`web/next.config.mjs`). |
| Backend proxy | Path allowlist, query-parameter allowlist and length cap, server-only backend token. |
| Live stream | WebSocket tickets are signed, audience/issuer-bound, 60-second, and **single-use** (replay cache on `jti`); origin allowlist; per-IP and per-message caps. |
| tiberius AI | The engine needs no third-party AI; profile stays client-side. Optional language model: read-only tools, untrusted-content handling, server-side key, rate/day/token caps, automatic rest after failures, loopback-only without a server token, CSRF-checked POST through the Next.js proxy, Markdown rendered without `innerHTML`. |
| Backend API | Constant-time server token check; JSON-only CSP; `no-store` caching; request-body size limit; sanitised request IDs (no log injection); interactive docs disabled in production; rate limits on every data route, including `ai-suggest`. |
| Dependencies | `python-jose` 3.4.0 (fixes CVE-2024-33663/33664) and FastAPI 0.115.6 (pulls a Starlette with the CVE-2024-47874 fix). |
| Containers | Non-root users, read-only backend filesystem, dropped Linux capabilities, `no-new-privileges`. |

Set every secret in `backend/.env` and `web/.env.local` to long random
values (the startup checks refuse weak ones in production) and never commit
those files.

## Live exchange feed and the market board

### How prices stay live

| Where the backend runs | How prices arrive | Pace |
|---|---|---|
| Always-on server (Oracle Mumbai kit in `deploy/mumbai`) | Upstox WebSocket stream, tick by tick; the board and watchlist are **pushed** to the browser over the socket | every tick; board pushed twice a second |
| Vercel / serverless (no WebSockets) | Upstox *Full Market Quotes* REST API on demand (exchange LTP, change vs exchange close, OHLC, volume, VWAP, circuits, 5-level depth), Yahoo for global markets and as fallback | every `LIVE_REFRESH_SECONDS` (default 1 s) while open, 30 s when closed |
| No Upstox token | Yahoo Finance (NSE real-time, BSE ~15 min delayed) | same pace |

- One upstream request serves every viewer: quotes are cached per symbol for the refresh interval and concurrent requests share one call (up to 500 instruments).
- A rolling counter keeps Upstox below ~2,000 quote calls per 30 minutes; a 429 falls back to Yahoo for a minute.
- An "open" session with no trades for 20 minutes is shown as closed (exchange holiday) and slows to 30 s.
- The chart's last candle moves with the live price and opens a new bar when its period ends; intraday history refreshes every 15 s.
- **Vercel free plan:** each browser refresh is two function calls (web proxy + backend), and Hobby includes 1M calls and 4 hours of active CPU a month. One screen polling every second for a full trading day uses ~50-90k calls. Use `LIVE_REFRESH_SECONDS=2` or `3` there, or run the backend on the always-on server, where updates are pushed and cost nothing per tick.

**Market board.** The website now opens on a Bloomberg-style board. Switch
with **Board / Terminal** in the header, the `board` and `terminal`
commands, or the Board tab on phones. It shows:

- live NSE and BSE index cards (Nifty 50, Sensex, Bank Nifty, Fin Service,
  Midcap 50, Bankex, India VIX) with day-range markers;
- a Nifty 50 heatmap grouped by industry, from NSE's official constituent
  list;
- breadth (Nifty 50 and all NSE stocks), sector rotation, global markers
  and Nifty 50 gainers, losers and most traded;
- a 5-level market-depth ladder for the selected stock;
- a data-feed health panel.

Prices flash green or red as they change. Click any stock for its depth,
or **Open chart** for the full chart.

**Where prices come from**

| Setup | Source | Speed |
|---|---|---|
| `UPSTOX_ACCESS_TOKEN` set, always-on server | Upstox Market Data Feed V3 (WebSocket, Protobuf) | Live exchange ticks for NSE **and** BSE, 5-level depth, day OHLC, volume, average price |
| No token | Yahoo Finance polling | NSE real-time, BSE about 15 minutes delayed, no depth |

The Upstox token is the **free, read-only Analytics Token** (valid for a
year). The backend downloads Upstox's daily instrument list, maps every
watched or board symbol to its exchange key (BSE shares are matched by ISIN
when their trading symbol differs), streams them, and merges each update
into a complete quote. Yahoo keeps covering crypto and US stocks, and takes
over automatically if the feed drops. Code: `backend/app/services/upstox/`
and `backend/app/services/market_board.py`.

**Host it close to the exchange, free:** `deploy/mumbai/README.md` runs the
whole stack on an Oracle Cloud Always Free server in Mumbai, with automatic
HTTPS (Caddy + free DuckDNS names). The live feed needs an always-on server;
serverless hosting falls back to Yahoo polling.

## This release: market-trained model, IPOs, streaming chat, new UI

### 1. A quant model trained on the whole NSE market

`ai-suggest`, the AI picks tab and tiberius AI all use one reinforcement-learning
quant model. It can now be pre-trained on every NSE equity's daily history,
not just your watchlist:

```bash
cd backend
# same key in every environment that loads the model (falls back to APP_SECRET_KEY)
export AI_MODEL_KEY="a-long-random-secret"
python -m app.training.train_market                 # full NSE list, 5 years, ~1-2 hours
python -m app.training.train_market --limit 200     # quick trial run
python -m app.training.train_market --resume        # continue after an interruption
```

The result is written to `backend/models/tiberius_market_model.json`, signed
with `AI_MODEL_KEY`, together with `backend/models/market_snapshot.json`
(whole-market returns over 1 month to 5 years, volatility, worst fall, trend,
trading value and market cap). Commit both - they hold model weights and
public price statistics, no secrets. A file signed with a different key is
refused, so set the same `AI_MODEL_KEY` in production.

**Training is recursive.** Each run starts from the existing model and every
agent learns only the trading days it hasn't seen yet (per-symbol learning
cursors), so knowledge accumulates instead of being thrown away; `--fresh`
starts over. Three loops keep it learning:

- `.github/workflows/train-model.yml` runs weekly on GitHub Actions (add
  `AI_MODEL_KEY` as a repository secret), continues from the committed model
  across every NSE equity, and **commits the updated model and snapshot back**,
  so the next deploy ships the smarter model.
- A long-running backend (Docker, a VM, your PC) learns each new trading day
  after the close (16:45 IST, weekdays) across the 100 most-followed NSE stocks
  (`AI_NIGHTLY_LEARNING=true`, the default).
- Every `ai-suggest` run and every stock question learns from the data it
  just pulled.

### 2. IPO calendar

`GET /api/market/ipos?status=open|upcoming|all&segment=mainboard|sme|all`
returns open and upcoming IPOs with price band, bidding dates, issue size and
live subscription. Source: Upstox's official IPO API when
`UPSTOX_ACCESS_TOKEN` is set, NSE's public issue lists otherwise. Results are
cached for 30 minutes. In the website open the IPOs tab or type `ipo`; in the
TUI type `ipo`; or ask tiberius AI "which IPOs are open this week?".

### 3. A streaming, professional chat

tiberius AI now streams its progress (pulling quotes, analysing history,
running the model, writing), and every answer has Copy and Regenerate. You
can stop an answer mid-way, and the conversation survives a page reload
within the tab. Endpoint: `POST /api/ai/ask/stream` (server-sent events).

### 4. Redesigned, responsive website

A quiet "paper terminal": warm paper (or a dark night theme - switch with
*paper / dark* in the header), Source Serif 4 for names and headline figures,
IBM Plex Sans for text and IBM Plex Mono for small meta, hairline rules
instead of boxes, square corners and no shadows. Layout:

- 1180 px and wider: watchlist, chart and research side by side
- tablet: watchlist beside the chart, research below
- under 720 px: one view at a time with a bottom tab bar (Markets, Chart,
  Research, Ask AI); the screener turns into stacked cards and the chat goes
  full-screen

## Earlier: the entire India stock market

Global search (Yahoo's) is good at well-known names but was never
guaranteed complete for India specifically. `backend/app/services/
nse_universe.py` now loads NSE's own published master list of every
listed equity (~2,000 symbols, from `archives.nseindia.com` - no key,
no login, same zero-config posture as Yahoo/CoinGecko) and serves it via
`GET /api/instruments/india`: browse the whole exchange paginated, or
search it by symbol/company name, with every result's `yahoo_symbol`
(e.g. `RELIANCE.NS`) ready to hand straight to the existing quote/candle/
indicator endpoints. The TUI's new `india` / `india QUERY` commands use
exactly this. The default watchlist now leads with India
(`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, the Nifty 50 and
Nifty Bank indices) with a couple of global names kept alongside to show
the rest of the world is still one `select` away.

Verified end-to-end over real HTTP (NSE's own servers aren't reachable
from this sandbox, so the universe was seeded with synthetic rows
matching NSE's real column layout to test the actual logic - pagination,
symbol-prefix-first search ranking, series filtering, and the graceful
503 when NSE itself is down): see `backend/app/services/nse_universe.py`'s
own self-check for the parsing logic specifically, run against NSE's
documented CSV columns including the stray header whitespace that's
been observed in the wild.

## Terminal clients: TUI and web

The Python TUI remains the native terminal-emulator experience. `web/` now
provides a browser-native companion built with Next.js and plain JavaScript/JSX
(no TypeScript source or compiler dependency); it recreates the TUI's
green-phosphor layout, block-character price chart, watchlist, ticker
tape, side panel, command bar and NSE screener. It calls the same FastAPI
endpoints rather than reimplementing market-data calculations. See
`web/README.md` for the web setup and deployment details.

The backend's market features include:

- **Technical indicators**, computed server-side from real candle
  history: SMA(20), EMA(12/26), RSI(14), using Wilder's actual smoothing
  formula (`backend/app/services/indicators.py`) - verified against his
  own textbook worked example, not just "looks about right."
- **Day movers** - gainers/losers/most-active - via Yahoo's (undocumented,
  best-effort-parsed) screener endpoint.
- **Crypto quotes now route through CoinGecko** instead of Yahoo
  (`backend/app/services/market_data.py`), which needs no API key at all
  and aggregates across exchanges - more representative than a single
  venue for something as fragmented as crypto pricing.
- **Company news**, if you set `FINNHUB_API_KEY` - free, included on
  their free tier, distinguishes "not configured" from "no news found"
  rather than showing an ambiguous empty panel either way.
- See **`api_keys.md`** for the full picture: every free provider
  relevant to this app, what's actually wired in, and what's just a
  credible alternative if you want it.



## Verified, not just written - this pass specifically

- **A real connection-handling bug** : `relay_ticks` called `pubsub.get_message()`
  before any `subscribe()` had happened, , silently killing every connection. Fixed and re-verified then;
  moot now that the WS gateway's fanout is in-process instead.
- **A test-harness artifact caught and rejected, not trusted**: verifying
  the new in-process pub/sub with Starlette's `TestClient` produced an
  indefinite hang on the second publish/receive round-trip. Rather than
  explain it away, the test was redone against a real `uvicorn.Server`
  and a real `websockets` socket connection in the same process - which
  passed cleanly, including the specific case that matters most
  (a symbol correctly stops receiving ticks after `unsubscribe`). The
  hang was a quirk of the synchronous test client's bridging, not a bug
  in the app; the fix was to stop trusting that harness for this, not to
  paper over the symptom.
- **Real interop between the TUI and the backend** - not just each side's
  own mocked tests. `tui/app/tickstream.py` was pointed at an actually
  running backend and subscribed over a real WebSocket.
- **A feedback-overwriting bug** in the TUI's command dispatch: selecting
  a bad symbol would show a clear `[chart] No candle data found` error,
  and then the `select` command's own success message would immediately
  stomp over it with a false "→ SYMBOL". Fixed by having the refresh
  function report success/failure instead of assuming it.
- **A Rich-markup bug that silently ate every bracketed status prefix**:
  `[chart]`, `[search]`, etc. in command feedback were being parsed as
  (invalid, silently-dropped) Rich markup tags by `Static.update(str)`,
  so the prefix just vanished with zero error - caught by actually reading
  the rendered text in a test, not just checking a call didn't throw.
  Fixed at the source (wrap feedback in a `Text()` object) rather than
  by renaming the prefixes, so any future message with brackets in it -
  including a raw API error string - is safe too.
- **A responsive-layout bug**: at a narrow terminal width, the two
  fixed-width side panels left the chart at 0 columns. Caught by actually
  resizing the app under test, not just eyeballing one window size. Fixed
  with a two-stage breakpoint that drops the side panel, then the
  watchlist, before the chart is allowed to collapse.
- The indicators module's own self-check initially asserted the wrong
  reference point against Wilder's textbook example (right formula,
  wrong row of his worked table) - caught immediately on first run,
  before it could become "a test that passes but proves the wrong thing."

## Running it locally

Clone the repository and open three terminal windows. The backend is shared
by both clients; you can run the Python TUI, the Next.js website, or both.
Yahoo Finance and CoinGecko need no API key. `FINNHUB_API_KEY` is optional.

### 1. Start the backend

In terminal 1, from the repository root:

```bash
cd backend
cp .env.example .env
python -m pip install -r requirements.txt
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the generated value into `APP_SECRET_KEY` in `backend/.env`, then run:

```bash
uvicorn app.main:app --reload
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

### 2. Start the Next.js website

In terminal 2, from the repository root:

```bash
cd web
cp .env.example .env.local
```

Edit `web/.env.local`: set `SMTP_APP_PASSWORD` to a Google App Password for
the Gmail account that sends access codes, and set `TERMINAL_SESSION_SECRET` to
an independent random value. For example:

```bash
node -e "console.log(require('crypto').randomBytes(48).toString('base64url'))"
```

Then start the web app:

```bash
npm install
npm run dev
```

On Windows PowerShell, use `Copy-Item .env.example .env.local` instead of
`cp`. Open `http://localhost:3000`, press "Email me a code now" and sign in
with the emailed access code.

### 3. (Optional) Start the Python TUI

In terminal 3, from the repository root:

```bash
cd tui
python -m pip install -r requirements.txt
python main.py
```

### Docker Compose

After creating `backend/.env` and `web/.env.local` as above, run this from
the repository root:

```bash
docker compose up --build
```

Open `http://localhost:3000`. The WebSocket endpoint is exposed separately
on `localhost:8000` for the browser's live feed.

## Environment template notes

`backend/.env.example` includes the market-data settings, optional Finnhub
key, and the optional Supabase/PostgreSQL settings for the dormant auth and
order features. `SUPABASE_URL` is the HTTPS Supabase project API URL used by
`supabase-py`; `DATABASE_URL` is the PostgreSQL connection string used by
`asyncpg`. They are different values. Market quotes, candles, search,
screeners, and live ticks do not require Supabase or PostgreSQL. Replace the
`YOUR_DB_PASSWORD` placeholder only if you re-enable database-backed
features.

The web app is JavaScript-only: its pages and components use `.jsx`, server
handlers and helpers use `.js`, and its path alias is configured in
`web/jsconfig.json`. There is no `tsconfig.json`, `next-env.d.ts`, or
TypeScript package in the web project.

## What's still stubbed, on purpose

- Live order routing to any broker - there isn't one; everything is
  paper-trading only, by design.
- Persistent alert evaluation/notifications and the economic calendar are
  still roadmap items. The NSE-wide quote screener is implemented below;
  the existing `movers` command remains the global/US Yahoo screener.
- Depth-of-market beyond top-of-book - no free feed actually provides
  real multi-level depth; `side_panel.py` says so rather than faking it.

## Supabase features remain dormant

Orders and server-synced watchlists still require Supabase user JWTs and
row-level security. The Next.js access password described below protects
the read-only market terminal; it does not create a Supabase user session
or enable the dormant order/watchlist routers. The website's watchlist is
local to each browser.

## Web deployment and credentials

The website is read-only and uses a shared access password. The password is
checked on the Next.js server; authenticated browser sessions are held in a
signed, HttpOnly cookie. Browser requests go through a Next.js server route
that allowlists the market-data endpoints. In production, configure
`TERMINAL_BACKEND_TOKEN` and `TERMINAL_WS_SECRET` in **both** the backend
and Next.js hosting environments with matching random values. The backend
also requires a unique `APP_SECRET_KEY` in production (the development
fallback is rejected). The backend then rejects direct market API requests
without the server token, and the WebSocket accepts only short-lived tickets
signed by the Next.js server.

Keep `FINNHUB_API_KEY` in `backend/.env` or the backend host's secret manager.
Keep `SMTP_APP_PASSWORD`, `CRON_SECRET`, `TERMINAL_TOTP_SECRET`, `TERMINAL_SESSION_SECRET`,
`TERMINAL_BACKEND_TOKEN`, and `TERMINAL_WS_SECRET` in the Next.js host's
server-side environment settings. Never use a `NEXT_PUBLIC_` prefix for
these values, never put them in client code, and never commit `.env` files.
Yahoo Finance and CoinGecko need no key; Finnhub is optional. Anyone with
the shared website password uses the same backend provider quota. This is
how you can let people use the hosted terminal with your backend's optional
Finnhub key without giving them the `.env` file. Give them the website URL
and the access password only; never distribute `FINNHUB_API_KEY`, the
backend token, or the session/WebSocket secrets.

A person who clones the repository to run the Python TUI locally starts
their own backend and uses their own optional provider key. Yahoo Finance
and CoinGecko work without a key. The TUI is not configured to connect to
the password-gated hosted backend as a remote multi-user client.

The web watchlist is saved in that user's browser and is not synced to the
local TUI or to other users.

For local development, leave the two backend gate values empty in both
`.env` files; the protected proxy still requires the website password, but
the local API remains available to the standalone TUI. For production, set
matching non-empty values on both servers and restrict backend network
ingress to the Next.js host where your hosting provider allows it.

There is no broker connection in this repository. Orders are login-gated
behind dormant Supabase configuration and live broker routing is not
implemented; the website does not expose an order-entry workflow.

## Next steps, in roadmap order

1. If you want trading/persistence back: wire TUI auth or the Next.js
   frontend against the still-intact `/api/orders`/`/api/watchlists` only
   after restoring proper user auth and connecting a supported broker.
2. Add persistent alert evaluation/notifications and an economic-calendar
   router - the database schema is ready.
3. Real multi-level depth, if you ever add a licensed data source that
   actually provides it (see `api_keys.md` - none of the free ones do).
4. A matrix-rain decorative flourish in the TUI, if you want the look
   pushed further - the banner/theme/ticker-tape carry the aesthetic now,
   deliberately kept simple so the data panels stayed the priority.


## NSE-wide India market screener (added)

The backend now exposes `GET /api/market/india/screener`, which scans the NSE equity master list (EQ series by default), fetches Yahoo Finance quote snapshots in bounded batches, computes indicative turnover and relative volume, and ranks gainers, losers, active stocks, turnover leaders, and unusual-volume candidates. The response includes quote coverage, failed batch count, scan timestamp, provider, and data-quality notes. Results are cached for 60 seconds.

Example requests:

```text
GET /api/market/india/screener?category=gainers&limit=50
GET /api/market/india/screener?category=losers&min_change_pct=-2&max_change_pct=-0.5
GET /api/market/india/screener?category=active&min_volume=100000
GET /api/market/india/screener?category=unusual-volume&min_relative_volume=1.5
GET /api/market/india/screener?category=turnover&sort_by=turnover&order=desc
```

The terminal adds the `india-movers` / `screener` command and a full-screen cursor-driven results table. `movers gainers|losers|active` remains unchanged. The screener is best-effort because Yahoo's quote endpoint is unofficial; it is not an exchange-certified real-time feed.
