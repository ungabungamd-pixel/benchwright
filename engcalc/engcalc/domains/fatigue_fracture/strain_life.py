"""Strain-life (local strain) approach: Coffin-Manson-Basquin with Morrow and Smith-Watson-Topper mean-stress
forms, and Neuber's rule for notch-root stress and strain with a Ramberg-Osgood cyclic stress-strain curve.
"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator

from ._refs import DOWLING4, MORROW1968, NEUBER1961, RAMBERG_OSGOOD1943, SWT1970, bisect, bisect_log, cite, shig6


@calculator(
    id="strain_life_coffin_manson",
    title="Strain-life (Coffin-Manson-Basquin): life from strain amplitude, or strain from life",
    description="Total strain amplitude eps_a = (sigma'_f/E)(2N)^b + eps'_f (2N)^c, with optional Morrow "
                "(sigma'_f - sigma_m) or Smith-Watson-Topper (sigma_max eps_a) mean-stress correction. Give "
                "strain_amplitude to get the life, or reversals (2N) to get the strain amplitude.",
    inputs=[
        Input("e_modulus", "MPa", "Young's modulus E", gt=0),
        Input("sigma_f_prime", "MPa", "fatigue strength coefficient sigma'_f", gt=0),
        Input("b", "1", "fatigue strength exponent b", gt=-0.3, lt=0, fix="b is negative, typically -0.05..-0.15"),
        Input("eps_f_prime", "1", "fatigue ductility coefficient eps'_f", gt=0, max=5),
        Input("c", "1", "fatigue ductility exponent c", gt=-1.2, lt=0, fix="c is negative, typically -0.4..-0.8"),
        Input("strain_amplitude", "1", "total strain amplitude eps_a = delta_eps/2 (to get the life)",
              optional=True, gt=0, lt=1),
        Input("reversals", "1", "reversals to failure 2N (to get the strain amplitude)", optional=True, min=1),
        Input("mean_stress_correction", description="mean-stress correction",
              choices={"none": "zero mean stress", "morrow": "Morrow: sigma'_f replaced by sigma'_f - sigma_m",
                       "swt": "Smith-Watson-Topper: sigma_max eps_a (needs sigma_max; life mode only)"},
              default="none", default_note="completely reversed strain cycle"),
        Input("sigma_m", "MPa", "mean stress (Morrow)", default=0.0, default_note="zero mean stress"),
        Input("sigma_max", "MPa", "maximum stress of the cycle (SWT)", optional=True, gt=0),
    ],
    outputs=[Output("reversals_2n", "1", "reversals to failure 2N"),
             Output("cycles_n", "1", "cycles to failure N"),
             Output("strain_amplitude_out", "1", "total strain amplitude", sig=6),
             Output("elastic_strain_amplitude", "1", "elastic part (sigma'_f - sigma_m)/E (2N)^b", sig=6),
             Output("plastic_strain_amplitude", "1", "plastic part eps'_f (2N)^c", sig=6),
             Output("transition_reversals", "1", "transition life 2N_t = (eps'_f E / sigma'_f)^(1/(b - c))")],
    formula=["eps_a = (sigma'_f/E)(2N)^b + eps'_f (2N)^c   (Shigley Eq. 6-3)",
             ("Morrow: eps_a = ((sigma'_f - sigma_m)/E)(2N)^b + eps'_f (2N)^c", cite(MORROW1968, "mean-stress "
                                                                                    "correction of the elastic term")),
             ("SWT: sigma_max eps_a = (sigma'_f^2/E)(2N)^(2b) + sigma'_f eps'_f (2N)^(b+c)", cite(SWT1970, "SWT "
                                                                                                "parameter")),
             "2N_t = (eps'_f E / sigma'_f)^(1/(b - c))"],
    assumptions=["constants from strain-controlled tests of the same material (e.g. SAE J1099)",
                 "uniaxial, constant-amplitude strain cycling at the critical (notch-root) location",
                 "life solved by bisection between 1 and 1e12 reversals"],
    constraints=[Constraint.exactly(1, ["strain_amplitude", "reversals"])],
    citations=[shig6("Sec. 6-5, Eqs. (6-1) to (6-3), pp. 268-270"),
               cite(DOWLING4, "Ch. 14 (strain-based approach; mean-stress effects)")],
    confidence="high",
    tags=["fatigue", "strain life", "coffin manson", "low cycle fatigue", "lcf", "morrow", "swt",
          "smith watson topper", "basquin", "strain amplitude"],
    golden=[
        Golden({"e_modulus": "200 GPa", "sigma_f_prime": "1000 MPa", "b": -0.1, "eps_f_prime": 0.5, "c": -0.6,
                "reversals": 1e4}, {"strain_amplitude_out": 0.00398107, "elastic_strain_amplitude": 0.0019905359,
                                    "transition_reversals": 1e4}, rel_tol=2e-6,
               source="hand: elastic = 1000/200000*1e4^-0.1 = 0.005*0.398107 = 0.00199054; plastic = 0.5*1e4^-0.6 = "
                      "0.00199054; sum = 0.00398107; 2N_t = (0.5*200000/1000)^(1/0.5) = 1e4", kind="hand"),
        Golden({"e_modulus": "200 GPa", "sigma_f_prime": "1000 MPa", "b": -0.1, "eps_f_prime": 0.5, "c": -0.6,
                "strain_amplitude": 0.0013815377}, {"reversals_2n": 1e6, "cycles_n": 5e5}, rel_tol=1e-5,
               source="hand: 2N = 1e6: 0.005*1e6^-0.1 + 0.5*1e6^-0.6 = 0.0012559432 + 0.00012559432 = 0.0013815376",
               kind="hand"),
        Golden({"e_modulus": "200 GPa", "sigma_f_prime": "1000 MPa", "b": -0.1, "eps_f_prime": 0.5, "c": -0.6,
                "reversals": 1e4, "mean_stress_correction": "morrow", "sigma_m": "200 MPa"},
               {"strain_amplitude_out": 0.00358297}, rel_tol=2e-6,
               source="hand: (1000 - 200)/200000*0.398107 + 0.00199054 = 0.00159243 + 0.00199054 = 0.00358297",
               kind="hand"),
        Golden({"e_modulus": "200 GPa", "sigma_f_prime": "1000 MPa", "b": -0.1, "eps_f_prime": 0.5, "c": -0.6,
                "strain_amplitude": 0.004, "mean_stress_correction": "swt", "sigma_max": "396.2233 MPa"},
               {"reversals_2n": 1e4}, rel_tol=1e-5,
               source="hand: at 2N = 1e4: 1000^2/200000*1e4^-0.2 + 1000*0.5*1e4^-0.7 = 0.792447 + 0.792447 = "
                      "1.584893 MPa = sigma_max*eps_a = 396.2233*0.004", kind="hand"),
        Golden({"e_modulus": "200 GPa", "sigma_f_prime": "1000 MPa", "b": -0.1, "eps_f_prime": 0.5, "c": -0.6,
                "strain_amplitude": 0.9}, raises="RangeError", source="strain above the 1-reversal value", kind="hand"),
    ],
)
def strain_life_coffin_manson(e_modulus, sigma_f_prime, b, eps_f_prime, c, strain_amplitude, reversals,
                              mean_stress_correction, sigma_m, sigma_max):
    sfe = sigma_f_prime - (sigma_m if mean_stress_correction == "morrow" else 0.0)
    if sfe <= 0:
        raise RangeError("sigma'_f - sigma_m <= 0", fix="the mean stress must be below sigma'_f")
    t2n = (eps_f_prime * e_modulus / sigma_f_prime) ** (1.0 / (b - c))
    if reversals is not None:
        if mean_stress_correction == "swt":
            raise InputError("SWT is only available in life mode (give strain_amplitude and sigma_max)",
                             field="mean_stress_correction", fix="use 'none' or 'morrow' with reversals")
        el = sfe / e_modulus * reversals ** b
        pl = eps_f_prime * reversals ** c
        return {"reversals_2n": reversals, "cycles_n": reversals / 2.0, "strain_amplitude_out": el + pl,
                "elastic_strain_amplitude": el, "plastic_strain_amplitude": pl, "transition_reversals": t2n}
    if mean_stress_correction == "swt":
        if sigma_max is None:
            raise InputError("SWT needs sigma_max", field="sigma_max", fix="pass the maximum stress of the cycle")
        target = sigma_max * strain_amplitude
        g = lambda x: (sigma_f_prime ** 2 / e_modulus * x ** (2 * b)  # noqa: E731
                       + sigma_f_prime * eps_f_prime * x ** (b + c) - target)
    else:
        g = lambda x: sfe / e_modulus * x ** b + eps_f_prime * x ** c - strain_amplitude  # noqa: E731
    if g(1.0) < 0:
        raise RangeError("the strain (or SWT parameter) exceeds the value at one reversal: failure in the first "
                         "cycle", fix="check the strain amplitude (e.g. 0.004 = 0.4%) and the constants")
    if g(1e12) > 0:
        raise RangeError("life above 1e12 reversals (effectively infinite)", fix="the strain is below the "
                         "practical fatigue limit of this curve")
    x = bisect_log(g, 1.0, 1e12, what="reversals to failure")
    el = sfe / e_modulus * x ** b
    pl = eps_f_prime * x ** c
    return {"reversals_2n": x, "cycles_n": x / 2.0, "strain_amplitude_out": strain_amplitude,
            "elastic_strain_amplitude": el, "plastic_strain_amplitude": pl, "transition_reversals": t2n}


@calculator(
    id="neuber_notch_stress_strain",
    title="Neuber's rule: notch-root stress and strain with a Ramberg-Osgood cyclic curve",
    description="Local (notch-root) stress and strain when the elastic peak Kt*S exceeds yield: Neuber's rule "
                "sigma*eps = (Kt S)^2/E solved together with the cyclic stress-strain curve "
                "eps = sigma/E + (sigma/K')^(1/n'). Use amplitudes with the cyclic curve for strain-life analysis.",
    inputs=[
        Input("kt", "1", "stress concentration factor Kt (or Kf)", min=1, max=20),
        Input("nominal_stress", "MPa", "nominal (net-section, elastic) stress or stress amplitude S", gt=0),
        Input("e_modulus", "MPa", "Young's modulus E", gt=0),
        Input("k_prime", "MPa", "cyclic strength coefficient K' (H')", gt=0),
        Input("n_prime", "1", "cyclic strain-hardening exponent n'", gt=0.02, lt=0.6),
    ],
    outputs=[Output("local_stress", "MPa", "notch-root stress sigma"),
             Output("local_strain", "1", "notch-root total strain eps", sig=6),
             Output("plastic_strain", "1", "plastic part (sigma/K')^(1/n')", sig=6),
             Output("elastic_peak_stress", "MPa", "linear-elastic peak Kt S (for comparison)")],
    formula=[("sigma eps = (Kt S)^2 / E", cite(NEUBER1961, "Neuber's rule")),
             ("eps = sigma/E + (sigma/K')^(1/n')", cite(RAMBERG_OSGOOD1943, "three-parameter stress-strain curve"))],
    assumptions=["nominal section remains elastic", "uniaxial stress at the notch root (plane stress)",
                 "Neuber's rule tends to overestimate the local strain somewhat (conservative)"],
    citations=[cite(DOWLING4, "Ch. 14 (notch strain analysis with Neuber's rule)")],
    confidence="high",
    tags=["fatigue", "neuber", "notch", "local strain", "ramberg osgood", "cyclic stress strain", "strain life",
          "plasticity"],
    golden=[
        Golden({"kt": 2, "nominal_stress": "290.64242 MPa", "e_modulus": "200 GPa", "k_prime": "1000 MPa",
                "n_prime": 0.15}, {"local_stress": 400.0, "local_strain": 0.00422365}, rel_tol=1e-6,
               source="hand (inverse check): sigma = 400 MPa: eps = 400/200000 + 0.4^(1/0.15) = 0.002 + 0.00222365 = "
                      "0.00422365; Kt S = sqrt(400*0.00422365*200000) = 581.28485 -> S = 290.64242 MPa", kind="hand"),
        Golden({"kt": 2, "nominal_stress": "50.010771 MPa", "e_modulus": "200 GPa", "k_prime": "1000 MPa",
                "n_prime": 0.15}, {"local_stress": 100.0}, rel_tol=1e-6,
               source="hand: sigma = 100: eps = 0.0005 + 0.1^6.6667 = 0.000500215; Kt S = sqrt(100*0.000500215*2e5) "
                      "= 100.02154 -> S = 50.010771 MPa", kind="hand"),
    ],
)
def neuber_notch_stress_strain(kt, nominal_stress, e_modulus, k_prime, n_prime):
    ks = kt * nominal_stress
    target = ks * ks / e_modulus
    curve = lambda s: s / e_modulus + (s / k_prime) ** (1.0 / n_prime)  # noqa: E731
    sig = bisect(lambda s: s * curve(s) - target, 0.0, ks, tol=1e-15, what="notch-root stress")
    eps = curve(sig)
    return {"local_stress": sig, "local_strain": eps, "plastic_strain": (sig / k_prime) ** (1.0 / n_prime),
            "elastic_peak_stress": ks}
