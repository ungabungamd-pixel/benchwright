"""Test doubles for the CAD loops (deterministic, no geometry): scripted part/assembly engines implementing the
engines.PartEngine / AssemblyEngine protocols, and report factories. Used by cadforge/tests/loop and available to
other packages' tests (e.g. the forge CAD lane)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from forge_interfaces.cad import AssemblyReport, BuildReport, ChangeOrder
from forge_interfaces.findings import Finding, Level, Severity, ValidationResult
from forge_interfaces.layout import ProjectLayout

from cadforge.loop import project as prj
from cadforge.loop.engines import lite_validate_orders, plumbing_apply


def finding(rule: str = "FDM-OVH-01", at=(0.0, 0.0, 10.0), severity: Severity = Severity.ERROR,
            level: Level = Level.part, targets: list[str] | None = None, **measured) -> Finding:
    return Finding(rule=rule, severity=severity, src=["harness"], conf="D", level=level, targets=targets or ["p"],
                   msg=f"{rule} test finding", measured=measured, at=at, fix_hint=f"fix {rule}")


def build_report(part: str, build: int, findings: list[Finding] | None = None, *, exec_error: str | None = None,
                 check_fail: list[str] | None = None, engine: str = "fake") -> BuildReport:
    f = list(findings or [])
    if exec_error:
        f.append(finding("PART-EXEC-01", at=None, targets=[part]))
    first = sorted(x.rule for x in f if x.severity is Severity.ERROR)
    return BuildReport(subject=part, build=build, findings=f, exec_error=exec_error, check_fail=check_fail or [],
                       valid=exec_error is None, content_hash=f"sha256:{part}:{build}", meta={"engine": engine},
                       next=f"Fix {first[0]} first." if first else "submit_part")


def asm_report(node: str, round: int = 1, findings: list[Finding] | None = None,
               check_fail: list[str] | None = None) -> AssemblyReport:
    return AssemblyReport(subject=node, round=round, findings=findings or [], check_fail=check_fail or [],
                          meta={"engine": "fake"})


def overlap(a: str, b: str, vol: float, at=(0.0, 0.0, 5.0)) -> Finding:
    return Finding(rule="ASM-INT-01", severity=Severity.ERROR, src=["harness"], conf="V", level=Level.asm,
                   targets=[a, b], msg=f"{a}/{b} overlap", measured={"overlap_mm3": vol}, at=at)


@dataclass
class FakePartEngine:
    """build() returns reports from `script` (list, or callable(part, code, n) -> BuildReport). Records calls."""
    script: list[BuildReport] | Callable[[str, str, int], BuildReport] = field(default_factory=list)
    name: str = "fake"
    complete: bool = True
    calls: list[tuple[str, str, int]] = field(default_factory=list)

    def build(self, layout: ProjectLayout, part: str, code: str, build_n: int) -> BuildReport:
        self.calls.append((part, code, build_n))
        layout.part_dir(part).mkdir(parents=True, exist_ok=True)
        layout.body(part).write_text(code, encoding="utf-8")
        if callable(self.script):
            rep = self.script(part, code, build_n)
        else:
            rep = self.script.pop(0)
        rep = rep.model_copy(update={"build": build_n, "subject": part})
        h = layout.history(part, build_n)
        h.mkdir(parents=True, exist_ok=True)
        (h / "report.json").write_text(rep.model_dump_json(), encoding="utf-8")
        return rep

    def inspect(self, layout: ProjectLayout, part: str, what: str, z: float | None = None) -> dict:
        return {"what": what, "z": z, "area_mm2": 123.0}

    def lookup(self, table: str, key: str) -> dict:
        return {"table": table, "key": key, "values": {"d": 3.4}}


@dataclass
class FakeAsmEngine:
    """assemble() returns reports from `script` (list consumed per call; the last one repeats, or a callable(n)).
    Change orders use the real lite policy + plumbing apply (they edit the files)."""
    script: list[AssemblyReport] | Callable[[int], AssemblyReport] = field(default_factory=list)
    name: str = "fake-asm"
    complete: bool = True
    calls: int = 0
    fixes: list[list[ChangeOrder]] = field(default_factory=list)
    applied: list[list[ChangeOrder]] = field(default_factory=list)
    export_status: str | None = "clean"
    export_fcstd: bool = True
    export_blocking: list[dict] = field(default_factory=list)

    def assemble(self, layout: ProjectLayout, node: str, round: int = 1) -> AssemblyReport:
        self.calls += 1
        if callable(self.script):
            return self.script(self.calls)
        rep = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return rep.model_copy(update={"round": max(round, 1)})

    def auto_fix(self, layout, node, report) -> list[ChangeOrder]:
        return self.fixes.pop(0) if self.fixes else []

    def validate_orders(self, layout, node, orders, failing_rules) -> ValidationResult:
        spec = prj.load_node(layout, node)
        return lite_validate_orders(orders, node, spec, prj.node_contracts(layout, spec), failing_rules)

    def apply_orders(self, layout, node, orders) -> dict:
        self.applied.append(list(orders))
        return plumbing_apply(layout, node, orders)

    def inspect_failure(self, layout, node, report, index) -> dict:
        errs = report.errors
        return {"failure": errs[index].model_dump(mode="json")} if 0 <= index < len(errs) else {"error": "index"}

    def export(self, layout, node, formats) -> dict:
        """The export protocol of engines.PlumbingAssemblyEngine.export: written paths + the A15/A16 verdict
        (`export_status`, `export_blocking`; None = not evaluated)."""
        out = layout.node_out(node)
        out.mkdir(parents=True, exist_ok=True)
        (out / "assembly.step").write_text("ISO-10303-21; fake", encoding="utf-8")
        written = {"step": str(out / "assembly.step")}
        if self.export_fcstd:
            (out / "assembly.FCStd").write_text("fake", encoding="utf-8")
            written["fcstd"] = str(out / "assembly.FCStd")
        return {"written": written, "status": self.export_status, "blocking": list(self.export_blocking),
                "check_fail": []}

    def engcalc(self, name, args) -> dict:
        return {"error": "fake"}


def accept(layout: ProjectLayout, part: str, build: int = 1, complete: bool = True, engine: str = "fake") -> None:
    """A complete acceptance record for `part` as it is on disk now (cadforge.loop.acceptance format: contract hash
    of the current contract + params, the hash of parts/<p>/part.brep if there is one)."""
    from cadforge.loop import acceptance
    prj.write_json(layout.part_dir(part) / "accepted.json",
                   {"build": build, "content_hash": f"sha256:{part}", "engine": engine, "complete": complete,
                    "volume_mm3": None, "contract_hash": acceptance.current_inputs_hash(layout, part),
                    "brep_sha256": acceptance.sha_file(layout.part_dir(part) / "part.brep")})
