"""Closed-form placement (HARNESS_DESIGN §3.3.4, CAD_RULES §10 A0). CadQuery's constraint solver is NOT used.

T_b = T_a * P_a * Tz(offset) * Rx(180 deg) * Rz(alpha) * P_b^-1, BFS from the ground part. Loop-closing mates are
not used for placement; A2 (ASM-CONTACT-01) verifies them. Mat4 is row-major (forge_interfaces.geometry).

Per mate type, the scalar that goes into Tz(offset) / Rz(alpha):
  face_to_face, seat, fit, press_fit, snap, fastened   offset = mate.offset, alpha = mate.alpha
  coaxial                                              offset = mate.offset + mate.axial_offset
  revolute                                             alpha  = mate.alpha + pose (deg; default 0 clamped into range)
  slider                                               offset = mate.offset + pose (mm; default 0 clamped into range)
Revolute/slider poses (A9 motion sweep) are passed with `poses={mate_id: value}`; the axis is the a-port z (a mate
`axis` other than a's port z is reported, not silently used). Members are parts, fixed refs and frozen child
nodes; the ports of fixed refs and children come from `ref_ports` (PcbIface.ports / interface.json exports).
"""
from __future__ import annotations

import math
from collections import deque

import numpy as np

from forge_interfaces.cad import Contract, Mate, MateType, NodeSpec
from forge_interfaces.findings import Conf, Finding, Level, Severity
from forge_interfaces.geometry import Frame, Mat4

FACE_MATES = (MateType.face_to_face, MateType.seat)
AXIAL_MATES = (MateType.coaxial, MateType.fastened, MateType.fit, MateType.press_fit, MateType.revolute,
               MateType.slider)

# A2 / A4 frame thresholds (CAD_RULES §10): face mate origins < 0.01 apart and z dot < -0.99996; axes offset
# <= 0.05 and angle <= 0.5 deg.
FACE_ORIGIN_TOL = 0.01
FACE_ZDOT_MAX = -0.99996
AXIS_OFFSET_TOL = 0.05
AXIS_ANGLE_TOL = 0.5


def _np(m: Mat4) -> np.ndarray:
    return np.asarray(m, dtype=float).reshape(4, 4)


def _mat(a: np.ndarray) -> Mat4:
    out = [[float(a[i, j]) for j in range(4)] for i in range(3)]
    return out + [[0.0, 0.0, 0.0, 1.0]]


def _inv(a: np.ndarray) -> np.ndarray:
    r, t = a[:3, :3], a[:3, 3]
    out = np.eye(4)
    out[:3, :3] = r.T
    out[:3, 3] = -r.T @ t
    return out


def _tz(d: float) -> np.ndarray:
    a = np.eye(4)
    a[2, 3] = d
    return a


def _rx180() -> np.ndarray:
    return np.diag([1.0, -1.0, -1.0, 1.0])


