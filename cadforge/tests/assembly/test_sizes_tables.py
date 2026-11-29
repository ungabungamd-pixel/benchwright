"""The production size source (cadforge.assembly.sizes.TableSizes -> cadforge.tables, build step P0) must give the
same numbers as the CAD_RULES §12 values the geometry tests use (conftest.FASTENERS / INSERTS / LENGTHS)."""
from __future__ import annotations

import pytest

from cadforge.assembly.sizes import TableSizes, thread_of, nominal_d


@pytest.fixture(scope="module")
def table_sizes():
    try:
        from cadforge import tables
        tables.lookup_standard("iso273_clearance", "M3:medium")
    except NotImplementedError:
        pytest.skip("cadforge.tables not implemented yet (P0 component)")
    return TableSizes()


@pytest.mark.parametrize("size", ["M2", "M2.5", "M3", "M4", "M5", "M6", "M8"])
def test_fastener_rows_agree(table_sizes, cad_sizes, size):
    for series in ("fine", "medium", "coarse"):
        assert table_sizes.clearance(size, series) == pytest.approx(cad_sizes.clearance(size, series))
    assert table_sizes.tap_drill(size) == pytest.approx(cad_sizes.tap_drill(size))
    assert table_sizes.pitch(size) == pytest.approx(cad_sizes.pitch(size))
    assert table_sizes.head(size) == pytest.approx(cad_sizes.head(size))
    assert table_sizes.nut(size) == pytest.approx(cad_sizes.nut(size))
    assert table_sizes.cbore(size) == pytest.approx(cad_sizes.cbore(size))      # FDM default max(din974, mh)
    assert table_sizes.lengths(size) == pytest.approx(cad_sizes.lengths(size))
    assert table_sizes.selftap(size) == pytest.approx(cad_sizes.selftap(size))


@pytest.mark.parametrize("spec", ["CNCK-M3x5.7", "CNCK-M4x8.1"])
def test_insert_rows_agree(table_sizes, cad_sizes, spec):
    assert table_sizes.insert(spec) == pytest.approx(cad_sizes.insert(spec))


def test_iso2768_m(table_sizes, cad_sizes):
    for size in (2, 5, 25, 100, 300):
        assert table_sizes.iso2768("m", size) == pytest.approx(cad_sizes.iso2768("m", size))


def test_cites_come_from_the_table(table_sizes):
    table_sizes.clearance("M3", "medium")
    c = table_sizes.cite("clearance")
    assert c.src == ["iso273", "mh31"] and c.conf == "S"


def test_unknown_size_raises_keyerror(table_sizes):
    with pytest.raises(KeyError):
        table_sizes.clearance("M7", "medium")
    with pytest.raises(KeyError):
        table_sizes.insert("ACME-M3x9")


def test_thread_parsing():
    assert thread_of("ISO4762-M3") == "M3" and thread_of("CNCK-M2.5x4") == "M2.5"
    assert nominal_d("M2.5") == 2.5
    with pytest.raises(KeyError):
        thread_of("no thread")
