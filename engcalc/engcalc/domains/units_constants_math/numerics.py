"""Numeric solvers on safe expressions (see _expr.py - no eval): roots of f(x) (Brent), all roots in an interval,
polynomial roots (Durand-Kerner + Newton polish), definite integrals (adaptive Simpson), derivatives (Ridders /
Richardson), 1-D minimisation / maximisation (Brent), ODE initial-value problems (classical RK4 with a
step-doubling error estimate), linear systems, matrix inverse / determinant and nonlinear systems (damped
Newton). Expressions are plain-number formulas: variables carry no units."""
from __future__ import annotations

import cmath
import math
import re

from engcalc.core import CalculationError, Constraint, Golden, Input, InputError, Output, RangeError, calculator, \
    fmt_number

from ._expr import CONSTANTS, FUNCTIONS, compile_float, float_call
from ._linalg import as_matrix, inverse, solve
from ._refs import (C_BRENT_MIN, C_BRENT_ZERO, C_BURDEN_DIFF, C_BURDEN_LINSYS, C_BURDEN_NEWTONSYS, C_BURDEN_POLY,
                    C_BURDEN_QUAD, C_BURDEN_RK4, C_BURDEN_ROOTS, C_KERNER, C_NR3_ROOT, NR3)
from engcalc.core import cite

C_NR3_DERIV = cite(NR3, "Sec. 5.7 (numerical derivatives: Ridders' method of polynomial extrapolation)")
_EPS = 2.220446049250313e-16
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_MAX_EVALS = 2_000_000


def _check_names(names: list[str], what: str, reserved: tuple[str, ...] = ()) -> None:
    seen = set()
    for nm in names:
        if not isinstance(nm, str) or not _NAME.match(nm) or nm.endswith("_"):
            raise InputError(f"{what}: {nm!r} is not a valid name", fix="use letters, digits and _ (e.g. x, y1, v)")
        if nm in FUNCTIONS or nm in CONSTANTS or nm in reserved:
            raise InputError(f"{what}: {nm!r} is reserved (function, constant or independent variable)",
                             fix="choose another name")
        if nm in seen:
            raise InputError(f"{what}: {nm!r} is used twice")
        seen.add(nm)


def _f1(expression: str, var: str):
    _check_names([var], "variable")
    fn = compile_float(expression, [var])
    count = [0]

    def f(x: float) -> float:
        count[0] += 1
        if count[0] > _MAX_EVALS:
            raise CalculationError("too many function evaluations", fix="narrow the interval or simplify")
        return float_call(fn, {var: x})
    return f, count


def brent_root(f, a: float, b: float, fa: float | None = None, fb: float | None = None,
               xtol: float = 0.0, maxit: int = 300) -> tuple[float, int]:
    """Van Wijngaarden-Dekker-Brent zero finder (Brent 1973 Ch. 4; NR3 Sec. 9.3)."""
    fa = f(a) if fa is None else fa
    fb = f(b) if fb is None else fb
    if fa == 0.0:
        return a, 0
    if fb == 0.0:
        return b, 0
    if (fa > 0) == (fb > 0):
        raise RangeError("f(lower) and f(upper) have the same sign: the interval does not bracket a root",
                         fix="choose lower/upper with f of opposite signs, or set find_all = true to scan")
    c, fc = a, fa
    d = e = b - a
    for it in range(1, maxit + 1):
        if (fb > 0) == (fc > 0):
            c, fc = a, fa
            d = e = b - a
        if abs(fc) < abs(fb):
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb
        tol1 = 2.0 * _EPS * abs(b) + 0.5 * xtol
        xm = 0.5 * (c - b)
        if abs(xm) <= tol1 or fb == 0.0:
            return b, it
        if abs(e) >= tol1 and abs(fa) > abs(fb):
            s = fb / fa
            if a == c:
                p, q = 2.0 * xm * s, 1.0 - s
            else:
                q, r = fa / fc, fb / fc
                p = s * (2.0 * xm * q * (q - r) - (b - a) * (r - 1.0))
                q = (q - 1.0) * (r - 1.0) * (s - 1.0)
            if p > 0:
                q = -q
            p = abs(p)
            if 2.0 * p < min(3.0 * xm * q - abs(tol1 * q), abs(e * q)):
                e, d = d, p / q
            else:
                d = e = xm
        else:
            d = e = xm
        a, fa = b, fb
        b += d if abs(d) > tol1 else math.copysign(tol1, xm)
        fb = f(b)
    raise CalculationError("root finder did not converge", fix="check the function for discontinuities")


