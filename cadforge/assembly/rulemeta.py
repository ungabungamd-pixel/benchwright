"""Source keys, confidence and default thresholds of the rule ids the assembly engine emits.

The rule library (cadforge.rules, build step P0) is the authority: when `load_rules()` works, a row's `src`,
`conf` and `params` override the defaults below. The defaults are transcribed from CAD_RULES §5, §10, §11
(rules-2026.11.26-draft1) so the engine can run before the YAML exists; every value carries its CAD_RULES source.

Confidence that fires: `conf` here is the confidence of the THRESHOLD, and forge_interfaces.Finding refuses an
ERROR with conf U - so ASM-HOLEPAT-01 (U), the RSS part of ASM-STACK-01 (U) and A16 on FreeCAD >= 1.1 (U) can only
WARN/INFO by construction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from forge_interfaces.findings import Conf, Finding, Level, Severity


@dataclass
class Meta:
    src: list[str]
    conf: Conf
    params: dict[str, Any] = field(default_factory=dict)


# CAD_RULES §10 (A0-A14), §11 (A15-A16), §5 (FAST-* engine checks used by A5). Param names are the ones the P0
# rule rows use (cadforge/rules/*.yaml), so a row overrides exactly the value it names.
DEFAULTS: dict[str, Meta] = {
    "ASM-PLACE-01": Meta(["assemcad", "harness"], Conf.V),
    "ASM-INT-01": Meta(["harness", "assemcad"], Conf.V, {"volume_max_mm3": 1e-3, "press_fit_ratio_min": 0.8,
                                                         "press_fit_ratio_max": 1.2, "fuzzy_value": 1e-5,
                                                         "mesh_tess": 0.01}),
    "ASM-CONTACT-01": Meta(["harness", "prusa_kb"], Conf.D, {"origin_tol": 0.01, "antiparallel_dot_max": -0.99996,
                                                             "distance_tol": 0.01}),
    "ASM-CLR-01": Meta(["prusa_kb", "uzh_fdm", "iso2768"], Conf.D,
                       {"c_static": "${profile.clearance_static}", "c_moving": "${profile.gap_per_side.running}",
                        "c_pcb": "${profile.clearance_pcb}", "machined_margin": 0.1}),
    "ASM-COAX-01": Meta(["harness"], Conf.D, {"offset_max": 0.05, "angle_max_deg": 0.5}),
    "ASM-HOLEPAT-01": Meta(["asme_y14_5"], Conf.U, {"fixed_divisor": 2}),
    "ASM-FAST-01": Meta(["iso4762", "harness"], Conf.S),
    "ASM-DOF-01": Meta(["harness"], Conf.D),
    "ASM-SEQ-01": Meta(["bdk"], Conf.D, {"sweep_steps": 20, "max_insertion_dirs": 2}),
    "ASM-ACCESS-01": Meta(["harness"], Conf.D, {"tool_d_add": 2.0, "tool_length": 60.0, "volume_max_mm3": 1e-3}),
    "ASM-MOTION-01": Meta(["harness"], Conf.D, {"revolute_step_deg": 5.0, "slider_step_mm": 1.0}),
    "ASM-KEEPOUT-01": Meta(["harness"], Conf.D, {"volume_max_mm3": 1e-3, "default_depth": 15.0}),
    "ASM-ENV-01": Meta(["harness"], Conf.D, {"tol": 0.05}),
    "ASM-STACK-01": Meta(["prusa_kb", "iso2768", "shigley"], Conf.D,
                         {"fdm_feature_tol": "${profile.accuracy}", "machined_class": "m"}),
    "ASM-DFA-01": Meta(["bdk"], Conf.D, {"n_ratio_max": 1.5}),
    "ASM-PCB-01": Meta(["harness"], Conf.D, {"wall_clearance": "${profile.clearance_pcb}",
                                             "keepout_center_tol": 0.3}),
    "EXP-STEP-01": Meta(["harness"], Conf.V, {"volume_rel_tol": 1e-3, "placement_tol": 1e-4}),
    "EXP-FCSTD-01": Meta(["harness"], Conf.V, {"move_tol": 1e-6, "verified_freecad": ["1.0"]}),
    "FAST-LEN-01": Meta(["iso4762", "shigley"], Conf.S, {"tip_clear_d": 0.5}),
    "FAST-ENG-01": Meta(["nordlock", "projmat", "ejot_pt", "trf"], Conf.V,
                        {"min_engagement_d": {"steel": 1.0, "cast_iron": 1.5, "aluminium": 2.0,
                                              "plastic_selftap": 2.0}, "insert_margin": 0.5}),
    "FAST-BLIND-01": Meta(["xometry_cnc", "hubs_cnc"], Conf.S, {"tip_clear_d": 0.5, "cnc_tapped_min_d": 1.5,
                                                                "cnc_tapped_info_d": 3.0}),
    "FAST-CBORE-01": Meta(["din974", "mh31"], Conf.S, {"depth_margin": 0.4}),
    "CHECK-FAIL": Meta(["harness"], Conf.D),
}


def _conf_of(text: str) -> Conf:
    head = text.strip().split()[0].strip("(;,/").upper() if text.strip() else "D"
    return Conf(head) if head in Conf.__members__ else Conf.D


class RuleMeta:
    def __init__(self, rules: dict | None = None, profile: dict | None = None) -> None:
        self.rows = rules or {}
        self.profile = profile or {}

    @classmethod
    def load(cls, profile: dict | None = None) -> "RuleMeta":
        """Use cadforge.rules if the P0 YAML exists; else the transcribed defaults (reported in meta)."""
        try:
            from cadforge.rules import load_rules
            return cls(load_rules(), profile)
        except Exception:  # noqa: BLE001 - NotImplementedError until P0 lands, or missing YAML
            return cls({}, profile)

    @property
    def source(self) -> str:
        return "cadforge.rules" if self.rows else "CAD_RULES defaults (cadforge.rules not available)"

    def meta(self, rule: str) -> Meta:
        base = DEFAULTS.get(rule, Meta(["harness"], Conf.D))
        row = self.rows.get(rule)
        if row is None:
            return base
        params = dict(base.params)
        params.update(row.params or {})
        return Meta(list(row.src), _conf_of(row.conf), params)

    def param(self, rule: str, name: str, default: Any = None) -> Any:
        """Row param (else the CAD_RULES default); '${profile.a.b}' references resolve against the profile."""
        v = self.meta(rule).params.get(name, default)
        if isinstance(v, str) and v.startswith("${profile.") and v.endswith("}"):
            cur: Any = self.profile
            for tok in v[len("${profile."):-1].split("."):
                if not isinstance(cur, dict) or tok not in cur:
                    return default
                cur = cur[tok]
            return cur
        if isinstance(v, str) and v.startswith("${"):
            return default
        return v

    def waivable(self, rule: str) -> bool:
        row = self.rows.get(rule)
        return rule != "ASM-INT-01" and (row.waivable if row is not None else True)

    def finding(self, rule: str, severity: Severity, msg: str, targets: list[str], level: Level = Level.asm,
                conf: Conf | None = None, **kw) -> Finding:
        m = self.meta(rule)
        c = conf or m.conf
        if c is Conf.U and severity is Severity.ERROR:
            severity = Severity.WARN          # CAD_RULES §0: U thresholds may only WARN (the model enforces it too)
        return Finding(rule=rule, severity=severity, src=m.src, conf=c, level=level, targets=targets, msg=msg, **kw)
