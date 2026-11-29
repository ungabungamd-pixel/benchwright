"""Assembly fitment A0-A14 on leaf solids after placement, every level (CAD_RULES §10). ASM-INT-01 is never waivable.

Rule ids owned here: ASM-PLACE-01, ASM-INT-01, ASM-CONTACT-01, ASM-CLR-01, ASM-COAX-01, ASM-HOLEPAT-01 (U), ASM-FAST-01, ASM-DOF-01, ASM-SEQ-01, ASM-ACCESS-01, ASM-MOTION-01, ASM-KEEPOUT-01, ASM-ENV-01, ASM-STACK-01, ASM-DFA-01, ASM-PCB-01.

One function per rule id with the CheckFn signature (cadforge.checks.CheckFn): fn(ctx, rule) -> list[Finding].
Each measures the row's declared `inputs`; cadforge.rules.classify judges them.

Members = every key of ctx.solids (parts, fixed refs, and any synthetic fastener solids the engine inserted), all
already placed in the node frame. Pair data (common volume, min distance) is computed once per pair and shared:
AABB broad phase (rtree), OCCT narrow phase, manifold3d fallback ('mesh-checked'), CHECK-FAIL if both fail. Pairs
inside one frozen child (ctx.frozen) are not re-checked at the parent (HARNESS_DESIGN §3.3.3 Freeze).

Declared pairs (contact allowed, CAD_RULES §13): the two members of every mate and of every fastener stack.
Moving pairs: one member in the moving subtree of a revolute/slider mate, the other not. The placement tree is a
BFS from ground over node.assembly.mates in declared order (a frozen child moves as one rigid block).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from forge_interfaces.cad import MateType, PortType, Process, RuleRow
from forge_interfaces.findings import Finding, Level, Severity

from cadforge.checks import geom as G
from cadforge.checks import std
from cadforge.checks.base import (cached, check, each, find_coaxial, method, notice, other_row, param, port_frame,
                                  profile_value, thresholds)
from cadforge.checks.geom import CheckFail

_FACE_MATES = (MateType.face_to_face, MateType.seat)
_AXIS_MATES = (MateType.coaxial, MateType.fit, MateType.press_fit, MateType.revolute, MateType.fastened)
_MOTION_MATES = (MateType.revolute, MateType.slider)
VMIN = 1e-3                 # fallback overlap floor when the ASM-INT-01 row is not in the rule set


# --------------------------------------------------------------------------------------------- topology helpers
def split_ref(ref: str) -> tuple[str, str]:
    a, _, b = ref.partition(".")
    return a, b


def port_of(ctx: Any, member: str, port: str):
    if member in ctx.contracts and port in ctx.contracts[member].ports:
        return ctx.contracts[member].ports[port]
    if member in getattr(ctx, "ref_ports", {}) and port in ctx.ref_ports[member]:
        return ctx.ref_ports[member][port]
    raise CheckFail(f"unknown port {member}.{port}")


def world_port(ctx: Any, ref: str):
    """(Port, member, origin, z, x) in the node frame."""
    member, pname = split_ref(ref)
    p = port_of(ctx, member, pname)
    if member not in ctx.placements:
        raise CheckFail(f"{member} is not placed")
    m = ctx.placements[member]
    o, z, x = port_frame(p)
    return p, member, G.xform_point(m, o), G.xform_dir(m, z), G.xform_dir(m, x)


def members(ctx: Any) -> list[str]:
    return list(ctx.solids)


def is_pcb(ctx: Any, name: str) -> bool:
    fr = ctx.node.fixed_refs.get(name)
    return bool(fr and fr.ref.startswith("pcb:"))


def vmin(ctx: Any) -> float:
    row = other_row(ctx, "ASM-INT-01")
    return float(param(ctx, row, "volume_max_mm3")) if row is not None else VMIN


def declared_pairs(ctx: Any) -> set[frozenset]:
    def mk():
        out = set()
        for m in ctx.node.assembly.mates:
            out.add(frozenset((split_ref(m.a)[0], split_ref(m.b)[0])))
        for f in ctx.node.assembly.fasteners:
            h, t = split_ref(f.head_on)[0], split_ref(f.thread_in)[0]
            out.add(frozenset((h, t)))
            if f.id in ctx.solids:
                out.add(frozenset((f.id, h)))
                out.add(frozenset((f.id, t)))
        return out
    return cached(ctx, "declared_pairs", mk)


def placement_tree(ctx: Any) -> dict[str, tuple[str, Any] | None]:
    """child -> (parent, mate) by BFS from ground over the mates in declared order."""
    def mk():
        ground = ctx.node.assembly.ground
        tree: dict[str, tuple[str, Any] | None] = {ground: None}
        frontier = [ground]
        mates = list(ctx.node.assembly.mates)
        groups = list((getattr(ctx, "frozen", None) or {}).values())
        while frontier:
            nxt = []
            for cur in frontier:
                for g in groups:                      # a frozen child moves as one rigid block
                    if cur in g:
                        for other in g:
                            if other not in tree:
                                tree[other] = (cur, None)
                                nxt.append(other)
                for m in mates:
                    a, b = split_ref(m.a)[0], split_ref(m.b)[0]
                    if a == cur and b not in tree:
                        tree[b] = (a, m)
                        nxt.append(b)
                    elif b == cur and a not in tree:
                        tree[a] = (b, m)
                        nxt.append(a)
            frontier = nxt
        return tree
    return cached(ctx, "placement_tree", mk)


def descendants(ctx: Any, root: str) -> set[str]:
    tree = placement_tree(ctx)
    out = {root}
    changed = True
    while changed:
        changed = False
        for c, pm in tree.items():
            if pm and pm[0] in out and c not in out:
                out.add(c)
                changed = True
    return out


def moving_sets(ctx: Any) -> list[tuple[Any, set[str]]]:
    def mk():
        tree = placement_tree(ctx)
        out = []
        for m in ctx.node.assembly.mates:
            if m.type not in _MOTION_MATES:
                continue
            a, b = split_ref(m.a)[0], split_ref(m.b)[0]
            child = b if tree.get(b) and tree[b][1] is m else (a if tree.get(a) and tree[a][1] is m else b)
            out.append((m, descendants(ctx, child)))
        return out
    return cached(ctx, "moving_sets", mk)


def is_moving_pair(ctx: Any, a: str, b: str) -> bool:
    return any((a in s) != (b in s) for _, s in moving_sets(ctx))


# --------------------------------------------------------------------------------------------- pair engine
def _aabb(ctx, name):
    return cached(ctx, ("aabb", name), lambda: G.bbox(ctx.solids[name]))


def candidate_pairs(ctx: Any, margin: float) -> list[tuple[str, str]]:
    """AABB broad phase (rtree) with each box enlarged by `margin`; pairs inside one frozen child skipped."""
    from rtree import index
    names = members(ctx)
    p = index.Property()
    p.dimension = 3
    idx = index.Index(properties=p, interleaved=True)
    boxes = {}
    for i, n in enumerate(names):
        lo, hi = _aabb(ctx, n)
        boxes[n] = (lo - margin, hi + margin)
        idx.insert(i, (*boxes[n][0], *boxes[n][1]))
    group = {m: g for g, ms in (getattr(ctx, "frozen", None) or {}).items() for m in ms}
    out = set()
    for i, n in enumerate(names):
        for j in idx.intersection((*boxes[n][0], *boxes[n][1])):
            if j > i and not (n in group and group.get(names[j]) == group[n]):
                out.add((n, names[j]))
    return sorted(out)


def pair_overlap(ctx: Any, a: str, b: str) -> G.Overlap:
    key = ("ov",) + tuple(sorted((a, b)))

    def mk():
        if G.bbox_gap(_aabb(ctx, a), _aabb(ctx, b)) > 0:
            return G.Overlap(0.0, None, None, "aabb")
        row = other_row(ctx, "ASM-INT-01")
        fz = float(param(ctx, row, "fuzzy_value")) if row is not None else G.FUZZY
        mt = float(param(ctx, row, "mesh_tess")) if row is not None else 0.01
        ov = G.common(ctx.solids[a], ctx.solids[b], fuzzy=fz, mesh_tol=mt)
        ctx.cache["pairs_checked"] = ctx.cache.get("pairs_checked", 0) + 1
        if ov.method == "mesh-checked":
            ctx.cache.setdefault("mesh_checked_pairs", set()).add(tuple(sorted((a, b))))
        return ov
    return cached(ctx, key, mk)


def pair_distance(ctx: Any, a: str, b: str):
    key = ("dist",) + tuple(sorted((a, b)))

    def mk():
        d, pa, pb = G.distance(ctx.solids[a], ctx.solids[b])
        return (d, pa, pb) if a <= b else (d, pb, pa)
    d, p1, p2 = cached(ctx, key, mk)
    return (d, p1, p2) if a <= b else (d, p2, p1)


def overlap_table(ctx: Any) -> list[dict]:
    rows = []
    for k, v in (ctx.cache or {}).items():
        if isinstance(k, tuple) and k and k[0] == "ov" and isinstance(v, G.Overlap) and v.volume > 0:
            rows.append({"a": k[1], "b": k[2], "overlap_mm3": round(v.volume, 4), "method": v.method})
    return rows


# --------------------------------------------------------------------------------------------- A0 ASM-PLACE-01
def placed(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs unreachable (parts/fixed refs not reachable from ground through mates), loop_mismatch (A0 findings
    the placement engine reports; disagreeing loop-closing face mates are also ASM-CONTACT-01's)."""
    tree = placement_tree(ctx)
    lost = [n for n in list(ctx.node.parts) + list(ctx.node.fixed_refs) if n not in ctx.placements or n not in tree]
    loops = [f for f in (getattr(ctx, "place_findings", None) or []) if f.blocking]
    out = list(loops)
    if lost or loops:
        out += check(ctx, rule, {"unreachable": len(lost), "loop_mismatch": len(loops)},
                     f"not reachable from ground {ctx.node.assembly.ground}: {lost}" if lost else "loop mismatch",
                     targets=lost)
    return out


