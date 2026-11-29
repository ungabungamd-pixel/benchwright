"""S3 builder loop plumbing with a scripted LLM and a scripted engine (no geometry): acceptance only at 0 ERROR,
ladder, coercion, budgets, stuck -> raise effort -> forced contract issue, fresh conversation, report size."""
from __future__ import annotations

import json

import pytest

from forge_interfaces.cad import PartStatus

from cadforge.loop import project as prj
from cadforge.loop.builder import BuilderBudget, ModelLadder, REPORT_MAX_CHARS, compact_report, run_builder
from cadforge.loop.llm import BackendDown, ScriptedLLM, reply, tool_call, tool_reply
from cadforge.loop.testing import FakePartEngine, build_report, finding

LADDER = ModelLadder.design("gpt-oss-120b")


def build(code="result = cq.Workplane().box(1, 1, 1)"):
    return tool_reply("build_part", {"code": code})


def submit():
    return tool_reply("submit_part", {"summary": "done"})


def err(n=1, rule="FDM-OVH-01", at=(0, 0, 10)):
    return build_report("a", n, [finding(rule, at=at, targets=["a"], area_mm2=10.0)])


def test_ladder_matches_design():
    got = [LADDER.at(n)[:2] for n in range(1, 9)]
    assert got == [("gpt-oss-120b", 0.0)] * 2 + [("gpt-oss-120b:medium", 0.5)] * 3 + \
        [("gpt-oss-120b:high", 0.7)] * 2 + [("gpt-oss-120b:high", 1.0)]
    assert LADDER.at(1, bump=1)[:2] == ("gpt-oss-120b:medium", 0.5)
    assert LADDER.at(8, bump=5)[:2] == ("gpt-oss-120b:high", 1.0)


def test_build_then_submit_accepted(proj):
    eng = FakePartEngine([build_report("a", 1)])
    llm = ScriptedLLM([build(), submit()])
    out = run_builder(proj, "a", llm, LADDER, engine=eng)
    assert out.status is PartStatus.accepted and out.builds == 1 and out.turns == 2 and out.complete
    acc = prj.read_json(proj.part_dir("a") / "accepted.json")
    assert acc["build"] == 1 and acc["engine"] == "fake" and acc["complete"] is True
    first = llm.requests[0]
    assert first["model"] == "gpt-oss-120b" and first["temperature"] == 0.0
    assert first["messages"][0]["content"].startswith("You build the BODY of ONE part")
    assert "Contract (read-only): {" in first["messages"][0]["content"]
    assert [t["function"]["name"] for t in first["tools"]] == ["build_part", "inspect_part", "lookup_standard",
                                                                "submit_part", "report_contract_issue"]
    assert prj.read_json(proj.part_dir("a") / "builder_outcome.json")["status"] == "accepted"


def test_submit_rejected_while_errors_then_accepted(proj):
    eng = FakePartEngine([err(1), build_report("a", 2)])
    llm = ScriptedLLM([build(), submit(), build("result = 2"), submit()])
    out = run_builder(proj, "a", llm, LADDER, engine=eng)
    assert out.status is PartStatus.accepted and out.accepted_build == 2
    rejected = json.loads(llm.requests[2]["messages"][-1]["content"])
    assert rejected["error"].startswith("rejected: the last report (build 1) has 1 hard failure")


def test_submit_before_any_build_is_rejected(proj):
    llm = ScriptedLLM([submit(), build(), submit()])
    out = run_builder(proj, "a", llm, LADDER, engine=FakePartEngine([build_report("a", 1)]))
    assert out.status is PartStatus.accepted
    assert "nothing built yet" in llm.requests[1]["messages"][-1]["content"]


def test_check_fail_and_exec_error_never_accepted(proj):
    eng = FakePartEngine([build_report("a", 1, check_fail=["OCCT and mesh both failed"]),
                          build_report("a", 2, exec_error="NameError: x")] + [err(n, at=(n, 0, 0)) for n in range(3, 9)])
    llm = ScriptedLLM([build("c1"), submit(), build("c2"), submit()] + [build(f"c{i}") for i in range(3, 9)])
    out = run_builder(proj, "a", llm, LADDER, BuilderBudget(builds=8, turns=14), engine=eng)
    assert out.status is PartStatus.needs_integrator
    assert not (proj.part_dir("a") / "accepted.json").exists()
    msgs = [m["content"] for m in llm.requests[4]["messages"] if m["role"] == "tool"]   # [-1] is the fresh restart
    assert any("CHECK-FAIL" in m for m in msgs) and any("exec error" in m or "PART-EXEC-01" in m for m in msgs)


