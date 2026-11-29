"""Noise criteria and exposure: NC rating, NR rating, OSHA / NIOSH noise dose and TWA, permissible exposure
time, dose <-> TWA conversion, hearing-protector NRR."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from . import _refs as R

NC_BANDS = [63, 125, 250, 500, 1000, 2000, 4000, 8000]
CRITERIA = {"osha": "OSHA 29 CFR 1910.95: 90 dBA for 8 h, 5-dB exchange rate",
            "niosh": "NIOSH REL: 85 dBA for 8 h, 3-dB exchange rate"}
CRIT = {"osha": (90.0, 5.0), "niosh": (85.0, 3.0)}


def _ref_hours(level, criterion):
    lc, q = CRIT[criterion]
    return 8.0 / 2.0 ** ((level - lc) / q)


def _twa(dose_pct, criterion):
    if criterion == "osha":
        return 16.61 * math.log10(dose_pct / 100.0) + 90.0
    return 10.0 * math.log10(dose_pct / 100.0) + 85.0


def _dose_from_twa(twa, criterion):
    if criterion == "osha":
        return 100.0 * 10.0 ** ((twa - 90.0) / 16.61)
    return 100.0 * 10.0 ** ((twa - 85.0) / 10.0)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="nc_rating",
    title="Noise Criterion (NC) rating of an octave-band spectrum 63 Hz - 8 kHz (tangency method)",
    description="NC rating of background noise (HVAC, fans, equipment) from its eight octave-band levels 63 Hz - "
                "8 kHz: the lowest NC curve (interpolated to 1 dB between the tabulated 5-dB curves) that is not "
                "exceeded in any band. Reports the exact interpolated value and the limiting band. Typical targets: "
                "bedrooms NC-25 to 30, offices NC-35 to 40, workshops NC-45 to 55.",
    inputs=[Input("levels", "dB", "8 octave-band SPLs at 63, 125, 250, 500, 1000, 2000, 4000, 8000 Hz", many=True,
                  min_items=8, max_items=8, min=-20, max=140)],
    outputs=[Output("nc", "1", "NC rating (next whole number above the exact value)", integer=True),
             Output("nc_exact", "1", "interpolated NC value of the limiting band"),
             Output("limiting_band", "Hz", "octave band that sets the rating"),
             Output("band_nc", "1", "interpolated NC value of each band (15 = at or below NC-15)", many=True)],
    formula=["for each band: NC_i = NC_a + 5 (L_i - L_a) / (L_b - L_a) between curves a, b bracketing L_i",
             "NC = ceil(max_i NC_i)"],
    assumptions=["steady broadband noise, octave-band levels re 20 uPa", "levels below NC-15 are reported as 15",
                 "classic 1957 NC curves (not the 2008 revision)"],
    citations=[cite(R.BERANEK1957, "NC curves and tangency rating"),
               cite(R.BIES4, "Ch. 4 (criteria: noise criterion curves)")],
    confidence="medium",
    tags=["nc rating", "noise criterion", "nc curve", "hvac noise", "background noise rating", "room noise",
          "office noise criteria"],
    golden=[
        Golden({"levels": ["64 dB", "56 dB", "50 dB", "45 dB", "41 dB", "39 dB", "38 dB", "37 dB"]},
               {"nc": 40, "nc_exact": 40.0}, rel_tol=1e-9, kind="hand",
               source="hand: spectrum equal to the NC-40 curve (64/56/50/45/41/39/38/37 dB): every band NC_i = 40 -> NC-40"),
        Golden({"levels": ["60 dB", "55 dB", "50 dB", "46 dB", "40 dB", "35 dB", "30 dB", "25 dB"]},
               {"nc": 42, "nc_exact": 41.25, "limiting_band": 500.0,
                "band_nc": [35.0, 38.75, 40.0, 41.25, 39.0, 36.0, 32.0, 28.333333]}, rel_tol=1e-6, kind="hand",
               source="hand: 500 Hz: 46 dB between NC-40 (45) and NC-45 (49): 40 + 5*1/4 = 41.25 (largest); "
                      "125 Hz: 35 + 5*3/4 = 38.75; 1 kHz: 35 + 5*4/5 = 39 -> NC = ceil(41.25) = 42"),
        Golden({"levels": ["50 dB", "45 dB", "40 dB", "36 dB", "32 dB", "30 dB", "28 dB", "26 dB"]},
               {"nc": 31, "nc_exact": 31.0}, rel_tol=1e-9, kind="hand",
               source="hand: 500 Hz: 36 between NC-30 (35) and NC-35 (40): 30 + 5*1/5 = 31; 1 kHz: 32 between 31 "
                      "and 36: 31; 2 kHz: 30 between 29 and 34: 31 -> NC-31"),
        Golden({"levels": ["90 dB"] * 8}, raises="RangeError", kind="hand", source="above NC-70 -> refused"),
    ],
)
def nc_rating(levels):
    tbl = get_table("acoustics.nc_curves")
    rows = sorted(tbl.rows, key=lambda r: r["nc"])
    rows = [r for r in rows if r.get("confidence", tbl.confidence) != "unverified"]
    vals = []
    for i, (b, lv) in enumerate(zip(NC_BANDS, levels)):
        col = f"l{b}"
        if lv <= rows[0][col]:
            vals.append(15.0)
            continue
        if lv > rows[-1][col]:
            raise RangeError(f"the {b} Hz level {lv:g} dB is above the NC-{rows[-1]['nc']} curve "
                             f"({rows[-1][col]:g} dB)", fix="the NC method is not meant for such loud spectra; "
                                                            "use dBA or NR instead")
        for lo, hi in zip(rows, rows[1:]):
            if lo[col] <= lv <= hi[col]:
                vals.append(lo["nc"] + (hi["nc"] - lo["nc"]) * (lv - lo[col]) / (hi[col] - lo[col]))
                break
    j = max(range(8), key=lambda k: vals[k])
    tbl.lookup({}, max(15.0, min(70.0, vals[j])), [f"l{NC_BANDS[j]}"])
    w = []
    if vals[j] <= 15.0:
        w.append("all bands are at or below the NC-15 curve: the spectrum is quieter than NC-15")
    if vals[j] > 65.0:
        w.append("rating uses the NC-70 row, which is LOW confidence (secondary source)")
    return {"nc": int(math.ceil(vals[j] - 1e-9)), "nc_exact": vals[j], "limiting_band": float(NC_BANDS[j]),
            "band_nc": vals, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="nr_rating",
    title="Noise Rating (NR) of an octave-band spectrum (ISO R 1996 curves, L = A + B NR)",
    description="Noise Rating number of a spectrum from octave-band levels at any of 31.5, 63, 125, 250, 500, "
                "1000, 2000, 4000, 8000 Hz: for each band NR_i = (L_i - A) / B; the rating is the highest band "
                "value rounded up. Common European criterion for building services noise (e.g. NR 25-30 bedrooms, "
                "NR 35-40 offices).",
    inputs=[Input("frequencies", "Hz", "octave-band frequencies of the levels (subset of 31.5 Hz - 8 kHz)",
                  many=True, min_items=1, max_items=9, min=31.5, max=8000),
            Input("levels", "dB", "octave-band SPLs, one per frequency", many=True, min_items=1, max_items=9,
                  min=-20, max=140)],
    outputs=[Output("nr", "1", "NR rating (next whole number above the highest band value)", integer=True),
             Output("nr_exact", "1", "highest band NR value"),
             Output("limiting_band", "Hz", "band that sets the rating"),
             Output("band_nr", "1", "NR value of each band", many=True)],
    formula=["NR_i = (L_i - A_i) / B_i", "NR = ceil(max_i NR_i)"],
    assumptions=["steady noise; octave-band levels re 20 uPa", "nominal octave-band frequencies only"],
    citations=[cite("Arup, Strutt acoustics software help, NR Curve (coefficients from ISO R 1996:1971; accessed "
                    "2026-11-27)", "NR coefficient table", url="https://strutt.arup.com/help/Curves/NRCurve.htm")],
    confidence="medium",
    constraints=[Constraint("frequencies and levels have the same length",
                            lambda v: len(v["frequencies"]) == len(v["levels"]),
                            fix="give one level per band frequency")],
    tags=["nr rating", "noise rating", "nr curve", "building services noise", "hvac noise", "iso r 1996"],
    golden=[
        Golden({"frequencies": ["1 kHz"], "levels": ["50 dB"]}, {"nr": 50, "nr_exact": 50.0}, rel_tol=1e-9,
               kind="hand", source="hand: A = 0, B = 1 at 1 kHz -> NR = 50"),
        Golden({"frequencies": ["63 Hz", "125 Hz", "250 Hz", "500 Hz", "1000 Hz"],
                "levels": ["70 dB", "60 dB", "55 dB", "50 dB", "45 dB"]},
               {"nr": 47, "nr_exact": 46.406571, "limiting_band": 500.0,
                "band_nr": [43.797468, 43.678161, 46.236559, 46.406571, 45.0]}, rel_tol=1e-6, kind="hand",
               source="hand: (70-35.4)/0.79 = 43.797; (60-22)/0.87 = 43.678; (55-12)/0.93 = 46.237; "
                      "(50-4.8)/0.974 = 46.407; 45/1 = 45 -> NR = ceil(46.407) = 47"),
        Golden({"frequencies": ["100 Hz"], "levels": ["50 dB"]}, raises="TableError", kind="hand",
               source="100 Hz is not an octave band -> refused"),
    ],
)
def nr_rating(frequencies, levels):
    tbl = get_table("acoustics.nr_coefficients")
    vals = []
    for f, lv in zip(frequencies, levels):
        a = tbl.value("a", {}, f)
        b = tbl.value("b", {}, f)
        vals.append((lv - a) / b)
    j = max(range(len(vals)), key=lambda k: vals[k])
    return {"nr": int(math.ceil(vals[j] - 1e-9)), "nr_exact": vals[j], "limiting_band": float(frequencies[j]),
            "band_nr": vals}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="noise_exposure_dose",
    title="Occupational noise dose and 8-h TWA from levels and durations (OSHA 5-dB or NIOSH 3-dB)",
    description="Daily noise dose D = 100 sum(C_i / T_i) and the 8-hour time-weighted average for a list of "
                "A-weighted levels and exposure durations. OSHA 29 CFR 1910.95 (90 dBA criterion, 5-dB exchange) "
                "uses two dose thresholds and both are reported: the action-level / hearing-conservation dose "
                "counts levels from 80 dBA up (1910.95(d)(2)(i)), the PEL dose counts only levels from 90 dBA up "
                "(OSHA Technical Manual); each verdict uses its own dose. NIOSH REL (85 dBA, 3-dB exchange) "
                "counts all levels, or only those at or above an optional threshold.",
    inputs=[Input("levels", "dB", "list of A-weighted levels (slow), e.g. ['100 dB', '90 dB']", many=True,
                  min_items=1, max_items=500, min=0, max=140),
            Input("durations", "s", "list of exposure durations, one per level (e.g. '30 min')", many=True,
                  min_items=1, max_items=500, gt=0, max="24 h"),
            Input("criterion", description="exposure criterion", choices=CRITERIA),
            Input("threshold", "dB", "NIOSH only: levels below it are not counted (OSHA thresholds are fixed at "
                                     "80 dBA and 90 dBA; omit for OSHA)", optional=True, min=0, max=140)],
    outputs=[Output("dose", "%", "daily dose: OSHA action-level dose (levels >= 80 dBA); NIOSH REL dose"),
             Output("twa", "dB", "8-hour TWA (dBA) from 'dose' (OSHA: compare with the 85 dBA action level)"),
             Output("dose_pel", "%", "OSHA PEL dose (only levels >= 90 dBA; 100 % = PEL); NIOSH: equals dose"),
             Output("leq", "dB", "plain energy-average level over the listed durations (3-dB rule, all levels)"),
             Output("total_duration", "h", "total listed exposure time"),
             Output("exceeds_limit", "bool", "OSHA: PEL dose above 100 %; NIOSH: dose above 100 %"),
             Output("action_level_reached", "bool", "OSHA: TWA >= 85 dBA (dose >= 50 %), hearing conservation "
                                                    "program required; NIOSH: dose >= 100 % (REL reached)"),
             Output("status", "text", "plain-language result")],
    formula=["T_i = 8 h / 2^((L_i - L_c)/q)  (OSHA: L_c = 90, q = 5; NIOSH: L_c = 85, q = 3)",
             "D = 100 sum C_i / T_i over the counted levels",
             "OSHA action-level dose: levels >= 80 dBA; OSHA PEL dose: levels >= 90 dBA",
             "OSHA: TWA = 16.61 lg(D/100) + 90", "NIOSH: TWA = 10 lg(D/100) + 85"],
    assumptions=["levels are A-weighted, slow response", "time not listed is quiet (below every threshold)",
                 "each listed level is steady for its duration (ideal threshold activation)",
                 "impulse noise above 140 dB peak is a separate limit"],
    citations=[R.C_OSHA, R.C_OSHA_MONITOR, R.C_OSHA_OTM_THRESHOLD, R.C_NIOSH],
    confidence="high",
    constraints=[Constraint("levels and durations have the same length",
                            lambda v: len(v["levels"]) == len(v["durations"]),
                            fix="give one duration per level, in the same order"),
                 Constraint("threshold is for the NIOSH criterion only",
                            lambda v: v["criterion"] != "osha" or v["threshold"] is None,
                            fix="omit threshold for OSHA: both regulatory doses are reported (dose: levels >= 80 "
                                "dBA for the action level; dose_pel: levels >= 90 dBA for the PEL)")],
    tags=["noise dose", "twa", "osha noise", "niosh", "hearing protection", "noise exposure", "dosimeter",
          "workshop noise", "8 hour average", "hearing conservation", "action level", "pel"],
    golden=[
        Golden({"levels": ["110 dB", "100 dB", "90 dB"], "durations": ["15 min", "30 min", "90 min"],
                "criterion": "osha"}, {"dose": 93.75, "twa": 89.534443, "dose_pel": 93.75, "exceeds_limit": False,
                                       "action_level_reached": True}, rel_tol=1e-6, kind="hand",
               source="hand per OSHA App. A: T = 0.5, 2, 8 h; D = 100(0.25/0.5 + 0.5/2 + 1.5/8) = 93.75 % (all "
                      "levels >= 90 dBA, so dose = dose_pel); TWA = 16.61 lg 0.9375 + 90 = 89.534443 dB"),
        Golden({"levels": ["88 dB"], "durations": ["4 h"], "criterion": "niosh"},
               {"dose": 100.0, "twa": 85.0, "dose_pel": 100.0, "exceeds_limit": False}, rel_tol=1e-9,
               kind="published",
               source="NIOSH Science Bulletin 2016-02-08 (https://www.cdc.gov/niosh/bulletin/2016/noise.html): at "
                      "88 dBA the NIOSH REL allows 4 hours -> 100 % dose, TWA 85 dBA"),
        Golden({"levels": ["94 dB", "82 dB"], "durations": ["2 h", "6 h"], "criterion": "niosh"},
               {"dose": 237.5, "twa": 88.756636, "exceeds_limit": True}, rel_tol=1e-6, kind="hand",
               source="hand: T(94) = 8/2^3 = 1 h, T(82) = 8/2^-1 = 16 h; D = 100(2/1 + 6/16) = 237.5 %; TWA = "
                      "10 lg 2.375 + 85 = 88.756636 dB"),
        Golden({"levels": ["100 dB", "85 dB"], "durations": ["1 h", "7 h"], "criterion": "osha"},
               {"dose": 93.75, "twa": 89.534443, "dose_pel": 50.0, "exceeds_limit": False,
                "action_level_reached": True}, rel_tol=1e-6, kind="hand",
               source="hand: T(100) = 2 h, T(85) = 16 h; action-level dose = 100(1/2 + 7/16) = 93.75 %, TWA = "
                      "16.61 lg 0.9375 + 90 = 89.534443 dB >= 85; PEL dose: 85 dB < 90 dB not counted -> 100*1/2 = "
                      "50 % (within the PEL)"),
        Golden({"levels": ["90 dB", "80 dB"], "durations": ["4 h", "4 h"], "criterion": "osha"},
               {"dose": 62.5, "dose_pel": 50.0}, rel_tol=1e-9, kind="published",
               source="OSHA Technical Manual Sec. III Ch. 5, App. A Table A-2: 90 dBA 4 h + 80 dBA 4 h -> 62.5 % "
                      "(80-dBA threshold), 50.0 % (90-dBA threshold)"),
        Golden({"levels": ["100 dB", "89 dB"], "durations": ["2 h", "6 h"], "criterion": "osha"},
               {"dose": 165.3, "dose_pel": 100.0, "exceeds_limit": False, "action_level_reached": True},
               tol={"dose": 3e-4}, rel_tol=1e-9, kind="published",
               source="OSHA Technical Manual Sec. III Ch. 5, App. A Table A-2: 100 dBA 2 h + 89 dBA 6 h -> 165.3 % "
                      "(80-dBA threshold), 100.0 % (90-dBA threshold); formula 100(1 + 6/9.189587) = 165.291 %"),
        Golden({"levels": ["90 dB", "89 dB"], "durations": ["7 h", "1 h"], "criterion": "osha"},
               {"dose": 98.4, "dose_pel": 87.5}, tol={"dose": 6e-4}, rel_tol=1e-9, kind="published",
               source="OSHA Technical Manual Sec. III Ch. 5, App. A Table A-2: 90 dBA 7 h + 89 dBA 1 h -> 98.4 % "
                      "(80-dBA threshold), 87.5 % (90-dBA threshold); formula 100(7/8 + 1/9.189587) = 98.382 %"),
        Golden({"levels": ["89 dB"], "durations": ["8 h"], "criterion": "osha"},
               {"dose": 87.0, "dose_pel": 0.0, "exceeds_limit": False, "action_level_reached": True},
               tol={"dose": 1e-3}, abs_tol=1e-12, rel_tol=1e-9, kind="published",
               source="OSHA Technical Manual Sec. III Ch. 5, App. A Table A-2: 89 dBA for 8 h -> 87.0 % (80-dBA "
                      "threshold), 0.0 % (90-dBA threshold); formula 8/9.189587 = 87.055 % (the table's 87.0 matches "
                      "the rounded Table G-16a duration 9.2 h: 8/9.2 = 86.96 %)"),
        Golden({"levels": ["87 dB", "75 dB"], "durations": ["6 h", "2 h"], "criterion": "osha"},
               {"dose": 49.481547, "twa": 84.924703, "dose_pel": 0.0, "action_level_reached": False},
               abs_tol=1e-12, rel_tol=1e-6, kind="hand",
               source="hand: 75 dB < 80 dB is not counted (1910.95(d)(2)(i)); T(87) = 8/2^-0.6 = 12.125733 h; D = "
                      "100*6/12.125733 = 49.481547 %; TWA = 16.61 lg 0.49481547 + 90 = 84.924703 dB < 85"),
        Golden({"levels": ["100 dB"], "durations": ["1 h"], "criterion": "osha", "threshold": "90 dB"},
               raises="InputError", kind="hand", source="OSHA thresholds are fixed (80 / 90 dBA) -> refused"),
    ],
)
def noise_exposure_dose(levels, durations, criterion, threshold):
    def dose(thr):
        return 100.0 * sum((t / 3600.0) / _ref_hours(lv, criterion) for lv, t in zip(levels, durations)
                           if thr is None or lv >= thr)

    if criterion == "osha":
        d, d_pel = dose(80.0), dose(90.0)
    else:
        d = d_pel = dose(threshold)
    total = sum(durations)
    leq = 10.0 * math.log10(sum(t * 10.0 ** (lv / 10.0) for lv, t in zip(levels, durations)) / total)
    if d <= 0:
        thr = "80 dBA (the OSHA integration threshold)" if criterion == "osha" else "the threshold"
        raise RangeError(f"no level reaches {thr}, so the dose is zero and the TWA is undefined",
                         fix="this exposure counts as 0 % dose; for NIOSH lower or omit the threshold")
    twa = _twa(d, criterion)
    w = []
    if criterion == "osha" and max(levels) > 115:
        w.append("OSHA Table G-16: continuous exposure above 115 dBA is not permitted for any duration")
    if criterion == "osha" and max(levels) > 130:
        w.append("1910.95(d)(2)(i) integrates levels from 80 to 130 dB; levels above 130 dB are included here")
    if total > 8 * 3600 * 1.0001:
        w.append(f"listed durations total {total / 3600:.3g} h (more than 8 h)")
    if criterion == "osha":
        exceeds, action = d_pel > 100.0, twa >= 85.0
        pel = f"PEL dose {d_pel:.0f} % (levels >= 90 dBA)"
        al = f"TWA {twa:.1f} dBA, dose {d:.0f} % (levels >= 80 dBA)"
        if exceeds:
            status = f"OVER the OSHA PEL: {pel}; feasible engineering or administrative controls required; {al}"
        elif action:
            status = f"within the OSHA PEL ({pel}) but at or above the 85 dBA action level ({al}): hearing " \
                     "conservation program required"
        else:
            status = f"within the OSHA PEL ({pel}) and below the 85 dBA action level ({al})"
    else:
        exceeds, action = d > 100.0, d >= 100.0
        word = "OVER" if exceeds else "within"
        status = f"{word} the NIOSH REL: dose {d:.0f} %, TWA {twa:.1f} dBA"
    return {"dose": d, "twa": twa, "dose_pel": d_pel, "leq": leq, "total_duration": total / 3600.0,
            "exceeds_limit": exceeds, "action_level_reached": action, "status": status, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="permissible_exposure_time",
    title="Permissible daily exposure time at a noise level (OSHA 90/5 dB or NIOSH 85/3 dB)",
    description="Allowed exposure duration per day at a steady A-weighted level before reaching 100 % dose: OSHA "
                "T = 8 h / 2^((L - 90)/5) (95 dBA -> 4 h), NIOSH T = 8 h / 2^((L - 85)/3) (100 dBA -> 15 min).",
    inputs=[Input("level", "dB", "A-weighted sound level (slow), e.g. '95 dB' for 95 dBA", min=60, max=140),
            Input("criterion", description="exposure criterion", choices=CRITERIA)],
    outputs=[Output("allowed_time", "h", "permissible duration per day"),
             Output("allowed_minutes", "min", "permissible duration in minutes")],
    formula=["OSHA: T = 8 h / 2^((L - 90)/5)", "NIOSH: T = 8 h / 2^((L - 85)/3)"],
    assumptions=["steady level for the whole period; other exposures that day add to the dose"],
    citations=[R.C_OSHA, R.C_NIOSH],
    confidence="high",
    tags=["permissible exposure", "how long", "how long can I be exposed", "exposed", "exposure limit", "dba",
          "noise exposure time", "osha table g-16", "niosh rel", "hearing damage time", "safe exposure time"],
    golden=[
        Golden({"level": "95 dB", "criterion": "osha"}, {"allowed_time": 4.0}, rel_tol=1e-9, kind="standard",
               source="OSHA 29 CFR 1910.95 Table G-16: 95 dBA -> 4 hours"),
        Golden({"level": "80 dB", "criterion": "osha"}, {"allowed_time": 32.0}, rel_tol=1e-9, kind="standard",
               source="OSHA 29 CFR 1910.95 App. A Table G-16a: 80 dBA -> 32 hours"),
        Golden({"level": "92 dB", "criterion": "osha"}, {"allowed_time": 6.0}, rel_tol=1.1e-2, kind="standard",
               source="OSHA Table G-16: 92 dBA -> 6 h (formula 8/2^0.4 = 6.0629 h; the table rounds)"),
        Golden({"level": "100 dB", "criterion": "niosh"}, {"allowed_minutes": 15.0}, rel_tol=1e-9, kind="hand",
               source="hand: NIOSH T = 8/2^((100-85)/3) = 8/32 = 0.25 h = 15 min"),
        Golden({"level": "88 dB", "criterion": "niosh"}, {"allowed_time": 4.0}, rel_tol=1e-9, kind="published",
               source="NIOSH Science Bulletin 2016-02-08 (https://www.cdc.gov/niosh/bulletin/2016/noise.html): "
                      "88 dBA -> 4 hours"),
    ],
)
def permissible_exposure_time(level, criterion):
    t = _ref_hours(level, criterion)
    w = []
    if criterion == "osha" and level > 115:
        w.append("OSHA Table G-16 does not permit continuous exposure above 115 dBA")
    return {"allowed_time": t, "allowed_minutes": 60.0 * t, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="noise_dose_twa_conversion",
    title="Convert noise dose (%) <-> 8-hour TWA (dBA), OSHA or NIOSH",
    description="Converts a dosimeter dose to the equivalent 8-hour time-weighted average level or back: OSHA "
                "TWA = 16.61 lg(D/100) + 90 (Appendix A Table A-1), NIOSH TWA = 10 lg(D/100) + 85. Give exactly one "
                "of dose or twa.",
    inputs=[Input("criterion", description="exposure criterion", choices=CRITERIA),
            Input("dose", "%", "noise dose in percent", optional=True, gt=0, max=1e6),
            Input("twa", "dB", "8-hour TWA in dBA", optional=True, min=0, max=150)],
    outputs=[Output("dose", "%", "noise dose"), Output("twa", "dB", "8-hour TWA (dBA)")],
    formula=["OSHA: TWA = 16.61 lg(D/100) + 90", "NIOSH: TWA = 10 lg(D/100) + 85"],
    assumptions=["8-hour reference day"],
    citations=[R.C_OSHA, R.C_NIOSH],
    confidence="high",
    constraints=[Constraint.exactly(1, ["dose", "twa"])],
    tags=["dose to twa", "twa to dose", "dosimeter", "noise dose percent", "osha table a-1"],
    golden=[
        Golden({"criterion": "osha", "dose": "10 %"}, {"twa": 73.4}, abs_tol=0.05, rel_tol=0, kind="standard",
               source="OSHA 29 CFR 1910.95 App. A Table A-1: dose 10 % -> TWA 73.4 dB"),
        Golden({"criterion": "osha", "dose": "999 %"}, {"twa": 106.6}, abs_tol=0.05, rel_tol=0, kind="standard",
               source="OSHA App. A Table A-1: dose 999 % -> TWA 106.6 dB"),
        Golden({"criterion": "osha", "dose": "91 %"}, {"twa": 89.3}, abs_tol=0.05, rel_tol=0, kind="published",
               source="OSHA App. A worked conversion: a dose of 91 % over an 8-hour day gives TWA 89.3 dB"),
        Golden({"criterion": "niosh", "dose": "200 %"}, {"twa": 88.010300}, rel_tol=1e-6, kind="hand",
               source="hand: 10 lg 2 + 85 = 88.010300 dB"),
        Golden({"criterion": "osha", "twa": "95 dB"}, {"dose": 199.9970}, rel_tol=1e-5, kind="hand",
               source="hand: D = 100*10^(5/16.61) = 199.997 % (Table A-1 lists 95 dB at 200 %)"),
    ],
)
def noise_dose_twa_conversion(criterion, dose, twa):
    if dose is None:
        dose = _dose_from_twa(twa, criterion)
    return {"dose": dose, "twa": _twa(dose, criterion)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="hearing_protector_nrr",
    title="Protected exposure under earplugs / earmuffs from the NRR (OSHA Appendix B method)",
    description="Estimated A-weighted exposure under a hearing protector from its Noise Reduction Rating: with a "
                "C-weighted exposure, TWA_C - NRR; with an A-weighted exposure, TWA_A - (NRR - 7) (OSHA 1910.95 "
                "App. B). An optional derating percentage reduces the protection for real-world fit: OSHA applies "
                "a 50 % safety factor, TWA_A - (NRR - 7) x 50 %, when deciding on engineering controls (OSHA "
                "Technical Manual), but not when judging hearing-protector adequacy.",
    inputs=[Input("exposure", "dB", "unprotected exposure level (TWA or Leq) in dBA or dBC", min=40, max=150),
            Input("weighting", description="weighting of the exposure level",
                  choices={"A": "exposure measured in dBA (subtract NRR - 7)",
                           "C": "exposure measured in dBC (subtract NRR)"}),
            Input("nrr", "dB", "labeled Noise Reduction Rating of the protector", min=0, max=40),
            Input("derating", "%", "derating of the protection for real-world fit (OSHA engineering-control "
                                   "evaluations use 50 %)", default=0.0,
                  default_note="0 %: labeled NRR as used in OSHA Appendix B and for OSHA hearing-protector "
                               "adequacy", min=0, max=100)],
    outputs=[Output("protected_level", "dB", "estimated A-weighted exposure under the protector (dBA)"),
             Output("attenuation", "dB", "protection applied")],
    formula=["C-weighted: L_prot = L_C - NRR (1 - derating)", "A-weighted: L_prot = L_A - (NRR - 7)(1 - derating)"],
    assumptions=["protector worn correctly the whole time", "NRR labeled per EPA 40 CFR 211 (laboratory, optimal "
                 "fit); real attenuation is often much lower, hence derating", "the derating multiplies the "
                 "NRR-based attenuation after the 7-dB subtraction (OSHA's 50 % safety factor on the laboratory "
                 "NRR); OSHA's published example is A-weighted, for dBC the same factor is applied to the NRR"],
    citations=[R.C_OSHA_NRR, R.C_OSHA_DERATE, R.C_OSHA_DERATE_LOI],
    confidence="high",
    tags=["nrr", "noise reduction rating", "earplugs", "earmuffs", "hearing protection", "protected exposure",
          "osha appendix b"],
    golden=[
        Golden({"exposure": "100 dB", "weighting": "A", "nrr": "29 dB"}, {"protected_level": 78.0,
                                                                         "attenuation": 22.0},
               rel_tol=1e-9, kind="hand", source="hand per OSHA App. B: 100 - (29 - 7) = 78 dBA"),
        Golden({"exposure": "100 dB", "weighting": "C", "nrr": "29 dB"}, {"protected_level": 71.0}, rel_tol=1e-9,
               kind="hand", source="hand per OSHA App. B: 100 dBC - 29 = 71 dBA"),
        Golden({"exposure": "100 dB", "weighting": "A", "nrr": "29 dB", "derating": "50 %"},
               {"protected_level": 89.0, "attenuation": 11.0}, rel_tol=1e-9, kind="hand",
               source="hand per OSHA Technical Manual Sec. III Ch. 5 App. F 50 % safety factor: (29 - 7)*0.5 = "
                      "11 dB; 100 - 11 = 89 dBA"),
        Golden({"exposure": "98 dB", "weighting": "A", "nrr": "25 dB", "derating": "50 %"},
               {"protected_level": 89.0, "attenuation": 9.0}, rel_tol=1e-9, kind="published",
               source="OSHA Technical Manual Sec. III Ch. 5, App. F 'Noise Reduction Rating' worked example: "
                      "98 dBA - [(25 - 7) x 50 %] = 89 dBA (engineering-control evaluation)"),
        Golden({"exposure": "98 dB", "weighting": "A", "nrr": "25 dB"}, {"protected_level": 80.0}, rel_tol=1e-9,
               kind="published",
               source="OSHA Technical Manual Sec. III Ch. 5, App. F worked example: exposure for PPE / HC "
                      "enforcement = 98 dBA - (25 - 7) = 80 dBA"),
    ],
)
def hearing_protector_nrr(exposure, weighting, nrr, derating):
    att = (nrr - 7.0 if weighting == "A" else nrr) * (1.0 - derating / 100.0)
    w = ["NRR below 7 dB gives no estimated protection for an A-weighted exposure"] if weighting == "A" and nrr < 7 \
        else []
    if derating not in (0.0, 50.0):
        w.append(f"derating {derating:g} %: OSHA's published safety factor is 50 %; this value is your own "
                 "assumption")
    att = max(att, 0.0)
    return {"protected_level": exposure - att, "attenuation": att, "_warnings": w}
