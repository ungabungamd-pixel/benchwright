"""The propulsion screen caps full throttle at what the pack and the motor can deliver, and prices the whole build
once the rest of the bill of materials is known. Stdlib only: no CAD."""
import unittest

from benchwright.design import propulsion as P
from benchwright.design.catalog import LocalCatalog
from benchwright.design.spec import DesignSpec


def _spec(**kw):
    return DesignSpec(request="test", payload_g=300, flight_time_min=20, tw_target=2.5, gps=True, **kw)


class ScreenLimits(unittest.TestCase):
    def setUp(self):
        self.cat = LocalCatalog()

    def test_full_throttle_never_overdraws_the_pack(self):
        sp = _spec()
        for c in P.candidates(sp, self.cat):
            r = P.screen(sp, c, 1.225, 300.0)
            self.assertLessEqual(r["c_needed"], c.battery["c_rating"] * P.BAT_C_USE + 1e-6)
            if r["limited_by"] == "battery":
                self.assertLess(r["motor_output_limit"], 1.0)

    def test_rest_of_bill_counts_against_the_budget(self):
        sp = _spec(budget_usd=450)
        c = P.candidates(sp, self.cat)[0]
        r0 = P.screen(sp, c, 1.225, 300.0)
        r1 = P.screen(sp, c, 1.225, 300.0, rest_usd=450.0)
        self.assertEqual(r1["build_price"], r0["price"] + 450.0)
        self.assertTrue(any(p.startswith("parts") for p in r1["problems"]))


if __name__ == "__main__":
    unittest.main()
