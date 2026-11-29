"""C0: CAD_RULES §12.5 iso2768.yaml (ISO 2768-1 linear general tolerances ± mm, source `iso2768` via AMES, S)."""
from __future__ import annotations

import pytest

from cadforge import tables as T
from forge_interfaces.findings import Conf

BANDS = {"0.5-3": [0.5, 3], "3-6": [3, 6], "6-30": [6, 30], "30-120": [30, 120], "120-400": [120, 400],
         "400-1000": [400, 1000]}
TOL = {
    "f": {"0.5-3": 0.05, "3-6": 0.05, "6-30": 0.1, "30-120": 0.15, "120-400": 0.2, "400-1000": 0.3},
    "m": {"0.5-3": 0.1, "3-6": 0.1, "6-30": 0.2, "30-120": 0.3, "120-400": 0.5, "400-1000": 0.8},
}
CELLS = [(c, b) for c in TOL for b in BANDS]
MID = {"0.5-3": 1, "3-6": 4, "6-30": 10, "30-120": 50, "120-400": 200, "400-1000": 600}


@pytest.fixture(scope="module")
def tab():
    return T.load_tables()["iso2768"]


def test_bands(tab):
    assert tab["bands"] == BANDS


@pytest.mark.parametrize("cls,band", CELLS, ids=[f"{c}@{b}" for c, b in CELLS])
def test_pinned_tolerance(tab, cls, band):
    assert tab["classes"][cls][band] == TOL[cls][band]
    r = T.iso2768_tol(cls, MID[band])
    assert (r["band"], r["tol"], r["conf"]) == (band, TOL[cls][band], Conf.S)


def test_every_cell_is_pinned(tab):
    assert tab["classes"] == TOL


@pytest.mark.parametrize("d,band", [(0.5, "0.5-3"), (3, "0.5-3"), (3.01, "3-6"), (6, "3-6"), (30, "6-30"),
                                    (120, "30-120"), (400, "120-400"), (1000, "400-1000")])
def test_band_edges(d, band):
    assert T.iso2768_tol("m", d)["band"] == band


@pytest.mark.parametrize("d", [0.49, 0.0, 1000.01])
def test_outside_bands_refuses(d):
    with pytest.raises(KeyError):
        T.iso2768_tol("m", d)


@pytest.mark.parametrize("cls", ["c", "v", "H"])
def test_untabulated_classes_refuse(cls):
    with pytest.raises(KeyError, match="not tabulated"):
        T.iso2768_tol(cls, 10)


def test_f_is_never_looser_than_m():
    assert all(TOL["f"][b] <= TOL["m"][b] for b in BANDS)
