"""C6 export fidelity (CAD_RULES §15, §11): A15 STEP round trip (cq.importStep AND freecadcmd Import.insert: same
leaves, volumes +-0.1 %, placements <= 1e-4, A1-A3 re-run gives the same verdict - zero interference on the clean
references) and A16 FCStd solve + perturbation self-test on every reference, plus the negative controls (a moved /
missing / altered leaf in the STEP; the wrong FreeCAD joint Reference format)."""
from __future__ import annotations

import csv
import json

import cadquery as cq
import numpy as np
import pytest

from forge_interfaces.findings import Severity

from cadforge import freecad as FC
from cadforge.assemble import assemble
from cadforge.assembly import occ, refs
from cadforge.export import (a1_a3_verdict, build_assembly, cq_reimport, export_node, freeze_node, match_leaves,
                             run, verify_step_roundtrip, write_step)

REFS = {"e1": refs.write_e1, "arm": refs.write_arm, "press": refs.write_press, "pcbtray": refs.write_pcb_tray}


def _project(asm_ctx, kind: str, name: str | None = None, **kw):
    name = name or f"c6_{kind}"
    lay = REFS[kind](asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name=name, **kw)
    rep, eng = run(lay, name, profile=asm_ctx["P"], sizes=asm_ctx["S"])
    step = write_step(eng, lay.node_out(name) / "assembly.step")
    return lay, name, rep, eng, step


# ------------------------------------------------------------------------------------------------ cq side
@pytest.mark.parametrize("kind", list(REFS))
def test_step_reimports_with_structure_volumes_and_placements(asm_ctx, kind):
    lay, name, rep, eng, step = _project(asm_ctx, kind)
    assert rep.is_clean
    back = cq_reimport(step)
    labels = sorted(x["label"].split("/")[-1] for x in back)
    assert labels == sorted(eng.leaves)                                # names (structure) intact
    by = {x["label"].split("/")[-1]: x for x in back}
    for leaf, l in eng.leaves.items():
        v0 = occ.volume(l.world)
        assert by[leaf]["volume"] == pytest.approx(v0, rel=1e-3)
        assert occ.mat_delta(by[leaf]["placement"], l.T) <= 1e-4
    mapping, unmatched, extra = match_leaves([{"name": n, "volume": occ.volume(l.world), "T": l.T}
                                              for n, l in eng.leaves.items()], back, 1e-3, 1e-4)
    assert not unmatched and not extra
    verdict, cf = a1_a3_verdict(eng, {n: back[i]["world"] for n, i in mapping.items()})
    assert verdict == set() and cf == []                              # zero interference after the round trip


def test_cq_only_round_trip_clean(asm_ctx):
    lay, name, rep, eng, step = _project(asm_ctx, "e1", name="c6_cq")
    assert verify_step_roundtrip(lay, name, step, engine=eng, freecad=False) == []


def _corrupt_step(eng, path, *, move=None, drop=None, replace=None):
    asm = cq.Assembly(name="bad__assembly")
    for n, l in eng.leaves.items():
        if n == drop:
            continue
        shape, T = l.local, l.T
        if n == move:
            T = occ.matmul([[1, 0, 0, 0.5], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], T)
        if replace and n == replace[0]:
            shape = replace[1]
        asm.add(shape, name=n, loc=occ.mat_to_loc(T))
    asm.export(str(path))
    return path


@pytest.mark.parametrize("how", ["move", "drop", "replace"])
def test_a15_catches_a_bad_step(asm_ctx, how):
    lay, name, rep, eng, step = _project(asm_ctx, "e1", name=f"c6_bad_{how}")
    kw = {"move": {"move": "so1"}, "drop": {"drop": "ft2"},
          "replace": {"replace": ("so0", cq.Workplane().circle(3).extrude(10).val())}}[how]
    bad = _corrupt_step(eng, lay.node_out(name) / "bad.step", **kw)
    f = verify_step_roundtrip(lay, name, bad, engine=eng, freecad=False)
    assert f and all(x.rule == "EXP-STEP-01" and x.severity is Severity.ERROR for x in f)
    text = " ".join(x.msg for x in f)
    if how == "drop":
        assert "13 leaves re-imported" in text
    else:
        assert "not found by placement" in text
        assert "different verdict" in text                    # the moved / bore-less standoff now overlaps


