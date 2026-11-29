"""The harness-facing two-tool interface (engcalc/tool.py), exercised the way a weak local LLM calls it:
arguments as JSON strings, OpenAI tool_call objects, Python-literal dicts, flattened inputs, wrong units, typos,
garbage. Every error must come back as data with a machine-readable code and the fields needed to repair the call.

Expected numbers come from the calculators' own cited golden tests (Incropera 7e Example 1.1 etc.); the parity
tests at the end re-run EVERY golden of EVERY calculator through dispatch() to prove the tool path is identical to
the core path, and read every table through calc_run('table:...')."""
from __future__ import annotations

import json
import math
import re
import unittest

from engcalc.core import Registry, convert_to
from engcalc.tool import (ERROR_CODES, TABLE_PREFIX, accepted_units, calc_run, calc_search, dispatch,
                          dispatch_json, tool_schemas)

WALL = "thermal.plane_wall_conduction"
# Incropera, DeWitt, Bergman & Lavine, Fundamentals of Heat and Mass Transfer, 7th ed. (2011), Example 1.1:
# fireclay wall k = 1.7 W/(m*K), 0.5 m x 1.2 m, L = 0.15 m, T1 - T2 = 250 K -> q'' = 2833 W/m^2, q = 1700 W.
WALL_IN = {"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "150 mm", "delta_t": "250 K"}


def _reg():
    from engcalc.core.registry import default_registry
    return default_registry()


# ----------------------------------------------------------------------------------- tiny JSON-schema checker
def schema_errors(value, schema, path="$"):
    """Minimal JSON Schema subset used by tool_schemas(): type, enum, pattern, required, properties,
    additionalProperties, minLength, maxLength, anyOf, items."""
    errs = []
    if "anyOf" in schema:
        if all(schema_errors(value, s, path) for s in schema["anyOf"]):
            errs.append(f"{path}: matches no anyOf branch")
        return errs
    t = schema.get("type")
    types = {"object": dict, "string": str, "array": list, "boolean": bool, "integer": int,
             "number": (int, float)}
    if t is not None:
        ok = isinstance(value, types[t]) and not (t in ("number", "integer") and isinstance(value, bool))
        if not ok:
            return [f"{path}: expected {t}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} not in enum")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append(f"{path}: {value!r} does not match {schema['pattern']}")
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", 10 ** 9):
            errs.append(f"{path}: length out of bounds")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for r in schema.get("required", []):
            if r not in value:
                errs.append(f"{path}: missing required {r!r}")
        for k, v in value.items():
            if k in props:
                errs += schema_errors(v, props[k], f"{path}.{k}")
            elif schema.get("additionalProperties") is False:
                errs.append(f"{path}: additional property {k!r}")
            elif isinstance(schema.get("additionalProperties"), dict):
                errs += schema_errors(v, schema["additionalProperties"], f"{path}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            errs += schema_errors(v, schema["items"], f"{path}[{i}]")
    return errs


def params(name):
    return next(t["function"]["parameters"] for t in tool_schemas() if t["function"]["name"] == name)


def expect_error(test, res, code):
    test.assertIs(res["ok"], False, json.dumps(res)[:600])
    test.assertEqual(res["error"]["code"], code, json.dumps(res)[:800])
    test.assertIn(res["error"]["code"], ERROR_CODES)
    test.assertTrue(res["error"]["message"])
    test.assertTrue(res["error"]["fix"])
    test.assertTrue(res["next"])
    json.dumps(res, ensure_ascii=True)            # always JSON-serialisable
    return res["error"]


# ===================================================================================================== schemas
class Schemas(unittest.TestCase):
    def test_two_tools_with_tight_schemas(self):
        tools = tool_schemas()
        self.assertEqual([t["function"]["name"] for t in tools], ["calc_search", "calc_run"])
        for t in tools:
            self.assertEqual(t["type"], "function")
            p = t["function"]["parameters"]
            self.assertEqual(p["type"], "object")
            self.assertIs(p["additionalProperties"], False)
            self.assertTrue(t["function"]["description"])
        self.assertEqual(params("calc_search")["required"], ["query"])
        self.assertEqual(params("calc_run")["required"], ["id", "inputs"])
        self.assertEqual(params("calc_search")["properties"]["domain"]["enum"], sorted(_reg().domains))
        json.dumps(tools, ensure_ascii=True).encode("ascii")

    def test_id_pattern_admits_every_calculator_and_table(self):
        pat = params("calc_run")["properties"]["id"]["pattern"]
        reg = _reg()
        for cid in reg.calculators:
            self.assertRegex(cid, pat)
        for tid in reg.tables:
            self.assertRegex(TABLE_PREFIX + tid, pat)

    def test_llm_style_arguments_validate_against_the_schema(self):
        good = {"id": WALL, "inputs": dict(WALL_IN, extra_list=["1 mm", 2])}
        self.assertEqual(schema_errors(good, params("calc_run")), [])
        self.assertTrue(schema_errors({"id": WALL}, params("calc_run")))                    # inputs required
        self.assertTrue(schema_errors({"id": "Plane Wall!", "inputs": {}}, params("calc_run")))   # pattern
        self.assertTrue(schema_errors({"query": "wall", "limit": 3}, params("calc_search")))  # extra key
        self.assertEqual(schema_errors({"query": "wall", "domain": "thermal"}, params("calc_search")), [])
        ex = calc_run(None, WALL_IN)["error"]["example_call"]       # the example a BAD_REQUEST hands back
        self.assertEqual(schema_errors(ex, params("calc_run")), [])

    def test_error_codes_are_documented_in_readme(self):
        import os
        readme = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")
        with open(readme, encoding="utf-8") as f:
            text = f.read()
        for code in ERROR_CODES:
            self.assertIn(code, text, f"README.md must document error code {code}")


# ===================================================================================================== search
class Search(unittest.TestCase):
    def test_typical_questions_find_the_right_calculator(self):
        cases = {
            "pcb trace width for 2 A": "pcb_signal.trace_current_ipc2221",
            "heat loss through a wall": WALL,
            "bolt tightening torque for preload": "machine_elements.bolt_torque_preload",
            "ohms law": "electrical_circuits.ohms_law",
            "cantilever beam deflection point load": "mechanics_solids.beam_cantilever_point_load",
            "reynolds number in a pipe": "fluids.reynolds_number",
            "loan amortization schedule": "eng_economics.loan_amortization_schedule",
            "camera depth of field": None,
            "sound transmission loss of a wall": None,
        }
        for q, want in cases.items():
            with self.subTest(q=q):
                r = dispatch("calc_search", json.dumps({"query": q}))
                self.assertTrue(r["ok"])
                self.assertEqual(r["match"], "strong")
                if want:
                    self.assertIn(want, [x["id"] for x in r["results"][:3]])

    def test_result_shape_inputs_have_units_ranges_examples(self):
        r = calc_search("pcb trace width for 2 A")
        self.assertLessEqual(len(r["results"]), 5)
        top = r["results"][0]
        for key in ("id", "description", "domain", "confidence", "inputs", "outputs"):
            self.assertIn(key, top)
        self.assertNotIn("\n", top["description"])
        current = next(i for i in top["inputs"] if i["name"] == "current")
        self.assertEqual(current["unit"], "A")
        self.assertEqual(current["range"], "> 0 A and <= 35 A")
        self.assertTrue(current["example"])
        layer = next(i for i in top["inputs"] if i["name"] == "layer")
        self.assertEqual(layer["choices"], ["external", "internal"])
        self.assertIn("exactly 2 of current, width, temp_rise must be given", top["rules"])
        self.assertIn("calc_run", r["next"])

    def test_values_in_the_query_do_not_steer_the_ranking(self):
        # '350' must not match '0 to 350 degC' in the water-properties description
        r = calc_search("air properties at 350 K")
        self.assertIn(r["results"][0]["id"], ("thermal.air_properties", "fluids.air_properties"))
        r = calc_search("macrs depreciation 5 year property")          # '5 year' is an identifier here
        self.assertEqual(r["results"][0]["id"], "eng_economics.depreciation_macrs")

    def test_out_of_scope_reports_none(self):
        r = dispatch("calc_search", {"query": "sourdough bread fermentation"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["match"], "none")
        self.assertEqual(r["results"], [])
        self.assertIn("not covered", r["next"])

    def test_domain_filter_and_unknown_domain(self):
        r = calc_search("resistance", "pcb_signal")
        self.assertTrue(r["results"])
        self.assertTrue(all(x["domain"] == "pcb_signal" for x in r["results"]))
        r = calc_search("resistance", "PCB Signal")                      # normalised
        self.assertEqual(r["domain"], "pcb_signal")
        self.assertTrue(calc_search("resistance", "all")["ok"])          # 'all' = no filter
        e = expect_error(self, calc_search("wall", "thermo"), "UNKNOWN_DOMAIN")
        self.assertEqual(e["allowed"], sorted(_reg().domains))
        self.assertIn("thermal", e["did_you_mean"])

    def test_tables_are_offered_with_table_ids(self):
        r = calc_search("thermal conductivity of copper")
        ids = [t["id"] for t in r.get("tables", [])]
        self.assertIn("table:thermal.solids", ids)
        t = next(t for t in r["tables"] if t["id"] == "table:thermal.solids")
        self.assertEqual(t["kind"], "table")
        self.assertEqual(t["inputs"][0]["name"], "material")
        self.assertIn("copper_pure", t["inputs"][0]["choices"] + ["copper_pure"] * ("more_choices" in t["inputs"][0]))

    def test_malformed_search_calls(self):
        expect_error(self, dispatch("calc_search", {}), "BAD_REQUEST")
        expect_error(self, dispatch("calc_search", {"query": "   "}), "BAD_REQUEST")
        expect_error(self, dispatch("calc_search", {"query": 42}), "BAD_REQUEST")
        e = expect_error(self, dispatch("calc_search", "{query: beam"), "BAD_REQUEST")
        self.assertIn("JSON", e["message"])
        r = dispatch("calc_search", {"query": ["beam", "deflection"]})          # list of words is joined
        self.assertTrue(r["ok"])
        r = dispatch("calc_search", {"q": "beam deflection", "limit": "3", "verbose": True})   # aliases, extras
        self.assertTrue(r["ok"])
        self.assertLessEqual(len(r["results"]), 3)
        self.assertIn("verbose", " ".join(r["warnings"]))
        r = dispatch("search", {"question": "ohms law"})                   # tool-name alias
        self.assertEqual(r["results"][0]["id"], "electrical_circuits.ohms_law")


# ======================================================================================================== run
class RunHappyPath(unittest.TestCase):
    def check_wall(self, r):
        self.assertTrue(r["ok"], json.dumps(r)[:800])
        self.assertEqual(r["id"], WALL)
        self.assertAlmostEqual(r["outputs"]["q"]["value"], 1700.0, places=6)
        self.assertEqual(r["outputs"]["q"]["unit"], "W")
        self.assertEqual(r["outputs"]["q"]["text"], "1700 W")
        self.assertAlmostEqual(r["outputs"]["heat_flux"]["value"], 2833.33333, places=3)
        for key in ("formula", "assumptions", "citations"):
            self.assertTrue(r[key], key)
        self.assertIn("Incropera", " ".join(r["citations"]))
        self.assertEqual(r["confidence"], "high")
        self.assertIsInstance(r["warnings"], list)
        self.assertIn("q = 1700 W", r["summary"])
        self.assertEqual(r["inputs_used"]["thickness"], {"given": "150 mm", "value": 0.15, "unit": "m"})
        return r

    def test_plain_dict_call(self):
        r = self.check_wall(dispatch("calc_run", {"id": WALL, "inputs": WALL_IN}))
        self.assertEqual(r["warnings"], [])

    def test_openai_style_json_string_arguments(self):
        self.check_wall(dispatch("calc_run", json.dumps({"id": WALL, "inputs": WALL_IN})))

    def test_openai_tool_call_object(self):
        call = {"id": "call_1", "type": "function",
                "function": {"name": "calc_run", "arguments": json.dumps({"id": WALL, "inputs": WALL_IN})}}
        self.check_wall(dispatch(call))
        self.check_wall(dispatch(json.dumps({"name": "calc_run", "arguments": {"id": WALL, "inputs": WALL_IN}})))

    def test_python_literal_and_fenced_json(self):
        self.check_wall(dispatch("calc_run", str({"id": WALL, "inputs": WALL_IN})))      # single quotes
        fenced = "```json\n" + json.dumps({"id": WALL, "inputs": WALL_IN}) + "\n```"
        self.check_wall(dispatch("calc_run", fenced))

    def test_input_shapes_small_models_send(self):
        r = self.check_wall(dispatch("calc_run", {"id": WALL, "inputs": json.dumps(WALL_IN)}))
        self.assertIn("string", " ".join(r["warnings"]))
        r = self.check_wall(dispatch("calc_run", {"id": WALL, **WALL_IN}))                   # flattened
        self.assertIn("top level", " ".join(r["warnings"]))
        self.assertIn("top level", r["summary"])
        pairs = [{"name": k, "value": v} for k, v in WALL_IN.items()]
        self.check_wall(dispatch("calc_run", {"id": WALL, "inputs": pairs}))
        objs = {"k": {"value": 1.7, "unit": "W/(m*K)"}, "area": {"value": 0.6, "unit": "m^2"},
                "thickness": {"value": 150, "unit": "mm"}, "delta_t": {"value": 250, "unit": "K"}}
        self.check_wall(dispatch("calc_run", {"id": WALL, "inputs": objs}))
        self.check_wall(dispatch("calc_run", {"id": WALL, "inputs": ["k=1.7 W/(m*K)", "area=0.6 m^2",
                                                                     "thickness=150 mm", "delta_t=250 K"]}))
        self.check_wall(dispatch("calc_run", {"calculator": WALL, "arguments": WALL_IN}))     # key aliases

    def test_id_variants(self):
        self.check_wall(calc_run("plane_wall_conduction", WALL_IN))               # without domain
        self.check_wall(calc_run(" THERMAL.PLANE_WALL_CONDUCTION ", WALL_IN))     # case / spaces
        self.check_wall(calc_run("`thermal.plane_wall_conduction`", WALL_IN))     # markdown backticks
        self.check_wall(calc_run("engcalc.thermal.plane_wall_conduction", WALL_IN))   # package prefix
        self.check_wall(dispatch(None, {"id": WALL, "inputs": WALL_IN}))          # tool name missing -> inferred

    def test_list_input_and_unit_conversion_of_values(self):
        # hand: 10 lg(2 * 10^9) = 93.0103 dB (golden of acoustics.combine_sound_levels)
        r = calc_run("acoustics.combine_sound_levels", {"levels": ["90 dB", "90 dB"]})
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["outputs"]["total"]["value"], 93.0103, places=3)
        # imperial inputs are converted: 5.905512 in = 150 mm, 450 delta_degF = 250 K
        r = calc_run(WALL, dict(WALL_IN, thickness="5.905511811 in", delta_t="450 delta_degF"))
        self.assertAlmostEqual(r["outputs"]["q"]["value"], 1700.0, places=4)

    def test_temperature_rise_given_as_degC_is_flagged(self):
        r = calc_run("pcb_signal.trace_current_ipc2221", {"current": "1 A", "temp_rise": "10 degC",
                                                         "copper_weight": "1 oz/ft^2", "layer": "external"})
        self.assertTrue(r["ok"])
        self.assertIn("DIFFERENCE", " ".join(r["warnings"]))
        # hand golden of the calculator: w = 11.640001 mil for 1 A, 10 K rise, 1 oz external
        self.assertAlmostEqual(r["outputs"]["width_mil"]["value"], 11.640001, places=4)

    def test_low_confidence_results_carry_a_warning(self):
        r = calc_run("pcb_signal.differential_microstrip", {"z0": "50 ohm", "spacing": "0.2 mm", "height": "0.2 mm"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["confidence"], "low")
        self.assertIn("LOW-confidence", r["warnings"][0])
        self.assertIn("WARNING: LOW-confidence", r["summary"])


class RunErrors(unittest.TestCase):
    def test_missing_unit(self):
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, thickness=150)), "MISSING_UNIT")
        self.assertEqual(e["input"], "thickness")
        self.assertEqual(e["expected_quantity"], "length")
        for u in ("mm", "m", "in"):
            self.assertIn(u, e["accepted_units"])
        self.assertIn("never guess", e["fix"])

    def test_wrong_unit_mass_for_force(self):
        e = expect_error(self, calc_run("machine_elements.bolt_torque_preload",
                                        {"thread": "M10", "torque_coefficient": 0.2, "preload": "25 kg"}),
                         "WRONG_UNIT")
        self.assertEqual(e["input"], "preload")
        self.assertEqual(e["expected_quantity"], "force")
        for u in ("N", "kN", "lbf", "kgf"):
            self.assertIn(u, e["accepted_units"])
        self.assertIn("kgf", e["fix"])

    def test_wrong_unit_temperature(self):
        e = expect_error(self, calc_run("thermal.air_properties", {"t": "300 m"}), "WRONG_UNIT")
        self.assertEqual(e["accepted_units"], ["degC", "degF", "K", "degR"])

    def test_unknown_unit(self):
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, thickness="150 mmm")), "UNKNOWN_UNIT")
        self.assertEqual(e["did_you_mean"], ["mm"])
        self.assertIn("mm", e["accepted_units"])

    def test_out_of_range_gives_the_valid_range(self):
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, k="6000 W/(m*K)")), "OUT_OF_RANGE")
        self.assertEqual(e["input"], "k")
        self.assertEqual(e["valid_range"]["max"], 5000.0)
        self.assertEqual(e["valid_range"]["gt"], 0.0)
        self.assertEqual(e["valid_range"]["unit"], "W/(m*K)")
        self.assertEqual(e["given_in_declared_unit"], 6000.0)
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, thickness="-5 mm")), "OUT_OF_RANGE")
        self.assertEqual(e["valid_range"]["text"], "> 0 m")
        e = expect_error(self, calc_run("thermal.air_properties", {"t": "-300 degC"}), "OUT_OF_RANGE")
        self.assertIn("absolute zero", e["message"])

    def test_missing_input(self):
        r = calc_run(WALL, {"k": "1.7 W/(m*K)", "area": "0.6 m^2"})
        e = expect_error(self, r, "MISSING_INPUT")
        self.assertEqual(e["missing"], ["thickness", "delta_t"])
        self.assertEqual([i["name"] for i in r["expected_inputs"]], ["k", "material", "area", "thickness", "delta_t"])
        self.assertIn("never invent", r["next"])
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, thickness=None)), "MISSING_INPUT")
        self.assertEqual(e["missing"], ["thickness"])

    def test_unknown_input(self):
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, thicknes="1 mm")), "UNKNOWN_INPUT")
        self.assertEqual(e["did_you_mean"], {"thicknes": "thickness"})
        self.assertIn("thickness", e["valid_inputs"])

    def test_duplicate_input_via_alias(self):
        expect_error(self, calc_run("electrical_circuits.ohms_law", {"v": "12 V", "voltage": "12 V", "r": "4 ohm"}),
                     "DUPLICATE_INPUT")

    def test_bad_choice_and_unverified_row(self):
        e = expect_error(self, calc_run(WALL, {"material": "coper", "area": "0.6 m^2", "thickness": "150 mm",
                                               "delta_t": "250 K"}), "BAD_CHOICE")
        self.assertEqual(e["did_you_mean"][0], "copper_pure")
        self.assertIn("copper_pure", e["allowed"])
        e = expect_error(self, calc_run(WALL, {"material": "fr4_laminate_through_plane", "area": "0.6 m^2",
                                               "thickness": "150 mm", "delta_t": "250 K"}), "UNVERIFIED_EXCLUDED")
        self.assertNotIn("fr4_laminate_through_plane", e["allowed"])

    def test_constraint_violated(self):
        r = calc_run("electrical_circuits.ohms_law", {"v": "12 V", "r": "4 ohm", "i": "3 A"})
        e = expect_error(self, r, "CONSTRAINT_VIOLATED")
        self.assertEqual(e["rule"], "exactly 2 of v, i, r, p must be given")

    def test_bad_value(self):
        e = expect_error(self, calc_run(WALL, dict(WALL_IN, area="1,000 m^2")), "BAD_VALUE")
        self.assertIn("comma", e["message"])
        expect_error(self, calc_run(WALL, dict(WALL_IN, thickness="about ten mm")), "BAD_VALUE")
        expect_error(self, calc_run(WALL, dict(WALL_IN, thickness=["1 mm"])), "BAD_VALUE")

    def test_list_item_errors_name_the_item(self):
        e = expect_error(self, calc_run("acoustics.combine_sound_levels", {"levels": ["90 dB", 90]}), "MISSING_UNIT")
        self.assertEqual(e["input"], "levels[1]")
        self.assertEqual(e["given"], 90)
        self.assertEqual(e["accepted_units"], ["dB"])
        e = expect_error(self, calc_run("acoustics.combine_sound_levels", {"levels": ["90 dB", "90 kg"]}),
                         "WRONG_UNIT")
        self.assertEqual(e["given"], "90 kg")

    def test_output_units_option(self):
        r = calc_run("electrical_circuits.ohms_law", {"v": "12 V", "r": "4 ohm"}, output_units={"i": "mA"})
        self.assertEqual(r["outputs"]["i"]["text"], "3000 mA")        # hand: 12 V / 4 ohm = 3 A = 3000 mA
        e = expect_error(self, calc_run("electrical_circuits.ohms_law", {"v": "12 V", "r": "4 ohm"},
                                        output_units={"i": "kg"}), "WRONG_UNIT")
        self.assertEqual(e["output"], "i")
        self.assertIn("mA", e["accepted_units"])

    def test_validity_refusals(self):
        expect_error(self, calc_run("acoustics.helmholtz_resonator",
                                    {"cavity_volume": "1 L", "neck_radius": "1 cm", "target_frequency": "300 Hz",
                                     "outer_end": "flanged"}), "OUTSIDE_VALIDITY")
        e = expect_error(self, calc_run("optics_cameras.focus_for_depth_of_field",
                                        {"focal_length": "50 mm", "near_limit": "0.3 m",
                                         "circle_of_confusion": "0.01 mm"}), "RESULT_OUT_OF_RANGE")
        self.assertEqual(e["output"], "f_number")
        expect_error(self, calc_run("dynamics_vibration.newton_second_law",
                                    {"force": "10 N", "acceleration": "0 m/s^2"}), "CALCULATION_FAILED")

    def test_unknown_id_and_bad_requests(self):
        e = expect_error(self, calc_run("pcb_signal.ipc2221_trace_width", {}), "UNKNOWN_ID")
        self.assertIn("pcb_signal.trace_current_ipc2221", e["did_you_mean"])
        expect_error(self, calc_run(None, WALL_IN), "BAD_REQUEST")
        expect_error(self, calc_run(42, WALL_IN), "BAD_REQUEST")
        expect_error(self, calc_run(WALL, "garbage"), "BAD_REQUEST")
        expect_error(self, calc_run(WALL, 3.5), "BAD_REQUEST")
        expect_error(self, dispatch("calc_run", "{not json"), "BAD_REQUEST")
        expect_error(self, dispatch("calc_run", [1, 2]), "BAD_REQUEST")
        e = expect_error(self, dispatch("calc_run", {"query": "beam deflection"}), "BAD_REQUEST")
        self.assertIn("calc_search", e["fix"])
        e = expect_error(self, dispatch("frobnicate", {"query": "x"}), "UNKNOWN_TOOL")
        self.assertEqual(e["allowed"], ["calc_search", "calc_run"])

    def test_never_raises_on_garbage(self):
        odd = [None, 0, -1, 1e308, float("nan"), True, "", " ", "{}", "[]", "null", "x" * 5000, [], [None], {},
               {"id": None}, {"id": [WALL]}, {"id": WALL, "inputs": None}, {"id": WALL, "inputs": [1, 2, 3]},
               {"id": WALL, "inputs": {"k": float("inf")}}, {"id": WALL, "inputs": {"k": {"nested": {"x": 1}}}},
               {"id": WALL, "inputs": {"k": "1e999 W/(m*K)"}}, {"id": "table:", "inputs": {}},
               {"id": "table:nope.nothing", "inputs": {}}, {"id": "table:thermal.solids", "inputs": {"x": 1}},
               {"id": "table:thermal.air_1atm", "inputs": {"T": [1, 2]}}, "µΩ ℃", "{'id': 1+2}",
               "{" * 3000 + "}" * 3000]
        for name in ("calc_search", "calc_run", None, "", 7, "calc_runn"):
            for a in odd:
                with self.subTest(name=name, a=repr(a)[:60]):
                    r = dispatch(name, a)
                    self.assertIsInstance(r, dict)
                    self.assertIn(r["ok"], (True, False))
                    if not r["ok"]:
                        self.assertIn(r["error"]["code"], ERROR_CODES)
                        self.assertNotEqual(r["error"]["code"], "INTERNAL_ERROR", json.dumps(r)[:600])
                    s = dispatch_json(name, a)
                    s.encode("ascii")
                    json.loads(s)


