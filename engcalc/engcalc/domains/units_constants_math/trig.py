"""Trigonometry helpers: trig functions of an angle, inverse functions, right and oblique triangle solvers,
polar <-> rectangular (any unit), 3-D vector operations, slope / grade / pitch, degrees-minutes-seconds and
2-D rotation of a point."""
from __future__ import annotations

import math

from engcalc.core import (Constraint, DimensionError, EngCalcError, Golden, Input, InputError, Output, Quantity,
                          RangeError, calculator, fmt_number)
from engcalc.core.units import si_unit_text

from ._refs import C_AS_TRIG, C_CRC_COORD, C_CRC_TRIG, C_KREYSZIG_VEC

_EPS = 1e-12


def _ratio_text(num: float, den: float, why: str) -> str:
    """num/den as text with 12 significant digits, or 'undefined (...)' when den = 0 (exact quadrant angles)."""
    return f"undefined ({why})" if den == 0.0 else fmt_number(num / den, 12)


@calculator(
    id="trig_functions",
    title="Sine, cosine, tangent (and sec, csc, cot) of an angle in degrees or radians",
    description="Values of the six trigonometric functions of an angle, plus the angle normalised to 0-360 deg "
                "and its reference angle. Give the angle with a unit ('30 deg', '0.5 rad', '100 gon'). sin and cos "
                "are always numbers; tan, sec, csc and cot are given as text (12 significant digits) because they "
                "are 'undefined' at multiples of 90 deg where cos or sin is 0.",
    inputs=[Input("angle", "deg", "the angle (e.g. '30 deg', '1.2 rad')", min="-1e9 deg", max="1e9 deg")],
    outputs=[Output("sin", "1", "sine", sig=10), Output("cos", "1", "cosine", sig=10),
             Output("tan", "text", "tangent sin/cos (12 significant digits), or 'undefined (cos = 0)'"),
             Output("sec", "text", "secant 1/cos (12 significant digits), or 'undefined (cos = 0)'"),
             Output("csc", "text", "cosecant 1/sin (12 significant digits), or 'undefined (sin = 0)'"),
             Output("cot", "text", "cotangent cos/sin (12 significant digits), or 'undefined (sin = 0)'"),
             Output("undefined", "text", "functions that are undefined at this angle ('none', 'tan, sec' or "
                                         "'csc, cot')"),
             Output("angle_rad", "rad", "the angle in radians", sig=10),
             Output("angle_0_360", "deg", "angle normalised to [0, 360) deg", sig=10),
             Output("reference_angle", "deg", "acute angle to the x-axis (0..90 deg)", sig=10)],
    formula=["sin, cos, tan of the angle; sec = 1/cos, csc = 1/sin, cot = cos/sin",
             "tan and sec are undefined where cos = 0 (odd multiples of 90 deg); csc and cot where sin = 0 "
             "(multiples of 180 deg)"],
    assumptions=["values for multiples of 90 deg are snapped to exact 0 / +-1 to remove floating-point noise"],
    citations=[C_AS_TRIG],
    confidence="high",
    tags=["sin", "cos", "tan", "sine", "cosine", "tangent", "sine cosine tangent", "trig values", "secant",
          "cosecant", "cotangent", "trigonometry", "angle", "degrees", "radians"],
    golden=[
        Golden({"angle": "30 deg"}, {"sin": 0.5, "cos": 0.8660254038, "tan": "0.57735026919", "csc": "2",
                                     "undefined": "none"},
               rel_tol=1e-9, source="hand: sin 30 = 1/2; cos 30 = sqrt(3)/2 = 0.8660254038; tan 30 = 1/sqrt(3) = "
                                    "0.577350269190 (12 s.f.); csc 30 = 1/(1/2) = 2", kind="hand"),
        Golden({"angle": "1 rad"}, {"sin": 0.8414709848, "cos": 0.5403023059}, rel_tol=1e-9,
               source="hand: Taylor series sin 1 = 1 - 1/6 + 1/120 - 1/5040 + 1/362880 - ... = 0.8414709848; "
                      "cos 1 = 1 - 1/2 + 1/24 - 1/720 + 1/40320 - ... = 0.5403023059", kind="hand"),
        Golden({"angle": "-210 deg"}, {"angle_0_360": 150.0, "reference_angle": 30.0, "sin": 0.5}, rel_tol=1e-9,
               source="hand: -210 + 360 = 150 deg; reference angle 180 - 150 = 30; sin(150) = 0.5", kind="hand"),
        Golden({"angle": "90 deg"}, {"sin": 1.0, "cos": 0.0, "tan": "undefined (cos = 0)",
                                     "sec": "undefined (cos = 0)", "csc": "1", "cot": "0", "undefined": "tan, sec"},
               rel_tol=1e-12, source="hand: sin 90 = 1, cos 90 = 0, so tan = sin/cos and sec = 1/cos are undefined; "
                                     "csc = 1/1 = 1, cot = 0/1 = 0",
               kind="hand"),
        Golden({"angle": "0 deg"}, {"sin": 0.0, "cos": 1.0, "tan": "0", "sec": "1", "csc": "undefined (sin = 0)",
                                    "cot": "undefined (sin = 0)", "undefined": "csc, cot"},
               rel_tol=1e-12, source="hand: sin 0 = 0, cos 0 = 1, tan = 0/1 = 0, sec = 1/1 = 1; csc = 1/sin and "
                                     "cot = cos/sin are undefined", kind="hand"),
        Golden({"angle": "270 deg"}, {"sin": -1.0, "cos": 0.0, "csc": "-1", "tan": "undefined (cos = 0)"},
               rel_tol=1e-12, source="hand: sin 270 = -1, cos 270 = 0, csc = 1/(-1) = -1; tan undefined", kind="hand"),
    ],
)
def trig_functions(angle):
    a = angle % 360.0
    q = a / 90.0
    if abs(q - round(q)) < 1e-12:            # exact quadrant angles
        k = int(round(q)) % 4
        s, c = [(0.0, 1.0), (1.0, 0.0), (0.0, -1.0), (-1.0, 0.0)][k]
    else:
        r = math.radians(a)
        s, c = math.sin(r), math.cos(r)
    undefined = [f for f, bad in (("tan", c == 0.0), ("sec", c == 0.0), ("csc", s == 0.0), ("cot", s == 0.0))
                 if bad]
    warnings = []
    if undefined:
        warnings.append(f"{' and '.join(undefined)} are undefined at {fmt_number(angle)} deg "
                        f"({'cos' if c == 0.0 else 'sin'} = 0); they are reported as 'undefined'")
    ref = a % 180.0
    ref = 180.0 - ref if ref > 90.0 else ref
    return {"sin": s, "cos": c, "tan": _ratio_text(s, c, "cos = 0"), "sec": _ratio_text(1.0, c, "cos = 0"),
            "csc": _ratio_text(1.0, s, "sin = 0"), "cot": _ratio_text(c, s, "sin = 0"),
            "undefined": ", ".join(undefined) if undefined else "none",
            "angle_rad": math.radians(angle), "angle_0_360": a, "reference_angle": ref, "_warnings": warnings}


