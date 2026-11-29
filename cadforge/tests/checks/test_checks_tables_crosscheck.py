"""Double entry: an independent hand transcription of CAD_RULES §2 / §12 (cadforge.checks.refs.tables_ref) must
agree with the production tables (cadforge.tables, P0) and profile value by value, through the exact
(table, key) -> values contract cadforge.checks.std reads. A typo in either one fails here."""
from __future__ import annotations

import pytest

from cadforge.checks.refs import tables_ref as T

SIZES = list(T.FASTENERS)


def _prod(table, key):
    from cadforge.tables import lookup_standard
    return lookup_standard(table, key).values


@pytest.mark.parametrize("size", SIZES)
def test_fastener_rows_agree(size):
    for series in ("fine", "medium", "coarse"):
        assert _prod("iso273_clearance", f"{size}:{series}")["d"] == pytest.approx(
            T.lookup("iso273_clearance", f"{size}:{series}")["d"]), (size, series)
    for table, keys in (("tap_drill", ("d", "pitch")), ("iso4762_shcs", ("dk", "k")), ("iso4032_nut", ("s", "m")),
                        ("cbore", ("d", "depth", "din974", "mh"))):
        p, t = _prod(table, size), T.lookup(table, size)
        for k in keys:
            assert p[k] == (pytest.approx(t[k]) if t[k] is not None else None), (table, size, k)


@pytest.mark.parametrize("spec", ["CNCK-M3x5.7", "M2", "M2.5", "M4", "M5", "M6"])
def test_insert_rows_agree(spec):
    p, t = _prod("heat_set_insert", spec), T.lookup("heat_set_insert", spec)
    for k in ("hole", "min_wall", "L", "thread"):
        assert p[k] == t[k], (spec, k)


def test_lengths_and_self_tap_agree():
    assert _prod("iso4762_lengths", "all")["lengths"] == T.lookup("iso4762_lengths", "all")["lengths"]
    for size in ("M2", "M3", "M4"):
        p, t = _prod("self_tap", size), T.lookup("self_tap", size)
        for k in ("pilot", "boss_od_min", "engagement_min"):
            assert p[k] == pytest.approx(t[k]), (size, k)


@pytest.mark.parametrize("fit", ["H7/g6", "H7/h6", "H7/f7", "H7/k6", "H7/n6", "H7/p6", "H7/s6"])
@pytest.mark.parametrize("d", [5, 8, 12, 25, 40])
def test_iso286_agree(fit, d):
    p, t = _prod("iso286_fit", f"{fit}@{d}"), T.lookup("iso286_fit", f"{fit}@{d}")
    assert list(p["hole"]) == list(t["hole"]) and list(p["shaft"]) == list(t["shaft"]), (fit, d)


@pytest.mark.parametrize("cls", ["f", "m"])
@pytest.mark.parametrize("length", [1, 4, 25, 100, 300, 800])
def test_iso2768_agree(cls, length):
    assert _prod("iso2768", f"{cls}:{length}")["tol"] == pytest.approx(T.lookup("iso2768", f"{cls}:{length}")["tol"])


def test_profile_agrees():
    from cadforge import profiles
    p = profiles.load_profile()
    for k in ("line_width", "overhang_max_deg", "bridge_warn", "bridge_max", "accuracy", "hole_comp_radius",
              "build_volume", "clearance_static", "clearance_pcb"):
        assert p[k] == T.FDM_DEFAULT_PROFILE[k], k
    assert p["gap_per_side"] == T.FDM_DEFAULT_PROFILE["gap_per_side"]
    assert p["conf"]["build_volume"] == "U" and p["conf"]["gap_per_side.press"] == "U"