def test_code_block_is_coerced_to_build_part(proj):
    eng = FakePartEngine([build_report("a", 1)])
    llm = ScriptedLLM([reply("Sure:\n```python\nresult = cq.Workplane().box(2, 2, 2)\n```"), submit()])
    out = run_builder(proj, "a", llm, LADDER, engine=eng)
    assert out.status is PartStatus.accepted and eng.calls[0][1].strip() == "result = cq.Workplane().box(2, 2, 2)"
    replay = llm.requests[1]["messages"]
    assert replay[2]["tool_calls"][0]["function"]["name"] == "build_part" and replay[3]["role"] == "tool"


def test_invalid_json_arguments_count_as_a_turn(proj):
    eng = FakePartEngine([build_report("a", 1)])
    bad = reply(tool_calls=[tool_call("build_part", '{"code": "unterminated')])
    llm = ScriptedLLM([bad, build(), submit()])
    out = run_builder(proj, "a", llm, LADDER, engine=eng)
    assert out.turns == 3 and out.builds == 1 and out.status is PartStatus.accepted
    assert "invalid JSON arguments" in llm.requests[1]["messages"][-1]["content"]


def test_no_tool_call_nudges_and_turn_budget_ends_loop(proj):
    llm = ScriptedLLM([reply("I think the part should be nice.")] * 14)
    out = run_builder(proj, "a", llm, LADDER, engine=FakePartEngine([]))
    assert out.status is PartStatus.needs_integrator and out.turns == 14 and len(llm.requests) == 14
    assert out.best is None and "turn budget 14 used" in out.notes[-1]
    assert "exactly ONE tool call" in llm.requests[1]["messages"][-1]["content"]


def test_build_budget_returns_best_report(proj):
    reps = [build_report("a", i, [finding("FDM-OVH-01", at=(0, 0, i), area_mm2=5.0)] * (3 if i != 4 else 1))
            for i in range(1, 9)]
    llm = ScriptedLLM([build(f"code {i}") for i in range(1, 9)])
    out = run_builder(proj, "a", llm, LADDER, engine=FakePartEngine(reps))
    assert out.status is PartStatus.needs_integrator and out.builds == 8
    assert out.best.build == 4 and len(out.best.errors) == 1          # fewest ERRORs wins
    assert "build budget 8 used" in out.notes[-1]


def test_stuck_raises_effort_then_forces_contract_issue(proj):
    same = [err(i, at=(1.2, 3.4, 9.6)) for i in range(1, 6)]
    llm = ScriptedLLM([build(f"v{i}") for i in range(1, 6)])
    out = run_builder(proj, "a", llm, LADDER, engine=FakePartEngine(same))
    assert out.status is PartStatus.contract_issue and out.builds == 5
    assert out.contract_issue["forced"] is True and out.contract_issue["rule_id"] == "FDM-OVH-01"
    temps = [r["temperature"] for r in llm.requests]
    models = [r["model"] for r in llm.requests]
    # build 4 would be :medium T0.5 by the ladder; after the 3rd identical failure effort is raised one rung
    assert models[3] == "gpt-oss-120b:high" and temps[3] == 0.7
    third_result = json.loads(llm.requests[3]["messages"][-1]["content"])
    assert "effort raised" in third_result["harness"] and "area_mm2" in third_result["harness"]


def test_repeated_identical_call_nudges_then_stops(proj):
    reps = [err(i, at=(i, 0, 0)) for i in range(1, 5)]       # different locations: not 'stuck'
    llm = ScriptedLLM([build("same")] * 4)
    out = run_builder(proj, "a", llm, LADDER, engine=FakePartEngine(reps))
    assert out.status is PartStatus.needs_integrator and len(llm.requests) == 4
    assert "change approach" in llm.requests[3]["messages"][-1]["content"]
    assert "identical tool call 4 times" in out.notes[-1]


