"""Self-test: run every calculator's golden tests and every table's checks (used by `python -m engcalc test`
and by tests/test_golden_all.py)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .calculator import GoldenOutcome


@dataclass
class Report:
    calculators: int = 0
    tables: int = 0
    goldens: list[GoldenOutcome] = field(default_factory=list)
    table_checks: list[tuple[str, bool, str]] = field(default_factory=list)
    load_errors: dict[str, str] = field(default_factory=dict)

    @property
    def golden_failures(self) -> list[GoldenOutcome]:
        return [g for g in self.goldens if not g.passed]

    @property
    def table_failures(self) -> list[tuple[str, bool, str]]:
        return [t for t in self.table_checks if not t[1]]

    @property
    def ok(self) -> bool:
        return not self.golden_failures and not self.table_failures and not self.load_errors

    def text(self, verbose: bool = False) -> str:
        lines = [f"calculators: {self.calculators}   tables: {self.tables}",
                 f"golden tests: {len(self.goldens) - len(self.golden_failures)}/{len(self.goldens)} passed",
                 f"table checks: {len(self.table_checks) - len(self.table_failures)}/{len(self.table_checks)} passed"]
        for d, err in sorted(self.load_errors.items()):
            lines.append(f"LOAD ERROR [{d}]: {err.splitlines()[0]}")
        for g in self.goldens:
            if verbose or not g.passed:
                src = g.source[len(g.kind) + 1:].strip() if g.source.startswith(g.kind + ":") else g.source
                lines.append(f"{'PASS' if g.passed else 'FAIL'} {g.calculator} golden[{g.index}] ({g.kind}: "
                             f"{src[:70]}): {g.message}")
        for tid, ok, msg in self.table_checks:
            if verbose or not ok:
                lines.append(f"{'PASS' if ok else 'FAIL'} table {tid}: {msg}")
        lines.append("RESULT: " + ("OK" if self.ok else "FAILED"))
        return "\n".join(lines)


def check_registry(registry: Any, domain: str | None = None) -> Report:
    rep = Report(load_errors={k: v for k, v in registry.load_errors.items()
                              if domain is None or k == domain})
    for cid, calc in sorted(registry.calculators.items()):
        if domain is not None and calc.domain != domain:
            continue
        rep.calculators += 1
        rep.goldens.extend(calc.run_goldens(registry))
    for tid, tbl in sorted(registry.tables.items()):
        if domain is not None and tbl.domain != domain:
            continue
        rep.tables += 1
        from .context import run_context
        with run_context(registry):
            for ok, msg in tbl.run_checks():
                rep.table_checks.append((tid, ok, msg))
    return rep
