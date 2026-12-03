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
        # an arm's reach is a reach, not a throw; a slingshot's still is
        self.assertEqual(self.kinds("a robot arm that can lift a 200 g object at 30 cm reach"),
                         {"load_kg": 0.2, "reach_mm": 300.0})
        self.assertEqual(self.kinds("a slingshot that can reach 30 m"), {"range_m": 30.0})

    def test_titles_and_flags(self):
        self.assertEqual(title_of("a 3D scanner for small objects"), "3D scanner")
        self.assertEqual(title_of("I want a wall-mounted bike hook that holds 15 kg"), "wall-mounted bike hook")
        _, flags, _ = parse_rules("a phone stand")
        self.assertNotIn("alert", flags)                     # "phone" alone is not a request for alerts
        self.assertNotIn("app", flags)
        self.assertIn("app", parse_rules("a robot arm controlled from my phone")[1])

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

    def test_a_block_that_does_the_job_replaces_another(self):
        from benchwright.design.general.select import arm_joints
        b = self.blocks("a desktop robot arm with 4 joints and a gripper that can lift a 200 g object")
        self.assertTrue({"arm", "grip", "controller", "power"} <= set(b), b)
        self.assertNotIn("linear_actuator", b)               # "lift a" is the arm's own work
        self.assertIn("linear_actuator", self.blocks("a box that lifts the lid with a linear actuator"))
        self.assertEqual(arm_joints("a 6-DOF robotic arm"), 6)
        self.assertEqual(arm_joints("an arm with four joints"), 4)
        self.assertIsNone(arm_joints("a robot arm"))


class WallWordsTest(unittest.TestCase):
    def test_wall_means_mounted_on_one(self):
        import re
        from benchwright.design.general.spec import FLAGS
        on = lambda t: bool(re.search(FLAGS["wall"], t))
        self.assertTrue(on("a wall-mounted bike hook") and on("a clock on the wall") and on("a wall hook"))
        self.assertFalse(on("a parking sensor that beeps when the car gets close to the wall"))
        self.assertFalse(on("a robot that turns when it hits a wall"))


class MeasureWordsTest(unittest.TestCase):
    def test_co2_and_speed(self):
        import re
        from benchwright.design.general.select import MEASURES
        hit = lambda t: {k for k, rx in MEASURES.items() if re.search(rx, t)}
        self.assertIn("co2", hit("a co2 monitor for my office"))
        self.assertIn("speed", hit("a bicycle speedometer"))
        self.assertIn("contact", hit("an alarm when the fridge door is left open"))
        self.assertIn("alcohol", hit("a breathalyzer with a display"))
        self.assertIn("heart_rate", hit("a heart rate monitor"))
        self.assertNotIn("contact", hit("a chicken coop door that opens at sunrise"))   # that door is moved
        from benchwright.picker import extract as X
        from benchwright.picker.model import Listing
        sp = X.read(Listing(shop="", url="", title="SCD40 CO2 Sensor Module NDIR I2C"))
        self.assertIn("co2", sp["measures"].v)


class TempWordsTest(unittest.TestCase):
    def test_a_stated_temperature(self):
        from benchwright.design.general.select import request_temp_c
        self.assertEqual(request_temp_c("an aquarium heater that holds 25 C"), 25.0)
        self.assertEqual(request_temp_c("heat it to 140 F"), 60.0)
        self.assertIsNone(request_temp_c("a 6S 25C lipo"))               # a battery's C rating


class RailTest(unittest.TestCase):
    def test_a_part_runs_on_a_rail_its_range_takes(self):
        from benchwright.design.general.select import logic_rail
        rail = lambda lo, hi: logic_rail({"name": "board", "family": "misc",
                                          "specs": {"supply_v_min": lo, "supply_v_max": hi}})
        self.assertEqual(rail(3.0, 5.5), 3.3)
        self.assertEqual(rail(4.5, 5.5), 5.0)
        self.assertEqual(rail(1.71, 3.6), 3.3)
        self.assertEqual(logic_rail({"name": "board", "specs": {}}), 3.3)
        # "3.3V/5V": a list of voltages it works at takes the 3.3 V rail
        self.assertEqual(logic_rail({"name": "buzzer", "specs": {"voltage_v": [3.3, 5.0], "logic_v": 5.0}}), 3.3)


