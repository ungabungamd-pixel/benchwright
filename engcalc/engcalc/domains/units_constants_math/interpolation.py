"""Interpolation of tabulated data: two-point linear (forward and inverse), 1-D tables (linear, log-y, log-x,
log-log, natural cubic spline; inverse lookup), natural cubic spline coefficients, Lagrange polynomial, bilinear
interpolation from four corners and on a rectangular 2-D grid (steam tables, charts, calibration maps).
Extrapolation is refused unless explicitly allowed (and then flagged)."""
from __future__ import annotations

import bisect
import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, fmt_number

from ._refs import C_BURDEN_INTERP, C_BURDEN_SPLINE, C_NR3_INTERP


@calculator(
    id="linear_interpolation",
    title="Linear interpolation between two points (find y for x, or x for y)",
    description="Straight-line interpolation between (x1, y1) and (x2, y2): y at a given x, or the x that gives a "
                "target y (reading between two rows of a property table, a datasheet curve or a calibration "
                "certificate). Give exactly one of x, y.",
    inputs=[Input("x1", "1", "first point x"), Input("y1", "1", "first point y"),
            Input("x2", "1", "second point x"), Input("y2", "1", "second point y"),
            Input("x", "1", "x at which y is wanted", optional=True),
            Input("y", "1", "target y for which x is wanted", optional=True),
            Input("allow_extrapolation", "bool", "allow x (or y) outside the two points", default=False,
                  default_note="extrapolation refused by default")],
    outputs=[Output("x", "1", "x", sig=12), Output("y", "1", "y", sig=12), Output("slope", "1", "(y2 - y1)/(x2 - x1)",
                                                                                  sig=10),
             Output("fraction", "1", "position t = (x - x1)/(x2 - x1) (0..1 inside)", sig=8)],
    formula=["y = y1 + (x - x1)(y2 - y1)/(x2 - x1)", "x = x1 + (y - y1)(x2 - x1)/(y2 - y1)"],
    assumptions=["the quantity varies linearly between the two points"],
    citations=[C_NR3_INTERP, C_BURDEN_INTERP],
    confidence="high",
    constraints=[Constraint.exactly(1, ["x", "y"])],
    tags=["interpolation", "linear interpolation", "interpolate", "between two points", "table lookup",
          "steam table", "inverse interpolation", "lerp"],
    golden=[
        Golden({"x1": 100, "y1": 2675.6, "x2": 120, "y2": 2706.0, "x": 110}, {"y": 2690.8, "fraction": 0.5},
               rel_tol=1e-12, source="hand: 2675.6 + 0.5*(2706.0 - 2675.6) = 2675.6 + 15.2 = 2690.8", kind="hand"),
        Golden({"x1": 0, "y1": 0, "x2": 10, "y2": 50, "y": 20}, {"x": 4.0, "slope": 5.0}, rel_tol=1e-12,
               source="hand: x = 0 + (20 - 0)*10/50 = 4", kind="hand"),
        Golden({"x1": 0, "y1": 0, "x2": 10, "y2": 50, "x": 12}, raises="RangeError",
               source="x outside [x1, x2] is refused unless allow_extrapolation", kind="hand"),
    ],
)
def linear_interpolation(x1, y1, x2, y2, x, y, allow_extrapolation):
    if x1 == x2:
        raise RangeError("x1 = x2: the two points do not define a line", fix="give two different x values")
    m = (y2 - y1) / (x2 - x1)
    warnings = []
    if x is None:
        if y1 == y2:
            raise RangeError("y1 = y2: x cannot be found from y", fix="the y values must differ for inverse use")
        x = x1 + (y - y1) / m
    t = (x - x1) / (x2 - x1)
    if t < -1e-12 or t > 1 + 1e-12:
        if not allow_extrapolation:
            raise RangeError(f"the point lies outside the interval (t = {t:.4g}); extrapolation is not allowed",
                             fix="use points that bracket the value, or set allow_extrapolation = true")
        warnings.append(f"EXTRAPOLATED (t = {t:.4g}): accuracy unknown")
    return {"x": x, "y": y1 + t * (y2 - y1) if y is None else y, "slope": m, "fraction": t, "_warnings": warnings}


