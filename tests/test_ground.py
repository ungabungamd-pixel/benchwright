"""The ground-vehicle path: request reading, the no-budget rule, and one whole offline run."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

from benchwright.design.ground import is_ground
from benchwright.design.ground.spec import build_spec

DOG = ("a small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase "
       "in fields; it has to be faster than a dog")
HAVE_CAD = all(importlib.util.find_spec(m) for m in ("cadquery", "matplotlib"))


class _D:
    def __init__(self, cost, failed, v):
        self._c, self.failed, self.numbers = cost, failed, {"v_field_kmh": v}

    def cost(self):
        return self._c


class GroundSpecTest(unittest.TestCase):
    def test_is_ground(self):
        self.assertTrue(is_ground(DOG))
        self.assertTrue(is_ground("an rc truck for the beach"))
        self.assertFalse(is_ground("a sleek drone with a claw that picks up litter up to 200 g, with GPS"))
        self.assertFalse(is_ground("I want a drone that carries a 300 g camera for 20 minutes"))
        self.assertFalse(is_ground("a carbon frame quad that flies for 10 minutes"))

    def test_dog_spec(self):
        s, _ = build_spec(DOG)
        self.assertEqual((s.kind, s.control, s.terrain, s.outrun), ("car", "remote", "field", "dog"))
        self.assertAlmostEqual(s.min_speed_kmh, 53.1, delta=0.05)       # collie 48.3 km/h plus 10 %
        self.assertTrue(s.budget_usd is None and s.toy and s.dog_safe)
        self.assertTrue(any("autonomous" in n for n in s.notes))

    def test_greyhound_and_stated_speed(self):
        s, _ = build_spec("an rc car my greyhound can chase in the park")
        self.assertAlmostEqual(s.min_speed_kmh, 79.6, delta=0.1)
        s, _ = build_spec("an rc truck that does 30 km/h on the street under $200")
        self.assertEqual((s.min_speed_kmh, s.terrain, s.budget_usd), (30.0, "pavement", 200.0))

    def test_no_budget_picks_cheapest_that_passes(self):
        from benchwright.design.ground.pipeline import choose
        from benchwright.design.ledger import Ledger
        s, _ = build_spec(DOG)
        designs = {"cheap_fails": _D(100, ["X"], 70), "mid": _D(300, [], 60), "dear": _D(500, [], 80)}
        self.assertEqual(choose(designs, s, Ledger()), ("mid", True))
        s.budget_usd = 600
        self.assertEqual(choose(designs, s, Ledger()), ("dear", True))
        self.assertEqual(choose({"a": _D(100, ["X", "Y"], 0), "b": _D(200, ["X"], 0)}, s, Ledger()), ("b", False))


@unittest.skipUnless(HAVE_CAD, "needs CadQuery and matplotlib (pip install -e .[cad])")
class GroundRunTest(unittest.TestCase):
    def test_dog_chase_run(self):
        from benchwright.design import pipeline, requirements as RQ
        with tempfile.TemporaryDirectory() as tmp:
            design, ledger, res = pipeline.run(DOG, Path(tmp))
            self.assertEqual(design.variant, "arrma-granite-v3-3s")
            self.assertFalse(design.failed)
            self.assertFalse(RQ.unmet(design))
            self.assertGreaterEqual(design.numbers["v_field_kmh"], design.spec.min_speed_kmh)
            self.assertGreater(design.numbers["impact"]["energy_j"], 100)   # always reported for a dog-safe request
            cheaper = [c for c in design.numbers["candidates"] if c["cost_usd"] < design.cost() and c["priced"]]
            self.assertTrue(cheaper and all(c["failed"] for c in cheaper))  # nothing cheaper did the job
            root = Path(design.files["package_dir"])
            for f in ("00_README.md", "01_writeup/project_report.pdf", "02_bom/bom.csv", "02_bom/carts.md",
                      "03_assembly/build_book.pdf", "04_3d/step/bumper_cover.step", "04_3d/stl/pin_tether.stl",
                      "05_electronics/wiring.md", "06_firmware/radio_setup.md", "07_calculations/calculations.md"):
                self.assertTrue((root / f).exists(), f)
            self.assertGreaterEqual(sum(1 for e in ledger.events if e.get("kind") == "calc"), 20)


if __name__ == "__main__":
    unittest.main()