@calculator(
    id="inverse_trig",
    title="Inverse trig: angle from a sine, cosine or tangent value (asin, acos, atan)",
    description="Principal angle whose sine, cosine or tangent is the given ratio (e.g. opposite/hypotenuse), in "
                "degrees and radians, plus the second angle in 0-360 deg with the same function value.",
    inputs=[Input("sin_value", "1", "sine value (-1..1)", optional=True, min=-1, max=1, aliases=("sin",)),
            Input("cos_value", "1", "cosine value (-1..1)", optional=True, min=-1, max=1, aliases=("cos",)),
            Input("tan_value", "1", "tangent value", optional=True, aliases=("tan",))],
    outputs=[Output("angle", "deg", "principal angle", sig=10), Output("angle_rad", "rad", "principal angle",
                                                                        sig=10),
             Output("other_angle", "deg", "the other angle in [0, 360) deg with the same function value", sig=10)],
    formula=["asin in [-90, 90] deg; acos in [0, 180] deg; atan in (-90, 90) deg"],
    assumptions=["principal values (A&S 4.4)"],
    citations=[C_AS_TRIG],
    confidence="high",
    constraints=[Constraint.exactly(1, ["sin_value", "cos_value", "tan_value"])],
    tags=["arcsin", "arccos", "arctan", "asin", "acos", "atan", "inverse sine", "inverse tangent", "angle from ratio"],
    golden=[
        Golden({"sin_value": 0.5}, {"angle": 30.0, "other_angle": 150.0}, rel_tol=1e-10,
               source="hand: asin 0.5 = 30 deg; sin(180 - 30) = 0.5", kind="hand"),
        Golden({"tan_value": 1}, {"angle": 45.0, "other_angle": 225.0, "angle_rad": 0.7853981634}, rel_tol=1e-9,
               source="hand: atan 1 = pi/4 = 45 deg; tan(45 + 180) = 1", kind="hand"),
        Golden({"cos_value": -0.5}, {"angle": 120.0, "other_angle": 240.0}, rel_tol=1e-10,
               source="hand: acos(-0.5) = 120 deg; cos(360 - 120) = -0.5", kind="hand"),
    ],
)
def inverse_trig(sin_value, cos_value, tan_value):
    if sin_value is not None:
        a = math.degrees(math.asin(sin_value))
        other = (180.0 - a) % 360.0
    elif cos_value is not None:
        a = math.degrees(math.acos(cos_value))
        other = (360.0 - a) % 360.0
    else:
        a = math.degrees(math.atan(tan_value))
        other = (a + 180.0) % 360.0
    return {"angle": a, "angle_rad": math.radians(a), "other_angle": other}


