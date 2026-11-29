"""Build or buy, per subsystem. The request, a flag or a spec field picks a path; "auto" takes the cheapest path that
meets the requirements. Every path considered is recorded with its cost and why it was or wasn't taken, so the report
and the requirements trace can say what was chosen and why.

Electronics
  custom  Benchwright designs the power board (KiCad, fab files, board report) and, for single ESCs, the PDB.
  buy     no custom PCB: a bought 5 V BEC module is soldered to the 4-in-1 ESC's battery pads. Needs a 4-in-1 ESC,
          because the catalog has no bought power distribution board for single ESCs.
Mechanical
  print   you print the parts yourself (needs a printer whose bed fits the largest part).
  service you send the STL / STEP files to a print or machining service; Benchwright writes the quote list, but has
          no service prices, so the cost shows the material only.
  buy     an off-the-shelf frame. The catalog has none that carries this layout, so this path is reported as not
          available and the printed parts stay.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .catalog import LocalCatalog
from .state import Design

ELECTRONICS = ("auto", "custom", "buy")
MECHANICAL = ("auto", "print", "service", "buy")
PCB_PRICE = 20.0             # the fab's minimum order (5 boards) at 2 oz copper, before shipping: an estimate,
                             # not searched. You pay for the order, not one board. Same figure as board.add_bom
TVS_PRICE = 0.3
BUCK_PRICE = 0.6 + 0.4 + 0.2 + 0.05      # the carrier-forge buck block's parts, as in board.add_bom


def decide_electronics(design: Design, cat: LocalCatalog) -> dict:
    from . import power_ratings as PR
    from .board import BUCK_VIN_MAX, _five_v_load
    P = design.parts
    cells = int(P["battery"]["cells"])
    v_full = cells * PR.CELL_FULL_V
    single = bool(P["esc"].get("single"))
    i5 = _five_v_load(design)
    # a UBEC on the bus is rated against what the bus can reach in a surge (the TVS clamp), not the full-charge pack
    ubec = PR.pick_ubec(cat, PR.bus_surge_v(cells), i5)
    custom_cost = PCB_PRICE + TVS_PRICE + (BUCK_PRICE if v_full <= BUCK_VIN_MAX else ubec["price"])
    opts = [{"path": "custom", "ok": True, "cost_usd": round(custom_cost, 2),
             "what": "Benchwright's power board" + (" (PDB with ESC taps)" if single else " (5 V carrier)") +
                     ", with TVS surge diode" + (", on-board 5 V buck" if v_full <= BUCK_VIN_MAX else
                                                 ", and a 5 V BEC module on its pads")},
            {"path": "buy", "ok": not single, "cost_usd": round(ubec["price"] + TVS_PRICE, 2),
             "what": f"{ubec['name']} and a TVS surge diode soldered to the 4-in-1 ESC's battery pads, no custom PCB",
             "why_not": "single ESCs need a power distribution board, and the catalog has no bought one" if single
             else ""}]
    return _pick(design, "electronics", opts, {"ubec": ubec, "i_5v_a": i5})


def decide_mechanical(design: Design) -> dict:
    opts = [{"path": "print", "ok": True, "cost_usd": None, "what": "print the parts yourself (material cost only)"},
            {"path": "service", "ok": True, "cost_usd": None,
             "what": "send the STL and STEP files to a print or machining service (quote list written; service "
                     "prices not included)"},
            {"path": "buy", "ok": False, "cost_usd": None, "what": "an off-the-shelf frame",
             "why_not": "the catalog has no bought frame that carries this layout (stack, battery, claw)"}]
    return _pick(design, "mechanical", opts, {})


def _pick(design: Design, key: str, opts: list, extra: dict) -> dict:
    want = getattr(design.spec, key, "auto") or "auto"
    src = design.spec.source.get(key, "default")
    ok = [o for o in opts if o["ok"]]
    if want != "auto":
        hit = next((o for o in opts if o["path"] == want), None)
        if hit and hit["ok"]:
            choice, why = hit, f"you asked for {want}" if src != "default" else f"{key} set to {want}"
        else:
            choice = min(ok, key=lambda o: (o["cost_usd"] is None, o["cost_usd"] or 0))
            why = f"{want} isn't available here ({hit['why_not'] if hit else 'unknown option'}), so {choice['path']}"
    else:
        priced = [o for o in ok if o["cost_usd"] is not None]
        choice = min(priced, key=lambda o: o["cost_usd"]) if priced else ok[0]
        why = (f"cheapest path that meets the requirements (${choice['cost_usd']:.2f} against " +
               ", ".join(f"{o['path']} ${o['cost_usd']:.2f}" for o in priced if o is not choice) + ")"
               if priced and len(priced) > 1 else
               "printing them yourself costs only the material; a service adds its own price"
               if key == "mechanical" else "the only path available")
    rec = {"asked": want, "asked_by": src, "choice": choice["path"], "why": why, "options": opts, **extra}
    design.numbers.setdefault("sourcing", {})[key] = rec
    return rec


def bought_board(design: Design, rec: dict) -> dict:
    """The design.board record for the buy path: a 5 V BEC module, no PCB."""
    u = rec["ubec"]
    sz = list(u.get("size_mm") or [25.0, 15.0, 6.0])
    z = design.layout.get("z_bottom_plate", 0.0) + 3.0 + 3.0
    i_in = design.numbers["power"]["feed"]["i_in"]
    zt = round(z + 1.6, 2)
    # Where each lead lands: the BEC sits where the custom board would, so the harness routes to the same spots.
    pads = {k: [x, y, zt] for k, (x, y) in _BEC_PADS_XY.items()}
    return {"kind": "bought", "title": f"bought 5 V BEC ({u['name']})", "size_mm": sz, "z_mm": z, "mass_g": float(u["mass_g"]),
            "cells": int(design.parts["battery"]["cells"]), "five_v_source": "bec", "taps": 0,
            "copper": {"i_feed_a": round(i_in, 3), "i_5v_a": round(rec["i_5v_a"], 3)}, "files": {}, "nets": 0,
            "parts": 0, "pads_drone_mm": pads, "drc": [], "erc": {}, "buck_reference": None}


_BEC_PADS_XY = {
    "VIN+": (-5.5, 14.4), "VIN-": (-5.5, 7.4),
    "FC:VBAT": (-15.0, 3.0), "FC:GND": (-15.0, 0.46), "FC:5V": (-15.0, -2.08),
    "5V AUX:5V": (15.0, 3.0), "5V AUX:GND": (15.0, 0.46),
    "SERVO:S": (-2.54, -19.9), "SERVO:5V": (0.0, -19.9), "SERVO:GND": (2.54, -19.9),
    "SERVO IN:S": (-2.54, -22.44), "SERVO IN:5V": (0.0, -22.44), "SERVO IN:GND": (2.54, -22.44),
}


def write_service_list(design: Design, out: Path) -> Path | None:
    """The quote list a print or machining service needs: file, material, quantity, volume, infill."""
    rec = design.numbers.get("sourcing", {}).get("mechanical", {})
    if rec.get("choice") != "service":
        return None
    out.mkdir(parents=True, exist_ok=True)
    p = out / "print_service_quote.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["part", "file", "material", "qty", "volume_cm3", "mass_g_each", "infill"])
        for name, c in sorted(design.chassis.items()):
            stl = Path(c.get("stl", "")).name if c.get("stl") else ""
            w.writerow([name, stl, c.get("material", ""), c.get("qty", 1), round(float(c.get("volume_cm3", 0)), 2),
                        round(float(c.get("mass_g", 0)), 2), c.get("infill", "")])
    design.files["print_service_quote"] = str(p)
    return p


# ---------------------------------------------------------------------------------- wording for the buy path
# On the buy path there is no power board: the 5 V BEC's input goes on the ESC's battery pads, its output feeds the
# flight controller, the peripherals take 5 V from the flight controller's pads, and the servo UBEC goes straight to
# the servo. These rewrite the build book, the wiring table and the harness steps to say so.
_BOUGHT = [
    ("Run a short pair from the ESC's battery pads down to the power board's VIN+ and VIN- pads (it taps VBAT for "
     "the 5 V supply and the voltage sense).", "Solder the TVS surge diode across the ESC's battery pads, the "
     "band (cathode) to the + pad, then solder the 5 V BEC's input leads to the same pads, red to +."),
    ("Connect the board's FC pads to the flight controller's VBAT, GND and 5 V inputs.",
     "Connect the 5 V BEC's output to the flight controller's 5 V and GND pads, and run a sense wire from the ESC's "
     "battery + pad to the flight controller's VBAT pad."),
    ("Lower the power board over the bolts, arrow forward.",
     "Stick the 5 V BEC to the bottom plate beside the stack with double-sided foam tape."),
    ("power board feed (VIN+ and VIN-)", "5 V BEC input (IN+ and IN-)"),
    ("power board VIN+", "5 V BEC IN+"), ("power board VIN-", "5 V BEC IN-"),
    ("power board FC:VBAT", "ESC battery + pad (VBAT sense)"), ("power board FC:GND", "5 V BEC OUT-"),
    ("power board FC:5V", "5 V BEC OUT+"),
    ("power board 5V AUX:5V", "FC 5V pad"), ("power board 5V AUX:GND", "FC GND pad"),
    ("power board SERVO IN:5V", "servo + (red)"), ("power board SERVO IN:GND", "servo - (brown/black)"),
    ("power board SERVO IN:S", "servo signal (orange/white)"),
    ("power board / FC", "FC"), ("the power board's", "the 5 V BEC's"), ("the power board", "the 5 V BEC"),
    ("power board's", "5 V BEC's"), ("the board's", "the BEC's"), ("power board", "5 V BEC"),
]


def bought(design: Design) -> bool:
    return (design.board or {}).get("kind") == "bought"


def relabel(design: Design, text: str) -> str:
    if not text or not bought(design):
        return text
    for a, b in _BOUGHT:
        text = text.replace(a, b)
    return text


def relabel_rows(design: Design, rows: list[dict]) -> list[dict]:
    """Wiring rows for the buy path: endpoints renamed; the power board's own servo pass-through rows dropped."""
    if not bought(design):
        return rows
    out = []
    for r in rows:
        if str(r.get("from", "")).startswith("power board SERVO:"):
            continue                       # the servo UBEC and FC signal now go straight to the servo
        out.append({**r, **{k: relabel(design, r[k]) for k in ("from", "to", "note") if isinstance(r.get(k), str)}})
    return out
