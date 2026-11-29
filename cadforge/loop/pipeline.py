"""The CAD job as stage functions (HARNESS_DESIGN §3.3.2). forge.lanes.cad turns each stage into one forge
StepRecord (fn = 'cadforge.loop.pipeline.run_stage', name = stage); a stage reads and writes only project files
(ProjectLayout), so a crashed job resumes at the first stage that is not done.

Stage -> model role (resolved to a model id by forge config; None = CPU step):
s0 intake resident | s1/s2 cad_planner | s3 cad_builder ladder | s4/s5 cad_integrator | s6 export CPU |
s7 look resident (mmproj) | s8 report resident.

Checkpoint: projects/<p>/pipeline/state.json (atomic writes) holds each stage's state and output, every part's
builder outcome and every node's integrator outcome. run_pipeline() skips done stages; inside s3 it skips parts
that already have an outcome (finished parts are never rebuilt: gate S4 semantics); a part interrupted mid-loop
is restarted with its history kept (build numbers continue after the last history entry).

Terminal results (never 'clean' unless the engine is complete AND every node froze clean AND S6's export passed its
own re-verification - A15 EXP-STEP-01 and A16 EXP-FCSTD-01, read from the export's export_checks.json):
  clean | clean-no-fcstd | needs_owner (lettered options) | failed | paused_backend (backend down; resumable).

Every LLM loop gets a TurnPolicy whose health probe is the client's healthy() when it has one (OllamaClient:
GET /api/tags), so a connection refused waits for the backend (every poll_s, up to poll_max_s) before the retry."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from forge_interfaces.cad import DesignBrief, NodeStatus, PartStatus
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.llm import LLMClient
from forge_interfaces.yamlio import dump_model, load_model, save_model

from cadforge.loop import acceptance
from cadforge.loop import project as prj
from cadforge.loop.builder import BuilderBudget, ModelLadder, run_builder
from cadforge.loop.engines import AssemblyEngine, PartEngine, select_engines
from cadforge.loop.integrator import owner_options, run_integrator
from cadforge.loop.llm import BackendDown, StepFailed
from cadforge.loop.turns import TurnPolicy

STAGES = ("s0_intake", "s1_plan", "s2_interfaces", "s3_parts", "s4_integrate", "s5_root", "s6_export",
          "s7_look", "s8_report")

STAGE_ROLE: dict[str, str | None] = {
    "s0_intake": "resident", "s1_plan": "cad_planner", "s2_interfaces": "cad_planner", "s3_parts": "cad_builder",
    "s4_integrate": "cad_integrator", "s5_root": "cad_integrator", "s6_export": None, "s7_look": "resident",
    "s8_report": "resident",
}

EXPORT_FORMATS = ["step", "fcstd", "bom", "png", "svg", "stl", "3mf"]


def default_models(host: str | None = None) -> dict[str, str]:
    """Role -> model id. Benchwright: from the machine profile (BENCHWRIGHT_PROFILE, default strix-halo-128gb):
    resident = the general model, the planner and integrator = the mechanical model, the builder (writes CadQuery)
    = the coding model. `host` names a profile explicitly."""
    try:
        from benchwright.config import load_profile
        prof = load_profile(host)
        return {"resident": prof.model_for("general"), "cad_planner": prof.model_for("mechanical"),
                "cad_builder": prof.model_for("coding"), "cad_integrator": prof.model_for("mechanical"),
                "vision": prof.model_for("vision")}
    except Exception:   # noqa: BLE001 - no benchwright install / no profile: the small default everywhere
        return {"resident": "Qwen3.5-4B-GGUF", "cad_planner": "Qwen3.5-4B-GGUF", "cad_builder": "Qwen3.5-4B-GGUF",
                "cad_integrator": "Qwen3.5-4B-GGUF", "vision": "Qwen3.5-4B-GGUF"}


# --------------------------------------------------------------------------------------------- state
def state_path(layout: ProjectLayout) -> Path:
    return layout.root / "pipeline" / "state.json"


def load_state(layout: ProjectLayout) -> dict:
    st = prj.read_json(state_path(layout))
    if not st:
        st = {"stages": {}, "parts": {}, "nodes": {}, "status": "running", "options": [], "warnings": [],
              "created": time.time()}
    return st


def save_state(layout: ProjectLayout, st: dict) -> None:
    st["updated"] = time.time()
    prj.write_json(state_path(layout), st)


def mark(layout: ProjectLayout, stage: str, state: str, output: dict | None = None, error: str | None = None) -> None:
    st = load_state(layout)
    rec = st["stages"].setdefault(stage, {"attempts": 0})
    rec["state"] = state
    if state == "running":
        rec["attempts"] = rec.get("attempts", 0) + 1
        rec["started"] = time.time()
    else:
        rec["ended"] = time.time()
    if output is not None:
        rec["output"] = output
    if error is not None:
        rec["error"] = error[:2000]
    save_state(layout, st)


def stage_done(layout: ProjectLayout, stage: str) -> bool:
    return load_state(layout)["stages"].get(stage, {}).get("state") in ("done", "skipped")


# --------------------------------------------------------------------------------------------- config
@dataclass
class PipelineConfig:
    models: dict[str, str] = field(default_factory=default_models)
    engine: str = "auto"
    builder_budget: BuilderBudget = BuilderBudget()
    ladder: ModelLadder | None = None              # None = ModelLadder.single(models['cad_builder'])
    integrator_rounds: int = 6
    integrator_round_turns: int = 8
    integrator_model_high: str | None = None
    max_tokens: int = 8192
    ask_questions: bool = True                     # S0 open questions -> needs_owner
    lang: str = "en"
    report_llm: bool = True
    poll_s: float = 5.0                            # §3.0 connection refused: health poll interval ...
    poll_max_s: float = 300.0                      # ... for up to this long, then one retry, then paused_backend
    # forge's owner-approved cad_waive ledger (params['waivers']): the ONLY node.yaml waivers the assembly engine
    # applies, every round (SECURITY 1b). None = no 'waivers' key: the owner runs cadforge himself.
    approved_waivers: list | None = None

    @classmethod
    def from_params(cls, params: dict) -> "PipelineConfig":
        c = cls()
        if "waivers" in params:                    # forge always sends it; anything but a list approves nothing
            w = params["waivers"]
            c.approved_waivers = [x for x in w if isinstance(x, dict)] if isinstance(w, list) else []
        if params.get("models"):
            c.models = {**c.models, **params["models"]}
        for k in ("engine", "integrator_rounds", "integrator_round_turns", "integrator_model_high", "max_tokens",
                  "ask_questions", "lang", "report_llm", "poll_s", "poll_max_s"):
            if k in params:
                setattr(c, k, params[k])
        if params.get("builder_budget"):
            c.builder_budget = BuilderBudget(**params["builder_budget"])
        return c


@dataclass
class Ctx:
    layout: ProjectLayout
    llm: LLMClient | None
    cfg: PipelineConfig
    part_engine: PartEngine
    asm_engine: AssemblyEngine
    params: dict

    @property
    def ladder(self) -> ModelLadder:
        return self.cfg.ladder or ModelLadder.single(self.cfg.models["cad_builder"])

    def policy(self, max_tokens: int | None = None) -> TurnPolicy:
        """The §3.0 retry policy for one loop: the client's health probe (None = no probe: forge's StepLLM waits out
        a backend restart itself) and this config's poll interval / window."""
        return TurnPolicy(max_tokens=max_tokens or self.cfg.max_tokens, health=getattr(self.llm, "healthy", None),
                          poll_s=float(self.cfg.poll_s), poll_max_s=float(self.cfg.poll_max_s))


