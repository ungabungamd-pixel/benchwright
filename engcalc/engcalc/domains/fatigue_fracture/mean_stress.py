"""Fluctuating stresses: mean-stress fatigue criteria, finite life with mean stress, brittle (Smith-Dolan)
criterion, combined-loading von Mises fatigue stresses, notch mean-stress factor Kfm.

Equations from Shigley 8e Chapter 6, Secs. 6-11 to 6-14 (checked against the publisher's sample chapter),
plus Morrow and Smith-Watson-Topper mean-stress forms from their original papers.
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator

from ._refs import DOWLING4, MORROW1968, SWT1970, cite, shig6, shig7
from .endurance import sn_life, sn_line

# --------------------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------------------
def stress_pair_inputs():
    return [
        Input("sigma_a", "MPa", "stress amplitude (alternating component), give with sigma_m", optional=True,
              min=0),
        Input("sigma_m", "MPa", "midrange (mean) stress, tension positive; give with sigma_a", optional=True),
        Input("sigma_max", "MPa", "maximum stress of the cycle; give with sigma_min instead of sigma_a/sigma_m",
              optional=True),
        Input("sigma_min", "MPa", "minimum stress of the cycle; give with sigma_max", optional=True),
    ]


def _pair_ok(v: dict) -> bool:
    am = v.get("sigma_a") is not None and v.get("sigma_m") is not None
    mm = v.get("sigma_max") is not None and v.get("sigma_min") is not None
    none_am = v.get("sigma_a") is None and v.get("sigma_m") is None
    none_mm = v.get("sigma_max") is None and v.get("sigma_min") is None
    return (am and none_mm) or (mm and none_am)


PAIR_CONSTRAINTS = [
    Constraint("give (sigma_a and sigma_m) or (sigma_max and sigma_min)", _pair_ok,
               fix="pass either sigma_a + sigma_m, or sigma_max + sigma_min (not a mix)"),
    Constraint("sigma_max >= sigma_min",
               lambda v: v.get("sigma_max") is None or v.get("sigma_min") is None
               or v["sigma_max"] >= v["sigma_min"], fix="sigma_max is the larger (more tensile) stress"),
]


def stress_pair(sigma_a, sigma_m, sigma_max, sigma_min) -> tuple[float, float]:
    """Shigley 8e Eq. (6-36): sigma_m = (max + min)/2, sigma_a = |max - min|/2."""
    if sigma_a is not None:
        return sigma_a, sigma_m
    return abs(sigma_max - sigma_min) / 2.0, (sigma_max + sigma_min) / 2.0


def gerber_n(sa: float, sm: float, se: float, sut: float) -> float:
    """Shigley 8e Table 6-7 fatigue factor of safety (sm > 0, sa > 0), cancellation-free form."""
    x = 2.0 * sm * se / (sut * sa)
    return 0.5 * (sut / sm) ** 2 * (sa / se) * (x * x / (1.0 + math.sqrt(1.0 + x * x)))


# --------------------------------------------------------------------------------------------------------
# 1) safety factors for fluctuating stress
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="fluctuating_stress_safety_factors",
    title="Fatigue safety factors with mean stress: Goodman, Soderberg, Gerber, ASME-elliptic, Langer",
    description="Infinite-life fatigue factors of safety of a ductile part under fluctuating stress (alternating "
                "+ mean) by the modified Goodman, Soderberg, Gerber and ASME-elliptic criteria, plus the Langer "
                "first-cycle-yield factor. Stresses are the local values at the critical point (Kf already "
                "applied, or von Mises equivalents for combined loading).",
    inputs=stress_pair_inputs() + [
        Input("s_e", "MPa", "fully corrected endurance limit S_e (or finite-life strength S_f)", gt=0),
        Input("sut", "MPa", "ultimate tensile strength", gt=0),
        Input("sy", "MPa", "tensile yield strength", gt=0),
    ],
    outputs=[
        Output("sigma_a_used", "MPa", "stress amplitude used"),
        Output("sigma_m_used", "MPa", "midrange stress used"),
        Output("n_goodman", "1", "fatigue factor of safety, modified Goodman", sig=4),
        Output("n_soderberg", "1", "fatigue factor of safety, Soderberg", sig=4),
        Output("n_gerber", "1", "fatigue factor of safety, Gerber", sig=4),
        Output("n_asme_elliptic", "1", "fatigue factor of safety, ASME-elliptic", sig=4),
        Output("n_yield_langer", "1", "first-cycle yield factor of safety, Langer", sig=4),
        Output("governing", "text", "which threat comes first on the load line: fatigue (Gerber) or yielding"),
    ],
    formula=["sigma_m = (sigma_max + sigma_min)/2;  sigma_a = |sigma_max - sigma_min|/2   (Eq. 6-36)",
             "Goodman: 1/n = sigma_a/S_e + sigma_m/Sut   (Eq. 6-46)",
             "Soderberg: 1/n = sigma_a/S_e + sigma_m/Sy   (Eq. 6-45)",
             "Gerber: n = (1/2)(Sut/sigma_m)^2 (sigma_a/S_e) [-1 + sqrt(1 + (2 sigma_m S_e/(Sut sigma_a))^2)] "
             "(Table 6-7)",
             "ASME-elliptic: n = 1/sqrt((sigma_a/S_e)^2 + (sigma_m/Sy)^2)   (Table 6-8)",
             "Langer: n_y = Sy/(sigma_a + sigma_m)   (Eq. 6-49)",
             "compressive midrange (sigma_m < 0): fatigue n = S_e/sigma_a; yield n_y = Sy/(sigma_a + |sigma_m|) "
             "(Sec. 6-12, Fig. 6-25)"],
    assumptions=["ductile material; stresses at the critical location include Kf (no notch yielding)",
                 "proportional loading along a radial load line r = sigma_a/sigma_m",
                 "Goodman and Soderberg are conservative; Gerber and ASME-elliptic fit test data better "
                 "(Shigley Sec. 6-12)"],
    constraints=PAIR_CONSTRAINTS + [Constraint("sy <= sut", lambda v: v["sy"] <= v["sut"],
                                               fix="the yield strength cannot exceed the ultimate strength")],
    citations=[shig6("Secs. 6-11 and 6-12, Eqs. (6-36) to (6-49), Tables 6-6 to 6-8, pp. 292-300")],
    confidence="high",
    tags=["fatigue", "safety factor", "goodman", "modified goodman", "soderberg", "gerber", "asme elliptic",
          "langer", "mean stress", "fluctuating stress", "alternating stress", "infinite life", "shigley"],
    golden=[
        Golden({"sigma_a": "8.38 ksi", "sigma_m": "8.38 ksi", "s_e": "33.9 ksi", "sut": "100 ksi", "sy": "84 ksi"},
               {"n_gerber": 3.66, "n_asme_elliptic": 3.75, "n_yield_langer": 5.01}, rel_tol=3e-3,
               source="Shigley 8e Example 6-10: Gerber n_f = 3.66, ASME-elliptic n_f = 3.75, Langer n_y = 5.01",
               kind="published"),
        Golden({"sigma_a": "105.6 MPa", "sigma_m": "0 MPa", "s_e": "165 MPa", "sut": "440 MPa", "sy": "370 MPa"},
               {"n_gerber": 1.56, "n_yield_langer": 3.50}, rel_tol=3e-3,
               source="Shigley 8e Example 6-14(a): n_f = 165/105.6 = 1.56, n_y = 370/105.6 = 3.50",
               kind="published"),
        Golden({"sigma_a": "28.2 MPa", "sigma_m": "100.6 MPa", "s_e": "165 MPa", "sut": "440 MPa",
                "sy": "370 MPa"}, {"n_gerber": 3.03, "n_yield_langer": 2.87}, rel_tol=3e-3,
               source="Shigley 8e Example 6-14(b): Gerber n_f = 3.03, n_y = 370/(28.2 + 100.6) = 2.87",
               kind="published"),
        Golden({"sigma_a": "12910 psi", "sigma_m": "8859 psi", "s_e": "25.1 ksi", "sut": "68 ksi", "sy": "57 ksi"},
               {"n_goodman": 1.55, "n_yield_langer": 2.62}, rel_tol=3e-3,
               source="Shigley 8e Example 7-2 (shoulder at I): Goodman n_f = 1.55, n_y = 57000/(12910 + 8859) = 2.62",
               kind="published"),
        Golden({"sigma_a": "15235 psi", "sigma_m": "10134 psi", "s_e": "29.3 ksi", "sut": "105 ksi",
                "sy": "82 ksi"}, {"n_goodman": 1.62}, rel_tol=3e-3,
               source="Shigley 8e Example 7-1: 1/n = 15235/29300 + 10134/105000 = 0.616, n = 1.62",
               kind="published"),
        Golden({"sigma_max": "16.76 ksi", "sigma_min": "0 ksi", "s_e": "33.9 ksi", "sut": "100 ksi", "sy": "84 ksi"},
               {"sigma_a_used": "8.38 ksi", "n_gerber": 3.66}, rel_tol=3e-3,
               source="hand: repeated stress 0..16.76 kpsi -> sigma_a = sigma_m = 8.38 kpsi, as in Shigley 8e "
                      "Ex. 6-10 (n_f = 3.66)", kind="hand"),
        Golden({"sigma_a": "100 MPa", "sigma_m": "-50 MPa", "s_e": "200 MPa", "sut": "600 MPa", "sy": "400 MPa"},
               {"n_goodman": 2.0, "n_gerber": 2.0, "n_yield_langer": 2.666667}, rel_tol=1e-6,
               source="hand: compressive mean -> n_f = S_e/sigma_a = 200/100 = 2; n_y = 400/(100 + 50) = 2.666667",
               kind="hand"),
        Golden({"sigma_a": "100 MPa", "s_e": "200 MPa", "sut": "600 MPa", "sy": "400 MPa"}, raises="InputError",
               source="sigma_a without sigma_m is refused", kind="hand"),
    ],
)
def fluctuating_stress_safety_factors(sigma_a, sigma_m, sigma_max, sigma_min, s_e, sut, sy):
    sa, sm = stress_pair(sigma_a, sigma_m, sigma_max, sigma_min)
    warn = []
    if sa == 0 and sm <= 0:
        raise RangeError("no alternating stress and no tensile mean stress: no fatigue or tensile yield to assess",
                         fix="check the stresses; for static compression use a static strength check")
    if sm > 0:
        if sa > 0:
            ng = 1.0 / (sa / s_e + sm / sut)
            ns = 1.0 / (sa / s_e + sm / sy)
            nger = gerber_n(sa, sm, s_e, sut)
            nasme = 1.0 / math.sqrt((sa / s_e) ** 2 + (sm / sy) ** 2)
        else:
            ng = nger = sut / sm
            ns = nasme = sy / sm
        ny = sy / (sa + sm)
    else:
        ng = ns = nger = nasme = s_e / sa
        ny = sy / (sa + abs(sm))
        if sm < 0:
            warn.append("compressive midrange stress: fatigue is governed by sigma_a = S_e (Shigley Fig. 6-25); "
                        "check also compressive yield / buckling")
    nf = min(nger, nasme)
    if ny < nf:
        gov = f"first-cycle yielding (Langer n_y = {ny:.3g}) comes before fatigue (Gerber n_f = {nger:.3g})"
    else:
        gov = f"fatigue (Gerber n_f = {nger:.3g}) comes before first-cycle yielding (Langer n_y = {ny:.3g})"
    if min(ng, ny) < 1.0:
        warn.append("a factor of safety is below 1: failure is predicted")
    return {"sigma_a_used": sa, "sigma_m_used": sm, "n_goodman": ng, "n_soderberg": ns, "n_gerber": nger,
            "n_asme_elliptic": nasme, "n_yield_langer": ny, "governing": gov, "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 2) finite life with mean stress
# --------------------------------------------------------------------------------------------------------
CRITERIA = {
    "goodman": "sigma_ar = sigma_a / (1 - sigma_m/Sut)",
    "gerber": "sigma_ar = sigma_a / (1 - (sigma_m/Sut)^2)",
    "soderberg": "sigma_ar = sigma_a / (1 - sigma_m/Sy)  (needs sy)",
    "morrow": "sigma_ar = sigma_a / (1 - sigma_m/sigma'_f)  (needs sigma_f_prime)",
    "swt": "sigma_ar = sqrt(sigma_max * sigma_a)  (Smith-Watson-Topper)",
}


def equivalent_reversed(criterion: str, sa: float, sm: float, sut: float, sy, sfp) -> tuple[float, list[str]]:
    w: list[str] = []
    if criterion == "swt":
        smax = sm + sa
        if smax <= 0:
            w.append("sigma_max <= 0: SWT predicts no fatigue damage")
            return 0.0, w
        return math.sqrt(smax * sa), w
    if criterion == "morrow":
        if sfp is None:
            raise InputError("criterion 'morrow' needs sigma_f_prime", field="sigma_f_prime",
                             fix="pass the fatigue strength coefficient, e.g. '900 MPa' (~ Sut + 345 MPa for steel)")
        if sm >= sfp:
            raise RangeError("sigma_m >= sigma'_f: Morrow equation undefined", fix="check the mean stress")
        return sa / (1.0 - sm / sfp), w
    if sm <= 0:
        if sm < 0:
            w.append("compressive mean stress: no benefit taken (sigma_ar = sigma_a, Shigley Sec. 6-12)")
        return sa, w
    if criterion == "goodman":
        lim = sut
        if sm >= lim:
            raise RangeError("sigma_m >= Sut: static failure", fix="reduce the mean stress")
        return sa / (1.0 - sm / sut), w
    if criterion == "gerber":
        if sm >= sut:
            raise RangeError("sigma_m >= Sut: static failure", fix="reduce the mean stress")
        return sa / (1.0 - (sm / sut) ** 2), w
    if sy is None:
        raise InputError("criterion 'soderberg' needs sy", field="sy", fix="pass the yield strength, e.g. '350 MPa'")
    if sm >= sy:
        raise RangeError("sigma_m >= Sy: Soderberg equation undefined (yielding)", fix="reduce the mean stress")
    return sa / (1.0 - sm / sy), w


@calculator(
    id="fatigue_life_with_mean_stress",
    title="Fatigue life with mean stress (Goodman, Gerber, Soderberg, Morrow, SWT) on the S-N line",
    description="Cycles to failure of a steel part under constant-amplitude fluctuating stress: the cycle is "
                "converted to an equivalent completely reversed stress sigma_ar (Goodman, Gerber, Soderberg, "
                "Morrow or Smith-Watson-Topper) and entered in Shigley's S-N line through (1e3, f Sut) and "
                "(1e6, S_e).",
    inputs=stress_pair_inputs() + [
        Input("criterion", description="mean-stress correction", choices=CRITERIA),
        Input("sut", "MPa", "ultimate tensile strength", gt=0),
        Input("s_e", "MPa", "fully corrected endurance limit", gt=0),
        Input("f", "1", "fatigue strength fraction at 1e3 cycles (omit: from Sut, Shigley Fig. 6-18)",
              optional=True, gt=0.5, max=1.0),
        Input("sy", "MPa", "yield strength (Soderberg only)", optional=True, gt=0),
        Input("sigma_f_prime", "MPa", "fatigue strength coefficient sigma'_f (Morrow only)", optional=True, gt=0),
    ],
    outputs=[
        Output("sigma_ar", "MPa", "equivalent completely reversed stress amplitude"),
        Output("life_cycles", "1", "cycles to failure (1e6 = endurance knee when infinite_life is true)"),
        Output("infinite_life", "bool", "true if sigma_ar <= S_e"),
        Output("regime", "text", "low_cycle, high_cycle or infinite"),
        Output("a", "MPa", "S-N coefficient a"), Output("b", "1", "S-N exponent b", sig=4),
    ],
    formula=["Goodman: sigma_ar = sigma_a/(1 - sigma_m/Sut);  Gerber: sigma_ar = sigma_a/(1 - (sigma_m/Sut)^2) "
             "(Shigley Ex. 6-12)",
             ("Soderberg: sigma_ar = sigma_a/(1 - sigma_m/Sy)", shig6("Eq. (6-45) solved for the reversed strength")),
             ("Morrow: sigma_ar = sigma_a/(1 - sigma_m/sigma'_f)", cite(MORROW1968, "mean-stress correction of the "
                                                                         "stress-life curve")),
             ("SWT: sigma_ar = sqrt(sigma_max sigma_a), sigma_max > 0", cite(SWT1970, "SWT parameter")),
             "N = (sigma_ar/a)^(1/b), a = (f Sut)^2/S_e, b = -(1/3)log(f Sut/S_e)   (Eqs. 6-14 to 6-16)"],
    assumptions=["constant-amplitude loading; steel S-N line of Shigley Sec. 6-8",
                 "for Goodman/Gerber/Soderberg a compressive mean stress is given no benefit",
                 "Goodman is conservative, Gerber less so; lives differ by an order of magnitude (Shigley Ex. 6-12)"],
    constraints=PAIR_CONSTRAINTS,
    citations=[shig6("Example 6-12 (finite life with mean stress, Goodman and Gerber), pp. 305-306"),
               cite(DOWLING4, "Ch. 9 (mean stress effects; equivalent completely reversed stress)")],
    confidence="high",
    accuracy="order-of-magnitude life estimate",
    tags=["fatigue", "fatigue life", "mean stress", "goodman", "gerber", "smith watson topper", "swt", "morrow",
          "equivalent reversed stress", "cycles to failure", "finite life"],
    golden=[
        Golden({"sigma_max": "60 ksi", "sigma_min": "-20 ksi", "criterion": "goodman", "sut": "80 ksi",
                "s_e": "40 ksi", "f": 0.9}, {"sigma_ar": "53.3 ksi", "life_cycles": 3.4e4},
               tol={"sigma_ar": 2e-3, "life_cycles": 2e-2},
               source="Shigley 8e Example 6-12(a): S_f = 40/(1 - 20/80) = 53.3 kpsi, N = 3.4(10^4) cycles",
               kind="published"),
        Golden({"sigma_max": "60 ksi", "sigma_min": "-20 ksi", "criterion": "gerber", "sut": "80 ksi",
                "s_e": "40 ksi", "f": 0.9}, {"sigma_ar": "42.7 ksi", "life_cycles": 4.6e5},
               tol={"sigma_ar": 2e-3, "life_cycles": 2.5e-2},
               source="Shigley 8e Example 6-12(b): S_f = 40/(1 - (20/80)^2) = 42.7 kpsi, N = 4.6(10^5) cycles "
                      "(book rounds b to -0.0851)", kind="published"),
        Golden({"sigma_a": "40 ksi", "sigma_m": "20 ksi", "criterion": "swt", "sut": "80 ksi", "s_e": "40 ksi",
                "f": 0.9}, {"sigma_ar": "48.98979 ksi", "life_cycles": 92316}, tol={"life_cycles": 2e-3},
               rel_tol=1e-6,
               source="hand: sigma_ar = sqrt(60*40) = 48.98979 kpsi; b = -log10(72/40)/3 = -0.0850908, "
                      "a = 129.6 kpsi; N = (48.98979/129.6)^(1/b) = 0.3780077^-11.75215 = 92316", kind="hand"),
        Golden({"sigma_a": "40 ksi", "sigma_m": "20 ksi", "criterion": "morrow", "sut": "80 ksi", "s_e": "40 ksi",
                "f": 0.9, "sigma_f_prime": "130 ksi"}, {"sigma_ar": "47.27273 ksi"}, rel_tol=1e-6,
               source="hand: sigma_ar = 40/(1 - 20/130) = 40/0.8461538 = 47.27273 kpsi", kind="hand"),
        Golden({"sigma_a": "40 ksi", "sigma_m": "20 ksi", "criterion": "soderberg", "sut": "80 ksi",
                "s_e": "40 ksi"}, raises="InputError", source="Soderberg without sy is refused", kind="hand"),
    ],
)
def fatigue_life_with_mean_stress(sigma_a, sigma_m, sigma_max, sigma_min, criterion, sut, s_e, f, sy,
                                  sigma_f_prime):
    sa, sm = stress_pair(sigma_a, sigma_m, sigma_max, sigma_min)
    sar, warn = equivalent_reversed(criterion, sa, sm, sut, sy, sigma_f_prime)
    a, b, f_used, w2 = sn_line(sut, s_e, f)
    warn += w2
    if sar <= s_e:
        return {"sigma_ar": sar, "life_cycles": 1.0e6, "infinite_life": True, "regime": "infinite", "a": a, "b": b,
                "_warnings": warn + ["sigma_ar <= S_e: infinite life; life_cycles = 1e6 is the endurance knee"]}
    life, inf, regime = sn_life(sar, sut, s_e, a, b, f_used)
    return {"sigma_ar": sar, "life_cycles": life, "infinite_life": inf, "regime": regime, "a": a, "b": b,
            "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 3) brittle materials: Smith-Dolan
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="brittle_fatigue_smith_dolan",
    title="Fatigue safety factor of brittle material (cast iron): Smith-Dolan locus",
    description="Fatigue factor of safety of a brittle material (e.g. gray cast iron) under fluctuating stress, "
                "using the Smith-Dolan locus for tensile mean stress and the straight line from (-Sut, Sut) to "
                "(0, S_e) for compressive mean stress (Shigley Eqs. 6-50 to 6-53).",
    inputs=[
        Input("sigma_a", "MPa", "stress amplitude at the critical location (Kf applied)", min=0),
        Input("sigma_m", "MPa", "midrange stress (tension positive)"),
        Input("s_e", "MPa", "fully corrected endurance limit", gt=0),
        Input("sut", "MPa", "ultimate tensile strength", gt=0),
    ],
    outputs=[Output("s_a", "MPa", "limiting strength amplitude on the load line"),
             Output("s_m", "MPa", "limiting midrange strength on the load line"),
             Output("n", "1", "factor of safety", sig=4)],
    formula=["sigma_m > 0: S_a = (r Sut + S_e)/2 [-1 + sqrt(1 + 4 r Sut S_e/(r Sut + S_e)^2)], r = sigma_a/sigma_m "
             "(Eq. 6-52)",
             "sigma_m < 0: S_a = S_e + (S_e/Sut - 1) S_m, -Sut <= S_m <= 0 (Eq. 6-53), with S_m = S_a/r; "
             "solved: S_a = S_e/(1 - (1/r)(S_e/Sut - 1))",
             "the load line meets Eq. (6-53) inside -Sut <= S_m <= 0 only if r = sigma_a/sigma_m <= -1; "
             "r > -1 is refused (the line would cross beyond S_m = -Sut, outside Shigley's locus)",
             "sigma_a = 0: n = Sut/sigma_m (static tension);  n = S_a/sigma_a otherwise"],
    assumptions=["brittle material without a yield strength", "radial load line from the origin",
                 "for cast iron the endurance limit in Table A-24 already includes k_a k_b (Shigley Sec. 6-12)",
                 "Shigley covers only the first quadrant and the part of the second with -Sut <= S_m <= 0; "
                 "mostly-compressive cycles (|sigma_a/sigma_m| < 1) are refused: check the peak compression "
                 "|sigma_m| + sigma_a against the compressive strength S_uc instead"],
    constraints=[Constraint("s_e < sut", lambda v: v["s_e"] < v["sut"],
                            fix="the endurance limit S_e is below the ultimate tensile strength Sut (Shigley "
                                "Ex. 6-13: S_e = 12.6 kpsi, Sut = 31 kpsi); check that the two are not swapped")],
    citations=[shig6("Sec. 6-12, Eqs. (6-50) to (6-53), pp. 306-308; Example 6-13")],
    confidence="high",
    tags=["fatigue", "cast iron", "brittle", "smith dolan", "gray iron", "safety factor", "mean stress"],
    golden=[
        Golden({"sigma_a": "2.30 ksi", "sigma_m": "2.30 ksi", "s_e": "12.6 ksi", "sut": "31 ksi"},
               {"s_a": "7.63 ksi", "n": 3.32}, rel_tol=3e-3,
               source="Shigley 8e Example 6-13(b): S_a = 7.63 kpsi, n = 7.63/2.30 = 3.32", kind="published"),
        Golden({"sigma_a": "2.98 ksi", "sigma_m": "-1.61 ksi", "s_e": "12.6 ksi", "sut": "31 ksi"},
               {"s_a": "18.5 ksi", "n": 6.20}, rel_tol=3e-3, tol={"n": 5e-3},
               source="Shigley 8e Example 6-13(c): r = -1.86, S_a = 18.5 kpsi, n = 18.5/2.98 = 6.20 "
                      "(the book truncates 6.21)",
               kind="published"),
        Golden({"sigma_a": "0 ksi", "sigma_m": "4.59 ksi", "s_e": "12.6 ksi", "sut": "31 ksi"}, {"n": 6.75},
               rel_tol=3e-3, source="Shigley 8e Example 6-13(a): steady load, n = 31.0/4.59 = 6.75",
               kind="published"),
        Golden({"sigma_a": "0 MPa", "sigma_m": "-10 MPa", "s_e": "80 MPa", "sut": "200 MPa"}, raises="RangeError",
               source="steady compression: no fatigue; refused", kind="hand"),
        Golden({"sigma_a": "40 MPa", "sigma_m": "-20 MPa", "s_e": "80 MPa", "sut": "200 MPa"},
               {"s_a": 114.2857143, "s_m": -57.1428571, "n": 2.857142857}, rel_tol=1e-8,
               source="hand, Eq. (6-53): r = -2; S_a = 80/(1 - (1/-2)(80/200 - 1)) = 80/0.7 = 114.2857 MPa; "
                      "S_m = S_a/r = -57.1429 MPa (inside -200..0); check 80 + (-0.6)(-57.1429) = 114.2857; "
                      "n = 114.2857/40 = 2.857143", kind="hand"),
        Golden({"sigma_a": "50 MPa", "sigma_m": "-50 MPa", "s_e": "80 MPa", "sut": "200 MPa"},
               {"s_a": 200.0, "s_m": -200.0, "n": 4.0}, rel_tol=1e-9,
               source="hand, boundary r = -1: S_a = 80/(1 - (-1)(0.4 - 1)) = 80/0.4 = 200 MPa, S_m = -200 MPa = -Sut "
                      "(the (-Sut, Sut) end of the Eq. (6-53) line); n = 200/50 = 4", kind="hand"),
        Golden({"sigma_a": "10 MPa", "sigma_m": "-50 MPa", "s_e": "80 MPa", "sut": "200 MPa"}, raises="RangeError",
               source="hand: r = -0.2, |r| < 1 - S_e/Sut = 0.6, so the Eq. (6-53) denominator 1 - (1/r)(S_e/Sut - 1) "
                      "= 1 - 3 = -2 < 0 (unguarded it returned n = -4); the load line never meets the locus in "
                      "-Sut <= S_m <= 0: refused", kind="hand"),
        Golden({"sigma_a": "45 MPa", "sigma_m": "-50 MPa", "s_e": "80 MPa", "sut": "200 MPa"}, raises="RangeError",
               source="hand: r = -0.9 (0.6 <= |r| < 1): S_a = 80/(1 - 0.6/0.9) = 240 MPa, S_m = -266.7 MPa < -Sut "
                      "= -200 MPa: outside Eq. (6-53), refused", kind="hand"),
        Golden({"sigma_a": "10 MPa", "sigma_m": "10 MPa", "s_e": "250 MPa", "sut": "200 MPa"}, raises="InputError",
               source="S_e > Sut is not a real material (endurance limit below the ultimate strength): refused",
               kind="hand"),
    ],
)
def brittle_fatigue_smith_dolan(sigma_a, sigma_m, s_e, sut):
    sa, sm = sigma_a, sigma_m
    if sa == 0:
        if sm > 0:
            return {"s_a": 0.0, "s_m": sut, "n": sut / sm}
        raise RangeError("no alternating stress and non-tensile mean stress: no fatigue failure to assess",
                         fix="check static compressive strength S_uc instead")
    if sm > 0:
        r = sa / sm
        q = r * sut + s_e
        s_a = q / 2.0 * (-1.0 + math.sqrt(1.0 + 4.0 * r * sut * s_e / q ** 2))
        s_m = s_a / r
    elif sm == 0:
        s_a, s_m = s_e, 0.0
    else:
        r = sa / sm
        # The radial load line S_a = r S_m (r < 0) meets the Eq. (6-53) line inside -Sut <= S_m <= 0 only when
        # r <= -1 (at r = -1 exactly at (-Sut, Sut)). For -1 < r < 0 the intersection lies at S_m < -Sut, or, when
        # |r| < 1 - S_e/Sut, the denominator below is <= 0 and the "intersection" is a meaningless S_a < 0.
        denom = 1.0 - (1.0 / r) * (s_e / sut - 1.0)
        if r > -1.0 or denom <= 0.0:
            raise RangeError(f"the load line leaves the Eq. (6-53) domain -Sut <= S_m <= 0: |sigma_a/sigma_m| = "
                             f"{abs(r):.4g} < 1, so the cycle is mostly compressive and Shigley gives no fatigue "
                             "locus there",
                             fix="a compressive static check governs: compare the peak compression |sigma_m| + "
                                 "sigma_a with the compressive strength S_uc (n = S_uc/(|sigma_m| + sigma_a)), "
                                 "or use test data for this stress ratio")
        s_a = s_e / denom
        s_m = s_a / r
    return {"s_a": s_a, "s_m": s_m, "n": s_a / sa}


# --------------------------------------------------------------------------------------------------------
# 4) combined loading: von Mises alternating / midrange stresses
# --------------------------------------------------------------------------------------------------------
def _zero(name, desc):
    return Input(name, "MPa", desc, default=0.0, default_note="component absent")


def _one(name, desc):
    return Input(name, "1", desc, default=1.0, min=1, max=20, default_note="no notch at this location")


@calculator(
    id="combined_loading_fatigue_stresses",
    title="Combined bending + axial + torsion fatigue: von Mises alternating and midrange stresses",
    description="Equivalent von Mises alternating and midrange stresses for combined bending, axial and "
                "torsional fluctuating loads with their own fatigue notch factors (Shigley Eqs. 6-55, 6-56). "
                "Use the results with fluctuating_stress_safety_factors and a BENDING endurance limit (k_c = 1).",
    inputs=[
        _zero("sigma_bending_a", "nominal bending stress amplitude"),
        _zero("sigma_bending_m", "nominal bending midrange stress"),
        _zero("sigma_axial_a", "nominal axial stress amplitude"),
        _zero("sigma_axial_m", "nominal axial midrange stress"),
        _zero("tau_torsion_a", "nominal torsional shear stress amplitude"),
        _zero("tau_torsion_m", "nominal torsional shear midrange stress"),
        _one("kf_bending", "fatigue notch factor for bending"),
        _one("kf_axial", "fatigue notch factor for axial"),
        _one("kfs_torsion", "fatigue notch factor for torsion"),
    ],
    outputs=[Output("sigma_vm_a", "MPa", "von Mises alternating stress sigma'_a"),
             Output("sigma_vm_m", "MPa", "von Mises midrange stress sigma'_m"),
             Output("sigma_vm_max", "MPa", "largest von Mises stress over the cycle: the larger of the values at "
                    "the max-stress instant (m + a) and the min-stress instant (m - a) (first-cycle yield check)"),
             Output("sigma_vm_max_conservative", "MPa", "sigma'_a + sigma'_m (simpler, conservative yield check)"),
             Output("peak_at", "text", "cycle extreme where sigma_vm_max occurs: 'm + a' or 'm - a'")],
    formula=["sigma'_a = {[Kf_b sigma_b,a + Kf_ax sigma_ax,a/0.85]^2 + 3 [Kfs tau_a]^2}^(1/2)   (Eq. 6-55)",
             "sigma'_m = {[Kf_b sigma_b,m + Kf_ax sigma_ax,m]^2 + 3 [Kfs tau_m]^2}^(1/2)   (Eq. 6-56)",
             ("sigma'_max(+) = {[Kf_b (sigma_b,m + sigma_b,a) + Kf_ax (sigma_ax,m + sigma_ax,a)]^2 "
              "+ 3 [Kfs (tau_m + tau_a)]^2}^(1/2)   (Shigley p. 310; Eq. 7-15)",
              shig7("Sec. 7-4, Eq. (7-15), p. 358 (von Mises maximum stress for the yield check)")),
             "sigma'_max(-) = same with (m - a) for every component; sigma'_max = max(sigma'_max(+), "
             "sigma'_max(-))  (in-phase loading: von Mises^2 is convex in the cycle phase, so the peak is at an "
             "extreme; with a compressive midrange the (m - a) extreme governs)"],
    assumptions=["components in phase and at the same frequency", "the axial load factor 0.85 is applied by "
                 "dividing the alternating axial stress; use the bending endurance limit (k_c = 1)",
                 "von Mises (distortion energy) combination; ductile material",
                 "Shigley's peak formula adds midrange and alternating (tension-positive midrange); the (m - a) "
                 "extreme is the same rule applied to the other end of the cycle"],
    citations=[shig6("Sec. 6-14, Eqs. (6-55) and (6-56), pp. 309-310 (first-cycle yield: von Mises of the summed "
                     "alternating and midrange stresses, p. 310); Example 6-14")],
    confidence="high",
    tags=["fatigue", "combined loading", "von mises", "bending and torsion", "shaft", "equivalent stress",
          "alternating", "midrange"],
    golden=[
        Golden({"sigma_bending_a": "45.32 MPa", "tau_torsion_a": "16.26 MPa", "kf_bending": 2.07,
                "kfs_torsion": 1.72}, {"sigma_vm_a": 105.6, "sigma_vm_m": 0.0}, rel_tol=2e-3, abs_tol=1e-9,
               source="Shigley 8e Example 6-14(a): sigma_xa = 2.07*45.32 = 93.8 MPa, tau_xya = 1.72*16.26 = 28.0 MPa, "
                      "sigma'_a = (93.8^2 + 3*28^2)^0.5 = 105.6 MPa", kind="published"),
        Golden({"sigma_bending_m": "45.32 MPa", "tau_torsion_a": "9.484 MPa", "tau_torsion_m": "12.194 MPa",
                "kf_bending": 2.07, "kfs_torsion": 1.72}, {"sigma_vm_a": 28.2, "sigma_vm_m": 100.6}, rel_tol=3e-3,
               source="Shigley 8e Example 6-14(b): sigma'_a = (3*16.3^2)^0.5 = 28.2 MPa, "
                      "sigma'_m = (93.8^2 + 3*21^2)^0.5 = 100.6 MPa", kind="published"),
        Golden({"sigma_axial_a": "85 MPa"}, {"sigma_vm_a": 100.0, "sigma_vm_max": 85.0}, rel_tol=1e-9,
               source="hand: sigma'_a = 85/0.85 = 100 MPa; sigma'_max = 85 MPa (0.85 not applied to the peak)",
               kind="hand"),
        Golden({"sigma_axial_a": "50 MPa", "sigma_axial_m": "-100 MPa"},
               {"sigma_vm_a": 58.82352941, "sigma_vm_m": 100.0, "sigma_vm_max": 150.0,
                "sigma_vm_max_conservative": 158.8235294, "peak_at": "m - a"}, rel_tol=1e-9,
               source="hand: stress cycles between -100 + 50 = -50 and -100 - 50 = -150 MPa; peak von Mises = |-150| "
                      "= 150 MPa at (m - a) (the (m + a) value is only 50 MPa); sigma'_a = 50/0.85 = 58.8235, "
                      "sigma'_m = 100, sum = 158.8235 MPa", kind="hand"),
        Golden({"sigma_bending_a": "40 MPa", "sigma_bending_m": "-60 MPa", "tau_torsion_a": "10 MPa",
                "tau_torsion_m": "20 MPa"}, {"sigma_vm_max": 101.4889157, "peak_at": "m - a"}, rel_tol=1e-8,
               source="hand: (m + a): sigma = -20, tau = 30 -> (400 + 3*900)^0.5 = 3100^0.5 = 55.678; (m - a): "
                      "sigma = -100, tau = 10 -> (10000 + 3*100)^0.5 = 10300^0.5 = 101.4889 MPa (governs)",
               kind="hand"),
    ],
)
def combined_loading_fatigue_stresses(sigma_bending_a, sigma_bending_m, sigma_axial_a, sigma_axial_m,
                                      tau_torsion_a, tau_torsion_m, kf_bending, kf_axial, kfs_torsion):
    sa_n = kf_bending * sigma_bending_a + kf_axial * sigma_axial_a / 0.85
    sm_n = kf_bending * sigma_bending_m + kf_axial * sigma_axial_m
    ta, tm = kfs_torsion * tau_torsion_a, kfs_torsion * tau_torsion_m
    va = math.sqrt(sa_n ** 2 + 3 * ta ** 2)
    vm = math.sqrt(sm_n ** 2 + 3 * tm ** 2)
    # peak normal stress amplitude without the 0.85 axial fatigue factor (it is a strength correction, not a stress)
    s_amp = kf_bending * sigma_bending_a + kf_axial * sigma_axial_a
    v_plus = math.sqrt((sm_n + s_amp) ** 2 + 3 * (tm + ta) ** 2)     # max-stress instant (m + a)
    v_minus = math.sqrt((sm_n - s_amp) ** 2 + 3 * (tm - ta) ** 2)    # min-stress instant (m - a)
    vmax, at = (v_plus, "m + a") if v_plus >= v_minus else (v_minus, "m - a")
    return {"sigma_vm_a": va, "sigma_vm_m": vm, "sigma_vm_max": vmax, "sigma_vm_max_conservative": va + vm,
            "peak_at": at}


# --------------------------------------------------------------------------------------------------------
# 5) Kfm (Dowling's notch mean-stress factor)
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="notch_mean_stress_factor_kfm",
    title="Notch mean-stress factor Kfm with local yielding (Dowling method, Shigley Eq. 6-39)",
    description="Fatigue stress concentration factor to apply to the MEAN stress at a notch when the peak "
                "stress causes local yielding (elastic-perfectly-plastic model): Kfm = Kf, reduced value, or 0.",
    inputs=[
        Input("kf", "1", "fatigue notch factor Kf", min=1, max=20),
        Input("sigma_a_nominal", "MPa", "nominal stress amplitude sigma_ao", min=0),
        Input("sigma_m_nominal", "MPa", "nominal midrange stress sigma_mo"),
        Input("sy", "MPa", "yield strength", gt=0),
    ],
    outputs=[Output("kfm", "1", "mean-stress concentration factor Kfm", sig=4),
             Output("sigma_a_local", "MPa", "local amplitude Kf sigma_ao"),
             Output("sigma_m_local", "MPa", "local midrange Kfm sigma_mo"),
             Output("regime", "text", "elastic, local_yielding or reversed_yielding")],
    formula=["Kfm = Kf  if Kf |sigma_max,o| < Sy",
             "Kfm = (Sy - Kf sigma_ao)/|sigma_mo|  if Kf |sigma_max,o| > Sy",
             "Kfm = 0  if Kf |sigma_max,o - sigma_min,o| > 2 Sy   (Eq. 6-39)"],
    assumptions=["ductile material with a pronounced yield point, elastic-perfectly plastic",
                 "|sigma_max,o| = |sigma_mo| + sigma_ao; the local amplitude is Kf sigma_ao",
                 "Shigley's own recommendation is to avoid notch yielding, or conservatively use Kfm = 1"],
    citations=[shig6("Sec. 6-11, Eq. (6-39), p. 294 (method of Dowling)")],
    confidence="high",
    tags=["fatigue", "notch", "mean stress", "kfm", "local yielding", "dowling", "stress concentration"],
    golden=[
        Golden({"kf": 2, "sigma_a_nominal": "100 MPa", "sigma_m_nominal": "50 MPa", "sy": "400 MPa"},
               {"kfm": 2.0, "sigma_m_local": 100.0, "regime": "elastic"}, rel_tol=1e-9,
               source="hand: Kf*|sigma_max| = 2*150 = 300 < 400 -> Kfm = Kf = 2; local mean = 2*50 = 100 MPa",
               kind="hand"),
        Golden({"kf": 2, "sigma_a_nominal": "100 MPa", "sigma_m_nominal": "200 MPa", "sy": "400 MPa"},
               {"kfm": 1.0, "sigma_m_local": 200.0, "regime": "local_yielding"}, rel_tol=1e-9,
               source="hand: 2*300 = 600 > 400 and 2*200 = 400 < 800 -> Kfm = (400 - 2*100)/200 = 1.0", kind="hand"),
        Golden({"kf": 3, "sigma_a_nominal": "300 MPa", "sigma_m_nominal": "100 MPa", "sy": "400 MPa"},
               {"kfm": 0.0, "regime": "reversed_yielding"}, abs_tol=1e-12,
               source="hand: Kf*range = 3*600 = 1800 > 2*400 = 800 -> Kfm = 0", kind="hand"),
    ],
)
def notch_mean_stress_factor_kfm(kf, sigma_a_nominal, sigma_m_nominal, sy):
    sa, sm = sigma_a_nominal, sigma_m_nominal
    smax = abs(sm) + sa
    if kf * 2.0 * sa > 2.0 * sy:
        kfm, regime = 0.0, "reversed_yielding"
    elif kf * smax < sy or sm == 0:
        kfm, regime = kf, "elastic" if kf * smax < sy else "local_yielding"
    else:
        kfm, regime = (sy - kf * sa) / abs(sm), "local_yielding"
    return {"kfm": kfm, "sigma_a_local": kf * sa, "sigma_m_local": kfm * sm, "regime": regime}
