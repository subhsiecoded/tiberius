from rich.text import Text
from textual.widgets import Static

from ..fmt import DIM, DOWN, MUTED, PAPER, UP, num


def build_tape(entries: dict[str, tuple[float, float | None]]) -> Text:
    text = Text()
    for symbol, (price, pct) in entries.items():
        text.append(f"{symbol} ", style=MUTED)
        text.append(f"{num(price)} ", style=PAPER)
        if pct is not None:
            text.append(f"{'▲' if pct >= 0 else '▼'}{abs(pct):.2f}%", style=UP if pct >= 0 else DOWN)
        text.append("   ·   ", style=DIM)
    return text


def build_tape_text(entries: list[tuple[str, float, bool]], offset: int, width: int) -> str:
    if not entries:
        return " " * width
    segment = "   ".join(f"{sym} {price:.2f}{'▲' if up else '▼'}" for sym, price, up in entries)
    padded = segment + "     "
    doubled = padded * (width // max(len(padded), 1) + 2)
    start = offset % len(padded)
    return doubled[start: start + width]


class TickerTape(Static):
    def __init__(self, **kwargs):
        super().__init__(id="ticker-tape", **kwargs)
        self._latest: dict[str, tuple[float, float | None]] = {}
        self._offset = 0

    def on_mount(self) -> None:
        self.set_interval(0.2, self._scroll)

    def push(self, symbol: str, price: float, is_up: bool, pct: float | None = None) -> None:
        if pct is None:
            pct = self._latest.get(symbol, (0.0, None))[1]
        self._latest[symbol] = (price, pct if pct is not None else (0.01 if is_up else -0.01))
        if len(self._latest) > 40:
            self._latest.pop(next(iter(self._latest)))

    def _scroll(self) -> None:
        width = max(self.size.width, 1)
        tape = build_tape(self._latest)
        if not tape.cell_len:
            return
        self._offset = (self._offset + 1) % tape.cell_len
        looped = Text()
        while looped.cell_len < width + tape.cell_len:
            looped.append_text(tape)
        self.update(looped[self._offset: self._offset + width])
