"""Checks: ONE function per rule id, referenced from the rule row as `check: cadforge.checks.<module>.<fn>`
(CAD_RULES §18). Signature (CheckFn): fn(ctx, rule: RuleRow) -> list[Finding].

Module ownership by rule family:
  part.py       PART-VALID-01 PART-SPEC-01 PART-SPEC-02 PART-PORT-01 PART-HYG-01        (CAD_RULES §3)
  fdm.py        FDM-WALL/OVH/BRG/HOLE-01..03/PIN/FEAT/TEXT/BASE/THR/INS/BED/SNAP        (§4)
  fasteners.py  FAST-CLR/TAP/SELFTAP/CBORE/CSK/NUT/ENG/LEN/BLIND/BOSS/EDGE/LT/PRELOAD   (§5)
  fits.py       FIT-FDM-01 FIT-ISO286-01 FIT-PRESS-01                                    (§6)
  cnc.py        CNC-*  (§7)      sheet.py  SM-*  (§8)      im.py  IM-*  (§9, phase 2)
  asm.py        A0-A14: ASM-PLACE/INT/CONTACT/CLR/COAX/HOLEPAT/FAST/DOF/SEQ/ACCESS/MOTION/KEEPOUT/ENV/STACK/DFA/PCB (§10)
  export.py     A15 EXP-STEP-01, A16 EXP-FCSTD-01                                        (§11)
Shared: geom.py (OCCT/trimesh measuring kernel), base.py (params, findings, caches), std.py (table access).

Rules (the contract with cadforge.rules, build step P0 - see cadforge.checks.base):
- a check MEASURES its row's declared `inputs`; cadforge.rules.classify evaluates the row's `sev` expressions over
  the resolved params (thresholds, ${profile.x} / ${tables.x}) and decides the severity - checks never compare
  against a threshold of their own; a missing param or input is a CHECK-FAIL;
- every Finding carries rule id, severity, src and conf from the row; a U threshold caps an ERROR to WARN;
- a check that cannot evaluate (OCCT and mesh both fail, a table/param is missing, the function does not exist)
  appends to CheckReport.check_fail - never a silent pass.
"""
from __future__ import annotations

import importlib
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from forge_interfaces.approval import ignored_waiver_notes, split_waivers
from forge_interfaces.cad import AssemblyReport, Contract, NodeSpec, Port, RuleRow
from forge_interfaces.findings import CheckReport, Finding, Level
from forge_interfaces.geometry import Mat4

from cadforge.checks.geom import CheckFail

__all__ = ["PartContext", "AsmContext", "ExportContext", "CheckFn", "CheckFail", "resolve", "applies",
           "run_part_checks", "run_asm_checks", "run_export_checks", "LOCAL_FIT_RULES"]


@dataclass
class PartContext:
    """Everything a part-level check may read. `shape` is the stamped cq.Shape in the part's LOCAL frame."""
    shape: Any
    contract: Contract
    params: dict[str, float]
    profile: dict
    tags: list[dict] = field(default_factory=list)        # from features.stamp_features
    stubs: dict[str, tuple[Any, Mat4]] = field(default_factory=dict)
    mesh: Any = None                                       # lazily built trimesh (0.05 mm tessellation)
    last_accepted_volume: float | None = None              # PART-SPEC-02
    # --- additive (checks builder) ---
    lookup: Callable[[str, str], dict] | None = None       # table backend; None = cadforge.tables.lookup_standard
    body_src: str | None = None                            # body.py text for PART-HYG-01
    cache: dict = field(default_factory=dict)              # per-build memo (meshes, cylinder features, ...)
    # optional per-stub facts for local fit (cadforge.checks.asm.local_fit_*): {stub name: {"keepout": bool (a
    # keepout volume, not a body: INT only), "pair_class": static|moving|pcb|machined (ASM-CLR-01 class, default
    # static), "declared_ports": [part port names where contact is declared; default every port of the part]}}
    stub_meta: dict[str, dict] = field(default_factory=dict)


@dataclass
class AsmContext:
    """Everything an assembly-level check may read. Solids are leaf solids already placed in the node frame."""
    node: NodeSpec
    contracts: dict[str, Contract]
    solids: dict[str, Any]
    placements: dict[str, Mat4]
    profile: dict
    keepouts: dict[str, Any] = field(default_factory=dict)
    # --- additive (checks builder) ---
    lookup: Callable[[str, str], dict] | None = None
    ref_ports: dict[str, dict[str, Port]] = field(default_factory=dict)   # fixed ref -> ports (e.g. PcbIface)
    keepout_owner: dict[str, str] = field(default_factory=dict)           # keepout name -> owning member
    place_findings: list[Finding] = field(default_factory=list)           # A0 findings from cadforge.place
    budget_frame: Mat4 | None = None      # node frame -> the frame node.budget is expressed in (None = same)
    level_name: str | None = None         # report subject (default node.project)
    frozen: dict[str, list[str]] = field(default_factory=dict)   # frozen child -> its leaf members (pairs inside
                                                                   # one frozen child are not re-checked here)
    cache: dict = field(default_factory=dict)