@calculator(
    id="right_triangle_solver",
    title="Right triangle solver: legs, hypotenuse, angles, area (give any two)",
    description="Solves a right triangle from any two of: leg a, leg b, hypotenuse c, angle A (opposite leg a). "
                "Returns all sides, both acute angles, area, perimeter and the altitude to the hypotenuse.",
    inputs=[Input("a", "m", "leg a (opposite angle A)", optional=True, gt=0),
            Input("b", "m", "leg b (adjacent to angle A)", optional=True, gt=0),
            Input("c", "m", "hypotenuse c", optional=True, gt=0),
            Input("angle_a", "deg", "acute angle A, opposite leg a", optional=True, gt=0, lt=90)],
    outputs=[Output("a", "m", "leg a"), Output("b", "m", "leg b"), Output("c", "m", "hypotenuse"),
             Output("angle_a", "deg", "angle A (opposite a)"), Output("angle_b", "deg", "angle B = 90 - A"),
             Output("area", "m^2", "area a b / 2"), Output("perimeter", "m", "a + b + c"),
             Output("altitude", "m", "altitude to the hypotenuse a b / c")],
    formula=["c^2 = a^2 + b^2", "sin A = a / c, cos A = b / c, tan A = a / b", "B = 90 deg - A"],
    assumptions=["Euclidean plane triangle with a 90 deg angle between a and b"],
    citations=[C_CRC_TRIG],
    confidence="high",
    constraints=[Constraint.exactly(2, ["a", "b", "c", "angle_a"])],
    tags=["right triangle", "hypotenuse", "pythagoras", "legs", "trigonometry", "rise run", "triangle solver"],
    golden=[
        Golden({"a": "3 m", "b": "4 m"}, {"c": 5.0, "angle_a": 36.86989765, "area": 6.0, "altitude": 2.4},
               rel_tol=1e-9, source="hand: c = sqrt(9 + 16) = 5; A = atan(3/4) = 36.8699 deg; area 6; h = 12/5",
               kind="hand"),
        Golden({"c": "10 mm", "angle_a": "30 deg"}, {"a": 0.005, "b": 0.008660254038}, rel_tol=1e-9,
               source="hand: a = 10 sin 30 = 5 mm; b = 10 cos 30 = 8.660254 mm", kind="hand"),
        Golden({"a": "5 m", "c": "4 m"}, raises="RangeError", source="a leg longer than the hypotenuse is refused",
               kind="hand"),
    ],
)
def right_triangle_solver(a, b, c, angle_a):
    if angle_a is not None:
        t = math.radians(angle_a)
        if a is not None:
            c = a / math.sin(t)
        elif b is not None:
            c = b / math.cos(t)
        a, b = c * math.sin(t), c * math.cos(t)
    elif c is not None:
        leg = a if a is not None else b
        if leg >= c:
            raise RangeError(f"a leg ({leg:g} m) must be shorter than the hypotenuse ({c:g} m)",
                             fix="check which side is the hypotenuse (the longest side, opposite the right angle)")
        other = math.sqrt(c * c - leg * leg)
        a, b = (leg, other) if a is not None else (other, leg)
    else:
        c = math.hypot(a, b)
    aa = math.degrees(math.atan2(a, b))
    return {"a": a, "b": b, "c": c, "angle_a": aa, "angle_b": 90.0 - aa, "area": a * b / 2.0,
            "perimeter": a + b + c, "altitude": a * b / c}


