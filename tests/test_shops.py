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


class CartShops(unittest.TestCase):
    """A shop the build already buys from counts as preferred too, so its next part adds no shipping of its own."""

    def test_a_shop_already_in_the_cart_wins_a_small_difference(self):
        other = Listing(shop="Other Store (Shop)", url="https://other.test/1", title="part", price_usd=5.0,
                        in_stock=True, read_at=READ)
        items = sorted([(other, {}, []), (shop(9.0), {}, [])], key=lambda it: it[0].price_usd)
        out, why = P.prefer_one_cart(items, lambda it: it[0].price_usd, P.shop_rules(), ["Small Store (Shop)"])
        self.assertEqual(out[0][0].shop, "Small Store (Shop)")
        self.assertIn("already in this build's cart", why)

    def test_a_recording_without_the_rule_keeps_its_choice(self):
        other = Listing(shop="Other Store (Shop)", url="https://other.test/1", title="part", price_usd=5.0,
                        in_stock=True, read_at=READ)
        items = sorted([(other, {}, []), (shop(9.0), {}, [])], key=lambda it: it[0].price_usd)
        out, _ = P.prefer_one_cart(items, lambda it: it[0].price_usd, {"prefer": "Amazon", "switch_saving_usd": 10,
                                                                     "long_lead_days": 14}, ["Small Store (Shop)"])
        self.assertEqual(out[0][0].shop, "Other Store (Shop)")


class Abroad(unittest.TestCase):
    """A shop in another country is used only when no shop in the buyer's country passes."""

    def item(self, url, seller_url=""):
        return (Listing(shop="S", url=url, title="part", price_usd=1.0), {"seller_url": seller_url}, [])

    def test_country_from_the_address(self):
        self.assertEqual(P.shop_country(self.item("https://www.fpvfaster.com.au/products/t8l")), "Australia")
        self.assertEqual(P.shop_country(self.item("https://robofusion.ca/products/fc")), "Canada")
        self.assertEqual(P.shop_country(self.item("https://shop.example.co.uk/p")), "the United Kingdom")
        self.assertIsNone(P.shop_country(self.item("https://www.amazon.com/dp/B0")))
        self.assertIsNone(P.shop_country(self.item("https://speedyfpv.com/products/x")))

    def test_a_recording_without_the_rule_names_no_country(self):
        self.assertIsNone(P.shop_country(self.item("https://www.fpvfaster.com.au/p"), {"prefer": "Amazon"}))

    def test_a_cheaper_shop_abroad_ranks_after_a_home_shop(self):
        from benchwright.picker.cache import Cache
        from benchwright.picker.model import Req, ReqSet
        import os
        import tempfile
        os.environ["BENCHWRIGHT_CACHE"] = tempfile.mkdtemp()

        class Src:
            name = "shop"

            def search(self, q):
                return [Listing(shop="Far Store (Shop)", url="https://far.com.au/p/1", title="ELRS receiver",
                                price_usd=5.0, in_stock=True).to_dict(),
                        Listing(shop="Near Store (Shop)", url="https://near.com/p/1", title="ELRS receiver",
                                price_usd=12.0, in_stock=True).to_dict()]

        picker = P.Picker([Src()], Cache(tempfile.mkdtemp(), "live"), shops=P.shop_rules())
        pk = picker.pick(ReqSet("radio receiver", "elrs receiver", [Req("protocol", "has_any", ["elrs"])], qty=1))
        self.assertEqual(pk.listing["shop"], "Near Store (Shop)")


class Recorded(unittest.TestCase):
    """A replay buys where its recorded run did: the shop rules saved with the recording, none for an older one."""

    def picker(self, saved: dict | None):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from benchwright.design.general.shopping import make_picker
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
        from benchwright.design.general.shopping import make_picker
        out = Path(tempfile.mkdtemp()) / "run"
        make_picker(out, SimpleNamespace(mode="live"), True, None)
        self.assertEqual(json.loads((out / "shops.json").read_text(encoding="utf-8")), P.shop_rules())


if __name__ == "__main__":
    unittest.main()