def make_ctx(layout: ProjectLayout, llm: LLMClient | None, params: dict | None = None,
             engines: tuple[PartEngine, AssemblyEngine] | None = None) -> Ctx:
    params = dict(params or {})
    cfg = params.pop("_config", None) or PipelineConfig.from_params(params)
    pe, ae = engines or select_engines(cfg.engine)
    approved = cfg.approved_waivers
    if approved is None and "waivers" in params:       # a _config built without the ledger: params still has it
        approved = PipelineConfig.from_params({"waivers": params["waivers"]}).approved_waivers
    if approved is not None and hasattr(ae, "approved_waivers"):
        ae.approved_waivers = list(approved)         # every assemble / freeze / export / validate of the stage
    return Ctx(layout, llm, cfg, pe, ae, params)


# --------------------------------------------------------------------------------------------- helpers
def next_history_index(layout: ProjectLayout, part: str) -> int:
    d = layout.part_dir(part) / "history"
    if not d.is_dir():
        return 0
    return max((int(p.name) for p in d.iterdir() if p.name.isdigit()), default=0)


def _instance_of(layout: ProjectLayout, part: str) -> str | None:
    c = prj.load_contract(layout, part)
    return c.meta.get("instance_of")


def all_parts(layout: ProjectLayout) -> list[str]:
    out: list[str] = []
    for n in prj.post_order(layout):
        for p in prj.load_node(layout, n).parts:
            if p not in out:
                out.append(p)
    return out


