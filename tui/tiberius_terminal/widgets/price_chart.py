from datetime import datetime

from rich.text import Text
from textual import events
from textual.binding import Binding
from textual.message import Message
from textual.widgets import Static

from ..fmt import DIM, DOWN, GOLD, IST, MUTED, PAPER, UP, WHITE, num, signed, to_float, tone
from ..plot import axis_digits, line_chart, volume_bars

AXIS = 11
MIN_BARS = 12
STEPS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400, "1w": 604800}
CROSS = "#3a2700"


def candle_ts(candle: dict) -> float:
    ts = candle.get("ts")
    if isinstance(ts, (int, float)):
        return float(ts)
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _same_period(a: float, b: float, interval: str) -> bool:
    x, y = datetime.fromtimestamp(a, IST).date(), datetime.fromtimestamp(b, IST).date()
    return x == y if interval == "1d" else x.isocalendar()[:2] == y.isocalendar()[:2]


def with_tick(rows: list[dict], quote: dict, interval: str) -> list[dict]:
    price, ts = to_float(quote.get("ltp")), candle_ts(quote)
    if not rows or not price or not ts:
        return rows
    last = rows[-1]
    start = candle_ts(last)
    step = STEPS.get(interval, 86400)
    if step >= 86400:
        if _same_period(start, ts, interval):
            high, low = to_float(quote.get("high")) or price, to_float(quote.get("low")) or price
            merged = {**last, "close": price, "high": max(to_float(last.get("high")) or price, high, price),
                      "low": min(to_float(last.get("low")) or price, low, price)}
            if interval == "1d" and quote.get("volume"):
                merged["volume"] = max(last.get("volume") or 0, quote["volume"])
            return [*rows[:-1], merged]
        if ts > start:
            opened = to_float(quote.get("open")) or price
            return [*rows, {"ts": ts, "open": opened, "high": max(to_float(quote.get("high")) or price, opened, price),
                            "low": min(to_float(quote.get("low")) or price, opened, price), "close": price, "volume": quote.get("volume") or 0}]
        return rows
    bucket = start + ((ts - start) // step) * step
    if ts < start:
        return rows
    if bucket == start:
        return [*rows[:-1], {**last, "close": price, "high": max(to_float(last.get("high")) or price, price),
                             "low": min(to_float(last.get("low")) or price, price)}]
    return [*rows, {"ts": bucket, "open": price, "high": price, "low": price, "close": price, "volume": 0}][-2000:]


def bucketed(rows: list[dict], count: int) -> list[dict]:
    if len(rows) <= count:
        return rows
    out = []
    for i in range(count):
        part = rows[i * len(rows) // count:max(i * len(rows) // count + 1, (i + 1) * len(rows) // count)]
        out.append({"ts": part[0].get("ts"), "open": to_float(part[0].get("open")) or part[0]["close"], "close": part[-1]["close"],
                    "high": max(to_float(c.get("high")) or c["close"] for c in part),
                    "low": min(to_float(c.get("low")) or c["close"] for c in part), "volume": sum(c.get("volume") or 0 for c in part)})
    return out


def candle_chart(rows: list[dict], width: int, height: int, xlabels=None, last: float | None = None) -> list[Text]:
    plot_w = max(4, width - AXIS)
    bars = bucketed(rows, plot_w)
    hi = max(to_float(c.get("high")) or c["close"] for c in bars)
    lo = min(to_float(c.get("low")) or c["close"] for c in bars)
    pad = (hi - lo) * 0.04 or abs(hi) * 0.002 or 1.0
    hi, lo = hi + pad, lo - pad
    half = height * 2

    def y(price: float) -> int:
        return max(0, min(half - 1, int((hi - price) / (hi - lo) * half)))
    grid = [[(" ", "")] * plot_w for _ in range(height)]
    for i, c in enumerate(bars):
        column = min(plot_w - 1, int((i + 0.5) * plot_w / len(bars)))
        opened, closed = to_float(c.get("open")) or c["close"], c["close"]
        color = UP if closed >= opened else DOWN
        top, bottom = y(max(opened, closed)), y(min(opened, closed))
        high, low = y(to_float(c.get("high")) or closed), y(to_float(c.get("low")) or closed)
        for row in range(high // 2, low // 2 + 1):
            upper, lower = top <= row * 2 <= bottom, top <= row * 2 + 1 <= bottom
            char = "█" if upper and lower else "▀" if upper else "▄" if lower else "│"
            grid[row][column] = (char, color)
    digits = axis_digits(lo, hi)
    price = float(last if last is not None else rows[-1]["close"])
    last_row = y(price) // 2
    labels = {0: hi - pad, height // 2: (hi + lo) / 2, height - 1: lo + pad}
    out = []
    for r, cells in enumerate(grid):
        text = Text()
        for char, style in cells:
            text.append(char, style=style)
        if r == last_row:
            text.append(f" {num(price, digits):>{AXIS - 1}}"[:AXIS], style=f"bold #000000 on {GOLD}")
        elif r in labels:
            text.append(f" {num(labels[r], digits):>{AXIS - 1}}"[:AXIS], style=MUTED)
        else:
            text.append(" " * AXIS)
        out.append(text)
    axis = [" "] * plot_w
    for frac, label in xlabels or []:
        start = max(0, min(plot_w - len(label), round(frac * (plot_w - 1)) - len(label) // 2))
        if all(ch == " " for ch in axis[max(0, start - 1):start + len(label) + 1]):
            axis[start:start + len(label)] = list(label)
    out.append(Text("".join(axis), style=MUTED))
    return out


class PriceChart(Static, can_focus=True):
    BINDINGS = [
        Binding("left", "cursor(-1)", "Crosshair", show=False), Binding("right", "cursor(1)", "Crosshair", show=False),
        Binding("shift+left", "cursor(-10)", show=False), Binding("shift+right", "cursor(10)", show=False),
        Binding("plus,equals_sign", "zoom(0.7)", "Zoom in", show=False), Binding("minus", "zoom(1.4)", "Zoom out", show=False),
        Binding("0,home", "reset", "Reset", show=False), Binding("k", "candles", "Candles / line", show=False),
        Binding("escape", "clear", show=False),
    ]

    class Hint(Message):
        def __init__(self, text: str) -> None:
            self.text = text
            super().__init__()

    def __init__(self, x_labels, **kwargs) -> None:
        super().__init__("", **kwargs)
        self._x_labels = x_labels
        self.rows: list[dict] = []
        self.key = ""
        self.interval = "1d"
        self.label = "1Y"
        self.ref: float | None = None
        self.ref_name = ""
        self.empty = "Loading the chart…"
        self.start = 0
        self.count = 0
        self.pointer: tuple[int, int] | None = None
        self.index: int | None = None
        self.mode = "line"
        self._drag: tuple[int, int] | None = None

    def set_rows(self, rows: list[dict], *, key: str, interval: str, label: str, ref: float | None = None, ref_name: str = "",
                 empty: str = "Loading the chart…") -> None:
        rows = [c for c in rows if to_float(c.get("close")) is not None]
        follow = not self.rows or self.start + self.count >= len(self.rows)
        whole = not self.count or self.count >= len(self.rows)
        if key != self.key or not self.rows:
            self.start, self.count, self.index, self.pointer = 0, len(rows), None, None
        elif whole:
            self.start, self.count = 0, len(rows)
        elif follow:
            self.start = max(0, len(rows) - self.count)
        self.rows, self.key, self.interval, self.label, self.ref, self.ref_name, self.empty = rows, key, interval, label, ref, ref_name, empty
        self._clamp()
        self.refresh()

    def push(self, quote: dict) -> None:
        if not self.rows:
            return
        rows = with_tick(self.rows, quote, self.interval)
        if rows is not self.rows:
            self.set_rows(rows, key=self.key, interval=self.interval, label=self.label, ref=self.ref, ref_name=self.ref_name)

    def _clamp(self) -> None:
        total = len(self.rows)
        self.count = max(min(MIN_BARS, total), min(self.count or total, total))
        self.start = max(0, min(self.start, total - self.count))
        if self.index is not None and not 0 <= self.index < total:
            self.index = None

    @property
    def plot_width(self) -> int:
        return max(4, max(self.content_size.width, 20) - AXIS)

    @property
    def shown(self) -> list[dict]:
        return self.rows[self.start:self.start + self.count]

    def index_at(self, x: int) -> int:
        return self.start + max(0, min(self.count - 1, int((x + 0.5) * self.count / self.plot_width)))

    def column_of(self, index: int) -> int:
        return max(0, min(self.plot_width - 1, int((index - self.start + 0.5) * self.plot_width / max(1, self.count))))

    def _when(self, candle: dict) -> str:
        moment = datetime.fromtimestamp(candle_ts(candle), IST)
        return moment.strftime("%d %b %H:%M" if STEPS.get(self.interval, 86400) < 86400 else "%d %b %Y")

    def _caption(self, rows: list[dict]) -> Text:
        text = Text(no_wrap=True, overflow="ellipsis")
        if self.index is not None and self.index < len(self.rows):
            c = self.rows[self.index]
            before = to_float(self.rows[self.index - 1].get("close")) if self.index else to_float(c.get("open"))
            change = (c["close"] / before - 1) * 100 if before else None
            text.append(f" {self._when(c)} ", style=f"bold #000000 on {GOLD}")
            text.append(f" {signed(change, 2, '%')}", style=tone(change))
            for name, value in (("O", c.get("open")), ("H", c.get("high")), ("L", c.get("low")), ("C", c.get("close"))):
                text.append(f" {name} ", style=MUTED)
                text.append(num(value if value is not None else c["close"]), style=f"bold {WHITE}" if name == "C" else PAPER)
            if c.get("volume"):
                text.append("  Vol ", style=MUTED)
                text.append(f"{int(c['volume']):,}", style=PAPER)
            return text
        base = self.ref or to_float(rows[0].get("close"))
        change = (rows[-1]["close"] / base - 1) * 100 if base else None
        text.append(f"{self.label} ", style=f"bold {GOLD}")
        text.append(f"{signed(change, 2, '%')}  ", style=tone(change))
        text.append(f"H {num(max(to_float(c.get('high')) or c['close'] for c in rows))}  "
                    f"L {num(min(to_float(c.get('low')) or c['close'] for c in rows))}", style=MUTED)
        if self.ref and self.ref_name:
            text.append(f"  ┄ {self.ref_name} {num(self.ref)}", style=DIM)
        if self.count < len(self.rows):
            text.append(f"  {self.count} of {len(self.rows)} bars, 0 resets", style=GOLD)
        return text

    def render(self) -> Text:
        if not self.rows:
            return Text(self.empty, style=MUTED)
        width, height = max(self.content_size.width, 20), max(3, self.content_size.height - 3)
        rows = self.shown
        closes = [float(c["close"]) for c in rows]
        labels = self._x_labels(rows, self.label) if candle_ts(rows[0]) > 1e6 else None
        if self.mode == "candles":
            lines = candle_chart(rows, width, height, labels)
        else:
            lines = line_chart(closes, width, height, ref=self.ref if self.ref else closes[0], xlabels=labels, axis_width=AXIS)
        volumes = [float(c.get("volume") or 0) for c in rows]
        if any(volumes):
            lines.append(volume_bars(volumes, [True] + [closes[i] >= closes[i - 1] for i in range(1, len(closes))], width, AXIS))
        if self.index is not None and self.start <= self.index < self.start + self.count:
            column = self.pointer[0] if self.pointer and self.pointer[0] < self.plot_width else self.column_of(self.index)
            for line in lines:
                line.stylize(f"on {CROSS}", column, column + 1)
            if self.pointer and 1 <= self.pointer[1] <= height:
                row = lines[self.pointer[1] - 1]
                row.stylize(f"on {CROSS}", 0, self.plot_width)
                row.stylize("bold #000000 on #ffcf6e", column, column + 1)
        caption = self._caption(rows)
        caption.truncate(width, overflow="ellipsis")
        out = Text("\n", no_wrap=True).join([caption, *lines])
        out.no_wrap = True
        return out

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if not self.rows:
            return
        if self._drag is not None and event.button:
            x, start = self._drag
            self.start = start - round((event.x - x) * self.count / self.plot_width)
            self._clamp()
        inside = event.x < self.plot_width
        self.pointer = (event.x, event.y) if inside else None
        self.index = self.index_at(event.x) if inside else None
        self.refresh()

    def on_mouse_down(self, event: events.MouseDown) -> None:
        self.focus()
        self._drag = (event.x, self.start)
        self.capture_mouse()

    def on_mouse_up(self, event: events.MouseUp) -> None:
        self._drag = None
        self.release_mouse()

    def on_leave(self, event: events.Leave) -> None:
        self._drag = None
        self.pointer = self.index = None
        self.refresh()

    def on_mouse_scroll_up(self, event: events.MouseScrollUp) -> None:
        event.stop()
        self._zoom(0.8, event.x)

    def on_mouse_scroll_down(self, event: events.MouseScrollDown) -> None:
        event.stop()
        self._zoom(1.25, event.x)

    def _zoom(self, factor: float, x: int | None = None) -> None:
        if not self.rows:
            return
        share = max(0.0, min(1.0, x / self.plot_width)) if x is not None else 1.0
        anchor = self.start + share * self.count
        wanted = self.count * factor
        self.count = max(MIN_BARS, min(len(self.rows), round(wanted) if abs(wanted - self.count) >= 1 else self.count + (1 if factor > 1 else -1)))
        self.start = round(anchor - share * self.count)
        self._clamp()
        if x is not None and x < self.plot_width:
            self.index = self.index_at(x)
        self.refresh()

    def action_zoom(self, factor: float) -> None:
        self._zoom(factor, self.column_of(self.index) if self.index is not None else None)

    def action_cursor(self, step: int) -> None:
        if not self.rows:
            return
        index = self.index + step if self.index is not None else self.start + self.count - 1
        self.index, self.pointer = max(0, min(len(self.rows) - 1, index)), None
        if self.index < self.start:
            self.start = self.index
        elif self.index >= self.start + self.count:
            self.start = self.index - self.count + 1
        self._clamp()
        self.refresh()

    def action_reset(self) -> None:
        self.start, self.count, self.index, self.pointer = 0, len(self.rows), None, None
        self.refresh()

    def action_clear(self) -> None:
        self.index = self.pointer = None
        self.refresh()

    def action_candles(self) -> None:
        self.mode = "line" if self.mode == "candles" else "candles"
        self.refresh()
