"""Fastener checks (CAD_RULES §5).

Rule ids owned here: FAST-CLR-01, FAST-TAP-01, FAST-SELFTAP-01, FAST-CBORE-01, FAST-CSK-01 (WARN only until ISO 10642 is tabulated), FAST-NUT-01, FAST-ENG-01, FAST-LEN-01, FAST-BLIND-01, FAST-BOSS-01, FAST-EDGE-01, FAST-LT-01 (U), FAST-PRELOAD-01 (U).

Part level (geometry at the contract ports, LOCAL frame): CLR, TAP, SELFTAP, CBORE, CSK, NUT, BOSS, EDGE. A port
with no hole at all is PART-PORT-01's finding; these rules judge the hole that is there.

Assembly level (fastener stacks of node.assembly.fasteners, node frame): ENG, LEN, BLIND, LT, PRELOAD. The stack
model (`fastener_stack`):
  head seat S = head_on port origin, moved down a counterbore by its measured depth;
  screw axis  = -z of the head_on port;  grip = distance S -> thread_in port origin along the axis;
  engagement  = L - grip;  hole depth below the thread_in mouth = the concave cylinder there (or port.depth);
  a hole with no material just past its far end on the axis is a through hole (no bottom).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from forge_interfaces.cad import PortType, Process, RuleRow
from forge_interfaces.findings import Finding

from cadforge.checks import geom as G
from cadforge.checks import std
from cadforge.checks.base import (axial_extent_from, cached, check, each, find_coaxial, other_row, param, part_cyls,
                                  part_name, port_frame, profile_value, thresholds)
from cadforge.checks.geom import CheckFail

SEARCH = {"max_offset": 0.5, "max_angle_deg": 1.0}     # method: hole-at-port search (evidence tolerance is PART-PORT-01's)


def _hole_at(ctx, p, cyls=None):
    """Coaxial concave cylinders at a port. A cbore's clearance hole starts at the counterbore floor, so cbore
    ports search the whole axis; every other port only near its mouth."""
    o, z, _ = port_frame(p)
    return find_coaxial(cyls if cyls is not None else part_cyls(ctx), o, z, concave=True,
                        near=None if p.type is PortType.cbore else 0.5, **SEARCH)


def _ports(ctx, *types):
    return [(n, p) for n, p in ctx.contract.ports.items() if p.type in types]


def _each_port(ctx, rule, fn, *types) -> list[Finding]:
    """fn(name, port) per port of the given types; one port's CHECK-FAIL keeps the other ports' findings."""
    return each(rule, _ports(ctx, *types), lambda it: fn(*it), label=lambda it: it[0])


# --------------------------------------------------------------------------------------------- FAST-CLR-01
def clearance_expected(ctx: Any, p, clr_row: RuleRow | None = None) -> dict:
    """THE expected clearance-hole diameter of a hole_clear / cbore port, shared by FAST-CLR-01 and PART-PORT-01:
    the ISO 273 series value + comp_d, comp_d = 2 x hole_comp_radius on FDM parts (CAD_RULES FAST-CLR-01 'plus the
    profile hole_comp'; features.py stamps the same diameter), 0 otherwise. Series: the port's, else the FAST-CLR-01
    row's series_fdm_default. The row's resolved params are used when the row is in the rule set (else the profile
    and 'medium'). -> {series, table_d, comp_d, d, conf}."""
    row = clr_row if clr_row is not None else other_row(ctx, "FAST-CLR-01")
    series = p.series or (str(param(ctx, row, "series_fdm_default")) if row is not None else "medium")
    comp = 0.0
    if ctx.contract.process is Process.fdm:
        hcr = param(ctx, row, "hole_comp_radius") if row is not None else profile_value(ctx, "hole_comp_radius")
        comp = 2.0 * float(hcr)
    table_d = std.clearance(ctx, p.thread, series)
    return {"series": series, "table_d": table_d, "comp_d": comp, "d": table_d + comp,
            "conf": std.conf(ctx, "iso273_clearance", f"{p.thread}:{series}")}


def clearance(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs d (measured), table_d (ISO 273 series), comp_d (FDM: 2 x hole_comp_radius, see clearance_expected).
    params tol, series_fdm_default, hole_comp_radius. hole_clear ports and the through hole of cbore ports."""
    def one(name, p):
        e = clearance_expected(ctx, p, rule)
        cand = _hole_at(ctx, p)
        if p.type is PortType.cbore:
            cd, _ = std.cbore(ctx, p.thread)
            cand = [c for c in cand if c[0].d < cd - 0.05]          # the narrow hole, not the counterbore
        if not cand:
            return []
        c = min(cand, key=lambda x: abs(x[0].d - e["d"]))[0]
        comp = f" + comp {e['comp_d']:g} = {e['d']:g}" if e["comp_d"] else ""
        return check(ctx, rule, {"d": c.d, "table_d": e["table_d"], "comp_d": e["comp_d"]},
                     f"{name}: clearance hole d{c.d:.3f} vs ISO 273 {p.thread} {e['series']} {e['table_d']:g}{comp}",
                     targets=[part_name(ctx), name], at=p.origin, limit={"series": e["series"], "d": e["d"]},
                     value_conf={"table_d": e["conf"]})
    return _each_port(ctx, rule, one, PortType.hole_clear, PortType.cbore)


# --------------------------------------------------------------------------------------------- FAST-TAP-01
def tap_drill(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs d, table_d (D - P). params tol."""
    def one(name, p):
        want = std.tap(ctx, p.thread)
        cand = _hole_at(ctx, p)
        if not cand:
            return []
        return check(ctx, rule, {"d": cand[0][0].d, "table_d": want}, f"{name}: tap drill d{cand[0][0].d:.3f} vs "
                     f"D - P = {want:g}", targets=[part_name(ctx), name], at=p.origin,
                     value_conf={"table_d": std.conf(ctx, "tap_drill", p.thread)})
    return _each_port(ctx, rule, one, PortType.hole_tap)


# --------------------------------------------------------------------------------------------- FAST-SELFTAP-01
def self_tap(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs pilot_d, d, high_strength (port.meta), boss_od (coaxial boss; inf = no boss, the part is the
    boss), engagement (a stack property: FAST-ENG-01 judges it at assembly level, so inf here). params
    pilot_factor, pilot_factor_high_strength, pilot_tol, boss_od_factor, engagement_factor."""
    cyls = part_cyls(ctx)

    def one(name, p):
        o, z, _ = port_frame(p)
        cand = _hole_at(ctx, p, cyls)
        if not cand:
            return []
        boss = find_coaxial(cyls, o, z, concave=False, near=1.0, **SEARCH)
        vals = {"pilot_d": cand[0][0].d, "d": std.thread_d(p.thread), "high_strength": bool(p.meta.get("high_strength")),
                "boss_od": max(c.d for c, _, _ in boss) if boss else math.inf, "engagement": math.inf}
        return check(ctx, rule, vals, f"{name}: self-tap pilot d{vals['pilot_d']:.3f}, boss OD {vals['boss_od']}",
                     targets=[part_name(ctx), name], at=o)
    return _each_port(ctx, rule, one, PortType.hole_selftap)


# --------------------------------------------------------------------------------------------- FAST-CBORE-01
def counterbore(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs cbore_d, table_cbore_d (cbore table d = FDM max(DIN 974-1, MH)), depth (from the port mouth), k
    (ISO 4762 head height). params depth_margin, fdm_diameter. No counterbore wider than the clearance hole ->
    cbore_d = depth = 0 (ERROR)."""
    def one(name, p):
        cd, _ = std.cbore(ctx, p.thread)
        _dk, k = std.head(ctx, p.thread)
        clr = clearance_expected(ctx, p)["d"]
        o, z, _ = port_frame(p)
        cand = [c for c in _hole_at(ctx, p) if c[0].d > clr + 0.05]
        if cand:
            c = max(cand, key=lambda x: x[0].d)[0]
            vals = {"cbore_d": c.d, "depth": axial_extent_from(c, o, z)}
        else:
            vals = {"cbore_d": 0.0, "depth": 0.0}
        vals.update(table_cbore_d=cd, k=k)
        return check(ctx, rule, vals, f"{name}: counterbore d{vals['cbore_d']:.3f} (table {cd:g}), depth "
                     f"{vals['depth']:.2f} (k {k:g} + margin)", targets=[part_name(ctx), name], at=o,
                     value_conf={"table_cbore_d": std.conf(ctx, "cbore", p.thread),
                                 "k": std.conf(ctx, "iso4762_shcs", p.thread)},
                     fix_hint="AF-4: counterbore depth = k + 0.4")
    return _each_port(ctx, rule, one, PortType.cbore)


def countersink(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FAST-CSK-01 (WARN): inputs has_csk_port. The ISO 10642 table is not filled (CAD_RULES §17)."""
    out = []
    for n, p in _ports(ctx, PortType.csk):
        out += check(ctx, rule, {"has_csk_port": True}, f"{n}: countersink cannot be checked (ISO 10642 table not "
                     "filled); features.py csk is disabled", targets=[part_name(ctx), n], at=p.origin)
    return out


# --------------------------------------------------------------------------------------------- FAST-NUT-01
def nut_trap(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs af (2 x axis-to-wall distance, median over the hex walls), table_s, depth (wall extent along the
    axis), table_m. params af_tol, gap (profile tight), across_corners_factor. No walls = PART-PORT-01's finding."""
    from cadforge.checks.part import hex_af
    gap = float(param(ctx, rule, "gap"))

    def one(name, p):
        s, m = std.nut(ctx, p.thread)
        o, z, _ = port_frame(p)
        af = hex_af(ctx.shape, o, z, s + 2 * gap)
        if af is None:
            return []
        depth = 0.0
        for f in G.planar_faces(ctx.shape):
            if abs(float(np.dot(f.normal, z))) > 1e-3:
                continue
            lo, hi = G.bbox(f.face)
            if G.point_line_distance(0.5 * (lo + hi), o, z) <= s and abs(abs(float(np.dot(o - f.point, f.normal))) * 2
                                                                         - af) < 0.5:
                depth = max(depth, float(np.dot(hi - lo, np.abs(z))))
        return check(ctx, rule, {"af": af, "table_s": s, "depth": depth, "table_m": m},
                     f"{name}: nut trap AF {af:.3f} (s + 2 x tight = {s + 2 * gap:.3f}), depth {depth:.2f} (m {m:g})",
                     targets=[part_name(ctx), name], at=o,
                     value_conf={"table_s": std.conf(ctx, "iso4032_nut", p.thread),
                                 "table_m": std.conf(ctx, "iso4032_nut", p.thread)})
    return _each_port(ctx, rule, one, PortType.nut_trap)


# --------------------------------------------------------------------------------------------- FAST-BOSS-01
def boss(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs od (largest coaxial boss; 0 if a boss is requested but missing), d, insert_hole, insert_min_wall
    (0 for non-insert ports). params od_factor. Ports without a coaxial boss and without `boss:` are skipped (the
    plate around them is judged by FAST-EDGE-01)."""
    cyls = part_cyls(ctx)

    def one(name, p):
        if p.type is PortType.hole_insert:
            ins = std.insert(ctx, p.insert)
            d, ih, iw = std.thread_d(ins["thread"]), float(ins["hole"]), float(ins["min_wall"])
        else:
            d, ih, iw = std.thread_d(p.thread), 0.0, 0.0
        o, z, _ = port_frame(p)
        b = find_coaxial(cyls, o, z, concave=False, near=1.0, **SEARCH)
        if not b and p.boss is None:
            return []
        od = max(c.d for c, _, _ in b) if b else 0.0
        return check(ctx, rule, {"od": od, "d": d, "insert_hole": ih, "insert_min_wall": iw},
                     f"{name}: boss OD {od:.2f}" + ("" if b else " (requested boss missing)"),
                     targets=[part_name(ctx), name], at=o)
    return _each_port(ctx, rule, one, PortType.hole_insert, PortType.hole_selftap, PortType.hole_tap)


# --------------------------------------------------------------------------------------------- FAST-EDGE-01
def edge_distance(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs edge_class (fdm | steel | other), ligament (hole wall -> nearest outer face, exact B-rep rays),
    e_min (hole centre -> edge = ligament + d/2), d0 (hole d). params fdm_min_ligament, steel_edge_factor (U).
    Sheet metal is SM-HOLEEDGE-01's."""
    from cadforge.checks.fdm import ligament
    mat = ctx.contract.material.lower()
    cls = "fdm" if ctx.contract.process is Process.fdm else ("steel" if "steel" in mat else "other")
    if ctx.contract.process is Process.sheet:
        return []
    cyls = part_cyls(ctx)

    def one(name, p):
        for c, _, _ in _hole_at(ctx, p, cyls)[:2]:
            lig, at = ligament(ctx, c)
            if lig is None:
                continue
            f = check(ctx, rule, {"edge_class": cls, "ligament": lig, "e_min": lig + c.radius, "d0": c.d},
                      f"{name}: hole wall to outer face {lig:.3f}", targets=[part_name(ctx), name], at=at)
            if f:
                return f
        return []
    return _each_port(ctx, rule, one, PortType.hole_clear, PortType.cbore, PortType.hole_tap, PortType.hole_selftap,
                      PortType.hole_insert)


# --------------------------------------------------------------------------------------------- stacks (asm)
@dataclass
class Stack:
    id: str
    thread: str
    d: float
    length: float | None
    seat: np.ndarray
    axis: np.ndarray            # into the stack (head -> tip)
    grip: float
    thread_part: str
    thread_kind: str            # insert | tap | selftap | nut | clear
    hole_depth: float | None    # blind depth below the thread mouth; None = through
    hole_d: float | None
    head_part: str
    head_seated: bool
    insert_L: float | None
    material: str
    nut_m: float | None


def _world_port(ctx, ref: str):
    from cadforge.checks.asm import world_port
    return world_port(ctx, ref)


def fastener_stack(ctx: Any, fid: str) -> Stack:
    def mk():
        f = next((x for x in ctx.node.assembly.fasteners if x.id == fid), None)
        if f is None:
            raise CheckFail(f"no fastener {fid}")
        thread = std.screw_spec_thread(f.spec)
        hp, hpart, ho, hz, _ = _world_port(ctx, f.head_on)
        tp, tpart, to, tz, _ = _world_port(ctx, f.thread_in)
        axis = -hz
        seat = ho.copy()
        cy = cached(ctx, ("wcyl", hpart), lambda: G.cylinder_features(ctx.solids[hpart]))
        seated = True
        if hp.type is PortType.cbore:                # the head sits on the counterbore floor
            clr = std.clearance(ctx, thread, hp.series or "medium")
            cb = [c for c, _, _ in find_coaxial(cy, ho, hz, concave=True, near=0.5, **SEARCH) if c.d > clr + 0.05]
            if cb:
                seat = ho + axis * axial_extent_from(max(cb, key=lambda c: c.d), ho, hz)
            else:
                seated = False
        grip = float(np.dot(to - seat, axis))
        kind = {PortType.hole_insert: "insert", PortType.hole_tap: "tap", PortType.hole_selftap: "selftap",
                PortType.nut_trap: "nut"}.get(tp.type, "clear")
        ts = ctx.solids[tpart]
        tcy = cached(ctx, ("wcyl", tpart), lambda: G.cylinder_features(ts))
        hole = find_coaxial(tcy, to, tz, concave=True, near=0.5, **SEARCH)
        depth, hd = None, None
        if hole:
            c = hole[0][0]
            hd = c.d
            depth = axial_extent_from(c, to, tz)
            # blind if there is material just past the cylinder's far end on the axis (a flat bottom);
            # otherwise a through hole. (A drill-point cone bottom would read as through: UNVERIFIED case.)
            if not G.Classifier(ts).inside(to - tz * (depth + 0.05)):
                depth = None
        elif tp.depth is not None:
            depth = float(tp.depth)
        ins_L = float(std.insert(ctx, tp.insert)["L"]) if kind == "insert" else None
        nut_m = std.nut(ctx, tp.thread or thread)[1] if kind == "nut" else None
        mat = (ctx.contracts[tpart].material if tpart in ctx.contracts else "").lower()
        return Stack(fid, thread, std.thread_d(thread), f.length, seat, axis, grip, tpart, kind, depth, hd,
                     hpart, seated, ins_L, mat, nut_m)
    return cached(ctx, ("stack", fid), mk)


def material_class(mat: str) -> str | None:
    m = mat.lower()
    if any(k in m for k in ("alu", "6061", "7075")):
        return "aluminium"
    if "cast" in m and "iron" in m:
        return "cast_iron"
    if any(k in m for k in ("steel", "stainless", "s235", "s355")):
        return "steel"
    return None


# FAST-ENG-01 `hole_kind` (the row's enum [tapped, selftap, insert]) for each stack thread_kind; a test pins this
# mapping against the production row's enum so a row/check drift fails fast (not only in the C1 suite)
ENG_HOLE_KIND = {"insert": "insert", "selftap": "selftap", "tap": "tapped"}


def _eng_values(st: Stack) -> dict:
    e = (st.length if st.length is not None else 0.0) - st.grip
    if st.thread_kind not in ENG_HOLE_KIND:
        raise CheckFail(f"FAST-ENG-01: no engagement rule for a {st.thread_kind} stack ({st.id})")
    kind = ENG_HOLE_KIND[st.thread_kind]
    if st.thread_kind == "insert":
        return {"hole_kind": kind, "material_class": "insert", "engagement": e, "d": st.d, "insert_L": st.insert_L}
    if st.thread_kind == "selftap":
        return {"hole_kind": kind, "material_class": "plastic_selftap", "engagement": e, "d": st.d, "insert_L": 0.0}
    mc = material_class(st.material)
    if mc is None:
        raise CheckFail(f"FAST-ENG-01: no engagement factor for material {st.material!r} ({st.id})")
    return {"hole_kind": kind, "material_class": mc, "engagement": e, "d": st.d, "insert_L": 0.0}


def engagement_min(ctx: Any, eng_row: RuleRow, st: Stack) -> float:
    th = thresholds(ctx, eng_row)
    if st.thread_kind == "insert":
        return float(st.insert_L) - float(th["insert_margin"])
    if st.thread_kind == "nut":
        return float(st.nut_m)
    v = _eng_values(st)
    return float(th["min_engagement_d"][v["material_class"]]) * st.d


def engagement(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FAST-ENG-01. inputs hole_kind, material_class, engagement (L - grip), d, insert_L. params
    min_engagement_d {steel, cast_iron, aluminium, plastic_selftap}, insert_margin. Nut stacks: FAST-LEN-01."""
    def one(f):
        st = fastener_stack(ctx, f.id)
        if st.thread_kind in ("nut", "clear"):
            return []
        if st.length is None:
            raise CheckFail(f"fastener {f.id} has no length (AF-2 not applied)")
        vals = _eng_values(st)
        return check(ctx, rule, vals, f"{f.id}: thread engagement {vals['engagement']:.2f} ({vals['hole_kind']}, "
                     f"{vals['material_class']})", targets=[f.id, st.thread_part],
                     measured={**vals, "grip": st.grip, "length": st.length}, at=st.seat + st.axis * st.grip,
                     fix_hint="AF-2: next standard length that meets engagement and does not bottom out")
    return each(rule, ctx.node.assembly.fasteners, one, label=lambda f: f.id)


def tip_clearance(st: Stack) -> float:
    if st.length is None or st.hole_depth is None or st.thread_kind in ("nut", "clear"):
        return math.inf
    return st.hole_depth - (st.length - st.grip)


def length(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FAST-LEN-01. inputs l, grip, engagement_min (from the FAST-ENG-01 row of the same rule set; nut: m), d,
    blind, tip_clearance. params lengths (ISO 4762 series), tip_clear_d. No length -> l = 0 (ERROR)."""
    eng_row = other_row(ctx, "FAST-ENG-01")
    if eng_row is None:
        raise CheckFail("FAST-LEN-01 needs the FAST-ENG-01 row (engagement minimum) in the same rule set")
    def one(f):
        st = fastener_stack(ctx, f.id)
        if st.thread_kind == "clear":
            return []
        tip = tip_clearance(st)
        vals = {"l": float(st.length or 0.0), "grip": st.grip, "engagement_min": engagement_min(ctx, eng_row, st),
                "d": st.d, "blind": st.hole_depth is not None, "tip_clearance": tip}
        return check(ctx, rule, vals, f"{f.id}: L {st.length} with grip {st.grip:.2f}, engagement min "
                     f"{vals['engagement_min']:.2f}, tip {tip:.2f} above the hole bottom",
                     targets=[f.id, st.head_part, st.thread_part], at=st.seat + st.axis * (st.length or 0.0),
                     fix_hint="AF-2 picks the smallest valid standard length")
    return each(rule, ctx.node.assembly.fasteners, one, label=lambda f: f.id)


def blind(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FAST-BLIND-01. inputs tip_clearance (inf for through holes), d, cnc_tapped (tapped blind hole in a CNC
    part), tapped_length (= blind hole depth). params tip_clear_d, cnc_tapped_min_d, cnc_tapped_info_d."""
    def one(f):
        st = fastener_stack(ctx, f.id)
        if st.thread_kind in ("nut", "clear"):
            return []
        if st.length is None and st.hole_depth is not None:
            raise CheckFail(f"fastener {f.id} has no length")
        c = ctx.contracts.get(st.thread_part)
        cnc = bool(st.thread_kind == "tap" and c is not None and c.process is Process.cnc and st.hole_depth is not None)
        vals = {"tip_clearance": tip_clearance(st), "d": st.d, "cnc_tapped": cnc,
                "tapped_length": st.hole_depth if st.hole_depth is not None else math.inf}
        return check(ctx, rule, vals, f"{f.id}: {vals['tip_clearance']:.2f} below the screw tip, tapped length "
                     f"{vals['tapped_length']}", targets=[f.id, st.thread_part])
    return each(rule, ctx.node.assembly.fasteners, one, label=lambda f: f.id)


def _metal_bolted(ctx, st: Stack) -> bool:
    hc = ctx.contracts.get(st.head_part)
    return bool(material_class(st.material) and hc is not None and material_class(hc.material))


def bolt_thread_length(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FAST-LT-01 (U advice, INFO): inputs metal_bolted. Reports L_T = 2d + 6 / 12 / 25 (Shigley, from memory)."""
    out = []
    th = thresholds(ctx, rule)
    for f in ctx.node.assembly.fasteners:
        st = fastener_stack(ctx, f.id)
        if not _metal_bolted(ctx, st) or st.length is None:
            continue
        brk = th["length_breaks"]
        add = th["add_upto_125"] if st.length <= brk[0] else (th["add_upto_200"] if st.length <= brk[1]
                                                               else th["add_over_200"])
        lt = th["d_factor"] * st.d + add
        out += check(ctx, rule, {"metal_bolted": True}, f"{f.id}: bolt thread length L_T = {lt:g} (advice, U)",
                     targets=[f.id], measured={"L_T": lt})
    return out


def preload(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FAST-PRELOAD-01 (U advice, INFO): inputs metal_bolted. F_i = 0.75 / 0.90 F_p, T = K F_i d (no proof-load
    table in Phase 1: the factors are reported, not a torque)."""
    out = []
    th = thresholds(ctx, rule)
    for f in ctx.node.assembly.fasteners:
        st = fastener_stack(ctx, f.id)
        if _metal_bolted(ctx, st):
            out += check(ctx, rule, {"metal_bolted": True}, f"{f.id}: preload F_i = {th['fi_reusable']} F_p "
                         f"(reusable) / {th['fi_permanent']} F_p (permanent), T = {th['torque_k']} F_i d (advice, U)",
                         targets=[f.id])
    return out