class WeakModelRepairsItsCall(unittest.TestCase):
    """A scripted 'weak model' that only follows the machine-readable error fields mechanically must reach a
    successful run: the errors are actionable without understanding the prose."""

    def test_repair_unknown_id(self):
        r = calc_run("plane_wall_heat_conduction", WALL_IN)
        e = expect_error(self, r, "UNKNOWN_ID")
        self.assertTrue(calc_run(e["did_you_mean"][0], WALL_IN)["ok"])

    def test_repair_unknown_input_names(self):
        bad = {"K": "1.7 W/(m*K)", "areaa": "0.6 m^2", "thicknes": "150 mm", "delta_t": "250 K"}
        r = calc_run(WALL, bad)
        e = expect_error(self, r, "UNKNOWN_INPUT")
        fixed = {e["did_you_mean"].get(k, k): v for k, v in bad.items()}
        self.assertTrue(calc_run(WALL, fixed)["ok"])

    def test_repair_unit_spelling(self):
        r = calc_run(WALL, dict(WALL_IN, thickness="150 mmm"))
        e = expect_error(self, r, "UNKNOWN_UNIT")
        num = e["given"].split()[0]
        self.assertTrue(calc_run(WALL, dict(WALL_IN, thickness=f"{num} {e['did_you_mean'][0]}"))["ok"])

    def test_repair_missing_unit_with_the_users_unit(self):
        # the user said "150 mm"; the model dropped the unit; accepted_units lets it check 'mm' is valid
        r = calc_run(WALL, dict(WALL_IN, thickness=150))
        e = expect_error(self, r, "MISSING_UNIT")
        self.assertIn("mm", e["accepted_units"])
        self.check_q(calc_run(WALL, dict(WALL_IN, thickness=f"{e['given']} mm")))

    def test_repair_choice(self):
        r = calc_run(WALL, {"material": "Copper Pure", "area": "0.6 m^2", "thickness": "150 mm", "delta_t": "250 K"})
        self.assertTrue(r["ok"])                                         # normalised spelling is accepted
        r = calc_run(WALL, {"material": "coppr", "area": "0.6 m^2", "thickness": "150 mm", "delta_t": "250 K"})
        e = expect_error(self, r, "BAD_CHOICE")
        r = calc_run(WALL, {"material": e["did_you_mean"][0], "area": "0.6 m^2", "thickness": "150 mm",
                            "delta_t": "250 K"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["inputs_used"]["material"]["value"], "copper_pure")

    def test_repair_missing_table_axis(self):
        r = calc_run("table:thermal.air_1atm", {})
        e = expect_error(self, r, "MISSING_INPUT")
        self.assertEqual(e["missing"], ["T"])
        axis = next(i for i in r["expected_inputs"] if i["name"] == "T")
        self.assertTrue(calc_run("table:thermal.air_1atm", {"T": axis["example"]})["ok"])

    def check_q(self, r):
        self.assertTrue(r["ok"], json.dumps(r)[:600])
        self.assertAlmostEqual(r["outputs"]["q"]["value"], 1700.0, places=6)


class Tables(unittest.TestCase):
    def test_exact_row(self):
        # thermal.solids copper_pure row: Incropera 7e Table A.1 (rho 8933 kg/m^3, cp 385 J/(kg*K), k 401 W/(m*K))
        r = calc_run("table:thermal.solids", {"material": "copper_pure"})
        self.assertTrue(r["ok"], json.dumps(r)[:600])
        self.assertEqual(r["outputs"]["k"]["value"], 401)
        self.assertEqual(r["outputs"]["k"]["unit"], "W/(m*K)")
        self.assertIn("Incropera", " ".join(r["citations"]))
        self.assertTrue(r["formula"][0].startswith("table lookup"))

    def test_interpolated_row_and_refusals(self):
        r = calc_run("table:thermal.air_1atm", {"T": "77 degC"})        # 350.15 K: between the 350 and 400 K rows
        self.assertTrue(r["ok"], json.dumps(r)[:600])
        self.assertIn("interpolation", r["formula"][0])
        e = expect_error(self, calc_run("table:thermal.air_1atm", {"T": "5000 K"}), "OUT_OF_RANGE")
        self.assertEqual((e["valid_range"]["min"], e["valid_range"]["max"]), (100, 1200))
        e = expect_error(self, calc_run("table:thermal.air_1atm", {"T": "350"}), "MISSING_UNIT")
        self.assertIn("degC", e["accepted_units"])
        expect_error(self, calc_run("table:thermal.air_1atm", {"T": "350 m"}), "WRONG_UNIT")
        expect_error(self, calc_run("table:thermal.solids", {"material": "unobtainium"}), "BAD_CHOICE")
        expect_error(self, calc_run("table:thermal.solids", {"material": "fr4_laminate_through_plane"}),
                     "UNVERIFIED_EXCLUDED")
        expect_error(self, calc_run("table:thermal.solids", {"materia": "copper_pure"}), "UNKNOWN_INPUT")
        expect_error(self, calc_run("table:thermal.solids", {}), "MISSING_INPUT")
        expect_error(self, calc_run("table:thermal.nothing", {}), "UNKNOWN_ID")

    def test_bare_table_id_also_resolves(self):
        self.assertTrue(calc_run("thermal.solids", {"material": "copper_pure"})["ok"])


class CommandLine(unittest.TestCase):
    def test_tool_command(self):
        import os
        import subprocess
        import sys
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        env.pop("ENGCALC_EXTRA_PACKAGES", None)

        def cli(*args, stdin=None):
            p = subprocess.run([sys.executable, "-m", "engcalc", "tool", *args], cwd=root, env=env, input=stdin,
                               capture_output=True, timeout=120)
            return p.returncode, json.loads(p.stdout.decode("ascii"))
        code, out = cli("calc_run", json.dumps({"id": "electrical_circuits.ohms_law",
                                                "inputs": {"v": "12 V", "r": "4 ohm"}}))
        self.assertEqual(code, 0)
        self.assertEqual(out["outputs"]["i"]["value"], 3.0)          # hand: 12 V / 4 ohm = 3 A
        code, out = cli("calc_search", "-", stdin=b'{"query": "ohms law"}')
        self.assertEqual(code, 0)
        self.assertEqual(out["results"][0]["id"], "electrical_circuits.ohms_law")
        code, out = cli("calc_run", '{"id": "electrical_circuits.ohms_law", "inputs": {"v": 12}}')
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "MISSING_UNIT")
        code, out = cli("--schemas")
        self.assertEqual([t["function"]["name"] for t in out], ["calc_search", "calc_run"])