def root_node(layout: ProjectLayout) -> str:
    order = prj.post_order(layout)
    if not order:
        raise FileNotFoundError(f"no nodes under {layout.root / 'nodes'}")
    return order[-1]


def _require_llm(ctx: Ctx, stage: str) -> LLMClient:
    if ctx.llm is None:
        raise RuntimeError(f"stage {stage} needs an LLM client")
    return ctx.llm


def build_part(ctx: Ctx, part: str, instruction: str | None = None) -> dict:
    """Builder loop for one part (instances reuse their prototype); records the outcome in the state file. The
    prototype's current solid is mirrored to its instances (the core scene loader reads parts/<p>/part.brep and
    never resolves instance_of)."""
    layout = ctx.layout
    proto = _instance_of(layout, part)
    if proto:
        acceptance.sync_instances(layout, proto)
        st = load_state(layout)
        rec = {"status": st["parts"].get(proto, {}).get("status", "pending"), "instance_of": proto}
        st["parts"][part] = rec
        save_state(layout, st)
        return rec
    off = next_history_index(layout, part)
    out = run_builder(layout, part, _require_llm(ctx, "s3_parts"), ctx.ladder, ctx.cfg.builder_budget,
                      engine=ctx.part_engine, instruction=instruction, max_tokens=ctx.cfg.max_tokens,
                      history_offset=off, turn_policy=ctx.policy())
    acceptance.sync_instances(layout, part)
    rec = {"status": out.status.value, "builds": out.builds, "turns": out.turns, "wall_s": out.wall_s,
           "accepted_build": out.accepted_build, "engine": out.engine, "complete": out.complete,
           "best_build": out.best.build if out.best else None,
           "best_errors": len(out.best.errors) + len(out.best.check_fail) if out.best else None,
           "contract_issue": out.contract_issue, "notes": out.notes[-5:]}
    st = load_state(layout)
    st["parts"][part] = rec
    for other, r in st["parts"].items():                 # instances follow their prototype
        if r.get("instance_of") == part:
            r["status"] = rec["status"]
    save_state(layout, st)
    return rec


def _set_part_status(layout: ProjectLayout, part: str, **upd) -> None:
    st = load_state(layout)
    st["parts"].setdefault(part, {}).update(upd)
    for r in st["parts"].values():                      # instances follow their prototype
        if r.get("instance_of") == part and "status" in upd:
            r["status"] = upd["status"]
    save_state(layout, st)


def make_rebuild(ctx: Ctx):
    """Integrator re-trigger (instances rebuild through their prototype): deterministic re-run of the last body.py
    with the new params first (no LLM); only if that is not clean does the builder loop run again with the
    integrator's instruction. Whatever happens, the prototype's acceptance is retired first and its solid is
    mirrored to its instances afterwards."""
    def rebuild(part: str, instruction: str | None) -> PartStatus:
        layout = ctx.layout
        target = _instance_of(layout, part) or part
        acceptance.retire(layout, target)
        body = layout.body(target)
        if body.is_file() and instruction is None:
            n = next_history_index(layout, target) + 1
            rep = ctx.part_engine.build(layout, target, body.read_text(encoding="utf-8"), n)
            if rep.is_clean:
                acceptance.accept_build(layout, target, rep, ctx.part_engine.name, bool(ctx.part_engine.complete),
                                        "deterministic re-run")
                _set_part_status(layout, target, status="accepted", accepted_build=n,
                                 complete=bool(ctx.part_engine.complete))
                return PartStatus.accepted
            acceptance.sync_instances(layout, target)
        if ctx.llm is None:
            _set_part_status(layout, target, status="needs_integrator")
            return PartStatus.needs_integrator
        return PartStatus(build_part(ctx, target, instruction or "the contract changed; rebuild")["status"])
    return rebuild


