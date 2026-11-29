"""Mechanism kinematics: slider-crank, fourbar linkage (Grashof + position), two-link planar arm (FK / IK)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from . import _refs as R


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="slider_crank_kinematics",
    title="Slider-crank (piston) position, velocity and acceleration at a crank angle",
    description="Exact kinematics of an in-line slider-crank (engine piston, pump, reciprocating actuator): "
                "piston distance from top dead centre, piston velocity and acceleration at crank angle theta "
                "(measured from TDC) for a crank turning at constant speed, plus the connecting-rod angle, stroke "
                "and mean piston speed. Also gives the classic two-term approximation of the acceleration.",
    inputs=[Input("crank_radius", "m", "crank radius r (half the stroke)", gt=0, aliases=("r",)),
            Input("rod_length", "m", "connecting-rod length l (pin centre to pin centre)", gt=0, aliases=("l",)),
            Input("crank_angle", "deg", "crank angle from top dead centre", aliases=("theta",)),
            Input("crank_speed", "rad/s", "crank angular speed (e.g. '3000 rpm'), assumed constant",
                  min=0, aliases=("omega", "rpm"))],
    outputs=[Output("piston_position", "m", "piston displacement from top dead centre (towards BDC positive)"),
             Output("piston_velocity", "m/s", "piston velocity (positive = moving towards BDC)"),
             Output("piston_acceleration", "m/s^2", "exact piston acceleration (positive = towards BDC)"),
             Output("piston_acceleration_approx", "m/s^2",
                    "two-term approximation r omega^2 (cos theta + (r/l) cos 2 theta)"),
             Output("rod_angle", "deg", "connecting-rod angle from the line of stroke"),
             Output("stroke", "m", "stroke 2 r"),
             Output("mean_piston_speed", "m/s", "mean piston speed 2 * stroke * revolutions per second")],
    formula=["x = r cos(theta) + sqrt(l^2 - r^2 sin^2(theta))  (crank centre to wrist pin)",
             "s = r + l - x", "v = ds/dt = r omega sin(theta) + r^2 omega sin(theta) cos(theta) / B, "
             "B = sqrt(l^2 - r^2 sin^2(theta))",
             "a = r omega^2 cos(theta) + r^2 omega^2 (cos(2 theta) / B + r^2 sin^2(theta) cos^2(theta) / B^3)",
             "a_approx = r omega^2 (cos(theta) + (r/l) cos(2 theta))", "phi = asin(r sin(theta) / l)",
             "v_mean = 2 (2 r) omega / (2 pi)"],
    assumptions=["in-line slider-crank (no wrist-pin offset)", "constant crank speed", "rigid links",
                 "theta measured from top dead centre in the direction of rotation"],
    citations=[R.C_SLIDER, R.C_SLIDER_RAO],
    confidence="high",
    constraints=[Constraint("rod_length > crank_radius", lambda v: v["rod_length"] > v["crank_radius"],
                            fix="the connecting rod must be longer than the crank radius")],
    tags=["slider crank", "piston", "engine", "connecting rod", "piston speed", "piston acceleration",
          "reciprocating", "stroke", "crank", "mechanism", "linkage"],
    golden=[
        Golden({"crank_radius": "50 mm", "rod_length": "200 mm", "crank_angle": "90 deg",
                "crank_speed": "100 rad/s"},
               {"piston_position": 0.05635083268962915, "piston_velocity": 5.0,
                "piston_acceleration": -129.09944487358058, "piston_acceleration_approx": -125.0,
                "rod_angle": 14.477512185929925}, rel_tol=1e-9,
               source="hand: B = sqrt(0.04 - 0.0025) = 0.1936492; s = 0.25 - 0.1936492 = 0.0563508 m; v = 0.05*100 "
                      "= 5 m/s; a = 0 + 0.0025*1e4*(-1/0.1936492) = -129.0994 m/s^2; approx = 500*(0 - 0.25) = "
                      "-125; phi = asin(0.25) = 14.4775 deg", kind="hand"),
        Golden({"crank_radius": "50 mm", "rod_length": "200 mm", "crank_angle": "0 deg",
                "crank_speed": "100 rad/s"},
               {"piston_position": 0.0, "piston_velocity": 0.0, "piston_acceleration": 625.0,
                "mean_piston_speed": 3.183098861837907}, rel_tol=1e-9, abs_tol=1e-12,
               source="hand: at TDC a = r omega^2 (1 + r/l) = 0.05*1e4*1.25 = 625 m/s^2; mean speed = "
                      "2*0.1*100/(2 pi) = 3.18310 m/s", kind="hand"),
        Golden({"crank_radius": "50 mm", "rod_length": "200 mm", "crank_angle": "45 deg",
                "crank_speed": "100 rad/s"},
               {"piston_acceleration": 355.60177973843815, "piston_acceleration_approx": 353.5533905932738},
               rel_tol=1e-9,
               source="hand: B = sqrt(0.04 - 0.00125) = 0.1968502; a = 500*0.7071068 + 25*(0 + 0.0025*0.25/"
                      "0.1968502^3) = 353.55339 + 2.04839 = 355.60178 m/s^2", kind="hand"),
        Golden({"crank_radius": "50 mm", "rod_length": "40 mm", "crank_angle": "0 deg",
                "crank_speed": "100 rad/s"}, raises="InputError",
               source="rod shorter than the crank cannot be assembled -> refused", kind="hand"),
    ],
)
def slider_crank_kinematics(crank_radius, rod_length, crank_angle, crank_speed):
    r, l, w = crank_radius, rod_length, crank_speed
    th = math.radians(crank_angle)
    st, ct = math.sin(th), math.cos(th)
    b = math.sqrt(l * l - (r * st) ** 2)
    x = r * ct + b
    vel = r * w * st + r * r * w * st * ct / b
    acc = r * w * w * ct + r * r * w * w * (math.cos(2 * th) / b + r * r * st * st * ct * ct / b ** 3)
    return {"piston_position": max(0.0, r + l - x), "piston_velocity": vel, "piston_acceleration": acc,
            "piston_acceleration_approx": r * w * w * (ct + (r / l) * math.cos(2 * th)),
            "rod_angle": math.degrees(math.asin(r * st / l)), "stroke": 2 * r,
            "mean_piston_speed": 2.0 * (2.0 * r) * w / (2.0 * math.pi)}


# ------------------------------------------------------------------------------------------------------------
def _grashof(a, b, c, d):
    links = {"input crank (a)": a, "coupler (b)": b, "output rocker (c)": c, "ground (d)": d}
    vals = sorted(links.values())
    s, p, q, l_ = vals[0], vals[1], vals[2], vals[3]
    shortest = min(links, key=lambda k: links[k])
    tol = 1e-12 * l_
    if s + l_ < p + q - tol:
        if shortest.startswith("ground"):
            kind = "Grashof: double crank (drag link) - shortest link is the ground"
        elif shortest.startswith("coupler"):
            kind = "Grashof: double rocker - shortest link is the coupler"
        elif shortest.startswith("input"):
            kind = "Grashof: crank-rocker - the input link makes full revolutions"
        else:
            kind = "Grashof: rocker-crank - the output link makes full revolutions"
    elif abs((s + l_) - (p + q)) <= tol:
        kind = "Grashof special case (S + L = P + Q): change-point linkage (parallelogram/deltoid possible)"
    else:
        kind = "non-Grashof: triple rocker - no link makes a full revolution"
    return s + l_, p + q, kind


@calculator(
    id="fourbar_linkage_position",
    title="Four-bar linkage: Grashof class, coupler and output angles, transmission angle",
    description="Position analysis of a planar four-bar (pin-jointed) linkage: given link lengths a (input crank), "
                "b (coupler), c (output rocker), d (ground, along the x axis from the input pivot O2 to the output "
                "pivot O4) and the input angle theta2, returns the coupler angle theta3, output angle theta4, "
                "transmission angle and the Grashof classification, for the open or crossed circuit.",
    inputs=[Input("a", "m", "input link (crank) length O2-A", gt=0, aliases=("input_link",)),
            Input("b", "m", "coupler length A-B", gt=0, aliases=("coupler",)),
            Input("c", "m", "output link (rocker) length O4-B", gt=0, aliases=("output_link",)),
            Input("d", "m", "ground link length O2-O4", gt=0, aliases=("ground",)),
            Input("theta2", "deg", "input link angle from the ground line O2->O4 (counter-clockwise)",
                  aliases=("input_angle",)),
            Input("circuit", description="assembly branch", default="open",
                  default_note="the open circuit is the usual (non-crossed) configuration",
                  choices={"open": "coupler and output link not crossed", "crossed": "crossed configuration"})],
    outputs=[Output("theta3", "deg", "coupler angle from the ground line (0..360)"),
             Output("theta4", "deg", "output link angle from the ground line (0..360)"),
             Output("transmission_angle", "deg", "transmission angle between coupler and output link (0..90)"),
             Output("grashof_class", "text", "Grashof classification of the linkage"),
             Output("s_plus_l", "m", "shortest + longest link"), Output("p_plus_q", "m", "sum of the other two")],
    formula=["K1 = d/a, K2 = d/c, K3 = (a^2 - b^2 + c^2 + d^2) / (2 a c)",
             "A = cos t2 - K1 - K2 cos t2 + K3, B = -2 sin t2, C = K1 - (K2 + 1) cos t2 + K3",
             "theta4 = 2 atan((-B -/+ sqrt(B^2 - 4 A C)) / (2 A))  (- open, + crossed)",
             "K4 = d/b, K5 = (c^2 - d^2 - a^2 - b^2) / (2 a b)",
             "D = cos t2 - K1 + K4 cos t2 + K5, E = -2 sin t2, F = K1 + (K4 - 1) cos t2 + K5",
             "theta3 = 2 atan((-E -/+ sqrt(E^2 - 4 D F)) / (2 D))",
             "mu = |theta4 - theta3| folded into 0..90 deg", "Grashof: S + L <= P + Q"],
    assumptions=["planar linkage with ideal pin joints", "ground link along the positive x axis from O2 to O4",
                 "angles measured counter-clockwise"],
    citations=[R.C_FOURBAR, R.C_GRASHOF],
    confidence="high",
    tags=["four bar", "fourbar", "linkage", "grashof", "crank rocker", "transmission angle", "mechanism",
          "coupler", "rocker", "position analysis"],
    golden=[
        Golden({"a": "1 m", "b": "2 m", "c": "1 m", "d": "2 m", "theta2": "60 deg"},
               {"theta3": 0.0, "theta4": 60.0, "transmission_angle": 60.0, "s_plus_l": 3.0, "p_plus_q": 3.0},
               rel_tol=1e-9, abs_tol=1e-9,
               source="hand: parallelogram linkage (a = c, b = d): open circuit keeps the coupler parallel to the "
                      "ground, theta3 = 0, theta4 = theta2 = 60 deg, mu = 60 deg; S + L = 1 + 2 = 3 = P + Q",
               kind="hand"),
        Golden({"a": "2 in", "b": "7 in", "c": "9 in", "d": "6 in", "theta2": "30 deg"},
               {"theta4": 117.28606786035022, "theta3": 88.83724130026172,
                "transmission_angle": 28.448826560088506}, rel_tol=1e-9,
               source="hand (triangle method, independent of the K-equations): A = (1.732051, 1); |A O4| = "
                      "sqrt(4.267949^2 + 1) = 4.383537; angle at O4 = acos((81 + 19.21539 - 49)/(2*9*4.383537)) = "
                      "49.5269 deg; direction O4->A = 166.8130 deg -> theta4 = 117.2861 deg; B = (1.87410, 7.99856) "
                      "-> theta3 = atan2(6.99856, 0.14205) = 88.8372 deg; mu = 28.4488 deg", kind="hand"),
        Golden({"a": "2 in", "b": "7 in", "c": "9 in", "d": "6 in", "theta2": "30 deg", "circuit": "crossed"},
               {"theta4": 216.34036127562274, "theta3": 244.7891878357112}, rel_tol=1e-9,
               source="hand: crossed branch = reflection about the line O4-A: theta4 = 166.8130 + 49.5269 = "
                      "216.3404 deg; theta3 = 244.7892 deg", kind="hand"),
        Golden({"a": "5 m", "b": "1 m", "c": "1 m", "d": "1 m", "theta2": "0 deg"}, raises="RangeError",
               source="link lengths cannot close the loop at this input angle -> refused", kind="hand"),
    ],
)
def fourbar_linkage_position(a, b, c, d, theta2, circuit):
    t2 = math.radians(theta2)
    c2, s2 = math.cos(t2), math.sin(t2)
    k1, k2, k3 = d / a, d / c, (a * a - b * b + c * c + d * d) / (2 * a * c)
    k4, k5 = d / b, (c * c - d * d - a * a - b * b) / (2 * a * b)
    A = c2 - k1 - k2 * c2 + k3
    B = -2.0 * s2
    C = k1 - (k2 + 1.0) * c2 + k3
    D = c2 - k1 + k4 * c2 + k5
    E = -2.0 * s2
    F = k1 + (k4 - 1.0) * c2 + k5
    disc4 = B * B - 4 * A * C
    disc3 = E * E - 4 * D * F
    eps = 1e-12
    if disc4 < -eps or disc3 < -eps:
        raise RangeError(f"the linkage cannot be assembled at theta2 = {theta2:g} deg (the loop does not close; "
                         "the input is beyond a toggle position)",
                         fix="choose an input angle inside the linkage's range of motion, or change link lengths",
                         field="theta2")
    sq4 = math.sqrt(max(0.0, disc4))
    sq3 = math.sqrt(max(0.0, disc3))
    sgn = -1.0 if circuit == "open" else 1.0
    t4 = 2.0 * math.atan2(-B + sgn * sq4, 2.0 * A)
    t3 = 2.0 * math.atan2(-E + sgn * sq3, 2.0 * D)
    d4 = math.degrees(t4) % 360.0
    d3 = math.degrees(t3) % 360.0
    if d4 > 360.0 - 1e-9:
        d4 = 0.0
    if d3 > 360.0 - 1e-9:
        d3 = 0.0
    mu = abs(d4 - d3) % 360.0
    if mu > 180.0:
        mu = 360.0 - mu
    if mu > 90.0:
        mu = 180.0 - mu
    sl, pq, kind = _grashof(a, b, c, d)
    w = []
    if mu < 40.0:
        w.append(f"transmission angle {mu:.1f} deg is below ~40 deg: poor force transmission (Norton 5e "
                 "Sec. 4.10 recommends staying above about 40 deg)")
    return {"theta3": d3, "theta4": d4, "transmission_angle": mu, "grashof_class": kind, "s_plus_l": sl,
            "p_plus_q": pq, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="two_link_arm_forward_kinematics",
    title="Two-link planar robot arm: forward kinematics (joint angles -> tip position)",
    description="Tip (end-effector) position of a planar two-link (RR) arm from its joint angles: theta1 of link 1 "
                "from the x axis, theta2 of link 2 relative to link 1.",
    inputs=[Input("l1", "m", "length of link 1 (shoulder to elbow)", gt=0),
            Input("l2", "m", "length of link 2 (elbow to tip)", gt=0),
            Input("theta1", "deg", "shoulder angle of link 1 from the x axis"),
            Input("theta2", "deg", "elbow angle of link 2 relative to link 1")],
    outputs=[Output("x", "m", "tip x coordinate"), Output("y", "m", "tip y coordinate"),
             Output("reach", "m", "distance from the shoulder to the tip"),
             Output("tip_orientation", "deg", "orientation of link 2, theta1 + theta2"),
             Output("elbow_x", "m", "elbow x coordinate"), Output("elbow_y", "m", "elbow y coordinate")],
    formula=["x = l1 cos(t1) + l2 cos(t1 + t2)", "y = l1 sin(t1) + l2 sin(t1 + t2)"],
    assumptions=["planar arm, revolute joints, shoulder at the origin"],
    citations=[R.C_TWOLINK, R.C_TWOLINK_CRAIG],
    confidence="high",
    tags=["robot arm", "forward kinematics", "two link", "planar arm", "scara", "end effector", "joint angles"],
    golden=[
        Golden({"l1": "1 m", "l2": "1 m", "theta1": "0 deg", "theta2": "90 deg"},
               {"x": 1.0, "y": 1.0, "reach": 1.4142135623730951, "tip_orientation": 90.0}, rel_tol=1e-9,
               source="hand: x = 1 + cos 90 = 1; y = 0 + sin 90 = 1; reach = sqrt 2 = 1.414214 m", kind="hand"),
        Golden({"l1": "300 mm", "l2": "200 mm", "theta1": "30 deg", "theta2": "45 deg"},
               {"x": 0.3115714301558358, "y": 0.3431851652578136, "reach": 0.4635221825785533}, rel_tol=1e-9,
               source="hand: x = 0.3 cos30 + 0.2 cos75 = 0.259808 + 0.051764 = 0.311571 m; y = 0.15 + 0.193185 = "
                      "0.343185 m; reach = 0.463522 m", kind="hand"),
    ],
)
def two_link_arm_forward_kinematics(l1, l2, theta1, theta2):
    t1 = math.radians(theta1)
    t12 = math.radians(theta1 + theta2)
    ex, ey = l1 * math.cos(t1), l1 * math.sin(t1)
    x, y = ex + l2 * math.cos(t12), ey + l2 * math.sin(t12)
    return {"x": x, "y": y, "reach": math.hypot(x, y), "tip_orientation": theta1 + theta2, "elbow_x": ex,
            "elbow_y": ey}


@calculator(
    id="two_link_arm_inverse_kinematics",
    title="Two-link planar robot arm: inverse kinematics (tip position -> joint angles)",
    description="Joint angles of a planar two-link (RR) arm that put the tip at (x, y). Two solutions exist "
                "inside the workspace: 'down' (theta2 > 0, elbow on the clockwise side) and 'up' (theta2 < 0). "
                "Refuses targets outside the annular workspace |l1 - l2| <= r <= l1 + l2.",
    inputs=[Input("l1", "m", "length of link 1 (shoulder to elbow)", gt=0),
            Input("l2", "m", "length of link 2 (elbow to tip)", gt=0),
            Input("x", "m", "target x coordinate (shoulder at the origin)"),
            Input("y", "m", "target y coordinate"),
            Input("elbow", description="which of the two solutions", default="down",
                  default_note="'down' = positive elbow angle theta2",
                  choices={"down": "theta2 >= 0 (counter-clockwise elbow bend)",
                           "up": "theta2 <= 0 (clockwise elbow bend)"})],
    outputs=[Output("theta1", "deg", "shoulder angle of link 1 from the x axis (-180..180)"),
             Output("theta2", "deg", "elbow angle of link 2 relative to link 1 (-180..180)"),
             Output("reach", "m", "distance from the shoulder to the target")],
    formula=["D = (x^2 + y^2 - l1^2 - l2^2) / (2 l1 l2)", "theta2 = atan2(+/- sqrt(1 - D^2), D)",
             "theta1 = atan2(y, x) - atan2(l2 sin(theta2), l1 + l2 cos(theta2))"],
    assumptions=["planar arm, revolute joints, shoulder at the origin", "no joint limits are checked"],
    citations=[R.C_TWOLINK, R.C_TWOLINK_CRAIG],
    confidence="high",
    tags=["robot arm", "inverse kinematics", "ik", "two link", "planar arm", "scara", "joint angles",
          "elbow up", "elbow down"],
    golden=[
        Golden({"l1": "1 m", "l2": "1 m", "x": "1 m", "y": "1 m", "elbow": "down"},
               {"theta1": 0.0, "theta2": 90.0}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: D = (2 - 2)/2 = 0 -> theta2 = 90 deg; theta1 = 45 - atan2(1, 1) = 0 deg (link 1 along "
                      "x to (1,0), link 2 up to (1,1))", kind="hand"),
        Golden({"l1": "1 m", "l2": "1 m", "x": "1 m", "y": "1 m", "elbow": "up"},
               {"theta1": 90.0, "theta2": -90.0}, rel_tol=1e-9,
               source="hand: theta2 = -90 deg; theta1 = 45 - atan2(-1, 1) = 45 + 45 = 90 deg", kind="hand"),
        Golden({"l1": "300 mm", "l2": "200 mm", "x": "0.3115714301558358 m", "y": "0.3431851652578136 m"},
               {"theta1": 30.0, "theta2": 45.0}, rel_tol=1e-8,
               source="hand: inverse of the forward-kinematics example (theta1 = 30 deg, theta2 = 45 deg gives "
                      "x = 0.311571 m, y = 0.343185 m)", kind="hand"),
        Golden({"l1": "1 m", "l2": "1 m", "x": "3 m", "y": "0 m"}, raises="RangeError",
               source="target beyond l1 + l2 = 2 m is unreachable -> refused", kind="hand"),
    ],
)
def two_link_arm_inverse_kinematics(l1, l2, x, y, elbow):
    r2 = x * x + y * y
    r = math.sqrt(r2)
    dd = (r2 - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)
    if dd > 1.0 + 1e-12 or dd < -1.0 - 1e-12:
        raise RangeError(f"target at distance {r:.6g} m is outside the workspace {abs(l1 - l2):.6g} .. "
                         f"{l1 + l2:.6g} m", fix="move the target inside the reachable annulus", field="x")
    dd = max(-1.0, min(1.0, dd))
    s = math.sqrt(1.0 - dd * dd)
    if elbow == "up":
        s = -s
    t2 = math.atan2(s, dd)
    t1 = math.atan2(y, x) - math.atan2(l2 * math.sin(t2), l1 + l2 * math.cos(t2))
    d1 = math.degrees(t1)
    d1 = (d1 + 180.0) % 360.0 - 180.0
    w = []
    if r == 0.0:
        w.append("target at the shoulder: theta1 is arbitrary (singular configuration)")
    if abs(s) < 1e-9:
        w.append("arm fully stretched or folded: singular configuration (both solutions coincide)")
    return {"theta1": d1, "theta2": math.degrees(t2), "reach": r, "_warnings": w}
