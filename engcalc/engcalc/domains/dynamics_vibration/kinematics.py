"""Kinematics of particles: constant (linear and angular) acceleration, free fall, projectiles, circular motion."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R
from ._num import first_nonneg_root, g_input


# ------------------------------------------------------------------------------------------------------------
# shared constant-acceleration solver (5 variables, any 3 given)
# ------------------------------------------------------------------------------------------------------------
def _suvat(s, v0, v, a, t, names=("s", "v0", "v", "a", "t")):
    """Solve s = v0 t + a t^2/2, v = v0 + a t for the two missing variables. Returns (dict, warnings)."""
    ns, nv0, nv, na, nt = names
    w: list[str] = []
    missing = {k for k, x in zip(names, (s, v0, v, a, t)) if x is None}

    def need_t_positive():
        if t <= 0.0:
            raise RangeError(f"{nt} must be > 0 when {' and '.join(sorted(missing))} are unknown",
                             fix=f"give a positive time {nt}", field=nt)

    if missing == {nv, ns}:
        v = v0 + a * t
        s = v0 * t + 0.5 * a * t * t
    elif missing == {nv, nt}:
        t = first_nonneg_root(0.5 * a, v0, -s)
        if t is None:
            raise RangeError(f"the displacement {ns} = {s:g} is never reached with {nv0} = {v0:g} and "
                             f"{na} = {a:g}", fix=f"check the signs of {ns}, {nv0} and {na}", field=ns)
        v = v0 + a * t
        disc = v0 * v0 + 2.0 * a * s
        if a != 0.0 and disc > 0.0:
            t2 = (-v0 + math.copysign(math.sqrt(disc), a)) / a
            t1 = (-v0 - math.copysign(math.sqrt(disc), a)) / a
            later = max(t1, t2)
            if later > t + 1e-12 and min(t1, t2) >= -1e-12:
                w.append(f"{ns} is reached twice (t = {min(t1, t2):.6g} and {later:.6g} in the time unit); the "
                         "first time is reported")
    elif missing == {nv, na}:
        need_t_positive()
        a = 2.0 * (s - v0 * t) / (t * t)
        v = 2.0 * s / t - v0
    elif missing == {nv0, ns}:
        v0 = v - a * t
        s = v * t - 0.5 * a * t * t
    elif missing == {nv0, nt}:
        # s = v t - a t^2 / 2  ->  (a/2) t^2 - v t + s = 0
        t = first_nonneg_root(0.5 * a, -v, s)
        if t is None:
            raise RangeError(f"no non-negative time gives {nv} = {v:g} after {ns} = {s:g} with {na} = {a:g}",
                             fix=f"check the signs of {ns}, {nv} and {na}", field=ns)
        v0 = v - a * t
        if a != 0.0 and v * v - 2.0 * a * s > 0.0:
            w.append(f"two initial velocities satisfy the data; the one with the shortest time "
                     f"({nv0} = {v0:.6g}) is reported")
    elif missing == {nv0, na}:
        need_t_positive()
        v0 = 2.0 * s / t - v
        a = 2.0 * (v * t - s) / (t * t)
    elif missing == {nt, ns}:
        if a == 0.0:
            raise RangeError(f"with {na} = 0 the time and displacement are undetermined",
                             fix=f"give {nt} or {ns} instead of one of the velocities", field=na)
        t = (v - v0) / a
        if t < 0.0:
            raise RangeError(f"{nv} = {v:g} cannot be reached from {nv0} = {v0:g} with {na} = {a:g} "
                             "(it would need negative time)", fix=f"check the sign of {na}", field=na)
        s = (v * v - v0 * v0) / (2.0 * a)
    elif missing == {nt, na}:
        if v0 + v == 0.0:
            raise RangeError(f"{nv0} + {nv} = 0: the time is undetermined from these data",
                             fix=f"give {nt} or {na} instead", field=nv)
        t = 2.0 * s / (v0 + v)
        if t < 0.0:
            raise RangeError(f"the data imply a negative time ({nt} = {t:g})",
                             fix=f"check the signs of {ns}, {nv0} and {nv}", field=ns)
        if t == 0.0:
            raise RangeError(f"{ns} = 0 with {nv0} + {nv} != 0 implies zero time; {na} is undetermined",
                             fix=f"give {nt} or {na} instead", field=ns)
        a = (v - v0) / t
    elif missing == {ns, na}:
        need_t_positive()
        a = (v - v0) / t
        s = 0.5 * (v0 + v) * t
    elif missing == {nv0, nv}:
        need_t_positive()
        v0 = s / t - 0.5 * a * t
        v = s / t + 0.5 * a * t
    else:  # pragma: no cover - guarded by Constraint.exactly
        raise RangeError("give exactly three of the five quantities")
    return {"s": s, "v0": v0, "v": v, "a": a, "t": t}, w


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="linear_motion_constant_acceleration",
    title="Constant-acceleration motion (SUVAT): give any 3 of s, v0, v, a, t",
    description="Straight-line motion with constant acceleration. Give any three of displacement s, initial "
                "velocity v0, final velocity v, acceleration a and time t; the other two are calculated "
                "(v = v0 + a t, s = v0 t + a t^2/2, v^2 = v0^2 + 2 a s). Use negative values for opposite "
                "directions (e.g. braking a < 0, upward throw with a = -9.80665 m/s^2).",
    inputs=[
        Input("s", "m", "displacement (signed) during the time t", optional=True),
        Input("v0", "m/s", "initial velocity (signed)", optional=True, aliases=("u", "initial_velocity")),
        Input("v", "m/s", "final velocity (signed)", optional=True, aliases=("final_velocity",)),
        Input("a", "m/s^2", "constant acceleration (signed; deceleration is negative)", optional=True,
              aliases=("acceleration",)),
        Input("t", "s", "elapsed time", optional=True, min=0, aliases=("time",)),
    ],
    outputs=[Output("s", "m", "displacement"), Output("v0", "m/s", "initial velocity"),
             Output("v", "m/s", "final velocity"), Output("a", "m/s^2", "acceleration"),
             Output("t", "s", "elapsed time")],
    formula=["v = v0 + a t", "s = v0 t + a t^2 / 2", "v^2 = v0^2 + 2 a s", "s = (v0 + v) t / 2",
             "s = v t - a t^2 / 2"],
    assumptions=["acceleration is constant over the interval", "straight-line (1-D) motion",
                 "when a quadratic has two valid roots the earliest non-negative time is reported"],
    citations=[R.C_SUVAT, R.C_SUVAT_SJ],
    confidence="high",
    constraints=[Constraint.exactly(3, ["s", "v0", "v", "a", "t"])],
    tags=["kinematics", "suvat", "constant acceleration", "displacement", "velocity", "time", "braking",
          "stopping distance", "uniform acceleration", "equations of motion"],
    golden=[
        Golden({"v0": "63 m/s", "v": "0 m/s", "t": "2.0 s"}, {"s": 63.0}, rel_tol=1e-9,
               source="Serway & Jewett 9e Example 2.7 'Carrier Landing' (63 m/s to rest in 2.0 s): stopping "
                      "distance x_f = 63 m", kind="published"),
        Golden({"v0": "63 m/s", "v": "0 m/s", "t": "2.0 s"}, {"a": -31.5}, rel_tol=1e-12,
               source="hand, inputs of Serway & Jewett 9e Example 2.7: a = (0 - 63)/2.0 = -31.5 m/s^2 (unrounded "
                      "value computed from the example's inputs)", kind="hand"),
        Golden({"v0": "20.0 m/s", "a": "-9.80 m/s^2", "t": "5.00 s"}, {"v": -29.0, "s": -22.5}, rel_tol=1e-9,
               source="Serway & Jewett 9e Example 2.10 (stone thrown up at 20.0 m/s): at t = 5.00 s, "
                      "v = -29.0 m/s and y = -22.5 m", kind="published"),
        Golden({"v0": "20.0 m/s", "a": "-9.80 m/s^2", "v": "0 m/s"}, {"t": 2.04, "s": 20.4}, rel_tol=3e-3,
               source="Serway & Jewett 9e Example 2.10: time to maximum height t = 2.04 s, maximum height "
                      "20.4 m", kind="published"),
        Golden({"v0": "20 m/s", "a": "-9.8 m/s^2", "s": "-22.5 m"}, {"t": 5.0, "v": -29.0}, rel_tol=1e-9,
               source="hand: 4.9 t^2 - 20 t - 22.5 = 0 -> t = (20 + sqrt(400 + 441))/9.8 = 49/9.8 = 5.0 s; "
                      "v = 20 - 9.8*5 = -29 m/s", kind="hand"),
        Golden({"v": "10 m/s", "a": "2 m/s^2", "s": "21 m"}, {"t": 3.0, "v0": 4.0}, rel_tol=1e-9,
               source="hand: t^2 - 10 t + 21 = 0 -> t = 3 s (first root) -> v0 = 10 - 2*3 = 4 m/s",
               kind="hand"),
        Golden({"s": "100 m", "t": "10 s", "a": "1 m/s^2"}, {"v0": 5.0, "v": 15.0}, rel_tol=1e-9,
               source="hand: v0 = s/t - a t/2 = 10 - 5 = 5 m/s; v = 10 + 5 = 15 m/s", kind="hand"),
        Golden({"v0": "10 m/s", "v": "20 m/s", "a": "-1 m/s^2"}, raises="RangeError",
               source="speeding up with negative acceleration needs negative time -> refused", kind="hand"),
        Golden({"v0": "10 m/s", "v": "20 m/s"}, raises="InputError",
               source="only two of five quantities given -> refused", kind="hand"),
    ],
)
def linear_motion_constant_acceleration(s, v0, v, a, t):
    res, w = _suvat(s, v0, v, a, t)
    res["_warnings"] = w
    return res


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rotational_motion_constant_acceleration",
    title="Constant angular acceleration: give any 3 of theta, omega0, omega, alpha, t",
    description="Rotation about a fixed axis with constant angular acceleration (spin-up, braking of a wheel, "
                "motor ramp). Give any three of angle turned theta, initial angular speed omega0, final angular "
                "speed omega, angular acceleration alpha and time t; the other two are calculated. Angles may be "
                "given in rad, deg or rev and speeds in rad/s or rpm.",
    inputs=[
        Input("theta", "rad", "angle turned during t (signed; e.g. '250 rev')", optional=True,
              aliases=("angle",)),
        Input("omega0", "rad/s", "initial angular speed (e.g. '3000 rpm')", optional=True),
        Input("omega", "rad/s", "final angular speed", optional=True),
        Input("alpha", "rad/s^2", "constant angular acceleration (negative when slowing)", optional=True),
        Input("t", "s", "elapsed time", optional=True, min=0, aliases=("time",)),
    ],
    outputs=[Output("theta", "rad", "angle turned"), Output("revolutions", "rev", "angle turned in revolutions"),
             Output("omega0", "rad/s", "initial angular speed"), Output("omega", "rad/s", "final angular speed"),
             Output("omega_rpm", "rpm", "final angular speed in rpm"),
             Output("alpha", "rad/s^2", "angular acceleration"), Output("t", "s", "elapsed time")],
    formula=["omega = omega0 + alpha t", "theta = omega0 t + alpha t^2 / 2", "omega^2 = omega0^2 + 2 alpha theta",
             "theta = (omega0 + omega) t / 2"],
    assumptions=["angular acceleration is constant", "rotation about a fixed axis",
                 "when two roots are valid the earliest non-negative time is reported"],
    citations=[R.C_ROTKIN],
    confidence="high",
    constraints=[Constraint.exactly(3, ["theta", "omega0", "omega", "alpha", "t"])],
    tags=["rotation", "angular acceleration", "spin up", "spin down", "rpm", "revolutions", "flywheel",
          "motor ramp", "angular velocity", "braking wheel"],
    golden=[
        Golden({"omega0": "0 rad/s", "alpha": "2 rad/s^2", "t": "5 s"}, {"omega": 10.0, "theta": 25.0},
               rel_tol=1e-12, source="hand: omega = 0 + 2*5 = 10 rad/s; theta = 0.5*2*25 = 25 rad", kind="hand"),
        Golden({"omega0": "3000 rpm", "omega": "0 rpm", "t": "10 s"},
               {"alpha": -31.41592653589793, "revolutions": 250.0}, rel_tol=1e-9,
               source="hand: 3000 rpm = 314.159 rad/s; alpha = -314.159/10 = -31.4159 rad/s^2; "
                      "theta = (314.159 + 0)/2*10 = 1570.8 rad = 250 rev", kind="hand"),
        Golden({"omega0": "0 rpm", "theta": "100 rev", "omega": "600 rpm"},
               {"t": 20.0, "alpha": 3.141592653589793}, rel_tol=1e-9,
               source="hand: 100 rev = 628.319 rad, 600 rpm = 62.8319 rad/s; t = 2 theta/(omega0 + omega) = "
                      "1256.64/62.8319 = 20 s; alpha = omega^2/(2 theta) = 3947.84/1256.64 = 3.14159 rad/s^2",
               kind="hand"),
    ],
)
def rotational_motion_constant_acceleration(theta, omega0, omega, alpha, t):
    res, w = _suvat(theta, omega0, omega, alpha, t, names=("theta", "omega0", "omega", "alpha", "t"))
    return {"theta": res["s"], "revolutions": res["s"] / (2.0 * math.pi), "omega0": res["v0"],
            "omega": res["v"], "omega_rpm": res["v"] * 60.0 / (2.0 * math.pi), "alpha": res["a"],
            "t": res["t"], "_warnings": w}