def sync_part_states(layout: ProjectLayout, parts: list[str]) -> dict[str, str]:
    """After an integrator run (ChangeOrders, rebuilds, an escalation restore) the FILES say which parts are
    accepted; bring state.json's part records in line with acceptance.verify. Returns {part: new status}."""
    changed: dict[str, str] = {}
    st = load_state(layout)
    for p in parts:
        r = st["parts"].get(p)
        if r is None or r.get("instance_of"):
            continue
        rec, _why = acceptance.verify(layout, p)
        if rec and r.get("status") != "accepted":
            r.update(status="accepted", accepted_build=rec.get("build"), complete=bool(rec.get("complete")))
            changed[p] = "accepted"
        elif not rec and r.get("status") == "accepted":
            r["status"] = "needs_integrator"
            changed[p] = "needs_integrator"
    for p, r in st["parts"].items():
        if r.get("instance_of") and r["instance_of"] in st["parts"]:
            r["status"] = st["parts"][r["instance_of"]].get("status", r.get("status"))
    save_state(layout, st)
    return changed


# --------------------------------------------------------------------------------------------- stages
def _s0(ctx: Ctx) -> dict:
    from cadforge.loop.intake import run_intake
    layout = ctx.layout
    if layout.brief.is_file():
        brief = load_model(layout.brief, DesignBrief)
        return {"brief": "existing", "name": brief.name, "open_questions": brief.open_questions}
    from cadforge.loop.intake import IntakeFailed
    req = ctx.params.get("request")
    if not req:
        raise ValueError("s0_intake needs params['request'] (or an existing brief.json)")
    try:
        brief = run_intake(req, _require_llm(ctx, "s0_intake"), ctx.cfg.models["resident"],
                           policy=ctx.policy(2048))
    except IntakeFailed as e:
        return {"brief": None, "error": str(e)[:500], "terminal": "needs_owner",
                "options": ["A) Rephrase the request with the main dimensions, parts and material (recommended)",
                            "B) Provide brief.json yourself",
                            "C) Retry the intake with a stronger model"]}
    save_model(layout.brief, brief)
    out = {"brief": "new", "name": brief.name, "open_questions": brief.open_questions}
    if brief.open_questions and ctx.cfg.ask_questions:
        out["terminal"] = "needs_owner"
        out["options"] = [f"{chr(65 + i)}) Answer: {q}" for i, q in enumerate(brief.open_questions[:3])]
    return out


def _s1(ctx: Ctx) -> dict:
    from cadforge.loop.planner import plan
    layout = ctx.layout
    brief = load_model(layout.brief, DesignBrief)
    out = plan(brief, _require_llm(ctx, "s1_plan"), ctx.cfg.models["cad_planner"], max_tokens=ctx.cfg.max_tokens,
               log_path=layout.root / "pipeline" / "planner_log.jsonl", policy=ctx.policy())
    res = {"ok": out.ok, "validator": out.validator, "proposals": out.proposals, "turns": out.turns,
           "stop_reason": out.stop_reason}
    if out.tree is None:
        res["terminal"] = "needs_owner"
        res["options"] = ["A) Rephrase the request with the main dimensions and parts (recommended)",
                          "B) Provide project.yaml yourself", "C) Retry planning with a stronger planner model"]
        return res
    save_model(layout.project_yaml, out.tree)
    return res


def _s2(ctx: Ctx) -> dict:
    from cadforge.loop.interface_designer import design
    layout = ctx.layout
    tree = prj.load_tree(layout)
    order: list[str] = []

    def visit(n: str) -> None:
        for m in tree.nodes[n].members:
            if m in tree.nodes and m not in order:
                visit(m)
        if n not in order:
            order.append(n)
    visit(tree.root)
    res: dict[str, Any] = {"nodes": {}}
    for n in order:
        if layout.node_yaml(n).is_file() and prj.load_node(layout, n).locked:
            res["nodes"][n] = {"ok": True, "existing": True}
            continue
        out = design(tree, n, _require_llm(ctx, "s2_interfaces"), ctx.cfg.models["cad_planner"],
                     max_tokens=ctx.cfg.max_tokens, log_path=layout.root / "pipeline" / f"interfaces_{n}.jsonl",
                     policy=ctx.policy())
        res["nodes"][n] = {"ok": out.ok, "validator": out.validator, "proposals": out.proposals,
                           "turns": out.turns, "stop_reason": out.stop_reason}
        if out.spec is None:
            res["terminal"] = "needs_owner"
            res["options"] = [f"A) Retry the interfaces of {n} with a stronger model (recommended)",
                              f"B) Provide nodes/{n}/node.yaml and the part contracts yourself",
                              "C) Re-plan the project with fewer parts"]
            return res
        prj.save_node(layout, n, out.spec)
        for c in out.contracts.values():
            prj.save_contract(layout, c)
    return res