@calculator(
    id="root_find",
    title="Solve f(x) = 0 on an interval (Brent's method); optionally find all roots",
    description="Finds a root of an equation written as an expression in one variable, e.g. 'x^3 + 4*x^2 - 10' or "
                "'cos(x) - x', inside [lower, upper] (guaranteed-convergence Brent method). With find_all the "
                "interval is scanned and every sign change refined. Write g(x) = h(x) as 'g(x) - (h(x))'.",
    inputs=[Input("expression", "text", "f(x) as an expression (functions: sqrt, exp, ln, sin, cos, ...; ^ = power)",
                  aliases=("f", "equation")),
            Input("lower", "1", "lower end of the search interval"), Input("upper", "1", "upper end"),
            Input("variable", "text", "name of the unknown", default="x", default_note="x"),
            Input("find_all", "bool", "scan the interval and return all roots", default=False,
                  default_note="single root in a bracketing interval"),
            Input("scan_points", "1", "number of scan subintervals for find_all", integer=True, default=1000,
                  default_note="1000 subintervals", min=10, max=100000)],
    outputs=[Output("root", "1", "the root (the smallest one with find_all)", sig=15),
             Output("roots", "1", "all roots found (find_all) or [root]", many=True, sig=15),
             Output("f_at_root", "1", "f(root) (should be ~0)", sig=6),
             Output("n_roots", "1", "number of roots found", integer=True),
             Output("evaluations", "1", "function evaluations used", integer=True)],
    formula=[("Brent: bisection + secant + inverse quadratic interpolation, bracket always kept", C_BRENT_ZERO),
             "find_all: f evaluated on scan_points equal subintervals; each sign change refined by Brent"],
    assumptions=["f continuous on the interval; with find_all, roots closer together than one scan step or of "
                 "even multiplicity (touching zero) can be missed"],
    citations=[C_BRENT_ZERO, C_NR3_ROOT, C_BURDEN_ROOTS],
    confidence="high",
    constraints=[Constraint("lower < upper", lambda v: v["lower"] < v["upper"], fix="lower must be below upper")],
    tags=["root finding", "solve equation", "zero", "Brent", "bisection", "f(x) = 0", "nonlinear equation",
          "goal seek", "find x"],
    golden=[
        Golden({"expression": "x^3 + 4*x^2 - 10", "lower": 1, "upper": 2}, {"root": 1.365230013}, rel_tol=1e-9,
               source="Burden & Faires 9e Sec. 2.1 Example 1: x^3 + 4x^2 - 10 = 0 on [1, 2], root p = 1.365230013",
               kind="published"),
        Golden({"expression": "cos(x) - x", "lower": 0, "upper": 1}, {"root": 0.7390851332}, rel_tol=1e-10,
               source="hand: cos(0.7390851332) = 0.7390851332 (fixed point of cos, Dottie number)", kind="hand"),
        Golden({"expression": "sin(x)", "lower": -1, "upper": 7, "find_all": True},
               {"roots": [0.0, 3.141592653589793, 6.283185307179586], "n_roots": 3}, rel_tol=1e-12, abs_tol=1e-15,
               source="hand: sin x = 0 at 0, pi, 2 pi in [-1, 7]", kind="hand"),
        Golden({"expression": "x^2 + 1", "lower": -2, "upper": 2}, raises="RangeError",
               source="no sign change: the interval does not bracket a root", kind="hand"),
    ],
)
def root_find(expression, lower, upper, variable, find_all, scan_points):
    f, count = _f1(expression, variable)
    warnings = []
    if not find_all:
        r, _ = brent_root(f, lower, upper)
        roots = [r]
    else:
        xs = [lower + (upper - lower) * i / scan_points for i in range(scan_points + 1)]
        fs = []
        for x in xs:
            try:
                fs.append(f(x))
            except CalculationError:
                fs.append(math.nan)
        fmax = max((abs(v) for v in fs if math.isfinite(v)), default=1.0)
        roots = []
        for i in range(scan_points):
            fa, fb = fs[i], fs[i + 1]
            if not (math.isfinite(fa) and math.isfinite(fb)):
                continue
            if fa == 0.0:
                roots.append(xs[i])
                continue
            if (fa > 0) != (fb > 0) and fb != 0.0:
                r, _ = brent_root(f, xs[i], xs[i + 1], fa, fb)
                if abs(f(r)) <= 1e-6 * (1.0 + fmax):
                    roots.append(r)
                else:
                    warnings.append(f"sign change near x = {fmt_number(r, 8)} is a discontinuity (|f| large), not "
                                    "a root")
        if math.isfinite(fs[-1]) and fs[-1] == 0.0:
            roots.append(xs[-1])
        if not roots:
            raise RangeError("no sign change of f found in the interval", fix="widen the interval or increase "
                             "scan_points; a double root (touching zero) cannot be found by sign changes")
        roots = sorted(set(roots))
        warnings.append("roots of even multiplicity (f touches 0 without changing sign) are not detected")
    fr = f(roots[0])
    return {"root": roots[0], "roots": roots, "f_at_root": fr, "n_roots": len(roots), "evaluations": count[0],
            "_warnings": warnings}


def _horner(c: list, z):
    v = 0
    d = 0
    for a in c:
        d = d * z + v
        v = v * z + a
    return v, d


