"""Fixtures for the assembly-side tests (place, features, stubs, assemble, export, freecad).

`cad_sizes` holds the CAD_RULES §12.1 numbers (rules-2026.11.26-draft1) as an explicit DictSizes, so the geometry
tests do not depend on the P0 table loader (another component). test_sizes_tables.py cross-checks these numbers
against cadforge.tables once P0 exists. `fdm_profile` is CAD_RULES §2 fdm_default.yaml.
"""
from __future__ import annotations

import pytest

from cadforge.assembly.sizes import Cite, DictSizes

# CAD_RULES §12.1: Size | P | tap | clr fine/medium/coarse | head dk/k | cbore din974/mh/depth | nut s/m
FASTENERS = {
    "M2":   {"P": 0.40, "tap": 1.60, "clr": [2.2, 2.4, 2.6], "head": [3.8, 2.0], "cbore": [None, 4.40, 2.4], "nut": [4.0, 1.6]},
    "M2.5": {"P": 0.45, "tap": 2.05, "clr": [2.7, 2.9, 3.1], "head": [4.5, 2.5], "cbore": [None, 5.40, 2.9], "nut": [5.0, 2.0]},
    "M3":   {"P": 0.50, "tap": 2.50, "clr": [3.2, 3.4, 3.6], "head": [5.5, 3.0], "cbore": [6.5, 6.50, 3.4], "nut": [5.5, 2.4]},
    "M4":   {"P": 0.70, "tap": 3.30, "clr": [4.3, 4.5, 4.8], "head": [7.0, 4.0], "cbore": [8.0, 8.25, 4.4], "nut": [7.0, 3.2]},
    "M5":   {"P": 0.80, "tap": 4.20, "clr": [5.3, 5.5, 5.8], "head": [8.5, 5.0], "cbore": [10.0, 9.75, 5.4], "nut": [8.0, 4.7]},
    "M6":   {"P": 1.00, "tap": 5.00, "clr": [6.4, 6.6, 7.0], "head": [10.0, 6.0], "cbore": [11.0, 11.25, 6.4], "nut": [10.0, 5.2]},
    "M8":   {"P": 1.25, "tap": 6.80, "clr": [8.4, 9.0, 10.0], "head": [13.0, 8.0], "cbore": [15.0, 14.25, 8.4], "nut": [13.0, 6.8]},
}
# CNC Kitchen [hole, min_wall, L_std] (cnck, V)
INSERTS = {"CNCK-M2x3": (3.2, 1.3, 3.0), "CNCK-M2.5x4": (4.0, 1.6, 4.0), "CNCK-M3x5.7": (4.0, 1.6, 5.7),
           "CNCK-M3x3": (4.0, 1.6, 3.0), "CNCK-M4x8.1": (5.6, 2.1, 8.1), "CNCK-M5x9.5": (6.4, 2.6, 9.5)}
LENGTHS = [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40]          # ISO 4762 preferred lengths (S)
# CAD_RULES §12.5 ISO 2768-1 (lo, hi, +-tol)
ISO2768 = {"f": [(0.5, 3, 0.05), (3, 6, 0.05), (6, 30, 0.1), (30, 120, 0.15), (120, 400, 0.2), (400, 1000, 0.3)],
           "m": [(0.5, 3, 0.1), (3, 6, 0.1), (6, 30, 0.2), (30, 120, 0.3), (120, 400, 0.5), (400, 1000, 0.8)]}

# CAD_RULES §12.4 ISO 286 deviations [upper, lower] um, bands "over ... up to and including" (S; s6 marked U)
_B = [(3, 6), (6, 10), (10, 18), (18, 30), (30, 50)]
_Z = {"H7": [(12, 0), (15, 0), (18, 0), (21, 0), (25, 0)], "g6": [(-4, -12), (-5, -14), (-6, -17), (-7, -20), (-9, -25)],
      "h6": [(0, -8), (0, -9), (0, -11), (0, -13), (0, -16)], "f7": [(-10, -22), (-13, -28), (-16, -34), (-20, -41),
                                                                     (-25, -50)],
      "k6": [(9, 1), (10, 1), (12, 1), (15, 2), (18, 2)], "n6": [(16, 8), (19, 10), (23, 12), (28, 15), (33, 17)],
      "p6": [(20, 12), (24, 15), (29, 18), (35, 22), (42, 26)], "s6": [(27, 19), (32, 23), (39, 28), (48, 35), (59, 43)]}
_U = {"s6": {0, 1, 3, 4}}
ISO286_ZONES = {z: [(lo, hi, up, low, "U" if i in _U.get(z, ()) else "S") for i, ((lo, hi), (up, low))
                    in enumerate(zip(_B, v))] for z, v in _Z.items()}
ISO286_PREFERRED = {"H7/g6": "clearance", "H7/h6": "clearance", "H8/f7": "clearance", "H7/k6": "transition",
                    "H7/n6": "transition", "H7/p6": "interference", "H7/s6": "interference"}

FDM_PROFILE = {
    "id": "fdm_default", "calibrated": False, "line_width": 0.45, "overhang_max_deg": 45, "bridge_warn": 5,
    "bridge_max": 10, "accuracy": 0.2,
    "gap_per_side": {"press": 0.05, "tight": 0.10, "slip": 0.20, "running": 0.30, "print_in_place": 0.50},
    "hole_comp_radius": 0.0, "build_volume": [256, 256, 256], "clearance_static": 0.30, "clearance_pcb": 1.00,
}


def make_sizes() -> DictSizes:
    return DictSizes(fasteners=FASTENERS, inserts=INSERTS, preferred_lengths=LENGTHS, iso2768_bands=ISO2768,
                     src={"clearance": Cite(["iso273", "mh31"], "S"), "insert": Cite(["cnck"], "V")},
                     iso286_zones=ISO286_ZONES, iso286_preferred=ISO286_PREFERRED)


@pytest.fixture
def cad_sizes() -> DictSizes:
    return make_sizes()


@pytest.fixture
def fdm_profile() -> dict:
    import copy
    return copy.deepcopy(FDM_PROFILE)


@pytest.fixture(scope="session")
def asm_ctx(tmp_path_factory):
    """Session-wide: a scratch root for reference projects + the CAD_RULES sizes and profile."""
    import copy
    return {"root": tmp_path_factory.mktemp("asm"), "S": make_sizes(), "P": copy.deepcopy(FDM_PROFILE)}
