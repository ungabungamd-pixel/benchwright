"""An RFID or NFC reader is a card-reader block: the sizer buys an RC522 on SPI with its reset pin, and the firmware
prints each card's ID, opens the build's lock for a known one, and writes every card shown to the memory card's log."""
import os
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


class Triggers(unittest.TestCase):
    def test_card_words_call_for_a_reader(self):
        from benchwright.design.general.blocks import BLOCKS
        import re
        trig = BLOCKS["card_reader"]["trigger"]
        for text in ("an RFID door lock", "an NFC tag reader", "a key card entry", "a key fob unlock",
                     "MIFARE card scanner"):
            self.assertRegex(text.lower(), trig, text)
        self.assertIsNone(re.search(trig, "a cardboard box for my cards"))

    def test_an_rc522_listing_is_an_rfid_product(self):
        from benchwright.picker import extract
        import re
        self.assertTrue(re.search(extract.PRODUCT["rfid"], "rc522 rfid reader module 13.56mhz"))
        self.assertTrue(re.search(extract.PRODUCT["rfid"], "pn532 nfc module"))


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class CardReader(unittest.TestCase):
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

    def test_a_door_lock_opens_for_a_known_card(self):
        d, ino = self.run_one("an RFID door lock")
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        pins = d.numbers["firmware_pins"]
        self.assertEqual((pins["used"], pins["unused"]), (pins["rows"], []))
        self.assertIn("#include <MFRC522.h>", ino)
        self.assertRegex(ino, r"MFRC522 reader\(\w+, \w+\);")
        self.assertIn("void unlock() { moveSERVO(0, 0);", ino)
        self.assertIn("if (known) unlock();", ino)

    def test_a_card_log_writes_each_card(self):
        d, ino = self.run_one("a key card reader that logs who came in")
        self.assertTrue(d.numbers["verification"]["verified"], [c.message for c in d.failed])
        self.assertIn('f.println("time,card,known")', ino)
        self.assertIn("logCard(id, known);", ino)


if __name__ == "__main__":
    unittest.main()
