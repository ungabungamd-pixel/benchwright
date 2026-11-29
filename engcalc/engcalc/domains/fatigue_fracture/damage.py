"""Variable-amplitude fatigue: Palmgren-Miner damage, S-N spectrum damage, ASTM E1049 rainflow counting,
rainflow + S-N damage of a stress history, and EN 1993-1-9 fatigue resistance of structural/welded details.
"""
from __future__ import annotations

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator

from ._refs import ASTM_E1049, EN1993_1_9, MINER1945, NUSSBAUMER2006, URL_NUSSBAUMER, cite, shig6
from .endurance import sn_life, sn_line
from .mean_stress import equivalent_reversed

MINER_CITE = shig6("Sec. 6-15, Eqs. (6-57) and (6-58), pp. 314-317")


def _damage_limit_input():
    return Input("damage_limit", "1", "Miner sum at failure c", default=1.0, gt=0, max=5, soft_min=0.7, soft_max=2.2,
                 soft_note="experiments give 0.7 < c < 2.2 (Shigley 8e Eq. 6-57)",
                 default_note="c = 1, the average experimental value (Shigley 8e Sec. 6-15)")


# --------------------------------------------------------------------------------------------------------
# 1) plain Miner
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="miner_rule",
    title="Palmgren-Miner cumulative fatigue damage D = sum n_i/N_i",
    description="Linear cumulative damage from the applied cycles n_i at each stress level and the cycles to "
                "failure N_i at that level; remaining life fraction and number of repetitions of the block to "
                "failure.",
    inputs=[
        Input("applied_cycles", "1", "applied cycles n_i at each stress level (one block)", many=True, min=0),
        Input("cycles_to_failure", "1", "cycles to failure N_i at each stress level", many=True, gt=0),
        _damage_limit_input(),
    ],
    outputs=[Output("damage", "1", "damage per block D = sum n_i/N_i", sig=6),
             Output("damage_fractions", "1", "n_i/N_i per level", many=True),
             Output("remaining_fraction", "1", "remaining life fraction 1 - D/c (negative = failed)", sig=6),
             Output("blocks_to_failure", "1", "repetitions of the block until D = c")],
    formula=["D = sum(n_i / N_i)   (Eq. 6-58)", "failure when D = c (Eq. 6-57)", "blocks to failure = c / D"],
    assumptions=["linear damage, independent of load sequence (Miner's known weaknesses: Shigley Sec. 6-15)",
                 "N_i from the material's S-N curve at each level"],
    constraints=[Constraint("applied_cycles and cycles_to_failure have the same length",
                            lambda v: len(v["applied_cycles"]) == len(v["cycles_to_failure"]),
                            fix="give one N_i for every n_i")],
    citations=[MINER_CITE, cite(MINER1945, "linear damage rule")],
    confidence="high",
    tags=["fatigue", "miner", "palmgren miner", "cumulative damage", "damage sum", "block loading",
          "variable amplitude", "remaining life"],
    golden=[
        Golden({"applied_cycles": [3000], "cycles_to_failure": [8520]},
               {"damage": 0.352113, "remaining_fraction": 0.648}, tol={"remaining_fraction": 1e-3}, rel_tol=1e-5,
               source="Shigley 8e Sec. 6-15: n1 = 3000 at N1 = 8520; n2 = (1 - 3000/8520)(1e6) = 0.648(10^6) cycles "
                      "at the endurance level", kind="published"),
        Golden({"applied_cycles": [1e4, 5e4], "cycles_to_failure": [1e5, 1e6]},
               {"damage": 0.15, "blocks_to_failure": 6.666667, "damage_fractions": [0.1, 0.05]}, rel_tol=1e-6,
               source="hand: D = 1e4/1e5 + 5e4/1e6 = 0.1 + 0.05 = 0.15; blocks = 1/0.15 = 6.666667", kind="hand"),
        Golden({"applied_cycles": [1, 2], "cycles_to_failure": [10]}, raises="InputError",
               source="list lengths differ", kind="hand"),
        Golden({"applied_cycles": [0], "cycles_to_failure": [10]}, raises="RangeError",
               source="zero applied cycles: no damage, blocks undefined", kind="hand"),
    ],
)
def miner_rule(applied_cycles, cycles_to_failure, damage_limit):
    fr = [n / big_n for n, big_n in zip(applied_cycles, cycles_to_failure)]
    d = sum(fr)
    if d <= 0:
        raise RangeError("total damage is zero (no applied cycles)", fix="give the applied cycles n_i > 0")
    w = []
    if d >= damage_limit:
        w.append(f"D = {d:.4g} >= c = {damage_limit:g}: failure predicted within one block")
    return {"damage": d, "damage_fractions": fr, "remaining_fraction": 1.0 - d / damage_limit,
            "blocks_to_failure": damage_limit / d, "_warnings": w}


