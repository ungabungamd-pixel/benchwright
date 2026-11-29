"""The A0-A14 engine (CAD_RULES §10) plus the asm-level fit rules (§6) over a loaded Scene.
Entry point: run_engine(scene, ...) -> AssemblyReport.

Order of work:
  A0  closed-form placement (cadforge.place), unreachable members, loop-closing mates
      synthetic fasteners in the installed state (cadforge.assembly.fasteners), AF-2 lengths; every member with a
      coaxial hole_clear/cbore/csk port between the head seat and the thread port is part of the stack
  A1  every leaf pair: AABB broad phase (rtree, boxes enlarged by c_req) -> OCCT COMMON (fuzzy 1e-5, HasErrors)
      -> manifold3d mesh fallback ('mesh-checked') -> CHECK-FAIL. Declared press_fit pairs may overlap within
      0.8-1.2 x the engine-computed analytic volume. Never waivable.
  A2  declared face mates realised (frames + contact < 0.01); zero-distance contact only on declared pairs
  A3  undeclared neighbours keep c_req (static 0.30 / moving = running gap / machined = 2768-m stack + 0.1);
      a PCB pair is left to A14 only when A14 judges it (the partner is printed)
  A4  coaxial / fastened / fit / press_fit / revolute axes and fastener stacks (every clamped hole) line up
      (A4b hole pattern: U, WARN)
  A5  fastener stacks: FAST-LEN-01, FAST-ENG-01, FAST-BLIND-01, head seated (FAST-CBORE-01), screw solids in A1
  A6  DOF bookkeeping on the whole mechanism (cadforge.assembly.dof)
  A7  disassembly search in reverse order along the insertion axis or +-X/Y/Z (20 steps to the bbox diagonal)
  A8  tool access cylinder (WARN)
  A9  revolute every 5 deg + limits, slider every 1 mm: A1 + moving-class A3 on the moving subtree
  A10 keepout volumes (keepout ports extruded along +z, frozen-child internal keepouts and swept volumes) stay empty
  A11 leaf solids inside the node budget (checked by the PARENT, in the parent frame, for a node that has one;
      in the node's own frame only for a root) and the plan budgets in project.yaml
  A12 functional gaps: nominal - sum(tol) >= 0 (RSS as INFO, U)
  A13 DFA Nmin/N from the contracts' Boothroyd-Dewhurst answers
  A14 PCB: 1.0 mm to printed walls, connector keepout centred within 0.3, mounting holes coaxial (via A4)
  FIT FIT-FDM-01 (printed: modelled per-side gap = gap_per_side[fit] +- 0.02), FIT-ISO286-01 (machined: shared
      nominal, coaxial <= 0.02 / 0.1 deg, class category), FIT-PRESS-01 (WARN; not evaluable without a materials
      table - reported, never silently passed) on every declared fit / revolute / slider / coaxial / press_fit mate

Frozen children (HARNESS_DESIGN §3.3.2 S5): every child leaf keeps its own identity (process, PCB flag, keepouts)
from interface.json, and a mate to an exported child port declares ONLY the leaf that carries that port.
Every check that cannot evaluate records CHECK-FAIL (never a pass)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

import cadquery as cq

from forge_interfaces.approval import ignored_waiver_notes, split_waivers
from forge_interfaces.cad import (FDM_FITS, ISO286_FIT_RE, AssemblyReport, Contract, Mate, MateType, Port, PortType,
                                  Process)
from forge_interfaces.findings import Conf, Finding, Severity
from forge_interfaces.geometry import Mat4

from cadforge import place as P
from cadforge.assembly import dof, fasteners as FA, occ
from cadforge.assembly.rulemeta import RuleMeta
from cadforge.assembly.scene import IDENTITY, Member, Scene
from cadforge.assembly.sizes import Sizes

CONTACT_TOL = 0.01
KEEPOUT_DEFAULT_DEPTH = 15.0
COAX_MATES = (MateType.coaxial, MateType.fastened, MateType.fit, MateType.press_fit, MateType.revolute)
FIT_MATES = (MateType.fit, MateType.revolute, MateType.slider, MateType.coaxial, MateType.press_fit)
HOLE_PORTS = (PortType.bore, PortType.hole_clear, PortType.hole_tap, PortType.hole_insert, PortType.hole_selftap)
SHAFT_PORTS = (PortType.shaft, PortType.boss)
THROUGH_PORTS = (PortType.hole_clear, PortType.cbore, PortType.csk)
THROUGH_SEARCH_OFFSET = 0.5      # mm: a hole this close to the screw axis belongs to the stack (A4 then checks 0.05)
THROUGH_SEARCH_ANGLE = 2.0       # deg
FIT_SEARCH_OFFSET = 1.0          # mm / deg: the mated cylinder at a fit port
FIT_SEARCH_ANGLE = 1.0
DIRS = [(0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)]


@dataclass
class Leaf:
    name: str
    member: str                  # member name (parts/refs/children), or the fastener leaf's own name
    group: str                   # disassembly item: member name, fastener id, or a far-face nut's own name
    kind: str                    # part | ref | child | screw | insert | nut
    local: cq.Shape
    T: Mat4
    world: cq.Shape = None       # type: ignore[assignment]
    bb: tuple = None             # type: ignore[assignment]
    process: str | None = None
    is_pcb: bool = False
    rel: str = ""                # relation key of declared pairs: member (part/ref), own name (child leaf, fastener)
    info: dict = field(default_factory=dict)   # identity: part, sub_kind, material, spec, length, print_up, fid
    part_T: Mat4 = field(default_factory=lambda: [r[:] for r in IDENTITY])   # part-local frame in `local`'s frame

    def place(self, T: Mat4) -> None:
        self.T = T
        self.world = occ.moved(self.local, T)
        self.bb = occ.bbox(self.world, optimal=False)

    @property
    def sub_kind(self) -> str:
        return self.info.get("sub_kind", self.kind)


@dataclass
class PairResult:
    a: str
    b: str
    overlap: occ.Interference | None = None
    dist: occ.Distance | None = None
    c_req: float = 0.0


def _rules_version() -> str:
    try:
        from cadforge.rules import RULES_VERSION
        return RULES_VERSION
    except Exception:  # noqa: BLE001
        return "unknown"


class Engine:
    def __init__(self, scene: Scene, profile: dict, sizes: Sizes, rules: RuleMeta | None = None, round: int = 1,
                 approved_waivers: list | None = None):
        self.s = scene
        # forge's cad_waive ledger (params['waivers']): only node.yaml waivers in it are applied (SECURITY 1b).
        # None = no ledger (the owner runs cadforge himself): node.yaml waivers are his own.
        self.approved_waivers = None if approved_waivers is None else list(approved_waivers)
        self.node = scene.node
        self.profile = profile
        self.sizes = sizes
        self.R = rules or RuleMeta.load(profile)
        if not self.R.profile:
            self.R.profile = profile
        # thresholds from the rule rows (CAD_RULES defaults when a row is missing)
        self.eps = float(self.R.param("ASM-INT-01", "volume_max_mm3", occ.OVERLAP_EPS))
        self.fuzzy = float(self.R.param("ASM-INT-01", "fuzzy_value", occ.FUZZY))
        self.contact_tol = float(self.R.param("ASM-CONTACT-01", "distance_tol", CONTACT_TOL))
        self.origin_tol = float(self.R.param("ASM-CONTACT-01", "origin_tol", P.FACE_ORIGIN_TOL))
        self.zdot_max = float(self.R.param("ASM-CONTACT-01", "antiparallel_dot_max", P.FACE_ZDOT_MAX))
        self.round = round
        self.findings: list[Finding] = []
        self.check_fail: list[str] = []
        self.meta: dict[str, Any] = {"rules_source": self.R.source, "load_errors": list(scene.load_errors)}
        self.leaves: dict[str, Leaf] = {}
        self.plans: dict[str, FA.StackPlan] = {}
        self.placements: dict[str, Mat4] = {}
        self.tree: dict[str, str] = {}
        self.pairs: dict[frozenset, PairResult] = {}
        self.mesh_pairs: list[tuple[str, str]] = []
        self.pairs_checked = 0
        self.declared: set[frozenset] = set()
        self.moving: dict[str, set[str]] = {}
        self.nut_groups: dict[str, str] = {}      # far-face nut group -> fastener id

    # ------------------------------------------------------------------ helpers
    def inter(self, a: Any, b: Any) -> occ.Interference:
        return occ.interference(a, b, fuzzy=self.fuzzy, eps=self.eps)

    def add(self, rule: str, sev: Severity, msg: str, targets: list[str], **kw) -> Finding:
        f = self.R.finding(rule, sev, msg, targets, **kw)
        self.findings.append(f)
        return f

    def fail(self, what: str) -> None:
        self.check_fail.append(what)

    @property
    def members(self) -> dict[str, Member]:
        return self.s.members

    def contract(self, member: str) -> Contract | None:
        m = self.members.get(member)
        return m.contract if m else None

    def port(self, ref: str) -> Port | None:
        member, port = P.split_ref(ref)
        m = self.members.get(member)
        return m.ports.get(port) if m else None

    def leaves_of(self, member: str) -> list[Leaf]:
        return [l for l in self.leaves.values() if l.member == member]

    def carriers(self, ref: str) -> list[str]:
        """Relation keys of the leaves that carry port `ref`: the member itself for a part / fixed ref; for a frozen
        child, only the child leaf that carries the exported port (interface.json port_leaves)."""
        member, port = P.split_ref(ref)
        m = self.members.get(member)
        if m is None:
            return []
        if m.kind == "child":
            return [x for x in m.port_leaves.get(port, []) if x in self.leaves]
        return [member]

    def carrier_leaves(self, ref: str) -> list[Leaf]:
        member, _port = P.split_ref(ref)
        m = self.members.get(member)
        if m is None:
            return []
        if m.kind == "child":
            return [self.leaves[x] for x in self.carriers(ref)]
        return self.leaves_of(member)

    def is_printed(self, leaf: Leaf) -> bool:
        return leaf.process == Process.fdm.value

    def _shape_of(self, leaves: list[Leaf]) -> Any:
        return leaves[0].world if len(leaves) == 1 else cq.Compound.makeCompound([l.world for l in leaves])

    # ------------------------------------------------------------------ A0 + fasteners
    def _member_info(self, m: Member) -> dict:
        if m.kind == "part":
            c = m.contract
            return {"part": m.name, "sub_kind": "part", "material": m.material, "process": m.process,
                    "function": c.function if c else "",
                    "print_up": c.print_orientation.up.value if c else None}
        return {"part": m.name, "sub_kind": "ref", "material": "purchased", "process": "purchased",
                "spec": m.meta.get("ref", ""), "function": ""}

    def place(self) -> None:
        placements, f, tree = P.place_with_tree(self.node, self.s.contracts, self.s.ref_ports)
        self.placements, self.tree = placements, tree
        self.findings.extend(f)
        for name, m in self.members.items():
            if name not in placements:
                continue
            for lname, shp in m.leaves.items():
                if m.kind == "child":
                    li = m.leaf_info.get(lname)
                    info = {"sub_kind": "unknown", "part": lname.split("/")[-1]}
                    process, is_pcb, part_T = None, False, [r[:] for r in IDENTITY]
                    if li is not None:
                        info = {"part": li.part, "sub_kind": li.kind, "material": li.material, "process": li.process,
                                "spec": li.spec, "length": li.length, "print_up": li.print_up,
                                "function": li.function, "child": name}
                        process, is_pcb, part_T = li.process, li.is_pcb, li.T
                    lf = Leaf(name=lname, member=name, group=name, kind="child", local=shp, T=placements[name],
                              process=process, is_pcb=is_pcb, rel=lname, info=info, part_T=part_T)
                else:
                    lf = Leaf(name=lname, member=name, group=name, kind=m.kind, local=shp, T=placements[name],
                              process=m.process, is_pcb=m.is_pcb, rel=name, info=self._member_info(m))
                lf.place(placements[name])
                self.leaves[lname] = lf
        # contact is allowed only on declared mates and fastener stacks (CAD_RULES §13); `nested` is an envelope
        # statement (R-DEC-6, plan time) and declares no contact
        for a in self.node.assembly.mates:
            ca, cb = self.carriers(a.a), self.carriers(a.b)
            for ref, c in ((a.a, ca), (a.b, cb)):
                mem, pn = P.split_ref(ref)
                m = self.members.get(mem)
                if m is not None and m.kind == "child" and m.leaves and not c:
                    self.fail(f"ASM-CONTACT-01 mate {a.id}: child {mem} interface.json does not name the leaf that "
                              f"carries port {pn} (re-freeze the child)")
            for x in ca:
                for y in cb:
                    self.declared.add(frozenset((x, y)))
        for a in self.node.assembly.mates:
            if a.type in (MateType.revolute, MateType.slider) and a.id in tree.values():
                self.moving[a.id] = P.subtree(tree, self.node, a.id)

    def _find_through(self, plan: FA.StackPlan) -> None:
        """Intermediate clamped members: a hole_clear / cbore / csk port coaxial with the screw axis whose origin lies
        between the head seat (s = 0) and the thread port (s = s_thread)."""
        seat = np.asarray(plan.seat, float)
        ax = np.asarray(plan.axis, float)
        for name, m in self.members.items():
            if name in (plan.head_member, plan.thread_member) or name not in self.placements:
                continue
            for pn, p in m.ports.items():
                if p.type not in THROUGH_PORTS:
                    continue
                o, z, _x = P.world_frame(self.placements[name], p)
                if occ.angle_deg(z, ax) > THROUGH_SEARCH_ANGLE or occ.line_offset(o, seat, ax) > THROUGH_SEARCH_OFFSET:
                    continue
                s = float((o - seat).dot(ax))
                if -1e-3 <= s <= plan.s_thread + 1e-3:
                    plan.through_ports.append((name, pn))
                    if name not in plan.through:
                        plan.through.append(name)

    def build_fasteners(self) -> None:
        info = {}
        for f in self.node.assembly.fasteners:
            hm, _ = P.split_ref(f.head_on)
            tm, _ = P.split_ref(f.thread_in)
            hp, tp = self.port(f.head_on), self.port(f.thread_in)
            if hp is None or tp is None or hm not in self.placements or tm not in self.placements:
                self.add("ASM-FAST-01", Severity.ERROR,
                         f"fastener {f.id}: head_on/thread_in port missing or member not placed",
                         [f.id, hm, tm])
                continue
            tw, hw = self.carrier_leaves(f.thread_in), self.carrier_leaves(f.head_on)
            if not tw or not hw:
                self.fail(f"ASM-FAST-01 {f.id}: {tm if not tw else hm} has no solid at the port, the stack cannot be "
                          "evaluated")
                continue
            plan = FA.plan_stack(f, (hm, hp, self.placements[hm]), (tm, tp, self.placements[tm]),
                                 self.contract(tm), self._shape_of(tw), self.sizes, self.R)
            self.findings.extend(plan.findings)
            self.plans[f.id] = plan
            if not plan.ok:
                continue
            self._find_through(plan)
            FA.choose_length(plan, self.sizes, f.length, self.R)
            n0 = len(plan.findings)
            FA.check_stack(plan, self.sizes, self.R, self.contract(tm))
            self.findings.extend(plan.findings[n0:])
            fr = plan.frame()
            sc = Leaf(name=f.id, member=f.id, group=f.id, kind="screw", local=FA.screw_solid_local(plan), T=fr,
                      process="purchased", rel=f.id,
                      info={"part": f.id, "sub_kind": "screw", "spec": f.spec, "length": plan.length,
                            "material": "steel", "fid": f.id})
            sc.place(fr)
            self.leaves[f.id] = sc
            stack_leaves = [f.id]
            ins = FA.insert_solid_local(plan)
            if ins is not None:
                n = f"{f.id}_insert"
                lf = Leaf(name=n, member=n, group=tm, kind="insert", local=ins, T=fr, process="purchased", rel=n,
                          info={"part": n, "sub_kind": "insert", "material": "brass", "fid": f.id,
                                "spec": f.via or tp.insert or plan.thread})
                lf.place(fr)
                self.leaves[n] = lf
                stack_leaves.append(n)
            nut = FA.nut_solid_local(plan)
            if nut is not None:
                n = f"{f.id}_nut"
                # a trap nut is pushed into the pocket before the screw (it rides with the trap part); a far-face
                # nut goes on after the screw and comes off first along the screw axis (its own group)
                group = tm if plan.nut_kind == "trap" else n
                if group == n:
                    self.nut_groups[n] = f.id
                lf = Leaf(name=n, member=n, group=group, kind="nut", local=nut, T=fr, process="purchased", rel=n,
                          info={"part": n, "sub_kind": "nut", "material": "steel", "fid": f.id,
                                "spec": f"ISO4032-{plan.thread}"})
                lf.place(fr)
                self.leaves[n] = lf
                stack_leaves.append(n)
            # A2/A3: every synthetic stack solid may touch every member the stack clamps (head, intermediate parts,
            # thread part) and the other stack solids
            stack_rels = set(self.carriers(f.head_on)) | set(self.carriers(f.thread_in))
            for mem, pn in plan.through_ports:
                stack_rels |= set(self.carriers(f"{mem}.{pn}"))
            for x in stack_leaves:
                self.declared |= {frozenset((x, r)) for r in stack_rels}
                self.declared |= {frozenset((x, y)) for y in stack_leaves if y != x}
            self.placements[f.id] = fr
            info[f.id] = {"spec": f.spec, "length": plan.length, "length_source": plan.length_source,
                          "engaged_mm": round(plan.engaged, 4), "engaged_min_mm": round(plan.eng_min, 4),
                          "grip_mm": round(plan.zone[0], 4) if plan.zone else None, "zone": plan.zone_kind,
                          "through": list(plan.through), **({"nut": plan.nut_kind} if plan.nut else {})}
        self.meta["fasteners"] = info

    # ------------------------------------------------------------------ pair relations
    def rel_key(self, a: Leaf, b: Leaf) -> frozenset:
        return frozenset((a.rel or a.member, b.rel or b.member))

    def is_declared(self, a: Leaf, b: Leaf) -> bool:
        return self.rel_key(a, b) in self.declared

    def is_moving_pair(self, a: Leaf, b: Leaf) -> bool:
        for mv in self.moving.values():
            ga, gb = self._owner(a), self._owner(b)
            if (ga in mv) != (gb in mv):
                return True
        return False

    def _owner(self, leaf: Leaf) -> str:
        """Member that carries a leaf through motion: a screw (and a far-face nut) rides on its head member, an
        insert and a trap nut on the threaded member."""
        if leaf.kind in ("screw", "nut", "insert"):
            p = self.plans.get(leaf.info.get("fid", leaf.group))
            if p is None:
                return leaf.group
            if leaf.kind == "insert" or (leaf.kind == "nut" and p.nut_kind == "trap"):
                return p.thread_member
            return p.head_member
        return leaf.member

    def same_child(self, a: Leaf, b: Leaf) -> bool:
        return a.kind == "child" and b.kind == "child" and a.member == b.member

    def c_req(self, a: Leaf, b: Leaf) -> float:
        if self.is_moving_pair(a, b):
            return float(self.R.param("ASM-CLR-01", "c_moving", self.profile["gap_per_side"]["running"]))
        if a.process == Process.cnc.value and b.process == Process.cnc.value:
            ta = self._iso2768(a)
            tb = self._iso2768(b)
            return ta + tb + float(self.R.param("ASM-CLR-01", "machined_margin", 0.1))
        return float(self.R.param("ASM-CLR-01", "c_static", self.profile["clearance_static"]))

    def _iso2768(self, leaf: Leaf, cls: str = "m") -> float:
        size = max(np.subtract(leaf.bb[1], leaf.bb[0]))
        try:
            return self.sizes.iso2768(cls, float(size))
        except KeyError:
            self.fail(f"A3 ISO 2768-m band for {leaf.name} ({size:.1f} mm)")
            return 0.0

    def c_max(self) -> float:
        g = self.profile["gap_per_side"]
        return max(float(self.profile["clearance_static"]), float(g["running"]),
                   float(self.profile.get("clearance_pcb", 1.0)), 2.0)

    def candidate_pairs(self, leaves: list[Leaf], enlarge: float) -> list[tuple[Leaf, Leaf]]:
        from rtree import index
        idx = index.Index(properties=index.Property(dimension=3))
        for i, l in enumerate(leaves):
            lo, hi = l.bb
            idx.insert(i, (lo[0] - enlarge, lo[1] - enlarge, lo[2] - enlarge,
                           hi[0] + enlarge, hi[1] + enlarge, hi[2] + enlarge))
        out = []
        for i, l in enumerate(leaves):
            lo, hi = l.bb
            # raw box i meets enlarged box j  <=>  gap(i, j) <= enlarge: symmetric, so j > i finds every pair once
            for j in idx.intersection((lo[0], lo[1], lo[2], hi[0], hi[1], hi[2])):
                if j > i:
                    out.append((l, leaves[j]))
        return out

    # ------------------------------------------------------------------ A1 / A2 / A3
    def pairwise(self) -> None:
        leaves = list(self.leaves.values())
        cands = self.candidate_pairs(leaves, self.c_max())
        press = self._press_fit_expectations()
        for a, b in cands:
            if a.member == b.member or self.same_child(a, b):
                continue
            c = self.c_req(a, b)
            gap = occ.bbox_gap(a.bb, b.bb)
            if gap > max(c, self.profile.get("clearance_pcb", 1.0) if (a.is_pcb or b.is_pcb) else c) + 1e-9:
                continue
            pr = PairResult(a.name, b.name, c_req=c)
            self.pairs[frozenset((a.name, b.name))] = pr
            if gap <= occ.FUZZY:
                self.pairs_checked += 1
                pr.overlap = self.inter(a.world, b.world)
                if pr.overlap.method == "mesh-checked":
                    self.mesh_pairs.append((a.name, b.name))
                if pr.overlap.volume is None:
                    self.fail(f"ASM-INT-01 {a.name}|{b.name}: {pr.overlap.error}")
                    continue
                if pr.overlap.overlaps:
                    self._report_overlap(a, b, pr.overlap, press)
                    continue
            pr.dist = occ.min_distance(a.world, b.world)
            if pr.dist is None:
                self.fail(f"ASM-CLR-01 distance {a.name}|{b.name}")
                continue
            self._contact_and_clearance(a, b, pr)

    def _report_overlap(self, a: Leaf, b: Leaf, ov: occ.Interference, press: dict[frozenset, tuple]) -> None:
        key = self.rel_key(a, b)
        tg = [a.name, b.name]
        if key in press:
            mate_id, expected = press[key]
            lo_f = float(self.R.param("ASM-INT-01", "press_fit_ratio_min", 0.8))
            hi_f = float(self.R.param("ASM-INT-01", "press_fit_ratio_max", 1.2))
            if expected and lo_f * expected <= ov.volume <= hi_f * expected:
                self.add("ASM-INT-01", Severity.INFO,
                         f"press fit {mate_id}: overlap {ov.volume:.3f} mm3 within {lo_f}-{hi_f} x engine-computed "
                         f"{expected:.3f} mm3", tg, measured={"press_overlap_mm3": round(ov.volume, 4)},
                         limit={"expected_mm3": round(expected, 4), "band": [lo_f, hi_f]}, method=ov.method)
                return
            self.add("ASM-INT-01", Severity.ERROR,
                     f"press fit {mate_id}: overlap {ov.volume:.3f} mm3 outside {lo_f}-{hi_f} x expected "
                     f"{expected if expected is not None else 'n/a'}", tg,
                     measured={"overlap_mm3": round(ov.volume, 4)},
                     limit={"expected_mm3": expected, "band": [lo_f, hi_f]}, at=ov.centroid, at_bbox=ov.bbox,
                     method=ov.method, fix_hint="the interference must equal the analytic press-fit volume")
            return
        self.add("ASM-INT-01", Severity.ERROR,
                 f"{a.name} and {b.name} overlap by {ov.volume:.3f} mm3", tg,
                 measured={"overlap_mm3": round(ov.volume, 4)}, limit={"overlap_mm3": self.eps},
                 at=ov.centroid, at_bbox=ov.bbox, method=ov.method,
                 fix_hint="move or resize one part; overlap is never waivable")

    def _a14_judges(self, a: Leaf, b: Leaf) -> bool:
        """A14 owns the clearance of a PCB to a PRINTED part (1.0 mm); every other PCB pair keeps A3's c_req."""
        return (a.is_pcb and self.is_printed(b)) or (b.is_pcb and self.is_printed(a))

    def _contact_and_clearance(self, a: Leaf, b: Leaf, pr: PairResult) -> None:
        d = pr.dist.value
        tg = [a.name, b.name]
        mid = tuple((x + y) / 2 for x, y in zip(pr.dist.p_a, pr.dist.p_b))
        if self.is_declared(a, b):
            if d < self.contact_tol:
                self.meta.setdefault("contacts", []).append(sorted((a.name, b.name)))
            return
        if d < self.contact_tol:
            self.add("ASM-CONTACT-01", Severity.ERROR,
                     f"{a.name} touches {b.name} (distance {d:.4f}) but no mate or fastener stack joins them; "
                     "+-0.2 print accuracy turns this into an overlap", tg,
                     measured={"distance_mm": round(d, 5), "shortfall_mm": round(pr.c_req - d, 5)},
                     limit={"contact_only_on_declared_mates": True}, at=mid,
                     fix_hint="declare a mate or move the parts apart by the clearance")
            return
        if self._a14_judges(a, b):
            return                      # A14 checks this pair against clearance_pcb (1.0)
        if d < pr.c_req - 1e-9:
            self.add("ASM-CLR-01", Severity.ERROR,
                     f"{a.name} - {b.name} clearance {d:.3f} < {pr.c_req:.3f} mm", tg,
                     measured={"distance_mm": round(d, 5), "shortfall_mm": round(pr.c_req - d, 5)},
                     limit={"c_req_mm": pr.c_req}, at=mid,
                     fix_hint="add clearance (add_clearance within the fit class / move_port)")

    def _press_fit_expectations(self) -> dict[frozenset, tuple[str, float | None]]:
        out: dict[frozenset, tuple[str, float | None]] = {}
        given = {e.mate: e.volume_mm3 for e in self.node.assembly.expected_overlaps}
        computed = {}
        for m in self.node.assembly.mates:
            if m.type is not MateType.press_fit:
                continue
            exp = self._analytic_press_volume(m)
            computed[m.id] = exp
            if m.id not in given:
                # policy 5: add_expected_overlap only for press_fit mates, value computed by the engine. Without the
                # declared entry the overlap is NOT allowed; the computed value is offered in meta.
                continue
            for x in self.carriers(m.a):
                for y in self.carriers(m.b):
                    out[frozenset((x, y))] = (m.id, exp)
        self.meta["press_fit_expected_mm3"] = computed
        return out

    def _analytic_press_volume(self, m: Mate) -> float | None:
        """pi (R_shaft^2 - R_bore^2) L from the DECLARED port diameters (the bore as features.py stamps it), with L
        the measured axial overlap of the two cylinders (else the bore port depth). Computed from the contract,
        never from the overlap being judged, so a wrongly modelled interference cannot certify itself."""
        ma, _ = P.split_ref(m.a)
        mb, _ = P.split_ref(m.b)
        pa, pb = self.port(m.a), self.port(m.b)
        if pa is None or pb is None or ma not in self.placements or mb not in self.placements:
            return None
        concave = {PortType.bore, PortType.hole_clear, PortType.hole_tap, PortType.hole_insert}
        if pa.type in concave and pb.type is PortType.shaft:
            (bm, bp, br), (sm, sp, sr) = (ma, pa, m.a), (mb, pb, m.b)
        elif pb.type in concave and pa.type is PortType.shaft:
            (bm, bp, br), (sm, sp, sr) = (mb, pb, m.b), (ma, pa, m.a)
        else:
            return None
        if bp.d is None or sp.d is None:
            return None
        bc = self.contract(bm)
        d_bore = bp.d
        if bc is not None and bc.process is Process.fdm and bp.fit in self.profile.get("gap_per_side", {}):
            d_bore = bp.d + 2 * float(self.profile["gap_per_side"][bp.fit])
        r_s, r_b = sp.d / 2, d_bore / 2
        if r_s <= r_b:
            return 0.0
        ob, zb, _ = P.world_frame(self.placements[bm], bp)
        cb = occ.find_cylinder([c for l in self.carrier_leaves(br) for c in occ.cylinders(l.world)], ob, zb,
                               concave=True)
        cs = occ.find_cylinder([c for l in self.carrier_leaves(sr) for c in occ.cylinders(l.world)], ob, zb,
                               concave=False)
        L = None
        if cb is not None and cs is not None:
            u = np.asarray(cb.direction)
            b0 = np.asarray(cb.point)

            def extent(c: occ.Cyl) -> tuple[float, float]:
                base = float((np.asarray(c.point) - b0).dot(u))
                sgn = 1.0 if np.dot(c.direction, u) > 0 else -1.0
                v0, v1 = base + sgn * c.v_range[0], base + sgn * c.v_range[1]
                return min(v0, v1), max(v0, v1)
            e1, e2 = extent(cb), extent(cs)
            L = max(0.0, min(e1[1], e2[1]) - max(e1[0], e2[0]))
        elif bp.depth is not None:
            L = float(bp.depth)
        if L is None:
            return None
        return math.pi * (r_s ** 2 - r_b ** 2) * L

    # ------------------------------------------------------------------ A2 face mates
    def face_mates(self) -> None:
        for m in self.node.assembly.mates:
            if m.type not in P.FACE_MATES:
                continue
            ma, _ = P.split_ref(m.a)
            mb, _ = P.split_ref(m.b)
            pa, pb = self.port(m.a), self.port(m.b)
            if ma not in self.placements or mb not in self.placements or pa is None or pb is None:
                continue
            tg = [ma, mb]
            mis = P.loop_mismatch(m, self.placements[ma], pa, self.placements[mb], pb, self.origin_tol,
                                  self.zdot_max)
            if mis is not None:
                self.add("ASM-CONTACT-01", Severity.ERROR,
                         f"mate {m.id}: port frames do not coincide {mis}", tg, measured=mis,
                         limit={"origin_mm": self.origin_tol, "z_dot": self.zdot_max})
                continue
            la, lb = self.carrier_leaves(m.a), self.carrier_leaves(m.b)
            if not la or not lb:
                continue
            best = None
            for x in la:
                for y in lb:
                    r = self.pairs.get(frozenset((x.name, y.name)))
                    dd = r.dist.value if (r and r.dist) else (0.0 if (r and r.overlap and r.overlap.overlaps)
                                                               else None)
                    if dd is None:
                        dist = occ.min_distance(x.world, y.world)
                        if dist is None:
                            self.fail(f"ASM-CONTACT-01 distance {x.name}|{y.name}")
                            continue
                        dd = dist.value
                    best = dd if best is None else min(best, dd)
            if best is not None and best >= self.contact_tol + max(0.0, m.offset):
                o, _z, _x = P.world_frame(self.placements[ma], pa)
                self.add("ASM-CONTACT-01", Severity.ERROR,
                         f"mate {m.id} ({m.type.value}) is not realised: the parts are {best:.4f} mm apart at the "
                         f"declared contact", tg, measured={"distance_mm": round(best, 5)},
                         limit={"contact_mm": self.contact_tol}, at=tuple(map(float, o)),
                         fix_hint="the face port needs a planar face exactly through its origin")

    # ------------------------------------------------------------------ A4 / A4b
    def axes(self) -> None:
        cyl_cache: dict[str, list[occ.Cyl]] = {}

        def cyls(ref: str) -> list[occ.Cyl]:
            key = ",".join(sorted(l.name for l in self.carrier_leaves(ref)))
            if key not in cyl_cache:
                cyl_cache[key] = [c for l in self.carrier_leaves(ref) for c in occ.cylinders(l.world)]
            return cyl_cache[key]

        def axis_at(ref: str) -> tuple[np.ndarray, np.ndarray, str]:
            member, _ = P.split_ref(ref)
            port = self.port(ref)
            o, z, _ = P.world_frame(self.placements[member], port)
            c = occ.find_cylinder(cyls(ref), o, z, max_offset=0.5, max_angle=5.0)
            if c is None:
                return o, z, "port-frame"
            q = np.asarray(c.point)
            u = np.asarray(c.direction)
            foot = q + u * (o - q).dot(u)
            return foot, u, "occt-cylinder"

        lim_off = float(self.R.param("ASM-COAX-01", "offset_max", 0.05))
        lim_ang = float(self.R.param("ASM-COAX-01", "angle_max_deg", 0.5))

        def compare(label: str, tg: list[str], a: tuple, b: tuple) -> float | None:
            (pa, ua, ma), (pb, ub, mb) = a, b
            ang = occ.angle_deg(ua, ub)
            off = occ.line_offset(pb, pa, ua)
            if off > lim_off or ang > lim_ang:
                self.add("ASM-COAX-01", Severity.ERROR,
                         f"{label}: axes offset {off:.4f} mm, angle {ang:.4f} deg", tg,
                         measured={"axis_offset_mm": round(off, 5), "angle_deg": round(ang, 5)},
                         limit={"axis_offset_mm": lim_off, "angle_deg": lim_ang}, at=tuple(map(float, pa)),
                         method=f"{ma}/{mb}",
                         fix_hint="move_port so both holes share one axis")
            return off

        for m in self.node.assembly.mates:
            if m.type not in COAX_MATES:
                continue
            ma, _ = P.split_ref(m.a)
            mb, _ = P.split_ref(m.b)
            pa, pb = self.port(m.a), self.port(m.b)
            if ma not in self.placements or mb not in self.placements or pa is None or pb is None:
                continue
            if m.type is MateType.fit and dof.mate_kind(m.type, pa.type, pb.type) != dof.CYLINDRICAL:
                continue
            compare(f"mate {m.id} ({m.type.value})", [ma, mb], axis_at(m.a), axis_at(m.b))
        for fid, plan in self.plans.items():
            if not plan.ok:
                continue
            f = next(x for x in self.node.assembly.fasteners if x.id == fid)
            a = axis_at(f.head_on)
            b = axis_at(f.thread_in)
            off = compare(f"fastener {fid} stack", [fid, plan.head_member, plan.thread_member], a, b)
            for mem, pn in plan.through_ports:
                compare(f"fastener {fid} stack through {mem}.{pn}", [fid, plan.head_member, mem], a,
                        axis_at(f"{mem}.{pn}"))
            # A4b ASM-HOLEPAT-01 (U -> WARN only): floating (nut) H - F, fixed (tapped/insert) (H - F)/2
            try:
                H = self.sizes.clearance(plan.thread, plan.head_port.series or "medium")
            except KeyError:
                continue
            F = plan.d
            div = float(self.R.param("ASM-HOLEPAT-01", "fixed_divisor", 2))
            allow = (H - F) if plan.zone_kind == "nut" else (H - F) / div
            if off is not None and off > allow:
                self.add("ASM-HOLEPAT-01", Severity.WARN,
                         f"fastener {fid}: hole position error {off:.3f} > {allow:.3f} "
                         f"({'floating H-F' if plan.zone_kind == 'nut' else 'fixed (H-F)/2'})",
                         [fid, plan.head_member, plan.thread_member],
                         measured={"position_error_mm": round(off, 4)}, limit={"allow_mm": round(allow, 4)})

    # ------------------------------------------------------------------ A5 head seating
    def fastener_seating(self) -> None:
        for fid, plan in self.plans.items():
            if not plan.ok or fid not in self.leaves:
                continue
            head = occ.moved(FA._cyl(plan.dk / 2, 0.0, plan.k), plan.frame())
            f = next(x for x in self.node.assembly.fasteners if x.id == fid)
            hl = self.carrier_leaves(f.head_on)
            if not hl:
                continue
            ds = [occ.min_distance(head, l.world) for l in hl]
            if any(d is None for d in ds):
                self.fail(f"ASM-FAST-01 head seat distance {fid}")
                continue
            dmin = min(d.value for d in ds)
            rule = "FAST-CBORE-01" if plan.head_kind == "cbore" else "ASM-FAST-01"
            if dmin >= self.contact_tol:
                self.add(rule, Severity.ERROR,
                         f"fastener {fid}: head not seated on {plan.head_member} (gap {dmin:.3f} mm)",
                         [fid, plan.head_member], measured={"seat_gap_mm": round(dmin, 4)},
                         limit={"contact_mm": self.contact_tol}, at=plan.seat,
                         fix_hint="counterbore depth k + 0.4 (AF-4) / face port on the real surface")

    # ------------------------------------------------------------------ A6
    def dof(self) -> None:
        cons: list[dof.Constraint] = []
        for m in self.node.assembly.mates:
            ma, _ = P.split_ref(m.a)
            mb, _ = P.split_ref(m.b)
            pa, pb = self.port(m.a), self.port(m.b)
            if ma not in self.placements or mb not in self.placements or pa is None or pb is None:
                continue
            o, z, _ = P.world_frame(self.placements[ma], pa)
            kind = dof.mate_kind(m.type, pa.type, pb.type)
            cons.append(dof.Constraint(ma, mb, kind, o, z, f"mate {m.id}",
                                       declared_motion=m.type in (MateType.revolute, MateType.slider)))
        for fid, plan in self.plans.items():
            if plan.ok:
                # a clamped screw makes the head part, every intermediate part and the thread part one rigid block
                for other in [plan.thread_member] + plan.through:
                    cons.append(dof.Constraint(plan.head_member, other, dof.RIGID, np.zeros(3),
                                               np.array([0, 0, 1.0]), f"fastener {fid}"))
        members = [n for n in self.members if n in self.placements]
        res = dof.analyse(cons, members, self.node.assembly.ground)
        self.meta["dof"] = [r.__dict__ for r in res]
        for r in res:
            if r.contradictory:
                self.add("ASM-DOF-01", Severity.ERROR,
                         f"{r.cluster}: declared motion contradicted by other mates ({r.contradictory})",
                         r.cluster, measured={"free_dof": r.free, "declared": r.declared})
            if r.free > r.declared:
                self.add("ASM-DOF-01", Severity.ERROR,
                         f"{r.cluster} is under-constrained: {r.free} free DOF, {r.declared} declared motion(s)",
                         r.cluster, measured={"free_dof": r.free, "declared": r.declared,
                                              "free_twists": r.undeclared_twists},
                         limit={"free_dof": r.declared},
                         fix_hint="add a fastener / second pin / a mate, or declare the motion")

    # ------------------------------------------------------------------ A7
    def _groups(self) -> dict[str, list[Leaf]]:
        g: dict[str, list[Leaf]] = {}
        for l in self.leaves.values():
            g.setdefault(l.group, []).append(l)
        return g

    def _blocked(self, moving: list[Leaf], others: list[Leaf], vec: np.ndarray, base_overlap: set,
                 ignore: set[str] = frozenset()) -> list[str]:
        hits = []
        for l in moving:
            T = occ.matmul([[1, 0, 0, vec[0]], [0, 1, 0, vec[1]], [0, 0, 1, vec[2]], [0, 0, 0, 1]], l.T)
            w = occ.moved(l.local, T)
            bb = occ.bbox(w, optimal=False)
            for o in others:
                if frozenset((l.name, o.name)) in base_overlap or o.name in ignore:
                    continue
                if occ.bbox_gap(bb, o.bb) > occ.FUZZY:
                    continue
                r = self.inter(w, o.world)
                if r.volume is None:
                    self.fail(f"ASM-SEQ-01 {l.name}|{o.name}: {r.error}")
                    continue
                if r.overlaps:
                    hits.append(o.name)
        return hits

    def sequence(self) -> None:
        groups = self._groups()
        ground = self.node.assembly.ground
        order = list(self.node.assembly.order)
        missing = [g for g in groups if g not in order and g != ground]
        given = bool(order)
        base_overlap = {k for k, r in self.pairs.items() if r.overlap and r.overlap.overlaps}
        steps = int(self.R.param("ASM-SEQ-01", "sweep_steps", 20))
        present = {g for g in groups}
        dirs_used: set[tuple] = set()

        def removal_dirs(g: str) -> list[np.ndarray]:
            ds = []
            if g in self.node.assembly.insertion_axes:
                ds.append(-np.asarray(self.node.assembly.insertion_axes[g], float))
            elif g in self.plans and self.plans[g].ok:
                ds.append(-np.asarray(self.plans[g].axis, float))
            elif g in self.nut_groups:
                ds.append(np.asarray(self.plans[self.nut_groups[g]].axis, float))   # off the screw tip
            ds += [np.asarray(d, float) for d in DIRS]
            return ds

        def try_remove(g: str) -> tuple[np.ndarray | None, list[str]]:
            mv = groups[g]
            others = [l for h in present if h != g for l in groups[h]]
            lo = np.min([l.bb[0] for l in mv], axis=0)
            hi = np.max([l.bb[1] for l in mv], axis=0)
            diag = float(np.linalg.norm(hi - lo))
            blockers: list[str] = []
            plan = self.plans.get(g)
            nut_plan = self.plans.get(self.nut_groups.get(g, ""))
            for dvec in removal_dirs(g):
                dvec = dvec / np.linalg.norm(dvec)
                ignore: set[str] = set()
                if plan is not None and plan.ok and float(np.dot(dvec, -np.asarray(plan.axis))) > 0.9999:
                    # a screw backs out along its own axis through its thread: the threaded member (and its insert
                    # / nut) does not block an unscrewing motion
                    ignore = {l.name for l in self.leaves_of(plan.thread_member)} | {f"{g}_insert", f"{g}_nut"}
                if nut_plan is not None and abs(float(np.dot(dvec, np.asarray(nut_plan.axis)))) > 0.9999:
                    ignore = {nut_plan.fid}           # a nut unscrews along the screw
                hit = []
                for k in range(1, steps + 1):
                    hit = self._blocked(mv, others, dvec * diag * k / steps, base_overlap, ignore)
                    if hit:
                        break
                if not hit:
                    return dvec, []
                blockers += hit
            return None, sorted(set(blockers))

        if given:
            seq = [g for g in order if g in groups and g != ground] + missing
            if missing:
                self.meta["order_missing"] = missing
            for g in reversed(seq):
                dvec, blockers = try_remove(g)
                if dvec is None:
                    self.add("ASM-SEQ-01", Severity.ERROR,
                             f"{g} cannot be removed in reverse assembly order (blocked by {blockers})",
                             [g] + blockers[:4], measured={"blocked_by": blockers},
                             fix_hint="change the order / insertion axis, or split the blocking part")
                else:
                    dirs_used.add(tuple(np.round(dvec, 6)))
                present.discard(g)
        else:
            remaining = [g for g in groups if g != ground]
            seq_out: list[str] = []
            while remaining:
                moved_one = False
                for g in list(remaining):
                    dvec, _b = try_remove(g)
                    if dvec is not None:
                        dirs_used.add(tuple(np.round(dvec, 6)))
                        present.discard(g)
                        remaining.remove(g)
                        seq_out.append(g)
                        moved_one = True
                        break
                if not moved_one:
                    for g in remaining:
                        _d, blockers = try_remove(g)
                        self.add("ASM-SEQ-01", Severity.ERROR,
                                 f"{g} cannot be taken out along any axis (blocked by {blockers})",
                                 [g] + blockers[:4], measured={"blocked_by": blockers})
                    break
            self.meta["af5_order"] = [ground] + list(reversed(seq_out))
        if len(dirs_used) > int(self.R.param("ASM-SEQ-01", "max_insertion_dirs", 2)):
            self.add("ASM-SEQ-01", Severity.WARN,
                     f"{len(dirs_used)} distinct insertion directions (prefer one top-down axis)",
                     [self.s.node_name], measured={"directions": [list(d) for d in sorted(dirs_used)]},
                     limit={"max": 2})

    # ------------------------------------------------------------------ A8
    def access(self) -> None:
        extra = float(self.R.param("ASM-ACCESS-01", "tool_d_add", 2.0))
        length = float(self.R.param("ASM-ACCESS-01", "tool_length", 60.0))
        for fid, plan in self.plans.items():
            if not plan.ok or fid not in self.leaves:
                continue
            oh, zh, _ = P.world_frame(plan.T_head, plan.head_port)
            surface = float((oh - np.asarray(plan.seat)).dot(-np.asarray(plan.axis)))
            start = max(plan.k, surface) + 1e-3
            tool = occ.moved(FA.tool_solid_local(plan, extra, length, start), plan.frame())
            tbb = occ.bbox(tool, optimal=False)
            hits = []
            for l in self.leaves.values():
                if l.name == fid or occ.bbox_gap(tbb, l.bb) > occ.FUZZY:
                    continue
                r = self.inter(tool, l.world)
                if r.volume is None:
                    self.fail(f"ASM-ACCESS-01 {fid}|{l.name}")
                elif r.overlaps:
                    hits.append(l.name)
            if hits:
                self.add("ASM-ACCESS-01", Severity.WARN,
                         f"fastener {fid}: tool cylinder d {plan.dk + extra:g} x {length:g} hits {hits}",
                         [fid] + hits, at=plan.seat)

    # ------------------------------------------------------------------ A9
    def motion(self) -> None:
        polled: dict[str, int] = {}
        for m in self.node.assembly.mates:
            if m.type not in (MateType.revolute, MateType.slider) or m.id not in self.moving:
                continue
            lo, hi = m.range
            step = float(self.R.param("ASM-MOTION-01",
                                      "revolute_step_deg" if m.type is MateType.revolute else "slider_step_mm",
                                      5.0 if m.type is MateType.revolute else 1.0))
            poses = sorted(set([lo, hi] + [lo + i * step for i in range(int(math.floor((hi - lo) / step)) + 1)]))
            mv_members = self.moving[m.id]
            moving_leaves = [l for l in self.leaves.values() if self._owner(l) in mv_members]
            static_leaves = [l for l in self.leaves.values() if self._owner(l) not in mv_members]
            run = float(self.R.param("ASM-CLR-01", "c_moving", self.profile["gap_per_side"]["running"]))
            nominal = P.default_pose(m)
            bad: dict[tuple, dict] = {}
            for pose in poses:
                if abs(pose - nominal) < 1e-9:
                    continue          # the nominal pose is the A1-A3 state already checked
                pl, _f, _t = P.place_with_tree(self.node, self.s.contracts, self.s.ref_ports, poses={m.id: pose})
                for l in moving_leaves:
                    owner = self._owner(l)
                    if owner not in pl:
                        continue
                    delta = occ.matmul(pl[owner], occ.inverse(self.placements[owner]))
                    T = occ.matmul(delta, l.T)
                    w = occ.moved(l.local, T)
                    bb = occ.bbox(w, optimal=False)
                    for o in static_leaves:
                        if occ.bbox_gap(bb, o.bb) > run:
                            continue
                        r = self.inter(w, o.world) if occ.bbox_gap(bb, o.bb) <= occ.FUZZY else None
                        key = (l.name, o.name)
                        if r is not None and r.volume is None:
                            self.fail(f"ASM-MOTION-01 {l.name}|{o.name}@{pose}")
                            continue
                        if r is not None and r.overlaps:
                            e = bad.setdefault(key, {"kind": "clash", "poses": [], "max_mm3": 0.0})
                            e["kind"] = "clash"
                            e["poses"].append(pose)
                            e["max_mm3"] = max(e["max_mm3"], r.volume)
                            continue
                        if self.is_declared(l, o):
                            continue
                        dd = occ.min_distance(w, o.world)
                        if dd is None:
                            self.fail(f"ASM-MOTION-01 distance {l.name}|{o.name}@{pose}")
                            continue
                        if dd.value < run - 1e-9:
                            e = bad.setdefault(key, {"kind": "clearance", "poses": [], "min_mm": dd.value})
                            if e["kind"] == "clearance":
                                e["poses"].append(pose)
                                e["min_mm"] = min(e.get("min_mm", dd.value), dd.value)
            polled[m.id] = len(poses)
            for (la, lb), e in bad.items():
                if e["kind"] == "clash":
                    self.add("ASM-MOTION-01", Severity.ERROR,
                             f"mate {m.id}: {la} clashes with {lb} at {e['poses'][:6]} "
                             f"({'deg' if m.type is MateType.revolute else 'mm'}), up to {e['max_mm3']:.3f} mm3",
                             [la, lb], measured={"poses": e["poses"], "overlap_mm3": round(e["max_mm3"], 4)},
                             limit={"overlap_mm3": self.eps})
                else:
                    self.add("ASM-MOTION-01", Severity.ERROR,
                             f"mate {m.id}: {la} - {lb} running clearance {e['min_mm']:.3f} < {run} at "
                             f"{e['poses'][:6]}", [la, lb],
                             measured={"poses": e["poses"], "distance_mm": round(e["min_mm"], 4),
                                       "shortfall_mm": round(run - e["min_mm"], 4)},
                             limit={"running_mm": run})
        self.meta["motion_poses"] = polled

    # ------------------------------------------------------------------ A10
    def keepout_solid(self, port: Port, default_depth: float) -> cq.Shape:
        w, h = port.size
        c = port.clearance
        depth = float(port.depth) if port.depth is not None else default_depth
        pl = cq.Plane(origin=cq.Vector(*port.origin), xDir=cq.Vector(*port.x), normal=cq.Vector(*port.z))
        return cq.Workplane(pl).rect(w + 2 * c, h + 2 * c).extrude(depth).val()

    def keepouts(self) -> None:
        dd = float(self.R.param("ASM-KEEPOUT-01", "default_depth", KEEPOUT_DEFAULT_DEPTH))
        vols: list[tuple[str, str, cq.Shape]] = []
        for name, m in self.members.items():
            if name not in self.placements:
                continue
            for pname, p in m.ports.items():
                if p.type is PortType.keepout and p.size is not None:
                    vols.append((name, f"{name}.{pname}", occ.moved(self.keepout_solid(p, dd), self.placements[name])))
            for kname, k in m.keepouts.items():
                vols.append((name, f"{name}.{kname}", occ.moved(k, self.placements[name])))
            # a frozen child's INTERNAL keepouts (connector zones of a PCB inside it) stay empty at the parent too
            for lname, li in m.leaf_info.items():
                for kname, p in li.keepouts.items():
                    if p.size is not None:
                        vols.append((name, f"{lname}.{kname}",
                                     occ.moved(self.keepout_solid(p, dd), self.placements[name])))
        self.meta["keepouts"] = [label for _o, label, _v in vols]
        for owner, label, vol in vols:
            vbb = occ.bbox(vol, optimal=False)
            for l in self.leaves.values():
                if l.member == owner or (l.kind == "insert" and l.group == owner):
                    continue
                if occ.bbox_gap(vbb, l.bb) > occ.FUZZY:
                    continue
                r = self.inter(vol, l.world)
                if r.volume is None:
                    self.fail(f"ASM-KEEPOUT-01 {label}|{l.name}")
                elif r.overlaps:
                    self.add("ASM-KEEPOUT-01", Severity.ERROR,
                             f"keepout {label} is entered by {l.name} ({r.volume:.3f} mm3)", [l.name, label],
                             measured={"overlap_mm3": round(r.volume, 4)}, limit={"overlap_mm3": self.eps},
                             at=r.centroid, at_bbox=r.bbox, method=r.method,
                             fix_hint="cut the opening at the keepout (keepout port) or move the part")

    # ------------------------------------------------------------------ A11
    def envelopes(self) -> None:
        tol = float(self.R.param("ASM-ENV-01", "tol", 0.05))

        def check(label: str, env, leaves: list[Leaf]) -> None:
            for l in leaves:
                lo, hi = occ.bbox(l.world, optimal=True)
                over = max(max(env.min[i] - lo[i], hi[i] - env.max[i]) for i in range(3))
                if over > tol:
                    self.add("ASM-ENV-01", Severity.ERROR,
                             f"{l.name} leaves the {label} by {over:.3f} mm", [l.name],
                             measured={"excess_mm": round(over, 4), "bbox": [list(lo), list(hi)]},
                             limit={"envelope": [list(env.min), list(env.max)], "tol": tol})

        # node.budget is in the PARENT node frame (forge_interfaces.geometry.Envelope): a node with a parent is
        # checked there, where its placement is known; only a root's budget is read in its own frame
        if self.node.budget is not None:
            if self.s.parent is None:
                check(f"node budget of {self.s.node_name}", self.node.budget.envelope, list(self.leaves.values()))
            else:
                self.meta["budget_checked_by"] = self.s.parent
        tn = self.s.tree.nodes.get(self.s.node_name) if self.s.tree else None
        plan_budgets = dict(tn.budgets) if tn is not None else {}
        for member, env in plan_budgets.items():
            check(f"plan budget of {member}", env,
                  [l for l in self.leaves.values() if l.member == member or l.group == member])
        for name, m in self.members.items():
            env = m.meta.get("budget") if m.kind == "child" else None
            if env is None or name not in self.placements:
                continue
            same = name in plan_budgets and (list(plan_budgets[name].min) == list(env.min)
                                             and list(plan_budgets[name].max) == list(env.max))
            if not same:
                check(f"node budget of {name}", env, self.leaves_of(name))

    # ------------------------------------------------------------------ A12
    def stacks(self) -> None:
        acc = float(self.R.param("ASM-STACK-01", "fdm_feature_tol", self.profile.get("accuracy", 0.2)))
        mcls = str(self.R.param("ASM-STACK-01", "machined_class", "m"))
        for g in self.node.assembly.functional_gaps:
            tols, parts = [], []
            for ref in g.between:
                member = ref.split(".")[0]
                parts.append(member)
                m = self.members.get(member)
                proc = m.process if m else None
                if proc == Process.fdm.value:
                    tols.append(acc)
                elif proc == Process.cnc.value and self.leaves_of(member):
                    tols.append(self._iso2768(self.leaves_of(member)[0], mcls))
                else:
                    tols.append(0.0)
            worst = g.nominal - sum(tols)
            rss = g.nominal - math.sqrt(sum(t * t for t in tols))
            if worst < 0:
                self.add("ASM-STACK-01", Severity.ERROR,
                         f"gap {g.id}: nominal {g.nominal} - sum(tol) {sum(tols):.3f} = {worst:.3f} < 0 "
                         "(worst case)", parts, measured={"worst_mm": round(worst, 4), "tols": tols},
                         limit={"worst_min_mm": 0.0},
                         fix_hint="larger nominal gap, fewer printed features in the chain, or a calibrated profile")
            self.add("ASM-STACK-01", Severity.INFO, f"gap {g.id}: RSS margin {rss:.3f} mm", parts, conf=Conf.U,
                     measured={"rss_mm": round(rss, 4)})

    # ------------------------------------------------------------------ A13
    def dfa(self) -> None:
        parts = [(n, m.contract) for n, m in self.members.items() if m.kind == "part" and m.contract]
        answered = [(n, c.dfma) for n, c in parts if c.dfma is not None]
        if not parts:
            return
        if len(answered) < len(parts):
            self.add("ASM-DFA-01", Severity.WARN, "parts without DFMA answers: "
                     f"{[n for n, c in parts if c.dfma is None]}", [n for n, c in parts if c.dfma is None])
        ground = self.node.assembly.ground
        # Boothroyd-Dewhurst: the first (ground) part is always a theoretical part; a later part is a merge
        # candidate when all three answers are "no"
        merge = [n for n, d in answered if n != ground
                 and not (d.moves_relative or d.different_material or d.separate_for_service)]
        n_min = max(1, len(parts) - len(merge))
        N = len(parts)
        types = sorted({f.spec for f in self.node.assembly.fasteners})
        self.add("ASM-DFA-01", Severity.INFO,
                 f"Nmin/N = {n_min}/{N}; merge candidates {merge}; fastener types {types}", [self.s.node_name],
                 measured={"n_min": n_min, "n": N, "merge_candidates": merge, "fastener_types": len(types)})
        if N > float(self.R.param("ASM-DFA-01", "n_ratio_max", 1.5)) * n_min:
            self.add("ASM-DFA-01", Severity.WARN, f"N {N} > 1.5 x Nmin {n_min}: merge candidates {merge}",
                     merge or [self.s.node_name], measured={"n_min": n_min, "n": N})

    # ------------------------------------------------------------------ A14
    def _keepout_frames(self, leaf: Leaf, member_kinds: tuple[str, ...] = ("part", "ref")
                        ) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """(label, world origin, world z) of the keepout ports a leaf carries (own member ports, or a frozen child
        leaf's keepouts from interface.json)."""
        m = self.members.get(leaf.member)
        if m is None or leaf.member not in self.placements:
            return []
        out = []
        if leaf.kind == "child":
            li = m.leaf_info.get(leaf.name)
            for kn, p in (li.keepouts.items() if li else []):
                o, z, _ = P.world_frame(self.placements[leaf.member], p)
                out.append((f"{leaf.name}.{kn}", o, z))
        elif m.kind in member_kinds:
            for kn, p in m.ports.items():
                if p.type is PortType.keepout:
                    o, z, _ = P.world_frame(self.placements[leaf.member], p)
                    out.append((f"{leaf.member}.{kn}", o, z))
        return out

    def pcb(self) -> None:
        c_pcb = float(self.R.param("ASM-PCB-01", "wall_clearance", self.profile.get("clearance_pcb", 1.0)))
        pcbs = [l for l in self.leaves.values() if l.is_pcb]
        for pl in pcbs:
            lo, hi = np.asarray(pl.bb[0]), np.asarray(pl.bb[1])
            for l in self.leaves.values():
                if l is pl or not self.is_printed(l) or self.same_child(pl, l):
                    continue                     # pairs inside one frozen child were judged when it was frozen
                if occ.bbox_gap(pl.bb, l.bb) > c_pcb:
                    continue
                if not self.is_declared(pl, l):
                    r = self.pairs.get(frozenset((pl.name, l.name)))
                    d = r.dist.value if (r and r.dist) else None
                    if d is None:
                        dist = occ.min_distance(pl.world, l.world)
                        if dist is None:
                            self.fail(f"ASM-PCB-01 distance {pl.name}|{l.name}")
                            continue
                        d = dist.value
                    if d < c_pcb - 1e-9:
                        self.add("ASM-PCB-01", Severity.ERROR, f"PCB {pl.name} is {d:.3f} mm from {l.name} (< {c_pcb})",
                                 [pl.name, l.name], measured={"distance_mm": round(d, 4),
                                                              "shortfall_mm": round(c_pcb - d, 4)},
                                 limit={"min_mm": c_pcb})
                    continue
                # declared host (seated on bosses): lateral band around the board outline at the board's height
                ring = (cq.Workplane("XY").box(hi[0] - lo[0] + 2 * c_pcb, hi[1] - lo[1] + 2 * c_pcb, hi[2] - lo[2],
                                               centered=(True, True, False))
                        .cut(cq.Workplane("XY").box(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2] + 2,
                                                    centered=(True, True, False)).translate((0, 0, -1)))
                        .translate(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2] + 1e-3)).val())
                r = self.inter(ring, l.world)
                if r.volume is None:
                    self.fail(f"ASM-PCB-01 band {pl.name}|{l.name}")
                elif r.overlaps:
                    self.add("ASM-PCB-01", Severity.ERROR,
                             f"a wall of {l.name} is within {c_pcb} mm of the PCB {pl.name} outline",
                             [pl.name, l.name], measured={"band_overlap_mm3": round(r.volume, 4)},
                             limit={"min_mm": c_pcb}, at=r.centroid, at_bbox=r.bbox)
            # connector keepout centring against a printed part's own keepout port (not one inside the same child)
            openings = []
            for l in self.leaves.values():
                if l is pl or self.same_child(pl, l) or l.member == pl.member:
                    continue
                if l.kind == "child" and l.sub_kind != "part":
                    continue
                openings += self._keepout_frames(l, ("part",))
            for label, o, z in self._keepout_frames(pl):
                best = None
                for qlab, qo, qz in openings:
                    if abs(float(np.dot(qz, z))) < 0.999:
                        continue
                    w = qo - o
                    lateral = float(np.linalg.norm(w - z * w.dot(z)))
                    along = abs(float(w.dot(z)))
                    if along > KEEPOUT_DEFAULT_DEPTH + 5:
                        continue
                    if best is None or lateral < best[0]:
                        best = (lateral, qlab)
                lim = float(self.R.param("ASM-PCB-01", "keepout_center_tol", 0.3))
                if best is not None and best[0] > lim:
                    owner = best[1].rsplit(".", 1)[0]
                    self.add("ASM-PCB-01", Severity.ERROR,
                             f"opening {best[1]} is {best[0]:.3f} mm off connector keepout {label}",
                             [pl.member if pl.kind != "child" else pl.name, owner],
                             measured={"offset_mm": round(best[0], 4)}, limit={"max_mm": lim}, at=tuple(map(float, o)))

    # ------------------------------------------------------------------ FIT-* (CAD_RULES §6, level asm)
    def _fit_class(self, m: Mate, hole: Port | None, shaft: Port | None) -> str | None:
        return m.fit or (hole.fit if hole is not None else None) or (shaft.fit if shaft is not None else None)

    def _fit_cyl(self, ref: str, concave: bool) -> occ.Cyl | None:
        """The cylinder at a fit port: coaxial with the port (<= 1 mm, <= 1 deg), the one whose axial extent is
        nearest the port origin."""
        member, _ = P.split_ref(ref)
        port = self.port(ref)
        o, z, _ = P.world_frame(self.placements[member], port)
        best, key = None, None
        for l in self.carrier_leaves(ref):
            for c in occ.cylinders(l.world):
                if c.concave != concave or occ.angle_deg(c.direction, z) > FIT_SEARCH_ANGLE:
                    continue
                off = occ.line_offset(o, c.point, c.direction)
                if off > FIT_SEARCH_OFFSET:
                    continue
                t = float((o - np.asarray(c.point)).dot(np.asarray(c.direction)))
                ax = 0.0 if c.v_range[0] - 1e-6 <= t <= c.v_range[1] + 1e-6 else min(abs(t - c.v_range[0]),
                                                                                      abs(t - c.v_range[1]))
                k = (round(ax, 4), round(off, 4))
                if key is None or k < key:
                    best, key = c, k
        return best

    def _procs(self, ref: str) -> set[str]:
        return {l.process for l in self.carrier_leaves(ref) if l.process}

    def _lip_gap(self, lip_ref: str, groove_ref: str) -> float | None:
        """Face gap of a lip/groove fit: min distance between the lip (the lip member's material beyond the lip port
        plane along +z) and the groove member. D: assumes the groove floor gap is not the smaller one."""
        member, _ = P.split_ref(lip_ref)
        p = self.port(lip_ref)
        o, z, x = P.world_frame(self.placements[member], p)
        lip_leaves = self.carrier_leaves(lip_ref)
        lo = np.min([l.bb[0] for l in lip_leaves], axis=0)
        hi = np.max([l.bb[1] for l in lip_leaves], axis=0)
        big = float(np.linalg.norm(hi - lo)) * 2 + 10
        pl = cq.Plane(origin=cq.Vector(*map(float, o + z * 1e-4)), xDir=cq.Vector(*map(float, x)),
                      normal=cq.Vector(*map(float, z)))
        half = cq.Workplane(pl).rect(big, big).extrude(big).val()
        lip = self._shape_of(lip_leaves).intersect(half)
        if occ.volume(lip) <= 1e-9:
            return None
        ds = [occ.min_distance(lip, g.world) for g in self.carrier_leaves(groove_ref)]
        if not ds or any(d is None for d in ds):
            return None
        return min(d.value for d in ds)

    def fits(self) -> None:
        gaps = self.R.param("FIT-FDM-01", "gap_per_side", None)
        if not isinstance(gaps, dict):
            gaps = self.profile.get("gap_per_side", {})
        tol = float(self.R.param("FIT-FDM-01", "tol", 0.02))
        c_off = float(self.R.param("FIT-ISO286-01", "coax_offset_max", 0.02))
        c_ang = float(self.R.param("FIT-ISO286-01", "coax_angle_max_deg", 0.1))
        eps = 1e-6
        report: dict[str, dict] = {}
        for m in self.node.assembly.mates:
            if m.type not in FIT_MATES:
                continue
            ma, _ = P.split_ref(m.a)
            mb, _ = P.split_ref(m.b)
            pa, pb = self.port(m.a), self.port(m.b)
            if ma not in self.placements or mb not in self.placements or pa is None or pb is None:
                continue
            procs = self._procs(m.a) | self._procs(m.b)
            printed, machined = Process.fdm.value in procs, Process.cnc.value in procs
            tg = [ma, mb, m.id]
            if m.type is MateType.press_fit and machined:
                # FIT-PRESS-01 (WARN): Lame hoop stress needs E / nu / S_y of both members and the hub outer radius
                self.add("FIT-PRESS-01", Severity.WARN,
                         f"press fit {m.id}: hub hoop stress NOT evaluated - CAD_RULES has no materials table "
                         "(E, nu, S_y UNVERIFIED); verify the press fit by hand", tg, conf=Conf.U,
                         measured={"evaluated": False})
                self.meta.setdefault("not_evaluated", []).append(f"FIT-PRESS-01 {m.id}: no materials table")
            if {pa.type, pb.type} == {PortType.lip, PortType.groove}:
                lip_ref, gr_ref = (m.a, m.b) if pa.type is PortType.lip else (m.b, m.a)
                hole_ref = shaft_ref = None
                cls = m.fit or pa.fit or pb.fit
            elif pa.type in HOLE_PORTS and pb.type in SHAFT_PORTS:
                hole_ref, shaft_ref = m.a, m.b
                cls = self._fit_class(m, pa, pb)
            elif pb.type in HOLE_PORTS and pa.type in SHAFT_PORTS:
                hole_ref, shaft_ref = m.b, m.a
                cls = self._fit_class(m, pb, pa)
            else:
                continue
            if not cls:
                continue
            if cls in FDM_FITS:
                if not printed:
                    continue
                req = gaps.get(cls)
                if req is None:
                    self.fail(f"FIT-FDM-01 {m.id}: fit class {cls} has no gap_per_side value in the profile")
                    continue
                if hole_ref is None:
                    gap = self._lip_gap(lip_ref, gr_ref)
                    how = "lip/groove BRepExtrema"
                    if gap is None:
                        self.fail(f"FIT-FDM-01 {m.id}: no lip material beyond {lip_ref} or no distance to the groove")
                        continue
                else:
                    ch, cs = self._fit_cyl(hole_ref, True), self._fit_cyl(shaft_ref, False)
                    if ch is None or cs is None:
                        self.fail(f"FIT-FDM-01 {m.id}: no {'bore' if ch is None else 'shaft'} cylinder at "
                                  f"{hole_ref if ch is None else shaft_ref}")
                        continue
                    gap, how = ch.radius - cs.radius, "cylinder radii (BRepAdaptor)"
                report[m.id] = {"fit": cls, "gap_mm": round(gap, 5), "required_mm": float(req)}
                if abs(gap - float(req)) > tol + eps:
                    o, _z, _x = P.world_frame(self.placements[ma], pa)
                    self.add("FIT-FDM-01", Severity.ERROR,
                             f"fit {m.id} ({cls}): modelled per-side gap {gap:.3f} mm, the profile needs "
                             f"{float(req):.3f} +- {tol:g}", tg, conf=Conf.U if cls == "press" else None,
                             measured={"gap_mm": round(gap, 5), "fit": cls, "error_mm": round(gap - float(req), 5)},
                             limit={"gap_mm": float(req), "tol_mm": tol}, at=tuple(map(float, o)), method=how,
                             fix_hint="AF-7 corrects a gap off by <= 0.1 on the fit-owner part; stamped bores use "
                                      "d + 2 x gap (AF-1)")
            elif ISO286_FIT_RE.match(cls):
                if printed and not machined:
                    self.add("FIT-FDM-01", Severity.ERROR,
                             f"fit {m.id}: printed parts with the ISO 286 class {cls} - a printer cannot read a "
                             "tolerance callout; use a gap_per_side class (press/tight/slip/running/print_in_place)",
                             tg, measured={"fit": cls})
                    continue
                if not machined or hole_ref is None:
                    continue
                ch, cs = self._fit_cyl(hole_ref, True), self._fit_cyl(shaft_ref, False)
                if ch is None or cs is None:
                    self.fail(f"FIT-ISO286-01 {m.id}: no {'bore' if ch is None else 'shaft'} cylinder at "
                              f"{hole_ref if ch is None else shaft_ref}")
                    continue
                hp = self.port(hole_ref)
                nominal = float(hp.d) if hp.d is not None else round(ch.d, 3)
                try:
                    t = self.sizes.iso286_fit(cls, nominal)
                except (KeyError, AttributeError, NotImplementedError) as e:
                    self.fail(f"FIT-ISO286-01 {m.id}: ISO 286 {cls} at d {nominal:g} not in the tables ({e})")
                    continue
                hm_, _ = P.split_ref(hole_ref)
                oh, _z, _x = P.world_frame(self.placements[hm_], hp)
                foot = np.asarray(ch.point) + np.asarray(ch.direction) * float(
                    (oh - np.asarray(ch.point)).dot(np.asarray(ch.direction)))
                off = occ.line_offset(foot, cs.point, cs.direction)
                ang = occ.angle_deg(ch.direction, cs.direction)
                mismatch = abs(ch.d - cs.d)
                computed = t["category"]
                declared = {MateType.press_fit: "interference", MateType.revolute: "clearance",
                            MateType.slider: "clearance"}.get(m.type, t.get("declared_category") or computed)
                problems = []
                # CAD_RULES §13: machined fits sit at a shared nominal; a press_fit mate models the real interference
                # (A1 judges it against the analytic volume), so the shared nominal does not apply there
                if m.type is not MateType.press_fit and mismatch > eps:
                    problems.append(f"bore {ch.d:.4f} / shaft {cs.d:.4f} not at a shared nominal")
                if off > c_off + eps or ang > c_ang + eps:
                    problems.append(f"axes {off:.4f} mm / {ang:.4f} deg apart (max {c_off} / {c_ang})")
                if declared != computed:
                    problems.append(f"{m.type.value} needs {declared}, {cls} at d{nominal:g} is {computed} "
                                    f"(c {t['c_min'] * 1000:+.0f}..{t['c_max'] * 1000:+.0f} um)")
                report[m.id] = {"fit": cls, "computed": computed, "declared": declared,
                                "c_min_mm": t["c_min"], "c_max_mm": t["c_max"], "axis_offset_mm": round(off, 5)}
                if problems:
                    conf = Conf.U if str(t.get("conf", "S")) == "U" else None
                    self.add("FIT-ISO286-01", Severity.ERROR, f"fit {m.id} ({cls}): " + "; ".join(problems), tg,
                             conf=conf, at=tuple(map(float, oh)),
                             measured={"nominal_mismatch_mm": round(mismatch, 6), "axis_offset_mm": round(off, 5),
                                       "axis_angle_deg": round(ang, 5), "declared_category": declared,
                                       "computed_category": computed, "c_min": t["c_min"], "c_max": t["c_max"]},
                             limit={"coax_offset_max": c_off, "coax_angle_max_deg": c_ang},
                             fix_hint="model hole and shaft at the shared nominal; carry the ISO 286 class as "
                                      "metadata")
        self.meta["fits"] = report

    # ------------------------------------------------------------------ waivers + report
    def apply_waivers(self) -> None:
        """Mark the ERROR findings an applicable node.yaml waiver covers (never ASM-INT-01). node.yaml is re-read
        every round and model-driven stages can write it, so with a ledger (approved_waivers) only its exact
        (rule_id, target, node) entries apply; the rest are listed in meta['waivers_ignored'] (SECURITY 1b)."""
        applied, ignored = split_waivers(self.s.node_name, self.node.waivers, self.approved_waivers)
        if ignored:
            self.meta["waivers_ignored"] = ignored_waiver_notes(self.s.node_name, ignored)
        for w in applied:
            for i, f in enumerate(self.findings):
                if f.rule != w.rule_id or f.severity is not Severity.ERROR or f.rule == "ASM-INT-01":
                    continue
                if w.target in (f.target_key, *f.targets):
                    self.findings[i] = f.model_copy(update={"waived": True, "waiver_reason": w.reason})

    def run(self) -> AssemblyReport:
        for e in self.s.load_errors:
            self.fail(f"load: {e}")
        self.place()
        self.build_fasteners()
        self.pairwise()
        self.face_mates()
        self.axes()
        self.fastener_seating()
        self.dof()
        self.sequence()
        self.access()
        self.motion()
        self.keepouts()
        self.envelopes()
        self.stacks()
        self.dfa()
        self.pcb()
        self.fits()
        self.apply_waivers()
        prof = f"{self.profile.get('id', 'profile')} ({'calibrated' if self.profile.get('calibrated') else 'default'})"
        return AssemblyReport(subject=self.s.node_name, round=self.round, findings=self.findings,
                              check_fail=self.check_fail, rules_version=_rules_version(), profile=prof,
                              placements=self.placements, pairs_checked=self.pairs_checked,
                              mesh_checked_pairs=self.mesh_pairs, meta=self.meta)


def run_engine(scene: Scene, profile: dict, sizes: Sizes, rules: RuleMeta | None = None,
               round: int = 1, approved_waivers: list | None = None) -> tuple[AssemblyReport, Engine]:
    e = Engine(scene, profile, sizes, rules, round, approved_waivers=approved_waivers)
    return e.run(), e
