"""Phase-1 integration: the E1 standoff stack through the WHOLE cadloop pipeline (S3 builder -> S4/S5 integrator ->
S6 export -> S8 report) with the mock LLM and the default (auto = hybrid part + core assembly) engines.

Before this test the loop's E1 fixture used PETG standoffs, which CAD_RULES makes unbuildable (two self-tap screws
need 2 x 6 mm engagement in a 10 mm standoff), so no mock run could ever end clean and the clean path of the full
pipeline was only covered with fakes. The fixture now uses bought-in steel standoffs like the core reference; the
PETG variant is pinned here as a screw-collision negative control."""
from __future__ import annotations

import csv
import json

import pytest

from forge_interfaces.layout import ProjectLayout

from cadforge.loop import e1, pipeline
from cadforge.loop.llm import PolicyLLM


def _run(tmp_path, variant: str, standoffs: str = "steel"):
    layout = ProjectLayout(tmp_path / f"e1_{variant}_{standoffs}")
    e1.seed_e1(layout, variant, standoffs=standoffs)
    res = pipeline.run_pipeline(layout, PolicyLLM(e1.mock_policy(standoffs=standoffs)), {"report_llm": False})
    return layout, res


@pytest.mark.slow
def test_e1_good_mock_ends_clean_on_the_complete_engines(tmp_path, freecadcmd_path):
    layout, res = _run(tmp_path, "good")
    assert e1.check_termination(layout, res) == []
    assert res["status"] == "clean", res
    st = pipeline.load_state(layout)
    assert st["engine"] == {"part": "hybrid", "asm": "core", "complete": True}
    assert {p: r["status"] for p, r in st["parts"].items()} == {p: "accepted" for p in
                                                                ["base", "standoff_1", "standoff_2", "standoff_3",
                                                                 "standoff_4", "top_plate"]}
    exp = json.loads((layout.out_dir / "export_checks.json").read_text(encoding="utf-8"))
    assert exp["findings"] == [] and exp["check_fail"] == []
    for f in ("assembly.step", "assembly.FCStd", "bom.csv", "print_list.csv", "report.md"):
        assert (layout.out_dir / f).is_file(), f
    rows = list(csv.DictReader((layout.out_dir / "bom.csv").open(encoding="utf-8")))
    screws = {r["item"]: int(r["qty"]) for r in rows if r["kind"] == "screw"}
    # AF-2 + FAST-ENG-01 (steel 1.0 d): 3 mm plate + 3 -> M3x6, 5 mm base + 3 -> M3x8
    assert screws == {"ISO4762-M3x6": 4, "ISO4762-M3x8": 4}, rows
    job = json.loads((layout.out_dir / "job_result.json").read_text(encoding="utf-8"))
    assert job["status"] == "clean" and job["numbers"]["accepted"] == 6


@pytest.mark.slow
def test_e1_neg_mock_is_never_clean(tmp_path):
    layout, res = _run(tmp_path, "neg")
    assert e1.check_termination(layout, res) == []
    assert res["status"] == "needs_owner", res
    failing = pipeline.load_state(layout)["stages"]["s5_root"]["output"]["nodes"]["stack"]["failing"]
    assert any(f["rule"] == "ASM-INT-01" and set(f["targets"]) == {"base", "standoff_1"} for f in failing), failing


@pytest.mark.slow
def test_e1_petg_standoffs_screw_tips_collide(tmp_path):
    """Negative control: PETG standoffs -> M3x10 + M3x12 self-tap screws meet inside the 10 mm standoff."""
    layout, res = _run(tmp_path, "good", standoffs="petg")
    assert e1.check_termination(layout, res) == []
    assert res["status"] == "needs_owner", res
    failing = pipeline.load_state(layout)["stages"]["s5_root"]["output"]["nodes"]["stack"]["failing"]
    pairs = {frozenset(f["targets"]) for f in failing if f["rule"] == "ASM-INT-01"}
    assert pairs == {frozenset({f"f{i}", f"f{i + 4}"}) for i in range(1, 5)}, failing
    for f in failing:
        if f["rule"] == "ASM-INT-01":
            assert "19.635" in f["msg"]                     # pi * 1.25^2 * 4 mm overlap of the thread proxies
