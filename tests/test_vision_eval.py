import json
import sys
import unittest
from pathlib import Path

from benchwright import vision
from benchwright.agent import AgentResult, StepLog
from benchwright.config import REPO_ROOT, load_profile
from benchwright.lemonade import Lemonade
from benchwright.mock_server import MockLemonade
from benchwright.tools import TraceStep, dispatch

sys.path.insert(0, str(REPO_ROOT / "demo"))
sys.path.insert(0, str(REPO_ROOT / "bench" / "tool_eval"))
import mock_scripts  # noqa: E402
import run_eval  # noqa: E402

BRACKET = {"material": "6061-T6 aluminium", "length": {"value": 120, "unit": "mm", "confidence": 0.95},
           "width": {"value": 40, "unit": "mm", "confidence": 0.9},
           "thickness": {"value": 5, "unit": "mm", "confidence": 0.6},
           "load": {"value": 150, "unit": "N", "confidence": 0.95}}


class Bracket(unittest.TestCase):
    def test_numbers(self):
        c = vision.check_bracket(BRACKET)
        # M = 150 N * 0.12 m = 18 N*m; S = b h^2 / 6 = 40*25/6 mm^3; sigma = 108 MPa; n = 276/108
        self.assertEqual(c.numbers["stress"], "108 MPa")
        self.assertAlmostEqual(c.numbers["safety_factor"], 276 / 108, places=3)
        self.assertEqual(c.verdict, "FAIL")                 # deflection 3.0 mm > L/100 = 1.2 mm
        self.assertEqual(c.unsure, ["thickness"])
        self.assertEqual(len(c.trace), 5)
        self.assertTrue(all(t.citations for t in c.trace))

    def test_passes_when_stiff_enough(self):
        ex = json.loads(json.dumps(BRACKET))
        ex["thickness"]["value"] = 10
        c = vision.check_bracket(ex)
        self.assertEqual(c.verdict, "PASS")

    def test_missing_dimension_asks(self):
        ex = dict(BRACKET, load={"value": None, "unit": "N"})
        self.assertEqual(vision.check_bracket(ex).verdict, "NEEDS INPUT")

    def test_material_matching(self):
        self.assertEqual(vision.match_material("6061-T6 aluminium"), "al_6061_t6")
        self.assertEqual(vision.match_material("304 stainless"), "ss_304")
        self.assertIsNone(vision.match_material("unobtainium"))

    def test_parse_json_in_fences(self):
        self.assertEqual(vision.parse_json_object('Sure!\n```json\n{"a": {"b": 1}}\n```'), {"a": {"b": 1}})

    def test_photo_check_through_mock_router(self):
        prof = load_profile("strix-halo-128gb")
        with MockLemonade() as mock:
            mock_scripts.install(mock)
            from benchwright.router import build_policy
            c = Lemonade(mock.base)
            c.register_router(build_policy(prof))
            chk = vision.photo_check(c, prof, REPO_ROOT / "examples" / "photo-check" / "bracket.png")
        self.assertEqual(chk.extraction["_route"], "image-to-vision")
        self.assertEqual(chk.numbers["stress"], "108 MPa")


class EvalGrading(unittest.TestCase):
    def setUp(self):
        self.case = next(c for c in json.loads((REPO_ROOT / "bench/tool_eval/cases.json").read_text())
                         if c["id"] == "mechanics_solids.beam_cantilever_point_load")

    def fake(self, inputs, answer):
        args = {"id": self.case["id"], "inputs": inputs}
        step = TraceStep.from_call("calc_run", args, dispatch("calc_run", args))
        return AgentResult(answer=answer, steps=[StepLog("r", "m", 0.0, [step])], messages=[])

    def test_right_inputs_in_other_units_count(self):
        ins = dict(self.case["reference_inputs"])
        ins["length"] = "1000 mm"
        g = run_eval.grade(self.case, self.fake(ins, "Tip deflection 0.41667 mm"))
        self.assertTrue(g["tool"] and g["inputs"] and g["answer"])

    def test_wrong_input_fails(self):
        ins = dict(self.case["reference_inputs"], load="20 kN")
        g = run_eval.grade(self.case, self.fake(ins, "4.1667 mm"))
        self.assertTrue(g["tool"])
        self.assertFalse(g["inputs"])
        self.assertFalse(g["answer"])

    def test_cases_file(self):
        cases = json.loads((REPO_ROOT / "bench/tool_eval/cases.json").read_text())
        self.assertGreaterEqual(len(cases), 40)
        self.assertGreaterEqual(len({c["domain"] for c in cases}), 12)


if __name__ == "__main__":
    unittest.main()
