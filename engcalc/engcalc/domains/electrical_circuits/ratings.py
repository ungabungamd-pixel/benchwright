"""Voltage ratings for the parts on a battery bus: TVS diode, bulk and decoupling capacitors, MOSFETs."""
from __future__ import annotations

from engcalc.core import Golden, Input, Output, RangeError, calculator, get_table

from . import _refs as R


def _tvs_for(v_min_standoff: float):
    tbl = get_table("electrical_circuits.tvs_smbj")
    rows = sorted(tbl.rows, key=lambda r: float(r["v_r"]))
    for r in rows:
        if float(r["v_r"]) >= v_min_standoff - 1e-9:
            tbl.lookup({"part": r["part"]})
            return r
    raise RangeError(f"no SMBJ part has a stand-off of {v_min_standoff:.1f} V or more (largest is "
                     f"{rows[-1]['v_r']} V)", fix="use a higher-voltage TVS family or stack two diodes")


def _rated_step(v_min: float, family: str) -> float:
    tbl = get_table("electrical_circuits.capacitor_rated_voltages")
    rows = sorted((r for r in tbl.rows if r[family]), key=lambda r: float(r["v_rated"]))
    for r in rows:
        if float(r["v_rated"]) >= v_min - 1e-9:
            tbl.lookup({"step": r["step"]})
            return float(r["v_rated"])
    raise RangeError(f"no {family} rated voltage reaches {v_min:.1f} V", fix="split the capacitor into a series "
                     "stack or use a film capacitor")


