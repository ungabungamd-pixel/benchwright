"""Interface stubs (HARNESS_DESIGN §3.3.3 Independence): simple solids of each mating neighbour's port features
(face plate, screw/insert proxy, shaft, keepouts), generated from the LOCKED interfaces, so a part can pass DFM and
local fit before its neighbours exist. Stub names are 'stub:<neighbour>' in Finding.targets.

What is generated (from contracts + node.yaml only; no neighbour geometry exists yet):
- every member is placed with cadforge.place (BFS from ground); a stub's transform is T_part^-1 * T_member;
- DIRECT neighbours (a mate joins them to `part`):
    face / seat mate      a 1 mm plate on the neighbour side of the neighbour's face port, covering the neighbour's
                          envelope footprint. Omitted (and listed in make_stubs.notes) when another mate between
                          the same pair is a fit / press_fit / snap / coaxial / revolute, because those features
                          cross the mating plane (lip into groove, shaft into bore) and a plate would be a false clash;
    shaft port            a cylinder of the shaft's nominal d along -z for its depth (default 20 mm);
- keepout ports of EVERY placeable member: a box (w + 2c) x (h + 2c) extruded along +z for depth (default 15 mm),
  the same volume A10 uses;
- every fastener with one end on `part`: 'stub:<fastener id>' = installed-state screw proxy (head dk x k on the
  seat, shank d; tap drill / pilot diameter in the engagement zone) built from the ports and the tables (the
  length is Fastener.length or the AF-2 choice from the declared depths).
Stub solids for neighbours are in the NEIGHBOUR's local frame; fastener proxies are in the node frame; the Mat4 moves
either into `part`'s local frame (solid.moved(T)).
"""
from __future__ import annotations

from typing import Any

import numpy as np

import cadquery as cq

from forge_interfaces.cad import Contract, MateType, NodeSpec, Port, PortType
from forge_interfaces.geometry import Frame, Mat4

from cadforge import place as P
from cadforge.assembly import occ
from cadforge.assembly.sizes import Sizes, default_sizes, nominal_d, thread_of

PLATE_T = 1.0
SHAFT_DEFAULT_DEPTH = 20.0
KEEPOUT_DEFAULT_DEPTH = 15.0
CROSSING = (MateType.fit, MateType.press_fit, MateType.snap, MateType.coaxial, MateType.revolute)


def _plane(p: Frame) -> cq.Plane:
    return cq.Plane(origin=cq.Vector(*p.origin), xDir=cq.Vector(*p.x), normal=cq.Vector(*p.z))


def face_plate(port: Port, contract: Contract | None) -> cq.Shape:
    """1 mm slab behind the face (inside the neighbour) over the neighbour's envelope footprint."""
    slab = cq.Workplane(_plane(port)).rect(2000, 2000).extrude(-PLATE_T).val()
    if contract is not None:
        e = contract.envelope
        box = cq.Solid.makeBox(*(hi - lo for lo, hi in zip(e.min, e.max)), cq.Vector(*e.min))
        cut = slab.intersect(box)
        if cut.Volume() > 1e-6:
            return cut
    return cq.Workplane(_plane(port)).rect(20, 20).extrude(-PLATE_T).val()


def shaft_stub(port: Port) -> cq.Shape:
    depth = float(port.depth) if port.depth is not None else SHAFT_DEFAULT_DEPTH
    return cq.Workplane(_plane(port)).circle(port.d / 2).extrude(-depth).val()


def keepout_stub(port: Port) -> cq.Shape:
    w, h = port.size
    c = port.clearance
    depth = float(port.depth) if port.depth is not None else KEEPOUT_DEFAULT_DEPTH
    return cq.Workplane(_plane(port)).rect(w + 2 * c, h + 2 * c).extrude(depth).val()


