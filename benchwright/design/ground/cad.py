"""Printed parts for a bought vehicle, in CadQuery, sized from the vehicle's published numbers:

  bumper_cover   a hollow TPU shell zip-tied over the front bumper: a soft, rounded nose with a crush depth, so a
                 bump into a dog (or a fence post) lands on 25 mm of TPU and no hard edge
  pin_tether     a TPU strap from each body post to its body pin, so no pin drops in the grass to be swallowed

Bumper sizes aren't published for bought trucks, so the cover's width is taken from the track (45 %), it straps on
with zip ties instead of bolting, and the build book has you check the fit before the ties go tight.
"""
from __future__ import annotations

from pathlib import Path

import cadquery as cq

CRUSH_MM = 25.0
WALL = 2.4
EDGE_R = 8.0


def bumper_cover(track_mm: float) -> tuple[cq.Workplane, dict]:
    w = round(min(max(0.45 * track_mm, 90.0), 170.0))
    depth, h = CRUSH_MM + WALL + 3, 40.0
    outer = (cq.Workplane("XY").box(w, depth, h).edges("|Z").fillet(EDGE_R)
             .faces(">Y").edges().fillet(EDGE_R - 2))
    # hollow it from the back: an inner box that pokes 1 mm out of the open back face
    inner = (cq.Workplane("XY").box(w - 2 * WALL, depth - WALL + 1, h - 2 * WALL)
             .edges("|Z").fillet(EDGE_R - WALL).translate((0, -(WALL + 1) / 2, 0)))
    body = outer.cut(inner)
    for x in (-0.35 * w, -0.12 * w, 0.12 * w, 0.35 * w):        # crush ribs, inside the shell
        rib = cq.Workplane("XY").box(1.6, depth - WALL * 2, h - WALL * 2).translate((x, 0, 0))
        body = body.union(rib)
    for x in (-0.25 * w, 0.25 * w):                              # zip-tie slots, top and bottom walls
        for z in (h / 2, -h / 2):
            cut = cq.Workplane("XY").box(5.5, 2.2, WALL * 3).translate((x, -depth / 2 + 6, z))
            body = body.cut(cut)
    return body, {"width_mm": w, "depth_mm": depth, "height_mm": h, "crush_mm": CRUSH_MM, "edge_r_mm": EDGE_R,
                  "wall_mm": WALL}


def pin_tether() -> tuple[cq.Workplane, dict]:
    L, t = 70.0, 1.6
    strap = cq.Workplane("XY").box(L, 6, t)
    ring = cq.Workplane("XY").circle(7).extrude(t).translate((-L / 2, 0, -t / 2))
    ring = ring.cut(cq.Workplane("XY").circle(3.5).extrude(t).translate((-L / 2, 0, -t / 2)))
    eye = cq.Workplane("XY").circle(4).extrude(t).translate((L / 2, 0, -t / 2))
    eye = eye.cut(cq.Workplane("XY").circle(1.6).extrude(t).translate((L / 2, 0, -t / 2)))
    strap = strap.cut(cq.Workplane("XY").circle(3.5).extrude(t).translate((-L / 2, 0, -t / 2)))
    strap = strap.cut(cq.Workplane("XY").circle(1.6).extrude(t).translate((L / 2, 0, -t / 2)))
    part = strap.union(ring).union(eye)
    return part, {"length_mm": L, "thick_mm": t, "post_hole_mm": 7.0, "pin_hole_mm": 3.2}


def build(track_mm: float, out: Path, ledger, filament: dict) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    made = {}
    for name, (fn, qty, title) in {"bumper_cover": (lambda: bumper_cover(track_mm), 1, "TPU bumper cover, zip-tied "
                                                    "over the front bumper"),
                                   "pin_tether": (pin_tether, 4, "TPU body-pin tether")}.items():
        wp, dims = fn()
        step, stl = out / f"{name}.step", out / f"{name}.stl"
        cq.exporters.export(wp, str(step))
        cq.exporters.export(wp, str(stl), tolerance=0.05, angularTolerance=0.2)
        s = wp.val()
        vol, area = s.Volume() / 1000, s.Area() / 100
        mat = ledger.calc("materials.filament_properties", {"material": filament["engcalc"]})
        r = ledger.calc("manufacturing.fdm_part_mass_estimate",
                        {"part_volume": f"{vol:.6f} cm^3", "surface_area": f"{area:.6f} cm^2",
                         "shell_thickness": "1.2 mm", "infill": 1.0,
                         "density": f"{mat['density'] / 1000:.4f} g/cm^3"})
        made[name] = {"title": title, "qty": qty, "step": str(step), "stl": str(stl), "volume_cm3": round(vol, 2),
                      "mass_g": round(r["mass"], 1), "price_each": round(r["mass"] / 1000 * filament["price_per_kg"], 2),
                      "material": "tpu", "shape": wp, **dims}
    return made
