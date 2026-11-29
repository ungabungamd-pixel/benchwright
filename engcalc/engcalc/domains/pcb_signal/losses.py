"""Line losses: skin depth / surface resistance, dielectric loss, microstrip total loss."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, convert

from ._common import C0, CITE_IEC60028, HAMMERSTAD1980, MU0, POZAR3, RHO_CU_20C, hj_microstrip

NP_TO_DB = 20.0 * math.log10(math.e)          # 8.6859 dB per neper (definition of the neper / decibel)

SKIN = cite(POZAR3, "Ch. 1, plane waves in a good conductor (skin depth delta_s = sqrt(2/(omega mu sigma))) and "
                    "surface resistance R_s = 1/(sigma delta_s) = sqrt(omega mu/(2 sigma))")
DIEL_TEM = cite(POZAR3, "Sec. 3.1 (attenuation of a TEM line due to dielectric loss, alpha_d = k tan(delta)/2) and "
                        "Sec. 3.7 (stripline), k = omega sqrt(er)/c")
DIEL_MS = cite(POZAR3, "Sec. 3.8 (microstrip dielectric loss alpha_d = k0 er (e_eff - 1) tan(delta) / "
                       "(2 sqrt(e_eff) (er - 1)) Np/m; conductor loss alpha_c = R_s/(Z0 W) Np/m)")
NEPER = cite("IEC 60027-3:2002, Letter symbols to be used in electrical technology - Part 3: Logarithmic and "
             "related quantities, and their units", "1 Np corresponds to 20 log10(e) = 8.686 dB")
HJ = cite(HAMMERSTAD1980, "Z0 and e_eff of the microstrip (see pcb_signal.microstrip_impedance)")

_RHO = Input("resistivity", "ohm*m", "conductor resistivity", default=RHO_CU_20C,
             default_note="IEC 60028 annealed copper at 20 degC (1/58 ohm*mm^2/m)", gt="1e-9 ohm*m",
             lt="1e-5 ohm*m")


# ================================================================================================
@calculator(
    id="skin_depth",
    title="Skin depth and surface resistance of a conductor (copper by default)",
    description="Depth at which AC current density falls to 1/e, and the surface resistance (ohm per square) "
                "of a good conductor at a frequency; use it to judge AC resistance of traces and planes.",
    inputs=[Input("frequency", "Hz", "frequency", gt=0, max="1 THz"), _RHO,
            Input("mu_r", "1", "relative permeability of the conductor", default=1,
                  default_note="non-magnetic conductor (copper, aluminium, gold)", min=1, max=100000)],
    outputs=[Output("skin_depth", "um", "skin depth delta_s"),
             Output("surface_resistance", "ohm", "surface resistance R_s (ohm per square)")],
    formula=[("delta_s = sqrt(rho / (pi f mu0 mu_r));  R_s = rho / delta_s = sqrt(pi f mu0 mu_r rho)", SKIN)],
    assumptions=["good conductor (sigma >> omega eps)", "conductor thicker than a few skin depths",
                 "smooth surface (copper roughness increases the loss)"],
    citations=[SKIN, CITE_IEC60028],
    confidence="high",
    tags=["pcb", "skin depth", "skin effect", "surface resistance", "ac resistance", "copper", "rf"],
    golden=[
        Golden({"frequency": "10 GHz", "resistivity": "1.7202821e-8 ohm*m"}, {"surface_resistance": 0.026},
               rel_tol=5e-3,
               source="Pozar 3e Sec. 3.7 Example 3.5: copper (sigma = 5.813e7 S/m, rho = 1/5.813e7 = 1.7202821e-8) "
                      "at 10 GHz -> R_s = 0.026 ohm", kind="published"),
        Golden({"frequency": "1 GHz"}, {"skin_depth": 2.0898068, "surface_resistance": 8.2502265e-3}, rel_tol=1e-6,
               source="hand: delta = sqrt(1.7241379e-8/(pi*1e9*1.25663706e-6)) = 2.0898068 um; "
                      "R_s = 1.7241379e-8/2.0898068e-6 = 8.2502265e-3 ohm", kind="hand"),
    ],
)
def skin_depth(frequency, resistivity, mu_r):
    d = math.sqrt(resistivity / (math.pi * frequency * MU0 * mu_r))
    return {"skin_depth": convert(d, "m", "um"), "surface_resistance": resistivity / d}


# ================================================================================================
@calculator(
    id="dielectric_loss",
    title="Dielectric loss of a PCB transmission line (stripline or microstrip) from tan(delta)",
    description="Attenuation caused by the laminate loss tangent: per metre (Np/m and dB/m) and over a given "
                "length. Omit e_eff for a homogeneous line (stripline); give e_eff for microstrip (filling-"
                "factor formula).",
    inputs=[Input("er", "1", "relative permittivity of the laminate", min=1, max=128),
            Input("tan_delta", "1", "loss tangent (dissipation factor) of the laminate at this frequency", min=0,
                  max=1),
            Input("frequency", "Hz", "frequency", gt=0, max="1 THz"),
            Input("length", "mm", "line length", gt=0),
            Input("e_eff", "1", "effective permittivity for microstrip (omit for stripline: e_eff = er)",
                  optional=True, min=1)],
    outputs=[Output("alpha_d", "1/m", "dielectric attenuation constant in nepers per metre"),
             Output("loss_per_length", "dB/m", "dielectric loss in dB per metre"),
             Output("loss", "dB", "dielectric loss over the length")],
    formula=[("homogeneous (stripline): alpha_d = (2 pi f sqrt(er)/c) tan(delta) / 2", DIEL_TEM),
             ("microstrip: alpha_d = k0 er (e_eff - 1) tan(delta) / (2 sqrt(e_eff) (er - 1)), k0 = 2 pi f/c",
              DIEL_MS), ("dB = 8.686 * Np", NEPER)],
    assumptions=["low-loss dielectric (tan(delta) << 1)", "tan(delta) and er taken at this frequency",
                 "TEM / quasi-TEM propagation"],
    citations=[DIEL_TEM, DIEL_MS, NEPER],
    confidence="high",
    constraints=[Constraint("e_eff <= er", lambda v: v["e_eff"] is None or v["e_eff"] <= v["er"] * (1 + 1e-12),
                            fix="the effective permittivity cannot exceed the substrate er")],
    tags=["pcb", "dielectric loss", "loss tangent", "tan delta", "df", "insertion loss", "attenuation", "db per inch",
          "high speed", "fr-4 loss"],
    golden=[
        Golden({"er": 2.2, "tan_delta": 0.001, "frequency": "10 GHz", "length": "1 m"}, {"alpha_d": 0.155},
               rel_tol=3e-3,
               source="Pozar 3e Sec. 3.7 Example 3.5: stripline er = 2.20, tan(delta) = 0.001, 10 GHz -> "
                      "alpha_d = k tan(delta)/2 = 0.155 Np/m", kind="published"),
        Golden({"er": 4.4, "tan_delta": 0.02, "frequency": "1 GHz", "length": "100 mm", "e_eff": 3.3},
               {"alpha_d": 0.34340277, "loss": 0.29827585}, rel_tol=1e-6,
               source="hand: k0 = 2 pi 1e9/299792458 = 20.958450; alpha = 20.958450*4.4*2.3*0.02/(2*sqrt(3.3)*3.4) = "
                      "0.34340277 Np/m; 0.1 m * 8.6858896 = 0.29827585 dB", kind="hand"),
        Golden({"er": 2.2, "tan_delta": 0.001, "frequency": "10 GHz", "length": "0.5 m"}, {"loss": 0.67503272},
               rel_tol=1e-6,
               source="hand: alpha = 0.15543203 Np/m * 8.6858896 = 1.3500654 dB/m; * 0.5 m = 0.67503272 dB",
               kind="hand"),
    ],
)
def dielectric_loss(er, tan_delta, frequency, length, e_eff):
    k0 = 2.0 * math.pi * frequency / C0
    if e_eff is None or er <= 1.0 or abs(e_eff - er) <= 1e-12 * er:
        alpha = k0 * math.sqrt(er) * tan_delta / 2.0
    else:
        alpha = k0 * er * (e_eff - 1.0) * tan_delta / (2.0 * math.sqrt(e_eff) * (er - 1.0))
    return {"alpha_d": alpha, "loss_per_length": alpha * NP_TO_DB,
            "loss": alpha * NP_TO_DB * convert(length, "mm", "m")}


# ================================================================================================
@calculator(
    id="microstrip_loss",
    title="Microstrip insertion loss: conductor (skin effect) + dielectric loss over a length",
    description="Total attenuation of a surface microstrip at a frequency: conductor loss R_s/(Z0 W) from the "
                "skin effect plus dielectric loss from tan(delta), using the Hammerstad-Jensen Z0 and e_eff.",
    inputs=[Input("width", "mm", "trace width", gt=0),
            Input("height", "mm", "dielectric thickness to the reference plane", gt=0),
            Input("er", "1", "relative permittivity of the substrate", min=1, max=128),
            Input("tan_delta", "1", "loss tangent of the substrate at this frequency", min=0, max=1),
            Input("frequency", "Hz", "frequency", gt=0, max="100 GHz"),
            Input("length", "mm", "line length", gt=0),
            Input("thickness", "mm", "copper thickness (finished); must be at least 3 skin depths at this "
                  "frequency", default="35.56 um", default_note="1 oz/ft^2 copper, 1.4 mil (AN-905 nominal)", gt=0,
                  range_note="the conductor loss needs a real copper thickness",
                  fix="give the finished copper thickness, e.g. '35 um' for 1 oz/ft^2 or '18 um' for 0.5 oz/ft^2"),
            _RHO],
    outputs=[Output("loss", "dB", "total loss over the length"),
             Output("loss_conductor", "dB", "conductor (copper) loss over the length"),
             Output("loss_dielectric", "dB", "dielectric loss over the length"),
             Output("loss_per_length", "dB/m", "total loss per metre"),
             Output("z0", "ohm", "characteristic impedance used (Hammerstad-Jensen)"),
             Output("e_eff", "1", "effective permittivity used")],
    formula=[("Z0, e_eff from Hammerstad-Jensen (pcb_signal.microstrip_impedance)", HJ),
             ("R_s = sqrt(pi f mu0 rho);  alpha_c = R_s / (Z0 W)", DIEL_MS),
             ("validity: delta_s = sqrt(rho/(pi f mu0)) and t >= 3 delta_s, else refused (current density falls "
              "as exp(-z/delta_s), to e^-3 = 5 % at 3 delta_s)", SKIN),
             "alpha_d = k0 er (e_eff - 1) tan(delta) / (2 sqrt(e_eff) (er - 1))",
             ("loss[dB] = 8.686 (alpha_c + alpha_d) * length", NEPER)],
    assumptions=["quasi-TEM, no dispersion", "smooth copper (surface roughness can double conductor loss at "
                 "multi-GHz)", "conductor loss approximation R_s/(Z0 W) (Pozar): strip much thicker than the "
                 "skin depth; enforced here as t >= 3 delta_s (an engineering cut-off chosen for this calculator: "
                 "about 31 MHz and up for 1 oz copper, 124 MHz and up for 0.5 oz). Below it R_s/(Z0 W) "
                 "underestimates the loss (it tends to 0 while the real loss tends to the DC value), so the input "
                 "is refused", "no radiation or solder-mask loss"],
    citations=[HJ, SKIN, DIEL_MS, NEPER],
    confidence="medium",
    accuracy="conductor-loss approximation and ignored roughness: expect real loss 10-50 % higher at GHz",
    tags=["pcb", "microstrip loss", "insertion loss", "attenuation", "db per inch", "skin effect", "dielectric loss",
          "trace loss", "high speed", "channel loss"],
    golden=[
        Golden({"width": "3 mm", "height": "1.6 mm", "er": 4.4, "tan_delta": 0.02, "frequency": "1 GHz",
                "length": "100 mm", "thickness": "35 um"},
               {"z0": 50.165961, "loss": 0.34595949, "loss_conductor": 0.047615658}, rel_tol=1e-6,
               source="hand: H-J u = 1.875, t/h = 0.021875 -> Z0 = 50.165961, e_eff = 3.3008046; delta_s(1 GHz) = "
                      "2.0898068 um (t = 16.7 delta_s); R_s = 8.2502265e-3; alpha_c = 8.2502265e-3/(50.165961*3e-3) "
                      "= 0.054819552; alpha_d = 20.958450*4.4*2.3008046*0.02/(2*sqrt(3.3008046)*3.4) = 0.34348103 "
                      "Np/m; 0.1*8.6858896*(sum) = 0.34595949 dB, conductor part 0.047615658 dB", kind="hand"),
        Golden({"width": "0.3 mm", "height": "0.2 mm", "er": 3.66, "tan_delta": 0.004, "frequency": "5 GHz",
                "length": "200 mm", "thickness": "35 um"},
               {"loss": 2.3228511, "z0": 59.00405}, rel_tol=1e-6,
               source="hand: H-J (t = 35 um) Z0 = 59.00405, e_eff = 2.6718288; R_s(5 GHz) = 0.018448067; "
                      "alpha_c = 0.018448067/(59.00405*0.3e-3) = 1.0421921; alpha_d = 0.29494844 Np/m; "
                      "0.2*8.6858896*1.3371406 = 2.3228511 dB", kind="hand"),
        Golden({"width": "0.3 mm", "height": "0.2 mm", "er": 4.4, "tan_delta": 0.02, "frequency": "100 kHz",
                "length": "1000 mm"}, raises="RangeError",
               source="hand: delta_s(100 kHz) = sqrt(1.7241379e-8/(pi*1e5*1.25663706e-6)) = 208.98 um, far more "
                      "than the 35.56 um copper (t/delta_s = 0.17 < 3): R_s/(Z0 W) would give 0.044 dB/m, below "
                      "even the DC strip loss R'/(2 Z0) = 0.129 dB/m, so it is refused", kind="hand"),
        Golden({"width": "0.3 mm", "height": "0.2 mm", "er": 4.4, "tan_delta": 0.02, "frequency": "31.0 MHz",
                "length": "100 mm"}, raises="RangeError",
               source="hand: 3 delta_s = t = 35.56 um at f = 9 rho/(pi mu0 t^2) = 31.08 MHz; at 31.0 MHz delta_s = "
                      "11.869 um and t/delta_s = 2.996 < 3: refused (31.1 MHz is accepted, see the domain tests)",
               kind="hand"),
        Golden({"width": "3 mm", "height": "1.6 mm", "er": 4.4, "tan_delta": 0.02, "frequency": "1 GHz",
                "length": "100 mm", "thickness": "0 um"}, raises="RangeError",
               source="zero copper thickness has no defined conductor loss: refused (thickness must be > 0)",
               kind="hand"),
    ],
)
def microstrip_loss(width, height, er, tan_delta, frequency, length, thickness, resistivity):
    u = width / height
    if not 0.01 <= u <= 100.0:
        raise RangeError(f"w/h = {u:.4g} is outside the Hammerstad-Jensen range 0.01 .. 100",
                         fix="check the width and height units")
    delta = math.sqrt(resistivity / (math.pi * frequency * MU0))          # m
    t_m = convert(thickness, "mm", "m")
    if t_m < 3.0 * delta:
        f_min = 9.0 * resistivity / (math.pi * MU0 * t_m * t_m)          # Hz at which t = 3 delta_s
        raise RangeError(f"the skin depth {delta * 1e6:.4g} um at {frequency / 1e6:.4g} MHz is more than a third of "
                         f"the copper thickness {t_m * 1e6:.4g} um (t/delta_s = {t_m / delta:.4g}, needs >= 3): the "
                         "skin-effect conductor-loss formula R_s/(Z0 W) does not apply and would read too low",
                         fix=f"use a frequency of at least {f_min / 1e6:.4g} MHz for this conductor thickness "
                             "and resistivity (thicker copper lowers it); for DC or "
                             "low-frequency loss use pcb_signal.trace_resistance (R per length) and, for the "
                             "dielectric part alone, pcb_signal.dielectric_loss")
    z0, e_eff = hj_microstrip(u, thickness / height, er)
    rs = math.sqrt(math.pi * frequency * MU0 * resistivity)
    alpha_c = rs / (z0 * convert(width, "mm", "m"))
    k0 = 2.0 * math.pi * frequency / C0
    alpha_d = 0.0 if er <= 1.0 else k0 * er * (e_eff - 1.0) * tan_delta / (2.0 * math.sqrt(e_eff) * (er - 1.0))
    l_m = convert(length, "mm", "m")
    return {"loss": (alpha_c + alpha_d) * NP_TO_DB * l_m, "loss_conductor": alpha_c * NP_TO_DB * l_m,
            "loss_dielectric": alpha_d * NP_TO_DB * l_m, "loss_per_length": (alpha_c + alpha_d) * NP_TO_DB,
            "z0": z0, "e_eff": e_eff}
