"""The general design path: request reading, the breakdown rules, the learned formula table, and whole offline runs."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from benchwright.design.general import blocks as BK
from benchwright.design.general import learned as LR
from benchwright.design.general.breakdown import rule_breakdown
from benchwright.design.general.spec import build_spec, parse_rules, title_of

HAVE_CAD = all(importlib.util.find_spec(m) for m in ("cadquery", "matplotlib", "trimesh"))


class SpecTest(unittest.TestCase):
    def kinds(self, text):
        return {n.kind: n.value for n in parse_rules(text)[0]}

    def test_numbers_land_on_the_right_requirement(self):
        self.assertEqual(self.kinds("a slingshot that shoots 10 mm steel balls 50 m, under $30"),
                         {"budget_usd": 30.0, "ammo_mm": 10.0, "range_m": 50.0})
        self.assertEqual(self.kinds("a motorized camera slider with 60 cm travel for a 1.5 kg camera"),
                         {"travel_mm": 600.0, "load_kg": 1.5})
        self.assertEqual(self.kinds("a kitchen scale that weighs up to 5 kg with 1 g resolution"),
                         {"capacity_kg": 5.0, "resolution_g": 1.0})
        k = self.kinds("a WiFi weather station that logs temperature every 5 minutes and runs on battery for a week")
        self.assertEqual((k["interval_s"], k["runtime_h"]), (300.0, 168.0))

    def test_titles_and_flags(self):
        self.assertEqual(title_of("a 3D scanner for small objects"), "3D scanner")
        self.assertEqual(title_of("I want a wall-mounted bike hook that holds 15 kg"), "wall-mounted bike hook")
        _, flags, _ = parse_rules("a phone stand")
        self.assertNotIn("alert", flags)                     # "phone" alone is not a request for alerts

    def test_model_numbers_need_request_words(self):
        class M:
            def ask_json(self, *a, **k):
                return {"title": "slingshot", "requirements": [{"kind": "range_m", "value": 80, "words": "shoots far"}],
                        "features": ["wifi"]}
        s, notes = build_spec("a slingshot", M())
        self.assertIsNone(s.need("range_m"))

        class M2:                                            # a real 2B answer: words in the request, wrong number
            def ask_json(self, *a, **k):
                return {"title": "3D scanner", "features": [],
                        "requirements": [{"kind": "resolution_g", "value": 10000000, "words": "3D scanner"}]}
        s2, _ = build_spec("a 3D scanner for small objects", M2())
        self.assertIsNone(s2.need("resolution_g"))
        self.assertNotIn("wifi", s.flags)
        self.assertTrue(any("not in the request" in n for n in notes))


class BreakdownTest(unittest.TestCase):
    def blocks(self, text):
        s, _ = build_spec(text)
        return [i["block"] for i in rule_breakdown(s)]

    def test_function_rules_and_word_triggers(self):
        self.assertEqual(sorted(self.blocks("a slingshot")), ["ammo", "elastic_launcher", "structure"])
        self.assertIn("rotary_axis", self.blocks("a 3D scanner for small objects"))
        b = self.blocks("a door alarm that beeps when someone walks in")       # from the words
        self.assertTrue({"sensing", "alert", "controller", "power", "enclosure"} <= set(b))
        self.assertEqual(self.blocks("a phone stand"), ["structure"])        # mechanical only: no electronics
        self.assertIn("structure", self.blocks("a desk lamp with a dimmer"))  # a lamp keeps its stand


def _subs(d):
    """Sub-assemblies of a finished design with their block type (design.json keeps them by name)."""
    return [{"block": b["block"], "numbers": d.numbers["subassemblies"].get(b["name"], {})}
            for b in d.numbers.get("breakdown_items", [])] or         [{"block": k, "numbers": v} for k, v in d.numbers["subassemblies"].items()]


class LearnedTableTest(unittest.TestCase):
    def test_every_entry_passes_its_checks(self):
        entries = json.loads(LR.TABLE.read_text(encoding="utf-8"))["formulas"]
        self.assertGreaterEqual(len(entries), 5)
        for e in entries:
            c = LR.check(e)
            self.assertTrue(c["ok"], (e["id"], c))
            self.assertTrue(e["sources"] and all(s["url"].startswith("http") for s in e["sources"]))
            self.assertNotIn("page_text", e)                 # formula and citation only

    def test_nds_table_value(self):
        e = LR.get("learned.wood_screw_withdrawal_nds")
        self.assertAlmostEqual(LR.evaluate(e, {"Gs": 0.42, "D": 0.164}), 82.0, delta=0.6)   # NDS Table 12.2B

    def test_a_wrong_formula_fails(self):
        e = dict(LR.get("learned.neo_hookean_uniaxial_force"))
        e["second_source"] = dict(e["second_source"], expression="G * A0 * (lam - 1)")      # a linear spring: disagrees
        self.assertFalse(LR.check(e)["ok"])
        e2 = dict(e, expression="G * lam")                                              # Pa, not N: units fail
        self.assertTrue(LR.check(e2)["units"].startswith("fail"))

    def test_range_is_enforced(self):
        from benchwright.design.ledger import Ledger
        with self.assertRaises(LR.NotGrounded):
            LR.use(Ledger(), "learned.neo_hookean_uniaxial_force", {"G": 4e5, "A0": 1e-5, "lam": 8.0})
        with self.assertRaises(LR.NotGrounded):
            LR.use(Ledger(), "learned.no_such_formula", {})


@unittest.skipUnless(HAVE_CAD, "needs CadQuery, matplotlib and trimesh (pip install -e .[cad])")
class GeneralRunTest(unittest.TestCase):
    def run_one(self, text, tmp):
        from benchwright.design import pipeline
        return pipeline.run(text, Path(tmp))

    def test_slingshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, ledger, _ = self.run_one("a slingshot", tmp)
            self.assertEqual(d.variant, "general")
            self.assertFalse(d.failed, [c.message for c in d.failed])
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "elastic_launcher")
            self.assertGreater(n["speed_mps"], 20)
            self.assertTrue({"learned.neo_hookean_uniaxial_force", "learned.neo_hookean_uniaxial_energy"}
                            <= set(d.numbers["learned_used"]))
            root = Path(d.files["package_dir"])
            for f in ("00_README.md", "01_writeup/project_report.pdf", "02_bom/bom.csv", "03_assembly/build_book.pdf",
                      "04_3d/step/frame.step", "04_3d/stl/frame.stl", "07_calculations/calculations.md"):
                self.assertTrue((root / f).exists(), f)
            self.assertTrue(all(r["ok"] for r in d.numbers["requirements"]))

    def test_a_missing_part_becomes_a_spec_line(self):
        from unittest import mock
        from benchwright.design.general import catalog as K
        parts = tuple(p for p in K._parts() if "pouch" not in p["id"])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(K, "_parts", lambda: parts):
            d, _, _ = self.run_one("a slingshot", tmp)
            line = next(b for b in d.bom if b.ref == "pouch")
            self.assertTrue(line.name.startswith("any slingshot pouch"))
            self.assertIn("price not found", line.note)
            self.assertFalse(d.failed)
            self.assertIn(line.name, d.numbers["unpriced"])

    def test_weather_station_meets_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a WiFi weather station that logs temperature, humidity and pressure every 5 minutes "
                                   "and runs on battery for a week", tmp)
            reqs = {r["id"]: r for r in d.numbers["requirements"]}
            self.assertTrue(reqs["REQ-RUNTIME"]["ok"])
            self.assertGreaterEqual(reqs["REQ-RUNTIME"]["measured"], 168)
            self.assertTrue((Path(d.files["package_dir"]) / "06_firmware" / "firmware.ino").exists())


class ShopMatchTest(unittest.TestCase):
    """The one-time lookup's matcher, on fixed offers (no network): deterministic, name first, never guessed."""

    def test_name_states_the_quantity(self):
        from benchwright.design.general.shop import check, merged_specs
        need = {"require": [["name", "has", ["battery"]], ["volts", "~", 3.7, 0.1], ["mah", ">=", 2000]]}
        small = merged_specs("Lithium Ion Polymer Battery - 3.7v 1200mAh", "see also our 2500mAh pack")
        big = merged_specs("Lithium Ion Battery - 3.7V 2000mAh", "")
        self.assertFalse(check(need, small)[0])          # the page's other product does not count
        self.assertTrue(check(need, big)[0])

    def test_not_shown_fails(self):
        from benchwright.design.general.shop import check, merged_specs
        need = {"require": [["volts", "~", 5, 0.3], ["amps", ">=", 2.2]]}
        ok, why = check(need, merged_specs("5V switching power supply", "UL listed"))
        self.assertFalse(ok)
        self.assertIn("amps: not shown", why)

    def test_cheapest_passing_in_stock_wins(self):
        from unittest import mock
        from benchwright.design.general import shop
        offers = [{"shop": "A", "name": "5V 4A power supply", "url": "a", "price": 14.95, "currency": "USD",
                   "in_stock": True}, {"shop": "B", "name": "5V 3A power supply", "url": "b", "price": 9.0,
                                       "currency": "USD", "in_stock": False},
                  {"shop": "C", "name": "5V 3A power supply", "url": "c", "price": 11.0, "currency": "USD",
                   "in_stock": True}]
        for o in offers:
            o["specs"] = shop.merged_specs(o["name"], "")
        need = {"role": "supply", "query": "5V power supply",
                "require": [["name", "has", ["power supply"]], ["volts", "~", 5, 0.3], ["amps", ">=", 2.2]]}
        with mock.patch.object(shop, "search", lambda q, online=True: (offers, "test")),                 mock.patch.object(shop, "_remember", lambda rec: None):
            rec = shop.lookup(need, "test project")
        self.assertEqual(rec["price_source"], "c")       # B is cheaper but out of stock


