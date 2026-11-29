"""Standard metric fastener hardware: ISO 273 clearance holes, ISO 4762 socket head cap screws, ISO 4032 nuts,
ISO 7089 washers and counterbores (table lookups wrapped as calculators so a search finds them)."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, calculator, cite, get_table

from ._common import lookup_row, parse_metric

ISO273 = cite("ISO 273:1979, Fasteners - Clearance holes for bolts and screws",
              "Table 1 (fine / medium / coarse series), via the AMES clearance hole chart",
              url="https://amesweb.info/Screws/Metric-Clearance-Hole-Chart.aspx")
ISO4762 = cite("ISO 4762:2004, Hexagon socket head cap screws", "Table 1 (dk max, k max, s nominal)")
ISO4032 = cite("ISO 4032:2012, Hexagon regular nuts (style 1)", "Table 1 (s, m max)")
ISO7089 = cite("ISO 7089:2000, Plain washers - Normal series - Product grade A", "Table 1 (d1, d2, h)")
HEX = cite("ISO 4032:2012, Hexagon regular nuts (style 1)", "geometry of a regular hexagon: across corners "
           "e = s / cos(30 deg) before chamfering")
CBORE = cite("local-harness CAD_RULES.md section 12.1 and rule FAST-CBORE-01 (2026-11-26): DIN 974-1 and "
             "Machinery's Handbook counterbore diameters; depth = k + margin", "12.1 fastener table, cbore column",
             url="https://amesweb.info/Screws/Metric-Counterbore-Hole-Dimensions-Chart.aspx")

SERIES = {"fine": "close fit (H12)", "medium": "normal fit (H13), the usual default",
          "coarse": "loose fit (H14), for poor positional accuracy"}


@calculator(
    id="clearance_hole_iso273",
    title="Clearance hole diameter for a metric screw (ISO 273 fine / medium / coarse)",
    description="Clearance (through) hole diameter for a metric bolt or screw from ISO 273: close/fine, "
                "normal/medium or loose/coarse series. All three series are returned.",
    inputs=[Input("size", description="nominal thread size, e.g. M3", table="machine_elements.iso273_clearance_holes"),
            Input("series", description="hole series", choices=SERIES, default="medium",
                  default_note="ISO 273 medium (normal) series is the general-purpose default")],
    outputs=[Output("diameter", "mm", "clearance hole diameter in the chosen series"),
             Output("fine", "mm", "fine (close) series diameter"),
             Output("medium", "mm", "medium (normal) series diameter"),
             Output("coarse", "mm", "coarse (loose) series diameter")],
    formula=["diameter = table(ISO 273, size, series)"],
    assumptions=["drilled or machined hole; for FDM add the printer's hole compensation",
                 "positional tolerance compatible with the chosen series"],
    citations=[ISO273],
    confidence="medium",
    tags=["clearance hole", "through hole", "bolt hole", "screw hole", "iso 273", "hole size", "drill size",
          "metric screw", "close fit", "loose fit"],
    golden=[
        Golden({"size": "M3"}, {"diameter": 3.4, "fine": 3.2, "coarse": 3.6},
               source="ISO 273 via Machinery's Handbook 31e p. 285 (local-harness CAD_RULES.md 12.1): M3 = "
                      "3.2 / 3.4 / 3.6 mm", kind="standard"),
        Golden({"size": "M10", "series": "coarse"}, {"diameter": 12.0, "medium": 11.0},
               source="ISO 273 (AMES chart): M10 = 10.5 / 11 / 12 mm", kind="standard"),
        Golden({"size": "M20", "series": "fine"}, {"diameter": 21.0},
               source="ISO 273 (AMES chart): M20 fine = 21 mm", kind="standard"),
        Golden({"size": "M7"}, raises="InputError", source="M7 is not in the verified table", kind="hand"),
    ],
)
def clearance_hole_iso273(size, series):
    v = lookup_row("machine_elements.iso273_clearance_holes", {"size": size}, ["fine", "medium", "coarse"])
    return {"diameter": v[series], **v}


@calculator(
    id="metric_screw_hardware",
    title="Metric screw hardware sizes: SHCS head, hex key, nut, washer, clearance hole, tap drill",
    description="All the CAD dimensions for one metric screw size in one call: ISO 4762 socket head cap screw "
                "head diameter / height / hex key, ISO 4032 nut width across flats / height / corners, ISO 7089 "
                "washer, ISO 273 clearance holes and the D - P tap drill.",
    inputs=[Input("size", description="nominal thread size M1.6 .. M36",
                  table="machine_elements.iso4762_socket_head_cap_screws")],
    outputs=[Output("pitch", "mm", "coarse thread pitch"),
             Output("tap_drill", "mm", "tap drill D - P"),
             Output("clearance_fine", "mm", "ISO 273 fine clearance hole"),
             Output("clearance_medium", "mm", "ISO 273 medium clearance hole"),
             Output("clearance_coarse", "mm", "ISO 273 coarse clearance hole"),
             Output("head_diameter", "mm", "SHCS head diameter dk (max)"),
             Output("head_height", "mm", "SHCS head height k (max)"),
             Output("hex_key", "mm", "hexagon socket size s"),
             Output("nut_width_across_flats", "mm", "hex nut width across flats s"),
             Output("nut_height", "mm", "hex nut height m (max)"),
             Output("nut_across_corners", "mm", "hex nut across corners, theoretical s / cos 30 deg"),
             Output("washer_inner", "mm", "washer inner diameter d1"),
             Output("washer_outer", "mm", "washer outer diameter d2"),
             Output("washer_thickness", "mm", "washer thickness h")],
    formula=["dimensions = ISO table rows for the size", ("e = s / cos(30 deg)", HEX), "tap drill = D - P"],
    assumptions=["ISO (not DIN) hardware dimensions: DIN 934 nuts are 17/19/22 mm across flats at M10/M12/M14",
                 "maximum (nominal) dimensions; real parts are slightly smaller"],
    citations=[ISO4762, ISO4032, ISO7089, ISO273,
               cite("ISO 262:1998, ISO general purpose metric screw threads - Selected sizes", "coarse pitch")],
    confidence="medium",
    tags=["screw size", "socket head cap screw", "shcs", "hex nut", "washer", "hex key", "allen key",
          "clearance hole", "tap drill", "nut trap", "cad dimensions", "m3", "m4", "m5"],
    golden=[
        Golden({"size": "M3"}, {"pitch": 0.5, "tap_drill": 2.5, "clearance_medium": 3.4, "head_diameter": 5.5,
                                "head_height": 3.0, "hex_key": 2.5, "nut_width_across_flats": 5.5,
                                "nut_height": 2.4, "nut_across_corners": 6.350853, "washer_outer": 7.0},
               rel_tol=1e-6, source="ISO 273/4762/4032 values as listed in local-harness CAD_RULES.md 12.1 for M3 "
                                    "(clr 3.4, dk 5.5, k 3.0, nut 5.5/2.4, tap 2.50); hand: e = 5.5/cos30 = 6.350853 "
                                    "mm; ISO 7089 M3 washer d2 = 7 mm", kind="standard"),
        Golden({"size": "M8"}, {"tap_drill": 6.75, "clearance_medium": 9.0, "head_diameter": 13.0,
                                "nut_width_across_flats": 13.0, "nut_height": 6.8, "washer_inner": 8.4},
               rel_tol=1e-9, source="CAD_RULES.md 12.1 for M8 (clr 9.0, dk 13.0, nut 13.0/6.8); hand: tap = 8 - 1.25 "
                                    "= 6.75 mm; ISO 7089 M8 d1 = 8.4 mm", kind="standard"),
        Golden({"size": "M10"}, {"nut_width_across_flats": 16.0, "hex_key": 8.0},
               source="ISO 4032: M10 nut s = 16 mm (DIN 934: 17 mm); ISO 4762: M10 hex key 8 mm", kind="standard"),
    ],
)
def metric_screw_hardware(size):
    t = parse_metric(size)
    clr = lookup_row("machine_elements.iso273_clearance_holes", {"size": size}, ["fine", "medium", "coarse"])
    head = lookup_row("machine_elements.iso4762_socket_head_cap_screws", {"size": size}, ["dk", "k", "s"])
    nut = lookup_row("machine_elements.iso4032_hex_nuts", {"size": size}, ["s", "m"])
    wsh = lookup_row("machine_elements.iso7089_washers", {"size": size}, ["d1", "d2", "h"])
    return {"pitch": t["p"], "tap_drill": t["d"] - t["p"], "clearance_fine": clr["fine"],
            "clearance_medium": clr["medium"], "clearance_coarse": clr["coarse"], "head_diameter": head["dk"],
            "head_height": head["k"], "hex_key": head["s"], "nut_width_across_flats": nut["s"],
            "nut_height": nut["m"], "nut_across_corners": nut["s"] / math.cos(math.radians(30.0)),
            "washer_inner": wsh["d1"], "washer_outer": wsh["d2"], "washer_thickness": wsh["h"]}


@calculator(
    id="shcs_counterbore",
    title="Counterbore diameter and depth for an ISO 4762 socket head cap screw (M2-M8)",
    description="Counterbore for a socket head cap screw to sit flush: diameter = the larger of the DIN 974-1 "
                "and Machinery's Handbook values (the local-harness FDM default) and depth = head height k "
                "plus a margin.",
    inputs=[Input("size", description="screw size M2 .. M8", table="machine_elements.shcs_counterbores"),
            Input("depth_margin", "mm", "extra depth below flush", default="0.4 mm",
                  default_note="local-harness CAD_RULES.md FAST-CBORE-01 margin k + 0.4 (a design choice, not "
                               "a standard)", min=0, max="5 mm")],
    outputs=[Output("cbore_diameter", "mm", "counterbore diameter"),
             Output("cbore_depth", "mm", "counterbore depth k + margin"),
             Output("head_height", "mm", "screw head height k"),
             Output("head_diameter", "mm", "screw head diameter dk"),
             Output("basis", "text", "which source value was used")],
    formula=[("diameter = max(DIN 974-1, Machinery's Handbook)", CBORE), ("depth = k + margin", CBORE)],
    assumptions=["screw head without washer", "for FDM also apply the printer's hole compensation"],
    citations=[CBORE, ISO4762],
    confidence="medium",
    tags=["counterbore", "socket head", "shcs", "flush screw", "cap screw pocket", "cbore"],
    golden=[
        Golden({"size": "M4"}, {"cbore_diameter": 8.25, "cbore_depth": 4.4, "head_diameter": 7.0},
               source="CAD_RULES.md 12.1: M4 cbore DIN 974 8.0 / MH 8.25 / depth 4.4 -> max = 8.25 mm; depth = "
                      "4 + 0.4 = 4.4 mm", kind="standard"),
        Golden({"size": "M2"}, {"cbore_diameter": 4.4, "cbore_depth": 2.4},
               source="CAD_RULES.md 12.1: M2 cbore - / 4.40 / 2.4 -> 4.40 mm; depth = 2.0 + 0.4 = 2.4 mm",
               kind="standard"),
        Golden({"size": "M6", "depth_margin": "1 mm"}, {"cbore_diameter": 11.25, "cbore_depth": 7.0},
               source="hand: M6 max(11.0, 11.25) = 11.25 mm; depth = 6 + 1 = 7 mm", kind="hand"),
        Golden({"size": "M10"}, raises="InputError", source="M10 not in the counterbore table", kind="hand"),
    ],
)
def shcs_counterbore(size, depth_margin):
    lookup_row("machine_elements.shcs_counterbores", {"size": size}, ["mh"])        # records the citation
    row = next(r for r in get_table("machine_elements.shcs_counterbores").rows if r["size"] == size)
    head = lookup_row("machine_elements.iso4762_socket_head_cap_screws", {"size": size}, ["dk", "k"])
    cands = {k: row[k] for k in ("din974", "mh") if row.get(k) is not None}
    basis = max(cands, key=cands.get)
    label = {"din974": "DIN 974-1", "mh": "Machinery's Handbook"}[basis]
    return {"cbore_diameter": cands[basis], "cbore_depth": head["k"] + depth_margin, "head_height": head["k"],
            "head_diameter": head["dk"], "basis": f"{label} ({cands[basis]:g} mm, larger of "
                                                  + " / ".join(f"{v:g}" for v in cands.values()) + ")"}