@calculator(
    id="triangle_solver",
    title="Any triangle (oblique) solver: SSS, SAS, ASA, AAS, SSA via laws of sines and cosines",
    description="Solves a general triangle from three of its six parts (sides a, b, c opposite angles A, B, C; at "
                "least one side). Reports the case, all sides and angles, area (Heron), perimeter, inradius and "
                "circumradius. The ambiguous SSA case returns the first solution and describes the second.",
    inputs=[Input("a", "m", "side a (opposite A)", optional=True, gt=0),
            Input("b", "m", "side b (opposite B)", optional=True, gt=0),
            Input("c", "m", "side c (opposite C)", optional=True, gt=0),
            Input("angle_a", "deg", "angle A", optional=True, gt=0, lt=180),
            Input("angle_b", "deg", "angle B", optional=True, gt=0, lt=180),
            Input("angle_c", "deg", "angle C", optional=True, gt=0, lt=180),
            Input("ssa_solution", "text", "which SSA solution to return when two exist", default="acute",
                  default_note="the solution whose unknown angle is acute",
                  choices={"acute": "the solution with the acute unknown angle",
                           "obtuse": "the solution with the obtuse unknown angle"})],
    outputs=[Output("case", "text", "SSS, SAS, ASA, AAS or SSA"),
             Output("a", "m", "side a"), Output("b", "m", "side b"), Output("c", "m", "side c"),
             Output("angle_a", "deg", "angle A"), Output("angle_b", "deg", "angle B"),
             Output("angle_c", "deg", "angle C"), Output("area", "m^2", "area"),
             Output("perimeter", "m", "perimeter"), Output("inradius", "m", "radius of the inscribed circle"),
             Output("circumradius", "m", "radius of the circumscribed circle"),
             Output("solutions", "1", "number of triangles that fit the data (SSA may have 2)", integer=True)],
    formula=["law of cosines c^2 = a^2 + b^2 - 2 a b cos C", "law of sines a / sin A = b / sin B = c / sin C = 2R",
             "A + B + C = 180 deg", "area = sqrt(s (s-a)(s-b)(s-c)), s = (a+b+c)/2; r = area / s"],
    assumptions=["Euclidean plane triangle"],
    citations=[C_CRC_TRIG],
    confidence="high",
    constraints=[Constraint("exactly 3 of a, b, c, angle_a, angle_b, angle_c with at least one side",
                            lambda v: sum(v[k] is not None for k in ("a", "b", "c", "angle_a", "angle_b",
                                                                     "angle_c")) == 3
                            and any(v[k] is not None for k in ("a", "b", "c")),
                            fix="give 3 parts including at least one side (three angles fix only the shape)")],
    tags=["triangle", "law of sines", "law of cosines", "oblique triangle", "SSS", "SAS", "ASA", "AAS", "SSA",
          "heron", "circumradius", "inradius", "triangulation"],
    golden=[
        Golden({"a": "3 m", "b": "4 m", "c": "5 m"},
               {"case": "SSS", "angle_c": 90.0, "area": 6.0, "inradius": 1.0, "circumradius": 2.5}, rel_tol=1e-9,
               source="hand: 3-4-5 right triangle: C = 90 deg, area 6, r = 6/6 = 1, R = 5/2", kind="hand"),
        Golden({"a": "5 m", "b": "7 m", "angle_c": "49 deg"}, {"case": "SAS", "c": 5.2986666},
               rel_tol=1e-6, source="hand: c = sqrt(25 + 49 - 70 cos 49) = sqrt(74 - 45.924134) = 5.2986666",
               kind="hand"),
        Golden({"a": "6 m", "b": "8 m", "angle_a": "35 deg"},
               {"case": "SSA", "solutions": 2, "angle_b": 49.88641, "c": 10.41905}, rel_tol=1e-6,
               source="hand: sin B = 8 sin 35/6 = 0.7647686 -> B = 49.88641 deg (or 130.11359); C = 180 - 35 - "
                      "49.88641 = 95.11359 deg; c = 6 sin C / sin 35 = 6*0.9960195/0.5735764 = 10.41905", kind="hand"),
        Golden({"a": "1 m", "b": "2 m", "c": "5 m"}, raises="RangeError",
               source="sides violating the triangle inequality are refused", kind="hand"),
    ],
)
def triangle_solver(a, b, c, angle_a, angle_b, angle_c, ssa_solution):
    sides = [a, b, c]
    angs = [None if x is None else math.radians(x) for x in (angle_a, angle_b, angle_c)]
    ns, na = sum(x is not None for x in sides), sum(x is not None for x in angs)
    nsol = 1
    warnings = []
    if ns == 3:
        case = "SSS"
        a, b, c = sides
        if not (a + b > c and a + c > b and b + c > a):
            raise RangeError(f"sides {a:g}, {b:g}, {c:g} violate the triangle inequality (each side must be shorter "
                             "than the sum of the other two)", fix="check the side lengths")
        A = math.acos(max(-1.0, min(1.0, (b * b + c * c - a * a) / (2 * b * c))))
        B = math.acos(max(-1.0, min(1.0, (a * a + c * c - b * b) / (2 * a * c))))
        C = math.pi - A - B
    elif ns == 2:
        i = [k for k in range(3) if angs[k] is not None][0]
        if sides[i] is None:                 # the angle is between the two known sides: SAS
            case = "SAS"
            j, k = [m for m in range(3) if m != i]
            s_i = math.sqrt(sides[j] ** 2 + sides[k] ** 2 - 2 * sides[j] * sides[k] * math.cos(angs[i]))
            sides[i] = s_i
            a, b, c = sides
            A = math.acos(max(-1.0, min(1.0, (b * b + c * c - a * a) / (2 * b * c))))
            B = math.acos(max(-1.0, min(1.0, (a * a + c * c - b * b) / (2 * a * c))))
            C = math.pi - A - B
        else:                                # SSA
            case = "SSA"
            j = [m for m in range(3) if sides[m] is not None and m != i][0]
            k = 3 - i - j
            sj = sides[j] * math.sin(angs[i]) / sides[i]
            if sj > 1.0 + 1e-12:
                raise RangeError("no triangle fits these data (the side opposite the given angle is too short)",
                                 fix="check the side and angle values")
            sj = min(1.0, sj)
            aj1 = math.asin(sj)
            aj2 = math.pi - aj1
            opts = [x for x in (aj1, aj2) if angs[i] + x < math.pi - 1e-12]
            if abs(aj1 - aj2) < 1e-12:
                opts = [aj1]
            nsol = len(opts)
            pick = opts[0] if (ssa_solution == "acute" or nsol == 1) else opts[1]
            if nsol == 2:
                other = opts[1] if pick is opts[0] else opts[0]
                ok_ = math.pi - angs[i] - other
                sk_other = sides[i] * math.sin(ok_) / math.sin(angs[i])
                warnings.append(f"ambiguous SSA case: a second triangle exists with the unknown angle = "
                                f"{math.degrees(other):.6g} deg and third side = {sk_other:.6g} m "
                                "(set ssa_solution='obtuse' to get it)")
            angs[j] = pick
            angs[k] = math.pi - angs[i] - pick
            sides[k] = sides[i] * math.sin(angs[k]) / math.sin(angs[i])
            a, b, c = sides
            A, B, C = angs
    else:                                    # one side, two angles: ASA / AAS
        known = [k for k in range(3) if angs[k] is not None]
        missing = 3 - sum(known)
        angs[missing] = math.pi - sum(angs[k] for k in known)
        if angs[missing] <= 0:
            raise RangeError("the two angles add up to 180 deg or more", fix="the three angles must sum to 180 deg")
        i = [k for k in range(3) if sides[k] is not None][0]
        case = "AAS" if angs[i] is not None and i in known else "ASA"
        ratio = sides[i] / math.sin(angs[i])
        sides = [ratio * math.sin(x) for x in angs]
        a, b, c = sides
        A, B, C = angs
    s = (a + b + c) / 2.0
    area = math.sqrt(max(0.0, s * (s - a) * (s - b) * (s - c)))
    return {"case": case, "a": a, "b": b, "c": c, "angle_a": math.degrees(A), "angle_b": math.degrees(B),
            "angle_c": math.degrees(C), "area": area, "perimeter": 2 * s, "inradius": area / s,
            "circumradius": a / (2 * math.sin(A)), "solutions": nsol, "_warnings": warnings}


