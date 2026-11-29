"""Controlled-impedance lines: microstrip, stripline, coupled stripline, differential microstrip, CPW."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, convert

from ._common import (ABRAMOWITZ1964, AN905, AN905_URL, C0, COHN1954, COHN1955, ETA0, HAMMERSTAD1980, POZAR3,
                      SIMONS2001, WHEELER1978, hj_microstrip, k_ratio, ratio_modulus, sinh_ratio_modulus,
                      solve_decreasing, tanh_modulus, tanh_product_modulus, tanh_ratio_modulus,
                      wheeler_stripline_z0)

HJ_CITE = cite(HAMMERSTAD1980, "Z01(u), f(u), e_eff(u, er) with a(u), b(er); finite-thickness corrections "
                               "du1, dur (u1 = u + du1, ur = u + dur)")
TEM = cite(POZAR3, "Sec. 2.1 (TEM line: Z0 = sqrt(L/C), v_p = 1/sqrt(L C)); hence C' = sqrt(e_eff)/(c Z0), "
                   "L' = Z0 sqrt(e_eff)/c, t_pd = sqrt(e_eff)/c")
AGM = cite(ABRAMOWITZ1964, "Sec. 17.6 (complete elliptic integral K(k) by the arithmetic-geometric mean, "
                          "K = pi/(2 AGM(1, k'))) and Eq. 17.3.26 (limiting form K -> ln(4/k') as k' -> 0)")
_K_FORMULA = ("K(k) = pi / (2 AGM(1, k')), or ln(4/k') when k' < 1e-8; k' = sqrt(1 - k^2) is taken from "
              "an exact identity (e.g. sech x for k = tanh x), never by subtracting from 1", AGM)

_THK = ("copper thickness (finished); 1 oz/ft^2 = 35.56 um (1.4 mil), 0.5 oz = 17.78 um; give '0 um' for the "
        "zero-thickness formula")
_THK_NOTE = "1 oz/ft^2 copper, 1.4 mil = 35.56 um (AN-905 nominal cladding); give your finished thickness"


def _tem_outputs(z0: float, e_eff: float) -> dict:
    tpd = math.sqrt(e_eff) / C0                         # s/m
    return {"delay_per_length": convert(tpd, "s/m", "ps/mm"), "c_per_length": convert(tpd / z0, "F/m", "pF/m"),
            "l_per_length": convert(tpd * z0, "H/m", "nH/m")}


_TEM_OUTPUTS = [Output("delay_per_length", "ps/mm", "propagation delay per length sqrt(e_eff)/c"),
                Output("c_per_length", "pF/m", "capacitance per length"),
                Output("l_per_length", "nH/m", "inductance per length")]
_TEM_FORMULA = ("t_pd = sqrt(e_eff)/c;  C' = t_pd/Z0;  L' = Z0 * t_pd", TEM)
_ONE_OF_WZ = Constraint.exactly(1, ["width", "z0_target"],
                                fix="give width (to get Z0) OR z0_target (to get the width), not both")


# ================================================================================================
@calculator(
    id="microstrip_impedance",
    title="Microstrip impedance or width for a target impedance (Hammerstad-Jensen)",
    description="Surface microstrip (trace on an outer layer over a reference plane): characteristic "
                "impedance and effective permittivity from the trace width, OR the width for a target "
                "impedance (e.g. 50 ohm). Hammerstad-Jensen closed form with copper-thickness correction; "
                "also gives delay, capacitance and inductance per length.",
    inputs=[
        Input("width", "mm", "trace width (give this OR z0_target)", optional=True, gt=0),
        Input("z0_target", "ohm", "target characteristic impedance (give this OR width)", optional=True,
              min=5, max=300),
        Input("height", "mm", "dielectric thickness between the trace and its reference plane", gt=0),
        Input("er", "1", "relative permittivity of the substrate (e.g. 4.2-4.6 for FR-4; see table "
              "pcb_signal.laminates)", min=1, max=128, range_note="Hammerstad-Jensen fit range 1 <= er <= 128"),
        Input("thickness", "mm", _THK, default="35.56 um", default_note=_THK_NOTE, min=0),
    ],
    outputs=[
        Output("z0", "ohm", "characteristic impedance"),
        Output("width", "mm", "trace width"),
        Output("e_eff", "1", "effective relative permittivity"),
        Output("w_over_h", "1", "width / height ratio"),
    ] + _TEM_OUTPUTS,
    formula=[("u = w/h;  Z01(u) = (eta0/(2 pi)) ln(f(u)/u + sqrt(1 + (2/u)^2));  "
              "f(u) = 6 + (2 pi - 6) exp(-(30.666/u)^0.7528)", HJ_CITE),
             "e_eff0(u) = (er+1)/2 + (er-1)/2 (1 + 10/u)^(-a b);  a = 1 + ln((u^4 + (u/52)^2)/(u^4 + 0.432))/49 "
             "+ ln(1 + (u/18.1)^3)/18.7;  b = 0.564 ((er - 0.9)/(er + 3))^0.053",
             "du1 = (t/(pi h)) ln(1 + 4 e h / (t coth^2(sqrt(6.517 u))));  dur = (1 + 1/cosh(sqrt(er - 1))) du1/2",
             "Z0 = Z01(u + dur)/sqrt(e_eff0(u + dur));  e_eff = e_eff0(u + dur) * (Z01(u + du1)/Z01(u + dur))^2",
             _TEM_FORMULA, "width for a target Z0: bisection on the monotonically decreasing Z0(w)"],
    assumptions=["quasi-static (no dispersion: accurate while the trace is narrow compared with the wavelength, "
                 "roughly below a few GHz on FR-4)", "infinitely wide reference plane, no solder mask or "
                 "nearby copper", "homogeneous isotropic substrate", "rectangular trace (no etch trapezoid)"],
    citations=[HJ_CITE, TEM],
    confidence="high",
    accuracy="Hammerstad-Jensen 1980: Z01 within 0.03 % and e_eff within 0.2 % of exact quasi-static values for "
             "0.01 <= w/h <= 100, er <= 128; real boards add +/-5-10 % from er and etch tolerances",
    constraints=[_ONE_OF_WZ],
    tags=["pcb", "microstrip", "impedance", "controlled impedance", "50 ohm", "trace width for impedance",
          "transmission line", "hammerstad", "e_eff", "effective permittivity", "outer layer", "rf trace"],
    golden=[
        Golden({"z0_target": "50 ohm", "height": "0.127 cm", "er": 2.2, "thickness": "0 um"},
               {"width": 3.91, "e_eff": 1.87}, tol={"width": 1e-2, "e_eff": 1e-2},
               source="Pozar 3e Sec. 3.8 Example 3.7: 50 ohm on er = 2.20, d = 0.127 cm -> W = 0.391 cm, "
                      "e_eff = 1.87 (Pozar's ~1 % formulas; checked at 1 %)", kind="published"),
        Golden({"width": "0.3913 cm", "height": "0.127 cm", "er": 2.2, "thickness": "0 um"}, {"z0": 50.0},
               rel_tol=1e-2,
               source="Pozar 3e Sec. 3.8 Example 3.7: W = 3.081 d = 0.3913 cm is the 50 ohm line (checked at 1 %)",
               kind="published"),
        Golden({"width": "1 mm", "height": "1 mm", "er": 1, "thickness": "0 um"},
               {"z0": 126.42387, "e_eff": 1.0}, rel_tol=1e-6,
               source="hand: air (er = 1) gives e_eff = 1 exactly; f(1) = 6 + 0.2831853*exp(-30.666^0.7528) = "
                      "6.0000005; Z01 = (376.730314/(2 pi))*ln(6.0000005 + sqrt(5)) = 126.42387 ohm", kind="hand"),
        Golden({"width": "0.2 mm", "height": "0.1 mm", "er": 4.4, "thickness": "35 um"},
               {"z0": 45.226396, "e_eff": 3.1566221}, rel_tol=1e-6,
               source="hand: u = 2, t/h = 0.35; coth(sqrt(13.034)) = 1.0014639; du1 = (0.35/pi)*ln(1 + 4e/(0.35*"
                      "1.0014639^2)) = 0.38602635; dur = 0.5*(1 + 1/cosh(sqrt(3.4)))*du1 = 0.25259069; "
                      "Z0 = Z01(2.25259069)/sqrt(e_eff0) = 45.226396 ohm; e_eff = 3.1566221", kind="hand"),
        Golden({"width": "3 mm", "z0_target": "50 ohm", "height": "1.6 mm", "er": 4.4}, raises="InputError",
               source="width and z0_target both given: exactly one is allowed", kind="hand"),
        Golden({"width": "300 mm", "height": "1.6 mm", "er": 4.4}, raises="RangeError",
               source="w/h = 187 is outside the Hammerstad-Jensen range 0.01..100 (mm typed as m?)", kind="hand"),
    ],
)
def microstrip_impedance(width, z0_target, height, er, thickness):
    tn = thickness / height

    def z_of(w):
        return hj_microstrip(w / height, tn, er)[0]

    if width is None:
        width = solve_decreasing(z_of, z0_target, 0.01 * height, 100.0 * height,
                                 what="microstrip width for the target Z0",
                                 fix="Z0 out of reach for w/h in 0.01..100: change the height or er")
    u = width / height
    if not 0.01 <= u <= 100.0:
        raise RangeError(f"w/h = {u:.4g} is outside the Hammerstad-Jensen range 0.01 .. 100",
                         fix="check that width and height are in the units you meant (e.g. '0.3 mm', '1.6 mm')")
    z0, e_eff = hj_microstrip(u, tn, er)
    warnings = []
    if tn > 0.5:
        warnings.append(f"copper thickness is {tn:.2g} x the dielectric height; the thickness correction is "
                        "approximate for such thick copper")
    return {"z0": z0, "width": width, "e_eff": e_eff, "w_over_h": u, **_tem_outputs(z0, e_eff),
            "_warnings": warnings}


# ================================================================================================
AN905_MS = cite(AN905, "Appendix A: microstrip Z0 = 87/sqrt(er + 1.41) ln(5.98 h/(0.8 w + t)) for w <= 2h "
                       "(max error about 3 %), and its inverse for w; t_pd = 1.017 sqrt(0.475 er + 0.67) ns/ft",
                AN905_URL)
AN905_EX = cite(AN905, "Side Two examples (93 ohm -> w = 0.051 cm; w = 0.127 cm -> 64 ohm); Side Three C0/L0 "
                       "example (75 ohm, er 3.8: 0.70 pF/cm, 3.95 nH/cm)", AN905_URL)


@calculator(
    id="microstrip_impedance_ipc2141",
    title="Microstrip impedance, IPC-2141 / AN-905 quick formula (87/sqrt(er+1.41))",
    description="The classic quick microstrip formula used in IPC-2141 and National Semiconductor AN-905: "
                "Z0 = 87/sqrt(er + 1.41) ln(5.98 h/(0.8 w + t)), valid for w <= 2h. Gives Z0 from width or the "
                "width for a target Z0. Prefer pcb_signal.microstrip_impedance (more accurate); use this to "
                "reproduce fab or app-note numbers.",
    inputs=[
        Input("width", "mm", "trace width (give this OR z0_target)", optional=True, gt=0),
        Input("z0_target", "ohm", "target characteristic impedance (give this OR width)", optional=True,
              min=10, max=200),
        Input("height", "mm", "dielectric thickness between the trace and the plane", gt=0),
        Input("er", "1", "relative permittivity of the substrate", min=1, max=20),
        Input("thickness", "mm", _THK, default="35.56 um", default_note=_THK_NOTE, min=0),
    ],
    outputs=[Output("z0", "ohm", "characteristic impedance"),
             Output("width", "mm", "trace width"),
             Output("e_eff", "1", "effective permittivity 0.475 er + 0.67 (AN-905 delay formula)"),
             Output("w_over_h", "1", "width / height")] + _TEM_OUTPUTS,
    formula=[("Z0 = 87/sqrt(er + 1.41) * ln(5.98 h / (0.8 w + t))  (w <= 2 h)", AN905_MS),
             "w = (5.98 h / exp(Z0 sqrt(er + 1.41)/87) - t) / 0.8",
             "e_eff = 0.475 er + 0.67;  t_pd = sqrt(e_eff)/c", _TEM_FORMULA],
    assumptions=["empirical quick formula (IPC-2141 / AN-905)", "w <= 2h", "quasi-static"],
    citations=[AN905_MS, AN905_EX, TEM],
    confidence="low",
    accuracy="about 3 % for w <= 2h per AN-905; often 5-10 % off a field solver",
    constraints=[_ONE_OF_WZ],
    tags=["pcb", "microstrip", "impedance", "ipc-2141", "ipc2141", "an-905", "quick formula", "87"],
    golden=[
        Golden({"z0_target": "93 ohm", "height": "0.0813 cm", "thickness": "1.78e-3 cm", "er": 3.8},
               {"width": 0.51}, rel_tol=1e-2,
               source="AN-905 (Mears 1996) Side Two metric example 1: 93 ohm microstrip, h = 0.0813 cm, t = 1.78e-3 "
                      "cm (1/2 oz), er = 3.8 -> w = 0.051 cm (slide-rule reading; formula gives 0.05075 cm)",
               kind="published"),
        Golden({"width": "0.127 cm", "height": "0.102 cm", "thickness": "3.556e-3 cm", "er": 4.3}, {"z0": 64.0},
               rel_tol=5e-3,
               source="AN-905 Side Two metric example 2: w = 0.127 cm, er = 4.3, t = 3.556e-3 cm (1 oz), "
                      "h = 0.102 cm -> 64 ohm", kind="published"),
        Golden({"width": "25 mil", "height": "20 mil", "thickness": "1.4 mil", "er": 4.3}, {"z0": 63.0},
               rel_tol=1e-2,
               source="AN-905 English-units example 2: 25 mil wide, er = 4.3, t = 1.4 mil, h = 20 mil -> 63 ohm "
                      "(formula gives 62.65 ohm)", kind="published"),
        Golden({"z0_target": "75 ohm", "height": "1 mm", "thickness": "35 um", "er": 3.8},
               {"c_per_length": 70.0, "l_per_length": 395.0, "e_eff": 2.475}, tol={"c_per_length": 1e-2,
                                                                                  "l_per_length": 1e-2,
                                                                                  "e_eff": 1e-9},
               source="AN-905 Side Three example 1: 75 ohm microstrip on er = 3.8 -> C0 = 0.70 pF/cm, L0 = 3.95 "
                      "nH/cm; e_eff = 0.475*3.8 + 0.67 = 2.475", kind="published"),
        Golden({"width": "3 mm", "height": "1 mm", "er": 4.3}, raises="RangeError",
               source="w/h = 3 > 2 is outside the AN-905 formula range", kind="hand"),
    ],
)
def microstrip_impedance_ipc2141(width, z0_target, height, er, thickness):
    if width is None:
        width = (5.98 * height / math.exp(z0_target * math.sqrt(er + 1.41) / 87.0) - thickness) / 0.8
        if width <= 0:
            raise RangeError(f"no positive width gives {z0_target:g} ohm with this h and t",
                             fix="lower the target Z0, or use pcb_signal.microstrip_impedance")
    u = width / height
    if u > 2.0 * (1 + 1e-12):
        raise RangeError(f"w/h = {u:.3g} > 2: outside the IPC-2141 / AN-905 formula range (w <= 2h)",
                         fix="use pcb_signal.microstrip_impedance (Hammerstad-Jensen) for wide traces")
    arg = 5.98 * height / (0.8 * width + thickness)
    if arg <= 1.0:
        raise RangeError("5.98 h/(0.8 w + t) <= 1: the formula gives no positive impedance",
                         fix="use pcb_signal.microstrip_impedance")
    z0 = 87.0 / math.sqrt(er + 1.41) * math.log(arg)
    e_eff = 0.475 * er + 0.67
    warnings = []
    if u < 0.1:
        warnings.append(f"w/h = {u:.3g} is very narrow for this quick formula; use microstrip_impedance")
    return {"z0": z0, "width": width, "e_eff": e_eff, "w_over_h": u, **_tem_outputs(z0, e_eff),
            "_warnings": warnings}


# ================================================================================================
WHEELER_CITE = cite(WHEELER1978, "closed form for a centred strip of thickness t between planes spaced b: "
                                 "Z0 = (eta0/(4 pi sqrt(er))) ln{1 + (4/pi)(b-t)/W' [(8/pi)(b-t)/W' + "
                                 "sqrt(((8/pi)(b-t)/W')^2 + 6.27)]} with the thickness-corrected width W'")
COHN_SL = cite(COHN1954, "exact zero-thickness solution Z0 = (eta0/(4 sqrt(er))) K(k')/K(k), k = tanh(pi W/(2b))")


@calculator(
    id="stripline_impedance",
    title="Stripline (inner-layer) impedance or width for a target impedance (Wheeler; Cohn check)",
    description="Symmetric stripline (trace centred between two reference planes on an inner layer): "
                "impedance from width, OR width for a target impedance. Wheeler (1978) closed form with copper "
                "thickness; also the exact zero-thickness Cohn value, delay, C and L per length.",
    inputs=[
        Input("width", "mm", "trace width (give this OR z0_target)", optional=True, gt=0),
        Input("z0_target", "ohm", "target characteristic impedance (give this OR width)", optional=True,
              min=5, max=250),
        Input("plane_spacing", "mm", "total dielectric thickness b between the two reference planes "
              "(= 2 x trace-to-plane height + copper thickness)", gt=0),
        Input("er", "1", "relative permittivity of the dielectric", min=1, max=128),
        Input("thickness", "mm", _THK, default="35.56 um", default_note=_THK_NOTE, min=0),
    ],
    outputs=[
        Output("z0", "ohm", "characteristic impedance (Wheeler, with thickness)"),
        Output("width", "mm", "trace width"),
        Output("z0_zero_thickness_exact", "ohm", "exact zero-thickness impedance for the same width (Cohn)"),
        Output("e_eff", "1", "effective permittivity (= er for a homogeneous stripline)"),
    ] + _TEM_OUTPUTS,
    formula=[("Z0 = (eta0/(4 pi sqrt(er))) ln{1 + (4/pi) (b-t)/W' [(8/pi)(b-t)/W' + sqrt(((8/pi)(b-t)/W')^2 "
              "+ 6.27)]}", WHEELER_CITE),
             "W'/(b-t) = W/(b-t) + (x/(pi (1-x))) {1 - ln[(x/(2-x))^2 + (0.0796 x/(W/b + 1.1 x))^m]/2};  "
             "x = t/b, m = 2/(1 + (2/3) x/(1-x))",
             ("Z0(t=0) = (eta0/(4 sqrt(er))) K(k')/K(k), k = tanh(pi W/(2 b))", COHN_SL),
             _K_FORMULA, "e_eff = er", _TEM_FORMULA,
             "width for a target Z0: bisection on the decreasing Z0(w)"],
    assumptions=["strip centred between the planes (symmetric stripline)", "homogeneous dielectric (core and "
                 "prepreg with the same er)", "planes much wider than the strip", "TEM mode, no dispersion"],
    citations=[WHEELER_CITE, COHN_SL, AGM, TEM],
    confidence="high",
    accuracy="zero-thickness Wheeler result within 0.5 % of Cohn's exact solution for 0.005 <= W/b <= 10 and "
             "within 1.5 % for wider strips (checked up to W/b = 1000; warned above 10); the thickness correction "
             "is Wheeler's approximation",
    constraints=[_ONE_OF_WZ,
                 Constraint("thickness < plane_spacing / 2", lambda v: v["thickness"] < 0.5 * v["plane_spacing"],
                            fix="the copper must be thinner than half the plane spacing; check units")],
    tags=["pcb", "stripline", "impedance", "inner layer", "controlled impedance", "50 ohm", "symmetric stripline",
          "transmission line", "wheeler", "cohn"],
    golden=[
        Golden({"z0_target": "50 ohm", "plane_spacing": "0.32 cm", "er": 2.2, "thickness": "0 um"},
               {"width": 2.66}, rel_tol=1.5e-2,
               source="Pozar 3e Sec. 3.7 Example 3.5: 50 ohm stripline, b = 0.32 cm, er = 2.20 -> W = 0.266 cm "
                      "(Pozar's ~1 % formula; checked at 1.5 %)", kind="published"),
        Golden({"width": "0.266 cm", "plane_spacing": "0.32 cm", "er": 2.2, "thickness": "0 um"},
               {"z0": 50.0, "z0_zero_thickness_exact": 50.0}, rel_tol=1e-2,
               source="Pozar 3e Example 3.5: W = 0.266 cm is the 50 ohm line (checked at 1 %)", kind="published"),
        Golden({"width": "0.5 mm", "plane_spacing": "1 mm", "er": 1, "thickness": "0 um"},
               {"z0": 100.34434, "z0_zero_thickness_exact": 100.43245}, rel_tol=1e-6,
               source="hand: Wheeler W/b = 0.5: q = 8/(pi*0.5) = 5.0929582; Z0 = 29.979246*ln(1 + 2.5464791*(q + "
                      "sqrt(q^2 + 6.27))) = 100.34434 ohm; Cohn: k = tanh(pi/4) = 0.65579420, K(k')/K(k) = "
                      "1.0663717 (AGM), Z0 = 94.182578*1.0663717 = 100.43245 ohm", kind="hand"),
        Golden({"width": "0.2 mm", "plane_spacing": "0.5 mm", "er": 4.2, "thickness": "35 um"},
               {"z0": 47.321761}, rel_tol=1e-6,
               source="hand: x = 0.07, m = 1.9044369, dW/(b-t) = 0.10166034, W'/(b-t) = 0.2/0.465 + 0.10166034 = "
                      "0.53176787; Z0 = (376.730314/(4 pi sqrt(4.2)))*ln(1 + ...) = 47.321761 ohm", kind="hand"),
        Golden({"z0_target": "35 ohm", "plane_spacing": "1 mm", "er": 2.4, "thickness": "0 um"},
               {"c_per_length": 147.0, "l_per_length": 180.0}, rel_tol=1e-2,
               source="AN-905 (Mears 1996) Side Three example 2: 35 ohm stripline on er = 2.4 -> C0 = 1.47 pF/cm, "
                      "L0 = 1.8 nH/cm", kind="published"),
        Golden({"width": "0.2 mm", "plane_spacing": "1 mm", "er": 2.8}, {"delay_per_length": 5.6}, rel_tol=1e-2,
               source="AN-905 Side Two intrinsic-delay example: stripline on er = 2.8 -> 56 ps/cm", kind="published"),
        Golden({"width": "0.2 mm", "plane_spacing": "0.05 mm", "er": 4.2}, raises="InputError",
               source="35.56 um copper is more than half of a 50 um plane spacing: refused", kind="hand"),
        Golden({"width": "5 mm", "plane_spacing": "0.3 mm", "er": 4.3, "thickness": "0 um"},
               {"z0": 2.6758072, "z0_zero_thickness_exact": 2.6548420}, rel_tol=1e-6,
               source="hand: W/b = 16.67 (tanh(pi W/2b) == 1.0 in floating point). Wheeler: W'/b = 16.666667, "
                      "q = 8/(pi*16.666667) = 0.15278875; Z0 = (376.730314/(4 pi sqrt(4.3)))*ln(1 + 0.076394373*(q + "
                      "sqrt(q^2 + 6.27))) = 2.6758072 ohm. Cohn with A&S 17.3.26: x = pi*16.666667/2 = 26.179939, "
                      "K(k) = ln(4 cosh x) = ln 2 + x = 26.873086, K(k') = pi/2 (k' = sech x = 8.5e-12); "
                      "Z0 = (376.730314/(4 sqrt(4.3)))*1.5707963/26.873086 = 2.6548420 ohm", kind="hand"),
        Golden({"z0_target": "5 ohm", "plane_spacing": "1 mm", "er": 1, "thickness": "0 um"},
               {"width": 18.555207, "z0_zero_thickness_exact": 4.9578967}, rel_tol=1e-6,
               source="hand: Wheeler (t = 0) gives 5.0000 ohm at W/b = 18.555207 (bisection, checked: q = "
                      "0.13723818, Z0 = 29.979246*ln(1 + 0.068619...*(q + sqrt(q^2 + 6.27))) = 5.0000000); Cohn with "
                      "A&S 17.3.26: x = pi*18.555207/2 = 29.146520, Z0 = 94.182578*(pi/2)/(ln 2 + x) = 4.9578967 ohm",
               kind="hand"),
    ],
)
def stripline_impedance(width, z0_target, plane_spacing, er, thickness):
    b, t = plane_spacing, thickness

    def z_of(w):
        return wheeler_stripline_z0(w, b, t, er)

    if width is None:
        width = solve_decreasing(z_of, z0_target, 0.005 * b, 50.0 * b, what="stripline width for the target Z0",
                                 fix="Z0 out of reach for W/b in 0.005..50: change the plane spacing or er")
    z0 = z_of(width)
    # k = tanh(pi W/2b) rounds to 1.0 above W/b ~ 12, so k' = sech(pi W/2b) is taken from the exact identity
    z_exact = ETA0 / (4.0 * math.sqrt(er)) * k_ratio(*tanh_modulus(math.pi * width / (2.0 * b)))
    warnings = []
    if width / b > 10.0:
        warnings.append(f"W/b = {width / b:.3g} > 10: at zero thickness Wheeler's closed form reads 0.5-1.5 % "
                        "above the exact (Cohn) value for such wide strips; compare z0_zero_thickness_exact")
    return {"z0": z0, "width": width, "z0_zero_thickness_exact": z_exact, "e_eff": er, **_tem_outputs(z0, er),
            "_warnings": warnings}


# ================================================================================================
COHN_CPL = cite(COHN1955, "exact zero-thickness even/odd-mode impedances of edge-coupled stripline: "
                          "Z0e,o = (eta0/(4 sqrt(er))) K(k')/K(k), k_e = tanh(pi W/2b) tanh(pi (W+S)/2b), "
                          "k_o = tanh(pi W/2b) coth(pi (W+S)/2b)")
DIFF_DEF = cite(POZAR3, "Sec. 7.6 (coupled lines: even and odd modes, coupling C = (Z0e - Z0o)/(Z0e + Z0o)); "
                        "differential impedance = 2 Z0o, common-mode impedance = Z0e/2")


@calculator(
    id="coupled_stripline",
    title="Edge-coupled stripline differential pair impedance (Cohn exact, zero thickness)",
    description="Even- and odd-mode impedances of two equal edge-coupled striplines centred between planes, "
                "and from them the differential impedance (2 Z0o, e.g. 100 ohm pairs for USB/Ethernet/PCIe), "
                "common-mode impedance and coupling. Exact conformal-mapping result for zero copper thickness.",
    inputs=[
        Input("width", "mm", "width of each trace", gt=0),
        Input("spacing", "mm", "edge-to-edge gap between the two traces", gt=0),
        Input("plane_spacing", "mm", "dielectric thickness b between the two reference planes", gt=0),
        Input("er", "1", "relative permittivity of the dielectric", min=1, max=128),
    ],
    outputs=[Output("z_diff", "ohm", "differential impedance 2 Z0o"),
             Output("z0_odd", "ohm", "odd-mode impedance"),
             Output("z0_even", "ohm", "even-mode impedance"),
             Output("z_common", "ohm", "common-mode impedance Z0e/2"),
             Output("z0_single", "ohm", "impedance of one trace alone (no coupling)"),
             Output("coupling", "1", "coupling coefficient (Z0e - Z0o)/(Z0e + Z0o)")],
    formula=[("k_e = tanh(pi W/(2b)) tanh(pi (W+S)/(2b));  k_o = tanh(pi W/(2b)) / tanh(pi (W+S)/(2b))", COHN_CPL),
             "Z0e = (eta0/(4 sqrt(er))) K(k_e')/K(k_e);  Z0o = (eta0/(4 sqrt(er))) K(k_o')/K(k_o)",
             ("Zdiff = 2 Z0o;  Zcm = Z0e/2;  C = (Z0e - Z0o)/(Z0e + Z0o)", DIFF_DEF),
             _K_FORMULA],
    assumptions=["zero copper thickness (real copper lowers all impedances by a few percent; thicker copper on "
                 "thin dielectrics lowers them more)", "traces centred between the planes, homogeneous "
                 "dielectric", "TEM propagation"],
    citations=[COHN_CPL, DIFF_DEF, AGM],
    confidence="medium",
    accuracy="exact for t = 0; copper thickness typically lowers Zdiff by 2-8 % on PCB stackups",
    tags=["pcb", "differential pair", "differential impedance", "100 ohm", "90 ohm", "stripline", "coupled lines",
          "odd mode", "even mode", "usb", "ethernet", "pcie", "lvds"],
    golden=[
        Golden({"width": "0.5 mm", "spacing": "0.5 mm", "plane_spacing": "1 mm", "er": 1},
               {"z0_even": 107.15438, "z0_odd": 93.217197, "z_diff": 186.43439, "z0_single": 100.43245},
               rel_tol=1e-6,
               source="hand: tanh(pi/4) = 0.65579420, tanh(pi/2) = 0.91715234; k_e = 0.60146318, k_o = 0.71503302; "
                      "Z0e = 94.182578*K(k_e')/K(k_e) = 107.15438, Z0o = 93.217197 (AGM); Zdiff = 2*93.217197",
               kind="hand"),
        Golden({"width": "0.15 mm", "spacing": "0.2 mm", "plane_spacing": "0.5 mm", "er": 4},
               {"z0_even": 71.927709, "z0_odd": 56.954707, "z0_single": 64.653104}, rel_tol=1e-6,
               source="hand: k_e = 0.35150915, k_o = 0.54876650; Z0e = (376.730314/8)*K(k_e')/K(k_e) = 71.927709, "
                      "Z0o = 56.954707; single k = tanh(0.15 pi) -> 64.653104 ohm (AGM)", kind="hand"),
        Golden({"width": "4 mm", "spacing": "0.3 mm", "plane_spacing": "0.3 mm", "er": 4.3},
               {"z0_even": 3.3005172, "z0_odd": 3.2939280, "z0_single": 3.2972905}, rel_tol=1e-6,
               source="hand: wide traces (tanh(pi W/2b) == 1.0 in floating point). a = pi*4/0.6 = 20.943951, c = "
                      "pi*4.3/0.6 = 22.514747; to leading order sech x = 2 e^-x, so k_e' = 2 e^-a sqrt(1 + e^-2(c-a)) "
                      "= 1.6382279e-9, k_o' = 2 e^-a sqrt(1 - e^-2(c-a)) = 1.5688993e-9, k' = 2 e^-a; with A&S "
                      "17.3.26 K = ln(4/k'), K(k') = pi/2: Z0 = (376.730314/(4 sqrt(4.3)))*(pi/2)/ln(4/k') -> "
                      "3.3005172, 3.2939280, 3.2972905 ohm", kind="hand"),
    ],
)
def coupled_stripline(width, spacing, plane_spacing, er):
    b = plane_spacing
    a = math.pi * width / (2.0 * b)
    c = math.pi * (width + spacing) / (2.0 * b)
    # the complements k' come from exact identities (tanh rounds to 1.0 for wide traces; see _common)
    pre = ETA0 / (4.0 * math.sqrt(er))
    ze = pre * k_ratio(*tanh_product_modulus(a, c))
    zo = pre * k_ratio(*tanh_ratio_modulus(a, c))
    zs = pre * k_ratio(*tanh_modulus(a))
    return {"z_diff": 2.0 * zo, "z0_odd": zo, "z0_even": ze, "z_common": ze / 2.0, "z0_single": zs,
            "coupling": (ze - zo) / (ze + zo),
            "_warnings": ["zero copper thickness assumed: real impedances are a few percent lower"]}


# ================================================================================================
AN905_DIFF = cite(AN905, "Appendix A: edge-coupled microstrip Zdiff = 2 Z0 (1 - 0.48 exp(-0.96 s/h)); empirical, "
                         "errors up to +/-10 %; 'the practical ranges for Z0 and Zdiff are from 20 ohm to about "
                         "150 ohm'; slide-rule range 0.20 <= s/h <= 3.0; Side One example: 75 ohm, "
                         "s = 0.10 cm, h = 0.076 cm -> factor 0.86, Zdiff = 128 ohm", AN905_URL)


@calculator(
    id="differential_microstrip",
    title="Edge-coupled microstrip differential impedance (AN-905 / IPC quick formula)",
    description="Differential impedance of two equal edge-coupled surface microstrips from the single-trace "
                "impedance Z0 (get it from pcb_signal.microstrip_impedance), the edge gap s and the dielectric "
                "height h: Zdiff = 2 Z0 (1 - 0.48 exp(-0.96 s/h)).",
    inputs=[
        Input("z0", "ohm", "impedance of ONE trace alone (uncoupled single-ended Z0)", min=20, max=150,
              range_note="AN-905 Appendix A: the practical ranges for Z0 and Zdiff are 20 to about 150 ohm",
              fix="outside 20..150 ohm use a 2D field solver"),
        Input("spacing", "mm", "edge-to-edge gap s between the two traces", gt=0),
        Input("height", "mm", "dielectric height h to the reference plane", gt=0),
    ],
    outputs=[Output("z_diff", "ohm", "differential impedance"),
             Output("z0_odd", "ohm", "odd-mode impedance Zdiff/2"),
             Output("coupling_factor", "1", "1 - 0.48 exp(-0.96 s/h)"),
             Output("s_over_h", "1", "gap / height")],
    formula=[("Zdiff = 2 Z0 (1 - 0.48 exp(-0.96 s/h));  Z0o = Zdiff/2", AN905_DIFF)],
    assumptions=["empirical formula (AN-905, derived from a reverse-crosstalk approximation)",
                 "two equal traces, edge-coupled, surface microstrip", "pairs spaced more than 2s from other "
                 "traces"],
    citations=[AN905_DIFF],
    confidence="low",
    accuracy="+/-10 % per AN-905; use a field solver for final stackups",
    tags=["pcb", "differential pair", "differential impedance", "microstrip", "100 ohm", "90 ohm", "usb", "lvds",
          "edge coupled", "an-905"],
    golden=[
        Golden({"z0": "75 ohm", "spacing": "0.10 cm", "height": "0.076 cm"},
               {"z_diff": 128.0, "coupling_factor": 0.86}, tol={"z_diff": 1.5e-2, "coupling_factor": 1e-2},
               source="AN-905 (Mears 1996) Side One metric example: 75 ohm pair, s = 0.10 cm, h = 0.076 cm -> "
                      "factor 0.86, Zdiff = 128 ohm (slide rule; formula gives 129.6)", kind="published"),
        Golden({"z0": "75 ohm", "spacing": "10 mil", "height": "20 mil"},
               {"z_diff": 105.0, "coupling_factor": 0.702}, tol={"z_diff": 1e-2, "coupling_factor": 2e-3},
               source="AN-905 English-units example: s = 10 mil, h = 20 mil -> factor 0.702, Zdiff = 105 ohm",
               kind="published"),
        Golden({"z0": "50 ohm", "spacing": "0.1 mm", "height": "1 mm"}, raises="RangeError",
               source="s/h = 0.1 is below the AN-905 range 0.2..3", kind="hand"),
        Golden({"z0": "12 ohm", "spacing": "0.2 mm", "height": "0.2 mm"}, raises="RangeError",
               source="AN-905 Appendix A (Differential Z0 note): 'The practical ranges for Z0 and Zdiff are from "
                      "20 ohm to about 150 ohm' -> Z0 = 12 ohm is refused", kind="published"),
        Golden({"z0": "100 ohm", "spacing": "3 mm", "height": "1 mm"}, raises="RangeError",
               source="hand: factor 1 - 0.48 exp(-2.88) = 0.97305, Zdiff = 194.6 ohm, above the AN-905 practical "
                      "range 20..150 ohm (Appendix A): refused", kind="hand"),
    ],
)
def differential_microstrip(z0, spacing, height):
    sh = spacing / height
    if not 0.2 * (1 - 1e-12) <= sh <= 3.0 * (1 + 1e-12):
        raise RangeError(f"s/h = {sh:.3g} is outside the AN-905 range 0.2 .. 3.0",
                         fix="for s/h > 3 the pair is nearly uncoupled (Zdiff ~ 2 Z0); for s/h < 0.2 use a field "
                             "solver")
    f = 1.0 - 0.48 * math.exp(-0.96 * sh)
    z_diff = 2.0 * z0 * f
    if not 20.0 * (1 - 1e-12) <= z_diff <= 150.0 * (1 + 1e-12):
        raise RangeError(f"the result Zdiff = {z_diff:.4g} ohm is outside the AN-905 practical range 20 .. 150 ohm "
                         "(AN-905 Appendix A: the practical ranges for Z0 and Zdiff are 20 to about 150 ohm)",
                         fix="this quick formula is not supported there: use a 2D field solver (or, for a "
                             "tightly specified pair, the fab's impedance calculator)")
    return {"z_diff": z_diff, "z0_odd": z0 * f, "coupling_factor": f, "s_over_h": sh}


# ================================================================================================
SIMONS_CPW = cite(SIMONS2001, "Ch. 2: conventional CPW on a substrate of finite thickness (k0 = S/(S+2W), "
                              "k1 = sinh(pi S/4h)/sinh(pi (S+2W)/4h)) and conductor-backed CPW "
                              "(k3 = tanh(pi S/4h)/tanh(pi (S+2W)/4h)); quasi-static conformal mapping")


@calculator(
    id="cpw_impedance",
    title="Coplanar waveguide impedance (CPW and grounded / conductor-backed CPW)",
    description="Characteristic impedance and effective permittivity of a coplanar waveguide: centre trace of "
                "width S with gaps W to coplanar ground on a substrate of height h, with or without a bottom "
                "ground plane (grounded CPW, common for RF and antenna feeds on 2-layer boards).",
    inputs=[
        Input("center_width", "mm", "width S of the centre conductor", gt=0),
        Input("gap", "mm", "gap W between the centre conductor and each coplanar ground", gt=0),
        Input("height", "mm", "substrate thickness h", gt=0),
        Input("er", "1", "relative permittivity of the substrate", min=1, max=128),
        Input("bottom_ground", "bool", "true for grounded (conductor-backed) CPW, false for CPW without a bottom "
              "plane"),
    ],
    outputs=[Output("z0", "ohm", "characteristic impedance"),
             Output("e_eff", "1", "effective relative permittivity"),
             Output("delay_per_length", "ps/mm", "propagation delay per length")],
    formula=[("CPW: k0 = S/(S + 2W); k1 = sinh(pi S/(4h))/sinh(pi (S + 2W)/(4h)); "
              "e_eff = 1 + (er - 1)/2 * [K(k1)/K(k1')] [K(k0')/K(k0)];  Z0 = (eta0/(4 sqrt(e_eff))) K(k0')/K(k0)",
              SIMONS_CPW),
             "GCPW: k3 = tanh(pi S/(4h))/tanh(pi (S + 2W)/(4h)); q = [K(k0')/K(k0)] [K(k3)/K(k3')]; "
             "e_eff = (1 + er q)/(1 + q);  Z0 = (eta0/(2 sqrt(e_eff))) / (K(k0)/K(k0') + K(k3)/K(k3'))",
             _K_FORMULA, _TEM_FORMULA],
    assumptions=["zero conductor thickness", "coplanar grounds much wider than S + 2W (and stitched with vias "
                 "for GCPW)", "quasi-static (no dispersion)", "no top cover"],
    citations=[SIMONS_CPW, AGM, TEM],
    confidence="medium",
    accuracy="quasi-static conformal mapping: a few percent for thin conductors at RF frequencies",
    tags=["pcb", "cpw", "coplanar waveguide", "grounded coplanar", "gcpw", "rf trace", "antenna feed",
          "impedance", "50 ohm"],
    golden=[
        Golden({"center_width": "1 mm", "gap": "0.20710678 mm", "height": "1 mm", "er": 1,
                "bottom_ground": False}, {"z0": 94.182578, "e_eff": 1.0}, rel_tol=1e-6,
               source="hand: k0 = 1/(1 + 2*0.20710678) = 0.70710678 = 1/sqrt(2) so K(k0) = K(k0'); er = 1 gives "
                      "e_eff = 1; Z0 = eta0/4 = 376.730314/4 = 94.182578 ohm", kind="hand"),
        Golden({"center_width": "1 mm", "gap": "0.2 mm", "height": "1.6 mm", "er": 4.4, "bottom_ground": False},
               {"z0": 57.390239, "e_eff": 2.6434080}, rel_tol=1e-6,
               source="hand: k0 = 1/1.4 = 0.71428571, k1 = sinh(pi/6.4)/sinh(1.4 pi/6.4) = 0.68788071; "
                      "e_eff = 1 + 1.7*[K(k1)/K(k1')][K(k0')/K(k0)] = 2.6434080; Z0 = 57.390239 ohm (AGM)",
               kind="hand"),
        Golden({"center_width": "1 mm", "gap": "0.2 mm", "height": "1e-6 mm", "er": 4.4, "bottom_ground": False},
               raises="RangeError", source="substrate 1e-6 mm thick under a 1.4 mm wide CPW: refused", kind="hand"),
        Golden({"center_width": "1 mm", "gap": "0.2 mm", "height": "1.6 mm", "er": 4.4, "bottom_ground": True},
               {"z0": 54.338135, "e_eff": 2.7563752}, rel_tol=1e-6,
               source="hand: k3 = tanh(pi/6.4)/tanh(1.4 pi/6.4) = 0.76302132; q = [K(k0')/K(k0)][K(k3)/K(k3')]; "
                      "e_eff = (1 + 4.4 q)/(1 + q) = 2.7563752; Z0 = (eta0/(2 sqrt(e_eff)))/(K(k0)/K(k0') + "
                      "K(k3)/K(k3')) = 54.338135 ohm", kind="hand"),
        Golden({"center_width": "1 mm", "gap": "0.2 mm", "height": "0.01 mm", "er": 4.4, "bottom_ground": True},
               {"z0": 1.7587354, "e_eff": 4.3332980}, rel_tol=1e-6,
               source="hand: thin substrate (both tanh round to 1.0). a = pi*1/0.04 = 78.539816, c = pi*1.4/0.04 = "
                      "109.95574; to leading order k3' = 2 e^-a sqrt(1 - e^-2(c-a)), so with A&S 17.3.26 K(k3) = "
                      "ln 2 + a = 79.232964, K(k3') = pi/2, K(k3)/K(k3') = 50.441271; K(k0')/K(k0) = 0.99071688 "
                      "(k0 = 1/1.4, AGM); q = 49.973019, e_eff = (1 + 4.4 q)/(1 + q) = 4.3332980, Z0 = (376.730314/"
                      "(2 sqrt(e_eff)))/(1/0.99071688 + 50.441271) = 1.7587354 ohm (parallel-plate limit eta0 h/"
                      "(sqrt(er) S) = 1.796)", kind="hand"),
        Golden({"center_width": "1 mm", "gap": "12 mm", "height": "1 mm", "er": 4.4, "bottom_ground": False},
               {"z0": 234.82028, "e_eff": 1.3824393}, rel_tol=1e-6,
               source="hand: wide gaps (k1 = sinh(pi/4)/sinh(25 pi/4) = 5.1586147e-9, so sqrt(1 - k1^2) == 1.0). "
                      "With A&S 17.3.26 K(k1') = ln(4/k1) = 20.468892, K(k1) = pi/2: K(k1)/K(k1') = 0.076740662; "
                      "k0 = 1/25, K(k0')/K(k0) = 2.9314876 (AGM); e_eff = 1 + 1.7*0.076740662*2.9314876 = 1.3824393; "
                      "Z0 = (376.730314/(4 sqrt(e_eff)))*2.9314876 = 234.82028 ohm", kind="hand"),
        Golden({"center_width": "1 mm", "gap": "0.2 mm", "height": "1e-4 mm", "er": 4.4, "bottom_ground": True},
               raises="RangeError", source="0.1 um substrate under a 1.4 mm wide grounded CPW (14000x): refused as a "
                                           "unit mistake", kind="hand"),
    ],
)
def cpw_impedance(center_width, gap, height, er, bottom_ground):
    s, w, h = center_width, gap, height
    spread = (s + 2.0 * w) / h
    warnings = []
    if spread > 100.0:
        if not bottom_ground:
            raise RangeError(f"the CPW (S + 2W = {s + 2 * w:.4g} mm) is more than 100x wider than the substrate "
                             f"({h:.4g} mm) is thick: outside the useful range of the CPW formulas without a "
                             "bottom ground plane",
                             fix="check the units of height (e.g. '1.6 mm'); if the board has a ground plane under "
                                 "the substrate, set bottom_ground=true (the grounded-CPW formula has no such limit)")
        if spread > 1e4:
            raise RangeError(f"the substrate ({h:.4g} mm) is more than 10000x thinner than the CPW (S + 2W = "
                             f"{s + 2 * w:.4g} mm) is wide: almost certainly a unit mistake",
                             fix="check the units of height, center_width and gap (e.g. '1.6 mm', '1 mm', "
                                 "'0.2 mm')")
        warnings.append(f"the substrate is {spread:.3g}x thinner than the CPW is wide: the bottom plane dominates "
                        "and Z0 tends to the parallel-plate value eta0 h/(sqrt(er) S); check the height units")
    a, c = math.pi * s / (4.0 * h), math.pi * (s + 2.0 * w) / (4.0 * h)
    # complementary moduli from exact identities (tanh and the ratios round to 1.0 for thin substrates or narrow
    # gaps, and sinh ratios to 0 for wide gaps; see _common)
    r0 = k_ratio(*ratio_modulus(s, w))                   # K(k0')/K(k0)
    if bottom_ground:
        r3 = 1.0 / k_ratio(*tanh_ratio_modulus(a, c))    # K(k3)/K(k3')
        q = r0 * r3
        e_eff = (1.0 + er * q) / (1.0 + q)
        z0 = ETA0 / (2.0 * math.sqrt(e_eff)) / (1.0 / r0 + r3)
    else:
        e_eff = 1.0 + (er - 1.0) / 2.0 * (1.0 / k_ratio(*sinh_ratio_modulus(a, c))) * r0
        z0 = ETA0 / (4.0 * math.sqrt(e_eff)) * r0
    return {"z0": z0, "e_eff": e_eff, "delay_per_length": convert(math.sqrt(e_eff) / C0, "s/m", "ps/mm"),
            "_warnings": warnings}