@calculator(
    id="dc_bus_voltage_ratings",
    title="Voltage ratings for a battery bus: TVS diode, electrolytic and ceramic capacitors, MOSFETs",
    description="From the pack's full-charge voltage: picks the smallest SMBJ TVS diode whose stand-off clears the "
                "pack (with a margin), then the rated voltage every other part on the bus needs. Each part must "
                "meet two things: its derating rule at the working voltage, and the TVS clamping voltage, because "
                "the TVS lets that much through in a surge. Ratings round up to the next commonly offered step.",
    inputs=[Input("v_full", "V", "pack voltage at full charge (cells x 4.2 V for Li-ion/LiPo)", gt=0, max=600),
            Input("v_spike", "V", "extra voltage the bus sees in normal running (motor braking, regen, wiring "
                                  "spikes) on top of the full-charge voltage", default="0 V", min=0,
                  default_note="no allowance: the TVS clamp already sets the worst case for the ratings"),
            Input("standoff_margin", "%", "how far the TVS stand-off must sit above the full-charge voltage",
                  default="5 %", min=0, max=50,
                  default_note="Benchwright assumption: covers charger tolerance and a warm pack"),
            Input("electrolytic_derating", "%", "highest working voltage as a percentage of an aluminium "
                                                "electrolytic's rating", default="70 %", gt=0, max=100,
                  default_note="NSWC Crane SD-18 Capacitors Derating Rev. B, aluminium electrolytic 70 %"),
            Input("ceramic_derating", "%", "highest working voltage as a percentage of a ceramic capacitor's "
                                           "rating", default="60 %", gt=0, max=100,
                  default_note="NSWC Crane SD-18 Capacitors Derating Rev. B, ceramic chip 60 %"),
            Input("semiconductor_derating", "%", "highest working voltage as a percentage of a MOSFET's V_DS "
                                                 "rating", default="75 %", gt=0, max=100,
                  default_note="NASA PD-ED-1201 Table 1, semiconductor devices 75 %")],
    outputs=[Output("v_working", "V", "highest voltage in normal running: v_full + v_spike"),
             Output("tvs_part", "text", "smallest SMBJ part whose stand-off clears the pack"),
             Output("tvs_v_r", "V", "its stand-off voltage"),
             Output("tvs_v_c", "V", "its maximum clamping voltage (what the bus can reach in a surge)"),
             Output("electrolytic_min", "V", "lowest acceptable electrolytic rating"),
             Output("electrolytic_rated", "V", "next commonly offered electrolytic rating"),
             Output("ceramic_min", "V", "lowest acceptable ceramic rating"),
             Output("ceramic_rated", "V", "next commonly offered ceramic rating"),
             Output("mosfet_vds_min", "V", "lowest acceptable MOSFET V_DS rating")],
    formula=["V_work = V_full + V_spike",
             "TVS: smallest SMBJ with V_R >= V_full (1 + margin); its V_C is the surge ceiling of the bus",
             "electrolytic: V_rated >= max(V_work / derating_e, V_C), rounded up to an offered step",
             "ceramic: V_rated >= max(V_work / derating_c, V_C), rounded up to an offered step",
             "MOSFET: V_DS >= max(V_work / derating_s, V_C)"],
    assumptions=["the TVS sits across the same bus as the parts it protects, with short leads",
                 "derating percentages apply below the parts' derating start temperature (T_S); hotter parts need more",
                 "ceramic derating also keeps DC-bias capacitance loss down; the remaining capacitance is not "
                 "computed here, check the maker's DC-bias curve",
                 "MOSFET switching spikes are checked separately against the device rating"],
    citations=[R.CAP_DERATING, R.SEMI_DERATING],
    confidence="medium",
    tags=["voltage derating", "capacitor voltage rating", "tvs selection", "tvs diode", "smbj", "battery bus",
          "bulk capacitor", "esc capacitor", "mosfet voltage rating", "6s", "4s", "lipo"],
    golden=[
        Golden({"v_full": "25.2 V"},
               {"v_working": 25.2, "tvs_part": "SMBJ28A", "tvs_v_r": 28.0, "tvs_v_c": 45.4,
                "electrolytic_min": 45.4, "electrolytic_rated": 50.0, "ceramic_min": 45.4, "ceramic_rated": 50.0,
                "mosfet_vds_min": 45.4}, rel_tol=1e-9,
               source="hand: 6S 25.2 V x 1.05 = 26.46 V -> SMBJ28A (V_R 28, V_C 45.4); 25.2/0.7 = 36.0 and "
                      "25.2/0.6 = 42.0 both below V_C 45.4 -> 45.4 V -> 50 V step; 25.2/0.75 = 33.6 < 45.4",
               kind="hand"),
        Golden({"v_full": "16.8 V"},
               {"tvs_part": "SMBJ18A", "tvs_v_c": 29.2, "electrolytic_min": 29.2, "electrolytic_rated": 35.0,
                "ceramic_min": 29.2, "ceramic_rated": 35.0}, rel_tol=1e-9,
               source="hand: 4S 16.8 x 1.05 = 17.64 V -> SMBJ18A (V_C 29.2); 16.8/0.7 = 24.0, 16.8/0.6 = 28.0, "
                      "both under 29.2 -> 35 V step", kind="hand"),
        Golden({"v_full": "33.6 V", "v_spike": "5 V"},
               {"v_working": 38.6, "tvs_part": "SMBJ36A", "tvs_v_c": 58.1, "electrolytic_min": 58.1,
                "electrolytic_rated": 63.0, "ceramic_min": 64.33333333333333, "ceramic_rated": 100.0},
               rel_tol=1e-9,
               source="hand: 8S 33.6 x 1.05 = 35.28 -> SMBJ36A (V_C 58.1); 38.6/0.7 = 55.1 < 58.1 -> 63 V; "
                      "38.6/0.6 = 64.33 > 58.1 -> next ceramic step 100 V", kind="hand"),
    ],
)
def dc_bus_voltage_ratings(v_full, v_spike, standoff_margin, electrolytic_derating, ceramic_derating,
                           semiconductor_derating):
    v_work = v_full + v_spike
    tvs = _tvs_for(v_full * (1 + standoff_margin / 100.0))
    vc = float(tvs["v_c_max"])
    e_min = max(v_work / (electrolytic_derating / 100.0), vc)
    c_min = max(v_work / (ceramic_derating / 100.0), vc)
    return {"v_working": v_work, "tvs_part": tvs["part"], "tvs_v_r": float(tvs["v_r"]), "tvs_v_c": vc,
            "electrolytic_min": e_min, "electrolytic_rated": _rated_step(e_min, "electrolytic"),
            "ceramic_min": c_min, "ceramic_rated": _rated_step(c_min, "ceramic"),
            "mosfet_vds_min": max(v_work / (semiconductor_derating / 100.0), vc)}


