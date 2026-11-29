"""C0: CAD_RULES §12.1 fasteners.yaml, every value pinned with its source (+ §12.3 insert OD, §15 AF-2 golden)."""
from __future__ import annotations

import math

import pytest

from cadforge import rules as R
from cadforge import tables as T
from forge_interfaces.findings import Conf, Severity

# (size, column path, value). Sources per column (CAD_RULES §1 keys):
#   d, P ........ ISO coarse pitch, via `tap` (physics.wisc.edu / engineeringtoolbox ISO 2306) and `mh31`     S
#   tap ......... tap drill = D - P, `mh31` + `tap`                                                         S
#   clr ......... ISO 273 fine/medium/coarse (H12/H13/H14), `iso273` (AMES, Albany) + `mh31` p.285            S
#   head ........ ISO 4762 dk / k, `iso4762` (engineersedge)                                                 S
#   cbore ....... DIN 974-1 (`din974`, AMES) and Machinery's Handbook (`mh31` via AMES); depth = k + 0.4 (D)  S/D
#   nut ......... ISO 4032 s / m, `iso4032` (wermac)                                                         S
#   insert ...... CNC Kitchen hole / min_wall / L_std / L_short, `cnck` (3DJake)                             V (M8 U)
PINS = [
    # M2
    ("M2", "d", 2.0), ("M2", "P", 0.40), ("M2", "tap", 1.60),
    ("M2", "clr.fine", 2.2), ("M2", "clr.medium", 2.4), ("M2", "clr.coarse", 2.6),
    ("M2", "head.dk", 3.8), ("M2", "head.k", 2.0),
    ("M2", "cbore.din974", None), ("M2", "cbore.mh", 4.40), ("M2", "cbore.depth", 2.4),
    ("M2", "nut.s", 4.0), ("M2", "nut.m", 1.6),
    ("M2", "insert.hole", 3.2), ("M2", "insert.min_wall", 1.3), ("M2", "insert.L_std", 3.0),
    ("M2", "insert.L_short", None),
    # M2.5
    ("M2.5", "d", 2.5), ("M2.5", "P", 0.45), ("M2.5", "tap", 2.05),
    ("M2.5", "clr.fine", 2.7), ("M2.5", "clr.medium", 2.9), ("M2.5", "clr.coarse", 3.1),
    ("M2.5", "head.dk", 4.5), ("M2.5", "head.k", 2.5),
    ("M2.5", "cbore.din974", None), ("M2.5", "cbore.mh", 5.40), ("M2.5", "cbore.depth", 2.9),
    ("M2.5", "nut.s", 5.0), ("M2.5", "nut.m", 2.0),
    ("M2.5", "insert.hole", 4.0), ("M2.5", "insert.min_wall", 1.6), ("M2.5", "insert.L_std", 4.0),
    ("M2.5", "insert.L_short", None),
    # M3
    ("M3", "d", 3.0), ("M3", "P", 0.50), ("M3", "tap", 2.50),
    ("M3", "clr.fine", 3.2), ("M3", "clr.medium", 3.4), ("M3", "clr.coarse", 3.6),
    ("M3", "head.dk", 5.5), ("M3", "head.k", 3.0),
    ("M3", "cbore.din974", 6.5), ("M3", "cbore.mh", 6.50), ("M3", "cbore.depth", 3.4),
    ("M3", "nut.s", 5.5), ("M3", "nut.m", 2.4),
    ("M3", "insert.hole", 4.0), ("M3", "insert.min_wall", 1.6), ("M3", "insert.L_std", 5.7),
    ("M3", "insert.L_short", 3.0),
    ("M3", "insert.od_std", 4.6),                      # §12.3 "M3x5.7 ≈ 4.6 (cnck)" - U
    # M4
    ("M4", "d", 4.0), ("M4", "P", 0.70), ("M4", "tap", 3.30),
    ("M4", "clr.fine", 4.3), ("M4", "clr.medium", 4.5), ("M4", "clr.coarse", 4.8),
    ("M4", "head.dk", 7.0), ("M4", "head.k", 4.0),
    ("M4", "cbore.din974", 8.0), ("M4", "cbore.mh", 8.25), ("M4", "cbore.depth", 4.4),
    ("M4", "nut.s", 7.0), ("M4", "nut.m", 3.2),
    ("M4", "insert.hole", 5.6), ("M4", "insert.min_wall", 2.1), ("M4", "insert.L_std", 8.1),
    ("M4", "insert.L_short", 4.0),
    # M5
    ("M5", "d", 5.0), ("M5", "P", 0.80), ("M5", "tap", 4.20),
    ("M5", "clr.fine", 5.3), ("M5", "clr.medium", 5.5), ("M5", "clr.coarse", 5.8),
    ("M5", "head.dk", 8.5), ("M5", "head.k", 5.0),
    ("M5", "cbore.din974", 10.0), ("M5", "cbore.mh", 9.75), ("M5", "cbore.depth", 5.4),
    ("M5", "nut.s", 8.0), ("M5", "nut.m", 4.7),
    ("M5", "insert.hole", 6.4), ("M5", "insert.min_wall", 2.6), ("M5", "insert.L_std", 9.5),
    ("M5", "insert.L_short", 5.8),
    # M6
    ("M6", "d", 6.0), ("M6", "P", 1.00), ("M6", "tap", 5.00),
    ("M6", "clr.fine", 6.4), ("M6", "clr.medium", 6.6), ("M6", "clr.coarse", 7.0),
    ("M6", "head.dk", 10.0), ("M6", "head.k", 6.0),
    ("M6", "cbore.din974", 11.0), ("M6", "cbore.mh", 11.25), ("M6", "cbore.depth", 6.4),
    ("M6", "nut.s", 10.0), ("M6", "nut.m", 5.2),
    ("M6", "insert.hole", 8.0), ("M6", "insert.min_wall", 3.3), ("M6", "insert.L_std", 12.7),
    ("M6", "insert.L_short", None),
    # M8 (insert row suspect per CAD_RULES: U)
    ("M8", "d", 8.0), ("M8", "P", 1.25), ("M8", "tap", 6.80),
    ("M8", "clr.fine", 8.4), ("M8", "clr.medium", 9.0), ("M8", "clr.coarse", 10.0),
    ("M8", "head.dk", 13.0), ("M8", "head.k", 8.0),
    ("M8", "cbore.din974", 15.0), ("M8", "cbore.mh", 14.25), ("M8", "cbore.depth", 8.4),
    ("M8", "nut.s", 13.0), ("M8", "nut.m", 6.8),
    ("M8", "insert.hole", 9.7), ("M8", "insert.min_wall", 3.3), ("M8", "insert.L_std", 12.7),
    ("M8", "insert.L_short", None),
]
SIZES = ["M2", "M2.5", "M3", "M4", "M5", "M6", "M8"]
LENGTHS = [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40]          # ISO 4762 preferred lengths, `iso4762`, S


