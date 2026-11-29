"""A15/A16 judges: EXP-STEP-01 on a real CadQuery STEP round trip of E1 (export, importStep, match leaves by
volume + centroid, re-run A1-A3), and EXP-FCSTD-01 on FreeCAD solve summaries (freecad.fcstd_summary shape)."""
from __future__ import annotations

import cadquery as cq
import pytest

from forge_interfaces.findings import Severity

from cadforge.checks import ExportContext, run_export_checks
from cadforge.checks import geom as G
from cadforge.checks.refs import refs as R


def roundtrip(placed: dict, tmp_path) -> dict:
    assy = cq.Assembly(name="e1")
    for n, s in placed.items():
        assy.add(G.as_cq(s), name=n)
    p = tmp_path / "e1.step"
    assy.export(str(p))
    back = cq.Assembly.importStep(str(p))
    return {name: shape.moved(loc) for shape, name, loc, _c in back}


@pytest.fixture(scope="module")
def e1():
    return R.e1()


def _run(asm, back, prod_rules, fc=None):
    ctx = ExportContext(asm=asm, reimported=back, fcstd=fc)
    return run_export_checks(ctx, {k: v for k, v in prod_rules.items()
                                   if k in ("EXP-STEP-01", "ASM-INT-01", "ASM-CONTACT-01", "ASM-CLR-01")})


def test_step_roundtrip_of_a_clean_reference_is_clean(e1, tmp_path, prod_rules):
    asm = e1.asm_ctx()
    back = roundtrip(asm.solids, tmp_path)
    assert len(back) == 6 and all(name.startswith("e1/") for name in back)      # labels are NOT used for matching
    rep = _run(asm, back, prod_rules)
    assert rep.is_clean, [f.msg for f in rep.findings] + rep.check_fail


def test_moved_leaf_after_export_is_caught(e1, tmp_path, prod_rules):
    asm = e1.asm_ctx()
    back = roundtrip(asm.solids, tmp_path)
    k = next(n for n in back if n.endswith("so1"))
    back[k] = G.move(back[k], G.translation((0, 0, 0.01)))
    f = [x for x in _run(asm, back, prod_rules).findings if x.rule == "EXP-STEP-01"]
    assert f and f[0].severity is Severity.ERROR


def test_lost_leaf_is_caught(e1, tmp_path, prod_rules):
    asm = e1.asm_ctx()
    back = roundtrip(asm.solids, tmp_path)
    back.pop(next(n for n in back if n.endswith("top")))
    f = [x for x in _run(asm, back, prod_rules).findings if x.rule == "EXP-STEP-01"]
    assert f and f[0].severity is Severity.ERROR and f[0].measured["leaf_count_diff"] == -1


def test_verdict_change_on_reimport_is_caught(tmp_path, prod_rules):
    """A clash the verified assembly does not have appears in the re-imported solids -> verdict_changed."""
    good = R.e1()
    bad = R.e1(place_kw={"so0": R.T_(z=-0.5)})
    back = {f"x/{n}": s for n, s in bad.placed().items()}
    f = [x for x in _run(good.asm_ctx(), back, prod_rules).findings if x.rule == "EXP-STEP-01"]
    assert f and f[0].severity is Severity.ERROR


def test_no_reimport_is_check_fail(e1, prod_rules):
    rep = _run(e1.asm_ctx(), {}, prod_rules)
    assert any(c.startswith("EXP-STEP-01") for c in rep.check_fail) and not rep.is_clean


@pytest.mark.parametrize("fc,want", [
    ({"solve_rc": 0, "max_move": 0.0, "perturbation_ok": True, "version": "1.0.1"}, []),
    ({"solve_rc": 0, "max_move": 0.0, "perturbation_ok": False, "version": "1.0.1"}, ["ERROR"]),
    ({"solve_rc": 1, "max_move": 0.0, "perturbation_ok": True, "version": "1.0.1"}, ["ERROR"]),
    ({"solve_rc": 0, "max_move": 0.01, "perturbation_ok": True, "version": "1.0.1"}, ["ERROR"]),
    ({"solve_rc": 0, "max_move": 0.0, "perturbation_ok": False, "version": "1.1.4"}, ["WARN"]),   # unverified
])
def test_fcstd_solve_judge(e1, prod_rules, fc, want):
    ctx = ExportContext(asm=e1.asm_ctx(), fcstd=fc)
    rep = run_export_checks(ctx, {"EXP-FCSTD-01": prod_rules["EXP-FCSTD-01"]})
    assert sorted(f.severity.value for f in rep.findings) == want


def test_fcstd_missing_result_is_check_fail(e1, prod_rules):
    rep = run_export_checks(ExportContext(asm=e1.asm_ctx()), {"EXP-FCSTD-01": prod_rules["EXP-FCSTD-01"]})
    assert rep.check_fail and not rep.is_clean
