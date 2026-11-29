"""S2 interface designer (HARNESS_DESIGN §3.3.4 I1-I8, §3.3.8): per node, bottom-up; propose_interfaces until the
validator passes, then finalize_interfaces -> node.yaml + contracts LOCKED (only ChangeOrders may edit them).

Proposal YAML: {node: <node.yaml fields>, contracts: {<part>: <contract fields>}}. Fields the planner already
fixed (project, budget, defaults, parts, children, fixed refs; each part's envelope, function, process, material,
print orientation, features_required, dfma) are filled in from the tree, so the model only adds params, ports,
mates, fasteners, order and insertion axes. A model value that contradicts the tree is overwritten by the tree and
reported in the payload ('tree_overrides'). cadforge.validate.validate_interfaces runs when implemented, else the
lite validator (I1, I2, I6, I7)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from forge_interfaces.cad import Contract, NodeSpec, ProjectTree
from forge_interfaces.findings import ValidationResult
from forge_interfaces.llm import LLMClient
from forge_interfaces.yamlio import dump_model

from cadforge.loop.engines import lookup_standard
from cadforge.loop.planner import parse_yaml, schema_errors
from cadforge.loop.prompts import SCHEMA_HINT_INTERFACES, interface_designer_system
from cadforge.loop.toolloop import run_tool_loop
from cadforge.loop.tools import interface_designer_tools
from cadforge.loop.validate_lite import IFACE_NOT_EVALUATED, validate_interfaces_lite


class InterfacesFailed(RuntimeError):
    def __init__(self, outcome: "InterfaceOutcome"):
        super().__init__(f"interfaces for {outcome.node} not finalized ({outcome.stop_reason})")
        self.outcome = outcome


@dataclass
class InterfaceOutcome:
    node: str
    spec: NodeSpec | None
    contracts: dict[str, Contract]
    ok: bool
    validator: str = "lite"
    proposals: int = 0
    turns: int = 0
    stop_reason: str | None = None
    notes: list[str] = field(default_factory=list)


def _parent_budget(tree: ProjectTree, node: str):
    for n, tn in tree.nodes.items():
        if node in tn.budgets and node in tn.members:
            return {"envelope": dump_model(tn.budgets[node])}
    return None


def merge_with_tree(tree: ProjectTree, node: str, data: dict) -> tuple[dict, dict, list[str]]:
    tn = tree.nodes[node]
    overrides: list[str] = []
    nd = dict(data.get("node") or {})
    fixed = {
        "project": tree.project.replace("-", "_"),
        "defaults": dump_model(tree.defaults),
        "parts": [m for m in tn.members if m in tree.parts],
        "children": [m for m in tn.members if m in tree.nodes],
    }
    b = _parent_budget(tree, node)
    if b:
        fixed["budget"] = b
    for k, v in fixed.items():
        if k in nd and nd[k] != v:
            overrides.append(f"node.{k}")
        nd[k] = v
    refs = {m: tree.fixed_refs[m] for m in tn.members if m in tree.fixed_refs}
    nd_refs = dict(nd.get("fixed_refs") or {})
    for m, ref in refs.items():
        nd_refs.setdefault(m, {"ref": ref})
    if nd_refs:
        nd["fixed_refs"] = nd_refs
    asm = dict(nd.get("assembly") or {})
    asm.setdefault("ground", tn.ground)
    if asm["ground"] != tn.ground:
        overrides.append("assembly.ground")
        asm["ground"] = tn.ground
    if tn.nested and not asm.get("nested"):
        asm["nested"] = [dump_model(x) for x in tn.nested]
    nd["assembly"] = asm
    cons = {}
    for p in fixed["parts"]:
        tp = tree.parts[p]
        c = dict((data.get("contracts") or {}).get(p) or {})
        base = {"part": p, "process": tp.process.value, "material": tp.material,
                "print_orientation": dump_model(tp.print_orientation), "envelope": dump_model(tp.envelope),
                "function": tp.function, "features_required": [dump_model(f) for f in tp.features_required],
                "dfma": dump_model(tp.dfma)}
        for k, v in base.items():
            if k in c and c[k] != v and k not in ("function",):
                overrides.append(f"contracts.{p}.{k}")
            c[k] = v
        cons[p] = c
    return nd, cons, overrides


def validate_interfaces(spec: NodeSpec, contracts: dict[str, Contract]) -> tuple[ValidationResult, str]:
    try:
        from cadforge.validate import validate_interfaces as core
        return core(spec, contracts), "core"
    except NotImplementedError:
        return validate_interfaces_lite(spec, contracts), "lite"


def design(tree: ProjectTree, node: str, llm: LLMClient, model: str, *, max_proposals: int = 8,
           max_turns: int = 16, wall_s: float = 25 * 60, temperature: float = 0.3, log_path: Path | None = None,
           max_tokens: int = 8192, policy=None) -> InterfaceOutcome:
    st: dict = {"last": None, "last_ok": False, "validator": "lite", "final": None, "proposals": 0}

    def propose(args: dict):
        if args.get("node") not in (None, node):
            return {"error": f"this session designs node {node!r} only"}, False
        if st["proposals"] >= max_proposals:
            return {"error": f"proposal budget ({max_proposals}) used; finalize_interfaces if the last one "
                             f"validated"}, False
        st["proposals"] += 1
        data, err = parse_yaml(args.get("yaml"))
        if err or not isinstance(data, dict):
            st["last_ok"] = False
            return {"ok": False, "errors": [{"rule": "PLAN-SCHEMA-01", "where": "yaml",
                                             "msg": err or "yaml must be a mapping {node, contracts}",
                                             "hint": None}], "warnings": []}, False
        nd, cons, overrides = merge_with_tree(tree, node, data)
        errors = []
        spec = None
        try:
            spec = NodeSpec.model_validate(nd)
        except ValidationError as e:
            errors += [{**r, "where": "node." + r["where"]} for r in schema_errors(e)]
        contracts = {}
        for p, c in cons.items():
            try:
                contracts[p] = Contract.model_validate(c)
            except ValidationError as e:
                errors += [{**r, "where": f"contracts.{p}." + r["where"]} for r in schema_errors(e, 5)]
        if errors or spec is None:
            st["last_ok"] = False
            return {"ok": False, "errors": errors[:12], "warnings": [], "tree_overrides": overrides}, False
        v, which = validate_interfaces(spec, contracts)
        st.update(last=(spec, contracts), last_ok=v.ok, validator=which)
        payload = v.to_tool_payload()
        payload["tree_overrides"] = overrides
        if which == "lite":
            payload["not_evaluated"] = IFACE_NOT_EVALUATED
        return payload, False

    def finalize(args: dict):
        if args.get("node") not in (None, node):
            return {"error": f"this session finalizes node {node!r} only"}, False
        if st["last"] is None or not st["last_ok"]:
            return {"error": "finalize_interfaces rejected: the last propose_interfaces did not validate"}, False
        spec, contracts = st["last"]
        st["final"] = (spec.model_copy(update={"locked": True}), contracts)
        return {"ok": True, "locked": True}, True

    tn = tree.nodes[node]
    view = {"node": node, "ground": tn.ground, "members": tn.members,
            "adjacencies": [dump_model(a) for a in tn.adjacencies],
            "budgets": {k: dump_model(v) for k, v in tn.budgets.items()},
            "parts": {p: dump_model(tree.parts[p]) for p in tn.members if p in tree.parts},
            "fixed_refs": {m: tree.fixed_refs[m] for m in tn.members if m in tree.fixed_refs}}
    user = ("Node to design:\n" + json.dumps(view, separators=(",", ":")) + "\n\n" + SCHEMA_HINT_INTERFACES
            + "\nFields already fixed by the plan (envelope, process, ...) are filled in by the harness.")
    res = run_tool_loop(llm, interface_designer_system(), user, interface_designer_tools(),
                        {"propose_interfaces": propose, "finalize_interfaces": finalize,
                         "lookup_standard": lambda a: (lookup_standard(str(a.get("table")), str(a.get("key"))), False),
                         "engcalc": lambda a: ({"error": "engcalc unavailable in Phase 1"}, False)},
                        model=model, temperature=temperature, max_turns=max_turns, wall_s=wall_s,
                        budget_tool="propose_interfaces", budget_n=max_proposals + 2, log_path=log_path,
                        max_tokens=max_tokens, policy=policy)
    if st["final"] is None:
        return InterfaceOutcome(node, None, {}, False, st["validator"], st["proposals"], res.turns, res.stop_reason)
    spec, contracts = st["final"]
    return InterfaceOutcome(node, spec, contracts, True, st["validator"], st["proposals"], res.turns,
                            res.stop_reason)


def run_interface_designer(tree: ProjectTree, node: str, llm: LLMClient,
                           model: str, **kw) -> tuple[NodeSpec, dict[str, Contract]]:
    out = design(tree, node, llm, model, **kw)
    if out.spec is None:
        raise InterfacesFailed(out)
    return out.spec, out.contracts
