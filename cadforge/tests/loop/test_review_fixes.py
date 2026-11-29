"""Regression tests for the cadloop review findings (one section per finding): S6 export verdict, escalation restore,
instance geometry, sub-assembly freeze through the core (two-level S4 -> S5 on the hybrid engine), FCStd App::Link
audit, STL/3MF rule lists + mesh holes, PART-SPEC-02 last accepted volume, the core part adapter, health-polled
connection retries, IntakeFailed, LLM owner options, S8 numbers and the Windows job-object sandbox."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from forge_interfaces.cad import NodeStatus, PartStatus
from forge_interfaces.findings import CheckReport, Finding, Level, Severity
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import save_model

from cadforge.loop import acceptance, e1, pipeline
from cadforge.loop import project as prj
from cadforge.loop.engines import (CorePartEngine, HybridPartEngine, PlumbingAssemblyEngine, PlumbingPartEngine,
                                   plumbing_apply, select_engines)
from cadforge.loop.integrator import _restore, _snapshot, owner_options, run_integrator
from cadforge.loop.llm import PolicyLLM, ScriptedLLM, reply, tool_reply
from cadforge.loop.testing import FakeAsmEngine, FakePartEngine, accept, asm_report, build_report, finding, overlap


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def seeded(tmp_path, variant="good") -> ProjectLayout:
    layout = ProjectLayout(tmp_path / f"e1_{variant}")
    e1.seed_e1(layout, variant)
    return layout


def fakes(**asm):
    return (FakePartEngine(lambda part, code, n: build_report(part, n)), FakeAsmEngine([asm_report("stack")], **asm))


# =========================================================================== 1. S6 uses the A15/A16 export verdict
def _fake_export_node(status="clean", findings=(), fcstd=True, exc=None):
    def export_node(layout, node, formats, **kw):
        if exc is not None:
            raise exc
        out = layout.node_out(node)
        out.mkdir(parents=True, exist_ok=True)
        (out / "assembly.step").write_text("ISO-10303-21;", encoding="utf-8")
        paths = {"step": out / "assembly.step"}
        if fcstd:
            (out / "assembly.FCStd").write_text("x", encoding="utf-8")
            paths["fcstd"] = out / "assembly.FCStd"
        rep = CheckReport(subject=f"{node}:export", level=Level.exp, findings=list(findings), meta={"status": status})
        paths["checks"] = save_model(out / "export_checks.json", rep)
        return paths
    return export_node


@dataclass
class _ExportingAsm(FakeAsmEngine):
    export = PlumbingAssemblyEngine.export            # the REAL adapter (CoreAssemblyEngine inherits it)


def _a15_error() -> Finding:
    return Finding(rule="EXP-STEP-01", severity=Severity.ERROR, src=["harness"], conf="V", level=Level.exp,
                   targets=["assembly.step"], msg="A15: re-imported STEP leaf volumes differ by 3 %")


def _run_export_case(tmp_path, monkeypatch, **kw):
    import cadforge.export as cexp
    monkeypatch.setattr(cexp, "export_node", _fake_export_node(**kw))
    layout = seeded(tmp_path)
    pe = FakePartEngine(lambda part, code, n: build_report(part, n))
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {"report_llm": False},
                                engines=(pe, _ExportingAsm([asm_report("stack")])))
    st = pipeline.load_state(layout)
    jr = json.loads((layout.out_dir / "job_result.json").read_text(encoding="utf-8"))
    return res, st, jr


def test_s6_a15_failure_is_never_clean(tmp_path, monkeypatch):
    res, st, jr = _run_export_case(tmp_path, monkeypatch, status="not-clean", findings=[_a15_error()])
    assert res["status"] == "needs_owner" and res["stage"] == "s6_export" and jr["status"] == "needs_owner"
    out = st["stages"]["s6_export"]["output"]
    assert out["export_status"] == "not-clean" and out["export_blocking"][0]["rule"] == "EXP-STEP-01"
    assert res["options"][0].startswith("A) ") and "EXP-STEP-01" in res["options"][0]


def test_s6_blocking_finding_overrides_a_clean_status(tmp_path, monkeypatch):
    res, _st, jr = _run_export_case(tmp_path, monkeypatch, status="clean", findings=[_a15_error()])
    assert res["status"] == "needs_owner" and jr["status"] == "needs_owner"


def test_s6_clean_no_fcstd_comes_from_the_report_not_a_missing_key(tmp_path, monkeypatch):
    res, st, _jr = _run_export_case(tmp_path, monkeypatch, status="clean-no-fcstd", fcstd=False)
    assert res["status"] == "clean-no-fcstd"
    res2, _st, _jr = _run_export_case(tmp_path / "b", monkeypatch, status="not-clean", fcstd=False)
    assert res2["status"] == "needs_owner"                    # no fcstd AND A15 not passed: not clean-no-fcstd


def test_s6_export_crash_ends_failed_not_running(tmp_path, monkeypatch):
    res, st, jr = _run_export_case(tmp_path, monkeypatch, exc=RuntimeError("OCCT died"))
    assert res["status"] == "failed" and jr["status"] == "failed"
    assert st["stages"]["s6_export"]["state"] == "failed" and "OCCT died" in st["stages"]["s6_export"]["output"]["error"]


def test_s6_unverified_export_is_not_clean(tmp_path):
    layout = seeded(tmp_path)
    pe, ae = fakes(export_status=None)                        # an engine whose export did not run A15/A16
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy()), {"report_llm": False}, engines=(pe, ae))
    assert res["status"] == "needs_owner" and "A15/A16 were not evaluated" in res["options"][0]


# =========================================================================== 2. escalation restore keeps files consistent
def test_snapshot_restore_brings_back_the_solid_and_drops_newer_acceptances(proj):
    for p, txt in (("a", "A1"), ("b", "B1")):
        proj.part_dir(p).mkdir(parents=True, exist_ok=True)
        (proj.part_dir(p) / "part.brep").write_text(txt, encoding="utf-8")
    accept(proj, "a")
    _snapshot(proj, "n", ["a", "b"])
    (proj.part_dir("a") / "part.brep").write_text("A2-failed-build", encoding="utf-8")
    accept(proj, "b")                                        # accepted AFTER the snapshot
    assert _restore(proj, "n")
    assert (proj.part_dir("a") / "part.brep").read_text(encoding="utf-8") == "A1"
    assert not (proj.part_dir("b") / "accepted.json").exists()
    assert acceptance.verify(proj, "a")[0] is not None and acceptance.verify(proj, "b")[0] is None


def test_a_stale_solid_blocks_the_freeze(proj):
    for p in ("a", "b"):
        proj.part_dir(p).mkdir(parents=True, exist_ok=True)
        (proj.part_dir(p) / "part.brep").write_text(p, encoding="utf-8")
        accept(proj, p)
    (proj.part_dir("a") / "part.brep").write_text("a later build that failed", encoding="utf-8")
    llm = ScriptedLLM([tool_reply("finish", {"status": "clean", "summary": "x"}),
                       tool_reply("finish", {"status": "needs_owner", "summary": "y"})])
    out = run_integrator(proj, "n", llm, "m", engine=FakeAsmEngine([asm_report("n")]))
    assert out.status is NodeStatus.needs_owner
    first_user = [m["content"] for m in llm.requests[0]["messages"] if m["role"] == "user"][-1]
    assert "parts/a/part.brep is not build 1" in first_user
    assert "finish(clean) rejected" in llm.requests[1]["messages"][-1]["content"]


def test_changed_params_after_acceptance_block_the_freeze(proj):
    accept(proj, "a")
    accept(proj, "b")
    spec = prj.load_node(proj, "n")
    spec.params["a.t"] = spec.params["a.t"].model_copy(update={"value": 6.0})   # edited behind the loop's back
    prj.save_node(proj, "n", spec)
    rec, why = acceptance.verify(proj, "a")
    assert rec is None and "changed after build 1" in why
    out = run_integrator(proj, "n", ScriptedLLM([tool_reply("finish", {"status": "needs_owner", "summary": "y"})]),
                         "m", engine=FakeAsmEngine([asm_report("n")]))
    assert out.status is NodeStatus.needs_owner


@dataclass
class _CompletePlumbing(PlumbingPartEngine):         # stands in for the hybrid/core part engine (complete=True)
    name: str = "complete-standin"
    complete: bool = True


@pytest.mark.slow
def test_escalation_restore_never_freezes_a_failed_later_build(tmp_path):
    """The review repro: round 1 rebuilds `base` into build 2 (FDM-HOLE-01), the escalation restores build 1, a
    later set_param fixes the node. The frozen node must use build 1's solid (the one that passed its checks)."""
    from forge_interfaces.findings import Level as Lv

    from cadforge.loop.builder import BuilderBudget
    layout = seeded(tmp_path)
    ctx = pipeline.make_ctx(layout, PolicyLLM(e1.mock_policy()), {"report_llm": False},
                            engines=(_CompletePlumbing(), PlumbingAssemblyEngine()))
    pipeline._s3(ctx)

    def verdict(n):
        d = prj.load_node(layout, "stack").params["standoff.d"].value
        f = [finding("ASM-CLR-01", targets=["standoff_1", "top_plate"], level=Lv.asm, shortfall_mm=0.1)] \
            if d == 6.0 else []
        return asm_report("stack", findings=f)
    bad_base = ("result = (cq.Workplane('XY').box(60, 40, P['base.t'], centered=(True, True, False))\n"
                "          .faces('>Z').workplane().center(10, 0).hole(1.5))\n")
    ctx.llm = ScriptedLLM([tool_reply("build_part", {"code": bad_base})])
    ctx.cfg.builder_budget = BuilderBudget(builds=1, turns=1)
    integ = ScriptedLLM([
        tool_reply("apply_change_orders", {"orders": [{"op": "rebuild_part", "target": "base", "value": "add a vent",
                                                       "reason": "r", "rule_id": "ASM-CLR-01"}]}),
        tool_reply("assemble", {}),
        tool_reply("apply_change_orders", {"orders": [{"op": "set_param", "target": "standoff.d", "value": 5.5,
                                                       "reason": "r", "rule_id": "ASM-CLR-01"}]})])
    out = run_integrator(layout, "stack", integ, "m", 6, engine=FakeAsmEngine(verdict),
                         rebuild=pipeline.make_rebuild(ctx), round_turns=1)
    assert any("restored best=True" in n for n in out.notes)
    rep2 = json.loads((layout.history("base", 2) / "report.json").read_text(encoding="utf-8"))
    assert any(f["rule"] == "FDM-HOLE-01" for f in rep2["findings"])      # build 2 really failed
    live = sha(layout.part_dir("base") / "part.brep")
    assert live != sha(layout.history("base", 2) / "part.brep")           # never the failed build
    if out.status is NodeStatus.frozen:
        acc = prj.read_json(layout.part_dir("base") / "accepted.json")
        assert live == sha(layout.history("base", acc["build"]) / "part.brep")
        assert all(acceptance.verify(layout, p)[0] for p in prj.load_node(layout, "stack").parts)


