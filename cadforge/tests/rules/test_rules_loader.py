"""load_rules / validate_rule / rules_lock: the library refuses malformed rows instead of loading them."""
from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml

from cadforge import profiles as P
from cadforge import rules as R
from cadforge import tables as T
from forge_interfaces.cad import RuleRow

FAMILY_COUNTS = {"part": 5, "fdm": 14, "fasteners": 13, "fits": 3, "cnc": 5, "sheet": 7, "im": 4, "asm": 16, "export": 2}


def test_loads_all_69_rows(rules):
    assert len(rules) == 69 == sum(FAMILY_COUNTS.values())
    for fam, n in FAMILY_COUNTS.items():
        rows = yaml.safe_load((R.RULES_DIR / f"{fam}.yaml").read_text(encoding="utf-8"))
        assert len(rows) == n
        assert all(R.FAMILIES[r["id"].split("-")[0]] == fam for r in rows)


def test_every_row_validates_statically(rules):
    sources = yaml.safe_load((R.RULES_DIR / "_sources.yaml").read_text(encoding="utf-8"))
    for fam in FAMILY_COUNTS:
        for raw in yaml.safe_load((R.RULES_DIR / f"{fam}.yaml").read_text(encoding="utf-8")):
            R.validate_rule(RuleRow.model_validate(raw), fam, sources)


def test_check_paths_are_one_function_per_rule(rules):
    paths = [r.check for r in rules.values()]
    assert len(set(paths)) == len(paths)
    assert all(p.split(".")[2] == R.FAMILIES[rid.split("-")[0]] for rid, p in ((r.id, r.check) for r in rules.values()))


def test_every_check_path_resolves(rules):
    """Integration guard for P1: every rule row's `check` must name an existing function (a rule row must never be
    skipped). Until the checks package (another builder) provides them all this is a visible xfail listing the gaps;
    it only passes when all 69 resolve. A module that fails to import counts as unresolved (tests/test_imports.py
    reports the import error itself)."""
    import importlib
    import inspect

    unresolved = []
    for r in sorted(rules.values(), key=lambda r: r.id):
        mod_name, fn = r.check.rsplit(".", 1)
        try:
            mod = importlib.import_module(mod_name)
        except Exception as e:  # noqa: BLE001
            unresolved.append(f"{r.id} -> {r.check} (import failed: {type(e).__name__})")
            continue
        if not inspect.isfunction(getattr(mod, fn, None)):
            unresolved.append(f"{r.id} -> {r.check}")
    if unresolved:
        pytest.xfail(f"{len(unresolved)} of {len(rules)} check paths do not resolve yet (P1): {unresolved}")


def test_tests_listed_in_rows_exist(rules):
    base = Path(__file__).resolve().parents[1]
    for r in rules.values():
        for t in r.tests:
            assert (base / t).is_file(), (r.id, t)


def test_by_alias_and_rules_for(rules):
    a = R.by_alias(rules)
    assert a["A0"].id == "ASM-PLACE-01" and a["A1"].id == "ASM-INT-01" and a["A4b"].id == "ASM-HOLEPAT-01"
    assert a["A15"].id == "EXP-STEP-01" and a["A16"].id == "EXP-FCSTD-01"
    fdm_part = {r.id for r in R.rules_for(rules, "part", "fdm")}
    assert {"PART-VALID-01", "FDM-OVH-01", "FAST-CLR-01", "FAST-SELFTAP-01", "FAST-NUT-01"} <= fdm_part
    assert not fdm_part & {"CNC-WALL-01", "FAST-TAP-01", "SM-BENDR-01", "IM-DRAFT-01", "FAST-ENG-01"}
    cnc_part = {r.id for r in R.rules_for(rules, "part", "cnc")}
    assert {"CNC-WALL-01", "FAST-TAP-01", "FAST-CLR-01"} <= cnc_part and "FDM-WALL-01" not in cnc_part
    asm = {r.id for r in R.rules_for(rules, "asm", "fdm")}
    assert {f"ASM-{x}" for x in ("INT-01", "CLR-01", "PCB-01")} <= asm and "FIT-FDM-01" in asm
    assert "FIT-ISO286-01" not in asm
    assert {r.id for r in R.rules_for(rules, "exp", "fdm")} == {"EXP-STEP-01", "EXP-FCSTD-01"}


# --------------------------------------------------------------------------- malformed rows are refused
@pytest.fixture
def rules_dir(tmp_path):
    d = tmp_path / "rules"
    shutil.copytree(R.RULES_DIR, d, ignore=shutil.ignore_patterns("README*"))
    return d


def _edit(d: Path, fam: str, rid: str, **changes):
    p = d / f"{fam}.yaml"
    rows = yaml.safe_load(p.read_text(encoding="utf-8"))
    for row in rows:
        if row["id"] == rid:
            for k, v in changes.items():
                if v is None:
                    row.pop(k, None)
                else:
                    row[k] = v
    p.write_text(yaml.safe_dump(rows, sort_keys=False, allow_unicode=True), encoding="utf-8")


def test_copy_loads(rules_dir):
    assert len(R.load_rules(rules_dir)) == 69


