"""Calculator framework: the registration contract and the run-time behaviour."""
from __future__ import annotations

import math
import unittest

from engcalc.core import (CalculationError, Constraint, Golden, Input, InputError, Output, RangeError,
                          RegistrationError, Registry, cite)
from engcalc.core.errors import DimensionError

from .helpers import CIT, make_calc

G2 = [Golden({"length": "10 mm"}, {"double": 10.0}, source="hand: 2*10*0.5 = 10", kind="hand"),
      Golden({"length": "20 mm"}, {"double": 20.0}, source="hand: 2*20*0.5 = 20", kind="hand")]


class Contract(unittest.TestCase):
    """Each case breaks one rule; registration must refuse it and name the problem."""

    def bad(self, needle, **over):
        with self.assertRaises(RegistrationError) as cm:
            make_calc(**over)
        self.assertIn(needle, str(cm.exception))
        return cm.exception

    def test_valid_calculator_registers(self):
        c = make_calc()
        self.assertEqual(c.id, "testdom.widget")
        self.assertEqual(c.domain, "testdom")

    def test_needs_two_value_goldens(self):
        self.bad("at least 2 golden", golden=G2[:1])
        self.bad("at least 2 golden", golden=G2[:1] + [Golden({"length": "0 mm"}, raises="RangeError",
                                                              source="refused", kind="hand")])

    def test_golden_rules(self):
        self.bad("source is required", golden=[Golden({"length": "1 mm"}, {"double": 1.0}), G2[1]])
        self.bad("must show the arithmetic", golden=[Golden({"length": "1 mm"}, {"double": 1.0}, source="by hand",
                                                            kind="hand"), G2[1]])
        self.bad("unknown input names", golden=[Golden({"len": "1 mm"}, {"double": 1.0}, source="a = 1",
                                                       kind="hand"), G2[1]])
        self.bad("unknown output names", golden=[Golden({"length": "1 mm"}, {"triple": 1.0}, source="a = 1",
                                                        kind="hand"), G2[1]])
        self.bad("kind must be one of", golden=[Golden({"length": "1 mm"}, {"double": 1.0}, source="x",
                                                       kind="vibes"), G2[1]])
        self.bad("raises must be one of", golden=G2 + [Golden({"length": "1 mm"}, raises="Oops", source="x")])

    def test_citation_rules(self):
        self.bad("at least one citation", citations=[])
        self.bad("no year and no URL", citations=[cite("Some Book", "Ch. 1")])
        self.bad("needs a locator", citations=[cite("Some Book, 2nd ed. (2001)")])
        self.bad("expected a Citation", citations=["Some Book (2001) p. 3"])

    def test_text_rules(self):
        self.bad("title is required", title="")
        self.bad("assumptions must be", assumptions=[])
        self.bad("formula is required", formula=[])
        self.bad("confidence must be one of", confidence="pretty sure")
        self.bad("ASCII", description="length in " + chr(0xB5) + "m")
        self.bad("snake_case", id="Widget-1")
        self.bad("domain prefix", id="other.widget")

    def test_signature_rules(self):
        self.bad("do not match input names", fn=lambda length: {"double": 1.0})
        self.bad("has a default", fn=lambda length, factor=0.5: {"double": 1.0})
        self.bad("*args", fn=lambda length, factor, *rest: {"double": 1.0})

    def test_input_rules(self):
        base = Input("factor", "1", "a fraction", min=0, max=1, default=0.5, default_note="test default")
        self.bad("bad unit", inputs=[Input("length", "furlongs", "a length"), base])
        self.bad("default_note is required", inputs=[Input("length", "mm", "a length", default=5), base])
        self.bad("out of range", inputs=[Input("length", "mm", "a length", max=10, default="20 mm",
                                               default_note="x"), base])
        self.bad("lower bound", inputs=[Input("length", "mm", "a length", min=10, max=5), base])
        self.bad("min OR gt", inputs=[Input("length", "mm", "a length", min=0, gt=0), base])
        self.bad("description is required", inputs=[Input("length", "mm"), base])
        self.bad("duplicate input name", inputs=[Input("length", "mm", "a"), Input("length", "mm", "b"), base],
                 fn=lambda length, factor: {"double": 1.0})
        self.bad("not one of the choices", inputs=[Input("length", "mm", "a length"),
                                                   Input("factor", choices=["a", "b"], default="c",
                                                         description="x", default_note="x")])
        self.bad("integer inputs must be dimensionless", inputs=[Input("length", "mm", "a", integer=True), base])

    def test_temperature_difference_lint(self):
        """The local-engineer lmtd bug: a difference-valued input declared in absolute K."""
        mk = lambda unit, ok=False: make_calc(  # noqa: E731
            inputs=[Input("lmtd", unit, "log-mean temperature difference", gt=0, abs_temp_ok=ok)],
            outputs=[Output("double", "1", "x")], fn=lambda lmtd: {"double": 1.0},
            golden=[Golden({"lmtd": "10 K"}, {"double": 1.0}, source="a = 1", kind="hand"),
                    Golden({"lmtd": "20 K"}, {"double": 1.0}, source="a = 1", kind="hand")])
        with self.assertRaises(RegistrationError) as cm:
            mk("K")
        self.assertIn("delta_K", str(cm.exception))
        mk("delta_K")          # correct declaration
        mk("K", ok=True)       # explicit override

    def test_all_problems_reported_at_once(self):
        e = self.bad("title is required", title="", assumptions=[], citations=[])
        self.assertGreaterEqual(len(e.details["problems"]), 3)


