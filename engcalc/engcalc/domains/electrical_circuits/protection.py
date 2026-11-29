"""Overcurrent protection: NEC breaker/fuse sizing with standard ratings, miniature-fuse rating selection
(R10 preferred values), and the I^2 t of standard current pulses."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, calculator, get_table

from . import _refs as R
from ._helpers import neighbours, r10_mantissas


_BREAKER_10A_NOTE = ("10 A is a standard inverse-time circuit-breaker rating only from NEC 2023 (Table 240.6(A)); "
                     "under NEC 2020 and earlier the smallest standard breaker is 15 A (10 A was a fuse-only "
                     "rating) - check the edition your jurisdiction has adopted")


@calculator(
    id="overcurrent_protection_nec",
    title="Breaker / fuse size for a load (NEC 125 % continuous rule, standard ratings)",
    description="Minimum overcurrent-device rating for a branch circuit or feeder (125 % of the continuous load "
                "plus 100 % of the non-continuous load), the next standard rating of NEC 2023 Table 240.6(A) "
                "(10 A ... 6000 A; fuses also 1, 3, 6 and 601 A), and optional conductor checks: against the "
                "conductor ampacity (including the 240.4(B) next-size-up rule) and, for 18-10 AWG copper, against "
                "the Sec. 240.4(D) small-conductor limit.",
    inputs=[Input("continuous_current", "A", "continuous load current (3 hours or more)", min=0),
            Input("noncontinuous_current", "A", "non-continuous load current", default="0 A", min=0,
                  default_note="no non-continuous load"),
            Input("device", description="protective device type", choices={
                "breaker": "inverse-time circuit breaker", "fuse": "fuse (also the 1, 3, 6, 601 A ratings)"},
                default="breaker", default_note="circuit breaker (fuses add the extra standard ratings)"),
            Input("conductor_ampacity", "A", "corrected ampacity of the conductor (omit to skip the check)",
                  optional=True, gt=0),
            Input("conductor_size", description="copper conductor size (AWG number, 1/0 ... 4/0 or 'NNN kcmil') "
                                                "for the Sec. 240.4(D) small-conductor check (omit to skip)",
                  table="electrical_circuits.nec_ampacity_copper", optional=True)],
    outputs=[Output("required_rating", "A", "minimum rating 1.25 I_cont + I_noncont"),
             Output("standard_rating", "A", "smallest standard rating >= the required rating"),
             Output("conductor_check", "text", "result of the conductor-protection checks")],
    formula=["I_min = 1.25 I_continuous + I_noncontinuous", "rating = min(standard ratings >= I_min)",
             "conductor OK if rating <= ampacity, or (ampacity not a standard rating, rating = next standard "
             "rating above it, rating <= 800 A)",
             "18-10 AWG copper: rating <= Sec. 240.4(D) limit (18: 7 A, 16: 10 A, 14: 15 A, 12: 20 A, 10: 30 A), "
             "whatever 240.4(B) would allow"],
    assumptions=["overcurrent device not listed for 100 % continuous operation",
                 "NEC 2023 rating list: 10 A breakers are standard only from the 2023 edition",
                 "Sec. 240.4(D)(1) and (2) (18 and 16 AWG) add conditions (continuous-load limits, specially "
                 "listed protective devices) that are not checked here - read the code text",
                 "Sec. 240.6(A) also permits non-standard device ratings; this calculator picks standard ratings "
                 "only"],
    citations=[R.NEC_CONTINUOUS, R.NEC_STD_RATINGS, R.NEC2023_10A_BREAKER, R.NEC_NEXT_SIZE, R.NEC_SMALL],
    confidence="medium",
    accuracy="code rules and the rating list transcribed from memory of NEC 2023 (confidence medium); the 2023 "
             "10 A breaker rating is confirmed by a secondary NEC 2023 training source, not the printed code",
    tags=["breaker size", "fuse size", "overcurrent protection", "nec", "125 percent", "continuous load",
          "circuit breaker", "standard fuse ratings", "10 amp breaker", "small conductor protection"],
    golden=[
        Golden({"continuous_current": "16 A"}, {"required_rating": 20.0, "standard_rating": 20.0},
               source="hand: 1.25*16 = 20 A -> standard 20 A (NEC Table 240.6(A))", kind="hand"),
        Golden({"continuous_current": "24 A", "conductor_ampacity": "35 A"},
               {"required_rating": 30.0, "standard_rating": 30.0, "conductor_check": "ok: rating <= ampacity"},
               source="hand: 1.25*24 = 30 A -> 30 A <= 35 A ampacity", kind="hand"),
        Golden({"continuous_current": "0 A", "noncontinuous_current": "41 A", "device": "fuse"},
               {"standard_rating": 45.0}, source="hand: I_min = 1.25*0 + 41 = 41 A -> next standard rating 45 A", kind="hand"),
        Golden({"continuous_current": "3 A", "device": "fuse"}, {"required_rating": 3.75, "standard_rating": 6.0},
               source="hand: 1.25*3 = 3.75 A -> additional fuse rating 6 A (Sec. 240.6(A))", kind="hand"),
        Golden({"continuous_current": "30 A", "conductor_ampacity": "37 A"},
               {"standard_rating": 40.0,
                "conductor_check": "ok under NEC 240.4(B): next standard rating above the 37 A ampacity"},
               source="hand: 1.25*30 = 37.5 A -> 40 A; 37 A is not a standard rating and 40 A is the next one above",
               kind="hand"),
        Golden({"continuous_current": "6 A"}, {"required_rating": 7.5, "standard_rating": 10.0},
               source="hand: 1.25*6 = 7.5 A -> 10 A, the smallest standard breaker rating of NEC 2023 Table "
                      "240.6(A) (it would be 15 A under NEC 2020)", kind="hand"),
        Golden({"continuous_current": "0 A", "noncontinuous_current": "8 A"}, {"standard_rating": 10.0},
               source="hand: I_min = 1.25*0 + 8 = 8 A -> 10 A breaker (NEC 2023 Table 240.6(A))", kind="hand"),
        Golden({"continuous_current": "4 A", "conductor_size": "18"},
               {"required_rating": 5.0, "standard_rating": 10.0,
                "conductor_check": "conductor too small: Sec. 240.4(D) limits 18 AWG copper to 7 A protection but "
                                   "the device is 10 A; use a larger conductor or a device rated 7 A or less"},
               source="hand: 1.25*4 = 5 A -> 10 A breaker; 10 A > 7 A limit of Sec. 240.4(D)(1) for 18 AWG copper",
               kind="hand"),
        Golden({"continuous_current": "4 A", "conductor_size": "18", "device": "fuse"},
               {"standard_rating": 6.0,
                "conductor_check": "ok: within the Sec. 240.4(D) limit of 7 A for 18 AWG copper"},
               source="hand: 1.25*4 = 5 A -> 6 A fuse (Sec. 240.6(A)); 6 A <= 7 A limit for 18 AWG copper",
               kind="hand"),
        Golden({"continuous_current": "0 A", "noncontinuous_current": "12 A", "conductor_size": "16",
                "conductor_ampacity": "14 A"},
               {"standard_rating": 15.0,
                "conductor_check": "conductor too small: Sec. 240.4(D) limits 16 AWG copper to 10 A protection but "
                                   "the device is 15 A; use a larger conductor or a device rated 10 A or less"},
               source="hand: I_min = 12 A -> 15 A; 240.4(B) next-size-up would allow 15 A over a 14 A ampacity, "
                      "but Sec. 240.4(D)(2) caps 16 AWG copper at 10 A", kind="hand"),
        Golden({"continuous_current": "16 A", "conductor_size": "12", "conductor_ampacity": "25 A"},
               {"standard_rating": 20.0,
                "conductor_check": "ok: rating <= ampacity; ok: within the Sec. 240.4(D) limit of 20 A for 12 AWG "
                                   "copper"},
               source="hand: 1.25*16 = 20 A -> 20 A <= 25 A ampacity and <= 20 A limit for 12 AWG copper",
               kind="hand"),
    ],
)
def overcurrent_protection_nec(continuous_current, noncontinuous_current, device, conductor_ampacity,
                               conductor_size):
    req = 1.25 * continuous_current + noncontinuous_current
    tbl = get_table("electrical_circuits.nec_standard_ocpd")
    ok_kinds = ("fuses_and_breakers", "fuses_only") if device == "fuse" else ("fuses_and_breakers",)
    ratings = sorted(float(r["rating"]) for r in tbl.rows if r["applies_to"] in ok_kinds)
    pick = next((x for x in ratings if x >= req - 1e-9), None)
    if pick is None:
        raise RangeError(f"{req:g} A exceeds the largest standard rating {ratings[-1]:g} A",
                         fix="split the load or use an engineered protection scheme")
    tbl.lookup({}, pick, ["applies_to"])
    warn = [_BREAKER_10A_NOTE] if device == "breaker" and abs(pick - 10.0) < 1e-9 else []
    checks = []
    if conductor_ampacity is not None:
        if pick <= conductor_ampacity + 1e-9:
            checks.append("ok: rating <= ampacity")
        else:
            std_all = sorted(float(r["rating"]) for r in tbl.rows)
            is_std = any(abs(x - conductor_ampacity) < 1e-9 for x in std_all)
            above = next((x for x in ratings if x > conductor_ampacity), None)
            if not is_std and above is not None and abs(above - pick) < 1e-9 and pick <= 800:
                checks.append(f"ok under NEC 240.4(B): next standard rating above the {conductor_ampacity:g} A "
                              "ampacity")
            else:
                checks.append(f"conductor too small: {pick:g} A device exceeds the {conductor_ampacity:g} A "
                              "ampacity; use a larger conductor")
    if conductor_size is not None:
        small = _small_conductor_check(conductor_size, pick)
        if small.startswith("conductor too small"):
            checks = [small]            # a 240.4(D) limit overrides any 240.4(B) next-size-up allowance
        else:
            checks.append(small)
    check = "; ".join(checks) if checks else "not checked (no conductor ampacity or size given)"
    return {"required_rating": req, "standard_rating": pick, "conductor_check": check, "_warnings": warn}


def _small_conductor_check(size: str, rating: float) -> str:
    """NEC Sec. 240.4(D) limit for 18-10 AWG copper (ocpd_max column of the Table 310.16 copper table)."""
    tbl = get_table("electrical_circuits.nec_ampacity_copper")
    row = next(r for r in tbl.rows if str(r["size"]).strip().lower() == str(size).strip().lower())
    if row.get("ocpd_max") is None:
        return f"{size}: not limited by Sec. 240.4(D) (larger than 10 AWG)"
    lim = float(tbl.value("ocpd_max", {"size": size}))
    if rating <= lim + 1e-9:
        return f"ok: within the Sec. 240.4(D) limit of {lim:g} A for {size} AWG copper"
    return (f"conductor too small: Sec. 240.4(D) limits {size} AWG copper to {lim:g} A protection but the device "
            f"is {rating:g} A; use a larger conductor or a device rated {lim:g} A or less")


@calculator(
    id="fuse_rating_electronics",
    title="Miniature fuse rating for an electronic circuit (derating, standard R10 value)",
    description="Minimum nominal rating of a miniature (e.g. 5 x 20 mm, PCB) fuse for a normal operating current, "
                "applying the maker's allowed continuous-load fraction and temperature rerating, and the next "
                "R10 preferred rating (100 mA, 125 mA, 160 mA, 200 mA, 250 mA, 315 mA, 400 mA, 500 mA, 630 mA, "
                "800 mA, 1 A, 1.25 A ...). Check the pulse I^2 t separately (pulse_i2t).",
    inputs=[Input("i_normal", "A", "normal (steady) RMS operating current", gt=0),
            Input("load_fraction", "%", "maximum continuous current as a percentage of the fuse rating, from the "
                                        "fuse maker's selection guide", gt=0, max=100),
            Input("temperature_rerate", "%", "usable percentage of the rating at your ambient (fuse maker's "
                                             "temperature rerating curve)", default="100 %", gt=0, max=150,
                  default_note="no temperature rerating (fuse at its 25 degC reference ambient)")],
    outputs=[Output("min_rating", "A", "minimum nominal fuse rating"),
             Output("standard_rating", "A", "next R10 preferred rating >= min_rating")],
    formula=["I_rating,min = I_normal / (load_fraction * temperature_rerate)  (Littelfuse: nominal rating = "
             "normal operating current / (0.75 x percent of rating))",
             "standard = smallest R10 value (1, 1.25, 1.6, 2, 2.5, 3.15, 4, 5, 6.3, 8 x 10^k) >= I_rating,min"],
    assumptions=["derating factors taken from the specific fuse family's datasheet (Littelfuse's general "
                 "guidance: no more than 75 % of the nominal rating at 25 degC, plus the temperature rerating "
                 "curve of the fuse type)",
                 "the chosen fuse family is offered in the R10 rating (check availability)"],
    citations=[R.FUSE_DERATING, R.R10],
    confidence="medium",
    tags=["fuse", "fuse rating", "fuse selection", "miniature fuse", "5x20 fuse", "pcb fuse", "derating"],
    golden=[
        Golden({"i_normal": "1.5 A", "load_fraction": "75 %"}, {"min_rating": 2.0, "standard_rating": 2.0},
               rel_tol=1e-9, source="Littelfuse Fuseology Design Guide (2022) p. 6 worked example: 1.5 A / 0.75 = "
                                    "2.0 A fuse at 25 degC (2 A is an R10 value, ISO 3)", kind="published"),
        Golden({"i_normal": "1.5 A", "load_fraction": "75 %", "temperature_rerate": "80 %"},
               {"min_rating": 2.5, "standard_rating": 2.5}, rel_tol=1e-9,
               source="Littelfuse Fuseology Design Guide (2022) p. 6 worked example: 1.5 A / (0.75 x 0.80) = 2.5 A "
                      "fuse at 75 degC (Curve A, traditional Slo-Blo: 80 % of rating at 75 degC)", kind="published"),
        Golden({"i_normal": "0.9 A", "load_fraction": "75 %"}, {"min_rating": 1.2, "standard_rating": 1.25},
               rel_tol=1e-9, source="hand: 0.9/0.75 = 1.2 A -> next R10 value 1.25 A", kind="hand"),
        Golden({"i_normal": "3 A", "load_fraction": "75 %", "temperature_rerate": "80 %"},
               {"min_rating": 5.0, "standard_rating": 5.0}, rel_tol=1e-9,
               source="hand: 3/(0.75*0.8) = 5.0 A -> R10 5 A", kind="hand"),
    ],
)
def fuse_rating_electronics(i_normal, load_fraction, temperature_rerate):
    mn = i_normal / (load_fraction / 100.0 * temperature_rerate / 100.0)
    _, up, _, _ = neighbours(mn, r10_mantissas())
    tbl = get_table("electrical_circuits.renard_r10")
    mant = float(f"{up / 10.0 ** math.floor(math.log10(up)):.12g}")
    for r in tbl.rows:
        if abs(float(r["value"]) - mant) < 1e-9:
            tbl.lookup({"position": r["position"]}, None, ["value"])
    return {"min_rating": mn, "standard_rating": up}


_PULSES = {"rectangular": "constant current I_p for time t", "half_sine": "half sine wave of peak I_p and duration t",
           "triangle": "triangle (or ramp) from 0 to I_p and back / linear ramp, duration t",
           "exponential": "exponential decay I_p e^(-t/tau) (capacitor inrush); duration = time constant tau"}


@calculator(
    id="pulse_i2t",
    title="I^2 t (Joule integral) of a current pulse: rectangular, half-sine, triangle, exponential",
    description="I^2 t of standard pulse shapes, to compare a surge or inrush with a fuse's melting I^2 t "
                "(after the fuse maker's pulse-cycle derating) or a semiconductor's surge rating.",
    inputs=[Input("waveform", description="pulse shape", choices=_PULSES),
            Input("i_peak", "A", "peak current of the pulse", gt=0),
            Input("duration", "s", "pulse duration (for 'exponential': the time constant tau)", gt=0)],
    outputs=[Output("i2t", "A^2*s", "Joule integral of the pulse (for 'exponential': integrated to infinity)"),
             Output("i_rms_equivalent", "A", "equivalent rectangular-pulse current sqrt(I^2t / duration): the "
                                             "constant current giving the same I^2 t in a time equal to 'duration'. "
                                             "Equals the RMS over the pulse for rectangular, half_sine and "
                                             "triangle; for 'exponential' it is sqrt(I^2t / tau) = I_p/sqrt(2), "
                                             "NOT the RMS over any time window"),
             Output("i_rms_over_duration", "A", "true RMS current over the window 0 .. duration (for "
                                                "'exponential': over 0 .. tau, I_p sqrt((1 - e^-2)/2) = "
                                                "0.6575 I_p)")],
    formula=["rectangular: I^2t = I_p^2 t", "half sine: I^2t = I_p^2 t / 2", "triangle / ramp: I^2t = I_p^2 t / 3",
             "exponential: I^2t = I_p^2 tau / 2 (integral to infinity)", "I_eq = sqrt(I^2t / duration)",
             "I_rms(0..T) = sqrt((1/T) integral_0^T i^2 dt); exponential over 0..tau: I_p sqrt((1 - e^-2)/2)"],
    assumptions=["single isolated pulse", "for an RC inrush, I_p = V / R_total and tau = R_total C"],
    citations=[R.JOULE_INTEGRAL, R.RMS],
    confidence="high",
    tags=["i2t", "i squared t", "fuse", "inrush", "surge", "pulse", "joule integral", "melting i2t"],
    golden=[
        Golden({"waveform": "rectangular", "i_peak": "10 A", "duration": "1 ms"},
               {"i2t": 0.1, "i_rms_equivalent": 10.0, "i_rms_over_duration": 10.0},
               source="hand: 10^2*1e-3 = 0.1 A^2s; constant 10 A -> RMS 10 A", kind="hand"),
        Golden({"waveform": "half_sine", "i_peak": "100 A", "duration": "10 ms"},
               {"i2t": 50.0, "i_rms_equivalent": 70.71067811865476, "i_rms_over_duration": 70.71067811865476},
               source="hand: integral of (100 sin)^2 over a half period = 100^2*0.01/2 = 50 A^2s; RMS = "
                      "sqrt(50/0.01) = 70.711 A", kind="hand"),
        Golden({"waveform": "triangle", "i_peak": "30 A", "duration": "3 ms"},
               {"i2t": 0.9, "i_rms_over_duration": 17.320508075688775},
               source="hand: 30^2*3e-3/3 = 0.9 A^2s; RMS = 30/sqrt(3) = 17.3205 A", kind="hand"),
        Golden({"waveform": "exponential", "i_peak": "50 A", "duration": "1 ms"}, {"i2t": 1.25},
               source="hand: integral of 50^2 e^(-2t/tau) = 2500*1e-3/2 = 1.25 A^2s", kind="hand"),
        Golden({"waveform": "exponential", "i_peak": "1 A", "duration": "1 s"},
               {"i2t": 0.5, "i_rms_equivalent": 0.7071067811865476, "i_rms_over_duration": 0.6575198539828996},
               source="hand: I^2t = 1*1/2 = 0.5 A^2s; I_eq = sqrt(0.5/1) = 0.70711 A; RMS over 0..tau = "
                      "sqrt((1 - e^-2)/2) = sqrt((1 - 0.135335)/2) = sqrt(0.432332) = 0.65752 A", kind="hand"),
    ],
)
def pulse_i2t(waveform, i_peak, duration):
    f = {"rectangular": 1.0, "half_sine": 0.5, "triangle": 1.0 / 3.0, "exponential": 0.5}[waveform]
    i2t = f * i_peak * i_peak * duration
    warn = []
    if waveform == "exponential":
        rms = i_peak * math.sqrt((1.0 - math.exp(-2.0)) / 2.0)
        warn.append("exponential: i2t is integrated to infinity and i_rms_equivalent = sqrt(i2t / tau) = I_p/sqrt(2) "
                    "is an equivalent rectangular-pulse current, not an RMS; the RMS over 0 .. tau is "
                    "i_rms_over_duration")
    else:
        rms = math.sqrt(i2t / duration)
    return {"i2t": i2t, "i_rms_equivalent": math.sqrt(i2t / duration), "i_rms_over_duration": rms,
            "_warnings": warn}