def _s3(ctx: Ctx) -> dict:
    layout = ctx.layout
    done = {}
    for p in all_parts(layout):
        st = load_state(layout)
        rec = st["parts"].get(p)
        if rec and rec.get("status") in ("accepted", "needs_integrator", "contract_issue") and \
                not _instance_of(layout, p):
            done[p] = {**rec, "resumed": True}
            continue
        if _instance_of(layout, p):
            continue
        done[p] = build_part(ctx, p)
    for p in all_parts(layout):                          # instances after their prototypes
        if _instance_of(layout, p):
            done[p] = build_part(ctx, p)
    return {"parts": {p: r.get("status") for p, r in done.items()},
            "accepted": sum(1 for r in done.values() if r.get("status") == "accepted")}


def _integrate(ctx: Ctx, nodes: list[str], stage: str) -> dict:
    layout = ctx.layout
    res: dict[str, Any] = {"nodes": {}}
    for n in nodes:
        st = load_state(layout)
        prev = st["nodes"].get(n)
        if prev and prev.get("status") in ("frozen", "clean"):
            res["nodes"][n] = {**prev, "resumed": True}
            continue
        out = run_integrator(layout, n, _require_llm(ctx, stage), ctx.cfg.models["cad_integrator"],
                             ctx.cfg.integrator_rounds, engine=ctx.asm_engine, rebuild=make_rebuild(ctx),
                             model_high=ctx.cfg.integrator_model_high, round_turns=ctx.cfg.integrator_round_turns,
                             max_tokens=ctx.cfg.max_tokens, turn_policy=ctx.policy())
        synced = sync_part_states(layout, prj.load_node(layout, n).parts)
        rec = {"status": out.status.value, "rounds": out.rounds, "turns": out.turns, "options": out.options,
               "summary": out.summary, "failing": out.failing, "engine": out.engine, "complete": out.complete,
               "notes": out.notes, "n_errors": len(out.report.errors) if out.report else None,
               "check_fail": out.report.check_fail if out.report else [], "part_status_synced": synced}
        st = load_state(layout)
        st["nodes"][n] = rec
        save_state(layout, st)
        res["nodes"][n] = rec
        if out.status is NodeStatus.needs_owner:
            res["terminal"] = "needs_owner"
            res["options"] = out.options
            return res
    return res


def _s4(ctx: Ctx) -> dict:
    order = prj.post_order(ctx.layout)
    return _integrate(ctx, order[:-1], "s4_integrate")


def _s5(ctx: Ctx) -> dict:
    return _integrate(ctx, [root_node(ctx.layout)], "s5_root")


def export_options(status: str | None, blocking: list[dict], check_fail: list[str], error: str | None) -> list[str]:
    if status is None and not blocking and not check_fail and not error:
        return ["A) Re-run the export with the full core engine: A15/A16 were not evaluated (recommended)",
                "B) Use the exported STEP as is (owner decision; the job stays not clean)",
                "C) Re-plan the root node and rebuild it"]
    f = blocking[0] if blocking else None
    what = (f"{f['rule']}: {f['msg'][:140]}" if f else (check_fail[0][:140] if check_fail else
                                                        (error or f"export status {status}")[:160]))
    return [f"A) Check out/export_checks.json ({what}) and re-run the export (recommended)",
            "B) Use the exported files without the A15/A16 re-verification (owner decision; the job stays not clean)",
            "C) Re-plan the root node and rebuild it"]