@calculator(
    id="polynomial_roots",
    title="All roots (real and complex) of a polynomial from its coefficients",
    description="Roots of a_n x^n + ... + a_1 x + a_0 = 0 (degree 1-50), coefficients from the highest power down "
                "(e.g. [1, -6, 11, -6] for x^3 - 6x^2 + 11x - 6). Real roots are listed separately; complex roots "
                "come in conjugate pairs (characteristic equations, filter poles, mechanism positions).",
    inputs=[Input("coefficients", "1", "coefficients from the HIGHEST power to the constant term", many=True,
                  min_items=2, max_items=51, aliases=("coeffs",))],
    outputs=[Output("real_parts", "1", "real parts of all roots (sorted)", many=True, sig=12),
             Output("imag_parts", "1", "imaginary parts of all roots (same order)", many=True, sig=12),
             Output("real_roots", "1", "the real roots only", many=True, sig=12),
             Output("n_real", "1", "number of real roots", integer=True),
             Output("degree", "1", "polynomial degree", integer=True),
             Output("roots_text", "text", "roots written as a + bi")],
    formula=[("Durand-Kerner: z_i <- z_i - p(z_i) / prod_{j != i} (z_i - z_j) (all roots simultaneously)", C_KERNER),
             ("Newton polishing z <- z - p(z)/p'(z) with Horner evaluation", C_BURDEN_POLY)],
    assumptions=["real coefficients; multiple roots are found with reduced accuracy (about sqrt of machine "
                 "precision)"],
    citations=[C_KERNER, C_BURDEN_POLY],
    confidence="high",
    tags=["polynomial roots", "roots", "quadratic equation", "cubic equation", "quartic", "characteristic equation",
          "complex roots", "zeros of polynomial", "solve polynomial"],
    golden=[
        Golden({"coefficients": [1, -6, 11, -6]}, {"real_roots": [1.0, 2.0, 3.0], "n_real": 3}, rel_tol=1e-10,
               source="hand: (x - 1)(x - 2)(x - 3) = x^3 - 6x^2 + 11x - 6", kind="hand"),
        Golden({"coefficients": [1, 0, 1]}, {"real_parts": [0.0, 0.0], "imag_parts": [-1.0, 1.0], "n_real": 0},
               rel_tol=1e-12, abs_tol=1e-12, source="hand: x^2 + 1 = 0 -> x = -i, +i", kind="hand"),
        Golden({"coefficients": [2, -3, -2]}, {"real_roots": [-0.5, 2.0]}, rel_tol=1e-12,
               source="hand: quadratic formula (3 +- sqrt(9 + 16))/4 = (3 +- 5)/4 = 2, -0.5", kind="hand"),
        Golden({"coefficients": [0, 1, 2]}, raises="RangeError",
               source="a zero leading coefficient is refused", kind="hand"),
    ],
)
def polynomial_roots(coefficients):
    c = [float(v) for v in coefficients]
    if c[0] == 0:
        raise RangeError("the leading coefficient (highest power) is zero", fix="drop leading zeros from the list")
    n = len(c) - 1
    mon = [v / c[0] for v in c]
    if n == 1:
        roots = [complex(-mon[1], 0.0)]
    else:
        rad = 1.0 + max(abs(v) for v in mon[1:])
        roots = [rad * (0.4 + 0.9j) ** k for k in range(n)]
        for _ in range(2000):
            delta = 0.0
            new = []
            for i, z in enumerate(roots):
                den = 1.0 + 0j
                for j, w in enumerate(roots):
                    if j != i:
                        den *= (z - w) if z != w else 1e-300
                num = _horner(mon, z)[0]
                zn = z - num / den
                delta = max(delta, abs(zn - z))
                new.append(zn)
            roots = new
            if delta <= 1e-15 * rad:
                break
        polished = []
        for z in roots:
            for _ in range(5):
                v, d = _horner(c, z)
                if d == 0:
                    break
                step = v / d
                z -= step
                if abs(step) <= 1e-16 * max(1.0, abs(z)):
                    break
            polished.append(z)
        roots = polished
    clean = []
    for z in roots:
        re_, im = z.real, z.imag
        scale = max(1.0, abs(z))
        if abs(im) < 1e-10 * scale:
            im = 0.0
        if abs(re_) < 1e-14 * scale:
            re_ = 0.0
        clean.append(complex(re_, im))
    clean.sort(key=lambda z: (round(z.real, 12), z.imag))
    reals = [z.real for z in clean if z.imag == 0.0]
    text = ", ".join(fmt_number(z.real, 10) if z.imag == 0 else
                     f"{fmt_number(z.real, 10)} {'+' if z.imag > 0 else '-'} {fmt_number(abs(z.imag), 10)}i"
                     for z in clean)
    return {"real_parts": [z.real for z in clean], "imag_parts": [z.imag for z in clean], "real_roots": reals,
            "n_real": len(reals), "degree": n, "roots_text": text}


def _adaptive_simpson(f, a, b, tol, depth_max=60):
    def simpson(fa, fm, fb, a_, b_):
        return (b_ - a_) / 6.0 * (fa + 4.0 * fm + fb)

    fa, fb, fm = f(a), f(b), f(0.5 * (a + b))
    whole = simpson(fa, fm, fb, a, b)
    stack = [(a, b, fa, fm, fb, whole, tol, 0)]
    total, err = 0.0, 0.0
    while stack:
        a_, b_, fa_, fm_, fb_, s_, tol_, d = stack.pop()
        m = 0.5 * (a_ + b_)
        lm, rm = 0.5 * (a_ + m), 0.5 * (m + b_)
        flm, frm = f(lm), f(rm)
        left, right = simpson(fa_, flm, fm_, a_, m), simpson(fm_, frm, fb_, m, b_)
        diff = left + right - s_
        if d >= depth_max or abs(diff) <= 15.0 * tol_:
            total += left + right + diff / 15.0
            err += abs(diff) / 15.0
            if d >= depth_max and abs(diff) > 15.0 * tol_:
                raise CalculationError("the integral did not converge (singularity or discontinuity in the "
                                       "interval?)", fix="split the interval at the problem point, or avoid "
                                                         "integrable singularities at the ends")
        else:
            stack.append((a_, m, fa_, flm, fm_, left, tol_ / 2.0, d + 1))
            stack.append((m, b_, fm_, frm, fb_, right, tol_ / 2.0, d + 1))
    return total, err