# --------------------------------------------------------------------------------------------------------
# 2) S-N spectrum damage
# --------------------------------------------------------------------------------------------------------
def _cycle_damage(sa, sm, count, sut, se, a, b, f, criterion):
    sar, w = equivalent_reversed(criterion, sa, sm, sut, None, None)
    if sar <= se:
        return 0.0, None, sar, w
    life, _, _ = sn_life(sar, sut, se, a, b, f)
    return count / life, life, sar, w


@calculator(
    id="miner_sn_spectrum",
    title="Fatigue damage of a stress spectrum (amplitude, mean, counts): S-N line + Miner rule",
    description="Block of constant-amplitude stress levels (amplitude, mean, number of cycles) on a steel part: "
                "each level is converted to an equivalent reversed stress (Gerber or Goodman), its life read from "
                "Shigley's S-N line, and the damage summed with the Palmgren-Miner rule.",
    inputs=[
        Input("sigma_a", "MPa", "stress amplitude of each level", many=True, min=0),
        Input("sigma_m", "MPa", "midrange stress of each level (omit for zero mean)", many=True, optional=True),
        Input("counts", "1", "cycles of each level in one block", many=True, gt=0),
        Input("sut", "MPa", "ultimate tensile strength", gt=0),
        Input("s_e", "MPa", "fully corrected endurance limit", gt=0),
        Input("f", "1", "fatigue strength fraction (omit: from Sut)", optional=True, gt=0.5, max=1.0),
        Input("criterion", description="mean-stress correction", choices={"gerber": "Gerber parabola",
                                                                          "goodman": "modified Goodman line"},
              default="gerber", default_note="Shigley 8e Example 6-15 uses Gerber"),
        _damage_limit_input(),
    ],
    outputs=[Output("damage_per_block", "1", "Miner damage of one block", sig=6),
             Output("blocks_to_failure", "1", "repetitions of the block until D = c (0 if infinite_life)"),
             Output("infinite_life", "bool", "true if no level exceeds the endurance limit"),
             Output("damage_per_level", "1", "damage n_i/N_i of each level", many=True),
             Output("sigma_ar_per_level", "MPa", "equivalent reversed stress of each level", many=True)],
    formula=["Gerber: S_f = sigma_a / (1 - (sigma_m/Sut)^2); Goodman: S_f = sigma_a / (1 - sigma_m/Sut); "
             "sigma_m <= 0: S_f = sigma_a",
             "N_i = (S_f/a)^(1/b) if S_f > S_e, else infinite (no damage)", "D = sum n_i/N_i;  blocks = c/D"],
    assumptions=["Shigley S-N line (1e3, f Sut) to (1e6, S_e); levels below S_e do no damage (endurance limit "
                 "not degraded - Miner rule as used in Shigley Ex. 6-15)", "linear damage, no sequence effects"],
    constraints=[Constraint("sigma_a, counts (and sigma_m) have the same length",
                            lambda v: len(v["sigma_a"]) == len(v["counts"]) and
                            (v["sigma_m"] is None or len(v["sigma_m"]) == len(v["sigma_a"])),
                            fix="give one count (and one mean) per amplitude")],
    citations=[MINER_CITE, shig6("Example 6-15, pp. 315-316")],
    confidence="high",
    accuracy="order-of-magnitude life estimate",
    tags=["fatigue", "miner", "spectrum", "block loading", "variable amplitude", "damage", "gerber", "goodman",
          "duty cycle"],
    golden=[
        Golden({"sigma_a": ["70 ksi", "10 ksi", "10 ksi"], "sigma_m": ["10 ksi", "50 ksi", "-30 ksi"],
                "counts": [1, 1, 1], "sut": "151 ksi", "s_e": "67.5 ksi", "f": 0.795},
               {"blocks_to_failure": 619e3, "infinite_life": False}, rel_tol=1.5e-2,
               source="Shigley 8e Example 6-15: only cycle 1 (70/10 kpsi, S_f = 70.3 kpsi) damages; N = 619(10^3) "
                      "repetitions (book rounds b to -0.0833)", kind="published"),
        Golden({"sigma_a": ["200 MPa", "150 MPa"], "counts": [1000, 5000], "sut": "600 MPa", "s_e": "150 MPa",
                "f": 0.9}, {"damage_per_block": 0.00471806, "infinite_life": False}, rel_tol=1e-4,
               source="hand: a = 540^2/150 = 1944 MPa, b = -log10(3.6)/3 = -0.1854342; N(200) = (200/1944)^(1/b) "
                      "= 211952; 150 MPa = S_e does no damage; D = 1000/211952 = 0.00471806", kind="hand"),
        Golden({"sigma_a": ["100 MPa"], "counts": [1e6], "sut": "600 MPa", "s_e": "150 MPa"},
               {"infinite_life": True, "damage_per_block": 0.0}, abs_tol=1e-15,
               source="hand: 100 MPa < S_e = 150 MPa -> no damage", kind="hand"),
    ],
)
def miner_sn_spectrum(sigma_a, sigma_m, counts, sut, s_e, f, criterion, damage_limit):
    a, b, f_used, warn = sn_line(sut, s_e, f)
    means = sigma_m if sigma_m is not None else [0.0] * len(sigma_a)
    dmg, sars = [], []
    for sa, sm, n in zip(sigma_a, means, counts):
        d, _, sar, w = _cycle_damage(sa, sm, n, sut, s_e, a, b, f_used, criterion)
        dmg.append(d)
        sars.append(sar)
        warn += w
    total = sum(dmg)
    inf = total == 0.0
    if inf:
        warn.append("no level exceeds S_e: infinite life predicted (blocks_to_failure reported as 0 = not applicable)")
    return {"damage_per_block": total, "blocks_to_failure": 0.0 if inf else damage_limit / total,
            "infinite_life": inf, "damage_per_level": dmg, "sigma_ar_per_level": sars,
            "_warnings": list(dict.fromkeys(warn))}


