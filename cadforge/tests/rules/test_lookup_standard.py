"""lookup_standard (HARNESS_DESIGN §3.3.6): all 12 tables, key formats, confidences, and refusals with valid keys."""
from __future__ import annotations

import pytest

from cadforge import tables as T
from forge_interfaces.cad import LookupResult, StandardTable
from forge_interfaces.findings import Conf

L = T.lookup_standard


def test_docstring_example():
    r = L("iso273_clearance", "M3:medium")
    assert isinstance(r, LookupResult)
    assert (r.values, r.src, r.conf) == ({"d": 3.4, "series": "medium"}, ["iso273", "mh31"], Conf.S)


@pytest.mark.parametrize("table,key,values,conf", [
    ("iso273_clearance", "M3", {"fine": 3.2, "medium": 3.4, "coarse": 3.6}, Conf.S),
    ("iso273_clearance", "M4:H14", {"d": 4.8, "series": "coarse"}, Conf.S),
    ("iso273_clearance", "m2.5:fine", {"d": 2.7, "series": "fine"}, Conf.S),
    ("tap_drill", "M8", {"d": 6.80, "P": 1.25, "pitch": 1.25}, Conf.S),
    ("iso4762_shcs", "ISO4762-M3", {"d": 3.0, "P": 0.5, "dk": 5.5, "k": 3.0}, Conf.S),
    ("iso4762_lengths", "M3:8.2", {"lengths": [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40], "l": 10}, Conf.S),
    ("iso4762_lengths", "all", {"lengths": [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40]}, Conf.S),
    ("cbore", "M4", {"d": 8.25, "depth": 4.4, "source": "fdm", "din974": 8.0, "mh": 8.25}, Conf.D),
    ("cbore", "M4:din974", {"d": 8.0, "depth": 4.4, "source": "din974", "din974": 8.0, "mh": 8.25}, Conf.D),
    ("iso4032_nut", "M3", {"s": 5.5, "m": 2.4}, Conf.S),
    ("heat_set_insert", "CNCK-M3x5.7", {"hole": 4.0, "min_wall": 1.6, "L": 5.7, "L_std": 5.7, "L_short": 3.0,
                                         "thread": "M3"}, Conf.V),
    ("heat_set_insert", "M3:short", {"hole": 4.0, "min_wall": 1.6, "L": 3.0, "L_std": 5.7, "L_short": 3.0,
                                      "thread": "M3"}, Conf.V),
    ("heat_set_insert", "M3x3", {"hole": 4.0, "min_wall": 1.6, "L": 3.0, "L_std": 5.7, "L_short": 3.0,
                                  "thread": "M3"}, Conf.V),
    ("heat_set_insert", "M3:od", {"od": 4.6}, Conf.U),
    ("heat_set_insert", "M8", {"hole": 9.7, "min_wall": 3.3, "L": 12.7, "L_std": 12.7, "L_short": None,
                                "thread": "M8"}, Conf.U),
    ("self_tap", "M3", {"d": 3.0, "pilot": 2.4, "pilot_high_strength": 2.64, "boss_od_min": 6.0,
                        "engagement_min": 6.0}, Conf.V),
    ("iso2768", "m@25", {"class": "m", "band": "6-30", "tol": 0.2}, Conf.S),
    ("iso2768", "m:25", {"class": "m", "band": "6-30", "tol": 0.2}, Conf.S),
])
def test_lookup_values(table, key, values, conf):
    r = L(table, key)
    assert r.values == values and r.conf is conf and r.table is StandardTable(table) and r.key == key


def test_every_standard_table_answers():
    keys = {"iso273_clearance": "M3", "tap_drill": "M3", "iso4762_shcs": "M3", "iso4762_lengths": "M3",
            "cbore": "M3", "iso4032_nut": "M3", "heat_set_insert": "M3", "self_tap": "M3", "fdm_fit": "slip",
            "iso286_fit": "H7/g6@8", "iso2768": "m@25", "printer_profile": "overhang_max_deg"}
    assert set(keys) == {t.value for t in StandardTable}
    for t, k in keys.items():
        assert L(t, k).src


def test_iso286_lookup():
    r = L("iso286_fit", "H7/g6@8")
    assert r.values["hole_mm"] == [8.0, 8.015] and r.values["c_min"] == 0.005 and r.conf is Conf.S
    assert r.values["hole"] == [15, 0] and r.values["shaft"] == [-5, -14]          # um: the checks' contract
    assert L("iso286_fit", "g6@8").values["limits_mm"] == [7.986, 7.995]
    assert L("iso286_fit", "H7/s6@25").conf is Conf.U


def test_printer_profile_lookup():
    r = L("printer_profile", "gap_per_side.slip")
    assert r.values["gap_per_side.slip"] == 0.2 and r.conf is Conf.V and r.values["calibrated"] is False
    assert L("printer_profile", "build_volume").conf is Conf.U
    whole = L("printer_profile", "all")
    assert whole.values["overhang_max_deg"] == 45 and whole.conf is Conf.U        # contains U values
    assert "conf" not in whole.values and "src" not in whole.values


