"""classify(): the expression evaluator, confidence tracking and the U -> WARN cap (CAD_RULES §0)."""
from __future__ import annotations

import pytest

from cadforge import rules as R
from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import Conf, Finding, Level, Severity


def _row(**kw) -> RuleRow:
    base = dict(id="FDM-TEST-01", level="part", process=["fdm"], sev={"ERROR": "x > lim"}, params={"lim": 1.0},
                inputs={"x": "measured"}, check="cadforge.checks.fdm.test", src=["harness"], conf="V")
    base.update(kw)
    return RuleRow.model_validate(base)


def test_first_true_severity_wins():
    r = _row(sev={"ERROR": "x > 2", "WARN": "x > lim", "INFO": "x > 0"})
    assert R.classify(r, {"x": 3}).severity is Severity.ERROR
    assert R.classify(r, {"x": 1.5}).severity is Severity.WARN
    assert R.classify(r, {"x": 0.5}).severity is Severity.INFO
    v = R.classify(r, {"x": -1})
    assert v.ok and v.severity is None and v.conf is Conf.V


def test_unknown_input_is_an_error_not_a_pass():
    with pytest.raises(R.RuleEvalError, match="unknown inputs"):
        R.classify(_row(), {"xx": 3})


def test_missing_input_is_an_error_not_a_pass():
    with pytest.raises(R.RuleEvalError, match="missing input 'x'"):
        R.classify(_row(), {})


def test_short_circuit_allows_irrelevant_inputs_to_be_absent():
    r = _row(sev={"ERROR": "kind == 'a' and x > lim"}, inputs={"kind": "k", "x": "m"})
    assert R.classify(r, {"kind": "b"}).ok


def test_bad_values_raise():
    with pytest.raises(R.RuleEvalError, match="cannot compare"):
        R.classify(_row(), {"x": "3"})
    r = _row(sev={"ERROR": "d[k] > lim"}, inputs={"d": "dict", "k": "key"})
    with pytest.raises(R.RuleEvalError, match="cannot index"):
        R.classify(r, {"d": {"a": 1}, "k": "b"})


def test_u_param_caps_error_to_warn_and_conf_follows_the_threshold():
    r = _row(sev={"ERROR": "x > lim or x < low"}, params={"lim": 1.0, "low": -1.0}, param_conf={"low": "S"})
    assert R.classify(r, {"x": 2}).conf is Conf.V
    assert R.classify(r, {"x": -2}).conf is Conf.S                # the operand that fired decides


def test_value_conf_u_caps_error():
    r = _row(sev={"ERROR": "x > ref"}, params={}, inputs={"x": "m", "ref": "a looked-up table value"})
    v = R.classify(r, {"x": 2, "ref": 1}, value_conf={"ref": "U"})
    assert (v.severity, v.conf, v.capped) == (Severity.WARN, Conf.U, True)
    v = R.classify(r, {"x": 2, "ref": 1}, value_conf={"ref": "S"})
    assert (v.severity, v.conf, v.capped) == (Severity.ERROR, Conf.S, False)
    with pytest.raises(R.RuleEvalError, match="undeclared"):
        R.classify(r, {"x": 2, "ref": 1}, value_conf={"nope": "U"})


def test_method_conf_u_caps_error():
    v = R.classify(_row(), {"x": 2}, method_conf=Conf.U)
    assert v.severity is Severity.WARN and v.capped


def test_dotted_param_conf_applies_to_the_subscripted_value():
    r = _row(sev={"ERROR": "x > lim[m]"}, params={"lim": {"a": 1.0, "b": 1.0}}, param_conf={"lim.b": "U"},
             inputs={"x": "m", "m": "material"})
    assert R.classify(r, {"x": 2, "m": "a"}).severity is Severity.ERROR
    v = R.classify(r, {"x": 2, "m": "b"})
    assert v.severity is Severity.WARN and v.conf is Conf.U


def test_warn_and_info_are_never_capped():
    r = _row(conf="U", sev={"WARN": "x > lim"})
    v = R.classify(r, {"x": 2})
    assert v.severity is Severity.WARN and not v.capped and v.conf is Conf.U


