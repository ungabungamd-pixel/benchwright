"""Tolerance analysis: statistical stack-up with unequal tolerances (worst case, RSS, Bender MRSS, contributions)
and process capability (Cp, Cpk, expected out-of-spec ppm)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, cite

from ._refs import BENDER1962, FISCHER2, MONTGOMERY_RUNGER6, MONTGOMERY_SQC7

_WC = cite(FISCHER2, "worst-case tolerance analysis (sum of the tolerance ranges of a 1-D loop)")
_RSS = cite(FISCHER2, "statistical (RSS) tolerance analysis; converting unequal bilateral tolerances to mean "
                      "dimensions with equal bilateral tolerances")
_VAR = cite(MONTGOMERY_RUNGER6, "Sec. 5-4 (linear functions of independent random variables: variances add)")
_BENDER = cite(BENDER1962, "inflation factor 1.5 applied to the RSS tolerance")


@calculator(
    id="tolerance_stack_statistical",
    title="Tolerance stack-up, unequal +/- tolerances: worst case, RSS, MRSS, sigma, contributions",
    description="1-D tolerance loop (gap analysis) with unequal bilateral tolerances: each dimension is converted "
                "to its mean (mid-limit) value with an equal +/- half range. Gives nominal and mean gap, worst-case "
                "limits, RSS (statistical) limits, Bender's modified RSS (1.5 x RSS, capped at worst case), the "
                "standard deviation of the gap and each dimension's percent contribution to the variance. "
                "(machine_elements.tolerance_stackup is the simple symmetric version.)",
    inputs=[Input("nominals", "mm", "nominal value of each dimension in the loop", many=True, min_items=1,
                  max_items=200, min=0, aliases=("dimensions",)),
            Input("directions", "1", "+1 if the dimension adds to the gap, -1 if it subtracts (same order)",
                  many=True, min_items=1, max_items=200, min=-1, max=1, aliases=("signs",)),
            Input("tol_plus", "mm", "upper tolerance (+) of each dimension, as a magnitude", many=True, min_items=1,
                  max_items=200, min=0, aliases=("upper", "plus")),
            Input("tol_minus", "mm", "lower tolerance (-) magnitude of each dimension (omit = same as tol_plus)",
                  many=True, min_items=1, max_items=200, min=0, optional=True, aliases=("lower", "minus")),
            Input("tolerance_sigma", "1", "how many standard deviations each half-tolerance represents",
                  default=3.0, default_note="each tolerance taken as +/-3 sigma (Cp = 1), the usual RSS assumption",
                  gt=0, max=10)],
    outputs=[Output("nominal_gap", "mm", "gap from nominal values sum(d_i*x_i)"),
             Output("mean_gap", "mm", "gap from mean (mid-limit) values"),
             Output("worst_case_tolerance", "mm", "worst-case half range sum(half_i)"),
             Output("worst_case_min", "mm", "minimum gap, worst case"),
             Output("worst_case_max", "mm", "maximum gap, worst case"),
             Output("rss_tolerance", "mm", "RSS half range sqrt(sum(half_i^2))"),
             Output("rss_min", "mm", "minimum gap, RSS"), Output("rss_max", "mm", "maximum gap, RSS"),
             Output("mrss_tolerance", "mm", "modified RSS half range min(1.5*RSS, WC) (Bender)"),
             Output("gap_sigma", "mm", "standard deviation of the gap RSS/tolerance_sigma"),
             Output("contributions_percent", "%", "share of each dimension in the gap variance", many=True)],
    formula=[("mean_i = x_i + (t+_i - t-_i)/2;  half_i = (t+_i + t-_i)/2", _RSS),
             ("WC: gap = sum(d_i*mean_i) +/- sum(half_i)", _WC),
             ("RSS: gap = sum(d_i*mean_i) +/- sqrt(sum(half_i^2))", _VAR),
             ("MRSS = min(1.5 * RSS, WC)", _BENDER),
             "sigma_gap = RSS / tolerance_sigma;  contribution_i = half_i^2 / sum(half^2) * 100 %"],
    assumptions=["1-D loop, sensitivities +/-1", "RSS: independent, normally distributed, centred dimensions whose "
                 "half tolerances are the same multiple of sigma", "worst case: every part at its limit"],
    citations=[_WC, _RSS, _VAR, _BENDER],
    confidence="high",
    tags=["tolerance stack", "stack-up", "stackup", "worst case", "rss", "mrss", "statistical tolerance",
          "gap analysis", "assembly", "unequal tolerance", "six sigma", "contribution"],
    constraints=[Constraint("lists have the same length",
                            lambda v: len(v["nominals"]) == len(v["directions"]) == len(v["tol_plus"])
                            and (v["tol_minus"] is None or len(v["tol_minus"]) == len(v["nominals"])),
                            fix="give one direction, tol_plus (and tol_minus) per nominal"),
                 Constraint("directions are +1 or -1", lambda v: all(d in (-1.0, 1.0) for d in v["directions"]),
                            fix="use +1 (adds to the gap) or -1 (subtracts)")],
    golden=[
        Golden({"nominals": ["50 mm", "20 mm", "29.5 mm"], "directions": [1, -1, -1],
                "tol_plus": ["0.1 mm", "0.05 mm", "0.05 mm"]},
               {"nominal_gap": 0.5, "mean_gap": 0.5, "worst_case_min": 0.3, "worst_case_max": 0.7,
                "rss_tolerance": 0.122474487, "mrss_tolerance": 0.183711731, "gap_sigma": 0.040824829,
                "contributions_percent": [66.666666667, 16.666666667, 16.666666667]}, rel_tol=1e-8, abs_tol=1e-12,
               source="hand: gap = 50 - 20 - 29.5 = 0.5; WC = 0.2 -> 0.3..0.7; RSS = sqrt(0.01 + 0.0025 + 0.0025) "
                      "= 0.1224745; MRSS = 1.5*0.1224745 = 0.1837117; sigma = 0.1224745/3 = 0.0408248; shares "
                      "0.01/0.015 = 66.67 %, 16.67 %, 16.67 %", kind="hand"),
        Golden({"nominals": ["40 mm", "39.6 mm"], "directions": [1, -1], "tol_plus": ["0.2 mm", "0 mm"],
                "tol_minus": ["0 mm", "0.1 mm"]},
               {"nominal_gap": 0.4, "mean_gap": 0.55, "worst_case_min": 0.4, "worst_case_max": 0.7,
                "rss_tolerance": 0.111803399, "rss_min": 0.438196601, "rss_max": 0.661803399}, rel_tol=1e-8,
               source="hand: housing 40 +0.2/-0 (mean 40.1, half 0.1), part 39.6 +0/-0.1 (mean 39.55, half 0.05); "
                      "mean gap = 0.55; WC = 0.15 -> 0.40..0.70 (= 40 - 39.6 and 40.2 - 39.5); "
                      "RSS = sqrt(0.01 + 0.0025) = 0.1118034", kind="hand"),
    ],
)
def tolerance_stack_statistical(nominals, directions, tol_plus, tol_minus, tolerance_sigma):
    if tol_minus is None:
        tol_minus = list(tol_plus)
    means = [x + (tp - tm) / 2.0 for x, tp, tm in zip(nominals, tol_plus, tol_minus)]
    halves = [(tp + tm) / 2.0 for tp, tm in zip(tol_plus, tol_minus)]
    nominal = sum(d * x for d, x in zip(directions, nominals))
    mean = sum(d * m for d, m in zip(directions, means))
    wc = sum(halves)
    ss = sum(h * h for h in halves)
    rss = math.sqrt(ss)
    contrib = [h * h / ss * 100.0 if ss > 0 else 0.0 for h in halves]
    warnings = []
    if len(nominals) < 4:
        warnings.append("fewer than 4 dimensions in the loop: the RSS (normal) approximation is optimistic; "
                        "prefer worst case or MRSS")
    return {"nominal_gap": nominal, "mean_gap": mean, "worst_case_tolerance": wc, "worst_case_min": mean - wc,
            "worst_case_max": mean + wc, "rss_tolerance": rss, "rss_min": mean - rss, "rss_max": mean + rss,
            "mrss_tolerance": min(1.5 * rss, wc), "gap_sigma": rss / tolerance_sigma,
            "contributions_percent": contrib, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
_CAP = cite(MONTGOMERY_SQC7, "Sec. 8.3 (process capability ratios Cp, Cpk, one-sided Cpu, Cpl)")


@calculator(
    id="process_capability",
    title="Process capability Cp, Cpk and expected out-of-spec ppm (normal distribution)",
    description="Capability of a process (or of a tolerance-stack gap) with mean mu and standard deviation sigma "
                "against lower and upper specification limits: Cp = (USL - LSL)/(6 sigma), Cpk = min(Cpu, Cpl), "
                "expected fraction outside each limit for a normal distribution, yield and sigma level. Give all "
                "values as plain numbers in the same unit.",
    inputs=[Input("mean", "1", "process mean mu (plain number, same unit as the limits)", aliases=("mu",)),
            Input("std_dev", "1", "process standard deviation sigma", gt=0, aliases=("sigma", "sd")),
            Input("lsl", "1", "lower specification limit", aliases=("lower_limit",)),
            Input("usl", "1", "upper specification limit", aliases=("upper_limit",))],
    outputs=[Output("cp", "1", "potential capability Cp"), Output("cpk", "1", "actual capability Cpk"),
             Output("cpu", "1", "upper capability (USL - mu)/(3 sigma)"),
             Output("cpl", "1", "lower capability (mu - LSL)/(3 sigma)"),
             Output("ppm_below", "ppm", "expected parts per million below LSL"),
             Output("ppm_above", "ppm", "expected parts per million above USL"),
             Output("ppm_total", "ppm", "expected total out of specification"),
             Output("yield_percent", "%", "expected fraction within specification"),
             Output("sigma_level", "1", "distance to the nearest limit in sigmas (3*Cpk)")],
    formula=[("Cp = (USL - LSL)/(6*sigma);  Cpu = (USL - mu)/(3*sigma);  Cpl = (mu - LSL)/(3*sigma);  "
              "Cpk = min(Cpu, Cpl)", _CAP),
             ("p_below = Phi((LSL - mu)/sigma);  p_above = 1 - Phi((USL - mu)/sigma);  "
              "Phi(z) = erfc(-z/sqrt(2))/2", cite(MONTGOMERY_RUNGER6, "Sec. 4-6 (normal distribution, "
                                                                     "standardising Z = (X - mu)/sigma)"))],
    assumptions=["normally distributed, stable (in-control) process", "sigma estimated from enough data"],
    citations=[_CAP],
    confidence="high",
    tags=["cpk", "cp", "process capability", "ppm", "yield", "six sigma", "spc", "quality", "defect rate"],
    constraints=[Constraint("usl > lsl", lambda v: v["usl"] > v["lsl"], fix="the upper limit must exceed the lower")],
    golden=[
        Golden({"mean": 10.0, "std_dev": 0.01, "lsl": 9.97, "usl": 10.03},
               {"cp": 1.0, "cpk": 1.0, "ppm_total": 2699.796063}, rel_tol=1e-6,
               source="hand: Cp = 0.06/0.06 = 1; Cpk = 0.03/0.03 = 1; P(|Z| > 3) = erfc(3/sqrt(2)) = 0.0026998 "
                      "-> 2699.8 ppm (standard normal table: 0.00135 per tail)", kind="hand"),
        Golden({"mean": 10.01, "std_dev": 0.01, "lsl": 9.97, "usl": 10.03},
               {"cpu": 0.666666667, "cpl": 1.333333333, "cpk": 0.666666667, "ppm_above": 22750.13195,
                "ppm_below": 31.67124183}, rel_tol=1e-6,
               source="hand: Cpu = 0.02/0.03 = 0.6667, Cpl = 0.04/0.03 = 1.3333; above: z = 2 -> 0.5*erfc(2/sqrt2) "
                      "= 0.0227501 (22750 ppm); below: z = 4 -> 0.5*erfc(4/sqrt2) = 3.1671e-5 (31.7 ppm)",
               kind="hand"),
    ],
)
def process_capability(mean, std_dev, lsl, usl):
    cpu = (usl - mean) / (3.0 * std_dev)
    cpl = (mean - lsl) / (3.0 * std_dev)
    p_below = 0.5 * math.erfc((mean - lsl) / (std_dev * math.sqrt(2.0)))
    p_above = 0.5 * math.erfc((usl - mean) / (std_dev * math.sqrt(2.0)))
    cpk = min(cpu, cpl)
    warnings = []
    if not lsl <= mean <= usl:
        warnings.append("the mean lies outside the specification limits")
    return {"cp": (usl - lsl) / (6.0 * std_dev), "cpk": cpk, "cpu": cpu, "cpl": cpl, "ppm_below": p_below * 1e6,
            "ppm_above": p_above * 1e6, "ppm_total": (p_below + p_above) * 1e6,
            "yield_percent": (1.0 - p_below - p_above) * 100.0, "sigma_level": 3.0 * cpk, "_warnings": warnings}
