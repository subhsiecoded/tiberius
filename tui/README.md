# tiberius terminal

tiberius in your terminal: the live market board, the advisor desk, charts with a live quote panel and tiberius AI, streaming in real time just like the website. It runs in Windows Terminal, PowerShell, cmd, macOS Terminal, iTerm and any Linux terminal.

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

## Sign in

tiberius asks for the same access code the website uses. Open the latest tiberius email, copy the code and paste it into the box (dashes and spaces are fine, and you can paste the whole email line). Press Ctrl+E to have a fresh code emailed. If the site has an authenticator code turned on, a second box appears for it.

Your session lasts as long as a website session and is stored only on your computer: encrypted with your Windows account (DPAPI) on Windows, and readable only by you elsewhere. Every sign-in sends an alert email that names the terminal app. `tiberius logout` signs out and deletes it.

## Views

| Key | View |
|---|---|
| F1 | Board: indices, NSE and Nifty 50 breadth, sectors, Nifty 50 heatmap by industry, gainers, losers, most traded, global cues |
| F2 | Advisor: the whole-market read (regime score, components, rotation, what to do) and trade ideas for intraday, swing, positional and long term, each tracked live against its entry, stop and targets |
| F3 | Terminal: watchlist, chart with indicators, live quote panel with market depth |
| F4 | tiberius AI chat, with the steps it took while it thinks |
| / | Command bar |
| ? | Help |
| Ctrl+R | Refresh everything |
| Ctrl+Q | Quit |

On the advisor desk: `i` `s` `p` `l` switch the holding period, `e` edits capital and risk, `r` rescans, Enter opens the idea's chart, `w` adds it to your watchlist and `a` asks tiberius AI about it.

## Commands

| Command | Effect |
|---|---|
| `RELIANCE` | Open a stock (a bare ticker works) |
| `add TCS INFY` / `rm TCS` | Edit the watchlist |
| `interval 5m` | Chart resolution: 1m 5m 15m 1h 1d 1w |
| `search tata` / `india reliance` | Find a ticker |
| `india-movers gainers` | NSE-wide screener |
| `news` / `ipo` / `movers gainers` | Side panel views |
| `ask <question>` or just type a question | tiberius AI |
| `briefing` | Today's market briefing |
| `board` / `advisor` / `terminal` | Switch views |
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

Rebuild the installable package after changes (from the repo root):

```bash
python tui/build_release.py
```

That writes the wheel, `latest.json` and its checksum into `web/public/terminal/`, which the installers download from.

Research, not SEBI-registered investment advice.
