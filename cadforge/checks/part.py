"""Part integrity and spec conformance (CAD_RULES §3).

Rule ids owned here: PART-VALID-01, PART-SPEC-01, PART-SPEC-02, PART-PORT-01, PART-HYG-01.

All in the part's LOCAL frame (contract frame). Each function measures the row's declared `inputs` and lets
cadforge.rules.classify judge them (see cadforge.checks.base). Expected hole sizes come from the tables
(cadforge.checks.std), never from the contract text.
"""
from __future__ import annotations

import ast
import math
from typing import Any

import numpy as np

from forge_interfaces.cad import FDM_FITS, PortType, Process, RuleRow
from forge_interfaces.findings import Finding

from cadforge.checks import geom as G
from cadforge.checks import std
from cadforge.checks.base import (axial_extent_from, cached, check, each, find_coaxial, method, notice, other_row,
                                  param, part_cyls, part_mesh, part_name, port_frame, profile_conf, profile_value)
from cadforge.checks.geom import CheckFail


# --------------------------------------------------------------------------------------------- PART-VALID-01
def valid(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs n_solids, is_valid, watertight, volume_mm3. params solids_required, tess_tol."""
    n = len(G.solids(ctx.shape))
    ok = G.is_valid(ctx.shape)
    v = G.volume(ctx.shape)
    wt = False
    if n >= 1 and v > 0:
        try:
            wt = bool(part_mesh(ctx, oriented=False, tol=float(param(ctx, rule, "tess_tol"))).mesh.is_watertight)
        except CheckFail:
            wt = False
    vals = {"n_solids": n, "is_valid": ok, "watertight": wt, "volume_mm3": v}
    need = param(ctx, rule, "solids_required")
    why = [w for w, bad in ((f"{n} solids (need {need}): union everything", n != need),
                            ("BRepCheck_Analyzer: not valid", not ok), ("tessellation not watertight", not wt),
                            (f"volume {v:.3f} <= 0", v <= 0)) if bad]
    return check(ctx, rule, vals, "; ".join(why) or "invalid part", targets=[part_name(ctx)])


# --------------------------------------------------------------------------------------------- PART-SPEC-01
def envelope(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs excess_mm (largest bbox excess over the contract envelope, part frame). params tol."""
    lo, hi = G.bbox(ctx.shape)
    emin, emax = np.asarray(ctx.contract.envelope.min, float), np.asarray(ctx.contract.envelope.max, float)
    below, above = emin - lo, hi - emax
    worst = float(max(below.max(), above.max(), 0.0))
    axes = [a for a, b, c in zip("xyz", below, above) if max(b, c) > 0]
    return check(ctx, rule, {"excess_mm": worst}, f"bbox outside the envelope by {worst:.3f} mm on {','.join(axes)}",
                 targets=[part_name(ctx)], measured={"excess_mm": worst, "bbox": [lo.tolist(), hi.tolist()]},
                 limit={"envelope": [emin.tolist(), emax.tolist()]}, at=np.where(above > below, hi, lo),
                 at_bbox=(lo, hi))


# --------------------------------------------------------------------------------------------- PART-SPEC-02
_HOLE_KINDS = {"hole", "holes", "through_hole"}
_BOSS_KINDS = {"boss", "pin", "standoff", "post"}
_OPENING_KINDS = {"vent_slot", "vent", "slot", "opening", "window", "cutout"}
MIN_ARC_DEG = 260.0            # method: a "round hole/boss" covers >= 260 deg (teardrops cover 270)


def no_feature_deletion(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs features_missing, underfilled_axes, has_last_accepted, contract_changed, volume_ratio.
    params min_fill_default, volume_ratio_min.
    Feature counts are BODY GEOMETRY only - never ports, never the contract's own declarations:
      hole / boss kinds: distinct round cylinder features (>= min_arc_deg), coaxial cylinders that touch along the
        axis grouped into ONE (a counterbore and its clearance hole, a stepped bore); features the harness stamped
        at ports (features.py tags: hole_clear, cbore, insert, tap, ... and their bosses) are excluded - they prove
        nothing about the body;
      opening kinds (vent slots, slots, windows): distinct non-circular THROUGH-openings in planar walls minus
        keepout cut-outs;
      lip: lip ports whose lip is MEASURED - part material beyond the lip port plane along +z (the FIT-FDM-01 lip);
      snap_hook: snap_hook ports whose cantilever is MEASURED (cadforge.checks.fdm.snap_beam); with no port of
        that type there is nothing to measure from -> CHECK-FAIL;
      any other kind: no geometric counter -> CHECK-FAIL (never a silent pass, never counted from ports or tags).
    `last_accepted_volume` is only set by the caller when the contract has not changed (contract_changed = False).
    One uncountable kind does not drop the other findings (CHECK-FAIL carries them)."""
    arc = float(method(ctx, rule, "min_arc_deg", MIN_ARC_DEG))
    tg = [part_name(ctx)]
    base = {"features_missing": 0, "underfilled_axes": 0, "has_last_accepted": False, "contract_changed": False,
            "volume_ratio": 1.0}

    def one(req):
        n = _count_kind(ctx, rule, req.kind, arc)
        if n is None:
            raise CheckFail(f"no geometric counter for feature kind {req.kind!r} (counted kinds: "
                            f"{sorted(_HOLE_KINDS | _BOSS_KINDS | _OPENING_KINDS | {'lip', 'snap_hook'})})")
        return check(ctx, rule, {**base, "features_missing": max(0, req.count - n)},
                     f"features_required {req.kind}: found {n} of {req.count} in the body", targets=tg,
                     measured={"kind": req.kind, "found": n}, limit={"required": req.count},
                     fix_hint=f"model all {req.count} {req.kind} (never pass a check by deleting features)")
    fail = None
    try:
        out = each(rule, ctx.contract.features_required, one, label=lambda r: f"features_required {r.kind}")
    except CheckFail as e:
        out, fail = list(e.findings), e
    lo, hi = G.bbox(ctx.shape)
    span = hi - lo
    esz = np.asarray(ctx.contract.envelope.size, float)
    fill = np.asarray(ctx.contract.min_fill or (param(ctx, rule, "min_fill_default"),) * 3, float)
    under = [ax for i, ax in enumerate("xyz") if span[i] < fill[i] * esz[i] - G.EPS]
    if under:
        out += check(ctx, rule, {**base, "underfilled_axes": len(under)},
                     f"bbox span below min_fill x envelope on {','.join(under)}", targets=tg,
                     measured={"span": span.tolist()}, limit={"min_span": (fill * esz).tolist()})
    if ctx.last_accepted_volume:
        v = G.volume(ctx.shape)
        ratio = v / float(ctx.last_accepted_volume)
        out += check(ctx, rule, {**base, "has_last_accepted": True, "volume_ratio": ratio},
                     f"volume {v:.0f} is {ratio:.2f} x the last accepted build with an unchanged contract", targets=tg,
                     measured={"volume_mm3": v, "volume_ratio": ratio})
    if fail is not None:
        raise CheckFail(str(fail), findings=out)
    return out


_STAMPED_CYL_KINDS = {"hole_clear", "cbore", "csk", "hole_tap", "hole_selftap", "hole_insert", "nut_trap", "bore"}
AXIS_GROUP_TOL = 0.01          # method: coaxial cylinders within this (mm) of one axis line are one feature ...
AXIS_GROUP_GAP = 0.05          # ... when their axial extents touch or overlap within this (mm)


def body_cylinder_features(ctx: Any, concave: bool, arc: float) -> list[list[G.CylFeature]]:
    """Round cylinder features of the BODY, grouped: coaxial cylinders whose axial extents touch (a counterbore and
    its clearance hole) are one group; groups on the axis of a feature the harness stamped (features.py tag of a
    stamped port: origin + axis, the cut along -z for its depth / the boss below the origin) are excluded."""
    cyls = [c for c in part_cyls(ctx) if c.concave == concave and c.is_full(arc)]
    parent = list(range(len(cyls)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(cyls):
        for j in range(i + 1, len(cyls)):
            b = cyls[j]
            if abs(abs(float(np.dot(a.axis, b.axis))) - 1.0) > 1e-6:
                continue
            if G.point_line_distance(b.point, a.point, a.axis) > AXIS_GROUP_TOL:
                continue
            s = 1.0 if float(np.dot(a.axis, b.axis)) > 0 else -1.0
            off = float(np.dot(b.point - a.point, a.axis))
            bt = sorted((off + s * b.t_range[0], off + s * b.t_range[1]))
            if bt[0] <= a.t_range[1] + AXIS_GROUP_GAP and bt[1] >= a.t_range[0] - AXIS_GROUP_GAP:
                parent[find(j)] = find(i)
    groups: dict[int, list[G.CylFeature]] = {}
    for i, c in enumerate(cyls):
        groups.setdefault(find(i), []).append(c)
    lo, hi = G.bbox(ctx.shape)
    big = float(np.linalg.norm(hi - lo)) + 1.0
    stamped = []
    for t in ctx.tags or []:
        if t.get("kind") in _STAMPED_CYL_KINDS and t.get("origin") is not None and t.get("axis") is not None:
            z = np.asarray(t["axis"], float)
            z = z / np.linalg.norm(z)
            reach = max(float(t.get("depth") or 0.0), float(t.get("boss_h") or 0.0)) or big
            stamped.append((np.asarray(t["origin"], float), z, reach + 1.0))

    def is_stamped(c: G.CylFeature) -> bool:
        for o, z, reach in stamped:
            if abs(abs(float(np.dot(c.axis, z))) - 1.0) > 1e-4 or G.point_line_distance(o, c.point, c.axis) > 0.05:
                continue
            t_o = float(np.dot(o - c.point, c.axis))
            s = 1.0 if float(np.dot(c.axis, z)) > 0 else -1.0
            seg = sorted((t_o + s * 1.0, t_o - s * reach))         # from 1 mm outside the mouth down the cut
            if c.t_range[0] <= seg[1] and c.t_range[1] >= seg[0]:
                return True
        return False
    return [g for g in groups.values() if not any(is_stamped(c) for c in g)]


def lip_material(ctx: Any, p) -> float:
    """Volume of the part beyond a lip port's plane along +z (the lip FIT-FDM-01 measures)."""
    def mk():
        o, z, x = port_frame(p)
        lo, hi = G.bbox(ctx.shape)
        big = float(np.linalg.norm(hi - lo)) + 10.0
        half = G.box_in_frame(G.frame_matrix(o, z, x), -big, big, -big, big, 1e-4, big)
        return G.volume(G.as_cq(ctx.shape).intersect(half))
    return cached(ctx, ("lip_material", tuple(p.origin), tuple(p.z)), mk)


def _count_kind(ctx, rule, kind: str, arc: float) -> int | None:
    if kind in _HOLE_KINDS:
        return len(body_cylinder_features(ctx, True, arc))
    if kind in _BOSS_KINDS:
        return len(body_cylinder_features(ctx, False, arc))
    if kind in _OPENING_KINDS:
        return len(openings(ctx, float(method(ctx, rule, "opening_pair_tol", 0.5))))
    if kind == "lip":                       # measured at the lip ports; no lip port = nothing to measure from
        lips = [p for p in ctx.contract.ports.values() if p.type is PortType.lip]
        vmin = float(method(ctx, rule, "lip_min_volume_mm3", 1.0))
        return sum(1 for p in lips if lip_material(ctx, p) > vmin) if lips else None
    if kind == "snap_hook":
        from cadforge.checks.fdm import snap_beam
        hooks = [p for p in ctx.contract.ports.values() if p.type is PortType.snap_hook]
        return sum(1 for p in hooks if snap_beam(ctx, p)["present"]) if hooks else None
    return None


def openings(ctx: Any, pair_tol: float) -> list[dict]:
    """Distinct non-circular THROUGH-openings in planar walls: inner wires of planar faces, grouped across a wall
    by projecting their centroids along the face normal; a group counts only if it holds two antiparallel faces
    (both sides of the wall) - the footprint of a protrusion (the wall-top ring around a lip) has no antiparallel
    partner. Keepout cut-outs are excluded. Blind pockets are not openings."""
    def mk():
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.BRepGProp import BRepGProp
        from OCP.BRepTools import BRepTools
        from OCP.GeomAbs import GeomAbs_Circle
        from OCP.GProp import GProp_GProps
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_WIRE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        recs = []
        for pf in G.planar_faces(ctx.shape):
            outer = BRepTools.OuterWire_s(pf.face)
            ex = TopExp_Explorer(pf.face, TopAbs_WIRE)
            while ex.More():
                w = TopoDS.Wire_s(ex.Current())
                ex.Next()
                if w.IsSame(outer):
                    continue
                ee = TopExp_Explorer(w, TopAbs_EDGE)
                all_circ, n_e = True, 0
                while ee.More():
                    n_e += 1
                    if BRepAdaptor_Curve(TopoDS.Edge_s(ee.Current())).GetType() != GeomAbs_Circle:
                        all_circ = False
                    ee.Next()
                if all_circ and n_e <= 2:
                    continue                    # a round hole (counted by the cylinder classifier)
                g = GProp_GProps()
                BRepGProp.LinearProperties_s(w, g)
                c = g.CentreOfMass()
                recs.append({"c": np.array([c.X(), c.Y(), c.Z()]), "n": pf.normal})
        kos = [port_frame(p) + (p,) for p in ctx.contract.ports.values() if p.type is PortType.keepout]
        keep = []
        for r in recs:
            if not any(abs(abs(float(np.dot(r["n"], z))) - 1) < 1e-3
                       and G.point_line_distance(r["c"], o, z) <= max(p.size) / 2 + p.clearance + pair_tol
                       for o, z, _x, p in kos):
                keep.append(r)
        groups: list[list[dict]] = []
        for r in keep:
            for g_ in groups:
                h = g_[0]
                if abs(abs(float(np.dot(h["n"], r["n"]))) - 1) < 1e-3 and \
                        G.point_line_distance(r["c"], h["c"], h["n"]) <= pair_tol:
                    g_.append(r)
                    break
            else:
                groups.append([r])
        through = [g_ for g_ in groups if any(float(np.dot(a["n"], b["n"])) < -0.999 for a in g_ for b in g_)]
        return [{"at": g_[0]["c"], "faces": len(g_)} for g_ in through]
    return cached(ctx, ("openings", pair_tol), mk)


# --------------------------------------------------------------------------------------------- PART-PORT-01
_HOLE_PORTS = {PortType.hole_clear, PortType.cbore, PortType.hole_tap, PortType.hole_selftap,
               PortType.hole_insert, PortType.bore}
SEARCH_OFFSET, SEARCH_ANGLE = 2.0, 5.0      # method: how far off-axis a candidate cylinder is still reported
FACE_PLANE_TOL = 0.02                       # method: a face plane "passes the origin" within this (= hole offset)


def expected_hole_d(ctx: Any, p) -> tuple[float, Any]:
    """(table diameter of the hole a port must have, its confidence) - AF-1 sizes. Clearance holes use THE
    FAST-CLR-01 expectation (fasteners.clearance_expected: ISO 273 + FDM hole compensation), so the two rules can
    never disagree about one hole."""
    t = p.type
    if t in (PortType.hole_clear, PortType.cbore):
        from cadforge.checks.fasteners import clearance_expected
        e = clearance_expected(ctx, p)
        return e["d"], e["conf"]
    if t is PortType.hole_tap:
        return std.tap(ctx, p.thread), std.conf(ctx, "tap_drill", p.thread)
    if t is PortType.hole_selftap:
        return std.self_tap(ctx, p.thread)["pilot"], std.conf(ctx, "self_tap", p.thread)
    if t is PortType.hole_insert:
        return float(std.insert(ctx, p.insert)["hole"]), std.conf(ctx, "heat_set_insert", p.insert)
    if t is PortType.bore:
        if ctx.contract.process is Process.fdm and p.fit in FDM_FITS:
            return (float(p.d) + 2.0 * float(profile_value(ctx, f"gap_per_side.{p.fit}")),
                    profile_conf(ctx, f"gap_per_side.{p.fit}"))
        return float(p.d), None
    raise CheckFail(f"no hole size rule for port type {t.value}")


def _port_vals(**kw) -> dict:
    base = {"port_kind": "hole", "normal_dot": 1.0, "axis_offset": 0.0, "axis_angle_deg": 0.0,
            "diameter_error": 0.0, "depth_shortfall": 0.0, "common_volume_mm3": 0.0}
    base.update(kw)
    return base


def ports(ctx: Any, rule: RuleRow) -> list[Finding]:
    """PART-PORT-01. inputs port_kind (face|hole|shaft|keepout), normal_dot, axis_offset, axis_angle_deg,
    diameter_error, depth_shortfall, common_volume_mm3. params face_normal_dot_min, axis_offset_max,
    axis_angle_max_deg, diameter_tol, keepout_volume_max_mm3.
    face: the best outward normal . port z among planar faces through the origin that SUPPORT it (face_support:
    the origin lies on a face - inside its outer boundary, a hole in the face allowed - or inside the convex hull
    of a coplanar group of faces, the multi-boss datum seat of HARNESS_DESIGN §3.3.4); -1 if none;
    hole/bore: the coaxial concave cylinder with the smallest diameter error (a cbore's clearance hole is looked
    for along the whole axis: it starts at the counterbore floor); nut_trap: across-flats error of the hex walls;
    shaft/boss: convex cylinder; keepout: OCCT common volume of the keepout prism with the part.
    lip/groove/snap ports have no PART-PORT-01 test (FIT-FDM-01 / FDM-SNAP-01 verify them); csk is FAST-CSK-01."""
    cyls = part_cyls(ctx)
    off_max = float(param(ctx, rule, "axis_offset_max"))
    ang_max = float(param(ctx, rule, "axis_angle_max_deg"))

    def one(item):
        name, p = item
        o, z, _ = port_frame(p)
        tg = [part_name(ctx), name]
        t = p.type
        if t is PortType.face:
            ptol = float(method(ctx, rule, "face_plane_tol", FACE_PLANE_TOL))
            nd, _faces, how = face_support(ctx, o, z, ptol)
            return check(ctx, rule, _port_vals(port_kind="face", normal_dot=nd),
                         f"face port {name}: no planar face through {list(o)} with outward normal {list(z)} "
                         f"(best dot {nd:.5f}; {how})", targets=tg, at=o)
        if t in _HOLE_PORTS or t is PortType.nut_trap:
            return _hole_port(ctx, rule, name, p, cyls, o, z, off_max, ang_max, tg)
        if t in (PortType.shaft, PortType.boss):
            want = float(p.d) if p.d is not None else (float(p.boss) if isinstance(p.boss, (int, float)) else None)
            if want is None:
                return []
            cand = find_coaxial(cyls, o, z, concave=False, max_offset=SEARCH_OFFSET, max_angle_deg=SEARCH_ANGLE,
                                near=0.5)
            vals, _c = _best(cand, want, "shaft", off_max, ang_max)
            return check(ctx, rule, vals, f"{t.value} port {name}: no convex cylinder d{want:g} on the port axis",
                         targets=tg, at=o, limit={"d": want})
        if t is PortType.keepout:
            ko = keepout_solid(p, float(method(ctx, rule, "keepout_depth_in", 5.0)),
                               float(method(ctx, rule, "keepout_depth_out", 1.0)))
            ov = G.common(ctx.shape, ko)
            return check(ctx, rule, _port_vals(port_kind="keepout", common_volume_mm3=ov.volume),
                         f"keepout {name} blocked by {ov.volume:.2f} mm3 of material", targets=tg,
                         measured={"overlap_mm3": ov.volume}, at=ov.centroid, at_bbox=ov.bbox, method=ov.method)
        return []
    return each(rule, list(ctx.contract.ports.items()), one, label=lambda it: it[0])


def _outline_points(face, n_curve: int = 24) -> list[np.ndarray]:
    """Points along a face's OUTER wire (lines: their vertices; curves: n_curve samples per edge)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepTools import BRepTools
    from OCP.GeomAbs import GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    pts = []
    ex = TopExp_Explorer(BRepTools.OuterWire_s(face), TopAbs_EDGE)
    while ex.More():
        cv = BRepAdaptor_Curve(TopoDS.Edge_s(ex.Current()))
        u0, u1 = cv.FirstParameter(), cv.LastParameter()
        k = 2 if cv.GetType() == GeomAbs_Line else n_curve
        for u in np.linspace(u0, u1, k):
            q = cv.Value(float(u))
            pts.append(np.array([q.X(), q.Y(), q.Z()]))
        ex.Next()
    return pts


def face_support(ctx: Any, o, z, ptol: float) -> tuple[float, list, str]:
    """(best outward normal . z, the supporting faces, how) over the planar faces whose plane passes within ptol of
    the origin o. A coplanar group of faces with one outward normal SUPPORTS the origin when (a) o lies inside one
    face's outer boundary (projected; a hole in that face allowed: a seat around a clearance hole), or (b) o lies
    inside the convex hull of the group's outlines (a datum seat on several faces, e.g. the PCB seat on 4 boss tops
    of HARNESS_DESIGN §3.3.4). A plane that merely passes the origin while the material is elsewhere supports
    nothing (-1)."""
    from shapely.geometry import MultiPoint, Point, Polygon
    o = np.asarray(o, float)
    z = np.asarray(z, float) / np.linalg.norm(z)
    groups: dict[tuple, list] = {}
    for f in G.planar_faces(ctx.shape):
        if abs(float(np.dot(o - f.point, f.normal))) <= ptol:
            groups.setdefault(tuple(np.round(f.normal, 4)), []).append(f)
    best, best_faces, how = -1.0, [], None
    why = "no planar face through the origin's plane"
    for key, fs in groups.items():
        n = np.asarray(key, float) / np.linalg.norm(key)
        e1, e2 = G._perp_basis(n)
        to2 = lambda q: (float(np.dot(q - o, e1)), float(np.dot(q - o, e2)))  # noqa: E731
        origin2 = Point(0.0, 0.0)
        allpts, on = [], None
        for f in fs:
            pts = [to2(q) for q in cached(ctx, ("outline", f.idx), lambda f=f: _outline_points(f.face))]
            allpts += pts
            if len(pts) >= 3 and on is None:
                pg = Polygon(pts).buffer(0)
                if pg.buffer(ptol).contains(origin2):
                    on = "origin on a face"
        if on is None and len(allpts) >= 3 and MultiPoint(allpts).convex_hull.buffer(ptol).contains(origin2):
            on = f"origin inside the convex hull of {len(fs)} coplanar face(s)"
        if on is None:
            why = f"the plane passes the origin but no face (or coplanar group) around it: {len(fs)} face(s) elsewhere"
            continue
        d = float(np.dot(n, z))
        if d > best:
            best, best_faces, how = d, fs, on
    return best, best_faces, (how or why)


def _best(cand, want: float, kind: str, off_max: float, ang_max: float):
    """(port values, chosen cylinder) from the best candidate: within the axis tolerance the one with the smallest
    diameter error; else the nearest off-axis one; none -> infinite errors."""
    if not cand:
        return _port_vals(port_kind=kind, axis_offset=math.inf, diameter_error=math.inf), None
    on_axis = [c for c in cand if c[1] <= off_max + G.EPS and c[2] <= ang_max + G.EPS]
    if on_axis:
        c, off, ang = min(on_axis, key=lambda x: abs(x[0].d - want))
    else:
        c, off, ang = cand[0]
    return _port_vals(port_kind=kind, axis_offset=off, axis_angle_deg=ang, diameter_error=c.d - want), c


def _hole_port(ctx, rule, name, p, cyls, o, z, off_max, ang_max, tg) -> list[Finding]:
    if p.type is PortType.nut_trap:
        s, _m = std.nut(ctx, p.thread)
        af_want = s + 2.0 * float(profile_value(ctx, "gap_per_side.tight"))
        meas = hex_af(ctx.shape, o, z, af_want)
        err = math.inf if meas is None else meas - af_want
        return check(ctx, rule, _port_vals(port_kind="hole", diameter_error=err),
                     f"nut trap {name}: across flats {meas} vs {af_want:.2f} (s + 2 x tight)", targets=tg, at=o,
                     limit={"af": af_want}, value_conf={"diameter_error": std.conf(ctx, "iso4032_nut", p.thread)})
    want, wconf = expected_hole_d(ctx, p)
    near = None if p.type is PortType.cbore else 0.5
    cand = find_coaxial(cyls, o, z, concave=True, max_offset=SEARCH_OFFSET, max_angle_deg=SEARCH_ANGLE, near=near)
    if p.type is PortType.cbore:                                   # the clearance hole, not the counterbore
        cd, _ = std.cbore(ctx, p.thread)
        cand = [c for c in cand if c[0].d < cd - 0.05] or cand
    vals, c = _best(cand, want, "hole", off_max, ang_max)
    if c is not None and p.depth is not None:
        vals["depth_shortfall"] = max(0.0, float(p.depth) - axial_extent_from(c, o, z))
    return check(ctx, rule, vals, f"{p.type.value} port {name}: hole evidence d{want:g} on the port axis failed "
                 f"(offset {vals['axis_offset']:.3f}, angle {vals['axis_angle_deg']:.2f}, d error "
                 f"{vals['diameter_error']:+.3f}, depth short {vals['depth_shortfall']:.2f})", targets=tg, at=o,
                 limit={"d": want}, value_conf={"diameter_error": wconf})


def hex_af(shape, o, z, af_want: float, tol: float = 0.5) -> float | None:
    """Across-flats of a hex pocket on the port axis: median of 2 x (axis to wall plane) over planar walls
    parallel to the axis within af_want/2 +- tol; None if fewer than 3 walls."""
    ds = []
    for f in G.planar_faces(shape):
        if abs(float(np.dot(f.normal, z))) > 1e-3:
            continue
        lo, hi = G.bbox(f.face)
        if G.point_line_distance(0.5 * (lo + hi), o, z) > af_want:
            continue
        d = abs(float(np.dot(o - f.point, f.normal)))
        if abs(d - af_want / 2) <= tol:
            ds.append(2 * d)
    return float(np.median(ds)) if len(ds) >= 3 else None


def keepout_solid(p, depth_in: float, depth_out: float):
    """Keepout prism in the port frame: size [w, h] + 2 x clearance across, from -depth_in (into the part;
    port.depth or port.meta['depth_in'] when declared) to +depth_out (port.meta['depth_out']) along port z."""
    o, z, x = port_frame(p)
    w, h = p.size
    c = p.clearance
    din = float(p.meta.get("depth_in", p.depth if p.depth is not None else depth_in))
    dout = float(p.meta.get("depth_out", depth_out))
    fr = G.frame_matrix(o, z, x)
    return G.box_in_frame(fr, -w / 2 - c, w / 2 + c, -h / 2 - c, h / 2 + c, -din, dout)


# --------------------------------------------------------------------------------------------- PART-HYG-01
def hygiene(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs param_literals, deprecated_calls. params deprecated_api (e.g. ['Assembly.save']).
    AST scan of body.py (ctx.body_src): numeric literals equal to a value of a param the contract reads, and
    attribute calls whose name ends a deprecated API ('Assembly.save' -> any `.save(`). Literals 0 and 1 are not
    counted (method). Without a body.py (audit mode, hand-written references) the rule is reported as an INFO
    'not evaluated' notice, never as a pass."""
    src = getattr(ctx, "body_src", None)
    tg = [part_name(ctx)]
    if src is None:
        return [notice(rule, "not evaluated: no body.py (audit mode or reference)", targets=tg)]
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        raise CheckFail(f"PART-HYG-01: body.py does not parse: {e}") from e
    ignore = {float(v) for v in method(ctx, rule, "ignore_values", [0, 1])}
    vals: dict[float, list[str]] = {}
    for k in ctx.contract.params:
        v = ctx.params.get(k)
        if isinstance(v, (int, float)) and float(v) not in ignore:
            vals.setdefault(float(v), []).append(k)
    dep = {str(a).rsplit(".", 1)[-1] for a in param(ctx, rule, "deprecated_api")}
    lits, calls = [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            hit = next((pk for pv, pk in vals.items() if math.isclose(pv, float(node.value), abs_tol=1e-9)), None)
            if hit:
                lits.append((node.lineno, node.value, hit[0]))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in dep:
            calls.append((node.lineno, node.func.attr))
    if not lits and not calls:
        return []
    msg = "; ".join([f"line {ln}: literal {v} equals P['{k}']" for ln, v, k in lits[:6]] +
                    [f"line {ln}: .{a}() is deprecated (CadQuery 2.8: use export)" for ln, a in calls[:3]])
    return check(ctx, rule, {"param_literals": len(lits), "deprecated_calls": len(calls)}, msg, targets=tg)
