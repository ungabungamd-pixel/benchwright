"""Basic flow relations: continuity (Q = V A), Reynolds number, hydraulic diameter, Bernoulli / energy equation,
dynamic pressure and pitot tube, draining a tank through an orifice (Torricelli)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, InputError, RangeError, calculator, cite

from ._num import regime
from ._refs import CENGEL4, CIMBALA_08D, CIMBALA_08E, CIMBALA_NOTES, SI_G0, WHITE8, CONTINUITY

REYNOLDS = cite(CENGEL4, "Ch. 8, Sec. 8-2 (Re = rho V D/mu = V D/nu; laminar Re < ~2300, transitional 2300-4000, "
                         "turbulent > ~4000 in round pipes); Ch. 10 (flat plate: transition near Re_x ~ 5e5)")
HYD_DIAM = cite(WHITE8, "Ch. 6, flow in noncircular ducts: hydraulic diameter D_h = 4 A / P")
BERN = cite(WHITE8, "Ch. 3, Bernoulli equation and the steady-flow energy equation: p1/(rho g) + V1^2/(2g) + z1 + "
                    "h_pump = p2/(rho g) + V2^2/(2g) + z2 + h_loss")
PITOT = cite(WHITE8, "Ch. 3, stagnation pressure and the pitot-static tube: p0 - p = rho V^2/2 (incompressible)")
TORRICELLI = cite(WHITE8, "Ch. 3, Torricelli efflux velocity V = sqrt(2 g h); quasi-steady draining of a tank")
CIMBALA_E = cite(CIMBALA_NOTES, "Lesson 08E worked example (water 20 degC, D = 3.40 cm, Q = 35.2 L/min)", CIMBALA_08E)

G_IN = dict(default="9.80665 m/s^2", default_note=SI_G0, gt=0, max=300,
            range_note="local gravity: 9.78-9.83 m/s^2 on Earth")


@calculator(
    id="pipe_flow_rate",
    title="Pipe flow continuity: flow rate, velocity, diameter (Q = V pi D^2/4)",
    description="Solve Q = V A for a full round pipe: give exactly two of volumetric flow rate, mean velocity and "
                "inside diameter; the third and the flow area are calculated (e.g. L/min and mm to m/s).",
    inputs=[Input("flow_rate", "m^3/s", "volumetric flow rate Q (e.g. '35 L/min', '10 gpm')", optional=True, gt=0),
            Input("velocity", "m/s", "mean flow velocity V", optional=True, gt=0),
            Input("diameter", "m", "pipe inside diameter D", optional=True, gt=0)],
    outputs=[Output("flow_rate", "m^3/s", "volumetric flow rate"), Output("velocity", "m/s", "mean velocity"),
             Output("diameter", "m", "inside diameter"), Output("area", "m^2", "flow area pi D^2/4")],
    formula=["A = pi D^2 / 4", "Q = V A", "D = sqrt(4 Q / (pi V))"],
    assumptions=["pipe running full", "incompressible, steady flow", "V is the cross-section mean velocity"],
    citations=[CONTINUITY],
    confidence="high",
    constraints=[Constraint.exactly(2, ["flow_rate", "velocity", "diameter"])],
    tags=["flow rate", "velocity", "continuity", "pipe", "hose", "pipe size", "gpm", "lpm", "volumetric flow"],
    golden=[
        Golden({"flow_rate": "35.2 L/min", "diameter": "3.40 cm"}, {"velocity": 0.646165}, rel_tol=2e-6,
               kind="published", source="Cimbala ME 320 Lesson 08E example: Q = 35.2 L/min, D = 3.40 cm -> "
                                        "V = 0.646165 m/s"),
        Golden({"flow_rate": "2.06 L/min", "diameter": "10.4 mm"}, {"velocity": 0.404166}, rel_tol=2e-6,
               kind="published", source="Cimbala ME 320 Lesson 08D example: Q = 2.06 L/min, D = 10.4 mm -> "
                                        "V = 0.404166 m/s"),
        Golden({"flow_rate": "0.2 m^3/s", "velocity": "6.3662 m/s"}, {"diameter": 0.2}, rel_tol=1e-5, kind="hand",
               source="hand: D = sqrt(4*0.2/(pi*6.3662)) = 0.2000 m (White Ex. 6.6 pipe, V = 6.37 m/s)"),
    ],
)
def pipe_flow_rate(flow_rate, velocity, diameter):
    if diameter is None:
        diameter = math.sqrt(4.0 * flow_rate / (math.pi * velocity))
    area = math.pi * diameter ** 2 / 4.0
    if flow_rate is None:
        flow_rate = velocity * area
    elif velocity is None:
        velocity = flow_rate / area
    return {"flow_rate": flow_rate, "velocity": velocity, "diameter": diameter, "area": area}


@calculator(
    id="reynolds_number",
    title="Reynolds number and flow regime (laminar / transitional / turbulent)",
    description="Re = rho V L / mu = V L / nu for a pipe (L = inside or hydraulic diameter) or a flat plate "
                "(L = distance from the leading edge), with the flow regime. Give either the kinematic viscosity, "
                "or the density and the dynamic viscosity.",
    inputs=[Input("velocity", "m/s", "mean flow velocity (pipe) or free-stream velocity (plate)", min=0),
            Input("length", "m", "characteristic length: pipe diameter / hydraulic diameter / plate length", gt=0),
            Input("kinematic_viscosity", "m^2/s", "kinematic viscosity nu", optional=True, gt=0),
            Input("density", "kg/m^3", "fluid density (with dynamic_viscosity)", optional=True, gt=0),
            Input("dynamic_viscosity", "Pa*s", "dynamic viscosity mu (with density)", optional=True, gt=0),
            Input("geometry", description="what the length refers to", default="pipe",
                  default_note="internal pipe/duct flow is the most common use",
                  choices={"pipe": "internal flow; laminar < 2300, turbulent > 4000",
                           "flat_plate": "boundary layer; transition ~5e5", "other": "no regime classification"})],
    outputs=[Output("reynolds", "1", "Reynolds number"),
             Output("regime", "text", "laminar / transitional / turbulent (pipe: 2300 / 4000; plate: 5e5)")],
    formula=["Re = V L / nu = rho V L / mu"],
    assumptions=["Newtonian fluid", "regime limits are the usual engineering values; real transition depends on "
                 "inlet disturbances and wall roughness"],
    citations=[REYNOLDS, CIMBALA_E],
    confidence="high",
    constraints=[Constraint("give kinematic_viscosity OR (density and dynamic_viscosity)",
                            lambda v: (v["kinematic_viscosity"] is not None and v["density"] is None
                                       and v["dynamic_viscosity"] is None)
                            or (v["kinematic_viscosity"] is None and v["density"] is not None
                                and v["dynamic_viscosity"] is not None),
                            fix="pass kinematic_viscosity alone, or both density and dynamic_viscosity")],
    tags=["reynolds", "reynolds number", "laminar", "turbulent", "transition", "flow regime", "dimensionless"],
    golden=[
        Golden({"velocity": "0.646165 m/s", "length": "0.0340 m", "density": "998.0 kg/m^3",
                "dynamic_viscosity": "1.002e-3 Pa*s"}, {"reynolds": 21882, "regime": "turbulent"}, rel_tol=5e-5,
               kind="published", source="Cimbala ME 320 Lesson 08E example: Re = 998.0*0.646165*0.0340/1.002e-3 "
                                        "= 21882 (turbulent)"),
        Golden({"velocity": "6.45 m/s", "length": "2.54 cm", "density": "998.0 kg/m^3",
                "dynamic_viscosity": "1.002e-3 Pa*s"}, {"reynolds": 163176}, rel_tol=5e-6, kind="published",
               source="Cimbala ME 320 Lesson 08F example: Re = 998.0*6.45*0.0254/1.002e-3 = 163176"),
        Golden({"velocity": "1 m/s", "length": "0.5 m", "kinematic_viscosity": "1.5e-5 m^2/s",
                "geometry": "flat_plate"}, {"reynolds": 33333.333, "regime": "laminar"}, rel_tol=1e-7, kind="hand",
               source="hand: Re = 1*0.5/1.5e-5 = 33333.3 < 5e5 -> laminar boundary layer"),
        Golden({"velocity": "1 m/s", "length": "0.5 m", "density": "1000 kg/m^3"}, raises="InputError", kind="hand",
               source="density without dynamic viscosity -> refused"),
    ],
)
def reynolds_number(velocity, length, kinematic_viscosity, density, dynamic_viscosity, geometry):
    nu = kinematic_viscosity if kinematic_viscosity is not None else dynamic_viscosity / density
    re = velocity * length / nu
    if geometry == "pipe":
        reg = regime(re)
    elif geometry == "flat_plate":
        reg = "laminar" if re < 5e5 else "transitional or turbulent (Re_x >= 5e5)"
    else:
        reg = "not classified (geometry 'other')"
    return {"reynolds": re, "regime": reg}


@calculator(
    id="hydraulic_diameter",
    title="Hydraulic diameter of a duct (rectangle, annulus, any shape: D_h = 4A/P)",
    description="Hydraulic diameter for friction and Reynolds number in non-circular ducts: rectangle (width, "
                "height), annulus (outer and inner diameter) or a general section (area and wetted perimeter).",
    inputs=[Input("shape", description="cross-section shape",
                  choices={"rectangle": "give width and height", "annulus": "give outer_diameter and inner_diameter",
                           "general": "give area and wetted_perimeter"}),
            Input("width", "m", "rectangle width", optional=True, gt=0),
            Input("height", "m", "rectangle height", optional=True, gt=0),
            Input("outer_diameter", "m", "annulus outer (pipe inside) diameter", optional=True, gt=0),
            Input("inner_diameter", "m", "annulus inner (tube outside) diameter", optional=True, gt=0),
            Input("area", "m^2", "flow cross-section area", optional=True, gt=0),
            Input("wetted_perimeter", "m", "wetted perimeter", optional=True, gt=0)],
    outputs=[Output("hydraulic_diameter", "m", "hydraulic diameter D_h = 4 A / P"),
             Output("area", "m^2", "flow area"), Output("wetted_perimeter", "m", "wetted perimeter")],
    formula=["D_h = 4 A / P", "rectangle: D_h = 2 a b / (a + b)", "annulus: D_h = D_o - D_i"],
    assumptions=["duct running full", "D_h is adequate for turbulent friction (within ~15%); laminar non-circular "
                 "ducts need shape-specific friction constants"],
    citations=[HYD_DIAM],
    confidence="high",
    tags=["hydraulic diameter", "rectangular duct", "annulus", "noncircular", "duct", "channel"],
    golden=[
        Golden({"shape": "rectangle", "width": "0.3 m", "height": "0.2 m"},
               {"hydraulic_diameter": 0.24, "area": 0.06, "wetted_perimeter": 1.0}, rel_tol=1e-12, kind="hand",
               source="hand: A = 0.3*0.2 = 0.06; P = 2*(0.3+0.2) = 1.0; D_h = 4*0.06/1.0 = 0.24 m"),
        Golden({"shape": "annulus", "outer_diameter": "50 mm", "inner_diameter": "30 mm"},
               {"hydraulic_diameter": 0.02}, rel_tol=1e-12, kind="hand",
               source="hand: D_h = 4*(pi/4)(0.05^2-0.03^2)/(pi(0.05+0.03)) = 0.05-0.03 = 0.02 m"),
        Golden({"shape": "general", "area": "0.01 m^2", "wetted_perimeter": "0.4 m"}, {"hydraulic_diameter": 0.1},
               rel_tol=1e-12, kind="hand", source="hand: D_h = 4*0.01/0.4 = 0.1 m"),
        Golden({"shape": "rectangle", "width": "0.3 m"}, raises="InputError", kind="hand",
               source="rectangle without height -> refused"),
    ],
)
def hydraulic_diameter(shape, width, height, outer_diameter, inner_diameter, area, wetted_perimeter):
    def need(**kw):
        miss = [k for k, v in kw.items() if v is None]
        if miss:
            raise InputError(f"shape '{shape}' needs {', '.join(kw)} (missing {', '.join(miss)})", field=miss[0],
                             fix=f"give {', '.join(kw)}")
    if shape == "rectangle":
        need(width=width, height=height)
        a, p = width * height, 2.0 * (width + height)
    elif shape == "annulus":
        need(outer_diameter=outer_diameter, inner_diameter=inner_diameter)
        if inner_diameter >= outer_diameter:
            raise RangeError("inner_diameter must be smaller than outer_diameter", field="inner_diameter",
                             fix="swap the two diameters")
        a = math.pi / 4.0 * (outer_diameter ** 2 - inner_diameter ** 2)
        p = math.pi * (outer_diameter + inner_diameter)
    else:
        need(area=area, wetted_perimeter=wetted_perimeter)
        a, p = area, wetted_perimeter
        if p * p < 4 * math.pi * a * (1 - 1e-9):
            raise RangeError("the perimeter is too short for that area (a circle has the shortest perimeter, "
                             "P >= sqrt(4 pi A))", fix="check area and wetted_perimeter")
    return {"hydraulic_diameter": 4.0 * a / p, "area": a, "wetted_perimeter": p}


@calculator(
    id="bernoulli_energy",
    title="Bernoulli / energy equation between two points (with pump head and losses)",
    description="Pressure at point 2 from the steady-flow energy equation p1/(rho g) + V1^2/(2g) + z1 + h_pump = "
                "p2/(rho g) + V2^2/(2g) + z2 + h_loss. With zero pump head and losses this is Bernoulli's equation.",
    inputs=[Input("p1", "Pa", "pressure at point 1 (absolute or gauge; p2 comes out the same kind)"),
            Input("v1", "m/s", "mean velocity at point 1", min=0),
            Input("z1", "m", "elevation of point 1"),
            Input("v2", "m/s", "mean velocity at point 2", min=0),
            Input("z2", "m", "elevation of point 2"),
            Input("density", "kg/m^3", "fluid density", gt=0, max=25000),
            Input("head_loss", "m", "irreversible head loss between 1 and 2", min=0, default="0 m",
                  default_note="0 = ideal (Bernoulli)"),
            Input("pump_head", "m", "useful head added by a pump between 1 and 2 (negative for a turbine)",
                  default="0 m", default_note="0 = no machine"),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("p2", "Pa", "pressure at point 2"),
             Output("total_head_1", "m", "energy head at 1 (p1/(rho g) + V1^2/2g + z1)"),
             Output("total_head_2", "m", "energy head at 2")],
    formula=["p2 = p1 + rho (V1^2 - V2^2)/2 + rho g (z1 - z2) + rho g (h_pump - h_loss)"],
    assumptions=["steady, incompressible flow", "uniform velocity at each section (kinetic-energy factor 1)",
                 "points on the same streamline / connected by the flow"],
    citations=[BERN],
    confidence="high",
    tags=["bernoulli", "energy equation", "pressure", "elevation", "velocity head", "head", "pump head"],
    golden=[
        Golden({"p1": "200 kPa", "v1": "2 m/s", "z1": "0 m", "v2": "4 m/s", "z2": "5 m", "density": "1000 kg/m^3"},
               {"p2": 144966.75}, rel_tol=1e-12, kind="hand",
               source="hand: p2 = 200000 + 0.5*1000*(4 - 16) - 1000*9.80665*5 = 144966.75 Pa"),
        Golden({"p1": "200 kPa", "v1": "2 m/s", "z1": "0 m", "v2": "4 m/s", "z2": "5 m", "density": "1000 kg/m^3",
                "pump_head": "10 m", "head_loss": "2 m"}, {"p2": 223419.95}, rel_tol=1e-12, kind="hand",
               source="hand: p2 = 144966.75 + 1000*9.80665*(10 - 2) = 223419.95 Pa"),
    ],
)
def bernoulli_energy(p1, v1, z1, v2, z2, density, head_loss, pump_head, g):
    p2 = p1 + 0.5 * density * (v1 ** 2 - v2 ** 2) + density * g * (z1 - z2) + density * g * (pump_head - head_loss)
    h1 = p1 / (density * g) + v1 ** 2 / (2 * g) + z1
    h2 = p2 / (density * g) + v2 ** 2 / (2 * g) + z2
    warns = []
    if p2 < 0:
        warns.append("p2 is negative: if p1 was absolute this is impossible (the liquid would cavitate/the flow "
                     "would separate); if p1 was gauge, p2 is a vacuum - check against the vapour pressure")
    return {"p2": p2, "total_head_1": h1, "total_head_2": h2, "_warnings": warns}


@calculator(
    id="dynamic_pressure",
    title="Dynamic pressure / pitot tube velocity (q = rho V^2 / 2)",
    description="Dynamic (velocity) pressure from velocity, or flow velocity from a pitot-static differential "
                "pressure. Give exactly one of velocity and dynamic_pressure.",
    inputs=[Input("density", "kg/m^3", "fluid density (air ~1.2 kg/m^3)", gt=0, max=25000),
            Input("velocity", "m/s", "flow velocity", optional=True, min=0),
            Input("dynamic_pressure", "Pa", "dynamic pressure = pitot total minus static pressure", optional=True,
                  min=0)],
    outputs=[Output("velocity", "m/s", "flow velocity"), Output("dynamic_pressure", "Pa", "dynamic pressure q")],
    formula=["q = rho V^2 / 2", "V = sqrt(2 q / rho)"],
    assumptions=["incompressible flow (gases: Mach < ~0.3, about 100 m/s in air)", "pitot aligned with the flow"],
    citations=[PITOT],
    confidence="high",
    constraints=[Constraint.exactly(1, ["velocity", "dynamic_pressure"])],
    tags=["dynamic pressure", "pitot", "velocity pressure", "airspeed", "stagnation", "wind pressure"],
    golden=[
        Golden({"density": "1.225 kg/m^3", "velocity": "50 m/s"}, {"dynamic_pressure": 1531.25}, rel_tol=1e-12,
               kind="hand", source="hand: q = 0.5*1.225*50^2 = 1531.25 Pa"),
        Golden({"density": "1.2 kg/m^3", "dynamic_pressure": "500 Pa"}, {"velocity": 28.8675135}, rel_tol=1e-8,
               kind="hand", source="hand: V = sqrt(2*500/1.2) = 28.8675135 m/s"),
    ],
)
def dynamic_pressure(density, velocity, dynamic_pressure):
    if velocity is None:
        velocity = math.sqrt(2.0 * dynamic_pressure / density)
    else:
        dynamic_pressure = 0.5 * density * velocity ** 2
    warns = []
    if density < 50 and velocity > 100:
        warns.append(f"V = {velocity:.0f} m/s in a gas: Mach number may exceed 0.3; compressibility makes the "
                     "incompressible pitot formula inaccurate")
    return {"velocity": velocity, "dynamic_pressure": dynamic_pressure, "_warnings": warns}


@calculator(
    id="tank_drain_time",
    title="Tank draining through a bottom orifice: outflow and drain time (Torricelli)",
    description="Quasi-steady draining of a vertical cylindrical tank through a round orifice/drain in the bottom: "
                "initial outflow velocity and flow rate, and the time to fall from the initial to the final level.",
    inputs=[Input("tank_diameter", "m", "inside diameter of the (vertical, cylindrical) tank", gt=0),
            Input("orifice_diameter", "m", "diameter of the drain orifice", gt=0),
            Input("initial_level", "m", "initial liquid height above the orifice", gt=0),
            Input("final_level", "m", "final liquid height above the orifice", min=0, default="0 m",
                  default_note="0 = completely drained"),
            Input("discharge_coefficient", "1", "orifice discharge coefficient Cd (1 = ideal; a sharp-edged "
                  "orifice is much lower - use a handbook/measured value)", gt=0, max=1),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("initial_velocity", "m/s", "ideal efflux velocity sqrt(2 g h0) at the start"),
             Output("initial_flow_rate", "m^3/s", "outflow Cd A_o sqrt(2 g h0) at the start"),
             Output("drain_time", "s", "time to go from initial_level to final_level")],
    formula=["V = sqrt(2 g h)", "Q = Cd A_o sqrt(2 g h)",
             "t = (A_t/(Cd A_o)) sqrt(2/g) (sqrt(h0) - sqrt(h1))"],
    assumptions=["quasi-steady flow (orifice much smaller than the tank)", "tank open to atmosphere, free jet",
                 "constant Cd", "vertical tank of constant cross-section"],
    citations=[TORRICELLI],
    confidence="high",
    constraints=[Constraint("final_level < initial_level", lambda v: v["final_level"] < v["initial_level"],
                            fix="final_level must be below initial_level"),
                 Constraint("orifice_diameter < tank_diameter / 3",
                            lambda v: v["orifice_diameter"] < v["tank_diameter"] / 3,
                            fix="the quasi-steady formula needs an orifice much smaller than the tank")],
    tags=["tank", "drain", "draining time", "torricelli", "orifice", "outflow", "empty", "reservoir"],
    golden=[
        Golden({"tank_diameter": "1 m", "orifice_diameter": "5 cm", "initial_level": "2 m",
                "discharge_coefficient": 1}, {"drain_time": 255.46396542, "initial_velocity": 6.2631142,
                                              "initial_flow_rate": 0.0122975961}, rel_tol=1e-8, kind="hand",
               source="hand: A_t/A_o = (1/0.05)^2 = 400; t = 400*sqrt(2/9.80665)*sqrt(2) = 255.464 s; "
                      "V0 = sqrt(2*9.80665*2) = 6.263114 m/s; Q0 = (pi/4)(0.05^2)*6.263114 = 0.0122976 m^3/s"),
        Golden({"tank_diameter": "1 m", "orifice_diameter": "5 cm", "initial_level": "2 m", "final_level": "0.5 m",
                "discharge_coefficient": 0.61}, {"drain_time": 209.39669297}, rel_tol=1e-8, kind="hand",
               source="hand: t = 400/0.61*sqrt(2/9.80665)*(sqrt(2) - sqrt(0.5)) = 209.3967 s"),
    ],
)
def tank_drain_time(tank_diameter, orifice_diameter, initial_level, final_level, discharge_coefficient, g):
    at = math.pi / 4.0 * tank_diameter ** 2
    ao = math.pi / 4.0 * orifice_diameter ** 2
    v0 = math.sqrt(2.0 * g * initial_level)
    t = at / (discharge_coefficient * ao) * math.sqrt(2.0 / g) * (math.sqrt(initial_level) - math.sqrt(final_level))
    return {"initial_velocity": v0, "initial_flow_rate": discharge_coefficient * ao * v0, "drain_time": t}


_ = (CIMBALA_08D,)
