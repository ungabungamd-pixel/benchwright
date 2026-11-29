"""Multi-degree-of-freedom and approximate methods: 2-DOF spring-mass chains, torsional rotor systems, Dunkerley
and Rayleigh estimates (shaft critical speeds), beams carrying a point mass (Rayleigh effective mass)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants

from . import _refs as R

_TWO_PI = 2.0 * math.pi


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="two_dof_natural_frequencies",
    title="Two-DOF spring-mass chain: both natural frequencies and mode shapes",
    description="Natural frequencies and mode-shape ratios of two masses in a line: ground -k1- m1 -k2- m2 -k3- "
                "ground (k3 = 0 for a free end). Typical uses: a machine on a sub-frame, a two-storey model, a "
                "sensor on a bracket on a panel.",
    inputs=[Input("m1", "kg", "mass 1 (attached to ground through k1)", gt=0),
            Input("m2", "kg", "mass 2", gt=0),
            Input("k1", "N/m", "stiffness between ground and m1", min=0),
            Input("k2", "N/m", "coupling stiffness between m1 and m2", gt=0),
            Input("k3", "N/m", "stiffness between m2 and ground", default=0.0, min=0,
                  default_note="0 = m2 free (chain grounded only through k1)")],
    outputs=[Output("omega_1", "rad/s", "first (lower) natural angular frequency"),
             Output("omega_2", "rad/s", "second natural angular frequency"),
             Output("f_1", "Hz", "first natural frequency"), Output("f_2", "Hz", "second natural frequency"),
             Output("mode_1_ratio", "1", "mode 1 amplitude ratio X2/X1 (positive = in phase)"),
             Output("mode_2_ratio", "1", "mode 2 amplitude ratio X2/X1 (negative = out of phase)")],
    formula=["m1 m2 w^4 - (m1 (k2 + k3) + m2 (k1 + k2)) w^2 + (k1 + k2)(k2 + k3) - k2^2 = 0",
             "X2/X1 = (k1 + k2 - m1 w^2) / k2"],
    assumptions=["undamped, linear springs", "motion along one line"],
    citations=[R.C_2DOF],
    confidence="high",
    tags=["two degree of freedom", "2 dof", "natural frequencies", "mode shape", "coupled oscillators",
          "spring mass chain", "modes"],
    golden=[
        Golden({"m1": "1 kg", "m2": "1 kg", "k1": "100 N/m", "k2": "100 N/m", "k3": "100 N/m"},
               {"omega_1": 10.0, "omega_2": 17.320508075688775, "mode_1_ratio": 1.0, "mode_2_ratio": -1.0},
               rel_tol=1e-9,
               source="hand: equal masses and springs: w1 = sqrt(k/m) = 10 rad/s (in phase), w2 = sqrt(3k/m) = "
                      "17.3205 rad/s (out of phase)", kind="hand"),
        Golden({"m1": "1 kg", "m2": "1 kg", "k1": "1 N/m", "k2": "1 N/m"},
               {"omega_1": 0.6180339887498949, "omega_2": 1.618033988749895, "mode_1_ratio": 1.618033988749895,
                "mode_2_ratio": -0.6180339887498949}, rel_tol=1e-9,
               source="hand: w^4 - 3 w^2 + 1 = 0 -> w^2 = (3 -/+ sqrt5)/2 = 0.381966, 2.618034; X2/X1 = 2 - w^2 = "
                      "1.618034, -0.618034", kind="hand"),
    ],
)
def two_dof_natural_frequencies(m1, m2, k1, k2, k3):
    a = m1 * m2
    b = -(m1 * (k2 + k3) + m2 * (k1 + k2))
    c = (k1 + k2) * (k2 + k3) - k2 * k2
    disc = math.sqrt(max(0.0, b * b - 4 * a * c))
    w1sq = max(0.0, (-b - disc) / (2 * a))
    w2sq = (-b + disc) / (2 * a)
    w1, w2 = math.sqrt(w1sq), math.sqrt(w2sq)
    w = []
    if w1sq == 0.0:
        w.append("first mode is a rigid-body mode (w = 0): the chain is not grounded")
    return {"omega_1": w1, "omega_2": w2, "f_1": w1 / _TWO_PI, "f_2": w2 / _TWO_PI,
            "mode_1_ratio": (k1 + k2 - m1 * w1sq) / k2, "mode_2_ratio": (k1 + k2 - m1 * w2sq) / k2,
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="torsional_natural_frequency",
    title="Torsional natural frequency of a shaft with one rotor (fixed end) or two rotors",
    description="Torsional vibration of a solid or hollow circular shaft of length L: torsional stiffness "
                "k_t = G J / L, and the natural frequency of one rotor on a shaft fixed at the other end, or of "
                "two rotors on a free-free shaft (with the position of the vibration node).",
    inputs=[Input("shear_modulus", "Pa", "shear modulus G of the shaft (steel ~79-81 GPa)", gt=0,
                  aliases=("g_modulus",)),
            Input("diameter", "m", "shaft outer diameter", gt=0, aliases=("d",)),
            Input("inner_diameter", "m", "bore diameter (0 = solid shaft)", default=0.0, min=0,
                  default_note="0 = solid shaft"),
            Input("length", "m", "shaft length between the rotors (or rotor to fixed end)", gt=0, aliases=("l",)),
            Input("inertia_1", "kg*m^2", "polar mass moment of inertia of rotor 1", gt=0, aliases=("j1",)),
            Input("inertia_2", "kg*m^2", "polar mass moment of inertia of rotor 2 (omit: shaft fixed at the "
                  "other end)", optional=True, gt=0, aliases=("j2",))],
    outputs=[Output("torsional_stiffness", "N*m/rad", "shaft torsional stiffness G J / L"),
             Output("polar_moment", "m^4", "polar second moment of area pi (d^4 - d_i^4) / 32"),
             Output("omega_n", "rad/s", "torsional natural angular frequency"),
             Output("natural_frequency", "Hz", "torsional natural frequency"),
             Output("node_from_rotor_1", "m", "distance of the vibration node from rotor 1")],
    formula=["J = pi (d^4 - d_i^4) / 32", "k_t = G J / L", "one rotor: w = sqrt(k_t / J1)",
             "two rotors: w = sqrt(k_t (J1 + J2) / (J1 J2)); node at L J2 / (J1 + J2) from rotor 1"],
    assumptions=["shaft inertia small compared with the rotors", "linear elastic shaft", "uniform circular shaft"],
    citations=[R.C_TORSION],
    confidence="high",
    constraints=[Constraint("inner_diameter < diameter", lambda v: v["inner_diameter"] < v["diameter"],
                            fix="the bore must be smaller than the outer diameter")],
    tags=["torsional vibration", "torsional natural frequency", "shaft", "rotor", "torsional stiffness",
          "drive train", "coupling", "two rotor"],
    golden=[
        Golden({"shear_modulus": "80 GPa", "diameter": "20 mm", "length": "1 m", "inertia_1": "0.5 kg*m^2"},
               {"polar_moment": 1.5707963267948965e-08, "torsional_stiffness": 1256.6370614359173,
                "omega_n": 50.13256549262001, "natural_frequency": 7.978845608028654, "node_from_rotor_1": 1.0},
               rel_tol=1e-9,
               source="hand: J = pi*0.02^4/32 = 1.570796e-8 m^4; k = 80e9*J/1 = 1256.637 N*m/rad; w = "
                      "sqrt(1256.637/0.5) = 50.1326 rad/s = 7.97885 Hz", kind="hand"),
        Golden({"shear_modulus": "80 GPa", "diameter": "20 mm", "length": "1 m", "inertia_1": "0.5 kg*m^2",
                "inertia_2": "0.5 kg*m^2"},
               {"omega_n": 70.89815403622065, "node_from_rotor_1": 0.5}, rel_tol=1e-9,
               source="hand: w = sqrt(1256.637*1.0/0.25) = 70.8982 rad/s; node at L*0.5/1.0 = 0.5 m", kind="hand"),
    ],
)
def torsional_natural_frequency(shear_modulus, diameter, inner_diameter, length, inertia_1, inertia_2):
    jp = math.pi * (diameter ** 4 - inner_diameter ** 4) / 32.0
    kt = shear_modulus * jp / length
    if inertia_2 is None:
        wn = math.sqrt(kt / inertia_1)
        node = length
    else:
        wn = math.sqrt(kt * (inertia_1 + inertia_2) / (inertia_1 * inertia_2))
        node = length * inertia_2 / (inertia_1 + inertia_2)
    return {"torsional_stiffness": kt, "polar_moment": jp, "omega_n": wn, "natural_frequency": wn / _TWO_PI,
            "node_from_rotor_1": node}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="dunkerley_frequency",
    title="Dunkerley's formula: combined fundamental frequency from component frequencies",
    description="Lower-bound estimate of the fundamental natural frequency of a system from the frequencies of "
                "its parts acting alone (e.g. a shaft with several discs: each disc alone on the massless shaft, "
                "plus the shaft alone): 1/f^2 = sum 1/f_i^2.",
    inputs=[Input("frequencies", "Hz", "list of component natural frequencies (each mass acting alone)", many=True,
                  min_items=1, max_items=1000, gt=0)],
    outputs=[Output("fundamental_frequency", "Hz", "estimated fundamental natural frequency (lower bound)"),
             Output("rpm_equivalent", "rpm", "the same frequency expressed as a shaft speed (critical speed)")],
    formula=["1 / f_1^2 ~= sum_i 1 / f_ii^2"],
    assumptions=["linear system", "higher modes well separated from the fundamental (estimate is a lower bound)"],
    citations=[R.C_DUNKERLEY, R.C_SHAFT_CRIT],
    confidence="high",
    accuracy="lower bound; typically within a few percent below the exact fundamental",
    tags=["dunkerley", "critical speed", "shaft", "fundamental frequency", "combined frequency", "lower bound",
          "rotor"],
    golden=[
        Golden({"frequencies": ["10 Hz", "10 Hz"]}, {"fundamental_frequency": 7.0710678118654755}, rel_tol=1e-12,
               source="hand: 1/sqrt(1/100 + 1/100) = 7.07107 Hz", kind="hand"),
        Golden({"frequencies": ["3 Hz", "4 Hz"]}, {"fundamental_frequency": 2.4, "rpm_equivalent": 144.0},
               rel_tol=1e-12, source="hand: 1/sqrt(1/9 + 1/16) = 1/sqrt(25/144) = 2.4 Hz = 144 rpm", kind="hand"),
    ],
)
def dunkerley_frequency(frequencies):
    f = 1.0 / math.sqrt(sum(1.0 / (x * x) for x in frequencies))
    return {"fundamental_frequency": f, "rpm_equivalent": f * 60.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rayleigh_critical_speed",
    title="Rayleigh's method: first critical speed of a shaft carrying several masses",
    description="First critical (whirling) speed of a shaft carrying discs/pulleys/gears, from each mass and the "
                "static deflection of the shaft at that mass under all the weights (from a beam calculation): "
                "omega^2 = g sum(m y) / sum(m y^2). Slightly over-estimates the exact value.",
    inputs=[Input("masses", "kg", "list of the masses on the shaft", many=True, min_items=1, max_items=1000, gt=0),
            Input("static_deflections", "m", "list of static deflections at each mass (same order), all loads "
                  "acting", many=True, min_items=1, max_items=1000, gt=0, aliases=("deflections",)),
            ],
    outputs=[Output("omega_critical", "rad/s", "first critical angular speed"),
             Output("critical_speed_rpm", "rpm", "first critical speed in rpm"),
             Output("critical_frequency", "Hz", "first critical speed as a frequency")],
    formula=["omega_1^2 = g sum(m_i y_i) / sum(m_i y_i^2)"],
    assumptions=["static deflection curve approximates the first mode shape", "shaft mass neglected (or lumped "
                 "into the masses)", "simply supported bearings with negligible flexibility unless included in y"],
    citations=[R.C_RAYLEIGH, R.C_SHAFT_CRIT],
    confidence="high",
    accuracy="upper bound; typically a few percent above the exact first critical speed",
    constraints=[Constraint("lists have equal length", lambda v: len(v["masses"]) == len(v["static_deflections"]),
                            fix="give one deflection per mass")],
    tags=["critical speed", "rayleigh", "whirling", "shaft", "rotor", "first critical", "rpm", "discs", "pulleys"],
    golden=[
        Golden({"masses": ["5 kg"], "static_deflections": ["1 mm"]}, {"omega_critical": 99.02853124226371},
               rel_tol=1e-12, source="hand: single mass: w = sqrt(g/y) = sqrt(9806.65) = 99.0285 rad/s", kind="hand"),
        Golden({"masses": ["10 kg", "20 kg"], "static_deflections": ["0.1 mm", "0.2 mm"]},
               {"omega_critical": 233.41248657449518, "critical_speed_rpm": 2228.925061062094}, rel_tol=1e-9,
               source="hand: sum m y = 0.001 + 0.004 = 0.005; sum m y^2 = 1e-7 + 8e-7 = 9e-7; w = sqrt(9.80665*"
                      "0.005/9e-7) = 233.412 rad/s = 2228.93 rpm", kind="hand"),
    ],
)
def rayleigh_critical_speed(masses, static_deflections):
    num = sum(m * y for m, y in zip(masses, static_deflections))
    den = sum(m * y * y for m, y in zip(masses, static_deflections))
    w = math.sqrt(constants.G0 * num / den)
    return {"omega_critical": w, "critical_speed_rpm": w * 60.0 / _TWO_PI, "critical_frequency": w / _TWO_PI}


# ------------------------------------------------------------------------------------------------------------
_BEAM_CASES = {
    # case: (stiffness factor c in k = c E I / L^3, effective beam-mass fraction, description)
    "cantilever_tip_mass": (3.0, 33.0 / 140.0, "cantilever (clamped-free) with the mass at the free end"),
    "simply_supported_center_mass": (48.0, 17.0 / 35.0, "simply supported beam with the mass at mid-span"),
    "fixed_fixed_center_mass": (192.0, 13.0 / 35.0, "clamped-clamped beam with the mass at mid-span"),
}


@calculator(
    id="beam_point_mass_frequency",
    title="Natural frequency of a beam carrying a point mass (cantilever, simply supported, fixed)",
    description="Fundamental frequency of a mass (sensor, motor, PCB, camera) carried by a uniform beam or "
                "bracket: beam stiffness at the mass, k = c E I / L^3, plus Rayleigh's effective share of the "
                "beam's own mass (33/140 cantilever, 17/35 simply supported, 13/35 clamped-clamped).",
    inputs=[Input("support", description="beam support and mass location",
                  choices={k: v[2] for k, v in _BEAM_CASES.items()}),
            Input("youngs_modulus", "Pa", "Young's modulus E of the beam material", gt=0, aliases=("e",)),
            Input("second_moment", "m^4", "area moment of inertia I of the beam section about the bending axis",
                  gt=0, aliases=("i", "area_moment")),
            Input("length", "m", "beam length (span)", gt=0, aliases=("l",)),
            Input("point_mass", "kg", "carried mass M", min=0, aliases=("mass", "m")),
            Input("beam_mass", "kg", "total mass of the beam itself", default=0.0, min=0,
                  default_note="0 = massless beam")],
    outputs=[Output("stiffness", "N/m", "beam stiffness at the mass, c E I / L^3"),
             Output("effective_mass", "kg", "M + fraction x beam mass"),
             Output("omega_n", "rad/s", "fundamental natural angular frequency"),
             Output("natural_frequency", "Hz", "fundamental natural frequency"),
             Output("static_deflection", "m", "static deflection at the mass under its weight M g / k")],
    formula=["cantilever: k = 3 E I / L^3, m_eff = M + 33/140 m_b",
             "simply supported (mid-span): k = 48 E I / L^3, m_eff = M + 17/35 m_b",
             "clamped-clamped (mid-span): k = 192 E I / L^3, m_eff = M + 13/35 m_b",
             "omega_n = sqrt(k / m_eff)"],
    assumptions=["uniform Euler-Bernoulli beam, small deflections", "point mass small in extent",
                 "Rayleigh estimate with the static deflection shape (slightly high when the beam mass dominates)"],
    citations=[R.C_EFFMASS, R.C_BEAMSTIFF, R.C_BEAMSTIFF_GERE],
    confidence="high",
    accuracy="exact for a massless beam; with beam mass the Rayleigh estimate is within ~1.5 % (cantilever, "
             "no tip mass: 3.568 vs exact 3.516 sqrt(EI/(m L^3)))",
    tags=["beam natural frequency", "cantilever", "tip mass", "bracket", "sensor mount", "point mass", "rayleigh",
          "effective mass", "pcb mount", "camera mount"],
    golden=[
        Golden({"support": "cantilever_tip_mass", "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "length": "0.5 m", "point_mass": "1 kg"},
               {"stiffness": 48000.0, "omega_n": 219.08902300206645, "natural_frequency": 34.869100987952834},
               rel_tol=1e-9,
               source="hand: k = 3*200e9*1e-8/0.125 = 48000 N/m; w = sqrt(48000) = 219.089 rad/s = 34.8691 Hz",
               kind="hand"),
        Golden({"support": "cantilever_tip_mass", "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "length": "0.5 m", "point_mass": "1 kg", "beam_mass": "1.4 kg"},
               {"effective_mass": 1.33, "omega_n": 189.97427605839104}, rel_tol=1e-9,
               source="hand: m_eff = 1 + 33/140*1.4 = 1.33 kg; w = sqrt(48000/1.33) = 189.974 rad/s", kind="hand"),
        Golden({"support": "simply_supported_center_mass", "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "length": "1 m", "point_mass": "10 kg", "beam_mass": "3.5 kg"},
               {"stiffness": 96000.0, "effective_mass": 11.7, "omega_n": 90.58216273156766}, rel_tol=1e-9,
               source="hand: k = 48*2000 = 96000 N/m; m_eff = 10 + 17/35*3.5 = 11.7 kg; w = sqrt(96000/11.7) = "
                      "90.5822 rad/s", kind="hand"),
        Golden({"support": "fixed_fixed_center_mass", "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "length": "1 m", "point_mass": "10 kg"},
               {"stiffness": 384000.0, "natural_frequency": 31.187872049347046}, rel_tol=1e-9,
               source="hand: k = 192*2000 = 384000 N/m; f = sqrt(38400)/(2 pi) = 31.1879 Hz", kind="hand"),
        Golden({"support": "cantilever_tip_mass", "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "length": "0.5 m", "point_mass": "0 kg"}, raises="RangeError",
               source="no point mass and no beam mass -> no mass to vibrate, refused", kind="hand"),
    ],
)
def beam_point_mass_frequency(support, youngs_modulus, second_moment, length, point_mass, beam_mass):
    c, frac, _ = _BEAM_CASES[support]
    k = c * youngs_modulus * second_moment / length ** 3
    meff = point_mass + frac * beam_mass
    if meff <= 0.0:
        raise RangeError("no vibrating mass: give point_mass and/or beam_mass",
                         fix="for a bare uniform beam use dynamics_vibration.beam_natural_frequency",
                         field="point_mass")
    wn = math.sqrt(k / meff)
    w = []
    if beam_mass > point_mass:
        w.append("the beam is heavier than the carried mass: dynamics_vibration.beam_natural_frequency (exact "
                 "continuous beam) may be more appropriate")
    return {"stiffness": k, "effective_mass": meff, "omega_n": wn, "natural_frequency": wn / _TWO_PI,
            "static_deflection": point_mass * constants.G0 / k, "_warnings": w}
