"""Real geometry (CadQuery 2.8 / OCP 7.9) for the Phase-1 plumbing engine: the sandbox, sandboxed body execution +
trusted measurement, the CAD_RULES §15 verified negative controls, and E1 assembly (good + 2 mm-low control)."""
from __future__ import annotations

import math
import os
import sys
import time

import cadquery as cq
import pytest

from forge_interfaces.layout import ProjectLayout
from forge_interfaces.sandbox import SandboxSpec

from cadforge.loop import e1, geom as G
from cadforge.loop.engines import PlumbingAssemblyEngine, PlumbingPartEngine
from cadforge.loop.sandbox_compat import run_subprocess

NEG_46_73 = math.pi * (3 ** 2 - 1.25 ** 2) * 2          # 46.7312 mm3, CAD_RULES §15 control 1


# --------------------------------------------------------------------------------------------- sandbox
def test_sandbox_scrubs_env_uses_tempdir_and_reports_honestly(monkeypatch):
    monkeypatch.setenv("FORGE_FAKE_SECRET", "s3cr3t-value")
    monkeypatch.setenv("LLAMA_SWAP_API_KEY", "key-123")
    code = "import os, json; print(json.dumps({'env': dict(os.environ), 'cwd': os.getcwd()}))"
    res = run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "-c", code], timeout_s=30))
    assert res.returncode == 0 and not res.timed_out
    assert "s3cr3t-value" not in res.stdout and "key-123" not in res.stdout
    import json
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert os.path.samefile(data["cwd"], res.workdir)
    assert os.path.samefile(data["env"]["HOME"], res.workdir)
    assert data["env"]["TEMP"].startswith(res.workdir)
    assert res.enforced == ["timeout", "tempdir", "env_scrub"] and res.backend == "subprocess"


def test_sandbox_kills_process_tree_on_timeout():
    child = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); " \
            "time.sleep(60)"
    t0 = time.monotonic()
    res = run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "-c", child], timeout_s=3, kill_grace_s=2))
    assert res.timed_out and res.returncode is None and time.monotonic() - t0 < 20


def test_sandbox_rejects_escaping_file_paths():
    with pytest.raises(ValueError):
        run_subprocess(SandboxSpec(argv=[sys.executable, "-c", "1"], files={"../evil.py": "x"}))


# --------------------------------------------------------------------------------------------- part engine
@pytest.fixture
def e1_layout(tmp_path) -> ProjectLayout:
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, "good", mark_stages=False)
    return layout


def test_plumbing_build_reports(e1_layout, monkeypatch):
    monkeypatch.setenv("FORGE_FAKE_SECRET", "s3cr3t-value")
    eng = PlumbingPartEngine()
    good = eng.build(e1_layout, "base", e1.REFERENCE_BODIES["base"], 1)
    assert good.is_clean and good.valid and good.solids == 1 and abs(good.volume_mm3 - 12000) < 1e-6
    assert good.ports["top"] == "ok" and good.ports["s1"] == "ok" and good.ports["h1"] == "not_evaluated"
    assert good.meta["engine"] == "plumbing-subset" and good.meta["rules_not_evaluated"]
    assert (e1_layout.history("base", 1) / "part.brep").is_file() and e1_layout.report("base").is_file()

    wide = eng.build(e1_layout, "base", e1.BAD_BODY_BASE, 2)
    assert [f.rule for f in wide.errors] == ["PART-SPEC-01"] and wide.envelope_ok is False

    thin = eng.build(e1_layout, "base", "result = cq.Workplane().box(60, 40, 3, centered=(True, True, False))", 3)
    rules = sorted(f.rule for f in thin.errors)
    assert "PART-SPEC-02" in rules and "PART-PORT-01" in rules       # top face port at z=5 has no face

    boom = eng.build(e1_layout, "base", "x = 1\nresult = cq.Workplane().box(1, 1, 1).nope()", 4)
    assert boom.exec_error.startswith("AttributeError") and boom.errors[0].rule == "PART-EXEC-01"
    assert boom.errors[0].measured["line"] == 2

    noresult = eng.build(e1_layout, "base", "shape = cq.Workplane().box(1, 1, 1)", 5)
    assert "assign exactly ONE solid to `result`" in noresult.exec_error

    two = eng.build(e1_layout, "base", "result = cq.Workplane().box(10, 10, 5).pushPoints([(30, 0)]).box(5, 5, 5)",
                    6)
    assert any(f.rule == "PART-VALID-01" for f in two.errors)

    leak = eng.build(e1_layout, "base", "import os\nraise RuntimeError(os.environ.get('FORGE_FAKE_SECRET', 'none'))",
                     7)
    assert "s3cr3t-value" not in (leak.exec_error or "") and "none" in leak.exec_error


def test_plumbing_build_timeout(e1_layout):
    eng = PlumbingPartEngine(exec_timeout=4)
    r = eng.build(e1_layout, "base", "while True:\n    pass\n", 1)
    assert r.exec_error == "timeout after 4 s" and not r.is_clean


