"""A light with a clock keeps a daily on/off window taken from the request's own times, and the clock's pins count as
used only where the firmware reads the clock (a schedule, a log's time stamp, or else its time shown)."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


class Hours(unittest.TestCase):
    def test_hours_come_from_the_request(self):
        from benchwright.design.general.electrical import _light_hours
        self.assertEqual(_light_hours("a night light that turns on at 9 pm", False), (21, 1))
        self.assertEqual(_light_hours("on from 6 am to 10 pm", False), (6, 22))
        self.assertEqual(_light_hours("a grow light on 12 hours a day from 8 am", True), (8, 20))
        self.assertEqual(_light_hours("a grow light on a timer", True), (7, 23))
        self.assertEqual(_light_hours("a lamp on at 12 am", False), (0, 4))

    def test_timer_words_call_for_a_clock(self):
        import re
        from benchwright.design.general.blocks import BLOCKS
        trig = BLOCKS["timekeeping"]["trigger"]
        for text in ("a grow light on a timer", "a lamp on from 6 am to 10 pm", "18 hours a day"):
            self.assertRegex(text, trig, text)

    def test_speed_and_co2_words_call_for_a_sensor(self):
        from benchwright.design.general.blocks import triggered
        for text in ("a bicycle speedometer", "an odometer for my bike", "a CO2 monitor for the office",
                     "a carbon dioxide alarm", "an air quality display"):
            self.assertIn("sensing", triggered(text), text)


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class TimedLight(unittest.TestCase):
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
        return d, (tmp / "firmware" / "firmware.ino").read_text(encoding="utf-8")

    def test_a_grow_light_keeps_its_hours(self):
        d, ino = self.run_one("a plant grow light on a timer")
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        pins = d.numbers["firmware_pins"]
        self.assertEqual((pins["used"], pins["unused"]), (pins["rows"], []))
        # the grow-light sizer's photoperiod (6 to 22) where it states one, else the 16-hour default from 7
        self.assertRegex(ino, r"int LIGHT_ON_H = (?:6, LIGHT_OFF_H = 22|7, LIGHT_OFF_H = 23);")
        self.assertIn("rtc.now().hour()", ino)
        self.assertIn("lightOn ? bright : 0", ino)
        self.assertIn("int bright = 255;", ino)

    def test_a_clock_alone_shows_its_time(self):
        d, ino = self.run_one("a desk clock")
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        self.assertIn("float hhmm = clockNow.hour() * 100 + clockNow.minute();", ino)


if __name__ == "__main__":
    unittest.main()