def natural_spline(xs: list[float], ys: list[float]) -> tuple[list[float], list[float], list[float]]:
    """Natural cubic spline coefficients b, c, d (Burden & Faires Algorithm 3.4); S_j = a_j + b_j t + c_j t^2 +
    d_j t^3 with t = x - x_j."""
    n = len(xs) - 1
    h = [xs[i + 1] - xs[i] for i in range(n)]
    al = [0.0] * (n + 1)
    for i in range(1, n):
        al[i] = 3.0 / h[i] * (ys[i + 1] - ys[i]) - 3.0 / h[i - 1] * (ys[i] - ys[i - 1])
    lv, mu, z = [1.0] + [0.0] * n, [0.0] * (n + 1), [0.0] * (n + 1)
    for i in range(1, n):
        lv[i] = 2.0 * (xs[i + 1] - xs[i - 1]) - h[i - 1] * mu[i - 1]
        mu[i] = h[i] / lv[i]
        z[i] = (al[i] - h[i - 1] * z[i - 1]) / lv[i]
    c = [0.0] * (n + 1)
    b, d = [0.0] * n, [0.0] * n
    for j in range(n - 1, -1, -1):
        c[j] = z[j] - mu[j] * c[j + 1]
        b[j] = (ys[j + 1] - ys[j]) / h[j] - h[j] * (c[j + 1] + 2.0 * c[j]) / 3.0
        d[j] = (c[j + 1] - c[j]) / (3.0 * h[j])
    return b, c[:n], d


def _sorted_table(xs, ys):
    if len(xs) != len(ys):
        raise RangeError(f"xs has {len(xs)} values, ys has {len(ys)}", fix="give one y per x")
    pts = sorted(zip(xs, ys))
    sx = [p[0] for p in pts]
    for i in range(1, len(sx)):
        if sx[i] == sx[i - 1]:
            raise RangeError(f"duplicate x value {sx[i]:g} in the table", fix="each x may appear only once")
    return sx, [p[1] for p in pts]


def _interp_one(sx, sy, xq, method, spline, allow):
    lo, hi = sx[0], sx[-1]
    warn = None
    if xq < lo or xq > hi:
        if not allow:
            raise RangeError(f"x = {fmt_number(xq)} is outside the table range {fmt_number(lo)} .. {fmt_number(hi)}; "
                             "extrapolation is not allowed", fix="use a value inside the table, or set "
                                                                 "allow_extrapolation = true knowingly")
        warn = f"x = {fmt_number(xq)} EXTRAPOLATED beyond {fmt_number(lo)} .. {fmt_number(hi)}"
    i = min(max(bisect.bisect_right(sx, xq) - 1, 0), len(sx) - 2)
    x0, x1, y0, y1 = sx[i], sx[i + 1], sy[i], sy[i + 1]
    if method == "natural_spline":
        b, c, d = spline
        t = xq - x0
        return sy[i] + b[i] * t + c[i] * t * t + d[i] * t ** 3, warn
    fx = (lambda v: math.log(v)) if method in ("log_x", "log_log") else (lambda v: v)
    fy = method in ("log_y", "log_log")
    if method in ("log_x", "log_log") and (x0 <= 0 or x1 <= 0 or xq <= 0):
        raise RangeError("log-x interpolation needs x > 0", fix="use method 'linear' or 'log_y'")
    if fy and (y0 <= 0 or y1 <= 0):
        raise RangeError("log-y interpolation needs y > 0", fix="use method 'linear' or 'log_x'")
    t = (fx(xq) - fx(x0)) / (fx(x1) - fx(x0))
    if fy:
        return math.exp(math.log(y0) + t * (math.log(y1) - math.log(y0))), warn
    return y0 + t * (y1 - y0), warn


