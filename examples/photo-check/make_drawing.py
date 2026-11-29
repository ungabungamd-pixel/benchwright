"""Draws examples/photo-check/bracket.png: a dimensioned sketch of an aluminium wall bracket.

Self-made so the repo carries no third-party image. Run: python examples/photo-check/make_drawing.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).with_name("bracket.png")


def font(size):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def arrow(d, x0, y0, x1, y1, w=3):
    d.line([(x0, y0), (x1, y1)], fill="black", width=w)
    import math
    ang = math.atan2(y1 - y0, x1 - x0)
    for s in (-1, 1):
        a = ang + math.pi - s * 0.4
        d.line([(x1, y1), (x1 + 18 * math.cos(a), y1 + 18 * math.sin(a))], fill="black", width=w)


def dim_h(d, x0, x1, y, text, f):
    for x in (x0, x1):
        d.line([(x, y - 14), (x, y + 14)], fill="black", width=2)
    arrow(d, (x0 + x1) / 2, y, x0, y, 2)
    arrow(d, (x0 + x1) / 2, y, x1, y, 2)
    tw = d.textlength(text, font=f)
    d.rectangle([(x0 + x1) / 2 - tw / 2 - 6, y - 16, (x0 + x1) / 2 + tw / 2 + 6, y + 16], fill="white")
    d.text(((x0 + x1) / 2 - tw / 2, y - 14), text, fill="black", font=f)


def main():
    W, H = 1400, 900
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f, fs, fb = font(30), font(24), font(40)
    d.text((60, 40), "WALL BRACKET  -  SIDE VIEW", fill="black", font=fb)
    # wall with hatching
    d.rectangle([120, 160, 180, 700], outline="black", width=4)
    for y in range(160, 700, 30):
        d.line([(120, y + 30), (180, y)], fill="black", width=2)
    # bracket arm (side view: thickness vertical)
    x0, x1, y_top, t = 180, 1080, 380, 26
    d.rectangle([x0, y_top, x1, y_top + t], fill=(205, 210, 220), outline="black", width=4)
    # bolts at wall
    for yy in (300, 470):
        d.rectangle([180, yy, 230, yy + 24], fill=(150, 150, 150), outline="black", width=2)
    # load arrow
    arrow(d, 1060, 200, 1060, y_top - 4, 5)
    d.text((1000, 150), "F = 150 N", fill="black", font=f)
    dim_h(d, x0, 1060, 640, "120", f)
    # thickness dimension
    d.line([(x1 + 20, y_top), (x1 + 90, y_top)], fill="black", width=2)
    d.line([(x1 + 20, y_top + t), (x1 + 90, y_top + t)], fill="black", width=2)
    arrow(d, x1 + 70, y_top - 60, x1 + 70, y_top, 2)
    arrow(d, x1 + 70, y_top + t + 60, x1 + 70, y_top + t, 2)
    d.text((x1 + 100, y_top - 4), "5", fill="black", font=f)
    # end view inset with width
    d.text((300, 720), "END VIEW", fill="black", font=fs)
    d.rectangle([300, 760, 300 + 200, 760 + 26], fill=(205, 210, 220), outline="black", width=3)
    dim_h(d, 300, 500, 830, "40", f)
    # title block
    d.rectangle([880, 700, 1340, 870], outline="black", width=3)
    for i, line in enumerate(["MATERIAL: 6061-T6 ALUMINIUM", "UNITS: mm", "LOAD AT FREE END",
                              "FIXED AT WALL (2x M6)"]):
        d.text((900, 715 + i * 38), line, fill="black", font=fs)
    img.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