@calculator(
    id="integrate",
    title="Definite integral of f(x) from a to b (adaptive Simpson quadrature)",
    description="Numerical value of the definite integral of an expression in one variable, e.g. 'exp(-x^2)' from "
                "0 to 1, with an error estimate (areas under curves, work from a force law, energy from a power "
                "profile, average values). Lower > upper gives the negative.",
    inputs=[Input("expression", "text", "integrand f(x)", aliases=("f", "integrand")),
            Input("lower", "1", "lower limit a"), Input("upper", "1", "upper limit b"),
            Input("variable", "text", "integration variable", default="x", default_note="x"),
            Input("tolerance", "1", "requested absolute error", default=1e-10, default_note="1e-10", gt=0, max=1)],
    outputs=[Output("integral", "1", "value of the integral", sig=14),
             Output("error_estimate", "1", "estimated absolute error", sig=3),
             Output("evaluations", "1", "function evaluations used", integer=True),
             Output("mean_value", "1", "average value of f on the interval, integral / (b - a)", sig=12)],
    formula=[("adaptive Simpson: S(a,b) = (b - a)/6 [f(a) + 4 f(m) + f(b)], subdivide until |S_l + S_r - S| <= "
              "15 tol, Richardson correction (S_l + S_r - S)/15", C_BURDEN_QUAD)],
    assumptions=["f finite and piecewise smooth on [a, b] (no singularity at or inside the limits)"],
    citations=[C_BURDEN_QUAD],
    confidence="high",
    tags=["integral", "integrate", "integration", "area under curve", "quadrature", "Simpson", "definite integral",
          "average value"],
    golden=[
        Golden({"expression": "exp(-x^2)", "lower": 0, "upper": 1}, {"integral": 0.7468241328}, rel_tol=1e-9,
               source="Abramowitz & Stegun (1964) Table 7.1: erf(1) = 0.8427007929 -> integral = (sqrt(pi)/2) "
                      "erf(1) = 0.8862269255*0.8427007929 = 0.7468241328", kind="published"),
        Golden({"expression": "sin(x)", "lower": 0, "upper": "3.141592653589793"}, {"integral": 2.0,
                                                                                    "mean_value": 0.636619772},
               rel_tol=1e-9, source="hand: [-cos x]_0^pi = 1 + 1 = 2; mean 2/pi = 0.63662", kind="hand"),
        Golden({"expression": "1/t", "lower": 1, "upper": 2, "variable": "t"}, {"integral": 0.6931471806},
               rel_tol=1e-9, source="hand: ln 2 = 0.6931471806", kind="hand"),
    ],
)
def integrate(expression, lower, upper, variable, tolerance):
    f, count = _f1(expression, variable)
    if lower == upper:
        return {"integral": 0.0, "error_estimate": 0.0, "evaluations": 0, "mean_value": f(lower)}
    sign = 1.0
    a, b = lower, upper
    if a > b:
        a, b, sign = b, a, -1.0
    val, err = _adaptive_simpson(f, a, b, tolerance)
    return {"integral": sign * val, "error_estimate": err, "evaluations": count[0],
            "mean_value": val / (b - a)}


def ridders(f, x: float, h: float, order: int) -> tuple[float, float]:
    """Ridders' extrapolation of central differences (NR3 Sec. 5.7), first or second derivative."""
    con, con2, ntab, safe = 1.4, 1.96, 12, 2.0

    def central(hh):
        if order == 1:
            return (f(x + hh) - f(x - hh)) / (2.0 * hh)
        return (f(x + hh) - 2.0 * f(x) + f(x - hh)) / (hh * hh)

    a = [[0.0] * ntab for _ in range(ntab)]
    hh = h
    a[0][0] = central(hh)
    err = math.inf
    ans = a[0][0]
    for i in range(1, ntab):
        hh /= con
        a[0][i] = central(hh)
        fac = con2
        for j in range(1, i + 1):
            a[j][i] = (a[j - 1][i] * fac - a[j - 1][i - 1]) / (fac - 1.0)
            fac *= con2
            errt = max(abs(a[j][i] - a[j - 1][i]), abs(a[j][i] - a[j - 1][i - 1]))
            if errt <= err:
                err, ans = errt, a[j][i]
        if abs(a[i][i] - a[i - 1][i - 1]) >= safe * err:
            break
    return ans, err


@calculator(
    id="differentiate",
    title="Numerical derivative (first or second) of f(x) at a point",
    description="First or second derivative of an expression at x0 by Ridders' extrapolation of central "
                "differences, with an error estimate (slopes of formulas, sensitivity coefficients for an "
                "uncertainty budget, stiffness from a force law).",
    inputs=[Input("expression", "text", "f(x)", aliases=("f",)), Input("x0", "1", "point of evaluation",
                                                                      aliases=("x", "at")),
            Input("order", "1", "1 = first derivative, 2 = second", integer=True, default=1,
                  default_note="first derivative", min=1, max=2),
            Input("variable", "text", "variable name", default="x", default_note="x"),
            Input("step", "1", "initial step h (shrunk by the extrapolation)", optional=True, gt=0)],
    outputs=[Output("derivative", "1", "f'(x0) or f''(x0)", sig=12),
             Output("error_estimate", "1", "estimated absolute error", sig=3),
             Output("value", "1", "f(x0)", sig=12)],
    formula=[("central differences D1(h) = (f(x+h) - f(x-h))/(2h), D2(h) = (f(x+h) - 2f(x) + f(x-h))/h^2, "
              "extrapolated to h -> 0 (Neville tableau, step ratio 1.4)", C_NR3_DERIV)],
    assumptions=["f smooth near x0 (at least 4 times differentiable)"],
    citations=[C_NR3_DERIV, C_BURDEN_DIFF],
    confidence="high",
    tags=["derivative", "differentiate", "slope", "numerical differentiation", "sensitivity", "second derivative",
          "rate of change", "gradient"],
    golden=[
        Golden({"expression": "x*exp(x)", "x0": 2}, {"derivative": 22.16716829679195}, rel_tol=1e-9,
               source="hand: d/dx (x e^x) = (x + 1) e^x -> 3 e^2 = 22.167168297", kind="hand"),
        Golden({"expression": "x^3", "x0": 2, "order": 2}, {"derivative": 12.0}, rel_tol=1e-8,
               source="hand: d2/dx2 x^3 = 6x = 12", kind="hand"),
        Golden({"expression": "sin(x)", "x0": 0}, {"derivative": 1.0, "value": 0.0}, rel_tol=1e-10, abs_tol=1e-15,
               source="hand: cos 0 = 1", kind="hand"),
    ],
)
def differentiate(expression, x0, order, variable, step):
    f, _ = _f1(expression, variable)
    h = step if step is not None else 0.1 * max(1.0, abs(x0))
    d, err = ridders(f, x0, h, order)
    return {"derivative": d, "error_estimate": err, "value": f(x0)}