# =========================================================================== 3. instances follow their prototype
def _od(layout, p):
    from cadforge.loop import geom as G
    b = G.bbox(G.load_brep(layout.part_dir(p) / "part.brep"))
    return round(b[1][0] - b[0][0], 3)


@pytest.mark.slow
def test_instances_get_the_rebuilt_prototype_solid_once(tmp_path):
    layout = seeded(tmp_path)
    ctx = pipeline.make_ctx(layout, PolicyLLM(e1.mock_policy()), {"report_llm": False},
                            engines=(PlumbingPartEngine(), PlumbingAssemblyEngine()))
    pipeline._s3(ctx)
    so = [f"standoff_{i}" for i in (1, 2, 3, 4)]
    assert {_od(layout, p) for p in so} == {6.0}
    from forge_interfaces.cad import ChangeOrder
    o = ChangeOrder.model_validate({"op": "set_param", "target": "standoff.d", "value": 5.5, "reason": "r",
                                    "rule_id": "ASM-CLR-01"})
    eff = plumbing_apply(layout, "stack", [o])
    assert eff["dirty"] == {"standoff_1": None}                             # 4 dirty parts -> 1 prototype build
    assert (layout.part_dir("standoff_1") / "accepted_prev.json").is_file()  # retired, not deleted
    ctx.llm = None
    assert pipeline.make_rebuild(ctx)("standoff_1", None) is PartStatus.accepted
    assert {p: _od(layout, p) for p in so} == {p: 5.5 for p in so}
    assert sorted(int(x.name) for x in (layout.part_dir("standoff_1") / "history").iterdir()) == [1, 2]
    assert all(acceptance.verify(layout, p)[0] for p in so)