def test_finding_from_verdict_carries_row_metadata(rules):
    v = R.classify(rules["FDM-OVH-01"], {"overhang_area_mm2": 38.2})
    f = R.make_finding(rules["FDM-OVH-01"], v, measured={"area_mm2": 38.2}, at=(0, 38.5, 21))
    assert isinstance(f, Finding)
    assert (f.rule, f.severity, f.conf, f.level) == ("FDM-OVH-01", Severity.ERROR, Conf.V, Level.part)
    assert f.src == ["hubs_fdm", "uzh_fdm", "prusa_kb", "hydra_fff"] and f.blocking
    assert f.fix_hint == "chamfer 45 deg or teardrop; or let AF-3 reorient"
    with pytest.raises(ValueError, match="satisfied"):
        R.make_finding(rules["FDM-OVH-01"], R.classify(rules["FDM-OVH-01"], {"overhang_area_mm2": 0.5}))


def test_capped_finding_is_valid_under_the_finding_invariant(rules):
    """Finding refuses U + ERROR; classify's cap means a check can always build the Finding it gets."""
    v = R.classify(rules["FIT-FDM-01"], {"gap": 0.2, "fit": "press"})
    f = R.make_finding(rules["FIT-FDM-01"], v)
    assert f.severity is Severity.WARN and f.conf is Conf.U and not f.blocking and f.level is Level.asm


def test_asm_int_01_finding_cannot_be_waived(rules):
    v = R.classify(rules["ASM-INT-01"], {"overlap_mm3": 46.73, "press_fit": False, "expected_overlap_mm3": 0.0})
    with pytest.raises(ValueError, match="never be waived"):
        R.make_finding(rules["ASM-INT-01"], v, waived=True)


def test_no_row_can_produce_a_u_error(rules):
    """Static guarantee: no ERROR expression of any row reads a param whose own conf is U."""
    for r in rules.values():
        expr = r.sev.get(Severity.ERROR)
        if not expr:
            continue
        for name in R.expr_names(expr):
            if name in r.params:
                assert R.threshold_conf(r, name) is not Conf.U or name in R.param_refs(r), (r.id, name)


@pytest.mark.parametrize("expr", ["min(a, b) > 1", "abs(-a) == a", "a if b else 0", "(a, b) == (1, 2)",
                                  "a in [1, 2]", "sqrt(a) < 2", "a ** 2 % 3 >= 0", "not a is None", "1 < a <= 2"])
def test_grammar_accepts(expr):
    R.compile_expr(expr)


@pytest.mark.parametrize("expr", ["a.b", "a()", "open('x')", "[x for x in a]", "{1: 2}", "lambda: 1", "a := 1",
                                  "f'{a}'", "min(a, key=b)", "a[1:2]", "b'x' == a"])
def test_grammar_rejects(expr):
    with pytest.raises(R.RuleError):
        R.compile_expr(expr)


def test_expr_names_excludes_functions_and_constants():
    assert R.expr_names("abs(x - y) > tol + eps and pi > 3") == {"x", "y", "tol"}


def test_cap_severity():
    assert R.cap_severity(Severity.ERROR, Conf.U) is Severity.WARN
    assert R.cap_severity(Severity.ERROR, Conf.D) is Severity.ERROR
    assert R.cap_severity(Severity.INFO, Conf.U) is Severity.INFO


# --------------------------------------------------------------------------- NaN is a failed measurement, never a pass
NAN = float("nan")
INF = float("inf")


@pytest.mark.parametrize("rid,values", [
    ("ASM-INT-01", {"overlap_mm3": NAN, "press_fit": False, "expected_overlap_mm3": 0.0}),   # unwaivable A1
    ("FDM-WALL-01", {"t": NAN, "on_load_path": False}),                 # max_tangent_sphere can divide by 0
    ("ASM-CLR-01", {"pair_class": "static", "min_dist": NAN}),
    ("PART-VALID-01", {"n_solids": 1, "is_valid": True, "watertight": True, "volume_mm3": NAN}),
    ("FDM-OVH-01", {"overhang_area_mm2": NAN}),
])
def test_nan_input_raises_instead_of_passing(rules, rid, values):
    with pytest.raises(R.RuleEvalError, match="NaN"):
        R.classify(rules[rid], values)


def test_nan_raises_even_where_the_input_would_not_be_read(rules):
    # FDM-WALL-01 short-circuits on_load_path when t is fine; a NaN anywhere is still a failed measurement
    with pytest.raises(R.RuleEvalError, match="on_load_path"):
        R.classify(rules["FDM-WALL-01"], {"t": 2.0, "on_load_path": NAN})


@pytest.mark.parametrize("value,where", [([1.0, NAN], r"d\[1\]"), ((0.0, (1.0, NAN)), r"d\[1\]\[1\]"),
                                         ({"a": 1.0, "b": {"c": NAN}}, r"d\.b\.c")])