# --------------------------------------------------------------------------------------------------------
# 3) rainflow counting (ASTM E1049)
# --------------------------------------------------------------------------------------------------------
def reversal_points(seq: list[float]) -> list[float]:
    """Peaks and valleys of a load history (repeated values and intermediate points removed)."""
    pts: list[float] = []
    for x in seq:
        if pts and x == pts[-1]:
            continue
        if len(pts) >= 2 and (pts[-1] - pts[-2]) * (x - pts[-1]) > 0:
            pts[-1] = x
        else:
            pts.append(x)
    return pts


def rainflow_cycles(seq: list[float], repeating: bool) -> tuple[list[tuple[float, float, float]], int]:
    """ASTM E1049 Sec. 5.4.4 rainflow counting (repeating=False), or the simplified method for a repeating
    history, Sec. 5.4.5 (history rearranged to start and end at the largest absolute peak/valley).
    Returns ([(range, mean, count)], number of reversals)."""
    if repeating:
        i = max(range(len(seq)), key=lambda k: abs(seq[k]))
        seq = list(seq[i:]) + list(seq[:i]) + [seq[i]]
    revs = reversal_points(list(seq))
    out: list[tuple[float, float, float]] = []
    stack: list[float] = []
    for p in revs:
        stack.append(p)
        while len(stack) >= 3:
            x = abs(stack[-1] - stack[-2])
            y = abs(stack[-2] - stack[-3])
            if x < y:
                break
            lo, hi = stack[-3], stack[-2]
            if len(stack) == 3 and not repeating:
                out.append((y, (lo + hi) / 2.0, 0.5))          # range Y contains the starting point
                stack.pop(0)
            else:
                out.append((y, (lo + hi) / 2.0, 1.0))
                del stack[-3:-1]
    for j in range(len(stack) - 1):                              # residue: half cycles
        out.append((abs(stack[j + 1] - stack[j]), (stack[j + 1] + stack[j]) / 2.0, 0.5))
    return out, len(revs)


