"""Coverage sweep 4: a line follower, a wind gauge, a railway crossing, a magic 8 ball, a mailbox, a step counter and
a Bluetooth car each get the parts and the firmware that do the job."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


class Words(unittest.TestCase):
    def test_triggers(self):
        from benchwright.design.general.blocks import triggered
        self.assertNotIn("rotary_axis", triggered("a garden weather station with wind speed"))
        self.assertNotIn("linear_axis", triggered("a model railway crossing with a barrier"))
        self.assertIn("positioner", triggered("a model railway crossing with a barrier"))
        self.assertNotIn("radio_link", triggered("a bluetooth controlled RC car"))
        self.assertIn("radio_link", triggered("an RC car with a transmitter"))

    def test_a_line_sensor_is_a_digital_input(self):
        from benchwright.design.general.io import io_of
        io = io_of({"name": "TCRT5000 IR Line Tracking Sensor Module Reflective Infrared Obstacle", "specs": {}})
        self.assertEqual((io["bus"], io["signals"]), ("gpio", ["signal"]))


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

    def test_a_line_follower_drives_along_its_line(self):
        d, ino = self.run_one("a line following robot")
        self.assertIn("const int IN1 = ", ino)                # the wheels' motor driver
        self.assertIn("if (digitalRead(LINE)) drive(", ino)
        self.assertNotIn("SENSOR_ADDR", ino)                 # not read as an I2C board

    def test_a_wind_gauge_counts_its_cups(self):
        d, ino = self.run_one("a garden weather station with wind speed")
        self.assertIn("float windKmh = moving ?", ino)
        self.assertIn("const float WHEEL_MM = 377;", ino)
        # the cups it counts are drawn: a rotor on a 608 bearing over a base with the hall sensor's pocket
        msgs = " ".join(c.message for c in d.checks)
        self.assertIn("printed cup rotor", msgs)
        self.assertIn("printed anemometer base", msgs)

    def test_a_crossing_drops_its_barrier_for_a_train(self):
        _, ino = self.run_one("a model railway crossing with flashing lights and a barrier")
        self.assertIn("moveSERVO(0, down ? DOWN_DEG : UP_DEG); crossing = down;", ino)
        self.assertIn("leds.fill(leds.Color(255, 0, 0));", ino)

    def test_a_magic_8_ball_answers_a_shake(self):
        _, ino = self.run_one("a magic 8 ball")
        self.assertIn("oled.println(ANSWERS[pick]);", ino)

    def test_a_mailbox_beeps_when_mail_arrives(self):
        _, ino = self.run_one("a smart mailbox that tells me when mail arrives")
        self.assertIn('Serial.println("mail arrived");', ino)
        self.assertNotIn("OPEN_ALARM_MS", ino)

    def test_a_step_counter_counts_jolts(self):
        _, ino = self.run_one("a wearable step counter")
        self.assertIn("steps++;", ino)
        self.assertIn("delay(20);", ino)

    def test_a_bluetooth_car_drives_from_a_phone_and_stops_when_it_goes_quiet(self):
        _, ino = self.run_one("a bluetooth controlled RC car")
        self.assertIn("SerialBT.begin(", ino)
        self.assertIn('if (!c.startsWith(BT_TOKEN + " "))', ino)      # pairing alone does not let anyone drive it
        self.assertNotIn("if (SerialBT.available()) command(", ino)
        self.assertIn('if (name == "DRIVE")', ino)
        self.assertIn("drive(0, 0); lastDrive = 0;", ino)
        self.assertNotIn("drive(180, 180);", ino)


if __name__ == "__main__":
    unittest.main()
