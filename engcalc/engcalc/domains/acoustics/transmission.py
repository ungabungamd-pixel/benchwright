"""Sound insulation: mass law, coincidence (critical) frequency, Sharp single- and double-panel prediction,
double-wall resonance, composite partitions, room-to-room level difference, field sound insulation (R', DnT,
Dn), STC (ASTM E413) and Rw / C / Ctr (ISO 717-1) ratings, enclosure insertion loss, expansion-chamber muffler,
normal-incidence transmission between two media."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from . import _num as N
from . import _refs as R

TEMP_NOTE = "20 degC: normal room condition"
RHOC_NOTE = ("characteristic impedance of air at 20 degC, 101.325 kPa: rho c = 1.2041 kg/m^3 * 343.24 m/s = "
             "413.3 Pa*s/m (ideal gas, U.S. Standard Atmosphere 1976 molar mass)")
TL_RANGE = dict(min=-10, max=150, range_note="airborne sound reduction values lie between 0 and ~100 dB")
C_VER_TL = cite(R.VER_BERANEK2, "chapter on interaction of sound waves with solid structures (limp-panel mass "
                                "law at normal, field and random incidence)")
C_VER_ENCL = cite(R.VER_BERANEK2, "chapter on enclosures, cabins and wrappings (diffuse-field insertion loss of "
                                  "a sealed enclosure)")


def _surface_density(surface_density, density, thickness):
    if surface_density is not None:
        if density is not None or thickness is not None:
            raise InputError("give surface_density OR density with thickness, not both", field="surface_density",
                             fix="pass e.g. surface_density='10 kg/m^2', or density='800 kg/m^3' and "
                                 "thickness='12.5 mm'")
        return surface_density
    if density is None or thickness is None:
        raise InputError("missing panel mass: give surface_density, or density and thickness",
                         field="surface_density", fix="pass e.g. surface_density='10 kg/m^2'")
    return density * thickness


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="mass_law_transmission_loss",
    title="Mass law transmission loss of a single limp panel (normal, field or random incidence)",
    description="Transmission loss (sound reduction) of a single homogeneous panel below its coincidence "
                "frequency from its surface density (kg/m^2) or density and thickness: normal incidence "
                "TL0 = 10 lg(1 + (pi f m / (rho c))^2), field incidence TL0 - 5 dB, random incidence "
                "TL0 - 10 lg(0.23 TL0). About +6 dB per doubling of mass or frequency.",
    inputs=[Input("frequency", "Hz", "frequency (band mid-frequency)", min=20, max=20000, aliases=("f",)),
            Input("surface_density", "kg/m^2", "panel mass per unit area", optional=True, gt=0, max=5000,
                  aliases=("m", "mass_per_area")),
            Input("density", "kg/m^3", "panel material density (with thickness)", optional=True, gt=0, max=25000),
            Input("thickness", "m", "panel thickness (with density)", optional=True, gt=0, max=2),
            Input("incidence", description="sound field on the source side",
                  choices={"normal": "plane wave at normal incidence (exact limp-panel result)",
                           "field": "field incidence (0-78 deg), typical of real rooms: TL0 - 5 dB",
                           "random": "random incidence (0-90 deg): TL0 - 10 lg(0.23 TL0)"}),
            Input("rho_c", "Pa*s/m", "characteristic impedance of the surrounding air", default=413.3,
                  default_note=RHOC_NOTE, gt=0, max=1e7)],
    outputs=[Output("tl", "dB", "transmission loss for the chosen incidence"),
             Output("tl_normal", "dB", "normal-incidence mass-law TL0"),
             Output("surface_density", "kg/m^2", "panel surface density used")],
    formula=["TL0 = 10 lg(1 + (omega m / (2 rho c))^2) = 10 lg(1 + (pi f m / (rho c))^2)",
             "TL0 ~ 20 lg(f m) - 42.4 dB (SI, rho c = 413 rayl, TL0 > ~15 dB)",
             "field: TL = TL0 - 5 dB", "random: TL = TL0 - 10 lg(0.23 TL0)"],
    assumptions=["limp, homogeneous, infinite panel (stiffness and resonances neglected)", "valid well below the "
                 "coincidence (critical) frequency and well above the first panel resonance", "no leaks or "
                 "flanking paths"],
    citations=[R.C_TL_KINSLER, C_VER_TL, R.C_TL_BIES],
    confidence="medium",
    accuracy="field-incidence mass law is typically within +/-3-5 dB of measurements below coincidence",
    tags=["mass law", "transmission loss", "sound reduction index", "soundproofing", "wall insulation",
          "drywall", "panel", "6 db per doubling", "soundproof wall"],
    golden=[
        Golden({"frequency": "500 Hz", "surface_density": "10 kg/m^2", "incidence": "normal",
                "rho_c": "415 Pa*s/m"}, {"tl": 31.564466, "tl_normal": 31.564466}, rel_tol=1e-6, kind="hand",
               source="hand: pi*500*10/415 = 37.8502; 10 lg(1 + 37.8502^2) = 10 lg(1433.64) = 31.564466 dB"),
        Golden({"frequency": "500 Hz", "density": "800 kg/m^3", "thickness": "12.5 mm", "incidence": "field",
                "rho_c": "415 Pa*s/m"}, {"tl": 26.564466, "surface_density": 10.0}, rel_tol=1e-6, kind="hand",
               source="hand: m = 800*0.0125 = 10 kg/m^2; TL0 = 31.564466; field = TL0 - 5 = 26.564466 dB"),
        Golden({"frequency": "1 kHz", "surface_density": "10 kg/m^2", "incidence": "random", "rho_c": "415 Pa*s/m"},
               {"tl": 28.215624, "tl_normal": 37.582793}, rel_tol=1e-6, kind="hand",
               source="hand: TL0 = 10 lg(1 + 75.7004^2) = 37.582793; random = 37.582793 - 10 lg(0.23*37.582793) "
                      "= 37.582793 - 9.367169 = 28.215624 dB"),
        Golden({"frequency": "500 Hz", "incidence": "field"}, raises="InputError", kind="hand",
               source="no panel mass -> refused"),
    ],
)
def mass_law_transmission_loss(frequency, surface_density, density, thickness, incidence, rho_c):
    m = _surface_density(surface_density, density, thickness)
    tl0 = 10.0 * math.log10(1.0 + (math.pi * frequency * m / rho_c) ** 2)
    w = []
    if incidence == "normal":
        tl = tl0
    elif incidence == "field":
        tl = tl0 - 5.0
    else:
        if tl0 <= 1.0 / 0.23:
            raise RangeError(f"TL0 = {tl0:.2g} dB is too small for the random-incidence formula",
                             fix="use incidence 'field' or 'normal' for very light panels / low frequencies")
        tl = tl0 - 10.0 * math.log10(0.23 * tl0)
    if tl0 < 15:
        w.append("TL0 < 15 dB: the panel is nearly transparent; the mass-law approximations are rough here")
    return {"tl": tl, "tl_normal": tl0, "surface_density": m, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="coincidence_frequency",
    title="Coincidence (critical) frequency of a panel from E, density, Poisson ratio and thickness",
    description="Critical frequency at which the bending-wave speed in a plate equals the speed of sound in air: "
                "f_c = c^2 / (2 pi) sqrt(m / B), B = E h^3 / (12 (1 - nu^2)), m = rho h. Above f_c the mass law "
                "breaks down (coincidence dip). Also returns surface density and bending stiffness.",
    inputs=[Input("youngs_modulus", "Pa", "Young's modulus of the panel material (e.g. '200 GPa')", gt=0,
                  max=1.2e12, aliases=("e",)),
            Input("density", "kg/m^3", "panel material density", gt=0, max=25000),
            Input("poisson", "1", "Poisson's ratio", min=0, lt=0.5, aliases=("nu",)),
            Input("thickness", "m", "panel thickness", gt=0, max=1),
            Input("air_temperature", "K", "air temperature (sets c)", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="60 degC"),
            Input("sound_speed", "m/s", "speed of sound in the surrounding fluid (overrides air_temperature)",
                  optional=True, gt=0, max=5000)],
    outputs=[Output("f_c", "Hz", "coincidence (critical) frequency"),
             Output("surface_density", "kg/m^2", "surface density m = rho h"),
             Output("bending_stiffness", "N*m", "bending stiffness per unit width B = E h^3 / (12 (1 - nu^2))"),
             Output("fc_times_thickness", "Hz*m", "product f_c * h (a material constant)")],
    formula=["B = E h^3 / (12 (1 - nu^2))", "m = rho h", "f_c = (c^2 / (2 pi)) sqrt(m / B)"],
    assumptions=["thin isotropic plate (bending-wave theory)", "orthotropic panels (corrugated, ribbed, timber) "
                 "have a range of coincidence frequencies"],
    citations=[R.C_TL_BIES, cite(R.KINSLER4, "Ch. 4 (transverse waves in plates) and Ch. 12 (coincidence effect)")],
    confidence="high",
    tags=["critical frequency", "coincidence frequency", "coincidence dip", "panel stiffness", "bending wave",
          "glass", "steel sheet", "drywall"],
    golden=[
        Golden({"youngs_modulus": "200 GPa", "density": "7850 kg/m^3", "poisson": 0.3, "thickness": "1 mm"},
               {"f_c": 12275.491, "surface_density": 7.85, "bending_stiffness": 18.315018}, rel_tol=1e-6,
               kind="hand",
               source="hand: B = 2e11*1e-9/(12*0.91) = 18.315018 N*m; m = 7.85 kg/m^2; c(20 degC) = 343.2368; "
                      "c^2/(2 pi) = 18750.0; sqrt(7.85/18.315018) = 0.654682; f_c = 12275.491 Hz"),
        Golden({"youngs_modulus": "70 GPa", "density": "2700 kg/m^3", "poisson": 0.33, "thickness": "3 mm"},
               {"f_c": 4013.9612, "fc_times_thickness": 12.041884}, rel_tol=1e-6, kind="hand",
               source="hand: B = 7e10*2.7e-8/(12*0.8911) = 176.74784 N*m; m = 8.1 kg/m^2; f_c = 18750.0*"
                      "sqrt(8.1/176.74784) = 4013.9612 Hz; f_c h = 12.041884 Hz*m"),
        Golden({"youngs_modulus": "200 GPa", "density": "7850 kg/m^3", "poisson": 0.3, "thickness": "1 mm",
                "sound_speed": "343 m/s"}, {"f_c": 12258.562}, rel_tol=1e-6, kind="hand",
               source="hand: 343^2/(2 pi) = 18724.99; *0.654682 = 12258.562 Hz"),
    ],
)
def coincidence_frequency(youngs_modulus, density, poisson, thickness, air_temperature, sound_speed):
    c = sound_speed if sound_speed is not None else N.c_air(air_temperature)
    b = youngs_modulus * thickness ** 3 / (12.0 * (1.0 - poisson ** 2))
    m = density * thickness
    fc = c * c / (2.0 * math.pi) * math.sqrt(m / b)
    return {"f_c": fc, "surface_density": m, "bending_stiffness": b, "fc_times_thickness": fc * thickness}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="single_panel_tl_sharp",
    title="Single panel transmission loss incl. coincidence region (Sharp method per Bies & Hansen)",
    description="Field-incidence transmission loss of a single homogeneous panel over the whole frequency range by "
                "Sharp's prediction method as given by Bies & Hansen: field-incidence mass law TL0 - 5.5 dB up to "
                "f_c/2, the damping-controlled formula TL0 + 10 lg(2 eta f / (pi f_c)) from f_c upward (TL0 = "
                "normal-incidence mass law), and a straight line in lg f between f_c/2 and f_c. Needs the "
                "coincidence frequency (acoustics.coincidence_frequency) and the panel loss factor.",
    inputs=[Input("frequency", "Hz", "frequency (band mid-frequency)", min=20, max=20000, aliases=("f",)),
            Input("surface_density", "kg/m^2", "panel mass per unit area", gt=0, max=5000, aliases=("m",)),
            Input("critical_frequency", "Hz", "coincidence frequency f_c of the panel", gt=0, max=1e5,
                  aliases=("f_c", "coincidence_frequency")),
            Input("loss_factor", "1", "total loss factor eta of the panel (e.g. 0.01-0.03 for gypsum board)",
                  gt=0, max=1, soft_min=1e-4, soft_max=0.2, aliases=("eta",)),
            Input("rho_c", "Pa*s/m", "characteristic impedance of the surrounding air", default=413.3,
                  default_note=RHOC_NOTE, gt=0, max=1e7)],
    outputs=[Output("tl", "dB", "field-incidence transmission loss"),
             Output("tl_normal", "dB", "normal-incidence mass law TL0 at the frequency"),
             Output("tl_point_a", "dB", "TL at f_c/2 (end of the mass-law region)"),
             Output("tl_point_b", "dB", "TL at f_c (start of the damping-controlled region)"),
             Output("region", "text", "prediction region used")],
    formula=["TL0 = 10 lg(1 + (pi f m / (rho c))^2)  (normal-incidence mass law, B&H 5e Eq. 7.40)",
             "f <= f_c/2: TL = TL0 - 5.5 dB  (field incidence, B&H 5e Eq. 7.42)",
             "f >= f_c: TL = 10 lg(1 + (pi f m / (rho c))^2) + 10 lg(2 eta f / (pi f_c))  (B&H 5e Eq. 7.44)",
             "f_c/2 < f < f_c: straight line in lg f between TL(f_c/2) and TL(f_c)",
             "check: TL(f_c) ~ 20 lg(f_c m) + 10 lg eta - 44 (B&H design-chart point B)"],
    assumptions=["homogeneous isotropic panel, field incidence (one-third-octave band field-incidence correction "
                 "5.5 dB)", "no leaks or flanking", "panel resonances (well below f_c/2) not modelled",
                 "SI units: f in Hz, m in kg/m^2, rho c in Pa*s/m"],
    citations=[R.C_SHARP_BIES5, R.C_SHARP, R.C_TL_BIES],
    confidence="medium",
    accuracy="+/-3-5 dB typical (Sharp 1978 comparison with measurements)",
    tags=["sharp method", "coincidence region", "transmission loss prediction", "single wall", "glass pane",
          "drywall tl", "plateau"],
    golden=[
        Golden({"frequency": "500 Hz", "surface_density": "10 kg/m^2", "critical_frequency": "2500 Hz",
                "loss_factor": 0.01}, {"tl": 26.100095, "tl_normal": 31.600095,
                                       "region": "mass law (f <= f_c/2)"}, rel_tol=1e-6, kind="hand",
               source="hand per B&H 5e Eq. 7.40/7.42: pi*500*10/413.3 = 38.006202; 10 lg(1 + 1444.4714) = "
                      "31.600095 dB; field = 31.600095 - 5.5 = 26.100095 dB"),
        Golden({"frequency": "5 kHz", "surface_density": "10 kg/m^2", "critical_frequency": "2500 Hz",
                "loss_factor": 0.01}, {"tl": 32.646221}, rel_tol=1e-6, kind="hand",
               source="hand per B&H 5e Eq. 7.44: pi*5000*10/413.3 = 380.06202; 10 lg(1 + 380.06202^2) = 51.597120; "
                      "10 lg(2*0.01*5000/(pi*2500)) = -18.950899; TL = 51.597120 - 18.950899 = 32.646221 dB"),
        Golden({"frequency": "2.5 kHz", "surface_density": "10 kg/m^2", "critical_frequency": "2500 Hz",
                "loss_factor": 0.01}, {"tl": 23.615411, "tl_point_b": 23.615411}, rel_tol=1e-6, kind="hand",
               source="hand per B&H 5e Eq. 7.44 at f = f_c: 10 lg(1 + 190.03101^2) = 45.576610; 10 lg(2*0.01/pi) = "
                      "-21.961199; TL = 23.615411 dB. Cross-check: B&H design-chart point B = 20 lg(25000) + "
                      "10 lg 0.01 - 44 = 87.958800 - 20 - 44 = 23.958800 dB (0.34 dB apart: the chart rounds "
                      "-44.3 to -44)"),
        Golden({"frequency": "1767.767 Hz", "surface_density": "10 kg/m^2", "critical_frequency": "2500 Hz",
                "loss_factor": 0.01}, {"tl": 28.835891, "tl_point_a": 34.056371}, rel_tol=1e-6, kind="hand",
               source="hand: geometric mean of 1250 and 2500 Hz -> midpoint of TL(1250) = 10 lg(1 + 95.015505^2) - "
                      "5.5 = 39.556371 - 5.5 = 34.056371 dB and TL(2500) = 23.615411 dB: (34.056371 + 23.615411)/2 "
                      "= 28.835891 dB"),
        Golden({"frequency": "5 kHz", "surface_density": "10 kg/m^2", "critical_frequency": "2500 Hz",
                "loss_factor": 0.01, "rho_c": "415 Pa*s/m"}, {"tl": 32.610567}, rel_tol=1e-6, kind="hand",
               source="hand: pi*50000/415 = 378.50514; 10 lg(1 + 378.50514^2) = 51.561466; - 18.950899 = "
                      "32.610567 dB"),
    ],
)
def single_panel_tl_sharp(frequency, surface_density, critical_frequency, loss_factor, rho_c):
    m, fc, eta = surface_density, critical_frequency, loss_factor

    def tl0(f):
        return 10.0 * math.log10(1.0 + (math.pi * f * m / rho_c) ** 2)

    def ta(f):
        return tl0(f) - 5.5

    def tb(f):
        return tl0(f) + 10.0 * math.log10(2.0 * eta * f / (math.pi * fc))

    f = frequency
    a, b = ta(fc / 2.0), tb(fc)
    if f <= fc / 2.0:
        tl, reg = ta(f), "mass law (f <= f_c/2)"
    elif f >= fc:
        tl, reg = tb(f), "above coincidence (damping controlled)"
    else:
        tl = a + (b - a) * math.log10(f / (fc / 2.0)) / math.log10(2.0)
        reg = "transition f_c/2 .. f_c (interpolated)"
    w = []
    if tl0(f) < 15:
        w.append("TL0 < 15 dB: the panel is nearly transparent; the mass-law approximations are rough here")
    return {"tl": tl, "tl_normal": tl0(f), "tl_point_a": a, "tl_point_b": b, "region": reg, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="double_wall_resonance",
    title="Mass-air-mass resonance f0 of a double wall / double glazing and cavity limit frequency",
    description="Resonance frequency of two panels coupled by the air cavity between them, f0 = (1/2pi) "
                "sqrt(rho c^2 (m1 + m2) / (d m1 m2)) (about 60 sqrt((m1+m2)/(m1 m2 d)) in SI), below which the "
                "double wall is no better than a single wall of the same total mass; and the frequency "
                "f_l = c / (2 pi d) where the cavity stops acting as a spring.",
    inputs=[Input("m1", "kg/m^2", "surface density of panel 1", gt=0, max=5000),
            Input("m2", "kg/m^2", "surface density of panel 2", gt=0, max=5000),
            Input("cavity_depth", "m", "air gap between the panels", gt=0, max=2, aliases=("d", "gap")),
            Input("cavity", description="cavity condition",
                  choices={"empty": "empty air cavity: adiabatic air spring (rho c^2)",
                           "absorbent_filled": "cavity filled with fibrous absorbent: isothermal limit "
                                               "(rho c^2 / gamma), f0 lower by sqrt(1.4)"}),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="60 degC")],
    outputs=[Output("f0", "Hz", "mass-air-mass resonance frequency"),
             Output("f_limit", "Hz", "cavity limiting frequency c / (2 pi d)")],
    formula=["f0 = (1/(2 pi)) sqrt(K (m1 + m2) / (d m1 m2)),  K = rho c^2 (empty) or rho c^2 / gamma (filled)",
             "f_l = c / (2 pi d)"],
    assumptions=["panels unconnected (no studs bridging) and limp", "normal-incidence air-spring model", "ideal-gas "
                 "air at the given temperature and 101.325 kPa"],
    citations=[R.C_TL_BIES, R.C_SHARP, cite(R.KINSLER4, "Ch. 12 (double walls: mass-air-mass resonance)")],
    confidence="high",
    accuracy="measured dips sit within about +/-20 % of f0 (oblique incidence, panel stiffness)",
    tags=["double wall", "mass air mass resonance", "double glazing", "stud wall", "air gap", "decoupled wall",
          "resonance frequency", "soundproofing"],
    golden=[
        Golden({"m1": "10 kg/m^2", "m2": "10 kg/m^2", "cavity_depth": "100 mm", "cavity": "empty"},
               {"f0": 84.772981, "f_limit": 546.27827}, rel_tol=1e-6, kind="hand",
               source="hand: rho = 1.2040848, c = 343.2368; rho c^2 = 1.4*101325 = 141855; (m1+m2)/(d m1 m2) = 20/10 = 2; "
                      "f0 = sqrt(283710)/(2 pi) = 84.772981 Hz (cf. the 60 sqrt(2) = 84.85 rule); f_l = "
                      "343.2368/(2 pi 0.1) = 546.27827 Hz"),
        Golden({"m1": "10 kg/m^2", "m2": "10 kg/m^2", "cavity_depth": "100 mm", "cavity": "absorbent_filled"},
               {"f0": 71.646245}, rel_tol=1e-6, kind="hand", source="hand: 84.772981 / sqrt(1.4) = 71.646245 Hz"),
        Golden({"m1": "12 kg/m^2", "m2": "25 kg/m^2", "cavity_depth": "50 mm", "cavity": "empty"},
               {"f0": 94.145093}, rel_tol=1e-6, kind="hand",
               source="hand: (12+25)/(0.05*12*25) = 2.466667; f0 = sqrt(141855*2.466667)/(2 pi) = 94.145093 Hz"),
    ],
)
def double_wall_resonance(m1, m2, cavity_depth, cavity, air_temperature):
    c = N.c_air(air_temperature)
    k = N.rho_air(air_temperature) * c * c
    if cavity == "absorbent_filled":
        k /= N.GAMMA_AIR
    f0 = math.sqrt(k * (m1 + m2) / (cavity_depth * m1 * m2)) / (2.0 * math.pi)
    return {"f0": f0, "f_limit": c / (2.0 * math.pi * cavity_depth)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="double_wall_tl_sharp",
    title="Double wall transmission loss (Sharp's method: below f0, f0 to f_l, above f_l)",
    description="Field-incidence transmission loss of a double wall with unconnected leaves and an absorbent-lined "
                "cavity by Sharp's method: mass law of the total mass below the mass-air-mass resonance f0; "
                "TL1 + TL2 + 20 lg(f d) - 29 between f0 and f_l = c/(2 pi d); TL1 + TL2 + 6 above f_l, where TL1 "
                "and TL2 are the field-incidence mass-law values of each leaf.",
    inputs=[Input("frequency", "Hz", "frequency (band mid-frequency)", min=20, max=20000, aliases=("f",)),
            Input("m1", "kg/m^2", "surface density of leaf 1", gt=0, max=5000),
            Input("m2", "kg/m^2", "surface density of leaf 2", gt=0, max=5000),
            Input("cavity_depth", "m", "air gap between the leaves", gt=0, max=2, aliases=("d", "gap")),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="60 degC")],
    outputs=[Output("tl", "dB", "field-incidence transmission loss of the double wall"),
             Output("f0", "Hz", "mass-air-mass resonance (empty-cavity value)"),
             Output("f_limit", "Hz", "cavity limiting frequency c / (2 pi d)"),
             Output("region", "text", "prediction region used")],
    formula=["TL_i = 20 lg(f m_i) - 47 (field-incidence mass law, SI)",
             "f < f0: TL = 20 lg(f (m1 + m2)) - 47", "f0 < f < f_l: TL = TL1 + TL2 + 20 lg(f d) - 29",
             "f > f_l: TL = TL1 + TL2 + 6"],
    assumptions=["leaves structurally unconnected (no rigid studs / ties; resilient channels reduce but do not "
                 "remove bridging)", "cavity contains sound-absorbing material", "valid below the coincidence "
                 "frequency of both leaves (check with acoustics.coincidence_frequency)", "no leaks or flanking"],
    citations=[R.C_SHARP, R.C_TL_BIES],
    confidence="medium",
    accuracy="+/-5 dB typical; real stud walls are often limited by structural bridging",
    tags=["double wall", "stud wall transmission loss", "decoupled wall", "soundproof wall", "double glazing",
          "staggered stud", "sharp"],
    golden=[
        Golden({"frequency": "63 Hz", "m1": "10 kg/m^2", "m2": "10 kg/m^2", "cavity_depth": "100 mm"},
               {"tl": 15.007411, "region": "below f0 (total mass law)"}, rel_tol=1e-6, kind="hand",
               source="hand: f0 = 84.77 Hz > 63 Hz; TL = 20 lg(63*20) - 47 = 62.007411 - 47 = 15.007411 dB"),
        Golden({"frequency": "250 Hz", "m1": "10 kg/m^2", "m2": "10 kg/m^2", "cavity_depth": "100 mm"},
               {"tl": 40.876401}, rel_tol=1e-6, kind="hand",
               source="hand: TL1 = TL2 = 20 lg 2500 - 47 = 20.958800; TL = 41.917600 + 20 lg 25 - 29 = 41.917600 "
                      "+ 27.958800 - 29 = 40.876401 dB"),
        Golden({"frequency": "1 kHz", "m1": "10 kg/m^2", "m2": "10 kg/m^2", "cavity_depth": "100 mm"},
               {"tl": 72.0, "f_limit": 546.27827}, rel_tol=1e-6, kind="hand",
               source="hand: f > f_l = 546.3 Hz; TL = 2*(20 lg 10000 - 47) + 6 = 2*33 + 6 = 72 dB"),
    ],
)
def double_wall_tl_sharp(frequency, m1, m2, cavity_depth, air_temperature):
    res = double_wall_resonance.compute(m1=m1, m2=m2, cavity_depth=cavity_depth, cavity="empty",
                                        air_temperature=air_temperature)
    f0, fl, f, d = res["f0"], res["f_limit"], frequency, cavity_depth

    def tl1(m):
        return 20.0 * math.log10(f * m) - 47.0

    if f < f0:
        tl, reg = 20.0 * math.log10(f * (m1 + m2)) - 47.0, "below f0 (total mass law)"
    elif f < fl:
        tl, reg = tl1(m1) + tl1(m2) + 20.0 * math.log10(f * d) - 29.0, "f0 .. f_l (air-spring coupled)"
    else:
        tl, reg = tl1(m1) + tl1(m2) + 6.0, "above f_l (uncoupled leaves)"
    w = ["just above f0 the model is discontinuous; expect a dip near the resonance"] if f0 <= f < 1.5 * f0 else []
    return {"tl": tl, "f0": f0, "f_limit": fl, "region": reg, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="composite_transmission_loss",
    title="Composite wall transmission loss (wall + window + door + gaps): area-weighted tau",
    description="Overall transmission loss of a partition made of several elements (wall, door, window, vent, "
                "gaps / cracks with TL = 0): tau_i = 10^(-TL_i/10), TL = -10 lg(sum S_i tau_i / sum S_i). Shows "
                "how a small leak or a weak door dominates the result, and which element transmits the most.",
    inputs=[Input("areas", "m^2", "list of element areas (e.g. wall net area, door, window, gap)", many=True,
                  min_items=1, max_items=100, gt=0),
            Input("tls", "dB", "list of element transmission losses, one per area (0 dB for an open gap)",
                  many=True, min_items=1, max_items=100, **TL_RANGE)],
    outputs=[Output("tl", "dB", "composite transmission loss"),
             Output("tau", "1", "area-averaged transmission coefficient"),
             Output("dominant_element", "1", "index (0-based) of the element transmitting the most energy",
                    integer=True),
             Output("dominant_share", "%", "share of the transmitted energy through the dominant element")],
    formula=["tau_i = 10^(-TL_i/10)", "tau = sum S_i tau_i / sum S_i", "TL = -10 lg tau"],
    assumptions=["elements are acoustically independent; same incident sound field on all", "areas are the "
                 "visible areas (subtract door / window from the wall area)"],
    citations=[R.C_TL_BIES, cite(R.KINSLER4, "Ch. 12 (composite partitions, transmission coefficient)")],
    confidence="high",
    constraints=[Constraint("areas and tls have the same length", lambda v: len(v["areas"]) == len(v["tls"]),
                            fix="give one TL per element area, in the same order")],
    tags=["composite wall", "door", "window", "air gap", "leak", "weak link", "sound leak", "soundproofing",
          "transmission coefficient", "average tl"],
    golden=[
        Golden({"areas": ["10 m^2", "2 m^2", "0.01 m^2"], "tls": ["50 dB", "25 dB", "0 dB"]},
               {"tl": 28.640494, "dominant_element": 2, "dominant_share": 60.884}, rel_tol=1e-4, kind="hand",
               source="hand: S tau = 10*1e-5 + 2*10^-2.5 + 0.01*1 = 1e-4 + 6.32456e-3 + 0.01 = 0.0164246; "
                      "/12.01 = 1.367579e-3; TL = 28.640494 dB; gap share 0.01/0.0164246 = 60.884 %"),
        Golden({"areas": ["10 m^2", "2 m^2"], "tls": ["50 dB", "25 dB"]}, {"tl": 32.713382, "dominant_element": 1},
               rel_tol=1e-6, kind="hand",
               source="hand: (1e-4 + 6.32456e-3)/12 = 5.353801e-4; TL = -10 lg = 32.713382 dB"),
    ],
)
def composite_transmission_loss(areas, tls):
    st = [s * 10.0 ** (-t / 10.0) for s, t in zip(areas, tls)]
    tot = sum(st)
    tau = tot / sum(areas)
    i = max(range(len(st)), key=lambda j: st[j])
    return {"tl": -10.0 * math.log10(tau), "tau": tau, "dominant_element": i, "dominant_share": 100.0 * st[i] / tot}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="receiving_room_level",
    title="Sound level in the next room through a wall: L2 = L1 - TL + 10 lg(S / A2)",
    description="Predicted reverberant sound pressure level in a receiving room from the level in the source "
                "room, the transmission loss and area of the separating partition, and the absorption of the "
                "receiving room (give A2 directly, or its volume and reverberation time: A2 = 0.16 V / T).",
    inputs=[Input("source_level", "dBSPL", "average SPL in the source room", min=0, max=194, aliases=("l1",)),
            Input("tl", "dB", "transmission loss (sound reduction index) of the partition", **TL_RANGE),
            Input("partition_area", "m^2", "area of the separating partition", gt=0, aliases=("s",)),
            Input("receiving_absorption", "m^2", "absorption area of the receiving room A2", optional=True, gt=0),
            Input("receiving_volume", "m^3", "receiving room volume (with receiving_t60)", optional=True, gt=0),
            Input("receiving_t60", "s", "receiving room reverberation time (with receiving_volume)", optional=True,
                  gt=0, max=30)],
    outputs=[Output("receiving_level", "dBSPL", "average SPL in the receiving room"),
             Output("level_difference", "dB", "level difference D = L1 - L2"),
             Output("receiving_absorption", "m^2", "receiving room absorption used")],
    formula=["L2 = L1 - TL + 10 lg(S / A2)", "A2 = 0.16 V / T  (ISO 16283-1 convention)"],
    assumptions=["diffuse fields in both rooms", "transmission only through the partition (no flanking, no leaks)",
                 "receiving level is the room average (not close to the wall)"],
    citations=[cite(R.ISO16283, "Clause 3 (apparent sound reduction index R' = D + 10 lg(S/A), A = 0.16 V/T)"),
               R.C_TL_BIES],
    confidence="high",
    accuracy="+/-3 dB typical (flanking usually makes real results worse)",
    constraints=[Constraint("give receiving_absorption, or receiving_volume and receiving_t60",
                            lambda v: (v["receiving_absorption"] is not None and v["receiving_volume"] is None
                                       and v["receiving_t60"] is None)
                            or (v["receiving_absorption"] is None and v["receiving_volume"] is not None
                                and v["receiving_t60"] is not None),
                            fix="pass receiving_absorption, or both receiving_volume and receiving_t60")],
    tags=["noise through wall", "neighbour noise", "room to room", "level difference", "receiving room",
          "how loud next door", "sound insulation prediction"],
    golden=[
        Golden({"source_level": "90 dB", "tl": "45 dB", "partition_area": "10 m^2", "receiving_absorption": "20 m^2"},
               {"receiving_level": 41.989700, "level_difference": 48.010300}, rel_tol=1e-6, kind="hand",
               source="hand: 90 - 45 + 10 lg(10/20) = 45 - 3.010300 = 41.989700 dB"),
        Golden({"source_level": "90 dB", "tl": "45 dB", "partition_area": "10 m^2", "receiving_volume": "50 m^3",
                "receiving_t60": "0.5 s"}, {"receiving_level": 42.958800, "receiving_absorption": 16.0},
               rel_tol=1e-6, kind="hand",
               source="hand: A2 = 0.16*50/0.5 = 16 m^2; 90 - 45 + 10 lg(10/16) = 45 - 2.041200 = 42.958800 dB"),
    ],
)
def receiving_room_level(source_level, tl, partition_area, receiving_absorption, receiving_volume, receiving_t60):
    a2 = receiving_absorption if receiving_absorption is not None else 0.16 * receiving_volume / receiving_t60
    l2 = source_level - tl + 10.0 * math.log10(partition_area / a2)
    return {"receiving_level": l2, "level_difference": source_level - l2, "receiving_absorption": a2}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="field_sound_insulation",
    title="Field sound insulation from measured levels: D, apparent R', DnT, Dn (ISO 16283-1)",
    description="From measured average levels in the source and receiving rooms, the partition area and the "
                "receiving room volume and reverberation time: level difference D, apparent sound reduction index "
                "R' = D + 10 lg(S/A), standardized level difference DnT = D + 10 lg(T/0.5 s) and normalized level "
                "difference Dn = D - 10 lg(A/10 m^2).",
    inputs=[Input("source_level", "dBSPL", "average SPL in the source room (one band)", min=0, max=194,
                  aliases=("l1",)),
            Input("receiving_level", "dBSPL", "average SPL in the receiving room, background-corrected",
                  min=-20, max=194, aliases=("l2",)),
            Input("partition_area", "m^2", "area of the common partition", gt=0, aliases=("s",)),
            Input("receiving_volume", "m^3", "receiving room volume", gt=0),
            Input("receiving_t60", "s", "receiving room reverberation time", gt=0, max=30)],
    outputs=[Output("level_difference", "dB", "level difference D = L1 - L2"),
             Output("apparent_tl", "dB", "apparent sound reduction index R'"),
             Output("dnt", "dB", "standardized level difference DnT (T0 = 0.5 s)"),
             Output("dn", "dB", "normalized level difference Dn (A0 = 10 m^2)"),
             Output("receiving_absorption", "m^2", "receiving room absorption A = 0.16 V / T")],
    formula=["D = L1 - L2", "A = 0.16 V / T", "R' = D + 10 lg(S / A)", "DnT = D + 10 lg(T / T0),  T0 = 0.5 s",
             "Dn = D - 10 lg(A / A0),  A0 = 10 m^2"],
    assumptions=["one frequency band at a time; levels are space-averaged and background-corrected",
                 "R' includes flanking transmission (hence 'apparent')"],
    citations=[cite(R.ISO16283, "Clause 3 (terms and definitions: D, Dn, DnT, R') and the A = 0.16 V/T relation")],
    confidence="high",
    tags=["field measurement", "apparent sound reduction index", "dnt", "dn", "level difference",
          "sound insulation test", "iso 16283", "fstc"],
    golden=[
        Golden({"source_level": "95 dB", "receiving_level": "50 dB", "partition_area": "12 m^2",
                "receiving_volume": "40 m^3", "receiving_t60": "0.6 s"},
               {"level_difference": 45.0, "apparent_tl": 45.511525, "dnt": 45.791812, "dn": 44.719713,
                "receiving_absorption": 10.666667}, rel_tol=1e-6, kind="hand",
               source="hand: A = 0.16*40/0.6 = 10.666667 m^2; R' = 45 + 10 lg(12/10.666667) = 45.511525; DnT = "
                      "45 + 10 lg 1.2 = 45.791812; Dn = 45 - 10 lg 1.0666667 = 44.719713 dB"),
        Golden({"source_level": "90 dB", "receiving_level": "40 dB", "partition_area": "10 m^2",
                "receiving_volume": "31.25 m^3", "receiving_t60": "0.5 s"},
               {"apparent_tl": 50.0, "dnt": 50.0, "dn": 50.0}, rel_tol=1e-9, kind="hand",
               source="hand: A = 0.16*31.25/0.5 = 10 m^2 = S = A0 and T = T0, so R' = DnT = Dn = D = 50 dB"),
    ],
)
def field_sound_insulation(source_level, receiving_level, partition_area, receiving_volume, receiving_t60):
    d = source_level - receiving_level
    a = 0.16 * receiving_volume / receiving_t60
    return {"level_difference": d, "apparent_tl": d + 10.0 * math.log10(partition_area / a),
            "dnt": d + 10.0 * math.log10(receiving_t60 / 0.5), "dn": d - 10.0 * math.log10(a / 10.0),
            "receiving_absorption": a}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="stc_rating",
    title="Sound Transmission Class (STC) from 16 third-octave TL values 125 Hz - 4 kHz (ASTM E413)",
    description="Fits the ASTM E413 reference contour to measured or predicted transmission loss values in the 16 "
                "one-third-octave bands 125 Hz - 4 kHz: the highest contour with a sum of deficiencies <= 32 dB "
                "and no deficiency > 8 dB; STC is the contour value at 500 Hz. Reports which rule governs.",
    inputs=[Input("tl", "dB", "16 transmission loss values at 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, "
                              "1250, 1600, 2000, 2500, 3150, 4000 Hz", many=True, min_items=16, max_items=16,
                  **TL_RANGE)],
    outputs=[Output("stc", "1", "Sound Transmission Class", integer=True),
             Output("sum_deficiencies", "dB", "sum of deficiencies below the fitted contour"),
             Output("max_deficiency", "dB", "largest single deficiency"),
             Output("governing_rule", "text", "rule that stops the next higher contour"),
             Output("deficiencies", "dB", "deficiency in each band (contour minus TL, if positive)", many=True)],
    formula=["contour_N(f) = N + C(f), C from ASTM E413 Table 1 (125 Hz: -16 ... 500 Hz: 0 ... 1250-4000 Hz: +4)",
             "deficiency_i = max(0, contour_N(f_i) - TL_i)", "STC = largest N with sum(deficiency) <= 32 dB and "
             "max(deficiency) <= 8 dB"],
    assumptions=["TL values in the 16 standard bands, in order, used as given (no extra rounding)",
                 "laboratory TL gives STC; field data (ASTM E336) give FSTC / ASTC"],
    citations=[cite(R.ASTM_E413, "Table 1 (reference contour) and the fitting procedure (32 dB sum, 8 dB maximum "
                                 "deficiency; rating = contour value at 500 Hz)")],
    confidence="high",
    tags=["stc", "sound transmission class", "astm e413", "wall rating", "door stc", "window stc",
          "single number rating", "sound insulation rating"],
    golden=[
        Golden({"tl": ["24 dB", "27 dB", "30 dB", "33 dB", "36 dB", "39 dB", "40 dB", "41 dB", "42 dB", "43 dB",
                       "44 dB", "44 dB", "44 dB", "44 dB", "44 dB", "44 dB"]},
               {"stc": 42, "sum_deficiencies": 32.0, "max_deficiency": 2.0,
                "governing_rule": "sum of deficiencies (32 dB)"}, rel_tol=1e-9, kind="hand",
               source="hand: TL = contour + 40 exactly; contour 42 gives 2 dB in all 16 bands = 32 dB (allowed), "
                      "contour 43 gives 48 dB -> STC 42"),
        Golden({"tl": ["34 dB", "37 dB", "40 dB", "43 dB", "46 dB", "49 dB", "50 dB", "51 dB", "52 dB", "53 dB",
                       "54 dB", "54 dB", "54 dB", "39 dB", "54 dB", "54 dB"]},
               {"stc": 43, "sum_deficiencies": 8.0, "max_deficiency": 8.0, "governing_rule": "8 dB maximum deficiency"},
               rel_tol=1e-9, kind="hand",
               source="hand: contour + 50 with a 15 dB dip at 2500 Hz (39 dB); contour 43 at 2500 Hz = 43 + 4 = "
                      "47 -> deficiency 47 - 39 = 8 dB (limit), sum 8; contour 44 -> 48 - 39 = 9 dB > 8 -> STC 43"),
        Golden({"tl": ["23 dB", "26 dB", "29 dB", "32 dB", "35 dB", "38 dB", "45 dB", "46 dB", "47 dB", "48 dB",
                       "49 dB", "49 dB", "49 dB", "49 dB", "49 dB", "49 dB"]},
               {"stc": 44, "sum_deficiencies": 30.0, "max_deficiency": 5.0}, rel_tol=1e-9, kind="hand",
               source="hand: contour + 45 with the six bands 125-400 Hz 6 dB low; contour 44: 6*5 = 30 dB; "
                      "contour 45: 6*6 = 36 > 32 -> STC 44"),
        Golden({"tl": ["40 dB"] * 15}, raises="InputError", kind="hand", source="15 values -> refused"),
    ],
)
def stc_rating(tl):
    tbl = get_table("acoustics.stc_contour")
    cont = [r["contour"] for r in sorted(tbl.rows, key=lambda r: r["frequency"])]
    tbl.lookup({}, 500, ["contour"])

    def defs(n):
        return [max(0.0, n + c - t) for c, t in zip(cont, tl)]

    n = int(math.floor(min(t - c for c, t in zip(cont, tl))))     # contour that touches nowhere above the data
    while True:
        d = defs(n + 1)
        if sum(d) <= 32.0 + 1e-9 and max(d) <= 8.0 + 1e-9:
            n += 1
        else:
            break
    d_next = defs(n + 1)
    rule = "sum of deficiencies (32 dB)" if sum(d_next) > 32.0 + 1e-9 else "8 dB maximum deficiency"
    d = defs(n)
    return {"stc": n, "sum_deficiencies": sum(d), "max_deficiency": max(d), "governing_rule": rule,
            "deficiencies": d}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="weighted_sound_reduction_index",
    title="Weighted sound reduction index Rw with C and Ctr from 16 third-octave values (ISO 717-1)",
    description="ISO 717-1 single-number rating of airborne sound insulation from sound reduction indices R in the "
                "16 one-third-octave bands 100 - 3150 Hz: the reference curve is shifted in 1-dB steps until the "
                "sum of unfavourable deviations is as large as possible but <= 32.0 dB, Rw = its value at 500 Hz; "
                "spectrum adaptation terms C (pink noise) and Ctr (urban traffic). Also works for R', DnT, Dn.",
    inputs=[Input("r", "dB", "16 values at 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, "
                             "2000, 2500, 3150 Hz", many=True, min_items=16, max_items=16, **TL_RANGE,
                  aliases=("tl", "sound_reduction_index"))],
    outputs=[Output("rw", "dB", "weighted sound reduction index Rw (a whole number of dB)"),
             Output("c", "dB", "spectrum adaptation term C (a whole number of dB)"),
             Output("ctr", "dB", "spectrum adaptation term Ctr (a whole number of dB)"),
             Output("sum_unfavourable", "dB", "sum of unfavourable deviations of the shifted curve")],
    formula=["deviation_i = max(0, (ref_i + s) - R_i); s = largest integer with sum <= 32.0 dB; Rw = 52 + s",
             "X_Aj = -10 lg sum 10^((L_ij - R_i)/10)", "C = X_A1 - Rw, Ctr = X_A2 - Rw (rounded to integers)"],
    assumptions=["values in the 16 standard one-third-octave bands, in order", "R given to 0.1 dB as measured"],
    citations=[cite(R.ISO717, "Table 3 (reference values), Table 4 (spectra No. 1 and 2) and the evaluation "
                              "procedure (1-dB shifts, 32.0 dB limit, rounding of C and Ctr)")],
    confidence="medium",
    tags=["rw", "weighted sound reduction index", "iso 717", "ctr", "spectrum adaptation term", "dntw", "r'w",
          "european wall rating"],
    golden=[
        Golden({"r": ["33 dB", "36 dB", "39 dB", "42 dB", "45 dB", "48 dB", "51 dB", "52 dB", "53 dB", "54 dB",
                      "55 dB", "56 dB", "56 dB", "56 dB", "56 dB", "56 dB"]},
               {"rw": 54, "c": -2, "ctr": -6, "sum_unfavourable": 32.0}, rel_tol=1e-9, kind="hand",
               source="hand: R = reference curve; shift +2 gives 16*2 = 32.0 dB (allowed), +3 gives 48 -> Rw = 54; "
                      "X_A1 = 52.072, C = round(52.072 - 54) = -2; X_A2 = 47.985, Ctr = round(-6.015) = -6"),
        Golden({"r": ["40 dB"] * 16}, {"rw": 40, "c": 0, "ctr": 0, "sum_unfavourable": 26.0}, rel_tol=1e-9,
               kind="hand",
               source="hand: shift -12: deviations 1+2+3 at 630-1000 Hz and 4 in the five bands 1250-3150 = 26 dB; "
                      "shift -11 gives 35 dB -> Rw = 40; flat R: X_A = 40 - 10 lg(sum 10^(L/10)) = 40.0 -> C = Ctr = 0"),
        Golden({"r": ["20 dB", "22 dB", "25 dB", "28 dB", "31 dB", "34 dB", "37 dB", "40 dB", "43 dB", "46 dB",
                      "49 dB", "52 dB", "55 dB", "56 dB", "52 dB", "50 dB"]},
               {"rw": 42, "c": -2, "ctr": -7}, rel_tol=1e-9, kind="hand",
               source="hand: shift -10 -> deviations 3+4+4+4+4+4+4+2 (100-500 Hz) = 29 dB; shift -9 -> "
                      "4+5*6+3+1 = 38 dB > 32 -> Rw = 52 - 10 = 42; X_A1 = 40.172 -> C = round(-1.828) = -2; "
                      "X_A2 = 34.930 -> Ctr = round(-7.070) = -7"),
    ],
)
def weighted_sound_reduction_index(r):
    tbl = get_table("acoustics.iso717_airborne")
    rows = sorted(tbl.rows, key=lambda x: x["frequency"])
    tbl.lookup({}, 500, ["reference", "spectrum_c", "spectrum_ctr"])
    ref = [x["reference"] for x in rows]

    def dev(s):
        return sum(max(0.0, rf + s - ri) for rf, ri in zip(ref, r))

    s = int(math.floor(min(ri - rf for rf, ri in zip(ref, r))))
    while dev(s + 1) <= 32.0 + 1e-9:
        s += 1
    rw = 52 + s
    xa1 = -10.0 * math.log10(sum(10.0 ** ((x["spectrum_c"] - ri) / 10.0) for x, ri in zip(rows, r)))
    xa2 = -10.0 * math.log10(sum(10.0 ** ((x["spectrum_ctr"] - ri) / 10.0) for x, ri in zip(rows, r)))
    return {"rw": float(rw), "c": float(math.floor(xa1 - rw + 0.5)), "ctr": float(math.floor(xa2 - rw + 0.5)),
            "sum_unfavourable": dev(s)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="enclosure_insertion_loss",
    title="Insertion loss of a sealed noise enclosure from wall TL and interior absorption",
    description="Diffuse-field estimate of the noise reduction of a sealed enclosure around a machine (compressor, "
                "3D printer, pump, generator): IL = 10 lg(1 + alpha / tau), tau = 10^(-TL/10), which tends to "
                "TL + 10 lg(alpha) when alpha >> tau. Shows why the inside must be lined with absorbent: an "
                "unlined box (alpha ~0.05) loses 13 dB of its wall TL.",
    inputs=[Input("tl", "dB", "transmission loss of the enclosure walls (use the composite TL including leaks)",
                  min=0, max=100),
            Input("interior_alpha", "1", "mean absorption coefficient of the enclosure interior", gt=0, max=1,
                  aliases=("alpha",))],
    outputs=[Output("il", "dB", "insertion loss of the enclosure"),
             Output("il_approx", "dB", "approximation TL + 10 lg(alpha)"),
             Output("lining_penalty", "dB", "TL - IL: loss of performance due to reverberant build-up inside")],
    formula=["tau = 10^(-TL/10)", "IL = 10 lg(1 + alpha / tau)", "IL ~ TL + 10 lg(alpha)  (alpha >> tau)"],
    assumptions=["sealed enclosure (leaks included in TL via acoustics.composite_transmission_loss)",
                 "diffuse field inside; source power unchanged by the enclosure", "no structure-borne "
                 "transmission through mounts (use vibration isolators)", "enclosure walls not near their "
                 "panel resonances (small enclosures are stiffness controlled at low frequency)"],
    citations=[C_VER_ENCL, R.C_TL_BIES],
    confidence="medium",
    accuracy="+/-5 dB; low-frequency performance of small enclosures is usually worse",
    tags=["enclosure", "noise enclosure", "acoustic box", "machine enclosure", "compressor box",
          "3d printer enclosure", "insertion loss", "lining"],
    golden=[
        Golden({"tl": "30 dB", "interior_alpha": 0.1}, {"il": 20.043214, "il_approx": 20.0}, rel_tol=1e-6,
               kind="hand", source="hand: tau = 1e-3; IL = 10 lg(1 + 0.1/0.001) = 10 lg 101 = 20.043214 dB"),
        Golden({"tl": "30 dB", "interior_alpha": 0.7}, {"il": 28.457180, "lining_penalty": 1.542820},
               rel_tol=1e-6, kind="hand", source="hand: 10 lg(1 + 700) = 28.457180 dB; 30 - 28.457180 = 1.542820"),
    ],
)
def enclosure_insertion_loss(tl, interior_alpha):
    tau = 10.0 ** (-tl / 10.0)
    il = 10.0 * math.log10(1.0 + interior_alpha / tau)
    return {"il": il, "il_approx": tl + 10.0 * math.log10(interior_alpha), "lining_penalty": tl - il}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="expansion_chamber_muffler",
    title="Expansion chamber muffler transmission loss: TL = 10 lg(1 + (m - 1/m)^2 sin^2(kL)/4)",
    description="Transmission loss of a simple expansion chamber (reactive muffler / silencer) in a pipe, from "
                "the pipe and chamber cross-sections (diameters or areas), chamber length and frequency; also the "
                "peak TL and the frequencies of the first peak and first pass band (TL = 0 at kL = n pi).",
    inputs=[Input("frequency", "Hz", "frequency", gt=0, max=20000, aliases=("f",)),
            Input("chamber_length", "m", "length of the expansion chamber", gt=0, max=20, aliases=("length", "l")),
            Input("pipe_diameter", "m", "inlet / outlet pipe diameter", optional=True, gt=0),
            Input("chamber_diameter", "m", "chamber diameter", optional=True, gt=0),
            Input("pipe_area", "m^2", "inlet / outlet pipe cross-section area", optional=True, gt=0),
            Input("chamber_area", "m^2", "chamber cross-section area", optional=True, gt=0),
            Input("air_temperature", "K", "gas temperature (exhaust can be hot)", default=293.15,
                  default_note=TEMP_NOTE, min="-40 degC", max="800 degC"),
            Input("sound_speed", "m/s", "speed of sound in the gas (overrides air_temperature)", optional=True,
                  gt=0, max=2000)],
    outputs=[Output("tl", "dB", "transmission loss at the frequency"),
             Output("tl_max", "dB", "maximum TL (at kL = pi/2, 3pi/2, ...)"),
             Output("area_ratio", "1", "expansion ratio m = S_chamber / S_pipe"),
             Output("f_first_peak", "Hz", "first TL peak c / (4 L)"),
             Output("f_first_passband", "Hz", "first zero-TL pass band c / (2 L)")],
    formula=["m = S2 / S1", "TL = 10 lg(1 + (1/4) (m - 1/m)^2 sin^2(k L)),  k = 2 pi f / c",
             "TL_max = 10 lg(1 + (1/4)(m - 1/m)^2)"],
    assumptions=["plane waves only: below the first cross-mode of the chamber (f < 1.84 c / (pi D_chamber))",
                 "no mean flow, no damping, anechoic termination (TL, not insertion loss)"],
    citations=[R.C_MUFFLER, cite(R.BIES4, "Ch. 9 (muffling devices: expansion chamber)")],
    confidence="high",
    constraints=[Constraint("give pipe/chamber diameters or areas",
                            lambda v: (v["pipe_diameter"] is not None and v["chamber_diameter"] is not None
                                       and v["pipe_area"] is None and v["chamber_area"] is None)
                            or (v["pipe_area"] is not None and v["chamber_area"] is not None
                                and v["pipe_diameter"] is None and v["chamber_diameter"] is None),
                            fix="pass pipe_diameter and chamber_diameter, or pipe_area and chamber_area")],
    tags=["muffler", "silencer", "expansion chamber", "exhaust", "reactive muffler", "intake noise", "duct noise",
          "transmission loss"],
    golden=[
        Golden({"frequency": "286.03063 Hz", "chamber_length": "0.3 m", "pipe_diameter": "50 mm",
                "chamber_diameter": "150 mm"},
               {"tl": 13.170827, "tl_max": 13.170827, "area_ratio": 9.0, "f_first_peak": 286.03063,
                "f_first_passband": 572.06126}, rel_tol=1e-6, kind="hand",
               source="hand: m = (150/50)^2 = 9; (9 - 1/9)^2/4 = 19.75309; TL_max = 10 lg 20.75309 = 13.170827 dB "
                      "at f = c/(4L) = 343.2368/1.2 = 286.03063 Hz"),
        Golden({"frequency": "200 Hz", "chamber_length": "0.3 m", "pipe_area": "1 m^2", "chamber_area": "9 m^2"},
               {"tl": 12.217370}, rel_tol=1e-6, kind="hand",
               source="hand: kL = 2 pi 200*0.3/343.2368 = 1.098359; sin^2 = 0.792884; 10 lg(1 + 19.75309*0.792884) "
                      "= 10 lg 16.661900 = 12.217370 dB"),
        Golden({"frequency": "572.06126 Hz", "chamber_length": "0.3 m", "pipe_diameter": "50 mm",
                "chamber_diameter": "150 mm"}, {"tl": 0.0}, abs_tol=1e-9, kind="hand",
               source="hand: kL = pi -> sin = 0 -> TL = 0 dB (pass band)"),
    ],
)
def expansion_chamber_muffler(frequency, chamber_length, pipe_diameter, chamber_diameter, pipe_area, chamber_area,
                              air_temperature, sound_speed):
    if pipe_area is not None:
        m = chamber_area / pipe_area
        dc = 2.0 * math.sqrt(chamber_area / math.pi)
    else:
        m = (chamber_diameter / pipe_diameter) ** 2
        dc = chamber_diameter
    c = sound_speed if sound_speed is not None else N.c_air(air_temperature)
    k = 2.0 * math.pi * frequency / c
    a = 0.25 * (m - 1.0 / m) ** 2
    w = []
    if m <= 1:
        w.append("the chamber is not larger than the pipe (m <= 1): this is a contraction, TL formula is symmetric")
    f_cut = 1.84 * c / (math.pi * dc)
    if frequency > f_cut:
        w.append(f"f > {f_cut:.0f} Hz: first cross-mode of the chamber; the plane-wave result is not valid")
    tl = 10.0 * math.log10(1.0 + a * math.sin(k * chamber_length) ** 2)
    return {"tl": tl, "tl_max": 10.0 * math.log10(1.0 + a), "area_ratio": m,
            "f_first_peak": c / (4.0 * chamber_length), "f_first_passband": c / (2.0 * chamber_length),
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="normal_incidence_transmission",
    title="Sound reflection and transmission at a boundary between two media (normal incidence)",
    description="Pressure reflection coefficient, intensity transmission coefficient and transmission loss for a "
                "plane wave hitting the plane boundary between two fluids (or a fluid and a thick solid) at normal "
                "incidence, from their characteristic impedances Z = rho c (e.g. air 413 rayl, water 1.48e6 rayl).",
    inputs=[Input("z1", "Pa*s/m", "characteristic impedance of the incident medium", gt=0, max=1e9),
            Input("z2", "Pa*s/m", "characteristic impedance of the second medium", gt=0, max=1e9)],
    outputs=[Output("reflection", "1", "pressure reflection coefficient R = (Z2 - Z1)/(Z2 + Z1)"),
             Output("transmission_intensity", "1", "intensity transmission coefficient 4 Z1 Z2 / (Z1 + Z2)^2"),
             Output("tl", "dB", "transmission loss -10 lg(T_I)"),
             Output("pressure_transmission", "1", "pressure transmission coefficient 2 Z2 / (Z1 + Z2)")],
    formula=["R = (Z2 - Z1)/(Z2 + Z1)", "T_I = 4 Z1 Z2 / (Z1 + Z2)^2 = 1 - R^2", "T_p = 2 Z2 / (Z1 + Z2)"],
    assumptions=["plane wave, normal incidence, infinite plane boundary", "lossless media"],
    citations=[cite(R.KINSLER4, "Ch. 6 (transmission from one fluid to another, normal incidence)")],
    confidence="high",
    tags=["impedance mismatch", "reflection coefficient", "transmission coefficient", "air water", "underwater",
          "ultrasound coupling", "acoustic impedance"],
    golden=[
        Golden({"z1": "413.3 Pa*s/m", "z2": "1.48e6 Pa*s/m"},
               {"reflection": 0.99944164, "transmission_intensity": 1.1164034e-3, "tl": 29.521788}, rel_tol=1e-6,
               kind="hand",
               source="hand: 4*413.3*1.48e6/(1480413.3)^2 = 2.446737e9/2.191623e12 = 1.1164034e-3 (air to water: "
                      "about 0.1 %, 29.5 dB, Kinsler Ch. 6); R = 1479586.7/1480413.3 = 0.99944164"),
        Golden({"z1": "1.5e6 Pa*s/m", "z2": "3e6 Pa*s/m"},
               {"reflection": 0.33333333, "transmission_intensity": 0.88888889, "pressure_transmission": 1.3333333},
               rel_tol=1e-6, kind="hand", source="hand: R = 1.5/4.5 = 1/3; T_I = 4*4.5e12/2.025e13 = 0.888889; "
                                                 "T_p = 6/4.5 = 1.333333"),
    ],
)
def normal_incidence_transmission(z1, z2):
    t = 4.0 * z1 * z2 / (z1 + z2) ** 2
    return {"reflection": (z2 - z1) / (z2 + z1), "transmission_intensity": t, "tl": -10.0 * math.log10(t),
            "pressure_transmission": 2.0 * z2 / (z1 + z2)}