@calculator(
    id="interpolate_table",
    title="Interpolate a 1-D table: linear, log-y, log-x, log-log, cubic spline; inverse lookup",
    description="Values of a tabulated function y(x) at one or more x (or, for a monotonic table and the linear "
                "method, the x for target y values): property tables vs temperature, datasheet curves, S-N data "
                "(log-log), thermistor tables (log-y). Points may be given in any order.",
    inputs=[Input("xs", "1", "tabulated x values", many=True, min_items=2, max_items=100000),
            Input("ys", "1", "tabulated y values, same count", many=True, min_items=2, max_items=100000),
            Input("x", "1", "x value(s) at which y is wanted", many=True, optional=True, max_items=10000),
            Input("y", "1", "target y value(s) for an inverse lookup (linear method, monotonic table)", many=True,
                  optional=True, max_items=10000),
            Input("method", "text", "interpolation method", default="linear", default_note="piecewise linear",
                  choices={"linear": "piecewise linear", "log_y": "linear in ln(y) (exponential between points)",
                           "log_x": "linear in ln(x)", "log_log": "linear in ln(x) and ln(y) (power law between "
                                                                  "points)",
                           "natural_spline": "natural cubic spline through all points"}),
            Input("allow_extrapolation", "bool", "allow values outside the table range", default=False,
                  default_note="extrapolation refused by default")],
    outputs=[Output("values", "1", "interpolated y (or x for an inverse lookup)", many=True, sig=12),
             Output("method_used", "text", "method and direction")],
    formula=["linear: y = y_i + (x - x_i)(y_i+1 - y_i)/(x_i+1 - x_i)", "log_y: ln y linear in x; log_log: ln y linear "
             "in ln x", ("natural spline: S_j(x) = a_j + b_j t + c_j t^2 + d_j t^3, S'' = 0 at the ends",
                         C_BURDEN_SPLINE)],
    assumptions=["the table is accurate and smooth enough for the chosen method; extrapolation flagged"],
    citations=[C_NR3_INTERP, C_BURDEN_SPLINE],
    confidence="high",
    constraints=[Constraint.exactly(1, ["x", "y"])],
    tags=["interpolate", "interpolation", "table", "lookup table", "spline", "cubic spline", "log-log",
          "inverse interpolation", "datasheet curve", "property table"],
    golden=[
        Golden({"xs": [0, 10, 20], "ys": [0, 100, 150], "x": [5, 15]}, {"values": [50.0, 125.0]}, rel_tol=1e-12,
               source="hand: 0 + 0.5*100 = 50; 100 + 0.5*50 = 125", kind="hand"),
        Golden({"xs": [1, 10], "ys": [100, 1], "x": [3.16227766], "method": "log_log"}, {"values": [10.0]},
               rel_tol=1e-8, source="hand: power law y = 100 x^-2 through both points: y(sqrt 10) = 100/10 = 10",
               kind="hand"),
        Golden({"xs": [0, 1, 2, 3], "ys": [1.0, 2.718281828459045, 7.38905609893065, 20.085536923187668],
                "x": [1.5], "method": "natural_spline"}, {"values": [4.230304]}, rel_tol=1e-6,
               source="Burden & Faires 9e Sec. 3.5 Example 2 (natural spline of e^x at 0..3): b1 = 2.22285, c1 = "
                      "0.75685, d1 = 1.69107 -> S(1.5) = e + 2.22285*0.5 + 0.75685*0.25 + 1.69107*0.125 = 4.23030",
               kind="published"),
        Golden({"xs": [0, 10, 20], "ys": [0, 100, 150], "y": [125]}, {"values": [15.0]}, rel_tol=1e-12,
               source="hand: inverse: 125 lies between 100 and 150 -> x = 10 + 10*(25/50) = 15", kind="hand"),
        Golden({"xs": [0, 10, 20], "ys": [0, 100, 150], "x": [25]}, raises="RangeError",
               source="x outside the table is refused", kind="hand"),
    ],
)
def interpolate_table(xs, ys, x, y, method, allow_extrapolation):
    sx, sy = _sorted_table(xs, ys)
    warnings = []
    if y is not None:
        if method != "linear":
            raise RangeError("inverse lookup is only available with method 'linear'", fix="use method 'linear'")
        inc = all(sy[i + 1] > sy[i] for i in range(len(sy) - 1))
        dec = all(sy[i + 1] < sy[i] for i in range(len(sy) - 1))
        if not (inc or dec):
            raise RangeError("the y values are not strictly monotonic, so x is not unique",
                             fix="restrict the table to a monotonic part")
        px, py = (sy, sx) if inc else (sy[::-1], sx[::-1])
        out = []
        for yq in y:
            v, w = _interp_one(px, py, yq, "linear", None, allow_extrapolation)
            out.append(v)
            if w:
                warnings.append(w.replace("x =", "y ="))
        return {"values": out, "method_used": "inverse linear (x for target y)", "_warnings": warnings}
    spline = natural_spline(sx, sy) if method == "natural_spline" else None
    if method == "natural_spline" and len(sx) < 3:
        raise RangeError("a cubic spline needs at least 3 points", fix="use method 'linear'")
    out = []
    for xq in x:
        v, w = _interp_one(sx, sy, xq, method, spline, allow_extrapolation)
        out.append(v)
        if w:
            warnings.append(w)
    return {"values": out, "method_used": method, "_warnings": warnings}