@pytest.mark.parametrize("fam,rid,changes,match", [
    ("fasteners", "FAST-LT-01", {"sev": {"ERROR": "metal_bolted"}}, "U rule"),                       # pydantic
    ("fdm", "FDM-INS-01", {"sev": {"ERROR": "depth < table_L + depth_margin"}}, "U thresholds"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "t < hard_mn"}}, "unknown names"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "t < hard_min"}}, "never read"),                        # on_load_path
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "t.real < hard_min"}}, "Attribute"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "__import__('os') or t < hard_min or on_load_path"}}, "may be called"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "(lambda: t)() < hard_min or on_load_path"}}, "Lambda|may be called"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "any([x for x in [t]]) or on_load_path or hard_min"}}, "ListComp"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "t < hard_min and on_load_path is True"}}, "only compares with None"),
    ("fdm", "FDM-WALL-01", {"sev": {"ERROR": "t <"}}, "bad expression"),
    ("fdm", "FDM-WALL-01", {"check": "cadforge.checks.asm.wall_thickness"}, "must live in"),
    ("fdm", "FDM-WALL-01", {"src": ["hubs_fdm", "made_up_source"]}, "unknown source"),
    ("fdm", "FDM-WALL-01", {"waivable": False}, "non-waivable"),
    ("fdm", "FDM-WALL-01", {"param_conf": {"no_such_param": "U"}}, "names no param"),
    ("fdm", "FDM-WALL-01", {"inputs": {"t": "x", "on_load_path": "y", "hard_min": "clash"}}, "both params and inputs"),
    ("fdm", "FDM-OVH-01", {"params": {"max_deg_from_vertical": "${profile.no_such_key}", "min_area_mm2": 1.0,
                                      "bed_tol": 0.05, "ceiling_nz": -0.985}}, "unresolvable"),
    ("fdm", "FDM-OVH-01", {"params": {"max_deg_from_vertical": "${env.HOME}", "min_area_mm2": 1.0,
                                      "bed_tol": 0.05, "ceiling_nz": -0.985}}, "bad reference"),
    ("fdm", "FDM-WALL-01", {"conf": "X (bogus)"}, "does not start"),
    ("fdm", "FDM-WALL-01", {"typo_key": 1}, "Extra inputs are not permitted"),                        # pydantic
    ("asm", "ASM-INT-01", {"waivable": True}, "waivable"),                                            # pydantic
    ("asm", "ASM-COAX-01", {"alias": "A1"}, "alias A1"),
    ("part", "PART-PORT-01", {"enums": None}, "declare enums.port_kind"),                             # enums gone
    ("part", "PART-PORT-01", {"enums": {"port_kind": ["face", "hole", "shaft"]}}, "not in enums.port_kind"),
    ("cnc", "CNC-WALL-01", {"enums": {"material_class": ["metal", "plastic"], "metal": ["x"]}}, "names no declared"),
    ("fits", "FIT-ISO286-01", {"enums": {"declared_category": ["clearance", "transition", "interference"]}},
     "same enums"),
])
def test_malformed_row_is_refused(rules_dir, fam, rid, changes, match):
    _edit(rules_dir, fam, rid, **changes)
    with pytest.raises(R.RuleError, match=match):
        R.load_rules(rules_dir)


def test_duplicate_id_refused(rules_dir):
    p = rules_dir / "fdm.yaml"
    rows = yaml.safe_load(p.read_text(encoding="utf-8"))
    p.write_text(yaml.safe_dump(rows + [copy.deepcopy(rows[0])], sort_keys=False), encoding="utf-8")
    with pytest.raises(R.RuleError, match="duplicate"):
        R.load_rules(rules_dir)


def test_row_in_wrong_family_file_refused(rules_dir):
    fdm = yaml.safe_load((rules_dir / "fdm.yaml").read_text(encoding="utf-8"))
    cnc = rules_dir / "cnc.yaml"
    cnc.write_text(yaml.safe_dump(yaml.safe_load(cnc.read_text(encoding="utf-8")) + [fdm[0]], sort_keys=False),
                   encoding="utf-8")
    (rules_dir / "fdm.yaml").write_text(yaml.safe_dump(fdm[1:], sort_keys=False), encoding="utf-8")
    with pytest.raises(R.RuleError, match="belongs in fdm.yaml"):
        R.load_rules(rules_dir)


def test_stray_rule_file_refused(rules_dir):
    (rules_dir / "textbook.yaml").write_text("[]\n", encoding="utf-8")
    with pytest.raises(R.RuleError, match="not a rule family file"):
        R.load_rules(rules_dir)


# --------------------------------------------------------------------------- rules.lock
def test_rules_lock_is_stable_and_versioned(rules):
    a, b = R.rules_lock(rules), R.rules_lock(R.load_rules())
    assert a == b and a.startswith(f"{R.RULES_VERSION} sha256:") and len(a.split("sha256:")[1]) == 64


def test_rules_lock_changes_with_any_threshold(rules):
    base = R.rules_lock(rules)
    changed = dict(rules)
    changed["FDM-WALL-01"] = rules["FDM-WALL-01"].model_copy(update={"params": {**rules["FDM-WALL-01"].params,
                                                                                "hard_min": 0.81}})
    assert R.rules_lock(changed) != base


def test_rules_lock_changes_with_any_table_value(rules):
    tabs = T.load_tables()
    base = R.rules_lock(rules, tabs)
    tabs["fasteners"]["M8"]["insert"]["hole"] = 9.6
    assert R.rules_lock(rules, tabs) != base


def test_rules_lock_pins_the_profile(rules):
    prof = P.load_profile()
    lock = R.rules_lock(rules, profile=prof)
    assert " profile:fdm_default@v1 sha256:" in lock
    prof2 = copy.deepcopy(prof)
    prof2["gap_per_side"]["slip"] = 0.15
    assert R.rules_lock(rules, profile=prof2) != lock
