import argparse
import math
from io import BytesIO
from pathlib import Path

from fontTools import subset
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

FAMILY = "tiberius Mono"
WEB = Path(__file__).resolve().parents[2] / "app" / "fonts"
TUI = Path(__file__).resolve().parents[3] / "tui" / "tiberius_terminal" / "fonts"
WEIGHTS = {400: "Regular", 500: "Medium", 700: "Bold"}
DOTS = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3)]
WEB_RANGES = [(0x20, 0x7E), (0xA0, 0xFF), (0x2010, 0x2027), (0x2030, 0x2044), (0x20B9, 0x20B9), (0x2190, 0x21FF), (0x2200, 0x22FF),
              (0x2318, 0x2318), (0x2500, 0x25FF), (0x2713, 0x2717), (0x2800, 0x28FF)]


def glyph_from(shapes):
    pen = TTGlyphPen(None)
    for shape in shapes:
        for poly in getattr(shape, "geoms", [shape]):
            for ring, clockwise in [(poly.exterior, True), *((r, False) for r in poly.interiors)]:
                points = list(ring.coords)[:-1]
                if (ring.is_ccw) == clockwise:
                    points.reverse()
                pen.moveTo((round(points[0][0]), round(points[0][1])))
                for x, y in points[1:]:
                    pen.lineTo((round(x), round(y)))
                pen.closePath()
    return pen.glyph()


def stroke(points, width, cap="flat"):
    return LineString(points).buffer(width / 2, cap_style=cap, join_style="mitre")


def rupee(advance, cap, weight):
    left, right = advance * 0.11, advance * 0.89
    bar = min(weight * 0.92, cap * 0.118)
    top = cap - bar / 2
    second = cap * 0.71
    middle = cap * 0.43
    radius = (top - middle) / 2
    centre_x = advance * 0.44
    arc = [(centre_x + radius * 1.12 * math.cos(a), (top + middle) / 2 + radius * math.sin(a))
           for a in [math.pi / 2 - math.pi * i / 40 for i in range(41)]]
    shapes = [stroke([(left, top), (right, top)], bar), stroke([(left, second), (right, second)], bar),
              stroke([(centre_x - advance * 0.02, top), *arc, (centre_x - advance * 0.02, middle)], weight),
              stroke([(left, middle), (centre_x, middle)], bar)]
    foot = Polygon([(left + weight * 0.05, middle + bar / 2), (left + weight * 1.15, middle + bar / 2 - 2), (advance * 0.80, 0),
                    (advance * 0.80 - weight * 1.35, 0), (left + weight * 0.05, middle - bar * 0.62)])
    return [unary_union([*shapes, foot])]


def braille(bits, advance, ascent, descent):
    cell = (ascent - descent) / 4
    radius = min(advance / 4, cell / 2) * 0.56
    shapes = []
    for i, (col, row) in enumerate(DOTS):
        if bits >> i & 1:
            x, y = advance * (0.25 + 0.5 * col), ascent - cell * (row + 0.5)
            shapes.append(Polygon([(x + radius * math.cos(t), y + radius * math.sin(t))
                                   for t in [2 * math.pi * k / 16 for k in range(16)]]))
    return shapes


def meter(filled, advance, cap):
    low, high, slant = cap * 0.12, cap * 0.62, advance * 0.2
    outer = Polygon([(advance * 0.08, low), (advance * 0.72, low), (advance * 0.72 + slant, high), (advance * 0.08 + slant, high)])
    return [outer if filled else outer.difference(outer.buffer(-46, join_style="mitre"))]


def add_glyph(font, name, code, shapes, advance):
    glyph = glyph_from(shapes)
    if name not in font.getGlyphOrder():
        font.setGlyphOrder([*font.getGlyphOrder(), name])
        font["glyf"].glyphOrder = font.getGlyphOrder()
    font["glyf"][name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (advance, getattr(glyph, "xMin", 0) if glyph.numberOfContours else 0)
    for table in font["cmap"].tables:
        if table.isUnicode() and (code <= 0xFFFF):
            table.cmap[code] = name


def rename(font, style, weight):
    table = font["name"]
    keep = {0: table.getDebugName(0), 13: table.getDebugName(13), 14: table.getDebugName(14)}
    table.names = []
    linked = style in ("Regular", "Bold")
    values = {1: FAMILY if linked else f"{FAMILY} {style}", 2: style if linked else "Regular", 3: f"tiberiusMono-{style}-1.0",
              4: f"{FAMILY} {style}", 5: "Version 1.000", 6: f"tiberiusMono-{style}", 16: FAMILY, 17: style,
              10: "Based on JetBrains Mono, with rupee, braille and meter glyphs added.", **keep}
    for name_id, value in values.items():
        if value:
            table.setName(value, name_id, 3, 1, 0x409)
            table.setName(value, name_id, 1, 0, 0)
    font["OS/2"].usWeightClass = weight
    font["OS/2"].fsSelection = (font["OS/2"].fsSelection & ~0x61) | (0x20 if style == "Bold" else 0x40)
    font["head"].macStyle = 1 if style == "Bold" else 0


def stem(font):
    from fontTools.pens.boundsPen import BoundsPen
    pen = BoundsPen(font.getGlyphSet())
    font.getGlyphSet()["bar" if "bar" in font.getGlyphOrder() else font.getBestCmap()[ord("|")]].draw(pen)
    return pen.bounds[2] - pen.bounds[0]


def build(source, weight):
    font = instancer.instantiateVariableFont(TTFont(source), {"wght": weight}, inplace=False)
    advance = font["hmtx"][font.getBestCmap()[ord("0")]][0]
    cap, ascent, descent = font["OS/2"].sCapHeight, font["hhea"].ascent, font["hhea"].descent
    add_glyph(font, "uni20B9", 0x20B9, rupee(advance, cap, stem(font)), advance)
    for bits in range(256):
        add_glyph(font, f"uni{0x2800 + bits:04X}", 0x2800 + bits, braille(bits, advance, ascent, descent), advance)
    add_glyph(font, "uni25B0", 0x25B0, meter(True, advance, cap), advance)
    add_glyph(font, "uni25B1", 0x25B1, meter(False, advance, cap), advance)
    rename(font, WEIGHTS[weight], weight)
    buffer = BytesIO()
    font.save(buffer)
    buffer.seek(0)
    return TTFont(buffer)


def trim(font, codes, path, flavor):
    options = subset.Options(layout_features=["kern", "mark", "mkmk", "ccmp", "locl", "zero", "tnum"], name_IDs=["*"], notdef_outline=True,
                             hinting=flavor is None, glyph_names=False, flavor=flavor)
    worker = subset.Subsetter(options)
    worker.populate(unicodes=codes)
    worker.subset(font)
    font.flavor = flavor
    path.parent.mkdir(parents=True, exist_ok=True)
    font.save(path)
    print(path.name, path.stat().st_size)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", help="JetBrainsMono[wght].ttf")
    source = parser.parse_args().source
    web = {c for low, high in WEB_RANGES for c in range(low, high + 1)}
    for weight, style in WEIGHTS.items():
        trim(build(source, weight), web, WEB / f"tiberius-mono-{weight}.woff2", "woff2")
        if weight != 500:
            font = build(source, weight)
            trim(font, set(font.getBestCmap()), TUI / f"tiberiusMono-{style}.ttf", None)


if __name__ == "__main__":
    main()
