"""Pipe and duct flow: Darcy friction factor (Colebrook, Churchill, Swamee-Jain, Haaland), pipe pressure drop with
minor losses and elevation, solving for flow (type 2) and diameter (type 3), minor-loss sums from the K table,
sudden expansion/contraction, laminar Hagen-Poiseuille flow, Hazen-Williams, water hammer, steel pipe dimensions,
air-duct pressure drop and the equivalent round duct diameter."""
from __future__ import annotations

import math

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, TableError, calculator, cite,
                          constants, get_table)

from ._num import METHODS, RE_LAMINAR_MAX, RE_TURBULENT_MIN, bisect, f_colebrook, friction_factor, regime
from ._refs import (ASHRAE_F2017, CEN_MINOR, CEN_ROUGH, CENGEL4, CHURCHILL, CIMBALA_08D, CIMBALA_08E, CIMBALA_08F,
                    CIMBALA_NOTES, COLEBROOK, CRANE_TP410, DARCY, HAALAND, HUEBSCHER1948, MOODY1944, REYNOLDS, SI_G0,
                    SWAMEE_JAIN, WHITE8, WILLIAMS_HAZEN1920, WYLIE_STREETER1993)

MOODY = cite(MOODY1944, "Moody chart (Fig. 1), based on the Colebrook formula; accuracy about +/-15%")
WHITE_PIPE = cite(WHITE8, "Ch. 6, turbulent pipe flow (Moody chart, Colebrook formula) and the four types of pipe "
                          "flow problems (type 2: find flow rate; type 3: find diameter)")
HAGEN = cite(WHITE8, "Ch. 6, laminar fully developed pipe flow (Hagen-Poiseuille): Q = pi D^4 dp/(128 mu L)")
CIM_E = cite(CIMBALA_NOTES, "Lesson 08E worked examples (Churchill equation)", CIMBALA_08E)
CIM_F = cite(CIMBALA_NOTES, "Lesson 08F worked examples (major and minor losses)", CIMBALA_08F)
CIM_D = cite(CIMBALA_NOTES, "Lesson 08D worked example (laminar assumption checked against Re)", CIMBALA_08D)
BORDA = cite(CENGEL4, "Ch. 8, Table 8-4: sudden expansion K_L = alpha (1 - d^2/D^2)^2 (small-pipe velocity); "
                      "sudden contraction chart (K_L = 0.5 at d^2/D^2 = 0, falling to 0 at 1)", CIMBALA_08F)
CRANE = cite(CRANE_TP410, "Appendix A, resistance coefficient formulas for sudden and gradual contraction "
                          "(theta = 180 deg: K1 = 0.5 (1 - beta^2), referred to the small pipe)")
HW = cite(WILLIAMS_HAZEN1920, "Introduction: Williams-Hazen formula v = c r^0.63 s^0.54 0.001^-0.04 (ft, s units)")
JOUKOWSKY = cite("N. Joukowsky, Uber den hydraulischen Stoss in Wasserleitungsrohren, Memoires de l'Academie "
                 "Imperiale des Sciences de St.-Petersbourg, 8th series, 9(5) (1900)",
                 "Joukowsky pressure rise dp = rho a dV for instantaneous valve closure")
WAVE = cite(WYLIE_STREETER1993, "Ch. 1-2: Joukowsky equation; wave speed in a thin-walled elastic pipe "
                                "a = sqrt((K/rho)/(1 + c1 K D/(E e))), c1 = 1 for a pipe with expansion joints")
SCHEDULE = cite("ASME B36.10M, Welded and Seamless Wrought Steel Pipe (dimensions table); values as reproduced in "
                "U.S. NRC ADAMS document ML12090A666 (2012)", "table fluids.pipe_schedule",
                "https://www.nrc.gov/docs/ML1209/ML12090A666.pdf")
HUEB = cite(HUEBSCHER1948, "equal-friction equivalent diameter of a rectangular duct De = 1.30 (a b)^0.625/"
                           "(a + b)^0.25")
ASHRAE_DUCT = cite(ASHRAE_F2017, "Ch. 21 (Duct Design): Darcy-Weisbach with Colebrook friction factor and the "
                                 "hydraulic diameter; rectangular equivalent diameter (Huebscher)")
USSA_AIR_DEFAULT = ("dry air at 20 degC and 101.325 kPa from the US Standard Atmosphere 1976 formulas (see "
                    "fluids.air_properties)")

G_IN = dict(default="9.80665 m/s^2", default_note=SI_G0, gt=0, max=300,
            range_note="local gravity: 9.78-9.83 m/s^2 on Earth")
METHOD_IN = dict(default="colebrook", default_note="Colebrook (1939) is the formula behind the Moody chart",
                 choices=METHODS)


def _nu(kin, rho, mu):
    """Kinematic viscosity from kinematic_viscosity, or from dynamic_viscosity / density."""
    if kin is not None and mu is not None:
        raise InputError("give kinematic_viscosity OR dynamic_viscosity, not both", field="dynamic_viscosity",
                         fix="remove one of the two viscosities")
    if kin is not None:
        return kin
    if mu is None:
        raise InputError("viscosity missing: give kinematic_viscosity, or density and dynamic_viscosity",
                         field="kinematic_viscosity",
                         fix="e.g. water 20 degC: density 998.16 kg/m^3 and dynamic_viscosity 1.0016 cP "
                             "(fluids.water_properties gives them)")
    if rho is None:
        raise InputError("dynamic_viscosity needs the density", field="density",
                         fix="give density as well, or give kinematic_viscosity instead")
    return mu / rho


def _roughness_m(roughness_mm_or_m, material):
    """Roughness in metres from an explicit value (declared 'm') or a row of fluids.pipe_roughness (mm)."""
    if roughness_mm_or_m is not None:
        return roughness_mm_or_m
    tbl = get_table("fluids.pipe_roughness")
    try:
        return tbl.value("roughness", {"material": material}) / 1000.0
    except TableError:
        rng = tbl.lookup({"material": material}, None, ["roughness_min", "roughness_max"])["values"]
        raise InputError(f"pipe_material {material!r} has only a range ({rng['roughness_min']['value']:g}-"
                         f"{rng['roughness_max']['value']:g} mm) in the table", field="pipe_material",
                         fix="pass roughness explicitly instead of pipe_material (e.g. the middle of the range)")             from None


ROUGH_INPUTS = [Input("roughness", "m", "absolute wall roughness epsilon (e.g. '0.045 mm' commercial steel)",
                      optional=True, min=0, max="50 mm"),
                Input("pipe_material", description="pipe material from table fluids.pipe_roughness (new pipe)",
                      optional=True, table="fluids.pipe_roughness")]
ROUGH_CONSTRAINT = Constraint.exactly(1, ["roughness", "pipe_material"],
                                      fix="give roughness (e.g. '0.045 mm') OR pipe_material (e.g. "
                                          "'commercial_steel')")
VISC_INPUTS = [Input("kinematic_viscosity", "m^2/s", "kinematic viscosity nu (or give density + dynamic_viscosity)",
                     optional=True, gt=0),
               Input("dynamic_viscosity", "Pa*s", "dynamic viscosity mu (with density)", optional=True, gt=0)]


