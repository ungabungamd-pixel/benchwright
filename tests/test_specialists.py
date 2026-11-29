"""Specialist model calls and their gates, with a stand-in model (no Lemonade): right answers are used, wrong or
unsafe ones fall back to the rule result, and the model trace records both."""
import sys
from pathlib import Path

try:
    import pytest
except ImportError:                      # CI runs the stdlib-only suite; these tests need pytest and the CAD extra
    import unittest
    raise unittest.SkipTest("needs pytest and the [cad] extra")
import importlib.util
if not all(importlib.util.find_spec(m) for m in ("cadquery", "shapely", "matplotlib")):
    import unittest
    raise unittest.SkipTest("needs CadQuery, shapely and matplotlib (pip install -e .[cad])")

sys.path.insert(0, str(Path(__file__).parent))
from fake_specialists import BLOCK_FINGER, FakeSpecialists, SHORT_FINGER, UNSAFE  # noqa: E402

from benchwright.design import cadsandbox as SB  # noqa: E402

REQ = "a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 600 dollars"


def test_sandbox_refuses_unsafe_code():
    assert any("os" in p for p in SB.problems(UNSAFE, "finger"))
    assert SB.problems("def finger(r):\n    return open('x')\n", "finger")
    assert SB.problems("def finger(r):\n    return ().__class__\n", "finger")
    assert SB.problems("def other():\n    pass\n", "finger")


def _gates(llm, tmp_path):
    from benchwright.design import pipeline as PL
    d, led, _ = PL.run(REQ, tmp_path, llm=llm, optimise=False, manual=False, electronics="custom")
    return d, {e["name"]: e for e in led.events if e["kind"] == "gate"}


@pytest.mark.slow
def test_right_answers_are_used(tmp_path):
    d, g = _gates(FakeSpecialists(), tmp_path)
    assert g["cad_jaw"]["used"] == "model" and d.numbers["gripper"]["jaw_source"] == "model"
    assert g["board_review"]["used"] == "model"
    assert g["firmware_claw"]["used"] == "model"
    trace = (tmp_path / "model_trace.md").read_text()
    assert "cad_jaw: mechanical" in trace and "pass: reaches the tip" in trace


@pytest.mark.slow
def test_wrong_answers_fall_back(tmp_path):
    d, g = _gates(FakeSpecialists(cad=SHORT_FINGER, pcb_right=False, fw_right=False), tmp_path)
    assert g["cad_jaw"]["used"] == "rules" and "jaw_source" not in d.numbers["gripper"]
    assert g["board_review"]["used"] == "rules"
    assert g["firmware_claw"]["used"] == "rules"
    assert "RNGFND1_TYPE,16" in (tmp_path / "base" / "firmware" / "ardupilot.param").read_text()
    assert not d.failed


@pytest.mark.slow
def test_block_is_not_a_finger(tmp_path):
    d, g = _gates(FakeSpecialists(cad=BLOCK_FINGER), tmp_path)
    assert g["cad_jaw"]["used"] == "rules"
    assert any(c["check"] == "an arm, not a block" and not c["ok"] for c in g["cad_jaw"]["checks"])


def test_motor_hole_points():
    from benchwright.design.chassis import motor_hole_points
    sq = motor_hole_points({"mount": {"pattern_mm": 19.0}})
    assert sorted(sq) == sorted([(9.5, 9.5), (9.5, -9.5), (-9.5, 9.5), (-9.5, -9.5)])
    cross = motor_hole_points({"mount": {"pattern_mm": [16, 19], "layout": "cross"}})
    assert sorted(cross) == sorted([(0.0, 8.0), (0.0, -8.0), (9.5, 0.0), (-9.5, 0.0)])


def test_prop_match_needs_no_motor_cap(tmp_path):
    from benchwright.design import propulsion as PR
    d, _ = _gates(FakeSpecialists(), tmp_path)
    c = next(c for c in d.checks if c.id == "PROP-MATCH")
    assert c.ok and c.value >= PR.MOTOR_OUTPUT_MIN
    assert "MOT_SPIN_MAX,0.5" not in (tmp_path / "base" / "firmware" / "ardupilot.param").read_text()
