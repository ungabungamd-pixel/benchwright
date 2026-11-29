"""Fixtures for the cadloop tests: a small two-part project on disk (node `n`, parts `a` ground + `b`)."""
from __future__ import annotations

from pathlib import Path

import pytest

from forge_interfaces.cad import Contract, NodeSpec
from forge_interfaces.layout import ProjectLayout

from cadforge.loop import project as prj


def _face(o, z):
    return {"type": "face", "origin": o, "z": z, "x": [1, 0, 0]}


@pytest.fixture
def proj(tmp_path: Path) -> ProjectLayout:
    layout = ProjectLayout(tmp_path / "proj")
    spec = NodeSpec.model_validate({
        "project": "proj", "parts": ["a", "b"],
        "params": {"a.t": {"value": 5.0, "min": 3.0, "max": 8.0, "owner": "n"},
                   "if.w": {"value": 2.0, "owner": "root", "locked": True}},
        "assembly": {"ground": "a", "mates": [{"id": "m1", "type": "face_to_face", "a": "a.top", "b": "b.bottom"}]},
        "locked": True})
    prj.save_node(layout, "n", spec)
    for name, top in (("a", 5), ("b", 3)):
        prj.save_contract(layout, Contract.model_validate({
            "part": name, "envelope": {"min": [-10, -10, 0], "max": [10, 10, top]},
            "params": ["a.t"] if name == "a" else [],
            "ports": {"top": _face([0, 0, top], [0, 0, 1]), "bottom": _face([0, 0, 0], [0, 0, -1])}}))
    return layout