def _qty(text, name):
    if text is None:
        return None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return Quantity(float(text))
    try:
        return Quantity.parse(str(text))
    except EngCalcError as e:
        raise InputError(f"{name}: {e.message}", fix=e.fix or "write a number and a unit, e.g. '215 km'",
                         field=name) from None


@calculator(
    id="polar_rectangular",
    title="Polar <-> rectangular (vector components, magnitude and direction) in any unit",
    description="Converts a 2-D vector between magnitude + direction angle and x, y components, in any unit "
                "(force '215 N', distance '12 km', velocity '30 m/s', or plain numbers). Give magnitude and angle, "
                "or x and y. The angle is measured counter-clockwise from the +x axis.",
    inputs=[Input("magnitude", "text", "vector magnitude with unit, e.g. '215 km' or '50 N'", optional=True,
                  aliases=("r", "length")),
            Input("angle", "deg", "direction angle from +x, counter-clockwise", optional=True,
                  aliases=("theta", "direction")),
            Input("x", "text", "x component with unit, e.g. '3 m'", optional=True),
            Input("y", "text", "y component with unit, e.g. '4 m'", optional=True)],
    outputs=[Output("x", "1", "x component, in 'unit'", sig=10), Output("y", "1", "y component, in 'unit'", sig=10),
             Output("magnitude", "1", "magnitude, in 'unit'", sig=10),
             Output("angle", "deg", "direction angle in (-180, 180] deg", sig=10),
             Output("angle_0_360", "deg", "direction angle in [0, 360) deg", sig=10),
             Output("unit", "text", "unit of x, y and magnitude (the unit you gave)"),
             Output("summary", "text", "x, y, magnitude with units")],
    formula=["x = r cos(theta), y = r sin(theta)", "r = sqrt(x^2 + y^2), theta = atan2(y, x)"],
    assumptions=["2-D, angle counter-clockwise from +x (for compass bearings: theta = 90 deg - bearing)"],
    citations=[C_CRC_COORD, C_AS_TRIG],
    confidence="high",
    constraints=[Constraint("give (magnitude and angle) or (x and y)",
                            lambda v: (v["magnitude"] is not None and v["angle"] is not None and v["x"] is None and
                                       v["y"] is None) or (v["x"] is not None and v["y"] is not None and
                                                           v["magnitude"] is None and v["angle"] is None),
                            fix="either magnitude + angle, or x + y")],
    tags=["polar", "rectangular", "components", "vector", "magnitude", "direction", "resolve force", "resultant",
          "atan2", "cartesian"],
    golden=[
        Golden({"magnitude": "215 km", "angle": "22 deg"}, {"x": 199.344, "y": 80.5404, "unit": "km"},
               rel_tol=1e-5, source="hand: 215 cos 22 = 215*0.927184 = 199.344; 215 sin 22 = 215*0.374607 = 80.5404",
               kind="hand"),
        Golden({"x": "3 N", "y": "-4 N"}, {"magnitude": 5.0, "angle": -53.13010235, "angle_0_360": 306.8698976},
               rel_tol=1e-9, source="hand: r = sqrt(9 + 16) = 5; atan2(-4, 3) = -53.1301 deg = 306.8699 deg",
               kind="hand"),
        Golden({"x": "3 m", "y": "4 s"}, raises="DimensionError", source="components must share a dimension",
               kind="hand"),
    ],
)
def polar_rectangular(magnitude, angle, x, y):
    if magnitude is not None:
        q = _qty(magnitude, "magnitude")
        unit, scale = _unit_of(magnitude, q)
        r = q.si / scale
        t = math.radians(angle)
        xv, yv = r * math.cos(t), r * math.sin(t)
        if abs(xv) < _EPS * abs(r):
            xv = 0.0
        if abs(yv) < _EPS * abs(r):
            yv = 0.0
    else:
        qx, qy = _qty(x, "x"), _qty(y, "y")
        if qx.dim != qy.dim:
            raise DimensionError(f"x ({qx}) and y ({qy}) have different dimensions", fix="give both in one kind of unit")
        unit, scale = _unit_of(x, qx)
        xv, yv = qx.si / scale, qy.si / scale
        r = math.hypot(xv, yv)
    th = math.degrees(math.atan2(yv, xv))
    sh = "" if unit in ("", "1") else " " + unit
    return {"x": xv, "y": yv, "magnitude": r, "angle": th, "angle_0_360": th % 360.0, "unit": unit,
            "summary": f"x = {fmt_number(xv, 8)}{sh}, y = {fmt_number(yv, 8)}{sh}, |v| = {fmt_number(r, 8)}{sh}"}


def _unit_of(text, q: Quantity) -> tuple[str, float]:
    """Unit text the user wrote (for output) and the SI scale of 1 of that unit."""
    from engcalc.core import parse_value
    if isinstance(text, (int, float)):
        return "1", 1.0
    terms = parse_value(str(text))
    u = terms[0][1]
    if u is None or len(terms) > 1:
        return (si_unit_text(q.dim) if u is not None else "1"), 1.0
    if u.temp == "abs":
        raise InputError("an absolute temperature is not a vector component", fix="use a difference unit")
    return u.text, u.factor