def test_fresh_conversation_at_build_8(proj):
    reps = [build_report("a", i, [finding("FDM-OVH-01", at=(i, 0, 0))]) for i in range(1, 9)]
    llm = ScriptedLLM([build(f"code number {i}") for i in range(1, 9)])
    run_builder(proj, "a", llm, LADDER, engine=FakePartEngine(reps))
    eighth = llm.requests[7]
    assert len(eighth["messages"]) == 2 and eighth["model"] == "gpt-oss-120b:high"
    assert eighth["temperature"] == 1.0 and "code number" in eighth["messages"][1]["content"]
    assert "remaining hard failures: FDM-OVH-01" in eighth["messages"][1]["content"]


def test_context_budget_restarts_from_best(proj):
    big = "x = 1\n" * 3000
    reps = [err(i, at=(i, 0, 0)) for i in range(1, 4)]
    llm = ScriptedLLM([build(big + f"# {i}") for i in range(1, 4)])
    out = run_builder(proj, "a", llm, LADDER, BuilderBudget(builds=3, max_context_tokens=5000),
                      engine=FakePartEngine(reps))
    assert any("context ~" in n for n in out.notes)
    assert len(llm.requests[2]["messages"]) == 2


def test_report_contract_issue(proj):
    llm = ScriptedLLM([build(), tool_reply("report_contract_issue", {"rule_id": "FDM-WALL-01", "problem": "too thin",
                                                                     "param": "a.t", "proposed_value": 6})])
    out = run_builder(proj, "a", llm, LADDER, engine=FakePartEngine([err(1, "FDM-WALL-01")]))
    assert out.status is PartStatus.contract_issue
    assert out.contract_issue == {"rule_id": "FDM-WALL-01", "problem": "too thin", "param": "a.t",
                                  "proposed_value": 6, "forced": False}


def test_params_and_instruction_reach_the_model(proj):
    llm = ScriptedLLM([build(), submit()])
    run_builder(proj, "a", llm, LADDER, engine=FakePartEngine([build_report("a", 1)]),
                instruction="make the wall 6 mm")
    msgs = llm.requests[0]["messages"]
    assert 'Params: {"a.t":5.0}' in msgs[0]["content"]
    assert "Integrator instruction: make the wall 6 mm" in msgs[1]["content"]


def test_history_offset_continues_numbering(proj):
    eng = FakePartEngine([build_report("a", 1)])
    out = run_builder(proj, "a", ScriptedLLM([build(), submit()]), LADDER, engine=eng, history_offset=7)
    assert eng.calls[0][2] == 8 and out.accepted_build == 8


def test_backend_down_persists_outcome_and_propagates(proj):
    llm = ScriptedLLM([build(), ConnectionRefusedError("refused"), ConnectionRefusedError("refused")])
    with pytest.raises(BackendDown):
        run_builder(proj, "a", llm, LADDER, engine=FakePartEngine([err(1)]))
    saved = prj.read_json(proj.part_dir("a") / "builder_outcome.json")
    assert saved["builds"] == 1 and saved["status"] == "building"


def test_compact_report_is_bounded_and_keeps_first_failure():
    fs = [finding("FDM-OVH-01", at=(i, i, i), targets=["a"], area_mm2=float(i)) for i in range(40)]
    fs += [finding("PART-SPEC-01", at=(0, 0, 0), targets=["a"], excess_mm=3.0)]
    fs += [finding("FDM-BRG-01", severity=__import__("forge_interfaces.findings").findings.Severity.WARN,
                   targets=["a"]) for _ in range(20)]
    rep = build_report("a", 3, fs)
    d = compact_report(rep)
    assert len(json.dumps(d)) <= REPORT_MAX_CHARS
    assert d["hard_failures"][0]["rule"] == "PART-SPEC-01"              # spec class before dfm (first hard failure)
    assert d["n_more_hard_failures"] >= 20
    small = compact_report(build_report("a", 1))
    assert small["hard_failures"] == [] and small["build"] == 1
