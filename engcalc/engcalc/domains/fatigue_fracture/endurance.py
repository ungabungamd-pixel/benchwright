"""Stress-life basics: Marin factors, endurance limit, fatigue-strength fraction f, S-N line, Basquin.

All equations from Shigley 8e Chapter 6 (Secs. 6-7 to 6-9), checked against the publisher's sample chapter.
"""
from __future__ import annotations

import math
from statistics import NormalDist

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, calculator, convert,
                          get_table)

from ._refs import BASQUIN1910, cite, shig6

# --------------------------------------------------------------------------------------------------------
# helpers (shared by several calculators in this domain)
# --------------------------------------------------------------------------------------------------------
KC = {"bending": 1.0, "axial": 0.85, "torsion": 0.59}
LOADING_CHOICES = {"bending": "bending (k_c = 1)", "axial": "axial push-pull (k_c = 0.85)",
                   "torsion": "pure torsional fatigue only (k_c = 0.59); for combined loading use bending "
                              "with von Mises stresses"}


def se_prime_steel_mpa(sut_mpa: float) -> float:
    """Shigley 8e Eq. (6-8): S'e = 0.5 Sut for Sut <= 1400 MPa, else 700 MPa."""
    return 0.5 * sut_mpa if sut_mpa <= 1400.0 else 700.0


def ka_value(finish: str, sut_mpa: float) -> tuple[float, float, float]:
    row = get_table("fatigue_fracture.marin_surface_factors").row({"finish": finish})
    a, b = row["a_mpa"], row["b"]
    return a * sut_mpa ** b, a, b


def kb_value(d_e_mm: float) -> float:
    """Shigley 8e Eq. (6-20), SI branches, for an effective diameter d_e in mm."""
    if d_e_mm < 2.79 or d_e_mm > 254.0:
        raise RangeError(f"effective diameter d_e = {d_e_mm:.4g} mm is outside 2.79-254 mm, the range of the "
                         "Marin size factor Eq. (6-20)",
                         fix="for d_e outside 2.79-254 mm (0.11-10 in) Eq. (6-20) does not apply; use test data, "
                             "or pass a k_b value you can justify")
    if d_e_mm <= 51.0:
        return (d_e_mm / 7.62) ** -0.107
    return 1.51 * d_e_mm ** -0.157


def ke_value(reliability_pct: float) -> tuple[float, float]:
    """Shigley 8e Eq. (6-29): k_e = 1 - 0.08 z_a, z_a the standard normal variate of the reliability."""
    z = NormalDist().inv_cdf(reliability_pct / 100.0) if reliability_pct > 50.0 else 0.0
    return 1.0 - 0.08 * z, z


def temperature_ratio(t_degf: float) -> float:
    return get_table("fatigue_fracture.marin_temperature_factors_degf").value("st_over_srt", {}, t_degf)


def strength_fraction_f(sut_ksi: float) -> tuple[float, float, float, list[str]]:
    """Shigley 8e Eqs. (6-10)-(6-12) with sigma'_F = Sut + 50 kpsi; f = 0.9 for Sut < 70 kpsi.
    Returns (f, sigma_f_prime_ksi, b, warnings)."""
    warn = []
    if sut_ksi > 200.0:
        raise RangeError(f"Sut = {sut_ksi:.4g} kpsi is above 200 kpsi, the upper end of Shigley Fig. 6-18 for the "
                         "fatigue strength fraction f",
                         fix="give f explicitly from test data (fatigue strength at 1e3 cycles / Sut)")
    sf = sut_ksi + 50.0
    se_p = 0.5 * sut_ksi
    b = -math.log10(sf / se_p) / math.log10(2.0e6)
    f = sf / sut_ksi * (2.0e3) ** b
    if sut_ksi < 70.0:
        warn.append(f"Sut = {sut_ksi:.4g} kpsi < 70 kpsi: Shigley recommends the conservative value f = 0.9 "
                    "(Eq. (6-10) would give f = " + f"{f:.3f})")
        f = 0.9
    return f, sf, b, warn


