"""More section properties: semicircle / half ring, ellipse / elliptical tube, channel, angle, regular polygon bar
and transformation of second moments to rotated / principal axes. Polygonal shapes use sections.polygon_props."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, fmt_number

from ._refs import C_BEER_CENTROID, C_BEER_INERTIA, C_CRC_PLANE, C_KREYSZIG_GREEN
from .sections import C_GERE_PLANE, C_GERE_SHEARCENTER, polygon_props


@calculator(
    id="section_semicircle",
    title="Section properties of a semicircle or half ring (half tube)",
    description="Area, centroid distance from the diameter, second moments about the centroidal axis parallel to "
                "the diameter, about the diameter itself and about the axis of symmetry, for a solid half disc or a "
                "half annulus (give inner_radius).",
    inputs=[Input("radius", "m", "outer radius R", gt=0, aliases=("r",)),
            Input("inner_radius", "m", "inner radius for a half ring (omit for a solid half disc)", optional=True,
                  min=0)],
    outputs=[Output("area", "m^2", "area pi (R^2 - r^2) / 2"),
             Output("centroid_y", "m", "centroid distance from the diameter, 4 (R^3 - r^3) / (3 pi (R^2 - r^2))"),
             Output("i_x", "m^4", "second moment about the centroidal axis parallel to the diameter"),
             Output("i_diameter", "m^4", "second moment about the diameter pi (R^4 - r^4) / 8"),
             Output("i_y", "m^4", "second moment about the axis of symmetry pi (R^4 - r^4) / 8"),
             Output("s_x_curved", "m^3", "section modulus to the top of the curved edge"),
             Output("s_x_flat", "m^3", "section modulus to the flat (diameter) edge")],
    formula=["A = pi (R^2 - r^2) / 2", "y_c = 4 (R^3 - r^3) / (3 pi (R^2 - r^2))", "I_dia = I_sym = pi (R^4 - r^4)/8",
             "I_xc = I_dia - A y_c^2 (solid: (pi/8 - 8/(9 pi)) R^4)"],
    assumptions=["half of a full disc / ring cut along a diameter"],
    citations=[C_GERE_PLANE, C_BEER_CENTROID],
    confidence="high",
    constraints=[Constraint("inner_radius < radius", lambda v: v["inner_radius"] is None or
                            v["inner_radius"] < v["radius"], fix="the inner radius must be smaller")],
    tags=["semicircle", "half circle", "half disc", "half ring", "half tube", "section properties", "centroid",
          "D shape", "moment of inertia"],
    golden=[
        Golden({"radius": "1 m"}, {"centroid_y": 0.4244131816, "i_x": 0.1097569606, "i_diameter": 0.3926990817},
               rel_tol=1e-9, source="hand: yc = 4/(3 pi) = 0.424413; Ixc = (pi/8 - 8/(9 pi)) R^4 = 0.392699 - "
                                    "0.282942 = 0.109757; I_dia = pi/8 = 0.392699", kind="hand"),
        Golden({"radius": "2 m", "inner_radius": "1 m"}, {"area": 4.71238898, "i_diameter": 5.890486225,
                                                          "centroid_y": 0.99029742},
               rel_tol=1e-7, source="hand: A = pi (4 - 1)/2 = 4.712389; I_dia = pi (16 - 1)/8 = 5.890486; yc = "
                                    "4*(8 - 1)/(3 pi (4 - 1)) = 28/(9 pi) = 0.9902974", kind="hand"),
    ],
)
def section_semicircle(radius, inner_radius):
    R, r = radius, inner_radius or 0.0
    a = math.pi * (R * R - r * r) / 2
    yc = 4 * (R ** 3 - r ** 3) / (3 * math.pi * (R * R - r * r))
    idia = math.pi * (R ** 4 - r ** 4) / 8
    ix = idia - a * yc * yc
    return {"area": a, "centroid_y": yc, "i_x": ix, "i_diameter": idia, "i_y": idia, "s_x_curved": ix / (R - yc),
            "s_x_flat": ix / yc}


@calculator(
    id="section_ellipse",
    title="Section properties of an ellipse or elliptical tube (oval section)",
    description="Area, second moments, section moduli and radii of gyration of a solid ellipse or a concentric "
                "elliptical tube with horizontal semi-axis a and vertical semi-axis b.",
    inputs=[Input("semi_axis_x", "m", "horizontal semi-axis a (half width)", gt=0, aliases=("a",)),
            Input("semi_axis_y", "m", "vertical semi-axis b (half height)", gt=0, aliases=("b",)),
            Input("inner_semi_axis_x", "m", "inner horizontal semi-axis (tube)", optional=True, gt=0),
            Input("inner_semi_axis_y", "m", "inner vertical semi-axis (tube)", optional=True, gt=0)],
    outputs=[Output("area", "m^2", "pi (a b - ai bi)"),
             Output("i_x", "m^4", "about the horizontal axis pi (a b^3 - ai bi^3) / 4"),
             Output("i_y", "m^4", "about the vertical axis pi (b a^3 - bi ai^3) / 4"),
             Output("s_x", "m^3", "I_x / b"), Output("s_y", "m^3", "I_y / a"),
             Output("r_x", "m", "sqrt(I_x / A)"), Output("r_y", "m", "sqrt(I_y / A)")],
    formula=["A = pi a b", "I_x = pi a b^3 / 4", "I_y = pi b a^3 / 4 (inner ellipse subtracted for a tube)"],
    assumptions=["concentric, coaxial inner ellipse for a tube"],
    citations=[C_GERE_PLANE],
    confidence="high",
    constraints=[Constraint("give both inner semi-axes or neither, each smaller than the outer one",
                            lambda v: (v["inner_semi_axis_x"] is None) == (v["inner_semi_axis_y"] is None) and
                            (v["inner_semi_axis_x"] is None or (v["inner_semi_axis_x"] < v["semi_axis_x"] and
                                                               v["inner_semi_axis_y"] < v["semi_axis_y"])),
                            fix="for a tube give inner_semi_axis_x and inner_semi_axis_y, both smaller")],
    tags=["ellipse", "elliptical", "oval", "section properties", "moment of inertia", "elliptical tube"],
    golden=[
        Golden({"semi_axis_x": "1 m", "semi_axis_y": "1 m"}, {"i_x": 0.7853981634, "area": 3.141592654},
               rel_tol=1e-9, source="hand: circle r = 1: I = pi r^4/4 = 0.785398", kind="hand"),
        Golden({"semi_axis_x": "20 mm", "semi_axis_y": "10 mm"},
               {"i_x": "15707.96327 mm^4", "i_y": "62831.85307 mm^4", "s_x": "1570.796327 mm^3"}, rel_tol=1e-9,
               source="hand: Ix = pi*20*10^3/4 = 15707.96 mm^4; Iy = pi*10*20^3/4 = 62831.85; Sx = Ix/10 = 1570.80 "
                      "mm^3", kind="hand"),
    ],
)
def section_ellipse(semi_axis_x, semi_axis_y, inner_semi_axis_x, inner_semi_axis_y):
    a, b = semi_axis_x, semi_axis_y
    ai, bi = inner_semi_axis_x or 0.0, inner_semi_axis_y or 0.0
    area = math.pi * (a * b - ai * bi)
    ix = math.pi * (a * b ** 3 - ai * bi ** 3) / 4
    iy = math.pi * (b * a ** 3 - bi * ai ** 3) / 4
    return {"area": area, "i_x": ix, "i_y": iy, "s_x": ix / b, "s_y": iy / a, "r_x": math.sqrt(ix / area),
            "r_y": math.sqrt(iy / area)}


@calculator(
    id="section_channel",
    title="Section properties of a channel (C / U section), sharp corners",
    description="Area, centroid from the back of the web, Ix, Iy, section moduli, radii of gyration and the "
                "thin-wall shear-centre offset of a channel with equal flanges (no fillets or flange taper).",
    inputs=[Input("depth", "m", "overall depth h (web height incl. flanges)", gt=0, aliases=("h",)),
            Input("flange_width", "m", "overall flange width b (incl. web thickness)", gt=0, aliases=("b",)),
            Input("web_thickness", "m", "web thickness t_w", gt=0, aliases=("tw",)),
            Input("flange_thickness", "m", "flange thickness t_f", gt=0, aliases=("tf",))],
    outputs=[Output("area", "m^2", "area"), Output("centroid_x", "m", "centroid distance from the back of the web"),
             Output("i_x", "m^4", "strong-axis second moment"), Output("i_y", "m^4", "weak-axis second moment"),
             Output("s_x", "m^3", "strong-axis section modulus I_x / (h/2)"),
             Output("s_y_min", "m^3", "weak-axis section modulus to the flange tips"),
             Output("r_x", "m", "radius of gyration about x"), Output("r_y", "m", "radius of gyration about y"),
             Output("shear_center_offset", "m", "shear centre distance from the web centreline (outside the web), "
                                                "thin-wall approximation")],
    formula=["I_x = [b h^3 - (b - t_w)(h - 2 t_f)^3] / 12", "x_c, I_y from the outline vertices (Green's theorem)",
             ("e = 3 b'^2 t_f / (h' t_w + 6 b' t_f), b' = b - t_w/2, h' = h - t_f", C_GERE_SHEARCENTER)],
    assumptions=["sharp corners (rolled channels have fillets and tapered flanges: their tabulated values differ "
                 "by a few %)", "shear-centre formula is the thin-walled approximation"],
    citations=[C_GERE_PLANE, C_KREYSZIG_GREEN, C_GERE_SHEARCENTER],
    confidence="high",
    constraints=[Constraint("2 t_f < h and t_w < b", lambda v: 2 * v["flange_thickness"] < v["depth"] and
                            v["web_thickness"] < v["flange_width"], fix="check the dimensions")],
    tags=["channel", "C channel", "U channel", "C section", "section properties", "moment of inertia",
          "shear center", "extrusion", "sheet metal"],
    golden=[
        Golden({"depth": "100 mm", "flange_width": "50 mm", "web_thickness": "5 mm", "flange_thickness": "8 mm"},
               {"area": "1220 mm^2", "centroid_x": "17.25409836 mm", "i_x": "1944026.667 mm^4",
                "i_y": "306967.8962 mm^4", "shear_center_offset": "19.76277372 mm"}, rel_tol=1e-8,
               source="hand: A = 2*50*8 + 5*84 = 1220; Ix = (50*100^3 - 45*84^3)/12 = 1944026.67 mm^4; xc = (800*25 + "
                      "420*2.5)/1220 = 17.2541; Iy = 2*(8*50^3/12 + 400*7.7459^2) + 84*5^3/12 + 420*14.7541^2 = "
                      "306967.9; e = 3*47.5^2*8/(92*5 + 6*47.5*8) = 19.763 mm", kind="hand"),
        Golden({"depth": "100 mm", "flange_width": "50 mm", "web_thickness": "5 mm", "flange_thickness": "8 mm"},
               {"s_x": "38880.53333 mm^3", "s_y_min": "9374.238632 mm^3"}, rel_tol=1e-8,
               source="hand: Sx = 1944026.67/50 = 38880.53 mm^3; Sy = 306967.9/(50 - 17.2541) = 9374.24 mm^3",
               kind="hand"),
    ],
)
def section_channel(depth, flange_width, web_thickness, flange_thickness):
    h, b, tw, tf = depth, flange_width, web_thickness, flange_thickness
    p = polygon_props([0.0, b, b, tw, tw, b, b, 0.0], [0.0, 0.0, tf, tf, h - tf, h - tf, h, h], check_simple=False)
    bp, hp = b - tw / 2, h - tf
    return {"area": p["area"], "centroid_x": p["cx"], "i_x": p["ix"], "i_y": p["iy"], "s_x": p["ix"] / (h / 2),
            "s_y_min": p["iy"] / max(p["cx"], b - p["cx"]), "r_x": math.sqrt(p["ix"] / p["area"]),
            "r_y": math.sqrt(p["iy"] / p["area"]), "shear_center_offset": 3 * bp * bp * tf / (hp * tw + 6 * bp * tf)}


@calculator(
    id="section_angle",
    title="Section properties of an angle (L section), equal or unequal legs, with principal axes",
    description="Area, centroid from the heel, Ix, Iy, product of inertia, principal moments (max about u, min about "
                "v), principal-axis angle, minimum radius of gyration (for buckling) and section moduli of a "
                "sharp-cornered angle.",
    inputs=[Input("leg_vertical", "m", "length of the vertical leg (overall)", gt=0, aliases=("a",)),
            Input("leg_horizontal", "m", "length of the horizontal leg (overall)", gt=0, aliases=("b",)),
            Input("thickness", "m", "leg thickness", gt=0, aliases=("t",))],
    outputs=[Output("area", "m^2", "area"),
             Output("centroid_x", "m", "centroid distance from the back of the vertical leg"),
             Output("centroid_y", "m", "centroid distance from the back of the horizontal leg"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis"),
             Output("i_y", "m^4", "second moment about the vertical centroidal axis"),
             Output("i_xy", "m^4", "product of inertia (negative for legs along +x and +y)"),
             Output("i_max", "m^4", "major principal moment I_u"), Output("i_min", "m^4", "minor principal moment I_v"),
             Output("principal_angle", "deg", "angle from +x to the major axis u"),
             Output("r_min", "m", "minimum radius of gyration sqrt(I_v / A)"),
             Output("s_x_min", "m^3", "smaller section modulus about x"),
             Output("s_y_min", "m^3", "smaller section modulus about y")],
    formula=["outline vertices (0,0) (b,0) (b,t) (t,t) (t,a) (0,a); A, centroid, I from Green's theorem",
             ("I_u,v = (Ix+Iy)/2 +- sqrt(((Ix-Iy)/2)^2 + Ixy^2), tan 2 theta = -2 Ixy / (Ix - Iy)", C_BEER_INERTIA)],
    assumptions=["sharp corners (rolled angles have root and toe radii: tabulated values differ by a few %)"],
    citations=[C_KREYSZIG_GREEN, C_BEER_INERTIA],
    confidence="high",
    constraints=[Constraint("thickness < both legs", lambda v: v["thickness"] < min(v["leg_vertical"],
                                                                                  v["leg_horizontal"]),
                            fix="the thickness must be smaller than the leg lengths")],
    tags=["angle", "angle section", "L section", "angle iron", "equal angle", "unequal angle", "principal axes",
          "section properties", "moment of inertia", "minimum radius of gyration", "buckling"],
    golden=[
        Golden({"leg_vertical": "100 mm", "leg_horizontal": "100 mm", "thickness": "10 mm"},
               {"area": "1900 mm^2", "centroid_x": "28.68421053 mm", "i_x": "1800043.86 mm^4",
                "i_max": "2865833.333 mm^4", "i_min": "734254.386 mm^4", "principal_angle": 45.0}, rel_tol=1e-8,
               source="hand: legs 10x100 + 90x10: A = 1900; xc = yc = (1000*5 + 900*55)/1900 = 28.6842; Ix = 10*100^3/"
                      "12 + 1000*21.3158^2 + 90*10^3/12 + 900*23.6842^2 = 1800043.9; Ixy = -1065789.5; I_u,v = "
                      "1800043.9 +- 1065789.5", kind="hand"),
        Golden({"leg_vertical": "100 mm", "leg_horizontal": "50 mm", "thickness": "10 mm"},
               {"centroid_y": "37.14285714 mm", "i_x": "1415238.095 mm^4", "i_y": "240238.0952 mm^4",
                "i_xy": "-321428.5714 mm^4", "principal_angle": 14.34180937}, rel_tol=1e-8,
               source="hand: legs 10x100 + 40x10: A = 1400; yc = (1000*50 + 400*5)/1400 = 37.1429; xc = (1000*5 + "
                      "400*30)/1400 = 12.1429; Ixy = 1000*(5 - 12.1429)(50 - 37.1429) + 400*(30 - 12.1429)(5 - "
                      "37.1429) = -321428.6; theta = 0.5 atan(2*321428.6/(1415238.1 - 240238.1)) = 14.342 deg",
               kind="hand"),
    ],
)
def section_angle(leg_vertical, leg_horizontal, thickness):
    a, b, t = leg_vertical, leg_horizontal, thickness
    p = polygon_props([0.0, b, b, t, t, 0.0], [0.0, 0.0, t, t, a, a], check_simple=False)
    return {"area": p["area"], "centroid_x": p["cx"], "centroid_y": p["cy"], "i_x": p["ix"], "i_y": p["iy"],
            "i_xy": p["ixy"], "i_max": p["i1"], "i_min": p["i2"], "principal_angle": p["theta"],
            "r_min": math.sqrt(p["i2"] / p["area"]), "s_x_min": p["ix"] / max(p["c_top"], p["c_bottom"]),
            "s_y_min": p["iy"] / max(p["c_left"], p["c_right"])}


def _ngon(n: int, circum_r: float, flat_up: bool) -> tuple[list[float], list[float]]:
    off = math.pi / 2 - math.pi / n if flat_up else math.pi / 2
    xs = [circum_r * math.cos(off + 2 * math.pi * k / n) for k in range(n)]
    ys = [circum_r * math.sin(off + 2 * math.pi * k / n) for k in range(n)]
    return xs, ys


@calculator(
    id="section_regular_polygon",
    title="Section properties of a regular polygon bar (hex, octagon, square ...)",
    description="Area and second moment of area of a solid regular n-gon (hex bar stock, octagon, square), which is "
                "the same about every centroidal axis, with the section modulus for a flat facing the bending "
                "direction and for a corner facing it. Give the side or the across-flats size.",
    inputs=[Input("sides", "1", "number of sides n", integer=True, min=3, max=1000, aliases=("n",)),
            Input("side_length", "m", "side length", optional=True, gt=0, aliases=("side",)),
            Input("across_flats", "m", "across-flats size (hex key / wrench size)", optional=True, gt=0,
                  aliases=("af",))],
    outputs=[Output("area", "m^2", "area"),
             Output("i", "m^4", "second moment about any centroidal axis"),
             Output("polar_moment", "m^4", "2 I (polar moment of area, NOT the torsion constant)"),
             Output("radius_of_gyration", "m", "sqrt(I / A)"),
             Output("s_flat_up", "m^3", "section modulus with a flat at the extreme fibre side"),
             Output("s_corner_up", "m^3", "section modulus with a corner at the extreme fibre side")],
    formula=["vertices on the circumscribed circle; A and I from Green's theorem",
             "closed form I = (n s^4 / 192) cot(pi/n) (3 cot^2(pi/n) + 1) (hexagon: 5 sqrt(3) s^4 / 16)"],
    assumptions=["solid section; for regular polygons with n >= 3 the centroidal I is axis-independent"],
    citations=[C_KREYSZIG_GREEN, C_CRC_PLANE],
    confidence="high",
    constraints=[Constraint.exactly(1, ["side_length", "across_flats"])],
    tags=["hexagon", "hex bar", "octagon", "regular polygon", "section properties", "moment of inertia",
          "hex stock", "square bar"],
    golden=[
        Golden({"sides": 4, "side_length": "10 mm"}, {"area": "100 mm^2", "i": "833.3333333 mm^4",
                                                      "s_flat_up": "166.6666667 mm^3"},
               rel_tol=1e-9, source="hand: square a = 10: I = a^4/12 = 833.33 mm^4; S = a^3/6 = 166.67 mm^3",
               kind="hand"),
        Golden({"sides": 6, "side_length": "1 m"}, {"i": 0.5412658774, "s_flat_up": 0.625, "s_corner_up": 0.5412658774,
                                                    "area": 2.598076211},
               rel_tol=1e-9,
               source="hand: hexagon = central rectangle a x sqrt(3)a (I = sqrt(3) a^4/4) + 2 triangles (base sqrt(3) "
                      "a, height a/2, I = (a/2)(sqrt(3)a)^3/48 each = sqrt(3)a^4/32): I = 5 sqrt(3)/16 = 0.541266; "
                      "flat up c = sqrt(3)/2 -> S = 5/8; corner up c = 1 -> S = 0.541266", kind="hand"),
    ],
)
def section_regular_polygon(sides, side_length, across_flats):
    n = sides
    s = side_length if side_length is not None else across_flats * math.tan(math.pi / n)
    rc = s / (2 * math.sin(math.pi / n))
    pf = polygon_props(*_ngon(n, rc, True), check_simple=False)
    pc = polygon_props(*_ngon(n, rc, False), check_simple=False)
    i = 0.5 * (pf["ix"] + pf["iy"])
    return {"area": pf["area"], "i": i, "polar_moment": 2 * i, "radius_of_gyration": math.sqrt(i / pf["area"]),
            "s_flat_up": i / max(pf["c_top"], pf["c_bottom"]), "s_corner_up": i / max(pc["c_top"], pc["c_bottom"])}


@calculator(
    id="area_moment_rotation",
    title="Second moments about rotated axes and principal moments (Mohr's circle for areas)",
    description="Transforms Ix, Iy, Ixy of an area to axes rotated by an angle and finds the principal moments and "
                "the principal-axis angle (unsymmetric bending, angles, Z-sections).",
    inputs=[Input("i_x", "m^4", "second moment about the x axis", min=0,
                  range_note="I_x = integral of y^2 dA cannot be negative"),
            Input("i_y", "m^4", "second moment about the y axis", min=0,
                  range_note="I_y = integral of x^2 dA cannot be negative"),
            Input("i_xy", "m^4", "product of inertia about x, y (may be negative); |I_xy| <= sqrt(I_x I_y)"),
            Input("angle", "deg", "rotation of the new u axis from x (counter-clockwise)", default="0 deg",
                  default_note="0 = report the principal values only")],
    outputs=[Output("i_u", "m^4", "second moment about u"), Output("i_v", "m^4", "second moment about v"),
             Output("i_uv", "m^4", "product of inertia about u, v"), Output("i_1", "m^4", "maximum principal moment"),
             Output("i_2", "m^4", "minimum principal moment"),
             Output("principal_angle", "deg", "angle from x to the axis of i_1"),
             Output("mohr_radius", "m^4", "radius of Mohr's circle")],
    formula=["I_u = (Ix+Iy)/2 + (Ix-Iy)/2 cos 2t - Ixy sin 2t", "I_v = (Ix+Iy)/2 - (Ix-Iy)/2 cos 2t + Ixy sin 2t",
             "I_uv = (Ix-Iy)/2 sin 2t + Ixy cos 2t", "tan 2 t_p = -2 Ixy / (Ix - Iy)"],
    assumptions=["axes through the same origin (usually the centroid)",
                 "a real area has I_x >= 0, I_y >= 0 and I_xy^2 <= I_x I_y: the minimum principal moment "
                 "I_2 = (I_x+I_y)/2 - R is itself an integral of a square (>= 0), and I_2 >= 0 <=> ((I_x+I_y)/2)^2 >= "
                 "((I_x-I_y)/2)^2 + I_xy^2 <=> I_x I_y >= I_xy^2 (about any origin); inputs that break it are refused"],
    citations=[C_BEER_INERTIA],
    confidence="high",
    tags=["Mohr's circle", "principal moments", "principal axes", "rotated axes", "product of inertia",
          "unsymmetric bending", "transformation of moments of inertia"],
    golden=[
        Golden({"i_x": "10 cm^4", "i_y": "4 cm^4", "i_xy": "4 cm^4"},
               {"i_1": "12 cm^4", "i_2": "2 cm^4", "principal_angle": -26.56505118, "mohr_radius": "5 cm^4"},
               rel_tol=1e-9, source="hand: avg 7, R = sqrt(3^2 + 4^2) = 5 -> 12 and 2; t_p = 0.5 atan2(-8, 6) = "
                                    "-26.565 deg", kind="hand"),
        Golden({"i_x": "10 cm^4", "i_y": "4 cm^4", "i_xy": "4 cm^4", "angle": "30 deg"},
               {"i_u": "5.035898385 cm^4", "i_v": "8.964101615 cm^4", "i_uv": "4.598076211 cm^4"}, rel_tol=1e-9,
               source="hand: Iu = 7 + 3 cos 60 - 4 sin 60 = 7 + 1.5 - 3.4641 = 5.0359; Iv = 8.9641; Iuv = 3 sin 60 + "
                      "4 cos 60 = 4.5981", kind="hand"),
        Golden({"i_x": "4 cm^4", "i_y": "1 cm^4", "i_xy": "2 cm^4"}, {"i_1": "5 cm^4", "i_2": 0.0, "mohr_radius":
                                                                       "2.5 cm^4"}, rel_tol=1e-9, abs_tol=1e-20,
               source="hand: limiting case I_xy^2 = I_x I_y = 4 (an area on a straight line): avg 2.5, R = sqrt(1.5^2 + "
                      "2^2) = 2.5 -> I_1 = 5, I_2 = 0", kind="hand"),
        Golden({"i_x": "-10 cm^4", "i_y": "4 cm^4", "i_xy": "4 cm^4"}, raises="RangeError",
               source="a negative second moment is impossible for a real area", kind="hand"),
        Golden({"i_x": "10 cm^4", "i_y": "4 cm^4", "i_xy": "40 cm^4"}, raises="RangeError",
               source="I_xy^2 = 1600 > I_x I_y = 40: impossible for a real area (would give I_2 < 0)", kind="hand"),
    ],
)
def area_moment_rotation(i_x, i_y, i_xy, angle):
    if i_xy * i_xy > i_x * i_y * (1.0 + 1e-12):
        raise RangeError(f"|I_xy| = {fmt_number(abs(i_xy))} m^4 exceeds sqrt(I_x I_y) = "
                         f"{fmt_number(math.sqrt(i_x * i_y))} m^4, which no real area can have (it would give a "
                         "negative principal moment)",
                         fix="check the sign convention and units of I_xy, and that I_x, I_y and I_xy are all about "
                             "the same axes", field="i_xy")
    t = math.radians(2 * angle)
    avg, dif = 0.5 * (i_x + i_y), 0.5 * (i_x - i_y)
    r = math.hypot(dif, i_xy)
    return {"i_u": avg + dif * math.cos(t) - i_xy * math.sin(t), "i_v": avg - dif * math.cos(t) + i_xy * math.sin(t),
            "i_uv": dif * math.sin(t) + i_xy * math.cos(t), "i_1": avg + r, "i_2": max(0.0, avg - r),
            "principal_angle": 0.5 * math.degrees(math.atan2(-2 * i_xy, i_x - i_y)), "mohr_radius": r}
