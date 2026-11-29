"""C0: CAD_RULES §12.4 iso286.yaml, every deviation pinned, plus the §12.4 golden examples.
Source `iso286` (ISO 286-1/-2 via SimplyBearings, Wikipedia, AMES), conf S; s6 outside 10-18 mm is U."""
from __future__ import annotations

import pytest

from cadforge import rules as R
from cadforge import tables as T
from forge_interfaces.findings import Conf, Severity

BANDS = {"3-6": [3, 6], "6-10": [6, 10], "10-18": [10, 18], "18-30": [18, 30], "30-50": [30, 50]}
# zone -> band -> [upper, lower] in µm (CAD_RULES §12.4 table, typed again by hand)
DEV = {
    "H7": {"3-6": [12, 0], "6-10": [15, 0], "10-18": [18, 0], "18-30": [21, 0], "30-50": [25, 0]},
    "g6": {"3-6": [-4, -12], "6-10": [-5, -14], "10-18": [-6, -17], "18-30": [-7, -20], "30-50": [-9, -25]},
    "h6": {"3-6": [0, -8], "6-10": [0, -9], "10-18": [0, -11], "18-30": [0, -13], "30-50": [0, -16]},
    "f7": {"3-6": [-10, -22], "6-10": [-13, -28], "10-18": [-16, -34], "18-30": [-20, -41], "30-50": [-25, -50]},
    "k6": {"3-6": [9, 1], "6-10": [10, 1], "10-18": [12, 1], "18-30": [15, 2], "30-50": [18, 2]},
    "n6": {"3-6": [16, 8], "6-10": [19, 10], "10-18": [23, 12], "18-30": [28, 15], "30-50": [33, 17]},
    "p6": {"3-6": [20, 12], "6-10": [24, 15], "10-18": [29, 18], "18-30": [35, 22], "30-50": [42, 26]},
    "s6": {"3-6": [27, 19], "6-10": [32, 23], "10-18": [39, 28], "18-30": [48, 35], "30-50": [59, 43]},
}
U_CELLS = {("s6", "3-6"), ("s6", "6-10"), ("s6", "18-30"), ("s6", "30-50")}       # CAD_RULES "**U**" marks
CELLS = [(z, b) for z in DEV for b in BANDS]
MID = {"3-6": 5, "6-10": 8, "10-18": 12, "18-30": 25, "30-50": 40}


@pytest.fixture(scope="module")
def iso():
    return T.load_tables()["iso286"]


def test_bands(iso):
    assert iso["bands"] == BANDS


@pytest.mark.parametrize("zone,band", CELLS, ids=[f"{z}@{b}" for z, b in CELLS])
def test_pinned_deviation(iso, zone, band):
    group = "holes" if zone[0].isupper() else "shafts"
    assert iso[group][zone][band] == DEV[zone][band]
    z = T.iso286_zone(zone, MID[band])
    assert z["band"] == band and z["dev_um"] == DEV[zone][band]
    assert z["conf"] is (Conf.U if (zone, band) in U_CELLS else Conf.S)


def test_every_cell_is_pinned(iso):
    in_yaml = {(z, b): v for g in ("holes", "shafts") for z, row in iso[g].items() for b, v in row.items()}
    assert in_yaml == {(z, b): DEV[z][b] for z, b in CELLS}
    assert {(z, b) for z, bs in iso["unverified"].items() for b in bs} == U_CELLS


# --------------------------------------------------------------------------- §12.4 golden examples
def test_golden_8_h7_g6():
    # "Ø8 H7/g6 -> hole 8.000-8.015, shaft 7.986-7.995, clearance +0.005...+0.029"
    f = T.iso286_fit("H7/g6", 8)
    assert f["hole_mm"] == [8.000, 8.015]
    assert f["shaft_mm"] == [7.986, 7.995]
    assert f["hole"] == [15, 0] and f["shaft"] == [-5, -14]          # ES, EI / es, ei in um
    assert (f["c_min"], f["c_max"]) == (0.005, 0.029)
    assert f["category"] == "clearance" and f["conf"] is Conf.S


