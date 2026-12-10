"""Build docs/images/widget-booking.gif from the frames saved by capture-screenshots.mjs.

    python scripts/make_gif.py
"""

from pathlib import Path

from PIL import Image

FRAMES = sorted(Path("test-results/gif-frames").glob("*.png"))
OUT = Path("docs/images/widget-booking.gif")
WIDTH = 380

if not FRAMES:
    raise SystemExit("No frames: run scripts/capture-screenshots.mjs first")
images = []
for f in FRAMES:
    im = Image.open(f).convert("RGB")
    im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    images.append(im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
images[0].save(OUT, save_all=True, append_images=images[1:], duration=700, loop=0, optimize=True)
print(f"{OUT}: {len(images)} frames, {OUT.stat().st_size // 1024} KB")
