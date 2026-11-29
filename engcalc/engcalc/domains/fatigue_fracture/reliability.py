"""Reliability-based safety factors: stress-strength interference (normal-normal, lognormal-lognormal) and the
mean design factor needed for a reliability goal (Shigley 8e Eqs. 5-43 and 5-45 / 6-88).
"""
from __future__ import annotations

import math
from statistics import NormalDist

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._refs import SHIGLEY8, cite, shig6

INTERFERENCE = cite(SHIGLEY8, "Ch. 5, interference of strength and stress: normal-normal case and lognormal-"
                              "lognormal Eq. (5-43), p. 242 (as cited and applied in Ch. 6, Examples 6-19 and 6-20)")


def _pf(z: float) -> float:
    """Phi(z) without cancellation for very negative z."""
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


@calculator(
    id="stress_strength_interference",
    title="Reliability from stress-strength interference (normal or lognormal distributions)",
    description="Probability of failure and reliability when a random strength S meets a random stress sigma: "
                "normal-normal or lognormal-lognormal interference. Give each distribution's mean and either its "
                "standard deviation or its coefficient of variation (COV).",
    inputs=[
        Input("distribution", description="distribution of both strength and stress",
              choices={"normal": "both normal", "lognormal": "both lognormal (Shigley's usual choice)"}),
        Input("strength_mean", "MPa", "mean strength", gt=0),
        Input("strength_sd", "MPa", "strength standard deviation", optional=True, min=0),
        Input("strength_cov", "1", "strength coefficient of variation", optional=True, min=0, max=2),
        Input("stress_mean", "MPa", "mean stress", gt=0),
        Input("stress_sd", "MPa", "stress standard deviation", optional=True, min=0),
        Input("stress_cov", "1", "stress coefficient of variation", optional=True, min=0, max=2),
    ],
    outputs=[Output("z", "1", "standard normal variate z (negative when reliable; p_f = Phi(z))", sig=5),
             Output("reliability", "1", "reliability R = 1 - p_f", sig=10),
             Output("probability_of_failure", "1", "probability of failure p_f", sig=5),
             Output("mean_safety_factor", "1", "mean strength / mean stress", sig=4)],
    formula=["normal: z = -(mu_S - mu_sigma) / sqrt(sd_S^2 + sd_sigma^2)",
             "lognormal: z = -ln[(mu_S/mu_sigma) sqrt((1 + C_sigma^2)/(1 + C_S^2))] / sqrt(ln[(1 + C_S^2)(1 + "
             "C_sigma^2)])   (Eq. 5-43)",
             "p_f = Phi(z);  R = 1 - p_f"],
    assumptions=["strength and stress statistically independent", "the chosen distribution type fits both "
                 "variables; tail probabilities are very sensitive to that choice"],
    constraints=[Constraint.exactly(1, ["strength_sd", "strength_cov"]),
                 Constraint.exactly(1, ["stress_sd", "stress_cov"])],
    citations=[INTERFERENCE],
    confidence="high",
    tags=["reliability", "stress strength interference", "probability of failure", "safety factor", "lognormal",
          "normal distribution", "stochastic", "design factor"],
    golden=[
        Golden({"distribution": "lognormal", "strength_mean": "31.4 ksi", "strength_cov": 0.195,
                "stress_mean": "10.56 ksi", "stress_cov": 0.156}, {"z": -4.37}, rel_tol=2e-3,
               source="Shigley 8e Example 6-19(a): z = -4.37 (S_e = 31.4 LN(1, 0.195), sigma = 10.56 LN(1, 0.156))",
               kind="published"),
        Golden({"distribution": "lognormal", "strength_mean": "28.9 ksi", "strength_cov": 0.134,
                "stress_mean": "14.5 ksi", "stress_cov": 0.121}, {"z": -3.83, "probability_of_failure": 0.000065},
               tol={"probability_of_failure": 1.5e-2}, rel_tol=2e-3,
               source="Shigley 8e Example 6-20: z = -3.83, p_f = 0.000065 (fatigue)", kind="published"),
        Golden({"distribution": "lognormal", "strength_mean": "56 ksi", "strength_cov": 0.077,
                "stress_mean": "26.04 ksi", "stress_cov": 0.121}, {"z": -5.39}, rel_tol=2e-3,
               source="Shigley 8e Example 6-20: first-cycle yield, z = -5.39", kind="published"),
        Golden({"distribution": "normal", "strength_mean": "500 MPa", "strength_sd": "40 MPa",
                "stress_mean": "350 MPa", "stress_sd": "30 MPa"},
               {"z": -3.0, "probability_of_failure": 0.001349898}, rel_tol=1e-6,
               source="hand: z = -(500 - 350)/sqrt(40^2 + 30^2) = -150/50 = -3; Phi(-3) = 0.001349898", kind="hand"),
        Golden({"distribution": "normal", "strength_mean": "500 MPa", "stress_mean": "350 MPa", "stress_sd": "30 MPa"},
               raises="InputError", source="strength scatter missing", kind="hand"),
    ],
)
def stress_strength_interference(distribution, strength_mean, strength_sd, strength_cov, stress_mean, stress_sd,
                                 stress_cov):
    if distribution == "normal":
        ss = strength_sd if strength_sd is not None else strength_cov * strength_mean
        sg = stress_sd if stress_sd is not None else stress_cov * stress_mean
        den = math.sqrt(ss * ss + sg * sg)
        if den == 0:
            raise RangeError("both distributions have zero scatter", fix="give a standard deviation or COV > 0")
        z = -(strength_mean - stress_mean) / den
    else:
        cs = strength_cov if strength_cov is not None else strength_sd / strength_mean
        cg = stress_cov if stress_cov is not None else stress_sd / stress_mean
        den = math.sqrt(math.log((1 + cs * cs) * (1 + cg * cg)))
        if den == 0:
            raise RangeError("both distributions have zero scatter", fix="give a standard deviation or COV > 0")
        z = -math.log(strength_mean / stress_mean * math.sqrt((1 + cg * cg) / (1 + cs * cs))) / den
    pf = _pf(z)
    return {"z": z, "reliability": 1.0 - pf, "probability_of_failure": pf,
            "mean_safety_factor": strength_mean / stress_mean}


