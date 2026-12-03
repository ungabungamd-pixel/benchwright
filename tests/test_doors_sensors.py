"""A door the build opens gets an actuator; a door it only watches gets a reed contact, never the opener relay. The
firmware reads a reed contact as open or closed (and sounds the alarm when it stays open), a hall sensor's pulses as
speed and distance, and an SCD40 as CO2 in ppm."""
import json
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


def _shelf_has(word):
    d = json.loads((Path(__file__).parent / "fixtures" / "listings.json").read_text(encoding="utf-8"))
    return any(word.lower() in l["title"].lower() for l in d["listings"])


def _measures(q):
    from benchwright.design.general import select
    return q in getattr(select, "MEASURES", {})


class Triggers(unittest.TestCase):
    def blocks(self, text):
        from benchwright.design.general.blocks import triggered
        return triggered(text)

    def test_a_door_that_opens_gets_an_actuator(self):
        self.assertIn("linear_actuator",
                      self.blocks("an automatic chicken coop door that opens at sunrise and closes at sunset"))
        self.assertIn("linear_actuator", self.blocks("a smart window opener for the greenhouse"))
        self.assertIn("positioner", self.blocks("a cat flap that opens for my cat"))
        self.assertIn("positioner", self.blocks("a trash can lid that opens when you wave your hand"))

    def test_a_watched_door_gets_a_sensor_not_a_relay(self):
        b = self.blocks("a garage door sensor that tells me on my phone if the door is open")
        self.assertIn("sensing", b)
        self.assertNotIn("relay", b)
        self.assertNotIn("linear_actuator", b)
        b = self.blocks("a fridge alarm if the door is left open for a minute")
        self.assertEqual(sorted(b), ["alert", "sensing"])

    def test_an_opener_keeps_its_relay(self):
        self.assertEqual(self.blocks("a garage door opener I can trigger from my phone"), ["relay"])
        self.assertIn("relay", self.blocks("a relay to open my garage door from my phone"))

    def test_a_lock_is_not_a_door_actuator(self):
        self.assertNotIn("linear_actuator", self.blocks("an RFID door lock"))


class ReedIsPassive(unittest.TestCase):
    def test_a_reed_contacts_rating_is_not_its_supply(self):
        from benchwright.design.general.io import io_of
        io = io_of({"name": "MC-38 Wired Door Window Sensor Magnetic Reed Switch", "specs": {"supply_v": 100}})
        self.assertEqual((io["bus"], io["supply_v"], io["runs_at_3v3"]), ("gpio", None, True))
        self.assertEqual(io["source"]["supply"], "not needed (passive)")

    def test_a_reed_module_has_a_supply(self):
        from benchwright.design.general.io import io_of
        io = io_of({"name": "KY-021 Reed Switch Module", "specs": {"supply_v": 5}})
        self.assertEqual(io["supply_v"], (5.0, 5.0))

    def test_open_alarm_time(self):
        from benchwright.design.general.electrical import _open_alarm_s
        self.assertEqual(_open_alarm_s("a fridge alarm if the door is left open for a minute"), 60)
        self.assertEqual(_open_alarm_s("beep when the door is open 2 minutes"), 120)
        self.assertEqual(_open_alarm_s("a garage door sensor"), 300)
        self.assertEqual(_open_alarm_s("a door alarm as soon as it opens"), 30)


class Keyboard(unittest.TestCase):
    def test_a_macro_pad_on_a_usb_chip_is_a_keyboard(self):
        from benchwright.design.general.electrical import _hid
        self.assertTrue(_hid("a 6 key macro pad for video editing shortcuts", "pro micro atmega32u4 5v board"))
        self.assertTrue(_hid("a stream deck", "raspberry pi pico rp2040"))
        self.assertFalse(_hid("a 6 key macro pad", "arduino nano v3.0 atmega328p"))   # no native USB
        self.assertFalse(_hid("a doorbell with a button", "pro micro atmega32u4"))

    def test_a_pro_micro_has_its_own_pins(self):
        from benchwright.design.general.electrical import board_pinout, FQBN
        b = board_pinout({"name": "Pro Micro ATmega32U4 5V 16MHz Board with USB-C"})
        self.assertEqual((b[0], b[2]), ("pro-micro", ("2", "3")))
        self.assertTrue(all(not p.startswith("IO") for p in b[4]))
        self.assertEqual(FQBN["pro-micro"], "arduino:avr:leonardo")

    def test_video_editing_is_not_a_camera(self):
        from benchwright.design.general.blocks import triggered
        self.assertNotIn("imaging", triggered("a 6 key macro pad for video editing shortcuts"))
        self.assertIn("imaging", triggered("a video doorbell"))


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class Firmware(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("BENCHWRIGHT_CACHE")
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("BENCHWRIGHT_CACHE", None)
        else:
            os.environ["BENCHWRIGHT_CACHE"] = self._old

    def run_one(self, text):
        from benchwright.design import pipeline
        from tests.shelf import Shelf
        tmp = Path(tempfile.mkdtemp())
        d, _, _ = pipeline.run(text, tmp, llm=None, shops=[Shelf()])
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        pins = d.numbers["firmware_pins"]
        self.assertEqual((pins["used"], pins["unused"]), (pins["rows"], []))
        return (tmp / "firmware" / "firmware.ino").read_text(encoding="utf-8")

    def test_a_coop_door_opens_at_dawn(self):
        ino = self.run_one("an automatic chicken coop door that opens at sunrise and closes at sunset")
        self.assertIn("runACTUATOR(1)", ino)

    @unittest.skipUnless(_measures("contact") and _shelf_has("reed"), "needs the contact sizer and a reed listing")
    def test_a_door_left_open_sounds_the_alarm(self):
        ino = self.run_one("a fridge alarm if the door is left open for a minute")
        self.assertIn("pinMode(DOOR, INPUT_PULLUP);", ino)
        self.assertIn("float doorOpen = digitalRead(DOOR) == HIGH;", ino)
        self.assertIn("OPEN_ALARM_MS = 60000UL", ino)

    @unittest.skipUnless(_measures("speed") and _shelf_has("hall"), "needs the speed sizer and a hall listing")
    def test_a_speedometer_counts_wheel_turns(self):
        ino = self.run_one("a bicycle speedometer")
        self.assertIn("attachInterrupt(digitalPinToInterrupt(HALL), onPulse, FALLING);", ino)
        self.assertIn("float kmh = moving ? WHEEL_MM / per * 3600.0 : 0;", ino)

    @unittest.skipUnless(_shelf_has("pro micro"), "needs a native-USB board on the shelf")
    def test_a_macro_pad_types_shortcuts(self):
        ino = self.run_one("a 6 key macro pad for video editing shortcuts")
        self.assertIn("#include <Keyboard.h>", ino)
        self.assertIn("Keyboard.press(KEY_LEFT_CTRL); Keyboard.press('c');", ino)
        self.assertNotIn("IO", ino.split("const int BTN1 = ")[1][:3])

    @unittest.skipUnless(_measures("co2") and _shelf_has("scd40"), "needs the CO2 sizer and an SCD40 listing")
    def test_a_co2_monitor_reads_ppm(self):
        ino = self.run_one("a CO2 monitor for the office")
        self.assertIn("SparkFun_SCD4x_Arduino_Library.h", ino)
        self.assertIn("co2 = scd.getCO2();", ino)


if __name__ == "__main__":
    unittest.main()