def _tally(cycles):
    agg: dict[float, float] = {}
    for r, _, c in cycles:
        k = float(f"{r:.12g}")
        agg[k] = agg.get(k, 0.0) + c
    keys = sorted(agg, reverse=True)
    return keys, [agg[k] for k in keys]


E1049_CITE = cite(ASTM_E1049, "Sec. 5.4.4 (rainflow counting) with its worked example; Sec. 5.4.5 (simplified "
                              "rainflow counting for repeating histories)")


@calculator(
    id="rainflow_count",
    title="Rainflow cycle counting of a load or stress history (ASTM E1049)",
    description="Counts the cycles (range, mean, 0.5 or 1 count) in a sequence of load, stress or strain values "
                "by the ASTM E1049 rainflow method, with an optional repeating-block mode, and tallies the counts "
                "per range. Values are unit-free: the ranges come back in the same unit as the input.",
    inputs=[Input("history", "1", "sequence of load/stress/strain values (any consistent unit, given as numbers)",
                  many=True, min_items=2, max_items=200000),
            Input("repeating", "bool", "true if the history is one block of a repeating sequence", default=False,
                  default_note="single (non-repeating) history, ASTM E1049 Sec. 5.4.4")],
    outputs=[Output("cycle_ranges", "1", "range of each extracted cycle, in extraction order", many=True),
             Output("cycle_means", "1", "mean of each extracted cycle", many=True),
             Output("cycle_counts", "1", "count of each extracted cycle (0.5 = half cycle)", many=True),
             Output("unique_ranges", "1", "distinct ranges, largest first", many=True),
             Output("unique_counts", "1", "total count per distinct range", many=True),
             Output("total_cycles", "1", "total number of cycles (sum of counts)"),
             Output("reversals", "1", "number of peaks and valleys used", integer=True)],
    formula=["reduce the history to peaks and valleys",
             "X = most recent range, Y = previous range; if X >= Y: count Y (half cycle if Y contains the "
             "starting point, else one cycle) and discard its points; leftover ranges count as half cycles",
             "repeating history: start and end at the largest absolute value; every extracted range is a full "
             "cycle"],
    assumptions=["rate- and frequency-independent damage; only the sequence of peaks and valleys matters"],
    citations=[E1049_CITE, shig6("Sec. 6-15 (hidden-cycle example of Fig. 6-33), pp. 313-314")],
    confidence="high",
    tags=["rainflow", "cycle counting", "astm e1049", "load history", "variable amplitude", "fatigue",
          "spectrum", "time series"],
    golden=[
        Golden({"history": [-2, 1, -3, 5, -1, 3, -4, 4, -2]},
               {"unique_ranges": [9, 8, 6, 4, 3], "unique_counts": [0.5, 1.0, 0.5, 1.5, 0.5],
                "cycle_ranges": [3, 4, 4, 8, 9, 8, 6], "cycle_counts": [0.5, 0.5, 1.0, 0.5, 0.5, 0.5, 0.5],
                "total_cycles": 4.0}, rel_tol=1e-12,
               source="ASTM E1049-85 rainflow example (history -2, 1, -3, 5, -1, 3, -4, 4, -2): range 9 -> 0.5, "
                      "8 -> 1.0, 6 -> 0.5, 4 -> 1.5, 3 -> 0.5 counts; total = 0.5+1+0.5+1.5+0.5 = 4", kind="standard"),
        Golden({"history": [60, 80, 40, 60, -40, -60, -20, -40], "repeating": True},
               {"cycle_ranges": [20, 20, 140], "cycle_means": [50, -30, 10], "cycle_counts": [1, 1, 1]},
               rel_tol=1e-12,
               source="Shigley 8e Sec. 6-15 (Fig. 6-33): cycles 80/-60 (sigma_a 70, sigma_m 10), 60/40 (10, 50) and "
                      "-20/-40 (10, -30)", kind="published"),
        Golden({"history": [5, 5]}, {"total_cycles": 0.0, "reversals": 1}, abs_tol=1e-12,
               source="hand: a constant history has one point and no cycles = 0", kind="hand"),
    ],
)
def rainflow_count(history, repeating):
    cyc, nrev = rainflow_cycles(history, repeating)
    ur, uc = _tally(cyc)
    return {"cycle_ranges": [c[0] for c in cyc], "cycle_means": [c[1] for c in cyc],
            "cycle_counts": [c[2] for c in cyc], "unique_ranges": ur, "unique_counts": uc,
            "total_cycles": sum(c[2] for c in cyc), "reversals": nrev}


