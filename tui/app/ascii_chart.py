from dataclasses import dataclass

_BLOCKS = " ▁▂▃▄▅▆▇█"


@dataclass
class ChartResult:
    lines: list[str]
    column_up: list[bool]
    lo: float
    hi: float


def _resample(prices: list[float], width: int) -> list[float]:
    n = len(prices)
    if n == 0:
        return [0.0] * width
    if width <= 1:
        return [prices[-1]]
    if n >= width:
        return [prices[round(i * (n - 1) / (width - 1))] for i in range(width)]
    out = []
    for i in range(width):
        src_index = min(int(i * n / width), n - 1)
        out.append(prices[src_index])
    return out


def render_chart(prices: list[float], width: int, height: int) -> ChartResult:
    if width <= 0 or height <= 0:
        return ChartResult(lines=[], column_up=[], lo=0.0, hi=0.0)

    sampled = _resample(prices, width)
    lo, hi = min(sampled), max(sampled)
    value_range = (hi - lo) or 1.0

    total_eighths = height * 8
    levels = [
        min(max(round((p - lo) / value_range * total_eighths), 0), total_eighths) for p in sampled
    ]

    lines = []
    for row_from_top in range(height):
        row_from_bottom = height - 1 - row_from_top
        row_base = row_from_bottom * 8
        chars = []
        for level in levels:
            filled = min(max(level - row_base, 0), 8)
            chars.append(_BLOCKS[filled])
        lines.append("".join(chars))

    column_up = [True] + [sampled[i] >= sampled[i - 1] for i in range(1, len(sampled))]
    return ChartResult(lines=lines, column_up=column_up, lo=lo, hi=hi)


if __name__ == "__main__":

    increasing = list(range(1, 21))
    result = render_chart(increasing, width=20, height=4)
    assert len(result.lines) == 4
    assert all(len(line) == 20 for line in result.lines)
    bottom_row = result.lines[-1]
    assert bottom_row.count(" ") < len(bottom_row), "bottom row should have some fill for a rising series"
    print("OK: increasing series produces a sane grid")

    flat = [100.0] * 10
    flat_result = render_chart(flat, width=10, height=3)
    assert flat_result.lo == flat_result.hi == 100.0
    print("OK: flat series handled without dividing by zero")

    empty_result = render_chart([], width=10, height=3)
    assert len(empty_result.lines) == 3
    print("OK: empty series handled")

    pattern_result = render_chart([1, 2, 1, 3], width=4, height=2)
    assert pattern_result.column_up == [True, True, False, True]
    print("OK: column_up direction flags correct")

    print("ALL CHECKS PASSED")
