"""The single tool: handle() never raises and tolerates the request shapes weak LLMs produce."""
from __future__ import annotations

import json
import math
import unittest

from engcalc.core import handle, handle_json, tool_schema
from engcalc.core.api import ACTIONS

from .helpers import template_registry

WALL = {"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "150 mm", "delta_t": "250 K"}


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = template_registry()

    def h(self, req):
        return handle(req, registry=self.reg)

    def test_help(self):
        r = self.h({"action": "help"})
        self.assertTrue(r["ok"])
        self.assertEqual(set(r["actions"]), set(ACTIONS))
        self.assertEqual(self.h({})["action"], "help")

    def test_search_then_run(self):
        s = self.h({"action": "search", "query": "furnace wall heat loss"})
        self.assertTrue(s["ok"])
        cid = s["results"][0]["id"]
        r = self.h({"action": "run", "id": cid, "inputs": WALL})
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["outputs"]["q"]["value"], 1700.0, places=9)   # Incropera 7e Ex. 1.1
        self.assertTrue(r["citations"])

    def test_aliases_and_inference(self):
        r = self.h({"Action": "calculate", "tool": "template.plane_wall_conduction", "args": WALL})
        self.assertTrue(r["ok"], r)
        r = self.h({"id": "template.plane_wall_conduction", "inputs": WALL})        # no action -> run
        self.assertEqual(r["action"], "run")
        self.assertEqual(self.h({"q": "air properties"})["action"], "search")
        self.assertEqual(self.h({"id": "template.air_properties"})["action"], "describe")
        self.assertEqual(self.h({"value": "1 in", "to": "mm"})["action"], "convert")

    def test_json_string_requests(self):
        r = self.h(json.dumps({"action": "run", "id": "template.plane_wall_conduction", "inputs": json.dumps(WALL)}))
        self.assertTrue(r["ok"], r)
        r = self.h("plane wall conduction")                    # not JSON -> treated as a search
        self.assertEqual(r["action"], "search")
        self.assertTrue(r["results"])

    def test_run_error_carries_expected_inputs(self):
        r = self.h({"action": "run", "id": "template.plane_wall_conduction", "inputs": {"k": "1.7 W/(m*K)"}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "InputError")
        names = [i["name"] for i in r["expected_inputs"]]
        self.assertEqual(names, ["k", "area", "thickness", "delta_t"])
        r = self.h({"action": "run", "id": "template.wall_conduction_material",
                    "inputs": {"material": "copper", "area": "1 m^2", "thickness": "1 cm", "delta_t": "1 K"}})
        self.assertIn("copper_pure", r["error"]["fix"])
        self.assertIn("copper_pure", r["expected_inputs"][0]["choices"])

    def test_unknown_things(self):
        r = self.h({"action": "run", "id": "template.plane_wal_conduction", "inputs": WALL})
        self.assertEqual(r["error"]["type"], "NotFoundError")
        self.assertIn("plane_wall_conduction", r["error"]["fix"])
        r = self.h({"action": "frobnicate"})
        self.assertEqual(r["error"]["type"], "NotFoundError")
        r = self.h({"action": "run"})
        self.assertEqual(r["error"]["type"], "InputError")
        self.assertIn("needs 'id'", r["error"]["message"])

    def test_never_raises(self):
        for bad in (None, 42, [1, 2], "{bad json", {"action": "run", "id": 5},
                    {"action": "run", "id": "template.air_properties", "inputs": "not json"},
                    {"action": "run", "id": "template.air_properties", "inputs": {"t": ["300 K"]}},
                    {"action": "table", "id": "template.air_1atm", "at": {"T": "x"}},
                    {"action": "convert", "value": None, "to": "m"}, {"action": "units", "unit": "furlong^"}):
            with self.subTest(repr(bad)):
                r = self.h(bad)
                self.assertIn("ok", r)
                json.dumps(r)

    def test_fuzz_no_internal_errors(self):
        """Odd values in every slot must come back as structured errors, never as InternalError."""
        import itertools
        import random
        odd = [None, "", 0, -1, 1e308, float("nan"), True, [], {}, [1, 2], "12", "1e999 m", "nan m", "((m",
               "m^^2", "5 dBm/Hz/Hz", "sqrt(", "1/0 m", "250 degC", "-500 degF", "x" * 5000, "$$5", "5 %%",
               "1 h 30", "--5 m", "0x10 m", chr(0x221A), "12 deg C", "copper_pure"]
        rnd = random.Random(7)
        reqs = []
        for cid in list(self.reg.calculators) + ["nope", None, 5]:
            calc = self.reg.calculators.get(cid)
            names = [i.name for i in calc.inputs] if calc else ["k"]
            for _ in range(60):
                reqs.append({"action": "run", "id": cid, "policy": rnd.choice([None, "strict", "declared", "x"]),
                             "inputs": {n: rnd.choice(odd) for n in names},
                             "output_units": {rnd.choice(names + ["q"]): rnd.choice(odd)}})
        for a, v in itertools.product(["convert", "units", "table", "describe", "constants", "search"], odd):
            reqs.append({"action": a, "value": v, "to": v, "unit": v, "id": v, "name": v, "query": v, "at": v})
        for tid, v in itertools.product(["template.air_1atm", "template.solids_300k"], odd):
            reqs.append({"action": "table", "id": tid, "at": v, "where": v, "columns": v})
        for req in reqs:
            r = self.h(req)
            json.dumps(r, default=str)
            self.assertNotEqual(r.get("error", {}).get("type"), "InternalError", (req, r.get("error")))

    def test_describe(self):
        r = self.h({"action": "describe", "id": "template.wall_conduction_material"})
        self.assertTrue(r["ok"])
        self.assertIn("copper_pure", r["inputs"][0]["choices"])
        self.assertIn("example", r)

    def test_convert(self):
        r = self.h({"action": "convert", "value": "3.5 kN", "to": "lbf"})
        self.assertTrue(r["ok"])
        self.assertTrue(math.isclose(r["value"], 3500 / (0.45359237 * 9.80665), rel_tol=1e-12))
        self.assertEqual({c["unit"] for c in r["citations"]}, {"N", "lbf"})
        r = self.h({"action": "convert", "value": 25, "from": "degC", "to": "degF"})
        self.assertAlmostEqual(r["value"], 77.0, places=10)
        r = self.h({"action": "convert", "value": "10 psig", "to": "kPa"})
        self.assertIn("GAUGE", r["warnings"][0])
        r = self.h({"action": "convert", "value": "3000 rpm", "to": "Hz"})
        self.assertEqual(r["error"]["type"], "DimensionError")

    def test_tables(self):
        r = self.h({"action": "tables"})
        self.assertEqual({t["id"] for t in r["tables"]}, {"template.solids_300k", "template.air_1atm"})
        r = self.h({"action": "table", "id": "template.solids_300k"})
        self.assertEqual(r["choices"], ["copper_pure", "aluminum_pure", "stainless_aisi304"])
        r = self.h({"action": "lookup", "id": "template.solids_300k", "where": {"material": "copper_pure"}})
        self.assertEqual(r["values"]["k"]["value"], 401)
        self.assertIn("Table A.1", r["citations"][0])
        r = self.h({"action": "table", "id": "template.air_1atm", "at": "325 K", "columns": ["nu"]})
        self.assertAlmostEqual(r["values"]["nu"]["value"], 18.405e-6, places=15)
        r = self.h({"action": "table", "id": "template.air_1atm", "at": "1000 K"})
        self.assertEqual(r["error"]["type"], "TableError")

    def test_constants_units_domains(self):
        r = self.h({"action": "constants", "name": "g0"})
        self.assertEqual(r["value"], 9.80665)
        self.assertIn("CGPM", r["citation"])
        self.assertGreater(len(self.h({"action": "constants"})["constants"]), 10)
        r = self.h({"action": "units", "unit": "W/mK"})
        self.assertEqual(r["quantity"], "thermal conductivity")
        self.assertTrue(r["notes"])
        self.assertGreater(len(self.h({"action": "units"})["units"]), 100)
        r = self.h({"action": "domains"})
        self.assertEqual(r["domains"][0]["domain"], "template")

    def test_tool_schema(self):
        s = tool_schema()
        json.dumps(s)
        fn = s["function"]
        self.assertEqual(fn["name"], "engcalc")
        self.assertEqual(set(fn["parameters"]["properties"]["action"]["enum"]), set(ACTIONS))
        self.assertIn("NEVER do arithmetic", fn["description"])
        self.assertTrue(json.dumps(s).isascii())

    def test_handle_json_is_ascii(self):
        out = handle_json(json.dumps({"action": "units", "unit": "k" + chr(0x3A9)}), registry=self.reg)
        self.assertTrue(out.isascii())
        self.assertTrue(json.loads(out)["ok"])


if __name__ == "__main__":
    unittest.main()
