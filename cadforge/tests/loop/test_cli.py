"""`cadforge check|rebuild|e1` (HARNESS_DESIGN §6.1 P2: runs on the owner's STEP / FCStd files)."""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import cadquery as cq
import pytest

from cadforge.cli import main, make_parser

NEG_46_73 = math.pi * (3 ** 2 - 1.25 ** 2) * 2


def _step(path: Path, parts: dict) -> Path:
    asm = cq.Assembly(name="demo")
    for name, (wp, loc) in parts.items():
        asm.add(wp, name=name, loc=cq.Location(cq.Vector(*loc)))
    asm.export(str(path))
    return path


@pytest.fixture(scope="module")
def demo_step(tmp_path_factory) -> Path:
    """demo.step: base + standoff 2 mm low (ASM-INT-01 46.73) + a plate with a 1.5 mm hole (FDM-HOLE-01)."""
    d = tmp_path_factory.mktemp("cli")
    base = cq.Workplane().box(60, 40, 5, centered=(True, True, False))
    so = cq.Workplane().circle(3).circle(1.25).extrude(10)
    plate = cq.Workplane().box(20, 20, 4, centered=(True, True, False)).faces(">Z").workplane().hole(1.5)
    return _step(d / "demo.step", {"base": (base, (0, 0, 0)), "standoff": (so, (25, 15, 3)),
                                   "plate": (plate, (100, 0, 0))})


