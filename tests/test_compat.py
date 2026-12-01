"""Parts that fit each other (rules/compat.json): a battery whose plug does not match the speed controller is bought
again to fit; with no fitting battery an adapter joins the two; an unstated plug is reported, never assumed.
Offline: the shops are stubs."""
import os
import tempfile
import unittest
from pathlib import Path

from benchwright.design.general import compat
from benchwright.design.general.select import Ctx
from benchwright.picker.cache import Cache
from benchwright.picker.model import Listing, Req, ReqSet
from benchwright.picker.pick import Picker


def L(title, price, shop="Shop A", fields=None):
    return Listing(shop=shop, url=f"https://{shop.replace(' ', '').lower()}/{abs(hash(title)) % 10**8}",
                   title=title, price_usd=price, in_stock=True, fields=fields or {}).to_dict()


class Stub:
    name = "Stub"

    def __init__(self, results):
        self.results = results

    def search(self, q):
        return list(self.results)


class Ledger:
    def __init__(self):
        self.events = []

    def emit(self, kind, **kw):
        self.events.append((kind, kw))


class Design:
    def __init__(self):
        self.checks = []

    def check(self, cid, ok, msg, cat, severity="error"):
        self.checks.append((cid, ok, msg, severity))


BATTERY = ReqSet("flight battery", "4s lipo", [Req("cells_max", "==", 4), Req("connector", "has_any",
                                                                              ["xt60", "xt90", "ec5"])])
ESC = ReqSet("speed controller", "4in1 esc", [Req("current_a", ">=", 40)])