def _get(row: dict, path: str):
    v = row
    for k in path.split("."):
        v = v[k]
    return v


@pytest.fixture(scope="module")
def fast():
    return T.load_tables()["fasteners"]


@pytest.mark.parametrize("size,path,expected", PINS, ids=[f"{s}.{p}" for s, p, _ in PINS])
def test_pinned_value(fast, size, path, expected):
    assert _get(fast[size], path) == expected
    if expected is not None:
        assert T.resolve_table_ref(f"fasteners.{size}.{path}") == expected


def test_sizes_in_order(fast):
    assert T.fastener_sizes(fast) == SIZES


def test_every_value_is_pinned(fast, leaves):
    """Completeness: a value added to the YAML without a golden pin fails here."""
    in_yaml = {f"{s}.{p}": v for s in SIZES for p, v in leaves(
        {k: v for k, v in fast[s].items() if k != "provenance"}).items()}
    pinned = {f"{s}.{p}": v for s, p, v in PINS if v is not None}
    assert in_yaml == pinned
    # blank cells ("–" in CAD_RULES) are pinned as None by test_pinned_value


def test_blank_cells_raise(fast):
    with pytest.raises(KeyError, match="blank"):
        T.resolve_table_ref("fasteners.M2.cbore.din974")
    with pytest.raises(KeyError):
        T.counterbore("M2.5", "din974")


def test_iso4762_lengths():
    assert T.standard_lengths() == LENGTHS                      # `iso4762`, S


@pytest.mark.parametrize("need,got", [(3.9, 4), (4, 4), (4.01, 5), (8.2, 10), (36, 40), (40, 40)])
def test_next_standard_length(need, got):
    assert T.next_standard_length(need) == got


