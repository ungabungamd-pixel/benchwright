"""Heat exchangers: log-mean temperature difference (with the one-shell-pass correction factor), effectiveness-NTU
relations (both directions), rating of an exchanger of known UA, UA / area sizing, and the overall heat transfer
coefficient of a tube wall with fouling."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._helpers import CENGEL5, INC7, bisect

C_LMTD = cite(INC7, "Sec. 11.3, Eqs. 11.14-11.18 (q = U A dT_lm; parallel and counterflow end differences); "
                    "Sec. 11.3.4 and Fig. 11.10 (correction factor F); Example 11.1")
C_LMTD_SPECIAL = cite(INC7, "Sec. 11.3.3 (special operating conditions: condensing hot fluid, evaporating cold "
                            "fluid, the LMTD still applies) and Sec. 11.3.4 (F = 1 when the temperature change of "
                            "one fluid is negligible, P or R = 0)")
C_BOWMAN = cite("R. A. Bowman, A. C. Mueller, W. M. Nagle, Mean temperature difference in design, Trans. ASME 62, "
                "283-294 (1940)", "closed-form F for one shell pass and 2, 4, ... tube passes")
C_NTU = cite(INC7, "Sec. 11.4, Eqs. 11.19-11.25 (q = eps C_min (Th,i - Tc,i), NTU = UA/C_min, Cr = C_min/C_max); "
                   "Table 11.3 (eps-NTU relations, Eqs. 11.28a-11.35a)")
C_OVERALL_U = cite(INC7, "Sec. 11.2, Eqs. 11.1-11.5 (overall heat transfer coefficient with fouling factors); "
                         "Table 11.1 (fouling factors)")

_ARR = {
    "counterflow": "counterflow (Table 11.3, Eqs. 11.29a/b)",
    "parallel": "parallel flow / co-current (Eq. 11.28a)",
    "shell_and_tube": "shell-and-tube, n shell passes, 2n, 4n, ... tube passes (Eqs. 11.30a, 11.31a)",
    "crossflow_both_unmixed": "single-pass cross flow, both fluids unmixed (approximate Eq. 11.32)",
    "crossflow_cmax_mixed": "single-pass cross flow, C_max mixed, C_min unmixed (Eq. 11.33a)",
    "crossflow_cmin_mixed": "single-pass cross flow, C_min mixed, C_max unmixed (Eq. 11.34a)",
}


def effectiveness(arr: str, ntu: float, cr: float, shells: int = 1) -> float:
    """eps(NTU, Cr) per Incropera 7e Table 11.3."""
    if ntu <= 0:
        return 0.0
    if cr < 1e-12:
        return -math.expm1(-ntu)                                     # Eq. 11.35a, all exchangers
    if arr == "counterflow":
        if abs(1.0 - cr) < 1e-9:
            return ntu / (1.0 + ntu)
        x = -ntu * (1.0 - cr)
        return -math.expm1(x) / ((1.0 - cr) - cr * math.expm1(x))
    if arr == "parallel":
        return -math.expm1(-ntu * (1.0 + cr)) / (1.0 + cr)
    if arr == "shell_and_tube":
        n1 = ntu / shells
        s = math.sqrt(1.0 + cr * cr)
        em1 = math.expm1(-n1 * s)                       # e - 1, accurate for small NTU
        e1 = 2.0 / (1.0 + cr + s * (2.0 + em1) / (-em1))
        if shells == 1:
            return e1
        if abs(1.0 - cr) < 1e-9:
            return shells * e1 / (1.0 + (shells - 1) * e1)
        a = ((1.0 - e1 * cr) / (1.0 - e1)) ** shells
        return (a - 1.0) / (a - cr)
    if arr == "crossflow_both_unmixed":
        return 1.0 - math.exp((1.0 / cr) * ntu ** 0.22 * (math.exp(-cr * ntu ** 0.78) - 1.0))
    if arr == "crossflow_cmax_mixed":
        return (1.0 / cr) * (1.0 - math.exp(-cr * (1.0 - math.exp(-ntu))))
    return 1.0 - math.exp(-(1.0 / cr) * (1.0 - math.exp(-cr * ntu)))


# =================================================================================================
@calculator(
    id="lmtd",
    title="Log-mean temperature difference of a heat exchanger (counter, parallel, shell-and-tube F)",
    description="LMTD from the four terminal temperatures for counterflow or parallel flow; for a shell-and-tube "
                "exchanger with one shell pass (2, 4, ... tube passes) also the correction factor F and F*LMTD. "
                "Condensers (hot side isothermal, t_hot_in = t_hot_out) and evaporators / boilers (cold side "
                "isothermal) are accepted, with F = 1.",
    inputs=[Input("t_hot_in", "K", "hot fluid inlet temperature"),
            Input("t_hot_out", "K", "hot fluid outlet temperature"),
            Input("t_cold_in", "K", "cold fluid inlet temperature"),
            Input("t_cold_out", "K", "cold fluid outlet temperature"),
            Input("arrangement", description="flow arrangement", choices={
                "counterflow": "true counterflow",
                "parallel": "parallel flow (co-current)",
                "shell_and_tube_1_shell": "one shell pass, 2/4/... tube passes: LMTD of the counterflow "
                                          "arrangement times F (Bowman)"},
                default="counterflow", default_note="counterflow is the reference arrangement")],
    outputs=[Output("lmtd", "delta_K", "log-mean temperature difference (counterflow-based for shell-and-tube)"),
             Output("dt1", "delta_K", "terminal difference 1 (counter: Th,i - Tc,o; parallel: Th,i - Tc,i)"),
             Output("dt2", "delta_K", "terminal difference 2 (counter: Th,o - Tc,i; parallel: Th,o - Tc,o)"),
             Output("f_correction", "1", "correction factor F (1 for counter/parallel, and whenever one stream is "
                                         "isothermal)"),
             Output("effective_dt", "delta_K", "F * LMTD to use in q = U A F dT_lm")],
    formula=["dT_lm = (dT1 - dT2) / ln(dT1/dT2)  (dT1 = dT2: dT_lm = dT1)",
             ("F = [sqrt(R^2+1)/(R-1)] ln[(1-P)/(1-PR)] / ln{[2 - P(R+1-sqrt(R^2+1))]/[2 - P(R+1+sqrt(R^2+1))]}, "
              "R = (Th,i - Th,o)/(Tc,o - Tc,i), P = (Tc,o - Tc,i)/(Th,i - Tc,i)", C_BOWMAN),
             "F = 1 if one stream is isothermal (R = 0 or P = 0)"],
    assumptions=["steady state", "constant specific heats and U", "no heat loss to surroundings",
                 "no phase change unless isothermal: a condensing hot stream (t_hot_in = t_hot_out) or a boiling "
                 "cold stream (t_cold_in = t_cold_out) is allowed; then F = 1 for every arrangement (Incropera "
                 "Sec. 11.3.3-11.3.4)"],
    citations=[C_LMTD, C_LMTD_SPECIAL],
    constraints=[Constraint("t_hot_in >= t_hot_out and t_cold_out >= t_cold_in",
                            lambda v: v["t_hot_in"] >= v["t_hot_out"] and v["t_cold_out"] >= v["t_cold_in"],
                            fix="the hot stream must cool or stay at constant temperature (condensing vapour: "
                                "t_hot_out = t_hot_in) and the cold stream must warm or stay at constant temperature "
                                "(boiling liquid: t_cold_out = t_cold_in); check that inlet/outlet or hot/cold were "
                                "not swapped")],
    confidence="high",
    tags=["lmtd", "log mean temperature difference", "heat exchanger", "counterflow", "parallel flow",
          "shell and tube", "correction factor"],
    golden=[
        Golden({"t_hot_in": "100 degC", "t_hot_out": "60 degC", "t_cold_in": "30 degC", "t_cold_out": "40.2 degC"},
               {"lmtd": 43.2}, rel_tol=2e-4,
               source="Incropera 7e Example 11.1 (oil 100 -> 60 degC, water 30 -> 40.2 degC, counterflow): "
                      "dT_lm = 43.2 degC", kind="published"),
        Golden({"t_hot_in": "100 degC", "t_hot_out": "60 degC", "t_cold_in": "30 degC", "t_cold_out": "40.2 degC",
                "arrangement": "parallel"}, {"lmtd": 39.752511, "dt1": 70.0, "dt2": 19.8}, rel_tol=1e-6,
               source="hand: dT1 = 100 - 30 = 70, dT2 = 60 - 40.2 = 19.8; LMTD = 50.2/ln(70/19.8) = 50.2/1.2628577 = "
                      "39.75251 K", kind="hand"),
        Golden({"t_hot_in": "100 degC", "t_hot_out": "60 degC", "t_cold_in": "30 degC", "t_cold_out": "40.2 degC",
                "arrangement": "shell_and_tube_1_shell"},
               {"f_correction": 0.96147707, "effective_dt": 41.536203}, rel_tol=1e-6,
               source="hand (Bowman): R = 40/10.2 = 3.9215686, P = 10.2/70 = 0.1457143; F = 0.9614771; F*LMTD = "
                      "0.9614771*43.200409 = 41.536203 K", kind="hand"),
        Golden({"t_hot_in": "100 degC", "t_hot_out": "70 degC", "t_cold_in": "30 degC", "t_cold_out": "60 degC",
                "arrangement": "shell_and_tube_1_shell"}, {"f_correction": 0.89794485, "lmtd": 40.0},
               rel_tol=1e-6,
               source="hand (Bowman, R = 1 limit): P = 30/70; F = (sqrt2 P/(1-P))/ln{[2 - P(2 - sqrt2)]/[2 - P(2 + "
                      "sqrt2)]} = 0.8979448; equal end differences -> LMTD = 40 K", kind="hand"),
        Golden({"t_hot_in": "100 degC", "t_hot_out": "60 degC", "t_cold_in": "30 degC", "t_cold_out": "70 degC",
                "arrangement": "parallel"}, raises="RangeError",
               source="parallel flow cannot heat the cold outlet above the hot outlet (temperature cross) -> refused",
               kind="hand"),
        Golden({"t_hot_in": "100 degC", "t_hot_out": "100 degC", "t_cold_in": "20 degC", "t_cold_out": "60 degC",
                "arrangement": "shell_and_tube_1_shell"},
               {"lmtd": 57.707802, "dt1": 40.0, "dt2": 80.0, "f_correction": 1.0, "effective_dt": 57.707802},
               rel_tol=1e-7,
               source="hand (condenser, steam condensing at 100 degC, water 20 -> 60 degC): dT1 = 100 - 60 = 40, dT2 "
                      "= 100 - 20 = 80; LMTD = (40 - 80)/ln(40/80) = 40/ln 2 = 57.70780 K; R = 0 -> F = 1 "
                      "(Incropera 7e Sec. 11.3.4)", kind="hand"),
        Golden({"t_hot_in": "150 degC", "t_hot_out": "90 degC", "t_cold_in": "40 degC", "t_cold_out": "40 degC"},
               {"lmtd": 76.097964, "dt1": 110.0, "dt2": 50.0, "f_correction": 1.0}, rel_tol=1e-7,
               source="hand (evaporator, cold side boiling at 40 degC): dT1 = 150 - 40 = 110, dT2 = 90 - 40 = 50; "
                      "LMTD = 60/ln(110/50) = 60/ln 2.2 = 76.09796 K", kind="hand"),
        Golden({"t_hot_in": "150 degC", "t_hot_out": "90 degC", "t_cold_in": "40 degC", "t_cold_out": "40 degC",
                "arrangement": "shell_and_tube_1_shell"}, {"f_correction": 1.0, "effective_dt": 76.097964},
               rel_tol=1e-7, source="hand: P = 0 (cold side isothermal) -> F = 1 (Incropera 7e Sec. 11.3.4); "
                                    "F*LMTD = 76.09796 K", kind="hand"),
        Golden({"t_hot_in": "120 degC", "t_hot_out": "120 degC", "t_cold_in": "100 degC", "t_cold_out": "100 degC",
                "arrangement": "shell_and_tube_1_shell"},
               {"lmtd": 20.0, "f_correction": 1.0, "effective_dt": 20.0}, rel_tol=1e-9,
               source="hand (steam condensing at 120 degC boiling water at 100 degC): dT1 = dT2 = 120 - 100 = 20 K, "
                      "constant along the exchanger -> LMTD = 20 K, F = 1", kind="hand"),
        Golden({"t_hot_in": "60 degC", "t_hot_out": "100 degC", "t_cold_in": "30 degC", "t_cold_out": "40 degC"},
               raises="InputError", source="hot stream warming (inlet/outlet swapped) -> refused", kind="hand"),
    ],
)
def lmtd(t_hot_in, t_hot_out, t_cold_in, t_cold_out, arrangement):
    if arrangement == "parallel":
        d1, d2 = t_hot_in - t_cold_in, t_hot_out - t_cold_out
    else:
        d1, d2 = t_hot_in - t_cold_out, t_hot_out - t_cold_in
    if d1 <= 0 or d2 <= 0:
        raise RangeError(f"terminal temperature differences {d1:.4g} K and {d2:.4g} K must both be > 0 "
                         "(temperature cross)", fix="check the temperatures; a cross needs counterflow or more passes")
    lm = d2 if abs(d1 - d2) <= 1e-9 * max(d1, d2) else (d1 - d2) / math.log(d1 / d2)
    f = 1.0
    w = []
    hot_iso, cold_iso = t_hot_in == t_hot_out, t_cold_in == t_cold_out
    if hot_iso and cold_iso:
        w.append("both streams are isothermal (condensing hot side and boiling cold side): the temperature "
                 "difference is constant, LMTD = t_hot - t_cold. If an outlet temperature is merely unknown, use "
                 "thermal.heat_exchanger_rating (effectiveness-NTU) instead")
    elif hot_iso or cold_iso:
        side = "hot stream (condensing vapour)" if hot_iso else "cold stream (boiling liquid)"
        w.append(f"{side} treated as isothermal: F = 1 for any arrangement. If its outlet temperature is merely "
                 "unknown, use thermal.heat_exchanger_rating (effectiveness-NTU) instead")
    if arrangement == "shell_and_tube_1_shell" and not (hot_iso or cold_iso):
        r = (t_hot_in - t_hot_out) / (t_cold_out - t_cold_in)
        p = (t_cold_out - t_cold_in) / (t_hot_in - t_cold_in)
        s = math.sqrt(r * r + 1.0)
        try:
            if abs(r - 1.0) < 1e-9:
                f = (math.sqrt(2.0) * p / (1.0 - p)) / math.log((2.0 - p * (2.0 - math.sqrt(2.0)))
                                                                 / (2.0 - p * (2.0 + math.sqrt(2.0))))
            else:
                f = s / (r - 1.0) * math.log((1.0 - p) / (1.0 - p * r)) / \
                    math.log((2.0 - p * (r + 1.0 - s)) / (2.0 - p * (r + 1.0 + s)))
        except (ValueError, ZeroDivisionError):
            raise RangeError("these temperatures are not achievable with one shell pass (F undefined)",
                             fix="use two or more shell passes or counterflow") from None
        if not 0 < f <= 1.0 + 1e-9:
            raise RangeError(f"F = {f:.4g} is not physical", fix="use more shell passes")
        if f < 0.75:
            w.append(f"F = {f:.3f} < 0.75: the one-shell-pass design is inefficient; consider more shell passes")
    return {"lmtd": lm, "dt1": d1, "dt2": d2, "f_correction": f, "effective_dt": f * lm, "_warnings": w}


# =================================================================================================
@calculator(
    id="heat_exchanger_effectiveness",
    title="Heat exchanger effectiveness from NTU, or NTU from effectiveness (eps-NTU method)",
    description="Effectiveness eps = q/q_max for counterflow, parallel, shell-and-tube (n shells) and cross-flow "
                "exchangers from NTU = UA/C_min and Cr = C_min/C_max, or the NTU needed for a target "
                "effectiveness (sizing).",
    inputs=[Input("arrangement", description="flow arrangement", choices=_ARR),
            Input("c_ratio", "1", "capacity-rate ratio Cr = C_min/C_max (0 for a condensing/boiling stream)",
                  min=0, max=1),
            Input("ntu", "1", "number of transfer units UA/C_min (omit to solve from effectiveness)", optional=True,
                  min=0, max=1000),
            Input("effectiveness", "1", "effectiveness (omit to compute from ntu)", optional=True, gt=0, lt=1),
            Input("shell_passes", "1", "number of shell passes (shell_and_tube only)", integer=True, default=1,
                  min=1, max=10, default_note="one shell pass")],
    outputs=[Output("effectiveness_out", "1", "effectiveness"),
             Output("ntu_out", "1", "number of transfer units")],
    formula=["counter: eps = (1 - exp[-NTU(1-Cr)])/(1 - Cr exp[-NTU(1-Cr)]); Cr = 1: NTU/(1+NTU)",
             "parallel: eps = (1 - exp[-NTU(1+Cr)])/(1+Cr)",
             "shell-and-tube: eps1 = 2{1 + Cr + (1+Cr^2)^(1/2) [1+exp(-NTU1 (1+Cr^2)^(1/2))]/[1-exp(-NTU1 "
             "(1+Cr^2)^(1/2))]}^-1; n shells: eps = [((1-eps1 Cr)/(1-eps1))^n - 1]/[((1-eps1 Cr)/(1-eps1))^n - Cr]",
             "cross both unmixed: eps = 1 - exp[(1/Cr) NTU^0.22 {exp[-Cr NTU^0.78] - 1}]",
             "cross Cmax mixed: eps = (1/Cr)(1 - exp{-Cr[1 - exp(-NTU)]}); Cmin mixed: eps = 1 - exp(-Cr^-1 "
             "{1 - exp(-Cr NTU)})", "Cr = 0: eps = 1 - exp(-NTU)", "inverse: NTU solved by bisection"],
    assumptions=["steady state", "constant U and specific heats", "no heat loss to surroundings"],
    citations=[C_NTU],
    constraints=[Constraint.exactly(1, ["ntu", "effectiveness"], fix="give ntu (to get eps) or effectiveness "
                                                                     "(to get NTU)")],
    confidence="high",
    accuracy="exact relations except the cross-flow both-unmixed form, which is an approximation (Incropera Eq. "
             "11.32, within ~1 %)",
    tags=["effectiveness", "ntu", "epsilon ntu", "heat exchanger", "counterflow", "crossflow", "shell and tube",
          "radiator", "sizing"],
    golden=[
        Golden({"arrangement": "counterflow", "c_ratio": 0.582, "ntu": 0.651}, {"effectiveness_out": 0.428},
               rel_tol=2e-3,
               source="Cengel & Ghajar 5e Ch. 11 effectiveness-NTU example (geothermal water heating water, "
                      "counterflow, NTU = 0.651, Cr = 0.582): eps = 0.428", kind="published"),
        Golden({"arrangement": "counterflow", "c_ratio": 0.5, "ntu": 1.0}, {"effectiveness_out": 0.5647334},
               rel_tol=1e-6,
               source="hand (Eq. 11.29a): (1 - e^-0.5)/(1 - 0.5 e^-0.5) = 0.3934693/0.6967347 = 0.5647334",
               kind="hand"),
        Golden({"arrangement": "parallel", "c_ratio": 0.5, "ntu": 1.0}, {"effectiveness_out": 0.5179132},
               rel_tol=1e-6, source="hand (Eq. 11.28a): (1 - e^-1.5)/1.5 = 0.7768698/1.5 = 0.5179132", kind="hand"),
        Golden({"arrangement": "counterflow", "c_ratio": 1.0, "ntu": 3.0}, {"effectiveness_out": 0.75},
               rel_tol=1e-9, source="hand (Eq. 11.29b): NTU/(1 + NTU) = 3/4", kind="hand"),
        Golden({"arrangement": "shell_and_tube", "c_ratio": 0.5, "ntu": 1.0}, {"effectiveness_out": 0.53993956},
               rel_tol=1e-6,
               source="hand (Eq. 11.30a): s = sqrt(1.25) = 1.118034; e = exp(-1.118034) = 0.3269; eps1 = 2/(1.5 + "
                      "1.118034*1.3269/0.6731) = 0.5399396", kind="hand"),
        Golden({"arrangement": "shell_and_tube", "c_ratio": 0.5, "ntu": 2.0, "shell_passes": 2},
               {"effectiveness_out": 0.7522272}, rel_tol=1e-6,
               source="hand (Eq. 11.31a): NTU per shell = 1 -> eps1 = 0.5399396; a = ((1 - 0.2699698)/(1 - "
                      "0.5399396))^2 = 2.518; eps = (a - 1)/(a - 0.5) = 0.7522272", kind="hand"),
        Golden({"arrangement": "crossflow_cmax_mixed", "c_ratio": 0.5, "ntu": 1.0}, {"effectiveness_out": 0.54196899},
               rel_tol=1e-6, source="hand (Eq. 11.33a): 2(1 - exp(-0.5(1 - e^-1))) = 2(1 - exp(-0.3160603)) = "
                                    "0.5419690", kind="hand"),
        Golden({"arrangement": "crossflow_both_unmixed", "c_ratio": 0.5, "ntu": 2.0},
               {"effectiveness_out": 0.73875846}, rel_tol=1e-6,
               source="hand (Eq. 11.32): 2^0.22 = 1.1647336, 2^0.78 = 1.7171309, exp(-0.5*1.7171309) = 0.4237696; "
                      "eps = 1 - exp[2*1.1647336*(0.4237696 - 1)] = 1 - exp(-1.3423099) = 0.7387585", kind="hand"),
        Golden({"arrangement": "counterflow", "c_ratio": 0.5, "effectiveness": 0.5647334}, {"ntu_out": 1.0},
               rel_tol=1e-6, source="hand: inverse of the counterflow relation at Cr = 0.5: "
                                    "NTU = ln((eps - 1)/(eps Cr - 1))/(Cr - 1) = 1.0", kind="hand"),
        Golden({"arrangement": "parallel", "c_ratio": 1.0, "effectiveness": 0.6}, raises="RangeError",
               source="parallel flow with Cr = 1 cannot exceed eps = 0.5 -> refused", kind="hand"),
    ],
)
def heat_exchanger_effectiveness(arrangement, c_ratio, ntu, effectiveness, shell_passes):
    if ntu is not None:
        return {"effectiveness_out": effectiveness_value(arrangement, ntu, c_ratio, shell_passes), "ntu_out": ntu}
    e_max = effectiveness_value(arrangement, 1000.0, c_ratio, shell_passes)
    if effectiveness >= e_max:
        raise RangeError(f"effectiveness {effectiveness:.4g} is not reachable: the limit for this arrangement and "
                         f"Cr = {c_ratio:g} is {e_max:.4g}", fix="use counterflow or more shell passes, or a lower "
                                                                 "effectiveness")
    n = bisect(lambda x: effectiveness_value(arrangement, x, c_ratio, shell_passes) - effectiveness, 0.0, 1000.0)
    return {"effectiveness_out": effectiveness, "ntu_out": n}


def effectiveness_value(arrangement, ntu, cr, shells):
    return effectiveness(arrangement, ntu, cr, shells)


# =================================================================================================
@calculator(
    id="heat_exchanger_rating",
    title="Heat exchanger rating: outlet temperatures and duty for known UA (eps-NTU)",
    description="Given both inlet temperatures, both capacity rates (mass flow x cp) and the exchanger UA, find "
                "the heat duty and both outlet temperatures (radiators, liquid-to-liquid, air-to-liquid coolers).",
    inputs=[Input("mass_flow_hot", "kg/s", "hot fluid mass flow rate", gt=0),
            Input("cp_hot", "J/(kg*K)", "hot fluid specific heat", gt=0),
            Input("t_hot_in", "K", "hot fluid inlet temperature"),
            Input("mass_flow_cold", "kg/s", "cold fluid mass flow rate", gt=0),
            Input("cp_cold", "J/(kg*K)", "cold fluid specific heat", gt=0),
            Input("t_cold_in", "K", "cold fluid inlet temperature"),
            Input("ua", "W/K", "overall conductance U*A of the exchanger", gt=0),
            Input("arrangement", description="flow arrangement", choices=_ARR, default="counterflow",
                  default_note="counterflow"),
            Input("shell_passes", "1", "shell passes (shell_and_tube)", integer=True, default=1, min=1, max=10,
                  default_note="one shell pass")],
    outputs=[Output("q", "W", "heat duty"),
             Output("t_hot_out", "K", "hot outlet temperature"),
             Output("t_cold_out", "K", "cold outlet temperature"),
             Output("effectiveness", "1", "effectiveness"),
             Output("ntu", "1", "NTU = UA/C_min"),
             Output("c_ratio", "1", "Cr = C_min/C_max")],
    formula=["C = m_dot cp; C_min, C_max; Cr = C_min/C_max; NTU = UA/C_min", "eps = f(NTU, Cr) (Table 11.3)",
             "q = eps C_min (Th,i - Tc,i); Th,o = Th,i - q/C_h; Tc,o = Tc,i + q/C_c"],
    assumptions=["steady state", "constant cp and U", "no heat loss to surroundings", "no phase change"],
    citations=[C_NTU],
    constraints=[Constraint("t_hot_in > t_cold_in", lambda v: v["t_hot_in"] > v["t_cold_in"],
                            fix="the hot inlet must be warmer than the cold inlet")],
    confidence="high",
    tags=["heat exchanger rating", "outlet temperature", "radiator", "ntu", "effectiveness", "duty",
          "liquid cooling", "coolant"],
    golden=[
        Golden({"mass_flow_hot": "2 kg/s", "cp_hot": "4310 J/(kg*K)", "t_hot_in": "160 degC",
                "mass_flow_cold": "1.2 kg/s", "cp_cold": "4180 J/(kg*K)", "t_cold_in": "20 degC",
                "ua": "3270.4 W/K"},
               {"q": 301e3, "t_cold_out": "80 degC", "effectiveness": 0.428}, rel_tol=3e-3,
               source="Cengel & Ghajar 5e Ch. 11 examples (geothermal water 2 kg/s, 160 degC, heats water 1.2 kg/s "
                      "from 20 degC; U = 640, A = 5.11 m^2 -> UA = 3270.4 W/K, counterflow): eps = 0.428, Q = 301 kW, "
                      "water leaves at 80 degC", kind="published"),
        Golden({"mass_flow_hot": "1 kg/s", "cp_hot": "4180 J/(kg*K)", "t_hot_in": "360 K",
                "mass_flow_cold": "2 kg/s", "cp_cold": "4180 J/(kg*K)", "t_cold_in": "300 K", "ua": "4000 W/K"},
               {"ntu": 0.95693780, "c_ratio": 0.5, "effectiveness": 0.55100652, "q": 138192.44,
                "t_hot_out": 326.93961, "t_cold_out": 316.53020}, rel_tol=1e-6,
               source="hand: C_h = 4180 (= C_min), C_c = 8360, Cr = 0.5, NTU = 4000/4180 = 0.9569378; counterflow "
                      "eps = 0.5510065; q = 0.5510065*4180*60 = 138192.4 W; Th,o = 360 - 33.0604 = 326.9396 K; "
                      "Tc,o = 300 + 16.5302 = 316.5302 K", kind="hand"),
    ],
)
def heat_exchanger_rating(mass_flow_hot, cp_hot, t_hot_in, mass_flow_cold, cp_cold, t_cold_in, ua, arrangement,
                          shell_passes):
    ch, cc = mass_flow_hot * cp_hot, mass_flow_cold * cp_cold
    cmin, cmax = min(ch, cc), max(ch, cc)
    cr = cmin / cmax
    ntu = ua / cmin
    w = []
    if ntu > 1000:
        raise RangeError(f"NTU = {ntu:.4g} is unrealistically large", fix="check UA and the flow rates")
    eps = effectiveness(arrangement, ntu, cr, shell_passes)
    if arrangement.startswith("crossflow_c"):
        w.append("check which stream is mixed: the Cmax/Cmin-mixed relation was applied to the stream with the "
                 "smaller/larger capacity rate as named")
    q = eps * cmin * (t_hot_in - t_cold_in)
    return {"q": q, "t_hot_out": t_hot_in - q / ch, "t_cold_out": t_cold_in + q / cc, "effectiveness": eps,
            "ntu": ntu, "c_ratio": cr, "_warnings": w}


# =================================================================================================
@calculator(
    id="heat_exchanger_area",
    title="Heat exchanger sizing / rating with q = U A F dT_lm (solve for q, U or area)",
    description="LMTD method rate equation: give the (effective) LMTD and any two of q, U, A to get the third. "
                "Use lmtd for dT_lm and F.",
    inputs=[Input("lmtd", "delta_K", "log-mean temperature difference (from the lmtd calculator)", gt=0),
            Input("q", "W", "heat duty", optional=True, gt=0),
            Input("u", "W/(m^2*K)", "overall heat transfer coefficient", optional=True, gt=0),
            Input("area", "m^2", "heat transfer area", optional=True, gt=0),
            Input("f_correction", "1", "LMTD correction factor F", default=1.0, gt=0, max=1,
                  default_note="1 for true counterflow or parallel flow")],
    outputs=[Output("q_out", "W", "heat duty"), Output("u_out", "W/(m^2*K)", "overall coefficient"),
             Output("area_out", "m^2", "heat transfer area")],
    formula=["q = U A F dT_lm"],
    assumptions=["steady state", "uniform U over the area", "no heat loss to surroundings"],
    citations=[C_LMTD],
    constraints=[Constraint.exactly(2, ["q", "u", "area"])],
    confidence="high",
    tags=["heat exchanger sizing", "area", "UA", "lmtd method", "overall heat transfer coefficient"],
    golden=[
        Golden({"lmtd": "43.2 K", "q": "8524 W", "u": "38.1 W/(m^2*K)"}, {"area_out": 5.18}, rel_tol=1e-3,
               source="Incropera 7e Example 11.1: q = 0.1*2131*40 = 8524 W, U = 38.1, dT_lm = 43.2 -> A = 5.18 m^2 "
                      "(book: tube length L = A/(pi D) = 65.9 m for D = 25 mm)", kind="published"),
        Golden({"lmtd": "20 K", "u": "1000 W/(m^2*K)", "area": "5 m^2", "f_correction": 0.9}, {"q_out": 90000.0},
               rel_tol=1e-12, source="hand: q = 1000*5*0.9*20 = 90000 W", kind="hand"),
    ],
)
def heat_exchanger_area(lmtd, q, u, area, f_correction):
    dt = f_correction * lmtd
    if q is None:
        q = u * area * dt
    elif u is None:
        u = q / (area * dt)
    else:
        area = q / (u * dt)
    return {"q_out": q, "u_out": u, "area_out": area}


# =================================================================================================
@calculator(
    id="overall_u_tube",
    title="Overall heat transfer coefficient of a tube wall with inside/outside h and fouling",
    description="UA and U (based on inner and outer area) of a tube: inside convection, inside fouling, wall "
                "conduction, outside fouling, outside convection in series. Fouling factors: table "
                "thermal.fouling_factors.",
    inputs=[Input("d_inner", "m", "tube inner diameter", gt=0),
            Input("d_outer", "m", "tube outer diameter", gt=0),
            Input("length", "m", "tube length", gt=0),
            Input("k_wall", "W/(m*K)", "tube wall conductivity", gt=0, max=5000),
            Input("h_inner", "W/(m^2*K)", "inside convection coefficient", gt=0),
            Input("h_outer", "W/(m^2*K)", "outside convection coefficient", gt=0),
            Input("r_fouling_inner", "m^2*K/W", "inside fouling factor", default=0.0, min=0,
                  default_note="clean surface"),
            Input("r_fouling_outer", "m^2*K/W", "outside fouling factor", default=0.0, min=0,
                  default_note="clean surface")],
    outputs=[Output("ua", "W/K", "overall conductance U A"),
             Output("u_outer", "W/(m^2*K)", "U based on the outer area pi D_o L"),
             Output("u_inner", "W/(m^2*K)", "U based on the inner area pi D_i L"),
             Output("r_total", "K/W", "total resistance 1/(UA)")],
    formula=["1/(UA) = 1/(h_i A_i) + R''_f,i/A_i + ln(D_o/D_i)/(2 pi k L) + R''_f,o/A_o + 1/(h_o A_o)",
             "U_o = UA/A_o, U_i = UA/A_i"],
    assumptions=["steady state", "uniform h and fouling over the length", "radial conduction in the wall"],
    citations=[C_OVERALL_U, cite(CENGEL5, "Sec. 11-2 (overall heat transfer coefficient, fouling factor)")],
    constraints=[Constraint("d_outer > d_inner", lambda v: v["d_outer"] > v["d_inner"],
                            fix="d_outer must exceed d_inner")],
    confidence="high",
    tags=["overall heat transfer coefficient", "U value", "tube", "fouling", "heat exchanger", "UA"],
    golden=[
        Golden({"d_inner": "20 mm", "d_outer": "25 mm", "length": "1 m", "k_wall": "15 W/(m*K)",
                "h_inner": "1000 W/(m^2*K)", "h_outer": "200 W/(m^2*K)"},
               {"r_total": 0.08194510, "ua": 12.203292, "u_outer": 155.37715, "u_inner": 194.22143}, rel_tol=1e-6,
               source="hand: 1/(1000*pi*0.02) = 0.0159155; ln(1.25)/(2*pi*15) = 0.0023676; 1/(200*pi*0.025) = "
                      "0.0636620; sum = 0.0819451 K/W; UA = 12.2033 W/K; U_o = 12.2033/(pi*0.025) = 155.377; "
                      "U_i = 12.2033/(pi*0.02) = 194.221", kind="hand"),
        Golden({"d_inner": "20 mm", "d_outer": "25 mm", "length": "1 m", "k_wall": "15 W/(m*K)",
                "h_inner": "1000 W/(m^2*K)", "h_outer": "200 W/(m^2*K)", "r_fouling_inner": "0.0002 m^2*K/W"},
               {"ua": 11.746989, "u_outer": 149.56731}, rel_tol=1e-6,
               source="hand: river-water fouling 0.0002 m^2*K/W (Incropera Table 11.1) adds 0.0002/(pi*0.02) = "
                      "0.0031831 K/W -> 0.0851282 K/W; UA = 11.74699 W/K; U_o = 149.567", kind="hand"),
    ],
)
def overall_u_tube(d_inner, d_outer, length, k_wall, h_inner, h_outer, r_fouling_inner, r_fouling_outer):
    ai, ao = math.pi * d_inner * length, math.pi * d_outer * length
    r = (1.0 / (h_inner * ai) + r_fouling_inner / ai + math.log(d_outer / d_inner) / (2.0 * math.pi * k_wall * length)
         + r_fouling_outer / ao + 1.0 / (h_outer * ao))
    ua = 1.0 / r
    return {"ua": ua, "u_outer": ua / ao, "u_inner": ua / ai, "r_total": r}
