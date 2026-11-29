"""Open-channel flow: uniform flow with the Manning formula (rectangular, trapezoidal, partly full circular pipe)
and critical depth of a rectangular channel."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, InputError, Output, RangeError, calculator, cite

from ._refs import SI_G0, WHITE8

MANNING = cite(WHITE8, "Ch. 10, uniform flow: Manning formula V = (alpha/n) R_h^(2/3) S0^(1/2), alpha = 1.0 in SI "
                       "units (1.486 in BG); Froude number Fr = V / sqrt(g A / b_top)")
CRITICAL = cite(WHITE8, "Ch. 10, specific energy and critical depth of a rectangular channel: y_c = (q^2/g)^(1/3), "
                        "V_c = sqrt(g y_c), E_min = 3 y_c / 2")

G_IN = dict(default="9.80665 m/s^2", default_note=SI_G0, gt=0, max=300,
            range_note="local gravity: 9.78-9.83 m/s^2 on Earth")


def _section(shape, depth, bottom_width, side_slope, diameter):
    """(area, wetted perimeter, top width) of the flow section."""
    if shape == "rectangular":
        if bottom_width is None:
            raise InputError("a rectangular channel needs bottom_width", field="bottom_width", fix="give bottom_width")
        return bottom_width * depth, bottom_width + 2.0 * depth, bottom_width
    if shape == "trapezoidal":
        if bottom_width is None or side_slope is None:
            raise InputError("a trapezoidal channel needs bottom_width and side_slope", field="side_slope",
                             fix="give bottom_width and side_slope (horizontal run per unit rise, e.g. 2)")
        return ((bottom_width + side_slope * depth) * depth,
                bottom_width + 2.0 * depth * math.sqrt(1.0 + side_slope ** 2),
                bottom_width + 2.0 * side_slope * depth)
    if diameter is None:
        raise InputError("a circular pipe needs diameter", field="diameter", fix="give the pipe inside diameter")
    if depth >= diameter:
        raise RangeError("depth must be below the pipe diameter for partly full (open-channel) flow",
                         field="depth", fix="for a full pipe use fluids.pipe_pressure_drop")
    theta = 2.0 * math.acos(1.0 - 2.0 * depth / diameter)          # wetted angle
    return (diameter ** 2 / 8.0 * (theta - math.sin(theta)), diameter * theta / 2.0,
            diameter * math.sin(theta / 2.0))


@calculator(
    id="manning_open_channel",
    title="Open-channel uniform flow (Manning): velocity, flow, Froude number",
    description="Normal (uniform) flow in a rectangular or trapezoidal channel or a partly full circular pipe "
                "(gutters, drains, culverts, ditches): area, wetted perimeter, hydraulic radius, velocity, flow rate, "
                "Froude number and regime from the depth, bed slope and Manning roughness n.",
    inputs=[Input("shape", description="channel cross-section",
                  choices={"rectangular": "bottom_width", "trapezoidal": "bottom_width + side_slope",
                           "circular": "partly full pipe: diameter"}),
            Input("depth", "m", "flow depth y", gt=0),
            Input("slope", "1", "bed slope S0 (drop per length, e.g. 0.001 = 1 m per km)", gt=0, max=0.5),
            Input("manning_n", "1", "Manning roughness n as tabulated for SI use (the number used in V = (1/n) "
                  "R^(2/3) S^(1/2) with R in m; take it from a handbook for your lining)", gt=0.005, max=0.3,
                  range_note="tabulated Manning n values lie between ~0.009 (very smooth) and ~0.2 (dense brush)"),
            Input("bottom_width", "m", "bottom width b (rectangular/trapezoidal)", optional=True, gt=0),
            Input("side_slope", "1", "trapezoid side slope z = horizontal : vertical", optional=True, min=0, max=20),
            Input("diameter", "m", "pipe diameter (circular)", optional=True, gt=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("area", "m^2", "flow area A"), Output("wetted_perimeter", "m", "wetted perimeter P"),
             Output("hydraulic_radius", "m", "R_h = A / P"), Output("velocity", "m/s", "mean velocity"),
             Output("flow_rate", "m^3/s", "flow rate Q"), Output("froude", "1", "Froude number V/sqrt(g A/T)"),
             Output("regime", "text", "subcritical / critical / supercritical")],
    formula=["V = (1/n) R_h^(2/3) S0^(1/2)   [SI]", "Q = V A", "Fr = V / sqrt(g A / T), T = top width",
             "rectangle: A = b y, P = b + 2y", "trapezoid: A = (b + z y) y, P = b + 2 y sqrt(1 + z^2)",
             "circle: theta = 2 acos(1 - 2y/D), A = D^2 (theta - sin theta)/8, P = D theta/2"],
    assumptions=["steady uniform (normal) flow, fully rough turbulent", "small slope (S0 < ~0.1)",
                 "n is constant over the wetted perimeter"],
    citations=[MANNING],
    confidence="high",
    accuracy="Manning n is empirical; flow-rate uncertainty follows n (often +/-15-30%)",
    tags=["manning", "open channel", "gutter", "ditch", "culvert", "drain", "sewer", "channel flow", "froude",
          "partially full pipe", "stormwater"],
    golden=[
        Golden({"shape": "rectangular", "depth": "1 m", "slope": 0.001, "manning_n": 0.015, "bottom_width": "2 m"},
               {"hydraulic_radius": 0.5, "velocity": 1.32807340, "flow_rate": 2.65614679, "froude": 0.42409362,
                "regime": "subcritical"}, rel_tol=1e-8, kind="hand",
               source="hand: A = 2, P = 4, R = 0.5; V = (1/0.015)*0.5^(2/3)*0.001^0.5 = 1.328073 m/s; Q = 2.656147 "
                      "m^3/s; Fr = 1.328073/sqrt(9.80665*1) = 0.424094"),
        Golden({"shape": "trapezoidal", "depth": "1.2 m", "slope": 0.0005, "manning_n": 0.025,
                "bottom_width": "3 m", "side_slope": 2},
               {"area": 6.48, "wetted_perimeter": 8.36656315, "flow_rate": 4.88808341}, rel_tol=1e-8, kind="hand",
               source="hand: A = (3 + 2*1.2)*1.2 = 6.48; P = 3 + 2*1.2*sqrt(5) = 8.366563; R = 0.774512; V = "
                      "(1/0.025)*0.774512^(2/3)*sqrt(0.0005) = 0.754334; Q = 4.888083 m^3/s"),
        Golden({"shape": "circular", "depth": "0.5 m", "slope": 0.002, "manning_n": 0.013, "diameter": "1 m"},
               {"area": 0.392699082, "hydraulic_radius": 0.25, "flow_rate": 0.536115303}, rel_tol=1e-8, kind="hand",
               source="hand: half-full 1 m pipe: A = pi/8 = 0.392699, P = pi/2, R = 0.25; V = (1/0.013)*0.25^(2/3)*"
                      "sqrt(0.002) = 1.365206; Q = 0.536115 m^3/s"),
        Golden({"shape": "circular", "depth": "1.2 m", "slope": 0.002, "manning_n": 0.013, "diameter": "1 m"},
               raises="RangeError", kind="hand", source="depth above the pipe diameter -> refused"),
    ],
)
def manning_open_channel(shape, depth, slope, manning_n, bottom_width, side_slope, diameter, g):
    a, p, t = _section(shape, depth, bottom_width, side_slope, diameter)
    r = a / p
    v = r ** (2.0 / 3.0) * math.sqrt(slope) / manning_n
    fr = v / math.sqrt(g * a / t)
    if abs(fr - 1.0) < 0.02:
        reg = "critical (Fr ~ 1: unstable, wavy surface)"
    else:
        reg = "subcritical" if fr < 1.0 else "supercritical"
    warns = ["slope above 0.1: Manning's small-slope assumption is stretched"] if slope > 0.1 else []
    return {"area": a, "wetted_perimeter": p, "hydraulic_radius": r, "velocity": v, "flow_rate": v * a,
            "froude": fr, "regime": reg, "_warnings": warns}


@calculator(
    id="critical_depth_rectangular",
    title="Critical depth, critical velocity and minimum specific energy (rectangular channel)",
    description="Critical depth y_c of a rectangular channel carrying flow Q over width b (where Fr = 1 and the "
                "specific energy is minimum); with an actual depth, the Froude number and regime are also given.",
    inputs=[Input("flow_rate", "m^3/s", "flow rate Q", gt=0),
            Input("width", "m", "channel width b", gt=0),
            Input("depth", "m", "actual flow depth (optional, for Froude number and regime)", optional=True, gt=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("critical_depth", "m", "critical depth y_c"), Output("critical_velocity", "m/s", "V_c"),
             Output("minimum_specific_energy", "m", "E_min = 1.5 y_c"),
             Output("froude", "1", "Froude number at the given depth (1 if no depth given)"),
             Output("regime", "text", "subcritical / supercritical / critical")],
    formula=["q = Q / b", "y_c = (q^2 / g)^(1/3)", "V_c = sqrt(g y_c)", "E_min = 3 y_c / 2",
             "Fr = (q / y) / sqrt(g y)"],
    assumptions=["rectangular channel, uniform velocity across the section", "hydrostatic pressure (gradually "
                 "varied flow)"],
    citations=[CRITICAL],
    confidence="high",
    tags=["critical depth", "open channel", "froude", "specific energy", "hydraulic jump", "flume", "channel"],
    golden=[
        Golden({"flow_rate": "2 m^3/s", "width": "1.5 m"},
               {"critical_depth": 0.56595982, "critical_velocity": 2.35587985, "minimum_specific_energy": 0.84893973},
               rel_tol=1e-8, kind="hand",
               source="hand: q = 2/1.5 = 1.333333; y_c = (1.333333^2/9.80665)^(1/3) = 0.565960 m; V_c = sqrt(9.80665*"
                      "0.565960) = 2.355880 m/s; E = 1.5*0.565960 = 0.848940 m"),
        Golden({"flow_rate": "2 m^3/s", "width": "1.5 m", "depth": "0.3 m"},
               {"froude": 2.59117364, "regime": "supercritical"}, rel_tol=1e-8, kind="hand",
               source="hand: V = 1.333333/0.3 = 4.444444 m/s; Fr = 4.444444/sqrt(9.80665*0.3) = 4.444444/1.715224 = "
                      "2.591174 > 1"),
    ],
)
def critical_depth_rectangular(flow_rate, width, depth, g):
    q = flow_rate / width
    yc = (q * q / g) ** (1.0 / 3.0)
    if depth is None:
        fr, reg = 1.0, "critical (no depth given)"
    else:
        fr = (q / depth) / math.sqrt(g * depth)
        reg = "critical" if abs(fr - 1.0) < 0.02 else ("subcritical" if fr < 1.0 else "supercritical")
    return {"critical_depth": yc, "critical_velocity": math.sqrt(g * yc), "minimum_specific_energy": 1.5 * yc,
            "froude": fr, "regime": reg}
