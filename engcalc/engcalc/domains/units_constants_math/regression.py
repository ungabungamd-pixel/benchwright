"""Least-squares fitting of test data: straight line (with or without intercept, standard errors, confidence and
prediction intervals), polynomial of degree 1-10 (Householder QR with column equilibration, not the normal
equations) and linearised exponential / power / logarithmic / reciprocal models."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, fmt_number

from . import _datasets as D
from ._linalg import lstsq
from ._refs import C_ANSCOMBE, C_BURDEN_LSQ, C_EH_LSQ, C_NR3_LSQ, C_STRD_LLS
from ._special import t_ppf


def _check_xy(x, y):
    if len(x) != len(y):
        raise RangeError(f"x has {len(x)} values but y has {len(y)}", fix="give one y for every x")


@calculator(
    id="linear_regression",
    title="Linear regression (least-squares line): slope, intercept, R^2, std errors, intervals",
    description="Fits y = a + b x (or y = b x through the origin) to data: slope, intercept, their standard errors "
                "and confidence half-widths, R^2 and correlation r, residual standard deviation, and optionally the "
                "predicted y at x_predict with confidence (mean response) and prediction intervals. Calibration "
                "curves, sensor scaling, stiffness from load-deflection data.",
    inputs=[Input("x", "1", "x values (independent variable)", many=True, min_items=3, max_items=100000),
            Input("y", "1", "y values (dependent variable), same count", many=True, min_items=3, max_items=100000),
            Input("through_origin", "bool", "force the line through (0, 0)", default=False,
                  default_note="ordinary line with intercept"),
            Input("x_predict", "1", "x at which to predict y (optional)", optional=True),
            Input("confidence", "%", "confidence level for the intervals", default="95 %", default_note="95 %",
                  min=50, lt=100, range_note="confidence levels are 50 to 99.99 %", fix="write the level in percent, e.g. '95 %' (a bare 0.95 means 0.95 %)")],
    outputs=[Output("slope", "1", "slope b", sig=12), Output("intercept", "1", "intercept a (0 through origin)", sig=12),
             Output("slope_std_error", "1", "standard error of b", sig=10),
             Output("intercept_std_error", "1", "standard error of a", sig=10),
             Output("slope_ci_half_width", "1", "t * se(b)", sig=8),
             Output("intercept_ci_half_width", "1", "t * se(a)", sig=8),
             Output("r_squared", "1", "coefficient of determination (uncentred for a line through the origin)",
                    sig=12),
             Output("r", "1", "Pearson correlation coefficient (sign of the slope)", sig=10),
             Output("residual_std", "1", "residual standard deviation sqrt(RSS / dof)", sig=10),
             Output("dof", "1", "residual degrees of freedom", integer=True),
             Output("y_predict", "1", "a + b x_predict (0 if no x_predict)", sig=10),
             Output("y_predict_ci_half_width", "1", "confidence half-width of the mean response at x_predict", sig=8),
             Output("y_predict_pi_half_width", "1", "prediction half-width for a new observation at x_predict",
                    sig=8),
             Output("equation", "text", "fitted equation")],
    formula=["b = Sxy / Sxx, a = ybar - b xbar (Sxx = sum (x - xbar)^2, Sxy = sum (x - xbar)(y - ybar))",
             "s = sqrt(RSS / (n - 2)), se(b) = s / sqrt(Sxx), se(a) = s sqrt(1/n + xbar^2 / Sxx)",
             "through origin: b = sum x y / sum x^2, s = sqrt(RSS/(n - 1)), R^2 = 1 - RSS / sum y^2",
             "CI(x0) = t s sqrt(1/n + (x0 - xbar)^2 / Sxx); PI(x0) = t s sqrt(1 + 1/n + (x0 - xbar)^2 / Sxx)"],
    assumptions=["errors only in y, independent, constant variance, approximately normal (for the intervals)"],
    citations=[C_EH_LSQ, C_NR3_LSQ, C_STRD_LLS],
    confidence="high",
    constraints=[Constraint("x and y have equal length", lambda v: len(v["x"]) == len(v["y"]),
                            fix="give one y for every x")],
    tags=["linear regression", "least squares", "line fit", "trend line", "slope", "intercept", "R squared",
          "correlation", "calibration curve", "best fit line", "standard error", "prediction interval"],
    golden=[
        Golden({"x": D.NORRIS_X, "y": D.NORRIS_Y},
               {"intercept": D.NORRIS_CERT["beta"][0], "slope": D.NORRIS_CERT["beta"][1],
                "intercept_std_error": D.NORRIS_CERT["sd_beta"][0], "slope_std_error": D.NORRIS_CERT["sd_beta"][1],
                "residual_std": D.NORRIS_CERT["resid_sd"], "r_squared": D.NORRIS_CERT["r2"]}, rel_tol=1e-9,
               source="NIST StRD Norris (ozone monitor calibration, 36 obs.) certified: B0 = -0.262323073774029, "
                      "B1 = 1.00211681802045, sd 0.232818234301152 / 0.429796848199937e-3, resid sd "
                      "0.884796396144373, R^2 0.999993745883712", kind="published"),
        Golden({"x": [10, 8, 13, 9, 11, 14, 6, 4, 12, 7, 5],
                "y": [8.04, 6.95, 7.58, 8.81, 8.33, 9.96, 7.24, 4.26, 10.84, 4.82, 5.68]},
               {"intercept": 3.00, "slope": 0.500, "r": 0.816}, tol={"intercept": 2e-3, "slope": 1e-3, "r": 1e-3},
               source="Anscombe (1973) Table 1, data set I: fitted y = 3.00 + 0.500 x, correlation 0.816",
               kind="published"),
        Golden({"x": D.NOINT1_X, "y": D.NOINT1_Y, "through_origin": True},
               {"slope": D.NOINT1_CERT["beta"][0], "slope_std_error": D.NOINT1_CERT["sd_beta"][0],
                "residual_std": D.NOINT1_CERT["resid_sd"], "r_squared": D.NOINT1_CERT["r2"]}, rel_tol=1e-9,
               source="NIST StRD NoInt1 (y = B1 x, no intercept) certified: B1 = 2.07438016528926, sd "
                      "0.0165289256198347, resid sd 3.56753034006338, R^2 0.999365492298663", kind="published"),
        Golden({"x": [1, 2, 3, 4, 5], "y": [2, 4, 5, 4, 5], "x_predict": 6},
               {"slope": 0.6, "intercept": 2.2, "r_squared": 0.6, "y_predict": 5.8}, rel_tol=1e-12,
               source="hand: xbar 3, ybar 4, Sxy = 6, Sxx = 10 -> b = 0.6, a = 2.2; SST = 6, SSR = 0.6*6 = 3.6 -> "
                      "R^2 = 0.6; y(6) = 2.2 + 3.6 = 5.8", kind="hand"),
    ],
)
def linear_regression(x, y, through_origin, x_predict, confidence):
    n = len(x)
    alpha = 1 - confidence / 100.0
    if through_origin:
        sxx0 = math.fsum(v * v for v in x)
        if sxx0 == 0:
            raise RangeError("all x are zero", fix="give non-zero x values")
        b = math.fsum(u * v for u, v in zip(x, y)) / sxx0
        a = 0.0
        rss = math.fsum((v - b * u) ** 2 for u, v in zip(x, y))
        dof = n - 1
        s = math.sqrt(rss / dof)
        se_b, se_a = s / math.sqrt(sxx0), 0.0
        syy0 = math.fsum(v * v for v in y)
        r2 = 1 - rss / syy0 if syy0 else 1.0
        xbar, sxx = 0.0, sxx0
        lever0 = 0.0
    else:
        xbar, ybar = math.fsum(x) / n, math.fsum(y) / n
        sxx = math.fsum((u - xbar) ** 2 for u in x)
        if sxx == 0:
            raise RangeError("all x values are equal: the slope is undefined", fix="use at least two distinct x")
        sxy = math.fsum((u - xbar) * (v - ybar) for u, v in zip(x, y))
        syy = math.fsum((v - ybar) ** 2 for v in y)
        b = sxy / sxx
        a = ybar - b * xbar
        rss = math.fsum((v - a - b * u) ** 2 for u, v in zip(x, y))
        dof = n - 2
        s = math.sqrt(rss / dof)
        se_b, se_a = s / math.sqrt(sxx), s * math.sqrt(1.0 / n + xbar * xbar / sxx)
        r2 = 1 - rss / syy if syy else 1.0
        lever0 = 1.0 / n
    t = t_ppf(1 - alpha / 2, dof)
    yp = ci = pi = 0.0
    if x_predict is not None:
        yp = a + b * x_predict
        lev = lever0 + (x_predict - xbar) ** 2 / sxx
        ci, pi = t * s * math.sqrt(lev), t * s * math.sqrt(1 + lev)
    r = math.copysign(math.sqrt(max(0.0, r2)), b)
    eq = f"y = {fmt_number(b, 8)} x" if through_origin else f"y = {fmt_number(a, 8)} + {fmt_number(b, 8)} x"
    return {"slope": b, "intercept": a, "slope_std_error": se_b, "intercept_std_error": se_a,
            "slope_ci_half_width": t * se_b, "intercept_ci_half_width": t * se_a, "r_squared": r2, "r": r,
            "residual_std": s, "dof": dof, "y_predict": yp, "y_predict_ci_half_width": ci,
            "y_predict_pi_half_width": pi, "equation": eq.replace("+ -", "- ")}


def poly_fit(x: list[float], y: list[float], degree: int) -> tuple[list[float], list[float], float, int]:
    """Coefficients (ascending powers), their standard errors, residual sd, dof - QR with equilibrated columns."""
    n = len(x)
    if n <= degree:
        raise RangeError(f"a degree-{degree} polynomial needs at least {degree + 1} points (got {n})",
                         fix="give more points or lower the degree")
    if len(set(x)) <= degree:
        raise RangeError(f"only {len(set(x))} distinct x values for a degree-{degree} fit",
                         fix="give more distinct x values or lower the degree")
    cols = [[xi ** k for xi in x] for k in range(degree + 1)]
    scales = [math.sqrt(math.fsum(v * v for v in c)) or 1.0 for c in cols]
    scols = [[v / sc for v in c] for c, sc in zip(cols, scales)]
    beta_s, cov_s, rss = lstsq(scols, y)
    beta = [b / sc for b, sc in zip(beta_s, scales)]
    dof = n - degree - 1
    s = math.sqrt(rss / dof) if dof > 0 else 0.0
    se = [s * math.sqrt(max(0.0, cov_s[k][k])) / scales[k] for k in range(degree + 1)]
    return beta, se, s, dof


@calculator(
    id="polynomial_regression",
    title="Polynomial least-squares fit (degree 1-10): coefficients, std errors, R^2, prediction",
    description="Fits y = b0 + b1 x + ... + bk x^k to data by orthogonal (Householder QR) least squares: "
                "coefficients in ascending powers, their standard errors, R^2, residual standard deviation and the "
                "fitted value at x_predict (load-cell / thermocouple calibration, motor curves, drag polars).",
    inputs=[Input("x", "1", "x values", many=True, min_items=2, max_items=100000),
            Input("y", "1", "y values, same count", many=True, min_items=2, max_items=100000),
            Input("degree", "1", "polynomial degree k", integer=True, min=1, max=10),
            Input("x_predict", "1", "x at which to evaluate the fit (optional)", optional=True)],
    outputs=[Output("coefficients", "1", "b0, b1, ..., bk (ascending powers of x)", many=True, sig=12),
             Output("std_errors", "1", "standard errors of b0..bk", many=True, sig=8),
             Output("r_squared", "1", "coefficient of determination", sig=12),
             Output("residual_std", "1", "residual standard deviation sqrt(RSS/(n - k - 1))", sig=10),
             Output("y_predict", "1", "fit evaluated at x_predict (0 if not given)", sig=10),
             Output("equation", "text", "fitted polynomial")],
    formula=["minimise sum (y_i - sum_j b_j x_i^j)^2 by QR decomposition of the Vandermonde matrix (columns scaled)",
             "se(b_j) = s sqrt([(X^T X)^-1]_jj), s^2 = RSS / (n - k - 1)"],
    assumptions=["errors only in y, independent, constant variance", "high degrees extrapolate badly"],
    citations=[C_NR3_LSQ, C_BURDEN_LSQ, C_STRD_LLS],
    confidence="high",
    constraints=[Constraint("x and y have equal length", lambda v: len(v["x"]) == len(v["y"]),
                            fix="give one y for every x")],
    tags=["polynomial fit", "curve fit", "quadratic fit", "cubic fit", "least squares", "regression",
          "calibration", "trend line", "polyfit"],
    golden=[
        Golden({"x": D.PONTIUS_X, "y": D.PONTIUS_Y, "degree": 2},
               {"coefficients": D.PONTIUS_CERT["beta"], "std_errors": D.PONTIUS_CERT["sd_beta"],
                "residual_std": D.PONTIUS_CERT["resid_sd"], "r_squared": D.PONTIUS_CERT["r2"]}, rel_tol=1e-7,
               source="NIST StRD Pontius (load cell calibration, 40 obs.) certified: B0 0.673565789473684e-3, B1 "
                      "0.732059160401003e-6, B2 -0.316081871345029e-14, resid sd 0.205177424076185e-3",
               kind="published"),
        Golden({"x": D.WAMPLER1_X, "y": D.WAMPLER1_Y, "degree": 5, "x_predict": 2},
               {"coefficients": D.WAMPLER1_CERT["beta"], "y_predict": 63.0}, rel_tol=1e-7,
               source="NIST StRD Wampler1 certified: y = 1 + x + x^2 + x^3 + x^4 + x^5 exactly (all B = 1); hand: "
                      "at x = 2: 1 + 2 + 4 + 8 + 16 + 32 = 63", kind="published"),
        Golden({"x": [0, 1, 2, 3], "y": [1, 3, 7, 13], "degree": 2}, {"coefficients": [1.0, 1.0, 1.0],
                                                                      "r_squared": 1.0},
               rel_tol=1e-9, source="hand: y = 1 + x + x^2 fits exactly: 1, 3, 7, 13", kind="hand"),
    ],
)
def polynomial_regression(x, y, degree, x_predict):
    _check_xy(x, y)
    beta, se, s, dof = poly_fit(x, y, degree)
    n = len(y)
    ybar = math.fsum(y) / n
    syy = math.fsum((v - ybar) ** 2 for v in y)
    rss = math.fsum((v - sum(b * u ** k for k, b in enumerate(beta))) ** 2 for u, v in zip(x, y))
    r2 = 1 - rss / syy if syy else 1.0
    yp = sum(b * x_predict ** k for k, b in enumerate(beta)) if x_predict is not None else 0.0
    terms = [fmt_number(beta[0], 8)] + [f"{fmt_number(b, 8)} x" + (f"^{k}" if k > 1 else "")
                                         for k, b in enumerate(beta) if k > 0]
    return {"coefficients": beta, "std_errors": se, "r_squared": r2, "residual_std": s, "y_predict": yp,
            "equation": ("y = " + " + ".join(terms)).replace("+ -", "- ")}


@calculator(
    id="curve_fit_linearized",
    title="Fit exponential, power-law, logarithmic or reciprocal models (linearised LSQ)",
    description="Fits y = a e^(b x) (growth/decay, RC discharge), y = a x^b (power law: Paris, drag, scaling), "
                "y = a + b ln x (logarithmic) or y = a + b / x (hyperbolic) by straight-line least squares on the "
                "transformed data; returns a, b, R^2 of the transformed fit, the half-life / doubling distance for "
                "the exponential and the fitted value at x_predict.",
    inputs=[Input("x", "1", "x values", many=True, min_items=3, max_items=100000),
            Input("y", "1", "y values, same count", many=True, min_items=3, max_items=100000),
            Input("model", "text", "model to fit",
                  choices={"exponential": "y = a exp(b x) (needs y > 0)", "power": "y = a x^b (needs x, y > 0)",
                           "logarithmic": "y = a + b ln(x) (needs x > 0)", "reciprocal": "y = a + b / x (x != 0)"}),
            Input("x_predict", "1", "x at which to evaluate the fit (optional)", optional=True)],
    outputs=[Output("a", "1", "coefficient a", sig=10), Output("b", "1", "coefficient b", sig=10),
             Output("r_squared_transformed", "1", "R^2 of the straight-line fit in transformed coordinates", sig=10),
             Output("y_predict", "1", "fitted y at x_predict (0 if not given)", sig=10),
             Output("characteristic_x", "1", "exponential: ln(2)/|b| (half-life or doubling interval); else 0",
                    sig=8),
             Output("equation", "text", "fitted equation")],
    formula=["exponential: ln y = ln a + b x", "power: ln y = ln a + b ln x", "logarithmic: y = a + b ln x",
             "reciprocal: y = a + b (1/x)"],
    assumptions=["least squares in the TRANSFORMED variables (relative errors for exp/power models)"],
    citations=[C_NR3_LSQ, C_BURDEN_LSQ],
    confidence="high",
    constraints=[Constraint("x and y have equal length", lambda v: len(v["x"]) == len(v["y"]),
                            fix="give one y for every x")],
    tags=["exponential fit", "power law fit", "log fit", "curve fit", "decay", "growth", "half life",
          "nonlinear regression", "trend"],
    golden=[
        Golden({"x": [0, 1, 2, 3, 4], "y": [2.0, 3.297442541, 5.436563657, 8.963378141, 14.7781122],
                "model": "exponential", "x_predict": 5}, {"a": 2.0, "b": 0.5, "y_predict": 24.36498792,
                                                          "characteristic_x": 1.386294361},
               rel_tol=1e-8, source="hand: data y = 2 e^(0.5 x) (2, 2e^0.5 = 3.297443, ...): a = 2, b = 0.5; y(5) = "
                                    "2 e^2.5 = 24.364988; doubling ln2/0.5 = 1.386294", kind="hand"),
        Golden({"x": [1, 2, 3, 4, 5], "y": [3, 12, 27, 48, 75], "model": "power"}, {"a": 3.0, "b": 2.0},
               rel_tol=1e-10, source="hand: y = 3 x^2 exactly -> a = 3, b = 2", kind="hand"),
        Golden({"x": [1, 2.718281828459045, 7.38905609893065], "y": [1, 3, 5], "model": "logarithmic"},
               {"a": 1.0, "b": 2.0}, rel_tol=1e-10, source="hand: y = 1 + 2 ln x at x = 1, e, e^2 -> 1, 3, 5",
               kind="hand"),
    ],
)
def curve_fit_linearized(x, y, model, x_predict):
    if model in ("exponential", "power") and any(v <= 0 for v in y):
        raise RangeError(f"the {model} model needs all y > 0", fix="use a model without logarithms of y, or shift y")
    if model in ("power", "logarithmic") and any(v <= 0 for v in x):
        raise RangeError(f"the {model} model needs all x > 0", fix="remove x <= 0 points or use another model")
    if model == "reciprocal" and any(v == 0 for v in x):
        raise RangeError("the reciprocal model needs x != 0", fix="remove x = 0 points")
    tx = {"exponential": lambda v: v, "power": math.log, "logarithmic": math.log, "reciprocal": lambda v: 1.0 / v}[model]
    ty = math.log if model in ("exponential", "power") else (lambda v: v)
    X, Y = [tx(v) for v in x], [ty(v) for v in y]
    n = len(X)
    xb, yb = math.fsum(X) / n, math.fsum(Y) / n
    sxx = math.fsum((u - xb) ** 2 for u in X)
    if sxx == 0:
        raise RangeError("the transformed x values are all equal", fix="use distinct x values")
    syy = math.fsum((v - yb) ** 2 for v in Y)
    b = math.fsum((u - xb) * (v - yb) for u, v in zip(X, Y)) / sxx
    c0 = yb - b * xb
    rss = math.fsum((v - c0 - b * u) ** 2 for u, v in zip(X, Y))
    r2 = 1 - rss / syy if syy else 1.0
    a = math.exp(c0) if model in ("exponential", "power") else c0
    if x_predict is None:
        yp = 0.0
    elif model == "exponential":
        yp = a * math.exp(b * x_predict)
    elif model == "power":
        if x_predict <= 0:
            raise RangeError("x_predict must be > 0 for the power model")
        yp = a * x_predict ** b
    elif model == "logarithmic":
        if x_predict <= 0:
            raise RangeError("x_predict must be > 0 for the logarithmic model")
        yp = a + b * math.log(x_predict)
    else:
        if x_predict == 0:
            raise RangeError("x_predict must be non-zero for the reciprocal model")
        yp = a + b / x_predict
    eq = {"exponential": f"y = {fmt_number(a, 8)} exp({fmt_number(b, 8)} x)",
          "power": f"y = {fmt_number(a, 8)} x^{fmt_number(b, 8)}",
          "logarithmic": f"y = {fmt_number(a, 8)} + {fmt_number(b, 8)} ln(x)",
          "reciprocal": f"y = {fmt_number(a, 8)} + {fmt_number(b, 8)} / x"}[model]
    char = math.log(2) / abs(b) if (model == "exponential" and b != 0) else 0.0
    return {"a": a, "b": b, "r_squared_transformed": r2, "y_predict": yp, "characteristic_x": char,
            "equation": eq.replace("+ -", "- ")}