class Running(unittest.TestCase):
    def setUp(self):
        self.reg = Registry()
        self.c = make_calc()
        self.reg.add_calculator(self.c)

    def run_(self, inputs, **kw):
        return self.c.run(inputs, registry=self.reg, **kw)

    def test_declared_unit_is_what_the_function_gets(self):
        seen = {}

        def fn(length, factor):
            seen["length"] = length
            return {"double": 2 * length * factor}
        c = make_calc(fn=fn)
        res = c.run({"length": "0.5 in", "factor": "100 %"}, registry=self.reg)
        self.assertAlmostEqual(seen["length"], 12.7, places=12)            # mm, as declared
        self.assertAlmostEqual(res["outputs"]["double"]["value"], 25.4, places=12)
        self.assertEqual(res["outputs"]["double"]["unit"], "mm")
        self.assertEqual(res["outputs"]["double"]["text"], "25.4 mm")

    def test_result_carries_provenance(self):
        res = self.run_({"length": "10 mm"})
        for k in ("formula", "assumptions", "citations", "confidence", "inputs", "outputs"):
            self.assertIn(k, res)
        self.assertTrue(res["inputs"]["factor"]["default_used"])
        self.assertIn("Test Handbook", res["citations"][0])

    def test_output_units_override(self):
        res = self.run_({"length": "10 mm"}, output_units={"double": "in"})
        self.assertAlmostEqual(res["outputs"]["double"]["value"], 10 / 25.4, places=12)
        with self.assertRaises(DimensionError):
            self.run_({"length": "10 mm"}, output_units={"double": "kg"})
        with self.assertRaises(InputError):
            self.run_({"length": "10 mm"}, output_units={"nope": "in"})

    def test_range_refusal_has_fix(self):
        with self.assertRaises(RangeError) as cm:
            self.run_({"length": "2 m"})
        e = cm.exception
        self.assertIn("2 m", e.message)
        self.assertIn("2000 mm", e.message)
        self.assertIn("1000 mm", e.message)
        self.assertIn("test envelope", e.message)
        self.assertIn("between", e.fix)
        self.assertEqual(e.field, "length")
        with self.assertRaises(RangeError):
            self.run_({"length": "0 mm"})           # gt=0 is exclusive

    def test_percent_hint(self):
        with self.assertRaises(RangeError) as cm:
            self.run_({"length": "10 mm", "factor": 50})
        self.assertIn("'50 %'", cm.exception.fix)

    def test_bare_numbers(self):
        with self.assertRaises(InputError) as cm:
            self.run_({"length": 10})
        self.assertIn("no unit", cm.exception.message)
        res = self.run_({"length": 10}, policy="declared")
        self.assertEqual(res["outputs"]["double"]["value"], 10.0)
        self.assertTrue(any("no unit given" in w for w in res["warnings"]))

    def test_missing_and_unknown_inputs(self):
        with self.assertRaises(InputError) as cm:
            self.run_({})
        self.assertIn("length", cm.exception.message)
        self.assertIn("e.g. '10 mm'", cm.exception.fix)
        with self.assertRaises(InputError) as cm:
            self.run_({"length": "1 mm", "lenght": "2 mm"})
        self.assertIn("did you mean 'length'", cm.exception.message)

    def test_name_matching_case_and_alias(self):
        c = make_calc(inputs=[Input("length", "mm", "a length", gt=0, aliases=("l", "len")),
                              Input("factor", "1", "f", min=0, max=1, default=0.5, default_note="x")])
        self.assertEqual(c.run({"LENGTH": "1 mm"}, registry=self.reg)["outputs"]["double"]["value"], 1.0)
        self.assertEqual(c.run({"len": "1 mm"}, registry=self.reg)["outputs"]["double"]["value"], 1.0)
        with self.assertRaises(InputError):
            c.run({"len": "1 mm", "length": "2 mm"}, registry=self.reg)

    def test_choice_bool_int_text_inputs(self):
        def fn(mode, flag, teeth, label):
            return {"code": f"{mode}|{flag}|{teeth}|{label}"}
        gold = [Golden({"mode": "Fast", "flag": "yes", "teeth": 12, "label": "a"}, {"code": "fast|True|12|a"},
                       source="hand: code = fast|True|12|a", kind="hand"),
                Golden({"mode": "slow lane", "flag": False, "teeth": "20", "label": "b"},
                       {"code": "slow_lane|False|20|b"}, source="hand: code = slow_lane|False|20|b", kind="hand")]
        c = make_calc(id="kinds", fn=fn, golden=gold,
                      inputs=[Input("mode", choices={"fast": "quick", "slow_lane": "careful"}, description="mode"),
                              Input("flag", "bool", "a flag"),
                              Input("teeth", "1", "tooth count", integer=True, min=6, max=200),
                              Input("label", "text", "a label")],
                      outputs=[Output("code", "text", "echo")])
        for o in c.run_goldens(self.reg):
            self.assertTrue(o.passed, o.message)
        with self.assertRaises(InputError) as cm:
            c.run({"mode": "fsat", "flag": True, "teeth": 12, "label": "x"}, registry=self.reg)
        self.assertIn("fast", cm.exception.fix)
        with self.assertRaises(InputError):
            c.run({"mode": "fast", "flag": "maybe", "teeth": 12, "label": "x"}, registry=self.reg)
        with self.assertRaises(InputError):
            c.run({"mode": "fast", "flag": True, "teeth": 12.5, "label": "x"}, registry=self.reg)
        with self.assertRaises(RangeError):
            c.run({"mode": "fast", "flag": True, "teeth": 3, "label": "x"}, registry=self.reg)
        with self.assertRaises(InputError):
            c.run({"mode": "fast", "flag": True, "teeth": 12, "label": 5}, registry=self.reg)

    def test_constraints(self):
        c = make_calc(constraints=[Constraint("length > factor", lambda v: v["length"] > v["factor"],
                                              fix="make length larger")])
        with self.assertRaises(InputError) as cm:
            c.run({"length": "0.2 mm", "factor": 0.5}, registry=self.reg)
        self.assertIn("constraint violated", cm.exception.message)
        self.assertEqual(cm.exception.fix, "make length larger")

    def test_soft_range_warns(self):
        c = make_calc(inputs=[Input("length", "mm", "a length", gt=0, soft_max=100, soft_note="typical"),
                              Input("factor", "1", "f", min=0, max=1, default=0.5, default_note="x")])
        res = c.run({"length": "500 mm"}, registry=self.reg)
        self.assertTrue(any("typical" in w for w in res["warnings"]))

    def test_function_errors_become_calculation_errors(self):
        cases = [(lambda length, factor: {"double": 1 / 0}, "division by zero"),
                 (lambda length, factor: {"double": math.inf}, "not finite"),
                 (lambda length, factor: {"double": math.sqrt(-1)}, "math error"),
                 (lambda length, factor: {}, "do not match"),
                 (lambda length, factor: {"double": 1.0, "extra": 2.0}, "do not match"),
                 (lambda length, factor: {"double": "big"}, "not a number"),
                 (lambda length, factor: 5.0, "expected a dict"),
                 (lambda length, factor: {"double": [].pop()}, "internal error")]
        for fn, needle in cases:
            with self.subTest(needle), self.assertRaises(CalculationError) as cm:
                make_calc(fn=fn).run({"length": "1 mm"}, registry=self.reg)
            self.assertIn(needle, cm.exception.message)

    def test_function_may_raise_range_error_and_warn(self):
        def fn(length, factor):
            if length > 100:
                raise RangeError("correlation only valid below 100 mm", fix="use another method")
            return {"double": 2 * length * factor, "_warnings": ["approximate"]}
        c = make_calc(fn=fn)
        self.assertEqual(c.run({"length": "1 mm"}, registry=self.reg)["warnings"], ["approximate"])
        with self.assertRaises(RangeError):
            c.run({"length": "200 mm"}, registry=self.reg)

    def test_output_bounds(self):
        c = make_calc(outputs=[Output("double", "mm", "x", max=5.0, bound_note="chart limit")])
        with self.assertRaises(RangeError) as cm:
            c.run({"length": "10 mm"}, registry=self.reg)
        self.assertIn("chart limit", cm.exception.message)
        c = make_calc(outputs=[Output("double", "mm", "x", max=5.0, warn_only=True)])
        self.assertTrue(c.run({"length": "10 mm"}, registry=self.reg)["warnings"])

    def test_text_formatting_money_and_sig(self):
        c = make_calc(id="money", fn=lambda price, qty: {"total": price * qty, "per": price / 3},
                      inputs=[Input("price", "USD", "unit price", gt=0), Input("qty", "1", "count", integer=True,
                                                                               min=1)],
                      outputs=[Output("total", "USD", "total cost"), Output("per", "USD", "a third", sig=3)],
                      golden=[Golden({"price": "$10", "qty": 3}, {"total": 30.0}, source="hand: 10*3 = 30",
                                     kind="hand"),
                              Golden({"price": "250 cent", "qty": 2}, {"total": 5.0}, source="hand: 2.5*2 = 5",
                                     kind="hand")])
        res = c.run({"price": "$250000", "qty": 1}, registry=self.reg)
        self.assertEqual(res["outputs"]["total"]["text"], "250000.00 USD")
        self.assertEqual(res["outputs"]["per"]["text"], "8.33e4 USD")
        with self.assertRaises(RegistrationError):
            make_calc(outputs=[Output("double", "mm", "x", sig=0)])

    def test_confidence_warnings(self):
        res = make_calc(confidence="unverified").run({"length": "1 mm"}, registry=self.reg)
        self.assertTrue(res["warnings"][0].startswith("UNVERIFIED"))
        res = make_calc(confidence="low").run({"length": "1 mm"}, registry=self.reg)
        self.assertTrue(res["warnings"][0].startswith("LOW"))

    def test_compute_uses_declared_units(self):
        self.assertEqual(self.c.compute(length=10.0), {"double": 10.0})
        self.assertEqual(self.c(length=10.0, factor=1.0), {"double": 20.0})
        with self.assertRaises(RangeError):
            self.c.compute(length=5000.0)
        with self.assertRaises(InputError):
            self.c.compute(length="10 mm")
        with self.assertRaises(InputError):
            self.c.compute(width=1.0)

    def test_absolute_temperature_input(self):
        seen = {}

        def fn(t):
            seen["t"] = t
            return {"out": t}
        c = make_calc(id="temp", fn=fn, inputs=[Input("t", "degC", "a temperature", min=-50, max=150)],
                      outputs=[Output("out", "degC", "echo")],
                      golden=[Golden({"t": "77 degF"}, {"out": 25.0}, source="hand: (77-32)*5/9 = 25", kind="hand"),
                              Golden({"t": "300 K"}, {"out": "26.85 degC"}, source="hand: 300-273.15 = 26.85",
                                     kind="hand")])
        for o in c.run_goldens(self.reg):
            self.assertTrue(o.passed, o.message)
        res = c.run({"t": "25 degC"}, registry=self.reg, output_units={"out": "degF"})
        self.assertAlmostEqual(res["outputs"]["out"]["value"], 77.0, places=10)
        with self.assertRaises(InputError):
            c.run({"t": "10 delta_degC"}, registry=self.reg)


