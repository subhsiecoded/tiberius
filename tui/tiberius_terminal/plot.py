from rich.text import Text

from .fmt import DIM, DOWN, GOLD, MUTED, UP, num

_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))
_UP_FILL = "#04170c"
_DOWN_FILL = "#1a0606"


def resample(values: list[float], count: int) -> list[float]:
    if count <= 0 or not values:
        return []
    n = len(values)
    if n == count:
        return list(values)
    if n > count:
        out = []
        for i in range(count):
            a = int(i * n / count)
            b = max(a + 1, int((i + 1) * n / count))
            out.append(values[min(b, n) - 1])
        return out
    return [values[min(n - 1, int(i * n / count))] for i in range(count)]


def axis_digits(lo: float, hi: float) -> int:
    span = abs(hi - lo)
    return 2 if span < 50 or hi < 1000 else 1 if span < 500 else 0


def line_chart(values: list[float], width: int, height: int, ref: float | None = None,
               xlabels: list[tuple[float, str]] | None = None, axis_width: int = 11) -> list[Text]:
    plot_w = max(4, width - axis_width)
    if height < 2 or not values:
        return [Text("No price data for this range yet", style=MUTED)]
    points = resample([float(v) for v in values], plot_w * 2)
    lo, hi = min(points), max(points)
    if ref is not None:
        lo, hi = min(lo, ref), max(hi, ref)
    pad = (hi - lo) * 0.06 or abs(hi) * 0.002 or 1.0
    lo, hi = lo - pad, hi + pad
    rows = height * 4

    def y_of(v: float) -> int:
        return max(0, min(rows - 1, round((hi - v) / (hi - lo) * (rows - 1))))

    grid = [[0] * plot_w for _ in range(height)]
    line_cells = [[False] * plot_w for _ in range(height)]
    tops = [rows] * plot_w
    prev_y = None
    for x, v in enumerate(points):
        y = y_of(v)
        span = range(min(y, prev_y), max(y, prev_y) + 1) if prev_y is not None else (y,)
        cx, sub = x // 2, x % 2
        for yy in span:
            grid[yy // 4][cx] |= _DOTS[yy % 4][sub]
            line_cells[yy // 4][cx] = True
        tops[cx] = min(tops[cx], y)
        prev_y = y
    ref_y = y_of(ref) if ref is not None else None
    rising = points[-1] >= (ref if ref is not None else points[0])
    color, fill = (UP, _UP_FILL) if rising else (DOWN, _DOWN_FILL)
    digits = axis_digits(lo, hi)
    last_row = y_of(points[-1]) // 4
    labels = {0: hi - pad, height - 1: lo + pad}
    if height >= 5:
        labels[height // 2] = (hi + lo) / 2
    out = []
    for r in range(height):
        text = Text()
        for c in range(plot_w):
            bits = grid[r][c]
            below = tops[c] // 4 < r
            if line_cells[r][c]:
                text.append(chr(0x2800 + bits), style=f"{color} on {fill}")
            elif ref_y is not None and ref_y // 4 == r and c % 2 == 0:
                text.append(chr(0x2800 + _DOTS[ref_y % 4][0]), style=f"{DIM} on {fill}" if below else DIM)
            else:
                text.append(" ", style=f"on {fill}" if below else "")
        if r == last_row:
            text.append(f" {num(points[-1], digits):>{axis_width - 1}}"[:axis_width], style=f"bold #000000 on {GOLD}")
        elif r in labels:
            text.append(f" {num(labels[r], digits):>{axis_width - 1}}"[:axis_width], style=MUTED)
        else:
            text.append(" " * axis_width)
        out.append(text)
    if xlabels:
        axis = [" "] * plot_w
        for frac, label in xlabels:
            start = max(0, min(plot_w - len(label), round(frac * (plot_w - 1)) - len(label) // 2))
            if all(ch == " " for ch in axis[max(0, start - 1):start + len(label) + 1]):
                axis[start:start + len(label)] = list(label)
        out.append(Text("".join(axis), style=MUTED))
    return out


def volume_bars(volumes: list[float], ups: list[bool], width: int, axis_width: int = 11) -> Text:
    plot_w = max(4, width - axis_width)
    blocks = " ▁▂▃▄▅▆▇█"
    vols = resample([float(v or 0) for v in volumes], plot_w)
    flags = resample([1.0 if u else 0.0 for u in ups], plot_w)
    top = max(vols) if vols else 0
    text = Text()
    for v, f in zip(vols, flags):
        level = round(v / top * 8) if top else 0
        text.append(blocks[level], style=UP if f >= 0.5 else DOWN)
    text.append(" " * axis_width)
    return text


def sparkline(values: list[float], width: int) -> Text:
    blocks = "▁▂▃▄▅▆▇█"
    pts = resample([float(v) for v in values if v is not None], width)
    if not pts:
        return Text(" " * width)
    lo, hi = min(pts), max(pts)
    span = hi - lo or 1.0
    color = UP if pts[-1] >= pts[0] else DOWN
    return Text("".join(blocks[min(7, int((p - lo) / span * 7.999))] for p in pts), style=color)