@calculator(
    id="natural_cubic_spline",
    title="Natural cubic spline coefficients through data points (and values at x)",
    description="Coefficients b_j, c_j, d_j of the natural cubic spline S_j(x) = y_j + b_j (x - x_j) + c_j (x - "
                "x_j)^2 + d_j (x - x_j)^3 on each interval [x_j, x_j+1], plus values at optional x (smooth "
                "trajectories, cam profiles, smooth calibration curves).",
    inputs=[Input("xs", "1", "knot x values (strictly increasing after sorting)", many=True, min_items=3,
                  max_items=10000),
            Input("ys", "1", "knot y values", many=True, min_items=3, max_items=10000),
            Input("x", "1", "x values at which to evaluate the spline (optional)", many=True, optional=True,
                  max_items=10000)],
    outputs=[Output("b", "1", "first-order coefficients b_j (one per interval)", many=True, sig=10),
             Output("c", "1", "second-order coefficients c_j", many=True, sig=10),
             Output("d", "1", "third-order coefficients d_j", many=True, sig=10),
             Output("values", "1", "spline values at x (empty if no x)", many=True, sig=10)],
    formula=[("tridiagonal system for c with c_0 = c_n = 0; b_j = (a_j+1 - a_j)/h_j - h_j (c_j+1 + 2 c_j)/3; "
              "d_j = (c_j+1 - c_j)/(3 h_j)", C_BURDEN_SPLINE)],
    assumptions=["natural end conditions (zero curvature at both ends); no extrapolation"],
    citations=[C_BURDEN_SPLINE],
    confidence="high",
    tags=["cubic spline", "natural spline", "spline coefficients", "smooth curve", "interpolation", "trajectory"],
    golden=[
        Golden({"xs": [0, 1, 2, 3], "ys": [1.0, 2.718281828459045, 7.38905609893065, 20.085536923187668]},
               {"b": [1.46600, 2.22285, 8.80977], "c": [0.0, 0.75685, 5.83007], "d": [0.25228, 1.69107, -1.94336]},
               rel_tol=2e-5, abs_tol=1e-12,
               source="Burden & Faires 9e Sec. 3.5 Example 2: natural spline for f(x) = e^x at x = 0, 1, 2, 3: "
                      "b = 1.46600, 2.22285, 8.80977; c = 0, 0.75685, 5.83007; d = 0.25228, 1.69107, -1.94336",
               kind="published"),
        Golden({"xs": [0, 1, 2], "ys": [0, 1, 2], "x": [0.5, 1.5]}, {"values": [0.5, 1.5], "c": [0.0, 0.0]},
               rel_tol=1e-12, abs_tol=1e-15, source="hand: collinear points -> the spline is the line y = x",
               kind="hand"),
    ],
)
def natural_cubic_spline(xs, ys, x):
    sx, sy = _sorted_table(xs, ys)
    b, c, d = natural_spline(sx, sy)
    vals = []
    for xq in x or []:
        v, w = _interp_one(sx, sy, xq, "natural_spline", (b, c, d), False)
        vals.append(v)
    return {"b": b, "c": c, "d": d, "values": vals}


