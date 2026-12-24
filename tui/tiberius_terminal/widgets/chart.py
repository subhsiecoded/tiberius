from rich.text import Text
from textual.containers import Vertical
from textual.widgets import Static

from ..fmt import CYAN, DIM, GOLD, MUTED, PAPER, WHITE, display_symbol, num, signed, to_float, tone
from .price_chart import PriceChart, candle_ts
from .stock import RANGES, x_labels

INTERVAL_LABEL = {"1m": "1D", "5m": "5D", "15m": "5D", "1h": "1M", "1d": "1Y", "1w": "5Y"}


class ChartHeader(Static):
    def set_info(self, symbol: str, candles: list[dict], interval: str) -> None:
        closes = [float(c["close"]) for c in candles if to_float(c.get("close")) is not None]
        text = Text()
        text.append(f"{display_symbol(symbol)}", style=f"bold {CYAN}")
        text.append(f"  {symbol}  ", style=DIM)
        text.append(f"{interval} bars", style=GOLD)
        text.append("   interval 1m 5m 15m 1h 1d 1w   k candles\n", style=DIM)
        if closes:
            change = (closes[-1] / closes[0] - 1) * 100 if closes[0] else None
            text.append(f"Last {num(closes[-1])}  ", style=f"bold {WHITE}")
            text.append(f"{signed(change, 2, '%')} over {len(closes)} bars  ", style=tone(change))
            highs = [to_float(c.get("high")) or c["close"] for c in candles]
            lows = [to_float(c.get("low")) or c["close"] for c in candles]
            text.append(f"high {num(max(highs))}  low {num(min(lows))}", style=MUTED)
        self.update(text)


class ChartBody(PriceChart):
    def __init__(self, **kwargs):
        super().__init__(x_labels, **kwargs)

    def set_candles(self, candles: list[dict], interval: str, symbol: str = "") -> None:
        rows = sorted((c for c in candles if to_float(c.get("close")) is not None), key=candle_ts)
        self.set_rows(rows, key=f"{symbol}:{interval}", interval=interval, label=INTERVAL_LABEL.get(interval, "1Y"))


class IndicatorsRow(Static):
    def set_indicators(self, data: dict) -> None:
        text = Text()
        for key, label in (("sma20", "SMA 20"), ("ema12", "EMA 12"), ("ema26", "EMA 26"), ("rsi14", "RSI 14")):
            value = data.get(key)
            text.append(f"{label} ", style=MUTED)
            text.append(f"{num(value)}   " if value is not None else "-   ", style=PAPER)
        self.update(text)


class ChartPanel(Vertical):
    def __init__(self, **kwargs):
        super().__init__(id="center-panel", **kwargs)
        self.border_title = "CHART"

    def compose(self):
        yield ChartHeader(id="chart-header")
        yield ChartBody(id="chart-body")
        yield IndicatorsRow(id="indicators-row")

    def set_data(self, symbol: str, candles: list[dict], interval: str) -> None:
        self.query_one(ChartHeader).set_info(symbol, candles, interval)
        self.query_one(ChartBody).set_candles(candles, interval, symbol)

    def set_indicators(self, data: dict) -> None:
        self.query_one(IndicatorsRow).set_indicators(data)


__all__ = ["ChartPanel", "RANGES"]
