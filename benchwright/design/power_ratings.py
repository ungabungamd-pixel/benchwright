"""Electrical ratings for the battery bus, worked out by calculators before any board is drawn.

Every voltage and current rating the boards and the harness pick comes from here:

- dc_bus_voltage_ratings: the TVS diode, and the rated voltage every capacitor, MOSFET and diode on the bus needs
  (derating rules from NSWC Crane SD-18 and NASA PD-ED-1201, plus the TVS clamp, which the bus can reach in a surge);
- motor_bus_capacitor: the bulk capacitance across the ESC's battery pads, from the allowed droop in one PWM period;
- converter_power_balance: what the 5 V source draws from the pack, which sizes its feed copper and wires;
- connector_current_rating: whether the battery connector carries the hover and full-throttle current.

The parts are then chosen from the catalog (the lightest bus capacitor and UBEC that clear the numbers), and
`check(design)` gates every chosen rating against what the calculators asked for.
"""
from __future__ import annotations

from .catalog import LocalCatalog
from .ledger import Ledger
from .state import Design

CELL_FULL_V = 4.2        # LiPo / Li-ion full charge per cell
CELL_LOADED_V = 3.3      # per cell, loaded near the end of a flight: the lowest input the 5 V source sees
BUCK_VIN_MAX = 17.0      # TPS563201 input limit (carrier-forge, from the KiCad symbol)
VCC_DRIVE = 12.0         # ESC gate-driver supply
PN_PREFIXES = ("SMBJ", "SMAJ", "TPS", "IR21", "1N4")


def _v(x: float, unit: str) -> str:
    return f"{x:.4g} {unit}"


def rate(design: Design, ledger: Ledger, cat: LocalCatalog | None = None, force_bec: bool = False) -> dict:
    """Run the bus calculators and pick the bus capacitor, the 5 V source and check the battery connector."""
    from .board import _five_v_load          # the board module owns the 5 V load list
    cat = cat or LocalCatalog()
    P, N = design.parts, design.numbers
    cells = int(P["battery"]["cells"])
    v_full = round(cells * CELL_FULL_V, 2)
    v_low = round(cells * CELL_LOADED_V, 2)
    i_peak = float(N.get("i_total_a") or 4 * float(N.get("i_motor_a", 20.0)))
    bus = ledger.calc("dc_bus_voltage_ratings", {"v_full": _v(v_full, "V")})
    capc = ledger.calc("motor_bus_capacitor", {"v_bus": _v(v_full, "V"), "i_peak": _v(i_peak, "A")})
    fits = [c for c in cat.parts("bus_caps") if c["v_rated"] >= bus["electrolytic_rated"] - 1e-9
            and c["c_uf"] >= capc["c_min"] - 1e-9]
    cap = min(fits, key=lambda c: (c["mass_g"], c["price"])) if fits else None
    # where the bus capacitor goes: on a PDB the battery leads land on the board, so the capacitor sits there; with a
    # 4-in-1 ESC the leads land on the ESC, so the capacitor goes across the ESC's own battery pads
    on_board = bool(P["esc"].get("single"))

    i5 = _five_v_load(design)
    # the 5 V source sits on the bus, so its input rating must cover what the bus can reach: the TVS clamp, the same
    # voltage the capacitors and MOSFETs are rated against. Bought electronics get the same TVS, soldered across the
    # ESC's battery pads, so a BEC is never rated only against the working voltage (a spike reaches the clamp)
    v_in_need = bus["tvs_v_c"]
    if v_in_need <= BUCK_VIN_MAX and not force_bec:
        five = {"kind": "buck", "name": "TI TPS563201 buck (carrier-forge block)", "vin_max": BUCK_VIN_MAX,
                "i_max_a": 2.0, "eff": 0.85, "eff_note": "TPS563201 datasheet efficiency curve, ~85 % at 1-2 A "
                "from 12 V (typical)"}
    else:
        five = {"kind": "bec", **pick_ubec(cat, v_in_need, i5)}
    feed = ledger.calc("converter_power_balance", {"vin": _v(v_low, "V"), "vout": "5 V", "i_out": _v(i5, "A"),
                                                   "efficiency": f"{five['eff']:g}"})
    out = {"cells": cells, "v_full": v_full, "v_low": v_low, "i_peak_a": round(i_peak, 2),
           "bus": bus, "bus_cap_calc": capc, "bus_cap": cap, "bus_cap_on_board": on_board,
           "five_v": five, "i_5v_a": i5, "feed": feed, "tvs_fitted": True, "tvs_on_esc_pads": force_bec,
           "v_in_need": v_in_need}
    N["power"] = out
    ledger.emit("note", msg=f"bus {v_full:g} V: TVS {bus['tvs_part']} (clamps {bus['tvs_v_c']:g} V), electrolytics "
                f"{bus['electrolytic_rated']:g} V, ceramics {bus['ceramic_rated']:g} V, MOSFETs >= "
                f"{bus['mosfet_vds_min']:.1f} V; bus capacitor >= {capc['c_min']:.0f} uF -> "
                f"{cap['name'] if cap else 'none in the catalog'}")
    return out


