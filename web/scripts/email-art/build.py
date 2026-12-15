import asyncio
import base64
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
OUT_JS = HERE.parent.parent / "lib" / "email" / "art.generated.js"
PUBLIC = HERE.parent.parent / "public" / "email"
PREVIEW = HERE / "out"
SCALE = 2
SCENES = {
    "code": {"frames": 52, "ms": 55, "hold": 1800},
    "alert": {"frames": 30, "ms": 80, "hold": 0, "loop": [2.4, 4.8]},
    "lockout": {"frames": 44, "ms": 55, "hold": 1800},
}


async def render(browser, scene, spec):
    page = await browser.new_page(viewport={"width": 560, "height": 160}, device_scale_factor=SCALE)
    await page.goto((HERE / "scenes.html").as_uri())
    await page.wait_for_function("window.gsap && window.DrawSVGPlugin && window.MotionPathPlugin")
    frames = []
    n = spec["frames"]
    await page.evaluate(f"build('{scene}')")
    for i in range(n):
        if "loop" in spec:
            a, b = spec["loop"]
            await page.evaluate(f"seekTime({a + (b - a) * i / n})")
        else:
            await page.evaluate(f"seek({i / (n - 1)})")
        png = await page.screenshot(clip={"x": 0, "y": 0, "width": 560, "height": 160})
        frames.append(Image.open(io.BytesIO(png)).convert("RGB"))
    await page.close()
    return frames


def to_gif(frames, spec):
    palette_source = Image.new("RGB", (frames[0].width, frames[0].height * 3))
    for k, f in enumerate([frames[0], frames[len(frames) // 2], frames[-1]]):
        palette_source.paste(f, (0, f.height * k))
    master = palette_source.quantize(colors=48, method=Image.Quantize.MEDIANCUT)
    quant = [f.quantize(palette=master, dither=Image.Dither.NONE) for f in frames]
    durations = [spec["ms"]] * len(quant)
    if spec["hold"]:
        durations[-1] = spec["hold"]
    buf = io.BytesIO()
    quant[0].save(buf, format="GIF", save_all=True, append_images=quant[1:], duration=durations, loop=0, optimize=True, disposal=1)
    return buf.getvalue()


async def main():
    PREVIEW.mkdir(exist_ok=True)
    chrome = sys.argv[1] if len(sys.argv) > 1 else None
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else await p.chromium.launch()
        out = {}
        for scene, spec in SCENES.items():
            frames = await render(browser, scene, spec)
            data = to_gif(frames, spec)
            (PREVIEW / f"{scene}.gif").write_bytes(data)
            PUBLIC.mkdir(parents=True, exist_ok=True)
            (PUBLIC / f"{scene}.gif").write_bytes(data)
            still = frames[-1].resize((1120, 320))
            still.quantize(colors=64).save(PUBLIC / f"{scene}.png", optimize=True)
            out[scene] = data
            print(scene, f"{len(data) / 1024:.0f} KB")
        await browser.close()
    lines = ["export const ART = {"]
    for scene, data in out.items():
        lines.append(f'    {scene}: {{ filename: "tiberius-{scene}.gif", type: "image/gif", width: 560, height: 160, base64: "{base64.b64encode(data).decode()}" }},')
    lines.append("};")
    OUT_JS.parent.mkdir(parents=True, exist_ok=True)
    OUT_JS.write_text("\n".join(lines) + "\n")


asyncio.run(main())