def brent_min(f, a: float, b: float, x0: float, tol: float = 1e-10, maxit: int = 500) -> tuple[float, float, int]:
    """Brent's one-dimensional minimisation (golden section + parabolic interpolation), Brent 1973 Ch. 5."""
    cgold = 0.3819660112501051
    x = w = v = x0
    fx = fw = fv = f(x)
    d = e = 0.0
    for it in range(1, maxit + 1):
        xm = 0.5 * (a + b)
        tol1 = tol * abs(x) + 1e-12
        tol2 = 2.0 * tol1
        if abs(x - xm) <= tol2 - 0.5 * (b - a):
            return x, fx, it
        if abs(e) > tol1:
            r = (x - w) * (fx - fv)
            q = (x - v) * (fx - fw)
            p = (x - v) * q - (x - w) * r
            q = 2.0 * (q - r)
            if q > 0:
                p = -p
            q = abs(q)
            etemp = e
            e = d
            if abs(p) >= abs(0.5 * q * etemp) or p <= q * (a - x) or p >= q * (b - x):
                e = (a - x) if x >= xm else (b - x)
                d = cgold * e
            else:
                d = p / q
                u = x + d
                if u - a < tol2 or b - u < tol2:
                    d = math.copysign(tol1, xm - x)
        else:
            e = (a - x) if x >= xm else (b - x)
            d = cgold * e
        u = x + d if abs(d) >= tol1 else x + math.copysign(tol1, d)
        fu = f(u)
        if fu <= fx:
            if u >= x:
                a = x
            else:
                b = x
            v, w, x = w, x, u
            fv, fw, fx = fw, fx, fu
        else:
            if u < x:
                a = u
            else:
                b = u
            if fu <= fw or w == x:
                v, w, fv, fw = w, u, fw, fu
            elif fu <= fv or v == x or v == w:
                v, fv = u, fu
    return x, fx, maxit


@calculator(
    id="minimize_1d",
    title="Minimum or maximum of f(x) on an interval (scan + Brent's method)",
    description="Location and value of the smallest (or largest) value of an expression in one variable on "
                "[lower, upper]: the interval is scanned to locate the global optimum, then refined with Brent's "
                "method (optimal gear ratio, best angle, minimum weight, maximum power transfer).",
    inputs=[Input("expression", "text", "f(x) to minimise / maximise", aliases=("f", "objective")),
            Input("lower", "1", "lower end"), Input("upper", "1", "upper end"),
            Input("maximize", "bool", "find the maximum instead of the minimum", default=False,
                  default_note="minimum"),
            Input("variable", "text", "variable name", default="x", default_note="x"),
            Input("scan_points", "1", "scan subintervals used to find the global optimum", integer=True, default=200,
                  default_note="200", min=3, max=100000)],
    outputs=[Output("x_optimum", "1", "location of the optimum", sig=10),
             Output("f_optimum", "1", "value of f at the optimum", sig=12),
             Output("at_boundary", "bool", "true if the optimum is at an interval end"),
             Output("evaluations", "1", "function evaluations", integer=True)],
    formula=[("Brent: golden-section steps (ratio 0.381966) with parabolic interpolation", C_BRENT_MIN),
             "global bracket from a uniform scan of scan_points + 1 values"],
    assumptions=["f continuous; optima narrower than one scan step can be missed; x accuracy about sqrt(machine "
                 "epsilon) relative (minima are flat)"],
    citations=[C_BRENT_MIN, C_NR3_ROOT],
    confidence="high",
    constraints=[Constraint("lower < upper", lambda v: v["lower"] < v["upper"], fix="lower must be below upper")],
    tags=["minimize", "maximize", "optimum", "optimization", "minimum", "maximum", "best value", "Brent",
          "golden section"],
    golden=[
        Golden({"expression": "(x - 2)^2 + 1", "lower": 0, "upper": 5}, {"x_optimum": 2.0, "f_optimum": 1.0},
               rel_tol=1e-7, source="hand: minimum of (x - 2)^2 + 1 at x = 2, value 1", kind="hand"),
        Golden({"expression": "sin(x)", "lower": 0, "upper": 3, "maximize": True},
               {"x_optimum": 1.5707963268, "f_optimum": 1.0}, rel_tol=1e-7,
               source="hand: max of sin on [0, 3] at pi/2 = 1.5707963, value 1", kind="hand"),
        Golden({"expression": "x", "lower": 1, "upper": 4}, {"x_optimum": 1.0, "at_boundary": True}, rel_tol=1e-9,
               source="hand: an increasing function has its minimum at the lower end x = 1", kind="hand"),
    ],
)
def minimize_1d(expression, lower, upper, maximize, variable, scan_points):
    f0, count = _f1(expression, variable)
    f = (lambda x: -f0(x)) if maximize else f0
    xs = [lower + (upper - lower) * i / scan_points for i in range(scan_points + 1)]
    fs = [f(x) for x in xs]
    k = min(range(len(xs)), key=lambda i: fs[i])
    a, b = xs[max(0, k - 1)], xs[min(scan_points, k + 1)]
    if k in (0, scan_points):
        xo, fo = xs[k], fs[k]
        xb, fb, _ = brent_min(f, a, b, xs[k])
        if fb < fo:
            xo, fo = xb, fb
    else:
        xo, fo, _ = brent_min(f, a, b, xs[k])
    span = upper - lower
    at_b = xo - lower <= 1e-9 * span or upper - xo <= 1e-9 * span
    return {"x_optimum": xo, "f_optimum": -fo if maximize else fo, "at_boundary": at_b, "evaluations": count[0]}


