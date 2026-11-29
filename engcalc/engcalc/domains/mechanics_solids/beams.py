"""Beams: standard load/support cases (reactions, moments, slopes, deflections), superposition solvers for
several point loads plus a uniform load, flexure and shear stress, shear flow, curved beams.

Conventions: loads act downward and are given as positive magnitudes; reported deflections and slopes are
magnitudes in the direction of the load; x is measured from the LEFT support (simply supported, fixed-fixed),
from the PINNED end (propped cantilever) or from the FIXED end (cantilever)."""
from __future__ import annotations

import functools
import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._refs import (C_AISC_BEAMS, C_GERE_BEAMTABLES, C_GERE_FLEXURE, C_GERE_INDET, C_GERE_SHEARBEAM, C_ROARK_BEAMS,
                    C_SHIG_BEAMTABLE, C_SHIG_CURVED, GERE8, global_max, inp_e, inp_i, inp_len)

_ASSUME = ["Euler-Bernoulli beam: linear elastic, small deflection, plane sections remain plane",
           "prismatic beam (constant E I)", "shear deformation neglected (slender beam, L/depth > ~10)",
           "self-weight not included unless added as a uniform load"]
_TAGS = ["beam", "deflection", "bending moment", "reaction", "slope", "beam formula", "beam calculator"]