# ------------------------------------------------------------------------------------------------ FreeCAD side
@pytest.mark.freecad
@pytest.mark.parametrize("kind", list(REFS))
def test_a15_freecad_and_cq_round_trip(asm_ctx, freecadcmd_path, kind):
    lay, name, rep, eng, step = _project(asm_ctx, kind, name=f"c6_fc_{kind}")
    f = verify_step_roundtrip(lay, name, step, engine=eng, freecad=True)
    assert f == [], [x.msg for x in f]
    assert verify_step_roundtrip.last["sides"] == ["cq.importStep", "freecadcmd Import.insert"]


@pytest.mark.freecad
def test_a15_freecad_side_catches_a_moved_leaf(asm_ctx, freecadcmd_path):
    lay, name, rep, eng, step = _project(asm_ctx, "e1", name="c6_fc_bad")
    bad = _corrupt_step(eng, lay.node_out(name) / "bad.step", move="plate")
    f = verify_step_roundtrip(lay, name, bad, engine=eng, freecad=True)
    sides = {x.method for x in f}
    assert {"cq.importStep", "freecadcmd Import.insert"} <= sides


@pytest.mark.freecad
@pytest.mark.parametrize("kind", list(REFS))
def test_a16_fcstd_solves_and_passes_the_perturbation_test(asm_ctx, freecadcmd_path, kind, tmp_path):
    lay, name, rep, eng, step = _project(asm_ctx, kind, name=f"c6_a16_{kind}")
    assert FC.freecad_version(freecadcmd_path)[:2] == (1, 0)
    out = FC.build_fcstd(step, eng.node, tmp_path / "assembly.FCStd", plan=FC.plan_from_engine(eng))
    br = FC.build_fcstd.last_result
    assert out.is_file() and br["n_parts"] == len(eng.leaves) and not br["unmatched"]
    f = FC.check_fcstd(out)
    r = FC.check_fcstd.last_result
    assert f == [], [x.msg for x in f]
    assert r["solve_rc"] == 0 and r["max_move"] <= 1e-6 and r["moved"] == []
    assert r["perturbation"] and all(t["back_delta"] <= 1e-4 for t in r["perturbation"])
    if kind == "arm":
        assert r["perturbation"][0]["joint_types"] == ["Revolute"]


@pytest.mark.freecad
def test_a16_wrong_reference_format_is_caught(asm_ctx, freecadcmd_path, tmp_path):
    """C1 'FreeCAD joint Reference format wrong -> A16 perturbation test': the 1.1 format on FreeCAD 1.0 makes
    solve() return 0 and do nothing, so only the perturbation test can see it."""
    lay, name, rep, eng, step = _project(asm_ctx, "e1", name="c6_a16_fmt")
    out = FC.build_fcstd(step, eng.node, tmp_path / "wrong.FCStd", plan=FC.plan_from_engine(eng), ref_format="1.1")
    f = FC.check_fcstd(out)
    r = FC.check_fcstd.last_result
    assert r["solve_rc"] == 0                                       # the solver does not complain ...
    assert len(f) == 1 and f[0].rule == "EXP-FCSTD-01" and f[0].severity is Severity.ERROR
    assert "perturbation" in f[0].msg and f[0].conf.value == "V"   # ... the self-test does


def test_version_gate():
    assert FC.reference_format((1, 0, 1)) == "1.0"
    assert FC.reference_format((1, 1, 4)) == "1.1"


# ------------------------------------------------------------------------------------------------ export_node
@pytest.mark.freecad
def test_export_node_writes_every_format(asm_ctx, freecadcmd_path):
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="c6_all")
    paths = export_node(lay, "c6_all", ["step", "fcstd", "bom", "svg", "stl", "3mf", "png"],
                        profile=asm_ctx["P"], sizes=asm_ctx["S"])
    out = lay.out_dir                                               # root node -> project out/
    for k in ("step", "fcstd", "bom", "print_list", "svg/iso", "svg/top", "stl/base", "3mf/plate", "step/so0",
              "checks"):
        assert paths[k].is_file() and paths[k].stat().st_size > 0, k
        assert out in paths[k].parents, k
    assert "stl/so0" not in paths                                   # machined standoffs are not printed
    rep = export_node.last_report
    assert rep.meta["status"] == "clean" and rep.findings == []      # A15 + A16 both pass
    rows = list(csv.DictReader(paths["bom"].open(encoding="utf-8")))
    screws = [r for r in rows if r["kind"] == "screw"]
    assert screws == [{"item": "ISO4762-M3x8", "kind": "screw", "qty": "8", "spec": "ISO4762-M3",
                       "material": "steel", "process": "purchased", "length_mm": "8",
                       "note": "length by AF-2 (FAST-LEN-01)"}]
    pl = list(csv.DictReader(paths["print_list"].open(encoding="utf-8")))
    assert {r["part"] for r in pl} == {"base", "plate"} and all(r["bed_fit"] == "True" for r in pl)
    png = paths.get("png/iso")
    assert png is not None or rep.meta.get("views") == "svg-fallback"
    stl = cq.importers.importStep(str(paths["step/so0"])).val()
    assert occ.bbox(stl)[0][2] == pytest.approx(0.0, abs=1e-6)     # dropped to the bed