@calculator(
    id="vector_3d_operations",
    title="3-D vector math: magnitude, unit vector, dot product, cross product, angle, projection",
    description="For vectors a and b (2 or 3 components, plain numbers in one consistent unit): magnitudes, unit "
                "vector of a, dot and cross products, the angle between them, the scalar and vector projection of a "
                "on b and the distance between the two points a and b.",
    inputs=[Input("a", "1", "vector a components [ax, ay] or [ax, ay, az]", many=True, min_items=2, max_items=3),
            Input("b", "1", "vector b components (same length as a)", many=True, min_items=2, max_items=3)],
    outputs=[Output("magnitude_a", "1", "|a|", sig=10), Output("magnitude_b", "1", "|b|", sig=10),
             Output("unit_a", "1", "a / |a|", many=True, sig=10), Output("dot", "1", "a . b", sig=10),
             Output("cross", "1", "a x b (3 components; z only is non-zero for 2-D input)", many=True, sig=10),
             Output("angle", "deg", "angle between a and b (0..180 deg)", sig=10),
             Output("projection_a_on_b", "1", "scalar projection (a . b) / |b|", sig=10),
             Output("distance", "1", "|a - b| (distance between the points a and b)", sig=10)],
    formula=["|a| = sqrt(sum a_i^2)", "a . b = sum a_i b_i", "a x b = (a2 b3 - a3 b2, a3 b1 - a1 b3, a1 b2 - a2 b1)",
             "cos(theta) = a . b / (|a| |b|)"],
    assumptions=["Cartesian components in one consistent unit"],
    citations=[C_KREYSZIG_VEC],
    confidence="high",
    constraints=[Constraint("a and b have the same number of components",
                            lambda v: len(v["a"]) == len(v["b"]), fix="give both vectors with 2 or both with 3 "
                                                                       "components")],
    tags=["vector", "dot product", "cross product", "magnitude", "unit vector", "angle between vectors",
          "projection", "3D", "moment arm", "normal vector"],
    golden=[
        Golden({"a": [1, 2, 3], "b": [4, 5, 6]},
               {"dot": 32.0, "cross": [-3.0, 6.0, -3.0], "magnitude_a": 3.741657387, "angle": 12.93315449,
                "distance": 5.196152423}, rel_tol=1e-9,
               source="hand: dot = 4+10+18 = 32; cross = (12-15, 12-6, 5-8); |a| = sqrt(14); angle = acos(32/"
                      "(sqrt(14)*sqrt(77))) = 12.9332 deg; |a-b| = sqrt(27)", kind="hand"),
        Golden({"a": [3, 0], "b": [0, 4]}, {"dot": 0.0, "angle": 90.0, "cross": [0.0, 0.0, 12.0]}, rel_tol=1e-12,
               source="hand: perpendicular axes: dot 0, angle 90 deg, cross z = 3*4 - 0*0 = 12", kind="hand"),
        Golden({"a": [0, 0, 0], "b": [1, 0, 0]}, raises="RangeError", source="a zero vector has no direction",
               kind="hand"),
    ],
)
def vector_3d_operations(a, b):
    a3 = list(a) + [0.0] * (3 - len(a))
    b3 = list(b) + [0.0] * (3 - len(b))
    ma, mb = math.sqrt(sum(x * x for x in a3)), math.sqrt(sum(x * x for x in b3))
    if ma == 0 or mb == 0:
        raise RangeError("a zero-length vector has no direction (unit vector, angle, projection undefined)",
                         fix="give non-zero vectors")
    dot = sum(x * y for x, y in zip(a3, b3))
    cross = [a3[1] * b3[2] - a3[2] * b3[1], a3[2] * b3[0] - a3[0] * b3[2], a3[0] * b3[1] - a3[1] * b3[0]]
    cosang = max(-1.0, min(1.0, dot / (ma * mb)))
    return {"magnitude_a": ma, "magnitude_b": mb, "unit_a": [x / ma for x in a], "dot": dot, "cross": cross,
            "angle": math.degrees(math.acos(cosang)), "projection_a_on_b": dot / mb,
            "distance": math.sqrt(sum((x - y) ** 2 for x, y in zip(a3, b3)))}


