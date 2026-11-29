"""Hand-written known-good references E1-E7 (HARNESS_DESIGN §7.3, CAD_RULES §15 C1) and their mutations.

Each reference is built directly in CadQuery with sizes copied from CAD_RULES §12 (cited inline), placed by
hand-computed transforms that satisfy its own mates (ASM-CONTACT-01 / ASM-COAX-01 re-verify that). Nothing here
calls the LLM or another builder's module (place.py, features.py): the references must be independent of the
code they will later be used to judge.

  E1  standoff stack: base 60x40x5 + 4x M3x10 standoffs (brass, tapped 2.5) + top plate at z = 15
  E2  NEMA17 mount: printed L-bracket (pilot 22.6, 4x M3 clr) + motor (fixed ref) + CNC aluminium base, 2x M4
  E3  hinged box: box + lid on a revolute through 3 knuckles and a printed pin, sweep 0-110 deg
  E4  Pawbot enclosure 120x80x50 split at z = 25, fixed PCB 60x40x1.6, 4x M3 into CNCK inserts, lip, USB-C
  E5  shaft + 2x 608 bearings press-fitted in CNC pillow blocks, 2x M4 per block
  E6  hierarchical: E1 frozen as child `stack` + a cover at the root (checks cross the child boundary)
  E7  calibration-coupon geometry that must be clean on the default profile (fit pegs/holes, 40/45 deg
      overhangs, 5/10 mm bridges); the 50/55/60 deg and 15/20 mm coupon features are its negative mutations.
      (The design's E7 is a physical print; this is its CAD stand-in.)

UNVERIFIED catalog geometry (CAD_RULES §12.6): the NEMA17 body length 40 and M3 depth 4.5, the 608 as a plain
annulus, the PCB as a plain board, are stand-ins, not measured parts.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from forge_interfaces.cad import Contract, NodeSpec, Port

from cadforge.checks import AsmContext, PartContext
from cadforge.checks import geom as G
from cadforge.checks.refs import tables_ref as T


def default_profile() -> dict:
    """The real default process profile (cadforge.profiles, P0) - not the transcription."""
    from cadforge import profiles
    return profiles.load_profile()


# --------------------------------------------------------------------------------------------- framework
@dataclass
class Ref:
    name: str
    node: NodeSpec
    shapes: dict[str, Any]                 # member -> solid in its LOCAL frame
    contracts: dict[str, Contract]
    placements: dict[str, np.ndarray]      # member -> 4x4 node-frame transform
    ref_ports: dict[str, dict[str, Port]] = field(default_factory=dict)
    tags: dict[str, list[dict]] = field(default_factory=dict)
    frozen: dict[str, list[str]] = field(default_factory=dict)
    note: str = ""
    part_only: list[str] | None = None     # part checks only for these (e.g. leaves of a frozen child are skipped)
    expected_warn: dict[str, str] = field(default_factory=dict)   # rule id -> why this WARN is the right answer
    expected_check_fail: dict[str, str] = field(default_factory=dict)  # rule id -> why it CANNOT be evaluated

    def placed(self) -> dict[str, Any]:
        return {m: G.move(s, self.placements[m]) for m, s in self.shapes.items()}

    def part_ctx(self, part: str, profile: dict | None = None, lookup=None) -> PartContext:
        """lookup None = cadforge.tables.lookup_standard (the production tables)."""
        return PartContext(shape=G.as_cq(self.shapes[part]), contract=self.contracts[part], params={},
                           profile=profile or default_profile(), tags=list(self.tags.get(part, [])), lookup=lookup)

    def asm_ctx(self, profile: dict | None = None, lookup=None) -> AsmContext:
        return AsmContext(node=self.node, contracts=self.contracts, solids=self.placed(),
                          placements={k: v.tolist() for k, v in self.placements.items()},
                          profile=profile or default_profile(), lookup=lookup, ref_ports=self.ref_ports,
                          frozen=self.frozen, level_name=self.name)

    def copy(self) -> "Ref":
        r = copy.copy(self)
        r.shapes = dict(self.shapes)
        r.contracts = {k: v.model_copy(deep=True) for k, v in self.contracts.items()}
        r.placements = {k: v.copy() for k, v in self.placements.items()}
        r.node = self.node.model_copy(deep=True)
        r.ref_ports = {k: dict(v) for k, v in self.ref_ports.items()}
        r.tags = {k: list(v) for k, v in self.tags.items()}
        r.expected_warn = dict(self.expected_warn)
        r.expected_check_fail = dict(self.expected_check_fail)
        return r


@dataclass
class Mutation:
    id: str
    ref: str
    expect: dict[str, str]                 # rule id -> lowest severity that counts as caught (ERROR/WARN/INFO)
    build: Callable[[], Ref]
    what: str
    value: tuple | None = None             # (rule, measured key, expected value, tol) - exact negative controls


def _cq():
    import cadquery as cq
    return cq


def box(x0, x1, y0, y1, z0, z1):
    cq = _cq()
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, pnt=cq.Vector(x0, y0, z0))


def cyl(r, z0, z1, x=0.0, y=0.0, axis="z"):
    """Cylinder of radius r along `axis` from coordinate z0 to z1 at (x, y) in the other two coordinates."""
    cq = _cq()
    if axis == "z":
        return cq.Solid.makeCylinder(r, z1 - z0, pnt=cq.Vector(x, y, z0), dir=cq.Vector(0, 0, 1))
    if axis == "x":
        return cq.Solid.makeCylinder(r, z1 - z0, pnt=cq.Vector(z0, x, y), dir=cq.Vector(1, 0, 0))
    if axis == "y":
        return cq.Solid.makeCylinder(r, z1 - z0, pnt=cq.Vector(x, z0, y), dir=cq.Vector(0, 1, 0))
    raise ValueError(axis)


def fuse(*solids):
    s = solids[0]
    for t in solids[1:]:
        s = s.fuse(t)
    return s.clean()


def cut(s, *tools):
    for t in tools:
        s = s.cut(t)
    return s.clean()


def prism_yz(points, x0, x1):
    """Polygon in the YZ plane extruded along +X from x0 to x1."""
    cq = _cq()
    wp = cq.Workplane("YZ", origin=(x0, 0, 0)).polyline(points).close().extrude(x1 - x0)
    return wp.val()


def prism_xz(points, y0, y1):
    """Polygon in the XZ plane extruded along +Y from y0 to y1."""
    cq = _cq()
    wp = cq.Workplane("XZ", origin=(0, y1, 0)).polyline(points).close().extrude(y1 - y0)
    return wp.val()


def T_(x=0.0, y=0.0, z=0.0) -> np.ndarray:
    return G.translation((x, y, z))


def port(type_, origin, z, x=(1, 0, 0), **kw) -> dict:
    return dict(type=type_, origin=list(origin), z=list(z), x=list(x), **kw)


def contract(part, env_min, env_max, ports, *, process="fdm", material="PETG", up="+Z", features=None,
             dfma=(False, False, True), meta=None, min_fill=(0.9, 0.9, 0.9)) -> Contract:
    return Contract.model_validate(dict(
        part=part, process=process, material=material, print_orientation={"up": up},
        envelope={"min": list(env_min), "max": list(env_max)}, min_fill=list(min_fill),
        features_required=features or [], ports=ports,
        dfma=dict(moves_relative=dfma[0], different_material=dfma[1], separate_for_service=dfma[2]),
        meta=meta or {}))


def node(project, parts, mates, *, ground, fasteners=(), fixed_refs=None, order=(), insertion=None,
         gaps=(), overlaps=(), budget=None, children=(), nested=()) -> NodeSpec:
    d = dict(project=project, parts=list(parts), children=list(children), fixed_refs=fixed_refs or {},
             assembly=dict(ground=ground, mates=list(mates), fasteners=list(fasteners), order=list(order),
                           insertion_axes=insertion or {}, functional_gaps=list(gaps),
                           expected_overlaps=list(overlaps), nested=list(nested)))
    if budget is not None:
        d["budget"] = {"envelope": {"min": list(budget[0]), "max": list(budget[1])}}
    return NodeSpec.model_validate(d)


# --------------------------------------------------------------------------------------------- E1 standoff stack
E1_HOLES = [(-24.0, -14.0), (24.0, -14.0), (24.0, 14.0), (-24.0, 14.0)]
M3_CLR = T.FASTENERS["M3"]["clr"][1]          # 3.4  ISO 273 medium (iso273 via mh31 p285)
M3_TAP = T.FASTENERS["M3"]["tap"]             # 2.5  D - P (tap)


def e1_plate(hole_d: dict[int, float] | None = None, hole_shift: dict[int, tuple] | None = None,
             skip: set[int] = frozenset()):
    hole_d, hole_shift = hole_d or {}, hole_shift or {}
    s = box(-30, 30, -20, 20, 0, 5)
    for i, (x, y) in enumerate(E1_HOLES):
        if i in skip:
            continue
        dx, dy = hole_shift.get(i, (0.0, 0.0))
        s = s.cut(cyl(hole_d.get(i, M3_CLR) / 2, -1, 6, x + dx, y + dy))
    return s.clean()


def e1_standoff():
    return cut(cyl(3.0, 0, 10), cyl(M3_TAP / 2, -1, 11))


def e1_contracts() -> dict[str, Contract]:
    base_ports = {}
    top_ports = {}
    for i, (x, y) in enumerate(E1_HOLES):
        base_ports[f"m{i}"] = port("face", (x, y, 5), (0, 0, 1))
        base_ports[f"h{i}"] = port("hole_clear", (x, y, 0), (0, 0, -1), thread="M3", series="medium")
        top_ports[f"m{i}"] = port("face", (x, y, 0), (0, 0, -1))
        top_ports[f"h{i}"] = port("hole_clear", (x, y, 5), (0, 0, 1), thread="M3", series="medium")
    c = {"base": contract("base", (-30, -20, 0), (30, 20, 5), base_ports, features=[{"kind": "hole", "count": 4}]),
         "top": contract("top", (-30, -20, 0), (30, 20, 5), top_ports, features=[{"kind": "hole", "count": 4}])}
    so_ports = {"bottom": port("face", (0, 0, 0), (0, 0, -1)), "top": port("face", (0, 0, 10), (0, 0, 1)),
                "bore_b": port("hole_tap", (0, 0, 0), (0, 0, -1), thread="M3"),
                "bore_t": port("hole_tap", (0, 0, 10), (0, 0, 1), thread="M3")}
    for i in range(4):
        c[f"so{i}"] = contract(f"so{i}", (-3, -3, 0), (3, 3, 10), so_ports, process="cnc", material="brass",
                               dfma=(False, True, False))
    return c


def e1(*, base_kw=None, top_kw=None, place_kw=None, extra=None) -> Ref:
    """place_kw: {member: 4x4 extra transform applied AFTER the correct placement (mutations)}."""
    shapes = {"base": e1_plate(**(base_kw or {})), "top": e1_plate(**(top_kw or {}))}
    pl = {"base": np.eye(4), "top": T_(z=15)}
    for i, (x, y) in enumerate(E1_HOLES):
        shapes[f"so{i}"] = e1_standoff()
        pl[f"so{i}"] = T_(x, y, 5)
    mates = []
    for i in range(4):
        mates.append({"id": f"m_b{i}", "type": "seat", "a": f"base.m{i}", "b": f"so{i}.bottom"})
    for i in range(4):
        mates.append({"id": f"m_t{i}", "type": "seat", "a": f"so{i}.top", "b": f"top.m{i}"})
    for i in range(4):
        mates.append({"id": f"c_b{i}", "type": "coaxial", "a": f"base.h{i}", "b": f"so{i}.bore_b"})
        mates.append({"id": f"c_t{i}", "type": "coaxial", "a": f"top.h{i}", "b": f"so{i}.bore_t"})
    parts = ["base", "so0", "so1", "so2", "so3", "top"]
    nd = node("e1_standoff_stack", parts, mates, ground="base", order=parts,
              insertion={**{f"so{i}": [0, 0, -1] for i in range(4)}, "top": [0, 0, -1]})
    contracts = e1_contracts()
    for k, m in (place_kw or {}).items():
        pl[k] = np.asarray(m) @ pl[k]
    r = Ref("E1", nd, shapes, contracts, pl, note="standoff stack")
    if extra:
        extra(r)
    return r


def _e1_verify_control(r: Ref) -> None:
    """The research negative control (verify.py): a 5th standoff placed 2 mm too low, 8 mm off hole m0, over
    solid plate -> CLASH pi*(3^2 - 1.25^2)*2 = 46.73 mm3."""
    r.shapes["bad"] = e1_standoff()
    r.placements["bad"] = T_(E1_HOLES[0][0] + 8, E1_HOLES[0][1], 5 - 2)
    r.contracts["bad"] = r.contracts["so0"].model_copy(update={"part": "bad"})


def _rot_x_about(p, deg):
    return G.rot_about(p, (1, 0, 0), deg)


def e1_mutations() -> list[Mutation]:
    so1 = (E1_HOLES[1][0], E1_HOLES[1][1], 5)
    return [
        Mutation("E1-M01", "E1", {"ASM-INT-01": "ERROR"}, lambda: e1(place_kw={"so0": T_(z=-0.5)}),
                 "standoff moved 0.5 mm into the base", ("ASM-INT-01", "overlap_mm3",
                                                         math.pi * (3 ** 2 - (M3_CLR / 2) ** 2) * 0.5, 0.01)),
        Mutation("E1-M02", "E1", {"ASM-INT-01": "ERROR"}, lambda: e1(place_kw={"so2": T_(z=-2.0)}),
                 "standoff 2 mm low (over its 3.4 hole)", ("ASM-INT-01", "overlap_mm3",
                                                            math.pi * (3 ** 2 - (M3_CLR / 2) ** 2) * 2.0, 0.01)),
        Mutation("E1-M03", "E1", {"ASM-INT-01": "ERROR"}, lambda: e1(extra=_e1_verify_control),
                 "research negative control: standoff 2 mm low over solid plate",
                 ("ASM-INT-01", "overlap_mm3", math.pi * (3 ** 2 - 1.25 ** 2) * 2.0, 0.01)),
        Mutation("E1-M04", "E1", {"ASM-CONTACT-01": "ERROR", "ASM-COAX-01": "ERROR"},
                 lambda: e1(place_kw={"so1": _rot_x_about(so1, 2.0)}), "standoff rotated 2 deg"),
        Mutation("E1-M05", "E1", {"FAST-CLR-01": "ERROR"}, lambda: e1(base_kw={"hole_d": {1: M3_CLR - 0.3}}),
                 "clearance hole shrunk by 0.3"),
        Mutation("E1-M06", "E1", {"ASM-COAX-01": "ERROR"}, lambda: e1(top_kw={"hole_shift": {2: (0.2, 0.0)}}),
                 "hole pattern 0.2 off"),
        Mutation("E1-M07", "E1", {"PART-PORT-01": "ERROR", "PART-SPEC-02": "ERROR"},
                 lambda: e1(base_kw={"skip": {3}}), "port feature (hole h3) deleted"),
        Mutation("E1-M08", "E1", {"ASM-CONTACT-01": "ERROR"}, lambda: e1(place_kw={"top": T_(z=0.3)}),
                 "top plate floats 0.3 above the standoffs (mates not realised)"),
    ]


# --------------------------------------------------------------------------------------------- registry
def references() -> dict[str, Callable[[], Ref]]:
    from cadforge.checks.refs import refs_more as M
    return {"E1": e1, "E2": M.e2, "E3": M.e3, "E4": M.e4, "E5": M.e5, "E6": M.e6, "E7": M.e7}


def mutations() -> list[Mutation]:
    from cadforge.checks.refs import refs_more as M
    return e1_mutations() + M.mutations()