def _large_deflection(defl: tuple, slopes: tuple, span: str = "length", extra: str | None = None):
    """Wrap a beam formula: warn when the result leaves small-deflection theory (slope > 0.1 rad or deflection
    > span/20). functools.wraps keeps the signature the calculator contract inspects."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(**kw):
            out = fn(**kw)
            length = kw[span] + (kw[extra] if extra else 0.0)
            d = max((abs(out[k]) for k in defl), default=0.0)
            th = max((abs(out[k]) for k in slopes), default=0.0)
            if d > length / 20.0 or th > 0.1:
                out.setdefault("_warnings", []).append(
                    f"large deflection (delta/L = {d / length:.3g}, slope = {th:.3g} rad): Euler-Bernoulli "
                    "small-deflection results are no longer accurate (keep delta < L/20 and slope < 0.1 rad); "
                    "check E (GPa, not MPa) and I units, or use a stiffer section")
            return out
        return wrapper
    return deco


def _p() -> Input:
    return Input("load", "N", "concentrated load P (downward), e.g. '10 kN' or '500 lbf'", gt=0, aliases=("p", "force"))


def _w() -> Input:
    return Input("w", "N/m", "uniformly distributed load intensity w (downward), e.g. '5 kN/m', '100 lbf/ft'", gt=0,
                 aliases=("udl", "distributed_load"))


def _a(what: str) -> Input:
    return Input("a", "m", what, gt=0, optional=True)


def _a_inside(fix: str = "a must lie strictly between 0 and the span"):
    return Constraint("0 < a < length", lambda v: v["a"] is None or 0 < v["a"] < v["length"], fix=fix)


# ================================================================================================ simply supported
@calculator(
    id="beam_simply_supported_point_load",
    title="Simply supported beam, point load anywhere: reactions, moment, slopes, deflection",
    description="Reactions, maximum bending moment, end slopes, deflection under the load and maximum deflection "
                "(with its location) of a simply supported beam carrying one concentrated load P at distance a "
                "from the left support (omit a for a central load).",
    inputs=[_p(), inp_len(), _a("distance of the load from the LEFT support (omit = midspan)"), inp_e(), inp_i()],
    outputs=[Output("reaction_left", "N", "left support reaction P b / L"),
             Output("reaction_right", "N", "right support reaction P a / L"),
             Output("m_max", "N*m", "maximum bending moment (under the load) P a b / L"),
             Output("delta_load", "m", "deflection under the load P a^2 b^2 / (3 E I L)"),
             Output("delta_max", "m", "maximum deflection"),
             Output("x_delta_max", "m", "location of the maximum deflection from the left support"),
             Output("slope_left", "rad", "slope at the left support P a b (L + b) / (6 E I L)"),
             Output("slope_right", "rad", "slope at the right support P a b (L + a) / (6 E I L)")],
    formula=["b = L - a", "R1 = P b / L, R2 = P a / L, M_max = P a b / L", "delta(a) = P a^2 b^2 / (3 E I L)",
             "a >= b: delta_max = P b (L^2 - b^2)^1.5 / (9 sqrt(3) E I L) at x = sqrt((L^2 - b^2)/3) "
             "(mirror for a < b)",
             "theta1 = P a b (L + b) / (6 E I L), theta2 = P a b (L + a) / (6 E I L)",
             "central load: M = P L / 4, delta = P L^3 / (48 E I)"],
    assumptions=_ASSUME,
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["simply supported", "point load", "concentrated load", "pin-roller", "midspan load",
                  "offset load"],
    constraints=[_a_inside()],
    golden=[
        Golden({"load": "10 kN", "length": "4 m", "youngs_modulus": "200 GPa", "i": "1e7 mm^4"},
               {"reaction_left": 5000.0, "m_max": 10000.0, "delta_max": "6.6666667 mm", "delta_load": "6.6666667 mm",
                "x_delta_max": 2.0, "slope_left": 5e-3}, rel_tol=1e-7,
               source="hand: central load: R = P/2 = 5 kN; M = PL/4 = 10e3*4/4 = 10 kN*m; delta = PL^3/(48EI) = "
                      "10e3*64/(48*200e9*1e-5) = 6.6667e-3 m; theta = PL^2/(16EI) = 160000/3.2e7 = 5e-3 rad",
               kind="hand"),
        Golden({"load": "10 kN", "length": "4 m", "a": "1 m", "youngs_modulus": "200 GPa", "i": "1e7 mm^4"},
               {"reaction_left": 7500.0, "reaction_right": 2500.0, "m_max": 7500.0, "delta_load": 3.75e-3,
                "delta_max": 4.658474953e-3, "x_delta_max": 1.763932023, "slope_left": 4.375e-3,
                "slope_right": 3.125e-3}, rel_tol=1e-8,
               source="hand: a = 1, b = 3: R1 = 10e3*3/4 = 7500, R2 = 2500; M = 10e3*1*3/4 = 7500; delta(a) = "
                      "10e3*1*9/(3*2e6*4) = 3.75e-3; a < b -> delta_max = P a (L^2 - a^2)^1.5/(9 sqrt3 EI L) = "
                      "10e3*15^1.5/(9*1.7320508*2e6*4) = 4.658475e-3 at x = 4 - sqrt(15/3) = 1.763932; theta1 = "
                      "10e3*3*7/(6*4*2e6) = 4.375e-3; theta2 = 10e3*3*5/4.8e7 = 3.125e-3", kind="hand"),
        Golden({"load": "10 kN", "length": "4 m", "a": "5 m", "youngs_modulus": "200 GPa", "i": "1e7 mm^4"},
               raises="InputError", source="load position beyond the span is refused", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ("slope_left", "slope_right"))
def beam_simply_supported_point_load(load, length, a, youngs_modulus, i):
    p, L, ei = load, length, youngs_modulus * i
    a = L / 2.0 if a is None else a
    b = L - a
    if a >= b:
        dmax = p * b * (L * L - b * b) ** 1.5 / (9.0 * math.sqrt(3.0) * ei * L)
        x = math.sqrt((L * L - b * b) / 3.0)
    else:
        dmax = p * a * (L * L - a * a) ** 1.5 / (9.0 * math.sqrt(3.0) * ei * L)
        x = L - math.sqrt((L * L - a * a) / 3.0)
    return {"reaction_left": p * b / L, "reaction_right": p * a / L, "m_max": p * a * b / L,
            "delta_load": p * a * a * b * b / (3.0 * ei * L), "delta_max": dmax, "x_delta_max": x,
            "slope_left": p * a * b * (L + b) / (6.0 * ei * L), "slope_right": p * a * b * (L + a) / (6.0 * ei * L)}


@calculator(
    id="beam_simply_supported_udl",
    title="Simply supported beam, uniform load over the full span",
    description="Reactions, maximum shear and moment, maximum (midspan) deflection and end slopes of a simply "
                "supported beam under a uniformly distributed load w.",
    inputs=[_w(), inp_len(), inp_e(), inp_i()],
    outputs=[Output("reaction", "N", "each support reaction w L / 2 (= maximum shear)"),
             Output("m_max", "N*m", "maximum moment at midspan w L^2 / 8"),
             Output("delta_max", "m", "midspan deflection 5 w L^4 / (384 E I)"),
             Output("slope_end", "rad", "end slope w L^3 / (24 E I)")],
    formula=["R = V_max = w L / 2", "M_max = w L^2 / 8", "delta_max = 5 w L^4 / (384 E I)", "theta = w L^3 / (24 E I)"],
    assumptions=_ASSUME,
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["simply supported", "uniform load", "UDL", "distributed load", "shelf", "floor joist", "5wL^4/384EI"],
    golden=[
        Golden({"w": "5 kN/m", "length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction": 10000.0, "m_max": 10000.0, "delta_max": 8.333333333e-3, "slope_end": 6.666666667e-3},
               rel_tol=1e-8,
               source="hand: R = 5e3*4/2 = 10 kN; M = 5e3*16/8 = 10 kN*m; delta = 5*5e3*256/(384*2e6) = 8.3333e-3 m; "
                      "theta = 5e3*64/(24*2e6) = 6.6667e-3 rad", kind="hand"),
        Golden({"w": "1 kip/ft", "length": "20 ft", "youngs_modulus": "29000 ksi", "i": "500 in^4"},
               {"m_max": "50 kip*ft", "delta_max": "0.248275862 in", "reaction": "10 kip"}, rel_tol=1e-8,
               source="hand: M = 1*20^2/8 = 50 kip*ft; delta = 5*(1000/12 lbf/in)*240^4/(384*29e6*500) = "
                      "1.3824e12/5.568e12 = 0.2482759 in", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ("slope_end",))
def beam_simply_supported_udl(w, length, youngs_modulus, i):
    L, ei = length, youngs_modulus * i
    return {"reaction": w * L / 2.0, "m_max": w * L * L / 8.0, "delta_max": 5.0 * w * L ** 4 / (384.0 * ei),
            "slope_end": w * L ** 3 / (24.0 * ei)}


@calculator(
    id="beam_simply_supported_two_loads",
    title="Simply supported beam, two equal symmetric point loads (four-point bending)",
    description="Two equal loads P placed at distance a from each support (four-point bending test, a cart on two "
                "axles, a table on two legs): reactions, constant moment between the loads, midspan and load-point "
                "deflections and end slope.",
    inputs=[Input("load", "N", "each of the two equal loads P", gt=0, aliases=("p",)), inp_len(),
            Input("a", "m", "distance from each support to the nearer load (a <= L/2)", gt=0), inp_e(), inp_i()],
    outputs=[Output("reaction", "N", "each reaction = P"),
             Output("m_max", "N*m", "moment between the loads P a"),
             Output("delta_max", "m", "midspan deflection P a (3 L^2 - 4 a^2) / (24 E I)"),
             Output("delta_load", "m", "deflection at the load points P a^2 (3 L - 4 a) / (6 E I)"),
             Output("slope_end", "rad", "end slope P a (L - a) / (2 E I)")],
    formula=["R = P, M_max = P a", "delta_mid = P a (3 L^2 - 4 a^2) / (24 E I)", "delta(a) = P a^2 (3 L - 4 a) / (6 E I)",
             "theta = P a (L - a) / (2 E I)"],
    assumptions=_ASSUME,
    citations=[C_GERE_BEAMTABLES, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["four-point bending", "4 point bend", "two point loads", "symmetric loads", "pure bending"],
    constraints=[Constraint("a <= length / 2", lambda v: v["a"] <= v["length"] / 2.0,
                            fix="a is measured from each support to its nearer load, so a <= L/2")],
    golden=[
        Golden({"load": "5 kN", "length": "3 m", "a": "1 m", "youngs_modulus": "200 GPa", "i": "1e-6 m^4"},
               {"reaction": 5000.0, "m_max": 5000.0, "delta_max": 0.0239583333, "delta_load": 0.0208333333,
                "slope_end": 0.025}, rel_tol=1e-8,
               source="hand: EI = 2e5; delta_mid = 5e3*1*(27 - 4)/(24*2e5) = 0.02395833 m; delta(a) = 5e3*1*(9 - 4)/"
                      "(6*2e5) = 0.02083333; theta = 5e3*1*2/(2*2e5) = 0.025 rad", kind="hand"),
        Golden({"load": "5 kN", "length": "3 m", "a": "1.5 m", "youngs_modulus": "200 GPa", "i": "1e-6 m^4"},
               {"delta_max": 0.028125, "m_max": 7500.0}, rel_tol=1e-9,
               source="hand: a = L/2 merges the loads into 2P = 10 kN at midspan: delta = 10e3*27/(48*2e5) = "
                      "0.028125 m, M = 10e3*3/4 = 7500 N*m (same as the formula: 5e3*1.5*(27 - 9)/(24*2e5))",
               kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ("slope_end",))
def beam_simply_supported_two_loads(load, length, a, youngs_modulus, i):
    p, L, ei = load, length, youngs_modulus * i
    return {"reaction": p, "m_max": p * a, "delta_max": p * a * (3 * L * L - 4 * a * a) / (24.0 * ei),
            "delta_load": p * a * a * (3 * L - 4 * a) / (6.0 * ei), "slope_end": p * a * (L - a) / (2.0 * ei)}


@calculator(
    id="beam_simply_supported_triangular_load",
    title="Simply supported beam, linearly increasing (triangular) load, zero to w0",
    description="Load rising linearly from zero at the left support to w0 at the right support (hydrostatic or "
                "soil pressure, a ramped load): reactions, maximum moment and its location, maximum deflection and "
                "its location, end slopes.",
    inputs=[Input("w0", "N/m", "peak load intensity at the right support", gt=0), inp_len(), inp_e(), inp_i()],
    outputs=[Output("reaction_left", "N", "reaction at the zero-load end w0 L / 6"),
             Output("reaction_right", "N", "reaction at the peak-load end w0 L / 3"),
             Output("m_max", "N*m", "maximum moment w0 L^2 / (9 sqrt 3)"),
             Output("x_m_max", "m", "location of m_max from the zero-load end, L / sqrt 3"),
             Output("delta_max", "m", "maximum deflection ~0.00652 w0 L^4 / (E I)"),
             Output("x_delta_max", "m", "location of delta_max from the zero-load end, ~0.5193 L"),
             Output("slope_left", "rad", "slope at the zero-load end 7 w0 L^3 / (360 E I)"),
             Output("slope_right", "rad", "slope at the peak end w0 L^3 / (45 E I)")],
    formula=["v(x) = w0 x (7 L^4 - 10 L^2 x^2 + 3 x^4) / (360 L E I)",
             "x_dmax / L = sqrt(1 - sqrt(8/15)) = 0.51933 (root of 15 s^4 - 30 s^2 + 7 = 0)",
             "R1 = w0 L / 6, R2 = w0 L / 3, M_max = w0 L^2 / (9 sqrt 3) at x = L / sqrt 3"],
    assumptions=_ASSUME,
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS],
    confidence="high",
    tags=_TAGS + ["triangular load", "linearly varying load", "hydrostatic load", "ramp load", "simply supported"],
    golden=[
        Golden({"w0": "6 kN/m", "length": "3 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction_left": 3000.0, "reaction_right": 6000.0, "m_max": 3464.1016151, "x_m_max": 1.7320508076,
                "delta_max": 1.5848907684e-3, "x_delta_max": 1.5579888671, "slope_left": 1.575e-3,
                "slope_right": 1.8e-3}, rel_tol=1e-8,
               source="hand: R1 = 6e3*3/6 = 3000, R2 = 6000; M = 6e3*9/(9*1.7320508) = 3464.1016 at 3/sqrt3 = "
                      "1.7320508; s^2 = 1 - sqrt(480)/30 = 0.2697034, s = 0.5193296, c = s(7 - 10 s^2 + 3 s^4)/360 = "
                      "0.00652218 -> delta = 0.00652218*6e3*81/2e6 = 1.58489e-3 m at 1.557989 m; theta1 = "
                      "7*6e3*27/(360*2e6) = 1.575e-3; theta2 = 6e3*27/(45*2e6) = 1.8e-3", kind="hand"),
        Golden({"w0": "1 N/m", "length": "1 m", "youngs_modulus": "1 Pa", "i": "1 m^4"},
               {"delta_max": 0.00652, "x_delta_max": 0.5193}, rel_tol=1e-3,
               source="Gere & Goodno 8e Table H-2 (triangular load): delta_max = 0.00652 w0 L^4/(EI) at x = 0.5193 L",
               kind="published"),
    ],
)
@_large_deflection(("delta_max",), ("slope_left", "slope_right"))
def beam_simply_supported_triangular_load(w0, length, youngs_modulus, i):
    L, ei = length, youngs_modulus * i
    s2 = 1.0 - math.sqrt(8.0 / 15.0)
    s = math.sqrt(s2)
    c = s * (7.0 - 10.0 * s2 + 3.0 * s2 * s2) / 360.0
    return {"reaction_left": w0 * L / 6.0, "reaction_right": w0 * L / 3.0, "m_max": w0 * L * L / (9.0 * math.sqrt(3.0)),
            "x_m_max": L / math.sqrt(3.0), "delta_max": c * w0 * L ** 4 / ei, "x_delta_max": s * L,
            "slope_left": 7.0 * w0 * L ** 3 / (360.0 * ei), "slope_right": w0 * L ** 3 / (45.0 * ei)}


@calculator(
    id="beam_simply_supported_end_moment",
    title="Simply supported beam with a moment applied at one end",
    description="A couple M0 applied at the right support of a simply supported beam: reactions, end slopes, "
                "maximum deflection and its location.",
    inputs=[Input("moment", "N*m", "applied end moment M0 (magnitude)", gt=0, aliases=("m0",)), inp_len(), inp_e(),
            inp_i()],
    outputs=[Output("reaction", "N", "support reactions M0 / L (a couple)"),
             Output("slope_loaded_end", "rad", "slope at the loaded end M0 L / (3 E I)"),
             Output("slope_far_end", "rad", "slope at the other end M0 L / (6 E I)"),
             Output("delta_max", "m", "maximum deflection M0 L^2 / (9 sqrt 3 E I)"),
             Output("x_delta_max", "m", "location of delta_max from the UNLOADED end, L / sqrt 3")],
    formula=["v(x) = M0 x (L^2 - x^2) / (6 L E I) (x from the unloaded end)", "theta_A = M0 L / (6 E I), "
             "theta_B = M0 L / (3 E I)", "delta_max = M0 L^2 / (9 sqrt 3 E I) at x = L / sqrt 3"],
    assumptions=_ASSUME,
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS],
    confidence="high",
    tags=_TAGS + ["end moment", "applied couple", "moment load", "simply supported"],
    golden=[
        Golden({"moment": "3 kN*m", "length": "3 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction": 1000.0, "slope_far_end": 7.5e-4, "slope_loaded_end": 1.5e-3, "delta_max": 8.660254038e-4,
                "x_delta_max": 1.7320508076}, rel_tol=1e-8,
               source="hand: R = 3000/3 = 1000 N; thetaA = 3000*3/(6*2e6) = 7.5e-4; thetaB = 1.5e-3; delta = "
                      "3000*9/(9*1.7320508*2e6) = 8.660254e-4 m at 3/sqrt3 = 1.7320508 m", kind="hand"),
        Golden({"moment": "1000 lbf*in", "length": "100 in", "youngs_modulus": "30000 ksi", "i": "1 in^4"},
               {"slope_loaded_end": 1.11111111e-3}, rel_tol=1e-8,
               source="hand: theta = 1000*100/(3*30e6*1) = 1.111111e-3 rad", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ("slope_loaded_end",))
def beam_simply_supported_end_moment(moment, length, youngs_modulus, i):
    m, L, ei = moment, length, youngs_modulus * i
    return {"reaction": m / L, "slope_loaded_end": m * L / (3.0 * ei), "slope_far_end": m * L / (6.0 * ei),
            "delta_max": m * L * L / (9.0 * math.sqrt(3.0) * ei), "x_delta_max": L / math.sqrt(3.0)}


@calculator(
    id="beam_overhang_end_load",
    title="Simply supported beam with an overhang, point load at the free end",
    description="Beam on two supports with an overhang of length a beyond one support and a load P at the tip of "
                "the overhang (shelf bracket, diving board on two supports, machine table): reactions (the far "
                "support pulls DOWN), support moment, tip deflection and slope, and the upward bulge between the "
                "supports.",
    inputs=[_p(), inp_len("length", "distance L between the two supports"),
            Input("overhang", "m", "overhang length a beyond the support", gt=0, aliases=("a",)), inp_e(), inp_i()],
    outputs=[Output("reaction_near", "N", "reaction at the support next to the overhang P (L + a) / L (upward)"),
             Output("reaction_far", "N", "reaction at the far support P a / L (acts DOWNWARD: hold-down)"),
             Output("m_max", "N*m", "maximum (hogging) moment at the near support P a"),
             Output("delta_tip", "m", "deflection at the loaded tip P a^2 (L + a) / (3 E I) (downward)"),
             Output("slope_tip", "rad", "slope at the tip P a (2 L + 3 a) / (6 E I)"),
             Output("delta_span_up", "m", "maximum UPWARD deflection between supports P a L^2 / (9 sqrt 3 E I)"),
             Output("x_span_up", "m", "location of delta_span_up from the far support, L / sqrt 3")],
    formula=["R_far = P a / L (down), R_near = P (L + a) / L", "M_max = P a",
             "delta_tip = P a^2 (L + a) / (3 E I)", "theta_tip = P a (2L + 3a) / (6 E I)",
             "span: v(x) = P a x (L^2 - x^2) / (6 E I L) upward, max P a L^2 / (9 sqrt 3 E I) at x = L / sqrt 3"],
    assumptions=_ASSUME + ["the far support can resist uplift (otherwise the beam tips over)"],
    citations=[C_GERE_BEAMTABLES, C_AISC_BEAMS],
    confidence="high",
    tags=_TAGS + ["overhang", "overhanging beam", "shelf", "bracket", "uplift", "hold down", "cantilever on supports"],
    golden=[
        Golden({"load": "2 kN", "length": "3 m", "overhang": "1 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction_near": 2666.6666667, "reaction_far": 666.6666667, "m_max": 2000.0, "delta_tip": 1.333333333e-3,
                "slope_tip": 1.5e-3, "delta_span_up": 5.773502692e-4, "x_span_up": 1.7320508076}, rel_tol=1e-8,
               source="hand: R_far = 2000*1/3 = 666.67 (down); R_near = 2000*4/3 = 2666.67; M = 2000*1; delta_tip = "
                      "2000*1*4/(3*2e6) = 1.33333e-3 m; theta = 2000*1*(6 + 3)/(6*2e6) = 1.5e-3; span bulge = M0 L^2/"
                      "(9 sqrt3 EI) with M0 = 2000: 2000*9/(9*1.7320508*2e6) = 5.773503e-4 m at 3/sqrt3", kind="hand"),
        Golden({"load": "100 lbf", "length": "40 in", "overhang": "10 in", "youngs_modulus": "1600 ksi",
                "i": "5 in^4"},
               {"delta_tip": "0.0208333333 in", "reaction_far": "25 lbf"}, rel_tol=1e-8,
               source="hand: wood shelf: delta = 100*100*50/(3*1.6e6*5) = 500000/2.4e7 = 0.0208333 in; R_far = "
                      "100*10/40 = 25 lbf", kind="hand"),
    ],
)
@_large_deflection(("delta_tip",), ("slope_tip",), extra="overhang")
def beam_overhang_end_load(load, length, overhang, youngs_modulus, i):
    p, L, a, ei = load, length, overhang, youngs_modulus * i
    return {"reaction_near": p * (L + a) / L, "reaction_far": p * a / L, "m_max": p * a,
            "delta_tip": p * a * a * (L + a) / (3.0 * ei), "slope_tip": p * a * (2 * L + 3 * a) / (6.0 * ei),
            "delta_span_up": p * a * L * L / (9.0 * math.sqrt(3.0) * ei), "x_span_up": L / math.sqrt(3.0)}


# ================================================================================================ cantilevers
@calculator(
    id="beam_cantilever_point_load",
    title="Cantilever beam, point load at the tip or at distance a from the wall",
    description="Fixed-end reaction and moment, tip deflection, deflection under the load and tip slope of a "
                "cantilever carrying a concentrated load P at distance a from the fixed end (omit a: load at "
                "the free tip).",
    inputs=[_p(), inp_len("length", "cantilever length L (fixed end to free tip)"),
            _a("distance of the load from the FIXED end (omit = at the tip)"), inp_e(), inp_i()],
    outputs=[Output("reaction", "N", "shear reaction at the wall = P"),
             Output("m_max", "N*m", "moment at the wall P a"),
             Output("delta_tip", "m", "tip deflection P a^2 (3 L - a) / (6 E I)"),
             Output("delta_load", "m", "deflection under the load P a^3 / (3 E I)"),
             Output("slope_tip", "rad", "tip slope P a^2 / (2 E I)")],
    formula=["M_wall = P a", "delta_tip = P a^2 (3 L - a) / (6 E I)", "delta(a) = P a^3 / (3 E I)",
             "theta_tip = P a^2 / (2 E I)", "tip load: delta = P L^3 / (3 E I)"],
    assumptions=_ASSUME + ["perfectly rigid fixed end"],
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["cantilever", "end load", "tip load", "overhang", "bracket", "diving board", "PL^3/3EI"],
    constraints=[Constraint("0 < a <= length", lambda v: v["a"] is None or 0 < v["a"] <= v["length"],
                            fix="a is measured from the fixed end and cannot exceed the length")],
    golden=[
        Golden({"load": "1 kN", "length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction": 1000.0, "m_max": 2000.0, "delta_tip": 1.333333333e-3, "slope_tip": 1e-3}, rel_tol=1e-8,
               source="hand: M = 1000*2 = 2000 N*m; delta = PL^3/(3EI) = 8000/6e6 = 1.33333e-3 m; theta = PL^2/(2EI) = "
                      "4000/4e6 = 1e-3 rad", kind="hand"),
        Golden({"load": "1 kN", "length": "2 m", "a": "1 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"m_max": 1000.0, "delta_tip": 4.166666667e-4, "delta_load": 1.666666667e-4, "slope_tip": 2.5e-4},
               rel_tol=1e-8,
               source="hand: M = 1000*1; delta_tip = 1000*1*(6 - 1)/(6*2e6) = 4.16667e-4; delta(a) = 1000/(3*2e6) = "
                      "1.66667e-4; theta = 1000/(2*2e6) = 2.5e-4", kind="hand"),
    ],
)
@_large_deflection(("delta_tip",), ("slope_tip",))
def beam_cantilever_point_load(load, length, a, youngs_modulus, i):
    p, L, ei = load, length, youngs_modulus * i
    a = L if a is None else a
    return {"reaction": p, "m_max": p * a, "delta_tip": p * a * a * (3 * L - a) / (6.0 * ei),
            "delta_load": p * a ** 3 / (3.0 * ei), "slope_tip": p * a * a / (2.0 * ei)}


@calculator(
    id="beam_cantilever_udl",
    title="Cantilever beam, uniform load over the full length",
    description="Wall reaction and moment, tip deflection and tip slope of a cantilever under a uniformly "
                "distributed load w (e.g. its own weight).",
    inputs=[_w(), inp_len("length", "cantilever length L"), inp_e(), inp_i()],
    outputs=[Output("reaction", "N", "wall shear w L"), Output("m_max", "N*m", "wall moment w L^2 / 2"),
             Output("delta_tip", "m", "tip deflection w L^4 / (8 E I)"),
             Output("slope_tip", "rad", "tip slope w L^3 / (6 E I)")],
    formula=["R = w L, M = w L^2 / 2", "delta = w L^4 / (8 E I)", "theta = w L^3 / (6 E I)"],
    assumptions=_ASSUME + ["perfectly rigid fixed end"],
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["cantilever", "uniform load", "UDL", "self weight", "balcony", "robot arm"],
    golden=[
        Golden({"w": "1 kN/m", "length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction": 2000.0, "m_max": 2000.0, "delta_tip": 1e-3, "slope_tip": 6.666666667e-4}, rel_tol=1e-8,
               source="hand: R = 1000*2; M = 1000*4/2 = 2000; delta = 1000*16/(8*2e6) = 1e-3 m; theta = 1000*8/(6*2e6) "
                      "= 6.66667e-4", kind="hand"),
        Golden({"w": "10 lbf/in", "length": "50 in", "youngs_modulus": "10000 ksi", "i": "2 in^4"},
               {"delta_tip": "0.390625 in"}, rel_tol=1e-9,
               source="hand: delta = 10*50^4/(8*1e7*2) = 6.25e7/1.6e8 = 0.390625 in", kind="hand"),
    ],
)
@_large_deflection(("delta_tip",), ("slope_tip",))
def beam_cantilever_udl(w, length, youngs_modulus, i):
    L, ei = length, youngs_modulus * i
    return {"reaction": w * L, "m_max": w * L * L / 2.0, "delta_tip": w * L ** 4 / (8.0 * ei),
            "slope_tip": w * L ** 3 / (6.0 * ei)}


@calculator(
    id="beam_cantilever_end_moment",
    title="Cantilever beam with a moment (couple) at the free end",
    description="Tip deflection and tip slope of a cantilever loaded by a pure couple M0 at the free end "
                "(constant bending moment along the beam).",
    inputs=[Input("moment", "N*m", "end couple M0 (magnitude)", gt=0, aliases=("m0",)),
            inp_len("length", "cantilever length L"), inp_e(), inp_i()],
    outputs=[Output("delta_tip", "m", "tip deflection M0 L^2 / (2 E I)"),
             Output("slope_tip", "rad", "tip slope M0 L / (E I)"),
             Output("radius_of_curvature", "m", "bending radius E I / M0 (constant)")],
    formula=["delta = M0 L^2 / (2 E I)", "theta = M0 L / (E I)", "rho = E I / M0"],
    assumptions=_ASSUME + ["perfectly rigid fixed end"],
    citations=[C_GERE_BEAMTABLES, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["cantilever", "end moment", "couple", "pure bending", "radius of curvature"],
    golden=[
        Golden({"moment": "1 kN*m", "length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"delta_tip": 1e-3, "slope_tip": 1e-3, "radius_of_curvature": 2000.0}, rel_tol=1e-9,
               source="hand: delta = 1000*4/(2*2e6) = 1e-3 m; theta = 1000*2/2e6 = 1e-3 rad; rho = 2e6/1000 = 2000 m",
               kind="hand"),
        Golden({"moment": "500 lbf*in", "length": "10 in", "youngs_modulus": "30000 ksi", "i": "0.1 in^4"},
               {"delta_tip": "0.0083333333 in", "slope_tip": 1.666666667e-3}, rel_tol=1e-8,
               source="hand: delta = 500*100/(2*3e7*0.1) = 8.33333e-3 in; theta = 500*10/(3e7*0.1) = 1.666667e-3 rad",
               kind="hand"),
    ],
)
@_large_deflection(("delta_tip",), ("slope_tip",))
def beam_cantilever_end_moment(moment, length, youngs_modulus, i):
    ei = youngs_modulus * i
    return {"delta_tip": moment * length ** 2 / (2.0 * ei), "slope_tip": moment * length / ei,
            "radius_of_curvature": ei / moment}


# ================================================================================================ indeterminate
@calculator(
    id="beam_fixed_fixed_point_load",
    title="Fixed-fixed (built-in both ends) beam, point load anywhere",
    description="End moments, reactions, moment under the load, deflection under the load and maximum deflection "
                "of a beam clamped at both ends carrying one concentrated load at distance a from the left end "
                "(omit a for a central load).",
    inputs=[_p(), inp_len(), _a("distance of the load from the LEFT end (omit = midspan)"), inp_e(), inp_i()],
    outputs=[Output("moment_left", "N*m", "fixed-end moment at the left end P a b^2 / L^2 (hogging)"),
             Output("moment_right", "N*m", "fixed-end moment at the right end P a^2 b / L^2 (hogging)"),
             Output("moment_load", "N*m", "sagging moment under the load 2 P a^2 b^2 / L^3"),
             Output("m_max", "N*m", "largest moment magnitude"),
             Output("reaction_left", "N", "left reaction P b^2 (3 a + b) / L^3"),
             Output("reaction_right", "N", "right reaction P a^2 (a + 3 b) / L^3"),
             Output("delta_load", "m", "deflection under the load P a^3 b^3 / (3 E I L^3)"),
             Output("delta_max", "m", "maximum deflection"),
             Output("x_delta_max", "m", "location of delta_max from the left end")],
    formula=["M_A = P a b^2 / L^2, M_B = P a^2 b / L^2, M_load = 2 P a^2 b^2 / L^3",
             "R_A = P b^2 (3a + b) / L^3, R_B = P a^2 (a + 3b) / L^3", "delta(a) = P a^3 b^3 / (3 E I L^3)",
             ("a >= b: delta_max = 2 P a^3 b^2 / (3 E I (3a + b)^2) at x = 2 a L / (3a + b)", C_AISC_BEAMS),
             "central load: M = P L / 8 at ends and centre, delta = P L^3 / (192 E I)"],
    assumptions=_ASSUME + ["both ends perfectly clamped (no rotation, no translation); real joints are partly "
                           "flexible: deflection lies between this and the simply supported value"],
    citations=[C_GERE_INDET, C_ROARK_BEAMS],
    confidence="high",
    tags=_TAGS + ["fixed-fixed", "built-in", "clamped", "encastre", "fixed ends", "point load", "indeterminate"],
    constraints=[_a_inside()],
    golden=[
        Golden({"load": "10 kN", "length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"moment_left": 5000.0, "moment_load": 5000.0, "reaction_left": 5000.0, "delta_max": 1.666666667e-3,
                "x_delta_max": 2.0}, rel_tol=1e-8,
               source="hand: central load: M = PL/8 = 5000 N*m at ends and centre; R = P/2; delta = PL^3/(192EI) = "
                      "640000/3.84e8 = 1.66667e-3 m", kind="hand"),
        Golden({"load": "9 kN", "length": "3 m", "a": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"moment_left": 2000.0, "moment_right": 4000.0, "moment_load": 2666.6666667, "m_max": 4000.0,
                "reaction_left": 2333.3333333, "reaction_right": 6666.6666667, "delta_load": 4.444444444e-4,
                "delta_max": 4.897959184e-4, "x_delta_max": 1.7142857143}, rel_tol=1e-8,
               source="hand: a = 2, b = 1: MA = 9e3*2*1/9 = 2000; MB = 9e3*4*1/9 = 4000; M_load = 2*9e3*4*1/27 = "
                      "2666.67; RA = 9e3*1*7/27 = 2333.33; RB = 9e3*4*5/27 = 6666.67; delta(a) = 9e3*8*1/(3*2e6*27) = "
                      "4.44444e-4; delta_max = 2*9e3*8*1/(3*2e6*49) = 4.897959e-4 at x = 2*2*3/7 = 1.714286 m "
                      "(also verified by superposition of a simple beam and two end moments)", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ())
def beam_fixed_fixed_point_load(load, length, a, youngs_modulus, i):
    p, L, ei = load, length, youngs_modulus * i
    a = L / 2.0 if a is None else a
    b = L - a
    ma, mb = p * a * b * b / L ** 2, p * a * a * b / L ** 2
    ml = 2.0 * p * a * a * b * b / L ** 3
    if a >= b:
        dmax, x = 2.0 * p * a ** 3 * b * b / (3.0 * ei * (3 * a + b) ** 2), 2.0 * a * L / (3 * a + b)
    else:
        dmax, x = 2.0 * p * b ** 3 * a * a / (3.0 * ei * (3 * b + a) ** 2), L - 2.0 * b * L / (3 * b + a)
    return {"moment_left": ma, "moment_right": mb, "moment_load": ml, "m_max": max(ma, mb, ml),
            "reaction_left": p * b * b * (3 * a + b) / L ** 3, "reaction_right": p * a * a * (a + 3 * b) / L ** 3,
            "delta_load": p * a ** 3 * b ** 3 / (3.0 * ei * L ** 3), "delta_max": dmax, "x_delta_max": x}


@calculator(
    id="beam_fixed_fixed_udl",
    title="Fixed-fixed (built-in both ends) beam, uniform load",
    description="End moments, midspan moment, reactions and midspan deflection of a beam clamped at both ends "
                "under a uniformly distributed load.",
    inputs=[_w(), inp_len(), inp_e(), inp_i()],
    outputs=[Output("reaction", "N", "each end reaction w L / 2"),
             Output("moment_end", "N*m", "fixed-end (hogging) moment w L^2 / 12 = maximum moment"),
             Output("moment_center", "N*m", "midspan (sagging) moment w L^2 / 24"),
             Output("delta_max", "m", "midspan deflection w L^4 / (384 E I)")],
    formula=["R = w L / 2", "M_end = w L^2 / 12, M_mid = w L^2 / 24", "delta = w L^4 / (384 E I)"],
    assumptions=_ASSUME + ["both ends perfectly clamped"],
    citations=[C_GERE_INDET, C_ROARK_BEAMS, C_SHIG_BEAMTABLE],
    confidence="high",
    tags=_TAGS + ["fixed-fixed", "built-in", "clamped", "uniform load", "UDL", "wL^2/12", "indeterminate"],
    golden=[
        Golden({"w": "12 kN/m", "length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction": 12000.0, "moment_end": 4000.0, "moment_center": 2000.0, "delta_max": 2.5e-4}, rel_tol=1e-9,
               source="hand: R = 12e3*2/2; M_end = 12e3*4/12 = 4000; M_mid = 2000; delta = 12e3*16/(384*2e6) = 2.5e-4 m",
               kind="hand"),
        Golden({"w": "1 kip/ft", "length": "20 ft", "youngs_modulus": "29000 ksi", "i": "500 in^4"},
               {"moment_end": "33.3333333 kip*ft", "delta_max": "0.0496551724 in"}, rel_tol=1e-8,
               source="hand: M = 1*400/12 = 33.3333 kip*ft; delta = (1000/12)*240^4/(384*29e6*500) = 0.04965517 in "
                      "(1/5 of the simply supported value 0.2482759 in)", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ())
def beam_fixed_fixed_udl(w, length, youngs_modulus, i):
    L, ei = length, youngs_modulus * i
    return {"reaction": w * L / 2.0, "moment_end": w * L * L / 12.0, "moment_center": w * L * L / 24.0,
            "delta_max": w * L ** 4 / (384.0 * ei)}


@calculator(
    id="beam_propped_cantilever_udl",
    title="Propped cantilever (fixed one end, pinned other), uniform load",
    description="Reactions, fixed-end moment, maximum positive moment and maximum deflection (with locations) of a "
                "beam fixed at one end and simply supported at the other under a uniform load.",
    inputs=[_w(), inp_len(), inp_e(), inp_i()],
    outputs=[Output("reaction_fixed", "N", "reaction at the fixed end 5 w L / 8"),
             Output("reaction_pinned", "N", "reaction at the pinned end 3 w L / 8"),
             Output("moment_fixed", "N*m", "fixed-end moment w L^2 / 8 (= maximum)"),
             Output("moment_positive", "N*m", "maximum sagging moment 9 w L^2 / 128"),
             Output("x_moment_positive", "m", "location of the sagging maximum from the pinned end, 3 L / 8"),
             Output("delta_max", "m", "maximum deflection w L^4 / (184.6 E I)"),
             Output("x_delta_max", "m", "location of delta_max from the pinned end, 0.4215 L"),
             Output("slope_pinned", "rad", "slope at the pinned end w L^3 / (48 E I)")],
    formula=["R_fixed = 5 w L / 8, R_pin = 3 w L / 8, M_fixed = w L^2 / 8, M+ = 9 w L^2 / 128 at 3L/8",
             "v(x) = w x (L^3 - 3 L x^2 + 2 x^3) / (48 E I) (x from the pinned end)",
             "x_dmax = L (1 + sqrt 33) / 16 = 0.42154 L, delta_max = 0.0054161 w L^4 / (E I)"],
    assumptions=_ASSUME + ["perfect clamp at one end, frictionless pin/roller at the other"],
    citations=[C_GERE_INDET, C_ROARK_BEAMS, C_AISC_BEAMS],
    confidence="high",
    tags=_TAGS + ["propped cantilever", "fixed-pinned", "fixed-simply supported", "uniform load", "indeterminate",
                  "continuous beam half"],
    golden=[
        Golden({"w": "8 kN/m", "length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction_fixed": 20000.0, "reaction_pinned": 12000.0, "moment_fixed": 16000.0,
                "moment_positive": 9000.0, "x_moment_positive": 1.5, "delta_max": 5.546108524e-3,
                "x_delta_max": 1.686140662, "slope_pinned": 5.333333333e-3}, rel_tol=1e-8,
               source="hand: R = 5*8e3*4/8 = 20 kN, 3*8e3*4/8 = 12 kN; M = 8e3*16/8 = 16 kN*m; M+ = 9*8e3*16/128 = 9 "
                      "kN*m at 1.5 m; s = (1 + sqrt33)/16 = 0.4215352, c = s(1 - 3s^2 + 2s^3)/48 = 0.00541612 -> "
                      "delta = 0.00541612*8e3*256/2e6 = 5.546109e-3 m at 1.686141 m; theta = 8e3*64/(48*2e6) = "
                      "5.33333e-3", kind="hand"),
        Golden({"w": "1 N/m", "length": "1 m", "youngs_modulus": "1 Pa", "i": "1 m^4"},
               {"delta_max": 0.0054054, "x_delta_max": 0.4215}, rel_tol=3e-3,
               source="AISC Manual 15e Table 3-23 / Gere 8e Ch. 10, fixed-pinned beam with uniform load: delta_max = "
                      "w L^4/(185 E I) at x = 0.4215 L from the pinned end (rounded coefficient 185 vs exact 184.6)",
               kind="published"),
    ],
)
@_large_deflection(("delta_max",), ("slope_pinned",))
def beam_propped_cantilever_udl(w, length, youngs_modulus, i):
    L, ei = length, youngs_modulus * i
    s = (1.0 + math.sqrt(33.0)) / 16.0
    c = s * (1.0 - 3.0 * s * s + 2.0 * s ** 3) / 48.0
    return {"reaction_fixed": 5.0 * w * L / 8.0, "reaction_pinned": 3.0 * w * L / 8.0, "moment_fixed": w * L * L / 8.0,
            "moment_positive": 9.0 * w * L * L / 128.0, "x_moment_positive": 3.0 * L / 8.0,
            "delta_max": c * w * L ** 4 / ei, "x_delta_max": s * L, "slope_pinned": w * L ** 3 / (48.0 * ei)}


@calculator(
    id="beam_propped_cantilever_point_load",
    title="Propped cantilever (fixed one end, pinned other), point load anywhere",
    description="Reactions, fixed-end moment, moment under the load, deflection under the load and maximum "
                "deflection of a beam fixed at one end and pinned at the other, carrying a concentrated load at "
                "distance a from the PINNED end (omit a for a central load).",
    inputs=[_p(), inp_len(), _a("distance of the load from the PINNED end (omit = midspan)"), inp_e(), inp_i()],
    outputs=[Output("reaction_pinned", "N", "reaction at the pinned end P b^2 (a + 2L) / (2 L^3)"),
             Output("reaction_fixed", "N", "reaction at the fixed end P a (3 L^2 - a^2) / (2 L^3)"),
             Output("moment_fixed", "N*m", "fixed-end (hogging) moment P a b (a + L) / (2 L^2)"),
             Output("moment_load", "N*m", "sagging moment under the load R_pin a"),
             Output("delta_load", "m", "deflection under the load P a^2 b^3 (3L + a) / (12 E I L^3)"),
             Output("delta_max", "m", "maximum deflection"),
             Output("x_delta_max", "m", "location of delta_max from the pinned end")],
    formula=["b = L - a", "R_pin = P b^2 (a + 2L) / (2 L^3), R_fix = P a (3L^2 - a^2) / (2 L^3), "
             "M_fix = P a b (a + L) / (2 L^2)",
             "a < 0.414 L: delta_max = P a (L^2 - a^2)^3 / (3 E I (3 L^2 - a^2)^2) at x = L (L^2 + a^2) / (3 L^2 - a^2)",
             "a >= 0.414 L: delta_max = P a b^2 sqrt(a / (2L + a)) / (6 E I) at x = L sqrt(a / (2L + a))",
             "central load: R_pin = 5P/16, M_fix = 3PL/16, delta_max = P L^3 / (48 sqrt5 E I) at x = L / sqrt5"],
    assumptions=_ASSUME + ["perfect clamp at one end, frictionless pin/roller at the other"],
    citations=[C_AISC_BEAMS, C_GERE_INDET, C_ROARK_BEAMS],
    confidence="high",
    tags=_TAGS + ["propped cantilever", "fixed-pinned", "point load", "indeterminate", "fixed-simply supported"],
    constraints=[_a_inside()],
    golden=[
        Golden({"load": "16 kN", "length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction_pinned": 5000.0, "reaction_fixed": 11000.0, "moment_fixed": 12000.0, "moment_load": 10000.0,
                "delta_load": 4.666666667e-3, "delta_max": 4.770278352e-3, "x_delta_max": 1.788854382}, rel_tol=1e-8,
               source="hand: central load: R_pin = 5*16e3/16 = 5 kN, R_fix = 11 kN; M_fix = 3*16e3*4/16 = 12 kN*m; "
                      "M_load = 5*16e3*4/32 = 10 kN*m; delta(L/2) = 7*16e3*64/(768*2e6) = 4.66667e-3; delta_max = "
                      "16e3*64/(48*sqrt5*2e6) = 4.770278e-3 m at 4/sqrt5 = 1.788854 m", kind="hand"),
        Golden({"load": "16 kN", "length": "4 m", "a": "1 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4"},
               {"reaction_pinned": 10125.0, "reaction_fixed": 5875.0, "moment_fixed": 7500.0, "moment_load": 10125.0,
                "delta_load": 3.65625e-3, "delta_max": 4.074241738e-3, "x_delta_max": 1.446808511}, rel_tol=1e-8,
               source="hand: a = 1, b = 3: R_pin = 16e3*9*9/128 = 10125; R_fix = 16e3*47/128 = 5875; M_fix = "
                      "16e3*3*5/32 = 7500; delta(a) = 16e3*27*13/(12*2e6*64) = 3.65625e-3; a < 0.414L: x = 4*17/47 = "
                      "1.446809, delta_max = 16e3*15^3/(3*2e6*47^2) = 4.074242e-3 m (also verified by superposition "
                      "of a simple beam and the fixed-end moment)", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ())
def beam_propped_cantilever_point_load(load, length, a, youngs_modulus, i):
    p, L, ei = load, length, youngs_modulus * i
    a = L / 2.0 if a is None else a
    b = L - a
    r1 = p * b * b * (a + 2 * L) / (2.0 * L ** 3)
    if a < (math.sqrt(2.0) - 1.0) * L:
        x = L * (L * L + a * a) / (3 * L * L - a * a)
        dmax = p * a * (L * L - a * a) ** 3 / (3.0 * ei * (3 * L * L - a * a) ** 2)
    else:
        x = L * math.sqrt(a / (2 * L + a))
        dmax = p * a * b * b * math.sqrt(a / (2 * L + a)) / (6.0 * ei)
    return {"reaction_pinned": r1, "reaction_fixed": p * a * (3 * L * L - a * a) / (2.0 * L ** 3),
            "moment_fixed": p * a * b * (a + L) / (2.0 * L * L), "moment_load": r1 * a,
            "delta_load": p * a * a * b ** 3 * (3 * L + a) / (12.0 * ei * L ** 3), "delta_max": dmax, "x_delta_max": x}


# ================================================================================================ multi-load solvers
_LOADS = Input("point_loads", "N", "list of concentrated loads (downward +, upward -), e.g. ['10 kN', '5 kN']",
               many=True, max_items=100, optional=True)


def _positions(what: str) -> Input:
    return Input("load_positions", "m", what, min=0, many=True, max_items=100, optional=True)


_UDL = Input("udl", "N/m", "uniform load over the full length (downward +), e.g. '2 kN/m'; omit for none",
             optional=True)


def _loads_constraint():
    return Constraint("point_loads and load_positions given together with equal lengths, or a udl",
                      lambda v: ((v["point_loads"] is None) == (v["load_positions"] is None))
                      and (v["point_loads"] is None or len(v["point_loads"]) == len(v["load_positions"]))
                      and (v["point_loads"] is not None or v["udl"] is not None),
                      fix="give one position per point load (same list length), and/or a udl")


@calculator(
    id="beam_simply_supported_multi_load",
    title="Simply supported beam with several point loads + uniform load (superposition solver)",
    description="General simply supported beam: any number of concentrated loads at any positions plus an optional "
                "full-span uniform load. Computes reactions, maximum shear, maximum moment and its location, end "
                "slopes, and the maximum deflection and its location by exact superposition of the single-load "
                "elastic curves.",
    inputs=[inp_len(), inp_e(), inp_i(), _LOADS,
            _positions("position of each point load from the LEFT support, e.g. ['1 m', '2.5 m']"), _UDL],
    outputs=[Output("reaction_left", "N", "left support reaction"), Output("reaction_right", "N", "right reaction"),
             Output("v_max", "N", "largest shear force magnitude"),
             Output("m_max", "N*m", "bending moment of largest magnitude (sagging +)"),
             Output("x_m_max", "m", "location of m_max from the left support"),
             Output("delta_max", "m", "deflection of largest magnitude (downward +)"),
             Output("x_delta_max", "m", "location of delta_max from the left support"),
             Output("slope_left", "rad", "slope at the left support (clockwise for downward loads)"),
             Output("slope_right", "rad", "slope at the right support")],
    formula=["R1 = sum P_i (L - a_i) / L + w L / 2, R2 = sum P_i + w L - R1",
             "V(x) = R1 - sum P_i <x - a_i>^0 - w x; V_max = max |V| at both ends of every segment between "
             "supports and load points (V is linear inside a segment)",
             "M(x) = R1 x - sum P_i <x - a_i> - w x^2 / 2 (max at load points or where V = 0)",
             "v(x) = sum_i v_i(x) + w x (L^3 - 2 L x^2 + x^3) / (24 E I), v_i: x <= a: P b x (L^2 - b^2 - x^2) / "
             "(6 L E I), x > a: P a (L - x)(L^2 - a^2 - (L - x)^2) / (6 L E I)",
             "theta1 = sum P a b (L + b) / (6 L E I) + w L^3 / (24 E I), theta2 = sum P a b (L + a) / (6 L E I) + "
             "w L^3 / (24 E I)", "delta_max: dense scan of v(x) + golden-section refinement"],
    assumptions=_ASSUME + ["linear superposition of load cases"],
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS],
    confidence="high",
    tags=_TAGS + ["simply supported", "multiple loads", "several point loads", "superposition", "beam solver",
                  "combined loads", "general beam", "shear and moment"],
    constraints=[_loads_constraint(),
                 Constraint("load_positions within the span",
                            lambda v: v["load_positions"] is None or all(x <= v["length"] for x in v["load_positions"]),
                            fix="every position must be between 0 and the span L")],
    golden=[
        Golden({"length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "point_loads": ["10 kN"],
                "load_positions": ["2 m"]},
               {"reaction_left": 5000.0, "m_max": 10000.0, "x_m_max": 2.0, "delta_max": 6.666666667e-3,
                "x_delta_max": 2.0, "slope_left": 5e-3}, rel_tol=1e-7,
               source="hand: single central load = closed form PL^3/(48EI) = 10e3*64/(48*2e6) = 6.66667e-3 m, "
                      "M = PL/4 = 10 kN*m, theta = PL^2/(16EI) = 5e-3", kind="hand"),
        Golden({"length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "point_loads": ["10 kN"],
                "load_positions": ["2 m"], "udl": "5 kN/m"},
               {"reaction_left": 15000.0, "reaction_right": 15000.0, "v_max": 15000.0, "m_max": 20000.0,
                "delta_max": 0.015, "x_delta_max": 2.0}, rel_tol=1e-7,
               source="hand: superposition of PL^3/(48EI) = 6.66667e-3 and 5wL^4/(384EI) = 8.33333e-3 -> 0.015 m; "
                      "M = 10 + 10 = 20 kN*m; R = 5 + 10 = 15 kN", kind="hand"),
        Golden({"length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "point_loads": ["10 kN", "5 kN"],
                "load_positions": ["1 m", "3 m"]},
               {"reaction_left": 8750.0, "reaction_right": 6250.0, "m_max": 8750.0, "x_m_max": 1.0, "v_max": 8750.0},
               rel_tol=1e-9,
               source="hand: R1 = (10*3 + 5*1)/4 = 8.75 kN, R2 = 6.25 kN; M(1) = 8.75 kN*m, M(3) = 8.75*3 - 10*2 = "
                      "6.25 kN*m", kind="hand"),
        Golden({"length": "3 m", "youngs_modulus": "200 GPa", "i": "1e-6 m^4", "point_loads": ["5 kN", "5 kN"],
                "load_positions": ["1 m", "2 m"]},
               {"delta_max": 0.0239583333, "x_delta_max": 1.5, "m_max": 5000.0}, rel_tol=1e-7,
               source="hand: four-point bending formula P a (3L^2 - 4a^2)/(24EI) = 5e3*1*23/(24*2e5) = 0.02395833 m",
               kind="hand"),
        Golden({"length": "4 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "udl": "10 kN/m",
                "point_loads": ["-30 kN"], "load_positions": ["3.5 m"]},
               {"reaction_left": 16250.0, "reaction_right": -6250.0, "v_max": 18750.0, "m_max": 13203.125,
                "x_m_max": 1.625}, rel_tol=1e-9,
               source="hand (upward point load): R1 = (-30*0.5)/4 + 10*4/2 = 16.25 kN, R2 = -30 + 40 - 16.25 = "
                      "-6.25 kN; V(3.5-) = 16.25 - 10*3.5 = -18.75 kN (largest |V|; V(3.5+) = 11.25, V(4-) = 6.25); "
                      "V = 0 at x = 1.625 m: M = 16.25*1.625 - 5*1.625^2 = 13.203125 kN*m", kind="hand"),
        Golden({"length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "udl": "-4 kN/m",
                "point_loads": ["10 kN"], "load_positions": ["0.5 m"]},
               {"reaction_left": 3500.0, "reaction_right": -1500.0, "v_max": 5500.0, "m_max": 2250.0,
                "x_m_max": 0.5}, rel_tol=1e-9,
               source="hand (upward udl): R1 = 10*1.5/2 - 4*2/2 = 3.5 kN, R2 = 10 - 8 - 3.5 = -1.5 kN; V(0.5-) = "
                      "3.5 + 4*0.5 = 5.5 kN (largest |V|; V(0.5+) = -4.5, V(2-) = 1.5); M(0.5) = 3.5*0.5 + 2*0.25 = "
                      "2.25 kN*m (the V = 0 point x = 1.625 m gives only -0.28125 kN*m)", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ("slope_left", "slope_right"))
def beam_simply_supported_multi_load(length, youngs_modulus, i, point_loads, load_positions, udl):
    L, ei = length, youngs_modulus * i
    ps = list(point_loads or [])
    xs = list(load_positions or [])
    w = udl or 0.0
    r1 = sum(p * (L - a) for p, a in zip(ps, xs)) / L + w * L / 2.0
    r2 = sum(ps) + w * L - r1

    def shear_right(x):  # V just to the right of x
        return r1 - sum(p for p, a in zip(ps, xs) if a <= x) - w * x

    def moment(x):
        return r1 * x - sum(p * (x - a) for p, a in zip(ps, xs) if x > a) - w * x * x / 2.0

    def defl(x):
        v = w * x * (L ** 3 - 2 * L * x * x + x ** 3) / (24.0 * ei)
        for p, a in zip(ps, xs):
            b = L - a
            if x <= a:
                v += p * b * x * (L * L - b * b - x * x) / (6.0 * L * ei)
            else:
                v += p * a * (L - x) * (L * L - a * a - (L - x) ** 2) / (6.0 * L * ei)
        return v

    breaks = sorted(set([0.0, L] + [a for a in xs]))
    cands = list(breaks)
    vs = [abs(r1), abs(r2)]
    for k, x0 in enumerate(breaks[:-1]):
        v0 = shear_right(x0)
        vs.append(abs(v0))
        # V is linear inside a segment, so |V| peaks at one of its ends: also take the shear just LEFT of the next
        # break (the governing end for an upward udl, w < 0, or when the next point load is upward)
        vs.append(abs(v0 - w * (breaks[k + 1] - x0)))
        if w != 0.0:
            xz = x0 + v0 / w
            if x0 < xz < breaks[k + 1]:
                cands.append(xz)
    xm = max(cands, key=lambda x: abs(moment(x)))
    xd, _ = global_max(lambda x: abs(defl(x)), 0.0, L, n=4000, extra=tuple(xs) + (L / 2.0,))
    th1 = sum(p * a * (L - a) * (2 * L - a) for p, a in zip(ps, xs)) / (6.0 * L * ei) + w * L ** 3 / (24.0 * ei)
    th2 = sum(p * a * (L - a) * (L + a) for p, a in zip(ps, xs)) / (6.0 * L * ei) + w * L ** 3 / (24.0 * ei)
    return {"reaction_left": r1, "reaction_right": r2, "v_max": max(vs), "m_max": moment(xm), "x_m_max": xm,
            "delta_max": defl(xd), "x_delta_max": xd, "slope_left": th1, "slope_right": th2}


@calculator(
    id="beam_cantilever_multi_load",
    title="Cantilever with several point loads + uniform load (superposition solver)",
    description="General cantilever: any number of concentrated loads at any distances from the fixed end plus an "
                "optional full-length uniform load. Computes the wall reaction and moment, tip deflection and "
                "slope, and the maximum deflection and its location.",
    inputs=[inp_len("length", "cantilever length L"), inp_e(), inp_i(), _LOADS,
            _positions("distance of each point load from the FIXED end"), _UDL],
    outputs=[Output("reaction", "N", "wall shear reaction sum P + w L"),
             Output("moment_wall", "N*m", "wall moment sum P a + w L^2 / 2"),
             Output("delta_tip", "m", "tip deflection (downward +)"),
             Output("slope_tip", "rad", "tip slope"),
             Output("delta_max", "m", "deflection of largest magnitude (= tip for loads of one sign)"),
             Output("x_delta_max", "m", "location of delta_max from the fixed end")],
    formula=["v_i(x) = P x^2 (3a - x) / (6 E I) for x <= a, P a^2 (3x - a) / (6 E I) for x > a",
             "v_w(x) = w x^2 (6 L^2 - 4 L x + x^2) / (24 E I)", "theta_tip = sum P a^2 / (2 E I) + w L^3 / (6 E I)",
             "R = sum P + w L, M_wall = sum P a + w L^2 / 2"],
    assumptions=_ASSUME + ["perfectly rigid fixed end", "linear superposition of load cases"],
    citations=[C_GERE_BEAMTABLES, C_ROARK_BEAMS],
    confidence="high",
    tags=_TAGS + ["cantilever", "multiple loads", "several point loads", "superposition", "beam solver",
                  "robot arm", "bracket"],
    constraints=[_loads_constraint(),
                 Constraint("load_positions within the length",
                            lambda v: v["load_positions"] is None or all(x <= v["length"] for x in v["load_positions"]),
                            fix="every position must be between 0 (wall) and L (tip)")],
    golden=[
        Golden({"length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "point_loads": ["1 kN"],
                "load_positions": ["2 m"]},
               {"reaction": 1000.0, "moment_wall": 2000.0, "delta_tip": 1.333333333e-3, "slope_tip": 1e-3,
                "delta_max": 1.333333333e-3, "x_delta_max": 2.0}, rel_tol=1e-8,
               source="hand: tip load: PL^3/(3EI) = 8000/6e6 = 1.33333e-3 m; PL^2/(2EI) = 1e-3 rad", kind="hand"),
        Golden({"length": "2 m", "youngs_modulus": "200 GPa", "i": "1e-5 m^4", "point_loads": ["1 kN", "1 kN"],
                "load_positions": ["1 m", "2 m"], "udl": "1 kN/m"},
               {"reaction": 4000.0, "moment_wall": 5000.0, "delta_tip": 2.75e-3, "slope_tip": 1.916666667e-3},
               rel_tol=1e-8,
               source="hand: tip = 4.16667e-4 (1 kN at 1 m) + 1.33333e-3 (1 kN at tip) + 1e-3 (UDL wL^4/8EI) = "
                      "2.75e-3 m; slope = 2.5e-4 + 1e-3 + 6.66667e-4 = 1.916667e-3; R = 1 + 1 + 2 = 4 kN; M = 1 + 2 + 2 = "
                      "5 kN*m", kind="hand"),
    ],
)
@_large_deflection(("delta_max",), ("slope_tip",))
def beam_cantilever_multi_load(length, youngs_modulus, i, point_loads, load_positions, udl):
    L, ei = length, youngs_modulus * i
    ps = list(point_loads or [])
    xs = list(load_positions or [])
    w = udl or 0.0

    def defl(x):
        v = w * x * x * (6 * L * L - 4 * L * x + x * x) / (24.0 * ei)
        for p, a in zip(ps, xs):
            v += p * x * x * (3 * a - x) / (6.0 * ei) if x <= a else p * a * a * (3 * x - a) / (6.0 * ei)
        return v

    xd, _ = global_max(lambda x: abs(defl(x)), 0.0, L, n=4000, extra=tuple(xs) + (L,))
    return {"reaction": sum(ps) + w * L, "moment_wall": sum(p * a for p, a in zip(ps, xs)) + w * L * L / 2.0,
            "delta_tip": defl(L), "slope_tip": sum(p * a * a for p, a in zip(ps, xs)) / (2.0 * ei) + w * L ** 3 / (6.0 * ei),
            "delta_max": defl(xd), "x_delta_max": xd}


# ================================================================================================ stresses
@calculator(
    id="bending_stress",
    title="Bending (flexure) stress sigma = M c / I = M / S",
    description="Maximum bending stress at the extreme fibre from the bending moment and either the section modulus "
                "S, or the second moment I and the extreme-fibre distance c.",
    inputs=[Input("moment", "N*m", "bending moment magnitude M", min=0, aliases=("m",)),
            Input("section_modulus", "m^3", "elastic section modulus S (or give i and c)", gt=0, optional=True,
                  aliases=("s",)),
            Input("i", "m^4", "second moment of area I about the neutral axis", gt=0, optional=True),
            Input("c", "m", "distance from the neutral axis to the extreme fibre", gt=0, optional=True)],
    outputs=[Output("stress", "Pa", "maximum bending stress M / S"),
             Output("section_modulus_used", "m^3", "S used (= I / c if I and c were given)")],
    formula=["sigma = M c / I = M / S"],
    assumptions=["linear elastic, pure bending about a principal axis", "plane sections remain plane",
                 "beam not too deep or curved (see curved_beam_stress for r/h < ~5)"],
    citations=[C_GERE_FLEXURE],
    confidence="high",
    tags=["bending stress", "flexure formula", "Mc/I", "M/S", "beam stress", "section modulus", "fiber stress"],
    constraints=[Constraint("either section_modulus, or both i and c",
                            lambda v: (v["section_modulus"] is not None) != (v["i"] is not None and v["c"] is not None)
                            and (v["section_modulus"] is not None or (v["i"] is not None and v["c"] is not None)),
                            fix="give section_modulus alone, or i together with c")],
    golden=[
        Golden({"moment": "10 kN*m", "section_modulus": "666666.667 mm^3"}, {"stress": "15 MPa"}, rel_tol=1e-8,
               source="hand: 100x200 rectangle S = 100*200^2/6 = 666666.7 mm^3; sigma = 10e6 N*mm/666666.7 = 15 MPa",
               kind="hand"),
        Golden({"moment": "10000 lbf*in", "i": "1 in^4", "c": "1 in"}, {"stress": "10000 psi"}, rel_tol=1e-9,
               source="hand: sigma = 10000*1/1 = 10000 psi", kind="hand"),
    ],
)
def bending_stress(moment, section_modulus, i, c):
    s = section_modulus if section_modulus is not None else i / c
    return {"stress": moment / s, "section_modulus_used": s}


@calculator(
    id="required_section_modulus",
    title="Required section modulus for a bending moment and allowable stress (+ round bar size)",
    description="Minimum elastic section modulus S = M / sigma_allow, and the equivalent solid round bar diameter "
                "and square bar side that provide it.",
    inputs=[Input("moment", "N*m", "design bending moment M", gt=0, aliases=("m",)),
            Input("allowable_stress", "Pa", "allowable bending stress (strength / factor of safety)", gt=0,
                  aliases=("sigma_allow",))],
    outputs=[Output("section_modulus", "m^3", "required elastic section modulus M / sigma_allow"),
             Output("round_bar_diameter", "m", "solid round bar diameter giving S: (32 S / pi)^(1/3)"),
             Output("square_bar_side", "m", "solid square bar side giving S: (6 S)^(1/3)")],
    formula=["S_req = M / sigma_allow", "round: S = pi d^3 / 32", "square: S = s^3 / 6"],
    assumptions=["elastic design (first yield at the extreme fibre)", "bending about a principal axis"],
    citations=[C_GERE_FLEXURE],
    confidence="high",
    tags=["section modulus", "beam sizing", "required section", "design", "allowable stress", "bar diameter",
          "select beam"],
    golden=[
        Golden({"moment": "50 kip*ft", "allowable_stress": "24 ksi"},
               {"section_modulus": "25 in^3", "round_bar_diameter": "6.3384058 in"}, rel_tol=1e-7,
               source="hand: S = 50*12/24 = 25 in^3; d = (32*25/pi)^(1/3) = 254.6479^(1/3) = 6.338406 in", kind="hand"),
        Golden({"moment": "1 kN*m", "allowable_stress": "100 MPa"},
               {"section_modulus": 1e-5, "round_bar_diameter": 0.046701773, "square_bar_side": 0.039148676},
               rel_tol=1e-7,
               source="hand: S = 1000/100e6 = 1e-5 m^3; d = (32e-5/pi)^(1/3) = 0.0467018 m; s = (6e-5)^(1/3) = "
                      "0.0391487 m", kind="hand"),
    ],
)
def required_section_modulus(moment, allowable_stress):
    s = moment / allowable_stress
    return {"section_modulus": s, "round_bar_diameter": (32.0 * s / math.pi) ** (1.0 / 3.0),
            "square_bar_side": (6.0 * s) ** (1.0 / 3.0)}


@calculator(
    id="transverse_shear_stress",
    title="Transverse (beam) shear stress tau = V Q / (I b)",
    description="Shear stress in a beam at a given level from the shear force V, the first moment Q of the area "
                "beyond that level about the neutral axis, the second moment I and the width b at that level.",
    inputs=[Input("shear_force", "N", "transverse shear force V", min=0, aliases=("v",)),
            Input("q_first_moment", "m^3", "first moment Q of the area above (or below) the level, about the neutral "
                                           "axis", min=0, aliases=("q",)),
            inp_i(), Input("width", "m", "section width b at the level considered", gt=0, aliases=("b", "t"))],
    outputs=[Output("shear_stress", "Pa", "shear stress V Q / (I b)"),
             Output("shear_flow", "N/m", "shear flow q = V Q / I")],
    formula=["tau = V Q / (I b)", "q = V Q / I"],
    assumptions=["linear elastic", "shear stress uniform across the width b (accurate for narrow sections)",
                 "prismatic beam"],
    citations=[C_GERE_SHEARBEAM],
    confidence="high",
    tags=["shear stress", "beam shear", "VQ/Ib", "transverse shear", "web shear", "first moment of area",
          "neutral axis shear"],
    golden=[
        Golden({"shear_force": "10 kN", "q_first_moment": "500000 mm^3", "i": "66666666.67 mm^4", "width": "100 mm"},
               {"shear_stress": "0.75 MPa", "shear_flow": "75 N/mm"}, rel_tol=1e-8,
               source="hand: 100x200 rectangle at the neutral axis: Q = 100*100*50 = 5e5 mm^3; tau = 10000*5e5/"
                      "(6.6667e7*100) = 0.75 MPa = 1.5 V/A (1.5*10000/20000 = 0.75)", kind="hand"),
        Golden({"shear_force": "1000 lbf", "q_first_moment": "20 in^3", "i": "200 in^4", "width": "0.5 in"},
               {"shear_stress": "200 psi", "shear_flow": "100 lbf/in"}, rel_tol=1e-9,
               source="hand: tau = 1000*20/(200*0.5) = 200 psi; q = 1000*20/200 = 100 lbf/in", kind="hand"),
    ],
)
def transverse_shear_stress(shear_force, q_first_moment, i, width):
    q = shear_force * q_first_moment / i
    return {"shear_stress": q / width, "shear_flow": q}


@calculator(
    id="max_beam_shear_standard_section",
    title="Maximum beam shear stress for a rectangle, solid circle or thin-walled tube",
    description="Peak transverse shear stress at the neutral axis of standard sections: rectangle 3V/(2A), solid "
                "circle 4V/(3A), thin-walled circular tube 2V/A.",
    inputs=[Input("shape", "text", "cross-section shape", choices={
                "rectangle": "solid rectangle: 1.5 V/A", "solid_circle": "solid round: 4V/(3A)",
                "thin_tube": "thin-walled circular tube: 2 V/A"}),
            Input("shear_force", "N", "transverse shear force V", min=0, aliases=("v",)),
            Input("area", "m^2", "cross-sectional area A", gt=0)],
    outputs=[Output("shear_stress_max", "Pa", "maximum shear stress at the neutral axis"),
             Output("shear_stress_average", "Pa", "average shear stress V / A"),
             Output("factor", "1", "ratio max / average")],
    formula=["rectangle: tau_max = 3 V / (2 A)", "solid circle: tau_max = 4 V / (3 A)", "thin tube: tau_max = 2 V / A"],
    assumptions=["linear elastic, prismatic beam", "thin tube: wall thickness << radius"],
    citations=[C_GERE_SHEARBEAM],
    confidence="high",
    tags=["shear stress", "maximum shear", "beam shear", "3V/2A", "4V/3A", "rectangle", "round", "tube"],
    golden=[
        Golden({"shape": "rectangle", "shear_force": "10 kN", "area": "20000 mm^2"},
               {"shear_stress_max": "0.75 MPa", "factor": 1.5}, rel_tol=1e-9,
               source="hand: 1.5*10000/20000 = 0.75 MPa", kind="hand"),
        Golden({"shape": "solid_circle", "shear_force": "3 kN", "area": "1000 mm^2"},
               {"shear_stress_max": "4 MPa", "shear_stress_average": "3 MPa"}, rel_tol=1e-9,
               source="hand: 4*3000/(3*1000) = 4 MPa; average 3 MPa", kind="hand"),
        Golden({"shape": "thin_tube", "shear_force": "1 kN", "area": "100 mm^2"}, {"shear_stress_max": "20 MPa"},
               rel_tol=1e-9, source="hand: 2*1000/100 = 20 MPa", kind="hand"),
    ],
)
def max_beam_shear_standard_section(shape, shear_force, area):
    k = {"rectangle": 1.5, "solid_circle": 4.0 / 3.0, "thin_tube": 2.0}[shape]
    avg = shear_force / area
    return {"shear_stress_max": k * avg, "shear_stress_average": avg, "factor": k}


@calculator(
    id="shear_flow_fastener_spacing",
    title="Built-up beam: shear flow and maximum spacing of nails, bolts, rivets or welds",
    description="Shear flow q = V Q / I at the joint between parts of a built-up beam (glued, nailed, bolted, "
                "stitched) and the maximum longitudinal spacing of fasteners with a given shear capacity.",
    inputs=[Input("shear_force", "N", "transverse shear force V", gt=0, aliases=("v",)),
            Input("q_first_moment", "m^3", "first moment Q of the attached part about the neutral axis of the whole "
                                           "section", gt=0, aliases=("q",)),
            inp_i("i", "second moment of area of the WHOLE built-up section"),
            Input("fastener_capacity", "N", "allowable shear force of one fastener", gt=0),
            Input("fasteners_per_row", "1", "number of fasteners at each spacing station (sharing the joint)",
                  integer=True, min=1, max=100, default=1, default_note="one fastener per station")],
    outputs=[Output("shear_flow", "N/m", "shear flow at the joint q = V Q / I"),
             Output("max_spacing", "m", "maximum fastener spacing s = n F / q")],
    formula=["q = V Q / I", "s_max = n F_allow / q"],
    assumptions=["linear elastic beam", "fasteners share the shear flow equally", "spacing based on the maximum "
                 "shear force (spacing may increase where V is smaller)"],
    citations=[C_GERE_SHEARBEAM],
    confidence="high",
    tags=["shear flow", "built-up beam", "nail spacing", "bolt spacing", "rivet spacing", "weld", "glue line",
          "box beam", "fastener pitch"],
    golden=[
        Golden({"shear_force": "2 kN", "q_first_moment": "1.2e5 mm^3", "i": "1.5e8 mm^4", "fastener_capacity": "800 N",
                "fasteners_per_row": 2},
               {"shear_flow": 1600.0, "max_spacing": 1.0}, rel_tol=1e-9,
               source="hand: q = 2000*1.2e-4/1.5e-4 = 1600 N/m; s = 2*800/1600 = 1.0 m", kind="hand"),
        Golden({"shear_force": "1000 lbf", "q_first_moment": "20 in^3", "i": "200 in^4",
                "fastener_capacity": "250 lbf"},
               {"shear_flow": "100 lbf/in", "max_spacing": "2.5 in"}, rel_tol=1e-9,
               source="hand: q = 1000*20/200 = 100 lbf/in; s = 250/100 = 2.5 in", kind="hand"),
    ],
)
def shear_flow_fastener_spacing(shear_force, q_first_moment, i, fastener_capacity, fasteners_per_row):
    q = shear_force * q_first_moment / i
    return {"shear_flow": q, "max_spacing": fasteners_per_row * fastener_capacity / q}


@calculator(
    id="shear_center_channel",
    title="Shear centre of a channel (C) section",
    description="Distance of the shear centre from the web centreline of a thin-walled channel. A transverse load "
                "through the shear centre bends the channel without twisting it; loads through the web twist it.",
    inputs=[Input("flange_width", "m", "flange width b measured from the web centreline to the flange tip", gt=0,
                  aliases=("b",)),
            Input("web_height", "m", "web height h between the flange centrelines", gt=0, aliases=("h",)),
            Input("flange_thickness", "m", "flange thickness t_f", gt=0, aliases=("tf",)),
            Input("web_thickness", "m", "web thickness t_w", gt=0, aliases=("tw",))],
    outputs=[Output("e", "m", "shear-centre distance from the web centreline, on the side AWAY from the flanges"),
             Output("e_over_b", "1", "e / b")],
    formula=["e = 3 b^2 t_f / (h t_w + 6 b t_f)", "uniform thickness: e = 3 b^2 / (h + 6 b)"],
    assumptions=["thin-walled section (t << b, h)", "centreline dimensions", "linear elastic"],
    citations=[cite(GERE8, "Ch. 6 (shear centres of thin-walled open sections: channel section, "
                           "e = 3 b^2 t_f / (h t_w + 6 b t_f))")],
    confidence="high",
    tags=["shear center", "shear centre", "channel", "C section", "twisting", "thin-walled open section",
          "torsion-free loading"],
    golden=[
        Golden({"flange_width": "75 mm", "web_height": "200 mm", "flange_thickness": "10 mm", "web_thickness": "6 mm"},
               {"e": "29.6052632 mm", "e_over_b": 0.39473684}, rel_tol=1e-8,
               source="hand: e = 3*75^2*10/(200*6 + 6*75*10) = 168750/5700 = 29.60526 mm", kind="hand"),
        Golden({"flange_width": "2 in", "web_height": "6 in", "flange_thickness": "0.25 in", "web_thickness": "0.25 in"},
               {"e": "0.6666666667 in"}, rel_tol=1e-9,
               source="hand: uniform thickness e = 3 b^2/(h + 6 b) = 12/18 = 0.666667 in", kind="hand"),
    ],
)
def shear_center_channel(flange_width, web_height, flange_thickness, web_thickness):
    b, h, tf, tw = flange_width, web_height, flange_thickness, web_thickness
    e = 3.0 * b * b * tf / (h * tw + 6.0 * b * tf)
    return {"e": e, "e_over_b": e / b}


# ================================================================================================ curved beams
@calculator(
    id="curved_beam_stress",
    title="Curved beam bending stress (Winkler-Bach): hooks, C-frames, rings, links",
    description="Stresses at the inner and outer fibres of a curved beam with a rectangular or solid circular "
                "section under a bending moment (and optional axial force through the centroid), using the "
                "neutral-axis shift of curved-beam theory. Also gives the straight-beam stress for comparison.",
    inputs=[Input("section", "text", "cross-section", choices={
                "rectangle": "rectangle: radial depth h, width b", "circle": "solid circle of diameter d (give it as depth)"}),
            Input("r_inner", "m", "inner radius r_i (centre of curvature to the concave surface)", gt=0),
            Input("depth", "m", "radial depth h of the section (diameter for a circle)", gt=0, aliases=("h", "d")),
            Input("width", "m", "section width b perpendicular to the plane of curvature (rectangle only)", gt=0,
                  optional=True, aliases=("b",)),
            Input("moment", "N*m", "bending moment magnitude M (about the centroidal axis)", min=0, aliases=("m",)),
            Input("sense", "text", "direction of the moment", choices={
                "opening": "moment tends to straighten / open the beam (crane hook, C-clamp frame): inner fibre in "
                           "TENSION", "closing": "moment tends to close / increase curvature: inner fibre in "
                                                 "COMPRESSION"}, default="opening",
                  default_note="the usual hook / clamp loading"),
            Input("axial_force", "N", "axial (hoop) force through the centroid, tension +", default=0.0,
                  default_note="0 = pure bending")],
    outputs=[Output("r_centroid", "m", "centroidal radius r_c"), Output("r_neutral", "m", "neutral-axis radius r_n"),
             Output("eccentricity", "m", "shift of the neutral axis e = r_c - r_n"),
             Output("sigma_inner", "Pa", "stress at the inner (concave) fibre"),
             Output("sigma_outer", "Pa", "stress at the outer (convex) fibre"),
             Output("sigma_straight", "Pa", "straight-beam bending stress M c / I for comparison"),
             Output("curvature_factor_inner", "1", "|inner bending stress| / straight-beam stress")],
    formula=["rectangle: r_n = h / ln(r_o / r_i)", "circle: r_n = (r_c + sqrt(r_c^2 - R^2)) / 2",
             "e = r_c - r_n", "sigma_i = +/- M (r_n - r_i) / (A e r_i) + F / A",
             "sigma_o = -/+ M (r_o - r_n) / (A e r_o) + F / A"],
    assumptions=["linear elastic", "plane sections remain plane", "cross-section symmetric about the plane of "
                 "curvature", "radial stresses neglected"],
    citations=[C_SHIG_CURVED],
    confidence="high",
    tags=["curved beam", "crane hook", "c-clamp", "c-frame", "ring", "chain link", "winkler", "hook stress",
          "neutral axis shift", "press frame"],
    constraints=[Constraint("width given for a rectangle", lambda v: v["section"] != "rectangle" or v["width"] is not None,
                            fix="give the width b of the rectangular section")],
    golden=[
        Golden({"section": "rectangle", "r_inner": "40 mm", "depth": "40 mm", "width": "20 mm", "moment": "500 N*m"},
               {"r_centroid": 0.06, "r_neutral": 0.0577078016, "eccentricity": 2.2921983644e-3,
                "sigma_inner": "120.7070055 MPa", "sigma_outer": "-75.9785027 MPa", "sigma_straight": "93.75 MPa",
                "curvature_factor_inner": 1.2875413919}, rel_tol=1e-8,
               source="hand: ro = 80, rc = 60 mm; rn = 40/ln2 = 57.70780 mm; e = 2.29220 mm; A = 800 mm^2; sigma_i = "
                      "500e3*(57.7078 - 40)/(800*2.2922*40) = 120.707 MPa; sigma_o = -500e3*(80 - 57.7078)/"
                      "(800*2.2922*80) = -75.979 MPa; straight 6M/(bh^2) = 3e6/32000 = 93.75 MPa", kind="hand"),
        Golden({"section": "circle", "r_inner": "20 mm", "depth": "20 mm", "moment": "50 N*m"},
               {"r_neutral": 0.0291421356, "sigma_inner": "84.8045516 MPa", "sigma_outer": "-50.3600229 MPa",
                "sigma_straight": "63.6619772 MPa"}, rel_tol=1e-8,
               source="hand: rc = 30, R = 10 mm: rn = (30 + sqrt(800))/2 = 29.142136 mm (= d^2/(4(2rc - sqrt(4rc^2 - "
                      "d^2))) of Shigley Table 3-4); e = 0.857864; A = 314.159 mm^2; sigma_i = 50e3*9.142136/"
                      "(314.159*0.857864*20) = 84.8046 MPa; sigma_o = -50e3*10.857864/(314.159*0.857864*40) = "
                      "-50.3600 MPa; straight 32M/(pi d^3) = 63.662 MPa", kind="hand"),
        Golden({"section": "rectangle", "r_inner": "40 mm", "depth": "40 mm", "width": "20 mm", "moment": "500 N*m",
                "axial_force": "10 kN"},
               {"sigma_inner": "133.2070055 MPa", "sigma_outer": "-63.4785027 MPa"}, rel_tol=1e-8,
               source="hand: add F/A = 10000/800 = 12.5 MPa to both fibres: 120.707 + 12.5, -75.979 + 12.5",
               kind="hand"),
    ],
)
def curved_beam_stress(section, r_inner, depth, width, moment, sense, axial_force):
    ri, h = r_inner, depth
    ro = ri + h
    rc = ri + h / 2.0
    if section == "rectangle":
        a = width * h
        rn = h / math.log(ro / ri)
        s_str = 6.0 * moment / (width * h * h)
    else:
        rr = h / 2.0
        a = math.pi * rr * rr
        rn = (rc + math.sqrt(rc * rc - rr * rr)) / 2.0
        s_str = 32.0 * moment / (math.pi * h ** 3)
    e = rc - rn
    if not e > 0:
        raise RangeError("the curvature is too small to resolve the neutral-axis shift numerically",
                         fix="for r_c / h above ~1000 use the straight-beam formula (bending_stress)")
    sgn = 1.0 if sense == "opening" else -1.0
    si_b = sgn * moment * (rn - ri) / (a * e * ri)
    so_b = -sgn * moment * (ro - rn) / (a * e * ro)
    fa = axial_force / a
    return {"r_centroid": rc, "r_neutral": rn, "eccentricity": e, "sigma_inner": si_b + fa, "sigma_outer": so_b + fa,
            "sigma_straight": s_str, "curvature_factor_inner": abs(si_b) / s_str if s_str > 0 else 1.0}