class PlannerToolCallTest(unittest.TestCase):
    """The model maps the request to tool arguments; a number reaches a tool only when the request states it."""

    def test_gate(self):
        from benchwright.design.general.params import gate
        r = "a motorized camera slider with 60 cm travel for a 1.5 kg camera"
        args, notes = gate("linear_axis", [
            {"name": "travel_mm", "value": 600, "source": "request", "words": "60 cm travel"},
            {"name": "speed_mps", "value": 0.02, "source": "request", "words": "60 cm travel"},   # wrong unit
            {"name": "load_kg", "value": 99, "source": "estimate", "words": ""}], r)                # out of bounds
        self.assertEqual(args["travel_mm"]["source"], "request")
        self.assertNotIn("speed_mps", args)                  # not in the request with that unit: not used
        self.assertNotIn("load_kg", args)
        self.assertEqual(len(notes), 2)

    @unittest.skipUnless(HAVE_CAD, "needs CadQuery")
    def test_planner_estimates_never_reach_the_design(self):
        class Planner:
            mode = "fake"

            def ask_json(self, role, system, user, schema, *, name, images=None):
                if name == "args_heater":
                    return {"args": [{"name": "hold_temp_c", "value": 70, "source": "estimate",
                                      "words": "hot drinks"}]}
                return None

            def say(self, *a, **k):
                return None
        from benchwright.design import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            d, ledger, _ = pipeline.run("a coffee mug warmer", Path(tmp), llm=Planner())
            n = d.numbers["subassemblies"]["heater"]
            self.assertNotEqual(n["hold_temp_c"], 70)        # the model's 70 is dropped; the listed default stands
            a = next(x for x in d.numbers["assumptions"] if x["key"] == "hold_temp_c")
            self.assertNotIn("planner", a.get("source", ""))
            self.assertTrue(any("not used" in e.get("msg", "") for e in ledger.events if e.get("kind") == "note"))


