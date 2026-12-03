"""A camera to look through on an ESP32-CAM that runs the build streams its picture (MJPEG on port 81, the page on
port 80), every request carrying the token; the board's camera pins are left to the camera."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


def _viewing_ready():
    from benchwright.design.general import select
    return hasattr(select, "size_viewing_camera")


@unittest.skipUnless(HAVE_CAD and _viewing_ready(), "needs the CAD extra and the viewing-camera sizer")
class Stream(unittest.TestCase):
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

    def test_a_pet_camera_streams_behind_a_token(self):
        ino = self.run_one("a pet camera I can watch from my phone")
        self.assertIn("#include <esp_camera.h>", ino)
        self.assertIn('httpd_resp_set_type(req, "multipart/x-mixed-replace;boundary=" BOUNDARY);', ino)
        self.assertIn("cfg.server_port = 81;", ino)
        self.assertIn("if (!tokenOk(req)) return refuse(req);", ino)
        self.assertNotIn("WebServer.h", ino)                    # one server on port 80, not two
        self.assertNotIn("Wire.begin();", ino)                   # GPIO 21/22 are the camera's on this board
        self.assertEqual(ino.count("const char* SSID"), 1)       # the stream's WiFi, not a second uploader's
        self.assertEqual(ino.count("const char* PASS"), 1)
        self.assertNotIn("HTTPClient", ino)

    def test_a_camera_doorbell_rings_and_streams(self):
        ino = self.run_one("a smart doorbell with a camera")
        self.assertIn("streamHandler", ino)
        self.assertIn("delay(RING_MS);", ino)                    # a press rings, it does not latch the buzzer on
        self.assertIn('httpd_uri_t cmd = {"/cmd", HTTP_GET, cmdHandler, NULL};', ino)


if __name__ == "__main__":
    unittest.main()
