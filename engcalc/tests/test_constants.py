"""Constants: exact SI-defining values, derived values checked against the CODATA 2018 published values
(Tiesinga et al., Rev. Mod. Phys. 93, 025010 (2021); https://physics.nist.gov/cuu/Constants/)."""
from __future__ import annotations

import math
import unittest

from engcalc.core import NotFoundError, constants
from engcalc.core.constants import CONSTANTS, get_constant


class Constants(unittest.TestCase):
    def test_defining_constants_exact(self):
        self.assertEqual(constants.C, 299792458.0)
        self.assertEqual(constants.H, 6.62607015e-34)
        self.assertEqual(constants.E_CHARGE, 1.602176634e-19)
        self.assertEqual(constants.K_B, 1.380649e-23)
        self.assertEqual(constants.N_A, 6.02214076e23)
        self.assertEqual(constants.G0, 9.80665)
        self.assertEqual(constants.ATM, 101325.0)

    def test_derived_match_codata_2018_listing(self):
        # published CODATA 2018 values (truncated listings of exact numbers)
        cases = [(constants.R, 8.314462618), (constants.F, 96485.33212), (constants.SIGMA, 5.670374419e-8),
                 (constants.WIEN_B, 2.897771955e-3), (constants.V_M, 22.41396954e-3)]
        for got, published in cases:
            with self.subTest(published):
                # listings are truncated (not rounded) to ~10 significant digits
                self.assertTrue(math.isclose(got, published, rel_tol=5e-10), (got, published))

    def test_electromagnetic_consistency(self):
        # eps0 = 1/(mu0 c^2) and Z0 = mu0 c hold to the published digits (CODATA 2018)
        self.assertTrue(math.isclose(1 / (constants.MU0 * constants.C ** 2), constants.EPS0, rel_tol=1e-10))
        self.assertTrue(math.isclose(constants.MU0 * constants.C, constants.Z0, rel_tol=1e-10))

    def test_every_constant_cited(self):
        for name, c in CONSTANTS.items():
            with self.subTest(name):
                self.assertEqual(c.citation.problems(), [])
                self.assertEqual(c.exact, c.relative_uncertainty == 0.0)

    def test_lookup(self):
        self.assertIs(get_constant("g0"), CONSTANTS["g0"])
        self.assertIs(get_constant("SIGMA"), CONSTANTS["sigma"])
        with self.assertRaises(NotFoundError):
            get_constant("hbar_bar")


if __name__ == "__main__":
    unittest.main()