@dataclass
class ExportContext:
    """A15/A16: the verified assembly vs what came back from the exported files (cadforge.export / freecad.py
    produce the re-imported leaves and the FreeCAD solve results; these checks only judge them)."""
    asm: AsmContext                                         # the verified assembly (solids placed in node frame)
    reimported: dict[str, Any] = field(default_factory=dict)    # re-imported leaf name -> placed solid
    fcstd: dict | None = None    # {'solve_rc': int, 'max_move': float, 'perturbation_ok': bool, 'version': str}
    cache: dict = field(default_factory=dict)


class CheckFn(Protocol):
    def __call__(self, ctx: Any, rule: RuleRow) -> list[Finding]: ...


def resolve(check_path: str) -> CheckFn:
    """'cadforge.checks.fdm.overhang' -> the function. Unknown path raises (a rule row must never be skipped)."""
    mod_name, _, fn_name = check_path.rpartition(".")
    if not mod_name.startswith("cadforge.checks."):
        raise ValueError(f"check path {check_path!r} is not under cadforge.checks")
    mod = importlib.import_module(mod_name)
    fn = getattr(mod, fn_name, None)
    if fn is None or not callable(fn):
        raise LookupError(f"no check function {check_path!r}")
    return fn


def applies(rule: RuleRow, level: Level | str, process: str | None) -> bool:
    lv = Level(level)
    if rule.level is not lv:
        return False
    procs = {p.value for p in rule.process}
    return "all" in procs or process is None or process in procs


def _run(rule: RuleRow, ctx: Any, findings: list[Finding], check_fail: list[str], timings: dict) -> None:
    t0 = time.perf_counter()
    try:
        fn = resolve(rule.check)
        out = fn(ctx, rule)
        if out is None:
            raise CheckFail("check returned None")
        findings.extend(out)
    except CheckFail as e:
        findings.extend(e.findings)            # what the other ports / stacks established is kept
        msg = str(e)
        check_fail.append(msg if msg.startswith(f"{rule.id}:") else f"{rule.id}: {msg}")
    except Exception as e:  # noqa: BLE001 - a crashing check is CHECK-FAIL, never a pass
        check_fail.append(f"{rule.id}: {type(e).__name__}: {e}")
    timings[rule.id] = round(time.perf_counter() - t0, 3)


# ASM rules that run part x stub at part level ("local fit", HARNESS_DESIGN §3.3.6:
# "ASM-INT-01 / ASM-CLR-01 / ASM-CONTACT-01 / ASM-COAX-01 on part x stub pairs") -> cadforge.checks.asm function
LOCAL_FIT_RULES = ("ASM-INT-01", "ASM-CONTACT-01", "ASM-CLR-01", "ASM-COAX-01")
_LOCAL_FIT_FN = {"ASM-INT-01": "local_fit_overlap", "ASM-CONTACT-01": "local_fit_contact",
                 "ASM-CLR-01": "local_fit_clearance", "ASM-COAX-01": "local_fit_coax"}


def run_part_checks(ctx: PartContext, rules: dict[str, RuleRow], *, rules_version: str | None = None,
                    only: set[str] | None = None) -> CheckReport:
    """Every part-level rule that applies to the contract's process, plus local fit (LOCAL_FIT_RULES on part x
    stub pairs) when stubs are given. Rule order follows the builder's failure classes
    (CheckReport.first_hard_failure)."""
    findings: list[Finding] = []
    check_fail: list[str] = []
    timings: dict[str, float] = {}
    proc = ctx.contract.process.value
    ctx.cache["rules"] = rules                 # cross-row reads (PART-PORT-01 uses FAST-CLR-01's default series)
    for rid in sorted(rules):
        rule = rules[rid]
        if only is not None and rid not in only:
            continue
        if applies(rule, Level.part, proc):
            _run(rule, ctx, findings, check_fail, timings)
    if ctx.stubs:
        from cadforge.checks import asm as _asm
        for rid in LOCAL_FIT_RULES:
            if rid in rules and (only is None or rid in only):
                t0 = time.perf_counter()
                try:
                    findings.extend(getattr(_asm, _LOCAL_FIT_FN[rid])(ctx, rules[rid]))
                except CheckFail as e:
                    findings.extend(e.findings)
                    check_fail.append(f"{rid}(local fit): {e}")
                except Exception as e:  # noqa: BLE001
                    check_fail.append(f"{rid}(local fit): {type(e).__name__}: {e}")
                timings[rid + ":local"] = round(time.perf_counter() - t0, 3)
    return CheckReport(subject=ctx.contract.part, level=Level.part, findings=findings, check_fail=check_fail,
                       rules_version=rules_version, profile=_profile_label(ctx.profile),
                       meta={"timings_s": timings})


