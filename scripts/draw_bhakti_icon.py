"""Render the app artwork from the hand-drawn SVG in this repository.
Run with uv run --no-project --with resvg-py==0.5.0 --with pillow scripts/draw_bhakti_icon.py.
"""
from io import BytesIO
from pathlib import Path

from PIL import Image
from resvg_py import svg_to_bytes

OUT = Path(__file__).resolve().parents[1] / "assets"
SOURCE = (OUT / "favicon.svg").read_text()


def render(size, square=False, maskable=False):
    drawing = SOURCE
    if square:
        drawing = drawing.replace('rx="110"', 'rx="0"')
    if maskable:
        drawing = drawing.replace('scale(1)', 'scale(.78)', 1)
    pixels = svg_to_bytes(svg_string=drawing, width=3 * size, height=3 * size)
    image = Image.open(BytesIO(pixels)).convert("RGB" if square else "RGBA")
    return image.resize((size, size), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    render(192).save(OUT / "icon-192.png")
    render(32).save(OUT / "favicon-32.png")
    render(512, square=True, maskable=True).save(OUT / "icon-maskable-512.png")
    render(512, square=True).save(OUT / "favicon.png")
