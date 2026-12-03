"""A pulse oximeter reads heart rate and SpO2; a breathalyzer reads its MQ-3 as 'alcohol'; the words for both call
for a sensor."""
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


def _ready(quantity, listing):
    from benchwright.design.general import select
    d = json.loads((Path(__file__).parent / "fixtures" / "listings.json").read_text(encoding="utf-8"))
    return quantity in getattr(select, "MEASURES", {}) and any(listing in l["title"].lower() for l in d["listings"])


class Words(unittest.TestCase):
    def test_breath_and_pulse_words_call_for_a_sensor(self):
        from benchwright.design.general.blocks import triggered
        for text in ("a breathalyzer", "a breath tester for parties", "a heart rate monitor", "a pulse oximeter",
                     "an SpO2 meter"):
            self.assertIn("sensing", triggered(text), text)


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

    @unittest.skipUnless(_ready("heart_rate", "max30102"), "needs the heart-rate sizer and a MAX30102 listing")
    def test_a_pulse_oximeter_reads_bpm_and_spo2(self):
        ino = self.run_one("a pulse oximeter")
        self.assertIn("maxim_heart_rate_and_oxygen_saturation(irBuf, 100, redBuf", ino)
        self.assertIn("float bpm = finger && bpmok ? bpmi : 0;", ino)
        self.assertIn("uint16_t irBuf[100], redBuf[100];", ino)    # fits a 328P's RAM

    @unittest.skipUnless(_ready("alcohol", "mq-3"), "needs the alcohol sizer and an MQ-3 listing")
    def test_a_breathalyzer_reads_alcohol(self):
        ino = self.run_one("a breathalyzer")
        self.assertIn("float alcohol = analogRead(", ino)


if __name__ == "__main__":
    unittest.main()