# =====================================================================================================================
@calculator(
    id="friction_factor",
    title="Darcy friction factor: Colebrook, Churchill, Swamee-Jain, Haaland (Moody chart)",
    description="Darcy (Moody) friction factor f for fully developed flow in a round pipe from the Reynolds number "
                "and relative roughness eps/D. Laminar (Re < 2300): f = 64/Re. Churchill covers all regimes.",
    inputs=[Input("reynolds", "1", "Reynolds number Re = V D / nu", gt=0, max=1e9),
            Input("relative_roughness", "1", "relative roughness eps/D (0 = smooth)", min=0, max=0.05,
                  range_note="the Moody chart ends at eps/D = 0.05"),
            Input("method", description="correlation", **METHOD_IN)],
    outputs=[Output("friction_factor", "1", "Darcy friction factor f (= 4 x Fanning)"),
             Output("regime", "text", "laminar / transitional / turbulent"),
             Output("fanning_friction_factor", "1", "Fanning friction factor f/4")],
    formula=[("laminar (Re < 2300): f = 64/Re", DARCY),
             ("colebrook: 1/sqrt(f) = -2.0 log10(eps/(3.7 D) + 2.51/(Re sqrt(f)))", COLEBROOK),
             ("churchill: f = 8 [ (8/Re)^12 + (A + B)^-1.5 ]^(1/12), A = [2.457 ln(1/((7/Re)^0.9 + 0.27 eps/D))]^16,"
              " B = (37530/Re)^16", CHURCHILL),
             ("swamee_jain: f = 0.25 / [log10(eps/(3.7 D) + 5.74/Re^0.9)]^2", SWAMEE_JAIN),
             ("haaland: 1/sqrt(f) = -1.8 log10[(eps/(3.7 D))^1.11 + 6.9/Re]", HAALAND)],
    assumptions=["fully developed flow in a round pipe (use D_h for other shapes)", "Newtonian fluid",
                 "transitional range 2300-4000 is uncertain whatever the formula"],
    citations=[COLEBROOK, MOODY, CIM_E],
    confidence="high",
    accuracy="Colebrook/Moody chart about +/-15% vs experiment. Measured against the iterative Colebrook solution: "
             "Swamee-Jain within ~3% inside its fit range (worst 2.8% near Re = 5000, eps/D = 0.01; typically < 1%), "
             "Haaland within ~1.5% (worst 1.4%) for Re >= 4000",
    tags=["friction factor", "darcy", "moody", "colebrook", "churchill", "swamee-jain", "haaland", "pipe friction",
          "fanning"],
    golden=[
        Golden({"reynolds": 21882, "relative_roughness": 0.045, "method": "churchill"},
               {"friction_factor": 0.06993, "regime": "turbulent"}, rel_tol=1e-4, kind="published",
               source="Cimbala ME 320 Lesson 08E: Re = 21882, eps/D = 0.045 -> Churchill f = 0.06993 (Moody chart "
                      "~0.070)"),
        Golden({"reynolds": 4186.54, "relative_roughness": 0.001, "method": "churchill"}, {"friction_factor": 0.04118},
               rel_tol=2e-4, kind="published",
               source="Cimbala ME 320 Lesson 08E: Re = 4186.54, eps/D = 0.00100 -> Churchill f = 0.04118"),
        Golden({"reynolds": 163176, "relative_roughness": 0, "method": "churchill"}, {"friction_factor": 0.016176},
               rel_tol=1e-4, kind="published",
               source="Cimbala ME 320 Lesson 08F: Re = 163176, smooth -> Churchill f = 0.016176"),
        Golden({"reynolds": 127324, "relative_roughness": 0.0013}, {"friction_factor": 0.0227}, rel_tol=2.5e-3,
               kind="published",
               source="White 8e Example 6.6 (oil in 200 mm cast-iron pipe): Re = 127,000, eps/d = 0.0013 -> "
                      "Colebrook f = 0.0227"),
        Golden({"reynolds": 1e5, "relative_roughness": 1e-4}, {"friction_factor": 0.018513866}, rel_tol=1e-7,
               kind="hand",
               source="hand: f = 0.018513866 -> 1/sqrt(f) = 7.34935; -2 log10(1e-4/3.7 + 2.51*7.34935/1e5) = "
                      "-2 log10(2.70270e-5 + 1.84469e-4) = 7.34935, i.e. f satisfies Colebrook"),
        Golden({"reynolds": 1e5, "relative_roughness": 1e-4, "method": "swamee_jain"},
               {"friction_factor": 0.0184524453}, rel_tol=1e-8, kind="hand",
               source="hand: f = 0.25/[log10(1e-4/3.7 + 5.74/1e5^0.9)]^2 = 0.25/(-1.840698)^2 = 0.0184524 "
                      "(within 0.33% of Colebrook 0.0185139)"),
        Golden({"reynolds": 1e5, "relative_roughness": 1e-4, "method": "haaland"},
               {"friction_factor": 0.0182650530}, rel_tol=1e-8, kind="hand",
               source="hand: 1/sqrt(f) = -1.8 log10((1e-4/3.7)^1.11 + 6.9/1e5) = 7.39928 -> f = 0.0182651"),
        Golden({"reynolds": 1000, "relative_roughness": 0.001}, {"friction_factor": 0.064, "regime": "laminar"},
               rel_tol=1e-12, kind="hand", source="hand: laminar f = 64/1000 = 0.064"),
        Golden({"reynolds": 1e5, "relative_roughness": 0.1}, raises="RangeError", kind="hand",
               source="eps/D = 0.1 is beyond the Moody chart (max 0.05) -> refused"),
    ],
)
def friction_factor_calc(reynolds, relative_roughness, method):
    f, reg, warns = friction_factor(reynolds, relative_roughness, method)
    return {"friction_factor": f, "regime": reg, "fanning_friction_factor": f / 4.0, "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="pipe_pressure_drop",
    title="Pipe pressure drop and head loss (Darcy-Weisbach + minor losses + elevation)",
    description="Major (friction) and minor (fittings) head loss and pressure drop for liquid or gas flow in a "
                "round pipe of constant diameter, plus the effect of an elevation change. Give the flow rate or the "
                "velocity, the roughness or a pipe material, and the viscosity. Sum the fitting K values with "
                "fluids.minor_loss first, or pass minor_loss_k directly.",
    inputs=[Input("flow_rate", "m^3/s", "volumetric flow rate Q", optional=True, gt=0),
            Input("velocity", "m/s", "mean velocity V (instead of flow_rate)", optional=True, gt=0),
            Input("diameter", "m", "pipe inside diameter D", gt=0),
            Input("length", "m", "pipe length L", min=0),
            *ROUGH_INPUTS,
            Input("density", "kg/m^3", "fluid density", gt=0, max=25000),
            *VISC_INPUTS,
            Input("minor_loss_k", "1", "sum of minor-loss coefficients K (fittings, valves, inlet, exit)", min=0,
                  default=0, default_note="0 = straight pipe only"),
            Input("elevation_change", "m", "outlet elevation minus inlet elevation z2 - z1", default="0 m",
                  default_note="0 = horizontal pipe"),
            Input("method", description="friction-factor correlation", **METHOD_IN),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("velocity", "m/s", "mean velocity"), Output("reynolds", "1", "Reynolds number"),
             Output("regime", "text", "flow regime"), Output("friction_factor", "1", "Darcy friction factor"),
             Output("head_loss_major", "m", "friction head loss f (L/D) V^2/2g"),
             Output("head_loss_minor", "m", "minor head loss K V^2/2g"),
             Output("head_loss_total", "m", "total irreversible head loss"),
             Output("pressure_drop_losses", "Pa", "irreversible pressure loss rho g h_L"),
             Output("pressure_drop_total", "Pa", "p1 - p2 including elevation: rho g (h_L + z2 - z1)"),
             Output("flow_rate", "m^3/s", "volumetric flow rate")],
    formula=[("V = Q / (pi D^2/4); Re = V D / nu", DARCY), ("h_major = f (L/D) V^2/(2 g)", DARCY),
             ("h_minor = (sum K) V^2/(2 g)", CEN_MINOR), ("dp_loss = rho g (h_major + h_minor)", DARCY),
             ("p1 - p2 = rho g (h_major + h_minor + z2 - z1)", DARCY),
             "f from the chosen correlation (see fluids.friction_factor); laminar f = 64/Re"],
    assumptions=["steady, fully developed, incompressible flow (gases: pressure drop < ~10% of absolute pressure)",
                 "constant diameter and properties along the pipe", "inlet and outlet velocities equal"],
    citations=[DARCY, COLEBROOK, CHURCHILL, CEN_MINOR, CEN_ROUGH, WHITE_PIPE, CIM_F, CIM_E],
    confidence="high",
    accuracy="friction factor +/-15% (Moody chart scatter); minor-loss coefficients typically +/-30%",
    constraints=[Constraint.exactly(1, ["flow_rate", "velocity"]), ROUGH_CONSTRAINT],
    tags=["pressure drop", "head loss", "pipe", "darcy-weisbach", "friction", "pipe flow", "hose", "plumbing",
          "minor loss", "pipeline", "tube"],
    golden=[
        Golden({"flow_rate": "0.2 m^3/s", "diameter": "200 mm", "length": "500 m", "pipe_material": "cast_iron",
                "density": "900 kg/m^3", "kinematic_viscosity": "0.00001 m^2/s"},
               {"head_loss_major": 117.0, "friction_factor": 0.0227, "reynolds": 127000, "velocity": 6.37},
               tol={"head_loss_major": 5e-3, "friction_factor": 2.5e-3, "reynolds": 3e-3, "velocity": 1e-3},
               kind="published",
               source="White 8e Example 6.6: oil (rho 900, nu 1e-5 m^2/s), Q = 0.2 m^3/s, 500 m of 200 mm cast iron "
                      "(eps = 0.26 mm): V = 6.37 m/s, Re = 127,000, f = 0.0227, h_f = 117 m"),
        Golden({"velocity": "6.45 m/s", "diameter": "2.54 cm", "length": "10.56 m", "roughness": "0 mm",
                "density": "998.0 kg/m^3", "dynamic_viscosity": "1.002e-3 Pa*s", "minor_loss_k": 1.8,
                "method": "churchill"},
               {"head_loss_total": 18.083, "pressure_drop_losses": 177000, "friction_factor": 0.016176},
               tol={"head_loss_total": 2e-4, "pressure_drop_losses": 3e-3, "friction_factor": 1e-4},
               kind="published",
               source="Cimbala ME 320 Lesson 08F example: water 20 degC, V = 6.45 m/s, smooth D = 2.54 cm, L = 10.56 m, "
                      "two elbows K = 0.90 each: f = 0.016176, h_L = 18.083 m, dp = 177 kPa"),
        Golden({"flow_rate": "35.2 L/min", "diameter": "3.40 cm", "length": "55.6 m", "roughness": "1.53 mm",
                "density": "998.0 kg/m^3", "dynamic_viscosity": "1.002e-3 Pa*s", "method": "churchill"},
               {"pressure_drop_losses": 23800, "friction_factor": 0.06993}, tol={"pressure_drop_losses": 2.5e-3,
                                                                                 "friction_factor": 1e-4},
               kind="published",
               source="Cimbala ME 320 Lesson 08E example: D = 3.40 cm, eps = 1.53 mm, L = 55.6 m, Q = 35.2 L/min: "
                      "f = 0.06993, dp = 23.8 kPa"),
        Golden({"flow_rate": "0.2 m^3/s", "diameter": "200 mm", "length": "500 m", "roughness": "0.26 mm",
                "density": "900 kg/m^3", "kinematic_viscosity": "1e-5 m^2/s", "elevation_change": "-86.824089 m"},
               {"pressure_drop_total": 269796.2}, rel_tol=1e-6, kind="hand",
               source="hand: White Ex. 6.6 pipe sloping down 10 deg (z2 - z1 = -500 sin10 = -86.824 m): Colebrook "
                      "f = 0.0227243, h_f = 0.0227243*2500*6.36620^2/(2*9.80665) = 117.3925 m; p1 - p2 = "
                      "900*9.80665*(117.3925 - 86.8241) = 269796 Pa (White, with rounded f: ~266 kPa)"),
        Golden({"flow_rate": "1 L/s", "diameter": "25 mm", "length": "10 m", "roughness": "0.0015 mm",
                "pipe_material": "cast_iron", "density": "1000 kg/m^3", "kinematic_viscosity": "1e-6 m^2/s"},
               raises="InputError", kind="hand", source="both roughness and pipe_material given -> refused"),
    ],
)
def pipe_pressure_drop(flow_rate, velocity, diameter, length, roughness, pipe_material, density,
                       kinematic_viscosity, dynamic_viscosity, minor_loss_k, elevation_change, method, g):
    nu = _nu(kinematic_viscosity, density, dynamic_viscosity)
    eps = _roughness_m(roughness, pipe_material)
    area = math.pi * diameter ** 2 / 4.0
    if velocity is None:
        velocity = flow_rate / area
    else:
        flow_rate = velocity * area
    re = velocity * diameter / nu
    if eps / diameter > 0.05:
        raise RangeError(f"relative roughness eps/D = {eps / diameter:.3g} exceeds the Moody chart (0.05)",
                         fix="check roughness and diameter units")
    f, reg, warns = friction_factor(re, eps / diameter, method)
    vh = velocity ** 2 / (2.0 * g)
    h_major = f * length / diameter * vh
    h_minor = minor_loss_k * vh
    h = h_major + h_minor
    if density < 50 and density * g * (h + elevation_change) > 0:
        warns.append("gas flow: the result is valid only if the pressure drop is small (< ~10%) compared with the "
                     "absolute pressure; otherwise use a compressible-flow method")
    return {"velocity": velocity, "reynolds": re, "regime": reg, "friction_factor": f, "head_loss_major": h_major,
            "head_loss_minor": h_minor, "head_loss_total": h, "pressure_drop_losses": density * g * h,
            "pressure_drop_total": density * g * (h + elevation_change), "flow_rate": flow_rate,
            "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="pipe_flow_from_head_loss",
    title="Pipe flow rate from an allowed head loss / pressure drop (type-2 pipe problem)",
    description="Flow rate and velocity in a round pipe for a known friction head loss (or pressure drop) using "
                "the Colebrook formula solved explicitly for V (laminar flow handled with Hagen-Poiseuille). "
                "Answers 'how much flow will this pipe carry with X bar available'. Near Re = 2300, where neither "
                "the laminar nor the turbulent answer is consistent, it flags the regime and gives both bounds.",
    inputs=[Input("diameter", "m", "pipe inside diameter D", gt=0),
            Input("length", "m", "pipe length L", gt=0),
            Input("head_loss", "m", "available friction head loss h_f", optional=True, gt=0),
            Input("pressure_drop", "Pa", "available friction pressure drop (needs density)", optional=True, gt=0),
            *ROUGH_INPUTS,
            Input("density", "kg/m^3", "fluid density (needed with pressure_drop or dynamic_viscosity)",
                  optional=True, gt=0, max=25000),
            *VISC_INPUTS,
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("velocity", "m/s", "mean velocity"),
             Output("flow_rate", "m^3/s", "volumetric flow rate (in the laminar-turbulent gap: the lower, "
                                          "turbulent-friction value)"),
             Output("reynolds", "1", "Reynolds number"), Output("friction_factor", "1", "Darcy friction factor"),
             Output("regime", "text", "flow regime: laminar / transitional / turbulent, or 'transitional (no "
                                      "consistent laminar or turbulent solution)'"),
             Output("head_loss", "m", "friction head loss used"),
             Output("flow_rate_low", "m^3/s", "lower bound of the flow rate (= flow_rate)"),
             Output("flow_rate_high", "m^3/s", "upper bound of the flow rate: = flow_rate unless the flow could "
                                               "also be laminar (transitional Re), then the laminar value")],
    formula=[("turbulent: V = -2 sqrt(2 g D h_f / L) log10( eps/(3.7 D) + 2.51 nu / (D sqrt(2 g D h_f / L)) ) "
              "(Colebrook with Re sqrt(f) = (D/nu) sqrt(2 g D h_f / L), independent of V)", WHITE_PIPE),
             ("laminar: V = g D^2 h_f / (32 nu L)", HAGEN), "f = 2 g D h_f / (L V^2); Q = V pi D^2/4",
             "h_f = dp / (rho g) when a pressure drop is given",
             ("laminar if Re_lam < 2300; else turbulent if Re_turb >= 2300; if Re_lam >= 2300 but Re_turb < 2300 "
              "the head loss lies in the jump of f at Re = 2300 and neither solution is consistent: flow_rate = "
              "turbulent value, flow_rate_high = laminar value", REYNOLDS)],
    assumptions=["fully developed flow, no minor losses (add their K by iteration with fluids.pipe_pressure_drop "
                 "if they matter)", "incompressible flow", "Colebrook (Moody chart) friction"],
    citations=[WHITE_PIPE, COLEBROOK, HAGEN, REYNOLDS],
    confidence="high",
    accuracy="Colebrook/Moody about +/-15% in f, i.e. about +/-7% in flow rate",
    constraints=[Constraint.exactly(1, ["head_loss", "pressure_drop"]), ROUGH_CONSTRAINT],
    tags=["flow rate", "pipe capacity", "head loss", "pressure drop", "colebrook", "type 2", "how much flow", "pipe"],
    golden=[
        Golden({"diameter": "0.30 m", "length": "100 m", "head_loss": "8 m", "roughness": "0.06 mm",
                "kinematic_viscosity": "2e-5 m^2/s"},
               {"velocity": 4.8381119, "flow_rate": 0.3419860, "reynolds": 72571.678}, rel_tol=1e-6, kind="hand",
               source="hand: sqrt(2*9.80665*0.3*8/100) = 0.6860898; V = -2*0.6860898*log10(0.0002/3.7 + "
                      "2.51*2e-5/(0.3*0.6860898)) = 4.838112 m/s; Q = 4.838112*pi/4*0.09 = 0.341986 m^3/s "
                      "(White 8e Sec. 6.7 type-2 oil example: V = 4.84 m/s, Q = 0.342 m^3/s)"),
        Golden({"diameter": "50 mm", "length": "10 m", "head_loss": "1 m", "roughness": "0 mm",
                "kinematic_viscosity": "1e-4 m^2/s"}, {"velocity": 0.76614453, "regime": "laminar"},
               rel_tol=1e-7, kind="hand",
               source="hand: laminar V = 9.80665*0.05^2*1/(32*1e-4*10) = 0.766145 m/s; Re = 0.766145*0.05/1e-4 = "
                      "383 < 2300"),
        Golden({"diameter": "0.30 m", "length": "100 m", "pressure_drop": "70 kPa", "roughness": "0.06 mm",
                "kinematic_viscosity": "2e-5 m^2/s"}, raises="InputError", kind="hand",
               source="pressure_drop without density -> refused"),
        Golden({"diameter": "10 mm", "length": "10 m", "head_loss": "0.085 m", "roughness": "0 mm",
                "kinematic_viscosity": "1e-6 m^2/s"},
               {"regime": "transitional (no consistent laminar or turbulent solution)", "velocity": 0.18057792,
                "reynolds": 1805.7792, "flow_rate": 1.4182556e-5, "flow_rate_low": 1.4182556e-5,
                "flow_rate_high": 2.0458769e-5, "friction_factor": 0.051125825},
               rel_tol=1e-6, kind="hand",
               source="hand (laminar-turbulent gap): laminar V = 9.80665*0.01^2*0.085/(32*1e-6*10) = 0.2604891 m/s, "
                      "Re = 2604.9 >= 2300 (not laminar), Q = 2.0458769e-5 m^3/s; turbulent s = sqrt(2*9.80665*"
                      "0.01*0.085/10) = 0.04083051, V = -2*0.04083051*log10(2.51*1e-6/(0.01*0.04083051)) = "
                      "-0.08166102*(-2.2113111) = 0.1805779 m/s, Re = 1805.8 < 2300 (not turbulent), Q = "
                      "1.4182556e-5 m^3/s; f = 2*9.80665*0.01*0.085/(10*0.1805779^2) = 0.0511258"),
    ],
)
def pipe_flow_from_head_loss(diameter, length, head_loss, pressure_drop, roughness, pipe_material, density,
                             kinematic_viscosity, dynamic_viscosity, g):
    if pressure_drop is not None:
        if density is None:
            raise InputError("pressure_drop needs the fluid density", field="density",
                             fix="give density, or give head_loss in m instead")
        head_loss = pressure_drop / (density * g)
    nu = _nu(kinematic_viscosity, density, dynamic_viscosity)
    eps = _roughness_m(roughness, pipe_material)
    if eps / diameter > 0.05:
        raise RangeError(f"relative roughness {eps / diameter:.3g} exceeds the Moody chart (0.05)",
                         fix="check roughness and diameter units")
    warns = []
    area = math.pi * diameter ** 2 / 4.0
    v_lam = g * diameter ** 2 * head_loss / (32.0 * nu * length)
    re_lam = v_lam * diameter / nu
    if re_lam < RE_LAMINAR_MAX:
        v, reg, q_high = v_lam, "laminar", v_lam * area
    else:
        s = math.sqrt(2.0 * g * diameter * head_loss / length)
        v = -2.0 * s * math.log10(eps / (3.7 * diameter) + 2.51 * nu / (diameter * s))
        re_t = v * diameter / nu
        if re_t < RE_LAMINAR_MAX:
            # f(Re) jumps at Re = 2300 (64/Re below, Colebrook above): this head loss lies inside the jump
            reg, q_high = "transitional (no consistent laminar or turbulent solution)", v_lam * area
            warns.append(f"no consistent solution: laminar flow would have Re = {re_lam:.0f} (>= 2300, so not "
                         f"laminar) and turbulent flow gives Re = {re_t:.0f} (< 2300, so not turbulent). The head "
                         "loss falls in the jump of the friction factor at the laminar-turbulent transition "
                         f"(Re = 2300). The flow rate lies between {v * area:.4g} m^3/s (turbulent friction, "
                         f"reported as flow_rate) and {v_lam * area:.4g} m^3/s (laminar, flow_rate_high)")
        else:
            reg = regime(re_t)
            q_high = v * area
            if re_t <= RE_TURBULENT_MIN:
                if re_lam <= RE_TURBULENT_MIN:
                    q_high = v_lam * area
                    warns.append(f"Re = {re_t:.0f} is transitional (2300-4000): the turbulent (Colebrook) flow rate "
                                 f"is reported; if the flow stays laminar it is {q_high:.4g} m^3/s (Re = "
                                 f"{re_lam:.0f}, flow_rate_high)")
                else:
                    warns.append(f"Re = {re_t:.0f} is transitional (2300-4000): the turbulent (Colebrook) flow rate "
                                 "is reported; the actual friction factor and flow rate are uncertain")
    re = v * diameter / nu
    f = 2.0 * g * diameter * head_loss / (length * v ** 2)
    q = v * area
    return {"velocity": v, "flow_rate": q, "reynolds": re, "friction_factor": f, "regime": reg,
            "head_loss": head_loss, "flow_rate_low": q, "flow_rate_high": q_high, "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="pipe_diameter_for_flow",
    title="Pipe diameter needed for a flow rate and allowed head loss (type-3 pipe problem)",
    description="Smallest round-pipe inside diameter that carries flow rate Q with no more than the allowed friction "
                "head loss (or pressure drop) over length L (Colebrook / laminar), solved by bisection. Pick the "
                "next larger standard pipe (fluids.pipe_dimensions).",
    inputs=[Input("flow_rate", "m^3/s", "required volumetric flow rate Q", gt=0),
            Input("length", "m", "pipe length L", gt=0),
            Input("head_loss", "m", "allowed friction head loss h_f", optional=True, gt=0),
            Input("pressure_drop", "Pa", "allowed friction pressure drop (needs density)", optional=True, gt=0),
            *ROUGH_INPUTS,
            Input("density", "kg/m^3", "fluid density (needed with pressure_drop or dynamic_viscosity)",
                  optional=True, gt=0, max=25000),
            *VISC_INPUTS,
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("diameter", "m", "required inside diameter"), Output("velocity", "m/s", "mean velocity"),
             Output("reynolds", "1", "Reynolds number"), Output("friction_factor", "1", "Darcy friction factor"),
             Output("regime", "text", "flow regime at that diameter: laminar / transitional / turbulent, or "
                                      "'transitional (at the laminar-turbulent jump, Re = 2300)'")],
    formula=[("find D such that f(Re, eps/D) (L/D) V^2/(2 g) = h_f with V = 4 Q/(pi D^2), Re = V D/nu", WHITE_PIPE),
             ("f: laminar 64/Re (Re < 2300), else Colebrook", COLEBROOK),
             ("if the allowed h_f lies in the jump of f at Re = 2300 the root is the jump itself (D = 4 Q/(pi 2300 "
              "nu)): flagged, with the turbulent loss h_turb = f_Colebrook(2300) (L/D) V^2/(2 g) at that D",
              REYNOLDS)],
    assumptions=["fully developed flow, no minor losses", "incompressible flow", "constant roughness eps"],
    citations=[WHITE_PIPE, COLEBROOK, REYNOLDS],
    confidence="high",
    accuracy="follows the +/-15% Moody-chart uncertainty of f (diameter ~ f^0.2, so about +/-3%)",
    constraints=[Constraint.exactly(1, ["head_loss", "pressure_drop"]), ROUGH_CONSTRAINT],
    tags=["pipe size", "pipe sizing", "diameter", "head loss", "type 3", "design", "select pipe"],
    golden=[
        Golden({"flow_rate": "0.34198598 m^3/s", "length": "100 m", "head_loss": "8 m", "roughness": "0.06 mm",
                "kinematic_viscosity": "2e-5 m^2/s"}, {"diameter": 0.30}, rel_tol=1e-6, kind="hand",
               source="hand: inverse of the type-2 case (D = 0.30 m, L = 100 m, h_f = 8 m, eps = 0.06 mm, nu = 2e-5 "
                      "-> Q = 0.34198598 m^3/s), so D = 0.30 m"),
        Golden({"flow_rate": "0.0015043213 m^3/s", "length": "10 m", "head_loss": "1 m", "roughness": "0 mm",
                "kinematic_viscosity": "1e-4 m^2/s"}, {"diameter": 0.05}, rel_tol=1e-6, kind="hand",
               source="hand: laminar case: Q = 0.766145*pi/4*0.05^2 = 0.0015043213 m^3/s at h_f = 1 m over 10 m "
                      "(nu = 1e-4) -> D = 0.05 m"),
        Golden({"flow_rate": "1.8064158e-5 m^3/s", "length": "10 m", "head_loss": "0.10 m", "roughness": "0 mm",
                "kinematic_viscosity": "1e-6 m^2/s"},
               {"diameter": 0.01, "reynolds": 2300.0, "regime": "transitional (at the laminar-turbulent jump, "
                                                                 "Re = 2300)"},
               tol={"diameter": 1e-6, "reynolds": 1e-6}, kind="hand",
               source="hand (allowed loss inside the f jump): Q = 2300*1e-6*pi*0.01/4 = 1.8064158e-5 m^3/s gives "
                      "Re = 2300 at D = 10 mm, V = 0.23 m/s, V^2/2g = 0.0026972; laminar side h = (64/2300)*"
                      "(10/0.01)*0.0026972 = 0.075051 m < 0.10 m; turbulent side (smooth Colebrook f(2300) = "
                      "0.0472833) h = 0.0472833*1000*0.0026972 = 0.127530 m > 0.10 m -> the root is the jump, "
                      "D = 10 mm"),
    ],
)
def pipe_diameter_for_flow(flow_rate, length, head_loss, pressure_drop, roughness, pipe_material, density,
                           kinematic_viscosity, dynamic_viscosity, g):
    if pressure_drop is not None:
        if density is None:
            raise InputError("pressure_drop needs the fluid density", field="density",
                             fix="give density, or give head_loss in m instead")
        head_loss = pressure_drop / (density * g)
    nu = _nu(kinematic_viscosity, density, dynamic_viscosity)
    eps = _roughness_m(roughness, pipe_material)

    def f_of(d):
        v = 4.0 * flow_rate / (math.pi * d * d)
        re = v * d / nu
        f = 64.0 / re if re < RE_LAMINAR_MAX else f_colebrook(re, eps / d)
        return f, v, re

    def resid(d):
        f, v, _ = f_of(d)
        return f * length / d * v * v / (2.0 * g) - head_loss

    lo, hi = 1e-5, 50.0
    if resid(hi) > 0:
        raise RangeError("even a 50 m diameter pipe exceeds the allowed head loss", fix="check units of the inputs")
    lo = max(lo, eps / 0.05)                      # keep eps/D within the Moody chart
    if resid(lo) < 0:
        raise RangeError("the allowed head loss is met by a pipe smaller than the Moody-chart limit eps/D = 0.05",
                         fix="check the inputs (very small flow or very large allowed loss)")
    d = bisect(resid, lo, hi, log=True)
    f, v, re = f_of(d)
    warns = []
    if abs(re / RE_LAMINAR_MAX - 1.0) < 1e-6:
        # the residual jumps from negative (laminar f) to positive (turbulent f) at Re = 2300: bisection has
        # converged onto the discontinuity, not onto a root of either branch
        reg = "transitional (at the laminar-turbulent jump, Re = 2300)"
        vh_ld = length / d * v * v / (2.0 * g)
        f_lam, f_turb = 64.0 / re, f_colebrook(re, eps / d)
        f = 2.0 * g * d * head_loss / (length * v * v)
        warns.append(f"the allowed head loss {head_loss:.4g} m falls inside the jump of the friction factor at "
                     f"Re = 2300: at D = {d * 1000:.4g} mm laminar flow loses {f_lam * vh_ld:.4g} m, but if the "
                     f"flow trips turbulent the loss rises to {f_turb * vh_ld:.4g} m (above the allowed value). "
                     "Choose a larger pipe (Re well below 2300) or allow for the turbulent loss. friction_factor is "
                     f"the effective value that gives the allowed loss (laminar {f_lam:.4g}, turbulent "
                     f"{f_turb:.4g})")
    else:
        reg = regime(re)
        if reg == "transitional":
            warns.append(f"Re = {re:.0f} is transitional (2300-4000): the friction factor, and so the size, is "
                         "uncertain")
    return {"diameter": d, "velocity": v, "reynolds": re, "friction_factor": f, "regime": reg, "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="minor_loss",
    title="Minor losses: sum fitting K values (elbows, valves, tees, inlet, exit) and head loss",
    description="Adds the loss coefficients of a LIST of fittings from table fluids.minor_loss_k (repeat a name to "
                "count it twice) plus any extra K, and gives the minor head loss and pressure drop at the pipe "
                "velocity. Feed sum_k into fluids.pipe_pressure_drop as minor_loss_k.",
    inputs=[Input("fittings", description="list of fittings, e.g. [\"inlet_sharp_edged\", \"elbow_90_smooth_threaded\", "
                                          "\"elbow_90_smooth_threaded\", \"exit_turbulent\"]",
                  table="fluids.minor_loss_k", many=True, min_items=1, max_items=200),
            Input("velocity", "m/s", "mean velocity in the pipe (smaller pipe for expansions/contractions)", min=0),
            Input("density", "kg/m^3", "fluid density", gt=0, max=25000),
            Input("extra_k", "1", "additional K from other sources (e.g. a manufacturer valve)", min=0, default=0,
                  default_note="0 = only the listed table fittings"),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("sum_k", "1", "total loss coefficient"),
             Output("head_loss", "m", "minor head loss sum(K) V^2/(2 g)"),
             Output("pressure_drop", "Pa", "minor pressure loss rho g h")],
    formula=["sum_K = sum of K_L(fitting) + extra_k", "h_minor = sum_K V^2/(2 g)", "dp = rho g h_minor"],
    assumptions=["K values are typical turbulent-flow averages (Cengel & Cimbala Table 8-4)",
                 "fittings far enough apart not to interact"],
    citations=[CEN_MINOR, CIM_F],
    confidence="high",
    accuracy="tabulated K values are representative; actual fittings vary by tens of percent",
    tags=["minor loss", "fittings", "elbow", "valve", "tee", "loss coefficient", "k factor", "entrance", "exit",
          "local loss", "bend"],
    golden=[
        Golden({"fittings": ["inlet_sharp_edged", "elbow_90_smooth_threaded", "elbow_90_smooth_threaded",
                             "exit_turbulent"], "velocity": "0.404166 m/s", "density": "998 kg/m^3"},
               {"sum_k": 3.35, "head_loss": 0.0279006}, rel_tol=2e-6, kind="published",
               source="Cimbala ME 320 Lesson 08F (aquarium pump): sharp inlet 0.50 + 2 threaded elbows 0.90 + "
                      "outlet alpha 1.05 = 3.35; h = 3.35*0.404166^2/(2*9.80665) = 0.0279006 m"),
        Golden({"fittings": ["globe_valve_open", "gate_valve_open"], "velocity": "2 m/s", "density": "998 kg/m^3"},
               {"sum_k": 10.2, "head_loss": 2.08022107, "pressure_drop": 20359.2}, rel_tol=1e-8, kind="hand",
               source="hand: K = 10 + 0.2 = 10.2 (Cengel & Cimbala Table 8-4); h = 10.2*4/(2*9.80665) = 2.080221 m; "
                      "dp = 998*10.2*4/2 = 20359.2 Pa"),
        Golden({"fittings": ["butterfly_valve_open"], "velocity": "2 m/s", "density": "998 kg/m^3"},
               raises="InputError", kind="hand", source="fitting not in the table -> refused with the list"),
    ],
)
def minor_loss(fittings, velocity, density, extra_k, g):
    tbl = get_table("fluids.minor_loss_k")
    k = sum(tbl.value("k", {"fitting": name}) for name in fittings) + extra_k
    h = k * velocity ** 2 / (2.0 * g)
    return {"sum_k": k, "head_loss": h, "pressure_drop": density * g * h}