def _s6(ctx: Ctx) -> dict:
    """Export + re-verify (§3.3.2 S6: exits only when A15 and A16 pass; clean-no-fcstd still needs A15). The
    verdict comes from the engine's export report (export_checks.json), never from which files exist."""
    layout = ctx.layout
    root = root_node(layout)
    st = load_state(layout)
    if st["nodes"].get(root, {}).get("status") not in ("frozen", "clean"):
        return {"skipped": "root not clean"}
    try:
        res = ctx.asm_engine.export(layout, root, EXPORT_FORMATS) or {}
    except Exception as e:   # noqa: BLE001 - an export crash ends the job failed, it never leaves s6 running
        return {"written": {}, "export_status": None, "terminal": "failed",
                "error": f"export raised {type(e).__name__}: {e}"[:500]}
    written = res.get("written") or {}
    status = res.get("status")
    blocking = list(res.get("blocking") or [])
    cf = list(res.get("check_fail") or [])
    out: dict[str, Any] = {"written": written, "unsupported": res.get("unsupported", []), "export_status": status,
                           "export_blocking": blocking[:10], "export_check_fail": cf[:5],
                           "export_warnings": list(res.get("warnings") or [])[:6]}
    if "step" not in written:
        out["terminal"] = "failed"
        out["error"] = res.get("error") or "assembly STEP was not written"
    elif status not in ("clean", "clean-no-fcstd") or blocking or cf:
        out["terminal"] = "needs_owner"
        out["error"] = res.get("error") or (f"export re-verification: status {status}, {len(blocking)} blocking "
                                            f"finding(s), {len(cf)} CHECK-FAIL")
        out["options"] = export_options(status, blocking, cf, res.get("error"))
    elif status == "clean-no-fcstd" or "fcstd" not in written:
        out["export_result"] = out["result_status"] = "clean-no-fcstd"     # forge reads result_status
    else:
        out["export_result"] = "clean"
    return out


def _s7(ctx: Ctx) -> dict:
    return {"skipped": "visual review skipped (no renders / vision model in Phase 1)"}


def clean_verdict(layout: ProjectLayout, ctx: Ctx) -> tuple[str | None, list[str]]:
    """'clean' | 'clean-no-fcstd' only if the engines are complete, the root froze clean on a complete engine AND
    S6 passed its re-verification; else (None, options for needs_owner)."""
    root = root_node(layout)
    st = load_state(layout)
    rec = st["nodes"].get(root, {})
    complete = bool(ctx.part_engine.complete and ctx.asm_engine.complete and rec.get("complete"))
    if not (rec.get("status") == "frozen" and complete):
        return None, owner_options(None, [], complete)
    s6 = st["stages"].get("s6_export", {})
    o = s6.get("output") or {}
    if s6.get("state") != "done" or o.get("terminal") or o.get("export_result") not in ("clean", "clean-no-fcstd"):
        return None, export_options(o.get("export_status"), o.get("export_blocking") or [],
                                    o.get("export_check_fail") or [], o.get("error") or "S6 export did not pass")
    return o["export_result"], []


def job_json(layout: ProjectLayout, status: str) -> dict:
    st = load_state(layout)
    parts = st.get("parts", {})
    nodes = st.get("nodes", {})
    complete = bool(nodes) and all(v.get("complete") for v in nodes.values())
    engine = next((v.get("engine") for v in nodes.values() if v.get("engine")), None) or \
        next((v.get("engine") for v in parts.values() if v.get("engine")), None)
    files = []
    for s in st["stages"].values():
        files += list(((s.get("output") or {}).get("written") or {}).values())
    return {"project": layout.root.name, "status": status, "engine": engine, "engine_complete": complete,
            "parts": {p: {"status": r.get("status"), "builds": r.get("builds")} for p, r in parts.items()},
            "nodes": {n: {"status": r.get("status"), "rounds": r.get("rounds")} for n, r in nodes.items()},
            "numbers": {"parts": len(parts), "accepted": sum(1 for r in parts.values()
                                                            if r.get("status") == "accepted"),
                        "builds": sum(int(r.get("builds") or 0) for r in parts.values()),
                        "rounds": sum(int(r.get("rounds") or 0) for r in nodes.values())},
            "options": st.get("options", []), "files": files, "warnings": st.get("warnings", []),
            "degraded": False}