@calculator(
    id="lagrange_interpolation",
    title="Lagrange polynomial through data points: value at x and polynomial coefficients",
    description="The unique polynomial of degree n - 1 through n points: its value at x and its coefficients in "
                "ascending powers (exact fit; use only a few points - high degrees oscillate).",
    inputs=[Input("xs", "1", "node x values (distinct)", many=True, min_items=2, max_items=20),
            Input("ys", "1", "node y values", many=True, min_items=2, max_items=20),
            Input("x", "1", "x at which to evaluate the polynomial")],
    outputs=[Output("value", "1", "P(x)", sig=12),
             Output("coefficients", "1", "polynomial coefficients c0, c1, ... (ascending powers)", many=True, sig=10)],
    formula=[("P(x) = sum_k y_k L_k(x), L_k(x) = prod_{j != k} (x - x_j) / (x_k - x_j)", C_BURDEN_INTERP)],
    assumptions=["distinct nodes; polynomial interpolation error grows with degree (Runge phenomenon)"],
    citations=[C_BURDEN_INTERP],
    confidence="high",
    tags=["Lagrange", "polynomial interpolation", "interpolating polynomial", "fit through points", "quadratic "
                                                                                                  "through 3 points"],
    golden=[
        Golden({"xs": [2, 2.75, 4], "ys": [0.5, 0.3636363636363636, 0.25], "x": 3},
               {"value": 0.3295454545, "coefficients": [1.113636364, -0.3977272727, 0.04545454545]}, rel_tol=1e-9,
               source="Burden & Faires 9e Sec. 3.1 (f(x) = 1/x at 2, 2.75, 4): P(x) = x^2/22 - 35x/88 + 49/44, "
                      "P(3) = 29/88 = 0.32955; hand: 9/22 - 105/88 + 49/44 = (36 - 105 + 98)/88 = 29/88",
               kind="published"),
        Golden({"xs": [0, 1, 2], "ys": [1, 3, 7], "x": 3}, {"value": 13.0, "coefficients": [1.0, 1.0, 1.0]},
               rel_tol=1e-12, source="hand: y = 1 + x + x^2 through (0,1), (1,3), (2,7); P(3) = 13", kind="hand"),
    ],
)
def lagrange_interpolation(xs, ys, x):
    if len(xs) != len(ys):
        raise RangeError("xs and ys differ in length", fix="give one y per x")
    if len(set(xs)) != len(xs):
        raise RangeError("the node x values must be distinct", fix="remove duplicate x values")
    n = len(xs)
    val = 0.0
    coeffs = [0.0] * n
    for k in range(n):
        lk = 1.0
        poly = [1.0]
        den = 1.0
        for j in range(n):
            if j == k:
                continue
            lk *= (x - xs[j]) / (xs[k] - xs[j])
            den *= xs[k] - xs[j]
            poly = [0.0] + poly                  # multiply by x
            for i in range(len(poly) - 1):
                poly[i] -= xs[j] * poly[i + 1]
        val += ys[k] * lk
        for i in range(n):
            coeffs[i] += ys[k] * poly[i] / den
    return {"value": val, "coefficients": coeffs}


@calculator(
    id="bilinear_interpolation",
    title="Bilinear interpolation from four corner values (2-D table lookup)",
    description="Value at (x, y) inside the rectangle [x1, x2] x [y1, y2] from the four corner values q(x1,y1), "
                "q(x2,y1), q(x1,y2), q(x2,y2) (two-way property tables such as superheated steam, fan maps).",
    inputs=[Input("x1", "1", "lower x"), Input("x2", "1", "upper x"), Input("y1", "1", "lower y"),
            Input("y2", "1", "upper y"),
            Input("q11", "1", "value at (x1, y1)"), Input("q21", "1", "value at (x2, y1)"),
            Input("q12", "1", "value at (x1, y2)"), Input("q22", "1", "value at (x2, y2)"),
            Input("x", "1", "query x"), Input("y", "1", "query y")],
    outputs=[Output("value", "1", "interpolated value", sig=12)],
    formula=["q = [q11 (x2 - x)(y2 - y) + q21 (x - x1)(y2 - y) + q12 (x2 - x)(y - y1) + q22 (x - x1)(y - y1)] / "
             "((x2 - x1)(y2 - y1))"],
    assumptions=["linear variation along each axis; (x, y) inside the rectangle"],
    citations=[C_NR3_INTERP],
    confidence="high",
    constraints=[Constraint("x1 < x2 and y1 < y2", lambda v: v["x1"] < v["x2"] and v["y1"] < v["y2"],
                            fix="order the corners so that x1 < x2 and y1 < y2"),
                 Constraint("(x, y) inside the rectangle", lambda v: v["x1"] <= v["x"] <= v["x2"] and
                            v["y1"] <= v["y"] <= v["y2"], fix="choose corners that enclose the query point")],
    tags=["bilinear interpolation", "2D interpolation", "double interpolation", "steam table", "two way table"],
    golden=[
        Golden({"x1": 0, "x2": 1, "y1": 0, "y2": 1, "q11": 0, "q21": 1, "q12": 1, "q22": 2, "x": 0.5, "y": 0.5},
               {"value": 1.0}, rel_tol=1e-12, source="hand: centre = average of the corners (0+1+1+2)/4 = 1",
               kind="hand"),
        Golden({"x1": 14, "x2": 15, "y1": 20, "y2": 21, "q11": 162, "q21": 95, "q12": 91, "q22": 210, "x": 14.5,
                "y": 20.2}, {"value": 132.9}, rel_tol=1e-12,
               source="hand: along x at y1: (162 + 95)/2 = 128.5; at y2: (91 + 210)/2 = 150.5; along y: 128.5 + "
                      "0.2*(150.5 - 128.5) = 132.9", kind="hand"),
    ],
)
def bilinear_interpolation(x1, x2, y1, y2, q11, q21, q12, q22, x, y):
    den = (x2 - x1) * (y2 - y1)
    return {"value": (q11 * (x2 - x) * (y2 - y) + q21 * (x - x1) * (y2 - y) + q12 * (x2 - x) * (y - y1)
                      + q22 * (x - x1) * (y - y1)) / den}