# --------------------------------------------------------------------------------------------------------
# 1) surface factor
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="marin_surface_factor",
    title="Marin surface factor k_a = a Sut^b (ground, machined, hot-rolled, forged)",
    description="Surface condition modification factor k_a of the endurance limit for steel parts, from the "
                "minimum tensile strength and the surface finish (Shigley Eq. 6-19 and Table 6-2).",
    inputs=[
        Input("finish", description="surface finish at the critical location",
              table="fatigue_fracture.marin_surface_factors"),
        Input("sut", "MPa", "minimum ultimate tensile strength of the steel", gt=0, max="3000 MPa",
              range_note="engineering steels", fix="pass Sut with a unit, e.g. '520 MPa' or '75 ksi'"),
    ],
    outputs=[Output("k_a", "1", "surface modification factor k_a", sig=4),
             Output("a", "1", "factor a used (for Sut in MPa)"),
             Output("b", "1", "exponent b used")],
    formula=["k_a = a * Sut^b   (Sut in MPa; a, b from Table 6-2)"],
    assumptions=["steel part; Sut is the minimum tensile strength", "data of Noll and Lipson, which are "
                 "scattered: treat k_a as an estimate", "polished rotating-beam specimen has k_a = 1 by definition"],
    citations=[shig6("Sec. 6-9, Eq. (6-19) and Table 6-2, pp. 279-280")],
    confidence="high",
    accuracy="curve fit to scattered data (Shigley 8e p. 280)",
    tags=["fatigue", "endurance limit", "marin", "surface factor", "ka", "surface finish", "machined",
          "ground", "hot rolled", "forged", "shigley"],
    golden=[
        Golden({"finish": "machined", "sut": "520 MPa"}, {"k_a": 0.860}, rel_tol=5e-4,
               source="Shigley 8e Example 6-3: k_a = 4.51(520)^-0.265 = 0.860", kind="published"),
        Golden({"finish": "as_forged", "sut": "520 MPa"}, {"k_a": 0.540}, rel_tol=1e-3,
               source="Shigley 8e p. 280 (after Ex. 6-3): if the steel was forged, k_a would be 0.540",
               kind="published"),
        Golden({"finish": "machined", "sut": "100 ksi"}, {"k_a": 0.797}, rel_tol=2e-3,
               source="Shigley 8e Example 6-10: k_a = 2.70(100)^-0.265 = 0.797 (kpsi constants; MPa constants "
                      "agree to 0.1%)", kind="published"),
        Golden({"finish": "machined", "sut": "440 MPa"}, {"k_a": 0.899}, rel_tol=1e-3,
               source="Shigley 8e Example 6-14: k_a = 4.51(440)^-0.265 = 0.899", kind="published"),
        Golden({"finish": "ground", "sut": "0 MPa"}, raises="RangeError", source="Sut must be > 0", kind="hand"),
        Golden({"finish": "polished", "sut": "500 MPa"}, raises="InputError",
               source="finish not in Table 6-2 -> refused with the list of finishes", kind="hand"),
    ],
)
def marin_surface_factor(finish, sut):
    ka, a, b = ka_value(finish, sut)
    w = []
    if ka > 1.0:
        w.append(f"k_a = {ka:.3f} > 1 (low-strength steel with a ground finish); Shigley gives no cap, but "
                 "k_a = 1 is the conservative choice")
    return {"k_a": ka, "a": a, "b": b, "_warnings": w}


# --------------------------------------------------------------------------------------------------------
# 2) size factor
# --------------------------------------------------------------------------------------------------------
SIZE_MODES = {
    "rotating_round": "rotating solid or hollow round in bending or torsion: d_e = d",
    "nonrotating_round": "nonrotating solid or hollow round in bending: d_e = 0.370 d (Eq. 6-24)",
    "rectangle": "nonrotating rectangular section h x b in bending: d_e = 0.808 sqrt(h b) (Eq. 6-25)",
    "a95_area": "any nonrotating section with known 95%-stress area A0.95 (Table 6-3): "
                "d_e = sqrt(A0.95 / 0.0766) (from Eq. 6-22)",
    "axial": "axial loading: no size effect, k_b = 1 (Eq. 6-21)",
}


@calculator(
    id="marin_size_factor",
    title="Marin size factor k_b (round rotating/nonrotating, rectangle, A0.95 area)",
    description="Size modification factor k_b of the endurance limit from the diameter, or from the effective "
                "diameter d_e of a nonrotating round, a rectangular section, or a section with known 95%-stress "
                "area (Shigley Eqs. 6-20 to 6-25).",
    inputs=[
        Input("mode", description="section / loading type", choices=SIZE_MODES),
        Input("diameter", "mm", "outside diameter d of the round section", optional=True, gt=0),
        Input("height", "mm", "rectangle dimension h (bending direction)", optional=True, gt=0),
        Input("width", "mm", "rectangle dimension b", optional=True, gt=0),
        Input("a95_area", "mm^2", "area stressed above 95% of the maximum stress, A0.95 (Shigley Table 6-3)",
              optional=True, gt=0),
    ],
    outputs=[Output("d_effective", "mm", "effective diameter d_e used in Eq. (6-20) (0 for axial loading)"),
             Output("k_b", "1", "size modification factor k_b", sig=4)],
    formula=["k_b = (d_e/7.62)^-0.107 = 1.24 d_e^-0.107   for 2.79 <= d_e <= 51 mm",
             "k_b = 1.51 d_e^-0.157   for 51 < d_e <= 254 mm",
             "nonrotating round: d_e = 0.370 d;  rectangle: d_e = 0.808 sqrt(h b);  "
             "general: d_e = sqrt(A0.95 / 0.0766)",
             "axial loading: k_b = 1"],
    assumptions=["bending or torsion of steel parts (Mischke's fit of 133 data sets)",
                 "effective dimension by equal 95%-stressed volume (Kuguel)"],
    citations=[shig6("Sec. 6-9, Eqs. (6-20) to (6-25) and Table 6-3, pp. 280-282")],
    confidence="high",
    tags=["fatigue", "endurance limit", "marin", "size factor", "kb", "effective diameter", "nonrotating",
          "rectangular section", "shigley"],
    golden=[
        Golden({"mode": "rotating_round", "diameter": "32 mm"}, {"k_b": 0.858}, rel_tol=5e-4,
               source="Shigley 8e Example 6-4(a): k_b = (32/7.62)^-0.107 = 0.858", kind="published"),
        Golden({"mode": "nonrotating_round", "diameter": "32 mm"}, {"d_effective": 11.84, "k_b": 0.954},
               rel_tol=5e-4, source="Shigley 8e Example 6-4(b): d_e = 0.37(32) = 11.84 mm, k_b = 0.954",
               kind="published"),
        Golden({"mode": "rotating_round", "diameter": "1.100 in"}, {"k_b": 0.870}, rel_tol=5e-4,
               source="Shigley 8e Example 7-1: k_b = (1.100/0.30)^-0.107 = 0.870", kind="published"),
        Golden({"mode": "rotating_round", "diameter": "42 mm"}, {"k_b": 0.833}, rel_tol=5e-4,
               source="Shigley 8e Example 6-14: k_b = (42/7.62)^-0.107 = 0.833", kind="published"),
        Golden({"mode": "rectangle", "height": "6 mm", "width": "40 mm"},
               {"d_effective": 12.51748, "k_b": 0.948277}, rel_tol=2e-6,
               source="hand: d_e = 0.808*sqrt(6*40) = 0.808*15.49193 = 12.51748 mm; "
                      "k_b = (12.51748/7.62)^-0.107 = 1.642714^-0.107 = 0.948277", kind="hand"),
        Golden({"mode": "rotating_round", "diameter": "100 mm"}, {"k_b": 0.732786}, rel_tol=2e-6,
               source="hand: k_b = 1.51*100^-0.157 = 1.51*0.485289 = 0.732786", kind="hand"),
        Golden({"mode": "rotating_round", "diameter": "2 mm"}, raises="RangeError",
               source="d_e = 2 mm < 2.79 mm: outside Eq. (6-20)", kind="hand"),
        Golden({"mode": "rectangle", "height": "6 mm"}, raises="InputError",
               source="rectangle needs both height and width", kind="hand"),
    ],
)
def marin_size_factor(mode, diameter, height, width, a95_area):
    if mode == "axial":
        return {"d_effective": 0.0, "k_b": 1.0}
    if mode in ("rotating_round", "nonrotating_round"):
        if diameter is None:
            raise InputError(f"mode {mode!r} needs the diameter", field="diameter", fix="pass diameter, e.g. '32 mm'")
        de = diameter if mode == "rotating_round" else 0.370 * diameter
    elif mode == "rectangle":
        if height is None or width is None:
            raise InputError("mode 'rectangle' needs height and width", field="height",
                             fix="pass height and width, e.g. '6 mm' and '40 mm'")
        de = 0.808 * math.sqrt(height * width)
    else:
        if a95_area is None:
            raise InputError("mode 'a95_area' needs a95_area", field="a95_area",
                             fix="compute A0.95 from Shigley Table 6-3 (e.g. rectangle 0.05 h b) and pass it in mm^2")
        de = math.sqrt(a95_area / 0.0766)
    return {"d_effective": de, "k_b": kb_value(de)}


