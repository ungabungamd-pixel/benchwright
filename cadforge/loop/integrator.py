"""S4/S5 integrator loop per node, post-order (HARNESS_DESIGN §3.3.7): assemble -> auto_fix -> ChangeOrders from the
LLM -> rebuild dirty parts -> repeat, max 6 rounds / 90 min per node. finish('clean') is rejected unless the
engine's own assemble() re-run has 0 ASM-INT-01 and 0 ERROR and every child part is still clean.

A node is CLEAN only when the engine is complete (core) AND every part was accepted by a complete engine. With the
Phase-1 plumbing subset a node whose subset checks all pass ends `needs_owner` with option A "re-run with the full
check engine" - it is never reported clean (0 false clean). needs_owner options are lettered, recommended first;
clearance_cut and waivers appear ONLY there (never applied automatically). Waivers are never offered for ASM-INT-01.

"Every part accepted" is checked on the FILES (cadforge.loop.acceptance.verify): the accepted record must still
match the contract, params, a clean report of the accepted build and the parts/<p>/part.brep the assembler loads.

Logs: nodes/<n>/out/integrator_log.jsonl, checks.json (last assemble), outcome.json, freeze.json (the loop's freeze
record), best/ (snapshot of the files of the best round - node.yaml and per part contract, accepted, body and solid -
restored on escalation; files created after the snapshot are removed). A sub-assembly freezes through the engine
(core: cadforge.export.freeze_node writes the assembly.step + interface.json + swept.step its parent loads)."""
from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import asdict, dataclass, field
from typing import Callable

from pydantic import ValidationError

from forge_interfaces.cad import AssemblyReport, ChangeOrder, NodeStatus, PartStatus
from forge_interfaces.findings import UNWAIVABLE_RULES
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.llm import LLMClient
from forge_interfaces.yamlio import dump_model

from cadforge.loop import acceptance
from cadforge.loop import project as prj
from cadforge.loop.engines import AssemblyEngine, select_engines
from cadforge.loop.llm import BackendDown, StepFailed
from cadforge.loop.prompts import integrator_system
from cadforge.loop.stuck import ConvergenceDetector, RepeatCallDetector
from cadforge.loop.tools import integrator_tools, tool_names
from cadforge.loop.turns import Conversation, TurnPolicy, llm_turn, parse_reply

ASM_MAX_CHARS = 3000

# rebuild(part, instruction) -> PartStatus. Supplied by the pipeline (deterministic re-run, then the builder loop).
RebuildFn = Callable[[str, str | None], PartStatus]