@pytest.fixture(scope="module")
def clean_step(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("cli_clean")
    base = cq.Workplane().box(60, 40, 5, centered=(True, True, False))
    so = cq.Workplane().circle(3).circle(1.25).extrude(10)
    return _step(d / "clean.step", {"base": (base, (0, 0, 0)), "standoff": (so, (25, 15, 5))})


def test_parser_keeps_skeleton_contract():
    from cadforge.cli import cmd_check
    a = make_parser().parse_args(["check", "demo.step", "--process", "cnc"])
    assert a.func is cmd_check and a.process == "cnc"


def test_check_demo_step_reports_overlap_and_hole(demo_step, capsys):
    rc = main(["check", str(demo_step), "--engine", "builtin"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "ERROR ASM-INT-01      base, standoff: base and standoff overlap by 46.7312 mm3" in out
    assert "FDM-HOLE-01" in out and "d=1.5" in out
    assert "NOT CLEAN: 2 ERROR" in out and "NOT evaluated by this engine" in out
    assert "solids 3" in out


def test_check_json_and_press_fit(demo_step, capsys):
    rc = main(["check", str(demo_step), "--json", "--engine", "builtin", "--press-fit", "base,standoff"])
    rep = json.loads(capsys.readouterr().out)
    ints = [f for f in rep["findings"] if f["rule"] == "ASM-INT-01"]
    assert rc == 1 and ints[0]["severity"] == "WARN" and ints[0]["measured"]["overlap_mm3"] == pytest.approx(
        NEG_46_73, abs=1e-3)
    assert rep["meta"]["engine"] == "builtin-subset" and rep["meta"]["n_solids"] == 3


def test_check_clean_step_exit_0(clean_step, capsys):
    rc = main(["check", str(clean_step), "--engine", "builtin"])
    out = capsys.readouterr().out
    assert rc == 0 and "CLEAN on the evaluated rules" in out


def test_check_stl_is_dfm_only(tmp_path, capsys):
    lip = cq.Workplane().box(30, 20, 20, centered=(True, True, False)).union(
        cq.Workplane().box(30, 8, 2, centered=(True, False, False)).translate((0, 10, 18)))
    p = tmp_path / "lip.stl"
    cq.exporters.export(lip, str(p), tolerance=0.05, angularTolerance=0.2)
    rc = main(["check", str(p), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    ovh = [f for f in rep["findings"] if f["rule"] == "FDM-OVH-01"]
    assert rc == 1 and ovh and ovh[0]["measured"]["area_mm2"] == pytest.approx(240.0, abs=0.5)
    assert "pairs_checked" not in rep["meta"]


def test_check_missing_and_unsupported(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nope.step")]) == 2
    bad = tmp_path / "x.dwg"
    bad.write_text("x")
    assert main(["check", str(bad)]) == 2
    assert "unsupported file type" in capsys.readouterr().err


def test_check_auto_engine_runs(demo_step, capsys):
    """engine=auto uses cadforge.audit.check_file once the core implements it; either way the 2 mm-low standoff
    must never come back clean."""
    rc = main(["check", str(demo_step)])
    assert rc == 1
    capsys.readouterr()


@pytest.mark.freecad
def test_check_fcstd_demo(freecadcmd_path, tmp_path, capsys):
    out = tmp_path / "demo_asm.FCStd"
    script = tmp_path / "mk.py"
    script.write_text(f"""OUT = {str(out)!r}
import FreeCAD as App, Part
doc = App.newDocument("demo_asm")
asm = doc.addObject("App::Part", "Asm")
asm.Placement = App.Placement(App.Vector(100, 0, 0), App.Rotation())
a = doc.addObject("Part::Box", "BoxA"); a.Length, a.Width, a.Height = 20, 20, 10
b = doc.addObject("Part::Box", "BoxB"); b.Length, b.Width, b.Height = 20, 20, 10
b.Placement = App.Placement(App.Vector(15, 0, 0), App.Rotation())
base = doc.addObject("Part::Box", "Plate"); base.Length, base.Width, base.Height = 30, 30, 4
base.Placement = App.Placement(App.Vector(0, 40, 0), App.Rotation())
cyl = doc.addObject("Part::Cylinder", "Drill"); cyl.Radius, cyl.Height = 0.75, 10
cyl.Placement = App.Placement(App.Vector(15, 55, -2), App.Rotation())
cut = doc.addObject("Part::Cut", "PlateWithHole"); cut.Base, cut.Tool = base, cyl
for o in (a, b, cut):
    asm.addObject(o)
doc.recompute()
doc.saveAs(OUT)
""", encoding="utf-8")
    subprocess.run([freecadcmd_path, str(script)], capture_output=True, timeout=180)
    assert out.is_file()
    rc = main(["check", str(out), "--json", "--engine", "builtin"])
    rep = json.loads(capsys.readouterr().out)
    assert rc == 1 and rep["meta"]["n_solids"] == 3                      # Plate + Drill consumed by the Cut
    ints = [f for f in rep["findings"] if f["rule"] == "ASM-INT-01"]
    assert len(ints) == 1 and ints[0]["measured"]["overlap_mm3"] == pytest.approx(1000.0, abs=1e-3)
    assert ints[0]["at"][0] == pytest.approx(117.5)                      # global placement (App::Part at x=100)
    assert any(f["rule"] == "FDM-HOLE-01" for f in rep["findings"])
    assert "Drill" in rep["meta"]["skipped"] and "Plate" in rep["meta"]["skipped"]


@pytest.mark.slow
def test_e1_mock_cli_and_rebuild(tmp_path, capsys):
    rc = main(["e1", str(tmp_path), "--llm", "mock", "--engine", "plumbing", "--no-report-llm"])
    res = json.loads(capsys.readouterr().out)
    assert rc == 1 and res["status"] == "needs_owner"                    # plumbing subset never certifies clean
    rc = main(["rebuild", str(tmp_path / "e1_good"), "--engine", "plumbing"])
    res = json.loads(capsys.readouterr().out)
    assert rc == 1 and res["status"] == "needs_owner"
    assert res["parts"]["base"].startswith("cached") and res["nodes"]["stack"]["clean_on_engine"] is True
    assert res["parts"]["standoff_2"] == "instance of standoff_1: ok"
    # a param change rebuilds the prototype ONCE and refreshes every instance's solid (the core loads those)
    from forge_interfaces.layout import ProjectLayout

    from cadforge.loop import project as prj
    layout = ProjectLayout(tmp_path / "e1_good")
    spec = prj.load_node(layout, "stack")
    spec.params["standoff.d"] = spec.params["standoff.d"].model_copy(update={"value": 5.5})
    prj.save_node(layout, "stack", spec)
    (layout.part_dir("top_plate") / "part.brep").write_bytes(b"stale")      # not the accepted solid any more
    main(["rebuild", str(layout.root), "--engine", "plumbing"])
    res = json.loads(capsys.readouterr().out)
    assert res["parts"]["standoff_1"] == "accepted" and res["parts"]["top_plate"] == "accepted"
    assert res["parts"]["base"].startswith("cached")
    brep = (layout.part_dir("standoff_1") / "part.brep").read_bytes()
    assert all((layout.part_dir(f"standoff_{i}") / "part.brep").read_bytes() == brep for i in (2, 3, 4))


def test_cli_module_entry_point_runs(clean_step):
    r = subprocess.run([sys.executable, "-I", "-m", "cadforge", "check", str(clean_step), "--engine", "builtin"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "CLEAN on the evaluated rules" in r.stdout
