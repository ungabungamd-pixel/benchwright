"""Every catalog vehicle, checked against the request the same way, through engcalc.

For each candidate:
  speed      the pavement speed it is known for (a test speed if a page gave one, else the maker's claim times
             the claim derate), the wheel power that speed takes (fluids.drag_force + power_motors.
             wheel_drive_sizing on asphalt), then the speed the same power gives on grass (solved, and the answer
             checked with the same two calculators)
  field      ground clearance and tyre size against the grass height
  launch     time to the target speed at the grip a grass launch gives (linear_motion_constant_acceleration)
  turning    whether it slides or tips first in a hard turn (tip_over_stability)
  dog        impact energy and force with the printed bumper (impact_stopping_force), and the dog-safe rules:
             hard-case battery, tethered body pins, rounded bumper, a throttle limit for play near dogs
  battery    current at full speed against the pack's rating, and run time
  cost       the whole bill: vehicle, battery and charger if not included, printed parts and ties

A value no page gave makes the checks that need it fail as "not shown": Benchwright never guesses a pass.
"""
from __future__ import annotations

import math

from ..ledger import Ledger
from ..state import BomLine, Design

G = 9.80665


def _q(ledger: Ledger | None, cid: str, inputs: dict) -> dict:
    if ledger is not None:
        return ledger.calc(cid, inputs)
    from ... import tools
    r = tools.run(cid, inputs)
    return {k: v.get("value") for k, v in r.get("outputs", {}).items()}


def wheel_power(ledger, m_kg, tyre_m, wheels, v, crr, cda, rho) -> tuple[float, float, float]:
    roll = _q(ledger, "power_motors.wheel_drive_sizing",
              {"mass": f"{m_kg:.4f} kg", "wheel_diameter": f"{tyre_m:.4f} m", "driven_wheels": wheels,
               "speed": f"{v:.4f} m/s", "rolling_coefficient": crr, "acceleration": "0 m/s^2", "slope": "0 deg",
               "efficiency": 1, "friction_coefficient": 0.6, "drive_weight_fraction": 1})
    drag = _q(ledger, "fluids.drag_force", {"drag_coefficient": cda[0], "area": f"{cda[1]:.5f} m^2",
                                            "velocity": f"{v:.4f} m/s", "density": f"{rho} kg/m^3"})
    return roll["wheel_power"] + drag["power"], roll["wheel_power"], drag["power"]


def solve_speed(m_kg, tyre_m, wheels, p_avail, crr, cda, rho) -> float:
    lo, hi = 0.1, 60.0
    for _ in range(50):
        mid = (lo + hi) / 2
        p = (crr * m_kg * G + 0.5 * rho * cda[0] * cda[1] * mid ** 2) * mid
        lo, hi = (mid, hi) if p < p_avail else (lo, mid)
    return (lo + hi) / 2


