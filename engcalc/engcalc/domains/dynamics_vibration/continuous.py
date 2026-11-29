"""Continuous systems: Euler-Bernoulli beams (tabulated frequency parameters), taut strings / belt spans,
axial and torsional rod modes, and thin plates (SSSS rectangle exact, circular plates by exact frequency
equations, tabulated plate parameters)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, get_table

from . import _refs as R
from ._num import bessel_i, bessel_j, bracket_roots

_TWO_PI = 2.0 * math.pi

_BOUNDARIES = {
    "clamped_free": "cantilever: clamped at one end, free at the other",
    "free_free": "free at both ends (unsupported bar, e.g. hanging on soft cords)",
    "clamped_clamped": "clamped (built-in) at both ends",
    "pinned_pinned": "simply supported (pinned) at both ends; also a shaft in two self-aligning bearings",
    "clamped_pinned": "clamped at one end, pinned at the other",
    "free_pinned": "free at one end, pinned at the other (elastic modes only)",
    "clamped_sliding": "clamped at one end, sliding (guided: zero slope) at the other",
    "free_sliding": "free at one end, sliding (guided) at the other (elastic modes only)",
    "pinned_sliding": "pinned at one end, sliding (guided) at the other",
}


@calculator(
    id="beam_natural_frequency",
    title="Natural frequencies of a uniform beam (Euler-Bernoulli), modes 1-5, any end conditions",
    description="Bending natural frequency of a uniform slender beam, bar, shaft or PCB strip: "
                "f_n = lambda_n^2 / (2 pi L^2) sqrt(E I / m), with lambda_n from table "
                "dynamics_vibration.beam_modes (cantilever, free-free, clamped, pinned, sliding ends). Also the "
                "first critical (whirling) speed of a uniform shaft in two simple bearings (pinned_pinned). Give "
                "the section properties directly; for a rectangular/round section from dimensions use "
                "dynamics_vibration.beam_natural_frequency_section.",
    inputs=[Input("boundary", description="end conditions", choices=_BOUNDARIES),
            Input("mode", "1", "mode number 1-5", integer=True, min=1, max=5, default=1,
                  default_note="1 = fundamental mode"),
            Input("youngs_modulus", "Pa", "Young's modulus E", gt=0, aliases=("e",)),
            Input("second_moment", "m^4", "area moment of inertia I about the bending axis", gt=0,
                  aliases=("i", "area_moment")),
            Input("mass_per_length", "kg/m", "mass per unit length m = rho A", gt=0, aliases=("mu",)),
            Input("length", "m", "span length", gt=0, aliases=("l",))],
    outputs=[Output("natural_frequency", "Hz", "natural frequency of the mode"),
             Output("omega_n", "rad/s", "natural angular frequency"),
             Output("critical_speed_rpm", "rpm", "the same frequency as a shaft speed (whirling critical speed for "
                    "pinned_pinned shafts)"),
             Output("lambda_n", "1", "frequency parameter beta_n L used")],
    formula=["omega_n = lambda_n^2 sqrt(E I / (m L^4))", "f_n = omega_n / (2 pi)",
             "lambda_n from the frequency equation of the end conditions (table dynamics_vibration.beam_modes)"],
    assumptions=["Euler-Bernoulli beam: slender (L > ~10 x depth), shear deformation and rotary inertia "
                 "neglected", "uniform section and material", "small amplitude, linear elastic", "no axial load"],
    citations=[R.C_BLEVINS_BEAM, R.C_BEAM_CONT, R.C_SHAFT_CRIT],
    confidence="high",
    tags=["beam natural frequency", "cantilever", "free free", "simply supported", "clamped beam", "bending mode",
          "shaft critical speed", "whirling", "euler bernoulli", "resonance", "bar", "pcb strip", "mode shape"],
    golden=[
        Golden({"boundary": "clamped_free", "mode": 1, "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "mass_per_length": "1 kg/m", "length": "1 m"},
               {"lambda_n": 1.87510407, "omega_n": 157.2409830058703, "natural_frequency": 25.025679702012972},
               rel_tol=1e-7,
               source="Blevins (1979) Table 8-1: cantilever lambda_1 = 1.87510407; hand: sqrt(EI/(m L^4)) = "
                      "sqrt(2000) = 44.72136; w = 3.5160153*44.72136 = 157.2410 rad/s = 25.0257 Hz", kind="published"),
        Golden({"boundary": "pinned_pinned", "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "mass_per_length": "1 kg/m", "length": "1 m"},
               {"omega_n": 441.3821270373381, "natural_frequency": 70.24814731040726}, rel_tol=1e-7,
               source="hand: simply supported lambda_1 = pi: w = pi^2*44.72136 = 441.382 rad/s = 70.2481 Hz",
               kind="hand"),
        Golden({"boundary": "free_free", "mode": 2, "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "mass_per_length": "1 kg/m", "length": "1 m"}, {"lambda_n": 7.85320462}, rel_tol=1e-8,
               source="Blevins (1979) Table 8-1: free-free lambda_2 = 7.85320462", kind="published"),
        Golden({"boundary": "clamped_free", "mode": 6, "youngs_modulus": "200 GPa", "second_moment": "1e-8 m^4",
                "mass_per_length": "1 kg/m", "length": "1 m"}, raises="RangeError",
               source="only modes 1-5 are tabulated -> refused", kind="hand"),
    ],
)
def beam_natural_frequency(boundary, mode, youngs_modulus, second_moment, mass_per_length, length):
    lam = get_table("dynamics_vibration.beam_modes").value("lambda_n", {"boundary": boundary, "mode": mode})
    wn = lam * lam * math.sqrt(youngs_modulus * second_moment / (mass_per_length * length ** 4))
    return {"natural_frequency": wn / _TWO_PI, "omega_n": wn, "critical_speed_rpm": wn * 60.0 / _TWO_PI,
            "lambda_n": lam}


# ------------------------------------------------------------------------------------------------------------
_SECTIONS = {
    "rectangle": "solid rectangle width x height (height = dimension in the bending direction)",
    "circle": "solid round bar of diameter d",
    "tube": "round tube, outer diameter d, inner diameter d_inner",
    "rectangular_tube": "rectangular hollow section width x height with uniform wall thickness",
}


@calculator(
    id="beam_natural_frequency_section",
    title="Beam natural frequency from material and section dimensions (rectangle, rod, tube)",
    description="Bending natural frequency of a uniform beam with a rectangular, round, tube or rectangular-"
                "tube section, from E, density and dimensions (e.g. an aluminium bar, a carbon tube boom, a "
                "steel shaft, a PCB strip). Computes I, A and m = rho A, then uses the tabulated lambda_n.",
    inputs=[Input("boundary", description="end conditions", choices=_BOUNDARIES),
            Input("mode", "1", "mode number 1-5", integer=True, min=1, max=5, default=1,
                  default_note="1 = fundamental mode"),
            Input("youngs_modulus", "Pa", "Young's modulus E", gt=0, aliases=("e",)),
            Input("density", "kg/m^3", "material density", gt=0, max=25000, aliases=("rho",)),
            Input("length", "m", "span length", gt=0, aliases=("l",)),
            Input("section", description="cross-section shape", choices=_SECTIONS),
            Input("width", "m", "section width (rectangle, rectangular tube)", optional=True, gt=0, aliases=("b",)),
            Input("height", "m", "section height in the bending direction (rectangle, rectangular tube)",
                  optional=True, gt=0, aliases=("h", "thickness")),
            Input("diameter", "m", "outer diameter (circle, tube)", optional=True, gt=0, aliases=("d",)),
            Input("inner_diameter", "m", "inner diameter (tube)", optional=True, gt=0),
            Input("wall", "m", "wall thickness (rectangular tube)", optional=True, gt=0)],
    outputs=[Output("natural_frequency", "Hz", "natural frequency of the mode"),
             Output("omega_n", "rad/s", "natural angular frequency"),
             Output("second_moment", "m^4", "area moment of inertia I of the section"),
             Output("area", "m^2", "cross-section area A"), Output("mass_per_length", "kg/m", "rho A"),
             Output("lambda_n", "1", "frequency parameter used")],
    formula=["rectangle: I = b h^3 / 12, A = b h", "circle: I = pi d^4 / 64, A = pi d^2 / 4",
             "tube: I = pi (d^4 - d_i^4) / 64, A = pi (d^2 - d_i^2) / 4",
             "rectangular tube: I = (b h^3 - (b - 2t)(h - 2t)^3) / 12",
             "omega_n = lambda_n^2 sqrt(E I / (rho A L^4))"],
    assumptions=["Euler-Bernoulli beam (slender, shear and rotary inertia neglected)", "uniform homogeneous section",
                 "bending about the axis perpendicular to 'height'"],
    citations=[R.C_BLEVINS_BEAM, R.C_BEAM_CONT],
    confidence="high",
    tags=["beam natural frequency", "cantilever", "bar", "tube", "rod", "rectangular section", "aluminium",
          "steel", "carbon tube", "boom", "shaft", "resonance"],
    golden=[
        Golden({"boundary": "clamped_free", "youngs_modulus": "69 GPa", "density": "2700 kg/m^3", "length": "0.3 m",
                "section": "rectangle", "width": "20 mm", "height": "5 mm"},
               {"second_moment": 2.0833333333333336e-10, "mass_per_length": 0.27,
                "natural_frequency": 45.36808199160643}, rel_tol=1e-7,
               source="hand: I = 0.02*0.005^3/12 = 2.08333e-10 m^4; m = 2700*1e-4 = 0.27 kg/m; sqrt(EI/(m L^4)) = "
                      "sqrt(14.375/0.002187) = 81.0736; f = 3.5160153*81.0736/(2 pi) = 45.3681 Hz", kind="hand"),
        Golden({"boundary": "pinned_pinned", "youngs_modulus": "200 GPa", "density": "7850 kg/m^3", "length": "1 m",
                "section": "circle", "diameter": "10 mm"},
               {"second_moment": 4.908738521234052e-10, "natural_frequency": 19.82166149379452}, rel_tol=1e-7,
               source="hand: I = pi*0.01^4/64 = 4.90874e-10; m = 7850*7.85398e-5 = 0.616538 kg/m; sqrt(EI/m) = "
                      "12.61886; f = pi^2*12.61886/(2 pi) = 19.8217 Hz", kind="hand"),
        Golden({"boundary": "clamped_free", "youngs_modulus": "69 GPa", "density": "2700 kg/m^3", "length": "0.3 m",
                "section": "rectangle", "width": "20 mm"}, raises="InputError",
               source="rectangle without height -> refused", kind="hand"),
    ],
)
def beam_natural_frequency_section(boundary, mode, youngs_modulus, density, length, section, width, height,
                                   diameter, inner_diameter, wall):
    def need(**kw):
        miss = [k for k, v in kw.items() if v is None]
        if miss:
            raise InputError(f"section {section!r} needs {', '.join(kw)}; missing {', '.join(miss)}",
                             fix=f"give {', '.join(kw)} with units", field=miss[0])
    if section == "rectangle":
        need(width=width, height=height)
        i = width * height ** 3 / 12.0
        a = width * height
    elif section == "circle":
        need(diameter=diameter)
        i = math.pi * diameter ** 4 / 64.0
        a = math.pi * diameter ** 2 / 4.0
    elif section == "tube":
        need(diameter=diameter, inner_diameter=inner_diameter)
        if inner_diameter >= diameter:
            raise RangeError("inner_diameter must be smaller than diameter", fix="check the tube dimensions",
                             field="inner_diameter")
        i = math.pi * (diameter ** 4 - inner_diameter ** 4) / 64.0
        a = math.pi * (diameter ** 2 - inner_diameter ** 2) / 4.0
    else:
        need(width=width, height=height, wall=wall)
        if 2 * wall >= min(width, height):
            raise RangeError("wall thickness must be less than half the width and height",
                             fix="check the section dimensions", field="wall")
        i = (width * height ** 3 - (width - 2 * wall) * (height - 2 * wall) ** 3) / 12.0
        a = width * height - (width - 2 * wall) * (height - 2 * wall)
    mu = density * a
    res = beam_natural_frequency.compute(boundary=boundary, mode=mode, youngs_modulus=youngs_modulus,
                                         second_moment=i, mass_per_length=mu, length=length)
    w = []
    depth = height if height is not None else diameter
    if depth is not None and length < 10.0 * depth:
        w.append(f"L/depth = {length / depth:.1f} < 10: shear and rotary inertia lower the true frequency "
                 "(Timoshenko effects); the Euler-Bernoulli result is high")
    return {"natural_frequency": res["natural_frequency"], "omega_n": res["omega_n"], "second_moment": i,
            "area": a, "mass_per_length": mu, "lambda_n": res["lambda_n"], "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="string_belt_frequency",
    title="Taut string / belt span: natural frequency from tension, or tension from frequency",
    description="Transverse vibration of a taut string, cable, wire or belt span between two fixed points: "
                "f_n = n / (2 L) sqrt(T / mu). Give the tension to get the frequency, or a measured (plucked) "
                "frequency to get the tension - the sonic method used to set timing-belt tension (3D printers, "
                "CNC, cars).",
    inputs=[Input("length", "m", "free span length between the fixed points / pulley tangents", gt=0,
                  aliases=("span", "l")),
            Input("mass_per_length", "kg/m", "mass per unit length of the string/belt (e.g. '0.012 kg/m')", gt=0,
                  aliases=("mu", "linear_density")),
            Input("tension", "N", "tension", optional=True, gt=0, aliases=("t",)),
            Input("frequency", "Hz", "measured natural frequency of mode n", optional=True, gt=0, aliases=("f",)),
            Input("mode", "1", "mode number n (1 = fundamental)", integer=True, min=1, max=100, default=1,
                  default_note="1 = fundamental (one half-wave)")],
    outputs=[Output("frequency", "Hz", "natural frequency of mode n"), Output("tension", "N", "tension"),
             Output("wave_speed", "m/s", "transverse wave speed sqrt(T / mu)"),
             Output("fundamental_frequency", "Hz", "fundamental frequency (n = 1)")],
    formula=["c = sqrt(T / mu)", "f_n = n c / (2 L)", "T = mu (2 L f_n / n)^2"],
    assumptions=["perfectly flexible string (bending stiffness neglected: fine for long thin belts/wires)",
                 "fixed ends", "small amplitude", "belt running speed effects neglected (measure stationary)"],
    citations=[R.C_STRING, R.C_STRING_HRW],
    confidence="high",
    constraints=[Constraint.exactly(1, ["tension", "frequency"])],
    tags=["string", "belt tension", "timing belt", "gt2", "sonic tension", "cable", "wire", "guitar string",
          "pluck frequency", "belt frequency", "3d printer belt"],
    golden=[
        Golden({"length": "0.5 m", "mass_per_length": "0.01 kg/m", "tension": "100 N"},
               {"wave_speed": 100.0, "frequency": 100.0}, rel_tol=1e-12,
               source="hand: c = sqrt(100/0.01) = 100 m/s; f1 = 100/(2*0.5) = 100 Hz", kind="hand"),
        Golden({"length": "0.5 m", "mass_per_length": "0.01 kg/m", "frequency": "200 Hz", "mode": 2},
               {"tension": 100.0, "fundamental_frequency": 100.0}, rel_tol=1e-12,
               source="hand: T = 0.01*(2*0.5*200/2)^2 = 0.01*100^2 = 100 N", kind="hand"),
    ],
)
def string_belt_frequency(length, mass_per_length, tension, frequency, mode):
    if tension is None:
        tension = mass_per_length * (2.0 * length * frequency / mode) ** 2
    c = math.sqrt(tension / mass_per_length)
    f1 = c / (2.0 * length)
    return {"frequency": mode * f1, "tension": tension, "wave_speed": c, "fundamental_frequency": f1}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="rod_axial_torsional_frequency",
    title="Axial (longitudinal) or torsional natural frequencies of a uniform rod or shaft",
    description="Natural frequencies of longitudinal (axial, using E) or torsional (circular shafts, using G) "
                "waves in a uniform rod of length L with fixed or free ends: f_n = n c/(2L) for fixed-fixed or "
                "free-free, (2n - 1) c/(4L) for fixed-free, c = sqrt(modulus / density).",
    inputs=[Input("wave", description="vibration type",
                  choices={"axial": "longitudinal (use Young's modulus E)",
                           "torsional": "torsional, circular section only (use shear modulus G)"}),
            Input("modulus", "Pa", "E for axial, G for torsional", gt=0, aliases=("e", "g_modulus")),
            Input("density", "kg/m^3", "material density", gt=0, max=25000, aliases=("rho",)),
            Input("length", "m", "rod length", gt=0, aliases=("l",)),
            Input("boundary", description="end conditions",
                  choices={"fixed_fixed": "both ends fixed", "free_free": "both ends free",
                           "fixed_free": "one end fixed, one free"}),
            Input("mode", "1", "mode number n", integer=True, min=1, max=1000, default=1,
                  default_note="1 = fundamental")],
    outputs=[Output("natural_frequency", "Hz", "natural frequency of mode n"),
             Output("wave_speed", "m/s", "wave speed sqrt(modulus / density)"),
             Output("omega_n", "rad/s", "natural angular frequency")],
    formula=["c = sqrt(E / rho) (axial) or sqrt(G / rho) (torsional)",
             "fixed-fixed / free-free: f_n = n c / (2 L)", "fixed-free: f_n = (2 n - 1) c / (4 L)"],
    assumptions=["uniform rod; wavelength much longer than the section size (no lateral inertia effects)",
                 "torsional formula valid for circular (solid or tube) sections only"],
    citations=[R.C_ROD],
    confidence="high",
    tags=["axial vibration", "longitudinal vibration", "torsional vibration", "rod", "bar", "shaft",
          "speed of sound in solid", "wave speed", "resonance", "ultrasonic horn"],
    golden=[
        Golden({"wave": "axial", "modulus": "200 GPa", "density": "7850 kg/m^3", "length": "1 m",
                "boundary": "free_free"},
               {"wave_speed": 5047.544651250688, "natural_frequency": 2523.772325625344}, rel_tol=1e-12,
               source="hand: c = sqrt(200e9/7850) = 5047.545 m/s; f1 = c/2 = 2523.77 Hz", kind="hand"),
        Golden({"wave": "axial", "modulus": "200 GPa", "density": "7850 kg/m^3", "length": "1 m",
                "boundary": "fixed_free"}, {"natural_frequency": 1261.886162812672}, rel_tol=1e-12,
               source="hand: f1 = c/(4L) = 5047.545/4 = 1261.886 Hz", kind="hand"),
        Golden({"wave": "torsional", "modulus": "80 GPa", "density": "7850 kg/m^3", "length": "1 m",
                "boundary": "fixed_fixed", "mode": 2}, {"natural_frequency": 3192.347537870489}, rel_tol=1e-12,
               source="hand: c = sqrt(80e9/7850) = 3192.348 m/s; f2 = 2c/(2L) = 3192.348 Hz", kind="hand"),
    ],
)
def rod_axial_torsional_frequency(wave, modulus, density, length, boundary, mode):
    c = math.sqrt(modulus / density)
    if boundary == "fixed_free":
        f = (2 * mode - 1) * c / (4.0 * length)
    else:
        f = mode * c / (2.0 * length)
    return {"natural_frequency": f, "wave_speed": c, "omega_n": _TWO_PI * f}


# ------------------------------------------------------------------------------------------------------------
def _plate_d(e, h, nu):
    return e * h ** 3 / (12.0 * (1.0 - nu * nu))


@calculator(
    id="rectangular_plate_ss_frequency",
    title="Simply supported rectangular plate natural frequency (exact, any mode m x n)",
    description="Natural frequency of a thin rectangular plate simply supported on all four edges (exact Navier "
                "solution): omega_mn = pi^2 (m^2/a^2 + n^2/b^2) sqrt(D / (rho h)). Useful for panels, covers, "
                "PCBs in edge guides, enclosure walls.",
    inputs=[Input("a", "m", "plate side length a", gt=0, aliases=("length",)),
            Input("b", "m", "plate side length b", gt=0, aliases=("width",)),
            Input("thickness", "m", "plate thickness h", gt=0, aliases=("h",)),
            Input("youngs_modulus", "Pa", "Young's modulus E", gt=0, aliases=("e",)),
            Input("poisson_ratio", "1", "Poisson's ratio nu", min=0, lt=0.5, aliases=("nu",)),
            Input("density", "kg/m^3", "material density", gt=0, max=25000, aliases=("rho",)),
            Input("m", "1", "number of half-waves along a", integer=True, min=1, max=50, default=1,
                  default_note="1 = fundamental"),
            Input("n", "1", "number of half-waves along b", integer=True, min=1, max=50, default=1,
                  default_note="1 = fundamental")],
    outputs=[Output("natural_frequency", "Hz", "natural frequency of mode (m, n)"),
             Output("omega_n", "rad/s", "natural angular frequency"),
             Output("flexural_rigidity", "N*m", "plate flexural rigidity D"),
             Output("lambda_sq", "1", "frequency parameter omega a^2 sqrt(rho h / D)")],
    formula=["D = E h^3 / (12 (1 - nu^2))", "omega_mn = pi^2 (m^2 / a^2 + n^2 / b^2) sqrt(D / (rho h))",
             "lambda^2 = pi^2 (m^2 + n^2 (a/b)^2)"],
    assumptions=["thin plate (h < ~a/20), Kirchhoff theory", "isotropic homogeneous material",
                 "all four edges simply supported (no rotational restraint)", "no in-plane loads"],
    citations=[R.C_PLATE_SS, R.C_PLATE_BLEVINS],
    confidence="high",
    tags=["plate natural frequency", "panel", "simply supported plate", "pcb vibration", "enclosure panel",
          "sheet", "rectangular plate", "drum"],
    golden=[
        Golden({"a": "0.5 m", "b": "0.5 m", "thickness": "2 mm", "youngs_modulus": "200 GPa",
                "poisson_ratio": 0.3, "density": "7850 kg/m^3"},
               {"lambda_sq": 19.7392088, "flexural_rigidity": 146.5201465201465,
                "natural_frequency": 38.38916889371349}, rel_tol=1e-7,
               source="Leissa (1969) Sec. 4.1: square SSSS plate lambda^2 = 2 pi^2 = 19.7392; hand: D = 200e9*8e-9/"
                      "(12*0.91) = 146.520 N*m; sqrt(D/(rho h)) = sqrt(146.520/15.7) = 3.054913; f = 19.7392/0.25*"
                      "3.054913/(2 pi) = 38.3892 Hz", kind="published"),
        Golden({"a": "1 m", "b": "0.5 m", "thickness": "2 mm", "youngs_modulus": "200 GPa",
                "poisson_ratio": 0.3, "density": "7850 kg/m^3", "m": 2},
               {"lambda_sq": 78.95683520871486}, rel_tol=1e-9,
               source="hand: lambda^2 = pi^2 (2^2 + 1^2*(1/0.5)^2) = 8 pi^2 = 78.9568", kind="hand"),
    ],
)
def rectangular_plate_ss_frequency(a, b, thickness, youngs_modulus, poisson_ratio, density, m, n):
    d = _plate_d(youngs_modulus, thickness, poisson_ratio)
    q = math.sqrt(d / (density * thickness))
    wn = math.pi ** 2 * ((m / a) ** 2 + (n / b) ** 2) * q
    w = []
    if thickness > min(a, b) / 20.0:
        w.append("plate is not thin (h > side/20): Kirchhoff theory over-estimates the frequency")
    return {"natural_frequency": wn / _TWO_PI, "omega_n": wn, "flexural_rigidity": d,
            "lambda_sq": math.pi ** 2 * (m * m + n * n * (a / b) ** 2), "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
def _circ_freq_eq(edge, n, nu):
    if edge == "clamped":
        return lambda x: bessel_j(n, x) * bessel_i(n + 1, x) + bessel_i(n, x) * bessel_j(n + 1, x)
    k = 2.0 / (1.0 - nu)
    return lambda x: (bessel_j(n + 1, x) * bessel_i(n, x) + bessel_i(n + 1, x) * bessel_j(n, x)
                      - k * x * bessel_j(n, x) * bessel_i(n, x))


@calculator(
    id="circular_plate_frequency",
    title="Circular plate natural frequencies (clamped or simply supported edge), exact",
    description="Natural frequency of a thin solid circular plate (diaphragm, speaker/buzzer disc, round cover, "
                "window) with a clamped or simply supported edge, for n nodal diameters (0-3) and s nodal "
                "circles (0-2), from the exact Bessel-function frequency equations solved numerically.",
    inputs=[Input("radius", "m", "plate radius a", gt=0, aliases=("a",)),
            Input("thickness", "m", "plate thickness h", gt=0, aliases=("h",)),
            Input("youngs_modulus", "Pa", "Young's modulus E", gt=0, aliases=("e",)),
            Input("poisson_ratio", "1", "Poisson's ratio nu", min=0, lt=0.5, aliases=("nu",)),
            Input("density", "kg/m^3", "material density", gt=0, max=25000, aliases=("rho",)),
            Input("edge", description="edge condition",
                  choices={"clamped": "edge built in (zero slope)", "simply_supported": "edge pinned (zero moment)"}),
            Input("nodal_diameters", "1", "number of nodal diameters n", integer=True, min=0, max=3, default=0,
                  default_note="0 = axisymmetric mode"),
            Input("nodal_circles", "1", "number of interior nodal circles s", integer=True, min=0, max=2,
                  default=0, default_note="0 = fundamental of that n")],
    outputs=[Output("natural_frequency", "Hz", "natural frequency"), Output("omega_n", "rad/s", "angular frequency"),
             Output("lambda_sq", "1", "frequency parameter lambda^2 = omega a^2 sqrt(rho h / D)"),
             Output("flexural_rigidity", "N*m", "plate flexural rigidity D")],
    formula=["clamped: J_n(lam) I_(n+1)(lam) + I_n(lam) J_(n+1)(lam) = 0",
             "simply supported: J_(n+1)/J_n + I_(n+1)/I_n = 2 lam / (1 - nu)",
             "omega = lam^2 / a^2 sqrt(D / (rho h)), D = E h^3 / (12 (1 - nu^2))",
             ("J_n, I_n by power series", R.C_BESSEL_J), ("I_n power series", R.C_BESSEL_I)],
    assumptions=["thin plate (h < ~a/10), Kirchhoff theory", "isotropic, uniform thickness", "no in-plane tension"],
    citations=[R.C_PLATE_CIRC, R.C_PLATE_BLEVINS],
    confidence="high",
    tags=["circular plate", "diaphragm", "disc", "membrane", "piezo buzzer", "speaker", "round plate",
          "natural frequency", "clamped plate", "bessel"],
    golden=[
        Golden({"radius": "0.1 m", "thickness": "2 mm", "youngs_modulus": "200 GPa", "poisson_ratio": 0.3,
                "density": "7850 kg/m^3", "edge": "clamped"}, {"lambda_sq": 10.2158}, rel_tol=5e-6,
               source="Leissa (1969) Table 2.1: clamped circular plate, fundamental lambda^2 = 10.2158",
               kind="published"),
        Golden({"radius": "0.1 m", "thickness": "2 mm", "youngs_modulus": "200 GPa", "poisson_ratio": 0.3,
                "density": "7850 kg/m^3", "edge": "clamped", "nodal_diameters": 1}, {"lambda_sq": 21.26},
               rel_tol=2.5e-4, source="Leissa (1969) Table 2.1: clamped circular plate, 1 nodal diameter "
                                      "lambda^2 = 21.26", kind="published"),
        Golden({"radius": "0.1 m", "thickness": "2 mm", "youngs_modulus": "200 GPa", "poisson_ratio": 0.3,
                "density": "7850 kg/m^3", "edge": "clamped", "nodal_circles": 1}, {"lambda_sq": 39.771},
               rel_tol=2e-5, source="Leissa (1969) Table 2.1: clamped circular plate, 1 nodal circle "
                                    "lambda^2 = 39.771", kind="published"),
        Golden({"radius": "0.1 m", "thickness": "2 mm", "youngs_modulus": "200 GPa", "poisson_ratio": 0.3,
                "density": "7850 kg/m^3", "edge": "clamped"}, {"natural_frequency": 496.6980724221289},
               rel_tol=1e-7, source="hand: D = 146.5201 N*m, sqrt(D/(rho h)) = 3.054913; f = 10.215826/0.01*3.054913/"
                                    "(2 pi) = 496.698 Hz", kind="hand"),
        Golden({"radius": "0.1 m", "thickness": "2 mm", "youngs_modulus": "200 GPa", "poisson_ratio": 0.3,
                "density": "7850 kg/m^3", "edge": "simply_supported"}, {"lambda_sq": 4.935149042574905},
               rel_tol=1e-8,
               source="hand: at lam = 2.2215195 (lam^2 = 4.935149): J0 = 0.0984318, J1 = 0.5528129, I0 = 2.6707431, "
                      "I1 = 1.9523017 -> J1/J0 + I1/I0 = 5.616201 + 0.730998 = 6.347199 = 2*2.2215195/0.7", kind="hand"),
    ],
)
def circular_plate_frequency(radius, thickness, youngs_modulus, poisson_ratio, density, edge, nodal_diameters,
                             nodal_circles):
    f = _circ_freq_eq(edge, nodal_diameters, poisson_ratio)
    roots = bracket_roots(f, 0.5, 20.0, nodal_circles + 1, step=0.01)
    if len(roots) <= nodal_circles:
        raise RangeError("mode not found in the search range", fix="use fewer nodal circles/diameters",
                         field="nodal_circles")
    lam = roots[nodal_circles]
    d = _plate_d(youngs_modulus, thickness, poisson_ratio)
    wn = lam * lam / radius ** 2 * math.sqrt(d / (density * thickness))
    w = []
    if thickness > radius / 5.0:
        w.append("plate is not thin (h > a/5): Kirchhoff theory over-estimates the frequency")
    return {"natural_frequency": wn / _TWO_PI, "omega_n": wn, "lambda_sq": lam * lam, "flexural_rigidity": d,
            "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="plate_frequency_tabulated",
    title="Plate natural frequency from a tabulated parameter (square CCCC, cantilever, ...)",
    description="Natural frequency of a thin plate whose frequency parameter lambda^2 is tabulated in "
                "dynamics_vibration.plate_frequency_parameters (square plates clamped all round or cantilevered, "
                "SSSS square modes, clamped circular modes): omega = lambda^2 / a^2 sqrt(D / (rho h)), a = side "
                "length (square) or radius (circular).",
    inputs=[Input("plate_case", description="plate case (row of dynamics_vibration.plate_frequency_parameters)",
                  table="dynamics_vibration.plate_frequency_parameters"),
            Input("a", "m", "side length (square) or radius (circular plate)", gt=0, aliases=("length", "radius")),
            Input("thickness", "m", "plate thickness h", gt=0, aliases=("h",)),
            Input("youngs_modulus", "Pa", "Young's modulus E", gt=0, aliases=("e",)),
            Input("poisson_ratio", "1", "Poisson's ratio nu", min=0, lt=0.5, aliases=("nu",)),
            Input("density", "kg/m^3", "material density", gt=0, max=25000, aliases=("rho",))],
    outputs=[Output("natural_frequency", "Hz", "natural frequency"), Output("omega_n", "rad/s", "angular frequency"),
             Output("lambda_sq", "1", "tabulated frequency parameter used"),
             Output("flexural_rigidity", "N*m", "plate flexural rigidity D")],
    formula=["D = E h^3 / (12 (1 - nu^2))", "omega = lambda^2 / a^2 sqrt(D / (rho h))"],
    assumptions=["thin isotropic plate (Kirchhoff)", "edge conditions exactly as tabulated",
                 "the Poisson ratio of the tabulated value (see table) for nu-dependent cases"],
    citations=[R.C_PLATE_BLEVINS, R.C_PLATE_CIRC, R.C_PLATE_SS],
    confidence="high",
    tags=["plate natural frequency", "square plate", "clamped plate", "cantilever plate", "panel", "pcb",
          "frequency parameter"],
    golden=[
        Golden({"plate_case": "square_ssss_m1_n1", "a": "0.5 m", "thickness": "2 mm", "youngs_modulus": "200 GPa",
                "poisson_ratio": 0.3, "density": "7850 kg/m^3"}, {"natural_frequency": 38.38916889371349},
               rel_tol=1e-5, source="hand: same plate as the SSSS calculator: 19.7392/0.25*3.054913/(2 pi) = 38.389 Hz",
               kind="hand"),
        Golden({"plate_case": "circular_clamped_n0_s0", "a": "0.1 m", "thickness": "2 mm",
                "youngs_modulus": "200 GPa", "poisson_ratio": 0.3, "density": "7850 kg/m^3"},
               {"natural_frequency": 496.6967971141678, "lambda_sq": 10.2158}, rel_tol=1e-9,
               source="hand: Leissa Table 2.1 lambda^2 = 10.2158; f = 10.2158/0.01*3.054913/(2 pi) = 496.6968 Hz",
               kind="hand"),
    ],
)
def plate_frequency_tabulated(plate_case, a, thickness, youngs_modulus, poisson_ratio, density):
    t = get_table("dynamics_vibration.plate_frequency_parameters")
    lam2 = t.value("lambda_sq", {"plate_case": plate_case})
    row = t.row({"plate_case": plate_case})
    w = []
    pr = row.get("poisson_ratio", "any")
    if pr not in ("any", None):
        try:
            if abs(float(pr) - poisson_ratio) > 0.02:
                w.append(f"tabulated value is for nu = {pr}; your nu = {poisson_ratio:g} changes it slightly")
        except ValueError:
            pass
    d = _plate_d(youngs_modulus, thickness, poisson_ratio)
    wn = lam2 / a ** 2 * math.sqrt(d / (density * thickness))
    return {"natural_frequency": wn / _TWO_PI, "omega_n": wn, "lambda_sq": lam2, "flexural_rigidity": d,
            "_warnings": w}