class PartIOTest(unittest.TestCase):
    def test_io_from_part_data(self):
        from benchwright.design.general import catalog as K
        from benchwright.design.general.io import io_of
        bme = io_of(K.get("adafruit-bme280-2652"))
        self.assertEqual(bme["bus"], "i2c")
        self.assertEqual(bme["source"]["interface"], "part")
        sr = io_of(K.get("adafruit-hc-sr04-3942"))
        self.assertEqual(sr["signals"], ["TRIG", "ECHO"])
        self.assertTrue(sr["drives5"])                      # 5 V only, and its echo comes back to the controller
        self.assertFalse(io_of(K.get("adafruit-sht40-4885"))["drives5"])

    def test_notes_never_decide_a_bus(self):
        """The HX711 speaks its own 2-wire protocol: a passing mention of I2C in its notes must not make it I2C."""
        from benchwright.design.general.io import io_of
        hx = {"name": "Load Cell Amplifier - HX711", "family": "adc_amp", "specs": {"supply_v": "2.7-5 V"},
              "notes": "unlike the I2C amplifiers, this one ..."}
        io = io_of(hx)
        self.assertEqual((io["bus"], io["signals"]), ("gpio", ["DOUT", "SCK"]))
        self.assertTrue(io["runs_at_3v3"])
        self.assertEqual(io_of({"name": "16x2 LCD", "family": "display",
                                "specs": {"interface": "i2c", "supply_v": 5}})["drives5"], True)


class SensingMethod(unittest.TestCase):
    def test_methods_read_from_words(self):
        from benchwright.design.general.select import methods_in, part_methods
        self.assertEqual(methods_in("laser sensor"), {"laser"})
        self.assertEqual(methods_in("Adafruit VL53L0X Time of Flight Distance Sensor"), {"laser"})
        self.assertEqual(methods_in("HC-SR04 Ultrasonic Sonar Distance Sensor"), {"ultrasonic"})
        self.assertEqual(methods_in("PIR (motion) Sensor"), {"pir"})
        self.assertNotIn("infrared", methods_in("passive infrared motion sensor"))
        self.assertEqual(part_methods({"name": "HC-SR04 Ultrasonic Sonar Distance Sensor", "specs": {}}),
                         {"ultrasonic"})

    @unittest.skipUnless(HAVE_CAD, "needs CadQuery, matplotlib and trimesh (pip install -e .[cad])")
    def test_named_method_picks_matching_part(self):
        import tempfile
        from pathlib import Path
        from benchwright.design.general import pipeline as GP
        with tempfile.TemporaryDirectory() as tmp:
            for req, want, not_want in (("a robot that stops at walls with an ultrasonic distance sensor",
                                         "ultrasonic", "Time of Flight"),
                                        ("a robot that stops at walls with a laser distance sensor",
                                         "Time of Flight", "Ultrasonic")):
                d, _, res = GP.run(req, Path(tmp) / want.split()[0].lower(), llm=None, online=False)
                names = " ".join(b.name for b in d.bom)
                self.assertIn(want.lower(), names.lower(), req)
                self.assertNotIn(not_want.lower(), names.lower(), req)
                meth = [c for c in d.checks if c.id.endswith("-METHOD")]
                self.assertTrue(meth and all(c.ok for c in meth), req)


if __name__ == "__main__":
    unittest.main()