# --------------------------------------------------------------------------------------------------------
# 3) temperature factor
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="marin_temperature_factor",
    title="Marin temperature factor k_d (polynomial Eq. 6-27 and Table 6-4)",
    description="Temperature modification factor k_d = S_T/S_RT for steels at an operating temperature of "
                "70-1000 degF (21-538 degC): Shigley's 4th-order polynomial fit and linear interpolation in "
                "Table 6-4.",
    inputs=[Input("temperature", "degF", "operating temperature (absolute; any unit, e.g. '232 degC')",
                  min=70, max=1000, range_note="Eq. (6-27) is fitted for 70 <= T <= 1000 degF",
                  fix="for lower temperatures check brittle fracture first; for higher, use creep data")],
    outputs=[Output("k_d_polynomial", "1", "k_d from Eq. (6-27)", sig=4),
             Output("k_d_table", "1", "k_d = S_T/S_RT linearly interpolated in Table 6-4 (degF column)", sig=4)],
    formula=["k_d = 0.975 + 0.432e-3 T - 0.115e-5 T^2 + 0.104e-8 T^3 - 0.595e-12 T^4   (T in degF)",
             "k_d = S_T/S_RT interpolated in Table 6-4"],
    assumptions=["carbon and alloy steels (145 tests of 21 steels)", "endurance limit assumed to follow the "
                 "tensile strength at temperature", "creep and time-dependent effects not included"],
    citations=[shig6("Sec. 6-9, Eqs. (6-27), (6-28) and Table 6-4, pp. 282-284")],
    confidence="high",
    tags=["fatigue", "endurance limit", "marin", "temperature factor", "kd", "elevated temperature", "shigley"],
    golden=[
        Golden({"temperature": "450 degF"}, {"k_d_polynomial": 1.007, "k_d_table": 1.007}, rel_tol=6e-4,
               source="Shigley 8e Example 6-5: Eq. (6-27) gives k_d = 1.007; Table 6-4 interpolation gives 1.007",
               kind="published"),
        Golden({"temperature": "550 degF"}, {"k_d_table": 0.979}, rel_tol=1e-6,
               source="Shigley 8e Example 6-8: (S_T/S_RT) at 550 degF = (0.995 + 0.963)/2 = 0.979",
               kind="published"),
        Golden({"temperature": "550 degF"}, {"k_d_polynomial": 0.983309}, rel_tol=2e-6,
               source="hand: 0.975 + 0.2376 - 0.347875 + 0.17303 - 0.0544461 = 0.983309", kind="hand"),
        Golden({"temperature": "20 degC"}, raises="RangeError",
               source="20 degC = 68 degF < 70 degF: below the fitted range", kind="hand"),
    ],
)
def marin_temperature_factor(temperature):
    t = temperature
    kd = 0.975 + 0.432e-3 * t - 0.115e-5 * t ** 2 + 0.104e-8 * t ** 3 - 0.595e-12 * t ** 4
    return {"k_d_polynomial": kd, "k_d_table": temperature_ratio(t)}