def test_golden_8_h7_p6():
    # "Ø8 H7/p6 -> clearance -0.024...0.000 (interference)"
    f = T.iso286_fit("H7/p6", 8)
    assert (f["c_min"], f["c_max"]) == (-0.024, 0.000)
    assert f["category"] == "interference"


# --------------------------------------------------------------------------- preferred fits
PREFERRED = {  # CAD_RULES §12.4 preferred fits -> (name, category the name implies)
    "H11/c11": ("loose running", "clearance"), "H9/d9": ("free running", "clearance"),
    "H8/f7": ("close running", "clearance"), "H7/g6": ("sliding", "clearance"),
    "H7/h6": ("locational clearance", "clearance"), "H7/k6": ("transition", "transition"),
    "H7/n6": ("light press / transition", "transition"), "H7/p6": ("locational interference (press)", "interference"),
    "H7/s6": ("medium drive", "interference"), "H7/u6": ("force/shrink", "interference"),
}
TABULATED = ["H7/g6", "H7/h6", "H7/k6", "H7/n6", "H7/p6", "H7/s6"]


def test_preferred_fit_list(iso):
    assert {k: (v["name"], v["category"]) for k, v in iso["preferred_fits"].items()} == PREFERRED
    assert [k for k, v in iso["preferred_fits"].items() if v["tabulated"]] == TABULATED


@pytest.mark.parametrize("fit", TABULATED)
@pytest.mark.parametrize("band", list(BANDS))
def test_declared_category_matches_table_in_every_band(fit, band):
    """FIT-ISO286-01 compares the declared class category with the computed one: the declared categories must agree
    with the tabulated deviations everywhere (a sign typo in the table would break this)."""
    f = T.iso286_fit(fit, MID[band])
    assert f["category"] == PREFERRED[fit][1] == f["declared_category"]


@pytest.mark.parametrize("fit", ["H11/c11", "H9/d9", "H8/f7", "H7/u6"])
def test_untabulated_fits_refuse(fit):
    with pytest.raises(KeyError, match="not tabulated"):
        T.iso286_fit(fit, 8)


def test_s6_fit_outside_10_18_is_u_and_only_warns(rules):
    assert T.iso286_fit("H7/s6", 12)["conf"] is Conf.S
    f = T.iso286_fit("H7/s6", 8)
    assert f["conf"] is Conf.U
    v = R.classify(rules["FIT-ISO286-01"], {"nominal_mismatch": 0.0, "axis_offset": 0.0, "axis_angle_deg": 0.0,
                                             "declared_category": "transition", "computed_category": f["category"]},
                   value_conf={"computed_category": f["conf"]})
    assert v.severity is Severity.WARN and v.capped


# --------------------------------------------------------------------------- bands: "over lo up to and including hi"
@pytest.mark.parametrize("d,band", [(3.001, "3-6"), (6, "3-6"), (6.001, "6-10"), (10, "6-10"), (10.001, "10-18"),
                                    (18, "10-18"), (30, "18-30"), (30.001, "30-50"), (50, "30-50")])
def test_band_edges(d, band):
    assert T.iso286_zone("H7", d)["band"] == band


@pytest.mark.parametrize("d", [3, 2.5, 50.001, 80])
def test_outside_tabulated_bands_refuses(d):
    with pytest.raises(KeyError, match="outside the tabulated bands"):
        T.iso286_zone("H7", d)


# --------------------------------------------------------------------------- internal consistency of the table (D)
@pytest.mark.parametrize("band", list(BANDS))
def test_grade_widths_are_consistent(band):
    """All IT6 zones share one width per band, H7 and f7 share the IT7 width, and IT7 > IT6."""
    w = {z: DEV[z][band][0] - DEV[z][band][1] for z in DEV}
    it6 = {w[z] for z in ("g6", "h6", "k6", "n6", "p6", "s6")}
    it7 = {w[z] for z in ("H7", "f7")}
    assert len(it6) == 1 and len(it7) == 1 and it7.pop() > it6.pop()
