"""The part picker: requirement checks, unstated specs, the deterministic choice, replay from the run log, and
proof from another listing of the same product. Offline: the sources are stubs."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from benchwright.picker import extract as X
from benchwright.picker.cache import Cache
from benchwright.picker.model import Listing, Req, ReqSet
from benchwright.picker.pick import Picker, check


def L(title, price, shop="Shop A", stock=True, url=None, fields=None, brand=""):
    return Listing(shop=shop, url=url or f"https://{shop.replace(' ', '').lower()}/{abs(hash(title)) % 10**8}",
                   title=title, price_usd=price, in_stock=stock, fields=fields or {}, brand=brand).to_dict()


class Stub:
    def __init__(self, name, results):
        self.name, self.results, self.calls = name, results, 0

    def search(self, q):
        self.calls += 1
        return [r for r in self.results]


ESC = ReqSet("speed controller", "4in1 esc", [Req("current_a", ">=", 40, "A"), Req("cells_max", ">=", 6),
                                              Req("mount_mm", "in", [30.5], "mm")], qty=1)


class Isolated(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("BENCHWRIGHT_CACHE")
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("BENCHWRIGHT_CACHE", None)
        else:
            os.environ["BENCHWRIGHT_CACHE"] = self._old


class Checks(Isolated):
    def test_pass_and_fail(self):
        sp = X.read(Listing(shop="", url="", title="SEQURE 65A 4in1 ESC 2-6S 30.5x30.5mm"))
        self.assertTrue(check(Req("current_a", ">=", 40), sp["current_a"])[0])
        self.assertFalse(check(Req("current_a", ">=", 80), sp["current_a"])[0])
        self.assertTrue(check(Req("mount_mm", "in", [30.5]), sp["mount_mm"])[0])

    def test_unstated_fails(self):
        sp = X.read(Listing(shop="", url="", title="45A 4in1 ESC 30.5x30.5"))
        ok, note = check(Req("cells_max", ">=", 6), sp.get("cells_max"))
        self.assertFalse(ok)
        self.assertEqual(note, "not stated")

    def test_variants_pass_with_a_choice(self):
        sp = X.read(Listing(shop="", url="", title="AE2207 V2 1750KV/ 1860KV/ 1960KV 4-6S Brushless Motor"))
        ok, note = check(Req("kv", "between", [1700, 1800]), sp["kv"])
        self.assertTrue(ok)
        self.assertIn("choose the 1750 option", note)

    def test_pack_choice_is_not_a_pack(self):
        self.assertIsNone(X.read(Listing(shop="", url="", title="1/4PCS M3115 900KV Motor")).get("pack_qty"))
        sp = X.read(Listing(shop="", url="", title="1/4PCS M3115 900KV Motor", fields={"Option": "4PCS"}))
        self.assertEqual(sp["pack_qty"].v, 4)

    def test_30x30_is_the_30_5_stack(self):
        sp = X.read(Listing(shop="", url="", title="F405 flight controller 30x30mm"))
        self.assertEqual(sp["mount_mm"].v, 30.5)


class Choice(Isolated):
    def _pick(self, results, mode="live", d=None):
        d = d or Path(tempfile.mkdtemp())
        src = Stub("Stub", results)
        return Picker([src], Cache(d, mode)).pick(ESC), src, d

    def test_cheapest_passing_in_stock(self):
        res = [L("SEQURE 65A 4in1 ESC 2-6S 30.5x30.5mm", 39.99, "Shop B"),
               L("Generic 45A 4in1 ESC 2-6S 30x30", 29.00, "Shop C", stock=False),
               L("Cheap 30A 4in1 ESC 2-6S 30.5x30.5", 15.00, "Shop D"),
               L("Tekko32 50A 4in1 ESC 3-6S 30.5X30.5mm", 44.00, "Shop E")]
        pk, _, _ = self._pick(res)
        self.assertEqual(pk.status, "verified")
        self.assertIn("SEQURE", pk.listing["title"])
        self.assertTrue(all(r["ok"] for r in pk.proof))
        self.assertTrue(any("30A" in s["title"] and not s["ok"] for s in pk.screened))

    def test_tie_break_is_deterministic(self):
        a = L("Brand X 50A 4in1 ESC 2-6S 30.5x30.5", 40.0, "Alpha", url="https://alpha/esc")
        b = L("Brand Y 50A 4in1 ESC 2-6S 30.5x30.5", 40.0, "Beta", url="https://beta/esc")
        first, _, _ = self._pick([a, b])
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()
        second, _, _ = self._pick([b, a])
        self.assertEqual(first.listing["url"], second.listing["url"])
        self.assertEqual(first.listing["shop"], "Alpha")

    def test_no_listing_is_generic_unverified(self):
        pk, _, _ = self._pick([L("20A ESC 2-4S", 9.0)])
        self.assertEqual(pk.status, "generic, unverified")
        self.assertIsNone(pk.listing)
        self.assertTrue(pk.notes and "failed" in pk.notes[0])

    def test_replay_gives_identical_output_without_the_network(self):
        res = [L("SEQURE 65A 4in1 ESC 2-6S 30.5x30.5mm", 39.99, "Shop B")]
        pk, src, d = self._pick(res)
        replay_src = Stub("Stub", [])
        pk2 = Picker([replay_src], Cache(d, "replay")).pick(ESC)
        self.assertEqual(replay_src.calls, 0)
        self.assertEqual(json.dumps(pk.to_dict(), sort_keys=True), json.dumps(pk2.to_dict(), sort_keys=True))

    def test_packs_cover_the_quantity(self):
        rs = ReqSet("motor", "motor", [Req("kv", "between", [1700, 1800])], qty=4)
        d = Path(tempfile.mkdtemp())
        pk = Picker([Stub("Stub", [L("4pcs iFlight XING2 2207 1750KV", 110.99), L("XING2 2207 1750KV", 29.99)])],
                    Cache(d, "live")).pick(rs)
        self.assertEqual(pk.packs, 1)
        self.assertAlmostEqual(pk.total, 110.99)


class SameProduct(Isolated):
    def test_missing_spec_proved_by_another_listing(self):
        rs = ReqSet("motor", "xing2 2207", [Req("kv", "between", [1700, 1800]),
                                            Req("resistance_ohm", "<=", 0.1, "ohm")])
        main = L("iFlight XING2 2207 1750KV FPV Motor", 29.99, "Amazon", brand="iFlight")
        other = L("iFlight XING2 2207 1750KV Motor", 34.99, "Maker store", brand="iFlight",
                  fields={"Description": "Interphase Resistance: 74.23mOhm"})
        d = Path(tempfile.mkdtemp())
        proof = Stub("Proof", [other])
        pk = Picker([Stub("Main", [main])], Cache(d, "live"), proof_source=proof).pick(rs)
        self.assertEqual(pk.status, "verified")
        row = next(r for r in pk.proof if r["key"] == "resistance_ohm")
        self.assertTrue(row["ok"])
        self.assertEqual(row["listing"], other["url"])


if __name__ == "__main__":
    unittest.main()
