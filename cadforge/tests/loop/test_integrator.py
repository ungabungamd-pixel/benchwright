"""S4/S5 integrator plumbing with a scripted LLM and a scripted assembly engine: finish('clean') is re-verified by
the engine, ChangeOrder policy, rebuild re-trigger, convergence -> needs_owner with lettered options, and the
0-false-clean rules (incomplete engine, unaccepted parts)."""
from __future__ import annotations

import json

from forge_interfaces.cad import NodeStatus, PartStatus

from cadforge.loop import project as prj
from cadforge.loop.integrator import owner_options, run_integrator
from cadforge.loop.llm import ScriptedLLM, tool_reply
from cadforge.loop.testing import FakeAsmEngine, accept, asm_report, finding, overlap

CLEAN = asm_report("n")


def dirty(vol=46.73):
    return asm_report("n", findings=[overlap("a", "b", vol)])


def accept_all(proj, complete=True):
    for p in ("a", "b"):
        accept(proj, p, complete=complete)


def rebuild_ok(proj):
    def rebuild(part, instr):
        accept(proj, part)
        return PartStatus.accepted
    return rebuild


def order(op="set_param", target="a.t", value=6.0, rule="ASM-INT-01"):
    return {"op": op, "target": target, "value": value, "reason": "fix overlap", "rule_id": rule}


def test_clean_first_round_freezes_without_llm(proj):
    accept_all(proj)
    llm = ScriptedLLM([])
    out = run_integrator(proj, "n", llm, "m", engine=FakeAsmEngine([CLEAN]))
    assert out.status is NodeStatus.frozen and out.complete and out.rounds == 1 and not llm.requests
    rec = prj.read_json(proj.node_out("n") / "freeze.json")              # the loop's freeze record
    assert rec["node"] == "n" and rec["engine_freeze"]["core"] is False
    assert not (proj.node_out("n") / "interface.json").exists()          # reserved for the core NodeInterface


def test_incomplete_engine_never_clean(proj):
    accept_all(proj)
    out = run_integrator(proj, "n", ScriptedLLM([]), "m", engine=FakeAsmEngine([CLEAN], complete=False))
    assert out.status is NodeStatus.needs_owner and not out.complete
    assert out.options[0].startswith("A) Re-run this node with the full core check engine")
    assert not (proj.node_out("n") / "freeze.json").exists()


def test_parts_accepted_by_incomplete_engine_never_clean(proj):
    accept_all(proj, complete=False)
    out = run_integrator(proj, "n", ScriptedLLM([]), "m", engine=FakeAsmEngine([CLEAN]))
    assert out.status is NodeStatus.needs_owner


def test_unaccepted_part_blocks_clean(proj):
    accept(proj, "a")
    llm = ScriptedLLM([tool_reply("finish", {"status": "clean", "summary": "looks fine"}),
                       tool_reply("finish", {"status": "needs_owner", "summary": "b never built"})])
    out = run_integrator(proj, "n", llm, "m", engine=FakeAsmEngine([CLEAN]))
    assert out.status is NodeStatus.needs_owner
    rej = json.loads(llm.requests[1]["messages"][-1]["content"])
    assert "finish(clean) rejected" in rej["error"] and "['b']" in rej["error"]
    assert any("Rebuild part b" in o for o in out.options)


def test_finish_clean_rejected_until_engine_rerun_is_clean(proj):
    accept_all(proj)
    eng = FakeAsmEngine([dirty(), dirty()])
    llm = ScriptedLLM([tool_reply("finish", {"status": "clean", "summary": "trust me"}),
                       tool_reply("finish", {"status": "needs_owner", "summary": "cannot fix",
                                             "options": ["A) x", "B) y"]})])
    out = run_integrator(proj, "n", llm, "m", engine=eng)
    assert out.status is NodeStatus.needs_owner and eng.calls == 2          # assemble + the finish re-verification
    err = json.loads(llm.requests[1]["messages"][-1]["content"])["error"]
    assert "1 ERROR (1 ASM-INT-01)" in err
    assert out.options[:2] == ["A) x", "B) y"] and out.options[2].startswith("C) Allow a clearance_cut")
    assert not any("Waive ASM-INT-01" in o for o in out.options)            # never offered


def test_change_order_applied_rebuilds_then_clean(proj):
    accept_all(proj)
    rebuilt = []

    def rebuild(part, instr):
        rebuilt.append((part, instr))
        accept(proj, part)
        return PartStatus.accepted

    eng = FakeAsmEngine([dirty(), CLEAN])
    llm = ScriptedLLM([tool_reply("assemble", {}), tool_reply("inspect_failure", {"index": 0}),
                       tool_reply("apply_change_orders", {"orders": [order()]})])
    out = run_integrator(proj, "n", llm, "m", engine=eng, rebuild=rebuild)
    assert out.status is NodeStatus.frozen and out.rounds == 2
    assert rebuilt == [("a", None)]                                       # a reads a.t -> dirty
    assert prj.load_node(proj, "n").params["a.t"].value == 6.0
    log = (proj.node_out("n") / "change_orders.jsonl").read_text().splitlines()
    assert json.loads(log[0])["rule_id"] == "ASM-INT-01"


