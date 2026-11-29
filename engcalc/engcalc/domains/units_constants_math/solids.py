"""Solid geometry: volumes and surface areas of boxes, cylinders / tubes, spheres / shells, spherical caps,
cones / frusta, rectangular pyramids / frusta, tori (O-rings), ellipsoids (exact surface by Carlson elliptic
integrals), regular prisms (hex bar), partially filled horizontal cylindrical tanks and Pappus-Guldinus
solids of revolution. For mass use materials.part_mass with the volume."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._refs import C_BEER_CENTROID, C_CRC_SOLIDS, DLMF

C_DLMF_ELLIPSOID = cite(DLMF, "Sec. 19.33 (surface area of a triaxial ellipsoid in terms of F and E) and Sec. 19.25 / "
                              "19.36 (Legendre integrals via Carlson's R_F, R_D and the duplication algorithm)",
                        url="https://dlmf.nist.gov/19.33")
C_CARLSON = cite("B. C. Carlson, Numerical computation of real or complex elliptic integrals, Numerical Algorithms "
                 "10, 13-26 (1995)", "Algorithms for R_F and R_D (duplication theorem + Taylor series)")


def _rf(x: float, y: float, z: float) -> float:
    for _ in range(200):
        sx, sy, sz = math.sqrt(x), math.sqrt(y), math.sqrt(z)
        lam = sx * (sy + sz) + sy * sz
        x, y, z = 0.25 * (x + lam), 0.25 * (y + lam), 0.25 * (z + lam)
        ave = (x + y + z) / 3.0
        dx, dy, dz = (ave - x) / ave, (ave - y) / ave, (ave - z) / ave
        if max(abs(dx), abs(dy), abs(dz)) < 1e-4:
            break
    e2, e3 = dx * dy - dz * dz, dx * dy * dz
    return (1.0 + (e2 / 24.0 - 0.1 - 3.0 * e3 / 44.0) * e2 + e3 / 14.0) / math.sqrt(ave)


def _rd(x: float, y: float, z: float) -> float:
    s, fac = 0.0, 1.0
    for _ in range(200):
        sx, sy, sz = math.sqrt(x), math.sqrt(y), math.sqrt(z)
        lam = sx * (sy + sz) + sy * sz
        s += fac / (sz * (z + lam))
        fac *= 0.25
        x, y, z = 0.25 * (x + lam), 0.25 * (y + lam), 0.25 * (z + lam)
        ave = 0.2 * (x + y + 3.0 * z)
        dx, dy, dz = (ave - x) / ave, (ave - y) / ave, (ave - z) / ave
        if max(abs(dx), abs(dy), abs(dz)) < 1e-4:
            break
    c1, c2, c3, c4 = 3.0 / 14.0, 1.0 / 6.0, 9.0 / 22.0, 3.0 / 26.0
    c5, c6 = 0.25 * c3, 1.5 * c4
    ea, eb = dx * dy, dz * dz
    ec, ed = ea - eb, ea - 6.0 * eb
    ee = ed + ec + ec
    return 3.0 * s + fac * (1.0 + ed * (-c1 + c5 * ed - c6 * dz * ee) + dz * (c2 * ee + dz * (-c3 * ec + dz * c4 * ea))) \
        / (ave * math.sqrt(ave))


def ellipsoid_surface(a: float, b: float, c: float) -> float:
    a, b, c = sorted((a, b, c), reverse=True)
    if a - c <= 1e-14 * a:
        return 4.0 * math.pi * a * a
    cphi = c / a
    phi = math.acos(cphi)
    sphi = math.sin(phi)
    k2 = (a * a * (b * b - c * c)) / (b * b * (a * a - c * c))
    q = 1.0 - k2 * sphi * sphi
    f = sphi * _rf(cphi * cphi, q, 1.0)
    e = f - k2 * sphi ** 3 * _rd(cphi * cphi, q, 1.0) / 3.0
    return 2.0 * math.pi * c * c + 2.0 * math.pi * a * b / sphi * (e * sphi * sphi + f * cphi * cphi)


@calculator(
    id="solid_box",
    title="Rectangular box / cuboid: volume, surface area, space diagonal",
    description="Volume, total surface area and space diagonal of a rectangular block (enclosures, stock, packing).",
    inputs=[Input("length", "m", "length", gt=0, aliases=("l",)), Input("width", "m", "width", gt=0, aliases=("w",)),
            Input("height", "m", "height", gt=0, aliases=("h",))],
    outputs=[Output("volume", "m^3", "l w h"), Output("surface_area", "m^2", "2 (lw + lh + wh)"),
             Output("space_diagonal", "m", "sqrt(l^2 + w^2 + h^2)")],
    formula=["V = l w h", "S = 2 (l w + l h + w h)", "d = sqrt(l^2 + w^2 + h^2)"],
    assumptions=["sharp-edged rectangular block"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    tags=["box", "cuboid", "rectangular prism", "volume", "surface area", "block", "diagonal"],
    golden=[
        Golden({"length": "2 m", "width": "3 m", "height": "6 m"}, {"volume": 36.0, "surface_area": 72.0,
                                                                     "space_diagonal": 7.0},
               rel_tol=1e-12, source="hand: V = 2*3*6 = 36; S = 2(6 + 12 + 18) = 72; d = sqrt(4 + 9 + 36) = 7",
               kind="hand"),
        Golden({"length": "100 mm", "width": "50 mm", "height": "20 mm"}, {"volume": "100000 mm^3"}, rel_tol=1e-12,
               source="hand: 100*50*20 = 1e5 mm^3", kind="hand"),
    ],
)
def solid_box(length, width, height):
    return {"volume": length * width * height,
            "surface_area": 2 * (length * width + length * height + width * height),
            "space_diagonal": math.sqrt(length ** 2 + width ** 2 + height ** 2)}


@calculator(
    id="solid_cylinder",
    title="Cylinder or tube: volume, lateral and total surface area",
    description="Volume (material volume for a tube), outer lateral area, end areas and total surface area of a "
                "solid cylinder or a round tube (give inner_diameter). Use the volume with a density for mass.",
    inputs=[Input("diameter", "m", "outer diameter", gt=0, aliases=("d", "od")),
            Input("length", "m", "length / height", gt=0, aliases=("h", "l")),
            Input("inner_diameter", "m", "inner diameter for a tube (omit for a solid cylinder)", optional=True,
                  min=0, aliases=("id",))],
    outputs=[Output("volume", "m^3", "material volume"), Output("lateral_area", "m^2", "outer curved area pi D L"),
             Output("inner_lateral_area", "m^2", "inner curved area pi d L (0 for solid)"),
             Output("end_area", "m^2", "area of one end face"), Output("total_area", "m^2", "all surfaces"),
             Output("enclosed_volume", "m^3", "volume inside the bore (tube capacity), 0 for solid")],
    formula=["V = pi (D^2 - d^2) L / 4", "A_lat = pi D L", "A_end = pi (D^2 - d^2) / 4"],
    assumptions=["right circular cylinder, concentric bore"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    constraints=[Constraint("inner_diameter < diameter", lambda v: v["inner_diameter"] is None or
                            v["inner_diameter"] < v["diameter"], fix="the bore must be smaller than the outside")],
    tags=["cylinder", "tube", "pipe", "rod", "volume", "surface area", "round bar", "capacity"],
    golden=[
        Golden({"diameter": "100 mm", "length": "200 mm"},
               {"volume": "1570796.327 mm^3", "lateral_area": "62831.85307 mm^2", "total_area": "78539.81634 mm^2"},
               rel_tol=1e-9, source="hand: V = pi*100^2*200/4 = 1.5708e6 mm^3; A_lat = pi*100*200 = 62831.9; total = "
                                    "62831.9 + 2*7853.98 = 78539.8 mm^2", kind="hand"),
        Golden({"diameter": "2 m", "length": "1 m", "inner_diameter": "1 m"}, {"volume": 2.35619449,
                                                                              "enclosed_volume": 0.7853981634},
               rel_tol=1e-9, source="hand: pi (4 - 1)/4 = 2.356194; bore pi/4 = 0.785398", kind="hand"),
    ],
)
def solid_cylinder(diameter, length, inner_diameter):
    d_i = inner_diameter or 0.0
    end = math.pi * (diameter ** 2 - d_i ** 2) / 4
    lat, ilat = math.pi * diameter * length, math.pi * d_i * length
    return {"volume": end * length, "lateral_area": lat, "inner_lateral_area": ilat, "end_area": end,
            "total_area": lat + ilat + 2 * end, "enclosed_volume": math.pi * d_i ** 2 * length / 4}


@calculator(
    id="solid_sphere",
    title="Sphere or spherical shell: volume, surface area",
    description="Volume and surface area of a sphere, or material volume of a hollow sphere (give inner_diameter).",
    inputs=[Input("diameter", "m", "outer diameter", gt=0, aliases=("d",)),
            Input("inner_diameter", "m", "inner diameter of a hollow sphere", optional=True, min=0)],
    outputs=[Output("volume", "m^3", "material volume pi (D^3 - d^3) / 6"),
             Output("surface_area", "m^2", "outer surface pi D^2"),
             Output("enclosed_volume", "m^3", "volume inside the cavity")],
    formula=["V = pi D^3 / 6", "S = pi D^2"],
    assumptions=["concentric cavity"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    constraints=[Constraint("inner_diameter < diameter", lambda v: v["inner_diameter"] is None or
                            v["inner_diameter"] < v["diameter"], fix="the cavity must be smaller")],
    tags=["sphere", "ball", "spherical shell", "hollow sphere", "volume", "surface area"],
    golden=[
        Golden({"diameter": "2 m"}, {"volume": 4.188790205, "surface_area": 12.56637061}, rel_tol=1e-9,
               source="hand: r = 1: V = 4/3 pi = 4.18879; S = 4 pi = 12.56637", kind="hand"),
        Golden({"diameter": "10 mm", "inner_diameter": "8 mm"}, {"volume": "255.516202492 mm^3"}, rel_tol=1e-9,
               source="hand: pi (1000 - 512)/6 = pi*488/6 = 1533.0972/6 = 255.5162 mm^3", kind="hand"),
    ],
)
def solid_sphere(diameter, inner_diameter):
    d_i = inner_diameter or 0.0
    return {"volume": math.pi * (diameter ** 3 - d_i ** 3) / 6, "surface_area": math.pi * diameter ** 2,
            "enclosed_volume": math.pi * d_i ** 3 / 6}


@calculator(
    id="spherical_cap",
    title="Spherical cap / dome / partially filled spherical tank: volume and areas",
    description="Volume and curved area of a spherical cap of height h cut from a sphere of radius R (domes, lens "
                "segments, dished ends, liquid volume in a spherical tank filled to depth h).",
    inputs=[Input("sphere_radius", "m", "radius R of the sphere", gt=0, aliases=("r",)),
            Input("cap_height", "m", "cap height h (liquid depth for a tank), 0 < h <= 2R", gt=0,
                  aliases=("h", "depth"))],
    outputs=[Output("volume", "m^3", "pi h^2 (3R - h) / 3"), Output("curved_area", "m^2", "2 pi R h"),
             Output("base_radius", "m", "radius of the flat base circle sqrt(h (2R - h))"),
             Output("fill_fraction", "%", "volume as % of the full sphere")],
    formula=["V = pi h^2 (3R - h) / 3", "A = 2 pi R h", "a = sqrt(h (2R - h))"],
    assumptions=["perfect sphere"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    constraints=[Constraint("cap_height <= 2 sphere_radius", lambda v: v["cap_height"] <= 2 * v["sphere_radius"],
                            fix="the cap cannot be taller than the sphere diameter")],
    tags=["spherical cap", "dome", "spherical segment", "spherical tank", "tank volume", "lens", "dished head"],
    golden=[
        Golden({"sphere_radius": "1 m", "cap_height": "1 m"}, {"volume": 2.094395102, "fill_fraction": 50.0,
                                                               "base_radius": 1.0},
               rel_tol=1e-9, source="hand: hemisphere: pi*1*(3 - 1)/3 = 2.094395 = half of 4.18879", kind="hand"),
        Golden({"sphere_radius": "5 m", "cap_height": "2 m"}, {"volume": 54.45427266, "curved_area": 62.83185307,
                                                               "base_radius": 4.0},
               rel_tol=1e-9, source="hand: V = pi*2^2*(15 - 2)/3 = 52 pi/3 = 54.45427; A = 2 pi*5*2 = 62.83185; "
                                    "a = sqrt(2*(10 - 2)) = 4", kind="hand"),
    ],
)
def spherical_cap(sphere_radius, cap_height):
    r, h = sphere_radius, cap_height
    v = math.pi * h * h * (3 * r - h) / 3
    return {"volume": v, "curved_area": 2 * math.pi * r * h, "base_radius": math.sqrt(max(0.0, h * (2 * r - h))),
            "fill_fraction": v / (4.0 / 3.0 * math.pi * r ** 3) * 100}


@calculator(
    id="solid_cone_frustum",
    title="Cone or conical frustum: volume, slant height, lateral and total area",
    description="Volume, slant height, lateral (curved) area and total area of a right circular cone (top_diameter "
                "0) or truncated cone / frustum (funnels, hoppers, nozzles, countersinks, lamp shades).",
    inputs=[Input("base_diameter", "m", "bottom diameter D", gt=0, aliases=("d1",)),
            Input("top_diameter", "m", "top diameter d (0 for a full cone)", min=0, aliases=("d2",)),
            Input("height", "m", "perpendicular height h", gt=0, aliases=("h",))],
    outputs=[Output("volume", "m^3", "pi h (D^2 + D d + d^2) / 12"),
             Output("slant_height", "m", "sqrt(((D - d)/2)^2 + h^2)"),
             Output("lateral_area", "m^2", "pi (R + r) s"), Output("total_area", "m^2", "lateral + both end faces"),
             Output("half_angle", "deg", "cone half-angle atan(((D - d)/2) / h)")],
    formula=["V = pi h (R^2 + R r + r^2) / 3", "s = sqrt((R - r)^2 + h^2)", "A_lat = pi (R + r) s"],
    assumptions=["right circular cone / frustum"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    tags=["cone", "frustum", "truncated cone", "volume", "slant height", "lateral area", "funnel", "hopper",
          "countersink", "taper"],
    golden=[
        Golden({"base_diameter": "2 m", "top_diameter": "0 m", "height": "3 m"},
               {"volume": 3.141592654, "slant_height": 3.16227766, "lateral_area": 9.934588266}, rel_tol=1e-9,
               source="hand: R = 1, h = 3: V = pi*1*3/3 = pi; s = sqrt(1 + 9) = 3.1623; A = pi*1*3.1623 = 9.9346",
               kind="hand"),
        Golden({"base_diameter": "100 mm", "top_diameter": "50 mm", "height": "80 mm"},
               {"volume": "366519.1429 mm^3", "slant_height": "83.81527307 mm"}, rel_tol=1e-9,
               source="hand: V = pi*80*(10000 + 5000 + 2500)/12 = 366519.1 mm^3; s = sqrt(25^2 + 80^2) = 83.8153",
               kind="hand"),
    ],
)
def solid_cone_frustum(base_diameter, top_diameter, height):
    big, small = base_diameter / 2, top_diameter / 2
    s = math.hypot(big - small, height)
    lat = math.pi * (big + small) * s
    return {"volume": math.pi * height * (big * big + big * small + small * small) / 3, "slant_height": s,
            "lateral_area": lat, "total_area": lat + math.pi * (big * big + small * small),
            "half_angle": math.degrees(math.atan2(abs(big - small), height))}


@calculator(
    id="solid_pyramid_frustum",
    title="Rectangular pyramid or frustum (prismatoid): volume and areas",
    description="Volume of a pyramid (top 0 x 0) or a frustum between two parallel rectangles a1 x b1 (bottom) and "
                "a2 x b2 (top), exact by the prismatoidal formula even when the rectangles are not similar "
                "(hoppers, chutes, transition ducts, tapered pads).",
    inputs=[Input("bottom_length", "m", "bottom rectangle a1", gt=0), Input("bottom_width", "m", "bottom b1", gt=0),
            Input("top_length", "m", "top rectangle a2 (0 for a pyramid)", min=0),
            Input("top_width", "m", "top b2 (0 for a pyramid)", min=0),
            Input("height", "m", "perpendicular height", gt=0)],
    outputs=[Output("volume", "m^3", "h (A1 + A2 + 4 Am) / 6"), Output("bottom_area", "m^2", "a1 b1"),
             Output("top_area", "m^2", "a2 b2"), Output("lateral_area", "m^2", "area of the four sloping faces")],
    formula=["V = h (A1 + A2 + 4 Am) / 6, Am = ((a1 + a2)/2)((b1 + b2)/2) (prismatoidal formula)",
             "similar rectangles: V = h (A1 + A2 + sqrt(A1 A2)) / 3"],
    assumptions=["centred (right) frustum with plane trapezoidal side faces"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    tags=["pyramid", "frustum", "prismatoid", "hopper", "volume", "truncated pyramid", "chute", "transition"],
    golden=[
        Golden({"bottom_length": "2 m", "bottom_width": "2 m", "top_length": "0 m", "top_width": "0 m",
                "height": "3 m"}, {"volume": 4.0, "bottom_area": 4.0}, rel_tol=1e-12,
               source="hand: pyramid V = A h / 3 = 4*3/3 = 4", kind="hand"),
        Golden({"bottom_length": "4 m", "bottom_width": "3 m", "top_length": "2 m", "top_width": "1.5 m",
                "height": "6 m"}, {"volume": 42.0}, rel_tol=1e-12,
               source="hand: similar rectangles: 6*(12 + 3 + sqrt(36))/3 = 2*21 = 42", kind="hand"),
    ],
)
def solid_pyramid_frustum(bottom_length, bottom_width, top_length, top_width, height):
    a1, b1, a2, b2, h = bottom_length, bottom_width, top_length, top_width, height
    a_1, a_2 = a1 * b1, a2 * b2
    am = (a1 + a2) / 2 * (b1 + b2) / 2
    # two face pairs: trapezoids with parallel sides a1, a2 (slant over the b-offset) and b1, b2
    s_a = math.hypot(h, (b1 - b2) / 2)
    s_b = math.hypot(h, (a1 - a2) / 2)
    lat = (a1 + a2) * s_a + (b1 + b2) * s_b
    return {"volume": h * (a_1 + a_2 + 4 * am) / 6, "bottom_area": a_1, "top_area": a_2, "lateral_area": lat}


@calculator(
    id="solid_torus",
    title="Torus / O-ring: volume and surface area",
    description="Volume and surface area of a torus from the centreline (major) radius and the tube (minor) radius, "
                "or from the O-ring inner diameter and cross-section diameter.",
    inputs=[Input("major_radius", "m", "distance from the torus centre to the tube centre R", optional=True, gt=0),
            Input("minor_radius", "m", "tube radius r", optional=True, gt=0),
            Input("inner_diameter", "m", "O-ring inside diameter ID", optional=True, gt=0, aliases=("id",)),
            Input("cross_section", "m", "O-ring cross-section diameter CS", optional=True, gt=0, aliases=("cs",))],
    outputs=[Output("volume", "m^3", "2 pi^2 R r^2"), Output("surface_area", "m^2", "4 pi^2 R r"),
             Output("major_radius", "m", "R"), Output("minor_radius", "m", "r"),
             Output("outer_diameter", "m", "2 (R + r)")],
    formula=["V = 2 pi^2 R r^2", "S = 4 pi^2 R r", "O-ring: R = (ID + CS)/2, r = CS/2"],
    assumptions=["ring torus (R > r)"],
    citations=[C_CRC_SOLIDS, C_BEER_CENTROID],
    confidence="high",
    constraints=[Constraint("give (major_radius and minor_radius) or (inner_diameter and cross_section)",
                            lambda v: (v["major_radius"] is not None and v["minor_radius"] is not None and
                                       v["inner_diameter"] is None and v["cross_section"] is None) or
                            (v["inner_diameter"] is not None and v["cross_section"] is not None and
                             v["major_radius"] is None and v["minor_radius"] is None),
                            fix="either R and r, or the O-ring ID and CS")],
    tags=["torus", "O-ring", "donut", "ring", "volume", "surface area", "gland", "seal"],
    golden=[
        Golden({"major_radius": "10 m", "minor_radius": "1 m"}, {"volume": 197.392088, "surface_area": 394.784176},
               rel_tol=1e-8, source="hand: V = 2 pi^2*10*1 = 197.392; S = 4 pi^2*10 = 394.784", kind="hand"),
        Golden({"inner_diameter": "20 mm", "cross_section": "2 mm"}, {"major_radius": "11 mm",
                                                                      "volume": "217.1312969 mm^3"},
               rel_tol=1e-9, source="hand: R = (20 + 2)/2 = 11, r = 1: V = 2 pi^2*11*1 = 217.1313 mm^3", kind="hand"),
    ],
)
def solid_torus(major_radius, minor_radius, inner_diameter, cross_section):
    if major_radius is None:
        major_radius, minor_radius = (inner_diameter + cross_section) / 2, cross_section / 2
    if minor_radius >= major_radius:
        raise RangeError("the tube radius must be smaller than the major radius (ring torus)",
                         fix="check R and r")
    return {"volume": 2 * math.pi ** 2 * major_radius * minor_radius ** 2,
            "surface_area": 4 * math.pi ** 2 * major_radius * minor_radius, "major_radius": major_radius,
            "minor_radius": minor_radius, "outer_diameter": 2 * (major_radius + minor_radius)}


@calculator(
    id="solid_ellipsoid",
    title="Ellipsoid / spheroid: volume and exact surface area",
    description="Volume and exact surface area of a triaxial ellipsoid (or prolate / oblate spheroid, sphere) from "
                "its three semi-axes, using incomplete elliptic integrals evaluated with Carlson's algorithms.",
    inputs=[Input("semi_axis_a", "m", "semi-axis a", gt=0, aliases=("a",)),
            Input("semi_axis_b", "m", "semi-axis b", gt=0, aliases=("b",)),
            Input("semi_axis_c", "m", "semi-axis c", gt=0, aliases=("c",))],
    outputs=[Output("volume", "m^3", "4/3 pi a b c"), Output("surface_area", "m^2", "exact surface area", sig=10)],
    formula=["V = 4 pi a b c / 3",
             ("S = 2 pi c^2 + (2 pi a b / sin phi)(E(phi,k) sin^2 phi + F(phi,k) cos^2 phi), a >= b >= c, "
              "cos phi = c/a, k^2 = a^2 (b^2 - c^2) / (b^2 (a^2 - c^2))", C_DLMF_ELLIPSOID),
             ("F = sin phi R_F(cos^2 phi, 1 - k^2 sin^2 phi, 1); E = F - (k^2 sin^3 phi / 3) R_D(...)", C_CARLSON)],
    assumptions=["semi-axes in any order (sorted internally)"],
    citations=[C_CRC_SOLIDS, C_DLMF_ELLIPSOID, C_CARLSON],
    confidence="high",
    tags=["ellipsoid", "spheroid", "prolate", "oblate", "egg", "volume", "surface area", "elliptic integral"],
    golden=[
        Golden({"semi_axis_a": "2 m", "semi_axis_b": "1 m", "semi_axis_c": "1 m"}, {"surface_area": 21.47843533,
                                                                                    "volume": 8.37758041},
               rel_tol=1e-8, source="hand: prolate spheroid closed form S = 2 pi b^2 (1 + a asin(e)/(b e)), e = "
                                    "sqrt(3)/2: 2 pi (1 + 2.309401*1.047198) = 21.478435; V = 4/3 pi*2 = 8.37758",
               kind="hand"),
        Golden({"semi_axis_a": "2 m", "semi_axis_b": "2 m", "semi_axis_c": "1 m"}, {"surface_area": 34.68753081},
               rel_tol=1e-8, source="hand: oblate spheroid S = 2 pi a^2 (1 + (1 - e^2) atanh(e)/e), e = sqrt(3)/2: "
                                    "8 pi (1 + 0.288675*1.316958) = 34.687531", kind="hand"),
        Golden({"semi_axis_a": "3 m", "semi_axis_b": "3 m", "semi_axis_c": "3 m"}, {"surface_area": 113.0973355292},
               rel_tol=1e-10, source="hand: sphere 4 pi 9 = 113.0973", kind="hand"),
    ],
)
def solid_ellipsoid(semi_axis_a, semi_axis_b, semi_axis_c):
    return {"volume": 4 * math.pi * semi_axis_a * semi_axis_b * semi_axis_c / 3,
            "surface_area": ellipsoid_surface(semi_axis_a, semi_axis_b, semi_axis_c)}


@calculator(
    id="solid_regular_prism",
    title="Regular prism (hex / octagon bar stock): volume and surface area",
    description="Volume and surface area of a straight prism with a regular n-gon cross-section, from the side or "
                "the across-flats size (hex bar stock, hex standoffs, octagonal pillars).",
    inputs=[Input("sides", "1", "number of sides n", integer=True, min=3, max=1000),
            Input("length", "m", "prism length", gt=0),
            Input("side_length", "m", "polygon side", optional=True, gt=0),
            Input("across_flats", "m", "across-flats size", optional=True, gt=0, aliases=("af",))],
    outputs=[Output("cross_section_area", "m^2", "n s AF / 4"), Output("volume", "m^3", "area x length"),
             Output("surface_area", "m^2", "2 end faces + n side faces")],
    formula=["A = n s F / 4 with F = s / tan(pi/n)", "V = A L", "S = 2 A + n s L"],
    assumptions=["regular polygon section, square ends"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["side_length", "across_flats"])],
    tags=["hex bar", "hexagonal prism", "prism", "octagon", "bar stock", "standoff", "volume"],
    golden=[
        Golden({"sides": 6, "length": "100 mm", "across_flats": "10 mm"},
               {"cross_section_area": "86.60254038 mm^2", "volume": "8660.254038 mm^3"}, rel_tol=1e-9,
               source="hand: hex area = (sqrt(3)/2) AF^2 = 0.866025*100 = 86.6025 mm^2; V = 8660.25 mm^3", kind="hand"),
        Golden({"sides": 4, "length": "2 m", "side_length": "1 m"}, {"volume": 2.0, "surface_area": 10.0},
               rel_tol=1e-12, source="hand: square bar 1 x 1 x 2: V = 2; S = 2*1 + 4*1*2 = 10", kind="hand"),
    ],
)
def solid_regular_prism(sides, length, side_length, across_flats):
    t = math.pi / sides
    s = side_length if side_length is not None else across_flats * math.tan(t)
    f = s / math.tan(t)
    a = sides * s * f / 4
    return {"cross_section_area": a, "volume": a * length, "surface_area": 2 * a + sides * s * length}


@calculator(
    id="horizontal_tank_fill",
    title="Partially filled horizontal cylindrical tank: liquid volume vs depth",
    description="Liquid volume, fill percentage, wetted perimeter and surface width of a horizontal cylinder with "
                "flat ends filled to a given depth (fuel tanks, pipes running partly full, water butts on their "
                "side). Give the liquid depth, or the fill volume to get the depth.",
    inputs=[Input("diameter", "m", "inside diameter D", gt=0, aliases=("d",)),
            Input("length", "m", "inside length L (flat ends)", gt=0, aliases=("l",)),
            Input("depth", "m", "liquid depth h measured from the bottom", optional=True, min=0, aliases=("h",)),
            Input("volume", "m^3", "liquid volume (to find the depth)", optional=True, min=0)],
    outputs=[Output("depth", "m", "liquid depth"), Output("volume", "m^3", "liquid volume"),
             Output("fill_percent", "%", "percentage of the full volume"),
             Output("full_volume", "m^3", "full capacity pi D^2 L / 4"),
             Output("wetted_area", "m^2", "segment area of the liquid cross-section"),
             Output("wetted_perimeter", "m", "wetted arc length of the cross-section"),
             Output("surface_width", "m", "width of the free liquid surface")],
    formula=["A = R^2 acos((R - h)/R) - (R - h) sqrt(2 R h - h^2)", "V = A L",
             "wetted perimeter = 2 R acos((R - h)/R)", "surface width = 2 sqrt(2 R h - h^2)"],
    assumptions=["flat ends (dished ends add extra volume)", "tank exactly horizontal"],
    citations=[C_CRC_SOLIDS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["depth", "volume"])],
    tags=["tank", "horizontal tank", "tank volume", "fill level", "dipstick", "partially full pipe", "liquid level",
          "cylinder segment"],
    golden=[
        Golden({"diameter": "2 m", "length": "1 m", "depth": "0.5 m"},
               {"wetted_area": 0.6141848493, "volume": 0.6141848493, "fill_percent": 19.55011094}, rel_tol=1e-9,
               source="hand: R = 1, h = 0.5: A = acos(0.5) - 0.5*sqrt(0.75) = 1.047198 - 0.433013 = 0.614185 m^2; "
                      "fill = 0.614185/pi = 19.55 %", kind="hand"),
        Golden({"diameter": "1 m", "length": "2 m", "volume": "0.785398163 m^3"}, {"depth": 0.5, "fill_percent": 50.0},
               rel_tol=1e-7, source="hand: half of the full volume pi*0.25*2 = 1.570796 -> depth = R = 0.5 m",
               kind="hand"),
    ],
)
def horizontal_tank_fill(diameter, length, depth, volume):
    r = diameter / 2
    full = math.pi * r * r * length

    def seg(h):
        return r * r * math.acos(max(-1.0, min(1.0, (r - h) / r))) - (r - h) * math.sqrt(max(0.0, 2 * r * h - h * h))

    if depth is None:
        if volume > full * (1 + 1e-12):
            raise RangeError(f"the volume exceeds the tank capacity {full:g} m^3", fix="check the volume or size")
        target = min(volume, full) / length
        lo, hi = 0.0, diameter
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if seg(mid) < target:
                lo = mid
            else:
                hi = mid
        depth = 0.5 * (lo + hi)
    if depth > diameter * (1 + 1e-12):
        raise RangeError("the depth exceeds the diameter", fix="depth must be between 0 and D")
    h = min(depth, diameter)
    a = seg(h)
    return {"depth": h, "volume": a * length, "fill_percent": a * length / full * 100, "full_volume": full,
            "wetted_area": a, "wetted_perimeter": 2 * r * math.acos(max(-1.0, min(1.0, (r - h) / r))),
            "surface_width": 2 * math.sqrt(max(0.0, 2 * r * h - h * h))}


@calculator(
    id="pappus_guldinus",
    title="Pappus-Guldinus: volume / surface of a solid of revolution from area or curve centroid",
    description="Volume swept by a plane area (or surface swept by a curve) revolved about an axis in its plane: "
                "V = theta r_c A, S = theta r_c L, with r_c the distance of the centroid from the axis (turned "
                "parts, O-ring grooves, lathe profiles, revolved CAD sketches).",
    inputs=[Input("centroid_distance", "m", "distance from the axis to the centroid of the area or curve", gt=0,
                  aliases=("r_c",)),
            Input("area", "m^2", "plane area being revolved", optional=True, gt=0),
            Input("curve_length", "m", "length of the generating curve (for a surface)", optional=True, gt=0),
            Input("angle", "deg", "angle of revolution", default="360 deg", default_note="full revolution",
                  gt=0, max=360)],
    outputs=[Output("volume", "m^3", "theta r_c A (0 if no area given)"),
             Output("surface_area", "m^2", "theta r_c L (0 if no curve length given)"),
             Output("centroid_path", "m", "distance travelled by the centroid theta r_c")],
    formula=["V = theta r_c A", "S = theta r_c L (theta in radians)"],
    assumptions=["the area/curve lies entirely on one side of the axis, in a plane containing the axis"],
    citations=[C_BEER_CENTROID],
    confidence="high",
    constraints=[Constraint("give area and/or curve_length", lambda v: v["area"] is not None or
                            v["curve_length"] is not None, fix="give the revolved area or the curve length")],
    tags=["Pappus", "Guldinus", "solid of revolution", "revolve", "lathe", "turned part", "volume of revolution",
          "surface of revolution", "groove"],
    golden=[
        Golden({"centroid_distance": "10 m", "area": "3.141592654 m^2", "curve_length": "6.283185307 m"},
               {"volume": 197.392088, "surface_area": 394.784176}, rel_tol=1e-8,
               source="hand: torus from a circle r = 1 at R = 10: V = 2 pi*10*pi = 197.392; S = 2 pi*10*2 pi = "
                      "394.784 (matches 2 pi^2 R r^2, 4 pi^2 R r)", kind="hand"),
        Golden({"centroid_distance": "0.5 m", "area": "1 m^2", "angle": "180 deg"}, {"volume": 1.570796327},
               rel_tol=1e-9, source="hand: half revolution: pi*0.5*1 = 1.5708 m^3", kind="hand"),
    ],
)
def pappus_guldinus(centroid_distance, area, curve_length, angle):
    path = math.radians(angle) * centroid_distance
    return {"volume": path * (area or 0.0), "surface_area": path * (curve_length or 0.0), "centroid_path": path}
