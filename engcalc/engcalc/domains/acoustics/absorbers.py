"""Absorbers and resonators: Helmholtz resonator, perforated-panel absorber, panel (membrane) absorber, porous
absorber by the Delany-Bazley model, pipe / tube resonances, acoustic wavelength."""
from __future__ import annotations

import cmath
import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from . import _num as N
from . import _refs as R

TEMP_NOTE = "20 degC: normal room condition"
C_COX_RES = cite(R.COX2, "Ch. 7 (resonant absorbers: Helmholtz, perforated and membrane absorbers; end "
                         "corrections)")
C_EVEREST_RES = cite(R.EVEREST6, "chapter on resonant absorbers (diaphragmatic / panel absorber f0 = 170 / "
                                 "sqrt(m d) with m in lb/ft^2 and d in inches; perforated panel f0 with effective "
                                 "neck t + 0.8 d)")


def _c(air_temperature, sound_speed=None):
    return sound_speed if sound_speed is not None else N.c_air(air_temperature)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="helmholtz_resonator",
    title="Helmholtz resonator frequency (bottle / port / bass trap): f0 = (c/2pi) sqrt(S / (L' V))",
    description="Resonance frequency of a Helmholtz resonator (cavity of volume V with a circular neck of radius a "
                "and length L), with end corrections: inner end opening into the cavity 0.85a, outer end 0.85a if "
                "flanged (flush with a wall/baffle) or 0.6a if unflanged (free pipe). Give the neck length to get "
                "f0, or a target frequency to get the neck (port) length - e.g. loudspeaker bass-reflex port "
                "tuning.",
    inputs=[Input("cavity_volume", "m^3", "cavity volume (e.g. '1 L')", gt=0, aliases=("volume", "v")),
            Input("neck_radius", "m", "neck (port) radius a", gt=0, aliases=("radius", "a")),
            Input("neck_length", "m", "physical neck length L (0 for a hole in a thin wall)", optional=True, min=0,
                  aliases=("length", "l", "port_length")),
            Input("target_frequency", "Hz", "wanted resonance frequency (solve for the neck length)", optional=True,
                  gt=0, max=20000, aliases=("f0", "tuning_frequency")),
            Input("outer_end", description="condition of the outer end of the neck",
                  choices={"flanged": "neck ends flush with a large wall or baffle: end correction 0.85a",
                           "unflanged": "neck sticks out as a free pipe: end correction 0.6a"}),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="60 degC"),
            Input("sound_speed", "m/s", "speed of sound (overrides air_temperature)", optional=True, gt=0,
                  max=2000)],
    outputs=[Output("f0", "Hz", "resonance frequency"),
             Output("neck_length", "m", "physical neck (port) length L"),
             Output("effective_length", "m", "effective neck length L' = L + end corrections"),
             Output("neck_area", "m^2", "neck cross-section area S = pi a^2")],
    formula=["S = pi a^2", "L' = L + 0.85 a (inner) + 0.85 a (flanged) or 0.6 a (unflanged)",
             "f0 = (c / (2 pi)) sqrt(S / (L' V))", "solve: L' = S c^2 / (4 pi^2 f0^2 V),  L = L' - end corrections"],
    assumptions=["all dimensions much smaller than the wavelength (lumped element)", "rigid cavity walls, no "
                 "damping, circular neck"],
    constraints=[Constraint.exactly(1, ["neck_length", "target_frequency"])],
    citations=[R.C_MUFFLER, C_COX_RES],
    confidence="high",
    accuracy="+/-5-10 % (end corrections depend on geometry)",
    tags=["helmholtz resonator", "bottle resonance", "bass reflex port", "port tuning", "bass trap",
          "resonator frequency", "speaker box", "port length", "vent length", "subwoofer port"],
    golden=[
        Golden({"cavity_volume": "1 L", "neck_radius": "1 cm", "neck_length": "5 cm", "outer_end": "flanged"},
               {"f0": 118.29093, "effective_length": 0.067}, rel_tol=1e-6, kind="hand",
               source="hand: S = pi*1e-4 = 3.14159e-4 m^2; L' = 0.05 + 1.7*0.01 = 0.067 m; S/(L' V) = "
                      "3.14159e-4/(0.067*1e-3) = 4.68894; c/(2 pi) = 54.62783; f0 = 54.62783*2.165396 = 118.29093 Hz"),
        Golden({"cavity_volume": "1 L", "neck_radius": "1 cm", "neck_length": "5 cm", "outer_end": "unflanged"},
               {"f0": 120.56160, "effective_length": 0.0645}, rel_tol=1e-6, kind="hand",
               source="hand: L' = 0.05 + 1.45*0.01 = 0.0645 m; f0 = 54.62783*sqrt(3.14159e-4/6.45e-5) = 120.56160 Hz"),
        Golden({"cavity_volume": "2 L", "neck_radius": "12.5 mm", "neck_length": "20 mm", "outer_end": "flanged"},
               {"f0": 133.25144}, rel_tol=1e-6, kind="hand",
               source="hand: S = 4.908739e-4; L' = 0.02 + 0.02125 = 0.04125; f0 = 54.62783*sqrt(4.908739e-4/"
                      "(0.04125*2e-3)) = 133.25144 Hz"),
        Golden({"cavity_volume": "1 L", "neck_radius": "1 cm", "target_frequency": "100 Hz", "outer_end": "flanged"},
               {"neck_length": 0.076751391, "effective_length": 0.093751391, "f0": 100.0}, rel_tol=1e-6,
               kind="hand",
               source="hand: L' = S c^2/(4 pi^2 f^2 V) = 3.14159e-4*117811.47/(39.4784*1e4*1e-3) = 0.093751391 m; "
                      "L = 0.093751391 - 1.7*0.01 = 0.076751391 m"),
        Golden({"cavity_volume": "50 L", "neck_radius": "25 mm", "target_frequency": "40 Hz",
                "outer_end": "unflanged"}, {"neck_length": 0.036993274}, rel_tol=1e-6, kind="hand",
               source="hand (bass-reflex port): S = 1.963495e-3; L' = 1.963495e-3*117811.47/(39.4784*1600*0.05) = "
                      "0.073243274 m; L = 0.073243274 - 1.45*0.025 = 0.036993274 m"),
        Golden({"cavity_volume": "1 L", "neck_radius": "1 cm", "target_frequency": "300 Hz", "outer_end": "flanged"},
               raises="RangeError", kind="hand",
               source="hand: L' = 0.0104168 m < end corrections 0.017 m -> no positive neck length -> refused"),
    ],
)
def helmholtz_resonator(cavity_volume, neck_radius, neck_length, target_frequency, outer_end, air_temperature,
                        sound_speed):
    a = neck_radius
    ends = 0.85 * a + (0.85 * a if outer_end == "flanged" else 0.6 * a)
    s = math.pi * a * a
    c = _c(air_temperature, sound_speed)
    if neck_length is None:
        le = s * c * c / (4.0 * math.pi ** 2 * target_frequency ** 2 * cavity_volume)
        neck_length = le - ends
        if neck_length < 0:
            raise RangeError(f"the end corrections alone ({ends:.4g} m) exceed the effective length {le:.4g} m "
                             f"needed for {target_frequency:g} Hz", fix="use a larger neck radius or a smaller "
                                                                        "cavity to reach this frequency")
    else:
        le = neck_length + ends
    f0 = c / (2.0 * math.pi) * math.sqrt(s / (le * cavity_volume))
    w = []
    lam = c / f0
    if max(le, cavity_volume ** (1.0 / 3.0)) > lam / 8.0:
        w.append("resonator dimensions exceed ~1/8 wavelength: the lumped-element result is approximate")
    return {"f0": f0, "neck_length": neck_length, "effective_length": le, "neck_area": s, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="perforated_panel_absorber",
    title="Perforated panel absorber resonance (pegboard / slotted panel over an air gap)",
    description="Resonance frequency of a perforated panel spaced from a rigid wall, f0 = (c / 2pi) sqrt(P / (D "
                "t')), with open-area fraction P (from hole diameter and square-grid spacing, or given in %), "
                "cavity depth D and effective neck length t' = t + 0.8 d (hole end correction). Put porous "
                "material in the cavity to broaden the absorption peak.",
    inputs=[Input("hole_diameter", "m", "hole diameter d", gt=0, max=0.1),
            Input("panel_thickness", "m", "panel thickness t", gt=0, max=0.1, aliases=("thickness",)),
            Input("cavity_depth", "m", "air gap between panel and wall D", gt=0, max=1, aliases=("depth", "gap")),
            Input("hole_spacing", "m", "centre-to-centre spacing of holes on a square grid", optional=True, gt=0),
            Input("open_area", "%", "open-area ratio (perforation percentage)", optional=True, gt=0, max=50),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="60 degC")],
    outputs=[Output("f0", "Hz", "resonance frequency"),
             Output("open_area", "%", "open-area ratio used"),
             Output("effective_thickness", "m", "effective neck length t' = t + 0.8 d")],
    formula=["P = pi d^2 / (4 s^2)  (square grid)", "t' = t + 0.8 d", "f0 = (c / (2 pi)) sqrt(P / (D t'))"],
    assumptions=["holes much smaller than the wavelength and spacing much smaller than the wavelength",
                 "rigid backing wall, normal incidence", "open area below ~20 % (above that the panel is nearly "
                 "transparent)"],
    citations=[C_COX_RES, C_EVEREST_RES],
    confidence="medium",
    accuracy="+/-10-15 % (end-correction model)",
    constraints=[Constraint.exactly(1, ["hole_spacing", "open_area"]),
                 Constraint("hole_spacing > hole_diameter", lambda v: v["hole_spacing"] is None
                            or v["hole_spacing"] > v["hole_diameter"], fix="holes cannot overlap")],
    tags=["perforated panel", "pegboard absorber", "slotted panel", "resonant absorber", "bass trap",
          "helmholtz absorber", "acoustic panel design"],
    golden=[
        Golden({"hole_diameter": "5 mm", "panel_thickness": "6 mm", "cavity_depth": "50 mm",
                "hole_spacing": "25 mm"}, {"f0": 433.01591, "open_area": 3.1415927, "effective_thickness": 0.01},
               rel_tol=1e-6, kind="hand",
               source="hand: P = pi*25/(4*625) = 0.0314159 (3.14 %); t' = 6 + 0.8*5 = 10 mm; f0 = 54.62783*"
                      "sqrt(0.0314159/(0.05*0.01)) = 54.62783*7.926655 = 433.01591 Hz"),
        Golden({"hole_diameter": "8 mm", "panel_thickness": "12 mm", "cavity_depth": "100 mm", "open_area": "10 %"},
               {"f0": 402.72168}, rel_tol=1e-6, kind="hand",
               source="hand: t' = 12 + 6.4 = 18.4 mm; f0 = 54.62783*sqrt(0.1/(0.1*0.0184)) = 54.62783*7.372098 = "
                      "402.72168 Hz"),
    ],
)
def perforated_panel_absorber(hole_diameter, panel_thickness, cavity_depth, hole_spacing, open_area,
                              air_temperature):
    p = open_area / 100.0 if open_area is not None else math.pi * hole_diameter ** 2 / (4.0 * hole_spacing ** 2)
    te = panel_thickness + 0.8 * hole_diameter
    c = N.c_air(air_temperature)
    w = ["open area > 20 %: the panel is acoustically almost transparent"] if p > 0.2 else []
    return {"f0": c / (2.0 * math.pi) * math.sqrt(p / (cavity_depth * te)), "open_area": 100.0 * p,
            "effective_thickness": te, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="panel_membrane_absorber",
    title="Panel (membrane) bass-trap absorber resonance f0 = (1/2pi) sqrt(rho c^2/(m d))",
    description="Resonance frequency of a limp panel (plywood, MDF, hardboard, membrane) of surface density m "
                "mounted over a sealed air gap d, the classic low-frequency bass trap: f0 = (1/2pi) sqrt(rho c^2 / "
                "(m d)), i.e. about 60/sqrt(m d) in SI or 170/sqrt(m d) with m in lb/ft^2 and d in inches. Give "
                "any two of surface_density, cavity_depth, f0 to get the third. With porous fill the cavity tends "
                "to isothermal and f0 drops by up to sqrt(1.4).",
    inputs=[Input("surface_density", "kg/m^2", "panel mass per unit area", optional=True, gt=0, max=200,
                  aliases=("m",)),
            Input("cavity_depth", "m", "depth of the sealed air gap behind the panel", optional=True, gt=0, max=1,
                  aliases=("depth", "gap", "d")),
            Input("f0", "Hz", "wanted resonance frequency", optional=True, gt=0, max=2000,
                  aliases=("target_frequency",)),
            Input("cavity", description="cavity condition", default="empty",
                  default_note="empty cavity: the classic textbook formula",
                  choices={"empty": "empty sealed air cavity (adiabatic air spring)",
                           "absorbent_filled": "cavity filled with porous absorbent (isothermal limit)"}),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="60 degC")],
    outputs=[Output("f0", "Hz", "resonance frequency"),
             Output("surface_density", "kg/m^2", "panel surface density"),
             Output("cavity_depth", "m", "air gap depth")],
    formula=["f0 = (1 / (2 pi)) sqrt(K / (m d)),  K = rho c^2 (empty) or rho c^2 / gamma (filled)",
             "m = K / ((2 pi f0)^2 d),  d = K / ((2 pi f0)^2 m)"],
    constraints=[Constraint.exactly(2, ["surface_density", "cavity_depth", "f0"])],
    assumptions=["panel bending stiffness neglected (limp mass on an air spring)", "cavity depth << wavelength",
                 "edges sealed so the air is trapped"],
    citations=[C_EVEREST_RES, C_COX_RES],
    confidence="high",
    accuracy="+/-10-20 % (panel stiffness and mounting raise f0)",
    tags=["panel absorber", "membrane absorber", "bass trap", "diaphragmatic absorber", "plywood absorber",
          "low frequency absorber", "studio bass"],
    golden=[
        Golden({"surface_density": "1 lb/ft^2", "cavity_depth": "4 in"}, {"f0": 85.109432}, rel_tol=1e-6,
               kind="hand",
               source="hand: m = 0.45359237/0.09290304 = 4.8824276 kg/m^2, d = 0.1016 m, m d = 0.49605465; "
                      "rho c^2 = 1.4*101325 = 141855; f0 = sqrt(141855/0.49605465)/(2 pi) = 534.75834/6.283185 = "
                      "85.109432 Hz (cf. Everest & Pohlmann 6e rule 170/sqrt(m d) with lb/ft^2 and in: 170/sqrt(4) "
                      "= 85 Hz, 0.13 % lower)"),
        Golden({"surface_density": "10 kg/m^2", "cavity_depth": "100 mm"}, {"f0": 59.943549}, rel_tol=1e-6,
               kind="hand",
               source="hand: rho c^2 = 1.2040848*343.2368^2 = 1.4*101325 = 141855; sqrt(141855/(10*0.1))/(2 pi) = "
                      "376.6364/6.283185 = 59.943549 Hz (cf. 60/sqrt(m d) = 60 Hz)"),
        Golden({"f0": "60 Hz", "cavity_depth": "100 mm"}, {"surface_density": 9.9811920}, rel_tol=1e-6,
               kind="hand", source="hand: m = 141855/((2 pi 60)^2 * 0.1) = 141855/14212.230 = 9.9811920 kg/m^2"),
        Golden({"f0": "60 Hz", "surface_density": "10 kg/m^2"}, {"cavity_depth": 0.099811920}, rel_tol=1e-6,
               kind="hand", source="hand: d = 141855/((2 pi 60)^2 * 10) = 0.099811920 m"),
        Golden({"surface_density": "10 kg/m^2", "cavity_depth": "100 mm", "cavity": "absorbent_filled"},
               {"f0": 50.661546}, rel_tol=1e-6, kind="hand", source="hand: 59.943549/sqrt(1.4) = 50.661546 Hz"),
    ],
)
def panel_membrane_absorber(surface_density, cavity_depth, f0, cavity, air_temperature):
    c = N.c_air(air_temperature)
    k = N.rho_air(air_temperature) * c * c
    if cavity == "absorbent_filled":
        k /= N.GAMMA_AIR
    if f0 is None:
        f0 = math.sqrt(k / (surface_density * cavity_depth)) / (2.0 * math.pi)
    elif surface_density is None:
        surface_density = k / ((2.0 * math.pi * f0) ** 2 * cavity_depth)
    else:
        cavity_depth = k / ((2.0 * math.pi * f0) ** 2 * surface_density)
    w = []
    if cavity_depth > c / f0 / 8.0:
        w.append("cavity depth exceeds ~1/8 wavelength at f0: the air-spring model is approximate")
    return {"f0": f0, "surface_density": surface_density, "cavity_depth": cavity_depth, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="porous_absorber_delany_bazley",
    title="Porous absorber (mineral wool / foam) absorption coefficient: Delany-Bazley model",
    description="Normal-incidence absorption coefficient of a layer of fibrous / porous absorber (mineral wool, "
                "glass fibre, open-cell foam) of given airflow resistivity and thickness, on a rigid wall or with "
                "an air gap behind it, by the Delany-Bazley empirical model. Flow resistivity in Pa*s/m^2 "
                "(= rayl/m; typical 5000-50000 for building mineral wool).",
    inputs=[Input("flow_resistivity", "Pa*s/m^2", "airflow resistivity sigma of the material (rayl/m)", gt=0,
                  max=1e6, aliases=("sigma", "resistivity")),
            Input("thickness", "m", "absorber layer thickness", gt=0, max=1, aliases=("d",)),
            Input("frequency", "Hz", "frequency", min=20, max=20000, aliases=("f",)),
            Input("air_gap", "m", "air gap between the absorber and the rigid wall", default=0.0,
                  default_note="0: absorber mounted directly on the wall", min=0, max=2),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-20 degC", max="50 degC")],
    outputs=[Output("alpha", "1", "normal-incidence absorption coefficient"),
             Output("x_parameter", "1", "Delany-Bazley parameter X = rho0 f / sigma"),
             Output("impedance_real", "1", "real part of the surface impedance / rho0 c0"),
             Output("impedance_imag", "1", "imaginary part of the surface impedance / rho0 c0 (e^{j w t})")],
    formula=["X = rho0 f / sigma", "Zc = rho0 c0 (1 + 0.0571 X^-0.754 - j 0.087 X^-0.732)",
             "k = (omega / c0)(1 + 0.0978 X^-0.700 - j 0.189 X^-0.595)",
             "Z_back = infinity (rigid) or -j rho0 c0 cot(k0 D) (air gap D)",
             "Zs = Zc (Z_back + j Zc tan(k d)) / (Zc + j Z_back tan(k d))",
             "R = (Zs - rho0 c0)/(Zs + rho0 c0),  alpha = 1 - |R|^2"],
    assumptions=["homogeneous isotropic porous layer, rigid frame", "normal incidence (random-incidence values "
                 "are usually somewhat higher at low frequency)", "Delany-Bazley fitted for 0.01 <= X <= 1"],
    citations=[cite(R.DELANY1970, "empirical power laws for Zc and k (coefficients 0.0571/0.754, 0.087/0.732, "
                                  "0.0978/0.700, 0.189/0.595), validity 0.01 < X < 1"),
               cite(R.COX2, "Ch. 5 (porous absorption: Delany-Bazley model, impedance translation through layers)")],
    confidence="medium",
    accuracy="+/-10-20 % in alpha within the fitted range; less reliable for foams and low X",
    tags=["porous absorber", "mineral wool", "rockwool", "fiberglass", "acoustic foam", "delany bazley",
          "flow resistivity", "absorption coefficient", "acoustic panel thickness", "air gap"],
    golden=[
        Golden({"flow_resistivity": "10000 Pa*s/m^2", "thickness": "50 mm", "frequency": "500 Hz"},
               {"alpha": 0.49637882, "x_parameter": 0.060204239, "impedance_real": 0.61007684,
                "impedance_imag": -1.5244253}, rel_tol=1e-5, kind="hand",
               source="hand (complex arithmetic): X = 1.2040848*500/10000 = 0.0602042; Zc/rho c = 1.475113 - "
                      "0.680506 j; k = 15.55249 - 9.20746 j 1/m; Zs/rho c = -j (Zc/rho c) cot(k*0.05) = 0.610077 - "
                      "1.524425 j; alpha = 1 - |(Zs-1)/(Zs+1)|^2 = 0.496379"),
        Golden({"flow_resistivity": "10000 Pa*s/m^2", "thickness": "50 mm", "frequency": "2 kHz"},
               {"alpha": 0.98628203}, rel_tol=1e-5, kind="hand",
               source="hand: X = 0.240817; Zc/rho c = 1.167049 - 0.246675 j; k = 46.31143 - 16.14262 j; Zs/rho c = "
                      "1.136917 + 0.210965 j; alpha = 0.986282"),
        Golden({"flow_resistivity": "10000 Pa*s/m^2", "thickness": "25 mm", "frequency": "250 Hz",
                "air_gap": "50 mm"}, {"alpha": 0.21664896}, rel_tol=1e-5, kind="hand",
               source="hand: X = 0.0301021; Zc/rho c = 1.801261 - 1.130280 j; k = 9.774550 - 6.953807 j; air gap "
                      "Z_back = -j cot(k0*0.05); translated Zs/rho c = 0.456543 - 2.511506 j; alpha = 0.216649 "
                      "(without the gap: 0.047163)"),
        Golden({"flow_resistivity": "1000000 Pa*s/m^2", "thickness": "50 mm", "frequency": "100 Hz"},
               raises="RangeError", kind="hand", source="X = 1.2e-4 < 0.01 -> outside Delany-Bazley range"),
    ],
)
def porous_absorber_delany_bazley(flow_resistivity, thickness, frequency, air_gap, air_temperature):
    rho0 = N.rho_air(air_temperature)
    c0 = N.c_air(air_temperature)
    x = rho0 * frequency / flow_resistivity
    if not 0.01 <= x <= 1.0:
        raise RangeError(f"Delany-Bazley parameter X = rho0 f / sigma = {x:.3g} is outside the fitted range 0.01 - 1",
                         fix="for X < 0.01 the material is too resistive / frequency too low; for X > 1 too open / "
                             "frequency too high: use a different model or measured data")
    z0 = rho0 * c0
    zc = z0 * complex(1.0 + 0.0571 * x ** -0.754, -0.087 * x ** -0.732)
    k = (2.0 * math.pi * frequency / c0) * complex(1.0 + 0.0978 * x ** -0.700, -0.189 * x ** -0.595)
    t = cmath.tan(k * thickness)
    if air_gap == 0:
        zs = zc / (1j * t)
    else:
        k0 = 2.0 * math.pi * frequency / c0
        zb = -1j * z0 / math.tan(k0 * air_gap)
        zs = zc * (zb + 1j * zc * t) / (zc + 1j * zb * t)
    r = (zs - z0) / (zs + z0)
    return {"alpha": 1.0 - abs(r) ** 2, "x_parameter": x, "impedance_real": (zs / z0).real,
            "impedance_imag": (zs / z0).imag}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="pipe_resonances",
    title="Pipe / tube resonance frequencies (open-open, closed-open, closed-closed), end corrections",
    description="Natural frequencies of the air column in a pipe or duct of length L and radius a: open at both "
                "ends f_n = n c / (2 L'), closed at one end f_n = (2n - 1) c / (4 L'), closed at both ends f_n = "
                "n c / (2 L), with end corrections 0.6a (unflanged open end) or 0.85a (flanged open end).",
    inputs=[Input("length", "m", "physical pipe length L", gt=0, max=1000, aliases=("l",)),
            Input("radius", "m", "pipe inner radius a (for end corrections)", min=0, aliases=("a",)),
            Input("ends", description="end conditions",
                  choices={"open_open_unflanged": "both ends open, free pipe ends (L' = L + 1.2 a)",
                           "open_open_flanged": "both ends open, flush with large baffles (L' = L + 1.7 a)",
                           "closed_open_unflanged": "one end closed, other open free (L' = L + 0.6 a)",
                           "closed_open_flanged": "one end closed, other open in a baffle (L' = L + 0.85 a)",
                           "closed_closed": "both ends closed (no end correction)"}),
            Input("n_modes", "1", "number of modes to list", default=5, default_note="first five resonances",
                  integer=True, min=1, max=100),
            Input("air_temperature", "K", "gas temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-40 degC", max="800 degC"),
            Input("sound_speed", "m/s", "speed of sound (overrides air_temperature)", optional=True, gt=0,
                  max=2000)],
    outputs=[Output("frequencies", "Hz", "resonance frequencies", many=True),
             Output("fundamental", "Hz", "lowest resonance"),
             Output("effective_length", "m", "acoustic length L' including end corrections")],
    formula=["open-open: f_n = n c / (2 L'), L' = L + 2 delta", "closed-open: f_n = (2n - 1) c / (4 L'), "
             "L' = L + delta", "closed-closed: f_n = n c / (2 L)", "delta = 0.6 a (unflanged), 0.85 a (flanged)"],
    assumptions=["plane waves (radius << wavelength)", "rigid walls, no flow"],
    citations=[R.C_MUFFLER],
    confidence="high",
    constraints=[Constraint("radius < length", lambda v: v["radius"] < v["length"], fix="check the dimensions")],
    tags=["pipe resonance", "organ pipe", "tube resonance", "quarter wave resonator", "standing wave", "duct",
          "exhaust resonance", "closed pipe", "open pipe"],
    golden=[
        Golden({"length": "0.5 m", "radius": "20 mm", "ends": "open_open_unflanged", "n_modes": 3},
               {"frequencies": [327.51599, 655.03198, 982.54797], "effective_length": 0.524}, rel_tol=1e-6,
               kind="hand", source="hand: L' = 0.5 + 1.2*0.02 = 0.524 m; f1 = 343.2368/(2*0.524) = 327.51599 Hz"),
        Golden({"length": "0.5 m", "radius": "20 mm", "ends": "closed_open_unflanged", "n_modes": 3},
               {"frequencies": [167.59607, 502.78822, 837.98037]}, rel_tol=1e-6, kind="hand",
               source="hand: L' = 0.512 m; f1 = 343.2368/2.048 = 167.59607 Hz; odd harmonics 3x, 5x"),
        Golden({"length": "0.5 m", "radius": "20 mm", "ends": "closed_closed", "n_modes": 2},
               {"frequencies": [343.23676, 686.47352], "fundamental": 343.23676}, rel_tol=1e-6, kind="hand",
               source="hand: f_n = n*343.2368/(2*0.5) = 343.23676, 686.47352 Hz"),
    ],
)
def pipe_resonances(length, radius, ends, n_modes, air_temperature, sound_speed):
    c = _c(air_temperature, sound_speed)
    delta = 0.6 * radius if ends.endswith("unflanged") else 0.85 * radius
    if ends.startswith("open_open"):
        le = length + 2.0 * delta
        fs = [n * c / (2.0 * le) for n in range(1, n_modes + 1)]
    elif ends.startswith("closed_open"):
        le = length + delta
        fs = [(2 * n - 1) * c / (4.0 * le) for n in range(1, n_modes + 1)]
    else:
        le = length
        fs = [n * c / (2.0 * le) for n in range(1, n_modes + 1)]
    f_cut = 1.84 * c / (2.0 * math.pi * radius) if radius > 0 else float("inf")
    w = [f"modes above {f_cut:.0f} Hz are beyond the first cross-mode of the pipe (plane-wave theory invalid)"] \
        if fs[-1] > f_cut else []
    return {"frequencies": fs, "fundamental": fs[0], "effective_length": le, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="acoustic_wavelength",
    title="Acoustic wavelength, quarter / half wavelength and wavenumber in air (or any medium)",
    description="Wavelength lambda = c / f, quarter and half wavelength and wavenumber k = 2 pi f / c for sound of "
                "a given frequency, with c from the air temperature (ideal gas) or given directly. A porous "
                "absorber works well once its thickness (plus air gap) reaches about a quarter wavelength.",
    inputs=[Input("frequency", "Hz", "frequency", gt=0, max=1e9, aliases=("f",)),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-100 degC", max="1000 degC"),
            Input("sound_speed", "m/s", "speed of sound in the medium (overrides air_temperature; water ~1482 m/s)",
                  optional=True, gt=0, max=20000)],
    outputs=[Output("wavelength", "m", "wavelength c / f"),
             Output("quarter_wavelength", "m", "lambda / 4"),
             Output("half_wavelength", "m", "lambda / 2"),
             Output("wavenumber", "rad/m", "wavenumber k = 2 pi f / c"),
             Output("sound_speed", "m/s", "speed of sound used")],
    formula=["c = sqrt(gamma R T / M) (dry air) unless given", "lambda = c / f", "k = 2 pi / lambda"],
    assumptions=["dry air as an ideal gas (gamma = 1.4, M = 28.9644 g/mol); humidity raises c by < 0.5 %"],
    citations=[R.C_SOUND_SPEED, R.C_AIR_M],
    confidence="high",
    tags=["wavelength", "quarter wavelength", "wavenumber", "speed of sound", "absorber thickness",
          "frequency to wavelength"],
    golden=[
        Golden({"frequency": "1 kHz"}, {"wavelength": 0.34323676, "quarter_wavelength": 0.085809190,
                                        "wavenumber": 18.305689, "sound_speed": 343.23676},
               rel_tol=1e-6, kind="hand",
               source="hand: c = sqrt(1.4*8.314463*293.15/0.0289644) = 343.23676 m/s; lambda = 0.34323676 m; "
                      "k = 2 pi 1000/343.23676 = 18.305689 rad/m"),
        Golden({"frequency": "100 Hz", "sound_speed": "340 m/s"}, {"wavelength": 3.4, "half_wavelength": 1.7},
               rel_tol=1e-12, kind="hand", source="hand: 340/100 = 3.4 m"),
    ],
)
def acoustic_wavelength(frequency, air_temperature, sound_speed):
    c = _c(air_temperature, sound_speed)
    lam = c / frequency
    return {"wavelength": lam, "quarter_wavelength": lam / 4.0, "half_wavelength": lam / 2.0,
            "wavenumber": 2.0 * math.pi / lam, "sound_speed": c}