def test_policy_rejections(proj):
    accept_all(proj)
    eng = FakeAsmEngine([dirty()])
    bad = [order(rule="FDM-OVH-01"),                                       # not in the failing report (policy 6)
           order(target="if.w", value=3.0),                                # locked param (policy 1)
           order(value=99.0),                                              # outside [min, max]
           order(op="add_expected_overlap", target="m1", value=1.0),       # only for press_fit mates (policy 5)
           {"op": "teleport", "target": "a", "value": 1, "reason": "r", "rule_id": "ASM-INT-01"}]
    llm = ScriptedLLM([tool_reply("apply_change_orders", {"orders": bad}),
                       tool_reply("finish", {"status": "needs_owner", "summary": "stop"})])
    out = run_integrator(proj, "n", llm, "m", engine=eng)
    res = json.loads(llm.requests[1]["messages"][-1]["content"])
    rules = sorted({r["rule"] for r in res["rejected"] if "rule" in r})
    assert res["applied"] == [] and rules == ["CO-POLICY-00", "CO-POLICY-01", "CO-POLICY-05", "CO-POLICY-06"]
    assert any("index" in r for r in res["rejected"])                      # the invalid op failed schema parsing
    assert prj.load_node(proj, "n").params["a.t"].value == 5.0 and out.status is NodeStatus.needs_owner


def test_convergence_escalates_then_needs_owner_within_budget(proj):
    accept_all(proj)
    eng = FakeAsmEngine([dirty()])
    replies = [tool_reply("apply_change_orders", {"orders": [order(value=v)]}) for v in (6.0, 7.0, 6.5, 7.5, 6.2, 7.2)]
    llm = ScriptedLLM(replies)
    out = run_integrator(proj, "n", llm, "m", engine=eng, rebuild=rebuild_ok(proj), model_high="m:high")
    assert out.status is NodeStatus.needs_owner and out.rounds <= 6
    assert "converged without a clean result" in out.summary or "rounds used" in out.summary
    assert any(r["model"] == "m:high" for r in llm.requests)              # escalated
    assert any("escalated" in n for n in out.notes)
    assert out.failing and out.failing[0]["rule"] == "ASM-INT-01"


def test_llm_that_never_calls_tools_terminates(proj):
    accept_all(proj)
    from cadforge.loop.llm import reply
    llm = ScriptedLLM([reply("thinking about it")] * 100)
    out = run_integrator(proj, "n", llm, "m", engine=FakeAsmEngine([dirty()]), round_turns=8)
    assert out.status is NodeStatus.needs_owner and out.rounds <= 6 and len(llm.requests) <= 6 * 8


def test_auto_fix_orders_applied_before_llm(proj):
    accept_all(proj)
    from forge_interfaces.cad import ChangeOrder
    eng = FakeAsmEngine([dirty(), CLEAN])
    eng.fixes = [[ChangeOrder.model_validate(order(value=7.0))]]
    out = run_integrator(proj, "n", ScriptedLLM([]), "m", engine=eng, rebuild=rebuild_ok(proj))
    assert out.status is NodeStatus.frozen and prj.load_node(proj, "n").params["a.t"].value == 7.0


def test_check_fail_report_is_never_clean(proj):
    accept_all(proj)
    cf = asm_report("n", check_fail=["ASM-INT-01 a/b: OCCT failed; mesh fallback failed"])
    llm = ScriptedLLM([tool_reply("finish", {"status": "clean", "summary": "x"}),
                       tool_reply("finish", {"status": "needs_owner", "summary": "y"})])
    out = run_integrator(proj, "n", llm, "m", engine=FakeAsmEngine([cf]))
    assert out.status is NodeStatus.needs_owner and out.failing[-1]["rule"] == "CHECK-FAIL"


def test_owner_options_rules():
    rep = asm_report("n", findings=[overlap("a", "b", 3.0), finding("FDM-OVH-01", targets=["a"])])
    opts = owner_options(rep, [], True)
    assert opts[0].startswith("A) Allow a clearance_cut") and opts[1].startswith("B) Waive FDM-OVH-01")
    only_int = owner_options(asm_report("n", findings=[overlap("a", "b", 3.0)]), [], True)
    assert not any("Waive" in o for o in only_int) and 2 <= len(only_int) <= 3


def test_unbuilt_part_can_be_rebuilt_citing_check_fail(proj):
    accept(proj, "a")
    prj.write_json(proj.part_dir("b") / "builder_outcome.json",
                   {"status": "contract_issue", "contract_issue": {"problem": "stuck", "forced": True}})
    eng = FakeAsmEngine([asm_report("n", check_fail=["b: no built solid"]), CLEAN])
    llm = ScriptedLLM([tool_reply("apply_change_orders", {"orders": [
        {"op": "rebuild_part", "target": "b", "value": "x", "reason": "r", "rule_id": "missing_solid", "type": "x"},
        {"op": "rebuild_part", "target": "b", "value": "use a plain box", "reason": "not built",
         "rule_id": "CHECK-FAIL"}]})])
    out = run_integrator(proj, "n", llm, "m", engine=eng, rebuild=rebuild_ok(proj))
    assert out.status is NodeStatus.frozen
    first_user = [m["content"] for m in llm.requests[0]["messages"] if m["role"] == "user"][-1]
    assert '"contract_issue": {"problem": "stuck"' in first_user and "may cite CHECK-FAIL" in first_user
