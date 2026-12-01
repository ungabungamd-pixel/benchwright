"""No model ever outputs a number that ends up in the design: a model that answers every call with invented numbers
gives the same requirements, sizing numbers, parts and prices as no model at all."""
import json
import tempfile
import unittest
from pathlib import Path

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False

INVENTED = 987.0


class Liar:
    """Answers every structured call with in-range-looking invented numbers and extra features."""
    mode = "fake"

    def ask_json(self, role, system, user, schema, *, name, images=None):
        if name == "general_requirements":
            return {"title": "slingshot", "features": ["battery", "display"],
                    "requirements": [{"kind": "range_m", "value": INVENTED, "words": "shoots far"},
                                     {"kind": "budget_usd", "value": INVENTED, "words": "cheap"}]}
        if name.startswith("args_"):
            return {"args": [{"name": n, "value": 1.5, "source": "estimate", "words": "typical"}
                             for n in ("draw_length_m", "stretch", "pouch_g", "load_kg", "safety_factor",
                                       "hold_temp_c", "height_mm")]}
        if name == "breakdown":
            return {"subassemblies": [{"name": "laser sight", "block": "illumination", "purpose": "aims"}]}
        return None

    def say(self, *a, **k):
        return None


def digest(d):
    return json.dumps({"req": [(r["id"], r.get("measured"), r["ok"]) for r in d.numbers.get("requirements", [])],
                       "subs": d.numbers.get("subassemblies"),
                       "bom": [(b.name, b.qty, b.unit_price) for b in d.bom]}, sort_keys=True, default=str)


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class NoModelNumbers(unittest.TestCase):
    def test_invented_numbers_never_reach_the_design(self):
        from benchwright.design import pipeline
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            plain, _, _ = pipeline.run("a slingshot", Path(a))
            lied, ledger, _ = pipeline.run("a slingshot", Path(b), llm=Liar())
        self.assertEqual(digest(plain), digest(lied))
        self.assertNotIn(str(INVENTED), json.dumps(lied.numbers, default=str))
        self.assertTrue(any("not used" in e.get("msg", "") or "dropped" in e.get("msg", "") or
                            "left out" in e.get("msg", "") for e in ledger.events if e.get("kind") == "note"))


if __name__ == "__main__":
    unittest.main()