def _solve_for(v, i, r):
    if v is None:
        v = i * r
    elif i is None:
        i = v / r
    else:
        r = v / i
    return {"v": v, "i": i, "r": r, "p": v * i}


def ohm_calc():
    return make_calc(
        id="ohm", fn=_solve_for,
        inputs=[Input("v", "V", "voltage across the resistor", optional=True),
                Input("i", "A", "current through the resistor", optional=True),
                Input("r", "ohm", "resistance", optional=True, gt=0)],
        outputs=[Output("v", "V", "voltage"), Output("i", "A", "current"), Output("r", "ohm", "resistance"),
                 Output("p", "W", "dissipated power")],
        constraints=[Constraint.exactly(2, ["v", "i", "r"])],
        golden=[Golden({"v": "12 V", "r": "4 ohm"}, {"i": 3.0, "p": 36.0}, source="hand: i = 12/4 = 3 A; p = 36 W",
                       kind="hand"),
                Golden({"i": "2 A", "r": "4.7 ohm"}, {"v": 9.4}, source="hand: v = 2*4.7 = 9.4 V", kind="hand"),
                Golden({"v": "12 V"}, raises="InputError", source="only one of three given", kind="hand")])


def series_calc():
    return make_calc(
        id="series", fn=lambda r: {"r_total": sum(r), "share": [x / sum(r) for x in r]},
        inputs=[Input("r", "ohm", "resistor values", gt=0, many=True, min_items=1, max_items=50)],
        outputs=[Output("r_total", "ohm", "series resistance"),
                 Output("share", "1", "fraction of the total across each resistor", many=True)],
        golden=[Golden({"r": ["100 ohm", "220 ohm", "1 kohm"]}, {"r_total": 1320.0,
                                                                 "share": [100 / 1320, 220 / 1320, 1000 / 1320]},
                       source="hand: 100 + 220 + 1000 = 1320 ohm", kind="hand"),
                Golden({"r": ["4.7 kohm"]}, {"r_total": "4.7 kohm", "share": [1.0]}, source="hand: one resistor = 4.7 k",
                       kind="hand")])