def test_integrator_rebuilds_an_instance_through_its_prototype_once(tmp_path):
    layout = seeded(tmp_path)
    for p in prj.load_node(layout, "stack").parts:
        if not prj.instance_of(layout, p):
            accept(layout, p)
    calls = []

    def rebuild(part, instr):
        calls.append((part, instr))
        accept(layout, part)
        return PartStatus.accepted
    llm = ScriptedLLM([tool_reply("apply_change_orders", {"orders": [
        {"op": "set_param", "target": "standoff.d", "value": 5.5, "reason": "r", "rule_id": "ASM-INT-01"},
        {"op": "rebuild_part", "target": "standoff_3", "value": "thinner", "reason": "r", "rule_id": "ASM-INT-01"}]})])
    out = run_integrator(layout, "stack", llm, "m",
                         engine=FakeAsmEngine([asm_report("stack", findings=[overlap("standoff_3", "top_plate", 1.0)]),
                                               asm_report("stack")]), rebuild=rebuild)
    assert calls == [("standoff_1", "thinner")] and out.status is NodeStatus.frozen


def test_move_port_on_an_instance_is_rejected_and_a_prototype_move_reaches_its_instances(tmp_path):
    layout = seeded(tmp_path)
    from forge_interfaces.cad import ChangeOrder
    eng = FakeAsmEngine([asm_report("stack")])
    mk = lambda t: ChangeOrder.model_validate({"op": "move_port", "target": t, "value": [0, 0, 9.5],  # noqa: E731
                                               "reason": "r", "rule_id": "ASM-INT-01"})
    v = eng.validate_orders(layout, "stack", [mk("standoff_2.top")], {"ASM-INT-01"})
    assert not v.ok and "instance of standoff_1" in v.findings[0].msg
    assert eng.validate_orders(layout, "stack", [mk("standoff_1.top")], {"ASM-INT-01"}).ok
    plumbing_apply(layout, "stack", [mk("standoff_1.top")])
    assert {tuple(prj.load_contract(layout, f"standoff_{i}").ports["top"].origin) for i in (1, 2, 3, 4)} == \
        {(0.0, 0.0, 9.5)}


