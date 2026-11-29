"""CLI: python -m engcalc ... (run as a subprocess, output must be ASCII)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cli(*args, extra_env=None, stdin=None):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("ENGCALC_EXTRA_PACKAGES", None)
    if extra_env:
        env.update(extra_env)
    p = subprocess.run([sys.executable, "-m", "engcalc", *args], cwd=ROOT, env=env, input=stdin,
                       capture_output=True, timeout=120)
    out = p.stdout.decode("ascii")          # raises if the CLI ever prints non-ASCII
    return p.returncode, out, p.stderr.decode("utf-8", "replace")


TEMPLATE = {"ENGCALC_EXTRA_PACKAGES": "engcalc.domains._template"}


class Cli(unittest.TestCase):
    def test_convert(self):
        code, out, _ = cli("convert", "3.5 kN", "lbf")
        self.assertEqual(code, 0)
        self.assertIn("786.8313", out)          # 3500 N / 4.4482216152605 N/lbf = 786.8313 lbf
        self.assertIn("NIST", out)

    def test_convert_error_exit_code(self):
        code, out, _ = cli("convert", "3000 rpm", "Hz")
        self.assertEqual(code, 2)
        self.assertIn("ERROR (DimensionError)", out)
        self.assertIn("fix:", out)

    def test_run_human_and_json(self):
        code, out, err = cli("run", "template.plane_wall_conduction", "--input", "k=1.7 W/(m*K)",
                             "-i", "area=0.6 m^2", "thickness=150 mm", "delta_t=250 K", extra_env=TEMPLATE)
        self.assertEqual(code, 0, out + err)
        self.assertIn("q", out)
        self.assertIn("1700 W", out)
        self.assertIn("citations:", out)
        code, out, _ = cli("run", "template.plane_wall_conduction", "k=1.7 W/(m*K)", "area=0.6 m^2",
                           "thickness=150 mm", "delta_t=250 K", "--out", "q=BTU/h", "--json", extra_env=TEMPLATE)
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertAlmostEqual(res["outputs"]["q"]["value"], 1700 * 3600 / 1055.05585262, places=6)

    def test_run_errors(self):
        code, out, _ = cli("run", "template.plane_wall_conduction", "k=1.7", extra_env=TEMPLATE)
        self.assertEqual(code, 2)
        self.assertIn("expected inputs", out)
        code, out, _ = cli("run", "template.plane_wall_conduction", "k=1.7", "area=0.6 m^2", "thickness=150 mm",
                           "delta_t=250 K", "--lenient", extra_env=TEMPLATE)
        self.assertEqual(code, 0)
        self.assertIn("WARNING", out)
        code, out, _ = cli("run", "nope.nothing")
        self.assertEqual(code, 2)

    def test_search_and_describe(self):
        code, out, _ = cli("search", "plane", "wall", extra_env=TEMPLATE)
        self.assertEqual(code, 0)
        self.assertIn("template.plane_wall_conduction", out)
        code, out, _ = cli("search", "loan", "amortization")      # covered by eng_economics
        self.assertIn("eng_economics.loan_amortization_schedule", out)
        code, out, _ = cli("search", "sourdough", "bread", "fermentation")   # not covered by any domain
        self.assertIn("match: none", out)
        code, out, _ = cli("describe", "template.air_properties", "--json", extra_env=TEMPLATE)
        self.assertEqual(json.loads(out)["id"], "template.air_properties")

    def test_table_commands(self):
        code, out, _ = cli("table", "template.solids_300k", "--where", "material=copper_pure", extra_env=TEMPLATE)
        self.assertEqual(code, 0)
        self.assertIn("401", out)
        code, out, _ = cli("table", "template.air_1atm", "--at", "325 K", "-c", "nu", extra_env=TEMPLATE)
        self.assertAlmostEqual(json.loads(out)["values"]["nu"]["value"], 18.405e-6, places=15)
        code, out, _ = cli("tables", extra_env=TEMPLATE)
        self.assertIn("template.air_1atm", out)

    def test_schema_call_units_constants_domains(self):
        code, out, _ = cli("schema", "--tool")
        self.assertEqual(json.loads(out)["function"]["name"], "engcalc")
        code, out, _ = cli("schema", "--domain", "template", extra_env=TEMPLATE)
        self.assertEqual(len(json.loads(out)), 3)
        code, out, _ = cli("schema")                               # every production calculator
        self.assertGreater(len(json.loads(out)), 800)
        code, out, _ = cli("call", '{"action": "convert", "value": "1 in", "to": "mm"}')
        self.assertEqual(json.loads(out)["value"], 25.4)
        code, out, _ = cli("call", "-", stdin=b'{"action": "constants", "name": "R"}')
        self.assertEqual(code, 0)
        self.assertIn("8.31446", out)
        code, out, _ = cli("units", "W/mK")
        self.assertIn("thermal conductivity", out)
        code, out, _ = cli("constants", "sigma")
        self.assertIn("5.67", out)
        code, out, _ = cli("domains", extra_env=TEMPLATE)
        self.assertIn("template", out)

    def test_test_command(self):
        code, out, _ = cli("test")
        self.assertEqual(code, 0, out)
        self.assertIn("RESULT: OK", out)

    def test_no_command_prints_help(self):
        code, out, _ = cli()
        self.assertEqual(code, 1)
        self.assertIn("usage", out.lower())


if __name__ == "__main__":
    unittest.main()