class Fit(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("BENCHWRIGHT_CACHE")
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("BENCHWRIGHT_CACHE", None)
        else:
            os.environ["BENCHWRIGHT_CACHE"] = self._old

    def ctx(self, results):
        c = Ctx(None, Ledger(), Design())
        c.picker = Picker([Stub(results)], Cache(Path(tempfile.mkdtemp()), "live"))
        return c

    def slots(self, c, picks):
        return [{"role": r, "pk": p, "set": (lambda new, r=r: picks.__setitem__(r, new)),
                 "add": (lambda p: picks.__setitem__("adapter", p))} for r, p in list(picks.items())]

    def test_battery_bought_again_to_fit_the_plug(self):
        c = self.ctx([L("4S 5000mAh 100C Lipo Battery EC5", 50), L("4S 5000mAh 100C Lipo Battery XT60", 60),
                      L("60A 4in1 ESC 3-6S XT60 lead", 45)])
        picks = {"flight battery": c.buy({}, BATTERY), "speed controller": c.buy({}, ESC)}
        self.assertIn("EC5", picks["flight battery"].listing["title"])
        res = compat.fit(c, self.slots(c, picks))
        lead = next(r for r in res if r["rule"] == "battery-lead")
        self.assertEqual(lead["status"], "fits")
        self.assertIn("XT60", picks["flight battery"].listing["title"])
        self.assertIn("bought again", lead["note"])

    def test_adapter_when_no_battery_fits(self):
        c = self.ctx([L("4S 5000mAh 100C Lipo Battery EC5", 50), L("60A 4in1 ESC 3-6S XT60 lead", 45),
                      L("EC5 Female to XT60 Male Adapter Cable", 6)])
        picks = {"flight battery": c.buy({}, BATTERY), "speed controller": c.buy({}, ESC)}
        res = compat.fit(c, self.slots(c, picks))
        lead = next(r for r in res if r["rule"] == "battery-lead")
        self.assertEqual(lead["status"], "fits")
        self.assertIn("Adapter", picks["adapter"].listing["title"])
        # checked again, the adapter is what joins them
        again = next(r for r in compat.fit(c, self.slots(c, picks)) if r["rule"] == "battery-lead")
        self.assertIn("through", again["note"])

    def test_unstated_plug_is_reported_not_assumed(self):
        c = self.ctx([L("4S 5000mAh 100C Lipo Battery EC5", 50), L("60A 4in1 ESC 3-6S", 45)])
        picks = {"flight battery": c.buy({}, BATTERY), "speed controller": c.buy({}, ESC)}
        lead = next(r for r in compat.fit(c, self.slots(c, picks)) if r["rule"] == "battery-lead")
        self.assertEqual(lead["status"], "not shown")
        self.assertIn("speed controller", lead["note"])

    def test_a_board_for_two_stacks_fits_either(self):
        fc = ReqSet("flight controller", "f405", [Req("mount_mm", "in", [20.0, 30.5])])
        esc = ReqSet("speed controller", "4in1 esc", [Req("current_a", ">=", 40)])
        c = self.ctx([L("20x20mm / 30.5x30.5mm F405 Flight Controller 2-6S", 30),
                      L("60A 4in1 ESC 3-6S 30.5x30.5mm XT60", 45)])
        picks = {"flight controller": c.buy({}, fc), "speed controller": c.buy({}, esc)}
        stack = next(r for r in compat.fit(c, self.slots(c, picks)) if r["rule"] == "stack")
        self.assertEqual(stack["status"], "fits")
        self.assertNotIn("note", stack)                       # no re-pick needed
        self.assertEqual(sorted(stack["a_values"]), [20.0, 30.5])

    def test_a_frame_must_state_what_it_carries(self):
        from benchwright.design.general.lift import Lift
        c = self.ctx([L("Brand A 10 inch FPV frame kit", 40, fields={"Description": "Weight: 300g"}),
                      L("Brand B 10 inch long range frame kit", 70,
                        fields={"Description": "Weight: 350g. Max payload: 1.5kg"}),
                      L("Brand C 10 inch long range frame kit", 90,
                        fields={"Description": "Weight: 400g. Max payload: 3kg"})])
        lift = Lift(c, {"name": "lift", "parts": [], "numbers": {}})
        pk = lift.pick_frame(10, 1900, None)
        self.assertIn("Brand C", pk.listing["title"])          # A states nothing; B's payload is too small
        why = {s["title"][:7]: s["failed"] for s in pk.screened}
        self.assertTrue(any("states what it can carry" in f for f in why["Brand A"]))
        self.assertTrue(any("payload" in f for f in why["Brand B"]))

    def test_battery_bought_again_to_fit_the_frame(self):
        bat = ReqSet("flight battery", "4s lipo", [Req("cells_max", "==", 4), Req("capacity_mah", ">=", 6000)])
        frame = ReqSet("frame", "10 inch frame", [Req("max_prop_in", ">=", 10)])
        c = self.ctx([L("4S 9000mAh 100C Lipo Battery XT60", 80), L("4S 7000mAh 100C Lipo Battery XT60", 95),
                      L("10 inch long range frame", 60, fields={"Description": "Battery: 6S 2000-8000mAh"}),
                      L("10 inch freestyle frame", 50, fields={"Description": "Weight: 300g"})])
        picks = {"flight battery": c.buy({}, bat), "frame": c.buy({}, frame)}
        self.assertIn("9000", picks["flight battery"].listing["title"])
        picks["frame"] = c.buy({}, ReqSet("frame", "10 inch long range frame",
                                          [Req("battery_max_mah", ">=", 1)]))
        res = next(r for r in compat.fit(c, self.slots(c, picks)) if r["rule"] == "battery-in-frame")
        self.assertEqual(res["status"], "fits")
        self.assertIn("7000", picks["flight battery"].listing["title"])

    def test_a_frame_that_states_no_battery_size_has_nothing_to_fit(self):
        bat = ReqSet("flight battery", "4s lipo", [Req("capacity_mah", ">=", 6000)])
        c = self.ctx([L("4S 9000mAh 100C Lipo Battery XT60", 80), L("10 inch frame", 50)])
        picks = {"flight battery": c.buy({}, bat), "frame": c.buy({}, ReqSet("frame", "10 inch frame", []))}
        self.assertFalse(any(r["rule"] == "battery-in-frame" for r in compat.fit(c, self.slots(c, picks))))

    def test_a_motor_variant_is_the_one_its_checks_passed_on(self):
        from benchwright.design.general.lift import chosen_variant
        from benchwright.picker.model import Pick
        from benchwright.picker.pick import proven
        pk = Pick(role="motor", reqset={}, listing={"title": "D4260 600KV 800KV motor"}, qty=4,
                  proof=[{"key": "kv", "num": 600.0, "value": "choose the 600 option", "ok": True},
                         {"key": "thrust", "ok": True, "variant": 800.0}],
                  notes=["kv: choose the 600 option"])
        chosen_variant(pk)
        self.assertEqual(proven(pk, "kv"), 800.0)
        self.assertEqual(pk.notes, ["kv: choose the 800 option"])

    def test_relations(self):
        self.assertTrue(compat.relate("share", ["xt60"], ["XT60", "ec5"]))
        self.assertTrue(compat.relate("share", [30.5], [30.5, 20.0]))
        self.assertFalse(compat.relate("share", [20.0], [30.5]))
        self.assertTrue(compat.relate("le", [4], [6]))
        self.assertFalse(compat.relate("le", [6], [4]))
        self.assertTrue(compat.relate("ge", [2.0], [1.5]))
        self.assertTrue(compat.relate("within", [12.0], [7.0, 24.0]))
        self.assertFalse(compat.relate("within", [5.0], [7.0, 24.0]))


if __name__ == "__main__":
    unittest.main()