def _screw_proxy(f, ports: dict[str, tuple[Port, Mat4]], sizes: Sizes, contracts: dict[str, Contract]) -> cq.Shape:
    hp, Th = ports["head"]
    tp, Tt = ports["thread"]
    thread = thread_of(f.spec)
    d = nominal_d(thread)
    dk, k = sizes.head(thread)
    oh, zh, xh = P.world_frame(Th, hp)
    ot, _zt, _ = P.world_frame(Tt, tp)
    axis = -zh / np.linalg.norm(zh)
    seat = oh.copy()
    if hp.type is PortType.cbore:
        seat = oh + axis * sizes.cbore(thread)[1]
    s_t = float((ot - seat).dot(axis))
    zone_d = d
    if tp.type is PortType.hole_tap:
        zone_d = sizes.tap_drill(thread)
    elif tp.type is PortType.hole_selftap:
        zone_d = sizes.selftap(thread)[0]
    if f.length is not None:
        length = float(f.length)
    else:
        if tp.type is PortType.hole_insert:
            _hole, _mw, L = sizes.insert(tp.insert or f.via)
            need = L - 0.5
            bottom = (float(tp.depth) if tp.depth is not None else L + 1.0) - 0.5 * d
        else:
            tc = contracts.get(P.split_ref(f.thread_in)[0])
            from cadforge.assembly.fasteners import engagement_factor
            need = engagement_factor(tc)[0] * d
            bottom = (float(tp.depth) - 0.5 * d) if tp.depth is not None else None
        series = sorted(sizes.lengths(thread))
        ok = [l for l in series if l - s_t >= need - 1e-9 and (bottom is None or l - s_t <= bottom + 1e-9)]
        fits = [l for l in series if bottom is None or l - s_t <= bottom + 1e-9]
        length = ok[0] if ok else (fits[-1] if fits else series[0])
    z = -axis
    x = xh - z * xh.dot(z)
    x /= np.linalg.norm(x)
    frame = np.eye(4)
    frame[:3, 0], frame[:3, 1], frame[:3, 2], frame[:3, 3] = x, np.cross(z, x), z, seat
    head = cq.Solid.makeCylinder(dk / 2, k, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    shank = cq.Solid.makeCylinder(d / 2, max(1e-3, min(s_t, length)), cq.Vector(0, 0, -min(s_t, length)),
                                  cq.Vector(0, 0, 1))
    solid = head.fuse(shank)
    if length > s_t + 1e-9:
        zone = cq.Solid.makeCylinder(zone_d / 2, length - s_t, cq.Vector(0, 0, -length), cq.Vector(0, 0, 1))
        solid = solid.fuse(zone)
    return occ.moved(solid.clean(), occ.to_mat(frame))


def make_stubs(node: NodeSpec, part: str, contracts: dict[str, Contract],
               ref_ports: dict[str, dict[str, Frame]] | None = None,
               sizes: Sizes | None = None) -> dict[str, tuple[Any, Mat4]]:
    """'stub:<neighbour>' -> (cq solid, transform into `part`'s local frame).
    ref_ports: fixed-ref / frozen-child ports (PcbIface.ports, interface.json); refs without ports get no stub.
    `make_stubs.notes` lists what was omitted and why."""
    notes: list[str] = []
    make_stubs.notes = notes                    # type: ignore[attr-defined]
    placements, _f = P.place_node(node, contracts, ref_ports)
    if part not in placements:
        notes.append(f"{part} is not reachable from ground: no stubs")
        return {}
    to_part = occ.inverse(placements[part])
    ports_of: dict[str, dict[str, Port]] = {n: dict(c.ports) for n, c in contracts.items()}
    for n, ps in (ref_ports or {}).items():
        ports_of.setdefault(n, {k: v for k, v in ps.items() if isinstance(v, Port)})
    pieces: dict[str, list[cq.Shape]] = {}
    pair_mates: dict[str, list] = {}
    for m in node.assembly.mates:
        ma, _ = P.split_ref(m.a)
        mb, _ = P.split_ref(m.b)
        if part in (ma, mb):
            other = mb if ma == part else ma
            pair_mates.setdefault(other, []).append(m)
    for other, mates in pair_mates.items():
        if other not in placements:
            notes.append(f"stub:{other}: neighbour not placed")
            continue
        crossing = any(m.type in CROSSING for m in mates)
        for m in mates:
            ref = m.b if P.split_ref(m.a)[0] == part else m.a
            port = ports_of.get(other, {}).get(P.split_ref(ref)[1])
            if port is None:
                notes.append(f"stub:{other}: port {ref} unknown")
                continue
            if m.type in P.FACE_MATES and port.type is PortType.face:
                if crossing:
                    notes.append(f"stub:{other}: face plate for {m.id} omitted (a fit/coaxial/snap mate between "
                                 f"{part} and {other} crosses the mating plane)")
                else:
                    pieces.setdefault(other, []).append(face_plate(port, contracts.get(other)))
            if port.type is PortType.shaft and port.d:
                pieces.setdefault(other, []).append(shaft_stub(port))
    for member, ports in ports_of.items():
        if member == part or member not in placements:
            continue
        for p in ports.values():
            if p.type is PortType.keepout and p.size is not None:
                pieces.setdefault(member, []).append(keepout_stub(p))
    out: dict[str, tuple[Any, Mat4]] = {}
    for member, solids in pieces.items():
        shape = solids[0] if len(solids) == 1 else cq.Compound.makeCompound(solids)
        out[f"stub:{member}"] = (shape, occ.matmul(to_part, placements[member]))
    sz = None
    for f in node.assembly.fasteners:
        hm, _ = P.split_ref(f.head_on)
        tm, _ = P.split_ref(f.thread_in)
        if part not in (hm, tm):
            continue
        hp = ports_of.get(hm, {}).get(P.split_ref(f.head_on)[1])
        tp = ports_of.get(tm, {}).get(P.split_ref(f.thread_in)[1])
        if hp is None or tp is None or hm not in placements or tm not in placements:
            notes.append(f"stub:{f.id}: fastener ports not resolvable")
            continue
        try:
            sz = sz or sizes or default_sizes()
            solid = _screw_proxy(f, {"head": (hp, placements[hm]), "thread": (tp, placements[tm])}, sz, contracts)
        except KeyError as e:
            notes.append(f"stub:{f.id}: size lookup failed: {e}")
            continue
        out[f"stub:{f.id}"] = (solid, to_part)
    return out
