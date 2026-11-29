"""Check results: the ONE finding format every checker, validator and report uses.

Sources: CAD_RULES.md §0 (severity, conf), §18 (rule row schema), HARNESS_DESIGN.md §3.3.6 (example report),
§3.3.7 (convergence signature), §3.3.8 (propose_tree return shape).

Invariants enforced here (so no component can break them):
- a Finding whose governing confidence is U can only be WARN or INFO (CAD_RULES §0: "U rules may only WARN");
- ASM-INT-01 can never be waived (CAD_RULES §10 A1, §14);
- a report with any ERROR or any CHECK-FAIL is never clean (HARNESS_DESIGN §3.3.11: "CHECK-FAIL, never a pass").
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from forge_interfaces.geometry import BBox, Vec3

UNWAIVABLE_RULES = frozenset({"ASM-INT-01"})

# Rule ids: CAD_RULES ids (FDM-OVH-01, ASM-INT-01, PART-VALID-01, EXP-STEP-01), decomposition rules (R-DEC-1),
# interface-validator checks (I1..I8), and the CHECK-FAIL marker.
RULE_ID_RE = re.compile(r"^(?:[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+|I[1-8])$")


class Severity(str, Enum):
    ERROR = "ERROR"   # blocks submit_part (part) and finish("clean") (assembly)
    WARN = "WARN"     # reported, does not block
    INFO = "INFO"     # advice only

    @property
    def rank(self) -> int:
        return {"ERROR": 0, "WARN": 1, "INFO": 2}[self.value]


class Conf(str, Enum):
    V = "V"   # read in the cited source
    S = "S"   # secondary reproduction of a paywalled standard
    D = "D"   # derived by the harness from cited rules
    U = "U"   # unverified: may only WARN or INFO


class Level(str, Enum):
    part = "part"
    asm = "asm"
    exp = "exp"
    plan = "plan"   # planner / interface-designer validators (R-DEC-*, I1-I8, plan-time ASM-ENV-01)


class FailureClass(str, Enum):
    """The builder fixes the FIRST hard failure in this order (HARNESS_DESIGN §3.3.6):
    exec > valid > spec > ports > standards > DFM > local fit."""
    exec = "exec"
    valid = "valid"
    spec = "spec"
    ports = "ports"
    standards = "standards"
    dfm = "dfm"
    local_fit = "local_fit"
    other = "other"

    @property
    def order(self) -> int:
        return list(FailureClass).index(self)


def failure_class(rule_id: str) -> FailureClass:
    """Map a rule id to its builder failure class (prefix convention, CAD_RULES §3-§10)."""
    if rule_id in ("EXEC", "PART-EXEC-01"):
        return FailureClass.exec
    if rule_id.startswith("PART-VALID"):
        return FailureClass.valid
    if rule_id.startswith("PART-SPEC") or rule_id.startswith("PART-HYG"):
        return FailureClass.spec
    if rule_id.startswith("PART-PORT"):
        return FailureClass.ports
    if rule_id.startswith(("FAST-", "FIT-")):
        return FailureClass.standards
    if rule_id.startswith(("FDM-", "CNC-", "SM-", "IM-")):
        return FailureClass.dfm
    if rule_id.startswith("ASM-"):
        return FailureClass.local_fit
    return FailureClass.other


class Finding(BaseModel):
    """One rule result. Serialises to the report.json / checks.json entry shape.

    Measured-value key conventions (used by CheckReport.signature and the convergence detector):
      measured["overlap_mm3"]   ASM-INT-01 / ASM-KEEPOUT-01 common volume
      measured["shortfall_mm"]  ASM-CLR-01 (c_req - min distance), FIT-FDM-01 gap error
    """
    model_config = ConfigDict(extra="forbid")

    rule: str = Field(description="rule id, e.g. FDM-OVH-01, ASM-INT-01, R-DEC-6, I3, CHECK-FAIL")
    severity: Severity
    src: list[str] = Field(description="source keys from CAD_RULES §1, e.g. ['hubs_fdm','uzh_fdm'] or ['harness']")
    conf: Conf = Field(description="confidence of the threshold that fired; U may only WARN/INFO")
    level: Level = Level.part
    targets: list[str] = Field(default_factory=list,
                               description="parts/ports/stubs involved, e.g. ['bottom_shell','stub:pcb']")
    msg: str = ""
    measured: dict[str, Any] = Field(default_factory=dict)
    limit: dict[str, Any] = Field(default_factory=dict)
    at: Vec3 | None = Field(default=None, description="representative location (part or node frame, mm)")
    at_bbox: BBox | None = None
    fix_hint: str | None = None
    method: str | None = Field(default=None, description="e.g. 'occt', 'mesh-checked' (A1 fallback)")
    waived: bool = False
    waiver_reason: str | None = None

    @field_validator("rule")
    @classmethod
    def _rule_id(cls, v: str) -> str:
        if not RULE_ID_RE.match(v):
            raise ValueError(f"bad rule id {v!r}")
        return v

    @field_validator("src", mode="before")
    @classmethod
    def _src_list(cls, v):
        if isinstance(v, str):                       # the design's example report uses "a, b, c"
            v = [s.strip() for s in v.split(",") if s.strip()]
        if not v:
            raise ValueError("every finding must cite at least one source key")
        return v

    @model_validator(mode="after")
    def _invariants(self) -> "Finding":
        if self.conf is Conf.U and self.severity is Severity.ERROR:
            raise ValueError(f"{self.rule}: a U-confidence threshold may only WARN or INFO (CAD_RULES §0)")
        if self.waived and self.rule in UNWAIVABLE_RULES:
            raise ValueError(f"{self.rule} can never be waived")
        return self

    @property
    def blocking(self) -> bool:
        """True if this finding blocks submit_part / finish('clean')."""
        return self.severity is Severity.ERROR and not self.waived

    @property
    def target_key(self) -> str:
        """Canonical target string used by waivers (cad_waive target=...)."""
        return "|".join(sorted(self.targets))

    def fingerprint(self) -> tuple[str, tuple[int, int, int] | None]:
        """(rule_id, location rounded to 1 mm) - the stuck-detector key (HARNESS_DESIGN §3.3.6)."""
        loc = None if self.at is None else tuple(int(round(c)) for c in self.at)
        return (self.rule, loc)


class ValidationResult(BaseModel):
    """Return shape of propose_tree / propose_interfaces (HARNESS_DESIGN §3.3.8):
    {ok, errors[{rule, where, msg, hint}], warnings}."""
    model_config = ConfigDict(extra="forbid")

    findings: list[Finding] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.blocking for f in self.findings)

    def to_tool_payload(self) -> dict:
        def row(f: Finding) -> dict:
            return {"rule": f.rule, "where": f.target_key, "msg": f.msg, "hint": f.fix_hint}
        return {"ok": self.ok,
                "errors": [row(f) for f in self.findings if f.blocking],
                "warnings": [row(f) for f in self.findings if f.severity is Severity.WARN]}


class CheckReport(BaseModel):
    """Every rule result for one subject (a part build, an assembly node, or an exported file).
    Written as parts/<p>/report.json (via BuildReport) and out/checks.json (via AssemblyReport)."""
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(description="part name, node name, or file path")
    level: Level
    findings: list[Finding] = Field(default_factory=list)
    check_fail: list[str] = Field(default_factory=list,
                                  description="checks that could not be evaluated (e.g. OCCT and mesh boolean both "
                                              "failed). Any entry makes the report NOT clean - never a pass.")
    rules_version: str | None = Field(default=None, description="rules.lock version, e.g. rules-2026.11.26-draft1")
    profile: str | None = Field(default=None, description="printer profile id + 'calibrated'/'default'")
    meta: dict[str, Any] = Field(default_factory=dict, description="component-private extras")

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.blocking]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.WARN]

    @property
    def infos(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.INFO]

    @property
    def is_clean(self) -> bool:
        """0 ERROR and 0 CHECK-FAIL. (ASM-INT-01 cannot be waived, so a clean report has no overlap.)"""
        return not self.errors and not self.check_fail

    def signature(self) -> tuple[int, float, float, int]:
        """(n_ERROR, total_overlap_mm3, total_clearance_shortfall_mm, n_WARN): lexicographic, must strictly
        decrease between integrator rounds (HARNESS_DESIGN §3.3.7). CHECK-FAILs count as ERRORs."""
        errs = self.errors
        overlap = sum(float(f.measured.get("overlap_mm3", 0.0)) for f in errs)
        short = sum(float(f.measured.get("shortfall_mm", 0.0)) for f in errs)
        return (len(errs) + len(self.check_fail), overlap, short, len(self.warnings))

    def first_hard_failure(self) -> Finding | None:
        """The failure the builder should fix next: by FailureClass order, then severity, then magnitude."""
        def mag(f: Finding) -> float:
            for k in ("overlap_mm3", "shortfall_mm", "area_mm2"):
                if k in f.measured:
                    try:
                        return -float(f.measured[k])
                    except (TypeError, ValueError):
                        pass
            return 0.0
        errs = self.errors
        if not errs:
            return None
        return min(errs, key=lambda f: (failure_class(f.rule).order, f.severity.rank, mag(f)))