@calculator(
    id="reliability_design_factor",
    title="Mean design factor for a reliability goal (lognormal strength and stress)",
    description="Mean design (safety) factor n = mu_S/mu_sigma needed to reach a target reliability when "
                "strength and stress are lognormal with given coefficients of variation (Shigley Eq. 5-45 / 6-88). "
                "Turns a reliability goal plus scatter into a safety factor.",
    inputs=[Input("reliability", "%", "target reliability", gt=50, lt=100,
                  fix="pass the reliability in percent, e.g. '99.9 %'"),
            Input("cov_strength", "1", "coefficient of variation of the strength", min=0, max=1),
            Input("cov_stress", "1", "coefficient of variation of the stress", min=0, max=1)],
    outputs=[Output("z", "1", "standard normal variate z = -Phi^-1(R)", sig=5),
             Output("cov_n", "1", "COV of the design factor C_n", sig=4),
             Output("design_factor", "1", "required mean design factor n", sig=4)],
    formula=["C_n = sqrt((C_S^2 + C_sigma^2) / (1 + C_sigma^2))",
             "n = exp[-z sqrt(ln(1 + C_n^2)) + ln sqrt(1 + C_n^2)]   (Eq. 6-88 = Eq. 5-45)"],
    assumptions=["strength and stress lognormal and independent", "COVs represent all significant scatter "
                 "(material, geometry, loads)"],
    constraints=[Constraint("some scatter", lambda v: v["cov_strength"] > 0 or v["cov_stress"] > 0,
                            fix="at least one COV must be > 0")],
    citations=[shig6("Sec. 6-17, Eq. (6-88) and Example 6-21, pp. 334-335"), INTERFERENCE],
    confidence="high",
    tags=["reliability", "design factor", "safety factor", "lognormal", "coefficient of variation",
          "probabilistic design", "stochastic"],
    golden=[
        Golden({"reliability": "99.995 %", "cov_strength": 0.195, "cov_stress": 0.156},
               {"z": -3.891, "cov_n": 0.2467, "design_factor": 2.65}, rel_tol=2e-3,
               source="Shigley 8e Example 6-21: R = 0.99995 -> z = -3.891, C_n = 0.2467, n = 2.65", kind="published"),
        Golden({"reliability": "99.9 %", "cov_strength": 0.0753, "cov_stress": 0.082},
               {"cov_n": 0.1109563, "design_factor": 1.416162}, rel_tol=1e-5,
               source="hand: C_n = sqrt((0.0753^2 + 0.082^2)/(1 + 0.082^2)) = 0.1109563; z = -3.090232; "
                      "n = exp(3.090232*0.1106171 + 0.0061181) = 1.416162", kind="hand"),
        Golden({"reliability": "99 %", "cov_strength": 0, "cov_stress": 0}, raises="InputError",
               source="no scatter: design factor undefined", kind="hand"),
    ],
)
def reliability_design_factor(reliability, cov_strength, cov_stress):
    z = -NormalDist().inv_cdf(reliability / 100.0)
    cn = math.sqrt((cov_strength ** 2 + cov_stress ** 2) / (1 + cov_stress ** 2))
    n = math.exp(-z * math.sqrt(math.log(1 + cn * cn)) + math.log(math.sqrt(1 + cn * cn)))
    return {"z": z, "cov_n": cn, "design_factor": n}