@calculator(
    id="slope_conversion",
    title="Slope conversion: angle <-> percent grade <-> rise/run <-> 1:n <-> roof pitch x/12",
    description="Converts a slope between angle (deg), percent grade, rise/run ratio, '1 in n' (run per unit rise) "
                "and roof pitch (inches of rise per 12 in of run). Give exactly one.",
    inputs=[Input("angle", "deg", "slope angle from horizontal", optional=True, min=0, lt=90),
            Input("percent_grade", "%", "grade = rise / run * 100", optional=True, min=0),
            Input("rise_over_run", "1", "rise / run", optional=True, min=0),
            Input("run_per_rise", "1", "n in '1 in n' / '1:n' (run per unit rise)", optional=True, gt=0),
            Input("roof_pitch", "1", "rise in inches per 12 inches of run (e.g. 6 for a 6/12 roof)", optional=True,
                  min=0)],
    outputs=[Output("angle", "deg", "slope angle", sig=8), Output("percent_grade", "%", "percent grade", sig=8),
             Output("rise_over_run", "1", "rise / run", sig=8),
             Output("run_per_rise", "1", "n in 1:n (infinite for flat is refused)", sig=8),
             Output("roof_pitch", "1", "rise per 12 run", sig=8),
             Output("slope_length_per_run", "1", "sloped length per unit horizontal run (1 / cos angle)", sig=8)],
    formula=["rise/run = tan(angle)", "grade % = 100 tan(angle)", "1:n with n = 1 / tan(angle)",
             "pitch = 12 tan(angle)"],
    assumptions=["angle measured from the horizontal; 'rise over run' convention (not rise over slope length)"],
    citations=[C_CRC_TRIG],
    confidence="high",
    constraints=[Constraint.exactly(1, ["angle", "percent_grade", "rise_over_run", "run_per_rise", "roof_pitch"])],
    tags=["slope", "grade", "percent grade", "gradient", "incline", "ramp", "roof pitch", "rise over run",
          "angle of incline", "1 in n", "hill"],
    golden=[
        Golden({"angle": "45 deg"}, {"percent_grade": 100.0, "run_per_rise": 1.0, "roof_pitch": 12.0}, rel_tol=1e-9,
               source="hand: tan 45 = 1 -> 100 %, 1:1, 12/12", kind="hand"),
        Golden({"percent_grade": 10}, {"angle": 5.710593137, "run_per_rise": 10.0}, rel_tol=1e-9,
               source="hand: atan(0.10) = 5.710593 deg; n = 1/0.1 = 10", kind="hand"),
        Golden({"roof_pitch": 6}, {"angle": 26.56505118, "percent_grade": 50.0}, rel_tol=1e-9,
               source="hand: 6/12 = 0.5; atan 0.5 = 26.565 deg", kind="hand"),
        Golden({"percent_grade": 0}, raises="RangeError", source="a flat slope has no '1 in n' value", kind="hand"),
    ],
)
def slope_conversion(angle, percent_grade, rise_over_run, run_per_rise, roof_pitch):
    if angle is not None:
        r = math.tan(math.radians(angle))
    elif percent_grade is not None:
        r = percent_grade / 100.0
    elif rise_over_run is not None:
        r = rise_over_run
    elif run_per_rise is not None:
        r = 1.0 / run_per_rise
    else:
        r = roof_pitch / 12.0
    if r == 0:
        raise RangeError("a zero slope (flat) has no finite '1 in n' value", fix="give a non-zero slope")
    a = math.degrees(math.atan(r))
    return {"angle": a, "percent_grade": 100.0 * r, "rise_over_run": r, "run_per_rise": 1.0 / r,
            "roof_pitch": 12.0 * r, "slope_length_per_run": math.hypot(1.0, r)}


