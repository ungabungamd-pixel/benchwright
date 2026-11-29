"""Power over Ethernet (IEEE 802.3 Clause 33 / 145): class power budget and DC cable loss."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, TableError, calculator, get_table

from ._refs import IEEE8023, NR_OHM, NR_THEVENIN, TI_POE_LIMITS


@calculator(
    id="poe_class_power",
    title="PoE class power budget: PSE output and PD input power (IEEE 802.3 class 0-8)",
    description="Minimum power sourcing equipment (PSE) output power and maximum powered device (PD) input "
                "power for an IEEE 802.3 PoE class (table power_motors.poe_classes), and the cable loss allowed "
                "between them.",
    inputs=[Input("poe_class", description="PoE class 0-8 (row of power_motors.poe_classes)",
                  table="power_motors.poe_classes")],
    outputs=[Output("pse_power", "W", "minimum PSE output power"),
             Output("pd_power", "W", "maximum average power available at the PD input"),
             Output("cable_loss_budget", "W", "worst-case channel loss PSE - PD"),
             Output("poe_type", "text", "PoE types supporting this class")],
    formula=["P_PSE, P_PD = table(power_motors.poe_classes, class)", "P_loss = P_PSE - P_PD"],
    assumptions=["worst-case 100 m channel as defined by IEEE 802.3"],
    citations=[IEEE8023],
    confidence="medium",
    tags=["poe", "power over ethernet", "802.3af", "802.3at", "802.3bt", "class", "pd power", "pse"],
    golden=[
        Golden({"poe_class": 4}, {"pse_power": 30.0, "pd_power": 25.5, "cable_loss_budget": 4.5},
               source="hand: table class 4 (IEEE 802.3 Type 2): PSE 30 W, PD 25.5 W; loss = 30 - 25.5 = 4.5 W",
               kind="hand"),
        Golden({"poe_class": "0"}, {"pse_power": 15.4, "pd_power": 12.95, "cable_loss_budget": 2.45},
               source="hand: table class 0 (Type 1): PSE 15.4 W, PD 12.95 W; loss = 2.45 W", kind="hand"),
        Golden({"poe_class": 9}, raises="InputError", source="there is no class 9", kind="hand"),
    ],
)
def poe_class_power(poe_class):
    row = get_table("power_motors.poe_classes").row({"poe_class": int(poe_class)})
    return {"pse_power": row["pse_power"], "pd_power": row["pd_power"],
            "cable_loss_budget": row["pse_power"] - row["pd_power"], "poe_type": row["poe_type"]}


# PD power at or below which the lower static PD input voltage applies (column split of TI SLVSER7 Table 8-3).
_POE_LOW_POWER_W = 13.0
_REL_EPS = 1e-9
# The tabulated PoE limits are rounded to 3 significant figures (e.g. Type 4 PD 71.3 W for 90 W - 1.731^2 x 6.25
# ohm = 71.28 W), so a design exactly at a limit is compared with this relative tolerance.
_LIMIT_TOL = 1e-3


@calculator(
    id="poe_cable_loss",
    title="PoE (or any DC feed) cable current, loss and device voltage for a load power",
    description="Line current, cable I^2R loss, required source power and voltage at the device when a "
                "constant-power device draws pd_power through a cable of given DC loop resistance from a source "
                "of voltage v_pse. Works for any DC feed; give poe_type to check the result against the IEEE 802.3 "
                "limits of that PoE type (PD input voltage, source voltage, loop resistance, power, current).",
    inputs=[
        Input("pd_power", "W", "power drawn by the powered device", gt=0),
        Input("v_pse", "V", "source (PSE) output voltage", gt=0, max=1000),
        Input("loop_resistance", "ohm", "DC loop resistance of the cable (out and back over the powered pairs; "
                                        "for 4-pair PoE the two pairsets in parallel)", gt=0),
        Input("poe_type", description="optional PoE type to check against (row of power_motors.poe_types): type1 "
                                      "(802.3af), type2 (802.3at, also Type 3 on 2 pairs), type3 or type4 (802.3bt "
                                      "4-pair)", table="power_motors.poe_types", optional=True),
    ],
    outputs=[Output("line_current", "A", "cable current"), Output("cable_loss", "W", "power lost in the cable"),
             Output("pse_power", "W", "power the source must supply"),
             Output("v_pd", "V", "voltage at the powered device"),
             Output("max_deliverable_power", "W", "most power this source and cable can deliver, V^2 / (4 R)")],
    formula=["P_PD = (V_PSE - I R) I  =>  I = (V_PSE - sqrt(V_PSE^2 - 4 R P_PD)) / (2 R)", "P_loss = I^2 R",
             "P_PSE = V_PSE I", "V_PD = V_PSE - I R",
             ("P_max = V_PSE^2 / (4 R) (maximum power transfer; refused above it, warning above 75 % of it)",
              NR_THEVENIN),
             ("with poe_type: warn if V_PD < V_PD,min (37 V up to 13 W; 42.5 V Type 2/3, 41.2 V Type 4 above 13 W) "
              "or > 57 V, V_PSE < V_PSE,min, R > R_loop,max, P_PD > P_PD,max or I > P_PSE,min / V_PSE,min (0.1 % "
              "tolerance: the limits are rounded to 3 digits)",
              TI_POE_LIMITS)],
    assumptions=["constant-power load", "DC resistance only (pair imbalance and connector resistance included in "
                 "loop_resistance if known)", "the lower-current root (normal operating point) is taken",
                 "without poe_type no PoE limits are applied (generic DC feed), except a hint when the device "
                 "voltage falls below 37 V, the lowest PD input voltage of any PoE type",
                 "the 75 % of V^2/(4R) warning level is an engcalc convention (device voltage below 3/4 of the "
                 "source voltage), not a standard value"],
    citations=[NR_OHM, NR_THEVENIN, IEEE8023, TI_POE_LIMITS],
    confidence="high",
    tags=["poe", "cable loss", "voltage drop", "power over ethernet", "dc feed", "loop resistance", "802.3af",
          "802.3at", "802.3bt", "pd voltage"],
    golden=[
        Golden({"pd_power": "12.95 W", "v_pse": "44 V", "loop_resistance": "20 ohm"},
               {"line_current": 0.35, "cable_loss": 2.45, "pse_power": 15.4, "v_pd": 37.0,
                "max_deliverable_power": 24.2},
               source="hand (IEEE 802.3 Type 1 parameter set 44 V, 20 ohm): I = (44 - sqrt(1936 - 1036))/40 = "
                      "(44 - 30)/40 = 0.35 A; loss = 0.35^2*20 = 2.45 W; Ppse = 44*0.35 = 15.4 W; Vpd = 37 V; "
                      "Pmax = 44^2/80 = 24.2 W", kind="hand"),
        Golden({"pd_power": "25.5 W", "v_pse": "50 V", "loop_resistance": "12.5 ohm"},
               {"line_current": 0.6, "cable_loss": 4.5, "pse_power": 30.0, "v_pd": 42.5},
               source="hand (IEEE 802.3 Type 2 parameter set 50 V, 12.5 ohm): I = (50 - sqrt(2500 - 1275))/25 = "
                      "(50 - 35)/25 = 0.6 A; loss = 0.36*12.5 = 4.5 W; Ppse = 30 W; Vpd = 42.5 V", kind="hand"),
        Golden({"pd_power": "25.5 W", "v_pse": "50 V", "loop_resistance": "12.5 ohm", "poe_type": "type2"},
               {"line_current": 0.6, "cable_loss": 4.5, "pse_power": 30.0, "v_pd": 42.5},
               source="TI SLVSER7 Table 8-3 Type 2 limits (12.5 ohm, PSE 30 W at 50 V, PD 25.5 W, PD >= 42.5 V): "
                      "the worst-case channel lands exactly on the PD minimum, 50 - 0.6*12.5 = 42.5 V, and "
                      "30 - 25.5 = 4.5 W = 0.6^2*12.5", kind="standard"),
        Golden({"pd_power": "71.3 W", "v_pse": "52 V", "loop_resistance": "6.25 ohm", "poe_type": "type4"},
               {"line_current": 1.731502, "v_pd": 41.17811, "pse_power": 90.03811},
               rel_tol=1e-5,
               source="hand from the TI SLVSER7 Table 8-3 Type 4 limits (52 V, 6.25 ohm, PD 71.3 W): I = (52 - "
                      "sqrt(2704 - 1782.5))/12.5 = (52 - 30.35622)/12.5 = 1.731502 A; Vpd = 52 - 10.82189 = "
                      "41.17811 V; Ppse = 90.0381 W", kind="hand"),
        Golden({"pd_power": "100 W", "v_pse": "44 V", "loop_resistance": "20 ohm"}, raises="RangeError",
               source="V^2 < 4 R P (1936 < 8000): the power cannot be delivered", kind="hand"),
    ],
)
def poe_cable_loss(pd_power, v_pse, loop_resistance, poe_type):
    p_max = v_pse ** 2 / (4.0 * loop_resistance)
    disc = v_pse ** 2 - 4.0 * loop_resistance * pd_power
    if disc < 0:
        if disc < -_REL_EPS * v_pse ** 2:
            raise RangeError(f"{pd_power:g} W cannot be delivered through {loop_resistance:g} ohm from {v_pse:g} V "
                             f"(the maximum is V^2/(4R) = {p_max:.4g} W)",
                             fix="raise the source voltage, lower the loop resistance (shorter/thicker cable, "
                                 "4-pair powering) or reduce the load")
        disc = 0.0  # exactly at the maximum-power point (float round-off)
    i = (v_pse - math.sqrt(disc)) / (2.0 * loop_resistance)
    loss = i * i * loop_resistance
    v_pd = v_pse - i * loop_resistance
    w = []
    if pd_power > 0.75 * p_max:
        w.append(f"the load is {100 * pd_power / p_max:.3g} % of the most this cable can deliver from {v_pse:g} V "
                 f"(V^2/(4R) = {p_max:.4g} W): {100 * loss / (v_pse * i):.3g} % of the source power is lost in the "
                 "cable and the device voltage collapses if the load rises further")
    tbl = get_table("power_motors.poe_types")
    if poe_type is None:
        low = [r for r in tbl.rows if r["pd_voltage_min_low_power"] is not None]
        key = min(low, key=lambda r: r["pd_voltage_min_low_power"])["poe_type"]
        lowest = tbl.value("pd_voltage_min_low_power", {"poe_type": key})
        if v_pse >= lowest and v_pd < lowest:
            w.append(f"if this is a PoE link: the device voltage {v_pd:.4g} V is below {lowest:g} V, the lowest "
                     "static PD input voltage of any IEEE 802.3 PoE type, so a PoE device will not run; give "
                     "poe_type for the full check")
    else:
        where = {"poe_type": poe_type}
        cols = ["pairs", "loop_resistance_max", "pse_power_min", "pse_voltage_min", "pd_power_max", "pd_voltage_max"]
        row = {k: v["value"] for k, v in tbl.lookup(where, columns=cols)["values"].items()}
        name = "PoE " + str(poe_type).replace("type", "Type ")
        if pd_power > row["pd_power_max"] * (1 + _LIMIT_TOL):
            w.append(f"{name}: device power {pd_power:.4g} W exceeds the maximum PD input power "
                     f"{row['pd_power_max']:g} W")
        if v_pse < row["pse_voltage_min"] * (1 - _LIMIT_TOL):
            w.append(f"{name}: source voltage {v_pse:.4g} V is below the minimum PSE static output voltage "
                     f"{row['pse_voltage_min']:g} V")
        if loop_resistance > row["loop_resistance_max"] * (1 + _LIMIT_TOL):
            w.append(f"{name}: loop resistance {loop_resistance:.4g} ohm exceeds the {row['loop_resistance_max']:g} "
                     f"ohm worst-case channel ({row['pairs']}-pair)")
        # PD minimum voltage for this power; a type without a value for this power band (null) uses the other band
        order = ["pd_voltage_min_low_power", "pd_voltage_min_high_power"]
        if pd_power > _POE_LOW_POWER_W:
            order.reverse()
        v_min = None
        for col in order:
            try:
                v_min = tbl.value(col, where)
                break
            except TableError:
                continue
        if v_pd < v_min * (1 - _LIMIT_TOL):
            w.append(f"{name}: device voltage {v_pd:.4g} V is below the minimum static PD input voltage {v_min:g} V "
                     f"(at {pd_power:.4g} W): the PD may not start or may drop out")
        if v_pd > row["pd_voltage_max"] * (1 + _LIMIT_TOL):
            w.append(f"{name}: device voltage {v_pd:.4g} V is above the maximum PD input voltage "
                     f"{row['pd_voltage_max']:g} V")
        i_class = row["pse_power_min"] / row["pse_voltage_min"]
        if i > i_class * (1 + _LIMIT_TOL):
            w.append(f"{name}: line current {i:.4g} A exceeds {i_class:.4g} A, the current at the type's minimum PSE "
                     f"power and voltage ({row['pse_power_min']:g} W / {row['pse_voltage_min']:g} V)")
    return {"line_current": i, "cable_loss": loss, "pse_power": v_pse * i, "v_pd": v_pd,
            "max_deliverable_power": p_max, "_warnings": w}