SERVO_STALL_MARGIN = 1.2     # servo UBEC current over the servo's stall current (Benchwright assumption)


def pick_ubec(cat: LocalCatalog, v_full: float, i_need: float) -> dict:
    """Lightest UBEC whose input rating covers a full pack and whose output covers the load; the strongest if none."""
    ok = [u for u in cat.parts("ubecs") if u["vin_max"] >= v_full and u["i_max_a"] >= i_need]
    if ok:
        return min(ok, key=lambda u: (u["mass_g"], u["price"]))
    return max(cat.parts("ubecs"), key=lambda u: (u["vin_max"] >= v_full, u["i_max_a"]))


def bus_surge_v(cells: int) -> float:
    """What the battery bus can reach in a surge: the clamp of the TVS that a pack of this many cells gets
    (engcalc dc_bus_voltage_ratings). Anything wired to the bus, a UBEC included, is rated against it."""
    from engcalc import calc_run
    r = calc_run("dc_bus_voltage_ratings", {"v_full": _v(round(cells * CELL_FULL_V, 2), "V")})
    return float(r["outputs"]["tvs_v_c"]["value"])


def servo_ubec(design: Design, cat: LocalCatalog | None = None) -> dict:
    sv = design.parts.get("servo") or {}
    bat = design.parts.get("battery")         # before propulsion runs, screen for the largest pack the catalog has
    cells = int(bat["cells"]) if bat else max(int(b["cells"]) for b in (cat or LocalCatalog()).parts("batteries"))
    return pick_ubec(cat or LocalCatalog(), bus_surge_v(cells), float(sv.get("stall_a", 1.0)) * SERVO_STALL_MARGIN)


def cap_value(cap: dict) -> str:
    """Footprint value of a bus capacitor, e.g. '1500u 50V'."""
    return f"{cap['c_uf']:g}u {cap['v_rated']:g}V"


