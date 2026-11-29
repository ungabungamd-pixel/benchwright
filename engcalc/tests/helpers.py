"""Shared test helpers (stdlib unittest only)."""
from __future__ import annotations

import copy
import json
import os
import tempfile

from engcalc.core import Calculator, Golden, Input, Output, Registry, cite

CIT = cite("Test Handbook of Engineering, 1st ed., Example Press (2020)", "Sec. 1.1, Eq. 1")


def make_calc(**over):
    """A small valid calculator; override any keyword to break one rule at a time."""
    base = dict(
        id="widget", domain="testdom", title="Widget doubler", description="Doubles a length times a factor.",
        inputs=[Input("length", "mm", "a length", gt=0, max=1000, range_note="test envelope"),
                Input("factor", "1", "a fraction", min=0, max=1, default=0.5, default_note="test default")],
        outputs=[Output("double", "mm", "twice the length times the factor")],
        formula=["double = 2 * length * factor"], assumptions=["test assumption"], citations=[CIT],
        confidence="high",
        golden=[Golden({"length": "10 mm", "factor": 1}, {"double": 20.0}, source="hand: 2*10*1 = 20 mm",
                       kind="hand"),
                Golden({"length": "1 in", "factor": 0.5}, {"double": "25.4 mm"},
                       source="hand: 1 in = 25.4 mm; 2*25.4*0.5 = 25.4 mm", kind="hand")],
    )
    fn = over.pop("fn", None) or (lambda length, factor: {"double": 2 * length * factor})
    base.update(over)
    return Calculator(fn, **base)


SOLIDS = {
    "id": "testdom.solids",
    "title": "Test solids",
    "description": "Fixture table for unit tests (values are fixture data, not engineering data).",
    "confidence": "high",
    "key": ["material"],
    "columns": {
        "material": {"type": "text", "description": "material"},
        "k": {"unit": "W/(m*K)", "description": "conductivity"},
        "rho": {"unit": "kg/m^3", "description": "density"},
    },
    "sources": {"a": {"citation": "Fixture Source A, 2nd ed. (2019)"},
                "b": {"citation": "Fixture Source B (2021)", "url": "https://example.org/b"}},
    "rows": [
        {"material": "alpha_metal", "k": 100.0, "rho": 1000.0, "source": "a", "locator": "Table 1"},
        {"material": "beta_metal", "k": 50.0, "rho": None, "source": "a", "locator": "Table 1",
         "cell_sources": {"k": {"source": "b", "locator": "Table 9"}}},
        {"material": "gamma_guess", "k": 10.0, "rho": 10.0, "source": "b", "locator": "p. 3",
         "confidence": "unverified"},
    ],
}

CURVE = {
    "id": "testdom.curve",
    "title": "Test curve",
    "description": "Fixture interpolation table: y = 2*x on group 'lin', y = 10^x on group 'exp'.",
    "confidence": "high",
    "key": ["group"],
    "axis": "x",
    "interpolation": "linear",
    "columns": {
        "group": {"type": "text", "description": "curve group"},
        "x": {"unit": "K", "description": "axis"},
        "y": {"unit": "1", "description": "value"},
        "label": {"type": "text", "description": "a text column"},
    },
    "sources": {"a": {"citation": "Fixture Source A, 2nd ed. (2019)"}},
    "rows": [
        {"group": "lin", "x": 300, "y": 600.0, "label": "same", "source": "a", "locator": "row 1"},
        {"group": "lin", "x": 400, "y": 800.0, "label": "same", "source": "a", "locator": "row 2"},
        {"group": "lin", "x": 500, "y": 1000.0, "label": "other", "source": "a", "locator": "row 3"},
        {"group": "exp", "x": 1, "y": 10.0, "label": "e", "source": "a", "locator": "row 4"},
        {"group": "exp", "x": 3, "y": 1000.0, "label": "e", "source": "a", "locator": "row 5"},
    ],
}


def table_data(base: dict, **over) -> dict:
    d = copy.deepcopy(base)
    d.update(over)
    return d


class TempPackage:
    """Create an importable throw-away package tree in a temp dir: TempPackage({'pkg/__init__.py': '...'})."""

    def __init__(self, files: dict[str, str]):
        self._tmp = tempfile.TemporaryDirectory(prefix="engcalc_test_")
        self.dir = self._tmp.name
        for rel, text in files.items():
            path = os.path.join(self.dir, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text if isinstance(text, str) else json.dumps(text))

    def cleanup(self) -> None:
        self._tmp.cleanup()


def template_registry() -> Registry:
    reg = Registry()
    reg.load_package("engcalc.domains._template", strict=True)
    return reg
