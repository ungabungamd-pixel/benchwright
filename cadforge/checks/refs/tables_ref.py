"""CAD_RULES §2 profile and §12 tables, transcribed by hand for the C1 mutation suite ONLY.

The production source of sizes is cadforge.tables (build step P0, YAML + golden tests). This transcription exists so
the checks and their C1 suite can run before P0 lands; `test_tables_ref_matches_p0` cross-checks every value here
against cadforge.tables as soon as lookup_standard is implemented. Values are copied from CAD_RULES.md
rules-2026.11.26-draft1 (sources in the comments); nothing is remembered or invented.
"""
from __future__ import annotations

import copy

# CAD_RULES §2 cadforge/profiles/fdm_default.yaml
FDM_DEFAULT_PROFILE: dict = {
    "id": "fdm_default", "calibrated": False,
    "line_width": 0.45,                 # prusa_kb V
    "overhang_max_deg": 45,             # hubs_fdm / uzh_fdm V
    "bridge_warn": 5,                   # hubs_fdm V
    "bridge_max": 10,                   # hydra_fff V
    "accuracy": 0.2,                    # prusa_kb V
    "gap_per_side": {"press": 0.05, "tight": 0.10, "slip": 0.20, "running": 0.30, "print_in_place": 0.50},
    "hole_comp_radius": 0.0,
    "build_volume": [256, 256, 256],    # PLACEHOLDER (U)
    "clearance_static": 0.30,           # D
    "clearance_pcb": 1.00,              # D
}

# CAD_RULES §12.1: size -> P, tap, clr [fine, medium, coarse], head [dk, k], cbore (din974, mh, depth), nut [s, m],
#                  insert [hole, min_wall, L_std, L_short]
FASTENERS: dict = {
    "M2":   dict(P=0.40, tap=1.60, clr=(2.2, 2.4, 2.6), head=(3.8, 2.0), cbore=(None, 4.40, 2.4), nut=(4.0, 1.6),
                 insert=(3.2, 1.3, 3.0, None)),
    "M2.5": dict(P=0.45, tap=2.05, clr=(2.7, 2.9, 3.1), head=(4.5, 2.5), cbore=(None, 5.40, 2.9), nut=(5.0, 2.0),
                 insert=(4.0, 1.6, 4.0, None)),
    "M3":   dict(P=0.50, tap=2.50, clr=(3.2, 3.4, 3.6), head=(5.5, 3.0), cbore=(6.5, 6.50, 3.4), nut=(5.5, 2.4),
                 insert=(4.0, 1.6, 5.7, 3.0)),
    "M4":   dict(P=0.70, tap=3.30, clr=(4.3, 4.5, 4.8), head=(7.0, 4.0), cbore=(8.0, 8.25, 4.4), nut=(7.0, 3.2),
                 insert=(5.6, 2.1, 8.1, 4.0)),
    "M5":   dict(P=0.80, tap=4.20, clr=(5.3, 5.5, 5.8), head=(8.5, 5.0), cbore=(10.0, 9.75, 5.4), nut=(8.0, 4.7),
                 insert=(6.4, 2.6, 9.5, 5.8)),
    "M6":   dict(P=1.00, tap=5.00, clr=(6.4, 6.6, 7.0), head=(10.0, 6.0), cbore=(11.0, 11.25, 6.4), nut=(10.0, 5.2),
                 insert=(8.0, 3.3, 12.7, None)),
    "M8":   dict(P=1.25, tap=6.80, clr=(8.4, 9.0, 10.0), head=(13.0, 8.0), cbore=(15.0, 14.25, 8.4), nut=(13.0, 6.8),
                 insert=(9.7, 3.3, 12.7, None)),   # insert row suspect (CAD_RULES §17)
}
ISO4762_LENGTHS = [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40]      # §12.1 (S)
SERIES = {"fine": 0, "medium": 1, "coarse": 2}

