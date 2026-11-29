"""Stress concentration: notch sensitivity and fatigue notch factor Kf (Neuber, Heywood), theoretical stress
concentration factors Kt for common geometries (curve fits), and Shigley's first-iteration shaft Kt.

Kt curve fits have the form Kt = C1 + C2 (2h/D) + C3 (2h/D)^2 + C4 (2h/D)^3 with Ci = ci0 + ci1 sqrt(h/r)
+ ci2 (h/r), h = notch/step depth, r = root radius, D = larger dimension. Verification: see _refs.py; every set
is continuous at its h/r = 2 boundary to the printed precision except where noted, and agrees within 5% with
the Peterson-chart readings in Shigley's worked examples (goldens below).
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, convert, get_table

from ._refs import (HOWLAND1930, INGLIS1913, KIRSCH1898, PETERSON3, PILKEY_FSSM, ROARK8, cite, shig6, shig7)

# --------------------------------------------------------------------------------------------------------
# coefficient sets: {load: [(x_lo, x_hi, [(c0, c1, c2) for C1..C4]), ...]}
# --------------------------------------------------------------------------------------------------------
SHAFT_SHOULDER = {   # Pilkey (2005), round shaft with shoulder fillet
    "tension": [(0.1, 2.0, [(0.926, 1.157, -0.099), (0.012, -3.036, 0.961), (-0.302, 3.977, -1.744),
                            (0.365, -2.098, 0.878)]),
                (2.0, 20.0, [(1.200, 0.860, -0.022), (-1.805, -0.346, -0.038), (2.198, -0.486, 0.165),
                             (-0.593, -0.028, -0.106)])],
    "bending": [(0.1, 2.0, [(0.947, 1.206, -0.131), (0.022, -3.405, 0.915), (0.869, 1.777, -0.555),
                            (-0.810, 0.422, -0.260)]),
                (2.0, 20.0, [(1.232, 0.832, -0.008), (-3.813, 0.968, -0.260), (7.423, -4.868, 0.869),
                             (-3.839, 3.070, -0.600)])],
    "torsion": [(0.25, 4.0, [(0.905, 0.783, -0.075), (-0.437, -1.969, 0.553), (1.557, 1.073, -0.578),
                             (-1.061, 0.171, 0.086)])],
}
SHAFT_U_GROOVE = {   # Pilkey (2005), round shaft with U-shaped circumferential groove
    "tension": [(0.1, 2.0, [(0.89, 2.208, -0.094), (-0.923, -6.678, 1.638), (2.893, 6.448, -2.516),
                            (-1.912, -1.944, 0.963)]),
                (2.0, 50.0, [(1.037, 1.967, 0.002), (-2.679, -2.980, -0.053), (3.090, 2.124, 0.165),
                             (-0.424, -1.153, -0.106)])],
    "bending": [(0.25, 2.0, [(0.594, 2.958, -0.520), (0.422, -10.545, 2.692), (0.501, 14.375, -4.486),
                             (-0.613, -6.573, 2.177)]),
                (2.0, 50.0, [(0.965, 1.926, 0.0), (-2.773, -4.414, -0.017), (4.785, 4.681, 0.096),
                             (-1.995, -2.241, -0.074)])],
    "torsion": [(0.25, 2.0, [(0.966, 1.056, -0.022), (-0.192, -4.037, 0.674), (0.808, 5.321, -1.231),
                             (-0.567, -2.364, 0.566)]),
                (2.0, 50.0, [(1.089, 0.924, 0.018), (-1.504, -2.141, -0.047), (2.486, 2.289, 0.091),
                             (-1.056, -1.104, -0.059)])],
}
FLAT_FILLET = {      # Roark 8e (via mechanicalc.com), flat bar with opposite shoulder fillets
    "tension": [(0.1, 2.0, [(1.007, 1.000, -0.031), (-0.114, -0.585, 0.314), (0.241, -0.992, -0.271),
                            (-0.134, 0.577, -0.012)]),
                (2.0, 20.0, [(1.042, 0.982, -0.036), (-0.074, -0.156, -0.010), (-3.418, 1.220, -0.005),
                             (3.450, -2.046, 0.051)])],
    "in_plane_bending": [(0.1, 2.0, [(1.007, 1.000, -0.031), (-0.270, -2.404, 0.749), (0.677, 1.133, -0.904),
                                     (-0.414, 0.271, 0.186)]),
                         (2.0, 20.0, [(1.042, 0.982, -0.036), (-3.599, 1.619, -0.431), (6.084, -5.607, 1.158),
                                      (-2.527, 3.006, -0.691)])],
}
FLAT_FILLET_PILKEY = {   # independent cross-check set (Pilkey 2005 via amesweb.info); C4 sign corrected
    "tension": [(0.1, 2.0, [(1.006, 1.008, -0.044), (-0.115, -0.584, 0.315), (0.245, -1.006, -0.257),
                            (-0.135, 0.582, -0.017)]),
                (2.0, 20.0, [(1.020, 1.009, -0.048), (-0.065, -0.165, -0.007), (-3.459, 1.266, -0.016),
                             (3.505, -2.109, 0.069)])],
    "in_plane_bending": [(0.1, 2.0, [(1.006, 0.967, 0.013), (-0.270, -2.372, 0.708), (0.662, 1.157, -0.908),
                                     (-0.405, 0.249, 0.200)]),
                         (2.0, 20.0, [(1.058, 1.002, -0.038), (-3.652, 1.639, -0.436), (6.170, -5.687, 1.175),
                                      (-2.558, 3.046, -0.701)])],
}
FLAT_U_NOTCH = {     # Peterson 3e (via mechanicalc.com), flat bar with opposite U-notches
    "tension": [(0.1, 2.0, [(0.955, 2.169, -0.081), (-1.557, -4.046, 1.032), (4.013, 0.424, -0.748),
                            (-2.461, 1.538, -0.236)]),
                (2.0, 50.0, [(1.037, 1.991, 0.002), (-1.886, -2.181, -0.048), (0.649, 1.086, 0.142),
                             (1.218, -0.922, -0.086)])],
    "in_plane_bending": [(0.1, 2.0, [(1.024, 2.092, -0.051), (-0.630, -7.194, 1.288), (2.117, 8.574, -2.160),
                                     (-1.420, -3.494, 0.932)]),
                         (2.0, 50.0, [(1.113, 1.957, 0.0), (-2.579, -4.017, -0.013), (4.100, 3.922, 0.083),
                                      (-1.528, -1.893, -0.066)])],
}


def kt_fit(sets: dict, load: str, h_over_r: float, two_h_over_d: float, what: str) -> float:
    ranges = sets[load]
    lo, hi = ranges[0][0], ranges[-1][1]
    if not lo <= h_over_r <= hi:
        raise RangeError(f"h/r = {h_over_r:.4g} is outside the fitted range {lo:g} <= h/r <= {hi:g} for {what} "
                         f"({load})", fix="change the notch depth h or root radius r, or use FEA / Peterson charts")
    for x_lo, x_hi, coef in ranges:
        if x_lo <= h_over_r <= x_hi:
            s = math.sqrt(h_over_r)
            c = [c0 + c1 * s + c2 * h_over_r for c0, c1, c2 in coef]
            t = two_h_over_d
            return c[0] + c[1] * t + c[2] * t * t + c[3] * t ** 3
    raise RangeError("internal: no coefficient range matched")   # pragma: no cover


def kt_result(sets: dict, load: str, x: float, t: float, what: str, nominal: str) -> dict:
    """Run a fit and package the standard outputs; Kt below 1 (a fit artifact at extreme proportions) is
    raised to 1 with a warning, since the peak stress cannot be below the nominal stress here."""
    k = kt_fit(sets, load, x, t, what)
    w = []
    if k < 1.0:
        w.append(f"the curve fit gives Kt = {k:.4f} < 1 at these extreme proportions; Kt = 1 reported")
        k = 1.0
    return {"k_t": k, "h_over_r": x, "two_h_over_d": t, "nominal_stress": nominal, "_warnings": w}


def _geom(big, small, r, what):
    if not big > small:
        raise InputError(f"{what}: the larger dimension must exceed the smaller one", fix="check D > d")
    h = (big - small) / 2.0
    return h, h / r, 2.0 * h / big


FIT_NOTE = ("coefficients read from a public transcription of the cited book, checked for continuity at h/r = 2 "
            "and against Peterson-chart readings in Shigley's examples")

# --------------------------------------------------------------------------------------------------------
# 1) fatigue notch factor Kf
# --------------------------------------------------------------------------------------------------------
NEUBER_CITE = shig6("Sec. 6-10, Eqs. (6-31) to (6-35) and Figs. 6-20, 6-21, pp. 287-289")
HEYWOOD_CITE = shig6("Sec. 6-17, Eq. (6-78) and Table 6-15, pp. 326-327 (Heywood's modified Neuber equation)")


def neuber_sqrt_a_in(sut_ksi: float) -> float:
    """Shigley 8e Eq. (6-35): Neuber constant sqrt(a) in sqrt(in), Sut in kpsi (steels)."""
    s = sut_ksi
    return 0.245799 - 0.307794e-2 * s + 0.150874e-4 * s * s - 0.266978e-7 * s ** 3


@calculator(
    id="fatigue_notch_factor",
    title="Fatigue notch factor Kf from Kt: notch sensitivity q (Neuber, Heywood, cast iron, given q)",
    description="Fatigue stress-concentration factor Kf = 1 + q (Kt - 1) for a notch of radius r. Methods: "
                "Neuber with Shigley's sqrt(a) polynomial for steels (bending/axial, or torsion with Sut + 20 "
                "kpsi), Heywood's modified Neuber equation (hole / shoulder / groove), q = 0.20 for cast iron, "
                "or a known q.",
    inputs=[
        Input("kt", "1", "theoretical stress concentration factor Kt (or Kts for torsion)", gt=1, max=20,
              range_note="Kt = 1 means no notch (then Kf = 1)"),
        Input("method", description="notch-sensitivity method",
              choices={"neuber_steel": "Neuber equation, sqrt(a) from Shigley Eq. (6-35) (steels)",
                       "heywood_steel": "Heywood modified Neuber, Shigley Eq. (6-78) / Table 6-15 (steels)",
                       "cast_iron": "q = 0.20 for all grades of cast iron (Shigley p. 288)",
                       "given_q": "use the q you supply"}),
        Input("loading", description="loading for the Neuber method",
              choices={"bending_axial": "reversed bending or axial", "torsion": "torsion (Sut + 20 kpsi in Eq. 6-35)"},
              default="bending_axial", default_note="normal-stress notch sensitivity (Fig. 6-20)"),
        Input("notch_radius", "mm", "notch root radius r (Neuber and Heywood methods)", optional=True, gt=0),
        Input("sut", "MPa", "ultimate tensile strength (Neuber and Heywood methods)", optional=True, gt=0),
        Input("notch_type", description="notch type for Heywood", table="fatigue_fracture.heywood_notch_parameters",
              optional=True),
        Input("q", "1", "notch sensitivity (method given_q)", optional=True, min=0, max=1),
    ],
    outputs=[Output("k_f", "1", "fatigue stress concentration factor Kf", sig=4),
             Output("q_used", "1", "notch sensitivity q = (Kf - 1)/(Kt - 1)", sig=4),
             Output("sqrt_a", "mm^0.5", "Neuber/Heywood material constant sqrt(a) (0 for cast_iron/given_q)",
                    sig=4)],
    formula=["Kf = 1 + q (Kt - 1)   (Eq. 6-32)",
             "Neuber: q = 1/(1 + sqrt(a)/sqrt(r));  sqrt(a) [sqrt(in)] = 0.245799 - 0.307794e-2 Sut "
             "+ 0.150874e-4 Sut^2 - 0.266978e-7 Sut^3, Sut in kpsi (+20 kpsi for torsion)   (Eqs. 6-34, 6-35)",
             ("Heywood: Kf = Kt / (1 + (2 (Kt - 1)/Kt) sqrt(a)/sqrt(r)), sqrt(a) = coeff/Sut (Table 6-15)",
              HEYWOOD_CITE),
             "Heywood gives Kf < 1 (q < 0) when sqrt(a)/sqrt(r) > Kt/2; q = 0 already means no notch effect "
             "(Kf = 1) and q is between 0 and 1 (Eq. 6-31, p. 287), so Kf < 1 is refused (radius too small for "
             "the equation)",
             "cast iron: q = 0.20"],
    assumptions=["high-cycle fatigue of steels (Neuber, Heywood) or cast iron", "the test data behind Fig. 6-20 "
                 "scatter widely; Kf = Kt is the safe choice when in doubt (Shigley p. 288)",
                 "Neuber torsion rule (Sut + 20 kpsi) is stated for low-alloy steels"],
    citations=[NEUBER_CITE],
    confidence="high",
    accuracy="notch-sensitivity data scatter (Shigley Fig. 6-20); Heywood Kf COV 0.10-0.15 (Table 6-15)",
    tags=["fatigue", "notch sensitivity", "q", "kf", "fatigue stress concentration factor", "neuber",
          "heywood", "notch", "stress concentration", "fillet"],
    golden=[
        Golden({"kt": 1.65, "method": "neuber_steel", "notch_radius": "3 mm", "sut": "690 MPa"},
               {"k_f": 1.55, "sqrt_a": 0.313}, rel_tol=2e-3,
               source="Shigley 8e Example 6-6(b): sqrt(a) = 0.0622 sqrt(in) = 0.313 sqrt(mm), "
                      "Kf = 1 + 0.65/(1 + 0.313/sqrt(3)) = 1.55", kind="published"),
        Golden({"kt": 1.68, "method": "neuber_steel", "notch_radius": "0.11 in", "sut": "105 ksi"},
               {"q_used": 0.85, "k_f": 1.58}, rel_tol=2e-3,
               source="Shigley 8e Example 7-1: q = 0.85 (Fig. 6-20), Kf = 1 + 0.85(1.68 - 1) = 1.58",
               kind="published"),
        Golden({"kt": 1.65, "method": "heywood_steel", "notch_radius": "3 mm", "sut": "690 MPa",
                "notch_type": "shoulder"}, {"k_f": 1.51, "q_used": 0.785}, rel_tol=3e-3,
               source="Shigley 8e Example 6-18: sqrt(a) = 139/690 = 0.2014 sqrt(mm), Kf = 1.51, q = 0.785",
               kind="published"),
        Golden({"kt": 2.18, "method": "heywood_steel", "notch_radius": "0.1875 in", "sut": "87.6 ksi",
                "notch_type": "transverse_hole"}, {"k_f": 1.91}, rel_tol=3e-3,
               source="Shigley 8e Example 6-21: sqrt(a) = 5/87.6 = 0.0571, Kf = 2.18/(1 + 2(1.18/2.18)(0.0571/"
                      "sqrt(0.1875))) = 1.91", kind="published"),
        Golden({"kt": 2.0, "method": "heywood_steel", "notch_radius": "1 mm", "sut": "416 MPa",
                "notch_type": "groove"}, {"sqrt_a": 0.25, "k_f": 1.6, "q_used": 0.6}, rel_tol=1e-9,
               source="hand, Eq. (6-78) + Table 6-15: sqrt(a) = 104/416 = 0.25 sqrt(mm); Kf = 2/(1 + 2(1/2)(0.25/1)) "
                      "= 2/1.25 = 1.6; q = 0.6/1 = 0.6", kind="hand"),
        Golden({"kt": 2.0, "method": "heywood_steel", "notch_radius": "0.1 mm", "sut": "300 MPa",
                "notch_type": "groove"}, raises="RangeError",
               source="hand: sqrt(a) = 104/300 = 0.3467, sqrt(a)/sqrt(r) = 0.3467/0.3162 = 1.096 > Kt/2 = 1, so "
                      "Eq. (6-78) gives Kf = 2/2.096 = 0.954 < 1 (q = -0.046): a notch cannot raise fatigue strength "
                      "(Shigley p. 287: q = 0 means Kf = 1, no notch sensitivity): refused", kind="hand"),
        Golden({"kt": 1.8, "method": "heywood_steel", "notch_radius": "0.02 mm", "sut": "690 MPa",
                "notch_type": "transverse_hole"}, raises="RangeError",
               source="hand: sqrt(a) = 174/690 = 0.2522, /sqrt(0.02) = 1.783 > Kt/2 = 0.9 -> Kf = 0.696 < 1: refused",
               kind="hand"),
        Golden({"kt": 2.45, "method": "cast_iron"}, {"k_f": 1.29, "q_used": 0.2}, rel_tol=1e-9,
               source="Shigley 8e Example 6-13: Kf = 1 + 0.20(2.45 - 1) = 1.29", kind="published"),
        Golden({"kt": 3.0, "method": "given_q", "q": 0.5}, {"k_f": 2.0}, rel_tol=1e-12,
               source="hand: Kf = 1 + 0.5*(3 - 1) = 2.0", kind="hand"),
        Golden({"kt": 2.0, "method": "neuber_steel", "sut": "600 MPa"}, raises="InputError",
               source="Neuber needs the notch radius", kind="hand"),
    ],
)
def fatigue_notch_factor(kt, method, loading, notch_radius, sut, notch_type, q):
    warn = []
    sqrt_a_mm = 0.0
    if method == "given_q":
        if q is None:
            raise InputError("method 'given_q' needs q", field="q", fix="pass q between 0 and 1")
        qq = q
        kf = 1.0 + qq * (kt - 1.0)
    elif method == "cast_iron":
        qq = 0.20
        kf = 1.0 + qq * (kt - 1.0)
    else:
        if notch_radius is None or sut is None:
            raise InputError(f"method {method!r} needs notch_radius and sut", field="notch_radius",
                             fix="pass notch_radius (e.g. '3 mm') and sut (e.g. '690 MPa')")
        if notch_radius > 4.0:
            warn.append("r > 4 mm (0.16 in) is beyond the notch radii of Shigley Figs. 6-20/6-21; q tends to 1, "
                        "Kf close to Kt (conservative)")
        if method == "neuber_steel":
            s_ksi = convert(sut, "MPa", "ksi") + (20.0 if loading == "torsion" else 0.0)
            if not 50.0 <= s_ksi <= 250.0:
                raise RangeError(f"effective Sut = {s_ksi:.4g} kpsi is outside 50-250 kpsi, where the cubic "
                                 "Eq. (6-35) stays positive and near the Fig. 6-20 data (60-200 kpsi)",
                                 fix="use method 'heywood_steel' or 'given_q', or Kf = Kt (conservative)")
            if not 60.0 <= s_ksi <= 200.0:
                warn.append("Sut outside the 60-200 kpsi curves of Shigley Fig. 6-20: q extrapolated")
            sqrt_a_mm = convert(neuber_sqrt_a_in(s_ksi), "in^0.5", "mm^0.5")
            qq = 1.0 / (1.0 + sqrt_a_mm / math.sqrt(notch_radius))
            kf = 1.0 + qq * (kt - 1.0)
        else:
            if notch_type is None:
                raise InputError("method 'heywood_steel' needs notch_type", field="notch_type",
                                 fix="transverse_hole, shoulder or groove")
            coeff = get_table("fatigue_fracture.heywood_notch_parameters").value("coeff_si", {"notch_type": notch_type})
            sqrt_a_mm = coeff / sut
            ratio = sqrt_a_mm / math.sqrt(notch_radius)
            kf = kt / (1.0 + 2.0 * (kt - 1.0) / kt * ratio)
            qq = (kf - 1.0) / (kt - 1.0)
            if kf < 1.0:
                raise RangeError(f"Heywood's Eq. (6-78) gives Kf = {kf:.4g} < 1 (q = {qq:.3g} < 0) for r = "
                                 f"{notch_radius:.4g} mm: sqrt(a)/sqrt(r) = {ratio:.4g} > Kt/2 = {kt / 2:.4g}, so "
                                 "the notch is too sharp for the equation (outside its data range). A notch "
                                 "cannot raise fatigue strength: q = 0 already means Kf = 1 (Shigley Eq. 6-31, "
                                 "p. 287)",
                                 fix="use Kf = Kt (conservative; Shigley p. 288: 'always safe to use Kf = Kt if "
                                     "there is any doubt'), i.e. method 'given_q' with q = 1, or notch-fatigue test "
                                     "data for this material and radius")
    return {"k_f": kf, "q_used": qq, "sqrt_a": sqrt_a_mm, "_warnings": warn}


# --------------------------------------------------------------------------------------------------------
# 2) Kt calculators
# --------------------------------------------------------------------------------------------------------
def _kt_outputs(nominal):
    return [Output("k_t", "1", "theoretical stress concentration factor Kt (peak / nominal)", sig=4),
            Output("h_over_r", "1", "notch depth over root radius h/r", sig=4),
            Output("two_h_over_d", "1", "2h/D", sig=4),
            Output("nominal_stress", "text", "nominal stress the Kt multiplies: " + nominal)]


SHAFT_NOMINAL = {"tension": "sigma_nom = 4P/(pi d^2)", "bending": "sigma_nom = 32M/(pi d^3)",
                 "torsion": "tau_nom = 16T/(pi d^3)"}
BAR_NOMINAL = {"tension": "sigma_nom = P/(t d)", "in_plane_bending": "sigma_nom = 6M/(t d^2)"}


@calculator(
    id="kt_shaft_shoulder_fillet",
    title="Kt of a stepped round shaft with shoulder fillet (tension, bending, torsion)",
    description="Theoretical stress concentration factor at the fillet of a round shaft stepping from diameter "
                "D to d with fillet radius r, by curve fit of Peterson's charts (h = (D - d)/2). Nominal stress "
                "on the small diameter d.",
    inputs=[Input("big_diameter", "mm", "larger shaft diameter D", gt=0),
            Input("small_diameter", "mm", "smaller shaft diameter d", gt=0),
            Input("fillet_radius", "mm", "fillet radius r", gt=0),
            Input("loading", description="load type", choices=SHAFT_NOMINAL)],
    outputs=_kt_outputs("tension 4P/(pi d^2), bending 32M/(pi d^3), torsion 16T/(pi d^3)"),
    formula=["h = (D - d)/2;  Kt = C1 + C2 (2h/D) + C3 (2h/D)^2 + C4 (2h/D)^3;  Ci = a + b sqrt(h/r) + c h/r",
             "valid: tension/bending 0.1 <= h/r <= 20; torsion 0.25 <= h/r <= 4"],
    assumptions=["linear-elastic, isotropic", "shoulder long enough that the step is fully developed",
                 "curve fit to Peterson's charts; " + FIT_NOTE],
    constraints=[Constraint("big_diameter > small_diameter", lambda v: v["big_diameter"] > v["small_diameter"],
                            fix="D is the larger diameter")],
    citations=[cite(PILKEY_FSSM, "stress concentration curve fits: round shaft with shoulder fillet in tension, "
                                 "bending and torsion", note="coefficients via amesweb.info transcription"),
               cite(PETERSON3, "Ch. 3 (shoulder fillets), source charts of the fits")],
    confidence="medium",
    accuracy="fits run up to ~4% above the Peterson-chart readings in Shigley's examples",
    tags=["stress concentration", "kt", "shaft", "shoulder", "fillet", "stepped shaft", "peterson", "notch"],
    golden=[
        Golden({"big_diameter": "1.65 in", "small_diameter": "1.100 in", "fillet_radius": "0.11 in",
                "loading": "bending"}, {"k_t": 1.68}, rel_tol=4.5e-2,
               source="Shigley 8e Example 7-1: Kt = 1.68 read from Fig. A-15-9 (D/d = 1.50, r/d = 0.10); fit within "
                      "4.5% of the chart reading", kind="published"),
        Golden({"big_diameter": "1.65 in", "small_diameter": "1.100 in", "fillet_radius": "0.11 in",
                "loading": "torsion"}, {"k_t": 1.42}, rel_tol=1e-2,
               source="Shigley 8e Example 7-1: Kts = 1.42 read from Fig. A-15-8", kind="published"),
        Golden({"big_diameter": "38 mm", "small_diameter": "32 mm", "fillet_radius": "3 mm", "loading": "bending"},
               {"k_t": 1.65}, rel_tol=3e-2,
               source="Shigley 8e Example 6-6: Kt = 1.65 read from Fig. A-15-9 (D/d = 1.1875, r/d = 0.09375)",
               kind="published"),
        Golden({"big_diameter": "2 in", "small_diameter": "1.625 in", "fillet_radius": "0.16 in",
                "loading": "torsion"}, {"k_t": 1.35}, rel_tol=2.5e-2,
               source="Shigley 8e Example 7-2: Kts = 1.35 read from Fig. A-15-8", kind="published"),
        Golden({"big_diameter": "60 mm", "small_diameter": "50 mm", "fillet_radius": "5 mm", "loading": "tension"},
               {"k_t": 1.6898472, "h_over_r": 1.0}, rel_tol=1e-6,
               source="hand: h/r = 1, 2h/D = 1/6; C = (1.984, -2.063, 1.931, -0.855); Kt = 1.984 - 2.063/6 "
                      "+ 1.931/36 - 0.855/216 = 1.6898472", kind="hand"),
        Golden({"big_diameter": "60 mm", "small_diameter": "50 mm", "fillet_radius": "0.1 mm",
                "loading": "bending"}, raises="RangeError", source="h/r = 50 > 20: outside the fit", kind="hand"),
    ],
)
def kt_shaft_shoulder_fillet(big_diameter, small_diameter, fillet_radius, loading):
    _, x, t = _geom(big_diameter, small_diameter, fillet_radius, "shaft shoulder")
    return kt_result(SHAFT_SHOULDER, loading, x, t, "shaft shoulder fillet",
                     SHAFT_NOMINAL[loading] + ", d = small diameter")


@calculator(
    id="kt_shaft_u_groove",
    title="Kt of a round shaft with a U-shaped circumferential groove (tension, bending, torsion)",
    description="Theoretical stress concentration factor at the root of a U-shaped (round-bottom) groove in a "
                "shaft of outside diameter D, root diameter d and groove radius r (h = (D - d)/2), by curve fit "
                "of Peterson's charts. Nominal stress on the root diameter d.",
    inputs=[Input("outer_diameter", "mm", "shaft diameter D away from the groove", gt=0),
            Input("root_diameter", "mm", "diameter d at the groove root", gt=0),
            Input("groove_radius", "mm", "groove bottom radius r", gt=0),
            Input("loading", description="load type", choices=SHAFT_NOMINAL)],
    outputs=_kt_outputs("tension 4P/(pi d^2), bending 32M/(pi d^3), torsion 16T/(pi d^3), d = root diameter"),
    formula=["h = (D - d)/2;  Kt = C1 + C2 (2h/D) + C3 (2h/D)^2 + C4 (2h/D)^3;  Ci = a + b sqrt(h/r) + c h/r",
             "valid: tension 0.1 <= h/r <= 50; bending and torsion 0.25 <= h/r <= 50"],
    assumptions=["U-shaped groove (semicircular bottom, width about 2r)", "linear-elastic",
                 "curve fit to Peterson's charts; " + FIT_NOTE],
    constraints=[Constraint("outer_diameter > root_diameter", lambda v: v["outer_diameter"] > v["root_diameter"],
                            fix="D is the outside diameter, d the root diameter")],
    citations=[cite(PILKEY_FSSM, "stress concentration curve fits: U-shaped circumferential groove in a round "
                                 "shaft", note="coefficients via amesweb.info transcription"),
               cite(PETERSON3, "Ch. 2 (notches and grooves), source charts of the fits")],
    confidence="medium",
    accuracy="curve fit to Peterson charts, a few percent; the two h/r ranges differ by up to ~4% at h/r = 2 "
             "for bending with 2h/D >= 0.4",
    tags=["stress concentration", "kt", "shaft", "groove", "u-groove", "circumferential groove", "o-ring groove",
          "peterson", "notch"],
    golden=[
        Golden({"outer_diameter": "50 mm", "root_diameter": "40 mm", "groove_radius": "5 mm", "loading": "tension"},
               {"k_t": 2.061256}, rel_tol=1e-6,
               source="hand: h/r = 1, 2h/D = 0.2; C = (3.004, -5.963, 6.825, -2.893); "
                      "Kt = 3.004 - 1.1926 + 0.273 - 0.023144 = 2.061256", kind="hand"),
        Golden({"outer_diameter": "50 mm", "root_diameter": "42 mm", "groove_radius": "1 mm", "loading": "bending"},
               {"k_t": 3.294211}, rel_tol=1e-6,
               source="hand: h/r = 4, 2h/D = 0.16; C = (4.817, -11.669, 14.531, -6.773); "
                      "Kt = 4.817 - 1.86704 + 0.371994 - 0.027742 = 3.294211", kind="hand"),
        Golden({"outer_diameter": "50 mm", "root_diameter": "49.9 mm", "groove_radius": "5 mm",
                "loading": "torsion"}, raises="RangeError", source="h/r = 0.01 below the fitted range", kind="hand"),
    ],
)
def kt_shaft_u_groove(outer_diameter, root_diameter, groove_radius, loading):
    _, x, t = _geom(outer_diameter, root_diameter, groove_radius, "shaft groove")
    return kt_result(SHAFT_U_GROOVE, loading, x, t, "shaft U-groove", SHAFT_NOMINAL[loading] + ", d = root diameter")


@calculator(
    id="kt_flat_bar_shoulder_fillet",
    title="Kt of a flat bar with opposite shoulder fillets (tension, in-plane bending)",
    description="Theoretical stress concentration factor of a flat bar stepping from width D to width d with "
                "two opposite fillets of radius r (h = (D - d)/2), by curve fit of Peterson's charts. Nominal "
                "stress on the narrow width d (thickness t).",
    inputs=[Input("wide_width", "mm", "larger width D", gt=0),
            Input("narrow_width", "mm", "smaller width d", gt=0),
            Input("fillet_radius", "mm", "fillet radius r", gt=0),
            Input("loading", description="load type", choices=BAR_NOMINAL)],
    outputs=_kt_outputs("tension P/(t d), in-plane bending 6M/(t d^2)"),
    formula=["h = (D - d)/2;  Kt = C1 + C2 (2h/D) + C3 (2h/D)^2 + C4 (2h/D)^3;  Ci = a + b sqrt(h/r) + c h/r",
             "valid: 0.1 <= h/r <= 20"],
    assumptions=["linear-elastic", "wide section long enough for the step to be fully developed",
                 "curve fit to Peterson's charts; " + FIT_NOTE],
    constraints=[Constraint("wide_width > narrow_width", lambda v: v["wide_width"] > v["narrow_width"],
                            fix="D is the larger width")],
    citations=[cite(ROARK8, "Table of stress concentration factors (curve fits): flat bar with opposite shoulder "
                            "fillets, tension and in-plane bending", note="coefficients via mechanicalc.com "
                            "transcription; cross-checked against the Pilkey (2005) set"),
               cite(PILKEY_FSSM, "independent cross-check coefficient set (one C4 sign corrected for continuity)")],
    confidence="medium",
    accuracy="curve fit to Peterson charts; the Roark and Pilkey sets agree within about 1%",
    tags=["stress concentration", "kt", "flat bar", "plate", "shoulder", "fillet", "stepped bar", "peterson",
          "3d printed part", "bracket"],
    golden=[
        Golden({"wide_width": "50 mm", "narrow_width": "40 mm", "fillet_radius": "5 mm", "loading": "tension"},
               {"k_t": 1.861568}, rel_tol=1e-6,
               source="hand: h/r = 1, 2h/D = 0.2; C = (1.976, -0.385, -1.022, 0.431); "
                      "Kt = 1.976 - 0.077 - 0.04088 + 0.003448 = 1.861568", kind="hand"),
        Golden({"wide_width": "50 mm", "narrow_width": "40 mm", "fillet_radius": "5 mm",
                "loading": "in_plane_bending"}, {"k_t": 1.627584}, rel_tol=1e-6,
               source="hand: h/r = 1, 2h/D = 0.2; C = (1.976, -1.925, 0.906, 0.043); "
                      "Kt = 1.976 - 0.385 + 0.03624 + 0.000344 = 1.627584", kind="hand"),
        Golden({"wide_width": "40 mm", "narrow_width": "50 mm", "fillet_radius": "5 mm", "loading": "tension"},
               raises="InputError", source="D must exceed d", kind="hand"),
    ],
)
def kt_flat_bar_shoulder_fillet(wide_width, narrow_width, fillet_radius, loading):
    _, x, t = _geom(wide_width, narrow_width, fillet_radius, "flat bar fillet")
    return kt_result(FLAT_FILLET, loading, x, t, "flat-bar shoulder fillet", BAR_NOMINAL[loading] + ", d = narrow width")


@calculator(
    id="kt_flat_bar_u_notches",
    title="Kt of a flat bar with two opposite U-notches (tension, in-plane bending)",
    description="Theoretical stress concentration factor of a flat bar of width D with two opposite U-shaped "
                "(round-bottom) edge notches leaving a net width d, root radius r (h = notch depth = (D - d)/2), "
                "by curve fit of Peterson's charts. Nominal stress on the net width d.",
    inputs=[Input("full_width", "mm", "bar width D away from the notches", gt=0),
            Input("net_width", "mm", "net width d between the notch roots", gt=0),
            Input("notch_radius", "mm", "notch root radius r", gt=0),
            Input("loading", description="load type", choices=BAR_NOMINAL)],
    outputs=_kt_outputs("tension P/(t d), in-plane bending 6M/(t d^2), d = net width"),
    formula=["h = (D - d)/2;  Kt = C1 + C2 (2h/D) + C3 (2h/D)^2 + C4 (2h/D)^3;  Ci = a + b sqrt(h/r) + c h/r",
             "valid: 0.1 <= h/r <= 50"],
    assumptions=["U-notch (semicircular bottom)", "linear-elastic", "curve fit to Peterson's charts; " + FIT_NOTE],
    constraints=[Constraint("full_width > net_width", lambda v: v["full_width"] > v["net_width"],
                            fix="D is the full width, d the net width")],
    citations=[cite(PETERSON3, "Ch. 2 (notches): opposite U-notches in a finite-width plate, tension and in-plane "
                               "bending, curve-fit equations", note="coefficients via mechanicalc.com transcription")],
    confidence="medium",
    accuracy="curve fit to Peterson charts, a few percent; the two h/r ranges differ by up to ~2.5% at h/r = 2",
    tags=["stress concentration", "kt", "flat bar", "plate", "notch", "u-notch", "edge notch", "peterson"],
    golden=[
        Golden({"full_width": "50 mm", "net_width": "40 mm", "notch_radius": "5 mm", "loading": "tension"},
               {"k_t": 2.267088}, rel_tol=1e-6,
               source="hand: h/r = 1, 2h/D = 0.2; C = (3.043, -4.571, 3.689, -1.159); "
                      "Kt = 3.043 - 0.9142 + 0.14756 - 0.009272 = 2.267088", kind="hand"),
        Golden({"full_width": "50 mm", "net_width": "40 mm", "notch_radius": "5 mm", "loading": "in_plane_bending"},
               {"k_t": 2.067184}, rel_tol=1e-6,
               source="hand: h/r = 1, 2h/D = 0.2; C = (3.065, -6.536, 8.531, -3.982); "
                      "Kt = 3.065 - 1.3072 + 0.34124 - 0.031856 = 2.067184", kind="hand"),
    ],
)
def kt_flat_bar_u_notches(full_width, net_width, notch_radius, loading):
    _, x, t = _geom(full_width, net_width, notch_radius, "flat bar U-notches")
    return kt_result(FLAT_U_NOTCH, loading, x, t, "flat-bar U-notches", BAR_NOMINAL[loading] + ", d = net width")


@calculator(
    id="kt_plate_circular_hole",
    title="Kt of a circular hole in a plate (finite-width strip in tension, or infinite plate)",
    description="Theoretical stress concentration factor of a central circular hole. With plate_width: "
                "finite-width strip in uniaxial tension (Howland solution, curve fit), Kt on the net section and "
                "on the gross section. Without plate_width: infinite plate (Kirsch), with optional biaxial stress "
                "ratio sigma2/sigma1 (pure shear = -1).",
    inputs=[Input("hole_diameter", "mm", "hole diameter d", gt=0),
            Input("plate_width", "mm", "plate width W (omit for an infinite plate)", optional=True, gt=0),
            Input("biaxial_ratio", "1", "transverse/axial stress ratio sigma2/sigma1 (infinite plate only)",
                  default=0.0, min=-1, max=1, default_note="uniaxial tension")],
    outputs=[Output("kt_net", "1", "Kt based on the net-section stress P/((W - d) t) (= Kt for infinite plate)",
                    sig=4),
             Output("kt_gross", "1", "Kt based on the gross-section stress P/(W t) (= Kt for infinite plate)",
                    sig=4),
             Output("d_over_w", "1", "hole diameter / plate width (0 for infinite plate)", sig=4)],
    formula=[("infinite plate: sigma_max = 3 sigma1 - sigma2 -> Kt = 3 - sigma2/sigma1", cite(KIRSCH1898, "circular "
                                                                                             "hole solution")),
             ("finite strip, tension: Kt_net = 3.00 - 3.13 (d/W) + 3.66 (d/W)^2 - 1.53 (d/W)^3; Kt_gross = Kt_net/"
              "(1 - d/W)", cite(ROARK8, "Table of stress concentration factors: central circular hole in a "
                                        "finite-width plate in tension (fit of Howland 1930)"))],
    assumptions=["linear-elastic, thin plate (plane stress)", "hole far from the plate ends",
                 "finite width: uniaxial tension only"],
    constraints=[Constraint("hole_diameter < plate_width", lambda v: v["plate_width"] is None
                            or v["hole_diameter"] < v["plate_width"], fix="the hole must be narrower than the plate"),
                 Constraint("biaxial_ratio only for an infinite plate", lambda v: v["plate_width"] is None
                            or v["biaxial_ratio"] == 0.0, fix="omit plate_width, or set biaxial_ratio to 0")],
    citations=[cite(HOWLAND1930, "finite-width strip with a circular hole"),
               shig6("Examples 6-13 and 6-21 (Kt read from Table A-15-1, net-section basis)")],
    confidence="medium",
    accuracy="infinite plate exact; finite-width fit within ~1% of the Shigley chart readings",
    tags=["stress concentration", "kt", "hole", "circular hole", "plate", "bolt hole", "kirsch", "howland",
          "3d printed part"],
    golden=[
        Golden({"hole_diameter": "0.25 in", "plate_width": "1 in"}, {"kt_net": 2.45}, rel_tol=1.5e-2,
               source="Shigley 8e Example 6-13: d/w = 0.25, Kt = 2.45 read from Table A-15-1 (fit 2.42)",
               kind="published"),
        Golden({"hole_diameter": "0.375 in", "plate_width": "0.75 in"}, {"kt_net": 2.18}, rel_tol=1.5e-2,
               source="Shigley 8e Example 6-21: d/w = 0.50, Kt = 2.18 read from Table A-15-1 (fit 2.159)",
               kind="published"),
        Golden({"hole_diameter": "10 mm"}, {"kt_net": 3.0}, rel_tol=1e-12,
               source="Kirsch (1898): uniaxial tension, infinite plate, sigma_max = 3 sigma", kind="published"),
        Golden({"hole_diameter": "10 mm", "biaxial_ratio": -1}, {"kt_net": 4.0}, rel_tol=1e-12,
               source="hand: pure shear sigma2 = -sigma1 -> Kt = 3 - (-1) = 4", kind="hand"),
        Golden({"hole_diameter": "10 mm", "plate_width": "40 mm"}, {"kt_net": 2.42234375, "kt_gross": 3.229792},
               rel_tol=1e-6, source="hand: d/W = 0.25: 3 - 0.7825 + 0.22875 - 0.02390625 = 2.42234375; gross = "
                                    "2.42234375/0.75 = 3.229792", kind="hand"),
        Golden({"hole_diameter": "50 mm", "plate_width": "40 mm"}, raises="InputError",
               source="hole wider than plate", kind="hand"),
    ],
)
def kt_plate_circular_hole(hole_diameter, plate_width, biaxial_ratio):
    if plate_width is None:
        k = 3.0 - biaxial_ratio
        return {"kt_net": k, "kt_gross": k, "d_over_w": 0.0}
    lam = hole_diameter / plate_width
    w = []
    if lam > 0.5:
        w.append("d/W > 0.5: beyond the largest ratio checked against a published chart reading here")
    ktn = 3.00 - 3.13 * lam + 3.66 * lam ** 2 - 1.53 * lam ** 3
    return {"kt_net": ktn, "kt_gross": ktn / (1.0 - lam), "d_over_w": lam, "_warnings": w}


@calculator(
    id="kt_elliptical_hole",
    title="Kt of an elliptical hole (or slot/crack-like notch) in an infinite plate in tension",
    description="Inglis solution: peak stress at the end of the axis perpendicular to the load, Kt = 1 + 2a/b, "
                "with a the semi-axis perpendicular to the load and b the semi-axis along the load; also the root "
                "radius rho = b^2/a (Kt = 1 + 2 sqrt(a/rho)).",
    inputs=[Input("semi_axis_a", "mm", "semi-axis perpendicular to the applied stress", gt=0),
            Input("semi_axis_b", "mm", "semi-axis parallel to the applied stress", gt=0)],
    outputs=[Output("k_t", "1", "Kt = sigma_max / sigma_applied", sig=5),
             Output("root_radius", "mm", "radius of curvature at the critical point rho = b^2/a")],
    formula=["Kt = 1 + 2 a/b = 1 + 2 sqrt(a/rho)", "rho = b^2/a"],
    assumptions=["infinite plate, uniform uniaxial remote tension perpendicular to a", "linear-elastic",
                 "as b -> 0 Kt -> infinity: use fracture mechanics (stress_intensity_factor) for cracks"],
    citations=[cite(INGLIS1913, "elliptical hole in an infinite plate")],
    confidence="high",
    tags=["stress concentration", "kt", "elliptical hole", "slot", "inglis", "plate", "notch"],
    golden=[
        Golden({"semi_axis_a": "10 mm", "semi_axis_b": "10 mm"}, {"k_t": 3.0}, rel_tol=1e-12,
               source="hand: circle a = b -> Kt = 1 + 2 = 3 (Kirsch limit)", kind="hand"),
        Golden({"semi_axis_a": "30 mm", "semi_axis_b": "10 mm"}, {"k_t": 7.0, "root_radius": 3.333333},
               rel_tol=1e-6, source="hand: Kt = 1 + 2*30/10 = 7; rho = 10^2/30 = 3.333333 mm", kind="hand"),
    ],
)
def kt_elliptical_hole(semi_axis_a, semi_axis_b):
    w = []
    k = 1.0 + 2.0 * semi_axis_a / semi_axis_b
    if k > 20:
        w.append("very sharp ellipse (Kt > 20): local yielding/cracking; use fracture mechanics")
    return {"k_t": k, "root_radius": semi_axis_b ** 2 / semi_axis_a, "_warnings": w}


@calculator(
    id="kt_shaft_first_iteration",
    title="First-iteration shaft Kt: fillets, keyseats, retaining-ring grooves (Shigley Table 7-1)",
    description="Typical Kt for a shoulder fillet (sharp or well rounded), end-mill or sled-runner keyseat, or "
                "retaining-ring groove, for the first shaft-design iteration before dimensions are known.",
    inputs=[Input("feature", description="shaft feature", table="fatigue_fracture.shaft_kt_first_iteration"),
            Input("loading", description="load type", choices={"bending": "bending", "torsion": "torsion",
                                                                "axial": "axial"})],
    outputs=[Output("k_t", "1", "first-iteration Kt (Kts for torsion)", sig=3)],
    formula=["Kt = Table 7-1(feature, loading)"],
    assumptions=["estimates only, for use before actual dimensions are known (Shigley's explicit warning)",
                 "for a quick conservative first pass take Kf = Kt"],
    citations=[shig7("Sec. 7-4, Table 7-1, p. 361")],
    confidence="high",
    tags=["stress concentration", "kt", "shaft", "keyway", "keyseat", "retaining ring", "snap ring", "groove",
          "shoulder", "first iteration"],
    golden=[
        Golden({"feature": "shoulder_fillet_sharp", "loading": "bending"}, {"k_t": 2.7}, rel_tol=1e-12,
               source="Shigley 8e Table 7-1: sharp shoulder fillet (r/d = 0.02), bending 2.7", kind="published"),
        Golden({"feature": "retaining_ring_groove", "loading": "torsion"}, {"k_t": 3.0}, rel_tol=1e-12,
               source="Shigley 8e Table 7-1: retaining ring groove, torsion 3.0", kind="published"),
        Golden({"feature": "shoulder_fillet_well_rounded", "loading": "bending"}, {"k_t": 1.7}, rel_tol=1e-12,
               source="Shigley 8e Ex. 7-2: 'From Table 7-1, estimate Kt = 1.7, Kts = 1.5'", kind="published"),
        Golden({"feature": "sled_runner_keyseat", "loading": "torsion"}, raises="TableError",
               source="Table 7-1: value not readily available -> refused", kind="hand"),
    ],
)
def kt_shaft_first_iteration(feature, loading):
    col = {"bending": "kt_bending", "torsion": "kts_torsion", "axial": "kt_axial"}[loading]
    return {"k_t": get_table("fatigue_fracture.shaft_kt_first_iteration").value(col, {"feature": feature})}
