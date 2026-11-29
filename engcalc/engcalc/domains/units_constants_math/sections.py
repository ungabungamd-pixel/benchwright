"""Section (area) properties not covered by mechanics_solids (which has rectangle, round/tube, box, I-beam, tee and
composite rectangles): arbitrary polygons by Green's theorem, triangle, trapezoid, semicircle / half ring,
ellipse / elliptical tube, channel, angle, regular polygon (hex bar) and rotation of axes / principal moments.

Polygonal shapes are computed exactly from their vertices with the same Green's-theorem routine, so every
polygon calculator shares one well-tested implementation; the goldens compare against closed-form textbook
results."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, fmt_number

from ._refs import C_BEER_CENTROID, C_BEER_INERTIA, C_CRC_PLANE, C_KREYSZIG_GREEN

GERE8 = "J. M. Gere, B. J. Goodno, Mechanics of Materials, 8th ed., Cengage Learning (2013)"
C_GERE_PLANE = cite(GERE8, "App. E (properties of plane areas: triangle, trapezoid, semicircle, ellipse)")
C_GERE_SHEARCENTER = cite(GERE8, "Ch. 6 (shear centers of thin-walled open sections: channel e = 3 b^2 t_f / "
                                 "(h t_w + 6 b t_f), centreline dimensions)")
_LEN_UNITS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "in": 0.0254, "ft": 0.3048, "um": 1e-6}


# ------------------------------------------------------------------------------------------------ core routine
def polygon_props(xs: list[float], ys: list[float], check_simple: bool = True) -> dict:
    """Area, centroid and centroidal second moments of a simple polygon (vertices in order, either sense)."""
    n = len(xs)
    if n < 3:
        raise RangeError("a polygon needs at least 3 vertices", fix="give the corner coordinates in order")
    # drop a repeated closing vertex
    if n > 3 and xs[0] == xs[-1] and ys[0] == ys[-1]:
        xs, ys, n = xs[:-1], ys[:-1], n - 1
    ox, oy = sum(xs) / n, sum(ys) / n                   # shift for numerical accuracy
    x = [v - ox for v in xs]
    y = [v - oy for v in ys]
    if check_simple:
        _check_simple(x, y)
    a = cx = cy = ixx = iyy = ixy = 0.0
    per = 0.0
    for i in range(n):
        j = (i + 1) % n
        cr = x[i] * y[j] - x[j] * y[i]
        a += cr
        cx += (x[i] + x[j]) * cr
        cy += (y[i] + y[j]) * cr
        ixx += (y[i] * y[i] + y[i] * y[j] + y[j] * y[j]) * cr
        iyy += (x[i] * x[i] + x[i] * x[j] + x[j] * x[j]) * cr
        ixy += (x[i] * y[j] + 2 * x[i] * y[i] + 2 * x[j] * y[j] + x[j] * y[i]) * cr
        per += math.hypot(x[j] - x[i], y[j] - y[i])
    a *= 0.5
    if a == 0.0:
        raise RangeError("the polygon has zero area (all vertices on a line?)", fix="check the coordinates")
    sense = "counter-clockwise" if a > 0 else "clockwise"
    cx /= 6 * a
    cy /= 6 * a
    ixx /= 12.0
    iyy /= 12.0
    ixy /= 24.0
    if a < 0:
        a, ixx, iyy, ixy = -a, -ixx, -iyy, -ixy
    ixc, iyc, ixyc = ixx - a * cy * cy, iyy - a * cx * cx, ixy - a * cx * cy
    cxa, cya = cx + ox, cy + oy
    avg, dif = 0.5 * (ixc + iyc), 0.5 * (ixc - iyc)
    rr = math.hypot(dif, ixyc)
    theta = 0.5 * math.degrees(math.atan2(-2 * ixyc, ixc - iyc)) if rr > 1e-14 * max(abs(avg), 1e-300) else 0.0
    return {"area": a, "perimeter": per, "cx": cxa, "cy": cya, "ix": ixc, "iy": iyc, "ixy": ixyc,
            "i1": avg + rr, "i2": avg - rr, "theta": theta, "sense": sense,
            "c_top": max(ys) - cya, "c_bottom": cya - min(ys), "c_right": max(xs) - cxa, "c_left": cxa - min(xs)}


def _seg_intersect(p1, p2, p3, p4) -> bool:
    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-300 else (1 if v > 0 else -1)
    o1, o2, o3, o4 = orient(p1, p2, p3), orient(p1, p2, p4), orient(p3, p4, p1), orient(p3, p4, p2)
    return o1 * o2 < 0 and o3 * o4 < 0


def _check_simple(x: list[float], y: list[float]) -> None:
    n = len(x)
    pts = list(zip(x, y))
    for i in range(n):
        a1, a2 = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _seg_intersect(a1, a2, pts[j], pts[(j + 1) % n]):
                raise RangeError(f"the polygon edges {i}-{i + 1} and {j}-{(j + 1) % n} cross (self-intersecting "
                                 "outline)", fix="list the vertices in order around the boundary (no figure-8)")


def _sec_out(p: dict) -> dict:
    return {"area": p["area"], "centroid_x": p["cx"], "centroid_y": p["cy"], "i_x": p["ix"], "i_y": p["iy"],
            "i_xy": p["ixy"]}


# ------------------------------------------------------------------------------------------------ polygon
@calculator(
    id="polygon_section_properties",
    title="Section properties of any polygon from its vertices (area, centroid, I, principal axes)",
    description="Area, perimeter, centroid, centroidal second moments Ix, Iy, product Ixy, principal moments and "
                "axis angle, radii of gyration and elastic section moduli of an arbitrary simple polygon (L, Z, "
                "hat, trapezoidal rails, printed-part cross-sections ...). Vertices in order, either direction; "
                "coordinates as plain numbers in length_unit.",
    inputs=[Input("x", "1", "x coordinates of the vertices, in order around the outline", many=True, min_items=3,
                  max_items=500),
            Input("y", "1", "y coordinates of the vertices (same count as x)", many=True, min_items=3, max_items=500),
            Input("length_unit", "text", "unit of the coordinates", default="mm", default_note="millimetres",
                  choices=list(_LEN_UNITS))],
    outputs=[Output("area", "m^2", "area"), Output("perimeter", "m", "perimeter"),
             Output("centroid_x", "m", "centroid x (in the coordinate frame given)"),
             Output("centroid_y", "m", "centroid y"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis"),
             Output("i_y", "m^4", "second moment about the vertical centroidal axis"),
             Output("i_xy", "m^4", "product of inertia about the centroidal axes"),
             Output("i_1", "m^4", "maximum principal second moment"), Output("i_2", "m^4", "minimum principal "
                                                                                          "second moment"),
             Output("principal_angle", "deg", "angle from +x to the axis of i_1 (counter-clockwise)"),
             Output("polar_moment", "m^4", "I_x + I_y about the centroid (NOT the torsion constant)"),
             Output("r_x", "m", "radius of gyration sqrt(Ix/A)"), Output("r_y", "m", "radius of gyration sqrt(Iy/A)"),
             Output("s_x_min", "m^3", "smaller elastic section modulus for bending about x, Ix / c_max"),
             Output("s_y_min", "m^3", "smaller elastic section modulus for bending about y, Iy / c_max"),
             Output("summary", "text", "main results in length_unit-based units")],
    formula=[("A = 1/2 sum (x_i y_i+1 - x_i+1 y_i)", C_KREYSZIG_GREEN),
             "x_c = 1/(6A) sum (x_i + x_i+1) c_i, y_c analogous (c_i = x_i y_i+1 - x_i+1 y_i)",
             "I_x0 = 1/12 sum (y_i^2 + y_i y_i+1 + y_i+1^2) c_i, I_y0 analogous",
             "I_xy0 = 1/24 sum (x_i y_i+1 + 2 x_i y_i + 2 x_i+1 y_i+1 + x_i+1 y_i) c_i",
             ("I_xc = I_x0 - A y_c^2 (parallel-axis theorem); I_1,2 = (Ix+Iy)/2 +- sqrt(((Ix-Iy)/2)^2 + Ixy^2)",
              C_BEER_INERTIA)],
    assumptions=["simple (non-self-intersecting) polygon without holes; for holes use mechanics_solids."
                 "composite_section_rectangles or subtract results", "homogeneous section"],
    citations=[C_KREYSZIG_GREEN, C_BEER_CENTROID, C_BEER_INERTIA],
    confidence="high",
    constraints=[Constraint("x and y have the same number of values", lambda v: len(v["x"]) == len(v["y"]),
                            fix="give one y for every x")],
    tags=["section properties", "polygon", "centroid", "moment of inertia", "second moment of area",
          "product of inertia", "principal axes", "section modulus", "radius of gyration", "custom section",
          "shoelace", "area of polygon", "cross section"],
    golden=[
        Golden({"x": [0, 100, 100, 0], "y": [0, 0, 200, 200], "length_unit": "mm"},
               {"area": 0.02, "centroid_x": 0.05, "centroid_y": 0.1, "i_x": 6.666666667e-5, "i_y": 1.666666667e-5,
                "i_xy": 0.0, "s_x_min": 6.666666667e-4}, rel_tol=1e-9, abs_tol=1e-18,
               source="hand: rectangle b = 100, h = 200 mm: A = 2e4 mm^2; Ix = b h^3/12 = 6.6667e7 mm^4 = 6.6667e-5 "
                      "m^4; Iy = h b^3/12 = 1.6667e7 mm^4; Sx = b h^2/6 = 6.6667e5 mm^3", kind="hand"),
        Golden({"x": [0, 6, 0], "y": [0, 0, 9], "length_unit": "m"},
               {"area": 27.0, "centroid_x": 2.0, "centroid_y": 3.0, "i_x": 121.5, "i_y": 54.0, "i_xy": -40.5},
               rel_tol=1e-9,
               source="hand: right triangle b = 6, h = 9: A = 27; Ixc = b h^3/36 = 6*729/36 = 121.5; Iyc = h b^3/36 "
                      "= 9*216/36 = 54; Ixyc = -b^2 h^2/72 = -36*81/72 = -40.5", kind="hand"),
        Golden({"x": [0, 2, 0, 2], "y": [0, 2, 2, 0], "length_unit": "m"}, raises="RangeError",
               source="a self-intersecting (bow-tie) outline is refused", kind="hand"),
    ],
)
def polygon_section_properties(x, y, length_unit):
    k = _LEN_UNITS[length_unit]
    p = polygon_props([v * k for v in x], [v * k for v in y])
    cmx, cmy = max(p["c_top"], p["c_bottom"]), max(p["c_left"], p["c_right"])
    u = length_unit
    summ = (f"A = {fmt_number(p['area'] / k ** 2, 6)} {u}^2, centroid = ({fmt_number(p['cx'] / k, 6)}, "
            f"{fmt_number(p['cy'] / k, 6)}) {u}, Ix = {fmt_number(p['ix'] / k ** 4, 6)} {u}^4, Iy = "
            f"{fmt_number(p['iy'] / k ** 4, 6)} {u}^4, Ixy = {fmt_number(p['ixy'] / k ** 4, 6)} {u}^4")
    return {"area": p["area"], "perimeter": p["perimeter"], "centroid_x": p["cx"], "centroid_y": p["cy"],
            "i_x": p["ix"], "i_y": p["iy"], "i_xy": p["ixy"], "i_1": p["i1"], "i_2": p["i2"],
            "principal_angle": p["theta"], "polar_moment": p["ix"] + p["iy"], "r_x": math.sqrt(p["ix"] / p["area"]),
            "r_y": math.sqrt(p["iy"] / p["area"]), "s_x_min": p["ix"] / cmx, "s_y_min": p["iy"] / cmy,
            "summary": summ, "_warnings": [f"vertices are listed {p['sense']}"] if p["sense"] == "clockwise" else []}


_SEC_OUT = [Output("area", "m^2", "area"), Output("centroid_x", "m", "centroid x from the reference corner"),
            Output("centroid_y", "m", "centroid y from the base"),
            Output("i_x", "m^4", "second moment about the horizontal centroidal axis"),
            Output("i_y", "m^4", "second moment about the vertical centroidal axis")]


# ------------------------------------------------------------------------------------------------ triangle
@calculator(
    id="section_triangle_general",
    title="Section properties of a general (scalene / right) triangle: Ix, Iy, Ixy, principal axes",
    description="Triangle with a horizontal base b and height h; the apex is apex_offset from the left end of the "
                "base (b/2 = isosceles, 0 = right triangle). Centroidal and base second moments, section moduli "
                "to the apex and to the base, principal moments.",
    inputs=[Input("base", "m", "base width b", gt=0, aliases=("b",)),
            Input("height", "m", "height h", gt=0, aliases=("h",)),
            Input("apex_offset", "m", "horizontal distance from the left base corner to the apex", optional=True,
                  aliases=("a",))],
    outputs=_SEC_OUT + [Output("i_xy", "m^4", "product of inertia about the centroidal axes"),
                        Output("i_x_base", "m^4", "second moment about the base, b h^3 / 12"),
                        Output("s_x_apex", "m^3", "section modulus to the apex Ix / (2h/3)"),
                        Output("s_x_base", "m^3", "section modulus to the base Ix / (h/3)"),
                        Output("i_1", "m^4", "max principal moment"), Output("i_2", "m^4", "min principal moment")],
    formula=["A = b h / 2", "y_c = h / 3, x_c = (b + a) / 3", "I_xc = b h^3 / 36", "I_base = b h^3 / 12",
             "I_yc, I_xyc from the vertex formulas (Green's theorem)"],
    assumptions=["omitted apex_offset = b/2 (isosceles)"],
    citations=[C_GERE_PLANE, C_KREYSZIG_GREEN],
    confidence="high",
    tags=["triangle", "triangular section", "section properties", "moment of inertia", "centroid", "rib", "gusset"],
    golden=[
        Golden({"base": "6 m", "height": "9 m", "apex_offset": "0 m"},
               {"area": 27.0, "centroid_y": 3.0, "i_x": 121.5, "i_y": 54.0, "i_xy": -40.5, "i_x_base": 364.5},
               rel_tol=1e-9, source="hand: Ixc = 6*9^3/36 = 121.5; Iyc = 9*6^3/36 = 54; Ixyc = -6^2*9^2/72 = -40.5; "
                                    "I_base = 6*729/12 = 364.5", kind="hand"),
        Golden({"base": "6 m", "height": "9 m"}, {"i_y": 40.5, "i_xy": 0.0, "centroid_x": 3.0}, rel_tol=1e-9,
               abs_tol=1e-12, source="hand: isosceles: Iyc = h b^3/48 = 9*216/48 = 40.5; symmetric so Ixy = 0",
               kind="hand"),
    ],
)
def section_triangle_general(base, height, apex_offset):
    a = base / 2 if apex_offset is None else apex_offset
    p = polygon_props([0.0, base, a], [0.0, 0.0, height], check_simple=False)
    out = _sec_out(p)
    out.update({"i_x_base": base * height ** 3 / 12, "s_x_apex": p["ix"] / (2 * height / 3),
                "s_x_base": p["ix"] / (height / 3), "i_1": p["i1"], "i_2": p["i2"]})
    return out


@calculator(
    id="section_trapezoid",
    title="Section properties of a symmetric trapezoid (bottom width, top width, height)",
    description="Area, centroid height, centroidal second moments and top/bottom section moduli of an isosceles "
                "trapezoid (dovetails, V-belts, tapered ribs, extrusion profiles).",
    inputs=[Input("bottom_width", "m", "width at the bottom (base)", min=0, aliases=("b1",)),
            Input("top_width", "m", "width at the top", min=0, aliases=("b2",)),
            Input("height", "m", "height", gt=0, aliases=("h",))],
    outputs=_SEC_OUT + [Output("s_x_top", "m^3", "section modulus to the top fibre"),
                        Output("s_x_bottom", "m^3", "section modulus to the bottom fibre"),
                        Output("r_x", "m", "radius of gyration about x")],
    formula=["A = h (b1 + b2) / 2", "y_c = h (b1 + 2 b2) / (3 (b1 + b2))",
             "I_xc = h^3 (b1^2 + 4 b1 b2 + b2^2) / (36 (b1 + b2))"],
    assumptions=["symmetric about the vertical axis; centroid_x measured from the left end of the bottom"],
    citations=[C_GERE_PLANE, C_KREYSZIG_GREEN],
    confidence="high",
    constraints=[Constraint("bottom_width + top_width > 0", lambda v: v["bottom_width"] + v["top_width"] > 0,
                            fix="at least one width must be positive")],
    tags=["trapezoid", "trapezoidal section", "dovetail", "V belt", "section properties", "moment of inertia"],
    golden=[
        Golden({"bottom_width": "10 m", "top_width": "10 m", "height": "10 m"}, {"i_x": 833.3333333, "centroid_y": 5.0},
               rel_tol=1e-9, source="hand: rectangle limit: I = 10*10^3/12 = 833.333", kind="hand"),
        Golden({"bottom_width": "60 mm", "top_width": "30 mm", "height": "40 mm"},
               {"area": "1800 mm^2", "centroid_y": "17.77777778 mm", "i_x": "231111.1111 mm^4"}, rel_tol=1e-8,
               source="hand: A = 40*90/2 = 1800 mm^2; yc = 40*(60 + 2*30)/(3*90) = 17.7778 mm; Ixc = 40^3*(3600 + "
                      "7200 + 900)/(36*90) = 64000*11700/3240 = 231111.11 mm^4", kind="hand"),
    ],
)
def section_trapezoid(bottom_width, top_width, height):
    b1, b2, h = bottom_width, top_width, height
    off = (b1 - b2) / 2
    p = polygon_props([0.0, b1, off + b2, off], [0.0, 0.0, h, h], check_simple=False)
    out = _sec_out(p)
    out.pop("i_xy")
    out.update({"s_x_top": p["ix"] / (h - p["cy"]), "s_x_bottom": p["ix"] / p["cy"],
                "r_x": math.sqrt(p["ix"] / p["area"])})
    return out