@calculator(
    id="connector_current_rating",
    title="Connector current check against continuous and burst ratings, smallest that fits",
    description="Checks a hobby connector (XT30/XT60/XT90 for battery leads, JST SH/GH/PH/XH for signals and small "
                "loads) against the continuous and peak current it has to carry, and names the smallest connector "
                "of the same family that does. Continuous current is compared with the continuous rating times a "
                "derating factor, the peak with the burst rating.",
    inputs=[Input("connector", "text", "connector to check (XT30, XT60, XT90, JST-SH, JST-GH, JST-PH, JST-XH), or "
                                       "'auto' to pick the smallest that fits", default="auto",
                  default_note="pick the smallest connector of the family that fits"),
            Input("family", "text", "power (battery leads) or signal (wire-to-board); used with connector = auto",
                  default="power", choices=["power", "signal"], default_note="battery lead"),
            Input("i_continuous", "A", "current carried for minutes at a time (hover, cruise)", min=0, max=500),
            Input("i_peak", "A", "short-burst current (full throttle, stall)", min=0, max=1000),
            Input("derating", "%", "fraction of the continuous rating used in service", default="80 %", gt=0,
                  max=100, default_note="NASA PD-ED-1201 Table 1 caps connector current at 50-75 % for flight "
                                        "hardware; 80 % is the Benchwright hobby default, stated as an assumption")],
    outputs=[Output("connector", "text", "the connector checked or picked"),
             Output("rated_continuous", "A", "its continuous rating"),
             Output("rated_peak", "A", "its burst rating"),
             Output("continuous_use", "%", "i_continuous as a percentage of the derated continuous rating"),
             Output("peak_use", "%", "i_peak as a percentage of the burst rating"),
             Output("fits", "1", "1 when both uses are at or below 100 %, else 0"),
             Output("smallest_fit", "text", "smallest connector of the same family that fits ('none' if none)")],
    formula=["continuous_use = i_continuous / (derating x I_rated,cont)",
             "peak_use = i_peak / I_rated,peak",
             "fits when both <= 100 %"],
    assumptions=["the conductor gauge is the one the connector is made for, crimped or soldered properly",
                 "room temperature; a hot battery bay needs more margin"],
    citations=[R.CONNECTOR_RATINGS, R.SEMI_DERATING],
    confidence="low",
    tags=["connector current", "xt60 current", "xt30", "xt90", "jst current", "battery connector", "connector rating"],
    golden=[
        Golden({"connector": "XT60", "i_continuous": "9.1 A", "i_peak": "55 A"},
               {"connector": "XT60", "rated_continuous": 30.0, "rated_peak": 60.0, "continuous_use": 37.917,
                "peak_use": 91.667, "fits": 1.0, "smallest_fit": "XT60"}, rel_tol=1e-4,
               source="hand: 9.1 / (0.8 x 30) = 37.9 %; 55 / 60 = 91.7 %; XT30 burst 30 A < 55 A, so XT60 is the "
                      "smallest", kind="hand"),
        Golden({"family": "signal", "i_continuous": "0.5 A", "i_peak": "0.5 A"},
               {"connector": "JST-SH", "rated_continuous": 1.0, "fits": 1.0, "smallest_fit": "JST-SH"},
               rel_tol=1e-6, source="hand: 0.5 / 0.8 = 62.5 % of JST-SH", kind="hand"),
        Golden({"connector": "XT60", "i_continuous": "30 A", "i_peak": "128 A"},
               {"fits": 0.0, "smallest_fit": "none"}, rel_tol=1e-6,
               source="hand: peak_use = 128 / 90 = 142 % even for the XT90 (and 128 / 60 = 213 % for the XT60), so none fits", kind="hand"),
    ],
)
def connector_current_rating(connector, family, i_continuous, i_peak, derating):
    tbl = get_table("electrical_circuits.connector_current_ratings")
    rows = {r["part"].upper(): r for r in tbl.rows}

    def use(r):
        return (100.0 * i_continuous / (derating / 100.0 * float(r["i_continuous"])),
                100.0 * i_peak / float(r["i_peak"]))
    if connector.strip().lower() != "auto":
        key = connector.strip().upper()
        if key not in rows:
            raise RangeError(f"no rating for connector '{connector}'", fix="use one of " + ", ".join(sorted(rows)))
        row = rows[key]
        fam = row["family"]
    else:
        row, fam = None, family
    fit = None
    for r in sorted((r for r in tbl.rows if r["family"] == fam), key=lambda r: int(r["order"])):
        cu, pu = use(r)
        if cu <= 100 + 1e-9 and pu <= 100 + 1e-9:
            fit = r
            break
    if row is None:
        row = fit or max((r for r in tbl.rows if r["family"] == fam), key=lambda r: int(r["order"]))
    tbl.lookup({"part": row["part"]})
    cu, pu = use(row)
    return {"connector": row["part"], "rated_continuous": float(row["i_continuous"]),
            "rated_peak": float(row["i_peak"]), "continuous_use": cu, "peak_use": pu,
            "fits": 1.0 if (cu <= 100 + 1e-9 and pu <= 100 + 1e-9) else 0.0,
            "smallest_fit": fit["part"] if fit else "none"}