@calculator(
    id="interpolate_grid_2d",
    title="Bilinear interpolation on a rectangular 2-D grid table z(x, y)",
    description="Value of a tabulated function z(x, y) at a point from a full grid: xs (columns), ys (rows) and the "
                "z values row by row (len(ys) rows of len(xs) values). Typical: efficiency maps, superheated-steam "
                "tables, derating tables.",
    inputs=[Input("xs", "1", "grid x values (columns), increasing", many=True, min_items=2, max_items=1000),
            Input("ys", "1", "grid y values (rows), increasing", many=True, min_items=2, max_items=1000),
            Input("z", "1", "table values row by row: z[row j][col i] for y_j, x_i (flat list, row-major)", many=True,
                  min_items=4, max_items=1000000),
            Input("x", "1", "query x"), Input("y", "1", "query y")],
    outputs=[Output("value", "1", "interpolated z", sig=12),
             Output("cell", "text", "grid cell used")],
    formula=["locate x_i <= x <= x_i+1, y_j <= y <= y_j+1; bilinear interpolation of the four cell corners"],
    assumptions=["strictly increasing grid axes; no extrapolation"],
    citations=[C_NR3_INTERP],
    confidence="high",
    constraints=[Constraint("len(z) = len(xs) * len(ys)", lambda v: len(v["z"]) == len(v["xs"]) * len(v["ys"]),
                            fix="give one z for every (x, y) grid node, row by row")],
    tags=["2D table", "grid interpolation", "bilinear", "lookup table", "map", "efficiency map", "steam table"],
    golden=[
        Golden({"xs": [0, 1, 2], "ys": [0, 10], "z": [0, 1, 2, 10, 11, 12], "x": 1.5, "y": 5}, {"value": 6.5},
               rel_tol=1e-12, source="hand: z = x + y on the grid; at (1.5, 5): 1.5 + 5 = 6.5", kind="hand"),
        Golden({"xs": [0, 1], "ys": [0, 1], "z": [0, 1, 1, 2], "x": 0.25, "y": 0.75}, {"value": 1.0}, rel_tol=1e-12,
               source="hand: z = x + y: 0.25 + 0.75 = 1", kind="hand"),
        Golden({"xs": [0, 1], "ys": [0, 1], "z": [0, 1, 1, 2], "x": 2, "y": 0.5}, raises="RangeError",
               source="points outside the grid are refused", kind="hand"),
    ],
)
def interpolate_grid_2d(xs, ys, z, x, y):
    for name, ax in (("xs", xs), ("ys", ys)):
        if any(ax[i + 1] <= ax[i] for i in range(len(ax) - 1)):
            raise RangeError(f"{name} must be strictly increasing", fix="sort the grid axis")
    if not (xs[0] <= x <= xs[-1] and ys[0] <= y <= ys[-1]):
        raise RangeError(f"({fmt_number(x)}, {fmt_number(y)}) is outside the grid x {fmt_number(xs[0])}..{fmt_number(xs[-1])}, "
                         f"y {fmt_number(ys[0])}..{fmt_number(ys[-1])}", fix="extrapolation is not allowed")
    i = min(bisect.bisect_right(xs, x) - 1, len(xs) - 2)
    j = min(bisect.bisect_right(ys, y) - 1, len(ys) - 2)
    nx = len(xs)
    q11, q21 = z[j * nx + i], z[j * nx + i + 1]
    q12, q22 = z[(j + 1) * nx + i], z[(j + 1) * nx + i + 1]
    v = bilinear_interpolation.compute(x1=xs[i], x2=xs[i + 1], y1=ys[j], y2=ys[j + 1], q11=q11, q21=q21, q12=q12,
                                       q22=q22, x=x, y=y)["value"]
    return {"value": v, "cell": f"x {fmt_number(xs[i])}..{fmt_number(xs[i + 1])}, y {fmt_number(ys[j])}.."
                                f"{fmt_number(ys[j + 1])}"}