class ListsAndOptional(unittest.TestCase):
    def setUp(self):
        self.reg = Registry()

    def test_solve_for_the_missing_one(self):
        c = ohm_calc()
        self.assertTrue(all(o.passed for o in c.run_goldens(self.reg)))
        res = c.run({"v": "5 V", "i": "20 mA"}, registry=self.reg)
        self.assertAlmostEqual(res["outputs"]["r"]["value"], 250.0, places=9)
        self.assertTrue(res["inputs"]["r"]["omitted"])
        for bad in ({"v": "5 V"}, {"v": "5 V", "i": "1 A", "r": "5 ohm"}, {}):
            with self.subTest(bad), self.assertRaises(InputError) as cm:
                c.run(bad, registry=self.reg)
            self.assertIn("exactly 2 of v, i, r", cm.exception.message)
        self.assertEqual(c.json_schema()["parameters"]["required"], [])
        self.assertIn("optional", c.json_schema()["parameters"]["properties"]["v"]["description"])
        self.assertTrue(c.describe()["inputs"][0]["optional"])
        self.assertEqual(c.compute(v=12.0, r=4.0)["i"], 3.0)
        with self.assertRaises(RegistrationError):
            make_calc(inputs=[Input("length", "mm", "a", optional=True, default=1, default_note="x"),
                              Input("factor", "1", "f", default=0.5, default_note="x")])

    def test_list_inputs_and_outputs(self):
        c = series_calc()
        outs = c.run_goldens(self.reg)
        self.assertTrue(all(o.passed for o in outs), [o.message for o in outs])
        res = c.run({"r": '["1 kohm", "1 kohm"]'}, registry=self.reg, output_units={"r_total": "kohm"})
        self.assertAlmostEqual(res["outputs"]["r_total"]["value"], 2.0, places=12)
        self.assertEqual(res["outputs"]["share"]["value"], [0.5, 0.5])
        self.assertEqual(res["outputs"]["share"]["text"], "[0.5, 0.5]")
        with self.assertRaises(InputError) as cm:
            c.run({"r": "100 ohm"}, registry=self.reg)
        self.assertIn("list", cm.exception.message)
        with self.assertRaises(RangeError) as cm:
            c.run({"r": ["100 ohm", "0 ohm"]}, registry=self.reg)
        self.assertIn("r[1]", cm.exception.message)
        with self.assertRaises(InputError):
            c.run({"r": []}, registry=self.reg)
        with self.assertRaises(InputError):
            c.run({"r": ["100"]}, registry=self.reg)             # every item needs its unit
        self.assertEqual(c.compute(r=[1.0, 3.0])["r_total"], 4.0)
        s = c.json_schema()["parameters"]["properties"]["r"]
        self.assertEqual(s["type"], "array")
        self.assertEqual(s["items"]["type"], "string")
        self.assertEqual(s["maxItems"], 50)
        self.assertIn("(list)", c.summary()["inputs"])

    def test_list_output_must_be_list(self):
        c = make_calc(id="bad_list", fn=lambda r: {"share": 1.0},
                      inputs=[Input("r", "ohm", "resistors", many=True, gt=0)],
                      outputs=[Output("share", "1", "x", many=True)],
                      golden=[Golden({"r": ["1 ohm"]}, {"share": [1.0]}, source="a = 1", kind="hand"),
                              Golden({"r": ["2 ohm"]}, {"share": [1.0]}, source="a = 1", kind="hand")])
        with self.assertRaises(CalculationError):
            c.run({"r": ["1 ohm"]}, registry=self.reg)


