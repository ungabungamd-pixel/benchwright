"""A node loaded from disk (HARNESS_DESIGN §3.3.4 data model) for the assembly engine.

Members of a node:
- parts        parts/<p>/contract.yaml + parts/<p>/part.brep (preferred) or part.step: the STAMPED part in its
               LOCAL frame (written by the builder loop after features.stamp_features);
- fixed refs   node.yaml fixed_refs: step (and iface) paths relative to the project root. `pcb:<name>` refs read
               forge_interfaces.pcb.PcbIface; catalog refs read a JSON/YAML {"ports": {name: Port}}. A STEP with
               several root shapes becomes one compound (every root must hold a solid, else a load error);
- children     frozen sub-assemblies: nodes/<c>/out/{assembly.step, interface.json, swept.step}. The child's leaf
               solids keep their names (`<child>/<leaf>`); its exported ports come from interface.json.

interface.json (`NodeInterface`) is written by cadforge.export.freeze_node: exported ports in the child's node
frame, the leaf that carries each exported port (`port_leaves`), per-leaf identity (`leaf_info`: kind, process,
material, PCB flag, part-local placement, keepout ports, BOM spec), the actual envelope, volume, motion mates and
a deterministic content hash. The parent restores the per-leaf identity, so A2/A3/A10/A14 judge the child's leaves
one by one across the sub-assembly boundary (HARNESS_DESIGN §3.3.2 S5) and only the leaf that carries a mated
port is declared against the mating parent part.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

import cadquery as cq

from forge_interfaces.cad import Contract, NodeSpec, Port, ProjectTree
from forge_interfaces.geometry import Envelope, Mat4
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.pcb import PcbIface
from forge_interfaces.yamlio import load_model

from cadforge import guards

IDENTITY: Mat4 = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


class LeafInfo(BaseModel):
    """Identity of one leaf solid of a frozen node, keyed by the node-level leaf name in NodeInterface.leaf_info."""
    model_config = ConfigDict(extra="forbid")
    member: str = Field(description="member of the frozen node the leaf belongs to (part/ref/fastener/child name)")
    part: str = Field(description="the original part / fixed-ref / fastener name (deepest level)")
    kind: str = Field(description="part | ref | screw | insert | nut (never 'child': nested children are flattened)")
    process: str | None = None
    material: str | None = None
    is_pcb: bool = False
    T: Mat4 = Field(default_factory=lambda: [r[:] for r in IDENTITY],
                    description="placement of the leaf's part-local frame in the frozen node's frame")
    step_T: Mat4 = Field(default_factory=lambda: [r[:] for r in IDENTITY],
                         description="the leaf's location as written in assembly.step (for placement matching)")
    volume_mm3: float = 0.0
    print_up: str | None = Field(default=None, description="FDM parts: contract print_orientation.up")
    function: str = ""
    spec: str | None = Field(default=None, description="screw/insert/nut spec or fixed-ref id (BOM)")
    length: float | None = Field(default=None, description="screw length chosen by AF-2")
    keepouts: dict[str, Port] = Field(default_factory=dict,
                                      description="keepout ports carried by the leaf, in the frozen node's frame")

    # SECURITY_TODO #4: these names come from a file (interface.json) and become file names on export
    # (parts/<part>.stl): one safe path component each, checked on load by the plain guards
    @field_validator("member", "part")
    @classmethod
    def _safe_names(cls, v: str, info) -> str:
        return guards.safe_name(v, f"leaf {info.field_name}")

    @field_validator("spec")
    @classmethod
    def _safe_spec(cls, v: str | None) -> str | None:
        return v if v is None or v == "" else guards.safe_spec(v, "leaf spec")


class NodeInterface(BaseModel):
    """nodes/<n>/out/interface.json (HARNESS_DESIGN §3.3.3 Freeze)."""
    model_config = ConfigDict(extra="forbid")
    node: str
    ports: dict[str, Port] = Field(default_factory=dict, description="exported name -> port in the node frame")
    port_leaves: dict[str, list[str]] = Field(default_factory=dict,
                                              description="exported name -> leaf names that carry the port")
    envelope: Envelope | None = None
    volume_mm3: float = 0.0
    leaves: list[str] = Field(default_factory=list)
    leaf_info: dict[str, LeafInfo] = Field(default_factory=dict)
    motions: list[str] = Field(default_factory=list, description="revolute/slider mate ids inside the node")
    content_hash: str
    swept: str | None = Field(default=None, description="swept.step file name if the node has motions")
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("swept")
    @classmethod
    def _safe_swept(cls, v: str | None) -> str | None:
        return None if v is None else guards.safe_name(v, "swept file name")     # read as out/<swept> (#4)


@dataclass
class Member:
    name: str
    kind: str                                   # part | ref | child
    ports: dict[str, Port]
    leaves: dict[str, cq.Shape]                 # leaf name -> solid in the member's local frame
    contract: Contract | None = None
    process: str | None = None
    material: str | None = None
    is_pcb: bool = False
    keepouts: dict[str, cq.Shape] = field(default_factory=dict)   # extra keepouts in the member frame (swept)
    meta: dict[str, Any] = field(default_factory=dict)
    leaf_info: dict[str, LeafInfo] = field(default_factory=dict)  # children: leaf name -> identity
    port_leaves: dict[str, list[str]] = field(default_factory=dict)   # children: port -> carrier leaf names


@dataclass
class Scene:
    node_name: str
    node: NodeSpec
    members: dict[str, Member]
    layout: ProjectLayout | None = None
    tree: ProjectTree | None = None
    load_errors: list[str] = field(default_factory=list)
    parent: str | None = None                   # the node that lists this one as a child (None = root)

    @property
    def contracts(self) -> dict[str, Contract]:
        return {n: m.contract for n, m in self.members.items() if m.contract is not None}

    @property
    def ref_ports(self) -> dict[str, dict[str, Port]]:
        return {n: m.ports for n, m in self.members.items() if m.contract is None}


def load_shape(path: Path) -> cq.Shape:
    """A solid file as one shape. A STEP with several root shapes becomes a compound of all of them (`.val()` would
    keep only the first root); a root without any solid raises ValueError (the caller records a load error)."""
    if path.suffix.lower() == ".brep":
        return cq.Shape.importBrep(str(path))
    if path.suffix.lower() in (".step", ".stp"):
        vals = [v for v in cq.importers.importStep(str(path)).vals() if isinstance(v, cq.Shape)]
        if not vals:
            raise ValueError(f"{path.name}: no shape in the STEP file")
        empty = [i for i, v in enumerate(vals) if not v.Solids()]
        if empty:
            raise ValueError(f"{path.name}: STEP root(s) {empty} of {len(vals)} hold no solid")
        return vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
    raise ValueError(f"unsupported solid file {path}")


def part_solid_path(layout: ProjectLayout, part: str) -> Path | None:
    for name in ("part.brep", "part.step"):
        p = layout.part_dir(part) / name
        if p.is_file():
            return p
    return None


def step_leaves(step: Path) -> dict[str, tuple[cq.Shape, Any]]:
    """Leaf solids of a STEP assembly with their global placement applied, keyed by the leaf path BELOW the root
    assembly ('base', 'gc/so0' for a nested sub-assembly), with the STEP location of each leaf."""
    asm = cq.Assembly.importStep(str(step))
    out: dict[str, tuple[cq.Shape, Any]] = {}
    for shape, name, loc, _color in asm:
        leaf = name.split("/", 1)[1] if "/" in name else name
        s = shape.moved(loc) if loc is not None else shape
        key, i = leaf, 1
        while key in out:
            i += 1
            key = f"{leaf}_{i}"
        out[key] = (s, loc)
    return out


def _match_child_leaves(raw: dict[str, tuple[cq.Shape, Any]], iface: "NodeInterface"
                        ) -> tuple[dict[str, cq.Shape], list[str]]:
    """Name the child's STEP leaves after interface.json: by name first, then (for labels the STEP round trip
    changed) by volume (+-0.1 %) and STEP location (<= 1e-4), never by guessing. Returns (leaves, errors)."""
    from cadforge.assembly import occ
    want = iface.leaves or list(iface.leaf_info)
    if not iface.leaf_info:
        return {k: s for k, (s, _l) in raw.items()}, []
    out: dict[str, cq.Shape] = {}
    left = dict(raw)
    for name in want:
        if name in left:
            out[name] = left.pop(name)[0]
    errors = []
    for name in [n for n in want if n not in out]:
        info = iface.leaf_info.get(name)
        best, best_d = None, None
        for k, (s, loc) in left.items():
            if info is None or abs(occ.volume(s) - info.volume_mm3) > 1e-3 * max(info.volume_mm3, 1e-9):
                continue
            d = occ.mat_delta(occ.loc_to_mat(loc), info.step_T) if loc is not None else 1e9
            if best_d is None or d < best_d:
                best, best_d = k, d
        if best is None or best_d > 1e-4:
            errors.append(f"leaf {name} not found in assembly.step by name, volume and placement")
            continue
        out[name] = left.pop(best)[0]
    if left:
        errors.append(f"assembly.step has leaves interface.json does not list: {sorted(left)[:6]}")
    return out, errors


def _ref_ports(iface_path: Path, ref_id: str) -> tuple[dict[str, Port], bool]:
    data = json.loads(iface_path.read_text(encoding="utf-8")) if iface_path.suffix.lower() == ".json" else None
    if data is None:
        import yaml
        data = yaml.safe_load(iface_path.read_text(encoding="utf-8"))
    if ref_id.startswith("pcb:"):
        iface = PcbIface.model_validate(data)
        return dict(iface.ports), True
    return {k: Port.model_validate(v) for k, v in (data.get("ports") or {}).items()}, False


def _canon(x: Any) -> Any:
    """JSON-ready, float-rounded copy (1e-6 mm): the hash must not depend on float noise or dict order."""
    if isinstance(x, BaseModel):
        return _canon(x.model_dump(mode="json", by_alias=True, exclude_none=True))
    if isinstance(x, dict):
        return {str(k): _canon(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, float):
        r = round(x, 6)
        return 0.0 if r == 0 else r
    return x


def content_hash(payload: dict[str, Any]) -> str:
    """Deterministic hash of a frozen node (HARNESS_DESIGN §3.3.3 'skip pairs inside a frozen child unless the
    child's hash changes'): node.yaml, the part contracts, every leaf's rounded volume / area / placement, the
    exported ports, the children's hashes and the rules version. Never the STEP bytes (their header carries a
    timestamp)."""
    return hashlib.sha256(json.dumps(_canon(payload), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def parent_of(layout: ProjectLayout, node: str) -> str | None:
    """The node whose node.yaml lists `node` as a child (None = a root)."""
    nodes_dir = layout.root / "nodes"
    for d in sorted(nodes_dir.iterdir()) if nodes_dir.is_dir() else []:
        y = d / "node.yaml"
        if d.name == node or not y.is_file():
            continue
        try:
            if node in load_model(y, NodeSpec).children:
                return d.name
        except Exception:  # noqa: BLE001 - an unreadable sibling node does not make this one a child
            continue
    return None


def load_scene(layout: ProjectLayout, node_name: str) -> Scene:
    node = load_model(layout.node_yaml(node_name), NodeSpec)
    tree = None
    if layout.project_yaml.is_file():
        try:
            tree = load_model(layout.project_yaml, ProjectTree)
        except Exception:  # noqa: BLE001 - a bad project.yaml only disables the plan-budget check
            tree = None
    scene = Scene(node_name=node_name, node=node, members={}, layout=layout, tree=tree,
                  parent=parent_of(layout, node_name))
    for p in node.parts:
        cpath = layout.contract(p)
        if not cpath.is_file():
            scene.load_errors.append(f"part {p}: no contract.yaml")
            continue
        c = load_model(cpath, Contract)
        sp = part_solid_path(layout, p)
        leaves: dict[str, cq.Shape] = {}
        if sp is None:
            scene.load_errors.append(f"part {p}: no part.brep/part.step (not built yet)")
        else:
            try:
                leaves[p] = load_shape(sp)
            except Exception as e:  # noqa: BLE001
                scene.load_errors.append(f"part {p}: {e}")
        scene.members[p] = Member(name=p, kind="part", ports=dict(c.ports), leaves=leaves, contract=c,
                                  process=c.process.value, material=c.material)
    for name, ref in node.fixed_refs.items():
        ports: dict[str, Port] = {}
        is_pcb = ref.ref.startswith("pcb:")
        if ref.iface:
            ip = layout.root / ref.iface
            if ip.is_file():
                ports, is_pcb = _ref_ports(ip, ref.ref)
            else:
                scene.load_errors.append(f"fixed ref {name}: iface {ref.iface} missing")
        leaves = {}
        if ref.step:
            sp = layout.root / ref.step
            if sp.is_file():
                try:
                    leaves[name] = load_shape(sp)
                except Exception as e:  # noqa: BLE001
                    scene.load_errors.append(f"fixed ref {name}: {e}")
            else:
                scene.load_errors.append(f"fixed ref {name}: step {ref.step} missing")
        scene.members[name] = Member(name=name, kind="ref", ports=ports, leaves=leaves, is_pcb=is_pcb,
                                     process="purchased", material="purchased", meta={"ref": ref.ref})
    for child in node.children:
        out = layout.node_out(child)
        ij, st = out / "interface.json", out / "assembly.step"
        budget = None
        if layout.node_yaml(child).is_file():
            try:
                cb = load_model(layout.node_yaml(child), NodeSpec).budget
                budget = cb.envelope if cb is not None else None
            except Exception as e:  # noqa: BLE001
                scene.load_errors.append(f"child {child}: node.yaml unreadable ({type(e).__name__})")
        if not (ij.is_file() and st.is_file()):
            scene.load_errors.append(f"child {child}: not frozen (no out/interface.json + assembly.step)")
            scene.members[child] = Member(name=child, kind="child", ports={}, leaves={}, meta={"budget": budget})
            continue
        iface = load_model(ij, NodeInterface)
        if not iface.leaf_info:
            scene.load_errors.append(f"child {child}: interface.json has no per-leaf identity (frozen by an older "
                                     "cadforge): re-freeze it so its leaves can be checked across the boundary")
        named, errs = _match_child_leaves(step_leaves(st), iface)
        scene.load_errors += [f"child {child}: {e}" for e in errs]
        leaves = {f"{child}/{k}": v for k, v in named.items()}
        keep: dict[str, cq.Shape] = {}
        if iface.swept and (out / iface.swept).is_file():
            try:
                keep["swept"] = load_shape(out / iface.swept)
            except Exception as e:  # noqa: BLE001
                scene.load_errors.append(f"child {child}: swept volume: {e}")
        scene.members[child] = Member(name=child, kind="child", ports=dict(iface.ports), leaves=leaves,
                                      keepouts=keep, leaf_info={f"{child}/{k}": v for k, v in iface.leaf_info.items()},
                                      port_leaves={p: [f"{child}/{x}" for x in ls]
                                                   for p, ls in iface.port_leaves.items()},
                                      meta={"content_hash": iface.content_hash, "motions": iface.motions,
                                            "budget": budget})
    return scene
