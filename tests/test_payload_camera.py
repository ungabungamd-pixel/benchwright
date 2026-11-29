import unittest

from benchwright.design.requirements import evidence


class PayloadCamera(unittest.TestCase):
    def test_carried_camera_is_not_an_fpv_ask(self):
        self.assertIsNone(evidence("I want a drone that carries a 300 g camera for 20 minutes, with GPS", "fpv_camera"))
        self.assertIsNone(evidence("a quad that lifts a GoPro camera", "fpv_camera"))

    def test_real_camera_asks_still_count(self):
        self.assertIsNotNone(evidence("a drone with an HD FPV camera", "fpv_camera"))
        self.assertIsNotNone(evidence("carries a 300 g camera and streams video back", "fpv_camera"))
        self.assertIsNotNone(evidence("a camera drone for filming", "fpv_camera"))


if __name__ == "__main__":
    unittest.main()
