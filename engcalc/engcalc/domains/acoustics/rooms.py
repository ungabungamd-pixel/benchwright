"""Room acoustics: reverberation time (Sabine, Eyring, Millington-Sette), absorption needed for a target
reverberation time, direct + reverberant SPL and critical distance, noise reduction by added absorption,
rectangular-room modes, Schroeder frequency, NRC / SAA, tabulated absorption coefficients."""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from . import _num as N
from . import _refs as R
from .propagation import C_PLACEMENT, PLACEMENTS, Q_OF

TEMP_NOTE = "20 degC: normal room condition (ISO 354 measurements are made near 20 degC)"
BANDS6 = [125, 250, 500, 1000, 2000, 4000]


def _sabine_k(t_kelvin: float) -> float:
    """K = 24 ln(10) / c  [s/m]  (0.161 s/m at 20 degC)."""
    return 24.0 * N.LN10 / N.c_air(t_kelvin)


def _round_to(x: float, step: str) -> float:
    q = (Decimal(repr(round(x, 9))) / Decimal(step)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return float(q * Decimal(step))


C_SABINE_CONST = cite(R.KINSLER4, "Ch. 12 (Sabine: T = (24 ln 10 / c) V / A = 0.161 V / A in SI at 20 degC)")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="reverberation_time",
    title="Reverberation time RT60 of a room (Sabine, Eyring or Millington-Sette) from surfaces",
    description="Reverberation time of a room from its volume and the area and absorption coefficient of each "
                "surface, plus optional extra absorption (furniture, people, absorbers, in m^2 sabins) and air "
                "absorption. Returns the chosen method's T60 and the Sabine value, total absorption, mean "
                "absorption coefficient and mean free path. Use one octave band at a time.",
    inputs=[Input("volume", "m^3", "room volume", gt=0, aliases=("v",)),
            Input("areas", "m^2", "list of surface areas", many=True, min_items=1, max_items=500, gt=0),
            Input("alphas", "1", "list of absorption coefficients, one per surface (same band)", many=True,
                  min_items=1, max_items=500, min=0, max=1.2,
                  range_note="Sabine coefficients from ASTM C423 / ISO 354 can slightly exceed 1"),
            Input("extra_absorption", "m^2", "extra absorption area (objects, people) in m^2 sabins", default=0.0,
                  default_note="0: no objects", min=0),
            Input("air_attenuation", "dB/km", "air attenuation coefficient alpha at this band (ISO 9613-1)",
                  default=0.0, default_note="0: air absorption neglected (small rooms, below ~2 kHz)", min=0,
                  max=1000),
            Input("air_temperature", "K", "air temperature (sets the speed of sound)", default=293.15,
                  default_note=TEMP_NOTE, min="-20 degC", max="50 degC"),
            Input("method", description="reverberation formula for t60", default="sabine",
                  default_note="Sabine is the reference formula of ISO 354 / ASTM C423 coefficient data",
                  choices={"sabine": "T = K V / A (live rooms, mean alpha < ~0.3)",
                           "eyring": "T = K V / (-S ln(1 - alpha_mean)) (more absorptive rooms)",
                           "millington_sette": "T = K V / (-sum S_i ln(1 - alpha_i)) (very uneven absorption)"})],
    outputs=[Output("t60", "s", "reverberation time by the chosen method"),
             Output("t_sabine", "s", "Sabine reverberation time (for comparison)"),
             Output("absorption_area", "m^2", "total equivalent absorption area A = sum S_i alpha_i + extra"),
             Output("surface_area", "m^2", "total surface area S"),
             Output("alpha_mean", "1", "area-weighted mean absorption coefficient of the surfaces"),
             Output("mean_free_path", "m", "mean free path 4 V / S")],
    formula=["K = 24 ln(10) / c  (= 0.161 s/m at 20 degC)", "m = alpha_air / (10 lg e)  (alpha_air in dB/m)",
             "Sabine: T = K V / (sum S_i a_i + A_extra + 4 m V)",
             ("Eyring: T = K V / (-S ln(1 - a_mean) + A_extra + 4 m V)", R.C_EYRING),
             ("Millington-Sette: T = K V / (-sum S_i ln(1 - a_i) + A_extra + 4 m V)", R.C_MILLINGTON)],
    assumptions=["diffuse sound field (absorption spread evenly, no very long or flat room)", "one frequency band "
                 "at a time", "air absorption term 4 m V as in ISO 354"],
    citations=[C_SABINE_CONST, R.C_SABINE_ISO, R.C_ROOM_BIES],
    confidence="high",
    accuracy="+/-10-20 % in real rooms (diffuse-field formulas); Sabine overestimates T when mean alpha > ~0.3",
    constraints=[Constraint("areas and alphas have the same length", lambda v: len(v["areas"]) == len(v["alphas"]),
                            fix="give one absorption coefficient per surface area, in the same order")],
    tags=["reverberation time", "rt60", "t60", "sabine", "eyring", "echo", "room acoustics", "reverb",
          "studio", "absorption area", "sabins"],
    golden=[
        Golden({"volume": "200 m^3", "areas": ["100 m^2", "60 m^2", "40 m^2"], "alphas": [0.1, 0.3, 0.05]},
               {"t60": 1.0733513, "t_sabine": 1.0733513, "absorption_area": 30.0, "surface_area": 200.0,
                "alpha_mean": 0.15, "mean_free_path": 4.0}, rel_tol=1e-6, kind="hand",
               source="hand: A = 10 + 18 + 2 = 30 m^2; c(20 degC) = 343.2368 m/s, K = 55.262/343.2368 = 0.1610027; "
                      "T = 0.1610027*200/30 = 1.0733513 s; 4V/S = 4 m"),
        Golden({"volume": "200 m^3", "areas": ["100 m^2", "60 m^2", "40 m^2"], "alphas": [0.1, 0.3, 0.05],
                "method": "eyring"}, {"t60": 0.9906704}, rel_tol=1e-6, kind="hand",
               source="hand: -200 ln(0.85) = 32.50378; T = 0.1610027*200/32.50378 = 0.9906704 s"),
        Golden({"volume": "200 m^3", "areas": ["100 m^2", "60 m^2", "40 m^2"], "alphas": [0.1, 0.3, 0.05],
                "method": "millington_sette"}, {"t60": 0.9474012}, rel_tol=1e-6, kind="hand",
               source="hand: -(100 ln 0.9 + 60 ln 0.7 + 40 ln 0.95) = 10.53605 + 21.40050 + 2.05173 = 33.98828; "
                      "T = 32.20054/33.98828 = 0.9474012 s"),
        Golden({"volume": "200 m^3", "areas": ["200 m^2"], "alphas": [0.2]}, {"t60": 0.80501346}, rel_tol=1e-6,
               kind="hand",
               source="hand: A = 200*0.2 = 40 m^2; K = 24 ln 10 / 343.2368 = 0.16100269 s/m; T = 0.16100269*200/40 "
                      "= 0.80501346 s (cf. the rounded Sabine constant of Kinsler 4e Ch. 12: 0.161*200/40 = 0.805 s)"),
        Golden({"volume": "200 m^3", "areas": ["100 m^2", "60 m^2", "40 m^2"], "alphas": [0.1, 0.3, 0.05],
                "air_attenuation": "10 dB/km"}, {"t60": 1.0112578}, rel_tol=1e-6, kind="hand",
               source="hand: m = 0.01/4.342945 = 0.00230259 1/m; 4mV = 1.842068 m^2; T = 32.20054/31.842068 = "
                      "1.0112578 s"),
        Golden({"volume": "50 m^3", "areas": ["10 m^2"], "alphas": [1.1], "method": "eyring"},
               raises="RangeError", kind="hand", source="alpha >= 1 with Eyring -> refused (log undefined)"),
    ],
)
def reverberation_time(volume, areas, alphas, extra_absorption, air_attenuation, air_temperature, method):
    k = _sabine_k(air_temperature)
    s = sum(areas)
    a_surf = sum(si * ai for si, ai in zip(areas, alphas))
    a_air = 4.0 * (air_attenuation / 1000.0 / N.TEN_LG_E) * volume
    a_sab = a_surf + extra_absorption + a_air
    if a_sab <= 0:
        raise RangeError("total absorption is zero, so the reverberation time is infinite",
                         fix="give non-zero absorption coefficients")
    a_mean = a_surf / s
    t_sab = k * volume / a_sab
    if method == "sabine":
        t60 = t_sab
    else:
        if (method == "eyring" and a_mean >= 1.0) or (method == "millington_sette" and max(alphas) >= 1.0):
            raise RangeError(f"{method} needs absorption coefficients below 1 (ln(1 - alpha) is undefined at "
                             "alpha >= 1)", fix="use method 'sabine', or cap measured coefficients at 0.99")
        if method == "eyring":
            a_eff = -s * math.log(1.0 - a_mean)
        else:
            a_eff = -sum(si * math.log(1.0 - ai) for si, ai in zip(areas, alphas))
        t60 = k * volume / (a_eff + extra_absorption + a_air)
    w = []
    if method == "sabine" and a_mean > 0.3:
        w.append(f"mean absorption coefficient {a_mean:.2f} > 0.3: Sabine overestimates T; consider method "
                 "'eyring'")
    return {"t60": t60, "t_sabine": t_sab, "absorption_area": a_sab, "surface_area": s, "alpha_mean": a_mean,
            "mean_free_path": 4.0 * volume / s, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="reverberation_time_materials",
    title="Reverberation time per octave band (125 Hz - 4 kHz) from tabulated surface materials",
    description="Sabine and Eyring reverberation times in the six octave bands 125 Hz - 4 kHz for a room whose "
                "surfaces are named materials of table acoustics.absorption_coefficients (e.g. brick, "
                "gypsum_board_on_studs, carpet_heavy_on_concrete, acoustic_tile_suspended) with their areas.",
    inputs=[Input("volume", "m^3", "room volume", gt=0, aliases=("v",)),
            Input("materials", description="list of surface materials (rows of acoustics.absorption_coefficients)",
                  table="acoustics.absorption_coefficients", many=True, min_items=1, max_items=200),
            Input("areas", "m^2", "list of surface areas, one per material", many=True, min_items=1,
                  max_items=200, gt=0),
            Input("extra_absorption", "m^2", "extra absorption area in every band (m^2 sabins)", default=0.0,
                  default_note="0: no objects", min=0),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-20 degC", max="50 degC")],
    outputs=[Output("bands", "Hz", "octave-band mid-frequencies", many=True),
             Output("t_sabine", "s", "Sabine reverberation time per band", many=True),
             Output("t_eyring", "s", "Eyring reverberation time per band", many=True),
             Output("absorption_area", "m^2", "equivalent absorption area per band", many=True)],
    formula=["A_b = sum S_i alpha_i(b) + A_extra", "T_Sabine = K V / A_b,  K = 24 ln 10 / c",
             ("T_Eyring = K V / (-S ln(1 - a_mean(b)) + A_extra)", R.C_EYRING)],
    assumptions=["diffuse field", "generic tabulated coefficients (+/-0.05-0.1 scatter); air absorption neglected "
                 "(adds error at 4 kHz in large rooms)"],
    citations=[C_SABINE_CONST, R.C_ROOM_BIES],
    confidence="medium",
    accuracy="+/-20 % or worse: generic absorption data dominate the uncertainty",
    constraints=[Constraint("materials and areas have the same length",
                            lambda v: len(v["materials"]) == len(v["areas"]),
                            fix="give one area per material, in the same order")],
    tags=["reverberation time per band", "rt60 octave bands", "room materials", "absorption coefficient table",
          "sabine", "eyring", "brick", "drywall", "carpet"],
    golden=[
        Golden({"volume": "100 m^3", "materials": ["carpet_heavy_on_concrete", "acoustic_tile_suspended",
                                                   "gypsum_board_on_studs"],
                "areas": ["20 m^2", "20 m^2", "60 m^2"]},
               {"bands": [125, 250, 500, 1000, 2000, 4000],
                "absorption_area": [28.4, 21.2, 18.0, 24.4, 30.2, 28.0],
                "t_sabine": [0.5669109, 0.7594467, 0.8944594, 0.6598471, 0.5331215, 0.5750096],
                "t_eyring": [0.4819356, 0.6757517, 0.8112972, 0.5755977, 0.4478067, 0.4901087]},
               rel_tol=1e-6, kind="hand",
               source="hand with Hall 2e Table 15.1 coefficients: A(125) = 20*0.02 + 20*0.5 + 60*0.3 = 28.4 m^2, "
                      "A(500) = 3 + 12 + 3 = 18 m^2, ...; T = 0.1610027*100/A: 0.5669109 s at 125 Hz, 0.8944594 s "
                      "at 500 Hz; Eyring 16.10027/(-100 ln(1 - A/100))"),
        Golden({"volume": "60 m^3", "materials": ["brick"], "areas": ["100 m^2"]},
               {"absorption_area": [3.0, 3.0, 3.0, 4.0, 5.0, 7.0],
                "t_sabine": [3.2200539, 3.2200539, 3.2200539, 2.4150404, 1.9320323, 1.3800231]}, rel_tol=1e-6,
               kind="hand",
               source="hand: brick 0.03/0.03/0.03/0.04/0.05/0.07 -> A = 3,3,3,4,5,7 m^2; T = 0.1610027*60/A = "
                      "3.2200539, 2.4150404, 1.9320323, 1.3800231 s"),
        Golden({"volume": "60 m^3", "materials": ["mystery_foam"], "areas": ["10 m^2"]}, raises="InputError",
               kind="hand", source="unknown material -> refused with the list of table rows"),
    ],
)
def reverberation_time_materials(volume, materials, areas, extra_absorption, air_temperature):
    tbl = get_table("acoustics.absorption_coefficients")
    k = _sabine_k(air_temperature)
    s = sum(areas)
    rows = [tbl.row({"material": m}) for m in materials]
    t_s, t_e, a_b = [], [], []
    for b in BANDS6:
        a_surf = sum(si * r[f"a{b}"] for si, r in zip(areas, rows))
        a_tot = a_surf + extra_absorption
        a_mean = a_surf / s
        t_s.append(k * volume / a_tot)
        t_e.append(k * volume / (-s * math.log(1.0 - a_mean) + extra_absorption))
        a_b.append(a_tot)
    return {"bands": [float(b) for b in BANDS6], "t_sabine": t_s, "t_eyring": t_e, "absorption_area": a_b}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="absorption_for_target_reverb",
    title="Absorption to add to reach a target reverberation time (and absorber area needed)",
    description="Extra equivalent absorption area needed to bring a room from its present reverberation time (or "
                "present absorption) down to a target T60 by Sabine's formula, and the area of an absorber with "
                "coefficient alpha that provides it (e.g. acoustic panels with alpha = 0.8).",
    inputs=[Input("volume", "m^3", "room volume", gt=0, aliases=("v",)),
            Input("target_t60", "s", "target reverberation time", gt=0, max=20),
            Input("current_t60", "s", "present measured / estimated reverberation time", optional=True, gt=0,
                  max=30),
            Input("current_absorption", "m^2", "present total absorption area (m^2 sabins)", optional=True, gt=0),
            Input("absorber_alpha", "1", "absorption coefficient of the treatment to be added", default=1.0,
                  default_note="1.0: result expressed as perfectly absorbing area (open-window m^2)", gt=0,
                  max=1.2),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-20 degC", max="50 degC")],
    outputs=[Output("added_absorption", "m^2", "equivalent absorption area to add"),
             Output("absorber_area", "m^2", "area of absorber with the given alpha"),
             Output("current_absorption", "m^2", "present absorption area"),
             Output("target_absorption", "m^2", "total absorption area for the target T60")],
    formula=["A = K V / T  (K = 24 ln 10 / c = 0.161 s/m at 20 degC)", "A_add = K V / T_target - A_now",
             "S_absorber = A_add / alpha_absorber"],
    assumptions=["Sabine diffuse-field model", "the new absorber replaces negligible existing absorption (it covers "
                 "hard surfaces)", "one band at a time (repeat for each octave)"],
    citations=[C_SABINE_CONST, R.C_ROOM_BIES],
    confidence="high",
    accuracy="Sabine model: +/-10-20 %",
    constraints=[Constraint.exactly(1, ["current_t60", "current_absorption"])],
    tags=["acoustic treatment", "how many panels", "how many acoustic panels", "how many panels do i need", "panels needed", "absorption needed",
          "target reverberation", "rt60 target", "acoustic panels area", "studio treatment", "acoustic foam needed"],
    golden=[
        Golden({"volume": "200 m^3", "target_t60": "0.6 s", "current_t60": "1.2 s", "absorber_alpha": 0.8},
               {"added_absorption": 26.833782, "absorber_area": 33.542228, "current_absorption": 26.833782,
                "target_absorption": 53.667564}, rel_tol=1e-6, kind="hand",
               source="hand: K V = 0.1610027*200 = 32.20054; A_now = 32.20054/1.2 = 26.833782; A_target = "
                      "53.667564; add 26.833782 m^2; /0.8 = 33.542228 m^2"),
        Golden({"volume": "200 m^3", "target_t60": "0.8 s", "current_absorption": "30 m^2"},
               {"added_absorption": 10.250673, "absorber_area": 10.250673}, rel_tol=1e-6, kind="hand",
               source="hand: A_target = 32.20054/0.8 = 40.250673; add 40.250673 - 30 = 10.250673 m^2"),
        Golden({"volume": "200 m^3", "target_t60": "1.5 s", "current_t60": "1.2 s"}, raises="RangeError",
               kind="hand", source="target longer than current -> no absorption to add -> refused"),
    ],
)
def absorption_for_target_reverb(volume, target_t60, current_t60, current_absorption, absorber_alpha,
                                 air_temperature):
    kv = _sabine_k(air_temperature) * volume
    a_now = current_absorption if current_absorption is not None else kv / current_t60
    a_tgt = kv / target_t60
    add = a_tgt - a_now
    if add <= 0:
        raise RangeError(f"the room already reaches T60 <= {target_t60:g} s (absorption {a_now:.3g} m^2 >= "
                         f"{a_tgt:.3g} m^2 needed)", fix="no absorption needs to be added; to LENGTHEN reverberation "
                                                         "remove absorption instead")
    return {"added_absorption": add, "absorber_area": add / absorber_alpha, "current_absorption": a_now,
            "target_absorption": a_tgt}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="room_spl_direct_reverberant",
    title="SPL in a room from sound power: direct + reverberant field, room constant, critical dist.",
    description="Steady sound pressure level at distance r from a source of sound power level Lw in a room "
                "(Hopkins-Stryker room equation): Lp = Lw + 10 lg(Q/(4 pi r^2) + 4/R), with room constant "
                "R = S a / (1 - a). Give the room constant directly, or the total surface area and mean "
                "absorption coefficient. Also gives the direct and reverberant parts and the critical distance.",
    inputs=[Input("lw", "dB", "sound power level of the source re 1 pW", min=-30, max=210,
                  aliases=("sound_power_level",)),
            Input("distance", "m", "distance from the source", gt=0, aliases=("r",)),
            Input("placement", description="where the source sits (sets Q)", choices=PLACEMENTS),
            Input("room_constant", "m^2", "room constant R = S a / (1 - a)", optional=True, gt=0),
            Input("surface_area", "m^2", "total room surface area S", optional=True, gt=0),
            Input("alpha_mean", "1", "mean absorption coefficient of the room surfaces", optional=True, gt=0,
                  lt=1)],
    outputs=[Output("lp", "dBSPL", "total SPL (direct + reverberant)"),
             Output("lp_direct", "dBSPL", "direct-field SPL"),
             Output("lp_reverberant", "dBSPL", "reverberant-field SPL"),
             Output("room_constant", "m^2", "room constant R"),
             Output("critical_distance", "m", "distance where direct = reverberant: sqrt(Q R / (16 pi))")],
    formula=["R = S a / (1 - a)", "Lp = Lw + 10 lg(Q/(4 pi r^2) + 4/R)", "r_c = sqrt(Q R / (16 pi)) = 0.141 "
             "sqrt(Q R)"],
    assumptions=["diffuse reverberant field", "Lp = intensity level (rho c ~ 400 rayl)", "source far from the "
                 "receiver compared with its size"],
    citations=[cite(R.KINSLER4, "Ch. 12 (steady-state sound in a room: room constant R, direct and reverberant "
                                "fields)"), R.C_ROOM_BIES, C_PLACEMENT],
    confidence="high",
    accuracy="+/-2-3 dB in real rooms (diffuse-field theory)",
    constraints=[Constraint("give room_constant, or surface_area and alpha_mean",
                            lambda v: (v["room_constant"] is not None and v["surface_area"] is None
                                       and v["alpha_mean"] is None)
                            or (v["room_constant"] is None and v["surface_area"] is not None
                                and v["alpha_mean"] is not None),
                            fix="pass either room_constant, or both surface_area and alpha_mean")],
    tags=["room constant", "critical distance", "reverberant field", "direct field", "spl in a room",
          "hopkins stryker", "machine noise in room", "workshop noise"],
    golden=[
        Golden({"lw": "90 dB", "distance": "2 m", "placement": "hemispherical", "surface_area": "200 m^2",
                "alpha_mean": 0.2},
               {"lp": 80.784160, "lp_direct": 75.997601, "lp_reverberant": 79.030900, "room_constant": 50.0,
                "critical_distance": 1.4104740}, rel_tol=1e-6, kind="hand",
               source="hand: R = 200*0.2/0.8 = 50 m^2; Q/(4 pi r^2) = 2/50.26548 = 0.0397887; 4/R = 0.08; "
                      "Lp = 90 + 10 lg 0.1197887 = 80.784160 dB; direct 90 - 14.002399 = 75.997601; reverberant "
                      "90 - 10.969100 = 79.030900; r_c = sqrt(100/50.26548) = 1.4104740 m"),
        Golden({"lw": "90 dB", "distance": "2 m", "placement": "hemispherical", "room_constant": "50 m^2"},
               {"lp": 80.784160}, rel_tol=1e-6, kind="hand", source="hand: same room via R = 50 m^2 directly: Lp = 90 + 10 lg(0.0397887 + 0.08) = 80.784160 dB"),
        Golden({"lw": "90 dB", "distance": "2 m", "placement": "hemispherical", "room_constant": "50 m^2",
                "alpha_mean": 0.2}, raises="InputError", kind="hand", source="R and alpha both given -> refused"),
    ],
)
def room_spl_direct_reverberant(lw, distance, placement, room_constant, surface_area, alpha_mean):
    q = Q_OF[placement]
    rc = room_constant if room_constant is not None else surface_area * alpha_mean / (1.0 - alpha_mean)
    d = q / (4.0 * math.pi * distance * distance)
    rv = 4.0 / rc
    return {"lp": lw + 10.0 * math.log10(d + rv), "lp_direct": lw + 10.0 * math.log10(d),
            "lp_reverberant": lw + 10.0 * math.log10(rv), "room_constant": rc,
            "critical_distance": math.sqrt(q * rc / (16.0 * math.pi))}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="absorption_noise_reduction",
    title="Reverberant noise reduction from adding absorption: 10 lg(A2/A1) or 10 lg(T1/T2)",
    description="Drop of the reverberant sound level in a room when its absorption is increased from A1 to A2 "
                "(or its reverberation time shortened from T1 to T2): dL = 10 lg(A2/A1) = 10 lg(T1/T2). Give "
                "either both absorption areas or both reverberation times.",
    inputs=[Input("absorption_before", "m^2", "absorption area before treatment", optional=True, gt=0),
            Input("absorption_after", "m^2", "absorption area after treatment", optional=True, gt=0),
            Input("t60_before", "s", "reverberation time before treatment", optional=True, gt=0),
            Input("t60_after", "s", "reverberation time after treatment", optional=True, gt=0)],
    outputs=[Output("reduction", "dB", "reduction of the reverberant-field level (positive = quieter)")],
    formula=["dL = 10 lg(A2 / A1) = 10 lg(T1 / T2)"],
    assumptions=["reverberant field dominates at the receiver (beyond the critical distance)", "same source power",
                 "Sabine proportionality A ~ V/T"],
    citations=[R.C_ROOM_BIES, cite(R.KINSLER4, "Ch. 12 (reverberant level inversely proportional to the room "
                                               "constant / absorption)")],
    confidence="high",
    constraints=[Constraint("give both absorption areas or both reverberation times",
                            lambda v: (v["absorption_before"] is not None and v["absorption_after"] is not None
                                       and v["t60_before"] is None and v["t60_after"] is None)
                            or (v["t60_before"] is not None and v["t60_after"] is not None
                                and v["absorption_before"] is None and v["absorption_after"] is None),
                            fix="pass absorption_before and absorption_after, or t60_before and t60_after")],
    tags=["noise reduction", "absorption treatment", "reverberant level reduction", "how much quieter",
          "acoustic panels effect"],
    golden=[
        Golden({"absorption_before": "20 m^2", "absorption_after": "60 m^2"}, {"reduction": 4.7712125},
               rel_tol=1e-6, kind="hand", source="hand: 10 lg(60/20) = 10 lg 3 = 4.7712125 dB"),
        Golden({"t60_before": "2 s", "t60_after": "0.5 s"}, {"reduction": 6.0205999}, rel_tol=1e-6, kind="hand",
               source="hand: 10 lg(2/0.5) = 10 lg 4 = 6.0205999 dB"),
        Golden({"absorption_before": "20 m^2", "t60_after": "0.5 s"}, raises="InputError", kind="hand",
               source="mixed pair -> refused"),
    ],
)
def absorption_noise_reduction(absorption_before, absorption_after, t60_before, t60_after):
    if absorption_before is not None:
        r = 10.0 * math.log10(absorption_after / absorption_before)
    else:
        r = 10.0 * math.log10(t60_before / t60_after)
    w = ["negative result: the change makes the room LOUDER (less absorption)"] if r < 0 else []
    return {"reduction": r, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="room_modes",
    title="Room modes (axial, tangential, oblique) of a rectangular room up to a frequency",
    description="Natural frequencies of a rigid-walled rectangular room f = (c/2) sqrt((nx/Lx)^2 + (ny/Ly)^2 + "
                "(nz/Lz)^2), listed in ascending order up to f_max with their (nx, ny, nz) indices and type, and "
                "the counts of axial, tangential and oblique modes. Useful for small studios and listening rooms.",
    inputs=[Input("length", "m", "room length Lx", gt=0, max=100, aliases=("lx",)),
            Input("width", "m", "room width Ly", gt=0, max=100, aliases=("ly",)),
            Input("height", "m", "room height Lz", gt=0, max=100, aliases=("lz",)),
            Input("f_max", "Hz", "highest frequency to list", gt=0, max=1000,
                  range_note="above the Schroeder frequency modes overlap and a list is not useful"),
            Input("air_temperature", "K", "air temperature", default=293.15, default_note=TEMP_NOTE,
                  min="-20 degC", max="50 degC"),
            Input("sound_speed", "m/s", "speed of sound (overrides air_temperature)", optional=True, gt=0,
                  max=2000)],
    outputs=[Output("frequencies", "Hz", "mode frequencies in ascending order", many=True),
             Output("modes", "text", "mode labels 'nx,ny,nz type'", many=True),
             Output("axial_count", "1", "number of axial modes listed", integer=True),
             Output("tangential_count", "1", "number of tangential modes listed", integer=True),
             Output("oblique_count", "1", "number of oblique modes listed", integer=True),
             Output("lowest", "Hz", "lowest mode frequency")],
    formula=["f(nx,ny,nz) = (c/2) sqrt((nx/Lx)^2 + (ny/Ly)^2 + (nz/Lz)^2)",
             "axial: one index non-zero; tangential: two; oblique: three"],
    assumptions=["rigid walls, rectangular room, no furniture", "c from ideal-gas air at the given temperature "
                 "unless sound_speed is given", "at most 500 modes are listed"],
    citations=[R.C_KINSLER_MODES, R.C_KUTTRUFF_MODES],
    confidence="high",
    tags=["room modes", "standing waves", "eigenmodes", "axial modes", "bass buildup", "studio", "listening room",
          "room resonance"],
    golden=[
        Golden({"length": "5 m", "width": "4 m", "height": "3 m", "f_max": "60 Hz"},
               {"frequencies": [34.323676, 42.904595, 54.944690, 57.206126],
                "modes": ["1,0,0 axial", "0,1,0 axial", "1,1,0 tangential", "0,0,1 axial"],
                "axial_count": 3, "tangential_count": 1, "oblique_count": 0, "lowest": 34.323676}, rel_tol=1e-6,
               kind="hand",
               source="hand: c(20 degC) = 343.2368 m/s; c/2 = 171.6184; /5 = 34.323676; /4 = 42.904595; "
                      "sqrt(1/25+1/16) = 0.320156 -> 54.944690; /3 = 57.206126; next (2,0,0) = 68.65 Hz > 60"),
        Golden({"length": "5 m", "width": "4 m", "height": "3 m", "f_max": "58 Hz", "sound_speed": "343 m/s"},
               {"frequencies": [34.3, 42.875, 54.906790, 57.166667]}, rel_tol=1e-6, kind="hand",
               source="hand: c/2 = 171.5; 171.5/5 = 34.3; /4 = 42.875; *0.3201562 = 54.906790; /3 = 57.166667"),
        Golden({"length": "5 m", "width": "4 m", "height": "3 m", "f_max": "20 Hz"}, raises="RangeError",
               kind="hand", source="no mode below 20 Hz in this room -> refused with the lowest mode"),
    ],
)
def room_modes(length, width, height, f_max, air_temperature, sound_speed):
    c = sound_speed if sound_speed is not None else N.c_air(air_temperature)
    h = c / 2.0
    out = []
    nx_max = int(f_max / (h / length)) + 1
    ny_max = int(f_max / (h / width)) + 1
    nz_max = int(f_max / (h / height)) + 1
    if (nx_max + 1) * (ny_max + 1) * (nz_max + 1) > 2_000_000:
        raise RangeError(f"f_max = {f_max:g} Hz is far above the modal region of this room (millions of modes)",
                         fix="lower f_max (use acoustics.schroeder_frequency; above it modes overlap and a list is "
                             "not meaningful)")
    for nx in range(nx_max + 1):
        for ny in range(ny_max + 1):
            for nz in range(nz_max + 1):
                if nx == ny == nz == 0:
                    continue
                f = h * math.sqrt((nx / length) ** 2 + (ny / width) ** 2 + (nz / height) ** 2)
                if f <= f_max * (1 + 1e-12):
                    k = (nx > 0) + (ny > 0) + (nz > 0)
                    out.append((f, nx, ny, nz, {1: "axial", 2: "tangential", 3: "oblique"}[k]))
    if not out:
        low = h / max(length, width, height)
        raise RangeError(f"no room mode at or below {f_max:g} Hz; the lowest mode is {low:.4g} Hz",
                         fix=f"raise f_max above {low:.4g} Hz")
    out.sort()
    w = []
    if len(out) > 500:
        w.append(f"{len(out)} modes found; only the lowest 500 are listed (lower f_max)")
        out = out[:500]
    types = [o[4] for o in out]
    return {"frequencies": [o[0] for o in out], "modes": [f"{o[1]},{o[2]},{o[3]} {o[4]}" for o in out],
            "axial_count": types.count("axial"), "tangential_count": types.count("tangential"),
            "oblique_count": types.count("oblique"), "lowest": out[0][0], "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="schroeder_frequency",
    title="Schroeder frequency of a room (modal / diffuse transition): f_s = 2000 sqrt(T/V)",
    description="Frequency above which room modes overlap enough for statistical (diffuse-field) room acoustics "
                "to apply: f_s = 2000 sqrt(T60 / V) with T60 in s and V in m^3. Below it, treat the room by its "
                "individual modes.",
    inputs=[Input("t60", "s", "reverberation time", gt=0, max=30),
            Input("volume", "m^3", "room volume", gt=0, aliases=("v",))],
    outputs=[Output("f_schroeder", "Hz", "Schroeder frequency")],
    formula=["f_s = 2000 sqrt(T60 / V)  (T60 in s, V in m^3)"],
    assumptions=["about three modes per mode bandwidth at f_s (Schroeder's criterion)"],
    citations=[cite(R.SCHROEDER1962, "large-room frequency criterion"), R.C_KUTTRUFF_MODES],
    confidence="high",
    tags=["schroeder frequency", "modal region", "small room acoustics", "transition frequency", "bass"],
    golden=[
        Golden({"t60": "0.5 s", "volume": "100 m^3"}, {"f_schroeder": 141.42136}, rel_tol=1e-6, kind="hand",
               source="hand: 2000 sqrt(0.5/100) = 2000*0.0707107 = 141.42136 Hz"),
        Golden({"t60": "1 s", "volume": "50 m^3"}, {"f_schroeder": 282.84271}, rel_tol=1e-6, kind="hand",
               source="hand: 2000 sqrt(0.02) = 282.84271 Hz"),
    ],
)
def schroeder_frequency(t60, volume):
    return {"f_schroeder": 2000.0 * math.sqrt(t60 / volume)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="noise_reduction_coefficient",
    title="Noise Reduction Coefficient NRC from the 250-2000 Hz absorption coefficients (ASTM C423)",
    description="NRC = average of the absorption coefficients at 250, 500, 1000 and 2000 Hz rounded to the "
                "nearest multiple of 0.05 (ASTM C423). A single-number absorber rating for speech-range noise.",
    inputs=[Input("alpha_250", "1", "absorption coefficient at 250 Hz", min=0, max=1.5),
            Input("alpha_500", "1", "absorption coefficient at 500 Hz", min=0, max=1.5),
            Input("alpha_1000", "1", "absorption coefficient at 1000 Hz", min=0, max=1.5),
            Input("alpha_2000", "1", "absorption coefficient at 2000 Hz", min=0, max=1.5)],
    outputs=[Output("nrc", "1", "noise reduction coefficient (rounded to 0.05)"),
             Output("mean", "1", "unrounded average of the four coefficients")],
    formula=["NRC = round_0.05((a250 + a500 + a1000 + a2000) / 4)"],
    assumptions=["coefficients measured per ASTM C423 (reverberation room) for the same mounting"],
    citations=[cite(R.ASTM_C423, "definition of noise reduction coefficient NRC (average of 250, 500, 1000, 2000 "
                                 "Hz values, rounded to the nearest 0.05)")],
    confidence="high",
    tags=["nrc", "noise reduction coefficient", "absorption rating", "acoustic panel rating", "astm c423"],
    golden=[
        Golden({"alpha_250": 0.3, "alpha_500": 0.5, "alpha_1000": 0.7, "alpha_2000": 0.7}, {"nrc": 0.55,
                                                                                            "mean": 0.55},
               rel_tol=1e-9, kind="hand", source="hand: (0.3+0.5+0.7+0.7)/4 = 0.55 -> NRC 0.55"),
        Golden({"alpha_250": 0.22, "alpha_500": 0.47, "alpha_1000": 0.71, "alpha_2000": 0.85},
               {"nrc": 0.55, "mean": 0.5625}, rel_tol=1e-9, kind="hand",
               source="hand: mean 2.25/4 = 0.5625 -> nearest 0.05 = 0.55"),
        Golden({"alpha_250": 0.2, "alpha_500": 0.5, "alpha_1000": 0.7, "alpha_2000": 0.9}, {"nrc": 0.6},
               rel_tol=1e-9, kind="hand", source="hand: mean = (0.2+0.5+0.7+0.9)/4 = 0.575, halfway between 0.55 and 0.60; rounded up to 0.60"),
    ],
)
def noise_reduction_coefficient(alpha_250, alpha_500, alpha_1000, alpha_2000):
    m = (alpha_250 + alpha_500 + alpha_1000 + alpha_2000) / 4.0
    return {"nrc": _round_to(m, "0.05"), "mean": m}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sound_absorption_average",
    title="Sound Absorption Average SAA from 12 one-third-octave coefficients 200-2500 Hz (ASTM C423)",
    description="SAA = average of the absorption coefficients in the 12 one-third-octave bands 200, 250, 315, "
                "400, 500, 630, 800, 1000, 1250, 1600, 2000 and 2500 Hz, rounded to the nearest 0.01 (ASTM C423).",
    inputs=[Input("alphas", "1", "the 12 coefficients, 200 Hz to 2500 Hz in order", many=True, min_items=12,
                  max_items=12, min=0, max=1.5)],
    outputs=[Output("saa", "1", "sound absorption average (rounded to 0.01)"),
             Output("mean", "1", "unrounded average")],
    formula=["SAA = round_0.01((1/12) sum a_i,  i = 200 ... 2500 Hz)"],
    assumptions=["coefficients measured per ASTM C423"],
    citations=[cite(R.ASTM_C423, "definition of sound absorption average SAA (12 one-third-octave bands 200 - 2500 "
                                 "Hz, rounded to the nearest 0.01)")],
    confidence="high",
    tags=["saa", "sound absorption average", "astm c423", "absorption rating"],
    golden=[
        Golden({"alphas": [0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85]},
               {"saa": 0.58, "mean": 0.575}, rel_tol=1e-9, kind="hand",
               source="hand: sum = 6.9; 6.9/12 = 0.575 -> 0.58 (half rounded up)"),
        Golden({"alphas": [0.1] * 6 + [0.2] * 6}, {"saa": 0.15}, rel_tol=1e-9, kind="hand",
               source="hand: (0.6 + 1.2)/12 = 0.15"),
        Golden({"alphas": [0.5] * 11}, raises="InputError", kind="hand", source="11 values -> refused"),
    ],
)
def sound_absorption_average(alphas):
    m = sum(alphas) / 12.0
    return {"saa": _round_to(m, "0.01"), "mean": m}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="material_absorption",
    title="Absorption coefficients of a common building surface (125 Hz - 4 kHz) and its NRC",
    description="Looks up the generic octave-band absorption coefficients of a surface material in table "
                "acoustics.absorption_coefficients (brick, poured concrete, gypsum board, plywood, carpet, glass, "
                "drapery, acoustic tile, seating, ...) and computes its NRC from the 250-2000 Hz values.",
    inputs=[Input("material", description="surface material (row of acoustics.absorption_coefficients)",
                  table="acoustics.absorption_coefficients")],
    outputs=[Output("alpha_125", "1", "absorption coefficient 125 Hz"),
             Output("alpha_250", "1", "absorption coefficient 250 Hz"),
             Output("alpha_500", "1", "absorption coefficient 500 Hz"),
             Output("alpha_1000", "1", "absorption coefficient 1 kHz"),
             Output("alpha_2000", "1", "absorption coefficient 2 kHz"),
             Output("alpha_4000", "1", "absorption coefficient 4 kHz"),
             Output("nrc", "1", "NRC computed from the tabulated 250-2000 Hz values (rounded to 0.05)")],
    formula=["alpha(band) = table(acoustics.absorption_coefficients, material)",
             "NRC = round_0.05(mean(a250, a500, a1000, a2000))"],
    assumptions=["generic textbook values; actual products and mountings differ", "NRC here is derived from the "
                 "octave values, not a tested rating"],
    citations=[cite("D. E. Hall, Musical Acoustics, 2nd ed., Brooks/Cole (1991)", "Table 15.1 (via HyperPhysics "
                    "reproduction)", url="https://hyperphysics.gsu.edu/hbase/Acoustic/revmod.html"),
               cite(R.ASTM_C423, "NRC definition")],
    confidence="medium",
    tags=["absorption coefficient", "sound absorption", "material absorption", "brick", "concrete", "drywall",
          "gypsum", "carpet", "glass", "curtains", "acoustic tile", "nrc"],
    golden=[
        Golden({"material": "brick"}, {"alpha_125": 0.03, "alpha_1000": 0.04, "alpha_4000": 0.07, "nrc": 0.05},
               rel_tol=1e-9, kind="published",
               source="Hall 2e Table 15.1 (HyperPhysics): brick 0.03/0.03/0.03/0.04/0.05/0.07; NRC = "
                      "round_0.05(0.0375) = 0.05"),
        Golden({"material": "carpet_heavy_on_felt"}, {"alpha_500": 0.4, "nrc": 0.45}, rel_tol=1e-9,
               kind="published",
               source="Hall 2e Table 15.1 (HyperPhysics): heavy carpet on felt 0.1/0.3/0.4/0.5/0.6/0.7; NRC = "
                      "(0.3+0.4+0.5+0.6)/4 = 0.45"),
        Golden({"material": "Gypsum board on studs"}, {"alpha_125": 0.3, "nrc": 0.05}, rel_tol=1e-9,
               kind="published",
               source="Hall 2e Table 15.1 (HyperPhysics): gypsum wallboard 0.3/0.1/0.05/0.04/0.07/0.1; NRC = "
                      "round(0.065) = 0.05"),
    ],
)
def material_absorption(material):
    r = get_table("acoustics.absorption_coefficients").row({"material": material})
    out = {f"alpha_{b}": float(r[f"a{b}"]) for b in BANDS6}
    out["nrc"] = _round_to((r["a250"] + r["a500"] + r["a1000"] + r["a2000"]) / 4.0, "0.05")
    return out