def test_next_standard_length_beyond_series():
    with pytest.raises(KeyError):
        T.next_standard_length(40.5)


def test_stock(fast):
    # CAD_RULES §12.1: ISO 4762 M2.5 / M3 / M4; CNC Kitchen M3x5.7 inserts; ISO 4032 M3 / M4 nuts.
    assert fast["stock"] == {"iso4762": ["M2.5", "M3", "M4"], "heat_set_insert": ["CNCK-M3x5.7"],
                             "iso4032": ["M3", "M4"]}


def test_series_names(fast):
    assert fast["series_alias"] == {"H12": "fine", "H13": "medium", "H14": "coarse"}
    assert fast["fdm_default_series"] == "medium"               # FAST-CLR-01


# --------------------------------------------------------------------------- derived relations (D) the table obeys
@pytest.mark.parametrize("size", SIZES)
def test_cbore_depth_is_k_plus_0_4(fast, size):
    # FAST-CBORE-01 / AF-4: depth = k + 0.4
    assert fast[size]["cbore"]["depth"] == pytest.approx(fast[size]["head"]["k"] + 0.4, abs=1e-12)


@pytest.mark.parametrize("size", SIZES)
def test_shcs_head_height_equals_d(fast, size):
    # ISO 4762: k = d for every size in the table
    assert fast[size]["head"]["k"] == fast[size]["d"]


@pytest.mark.parametrize("size", SIZES)
def test_tap_drill_is_d_minus_p(fast, size):
    # FAST-TAP-01 "Tap drill = D - P"; the table rounds to a drill size, never by more than the ±0.05 check band.
    r = fast[size]
    assert abs(r["tap"] - (r["d"] - r["P"])) <= 0.05 + 1e-12


def test_m8_tap_drill_is_the_only_rounded_one(fast):
    off = [s for s in SIZES if not math.isclose(fast[s]["tap"], fast[s]["d"] - fast[s]["P"], abs_tol=1e-9)]
    assert off == ["M8"]                                         # 6.80 vs D - P = 6.75 (ISO 2306 drill size)


@pytest.mark.parametrize("size", SIZES)
def test_clearance_series_increase(fast, size):
    c = fast[size]["clr"]
    assert fast[size]["d"] < c["fine"] < c["medium"] < c["coarse"]


@pytest.mark.parametrize("size,expected", [("M2", 4.40), ("M2.5", 5.40), ("M3", 6.5), ("M4", 8.25), ("M5", 10.0),
                                           ("M6", 11.25), ("M8", 15.0)])
def test_fdm_counterbore_is_max_of_din974_and_mh(size, expected):
    # CAD_RULES §12.1 "FDM counterbore default: max(din974, mh)"
    assert T.counterbore(size)["d"] == expected


def test_din974_and_mh_disagree_exactly_for_m4_to_m8(fast):
    # FAST-CBORE-01: "Both tables are golden-tested because they disagree for M4-M8."
    both = [s for s in SIZES if fast[s]["cbore"]["din974"] is not None]
    disagree = [s for s in both if fast[s]["cbore"]["din974"] != fast[s]["cbore"]["mh"]]
    assert both == ["M3", "M4", "M5", "M6", "M8"]
    assert disagree == ["M4", "M5", "M6", "M8"]


def test_nut_across_corners_factor(rules):
    # FAST-NUT-01: across-corners = 1.1547 AF, i.e. 2/sqrt(3) to 4 decimals
    assert rules["FAST-NUT-01"].params["across_corners_factor"] == 1.1547
    assert round(2 / math.sqrt(3), 4) == 1.1547


# --------------------------------------------------------------------------- confidence
@pytest.mark.parametrize("ref,conf", [
    ("fasteners.M3.clr.medium", Conf.S), ("fasteners.M3.tap", Conf.S), ("fasteners.M3.head.dk", Conf.S),
    ("fasteners.M3.cbore.mh", Conf.S), ("fasteners.M3.cbore.depth", Conf.D), ("fasteners.M3.nut.s", Conf.S),
    ("fasteners.M3.insert.hole", Conf.V), ("fasteners.M2.5.insert.hole", Conf.V),
    ("fasteners.M3.insert.od_std", Conf.U),                     # §12.3 "≈ 4.6"
    ("fasteners.M8.insert.hole", Conf.U), ("fasteners.M8.insert.min_wall", Conf.U),   # suspect row
    ("fasteners.M8.clr.medium", Conf.S),                        # the rest of the M8 row is S
    ("fasteners.iso4762_lengths", Conf.S),
])
def test_value_confidence(ref, conf):
    assert T.table_value(ref)[1] is conf