# --------------------------------------------------------------------------------------------------------
# 4) rainflow + S-N + Miner
# --------------------------------------------------------------------------------------------------------
@calculator(
    id="rainflow_fatigue_damage",
    title="Fatigue damage and life of a stress history: rainflow + mean-stress + S-N + Miner",
    description="Rainflow-counts a stress history (ASTM E1049), converts each cycle to an equivalent reversed "
                "stress (Gerber or Goodman), reads its life from Shigley's steel S-N line and sums the damage "
                "(Palmgren-Miner). Returns damage per pass of the history and passes to failure.",
    inputs=[
        Input("stress_history", "MPa", "sequence of stress values at the critical location (Kf applied)",
              many=True, min_items=2, max_items=200000),
        Input("repeating", "bool", "true if the history repeats as a block", default=True,
              default_note="duty cycles usually repeat; closes the largest cycle (ASTM E1049 Sec. 5.4.5)"),
        Input("sut", "MPa", "ultimate tensile strength", gt=0),
        Input("s_e", "MPa", "fully corrected endurance limit", gt=0),
        Input("f", "1", "fatigue strength fraction (omit: from Sut)", optional=True, gt=0.5, max=1.0),
        Input("criterion", description="mean-stress correction", choices={"gerber": "Gerber parabola",
                                                                          "goodman": "modified Goodman line"},
              default="gerber", default_note="Shigley 8e Example 6-15 uses Gerber"),
        _damage_limit_input(),
    ],
    outputs=[Output("damage_per_pass", "1", "Miner damage of one pass of the history", sig=6),
             Output("passes_to_failure", "1", "repetitions of the history until D = c (0 if infinite_life)"),
             Output("infinite_life", "bool", "true if no cycle exceeds the endurance limit"),
             Output("cycles_counted", "1", "total rainflow cycles per pass"),
             Output("damaging_cycles", "1", "cycles whose equivalent reversed stress exceeds S_e"),
             Output("max_sigma_ar", "MPa", "largest equivalent reversed stress")],
    formula=["rainflow cycles (range, mean) per ASTM E1049", "sigma_a = range/2; sigma_m = mean",
             "S_f = sigma_a/(1 - (sigma_m/Sut)^2) (Gerber) or sigma_a/(1 - sigma_m/Sut) (Goodman); sigma_m <= 0: "
             "S_f = sigma_a", "N = (S_f/a)^(1/b) if S_f > S_e; D = sum count/N; passes = c/D"],
    assumptions=["steel S-N line of Shigley Sec. 6-8; cycles below S_e do no damage",
                 "linear damage; no sequence or overload effects"],
    citations=[E1049_CITE, MINER_CITE, shig6("Example 6-15, pp. 315-316")],
    confidence="high",
    accuracy="order-of-magnitude life estimate",
    tags=["fatigue", "rainflow", "damage", "miner", "stress history", "duty cycle", "variable amplitude",
          "fatigue life", "time series"],
    golden=[
        Golden({"stress_history": ["60 ksi", "80 ksi", "40 ksi", "60 ksi", "-40 ksi", "-60 ksi", "-20 ksi",
                                   "-40 ksi"], "sut": "151 ksi", "s_e": "67.5 ksi", "f": 0.795},
               {"passes_to_failure": 619e3, "cycles_counted": 3.0, "damaging_cycles": 1.0}, rel_tol=1.5e-2,
               source="Shigley 8e Example 6-15 (history of Fig. 6-33): 619(10^3) repetitions; one damaging cycle "
                      "(80/-60 kpsi)", kind="published"),
        Golden({"stress_history": ["-200 MPa", "200 MPa"], "sut": "600 MPa", "s_e": "150 MPa", "f": 0.9},
               {"passes_to_failure": 211952, "max_sigma_ar": 200.0}, rel_tol=1e-4,
               source="hand: one reversed cycle of 200 MPa; a = 1944 MPa, b = -0.1854342; "
                      "N = (200/1944)^(1/b) = 211952 passes", kind="hand"),
    ],
)
def rainflow_fatigue_damage(stress_history, repeating, sut, s_e, f, criterion, damage_limit):
    a, b, f_used, warn = sn_line(sut, s_e, f)
    cyc, _ = rainflow_cycles(stress_history, repeating)
    if not cyc:
        raise RangeError("the history has no cycles (constant value)", fix="give a varying stress history")
    total, n_dmg, max_sar = 0.0, 0.0, 0.0
    for rng, mean, cnt in cyc:
        d, _, sar, w = _cycle_damage(rng / 2.0, mean, cnt, sut, s_e, a, b, f_used, criterion)
        total += d
        max_sar = max(max_sar, sar)
        if d > 0:
            n_dmg += cnt
        warn += w
    inf = total == 0.0
    if inf:
        warn.append("no cycle exceeds S_e: infinite life predicted (passes_to_failure reported as 0 = not applicable)")
    return {"damage_per_pass": total, "passes_to_failure": 0.0 if inf else damage_limit / total,
            "infinite_life": inf, "cycles_counted": sum(c[2] for c in cyc), "damaging_cycles": n_dmg,
            "max_sigma_ar": max_sar, "_warnings": list(dict.fromkeys(warn))}