def test_fdm_fit_uses_the_given_profile():
    import copy

    from cadforge import profiles as P
    p = copy.deepcopy(P.load_profile())
    p["gap_per_side"]["slip"] = 0.15
    p["id"], p["calibrated"] = "mk4-PETG@v1", True
    r = L("fdm_fit", "slip", profile=p)
    assert r.values["gap_per_side"] == 0.15 and r.values["profile"] == "mk4-PETG@v1"


@pytest.mark.parametrize("table,key,match", [
    ("nope", "M3", "unknown table"),
    ("iso273_clearance", "M7", "not tabulated"),
    ("iso273_clearance", "3", "bad thread size"),
    ("iso273_clearance", "M3:xl", "bad ISO 273 series"),
    ("cbore", "M2:din974", "no din974"),
    ("heat_set_insert", "M6:short", "no short"),
    ("heat_set_insert", "M3x4", "no M3 insert of length"),
    ("heat_set_insert", "M4:od", "no insert OD"),
    ("iso4762_lengths", "M3:41", "no ISO 4762 preferred length"),
    ("fdm_fit", "loose", "unknown FDM fit"),
    ("iso286_fit", "H7/g6", "bad ISO 286 key"),
    ("iso286_fit", "H8/f7@20", "not tabulated"),
    ("iso286_fit", "H7/g6@60", "outside the tabulated bands"),
    ("iso2768", "c@10", "not tabulated"),
    ("iso2768", "m@0.3", "outside the tabulated bands"),
    ("printer_profile", "gap_per_side.loose", "unknown profile field"),
    # self_tap only answers for tabulated sizes: no NaN / inf / negative / zero / made-up pilot at conf V
    ("self_tap", "nan", "not a tabulated size"),
    ("self_tap", "inf", "not a tabulated size"),
    ("self_tap", "-inf", "not a tabulated size"),
    ("self_tap", "-3", "not a tabulated size"),
    ("self_tap", "0", "not a tabulated size"),
    ("self_tap", "3.5", "not a tabulated size"),
    ("self_tap", "M7", "not tabulated"),
    ("self_tap", "Mnan", "bad thread size"),
    ("self_tap", "M-3", "bad thread size"),
    ("self_tap", "three", "bad self-tap size"),
    ("iso286_fit", "H7/g6@nan", "positive finite"),
    ("iso286_fit", "H7/g6@inf", "positive finite"),
    ("iso286_fit", "H7/g6@-8", "positive finite"),
    ("iso2768", "m@nan", "positive finite"),
])
def test_refusals_name_the_valid_choices(table, key, match):
    with pytest.raises(KeyError, match=match):
        L(table, key)


@pytest.mark.parametrize("key", ["H7/g6@8", "H7/g6 @8", " H7/g6@8", "H7/g6@ 8", " H7/g6 @ 8 "])
def test_iso286_fit_key_whitespace_keeps_the_preferred_fit(key):
    v = L("iso286_fit", key).values
    assert (v["fit"], v["preferred"], v["declared_category"], v["category"]) == \
        ("H7/g6", "sliding", "clearance", "clearance")
    assert T.iso286_fit("H7/g6 ", 8)["declared_category"] == "clearance"


@pytest.mark.parametrize("key", ["M3", "3", "3.0", " M3", "m3"])
def test_self_tap_accepts_tabulated_sizes(key):
    assert L("self_tap", key).values["pilot"] == 2.4


@pytest.mark.parametrize("d", [float("nan"), float("inf"), -3.0, 0.0, 3.5, "x"])
def test_self_tap_function_refuses_untabulated_diameters(d):
    with pytest.raises(KeyError):
        T.self_tap(d)


@pytest.mark.parametrize("ref,value", [("fasteners.M3.insert.hole", 4.0), ("fasteners.M2.5.insert.hole", 4.0),
                                       ("fasteners.M2.insert.hole", 3.2), ("fasteners.M2.5.clr.fine", 2.7),
                                       ("self_tap.pilot_factor", 0.8), ("iso2768.classes.m.6-30", 0.2),
                                       ("iso286.shafts.g6.6-10.1", -14), ("fasteners.iso4762_lengths.3", 8)])
def test_resolve_table_ref(ref, value):
    assert T.resolve_table_ref(ref) == value


@pytest.mark.parametrize("ref", ["fasteners.M3", "fasteners.M3.insert", "nope.M3", "fasteners.M3.insert.dia",
                                 "fasteners.M8.insert.L_short"])
def test_resolve_table_ref_refuses(ref):
    with pytest.raises(KeyError):
        T.resolve_table_ref(ref)


def test_design_param_example():
    # HARNESS_DESIGN §3.3.4 node.yaml: "ins.m3.hole: {table: fasteners.M3.insert.hole}   # 4.0"
    assert T.resolve_table_ref("fasteners.M3.insert.hole") == 4.0


def test_load_tables_returns_a_copy():
    a = T.load_tables()
    a["fasteners"]["M3"]["clr"]["medium"] = 99
    assert T.clearance_hole("M3") == 3.4 and T.load_tables()["fasteners"]["M3"]["clr"]["medium"] == 3.4