class ScopeTest(unittest.TestCase):
    def test_functions_no_block_designs(self):
        from benchwright.design.general.requirements import beyond_scope
        ids = lambda t: [r["id"] for r in beyond_scope(t)]
        self.assertEqual(ids("a four-legged walking robot that can climb stairs"), ["LEGS"])
        self.assertEqual(ids("a remote-controlled boat for my pond"), ["WATER"])
        self.assertEqual(ids("a 1500 W mains-powered space heater with a thermostat"), ["MAINS-APPLIANCE"])
        self.assertEqual(ids("a desk lamp with an adjustable arm"), ["ADJUSTABLE"])
        self.assertEqual(ids("a sous vide cooker"), ["MAINS-APPLIANCE"])
        for t in ("a relay that switches my 1500 W space heater from my phone", "a pond pump fountain",
                  "a robot car that follows a line", "a wall-mounted bike hook that holds a 15 kg bike"):
            self.assertEqual(ids(t), [], t)


class PiFirmwareTest(unittest.TestCase):
    def test_a_pi_gets_a_script_for_its_own_parts(self):
        from types import SimpleNamespace
        from benchwright.design.general import electrical as EL
        spec = SimpleNamespace(request="a pan-tilt mount", title="pan-tilt mount", value=lambda k: None,
                               has=lambda f: False)
        rows = [{"block": "positioner", "device": "MG996R servo", "signal": "signal", "pin": "17", "bus": "PWM"},
                {"block": "positioner", "device": "MG996R servo", "signal": "signal", "pin": "27", "bus": "PWM"},
                {"block": "user_input", "device": "button", "signal": "button 1", "pin": "22", "bus": "GPIO"}]
        subs = [{"block": "positioner", "parts": [], "numbers": {}},
                {"block": "user_input", "parts": [], "numbers": {}}]
        name, text, use = EL.firmware_plan(None, subs, {"board_id": "raspberry-pi", "pins": rows}, spec)
        self.assertEqual(name, "control.py")
        self.assertNotIn("picamera2", text)
        self.assertIn("AngularServo(17", text)
        self.assertEqual(use["unused"], [])


class BlockWordsTest(unittest.TestCase):
    """Each popular project's words call for the blocks that build it, and only those."""
    def blocks(self, text):
        s, _ = build_spec(text)
        return {i["block"] for i in rule_breakdown(s)}

    def test_switching_and_water(self):
        self.assertIn("relay", self.blocks("a relay box that turns my desk lamp on and off over wifi"))
        self.assertNotIn("rotary_axis", self.blocks("a relay box that turns my desk lamp on and off over wifi"))
        b = self.blocks("a thermostat that turns my space heater on when the room is cold")
        self.assertTrue({"relay", "sensing"} <= b and "heater" not in b, b)     # the heater is the user's own
        self.assertIn("relay", self.blocks("a garage door opener I can trigger from my phone"))
        b = self.blocks("a smart sprinkler that opens a water valve on a schedule")
        self.assertIn("valve", b)
        self.assertNotIn("fluid_pump", b)                    # the line is under pressure already
        self.assertIn("fan", self.blocks("a fan that turns on when the room gets hot"))

    def test_sound_touch_and_sensing(self):
        self.assertIn("audio", self.blocks("a music player with a speaker and buttons"))
        b = self.blocks("a vibrating wristband that buzzes when my phone rings")
        self.assertIn("haptic", b)
        self.assertNotIn("alert", b)
        self.assertIn("sensing", self.blocks("an RGB LED strip that changes color with music"))
        self.assertIn("sensing", self.blocks("a conveyor belt that sorts candies by color"))
        b = self.blocks("a pan tilt camera mount I can aim from my phone")
        self.assertIn("positioner", b)
        self.assertFalse({"sensing", "imaging"} & b, b)      # "tilt" is an axis; the camera is the user's

    def test_machines(self):
        b = self.blocks("a pen plotter that draws on A4 paper")
        self.assertTrue({"linear_axis", "positioner"} <= b, b)          # two belt axes and a pen lift
        b = self.blocks("a conveyor belt that sorts candies by color")
        self.assertTrue({"conveyor", "sensing", "positioner"} <= b, b)  # belt, color sensor, a flap that sorts
        b = self.blocks("an electromagnet that picks up steel screws")
        self.assertIn("electromagnet", b)
        self.assertNotIn("grip", b)
        b = self.blocks("motorized blinds that open at sunrise")
        self.assertTrue({"blinds", "sensing"} <= b and "rotary_axis" not in b, b)
        self.assertIn("sensing", self.blocks("a self-balancing robot on two wheels"))

    def test_flags_are_whole_words(self):
        self.assertNotIn("bluetooth", parse_rules("a bubble machine")[1])
        self.assertNotIn("bluetooth", parse_rules("a rotating display turntable")[1])
        self.assertIn("app", parse_rules("a wristband that buzzes when my phone rings")[1])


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


