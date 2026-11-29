"""Engine selection/adapters (core stubs -> CHECK-FAIL, never a pass; hybrid = sandboxed exec + core stamping and
checks) and the P3 termination checker that the live gate uses."""
from __future__ import annotations

import pytest

from forge_interfaces.layout import ProjectLayout

from cadforge.loop import e1, pipeline
from cadforge.loop.engines import (CoreAssemblyEngine, CorePartEngine, HybridPartEngine, PlumbingAssemblyEngine,
                                   PlumbingPartEngine, core_status, select_engines)


def test_select_engines_kinds():
    assert isinstance(select_engines("plumbing")[0], PlumbingPartEngine)
    pe, ae = select_engines("hybrid")
    assert isinstance(pe, HybridPartEngine) and isinstance(ae, CoreAssemblyEngine) and pe.complete
    assert isinstance(select_engines("core")[0], CorePartEngine)
    assert not select_engines("plumbing")[0].complete and not select_engines("plumbing")[1].complete
    with pytest.raises(ValueError):
        select_engines("magic")
    assert set(core_status()) >= {"cadforge.runner.main", "cadforge.assemble.assemble"}


def _stub(*a, **k):
    raise NotImplementedError("stubbed for this test")


def test_core_part_engine_with_missing_core_is_check_fail(tmp_path, monkeypatch):
    import cadforge.sandbox
    monkeypatch.setattr(cadforge.sandbox, "run_sandboxed", _stub)
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    rep = CorePartEngine().build(layout, "base", e1.REFERENCE_BODIES["base"], 1)
    assert not rep.is_clean and rep.check_fail and "never a pass" in rep.check_fail[0]
    assert (layout.history("base", 1) / "body.py").is_file()


def test_core_assembly_engine_with_missing_core_is_check_fail(tmp_path, monkeypatch):
    import cadforge.assemble
    monkeypatch.setattr(cadforge.assemble, "assemble", _stub)
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    rep = CoreAssemblyEngine().assemble(layout, "stack")
    assert not rep.is_clean and rep.check_fail


@pytest.mark.slow
def test_hybrid_engine_stamps_through_the_core(tmp_path):
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    rep = HybridPartEngine().build(layout, "base", e1.REFERENCE_BODIES["base"], 1)
    assert rep.meta["engine"] == "hybrid" and rep.meta["complete"] is True
    assert rep.is_clean == (not rep.errors and not rep.check_fail and rep.exec_error is None)
    hole = 3.141592653589793 * (3.4 / 2) ** 2 * 5                     # ISO 273 M3 medium 3.4 through 5 mm
    assert rep.volume_mm3 == pytest.approx(12000.0 - 4 * hole, abs=1.0)  # the core stamped 4 clearance holes
    assert (layout.part_dir("base") / "part.brep").is_file()
    bad = HybridPartEngine().build(layout, "base", e1.BAD_BODY_BASE, 2)
    assert not bad.is_clean                                            # 70 mm wide: PART-SPEC-01 or CHECK-FAIL


# --------------------------------------------------------------------------------------------- gate checker
def _state(layout, **kw):
    st = pipeline.load_state(layout)
    st.update(kw)
    pipeline.save_state(layout, st)


def test_check_termination_flags_false_clean(tmp_path):
    layout = ProjectLayout(tmp_path / "g")
    (layout.out_dir).mkdir(parents=True)
    (layout.out_dir / "report.md").write_text("x")
    _state(layout, engine={"complete": False}, parts={"a": {"status": "accepted", "builds": 1, "turns": 2}},
           nodes={"n": {"status": "needs_owner", "rounds": 1, "complete": False}})
    v = e1.check_termination(layout, {"status": "clean"})
    assert any("FALSE CLEAN" in x for x in v)
    assert e1.check_termination(layout, {"status": "needs_owner", "options": ["A) x", "B) y"]}) == []
    assert e1.check_termination(layout, {"status": "needs_owner", "options": ["x"]})
    assert e1.check_termination(layout, {"status": "running"})


def test_check_termination_flags_budget_overrun(tmp_path):
    layout = ProjectLayout(tmp_path / "g")
    (layout.out_dir).mkdir(parents=True)
    (layout.out_dir / "report.md").write_text("x")
    _state(layout, engine={"complete": True}, parts={"a": {"status": "needs_integrator", "builds": 9, "turns": 3}},
           nodes={"n": {"status": "needs_owner", "rounds": 7}})
    v = e1.check_termination(layout, {"status": "needs_owner", "options": ["A) x"]})
    assert any("over budget: builds 9" in x for x in v) and any("7 rounds" in x for x in v)


@pytest.mark.slow
def test_e1_mock_on_hybrid_engine_terminates_correctly(tmp_path):
    """End to end through the REAL core checks (features, part rules, A0-A14): whatever the core's verdict, the job
    terminates correctly and can only be clean with complete engines and frozen nodes."""
    from cadforge.loop.engines import CoreAssemblyEngine
    from cadforge.loop.llm import PolicyLLM
    layout = ProjectLayout(tmp_path / "e1_hybrid")
    e1.seed_e1(layout)
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {"report_llm": False},
                                engines=(HybridPartEngine(), CoreAssemblyEngine()))
    assert e1.check_termination(layout, res) == []
    st = pipeline.load_state(layout)
    assert st["engine"]["complete"] is True
    for p in ("base", "standoff_1", "top_plate"):              # the reference bodies pass the core part checks
        assert st["parts"][p]["status"] == "accepted", (p, st["parts"][p])