# ============================================================================== parity: every calculator & table
class EveryCalculatorThroughTheTool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry().load_all(strict=True)

    def test_every_calculator_is_found_by_search_on_its_id(self):
        for cid in self.reg.calculators:
            with self.subTest(cid):
                r = calc_search(cid, registry=self.reg)
                self.assertTrue(r["ok"], json.dumps(r)[:600])
                self.assertEqual(r["results"][0]["id"], cid)
                self.assertEqual(len(r["results"][0]["inputs"]), len(self.reg.calculators[cid].inputs))

    def test_every_golden_through_dispatch(self):
        n_value = n_refusal = 0
        for cid, calc in sorted(self.reg.calculators.items()):
            for gi, g in enumerate(calc.golden):
                args = json.dumps({"id": cid, "inputs": g.inputs})      # what an OpenAI-style runtime delivers
                r = dispatch("calc_run", args, registry=self.reg)
                with self.subTest(f"{cid} golden[{gi}]"):
                    if g.raises is not None:
                        n_refusal += 1
                        self.assertFalse(r["ok"], json.dumps(r)[:400])
                        self.assertIn(r["error"]["code"], ERROR_CODES)
                        self.assertNotEqual(r["error"]["code"], "INTERNAL_ERROR", r["error"]["message"])
                        self.assertTrue(r["error"]["fix"])
                        continue
                    n_value += 1
                    self.assertTrue(r["ok"], json.dumps(r)[:600])
                    for k, exp in g.expected.items():
                        o = calc.output_map[k]
                        got = r["outputs"][k]["value"]
                        exps, gots = (exp, got) if o.many else ([exp], [got])
                        self.assertEqual(len(exps), len(gots), k)
                        for e1, g1 in zip(exps, gots):
                            if o.kind in ("text", "bool"):
                                self.assertEqual(g1, e1, k)
                                continue
                            ev = convert_to(e1, o._unit).value if isinstance(e1, str) else float(e1)
                            self.assertTrue(math.isclose(g1, ev, rel_tol=g.tol.get(k, g.rel_tol), abs_tol=g.abs_tol),
                                            f"{k}: got {g1}, expected {ev} ({g.source[:80]})")
        self.assertGreaterEqual(n_value, 2 * len(self.reg.calculators))
        self.assertGreater(n_refusal, 0)

    def test_every_table_row_reachable_through_calc_run(self):
        for tid, tbl in sorted(self.reg.tables.items()):
            rows = tbl._visible(False)
            if not rows:
                continue
            for row in (rows[0], rows[-1]):
                inputs = {k: str(row[k]) for k in tbl.key}
                if tbl.axis:
                    col = tbl.columns[tbl.axis]
                    x = row[tbl.axis]
                    inputs[tbl.axis] = f"{x!r} {col.unit}" if col._unit.dim.dimensionless is False \
                        or col._unit.level is not None else x
                with self.subTest(f"{tid} {inputs}"):
                    r = calc_run(TABLE_PREFIX + tid, inputs, registry=self.reg)
                    self.assertTrue(r["ok"], json.dumps(r)[:600])
                    for c, out in r["outputs"].items():
                        if row.get(c) is not None:
                            want = row[c]
                            if isinstance(want, float):
                                self.assertTrue(math.isclose(out["value"], want, rel_tol=1e-9), (c, out, want))
                            else:
                                self.assertEqual(out["value"], want, c)
                    self.assertTrue(r["citations"])

    def test_unit_hints_parse(self):
        # every unit offered in accepted_units must itself be accepted by the parser for that input
        seen = set()
        for calc in self.reg.calculators.values():
            for inp in calc.inputs:
                if inp.kind != "quantity" or inp.unit in seen:
                    continue
                seen.add(inp.unit)
                for u in accepted_units(inp.unit)["units"]:
                    with self.subTest(declared=inp.unit, offered=u):
                        val = "1" if u == "1" else f"1 {u}"
                        if inp._unit.level is not None and u == inp._unit.level.name:
                            val = f"10 {u}"
                        convert_to(val, inp._unit)


if __name__ == "__main__":
    unittest.main()