def test_plumbing_overhang_and_inspect(e1_layout):
    eng = PlumbingPartEngine()
    body = ("import math\nh = 4.0\nout = h * math.tan(math.radians(60))\n"
            "pts = [(-10, 0), (10, 0), (10, 1), (10 + out, 1 + h), (-10, 1 + h)]\n"
            "w = cq.Workplane('XZ').polyline(pts).close().extrude(-10)\n"
            "result = w.translate((0, -5, 0))\n")
    # standoff envelope is tiny; use base (60x40x5) whose envelope fits a 5 mm tall wedge
    r = eng.build(e1_layout, "base", body, 1)
    ovh = [f for f in r.findings if f.rule == "FDM-OVH-01"]
    assert ovh and ovh[0].measured["deg_from_vertical"] == pytest.approx(60, abs=0.5)
    sec = eng.inspect(e1_layout, "base", "section", 2.0)
    assert sec["area_mm2"] > 0 and sec["z"] == 2.0
    assert eng.inspect(e1_layout, "base", "overhangs")["overhangs"]


# --------------------------------------------------------------------------------------------- negative controls
def test_negative_control_standoff_2mm_low_occt_and_mesh():
    base = cq.Workplane().box(60, 40, 5, centered=(True, True, False)).val()
    so = cq.Workplane().circle(3).circle(1.25).extrude(10).val().moved(cq.Location(cq.Vector(25, 15, 3)))
    r = G.common_volume(base, so)
    assert r["method"] == "occt" and r["volume_mm3"] == pytest.approx(NEG_46_73, abs=1e-3)
    m = G._manifold(base, 0.01) ^ G._manifold(so, 0.01)
    assert m.volume() == pytest.approx(NEG_46_73, rel=0.002)          # mesh fallback agrees to 0.2 %
    touching = so.moved(cq.Location(cq.Vector(0, 0, 2)))
    assert G.common_volume(base, touching)["volume_mm3"] < 1e-6 and G.min_distance(base, touching)["d"] < 1e-6


def test_negative_control_fin_lip_hole():
    fin = cq.Workplane().box(20, 20, 3, centered=(True, True, False)).union(
        cq.Workplane().box(0.6, 15, 10, centered=(True, True, False)).translate((0, 0, 3))).val()
    t = G.thin_wall_points(G.to_trimesh(fin), 0.8)
    assert len(t["below"]) >= 5 and t["min"] == pytest.approx(0.6, abs=0.02)        # FDM-WALL-01
    lip = cq.Workplane().box(30, 20, 20, centered=(True, True, False)).union(
        cq.Workplane().box(30, 8, 2, centered=(True, False, False)).translate((0, 10, 18))).val()
    ovh = G.overhang_regions(G.to_trimesh(lip))
    assert ovh[0]["area_mm2"] == pytest.approx(240.0, abs=0.01)                      # FDM-OVH-01 240 mm2
    hole = cq.Workplane().box(10, 10, 5).faces(">Z").workplane().hole(1.5).val()
    assert [h["d"] for h in G.vertical_cylinders(hole, "hole")] == [1.5]             # FDM-HOLE-01


@pytest.mark.parametrize("deg,fails", [(30, False), (45, False), (60, True)])
def test_overhang_golden_30_45_60(deg, fails):
    h = 10.0
    run = h * math.tan(math.radians(deg))
    w = cq.Workplane("XZ").polyline([(0, 0), (10, 0), (10, 5), (10 + run, 5 + h), (0, 5 + h)]).close().extrude(-20)
    assert bool(G.overhang_regions(G.to_trimesh(w.val()), 45)) is fails


def test_bridge_vs_cantilever():
    pillars = cq.Workplane().box(4, 10, 10, centered=(True, True, False))
    br = pillars.translate((-8, 0, 0)).union(pillars.translate((8, 0, 0))).union(
        cq.Workplane().box(20, 10, 2, centered=(True, True, False)).translate((0, 0, 10))).val()
    m = G.to_trimesh(br)
    assert G.bridge_regions(m) and not G.overhang_regions(m)        # held on 2 opposite sides: a bridge


# --------------------------------------------------------------------------------------------- E1 assembly
def _build_reference(layout: ProjectLayout) -> None:
    from cadforge.loop import project as prj
    eng = PlumbingPartEngine()
    for p in ("base", "standoff_1", "top_plate"):
        rep = eng.build(layout, p, e1.REFERENCE_BODIES[p], 1)
        assert rep.is_clean, (p, [f.rule for f in rep.errors])
        prj.write_json(layout.part_dir(p) / "accepted.json", {"build": 1, "content_hash": rep.content_hash,
                                                              "engine": eng.name, "complete": False})


@pytest.mark.parametrize("variant", ["good", "neg"])
def test_e1_assembly(tmp_path, variant):
    layout = ProjectLayout(tmp_path / f"e1_{variant}")
    e1.seed_e1(layout, variant, mark_stages=False)
    _build_reference(layout)
    rep = PlumbingAssemblyEngine().assemble(layout, "stack")
    assert rep.placements["top_plate"][2][3] == pytest.approx(15.0 if variant == "good" else 13.0)
    assert rep.placements["standoff_3"][0][3] == pytest.approx(-25.0)
    ints = [f for f in rep.errors if f.rule == "ASM-INT-01"]
    if variant == "good":
        assert rep.is_clean and rep.pairs_checked == 15 and not rep.check_fail
    else:
        assert not rep.is_clean and len(ints) == 4
        assert all(f.measured["overlap_mm3"] == pytest.approx(NEG_46_73, abs=1e-3) for f in ints)
        assert {tuple(sorted(f.targets)) for f in ints} >= {("base", "standoff_1")}
        assert any(f.rule == "ASM-CONTACT-01" for f in rep.errors)
    assert (layout.node_out("stack") / "checks.json").is_file()
