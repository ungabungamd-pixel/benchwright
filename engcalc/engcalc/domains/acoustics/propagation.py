"""Sound propagation: geometric spreading, sound power <-> SPL in a free field, sound power from an enveloping
surface, ISO 9613-1 atmospheric absorption, barrier (screen) attenuation."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, InputError, Output, RangeError, calculator, cite

from . import _num as N
from . import _refs as R

LEVEL_RANGE = dict(min=-100, max=250, range_note="sound levels in air lie between about -20 dB and 200 dB")
PLACEMENTS = {
    "free_field": "Q = 1: source far from all reflecting surfaces (radiates into a full sphere)",
    "hemispherical": "Q = 2: source on a hard floor or the ground (half space)",
    "quarter": "Q = 4: source at the junction of floor and one wall (quarter space)",
    "eighth": "Q = 8: source in a corner of floor and two walls (eighth space)",
}
Q_OF = {"free_field": 1.0, "hemispherical": 2.0, "quarter": 4.0, "eighth": 8.0}
C_PLACEMENT = cite(R.BIES4, "Ch. 5 (directivity factor Q of a simple source near reflecting planes: 1, 2, 4, 8) "
                            "and Ch. 7 (Q in the room equation)")
TEMP_DEFAULT_NOTE = "20 degC: typical room / outdoor reference condition"


def _air_c(temperature):
    return N.c_air(temperature)


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="distance_attenuation",
    title="Sound level change with distance (inverse square law; point -6 dB, line -3 dB per 2x)",
    description="Level at a new distance from a level measured at a reference distance, for a point source "
                "(spherical spreading, -6 dB per doubling of distance) or a long line source such as a busy road "
                "or pipe (cylindrical spreading, -3 dB per doubling). Free field, no air absorption.",
    inputs=[Input("level_1", "dB", "level at the reference distance r1 (SPL or dBA as plain dB)", **LEVEL_RANGE,
                  aliases=("l1", "level")),
            Input("distance_1", "m", "reference distance r1", gt=0, aliases=("r1",)),
            Input("distance_2", "m", "new distance r2", gt=0, aliases=("r2",)),
            Input("source_type", description="geometry of the source",
                  choices={"point": "compact source, spherical spreading (20 lg)",
                           "line": "long incoherent line source, cylindrical spreading (10 lg)"})],
    outputs=[Output("level_2", "dB", "level at distance r2"),
             Output("change", "dB", "level change L2 - L1 (negative when moving away)")],
    formula=["point: L2 = L1 - 20 lg(r2/r1)", "line: L2 = L1 - 10 lg(r2/r1)"],
    assumptions=["free field, no reflections, no air absorption or ground effect", "both distances in the far field "
                 "of the source (r much larger than the source size)", "line source much longer than the "
                 "distances"],
    citations=[cite(R.BIES4, "Ch. 5 (geometrical spreading of point and line sources)"),
               cite(R.KINSLER4, "Ch. 7 (spherical waves: p proportional to 1/r)")],
    confidence="high",
    tags=["inverse square law", "distance attenuation", "6 db per doubling", "noise at distance", "spreading",
          "line source", "road noise distance"],
    golden=[
        Golden({"level_1": "80 dB", "distance_1": "1 m", "distance_2": "10 m", "source_type": "point"},
               {"level_2": 60.0, "change": -20.0}, rel_tol=1e-12, kind="hand",
               source="hand: 80 - 20 lg 10 = 60 dB"),
        Golden({"level_1": "85 dB", "distance_1": "7 m", "distance_2": "15 m", "source_type": "point"},
               {"level_2": 78.38014}, rel_tol=1e-6, kind="hand",
               source="hand: 85 - 20 lg(15/7) = 85 - 6.61986 = 78.38014 dB"),
        Golden({"level_1": "70 dB", "distance_1": "10 m", "distance_2": "40 m", "source_type": "line"},
               {"level_2": 63.97940, "change": -6.02060}, rel_tol=1e-6, kind="hand",
               source="hand: 70 - 10 lg 4 = 63.97940 dB"),
    ],
)
def distance_attenuation(level_1, distance_1, distance_2, source_type):
    k = 20.0 if source_type == "point" else 10.0
    ch = -k * math.log10(distance_2 / distance_1)
    return {"level_2": level_1 + ch, "change": ch}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="spl_from_sound_power",
    title="SPL at a distance from sound power level Lw (free field, directivity Q, air absorption)",
    description="Free-field sound pressure level of a source of sound power level Lw at distance r: "
                "Lp = Lw + 10 lg(Q / (4 pi r^2)) - alpha r, with directivity factor Q set by the placement "
                "(free field, on the floor, at a wall-floor edge, in a corner) and optional atmospheric "
                "attenuation alpha (dB/km, from acoustics.atmospheric_absorption).",
    inputs=[Input("lw", "dB", "sound power level of the source re 1 pW (A-weighted Lw as plain dB)", min=-30,
                  max=210, aliases=("sound_power_level",)),
            Input("distance", "m", "distance from the acoustic centre of the source", gt=0, max=1e5,
                  aliases=("r",)),
            Input("placement", description="where the source sits (sets the directivity factor Q)",
                  choices=PLACEMENTS),
            Input("air_attenuation", "dB/km", "atmospheric attenuation coefficient alpha (0 to ignore)",
                  default=0.0, default_note="0 = air absorption ignored (adequate below ~100 m and ~2 kHz)",
                  min=0, max=1000)],
    outputs=[Output("lp", "dBSPL", "sound pressure level at the distance"),
             Output("q", "1", "directivity factor used"),
             Output("directivity_index", "dB", "directivity index DI = 10 lg Q"),
             Output("air_loss", "dB", "atmospheric absorption over the distance")],
    formula=["Lp = Lw + 10 lg(Q / (4 pi r^2)) - alpha r", "DI = 10 lg Q",
             "free field: Lp = Lw - 20 lg r - 10.99 dB (r in m)"],
    assumptions=["far field of a compact source", "Lp taken equal to the intensity level (rho c = 400 rayl; the "
                 "exact correction 10 lg(rho c / 400) is +0.14 dB at 20 degC)", "reflecting planes are hard and "
                 "large; no barrier or ground-attenuation terms"],
    citations=[C_PLACEMENT, cite(R.ISO9613_2, "Sec. 7.1 (geometrical divergence A_div = 20 lg(d/d0) + 11 dB) and "
                                              "Sec. 7.2 (atmospheric absorption A_atm = alpha d / 1000)")],
    confidence="high",
    accuracy="+/-1 dB for the idealized geometry; real ground and directivity add larger uncertainty",
    tags=["sound power to spl", "lw to lp", "noise at distance", "directivity factor", "hemispherical radiation",
          "machine noise outdoors", "heat pump noise", "ac unit noise"],
    golden=[
        Golden({"lw": "100 dB", "distance": "10 m", "placement": "free_field"},
               {"lp": 69.00790, "q": 1.0, "directivity_index": 0.0}, rel_tol=1e-6, kind="hand",
               source="hand: 100 + 10 lg(1/(4 pi 100)) = 100 - 30.99210 = 69.00790 dB (the familiar "
                      "Lp = Lw - 20 lg r - 11)"),
        Golden({"lw": "100 dB", "distance": "10 m", "placement": "hemispherical"}, {"lp": 72.01820},
               rel_tol=1e-6, kind="hand", source="hand: 69.00790 + 10 lg 2 = 72.01820 dB"),
        Golden({"lw": "100 dB", "distance": "1 km", "placement": "hemispherical", "air_attenuation": "5 dB/km"},
               {"lp": 27.01820, "air_loss": 5.0}, rel_tol=1e-6, kind="hand",
               source="hand: 100 + 10 lg(2/(4 pi 1e6)) - 5 = 100 - 67.98180 - 5 = 27.01820 dB"),
        Golden({"lw": "90 dB", "distance": "3 m", "placement": "quarter"}, {"lp": 75.48608}, rel_tol=1e-6,
               kind="hand", source="hand: 90 + 10 lg(4/(4 pi 9)) = 90 - 14.51392 = 75.48608 dB"),
    ],
)
def spl_from_sound_power(lw, distance, placement, air_attenuation):
    q = Q_OF[placement]
    loss = air_attenuation * distance / 1000.0
    return {"lp": lw + 10.0 * math.log10(q / (4.0 * math.pi * distance * distance)) - loss, "q": q,
            "directivity_index": 10.0 * math.log10(q), "air_loss": loss}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="sound_power_from_spl",
    title="Sound power level Lw from SPL measured over an enveloping surface (ISO 3744 method)",
    description="Sound power level of a source from sound pressure levels measured at several points on a "
                "measurement surface that encloses it: Lw = Lp_mean - K1 - K2 + 10 lg(S / 1 m^2). The surface "
                "is a hemisphere of radius r over a reflecting floor, a full sphere, or any surface of known area.",
    inputs=[Input("levels", "dBSPL", "list of SPLs measured at the microphone positions", many=True,
                  min_items=1, max_items=200, min=-20, max=194),
            Input("surface", description="measurement surface shape",
                  choices={"hemisphere": "hemisphere of the given radius over a reflecting plane (S = 2 pi r^2)",
                           "sphere": "full sphere of the given radius (S = 4 pi r^2)",
                           "area": "any surface: give surface_area"}),
            Input("radius", "m", "radius of the hemisphere / sphere", optional=True, gt=0, max=1000),
            Input("surface_area", "m^2", "area of the measurement surface (surface = 'area')", optional=True,
                  gt=0),
            Input("k1", "dB", "background noise correction K1 (0 if background is > 15 dB below)", default=0.0,
                  default_note="0 dB: background negligible", min=0, max=3),
            Input("k2", "dB", "environmental correction K2 for room reflections", default=0.0,
                  default_note="0 dB: free field over a reflecting plane", min=0, max=7)],
    outputs=[Output("lw", "dB", "sound power level re 1 pW"),
             Output("lp_mean", "dBSPL", "energy-mean surface sound pressure level"),
             Output("area", "m^2", "measurement surface area S")],
    formula=["Lp_mean = 10 lg((1/N) sum 10^(L_i/10))", "Lw = Lp_mean - K1 - K2 + 10 lg(S / S0),  S0 = 1 m^2",
             "hemisphere S = 2 pi r^2; sphere S = 4 pi r^2"],
    assumptions=["far field on the measurement surface; enough well-distributed positions", "Lp taken equal to the "
                 "intensity level (rho c near 400 rayl)", "corrections K1, K2 obtained per ISO 3744 if non-zero"],
    citations=[cite(R.ISO3744, "clause on calculation of sound power level (Lw = Lp_mean + 10 lg(S/S0) after "
                               "K1, K2 corrections)"), R.C_COMBINE],
    confidence="high",
    accuracy="engineering grade (ISO 3744): about 1.5 dB standard deviation for broadband sources",
    tags=["sound power measurement", "lw from lp", "iso 3744", "hemisphere method", "enveloping surface",
          "measure sound power"],
    golden=[
        Golden({"levels": ["80 dB", "82 dB", "81 dB", "79 dB"], "surface": "hemisphere", "radius": "2 m"},
               {"lp_mean": 80.64285, "area": 25.132741, "lw": 94.64524}, rel_tol=1e-6, kind="hand",
               source="hand: mean = 10 lg((1e8 + 1.58489e8 + 1.25893e8 + 0.79433e8)/4) = 80.64285 dB; "
                      "S = 2 pi 4 = 25.132741 m^2; 10 lg S = 14.00240; Lw = 94.64524 dB"),
        Golden({"levels": ["70 dB"], "surface": "area", "surface_area": "10 m^2", "k1": "1 dB"}, {"lw": 79.0},
               rel_tol=1e-9, kind="hand", source="hand: 70 - 1 + 10 lg 10 = 79 dB"),
        Golden({"levels": ["70 dB"], "surface": "hemisphere"}, raises="InputError", kind="hand",
               source="hemisphere without radius -> refused"),
    ],
)
def sound_power_from_spl(levels, surface, radius, surface_area, k1, k2):
    if surface == "area":
        if surface_area is None or radius is not None:
            raise InputError("surface = 'area' needs surface_area (and no radius)", field="surface_area",
                             fix="give surface_area, e.g. '12 m^2'")
        s = surface_area
    else:
        if radius is None or surface_area is not None:
            raise InputError(f"surface = '{surface}' needs radius (and no surface_area)", field="radius",
                             fix="give the measurement radius, e.g. '1 m'")
        s = (2.0 if surface == "hemisphere" else 4.0) * math.pi * radius * radius
    lpm = N.energy_mean(levels)
    return {"lw": lpm - k1 - k2 + 10.0 * math.log10(s), "lp_mean": lpm, "area": s}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="atmospheric_absorption",
    title="Atmospheric absorption of sound (ISO 9613-1): attenuation coefficient in dB/km",
    description="Pure-tone sound absorption coefficient of air from frequency, temperature, relative humidity and "
                "pressure (ISO 9613-1 relaxation model for oxygen and nitrogen), and the attenuation over a "
                "distance. For octave bands use the exact mid-frequency (e.g. 3981 Hz for '4 kHz').",
    inputs=[Input("frequency", "Hz", "tone frequency (or exact octave-band mid-frequency)", min=20, max=20000,
                  aliases=("f",)),
            Input("temperature", "K", "air temperature (e.g. '20 degC')", min="-20 degC", max="50 degC",
                  range_note="ISO 9613-1 stated accuracy range -20 to +50 degC", aliases=("t", "air_temperature")),
            Input("humidity", "%", "relative humidity", gt=0, max=100, aliases=("rh", "relative_humidity")),
            Input("pressure", "kPa", "atmospheric pressure", default=101.325,
                  default_note="standard atmosphere 101.325 kPa (ISO 9613-1 reference pressure)", min=50, max=200,
                  range_note="ISO 9613-1 stated accuracy range: pressure below 200 kPa"),
            Input("distance", "m", "propagation distance for the total attenuation", default=1000.0,
                  default_note="1 km, so 'attenuation' equals alpha in dB/km", min=0, max=1e5)],
    outputs=[Output("alpha", "dB/km", "atmospheric attenuation coefficient"),
             Output("attenuation", "dB", "attenuation over the distance alpha * d"),
             Output("water_vapour", "%", "molar concentration of water vapour h")],
    formula=["h = h_r (p_sat/p_r) / (p_a/p_r),  p_sat/p_r = 10^C,  C = -6.8346 (T01/T)^1.261 + 4.6151",
             "f_rO = (p_a/p_r) (24 + 4.04e4 h (0.02 + h)/(0.391 + h))",
             "f_rN = (p_a/p_r) (T/T0)^-1/2 (9 + 280 h exp(-4.170 ((T/T0)^-1/3 - 1)))",
             "alpha = 8.686 f^2 [1.84e-11 (p_a/p_r)^-1 (T/T0)^1/2 + (T/T0)^-5/2 (0.01275 e^(-2239.1/T) / "
             "(f_rO + f^2/f_rO) + 0.1068 e^(-3352.0/T) / (f_rN + f^2/f_rN))]  dB/m",
             "T0 = 293.15 K, T01 = 273.16 K, p_r = 101.325 kPa"],
    assumptions=["pure tone (for broad bands the band-average differs, mainly at high frequency and long range)",
                 "homogeneous still atmosphere"],
    citations=[cite(R.ISO9613_1, "Eqs. (3)-(5) (alpha, oxygen and nitrogen relaxation frequencies) and Annex B "
                                 "(water vapour concentration from relative humidity)"),
               cite(R.ISO9613_2, "Table 2 (octave-band values used as goldens)")],
    confidence="high",
    accuracy="+/-10 % for 0.05 % < h < 5 %, 253 K < T < 323 K, p < 200 kPa (ISO 9613-1)",
    tags=["air absorption", "atmospheric absorption", "atmospheric attenuation", "iso 9613", "humidity",
          "high frequency loss", "outdoor sound propagation"],
    golden=[
        Golden({"frequency": "1000 Hz", "temperature": "20 degC", "humidity": "70 %"}, {"alpha": 5.0},
               abs_tol=0.051, rel_tol=0, kind="standard",
               source="ISO 9613-2:1996 Table 2: 20 degC, 70 % RH, 1 kHz: alpha = 5.0 dB/km"),
        Golden({"frequency": "3981.07 Hz", "temperature": "20 degC", "humidity": "70 %"}, {"alpha": 22.9},
               abs_tol=0.051, rel_tol=0, kind="standard",
               source="ISO 9613-2:1996 Table 2: 20 degC, 70 % RH, 4 kHz band (exact 3981 Hz): 22.9 dB/km"),
        Golden({"frequency": "7943.28 Hz", "temperature": "10 degC", "humidity": "70 %", "distance": "200 m"},
               {"alpha": 117.0, "attenuation": 23.4}, abs_tol=0.51, rel_tol=0, kind="standard",
               source="ISO 9613-2:1996 Table 2: 10 degC, 70 % RH, 8 kHz band: 117 dB/km -> 0.2 km * 117 = 23.4 dB"),
        Golden({"frequency": "1995.26 Hz", "temperature": "15 degC", "humidity": "50 %"}, {"alpha": 10.8},
               abs_tol=0.051, rel_tol=0, kind="standard",
               source="ISO 9613-2:1996 Table 2: 15 degC, 50 % RH, 2 kHz band: 10.8 dB/km"),
        Golden({"frequency": "1 kHz", "temperature": "60 degC", "humidity": "50 %"}, raises="RangeError",
               kind="hand", source="60 degC is outside the ISO 9613-1 range -> refused"),
    ],
)
def atmospheric_absorption(frequency, temperature, humidity, pressure, distance):
    a, _fro, _frn, h = N.iso9613_alpha_db_per_m(frequency, temperature, humidity, pressure)
    if not 0.05 <= h <= 5.0:
        raise RangeError(f"water vapour molar concentration h = {h:.3g} % is outside the ISO 9613-1 accuracy range "
                         "0.05 % - 5 %", fix="this temperature / humidity combination is outside the formula's "
                                             "validated range (very dry cold air or very humid hot air)")
    fp = frequency / (pressure * 1000.0)
    if not 4e-4 <= fp <= 10.0:
        raise RangeError(f"f/p = {fp:.3g} Hz/Pa is outside the ISO 9613-1 range 4e-4 .. 10 Hz/Pa",
                         fix="use a higher frequency or a pressure closer to atmospheric")
    return {"alpha": a * 1000.0, "attenuation": a * distance, "water_vapour": h}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="barrier_attenuation",
    title="Noise barrier / fence attenuation from geometry (Maekawa, Kurze-Anderson, ISO 9613-2 Dz)",
    description="Insertion loss of a thin, long barrier (wall, fence, berm edge) between a point source and a "
                "receiver: path-length difference delta over the top, Fresnel number N = 2 delta / lambda, the "
                "Kurze-Anderson fit to Maekawa's chart, and the ISO 9613-2 single-diffraction screening "
                "attenuation Dz (with meteorological factor, capped at 20 dB). Heights above common flat ground.",
    inputs=[Input("source_height", "m", "height of the source above ground", min=0),
            Input("receiver_height", "m", "height of the receiver above ground", min=0),
            Input("barrier_height", "m", "height of the barrier top above ground", gt=0),
            Input("source_to_barrier", "m", "horizontal distance source - barrier", gt=0),
            Input("barrier_to_receiver", "m", "horizontal distance barrier - receiver", gt=0),
            Input("frequency", "Hz", "frequency (octave-band mid-frequency)", min=20, max=20000),
            Input("air_temperature", "K", "air temperature (sets the wavelength)", default=293.15,
                  default_note=TEMP_DEFAULT_NOTE, min="-40 degC", max="60 degC")],
    outputs=[Output("path_difference", "m", "path-length difference delta = A + B - d"),
             Output("fresnel_number", "1", "Fresnel number N = 2 delta / lambda"),
             Output("il_maekawa", "dB", "barrier insertion loss, Kurze-Anderson approximation of Maekawa"),
             Output("dz_iso9613", "dB", "ISO 9613-2 screening attenuation Dz (single diffraction, <= 20 dB)"),
             Output("wavelength", "m", "wavelength used")],
    formula=["A = sqrt(ds^2 + (hb-hs)^2), B = sqrt(dr^2 + (hb-hr)^2), d = sqrt((ds+dr)^2 + (hr-hs)^2)",
             "delta = A + B - d,  N = 2 delta / lambda",
             ("IL = 5 + 20 lg( sqrt(2 pi N) / tanh(sqrt(2 pi N)) )  (N > 0)", cite(R.KURZE1971, "Eq. for the "
              "attenuation of a semi-infinite screen, N > 0")),
             ("Dz = 10 lg(3 + (C2/lambda) C3 delta Kmet), C2 = 20, C3 = 1, Kmet = exp(-(1/2000) "
              "sqrt(A B d / (2 delta))), Dz <= 20 dB", cite(R.ISO9613_2, "Sec. 7.4 (screening: Dz, C2, C3, "
                                                                          "Kmet; 20 dB limit)"))],
    assumptions=["thin barrier, long enough that flanking around the ends is negligible (length >> height)",
                 "point source; line of sight blocked", "no transmission through the barrier (its surface "
                 "density should exceed ~10 kg/m^2 and it must have no gaps)", "Maekawa / Kurze-Anderson is a "
                 "free-field result; ISO Dz includes ground reflections through C2 = 20"],
    citations=[cite(R.MAEKAWA1968, "chart of screen attenuation vs Fresnel number N"),
               cite(R.BIES4, "Ch. 8 (barriers: path difference, Fresnel number, Maekawa chart)")],
    confidence="medium",
    accuracy="+/-2-3 dB typical; practical barrier attenuation rarely exceeds 20-25 dB",
    tags=["noise barrier", "fence", "sound wall", "screen", "maekawa", "fresnel number", "path difference",
          "barrier insertion loss", "iso 9613-2"],
    golden=[
        Golden({"source_height": "1 m", "receiver_height": "1.5 m", "barrier_height": "3 m",
                "source_to_barrier": "5 m", "barrier_to_receiver": "10 m", "frequency": "500 Hz"},
               {"path_difference": 0.48870800, "fresnel_number": 1.4238218, "il_maekawa": 14.56020,
                "dz_iso9613": 12.31313}, rel_tol=1e-5, kind="hand",
               source="hand: A = sqrt(25+4) = 5.385165; B = sqrt(100+2.25) = 10.111874; d = sqrt(225+0.25) = "
                      "15.008331; delta = 0.488708 m; c(20 degC) = 343.2368 m/s, lambda = 0.686474 m; N = 1.423822; "
                      "IL = 5 + 20 lg(2.99106/tanh 2.99106) = 14.56020 dB; Kmet = exp(-sqrt(5.385*10.112*15.008/"
                      "0.977416)/2000) = 0.985646; Dz = 10 lg(3 + 20*0.488708/0.686474*0.985646) = 12.31313 dB"),
        Golden({"source_height": "0.5 m", "receiver_height": "0.5 m", "barrier_height": "2.5 m",
                "source_to_barrier": "2 m", "barrier_to_receiver": "2 m", "frequency": "2 kHz"},
               {"path_difference": 1.6568542, "dz_iso9613": 20.0}, rel_tol=1e-6, kind="hand",
               source="hand: A = B = sqrt(4+4) = 2.828427, d = 4 -> delta = 1.656854 m; at 2 kHz lambda = "
                      "0.17162 m and the raw Dz = 10 lg(3 + 20*1.656854/0.17162*0.998) = 22.9 dB > 20 dB, so "
                      "ISO 9613-2 caps Dz at 20 dB"),
        Golden({"source_height": "1 m", "receiver_height": "1 m", "barrier_height": "0.5 m",
                "source_to_barrier": "5 m", "barrier_to_receiver": "5 m", "frequency": "500 Hz"},
               raises="RangeError", kind="hand", source="barrier below the line of sight -> refused"),
    ],
)
def barrier_attenuation(source_height, receiver_height, barrier_height, source_to_barrier, barrier_to_receiver,
                        frequency, air_temperature):
    hs, hr, hb, ds, dr = source_height, receiver_height, barrier_height, source_to_barrier, barrier_to_receiver
    los = hs + (hr - hs) * ds / (ds + dr)
    if hb <= los:
        raise RangeError(f"the barrier top ({hb:g} m) does not break the line of sight (which passes at "
                         f"{los:.3g} m above ground at the barrier)",
                         fix="raise the barrier or move it closer to the source or receiver; an unbroken line "
                             "of sight gives roughly 0-5 dB at most")
    a = math.hypot(ds, hb - hs)
    b = math.hypot(dr, hb - hr)
    d = math.hypot(ds + dr, hr - hs)
    delta = a + b - d
    lam = _air_c(air_temperature) / frequency
    n = 2.0 * delta / lam
    x = math.sqrt(2.0 * math.pi * n)
    il = 5.0 + 20.0 * math.log10(x / math.tanh(x))
    kmet = math.exp(-math.sqrt(a * b * d / (2.0 * delta)) / 2000.0)
    dz = 10.0 * math.log10(3.0 + 20.0 * delta / lam * kmet)
    w = []
    if dz > 20.0:
        w.append(f"ISO 9613-2 Dz = {dz:.1f} dB capped at the single-diffraction limit of 20 dB")
        dz = 20.0
    if il > 20.0:
        w.append(f"the Maekawa estimate {il:.1f} dB exceeds the ~20-25 dB achieved in practice; leaks, flanking "
                 "and atmospheric scattering limit real barriers")
    return {"path_difference": delta, "fresnel_number": n, "il_maekawa": il, "dz_iso9613": dz, "wavelength": lam,
            "_warnings": w}
