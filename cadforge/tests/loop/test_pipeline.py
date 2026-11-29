"""Pipeline S0-S8: termination states, 0 false clean, checkpoint/resume after a crash, paused_backend, and the
deterministic mock-LLM mode end to end (E1 on the real plumbing engine, and the clean path on complete fakes)."""
from __future__ import annotations

import json

import pytest

from forge_interfaces.layout import ProjectLayout

from cadforge.loop import e1, pipeline
from cadforge.loop import project as prj
from cadforge.loop.engines import PlumbingAssemblyEngine, PlumbingPartEngine
from cadforge.loop.llm import PolicyLLM, ScriptedLLM, tool_reply
from cadforge.loop.testing import FakeAsmEngine, FakePartEngine, asm_report, build_report


def fakes(complete=True):
    return (FakePartEngine(lambda part, code, n: build_report(part, n), complete=complete),
            FakeAsmEngine([asm_report("stack")], complete=complete))


def seeded(tmp_path, variant="good") -> ProjectLayout:
    layout = ProjectLayout(tmp_path / f"e1_{variant}")
    e1.seed_e1(layout, variant)
    return layout


def test_e1_clean_path_with_complete_engines(tmp_path):
    layout = seeded(tmp_path)
    pe, ae = fakes()
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {}, engines=(pe, ae))
    assert res["status"] == "clean" and res["stage"] is None
    st = pipeline.load_state(layout)
    assert st["status"] == "done" and st["nodes"]["stack"]["status"] == "frozen"
    assert all(st["stages"][s]["state"] in ("done",) for s in pipeline.STAGES)
    assert len(pe.calls) == 3                                   # base, standoff_1, top_plate; instances reuse
    assert {st["parts"][f"standoff_{i}"]["status"] for i in (2, 3, 4)} == {"accepted"}
    jr = json.loads((layout.out_dir / "job_result.json").read_text())
    assert jr["status"] == "clean" and (layout.out_dir / "report.md").is_file()
    assert "assembly.step" in json.dumps(st["stages"]["s6_export"]["output"])


def test_incomplete_engine_job_is_never_clean(tmp_path):
    layout = seeded(tmp_path)
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {}, engines=fakes(complete=False))
    assert res["status"] == "needs_owner" and res["stage"] == "s5_root"
    assert res["options"][0].startswith("A) Re-run this node with the full core check engine")
    jr = json.loads((layout.out_dir / "job_result.json").read_text())
    assert jr["status"] == "needs_owner" and jr["options"] == res["options"]


@pytest.mark.slow
@pytest.mark.parametrize("variant", ["good", "neg"])
def test_e1_mock_on_plumbing_engine(tmp_path, variant):
    layout = seeded(tmp_path, variant)
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {"engine": "plumbing"},
                                engines=(PlumbingPartEngine(), PlumbingAssemblyEngine()))
    assert res["status"] == "needs_owner"                       # 0 false clean: the subset never certifies
    st = pipeline.load_state(layout)
    assert {r["status"] for r in st["parts"].values()} == {"accepted"}
    node = st["nodes"]["stack"]
    if variant == "good":
        assert node["n_errors"] == 0 and "cannot certify the node clean" in node["summary"]
    else:
        ints = [f for f in node["failing"] if f["rule"] == "ASM-INT-01"]
        assert len(ints) == 4 and all("46.7312" in f["msg"] for f in ints)
        assert [o[:3] for o in res["options"]] == ["A) ", "B) ", "C) "]
        assert res["options"][0].startswith("A) Re-run this node with the full core check engine")


def test_crash_mid_parts_then_resume_without_rebuilding_finished_parts(tmp_path):
    layout = seeded(tmp_path)
    pe, ae = fakes()
    policy = e1.mock_policy()

    def crashing(role, messages, kw):
        if role == "builder" and "`top_plate`" in messages[1]["content"]:
            raise RuntimeError("simulated kill -9")
        return policy(role, messages, kw)

    with pytest.raises(RuntimeError, match="simulated kill"):
        pipeline.run_pipeline(layout, PolicyLLM(crashing), {}, engines=(pe, ae))
    st = pipeline.load_state(layout)
    assert st["stages"]["s3_parts"]["state"] == "running"       # crashed mid-stage
    assert {p for p, r in st["parts"].items() if r["status"] == "accepted"} == {"base", "standoff_1"}
    builds_before = len(pe.calls)
    res = pipeline.run_pipeline(layout, PolicyLLM(policy), {}, engines=(pe, ae))
    assert res["status"] == "clean"
    rebuilt = [c[0] for c in pe.calls[builds_before:]]
    assert rebuilt == ["top_plate"]                              # finished parts were never rebuilt
    assert pipeline.load_state(layout)["stages"]["s3_parts"]["attempts"] == 2


