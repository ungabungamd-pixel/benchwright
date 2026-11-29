"""Drift guards: the rule rows and tables must keep matching the source of truth, CAD_RULES.md (read-only, in
LOCAL_HARNESS). Each test parses the markdown itself - rule tables §3-§11, sources §1, profile §2, tables §12, the
§18 example row - and compares it with the YAML. Deliberate encoding choices are listed explicitly below."""
from __future__ import annotations

import math
import re

import pytest
import yaml

from cadforge import profiles as P
from cadforge import rules as R
from cadforge import tables as T
from forge_interfaces import env

DOC = env.local_harness() / "CAD_RULES.md"
if not DOC.is_file():
    pytest.skip(f"CAD_RULES.md not found at {DOC} (set LOCAL_HARNESS)", allow_module_level=True)
TEXT = DOC.read_text(encoding="utf-8")
ID_RE = re.compile(r"[A-Z]+(-[A-Z0-9]+)+-\d\d")


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("**", "").replace("`", "")).strip()


def section(start: str, end: str) -> str:
    return TEXT.split(start, 1)[1].split(end, 1)[0]


def doc_rows() -> dict[str, dict]:
    rows = {}
    for line in TEXT.splitlines():
        if not line.startswith("|"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if ID_RE.fullmatch(c[0]):
            rows[c[0]] = {"alias": None, "rule": c[1], "thr": c[2], "applies": c[3], "check": c[4], "src": c[5],
                          "conf": c[6]}
        elif len(c) > 1 and ID_RE.fullmatch(c[1]):
            rows[c[1]] = {"alias": c[0], "rule": c[2], "thr": c[3], "applies": None, "check": c[4], "src": c[5],
                          "conf": c[6]}
    return rows


ROWS = doc_rows()
SOURCES = yaml.safe_load((R.RULES_DIR / "_sources.yaml").read_text(encoding="utf-8"))
S1_KEYS = re.findall(r"^\| `([a-z0-9_]+)` \|", section("## 1. Sources", "\n## 2."), re.M)


def test_version_matches_doc():
    assert f"Version `{R.RULES_VERSION}`" in TEXT


def test_rule_ids_match_doc(rules):
    assert len(ROWS) == 69
    assert set(rules) == set(ROWS)


@pytest.mark.parametrize("rid", sorted(ROWS))
def test_statement_and_conf_copied_verbatim(rules, rid):
    assert rules[rid].statement == clean(ROWS[rid]["rule"])
    assert rules[rid].conf == clean(ROWS[rid]["conf"])


@pytest.mark.parametrize("rid", sorted(ROWS))
def test_alias(rules, rid):
    assert rules[rid].alias == ROWS[rid]["alias"]


def test_aliases_are_a0_to_a16(rules):
    want = ["A0", "A1", "A2", "A3", "A4", "A4b"] + [f"A{i}" for i in range(5, 17)]
    assert sorted(R.by_alias(rules), key=lambda a: (int(re.sub(r"\D", "", a)), a)) == want


# CAD_RULES "Applies to" -> (process, level). "metal" has no process of its own: machined (cnc) or sheet metal.
APPLIES = {
    "all · part": (["all"], "part"), "fdm · part": (["fdm"], "part"), "fdm, im · part": (["fdm", "im"], "part"),
    "cnc, metal · part": (["cnc", "sheet"], "part"), "all · asm": (["all"], "asm"),
    "cnc, all blind holes · asm": (["all"], "asm"), "metal bolted joints · asm": (["cnc", "sheet"], "asm"),
    "fdm · asm (declared fit mates)": (["fdm"], "asm"), "cnc · asm": (["cnc"], "asm"), "cnc · part": (["cnc"], "part"),
    "sheet · part": (["sheet"], "part"), "im · part": (["im"], "part"),
}


@pytest.mark.parametrize("rid", sorted(ROWS))
def test_applies_to(rules, rid):
    r, d = rules[rid], ROWS[rid]
    procs = [p.value for p in r.process]
    if d["applies"] is None:            # §10 / §11 tables: every (sub)assembly level / exported files
        assert (procs, r.level.value) == (["all"], "exp" if rid.startswith("EXP-") else "asm")
    else:
        assert (procs, r.level.value) == APPLIES[d["applies"]]


# Source keys the rows carry beyond the keys named in the Source cell, and why.
EXTRA_SRC = {
    "PART-HYG-01": {"cadquery_changes"},              # "CadQuery 2.8 changes.md" (no §1 key)
    "FAST-CSK-01": {"iso10642"},                      # "ISO 10642 (not yet tabulated)" (no §1 key)
    "EXP-FCSTD-01": {"freecad_testcore"},             # "FreeCAD TestCore.py 1.0/1.1" (no §1 key)
    "ASM-FAST-01": {"din974", "mh31", "nordlock", "ejot_pt", "cnck", "shigley"},   # "FAST-* sources"
}


def _doc_src(cell: str) -> list[str]:
    hits = []
    for k in S1_KEYS:
        m = re.search(rf"(?<![a-z0-9_]){re.escape(k)}(?![a-z0-9_])", cell)
        if m:
            hits.append((m.start(), k))
    return [k for _, k in sorted(hits)]


@pytest.mark.parametrize("rid", sorted(ROWS))
def test_sources(rules, rid):
    doc = _doc_src(ROWS[rid]["src"])
    src = rules[rid].src
    assert src[:len(doc)] == doc
    assert set(src[len(doc):]) == EXTRA_SRC.get(rid, set())


def test_source_registry_matches_s1():
    s1 = {k for k, v in SOURCES.items() if v["cad_rules_s1"]}
    assert s1 == set(S1_KEYS) and len(S1_KEYS) == 38
    for line in section("## 1. Sources", "\n## 2.").splitlines():
        m = re.match(r"\| `([a-z0-9_]+)` \| (.*) \| (.*) \|$", line)
        if m:
            assert SOURCES[m.group(1)]["urls"] == re.findall(r"https?://[^\s,)]+", m.group(2))
    assert {k for k, v in SOURCES.items() if not v["cad_rules_s1"]} == \
        {"cadquery_changes", "iso10642", "freecad_testcore", "coupon"}


# --------------------------------------------------------------------------- numbers: YAML <-> doc, both directions
_IDENT = re.compile(r"[A-Z]+(?:-[A-Z0-9]+)+-\d\d|§[\d.]+|\b(?:ISO|DIN|ASME|EN)\s?[\d.-]+(?:-\d)?|"
                    r"\b[A-Z]+\d+[a-z]?\b|\b[a-z]\d\b|2768-m|\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?\s?%")
_NUM = re.compile(r"(?<![A-Za-z0-9_.])-?\d+(?:\.\d+)?(?:e-?\d+)?")


def _nums(s: str) -> set[float]:
    return {abs(float(m)) for m in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", s.replace("−", "-"))}


def _strict_nums(s: str) -> set[float]:
    s = _IDENT.sub(" ", s.replace("−", "-"))
    return {abs(float(m)) for m in _NUM.findall(s)}


def _leaves(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _leaves(v)
    elif isinstance(o, list):
        for v in o:
            yield from _leaves(v)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        yield abs(float(o))


def _has(x: float, pool: set[float]) -> bool:
    return any(math.isclose(x, y, rel_tol=0, abs_tol=1e-12) for y in pool)


# param literals that do not appear verbatim in the doc row, with the reason
IMPLICIT = {
    ("SM-BENDR-01", "min_r_t"): "R < T is 1 x T",
    ("SM-HOLE-01", "min_hole_t"): "Ø < T is 1 x T",
    ("SM-TAB-01", "notch_t"): "max(T, 1.016) is 1 x T",
    ("SM-TAB-01", "hem_id_t"): "hem ID < T is 1 x T",
    ("IM-BOSS-01", "protolabs_wall_t"): "Protolabs 40-60 % as fractions",
    ("EXP-STEP-01", "volume_rel_tol"): "±0.1 % as a fraction",
    ("ASM-ACCESS-01", "volume_max_mm3"): "'intersects any part' uses the A1 volume threshold 1e-3",
}


@pytest.mark.parametrize("rid", sorted(ROWS))
def test_every_param_number_appears_in_the_doc_row(rules, rid):
    pool = _nums(" ".join(v for v in ROWS[rid].values() if v))
    missing = [(k, x) for k, v in rules[rid].params.items() if not isinstance(v, str) for x in _leaves(v)
               if not _has(x, pool) and (rid, k) not in IMPLICIT]
    assert not missing, missing


# threshold-column numbers that are not a threshold value of the row, with the reason
NOT_THRESHOLDS = {
    "ASM-CONTACT-01": {0.2: "±0.2 print accuracy, explanatory"},
    "ASM-MOTION-01": {0.0: "example pose 'lid seats at 0°'"},
    "ASM-STACK-01": {0.0: "'nominal - Σ tol < 0' -> '< -eps'"},
    "EXP-STEP-01": {0.1: "±0.1 % -> volume_rel_tol 0.001"},
    "FDM-OVH-01": {0.707: "-sin(45°), derived from overhang_max_deg"},
    "FDM-SNAP-01": {0.67: "equivalent form y·h/(0.67·l²) of 1.5·h·y/l²", 1.0: "'1 − μ·tan α' in the W formula"},
    "IM-DRAFT-01": {0.0: "'0 < draft': zero draft is ALSO an error here (safe reading)",
                    90.0: "draft = 90° − acos(...) formula"},
    "IM-RAD-01": {1.5: "'(1.5 t)' = inside R + t at the 0.5 t minimum"},
    "IM-BOSS-01": {40.0: "Protolabs 40-60 % (protolabs_wall_t)", 60.0: "Protolabs 40-60 %"},
}


@pytest.mark.parametrize("rid", sorted(ROWS))
def test_every_threshold_number_is_encoded(rules, rid):
    r = rules[rid]
    pool = set(_leaves(R.thresholds(r)))
    for expr in r.sev.values():
        pool |= {abs(float(x)) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", expr)}
    missing = sorted(x for x in _strict_nums(ROWS[rid]["thr"]) if not _has(x, pool)
                     and x not in NOT_THRESHOLDS.get(rid, {}))
    assert not missing, (missing, ROWS[rid]["thr"])


def test_s18_example_row(rules):
    """CAD_RULES §18: the machine-readable example row for FDM-OVH-01."""
    ex = yaml.safe_load(re.search(r"## 18\..*?```yaml\n(.*?)```", TEXT, re.S).group(1))[0]
    r = rules["FDM-OVH-01"]
    assert ex["id"] == r.id and ex["level"] == r.level.value and ex["process"] == [p.value for p in r.process]
    assert ex["params"] == r.params and ex["check"] == r.check and ex["src"] == r.src
    assert r.conf.startswith(ex["conf"])             # §18 abbreviates the §4 conf cell, which the row carries in full
    assert ex["waivable"] == r.waivable and ex["fix_hint"] == r.fix_hint
    assert ex["sev"] == {"ERROR": "overhang_area_mm2 > 1.0"}
    assert r.sev[R.Severity.ERROR] == "overhang_area_mm2 > min_area_mm2" and r.params["min_area_mm2"] == 1.0
    assert ex["tests"][0] == r.tests[0] == "golden/test_overhang_angles.py"


def test_only_asm_int_01_is_unwaivable(rules):
    assert {rid for rid, r in rules.items() if not r.waivable} == {"ASM-INT-01"}


def test_u_rows_in_doc_never_error(rules):
    u = {rid for rid, d in ROWS.items() if clean(d["conf"]).startswith("U")}
    assert u == {"FAST-CSK-01", "FAST-LT-01", "FAST-PRELOAD-01", "ASM-HOLEPAT-01"}
    assert all(R.Severity.ERROR not in rules[rid].sev for rid in u)


# --------------------------------------------------------------------------- §2 profile
def test_profile_matches_s2_block():
    block = re.search(r"```yaml\n(# cadforge/profiles/fdm_default\.yaml.*?)```", TEXT, re.S).group(1)
    doc = yaml.safe_load(block)
    prof = P.load_profile()
    assert {k: prof[k] for k in doc} == doc
    assert "(0.4 mm nozzle)" in block and prof["nozzle"] == 0.4
    # conf letters from the comments: '# prusa_kb, V', '# U (derived ...)', '# PLACEHOLDER (U)', '(D)' ...
    no_letter = {"hole_comp_radius"}                  # CAD_RULES gives none; the harness default 0.0 is D
    path = []
    for line in block.splitlines():
        m = re.match(r"^(\s*)([a-z_]+):\s*([^#]*?)\s*(?:#\s*(.*))?$", line)
        if not m:
            continue
        depth = len(m.group(1)) // 2
        path = path[:depth] + [m.group(2)]
        if not m.group(3):
            continue
        key = ".".join(path)
        letter = re.search(r"(?<![A-Za-z])([VSDU])(?![A-Za-z])", m.group(4) or "")
        if key in no_letter:
            assert letter is None
            continue
        assert letter, key
        assert P.profile_conf(prof, key).value == letter.group(1), key


# --------------------------------------------------------------------------- §12 tables
def _md_rows(sec: str) -> list[list[str]]:
    out = []
    for line in sec.splitlines():
        if line.startswith("|") and not re.match(r"\|\s*-", line):
            out.append([c.strip() for c in line.strip().strip("|").split("|")])
    return out[1:]                                      # drop the header row


def _f(s: str):
    s = s.replace("−", "-").replace("+", "").strip()
    return None if s in ("–", "-", "") else float(s)


def test_fastener_table_matches_s12_1():
    rows = _md_rows(section("### 12.1", "- ISO 4762 preferred"))
    fast = T.load_tables()["fasteners"]
    assert [r[0] for r in rows] == T.fastener_sizes()
    for size, P_, tap, clr, head, cb, nut, ins, conf in rows:
        y = fast[size]
        assert (y["P"], y["tap"]) == (_f(P_), _f(tap))
        assert [y["clr"][k] for k in ("fine", "medium", "coarse")] == [_f(x) for x in clr.split("/")]
        assert [y["head"]["dk"], y["head"]["k"]] == [_f(x) for x in head.split("/")]
        assert [y["cbore"]["din974"], y["cbore"]["mh"], y["cbore"]["depth"]] == [_f(x) for x in cb.split("/")]
        assert [y["nut"]["s"], y["nut"]["m"]] == [_f(x) for x in nut.split("/")]
        assert [y["insert"][k] for k in ("hole", "min_wall", "L_std", "L_short")] == [_f(x) for x in ins.split("/")]
        insert_conf = T.table_value(f"fasteners.{size}.insert.hole")[1].value
        if "suspect" in conf:
            assert size == "M8" and insert_conf == "U"
        else:
            assert conf == "S (insert V)" and insert_conf == "V"
        assert T.table_value(f"fasteners.{size}.clr.medium")[1].value == "S"


def test_lengths_stock_and_fdm_cbore_rule_match_s12_1():
    sec = section("### 12.1", "### 12.2")
    lens = re.search(r"preferred lengths used by FAST-LEN-01 / AF-2: `(\[.*?\])` \((\w)\)", sec)
    assert T.standard_lengths() == yaml.safe_load(lens.group(1)) and lens.group(2) == "S"
    assert "ISO 4762 M2.5 / M3 / M4; CNC Kitchen M3x5.7 inserts; ISO 4032 M3 / M4 nuts" in sec
    assert "FDM counterbore default: `max(din974, mh)`" in sec


def test_self_tap_matches_s12_2():
    sec = section("### 12.2", "### 12.3")
    st = T.load_tables()["self_tap"]
    assert f"`pilot = {st['pilot_factor']}·d` (option {st['pilot_factor_high_strength']}·d" in sec
    assert f"`boss_od_min = {st['boss_od_factor']}·d`" in sec
    assert "TR Fastenings: 2.5-3 × pilot" in sec and st["boss_od_factor_trf_pilot"] == [2.5, 3.0]
    assert f"`engagement_min = {st['engagement_factor']:g}·d`" in sec
    assert "Conf V" in sec and st["conf"] == "V"


def test_insert_od_matches_s12_3():
    sec = section("### 12.3", "### 12.4")
    od = re.search(r"M3x5\.7 ≈ ([\d.]+)", sec).group(1)
    assert T.load_tables()["fasteners"]["M3"]["insert"]["od_std"] == float(od)


def test_iso286_matches_s12_4():
    sec = section("### 12.4", "- **Preferred fits**")
    rows = _md_rows(sec)
    head = [c.strip() for c in sec.splitlines()[[i for i, l in enumerate(sec.splitlines()) if l.startswith("| Band")][0]]
            .strip().strip("|").split("|")][1:]
    iso = T.load_tables()["iso286"]
    for row in rows:
        band, cells = row[0], row[1:]
        for zone, cell in zip(head, cells):
            u = "**U**" in cell
            up, low = (_f(x) for x in cell.replace("**U**", "").split("/"))
            group = "holes" if zone[0].isupper() else "shafts"
            assert iso[group][zone][band] == [up, low], (zone, band)
            assert (band in iso["unverified"].get(zone, [])) is u, (zone, band)


def test_iso286_golden_examples_in_doc():
    sec = section("### 12.4", "### 12.5")
    n = r"(\d+\.\d+)"
    m = re.search(rf"Ø8 H7/g6 → hole {n}-{n}, shaft {n}-{n}, clearance \+{n}…\+{n}", sec)
    f = T.iso286_fit("H7/g6", 8)
    assert f["hole_mm"] + f["shaft_mm"] + [f["c_min"], f["c_max"]] == [float(x) for x in m.groups()]
    m = re.search(rf"Ø8 H7/p6 → clearance −{n}…{n} \(interference\)", sec)
    f = T.iso286_fit("H7/p6", 8)
    assert [f["c_min"], f["c_max"], f["category"]] == [-float(m.group(1)), float(m.group(2)), "interference"]


def test_iso286_preferred_fits_match_doc():
    line = re.search(r"\*\*Preferred fits\*\*: (.*)\n", TEXT).group(1)
    doc = {}
    for part in line.split(" · "):
        fit, name = part.split(" ", 1)
        doc[fit] = re.sub(r"\s*\(u6 not tabulated; U\)\.?$", "", name).rstrip(".")
    assert {k: v["name"] for k, v in T.load_tables()["iso286"]["preferred_fits"].items()} == doc


def test_iso2768_matches_s12_5():
    sec = section("### 12.5", "### 12.6")
    rows = _md_rows(sec)
    tab = T.load_tables()["iso2768"]
    head = [c.strip() for c in [l for l in sec.splitlines() if l.startswith("| Class")][0].strip().strip("|").split("|")][1:]
    assert head == list(tab["bands"])
    for cls, *vals in rows:
        assert [tab["classes"][cls][b] for b in head] == [_f(v) for v in vals]
