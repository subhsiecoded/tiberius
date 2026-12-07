"""Train Tiberius's quant agent on the whole Indian equity market.

    python -m app.training.train_market                   # every NSE equity, 5 years
    python -m app.training.train_market --limit 300       # quick run on the first 300
    python -m app.training.train_market --resume          # continue an interrupted run
    python -m app.training.train_market --fresh           # throw the old model away and start again
    python -m app.training.train_market --symbols-file my.txt

How it works
------------
NSE's own master list (~2,000 EQ-series equities) is split into batches.
For each batch: download up to `--range` of daily history per symbol (polite
concurrency + pauses), run the same walk-forward, delayed-reward learning as
live `ai-suggest` for the 5, 10 and 20-day agents, then merge the batch into
the market model - `merge_states` is exact, so batch training gives the same
model as one giant run, without holding the whole market in memory. Rewards
are measured relative to the rest of the batch (a random cross-section of the
market), and the out-of-sample track record is accumulated across batches.

Recursive training: when a signed model already exists, a run starts *from*
it and the per-symbol learning cursors make every agent learn only the trading
days it hasn't seen yet - so each run (nightly, weekly, or by hand) builds on
everything learned before instead of starting over. `--fresh` starts again.

The same pass writes `models/market_snapshot.json`: per-stock returns over
1 month to 5 years, volatility, worst fall, moving averages, trading value and
market cap for the whole market. Tiberius AI uses it for exact whole-market
scans ("best stocks based on the last 6 months") without re-downloading
history while a user waits.

After every batch the model and a progress file are written atomically, so a
run can be stopped at any time and resumed with `--resume`.

The output is HMAC-signed with AI_MODEL_KEY (falls back to APP_SECRET_KEY).
Ship it as `backend/models/tiberius_market_model.json`; production must use
the same key to accept it. At runtime the backend starts from this base model
and keeps learning on top of it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path

import httpx

from app.config import get_settings
from app.services import ai_advisor, yahoo_client
from app.services.advisor.analytics import price_history_stats, trend_label
from app.services.nse_universe import universe as nse

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "models" / "tiberius_market_model.json"
DEFAULT_SNAPSHOT = Path(__file__).resolve().parents[2] / "models" / "market_snapshot.json"


def snapshot_row(symbol: str, candles: list[dict]) -> dict | None:
    """Compact whole-market statistics for one stock (no secrets - derived from public prices)."""
    rows = sorted((c for c in candles if c.get("close")), key=lambda c: c["ts"])
    if len(rows) < 60:
        return None
    try:
        stats = price_history_stats(rows)
    except ValueError:
        return None
    closes = [float(c["close"]) for c in rows]
    recent = rows[-20:]
    turnover = sum(float(c["close"]) * float(c.get("volume") or 0) for c in recent) / len(recent)

    def sma(n: int) -> float | None:
        return round(sum(closes[-n:]) / n, 4) if len(closes) >= n else None
    return {
        "symbol": symbol, "ltp": round(closes[-1], 4), "as_of": stats["as_of"],
        "returns": stats["return_pct"], "volatility_pct": stats["annualised_volatility_pct_1y"],
        "max_drawdown_pct": stats["max_drawdown_pct_1y"], "fifty_two_week_high": stats["high_52w"],
        "fifty_two_week_low": stats["low_52w"], "fifty_day_average": sma(50), "two_hundred_day_average": sma(200),
        "avg_turnover": round(turnover, 2), "trend": trend_label(stats),
    }


async def _attach_market_caps(rows: dict[str, dict]) -> int:
    """Names and market caps from one live quote sweep (best effort)."""
    try:
        from app.services.india_screener import market_rows
        live = await market_rows("EQ", max_age=6 * 3600)
    except Exception as exc:  # noqa: BLE001 - the snapshot is still useful without caps
        print(f"  (market caps unavailable: {type(exc).__name__}; the AI will size stocks by trading value)")
        return 0
    found = 0
    for quote in live.get("rows", []):
        row = rows.get(quote.get("symbol"))
        if row:
            row["name"] = quote.get("name")
            row["market_cap"] = quote.get("market_cap")
            found += 1
    return found


def write_snapshot(path: Path, rows: dict[str, dict]) -> None:
    as_of = max((r.get("as_of") or "" for r in rows.values()), default="")
    payload = {"generated_at": time.time(), "as_of": as_of, "source": "train_market", "rows": list(rows.values())}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")))
    tmp.replace(path)


def _progress_path(out: Path) -> Path:
    return out.with_suffix(".progress.json")


async def _fetch(symbol: str, history_range: str, gate: asyncio.Semaphore, pause: float) -> list[dict] | None:
    async with gate:
        for attempt in range(3):
            try:
                candles = await yahoo_client.get_candles(symbol, "1d", history_range=history_range)
                await asyncio.sleep(pause)
                return candles
            except (httpx.HTTPError, ValueError):
                await asyncio.sleep(pause * (2 ** attempt) + random.random())
    return None


async def _symbols(args) -> list[str]:
    if args.symbols_file:
        raw = Path(args.symbols_file).read_text().replace(",", "\n").split()
        return [s.strip().upper() for s in raw if s.strip()]
    await nse.ensure_loaded()
    return sorted(row["yahoo_symbol"] for row in nse.all(series="EQ"))


def _summary(state: ai_advisor.AgentState) -> dict:
    return {str(h): {"samples": state.learner(h).samples,
                     "symbols": len(state.learned_until.get(h, {})),
                     **{k: v for k, v in state.record(h).summary(h).items()
                        if k in ("verdict", "mean_rank_ic", "ic_t_stat", "scored_days", "top_pick_hit_rate")}}
            for h in ai_advisor.ALLOWED_HORIZONS}


async def train(args) -> int:
    settings = get_settings()
    key = settings.ai_model_key or settings.app_secret_key
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    store = ai_advisor.ModelStore(out, key)
    progress_file = _progress_path(out)

    symbols = await _symbols(args)
    if args.limit:
        symbols = symbols[: args.limit]
    done: set[str] = set()
    state = ai_advisor.AgentState()
    snapshot_out = Path(args.snapshot_out)
    snapshot_out.parent.mkdir(parents=True, exist_ok=True)
    partial = snapshot_out.with_suffix(".partial.json")
    snap_rows: dict[str, dict] = {}
    warm = False
    if args.resume and progress_file.exists():
        done = set(json.loads(progress_file.read_text()).get("done", []))
        state = store.load()
        if ai_advisor.is_empty(state) and done:
            print("! progress file found but the model could not be verified (different AI_MODEL_KEY?) - starting over")
            done = set()
        warm = json.loads(progress_file.read_text()).get("warm", False)
        if partial.exists():
            snap_rows = {r["symbol"]: r for r in json.loads(partial.read_text())}
    elif not args.fresh and out.exists():
        state = store.load()
        warm = not ai_advisor.is_empty(state)
        if warm:
            learned = {h: state.learner(h).samples for h in ai_advisor.ALLOWED_HORIZONS}
            print(f"Recursive training: continuing from the existing model ({learned} samples); "
                  "each agent learns only days it hasn't seen.")
        else:
            print("! existing model could not be verified with this key - training a fresh one")
    todo = [s for s in symbols if s not in done]
    # A shuffled order makes every batch a random cross-section of the market.
    random.Random(42).shuffle(todo)
    print(f"Tiberius market training: {len(symbols)} symbols, {len(done)} already done, {len(todo)} to go, "
          f"batches of {args.batch_size}, history {args.range}")

    gate = asyncio.Semaphore(args.concurrency)
    started = time.monotonic()
    for start in range(0, len(todo), args.batch_size):
        batch = todo[start: start + args.batch_size]
        histories = await asyncio.gather(*(_fetch(s, args.range, gate, args.pause) for s in batch))
        series = []
        for symbol, candles in zip(batch, histories):
            if candles:
                prepared = await asyncio.to_thread(ai_advisor.prepare_series, symbol, candles)
                if prepared is not None:
                    series.append(prepared)
        for symbol, candles in zip(batch, histories):
            if candles:
                row = await asyncio.to_thread(snapshot_row, symbol, candles)
                if row:
                    snap_rows[symbol] = row
        if len(series) >= 3:
            if warm:
                # Learn straight into the existing model: cursors skip what it already knows.
                def work() -> None:
                    for h in ai_advisor.ALLOWED_HORIZONS:
                        ai_advisor.learn(state, series, h)
                await asyncio.to_thread(work)
            else:
                batch_state = ai_advisor.AgentState()

                def work() -> None:
                    for h in ai_advisor.ALLOWED_HORIZONS:
                        ai_advisor.learn(batch_state, series, h)
                await asyncio.to_thread(work)
                state = ai_advisor.merge_states(state, batch_state)
        done.update(batch)
        store.save(state)
        progress_file.write_text(json.dumps({"done": sorted(done), "updated_at": time.time(), "warm": warm}))
        partial.write_text(json.dumps(list(snap_rows.values()), separators=(",", ":")))
        elapsed = time.monotonic() - started
        finished = min(start + args.batch_size, len(todo))
        eta = elapsed / finished * (len(todo) - finished) if finished else 0
        h10 = _summary(state)["10"]
        print(f"  batch {start // args.batch_size + 1}: {len(series)}/{len(batch)} usable · "
              f"{finished}/{len(todo)} done · 10d IC {h10.get('mean_rank_ic', 0):+.4f} "
              f"({h10['verdict']}) · ETA {eta / 60:.0f} min", flush=True)

    caps = await _attach_market_caps(snap_rows)
    write_snapshot(snapshot_out, snap_rows)
    if partial.exists():
        partial.unlink()
    print(f"\nMarket snapshot: {len(snap_rows)} stocks ({caps} with market caps) -> {snapshot_out}")
    print("\nFinal model:", json.dumps(_summary(state), indent=2))
    print(f"Saved to {out} (signed). Ship it with the backend; set the same AI_MODEL_KEY in production.")
    if not args.keep_progress and progress_file.exists() and not [s for s in symbols if s not in done]:
        progress_file.unlink()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--range", default="5y", choices=["2y", "5y", "10y"])
    parser.add_argument("--batch-size", type=int, default=80)
    parser.add_argument("--limit", type=int, default=0, help="only the first N symbols (0 = all)")
    parser.add_argument("--symbols-file", help="newline/comma-separated Yahoo tickers instead of the NSE list")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--pause", type=float, default=0.4, help="seconds between requests per worker")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="ignore the existing model and train from scratch")
    parser.add_argument("--snapshot-out", default=str(DEFAULT_SNAPSHOT))
    parser.add_argument("--keep-progress", action="store_true")
    args = parser.parse_args(argv)
    try:
        return asyncio.run(train(args))
    except KeyboardInterrupt:
        print("\nInterrupted - run again with --resume to continue.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