def test_backend_down_pauses_then_resumes(tmp_path):
    layout = seeded(tmp_path)
    pe, ae = fakes()
    policy = e1.mock_policy()
    down = {"n": 0}

    def flaky(role, messages, kw):
        if role == "integrator" and down["n"] < 2:
            down["n"] += 1
            raise ConnectionRefusedError("ollama stopped")
        return policy(role, messages, kw)

    llm = PolicyLLM(flaky)
    import cadforge.loop.turns as turns
    orig = turns.TurnPolicy.__init__
    try:                                                          # make the health poll instant and failing
        def fast(self, *a, **k):
            orig(self, *a, **k)
            self.health, self.sleep, self.poll_max_s = (lambda: False), (lambda s: None), 10
        turns.TurnPolicy.__init__ = fast
        ae.script = [asm_report("stack", findings=[__import__("cadforge.loop.testing").loop.testing.overlap(
            "base", "top_plate", 5.0)]), asm_report("stack")]
        res = pipeline.run_pipeline(layout, llm, {}, engines=(pe, ae))
    finally:
        turns.TurnPolicy.__init__ = orig
    assert res["status"] == "paused_backend" and res["stage"] == "s5_root"
    st = pipeline.load_state(layout)
    assert st["status"] == "paused_backend" and st["stages"]["s5_root"]["state"] == "paused_backend"
    assert st["stages"]["s3_parts"]["state"] == "done"
    res2 = pipeline.run_pipeline(layout, PolicyLLM(policy), {}, engines=(pe, ae))
    assert res2["status"] == "clean"


def test_full_s0_to_s8_from_request_mock(tmp_path):
    layout = ProjectLayout(tmp_path / "from_request")
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {"request": e1.E1_REQUEST},
                                engines=fakes())
    assert res["status"] == "clean"
    assert layout.brief.is_file() and layout.project_yaml.is_file() and prj.load_node(layout, "stack").locked
    assert set(prj.node_names(layout)) == {"stack"} and layout.contract("standoff_4").is_file()
    st = pipeline.load_state(layout)
    assert st["stages"]["s1_plan"]["output"]["ok"] and st["stages"]["s2_interfaces"]["output"]["nodes"]["stack"]["ok"]


def test_planner_failure_ends_needs_owner(tmp_path):
    layout = ProjectLayout(tmp_path / "bad_plan")
    from forge_interfaces.yamlio import save_model
    save_model(layout.brief, e1.brief())
    pipeline.mark(layout, "s0_intake", "done", output={"seeded": True})
    llm = ScriptedLLM([tool_reply("propose_tree", {"yaml": "not: [valid"})] * 16 +
                      [tool_reply("finish", {"status": "needs_owner", "summary": "x"})] * 4)
    res = pipeline.run_pipeline(layout, llm, {"report_llm": False}, engines=fakes())
    assert res["status"] == "needs_owner" and res["stage"] == "s1_plan" and res["options"][0].startswith("A) ")


def test_open_questions_stop_at_intake(tmp_path):
    layout = ProjectLayout(tmp_path / "questions")
    brief = e1.brief().model_copy(update={"open_questions": ["How tall is the stack?"]})
    from forge_interfaces.yamlio import dump_model
    from cadforge.loop.llm import reply
    llm = ScriptedLLM([reply(json.dumps(dump_model(brief)))])
    res = pipeline.run_pipeline(layout, llm, {"request": "a stack", "report_llm": False}, engines=fakes())
    assert res["status"] == "needs_owner" and res["stage"] == "s0_intake"
    assert res["options"] == ["A) Answer: How tall is the stack?"]


def test_terminal_job_is_not_rerun_without_force(tmp_path):
    layout = seeded(tmp_path)
    pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {}, engines=fakes(complete=False))
    again = pipeline.run_pipeline(layout, ScriptedLLM([]), {}, engines=fakes())
    assert again["status"] == "needs_owner" and "already terminal" in again["note"]


def test_run_stage_rejects_unknown_stage(tmp_path):
    with pytest.raises(ValueError):
        pipeline.run_stage("s9_party", ProjectLayout(tmp_path), None, {})


def test_stage_roles_cover_all_stages():
    assert list(pipeline.STAGE_ROLE) == list(pipeline.STAGES)