def _rk4(fs, names, t_name, y0, t0, t1, n):
    h = (t1 - t0) / n
    y = list(y0)
    t = t0

    def deriv(tt, yy):
        env = {t_name: tt}
        env.update(zip(names, yy))
        return [float_call(fn, env, "derivative expression") for fn in fs]
    traj = [(t, list(y))]
    for i in range(n):
        k1 = deriv(t, y)
        k2 = deriv(t + h / 2, [a + h / 2 * b for a, b in zip(y, k1)])
        k3 = deriv(t + h / 2, [a + h / 2 * b for a, b in zip(y, k2)])
        k4 = deriv(t + h, [a + h * b for a, b in zip(y, k3)])
        y = [a + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4) for a, b1, b2, b3, b4 in zip(y, k1, k2, k3, k4)]
        t = t0 + (i + 1) * h
        traj.append((t, list(y)))
    return y, traj


@calculator(
    id="ode_solve",
    title="Solve ODEs dy/dt = f(t, y) (initial-value problem, system, classical Runge-Kutta 4)",
    description="Integrates one or more first-order ODEs from t_start to t_end with the classical 4th-order "
                "Runge-Kutta method and a step-doubling error estimate. Higher-order ODEs are written as systems: "
                "y'' = -k/m y becomes variables [y, v], derivatives ['v', '-k/m*y'] (motion, RC/RL circuits, "
                "heating/cooling, tank draining, motor spin-up).",
    inputs=[Input("derivatives", "text", "derivative expressions, one per variable, in terms of t and the variables",
                  many=True, min_items=1, max_items=20, aliases=("equations", "f")),
            Input("variables", "text", "state variable names in the same order, e.g. ['y', 'v']", many=True,
                  min_items=1, max_items=20, aliases=("names",)),
            Input("initial", "1", "initial values at t_start, same order", many=True, min_items=1, max_items=20,
                  aliases=("y0",)),
            Input("t_start", "1", "initial time t0", aliases=("t0",)), Input("t_end", "1", "final time",
                                                                            aliases=("t1",)),
            Input("steps", "1", "number of RK4 steps", integer=True, default=1000, default_note="1000 steps",
                  min=1, max=200000),
            Input("independent", "text", "name of the independent variable", default="t", default_note="t"),
            Input("output_points", "1", "number of rows in the sample table", integer=True, default=11,
                  default_note="11 rows", min=2, max=101)],
    outputs=[Output("y_final", "1", "values of the variables at t_end", many=True, sig=10),
             Output("error_estimate", "1", "estimated error of y_final per variable ((y_2N - y_N)/15)", many=True,
                    sig=3),
             Output("t_samples", "1", "sample times", many=True, sig=8),
             Output("first_variable_samples", "1", "the first variable at the sample times", many=True, sig=10),
             Output("samples_table", "text", "table t | variables at the sample times")],
    formula=[("k1 = f(t, y), k2 = f(t + h/2, y + h k1/2), k3 = f(t + h/2, y + h k2/2), k4 = f(t + h, y + h k3); "
              "y <- y + h (k1 + 2 k2 + 2 k3 + k4)/6", C_BURDEN_RK4),
             "error estimate: repeat with 2N steps, err = (y_2N - y_N) / 15 (Richardson, order 4)"],
    assumptions=["fixed step size; stiff systems need very many steps (the error estimate shows it)"],
    citations=[C_BURDEN_RK4],
    confidence="high",
    constraints=[Constraint("derivatives, variables and initial have the same length",
                            lambda v: len(v["derivatives"]) == len(v["variables"]) == len(v["initial"]),
                            fix="one derivative expression and one initial value per variable"),
                 Constraint("t_end != t_start", lambda v: v["t_end"] != v["t_start"], fix="give a non-zero time span")],
    tags=["ODE", "differential equation", "Runge-Kutta", "RK4", "initial value problem", "simulation",
          "time response", "system of ODEs", "integrate over time", "dynamics"],
    golden=[
        Golden({"derivatives": ["y - t^2 + 1"], "variables": ["y"], "initial": [0.5], "t_start": 0, "t_end": 2,
                "steps": 10}, {"y_final": [5.3053630]}, rel_tol=2e-8,
               source="Burden & Faires 9e Sec. 5.4 Example 3 / Table 5.8: y' = y - t^2 + 1, y(0) = 0.5, h = 0.2, RK4 "
                      "w_10 = 5.3053630 at t = 2 (exact 5.3054720)", kind="published"),
        Golden({"derivatives": ["v", "-y"], "variables": ["y", "v"], "initial": [1, 0], "t_start": 0,
                "t_end": "3.141592653589793", "steps": 2000}, {"y_final": [-1.0, 0.0]}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: y'' = -y, y(0) = 1, y'(0) = 0 -> y = cos t, v = -sin t: at t = pi, (-1, 0)",
               kind="hand"),
        Golden({"derivatives": ["-y/2"], "variables": ["y"], "initial": [10], "t_start": 0, "t_end": 4}, {
               "y_final": [1.353352832]}, rel_tol=1e-9,
               source="hand: RC decay y = 10 e^(-t/2): at t = 4, 10 e^-2 = 1.353353", kind="hand"),
    ],
)
def ode_solve(derivatives, variables, initial, t_start, t_end, steps, independent, output_points):
    _check_names([independent], "independent")
    _check_names(variables, "variables", reserved=(independent,))
    allowed = list(variables) + [independent]
    fs = [compile_float(e, allowed, what=f"derivative of {v}") for e, v in zip(derivatives, variables)]
    if 3 * 4 * steps * len(fs) > _MAX_EVALS * 3:
        raise RangeError("too many steps for this many equations", fix="reduce steps")
    y1, traj = _rk4(fs, variables, independent, initial, t_start, t_end, steps)
    y2, _ = _rk4(fs, variables, independent, initial, t_start, t_end, 2 * steps)
    err = [(b - a) / 15.0 for a, b in zip(y1, y2)]
    idx = sorted({round(i * steps / (output_points - 1)) for i in range(output_points)})
    ts = [traj[i][0] for i in idx]
    first = [traj[i][1][0] for i in idx]
    head = f"{independent} | " + " | ".join(variables)
    rows = [head] + [fmt_number(traj[i][0], 8) + " | " + " | ".join(fmt_number(v, 10) for v in traj[i][1])
                     for i in idx]
    return {"y_final": y1, "error_estimate": err, "t_samples": ts, "first_variable_samples": first,
            "samples_table": "\n".join(rows)}


