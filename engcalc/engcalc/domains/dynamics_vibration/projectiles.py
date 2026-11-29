"""Free fall and drag-free projectile motion."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R
from ._num import g_input


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="free_fall",
    title="Free fall from rest: drop height <-> fall time and impact speed (no air drag)",
    description="Object dropped from rest in uniform gravity without air resistance. Give the drop height OR the "
                "fall time; returns the other plus the impact speed. For drop tests the impact speed feeds "
                "dynamics_vibration.drop_impact_shock and dynamics_vibration.impact_on_spring.",
    inputs=[Input("height", "m", "drop height (vertical distance fallen)", optional=True, gt=0),
            Input("time", "s", "fall time", optional=True, gt=0),
            g_input()],
    outputs=[Output("height", "m", "drop height"), Output("time", "s", "fall time"),
             Output("impact_speed", "m/s", "speed at the end of the fall")],
    formula=["h = g t^2 / 2", "t = sqrt(2 h / g)", "v = g t = sqrt(2 g h)"],
    assumptions=["released from rest", "no air drag (valid while v is far below terminal velocity)",
                 "uniform gravitational field"],
    citations=[R.C_FREEFALL, R.C_SUVAT],
    confidence="high",
    constraints=[Constraint.exactly(1, ["height", "time"])],
    tags=["free fall", "drop", "drop height", "drop test", "falling", "impact speed", "gravity", "fall time"],
    golden=[
        Golden({"height": "10 m"}, {"time": 1.4280869812290344, "impact_speed": 14.00474919446971}, rel_tol=1e-9,
               source="hand: t = sqrt(2*10/9.80665) = 1.428087 s; v = sqrt(2*9.80665*10) = 14.00475 m/s",
               kind="hand"),
        Golden({"time": "2 s"}, {"height": 19.6133, "impact_speed": 19.6133}, rel_tol=1e-9,
               source="hand: h = 0.5*9.80665*2^2 = 19.6133 m; v = 9.80665*2 = 19.6133 m/s", kind="hand"),
        Golden({"height": "20.4 m", "g": "9.80 m/s^2"}, {"impact_speed": 20.0}, rel_tol=1e-3,
               source="Serway & Jewett 9e Example 2.10: the stone falls from its 20.4 m apex back to the launch "
                      "level and has speed 20.0 m/s there", kind="published"),
        Golden({"height": "-1 m"}, raises="RangeError", source="negative drop height refused", kind="hand"),
    ],
)
def free_fall(height, time, g):
    if height is None:
        height = 0.5 * g * time * time
    else:
        time = math.sqrt(2.0 * height / g)
    return {"height": height, "time": time, "impact_speed": g * time}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="projectile_motion",
    title="Projectile: range, flight time, max height, impact speed/angle (launch height allowed)",
    description="Drag-free projectile launched at speed v0 and an angle above the horizontal from height h0 "
                "above the landing level (h0 = 0 for level ground, negative if the landing point is higher). "
                "Returns the horizontal range, time of flight, apex height, impact speed and impact angle.",
    inputs=[Input("v0", "m/s", "launch speed", gt=0),
            Input("angle", "deg", "launch angle above the horizontal (negative = thrown downward)",
                  min=-90, max=90),
            Input("h0", "m", "launch height above the landing level", default=0.0,
                  default_note="0 = launch and landing at the same level (level ground)"),
            g_input()],
    outputs=[Output("range", "m", "horizontal distance travelled until reaching the landing level"),
             Output("time_of_flight", "s", "time until reaching the landing level"),
             Output("apex_height", "m", "maximum height above the LANDING level"),
             Output("apex_rise", "m", "maximum rise above the LAUNCH point (0 for downward throws)"),
             Output("time_to_apex", "s", "time to reach the apex (0 for downward throws)"),
             Output("impact_speed", "m/s", "speed on reaching the landing level"),
             Output("impact_angle", "deg", "angle of the velocity below the horizontal at impact")],
    formula=["x = v0 cos(theta) t ; y = h0 + v0 sin(theta) t - g t^2 / 2",
             "t_flight = (v0 sin(theta) + sqrt(v0^2 sin^2(theta) + 2 g h0)) / g",
             "R = v0 cos(theta) t_flight  (= v0^2 sin(2 theta) / g when h0 = 0)",
             "H = h0 + v0^2 sin^2(theta) / (2 g)", "v_impact = sqrt(v0^2 + 2 g h0)"],
    assumptions=["no air drag", "uniform gravity", "flat landing level", "point mass (no spin or lift)"],
    citations=[R.C_PROJ, R.C_PROJ_SJ],
    confidence="high",
    tags=["projectile", "trajectory", "range", "time of flight", "max height", "ballistics", "throw", "launch",
          "cannon", "jump", "impact angle"],
    golden=[
        Golden({"v0": "11.0 m/s", "angle": "20.0 deg", "g": "9.80 m/s^2"},
               {"range": 7.94, "apex_height": 0.722}, rel_tol=7e-4,
               source="Serway & Jewett 9e Example 4.2 'The Long Jump' (11.0 m/s at 20.0 deg): R = 7.94 m (Eq. 4.13), "
                      "h_max = 0.722 m (Eq. 4.12); rel_tol = printed precision (3 s.f.)", kind="published"),
        Golden({"v0": "11.0 m/s", "angle": "20.0 deg", "g": "9.80 m/s^2"},
               {"time_to_apex": 0.3839001608757506, "range": 7.936459262456249,
                "apex_height": 0.7221587342500931}, rel_tol=1e-9,
               source="hand, inputs of Serway & Jewett 9e Example 4.2: t_apex = 11.0 sin(20 deg)/9.80 = "
                      "3.762222/9.80 = 0.383900 s (not printed in the book); R = 121 sin(40 deg)/9.80 = 7.936459 m; "
                      "h = 121 sin^2(20 deg)/19.6 = 0.722159 m", kind="hand"),
        Golden({"v0": "20.0 m/s", "angle": "30.0 deg", "h0": "45.0 m", "g": "9.80 m/s^2"},
               {"time_of_flight": 4.22, "impact_speed": 35.8}, rel_tol=1.5e-3,
               source="Serway & Jewett 9e Example 4.4 'That's Quite an Arm!' (stone thrown from a 45.0 m building at "
                      "20.0 m/s, 30.0 deg): t = 4.22 s, v_f = sqrt(17.3^2 + 31.3^2) = 35.8 m/s; rel_tol = printed "
                      "precision (3 s.f.)", kind="published"),
        Golden({"v0": "20.0 m/s", "angle": "30.0 deg", "h0": "45.0 m", "g": "9.80 m/s^2"},
               {"range": 73.05875005728205, "impact_speed": 35.80502757993631,
                "impact_angle": 61.06970993979053, "apex_height": 50.10204081632653}, rel_tol=1e-9,
               source="hand: t = (10 + sqrt(100 + 2*9.8*45))/9.8 = 4.218049 s; R = 17.320508*4.218049 = 73.0588 m; "
                      "v = sqrt(400 + 882) = 35.8050 m/s; vy = 10 - 9.8*4.218049 = -31.3369 -> angle = "
                      "atan(31.3369/17.3205) = 61.0697 deg; H = 45 + 100/19.6 = 50.1020 m", kind="hand"),
        Golden({"v0": "82 m/s", "angle": "45 deg", "g": "9.8 m/s^2"}, {"range": 690.0}, rel_tol=6e-3,
               source="Halliday/Resnick/Walker 10e Sample Problem 4.05 (pirate ship): maximum range at 45 deg "
                      "with 82 m/s is about 690 m (R = 82^2/9.8 = 686.1 m)", kind="published"),
        Golden({"v0": "10 m/s", "angle": "30 deg", "h0": "-20 m"}, raises="RangeError",
               source="landing level 20 m above the launch point is out of reach (rise = 1.27 m) -> refused",
               kind="hand"),
    ],
)
def projectile_motion(v0, angle, h0, g):
    th = math.radians(angle)
    vx = 0.0 if abs(angle) == 90.0 else v0 * math.cos(th)
    vy = v0 * math.sin(th)
    disc = vy * vy + 2.0 * g * h0
    if disc < 0.0:
        raise RangeError(f"the landing level is {-h0:g} m above the launch point but the projectile only rises "
                         f"{vy * vy / (2 * g):.4g} m", fix="increase v0 or the angle, or lower the landing level",
                         field="h0")
    t = (vy + math.sqrt(disc)) / g
    w = []
    if t <= 0.0:
        w.append("the projectile starts at the landing level moving downward or horizontally: flight time 0")
        t = 0.0
    rise = vy * vy / (2.0 * g) if vy > 0 else 0.0
    t_apex = vy / g if vy > 0 else 0.0
    vy_imp = vy - g * t
    v_imp = math.hypot(vx, vy_imp)
    imp_angle = math.degrees(math.atan2(-vy_imp, vx)) if v_imp > 0 else 0.0
    if h0 == 0.0 and 0.0 < angle < 90.0:
        rng = v0 * v0 * math.sin(2.0 * th) / g
    else:
        rng = vx * t
    return {"range": rng, "time_of_flight": t, "apex_height": h0 + rise, "apex_rise": rise,
            "time_to_apex": t_apex, "impact_speed": v_imp, "impact_angle": imp_angle, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="projectile_state_at_time",
    title="Projectile position and velocity at a given time (no drag)",
    description="Position (x, y relative to the launch point) and velocity components of a drag-free projectile "
                "at time t after launch.",
    inputs=[Input("v0", "m/s", "launch speed", min=0),
            Input("angle", "deg", "launch angle above the horizontal", min=-90, max=90),
            Input("t", "s", "time after launch", min=0, aliases=("time",)),
            g_input()],
    outputs=[Output("x", "m", "horizontal position from the launch point"),
             Output("y", "m", "vertical position relative to the launch point (up positive)"),
             Output("vx", "m/s", "horizontal velocity"), Output("vy", "m/s", "vertical velocity (up positive)"),
             Output("speed", "m/s", "speed"),
             Output("direction", "deg", "direction of the velocity above the horizontal (negative = descending)")],
    formula=["x = v0 cos(theta) t", "y = v0 sin(theta) t - g t^2 / 2", "vx = v0 cos(theta)",
             "vy = v0 sin(theta) - g t"],
    assumptions=["no air drag", "uniform gravity", "the projectile has not hit anything before t"],
    citations=[R.C_PROJ],
    confidence="high",
    tags=["projectile", "position", "velocity", "trajectory", "time", "ballistics"],
    golden=[
        Golden({"v0": "20.0 m/s", "angle": "90 deg", "t": "5.00 s", "g": "9.80 m/s^2"},
               {"y": -22.5, "vy": -29.0, "speed": 29.0}, rel_tol=1e-9,
               source="Serway & Jewett 9e Example 2.10 (vertical throw at 20.0 m/s): at t = 5.00 s, y = -22.5 m, "
                      "v = -29.0 m/s", kind="published"),
        Golden({"v0": "10 m/s", "angle": "0 deg", "t": "1 s"},
               {"x": 10.0, "y": -4.903325, "vy": -9.80665, "speed": 14.006083828911635,
                "direction": -44.44070364776572}, rel_tol=1e-9,
               source="hand: x = 10*1 = 10 m; y = -0.5*9.80665 = -4.903325 m; vy = -9.80665 m/s; "
                      "speed = sqrt(100 + 96.1704) = 14.00608 m/s; direction = atan(-9.80665/10) = -44.4407 deg",
               kind="hand"),
    ],
)
def projectile_state_at_time(v0, angle, t, g):
    th = math.radians(angle)
    vx = 0.0 if abs(angle) == 90.0 else v0 * math.cos(th)
    vy0 = v0 * math.sin(th)
    vy = vy0 - g * t
    sp = math.hypot(vx, vy)
    return {"x": vx * t, "y": vy0 * t - 0.5 * g * t * t, "vx": vx, "vy": vy, "speed": sp,
            "direction": math.degrees(math.atan2(vy, vx)) if sp > 0 else 0.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="launch_angle_for_target",
    title="Launch angles needed to hit a target at a given distance and height (no drag)",
    description="The two launch angles (low and high trajectory) that send a projectile with launch speed v0 "
                "through a target at horizontal distance x and height y above the launch point (y = 0 for "
                "level ground). Refuses targets that are out of reach and reports the maximum reach.",
    inputs=[Input("v0", "m/s", "launch speed", gt=0),
            Input("distance", "m", "horizontal distance to the target", gt=0, aliases=("range", "x")),
            Input("target_height", "m", "target height above the launch point", default=0.0,
                  default_note="0 = target at the launch level (level ground)", aliases=("y",)),
            g_input()],
    outputs=[Output("angle_low", "deg", "flatter launch angle"), Output("angle_high", "deg", "steeper launch angle"),
             Output("time_low", "s", "flight time on the low trajectory"),
             Output("time_high", "s", "flight time on the high trajectory")],
    formula=["tan(theta) = (v0^2 -/+ sqrt(v0^4 - g (g x^2 + 2 y v0^2))) / (g x)  (trajectory equation solved "
             "for theta)", "t = x / (v0 cos(theta))", "level ground: sin(2 theta) = g R / v0^2"],
    assumptions=["no air drag", "uniform gravity", "point projectile"],
    citations=[R.C_PROJ],
    confidence="high",
    tags=["launch angle", "projectile", "aim", "target", "trajectory", "range", "elevation"],
    golden=[
        Golden({"v0": "82 m/s", "distance": "560 m", "g": "9.8 m/s^2"},
               {"angle_low": 27.0, "angle_high": 63.0}, tol={"angle_low": 0.015, "angle_high": 0.01},
               source="Halliday/Resnick/Walker 10e Sample Problem 4.05: v0 = 82 m/s, R = 560 m -> "
                      "theta = 27 deg or 63 deg", kind="published"),
        Golden({"v0": "82 m/s", "distance": "560 m", "g": "9.8 m/s^2"},
               {"angle_low": 27.352144507657844, "angle_high": 62.64785549234216}, rel_tol=1e-9,
               source="hand: sin(2 theta) = 9.8*560/82^2 = 0.816181 -> 2 theta = 54.7043 deg -> 27.3521 and "
                      "62.6479 deg", kind="hand"),
        Golden({"v0": "20 m/s", "distance": "20 m", "target_height": "5 m", "g": "10 m/s^2"},
               {"angle_low": 30.36119340482171, "angle_high": 73.67505006310476,
                "time_low": 1.1589416510366775}, rel_tol=1e-9,
               source="hand: disc = 20^4 - 10*(10*400 + 2*5*400) = 80000; tan = (400 -/+ 282.843)/200 = 0.585786 "
                      "/ 3.414214 -> 30.3612 / 73.6751 deg; t = 20/(20 cos 30.3612) = 1.15894 s", kind="hand"),
        Golden({"v0": "10 m/s", "distance": "100 m"}, raises="RangeError",
               source="max level range 10^2/9.80665 = 10.2 m < 100 m -> refused", kind="hand"),
    ],
)
def launch_angle_for_target(v0, distance, target_height, g):
    x, y = distance, target_height
    v2 = v0 * v0
    disc = v2 * v2 - g * (g * x * x + 2.0 * y * v2)
    if disc < 0.0:
        raise RangeError(f"target out of reach: v0 = {v0:g} m/s cannot reach x = {x:g} m, y = {y:g} m "
                         f"(maximum level-ground range {v2 / g:.4g} m)",
                         fix="increase the launch speed or move the target closer", field="distance")
    sq = math.sqrt(disc)
    a_lo = math.atan((v2 - sq) / (g * x))
    a_hi = math.atan((v2 + sq) / (g * x))
    return {"angle_low": math.degrees(a_lo), "angle_high": math.degrees(a_hi),
            "time_low": x / (v0 * math.cos(a_lo)), "time_high": x / (v0 * math.cos(a_hi))}