# =========================================================================== 4. sub-assemblies freeze through the core
def _two_level(tmp_path, head_pockets=True) -> ProjectLayout:
    from cadforge.assemble import _profile_for
    from cadforge.assembly import refs
    from cadforge.assembly.sizes import default_sizes
    sz, pf = default_sizes(), _profile_for("default")
    lay = refs.write_e1(tmp_path, sz, pf, name="kid")
    refs.write_deck(lay, sz, pf, child="kid", name="top", head_pockets=head_pockets)
    for p in ("base", "so0", "so1", "so2", "so3", "plate", "deck"):
        (lay.part_dir(p) / "part.brep").unlink()                    # the builder loops make them
    for s in ("s0_intake", "s1_plan", "s2_interfaces"):
        pipeline.mark(lay, s, "done", output={"seeded": "core two-level reference"})
    return lay


TWO_LEVEL_BODIES = {"base": "result = cq.Workplane().box(60, 40, 5, centered=(True, True, False))\n",
                    "plate": "result = cq.Workplane().box(60, 40, 5, centered=(True, True, False))\n",
                    "deck": "result = cq.Workplane().box(100, 80, 5, centered=(True, True, False))\n",
                    **{f"so{i}": "result = cq.Workplane().circle(3).extrude(10)\n" for i in range(4)}}


@pytest.mark.slow
def test_two_level_project_s4_freezes_the_child_and_s5_assembles_it_on_hybrid(tmp_path):
    from cadforge.assembly.scene import load_scene
    from cadforge.loop.engines import CoreAssemblyEngine
    lay = _two_level(tmp_path)
    res = pipeline.run_pipeline(lay, PolicyLLM(e1.mock_policy(TWO_LEVEL_BODIES)), {"report_llm": False},
                                engines=(HybridPartEngine(), CoreAssemblyEngine()))
    st = pipeline.load_state(lay)
    assert st["nodes"]["kid"]["status"] == "frozen" and st["nodes"]["top"]["status"] == "frozen", st["nodes"]
    assert (lay.node_out("kid") / "interface.json").is_file() and (lay.node_out("kid") / "assembly.step").is_file()
    assert prj.read_json(lay.node_out("kid") / "freeze.json")["engine_freeze"]["core"] is True
    assert load_scene(lay, "top").load_errors == []                        # the parent loads the frozen child
    s6 = st["stages"]["s6_export"]["output"]
    assert s6["export_status"] in ("clean", "clean-no-fcstd") and not s6["export_blocking"]
    assert res["status"] == s6["export_result"] and e1.check_termination(lay, res) == []


@pytest.mark.slow
def test_two_level_overlap_across_the_boundary_is_never_clean(tmp_path):
    from cadforge.loop.engines import CoreAssemblyEngine
    lay = _two_level(tmp_path, head_pockets=False)                         # E1 screw heads hit the deck
    res = pipeline.run_pipeline(lay, PolicyLLM(e1.mock_policy(TWO_LEVEL_BODIES)), {"report_llm": False},
                                engines=(HybridPartEngine(), CoreAssemblyEngine()))
    st = pipeline.load_state(lay)
    assert st["nodes"]["kid"]["status"] == "frozen"
    assert res["status"] == "needs_owner" and res["stage"] == "s5_root"
    assert any(f["rule"] == "ASM-INT-01" for f in st["nodes"]["top"]["failing"])
    assert "s6_export" not in st["stages"] or st["stages"]["s6_export"]["output"].get("skipped")


