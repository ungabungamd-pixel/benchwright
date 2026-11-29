"""Run a reference or a mutation through every check and score it (C1: 100 % recall, 0 false positives).

    python -m cadforge.checks.refs.harness            # all references + mutations, prints the table, exit 1 on a miss

A reference is CLEAN when every part report and the assembly report have 0 ERROR, 0 CHECK-FAIL and 0 WARN
except WARNs of rules the reference lists in `expected_warn` with a reason (INFO advice is allowed). Any other
finding on a reference is a false positive. A mutation is CAUGHT when every rule it names fires at (at least) the
named severity; with `value`, the measured number must also match (the exact negative controls).

Part reports are memoised by (B-rep bytes, contract, tags, rule set): an unchanged part is not re-checked for
every mutation of its assembly (the checks are deterministic: fixed sampling seeds).
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import time
from dataclasses import dataclass, field

from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import CheckReport, Finding, Severity

from cadforge.checks import run_asm_checks, run_part_checks
from cadforge.checks.refs.refs import Mutation, Ref, mutations, references


def production_rules() -> dict[str, RuleRow]:
    """The real rule library (cadforge/rules/*.yaml, build step P0)."""
    from cadforge import rules
    return rules.load_rules()

_RANK = {"ERROR": 0, "WARN": 1, "INFO": 2}


@dataclass
class RunResult:
    ref: str
    reports: list[CheckReport] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def findings(self) -> list[Finding]:
        return [f for r in self.reports for f in r.findings]

    @property
    def check_fail(self) -> list[str]:
        return [f"{r.subject}: {c}" for r in self.reports for c in r.check_fail]

    def by_rule(self, rule: str) -> list[Finding]:
        return [f for f in self.findings if f.rule == rule]

    expected_warn: dict[str, str] = field(default_factory=dict)
    expected_check_fail: dict[str, str] = field(default_factory=dict)

    def blocked(self) -> list[str]:
        """CHECK-FAILs the reference declares as known-unevaluable (reported, never counted as a pass)."""
        return [c for c in self.check_fail if c.split(": ", 2)[1].split(":")[0] in self.expected_check_fail]

    def problems(self) -> list[str]:
        """Everything that makes a reference not clean: ERROR, unexpected WARN, unexpected CHECK-FAIL."""
        out = [f"CHECK-FAIL {c}" for c in self.check_fail if c not in self.blocked()]
        out += [f"{f.severity.value} {f.rule} {f.targets}: {f.msg}" for f in self.findings
                if not f.waived and (f.severity is Severity.ERROR
                                     or (f.severity is Severity.WARN and f.rule not in self.expected_warn))]
        return out

    @property
    def clean(self) -> bool:
        return not self.problems()


_PART_MEMO: dict[str, CheckReport] = {}


def _part_key(ref: Ref, p: str, rules: dict[str, RuleRow]) -> str:
    buf = io.BytesIO()
    ref.shapes[p].exportBrep(buf)
    h = hashlib.sha256(buf.getvalue())
    c = ref.contracts[p].model_dump(mode="json")
    c["part"] = "_"
    h.update(json.dumps(c, sort_keys=True).encode())
    h.update(json.dumps(ref.tags.get(p, []), sort_keys=True, default=str).encode())
    h.update(json.dumps([r.model_dump(mode="json") for r in rules.values()], sort_keys=True).encode())
    return h.hexdigest()


def run(ref: Ref, rules: dict[str, RuleRow] | None = None, *, parts: bool = True, asm: bool = True,
        memo: bool = True) -> RunResult:
    rules = rules or production_rules()
    t0 = time.perf_counter()
    res = RunResult(ref.name, expected_warn=dict(ref.expected_warn),
                    expected_check_fail=dict(ref.expected_check_fail))
    if parts:
        for p in ref.contracts:
            if p in ref.shapes and (ref.part_only is None or p in ref.part_only):
                key = _part_key(ref, p, rules) if memo else None
                if key is not None and key in _PART_MEMO:
                    src = _PART_MEMO[key]
                    fs = [f.model_copy(update={"targets": [p if t == src.subject else t for t in f.targets]})
                          for f in src.findings]
                    rep = src.model_copy(update={"subject": p, "findings": fs})
                else:
                    rep = run_part_checks(ref.part_ctx(p), rules)
                    if key is not None:
                        _PART_MEMO[key] = rep
                res.reports.append(rep)
    if asm:
        res.reports.append(run_asm_checks(ref.asm_ctx(), rules))
    res.seconds = time.perf_counter() - t0
    return res


def caught(m: Mutation, res: RunResult) -> tuple[bool, list[str]]:
    why = []
    for rule, sev in m.expect.items():
        hits = [f for f in res.by_rule(rule) if _RANK[f.severity.value] <= _RANK[sev] and not f.waived]
        if not hits:
            why.append(f"{rule} did not fire at >= {sev}")
    if m.value is not None:
        rule, key, want, tol = m.value
        vals = [float(f.measured[key]) for f in res.by_rule(rule) if key in f.measured]
        if not any(abs(v - want) <= tol for v in vals):
            why.append(f"{rule} {key} {vals} != {want:.4f} +- {tol}")
    return (not why), why


def main(argv: list[str] | None = None) -> int:
    rules = production_rules()
    bad = 0
    print("references (must be clean):")
    for name, build in references().items():
        r = run(build(), rules)
        print(f"  {name:4s} {'CLEAN' if r.clean else 'NOT CLEAN'} ({r.seconds:.1f}s)")
        for p in r.problems():
            print("       ", p)
        for b in r.blocked():
            print("        known CHECK-FAIL (not a pass):", b)
        bad += not r.clean
    print("mutations (must be caught):")
    ms = mutations()
    n_caught = 0
    for m in ms:
        r = run(m.build(), rules)
        ok, why = caught(m, r)
        n_caught += ok
        print(f"  {m.id:8s} {'CAUGHT' if ok else 'MISSED'} {m.what} ({r.seconds:.1f}s) {'; '.join(why)}")
        bad += not ok
    print(f"recall {n_caught}/{len(ms)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
