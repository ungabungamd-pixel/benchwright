"""A board's compiler id and logic voltage follow the chip its listing names, not only its family's pinout: a Nano
R4 is a Renesas board, a Nano ESP32 runs 3.3 V logic, an UNO R4 WiFi is not an ATmega328P."""
import unittest

from benchwright.design.general.electrical import board_fqbn, logic_v


class Boards(unittest.TestCase):
    def test_compiler_id_by_chip(self):
        cases = [
            ("nano", "Arduino Nano R4 with Headers [ABX00143] - Compact Renesas RA4M1", "arduino:renesas_uno:nanor4"),
            ("nano", "Arduino Nano V3.0 ATmega328P Board", "arduino:avr:nano"),
            ("nano", "Arduino Nano Every with headers", "arduino:megaavr:nona4809"),
            ("nano", "Arduino Nano ESP32 with headers", "arduino:esp32:nano_nora"),
            ("uno", "UNO R3 Official Version ATMEGA16U2+MEGA328P Chip", "arduino:avr:uno"),
            ("uno", "Arduino UNO R4 WiFi [ABX00087]", "arduino:renesas_uno:unor4wifi"),
            ("uno", "Arduino UNO R4 Minima", "arduino:renesas_uno:minima"),
            ("pico", "Raspberry Pi Pico W", "rp2040:rp2040:rpipicow"),
            ("pico", "Raspberry Pi Pico", "rp2040:rp2040:rpipico"),
            ("esp32-devkit", "ESP32-DevKitC ESP32-WROOM-32", "esp32:esp32:esp32"),
        ]
        for bid, name, want in cases:
            with self.subTest(name):
                self.assertEqual(board_fqbn(bid, {"name": name}), want)

    def test_logic_voltage_by_chip(self):
        self.assertEqual(logic_v({"name": "Arduino Nano R4 Renesas RA4M1"}), 5.0)
        self.assertEqual(logic_v({"name": "Arduino Nano ESP32 with headers"}), 3.3)
        self.assertEqual(logic_v({"name": "Arduino Nano V3.0 ATmega328P"}), 5.0)


if __name__ == "__main__":
    unittest.main()