@calculator(
    id="dms_conversion",
    title="Degrees-minutes-seconds <-> decimal degrees",
    description="Converts an angle between decimal degrees and degrees, arc-minutes, arc-seconds (latitude / "
                "longitude, surveying, machine-tool angles). Give decimal_degrees, or degrees with optional minutes "
                "and seconds.",
    inputs=[Input("decimal_degrees", "1", "angle in decimal degrees (plain number)", optional=True,
                  min=-1e7, max=1e7),
            Input("degrees", "1", "whole degrees (a minus sign makes the whole angle negative)", optional=True,
                  min=-1e7, max=1e7),
            Input("minutes", "1", "arc-minutes 0..60", optional=True, min=0, lt=60),
            Input("seconds", "1", "arc-seconds 0..60", optional=True, min=0, lt=60),
            Input("negative", "bool", "true = the angle is negative (south latitude, west longitude). Needed for "
                                      "angles between 0 and -1 deg such as -0 deg 30', because a JSON '-0' arrives "
                                      "as 0", default=False, default_note="sign taken from degrees / decimal_degrees",
                  aliases=("is_negative",))],
    outputs=[Output("decimal_degrees", "1", "angle in decimal degrees", sig=12),
             Output("degrees", "1", "whole degrees (carries the sign, except when it is 0: see 'negative')",
                    integer=True), Output("minutes", "1", "whole minutes", integer=True),
             Output("seconds", "1", "seconds", sig=8), Output("dms", "text", "formatted d deg m' s\""),
             Output("negative", "bool", "true if the angle is negative (the only sign carrier when degrees = 0)"),
             Output("radians", "rad", "angle in radians", sig=12)],
    formula=["decimal = d + m/60 + s/3600 (sign of d, including -0, or negative = true, applied to the total)"],
    assumptions=["1 deg = 60 arcmin = 3600 arcsec (SI Brochure 9th ed. Table 8)",
                 "negative = true and a minus sign on degrees mean the same thing (the angle is negative); they do "
                 "not cancel"],
    citations=[C_AS_TRIG],
    confidence="high",
    constraints=[Constraint("give decimal_degrees, or degrees (+ optional minutes and seconds)",
                            lambda v: (v["decimal_degrees"] is not None) != (v["degrees"] is not None)
                            and (v["degrees"] is not None or (v["minutes"] is None and v["seconds"] is None)),
                            fix="either decimal_degrees alone, or degrees with optional minutes/seconds")],
    tags=["degrees minutes seconds", "DMS", "decimal degrees", "arcminute", "arcsecond", "latitude", "longitude",
          "GPS", "angle"],
    golden=[
        Golden({"decimal_degrees": 12.51}, {"degrees": 12, "minutes": 30, "seconds": 36.0}, rel_tol=1e-8,
               source="hand: 0.51*60 = 30.6 min -> 30'; 0.6*60 = 36\"", kind="hand"),
        Golden({"degrees": 40, "minutes": 26, "seconds": 46}, {"decimal_degrees": 40.44611111}, rel_tol=1e-9,
               source="hand: 40 + 26/60 + 46/3600 = 40.446111", kind="hand"),
        Golden({"degrees": -73, "minutes": 59, "seconds": 8}, {"decimal_degrees": -73.98555556}, rel_tol=1e-9,
               source="hand: -(73 + 59/60 + 8/3600) = -73.985556", kind="hand"),
        Golden({"degrees": -0.0, "minutes": 30}, {"decimal_degrees": -0.5, "degrees": 0, "minutes": 30,
                                                   "negative": True, "dms": "-0 deg 30' 0\""}, rel_tol=1e-12,
               source="hand: -(0 + 30/60) = -0.5 (latitude 0 deg 30' S)", kind="hand"),
        Golden({"degrees": 0, "minutes": 15, "seconds": 36, "negative": True}, {"decimal_degrees": -0.26},
               rel_tol=1e-12, source="hand: -(0 + 15/60 + 36/3600) = -(0.25 + 0.01) = -0.26", kind="hand"),
        Golden({"decimal_degrees": -0.5}, {"degrees": 0, "minutes": 30, "negative": True, "dms": "-0 deg 30' 0\""},
               rel_tol=1e-12, source="hand: |-0.5| = 0 deg + 0.5*60 = 30'; sign negative", kind="hand"),
    ],
)
def dms_conversion(decimal_degrees, degrees, minutes, seconds, negative):
    if decimal_degrees is None:
        neg = negative or math.copysign(1.0, degrees) < 0          # copysign: '-0' degrees is negative
        dec = (abs(degrees) + (minutes or 0.0) / 60.0 + (seconds or 0.0) / 3600.0) * (-1.0 if neg else 1.0)
    else:
        neg = negative or math.copysign(1.0, decimal_degrees) < 0
        dec = -abs(decimal_degrees) if neg else decimal_degrees
    if dec == 0.0:
        neg, dec = False, 0.0                                     # an angle of exactly zero has no sign
    sgn = -1 if neg else 1
    total = round(abs(dec) * 3600.0, 9)
    d = int(total // 3600)
    m = int((total - d * 3600) // 60)
    s = total - d * 3600 - m * 60
    if s >= 60.0 - 1e-9:
        s, m = 0.0, m + 1
    if m >= 60:
        m, d = m - 60, d + 1
    text = f"{'-' if sgn < 0 else ''}{d} deg {m}' {fmt_number(s, 8)}\""
    return {"decimal_degrees": dec, "degrees": sgn * d, "minutes": m, "seconds": s, "dms": text, "negative": neg,
            "radians": math.radians(dec)}


@calculator(
    id="rotate_point_2d",
    title="Rotate a point (or set of points) about a centre in 2-D",
    description="New coordinates of points rotated by an angle (counter-clockwise positive) about a centre point: "
                "CNC/CAD patterns, robot frames, changing coordinate axes. Plain numbers in one length unit.",
    inputs=[Input("x", "1", "x coordinate(s) of the point(s)", many=True, max_items=1000),
            Input("y", "1", "y coordinate(s), same count as x", many=True, max_items=1000),
            Input("angle", "deg", "rotation angle, counter-clockwise positive"),
            Input("center_x", "1", "x of the rotation centre", default=0, default_note="rotation about the origin"),
            Input("center_y", "1", "y of the rotation centre", default=0, default_note="rotation about the origin")],
    outputs=[Output("x_rotated", "1", "rotated x coordinate(s)", many=True, sig=10),
             Output("y_rotated", "1", "rotated y coordinate(s)", many=True, sig=10)],
    formula=["x' = cx + (x - cx) cos(t) - (y - cy) sin(t)", "y' = cy + (x - cx) sin(t) + (y - cy) cos(t)"],
    assumptions=["active rotation of the points (to express fixed points in rotated axes use -angle)"],
    citations=[C_CRC_COORD],
    confidence="high",
    constraints=[Constraint("x and y have the same number of values", lambda v: len(v["x"]) == len(v["y"]),
                            fix="give one y per x")],
    tags=["rotate", "rotation", "rotation matrix", "coordinate transformation", "2D", "point", "CNC", "pattern"],
    golden=[
        Golden({"x": [1], "y": [0], "angle": "90 deg"}, {"x_rotated": [0.0], "y_rotated": [1.0]}, abs_tol=1e-12,
               source="hand: (1, 0) rotated 90 deg CCW = (cos 90, sin 90) = (0, 1)", kind="hand"),
        Golden({"x": [2, 1], "y": [1, 2], "angle": "180 deg", "center_x": 1, "center_y": 1},
               {"x_rotated": [0.0, 1.0], "y_rotated": [1.0, 0.0]}, abs_tol=1e-12,
               source="hand: about (1,1) by 180 deg: x' = 1 - (x - 1) and y' = 1 - (y - 1), so (2,1) -> (0,1) and (1,2) -> (1,0)", kind="hand"),
    ],
)
def rotate_point_2d(x, y, angle, center_x, center_y):
    t = math.radians(angle)
    c, s = math.cos(t), math.sin(t)
    q = (angle % 360.0) / 90.0
    if abs(q - round(q)) < 1e-12:
        c, s = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)][int(round(q)) % 4]
    xr = [center_x + (xi - center_x) * c - (yi - center_y) * s for xi, yi in zip(x, y)]
    yr = [center_y + (xi - center_x) * s + (yi - center_y) * c for xi, yi in zip(x, y)]
    return {"x_rotated": xr, "y_rotated": yr}
