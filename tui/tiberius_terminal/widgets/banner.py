from rich.text import Text
from textual.reactive import reactive
from textual.widgets import Static

from ..fmt import DIM, DOWN, GOLD, MUTED, PAPER, UP, WHITE, ist_clock, ist_now, market_phase, market_session, num, signed, tone

_STATUS = {
    "connecting": (MUTED, "connecting"),
    "live": (UP, "LIVE"),
    "polling": (GOLD, "polling"),
    "reconnecting": (GOLD, "reconnecting"),
    "stale": (GOLD, "stale"),
    "blocked": (GOLD, "polling"),
    "signed-out": (DOWN, "signed out"),
    "closed": (DOWN, "offline"),
}

VIEW_LABELS = [("board", "F1", "Market"), ("desk", "F2", "Advisor"), ("terminal", "F3", "Charts"), ("ai", "F4", "AI"),
               ("stock", "F5", "Stock"), ("learn", "F6", "Learn"), ("functions", "F7", "Functions")]


def session_progress(width: int = 10) -> tuple[str, str]:
    now = ist_now()
    minutes = now.hour * 60 + now.minute + now.second / 60
    start, end = 9 * 60 + 15, 15 * 60 + 30
    if market_phase(now) == "closing-auction":
        return "▰" * width, "closing auction"
    if market_phase(now) != "open":
        return "", ""
    done = (minutes - start) / (end - start)
    filled = round(done * width)
    left = int(end - minutes)
    return "▰" * filled + "▱" * (width - filled), f"{left // 60}h {left % 60:02d}m left"


class Banner(Static):
    status = reactive("connecting")
    view = reactive("board")
    market_label = reactive("")
    stock_label = reactive("")
    explain = reactive(False)

    def __init__(self, site_label: str = "", **kwargs):
        super().__init__(**kwargs)
        self.site_label = site_label
        self.nifty: tuple[float, float] | None = None

    def on_mount(self) -> None:
        self.set_interval(1.0, self.refresh)

    def _tabs(self, compact: bool) -> Text:
        text = Text()
        text.append(" tiberius ", style=f"bold #000000 on {GOLD}")
        text.append(" ")
        for key, fkey, label in VIEW_LABELS:
            active = key == self.view
            shown = label if key != "stock" or not self.stock_label else self.stock_label
            if active:
                text.append(f" {fkey} {shown} ", style=f"bold {WHITE} on #2a1a00")
            elif compact:
                text.append(f" {fkey} ", style=GOLD)
            else:
                text.append(f" {fkey}", style=GOLD)
                text.append(f" {shown} ", style=MUTED)
        if self.explain:
            text.append(" x ", style=GOLD)
            text.append("explain ", style=f"bold #000000 on {GOLD}" if not compact else GOLD)
        return text

    def render(self) -> Text:
        width = self.size.width
        session = market_session()
        label = self.market_label or {"open": "Market open", "pre-open": "Pre-open"}.get(session, "Market closed")
        is_open = "open" in label.lower() and "pre" not in label.lower() and "closed" not in label.lower()
        color, word = _STATUS.get(self.status, _STATUS["connecting"])
        core = Text()
        core.append(f"{label}  ", style=UP if is_open else MUTED)
        core.append("● ", style=color)
        core.append(f"{word}  ", style=f"bold {color}")
        core.append(f"{ist_clock()} IST ", style=f"bold {PAPER}")
        extras = []
        if self.nifty:
            ltp, pct = self.nifty
            nifty = Text()
            nifty.append("NIFTY ", style=MUTED)
            nifty.append(f"{num(ltp)} ", style=PAPER)
            nifty.append(f"{signed(pct, 2, '%')}  ", style=tone(pct))
            extras.append(("nifty", nifty))
        progress, left = session_progress()
        if progress:
            prog = Text()
            prog.append(f"{progress} ", style=GOLD)
            prog.append(f"{left}  ", style=DIM)
            extras.append(("progress", prog))
        tabs = self._tabs(False)
        if tabs.cell_len + core.cell_len + 1 > width:
            tabs = self._tabs(True)
        room = width - tabs.cell_len - core.cell_len - 1
        chosen = []
        for name, piece in extras:
            if piece.cell_len <= room:
                chosen.append(name)
                room -= piece.cell_len
        right = Text()
        for name, piece in extras:
            if name == "nifty" and name in chosen:
                right.append_text(piece)
        right.append_text(core if "progress" not in chosen else Text())
        if "progress" in chosen:
            right.append(f"{label} ", style=UP if is_open else MUTED)
            right.append_text(dict(extras)["progress"])
            right.append("● ", style=color)
            right.append(f"{word}  ", style=f"bold {color}")
            right.append(f"{ist_clock()} IST ", style=f"bold {PAPER}")
        gap = width - tabs.cell_len - right.cell_len
        if gap < 1:
            return tabs
        tabs.append(" " * gap)
        tabs.append_text(right)
        return tabs
