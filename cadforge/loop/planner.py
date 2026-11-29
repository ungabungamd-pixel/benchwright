"""S1 planner (HARNESS_DESIGN §3.3.2, §3.3.3, §3.3.8): propose_tree until cadforge.validate.validate_tree accepts,
then finalize_tree. Budget: <= 8 proposals, 25 min (§3.3.9).

While cadforge.validate is a stub, the lite validator (validate_lite) runs instead and PlanOutcome.validator says
'lite'. finalize_tree is rejected unless the LAST proposal validated."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from forge_interfaces.cad import DesignBrief, ProjectTree
from forge_interfaces.findings import ValidationResult
from forge_interfaces.llm import LLMClient
from forge_interfaces.yamlio import dump_model

from cadforge.loop import subset
from cadforge.loop.engines import lookup_standard
from cadforge.loop.prompts import SCHEMA_HINT_TREE, planner_system
from cadforge.loop.toolloop import run_tool_loop
from cadforge.loop.tools import planner_tools
from cadforge.loop.validate_lite import TREE_NOT_EVALUATED, validate_tree_lite


class PlannerFailed(RuntimeError):
    def __init__(self, outcome: "PlanOutcome"):
        super().__init__(f"planner did not finalize a validated tree ({outcome.stop_reason})")
        self.outcome = outcome


@dataclass
class PlanOutcome:
    tree: ProjectTree | None
    ok: bool
    validator: str
    proposals: int = 0
    turns: int = 0
    last_payload: dict | None = None
    stop_reason: str | None = None
    rationale: str = ""
    notes: list[str] = field(default_factory=list)


def schema_errors(e: ValidationError, limit: int = 10) -> list[dict]:
    rows = []
    for err in e.errors()[:limit]:
        rows.append({"rule": "PLAN-SCHEMA-01", "where": ".".join(str(x) for x in err["loc"]),
                     "msg": err["msg"][:200], "hint": None})
    return rows


def parse_yaml(text: str) -> tuple[object | None, str | None]:
    if not isinstance(text, str) or not text.strip():
        return None, "empty yaml"
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    try:
        return yaml.safe_load(t), None
    except yaml.YAMLError as e:
        return None, f"YAML parse error: {str(e)[:300]}"


def validate_tree(tree: ProjectTree, profile: dict | None, known_refs: set[str] | None) -> tuple[ValidationResult,
                                                                                                 str]:
    try:
        from cadforge.validate import validate_tree as core
        return core(tree, profile or {}, known_refs or set()), "core"
    except NotImplementedError:
        return validate_tree_lite(tree, profile, known_refs), "lite"


def library(query: str) -> dict:
    """Catalog entries (cadforge/catalog/*.yaml, CAD_RULES §12.6). Empty until the catalog is built (P0)."""
    from cadforge.tables import CATALOG_DIR
    items = []
    for p in sorted(Path(CATALOG_DIR).glob("*.yaml")):
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            continue
        for k, v in (data.items() if isinstance(data, dict) else []):
            if query.lower() in k.lower() or query.lower() in json.dumps(v).lower():
                items.append({"id": k, **(v if isinstance(v, dict) else {"value": v})})
    return {"items": items[:20], "note": None if items else "catalog is empty in Phase 1 (CAD_RULES §12.6 not built)"}


def plan(brief: DesignBrief, llm: LLMClient, model: str, *, max_proposals: int = 8, max_turns: int = 16,
         wall_s: float = 25 * 60, temperature: float = 0.3, known_refs: set[str] | None = None,
         profile: dict | None = None, log_path: Path | None = None, max_tokens: int = 8192,
         policy=None) -> PlanOutcome:
    prof = profile or subset.profile()
    st = {"last": None, "last_ok": False, "validator": "lite", "tree": None, "proposals": 0, "rationale": ""}

    def propose(args: dict):
        if st["proposals"] >= max_proposals:
            return {"error": f"proposal budget ({max_proposals}) used; call finalize_tree if the last proposal "
                             f"validated"}, False
        st["proposals"] += 1
        data, err = parse_yaml(args.get("yaml"))
        if err:
            st["last_ok"] = False
            return {"ok": False, "errors": [{"rule": "PLAN-SCHEMA-01", "where": "yaml", "msg": err, "hint": None}],
                    "warnings": []}, False
        try:
            tree = ProjectTree.model_validate(data)
        except ValidationError as e:
            st["last_ok"] = False
            return {"ok": False, "errors": schema_errors(e), "warnings": []}, False
        v, which = validate_tree(tree, prof, known_refs)
        st.update(last=tree, last_ok=v.ok, validator=which)
        payload = v.to_tool_payload()
        if which == "lite":
            payload["not_evaluated"] = TREE_NOT_EVALUATED
        return payload, False

    def finalize(args: dict):
        if st["last"] is None or not st["last_ok"]:
            return {"error": "finalize_tree rejected: the last propose_tree did not validate (ok=false)"}, False
        st["tree"] = st["last"]
        st["rationale"] = str(args.get("rationale", ""))[:1000]
        return {"ok": True}, True

    user = ("DesignBrief:\n" + json.dumps(dump_model(brief), separators=(",", ":")) + "\n\n" + SCHEMA_HINT_TREE
            + f"\nPrinter build volume: {prof.get('build_volume')} mm.")
    res = run_tool_loop(llm, planner_system(), user, planner_tools(),
                        {"propose_tree": propose, "finalize_tree": finalize,
                         "lookup_standard": lambda a: (lookup_standard(str(a.get("table")), str(a.get("key"))), False),
                         "list_library": lambda a: (library(str(a.get("query", ""))), False)},
                        model=model, temperature=temperature, max_turns=max_turns, wall_s=wall_s,
                        budget_tool="propose_tree", budget_n=max_proposals + 2, log_path=log_path, max_tokens=max_tokens,
                        policy=policy)
    tree = st["tree"]
    if tree is not None and st["rationale"] and not tree.rationale:
        tree = tree.model_copy(update={"rationale": st["rationale"]})
    return PlanOutcome(tree=tree, ok=tree is not None, validator=st["validator"], proposals=st["proposals"],
                       turns=res.turns, stop_reason=res.stop_reason, rationale=st["rationale"])


def run_planner(brief: DesignBrief, llm: LLMClient, model: str, **kw) -> ProjectTree:
    out = plan(brief, llm, model, **kw)
    if out.tree is None:
        raise PlannerFailed(out)
    return out.tree
