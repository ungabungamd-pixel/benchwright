"""Coverage sweep 5: arrivals are noticed and acted on. A desk seat is followed in and out, coins and visits are
counted, a vending machine and a candy dispenser give one when a coin or a hand arrives, a sanitizer pumps a dose
for a hand, and a time-lapse slider crawls the whole rail in one slow move."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


class Units(unittest.TestCase):
    def test_an_arrival_reads_from_what_the_build_has(self):
        from benchwright.design.general.electrical import _event
        self.assertEqual(_event([("motion", "")], [], "a bird feeder that counts visits"), ("motion > 0", ""))
        self.assertEqual(_event([], ["in1"], "a coin counter"), ("in1 == LOW", ""))
        cond, decl = _event([("mm", "mm")], [], "a desk occupancy sensor")
        self.assertEqual(cond, "mm > 0 && mm < NEAR_MM")
        self.assertIn("NEAR_MM = 700", decl)
        self.assertIsNone(_event([("tC", "C")], [], "a thermometer"))

    def test_a_threshold_is_declared_once(self):
        from benchwright.design.general.electrical import _declare
        g = []
        _declare(g, "const int NEAR_MM = 120;")
        _declare(g, "const int NEAR_MM = 300;")
        self.assertEqual(g, ["const int NEAR_MM = 120;"])

    def test_a_liquid_dispenser_pumps(self):
        from benchwright.design.general.blocks import triggered
        b = triggered("an automatic hand sanitizer dispenser")
        self.assertIn("fluid_pump", b)
        self.assertNotIn("rotary_axis", b)
        self.assertNotIn("imaging", triggered("a camera slider for time lapse with 50 cm travel"))


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class Builds(unittest.TestCase):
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
        ino = (tmp / "firmware" / "firmware.ino").read_text(encoding="utf-8")
        self.assertEqual(ino.count("const int NEAR_MM ="), min(1, ino.count("NEAR_MM")))
        return ino

    def test_a_seat_is_followed_in_and_out_and_logged(self):
        ino = self.run_one("a desk occupancy sensor that logs when I sit down")
        self.assertIn('Serial.println(occupied ? "sat down" : "got up");', ino)
        self.assertIn("void logEvent(", ino)

    def test_coins_and_visits_are_counted(self):
        ino = self.run_one("a coin counter")
        self.assertIn("count++;", ino)
        self.assertIn("delay(20);", ino)                       # quick enough for a coin
        ino = self.run_one("a smart bird feeder that counts visits")
        self.assertIn("GAP_MS = 5000", ino)

    def test_a_coin_or_a_hand_gives_one(self):
        ino = self.run_one("a vending machine for candy with a coin slot")
        self.assertIn("if (now && !was) feed();", ino)
        ino = self.run_one("a candy dispenser that gives one candy when you wave your hand")
        self.assertIn("if (now && !was) feed();", ino)
        self.assertNotIn("FEED_EVERY_MS", ino)

    def test_a_sanitizer_pumps_a_dose_for_a_hand(self):
        ino = self.run_one("an automatic hand sanitizer dispenser")
        self.assertIn("runPump(0, DOSE_MS)", ino)
        self.assertNotIn("void feed()", ino)

    def test_a_time_lapse_slider_crawls(self):
        ino = self.run_one("a camera slider for time lapse with 50 cm travel")
        self.assertIn("motor.setMaxSpeed(TRAVEL_STEPS / (LAPSE_MIN * 60.0));", ino)


if __name__ == "__main__":
    unittest.main()
