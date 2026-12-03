"""A sensor board whose listing names no interface is wired by what it is: a microphone, gas or flame board gives an
analog output, a hall or reed switch a digital one; only a board that says nothing and is none of these falls back
to the family's I2C."""
import unittest

from benchwright.design.general.io import io_of


def sensor(name):
    return io_of({"name": name, "family": "sensor", "specs": {}})


class IoByName(unittest.TestCase):
    def test_analog_boards(self):
        for name in ("5PCS High Sensitivity Sound Microphone Sensor Detection Module",
                     "KY-037 Sound Sensor Module", "MQ-135 Air Quality Gas Sensor Module",
                     "Flame Sensor Module IR 760-1100nm", "Raindrop Sensor Module", "Photoresistor LDR Module"):
            with self.subTest(name):
                io = sensor(name)
                self.assertEqual((io["bus"], io["signals"]), ("analog", ["analog out"]))
        self.assertEqual(sensor("Dual Axis XY Joystick Module")["signals"], ["X", "Y"])

    def test_digital_boards(self):
        for name in ("A3144 Hall Effect Sensor Module", "Reed Switch Sensor Module", "TTP223 Touch Sensor Switch",
                     "IR Obstacle Avoidance Sensor Module", "Water Leak Sensor"):
            with self.subTest(name):
                io = sensor(name)
                self.assertEqual((io["bus"], io["signals"]), ("gpio", ["signal"]))

    def test_a_stated_bus_still_wins(self):
        io = io_of({"name": "Sound level meter board", "family": "sensor", "specs": {"interface": "I2C"}})
        self.assertEqual(io["bus"], "i2c")
        self.assertEqual(sensor("BMI160 6-axis IMU module")["bus"], "i2c")     # says nothing: the family's I2C


if __name__ == "__main__":
    unittest.main()
