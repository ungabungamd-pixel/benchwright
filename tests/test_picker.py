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


class FrameCapacity(Isolated):
    CASES = [("Max takeoff weight: 3kg. Recommended battery: 6S 3000-5000mAh", {"max_takeoff_g": 3000,
                                                                             "battery_max_mah": 5000}),
             ("it maintains stability even under a payload of 3 kg", {"max_payload_g": 3000}),
             ("load capacity: up to 2kg", {"max_payload_g": 2000}),
             ("it's really designed to handle ~325g AUW", {"max_takeoff_g": 325}),
             ("Battery: 4S 1500mAh - 6S 1150mAh", {"battery_max_mah": 1500}),
             ("Battery recommendation (not included): 6S 5600mAh to 8000mAh", {"battery_max_mah": 8000}),
             ("top plate accommodates a 6S 8000mAh battery", {"battery_max_mah": 8000}),
             ("Recommended takeoff weight: 1500-3000g", {"max_takeoff_g": 3000}),
             ("2x battery straps 20x250mm", {}),
             ("Recommended battery: 6S 18650 Li-ion pack", {})]          # a cell size, not a capacity

    def test_what_a_frame_says_it_carries(self):
        for desc, want in self.CASES:
            sp = X.read(Listing(shop="", url="", title="frame", fields={"Description": desc}))
            got = {k: max(X.number(sp[k])) for k in ("max_takeoff_g", "max_payload_g", "battery_max_mah") if k in sp}
            self.assertEqual(got, {k: float(v) for k, v in want.items()}, desc)

    def test_frame_weight_and_size_forms(self):
        sp = X.read(Listing(shop="", url="", title="HGLRC Rekon10 PRO V2 10-inch long-range Frame",
                            fields={"Description": "Frame Weight (Only):** 567g ±5g"}))
        self.assertEqual(sp["max_prop_in"].v, 10.0)
        self.assertEqual(sp["mass_g"].v, 567.0)
        sp = X.read(Listing(shop="", url="", title="L10 frame", fields={"Description": "Weight: 345±5 grams"}))
        self.assertEqual(sp["mass_g"].v, 345.0)

    def test_same_product_is_the_same_kind(self):
        from benchwright.picker.pick import model_words, same_product
        frame = Listing(shop="A", url="a", title="DarwinFPV X10 Long Range FPV Drone Frame")
        self.assertEqual(model_words(frame), ["DarwinFPV", "X10"])
        self.assertTrue(same_product(frame, Listing(shop="B", url="b", title="DarwinFPV FPV X10 Frame Folding Kit")))
        self.assertFalse(same_product(frame, Listing(shop="C", url="c",
                                                     title="DarwinFPV X10 Large Load and Long Range 10\" FPV Drone")))

    def test_same_product_needs_the_same_model_number(self):
        from benchwright.picker.pick import same_product
        e625 = Listing(shop="A", url="a", title="ISDT E625 Smart Charger 6S")
        # a different model of the same maker never lends its specs
        self.assertFalse(same_product(e625, Listing(shop="B", url="b", title="ISDT Q6 Retro LiHV Charger 6 cells")))
        self.assertTrue(same_product(e625, Listing(shop="C", url="c", title="ISDT E625 6 Ports 1S LiHV Charger Board")))
        # ratings many products share do not name a product
        esc = Listing(shop="A", url="a", title="4 In 1 Brushless ESC 3-6S 30.5X30.5 M4 BLHELI_S Dshot600")
        self.assertFalse(same_product(esc, Listing(shop="B", url="b",
                                                   title="Skystars KO50A 4in1 ESC 3-6S BLHELI_S Dshot600 30.5x30.5")))

    def test_inch_wood_screw_sizes(self):
        sp = X.read(Listing(shop="", url="", title='#8 x 2-1/2" Wood Screws Flat Head, 100 pcs'))
        self.assertEqual((sp["wood_gauge"].v, sp["length_mm"].v), (8.0, 63.5))
        sp = X.read(Listing(shop="", url="", title="#10 x 3/4 inch screws"))
        self.assertEqual(sp["length_mm"].v, 19.0)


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

    def test_alternates_and_rank(self):
        """The next cheapest passing listings come back for a block that closes its design once per candidate; a
        block's own rank (the whole cost of a part with what it needs) orders the choice."""
        res = [L("SEQURE 65A 4in1 ESC 2-6S 30.5x30.5mm", 39.99, "Shop B"),
               L("Tekko32 50A 4in1 ESC 3-6S 30.5X30.5mm", 44.00, "Shop E"),
               L("Brand Z 55A 4in1 ESC 3-6S 30.5x30.5mm", 49.00, "Shop F")]
        d = Path(tempfile.mkdtemp())
        pk = Picker([Stub("Stub", res)], Cache(d, "live")).pick(ESC, alternates=2)
        self.assertEqual([a.listing["shop"] for a in pk.alternates], ["Shop E", "Shop F"])
        self.assertTrue(all(a.status == "verified" and a.stated for a in pk.alternates))
        pk = Picker([Stub("Stub", res)], Cache(d, "live")).pick(
            ESC, rank=lambda L_, specs: L_.price_usd + (20 if "SEQURE" in L_.title else 0))
        self.assertIn("Tekko32", pk.listing["title"])

    def test_a_chip_name_is_not_a_product(self):
        """Many products are built on one chip: a single WS2812B LED and a 180-pixel WS2812B strip are not the same
        product, so the strip's pixel count never proves the single LED's."""
        from benchwright.picker.model import Listing as Li
        from benchwright.picker.pick import same_product
        self.assertFalse(same_product(Li(shop="", url="", title="Individual RGB LEDs - WS2812B", brand="Keebio"),
                                      Li(shop="", url="", title="FCOB WS2812B RGB Addressable LED Strip 180pixels",
                                         brand="BTF-LIGHTING")))
        self.assertTrue(same_product(Li(shop="", url="", title="iFlight XING2 2207 1750KV Motor"),
                                     Li(shop="", url="", title="XING2 2207 1750KV FPV Motor iFlight")))

    def test_a_listing_sold_by_the_metre_is_ordered_by_length(self):
        """A belt 'sold by the METER' is 1 m per unit, whatever length its description uses as an example: a 1.4 m
        loop needs 2 units, and the pick says so in its quantity and its length."""
        desc = ("Full radius profile G series 2mm pitch x 6mm wide timing belt is open ended and sold by the METER so "
                "you only need to buy what you need. Order quantity 2 and receive ONE PIECE 2 METERs long. "
                "Specifications: 2mm pitch, 6mm wide, GT2 compatible, 2000 mm.")
        belt = ReqSet("belt", "gt2 timing belt 6mm", [Req("width_mm", "==", 6, "mm"),
                                                      Req("length_mm", ">=", 1400, "mm")], qty=1)
        res = [L("G series 2mm pitch x 6mm wide Timing Belt (sold per METER)", 6.50, "SeeMeCNC",
                 fields={"Description": desc})]
        pk = Picker([Stub("Stub", res)], Cache(Path(tempfile.mkdtemp()), "live")).pick(belt)
        self.assertEqual(pk.packs, 2)
        self.assertAlmostEqual(pk.total, 13.0)
        self.assertEqual(pk.stated["length_mm"]["v"], 2000.0)
        # a belt sold as a closed loop, or a 5 m roll, is one piece
        from benchwright.picker.pick import sold_by_length_mm
        self.assertIsNone(sold_by_length_mm(Listing(shop="", url="", title="GT2 6mm Closed Loop Timing Belt 1500mm")))
        self.assertIsNone(sold_by_length_mm(Listing(shop="", url="", title="GT2 Timing Belt 6mm 5 Meters Roll")))
        self.assertEqual(sold_by_length_mm(Listing(shop="", url="", title="Silicone wire 18AWG (sold per foot)"))[0],
                         304.8)
        # said only in the description: the price may be for a cut or a sample variant, so it states no length
        rail = ReqSet("rail", "v-slot", [Req("length_mm", ">=", 700, "mm")], qty=1)
        res = [L("Silver V-Slot 40 x 40mm (20 Series )", 1.00, "RM components",
                 fields={"Description": "4040 V-Slot 20 Series Aluminum Profile (Price per meter)"})]
        pk = Picker([Stub("Stub", res)], Cache(Path(tempfile.mkdtemp()), "live")).pick(rail)
        self.assertIsNone(pk.listing)

    def test_a_package_size_is_not_the_part_size(self):
        """A pack's 'Item dimensions' and any 'Package Dimensions' are the box it ships in: an enclosure drawn round
        them came out 272 mm wide for a pen plotter. A size that names one board stays."""
        R = lambda t, f: X.read(Listing(shop="", url="", title=t, fields=f))
        self.assertNotIn("dims_mm", R("5-Pack A4988 Stepper Motor Driver Module with Heat Sink",
                                      {"Overview: Item dimensions L x W x H": "3.7 x 3 x 1.1 inches"}))
        self.assertNotIn("dims_mm", R("10 Pack DC Power Jack Panel Mount Connector",
                                      {"Product information: Package Dimensions": "5.79 x 4.02 x 0.47 inches"}))
        self.assertEqual(R("5-Pack A4988 Driver", {"Description": "Board size: 20 x 15 mm"})["dims_mm"].v,
                         [20.0, 15.0, None])
        self.assertEqual(R("5-Pack A4988 Driver", {})["pack_qty"].v, 5.0)

    def test_the_option_sold_decides_the_variant(self):
        """A shop's variant page lists every size but sells one: the option it sells is the capacity bought, and a
        spec listed once per size (the weight) follows it."""
        from benchwright.picker import extract as X
        from benchwright.picker.model import Listing as Li
        desc = ("1550mAh Rated Capacity: 1550mAh Weight: 250g. 3300mAh Rated Capacity: 3300mAh Weight: 514g. "
                "8000mAh Rated Capacity: 8000mAh Weight: 1174g.")
        sold = X.read(Li(shop="s", url="u", title="HGLRC 6S 1550mAh 180C / 3300mAh 85C / 8000mAh 85C LiPo",
                         fields={"Description": desc, "Option: Color": "6s 8000mah 85c"}))
        self.assertEqual((sold["capacity_mah"].v, sold["mass_g"].v), (8000.0, 1174.0))

    def test_a_variant_chosen_by_one_requirement_sets_the_others(self):
        from benchwright.picker.pick import proven
        rs = ReqSet("flight battery", "6s lipo", [Req("capacity_mah", "between", [3000, 4000]),
                                                   Req("mass_g", ">=", 1)])
        d = Path(tempfile.mkdtemp())
        pk = Picker([Stub("Stub", [L("6S 1550mAh / 3300mAh / 8000mAh LiPo", 60.0,
                                     fields={"Description": "1550mAh Weight: 250g. 3300mAh Weight: 514g. 8000mAh Weight: 1174g."})])],
                    Cache(d, "live")).pick(rs)
        self.assertEqual(proven(pk, "capacity_mah"), 3300.0)
        self.assertEqual(proven(pk, "mass_g"), 514.0)

    def test_a_value_the_check_reads_must_be_stated(self):
        rs = ReqSet("speed controller", "esc", [Req("current_a", "stated", None)])
        d = Path(tempfile.mkdtemp())
        pk = Picker([Stub("Stub", [L("ESC 4in1 2-6S", 20.0), L("ESC 4in1 45A 2-6S", 30.0)])], Cache(d, "live")).pick(rs)
        self.assertIn("45A", pk.listing["title"])

    def test_packs_cover_the_quantity(self):
        rs = ReqSet("motor", "motor", [Req("kv", "between", [1700, 1800])], qty=4)
        d = Path(tempfile.mkdtemp())
        pk = Picker([Stub("Stub", [L("4pcs iFlight XING2 2207 1750KV", 110.99), L("XING2 2207 1750KV", 29.99)])],
                    Cache(d, "live")).pick(rs)
        self.assertEqual(pk.packs, 1)
        self.assertAlmostEqual(pk.total, 110.99)


