"""Fluid statics: hydrostatic pressure / pressure head, U-tube manometer, buoyancy, force on a submerged plane
surface, capillary rise."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, constants

from ._refs import CENGEL4, SI_G0, WHITE8

HYDRO = cite(WHITE8, "Ch. 2, hydrostatic pressure distribution in a fluid at rest: p = p_a + rho g h")
MANO = cite(WHITE8, "Ch. 2, manometry: pressure change rho g dz through each fluid column")
ARCHIMEDES = cite(WHITE8, "Ch. 2, buoyancy (Archimedes): F_B = rho_fluid g V_displaced")
PLANE = cite(WHITE8, "Ch. 2, hydrostatic forces on plane surfaces: F = p_cg A, y_cp = y_cg + I_xx/(y_cg A) "
                     "(gauge pressure, free surface at atmospheric pressure)")
CAPILLARY = cite(CENGEL4, "Ch. 2, Sec. 2-8 (surface tension and capillary effect): h = 2 sigma cos(phi)/(rho g R)")

G_IN = dict(default="9.80665 m/s^2", default_note=SI_G0, gt=0, max=300,
            range_note="local gravity: 9.78-9.83 m/s^2 on Earth; up to ~25 m/s^2 elsewhere in the solar system")


@calculator(
    id="hydrostatic_pressure",
    title="Hydrostatic pressure at depth / pressure head (p = p0 + rho g h)",
    description="Pressure in a liquid at rest: give the depth to get gauge and absolute pressure, or give a gauge "
                "pressure to get the equivalent depth (pressure head), e.g. tank level from a pressure sensor.",
    inputs=[Input("density", "kg/m^3", "liquid density (water ~998 kg/m^3 at 20 degC)", gt=0, max=25000),
            Input("depth", "m", "vertical depth below the free surface", optional=True, min=0),
            Input("gauge_pressure", "Pa", "pressure above the surface pressure (gauge) at the point", optional=True,
                  min=0),
            Input("surface_pressure", "Pa", "absolute pressure acting on the free surface", min=0,
                  default="101325 Pa", default_note="standard atmosphere 101325 Pa (exact)"),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("depth", "m", "depth below the free surface (pressure head)"),
             Output("gauge_pressure", "Pa", "gauge pressure rho g h"),
             Output("absolute_pressure", "Pa", "absolute pressure p0 + rho g h")],
    formula=["p_gauge = rho g h", "p_abs = p_surface + rho g h", "h = p_gauge / (rho g)"],
    assumptions=["fluid at rest", "constant density (incompressible liquid)", "uniform gravity"],
    citations=[HYDRO],
    confidence="high",
    constraints=[Constraint.exactly(1, ["depth", "gauge_pressure"])],
    tags=["hydrostatic", "pressure", "depth", "head", "pressure head", "tank level", "water column", "submerged"],
    golden=[
        Golden({"density": "998.16 kg/m^3", "depth": "10 m"},
               {"gauge_pressure": 97886.05764, "absolute_pressure": 199211.05764}, rel_tol=1e-9, kind="hand",
               source="hand: 998.16*9.80665*10 = 97886.05764 Pa; + 101325 = 199211.05764 Pa"),
        Golden({"density": "998.16 kg/m^3", "gauge_pressure": "1 bar"}, {"depth": 10.2159595}, rel_tol=1e-7,
               kind="hand", source="hand: h = 100000/(998.16*9.80665) = 10.2159595 m of water at 20 degC"),
        Golden({"density": "1000 kg/m^3", "depth": "1 m", "gauge_pressure": "1 kPa"}, raises="InputError",
               kind="hand", source="both depth and gauge_pressure given -> refused (give exactly one)"),
    ],
)
def hydrostatic_pressure(density, depth, gauge_pressure, surface_pressure, g):
    if depth is None:
        depth = gauge_pressure / (density * g)
    else:
        gauge_pressure = density * g * depth
    return {"depth": depth, "gauge_pressure": gauge_pressure, "absolute_pressure": surface_pressure + gauge_pressure}


@calculator(
    id="manometer_u_tube",
    title="U-tube manometer differential pressure (dp = (rho_m - rho_f) g h)",
    description="Pressure difference indicated by a U-tube manometer with a gauge liquid of density rho_m under a "
                "process fluid of density rho_f (use 0 for a gas such as air), reading h.",
    inputs=[Input("gauge_fluid_density", "kg/m^3", "density of the manometer liquid (mercury ~13534 at 25 degC)",
                  gt=0, max=25000),
            Input("process_fluid_density", "kg/m^3", "density of the fluid above the manometer liquid (0 for a gas)",
                  min=0, max=25000),
            Input("reading", "m", "difference in liquid levels h", min=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("pressure_difference", "Pa", "p1 - p2 indicated by the manometer")],
    formula=["p1 - p2 = (rho_m - rho_f) g h"],
    assumptions=["static fluids", "both legs filled with the same process fluid above the gauge liquid",
                 "capillary effects negligible (tube > ~10 mm)"],
    citations=[MANO],
    confidence="high",
    constraints=[Constraint("gauge_fluid_density > process_fluid_density",
                            lambda v: v["gauge_fluid_density"] > v["process_fluid_density"],
                            fix="the gauge liquid must be denser than the process fluid")],
    tags=["manometer", "u-tube", "differential pressure", "mercury", "inches of water", "pressure measurement"],
    golden=[
        Golden({"gauge_fluid_density": "13595.1 kg/m^3", "process_fluid_density": "0 kg/m^3", "reading": "1 mm"},
               {"pressure_difference": 133.322387}, rel_tol=1e-8, kind="standard",
               source="NIST SP 811 App. B.8: conventional millimeter of mercury = 1.333224 E+02 Pa "
                      "(rho = 13595.1 kg/m^3, g_n); hand: 13595.1*9.80665*0.001 = 133.322387 Pa"),
        Golden({"gauge_fluid_density": "13595.1 kg/m^3", "process_fluid_density": "998.16 kg/m^3",
                "reading": "100 mm"}, {"pressure_difference": 12353.3781651}, rel_tol=1e-9, kind="hand",
               source="hand: (13595.1 - 998.16)*9.80665*0.1 = 12353.3781651 Pa (mercury under water)"),
    ],
)
def manometer_u_tube(gauge_fluid_density, process_fluid_density, reading, g):
    return {"pressure_difference": (gauge_fluid_density - process_fluid_density) * g * reading}


@calculator(
    id="buoyancy",
    title="Buoyancy (Archimedes): buoyant force, weight, net force, does it float",
    description="Buoyant force on a fully submerged body of volume V, its weight, the net upward force, whether it "
                "floats, and the submerged volume fraction when floating. Give the body's density or its mass.",
    inputs=[Input("fluid_density", "kg/m^3", "density of the surrounding fluid", gt=0, max=25000),
            Input("volume", "m^3", "volume of the body", gt=0),
            Input("body_density", "kg/m^3", "average density of the body", optional=True, gt=0),
            Input("body_mass", "kg", "mass of the body", optional=True, gt=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("buoyant_force", "N", "buoyant force when fully submerged, rho_f g V"),
             Output("weight", "N", "weight of the body m g"),
             Output("net_upward_force", "N", "buoyant force minus weight when fully submerged (negative = sinks)"),
             Output("floats", "bool", "true if the body floats (average density below the fluid's)"),
             Output("submerged_fraction", "1", "fraction of the volume below the surface at equilibrium "
                                               "(1 if it sinks)"),
             Output("body_density", "kg/m^3", "average density of the body")],
    formula=["F_B = rho_f g V", "W = m g = rho_b g V", "F_net = F_B - W", "floating fraction = rho_b / rho_f"],
    assumptions=["fluid at rest, uniform density", "rigid body; average density used"],
    citations=[ARCHIMEDES],
    confidence="high",
    constraints=[Constraint.exactly(1, ["body_density", "body_mass"])],
    tags=["buoyancy", "archimedes", "float", "sink", "submerged", "boat", "displacement", "upthrust"],
    golden=[
        Golden({"fluid_density": "1000 kg/m^3", "volume": "1 L", "body_density": "2700 kg/m^3"},
               {"buoyant_force": 9.80665, "weight": 26.477955, "net_upward_force": -16.671305, "floats": False,
                "submerged_fraction": 1.0}, rel_tol=1e-9, kind="hand",
               source="hand: F_B = 1000*9.80665*0.001 = 9.80665 N; W = 2700*9.80665*0.001 = 26.477955 N; "
                      "net = 9.80665 - 26.477955 = -16.671305 N (aluminium block sinks)"),
        Golden({"fluid_density": "1000 kg/m^3", "volume": "0.002 m^3", "body_mass": "1 kg"},
               {"floats": True, "submerged_fraction": 0.5, "body_density": 500.0}, rel_tol=1e-12, kind="hand",
               source="hand: rho_b = 1/0.002 = 500 kg/m^3 < 1000 -> floats with 500/1000 = 0.5 submerged"),
    ],
)
def buoyancy(fluid_density, volume, body_density, body_mass, g):
    if body_density is None:
        body_density = body_mass / volume
    fb = fluid_density * g * volume
    w = body_density * g * volume
    floats = body_density < fluid_density
    return {"buoyant_force": fb, "weight": w, "net_upward_force": fb - w, "floats": floats,
            "submerged_fraction": body_density / fluid_density if floats else 1.0, "body_density": body_density}


@calculator(
    id="submerged_plane_force",
    title="Hydrostatic force and center of pressure on a submerged rectangular plate/gate",
    description="Resultant hydrostatic (gauge) force on a flat rectangular plate, gate or tank wall of width b and "
                "length L (measured along the plate), inclined at angle theta to the horizontal, with its top edge "
                "at depth h_top below the free surface; and the location of the center of pressure.",
    inputs=[Input("density", "kg/m^3", "liquid density", gt=0, max=25000),
            Input("width", "m", "plate width b (horizontal, parallel to the surface)", gt=0),
            Input("length", "m", "plate length L measured along the plate (down the slope)", gt=0),
            Input("top_depth", "m", "vertical depth of the plate's top edge below the free surface", min=0),
            Input("angle", "deg", "inclination of the plate from the horizontal (90 deg = vertical wall)",
                  gt=0, max=90, range_note="0 < angle <= 90 deg"),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("force", "N", "resultant hydrostatic force (gauge pressure; atmosphere acts on both sides)"),
             Output("centroid_depth", "m", "vertical depth of the plate centroid h_c"),
             Output("center_of_pressure_depth", "m", "vertical depth of the center of pressure"),
             Output("center_of_pressure_from_top", "m", "distance of the center of pressure below the top edge, "
                                                        "measured along the plate")],
    formula=["h_c = h_top + (L/2) sin(theta)", "F = rho g h_c b L", "y_c = h_c / sin(theta)",
             "y_cp = y_c + I_xc/(y_c A), I_xc = b L^3/12, A = b L", "depth_cp = y_cp sin(theta)"],
    assumptions=["liquid at rest, constant density", "gauge pressure (atmospheric pressure on both faces)",
                 "rectangular plate, edges parallel/perpendicular to the free surface"],
    citations=[PLANE],
    confidence="high",
    tags=["hydrostatic force", "gate", "tank wall", "dam", "center of pressure", "submerged surface", "plate"],
    golden=[
        Golden({"density": "1000 kg/m^3", "width": "1 m", "length": "2 m", "top_depth": "0 m", "angle": "90 deg"},
               {"force": 19613.3, "center_of_pressure_depth": 1.3333333333, "centroid_depth": 1.0},
               rel_tol=1e-9, kind="hand",
               source="hand: vertical gate, top at surface: h_c = 1 m, F = 1000*9.80665*1*2 = 19613.3 N; "
                      "y_cp = 1 + (1*2^3/12)/(1*2) = 1.3333 m (= 2/3 of the height)"),
        Golden({"density": "1000 kg/m^3", "width": "2 m", "length": "3 m", "top_depth": "1 m", "angle": "60 deg"},
               {"force": 135275.172234, "center_of_pressure_depth": 2.5437056467,
                "center_of_pressure_from_top": 1.7825177413}, rel_tol=1e-9, kind="hand",
               source="hand: h_c = 1 + 1.5*sin60 = 2.2990381; F = 1000*9.80665*2.2990381*6 = 135275.172 N; "
                      "y_c = 2.2990381/sin60 = 2.6547005; I = 2*27/12 = 4.5; y_cp - y_c = 4.5/(2.6547005*6) = "
                      "0.2825177; depth_cp = (2.6547005 + 0.2825177)*sin60 = 2.5437056 m; from top = 1.5 + "
                      "0.2825177 = 1.7825177 m"),
    ],
)
def submerged_plane_force(density, width, length, top_depth, angle, g):
    s = math.sin(math.radians(angle))
    hc = top_depth + 0.5 * length * s
    if hc <= 0:
        raise RangeError("the plate centroid is at the free surface (zero depth)", fix="check top_depth and angle")
    area = width * length
    force = density * g * hc * area
    yc = hc / s
    offset = (width * length ** 3 / 12.0) / (yc * area)
    return {"force": force, "centroid_depth": hc, "center_of_pressure_depth": (yc + offset) * s,
            "center_of_pressure_from_top": 0.5 * length + offset}


@calculator(
    id="capillary_rise",
    title="Capillary rise or depression in a small tube (Jurin's law)",
    description="Height a liquid climbs (or is depressed, negative) in a small round tube due to surface tension: "
                "useful for wicking, small sensor ports and tubes.",
    inputs=[Input("surface_tension", "N/m", "liquid surface tension (water ~0.073 N/m at 20 degC)", gt=0, max=1),
            Input("contact_angle", "deg", "contact angle phi (0 deg = perfectly wetting; mercury on glass ~130 deg)",
                  min=0, max=180),
            Input("density", "kg/m^3", "liquid density", gt=0, max=25000),
            Input("tube_diameter", "m", "inside diameter of the tube", gt=0, max="20 mm",
                  range_note="the formula assumes a small tube (meniscus ~ spherical); for wide tubes the rise is "
                             "smaller"),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("rise", "m", "capillary rise h (negative = depression)")],
    formula=["h = 2 sigma cos(phi) / (rho g R),  R = D/2"],
    assumptions=["static equilibrium", "clean tube, uniform circular cross-section",
                 "meniscus is a spherical cap (small tube)"],
    citations=[CAPILLARY],
    confidence="high",
    tags=["capillary", "surface tension", "wicking", "meniscus", "contact angle", "jurin"],
    golden=[
        Golden({"surface_tension": "0.073 N/m", "contact_angle": "0 deg", "density": "1000 kg/m^3",
                "tube_diameter": "0.6 mm"}, {"rise": 0.049626189}, rel_tol=1e-8, kind="hand",
               source="hand: water in a 0.6 mm glass tube: h = 2*0.073*cos0/(1000*9.80665*0.0003) = 0.049626 m "
                      "(~5 cm, cf. the Cengel & Cimbala Ch. 2 capillary example)"),
        Golden({"surface_tension": "0.485 N/m", "contact_angle": "130 deg", "density": "13534 kg/m^3",
                "tube_diameter": "1 mm"}, {"rise": -0.0093955537}, rel_tol=1e-7, kind="hand",
               source="hand: mercury: h = 2*0.485*cos130/(13534*9.80665*0.0005) = -0.0093956 m (depression)"),
    ],
)
def capillary_rise(surface_tension, contact_angle, density, tube_diameter, g):
    return {"rise": 2.0 * surface_tension * math.cos(math.radians(contact_angle)) / (density * g * tube_diameter / 2)}


_ = constants