def test_nested_nan_raises(value, where):
    r = _row(sev={"ERROR": "len(d) > lim"}, inputs={"d": "container"})
    with pytest.raises(R.RuleEvalError, match=where):
        R.classify(r, {"d": value})


def test_numpy_nan_raises():
    np = pytest.importorskip("numpy")
    with pytest.raises(R.RuleEvalError, match="NaN"):
        R.classify(_row(), {"x": np.float64("nan")})
    with pytest.raises(R.RuleEvalError, match="NaN"):
        R.classify(_row(), {"x": np.float32("nan")})
    r = _row(sev={"ERROR": "len(d) > lim"}, inputs={"d": "array"})
    with pytest.raises(R.RuleEvalError, match="NaN"):
        R.classify(r, {"d": np.array([1.0, np.nan])})


def test_infinity_is_allowed_and_judged(rules):
    # +-inf is used on purpose: axis_offset = inf when no cylinder exists at a hole port
    pin = dict(port_kind="hole", normal_dot=None, axis_offset=INF, axis_angle_deg=0.0, diameter_error=0.0,
               depth_shortfall=0.0, common_volume_mm3=None)
    assert R.classify(rules["PART-PORT-01"], pin).severity is Severity.ERROR
    assert R.classify(_row(), {"x": -INF}).ok
    assert R.classify(_row(), {"x": INF}).severity is Severity.ERROR


@pytest.mark.parametrize("expr,x", [("x - x > lim", INF),          # inf - inf = NaN inside the expression
                                    ("x * 0 > lim", INF),           # inf * 0 = NaN
                                    ("min(x - x, 5) > lim", INF),   # min() would otherwise drop the NaN silently
                                    ("x / 0 > lim", 1.0),           # ZeroDivisionError -> RuleEvalError
                                    ("x ** 400 > lim", 10.0)])      # OverflowError -> RuleEvalError
def test_nan_or_arithmetic_error_inside_an_expression_raises(expr, x):
    with pytest.raises(R.RuleEvalError):
        R.classify(_row(sev={"ERROR": expr}), {"x": x})


def test_nan_threshold_raises():
    with pytest.raises(R.RuleEvalError, match="threshold lim is NaN"):
        R.classify(_row(params={"lim": NAN}), {"x": 1.0})


def test_nan_path_helper():
    assert R.nan_path(1.0) is None and R.nan_path(INF) is None and R.nan_path(True) is None
    assert R.nan_path("nan") is None and R.nan_path(None) is None
    assert R.nan_path(NAN, "x") == "x" and R.nan_path({"a": [0, NAN]}, "v") == "v.a[1]"


# --------------------------------------------------------------------------- enumerated inputs
_PIN = dict(normal_dot=None, axis_offset=INF, axis_angle_deg=0.0, diameter_error=9.0, depth_shortfall=9.0,
            common_volume_mm3=None)


@pytest.mark.parametrize("kind", ["bore", "boss", "hole_clear", "hole_tap", "hole_selftap", "hole_insert", "cbore",
                                  "nut_trap", "csk", "lip", "groove", "snap_hook", "snap_window", "Hole", "FACE", "",
                                  None, True, 1])
def test_part_port_01_refuses_port_type_names_and_other_values(rules, kind):
    """The forge_interfaces PortType names are NOT the row's vocabulary (face | hole | shaft | keepout): a check that
    passes one must map it; before, every one of these silently satisfied the rule even with axis_offset = inf."""
    with pytest.raises(R.RuleEvalError, match="port_kind"):
        R.classify(rules["PART-PORT-01"], dict(_PIN, port_kind=kind))


def test_part_port_01_enum_covers_port_types_that_are_evidence_classes(rules):
    from forge_interfaces.cad import PortType
    row = rules["PART-PORT-01"]
    assert row.enums["port_kind"] == ["face", "hole", "shaft", "keepout"]
    for pt in (PortType.face, PortType.shaft, PortType.keepout):        # str Enum members equal to a class name
        R.classify(row, dict(_PIN, port_kind=pt, normal_dot=1.0, common_volume_mm3=0.0))
    with pytest.raises(R.RuleEvalError, match="port_kind"):
        R.classify(row, dict(_PIN, port_kind=PortType.bore))
    assert R.classify(row, dict(_PIN, port_kind="hole")).severity is Severity.ERROR       # mapped: judged


