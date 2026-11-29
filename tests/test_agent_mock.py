import json
import sys
import unittest

from benchwright import tools
from benchwright.agent import Agent
from benchwright.config import REPO_ROOT, load_profile
from benchwright.lemonade import Lemonade, LemonadeError
from benchwright.mock_server import MockLemonade, MockState
from benchwright.router import build_policy

sys.path.insert(0, str(REPO_ROOT / "demo"))
import mock_scripts  # noqa: E402


class MockServerAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = MockLemonade().__enter__()
        mock_scripts.install(cls.mock)
        cls.client = Lemonade(cls.mock.base)
        cls.prof = load_profile("strix-halo-128gb")
        cls.client.register_router(build_policy(cls.prof))

    @classmethod
    def tearDownClass(cls):
        cls.mock.__exit__(None, None, None)

    def test_router_mode_repairs_and_answers_from_engcalc(self):
        res = Agent(self.prof, self.client).run(mock_scripts.ROUTE_PROMPTS[0][0])
        self.assertIn("19.2 N*m", res.answer)                     # number filled from engcalc's result
        codes = [(t.error or {}).get("code") for t in res.tool_trace if not t.ok]
        self.assertEqual(codes, ["CONSTRAINT_VIOLATED"])         # first call failed, the retry succeeded
        self.assertEqual(res.steps[0].route, "mech-to-mechanical")
        self.assertEqual(res.steps[0].model, self.prof.model_for("mechanical"))
        ok = [t for t in res.tool_trace if t.tool == "calc_run" and t.ok][0]
        self.assertTrue(ok.citations)

    def test_pcb_question_goes_to_pcb_model(self):
        res = Agent(self.prof, self.client).run(mock_scripts.ROUTE_PROMPTS[1][0])
        self.assertEqual(res.steps[0].model, self.prof.model_for("pcb"))
        self.assertIn("1.3455 mm", res.answer)

    def test_swap_mode_keeps_pinned_and_budget(self):
        prof = load_profile("gpu-16gb")
        state = MockState(max_loaded=4)
        with MockLemonade(state) as mock:
            mock_scripts.install(mock)
            c = Lemonade(mock.base)
            agent = Agent(prof, c, mode="swap")
            agent.run("Give me three tips for naming files")          # general (pinned)
            agent.run(mock_scripts.ROUTE_PROMPTS[1][0])               # pcb role -> 9B model
            loaded = c.loaded()
            self.assertIn(prof.model_for("general"), loaded)
            self.assertLessEqual(sum(prof.distinct_models()[m] for m in loaded), prof.memory_budget_gb)
            loads = [x["body"] for x in state.calls if x["path"] == "/load"]
            self.assertTrue(any(b.get("pinned") for b in loads))

    def test_unknown_model_error(self):
        with self.assertRaises(LemonadeError) as cm:
            self.client.load("not-a-model")
        self.assertEqual(cm.exception.status, 404)

    def test_route_trace_fields(self):
        r = self.client.chat(self.prof.router_name, [{"role": "user", "content": "hello"}], route_trace=True)
        self.assertEqual(r.route, "default")
        self.assertEqual(r.route_decision["route_to"], self.prof.model_for("general"))


class ToolBridge(unittest.TestCase):
    def test_two_schemas(self):
        names = [s["function"]["name"] for s in tools.schemas()]
        self.assertEqual(names, ["calc_search", "calc_run"])

    def test_bad_json_arguments(self):
        r = tools.dispatch("calc_run", "{not json")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "BAD_REQUEST")

    def test_missing_unit_is_refused(self):
        r = tools.dispatch("calc_run", {"id": "electrical_circuits.ohms_law", "inputs": {"v": "12", "r": "100 ohm"}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "MISSING_UNIT")


if __name__ == "__main__":
    unittest.main()