# --------------------------------------------------------------------------------------------------------
# 5) EN 1993-1-9 fatigue resistance
# --------------------------------------------------------------------------------------------------------
NORMAL_CATS = ["160", "140", "125", "112", "100", "90", "80", "71", "63", "56", "50", "45", "40", "36"]
SHEAR_CATS = ["100", "80"]


@calculator(
    id="eurocode3_fatigue_resistance",
    title="Eurocode 3 (EN 1993-1-9) fatigue life of a steel/welded detail category (FAT class)",
    description="Cycles to failure of a structural steel or welded detail of a given detail category "
                "(fatigue strength at 2 million cycles, e.g. 71 MPa) under a stress range, with the partial "
                "factors gamma_Ff and gamma_Mf: slope m = 3 to 5e6 cycles, m = 5 to the 1e8 cut-off for direct "
                "stress; m = 5 to 1e8 for shear.",
    inputs=[
        Input("detail_category", description="detail category = fatigue strength at 2e6 cycles in MPa (from the "
              "EN 1993-1-9 detail tables)", choices=sorted(set(NORMAL_CATS + SHEAR_CATS), key=lambda s: -int(s))),
        Input("stress_type", description="direct (normal) stress range or shear stress range",
              choices={"normal": "direct stress range, curves m = 3 / 5", "shear": "shear stress range, m = 5"},
              default="normal", default_note="most welded details are checked for direct stress range"),
        Input("stress_range", "MPa", "nominal stress range (max - min) at the detail", gt=0),
        Input("gamma_mf", "1", "partial factor for fatigue strength (EN 1993-1-9 Table 3.1: damage tolerant "
              "1.00 / 1.15, safe life 1.15 / 1.35 for low / high consequence; see table "
              "fatigue_fracture.eurocode3_gamma_mf)", min=1.0, max=2.0),
        Input("gamma_ff", "1", "partial factor on fatigue loads", default=1.0, min=1.0, max=2.0,
              default_note="recommended value 1.00 (EN 1993-1-9 via Nussbaumer 2006)"),
        Input("constant_amplitude", "bool", "true for constant-amplitude loading (fatigue limit at 5e6 cycles "
              "applies); false for one range of a variable-amplitude spectrum", default=True,
              default_note="single constant-amplitude stress range"),
    ],
    outputs=[
        Output("cycles_to_failure", "1", "cycles N_R (when infinite_life: the knee 5e6 or cut-off 1e8)"),
        Output("infinite_life", "bool", "true below the constant-amplitude fatigue limit (or the cut-off)"),
        Output("delta_c_design", "MPa", "design reference strength Delta_C / gamma_Mf"),
        Output("delta_d_design", "MPa", "design constant-amplitude fatigue limit Delta_D / gamma_Mf "
               "(0 for shear)"),
        Output("delta_l_design", "MPa", "design cut-off limit Delta_L / gamma_Mf"),
        Output("damage_per_cycle", "1", "Miner damage 1/N_R of one cycle (0 if infinite_life)", sig=6),
    ],
    formula=["S = gamma_Ff * stress_range; resistance values divided by gamma_Mf",
             "normal: N = 2e6 (Delta_C/S)^3 for N <= 5e6; Delta_D = (2/5)^(1/3) Delta_C = 0.737 Delta_C",
             "normal, variable amplitude: N = 5e6 (Delta_D/S)^5 for 5e6 < N <= 1e8; "
             "Delta_L = (5/100)^(1/5) Delta_D = 0.549 Delta_D (cut-off)",
             "shear: N = 2e6 (Delta_C/S)^5 for N <= 1e8; Delta_L = (2/100)^(1/5) Delta_C = 0.457 Delta_C"],
    assumptions=["nominal stress method with the detail category of the EN 1993-1-9 tables",
                 "ranges below the constant-amplitude fatigue limit do no damage under constant amplitude; "
                 "below the cut-off they do no damage in a spectrum",
                 "thickness (size) reduction factors and mean-stress (stress-relieved detail) bonuses are not "
                 "applied"],
    citations=[cite(EN1993_1_9, "Sec. 7.1 and Figs. 7.1-7.2 (fatigue strength curves); Table 3.1 (gamma_Mf)"),
               cite(NUSSBAUMER2006, "Sec. 2 (S-N curves: detail category at 2e6 cycles, slope change m = 3 to "
                                    "m = 5 at 5e6, cut-off at 1e8; partial factors, Table 3)", url=URL_NUSSBAUMER)],
    confidence="medium",
    accuracy="design curve (mean minus two standard deviations of test data), not a mean life",
    tags=["fatigue", "eurocode 3", "en 1993-1-9", "weld", "welded detail", "detail category", "fat class",
          "steel structure", "s-n curve", "stress range"],
    notes=["Curve shape (2e6 / 5e6 / 1e8 cycles, m = 3 and 5) confirmed in Nussbaumer (2006); the 0.737, 0.549 "
           "and 0.457 factors follow from continuity of those curves. The shear-curve slope and cut-off are from "
           "the standard as recalled, hence 'medium'."],
    golden=[
        Golden({"detail_category": "71", "stress_range": "100 MPa", "gamma_mf": 1.0},
               {"cycles_to_failure": 715822, "infinite_life": False}, rel_tol=1e-6,
               source="hand: N = 2e6*(71/100)^3 = 2e6*0.357911 = 715822", kind="hand"),
        Golden({"detail_category": "71", "stress_range": "71 MPa", "gamma_mf": 1.0},
               {"cycles_to_failure": 2e6, "delta_d_design": 52.3132}, rel_tol=1e-5,
               source="standard: by definition the detail category is the strength at 2e6 cycles (EN 1993-1-9 "
                      "Sec. 7.1); Delta_D = 0.7368*71 = 52.3 MPa (printed as 52 in Fig. 7.1)", kind="standard"),
        Golden({"detail_category": "90", "stress_range": "40 MPa", "gamma_mf": 1.35, "constant_amplitude": False},
               {"cycles_to_failure": 13963054, "delta_c_design": 66.66667}, rel_tol=1e-5,
               source="hand: Delta_C' = 90/1.35 = 66.66667; Delta_D' = 0.7368063*66.66667 = 49.12042; "
                      "N = 5e6*(49.12042/40)^5 = 5e6*2.792611 = 13963054", kind="hand"),
        Golden({"detail_category": "90", "stress_range": "40 MPa", "gamma_mf": 1.35},
               {"infinite_life": True, "damage_per_cycle": 0.0}, abs_tol=1e-15,
               source="hand: 40 < Delta_D' = 49.12 MPa under constant amplitude -> no damage", kind="hand"),
        Golden({"detail_category": "80", "stress_type": "shear", "stress_range": "60 MPa", "gamma_mf": 1.0},
               {"cycles_to_failure": 8427984}, rel_tol=1e-6,
               source="hand: N = 2e6*(80/60)^5 = 2e6*4.213992 = 8427984", kind="hand"),
        Golden({"detail_category": "36", "stress_type": "shear", "stress_range": "60 MPa", "gamma_mf": 1.0},
               raises="InputError", source="shear categories are 100 and 80 only", kind="hand"),
    ],
)
def eurocode3_fatigue_resistance(detail_category, stress_type, stress_range, gamma_mf, gamma_ff,
                                 constant_amplitude):
    cats = SHEAR_CATS if stress_type == "shear" else NORMAL_CATS
    if detail_category not in cats:
        raise InputError(f"detail category {detail_category} is not a {stress_type}-stress category",
                         field="detail_category", fix="allowed: " + ", ".join(cats))
    s = gamma_ff * stress_range
    dc = float(detail_category) / gamma_mf
    warn = []
    if stress_type == "shear":
        dl = (2.0 / 100.0) ** 0.2 * dc
        dd = 0.0
        if s < dl:
            n, inf = 1.0e8, True
        else:
            n, inf = 2.0e6 * (dc / s) ** 5, False
    else:
        dd = (2.0 / 5.0) ** (1.0 / 3.0) * dc
        dl = (5.0 / 100.0) ** 0.2 * dd
        if s >= dd:
            n, inf = 2.0e6 * (dc / s) ** 3, False
        elif constant_amplitude:
            n, inf = 5.0e6, True
        elif s >= dl:
            n, inf = 5.0e6 * (dd / s) ** 5, False
        else:
            n, inf = 1.0e8, True
    if inf:
        warn.append("stress range below the fatigue limit/cut-off: unlimited life; cycles_to_failure is the "
                    "curve knee, not a failure life")
    if not inf and n < 1.0e4:
        warn.append("N < 1e4: low-cycle regime, outside the intended range of the fatigue curves")
    return {"cycles_to_failure": n, "infinite_life": inf, "delta_c_design": dc, "delta_d_design": dd,
            "delta_l_design": dl, "damage_per_cycle": 0.0 if inf else 1.0 / n, "_warnings": warn}
