"""Sound levels: decibel arithmetic, Leq, pressure / intensity / power levels, loudness, frequency weightings,
octave bands, microphones and loudspeakers."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from . import _num as N
from . import _refs as R

LEVEL_RANGE = dict(min=-100, max=250, range_note="sound levels in air lie between about -20 dB and 200 dB")
AIR_RHO_NOTE = ("dry air at 20 degC and 101.325 kPa as an ideal gas: rho = p M / (R T) = 1.2041 kg/m^3 with "
                "M = 28.9644 g/mol (U.S. Standard Atmosphere 1976)")
AIR_C_NOTE = ("dry air at 20 degC as an ideal gas: c = sqrt(1.4 R T / M) = 343.24 m/s (M = 28.9644 g/mol, "
              "U.S. Standard Atmosphere 1976)")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="combine_sound_levels",
    title="Add decibels: total of several incoherent sound levels (and their energy average)",
    description="Combines several sound levels (SPL, dBA, or sound power levels - all of one kind) of incoherent "
                "sources: L_total = 10 lg sum 10^(L_i/10). Also returns the energy (logarithmic) average used for "
                "averaging measurements, and the arithmetic mean for comparison. Two equal sources give +3 dB.",
    inputs=[Input("levels", "dB", "list of sound levels to combine, e.g. ['85 dB', '88 dB'] (write dBA values as "
                                 "plain dB)", many=True, min_items=1, max_items=1000, **LEVEL_RANGE)],
    outputs=[Output("total", "dB", "energy sum of the levels"),
             Output("energy_mean", "dB", "energy (logarithmic) average 10 lg((1/N) sum 10^(L_i/10))"),
             Output("arithmetic_mean", "dB", "arithmetic mean of the levels (for comparison only)")],
    formula=["L_total = 10 lg( sum_i 10^(L_i/10) )", "L_mean = L_total - 10 lg N",
             "arithmetic mean = (1/N) sum L_i"],
    assumptions=["the sources are incoherent (random phase): energies add", "all levels use the same reference and "
                 "weighting", "for pure tones of the same frequency (coherent) the result can differ by up to "
                 "+3 dB / -infinity"],
    citations=[R.C_COMBINE, R.C_LEVELS],
    confidence="high",
    tags=["decibel addition", "add decibels", "sum of levels", "combine noise sources", "dB sum", "two machines",
          "logarithmic average", "energy average", "total sound level"],
    golden=[
        Golden({"levels": ["90 dB", "90 dB"]}, {"total": 93.0103, "energy_mean": 90.0, "arithmetic_mean": 90.0},
               rel_tol=1e-5, kind="hand",
               source="hand: 10 lg(2 * 10^9) = 90 + 10 lg 2 = 93.0103 dB (two equal sources add 3 dB)"),
        Golden({"levels": ["80 dB", "85 dB", "88 dB"]},
               {"total": 90.20023, "energy_mean": 85.42902, "arithmetic_mean": 84.33333}, rel_tol=1e-6,
               kind="hand",
               source="hand: 10^8 + 10^8.5 + 10^8.8 = 1e8 + 3.16228e8 + 6.30957e8 = 1.047185e9; 10 lg = 90.20023 "
                      "dB; mean = 90.20023 - 10 lg 3 = 85.42902 dB; arithmetic (80+85+88)/3 = 84.33333"),
        Golden({"levels": []}, raises="InputError", kind="hand", source="an empty list is refused"),
    ],
)
def combine_sound_levels(levels):
    return {"total": N.energy_sum(levels), "energy_mean": N.energy_mean(levels),
            "arithmetic_mean": sum(levels) / len(levels)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="identical_sources_level",
    title="Total level of N identical noise sources (fans, machines): L + 10 lg N",
    description="Combined level of N identical incoherent sources (e.g. 4 identical fans, 10 servers): "
                "L_total = L_1 + 10 lg N. Doubling the number of sources adds 3 dB, ten sources add 10 dB.",
    inputs=[Input("level", "dB", "level of ONE source (SPL at the receiver, dBA as plain dB, or sound power level)",
                  **LEVEL_RANGE, aliases=("l1",)),
            Input("count", "1", "number of identical sources N", integer=True, min=1, max=1000000,
                  aliases=("n", "number"))],
    outputs=[Output("total", "dB", "combined level of the N sources"),
             Output("increase", "dB", "increase over one source 10 lg N")],
    formula=["L_total = L_1 + 10 lg N"],
    assumptions=["identical, incoherent sources at the same distance from the receiver (or sound power levels)"],
    citations=[R.C_COMBINE],
    confidence="high",
    tags=["identical sources", "n fans", "multiple machines", "how many fans", "double sources 3 db",
          "combined noise of identical", "server rack noise"],
    golden=[
        Golden({"level": "85 dB", "count": 4}, {"total": 91.020600, "increase": 6.020600}, rel_tol=1e-6,
               kind="hand", source="hand: 85 + 10 lg 4 = 85 + 6.020600 = 91.020600 dB"),
        Golden({"level": "60 dB", "count": 10}, {"total": 70.0, "increase": 10.0}, rel_tol=1e-12, kind="hand",
               source="hand: 60 + 10 lg 10 = 70 dB"),
        Golden({"level": "60 dB", "count": 0}, raises="RangeError", kind="hand", source="N = 0 -> refused"),
    ],
)
def identical_sources_level(level, count):
    inc = 10.0 * math.log10(count)
    return {"total": level + inc, "increase": inc}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="subtract_background_noise",
    title="Subtract background noise from a measured level (source-only level, correction K1)",
    description="Level of a source alone from the total measured with the source running and the background "
                "level measured with it off: L_s = 10 lg(10^(L_t/10) - 10^(L_b/10)). The correction K1 = L_t - L_s "
                "= -10 lg(1 - 10^(-0.1 dL)) is the background-noise correction of sound power standards.",
    inputs=[Input("total_level", "dB", "level measured with the source running (source + background)",
                  **LEVEL_RANGE),
            Input("background_level", "dB", "background level measured with the source off", **LEVEL_RANGE)],
    outputs=[Output("source_level", "dB", "level due to the source alone"),
             Output("correction", "dB", "correction K1 = total - source (always positive)"),
             Output("difference", "dB", "total minus background")],
    formula=["L_s = 10 lg(10^(L_t/10) - 10^(L_b/10))", "K1 = -10 lg(1 - 10^(-0.1 (L_t - L_b)))"],
    assumptions=["background and source are incoherent and the background is steady between the two "
                 "measurements", "both levels use the same weighting and the same position"],
    citations=[R.C_COMBINE, cite(R.ISO3744, "clause on correction for background noise (K1 = -10 lg(1 - "
                                            "10^(-0.1 dL)))")],
    confidence="high",
    tags=["background noise correction", "subtract decibels", "decibel subtraction", "ambient noise",
          "source level", "K1"],
    golden=[
        Golden({"total_level": "85 dB", "background_level": "80 dB"},
               {"source_level": 83.34911, "correction": 1.65089, "difference": 5.0}, rel_tol=1e-5, kind="hand",
               source="hand: 10 lg(10^8.5 - 10^8) = 10 lg(3.16228e8 - 1e8) = 10 lg(2.16228e8) = 83.34911 dB; "
                      "K1 = 85 - 83.34911 = 1.65089 dB"),
        Golden({"total_level": "90 dB", "background_level": "84 dB"}, {"correction": 1.25628, "source_level": 88.74372},
               rel_tol=1e-5, kind="hand",
               source="hand: K1 = -10 lg(1 - 10^-0.6) = -10 lg(1 - 0.251189) = -10 lg 0.748811 = 1.25628 dB; "
                      "L_s = 90 - 1.25628 = 88.74372 dB"),
        Golden({"total_level": "80 dB", "background_level": "82 dB"}, raises="RangeError", kind="hand",
               source="background above total -> refused"),
    ],
)
def subtract_background_noise(total_level, background_level):
    d = total_level - background_level
    if d <= 0:
        raise RangeError(f"the total level ({total_level:g} dB) must exceed the background ({background_level:g} dB)",
                         fix="re-measure; with the source on, the level cannot be below the background")
    k1 = -10.0 * math.log10(1.0 - 10.0 ** (-0.1 * d))
    w = []
    if d < 3:
        w.append(f"total exceeds background by only {d:.2g} dB: the source level is very uncertain")
    elif d < 10:
        w.append(f"total exceeds background by {d:.2g} dB: the background correction is significant")
    return {"source_level": total_level - k1, "correction": k1, "difference": d, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sound_level_leq",
    title="Equivalent continuous level Leq from levels and durations, and LEX,8h exposure level",
    description="Time-average (energy-equivalent) level of a sequence of steady levels with their durations: "
                "Leq = 10 lg((1/T) sum t_i 10^(L_i/10)), and the level normalized to a reference duration "
                "(8 h by default: the daily noise exposure level LEX,8h).",
    inputs=[Input("levels", "dB", "list of levels during each period (e.g. A-weighted levels as plain dB)",
                  many=True, min_items=1, max_items=1000, **LEVEL_RANGE),
            Input("durations", "s", "list of durations of each period (e.g. ['2 h', '30 min'])", many=True,
                  min_items=1, max_items=1000, gt=0),
            Input("reference_duration", "s", "reference duration for the normalized level", default="8 h",
                  default_note="ISO 9612:2009 daily noise exposure level LEX,8h uses T0 = 8 h", gt=0)],
    outputs=[Output("leq", "dB", "equivalent continuous level over the total measured duration"),
             Output("lex", "dB", "level normalized to the reference duration: Leq + 10 lg(T/T0)"),
             Output("total_duration", "h", "sum of the durations")],
    formula=["Leq = 10 lg( (1/T) sum t_i 10^(L_i/10) ),  T = sum t_i", "L_EX = Leq + 10 lg(T / T0)"],
    assumptions=["each period has a steady level", "levels share the same weighting (usually A)",
                 "time outside the listed periods contributes nothing to L_EX"],
    citations=[cite(R.ISO1996_1, "Clause 3 (terms and definitions: equivalent continuous sound pressure level)"),
               cite(R.ISO9612, "Clause 3 (terms and definitions: daily noise exposure level L_EX,8h, T0 = 8 h)")],
    confidence="high",
    constraints=[Constraint("levels and durations have the same length",
                            lambda v: len(v["levels"]) == len(v["durations"]),
                            fix="give one duration per level, in the same order")],
    tags=["leq", "laeq", "equivalent level", "time average level", "lex", "daily noise exposure", "noise exposure "
          "level", "lex 8h", "average noise"],
    golden=[
        Golden({"levels": ["90 dB", "80 dB"], "durations": ["2 h", "6 h"]},
               {"leq": 85.11883, "lex": 85.11883, "total_duration": 8.0}, rel_tol=1e-6, kind="hand",
               source="hand: (2*1e9 + 6*1e8)/8 = 3.25e8; 10 lg 3.25e8 = 85.11883 dB; T = 8 h = T0 so LEX = Leq"),
        Golden({"levels": ["85 dB"], "durations": ["4 h"]}, {"leq": 85.0, "lex": 81.98970}, rel_tol=1e-6,
               kind="hand", source="hand: LEX = 85 + 10 lg(4/8) = 85 - 3.01030 = 81.98970 dB"),
        Golden({"levels": ["100 dB", "85 dB"], "durations": ["15 min", "7.75 h"]}, {"leq": 87.91582},
               rel_tol=1e-6, kind="hand",
               source="hand: (0.25*1e10 + 7.75*3.162278e8)/8 = (2.5e9 + 2.450765e9)/8 = 6.188456e8; 10 lg = "
                      "87.91582 dB"),
        Golden({"levels": ["90 dB", "80 dB"], "durations": ["2 h"]}, raises="InputError", kind="hand",
               source="list lengths differ -> refused"),
    ],
)
def sound_level_leq(levels, durations, reference_duration):
    t = sum(durations)
    e = sum(ti * 10.0 ** (li / 10.0) for li, ti in zip(levels, durations))
    leq = 10.0 * math.log10(e / t)
    return {"leq": leq, "lex": leq + 10.0 * math.log10(t / reference_duration), "total_duration": t / 3600.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="plane_wave_quantities",
    title="SPL to sound pressure, intensity, intensity level and particle velocity (plane wave)",
    description="For a progressive plane (or far-field spherical) wave: RMS and peak pressure from SPL, intensity "
                "I = p^2/(rho c), intensity level re 1 pW/m^2, particle velocity u = p/(rho c) and the "
                "characteristic impedance rho c. The SPL input also accepts a pressure (e.g. '2 Pa').",
    inputs=[Input("spl", "dBSPL", "sound pressure level (dB re 20 uPa), or an RMS pressure such as '1 Pa'",
                  min=-20, max=194, range_note="194 dB SPL is the limit where the pressure trough reaches vacuum",
                  aliases=("lp", "sound_pressure_level", "pressure")),
            Input("rho", "kg/m^3", "density of the medium", default=1.2041, default_note=AIR_RHO_NOTE, gt=0,
                  max=25000),
            Input("c", "m/s", "speed of sound in the medium", default=343.24, default_note=AIR_C_NOTE, gt=0,
                  max=20000, aliases=("sound_speed",))],
    outputs=[Output("p_rms", "Pa", "RMS sound pressure"),
             Output("p_peak", "Pa", "peak pressure of a sinusoid with this RMS value (sqrt(2) p_rms)"),
             Output("intensity", "W/m^2", "acoustic intensity I = p_rms^2 / (rho c)"),
             Output("intensity_level", "dB", "sound intensity level re 1 pW/m^2"),
             Output("particle_velocity", "m/s", "RMS particle velocity u = p_rms / (rho c)"),
             Output("impedance", "Pa*s/m", "characteristic acoustic impedance rho c (rayl)")],
    formula=["p_rms = 20e-6 Pa * 10^(Lp/20)", "I = p_rms^2 / (rho c)", "LI = 10 lg(I / 1e-12 W/m^2)",
             "u = p_rms / (rho c)"],
    assumptions=["progressive plane wave (or the far field of a spherical wave)", "linear acoustics "
                 "(small amplitude)", "peak value assumes a sinusoidal signal"],
    citations=[R.C_LEVELS, R.C_REFVALUES],
    confidence="high",
    tags=["sound pressure", "spl to pascal", "pascal to db", "intensity", "intensity level", "particle velocity",
          "acoustic impedance", "rayl", "rho c", "94 dB 1 Pa"],
    golden=[
        Golden({"spl": "1 Pa", "rho": "1.2 kg/m^3", "c": "340 m/s"},
               {"p_rms": 1.0, "intensity": 2.4509804e-3, "intensity_level": 93.89340, "particle_velocity": 2.4509804e-3,
                "impedance": 408.0}, rel_tol=1e-6, kind="hand",
               source="hand: rho c = 1.2*340 = 408 rayl; I = 1/408 = 2.4509804e-3 W/m^2; LI = 10 lg(2.4509804e9) = "
                      "93.89340 dB; u = 1/408 = 2.4509804e-3 m/s"),
        Golden({"spl": "94 dB"}, {"p_rms": 1.0023745, "p_peak": 1.4175716}, rel_tol=1e-6, kind="standard",
               source="ISO 1683 p0 = 20 uPa: p = 20e-6 * 10^(94/20) = 1.0023745 Pa (the '94 dB = 1 Pa' calibrator "
                      "level); peak = sqrt(2)*1.0023745 = 1.4175716 Pa"),
        Golden({"spl": "200 dB"}, raises="RangeError", kind="hand", source="above 194 dB SPL -> refused"),
    ],
)
def plane_wave_quantities(spl, rho, c):
    p = 20e-6 * 10.0 ** (spl / 20.0)
    z = rho * c
    i = p * p / z
    return {"p_rms": p, "p_peak": math.sqrt(2.0) * p, "intensity": i, "intensity_level": 10.0 * math.log10(i / 1e-12),
            "particle_velocity": p / z, "impedance": z}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sound_power_level",
    title="Sound power level Lw (dB re 1 pW) <-> acoustic power in watts",
    description="Converts between the acoustic power of a source and its sound power level Lw = 10 lg(W / 1 pW). "
                "Give exactly one of power or lw.",
    inputs=[Input("power", "W", "acoustic (radiated sound) power", optional=True, gt=0, max=1e9),
            Input("lw", "dB", "sound power level re 1 pW", optional=True, min=-30, max=210,
                  aliases=("sound_power_level",))],
    outputs=[Output("power", "W", "acoustic power"), Output("lw", "dB", "sound power level re 1 pW")],
    formula=["Lw = 10 lg(W / W0),  W0 = 1 pW = 1e-12 W", "W = W0 * 10^(Lw/10)"],
    assumptions=["W0 = 1 pW reference (ISO 1683)", "the power is the ACOUSTIC power, not the electrical input"],
    citations=[R.C_REFVALUES, R.C_LEVELS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["power", "lw"])],
    tags=["sound power", "sound power level", "lw", "pw", "watts to db", "acoustic power"],
    golden=[
        Golden({"power": "1 W"}, {"lw": 120.0}, rel_tol=1e-12, kind="standard",
               source="ISO 1683 W0 = 1 pW: 10 lg(1/1e-12) = 120 dB"),
        Golden({"lw": "100 dB"}, {"power": 0.01}, rel_tol=1e-12, kind="hand",
               source="hand: W = 1e-12 * 10^10 = 0.01 W"),
        Golden({"power": "1 W", "lw": "120 dB"}, raises="InputError", kind="hand", source="both given -> refused"),
    ],
)
def sound_power_level(power, lw):
    if power is None:
        power = 1e-12 * 10.0 ** (lw / 10.0)
    return {"power": power, "lw": 10.0 * math.log10(power / 1e-12)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="loudness_phon_sone",
    title="Loudness level (phon) <-> loudness (sone)",
    description="Relation between loudness level LN in phon and loudness N in sone: N = 2^((LN - 40)/10), i.e. "
                "loudness doubles for every 10 phon above 40 phon (1 sone = 40 phon). Give exactly one of phon or "
                "sone.",
    inputs=[Input("phon", "1", "loudness level in phon", optional=True, min=0, max=130, soft_min=40,
                  soft_note="the power-law relation holds above about 40 phon; below it loudness falls faster"),
            Input("sone", "1", "loudness in sone", optional=True, gt=0, max=1000)],
    outputs=[Output("phon", "1", "loudness level in phon"), Output("sone", "1", "loudness in sone")],
    formula=["N = 2^((LN - 40)/10)", "LN = 40 + 10 log2(N)"],
    assumptions=["valid above about 40 phon (1 sone)", "phon value is for a frontal free-field sound (equal-loudness "
                 "level re a 1 kHz tone)"],
    citations=[cite(R.KINSLER4, "Ch. 11 (loudness level in phons and loudness in sones)"),
               cite(R.FASTL3, "Ch. 8 (loudness: doubling per 10 phon above 40 phon)")],
    confidence="high",
    constraints=[Constraint.exactly(1, ["phon", "sone"])],
    tags=["loudness", "phon", "sone", "perceived loudness", "twice as loud", "10 dB louder"],
    golden=[
        Golden({"phon": 40}, {"sone": 1.0}, rel_tol=1e-12, kind="published",
               source="Fastl & Zwicker 3e Ch. 8: 1 sone is the loudness of a 40-phon (1 kHz, 40 dB) tone"),
        Golden({"phon": 60}, {"sone": 4.0}, rel_tol=1e-12, kind="hand", source="hand: N = 2^((60-40)/10) = 2^2 = 4"),
        Golden({"sone": 2}, {"phon": 50.0}, rel_tol=1e-12, kind="hand", source="hand: LN = 40 + 10 log2 2 = 50 phon"),
    ],
)
def loudness_phon_sone(phon, sone):
    if phon is None:
        phon = 40.0 + 10.0 * math.log2(sone)
    return {"phon": phon, "sone": 2.0 ** ((phon - 40.0) / 10.0)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="frequency_weighting",
    title="A and C frequency weighting at any frequency (IEC 61672-1 analytic expressions)",
    description="A-weighting and C-weighting correction in dB at a given frequency from the analytic "
                "expressions of IEC 61672-1 Annex E (A(1 kHz) = C(1 kHz) = 0). Add the correction to an "
                "unweighted band or tone level to get dBA / dBC. Z weighting is 0 dB. Note: tabulated band values "
                "(e.g. -39.4 dB at '31.5 Hz') belong to the EXACT mid-frequency (31.62 Hz).",
    inputs=[Input("frequency", "Hz", "frequency of the tone or band mid-frequency", min=10, max=20000,
                  range_note="IEC 61672-1 specifies the weightings from 10 Hz to 20 kHz", aliases=("f",))],
    outputs=[Output("a_weighting", "dB", "A-weighting correction"), Output("c_weighting", "dB",
                                                                           "C-weighting correction")],
    formula=["R_A(f) = f4^2 f^4 / ((f^2+f1^2) sqrt((f^2+f2^2)(f^2+f3^2)) (f^2+f4^2)),  A = 20 lg R_A - A1000",
             "R_C(f) = f4^2 f^2 / ((f^2+f1^2)(f^2+f4^2)),  C = 20 lg R_C - C1000",
             "f1 = 20.60 Hz, f2 = 107.7 Hz, f3 = 737.9 Hz, f4 = 12194 Hz, A1000 = -2.000 dB, C1000 = -0.062 dB"],
    assumptions=["design-goal weightings (no instrument tolerance)"],
    citations=[cite(R.IEC61672, "Annex E (analytical expressions for frequency weightings C, A and Z) and Table 3")],
    confidence="high",
    accuracy="matches IEC 61672-1 Table 3 within 0.05 dB (table rounding)",
    tags=["a weighting", "dba", "c weighting", "dbc", "frequency weighting", "weighting curve",
          "a-weighted correction"],
    golden=[
        Golden({"frequency": "100 Hz"}, {"a_weighting": -19.1, "c_weighting": -0.3}, abs_tol=0.051, rel_tol=0,
               kind="standard", source="IEC 61672-1:2013 Table 3 at 100 Hz: A = -19.1 dB, C = -0.3 dB"),
        Golden({"frequency": "1 kHz"}, {"a_weighting": 0.0, "c_weighting": 0.0}, abs_tol=0.01, rel_tol=0,
               kind="standard", source="IEC 61672-1:2013 Table 3: A = C = 0.0 dB at 1 kHz"),
        Golden({"frequency": "31.6228 Hz"}, {"a_weighting": -39.4, "c_weighting": -3.0}, abs_tol=0.051, rel_tol=0,
               kind="standard", source="IEC 61672-1:2013 Table 3, nominal 31.5 Hz band: A = -39.4 dB, C = -3.0 dB; "
                                        "the tabulated values belong to the exact mid-frequency 1000*10^-1.5 = "
                                        "31.6228 Hz (at exactly 31.5 Hz, A = -39.53 dB)"),
        Golden({"frequency": "10 kHz"}, {"a_weighting": -2.5, "c_weighting": -4.4}, abs_tol=0.051, rel_tol=0,
               kind="standard", source="IEC 61672-1:2013 Table 3 at 10 kHz: A = -2.5 dB, C = -4.4 dB"),
        Golden({"frequency": "4 kHz"}, {"a_weighting": 1.0, "c_weighting": -0.8}, abs_tol=0.051, rel_tol=0,
               kind="standard", source="IEC 61672-1:2013 Table 3 at 4 kHz: A = +1.0 dB, C = -0.8 dB"),
        Golden({"frequency": "5 Hz"}, raises="RangeError", kind="hand", source="below 10 Hz -> refused"),
    ],
)
def frequency_weighting(frequency):
    return {"a_weighting": N.weight_a(frequency), "c_weighting": N.weight_c(frequency)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="weighted_overall_level",
    title="Overall A-, C- or Z-weighted level (dBA/dBC) from octave or 1/3-octave band levels",
    description="Applies the IEC 61672-1 tabulated A or C weighting to each band level (nominal band "
                "mid-frequencies 10 Hz - 20 kHz) and energy-sums the bands to the overall weighted level; also "
                "returns the unweighted (Z) overall level and the weighted band levels.",
    inputs=[Input("frequencies", "Hz", "list of nominal band mid-frequencies, e.g. ['63 Hz', '125 Hz', ...]",
                  many=True, min_items=1, max_items=34, min=10, max=20000),
            Input("levels", "dB", "list of unweighted band sound pressure levels, one per frequency", many=True,
                  min_items=1, max_items=34, **LEVEL_RANGE),
            Input("weighting", description="frequency weighting to apply",
                  choices={"A": "A weighting (dBA)", "C": "C weighting (dBC)", "Z": "no weighting (dBZ)"})],
    outputs=[Output("total", "dB", "overall weighted level (dBA / dBC / dBZ)"),
             Output("total_unweighted", "dB", "overall unweighted (Z) level"),
             Output("weighted_levels", "dB", "band levels after weighting", many=True)],
    formula=["L_i,w = L_i + W(f_i)  (W from IEC 61672-1 Table 3)", "L_total = 10 lg sum 10^(L_i,w/10)"],
    assumptions=["band levels are band-integrated levels at nominal mid-frequencies", "bands do not overlap "
                 "(do not mix octave and one-third-octave bands)"],
    citations=[cite(R.IEC61672, "Table 3 (A and C weightings at nominal frequencies)"), R.C_COMBINE],
    confidence="high",
    constraints=[Constraint("frequencies and levels have the same length",
                            lambda v: len(v["frequencies"]) == len(v["levels"]),
                            fix="give one level per band frequency, in the same order")],
    tags=["dba from octave bands", "a-weighted level", "overall level", "octave band levels", "dbc",
          "weighted sum", "spectrum to dba"],
    golden=[
        Golden({"frequencies": ["125 Hz", "250 Hz", "500 Hz", "1000 Hz"], "levels": ["80 dB"] * 4,
                "weighting": "A"},
               {"total": 82.15166, "total_unweighted": 86.02060, "weighted_levels": [63.9, 71.4, 76.8, 80.0]},
               rel_tol=1e-6, kind="hand",
               source="hand: A = -16.1/-8.6/-3.2/0.0 (IEC 61672-1 Table 3) -> 63.9, 71.4, 76.8, 80.0; "
                      "10 lg(10^6.39 + 10^7.14 + 10^7.68 + 10^8) = 82.15166 dB; Z: 80 + 10 lg 4 = 86.02060"),
        Golden({"frequencies": ["63 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz"],
                "levels": ["70 dB", "75 dB", "72 dB", "68 dB", "65 dB", "62 dB", "58 dB", "50 dB"],
                "weighting": "a"},
               {"total": 70.83914, "total_unweighted": 78.40479}, rel_tol=1e-6, kind="hand",
               source="hand: A-weighted bands 43.8, 58.9, 63.4, 64.8, 65.0, 63.2, 59.0, 48.9 -> energy sum "
                      "= 70.83914 dBA; unweighted energy sum = 78.40479 dB"),
        Golden({"frequencies": ["63 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz"],
                "levels": ["70 dB", "75 dB", "72 dB", "68 dB", "65 dB", "62 dB", "58 dB", "50 dB"],
                "weighting": "C"}, {"total": 78.19060}, rel_tol=1e-6, kind="hand",
               source="hand: C = -0.8, -0.2, 0, 0, 0, -0.2, -0.8, -3.0 -> energy sum = 78.19060 dBC"),
        Golden({"frequencies": ["100 Hz", "110 Hz"], "levels": ["80 dB", "80 dB"], "weighting": "A"},
               raises="TableError", kind="hand", source="110 Hz is not a nominal band frequency -> refused"),
    ],
)
def weighted_overall_level(frequencies, levels, weighting):
    tbl = get_table("acoustics.frequency_weightings")
    col = {"A": "a", "C": "c"}.get(weighting)
    w = []
    for f, lv in zip(frequencies, levels):
        w.append(lv + (tbl.value(col, {}, f) if col else 0.0))
    return {"total": N.energy_sum(w), "total_unweighted": N.energy_sum(levels), "weighted_levels": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="octave_band_frequencies",
    title="Octave / third-octave band: exact mid-frequency, band edges, bandwidth, nominal frequency",
    description="Finds the octave or one-third-octave band containing a frequency (base-ten system of IEC 61260-1) "
                "and returns its exact mid-frequency 1000 * 10^(3x/(10b)), lower and upper band-edge frequencies, "
                "bandwidth and the ISO 266 nominal mid-frequency.",
    inputs=[Input("frequency", "Hz", "a frequency inside the band (or its nominal mid-frequency)", min=11,
                  max=22000, range_note="nominal bands from 12.5 Hz to 20 kHz are covered", aliases=("f",)),
            Input("bandwidth", description="band type",
                  choices={"octave": "1/1 octave band", "third_octave": "1/3 octave band"})],
    outputs=[Output("exact_mid", "Hz", "exact (base-ten) band mid-frequency"),
             Output("lower_edge", "Hz", "lower band-edge frequency"),
             Output("upper_edge", "Hz", "upper band-edge frequency"),
             Output("band_width", "Hz", "bandwidth upper - lower"),
             Output("nominal", "Hz", "ISO 266 nominal mid-frequency used to name the band")],
    formula=["G = 10^(3/10)", "f_m = 1000 Hz * G^(x/b)  (b = 1 octave, 3 one-third octave)",
             "f_1 = f_m * G^(-1/(2b)),  f_2 = f_m * G^(1/(2b))"],
    assumptions=["base-ten octave ratio G = 10^0.3 (IEC 61260-1)", "x is the nearest band index"],
    citations=[cite(R.IEC61260, "clause on mid-band frequencies and band-edge frequencies (base-ten system, "
                                "G = 10^(3/10))"),
               cite(R.ISO266, "Table 1 (preferred nominal frequencies)")],
    confidence="high",
    tags=["octave band", "third octave", "1/3 octave", "band edges", "center frequency", "mid-band frequency",
          "band limits", "nominal frequency"],
    golden=[
        Golden({"frequency": "1000 Hz", "bandwidth": "octave"},
               {"exact_mid": 1000.0, "lower_edge": 707.94578, "upper_edge": 1412.5375, "band_width": 704.59176,
                "nominal": 1000.0}, rel_tol=1e-6, kind="hand",
               source="hand: f1 = 1000/10^0.15 = 707.94578 Hz; f2 = 1000*10^0.15 = 1412.5375 Hz; bw = 704.59176 Hz"),
        Golden({"frequency": "63 Hz", "bandwidth": "octave"},
               {"exact_mid": 63.095734, "lower_edge": 44.668359, "upper_edge": 89.125094, "nominal": 63.0},
               rel_tol=1e-6, kind="hand",
               source="hand: x = -4, f_m = 1000*10^(-1.2) = 63.095734 Hz; edges /,* 10^0.15 = 44.668359, "
                      "89.125094 Hz; nominal 63 Hz (ISO 266)"),
        Golden({"frequency": "1 kHz", "bandwidth": "third_octave"},
               {"lower_edge": 891.25094, "upper_edge": 1122.0185, "nominal": 1000.0}, rel_tol=1e-6, kind="hand",
               source="hand: 1000/10^0.05 = 891.25094 Hz; 1000*10^0.05 = 1122.0185 Hz"),
        Golden({"frequency": "30 Hz", "bandwidth": "third_octave"}, {"exact_mid": 31.622777, "nominal": 31.5},
               rel_tol=1e-6, kind="hand",
               source="hand: x = round(3*lg(0.030)/0.3) = round(-15.23) = -15; f_m = 1000*10^(-1.5) = 31.622777 Hz, "
                      "nominal 31.5 Hz"),
    ],
)
def octave_band_frequencies(frequency, bandwidth):
    b = 1 if bandwidth == "octave" else 3
    x = N.band_index(frequency, b)
    lo, hi = N.band_edges(x, b)
    tbl = get_table("acoustics.frequency_weightings")
    noms = sorted(r["frequency"] for r in tbl.rows)       # one-third-octave nominal list, 10 Hz = index -20
    idx = x * (3 // b) + 20
    if not 0 <= idx < len(noms):
        raise RangeError(f"the band containing {frequency:g} Hz is outside the tabulated nominal bands "
                         f"({noms[0]:g} Hz - {noms[-1]:g} Hz)", fix="use a frequency between 12.5 Hz and 20 kHz")
    nominal = noms[idx]
    tbl.lookup({}, nominal, ["a"])     # record the ISO 266 / IEC 61672 row used for the nominal frequency
    return {"exact_mid": N.band_mid(x, b), "lower_edge": lo, "upper_edge": hi, "band_width": hi - lo,
            "nominal": float(nominal)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="microphone_output_analog",
    title="Analog microphone output voltage from sensitivity (dBV/Pa or mV/Pa) and SPL",
    description="RMS output voltage and output level (dBV) of an analog microphone for a given sound pressure "
                "level, from its sensitivity in dBV re 1 V/Pa or in V/Pa (e.g. '12.6 mV/Pa'). Also converts the "
                "sensitivity between the two forms. 94 dB SPL = 1 Pa.",
    inputs=[Input("spl", "dBSPL", "sound pressure level at the microphone (or a pressure such as '1 Pa')",
                  min=-20, max=194),
            Input("sensitivity_db", "dB", "sensitivity in dBV re 1 V/Pa (e.g. '-38 dB')", optional=True, min=-120,
                  max=20, aliases=("sensitivity_dbv",)),
            Input("sensitivity", "V/Pa", "sensitivity in V/Pa (e.g. '12.6 mV/Pa')", optional=True, gt=0, max=10)],
    outputs=[Output("v_rms", "V", "RMS output voltage"),
             Output("output_level", "dB", "output level in dBV (re 1 V)"),
             Output("sensitivity_v_per_pa", "V/Pa", "sensitivity in V/Pa"),
             Output("sensitivity_dbv", "dB", "sensitivity in dBV re 1 V/Pa")],
    formula=["S [V/Pa] = 10^(S_dB/20)", "p = 20e-6 Pa * 10^(SPL/20)", "V = S * p", "L_V = 20 lg(V / 1 V)"],
    assumptions=["linear microphone (below its acoustic overload point)", "sensitivity at the frequency of interest "
                 "(datasheet value is usually at 1 kHz)", "open-circuit output (no loading by the preamp)"],
    citations=[cite(R.IEC60268_4, "clause on sensitivity (output voltage per unit sound pressure, V/Pa)"),
               cite(R.ADI_AN1112, "sensitivity in dBV re 1 V/Pa at 94 dB SPL"), R.C_REFVALUES],
    confidence="high",
    constraints=[Constraint.exactly(1, ["sensitivity_db", "sensitivity"])],
    tags=["microphone", "mic sensitivity", "dbv/pa", "mv/pa", "mic output voltage", "electret", "mems mic",
          "preamp gain"],
    golden=[
        Golden({"spl": "94 dB", "sensitivity_db": "-38 dB"},
               {"v_rms": 0.012619147, "output_level": -37.979400, "sensitivity_v_per_pa": 0.012589254},
               rel_tol=1e-6, kind="hand",
               source="hand: S = 10^(-38/20) = 0.012589254 V/Pa; p(94 dB) = 1.0023745 Pa; V = 0.012619147 V; "
                      "20 lg V = -37.97940 dBV"),
        Golden({"spl": "114 dB", "sensitivity": "50 mV/Pa"},
               {"v_rms": 0.50118723, "output_level": -6.0, "sensitivity_dbv": -26.020600}, rel_tol=1e-6,
               kind="hand",
               source="hand: S = 20 lg 0.05 = -26.02060 dBV; p(114 dB) = 10.023745 Pa; V = 0.05*10.023745 = "
                      "0.50118723 V = -6.0000 dBV"),
        Golden({"spl": "94 dB"}, raises="InputError", kind="hand", source="no sensitivity -> refused"),
    ],
)
def microphone_output_analog(spl, sensitivity_db, sensitivity):
    s = sensitivity if sensitivity is not None else 10.0 ** (sensitivity_db / 20.0)
    v = s * 20e-6 * 10.0 ** (spl / 20.0)
    return {"v_rms": v, "output_level": 20.0 * math.log10(v), "sensitivity_v_per_pa": s,
            "sensitivity_dbv": 20.0 * math.log10(s)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="microphone_output_digital",
    title="Digital (PDM/I2S MEMS) microphone output in dBFS from sensitivity and SPL",
    description="Digital output level of a digital microphone: dBFS = sensitivity (dBFS at 94 dB SPL) + (SPL - 94). "
                "Also gives the SPL that reaches full scale (0 dBFS), an upper bound for the usable SPL.",
    inputs=[Input("spl", "dBSPL", "sound pressure level at the microphone", min=-20, max=194),
            Input("sensitivity_dbfs", "dB", "datasheet sensitivity in dBFS at 94 dB SPL (e.g. '-26 dB')", min=-80,
                  max=0, range_note="digital microphone sensitivities are negative dBFS values")],
    outputs=[Output("output_dbfs", "dB", "digital output level in dBFS"),
             Output("full_scale_spl", "dBSPL", "SPL that produces 0 dBFS (94 - sensitivity)")],
    formula=["L_out = S_dBFS + (SPL - 94 dB)", "SPL(0 dBFS) = 94 dB - S_dBFS"],
    assumptions=["linear response below the acoustic overload point", "sensitivity specified with a 94 dB SPL, 1 kHz "
                 "tone, dBFS referenced as on the datasheet (usually a full-scale sine)"],
    citations=[cite(R.ADI_AN1112, "digital microphone sensitivity in dBFS at 94 dB SPL; full-scale SPL"),
               R.C_REFVALUES],
    confidence="high",
    tags=["mems microphone", "pdm", "i2s mic", "dbfs", "digital microphone", "full scale", "inmp441", "sph0645"],
    golden=[
        Golden({"spl": "94 dB", "sensitivity_dbfs": "-26 dB"}, {"output_dbfs": -26.0, "full_scale_spl": 120.0},
               rel_tol=1e-12, kind="hand", source="hand: -26 + (94 - 94) = -26 dBFS; full scale 94 + 26 = 120 dB SPL"),
        Golden({"spl": "60 dB", "sensitivity_dbfs": "-42 dB"}, {"output_dbfs": -76.0, "full_scale_spl": 136.0},
               rel_tol=1e-12, kind="hand", source="hand: -42 + (60 - 94) = -76 dBFS; 94 + 42 = 136 dB SPL"),
    ],
)
def microphone_output_digital(spl, sensitivity_dbfs):
    out = sensitivity_dbfs + spl - 94.0
    w = [f"output {out:.1f} dBFS exceeds full scale: the signal clips"] if out > 0 else []
    return {"output_dbfs": out, "full_scale_spl": 94.0 - sensitivity_dbfs, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="loudspeaker_spl",
    title="Loudspeaker SPL at a distance from sensitivity and power (or power for a target SPL)",
    description="Free-field on-axis SPL of a loudspeaker: SPL = sensitivity (dB SPL at 1 W, 1 m) + 10 lg(P / 1 W) "
                "- 20 lg(r / 1 m). Give the electrical power to get the SPL, or a target SPL to get the power "
                "needed.",
    inputs=[Input("sensitivity", "dBSPL", "sensitivity: SPL at 1 m on axis for 1 W input (e.g. '87 dB')", min=60,
                  max=120, range_note="loudspeaker sensitivities lie between about 75 and 110 dB/W/m"),
            Input("distance", "m", "listening distance on axis", gt=0, max=10000, soft_min=1,
                  soft_note="inside about 1 m the near field makes the inverse-square law inaccurate"),
            Input("power", "W", "electrical input power", optional=True, gt=0, max=1e6),
            Input("target_spl", "dBSPL", "required SPL at the distance", optional=True, min=0, max=160)],
    outputs=[Output("spl", "dBSPL", "on-axis SPL at the distance"),
             Output("power", "W", "electrical input power"),
             Output("distance_loss", "dB", "inverse-square loss 20 lg(r / 1 m)")],
    formula=["SPL = S + 10 lg(P / 1 W) - 20 lg(r / 1 m)", "P = 1 W * 10^((SPL - S + 20 lg r)/10)"],
    assumptions=["free field (outdoors, or the direct field in a room); room reverberation adds level",
                 "linear driver (no power compression), on axis", "sensitivity rated at 1 W (2.83 V into 8 ohm)"],
    citations=[cite(R.IEC60268_5, "clause on characteristic sensitivity (SPL at 1 m for 1 W)"),
               cite(R.KINSLER4, "Ch. 7 (spherical spreading: pressure inversely proportional to distance)")],
    confidence="high",
    constraints=[Constraint.exactly(1, ["power", "target_spl"])],
    tags=["loudspeaker", "speaker spl", "amplifier power", "speaker sensitivity", "db per watt", "how loud",
          "pa system"],
    golden=[
        Golden({"sensitivity": "87 dB", "distance": "4 m", "power": "100 W"},
               {"spl": 94.95880, "distance_loss": 12.04120}, rel_tol=1e-6, kind="hand",
               source="hand: 87 + 10 lg 100 - 20 lg 4 = 87 + 20 - 12.04120 = 94.95880 dB SPL"),
        Golden({"sensitivity": "87 dB", "distance": "4 m", "target_spl": "100 dB"}, {"power": 319.24197},
               rel_tol=1e-6, kind="hand",
               source="hand: P = 10^((100 - 87 + 12.04120)/10) = 10^2.504120 = 319.24197 W"),
        Golden({"sensitivity": "84 dB", "distance": "2 m", "target_spl": "90 dB"}, {"power": 15.924287},
               rel_tol=1e-6, kind="hand",
               source="hand: P = 10^((90 - 84 + 6.020600)/10) = 10^1.2020600 = 15.924287 W"),
    ],
)
def loudspeaker_spl(sensitivity, distance, power, target_spl):
    loss = 20.0 * math.log10(distance)
    if power is None:
        power = 10.0 ** ((target_spl - sensitivity + loss) / 10.0)
    return {"spl": sensitivity + 10.0 * math.log10(power) - loss, "power": power, "distance_loss": loss}