@calculator(
    id="linear_system_solve",
    title="Solve a linear system A x = b (Gaussian elimination with pivoting), determinant",
    description="Solves n linear equations in n unknowns (n <= 60): matrix A row by row as one flat list, right-"
                "hand side b. Returns x, det(A), the residual and a conditioning indicator (circuit node equations, "
                "statics, mixing problems, calibration).",
    inputs=[Input("matrix", "1", "coefficient matrix A row by row (n^2 numbers)", many=True, min_items=1,
                  max_items=3600, aliases=("a", "A")),
            Input("rhs", "1", "right-hand side b (n numbers)", many=True, min_items=1, max_items=60, aliases=("b",))],
    outputs=[Output("solution", "1", "x", many=True, sig=12), Output("determinant", "1", "det(A)", sig=10),
             Output("residual_max", "1", "max |A x - b| (accuracy check)", sig=3),
             Output("pivot_ratio", "1", "min/max pivot magnitude (tiny = ill-conditioned)", sig=3)],
    formula=[("Gaussian elimination with scaled partial pivoting and back substitution; det = product of pivots "
              "x (-1)^swaps", C_BURDEN_LINSYS)],
    assumptions=["square, non-singular system"],
    citations=[C_BURDEN_LINSYS],
    confidence="high",
    constraints=[Constraint("len(matrix) = len(rhs)^2", lambda v: len(v["matrix"]) == len(v["rhs"]) ** 2,
                            fix="for n unknowns give n*n matrix entries (row by row) and n right-hand sides")],
    tags=["linear system", "simultaneous equations", "matrix", "Gaussian elimination", "solve Ax=b",
          "system of equations", "determinant", "linear algebra"],
    golden=[
        Golden({"matrix": [1, 1, 0, 3, 2, 1, -1, 1, 3, -1, -1, 2, -1, 2, 3, -1], "rhs": [4, 1, -3, 4]},
               {"solution": [-1.0, 2.0, 0.0, 1.0]}, rel_tol=1e-12, abs_tol=1e-12,
               source="hand (system of Burden & Faires 9e Sec. 6.1 Example): check x = (-1, 2, 0, 1): -1 + 2 + 3 = 4; "
                      "-2 + 2 - 0 + 1 = 1; -3 - 2 - 0 + 2 = -3; 1 + 4 + 0 - 1 = 4", kind="hand"),
        Golden({"matrix": [1, 1, 1, 0, 2, 5, 2, 5, -1], "rhs": [6, -4, 27]},
               {"solution": [5.0, 3.0, -2.0], "determinant": -21.0}, rel_tol=1e-12,
               source="hand: x = (5, 3, -2): 5 + 3 - 2 = 6; 6 - 10 = -4; 10 + 15 + 2 = 27; det = 1(-2 - 25) - 1(0 - "
                      "10) + 1(0 - 4) = -27 + 10 - 4 = -21", kind="hand"),
        Golden({"matrix": [1, 2, 2, 4], "rhs": [3, 6]}, raises="RangeError",
               source="a singular matrix is refused", kind="hand"),
    ],
)
def linear_system_solve(matrix, rhs):
    n = len(rhs)
    a = as_matrix(matrix, n, n)
    x, det, ratio = solve(a, list(rhs))
    if ratio < 1e-14:
        raise RangeError("the matrix is singular to working precision", fix="check for dependent equations")
    res = max(abs(sum(a[i][j] * x[j] for j in range(n)) - rhs[i]) for i in range(n))
    warnings = ["matrix is ill-conditioned (pivot ratio < 1e-8): results may be inaccurate"] if ratio < 1e-8 else []
    return {"solution": x, "determinant": det, "residual_max": res, "pivot_ratio": ratio, "_warnings": warnings}


@calculator(
    id="matrix_inverse_determinant",
    title="Matrix inverse and determinant (square matrix up to 60 x 60)",
    description="Inverse (row-major flat list) and determinant of a square matrix, with the residual of A A^-1 - I "
                "(stiffness / compliance matrices, coordinate transforms, admittance matrices).",
    inputs=[Input("matrix", "1", "square matrix row by row (n^2 numbers)", many=True, min_items=1, max_items=3600,
                  aliases=("a", "A"))],
    outputs=[Output("inverse", "1", "A^-1 row by row", many=True, sig=12),
             Output("determinant", "1", "det(A)", sig=12), Output("n", "1", "matrix size", integer=True),
             Output("identity_error", "1", "max |A A^-1 - I|", sig=3)],
    formula=[("Gauss-Jordan via LU with pivoting: solve A X = I column by column", C_BURDEN_LINSYS)],
    assumptions=["non-singular matrix"],
    citations=[C_BURDEN_LINSYS],
    confidence="high",
    constraints=[Constraint("the number of entries is a perfect square",
                            lambda v: math.isqrt(len(v["matrix"])) ** 2 == len(v["matrix"]),
                            fix="give n*n entries row by row")],
    tags=["matrix inverse", "inverse matrix", "determinant", "linear algebra", "invert matrix"],
    golden=[
        Golden({"matrix": [4, 7, 2, 6]}, {"inverse": [0.6, -0.7, -0.2, 0.4], "determinant": 10.0}, rel_tol=1e-12,
               source="hand: det = 24 - 14 = 10; inverse = (1/10)[[6, -7], [-2, 4]]", kind="hand"),
        Golden({"matrix": [6, 1, 1, 4, -2, 5, 2, 8, 7]}, {"determinant": -306.0}, rel_tol=1e-12,
               source="hand: 6(-14 - 40) - 1(28 - 10) + 1(32 + 4) = -324 - 18 + 36 = -306", kind="hand"),
    ],
)
def matrix_inverse_determinant(matrix):
    n = math.isqrt(len(matrix))
    a = as_matrix(matrix, n, n)
    inv, det, ratio = inverse(a)
    if ratio < 1e-14:
        raise RangeError("the matrix is singular to working precision", fix="check the entries")
    err = max(abs(sum(a[i][k] * inv[k][j] for k in range(n)) - (1.0 if i == j else 0.0))
              for i in range(n) for j in range(n))
    return {"inverse": [v for row in inv for v in row], "determinant": det, "n": n, "identity_error": err}