def _rz(deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    a = np.eye(4)
    a[0, 0], a[0, 1], a[1, 0], a[1, 1] = c, -s, s, c
    return a


def port_matrix(port: Frame) -> Mat4:
    """4x4 of the port frame: columns x, y = z cross x, z, origin."""
    z = np.asarray(port.z, float)
    x = np.asarray(port.x, float)
    y = np.cross(z, x)
    a = np.eye(4)
    a[:3, 0], a[:3, 1], a[:3, 2], a[:3, 3] = x, y, z, np.asarray(port.origin, float)
    return _mat(a)


def _joint(offset: float, alpha_deg: float) -> np.ndarray:
    return _tz(offset) @ _rx180() @ _rz(alpha_deg)


def mate_transform(T_a: Mat4, P_a: Frame, P_b: Frame, offset: float = 0.0, alpha_deg: float = 0.0) -> Mat4:
    """World transform of part b so that port b is antiparallel to port a at `offset` along a's z."""
    a = _np(T_a) @ _np(port_matrix(P_a)) @ _joint(offset, alpha_deg) @ _inv(_np(port_matrix(P_b)))
    return _mat(a)


def inverse_mate_transform(T_b: Mat4, P_a: Frame, P_b: Frame, offset: float = 0.0, alpha_deg: float = 0.0) -> Mat4:
    """World transform of part a given placed part b (the same mate solved the other way)."""
    a = _np(T_b) @ _np(port_matrix(P_b)) @ _inv(_joint(offset, alpha_deg)) @ _inv(_np(port_matrix(P_a)))
    return _mat(a)


def default_pose(mate: Mate) -> float:
    """Nominal pose of a revolute/slider mate: 0 if inside the range, else the nearer limit."""
    if mate.range is None:
        return 0.0
    lo, hi = mate.range
    return min(max(0.0, lo), hi)


def mate_scalars(mate: Mate, poses: dict[str, float] | None = None) -> tuple[float, float]:
    """(offset, alpha_deg) for the closed form, per mate type (module docstring)."""
    pose = (poses or {}).get(mate.id)
    if mate.type is MateType.coaxial:
        return mate.offset + mate.axial_offset, mate.alpha
    if mate.type is MateType.revolute:
        return mate.offset, mate.alpha + (default_pose(mate) if pose is None else pose)
    if mate.type is MateType.slider:
        return mate.offset + (default_pose(mate) if pose is None else pose), mate.alpha
    return mate.offset, mate.alpha


def split_ref(ref: str) -> tuple[str, str]:
    member, port = ref.split(".", 1)
    return member, port


def members_of(node: NodeSpec) -> list[str]:
    out = list(node.parts)
    for name in list(node.fixed_refs) + list(node.children):
        if name not in out:
            out.append(name)
    return out


def lookup_port(ref: str, contracts: dict[str, Contract],
                ref_ports: dict[str, dict[str, Frame]] | None) -> Frame | None:
    member, port = split_ref(ref)
    if member in contracts:
        return contracts[member].ports.get(port)
    if ref_ports and member in ref_ports:
        return ref_ports[member].get(port)
    return None


def _finding(rule: str, msg: str, targets: list[str], **kw) -> Finding:
    return Finding(rule=rule, severity=Severity.ERROR, src=["assemcad", "harness"], conf=Conf.V,
                   level=Level.asm, targets=targets, msg=msg, **kw)


def world_frame(T: Mat4, port: Frame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(origin, z, x) of a port in world coordinates."""
    a = _np(T) @ _np(port_matrix(port))
    return a[:3, 3].copy(), a[:3, 2].copy(), a[:3, 0].copy()


def loop_mismatch(mate: Mate, T_a: Mat4, P_a: Frame, T_b: Mat4, P_b: Frame, origin_tol: float = FACE_ORIGIN_TOL,
                  zdot_max: float = FACE_ZDOT_MAX, axis_offset: float = AXIS_OFFSET_TOL,
                  axis_angle: float = AXIS_ANGLE_TOL) -> dict | None:
    """Frame-level disagreement of a mate whose both ends are already placed; None if it agrees.
    Face mates: b's origin must sit at a's origin + offset * z_a (< 0.01) with z antiparallel (dot < -0.99996).
    Axial mates: the two axes must be colinear (offset <= 0.05, angle <= 0.5 deg)."""
    oa, za, _ = world_frame(T_a, P_a)
    ob, zb, _ = world_frame(T_b, P_b)
    if mate.type in FACE_MATES or mate.type is MateType.snap:
        off, _alpha = mate_scalars(mate)
        dist = float(np.linalg.norm(ob - (oa + za * off)))
        zdot = float(za.dot(zb))
        if dist >= origin_tol or zdot >= zdot_max:
            return {"origin_dist_mm": round(dist, 6), "z_dot": round(zdot, 6)}
        return None
    w = ob - oa
    axis_off = float(np.linalg.norm(w - za * w.dot(za)))
    ang = math.degrees(math.acos(min(1.0, abs(float(za.dot(zb))))))
    if axis_off > axis_offset or ang > axis_angle:
        return {"axis_offset_mm": round(axis_off, 6), "angle_deg": round(ang, 6)}
    return None


def place_node(node: NodeSpec, contracts: dict[str, Contract],
               ref_ports: dict[str, dict[str, Frame]] | None = None,
               poses: dict[str, float] | None = None) -> tuple[dict[str, Mat4], list[Finding]]:
    """Placements for every member reachable from ground + A0 (ASM-PLACE-01) findings for unreachable parts.
    ref_ports: fixed-ref name -> its ports (e.g. from PcbIface.ports).
    poses: revolute/slider mate id -> pose (A9 sweep); default = the nominal pose."""
    placements, findings, _tree = place_with_tree(node, contracts, ref_ports, poses)
    return placements, findings


def place_with_tree(node: NodeSpec, contracts: dict[str, Contract],
                    ref_ports: dict[str, dict[str, Frame]] | None = None,
                    poses: dict[str, float] | None = None
                    ) -> tuple[dict[str, Mat4], list[Finding], dict[str, str]]:
    """place_node plus the BFS tree: member -> id of the mate that placed it (ground -> '')."""
    members = members_of(node)
    ground = node.assembly.ground
    findings: list[Finding] = []
    placements: dict[str, Mat4] = {}
    tree: dict[str, str] = {}
    if ground not in members:
        findings.append(_finding("ASM-PLACE-01", f"ground {ground!r} is not a member of the node", [ground]))
        return placements, findings, tree
    placements[ground] = _mat(np.eye(4))
    tree[ground] = ""

    # resolve every mate's ports once; a mate with an unknown port cannot place anything
    usable: list[tuple[Mate, str, str, Frame, Frame]] = []
    for m in node.assembly.mates:
        ma, _ = split_ref(m.a)
        mb, _ = split_ref(m.b)
        pa, pb = lookup_port(m.a, contracts, ref_ports), lookup_port(m.b, contracts, ref_ports)
        bad = [r for r, p in ((m.a, pa), (m.b, pb)) if p is None]
        if bad:
            findings.append(_finding("ASM-PLACE-01", f"mate {m.id}: unknown port(s) {bad}", [ma, mb],
                                     fix_hint="every mate must reference ports declared in the contracts"))
            continue
        if ma == mb:
            findings.append(_finding("ASM-PLACE-01", f"mate {m.id} connects {ma!r} to itself", [ma]))
            continue
        if m.axis is not None and m.type in (MateType.revolute, MateType.slider):
            za = np.asarray(pa.z, float)
            ax = np.asarray(m.axis, float)
            if np.linalg.norm(ax) == 0 or abs(abs(ax.dot(za)) / np.linalg.norm(ax) - 1.0) > 1e-6:
                findings.append(_finding("ASM-PLACE-01",
                                         f"mate {m.id}: axis {list(m.axis)} differs from port {m.a} z {list(pa.z)}; "
                                         "the motion axis is the a-port z", [ma, mb]))
        usable.append((m, ma, mb, pa, pb))

    used: set[str] = set()
    queue = deque([ground])
    while queue:
        cur = queue.popleft()
        for m, ma, mb, pa, pb in usable:
            if m.id in used or cur not in (ma, mb):
                continue
            other = mb if cur == ma else ma
            if other in placements:
                continue
            off, alpha = mate_scalars(m, poses)
            if cur == ma:
                placements[mb] = mate_transform(placements[ma], pa, pb, off, alpha)
            else:
                placements[ma] = inverse_mate_transform(placements[mb], pa, pb, off, alpha)
            tree[other] = m.id
            used.add(m.id)
            queue.append(other)

    for name in members:
        if name not in placements:
            findings.append(_finding("ASM-PLACE-01", f"{name!r} is not reachable from ground {ground!r} by mates",
                                     [name], fix_hint="add a mate from a placed part to this member"))

    # loop-closing mates: verified, never used for placement
    for m, ma, mb, pa, pb in usable:
        if m.id in used or ma not in placements or mb not in placements:
            continue
        mis =loop_mismatch(m, placements[ma], pa, placements[mb], pb)
        if mis is not None:
            findings.append(_finding("ASM-PLACE-01",
                                     f"loop-closing mate {m.id} ({m.type.value}) disagrees with the placement "
                                     f"from the tree: {mis}", [ma, mb], measured=mis,
                                     limit={"origin_dist_mm": FACE_ORIGIN_TOL, "z_dot": FACE_ZDOT_MAX}
                                     if m.type in FACE_MATES else
                                     {"axis_offset_mm": AXIS_OFFSET_TOL, "angle_deg": AXIS_ANGLE_TOL},
                                     fix_hint="move the port (or the part) so every mate around the loop agrees"))
    return placements, findings, tree


def subtree(tree: dict[str, str], node: NodeSpec, mate_id: str) -> set[str]:
    """Members placed downstream of `mate_id` in the BFS tree (the moving side of a revolute/slider)."""
    child_of: dict[str, list[str]] = {}
    mate_by_id = {m.id: m for m in node.assembly.mates}
    for member, mid in tree.items():
        if not mid:
            continue
        m = mate_by_id[mid]
        ma, _ = split_ref(m.a)
        mb, _ = split_ref(m.b)
        parent = ma if member == mb else mb
        child_of.setdefault(parent, []).append(member)
    roots = [mbr for mbr, mid in tree.items() if mid == mate_id]
    out: set[str] = set()
    stack = list(roots)
    while stack:
        cur = stack.pop()
        if cur in out:
            continue
        out.add(cur)
        stack.extend(child_of.get(cur, []))
    return out