# =====================================================================================================================
@calculator(
    id="sudden_area_change",
    title="Sudden expansion or contraction loss coefficient and head loss",
    description="Loss coefficient K (referred to the SMALL-pipe velocity) and head loss for an abrupt enlargement "
                "(Borda-Carnot, exact momentum result) or an abrupt contraction (Crane formula matching the "
                "Cengel & Cimbala chart).",
    inputs=[Input("change", description="type of area change",
                  choices={"expansion": "flow from the small pipe into the large pipe",
                           "contraction": "flow from the large pipe into the small pipe"}),
            Input("small_diameter", "m", "inside diameter of the smaller pipe d", gt=0),
            Input("large_diameter", "m", "inside diameter of the larger pipe D", gt=0),
            Input("small_pipe_velocity", "m/s", "mean velocity in the SMALLER pipe", min=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("k", "1", "loss coefficient referred to the small-pipe velocity"),
             Output("head_loss", "m", "head loss K V^2/(2 g)"), Output("area_ratio", "1", "d^2/D^2")],
    formula=[("expansion: K = (1 - d^2/D^2)^2 (alpha = 1)", BORDA),
             ("contraction: K = 0.5 (1 - d^2/D^2)", CRANE), "h = K V_small^2/(2 g)"],
    assumptions=["abrupt (square-edged) change, turbulent flow", "uniform velocity profiles (alpha = 1)"],
    citations=[BORDA, CRANE],
    confidence="medium",
    accuracy="expansion: momentum theory, good for turbulent flow; contraction: empirical, ~+/-10% vs the chart",
    constraints=[Constraint("small_diameter < large_diameter", lambda v: v["small_diameter"] < v["large_diameter"],
                            fix="small_diameter must be the smaller of the two")],
    tags=["sudden expansion", "sudden contraction", "enlargement", "reducer", "borda-carnot", "area change",
          "minor loss"],
    golden=[
        Golden({"change": "expansion", "small_diameter": "50 mm", "large_diameter": "100 mm",
                "small_pipe_velocity": "2 m/s"}, {"k": 0.5625, "head_loss": 0.114718074}, rel_tol=1e-8,
               kind="hand", source="hand: K = (1 - 0.25)^2 = 0.5625; h = 0.5625*2^2/(2*9.80665) = 0.1147181 m"),
        Golden({"change": "contraction", "small_diameter": "50 mm", "large_diameter": "100 mm",
                "small_pipe_velocity": "2 m/s"}, {"k": 0.375, "head_loss": 0.076478716}, rel_tol=1e-8, kind="hand",
               source="hand: K = 0.5*(1 - 0.25) = 0.375 (Crane); h = 0.375*4/(2*9.80665) = 0.0764787 m (Cengel & "
                      "Cimbala chart reads ~0.37-0.38 at d^2/D^2 = 0.25)"),
        Golden({"change": "contraction", "small_diameter": "1 mm", "large_diameter": "1 m",
                "small_pipe_velocity": "1 m/s"}, {"k": 0.5}, rel_tol=1e-5, kind="published",
               source="Cengel & Cimbala 4e Table 8-4 sudden-contraction chart: K_L = 0.5 at d^2/D^2 -> 0 "
                      "(= sharp-edged inlet)"),
        Golden({"change": "expansion", "small_diameter": "1 mm", "large_diameter": "1 m",
                "small_pipe_velocity": "1 m/s"}, {"k": 1.0}, rel_tol=1e-5, kind="published",
               source="Cengel & Cimbala 4e Table 8-4: sudden expansion K_L = alpha (1 - d^2/D^2)^2 -> 1 for a pipe "
                      "discharging into a large tank (exit loss, alpha = 1)"),
    ],
)
def sudden_area_change(change, small_diameter, large_diameter, small_pipe_velocity, g):
    ar = (small_diameter / large_diameter) ** 2
    k = (1.0 - ar) ** 2 if change == "expansion" else 0.5 * (1.0 - ar)
    return {"k": k, "head_loss": k * small_pipe_velocity ** 2 / (2.0 * g), "area_ratio": ar}


# =====================================================================================================================
@calculator(
    id="laminar_pipe_flow",
    title="Laminar pipe flow (Hagen-Poiseuille): flow rate <-> pressure drop",
    description="Fully developed laminar flow in a round tube (viscous oils, small tubes, microfluidics): give the "
                "flow rate to get the pressure drop or the pressure drop to get the flow rate. If the density is "
                "given, the Reynolds number is checked and turbulent cases are refused.",
    inputs=[Input("diameter", "m", "tube inside diameter D", gt=0),
            Input("length", "m", "tube length L", gt=0),
            Input("dynamic_viscosity", "Pa*s", "dynamic viscosity mu", gt=0),
            Input("flow_rate", "m^3/s", "volumetric flow rate Q", optional=True, gt=0),
            Input("pressure_drop", "Pa", "pressure drop over the length", optional=True, gt=0),
            Input("density", "kg/m^3", "fluid density (optional; enables the laminar check Re < 2300)",
                  optional=True, gt=0, max=25000)],
    outputs=[Output("flow_rate", "m^3/s", "volumetric flow rate"), Output("pressure_drop", "Pa", "pressure drop"),
             Output("velocity", "m/s", "mean velocity"),
             Output("wall_shear_stress", "Pa", "wall shear stress tau_w = dp D/(4 L)"),
             Output("reynolds", "1", "Reynolds number (0 if density not given)")],
    formula=["Q = pi D^4 dp / (128 mu L)", "V = Q/(pi D^2/4) = dp D^2/(32 mu L)", "tau_w = dp D / (4 L)",
             "Re = rho V D / mu"],
    assumptions=["fully developed laminar flow (Re < 2300; entrance length ~0.05 Re D neglected)",
                 "Newtonian, incompressible fluid", "rigid round tube"],
    citations=[HAGEN, CIM_D],
    confidence="high",
    constraints=[Constraint.exactly(1, ["flow_rate", "pressure_drop"])],
    tags=["laminar", "hagen-poiseuille", "poiseuille", "viscous flow", "capillary tube", "oil", "microfluidic",
          "syringe"],
    golden=[
        Golden({"diameter": "10.4 mm", "length": "15.8 m", "dynamic_viscosity": "1.002e-3 Pa*s",
                "flow_rate": "2.06 L/min"}, {"pressure_drop": 1893.07368, "velocity": 0.404165659}, rel_tol=1e-7,
               kind="hand",
               source="hand (Cimbala Lesson 08D numbers): dp = 32*1.002e-3*15.8*0.4041657/0.0104^2 = 1893.074 Pa"),
        Golden({"diameter": "10 mm", "length": "2 m", "dynamic_viscosity": "0.1 Pa*s", "pressure_drop": "8148.733086 Pa"},
               {"flow_rate": 1e-5}, rel_tol=1e-9, kind="hand",
               source="hand: Q = pi*0.01^4*8148.733086/(128*0.1*2) = 1.0000e-5 m^3/s"),
        Golden({"diameter": "10.4 mm", "length": "15.8 m", "dynamic_viscosity": "1.002e-3 Pa*s",
                "flow_rate": "2.06 L/min", "density": "998 kg/m^3"}, raises="RangeError", kind="published",
               source="Cimbala ME 320 Lesson 08D: the laminar answer is WRONG because Re = 4187 > 4000 (turbulent)"),
    ],
)
def laminar_pipe_flow(diameter, length, dynamic_viscosity, flow_rate, pressure_drop, density):
    if flow_rate is None:
        flow_rate = math.pi * diameter ** 4 * pressure_drop / (128.0 * dynamic_viscosity * length)
    else:
        pressure_drop = 128.0 * dynamic_viscosity * length * flow_rate / (math.pi * diameter ** 4)
    v = flow_rate / (math.pi * diameter ** 2 / 4.0)
    re = 0.0
    warns = []
    if density is not None:
        re = density * v * diameter / dynamic_viscosity
        if re >= RE_LAMINAR_MAX:
            raise RangeError(f"Re = {re:.0f} >= 2300: the flow is not laminar, Hagen-Poiseuille does not apply",
                             fix="use fluids.pipe_pressure_drop (turbulent friction factor)")
    else:
        warns.append("density not given: the laminar assumption (Re < 2300) was NOT checked")
    return {"flow_rate": flow_rate, "pressure_drop": pressure_drop, "velocity": v,
            "wall_shear_stress": pressure_drop * diameter / (4.0 * length), "reynolds": re, "_warnings": warns}


# =====================================================================================================================
_K_HW_SI = 0.001 ** -0.04 * 0.3048 ** 0.37   # 0.8493: Williams-Hazen constant converted from ft to m


@calculator(
    id="hazen_williams",
    title="Hazen-Williams head loss for water pipes (C factor)",
    description="Friction head loss of WATER in a full round pipe from the empirical Hazen-Williams formula with "
                "roughness coefficient C (waterworks/irrigation practice). Prefer fluids.pipe_pressure_drop for "
                "other fluids, hot water or very small/large pipes.",
    inputs=[Input("flow_rate", "m^3/s", "volumetric flow rate Q", gt=0),
            Input("diameter", "m", "pipe inside diameter D", gt=0),
            Input("length", "m", "pipe length L", gt=0),
            Input("c_factor", "1", "Hazen-Williams roughness coefficient C (higher = smoother)", min=40, max=160,
                  range_note="practical C values lie between about 40 (badly tuberculated) and 150 (very smooth)")],
    outputs=[Output("head_loss", "m", "friction head loss over the length"),
             Output("hydraulic_gradient", "1", "head loss per unit length S = h_f/L"),
             Output("velocity", "m/s", "mean velocity")],
    formula=[("V = k C R^0.63 S^0.54 with R = D/4 (full pipe) and k = 0.001^-0.04 = 1.3183 in ft/s units", HW),
             "SI: k = 1.3183 * 0.3048^0.37 = 0.8493, so S = (V / (0.8493 C R^0.63))^(1/0.54), h_f = S L"],
    assumptions=["water at ordinary temperatures (~5-25 degC), turbulent flow", "full round pipe",
                 "C is an empirical constant; it does not vary with Re as a real friction factor does"],
    citations=[HW],
    confidence="medium",
    accuracy="empirical; typically within ~5-20% of Darcy-Weisbach for water in 50-1500 mm pipes at 1-3 m/s",
    tags=["hazen-williams", "c factor", "water pipe", "head loss", "irrigation", "water main", "sprinkler"],
    golden=[
        Golden({"flow_rate": "0.05 m^3/s", "diameter": "0.2 m", "length": "1000 m", "c_factor": 130},
               {"head_loss": 12.829877, "velocity": 1.5915494}, rel_tol=1e-6, kind="hand",
               source="hand: V = 0.05/(pi*0.01) = 1.591549 m/s; k = 1.318257*0.3048^0.37 = 0.849348; "
                      "S = (1.591549/(0.849348*130*0.05^0.63))^(1/0.54) = 0.0128299; h = 12.8299 m"),
        Golden({"flow_rate": "0.05 m^3/s", "diameter": "0.2 m", "length": "1000 m", "c_factor": 130},
               {"head_loss": 12.82}, rel_tol=2e-3, kind="hand",
               source="hand: cross-check with the common SI form h_f = 10.67 L Q^1.852/(C^1.852 D^4.8704) = "
                      "10.67*1000*0.05^1.852/(130^1.852*0.2^4.8704) = 12.820 m"),
    ],
)
def hazen_williams(flow_rate, diameter, length, c_factor):
    v = flow_rate / (math.pi * diameter ** 2 / 4.0)
    s = (v / (_K_HW_SI * c_factor * (diameter / 4.0) ** 0.63)) ** (1.0 / 0.54)
    warns = []
    if v > 3.0 or v < 0.3:
        warns.append(f"V = {v:.2f} m/s is outside the usual Hazen-Williams range (~0.3-3 m/s)")
    return {"head_loss": s * length, "hydraulic_gradient": s, "velocity": v, "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="water_hammer",
    title="Water hammer: Joukowsky pressure surge, wave speed, critical valve closure time",
    description="Pressure rise when a valve stops a liquid column faster than the critical time 2L/a (Joukowsky), "
                "with the pressure-wave speed in a rigid or elastic thin-walled pipe.",
    inputs=[Input("density", "kg/m^3", "liquid density", gt=0, max=25000),
            Input("bulk_modulus", "Pa", "liquid bulk modulus K (water ~2.2 GPa)", gt=0, max="50 GPa"),
            Input("velocity_change", "m/s", "change in flow velocity (the full velocity for a complete stop)", gt=0),
            Input("pipe_length", "m", "pipe length from the valve to the reservoir/free surface", gt=0),
            Input("pipe_diameter", "m", "pipe inside diameter (with wall_thickness and pipe_modulus for an elastic "
                                        "pipe)", optional=True, gt=0),
            Input("wall_thickness", "m", "pipe wall thickness", optional=True, gt=0),
            Input("pipe_modulus", "Pa", "Young's modulus of the pipe wall (steel ~200 GPa)", optional=True, gt=0)],
    outputs=[Output("wave_speed", "m/s", "pressure-wave speed a"),
             Output("pressure_rise", "Pa", "Joukowsky surge rho a dV"),
             Output("head_rise", "m", "surge as head of the liquid"),
             Output("critical_closure_time", "s", "2 L / a: closing faster than this gives the full surge")],
    formula=[("a0 = sqrt(K / rho)", WAVE), ("a = a0 / sqrt(1 + K D / (E e)) (thin elastic wall, c1 = 1)", WAVE),
             ("dp = rho a dV", JOUKOWSKY), "t_c = 2 L / a", "dh = dp / (rho g0)"],
    assumptions=["valve closure faster than 2L/a (otherwise the surge is smaller)", "friction and cavitation "
                 "neglected", "thin-walled linear-elastic pipe free to expand (c1 = 1) when pipe data are given"],
    citations=[JOUKOWSKY, WAVE],
    confidence="medium",
    accuracy="upper-bound estimate; anchoring factor c1 varies 0.9-1.0 with pipe restraint",
    constraints=[Constraint("pipe_diameter, wall_thickness and pipe_modulus are given together (or all omitted)",
                            lambda v: len({v["pipe_diameter"] is None, v["wall_thickness"] is None,
                                           v["pipe_modulus"] is None}) == 1,
                            fix="give all three pipe properties for an elastic pipe, or none for a rigid pipe")],
    tags=["water hammer", "surge", "pressure surge", "joukowsky", "valve closure", "transient", "hydraulic shock"],
    golden=[
        Golden({"density": "998 kg/m^3", "bulk_modulus": "2.2 GPa", "velocity_change": "2 m/s",
                "pipe_length": "500 m"}, {"wave_speed": 1484.7251657, "pressure_rise": 2963511.4307}, rel_tol=1e-9,
               kind="hand", source="hand: a = sqrt(2.2e9/998) = 1484.725 m/s; dp = 998*1484.725*2 = 2.96351 MPa"),
        Golden({"density": "998 kg/m^3", "bulk_modulus": "2.2 GPa", "velocity_change": "2 m/s", "pipe_length": "500 m",
                "pipe_diameter": "0.1 m", "wall_thickness": "5 mm", "pipe_modulus": "200 GPa"},
               {"wave_speed": 1344.207005, "pressure_rise": 2683037.18, "critical_closure_time": 0.743933037,
                "head_rise": 274.1419354}, rel_tol=1e-8, kind="hand",
               source="hand: a = 1484.725/sqrt(1 + 2.2e9*0.1/(200e9*0.005)) = 1484.725/sqrt(1.22) = 1344.207 m/s; "
                      "dp = 998*1344.207*2 = 2.683037 MPa; t_c = 1000/1344.207 = 0.743933 s; dh = 2683037/(998*"
                      "9.80665) = 274.142 m"),
        Golden({"density": "998 kg/m^3", "bulk_modulus": "2.2 GPa", "velocity_change": "2 m/s", "pipe_length": "500 m",
                "pipe_diameter": "0.1 m"}, raises="InputError", kind="hand",
               source="only one of the three pipe properties -> refused"),
    ],
)
def water_hammer(density, bulk_modulus, velocity_change, pipe_length, pipe_diameter, wall_thickness, pipe_modulus):
    a = math.sqrt(bulk_modulus / density)
    if pipe_diameter is not None:
        a /= math.sqrt(1.0 + bulk_modulus * pipe_diameter / (pipe_modulus * wall_thickness))
    dp = density * a * velocity_change
    return {"wave_speed": a, "pressure_rise": dp, "head_rise": dp / (density * constants.G0),
            "critical_closure_time": 2.0 * pipe_length / a}


# =====================================================================================================================
@calculator(
    id="pipe_dimensions",
    title="Steel pipe size lookup: nominal pipe size (NPS) and schedule -> OD, wall, inside diameter",
    description="Outside diameter, wall thickness, inside diameter and flow area of ASME B36.10M steel pipe for "
                "nominal pipe sizes NPS 1/8 to 12 in schedules forty and eighty (table fluids.pipe_schedule). "
                "Schedule forty equals standard weight (STD) only up to NPS ten and schedule eighty equals "
                "extra-strong (XS) only up to NPS eight; above those sizes STD and XS have thinner walls than the "
                "schedule numbers and are NOT in this table.",
    inputs=[Input("nps", description="nominal pipe size",
                  choices=["1/8", "1/4", "3/8", "1/2", "3/4", "1", "1-1/4", "1-1/2", "2", "2-1/2", "3", "3-1/2",
                           "4", "5", "6", "8", "10", "12"]),
            Input("schedule", description="pipe schedule", choices={"40": "Schedule 40 (= STD up to NPS 10)",
                                                                    "80": "Schedule 80 (= XS up to NPS 8)"})],
    outputs=[Output("outside_diameter", "mm", "outside diameter"), Output("wall_thickness", "mm", "wall thickness"),
             Output("inside_diameter", "mm", "inside diameter"), Output("flow_area", "mm^2", "inside flow area")],
    formula=["row lookup in fluids.pipe_schedule (inches; converted exactly with 1 in = 25.4 mm)",
             "A = pi ID^2 / 4"],
    assumptions=["nominal dimensions (mill tolerances not included)", "carbon/alloy steel pipe per ASME B36.10M"],
    citations=[SCHEDULE],
    confidence="high",
    tags=["pipe size", "nps", "schedule", "sch", "std", "xs", "pipe dimensions", "inside diameter", "bore",
          "steel pipe", "nominal pipe size", "pipe od", "pipe id", "id", "od"],
    golden=[
        Golden({"nps": "4", "schedule": "40"}, {"inside_diameter": "4.026 in", "outside_diameter": "4.500 in",
                                                "wall_thickness": "0.237 in"}, rel_tol=1e-12, kind="standard",
               source="ASME B36.10M (NRC ML12090A666): NPS 4 Sch 40: OD 4.500 in, wall 0.237 in, ID 4.026 in"),
        Golden({"nps": "1/2", "schedule": "80"}, {"inside_diameter": 13.8684, "flow_area": 151.057607}, rel_tol=1e-8,
               kind="hand", source="hand: NPS 1/2 Sch 80 ID 0.546 in = 0.546*25.4 = 13.8684 mm; A = pi/4*13.8684^2 = "
                                   "151.0576 mm^2"),
        Golden({"nps": "1 1/4", "schedule": "40"}, {"inside_diameter": "1.380 in"}, rel_tol=1e-12, kind="standard",
               source="ASME B36.10M (NRC ML12090A666): NPS 1-1/4 Sch 40 ID 1.380 in (spelling '1 1/4' accepted)"),
    ],
)
def pipe_dimensions(nps, schedule):
    row = get_table("fluids.pipe_schedule").row({"nps": nps, "schedule": schedule})
    idm = row["id"] * 25.4
    warns = []
    if (schedule == "40" and nps == "12") or (schedule == "80" and nps in ("10", "12")):
        weight = "standard weight (STD)" if schedule == "40" else "extra-strong (XS)"
        warns.append(f"NPS {nps} Schedule {schedule} is NOT {weight}: at this size the {weight.split(' (')[0]} wall "
                     "is thinner (larger bore) than the schedule wall given here. If the pipe was specified as "
                     f"{weight.split('(')[1].rstrip(')')}, take its wall from ASME B36.10M; it is not in this table")
    return {"outside_diameter": row["od"] * 25.4, "wall_thickness": row["wall"] * 25.4, "inside_diameter": idm,
            "flow_area": math.pi * idm ** 2 / 4.0, "_warnings": warns}


# =====================================================================================================================
@calculator(
    id="duct_pressure_drop",
    title="Air duct pressure drop: round or rectangular duct (fans, HVAC, enclosures)",
    description="Friction pressure drop of air in a round or rectangular duct (Darcy-Weisbach, Colebrook, "
                "hydraulic diameter) plus fitting losses, and the equal-friction round-equivalent diameter of a "
                "rectangular duct. Defaults are dry air at 20 degC, 1 atm.",
    inputs=[Input("flow_rate", "m^3/s", "air volume flow (e.g. '500 cfm', '0.25 m^3/s')", gt=0),
            Input("shape", description="duct cross-section", choices={"round": "give diameter",
                                                                      "rectangular": "give width and height"}),
            Input("diameter", "m", "round duct inside diameter", optional=True, gt=0),
            Input("width", "m", "rectangular duct inside width", optional=True, gt=0),
            Input("height", "m", "rectangular duct inside height", optional=True, gt=0),
            Input("length", "m", "duct length", min=0),
            Input("roughness", "m", "absolute roughness (galvanized steel duct ~0.09 mm per ASHRAE; use your source)",
                  min=0, max="5 mm"),
            Input("minor_loss_k", "1", "sum of fitting loss coefficients (based on the duct velocity)", min=0,
                  default=0, default_note="0 = straight duct only"),
            Input("density", "kg/m^3", "air density", gt=0, max=50, default="1.2041 kg/m^3",
                  default_note=USSA_AIR_DEFAULT + ": rho = 101325*0.0289644/(8.31432*293.15) = 1.2041 kg/m^3"),
            Input("dynamic_viscosity", "Pa*s", "air dynamic viscosity", gt=0, default="1.8134e-5 Pa*s",
                  default_note=USSA_AIR_DEFAULT + ": Sutherland mu(293.15 K) = 1.8134e-5 Pa s")],
    outputs=[Output("velocity", "m/s", "mean air velocity"), Output("hydraulic_diameter", "m", "D_h = 4A/P"),
             Output("equivalent_diameter", "m", "round duct with the same friction loss at the same flow "
                                                "(Huebscher); = D for round"),
             Output("reynolds", "1", "Reynolds number on D_h"), Output("friction_factor", "1", "Darcy friction factor"),
             Output("pressure_drop", "Pa", "total pressure drop (friction + fittings)"),
             Output("pressure_drop_per_m", "Pa/m", "friction pressure gradient")],
    formula=[("dp = (f L/D_h + sum K) rho V^2/2, f from Colebrook with Re = rho V D_h/mu", ASHRAE_DUCT),
             ("D_h = 4 A / P (rectangle 2ab/(a+b))", ASHRAE_DUCT),
             ("De = 1.30 (a b)^0.625 / (a + b)^0.25", HUEB)],
    assumptions=["incompressible air (pressure drop << absolute pressure)", "fully developed turbulent flow",
                 "aspect ratio of rectangular ducts below ~4:1 for the D_h method"],
    citations=[ASHRAE_DUCT, HUEB, COLEBROOK],
    confidence="medium",
    accuracy="Colebrook/D_h method about +/-15%; ASHRAE locators not checked against the printed handbook",
    tags=["duct", "air duct", "hvac", "fan", "pressure drop", "ventilation", "airflow", "cfm", "rectangular duct",
          "equivalent diameter", "enclosure cooling"],
    golden=[
        Golden({"flow_rate": "0.25 m^3/s", "shape": "round", "diameter": "0.2 m", "length": "10 m",
                "roughness": "0.09 mm"},
               {"velocity": 7.9577472, "reynolds": 105679.09, "pressure_drop": 38.0706374}, rel_tol=1e-6,
               kind="hand",
               source="hand (default air rho = 1.2041, mu = 1.8134e-5): V = 0.25/(pi*0.01) = 7.957747 m/s; "
                      "Re = 1.2041*7.957747*0.2/1.8134e-5 = 105679.09; Colebrook f(eps/D = 4.5e-4) = 0.01997134; "
                      "dp = 0.01997134*50*1.2041*7.957747^2/2 = 38.07064 Pa"),
        Golden({"flow_rate": "0.25 m^3/s", "shape": "rectangular", "width": "0.3 m", "height": "0.15 m",
                "length": "10 m", "roughness": "0.09 mm"},
               {"hydraulic_diameter": 0.2, "equivalent_diameter": 0.22850623, "pressure_drop": 19.5344198},
               rel_tol=1e-6, kind="hand",
               source="hand: D_h = 2*0.3*0.15/0.45 = 0.2 m; V = 0.25/0.045 = 5.555556 m/s; Re = 1.2041*5.555556*"
                      "0.2/1.8134e-5 = 73777.9; f = 0.02102534; dp = 0.02102534*50*1.2041*5.555556^2/2 = 19.53442 Pa; "
                      "De = 1.30*0.045^0.625/0.45^0.25 = 0.228506 m"),
        Golden({"flow_rate": "0.1 m^3/s", "shape": "rectangular", "width": "0.1 m", "height": "0.1 m",
                "length": "1 m", "roughness": "0.09 mm"}, {"equivalent_diameter": 0.109316534}, rel_tol=1e-8,
               kind="hand", source="hand: square duct De = 1.30*0.01^0.625/0.2^0.25 = 0.1093165 m (1.093 x side)"),
        Golden({"flow_rate": "0.1 m^3/s", "shape": "round", "length": "1 m", "roughness": "0.09 mm"},
               raises="InputError", kind="hand", source="round duct without diameter -> refused"),
    ],
)
def duct_pressure_drop(flow_rate, shape, diameter, width, height, length, roughness, minor_loss_k, density,
                       dynamic_viscosity):
    if shape == "round":
        if diameter is None:
            raise InputError("a round duct needs diameter", field="diameter", fix="give diameter (e.g. '200 mm')")
        area, dh, de = math.pi * diameter ** 2 / 4.0, diameter, diameter
    else:
        if width is None or height is None:
            raise InputError("a rectangular duct needs width and height", field="width",
                             fix="give width and height (e.g. '300 mm' and '150 mm')")
        area = width * height
        dh = 2.0 * width * height / (width + height)
        de = 1.30 * (width * height) ** 0.625 / (width + height) ** 0.25
    warns = []
    if shape == "rectangular" and max(width, height) / min(width, height) > 4:
        warns.append("aspect ratio above 4:1: the hydraulic-diameter friction estimate is less reliable")
    v = flow_rate / area
    re = density * v * dh / dynamic_viscosity
    if roughness / dh > 0.05:
        raise RangeError("relative roughness exceeds the Moody chart (0.05)", fix="check roughness and size units")
    f, reg, w2 = friction_factor(re, roughness / dh, "colebrook")
    warns += w2
    q = 0.5 * density * v * v
    grad = f / dh * q
    return {"velocity": v, "hydraulic_diameter": dh, "equivalent_diameter": de, "reynolds": re,
            "friction_factor": f, "pressure_drop": grad * length + minor_loss_k * q, "pressure_drop_per_m": grad,
            "_warnings": warns}


_ = (HAALAND, SWAMEE_JAIN, CHURCHILL, InputError)
