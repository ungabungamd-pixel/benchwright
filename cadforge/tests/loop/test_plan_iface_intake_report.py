"""S0 intake, S1 planner, S2 interface designer, S8 report: propose/validate/finalize plumbing with scripted LLMs,
plus the lite validators (used until cadforge.validate lands)."""
from __future__ import annotations

import json

import pytest
import yaml

from forge_interfaces.cad import ProjectTree
from forge_interfaces.jobs import ResultStatus
from forge_interfaces.yamlio import dump_model

from cadforge.loop import e1
from cadforge.loop.interface_designer import InterfacesFailed, design, run_interface_designer
from cadforge.loop.intake import IntakeFailed, run_intake
from cadforge.loop.llm import PolicyLLM, ScriptedLLM, reply, tool_reply
from cadforge.loop.planner import PlannerFailed, plan, run_planner
from cadforge.loop.report import check_prose, run_report
from cadforge.loop.validate_lite import validate_interfaces_lite, validate_tree_lite


def tree_yaml(tree=None) -> str:
    return yaml.safe_dump(dump_model(tree or e1.tree()), sort_keys=False)


# --------------------------------------------------------------------------------------------- planner
def test_planner_accepts_after_validated_proposal():
    llm = ScriptedLLM([tool_reply("finalize_tree", {"rationale": "early"}),
                       tool_reply("propose_tree", {"yaml": "nodes: [unclosed"}),
                       tool_reply("propose_tree", {"yaml": "project: Bad Name\nroot: x\nnodes: {}"}),
                       tool_reply("propose_tree", {"yaml": tree_yaml()}),
                       tool_reply("finalize_tree", {"rationale": "E1"})])
    out = plan(e1.brief(), llm, "planner-model")
    assert out.ok and isinstance(out.tree, ProjectTree) and out.proposals == 3 and out.turns == 5
    tool_msgs = [m for m in llm.requests[-1]["messages"] if m["role"] == "tool"]
    assert "finalize_tree rejected" in tool_msgs[0]["content"]
    assert "YAML parse error" in tool_msgs[1]["content"]
    assert "PLAN-SCHEMA-01" in tool_msgs[2]["content"] and '"where": "project"' in tool_msgs[2]["content"]
    assert json.loads(tool_msgs[3]["content"])["ok"] is True
    assert out.validator in ("lite", "core")
    assert "project.yaml schema" in llm.requests[0]["messages"][1]["content"]


def test_planner_budget_exhaustion_raises():
    bad = tree_yaml().replace("ground: base", "ground: nothing_here")
    llm = ScriptedLLM([tool_reply("propose_tree", {"yaml": bad + f"\n# v{i}"}) for i in range(10)])
    with pytest.raises(PlannerFailed) as ei:
        run_planner(e1.brief(), llm, "m", max_proposals=3, max_turns=16)
    assert ei.value.outcome.proposals == 3 and ei.value.outcome.tree is None


def test_tree_lite_validator_catches_errors():
    t = e1.tree()
    assert validate_tree_lite(t, {"build_volume": [256, 256, 256]}, set()).ok
    d = dump_model(t)
    d["nodes"]["stack"]["members"] += [f"extra_{i}" for i in range(4)]            # > 8 + unknown members
    d["nodes"]["stack"]["budgets"]["standoff_1"] = {"min": [-30, -20, 0], "max": [0, 0, 5]}   # overlaps base, unmated?
    d["nodes"]["stack"]["adjacencies"] = []
    v = validate_tree_lite(ProjectTree.model_validate(d), {"build_volume": [100, 100, 100]}, set())
    rules = {f.rule for f in v.findings if f.blocking}
    assert {"R-DEC-1", "ASM-ENV-01"} <= rules and not v.ok


# --------------------------------------------------------------------------------------------- interface designer
def test_interface_designer_locks_node_and_merges_tree_fields():
    llm = PolicyLLM(e1.mock_policy())
    spec, contracts = run_interface_designer(e1.tree(), "stack", llm, "m")
    assert spec.locked and spec.assembly.ground == "base" and len(spec.assembly.mates) == 8
    assert set(contracts) == set(e1.tree().parts) and contracts["base"].envelope.max == (30, 20, 5)


