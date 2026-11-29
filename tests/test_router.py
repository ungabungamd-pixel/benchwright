import json
import unittest
from pathlib import Path

from benchwright.config import CONFIG_DIR, REPO_ROOT, load_profile
from benchwright.router import (CODE_REGEX, MECH_REGEX, PCB_REGEX, build_policy, last_user_text,
                                reject_catastrophic_regex, route_locally)


class RouterPolicy(unittest.TestCase):
    def setUp(self):
        self.prof = load_profile("strix-halo-128gb")
        self.pol = build_policy(self.prof)

    def rule(self, prompt, images=False):
        return route_locally(self.pol, prompt, images)["matched_rule"]

    def test_routes(self):
        cases = {
            "What torque for an M8 bolt at 12 kN preload?": "mech-to-mechanical",
            "Trace width for 3 A on 1 oz copper": "pcb-to-pcb",
            "Need a 50 ohm single-ended microstrip": "pcb-to-pcb",
            "Write a CadQuery script for a flange": "code-to-coding",
            "Traceback (most recent call last):\n  File x": "code-to-coding",
            "What deflection on a 120 mm ALUMINIUM bracket?": "mech-to-mechanical",
            "Give me three tips for naming files": "default",
            "Please download the workflow notes": "default",   # 'load' and 'flow' inside words don't count
        }
        for prompt, want in cases.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(self.rule(prompt), want)

    def test_image_wins(self):
        self.assertEqual(self.rule("Write a python script for this", images=True), "image-to-vision")

    def test_default_is_general(self):
        d = route_locally(self.pol, "hello")
        self.assertTrue(d["default_used"])
        self.assertEqual(d["route_to"], self.prof.model_for("general"))

    def test_policy_shape(self):
        r = self.pol["routing"]
        self.assertEqual(self.pol["recipe"], "collection.router")
        for rule in r["rules"]:
            self.assertIn(rule["route_to"], r["candidates"])
        self.assertIn(r["default_model"], r["candidates"])
        self.assertEqual(set(self.pol["components"]), set(r["candidates"]))

    def test_regexes_pass_lemonade_safety_check(self):
        for pat in (PCB_REGEX, CODE_REGEX, MECH_REGEX):
            reject_catastrophic_regex(pat)
        with self.assertRaises(ValueError):
            reject_catastrophic_regex("(a+)+")

    def test_llm_router_variant(self):
        pol = build_policy(self.prof, "llm")
        self.assertEqual(pol["routing"]["router"]["type"], "llm")
        for m in pol["routing"]["candidates"]:
            if m != self.prof.model_for("vision") or m == self.prof.model_for("mechanical"):
                self.assertIn(m, pol["routing"]["router"]["prompt"])

    def test_committed_routers_are_current(self):
        for toml in CONFIG_DIR.glob("*.toml"):
            prof = load_profile(toml.stem)
            path = REPO_ROOT / "routers" / f"{prof.name}.json"
            with self.subTest(profile=prof.name):
                self.assertEqual(json.loads(path.read_text()), build_policy(prof),
                                 "run: benchwright -p %s router build" % prof.name)

    def test_routing_input_is_last_user_message(self):
        msgs = [{"role": "user", "content": "PCB trace width?"}, {"role": "assistant", "content": "ok"},
                {"role": "user", "content": [{"type": "text", "text": "and this one"},
                                             {"type": "image_url", "image_url": {"url": "data:x"}}]}]
        self.assertEqual(last_user_text(msgs), ("and this one", True))


class Profiles(unittest.TestCase):
    def test_all_profiles_load(self):
        for toml in CONFIG_DIR.glob("*.toml"):
            p = load_profile(toml.stem)
            self.assertIn("general", p.roles)
            self.assertGreater(p.total_gb(), 0)

    def test_strix_fits_in_budget(self):
        p = load_profile("strix-halo-128gb")
        self.assertLessEqual(p.total_gb(), p.memory_budget_gb)
        self.assertLessEqual(len(p.distinct_models()), p.max_loaded_models)


if __name__ == "__main__":
    unittest.main()
