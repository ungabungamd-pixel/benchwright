"""Coverage sweep 3: a tripwire, an electronic die, a parking sensor, a theremin, a cat laser toy, a time-lapse
shutter presser, a product turntable and a pet feeder each get the parts and the firmware that do the job; a
turntable's hub fits its bearing or is drawn round the shaft alone."""
import os
import re
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


class Units(unittest.TestCase):
    def test_feed_hours(self):
        from benchwright.design.general.electrical import _feed_hours
        self.assertEqual(_feed_hours("an automatic pet feeder that drops food twice a day"), [8, 18])
        self.assertEqual(_feed_hours("a fish tank feeder that feeds at 8 am"), [8])
        self.assertEqual(_feed_hours("feeds at 7 am and 5 pm"), [7, 17])
        self.assertEqual(_feed_hours("a feeder three times a day"), [7, 13, 19])

    @unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
    def test_a_hub_goes_in_a_bore_only_with_its_wall(self):
        from benchwright.design.general.housing import _hub_in_bore
        b608 = {"record": {"specs": {"od_mm": 22, "bore_mm": 8}}}
        b6000 = {"record": {"specs": {"od_mm": 26, "bore_mm": 10}}}
        self.assertFalse(_hub_in_bore(b608, 5))       # 1.2 mm round a 5 mm shaft: under 3 printed lines
        self.assertTrue(_hub_in_bore(b6000, 5))
        self.assertFalse(_hub_in_bore(None, 5))

    def test_the_users_own_camera_is_not_bought(self):
        from benchwright.design.general.blocks import triggered
        self.assertNotIn("imaging", triggered("a servo controlled camera shutter for time lapse"))
        self.assertNotIn("imaging", triggered("a motorized turntable for product photos"))
        self.assertIn("imaging", triggered("a 3D scanner turntable with a camera"))
        self.assertIn("timekeeping", triggered("a feeder that drops food twice a day"))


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
        return d, (tmp / "firmware" / "firmware.ino").read_text(encoding="utf-8")

    def test_a_tripwire_has_a_laser_and_watches_its_beam(self):
        d, ino = self.run_one("a laser tripwire alarm")
        self.assertIn("lighting", d.numbers["subassemblies"])
        self.assertIn("bool broken = lit >= 0", ino)
        self.assertIn("setBUZZER(broken);", ino)

    def test_a_shaken_die_rolls(self):
        _, ino = self.run_one("an electronic dice that rolls when you shake it")
        self.assertIn("face = random(1, 7);", ino)

    def test_a_parking_sensor_beeps_faster_when_closer(self):
        _, ino = self.run_one("a parking sensor that beeps faster as the car gets closer")
        self.assertIn("WARN_MM", ino)

    def test_a_theremin_plays_a_pitch_on_a_passive_buzzer(self):
        d, ino = self.run_one("a theremin")
        self.assertRegex(ino, r"tone\(BUZZER, map\(")

    def test_a_cat_laser_roams_on_two_servos(self):
        _, ino = self.run_one("a cat laser toy that moves the laser around randomly")
        self.assertIn("const int SERVO_N = 2;", ino)
        self.assertIn("PLAY_MS", ino)

    def test_a_shutter_presser_clicks_on_an_interval(self):
        d, ino = self.run_one("a servo controlled camera shutter for time lapse")
        self.assertNotIn("camera", d.numbers["subassemblies"])
        self.assertIn("SHOT_S", ino)

    def test_a_feeder_feeds_on_the_clock(self):
        _, ino = self.run_one("an automatic pet feeder that drops food twice a day")
        self.assertIn("const int FEED_H[] = {8, 18};", ino)
        self.assertNotIn("triggerCamera", ino)

    def test_a_product_turntable_turns_steadily(self):
        _, ino = self.run_one("a motorized turntable for product photos")
        self.assertIn("DEG_PER_PASS", ino)


if __name__ == "__main__":
    unittest.main()