def check(design: Design, ledger: Ledger) -> None:
    """PART-RATINGS: every rating chosen for a part on the bus clears what the calculators asked for."""
    pw = design.numbers.get("power")
    if not pw:
        return
    bus, capc, cap = pw["bus"], pw["bus_cap_calc"], pw["bus_cap"]
    rows, bad = [], []

    def need(label, have, want, unit="V", more_is_better=True):
        ok = have >= want - 1e-9 if more_is_better else have <= want + 1e-9
        rows.append({"part": label, "have": have, "need": want, "unit": unit, "ok": ok,
                     "rule": ">=" if more_is_better else "<="})
        if not ok:
            bad.append(f"{label} {have:g} {unit} {'<' if more_is_better else '>'} {want:.4g} {unit}")

    tvs = pw.get("tvs_fitted", True)
    if tvs:
        need(f"TVS {bus['tvs_part']} stand-off", bus["tvs_v_r"], pw["v_full"] * 1.05)
    if cap:
        need(f"bus capacitor {cap_value(cap)} voltage", cap["v_rated"], bus["electrolytic_min"])
        need(f"bus capacitor {cap_value(cap)} capacitance", cap["c_uf"], capc["c_min"], "uF")
        if tvs:
            need("TVS clamp under the bus capacitor rating", bus["tvs_v_c"], cap["v_rated"], more_is_better=False)
    else:
        bad.append("no bus capacitor in the catalog clears the voltage and capacitance")
    esc = design.numbers.get("esc_board", {})
    for key in ("cbulk_v", "celec_v"):
        if key in esc:
            want = bus["ceramic_min"] if key == "cbulk_v" else bus["electrolytic_min"]
            need(f"ESC {'ceramic' if key == 'cbulk_v' else 'electrolytic'} bulk capacitor", esc[key], want)
    if "fet_vds" in esc:
        need("ESC MOSFET V_DS", esc["fet_vds"], bus["mosfet_vds_min"])
    if "boot_diode_vr" in esc:
        need("ESC bootstrap diode V_R", esc["boot_diode_vr"], (bus["tvs_v_c"] + VCC_DRIVE))
    if "vcc_cap_v" in esc:
        need("ESC driver-supply capacitor", esc["vcc_cap_v"], VCC_DRIVE / 0.6)
    five = pw["five_v"]
    need(f"5 V source input ({five['name']}) against the "
         + ("TVS clamp" if tvs else "bus working voltage with spikes"), five["vin_max"],
         pw.get("v_in_need", bus["tvs_v_c"] if tvs else bus["v_working"]))
    need(f"5 V source current ({five['name']})", five["i_max_a"], pw["i_5v_a"], "A")
    for r in design.numbers.get("ubec_checks", []):
        need(r["part"], r["have"], r["need"], r["unit"])
    design.numbers["part_ratings"] = rows
    design.check("PART-RATINGS", not bad, f"all {len(rows)} part ratings on the {pw['v_full']:g} V bus clear the "
                 "derating rules" + ((" and the TVS clamp (TVS soldered across the ESC's battery pads)" if
                 pw.get("tvs_on_esc_pads") else " and the TVS clamp") if tvs else " (no TVS fitted)") if not bad else "; ".join(bad[:4]), "board",
                 value=len(rows) - len(bad), limit=len(rows))
    # battery connector, with the final numbers: hover power at the end-of-flight pack voltage, all motors flat out
    N = design.numbers
    i_peak = float(N.get("i_total_a") or pw["i_peak_a"])
    i_hover = float(N["hover_w"]) / pw["v_low"] if N.get("hover_w") else i_peak * 0.2
    conn_name = design.parts["battery"].get("connector", "XT60")
    c = {"name": conn_name, **ledger.calc("connector_current_rating", {
        "connector": conn_name, "i_continuous": _v(i_hover, "A"), "i_peak": _v(i_peak, "A")})}
    pw.update(connector=c, i_hover_a=round(i_hover, 2), i_peak_a=round(i_peak, 2))
    design.check("CONNECTOR-CONT", c["continuous_use"] <= 100, f"{c['name']} carries {pw['i_hover_a']:.1f} A at "
                 f"hover, {c['continuous_use']:.0f} % of its derated {c['rated_continuous']:g} A rating",
                 "board", value=round(c["continuous_use"], 1), limit=100)
    design.check("CONNECTOR-PEAK", c["peak_use"] <= 100, f"{c['name']} burst rating {c['rated_peak']:g} A against "
                 f"{pw['i_peak_a']:.0f} A at full throttle on all motors" +
                 ("" if c["peak_use"] <= 100 else f"; {c['smallest_fit']} is the smallest that fits"), "board",
                 value=round(c["peak_use"], 1), limit=100)
    rip_ok = bool(cap) and cap["ripple_a"] >= capc["ripple_rms"]
    design.check("BUS-CAP-RIPPLE", rip_ok, f"at full throttle the bus carries {capc['ripple_rms']:.0f} A RMS of PWM "
                 f"ripple against the electrolytic's {cap['ripple_a']:g} A rating" +
                 ("" if rip_ok else "; not checked: it relies on the bought ESC's own ceramic capacitors carrying "
                  "the rest, which its data sheet has to confirm. The electrolytic holds the bus up between pulses "
                  "and soaks up lead spikes") if cap else "no bus capacitor", "board", severity="warn")


def check_bom_schematic(design: Design) -> None:
    """BOM-SCHEMATIC: the fab BOM, the schematic (footprint values) and the build BOM name the same parts."""
    probs, n = [], 0
    fab = design.numbers.get("fab", {})
    for stem, r in fab.items():
        for row in r.get("bom_rows", []):
            n += 1
            val, mpn = row.get("_value", ""), row.get("Comment", "")
            # a value written as a part number (SMBJ28A, TPS563201, IR2101, 1N4148WS) must be the part ordered
            if val.upper().startswith(PN_PREFIXES) and row.get("LCSC Part #") and \
                    not mpn.upper().startswith(val.upper()):
                probs.append(f"{stem}: footprint value {val} but the fab BOM orders {mpn}")
    pw = design.numbers.get("power", {})
    tvs = pw.get("bus", {}).get("tvs_part")
    b = getattr(design, "_board_obj", None)
    fp_vals = {f.value for f in b.fps} if b is not None else set()
    for line in design.bom:
        n += 1
        if line.ref == "tvs" and tvs and b is not None and (tvs not in line.name or tvs not in fp_vals):
            probs.append(f"build BOM TVS line '{line.name}' does not match the board's {tvs}")
        if line.ref in ("cap_bulk", "hw-cap-bus") and pw.get("bus_cap"):
            if cap_value(pw["bus_cap"]).split()[0] not in line.name.replace(" uF", "u"):
                probs.append(f"build BOM capacitor line '{line.name}' does not match {cap_value(pw['bus_cap'])}")
    caps = [l for l in design.bom if l.ref in ("cap_bulk", "hw-cap-bus")]
    if len(caps) > 1:
        probs.append(f"{len(caps)} motor bus capacitors in the build BOM; there must be one")
    design.check("BOM-SCHEMATIC", not probs, f"fab BOM, schematic values and the build BOM name the same parts "
                 f"({n} lines compared)" if not probs else "; ".join(probs[:4]), "dfm", value=len(probs), limit=0)