@dataclass
class IntegratorOutcome:
    status: NodeStatus
    report: AssemblyReport | None
    rounds: int = 0
    options: list[str] = field(default_factory=list)       # lettered needs_owner options, recommended first
    summary: str = ""
    failing: list[dict] = field(default_factory=list)      # minimal failing set (rule, targets, msg)
    notes: list[str] = field(default_factory=list)
    engine: str | None = None
    complete: bool = False
    turns: int = 0
    reentries: dict[str, int] = field(default_factory=dict)

    def to_json(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        d["report"] = json.loads(self.report.model_dump_json()) if self.report else None
        return d


def compact_asm(rep: AssemblyReport, max_chars: int = ASM_MAX_CHARS, top: int = 10) -> dict:
    errs = sorted(rep.errors, key=lambda f: (f.severity.rank, -float(f.measured.get("overlap_mm3", 0) or 0)))

    def row(i, f, short=False):
        r = {"index": i, "rule": f.rule, "parts": f.targets, "measured": f.measured}
        if not short:
            r.update({"msg": f.msg[:160], "at": list(f.at) if f.at else None, "fix_hint": f.fix_hint})
            if f.at_bbox:
                r["overlap_bbox"] = [list(f.at_bbox[0]), list(f.at_bbox[1])]
        return {k: v for k, v in r.items() if v not in (None, [], {})}

    d = {"node": rep.subject, "round": rep.round, "clean": rep.is_clean, "n_errors": len(errs),
         "failures": [row(i, f) for i, f in enumerate(errs[:top])], "check_fail": rep.check_fail,
         "n_warnings": len(rep.warnings), "pairs_checked": rep.pairs_checked, "engine": rep.meta.get("engine")}
    while len(json.dumps(d, default=str)) > max_chars and len(d["failures"]) > 1:
        d["failures"] = [row(i, f, short=True) for i, f in enumerate(errs[:len(d["failures"]) - 1])]
    if len(json.dumps(d, default=str)) > max_chars:
        d["check_fail"] = [c[:100] for c in d["check_fail"][:3]]
    return d


def _accepted(layout: ProjectLayout, part: str) -> dict | None:
    """The part's acceptance record if it still describes the files (acceptance.verify), else None."""
    rec, _why = acceptance.verify(layout, part)
    return rec


_WAIVE = re.compile(r"\bwaiv", re.I)
_DISMISS = re.compile(r"\b(ignore|ignoring|accept|accepting|tolerate|suppress|skip|disable|exempt|overrid)", re.I)
_OVERLAP = re.compile(r"\b(overlap|interfer|intersect|clash|collision|collid|penetrat)", re.I)
_FIX = re.compile(r"\b(clearance|cut|move|shift|rebuild|resize|shrink|re-?plan|split|merge|offset|thinner)", re.I)


def llm_option_allowed(text: str) -> bool:
    """False for an LLM-written owner option that proposes waiving (or simply accepting/ignoring) an UNWAIVABLE rule
    - CAD_RULES §14: ASM-INT-01 overlap can never be waived."""
    ids = [r for r in UNWAIVABLE_RULES if r.lower() in text.lower()] or \
        (["ASM-INT"] if re.search(r"ASM-?INT", text, re.I) else [])
    overlap = bool(ids) or bool(_OVERLAP.search(text))
    if not overlap:
        return True
    if _WAIVE.search(text):
        return False
    return not (_DISMISS.search(text) and not _FIX.search(text))


def _strip_letter(t: str) -> str:
    t = t.strip()
    return t.split(")", 1)[1].strip() if len(t) > 2 and t[1] == ")" and t[0].isalpha() else t


def owner_options(rep: AssemblyReport | None, not_accepted: list[str], engine_complete: bool,
                  llm_options: list[str] | None = None) -> list[str]:
    """2-3 lettered options, recommended first: the engine's blocking facts first (an incomplete check engine,
    parts that were never accepted), then the integrator LLM's own 2-3 options (model text: shown to the owner,
    never used in wake text; options that would waive or ignore an UNWAIVABLE rule are dropped, and a model's
    "(recommended)" label is dropped when an engine fact already leads), then engine alternatives (clearance_cut,
    a waiver for a waivable non-placement rule, re-plan). ASM-INT-01 is never offered as a waiver."""
    opts: list[str] = []
    if not engine_complete:
        opts.append("Re-run this node with the full core check engine (recommended): the Phase-1 plumbing subset "
                    "cannot certify the node clean")
    for p in not_accepted[:2]:
        opts.append(f"Rebuild part {p} with a stronger builder model, or supply it yourself as a STEP fixed ref")
    for o in (llm_options or [])[:3]:
        if isinstance(o, str) and o.strip():
            t = _strip_letter(o)
            if not llm_option_allowed(t):
                continue
            if opts:
                t = re.sub(r"\s*\(recommended\)", "", t, flags=re.I).strip()
            if t:
                opts.append(t)
    if rep is not None:
        ints = [f for f in rep.errors if f.rule == "ASM-INT-01"]
        if ints:
            a, b = (ints[0].targets + ["?", "?"])[:2]
            opts.append(f"Allow a clearance_cut: subtract {b} offset by the required clearance from {a} "
                        f"(owner-only; it can cut functional geometry)")
        waivable = [f for f in rep.errors if f.rule not in UNWAIVABLE_RULES
                    and not f.rule.startswith(("ASM-PLACE", "ASM-CONTACT", "PART-EXEC", "PART-VALID"))]
        if waivable:
            f = waivable[0]
            opts.append(f"Waive {f.rule} on {f.target_key or rep.subject} (cad_waive, approval in the app)")
    opts.append("Re-plan this node (split or merge parts) and rebuild it")
    uniq: list[str] = []
    for o in opts:
        if o and o not in uniq:
            uniq.append(o)
    return [f"{chr(65 + i)}) {o}" for i, o in enumerate(uniq[:3])]


# Per-part files a round can change and a restore must bring back together: the contract, the acceptance records,
# the live solid the assembler loads and the body the deterministic re-run reads.
SNAP_FILES = ("contract.yaml", acceptance.ACCEPTED, acceptance.ACCEPTED_PREV, "part.brep", "body.py")


def _snapshot(layout: ProjectLayout, node: str, spec_parts: list[str]) -> None:
    d = layout.node_out(node) / "best"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    shutil.copyfile(layout.node_yaml(node), d / "node.yaml")
    parts = list(spec_parts)
    for p in spec_parts:                      # a prototype's acceptance lives in its own dir
        q = prj.prototype(layout, p)
        if q not in parts:
            parts.append(q)
    manifest: dict[str, list[str]] = {}
    for p in parts:
        manifest[p] = []
        for name in SNAP_FILES:
            src = layout.part_dir(p) / name
            if src.is_file():
                (d / p).mkdir(exist_ok=True)
                shutil.copyfile(src, d / p / name)
                manifest[p].append(name)
    prj.write_json(d / "manifest.json", manifest)


def _restore(layout: ProjectLayout, node: str) -> bool:
    """Bring back the best round's files. Every SNAP_FILES entry the snapshot did not hold is REMOVED (an
    accepted.json or part.brep created after the snapshot must not survive a restore)."""
    d = layout.node_out(node) / "best"
    man = prj.read_json(d / "manifest.json")
    if not (d / "node.yaml").is_file() or not isinstance(man, dict):
        return False
    shutil.copyfile(d / "node.yaml", layout.node_yaml(node))
    for p, present in man.items():
        for name in SNAP_FILES:
            dst = layout.part_dir(p) / name
            if name in present:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(d / p / name, dst)
            elif dst.is_file() and name != "contract.yaml":
                dst.unlink()
    return True


def _freeze(layout: ProjectLayout, node: str, rep: AssemblyReport, engine: AssemblyEngine) -> str | None:
    """Freeze a clean node: the engine's freeze (core: cadforge.export.freeze_node for a sub-assembly) and the loop's
    record out/freeze.json. Returns None, or why the node could not be frozen (then it is NOT frozen)."""
    spec = prj.load_node(layout, node)
    out = layout.node_out(node)
    bad = {p: why for p in spec.parts for _r, why in [acceptance.verify(layout, p)] if why}
    if bad:
        return f"parts no longer match their accepted builds: {json.dumps(bad)[:600]}"
    info: dict = {"core": False, "note": "engine has no freeze(): loop record only"}
    fz = getattr(engine, "freeze", None)
    if fz is not None:
        try:
            info = fz(layout, node, rep) or info
        except Exception as e:   # noqa: BLE001 - a failed freeze is never a frozen node
            return f"freeze failed: {type(e).__name__}: {e}"[:600]
    hashes = {p: (_accepted(layout, p) or {}).get("content_hash") for p in spec.parts}
    prj.write_json(out / "freeze.json", {"node": node, "exports": spec.exports, "parts": hashes,
                                         "placements": rep.placements, "rules_version": rep.rules_version,
                                         "engine": engine.name, "engine_freeze": info, "t": time.time()})
    return None


def run_integrator(layout: ProjectLayout, node: str, llm: LLMClient, model: str,
                   max_rounds: int = 6, *, engine: AssemblyEngine | None = None, rebuild: RebuildFn | None = None,
                   model_high: str | None = None, round_turns: int = 8, wall_s: float = 90 * 60,
                   round_wall_s: float = 30 * 60, temperature: float = 0.3, max_tokens: int = 8192,
                   clock: Callable[[], float] = time.monotonic, turn_policy: TurnPolicy | None = None,
                   max_reentries_per_part: int = 2) -> IntegratorOutcome:
    engine = engine or select_engines("auto")[1]
    out_dir = layout.node_out(node)
    out_dir.mkdir(parents=True, exist_ok=True)
    logp = out_dir / "integrator_log.jsonl"

    def log(**ev):
        ev["t"] = round(time.time(), 3)
        with open(logp, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, default=str)[:20000] + "\n")

    tools = integrator_tools()
    names = tool_names(tools)
    pol = turn_policy or TurnPolicy(max_tokens=max_tokens, health=getattr(llm, "healthy", None))
    conv_det = ConvergenceDetector()
    out = IntegratorOutcome(status=NodeStatus.integrating, report=None, engine=engine.name)
    best_sig = None
    cur_model = model
    t0 = clock()
    spec = prj.load_node(layout, node)
    conv = Conversation(integrator_system(), f"Node `{node}`: parts {spec.parts}, children {spec.children}, "
                                             f"fixed_refs {sorted(spec.fixed_refs)}. Start with assemble().")
    rebuild = rebuild or (lambda p, i: PartStatus.needs_integrator)

    def acceptance_problems() -> dict[str, str]:
        return {p: why for p in prj.load_node(layout, node).parts for _r, why in [acceptance.verify(layout, p)]
                if why}

    def not_accepted() -> list[str]:
        return list(acceptance_problems())

    def freeze_or_owner(R2: AssemblyReport, summary: str) -> IntegratorOutcome:
        err = _freeze(layout, node, R2, engine)
        if err:
            log(ev="freeze_failed", error=err)
            return end(NodeStatus.needs_owner, R2, f"assemble() clean but the node could not be frozen: {err}")
        return end(NodeStatus.frozen, R2, summary)

    def parts_complete() -> bool:
        return all((_accepted(layout, p) or {}).get("complete") for p in prj.load_node(layout, node).parts)

    def end(status: NodeStatus, rep: AssemblyReport | None, summary: str, llm_opts=None) -> IntegratorOutcome:
        out.status, out.report, out.summary = status, rep, summary
        out.complete = bool(engine.complete and parts_complete())
        if status is NodeStatus.needs_owner:
            out.options = owner_options(rep, not_accepted(), bool(engine.complete), llm_opts)
            out.failing = [{"rule": f.rule, "targets": f.targets, "msg": f.msg[:200]}
                           for f in (rep.errors if rep else [])][:10]
            out.failing += [{"rule": "CHECK-FAIL", "targets": [], "msg": c[:200]} for c in (rep.check_fail if rep
                                                                                              else [])][:3]
        log(ev="end", status=status.value, summary=summary, options=out.options, rounds=out.rounds)
        prj.write_json(out_dir / "outcome.json", out.to_json())
        return out

    def apply(orders: list[ChangeOrder], R: AssemblyReport, source: str) -> dict:
        # a part that is not (or no longer) accepted is a CHECK-FAIL of this node: rebuild_part may cite it
        failing = {f.rule for f in R.errors} | ({"CHECK-FAIL"} if R.check_fail or not_accepted() else set())
        ok, rejected = [], []
        for o in orders:                         # per order: a rejection can never leak onto another order
            v = engine.validate_orders(layout, node, [o], failing)
            if v.ok:
                ok.append(o)
            else:
                rejected += v.to_tool_payload()["errors"]
        res = {"applied": [], "rejected": rejected, "rebuilt": {}}
        if ok:
            eff = engine.apply_orders(layout, node, ok)
            res["applied"] = [dump_model(o) for o in ok]
            targets: dict[str, str | None] = {}           # instances rebuild through their prototype, ONCE
            for p, instr in (eff.get("dirty") or {}).items():
                t = prj.prototype(layout, p)
                if instr is not None:
                    targets[t] = instr if targets.get(t) is None else f"{targets[t]}; {instr}"
                else:
                    targets.setdefault(t, None)
            for p, instr in targets.items():
                n = out.reentries.get(p, 0) + 1
                out.reentries[p] = n
                if n > max_reentries_per_part * max_rounds:
                    res["rebuilt"][p] = "skipped: re-entry cap"
                    continue
                st = rebuild(p, instr)
                res["rebuilt"][p] = st.value if hasattr(st, "value") else str(st)
        log(ev="orders", source=source, applied=res["applied"], rejected=res["rejected"], rebuilt=res["rebuilt"])
        return res

    R: AssemblyReport | None = None
    for rnd in range(1, max_rounds + 1):
        out.rounds = rnd
        if clock() - t0 >= wall_s:
            return end(NodeStatus.needs_owner, R, f"node wall budget {wall_s:.0f} s used")
        R = engine.assemble(layout, node, rnd)
        log(ev="assemble", round=rnd, clean=R.is_clean, sig=R.signature(), errors=len(R.errors),
            check_fail=R.check_fail)
        fixes = engine.auto_fix(layout, node, R)
        if fixes and apply(fixes, R, "auto_fix")["applied"]:
            continue
        na = not_accepted()
        if R.is_clean and not na:
            if engine.complete and parts_complete():
                return freeze_or_owner(R, "assemble() clean (0 overlap, 0 ERROR), every part accepted")
            return end(NodeStatus.needs_owner, R, "every evaluated check passed, but the plumbing SUBSET (engine or "
                                                   "part acceptance) cannot certify the node clean (not a clean result)")
        sig = R.signature()
        if best_sig is None or sig < best_sig:
            best_sig = sig
            _snapshot(layout, node, prj.load_node(layout, node).parts)
        c = conv_det.observe(R)
        if c == "escalate":
            restored = _restore(layout, node)
            cur_model = model_high or model
            out.notes.append(f"round {rnd}: stuck -> restored best={restored}, escalated to {cur_model}; planner "
                             f"re-entry is not available in Phase 1")
            log(ev="escalate", round=rnd, restored=restored, model=cur_model)
            if restored:
                continue
        elif c == "needs_owner":
            return end(NodeStatus.needs_owner, R, f"converged without a clean result after {rnd} rounds")
        issues = {}
        probs = acceptance_problems()
        for p in na:
            bo = prj.read_json(layout.part_dir(prj.prototype(layout, p)) / "builder_outcome.json") or {}
            issues[p] = {"status": bo.get("status"), "contract_issue": bo.get("contract_issue"),
                         "best_failures": [f.get("rule") for f in ((bo.get("best") or {}).get("findings") or [])
                                           if f.get("severity") == "ERROR"][:3]}
            if probs.get(p) and probs[p] != "not accepted":
                issues[p]["acceptance"] = probs[p][:200]
        conv.add_user(f"Round {rnd}. assemble() report: {json.dumps(compact_asm(R), default=str)}"
                      + (f" Parts not accepted by their builder: {json.dumps(issues, default=str)[:1500]}. "
                         f"rebuild_part (value = an instruction for the builder) may cite CHECK-FAIL." if na else ""))
        r0 = clock()
        rep_det = RepeatCallDetector()
        for _ in range(round_turns):
            if clock() - r0 >= round_wall_s or clock() - t0 >= wall_s:
                break
            try:
                turn = llm_turn(llm, conv.messages, model=cur_model, temperature=temperature, tools=tools, policy=pol)
            except (BackendDown, StepFailed) as e:
                log(ev="llm_failure", error=f"{type(e).__name__}: {e}")
                prj.write_json(out_dir / "outcome.json", out.to_json())
                raise
            out.turns += 1
            call = parse_reply(turn.result, names)
            log(ev="turn", round=rnd, model=cur_model, flags=turn.flags, source=call.source, tool=call.name,
                error=call.error, usage=turn.result.get("usage"),
                args=json.dumps(call.args)[:4000] if call.args is not None else None,
                content=(turn.result.get("content") or "")[:1500])
            conv.add_assistant(turn.result, call if call.source != "none" else None)
            if call.source == "none":
                conv.add_user("Reply with exactly ONE tool call.")
                continue
            if call.error:
                conv.add_tool_result(call, {"error": call.error})
                continue
            rc = rep_det.observe(call.name, call.args)
            if rc == "stop":
                conv.add_tool_result(call, {"error": "stopped: the same call 4 times in a row"})
                break
            a = call.args
            round_done = False
            if call.name == "assemble":
                payload = compact_asm(R)
            elif call.name == "inspect_failure":
                idx = a.get("index")
                payload = (engine.inspect_failure(layout, node, R, idx) if isinstance(idx, int)
                           else {"error": "index must be an integer"})
            elif call.name == "lookup_standard":
                from cadforge.loop.engines import lookup_standard
                payload = lookup_standard(str(a.get("table")), str(a.get("key")))
            elif call.name == "engcalc":
                payload = engine.engcalc(str(a.get("name")), a.get("args") if isinstance(a.get("args"), dict) else {})
            elif call.name == "apply_change_orders":
                raw = a.get("orders")
                orders, rejected = [], []
                for i, o in enumerate(raw if isinstance(raw, list) else []):
                    try:
                        orders.append(ChangeOrder.model_validate(o))
                    except ValidationError as e:
                        why = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'order'}: {x['msg']}" for x in e.errors()[:4])
                        rejected.append({"index": i, "error": why[:400],
                                         "hint": "keys: op, target, value, reason, rule_id (a rule id from the "
                                                 "report, or CHECK-FAIL)"})
                if not orders:
                    payload = {"error": "no valid orders", "rejected": rejected or "orders must be a non-empty list"}
                else:
                    res = apply(orders, R, "llm")
                    res["rejected"] += rejected
                    payload = res
                    round_done = bool(res["applied"])
            elif call.name == "export":
                if not (R.is_clean and not not_accepted()):
                    payload = {"error": "export needs a clean assemble() report first"}
                else:
                    try:
                        payload = engine.export(layout, node, [str(f) for f in a.get("formats") or []])
                    except Exception as e:   # noqa: BLE001 - reported to the model, never a pass
                        payload = {"error": f"export failed: {type(e).__name__}: {e}"[:400]}
            elif call.name == "finish":
                status = a.get("status")
                if status == "clean":
                    R2 = engine.assemble(layout, node, rnd)
                    ints = [f for f in R2.errors if f.rule == "ASM-INT-01"]
                    na2 = not_accepted()
                    log(ev="finish_clean_reverify", clean=R2.is_clean, ints=len(ints), not_accepted=na2)
                    if R2.is_clean and not na2 and engine.complete and parts_complete():
                        return freeze_or_owner(R2, str(a.get("summary", ""))[:500])
                    if R2.is_clean and not na2:
                        return end(NodeStatus.needs_owner, R2, "finish(clean) on the plumbing SUBSET: not a clean "
                                                               "result (subset cannot certify)")
                    R = R2
                    payload = {"error": f"finish(clean) rejected: the engine re-ran assemble(): "
                                        f"{len(R2.errors)} ERROR ({len(ints)} ASM-INT-01), "
                                        f"{len(R2.check_fail)} CHECK-FAIL, parts not accepted: {na2}"}
                elif status == "needs_owner":
                    opts = a.get("options") if isinstance(a.get("options"), list) else None
                    return end(NodeStatus.needs_owner, R, str(a.get("summary", ""))[:500], opts)
                else:
                    payload = {"error": "status must be clean or needs_owner"}
            else:
                payload = {"error": f"unknown tool {call.name}"}
            if rc == "nudge":
                payload = {**payload, "harness": "You repeated the same call 3 times; change approach."}
                cur_model = model_high or cur_model
            conv.add_tool_result(call, payload)
            if round_done:
                break
    R = engine.assemble(layout, node, out.rounds + 1)
    if R.is_clean and not not_accepted():
        if engine.complete and parts_complete():
            return freeze_or_owner(R, "clean after the last round")
        return end(NodeStatus.needs_owner, R, "every check of the plumbing SUBSET passed after the last round, but "
                                               "the subset cannot certify the node clean (not a clean result)")
    return end(NodeStatus.needs_owner, R, f"{max_rounds} rounds used without a clean result")
