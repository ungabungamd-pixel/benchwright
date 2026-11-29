"""S3 builder loop, one part = one sub-project (HARNESS_DESIGN §3.3.6).

Ladder: builds 1-2 base model T0 | 3-5 :medium T0.5 | 6-7 :high T0.7 | 8 FRESH conversation (best script + failure
digest) :high T1.0. Caps: 8 builds, 14 turns, 20 min wall, conversation <= 24k tokens. A python code block with no
tool call is coerced to build_part(code). submit_part is accepted ONLY with 0 ERROR; over budget -> needs_integrator
with the best report (fewest ERRORs, then smallest deficit); never accepted silently.

Every turn is logged to parts/<p>/builder_log.jsonl; the outcome to parts/<p>/builder_outcome.json; an accepted
version to parts/<p>/accepted.json (cadforge.loop.acceptance: build, content and contract hashes, volume, the BREP
hash; parts/<p>/part.brep is made the accepted build's solid). A loop that starts RETIRES an earlier acceptance
(accepted_prev.json): its builds overwrite part.brep, so the part is not accepted until a new build is. With the
Phase-1 plumbing engine an accepted part is 'accepted on the evaluated SUBSET' (complete=false) and cannot make its
node clean."""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Callable

from forge_interfaces.cad import BuildReport, PartStatus
from forge_interfaces.findings import failure_class
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.llm import LLMClient
from forge_interfaces.yamlio import dump_model

from cadforge.loop import acceptance
from cadforge.loop import project as prj
from cadforge.loop.engines import PartEngine, select_engines
from cadforge.loop.llm import BackendDown, StepFailed
from cadforge.loop.prompts import builder_system, user_builder_start
from cadforge.loop.stuck import RepeatCallDetector, StuckDetector
from cadforge.loop.tools import builder_tools, tool_names
from cadforge.loop.turns import Conversation, TurnPolicy, llm_turn, parse_reply

REPORT_MAX_CHARS = 2400        # "report (<= ~600 tokens)" HARNESS_DESIGN §3.3.6, at ~4 chars/token


@dataclass(frozen=True)
class BuilderBudget:
    builds: int = 8
    turns: int = 14
    wall_s: float = 20 * 60
    max_context_tokens: int = 24_000


@dataclass(frozen=True)
class ModelLadder:
    """Model id + temperature per build number. Phase 1 maps every rung to one Ollama model."""
    rungs: tuple[tuple[int, str, float], ...]     # (first build number, model id, temperature)
    fresh_at: int = 8                             # build number that starts a FRESH conversation

    @classmethod
    def design(cls, base: str = "gpt-oss-120b") -> "ModelLadder":
        return cls(((1, base, 0.0), (3, f"{base}:medium", 0.5), (6, f"{base}:high", 0.7), (8, f"{base}:high", 1.0)))

    @classmethod
    def single(cls, model: str) -> "ModelLadder":
        """One model (Ollama plumbing): the design's temperatures, same id on every rung."""
        return cls(((1, model, 0.0), (3, model, 0.5), (6, model, 0.7), (8, model, 1.0)))

    def at(self, build_n: int, bump: int = 0) -> tuple[str, float, int]:
        idx = max(i for i, r in enumerate(self.rungs) if r[0] <= max(build_n, 1))
        idx = min(idx + bump, len(self.rungs) - 1)
        return self.rungs[idx][1], self.rungs[idx][2], idx