# --------------------------------------------------------------------------------------------------------
# 4) reliability factor
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="marin_reliability_factor",
    title="Marin reliability factor k_e = 1 - 0.08 z_a for any reliability",
    description="Reliability modification factor k_e of the endurance limit for a specified reliability, "
                "assuming an 8% standard deviation of the endurance limit (Shigley Eq. 6-29, Table 6-5).",
    inputs=[Input("reliability", "%", "specified reliability (probability of survival)", min=50, lt=100,
                  range_note="k_e is defined for reliabilities of 50% (mean) and above",
                  fix="pass the reliability in percent, e.g. '99 %' (a bare 0.99 means 0.99 %)")],
    outputs=[Output("z_a", "1", "standard normal transformation variate z_a", sig=4),
             Output("k_e", "1", "reliability factor k_e", sig=4)],
    formula=["z_a = Phi^-1(R)  (standard normal inverse CDF)", "k_e = 1 - 0.08 z_a"],
    assumptions=["endurance limit normally distributed with a standard deviation of 8% of the mean "
                 "(Haugen and Wirsching)"],
    citations=[shig6("Sec. 6-9, Eq. (6-29) and Table 6-5, pp. 284-285")],
    confidence="high",
    tags=["fatigue", "endurance limit", "marin", "reliability factor", "ke", "reliability", "shigley"],
    golden=[
        Golden({"reliability": "99 %"}, {"z_a": 2.326, "k_e": 0.814}, rel_tol=5e-4,
               source="Shigley 8e Table 6-5: 99% -> z_a = 2.326, k_e = 0.814", kind="published"),
        Golden({"reliability": "99.9 %"}, {"z_a": 3.091, "k_e": 0.753}, rel_tol=5e-4,
               source="Shigley 8e Table 6-5: 99.9% -> z_a = 3.091, k_e = 0.753", kind="published"),
        Golden({"reliability": "90 %"}, {"k_e": 0.897}, rel_tol=1e-3,
               source="Shigley 8e Table 6-5: 90% -> k_e = 0.897", kind="published"),
        Golden({"reliability": "50 %"}, {"z_a": 0.0, "k_e": 1.0}, abs_tol=1e-12,
               source="Shigley 8e Table 6-5: 50% -> z_a = 0, k_e = 1.000", kind="published"),
        Golden({"reliability": "40 %"}, raises="RangeError", source="reliability below 50% is refused",
               kind="hand"),
    ],
)
def marin_reliability_factor(reliability):
    ke, z = ke_value(reliability)
    return {"z_a": z, "k_e": ke}


