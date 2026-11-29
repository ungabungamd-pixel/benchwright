"""More steady conduction: multilayer cylinders, critical insulation radius, conduction shape factors, contact and
interface (TIM) resistance, and internal heat generation."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from ._helpers import CENGEL5, C_FOURIER, INC7
from .conduction import C_CYL

C_COMPOSITE_CYL = cite(INC7, "Sec. 3.3.1, Eqs. 3.30-3.32 (composite cylindrical wall)")


# =================================================================================================
@calculator(
    id="composite_cylinder",
    title="Multilayer pipe / insulated tube with inner and outer convection: heat loss, temperatures",
    description="Series radial thermal circuit of concentric cylindrical layers (pipe wall + insulation + jacket) "
                "with optional inner and outer convection. The radii list has one more entry than the "
                "conductivity list (inner radius of the first layer, then each outer radius).",
    inputs=[Input("radii", "m", "radii from the inner surface outward: r0 < r1 < ... (n+1 values for n layers)",
                  many=True, min_items=2, max_items=51, gt=0),
            Input("conductivities", "W/(m*K)", "layer conductivities, inside to outside (n values)", many=True,
                  min_items=1, max_items=50, gt=0, max=5000),
            Input("length", "m", "pipe length", gt=0),
            Input("t_inside", "K", "inside fluid temperature (or inner surface temperature if h_inside omitted)"),
            Input("t_outside", "K", "outside fluid temperature (or outer surface temperature if h_outside "
                                    "omitted)"),
            Input("h_inside", "W/(m^2*K)", "inside convection coefficient", optional=True, gt=0),
            Input("h_outside", "W/(m^2*K)", "outside convection coefficient", optional=True, gt=0)],
    outputs=[Output("r_total", "K/W", "total thermal resistance"),
             Output("q", "W", "heat rate from inside to outside"),
             Output("q_per_length", "W/m", "heat rate per unit length"),
             Output("temperatures", "K", "temperatures at the inner surface, each interface and the outer surface",
                    many=True)],
    formula=["R_conv,i = 1/(h_i 2 pi r0 L)", "R_j = ln(r_j/r_(j-1)) / (2 pi k_j L)", "R_conv,o = 1/(h_o 2 pi r_n L)",
             "q = (T_inside - T_outside) / sum(R)"],
    assumptions=["steady state", "one-dimensional radial conduction", "constant k per layer",
                 "perfect contact between layers", "long cylinder (no end losses)"],
    citations=[C_COMPOSITE_CYL, C_CYL],
    constraints=[Constraint("len(radii) == len(conductivities) + 1",
                            lambda v: len(v["radii"]) == len(v["conductivities"]) + 1,
                            fix="give n+1 radii (inner radius, then the outer radius of every layer) for n layers"),
                 Constraint("radii strictly increasing",
                            lambda v: all(b > a for a, b in zip(v["radii"], v["radii"][1:])),
                            fix="list radii from the inside outward, each larger than the previous")],
    confidence="high",
    tags=["pipe insulation", "insulated pipe", "steam pipe", "composite cylinder", "tube", "radial", "heat loss",
          "multilayer"],
    golden=[
        Golden({"radii": ["2.5 cm", "2.75 cm", "5.75 cm"], "conductivities": ["80 W/(m*K)", "0.05 W/(m*K)"],
                "length": "1 m", "t_inside": "320 degC", "t_outside": "5 degC", "h_inside": "60 W/(m^2*K)",
                "h_outside": "18 W/(m^2*K)"},
               {"r_total": 2.61, "q": 121.0}, rel_tol=5e-3,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss through an Insulated Steam Pipe' (cast iron "
                      "k = 80, Di = 5 cm, Do = 5.5 cm, 3 cm glass wool k = 0.05, h1 = 60, h2 = 18, 320 / 5 degC): "
                      "R_total = 2.61 degC/W, Q = 121 W per m", kind="published"),
        Golden({"radii": ["10 mm", "20 mm"], "conductivities": ["1 W/(m*K)"], "length": "2 m",
                "t_inside": "400 K", "t_outside": "300 K"},
               {"r_total": 0.05515890, "q": 1812.9440, "temperatures": [400.0, 300.0]}, rel_tol=1e-6,
               source="hand: R = ln(2)/(2*pi*1*2) = 0.693147/12.566371 = 0.0551589 K/W; q = 100/0.0551589 = "
                      "1812.944 W", kind="hand"),
    ],
)
def composite_cylinder(radii, conductivities, length, t_inside, t_outside, h_inside, h_outside):
    rs_layer = [math.log(radii[j + 1] / radii[j]) / (2.0 * math.pi * k * length)
                for j, k in enumerate(conductivities)]
    r_in = 1.0 / (h_inside * 2.0 * math.pi * radii[0] * length) if h_inside is not None else 0.0
    r_out = 1.0 / (h_outside * 2.0 * math.pi * radii[-1] * length) if h_outside is not None else 0.0
    r_total = r_in + sum(rs_layer) + r_out
    q = (t_inside - t_outside) / r_total
    t = t_inside - q * r_in
    temps = [t]
    for r in rs_layer:
        t -= q * r
        temps.append(t)
    return {"r_total": r_total, "q": q, "q_per_length": q / length, "temperatures": temps}


# =================================================================================================
@calculator(
    id="critical_insulation_radius",
    title="Critical radius of insulation for a cylinder (wire, pipe) or sphere",
    description="Outer insulation radius at which heat loss is maximal: adding insulation below this radius "
                "INCREASES heat loss (thin wires), above it insulation reduces loss.",
    inputs=[Input("k_insulation", "W/(m*K)", "thermal conductivity of the insulation", gt=0, max=100),
            Input("h", "W/(m^2*K)", "outer-surface convection coefficient", gt=0),
            Input("geometry", description="body shape", choices={"cylinder": "long cylinder (wire, pipe)",
                                                                 "sphere": "sphere"}, default="cylinder",
                  default_note="wires and pipes are the common case")],
    outputs=[Output("r_critical", "m", "critical insulation radius (k/h for a cylinder, 2k/h for a sphere)")],
    formula=["cylinder: r_cr = k / h", "sphere: r_cr = 2 k / h"],
    assumptions=["steady state", "constant h independent of the outer radius",
                 "no radiation (or radiation folded into h)"],
    citations=[cite(INC7, "Sec. 3.3.1, Example 3.5 (critical insulation radius r_cr = k/h)"),
               cite(CENGEL5, "Sec. 3-7 (critical radius of insulation: cylinder k/h, sphere 2k/h)")],
    confidence="high",
    tags=["critical radius", "insulation", "wire insulation", "cable", "pipe", "maximum heat loss"],
    golden=[
        Golden({"k_insulation": "0.15 W/(m*K)", "h": "12 W/(m^2*K)"}, {"r_critical": "12.5 mm"}, rel_tol=1e-9,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss from an Insulated Electric Wire' (plastic cover "
                      "k = 0.15, h = 12): r_cr = k/h = 0.15/12 = 0.0125 m = 12.5 mm", kind="published"),
        Golden({"k_insulation": "0.05 W/(m*K)", "h": "10 W/(m^2*K)", "geometry": "sphere"}, {"r_critical": 0.01},
               rel_tol=1e-9, source="hand: r_cr = 2k/h = 2*0.05/10 = 0.01 m", kind="hand"),
    ],
)
def critical_insulation_radius(k_insulation, h, geometry):
    return {"r_critical": (k_insulation if geometry == "cylinder" else 2.0 * k_insulation) / h}


# =================================================================================================
_SHAPES = {
    "sphere_buried": "isothermal sphere (diameter d) buried at depth z (centre) in a semi-infinite medium; "
                     "S = 2 pi d / (1 - d/(4 z)), z > d/2",
    "sphere_infinite_medium": "isothermal sphere (diameter d) in an infinite medium; S = 2 pi d",
    "horizontal_cylinder_buried": "horizontal isothermal cylinder (diameter d, length L) buried with centre at "
                                  "depth z; S = 2 pi L / acosh(2 z / d), L >> d",
    "vertical_cylinder_buried": "vertical cylinder (diameter d, length L) in a semi-infinite medium, top flush "
                                "with the surface; S = 2 pi L / ln(4 L / d), L >> d",
    "two_parallel_cylinders": "two parallel cylinders (diameters d, d2, centre distance w, length L) in an "
                              "infinite medium; S = 2 pi L / acosh((4 w^2 - d^2 - d2^2)/(2 d d2))",
    "cylinder_between_parallel_planes": "cylinder (diameter d, length L) midway between two parallel isothermal "
                                        "planes at distance z each; S = 2 pi L / ln(8 z/(pi d)), z >> d/2",
    "cylinder_in_square_bar": "cylinder (diameter d) centred in a square solid of side w, length L; "
                              "S = 2 pi L / ln(1.08 w / d), w > d",
    "eccentric_cylinders": "cylinder of diameter d inside a cylinder of diameter d2 (> d), axes offset by z, "
                           "length L; S = 2 pi L / acosh((d2^2 + d^2 - 4 z^2)/(2 d2 d))",
    "wall_edge": "edge of two adjoining walls of thickness w, edge length L; S = 0.54 L, L > w/5",
    "wall_corner": "corner of three walls of thickness w; S = 0.15 w",
    "disk_on_semi_infinite": "isothermal disk of diameter d on the surface of a semi-infinite medium; S = 2 d",
    "square_channel": "square channel of length L, inner side w, outer side w2; S = 2 pi L/(0.785 ln(w2/w)) for "
                      "w2/w < 1.41, S = 2 pi L/(0.93 ln(w2/w) - 0.0502) for w2/w > 1.41",
}


def _need(case, **vals):
    miss = [k for k, v in vals.items() if v is None]
    if miss:
        raise InputError(f"case {case!r} needs {', '.join(miss)}", fix=_SHAPES[case], field=miss[0])


@calculator(
    id="conduction_shape_factor",
    title="Conduction shape factor S for buried pipes, spheres, edges, corners (q = S k dT)",
    description="2-D/3-D steady conduction between two isothermal surfaces using tabulated shape factors: buried "
                "pipes and spheres, cylinders in square bars, eccentric or parallel cylinders, wall edges and "
                "corners, disks, square channels. q = S k (T1 - T2).",
    inputs=[Input("case", description="geometry case", choices=_SHAPES),
            Input("k", "W/(m*K)", "conductivity of the medium between the surfaces", gt=0, max=5000),
            Input("delta_t", "delta_K", "temperature difference between the two isothermal surfaces", min=0),
            Input("d", "m", "diameter of the (first) cylinder / sphere / disk", optional=True, gt=0),
            Input("d2", "m", "second diameter (two_parallel_cylinders; eccentric_cylinders: outer)", optional=True,
                  gt=0),
            Input("z", "m", "depth to the centre / distance to each plane / axis offset (see case)", optional=True,
                  min=0),
            Input("length", "m", "length L of cylinders, wall edge length, channel length", optional=True, gt=0),
            Input("w", "m", "square side, centre distance, wall thickness or channel inner side (see case)",
                  optional=True, gt=0),
            Input("w2", "m", "outer side of a square channel", optional=True, gt=0)],
    outputs=[Output("shape_factor", "m", "conduction shape factor S"),
             Output("q", "W", "heat rate q = S k dT"),
             Output("r_th", "K/W", "thermal resistance 1/(S k)")],
    formula=["q = S * k * (T1 - T2)", "S from the selected case (see 'case' choices)"],
    assumptions=["steady state", "constant k", "both surfaces isothermal",
                 "medium extends as idealized in the case (semi-infinite / infinite)"],
    citations=[cite(INC7, "Sec. 4.3, Eq. 4.27 and Table 4.1 (conduction shape factors, cases 1-11)"),
               cite(CENGEL5, "Sec. 3-8, Table 3-7 (conduction shape factors)")],
    confidence="medium",
    accuracy="exact for the idealized geometries; table entries transcribed (not re-read from the print)",
    tags=["shape factor", "buried pipe", "underground", "2d conduction", "edge", "corner", "eccentric",
          "square bar", "sphere buried", "soil"],
    golden=[
        Golden({"case": "horizontal_cylinder_buried", "k": "0.9 W/(m*K)", "delta_t": "70 K", "d": "10 cm",
                "z": "50 cm", "length": "30 m"},
               {"shape_factor": 62.9, "q": 3963.0}, rel_tol=2e-3,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss from Buried Steam Pipes' (30 m, D = 10 cm, "
                      "z = 50 cm, 80 / 10 degC, k = 0.9): S = 62.9 m, Q = 3963 W (book uses ln(4z/D), within "
                      "0.1 % of acosh(2z/D))", kind="published"),
        Golden({"case": "cylinder_in_square_bar", "k": "1 W/(m*K)", "delta_t": "50 K", "d": "0.1 m", "w": "0.2 m",
                "length": "1 m"}, {"shape_factor": 8.1588342, "q": 407.94171}, rel_tol=1e-6,
               source="hand: S = 2*pi*1/ln(1.08*0.2/0.1) = 6.2831853/0.7701082 = 8.1588342 m; q = 8.1588342*1*50 = "
                      "407.94171 W", kind="hand"),
        Golden({"case": "two_parallel_cylinders", "k": "1 W/(m*K)", "delta_t": "1 K", "d": "5 cm", "d2": "5 cm",
                "w": "30 cm", "length": "5 m"}, {"shape_factor": 6.3392529}, rel_tol=1e-6,
               source="hand: acosh((4*0.09 - 0.0025 - 0.0025)/(2*0.05*0.05)) = acosh(71) = 4.9558; "
                      "S = 2*pi*5/4.9558 = 6.3392529 m", kind="hand"),
        Golden({"case": "sphere_buried", "k": "1 W/(m*K)", "delta_t": "1 K", "d": "0.5 m", "z": "2 m"},
               {"shape_factor": 3.3510322}, rel_tol=1e-6,
               source="hand: S = 2*pi*0.5/(1 - 0.5/8) = 3.1415927/0.9375 = 3.3510322 m", kind="hand"),
        Golden({"case": "disk_on_semi_infinite", "k": "2 W/(m*K)", "delta_t": "10 K", "d": "0.3 m"},
               {"shape_factor": 0.6, "q": 12.0}, rel_tol=1e-9,
               source="hand: S = 2*0.3 = 0.6 m; q = 0.6*2*10 = 12 W", kind="hand"),
        Golden({"case": "horizontal_cylinder_buried", "k": "1 W/(m*K)", "delta_t": "1 K", "d": "0.1 m"},
               raises="InputError", source="missing z and length for the buried cylinder -> refused", kind="hand"),
    ],
)
def conduction_shape_factor(case, k, delta_t, d, d2, z, length, w, w2):
    tp = 2.0 * math.pi
    if case == "sphere_buried":
        _need(case, d=d, z=z)
        if not z > d / 2:
            raise RangeError(f"z = {z:g} m must exceed d/2 = {d / 2:g} m (sphere must be below the surface)",
                             fix="z is the depth of the sphere centre")
        s = tp * d / (1.0 - d / (4.0 * z))
    elif case == "sphere_infinite_medium":
        _need(case, d=d)
        s = tp * d
    elif case == "horizontal_cylinder_buried":
        _need(case, d=d, z=z, length=length)
        if not z > d / 2:
            raise RangeError(f"z = {z:g} m must exceed d/2 = {d / 2:g} m", fix="z is the depth of the pipe centre")
        s = tp * length / math.acosh(2.0 * z / d)
    elif case == "vertical_cylinder_buried":
        _need(case, d=d, length=length)
        if length < 2 * d:
            raise RangeError("vertical_cylinder_buried assumes L >> d", fix="use L of at least several diameters")
        s = tp * length / math.log(4.0 * length / d)
    elif case == "two_parallel_cylinders":
        _need(case, d=d, d2=d2, w=w, length=length)
        arg = (4.0 * w * w - d * d - d2 * d2) / (2.0 * d * d2)
        if not arg > 1.0:
            raise RangeError("cylinders overlap: centre distance w must exceed (d + d2)/2",
                             fix="w is the centre-to-centre distance")
        s = tp * length / math.acosh(arg)
    elif case == "cylinder_between_parallel_planes":
        _need(case, d=d, z=z, length=length)
        if not 8.0 * z / (math.pi * d) > 1.0:
            raise RangeError("needs z >> d/2", fix="z is the distance from the cylinder axis to each plane")
        s = tp * length / math.log(8.0 * z / (math.pi * d))
    elif case == "cylinder_in_square_bar":
        _need(case, d=d, w=w, length=length)
        if not w > d:
            raise RangeError("the square side w must exceed the cylinder diameter d", fix="w is the bar side")
        s = tp * length / math.log(1.08 * w / d)
    elif case == "eccentric_cylinders":
        _need(case, d=d, d2=d2, z=z, length=length)
        if not d2 > d or not z < (d2 - d) / 2:
            raise RangeError("needs d2 > d and offset z < (d2 - d)/2 (inner cylinder inside the outer)",
                             fix="d is the inner, d2 the outer diameter; z the axis offset")
        s = tp * length / math.acosh((d2 * d2 + d * d - 4.0 * z * z) / (2.0 * d2 * d))
    elif case == "wall_edge":
        _need(case, length=length, w=w)
        if length <= w / 5:
            raise RangeError("wall_edge needs edge length L > w/5", fix="L is the edge length, w the wall thickness")
        s = 0.54 * length
    elif case == "wall_corner":
        _need(case, w=w)
        s = 0.15 * w
    elif case == "disk_on_semi_infinite":
        _need(case, d=d)
        s = 2.0 * d
    else:  # square_channel
        _need(case, length=length, w=w, w2=w2)
        ratio = w2 / w
        if not ratio > 1.0:
            raise RangeError("outer side w2 must exceed inner side w", fix="w is the inner, w2 the outer side")
        s = tp * length / (0.785 * math.log(ratio)) if ratio < 1.41 else \
            tp * length / (0.93 * math.log(ratio) - 0.0502)
    return {"shape_factor": s, "q": s * k * delta_t, "r_th": 1.0 / (s * k)}


# =================================================================================================
@calculator(
    id="contact_resistance",
    title="Thermal contact resistance of an interface (tabulated area-specific R_tc ranges)",
    description="Contact resistance of a joint from table thermal.contact_resistance (metal/metal in vacuum, "
                "aluminum with interstitial fluids, chip/epoxy, solder, grease, indium foil), divided by the "
                "contact area. Optional heat rate gives the temperature drop across the joint.",
    inputs=[Input("interface", description="interface type (row of thermal.contact_resistance)",
                  table="thermal.contact_resistance"),
            Input("area", "m^2", "apparent contact area", gt=0),
            Input("q", "W", "heat rate through the joint (for the temperature drop)", optional=True, min=0)],
    outputs=[Output("r_min", "K/W", "contact resistance, low end of the tabulated range"),
             Output("r_max", "K/W", "contact resistance, high end of the tabulated range"),
             Output("delta_t_min", "delta_K", "temperature drop at r_min (0 if q not given)"),
             Output("delta_t_max", "delta_K", "temperature drop at r_max (0 if q not given)")],
    formula=["R_tc = R_tc'' / A_contact", "dT = q * R_tc"],
    assumptions=["conditions (pressure, roughness, filler) as described in the table row",
                 "uniform contact over the apparent area"],
    citations=[cite(INC7, "Sec. 3.1.4, Eq. 3.20 (R_t,c = R_t,c'' / A); Tables 3.1 and 3.2")],
    confidence="medium",
    accuracy="order of magnitude: contact resistance varies several-fold with pressure, flatness and finish",
    tags=["contact resistance", "interface", "joint", "thermal grease", "indium", "solder", "epoxy", "TIM",
          "heat sink mounting"],
    golden=[
        Golden({"interface": "aluminum_air_filled", "area": "1 cm^2", "q": "2 W"},
               {"r_min": 2.75, "r_max": 2.75, "delta_t_max": 5.5}, rel_tol=1e-9,
               source="hand: R''(Al, air gap) = 2.75e-4 m^2*K/W (Incropera 7e Table 3.1(b)); R = 2.75e-4/1e-4 = "
                      "2.75 K/W; dT = 2*2.75 = 5.5 K", kind="hand"),
        Golden({"interface": "copper_vacuum_100kpa", "area": "4 cm^2"},
               {"r_min": 0.25, "r_max": 2.5, "delta_t_min": 0.0}, rel_tol=1e-9,
               source="hand: R''(Cu, vacuum, 100 kN/m^2) = 1e-4 .. 10e-4 m^2*K/W (Incropera 7e Table 3.1(a)); "
                      "R = 1e-4/4e-4 = 0.25 K/W .. 10e-4/4e-4 = 2.5 K/W", kind="hand"),
    ],
)
def contact_resistance(interface, area, q):
    row = get_table("thermal.contact_resistance").lookup({"interface": interface}, None, ["r_min", "r_max"])
    lo, hi = row["values"]["r_min"]["value"] / area, row["values"]["r_max"]["value"] / area
    qq = q or 0.0
    w = [] if q is not None else ["q not given: temperature drops reported as 0"]
    if row["confidence"] == "low":
        w.append("this interface row is LOW confidence (approximate tabulated value)")
    return {"r_min": lo, "r_max": hi, "delta_t_min": qq * lo, "delta_t_max": qq * hi, "_warnings": w}


# =================================================================================================
@calculator(
    id="thermal_interface_resistance",
    title="Thermal interface material (TIM, thermal pad, grease) resistance from bond line thickness",
    description="Resistance of a thermal interface layer: bulk term BLT/(k A) plus optional area-specific contact "
                "resistances at its two faces. Thermal pads, grease, gap fillers, phase-change materials.",
    inputs=[Input("k_tim", "W/(m*K)", "bulk thermal conductivity of the TIM (data sheet)", gt=0, max=100),
            Input("bond_line_thickness", "m", "bond line thickness (compressed pad or grease layer)", gt=0,
                  max="10 mm"),
            Input("area", "m^2", "interface area", gt=0),
            Input("r_contact_each", "m^2*K/W", "area-specific contact resistance at EACH face of the TIM (data "
                                              "sheet or measurement; default 0)", default=0.0,
                  default_note="0 = bulk resistance only (optimistic)", min=0),
            Input("q", "W", "heat rate through the interface (for the temperature drop)", optional=True, min=0)],
    outputs=[Output("r_bulk", "K/W", "bulk resistance BLT/(k A)"),
             Output("r_total", "K/W", "bulk + 2 contact resistances"),
             Output("r_specific", "m^2*K/W", "area-specific total resistance R_total * A"),
             Output("delta_t", "delta_K", "temperature drop q * R_total (0 if q not given)")],
    formula=["R_bulk = BLT / (k_TIM * A)", "R_total = R_bulk + 2 R_c'' / A", "dT = q R_total"],
    assumptions=["one-dimensional conduction through the layer", "uniform bond line", "constant k"],
    citations=[C_FOURIER, cite(INC7, "Sec. 3.1.4 (contact resistance R_t,c'' added in series, Eq. 3.20)")],
    confidence="high",
    tags=["TIM", "thermal pad", "thermal paste", "grease", "gap filler", "bond line", "interface", "heat sink"],
    golden=[
        Golden({"k_tim": "3 W/(m*K)", "bond_line_thickness": "50 um", "area": "1 cm^2", "q": "10 W"},
               {"r_bulk": 0.1666667, "r_total": 0.1666667, "delta_t": 1.666667}, rel_tol=1e-6,
               source="hand: R = 50e-6/(3*1e-4) = 0.1666667 K/W; dT = 10*0.1666667 = 1.666667 K", kind="hand"),
        Golden({"k_tim": "3 W/(m*K)", "bond_line_thickness": "50 um", "area": "1 cm^2",
                "r_contact_each": "0.1e-4 m^2*K/W"},
               {"r_total": 0.3666667, "r_specific": 0.3666667e-4}, rel_tol=1e-6,
               source="hand: R = 0.1666667 + 2*0.1e-4/1e-4 = 0.1666667 + 0.2 = 0.3666667 K/W; R'' = R*A = "
                      "0.3666667e-4 m^2*K/W", kind="hand"),
    ],
)
def thermal_interface_resistance(k_tim, bond_line_thickness, area, r_contact_each, q):
    rb = bond_line_thickness / (k_tim * area)
    rt = rb + 2.0 * r_contact_each / area
    return {"r_bulk": rb, "r_total": rt, "r_specific": rt * area, "delta_t": (q or 0.0) * rt}


# =================================================================================================
def _surface_spec_ok(v):
    ts_given = v["t_surface"] is not None
    conv_given = v["h"] is not None and v["t_fluid"] is not None
    partial = (v["h"] is None) != (v["t_fluid"] is None)
    return (ts_given != conv_given) and not partial


@calculator(
    id="heat_generation_max_temperature",
    title="Maximum temperature in a wall, rod or sphere with uniform internal heat generation",
    description="Centre (maximum) temperature of a solid with uniform volumetric heat generation (resistive "
                "heating of a busbar or coil, battery cell, curing, nuclear fuel): symmetric plane wall, long "
                "solid cylinder or solid sphere, with a known surface temperature or convection to a fluid.",
    inputs=[Input("geometry", description="solid shape", choices={
                "plane_wall": "plane wall of thickness 2L cooled on both faces (or thickness L with one face "
                              "insulated); dimension = L",
                "cylinder": "long solid cylinder; dimension = radius r0",
                "sphere": "solid sphere; dimension = radius r0"}),
            Input("q_gen", "W/m^3", "volumetric heat generation rate (power / volume)", gt=0),
            Input("dimension", "m", "half-thickness L (plane wall) or outer radius r0 (cylinder, sphere)", gt=0),
            Input("k", "W/(m*K)", "thermal conductivity of the solid", gt=0, max=5000),
            Input("t_surface", "K", "surface temperature (omit and give h + t_fluid instead)", optional=True),
            Input("h", "W/(m^2*K)", "surface convection coefficient (with t_fluid)", optional=True, gt=0),
            Input("t_fluid", "K", "fluid temperature (with h)", optional=True)],
    outputs=[Output("t_max", "K", "maximum (centre-plane / centreline / centre) temperature"),
             Output("t_surface_out", "K", "surface temperature (given or from the energy balance)"),
             Output("heat_flux_surface", "W/m^2", "surface heat flux q_gen*L, q_gen*r0/2 or q_gen*r0/3")],
    formula=["plane wall: T_max = T_s + q L^2/(2k); T_s = T_inf + q L / h",
             "cylinder: T_max = T_s + q r0^2/(4k); T_s = T_inf + q r0/(2h)",
             "sphere: T_max = T_s + q r0^2/(6k); T_s = T_inf + q r0/(3h)"],
    assumptions=["steady state", "uniform heat generation", "constant k",
                 "one-dimensional (thin wall, long cylinder, sphere)", "uniform surface temperature / h"],
    citations=[cite(INC7, "Sec. 3.5.1 (plane wall, Eqs. 3.42-3.46), Sec. 3.5.2 (radial systems, Eqs. 3.58-3.60); "
                          "Appendix C (sphere); Example 3.7")],
    constraints=[Constraint("give t_surface, or h and t_fluid", _surface_spec_ok,
                            fix="give EITHER t_surface OR both h and t_fluid")],
    confidence="high",
    tags=["heat generation", "joule heating", "resistive heating", "coil", "busbar", "battery cell",
          "centre temperature", "maximum temperature", "internal heat source"],
    golden=[
        Golden({"geometry": "plane_wall", "q_gen": "1.5e6 W/m^3", "dimension": "50 mm", "k": "75 W/(m*K)",
                "t_surface": "115 degC"}, {"t_max": "140 degC", "heat_flux_surface": 75000.0}, rel_tol=1e-6,
               source="Incropera 7e Example 3.7 (wall A, q = 1.5e6 W/m^3, k = 75, L = 50 mm, insulated inner face, "
                      "T1 = 115 degC): T0 = 140 degC; q'' = q L = 75000 W/m^2", kind="published"),
        Golden({"geometry": "cylinder", "q_gen": "5e7 W/m^3", "dimension": "1 mm", "k": "20 W/(m*K)",
                "h": "1000 W/(m^2*K)", "t_fluid": "300 K"},
               {"t_surface_out": 325.0, "t_max": 325.625, "heat_flux_surface": 25000.0}, rel_tol=1e-9,
               source="hand: Ts = 300 + 5e7*1e-3/(2*1000) = 325 K; Tmax = 325 + 5e7*1e-6/(4*20) = 325.625 K; "
                      "q'' = 5e7*1e-3/2 = 25000 W/m^2", kind="hand"),
        Golden({"geometry": "sphere", "q_gen": "1e6 W/m^3", "dimension": "5 cm", "k": "0.5 W/(m*K)",
                "t_surface": "320 K"}, {"t_max": 1153.33333}, rel_tol=1e-6,
               source="hand: Tmax = 320 + 1e6*0.05^2/(6*0.5) = 320 + 833.33333 = 1153.33333 K", kind="hand"),
        Golden({"geometry": "sphere", "q_gen": "1e6 W/m^3", "dimension": "5 cm", "k": "0.5 W/(m*K)",
                "t_surface": "320 K", "h": "10 W/(m^2*K)"}, raises="InputError",
               source="t_surface together with h is ambiguous -> refused", kind="hand"),
    ],
)
def heat_generation_max_temperature(geometry, q_gen, dimension, k, t_surface, h, t_fluid):
    n = {"plane_wall": 1.0, "cylinder": 2.0, "sphere": 3.0}[geometry]
    flux = q_gen * dimension / n
    ts = t_surface if t_surface is not None else t_fluid + flux / h
    return {"t_max": ts + q_gen * dimension ** 2 / (2.0 * n * k), "t_surface_out": ts, "heat_flux_surface": flux}
