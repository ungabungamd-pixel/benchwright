"""The checks framework: every production rule row resolves to a check function (or is a known, listed gap), a
check that cannot evaluate is CHECK-FAIL (never a pass), U thresholds cap to WARN, waivers never touch ASM-INT-01."""
from __future__ import annotations

import inspect

import cadquery as cq
import pytest

from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import Severity

from cadforge.checks import AsmContext, CheckFail, applies, resolve, run_asm_checks, run_part_checks
from cadforge.checks.refs import refs as R

# Families whose functions are NOT implemented in Phase 1 (rows resolve to nothing -> CHECK-FAIL when a part of
# that process is checked). Pinned so a new gap cannot appear silently.
UNIMPLEMENTED = {"SM-BEND-01", "SM-BENDR-01", "SM-FLANGE-01", "SM-HOLE-01", "SM-HOLEEDGE-01", "SM-RELIEF-01",
                 "SM-TAB-01", "IM-BOSS-01", "IM-DRAFT-01", "IM-RAD-01", "IM-RIB-01"}


def test_every_production_row_resolves_except_the_listed_gaps(prod_rules):
    missing = set()
    for rid, row in prod_rules.items():
        try:
            fn = resolve(row.check)
            assert inspect.isfunction(fn), rid
        except LookupError:
            missing.add(rid)
    assert missing == UNIMPLEMENTED, f"unexpected resolve gaps: {missing ^ UNIMPLEMENTED}"


def test_unknown_check_path_raises():
    with pytest.raises(LookupError):
        resolve("cadforge.checks.fdm.no_such_check")
    with pytest.raises(ValueError):
        resolve("os.system")


def test_applies_filters_level_and_process(prod_rules):
    assert applies(prod_rules["FDM-WALL-01"], "part", "fdm")
    assert not applies(prod_rules["FDM-WALL-01"], "part", "cnc")
    assert applies(prod_rules["PART-VALID-01"], "part", "cnc")
    assert not applies(prod_rules["ASM-INT-01"], "part", "fdm")


def test_unimplemented_process_is_check_fail_not_pass(part_ctx, prod_rules):
    ctx = part_ctx(cq.Workplane().box(20, 20, 2).val(), process="sheet", material="steel")
    rep = run_part_checks(ctx, prod_rules)
    assert any(c.startswith("SM-") for c in rep.check_fail)
    assert not rep.is_clean


def test_missing_param_is_check_fail(part_ctx, prod_rules):
    row = prod_rules["FDM-HOLE-01"].model_copy(update={"params": {}})
    ctx = part_ctx(cq.Workplane().box(10, 10, 5).faces(">Z").workplane().hole(3).val())
    rep = run_part_checks(ctx, {"FDM-HOLE-01": row})
    assert rep.check_fail and "min_d" in rep.check_fail[0] and not rep.is_clean


def test_crashing_check_is_check_fail(part_ctx, monkeypatch, prod_rules):
    import cadforge.checks.fdm as fdm

    def boom(ctx, rule):
        raise RuntimeError("kernel exploded")
    monkeypatch.setattr(fdm, "hole_min", boom)
    rep = run_part_checks(part_ctx(cq.Workplane().box(10, 10, 5).val()), {"FDM-HOLE-01": prod_rules["FDM-HOLE-01"]})
    assert rep.check_fail == ["FDM-HOLE-01: RuntimeError: kernel exploded"]


def test_u_threshold_caps_error_to_warn(part_ctx, run_rules):
    # the default profile's build_volume is a U placeholder (CAD_RULES §2): an oversize part may only WARN
    ctx = part_ctx(cq.Workplane().box(300, 20, 10).val())
    f = [x for x in run_rules(ctx, "FDM-BED-01").findings if x.rule == "FDM-BED-01"]
    assert len(f) == 1 and f[0].severity is Severity.WARN and f[0].conf.value == "U" and "U threshold" in f[0].msg


def test_waiver_applies_but_never_to_asm_int_01(prod_rules):
    from forge_interfaces.cad import Waiver
    ref = R.e1(place_kw={"so0": R.T_(z=-0.5)})
    ref.node.waivers.append(Waiver(rule_id="ASM-CONTACT-01", target="*", reason="owner accepts"))
    with pytest.raises(ValueError):
        Waiver(rule_id="ASM-INT-01", target="*", reason="no")
    rep = run_asm_checks(ref.asm_ctx(), prod_rules, only={"ASM-INT-01", "ASM-CONTACT-01"})
    contact = [f for f in rep.findings if f.rule == "ASM-CONTACT-01"]
    clash = [f for f in rep.findings if f.rule == "ASM-INT-01"]
    assert contact and all(f.waived for f in contact)
    assert clash and not any(f.waived for f in clash) and not rep.is_clean


def test_findings_carry_rule_severity_measured_limit_source(prod_rules, part_ctx, run_rules):
    s = cq.Workplane("XY").box(30, 20, 10, centered=(True, True, False)).cut(
        cq.Workplane("XY").center(10, 0).circle(0.75).extrude(10)).val()
    f = [x for x in run_rules(part_ctx(s), "FDM-HOLE-01").findings][0]
    assert f.rule == "FDM-HOLE-01" and f.severity is Severity.ERROR
    assert f.measured["d"] == pytest.approx(1.5) and f.src == prod_rules["FDM-HOLE-01"].src
    assert f.conf.value == "V" and f.at is not None


def test_report_profile_and_timings(part_ctx, run_rules):
    rep = run_rules(part_ctx(cq.Workplane().box(10, 10, 5).val()), "PART-VALID-01")
    assert rep.profile and "default" in rep.profile
    assert "PART-VALID-01" in rep.meta["timings_s"]


def test_local_fit_overlap_against_stubs(part_ctx, prod_rules):
    import numpy as np
    ctx = part_ctx(cq.Workplane().box(10, 10, 10, centered=(True, True, False)).val())
    stub = cq.Workplane().box(4, 4, 4, centered=(True, True, False)).val()
    m = np.eye(4)
    m[2, 3] = 8.0                                   # stub sits 2 mm into the top of the part
    ctx.stubs = {"stub:lid": (stub, m.tolist())}
    rep = run_part_checks(ctx, prod_rules, only={"ASM-INT-01"})
    f = [x for x in rep.findings if x.rule == "ASM-INT-01"]
    assert len(f) == 1 and f[0].measured["overlap_mm3"] == pytest.approx(32.0, abs=1e-3)
    assert f[0].level.value == "part" and "stub:lid" in f[0].targets


def test_check_fail_propagates_from_geometry(monkeypatch, prod_rules):
    """OCCT boolean AND mesh fallback failing -> CHECK-FAIL in the assembly report (never a pass)."""
    from cadforge.checks import geom as G
    ref = R.e1(place_kw={"so0": R.T_(z=-0.5)})

    def broken(*a, **k):
        raise CheckFail("interference: OCCT failed (forced) and mesh boolean failed (forced)")
    monkeypatch.setattr(G, "common", broken)
    rep = run_asm_checks(ref.asm_ctx(), prod_rules, only={"ASM-INT-01"})
    assert rep.check_fail and not rep.is_clean


def test_rule_rows_validate_as_rulerows(prod_rules):
    assert all(isinstance(r, RuleRow) for r in prod_rules.values())
    assert prod_rules["ASM-INT-01"].waivable is False