# --------------------------------------------------------------------------------------------------------
# 5) full Marin endurance limit
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="endurance_limit_marin",
    title="Endurance limit of a steel part: S'e estimate and Marin factors ka kb kc kd ke kf",
    description="Fully corrected endurance limit S_e = k_a k_b k_c k_d k_e k_f S'e of a steel machine part "
                "at its critical location, from the minimum tensile strength, surface finish, size, loading "
                "type, operating temperature and reliability (Shigley Eqs. 6-8 and 6-18).",
    inputs=[
        Input("sut", "MPa", "minimum ultimate tensile strength at room temperature", gt=0, max="3000 MPa",
              range_note="engineering steels"),
        Input("finish", description="surface finish at the critical location",
              table="fatigue_fracture.marin_surface_factors"),
        Input("loading", description="type of fatigue loading", choices=LOADING_CHOICES),
        Input("diameter", "mm", "diameter at the critical location (needed for bending/torsion unless k_b is "
              "given)", optional=True, gt=0),
        Input("rotating", "bool", "true for a rotating round (d_e = d); false for a nonrotating round in "
              "bending (d_e = 0.370 d)", default=True, default_note="Eq. (6-20) is written for rotating rounds"),
        Input("k_b_override", "1", "override for the size factor (e.g. from marin_size_factor for a rectangle)",
              optional=True, gt=0, max=1.2),
        Input("temperature", "degF", "operating temperature (omit for room temperature)", optional=True,
              min=70, max=1100, range_note="range of Table 6-4 (70-1100 degF)"),
        Input("reliability", "%", "required reliability", default=50, min=50, lt=100,
              default_note="50% = mean endurance limit, k_e = 1 (Shigley Table 6-5)"),
        Input("k_f_misc", "1", "miscellaneous-effects factor k_f (corrosion, plating, residual stress, ...)",
              default=1.0, gt=0, max=2.0, default_note="no miscellaneous effects (Shigley Sec. 6-9, k_f = 1)"),
        Input("se_prime_test", "MPa", "rotating-beam endurance limit from TEST at room temperature (omit to "
              "estimate S'e = 0.5 Sut)", optional=True, gt=0),
    ],
    outputs=[
        Output("s_e", "MPa", "fully corrected endurance limit S_e at the critical location"),
        Output("se_prime", "MPa", "rotating-beam specimen endurance limit S'e used"),
        Output("sut_used", "MPa", "tensile strength used (temperature-corrected when S'e is estimated)"),
        Output("k_a", "1", "surface factor", sig=4), Output("k_b", "1", "size factor", sig=4),
        Output("k_c", "1", "load factor", sig=4), Output("k_d", "1", "temperature factor", sig=4),
        Output("k_e", "1", "reliability factor", sig=4), Output("k_f", "1", "miscellaneous factor", sig=4),
    ],
    formula=["S'e = 0.5 Sut (Sut <= 1400 MPa), 700 MPa otherwise   (Eq. 6-8)",
             "k_a = a Sut^b (Table 6-2);  k_b from Eq. (6-20) (1 for axial);  k_c = 1 / 0.85 / 0.59",
             "temperature: if S'e is from a test, k_d = S_T/S_RT (Table 6-4); if S'e is estimated, "
             "Sut is first multiplied by S_T/S_RT and k_d = 1 (Sec. 6-9)",
             "k_e = 1 - 0.08 z_a (Eq. 6-29)",
             "S_e = k_a k_b k_c k_d k_e k_f S'e   (Eq. 6-18)"],
    assumptions=["steel; Sut is the ASTM minimum tensile strength",
                 "the endurance limit applies at about 1e6 cycles and beyond",
                 "k_c = 0.59 only for pure torsional fatigue; with combined loading use bending (k_c = 1) "
                 "and von Mises stresses",
                 "S'e estimate has large scatter (Shigley Fig. 6-17); test data are better"],
    citations=[shig6("Secs. 6-7 and 6-9, Eqs. (6-8), (6-18) to (6-29), Tables 6-2, 6-4, 6-5, pp. 274-285"),
               shig6("Examples 6-8, 6-9, 6-10, 6-14 and 7-1 (worked endurance-limit estimates)")],
    confidence="high",
    accuracy="estimate; endurance limits scatter about +/-40% around 0.5 Sut (Shigley Fig. 6-17)",
    tags=["fatigue", "endurance limit", "marin", "se", "corrected endurance limit", "shaft", "infinite life",
          "steel", "shigley"],
    golden=[
        Golden({"sut": "50 ksi", "finish": "machined", "loading": "axial", "temperature": "550 degF",
                "reliability": "99 %"},
               {"s_e": "16.3 ksi", "sut_used": "49.0 ksi", "k_a": 0.963}, rel_tol=2e-3,
               source="Shigley 8e Example 6-8 (1015 HR, machined, axial, 550 degF, 99%): Sut(550F) = 49.0 kpsi, "
                      "k_a = 0.963, S_e = 16.3 kpsi", kind="published"),
        Golden({"sut": "105 ksi", "finish": "machined", "loading": "bending", "diameter": "1.1 in",
                "reliability": "99 %"},
               {"s_e": "29.3 ksi", "k_a": 0.787, "k_b": 0.870, "k_e": 0.814}, rel_tol=2e-3,
               source="Shigley 8e Example 7-1: k_a = 0.787, k_b = 0.870, k_e = 0.814, S_e = 29.3 kpsi",
               kind="published"),
        Golden({"sut": "690 MPa", "finish": "machined", "loading": "bending", "diameter": "32 mm"},
               {"s_e": 236.0, "se_prime": 345.0}, rel_tol=2e-3,
               source="Shigley 8e Example 6-9: S'e = 345 MPa, S_e = 0.798(0.858)345 = 236 MPa", kind="published"),
        Golden({"sut": "100 ksi", "finish": "machined", "loading": "axial"}, {"s_e": "33.9 ksi", "k_c": 0.85},
               rel_tol=2e-3, source="Shigley 8e Example 6-10: S_e = 0.797(1)0.850(0.5)(100) = 33.9 kpsi",
               kind="published"),
        Golden({"sut": "440 MPa", "finish": "machined", "loading": "bending", "diameter": "42 mm"},
               {"s_e": 165.0}, rel_tol=2e-3,
               source="Shigley 8e Example 6-14: S_e = 0.899(0.833)220 = 165 MPa", kind="published"),
        Golden({"sut": "600 MPa", "finish": "ground", "loading": "bending"}, raises="InputError",
               source="bending without diameter or k_b is refused", kind="hand"),
    ],
)
def endurance_limit_marin(sut, finish, loading, diameter, rotating, k_b_override, temperature, reliability, k_f_misc,
                          se_prime_test):
    warn = []
    ratio = temperature_ratio(temperature) if temperature is not None else 1.0
    if se_prime_test is not None:
        sut_used = sut
        se_p = se_prime_test
        kd = ratio
    else:
        sut_used = sut * ratio
        se_p = se_prime_steel_mpa(sut_used)
        kd = 1.0
        if sut_used > 1400.0:
            warn.append("Sut > 1400 MPa: S'e capped at 700 MPa (Eq. 6-8)")
    ka, _, _ = ka_value(finish, sut_used)
    if loading == "axial":
        kb = 1.0
        if k_b_override is not None and k_b_override != 1.0:
            warn.append("axial loading: k_b = 1 (Eq. 6-21); the given k_b was ignored")
    elif k_b_override is not None:
        kb = k_b_override
    else:
        if diameter is None:
            raise InputError(f"loading {loading!r} needs the diameter (or a k_b value)", field="diameter",
                             fix="pass diameter, e.g. '32 mm', or k_b from marin_size_factor")
        kb = kb_value(diameter if rotating else 0.370 * diameter)
    kc = KC[loading]
    ke, _ = ke_value(reliability)
    se = ka * kb * kc * kd * ke * k_f_misc * se_p
    return {"s_e": se, "se_prime": se_p, "sut_used": sut_used, "k_a": ka, "k_b": kb, "k_c": kc, "k_d": kd,
            "k_e": ke, "k_f": k_f_misc, "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 6) fatigue strength fraction f
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="fatigue_strength_fraction",
    title="Fatigue strength fraction f at 1000 cycles (Shigley Fig. 6-18 / Eqs. 6-10 to 6-12)",
    description="Fraction f of Sut that a steel specimen withstands at 1e3 cycles, used to draw the S-N line "
                "between 1e3 cycles (f Sut) and 1e6 cycles (S_e). Computed with the SAE estimate "
                "sigma'_F = Sut + 50 kpsi, which is how Shigley's Fig. 6-18 is constructed.",
    inputs=[Input("sut", "ksi", "minimum ultimate tensile strength", gt=0, max=200,
                  range_note="Fig. 6-18 covers 70 <= Sut <= 200 kpsi (below 70 kpsi f = 0.9 is used)",
                  fix="above 200 kpsi (1379 MPa) give f from test data")],
    outputs=[Output("f", "1", "fatigue strength fraction f = S'f(1e3 cycles) / Sut", sig=4),
             Output("sigma_f_prime", "ksi", "true fatigue strength coefficient estimate sigma'_F = Sut + 50 kpsi"),
             Output("b_specimen", "1", "Basquin exponent b of the specimen S-N line", sig=4)],
    formula=["sigma'_F = Sut + 50 kpsi (= Sut + 345 MPa)   (Eq. 6-11, SAE, steels with HB <= 500)",
             "b = -log(sigma'_F / S'e) / log(2 N_e),  S'e = 0.5 Sut, N_e = 1e6   (Eq. 6-12)",
             "f = (sigma'_F / Sut) (2e3)^b   (Eq. 6-10);  f = 0.9 when Sut < 70 kpsi (conservative)"],
    assumptions=["steel with Brinell hardness <= 500", "S'e = 0.5 Sut at N_e = 1e6 cycles",
                 "a real part with S_e < 0.5 Sut still uses this f (Shigley recommendation)"],
    citations=[shig6("Sec. 6-8, Eqs. (6-9) to (6-12) and Fig. 6-18, pp. 275-277")],
    confidence="high",
    tags=["fatigue", "s-n curve", "fatigue strength fraction", "f", "1000 cycles", "low cycle", "shigley"],
    golden=[
        Golden({"sut": "105 ksi"}, {"f": 0.837, "sigma_f_prime": 155.0, "b_specimen": -0.0746}, rel_tol=6e-4,
               source="Shigley 8e Sec. 6-8 worked text: Sut = 105 kpsi -> sigma'_F = 155 kpsi, b = -0.0746, "
                      "f = 0.837", kind="published"),
        Golden({"sut": "100 ksi"}, {"f": 0.844}, rel_tol=1e-3,
               source="Shigley 8e Example 6-9: Sut = 100 kpsi, f = 0.844 (Fig. 6-18)", kind="published"),
        Golden({"sut": "90 ksi"}, {"f": 0.86}, rel_tol=3e-3,
               source="Shigley 8e Example 6-2: Sut = 90 kpsi, f = 0.86 (read from Fig. 6-18)", kind="published"),
        Golden({"sut": "151 ksi"}, {"f": 0.795}, rel_tol=4e-3,
               source="Shigley 8e Example 6-15: Sut = 151 kpsi, f = 0.795 (read from Fig. 6-18)",
               kind="published"),
        Golden({"sut": "49 ksi"}, {"f": 0.9}, rel_tol=1e-12,
               source="Shigley 8e Example 6-8: since Sut = 49 < 70 kpsi, f = 0.9", kind="published"),
        Golden({"sut": "250 ksi"}, raises="RangeError", source="above the 200 kpsi limit of Fig. 6-18",
               kind="hand"),
    ],
)
def fatigue_strength_fraction(sut):
    f, sf, b, warn = strength_fraction_f(sut)
    return {"f": f, "sigma_f_prime": sf, "b_specimen": b, "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 7) S-N line (Shigley)
# --------------------------------------------------------------------------------------------------------
def sn_line(sut_mpa: float, se_mpa: float, f: float | None) -> tuple[float, float, float, list[str]]:
    """Return (a [MPa], b, f_used, warnings) of S_f = a N^b through (1e3, f Sut) and (1e6, S_e)."""
    warn: list[str] = []
    if f is None:
        f, _, _, warn = strength_fraction_f(convert(sut_mpa, "MPa", "ksi"))
    if not se_mpa < f * sut_mpa:
        raise RangeError(f"S_e = {se_mpa:.4g} MPa must be below f*Sut = {f * sut_mpa:.4g} MPa for a falling S-N line",
                         fix="check S_e (fully corrected endurance limit) and Sut; S_e is normally < 0.5 Sut")
    a = (f * sut_mpa) ** 2 / se_mpa
    b = -math.log10(f * sut_mpa / se_mpa) / 3.0
    return a, b, f, warn


def sn_life(sigma: float, sut: float, se: float, a: float, b: float, f: float) -> tuple[float, bool, str]:
    """Cycles to failure at completely reversed stress sigma (MPa) on the Shigley S-N model."""
    if sigma <= se:
        return 1.0e6, True, "infinite"
    if sigma >= sut:
        raise RangeError(f"reversed stress {sigma:.4g} MPa >= Sut = {sut:.4g} MPa: static failure in the first cycle",
                         fix="reduce the stress; fatigue life is not defined at or above Sut")
    if sigma <= f * sut:
        return (sigma / a) ** (1.0 / b), False, "high_cycle"
    # low-cycle line Eq. (6-17): S_f = Sut N^(log f / 3)
    return (sigma / sut) ** (3.0 / math.log10(f)), False, "low_cycle"


@calculator(
    id="sn_curve_estimate",
    title="S-N curve estimate for steel: strength at N cycles or life at a reversed stress",
    description="Shigley's stress-life line S_f = a N^b through (1e3, f Sut) and (1e6, S_e), with the low-cycle "
                "line S_f = Sut N^(log f/3) below 1e3 cycles. Give n_cycles to get the fatigue strength, or "
                "sigma_rev (completely reversed stress amplitude) to get the life.",
    inputs=[
        Input("sut", "MPa", "minimum ultimate tensile strength", gt=0, max="3000 MPa"),
        Input("s_e", "MPa", "fully corrected endurance limit of the part (from endurance_limit_marin)", gt=0),
        Input("f", "1", "fatigue strength fraction at 1e3 cycles (omit: computed from Sut, Fig. 6-18)",
              optional=True, gt=0.5, max=1.0),
        Input("n_cycles", "1", "number of cycles N (to get the fatigue strength)", optional=True, min=1),
        Input("sigma_rev", "MPa", "completely reversed stress amplitude (to get the life)", optional=True, gt=0),
    ],
    outputs=[
        Output("a", "MPa", "S-N coefficient a = (f Sut)^2 / S_e"),
        Output("b", "1", "S-N exponent b = -(1/3) log(f Sut / S_e)", sig=4),
        Output("f_used", "1", "fatigue strength fraction used", sig=4),
        Output("strength", "MPa", "fatigue strength S_f at n_cycles (or the given sigma_rev)"),
        Output("life_cycles", "1", "cycles to failure (or the given n_cycles); 1e6 when infinite_life is true"),
        Output("infinite_life", "bool", "true if the stress is at or below S_e (no fatigue failure predicted)"),
        Output("regime", "text", "low_cycle (N < 1e3), high_cycle (1e3..1e6) or infinite"),
    ],
    formula=["a = (f Sut)^2 / S_e;  b = -(1/3) log10(f Sut / S_e)   (Eqs. 6-14, 6-15)",
             "1e3 <= N <= 1e6: S_f = a N^b;  N = (sigma_rev / a)^(1/b)   (Eqs. 6-13, 6-16)",
             "1 <= N < 1e3: S_f = Sut N^(log10(f)/3)   (Eq. 6-17)",
             "N > 1e6 or sigma_rev <= S_e: S_f = S_e (infinite life)"],
    assumptions=["steel with an endurance limit at about 1e6 cycles", "completely reversed (zero-mean) stress; "
                 "use fatigue_life_with_mean_stress for a mean stress", "estimate only: real S-N data scatter "
                 "widely; three-digit answers overstate the accuracy (Shigley p. 278)"],
    constraints=[Constraint.exactly(1, ["n_cycles", "sigma_rev"])],
    citations=[shig6("Sec. 6-8, Eqs. (6-13) to (6-17), pp. 277-278; Examples 6-2, 6-8, 6-9")],
    confidence="high",
    accuracy="order-of-magnitude life estimate (log-scale S-N scatter)",
    tags=["fatigue", "s-n curve", "sn", "wohler", "fatigue life", "cycles to failure", "fatigue strength",
          "finite life", "shigley"],
    golden=[
        Golden({"sut": "90 ksi", "s_e": "45 ksi", "f": 0.86, "n_cycles": 1e4},
               {"a": "133.1 ksi", "b": -0.0785, "strength": "64.6 ksi"}, rel_tol=2e-3,
               source="Shigley 8e Example 6-2(b): a = 133.1 kpsi, b = -0.0785, S'f(1e4) = 64.6 kpsi",
               kind="published"),
        Golden({"sut": "90 ksi", "s_e": "45 ksi", "f": 0.86, "sigma_rev": "55 ksi"}, {"life_cycles": 77500},
               rel_tol=5e-3, source="Shigley 8e Example 6-2(c): N = (55/133.1)^(1/-0.0785) = 77 500 cycles",
               kind="published"),
        Golden({"sut": "49 ksi", "s_e": "16.3 ksi", "n_cycles": 70000},
               {"f_used": 0.9, "a": "119.3 ksi", "b": -0.1441, "strength": "23.9 ksi"}, rel_tol=2e-3,
               source="Shigley 8e Example 6-8: f = 0.9 (Sut < 70 kpsi), a = 119.3 kpsi, b = -0.1441, "
                      "S_f(70 000) = 23.9 kpsi", kind="published"),
        Golden({"sut": "690 MPa", "s_e": "236 MPa", "f": 0.844, "sigma_rev": "335.1 MPa"},
               {"a": 1437.0, "b": -0.1308, "life_cycles": 68000}, tol={"life_cycles": 1e-2}, rel_tol=1e-3,
               source="Shigley 8e Example 6-9: a = 1437 MPa, b = -0.1308, N = 68(10^3) cycles", kind="published"),
        Golden({"sut": "100 ksi", "s_e": "50 ksi", "f": 0.9, "n_cycles": 100},
               {"strength": "93.2170 ksi", "regime": "low_cycle"}, rel_tol=1e-5,
               source="hand: Eq. (6-17) S_f = 100*100^(log10(0.9)/3) = 100*10^(-0.0305051) = 93.2170 kpsi",
               kind="hand"),
        Golden({"sut": "100 ksi", "s_e": "50 ksi", "sigma_rev": "30 ksi"},
               {"infinite_life": True, "regime": "infinite"},
               source="hand: sigma_rev = 30 kpsi <= S_e = 50 kpsi -> infinite life", kind="hand"),
        Golden({"sut": "600 MPa", "s_e": "200 MPa"}, raises="InputError",
               source="exactly one of n_cycles / sigma_rev is required", kind="hand"),
    ],
)
def sn_curve_estimate(sut, s_e, f, n_cycles, sigma_rev):
    a, b, f_used, warn = sn_line(sut, s_e, f)
    if n_cycles is not None:
        n = n_cycles
        if n < 1e3:
            strength = sut * n ** (math.log10(f_used) / 3.0)
            regime = "low_cycle"
        elif n <= 1e6:
            strength = a * n ** b
            regime = "high_cycle"
        else:
            strength = s_e
            regime = "infinite"
            warn.append("N > 1e6: the endurance limit S_e applies (materials without an endurance limit, e.g. "
                        "aluminum, keep falling)")
        return {"a": a, "b": b, "f_used": f_used, "strength": strength, "life_cycles": n,
                "infinite_life": regime == "infinite", "regime": regime, "_warnings": warn}
    life, inf, regime = sn_life(sigma_rev, sut, s_e, a, b, f_used)
    if inf:
        warn.append("sigma_rev <= S_e: infinite life predicted; life_cycles = 1e6 is the endurance knee, not a "
                    "failure life")
    return {"a": a, "b": b, "f_used": f_used, "strength": sigma_rev, "life_cycles": life, "infinite_life": inf,
            "regime": regime, "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 8) Basquin
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="basquin_stress_life",
    title="Basquin stress-life law sigma_a = sigma'_f (2N)^b: life or strength",
    description="Completely reversed stress amplitude vs. reversals 2N with the fatigue strength coefficient "
                "sigma'_f and exponent b (material test constants). Give n_cycles for the strength, or sigma_a "
                "for the life.",
    inputs=[
        Input("sigma_f_prime", "MPa", "fatigue strength coefficient sigma'_f", gt=0),
        Input("b", "1", "fatigue strength (Basquin) exponent b", gt=-0.5, lt=0,
              range_note="metals typically -0.05 to -0.15", fix="b is negative, e.g. -0.085"),
        Input("n_cycles", "1", "cycles N (to get sigma_a)", optional=True, gt=0),
        Input("sigma_a", "MPa", "completely reversed stress amplitude (to get N)", optional=True, gt=0),
    ],
    outputs=[Output("sigma_a_out", "MPa", "stress amplitude (given or computed)"),
             Output("n_cycles_out", "1", "cycles to failure N (given or computed)"),
             Output("reversals", "1", "reversals to failure 2N")],
    formula=["sigma_a = sigma'_f (2N)^b", "2N = (sigma_a / sigma'_f)^(1/b)"],
    assumptions=["completely reversed loading, zero mean stress", "high-cycle (elastic) regime",
                 "constants from tests of the same material and condition"],
    constraints=[Constraint.exactly(1, ["n_cycles", "sigma_a"])],
    citations=[cite(BASQUIN1910, "the exponential law of endurance tests"),
               shig6("Sec. 6-8, Eq. (6-9) and the worked text following Eq. (6-12), p. 276")],
    confidence="high",
    tags=["fatigue", "basquin", "stress life", "s-n", "fatigue strength coefficient", "reversals"],
    golden=[
        Golden({"sigma_f_prime": "155 ksi", "b": -0.0746, "n_cycles": 1e6}, {"sigma_a_out": "52.5 ksi"},
               rel_tol=2e-3, source="Shigley 8e p. 276: sigma'_F = 155 kpsi, b = -0.0746 reproduces S'e = 52.5 kpsi "
                                    "at 1e6 cycles (b was derived from these two points)", kind="published"),
        Golden({"sigma_f_prime": "155 ksi", "b": -0.0746, "n_cycles": 1}, {"sigma_a_out": "147 ksi"},
               rel_tol=2e-3, source="Shigley 8e p. 276, Eq. (a): S'f = 155(2N)^-0.0746 = 147 N^-0.0746",
               kind="published"),
        Golden({"sigma_f_prime": "1000 MPa", "b": -0.1, "sigma_a": "398.107 MPa"},
               {"reversals": 1e4, "n_cycles_out": 5000}, rel_tol=1e-5,
               source="hand: 2N = (398.107/1000)^(1/-0.1) = 0.398107^-10 = 1e4 -> N = 5000", kind="hand"),
    ],
)
def basquin_stress_life(sigma_f_prime, b, n_cycles, sigma_a):
    if n_cycles is not None:
        return {"sigma_a_out": sigma_f_prime * (2.0 * n_cycles) ** b, "n_cycles_out": n_cycles,
                "reversals": 2.0 * n_cycles}
    if sigma_a >= sigma_f_prime:
        raise RangeError("sigma_a >= sigma'_f: less than one reversal to failure",
                         fix="sigma_a must be below the fatigue strength coefficient")
    rev = (sigma_a / sigma_f_prime) ** (1.0 / b)
    return {"sigma_a_out": sigma_a, "n_cycles_out": rev / 2.0, "reversals": rev}
