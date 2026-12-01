"""The design as it moves through the stages: choices, numbers, geometry, checks and the bill of materials."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any



@dataclass
class BomLine:
    ref: str            # e.g. "motor", "M3x8"
    name: str
    qty: float
    unit_price: float
    mass_g: float       # each
    source: str         # "catalog (typical)", "web: <url>", "printed", "board"
    kind: str = "buy"   # buy | print | fab | wire | hardware
    note: str = ""

    @property
    def total(self) -> float:
        return round(self.qty * self.unit_price, 2)


@dataclass
class Check:
    id: str
    ok: bool
    message: str
    stage: str
    severity: str = "error"   # error | warn | info
    value: Any = None
    limit: Any = None
    sub: Any = None           # the sub-assembly being designed when the check was made


@dataclass
class Design:
    spec: Any                                          # the request read into needs (general/spec.GeneralSpec)
    variant: str = "base"
    params: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)         # sub-assembly -> its part lines
    numbers: dict = field(default_factory=dict)       # named results, requirements, assumptions ...
    layout: dict = field(default_factory=dict)        # positions of everything, mm, z up, x forward
    board: dict = field(default_factory=dict)
    chassis: dict = field(default_factory=dict)       # printed parts: name -> {file paths, mass, volume ...}
    harness: dict = field(default_factory=dict)
    bom: list[BomLine] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    scores: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)  # loop-backs: why a stage ran again

    def check(self, id: str, ok: bool, message: str, stage: str, severity: str = "error", value=None, limit=None):
        self.checks = [c for c in self.checks if c.id != id]
        self.checks.append(Check(id, bool(ok), message, stage, severity if not ok else "info", value, limit,
                                 getattr(self, "current_sub", None)))

    @property
    def failed(self) -> list[Check]:
        return [c for c in self.checks if not c.ok and c.severity == "error"]

    def cost(self) -> float:
        """Cost to build: every line except what is only needed to operate it (kind 'run': a transmitter, a
        charger), which the buyer may already own."""
        return round(sum(b.total for b in self.bom if b.kind != "run"), 2)

    def cost_to_run(self) -> float:
        return round(sum(b.total for b in self.bom if b.kind == "run"), 2)

    def mass_g(self) -> float:
        return round(sum(b.qty * b.mass_g for b in self.bom if b.kind != "run"), 1)

    def summary(self) -> dict:
        d = {"variant": self.variant, "parts": {k: v.get("name") for k, v in self.parts.items() if isinstance(v, dict)},
             "numbers": self.numbers, "scores": self.scores, "cost_usd": self.cost(),
             "checks": [asdict(c) for c in self.checks]}
        return d
