"""Rotor balancing: unbalance force, ISO 21940-11 / ISO 1940-1 balance tolerances, single- and two-plane
balancing by the influence-coefficient (vector) method, splitting a correction weight, and the shaking forces of a
reciprocating (slider-crank) mass."""
from __future__ import annotations

import cmath
import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, get_table

from . import _refs as R

_TWO_PI = 2.0 * math.pi


def _vec(amp: float, deg: float) -> complex:
    return cmath.rect(amp, math.radians(deg))


def _polar(z: complex) -> tuple[float, float]:
    a = abs(z)
    ang = math.degrees(cmath.phase(z)) % 360.0 if a > 0 else 0.0
    if ang >= 360.0 - 1e-9:
        ang = 0.0
    return a, ang


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="unbalance_force",
    title="Rotating unbalance force F = m e omega^2 (from unbalance mass and radius, or U = m e)",
    description="Centrifugal force of a rotating unbalance (an off-centre mass m at radius e, or a measured "
                "unbalance U = m e such as '500 g*mm') at speed omega; also the unbalance in g*mm.",
    inputs=[Input("speed", "rad/s", "rotation speed (e.g. '3000 rpm')", min=0, aliases=("omega", "rpm")),
            Input("unbalance", "kg*m", "unbalance U = m e (e.g. '500 g*mm')", optional=True, gt=0, aliases=("u",)),
            Input("unbalance_mass", "kg", "unbalanced mass m (e.g. '10 g')", optional=True, gt=0,
                  aliases=("mass", "m")),
            Input("radius", "m", "radius of the unbalanced mass from the axis", optional=True, gt=0,
                  aliases=("eccentricity", "e"))],
    outputs=[Output("force", "N", "rotating unbalance force amplitude"),
             Output("unbalance_g_mm", "g*mm", "unbalance U in g*mm")],
    formula=["U = m e", "F = U omega^2 = m e omega^2"],
    assumptions=["rigid rotor, steady speed", "force rotates with the shaft (appears as a sinusoid on any fixed "
                 "axis)"],
    citations=[R.C_UNBAL_FORCE],
    confidence="high",
    constraints=[Constraint("give unbalance, or unbalance_mass and radius",
                            lambda v: (v["unbalance"] is not None and v["unbalance_mass"] is None
                                       and v["radius"] is None)
                            or (v["unbalance"] is None and v["unbalance_mass"] is not None
                                and v["radius"] is not None),
                            fix="pass either unbalance (e.g. '500 g*mm') or both unbalance_mass and radius")],
    tags=["unbalance", "imbalance", "centrifugal force", "rotor", "balancing", "g*mm", "eccentric mass", "fan",
          "propeller", "wheel"],
    golden=[
        Golden({"speed": "3000 rpm", "unbalance_mass": "10 g", "radius": "50 mm"},
               {"force": 49.34802200544679, "unbalance_g_mm": 500.0}, rel_tol=1e-9,
               source="hand: U = 10 g * 50 mm = 500 g*mm = 5e-4 kg*m; F = 5e-4*314.159^2 = 49.348 N", kind="hand"),
        Golden({"speed": "100 rad/s", "unbalance": "1000 g*mm"}, {"force": 10.0}, rel_tol=1e-9,
               source="hand: U = 1e-3 kg*m; F = 1e-3*100^2 = 10 N", kind="hand"),
        Golden({"speed": "100 rad/s", "unbalance_mass": "10 g"}, raises="InputError",
               source="mass without radius -> refused", kind="hand"),
    ],
)
def unbalance_force(speed, unbalance, unbalance_mass, radius):
    u = unbalance if unbalance is not None else unbalance_mass * radius
    return {"force": u * speed * speed, "unbalance_g_mm": u * 1e6}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="iso_balance_tolerance",
    title="Permissible residual unbalance for an ISO balance quality grade (ISO 21940-11 / 1940-1)",
    description="Balance tolerance of a rigid rotor from its balance quality grade G (e.g. G6.3 fans/pumps, G2.5 "
                "motors/spindles, G1 grinders, G16 drive shafts, G40 wheels), mass and maximum service speed: "
                "permissible residual specific unbalance e_per = G / Omega, total permissible residual unbalance "
                "U_per = e_per m, per correction plane, and the residual force at maximum speed.",
    inputs=[Input("grade", description="balance quality grade (row of dynamics_vibration.iso_balance_grades)",
                  table="dynamics_vibration.iso_balance_grades"),
            Input("rotor_mass", "kg", "rotor mass", gt=0, aliases=("mass", "m")),
            Input("max_speed", "rad/s", "maximum service speed (e.g. '3000 rpm')", gt=0, aliases=("speed", "rpm")),
            Input("planes", description="number of correction planes", default="two_symmetric",
                  default_note="two planes with the CG midway (U_per shared equally) is the common case",
                  choices={"one": "single-plane (disc-like rotor): all of U_per in one plane",
                           "two_symmetric": "two planes, CG midway between them: U_per / 2 per plane"})],
    outputs=[Output("e_per", "um", "permissible residual specific unbalance (= CG eccentricity) in micrometres"),
             Output("u_per", "g*mm", "total permissible residual unbalance U_per = e_per m"),
             Output("u_per_plane", "g*mm", "permissible residual unbalance per correction plane"),
             Output("residual_force", "N", "force of U_per at maximum speed, U_per Omega^2"),
             Output("g_value", "mm/s", "grade value G = e_per Omega")],
    formula=["e_per = G / Omega  (G in mm/s, Omega in rad/s -> e_per in mm)", "U_per = e_per m",
             "two symmetric planes: U_per,plane = U_per / 2", "F = U_per Omega^2"],
    assumptions=["rotor with rigid behaviour at its service speed", "maximum service speed used for Omega",
                 "equal allocation to two planes only when the CG is midway between them (see the standard for "
                 "other geometries)"],
    citations=[R.C_ISO_GRADE, R.C_ISO1940],
    confidence="high",
    tags=["balance grade", "iso 1940", "iso 21940", "balancing tolerance", "residual unbalance", "g6.3", "g2.5",
          "rotor balancing", "g*mm", "permissible unbalance"],
    golden=[
        Golden({"grade": "G6.3", "rotor_mass": "10 kg", "max_speed": "3000 rpm"},
               {"e_per": 20.053522829578814, "u_per": 200.53522829578813, "u_per_plane": 100.26761414789407,
                "residual_force": 19.7920337176157}, rel_tol=1e-9,
               source="hand: Omega = 314.159 rad/s; e_per = 6.3/314.159 = 0.0200535 mm = 20.054 um; U_per = 20.054 um*"
                      "10 kg = 200.54 g*mm; per plane 100.27 g*mm; F = m G Omega = 10*0.0063*314.159 = 19.792 N",
               kind="hand"),
        Golden({"grade": "G2.5", "rotor_mass": "0.5 kg", "max_speed": "10000 rpm", "planes": "one"},
               {"e_per": 2.38732414637843, "u_per": 1.193662073189215, "u_per_plane": 1.193662073189215},
               rel_tol=1e-9,
               source="hand: Omega = 1047.198 rad/s; e_per = 2.5/1047.198 mm = 2.3873 um; U_per = 2.3873*0.5 = 1.1937 "
                      "g*mm", kind="hand"),
        Golden({"grade": "G7", "rotor_mass": "1 kg", "max_speed": "1000 rpm"}, raises="InputError",
               source="G7 is not a standard grade -> refused with the list of grades", kind="hand"),
    ],
)
def iso_balance_tolerance(grade, rotor_mass, max_speed, planes):
    g_mm_s = get_table("dynamics_vibration.iso_balance_grades").value("g_value", {"grade": grade})
    e_m = (g_mm_s / 1000.0) / max_speed
    u = e_m * rotor_mass  # kg*m
    per = u if planes == "one" else u / 2.0
    return {"e_per": e_m * 1e6, "u_per": u * 1e6, "u_per_plane": per * 1e6, "residual_force": u * max_speed ** 2,
            "g_value": g_mm_s}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="single_plane_balancing",
    title="Single-plane field balancing with a trial weight (vector / influence-coefficient method)",
    description="Correction weight for single-plane balancing of a disc-like rotor (fan, propeller, pulley, "
                "grinding wheel) from two runs: the original vibration (amplitude and phase) and the vibration "
                "with a known trial weight added at a known angle. Amplitudes may be in any unit (mm/s, um, g) "
                "as long as both runs use the same unit and phase reference.",
    inputs=[Input("amplitude_initial", "1", "vibration amplitude without the trial weight (bare number)", min=0,
                  aliases=("a0",)),
            Input("phase_initial", "deg", "vibration phase without the trial weight", aliases=("phi0",)),
            Input("trial_mass", "kg", "trial weight mass (e.g. '5 g')", gt=0),
            Input("trial_angle", "deg", "angular position of the trial weight (same reference and direction as the "
                  "phase)"),
            Input("amplitude_trial", "1", "vibration amplitude with the trial weight (same unit)", min=0,
                  aliases=("a1",)),
            Input("phase_trial", "deg", "vibration phase with the trial weight", aliases=("phi1",)),
            Input("trial_radius", "m", "radius of the trial weight (optional; with correction_radius rescales the "
                  "mass)", optional=True, gt=0),
            Input("correction_radius", "m", "radius where the correction weight will be fitted", optional=True, gt=0)],
    outputs=[Output("correction_mass", "kg", "correction weight to add (trial weight removed)"),
             Output("correction_angle", "deg", "angular position of the correction weight (0-360)"),
             Output("influence_magnitude", "1", "influence coefficient magnitude per kg of trial mass"),
             Output("influence_angle", "deg", "influence coefficient phase")],
    formula=["V0 = A0 e^(i phi0), V1 = A1 e^(i phi1), T = m_t e^(i theta_t)", "alpha = (V1 - V0) / T",
             "C = -V0 / alpha (correction with the trial weight removed)",
             "mass scaled by r_trial / r_correction when both radii are given"],
    assumptions=["linear system (vibration proportional to unbalance)", "constant speed for all runs",
                 "phase and weight angles measured from the same reference in the same direction",
                 "rigid rotor balanced in one plane (disc-like, or unbalance concentrated in that plane)"],
    citations=[R.C_BAL1],
    confidence="high",
    constraints=[Constraint("trial_radius and correction_radius are given together",
                            lambda v: (v["trial_radius"] is None) == (v["correction_radius"] is None),
                            fix="give both radii or neither")],
    tags=["balancing", "single plane balancing", "trial weight", "field balancing", "influence coefficient",
          "fan balancing", "propeller balancing", "correction weight", "vector method"],
    golden=[
        Golden({"amplitude_initial": 10, "phase_initial": "0 deg", "trial_mass": "10 g", "trial_angle": "0 deg",
                "amplitude_trial": 5, "phase_trial": "0 deg"},
               {"correction_mass": 0.02, "correction_angle": 0.0}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: alpha = (5 - 10)/10 g = -0.5 per g; C = -10/(-0.5) = 20 g at 0 deg", kind="hand"),
        Golden({"amplitude_initial": 4, "phase_initial": "90 deg", "trial_mass": "2 g", "trial_angle": "0 deg",
                "amplitude_trial": 4, "phase_trial": "0 deg"},
               {"correction_mass": 0.0014142135623730951, "correction_angle": 315.0,
                "influence_angle": 315.0}, rel_tol=1e-9,
               source="hand: V0 = 4i, V1 = 4; alpha = (4 - 4i)/2 g = 2 - 2i per g; C = -4i/(2 - 2i) = 1 - i -> "
                      "1.41421 g at 315 deg", kind="hand"),
    ],
)
def single_plane_balancing(amplitude_initial, phase_initial, trial_mass, trial_angle, amplitude_trial, phase_trial,
                           trial_radius, correction_radius):
    v0 = _vec(amplitude_initial, phase_initial)
    v1 = _vec(amplitude_trial, phase_trial)
    t = _vec(trial_mass, trial_angle)
    dv = v1 - v0
    if abs(dv) <= 1e-12 * max(1.0, abs(v0)):
        raise RangeError("the trial weight did not change the vibration: the influence coefficient is zero",
                         fix="use a larger trial weight (aim for a 25-30 % change in amplitude or phase)",
                         field="trial_mass")
    alpha = dv / t
    c = -v0 / alpha
    cm, ca = _polar(c)
    if trial_radius is not None:
        cm *= trial_radius / correction_radius
    w = []
    if abs(dv) < 0.1 * abs(v0):
        w.append("trial weight changed the vibration by less than 10 %: the result is sensitive to measurement "
                 "noise; repeat with a larger trial weight")
    im, ia = _polar(alpha)
    return {"correction_mass": cm, "correction_angle": ca, "influence_magnitude": im, "influence_angle": ia,
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="two_plane_balancing",
    title="Two-plane balancing by influence coefficients (three runs: initial, trial 1, trial 2)",
    description="Correction weights in two planes for a long rotor (shaft with two discs, roll, armature, "
                "crankshaft) from three runs measured at two bearings (L and R): initial vibration, with trial "
                "weight 1 in plane 1 only, and with trial weight 2 in plane 2 only (trial 1 removed). Amplitudes "
                "in any consistent unit.",
    inputs=[Input("amp_l0", "1", "bearing L amplitude, initial run", min=0),
            Input("phase_l0", "deg", "bearing L phase, initial run"),
            Input("amp_r0", "1", "bearing R amplitude, initial run", min=0),
            Input("phase_r0", "deg", "bearing R phase, initial run"),
            Input("trial1_mass", "kg", "trial weight in plane 1", gt=0),
            Input("trial1_angle", "deg", "angle of trial weight 1"),
            Input("amp_l1", "1", "bearing L amplitude with trial 1", min=0),
            Input("phase_l1", "deg", "bearing L phase with trial 1"),
            Input("amp_r1", "1", "bearing R amplitude with trial 1", min=0),
            Input("phase_r1", "deg", "bearing R phase with trial 1"),
            Input("trial2_mass", "kg", "trial weight in plane 2", gt=0),
            Input("trial2_angle", "deg", "angle of trial weight 2"),
            Input("amp_l2", "1", "bearing L amplitude with trial 2", min=0),
            Input("phase_l2", "deg", "bearing L phase with trial 2"),
            Input("amp_r2", "1", "bearing R amplitude with trial 2", min=0),
            Input("phase_r2", "deg", "bearing R phase with trial 2")],
    outputs=[Output("correction1_mass", "kg", "correction weight in plane 1"),
             Output("correction1_angle", "deg", "angle of correction 1 (0-360)"),
             Output("correction2_mass", "kg", "correction weight in plane 2"),
             Output("correction2_angle", "deg", "angle of correction 2 (0-360)")],
    formula=["alpha_i1 = (V_i1 - V_i0) / T1, alpha_i2 = (V_i2 - V_i0) / T2  (i = L, R)",
             "[alpha_L1 alpha_L2; alpha_R1 alpha_R2] [W1; W2] = -[V_L0; V_R0]  (solved by Cramer's rule)"],
    assumptions=["linear rotor-bearing system", "same speed for all runs", "trial 1 removed before trial 2 run",
                 "phases and weight angles share one reference and direction"],
    citations=[R.C_BAL2],
    confidence="high",
    tags=["two plane balancing", "dynamic balancing", "influence coefficient", "rotor balancing", "trial weight",
          "field balancing", "couple unbalance"],
    golden=[
        Golden({"amp_l0": 1, "phase_l0": "180 deg", "amp_r0": 1, "phase_r0": "0 deg",
                "trial1_mass": "1 g", "trial1_angle": "0 deg", "amp_l1": 0, "phase_l1": "0 deg", "amp_r1": 1.5,
                "phase_r1": "0 deg", "trial2_mass": "1 g", "trial2_angle": "0 deg", "amp_l2": 0.5,
                "phase_l2": "180 deg", "amp_r2": 2, "phase_r2": "0 deg"},
               {"correction1_mass": 0.002, "correction1_angle": 0.0, "correction2_mass": 0.002,
                "correction2_angle": 180.0}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: alpha = [[1, 0.5], [0.5, 1]] per g; -V0 = [1, -1]; det = 0.75; W1 = (1 + 0.5)/0.75 = 2 g "
                      "at 0 deg; W2 = (-1 - 0.5)/0.75 = -2 -> 2 g at 180 deg", kind="hand"),
        Golden({"amp_l0": 2, "phase_l0": "0 deg", "amp_r0": 1, "phase_r0": "90 deg",
                "trial1_mass": "1 g", "trial1_angle": "0 deg", "amp_l1": 2.8284271247461903, "phase_l1": "45 deg",
                "amp_r1": 1, "phase_r1": "90 deg", "trial2_mass": "1 g", "trial2_angle": "0 deg", "amp_l2": 2,
                "phase_l2": "0 deg", "amp_r2": 1.4142135623730951, "phase_r2": "45 deg"},
               {"correction1_mass": 0.001, "correction1_angle": 90.0, "correction2_mass": 0.001,
                "correction2_angle": 270.0}, rel_tol=1e-9,
               source="hand: alpha_L1 = 2i, alpha_R2 = 1, cross terms 0; W1 = -2/(2i) = i -> 1 g at 90 deg; "
                      "W2 = -i/1 -> 1 g at 270 deg", kind="hand"),
    ],
)
def two_plane_balancing(amp_l0, phase_l0, amp_r0, phase_r0, trial1_mass, trial1_angle, amp_l1, phase_l1, amp_r1,
                        phase_r1, trial2_mass, trial2_angle, amp_l2, phase_l2, amp_r2, phase_r2):
    vl0, vr0 = _vec(amp_l0, phase_l0), _vec(amp_r0, phase_r0)
    vl1, vr1 = _vec(amp_l1, phase_l1), _vec(amp_r1, phase_r1)
    vl2, vr2 = _vec(amp_l2, phase_l2), _vec(amp_r2, phase_r2)
    t1, t2 = _vec(trial1_mass, trial1_angle), _vec(trial2_mass, trial2_angle)
    a11, a21 = (vl1 - vl0) / t1, (vr1 - vr0) / t1
    a12, a22 = (vl2 - vl0) / t2, (vr2 - vr0) / t2
    det = a11 * a22 - a12 * a21
    scale = max(abs(a11 * a22), abs(a12 * a21), 1e-300)
    if abs(det) <= 1e-9 * scale:
        raise RangeError("the two trial runs give dependent influence coefficients (singular system)",
                         fix="use larger trial weights, check that each trial changed the readings, and that the "
                             "planes are well separated", field="trial1_mass")
    bl, br = -vl0, -vr0
    w1 = (bl * a22 - a12 * br) / det
    w2 = (a11 * br - a21 * bl) / det
    m1, ang1 = _polar(w1)
    m2, ang2 = _polar(w2)
    return {"correction1_mass": m1, "correction1_angle": ang1, "correction2_mass": m2, "correction2_angle": ang2}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="split_balance_weight",
    title="Split a balance correction weight between two fixed positions (blades, holes)",
    description="When a correction weight cannot be placed at the required angle (only at blades, bolt holes or "
                "slots), splits it into two weights at two available angles on either side so that their vector "
                "sum equals the required correction (same radius).",
    inputs=[Input("correction_mass", "kg", "required correction weight (e.g. '12 g')", gt=0),
            Input("correction_angle", "deg", "required angle"),
            Input("position_a", "deg", "angle of the first available position"),
            Input("position_b", "deg", "angle of the second available position")],
    outputs=[Output("mass_a", "kg", "weight at position A"), Output("mass_b", "kg", "weight at position B"),
             Output("total_added", "kg", "total weight added (>= the single correction weight)")],
    formula=["m_a = m sin(theta_b - theta) / sin(theta_b - theta_a)",
             "m_b = m sin(theta - theta_a) / sin(theta_b - theta_a)"],
    assumptions=["both weights at the same radius as the required correction", "angles measured in the same "
                 "direction"],
    citations=[R.C_BAL1],
    confidence="high",
    tags=["balance weight", "split weight", "balancing", "fan blades", "correction weight", "vector split"],
    golden=[
        Golden({"correction_mass": "10 g", "correction_angle": "45 deg", "position_a": "0 deg",
                "position_b": "90 deg"}, {"mass_a": 0.0070710678118654755, "mass_b": 0.0070710678118654755},
               rel_tol=1e-9, source="hand: m_a = 10 sin45/sin90 = 7.07107 g; m_b = 7.07107 g", kind="hand"),
        Golden({"correction_mass": "10 g", "correction_angle": "20 deg", "position_a": "0 deg",
                "position_b": "90 deg"}, {"mass_a": 0.009396926207859083, "mass_b": 0.003420201433256687},
               rel_tol=1e-9, source="hand: m_a = 10 sin70/sin90 = 9.39693 g; m_b = 10 sin20 = 3.42020 g", kind="hand"),
        Golden({"correction_mass": "10 g", "correction_angle": "120 deg", "position_a": "0 deg",
                "position_b": "90 deg"}, raises="RangeError",
               source="required angle outside the two positions -> negative weight, refused", kind="hand"),
    ],
)
def split_balance_weight(correction_mass, correction_angle, position_a, position_b):
    ta, tb, t = (math.radians(x) for x in (position_a, position_b, correction_angle))
    s = math.sin(tb - ta)
    if abs(s) < 1e-9:
        raise RangeError("the two positions are 0 or 180 deg apart: they cannot form an arbitrary vector",
                         fix="choose two positions that are not collinear", field="position_b")
    ma = correction_mass * math.sin(tb - t) / s
    mb = correction_mass * math.sin(t - ta) / s
    if ma < -1e-12 or mb < -1e-12:
        raise RangeError("the correction angle is not between the two positions (a negative weight would be needed)",
                         fix="choose positions on either side of the correction angle, less than 180 deg apart",
                         field="position_a")
    ma, mb = max(0.0, ma), max(0.0, mb)
    return {"mass_a": ma, "mass_b": mb, "total_added": ma + mb}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="reciprocating_shaking_force",
    title="Primary and secondary shaking forces of a reciprocating mass (single-cylinder engine)",
    description="Unbalanced inertia force along the line of stroke of a slider-crank's reciprocating mass "
                "(piston + small end of the rod): primary component m r omega^2 cos(theta) at crank frequency and "
                "secondary component m r omega^2 (r/l) cos(2 theta) at twice crank frequency.",
    inputs=[Input("reciprocating_mass", "kg", "reciprocating mass (piston, pin, ~1/3 of the rod)", gt=0,
                  aliases=("mass", "m")),
            Input("crank_radius", "m", "crank radius (half stroke)", gt=0, aliases=("r",)),
            Input("rod_length", "m", "connecting-rod length", gt=0, aliases=("l",)),
            Input("crank_speed", "rad/s", "crank speed (e.g. '3000 rpm')", min=0, aliases=("omega", "rpm")),
            Input("crank_angle", "deg", "crank angle from top dead centre", default=0.0,
                  default_note="0 = top dead centre (both components at their maximum)", aliases=("theta",))],
    outputs=[Output("primary_force", "N", "primary force m r omega^2 cos(theta)"),
             Output("secondary_force", "N", "secondary force m r omega^2 (r/l) cos(2 theta)"),
             Output("total_force", "N", "primary + secondary"),
             Output("primary_amplitude", "N", "primary force amplitude m r omega^2"),
             Output("secondary_amplitude", "N", "secondary force amplitude m r omega^2 r / l")],
    formula=["F_p = m r omega^2 cos(theta)", "F_s = m r omega^2 (r/l) cos(2 theta)"],
    assumptions=["two-term series approximation of piston acceleration (higher harmonics neglected)",
                 "constant crank speed", "rotating masses assumed balanced separately by counterweights"],
    citations=[R.C_ENGINE, R.C_SLIDER],
    confidence="high",
    constraints=[Constraint("rod_length > crank_radius", lambda v: v["rod_length"] > v["crank_radius"],
                            fix="the connecting rod must be longer than the crank radius")],
    tags=["shaking force", "engine balance", "primary force", "secondary force", "reciprocating", "piston",
          "single cylinder", "vibration", "inertia force"],
    golden=[
        Golden({"reciprocating_mass": "1 kg", "crank_radius": "50 mm", "rod_length": "200 mm",
                "crank_speed": "3000 rpm"},
               {"primary_force": 4934.80220054468, "secondary_force": 1233.70055013617,
                "total_force": 6168.502750680849}, rel_tol=1e-9,
               source="hand: m r omega^2 = 1*0.05*314.159^2 = 4934.80 N; secondary = 4934.80*0.25 = 1233.70 N at TDC",
               kind="hand"),
        Golden({"reciprocating_mass": "1 kg", "crank_radius": "50 mm", "rod_length": "200 mm",
                "crank_speed": "3000 rpm", "crank_angle": "90 deg"},
               {"primary_force": 0.0, "secondary_force": -1233.70055013617}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: cos 90 = 0; cos 180 = -1 -> F_s = -1233.70 N", kind="hand"),
    ],
)
def reciprocating_shaking_force(reciprocating_mass, crank_radius, rod_length, crank_speed, crank_angle):
    amp = reciprocating_mass * crank_radius * crank_speed ** 2
    th = math.radians(crank_angle)
    c1 = 0.0 if crank_angle % 180.0 == 90.0 else math.cos(th)
    c2 = 0.0 if (2 * crank_angle) % 180.0 == 90.0 else math.cos(2 * th)
    fp = amp * c1
    fs = amp * crank_radius / rod_length * c2
    return {"primary_force": fp, "secondary_force": fs, "total_force": fp + fs, "primary_amplitude": amp,
            "secondary_amplitude": amp * crank_radius / rod_length}
