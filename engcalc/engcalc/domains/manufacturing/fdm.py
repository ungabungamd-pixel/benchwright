"""3D printing (FDM/FFF): extrusion flow and speed, wall thickness, filament length/mass, printed-part mass and
cost, dimensional calibration, polygon hole compensation and extruder calibration."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from ._refs import MATHWORLD_POLYGON, MONTGOMERY_RUNGER6, SLIC3R, groover

ORCA_INFILL = cite("OrcaSlicer wiki, Strength settings - Infill (web page), accessed 2026",
                   "sparse infill density 'is usually calculated as a percentage of the total infill volume, not the "
                   "total print volume'; not all patterns interpret density the same way",
                   url="https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill")
SLIC3R_SETTINGS = cite("Slic3r Manual, Print settings (web page), accessed 2026",
                       "fill density from 0 % to 100 %", url="https://manual.slic3r.org/expert-mode/print-settings")
MARLIN_M92 = cite("MarlinFirmware, G-code M92 - Set Axis Steps-per-unit (documentation page), accessed 2026",
                  "steps-per-unit = how many steps are done for each unit of movement (E = extruder)",
                  url="https://marlinfw.org/docs/gcode/M092.html")
MASS_RHO_V = cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
                  "Table 5 (mass density kg/m^3: mass = density x volume)",
                  url="https://www.bipm.org/en/publications/si-brochure")

_FIL_TABLE = "materials.fdm_filaments"


def _density_g_cm3(density, material, warnings):
    """Density in g/cm^3: explicit value, or the filament table row (citation recorded automatically). A row of
    low or unverified confidence (the table holds manufacturer typical values) adds a warning to `warnings`, so the
    result never looks more certain than its data."""
    if density is not None:
        return density
    res = get_table(_FIL_TABLE).lookup({"material": material}, columns=["density"])
    if res["confidence"] in ("low", "unverified"):
        warnings.append(f"density of {material!r} comes from {_FIL_TABLE}, a {res['confidence'].upper()}-confidence "
                        "table of manufacturer typical (TDS) values: the result is an estimate; for an accurate "
                        "value give density from your spool's data sheet, or weigh a measured length of filament")
    return res["values"]["density"]["value"]


def _bead_area(layer_height, line_width, model):
    if model == "rectangle":
        return line_width * layer_height
    return (line_width - layer_height) * layer_height + math.pi * layer_height ** 2 / 4.0


_LAYER = Input("layer_height", "mm", "layer height h", gt=0, max=2.0,
               range_note="FDM layer heights are fractions of a mm; > 2 mm is not a printing layer",
               aliases=("h", "layer"))
_WIDTH = Input("line_width", "mm", "extrusion (line) width w", gt=0, max=5.0,
               range_note="FDM extrusion widths are below ~5 mm", aliases=("extrusion_width", "w", "width"))
_MODEL = Input("model", description="bead cross-section model", default="rounded",
               default_note="Slic3r model: rectangle with semicircular ends (Slic3r manual, Flow Math)",
               choices={"rounded": "rectangle with semicircular ends: A = (w - h)*h + pi*h^2/4 (Slic3r)",
                        "rectangle": "plain rectangle A = w*h (upper bound)"})


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="fdm_extrusion_flow",
    title="3D printer volumetric flow vs print speed (bead cross-section, hotend max speed)",
    description="Cross-section of an FDM/FFF bead from layer height and line width (Slic3r rounded-rectangle "
                "model), and the volumetric flow Q = A*v for a print speed, or the print speed reachable for a "
                "given flow. To find the maximum print speed of a hotend, pass its maximum volumetric flow "
                "(e.g. '15 mm^3/s') as volumetric_flow.",
    inputs=[_LAYER, _WIDTH,
            Input("print_speed", "mm/s", "print head speed along the path", optional=True, gt=0, max=2000,
                  aliases=("speed", "v")),
            Input("volumetric_flow", "mm^3/s", "volumetric flow rate of plastic (e.g. hotend limit)",
                  optional=True, gt=0, max=1000, aliases=("flow", "q", "max_flow")),
            _MODEL],
    outputs=[Output("cross_section", "mm^2", "bead cross-section area A"),
             Output("volumetric_flow", "mm^3/s", "volumetric flow Q = A*v"),
             Output("print_speed", "mm/s", "print speed v = Q/A"),
             Output("line_spacing", "mm", "centre-to-centre spacing of adjacent lines A/h = w - h*(1 - pi/4)")],
    formula=[("A = (w - h)*h + pi*h^2/4  (rounded);  A = w*h  (rectangle)", SLIC3R),
             ("spacing = w - h*(1 - pi/4) = A/h", SLIC3R),
             "Q = A * v  (volume continuity)"],
    assumptions=["bead shape as modelled (flat top and bottom, semicircular sides) for the rounded model",
                 "steady extrusion, no die swell or under-extrusion", "w >= h (a bead is wider than it is tall)"],
    citations=[SLIC3R],
    confidence="medium",
    accuracy="geometric model; the real bead shape depends on nozzle, material and first-layer squish",
    tags=["3d printing", "fdm", "fff", "volumetric flow", "mm3/s", "print speed", "max speed", "hotend",
          "extrusion width", "layer height", "flow rate"],
    constraints=[Constraint.exactly(1, ["print_speed", "volumetric_flow"]),
                 Constraint("line_width >= layer_height", lambda v: v["line_width"] >= v["layer_height"],
                            fix="the line width must be at least the layer height (typically 1.0-1.5 x nozzle)")],
    golden=[
        Golden({"layer_height": "0.2 mm", "line_width": "0.45 mm", "print_speed": "60 mm/s"},
               {"cross_section": 0.081415927, "volumetric_flow": 4.884955592, "line_spacing": 0.407079633},
               rel_tol=1e-8,
               source="hand: A = (0.45 - 0.2)*0.2 + pi*0.2^2/4 = 0.05 + 0.031415927 = 0.081415927 mm^2; "
                      "Q = 0.081415927*60 = 4.884955592 mm^3/s; spacing = 0.45 - 0.2*(1 - pi/4) = 0.407079633 mm",
               kind="hand"),
        Golden({"layer_height": "0.3 mm", "line_width": "0.6 mm", "volumetric_flow": "15 mm^3/s",
                "model": "rectangle"},
               {"cross_section": 0.18, "print_speed": 83.333333333},
               rel_tol=1e-9, source="hand: A = 0.6*0.3 = 0.18 mm^2; v = 15/0.18 = 83.333333 mm/s", kind="hand"),
        Golden({"layer_height": "0.4 mm", "line_width": "0.3 mm", "print_speed": "50 mm/s"},
               raises="InputError", source="w < h is not a valid bead -> refused", kind="hand"),
    ],
)
def fdm_extrusion_flow(layer_height, line_width, print_speed, volumetric_flow, model):
    a = _bead_area(layer_height, line_width, model)
    if print_speed is not None:
        q, v = a * print_speed, print_speed
    else:
        q, v = volumetric_flow, volumetric_flow / a
    return {"cross_section": a, "volumetric_flow": q, "print_speed": v, "line_spacing": a / layer_height}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="fdm_wall_thickness",
    title="3D print wall thickness from perimeter count (or perimeters needed for a wall)",
    description="Thickness of an FDM wall made of n perimeters of width w at layer height h, using the Slic3r "
                "line spacing w - h*(1 - pi/4); or the number of perimeters needed to reach a target wall "
                "thickness (rounded up) and the wall it actually gives.",
    inputs=[_WIDTH, _LAYER,
            Input("perimeters", "1", "number of perimeters (wall loops)", optional=True, integer=True, min=1,
                  max=50, aliases=("walls", "wall_loops", "n")),
            Input("target_wall", "mm", "wall thickness wanted", optional=True, gt=0, max=100)],
    outputs=[Output("perimeters", "1", "number of perimeters", integer=True),
             Output("wall_thickness", "mm", "wall thickness w + (n - 1)*spacing"),
             Output("line_spacing", "mm", "spacing between adjacent perimeters")],
    formula=[("spacing s = w - h*(1 - pi/4)", SLIC3R),
             "t_wall = w + (n - 1)*s  (first line full width, each further line adds one spacing)",
             "n = ceil((t_target - w)/s) + 1  (target mode, n >= 1)"],
    assumptions=["all perimeters have the same width w (slicers may use a different external perimeter width)",
                 "adjacent lines overlap as in the Slic3r flow model"],
    citations=[SLIC3R],
    confidence="medium",
    tags=["3d printing", "fdm", "wall thickness", "perimeters", "wall loops", "shells", "line width"],
    constraints=[Constraint.exactly(1, ["perimeters", "target_wall"]),
                 Constraint("line_width >= layer_height", lambda v: v["line_width"] >= v["layer_height"],
                            fix="the line width must be at least the layer height")],
    golden=[
        Golden({"line_width": "0.45 mm", "layer_height": "0.2 mm", "perimeters": 3},
               {"wall_thickness": 1.264159265, "line_spacing": 0.407079633}, rel_tol=1e-8,
               source="hand: s = 0.45 - 0.2*(1 - pi/4) = 0.407079633; t = 0.45 + 2*0.407079633 = 1.264159265 mm",
               kind="hand"),
        Golden({"line_width": "0.45 mm", "layer_height": "0.2 mm", "target_wall": "2 mm"},
               {"perimeters": 5, "wall_thickness": 2.078318531}, rel_tol=1e-8,
               source="hand: (2 - 0.45)/0.407079633 = 3.8076 -> ceil = 4 -> n = 5; t = 0.45 + 4*0.407079633 = "
                      "2.078318531 mm", kind="hand"),
    ],
)
def fdm_wall_thickness(line_width, layer_height, perimeters, target_wall):
    s = line_width - layer_height * (1.0 - math.pi / 4.0)
    if perimeters is None:
        if target_wall <= line_width:
            n = 1
        else:
            n = int(math.ceil((target_wall - line_width) / s - 1e-9)) + 1
    else:
        n = perimeters
    return {"perimeters": n, "wall_thickness": line_width + (n - 1) * s, "line_spacing": s}


# ------------------------------------------------------------------------------------------------------------
_FIL_D = Input("filament_diameter", "mm", "filament diameter (1.75 mm or 2.85 mm)", gt=0.5, max=5.0,
               range_note="FFF filament is sold as 1.75 mm and 2.85/3.0 mm", aliases=("diameter", "d"))
_DENSITY = Input("density", "g/cm^3", "filament material density (or give material)", optional=True, gt=0.5,
                 max=4.0, range_note="filled and unfilled polymers are about 0.9-2 g/cm^3; metal-filled up to ~4",
                 aliases=("rho",))
_MATERIAL = Input("material", description="filament row of materials.fdm_filaments (or give density)",
                  table=_FIL_TABLE, optional=True, aliases=("filament",))


@calculator(
    id="filament_length_mass",
    title="Filament length <-> mass <-> volume (how many meters on a 1 kg spool)",
    description="Converts between length, mass and volume of 3D-printer filament of a given diameter and "
                "density (explicit, or from the filament table materials.fdm_filaments). Give exactly one of "
                "length, mass or volume.",
    inputs=[_FIL_D, _DENSITY, _MATERIAL,
            Input("length", "m", "filament length", optional=True, gt=0, aliases=("l",)),
            Input("mass", "g", "filament mass", optional=True, gt=0, aliases=("weight", "m")),
            Input("volume", "cm^3", "volume of plastic", optional=True, gt=0)],
    outputs=[Output("length", "m", "filament length"), Output("mass", "g", "filament mass"),
             Output("volume", "cm^3", "plastic volume"),
             Output("linear_density", "g/m", "mass per metre of filament"),
             Output("density_used", "g/cm^3", "density used")],
    formula=["A_f = pi*d^2/4", ("m = rho * V", MASS_RHO_V), "L = V / A_f"],
    assumptions=["solid round filament of uniform diameter", "density of the solid filament material",
                 "the formulas are exact; a density taken from materials.fdm_filaments (low-confidence typical "
                 "TDS values) makes the result an estimate - a warning says so"],
    citations=[MASS_RHO_V],
    confidence="high",
    tags=["filament", "spool", "length", "meters", "grams", "1 kg", "3d printing", "how much filament", "1.75",
          "2.85"],
    constraints=[Constraint.exactly(1, ["density", "material"]),
                 Constraint.exactly(1, ["length", "mass", "volume"])],
    golden=[
        Golden({"filament_diameter": "1.75 mm", "density": "1.24 g/cm^3", "mass": "1 kg"},
               {"length": 335.28362, "volume": 806.4516}, rel_tol=1e-6,
               source="hand: V = 1000/1.24 = 806.4516 cm^3; A = pi*0.175^2/4 = 0.024052819 cm^2; "
                      "L = 806.4516/0.024052819 = 33528.36 cm = 335.2836 m", kind="hand"),
        Golden({"filament_diameter": "1.75 mm", "material": "pla_bambu_basic", "length": "100 m"},
               {"mass": 298.25495, "density_used": 1.24}, rel_tol=1e-6,
               source="hand: density 1.24 g/cm^3 (Bambu PLA Basic TDS via materials.fdm_filaments); "
                      "V = 2.4052819 mm^2 * 100000 mm = 240.52819 cm^3; m = 1.24*240.52819 = 298.25495 g",
               kind="hand"),
        Golden({"filament_diameter": "2.85 mm", "density": "1.04 g/cm^3", "length": "1 m"},
               {"linear_density": 6.6345724}, rel_tol=1e-6,
               source="hand: A = pi*2.85^2/4 = 6.3793966 mm^2; 1 m -> 6.3793966 cm^3; 1.04*6.3793966 = "
                      "6.6345724 g/m", kind="hand"),
    ],
)
def filament_length_mass(filament_diameter, density, material, length, mass, volume):
    warnings = []
    rho = _density_g_cm3(density, material, warnings)
    area_cm2 = math.pi * (filament_diameter / 10.0) ** 2 / 4.0
    if length is not None:
        volume = area_cm2 * length * 100.0
    elif mass is not None:
        volume = mass / rho
    length = volume / area_cm2 / 100.0
    return {"length": length, "mass": rho * volume, "volume": volume, "linear_density": rho * area_cm2 * 100.0,
            "density_used": rho, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="fdm_part_mass_estimate",
    title="3D printed part: estimated plastic used, mass and filament length (shells + infill %)",
    description="Rough estimate of the plastic deposited for an FDM part: a shell of the given thickness over "
                "the part surface (walls, top and bottom skins) plus the infill fraction of the remaining core "
                "volume. Gives volume, mass and filament length. Use the slicer's estimate when available.",
    inputs=[Input("part_volume", "cm^3", "solid (CAD) volume of the part", gt=0, aliases=("volume",)),
            Input("surface_area", "cm^2", "outer surface area of the part (from CAD)", gt=0, aliases=("area",)),
            Input("shell_thickness", "mm", "wall / skin thickness (e.g. perimeters x line width)", gt=0, max=50),
            Input("infill", "1", "infill density as a fraction (e.g. '20 %')", min=0, max=1,
                  aliases=("infill_density", "infill_percent")),
            _DENSITY, _MATERIAL,
            Input("filament_diameter", "mm", "filament diameter", default="1.75 mm",
                  default_note="1.75 mm is the most common FFF filament size (2.85 mm is the other standard size)",
                  gt=0.5, max=5.0)],
    outputs=[Output("deposited_volume", "cm^3", "estimated volume of plastic deposited"),
             Output("mass", "g", "estimated part mass"),
             Output("filament_length", "m", "filament length used"),
             Output("shell_volume", "cm^3", "volume of the shell min(A*t, V)"),
             Output("solid_fraction", "1", "deposited volume / part volume")],
    formula=["V_shell = min(A_s * t_shell, V)", "V_core = V - V_shell",
             ("V_dep = V_shell + f_infill * V_core  (infill % refers to the interior volume)", ORCA_INFILL),
             ("m = rho * V_dep", MASS_RHO_V), "L = V_dep / (pi*d^2/4)"],
    assumptions=["thin-shell approximation: shell volume = surface area x shell thickness (overestimates the "
                 "shell of thin or small parts, where shells overlap at edges)",
                 "infill fraction applies to the core volume; real patterns differ from the nominal %",
                 "no supports, brim or purge; no voids between lines"],
    citations=[ORCA_INFILL, SLIC3R_SETTINGS, MASS_RHO_V],
    confidence="low",
    accuracy="rough estimate; compare with the slicer estimate (thin or small parts are overestimated)",
    tags=["3d printing", "fdm", "infill", "mass", "weight", "grams", "how much filament", "print weight",
          "material usage", "shells"],
    constraints=[Constraint.exactly(1, ["density", "material"])],
    golden=[
        Golden({"part_volume": "100 cm^3", "surface_area": "130 cm^2", "shell_thickness": "1.2 mm",
                "infill": "20 %", "density": "1.24 g/cm^3"},
               {"shell_volume": 15.6, "deposited_volume": 32.48, "mass": 40.2752, "solid_fraction": 0.3248},
               rel_tol=1e-9,
               source="hand: V_shell = 130*0.12 = 15.6 cm^3; V_core = 84.4; V_dep = 15.6 + 0.2*84.4 = 32.48 cm^3; "
                      "m = 1.24*32.48 = 40.2752 g", kind="hand"),
        Golden({"part_volume": "10 cm^3", "surface_area": "30 cm^2", "shell_thickness": "4 mm", "infill": "0.15",
                "density": "1.27 g/cm^3", "filament_diameter": "1.75 mm"},
               {"deposited_volume": 10.0, "mass": 12.7, "filament_length": 4.1575169}, rel_tol=1e-6,
               source="hand: A*t = 30*0.4 = 12 > V = 10 -> all shell, V_dep = 10 cm^3; m = 12.7 g; "
                      "L = 10000 mm^3 / 2.4052819 mm^2 = 4157.517 mm = 4.157517 m", kind="hand"),
    ],
)
def fdm_part_mass_estimate(part_volume, surface_area, shell_thickness, infill, density, material,
                           filament_diameter):
    warnings = []
    rho = _density_g_cm3(density, material, warnings)
    shell = surface_area * shell_thickness / 10.0
    if shell >= part_volume:
        warnings.append("shell volume A*t exceeds the part volume: the part prints essentially solid")
        shell = part_volume
    elif shell > 0.5 * part_volume:
        warnings.append("the shell is more than half the part volume: the thin-shell estimate overcounts the "
                        "shell where walls meet; use the slicer estimate")
    v_dep = shell + infill * (part_volume - shell)
    area_mm2 = math.pi * filament_diameter ** 2 / 4.0
    return {"deposited_volume": v_dep, "mass": rho * v_dep, "filament_length": v_dep * 1000.0 / area_mm2 / 1000.0,
            "shell_volume": shell, "solid_fraction": v_dep / part_volume, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="fdm_print_cost",
    title="3D print cost: filament + machine time + electricity (with failure allowance)",
    description="Cost of one 3D print: filament mass x price per kg, print time x machine hourly rate "
                "(depreciation, maintenance, labour), and electrical energy x electricity price, divided by "
                "(1 - failure rate) to spread the cost of failed prints.",
    inputs=[Input("mass", "g", "filament used (from the slicer)", gt=0, aliases=("filament_mass", "weight")),
            Input("filament_price", "USD/kg", "filament price per kg", min=0, aliases=("price_per_kg",)),
            Input("print_time", "h", "print time", gt=0, aliases=("time", "duration")),
            Input("machine_rate", "USD/h", "machine cost per hour (depreciation + maintenance + labour)",
                  default="0 USD/h", default_note="0 = machine depreciation and labour not counted", min=0),
            Input("power", "W", "average electrical power drawn by the printer", default="0 W",
                  default_note="0 = electricity not counted (measure the printer with a plug-in meter)", min=0,
                  max=20000),
            Input("electricity_price", "USD/kWh", "electricity price", default="0 USD/kWh",
                  default_note="0 = electricity not counted", min=0),
            Input("failure_rate", "1", "fraction of prints that fail (e.g. '5 %')", default=0.0,
                  default_note="0 = every print succeeds", min=0, max=0.9)],
    outputs=[Output("material_cost", "USD", "filament cost"), Output("machine_cost", "USD", "machine-time cost"),
             Output("energy", "kWh", "electrical energy used"), Output("energy_cost", "USD", "electricity cost"),
             Output("total_cost", "USD", "cost per good print")],
    formula=["C_mat = m * price_kg", "C_mach = t * rate", "E = P * t", "C_E = E * price_kWh",
             ("C = (C_mat + C_mach + C_E) / (1 - failure_rate)",
              groover("Sec. 24.3.2 (cost per unit = sum of material, machine-time and tooling cost; same "
                      "cost-accounting structure applied to printing)"))],
    assumptions=["costs are linear in mass and time", "failed prints consume on average a full print",
                 "no post-processing or overhead beyond the machine rate"],
    citations=[cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
                    "Sec. 2.3.4 / Table 8 (energy = power x time; kWh = 3.6 MJ)",
                    url="https://www.bipm.org/en/publications/si-brochure")],
    confidence="high",
    tags=["3d printing", "cost", "price", "quote", "filament cost", "electricity", "machine rate", "how much"],
    golden=[
        Golden({"mass": "120 g", "filament_price": "25 USD/kg", "print_time": "6 h", "machine_rate": "0.5 USD/h",
                "power": "150 W", "electricity_price": "0.2 USD/kWh"},
               {"material_cost": 3.0, "machine_cost": 3.0, "energy": 0.9, "energy_cost": 0.18, "total_cost": 6.18},
               rel_tol=1e-9,
               source="hand: 0.120*25 = 3.00; 6*0.5 = 3.00; E = 0.150*6 = 0.9 kWh; 0.9*0.2 = 0.18; total 6.18 USD",
               kind="hand"),
        Golden({"mass": "50 g", "filament_price": "20 USD/kg", "print_time": "2 h", "failure_rate": "10 %"},
               {"total_cost": 1.111111111}, rel_tol=1e-9,
               source="hand: 0.05*20 = 1.00 USD; /(1 - 0.1) = 1.1111 USD", kind="hand"),
    ],
)
def fdm_print_cost(mass, filament_price, print_time, machine_rate, power, electricity_price, failure_rate):
    c_mat = mass / 1000.0 * filament_price
    c_mach = print_time * machine_rate
    e = power * print_time / 1000.0
    c_e = e * electricity_price
    return {"material_cost": c_mat, "machine_cost": c_mach, "energy": e, "energy_cost": c_e,
            "total_cost": (c_mat + c_mach + c_e) / (1.0 - failure_rate)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="extruder_calibration",
    title="Extruder e-steps (steps/mm) or flow multiplier calibration from a test",
    description="Proportional correction of a 3D printer calibration value: extruder steps/mm (Marlin M92 E) "
                "from commanded vs actually extruded filament length, or the flow / extrusion multiplier from "
                "designed vs measured single-wall thickness. new = current * expected / measured. A flow setting "
                "given in % (e.g. '100 %') is read as the ratio 1.0: new_value is then a ratio (0.9375 = 93.75 %) "
                "and new_flow_percent gives the same setting in % for slicers that use % (Cura, Orca, Prusa).",
    inputs=[Input("current_value", "1", "current setting: steps/mm as a plain number (e.g. 93), or the flow "
                  "multiplier as a ratio or percent (1.0 or '100 %'; '100 %' is read as 1.0)",
                  gt=0, max=100000, aliases=("esteps", "steps_per_mm", "flow_multiplier", "current")),
            Input("expected", "mm", "commanded extrusion length, or designed wall thickness", gt=0,
                  aliases=("requested", "commanded", "target")),
            Input("measured", "mm", "actually extruded length, or measured wall thickness", gt=0,
                  aliases=("actual",))],
    outputs=[Output("new_value", "1", "corrected setting as a plain number: steps/mm for e-steps; for a flow "
                                      "multiplier a RATIO (0.9375 means 93.75 %; see new_flow_percent)"),
             Output("new_flow_percent", "%", "the corrected FLOW setting in % (new_value x 100 %), for a flow / "
                                             "extrusion multiplier set in %; meaningless for steps/mm"),
             Output("error_percent", "%", "measured deviation (measured - expected)/expected")],
    formula=[("steps/mm = steps issued / distance moved  ->  new = current * expected / measured", MARLIN_M92),
             "new_percent = new * 100 %  (ratio -> percent)",
             "error = (measured - expected) / expected * 100 %"],
    assumptions=["the error is proportional (no slip offset); repeat the test after applying the new value",
                 "flow mode: wall thickness proportional to the extruded volume at fixed layer height and speed"],
    citations=[MARLIN_M92],
    confidence="high",
    tags=["e-steps", "esteps", "extruder calibration", "steps per mm", "m92", "flow rate", "extrusion multiplier",
          "flow calibration", "3d printer"],
    golden=[
        Golden({"current_value": 93, "expected": "100 mm", "measured": "95 mm"},
               {"new_value": 97.894736842, "error_percent": -5.0}, rel_tol=1e-9,
               source="hand: 93*100/95 = 97.8947 steps/mm; (95-100)/100 = -5 %", kind="hand"),
        Golden({"current_value": 1.0, "expected": "0.45 mm", "measured": "0.48 mm"},
               {"new_value": 0.9375, "new_flow_percent": 93.75, "error_percent": 6.6666667}, rel_tol=1e-7,
               source="hand: 1.0*0.45/0.48 = 0.9375 = 93.75 %; (0.48-0.45)/0.45 = 6.667 %", kind="hand"),
        Golden({"current_value": "95 %", "expected": "0.45 mm", "measured": "0.48 mm"},
               {"new_value": 0.890625, "new_flow_percent": 89.0625}, rel_tol=1e-9,
               source="hand: '95 %' = 0.95; 0.95*0.45/0.48 = 0.890625 = 89.0625 % (Cura flow setting)", kind="hand"),
    ],
)
def extruder_calibration(current_value, expected, measured):
    warnings = []
    ratio = expected / measured
    if ratio > 1.5 or ratio < 0.67:
        warnings.append("correction larger than 50 %: check for slipping, a clogged nozzle or a wrong unit before "
                        "applying it")
    new = current_value * ratio
    if current_value > 5.0:
        warnings.append("current_value > 5 looks like steps/mm, not a flow multiplier: new_value is the new setting; "
                        "ignore new_flow_percent")
    return {"new_value": new, "new_flow_percent": new * 100.0,
            "error_percent": (measured - expected) / expected * 100.0, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="print_dimension_calibration",
    title="Dimensional calibration: fit measured vs nominal sizes, compensated CAD size",
    description="Least-squares straight-line fit measured = a*nominal + b through test-print (or machined) "
                "sizes, then the model size that will come out at the target size: (target - b)/a. Fit holes and "
                "outside dimensions separately (holes usually print undersize). Also gives the XY scale "
                "correction 1/a.",
    inputs=[Input("nominal", "mm", "designed (CAD) sizes of the test features", many=True, min_items=2,
                  max_items=200, gt=0, aliases=("designed", "model")),
            Input("measured", "mm", "measured sizes, same order", many=True, min_items=2, max_items=200, gt=0,
                  aliases=("actual",)),
            Input("target", "mm", "size you want on the real part", gt=0, aliases=("desired",))],
    outputs=[Output("slope", "1", "fit slope a (scale of the process)"),
             Output("intercept", "mm", "fit intercept b (constant offset)"),
             Output("model_dimension", "mm", "size to draw in CAD to get the target: (target - b)/a"),
             Output("scale_correction_percent", "%", "XY scale to set in the slicer 100/a"),
             Output("rms_residual", "mm", "RMS scatter of the measurements about the fit")],
    formula=[("a = Sxy / Sxx;  b = ybar - a*xbar  (least squares)",
              cite(MONTGOMERY_RUNGER6, "Sec. 11-2 (simple linear regression, least-squares estimators)")),
             "model = (target - b) / a"],
    assumptions=["the process error is linear in size over the tested range", "measurement errors are random",
                 "the target lies inside the tested size range (no extrapolation is checked beyond a warning)"],
    citations=[cite(MONTGOMERY_RUNGER6, "Sec. 11-2 (simple linear regression, least-squares estimators)")],
    confidence="high",
    tags=["calibration", "hole compensation", "xy compensation", "dimensional accuracy", "shrinkage", "scale",
          "test print", "undersize holes", "holes too small", "printed holes", "hole size", "3d printing", "fit"],
    constraints=[Constraint("nominal and measured have the same length",
                            lambda v: len(v["nominal"]) == len(v["measured"]),
                            fix="give one measured value per nominal value")],
    golden=[
        Golden({"nominal": ["10 mm", "20 mm", "30 mm"], "measured": ["9.8 mm", "19.85 mm", "29.9 mm"],
                "target": "25 mm"},
               {"slope": 1.005, "intercept": -0.25, "model_dimension": 25.124378109, "rms_residual": 0.0},
               rel_tol=1e-8, abs_tol=1e-9,
               source="hand: xbar = 20, ybar = 19.85, Sxx = 200, Sxy = (-10)(-10.05) + (10)(10.05) = 201; "
                      "a = 1.005; b = 19.85 - 1.005*20 = -0.25; model = (25 + 0.25)/1.005 = 25.124378 mm",
               kind="hand"),
        Golden({"nominal": ["5 mm", "10 mm"], "measured": ["4.7 mm", "9.7 mm"], "target": "6 mm"},
               {"slope": 1.0, "intercept": -0.3, "model_dimension": 6.3, "scale_correction_percent": 100.0},
               rel_tol=1e-9, source="hand: a = (9.7-4.7)/(10-5) = 1; b = 4.7 - 5 = -0.3; model = (6 + 0.3)/1 = 6.3",
               kind="hand"),
        Golden({"nominal": ["5 mm", "5 mm"], "measured": ["4.7 mm", "4.8 mm"], "target": "6 mm"},
               raises="RangeError", source="all nominal sizes equal -> no slope can be fitted", kind="hand"),
    ],
)
def print_dimension_calibration(nominal, measured, target):
    n = len(nominal)
    xbar = sum(nominal) / n
    ybar = sum(measured) / n
    sxx = sum((x - xbar) ** 2 for x in nominal)
    if sxx <= 1e-12 * max(1.0, xbar * xbar):
        raise RangeError("all nominal sizes are the same: a slope cannot be fitted",
                         fix="print and measure at least two different sizes (e.g. 5, 10, 20 mm)")
    sxy = sum((x - xbar) * (y - ybar) for x, y in zip(nominal, measured))
    a = sxy / sxx
    if a <= 0:
        raise RangeError(f"fitted slope a = {a:.4g} is not positive: the measurements do not follow the sizes",
                         fix="check that nominal and measured lists are in the same order")
    b = ybar - a * xbar
    rms = math.sqrt(sum((y - (a * x + b)) ** 2 for x, y in zip(nominal, measured)) / n)
    warnings = []
    if target < min(nominal) or target > max(nominal):
        warnings.append("target lies outside the tested size range: the correction is extrapolated")
    return {"slope": a, "intercept": b, "model_dimension": (target - b) / a, "scale_correction_percent": 100.0 / a,
            "rms_residual": rms, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="polygon_hole_compensation",
    title="Polygon (STL facet) hole compensation: vertex diameter for n segments, chordal error",
    description="A round hole exported as an n-sided polygon (STL facets, low-resolution CAD) is smaller across "
                "the flats than the circle through its vertices. Gives the vertex (circumscribed) diameter that "
                "makes the flats clear the wanted diameter, the across-flats size when vertices lie on the circle, "
                "the chordal error, or the number of segments needed for a chordal tolerance.",
    inputs=[Input("diameter", "mm", "wanted hole (or shaft) diameter", gt=0, aliases=("d",)),
            Input("segments", "1", "number of polygon segments around the circle", optional=True, integer=True,
                  min=3, max=100000, aliases=("n", "sides", "facets")),
            Input("chord_tolerance", "mm", "allowed chordal deviation (sagitta)", optional=True, gt=0,
                  aliases=("tolerance", "chordal_deviation"))],
    outputs=[Output("segments", "1", "number of segments (given or required)", integer=True),
             Output("vertex_diameter", "mm", "circumscribed diameter so the flats touch the wanted circle "
                                             "D = d/cos(pi/n)"),
             Output("flats_diameter", "mm", "across-flats (inscribed) size if the vertices lie on the circle "
                                            "d*cos(pi/n)"),
             Output("chordal_error", "mm", "sagitta (d/2)*(1 - cos(pi/n)) with vertices on the circle")],
    formula=[("r_in = R * cos(pi/n)  (inradius of a regular n-gon of circumradius R)", MATHWORLD_POLYGON),
             "D_vertex = d / cos(pi/n);  d_flats = d * cos(pi/n);  s = (d/2)*(1 - cos(pi/n))",
             "n = ceil(pi / acos(1 - 2*s_tol/d))  (tolerance mode)"],
    assumptions=["regular polygon centred on the hole axis", "a cylindrical pin must clear the polygon flats",
                 "printer/process errors are separate (use print_dimension_calibration)"],
    citations=[MATHWORLD_POLYGON],
    confidence="high",
    tags=["polyhole", "polygon hole", "stl resolution", "facets", "segments", "hole undersize", "chordal error",
          "3d printing", "hole compensation", "holes too small", "printed holes"],
    constraints=[Constraint.exactly(1, ["segments", "chord_tolerance"])],
    golden=[
        Golden({"diameter": "3 mm", "segments": 6},
               {"vertex_diameter": 3.464101615, "flats_diameter": 2.598076211, "chordal_error": 0.200961894},
               rel_tol=1e-8,
               source="hand: cos(30 deg) = 0.8660254038; 3/0.8660254 = 3.4641016 mm; 3*0.8660254 = 2.5980762 mm; "
                      "1.5*(1 - 0.8660254) = 0.2009619 mm", kind="hand"),
        Golden({"diameter": "10 mm", "chord_tolerance": "0.01 mm"},
               {"segments": 50, "chordal_error": 0.009866357}, rel_tol=1e-6,
               source="hand: acos(1 - 0.002) = 0.0632561 rad; pi/0.0632561 = 49.66 -> n = 50; "
                      "s = 5*(1 - cos(pi/50)) = 5*0.0019732715 = 0.0098664 mm", kind="hand"),
        Golden({"diameter": "2 mm", "chord_tolerance": "1.5 mm"}, raises="RangeError",
               source="tolerance >= radius is meaningless -> refused", kind="hand"),
    ],
)
def polygon_hole_compensation(diameter, segments, chord_tolerance):
    if segments is None:
        if chord_tolerance >= diameter / 2.0:
            raise RangeError(f"chord tolerance {chord_tolerance:g} mm is not smaller than the radius "
                             f"{diameter / 2:g} mm", fix="use a chordal tolerance much smaller than the radius")
        n = int(math.ceil(math.pi / math.acos(1.0 - 2.0 * chord_tolerance / diameter) - 1e-9))
        n = max(n, 3)
    else:
        n = segments
    c = math.cos(math.pi / n)
    return {"segments": n, "vertex_diameter": diameter / c, "flats_diameter": diameter * c,
            "chordal_error": diameter / 2.0 * (1.0 - c)}
