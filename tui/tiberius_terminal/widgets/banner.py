from rich.text import Text
from textual.reactive import reactive
from textual.widgets import Static

from ..fmt import DOWN, GOLD, MUTED, PAPER, UP, ist_clock, market_session

_STATUS = {
    "connecting": ("●", MUTED, "connecting"),
    "live": ("●", UP, "live"),
    "polling": ("●", GOLD, "updating"),
    "reconnecting": ("●", GOLD, "reconnecting"),
    "stale": ("●", DOWN, "stale"),
    "blocked": ("●", DOWN, "stream off"),
    "signed-out": ("●", DOWN, "signed out"),
    "closed": ("●", DOWN, "disconnected"),
}

_VIEW_LABELS = [("board", "F1 Board"), ("desk", "F2 Advisor"), ("terminal", "F3 Terminal"), ("ai", "F4 AI")]


class Banner(Static):
    status = reactive("connecting")
    view = reactive("board")
    market_label = reactive("")

    def __init__(self, site_label: str = "", **kwargs):
        super().__init__(**kwargs)
        self.site_label = site_label

    def on_mount(self) -> None:
        self.set_interval(1.0, self.refresh)

    def render(self) -> Text:
        text = Text()
        text.append("tiberius", style=f"bold {PAPER}")
        text.append("  ")
        for key, label in _VIEW_LABELS:
            active = key == self.view
            text.append(f" {label} ", style=f"bold #15130e on {GOLD}" if active else MUTED)
        session = market_session()
        label = self.market_label or {"open": "Market open", "pre-open": "Pre-open"}.get(session, "Market closed")
        dot, color, word = _STATUS.get(self.status, _STATUS["connecting"])
        right = Text()
        right.append(f"{label}  ", style=UP if "open" in label.lower() and "pre" not in label.lower() and "closed" not in label.lower() else MUTED)
        right.append(dot, style=color)
        right.append(f" {word}  ", style=color)
        right.append(f"{ist_clock()} IST", style=PAPER)
        if self.site_label:
            right.append(f"  {self.site_label}", style=MUTED)
        gap = max(2, self.size.width - text.cell_len - right.cell_len - 2)
        text.append(" " * gap)
        text.append_text(right)
        return text
