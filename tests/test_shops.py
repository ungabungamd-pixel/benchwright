"""One cart (rules/shops.json): a part that passes at Amazon is bought there unless another shop saves more than $10
on it, or Amazon's delivery is more than two weeks away."""
import unittest

from benchwright.picker import Listing
from benchwright.picker import pick as P

READ = "2026-12-01T18:59:22Z"


def amazon(price, delivery="FREE delivery Sunday, December 6 on orders shipped by Amazon over $35"):
    return Listing(shop="Amazon", url=f"https://www.amazon.com/dp/A{price}", title="part", price_usd=price,
                   shipping_usd=0.0, in_stock=True, fields={"Delivery": delivery}, read_at=READ)


def shop(price):
    return Listing(shop="Small Store (Shop)", url=f"https://store.test/{price}", title="part", price_usd=price,
                   in_stock=True, read_at=READ)


def ranked(*listings):
    items = sorted([(L, {}, []) for L in listings], key=lambda it: it[0].price_usd)
    return P.prefer_one_cart(items, lambda it: it[0].price_usd)


class LeadTime(unittest.TestCase):
    def test_reads_the_delivery_date(self):
        self.assertEqual(P.lead_days(amazon(5)), 5)
        self.assertEqual(P.lead_days(amazon(5, "FREE delivery December 17 - 24. Details Or fastest delivery "
                                                "December 15 - 17")), 23)
        self.assertEqual(P.lead_days(amazon(5, "FREE delivery Tuesday, January 5")), 35)    # into the next year
        self.assertIsNone(P.lead_days(amazon(5, "")))


class OneCart(unittest.TestCase):
    def test_amazon_wins_a_small_difference(self):
        out, why = ranked(shop(2.0), amazon(9.0))
        self.assertEqual(out[0][0].shop, "Amazon")
        self.assertIn("for one cart", why)

    def test_a_saving_over_ten_dollars_goes_elsewhere(self):
        out, why = ranked(shop(20.0), amazon(31.0))
        self.assertEqual(out[0][0].shop, "Small Store (Shop)")
        self.assertIn("$11.00 less", why)

    def test_a_long_lead_time_goes_elsewhere(self):
        out, why = ranked(shop(8.0), amazon(9.0, "FREE delivery Tuesday, December 29. Details"))
        self.assertEqual(out[0][0].shop, "Small Store (Shop)")
        self.assertIn("28 days", why)

    def test_out_of_stock_at_amazon_is_not_preferred(self):
        a = amazon(9.0)
        a.in_stock = False
        out, _ = ranked(shop(8.0), a)
        self.assertEqual(out[0][0].shop, "Small Store (Shop)")

    def test_cheaper_at_amazon_needs_no_note(self):
        out, why = ranked(amazon(4.0), shop(8.0))
        self.assertEqual((out[0][0].shop, why), ("Amazon", ""))


class Recorded(unittest.TestCase):
    """A replay buys where its recorded run did: the shop rules saved with the recording, none for an older one."""

    def picker(self, saved: dict | None):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from benchwright.design.general.pipeline import make_picker
        d = Path(tempfile.mkdtemp())
        (d / "cassette.jsonl").write_text("", encoding="utf-8")
        (d / "lookups.jsonl").write_text("", encoding="utf-8")
        if saved is not None:
            (d / "shops.json").write_text(json.dumps(saved), encoding="utf-8")
        return make_picker(d / "out", SimpleNamespace(mode="replay", cassette=d / "cassette.jsonl"), False, None)

    def test_older_recording_has_no_preference(self):
        out, why = P.prefer_one_cart(sorted([(shop(2.0), {}, []), (amazon(9.0), {}, [])],
                                            key=lambda it: it[0].price_usd),
                                     lambda it: it[0].price_usd, self.picker(None).shops)
        self.assertEqual((out[0][0].shop, why), ("Small Store (Shop)", ""))

    def test_recording_keeps_its_own_rules(self):
        self.assertEqual(self.picker({"prefer": "Amazon", "switch_saving_usd": 3, "long_lead_days": 14}).shops
                         ["switch_saving_usd"], 3)

    def test_a_live_run_saves_the_rules_it_used(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from benchwright.design.general.pipeline import make_picker
        out = Path(tempfile.mkdtemp()) / "run"
        make_picker(out, SimpleNamespace(mode="live"), True, None)
        self.assertEqual(json.loads((out / "shops.json").read_text(encoding="utf-8")), P.shop_rules())


if __name__ == "__main__":
    unittest.main()