def test_interface_designer_rejects_bad_ports_and_needs_validated_finalize():
    data = {"node": dump_model(e1.node()), "contracts": {p: dump_model(c) for p, c in e1.contracts().items()}}
    data["contracts"]["base"]["ports"]["s1"]["origin"] = [99, 0, 5]                     # I2: outside envelope
    data["node"]["assembly"]["mates"][0]["b"] = "standoff_1.nope"                        # I1: unknown port
    llm = ScriptedLLM([tool_reply("propose_interfaces", {"node": "stack", "yaml": yaml.safe_dump(data)}),
                       tool_reply("finalize_interfaces", {"node": "stack"})] * 2)
    out = design(e1.tree(), "stack", llm, "m", max_turns=4)
    assert not out.ok and out.spec is None
    payload = json.loads(llm.requests[1]["messages"][-1]["content"])
    assert {r["rule"] for r in payload["errors"]} >= {"I1", "I2"}
    assert "finalize_interfaces rejected" in llm.requests[2]["messages"][-1]["content"]
    with pytest.raises(InterfacesFailed):
        run_interface_designer(e1.tree(), "stack", ScriptedLLM([reply("no")] * 3), "m", max_turns=3)


def test_interface_lite_validator_i1_i6_i7():
    spec = e1.node()
    cons = e1.contracts()
    assert validate_interfaces_lite(spec, cons).ok
    d = dump_model(spec)
    d["assembly"]["mates"] = d["assembly"]["mates"][:4]                 # top plate no longer connected
    d["assembly"]["mates"].append({"id": "mx", "type": "face_to_face", "a": "base.h1", "b": "top_plate.s1"})
    d["params"]["base.t"].pop("owner")
    from forge_interfaces.cad import NodeSpec
    v = validate_interfaces_lite(NodeSpec.model_validate(d), cons)
    rules = {f.rule for f in v.findings if f.blocking}
    assert {"I1", "I6"} <= rules


# --------------------------------------------------------------------------------------------- intake
def test_intake_parses_fenced_json_and_sends_schema():
    good = json.dumps(dump_model(e1.brief()))
    llm = ScriptedLLM([reply("<think>ok</think>```json\n" + good + "\n```")])
    b = run_intake("make E1", llm, "qwen3.5:9b")
    assert b.name == "e1_stack"
    rf = llm.requests[0]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["name"] == "DesignBrief"
    assert "open_questions" in rf["json_schema"]["schema"]["required"]


def test_intake_retries_with_error_then_fails():
    bad = json.dumps({"name": "Bad Name!", "purpose": "x"})
    llm = ScriptedLLM([reply(bad), reply("not json"), reply(bad)])
    with pytest.raises(IntakeFailed):
        run_intake("make E1", llm, "m")
    assert "not a valid DesignBrief" in llm.requests[1]["messages"][-1]["content"]
    ok = ScriptedLLM([reply(bad), reply(json.dumps(dump_model(e1.brief())))])
    assert run_intake("make E1", ok, "m").name == "e1_stack"


# --------------------------------------------------------------------------------------------- report
JOB = {"project": "e1_stack", "status": "needs_owner", "engine": "plumbing-subset", "engine_complete": False,
       "parts": {"base": {"status": "accepted", "builds": 2}}, "nodes": {"stack": {"status": "needs_owner",
                                                                                   "rounds": 1}},
       "numbers": {"parts": 6, "accepted": 6, "builds": 3}, "options": ["A) re-run", "B) re-plan"], "files": []}


def test_report_takes_status_and_options_from_json_not_llm():
    res = run_report(JOB, ScriptedLLM([reply("All 6 parts built; status CLEAN!")]), "qwen")
    assert res.status is ResultStatus.needs_owner and res.options == JOB["options"]
    assert res.summary == "All 6 parts built; status CLEAN!"            # prose allowed, status is NOT taken from it


def test_report_rejects_invented_numbers_and_long_prose():
    res = run_report(JOB, ScriptedLLM([reply("Built 7 parts weighing 42 g.")]), "qwen")
    assert "number 7 is not in the job JSON" in res.warnings[-1] and "plumbing SUBSET" in res.summary
    long = "\n".join(f"line {chr(97 + i)}" for i in range(12))
    assert "12 lines > 10" in check_prose(long, JOB)[0]
    res = run_report(JOB, None, "qwen")
    assert res.model is None and res.summary.startswith("e1_stack: status needs_owner")


def test_report_survives_llm_failure():
    res = run_report(JOB, ScriptedLLM([RuntimeError("boom")]), "qwen")
    assert res.status is ResultStatus.needs_owner and "report LLM failed" in res.warnings[-1]