def test_export_rejects_unknown_formats(asm_ctx):
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="c6_fmt")
    with pytest.raises(ValueError):
        export_node(lay, "c6_fmt", ["step", "dwg"], profile=asm_ctx["P"], sizes=asm_ctx["S"])


def test_print_orientation_drop_to_bed(asm_ctx):
    from cadforge.export import _print_oriented
    s = cq.Workplane().box(10, 20, 30, centered=(True, True, False)).val()
    lo, hi = occ.bbox(_print_oriented(s, "+X"))
    assert np.allclose(np.subtract(hi, lo), [30, 20, 10], atol=1e-6) and lo[2] == pytest.approx(0, abs=1e-9)


# ------------------------------------------------------------------------------------------------ hierarchy
@pytest.mark.freecad
def test_freeze_child_and_check_across_the_boundary(asm_ctx, freecadcmd_path):
    """S4 freeze -> S5: the parent places the frozen child's leaf solids and still checks them leaf by leaf."""
    root = asm_ctx["root"]
    lay = refs.write_e1(root, asm_ctx["S"], asm_ctx["P"], name="c6_tree")
    files = freeze_node(lay, "c6_tree", profile=asm_ctx["P"], sizes=asm_ctx["S"])
    iface = json.loads(files["interface"].read_text(encoding="utf-8"))
    assert set(iface["ports"]) == {"bottom"} and len(iface["leaves"]) == 14 and iface["content_hash"]
    refs.write_deck(lay, asm_ctx["S"], asm_ctx["P"], child="c6_tree", head_pockets=False, name="top")
    rep = assemble(lay, "top", profile=asm_ctx["P"], sizes=asm_ctx["S"])
    hits = [f for f in rep.errors if f.rule == "ASM-INT-01"]
    assert {tuple(sorted(f.targets)) for f in hits} == {("c6_tree/fb%d" % i, "deck") for i in range(4)}
    assert hits[0].measured["overlap_mm3"] == pytest.approx(np.pi * 2.75 ** 2 * 3, rel=1e-4)
    refs.write_deck(lay, asm_ctx["S"], asm_ctx["P"], child="c6_tree", head_pockets=True, name="top")
    rep = assemble(lay, "top", profile=asm_ctx["P"], sizes=asm_ctx["S"])
    assert rep.is_clean, [(f.rule, f.msg) for f in rep.errors]
    paths = export_node(lay, "top", ["step", "fcstd"], profile=asm_ctx["P"], sizes=asm_ctx["S"])
    assert export_node.last_report.findings == [] and paths["step"].parent == lay.out_dir
    names = {n for _s, n, _l, _c in cq.Assembly.importStep(str(paths["step"]))}
    assert any(n.endswith("c6_tree/fb0") for n in names)              # the child stays a sub-assembly


def test_freeze_refuses_a_dirty_node(asm_ctx):
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="c6_dirty", extra_low_standoff=True)
    with pytest.raises(RuntimeError, match="not clean"):
        freeze_node(lay, "c6_dirty", profile=asm_ctx["P"], sizes=asm_ctx["S"])


def test_freeze_writes_swept_volume_for_motion(asm_ctx):
    lay = refs.write_arm(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="c6_sweep")
    files = freeze_node(lay, "c6_sweep", profile=asm_ctx["P"], sizes=asm_ctx["S"])
    sw = cq.importers.importStep(str(files["swept"])).val()
    arm = 40 * 10 * 5 - np.pi * 3.3 ** 2 * 5                          # the arm with its 6.6 running-fit bore
    assert occ.volume(sw) > 3 * arm                                  # 0..120 deg sweep, far more than one pose
    iface = json.loads(files["interface"].read_text(encoding="utf-8"))
    assert iface["motions"] == ["m_hinge"] and iface["swept"] == "swept.step"
