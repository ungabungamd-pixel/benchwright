import json
from pathlib import Path

from benchwright.design.record import _segments, timeline


def test_timeline_adds_model_seconds(tmp_path: Path):
    evs = [{"t": 0.0, "kind": "run", "request": "a drone", "mode": "live"},
           {"t": 0.0, "kind": "stage", "name": "requirements", "index": 1, "title": "reading the request"},
           {"t": 0.0, "kind": "model", "name": "requirements", "model": "M", "seconds": 2.5, "error": None,
            "answer": "{}"},
           {"t": 1.0, "kind": "note", "msg": "hello"}]
    (tmp_path / "events.jsonl").write_text("\n".join(json.dumps(e) for e in evs), encoding="utf-8")
    lines = timeline(tmp_path)
    assert all(line.strip() or line == "" for _, line in lines)
    note = [t for t, line in lines if "hello" in line]
    assert note == [3.5]
    assert not any(line == "" and t == 0.0 for t, line in lines[:2])


def test_segments_colour_and_reset():
    segs = _segments("\033[1mA\033[0m b \033[31mC\033[0m")
    assert [s[0] for s in segs] == ["A", " b ", "C"]
    assert segs[0][2] and not segs[1][2]
