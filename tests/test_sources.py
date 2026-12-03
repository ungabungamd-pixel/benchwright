"""The source check's verdicts travel with the run: a live run writes them to its sources.json, and a replay of a
recording that has one reads only it, so the shared cache (changed by every live run on the machine) never changes
what a replay builds, and a replay never writes it."""
import json
import tempfile
import unittest
from pathlib import Path

from benchwright.design.general import sources as SRC


class RunStore(unittest.TestCase):
    def tearDown(self):
        SRC.end_run()

    def test_a_replay_reads_its_recording_not_the_shared_cache(self):
        tmp = Path(tempfile.mkdtemp())
        key = SRC._key("tiny test gadget")
        rec = {key: {"sources": ["https://example.org/a"], "checked": "2026-12-01",
                     "hits": {"start button": {"terms": ["button"], "found": {"https://example.org/a": ["button"]}}}}}
        (tmp / "rec").mkdir()
        (tmp / "rec" / "sources.json").write_text(json.dumps(rec), encoding="utf-8")
        shared = SRC.CACHE / f"{key}.json"
        self.assertFalse(shared.exists())
        SRC.begin_run(tmp / "out" / "sources.json", tmp / "rec" / "sources.json")
        v = SRC.validate("tiny test gadget", [{"name": "start button", "block": "user_input"},
                                              {"name": "lid", "block": "enclosure"}], None, online=False)
        self.assertEqual(v["items"]["start button"]["status"], "named in source")
        self.assertEqual(v["items"]["lid"]["status"], "not checked (offline)")
        self.assertFalse(shared.exists(), "a replay must not write the shared cache")
        written = json.loads((tmp / "out" / "sources.json").read_text(encoding="utf-8"))
        self.assertEqual(written[key]["checked"], "2026-12-01")

    def test_a_recording_without_verdicts_reads_none_of_the_cache_for_another_project(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "sources.json").write_text("{}", encoding="utf-8")
        SRC.begin_run(None, tmp / "sources.json")
        v = SRC.validate("wifi weather station", [{"name": "sensors", "block": "sensing"}], None, online=False)
        self.assertEqual(v["items"]["sensors"]["status"], "not checked (offline)")


if __name__ == "__main__":
    unittest.main()