@pytest.mark.parametrize("rid,values", [
    ("CNC-WALL-01", {"t": 0.1, "material_class": "aluminium"}),
    ("CNC-WALL-01", {"t": 0.1, "material_class": "Metal"}),
    ("SM-HOLE-01", {"feature": "Hole", "size": 0.1, "t": 1.0}),
    ("SM-TAB-01", {"feature": "slot", "width": 0.1, "t": 1.0}),
    ("FAST-EDGE-01", {"edge_class": "FDM", "ligament": 0.1}),
    ("FAST-EDGE-01", {"edge_class": "sheet", "ligament": 0.1}),
    ("FDM-TEXT-01", {"text_kind": "emboss", "stroke": 0.1, "on_vertical_face": False, "height": 5.0}),
    ("ASM-CLR-01", {"pair_class": "Static", "min_dist": 0.0}),
    ("FAST-ENG-01", {"hole_kind": "tap", "material_class": "steel", "engagement": 0.1, "d": 3.0}),
    ("FIT-ISO286-01", {"nominal_mismatch": 0.0, "axis_offset": 0.0, "axis_angle_deg": 0.0,
                       "declared_category": None, "computed_category": None}),
    ("FIT-ISO286-01", {"nominal_mismatch": 0.0, "axis_offset": 0.0, "axis_angle_deg": 0.0,
                       "declared_category": "Clearance", "computed_category": "Clearance"}),
])
def test_value_outside_the_enum_raises(rules, rid, values):
    with pytest.raises(R.RuleEvalError, match="is not one of"):
        R.classify(rules[rid], values)


def test_enum_values_in_the_vocabulary_still_fire(rules):
    assert R.classify(rules["CNC-WALL-01"], {"t": 0.1, "material_class": "metal"}).severity is Severity.ERROR
    assert R.classify(rules["FAST-EDGE-01"], {"edge_class": "other", "ligament": 0.1}).ok     # no limit: explicit
    assert R.classify(rules["SM-HOLE-01"], {"feature": "hole", "size": 0.1, "t": 1.0}).severity is Severity.ERROR


def test_every_string_compared_input_has_an_enum(rules):
    """Static guarantee over the 69 rows: no input is compared with a string constant without a declared vocabulary,
    and every constant compared is in it."""
    for r in rules.values():
        for expr in r.sev.values():
            consts, _ = R.string_comparisons(expr)
            for name, ss in consts:
                if name in r.inputs:
                    assert name in r.enums and set(ss) <= set(r.enums[name]), (r.id, name, ss)


def test_validate_requires_an_enum_for_string_compared_inputs():
    r = _row(sev={"ERROR": "kind == 'a' and x > lim"}, inputs={"kind": "k", "x": "m"})
    with pytest.raises(R.RuleError, match="declare enums.kind"):
        R.validate_rule(r)
    R.validate_rule(_row(sev={"ERROR": "kind == 'a' and x > lim"}, inputs={"kind": "k", "x": "m"},
                         enums={"kind": ["a", "b"]}))


@pytest.mark.parametrize("kw,match", [
    ({"sev": {"ERROR": "kind == 'embosed' and x > lim"}, "enums": {"kind": ["embossed"]}}, "not in enums.kind"),
    ({"sev": {"ERROR": "kind in ('a', 'z') and x > lim"}, "enums": {"kind": ["a"]}}, "not in enums.kind"),
    ({"sev": {"ERROR": "kind == 'a' and x > lim"}, "enums": {"kind": ["a"], "nope": ["b"]}}, "names no declared"),
    ({"sev": {"ERROR": "kind == 'a' and x > lim"}, "enums": {"kind": []}}, "non-empty"),
    ({"sev": {"ERROR": "kind == 'a' and x > lim"}, "enums": {"kind": ["a", "a"]}}, "distinct"),
    ({"sev": {"ERROR": "kind != other and x > lim"}, "enums": {"kind": ["a"]},
      "inputs": {"kind": "k", "other": "o", "x": "m"}}, "same enums"),
])
def test_validate_refuses_bad_enums(kw, match):
    base = {"inputs": {"kind": "k", "x": "m"}}
    base.update(kw)
    with pytest.raises(R.RuleError, match=match):
        R.validate_rule(_row(**base))


def test_none_is_only_allowed_when_listed():
    r = _row(sev={"ERROR": "kind == 'a' and x > lim"}, inputs={"kind": "k", "x": "m"}, enums={"kind": ["a", None]})
    assert R.classify(r, {"kind": None, "x": 5}).ok
    r2 = _row(sev={"ERROR": "kind == 'a' and x > lim"}, inputs={"kind": "k", "x": "m"}, enums={"kind": ["a"]})
    with pytest.raises(R.RuleEvalError, match="is not one of"):
        R.classify(r2, {"kind": None, "x": 5})
