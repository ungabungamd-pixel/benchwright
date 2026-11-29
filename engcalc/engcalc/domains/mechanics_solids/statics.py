"""Statics: resultant of coplanar forces, plane pin-jointed truss solver (direct stiffness), capstan / belt
friction and parabolic cables. Plane problems: x to the right, y up, angles counterclockwise from +x.
(Stress concentration factors: fatigue_fracture domain.)"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._refs import BEER_STATICS11, C_BEER_BELT, C_BEER_CABLE, C_BEER_RESULTANT

C_BEER_TRUSS = cite(BEER_STATICS11, "Ch. 6 (analysis of structures: plane trusses, method of joints, statically "
                                    "determinate and rigid trusses, m + r = 2n)")
C_STIFFNESS = cite("W. McGuire, R. H. Gallagher, R. D. Ziemian, Matrix Structural Analysis, 2nd ed., John Wiley & "
                   "Sons (2000)", "Ch. 2-3 (direct stiffness method; plane truss element stiffness in global "
                                  "coordinates, assembly, support conditions)")
C_VIRTUAL_WORK = cite(BEER_STATICS11, "Ch. 10 (method of virtual work) - used only for the golden deflection check")


# ------------------------------------------------------------------------------------------------ resultant
@calculator(
    id="coplanar_force_resultant",
    title="Resultant of coplanar forces (magnitude, direction, moment about the origin)",
    description="Adds any number of forces in a plane, each given by magnitude and direction angle (and optionally "
                "its point of application): resultant components, magnitude, direction, and the resultant moment "
                "about the origin.",
    inputs=[Input("magnitudes", "N", "force magnitudes, e.g. ['150 N', '80 N']", min=0, many=True, max_items=200),
            Input("angles", "deg", "direction of each force, counterclockwise from +x, e.g. ['30 deg', '110 deg']",
                  many=True, max_items=200),
            Input("x_points", "m", "x coordinate of each force's point of application (omit: all at the origin)",
                  many=True, max_items=200, optional=True),
            Input("y_points", "m", "y coordinate of each point of application (omit: all at the origin)",
                  many=True, max_items=200, optional=True)],
    outputs=[Output("rx", "N", "x component of the resultant"), Output("ry", "N", "y component of the resultant"),
             Output("resultant", "N", "magnitude of the resultant"),
             Output("angle", "deg", "direction of the resultant, counterclockwise from +x"),
             Output("moment_origin", "N*m", "resultant moment about the origin (counterclockwise +)")],
    formula=["R_x = sum F_i cos(theta_i), R_y = sum F_i sin(theta_i)", "R = sqrt(R_x^2 + R_y^2), "
             "theta = atan2(R_y, R_x)", "M_O = sum (x_i F_yi - y_i F_xi)"],
    assumptions=["forces in one plane", "rigid body (forces may slide along their lines of action)"],
    citations=[C_BEER_RESULTANT],
    confidence="high",
    tags=["resultant", "force vector", "sum of forces", "statics", "components", "vector addition",
          "equivalent force", "moment about a point"],
    constraints=[Constraint("lists have equal length",
                            lambda v: len(v["magnitudes"]) == len(v["angles"])
                            and (v["x_points"] is None or len(v["x_points"]) == len(v["magnitudes"]))
                            and (v["y_points"] is None or len(v["y_points"]) == len(v["magnitudes"])),
                            fix="give one angle (and point) per force")],
    golden=[
        Golden({"magnitudes": ["150 N", "80 N", "110 N", "100 N"], "angles": ["30 deg", "110 deg", "270 deg", "-15 deg"]},
               {"resultant": 199.6, "angle": 4.1}, tol={"resultant": 5e-4, "angle": 3e-3},
               source="Beer, Johnston, Mazurek, Vector Mechanics for Engineers: Statics 11e, Sample Problem 2.3 (four "
                      "forces on bolt A): R = 199.6 N at alpha = 4.1 deg", kind="published"),
        Golden({"magnitudes": ["150 N", "80 N", "110 N", "100 N"], "angles": ["30 deg", "110 deg", "270 deg", "-15 deg"]},
               {"rx": 199.13478173, "ry": 14.29350515}, rel_tol=1e-8,
               source="hand: Rx = 129.9038 - 27.3616 + 0 + 96.5926 = 199.1348 N; Ry = 75 + 75.1754 - 110 - 25.8819 = "
                      "14.2935 N", kind="hand"),
        Golden({"magnitudes": ["100 N"], "angles": ["90 deg"], "x_points": ["2 m"], "y_points": ["0 m"]},
               {"moment_origin": 200.0, "resultant": 100.0}, rel_tol=1e-9,
               source="hand: M_O = x Fy - y Fx = 2*100 - 0 = 200 N*m", kind="hand"),
    ],
)
def coplanar_force_resultant(magnitudes, angles, x_points, y_points):
    n = len(magnitudes)
    xs = x_points or [0.0] * n
    ys = y_points or [0.0] * n
    fx = [f * math.cos(math.radians(a)) for f, a in zip(magnitudes, angles)]
    fy = [f * math.sin(math.radians(a)) for f, a in zip(magnitudes, angles)]
    rx, ry = sum(fx), sum(fy)
    r = math.hypot(rx, ry)
    out = {"rx": rx, "ry": ry, "resultant": r, "angle": math.degrees(math.atan2(ry, rx)) if r > 0 else 0.0,
           "moment_origin": sum(x * b - y * a for x, y, a, b in zip(xs, ys, fx, fy))}
    if r == 0:
        out["_warnings"] = ["the resultant force is zero: the system reduces to a couple (moment_origin) or is in "
                            "equilibrium; its direction is undefined"]
    return out


# ------------------------------------------------------------------------------------------------ truss
def _solve(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting. Returns None if the matrix is singular."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    scale = max((abs(m[i][i]) for i in range(n)), default=1.0) or 1.0
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) <= 1e-11 * scale:
            return None
        m[col], m[piv] = m[piv], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            if f:
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


@calculator(
    id="truss_2d_solver",
    title="Plane pin-jointed truss solver: member forces, reactions, joint deflections",
    description="Solves a 2-D pin-jointed truss (bridge, roof, crane jib, frame bracing) by the direct stiffness "
                "method: axial force and stress in every member (tension +), support reactions and joint "
                "displacements. Works for statically determinate and indeterminate trusses. Nodes are numbered "
                "from 1 in the order of the coordinate lists.",
    inputs=[Input("node_x", "m", "x coordinate of each node (node 1, 2, 3, ...)", many=True, min_items=2, max_items=200),
            Input("node_y", "m", "y coordinate of each node", many=True, min_items=2, max_items=200),
            Input("member_start", "1", "first node number of each member (1-based)", integer=True, min=1, many=True,
                  max_items=400),
            Input("member_end", "1", "second node number of each member (1-based)", integer=True, min=1, many=True,
                  max_items=400),
            Input("support_nodes", "1", "node numbers that are supported", integer=True, min=1, many=True,
                  max_items=200),
            Input("support_types", "text", "support type for each support node", many=True, max_items=200, choices={
                "pin": "fixed pin: x and y restrained",
                "roller_y": "roller on a horizontal surface: only y (vertical) restrained",
                "roller_x": "roller on a vertical surface: only x (horizontal) restrained"}),
            Input("load_nodes", "1", "node number of each applied load", integer=True, min=1, many=True, max_items=400),
            Input("load_fx", "N", "x component of each load (+ right); omit for all zero", many=True, max_items=400,
                  optional=True),
            Input("load_fy", "N", "y component of each load (+ up, so a weight is negative, e.g. '-10 kN')", many=True,
                  max_items=400, optional=True),
            Input("youngs_modulus", "Pa", "Young's modulus of the members", gt=0, max="1200 GPa", default="200 GPa",
                  default_note="structural steel; member FORCES of a determinate truss do not depend on E"),
            Input("areas", "m^2", "cross-sectional area of each member, or ONE value for all", gt=0, many=True,
                  max_items=400, default=["1000 mm^2"],
                  default_note="placeholder area: forces of a determinate truss do not depend on it; give real "
                               "areas for stresses, deflections and indeterminate trusses")],
    outputs=[Output("member_forces", "N", "axial force in each member (tension +, compression -)", many=True),
             Output("member_stresses", "Pa", "axial stress in each member", many=True),
             Output("member_lengths", "m", "length of each member", many=True),
             Output("reactions_x", "N", "x reaction at each support node (in support_nodes order)", many=True),
             Output("reactions_y", "N", "y reaction at each support node", many=True),
             Output("displacements_x", "m", "x displacement of each node", many=True),
             Output("displacements_y", "m", "y displacement of each node", many=True),
             Output("max_tension", "N", "largest tensile member force (0 if none)"),
             Output("max_compression", "N", "largest compressive member force as a positive magnitude (0 if none)"),
             Output("determinacy", "text", "statically determinate / indeterminate (degree m + r - 2n)")],
    formula=[("element stiffness k = (E A / L) [c^2 cs -c^2 -cs; cs s^2 -cs -s^2; ...], c = dx/L, s = dy/L",
              C_STIFFNESS),
             "assemble K, delete restrained dofs, solve K_ff u_f = F_f (Gaussian elimination)",
             "N = (E A / L) [c (u_jx - u_ix) + s (u_jy - u_iy)]", "R = (K u)_r - F_r",
             ("determinacy check m + r vs 2n (method of joints)", C_BEER_TRUSS)],
    assumptions=["pin-jointed members carrying axial force only", "loads applied at the joints only (member "
                 "self-weight lumped to the joints)", "linear elastic, small displacements",
                 "compression members must also be checked for buckling (euler_buckling)"],
    citations=[C_BEER_TRUSS, C_STIFFNESS],
    confidence="high",
    tags=["truss", "member forces", "method of joints", "bridge truss", "roof truss", "reactions", "frame",
          "direct stiffness", "truss deflection", "statics", "pin jointed", "crane"],
    constraints=[Constraint("node_x and node_y have equal length", lambda v: len(v["node_x"]) == len(v["node_y"]),
                            fix="one x and one y per node"),
                 Constraint("member_start and member_end have equal length",
                            lambda v: len(v["member_start"]) == len(v["member_end"]),
                            fix="one start and one end node per member"),
                 Constraint("support_nodes and support_types have equal length",
                            lambda v: len(v["support_nodes"]) == len(v["support_types"]),
                            fix="one support type per support node"),
                 Constraint("load lists match load_nodes",
                            lambda v: (v["load_fx"] is None or len(v["load_fx"]) == len(v["load_nodes"]))
                            and (v["load_fy"] is None or len(v["load_fy"]) == len(v["load_nodes"])),
                            fix="give one fx and/or one fy per load node"),
                 Constraint("areas: one value or one per member",
                            lambda v: len(v["areas"]) in (1, len(v["member_start"])),
                            fix="give a single area for all members, or one per member")],
    golden=[
        Golden({"node_x": ["0 m", "4 m", "2 m"], "node_y": ["0 m", "0 m", "2 m"], "member_start": [1, 1, 2],
                "member_end": [2, 3, 3], "support_nodes": [1, 2], "support_types": ["pin", "roller_y"],
                "load_nodes": [3], "load_fy": ["-10 kN"], "youngs_modulus": "200 GPa", "areas": ["100 mm^2"]},
               {"member_forces": [5000.0, -7071.0678, -7071.0678], "reactions_x": [0.0, 0.0],
                "reactions_y": [5000.0, 5000.0], "displacements_x": [0.0, 1e-3, 5e-4],
                "displacements_y": [0.0, 0.0, -1.9142136e-3], "max_tension": 5000.0, "max_compression": 7071.0678,
                "determinacy": "statically determinate"}, rel_tol=1e-6, abs_tol=1e-9,
               source="hand: method of joints: Ay = By = 5 kN; joint C: F_AC = F_BC, -0.7071(F_AC + F_BC) = 10 kN -> "
                      "-7.0711 kN; joint A: F_AB = 5 kN; EA = 2e7 N: AB stretches 5000*4/2e7 = 1e-3 m (roller B moves "
                      "1 mm, C moves 0.5 mm by symmetry); virtual work dC = sum N n L/(EA) = (5000^2*4 + "
                      "2*7071.07^2*2.8284)/(10000*2e7) = 1.91421e-3 m down", kind="hand"),
        Golden({"node_x": ["0 m", "3 m", "6 m", "3 m"], "node_y": ["0 m", "0 m", "0 m", "4 m"],
                "member_start": [1, 2, 1, 2, 3], "member_end": [2, 3, 4, 4, 4], "support_nodes": [1, 3],
                "support_types": ["pin", "roller_y"], "load_nodes": [2], "load_fy": ["-12 kN"]},
               {"member_forces": [4500.0, 4500.0, -7500.0, 12000.0, -7500.0], "reactions_y": [6000.0, 6000.0],
                "member_lengths": [3.0, 3.0, 5.0, 4.0, 5.0], "max_tension": 12000.0}, rel_tol=1e-7, abs_tol=1e-9,
               source="hand: 3-4-5 truss, 12 kN at the middle bottom node: Ay = Cy = 6 kN; joint A: 0.8 F_AD = -6 -> "
                      "F_AD = -7.5 kN, F_AB = -0.6*(-7.5) = 4.5 kN; joint B: F_BC = 4.5 kN, F_BD = 12 kN; symmetric "
                      "F_CD = -7.5 kN", kind="hand"),
        Golden({"node_x": ["0 m", "4 m", "2 m"], "node_y": ["0 m", "0 m", "2 m"], "member_start": [1, 1, 2],
                "member_end": [2, 3, 3], "support_nodes": [1, 2], "support_types": ["roller_y", "roller_y"],
                "load_nodes": [3], "load_fy": ["-10 kN"]},
               raises="RangeError", source="two rollers cannot resist horizontal motion: mechanism -> refused",
               kind="hand"),
    ],
)
def truss_2d_solver(node_x, node_y, member_start, member_end, support_nodes, support_types, load_nodes, load_fx,
                    load_fy, youngs_modulus, areas):
    n = len(node_x)
    m = len(member_start)
    for k in list(member_start) + list(member_end) + list(support_nodes) + list(load_nodes):
        if k > n:
            raise RangeError(f"node number {k} does not exist (there are {n} nodes, numbered 1..{n})",
                             fix="node numbers are 1-based positions in node_x / node_y")
    area = [areas[0]] * m if len(areas) == 1 else list(areas)
    ndof = 2 * n
    kmat = [[0.0] * ndof for _ in range(ndof)]
    geo = []
    for e in range(m):
        i, j = member_start[e] - 1, member_end[e] - 1
        dx, dy = node_x[j] - node_x[i], node_y[j] - node_y[i]
        length = math.hypot(dx, dy)
        if length == 0:
            raise RangeError(f"member {e + 1} joins two coincident nodes", fix="check member_start / member_end")
        c, s = dx / length, dy / length
        ke = youngs_modulus * area[e] / length
        geo.append((i, j, c, s, ke, length))
        dofs = (2 * i, 2 * i + 1, 2 * j, 2 * j + 1)
        vec = (c, s, -c, -s)
        for p in range(4):
            for q in range(4):
                kmat[dofs[p]][dofs[q]] += ke * vec[p] * vec[q]
    f = [0.0] * ndof
    for k, nd in enumerate(load_nodes):
        f[2 * (nd - 1)] += load_fx[k] if load_fx is not None else 0.0
        f[2 * (nd - 1) + 1] += load_fy[k] if load_fy is not None else 0.0
    restrained = set()
    for nd, typ in zip(support_nodes, support_types):
        if typ in ("pin", "roller_x"):
            restrained.add(2 * (nd - 1))
        if typ in ("pin", "roller_y"):
            restrained.add(2 * (nd - 1) + 1)
    free = [d for d in range(ndof) if d not in restrained]
    r = len(restrained)
    if not free:
        raise RangeError("every degree of freedom is restrained: nothing to solve", fix="check the supports")
    sol = _solve([[kmat[a][b] for b in free] for a in free], [f[a] for a in free])
    if sol is None:
        raise RangeError(f"the truss is a mechanism (unstable): {m} members + {r} reactions for {n} joints "
                         f"(needs m + r >= 2n = {2 * n} and a rigid, properly supported layout)",
                         fix="add members or supports (two rollers in the same direction cannot resist sideways "
                             "motion; a pin plus a roller is the usual choice)")
    u = [0.0] * ndof
    for idx, d in enumerate(free):
        u[d] = sol[idx]
    forces = [ke * (c * (u[2 * j] - u[2 * i]) + s * (u[2 * j + 1] - u[2 * i + 1])) for i, j, c, s, ke, _ in geo]
    ku = [sum(kmat[a][b] * u[b] for b in range(ndof)) for a in range(ndof)]
    rx, ry = [], []
    for nd, typ in zip(support_nodes, support_types):
        dx_, dy_ = 2 * (nd - 1), 2 * (nd - 1) + 1
        rx.append(ku[dx_] - f[dx_] if dx_ in restrained else 0.0)
        ry.append(ku[dy_] - f[dy_] if dy_ in restrained else 0.0)
    big = max([abs(x) for x in forces] + [1.0])
    forces = [0.0 if abs(x) < 1e-9 * big else x for x in forces]
    rx = [0.0 if abs(x) < 1e-9 * big else x for x in rx]
    ry = [0.0 if abs(x) < 1e-9 * big else x for x in ry]
    deg = m + r - 2 * n
    det = "statically determinate" if deg == 0 else f"statically indeterminate (degree {deg})"
    out = {"member_forces": forces, "member_stresses": [p / a for p, a in zip(forces, area)],
           "member_lengths": [g[5] for g in geo], "reactions_x": rx, "reactions_y": ry,
           "displacements_x": [u[2 * k] for k in range(n)], "displacements_y": [u[2 * k + 1] for k in range(n)],
           "max_tension": max([x for x in forces if x > 0] + [0.0]),
           "max_compression": max([-x for x in forces if x < 0] + [0.0]), "determinacy": det}
    if deg > 0:
        out["_warnings"] = ["indeterminate truss: member forces depend on the member areas and E - give the real areas"]
    return out


# ------------------------------------------------------------------------------------------------ capstan
@calculator(
    id="capstan_belt_friction",
    title="Capstan / belt friction: T_tight / T_slack = exp(mu beta) (give any two of T1, T2, mu)",
    description="Euler-Eytelwein capstan equation for a flat belt, rope or cable wrapped around a fixed drum, "
                "bollard or pulley on the verge of slipping: give the wrap angle and any two of tight-side tension, "
                "slack-side tension and friction coefficient.",
    inputs=[Input("wrap_angle", "rad", "angle of contact beta, e.g. '180 deg', '2 rev' (= 720 deg)", gt=0,
                  max="100 rev", aliases=("beta",)),
            Input("t_tight", "N", "tension on the tight (pulling / load) side T2", gt=0, optional=True, aliases=("t2",)),
            Input("t_slack", "N", "tension on the slack (holding) side T1", gt=0, optional=True, aliases=("t1",)),
            Input("mu", "1", "coefficient of friction between belt/rope and drum", gt=0, max=2.0, optional=True,
                  aliases=("friction",))],
    outputs=[Output("t_tight", "N", "tight-side tension T2"), Output("t_slack", "N", "slack-side tension T1"),
             Output("mu", "1", "coefficient of friction"), Output("tension_ratio", "1", "T2 / T1 = exp(mu beta)"),
             Output("friction_force", "N", "net friction force T2 - T1 (drive force of a belt)")],
    formula=["T2 / T1 = exp(mu beta)", "mu = ln(T2 / T1) / beta"],
    assumptions=["flat belt / rope (no V-groove wedging: for a V-belt replace mu by mu / sin(groove half-angle))",
                 "impending slip (static) or uniform slip (kinetic mu)", "belt mass and centrifugal effects neglected"],
    citations=[C_BEER_BELT],
    confidence="high",
    tags=["capstan", "belt friction", "rope friction", "bollard", "winch", "euler eytelwein", "band brake",
          "pulley", "wrap angle", "flat belt"],
    constraints=[Constraint.exactly(2, ["t_tight", "t_slack", "mu"]),
                 Constraint("t_tight > t_slack when both given",
                            lambda v: v["t_tight"] is None or v["t_slack"] is None or v["t_tight"] > v["t_slack"],
                            fix="the tight side carries the larger tension")],
    golden=[
        Golden({"wrap_angle": "2 rev", "t_tight": "7500 N", "t_slack": "150 N"},
               {"mu": 0.3113088994, "tension_ratio": 50.0, "friction_force": 7350.0}, rel_tol=1e-8,
               source="hand (data of Beer & Johnston Statics Sample Problem 8.7, hawser two turns on a bollard): mu = "
                      "ln(7500/150)/(4 pi) = 3.912023/12.566371 = 0.311309", kind="hand"),
        Golden({"wrap_angle": "180 deg", "t_slack": "100 N", "mu": 0.3},
               {"t_tight": 256.63323952, "tension_ratio": 2.5663323952}, rel_tol=1e-9,
               source="hand: T2 = 100*exp(0.3*pi) = 100*2.566332 = 256.6332 N", kind="hand"),
    ],
)
def capstan_belt_friction(wrap_angle, t_tight, t_slack, mu):
    if mu is None:
        mu = math.log(t_tight / t_slack) / wrap_angle
    ratio = math.exp(mu * wrap_angle)
    if t_tight is None:
        t_tight = t_slack * ratio
    elif t_slack is None:
        t_slack = t_tight / ratio
    return {"t_tight": t_tight, "t_slack": t_slack, "mu": mu, "tension_ratio": ratio,
            "friction_force": t_tight - t_slack}


# ------------------------------------------------------------------------------------------------ cable
@calculator(
    id="cable_parabolic",
    title="Cable with uniform horizontal load (parabolic): tensions and length from span and sag",
    description="Cable between two supports at the same level carrying a load uniformly distributed along the "
                "horizontal (suspension bridge deck, cable tray, wire carrying a uniformly loaded deck): horizontal "
                "tension, maximum tension at the supports, support slope and cable length.",
    inputs=[Input("w", "N/m", "load per unit HORIZONTAL length, e.g. '2 kN/m'", gt=0, aliases=("load",)),
            Input("span", "m", "horizontal distance L between the supports", gt=0, aliases=("length",)),
            Input("sag", "m", "sag h at midspan", gt=0, aliases=("h",))],
    outputs=[Output("horizontal_tension", "N", "horizontal tension T0 = w L^2 / (8 h) (tension at the low point)"),
             Output("max_tension", "N", "tension at the supports sqrt(T0^2 + (w L / 2)^2)"),
             Output("support_angle", "deg", "cable slope at the supports atan(4 h / L)"),
             Output("cable_length", "m", "total cable length (exact parabolic arc length)")],
    formula=["T0 = w L^2 / (8 h)", "T_max = sqrt(T0^2 + (w L / 2)^2)", "slope = atan(4 h / L)",
             "y = 4 h x^2 / L^2 from the low point; s = 2 [ (X/2) sqrt(1 + 4 k^2 X^2) + asinh(2 k X) / (4 k) ], "
             "k = 4 h / L^2, X = L / 2 (closed form of s = integral sqrt(1 + y'^2) dx)"],
    assumptions=["perfectly flexible, inextensible cable", "load uniform per HORIZONTAL length (for self-weight only "
                 "the true shape is a catenary; parabola is accurate for sag/span < ~0.1)", "supports at the same "
                 "level"],
    citations=[C_BEER_CABLE],
    confidence="high",
    tags=["cable", "parabolic cable", "sag", "suspension", "wire tension", "catenary approximation",
          "suspension bridge", "rope tension", "span"],
    golden=[
        Golden({"w": "1 kN/m", "span": "100 m", "sag": "10 m"},
               {"horizontal_tension": 125000.0, "max_tension": 134629.12018, "support_angle": 21.801409486,
                "cable_length": 102.60606304}, rel_tol=1e-9,
               source="hand: T0 = 1000*100^2/(8*10) = 125 kN; Tmax = sqrt(125^2 + 50^2) = 134.6291 kN; slope = "
                      "atan(0.4) = 21.8014 deg; k = 0.004, X = 50: s = 2*(25*sqrt(1.16) + asinh(0.4)/0.016) = "
                      "2*(26.925824 + 24.377206) = 102.606063 m", kind="hand"),
        Golden({"w": "500 N/m", "span": "20 m", "sag": "0.5 m"},
               {"horizontal_tension": 50000.0, "cable_length": 20.0332833}, rel_tol=1e-8,
               tol={"cable_length": 1e-7},
               source="hand: T0 = 500*400/(8*0.5) = 50 kN; small sag: Beer's series s = L(1 + 8/3 (h/L)^2 - 32/5 "
                      "(h/L)^4) = 20*(1 + 0.0016667 - 0.0000025) = 20.033283 m (next series term +2.6e-9 relative)", kind="hand"),
    ],
)
def cable_parabolic(w, span, sag):
    t0 = w * span * span / (8.0 * sag)
    k = 4.0 * sag / span ** 2
    x = span / 2.0
    s = 2.0 * ((x / 2.0) * math.sqrt(1.0 + 4.0 * k * k * x * x) + math.asinh(2.0 * k * x) / (4.0 * k))
    out = {"horizontal_tension": t0, "max_tension": math.hypot(t0, w * span / 2.0),
           "support_angle": math.degrees(math.atan(4.0 * sag / span)), "cable_length": s}
    if sag / span > 0.25:
        out["_warnings"] = ["sag/span > 0.25: a uniformly loaded cable this deep is unusual; for self-weight use a "
                            "catenary"]
    return out