def evaluate(spec, veh: dict, cat: dict, ledger: Ledger, parts: dict) -> Design:
    A = {k: v["value"] for k, v in cat["assumptions"].items()}
    d = Design(spec, variant=veh["id"])
    N = d.numbers
    d.parts = {"vehicle": veh}
    reqs = []

    def req(rid, label, want, measured, unit, ok, note=""):
        margin = (round((measured - want) / want, 3) if isinstance(measured, (int, float)) and
                  isinstance(want, (int, float)) and want else None)
        reqs.append({"id": rid, "label": label, "want": want, "measured": measured, "unit": unit, "ok": bool(ok),
                     "allowed": False, "margin": margin, "note": note})
        d.check(rid, ok, f"{label}: {note}", "requirements", value=measured, limit=want)

    # ---- battery and charger: what the vehicle needs beyond its box
    bat = None
    if veh.get("battery_included"):
        bi = veh["battery_included"]
        bat = {"id": "included", "name": f"{bi['cells']}S {bi['mah']} mAh LiPo (in the box)", "cells": bi["cells"],
               "mah": bi["mah"], "c": bi.get("c"), "hardcase": bi.get("hardcase"), "price": 0.0,
               "mass_g": veh.get("battery_mass_g_est"), "included": True}
    else:
        need = veh.get("battery_need") or {}
        fits = [b for b in cat["batteries"] if b["connector"] == need.get("connector") and
                b["cells"] == veh["cells"] and (b["hardcase"] or not need.get("hardcase"))]
        if fits:
            bat = dict(min(fits, key=lambda b: b["price"]), included=False)
    chg = None
    if veh.get("charger_included") is False or (veh.get("charger_included") is None and not veh.get("battery_included")):
        conn = (bat or {}).get("connector") or (veh.get("battery_need") or {}).get("connector")
        fits = [c for c in cat["chargers"] if conn in c["connectors"]]
        chg = min(fits, key=lambda c: c["price"]) if fits else None
    d.parts["battery"], d.parts["charger"] = bat, chg

    # ---- the bill
    usd = veh["currency"] == "USD"
    d.bom.append(BomLine("vehicle", veh["name"], 1, veh["price"] if usd else 0.0, veh.get("mass_g") or 0,
                         veh["price_source"], "buy", "" if usd else f"priced in {veh['currency']} only"))
    if bat and not bat.get("included"):
        d.bom.append(BomLine("battery", bat["name"], 1, bat["price"], bat["mass_g"], bat["price_source"], "buy"))
    elif bat:
        d.bom.append(BomLine("battery", bat["name"], 1, 0.0, bat.get("mass_g") or 0,
                             "in the vehicle's box; mass estimated", "buy", "included"))
    if chg:
        d.bom.append(BomLine("charger", chg["name"], 1, chg["price"], 0, chg["price_source"], "buy",
                             "not carried on the car"))
    for name, p in parts.items():
        d.bom.append(BomLine(name, p["title"], p["qty"], p["price_each"], p["mass_g"], "printed", "print"))
    d.bom.append(BomLine("hw-zip-tie-200", "zip tie, 4.8 x 200 mm, nylon", 4, 0.05, 1.0, "catalog (typical)",
                         "hardware", "holds the bumper cover on"))
    priced = usd and bat is not None and (chg is not None or veh.get("charger_included") or
                                          (bat or {}).get("included"))
    N["priced"] = priced
    N["price_gaps"] = [g for g, miss in (("vehicle price in USD", not usd), ("a battery that fits", bat is None),
                                         ("a charger", not (chg or veh.get("charger_included") or
                                                            (bat or {}).get("included"))),
                                         ("the battery's mass", bat is not None and bat.get("mass_g") is None))
                       if miss]
    # a pack in the box with no stated charger: the box's own charger is assumed, and said so
    if bat and bat.get("included") and veh.get("charger_included") is None:
        N["price_gaps"].append("whether a charger is in the box (assumed yes)")

    mass_kg = ((veh.get("mass_g") or 0) + ((bat or {}).get("mass_g") or 0) +
               sum(p["mass_g"] * p["qty"] for p in parts.values()) + 4.0) / 1000
    N["mass_known"] = bool(veh.get("mass_g")) and bat is not None and bat.get("mass_g") is not None
    N["mass_kg"] = round(mass_kg, 3)

    # ---- speed
    sp = veh["speed_kmh"]
    tyre = veh.get("tyre_mm")
    L, W, H = veh["size_mm"]
    cda = (A["cd"], W / 1000 * H / 1000)
    v_pav = None
    if sp.get("measured") and sp.get("measured_cells", veh["cells"]) == veh["cells"]:
        v_pav, basis = sp["measured"], f"{sp['measured']:g} km/h measured on {veh['cells']}S ({sp['source']})"
    elif sp.get("claim"):
        v_pav = round(sp["claim"] * A["claim_derate"], 1)
        basis = (f"the maker's {sp['claim']:g} km/h claim on {sp.get('claim_cells', veh['cells'])}S times "
                 f"{A['claim_derate']} ({sp['source']})")
    N["speed_basis"] = basis if v_pav else "no speed published"
    want = spec.min_speed_kmh
    if v_pav and N["mass_known"]:
        wheels = 4 if veh["drive"] == "4WD" else 2
        v = v_pav / 3.6
        # wheel power doesn't depend on the wheel's size (only its torque and rpm do), so an unpublished tyre size
        # takes 100 mm here and changes nothing in the speed
        tm = (tyre or 100) / 1000
        if not tyre:
            N["tyre_for_power"] = "tyre size not published; 100 mm used, which doesn't change the power or speed"
        p_av, p_roll, p_drag = wheel_power(ledger, mass_kg, tm, wheels, v, A["crr_pavement"], cda,
                                           A["air_density"])
        vg = solve_speed(mass_kg, tm, wheels, p_av, A["crr_grass"], cda, A["air_density"])
        pg, pg_roll, pg_drag = wheel_power(ledger, mass_kg, tm, wheels, vg, A["crr_grass"], cda,
                                           A["air_density"])
        # how much the grass speed leans on the drag estimate: the same chain with half the drag coefficient
        lo_cda = (cda[0] / 2, cda[1])
        p_lo = (A["crr_pavement"] * mass_kg * G + 0.5 * A["air_density"] * lo_cda[0] * lo_cda[1] * v ** 2) * v
        N["v_grass_half_drag_kmh"] = round(solve_speed(mass_kg, tm, wheels, p_lo, A["crr_grass"], lo_cda,
                                                       A["air_density"]) * 3.6, 1)
        N.update(v_pavement_kmh=round(v_pav, 1), wheel_power_w=round(p_av, 1), v_grass_kmh=round(vg * 3.6, 1),
                 grass_power_check_w=round(pg, 1), drag_share=round(p_drag / p_av, 2))
        # the transmitter's throttle limits, for play near dogs: a limit scales the motor's top speed, and the car
        # runs near that speed at the top end, so the limited top speed is taken as the limit times the full one
        lim = veh.get("throttle_limit") or []
        N["limited"] = {f"{int(f_ * 100)}%": round(f_ * vg * 3.6, 1) for f_ in lim}
        v_field = N["v_grass_kmh"] if spec.terrain != "pavement" else N["v_pavement_kmh"]
        N["v_field_kmh"] = v_field
        if want:
            req("REQ-SPEED", "Top speed on " + ("grass" if spec.terrain != "pavement" else "pavement"), want,
                v_field, "km/h", v_field >= want,
                f"{v_field:g} km/h against {want:g} km/h; from {basis}")
    elif want and v_pav and v_pav < want:
        N["v_pavement_kmh"] = v_pav
        req("REQ-SPEED", "Top speed on grass", want, v_pav, "km/h", False,
            f"{v_pav:g} km/h even on pavement, against {want:g} km/h; from {basis}. Grass is slower still")
    elif want:
        miss = [x for x, y in (("a published speed", v_pav),
                               ("the running weight (" + ("no battery that fits is in the catalog" if bat is None
                                                          else "a weight is missing") + ")", N["mass_known"]))
                if not y]
        req("REQ-SPEED", "Top speed on grass", want, None, "km/h", False,
            "not shown: no page read gave " + ", ".join(miss))

    # ---- field: clearance and tyre size against grass height
    if spec.terrain != "pavement":
        gc, gmm = veh.get("ground_clearance_mm"), spec.grass_mm
        tyre_need, gc_need = 2 * gmm, 0.8 * gmm
        ok_t = tyre is not None and tyre >= tyre_need
        ok_c = gc is not None and gc >= gc_need
        txt = (f"tyres {f'{tyre:g} mm' if tyre is not None else 'not published'} (need {tyre_need:g} mm), "
               f"clearance {f'{gc:g} mm' if gc is not None else 'not published'} (need {gc_need:g} mm) for "
               f"{gmm:g} mm grass")
        req("REQ-FIELD", "Rides over field grass", gc_need, gc, "mm", ok_t and ok_c, txt)
        N["field"] = {"tyre_mm": tyre, "tyre_need_mm": tyre_need, "clearance_mm": gc, "clearance_need_mm": gc_need}

    # ---- remote control and a way to stop it
    req("REQ-CONTROL", "Remote controlled", "radio", veh.get("radio"), "", bool(veh.get("radio")),
        veh.get("radio") or "no radio listed")
    d.check("FAILSAFE", True, ("receiver failsafe stated: " + veh["failsafe"]) if veh.get("failsafe") else
            "failsafe not stated by the pages read: the build book has you test it (transmitter off, wheels must "
            "stop) before any run near a dog", "safety", severity="warn")
    if not veh.get("failsafe"):
        d.checks[-1].ok = False
        d.checks[-1].severity = "warn"

    # ---- off-road durability
    rough = veh["drive"] == "4WD" and bool(veh.get("waterproof")) and "metal" in (veh.get("gears") or "").lower()
    d.check("DURABLE", rough, f"{veh['drive']}, gears: {veh.get('gears') or 'not stated'}, waterproofing: "
            f"{veh.get('waterproof') or 'not stated'}", "durability", severity="warn")

    # ---- launch and turns
    if N.get("v_field_kmh") and want:
        f_drive = 1.0 if veh["drive"] == "4WD" else 0.55
        a = A["mu_grass"] * G * f_drive
        r = _q(ledger, "dynamics_vibration.linear_motion_constant_acceleration",
               {"v0": "0 m/s", "v": f"{want / 3.6:.4f} m/s", "a": f"{a:.4f} m/s^2"})
        N.update(launch_s=round(r["t"], 2), launch_m=round(r["s"], 1), launch_grip_frac=f_drive)
        d.check("LAUNCH", True, f"0 to {want:g} km/h in {r['t']:.1f} s over {r['s']:.0f} m at grass grip "
                f"({'all four wheels' if f_drive == 1 else 'rear wheels, about 55 % of the weight'})", "dynamics",
                severity="info")
    tip = _q(ledger, "dynamics_vibration.tip_over_stability",
             {"cg_height": f"{H * A['cg_height_frac'] / 1000:.4f} m",
              "edge_distance": f"{(veh.get('track_mm') or W) / 2000:.4f} m", "mu_s": A["mu_grass"]})
    N["tip_g"] = round(tip["tip_lateral_acceleration_g"], 2)
    d.check("TURN-SLIDES-FIRST", tip["tip_lateral_acceleration_g"] > A["mu_grass"],
            f"tips at {tip['tip_lateral_acceleration_g']:.2f} g, grass grip {A['mu_grass']} g: "
            + ("slides before it rolls" if tip["tip_lateral_acceleration_g"] > A["mu_grass"] else "can roll in a "
               "hard turn"), "dynamics", severity="warn")

    # ---- dog safety
    if spec.dog_safe and N.get("v_field_kmh"):
        v = N["v_field_kmh"] / 3.6
        imp = _q(ledger, "dynamics_vibration.impact_stopping_force",
                 {"mass": f"{mass_kg:.4f} kg", "speed": f"{v:.4f} m/s",
                  "stopping_distance": f"{A['bumper_crush_mm'] / 1000:.4f} m"})
        N["impact"] = {"speed_kmh": N["v_field_kmh"], "energy_j": round(imp["kinetic_energy"], 1),
                       "force_n": round(imp["average_force"], 0)}
        lim = N.get("limited") or {}
        if lim:
            lo = min(lim, key=lambda k: lim[k])
            vl = lim[lo] / 3.6
            e2 = _q(ledger, "dynamics_vibration.kinetic_energy", {"mass": f"{mass_kg:.4f} kg", "speed": f"{vl:.4f} m/s"})
            N["impact"]["limited"] = {"limit": lo, "speed_kmh": lim[lo], "energy_j": round(e2["energy"], 1)}
        d.check("DOG-IMPACT", False, f"{N['impact']['energy_j']:.0f} J at {N['v_field_kmh']:g} km/h, about "
                f"{N['impact']['force_n'] / 1000:.1f} kN through the {A['bumper_crush_mm']:g} mm bumper: enough "
                "to hurt a dog, so it is driven away from dogs, never at them"
                + (f"; {lim[lo]:g} km/h at the {lo} throttle limit for close play" if lim else ""), "dog",
                severity="warn")
        hc = (bat or {}).get("hardcase")
        d.check("DOG-BATTERY", bool(hc), "hard-case LiPo under the body: " + ("yes" if hc else
                "not shown (the pack's case is not stated)") + "; a chewed lithium cell can burn (a dog chewing a "
                "lithium-ion battery started a house fire in Chapel Hill, NC, on 14 Oct 2025, ctif.org)", "dog")
        d.check("DOG-PINS", "pin_tether" in parts, "body pins tethered to the body posts with printed TPU straps, so "
                "none falls in the grass to be swallowed", "dog")
        d.check("DOG-BUMPER", "bumper_cover" in parts, "TPU bumper cover over the front bumper, edges rounded "
                f"to {parts.get('bumper_cover', {}).get('edge_r_mm', 0):g} mm", "dog")
        d.check("DOG-SLOW-MODE", bool(veh.get("throttle_limit")),
                ("transmitter throttle limits " + ", ".join(f"{int(x * 100)}%" for x in veh["throttle_limit"]))
                if veh.get("throttle_limit") else "no throttle limit stated for the transmitter", "dog",
                severity="warn")

    # ---- battery current and run time
    if bat and N.get("wheel_power_w"):
        v_nom = 3.7 * bat["cells"]
        i_full = N["wheel_power_w"] / A["drive_efficiency"] / v_nom
        wh = bat["mah"] / 1000 * v_nom * 0.8
        N["battery"] = {"amps_full": round(i_full, 1), "wh_usable": round(wh, 1),
                        "minutes_full": round(wh / (N["wheel_power_w"] / A["drive_efficiency"]) * 60, 1)}
        if bat.get("c"):
            lim_a = bat["c"] * bat["mah"] / 1000 * 0.8
            d.check("BAT-CRATE", i_full <= lim_a, f"{i_full:.0f} A at full speed on grass, pack limit {lim_a:.0f} A "
                    f"(80 % of {bat['c']}C)", "battery", value=round(i_full, 1), limit=round(lim_a, 1))
        else:
            d.check("BAT-CRATE", False, f"{i_full:.0f} A at full speed; the pack's C rating is not stated", "battery",
                    severity="warn")

    # ---- budget and the price
    if spec.budget_usd:
        req("REQ-BUDGET", "Total cost", spec.budget_usd, d.cost(), "USD", priced and d.cost() <= spec.budget_usd,
            f"${d.cost():.2f}")
    d.check("PRICED", priced, ("whole bill priced in USD" if priced else "not fully priced, missing "
                               + ", ".join(N["price_gaps"])), "cost")
    N["requirements"] = reqs
    d.scores = {"cost_usd": d.cost(), "errors": len(d.failed), "unmet": [r["id"] for r in reqs if not r["ok"]]}
    return d