# §12.4 ISO 286 deviations (um) [upper, lower]; bands "over ... up to and including"
ISO286_BANDS = [(3, 6), (6, 10), (10, 18), (18, 30), (30, 50)]
ISO286 = {
    "H7": [(12, 0), (15, 0), (18, 0), (21, 0), (25, 0)],
    "g6": [(-4, -12), (-5, -14), (-6, -17), (-7, -20), (-9, -25)],
    "h6": [(0, -8), (0, -9), (0, -11), (0, -13), (0, -16)],
    "f7": [(-10, -22), (-13, -28), (-16, -34), (-20, -41), (-25, -50)],
    "k6": [(9, 1), (10, 1), (12, 1), (15, 2), (18, 2)],
    "n6": [(16, 8), (19, 10), (23, 12), (28, 15), (33, 17)],
    "p6": [(20, 12), (24, 15), (29, 18), (35, 22), (42, 26)],
    "s6": [(27, 19), (32, 23), (39, 28), (48, 35), (59, 43)],      # U outside 10-18
}
# §12.5 ISO 2768-1 linear (+-mm)
ISO2768_BANDS = [(0.5, 3), (3, 6), (6, 30), (30, 120), (120, 400), (400, 1000)]
ISO2768 = {"f": [0.05, 0.05, 0.1, 0.15, 0.2, 0.3], "m": [0.1, 0.1, 0.2, 0.3, 0.5, 0.8]}

INSERT_SPECS = {"CNCK-M3x5.7": ("M3", "std"), "CNCK-M3x3.0": ("M3", "short")}
# §12.3 "M3x5.7 ≈ 4.6" (cnck, U): the real OD of the STANDARD-length insert; no other size has one in CAD_RULES
INSERT_OD = {"M3": 4.6}


def profile() -> dict:
    return copy.deepcopy(FDM_DEFAULT_PROFILE)


def lookup(table: str, key: str) -> dict:
    """Same (table, key) -> values contract as cadforge.checks.std documents for cadforge.tables."""
    if table == "iso273_clearance":
        size, series = key.split(":")
        return {"d": FASTENERS[size]["clr"][SERIES[series]]}
    if table == "tap_drill":
        return {"d": FASTENERS[key]["tap"], "pitch": FASTENERS[key]["P"]}
    if table == "iso4762_shcs":
        dk, k = FASTENERS[key]["head"]
        return {"dk": dk, "k": k}
    if table == "iso4762_lengths":
        return {"lengths": list(ISO4762_LENGTHS)}
    if table == "cbore":
        din, mh, depth = FASTENERS[key]["cbore"]
        return {"d": max(x for x in (din, mh) if x is not None), "din974": din, "mh": mh, "depth": depth}
    if table == "iso4032_nut":
        s, m = FASTENERS[key]["nut"]
        return {"s": s, "m": m}
    if table == "heat_set_insert":
        if key.endswith(":od"):
            return {"od": INSERT_OD[key[:-3]]}                  # KeyError: no OD tabulated for that size
        size, which = INSERT_SPECS[key] if key in INSERT_SPECS else (key, "std")
        hole, wall, L_std, L_short = FASTENERS[size]["insert"]
        L = L_std if which == "std" else L_short
        if L is None:
            raise KeyError(f"{key}: no {which} insert length")
        return {"hole": hole, "min_wall": wall, "L": L, "thread": size}
    if table == "self_tap":
        d = float(key[1:])
        return {"pilot": round(0.8 * d, 4), "pilot_hs": round(0.88 * d, 4), "boss_od_min": 2.0 * d,
                "engagement_min": 2.0 * d}
    if table == "iso286_fit":
        fit, d = key.split("@")
        hole, shaft = fit.split("/")
        d = float(d)
        band = next(i for i, (lo, hi) in enumerate(ISO286_BANDS) if lo < d <= hi)
        return {"hole": list(ISO286[hole][band]), "shaft": list(ISO286[shaft][band])}
    if table == "iso2768":
        cls, length = key.split(":")
        length = float(length)
        band = next(i for i, (lo, hi) in enumerate(ISO2768_BANDS) if lo <= length <= hi)
        return {"tol": ISO2768[cls][band]}
    if table == "fdm_fit":
        return {"gap_per_side": FDM_DEFAULT_PROFILE["gap_per_side"][key]}
    raise KeyError(f"unknown table {table!r}")
