"""Shafts (Shigley 10e Ch. 7): DE-Goodman shaft sizing, critical speed of a uniform shaft, shaft power and
torsion. Endurance limits (Marin factors), notch factors, S-N lines and fatigue criteria live in the
fatigue_fracture domain; Rayleigh critical speed with lumped masses lives in dynamics_vibration."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._common import shig

DEG = shig("Sec. 7-4 (Shaft Design for Stress): von Mises alternating / midrange stresses Eqs. 7-5, 7-6; DE-Goodman "
           "Eqs. 7-7, 7-8; first-cycle yield Eq. 7-15")
CRSPEED = shig("Sec. 7-6 (Critical Speeds for Shafts): first critical speed of a uniform simply supported shaft")
TORSION = shig("Sec. 3-12 (Torsion): tau = T r / J, J = pi (do^4 - di^4)/32, theta = T l / (G J); power H = T omega")


@calculator(
    id="shaft_diameter_de_goodman",
    title="Shaft diameter or fatigue safety factor by DE-Goodman (bending + torsion)",
    description="Shaft sizing for combined alternating/mean bending and torsion with fatigue stress-concentration "
                "factors: the DE-Goodman (distortion energy + modified Goodman) equation gives the diameter for a "
                "design factor, or the factor of safety for a diameter; also the von Mises stresses and the "
                "first-cycle yield factor.",
    inputs=[Input("alternating_moment", "N*m", "alternating bending moment Ma", min=0),
            Input("mean_moment", "N*m", "midrange bending moment Mm", default="0 N*m",
                  default_note="rotating shaft with steady bending: Mm = 0", min=0),
            Input("alternating_torque", "N*m", "alternating torque Ta", default="0 N*m",
                  default_note="steady torque: Ta = 0", min=0),
            Input("mean_torque", "N*m", "midrange torque Tm", min=0),
            Input("kf", "1", "fatigue stress-concentration factor, bending Kf (fatigue_fracture.fatigue_notch_factor)",
                  min=1, max=6),
            Input("kfs", "1", "fatigue stress-concentration factor, torsion Kfs", min=1, max=6),
            Input("endurance_limit", "MPa", "corrected endurance limit Se (fatigue_fracture.endurance_limit_marin)",
                  gt=0),
            Input("ultimate_strength", "MPa", "tensile strength Sut", gt=0),
            Input("yield_strength", "MPa", "yield strength Sy (first-cycle yield check)", gt=0),
            Input("diameter", "mm", "shaft diameter (give this OR design_factor)", optional=True, gt=0),
            Input("design_factor", "1", "required fatigue design factor n (give this OR diameter)", optional=True,
                  gt=0.5, max=20)],
    outputs=[Output("diameter", "mm", "shaft diameter"), Output("nf", "1", "DE-Goodman fatigue factor of safety"),
             Output("sigma_a_vm", "MPa", "von Mises alternating stress sigma_a'"),
             Output("sigma_m_vm", "MPa", "von Mises midrange stress sigma_m'"),
             Output("n_yield", "1", "first-cycle yield factor Sy / sigma'_max")],
    formula=[("1/n = 16/(pi d^3) { [4 (Kf Ma)^2 + 3 (Kfs Ta)^2]^(1/2) / Se + [4 (Kf Mm)^2 + 3 (Kfs Tm)^2]^(1/2) / Sut }",
              DEG),
             ("d = { 16 n / pi [ ... same bracket ... ] }^(1/3)", DEG),
             ("sigma_a' = [(32 Kf Ma/(pi d^3))^2 + 3 (16 Kfs Ta/(pi d^3))^2]^(1/2), likewise sigma_m'", DEG),
             ("sigma'_max = [(32 Kf (Mm + Ma)/(pi d^3))^2 + 3 (16 Kfs (Tm + Ta)/(pi d^3))^2]^(1/2)", DEG)],
    constraints=[Constraint.exactly(1, ["diameter", "design_factor"])],
    assumptions=["solid round shaft", "axial load neglected", "Kf, Kfs for the diameter used (iterate if they "
                 "depend on d)", "DE-Goodman is conservative versus DE-Gerber / ASME-elliptic"],
    citations=[DEG],
    confidence="high",
    tags=["shaft design", "shaft diameter", "de-goodman", "fatigue", "combined loading", "torsion", "bending",
          "shaft sizing"],
    golden=[
        Golden({"alternating_moment": "70 N*m", "mean_torque": "45 N*m", "kf": 1.7, "kfs": 1.5,
                "endurance_limit": "200 MPa", "ultimate_strength": "700 MPa", "yield_strength": "500 MPa",
                "diameter": "25 mm"},
               {"nf": 2.260809, "sigma_a_vm": 77.57594, "sigma_m_vm": 38.10785, "n_yield": 5.784994}, rel_tol=2e-6,
               source="hand: A = sqrt(4*(1.7*70)^2) = 238.0; B = sqrt(3*(1.5*45)^2) = 116.914; S = 238/200e6 + "
                      "116.914/700e6 = 1.357020e-6; n = pi*0.025^3/(16*S) = 2.26081; sa' = 16*238/(pi*0.025^3) = 77.576 "
                      "MPa; sm' = 38.108 MPa; smax' = sqrt(77.576^2 + 3*22.0016^2) = 86.4305 -> ny = 5.78499", kind="hand"),
        Golden({"alternating_moment": "70 N*m", "mean_torque": "45 N*m", "kf": 1.7, "kfs": 1.5,
                "endurance_limit": "200 MPa", "ultimate_strength": "700 MPa", "yield_strength": "500 MPa",
                "design_factor": 1.5}, {"diameter": 21.80465}, rel_tol=2e-6,
               source="hand: d = (16*1.5/pi*1.357020e-6)^(1/3) = 0.0218046 m", kind="hand"),
        Golden({"alternating_moment": "200 N*m", "mean_moment": "50 N*m", "alternating_torque": "30 N*m",
                "mean_torque": "100 N*m", "kf": 2.0, "kfs": 1.6, "endurance_limit": "180 MPa",
                "ultimate_strength": "900 MPa", "yield_strength": "700 MPa", "design_factor": 2},
               {"diameter": 36.68802}, rel_tol=2e-6,
               source="hand: A = sqrt(4*400^2 + 3*48^2) = 804.308; B = sqrt(4*100^2 + 3*160^2) = 341.760; d = "
                      "(32/pi*(804.308/180e6 + 341.760/900e6))^(1/3) = 0.0366880 m", kind="hand"),
    ],
)
def shaft_diameter_de_goodman(alternating_moment, mean_moment, alternating_torque, mean_torque, kf, kfs,
                              endurance_limit, ultimate_strength, yield_strength, diameter, design_factor):
    ma, mm, ta, tm = alternating_moment, mean_moment, alternating_torque, mean_torque
    a = math.sqrt(4 * (kf * ma) ** 2 + 3 * (kfs * ta) ** 2)
    b = math.sqrt(4 * (kf * mm) ** 2 + 3 * (kfs * tm) ** 2)
    s = a / (endurance_limit * 1e6) + b / (ultimate_strength * 1e6)
    if s == 0:
        raise RangeError("all moments and torques are zero", field="alternating_moment")
    if diameter is None:
        d = (16 * design_factor / math.pi * s) ** (1 / 3)
    else:
        d = diameter / 1000.0
    n = math.pi * d ** 3 / (16 * s)
    c = 16 / (math.pi * d ** 3)
    smax = math.sqrt((2 * c * kf * (mm + ma)) ** 2 + 3 * (c * kfs * (tm + ta)) ** 2)
    return {"diameter": d * 1000.0, "nf": n, "sigma_a_vm": c * a / 1e6, "sigma_m_vm": c * b / 1e6,
            "n_yield": yield_strength * 1e6 / smax if smax > 0 else 1e9}


@calculator(
    id="shaft_critical_speed_uniform",
    title="First critical speed of a uniform simply supported shaft (solid or hollow)",
    description="Lowest critical (whirling) speed of a uniform shaft simply supported at its ends, from its "
                "length, diameter(s), Young's modulus and density, in rad/s, rpm (via output_units) and Hz.",
    inputs=[Input("length", "m", "span between bearings", gt=0),
            Input("outer_diameter", "m", "shaft outer diameter", gt=0),
            Input("inner_diameter", "m", "bore diameter (0 = solid)", default="0 m", default_note="solid shaft", min=0),
            Input("youngs_modulus", "Pa", "Young's modulus", gt=0, max="450 GPa"),
            Input("density", "kg/m^3", "material density", gt=0, max=25000)],
    outputs=[Output("critical_speed", "rad/s", "first critical speed omega_1 (ask output_units 'rpm')"),
             Output("critical_frequency", "Hz", "omega_1 / 2 pi")],
    formula=[("omega_1 = (pi / l)^2 sqrt(E I / (rho A))", CRSPEED)],
    constraints=[Constraint("inner_diameter < outer_diameter", lambda v: v["inner_diameter"] < v["outer_diameter"],
                            fix="the bore must be smaller than the outer diameter")],
    assumptions=["Euler-Bernoulli beam, pin-pin supports, no attached masses", "shaft mass only"],
    citations=[CRSPEED],
    confidence="high",
    tags=["critical speed", "whirl", "shaft vibration", "natural frequency", "rotor", "lead screw whip"],
    golden=[
        Golden({"length": "1 m", "outer_diameter": "20 mm", "youngs_modulus": "207 GPa", "density": "7850 kg/m^3"},
               {"critical_speed": "2419.867 rpm", "critical_frequency": 40.33111}, rel_tol=2e-6,
               source="hand: I/A = d^2/16 = 2.5e-5 m^2; sqrt(207e9*2.5e-5/7850) = 25.6750; omega = pi^2*25.6750 = "
                      "253.408 rad/s = 2419.87 rpm = 40.331 Hz", kind="hand"),
        Golden({"length": "1.5 m", "outer_diameter": "40 mm", "inner_diameter": "30 mm", "youngs_modulus": "71 GPa",
                "density": "2700 kg/m^3"}, {"critical_speed": 281.1736}, rel_tol=2e-6,
               source="hand: I/A = (do^2 + di^2)/16 = 1.5625e-4 m^2; omega = (pi/1.5)^2*sqrt(71e9*1.5625e-4/2700) = "
                      "281.174 rad/s", kind="hand"),
    ],
)
def shaft_critical_speed_uniform(length, outer_diameter, inner_diameter, youngs_modulus, density):
    do, di = outer_diameter, inner_diameter
    i = math.pi * (do ** 4 - di ** 4) / 64
    a = math.pi * (do ** 2 - di ** 2) / 4
    w = (math.pi / length) ** 2 * math.sqrt(youngs_modulus * i / (density * a))
    return {"critical_speed": w, "critical_frequency": w / (2 * math.pi)}


@calculator(
    id="shaft_power_torsion",
    title="Shaft torque from power and speed, torsional shear stress and twist (solid or hollow)",
    description="Torque transmitted by a shaft from power and speed (or given directly), the maximum torsional "
                "shear stress and the angle of twist per unit length for a solid or hollow round shaft.",
    inputs=[Input("power", "W", "transmitted power (give this OR torque)", optional=True, gt=0),
            Input("torque", "N*m", "torque (give this OR power)", optional=True, gt=0),
            Input("speed", "rad/s", "shaft speed (e.g. '1450 rpm')", gt=0),
            Input("outer_diameter", "mm", "shaft outer diameter", gt=0),
            Input("inner_diameter", "mm", "bore diameter", default="0 mm", default_note="solid shaft", min=0),
            Input("shear_modulus", "MPa", "shear modulus G", default="79.3 GPa",
                  default_note="carbon steel G = 79.3 GPa (Shigley Table A-5)", gt=0, max="200 GPa")],
    outputs=[Output("torque_used", "N*m", "torque T"), Output("power_used", "W", "power"),
             Output("shear_stress", "MPa", "maximum torsional shear stress 16 T do / (pi (do^4 - di^4))"),
             Output("twist_per_length", "deg/m", "angle of twist per metre T/(G J)"),
             Output("polar_moment", "mm^4", "polar second moment J")],
    formula=[("T = P / omega", TORSION), ("tau = T (do/2) / J;  J = pi (do^4 - di^4) / 32", TORSION),
             ("theta / l = T / (G J)", TORSION)],
    constraints=[Constraint.exactly(1, ["power", "torque"]),
                 Constraint("inner_diameter < outer_diameter", lambda v: v["inner_diameter"] < v["outer_diameter"],
                            fix="the bore must be smaller than the outer diameter")],
    assumptions=["circular section, linear elastic", "pure torsion (bending checked separately)",
                 "no stress concentration (apply Kts separately)"],
    citations=[TORSION],
    confidence="high",
    tags=["shaft torque", "power", "torsion", "shear stress", "angle of twist", "motor shaft", "kw rpm"],
    golden=[
        Golden({"power": "10 kW", "speed": "1450 rpm", "outer_diameter": "25 mm"},
               {"torque_used": 65.85722, "shear_stress": 21.46612, "twist_per_length": 1.240775}, rel_tol=2e-6,
               source="hand: T = 10000/(1450*2pi/60) = 65.8572 N*m; tau = 16*65.8572/(pi*0.025^3) = 21.4661 MPa; J = "
                      "38349.5 mm^4; theta = 65.8572/(79.3e9*3.83495e-8) = 0.0216555 rad/m = 1.24077 deg/m", kind="hand"),
        Golden({"torque": "500 N*m", "speed": "300 rpm", "outer_diameter": "50 mm", "inner_diameter": "40 mm"},
               {"shear_stress": 34.50514, "power_used": 15707.96, "twist_per_length": 0.9972251}, rel_tol=2e-6,
               source="hand: tau = 16*500*0.05/(pi*(0.05^4 - 0.04^4)) = 34.5051 MPa; P = 500*31.4159 = 15707.96 W; "
                      "theta = 500/(79.3e9*pi*(0.05^4 - 0.04^4)/32) = 0.997225 deg/m", kind="hand"),
    ],
)
def shaft_power_torsion(power, torque, speed, outer_diameter, inner_diameter, shear_modulus):
    if torque is None:
        torque = power / speed
    else:
        power = torque * speed
    do, di = outer_diameter, inner_diameter
    j = math.pi * (do ** 4 - di ** 4) / 32                     # mm^4
    tau = torque * 1000.0 * (do / 2) / j                       # N*mm * mm / mm^4 = MPa
    theta = torque * 1000.0 / (shear_modulus * j)              # rad per mm
    return {"torque_used": torque, "power_used": power, "shear_stress": tau,
            "twist_per_length": math.degrees(theta) * 1000.0, "polar_moment": j}