# =========================================================================== 5. FCStd with FreeCAD 1.0 Assembly links
@pytest.mark.freecad
def test_check_fcstd_assembly_with_app_links(freecadcmd_path, tmp_path, capsys):
    from cadforge.cli import main
    out = tmp_path / "asm_links.FCStd"
    script = tmp_path / "mk.py"
    script.write_text(f"""OUT = {str(out)!r}
import FreeCAD as App, Part
doc = App.newDocument("asm_links")
b1 = doc.addObject("Part::Box", "Body1")
b2 = doc.addObject("Part::Box", "Body2")
b2.Placement = App.Placement(App.Vector(0, 0, 50), App.Rotation())       # overridden by its link
asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
asm.Placement = App.Placement(App.Vector(0, 200, 0), App.Rotation())
l1 = asm.newObject("App::Link", "Body1_link"); l1.LinkedObject = b1
l2 = asm.newObject("App::Link", "Body2_link"); l2.LinkedObject = b2
l2.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation())
e = doc.addObject("Part::Box", "E"); e.Placement = App.Placement(App.Vector(300, 0, 0), App.Rotation())
sk = doc.addObject("Sketcher::SketchObject", "Sk")
sk.AttachmentSupport = [(e, "Face6")]
sk.MapMode = "FlatFace"
doc.recompute()
doc.saveAs(OUT)
""", encoding="utf-8")
    subprocess.run([freecadcmd_path, str(script)], capture_output=True, timeout=180)
    assert out.is_file()
    rc = main(["check", str(out), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    names = sorted(s["name"] for s in rep["meta"]["solids"])
    assert rc == 1 and names == ["Body1_link", "Body2_link", "E"]         # links resolved; E kept (attachment)
    assert sorted(rep["meta"]["link_targets"]) == ["Body1", "Body2"]       # definitions, not extra solids
    ints = [f for f in rep["findings"] if f["rule"] == "ASM-INT-01"]
    assert len(ints) == 1 and ints[0]["measured"]["overlap_mm3"] == pytest.approx(500.0, abs=1e-3)
    assert ints[0]["at"][1] == pytest.approx(205.0)                        # the Assembly's global placement


# =========================================================================== 6. STL/3MF: what ran is what is listed
@pytest.fixture(scope="module")
def hole_files(tmp_path_factory):
    import cadquery as cq
    d = tmp_path_factory.mktemp("holes")
    out = {}
    for name, dia in (("hole15", 1.5), ("hole3", 3.0)):
        s = cq.Workplane().box(20, 20, 5, centered=(True, True, False)).faces(">Z").workplane().hole(dia)
        for ext in ("stl", "step"):
            cq.exporters.export(s, str(d / f"{name}.{ext}"))
            out[f"{name}.{ext}"] = d / f"{name}.{ext}"
    return out


def test_stl_small_hole_is_found_by_the_mesh_check(hole_files, capsys):
    from cadforge.cli import main
    rc = main(["check", str(hole_files["hole15.stl"]), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    holes = [f for f in rep["findings"] if f["rule"] == "FDM-HOLE-01"]
    assert rc == 1 and len(holes) == 1 and holes[0]["measured"]["d"] == pytest.approx(1.5, abs=0.01)
    assert "FDM-HOLE-01 (mesh: round vertical holes only)" in rep["meta"]["rules_evaluated"]
    rc = main(["check", str(hole_files["hole3.stl"]), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    assert rc == 0 and not rep["findings"]


def test_rules_evaluated_follow_the_process_and_solid_count(hole_files, capsys):
    from cadforge.cli import main
    main(["check", str(hole_files["hole15.step"]), "--json", "--engine", "builtin", "--process", "cnc"])
    rep = json.loads(capsys.readouterr().out)
    assert not any(r.startswith("FDM-") for r in rep["meta"]["rules_evaluated"])
    assert any(r.startswith("CNC-*") for r in rep["meta"]["rules_not_evaluated"])
    assert not any(r.startswith("ASM-INT-01") for r in rep["meta"]["rules_evaluated"])   # one solid: no pairs


def _write_3mf(path: Path, items: list[tuple[str, object, str | None]], unit: str = "millimeter",
               doctype: str = "") -> Path:
    """Minimal 3MF core-spec file: one object per (name, trimesh, transform) build item."""
    import zipfile
    objs, build = [], []
    for i, (name, m, tr) in enumerate(items, 1):
        vs = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in m.vertices)
        ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
        objs.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>{vs}</vertices>'
                    f'<triangles>{ts}</triangles></mesh></object>')
        build.append(f'<item objectid="{i}"' + (f' transform="{tr}"' if tr else "") + "/>")
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>{doctype}<model unit="{unit}" '
           f'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>{"".join(objs)}'
           f'</resources><build>{"".join(build)}</build></model>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", xml)
    return path


def test_mesh_pairs_are_listed_as_not_evaluated(tmp_path, capsys):
    import trimesh

    from cadforge.cli import main
    from cadforge.loop.checkfile import load_3mf
    box = trimesh.creation.box((10, 10, 10))
    f = _write_3mf(tmp_path / "two.3mf", [("o", box, None), ("o", box, "1 0 0 0 1 0 0 0 1 5 0 0")])
    sols = load_3mf(f)
    assert [n for n, _ in sols] == ["o", "o#2"] and sols[1][1].bounds[0][0] == pytest.approx(0.0)  # translated +5
    main(["check", str(f), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    assert rep["meta"]["n_solids"] == 2
    assert "ASM-INT-01 (STL/3MF: no pair checks)" in rep["meta"]["rules_not_evaluated"]
    assert not any(r.startswith("ASM-INT-01") for r in rep["meta"]["rules_evaluated"])
    inch = load_3mf(_write_3mf(tmp_path / "inch.3mf", [("o", box, None)], unit="inch"))
    assert inch[0][1].extents[0] == pytest.approx(254.0)


def test_3mf_with_a_dtd_is_refused_not_parsed(tmp_path, capsys):
    import trimesh

    from cadforge.cli import main
    f = _write_3mf(tmp_path / "dtd.3mf", [("o", trimesh.creation.box((10, 10, 10)), None)],
                   doctype='<!DOCTYPE model [<!ENTITY a "aaaaaaaaaa">]>')
    assert main(["check", str(f), "--engine", "builtin"]) == 2
    assert "DTD" in capsys.readouterr().err


def test_3mf_hole_is_checked(tmp_path, capsys):
    import cadquery as cq

    from cadforge.cli import main
    s = cq.Workplane().box(20, 20, 5, centered=(True, True, False)).faces(">Z").workplane().hole(1.5)
    cq.exporters.export(s, str(tmp_path / "h.3mf"))
    rc = main(["check", str(tmp_path / "h.3mf"), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    assert rc == 1 and [f["rule"] for f in rep["findings"]] == ["FDM-HOLE-01"]


def test_mesh_hole_detector_shapes():
    import cadquery as cq
    import trimesh

    from cadforge.loop import geom as G

    def holes(w):
        import tempfile
        p = Path(tempfile.mkdtemp()) / "m.stl"
        cq.exporters.export(w, str(p))
        return sorted(h["d"] for h in G.mesh_vertical_holes(trimesh.load(str(p), force="mesh")))
    blk = lambda h=5: cq.Workplane().box(20, 20, h, centered=(True, True, False))   # noqa: E731
    assert holes(blk().faces(">Z").workplane().pushPoints([(-5, 0), (5, 0)]).hole(1.0)) == [1.0, 1.0]
    assert holes(blk().faces(">Z").workplane().rect(1.5, 1.5).cutThruAll()) == []           # square: not round
    assert holes(blk().faces(">Z").workplane().slot2D(6, 1.5).cutThruAll()) == []           # slot: not round
    assert holes(blk(10).faces(">Z").workplane().center(5, 5).hole(1.2, 3)) == [pytest.approx(1.2, abs=0.01)]
    island = blk().faces(">Z").workplane().hole(8).union(cq.Workplane().circle(1).extrude(5))
    assert holes(island) == [pytest.approx(8.0, abs=0.01)]                                 # the boss is material


# =========================================================================== 7. PART-SPEC-02 last accepted volume
def test_acceptance_record_and_last_volume_only_for_an_unchanged_contract(proj):
    fp = FakePartEngine([build_report("a", 1).model_copy(update={"volume_mm3": 500.0})])
    rep = fp.build(proj, "a", "result = 1", 1)
    rec = acceptance.accept_build(proj, "a", rep, "fake", True)
    assert rec["volume_mm3"] == 500.0 and rec["contract_hash"].startswith("sha256:")
    c = prj.load_contract(proj, "a")
    params, _ = prj.resolve_params(proj, "a", c)
    assert acceptance.retire(proj, "a") and not (proj.part_dir("a") / "accepted.json").exists()
    assert acceptance.last_accepted_volume(proj, "a", c, params) == 500.0              # kept across a re-entry
    assert acceptance.last_accepted_volume(proj, "a", c, {**params, "a.t": 6.0}) is None  # params changed


@pytest.mark.slow
def test_hybrid_rebuild_with_deleted_material_fails_part_spec_02(tmp_path):
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    eng = HybridPartEngine()
    r1 = eng.build(layout, "base", e1.REFERENCE_BODIES["base"], 1)
    assert r1.is_clean
    acceptance.accept_build(layout, "base", r1, eng.name, True)
    acceptance.retire(layout, "base")                       # rebuild_part re-entry, contract unchanged
    hollow = ("result = (cq.Workplane('XY').box(60, 40, 5, centered=(True, True, False))\n"
              "          .faces('>Z').shell(-1.2))\n")
    r2 = eng.build(layout, "base", hollow, 2)
    assert r2.meta["last_accepted_volume"] == pytest.approx(r1.volume_mm3)
    drop = [f for f in r2.errors if f.rule == "PART-SPEC-02" and "volume_ratio" in f.measured]
    assert drop and drop[0].measured["volume_ratio"] < 0.5 and not r2.is_clean


def test_builder_retires_an_earlier_acceptance(proj):
    accept(proj, "a")
    from cadforge.loop.builder import BuilderBudget, ModelLadder, run_builder
    eng = FakePartEngine([build_report("a", 2, exec_error="NameError: x")])
    out = run_builder(proj, "a", ScriptedLLM([tool_reply("build_part", {"code": "x"})]), ModelLadder.single("m"),
                      BuilderBudget(builds=1, turns=1), engine=eng, history_offset=1)
    assert out.status is PartStatus.needs_integrator
    assert not (proj.part_dir("a") / "accepted.json").exists() and (proj.part_dir("a") / "accepted_prev.json").is_file()


# =========================================================================== 8. core part adapter
def _sandbox_result(wd, **kw):
    from forge_interfaces.sandbox import SandboxResult
    return SandboxResult(**{"returncode": 0, "timed_out": False, "stdout": "", "stderr": "", "wall_s": 1.0,
                            "workdir": str(wd), "backend": "bwrap", "enforced": ["timeout"], **kw})


def test_core_part_engine_timeout_is_an_exec_failure(tmp_path, monkeypatch):
    import cadforge.sandbox
    monkeypatch.setattr(cadforge.sandbox, "run_sandboxed",
                        lambda spec: _sandbox_result(tmp_path / "wd", returncode=None, timed_out=True, wall_s=120.0))
    (tmp_path / "wd").mkdir()
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    rep = CorePartEngine().build(layout, "base", "while True: pass\n", 1)
    assert rep.exec_error and "timeout" in rep.exec_error and not rep.is_clean
    assert any(f.rule == "PART-EXEC-01" for f in rep.findings)
    assert not (layout.part_dir("base") / "part.brep").exists()


def test_core_part_engine_without_a_runner_report_is_an_exec_failure(tmp_path, monkeypatch):
    import cadforge.sandbox
    (tmp_path / "wd").mkdir()
    monkeypatch.setattr(cadforge.sandbox, "run_sandboxed", lambda spec: _sandbox_result(tmp_path / "wd", returncode=1))
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    rep = CorePartEngine().build(layout, "base", "result = 1\n", 1)
    assert not rep.is_clean and "no report.json" in rep.exec_error


@pytest.mark.slow
def test_core_part_engine_writes_the_stamped_solid(tmp_path, monkeypatch):
    """A runner that produced part.brep: stamping + checks run in the trusted subprocess and the STAMPED solid
    lands in history/<n> and parts/<p> (what the core assembler loads)."""
    import cadquery as cq

    import cadforge.sandbox

    def fake_runner(spec):
        wd = tmp_path / "wd"
        wd.mkdir(exist_ok=True)
        cq.Workplane().box(60, 40, 5, centered=(True, True, False)).val().exportBrep(str(wd / "part.brep"))
        (wd / "report.json").write_text("{}", encoding="utf-8")
        return _sandbox_result(wd)
    monkeypatch.setattr(cadforge.sandbox, "run_sandboxed", fake_runner)
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, mark_stages=False)
    rep = CorePartEngine().build(layout, "base", e1.REFERENCE_BODIES["base"], 1)
    assert rep.meta["engine"] == "core" and rep.volume_mm3 < 12000.0 - 1.0          # holes were stamped
    assert sha(layout.part_dir("base") / "part.brep") == sha(layout.history("base", 1) / "part.brep")


def test_auto_never_selects_the_unverified_core_adapter(monkeypatch):
    import cadforge.loop.engines as E
    monkeypatch.setattr(E, "core_status", lambda: {k: True for k in ("cadforge.runner.main", "cadforge.sandbox.run_"
                                                                     "sandboxed", *E._HYBRID_NEEDS)})
    assert isinstance(select_engines("auto")[0], HybridPartEngine) and not isinstance(select_engines("auto")[0],
                                                                                      CorePartEngine)
    monkeypatch.setattr(E, "CORE_ADAPTER_VERIFIED", True)
    assert isinstance(select_engines("auto")[0], CorePartEngine)


# =========================================================================== 9. connection refused waits for health
def test_llm_turn_polls_health_until_the_backend_is_back():
    from cadforge.loop.turns import TurnPolicy, llm_turn
    state = {"health": [False, False, True], "sleeps": []}
    llm = ScriptedLLM([ConnectionRefusedError("restarting"), reply("ok")])
    pol = TurnPolicy(health=lambda: state["health"].pop(0), sleep=state["sleeps"].append, poll_s=5, poll_max_s=300)
    t = llm_turn(llm, [{"role": "user", "content": "x"}], model="m", temperature=0, policy=pol)
    assert t.result["content"] == "ok" and "retried_connection" in t.flags and state["sleeps"] == [5, 5, 5]


class _HealthyPolicyLLM(PolicyLLM):
    """A client with a health probe (like OllamaClient): the integrator's first call is refused while the backend
    restarts; healthy() turns True on the 3rd probe."""

    def __init__(self, policy):
        super().__init__(policy)
        self.probes = 0
        self.refused = False

    def healthy(self) -> bool:
        self.probes += 1
        return self.probes >= 3

    def chat(self, messages, **kw):
        if self.role_of(messages) == "integrator" and not self.refused:
            self.refused = True
            raise ConnectionRefusedError("llama-swap restarting")
        return super().chat(messages, **kw)


def test_pipeline_rides_out_a_backend_restart(tmp_path):
    layout = seeded(tmp_path)
    pe, ae = fakes()
    ae.script = [asm_report("stack", findings=[overlap("base", "top_plate", 5.0)]), asm_report("stack")]
    llm = _HealthyPolicyLLM(e1.mock_policy())
    ctx = pipeline.make_ctx(layout, llm, {"poll_s": 0.01}, engines=(pe, ae))
    assert ctx.policy().health == llm.healthy and ctx.policy().poll_s == 0.01
    assert pipeline.make_ctx(layout, PolicyLLM(e1.mock_policy()), {}, engines=(pe, ae)).policy().health is None
    res = pipeline.run_pipeline(layout, llm, {"poll_s": 0.01, "report_llm": False}, engines=(pe, ae))
    assert res["status"] != "paused_backend" and llm.refused and llm.probes == 3


# =========================================================================== 10. IntakeFailed
def test_intake_that_never_validates_ends_needs_owner_with_a_report(tmp_path):
    layout = ProjectLayout(tmp_path / "p")
    llm = ScriptedLLM([reply("I think you want a box."), reply('{"name": "Bad Name!"}'), reply("sorry")])
    res = pipeline.run_pipeline(layout, llm, {"request": "a small box", "report_llm": False}, engines=fakes())
    st = pipeline.load_state(layout)
    assert res["status"] == "needs_owner" and res["stage"] == "s0_intake" and res["options"][0].startswith("A) ")
    assert st["stages"]["s0_intake"]["state"] == "needs_owner" and st["status"] == "needs_owner"
    assert (layout.out_dir / "report.md").is_file()


# =========================================================================== 11. LLM owner options
def test_llm_options_cannot_offer_an_asm_int_01_waiver():
    rep = asm_report("n", findings=[overlap("base", "standoff_1", 3.0)])
    opts = owner_options(rep, [], True, ["A) Waive ASM-INT-01 between base and standoff_1 (recommended)",
                                         "B) Ignore the overlap between base and standoff_1", "C) re-plan"])
    assert not any("Waive" in o or "Ignore" in o for o in opts)
    assert opts[0] == "A) re-plan" and all(o[1:3] == ") " for o in opts) and len(opts) <= 3
    keep = owner_options(rep, ["b"], True, ["A) Allow a clearance cut to remove the overlap (recommended)"])
    assert keep[0].startswith("A) Rebuild part b") and keep[1] == "B) Allow a clearance cut to remove the overlap"


# =========================================================================== 12. S8 numbers
def test_report_check_finds_numbers_inside_tokens_and_number_words():
    from cadforge.loop.report import check_prose
    bad = check_prose("Built 6 parts. Buy M3x40 screws and M4x5.7 inserts.", {"numbers": {"parts": 6}})
    assert {p.split()[1] for p in bad} == {"3", "40", "4", "5.7"}
    assert check_prose("Built six parts and twelve screws.", {"numbers": {"parts": 6}}) == \
        ["number word for 12 is not in the job JSON"]
    assert check_prose("Use twenty-four M3x8 screws.", {"bom": [{"item": "ISO4762-M3x8", "qty": 24}]}) == []
    assert check_prose("Someone left; nothing done.", {}) == []


# =========================================================================== 13. Windows job object
@pytest.mark.skipif(os.name != "nt", reason="Windows job objects")
def test_sandbox_kills_a_detached_grandchild_after_a_normal_exit(tmp_path):
    from forge_interfaces.sandbox import SandboxSpec

    from cadforge.loop.sandbox_compat import run_subprocess
    marker = tmp_path / "gc.txt"
    child = tmp_path / "child.py"
    child.write_text(f"import time\nfor i in range(30):\n    open({str(marker)!r}, 'w').write(str(i)); "
                     f"time.sleep(0.5)\n", encoding="utf-8")
    body = (f"import subprocess, sys, time\n"
            f"subprocess.Popen([sys.executable, {str(child)!r}], creationflags=0x00000008, close_fds=True,"
            f" stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            f"time.sleep(1.5)\nprint('parent done')\n")
    res = run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "body.py"], timeout_s=20, files={"body.py": body}))
    assert not res.timed_out and res.returncode == 0 and "parent done" in res.stdout
    v1 = marker.read_text() if marker.exists() else None
    time.sleep(2.0)
    v2 = marker.read_text() if marker.exists() else None
    assert v1 is not None and v1 == v2                          # it ran inside the job, then died with the run


@pytest.mark.skipif(os.name != "nt", reason="Windows job objects")
def test_sandbox_caps_the_number_of_processes(tmp_path):
    from forge_interfaces.sandbox import SandboxSpec

    from cadforge.loop.sandbox_compat import ACTIVE_PROCESS_LIMIT, run_subprocess
    body = ("import subprocess, sys\n"
            f"ps = [subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'], stdout=subprocess.DEVNULL,"
            f" stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL) for _ in range({ACTIVE_PROCESS_LIMIT + 8})]\n")
    t0 = time.monotonic()
    res = run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "body.py"], timeout_s=60, files={"body.py": body}))
    assert res.returncode != 0 and ("1816" in res.stderr or "quota" in res.stderr.lower())
    assert time.monotonic() - t0 < 30                           # the sleepers died with the job, no 20 s wait
