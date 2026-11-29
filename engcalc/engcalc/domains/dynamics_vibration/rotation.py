"""Rigid-body rotation: torque, tau = I alpha, rotational energy and power, flywheels, angular momentum,
gyroscopic precession, spin-up time, rolling bodies, centripetal force."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R
from ._num import g_input

_TWO_PI = 2.0 * math.pi


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="torque_from_force",
    title="Torque (moment) of a force on a lever arm tau = r F sin(angle)",
    description="Torque about an axis produced by a force F applied at distance r from the axis, at an angle "
                "between the lever arm and the force (90 deg = perpendicular, maximum torque).",
    inputs=[Input("force", "N", "force magnitude", min=0, aliases=("f",)),
            Input("lever_arm", "m", "distance from the axis to the point of application", min=0,
                  aliases=("r", "radius", "arm")),
            Input("angle", "deg", "angle between the lever arm and the force", default=90.0, min=0, max=180,
                  default_note="90 deg = force perpendicular to the arm")],
    outputs=[Output("torque", "N*m", "torque about the axis")],
    formula=["tau = r F sin(phi)"],
    assumptions=["force and lever arm in a plane perpendicular to the axis"],
    citations=[R.C_TORQUE],
    confidence="high",
    tags=["torque", "moment", "lever", "wrench", "force", "arm", "n*m"],
    golden=[
        Golden({"force": "10 N", "lever_arm": "0.5 m"}, {"torque": 5.0}, rel_tol=1e-12,
               source="hand: tau = 0.5*10*sin90 = 5 N*m", kind="hand"),
        Golden({"force": "10 N", "lever_arm": "0.5 m", "angle": "30 deg"}, {"torque": 2.5}, rel_tol=1e-12,
               source="hand: tau = 0.5*10*sin30 = 2.5 N*m", kind="hand"),
        Golden({"force": "20 lbf", "lever_arm": "1 ft"}, {"torque": 27.11635896662801}, rel_tol=1e-9,
               source="hand: 20 lbf = 20*4.4482216 = 88.964432 N; 1 ft = 0.3048 m; tau = 88.964432*0.3048 = 27.116359 N*m", kind="hand"),
    ],
)
def torque_from_force(force, lever_arm, angle):
    s = 1.0 if angle == 90.0 else (0.0 if angle in (0.0, 180.0) else math.sin(math.radians(angle)))
    return {"torque": force * lever_arm * s}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rotational_newton_second_law",
    title="Rotational Newton's law tau = I alpha (give any two of torque, inertia, angular accel.)",
    description="Net torque, mass moment of inertia and angular acceleration about a fixed axis: give any two, "
                "the third is calculated.",
    inputs=[Input("torque", "N*m", "net torque about the axis", optional=True, aliases=("tau",)),
            Input("inertia", "kg*m^2", "mass moment of inertia about the axis", optional=True, gt=0,
                  aliases=("i", "j")),
            Input("alpha", "rad/s^2", "angular acceleration", optional=True,
                  aliases=("angular_acceleration",))],
    outputs=[Output("torque", "N*m", "net torque"), Output("inertia", "kg*m^2", "moment of inertia"),
             Output("alpha", "rad/s^2", "angular acceleration")],
    formula=["tau = I alpha"],
    assumptions=["rigid body rotating about a fixed axis (or about its centre of mass)"],
    citations=[R.C_ROTNEWTON],
    confidence="high",
    constraints=[Constraint.exactly(2, ["torque", "inertia", "alpha"])],
    tags=["torque", "moment of inertia", "angular acceleration", "rotation", "motor", "tau = i alpha"],
    golden=[
        Golden({"torque": "12 N*m", "inertia": "4 kg*m^2"}, {"alpha": 3.0}, rel_tol=1e-12,
               source="hand: alpha = 12/4 = 3 rad/s^2", kind="hand"),
        Golden({"inertia": "0.002 kg*m^2", "alpha": "500 rad/s^2"}, {"torque": 1.0}, rel_tol=1e-12,
               source="hand: tau = 0.002*500 = 1 N*m", kind="hand"),
    ],
)
def rotational_newton_second_law(torque, inertia, alpha):
    if torque is None:
        torque = inertia * alpha
    elif alpha is None:
        alpha = torque / inertia
    else:
        if alpha == 0.0:
            raise ZeroDivisionError
        inertia = torque / alpha
        if inertia <= 0.0:
            raise RangeError("torque and angular acceleration have opposite signs", fix="check the signs",
                             field="torque")
    return {"torque": torque, "inertia": inertia, "alpha": alpha}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rotational_kinetic_energy",
    title="Rotational kinetic energy E = I omega^2 / 2 (give any two of energy, inertia, speed)",
    description="Kinetic energy stored in a spinning rigid body (flywheel, rotor, wheel). Give any two of "
                "energy, moment of inertia and angular speed (rad/s or rpm).",
    inputs=[Input("energy", "J", "rotational kinetic energy", optional=True, min=0, aliases=("ke",)),
            Input("inertia", "kg*m^2", "mass moment of inertia about the spin axis", optional=True, gt=0,
                  aliases=("i", "j")),
            Input("omega", "rad/s", "angular speed (e.g. '3000 rpm')", optional=True, min=0,
                  aliases=("rpm", "speed"))],
    outputs=[Output("energy", "J", "rotational kinetic energy"), Output("inertia", "kg*m^2", "moment of inertia"),
             Output("omega", "rad/s", "angular speed"), Output("rpm", "rpm", "angular speed in rpm")],
    formula=["E = I omega^2 / 2"],
    assumptions=["rigid body spinning about a fixed axis"],
    citations=[R.C_ROTKE],
    confidence="high",
    constraints=[Constraint.exactly(2, ["energy", "inertia", "omega"])],
    tags=["rotational energy", "flywheel", "kinetic energy", "spinning", "rotor", "rpm", "energy storage"],
    golden=[
        Golden({"inertia": "0.5 kg*m^2", "omega": "10 rad/s"}, {"energy": 25.0}, rel_tol=1e-12,
               source="hand: E = 0.5*0.5*100 = 25 J", kind="hand"),
        Golden({"inertia": "1 kg*m^2", "omega": "3000 rpm"}, {"energy": 49348.02200544679}, rel_tol=1e-9,
               source="hand: 3000 rpm = 314.159 rad/s; E = 0.5*1*314.159^2 = 49348.02 J", kind="hand"),
        Golden({"energy": "25 J", "inertia": "0.5 kg*m^2"}, {"omega": 10.0}, rel_tol=1e-12,
               source="hand: omega = sqrt(2*25/0.5) = 10 rad/s", kind="hand"),
    ],
)
def rotational_kinetic_energy(energy, inertia, omega):
    if energy is None:
        energy = 0.5 * inertia * omega * omega
    elif omega is None:
        omega = math.sqrt(2.0 * energy / inertia)
    else:
        if omega == 0.0:
            raise ZeroDivisionError
        inertia = 2.0 * energy / (omega * omega)
        if inertia <= 0.0:
            raise RangeError("zero energy at non-zero speed implies zero inertia", fix="check the inputs",
                             field="energy")
    return {"energy": energy, "inertia": inertia, "omega": omega, "rpm": omega * 60.0 / _TWO_PI}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="flywheel_sizing",
    title="Flywheel sizing from energy fluctuation and coefficient of speed fluctuation",
    description="Moment of inertia a flywheel needs so that an energy fluctuation dE per cycle (from a press, "
                "engine or pump) keeps the speed within the coefficient of speed fluctuation Cs = (w_max - "
                "w_min) / w_mean. Also returns the speed band and the energy stored at mean speed.",
    inputs=[Input("energy_fluctuation", "J", "energy delivered/absorbed between max and min speed per cycle",
                  gt=0, aliases=("delta_e",)),
            Input("mean_speed", "rad/s", "mean operating speed (e.g. '1200 rpm')", gt=0, aliases=("omega", "rpm")),
            Input("cs", "1", "coefficient of speed fluctuation (w_max - w_min) / w_mean", gt=0, max=0.5,
                  soft_max=0.2, soft_note="typical machinery uses Cs of about 0.002-0.2",
                  range_note="the linearised flywheel equation is only accurate for small Cs")],
    outputs=[Output("inertia", "kg*m^2", "required flywheel moment of inertia"),
             Output("omega_max", "rad/s", "maximum speed w_mean (1 + Cs/2)"),
             Output("omega_min", "rad/s", "minimum speed w_mean (1 - Cs/2)"),
             Output("energy_at_mean_speed", "J", "kinetic energy at mean speed, I w^2 / 2")],
    formula=["Cs = (w_max - w_min) / w_mean, w_mean = (w_max + w_min) / 2", "dE = Cs I w_mean^2",
             "I = dE / (Cs w_mean^2)"],
    assumptions=["rigid flywheel", "w_mean is the arithmetic mean of the extreme speeds",
                 "inertia of the rest of the drive is included in I (or neglected)"],
    citations=[R.C_FLYWHEEL],
    confidence="high",
    tags=["flywheel", "speed fluctuation", "energy storage", "press", "engine", "inertia sizing",
          "coefficient of fluctuation"],
    golden=[
        Golden({"energy_fluctuation": "1000 J", "mean_speed": "1200 rpm", "cs": 0.02},
               {"inertia": 3.1662869888230554, "omega_max": 126.92034320502765, "omega_min": 124.4070690821558,
                "energy_at_mean_speed": 25000.0}, rel_tol=1e-9,
               source="hand: w = 1200*2 pi/60 = 125.6637 rad/s; I = 1000/(0.02*15791.37) = 3.166287 kg*m^2; "
                      "w_max = 1.01 w = 126.9203; E = dE/(2 Cs) = 25000 J", kind="hand"),
        Golden({"energy_fluctuation": "200 J", "mean_speed": "100 rad/s", "cs": 0.1}, {"inertia": 0.2},
               rel_tol=1e-12, source="hand: I = 200/(0.1*100^2) = 0.2 kg*m^2", kind="hand"),
    ],
)
def flywheel_sizing(energy_fluctuation, mean_speed, cs):
    i = energy_fluctuation / (cs * mean_speed * mean_speed)
    return {"inertia": i, "omega_max": mean_speed * (1 + cs / 2), "omega_min": mean_speed * (1 - cs / 2),
            "energy_at_mean_speed": 0.5 * i * mean_speed * mean_speed}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="angular_momentum_conservation",
    title="Conservation of angular momentum: new spin speed when inertia changes (I1 w1 = I2 w2)",
    description="A body (or system) changes its moment of inertia with no external torque (skater pulling in "
                "arms, a reaction-wheel transfer, a clutch engaging a second rotor): new angular speed and the "
                "change of rotational kinetic energy.",
    inputs=[Input("inertia_initial", "kg*m^2", "moment of inertia before", gt=0, aliases=("i1",)),
            Input("omega_initial", "rad/s", "angular speed before (signed)", aliases=("w1",)),
            Input("inertia_final", "kg*m^2", "moment of inertia after", gt=0, aliases=("i2",))],
    outputs=[Output("omega_final", "rad/s", "angular speed after"),
             Output("angular_momentum", "kg*m^2/s", "conserved angular momentum I w"),
             Output("energy_initial", "J", "kinetic energy before"), Output("energy_final", "J", "kinetic energy after"),
             Output("energy_change", "J", "kinetic energy after minus before")],
    formula=["L = I1 w1 = I2 w2", "w2 = I1 w1 / I2", "E = I w^2 / 2"],
    assumptions=["no external torque about the axis", "rotation about a common fixed axis"],
    citations=[R.C_ANGMOM],
    confidence="high",
    tags=["angular momentum", "conservation", "spin", "skater", "clutch", "reaction wheel", "rotation"],
    golden=[
        Golden({"inertia_initial": "4 kg*m^2", "omega_initial": "1 rev/s", "inertia_final": "1 kg*m^2"},
               {"omega_final": 25.132741228718345, "energy_initial": 78.95683520871486,
                "energy_final": 315.82734083485946, "energy_change": 236.8705056261446}, rel_tol=1e-9,
               source="hand: w2 = 4*2 pi/1 = 8 pi = 25.13274 rad/s; E1 = 0.5*4*(2 pi)^2 = 78.95684 J; "
                      "E2 = 0.5*1*(8 pi)^2 = 315.8273 J", kind="hand"),
        Golden({"inertia_initial": "2 kg*m^2", "omega_initial": "30 rad/s", "inertia_final": "3 kg*m^2"},
               {"omega_final": 20.0, "angular_momentum": 60.0, "energy_change": -300.0}, rel_tol=1e-12,
               source="hand: w2 = 60/3 = 20 rad/s; E1 = 900 J, E2 = 600 J -> change -300 J", kind="hand"),
    ],
)
def angular_momentum_conservation(inertia_initial, omega_initial, inertia_final):
    lmom = inertia_initial * omega_initial
    w2 = lmom / inertia_final
    e1 = 0.5 * inertia_initial * omega_initial ** 2
    e2 = 0.5 * inertia_final * w2 ** 2
    return {"omega_final": w2, "angular_momentum": lmom, "energy_initial": e1, "energy_final": e2,
            "energy_change": e2 - e1}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="gyroscopic_precession",
    title="Gyroscope: precession rate from torque, or gyroscopic torque from precession rate",
    description="Steady precession of a fast-spinning rotor: precession rate Omega = tau / (I w_spin), or the "
                "gyroscopic moment tau = I w_spin Omega needed to turn the spin axis at rate Omega (e.g. a "
                "spinning wheel or propeller being yawed). Give exactly one of torque and precession rate.",
    inputs=[Input("spin_inertia", "kg*m^2", "moment of inertia about the spin axis", gt=0, aliases=("i",)),
            Input("spin_speed", "rad/s", "spin angular speed (e.g. '6000 rpm')", gt=0, aliases=("omega", "rpm")),
            Input("torque", "N*m", "torque applied perpendicular to the spin axis (e.g. m g r)", optional=True,
                  min=0),
            Input("precession_rate", "rad/s", "precession angular speed of the spin axis", optional=True, min=0)],
    outputs=[Output("precession_rate", "rad/s", "precession angular speed"),
             Output("torque", "N*m", "gyroscopic torque"),
             Output("spin_angular_momentum", "kg*m^2/s", "spin angular momentum I w")],
    formula=["Omega = tau / (I w)", "tau = I w Omega"],
    assumptions=["fast spin: spin angular momentum dominates (Omega << w)", "steady precession, no nutation"],
    citations=[R.C_PRECESS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["torque", "precession_rate"])],
    tags=["gyroscope", "precession", "gyroscopic torque", "gyroscopic moment", "spin", "reaction wheel",
          "flywheel", "propeller"],
    golden=[
        Golden({"spin_inertia": "0.01 kg*m^2", "spin_speed": "100 rad/s", "torque": "0.5 N*m"},
               {"precession_rate": 0.5, "spin_angular_momentum": 1.0}, rel_tol=1e-12,
               source="hand: L = 0.01*100 = 1 kg*m^2/s; Omega = 0.5/1 = 0.5 rad/s", kind="hand"),
        Golden({"spin_inertia": "1.5e-4 kg*m^2", "spin_speed": "2000 rpm", "torque": "0.0588399 N*m"},
               {"precession_rate": 1.8729321872065627}, rel_tol=1e-9,
               source="hand: tau = 0.15 kg*9.80665*0.04 m = 0.0588399 N*m; w = 209.4395 rad/s; Omega = "
                      "0.0588399/(1.5e-4*209.4395) = 1.872932 rad/s", kind="hand"),
    ],
)
def gyroscopic_precession(spin_inertia, spin_speed, torque, precession_rate):
    lmom = spin_inertia * spin_speed
    if torque is None:
        torque = lmom * precession_rate
    else:
        precession_rate = torque / lmom
    w = []
    if precession_rate > 0.1 * spin_speed:
        w.append("precession rate is not small compared with the spin speed: the fast-top approximation is poor")
    return {"precession_rate": precession_rate, "torque": torque, "spin_angular_momentum": lmom, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="spin_up_time",
    title="Spin-up (or braking) time, angle and energy for a constant motor torque",
    description="Time for a constant drive torque (minus a constant friction/load torque) to accelerate a "
                "rotor of inertia I from omega0 to a target speed; also the angle turned, the kinetic energy "
                "change and the work done by the drive and by friction. Both speeds are >= 0 (one direction of "
                "rotation), so friction always resists: net torque = drive - friction whether speeding up or "
                "slowing down. Coast-down: drive_torque = 0 with friction > 0 and a lower target. Braking: give "
                "the brake as a negative drive_torque (friction adds to it).",
    inputs=[Input("inertia", "kg*m^2", "total inertia on the shaft (motor + load reflected to the shaft)", gt=0,
                  aliases=("i", "j")),
            Input("drive_torque", "N*m", "constant torque from the motor (positive = in the direction of "
                                         "rotation) or a brake (negative); 0 for a free coast-down",
                  aliases=("torque",)),
            Input("friction_torque", "N*m", "constant resisting torque magnitude (friction, load); always opposes "
                                            "the rotation", default=0.0, min=0,
                  default_note="0 = no resisting torque"),
            Input("target_speed", "rad/s", "final angular speed (e.g. '3000 rpm')", min=0, aliases=("omega",)),
            Input("initial_speed", "rad/s", "initial angular speed", default=0.0, min=0,
                  default_note="0 = start from rest")],
    outputs=[Output("time", "s", "time to reach the target speed"),
             Output("angular_acceleration", "rad/s^2", "angular acceleration (tau - tau_f) / I"),
             Output("angle", "rad", "angle turned during the ramp"),
             Output("revolutions", "rev", "revolutions turned during the ramp"),
             Output("kinetic_energy_change", "J", "change of rotor kinetic energy"),
             Output("drive_work", "J", "work done by the drive torque tau * angle (negative for a brake)"),
             Output("friction_work", "J", "work done by the friction torque -tau_f * angle (always <= 0); "
                                          "drive_work + friction_work = kinetic_energy_change")],
    formula=["alpha = (tau - tau_f) / I  (both speeds >= 0, so friction always opposes the rotation)",
             "t = (w - w0) / alpha", "theta = (w0 + w) t / 2",
             "dE = I (w^2 - w0^2) / 2", "W_drive = tau theta", "W_friction = -tau_f theta",
             "W_drive + W_friction = dE (work-energy theorem for rotation)"],
    assumptions=["constant torques (no motor torque-speed droop)", "rigid shaft",
                 "rotation in one direction only (speeds >= 0, constant alpha so the speed never reverses "
                 "during the ramp); Coulomb friction of constant magnitude opposing the rotation"],
    citations=[R.C_ROTNEWTON, R.C_ROTKIN, R.C_ROTWORK],
    confidence="high",
    tags=["spin up", "acceleration time", "motor", "ramp", "braking", "flywheel", "rotor", "inertia",
          "time to speed"],
    golden=[
        Golden({"inertia": "0.002 kg*m^2", "drive_torque": "0.1 N*m", "friction_torque": "0.02 N*m",
                "target_speed": "3000 rpm"},
               {"time": 7.853981633974483, "angular_acceleration": 40.0, "revolutions": 196.34954084936209,
                "kinetic_energy_change": 98.69604401089359, "drive_work": 123.37005501361698}, rel_tol=1e-9,
               source="hand: alpha = 0.08/0.002 = 40 rad/s^2; t = 314.159/40 = 7.85398 s; theta = 0.5*314.159*"
                      "7.85398 = 1233.70 rad = 196.350 rev; dE = 0.5*0.002*314.159^2 = 98.696 J; W = 0.1*1233.70 = "
                      "123.370 J", kind="hand"),
        Golden({"inertia": "2 kg*m^2", "drive_torque": "-10 N*m", "target_speed": "0 rad/s",
                "initial_speed": "50 rad/s"},
               {"time": 10.0, "angle": 250.0, "kinetic_energy_change": -2500.0, "drive_work": -2500.0,
                "friction_work": 0.0}, rel_tol=1e-12,
               source="hand: braking alpha = -10/2 = -5 rad/s^2; t = 50/5 = 10 s; theta = 25*10 = 250 rad; "
                      "dE = -0.5*2*2500 = -2500 J = W_drive = -10*250", kind="hand"),
        Golden({"inertia": "2 kg*m^2", "drive_torque": "0 N*m", "friction_torque": "2 N*m",
                "target_speed": "0 rad/s", "initial_speed": "50 rad/s"},
               {"time": 50.0, "angular_acceleration": -1.0, "angle": 1250.0, "kinetic_energy_change": -2500.0,
                "drive_work": 0.0, "friction_work": -2500.0}, rel_tol=1e-12,
               source="hand (coast-down, friction opposes rotation): alpha = (0 - 2)/2 = -1 rad/s^2; t = 50/1 = 50 s; "
                      "theta = (50 + 0)/2*50 = 1250 rad; dE = -0.5*2*50^2 = -2500 J = W_friction = -2*1250",
               kind="hand"),
        Golden({"inertia": "2 kg*m^2", "drive_torque": "-10 N*m", "friction_torque": "2 N*m",
                "target_speed": "0 rad/s", "initial_speed": "50 rad/s"},
               {"time": 8.333333333333334, "angular_acceleration": -6.0, "angle": 208.33333333333334,
                "kinetic_energy_change": -2500.0, "drive_work": -2083.3333333333335,
                "friction_work": -416.6666666666667}, rel_tol=1e-12,
               source="hand (brake plus friction): alpha = (-10 - 2)/2 = -6 rad/s^2; t = 50/6 = 8.33333 s; theta = "
                      "25*8.33333 = 208.333 rad; W_drive = -10*208.333 = -2083.33 J; W_friction = -2*208.333 = "
                      "-416.667 J; sum = -2500 J = dE = -0.5*2*50^2", kind="hand"),
        Golden({"inertia": "2 kg*m^2", "drive_torque": "1 N*m", "friction_torque": "2 N*m",
                "target_speed": "40 rad/s", "initial_speed": "50 rad/s"},
               {"time": 20.0, "angular_acceleration": -0.5, "angle": 900.0, "kinetic_energy_change": -900.0},
               rel_tol=1e-12,
               source="hand (drive below friction, slowing): alpha = (1 - 2)/2 = -0.5 rad/s^2; t = (40 - 50)/(-0.5) = "
                      "20 s; theta = 45*20 = 900 rad; dE = 0.5*2*(1600 - 2500) = -900 J = (1 - 2)*900", kind="hand"),
        Golden({"inertia": "1 kg*m^2", "drive_torque": "1 N*m", "friction_torque": "2 N*m",
                "target_speed": "10 rad/s"}, raises="RangeError",
               source="friction exceeds the drive torque: the target is never reached -> refused", kind="hand"),
        Golden({"inertia": "2 kg*m^2", "drive_torque": "3 N*m", "friction_torque": "2 N*m",
                "target_speed": "40 rad/s", "initial_speed": "50 rad/s"}, raises="RangeError",
               source="drive exceeds friction (net +1 N*m) so the rotor speeds up and never slows to the lower "
                      "target -> refused", kind="hand"),
    ],
)
def spin_up_time(inertia, drive_torque, friction_torque, target_speed, initial_speed):
    dw = target_speed - initial_speed
    # Both speeds are >= 0 and alpha is constant, so the rotor turns one way throughout the ramp and friction
    # always opposes it: the net torque is drive - friction whether the rotor speeds up or slows down.
    net = drive_torque - friction_torque
    alpha = net / inertia
    if dw == 0.0:
        t = 0.0
    elif alpha == 0.0 or (dw > 0) != (alpha > 0):
        if dw > 0:
            fix = "increase the drive torque above the friction torque"
        else:
            fix = ("to slow down, the drive torque must be below the friction torque: reduce it, set it to 0 for "
                   "a coast-down, or give a brake as a negative drive_torque")
        raise RangeError(f"the net torque (drive - friction = {net:g} N*m) does not drive the speed towards the "
                         f"target", fix=fix, field="drive_torque")
    else:
        t = dw / alpha
    ang = 0.5 * (initial_speed + target_speed) * t
    return {"time": t, "angular_acceleration": alpha, "angle": ang, "revolutions": ang / _TWO_PI,
            "kinetic_energy_change": 0.5 * inertia * (target_speed ** 2 - initial_speed ** 2),
            "drive_work": drive_torque * ang, "friction_work": 0.0 - friction_torque * ang}


# ------------------------------------------------------------------------------------------------------------
_ROLL_SHAPES = {"solid_sphere": (0.4, "solid sphere, I = 2/5 m r^2"),
                "thin_spherical_shell": (2.0 / 3.0, "thin spherical shell, I = 2/3 m r^2"),
                "solid_cylinder": (0.5, "solid cylinder or disk, I = 1/2 m r^2"),
                "thin_hoop": (1.0, "thin hoop or thin-walled tube, I = m r^2")}


@calculator(
    id="rolling_on_incline",
    title="Body rolling without slipping down an incline: acceleration and friction needed",
    description="Acceleration of a wheel, ball, cylinder or hoop rolling without slipping down a slope, from "
                "its shape (or the inertia factor beta = I/(m r^2)), and the minimum static friction coefficient "
                "needed to prevent slipping.",
    inputs=[Input("angle", "deg", "incline angle from the horizontal", gt=0, lt=90),
            Input("shape", description="body shape (sets beta = I/(m r^2))", optional=True,
                  choices={k: v[1] for k, v in _ROLL_SHAPES.items()}),
            Input("inertia_factor", "1", "beta = I / (m r^2) for other bodies (wheel with tire, etc.)",
                  optional=True, min=0, max=1, range_note="a body with all mass at the rolling radius has "
                                                          "beta = 1; beta cannot exceed 1 for r = outer radius"),
            g_input()],
    outputs=[Output("acceleration", "m/s^2", "acceleration of the centre down the slope"),
             Output("inertia_factor_used", "1", "beta used"),
             Output("min_friction_coefficient", "1", "static friction needed to roll without slipping"),
             Output("fraction_of_sliding_acceleration", "1", "a / (g sin(theta)) = 1 / (1 + beta)")],
    formula=["a = g sin(theta) / (1 + beta), beta = I / (m r^2)", "mu_min = tan(theta) beta / (1 + beta)"],
    assumptions=["rolling without slipping", "rigid body and rigid slope, no rolling resistance"],
    citations=[R.C_ROLL, R.C_INERTIA_HRW],
    confidence="high",
    constraints=[Constraint.exactly(1, ["shape", "inertia_factor"])],
    tags=["rolling", "incline", "wheel", "ball", "cylinder", "hoop", "rolling without slipping", "ramp"],
    golden=[
        Golden({"angle": "30 deg", "shape": "solid_sphere"},
               {"acceleration": 3.502375, "min_friction_coefficient": 0.1649572197684645}, rel_tol=1e-9,
               source="hand: a = 9.80665*0.5/1.4 = (5/7)*4.903325 = 3.502375 m/s^2; mu = tan30*0.4/1.4 = 0.164957",
               kind="hand"),
        Golden({"angle": "30 deg", "shape": "thin hoop", "g": "9.8 m/s^2"},
               {"acceleration": 2.45, "min_friction_coefficient": 0.28867513459481287}, rel_tol=1e-9,
               source="hand: hoop beta = 1: a = 9.8*0.5/2 = 2.45 m/s^2; mu = tan30/2 = 0.288675", kind="hand"),
    ],
)
def rolling_on_incline(angle, shape, inertia_factor, g):
    beta = _ROLL_SHAPES[shape][0] if shape is not None else inertia_factor
    th = math.radians(angle)
    return {"acceleration": g * math.sin(th) / (1.0 + beta), "inertia_factor_used": beta,
            "min_friction_coefficient": math.tan(th) * beta / (1.0 + beta),
            "fraction_of_sliding_acceleration": 1.0 / (1.0 + beta)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="centripetal_force",
    title="Centripetal force on a mass moving in a circle F = m v^2 / r = m omega^2 r",
    description="Force needed to keep a mass on a circular path (or the radial load on a bearing / bolt holding "
                "a rotating mass). Give the tangential speed or the angular speed.",
    inputs=[Input("mass", "kg", "mass", gt=0, aliases=("m",)),
            Input("radius", "m", "radius of the circular path (to the mass's centre)", gt=0, aliases=("r",)),
            Input("speed", "m/s", "tangential speed", optional=True, min=0, aliases=("v",)),
            Input("omega", "rad/s", "angular speed (e.g. '10000 rpm')", optional=True, min=0, aliases=("rpm",))],
    outputs=[Output("force", "N", "centripetal force"), Output("acceleration", "m/s^2", "centripetal acceleration"),
             Output("acceleration_g", "gn", "centripetal acceleration in g")],
    formula=["F = m v^2 / r = m omega^2 r"],
    assumptions=["uniform circular motion", "mass treated as a point at radius r"],
    citations=[R.C_CENTRIP],
    confidence="high",
    constraints=[Constraint.exactly(1, ["speed", "omega"])],
    tags=["centripetal force", "centrifugal force", "rotating mass", "circular motion", "radial load", "rpm"],
    golden=[
        Golden({"mass": "1500 kg", "radius": "100 m", "speed": "25 m/s"},
               {"force": 9375.0, "acceleration": 6.25}, rel_tol=1e-12,
               source="hand: a = 625/100 = 6.25 m/s^2; F = 1500*6.25 = 9375 N", kind="hand"),
        Golden({"mass": "10 g", "radius": "50 mm", "omega": "10000 rpm"}, {"force": 548.3113556160754},
               rel_tol=1e-9, source="hand: w = 1047.198 rad/s; F = 0.01*0.05*1047.198^2 = 548.311 N", kind="hand"),
    ],
)
def centripetal_force(mass, radius, speed, omega):
    a = speed * speed / radius if speed is not None else omega * omega * radius
    from engcalc.core import constants
    return {"force": mass * a, "acceleration": a, "acceleration_g": a / constants.G0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="power_torque_speed",
    title="Shaft power P = torque x angular speed (give any two of power, torque, speed)",
    description="Mechanical power transmitted by a rotating shaft: give any two of power, torque and angular "
                "speed (rpm accepted); the third is calculated.",
    inputs=[Input("power", "W", "shaft power (e.g. '1 kW', '2 hp')", optional=True, aliases=("p",)),
            Input("torque", "N*m", "shaft torque (e.g. '3 N*m', '20 lbf*ft')", optional=True, aliases=("tau",)),
            Input("omega", "rad/s", "angular speed (e.g. '3000 rpm')", optional=True, aliases=("rpm", "speed"))],
    outputs=[Output("power", "W", "power"), Output("torque", "N*m", "torque"),
             Output("omega", "rad/s", "angular speed"), Output("rpm", "rpm", "angular speed in rpm")],
    formula=["P = tau omega"],
    assumptions=["steady rotation", "omega in rad/s (rpm is converted by the unit system)"],
    citations=[R.C_ROTPOWER],
    confidence="high",
    constraints=[Constraint.exactly(2, ["power", "torque", "omega"])],
    tags=["power", "torque", "rpm", "shaft power", "motor", "horsepower", "kw", "speed"],
    golden=[
        Golden({"power": "1 kW", "omega": "3000 rpm"}, {"torque": 3.1830988618379066}, rel_tol=1e-9,
               source="hand: tau = 1000/(3000*2 pi/60) = 1000/314.159 = 3.18310 N*m", kind="hand"),
        Golden({"torque": "10 N*m", "omega": "100 rad/s"}, {"power": 1000.0, "rpm": 954.9296585513721},
               rel_tol=1e-9, source="hand: P = 10*100 = 1000 W; 100 rad/s = 954.930 rpm", kind="hand"),
    ],
)
def power_torque_speed(power, torque, omega):
    if power is None:
        power = torque * omega
    elif torque is None:
        if omega == 0.0:
            raise ZeroDivisionError
        torque = power / omega
    else:
        if torque == 0.0:
            raise ZeroDivisionError
        omega = power / torque
    return {"power": power, "torque": torque, "omega": omega, "rpm": omega * 60.0 / _TWO_PI}
