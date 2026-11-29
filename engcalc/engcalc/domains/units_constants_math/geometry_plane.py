"""Plane geometry: circle, circular segment (chord / sagitta / arc), ellipse (exact perimeter by AGM and
Ramanujan's approximation), regular polygons (across flats / corners), bolt-circle hole coordinates, circle
through three points and point-to-point distance."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._refs import AS64, C_CRC_COORD, C_CRC_PLANE, C_RAMANUJAN

C_AS_AGM = cite(AS64, "Sec. 17.6 (complete elliptic integrals by the arithmetic-geometric mean) and 17.3")


@calculator(
    id="circle_properties",
    title="Circle: diameter, radius, circumference, area (give any one)",
    description="All basic properties of a circle from any one of diameter, radius, circumference or area.",
    inputs=[Input("diameter", "m", "diameter", optional=True, gt=0, aliases=("d",)),
            Input("radius", "m", "radius", optional=True, gt=0, aliases=("r",)),
            Input("circumference", "m", "circumference (perimeter)", optional=True, gt=0),
            Input("area", "m^2", "area", optional=True, gt=0)],
    outputs=[Output("diameter", "m", "diameter"), Output("radius", "m", "radius"),
             Output("circumference", "m", "circumference pi d"), Output("area", "m^2", "area pi d^2 / 4")],
    formula=["C = pi d", "A = pi d^2 / 4 = pi r^2"],
    assumptions=["Euclidean circle"],
    citations=[C_CRC_PLANE],
    confidence="high",
    constraints=[Constraint.exactly(1, ["diameter", "radius", "circumference", "area"])],
    tags=["circle", "area of circle", "circumference", "diameter", "radius", "round"],
    golden=[
        Golden({"diameter": "10 mm"}, {"area": "78.53981634 mm^2", "circumference": "31.41592654 mm"}, rel_tol=1e-9,
               source="hand: A = pi*10^2/4 = 78.5398 mm^2; C = pi*10 = 31.4159 mm", kind="hand"),
        Golden({"area": "1 m^2"}, {"diameter": 1.128379167}, rel_tol=1e-9,
               source="hand: d = sqrt(4/pi) = 1.1283792 m", kind="hand"),
    ],
)
def circle_properties(diameter, radius, circumference, area):
    if diameter is not None:
        d = diameter
    elif radius is not None:
        d = 2 * radius
    elif circumference is not None:
        d = circumference / math.pi
    else:
        d = math.sqrt(4 * area / math.pi)
    return {"diameter": d, "radius": d / 2, "circumference": math.pi * d, "area": math.pi * d * d / 4}


@calculator(
    id="circular_segment",
    title="Circular segment / arc: radius, chord, sagitta, angle, arc length, areas (any two)",
    description="Solves a circular segment from any two of radius, chord length, sagitta (segment height) and "
                "central angle: arc length, segment and sector areas, apothem. Use it for arcs, curved parts, bend "
                "radii, lens sag, or finding a radius from a measured chord and height.",
    inputs=[Input("radius", "m", "circle radius", optional=True, gt=0, aliases=("r",)),
            Input("chord", "m", "chord length", optional=True, gt=0, aliases=("c",)),
            Input("sagitta", "m", "segment height (sagitta, rise of the arc above the chord)", optional=True, gt=0,
                  aliases=("height", "h", "sag")),
            Input("angle", "deg", "central angle subtended by the chord", optional=True, gt=0, max=360)],
    outputs=[Output("radius", "m", "radius"), Output("chord", "m", "chord length"),
             Output("sagitta", "m", "segment height"), Output("angle", "deg", "central angle"),
             Output("arc_length", "m", "arc length r theta"), Output("segment_area", "m^2", "segment area"),
             Output("sector_area", "m^2", "sector area r^2 theta / 2"),
             Output("apothem", "m", "distance from centre to chord (signed: negative when the segment is more than "
                                    "half the circle)")],
    formula=["c = 2 r sin(theta/2)", "h = r (1 - cos(theta/2))", "r = (c^2/4 + h^2) / (2 h)",
             "arc = r theta", "segment area = r^2 (theta - sin theta) / 2"],
    assumptions=["theta in radians in the formulas; 0 < theta <= 360 deg"],
    citations=[C_CRC_PLANE],
    confidence="high",
    constraints=[Constraint.exactly(2, ["radius", "chord", "sagitta", "angle"])],
    tags=["circular segment", "arc", "chord", "sagitta", "arc length", "segment area", "sector", "radius from chord",
          "bend", "curve", "lens sag"],
    golden=[
        Golden({"radius": "10 m", "angle": "90 deg"},
               {"chord": 14.14213562, "sagitta": 2.928932188, "arc_length": 15.70796327, "segment_area": 28.53981634,
                "sector_area": 78.53981634}, rel_tol=1e-9,
               source="hand: c = 20 sin 45 = 14.1421; h = 10 (1 - cos 45) = 2.92893; arc = 10 pi/2 = 15.70796; "
                      "segment = 50 (pi/2 - 1) = 28.5398; sector = 50 pi/2 = 78.5398", kind="hand"),
        Golden({"chord": "8 mm", "sagitta": "2 mm"}, {"radius": 0.005, "angle": 106.2602047}, rel_tol=1e-9,
               source="hand: r = (16 + 4)/(2*2) = 5 mm; theta = 2 asin(4/5) = 106.2602 deg", kind="hand"),
        Golden({"radius": "5 mm", "chord": "12 mm"}, raises="RangeError", source="a chord longer than the diameter "
                                                                             "is refused", kind="hand"),
    ],
)
def circular_segment(radius, chord, sagitta, angle):
    r, c, h = radius, chord, sagitta
    th = None if angle is None else math.radians(angle)
    if r is not None and c is not None:
        if c > 2 * r * (1 + 1e-12):
            raise RangeError(f"chord {c:g} m is longer than the diameter {2 * r:g} m", fix="check radius and chord")
        th = 2 * math.asin(min(1.0, c / (2 * r)))
    elif r is not None and h is not None:
        if h > 2 * r * (1 + 1e-12):
            raise RangeError("the sagitta cannot exceed the diameter", fix="check radius and sagitta")
        th = 2 * math.acos(max(-1.0, 1 - h / r))
    elif r is not None:
        pass
    elif c is not None and h is not None:
        r = (c * c / 4 + h * h) / (2 * h)
        th = 2 * math.atan2(c / 2, r - h)
        if th < 0:
            th += 2 * math.pi
    elif c is not None:
        r = c / (2 * math.sin(th / 2))
    else:                                    # sagitta + angle
        if abs(1 - math.cos(th / 2)) < 1e-15:
            raise RangeError("angle too small for this sagitta", fix="give a larger angle")
        r = h / (1 - math.cos(th / 2))
    return {"radius": r, "chord": 2 * r * math.sin(th / 2), "sagitta": r * (1 - math.cos(th / 2)),
            "angle": math.degrees(th), "arc_length": r * th, "segment_area": r * r * (th - math.sin(th)) / 2,
            "sector_area": r * r * th / 2, "apothem": r * math.cos(th / 2)}


def ellipse_perimeter(a: float, b: float) -> float:
    """Exact perimeter 4 a E(e) via the arithmetic-geometric mean (A&S 17.6, Gauss-Kummer form)."""
    a, b = max(a, b), min(a, b)
    an, bn = a, b
    s = 0.5 * (a * a - b * b)
    p2 = 0.5
    for _ in range(60):
        an1, bn1 = 0.5 * (an + bn), math.sqrt(an * bn)
        cn1 = 0.5 * (an - bn)
        p2 *= 2.0
        s += p2 * cn1 * cn1
        an, bn = an1, bn1
        if abs(cn1) < 1e-17 * a:
            break
    # perimeter = 2 pi / AGM * (a^2 - sum_{n>=0} 2^(n-1) c_n^2)
    return 2 * math.pi / an * (a * a - s)


@calculator(
    id="ellipse_properties",
    title="Ellipse: area, exact perimeter, Ramanujan perimeter, eccentricity, foci",
    description="Area, perimeter (exact by the arithmetic-geometric mean, plus Ramanujan's second approximation), "
                "eccentricity and focal distance of an ellipse from its semi-axes.",
    inputs=[Input("semi_major", "m", "semi-axis a (half of one diameter)", gt=0, aliases=("a",)),
            Input("semi_minor", "m", "semi-axis b (half of the other diameter)", gt=0, aliases=("b",))],
    outputs=[Output("area", "m^2", "area pi a b"), Output("perimeter", "m", "exact perimeter", sig=10),
             Output("perimeter_ramanujan", "m", "Ramanujan II approximation", sig=10),
             Output("eccentricity", "1", "e = sqrt(1 - b^2/a^2)"),
             Output("focal_distance", "m", "centre-to-focus distance sqrt(a^2 - b^2)")],
    formula=["A = pi a b", ("P = 2 pi (a^2 - sum 2^(n-1) c_n^2) / AGM(a, b)", C_AS_AGM),
             ("P ~ pi (a+b) [1 + 3h / (10 + sqrt(4 - 3h))], h = ((a-b)/(a+b))^2", C_RAMANUJAN)],
    assumptions=["the larger input is taken as the major semi-axis"],
    citations=[C_CRC_PLANE],
    confidence="high",
    tags=["ellipse", "oval", "perimeter of ellipse", "circumference", "area", "eccentricity", "focus",
          "elliptical"],
    golden=[
        Golden({"semi_major": "2 m", "semi_minor": "1 m"},
               {"area": 6.283185307, "perimeter_ramanujan": 9.688448216, "perimeter": 9.688448220}, rel_tol=1e-9,
               tol={"perimeter_ramanujan": 1e-9},
               source="hand: Ramanujan h = (1/3)^2 = 1/9, 3h = 1/3: P = 3 pi (1 + (1/3)/(10 + sqrt(11/3))) = "
                      "3 pi * 1.02797631 = 9.6884482; exact 4 a E(e^2 = 3/4) = 8*1.2110560 = 9.6884482", kind="hand"),
        Golden({"semi_major": "1 m", "semi_minor": "1 m"}, {"perimeter": 6.283185307, "eccentricity": 0.0},
               rel_tol=1e-9, abs_tol=1e-12, source="hand: circle r = 1: P = 2 pi = 6.283185307", kind="hand"),
    ],
)
def ellipse_properties(semi_major, semi_minor):
    a, b = max(semi_major, semi_minor), min(semi_major, semi_minor)
    h = ((a - b) / (a + b)) ** 2
    pr = math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))
    return {"area": math.pi * a * b, "perimeter": ellipse_perimeter(a, b), "perimeter_ramanujan": pr,
            "eccentricity": math.sqrt(1 - (b / a) ** 2), "focal_distance": math.sqrt(a * a - b * b)}


@calculator(
    id="regular_polygon",
    title="Regular polygon (hexagon, octagon): side, across flats, across corners, area (any one)",
    description="Properties of a regular n-gon from any one of side length, across-flats distance (inscribed "
                "circle diameter, e.g. hex wrench size), across-corners distance (circumscribed diameter) or area.",
    inputs=[Input("sides", "1", "number of sides n (6 = hexagon)", integer=True, min=3, max=10000, aliases=("n",)),
            Input("side_length", "m", "side length", optional=True, gt=0, aliases=("side",)),
            Input("across_flats", "m", "distance across flats (inscribed circle diameter)", optional=True, gt=0,
                  aliases=("af",)),
            Input("across_corners", "m", "distance across corners (circumscribed circle diameter)", optional=True,
                  gt=0, aliases=("ac",)),
            Input("area", "m^2", "area", optional=True, gt=0)],
    outputs=[Output("side_length", "m", "side length s"), Output("across_flats", "m", "2 x apothem"),
             Output("across_corners", "m", "circumscribed diameter"), Output("area", "m^2", "area"),
             Output("perimeter", "m", "n s"), Output("interior_angle", "deg", "interior angle (n - 2) 180 / n"),
             Output("apothem", "m", "centre to mid-side distance")],
    formula=["across corners D = s / sin(pi/n)", "across flats F = s / tan(pi/n)", "area = n s F / 4"],
    assumptions=["regular (equal sides and angles) convex polygon"],
    citations=[C_CRC_PLANE],
    confidence="high",
    constraints=[Constraint.exactly(1, ["side_length", "across_flats", "across_corners", "area"])],
    tags=["hexagon", "octagon", "polygon", "regular polygon", "across flats", "across corners", "hex", "nut",
          "wrench size", "pentagon", "inscribed circle", "circumscribed circle"],
    golden=[
        Golden({"sides": 6, "side_length": "10 mm"},
               {"across_flats": "17.32050808 mm", "across_corners": "20 mm", "area": "259.8076211 mm^2",
                "interior_angle": 120.0}, rel_tol=1e-9,
               source="hand: hexagon s = 10: AF = 10*sqrt(3) = 17.3205; AC = 2 s = 20; area = 3 sqrt(3)/2 * 100 = "
                      "259.8076", kind="hand"),
        Golden({"sides": 4, "across_flats": "10 mm"}, {"side_length": "10 mm", "across_corners": "14.14213562 mm"},
               rel_tol=1e-9, source="hand: square AF = side = 10; diagonal = 10 sqrt(2) = 14.1421", kind="hand"),
    ],
)
def regular_polygon(sides, side_length, across_flats, across_corners, area):
    n = sides
    t = math.pi / n
    if side_length is not None:
        s = side_length
    elif across_flats is not None:
        s = across_flats * math.tan(t)
    elif across_corners is not None:
        s = across_corners * math.sin(t)
    else:
        s = math.sqrt(4 * area * math.tan(t) / n)
    f = s / math.tan(t)
    return {"side_length": s, "across_flats": f, "across_corners": s / math.sin(t), "area": n * s * f / 4,
            "perimeter": n * s, "interior_angle": (n - 2) * 180.0 / n, "apothem": f / 2}


@calculator(
    id="bolt_circle_pattern",
    title="Bolt circle (PCD) hole coordinates and hole-to-hole spacing",
    description="X/Y coordinates of N equally spaced holes on a bolt / pitch circle diameter, the chord distance "
                "between adjacent holes and the angular step (CAD, CNC, drilling jigs, flanges, motor mounts).",
    inputs=[Input("pitch_diameter", "m", "bolt circle / pitch circle diameter (PCD)", gt=0, aliases=("pcd", "d")),
            Input("holes", "1", "number of holes", integer=True, min=1, max=1000, aliases=("n",)),
            Input("start_angle", "deg", "angle of the first hole from +x, counter-clockwise", default="0 deg",
                  default_note="first hole on the +x axis"),
            Input("center_x", "m", "x of the circle centre", default="0 m", default_note="pattern centred at the origin"),
            Input("center_y", "m", "y of the circle centre", default="0 m", default_note="pattern centred at the origin")],
    outputs=[Output("x", "m", "hole x coordinates", many=True, sig=10),
             Output("y", "m", "hole y coordinates", many=True, sig=10),
             Output("angle_step", "deg", "angle between adjacent holes 360/N"),
             Output("chord", "m", "straight-line distance between adjacent holes D sin(pi/N)")],
    formula=["x_i = cx + (D/2) cos(t0 + i 360/N)", "y_i = cy + (D/2) sin(t0 + i 360/N)", "chord = D sin(pi / N)"],
    assumptions=["equal angular spacing; angles counter-clockwise from +x"],
    citations=[C_CRC_COORD],
    confidence="high",
    tags=["bolt circle", "PCD", "pitch circle diameter", "hole pattern", "flange", "drilling", "coordinates",
          "CNC", "polar array"],
    golden=[
        Golden({"pitch_diameter": "100 mm", "holes": 4},
               {"x": [0.05, 0.0, -0.05, 0.0], "y": [0.0, 0.05, 0.0, -0.05], "chord": 0.07071067812,
                "angle_step": 90.0}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: r = 50 mm at 0, 90, 180, 270 deg; chord = 100 sin 45 = 70.71068 mm", kind="hand"),
        Golden({"pitch_diameter": "50 mm", "holes": 6, "start_angle": "30 deg"},
               {"chord": 0.025, "x": [0.02165063509, 0.0, -0.02165063509, -0.02165063509, 0.0, 0.02165063509]},
               rel_tol=1e-9, abs_tol=1e-12,
               source="hand: chord = 50 sin 30 = 25 mm; x = 25 cos(30 + 60 i) mm = 21.65064, 0, -21.65064, ...",
               kind="hand"),
    ],
)
def bolt_circle_pattern(pitch_diameter, holes, start_angle, center_x, center_y):
    r = pitch_diameter / 2
    xs, ys = [], []
    for i in range(holes):
        a = (start_angle + i * 360.0 / holes) % 360.0
        q = a / 90.0
        if abs(q - round(q)) < 1e-12:
            c, s = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)][int(round(q)) % 4]
        else:
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        xs.append(center_x + r * c)
        ys.append(center_y + r * s)
    return {"x": xs, "y": ys, "angle_step": 360.0 / holes,
            "chord": pitch_diameter * math.sin(math.pi / holes) if holes > 1 else 0.0}


@calculator(
    id="circle_from_three_points",
    title="Circle through three points: centre, radius, diameter",
    description="Centre and radius of the circle through three measured points (reverse-engineering an arc or a "
                "hole from three coordinates, CMM / caliper measurements).",
    inputs=[Input("x1", "m", "point 1 x"), Input("y1", "m", "point 1 y"),
            Input("x2", "m", "point 2 x"), Input("y2", "m", "point 2 y"),
            Input("x3", "m", "point 3 x"), Input("y3", "m", "point 3 y")],
    outputs=[Output("center_x", "m", "centre x"), Output("center_y", "m", "centre y"),
             Output("radius", "m", "radius"), Output("diameter", "m", "diameter")],
    formula=["centre = intersection of the perpendicular bisectors: D = 2 (x1 (y2 - y3) + x2 (y3 - y1) + x3 (y1 - y2))",
             "ux = [(x1^2 + y1^2)(y2 - y3) + (x2^2 + y2^2)(y3 - y1) + (x3^2 + y3^2)(y1 - y2)] / D, uy analogous"],
    assumptions=["the three points are distinct and not collinear"],
    citations=[C_CRC_COORD],
    confidence="high",
    tags=["circle from 3 points", "three point circle", "circumcircle", "arc centre", "radius from points",
          "reverse engineering", "CMM"],
    golden=[
        Golden({"x1": "0 m", "y1": "0 m", "x2": "2 m", "y2": "0 m", "x3": "0 m", "y3": "2 m"},
               {"center_x": 1.0, "center_y": 1.0, "radius": 1.414213562}, rel_tol=1e-9,
               source="hand: right angle at the origin -> hypotenuse (2,0)-(0,2) is a diameter: centre (1,1), "
                      "r = sqrt(2)", kind="hand"),
        Golden({"x1": "5 mm", "y1": "0 mm", "x2": "0 mm", "y2": "5 mm", "x3": "-5 mm", "y3": "0 mm"},
               {"center_x": 0.0, "center_y": 0.0, "diameter": 0.01}, rel_tol=1e-9, abs_tol=1e-15,
               source="hand: three points on x^2 + y^2 = 25 mm^2: centre (0,0), d = 10 mm", kind="hand"),
        Golden({"x1": "0 m", "y1": "0 m", "x2": "1 m", "y2": "1 m", "x3": "2 m", "y3": "2 m"}, raises="RangeError",
               source="collinear points have no circle", kind="hand"),
    ],
)
def circle_from_three_points(x1, y1, x2, y2, x3, y3):
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    scale = max(abs(v) for v in (x1, y1, x2, y2, x3, y3)) or 1.0
    if abs(d) <= 1e-12 * scale * scale:
        raise RangeError("the three points are collinear (or coincident): no unique circle",
                         fix="measure three distinct points spread along the arc")
    s1, s2, s3 = x1 * x1 + y1 * y1, x2 * x2 + y2 * y2, x3 * x3 + y3 * y3
    ux = (s1 * (y2 - y3) + s2 * (y3 - y1) + s3 * (y1 - y2)) / d
    uy = (s1 * (x3 - x2) + s2 * (x1 - x3) + s3 * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    return {"center_x": ux, "center_y": uy, "radius": r, "diameter": 2 * r}


@calculator(
    id="point_distance",
    title="Distance between two points in 2-D or 3-D, direction and midpoint",
    description="Straight-line distance, coordinate differences, planar direction angle, elevation angle and "
                "midpoint between two points (z optional for 2-D).",
    inputs=[Input("x1", "m", "point 1 x"), Input("y1", "m", "point 1 y"),
            Input("z1", "m", "point 1 z", default="0 m", default_note="2-D when both z are omitted"),
            Input("x2", "m", "point 2 x"), Input("y2", "m", "point 2 y"),
            Input("z2", "m", "point 2 z", default="0 m", default_note="2-D when both z are omitted")],
    outputs=[Output("distance", "m", "3-D distance"), Output("dx", "m", "x2 - x1"), Output("dy", "m", "y2 - y1"),
             Output("dz", "m", "z2 - z1"), Output("planar_distance", "m", "distance in the x-y plane"),
             Output("direction", "deg", "direction in the x-y plane, atan2(dy, dx)"),
             Output("elevation", "deg", "angle above the x-y plane"),
             Output("mid_x", "m", "midpoint x"), Output("mid_y", "m", "midpoint y"), Output("mid_z", "m", "midpoint z")],
    formula=["d = sqrt(dx^2 + dy^2 + dz^2)", "direction = atan2(dy, dx)", "elevation = atan2(dz, sqrt(dx^2 + dy^2))"],
    assumptions=["Cartesian coordinates in one length unit"],
    citations=[C_CRC_COORD],
    confidence="high",
    tags=["distance", "distance between points", "pythagoras", "3D distance", "midpoint", "direction", "bearing"],
    golden=[
        Golden({"x1": "0 m", "y1": "0 m", "x2": "3 m", "y2": "4 m"}, {"distance": 5.0, "direction": 53.13010235},
               rel_tol=1e-9, source="hand: sqrt(9 + 16) = 5; atan2(4, 3) = 53.1301 deg", kind="hand"),
        Golden({"x1": "1 m", "y1": "2 m", "z1": "3 m", "x2": "4 m", "y2": "6 m", "z2": "15 m"},
               {"distance": 13.0, "mid_z": 9.0}, rel_tol=1e-12, source="hand: sqrt(9 + 16 + 144) = 13", kind="hand"),
    ],
)
def point_distance(x1, y1, z1, x2, y2, z2):
    dx, dy, dz = x2 - x1, y2 - y1, z2 - z1
    p = math.hypot(dx, dy)
    return {"distance": math.sqrt(dx * dx + dy * dy + dz * dz), "dx": dx, "dy": dy, "dz": dz,
            "planar_distance": p, "direction": math.degrees(math.atan2(dy, dx)),
            "elevation": math.degrees(math.atan2(dz, p)), "mid_x": (x1 + x2) / 2, "mid_y": (y1 + y2) / 2,
            "mid_z": (z1 + z2) / 2}
