"""Forced vibration of SDOF systems: harmonic force, rotating unbalance, base excitation; transmissibility and
isolator design; tuned vibration absorbers; sinusoidal amplitude conversions; ISO 10816 severity zones."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, constants, get_table

from . import _refs as R

_TWO_PI = 2.0 * math.pi


def _mag_phase(r: float, z: float) -> tuple[float, float, float]:
    """(1/D, phase deg, D) with D = sqrt((1 - r^2)^2 + (2 z r)^2)."""
    d = math.sqrt((1.0 - r * r) ** 2 + (2.0 * z * r) ** 2)
    return 1.0 / d, math.degrees(math.atan2(2.0 * z * r, 1.0 - r * r)), d


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="harmonic_force_response",
    title="Steady-state response of a damped spring-mass to a harmonic force (magnification factor)",
    description="Mass-spring-damper driven by F0 sin(omega t): frequency ratio, dynamic magnification factor, "
                "steady-state amplitude, phase lag, force transmitted to the foundation, and the resonance peak.",
    inputs=[Input("mass", "kg", "mass", gt=0, aliases=("m",)),
            Input("stiffness", "N/m", "spring stiffness", gt=0, aliases=("k",)),
            Input("damping_ratio", "1", "damping ratio zeta ('2 %' accepted)", min=0, max=10, aliases=("zeta",)),
            Input("force_amplitude", "N", "amplitude F0 of the harmonic force", min=0, aliases=("f0",)),
            Input("forcing_frequency", "Hz", "forcing frequency", min=0, aliases=("f",))],
    outputs=[Output("frequency_ratio", "1", "r = omega / omega_n"),
             Output("magnification_factor", "1", "X k / F0 = 1 / sqrt((1 - r^2)^2 + (2 zeta r)^2)"),
             Output("amplitude", "m", "steady-state displacement amplitude X"),
             Output("phase_lag", "deg", "phase lag of displacement behind force (0..180)"),
             Output("transmitted_force", "N", "amplitude of the force transmitted to the base (spring + damper)"),
             Output("natural_frequency", "Hz", "undamped natural frequency"),
             Output("peak_frequency", "Hz", "frequency of maximum amplitude f_n sqrt(1 - 2 zeta^2) (0 if none)"),
             Output("peak_magnification", "1", "maximum magnification 1/(2 zeta sqrt(1 - zeta^2)) (0 if none)")],
    formula=["r = omega / omega_n, omega_n = sqrt(k/m)", "M = 1 / sqrt((1 - r^2)^2 + (2 zeta r)^2)",
             "X = M F0 / k", "phi = atan2(2 zeta r, 1 - r^2)", "F_T = F0 M sqrt(1 + (2 zeta r)^2)",
             "r_peak = sqrt(1 - 2 zeta^2), M_peak = 1 / (2 zeta sqrt(1 - zeta^2))  (zeta < 1/sqrt(2))"],
    assumptions=["linear spring and viscous damper", "steady state (transient decayed)", "single degree of freedom"],
    citations=[R.C_HARMONIC, R.C_ISOLATION],
    confidence="high",
    tags=["forced vibration", "harmonic response", "magnification factor", "resonance", "dynamic amplification",
          "frequency response", "amplitude", "phase", "transmitted force"],
    golden=[
        Golden({"mass": "10 kg", "stiffness": "10 kN/m", "damping_ratio": 0.05, "force_amplitude": "100 N",
                "forcing_frequency": "5.032921210448704 Hz"},
               {"frequency_ratio": 1.0, "magnification_factor": 10.0, "amplitude": 0.1, "phase_lag": 90.0,
                "transmitted_force": 1004.987562112089}, rel_tol=1e-9,
               source="hand: f_n = sqrt(1000)/(2 pi) = 5.032921 Hz -> r = 1: M = 1/(2*0.05) = 10; X = 100/1e4*10 = "
                      "0.1 m; phase 90 deg; F_T = 100*10*sqrt(1.01) = 1004.988 N", kind="hand"),
        Golden({"mass": "10 kg", "stiffness": "10 kN/m", "damping_ratio": 0.05, "force_amplitude": "100 N",
                "forcing_frequency": "10.065842420897408 Hz"},
               {"magnification_factor": 0.3325950526188697, "amplitude": 0.003325950526188697,
                "phase_lag": 176.18592516570965, "transmitted_force": 33.918173268560714,
                "peak_magnification": 10.012523486435176, "peak_frequency": 5.020323140100796}, rel_tol=1e-9,
               source="hand: r = 2: M = 1/sqrt(9 + 0.04) = 0.332595; X = 0.01*0.332595 m; phase = atan2(0.2, -3) = "
                      "176.186 deg; F_T = 100*sqrt(1.04)/3.006659 = 33.918 N; M_peak = 1/(0.1*sqrt(0.9975)) = "
                      "10.0125 at 5.032921*sqrt(0.995) = 5.020323 Hz", kind="hand"),
    ],
)
def harmonic_force_response(mass, stiffness, damping_ratio, force_amplitude, forcing_frequency):
    wn = math.sqrt(stiffness / mass)
    r = _TWO_PI * forcing_frequency / wn
    z = damping_ratio
    mag, ph, _ = _mag_phase(r, z)
    if z < 1.0 / math.sqrt(2.0):
        rp = math.sqrt(1.0 - 2.0 * z * z)
        mp = 1.0 / (2.0 * z * math.sqrt(1.0 - z * z)) if z > 0 else 0.0
    else:
        rp, mp = 0.0, 0.0
    w = []
    if z == 0.0 and abs(r - 1.0) < 1e-9:
        raise RangeError("undamped system driven exactly at resonance: the amplitude grows without bound",
                         fix="give a non-zero damping ratio or a forcing frequency away from f_n",
                         field="damping_ratio")
    if z == 0.0:
        w.append("zeta = 0: the resonance peak is unbounded (peak outputs reported as 0)")
    return {"frequency_ratio": r, "magnification_factor": mag, "amplitude": mag * force_amplitude / stiffness,
            "phase_lag": ph, "transmitted_force": force_amplitude * mag * math.sqrt(1.0 + (2.0 * z * r) ** 2),
            "natural_frequency": wn / _TWO_PI, "peak_frequency": rp * wn / _TWO_PI, "peak_magnification": mp,
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rotating_unbalance_response",
    title="Vibration of a machine with a rotating unbalance (amplitude, phase, transmitted force)",
    description="Machine of total mass M on springs/dampers with an unbalance m e (unbalanced mass times its "
                "eccentricity, e.g. '50 g*mm' or '0.01 kg*m') spinning at speed omega: steady-state amplitude, "
                "phase, unbalance force m e omega^2 and the force transmitted to the floor.",
    inputs=[Input("total_mass", "kg", "total vibrating mass of the machine (including the rotor)", gt=0,
                  aliases=("m_total",)),
            Input("unbalance", "kg*m", "unbalance m e (e.g. '500 g*mm')", gt=0, aliases=("me",)),
            Input("stiffness", "N/m", "total support stiffness", gt=0, aliases=("k",)),
            Input("damping_ratio", "1", "damping ratio of the mounted system", min=0, max=10, aliases=("zeta",)),
            Input("speed", "rad/s", "rotor speed (e.g. '1500 rpm')", min=0, aliases=("omega", "rpm"))],
    outputs=[Output("frequency_ratio", "1", "r = omega / omega_n"),
             Output("amplitude_ratio", "1", "M X / (m e) = r^2 / sqrt((1 - r^2)^2 + (2 zeta r)^2)"),
             Output("amplitude", "m", "steady-state displacement amplitude X"),
             Output("phase_lag", "deg", "phase of displacement behind the unbalance force"),
             Output("unbalance_force", "N", "rotating unbalance force m e omega^2"),
             Output("transmitted_force", "N", "force amplitude transmitted to the foundation"),
             Output("natural_frequency", "Hz", "undamped natural frequency of the mounted machine")],
    formula=["r = omega / sqrt(k/M)", "M X / (m e) = r^2 / sqrt((1 - r^2)^2 + (2 zeta r)^2)",
             "F_u = m e omega^2", "F_T = F_u sqrt(1 + (2 zeta r)^2) / sqrt((1 - r^2)^2 + (2 zeta r)^2)"],
    assumptions=["machine moves in one direction only (vertical)", "linear supports", "steady state"],
    citations=[R.C_UNBAL, R.C_ISOLATION],
    confidence="high",
    tags=["rotating unbalance", "unbalance response", "machine vibration", "eccentric mass", "motor", "fan",
          "washing machine", "transmitted force"],
    golden=[
        Golden({"total_mass": "50 kg", "unbalance": "0.01 kg*m", "stiffness": "500 kN/m", "damping_ratio": 0.1,
                "speed": "200 rad/s"},
               {"frequency_ratio": 2.0, "amplitude_ratio": 1.3216372009101796, "amplitude": 0.0002643274401820359,
                "phase_lag": 172.40535663140858, "unbalance_force": 400.0, "transmitted_force": 142.34468284282508},
               rel_tol=1e-9,
               source="hand: omega_n = sqrt(5e5/50) = 100 rad/s, r = 2; MX/me = 4/sqrt(9 + 0.16) = 1.321637; "
                      "X = 0.01/50*1.321637 = 2.64327e-4 m; phase = atan2(0.4, -3) = 172.405 deg; F_u = 0.01*4e4 = "
                      "400 N; F_T = 400*sqrt(1.16)/3.026549 = 142.345 N", kind="hand"),
        Golden({"total_mass": "50 kg", "unbalance": "10000 g*mm", "stiffness": "500 kN/m", "damping_ratio": 0.1,
                "speed": "100 rad/s"}, {"amplitude_ratio": 5.0, "amplitude": 0.001}, rel_tol=1e-9,
               source="hand: r = 1 -> MX/me = 1/(2*0.1) = 5; me = 10000 g*mm = 0.01 kg*m; X = 5*0.01/50 = 1 mm",
               kind="hand"),
    ],
)
def rotating_unbalance_response(total_mass, unbalance, stiffness, damping_ratio, speed):
    wn = math.sqrt(stiffness / total_mass)
    r = speed / wn
    z = damping_ratio
    if z == 0.0 and abs(r - 1.0) < 1e-9:
        raise RangeError("undamped system at resonance: unbounded amplitude", fix="give a damping ratio > 0",
                         field="damping_ratio")
    mag, ph, _ = _mag_phase(r, z)
    fu = unbalance * speed * speed
    return {"frequency_ratio": r, "amplitude_ratio": r * r * mag, "amplitude": unbalance / total_mass * r * r * mag,
            "phase_lag": ph, "unbalance_force": fu,
            "transmitted_force": fu * mag * math.sqrt(1.0 + (2.0 * z * r) ** 2), "natural_frequency": wn / _TWO_PI}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="base_excitation_response",
    title="Response of a spring-mass to harmonic base motion (displacement transmissibility)",
    description="Mass on a spring/damper whose base vibrates with amplitude Y at frequency f (equipment on a "
                "vibrating floor or vehicle, a sensor on a mount): absolute amplitude X, relative deflection Z "
                "across the mount, transmissibility X/Y and the mass's acceleration amplitude.",
    inputs=[Input("base_amplitude", "m", "base displacement amplitude Y", gt=0, aliases=("y",)),
            Input("natural_frequency", "Hz", "natural frequency of the mounted mass", gt=0, aliases=("fn",)),
            Input("damping_ratio", "1", "damping ratio of the mount", min=0, max=10, aliases=("zeta",)),
            Input("excitation_frequency", "Hz", "base vibration frequency", min=0, aliases=("f",))],
    outputs=[Output("frequency_ratio", "1", "r = f / f_n"),
             Output("transmissibility", "1", "X / Y = sqrt(1 + (2 zeta r)^2) / sqrt((1 - r^2)^2 + (2 zeta r)^2)"),
             Output("absolute_amplitude", "m", "absolute displacement amplitude X of the mass"),
             Output("relative_amplitude", "m", "relative deflection amplitude Z across the mount"),
             Output("phase_lag", "deg", "phase lag of the mass motion behind the base motion"),
             Output("mass_acceleration", "m/s^2", "acceleration amplitude of the mass X omega^2")],
    formula=["T_d = X/Y = sqrt(1 + (2 zeta r)^2) / sqrt((1 - r^2)^2 + (2 zeta r)^2)",
             "Z/Y = r^2 / sqrt((1 - r^2)^2 + (2 zeta r)^2)",
             "phi = atan2(2 zeta r^3, 1 - r^2 + (2 zeta r)^2)"],
    assumptions=["linear viscous mount", "single degree of freedom", "steady state"],
    citations=[R.C_BASE],
    confidence="high",
    tags=["base excitation", "transmissibility", "vibrating floor", "seismic", "mount", "relative motion",
          "vehicle vibration", "isolation"],
    golden=[
        Golden({"base_amplitude": "1 mm", "natural_frequency": "10 Hz", "damping_ratio": 0.05,
                "excitation_frequency": "30 Hz"},
               {"transmissibility": 0.13041216752034193, "absolute_amplitude": 0.00013041216752034193,
                "relative_amplitude": 0.0011242098176728283, "phase_lag": 161.15317033770788,
                "mass_acceleration": 4.633619409051729}, rel_tol=1e-9,
               source="hand: r = 3: T = sqrt(1.09)/sqrt(64 + 0.09) = 1.044031/8.005623 = 0.130412; Z/Y = 9/8.005623 = "
                      "1.124210; phase = atan2(2.7, -7.91) = 161.153 deg; a = 1.30412e-4*(60 pi)^2 = 4.63362 m/s^2",
               kind="hand"),
        Golden({"base_amplitude": "1 mm", "natural_frequency": "10 Hz", "damping_ratio": 0.05,
                "excitation_frequency": "10 Hz"}, {"transmissibility": 10.04987562112089}, rel_tol=1e-9,
               source="hand: r = 1: T = sqrt(1 + 0.01)/0.1 = 10.04988", kind="hand"),
    ],
)
def base_excitation_response(base_amplitude, natural_frequency, damping_ratio, excitation_frequency):
    r = excitation_frequency / natural_frequency
    z = damping_ratio
    if z == 0.0 and abs(r - 1.0) < 1e-9:
        raise RangeError("undamped mount at resonance: unbounded response", fix="give a damping ratio > 0",
                         field="damping_ratio")
    mag, _, _ = _mag_phase(r, z)
    td = mag * math.sqrt(1.0 + (2.0 * z * r) ** 2)
    x = td * base_amplitude
    w = _TWO_PI * excitation_frequency
    return {"frequency_ratio": r, "transmissibility": td, "absolute_amplitude": x,
            "relative_amplitude": r * r * mag * base_amplitude,
            "phase_lag": math.degrees(math.atan2(2.0 * z * r ** 3, 1.0 - r * r + (2.0 * z * r) ** 2)),
            "mass_acceleration": x * w * w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="vibration_transmissibility",
    title="Vibration isolation: transmissibility and isolation efficiency at a frequency ratio",
    description="How much vibration force (or base motion) a viscously damped spring mount transmits at a "
                "forcing frequency f for a mounted natural frequency f_n: transmissibility, isolation "
                "percentage, attenuation in dB and whether the mount isolates (r > sqrt 2) or amplifies.",
    inputs=[Input("forcing_frequency", "Hz", "disturbing frequency (e.g. machine speed / 60)", gt=0, aliases=("f",)),
            Input("natural_frequency", "Hz", "natural frequency of the mounted system", gt=0, aliases=("fn",)),
            Input("damping_ratio", "1", "damping ratio of the mounts", default=0.0, min=0, max=10,
                  default_note="0 = undamped (steel springs ~0.005-0.01; elastomers higher)",
                  aliases=("zeta",))],
    outputs=[Output("frequency_ratio", "1", "r = f / f_n"),
             Output("transmissibility", "1", "force (or displacement) transmissibility T"),
             Output("isolation", "%", "isolation efficiency (1 - T) * 100 (negative = amplification)"),
             Output("attenuation_db", "dB", "20 log10(T) (negative = reduction)"),
             Output("region", "text", "'isolation' (r > sqrt 2), 'amplification' or 'resonance'")],
    formula=["T = sqrt(1 + (2 zeta r)^2) / sqrt((1 - r^2)^2 + (2 zeta r)^2)", "isolation = 1 - T",
             "T < 1 only for r > sqrt(2)"],
    assumptions=["rigid machine and rigid foundation", "linear viscous mounts", "single translational DOF"],
    citations=[R.C_ISOLATION, R.C_ISOL_HARRIS],
    confidence="high",
    tags=["vibration isolation", "transmissibility", "isolation efficiency", "isolator", "mount", "anti vibration",
          "rubber mount", "spring mount", "soundproofing", "machine mount", "pump", "fan", "motor"],
    golden=[
        Golden({"forcing_frequency": "30 Hz", "natural_frequency": "10 Hz"},
               {"transmissibility": 0.125, "isolation": 87.5, "attenuation_db": -18.06179973983887,
                "region": "isolation"}, rel_tol=1e-12,
               source="hand: r = 3, undamped: T = 1/(9 - 1) = 0.125; isolation 87.5 %; 20 log10(0.125) = -18.062 dB",
               kind="hand"),
        Golden({"forcing_frequency": "14.142135623730951 Hz", "natural_frequency": "10 Hz", "damping_ratio": 0.1},
               {"transmissibility": 1.0}, rel_tol=1e-9,
               source="hand: at r = sqrt(2) T = 1 for any damping (crossover point)", kind="hand"),
        Golden({"forcing_frequency": "10 Hz", "natural_frequency": "10 Hz"}, raises="RangeError",
               source="undamped mount exactly at resonance -> unbounded, refused", kind="hand"),
    ],
)
def vibration_transmissibility(forcing_frequency, natural_frequency, damping_ratio):
    r = forcing_frequency / natural_frequency
    z = damping_ratio
    if z == 0.0 and abs(r - 1.0) < 1e-9:
        raise RangeError("undamped mount driven at resonance: transmissibility is infinite",
                         fix="give a damping ratio > 0, or move the natural frequency away from the forcing",
                         field="damping_ratio")
    mag, _, _ = _mag_phase(r, z)
    t = mag * math.sqrt(1.0 + (2.0 * z * r) ** 2)
    if abs(r - 1.0) < 0.05:
        region = "resonance"
    elif r > math.sqrt(2.0):
        region = "isolation"
    else:
        region = "amplification"
    return {"frequency_ratio": r, "transmissibility": t, "isolation": 100.0 * (1.0 - t),
            "attenuation_db": 20.0 * math.log10(t), "region": region}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="isolator_design",
    title="Vibration isolator selection: natural frequency, static sag and mount stiffness",
    description="Sizes spring/elastomer mounts for a required isolation efficiency at a disturbing frequency: "
                "the maximum mounted natural frequency, the matching static deflection, and the total and per-"
                "mount stiffness for the supported mass. Damping (if given) is included exactly.",
    inputs=[Input("forcing_frequency", "Hz", "lowest disturbing frequency to isolate", gt=0, aliases=("f",)),
            Input("isolation_target", "%", "required isolation efficiency (e.g. '90 %')", gt=0, lt=100,
                  aliases=("isolation",)),
            Input("mass", "kg", "total supported mass", gt=0, aliases=("m",)),
            Input("mounts", "1", "number of identical mounts sharing the load", integer=True, min=1, max=1000,
                  default=4, default_note="4 = one mount per corner"),
            Input("damping_ratio", "1", "damping ratio of the mounts", default=0.0, min=0, max=1,
                  default_note="0 = undamped design (steel springs); damping raises T above r = sqrt 2",
                  aliases=("zeta",))],
    outputs=[Output("max_natural_frequency", "Hz", "highest mounted natural frequency that meets the target"),
             Output("frequency_ratio", "1", "required r = f / f_n"),
             Output("static_deflection", "m", "minimum static deflection of the mounts under the load"),
             Output("total_stiffness", "N/m", "maximum total vertical stiffness"),
             Output("stiffness_per_mount", "N/m", "maximum stiffness per mount"),
             Output("load_per_mount", "N", "static load per mount m g / n")],
    formula=["T = 1 - isolation", "undamped: r^2 = 1 + 1/T",
             "damped: T^2 u^2 + (4 zeta^2 (T^2 - 1) - 2 T^2) u + (T^2 - 1) = 0, u = r^2 (root > 2)",
             "f_n = f / r", "delta_st = g / (2 pi f_n)^2", "k = m (2 pi f_n)^2"],
    assumptions=["single vertical DOF, rigid machine on rigid floor", "mounts share the load equally",
                 "dynamic stiffness = static stiffness (elastomers are typically stiffer dynamically: check "
                 "the supplier's dynamic rate)"],
    citations=[R.C_ISOLATION, R.C_ISOL_HARRIS, R.C_SDOF],
    confidence="high",
    tags=["isolator", "vibration isolation", "mount selection", "anti vibration mount", "static deflection",
          "spring mount", "machine mount", "soundproofing", "isolation efficiency", "rubber feet", "isolator for pump",
          "pump", "compressor", "fan", "motor", "generator", "washing machine"],
    golden=[
        Golden({"forcing_frequency": "30 Hz", "isolation_target": "90 %", "mass": "100 kg", "mounts": 4},
               {"max_natural_frequency": 9.04534033733291, "frequency_ratio": 3.3166247903554,
                "static_deflection": 0.0030360653447854013, "total_stiffness": 323005.23494474276,
                "stiffness_per_mount": 80751.30873618569, "load_per_mount": 245.16625}, rel_tol=1e-9,
               source="hand: T = 0.1 -> r^2 = 1 + 10 = 11, r = 3.316625; f_n = 30/3.316625 = 9.045340 Hz; "
                      "delta = 9.80665/(2 pi 9.04534)^2 = 3.03607 mm; k = 100*(56.8337)^2 = 323005 N/m; /4 = 80751 "
                      "N/m; load = 980.665/4 = 245.166 N", kind="hand"),
        Golden({"forcing_frequency": "30 Hz", "isolation_target": "90 %", "mass": "100 kg",
                "damping_ratio": 0.1}, {"max_natural_frequency": 8.205623899481013}, rel_tol=1e-9,
               source="hand: 0.01 u^2 + (0.04*(0.01 - 1) - 0.02) u - 0.99 = 0 -> u = (0.0596 + sqrt(0.0596^2 + "
                      "0.0396))/0.02 = 13.36655, r = 3.656029, f_n = 30/3.656029 = 8.205624 Hz", kind="hand"),
    ],
)
def isolator_design(forcing_frequency, isolation_target, mass, mounts, damping_ratio):
    t = 1.0 - isolation_target / 100.0
    z = damping_ratio
    if z == 0.0:
        u = 1.0 + 1.0 / t
    else:
        a = t * t
        b = 4.0 * z * z * (t * t - 1.0) - 2.0 * t * t
        c = t * t - 1.0
        u = (-b + math.sqrt(b * b - 4.0 * a * c)) / (2.0 * a)
    r = math.sqrt(u)
    fn = forcing_frequency / r
    wn = _TWO_PI * fn
    k = mass * wn * wn
    w = []
    if fn < 2.0:
        w.append(f"required natural frequency {fn:.3g} Hz is very low (static sag {1000 * constants.G0 / wn ** 2:.0f} "
                 "mm): consider air springs or a heavier inertia base")
    return {"max_natural_frequency": fn, "frequency_ratio": r, "static_deflection": constants.G0 / (wn * wn),
            "total_stiffness": k, "stiffness_per_mount": k / mounts, "load_per_mount": mass * constants.G0 / mounts,
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
def _two_dof_freqs(m1, k1, m2, k2):
    """Natural angular frequencies of main mass m1 on k1 with absorber m2 attached by k2."""
    a = m1 * m2
    b = -(m1 * k2 + m2 * (k1 + k2))
    c = k1 * k2
    disc = math.sqrt(b * b - 4 * a * c)
    return math.sqrt((-b - disc) / (2 * a)), math.sqrt((-b + disc) / (2 * a))


@calculator(
    id="vibration_absorber",
    title="Tuned mass damper / vibration absorber: tuning, split frequencies, Den Hartog optimum",
    description="Design of a dynamic vibration absorber (tuned mass damper) of mass m2 added to a main system "
                "m1 on k1. Undamped absorber tuned to the forcing frequency (default: the main natural "
                "frequency): absorber stiffness and the two new natural frequencies either side. Damped absorber "
                "for broadband use: Den Hartog optimum tuning ratio, damping ratio, damping coefficient and the "
                "resulting peak amplification. Den Hartog's damping ratio is referred to c_c = 2 m2 omega_n "
                "(omega_n = sqrt(k1/m1), the MAIN system's natural frequency); the same damper expressed as a "
                "fraction of the absorber's own critical damping 2 sqrt(k2 m2) is optimal_damping_ratio_absorber.",
    inputs=[Input("main_mass", "kg", "main (primary) mass m1", gt=0, aliases=("m1",)),
            Input("main_stiffness", "N/m", "main stiffness k1", gt=0, aliases=("k1",)),
            Input("absorber_mass", "kg", "absorber mass m2", gt=0, aliases=("m2",)),
            Input("tune_frequency", "Hz", "forcing frequency to cancel (undamped absorber)", optional=True, gt=0)],
    outputs=[Output("mass_ratio", "1", "mu = m2 / m1"),
             Output("absorber_stiffness", "N/m", "undamped absorber stiffness k2 = m2 (2 pi f_tune)^2"),
             Output("split_frequency_low", "Hz", "lower natural frequency of the combined 2-DOF system"),
             Output("split_frequency_high", "Hz", "upper natural frequency of the combined 2-DOF system"),
             Output("main_natural_frequency", "Hz", "natural frequency of the main system alone"),
             Output("optimal_tuning_ratio", "1", "Den Hartog f_opt = omega_a / omega_n = 1 / (1 + mu)"),
             Output("optimal_absorber_frequency", "Hz", "optimal absorber natural frequency"),
             Output("optimal_absorber_stiffness", "N/m", "absorber stiffness for optimal tuning"),
             Output("optimal_damping_ratio", "1", "Den Hartog zeta_opt = c_opt / (2 m2 omega_n) = "
                                                  "sqrt(3 mu / (8 (1 + mu)^3)); referred to the MAIN natural "
                                                  "frequency omega_n = sqrt(k1/m1)"),
             Output("optimal_damping_ratio_absorber", "1",
                    "the same optimal damper as a fraction of the absorber's own critical damping: "
                    "c_opt / (2 sqrt(k2_opt m2)) = c_opt / (2 m2 omega_a) = sqrt(3 mu / (8 (1 + mu)))"),
             Output("optimal_damping_coefficient", "N*s/m", "c_opt = 2 zeta_opt m2 omega_n"),
             Output("optimal_peak_amplification", "1",
                    "Den Hartog's closed-form peak X1 k1 / F0 with optimal tuning and damping, sqrt(1 + 2/mu) "
                    "(the exact 2-DOF peak is slightly higher: about +0.1 % at mu = 0.05, +0.4 % at mu = 0.25)")],
    formula=["mu = m2/m1", "k2 = m2 omega_tune^2 (x1 = 0 at omega_tune)",
             "(omega/omega_n)^2 = 1 + mu/2 -/+ sqrt(mu + mu^2/4) when omega_tune = omega_n (general: 2-DOF roots)",
             "omega_n = sqrt(k1/m1), f = omega_a / omega_n, f_opt = 1/(1 + mu), omega_a = f_opt omega_n",
             "c_c = 2 m2 omega_n (Den Hartog's reference), zeta_opt = c_opt / c_c = sqrt(3 mu / (8 (1 + mu)^3))",
             "c_opt = 2 zeta_opt m2 omega_n = 2 sqrt(3 mu / (8 (1 + mu))) m2 omega_a",
             "X1 k1/F0 |max = sqrt(1 + 2/mu)"],
    assumptions=["main system undamped or lightly damped (Den Hartog optimum derived for an undamped primary)",
                 "harmonic force on the main mass", "linear springs and dampers",
                 "Den Hartog's optimum damping is the average of the values that make the response horizontal at "
                 "each of the two fixed points, so it is near-optimal rather than exactly minimax"],
    citations=[R.C_ABSORBER, R.C_DENHARTOG, R.C_ABSORBER_DAMPED],
    confidence="high",
    tags=["vibration absorber", "tuned mass damper", "tmd", "dynamic absorber", "den hartog", "resonance fix",
          "anti resonance"],
    golden=[
        Golden({"main_mass": "100 kg", "main_stiffness": "1e6 N/m", "absorber_mass": "5 kg"},
               {"mass_ratio": 0.05, "absorber_stiffness": 50000.0, "split_frequency_low": 14.23525086834354,
                "split_frequency_high": 17.794063585429427, "optimal_tuning_ratio": 0.9523809523809523,
                "optimal_damping_ratio": 0.12726725805353542, "optimal_absorber_stiffness": 45351.4739229025,
                "optimal_damping_ratio_absorber": 0.1336306209562122,
                "optimal_damping_coefficient": 127.26725805353543, "optimal_peak_amplification": 6.4031242374328485},
               rel_tol=1e-9,
               source="hand (Den Hartog 4e Ch. 3 Sec. 3.3 definitions mu = m/M, Omega_n^2 = K/M, f = omega_a/Omega_n, "
                      "c_c = 2 m Omega_n): Omega_n = 100 rad/s (15.91549 Hz), mu = 0.05; k2 = 5*100^2 = 5e4 N/m; "
                      "(w/wn)^2 = 1.025 -/+ sqrt(0.050625) = 0.8, 1.25 -> 15.91549*0.894427 = 14.23525 Hz, "
                      "15.91549*1.118034 = 17.79406 Hz; f_opt = 1/1.05 = 0.952381; zeta = sqrt(0.15/9.26100) = "
                      "0.127267; k2_opt = 5*95.2381^2 = 45351.5 N/m; c = 2*0.127267*5*100 = 127.267 N*s/m; "
                      "absorber-referenced ratio 127.267/(2*5*95.2381) = 0.133631 = sqrt(0.15/8.4); peak = sqrt(41) "
                      "= 6.40312. Cross-checked against an exact 2-DOF frequency response: peak X1 k1/F0 = 6.408 "
                      "with this c (6.446 with the wrong c = 121.2)", kind="hand"),
        Golden({"main_mass": "100 kg", "main_stiffness": "1e6 N/m", "absorber_mass": "25 kg"},
               {"mass_ratio": 0.25, "optimal_tuning_ratio": 0.8, "optimal_absorber_stiffness": 160000.0,
                "optimal_damping_ratio": 0.21908902300206645, "optimal_damping_ratio_absorber": 0.27386127875258304,
                "optimal_damping_coefficient": 1095.4451150103323, "optimal_peak_amplification": 3.0},
               rel_tol=1e-9,
               source="hand (Den Hartog 4e Ch. 3 Sec. 3.3): mu = 0.25, Omega_n = 100 rad/s; f_opt = 1/1.25 = 0.8 -> "
                      "omega_a = 80 rad/s, k2 = 25*6400 = 1.6e5 N/m; zeta = sqrt(0.75/(8*1.953125)) = sqrt(0.048) = "
                      "0.219089; c = 2*0.219089*25*100 = 1095.445 N*s/m; 1095.445/(2*sqrt(1.6e5*25)) = "
                      "1095.445/4000 = 0.273861 = sqrt(0.075); peak = sqrt(1 + 8) = 3. Exact 2-DOF frequency "
                      "response with this c peaks at 3.012", kind="hand"),
        Golden({"main_mass": "1 kg", "main_stiffness": "1 N/m", "absorber_mass": "1 kg",
                "tune_frequency": "0.15915494309189535 Hz"},
               {"split_frequency_low": 0.09836316430834662, "split_frequency_high": 0.25751810740024195},
               rel_tol=1e-9,
               source="hand: mu = 1, tuned to omega_n = 1 rad/s: (w/wn)^2 = 1.5 -/+ sqrt(1.25) = 0.381966, 2.618034 "
                      "-> w = 0.618034, 1.618034 rad/s = 0.0983632, 0.2575181 Hz", kind="hand"),
    ],
)
def vibration_absorber(main_mass, main_stiffness, absorber_mass, tune_frequency):
    mu = absorber_mass / main_mass
    wn = math.sqrt(main_stiffness / main_mass)
    wt = wn if tune_frequency is None else _TWO_PI * tune_frequency
    k2 = absorber_mass * wt * wt
    w1, w2 = _two_dof_freqs(main_mass, main_stiffness, absorber_mass, k2)
    fopt = 1.0 / (1.0 + mu)
    wa = fopt * wn
    zopt = math.sqrt(3.0 * mu / (8.0 * (1.0 + mu) ** 3))      # Den Hartog: referred to c_c = 2 m2 omega_n
    c_opt = 2.0 * zopt * absorber_mass * wn
    w = []
    if mu > 0.5:
        w.append("mass ratio above 0.5 is unusual for an absorber (typical 0.01-0.25)")
    return {"mass_ratio": mu, "absorber_stiffness": k2, "split_frequency_low": w1 / _TWO_PI,
            "split_frequency_high": w2 / _TWO_PI, "main_natural_frequency": wn / _TWO_PI,
            "optimal_tuning_ratio": fopt, "optimal_absorber_frequency": wa / _TWO_PI,
            "optimal_absorber_stiffness": absorber_mass * wa * wa, "optimal_damping_ratio": zopt,
            "optimal_damping_ratio_absorber": c_opt / (2.0 * absorber_mass * wa),
            "optimal_damping_coefficient": c_opt,
            "optimal_peak_amplification": math.sqrt(1.0 + 2.0 / mu), "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="vibration_amplitude_conversion",
    title="Sinusoidal vibration: convert displacement, velocity, acceleration (peak, rms, pk-pk, g)",
    description="For sinusoidal vibration at frequency f, converts between displacement, velocity and "
                "acceleration amplitudes and between peak, rms and peak-to-peak values (e.g. '0.5 gn peak at "
                "100 Hz' -> mm/s rms, um pk-pk). Give exactly one of displacement, velocity, acceleration and "
                "say which kind of amplitude it is.",
    inputs=[Input("frequency", "Hz", "vibration frequency", gt=0, aliases=("f",)),
            Input("displacement", "m", "displacement amplitude (e.g. '50 um')", optional=True, gt=0),
            Input("velocity", "m/s", "velocity amplitude (e.g. '4.5 mm/s')", optional=True, gt=0),
            Input("acceleration", "m/s^2", "acceleration amplitude (e.g. '2 gn')", optional=True, gt=0),
            Input("amplitude_type", description="what the given value is", default="peak",
                  default_note="peak = zero-to-peak amplitude",
                  choices={"peak": "zero-to-peak", "rms": "root-mean-square", "peak_to_peak": "peak-to-peak"})],
    outputs=[Output("displacement_peak", "m", "displacement amplitude (zero-to-peak)"),
             Output("displacement_peak_to_peak", "m", "displacement peak-to-peak"),
             Output("velocity_peak", "m/s", "velocity amplitude (zero-to-peak)"),
             Output("velocity_rms", "m/s", "velocity rms"),
             Output("acceleration_peak", "m/s^2", "acceleration amplitude (zero-to-peak)"),
             Output("acceleration_rms", "m/s^2", "acceleration rms"),
             Output("acceleration_peak_g", "gn", "acceleration amplitude in g")],
    formula=["omega = 2 pi f", "v = omega x", "a = omega^2 x", "rms = peak / sqrt(2)", "pk-pk = 2 peak"],
    assumptions=["pure sinusoid at a single frequency (not valid for random or multi-tone vibration)"],
    citations=[R.C_VIBCONV, R.C_VIBCONV_HARRIS],
    confidence="high",
    constraints=[Constraint.exactly(1, ["displacement", "velocity", "acceleration"])],
    tags=["vibration conversion", "displacement", "velocity", "acceleration", "g", "rms", "peak to peak",
          "mm/s", "vibration amplitude", "sine vibration", "accelerometer"],
    golden=[
        Golden({"frequency": "100 Hz", "acceleration": "1 gn"},
               {"displacement_peak": 2.484053463915329e-05, "velocity_peak": 0.015607768226721353,
                "velocity_rms": 0.011036358752302603, "displacement_peak_to_peak": 4.968106927830658e-05,
                "acceleration_peak_g": 1.0}, rel_tol=1e-9,
               source="hand: omega = 628.3185 rad/s; x = 9.80665/628.3185^2 = 24.8405 um; v = 9.80665/628.3185 = "
                      "15.6078 mm/s peak = 11.0364 mm/s rms; pk-pk 49.681 um", kind="hand"),
        Golden({"frequency": "50 Hz", "velocity": "10 mm/s", "amplitude_type": "rms"},
               {"velocity_peak": 0.014142135623730952, "displacement_peak": 4.5015815807855306e-05,
                "displacement_peak_to_peak": 9.003163161571061e-05, "acceleration_peak": 4.442882938158367,
                "acceleration_peak_g": 0.45304797644031014}, rel_tol=1e-9,
               source="hand: v_pk = 10*sqrt2 = 14.1421 mm/s; x = 0.0141421/314.159 = 45.0158 um; pk-pk 90.0316 um; "
                      "a = 0.0141421*314.159 = 4.44288 m/s^2 = 0.453048 g", kind="hand"),
    ],
)
def vibration_amplitude_conversion(frequency, displacement, velocity, acceleration, amplitude_type):
    to_peak = {"peak": 1.0, "rms": math.sqrt(2.0), "peak_to_peak": 0.5}[amplitude_type]
    w = _TWO_PI * frequency
    if displacement is not None:
        x = displacement * to_peak
    elif velocity is not None:
        x = velocity * to_peak / w
    else:
        x = acceleration * to_peak / (w * w)
    v = w * x
    a = w * w * x
    s2 = math.sqrt(2.0)
    return {"displacement_peak": x, "displacement_peak_to_peak": 2 * x, "velocity_peak": v, "velocity_rms": v / s2,
            "acceleration_peak": a, "acceleration_rms": a / s2, "acceleration_peak_g": a / constants.G0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="machine_vibration_severity",
    title="Machine vibration severity zone (ISO 10816-1 classes I-IV) from r.m.s. velocity",
    description="Classifies a broad-band r.m.s. vibration velocity measured on a bearing housing into the "
                "ISO 10816-1 evaluation zones A (new), B (acceptable long-term), C (unsatisfactory, plan "
                "action) or D (damage likely) for the machine class (I small motors, II medium, III large rigid "
                "foundation, IV large soft foundation). Typical guide values only.",
    inputs=[Input("velocity_rms", "m/s", "broad-band r.m.s. velocity, 10-1000 Hz (e.g. '3.2 mm/s')", min=0,
                  max=1, aliases=("velocity",)),
            Input("machine_class", description="machine class (row of dynamics_vibration.iso10816_zones)",
                  table="dynamics_vibration.iso10816_zones")],
    outputs=[Output("zone", "text", "evaluation zone A, B, C or D"),
             Output("zone_meaning", "text", "what the zone means"),
             Output("boundary_ab", "mm/s", "A/B boundary for the class"),
             Output("boundary_bc", "mm/s", "B/C boundary for the class"),
             Output("boundary_cd", "mm/s", "C/D boundary for the class")],
    formula=["zone = A if v < A/B; B if v < B/C; C if v < C/D; else D"],
    assumptions=["measurement on non-rotating parts (bearing housings) per ISO 10816-1",
                 "broad-band r.m.s. velocity over 10-1000 Hz", "typical (informative) zone limits; machine-specific "
                 "standards take precedence"],
    citations=[R.C_ISO10816],
    confidence="medium",
    accuracy="guide values from an informative annex; not an acceptance criterion",
    tags=["vibration severity", "iso 10816", "iso 20816", "machine condition", "vibration limit", "mm/s rms",
          "motor vibration", "pump", "fan", "condition monitoring"],
    golden=[
        Golden({"velocity_rms": "3.0 mm/s", "machine_class": "class_II"},
               {"zone": "C", "boundary_bc": 2.8, "boundary_cd": 7.1}, rel_tol=1e-12,
               source="ISO 10816-1:1995 Annex B, Class II: B/C 2.8 mm/s, C/D 7.1 mm/s -> 3.0 mm/s is zone C",
               kind="standard"),
        Golden({"velocity_rms": "0.5 mm/s", "machine_class": "class_I"}, {"zone": "A", "boundary_ab": 0.71},
               rel_tol=1e-12, source="ISO 10816-1:1995 Annex B, Class I: A/B 0.71 mm/s -> 0.5 mm/s is zone A",
               kind="standard"),
        Golden({"velocity_rms": "20 mm/s", "machine_class": "class_IV"}, {"zone": "D"},
               source="ISO 10816-1:1995 Annex B, Class IV: C/D 18 mm/s -> 20 mm/s is zone D", kind="standard"),
    ],
)
def machine_vibration_severity(velocity_rms, machine_class):
    t = get_table("dynamics_vibration.iso10816_zones")
    vals = t.lookup({"machine_class": machine_class}, columns=["ab", "bc", "cd"])["values"]
    ab, bc, cd = vals["ab"]["value"], vals["bc"]["value"], vals["cd"]["value"]
    v = velocity_rms * 1000.0  # mm/s
    meaning = {"A": "newly commissioned machine level",
               "B": "acceptable for unrestricted long-term operation",
               "C": "unsatisfactory for long-term continuous operation; plan remedial action",
               "D": "severe enough to cause damage to the machine"}
    zone = "A" if v < ab else "B" if v < bc else "C" if v < cd else "D"
    return {"zone": zone, "zone_meaning": meaning[zone], "boundary_ab": ab, "boundary_bc": bc, "boundary_cd": cd}
