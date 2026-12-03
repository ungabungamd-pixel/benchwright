"""The electronics, actuator and building-block rules: what a listing states becomes a part record (live.record),
the electrical rule check (rules/electrical.json) on small designs, and the verification gates."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

from benchwright.design.general import erc as ERC
from benchwright.design.general.live import record
from benchwright.picker import Listing
from benchwright.picker import extract as X

HAVE_CAD = all(importlib.util.find_spec(m) for m in ("cadquery", "matplotlib", "trimesh"))


def rec(title, desc="", role="part", family=None):
    L = Listing(shop="Shop", url="https://shop.test/" + title.replace(" ", "-"), title=title,
                price_usd=5.0, fields={"Description": desc})
    r = record(L, X.read(L), role)
    if family:
        r["family"] = family
    return r


class Design:
    def __init__(self):
        self.checks = []

    def check(self, cid, ok, msg, cat, severity="error"):
        self.checks.append((cid, ok, msg, severity))


class Spec:
    def __init__(self, runtime=None):
        self.runtime = runtime

    def value(self, k):
        return self.runtime if k == "runtime_h" else None


class Ctx:
    def __init__(self, runtime=None):
        self.design, self.spec = Design(), Spec(runtime)


def line(role, r, family=None):
    return {"role": role, "name": r["name"], "record": r, "family": family or r.get("family"), "kind": "buy"}


class Vibration(unittest.TestCase):
    """rules/vibration.json: a printed part carrying a motor is checked against what the motor excites."""
    def run_check(self, rpm, thickness):
        from benchwright.design.general import vib
        from benchwright.design.general.select import Ctx
        from benchwright.design.ledger import Ledger
        from benchwright.design.state import Design as D
        motor = rec("NEMA 17 Stepper Motor 1.8 deg", "Weight: 280g. Step angle: 1.8 deg", family="motor_stepper")
        sub = {"name": "axis", "block": "linear_axis", "numbers": {"motor_rpm": rpm}, "notes": [], "pins": [],
               "loads": [], "parts": [line("motor", motor, "motor_stepper")]}
        part = {"name": "motor_end", "title": "printed motor end plate", "material": "petg", "mass_g": 30,
                "carries": {"sub": "axis", "role": "motor", "case": "cantilever_tip_mass", "length_mm": 84,
                            "width_mm": 48, "thickness_mm": thickness}}
        ctx = Ctx(Spec(), Ledger(), D(spec=None))
        return vib.check(ctx, {"parts": [part]}, [sub]), ctx

    def test_clear_of_every_excitation(self):
        res, ctx = self.run_check(rpm=75, thickness=8)
        self.assertTrue(res[0]["ok"])
        self.assertTrue(30 < res[0]["natural_hz"] < 60)
        self.assertIn(("full-step rate", 250.0), res[0]["excitations"])

    def test_resonance_fails_and_names_a_stiffer_filament(self):
        res, ctx = self.run_check(rpm=12, thickness=8)       # 12 rpm x 200 steps = 40 Hz: on the plate's frequency
        self.assertFalse(res[0]["ok"])
        chk = next(c for c in ctx.design.checks if c.id.startswith("REV-VIB"))
        self.assertFalse(chk.ok)
        self.assertIn("full-step rate", chk.message)
        self.assertIn("it would be", chk.message)                  # a stiffer filament that clears it


class StandardSizes(unittest.TestCase):
    def test_bearing_named_by_its_series_reads_the_standard(self):
        r = rec("608ZZ Ball Bearing Double Shielded 10pcs")
        s = r["specs"]
        self.assertEqual((s["bore_mm"], s["od_mm"], s["width_mm"]), (8, 22, 7))
        self.assertEqual(s["static_load_n"], 1370)
        self.assertIn("ISO 15", s["_standard"]["bore_mm"])

    def test_the_listing_wins_over_the_standard(self):
        r = rec("608ZZ Bearing", "Static load rating: 1500 N")
        self.assertEqual(r["specs"]["static_load_n"], 1500)

    def test_wood_screw_gauge_and_chip_address(self):
        self.assertAlmostEqual(rec("#8 x 1 inch Wood Screws 100 pcs")["specs"]["diameter_mm"], 4.17)
        self.assertEqual(rec("DS3231 RTC Module")["specs"]["i2c_addr"], [104])
        self.assertEqual(rec("BME280 sensor", "I2C address: 0x77")["specs"]["i2c_addr"], 119)

    def test_actuator_specs(self):
        a = rec("12V Linear Actuator 100mm Stroke 1500N", "Speed: 10mm/s. Rated current: 3A")
        self.assertEqual((a["specs"]["stroke_mm"], a["specs"]["force_n"]), (100, 1500))
        s = rec("MG996R Metal Gear Servo 180 degree", "Stall torque: 9.4 kg-cm. Operating voltage: 4.8-7.2V")
        self.assertAlmostEqual(s["specs"]["stall_torque_ncm"], 92.18, places=1)
        self.assertEqual((s["specs"]["supply_v_min"], s["specs"]["supply_v_max"]), (4.8, 7.2))
        g = rec("28BYJ-48 5V Stepper Motor with ULN2003 Driver", "Stride angle: 5.625°/64. Reduction ratio: 1/64. "
                                                               "Pull in torque: >34.3 mN.m")
        self.assertEqual((g["specs"]["step_deg"], g["specs"]["gear_ratio"]), (5.625, 64))
        self.assertAlmostEqual(g["specs"]["pull_in_torque_ncm"], 3.43)

    def test_supply_range_in_a_sentence(self):
        r = rec("TMC2209 V2.0 Silent Stepper Driver", "The 2209 V2.0 accepts an input voltage of 5.5V to 28V")
        self.assertEqual((r["specs"]["supply_v_min"], r["specs"]["supply_v_max"]), (5.5, 28.0))

    def test_a_choice_of_sizes_is_not_a_size(self):
        size = lambda t: (X.read(Listing(shop="", url="", title=t)).get("diameter_mm") or X.Value(None, "", "")).v
        self.assertIsNone(size("1mm-10mm Carbon Steel Ball Bearings Slingshot Ammo"))
        self.assertIsNone(size("3/8 - 1/2 inch steel balls"))
        self.assertAlmostEqual(size("Slingshot Ammo 3/8 inch Steel Balls 500 pcs"), 9.525)
        self.assertEqual(size("10mm Steel Balls"), 10.0)

    def test_a_bare_chip_is_not_a_board(self):
        kinds = X.read(Listing(shop="", url="", title="HX711 SOP-16 IC")).get("product").v
        self.assertIn("bare chip", kinds)
        self.assertNotIn("bare chip", X.read(Listing(shop="", url="", title="HX711 Load Cell Amplifier Module"))
                         .get("product").v)

    def test_fpv_video_system_and_input(self):
        sysv = lambda t: (X.read(Listing(shop="", url="", title=t)).get("video_system") or X.Value(None, "", "")).v
        self.assertEqual(sysv("Caddx Ratel 2 1200TVL FPV Camera"), ["analog"])
        self.assertEqual(sysv("5.8G 48CH 600mW VTX FPV Video Transmitter 7-26V"), ["analog"])   # 5.8 GHz, no system
        self.assertEqual(sysv("Eachine EV800D 5.8G 40CH Diversity FPV Goggles"), ["analog"])
        self.assertEqual(sysv("DJI O4 Air Unit Lite 5.8G"), ["dji"])
        self.assertIsNone(sysv("Safety Glasses ANSI Z87.1 Clear"))
        self.assertIsNone(sysv("Raspberry Pi Camera Module 3"))
        r = X.read(Listing(shop="", url="", title="5.8G 48CH 600mW VTX FPV Video Transmitter 7-26V"))
        self.assertEqual((r["supply_v_min"].v, r["supply_v_max"].v), (7.0, 26.0))

    def test_fpv_blocks_from_words(self):
        from benchwright.design.general import blocks as B
        self.assertEqual(B.triggered("design me a simple FPV drone, small and fast, I need a VR controller too"),
                         ["lift", "fpv_video"])
        self.assertIn("imaging", B.triggered("a drone with FPV and a camera that takes photos"))
        self.assertEqual((B.block_named("gps_module"), B.block_named("vr_controller"), B.block_named("frame")),
                         ("navigation", "fpv_video", "structure"))
        import re
        covers = B.BLOCKS["lift"]["covers"]
        for name in ("IMU", "gyro", "flight controller", "motor 1", "esc"):         # on a flight controller or the lift
            self.assertTrue(re.search(covers, name.lower()), name)
        self.assertFalse(re.search(covers, "gripper"))
        self.assertEqual(B.triggered("a drone with 20 minutes of flight time"), ["lift"])   # "flight" is not a light
        self.assertNotIn("positioner", B.triggered("an alarm clock that wakes me"))         # "clock" is not a lock

    def test_the_option_sold_is_the_product(self):
        """A Raspberry Pi Zero 2 W page whose $5.09 option is the case: the case arrives, not the board."""
        kinds = lambda opt: X.read(Listing(shop="", url="", title="52Pi Raspberry Pi Zero 2 W Quad-core 64-bit "
                                           "Cortex-A53 Bluetooth BLE & WiFi", fields={"Option: Type": opt}))["product"].v
        self.assertEqual(kinds("Case with Header"), ["header", "case"])
        self.assertIn("sbc", kinds("Raspberry Pi Zero 2 W + Case"))     # a bundle with the board in it
        self.assertIn("sbc", kinds("Black"))                             # an option that names no kind


class ElectricalRules(unittest.TestCase):
    def ctrl(self):
        c = rec("ESP32-DevKitC ESP32-WROOM-32 Development Board", "34 GPIO", family="controller")
        return {"name": "controller", "block": "controller", "parts": [line("controller board", c)], "loads": [],
                "pins": [], "numbers": {}, "notes": [], "record": c}

    def test_a_five_volt_part_driving_3v3_pins_needs_a_shifter(self):
        sr = rec("HC-SR04 Ultrasonic Distance Sensor", "Operating voltage: 5V", family="sensor")
        s = {"name": "sensing", "block": "sensing", "parts": [line("sensor", sr)], "notes": [],
             "loads": [{"name": sr["name"], "rail_v": 5, "active_ma": 15}], "numbers": {},
             "pins": [{"type": "gpio", "n": 2, "device": sr["name"], "logic_v": 5, "drives5": True}]}
        out = ERC.check(Ctx(), [s, self.ctrl()], {"logic_v": 3.3, "pins": []})
        over = [r for r in out if r["id"] == "ERC-LOGIC-OVERVOLTAGE"]
        self.assertTrue(over and not over[0]["ok"] and over[0]["severity"] == "error")
        rng = next(r for r in out if r["id"] == "ERC-SUPPLY-RANGE")
        self.assertTrue(rng["ok"])                                    # 5 V part on the 5 V rail

    def test_a_part_off_its_supply_range_fails(self):
        bme = rec("BME280 Sensor Module", "Operating voltage: 1.71-3.6V", family="sensor")
        s = {"name": "sensing", "block": "sensing", "parts": [line("sensor", bme)], "notes": [], "pins": [],
             "loads": [{"name": bme["name"], "rail_v": 5, "active_ma": 1}], "numbers": {}}
        r = next(r for r in ERC.check(Ctx(), [s], {}) if r["id"] == "ERC-SUPPLY-RANGE")
        self.assertFalse(r["ok"])
        self.assertIn("1.71-3.6 V", r["detail"])

    def test_two_parts_at_one_i2c_address(self):
        rtc = rec("DS3231 RTC Module", family="misc")
        imu = rec("MPU6050 Accelerometer Module", family="sensor")
        imu["specs"]["i2c_addr"] = [104]                              # its address pin tied low, as sold
        s = {"name": "sensing", "block": "sensing", "parts": [line("clock", rtc), line("sensor", imu)],
             "notes": [], "loads": [], "numbers": {},
             "pins": [{"type": "i2c", "n": 1, "device": rtc["name"]}, {"type": "i2c", "n": 1, "device": imu["name"]}]}
        clash = [r for r in ERC.check(Ctx(), [s], {}) if r["id"] == "ERC-I2C-ADDRESS" and not r["ok"]]
        self.assertTrue(clash)
        self.assertEqual(clash[0]["severity"], "error")

    def test_a_motor_needs_a_switching_stage(self):
        pump = rec("5V Mini Water Pump", "Flow: 1.5 L/min", family="pump")
        s = {"name": "pump", "block": "fluid_pump", "parts": [line("pump", pump)], "notes": [], "pins": [],
             "loads": [{"name": pump["name"], "rail_v": 5, "active_ma": 300, "motor": True}], "numbers": {}}
        r = next(r for r in ERC.check(Ctx(), [s], {}) if r["id"] == "ERC-INDUCTIVE-SWITCH")
        self.assertFalse(r["ok"])
        fet = rec("MOSFET Switch Module Logic Level 5A", "Max current: 5A")
        s["parts"].append(line("MOSFET switch", fet))
        r = next(r for r in ERC.check(Ctx(), [s], {}) if r["id"] == "ERC-INDUCTIVE-SWITCH")
        self.assertTrue(r["ok"])

    def test_a_motor_behind_a_driver_is_fed_through_its_range(self):
        mot = rec("NEMA 17 Stepper Motor 2A", "Rated current: 2A", family="motor_stepper")
        drv = rec("A4988 Stepper Motor Driver Module", "Input voltage: 8-35V. Max current: 2A")
        s = {"name": "axis", "block": "linear_axis", "parts": [line("motor", mot, "motor_stepper"),
                                                               line("motor driver", drv)], "notes": [], "pins": [],
             "loads": [{"name": mot["name"], "rail_v": 12, "active_ma": 900, "motor": True}], "numbers": {}}
        r = next(r for r in ERC.check(Ctx(), [s], {}) if r["id"] == "ERC-SUPPLY-RANGE")
        self.assertTrue(r["ok"])
        self.assertIn("8-35 V", r["detail"])
        s["loads"][0]["rail_v"] = 5                                   # under the driver's 8 V minimum
        r = next(r for r in ERC.check(Ctx(), [s], {}) if r["id"] == "ERC-SUPPLY-RANGE")
        self.assertFalse(r["ok"])

    def test_rail_current_against_the_supply_derated(self):
        sup = rec("5V 2A Power Supply", "Output voltage: 5V. Output current: 2A")
        p = {"name": "power", "block": "power", "parts": [line("USB supply", sup)], "notes": [], "pins": [],
             "loads": [], "numbers": {"peak_ma_by_rail": {"5.0": 1800.0}}}
        r = next(r for r in ERC.check(Ctx(), [p], {}) if r["id"] == "ERC-RAIL-CURRENT")
        self.assertFalse(r["ok"])                                     # 1.8 A against 2 A x 0.8
        p["numbers"]["peak_ma_by_rail"] = {"5.0": 1200.0}
        r = next(r for r in ERC.check(Ctx(), [p], {}) if r["id"] == "ERC-RAIL-CURRENT")
        self.assertTrue(r["ok"])
        wire = next(r for r in ERC.check(Ctx(), [p], {}) if r["id"] == "ERC-WIRE-GAUGE")
        self.assertIn("28 AWG", wire["detail"])                     # 28 AWG carries 1.4 A in chassis wiring

    def test_lithium_cell_needs_protection(self):
        bat = rec("3.7V 1000mAh LiPo Battery", "Capacity: 1000mAh")
        p = {"name": "power", "block": "power", "parts": [line("battery", bat)], "notes": [], "pins": [],
             "loads": [], "numbers": {}}
        r = next(r for r in ERC.check(Ctx(), [p], {}) if r["id"] == "ERC-LITHIUM-PROTECTION")
        self.assertFalse(r["ok"])
        ch = rec("TP4056 Charger Module with Protection")
        p["parts"].append(line("charger", ch))
        r = next(r for r in ERC.check(Ctx(), [p], {}) if r["id"] == "ERC-LITHIUM-PROTECTION")
        self.assertTrue(r["ok"])


@unittest.skipUnless(HAVE_CAD, "needs CadQuery, matplotlib and trimesh (pip install -e .[cad])")
class Verification(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("BENCHWRIGHT_CACHE")
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("BENCHWRIGHT_CACHE", None)
        else:
            os.environ["BENCHWRIGHT_CACHE"] = self._old

    def test_every_sub_assembly_gets_every_stage_and_a_review(self):
        from benchwright.design import pipeline
        from tests.shelf import Shelf
        with tempfile.TemporaryDirectory() as tmp:
            d, _, res = pipeline.run("a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a "
                                     "display", Path(tmp), shops=[Shelf()])
            v = json.loads((Path(tmp) / "verification.json").read_text(encoding="utf-8"))
            self.assertEqual(set(v["table"]), {s["name"] for s in res["subs"]} | {"(design)"})
            self.assertTrue(all(set(row) == set(v["stages"]) for row in v["table"].values()))
            self.assertEqual(v["table"]["(design)"]["requirements"], "pass")
            self.assertTrue(v["verified"], (Path(tmp) / "verification.md").read_text(encoding="utf-8"))
            review = (Path(tmp) / "design_review.md").read_text(encoding="utf-8")
            for h in ("## Sign-off", "## Sub-assemblies", "## Open items"):
                self.assertIn(h, review)
            from benchwright.cli import main
            self.assertEqual(main(["verify", tmp]), 0)

    def test_what_it_needs_to_run(self):
        """rules/needs.json: the board's own USB socket decides the cable bought to run it; the tools are listed."""
        from benchwright.design import pipeline
        from tests.shelf import Shelf
        with tempfile.TemporaryDirectory() as tmp:
            d, _, res = pipeline.run("a WiFi weather station that logs temperature, humidity and pressure every 5 "
                                     "minutes and runs on battery for a week", Path(tmp), shops=[Shelf()])
            cables = [p for s in res["subs"] for p in s["parts"] if p["role"] == "USB cable"]
            self.assertTrue(any("Micro USB" in p["name"] and p.get("to_run") for p in cables), cables)
            sheet = (Path(tmp) / "parts.md").read_text(encoding="utf-8")
            self.assertIn("## To run it", sheet)
            self.assertIn("3D printer", sheet)
            self.assertIn("**What it does:**", sheet)
            self.assertNotIn("capacity_mah stated", sheet)                 # plain words, not spec keys

    def test_linear_actuator_and_solenoid(self):
        """Both new actuator kinds: sized with rules/actuators.json margins, bought from listings, and each with the
        switching stage the electrical rules ask for."""
        from benchwright.design import pipeline
        from tests.shelf import Shelf
        with tempfile.TemporaryDirectory() as tmp:
            d, _, res = pipeline.run("a desk shelf that raises 20 kg with a linear actuator", Path(tmp) / "a",
                                     shops=[Shelf()])
            sub = next(s for s in res["subs"] if s["block"] == "linear_actuator")
            act = next(p for p in sub["parts"] if p["role"] == "linear actuator")
            self.assertIn("1500N", act["name"])                       # 20 kg x g x 1.5 = 294 N: the 200 N one fails
            self.assertTrue(any(p["role"] == "motor driver" for p in sub["parts"]))
            sw = [r for r in d.numbers["erc"] if r["id"] == "ERC-INDUCTIVE-SWITCH"]
            self.assertTrue(sw and all(r["ok"] for r in sw))
            d, _, res = pipeline.run("a door knocker with a solenoid striker", Path(tmp) / "b", shops=[Shelf()])
            sub = next(s for s in res["subs"] if s["block"] == "solenoid")
            self.assertTrue(any("Solenoid" in p["name"] for p in sub["parts"]))
            self.assertTrue(any(p["role"] == "MOSFET switch" for p in sub["parts"]))

    def test_a_failing_rule_fails_the_design_and_the_command(self):
        from benchwright.design import pipeline
        from tests.shelf import Shelf
        with tempfile.TemporaryDirectory() as tmp:
            # only a microSD board that needs 7-12 V, which no rail gives: the supply-range rule fails
            d, _, _ = pipeline.run("a weather station that logs temperature, humidity and pressure every 5 "
                                   "minutes and runs on battery for a week", Path(tmp),
                                   shops=[Shelf(drop=("adafruit microsd",), extra=[
                                       {"title": "Micro SD Card Module SPI Reader 12V", "price": 1.0,
                                        "description": "Operating voltage: 7-12V. SPI interface. Dimensions: 42 x "
                                                       "24 x 12 mm."}])])
            v = json.loads((Path(tmp) / "verification.json").read_text(encoding="utf-8"))
            self.assertTrue(any(s["block"] == "storage" for s in d.numbers["breakdown_items"]))
            self.assertFalse(v["verified"])
            bad = [r for r in d.numbers["erc"] if r["id"] == "ERC-SUPPLY-RANGE" and not r["ok"]]
            self.assertTrue(bad and "7-12 V" in bad[0]["detail"], d.numbers["erc"])
            from benchwright.cli import main
            self.assertEqual(main(["verify", tmp]), 1)


if __name__ == "__main__":
    unittest.main()