class FpvSpecs(unittest.TestCase):
    """A propeller set of both rotations counts every propeller; an FPV camera's width and a frame's camera mount
    are read so the camera is checked against the frame."""

    def read(self, title, desc=""):
        return X.read(Listing(shop="", url="", title=title, fields={"Description": desc} if desc else {}))

    def test_propeller_sets(self):
        self.assertEqual(self.read("HQ Durable Prop T5X3 Grey (2CW+2CCW) Poly Carbonate")["pack_qty"].v, 4)
        self.assertEqual(self.read("51433 tri-blade propeller 4 pairs")["pack_qty"].v, 8)

    def test_camera_width(self):
        self.assertEqual(self.read("Phoenix 2 Micro 19mm FPV camera")["camera_width_mm"].v, 19)
        self.assertEqual(self.read("FPV camera", "Micro (19mm) size, 1200TVL")["camera_width_mm"].v, 19)
        self.assertIsNone(self.read("Tiny Camera 1.45g Analog FPV Camera 1200TVL").get("camera_width_mm"))

    def test_frame_camera_mount(self):
        self.assertEqual(self.read("5 inch frame kit", "Camera Mounting Hole Spacing: 19mm-20mm\n")
                         ["camera_mount_mm"].v, 20)
        self.assertEqual(self.read("3 inch frame", "Camera mounting\nUp to 20x20mm")["camera_mount_mm"].v, 20)

    def test_vtx_power(self):
        self.assertEqual(self.read("Air VTX 5.8GHz 48CH 25mW Analog Video Transmitter")["tx_power_mw"].v, 25)

    def test_motor_with_several_kv_names_the_one_to_buy(self):
        from types import SimpleNamespace
        from benchwright.design.general.lift import chosen_variant
        pk = SimpleNamespace(proof=[{"key": "thrust", "variant": 700.0, "ok": True},
                                    {"key": "kv", "value": "500, 700, 1000", "num": 500.0, "ok": True}], notes=[])
        chosen_variant(pk)
        self.assertEqual(pk.proof[1]["num"], 700.0)
        self.assertEqual(pk.proof[1]["value"], "choose the 700 option")
        self.assertIn("kv: choose the 700 option", pk.notes)

    def test_switchable_power_is_a_setting_not_a_variant(self):
        from benchwright.picker.pick import evaluate
        L_ = Listing(shop="", url="u", title="FX3 5.8GHz 25mW/200mW/400mW/600mW Switchable Mini VTX")
        rs = ReqSet("video transmitter", "vtx", [Req("tx_power_mw", ">=", 200, "mW")])
        row = evaluate(rs, L_, X.read(L_), None)[0]
        self.assertTrue(row["ok"])
        self.assertFalse(row["chooses"])
        self.assertEqual(row["num"], 600)
        self.assertTrue(row["value"].startswith("up to 600"))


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
