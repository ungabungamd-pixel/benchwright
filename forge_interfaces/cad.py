"""CAD data model: the YAML/JSON files that are the source of truth for a project (HARNESS_DESIGN §3.3.4).

  projects/<name>/brief.json            DesignBrief       (S0 intake)
  projects/<name>/project.yaml          ProjectTree       (S1 planner; propose_tree / finalize_tree)
  projects/<name>/nodes/<n>/node.yaml   NodeSpec          (S2 interface designer; locked after I1-I8)
  projects/<name>/parts/<p>/contract.yaml  Contract       (S1+S2; the builder reads it, never edits it)
  projects/<name>/parts/<p>/report.json    BuildReport    (S3 builder, every build_part)
  projects/<name>/nodes/<n>/out/checks.json AssemblyReport (S4/S5 integrator)

Design principle: these pydantic models check SHAPE (types, enums, units, per-type required fields, unit vectors)
plus a few hard invariants (ASM-INT-01 is never waived). They deliberately do NOT check cross-references or
engineering rules (unknown part in a mate, R-DEC-1 member count, I1-I8): those are reported by
cadforge.validate as Findings with rule ids, so a bad LLM proposal still loads and gets a full error list.
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from forge_interfaces.approval import check_waiver_reason
from forge_interfaces.findings import RULE_ID_RE, UNWAIVABLE_RULES, CheckReport, Conf, Level, Severity
from forge_interfaces.geometry import BBox, Envelope, Frame, Mat4, Vec2, Vec3

NAME_RE = r"^[a-z0-9_-]{1,40}$"                      # project / job names (forge cad_start pattern)
IDENT_RE = r"^[a-z0-9_]{1,40}$"                      # part, node, port, mate, fastener ids
PORT_REF_RE = r"^[a-z0-9_]{1,40}\.[a-z0-9_]{1,40}$"  # "<part or ref>.<port>", e.g. bottom_shell.split, pcb.bottom
PARAM_RE = r"^[a-z0-9_]+(\.[a-z0-9_]+)*$"            # shell.wall, if_pcb.px, ins.m3.hole
REF_ID_RE = r"^(pcb:[a-z0-9_-]{1,40}|[a-z0-9_]{1,40})$"  # pcb:pawbot_main | nema17 | bearing_608
THREAD_RE = r"^M\d+(\.\d+)?$"                        # M2, M2.5, M3 ...

_Strict = ConfigDict(extra="forbid", populate_by_name=True)


# --------------------------------------------------------------------------------------------- enums
class Process(str, Enum):
    fdm = "fdm"
    cnc = "cnc"
    sheet = "sheet"
    im = "im"          # injection moulding, phase 2


class RuleProcess(str, Enum):
    fdm = "fdm"
    cnc = "cnc"
    sheet = "sheet"
    im = "im"
    all = "all"


class PortType(str, Enum):
    face = "face"
    hole_clear = "hole_clear"
    cbore = "cbore"
    csk = "csk"
    hole_tap = "hole_tap"
    hole_selftap = "hole_selftap"
    hole_insert = "hole_insert"
    nut_trap = "nut_trap"
    boss = "boss"
    bore = "bore"
    shaft = "shaft"
    keepout = "keepout"
    lip = "lip"
    groove = "groove"
    snap_hook = "snap_hook"
    snap_window = "snap_window"


# Ports whose geometry the harness stamps (features.py) vs ports the builder models and the harness only verifies
# (HARNESS_DESIGN §3.3.5).
STAMPED_PORTS = frozenset({PortType.hole_clear, PortType.cbore, PortType.csk, PortType.hole_tap,
                           PortType.hole_selftap, PortType.hole_insert, PortType.nut_trap, PortType.bore,
                           PortType.keepout})
BODY_PORTS = frozenset(set(PortType) - STAMPED_PORTS)


class MateType(str, Enum):
    face_to_face = "face_to_face"
    seat = "seat"
    coaxial = "coaxial"
    fastened = "fastened"
    fit = "fit"
    press_fit = "press_fit"
    revolute = "revolute"
    slider = "slider"
    snap = "snap"


FDM_FITS = ("press", "tight", "slip", "running", "print_in_place")   # CAD_RULES §2 gap_per_side keys
ISO286_FIT_RE = re.compile(r"^[A-Z]{1,2}\d{1,2}/[a-z]{1,2}\d{1,2}$")  # e.g. H7/g6


def _check_fit(v: str | None) -> str | None:
    if v is None or v in FDM_FITS or ISO286_FIT_RE.match(v):
        return v
    raise ValueError(f"fit class {v!r}: use one of {FDM_FITS} or an ISO 286 pair like 'H7/g6'")


class Orientation(str, Enum):
    pz = "+Z"
    nz = "-Z"
    px = "+X"
    nx = "-X"
    py = "+Y"
    ny = "-Y"


class AdjacencyIntent(str, Enum):
    """Planner adjacency intents (HARNESS_DESIGN §3.3.8 PLANNER prompt item 4). coaxial/slides/other are harness
    additions for the drive-shaft and slider cases in §3.3.3."""
    screwed = "screwed"
    insert = "insert"
    hinged = "hinged"
    press_fit_bearing = "press_fit_bearing"
    snap = "snap"
    rests_on = "rests_on"
    coaxial = "coaxial"
    slides = "slides"
    other = "other"


class ChangeOp(str, Enum):
    """Integrator ChangeOrder ops (HARNESS_DESIGN §3.3.7 apply_change_orders)."""
    set_param = "set_param"
    move_port = "move_port"
    add_clearance = "add_clearance"
    change_fastener = "change_fastener"
    add_fastener = "add_fastener"
    add_interface_feature = "add_interface_feature"
    add_expected_overlap = "add_expected_overlap"
    set_print_orientation = "set_print_orientation"
    rebuild_part = "rebuild_part"
    split_part = "split_part"
    merge_parts = "merge_parts"
    request_child_change = "request_child_change"


# ChangeOrder policy preference (§3.3.7 policy item 4): lower = preferred.
CHANGE_OP_PREFERENCE = {ChangeOp.add_clearance: 0, ChangeOp.move_port: 1, ChangeOp.set_param: 2,
                        ChangeOp.add_interface_feature: 3, ChangeOp.rebuild_part: 4,
                        ChangeOp.split_part: 5, ChangeOp.merge_parts: 5}


class InterfaceRecipe(str, Enum):
    lip_groove = "lip_groove"
    alignment_pin = "alignment_pin"
    boss_insert_m3 = "boss_insert_m3"
    cbore_clear = "cbore_clear"
    nut_trap = "nut_trap"
    snap_hook_window = "snap_hook_window"
    lead_in_chamfer = "lead_in_chamfer"


class StandardTable(str, Enum):
    """lookup_standard tables (HARNESS_DESIGN §3.3.6). Values live in cadforge/tables/*.yaml."""
    iso273_clearance = "iso273_clearance"
    tap_drill = "tap_drill"
    iso4762_shcs = "iso4762_shcs"
    iso4762_lengths = "iso4762_lengths"
    cbore = "cbore"
    iso4032_nut = "iso4032_nut"
    heat_set_insert = "heat_set_insert"
    self_tap = "self_tap"
    fdm_fit = "fdm_fit"
    iso286_fit = "iso286_fit"
    iso2768 = "iso2768"
    printer_profile = "printer_profile"


class PartStatus(str, Enum):
    pending = "pending"
    building = "building"
    accepted = "accepted"               # submit_part accepted with 0 ERROR; version frozen by content hash
    needs_integrator = "needs_integrator"   # over budget; best report attached; never accepted silently
    contract_issue = "contract_issue"   # report_contract_issue raised


class NodeStatus(str, Enum):
    pending = "pending"
    integrating = "integrating"
    clean = "clean"
    frozen = "frozen"                   # out/{assembly.step, interface.json, swept.step} written
    needs_owner = "needs_owner"


# --------------------------------------------------------------------------------------------- ports / mates
class Port(Frame):
    """A named interface frame in the part's LOCAL frame (contract.yaml `ports:`)."""
    model_config = _Strict

    type: PortType
    thread: str | None = Field(default=None, pattern=THREAD_RE,
                               description="screw size for hole_clear/cbore/csk/hole_tap/hole_selftap/nut_trap")
    series: Literal["fine", "medium", "coarse"] | None = Field(default=None, description="ISO 273 series")
    insert: str | None = Field(default=None, description="hole_insert spec, e.g. CNCK-M3x5.7")
    boss: Literal["auto"] | float | None = Field(default=None, description="hole_insert boss: 'auto' or OD mm")
    d: float | None = Field(default=None, gt=0, description="bore/shaft/boss nominal diameter")
    fit: str | None = None
    depth: float | None = Field(default=None, gt=0, description="hole/keepout depth; None = through")
    size: Vec2 | None = Field(default=None, description="keepout opening [w, h]")
    clearance: float = Field(default=0.0, ge=0, description="keepout clearance added per side")
    snap: dict[str, float] | None = Field(default=None, description="snap_hook l, h, y for FDM-SNAP-01")
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("fit")
    @classmethod
    def _fit(cls, v: str | None) -> str | None:
        return _check_fit(v)

    @model_validator(mode="after")
    def _per_type(self) -> "Port":
        t = self.type
        need: list[str] = []
        if t in (PortType.hole_clear, PortType.cbore, PortType.csk, PortType.hole_tap, PortType.hole_selftap,
                 PortType.nut_trap) and not self.thread:
            need.append("thread")
        if t is PortType.hole_insert and not self.insert:
            need.append("insert")
        if t in (PortType.bore, PortType.shaft) and self.d is None:
            need.append("d")
        if t is PortType.keepout and self.size is None:
            need.append("size")
        if need:
            raise ValueError(f"port type {t.value} needs {need}")
        return self


class Mate(BaseModel):
    model_config = _Strict

    id: str = Field(pattern=IDENT_RE)
    type: MateType
    a: str = Field(pattern=PORT_REF_RE)
    b: str = Field(pattern=PORT_REF_RE)
    offset: float = 0.0                      # face_to_face / seat: distance along a's port z
    alpha: float = 0.0                       # rotation about the mate axis, degrees
    axial_offset: float = 0.0                # coaxial
    fit: str | None = None                   # fit: FDM gap name or ISO 286 pair
    axis: Vec3 | None = None                 # revolute / slider; default = a's port z
    range: tuple[float, float] | None = None  # revolute (deg) / slider (mm)
    engaged: bool = True                     # snap

    @field_validator("fit")
    @classmethod
    def _fit(cls, v: str | None) -> str | None:
        return _check_fit(v)

    @model_validator(mode="after")
    def _per_type(self) -> "Mate":
        if self.type is MateType.fit and not self.fit:
            raise ValueError(f"mate {self.id}: type fit needs a fit class")
        if self.type in (MateType.revolute, MateType.slider):
            if self.range is None or self.range[0] >= self.range[1]:
                raise ValueError(f"mate {self.id}: {self.type.value} needs range [lo, hi] with lo < hi")
        return self


class Fastener(BaseModel):
    model_config = _Strict

    id: str = Field(pattern=IDENT_RE)
    spec: str = Field(description="e.g. ISO4762-M3 (stock list in CAD_RULES §12.1)")
    head_on: str = Field(pattern=PORT_REF_RE)
    thread_in: str = Field(pattern=PORT_REF_RE)
    via: str | None = Field(default=None, description="insert/nut spec, e.g. CNCK-M3x5.7")
    length: float | None = Field(default=None, gt=0,
                                 description="ENGINE-computed by AF-2 (FAST-LEN-01); never typed by an LLM")


class Nested(BaseModel):
    model_config = _Strict
    part: str = Field(pattern=IDENT_RE)
    in_: str = Field(alias="in", pattern=IDENT_RE)


class FunctionalGap(BaseModel):
    """R-DEC-7 / ASM-STACK-01. `between` holds port refs in node.yaml, part names in project.yaml."""
    model_config = _Strict
    id: str = Field(pattern=IDENT_RE)
    between: tuple[str, str]
    nominal: float = Field(ge=0)


class ExpectedOverlap(BaseModel):
    """press_fit only; the volume is computed by the engine, never by an LLM (§3.3.7 policy 5)."""
    model_config = _Strict
    mate: str = Field(pattern=IDENT_RE)
    volume_mm3: float | None = Field(default=None, ge=0)


class Waiver(BaseModel):
    """Owner-only, via forge cad_waive (approval-gated). ASM-INT-01 can never be waived."""
    model_config = _Strict
    rule_id: str
    target: str
    reason: str = Field(min_length=1)
    job_id: str | None = None

    @field_validator("reason")
    @classmethod
    def _reason_fits_the_card(cls, v: str) -> str:
        # what is stored = what the owner's approval card showed (forge_interfaces.approval, SECURITY_TODO #7)
        return check_waiver_reason(v)

    @model_validator(mode="after")
    def _never_int01(self) -> "Waiver":
        if not RULE_ID_RE.match(self.rule_id):
            raise ValueError(f"bad rule id {self.rule_id!r}")
        if self.rule_id in UNWAIVABLE_RULES:
            raise ValueError(f"{self.rule_id} can never be waived")
        return self


# --------------------------------------------------------------------------------------------- params / refs
class Param(BaseModel):
    """One param. Exactly one of `value` (typed) or `table` (injected from tables/*.yaml, never typed by an LLM)."""
    model_config = _Strict

    value: float | None = None
    table: str | None = Field(default=None, description="e.g. fasteners.M3.insert.hole")
    min: float | None = None
    max: float | None = None
    owner: str | None = Field(default=None, description="node that owns it (R-DEC-4: exactly one owner)")
    rule: str | None = Field(default=None, description="rule id the value satisfies, e.g. FDM-WALL-01")
    locked: bool = False                     # interface param pushed down from a parent: read-only here

    @model_validator(mode="after")
    def _one_source(self) -> "Param":
        if (self.value is None) == (self.table is None):
            raise ValueError("a param needs exactly one of value / table")
        if self.value is not None:
            if self.min is not None and self.value < self.min:
                raise ValueError(f"value {self.value} < min {self.min}")
            if self.max is not None and self.value > self.max:
                raise ValueError(f"value {self.value} > max {self.max}")
        return self


class FixedRef(BaseModel):
    """A purchased/external solid used read-only (R-DEC-5): catalog item or carrier-forge pcb:<name>."""
    model_config = _Strict
    ref: str = Field(pattern=REF_ID_RE)
    step: str | None = None
    iface: str | None = None


class FixedRefEntry(BaseModel):
    """One row of forge cad_refs: what reference solids exist on this host."""
    model_config = _Strict
    id: str = Field(pattern=REF_ID_RE)
    kind: Literal["pcb", "catalog"]
    step: str
    iface: str | None = None
    conf: Conf = Conf.U                      # catalog dims are U until measured from the bought part (§8 item 12)
    note: str = ""


class Defaults(BaseModel):
    model_config = _Strict
    process: Process = Process.fdm
    material: str = "PETG"
    printer: str = "default"


# --------------------------------------------------------------------------------------------- node.yaml
class AssemblySpec(BaseModel):
    model_config = _Strict
    ground: str = Field(pattern=IDENT_RE)
    mates: list[Mate] = Field(default_factory=list)
    fasteners: list[Fastener] = Field(default_factory=list)
    nested: list[Nested] = Field(default_factory=list)
    functional_gaps: list[FunctionalGap] = Field(default_factory=list)
    order: list[str] = Field(default_factory=list)
    insertion_axes: dict[str, Vec3] = Field(default_factory=dict)
    expected_overlaps: list[ExpectedOverlap] = Field(default_factory=list)


class Budget(BaseModel):
    model_config = _Strict
    envelope: Envelope


class NodeSpec(BaseModel):
    """nodes/<n>/node.yaml: one (sub)assembly. Example: HARNESS_DESIGN §3.3.4."""
    model_config = _Strict

    project: str = Field(pattern=IDENT_RE)
    units: Literal["mm"] = "mm"
    defaults: Defaults = Field(default_factory=Defaults)
    budget: Budget | None = None             # allocated by the parent (ASM-ENV-01); None at the root
    params: dict[str, Param] = Field(default_factory=dict)
    fixed_refs: dict[str, FixedRef] = Field(default_factory=dict)
    parts: list[str] = Field(default_factory=list)
    children: list[str] = Field(default_factory=list, description="child sub-assembly node names")
    assembly: AssemblySpec
    exports: dict[str, str] = Field(default_factory=dict, description="exported name -> part.port")
    waivers: list[Waiver] = Field(default_factory=list)
    locked: bool = False                     # True after I1-I8 pass; only ChangeOrders may edit after that
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("params")
    @classmethod
    def _param_names(cls, v: dict) -> dict:
        bad = [k for k in v if not re.match(PARAM_RE, k)]
        if bad:
            raise ValueError(f"bad param names {bad}")
        return v

    @field_validator("exports")
    @classmethod
    def _exports(cls, v: dict) -> dict:
        bad = [k for k, ref in v.items() if not re.match(IDENT_RE, k) or not re.match(PORT_REF_RE, ref)]
        if bad:
            raise ValueError(f"bad exports {bad}")
        return v


# --------------------------------------------------------------------------------------------- contract.yaml
class FeatureReq(BaseModel):
    model_config = _Strict
    kind: str = Field(pattern=IDENT_RE)
    count: int = Field(ge=1)


class Dfma(BaseModel):
    """The three Boothroyd-Dewhurst questions (ASM-DFA-01, R-DEC-3)."""
    model_config = _Strict
    moves_relative: bool
    different_material: bool
    separate_for_service: bool


class PrintOrientation(BaseModel):
    model_config = _Strict
    up: Orientation = Orientation.pz


class Contract(BaseModel):
    """parts/<p>/contract.yaml. Written by S1+S2; the builder reads it, never edits it."""
    model_config = _Strict

    part: str = Field(pattern=IDENT_RE)
    process: Process = Process.fdm
    material: str = "PETG"
    print_orientation: PrintOrientation = Field(default_factory=PrintOrientation)
    envelope: Envelope
    min_fill: Vec3 = (0.9, 0.9, 0.9)         # PART-SPEC-02 anti feature-deletion
    function: str = ""
    params: list[str] = Field(default_factory=list, description="param names this part reads via P[...]")
    features_required: list[FeatureReq] = Field(default_factory=list)
    ports: dict[str, Port] = Field(default_factory=dict)
    dfma: Dfma | None = None
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("min_fill")
    @classmethod
    def _fill(cls, v: Vec3) -> Vec3:
        if not all(0 < f <= 1 for f in v):
            raise ValueError("min_fill entries must be in (0, 1]")
        return v

    @field_validator("ports")
    @classmethod
    def _port_names(cls, v: dict) -> dict:
        bad = [k for k in v if not re.match(IDENT_RE, k)]
        if bad:
            raise ValueError(f"bad port names {bad}")
        return v


# --------------------------------------------------------------------------------------------- project.yaml
class Adjacency(BaseModel):
    model_config = _Strict
    a: str = Field(pattern=IDENT_RE)
    b: str = Field(pattern=IDENT_RE)
    intent: AdjacencyIntent
    note: str = ""


class TreePart(BaseModel):
    """A part as the planner proposes it (no ports: the interface designer adds those in S2)."""
    model_config = _Strict
    envelope: Envelope                       # local frame, origin at bottom centre
    function: str
    process: Process = Process.fdm
    material: str = "PETG"
    print_orientation: PrintOrientation = Field(default_factory=PrintOrientation)
    features_required: list[FeatureReq] = Field(default_factory=list)
    dfma: Dfma


class TreeNode(BaseModel):
    """A (sub)assembly in the plan. members = parts, child nodes and fixed-ref names (R-DEC-1: at most 8,
    enforced by cadforge.validate, not here)."""
    model_config = _Strict
    ground: str = Field(pattern=IDENT_RE)
    members: list[str]
    budgets: dict[str, Envelope] = Field(default_factory=dict,
                                         description="member -> envelope budget in THIS node's frame (R-DEC-6)")
    adjacencies: list[Adjacency] = Field(default_factory=list)
    nested: list[Nested] = Field(default_factory=list)
    functional_gaps: list[FunctionalGap] = Field(default_factory=list)


class ProjectTree(BaseModel):
    """projects/<name>/project.yaml: the decomposition (S1 propose_tree payload, finalize_tree result)."""
    model_config = _Strict
    project: str = Field(pattern=NAME_RE)
    units: Literal["mm"] = "mm"
    defaults: Defaults = Field(default_factory=Defaults)
    root: str = Field(pattern=IDENT_RE)
    nodes: dict[str, TreeNode]
    parts: dict[str, TreePart] = Field(default_factory=dict)
    fixed_refs: dict[str, str] = Field(default_factory=dict, description="local name -> ref id (pcb:x / nema17)")
    rationale: str = ""


# --------------------------------------------------------------------------------------------- brief.json
class BriefFixedRef(BaseModel):
    model_config = _Strict
    name: str
    kind: Literal["pcb", "motor", "servo", "battery", "bearing", "camera", "fastener", "other"]
    source: str = Field(description="catalog id, pcb:<name>, or 'owner' (to be measured)")


class Motion(BaseModel):
    model_config = _Strict
    what: str
    type: Literal["revolute", "slider"]
    range: tuple[float, float]


class Assumption(BaseModel):
    model_config = _Strict
    what: str
    default: str


class DesignBrief(BaseModel):
    """S0 intake output (qwen36, response_format json_schema). HARNESS_DESIGN §3.3.8 'DesignBrief schema'."""
    model_config = _Strict
    name: str = Field(pattern=IDENT_RE)
    purpose: str
    process: Process
    material: str
    printer: str = "default"
    size_limits_mm: Vec3 | None = None
    fixed_refs: list[BriefFixedRef]
    motions: list[Motion] = Field(default_factory=list)
    service: Literal["tool_less", "screwed", "permanent"] = "screwed"
    fasteners_available: list[str] = Field(default_factory=list)
    must_have: list[str]
    nice_to_have: list[str] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    open_questions: list[str] = Field(max_length=3)


# --------------------------------------------------------------------------------------------- change orders
class ChangeOrder(BaseModel):
    """One integrator edit. Every order cites a rule id from the failing report (§3.3.7 policy 6)."""
    model_config = _Strict
    op: ChangeOp
    target: str = Field(min_length=1, description="param, part.port, mate id, fastener id, part, or child node")
    value: Any
    reason: str = Field(min_length=1)
    rule_id: str

    @field_validator("rule_id")
    @classmethod
    def _rule(cls, v: str) -> str:
        if not RULE_ID_RE.match(v):
            raise ValueError(f"bad rule id {v!r}")
        return v


# --------------------------------------------------------------------------------------------- reports
class PrintInfo(BaseModel):
    model_config = _Strict
    up: Orientation
    overhang_mm2: float = 0.0
    bed_fit: bool = True
    best_alt_orientation: Orientation | None = None


class BuildReport(CheckReport):
    """parts/<p>/report.json after one build_part (example: HARNESS_DESIGN §3.3.6). subject = part name."""
    level: Level = Level.part
    build: int = Field(ge=1)
    exec_error: str | None = Field(default=None, description="body.py raised / timed out (first failure class)")
    valid: bool | None = None
    solids: int | None = None
    bbox: BBox | None = None
    envelope_ok: bool | None = None
    volume_mm3: float | None = None
    ports: dict[str, str] = Field(default_factory=dict, description="port -> 'ok' or failing rule id")
    print: PrintInfo | None = None
    content_hash: str | None = Field(default=None, description="build cache key (§3.3.2 Caching)")
    next: str | None = None

    @property
    def is_clean(self) -> bool:
        return super().is_clean and self.exec_error is None and self.valid is not False


class AssemblyReport(CheckReport):
    """One assemble() run on a node: A0-A14 on leaf solids (+ A15/A16 at export)."""
    level: Level = Level.asm
    round: int = Field(default=1, ge=1)
    placements: dict[str, Mat4] = Field(default_factory=dict, description="part -> world transform, row-major")
    pairs_checked: int = 0
    mesh_checked_pairs: list[tuple[str, str]] = Field(default_factory=list)


# --------------------------------------------------------------------------------------------- rules / tables
class RuleRow(BaseModel):
    """cadforge/rules/*.yaml row (CAD_RULES §18)."""
    model_config = _Strict
    id: str
    level: Level
    process: list[RuleProcess]
    sev: dict[Severity, str] = Field(description="severity -> condition expression, e.g. {ERROR: 'area > 1.0'}")
    params: dict[str, Any] = Field(default_factory=dict)
    check: str = Field(pattern=r"^cadforge\.checks\.[a-z_]+\.[a-z_][a-z0-9_]*$")
    src: list[str] = Field(min_length=1)
    conf: str = Field(min_length=1, description="free text as in CAD_RULES, e.g. 'V limit / D method'")
    waivable: bool = True
    fix_hint: str | None = None
    tests: list[str] = Field(default_factory=list)
    # Additive (rules builder, P0): optional, so the §18 example row still validates.
    statement: str | None = Field(default=None, description="CAD_RULES 'Rule' column: what must be true")
    alias: str | None = Field(default=None, description="assembly/export check number from CAD_RULES §10-§11, e.g. A1")
    inputs: dict[str, str] = Field(default_factory=dict,
                                   description="measured names the `sev` expressions read -> meaning/unit "
                                               "(evaluated by cadforge.rules.classify)")
    param_conf: dict[str, Conf] = Field(default_factory=dict,
                                        description="per-threshold confidence where it differs from the leading "
                                                    "`conf` letter; dotted keys address sub-values "
                                                    "(e.g. eps_perm.PLA). U thresholds may only WARN/INFO")
    enums: dict[str, list[str | None]] = Field(default_factory=dict,
                                               description="allowed values of an enumerated input (input -> "
                                                           "values); cadforge.rules.classify refuses any other "
                                                           "value, so an unexpected string can never turn every "
                                                           "branch off (e.g. port_kind: [face, hole, shaft, keepout])")

    @model_validator(mode="after")
    def _invariants(self) -> "RuleRow":
        if not RULE_ID_RE.match(self.id):
            raise ValueError(f"bad rule id {self.id!r}")
        if self.id in UNWAIVABLE_RULES and self.waivable:
            raise ValueError(f"{self.id} must have waivable: false")
        if self.conf.split()[0].upper() == "U" and Severity.ERROR in self.sev:
            raise ValueError(f"{self.id}: a U rule may only WARN or INFO")
        return self


class LookupResult(BaseModel):
    """lookup_standard return value: exact cited table values (never remembered values)."""
    model_config = _Strict
    table: StandardTable
    key: str
    values: dict[str, Any]
    src: list[str] = Field(min_length=1)
    conf: Conf