@dataclass
class BuilderOutcome:
    status: PartStatus
    best: BuildReport | None
    builds: int = 0
    turns: int = 0
    wall_s: float = 0.0
    contract_issue: dict | None = None
    transcript_path: str | None = None
    notes: list[str] = field(default_factory=list)
    accepted_build: int | None = None
    engine: str | None = None
    complete: bool = False                        # True only if the accepting engine evaluates every rule family

    def to_json(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        d["best"] = json.loads(self.best.model_dump_json()) if self.best else None
        return d


def rank(rep: BuildReport) -> tuple:
    """Lower is better: fewest ERRORs (exec and CHECK-FAIL count), then smallest deficit (overlap, shortfall)."""
    sig = rep.signature()
    return (sig[0] + (1 if rep.exec_error and not any(f.rule == "PART-EXEC-01" for f in rep.findings) else 0),
            sig[1], sig[2], sig[3])


def _sorted_errors(rep: BuildReport):
    def mag(f):
        for k in ("overlap_mm3", "shortfall_mm", "area_mm2", "excess_mm"):
            if isinstance(f.measured.get(k), (int, float)):
                return -float(f.measured[k])
        return 0.0
    return sorted(rep.errors, key=lambda f: (failure_class(f.rule).order, f.severity.rank, mag(f)))


def compact_report(rep: BuildReport, max_chars: int = REPORT_MAX_CHARS) -> dict:
    """The build_part tool result: the §3.3.6 example shape, bounded to ~600 tokens."""
    def r3(v):
        if isinstance(v, float):
            return round(v, 3)
        if isinstance(v, list):
            return [r3(x) for x in v]
        if isinstance(v, dict):
            return {k: r3(x) for k, x in v.items()}
        return v

    def hf(f, short=False):
        row = {"rule": f.rule, "measured": r3(f.measured), "limit": r3(f.limit), "at": r3(list(f.at)) if f.at else None,
               "fix_hint": f.fix_hint, "src": ", ".join(f.src), "conf": f.conf.value}
        if f.targets and any(t.startswith("stub:") for t in f.targets):
            row["with"] = next(t for t in f.targets if t.startswith("stub:"))
        if not short:
            row["msg"] = f.msg[:200]
        return {k: v for k, v in row.items() if v not in (None, {}, [])}

    errs = _sorted_errors(rep)
    d = {"part": rep.subject, "build": rep.build, "valid": rep.valid, "solids": rep.solids,
         "bbox": r3([list(rep.bbox[0]), list(rep.bbox[1])]) if rep.bbox else None, "envelope_ok": rep.envelope_ok,
         "volume_mm3": r3(rep.volume_mm3), "ports": rep.ports, "exec_error": rep.exec_error,
         "hard_failures": [hf(f) for f in errs], "check_fail": rep.check_fail,
         "warnings": [{"rule": f.rule, "msg": f.msg[:100]} for f in rep.warnings],
         "print": json.loads(rep.print.model_dump_json()) if rep.print else None, "next": rep.next}
    if rep.meta.get("engine"):
        d["engine"] = rep.meta["engine"]
    d = {k: v for k, v in d.items() if v not in (None, [], {})} | {"hard_failures": d["hard_failures"]}

    def size():
        return len(json.dumps(d))
    if size() > max_chars:
        d["warnings"] = d.get("warnings", [])[:3]
    if size() > max_chars:
        d.pop("warnings", None)
        d["n_warnings"] = len(rep.warnings)
    if size() > max_chars:
        d["hard_failures"] = [hf(f, short=True) for f in errs]
    while size() > max_chars and len(d["hard_failures"]) > 1:
        d["hard_failures"] = d["hard_failures"][:-1]
        d["n_more_hard_failures"] = len(errs) - len(d["hard_failures"])
    if size() > max_chars:
        d.pop("ports", None)
        d["check_fail"] = [c[:120] for c in d.get("check_fail", [])][:2]
    if size() > max_chars and d["hard_failures"]:
        d["hard_failures"] = [{k: v for k, v in d["hard_failures"][0].items() if k in ("rule", "fix_hint", "at")}]
    if size() > max_chars and "exec_error" in d:
        d["exec_error"] = d["exec_error"][:300]
    return d


def failure_digest(rep: BuildReport | None, n: int = 3) -> str:
    if rep is None:
        return "no build yet"
    parts = [f"{f.rule}: {f.msg[:120]}" for f in _sorted_errors(rep)[:n]]
    parts += [f"CHECK-FAIL: {c[:120]}" for c in rep.check_fail[:1]]
    return "; ".join(parts) or "none"


def _stub_summary(layout: ProjectLayout, part: str) -> str:
    node = prj.node_of_part(layout, part)
    if not node:
        return "none (part is not in any node)"
    try:
        from cadforge.stubs import make_stubs
        spec = prj.load_node(layout, node)
        stubs = make_stubs(spec, part, prj.node_contracts(layout, spec))
        return ", ".join(sorted(stubs)) or "none"
    except NotImplementedError:
        return "unavailable in Phase 1 (cadforge.stubs not built): local fit against neighbours is NOT checked"


class _Log:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, **ev):
        ev["t"] = round(time.time(), 3)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, default=str)[:20000] + "\n")


