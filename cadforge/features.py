"""Interface feature library (HARNESS_DESIGN §3.3.5). After body.py runs, the harness cuts/unions the STAMPED port
features (forge_interfaces.cad.STAMPED_PORTS) in the part's local frame with sizes from the tables (AF-1), then runs
DFM on the result. The builder LLM never models these. BODY_PORTS (face, shaft, lip, groove, snap_hook, ...) are
only verified (PART-PORT-01, FIT-FDM-01, FDM-SNAP-01).

Port conventions for stamped ports (the interface designer writes ports this way; the checks read them this way):
- origin on the ENTRY surface of the feature, z = outward normal of that surface (pointing out of the material),
  x = reference direction in that surface (hex across-flats direction / keepout width direction);
- the feature is cut along -z from the origin; `depth: None` means through the first material run along -z
  (through the wall at the port, not through every wall behind it);
- cut tools start EXT (0.2 mm) outside the entry surface so no coplanar skin is left.

Feature table (sizes from cadforge.tables via cadforge.assembly.sizes; profile values from the printer profile):
  hole_clear   ISO 273 series (default medium) + 2 * profile hole_comp_radius (FAST-CLR-01); horizontal (port z
               perpendicular to print up) and d > 8 -> 45 deg teardrop roof toward print up (FDM-HOLE-02)
  cbore        clearance hole + counterbore d = max(DIN 974-1, MH), depth = k + 0.4 (FAST-CBORE-01, AF-4)
  csk          DISABLED until the ISO 10642 table is filled (FAST-CSK-01 U): clearance hole only, tag csk_disabled
  hole_tap     tap drill D - P, port depth (FAST-TAP-01)
  hole_selftap pilot 0.8 d (FAST-SELFTAP-01)
  hole_insert  insert-table hole, depth L + 1.0; boss 'auto' = hole + 2 * min_wall grown along -z to the body
               (ray cast) with a 0.5 base fillet; boss <float> = that OD (FDM-INS-01, FAST-BOSS-01)
  nut_trap     hex pocket AF = s + 2 * gap_per_side.tight, depth max(port depth, m), flats facing +-port x (AF
               measured along x, corners on port y; cq polygon(6, AF, circumscribed=True)), plus a
               medium clearance hole through (FAST-NUT-01)
  bore         FDM with an FDM fit class: d + 2 * gap_per_side[fit]; otherwise nominal d with the class as metadata
               (FIT-FDM-01, FIT-ISO286-01)
  keepout      rectangle (w + 2c) x (h + 2c) (x along port x) cut through the wall along -z (ASM-KEEPOUT-01)
All bosses are unioned before any cut, so a boss never fills another port's hole.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

import cadquery as cq

from forge_interfaces.cad import FDM_FITS, Contract, Port, PortType, Process, STAMPED_PORTS

from cadforge.assembly import occ
from cadforge.assembly.sizes import Sizes, default_sizes, thread_of

EXT = 0.2                        # tool extension outside the entry surface (mm)
THROUGH_MARGIN = 0.2             # extra length past the exit of a through cut
TEARDROP_MIN_D = 8.0             # HARNESS_DESIGN §3.3.5: horizontal and d > 8 -> teardrop
HORIZONTAL_DOT = 0.01            # CAD_RULES FDM-HOLE-02: abs(axis . Z) < 0.01
BOSS_FILLET = 0.5
INSERT_DEPTH_MARGIN = 1.0        # depth L + 1.0 (U margin, CAD_RULES FDM-INS-01)

UP_VECTORS = {"+Z": (0, 0, 1), "-Z": (0, 0, -1), "+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0),
              "-Y": (0, -1, 0)}


def _as_shape(shape: Any) -> cq.Shape:
    if isinstance(shape, cq.Workplane):
        vals = [v for v in shape.vals() if isinstance(v, cq.Shape)]
        if len(vals) != 1:
            shape = cq.Compound.makeCompound(vals)
        else:
            shape = vals[0]
    if not isinstance(shape, cq.Shape):
        shape = cq.Shape.cast(shape)
    return occ.single(shape)


def _plane(port: Port) -> cq.Plane:
    return cq.Plane(origin=cq.Vector(*port.origin), xDir=cq.Vector(*port.x), normal=cq.Vector(*port.z))


def _y(port: Port) -> np.ndarray:
    return np.cross(np.asarray(port.z, float), np.asarray(port.x, float))


def _cyl_tool(port: Port, d: float, depth: float, start: float = EXT) -> cq.Shape:
    """Cylinder on the port axis from local z = +start down to z = -depth."""
    wp = cq.Workplane(_plane(port)).workplane(offset=start)
    return wp.circle(d / 2).extrude(-(depth + start)).val()


def _teardrop_tool(port: Port, d: float, depth: float, up_local: np.ndarray) -> cq.Shape:
    """Circle + 45 deg roof pointing to print-up (projected into the port plane)."""
    r = d / 2
    u = np.array([up_local.dot(np.asarray(port.x, float)), up_local.dot(_y(port))])
    u = u / np.linalg.norm(u)
    side = np.array([-u[1], u[0]])
    s45 = math.sqrt(0.5)
    p_l = r * (s45 * side + s45 * u)
    p_r = r * (-s45 * side + s45 * u)
    apex = r * math.sqrt(2) * u
    wp = cq.Workplane(_plane(port)).workplane(offset=EXT)
    cyl = wp.circle(r).extrude(-(depth + EXT))
    roof = (cq.Workplane(_plane(port)).workplane(offset=EXT)
            .polyline([(0.0, 0.0), tuple(p_l), tuple(apex), tuple(p_r)]).close().extrude(-(depth + EXT)))
    return cyl.union(roof).val()


def _hex_tool(port: Port, af: float, depth: float) -> cq.Shape:
    wp = cq.Workplane(_plane(port)).workplane(offset=EXT)
    return wp.polygon(6, af, circumscribed=True).extrude(-(depth + EXT)).val()


def _rect_tool(port: Port, w: float, h: float, depth: float) -> cq.Shape:
    wp = cq.Workplane(_plane(port)).workplane(offset=EXT)
    return wp.rect(w, h).extrude(-(depth + EXT)).val()


def _through_depth(shape: cq.Shape, port: Port) -> float | None:
    """Length along -z from the origin to the exit of the first material run (through the wall), or None."""
    o = np.asarray(port.origin, float) + EXT * np.asarray(port.z, float)
    bb = occ.bbox(shape, optimal=False)
    diag = float(np.linalg.norm(np.subtract(bb[1], bb[0]))) + 2 * EXT + 1.0
    run = occ.material_run(shape, o, -np.asarray(port.z, float), diag + 50.0)
    if run is None:
        return None
    return run[1] - EXT + THROUGH_MARGIN


def _horizontal(port: Port, up: np.ndarray) -> bool:
    return abs(float(np.dot(port.z, up))) < HORIZONTAL_DOT


def _boss(shape: cq.Shape, port: Port, od: float) -> tuple[cq.Shape, dict]:
    """Grow a boss of diameter od from the port origin along -z until it meets the body (ray cast)."""
    z = np.asarray(port.z, float)
    o = np.asarray(port.origin, float)
    probe = o - z * 1e-3
    if occ.point_inside(shape, probe):
        return shape, {"boss_od": od, "boss_h": 0.0, "boss_note": "origin already inside material (body boss)"}
    bb = occ.bbox(shape, optimal=False)
    diag = float(np.linalg.norm(np.subtract(bb[1], bb[0]))) + 1.0
    run = occ.material_run(shape, o, -z, diag + 50.0)
    if run is None:
        return shape, {"boss_od": od, "boss_h": None, "error": "boss: no body along -z from the port origin"}
    h = run[0]
    fuse = min(0.5, (run[1] - run[0]) / 2)
    tool = cq.Workplane(_plane(port)).circle(od / 2).extrude(-(h + fuse)).val()
    out = occ.single(shape.fuse(tool).clean())
    info: dict[str, Any] = {"boss_od": od, "boss_h": round(h, 4), "base_fillet": False}
    # 0.5 mm base fillet on the circle where the boss meets the body
    try:
        base = o - z * h
        edges = [e for e in out.Edges() if e.geomType() == "CIRCLE"
                 and abs(e.radius() - od / 2) < 1e-4
                 and np.linalg.norm(np.subtract(e.Center().toTuple(), base)) < 1e-3]
        if edges:
            filleted = occ.single(out.fillet(BOSS_FILLET, edges))
            if filleted.isValid():
                out = filleted
                info["base_fillet"] = True
    except Exception as e:  # noqa: BLE001 - the fillet is cosmetic/strength, never blocks the stamp
        info["fillet_error"] = f"{type(e).__name__}"[:80]
    return out, info


def _cut(shape: cq.Shape, tool: cq.Shape) -> cq.Shape:
    return occ.single(shape.cut(tool).clean())


def _gap(profile: dict, fit: str) -> float:
    return float(profile["gap_per_side"][fit])


def stamp_features(shape: Any, contract: Contract, params: dict[str, float],
                   profile: dict, sizes: Sizes | None = None) -> tuple[Any, list[dict]]:
    """Return (stamped cq shape, feature tags). Each tag: {port, kind, d, depth, axis, origin, teardrop: bool}
    - the tags feed PART-SPEC-02 feature counting and FDM-HOLE-02 teardrop detection.
    `sizes` defaults to the cadforge.tables source (cadforge.assembly.sizes.default_sizes())."""
    sz = sizes if sizes is not None else default_sizes()
    body = _as_shape(shape)
    up = np.asarray(UP_VECTORS[contract.print_orientation.up.value], float)
    fdm = contract.process is Process.fdm
    hole_comp = float(profile.get("hole_comp_radius", 0.0) or 0.0) if fdm else 0.0
    ports = [(n, p) for n, p in sorted(contract.ports.items()) if p.type in STAMPED_PORTS]

    tags: dict[str, dict] = {}
    for name, p in ports:
        tags[name] = {"port": name, "kind": p.type.value, "d": None, "depth": None,
                      "axis": list(p.z), "origin": list(p.origin), "teardrop": False, "ok": True}

    # ---- 1) unions (bosses) first
    for name, p in ports:
        t = tags[name]
        try:
            od = None
            if p.type is PortType.hole_insert and p.boss is not None:
                hole, min_wall, _L = sz.insert(p.insert)
                od = hole + 2 * min_wall if p.boss == "auto" else float(p.boss)
            elif p.type in (PortType.hole_selftap, PortType.hole_tap) and p.boss is not None:
                if p.boss == "auto":
                    _pilot, boss_min, _eng = sz.selftap(p.thread)
                    od = boss_min
                else:
                    od = float(p.boss)
            if od is not None:
                body, info = _boss(body, p, od)
                t.update(info)
                if "error" in info:
                    t["ok"] = False
        except KeyError as e:
            t.update(ok=False, error=f"size lookup: {e}")

    # ---- 2) cuts. "through" depths are measured on the body after the bosses and BEFORE any cut, so the result
    # does not depend on the order in which ports are stamped.
    base = body
    for name, p in ports:
        t = tags[name]
        if not t["ok"] and "size lookup" in str(t.get("error", "")):
            continue
        try:
            body = _stamp_cut(body, base, p, t, sz, profile, fdm, hole_comp, up)
        except KeyError as e:
            t.update(ok=False, error=f"size lookup: {e}")
        except Exception as e:  # noqa: BLE001 - recorded in the tag; PART-PORT-01 then reports the missing feature
            t.update(ok=False, error=f"{type(e).__name__}: {e}"[:200])
    return body, [tags[n] for n, _ in ports]


def _depth_or_through(base: cq.Shape, p: Port, t: dict) -> float | None:
    if p.depth is not None:
        t["through"] = False
        return float(p.depth)
    d = _through_depth(base, p)
    t["through"] = True
    if d is None:
        t.update(ok=False, error="no material along -z at the port origin")
    return d


def _stamp_cut(body: cq.Shape, base: cq.Shape, p: Port, t: dict, sz: Sizes, profile: dict, fdm: bool, hole_comp: float,
               up: np.ndarray) -> cq.Shape:
    kind = p.type
    if kind in (PortType.hole_clear, PortType.cbore, PortType.csk):
        series = p.series or "medium"
        d = sz.clearance(p.thread, series) + 2 * hole_comp
        t.update(d=round(d, 4), thread=thread_of(p.thread), series=series, src=sz.cite("clearance").src)
        cb = None
        if kind is PortType.cbore:
            cb_d, cb_depth = sz.cbore(p.thread)
            cb = (cb_d, cb_depth)
            t.update(cbore_d=cb_d, cbore_depth=cb_depth)
        if kind is PortType.csk:
            t.update(csk_disabled=True, note="FAST-CSK-01: countersink not stamped until ISO 10642 is tabulated")
        depth = _depth_or_through(base, p, t)
        if depth is None:
            return body
        t["depth"] = round(depth, 4)
        if fdm and _horizontal(p, up) and d > TEARDROP_MIN_D:
            tool = _teardrop_tool(p, d, depth, up)
            t["teardrop"] = True
        else:
            tool = _cyl_tool(p, d, depth)
        body = _cut(body, tool)
        if cb is not None:
            body = _cut(body, _cyl_tool(p, cb[0], cb[1]))
        return body
    if kind is PortType.hole_tap:
        d = sz.tap_drill(p.thread)
        t.update(d=round(d, 4), thread=thread_of(p.thread), src=sz.cite("tap_drill").src)
    elif kind is PortType.hole_selftap:
        d, _boss_min, _eng = sz.selftap(p.thread)
        t.update(d=round(d, 4), thread=thread_of(p.thread), src=sz.cite("selftap").src)
    elif kind is PortType.hole_insert:
        hole, min_wall, L = sz.insert(p.insert)
        d = hole
        t.update(d=hole, insert=p.insert, min_wall=min_wall, insert_L=L, src=sz.cite("insert").src)
        depth = float(p.depth) if p.depth is not None else L + INSERT_DEPTH_MARGIN
        t.update(depth=round(depth, 4), through=False)
        return _cut(body, _cyl_tool(p, d, depth))
    elif kind is PortType.bore:
        if fdm and p.fit in FDM_FITS:
            gap = _gap(profile, p.fit)
            d = p.d + 2 * gap
            t.update(gap_per_side=gap)
        else:
            d = p.d
        t.update(d=round(d, 4), nominal=p.d, fit=p.fit)
    elif kind is PortType.nut_trap:
        s, m = sz.nut(p.thread)
        gap = _gap(profile, "tight") if fdm else 0.0
        af = s + 2 * gap
        pocket = max(float(p.depth or 0.0), m)
        t.update(af=round(af, 4), d=round(af / math.cos(math.radians(30)), 4), depth=round(pocket, 4),
                 nut_m=m, thread=thread_of(p.thread), src=sz.cite("nut").src)
        body = _cut(body, _hex_tool(p, af, pocket))
        clr = sz.clearance(p.thread, "medium") + 2 * hole_comp
        t["clear_d"] = clr
        through = _through_depth(base, p)
        if through is not None and through > pocket:
            body = _cut(body, _cyl_tool(p, clr, through))
            t["clear_depth"] = round(through, 4)
        return body
    elif kind is PortType.keepout:
        w, h = p.size
        c = p.clearance
        depth = _depth_or_through(base, p, t)
        t.update(size=[w + 2 * c, h + 2 * c], d=None)
        if depth is None:
            # a keepout in free space: nothing to cut (PART-PORT-01 checks it is empty)
            t.update(ok=True, error=None, note="no material at the keepout: nothing cut")
            return body
        t["depth"] = round(depth, 4)
        return _cut(body, _rect_tool(p, w + 2 * c, h + 2 * c, depth))
    else:
        raise ValueError(f"not a stamped port type: {kind}")
    depth = _depth_or_through(base, p, t)
    if depth is None:
        return body
    t["depth"] = round(depth, 4)
    if fdm and _horizontal(p, up) and d > TEARDROP_MIN_D:
        t["teardrop"] = True
        return _cut(body, _teardrop_tool(p, d, depth, up))
    return _cut(body, _cyl_tool(p, d, depth))
