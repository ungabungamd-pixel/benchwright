"""Draw the Benchwright logo: an isometric part on a bench, on a dark rounded tile.

    python assets/logo/make_logo.py        # writes logo.svg and logo-64/256/512.png next to this file

The PNGs are drawn at 8x and downsampled, so the 64 px one stays crisp for the Lemonade Apps Marketplace.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BG = "#17181C"
TOP, LEFT, RIGHT = "#FFC247", "#F28C28", "#C25E17"
BENCH = "#F3EDE2"
GRID = "#262830"


def geometry(s: float) -> dict:
    """Every shape in a 0..s square."""
    cx, cy = s * 0.5, s * 0.42
    r = s * 0.27                                   # cube edge, projected
    dx, dy = r * math.cos(math.radians(30)), r * 0.5
    top = [(cx, cy - r), (cx + dx, cy - r + dy), (cx, cy - r + 2 * dy), (cx - dx, cy - r + dy)]
    left = [(cx - dx, cy - r + dy), (cx, cy - r + 2 * dy), (cx, cy + 2 * dy), (cx - dx, cy + dy)]
    right = [(cx, cy - r + 2 * dy), (cx + dx, cy - r + dy), (cx + dx, cy + dy), (cx, cy + 2 * dy)]
    # a bored hole through the top face (an ellipse in isometric)
    hole = (cx, cy - r + dy, dx * 0.42, dy * 0.42)
    bench_y = cy + 2 * dy + s * 0.012
    bench = (s * 0.2, bench_y, s * 0.8, bench_y + s * 0.055)
    legs = [(s * 0.27, bench[3], s * 0.31, bench[3] + s * 0.09), (s * 0.69, bench[3], s * 0.73, bench[3] + s * 0.09)]
    return {"top": top, "left": left, "right": right, "hole": hole, "bench": bench, "legs": legs,
            "radius": s * 0.2, "grid": [s * f for f in (0.25, 0.5, 0.75)]}


def png(size: int) -> Image.Image:
    k = 8
    s = size * k
    g = geometry(s)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=g["radius"], fill=BG)
    if size >= 128:                                # blueprint grid only where it can be seen
        for v in g["grid"]:
            d.line((v, s * 0.08, v, s * 0.92), fill=GRID, width=max(1, s // 256))
            d.line((s * 0.08, v, s * 0.92, v), fill=GRID, width=max(1, s // 256))
    d.polygon(g["left"], fill=LEFT)
    d.polygon(g["right"], fill=RIGHT)
    d.polygon(g["top"], fill=TOP)
    hx, hy, rx, ry = g["hole"]
    d.ellipse((hx - rx, hy - ry, hx + rx, hy + ry), fill=BG)
    b = g["bench"]
    d.rounded_rectangle(b, radius=(b[3] - b[1]) / 2, fill=BENCH)
    for leg in g["legs"]:
        d.rectangle(leg, fill=BENCH)
    return im.resize((size, size), Image.LANCZOS)


def svg(size: int = 512) -> str:
    g = geometry(size)
    pts = lambda poly: " ".join(f"{x:.1f},{y:.1f}" for x, y in poly)
    hx, hy, rx, ry = g["hole"]
    b = g["bench"]
    lines = "".join(f'<line x1="{v:.1f}" y1="{size*0.08:.1f}" x2="{v:.1f}" y2="{size*0.92:.1f}"/>'
                    f'<line x1="{size*0.08:.1f}" y1="{v:.1f}" x2="{size*0.92:.1f}" y2="{v:.1f}"/>' for v in g["grid"])
    legs = "".join(f'<rect x="{l[0]:.1f}" y="{l[1]:.1f}" width="{l[2]-l[0]:.1f}" height="{l[3]-l[1]:.1f}"/>'
                   for l in g["legs"])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
            f'<title>Benchwright</title>'
            f'<rect width="{size}" height="{size}" rx="{g["radius"]:.1f}" fill="{BG}"/>'
            f'<g stroke="{GRID}" stroke-width="2">{lines}</g>'
            f'<polygon points="{pts(g["left"])}" fill="{LEFT}"/>'
            f'<polygon points="{pts(g["right"])}" fill="{RIGHT}"/>'
            f'<polygon points="{pts(g["top"])}" fill="{TOP}"/>'
            f'<ellipse cx="{hx:.1f}" cy="{hy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{BG}"/>'
            f'<rect x="{b[0]:.1f}" y="{b[1]:.1f}" width="{b[2]-b[0]:.1f}" height="{b[3]-b[1]:.1f}" '
            f'rx="{(b[3]-b[1])/2:.1f}" fill="{BENCH}"/>'
            f'<g fill="{BENCH}">{legs}</g></svg>\n')


if __name__ == "__main__":
    (HERE / "logo.svg").write_text(svg(), encoding="utf-8")
    for n in (64, 256, 512):
        png(n).save(HERE / f"logo-{n}.png", optimize=True)
    print("wrote", ", ".join(p.name for p in sorted(HERE.glob("logo*"))))
