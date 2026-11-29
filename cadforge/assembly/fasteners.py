"""Synthetic fastener solids in the INSTALLED state (CAD_RULES §12.3, §13) and AF-2 length selection (§14).

Modelling (zero-overlap conventions, CAD_RULES §13):
- ISO 4762 SHCS = head cylinder dk x k sitting on the head seat + shank. The shank is d in clearance zones and has
  the HOLE diameter in the engagement zone (tap drill for hole_tap, pilot for hole_selftap), so it touches the hole
  wall with zero common volume.
- Heat-set insert proxy = a tube with OD = the insert-table HOLE diameter (not the knurl OD) and ID = d, length L,
  flush with the hole entry. The shank passes through it at d (the insert's internal thread), so screw/insert and
  insert/part are zero-volume contacts. (CAD_RULES §12.3 says "cylinder of the hole diameter x L"; the bore of d is
  the harness's reading so the screw shank and the insert do not overlap.)
- ISO 4032 nut = hex prism s x m with a bore of d: inside a nut_trap, flush with the trap opening; for a plain
  clearance hole + `via: ISO4032-*` it sits OUTSIDE the material on the far face (the thread_in port's face when
  that port faces away from the head, else the far face found along the hole wall). AF-2 then sizes the screw to
  reach through the whole nut.
- Intermediate clamped parts: every member with a hole_clear / cbore / csk port on the screw axis between the head
  seat and the thread port is part of the stack (plan.through): the engine declares the screw / insert / nut
  against it (A2/A3), clamps it rigidly (A6) and checks its hole axis (A4).
- Head seat: the head_on port origin, or the counterbore floor (origin - (k + 0.4) * z) for a cbore port.

Axis parameter s: 0 at the head seat, increasing into the stack along a = -z(head_on port).

AF-2 (FAST-LEN-01 / FAST-ENG-01 / FAST-BLIND-01): with `Fastener.length` unset the engine picks the smallest
ISO 4762 preferred length whose engaged length meets FAST-ENG-01 and whose tip stays >= 0.5 d above a blind-hole
bottom. If no length satisfies both, the longest non-bottoming length is used and the shortfall is reported as an
ERROR (never silently accepted).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

import cadquery as cq

from forge_interfaces.cad import Contract, Fastener, Port, PortType, Process
from forge_interfaces.findings import Conf, Finding, Severity
from forge_interfaces.geometry import Mat4

from cadforge.assembly import occ
from cadforge.assembly.rulemeta import RuleMeta
from cadforge.assembly.sizes import Sizes, nominal_d, thread_of

INSERT_DEPTH_MARGIN = 1.0       # hole depth L + 1.0 (CAD_RULES FDM-INS-01, margin U)
INSERT_ENG_MARGIN = 0.5         # FAST-ENG-01: threaded length inside the insert >= L - 0.5 (D)
TIP_CLEAR_FACTOR = 0.5          # FAST-LEN-01 / FAST-BLIND-01: tip >= 0.5 d above a blind bottom


def engagement_factor(contract: Contract | None, rules: RuleMeta | None = None) -> tuple[float, str]:
    """FAST-ENG-01 minimum engagement (x d) by the threaded part's material (nordlock, projmat, ejot_pt, trf), from
    the rule row's min_engagement_d: plastic (fdm/im process) 2.0 d; steel 1.0 d; cast iron 1.5 d; aluminium
    2.0 d; an unknown metal gets the largest factor (the conservative end of the cited range)."""
    t = (rules.param("FAST-ENG-01", "min_engagement_d", None) if rules else None) or \
        {"steel": 1.0, "cast_iron": 1.5, "aluminium": 2.0, "plastic_selftap": 2.0}
    worst = max(float(v) for v in t.values())
    if contract is None:
        return worst, f"unknown (conservative {worst:g} d)"
    if contract.process in (Process.fdm, Process.im):
        return float(t.get("plastic_selftap", worst)), f"plastic ({contract.material})"
    mat = contract.material.lower()
    if "cast" in mat or "iron" in mat:
        return float(t.get("cast_iron", worst)), "cast iron"
    if "alu" in mat or mat.startswith(("6061", "7075", "5052", "al")):
        return float(t.get("aluminium", worst)), "aluminium"
    if "steel" in mat or "stainless" in mat or mat.startswith(("s235", "s355", "c45", "1018", "1045", "304", "316")):
        return float(t.get("steel", worst)), "steel"
    return worst, f"{contract.material} (unknown metal: conservative {worst:g} d)"


@dataclass
class StackPlan:
    fid: str
    spec: str
    thread: str
    d: float
    head_member: str
    thread_member: str
    head_port: Port
    thread_port: Port
    T_head: Mat4
    T_thread: Mat4
    dk: float = 0.0
    k: float = 0.0
    seat: tuple[float, float, float] = (0.0, 0.0, 0.0)
    axis: tuple[float, float, float] = (0.0, 0.0, -1.0)        # into the stack
    x_ref: tuple[float, float, float] = (1.0, 0.0, 0.0)
    s_thread: float = 0.0          # where the thread port origin projects on the axis
    zone: tuple[float, float] | None = None
    zone_d: float = 0.0
    zone_kind: str = "unknown"
    s_bottom: float | None = None
    eng_min: float = 0.0
    eng_note: str = ""
    length: float | None = None
    length_source: str = ""
    insert: tuple[float, float] | None = None     # (hole d, L)
    nut: tuple[float, float, float, float] | None = None   # (s, m, s_start, s_end)
    nut_rot_deg: float = 0.0                               # hex flats follow the nut-trap port x
    nut_kind: str = ""                                     # "trap" (inside a nut_trap) | "far_face" (via ISO4032)
    through: list[str] = field(default_factory=list)       # intermediate clamped members (seat .. thread port)
    through_ports: list[tuple[str, Port]] = field(default_factory=list)
    head_kind: str = "face"
    eng_conf_insert: bool = False                   # FAST-ENG-01 insert rule is conf D (derived)
    findings: list[Finding] = field(default_factory=list)
    ok: bool = True

    @property
    def engaged(self) -> float:
        if self.length is None or self.zone is None:
            return 0.0
        return max(0.0, min(self.length, self.zone[1]) - self.zone[0])

    def frame(self) -> Mat4:
        """Screw frame: origin = head seat, z = out of the stack (toward the head top), x = head port x."""
        z = -np.asarray(self.axis, float)
        x = np.asarray(self.x_ref, float)
        x = x - z * x.dot(z)
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        a = np.eye(4)
        a[:3, 0], a[:3, 1], a[:3, 2], a[:3, 3] = x, y, z, np.asarray(self.seat, float)
        return occ.to_mat(a)


def _world(T: Mat4, p: Port) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    a = occ.np4(T)
    o = a[:3, :3] @ np.asarray(p.origin, float) + a[:3, 3]
    z = a[:3, :3] @ np.asarray(p.z, float)
    x = a[:3, :3] @ np.asarray(p.x, float)
    return o, z, x


def _run_along(shape_world: Any, start: np.ndarray, axis: np.ndarray, radius: float, max_len: float
               ) -> tuple[float, float] | None:
    """Material run parallel to the axis at `radius` from it (the hole wall), measured from `start`."""
    perp = np.cross(axis, [1.0, 0, 0])
    if np.linalg.norm(perp) < 1e-6:
        perp = np.cross(axis, [0, 1.0, 0])
    perp /= np.linalg.norm(perp)
    return occ.material_run(shape_world, start + perp * radius - axis * 0.05, axis, max_len + 0.05)


def plan_stack(f: Fastener, head: tuple[str, Port, Mat4], thread: tuple[str, Port, Mat4],
               thread_contract: Contract | None, thread_world: Any, sizes: Sizes, rules: RuleMeta) -> StackPlan:
    hm, hp, Th = head
    tm, tp, Tt = thread
    plan = StackPlan(fid=f.id, spec=f.spec, thread="M?", d=0.0, head_member=hm, thread_member=tm,
                     head_port=hp, thread_port=tp, T_head=Th, T_thread=Tt)

    def err(rule: str, msg: str, **kw) -> None:
        plan.findings.append(rules.finding(rule, Severity.ERROR, f"fastener {f.id}: {msg}",
                                           [f.id, hm, tm], **kw))
        plan.ok = False

    try:
        plan.thread = thread_of(f.spec)
        plan.d = nominal_d(plan.thread)
        plan.dk, plan.k = sizes.head(plan.thread)
    except KeyError as e:
        err("ASM-FAST-01", f"spec {f.spec!r} does not resolve from the tables: {e}")
        return plan
    d = plan.d
    oh, zh, xh = _world(Th, hp)
    ot, zt, _xt = _world(Tt, tp)
    axis = -zh / np.linalg.norm(zh)
    plan.axis = tuple(map(float, axis))
    plan.x_ref = tuple(map(float, xh))
    seat = oh.copy()
    plan.head_kind = hp.type.value
    if hp.type is PortType.cbore:
        try:
            _cb_d, cb_depth = sizes.cbore(plan.thread)
        except KeyError as e:
            err("ASM-FAST-01", f"counterbore size: {e}")
            return plan
        seat = oh + axis * cb_depth
    elif hp.type not in (PortType.hole_clear, PortType.csk, PortType.face):
        err("ASM-FAST-01", f"head_on port type {hp.type.value} cannot seat a screw head "
                           "(use cbore, hole_clear or face)")
        return plan
    plan.seat = tuple(map(float, seat))
    s_t = float((ot - seat).dot(axis))
    plan.s_thread = s_t
    if s_t < -1e-6:
        err("ASM-FAST-01", f"thread_in port {tm}.{f.thread_in.split('.')[1]} lies behind the head seat "
                           f"(s = {s_t:.3f} mm)", measured={"s_mm": round(s_t, 4)})
        return plan
    facing_head = float(np.dot(zt, -axis)) > 0       # thread port opening faces the head
    eng_fac, eng_note = engagement_factor(thread_contract, rules)
    ins_margin = float(rules.param("FAST-ENG-01", "insert_margin", INSERT_ENG_MARGIN))
    via = f.via or ""
    t = tp.type
    try:
        if t is PortType.hole_insert or via.upper().startswith("CNCK"):
            spec = tp.insert or via
            hole, _mw, L = sizes.insert(spec)
            depth = float(tp.depth) if tp.depth is not None else L + INSERT_DEPTH_MARGIN
            plan.zone, plan.zone_d, plan.zone_kind = (s_t, s_t + L), d, "insert"
            plan.s_bottom = s_t + depth
            plan.insert = (hole, L)
            plan.eng_min, plan.eng_note = L - ins_margin, f"insert {spec}: L - {ins_margin:g}"
            plan.eng_conf_insert = True
        elif t in (PortType.hole_tap, PortType.hole_selftap):
            zd = sizes.tap_drill(plan.thread) if t is PortType.hole_tap else sizes.selftap(plan.thread)[0]
            if tp.depth is not None:
                zl = float(tp.depth)
                plan.s_bottom = s_t + zl
            else:
                run = _run_along(thread_world, ot, axis, zd / 2 + 0.05, 1000.0)
                zl = max(0.0, run[1] - 0.05) if run else 0.0
            plan.zone, plan.zone_d = (s_t, s_t + zl), zd
            plan.zone_kind = "tap" if t is PortType.hole_tap else "selftap"
            plan.eng_min, plan.eng_note = eng_fac * d, f"{eng_note}: {eng_fac:g} d"
        elif t is PortType.nut_trap or via.upper().startswith("ISO4032"):
            s_nut, m = sizes.nut(plan.thread)
            if t is PortType.nut_trap:
                # the nut sits INSIDE the trap pocket, flush with the trap opening
                plan.nut_kind = "trap"
                a0, a1 = (s_t, s_t + m) if facing_head else (s_t - m, s_t)
            else:
                # plain clearance hole + nut: the nut sits on the FAR face, outside the material
                plan.nut_kind = "far_face"
                s_far = s_t
                if facing_head:
                    # the port is on the near face: find the far face along the hole wall
                    try:
                        hd = sizes.clearance(plan.thread, tp.series or "medium")
                    except KeyError:
                        hd = d
                    run = _run_along(thread_world, ot, axis, hd / 2 + 0.05, 1000.0)
                    if not run or run[1] <= 0.05:
                        err("ASM-FAST-01", f"nut on {tm}: no far face found along the hole from "
                                           f"{f.thread_in} (put the thread_in port on the face the nut sits on)")
                        return plan
                    s_far = s_t + run[1] - 0.05
                a0, a1 = s_far, s_far + m
            plan.nut = (s_nut, m, a0, a1)
            xs = np.asarray(xh, float) - (-axis) * float(np.dot(xh, -axis))
            xt = np.asarray(_world(Tt, tp)[2], float)
            xt = xt - (-axis) * float(np.dot(xt, -axis))
            if np.linalg.norm(xs) > 1e-9 and np.linalg.norm(xt) > 1e-9:
                xs, xt = xs / np.linalg.norm(xs), xt / np.linalg.norm(xt)
                plan.nut_rot_deg = math.degrees(math.atan2(float(np.dot(np.cross(xs, xt), -axis)),
                                                           float(np.dot(xs, xt))))
            plan.zone, plan.zone_d, plan.zone_kind = (a0, a1), d, "nut"
            plan.eng_min, plan.eng_note = m, "full nut height m"
        else:
            err("ASM-FAST-01", f"thread_in port type {t.value} cannot take a screw "
                               "(hole_tap, hole_selftap, hole_insert, nut_trap or a via nut)")
            return plan
    except KeyError as e:
        err("ASM-FAST-01", f"size lookup: {e}")
        return plan
    return plan


def choose_length(plan: StackPlan, sizes: Sizes, given: float | None, rules: RuleMeta | None = None) -> None:
    """AF-2: set plan.length (given wins), with the reason in plan.length_source."""
    if plan.zone is None:
        return
    d = plan.d
    series = sorted(sizes.lengths(plan.thread))
    tip = float(rules.param("FAST-LEN-01", "tip_clear_d", TIP_CLEAR_FACTOR)) if rules else TIP_CLEAR_FACTOR

    def tip_ok(l: float) -> bool:
        return plan.s_bottom is None or l <= plan.s_bottom - tip * d + 1e-9

    def eng_ok(l: float) -> bool:
        return min(l, plan.zone[1]) - plan.zone[0] >= plan.eng_min - 1e-9

    if given is not None:
        plan.length, plan.length_source = float(given), "given"
        return
    good = [l for l in series if tip_ok(l) and eng_ok(l)]
    if good:
        plan.length, plan.length_source = good[0], "AF-2"
        return
    no_bottom = [l for l in series if tip_ok(l)]
    if no_bottom:
        plan.length, plan.length_source = no_bottom[-1], "AF-2 (no series length meets engagement)"
    else:
        plan.length, plan.length_source = series[0], "AF-2 (every series length bottoms out)"


def check_stack(plan: StackPlan, sizes: Sizes, rules: RuleMeta, thread_contract: Contract | None) -> None:
    """FAST-LEN-01 / FAST-ENG-01 / FAST-BLIND-01 numbers for the chosen length (engine checks, CAD_RULES §5)."""
    if plan.length is None or plan.zone is None:
        return
    d, l = plan.d, plan.length
    tg = [plan.fid, plan.head_member, plan.thread_member]
    series = sizes.lengths(plan.thread)
    if not any(abs(l - x) < 1e-6 for x in series):
        plan.findings.append(rules.finding("FAST-LEN-01", Severity.ERROR,
                                           f"fastener {plan.fid}: length {l:g} is not an ISO 4762 preferred length",
                                           tg, measured={"length_mm": l}, limit={"series": series},
                                           fix_hint="let AF-2 choose the length (leave Fastener.length unset)"))
    eng = plan.engaged
    if eng < plan.eng_min - 1e-9:
        plan.findings.append(rules.finding(conf=Conf.D if plan.eng_conf_insert else None, rule=
            "FAST-ENG-01", severity=Severity.ERROR,
            msg=f"fastener {plan.fid} ({plan.spec} x {l:g}): engaged {eng:.2f} mm < {plan.eng_min:.2f} mm "
            f"({plan.eng_note}); length source {plan.length_source}", targets=tg,
            measured={"engaged_mm": round(eng, 4), "length_mm": l, "shortfall_mm": round(plan.eng_min - eng, 4)},
            limit={"engaged_min_mm": round(plan.eng_min, 4)},
            fix_hint="thicker threaded part / shorter grip / deeper hole so a series length engages fully"))
    if plan.s_bottom is not None:
        clear = plan.s_bottom - l
        need = float(rules.param("FAST-BLIND-01", "tip_clear_d", TIP_CLEAR_FACTOR)) * d
        if clear < need - 1e-9:
            plan.findings.append(rules.finding(
                "FAST-BLIND-01", Severity.ERROR,
                f"fastener {plan.fid} ({plan.spec} x {l:g}) tip {clear:.2f} mm above the blind-hole bottom "
                f"< {need:.2f} (0.5 d): it bottoms out", tg,
                measured={"tip_clearance_mm": round(clear, 4)}, limit={"min_mm": need},
                fix_hint="shorter screw or deeper hole"))
    if (plan.zone_kind == "tap" and thread_contract is not None and thread_contract.process is Process.cnc):
        zl = plan.zone[1] - plan.zone[0]
        lo_d = float(rules.param("FAST-BLIND-01", "cnc_tapped_min_d", 1.5))
        info_d = float(rules.param("FAST-BLIND-01", "cnc_tapped_info_d", 3.0))
        if zl < lo_d * d - 1e-9:
            plan.findings.append(rules.finding("FAST-BLIND-01", Severity.ERROR,
                                               f"fastener {plan.fid}: CNC tapped length {zl:.2f} < {lo_d:g} d",
                                               tg, measured={"tapped_mm": round(zl, 4)}, limit={"min_mm": lo_d * d}))
        elif zl < info_d * d:
            plan.findings.append(rules.finding("FAST-BLIND-01", Severity.INFO,
                                               f"fastener {plan.fid}: CNC tapped length {zl:.2f} < 3 d "
                                               "(recommended)", tg, measured={"tapped_mm": round(zl, 4)},
                                               limit={"recommended_mm": info_d * d}))


def _cyl(r: float, z0: float, z1: float) -> cq.Shape:
    """Cylinder on the local z axis between z0 < z1."""
    return cq.Solid.makeCylinder(r, z1 - z0, cq.Vector(0, 0, z0), cq.Vector(0, 0, 1))


def screw_solid_local(plan: StackPlan) -> cq.Shape:
    """Screw in its own frame (plan.frame()): head above z = 0, shank down to z = -length."""
    l = float(plan.length or 0.0)
    r = plan.d / 2
    parts = [_cyl(plan.dk / 2, 0.0, plan.k)]
    cuts = [0.0, l]
    if plan.zone is not None:
        cuts += [min(max(plan.zone[0], 0.0), l), min(max(plan.zone[1], 0.0), l)]
    cuts = sorted(set(round(c, 9) for c in cuts))
    for s0, s1 in zip(cuts, cuts[1:]):
        if s1 - s0 < 1e-9:
            continue
        mid = (s0 + s1) / 2
        in_zone = plan.zone is not None and plan.zone[0] <= mid <= plan.zone[1]
        rr = plan.zone_d / 2 if (in_zone and plan.zone_kind in ("tap", "selftap")) else r
        parts.append(_cyl(rr, -s1, -s0))
    out = parts[0]
    for p in parts[1:]:
        out = out.fuse(p)
    return out.clean()


def insert_solid_local(plan: StackPlan) -> cq.Shape | None:
    if plan.insert is None or plan.zone is None:
        return None
    hole, L = plan.insert
    s0 = plan.zone[0]
    tube = _cyl(hole / 2, -(s0 + L), -s0).cut(_cyl(plan.d / 2, -(s0 + L) - 1, -s0 + 1))
    return tube.clean()


def nut_solid_local(plan: StackPlan) -> cq.Shape | None:
    if plan.nut is None:
        return None
    s, m, a0, a1 = plan.nut
    hexa = (cq.Workplane("XY").workplane(offset=-a1).polygon(6, s, circumscribed=True).extrude(a1 - a0)
            .faces(">Z").workplane().hole(plan.d))
    out = hexa.val()
    if abs(plan.nut_rot_deg) > 1e-9:
        out = out.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), plan.nut_rot_deg)
    return out


def tool_solid_local(plan: StackPlan, extra_d: float, length: float, start: float) -> cq.Shape:
    """A8 tool cylinder on the screw axis beyond the head, from local z = start for `length`."""
    return _cyl((plan.dk + extra_d) / 2, start, start + length)
