"""A joystick is two analog axes and a push switch: the sizer buys one, the wiring gives it two analog pins and one
digital, and the firmware reads the axes (not as buttons) and steers what the build moves with them."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class Joystick(unittest.TestCase):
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

    def test_a_joystick_steers_a_pan_tilt(self):
        d, ino = self.run_one("a pan-tilt mount for a 600 g mirrorless camera, controlled with a joystick")
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        pins = d.numbers["firmware_pins"]
        self.assertEqual((pins["used"], pins["unused"]), (pins["rows"], []))
        self.assertIn("analogRead(JOY_X)", ino)
        self.assertIn("moveSERVO(1, SERVO_DEG[1] + (jy > 0 ? 2 : -2))", ino)
        self.assertNotIn("pinMode(BTN1, INPUT_PULLUP);\n  pinMode(BTN2", ino)      # the axes are not buttons

    def test_a_joystick_drives_a_car(self):
        d, ino = self.run_one("a robot car I drive with a joystick")
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        self.assertIn("drive(constrain(sp + tu, -255, 255), constrain(sp - tu, -255, 255))", ino)


if __name__ == "__main__":
    unittest.main()
