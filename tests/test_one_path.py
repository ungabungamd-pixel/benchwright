"""One design path: no code routes a request by project type, every request reaches the same pipeline, and what a
build needs comes from its functions (blocks), never from its name."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ["benchwright/design/pipeline.py", "benchwright/cli.py", "benchwright/mcp_server.py", "benchwright/serve.py",
         "benchwright/intent.py", "benchwright/agent.py", "benchwright/evidence.py",
         "benchwright/design/general/pipeline.py", "benchwright/design/general/select.py",
         "benchwright/design/general/breakdown.py"]
ROUTING = re.compile(r"\bis_drone\b|\bis_ground\b|\bDRONE_WORDS\b|ground\.pipeline|ground_run|variant\s*==\s*[\"']general")


class NoRouting(unittest.TestCase):
    def test_no_project_type_routing(self):
        hits = []
        for f in ENTRY:
            for i, line in enumerate((ROOT / f).read_text(encoding="utf-8").splitlines(), 1):
                if ROUTING.search(line):
                    hits.append(f"{f}:{i}: {line.strip()}")
        self.assertEqual(hits, [], "project-type routing found:\n" + "\n".join(hits))

    def test_every_request_reaches_the_one_pipeline(self):
        import sys
        import types
        from benchwright.design import pipeline
        seen = []

        def fake(text, out, **kw):
            seen.append(text)
            return None, None, {}
        stand_in = types.ModuleType("benchwright.design.general.pipeline")
        stand_in.run = fake
        with mock.patch.dict(sys.modules, {"benchwright.design.general.pipeline": stand_in}):
            for r in ("a drone with a claw that picks up litter up to 200 g", "an rc car that outruns my dog",
                      "a slingshot", "a kitchen scale"):
                pipeline.run(r, Path(tempfile.mkdtemp()))
        self.assertEqual(len(seen), 4)


class SourceFiles(unittest.TestCase):
    def test_no_control_characters(self):
        """A regex word boundary written as a backspace silently stops matching (it happened twice)."""
        bad = []
        for p in list((ROOT / "benchwright").rglob("*.py")) + list((ROOT / "benchwright").rglob("*.json")):
            b = p.read_bytes()
            if any(c in b for c in (b"\x08", b"\x07", b"\x0c")):
                bad.append(str(p.relative_to(ROOT)))
        self.assertEqual(bad, [])


class Functions(unittest.TestCase):
    def blocks(self, text):
        from benchwright.design.general import blocks as B
        return set(B.triggered(text))

    def test_name_words_count_only_as_the_head_noun(self):
        self.assertIn("lift", self.blocks("a drone with a claw that picks up litter"))
        self.assertIn("lift", self.blocks("a camera drone under 300 g"))
        self.assertNotIn("lift", self.blocks("a drone landing pad"))
        self.assertNotIn("lift", self.blocks("a quad-channel relay timer"))
        self.assertNotIn("lift", self.blocks("a stand for my FPV goggles"))

    def test_what_it_does_counts_anywhere(self):
        self.assertIn("lift", self.blocks("a carbon frame quad that flies for 10 minutes"))
        self.assertIn("navigation", self.blocks("a drone with GPS that returns home"))
        self.assertIn("grip", self.blocks("a robot arm that picks up blocks"))

    def test_a_carried_object_is_payload_not_a_part(self):
        from benchwright.design.general.breakdown import rule_breakdown
        from benchwright.design.general.spec import build_spec
        s, _ = build_spec("a camera drone that carries a 300 g camera for 20 minutes")
        self.assertNotIn("imaging", [i["block"] for i in rule_breakdown(s)])
        s, _ = build_spec("a camera drone under 300 g that records video")
        self.assertIn("imaging", [i["block"] for i in rule_breakdown(s)])

    def test_the_model_cannot_add_the_payload_back(self):
        from benchwright.design.general.breakdown import breakdown
        from benchwright.design.general.spec import build_spec

        class Model:
            def ask_json(self, *a, **kw):
                return {"subassemblies": [{"block": "lift", "name": "quadcopter", "purpose": "flies"},
                                          {"block": "imaging", "name": "camera module", "purpose": "films"}]}

        class Ledger:
            def emit(self, *a, **kw):
                pass
        s, _ = build_spec("a camera drone that carries a 300 g camera for 20 minutes, with GPS")
        bd = breakdown(s, Model(), Ledger(), online=False)
        self.assertNotIn("imaging", [i["block"] for i in bd["items"]])
        self.assertTrue(any("payload" in n for n in bd["notes"]))

    def test_the_model_cannot_add_a_box_to_a_flying_build(self):
        from benchwright.design.general.breakdown import breakdown
        from benchwright.design.general.spec import build_spec

        class Model:
            def ask_json(self, *a, **kw):
                return {"subassemblies": [{"block": "lift", "name": "quadcopter", "purpose": "flies"},
                                          {"block": "enclosure", "name": "drone_housing", "purpose": "holds it"}]}

        class Ledger:
            def emit(self, *a, **kw):
                pass
        s, _ = build_spec("a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes")
        bd = breakdown(s, Model(), Ledger(), online=False)
        self.assertNotIn("enclosure", [i["block"] for i in bd["items"]])
        self.assertTrue(any("flies sits on its bought frame" in n for n in bd["notes"]))

    def test_flying_builds_get_a_control_link_by_rule(self):
        from benchwright.design.general.breakdown import rule_breakdown
        from benchwright.design.general.spec import build_spec
        s, _ = build_spec("a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes")
        items = rule_breakdown(s, None)
        blocks = [i["block"] for i in items]
        self.assertIn("radio_link", blocks)
        self.assertNotIn("enclosure", blocks)
        self.assertEqual(s.value("runtime_h"), 0.25)


if __name__ == "__main__":
    unittest.main()
