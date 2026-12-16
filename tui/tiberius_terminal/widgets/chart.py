from rich.console import Group
from rich.text import Text
from textual.containers import Vertical
from textual.widgets import Static

from ..fmt import CYAN, DIM, GOLD, MUTED, PAPER, WHITE, display_symbol, num, signed, to_float, tone
from ..plot import line_chart, volume_bars
from .stock import RANGES, candle_ts, x_labels

INTERVAL_LABEL = {"1m": "1D", "5m": "5D", "15m": "5D", "1h": "1M", "1d": "1Y", "1w": "5Y"}


class ChartHeader(Static):
    def set_info(self, symbol: str, candles: list[dict], interval: str) -> None:
        closes = [float(c["close"]) for c in candles if to_float(c.get("close")) is not None]
        text = Text()
        text.append(f"{display_symbol(symbol)}", style=f"bold {CYAN}")
        text.append(f"  {symbol}  ", style=DIM)
        text.append(f"{interval} bars", style=GOLD)
        text.append("   interval 1m 5m 15m 1h 1d 1w\n", style=DIM)
        if closes:
            change = (closes[-1] / closes[0] - 1) * 100 if closes[0] else None
            text.append(f"Last {num(closes[-1])}  ", style=f"bold {WHITE}")
            text.append(f"{signed(change, 2, '%')} over {len(closes)} bars  ", style=tone(change))
            highs = [to_float(c.get("high")) or c["close"] for c in candles]
            lows = [to_float(c.get("low")) or c["close"] for c in candles]
            text.append(f"high {num(max(highs))}  low {num(min(lows))}", style=MUTED)
        self.update(text)


class ChartBody(Static):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._candles: list[dict] = []
        self._interval = "1d"

    def set_candles(self, candles: list[dict], interval: str) -> None:
        self._candles = sorted((c for c in candles if to_float(c.get("close")) is not None), key=candle_ts)
        self._interval = interval
        self.refresh()

    def set_closes(self, closes: list[float]) -> None:
        self.set_candles([{"ts": i, "close": c} for i, c in enumerate(closes)], self._interval)

    def render(self) -> Group:
        width = max(self.size.width, 20)
        height = max(self.size.height - 2, 3)
        if not self._candles:
            return Group(Text("Loading the chart…", style=MUTED))
        closes = [float(c["close"]) for c in self._candles]
        label = INTERVAL_LABEL.get(self._interval, "1Y")
        lines = line_chart(closes, width, height, ref=closes[0], xlabels=x_labels(self._candles, label) if candle_ts(self._candles[0]) > 1e6 else None)
        vols = [float(c.get("volume") or 0) for c in self._candles]
        ups = [True] + [closes[i] >= closes[i - 1] for i in range(1, len(closes))]
        if any(vols):
            lines.append(volume_bars(vols, ups, width))
        return Group(*lines)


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
        self.query_one(ChartBody).set_candles(candles, interval)

    def set_indicators(self, data: dict) -> None:
        self.query_one(IndicatorsRow).set_indicators(data)


__all__ = ["ChartPanel", "RANGES"]