@calculator(
    id="nonlinear_system_solve",
    title="Solve a system of nonlinear equations F(x) = 0 (damped Newton, numerical Jacobian)",
    description="Solves n equations in n unknowns written as expressions equal to zero (e.g. ['x^2 + y^2 - 25', "
                "'y - x - 1']) from an initial guess, by Newton's method with a finite-difference Jacobian and "
                "backtracking (mechanism closure, intersection of curves, equilibrium, operating points).",
    inputs=[Input("equations", "text", "expressions that must equal zero", many=True, min_items=1, max_items=20),
            Input("variables", "text", "unknown names, same count", many=True, min_items=1, max_items=20),
            Input("initial_guess", "1", "starting values, same order", many=True, min_items=1, max_items=20,
                  aliases=("guess", "x0")),
            Input("tolerance", "1", "convergence tolerance on max |F|", default=1e-12, default_note="1e-12", gt=0,
                  max=1e-2)],
    outputs=[Output("solution", "1", "values of the unknowns", many=True, sig=12),
             Output("residual_max", "1", "max |F(solution)|", sig=3),
             Output("iterations", "1", "Newton iterations", integer=True)],
    formula=[("x <- x - lambda J^-1 F(x), J_ij = dF_i/dx_j by central differences, lambda halved until |F| "
              "decreases", C_BURDEN_NEWTONSYS)],
    assumptions=["a solution near the initial guess; different guesses can give different solutions"],
    citations=[C_BURDEN_NEWTONSYS, C_BURDEN_LINSYS],
    confidence="high",
    constraints=[Constraint("equations, variables and initial_guess have the same length",
                            lambda v: len(v["equations"]) == len(v["variables"]) == len(v["initial_guess"]),
                            fix="one equation and one starting value per unknown")],
    tags=["nonlinear system", "simultaneous nonlinear equations", "Newton", "solve equations", "intersection",
          "system of equations", "Newton-Raphson"],
    golden=[
        Golden({"equations": ["3*x1 - cos(x2*x3) - 0.5", "x1^2 - 81*(x2 + 0.1)^2 + sin(x3) + 1.06",
                              "exp(-x1*x2) + 20*x3 + (10*pi - 3)/3"],
                "variables": ["x1", "x2", "x3"], "initial_guess": [0.1, 0.1, -0.1]},
               {"solution": [0.5, 0.0, -0.5235987756]}, rel_tol=1e-9, abs_tol=1e-10,
               source="Burden & Faires 9e Sec. 10.2 Example 1: solution (0.5, 0, -pi/6); hand check: 1.5 - 1 - 0.5 = "
                      "0; 0.25 - 0.81 - 0.5 + 1.06 = 0; 1 - 10 pi/3 + (10 pi - 3)/3 = 0", kind="published"),
        Golden({"equations": ["x^2 + y^2 - 25", "y - x - 1"], "variables": ["x", "y"], "initial_guess": [2, 2]},
               {"solution": [3.0, 4.0]}, rel_tol=1e-10, source="hand: 9 + 16 = 25 and 4 - 3 - 1 = 0", kind="hand"),
    ],
)
def nonlinear_system_solve(equations, variables, initial_guess, tolerance):
    _check_names(variables, "variables")
    fs = [compile_float(e, variables, what=f"equation {i + 1}") for i, e in enumerate(equations)]
    n = len(fs)

    def F(x):
        env = dict(zip(variables, x))
        return [float_call(fn, env, "equation") for fn in fs]
    x = list(initial_guess)
    fx = F(x)
    norm = max(abs(v) for v in fx)
    for it in range(1, 201):
        if norm <= tolerance:
            return {"solution": x, "residual_max": norm, "iterations": it - 1}
        jac = [[0.0] * n for _ in range(n)]
        for j in range(n):
            h = 1e-6 * max(1.0, abs(x[j]))
            xp, xm = list(x), list(x)
            xp[j] += h
            xm[j] -= h
            fp, fm = F(xp), F(xm)
            for i in range(n):
                jac[i][j] = (fp[i] - fm[i]) / (2 * h)
        try:
            dx, _, ratio = solve(jac, [-v for v in fx])
        except RangeError:
            raise CalculationError("the Jacobian is singular at the current point", fix="try another initial guess")
        lam = 1.0
        while lam > 1e-10:
            xn = [a + lam * b for a, b in zip(x, dx)]
            try:
                fn_ = F(xn)
                nn = max(abs(v) for v in fn_)
            except CalculationError:
                nn = math.inf
            if nn < norm or nn <= tolerance:
                break
            lam *= 0.5
        else:
            raise CalculationError("Newton iteration stalled (no decrease of |F|)", fix="try another initial guess")
        x, fx, norm = xn, fn_, nn
    if norm <= max(tolerance, 1e-9):
        return {"solution": x, "residual_max": norm, "iterations": 200,
                "_warnings": ["converged to the looser tolerance 1e-9 only"]}
    raise CalculationError("Newton iteration did not converge in 200 iterations", fix="try another initial guess")
