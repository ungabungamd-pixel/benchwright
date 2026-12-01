"""Every example regenerates through the one design path from its recorded model answers and its recorded part
lookups, meets every requirement its request states, passes verification, and replays to the identical design.

Needs the CAD extra (pip install -e .[cad]); the 'designs' CI job runs it. Set BENCHWRIGHT_EXAMPLES=all to replay
every example, or a comma list of folder names.
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


def examples() -> list[tuple[str, str, Path]]:
    out = []
    for d in sorted((ROOT / "examples").iterdir()):
        live = d / "08_live_run"
        req = live / "request.txt"
        if (live / "cassette.jsonl").exists() and req.exists():
            out.append((d.name, req.read_text(encoding="utf-8").strip(), live))
    return out


def stable(design) -> str:
    """The parts of a design that must not change between replays: requirements, parts, prices, numbers."""
    keep = {"requirements": [{k: r.get(k) for k in ("id", "ok", "measured")} for r in
                             design.numbers.get("requirements", [])],
            "bom": [(b.ref, b.name, b.qty, round(b.unit_price, 2)) for b in design.bom],
            "subassemblies": design.numbers.get("subassemblies")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()


@unittest.skipUnless(HAVE_CAD and os.environ.get("BENCHWRIGHT_EXAMPLES"), "needs the CAD extra and "
                     "BENCHWRIGHT_EXAMPLES set")
class ExamplesReplay(unittest.TestCase):
    def test_examples(self):
        from benchwright.design import pipeline
        from benchwright.design.llm import ReplayLLM
        want = os.environ["BENCHWRIGHT_EXAMPLES"]
        chosen = [e for e in examples() if want == "all" or e[0] in want.split(",")]
        self.assertTrue(chosen, "no example with 08_live_run/cassette.jsonl and request.txt")
        os.environ["BENCHWRIGHT_SHOPS"] = ""                 # a replay never goes online
        for name, request, live in chosen:
            with self.subTest(example=name), tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                d1, _, _ = pipeline.run(request, Path(a), llm=ReplayLLM(live / "cassette.jsonl"))
                unmet = [r["id"] for r in d1.numbers.get("requirements", []) if not r["ok"]]
                self.assertEqual(unmet, [], f"{name}: requirements not met")
                v = d1.numbers.get("verification") or {}
                self.assertTrue(v.get("verified"), f"{name}: does not verify: {v.get('table')}")
                d2, _, _ = pipeline.run(request, Path(b), llm=ReplayLLM(live / "cassette.jsonl"))
                self.assertEqual(stable(d1), stable(d2), f"{name}: two replays differ")


if __name__ == "__main__":
    unittest.main()