class _ShelfCase(unittest.TestCase):
    """Whole runs of the one design path against the test shop (tests/shelf.py): every part bought from a listing,
    offline and the same every time."""
    def setUp(self):
        import os
        self._old = os.environ.get("BENCHWRIGHT_CACHE")
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()

    def tearDown(self):
        import os
        if self._old is None:
            os.environ.pop("BENCHWRIGHT_CACHE", None)
        else:
            os.environ["BENCHWRIGHT_CACHE"] = self._old

    def run_one(self, text, tmp, drop=(), llm=None):
        from benchwright.design import pipeline
        from tests.shelf import Shelf
        return pipeline.run(text, Path(tmp), llm=llm, shops=[Shelf(drop=drop)])


@unittest.skipUnless(HAVE_CAD, "needs CadQuery, matplotlib and trimesh (pip install -e .[cad])")
class GeneralRunTest(_ShelfCase):
    def test_slingshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, ledger, _ = self.run_one("a slingshot", tmp)
            self.assertEqual(d.variant, "general")
            self.assertFalse(d.failed, [c.message for c in d.failed])
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "elastic_launcher")
            self.assertGreater(n["speed_mps"], 20)
            self.assertTrue({"learned.neo_hookean_uniaxial_force", "learned.neo_hookean_uniaxial_energy"}
                            <= set(d.numbers["learned_used"]))
            names = " ".join(b.name for b in d.bom)
            self.assertIn("Steel Balls", names)                 # every bought part is a listing
            self.assertIn("(Shelf", names)
            root = Path(d.files["package_dir"])
            for f in ("00_README.md", "01_writeup/project_report.pdf", "01_writeup/design_review.md",
                      "01_writeup/verification.md", "02_bom/bom.csv", "03_assembly/build_book.pdf",
                      "04_3d/step/frame.step", "04_3d/stl/frame.stl", "07_calculations/calculations.md"):
                self.assertTrue((root / f).exists(), f)
            self.assertTrue(all(r["ok"] for r in d.numbers["requirements"]))
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_a_part_no_listing_proves_is_named_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a slingshot", tmp, drop=("pouch",))
            line = next(b for b in d.bom if b.ref == "pouch")
            self.assertTrue(line.name.startswith("generic, unverified"))
            self.assertIn("price not found", line.note)
            self.assertIn(line.name, d.numbers["unpriced"])
            v = json.loads((Path(tmp) / "verification.json").read_text(encoding="utf-8"))
            self.assertFalse(v["verified"])                     # the parts stage fails for that sub-assembly
            self.assertTrue(any(row["parts"] == "fail" for row in v["table"].values()))

    def test_robot_arm_sizes_each_joint_from_the_tip_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a robot arm with 4 joints and a gripper that can lift a 200 g object at 30 cm "
                                   "reach, controlled from my phone", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "arm")
            self.assertEqual((n["joints"], n["lifting_joints"], n["reach_mm"]), (4, 3, 300))
            # each lifting joint carries everything beyond it: the need grows from the wrist to the shoulder
            self.assertLess(n["wrist_torque_need_ncm"], n["elbow_torque_need_ncm"])
            self.assertLess(n["elbow_torque_need_ncm"], n["shoulder_torque_need_ncm"])
            # 200 g + a 55 g gripper servo at 300 mm, the other servos and the links, x 2: about 22 kg*cm
            self.assertGreater(n["shoulder_torque_need_ncm"], 180)
            parts = {b.ref: b.name for b in d.bom}
            # 216 N*cm at 5 V is 260 N*cm as a 6 V listing states it: past a 25 kg (245 N*cm) servo
            self.assertIn("35kg", parts["shoulder servo"])
            self.assertIn("ESP32", parts["controller board"])   # the phone needs a radio
            self.assertIn("10A", parts["wall supply"])          # five servos: past what a board's USB passes
            self.assertIn("power terminal", parts)               # past a barrel jack's 2.5 A
            reqs = {r["id"]: r for r in d.numbers["requirements"]}
            self.assertTrue(reqs["REQ-LOAD"]["ok"] and reqs["REQ-REACH"]["ok"], reqs)
            self.assertNotIn("REQ-RANGE", reqs)

    def test_popular_actuator_blocks(self):
        cases = {
            "a thermostat that turns my space heater on when the room is cold": ("relay module", "30A"),
            "a garage door opener I can trigger from my phone": ("relay module", "Relay"),
            "a smart sprinkler that opens a water valve on a schedule": ("solenoid valve", "Normally Closed"),
            "a music player with a speaker and buttons": ("MP3 player", "DFPlayer"),
            "a vibrating wristband that buzzes when my phone rings": ("vibration motor", "Coin"),
            "a cocktail machine with 4 pumps": ("pump", "Pump"),
            "a pan tilt camera mount I can aim from my phone": ("servo", "Servo"),
            "a pen plotter that draws on A4 paper": ("pulley", "GT2 Pulley"),
            "a conveyor belt that sorts candies by color": ("gear motor", "Gear Motor"),
            "an electromagnet that picks up steel screws": ("electromagnet", "Electromagnet"),
            "a robotic hand with 5 fingers": ("servo", "Servo"),
            "motorized blinds that open at sunrise": ("gear motor", "60RPM"),
            "a self-balancing robot on two wheels": ("charger", "TP4056"),
        }
        for text, (ref, word) in cases.items():
            with self.subTest(text), tempfile.TemporaryDirectory() as tmp:
                d, _, _ = self.run_one(text, tmp)
                parts = {b.ref: b for b in d.bom}
                self.assertIn(word, parts[ref].name)
                self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
                if "heater" in text:                         # 1500 W at 120 V, x 1.25 continuous
                    n = next(x["numbers"] for x in _subs(d) if x["block"] == "relay")
                    self.assertAlmostEqual(n["relay_need_a"], 15.62, places=1)
                if "4 pumps" in text:
                    self.assertEqual(parts["MOSFET switch"].qty, 4)     # one switch per pump
                    self.assertIn("5.5x2.1", parts["wall supply"].name)  # four pumps: past a board's USB
                if "plotter" in text:                        # X and Y: a motor, a driver and a belt each
                    self.assertEqual((parts["motor"].qty, parts["motor driver"].qty, parts["belt"].qty), (2, 2, 2))
                    self.assertNotIn("Idler", parts["pulley"].name)          # the drive pulley grips the shaft
                if "fingers" in text:
                    n = next(x["numbers"] for x in _subs(d) if x["block"] == "positioner")
                    self.assertEqual(n["servos"], 5)
                if "pan tilt" in text:
                    self.assertNotIn("camera module", parts)
                    n = next(x["numbers"] for x in _subs(d) if x["block"] == "positioner")
                    self.assertEqual(n["servos"], 2)

    def test_weather_station_meets_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a WiFi weather station that logs temperature, humidity and pressure every 5 minutes "
                                   "and runs on battery for a week", tmp)
            reqs = {r["id"]: r for r in d.numbers["requirements"]}
            self.assertTrue(reqs["REQ-RUNTIME"]["ok"])
            self.assertGreaterEqual(reqs["REQ-RUNTIME"]["measured"], 168)
            self.assertTrue((Path(d.files["package_dir"]) / "06_firmware" / "firmware.ino").exists())
            erc = {r["id"] for r in d.numbers["erc"] if r["ok"]}
            self.assertTrue({"ERC-LITHIUM-PROTECTION", "ERC-RAIL-CURRENT", "ERC-SUPPLY-RANGE"} <= erc, erc)

    def test_a_request_beyond_the_blocks_fails_that_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a four-legged walking robot that can climb stairs", tmp)
            reqs = {r["id"]: r for r in d.numbers["requirements"]}
            self.assertFalse(reqs["REQ-SCOPE-LEGS"]["ok"])
            self.assertFalse(d.numbers["verification"]["verified"])

    def test_firmware_drives_every_pump_and_reads_every_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("an automatic plant waterer for 4 pots that waters when the soil is dry", tmp)
            use = d.numbers["firmware_pins"]
            self.assertEqual((use["unused"], use["missing"]), ([], []))
            fw = Path(d.files["firmware"]).read_text(encoding="utf-8")
            self.assertIn("const int NPUMP = 4;", fw)
            self.assertIn("const int NSOIL = 4;", fw)               # one probe in each pot
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_scale_firmware_drives_its_display_and_both_hx711_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a "
                                   "display", tmp)
            fw = Path(d.files["firmware"]).read_text(encoding="utf-8")
            self.assertNotIn("/* set */", fw)
            self.assertIn("oled.display();", fw)
            self.assertEqual(d.numbers["firmware_pins"]["unused"], [])

    def test_pan_tilt_servos_carry_the_stated_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a pan-tilt mount for a 600 g mirrorless camera", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "positioner")
            self.assertEqual((n["load_kg"], n["servos"]), (0.6, 2))
            self.assertGreater(n["servo_torque_listed_ncm"], n["servo_torque_need_ncm"])   # stated at 6 V, run at 5
            self.assertFalse(any(b.ref == "camera module" for b in d.bom))    # the camera is the buyer's own
            reqs = {r["id"]: r for r in d.numbers["requirements"]}
            self.assertTrue(reqs["REQ-LOAD"]["ok"], reqs["REQ-LOAD"])

    def test_wall_screws_reach_the_stud(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a wall-mounted bike hook that holds a 15 kg bike", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "fixings")
            # a 1 in screw through the plate and the drywall leaves under 0.3 in in the stud: a longer one is bought
            self.assertGreater(n["screw_penetration_in"], 0.5)
            self.assertGreaterEqual(n["withdrawal_per_screw_n"], n["pullout_n"])
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_a_placeholder_part_does_not_pass_its_function(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a slingshot", tmp, drop=("pouch",))
            rows = {r["id"]: r for r in d.numbers["requirements"]}
            launcher = next(r for k, r in rows.items() if k.startswith("FUNC-ELASTIC"))
            self.assertFalse(launcher["ok"])                    # its pouch is "generic, unverified"

    def test_watering_pumps_get_tubing_and_a_dose(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("an automatic plant waterer for 4 pots that waters when the soil is dry", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "fluid_pump")
            self.assertLessEqual(n["pump_flow_l_min"], 20 * 0.1)   # near the drip flow, not a fountain pump
            self.assertGreater(n["run_ms"], 0)
            self.assertIn("tubing", {b.ref for b in d.bom})
            self.assertIn("Screws and small hardware", Path(d.files["parts"]).read_text(encoding="utf-8"))

    def test_a_desk_lamp_lights_the_desk(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a dimmable LED desk lamp", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "illumination")
            # 500 lx over a desk patch 80 cm across from 40 cm up: about 250 lm, some 36 pixels at 7 lm each
            self.assertGreaterEqual(n["led_count"], 30)
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_a_bare_plate_does_not_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a device for my mornings", tmp)
            rows = {r["id"]: r for r in d.numbers["requirements"]}
            self.assertFalse(rows["REQ-FUNCTION"]["ok"])           # nothing in it does what was asked
            self.assertFalse(d.numbers["verification"]["verified"])

    def test_an_indoor_robot_car_climbs_a_threshold_not_a_kerb(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a robot car that avoids obstacles", tmp)
            slope = next(a["value"] for a in d.numbers["assumptions"] if a["key"] == "drive_slope_deg")
            self.assertEqual(slope, 2.0)

    def test_a_grow_light_gives_the_plants_their_light(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a plant grow light on a timer", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "illumination")
            # 200 umol/m^2/s on a 30 x 30 cm tray, 70 % reaching it, at 1.5 umol/J: about 17 W
            self.assertAlmostEqual(n["grow_light_w_need"], 17.1, places=1)
            self.assertIn("grow light", {b.ref for b in d.bom})
            self.assertIn("timekeeping", {x["block"] for x in _subs(d)})
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_a_solar_build_gets_a_panel_for_a_days_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a solar powered WiFi weather station that logs temperature every 10 minutes", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "power")
            self.assertGreater(n["solar_w_need"], 0)
            self.assertIn("solar panel", {b.ref for b in d.bom})
            self.assertTrue({r["id"]: r for r in d.numbers["requirements"]}["REQ-SOLAR"]["ok"])

    def test_a_macro_pad_types_through_native_usb(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a macro pad with 6 buttons", tmp)
            parts = {b.ref: b.name for b in d.bom}
            self.assertIn("Pro Micro", parts["controller board"])       # an ATmega328 Nano cannot be a keyboard
            self.assertNotIn("USB supply", parts)                        # the computer powers it
            buttons = [r for r in d.numbers["pins"]["pins"] if r["block"] == "user_input"]
            self.assertEqual(len(buttons), 6)                            # "6 buttons": one pin each

    def test_an_aquarium_is_held_at_the_temperature_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("an aquarium heater controller that holds 25 C", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "heater")
            self.assertEqual(n["hold_temp_c"], 25.0)                    # the request's, not a mug's 60 degC
            self.assertIn("water heater", {b.ref for b in d.bom})       # submersible, not a pad
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_a_ground_gps_is_a_serial_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a GPS tracker for my bike", tmp)
            rows = [r for r in d.numbers["pins"]["pins"] if r["block"] == "navigation"]
            self.assertEqual(sorted(r["signal"] for r in rows), ["RX", "TX"])   # no flight controller to plug into
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_an_led_strip_past_usb_gets_its_own_supply(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a smart lamp I can control from my phone", tmp)
            refs = {b.ref for b in d.bom}
            self.assertIn("wall supply", refs)                 # 36 pixels draw past a board's 500 mA USB input
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_wind_speed_buys_the_magnet_and_the_rotor_bearing(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a weather station that measures wind speed", tmp)
            refs = {b.ref for b in d.bom}
            self.assertTrue({"magnet", "bearing"} <= refs, refs)   # the hall sensor counts the magnet each turn
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_a_doorbell_camera_is_one_to_look_through(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("a smart doorbell with a camera", tmp)
            n = next(x["numbers"] for x in _subs(d) if x["block"] == "imaging")
            self.assertTrue(n.get("viewing"))                       # no millimetre detail asked of it
            self.assertTrue(d.numbers["verification"]["verified"])

    def test_hours_a_day_is_a_schedule_not_a_runtime(self):
        from benchwright.design.general.spec import parse_rules
        needs, flags, _ = parse_rules("an automatic plant grow light that turns on for 12 hours a day")
        self.assertEqual([n.kind for n in needs], [])
        self.assertNotIn("battery", flags)

    def test_keeping_a_pet_away_sounds_when_it_comes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, _, _ = self.run_one("something to keep my cat off the kitchen counter", tmp)
            self.assertEqual({"sensing", "alert"} - {x["block"] for x in _subs(d)}, set())
            fw = Path(d.files["firmware"]).read_text(encoding="utf-8")
            self.assertIn("setBUZZER(motion > 0);", fw)


class PlannerToolCallTest(unittest.TestCase):
    """The model maps the request to tool arguments; a number reaches a tool only when the request states it."""

    def test_grams_state_a_mass_in_kilograms(self):
        from benchwright.design.general.params import _in_request
        req = "a pan-tilt mount for a 600 g mirrorless camera"
        self.assertTrue(_in_request(0.6, "kg", "600 g mirrorless camera", req))
        self.assertFalse(_in_request(0.5, "kg", "600 g mirrorless camera", req))

    def test_the_reader_lists_are_bounded(self):
        from benchwright.design.general.spec import SCHEMA
        self.assertEqual(SCHEMA["properties"]["features"]["maxItems"], 6)
        self.assertEqual(SCHEMA["properties"]["requirements"]["maxItems"], 8)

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
        import os
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()
        from tests.shelf import Shelf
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
            d, ledger, _ = pipeline.run("a coffee mug warmer", Path(tmp), llm=Planner(), shops=[Shelf()])
            n = d.numbers["subassemblies"]["heater"]
            self.assertNotEqual(n["hold_temp_c"], 70)        # the model's 70 is dropped; the listed default stands
            a = next(x for x in d.numbers["assumptions"] if x["key"] == "hold_temp_c")
            self.assertNotIn("planner", a.get("source", ""))
            self.assertTrue(any("not used" in e.get("msg", "") for e in ledger.events if e.get("kind") == "note"))


class PartIOTest(unittest.TestCase):
    def test_io_from_part_data(self):
        """A part's I/O from what its listing states (live.record), the same way for every part."""
        from benchwright.design.general.io import io_of
        from benchwright.design.general.live import record
        from benchwright.picker import Listing
        from benchwright.picker import extract as X
        from tests.shelf import Shelf

        def rec(title):
            d = next(x for x in Shelf().search(title) if x["title"] == title)
            L = Listing.from_dict(d)
            return record(L, X.read(L), "sensor")
        bme = io_of(rec("BME280 Temperature Humidity Barometric Pressure Sensor Module I2C"))
        self.assertEqual(bme["bus"], "i2c")
        self.assertEqual(bme["source"]["interface"], "part")
        self.assertFalse(bme["drives5"])
        sr = io_of(rec("HC-SR04 Ultrasonic Distance Sensor Module"))
        self.assertEqual(sr["signals"], ["TRIG", "ECHO"])
        self.assertTrue(sr["drives5"])                      # 5 V only, and its echo comes back to the controller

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
        import os
        import tempfile
        from pathlib import Path
        from benchwright.design.general import pipeline as GP
        from tests.shelf import Shelf
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()
        with tempfile.TemporaryDirectory() as tmp:
            for req, want, not_want in (("a robot that stops at walls with an ultrasonic distance sensor",
                                         "ultrasonic", "Time of Flight"),
                                        ("a robot that stops at walls with a laser distance sensor",
                                         "Time of Flight", "Ultrasonic")):
                d, _, res = GP.run(req, Path(tmp) / want.split()[0].lower(), llm=None, shops=[Shelf()])
                names = " ".join(b.name for b in d.bom)
                self.assertIn(want.lower(), names.lower(), req)
                self.assertNotIn(not_want.lower(), names.lower(), req)
                meth = [c for c in d.checks if c.id.endswith("-METHOD")]
                self.assertTrue(meth and all(c.ok for c in meth), req)


if __name__ == "__main__":
    unittest.main()