def _s8(ctx: Ctx) -> dict:
    from cadforge.loop.report import run_report
    layout = ctx.layout
    st = load_state(layout)
    status = ctx.params.get("_final_status") or st.get("final_status") or "failed"
    jj = job_json(layout, status)
    llm = ctx.llm if ctx.cfg.report_llm else None
    res = run_report(jj, llm, ctx.cfg.models["resident"], ctx.cfg.lang, policy=ctx.policy(1024))
    layout.out_dir.mkdir(parents=True, exist_ok=True)
    prj.write_json(layout.out_dir / "job_result.json", json.loads(res.model_dump_json()))
    md = [f"# {jj['project']} - {res.status.value}", "", res.summary, ""]
    if res.options:
        md += ["## Options", *res.options, ""]
    if res.warnings:
        md += ["## Warnings", *[f"- {w}" for w in res.warnings], ""]
    prj.atomic_write(layout.out_dir / "report.md", "\n".join(md))
    return {"status": res.status.value, "report": str(layout.out_dir / "report.md")}


_FN = {"s0_intake": _s0, "s1_plan": _s1, "s2_interfaces": _s2, "s3_parts": _s3, "s4_integrate": _s4,
       "s5_root": _s5, "s6_export": _s6, "s7_look": _s7, "s8_report": _s8}


def run_stage(stage: str, layout: ProjectLayout, llm: LLMClient | None, params: dict) -> dict:
    """Run one stage; returns a small JSON-able dict stored in StepRecord.output. The stage is marked running ->
    done (or terminal) in pipeline/state.json; an exception leaves it 'running' (a crash) or 'failed'."""
    if stage not in _FN:
        raise ValueError(f"unknown stage {stage!r}")
    ctx = params.get("_ctx") or make_ctx(layout, llm, params)
    mark(layout, stage, "running")
    try:
        out = _FN[stage](ctx)
    except BackendDown as e:
        mark(layout, stage, "paused_backend", error=str(e))
        raise
    except StepFailed as e:
        mark(layout, stage, "failed", error=str(e))
        raise
    mark(layout, stage, out.get("terminal") or "done", output=out)
    return out


def run_pipeline(layout: ProjectLayout, llm: LLMClient | None, params: dict | None = None,
                 engines: tuple[PartEngine, AssemblyEngine] | None = None) -> dict:
    """Run every stage that is not done yet. Returns {status, stage, options, state_path}."""
    params = dict(params or {})
    ctx = make_ctx(layout, llm, params, engines)
    st = load_state(layout)
    if st.get("status") in ("needs_owner", "done", "failed") and not params.get("force"):
        return {"status": st.get("final_status", st["status"]), "stage": None, "options": st.get("options", []),
                "state_path": str(state_path(layout)), "note": "already terminal; pass force=True to re-run"}
    st["status"] = "running"
    st["engine"] = {"part": ctx.part_engine.name, "asm": ctx.asm_engine.name,
                    "complete": bool(ctx.part_engine.complete and ctx.asm_engine.complete)}
    save_state(layout, st)
    final, terminal_stage, options = None, None, []
    for stage in STAGES:
        if stage == "s8_report":
            break
        if stage_done(layout, stage):
            continue
        try:
            out = run_stage(stage, layout, llm, {**params, "_ctx": ctx})
        except BackendDown:
            st = load_state(layout)
            st["status"] = "paused_backend"
            st["final_status"] = "paused_backend"
            save_state(layout, st)
            return {"status": "paused_backend", "stage": stage, "options": [], "state_path": str(state_path(layout))}
        except StepFailed as e:
            final, terminal_stage = "failed", stage
            st = load_state(layout)
            st["warnings"].append(f"{stage}: {e}"[:300])
            save_state(layout, st)
            break
        if out.get("terminal"):
            final, terminal_stage = out["terminal"], stage
            options = out.get("options", [])
            break
    if final is None:
        final, options = clean_verdict(layout, ctx)
        final = final or "needs_owner"
    st = load_state(layout)
    st["final_status"] = final
    st["options"] = options
    save_state(layout, st)
    if not stage_done(layout, "s8_report"):
        run_stage("s8_report", layout, llm, {**params, "_ctx": ctx, "_final_status": final})
    st = load_state(layout)
    st["status"] = "done" if final in ("clean", "clean-no-fcstd") else ("failed" if final == "failed"
                                                                        else "needs_owner")
    save_state(layout, st)
    return {"status": final, "stage": terminal_stage, "options": options, "state_path": str(state_path(layout))}