def test_m8_insert_can_only_warn(rules):
    """CAD_RULES §12.1 marks the M8 insert row suspect: an FDM-INS-01 hole error on M8 is capped to WARN."""
    lk = T.lookup_standard("heat_set_insert", "M8")
    assert lk.conf is Conf.U
    bad_hole = {"hole_d": lk.values["hole"] + 0.3, "table_hole": lk.values["hole"], "ligament": 5.0,
                "table_min_wall": lk.values["min_wall"], "depth": 20.0, "table_L": lk.values["L"]}
    v = R.classify(rules["FDM-INS-01"], bad_hole, value_conf={"table_hole": lk.conf, "table_min_wall": lk.conf,
                                                              "table_L": lk.conf})
    assert v.severity is Severity.WARN and v.capped and v.conf is Conf.U
    m3 = T.lookup_standard("heat_set_insert", "CNCK-M3x5.7")
    v = R.classify(rules["FDM-INS-01"], {**bad_hole, "hole_d": 4.3, "table_hole": 4.0, "table_min_wall": 1.6,
                                         "table_L": 5.7},
                   value_conf={"table_hole": m3.conf, "table_min_wall": m3.conf, "table_L": m3.conf})
    assert v.severity is Severity.ERROR and v.conf is Conf.V


# --------------------------------------------------------------------------- §15 AF-2 golden
def _stack(rules, l: float, grip: float = 3.0):
    """M3 SHCS into a CNCK M3x5.7 insert: engagement = l - grip; the stamped insert hole is L + 1.0 deep
    (FDM-INS-01 / features.py hole_insert), so the tip clearance is (L + 1.0) - (l - grip)."""
    ins = T.heat_set_insert("CNCK-M3x5.7")
    margin = rules["FDM-INS-01"].params["depth_margin"]
    depth = ins["L"] + margin
    eng_min = ins["L"] - rules["FAST-ENG-01"].params["insert_margin"]
    eng = R.classify(rules["FAST-ENG-01"], {"hole_kind": "insert", "engagement": l - grip, "d": 3.0,
                                            "insert_L": ins["L"]})
    length = R.classify(rules["FAST-LEN-01"], {"l": l, "grip": grip, "engagement_min": eng_min, "d": 3.0,
                                               "blind": True, "tip_clearance": depth - (l - grip)})
    return eng, length


def test_af2_rules_as_encoded(rules):
    """What the encoded FAST-ENG-01 / FAST-LEN-01 rows say about the CAD_RULES §15 stack (M3, CNCK M3x5.7, 3 mm grip):
    8 mm engages 5.0 < L - 0.5 = 5.2 (FAST-ENG-01 ERROR); 10 mm bottoms out in the L + 1.0 = 6.7 mm hole."""
    eng8, len8 = _stack(rules, 8)
    assert eng8.severity is Severity.ERROR
    assert len8.severity is Severity.ERROR                       # 8 < grip + engagement_min = 8.2
    eng10, len10 = _stack(rules, 10)
    assert eng10.ok
    assert len10.severity is Severity.ERROR                      # tip 0.3 mm BELOW the hole bottom
    assert T.next_standard_length(3.0 + 5.7 - 0.5) == 10


@pytest.mark.xfail(strict=True, reason=(
    "CAD_RULES conflict, owner decision needed: §15 says 'an M3 into a CNCK M3x5.7 insert with a 3 mm grip gives 8 mm', "
    "but FAST-ENG-01 requires >= L - 0.5 = 5.2 mm inside the insert (8 mm gives 5.0) and with the stamped L + 1.0 hole "
    "no ISO 4762 length satisfies both FAST-ENG-01 and FAST-LEN-01. Not weakened here; see the P0 report."))
def test_af2_cad_rules_golden_m3_insert_3mm_grip_gives_8mm(rules):
    eng, length = _stack(rules, 8)
    assert eng.ok and length.ok