def run_builder(layout: ProjectLayout, part: str, llm: LLMClient, ladder: ModelLadder,
                budget: BuilderBudget = BuilderBudget(), *, engine: PartEngine | None = None,
                instruction: str | None = None, clock: Callable[[], float] = time.monotonic,
                turn_policy: TurnPolicy | None = None, max_tokens: int = 8192,
                history_offset: int = 0) -> BuilderOutcome:
    """history_offset: build numbers on disk continue after an earlier attempt (resume / integrator re-entry);
    the ladder and the budget count only this run's builds."""
    engine = engine or select_engines("auto")[0]
    contract = prj.load_contract(layout, part)
    params, pnotes = prj.resolve_params(layout, part, contract)
    contract_yaml = json.dumps(prj.contract_view(contract), separators=(",", ":"))
    system = builder_system(contract_yaml, params)
    stubs = _stub_summary(layout, part)
    tools = builder_tools()
    names = tool_names(tools)
    pol = turn_policy or TurnPolicy(max_tokens=max_tokens, health=getattr(llm, "healthy", None))
    log = _Log(layout.part_dir(part) / "builder_log.jsonl")
    out = BuilderOutcome(status=PartStatus.building, best=None, engine=engine.name, notes=list(pnotes),
                         transcript_path=str(log.path))
    conv = Conversation(system, user_builder_start(part, stubs, instruction))
    stuck, rep_det = StuckDetector(), RepeatCallDetector()
    best_code: str | None = None
    last: BuildReport | None = None
    bump = 0
    fresh_done = False
    t0 = clock()
    retired = acceptance.retire(layout, part)
    log(ev="start", part=part, engine=engine.name, complete=engine.complete, instruction=instruction,
        params=params, stubs=stubs, retired_acceptance=retired)

    def restart(why: str) -> Conversation:
        log(ev="restart", why=why, best_build=out.best.build if out.best else None)
        out.notes.append(f"conversation restarted ({why})")
        return Conversation(system, user_builder_start(part, stubs, instruction, best_script=best_code,
                                                       failure_digest=failure_digest(out.best)))

    stop_reason = None
    while True:
        if out.builds >= budget.builds:
            stop_reason = f"build budget {budget.builds} used"
            break
        if out.turns >= budget.turns:
            stop_reason = f"turn budget {budget.turns} used"
            break
        if clock() - t0 >= budget.wall_s:
            stop_reason = f"wall budget {budget.wall_s:.0f} s used"
            break
        nxt = out.builds + 1
        if nxt >= ladder.fresh_at and not fresh_done and out.builds > 0:
            fresh_done = True
            conv = restart(f"fresh conversation at build {nxt} (ladder)")
        elif conv.approx_tokens() > budget.max_context_tokens:
            conv = restart(f"context ~{conv.approx_tokens()} tokens > {budget.max_context_tokens}")
        model, temp, rung = ladder.at(nxt, bump)
        try:
            turn = llm_turn(llm, conv.messages, model=model, temperature=temp, tools=tools, policy=pol)
        except (BackendDown, StepFailed) as e:
            log(ev="llm_failure", error=f"{type(e).__name__}: {e}")
            out.wall_s = clock() - t0
            _persist(layout, part, out)
            raise
        out.turns += 1
        r = turn.result
        if "reasoning_loop" in turn.flags:
            bump += 1
        call = parse_reply(r, names, coerce_code_to="build_part")
        log(ev="turn", n=out.turns, model=model, temperature=temp, rung=rung, flags=turn.flags,
            source=call.source, tool=call.name, error=call.error, usage=r.get("usage"),
            finish=r.get("finish_reason"), content=(r.get("content") or "")[:2000],
            args=json.dumps(call.args)[:4000] if call.args is not None else None)
        conv.add_assistant(r, call if call.source != "none" else None)
        if call.source == "none":
            conv.add_user("Reply with exactly ONE tool call: build_part with the FULL script, or submit_part when "
                          "hard_failures is empty.")
            continue
        if call.error:
            conv.add_tool_result(call, {"error": call.error})
            continue
        rc = rep_det.observe(call.name, call.args)
        if rc == "stop":
            conv.add_tool_result(call, {"error": "stopped: the same call 4 times in a row"})
            stop_reason = "identical tool call 4 times in a row (§3.0)"
            break
        payload: dict
        done = False
        if call.name == "build_part":
            code = call.args.get("code")
            if not isinstance(code, str) or not code.strip():
                payload = {"error": "build_part needs `code`: the FULL CadQuery script as a string"}
            else:
                out.builds += 1
                rep = engine.build(layout, part, code, history_offset + out.builds)
                last = rep
                if out.best is None or rank(rep) < rank(out.best):
                    out.best, best_code = rep, code
                payload = compact_report(rep)
                s = stuck.observe(rep)
                log(ev="build", n=out.builds, clean=rep.is_clean, sig=rep.signature(), stuck=s,
                    first=(rep.first_hard_failure().rule if rep.first_hard_failure() else None),
                    check_fail=rep.check_fail)
                if s == "raise_effort":
                    bump += 1
                    f = rep.first_hard_failure()
                    z = f.at[2] if f is not None and f.at else None
                    payload["harness"] = ("The same failure 3 builds in a row: effort raised. Section at the failure: "
                                          + json.dumps(engine.inspect(layout, part, "section", z))[:600])
                elif s == "force_contract_issue":
                    f = rep.first_hard_failure()
                    out.status = PartStatus.contract_issue
                    out.contract_issue = {"rule_id": f.rule if f else "CHECK-FAIL", "forced": True,
                                          "problem": f"stuck: the same failure on {stuck.streak} consecutive builds"
                                                     f" ({failure_digest(rep, 1)})"}
                    payload["harness"] = "Stuck: a contract issue is raised for the integrator. Stop building."
                    done = True
        elif call.name == "inspect_part":
            what = call.args.get("what")
            payload = engine.inspect(layout, part, str(what), call.args.get("z"))
        elif call.name == "lookup_standard":
            payload = engine.lookup(str(call.args.get("table")), str(call.args.get("key")))
        elif call.name == "submit_part":
            if last is None:
                payload = {"error": "rejected: nothing built yet; call build_part first"}
            elif not last.is_clean:
                f = last.first_hard_failure()
                why = (f"{len(last.errors)} hard failure(s), first {f.rule}" if f else
                       f"CHECK-FAIL ({'; '.join(last.check_fail)[:200]})" if last.check_fail else
                       f"exec error ({last.exec_error})")
                payload = {"error": f"rejected: the last report (build {last.build}) has {why}. Fix it first."}
            else:
                out.status = PartStatus.accepted
                out.accepted_build = last.build
                out.complete = bool(engine.complete)
                acceptance.accept_build(layout, part, last, engine.name, out.complete,
                                        str(call.args.get("summary", "")))
                payload = {"ok": True, "accepted_build": last.build,
                           "note": None if engine.complete else "accepted on the plumbing SUBSET of checks only"}
                done = True
        elif call.name == "report_contract_issue":
            out.status = PartStatus.contract_issue
            out.contract_issue = {k: call.args.get(k) for k in ("rule_id", "problem", "param", "proposed_value")
                                  if call.args.get(k) is not None} | {"forced": False}
            payload = {"ok": True, "note": "the integrator decides"}
            done = True
        else:                                    # unreachable: parse_reply rejects unknown names
            payload = {"error": f"unknown tool {call.name}"}
        if rc == "nudge" and not done:
            bump += 1
            payload = {**payload, "harness": "You repeated the same call 3 times; change approach."}
        conv.add_tool_result(call, payload)
        if done:
            break
    if out.status is PartStatus.building:
        out.status = PartStatus.needs_integrator
        out.notes.append(f"stopped: {stop_reason}")
    out.wall_s = round(clock() - t0, 3)
    log(ev="end", status=out.status.value, builds=out.builds, turns=out.turns, reason=stop_reason,
        best=(out.best.build if out.best else None))
    _persist(layout, part, out)
    return out


def _persist(layout: ProjectLayout, part: str, out: BuilderOutcome) -> None:
    prj.write_json(layout.part_dir(part) / "builder_outcome.json", out.to_json())


def load_outcome(layout: ProjectLayout, part: str) -> dict | None:
    return prj.read_json(layout.part_dir(part) / "builder_outcome.json")


def best_report_json(out: BuilderOutcome) -> dict | None:
    return dump_model(out.best) if out.best else None