class GoldenRunner(unittest.TestCase):
    def test_passing_and_failing_goldens(self):
        reg = Registry()
        good = make_calc()
        self.assertTrue(all(o.passed for o in good.run_goldens(reg)))
        wrong = make_calc(golden=[Golden({"length": "10 mm"}, {"double": 11.0}, source="hand: wrong = 11",
                                         kind="hand"), G2[1],
                                  Golden({"length": "10 mm"}, raises="RangeError", source="should not raise",
                                         kind="hand")])
        outs = wrong.run_goldens(reg)
        self.assertFalse(outs[0].passed)
        self.assertIn("rel err", outs[0].message)
        self.assertTrue(outs[1].passed)
        self.assertFalse(outs[2].passed)
        self.assertIn("expected RangeError", outs[2].message)

    def test_tolerance_per_output(self):
        c = make_calc(golden=[Golden({"length": "10 mm"}, {"double": 10.04}, source="published: 10.04",
                                     tol={"double": 0.01}), G2[1]])
        self.assertTrue(c.run_goldens(Registry())[0].passed)


class SchemaAndDescribe(unittest.TestCase):
    def test_json_schema(self):
        c = make_calc(inputs=[Input("length", "mm", "a length", gt=0, max=1000),
                              Input("factor", "1", "a fraction", min=0, max=1, default=0.5, default_note="x"),
                              Input("mode", choices=["a", "b"], default="a", description="mode", default_note="x")],
                      fn=lambda length, factor, mode: {"double": 2 * length * factor})
        s = c.json_schema()
        self.assertEqual(s["name"], "testdom.widget")
        props = s["parameters"]["properties"]
        self.assertEqual(props["length"]["type"], "string")
        self.assertIn("WITH a unit", props["length"]["description"])
        self.assertEqual(props["length"]["examples"], ["10 mm"])
        self.assertEqual(props["factor"]["type"], ["number", "string"])
        self.assertEqual(props["mode"]["enum"], ["a", "b"])
        self.assertEqual(s["parameters"]["required"], ["length"])
        self.assertFalse(s["parameters"]["additionalProperties"])

    def test_describe(self):
        d = make_calc().describe()
        self.assertEqual(d["inputs"][0]["unit"], "mm")
        self.assertEqual(d["inputs"][0]["quantity"], "length")
        self.assertEqual(d["inputs"][0]["gt"], 0.0)
        self.assertEqual(d["inputs"][1]["default"], 0.5)
        self.assertIn("example", d)
        self.assertEqual(d["citations"], [CIT.text()])


if __name__ == "__main__":
    unittest.main()