# --------------------------------------------------------------------------------------------- A1 ASM-INT-01
def overlap(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs overlap_mm3, press_fit (pair has a declared press_fit mate), expected_overlap_mm3 (engine-computed,
    node.assembly.expected_overlaps; 0 if none). params volume_max_mm3, press_fit_ratio_min/max, fuzzy_value,
    mesh_tess. A press fit within its band is reported as INFO (notice), not silently."""
    press = {frozenset((split_ref(m.a)[0], split_ref(m.b)[0])): m for m in ctx.node.assembly.mates
             if m.type is MateType.press_fit}
    expected = {e.mate: e.volume_mm3 for e in ctx.node.assembly.expected_overlaps}
    out = []
    for a, b in candidate_pairs(ctx, 0.0):
        ov = pair_overlap(ctx, a, b)
        pm = press.get(frozenset((a, b)))
        exp = expected.get(pm.id) if pm is not None else None
        vals = {"overlap_mm3": ov.volume, "press_fit": pm is not None and exp is not None,
                "expected_overlap_mm3": float(exp or 0.0)}
        f = check(ctx, rule, vals, f"CLASH {a} x {b}: {ov.volume:.3f} mm3"
                  + (f" (press fit {pm.id}: expected {exp})" if pm is not None else ""), targets=[a, b],
                  measured={"overlap_mm3": ov.volume}, at=ov.centroid, at_bbox=ov.bbox, method=ov.method,
                  fix_hint="move the part out of its neighbour")
        if f:
            out += f
        elif pm is not None and ov.volume > float(param(ctx, rule, "volume_max_mm3")):
            out.append(notice(rule, f"press fit {pm.id}: {ov.volume:.3f} mm3 within the band of expected "
                              f"{exp:.3f}", targets=[a, b], measured={"overlap_mm3_press": ov.volume},
                              method=ov.method))
    return out


# --------------------------------------------------------------------------------------------- local fit (part x stubs)
# HARNESS_DESIGN §3.3.6: "local fit vs stubs (ASM-INT-01 / ASM-CLR-01 / ASM-CONTACT-01 / ASM-COAX-01 on part x stub
# pairs)"; the builder is told "zero overlap is required; contact is allowed only on your declared ports".
# Stub solids (cadforge.stubs: face plates, shafts, keepout boxes, screw proxies; one compound per neighbour) are
# split into their solids ("pieces") and moved into the part frame. The DECLARED CONTACT ZONE of the part is the
# union of one zone per port (port_zone: a slab around a face / lip / groove plane, a cylinder around a hole / bore /
# shaft axis big enough for a screw head, the keepout prism, a box around a snap port), grown by the largest
# ASM-CLR-01 clearance + 0.1. Undeclared contact and clearance are measured on the piece MINUS that zone.
# PartContext.stub_meta may narrow a stub's declared ports, give its ASM-CLR-01 pair class (default static) or mark
# it a keepout volume (only ASM-INT-01 then: a keepout is not a body).

def _local_pieces(ctx: Any) -> list[tuple[str, int, Any]]:
    def mk():
        out = []
        for name, (solid, mat) in ctx.stubs.items():
            sh = G.move(solid, mat) if mat is not None else G.as_cq(solid)
            sols = G.solids(sh)
            for k, pc in enumerate([G.as_cq(x) for x in sols] if sols else [sh]):
                out.append((name, k, pc))
        return out
    return cached(ctx, "local_pieces", mk)


def _stub_meta(ctx: Any, name: str) -> dict:
    return dict((getattr(ctx, "stub_meta", None) or {}).get(name) or {})


def _local_overlap(ctx: Any, name: str, k: int, piece) -> G.Overlap:
    def mk():
        row = other_row(ctx, "ASM-INT-01")
        fz = float(param(ctx, row, "fuzzy_value")) if row is not None else G.FUZZY
        mt = float(param(ctx, row, "mesh_tess")) if row is not None else 0.01
        return G.common(ctx.shape, piece, fuzzy=fz, mesh_tol=mt)
    return cached(ctx, ("local_ov", name, k), mk)


def local_fit_overlap(ctx: Any, rule: RuleRow) -> list[Finding]:
    """Part level: ASM-INT-01 between the part and each neighbour stub (stub transform is into the part frame)."""
    fz = float(param(ctx, rule, "fuzzy_value"))
    mt = float(param(ctx, rule, "mesh_tess"))

    def one(item):
        name, (solid, mat) = item
        sh = G.move(solid, mat) if mat is not None else solid
        ov = G.common(ctx.shape, sh, fuzzy=fz, mesh_tol=mt)
        return check(ctx, rule, {"overlap_mm3": ov.volume, "press_fit": False, "expected_overlap_mm3": 0.0},
                     f"CLASH with {name}: {ov.volume:.3f} mm3", level=Level.part,
                     targets=[ctx.contract.part, name], measured={"overlap_mm3": ov.volume}, at=ov.centroid,
                     at_bbox=ov.bbox, method=ov.method)
    return each(rule, list(ctx.stubs.items()), one, label=lambda it: f"stub {it[0]}")


def _clr_values(ctx: Any) -> dict:
    row = other_row(ctx, "ASM-CLR-01")
    if row is not None:
        th = thresholds(ctx, row)
        return {"static": float(th["c_static"]), "moving": float(th["c_moving"]), "pcb": float(th["c_pcb"])}
    return {"static": float(profile_value(ctx, "clearance_static")),
            "moving": float(profile_value(ctx, "gap_per_side.running")),
            "pcb": float(profile_value(ctx, "clearance_pcb"))}


def _port_zone_radius(ctx: Any, p) -> float:
    """Largest feature radius at an axis port: hole / bore / boss / shaft d, an insert's hole + 2 min_wall, and for a
    threaded port the screw head, counterbore, coarse clearance hole and nut across corners (table values, whatever
    resolves; 5 mm if nothing does)."""
    ds = [float(p.d)] if p.d is not None else []
    if isinstance(p.boss, (int, float)):
        ds.append(float(p.boss))

    def add(fn):
        try:
            ds.append(float(fn()))
        except (CheckFail, KeyError, TypeError, ValueError):
            pass
    thread = p.thread
    if p.insert:
        add(lambda: float(std.insert(ctx, p.insert)["hole"]) + 2 * float(std.insert(ctx, p.insert)["min_wall"]))
        try:
            thread = thread or str(std.insert(ctx, p.insert)["thread"])
        except CheckFail:
            pass
    if thread:
        add(lambda: std.head(ctx, thread)[0])
        add(lambda: std.cbore(ctx, thread)[0])
        add(lambda: std.clearance(ctx, thread, "coarse"))
        add(lambda: std.nut(ctx, thread)[0] / math.cos(math.radians(30)))
    return 0.5 * max(ds) if ds else 5.0


def port_zone(ctx: Any, p, big: float, m: float):
    """The declared-contact zone of one part port (part frame), grown by m. None for a port type with no zone."""
    o, z, x = port_frame(p)
    fr = G.frame_matrix(o, z, x)
    t = p.type
    if t is PortType.face:
        return G.box_in_frame(fr, -big, big, -big, big, -m, m)
    if t in (PortType.lip, PortType.groove):
        h = float(p.depth) if p.depth is not None else 5.0
        return G.box_in_frame(fr, -big, big, -big, big, -h - m, h + m)
    if t in CONCAVE_AXIS_PORTS or t in CONVEX_AXIS_PORTS or t is PortType.nut_trap:
        return G.cylinder_solid(o - z * big, z, _port_zone_radius(ctx, p) + m, 2 * big)
    if t is PortType.keepout and p.size is not None:
        w, h = p.size
        c = p.clearance
        din = float(p.meta.get("depth_in", p.depth if p.depth is not None else 5.0))
        dout = max(float(p.meta.get("depth_out", 15.0)), 15.0)
        return G.box_in_frame(fr, -w / 2 - c - m, w / 2 + c + m, -h / 2 - c - m, h / 2 + c + m, -din - m, dout + m)
    if t in (PortType.snap_hook, PortType.snap_window):
        r = (float(p.snap.get("l", 0)) + float(p.snap.get("h", 0)) if p.snap else 10.0) + m
        return G.box_in_frame(fr, -r, r, -r, r, -r, r)
    return None


def _declared_zone(ctx: Any, names: tuple[str, ...]):
    def mk():
        lo, hi = G.bbox(ctx.shape)
        big = float(np.linalg.norm(hi - lo)) + 50.0
        for _n, _k, pc in _local_pieces(ctx):
            plo, phi = G.bbox(pc)
            big = max(big, float(np.linalg.norm(phi - lo)), float(np.linalg.norm(hi - plo)))
        m = max(_clr_values(ctx).values()) + 0.1
        zs = [port_zone(ctx, ctx.contract.ports[n], big, m) for n in names]
        return [(zz, G.bbox(zz)) for zz in zs if zz is not None]
    return cached(ctx, ("declared_zone", names), mk)


def _undeclared_part(ctx: Any, name: str, k: int, piece):
    """The stub piece minus the part's declared contact zone (None if nothing is left)."""
    def mk():
        meta = _stub_meta(ctx, name)
        names = tuple(sorted(meta["declared_ports"])) if meta.get("declared_ports") is not None \
            else tuple(sorted(ctx.contract.ports))
        unknown = [n for n in names if n not in ctx.contract.ports]
        if unknown:
            raise CheckFail(f"stub_meta[{name!r}] declares unknown ports {unknown}")
        rest = G.as_cq(piece)
        for zone, zbox in _declared_zone(ctx, names):          # one zone at a time: zones overlap each other
            if G.bbox_gap(zbox, G.bbox(rest)) > 0:
                continue
            rest = rest.cut(G.as_cq(zone))
            if G.volume(rest) <= 1e-9:
                return None
        return rest
    return cached(ctx, ("undeclared", name, k), mk)


def _local_gap(ctx: Any, name: str, k: int, piece, reach: float):
    """(min distance part -> undeclared rest of the piece, points) or None when the piece overlaps the part
    (ASM-INT-01's finding), is a keepout, is farther than `reach`, or lies wholly in the declared zone."""
    if _stub_meta(ctx, name).get("keepout"):
        return None
    if _local_overlap(ctx, name, k, piece).volume > vmin(ctx):
        return None
    d0 = cached(ctx, ("local_d0", name, k), lambda: G.distance(ctx.shape, piece)[0])
    if d0 > reach:
        return None
    rest = _undeclared_part(ctx, name, k, piece)
    if rest is None:
        return None
    return cached(ctx, ("local_d", name, k), lambda: G.distance(ctx.shape, rest))


def local_fit_contact(ctx: Any, rule: RuleRow) -> list[Finding]:
    """Part level ASM-CONTACT-01: a stub touching the part outside the part's declared ports (declared = False,
    min_dist = distance from the part to the stub piece minus the declared zone; contact when <= eps)."""
    tol = float(param(ctx, rule, "distance_tol"))

    def one(item):
        name, k, pc = item
        g = _local_gap(ctx, name, k, pc, tol)
        if g is None:
            return []
        d, p1, p2 = g
        return check(ctx, rule, {"declared": False, "origin_dist": 0.0, "z_dot": -1.0, "min_dist": d},
                     f"{name} touches the part outside its declared ports (gap {d:.5f}): contact is allowed only on "
                     "declared ports", level=Level.part, targets=[ctx.contract.part, name], measured={"gap_mm": d},
                     at=0.5 * (p1 + p2), method="local fit (part x stub, declared port zones removed)")
    return each(rule, _local_pieces(ctx), one, label=lambda it: f"stub {it[0]}#{it[1]}")


def local_fit_clearance(ctx: Any, rule: RuleRow) -> list[Finding]:
    """Part level ASM-CLR-01: a stub outside the part's declared ports closer than its clearance class
    (stub_meta pair_class, default static). Zero distance is ASM-CONTACT-01's, overlap ASM-INT-01's."""
    th = thresholds(ctx, rule)

    def one(item):
        name, k, pc = item
        cls = str(_stub_meta(ctx, name).get("pair_class", "static"))
        if cls not in ("static", "moving", "pcb"):
            raise CheckFail(f"stub_meta[{name!r}] pair_class {cls!r}: local fit knows static | moving | pcb")
        req = float({"static": th["c_static"], "moving": th["c_moving"], "pcb": th["c_pcb"]}[cls])
        g = _local_gap(ctx, name, k, pc, req + 0.01)
        if g is None or g[0] <= G.EPS:
            return []
        d, p1, p2 = g
        return check(ctx, rule, {"pair_class": cls, "min_dist": d, "machined_stack": 0.0},
                     f"{name} clearance {d:.3f} < {req:.2f} ({cls}) outside the part's declared ports",
                     level=Level.part, targets=[ctx.contract.part, name],
                     measured={"min_dist_mm": d, "shortfall_mm": max(0.0, req - d), "class": cls}, at=0.5 * (p1 + p2),
                     method="local fit (part x stub, declared port zones removed)",
                     fix_hint="add_clearance within the fit class, or move_port")
    return each(rule, _local_pieces(ctx), one, label=lambda it: f"stub {it[0]}#{it[1]}")


def local_fit_coax(ctx: Any, rule: RuleRow) -> list[Finding]:
    """Part level ASM-COAX-01: at every hole / bore / shaft / boss port of the part, each stub piece that has a
    cylinder within (2 mm, 5 deg) of the port axis (a screw proxy, a shaft stub) must line up with the part's
    ACTUAL cylinder there (an infinite offset when the part has none)."""
    pcyl = cached(ctx, ("cyls", False), lambda: G.cylinder_features(ctx.shape))
    items = [(n, p) for n, p in ctx.contract.ports.items() if p.type in CONCAVE_AXIS_PORTS + CONVEX_AXIS_PORTS]

    def one(item):
        pname, p = item
        o, z, _ = port_frame(p)
        mine = find_coaxial(pcyl, o, z, concave=p.type in CONCAVE_AXIS_PORTS, max_offset=SEARCH_OFFSET,
                            max_angle_deg=SEARCH_ANGLE, near=None if p.type is PortType.cbore else 1.0)
        out = []
        for name, k, pc in _local_pieces(ctx):
            if _stub_meta(ctx, name).get("keepout"):
                continue
            scyl = cached(ctx, ("stub_cyls", name, k), lambda pc=pc: G.cylinder_features(pc))
            theirs = find_coaxial(scyl, o, z, concave=None, max_offset=SEARCH_OFFSET, max_angle_deg=SEARCH_ANGLE)
            if not theirs:
                continue
            sc = theirs[0][0]
            if mine:
                c = mine[0][0]
                ca = c.at(min(max(float(np.dot(o - c.point, c.axis)), c.t_range[0]), c.t_range[1]))
                cb = sc.at(min(max(float(np.dot(o - sc.point, sc.axis)), sc.t_range[0]), sc.t_range[1]))
                off, ang = G.line_offset_angle(c.point, c.axis, sc.point, sc.axis, at=(ca, cb))
                how = "BRepAdaptor cylinder / stub cylinder"
            else:
                off, ang, how = math.inf, math.inf, f"no cylinder of the part at port {pname}"
            out += check(ctx, rule, {"axis_offset": off, "axis_angle_deg": ang}, f"port {pname} vs {name}: axes "
                         f"offset {off:.3f} mm, angle {ang:.2f} deg ({how})", level=Level.part,
                         targets=[ctx.contract.part, pname, name], at=o, method=how)
        return out
    return each(rule, items, one, label=lambda it: f"port {it[0]}")


# --------------------------------------------------------------------------------------------- A2 ASM-CONTACT-01
def contact(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs declared, origin_dist, z_dot, min_dist. params origin_tol, antiparallel_dot_max, distance_tol.
    Declared face mates: origin_dist = |port b origin - (port a origin + offset z_a)|, z_dot of the port z axes,
    min_dist = |solid distance - offset|. Undeclared pairs: min_dist (contact when <= eps).
    Also (not expressible in the row's sev, so built here with the ASM-INT-01 band): a press_fit mate whose
    modelled interference is below press_fit_ratio_min x the engine-computed volume is a declared mate that is
    not realised -> ERROR."""
    out = []
    for m in ctx.node.assembly.mates:
        if m.type not in _FACE_MATES:
            continue
        pa, a, oa, za, _ = world_port(ctx, m.a)
        pb, b, ob, zb, _ = world_port(ctx, m.b)
        d, p1, p2 = pair_distance(ctx, a, b)
        vals = {"declared": True, "origin_dist": float(np.linalg.norm(ob - (oa + za * m.offset))),
                "z_dot": float(np.dot(za, zb)), "min_dist": abs(d - abs(m.offset))}
        out += check(ctx, rule, vals, f"mate {m.id} not realised: origins {vals['origin_dist']:.4f} apart, z dot "
                     f"{vals['z_dot']:.6f}, solids {d:.4f} apart (offset {m.offset:g})", targets=[a, b, m.id],
                     measured={**vals, "shortfall_mm": vals["min_dist"]}, at=ob)
    int_row = other_row(ctx, "ASM-INT-01")
    expected = {e.mate: e.volume_mm3 for e in ctx.node.assembly.expected_overlaps}
    for m in ctx.node.assembly.mates:
        if m.type is not MateType.press_fit:
            continue
        a, b = split_ref(m.a)[0], split_ref(m.b)[0]
        lo_b = float(param(ctx, int_row, "press_fit_ratio_min")) if int_row is not None else 0.8
        exp, v = expected.get(m.id), pair_overlap(ctx, a, b).volume
        if exp is None or v < lo_b * exp - G.EPS:
            out.append(notice(rule, f"press_fit {m.id} not realised: modelled interference {v:.3f} mm3 vs "
                              f"engine-computed {exp} (band from {lo_b} x)", severity=Severity.ERROR,
                              targets=[a, b, m.id], measured={"overlap_mm3_press": v},
                              method="press-fit realisation (ASM-INT-01 band)"))
    dp = declared_pairs(ctx)
    tol = float(param(ctx, rule, "distance_tol"))
    for a, b in candidate_pairs(ctx, tol):
        if frozenset((a, b)) in dp or pair_overlap(ctx, a, b).volume > vmin(ctx):
            continue                                   # declared, or ASM-INT-01's finding
        d, p1, p2 = pair_distance(ctx, a, b)
        out += check(ctx, rule, {"declared": False, "origin_dist": 0.0, "z_dot": -1.0, "min_dist": d},
                     f"{a} touches {b} without a declared mate (gap {d:.5f}): +-0.2 print accuracy turns it into an "
                     "overlap", targets=[a, b], measured={"gap_mm": d}, at=0.5 * (p1 + p2))
    return out


# --------------------------------------------------------------------------------------------- A3 ASM-CLR-01
def pair_class(ctx: Any, a: str, b: str) -> tuple[str, float]:
    """(pair_class, machined_stack): pcb | moving | machined (both CNC: ISO 2768-m of each part's size) | static."""
    if is_pcb(ctx, a) or is_pcb(ctx, b):
        return "pcb", 0.0
    if is_moving_pair(ctx, a, b):
        return "moving", 0.0
    ca, cb = ctx.contracts.get(a), ctx.contracts.get(b)
    if ca is not None and cb is not None and ca.process is Process.cnc and cb.process is Process.cnc:
        stack = 0.0
        for n in (a, b):
            lo, hi = _aabb(ctx, n)
            stack += std.iso2768(ctx, "m", float(max(hi - lo)))
        return "machined", stack
    return "static", 0.0


def clearance(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs pair_class, min_dist, machined_stack. params c_static, c_moving, c_moving_target, c_pcb,
    machined_margin. Unmated neighbours only (zero-distance contact is ASM-CONTACT-01's, overlap ASM-INT-01's)."""
    th = thresholds(ctx, rule)
    margin = max(float(th["c_static"]), float(th["c_moving"]), float(th["c_pcb"])) + 1.0
    dp = declared_pairs(ctx)
    out = []
    for a, b in candidate_pairs(ctx, margin):
        if frozenset((a, b)) in dp or pair_overlap(ctx, a, b).volume > vmin(ctx):
            continue
        cls, stack = pair_class(ctx, a, b)
        d, p1, p2 = pair_distance(ctx, a, b)
        if d <= G.EPS:
            continue                                   # contact: ASM-CONTACT-01
        req = {"static": th["c_static"], "moving": th["c_moving"], "pcb": th["c_pcb"]}.get(
            cls, stack + float(th["machined_margin"]))
        out += check(ctx, rule, {"pair_class": cls, "min_dist": d, "machined_stack": stack},
                     f"{a} to {b} clearance {d:.3f} < {float(req):.2f} ({cls})", targets=[a, b],
                     measured={"min_dist_mm": d, "shortfall_mm": max(0.0, float(req) - d), "class": cls},
                     at=0.5 * (p1 + p2), fix_hint="add_clearance within the fit class, or move_port")
    return out


# --------------------------------------------------------------------------------------------- A4 ASM-COAX-01
SEARCH_OFFSET, SEARCH_ANGLE = 2.0, 5.0     # method: how far a port's actual cylinder may sit and still be found


CONVEX_AXIS_PORTS = (PortType.shaft, PortType.boss)
CONCAVE_AXIS_PORTS = (PortType.hole_clear, PortType.cbore, PortType.csk, PortType.hole_tap, PortType.hole_selftap,
                      PortType.hole_insert, PortType.bore)


def _geo_axis(ctx, ref: str):
    """Actual cylinder axis at a port in the node frame: the nearest cylinder of the member (BRepAdaptor axis,
    cad.py canonical axis key) within (2 mm, 5 deg) of the port axis.
    Hole / bore / cbore / csk / shaft / boss ports MUST have that cylinder: without one the axis is unknown and
    (None, None, ...) is returned - coax_measure turns it into an infinite offset (ERROR), never the declared axis.
    Only ports that have no cylinder by nature (face, lip, groove, snap, nut trap without a through hole) fall back
    to the declared port axis ('port-axis')."""
    p, member, o, z, _ = world_port(ctx, ref)
    cy = cached(ctx, ("wcyl", member), lambda: G.cylinder_features(ctx.solids[member]))
    want = None
    if p.type in CONVEX_AXIS_PORTS:
        want = False
    elif p.type in CONCAVE_AXIS_PORTS:
        want = True
    cand = find_coaxial(cy, o, z, concave=want, max_offset=SEARCH_OFFSET, max_angle_deg=SEARCH_ANGLE,
                        near=None if p.type is PortType.cbore else 1.0)
    if not cand:
        if want is not None:
            return None, None, o, f"no {'hole' if want else 'convex'} cylinder within {SEARCH_OFFSET:g} mm / " \
                                  f"{SEARCH_ANGLE:g} deg of {ref}", None
        return o, z, o, "port-axis", None
    c = min(cand, key=lambda x: x[0].d)[0] if p.type is PortType.cbore else cand[0][0]
    t = min(max(float(np.dot(o - c.point, c.axis)), c.t_range[0]), c.t_range[1])
    return c.point, c.axis, c.at(t), "BRepAdaptor cylinder", c


def axis_pairs(ctx: Any) -> list[tuple[str, str, str, str]]:
    """(label, port ref a, port ref b, kind) for every axis relation: axis mates and fastener stacks."""
    out = [(m.id, m.a, m.b, m.type.value) for m in ctx.node.assembly.mates if m.type in _AXIS_MATES]
    out += [(f.id, f.head_on, f.thread_in, "fastener") for f in ctx.node.assembly.fasteners]
    return out


def coax_measure(ctx: Any, ra: str, rb: str):
    """(axis_offset, axis_angle_deg, at, method). A port whose cylinder is missing gives inf / inf."""
    p1, d1, c1, m1, _ = _geo_axis(ctx, ra)
    p2, d2, c2, m2, _ = _geo_axis(ctx, rb)
    if p1 is None or p2 is None:
        return math.inf, math.inf, 0.5 * (c1 + c2), f"{m1} / {m2}"
    off, ang = G.line_offset_angle(p1, d1, p2, d2, at=(c1, c2))
    return off, ang, 0.5 * (c1 + c2), f"{m1} / {m2}"


def coaxial(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs axis_offset, axis_angle_deg between the ACTUAL cylinder axes at the two ports. params offset_max,
    angle_max_deg."""
    def one(item):
        label, ra, rb, kind = item
        off, ang, at, how = coax_measure(ctx, ra, rb)
        return check(ctx, rule, {"axis_offset": off, "axis_angle_deg": ang}, f"{kind} {label}: axes {ra} / {rb} "
                     f"offset {off:.3f} mm, angle {ang:.2f} deg ({how})",
                     targets=[split_ref(ra)[0], split_ref(rb)[0], label], at=at, method=how)
    return each(rule, axis_pairs(ctx), one, label=lambda it: it[0])


def hole_pattern(ctx: Any, rule: RuleRow) -> list[Finding]:
    """ASM-HOLEPAT-01 (U, WARN). inputs position_error (clearance hole axis vs thread hole axis), hole_d
    (clearance table d), fastener_d, floating (thread_in is a nut trap). params fixed_divisor."""
    out = []
    for f in ctx.node.assembly.fasteners:
        thread = std.screw_spec_thread(f.spec)
        p1, d1, c1, _, cyl = _geo_axis(ctx, f.head_on)
        p2, d2, c2, _, _ = _geo_axis(ctx, f.thread_in)
        if cyl is None or p2 is None:
            continue                        # no measurable hole axis: ASM-COAX-01 reports it (infinite offset)
        hp = port_of(ctx, *split_ref(f.head_on))
        tp = port_of(ctx, *split_ref(f.thread_in))
        off, _ = G.line_offset_angle(p1, d1, p2, d2, at=(c1, c2))
        out += check(ctx, rule, {"position_error": off, "hole_d": std.clearance(ctx, thread, hp.series or "medium"),
                                 "fastener_d": std.thread_d(thread), "floating": tp.type is PortType.nut_trap},
                     f"{f.id}: hole position error {off:.3f}", targets=[f.id], at=c1)
    return out


# --------------------------------------------------------------------------------------------- A5 ASM-FAST-01
def screw_solid(ctx: Any, st) -> Any:
    """Synthetic ISO 4762 screw in its installed state (CAD_RULES §12.3/§13): head dk x k on the seat, shank d
    through the grip, then the thread hole's diameter over the engagement (an insert is represented by this
    zone, not by a separate solid)."""
    dk, k = std.head(ctx, st.thread)
    parts = [G.cylinder_solid(st.seat, -st.axis, dk / 2, k)]
    if st.length is None:
        raise CheckFail(f"{st.id}: no length")
    g = max(0.0, min(st.grip, st.length))
    if g > 0:
        parts.append(G.cylinder_solid(st.seat, st.axis, st.d / 2, g))
    if st.length - g > 0:
        parts.append(G.cylinder_solid(st.seat + st.axis * g, st.axis, (st.hole_d or st.d) / 2, st.length - g))
    sol = parts[0]
    for p in parts[1:]:
        sol = sol.fuse(p)
    return sol.clean()


def fasteners_installed(ctx: Any, rule: RuleRow) -> list[Finding]:
    """ASM-FAST-01. inputs length_violation / engagement_violation (FAST-LEN-01 / FAST-ENG-01 rows of the same set
    fire for this stack), head_unseated (cbore floor not found, or the head is > 0.01 from its part), screw_clash
    (the synthetic screw overlaps any member by more than the ASM-INT-01 floor)."""
    from cadforge.checks import fasteners as F
    len_row, eng_row = other_row(ctx, "FAST-LEN-01"), other_row(ctx, "FAST-ENG-01")

    def one(f):
        st = F.fastener_stack(ctx, f.id)
        lv = ev = False
        if len_row is not None:
            lv = bool(F.length(_one(ctx, f.id), len_row))
        if eng_row is not None and st.thread_kind not in ("nut", "clear") and st.length is not None:
            ev = bool(F.engagement(_one(ctx, f.id), eng_row))
        dk, k = std.head(ctx, st.thread)
        gap, _, _ = G.distance(G.cylinder_solid(st.seat, -st.axis, dk / 2, k), ctx.solids[st.head_part])
        unseated = (not st.head_seated) or gap > float(method(ctx, rule, "seat_tol", 0.01))
        clashes = []
        if st.length is not None:
            scr = screw_solid(ctx, st)
            for mname, sol in ctx.solids.items():
                if mname != f.id:
                    ov = G.common(scr, sol)
                    if ov.volume > vmin(ctx):
                        clashes.append((mname, ov.volume))
        return check(ctx, rule, {"length_violation": lv, "head_unseated": unseated, "engagement_violation": ev,
                                 "screw_clash": bool(clashes)},
                     f"{f.id}: " + "; ".join(x for x in (
                         "length violates FAST-LEN-01" if lv else "", "engagement violates FAST-ENG-01" if ev else "",
                         f"head not seated (gap {gap:.3f})" if unseated else "",
                         f"screw solid overlaps {[(n, round(v, 3)) for n, v in clashes]}" if clashes else "") if x),
                     targets=[f.id, st.head_part, st.thread_part], at=st.seat)
    return each(rule, ctx.node.assembly.fasteners, one, label=lambda f: f.id)


class _OneFastener:
    """A view of an AsmContext whose node lists only one fastener (to ask a stack rule about one stack)."""

    def __init__(self, ctx, fid):
        self._ctx = ctx
        node = ctx.node.model_copy(deep=False)
        asm = node.assembly.model_copy(update={"fasteners": [f for f in node.assembly.fasteners if f.id == fid]})
        self.node = node.model_copy(update={"assembly": asm})

    def __getattr__(self, k):
        return getattr(self._ctx, k)


def _one(ctx, fid):
    return _OneFastener(ctx, fid)


# --------------------------------------------------------------------------------------------- A6 ASM-DOF-01
def dof(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs underconstrained_undeclared (parts/refs with no mate at all: port mates fix all 6 DOF in the
    closed-form placement, revolute/slider leave the declared one), contradictory (a part driven by 2+ motion
    mates)."""
    ground = ctx.node.assembly.ground
    mated: dict[str, int] = {}
    for m in ctx.node.assembly.mates:
        for r in (m.a, m.b):
            mated[split_ref(r)[0]] = mated.get(split_ref(r)[0], 0) + 1
    frozen = {x for g in (getattr(ctx, "frozen", None) or {}).values() for x in g}
    free = [n for n in list(ctx.node.parts) + list(ctx.node.fixed_refs)
            if n != ground and n not in frozen and not mated.get(n)]
    tree = placement_tree(ctx)
    drivers: dict[str, int] = {}
    for m in ctx.node.assembly.mates:
        if m.type in _MOTION_MATES:
            for r in (m.a, m.b):
                n = split_ref(r)[0]
                if tree.get(n) and tree[n][1] is m:
                    drivers[n] = drivers.get(n, 0) + 1
    contra = [n for n, c in drivers.items() if c > 1]
    if not free and not contra:
        return []
    return check(ctx, rule, {"underconstrained_undeclared": len(free), "contradictory": len(contra)},
                 f"under-constrained (no mate): {free}; driven by 2+ motion mates: {contra}", targets=free + contra)


# --------------------------------------------------------------------------------------------- A7 ASM-SEQ-01
_AXES = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0), "+Z": (0, 0, 1), "-Z": (0, 0, -1)}


def sequence(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs stuck_parts, insertion_dirs. params sweep_steps, max_insertion_dirs, axis_dirs. Disassembly in
    reverse order: each member must translate out (declared insertion axis reversed first, then axis_dirs) over the
    node bbox diagonal in sweep_steps steps without an A1 hit against the members still assembled; a press-fit
    partner may be passed only while the overlap does not grow (out along the press axis)."""
    steps = int(param(ctx, rule, "sweep_steps"))
    floor = vmin(ctx)
    names = members(ctx)
    order = [n for n in ctx.node.assembly.order if n in ctx.solids]
    ground = ctx.node.assembly.ground
    lo = np.min([_aabb(ctx, n)[0] for n in names], 0)
    hi = np.max([_aabb(ctx, n)[1] for n in names], 0)
    diag = float(np.linalg.norm(hi - lo))
    press = {frozenset((split_ref(m.a)[0], split_ref(m.b)[0])) for m in ctx.node.assembly.mates
             if m.type is MateType.press_fit}
    axes = [np.array(_AXES[a], float) for a in param(ctx, rule, "axis_dirs")]
    present = set(names)
    stuck, used, out = [], set(), []
    for n in [x for x in reversed(order) if x != ground]:
        present.discard(n)
        cands = []
        ins = ctx.node.assembly.insertion_axes.get(n)
        if ins is not None:
            v = -np.asarray(ins, float)
            cands.append(v / np.linalg.norm(v))
        cands += [a for a in axes if not any(np.allclose(a, c) for c in cands)]
        allow = {o: pair_overlap(ctx, n, o).volume * (1 + 1e-6) + floor for o in present if frozenset((n, o)) in press}
        ok, blockers = None, set()
        for dvec in cands:
            hit = _sweep_hits(ctx, n, dvec, diag, steps, present, floor, allow)
            if not hit:
                ok = dvec
                break
            blockers |= hit
        if ok is None:
            stuck.append((n, sorted(blockers)))
        else:
            used.add(tuple(np.round(ok, 6)))
    if stuck:
        out += check(ctx, rule, {"stuck_parts": len(stuck), "insertion_dirs": len(used)},
                     f"cannot be removed along the insertion axis or {param(ctx, rule, 'axis_dirs')}: {stuck}",
                     targets=[s[0] for s in stuck], fix_hint="AF-5 re-orders from the disassembly search; else split")
    out += check(ctx, rule, {"stuck_parts": 0, "insertion_dirs": len(used)}, f"{len(used)} distinct insertion "
                 "directions: prefer one top-down axis", measured={"directions": [list(d) for d in sorted(used)]})
    return out


def _sweep_hits(ctx, n, dvec, dist, steps, present, floor, allow=None) -> set[str]:
    hits = set()
    lo0, hi0 = _aabb(ctx, n)
    for k in range(1, steps + 1):
        off = dvec * dist * k / steps
        moved = None
        for o in present:
            if G.bbox_gap((lo0 + off, hi0 + off), _aabb(ctx, o)) > 0:
                continue
            if moved is None:
                moved = G.move(ctx.solids[n], G.translation(off))
            if G.common(moved, ctx.solids[o]).volume > (allow or {}).get(o, floor):
                hits.add(o)
        if hits:
            return hits
    return hits


# --------------------------------------------------------------------------------------------- A8 ASM-ACCESS-01
def tool_access(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs tool_overlap_mm3: common volume of a tool cylinder d = dk + tool_d_add, tool_length long, on the screw
    axis beyond the head, with any member. params tool_d_add, tool_length, volume_max_mm3. D: for a counterbored
    head the cylinder starts at the part surface (a tool wider than the counterbore would otherwise always read as
    blocked by the counterbore wall)."""
    from cadforge.checks.fasteners import fastener_stack
    th = thresholds(ctx, rule)
    out = []
    for f in ctx.node.assembly.fasteners:
        st = fastener_stack(ctx, f.id)
        dk, k = std.head(ctx, st.thread)
        hp, _, ho, _, _ = world_port(ctx, f.head_on)
        start = st.seat - st.axis * k
        if hp.type is PortType.cbore and float(np.dot(ho - start, -st.axis)) > 0:
            start = ho
        tool = G.cylinder_solid(start, -st.axis, (dk + float(th["tool_d_add"])) / 2, float(th["tool_length"]))
        for mname, sol in ctx.solids.items():
            if mname == f.id:
                continue
            ov = G.common(tool, sol)
            out += check(ctx, rule, {"tool_overlap_mm3": ov.volume}, f"{f.id}: tool access blocked by {mname} "
                         f"({ov.volume:.2f} mm3)", targets=[f.id, mname], at=ov.centroid, method=ov.method)
    return out


# --------------------------------------------------------------------------------------------- A9 ASM-MOTION-01
def motion(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs clash_poses, clearance_violations, missing_end_contacts (always 0 here: end-pose seats are the
    loop-closing face mates ASM-CONTACT-01 verifies at pose 0). params revolute_step_deg, slider_step_mm.
    The moving subtree of every revolute/slider mate is re-placed at every step and both range limits (the current
    placement is pose 0; range values are relative to it); an A1 hit (ASM-INT-01 floor) is a clash pose, an
    undeclared moving pair closer than ASM-CLR-01 c_moving a clearance violation."""
    vstep = float(param(ctx, rule, "revolute_step_deg"))
    sstep = float(param(ctx, rule, "slider_step_mm"))
    floor = vmin(ctx)
    clr = other_row(ctx, "ASM-CLR-01")
    cmov = float(param(ctx, clr, "c_moving")) if clr is not None else float(profile_value(ctx, "gap_per_side.running"))
    dp = declared_pairs(ctx)
    out = []
    for m, mov in moving_sets(ctx):
        pa, a, oa, za, _ = world_port(ctx, m.a)
        axis = G.xform_dir(ctx.placements[a], m.axis) if m.axis is not None else za
        lo, hi = m.range
        step = vstep if m.type is MateType.revolute else sstep
        poses = sorted(set([lo, hi] + list(np.arange(math.ceil(lo / step) * step, hi, step))))
        static = [n for n in ctx.solids if n not in mov]
        clashes, clrs = [], []
        for v in poses:
            if abs(v) < 1e-9:
                continue                       # pose 0 is the assembled state: A1-A3 already judge it
            T = G.rot_about(oa, axis, v) if m.type is MateType.revolute else G.translation(axis * v)
            for n in mov:
                if n not in ctx.solids:
                    continue
                s = G.move(ctx.solids[n], T)
                slo, shi = G.bbox(s)
                for o in static:
                    if G.bbox_gap((slo, shi), _aabb(ctx, o)) > cmov:
                        continue
                    ov = G.common(s, ctx.solids[o])
                    if ov.volume > floor:
                        clashes.append((float(v), n, o, ov.volume))
                        continue
                    if frozenset((n, o)) in dp:
                        continue
                    d, _, _ = G.distance(s, ctx.solids[o])
                    if d < cmov - G.EPS:
                        clrs.append((float(v), n, o, d))
        unit = "deg" if m.type is MateType.revolute else "mm"
        out += check(ctx, rule, {"clash_poses": len({c[0] for c in clashes}), "clearance_violations": len(clrs),
                                 "missing_end_contacts": 0},
                     f"motion {m.id}: clashes at {sorted({c[0] for c in clashes})} {unit} "
                     f"{sorted({(c[1], c[2]) for c in clashes})}; clearance < {cmov:g} at "
                     f"{sorted({c[0] for c in clrs})} {unit}", targets=sorted(mov) + [m.id],
                     measured={"clash_poses": sorted({c[0] for c in clashes}),
                               "max_overlap_mm3": max((c[3] for c in clashes), default=0.0),
                               "min_dist_mm": min((c[3] for c in clrs), default=math.inf)})
    return out


# --------------------------------------------------------------------------------------------- A10 ASM-KEEPOUT-01
def keepout_solids(ctx: Any) -> list[tuple[str, str, Any]]:
    """(keepout name, owner, solid in the node frame): ctx.keepouts (engine: swept volumes, PCB zones) plus the
    keepout ports of every placed member (contracts and ref_ports; extents as in part.keepout_solid, defaults
    5 mm in / 1 mm out)."""
    from cadforge.checks.part import keepout_solid
    out = [(k, ctx.keepout_owner.get(k, ""), s) for k, s in (ctx.keepouts or {}).items()]
    for member in ctx.solids:
        ports = dict(ctx.contracts[member].ports) if member in ctx.contracts else {}
        ports.update(getattr(ctx, "ref_ports", {}).get(member, {}))
        for pname, p in ports.items():
            if p.type is PortType.keepout and member in ctx.placements:
                out.append((f"{member}.{pname}", member, G.move(keepout_solid(p, 5.0, 1.0), ctx.placements[member])))
    return out


def keepout(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs overlap_mm3 (keepout x any member except its owner). params volume_max_mm3."""
    out = []
    for kname, owner, ks in keepout_solids(ctx):
        klo, khi = G.bbox(ks)
        for mname, sol in ctx.solids.items():
            if mname == owner or G.bbox_gap((klo, khi), _aabb(ctx, mname)) > 0:
                continue
            ov = G.common(ks, sol)
            out += check(ctx, rule, {"overlap_mm3": ov.volume}, f"keepout {kname} blocked by {mname} "
                         f"({ov.volume:.3f} mm3)", targets=[kname, mname], at=ov.centroid, at_bbox=ov.bbox,
                         method=ov.method)
    return out


# --------------------------------------------------------------------------------------------- A11 ASM-ENV-01
def envelope_budget(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs excess_mm (each leaf solid vs node.budget.envelope, in the frame ctx.budget_frame maps the node
    frame into; identity by default), plan_overlaps (0: the plan-time clash gate is cadforge.validate's). params tol."""
    if ctx.node.budget is None:
        return []
    env = ctx.node.budget.envelope
    emin, emax = np.asarray(env.min, float), np.asarray(env.max, float)
    out = []
    for n, s in ctx.solids.items():
        sol = G.move(s, ctx.budget_frame) if ctx.budget_frame is not None else s
        lo, hi = G.bbox(sol)
        exc = float(max((emin - lo).max(), (hi - emax).max(), 0.0))
        out += check(ctx, rule, {"excess_mm": exc, "plan_overlaps": 0}, f"{n} is outside the envelope budget by "
                     f"{exc:.3f} mm", targets=[n], measured={"excess_mm": exc, "bbox": [lo.tolist(), hi.tolist()]},
                     limit={"budget": [emin.tolist(), emax.tolist()]}, at_bbox=(lo, hi))
    return out


# --------------------------------------------------------------------------------------------- A12 ASM-STACK-01
def stack(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs nominal, sum_tol: one tolerance per member of the declared gap - printed: fdm_feature_tol (profile
    accuracy), machined: ISO 2768-machined_class for the part size; fixed refs 0 (no purchased-part tolerance is
    tabulated: UNVERIFIED). ERROR when the worst case closes; otherwise INFO with the RSS."""
    ft = float(param(ctx, rule, "fdm_feature_tol"))
    cls = str(param(ctx, rule, "machined_class"))
    out = []
    for g in ctx.node.assembly.functional_gaps:
        tols = []
        for ref in g.between:
            member = split_ref(ref)[0]
            c = ctx.contracts.get(member)
            if c is None:
                tols.append(0.0)
            elif c.process is Process.fdm:
                tols.append(ft)
            else:
                lo, hi = _aabb(ctx, member)
                tols.append(std.iso2768(ctx, cls, float(max(hi - lo))))
        rss = g.nominal - math.sqrt(sum(t * t for t in tols))
        out += check(ctx, rule, {"nominal": g.nominal, "sum_tol": sum(tols)},
                     f"gap {g.id}: nominal {g.nominal:g}, worst case {g.nominal - sum(tols):.3f}, RSS {rss:.3f}",
                     targets=[split_ref(r)[0] for r in g.between] + [g.id],
                     measured={"worst_case_mm": g.nominal - sum(tols), "rss_mm": rss,
                               "shortfall_mm": max(0.0, sum(tols) - g.nominal)})
    return out


# --------------------------------------------------------------------------------------------- A13 ASM-DFA-01
def dfa(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs n_parts, n_min (parts with at least one Boothroyd-Dewhurst 'yes'; at least 1). params n_ratio_max,
    efficiency_factor. A part with all three answers 'no' is reported as a merge candidate (INFO notice).
    A part without dfma answers cannot be judged -> CHECK-FAIL."""
    parts = [p for p in ctx.node.parts if p in ctx.contracts]
    out, nmin = [], 0
    for p in parts:
        d = ctx.contracts[p].dfma
        if d is None:
            raise CheckFail(f"ASM-DFA-01: {p} has no dfma answers")
        if d.moves_relative or d.different_material or d.separate_for_service:
            nmin += 1
        else:
            out.append(notice(rule, f"{p}: all three DFA answers 'no' -> merge candidate", targets=[p]))
    nmin = max(1, nmin)
    out += check(ctx, rule, {"n_parts": len(parts), "n_min": nmin}, f"N {len(parts)} > "
                 f"{param(ctx, rule, 'n_ratio_max')} x Nmin {nmin}: merge parts")
    return out


# --------------------------------------------------------------------------------------------- A14 ASM-PCB-01
def pcb(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs min_wall_dist (PCB to printed/machined material in a clearance band around the board outline: local
    bbox + wall_clearance laterally, board bottom + 0.01 to top - seats under the board are outside the band by
    construction; inf when the band is empty), keepout_center_offset (each PCB connector keepout port vs the
    nearest parallel keepout port of another member within 10 mm, perpendicular to z; 0 if none), holes_not_coaxial
    (coaxial/fastener relations of the PCB failing the ASM-COAX-01 row). params wall_clearance, keepout_center_tol."""
    c = float(param(ctx, rule, "wall_clearance"))
    coax_row = other_row(ctx, "ASM-COAX-01")
    out = []
    for name in ctx.solids:
        if not is_pcb(ctx, name):
            continue
        M = G.mat_np(ctx.placements.get(name))
        local = G.move(ctx.solids[name], np.linalg.inv(M))
        lo, hi = G.bbox(local)
        band = G.box_in_frame(M, lo[0] - c, hi[0] + c, lo[1] - c, hi[1] + c, lo[2] + 0.01, hi[2])
        wall_d, wall_at, who = math.inf, None, None
        for mname, sol in ctx.solids.items():
            if mname == name or mname not in ctx.contracts:
                continue
            inter = G.as_cq(band).intersect(G.as_cq(sol))
            if G.volume(inter) > vmin(ctx):
                d, p1, p2 = G.distance(ctx.solids[name], inter)
                if d < wall_d:
                    wall_d, wall_at, who = d, 0.5 * (p1 + p2), mname
        offs = []
        for pname, p in getattr(ctx, "ref_ports", {}).get(name, {}).items():
            if p.type is not PortType.keepout:
                continue
            o, z, _ = port_frame(p)
            wo, wz = G.xform_point(M, o), G.xform_dir(M, z)
            best = None
            for mname, cc in ctx.contracts.items():
                if mname not in ctx.placements:
                    continue
                for qn, q in cc.ports.items():
                    if q.type is PortType.keepout:
                        qo, qz, _ = port_frame(q)
                        Wq, Wz = G.xform_point(ctx.placements[mname], qo), G.xform_dir(ctx.placements[mname], qz)
                        if abs(float(np.dot(Wz, wz))) >= 0.99:
                            off = G.point_line_distance(Wq, wo, wz)
                            if off <= 10.0 and (best is None or off < best[0]):
                                best = (off, f"{mname}.{qn}")
            offs.append((pname, best))
        bad_coax = 0
        if coax_row is not None:
            for label, ra, rb, kind in axis_pairs(ctx):
                if name in (split_ref(ra)[0], split_ref(rb)[0]):
                    off, ang, _, _ = coax_measure(ctx, ra, rb)
                    if check(ctx, coax_row, {"axis_offset": off, "axis_angle_deg": ang}, ""):
                        bad_coax += 1
        worst_off = max((b[0] for _, b in offs if b is not None), default=0.0)
        missing = [pn for pn, b in offs if b is None]
        out += check(ctx, rule, {"min_wall_dist": wall_d, "keepout_center_offset": worst_off,
                                 "holes_not_coaxial": bad_coax},
                     f"PCB {name}: wall {who} at {wall_d:.3f} (min {c:g}); connector keepout offset {worst_off:.3f}; "
                     f"{bad_coax} mounting relation(s) not coaxial", targets=[name] + ([who] if who else []),
                     at=wall_at)
        for pn in missing:
            out.append(notice(rule, f"PCB connector {name}.{pn} has no matching enclosure opening keepout "
                              "(ASM-KEEPOUT-01 judges whether it is blocked)", severity=Severity.WARN,
                              targets=[name, pn]))
    return out