def run_asm_checks(ctx: AsmContext, rules: dict[str, RuleRow], *, rules_version: str | None = None,
                   round: int = 1, only: set[str] | None = None, approved_waivers: list | None = None,
                   node_name: str | None = None) -> AssemblyReport:
    """Every assembly-level rule (A0-A14) on the placed leaf solids. Owner waivers from node.yaml are applied
    (never to ASM-INT-01: the Finding model refuses it). `approved_waivers` is forge's cad_waive ledger
    (params['waivers']): when given, only node.yaml waivers in it (exact rule_id, target, node `node_name`) are
    applied and the others are reported in meta['waivers_ignored'] (SECURITY 1b: node.yaml is writable by model
    stages). None = the owner's own cadforge run: node.yaml waivers are his."""
    findings: list[Finding] = []
    check_fail: list[str] = []
    timings: dict[str, float] = {}
    ctx.cache["rules"] = rules                 # cross-row reads (FAST-LEN-01 needs FAST-ENG-01's minimum)
    for rid in sorted(rules):
        rule = rules[rid]
        if only is not None and rid not in only:
            continue
        if applies(rule, Level.asm, None):
            _run(rule, ctx, findings, check_fail, timings)
    name = node_name or ctx.level_name or ctx.node.project
    findings = _apply_waivers(findings, ctx.node, approved_waivers, name)
    from cadforge.checks import asm as _asm
    meta = {"timings_s": timings, "overlaps": _asm.overlap_table(ctx)}
    _applied, ignored = split_waivers(name, ctx.node.waivers, approved_waivers)
    if ignored:
        meta["waivers_ignored"] = ignored_waiver_notes(name, ignored)
    return AssemblyReport(subject=ctx.level_name or ctx.node.project, findings=findings, check_fail=check_fail,
                          rules_version=rules_version, profile=_profile_label(ctx.profile), round=round,
                          placements={k: [list(map(float, r)) for r in v] for k, v in ctx.placements.items()},
                          pairs_checked=int(ctx.cache.get("pairs_checked", 0)),
                          mesh_checked_pairs=sorted(ctx.cache.get("mesh_checked_pairs", set())),
                          meta=meta)


def run_export_checks(ctx: ExportContext, rules: dict[str, RuleRow], *,
                      rules_version: str | None = None) -> CheckReport:
    findings: list[Finding] = []
    check_fail: list[str] = []
    timings: dict[str, float] = {}
    ctx.cache["rules"] = rules
    for rid in sorted(rules):
        rule = rules[rid]
        if applies(rule, Level.exp, None):
            _run(rule, ctx, findings, check_fail, timings)
    return CheckReport(subject=ctx.asm.level_name or ctx.asm.node.project, level=Level.exp, findings=findings,
                       check_fail=check_fail, rules_version=rules_version,
                       profile=_profile_label(ctx.asm.profile), meta={"timings_s": timings})


def _profile_label(profile: dict | None) -> str | None:
    if not profile:
        return None
    pid = profile.get("id", "unknown")
    return f"{pid} ({'calibrated' if profile.get('calibrated') else 'default'})"


def _apply_waivers(findings: list[Finding], node: NodeSpec, approved: list | None = None,
                   node_name: str | None = None) -> list[Finding]:
    """Mark the findings node.yaml waives. With `approved` (forge's cad_waive ledger) only the node.yaml waivers in
    it count (forge_interfaces.approval.split_waivers: exact rule_id, target, node); None = all (owner's run)."""
    waivers, _ignored = split_waivers(node_name or node.project, node.waivers, approved)
    if not waivers:
        return findings
    out = []
    for f in findings:
        w = next((w for w in waivers if w.rule_id == f.rule and (w.target in ("*", f.target_key)
                                                                  or w.target in f.targets)), None)
        if w is not None and f.rule != "ASM-INT-01":
            f = f.model_copy(update={"waived": True, "waiver_reason": w.reason})
        out.append(f)
    return out
