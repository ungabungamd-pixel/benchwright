"""Machining: cutting speed and spindle speed, feeds and chip thickness, metal removal rate, cutting power,
torque and force (turning, milling, drilling), machining time, surface finish, Taylor tool life, economic speed
and Merchant orthogonal cutting."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, TableError, calculator, cite, get_table

from ._refs import (ALTINTAS_MILL, KIENZLE, MERCHANT1945, SANDVIK_DRILL, SANDVIK_KC, SANDVIK_MILL, SANDVIK_TURN,
                    TAYLOR1907, groover)

_KC_TABLE = "manufacturing.kc1_material_groups"
KC_FORMULA = ("kc = kc1 * h^(-mc) * (1 - gamma0/100)  (Kienzle law; rake correction per Sandvik)", KIENZLE)


def _kc_from_table(material, h, rake):
    """Specific cutting force (N/mm^2) from the kc1/mc table at chip thickness h (mm) and rake angle (deg)."""
    tbl = get_table(_KC_TABLE)
    try:
        vals = tbl.lookup({"material": material}, None, ["kc1", "mc"])["values"]
    except TableError as e:
        if "not available" in e.message:
            raise RangeError(f"material group {material!r} has no chip-thickness exponent mc in the table "
                             "(hardened materials)", fix="give kc directly from the tool maker's data for this "
                                                         "material") from None
        raise
    kc1, mc = vals["kc1"]["value"], vals["mc"]["value"]
    return kc1 * h ** (-mc) * (1.0 - rake / 100.0)


def _kc_inputs():
    return [Input("kc", "N/mm^2", "specific cutting force (or give material)", optional=True, gt=0, max=20000,
                  aliases=("specific_cutting_force",)),
            Input("material", description="workpiece material group (row of manufacturing.kc1_material_groups)",
                  table=_KC_TABLE, optional=True, aliases=("workpiece", "material_group")),
            Input("rake_angle", "deg", "effective tool rake angle gamma0 (only used with material)",
                  default="0 deg", default_note="kc1 values refer to a neutral 0 deg rake tool (Sandvik)",
                  min=-30, max=30, range_note="the linear rake correction is meant for ordinary rake angles",
                  aliases=("gamma0", "rake"))]


def _speed_inputs(diam_name, diam_desc):
    return [Input(diam_name, "mm", diam_desc, gt=0, max=5000, aliases=("d", "dc", "dm")),
            Input("spindle_speed", "rpm", "spindle speed n (or give cutting_speed)", optional=True, gt=0, max=200000,
                  aliases=("n", "rpm")),
            Input("cutting_speed", "m/min", "cutting speed vc (or give spindle_speed); accepts 'ft/min' (SFM)",
                  optional=True, gt=0, max=20000, aliases=("vc", "surface_speed", "sfm"))]


def _vc_n(d, n, vc):
    if n is None:
        n = vc * 1000.0 / (math.pi * d)
    else:
        vc = math.pi * d * n / 1000.0
    return vc, n


_KC_OR_MAT = Constraint.exactly(1, ["kc", "material"], fix="give kc (N/mm^2) or a material group from the table")


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="cutting_speed_rpm",
    title="Cutting speed <-> spindle speed (rpm, SFM, m/min) for turning, milling, drilling",
    description="Spindle speed n = vc*1000/(pi*D) for a cutting speed vc, or vc = pi*D*n/1000 for a spindle "
                "speed, where D is the tool diameter (milling, drilling) or the workpiece diameter (turning). "
                "Accepts SFM ('300 ft/min') and inch diameters.",
    inputs=_speed_inputs("diameter", "tool diameter (mill, drill) or workpiece diameter (turning)"),
    outputs=[Output("cutting_speed", "m/min", "cutting speed vc"), Output("spindle_speed", "rpm", "spindle speed n")],
    formula=[("vc = pi * D * n / 1000  [m/min, D in mm, n in rpm]", SANDVIK_TURN),
             ("n = vc * 1000 / (pi * D)", SANDVIK_MILL)],
    assumptions=["vc is the peripheral speed at diameter D"],
    citations=[SANDVIK_TURN, SANDVIK_MILL],
    confidence="high",
    tags=["cutting speed", "spindle speed", "rpm", "sfm", "surface speed", "speeds and feeds", "lathe", "mill",
          "drill", "cnc", "router"],
    constraints=[Constraint.exactly(1, ["spindle_speed", "cutting_speed"])],
    golden=[
        Golden({"diameter": "10 mm", "cutting_speed": "100 m/min"}, {"spindle_speed": 3183.098862}, rel_tol=1e-9,
               source="hand: n = 100*1000/(pi*10) = 3183.0989 rpm", kind="hand"),
        Golden({"diameter": "1 in", "cutting_speed": "100 ft/min"}, {"spindle_speed": 381.9718634}, rel_tol=1e-9,
               source="hand (Sandvik imperial form): n = vc*12/(pi*D) = 100*12/(pi*1) = 381.97 rpm", kind="hand"),
        Golden({"diameter": "50 mm", "spindle_speed": "1000 rpm"}, {"cutting_speed": 157.0796327}, rel_tol=1e-9,
               source="hand: vc = pi*50*1000/1000 = 157.08 m/min", kind="hand"),
    ],
)
def cutting_speed_rpm(diameter, spindle_speed, cutting_speed):
    vc, n = _vc_n(diameter, spindle_speed, cutting_speed)
    return {"cutting_speed": vc, "spindle_speed": n}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="milling_feed_rate",
    title="Milling feed rate (mm/min, IPM) <-> feed per tooth (chip load)",
    description="Table feed vf = fz * z * n from the feed per tooth (chip load) fz, number of teeth z and spindle "
                "speed n; or the chip load for a given feed rate. Give feed per tooth as a length "
                "(e.g. '0.05 mm' or '0.002 in').",
    inputs=[Input("spindle_speed", "rpm", "spindle speed n", gt=0, max=200000, aliases=("n", "rpm")),
            Input("teeth", "1", "number of effective teeth (flutes) z", integer=True, min=1, max=500,
                  aliases=("flutes", "z")),
            Input("feed_per_tooth", "mm", "feed per tooth / chip load fz (give as a length, e.g. '0.05 mm')",
                  optional=True, gt=0, max=10, aliases=("fz", "chip_load", "ipt")),
            Input("feed_rate", "mm/min", "table feed vf (accepts 'in/min')", optional=True, gt=0, max=1e6,
                  aliases=("vf", "feed", "ipm"))],
    outputs=[Output("feed_per_tooth", "mm", "feed per tooth fz"), Output("feed_rate", "mm/min", "table feed vf"),
             Output("feed_per_rev", "mm/rev", "feed per revolution fn = fz*z")],
    formula=[("vf = fz * n * zc;  fz = vf / (n * zc)", SANDVIK_MILL), "fn = fz * z"],
    assumptions=["all teeth cut equally (no runout)", "fz is the programmed feed per tooth (see milling_chip_thickness "
                 "for radial chip thinning)"],
    citations=[SANDVIK_MILL],
    confidence="high",
    tags=["feed rate", "chip load", "feed per tooth", "ipm", "ipt", "milling", "speeds and feeds", "cnc", "router",
          "end mill"],
    constraints=[Constraint.exactly(1, ["feed_per_tooth", "feed_rate"])],
    golden=[
        Golden({"spindle_speed": "3000 rpm", "teeth": 4, "feed_per_tooth": "0.05 mm"},
               {"feed_rate": 600.0, "feed_per_rev": 0.2}, rel_tol=1e-9,
               source="hand: vf = 0.05*4*3000 = 600 mm/min; fn = 0.05*4 = 0.2 mm/rev", kind="hand"),
        Golden({"spindle_speed": "2000 rpm", "teeth": 3, "feed_rate": "30 in/min"},
               {"feed_per_tooth": 0.127}, rel_tol=1e-9,
               source="hand: fz = 30/(2000*3) = 0.005 in = 0.127 mm", kind="hand"),
    ],
)
def milling_feed_rate(spindle_speed, teeth, feed_per_tooth, feed_rate):
    if feed_rate is None:
        feed_rate = feed_per_tooth * teeth * spindle_speed
    else:
        feed_per_tooth = feed_rate / (teeth * spindle_speed)
    return {"feed_per_tooth": feed_per_tooth, "feed_rate": feed_rate, "feed_per_rev": feed_per_tooth * teeth}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="milling_chip_thickness",
    title="Milling chip thickness and radial chip thinning (adjust chip load for small stepover)",
    description="Maximum and mean chip thickness of a milling cutter at radial depth (stepover) ae from the feed "
                "per tooth, using h(phi) = fz*sin(phi)*sin(kr); or the feed per tooth needed to reach a target "
                "maximum chip thickness (chip-thinning compensation for light radial engagement / HSM / "
                "adaptive toolpaths).",
    inputs=[Input("cutter_diameter", "mm", "cutter diameter Dc", gt=0, max=2000, aliases=("dc", "diameter")),
            Input("radial_depth", "mm", "radial depth of cut / stepover ae (one side of the cutter)", gt=0,
                  aliases=("ae", "stepover", "woc")),
            Input("feed_per_tooth", "mm", "programmed feed per tooth fz", optional=True, gt=0, max=10,
                  aliases=("fz", "chip_load")),
            Input("target_chip_thickness", "mm", "wanted maximum chip thickness hex", optional=True, gt=0, max=10,
                  aliases=("hex", "target_hex")),
            Input("entering_angle", "deg", "entering (lead) angle kr of the cutting edge", default="90 deg",
                  default_note="90 deg = square-shoulder / end mill", gt=0, max=90, aliases=("kr", "kappa_r"))],
    outputs=[Output("feed_per_tooth", "mm", "feed per tooth fz"),
             Output("max_chip_thickness", "mm", "maximum chip thickness hex"),
             Output("mean_chip_thickness", "mm", "mean chip thickness hm over the engagement"),
             Output("engagement_angle", "deg", "cutter engagement (immersion) angle"),
             Output("chip_thinning_factor", "1", "fz / hex (multiply the book chip load by this for light "
                                                "stepover)")],
    formula=[("h(phi) = fz * sin(phi)  (chip thickness at immersion angle phi)", ALTINTAS_MILL),
             "phi_e = acos(1 - 2*ae/Dc) for ae < Dc/2 (phi_e = pi/2 .. pi otherwise);  hex = fz*sin(min(phi_e, "
             "pi/2))*sin(kr)",
             "hm = fz*sin(kr)*(1 - cos(phi_e))/phi_e = fz*sin(kr)*(2*ae/Dc)/phi_e  (mean over the engagement arc)",
             ("chip thickness normal to the edge = fz * sin(kr)", SANDVIK_DRILL)],
    assumptions=["circular tooth path (feed per tooth << cutter radius)", "cutter engaged from one side (side "
                 "milling) or full slot when ae = Dc", "no runout"],
    citations=[ALTINTAS_MILL],
    confidence="high",
    tags=["chip thinning", "chip thickness", "stepover", "radial engagement", "adaptive", "hsm", "trochoidal",
          "chip load", "milling", "end mill"],
    constraints=[Constraint.exactly(1, ["feed_per_tooth", "target_chip_thickness"]),
                 Constraint("radial_depth <= cutter_diameter", lambda v: v["radial_depth"] <= v["cutter_diameter"],
                            fix="the stepover cannot exceed the cutter diameter")],
    golden=[
        Golden({"cutter_diameter": "10 mm", "radial_depth": "1 mm", "feed_per_tooth": "0.05 mm"},
               {"engagement_angle": 36.869897646, "max_chip_thickness": 0.03, "mean_chip_thickness": 0.0155399888,
                "chip_thinning_factor": 1.666666667}, rel_tol=1e-8,
               source="hand: cos(phi) = 1 - 2*1/10 = 0.8 -> phi = 0.6435011 rad = 36.8699 deg; sin = 0.6; "
                      "hex = 0.05*0.6 = 0.03 mm; hm = 0.05*0.2/0.6435011 = 0.01554 mm", kind="hand"),
        Golden({"cutter_diameter": "10 mm", "radial_depth": "1 mm", "target_chip_thickness": "0.05 mm"},
               {"feed_per_tooth": 0.083333333}, rel_tol=1e-8,
               source="hand: fz = hex/sin(phi) = 0.05/0.6 = 0.083333 mm", kind="hand"),
        Golden({"cutter_diameter": "12 mm", "radial_depth": "12 mm", "feed_per_tooth": "0.1 mm"},
               {"max_chip_thickness": 0.1, "mean_chip_thickness": 0.063661977, "engagement_angle": 180.0},
               rel_tol=1e-8, source="hand: full slot phi = pi; hex = fz = 0.1; hm = 0.1*2/pi = 0.0636620 mm",
               kind="hand"),
    ],
)
def milling_chip_thickness(cutter_diameter, radial_depth, feed_per_tooth, target_chip_thickness, entering_angle):
    phi = math.acos(max(-1.0, min(1.0, 1.0 - 2.0 * radial_depth / cutter_diameter)))
    sk = math.sin(math.radians(entering_angle))
    factor = math.sin(min(phi, math.pi / 2.0)) * sk
    if feed_per_tooth is None:
        feed_per_tooth = target_chip_thickness / factor
    hex_ = feed_per_tooth * factor
    hm = feed_per_tooth * sk * (1.0 - math.cos(phi)) / phi
    warnings = []
    if feed_per_tooth / hex_ > 5:
        warnings.append("chip-thinning factor > 5: very light stepover; check the tool maker's maximum feed per "
                        "tooth")
    return {"feed_per_tooth": feed_per_tooth, "max_chip_thickness": hex_, "mean_chip_thickness": hm,
            "engagement_angle": math.degrees(phi), "chip_thinning_factor": feed_per_tooth / hex_,
            "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="milling_power",
    title="Milling metal removal rate, cutting power and spindle torque (Sandvik / Kienzle kc)",
    description="Metal removal rate Q = ap*ae*vf/1000, net cutting power Pc = ae*ap*vf*kc/(60e6) and torque "
                "Mc = Pc*30e3/(pi*n) for milling. kc is given, or computed from the workpiece material group "
                "(kc1, mc table) at the mean chip thickness hm (from milling_chip_thickness).",
    inputs=[Input("radial_depth", "mm", "radial depth of cut / stepover ae", gt=0, aliases=("ae", "woc")),
            Input("axial_depth", "mm", "axial depth of cut ap", gt=0, aliases=("ap", "doc")),
            Input("feed_rate", "mm/min", "table feed vf", gt=0, max=1e6, aliases=("vf", "feed")),
            Input("spindle_speed", "rpm", "spindle speed n", gt=0, max=200000, aliases=("n", "rpm")),
            *_kc_inputs(),
            Input("mean_chip_thickness", "mm", "mean chip thickness hm (needed with material)", optional=True,
                  gt=0, max=5, aliases=("hm",)),
            Input("efficiency", "1", "spindle drive efficiency (for the motor power)", default=1.0,
                  default_note="1.0 = net power at the cutter (the Sandvik formula gives net power)", gt=0, max=1)],
    outputs=[Output("mrr", "cm^3/min", "metal removal rate Q"), Output("net_power", "kW", "net cutting power Pc"),
             Output("spindle_power", "kW", "spindle motor power Pc/efficiency"),
             Output("torque", "N*m", "spindle torque Mc"), Output("kc_used", "N/mm^2", "specific cutting force used")],
    formula=[("Q = ap * ae * vf / 1000  [cm^3/min]", SANDVIK_MILL),
             ("Pc = ae * ap * vf * kc / (60 * 10^6)  [kW]", SANDVIK_MILL),
             ("Mc = Pc * 30 * 10^3 / (pi * n)  [N*m]", SANDVIK_MILL), KC_FORMULA],
    assumptions=["sharp tool; kc from the table is a guidance value for the material group",
                 "steady cut; spindle efficiency given separately"],
    citations=[SANDVIK_MILL, SANDVIK_KC, KIENZLE],
    confidence="medium",
    accuracy="kc table values are tool-maker guidance values; real forces vary with tool geometry and wear",
    tags=["milling power", "cutting power", "spindle power", "torque", "metal removal rate", "mrr", "kc",
          "specific cutting force", "kw", "hp", "can my mill do this"],
    constraints=[_KC_OR_MAT,
                 Constraint("mean_chip_thickness is required with material",
                            lambda v: v["material"] is None or v["mean_chip_thickness"] is not None,
                            fix="give mean_chip_thickness (milling_chip_thickness gives hm)")],
    golden=[
        Golden({"radial_depth": "5 mm", "axial_depth": "10 mm", "feed_rate": "600 mm/min",
                "spindle_speed": "3000 rpm", "material": "steel_nonalloy_medc_annealed",
                "mean_chip_thickness": "0.1 mm"},
               {"mrr": 30.0, "kc_used": 2489.380361, "net_power": 1.244690181, "torque": 3.961971897},
               rel_tol=1e-8,
               source="hand: kc = 1500*0.1^-0.22 = 1500*1.6595869 = 2489.38 N/mm^2 (ISCAR group 2: kc1 1500, mc "
                      "0.22); Q = 10*5*600/1000 = 30 cm^3/min; Pc = 5*10*600*2489.38/60e6 = 1.24469 kW; "
                      "Mc = 1.24469*30000/(pi*3000) = 3.96197 N*m", kind="hand"),
        Golden({"radial_depth": "20 mm", "axial_depth": "2 mm", "feed_rate": "1000 mm/min",
                "spindle_speed": "5000 rpm", "kc": "800 N/mm^2", "efficiency": 0.8},
               {"mrr": 40.0, "net_power": 0.533333333, "spindle_power": 0.666666667}, rel_tol=1e-8,
               source="hand: Q = 2*20*1000/1000 = 40 cm^3/min; Pc = 20*2*1000*800/60e6 = 0.53333 kW; "
                      "/0.8 = 0.66667 kW", kind="hand"),
        Golden({"radial_depth": "5 mm", "axial_depth": "5 mm", "feed_rate": "300 mm/min",
                "spindle_speed": "2000 rpm", "material": "hardened_steel_55hrc", "mean_chip_thickness": "0.05 mm"},
               raises="RangeError", source="hardened group has no mc in the table -> refused (give kc)",
               kind="hand"),
    ],
)
def milling_power(radial_depth, axial_depth, feed_rate, spindle_speed, kc, material, rake_angle,
                  mean_chip_thickness, efficiency):
    if kc is None:
        kc = _kc_from_table(material, mean_chip_thickness, rake_angle)
    q = axial_depth * radial_depth * feed_rate / 1000.0
    pc = radial_depth * axial_depth * feed_rate * kc / 60e6
    mc = pc * 30e3 / (math.pi * spindle_speed)
    return {"mrr": q, "net_power": pc, "spindle_power": pc / efficiency, "torque": mc, "kc_used": kc}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="turning_power",
    title="Turning: cutting speed, metal removal rate, cutting force, power and torque",
    description="Lathe turning per the Sandvik formulas: vc = pi*Dm*n/1000, Q = vc*ap*fn, Pc = vc*ap*fn*kc/60e3, "
                "tangential cutting force Fc = kc*ap*fn and spindle torque. kc is given or computed from the "
                "material group at chip thickness h = fn*sin(kr).",
    inputs=[*_speed_inputs("diameter", "workpiece (machined) diameter Dm"),
            Input("depth_of_cut", "mm", "radial depth of cut ap", gt=0, max=100, aliases=("ap", "doc")),
            Input("feed", "mm/rev", "feed per revolution fn (accepts 'in/rev')", gt=0, max=10,
                  aliases=("fn", "feed_per_rev", "ipr")),
            Input("entering_angle", "deg", "entering angle kr of the insert", default="90 deg",
                  default_note="90 deg entering angle (chip thickness = feed)", gt=0, max=90, aliases=("kr",)),
            *_kc_inputs(),
            Input("efficiency", "1", "spindle drive efficiency (for the motor power)", default=1.0,
                  default_note="1.0 = net power at the cutting edge", gt=0, max=1)],
    outputs=[Output("cutting_speed", "m/min", "cutting speed vc"), Output("spindle_speed", "rpm", "spindle speed n"),
             Output("mrr", "cm^3/min", "metal removal rate Q"), Output("cutting_force", "N",
                                                                         "tangential cutting force Fc"),
             Output("net_power", "kW", "net cutting power Pc"), Output("spindle_power", "kW", "Pc/efficiency"),
             Output("torque", "N*m", "spindle torque Fc*Dm/2"), Output("kc_used", "N/mm^2", "kc used"),
             Output("chip_thickness", "mm", "chip thickness h = fn*sin(kr)")],
    formula=[("vc = Dm*pi*n/1000;  Q = vc*ap*fn [cm^3/min];  Pc = vc*ap*fn*kc/(60*10^3) [kW]", SANDVIK_TURN),
             "Fc = kc * ap * fn  [N];  M = Fc * Dm/2 = Pc*30e3/(pi*n)",
             ("h = fn * sin(kr)", SANDVIK_DRILL), KC_FORMULA],
    assumptions=["single-point turning, sharp insert", "kc table values are guidance values for the material group",
                 "Dm taken as the machined diameter (small depth relative to diameter)"],
    citations=[SANDVIK_TURN, SANDVIK_KC, KIENZLE],
    confidence="medium",
    accuracy="kc table values are tool-maker guidance values; real forces vary with tool geometry and wear",
    tags=["turning", "lathe", "cutting power", "cutting force", "metal removal rate", "mrr", "spindle power",
          "torque", "kc", "feed per rev", "depth of cut"],
    constraints=[Constraint.exactly(1, ["spindle_speed", "cutting_speed"]), _KC_OR_MAT],
    golden=[
        Golden({"diameter": "50 mm", "spindle_speed": "1000 rpm", "depth_of_cut": "2 mm", "feed": "0.2 mm/rev",
                "kc": "2000 N/mm^2"},
               {"cutting_speed": 157.0796327, "mrr": 62.83185307, "net_power": 2.094395102, "cutting_force": 800.0,
                "torque": 20.0}, rel_tol=1e-8,
               source="hand: vc = pi*50*1000/1000 = 157.0796 m/min; Q = 157.0796*2*0.2 = 62.83 cm^3/min; "
                      "Pc = 157.0796*2*0.2*2000/60000 = 2.0944 kW; Fc = 2000*2*0.2 = 800 N; M = 800*0.025 = 20 N*m",
               kind="hand"),
        Golden({"diameter": "40 mm", "cutting_speed": "150 m/min", "depth_of_cut": "1.5 mm", "feed": "0.25 mm/rev",
                "material": "stainless_austenitic_duplex"},
               {"spindle_speed": 1193.662073, "kc_used": 2836.942008, "net_power": 2.659633133,
                "cutting_force": 1063.853253}, rel_tol=1e-8,
               source="hand: kc = 2150*0.25^-0.20 = 2150*1.3195079 = 2836.94 N/mm^2 (ISCAR group 14); "
                      "n = 150000/(pi*40) = 1193.66 rpm; Pc = 150*1.5*0.25*2836.94/60000 = 2.6596 kW; "
                      "Fc = 2836.94*1.5*0.25 = 1063.85 N", kind="hand"),
    ],
)
def turning_power(diameter, spindle_speed, cutting_speed, depth_of_cut, feed, entering_angle, kc, material,
                  rake_angle, efficiency):
    vc, n = _vc_n(diameter, spindle_speed, cutting_speed)
    h = feed * math.sin(math.radians(entering_angle))
    if kc is None:
        kc = _kc_from_table(material, h, rake_angle)
    pc = vc * depth_of_cut * feed * kc / 60e3
    fc = kc * depth_of_cut * feed
    warnings = []
    if depth_of_cut > diameter / 4.0:
        warnings.append("depth of cut is large relative to the diameter: Dm should be the mean diameter of the cut")
    return {"cutting_speed": vc, "spindle_speed": n, "mrr": vc * depth_of_cut * feed, "cutting_force": fc,
            "net_power": pc, "spindle_power": pc / efficiency, "torque": fc * diameter / 2000.0, "kc_used": kc,
            "chip_thickness": h, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="drilling_power",
    title="Drilling: feed rate, metal removal rate, power, torque and thrust (Sandvik formulas)",
    description="Solid drilling with a two-flute drill per the Sandvik formulas: vf = fn*n, Q = Dc*fn*vc/4, "
                "Pc = fn*vc*Dc*kc/240e3, Mc = Pc*30e3/(pi*n) and feed (thrust) force Ff ~ 0.5*kc*(Dc/2)*fn*sin(kr). "
                "kc is given or computed from the material group at chip thickness (fn/2)*sin(kr).",
    inputs=[*_speed_inputs("diameter", "drill diameter Dc"),
            Input("feed", "mm/rev", "feed per revolution fn", gt=0, max=5, aliases=("fn", "feed_per_rev", "ipr")),
            Input("point_angle", "deg", "drill point angle (kr = point angle / 2)", default="140 deg",
                  default_note="140 deg point assumed (common on solid carbide drills); give 118 deg for a "
                               "standard HSS twist drill", min=60, max=180, aliases=("point",)),
            *_kc_inputs()],
    outputs=[Output("cutting_speed", "m/min", "cutting speed at the periphery vc"),
             Output("spindle_speed", "rpm", "spindle speed n"), Output("feed_rate", "mm/min", "penetration rate vf"),
             Output("mrr", "cm^3/min", "metal removal rate Q"), Output("net_power", "kW", "net power Pc"),
             Output("torque", "N*m", "drilling torque Mc"), Output("thrust", "N", "feed (thrust) force Ff"),
             Output("kc_used", "N/mm^2", "kc used")],
    formula=[("vf = fn*n;  Q = Dc*fn*vc/4 [cm^3/min];  Pc = fn*vc*Dc*kc/(240*10^3) [kW];  Mc = Pc*30*10^3/(pi*n)",
              SANDVIK_DRILL),
             ("Ff ~ 0.5 * kc * (Dc/2) * fn * sin(kr);  kc = kc1*(fz*sin kr)^-mc*(1 - gamma0/100), fz = fn/2",
              SANDVIK_DRILL), "kr = point_angle / 2"],
    assumptions=["solid drilling (no pilot hole) with a two-flute drill", "thrust estimate excludes the chisel "
                 "edge contribution beyond the Sandvik approximation"],
    citations=[SANDVIK_DRILL, SANDVIK_KC, KIENZLE],
    confidence="medium",
    accuracy="guidance values; thrust is an approximation (chisel edge, wear and point geometry change it)",
    tags=["drilling", "drill", "thrust", "torque", "drilling power", "feed rate", "penetration rate", "kc",
          "drill press", "cnc"],
    constraints=[Constraint.exactly(1, ["spindle_speed", "cutting_speed"]), _KC_OR_MAT],
    golden=[
        Golden({"diameter": "10 mm", "cutting_speed": "80 m/min", "feed": "0.2 mm/rev", "kc": "2000 N/mm^2"},
               {"spindle_speed": 2546.479089, "feed_rate": 509.2958179, "mrr": 40.0, "net_power": 1.333333333,
                "torque": 5.0, "thrust": 939.6926208}, rel_tol=1e-8,
               source="hand: n = 80000/(pi*10) = 2546.48 rpm; vf = 0.2*2546.48 = 509.30 mm/min; Q = 10*0.2*80/4 "
                      "= 40 cm^3/min; Pc = 0.2*80*10*2000/240000 = 1.3333 kW; Mc = 1.3333*30000/(pi*2546.48) = "
                      "5.0 N*m; Ff = 0.5*2000*5*0.2*sin(70 deg) = 939.69 N", kind="hand"),
        Golden({"diameter": "6.8 mm", "spindle_speed": "1500 rpm", "feed": "0.12 mm/rev", "point_angle": "118 deg",
                "material": "steel_lowalloy_annealed"},
               {"kc_used": 3618.314516, "net_power": 0.394216934, "thrust": 632.7061808}, rel_tol=1e-7,
               source="hand: h = 0.06*sin(59 deg) = 0.0514300 mm; kc = 1775*0.05143^-0.24 = 3618.31 N/mm^2 "
                      "(ISCAR group 6: kc1 1775, mc 0.24); vc = pi*6.8*1500/1000 = 32.044 m/min; "
                      "Pc = 0.12*32.044*6.8*3618.31/240000 = 0.39422 kW; Ff = 0.5*3618.31*3.4*0.12*sin(59 deg) = "
                      "632.71 N", kind="hand"),
    ],
)
def drilling_power(diameter, spindle_speed, cutting_speed, feed, point_angle, kc, material, rake_angle):
    vc, n = _vc_n(diameter, spindle_speed, cutting_speed)
    skr = math.sin(math.radians(point_angle / 2.0))
    if kc is None:
        kc = _kc_from_table(material, feed / 2.0 * skr, rake_angle)
    pc = feed * vc * diameter * kc / 240e3
    return {"cutting_speed": vc, "spindle_speed": n, "feed_rate": feed * n, "mrr": diameter * feed * vc / 4.0,
            "net_power": pc, "torque": pc * 30e3 / (math.pi * n), "thrust": 0.5 * kc * diameter / 2.0 * feed * skr,
            "kc_used": kc}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="machining_time",
    title="Machining (cutting) time for a pass: length / feed rate, with passes and allowance",
    description="Cutting time t = (L + allowance)/vf x passes, with vf the table feed, or vf = fn*n from feed per "
                "revolution and spindle speed (turning, drilling).",
    inputs=[Input("cut_length", "mm", "length of cut per pass", gt=0, aliases=("length", "lm")),
            Input("feed_rate", "mm/min", "feed rate vf (or give feed_per_rev and spindle_speed)", optional=True,
                  gt=0, aliases=("vf",)),
            Input("feed_per_rev", "mm/rev", "feed per revolution fn", optional=True, gt=0, aliases=("fn", "feed")),
            Input("spindle_speed", "rpm", "spindle speed n", optional=True, gt=0, aliases=("n", "rpm")),
            Input("allowance", "mm", "approach + overtravel added to each pass", default="0 mm",
                  default_note="0 = no approach/overtravel", min=0),
            Input("passes", "1", "number of passes", default=1, default_note="single pass", integer=True, min=1,
                  max=100000)],
    outputs=[Output("time", "min", "total cutting time"), Output("feed_rate", "mm/min", "feed rate used")],
    formula=[("Tc = lm / (fn * n)  (turning);  Tc = lm / vf  (drilling)", SANDVIK_TURN),
             "t = (L + allowance) / vf * passes"],
    assumptions=["constant feed rate; rapid moves and tool changes not included"],
    citations=[SANDVIK_TURN, SANDVIK_DRILL],
    confidence="high",
    tags=["machining time", "cycle time", "cutting time", "how long", "feed rate", "passes"],
    constraints=[Constraint("give feed_rate, or feed_per_rev and spindle_speed",
                            lambda v: (v["feed_rate"] is not None) != (v["feed_per_rev"] is not None
                                                                      and v["spindle_speed"] is not None)
                            and (v["feed_rate"] is None or (v["feed_per_rev"] is None and v["spindle_speed"] is None)),
                            fix="give either feed_rate (mm/min) or both feed_per_rev and spindle_speed")],
    golden=[
        Golden({"cut_length": "120 mm", "feed_per_rev": "0.25 mm/rev", "spindle_speed": "800 rpm"},
               {"feed_rate": 200.0, "time": 0.6}, rel_tol=1e-9,
               source="hand: vf = 0.25*800 = 200 mm/min; t = 120/200 = 0.6 min", kind="hand"),
        Golden({"cut_length": "300 mm", "feed_rate": "500 mm/min", "allowance": "10 mm", "passes": 3},
               {"time": 1.86}, rel_tol=1e-9, source="hand: t = (300 + 10)/500*3 = 1.86 min", kind="hand"),
    ],
)
def machining_time(cut_length, feed_rate, feed_per_rev, spindle_speed, allowance, passes):
    if feed_rate is None:
        feed_rate = feed_per_rev * spindle_speed
    return {"time": (cut_length + allowance) / feed_rate * passes, "feed_rate": feed_rate}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="turning_surface_finish",
    title="Turning surface finish (theoretical Ra, Rt) from feed and nose radius, or feed for an Ra",
    description="Ideal (kinematic) roughness of a turned surface from the feed per revolution f and tool nose "
                "radius r: peak-to-valley Rt = f^2/(8r), Ra = f^2/(18*sqrt(3)*r) (exact for the parabolic "
                "cusp, ~ f^2/(31.2 r)) and the common approximation Ra ~ f^2/(32 r); or the feed that gives a "
                "target Ra.",
    inputs=[Input("feed", "mm/rev", "feed per revolution f", optional=True, gt=0, max=5, aliases=("fn", "f")),
            Input("nose_radius", "mm", "tool nose (corner) radius r", gt=0, max=25, aliases=("r", "re", "radius")),
            Input("target_ra", "um", "wanted arithmetic mean roughness Ra", optional=True, gt=0, max=100,
                  aliases=("ra",))],
    outputs=[Output("feed", "mm/rev", "feed per revolution"),
             Output("rt", "um", "theoretical peak-to-valley height Rt = f^2/(8r)"),
             Output("ra", "um", "theoretical Ra = f^2/(18*sqrt(3)*r)"),
             Output("ra_approx", "um", "approximation Ra = f^2/(32 r)")],
    formula=["Rt = f^2 / (8 r)  (cusp height of a circular nose)",
             ("Ra_ideal ~ f^2 / (32 r)", groover("Sec. 24.2 (surface finish: ideal roughness Ri = f^2/(32 NR))")),
             "Ra = f^2 / (18*sqrt(3)*r)  (Ra of the parabolic cusp y = x^2/(2r) over one feed; derivation in notes)"],
    assumptions=["ideal kinematic finish: sharp tool, f < r, no built-up edge, vibration or tearing",
                 "real Ra is typically higher (material, speed and tool condition)"],
    citations=[groover("Sec. 24.2 (tolerances and surface finish: ideal surface roughness)")],
    confidence="medium",
    accuracy="ideal (lower-bound) kinematic roughness; measured Ra is usually higher (built-up edge, vibration)",
    notes=["Ra derivation: cusp y = x^2/(2r) on -f/2..f/2 has mean f^2/(24r); integrating |y - mean| gives "
           "Ra = f^2/(18*sqrt(3)*r) = 0.03208 f^2/r; Rt = f^2/(8r); Ra/Rt = 4/(9*sqrt(3)) = 0.2566."],
    tags=["surface finish", "surface roughness", "ra", "rt", "rz", "nose radius", "feed", "turning", "lathe"],
    constraints=[Constraint.exactly(1, ["feed", "target_ra"])],
    golden=[
        Golden({"feed": "0.2 mm/rev", "nose_radius": "0.8 mm"},
               {"rt": 6.25, "ra": 1.603750748, "ra_approx": 1.5625}, rel_tol=1e-8,
               source="hand: Rt = 0.2^2/(8*0.8) = 0.00625 mm = 6.25 um; Ra = 0.04/(18*1.7320508*0.8) = "
                      "0.0016038 mm = 1.6038 um; f^2/(32r) = 0.04/25.6 = 1.5625 um", kind="hand"),
        Golden({"nose_radius": "0.4 mm", "target_ra": "0.8 um"}, {"feed": 0.099882995}, rel_tol=1e-8,
               source="hand: f = sqrt(0.0008*18*sqrt(3)*0.4) = sqrt(0.0099766) = 0.099883 mm/rev", kind="hand"),
    ],
)
def turning_surface_finish(feed, nose_radius, target_ra):
    k = 18.0 * math.sqrt(3.0)
    if feed is None:
        feed = math.sqrt(target_ra / 1000.0 * k * nose_radius)
    warnings = []
    if feed > nose_radius:
        warnings.append("feed exceeds the nose radius: the cusp model no longer applies")
    return {"feed": feed, "rt": feed ** 2 / (8.0 * nose_radius) * 1000.0,
            "ra": feed ** 2 / (k * nose_radius) * 1000.0, "ra_approx": feed ** 2 / (32.0 * nose_radius) * 1000.0,
            "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
_TAYLOR = cite(TAYLOR1907, "tool-life law v*T^n = C")
_TAYLOR_G = groover("Sec. 23.1 (tool life: Taylor tool life equation v*T^n = C)")


@calculator(
    id="taylor_tool_life",
    title="Taylor tool life: tool life at a cutting speed, or speed for a wanted tool life",
    description="Taylor tool-life equation v*T^n = C: tool life T (minutes) at cutting speed v, or the cutting "
                "speed that gives a wanted tool life, from the exponent n and constant C (C = speed for a 1-minute "
                "life). Fit n and C from two tests with taylor_constants_from_tests.",
    inputs=[Input("taylor_n", "1", "Taylor exponent n", gt=0, lt=1, aliases=("n",)),
            Input("taylor_c", "m/min", "Taylor constant C (speed for 1 min tool life)", gt=0, aliases=("c",)),
            Input("cutting_speed", "m/min", "cutting speed v", optional=True, gt=0, aliases=("vc", "v")),
            Input("tool_life", "min", "tool life T", optional=True, gt=0, aliases=("t", "life"))],
    outputs=[Output("cutting_speed", "m/min", "cutting speed v"), Output("tool_life", "min", "tool life T")],
    formula=[("v * T^n = C", _TAYLOR), ("T = (C/v)^(1/n);  v = C / T^n", _TAYLOR_G)],
    assumptions=["C and n were determined for the same tool, work material, feed and depth of cut",
                 "within the speed range of the tests (the law is empirical)"],
    citations=[_TAYLOR, _TAYLOR_G],
    confidence="high",
    tags=["tool life", "taylor", "tool wear", "cutting speed", "insert life", "how long will the tool last"],
    constraints=[Constraint.exactly(1, ["cutting_speed", "tool_life"])],
    golden=[
        Golden({"taylor_n": 0.25, "taylor_c": "400 m/min", "cutting_speed": "200 m/min"}, {"tool_life": 16.0},
               rel_tol=1e-9, source="hand: T = (400/200)^(1/0.25) = 2^4 = 16 min", kind="hand"),
        Golden({"taylor_n": 0.25, "taylor_c": "400 m/min", "tool_life": "30 min"}, {"cutting_speed": 170.9148026},
               rel_tol=1e-9, source="hand: v = 400/30^0.25 = 400/2.3403473 = 170.9148 m/min", kind="hand"),
    ],
)
def taylor_tool_life(taylor_n, taylor_c, cutting_speed, tool_life):
    if tool_life is None:
        tool_life = (taylor_c / cutting_speed) ** (1.0 / taylor_n)
    else:
        cutting_speed = taylor_c / tool_life ** taylor_n
    return {"cutting_speed": cutting_speed, "tool_life": tool_life}


@calculator(
    id="taylor_constants_from_tests",
    title="Taylor tool-life constants n and C from two tool-life tests",
    description="Exponent n = ln(v1/v2)/ln(T2/T1) and constant C = v1*T1^n of the Taylor equation v*T^n = C from "
                "two tool-life tests at different cutting speeds.",
    inputs=[Input("speed_1", "m/min", "cutting speed of test 1", gt=0), Input("life_1", "min", "tool life of test 1",
                                                                            gt=0),
            Input("speed_2", "m/min", "cutting speed of test 2", gt=0), Input("life_2", "min", "tool life of test 2",
                                                                            gt=0)],
    outputs=[Output("taylor_n", "1", "Taylor exponent n"), Output("taylor_c", "m/min", "Taylor constant C")],
    formula=[("n = ln(v1/v2) / ln(T2/T1);  C = v1 * T1^n", _TAYLOR_G)],
    assumptions=["both tests with the same tool, material, feed, depth and wear criterion"],
    citations=[_TAYLOR, _TAYLOR_G],
    confidence="high",
    tags=["taylor", "tool life", "tool life test", "taylor exponent", "fit"],
    constraints=[Constraint("speeds and lives differ", lambda v: v["speed_1"] != v["speed_2"]
                            and v["life_1"] != v["life_2"], fix="use two tests at different speeds")],
    golden=[
        Golden({"speed_1": "160 m/min", "life_1": "5 min", "speed_2": "100 m/min", "life_2": "41 min"},
               {"taylor_n": 0.223371513, "taylor_c": 229.2186603}, rel_tol=1e-8,
               source="hand: n = ln(160/100)/ln(41/5) = 0.4700036/2.1041342 = 0.2233715; C = 160*5^0.2233715 = "
                      "229.2187 m/min", kind="hand"),
        Golden({"speed_1": "200 m/min", "life_1": "16 min", "speed_2": "400 m/min", "life_2": "1 min"},
               {"taylor_n": 0.25, "taylor_c": 400.0}, rel_tol=1e-9,
               source="hand: n = ln(200/400)/ln(1/16) = 0.25; C = 200*16^0.25 = 400 m/min", kind="hand"),
        Golden({"speed_1": "100 m/min", "life_1": "5 min", "speed_2": "160 m/min", "life_2": "10 min"},
               raises="RangeError", source="higher speed with longer life gives n < 0 -> refused", kind="hand"),
    ],
)
def taylor_constants_from_tests(speed_1, life_1, speed_2, life_2):
    n = math.log(speed_1 / speed_2) / math.log(life_2 / life_1)
    if not 0.0 < n < 1.0:
        raise RangeError(f"fitted Taylor exponent n = {n:.4g} is outside 0..1: tool life must fall as speed rises",
                         fix="check that each speed is paired with its own tool life")
    return {"taylor_n": n, "taylor_c": speed_1 * life_1 ** n}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="economic_cutting_speed",
    title="Economic cutting speed: tool life and speed for minimum cost and maximum production rate",
    description="Machining economics with the Taylor equation: tool life for maximum production rate "
                "T = (1/n - 1)*Tt, and for minimum cost per part T = (1/n - 1)*(Tt + Ct/Co), with the "
                "corresponding cutting speeds v = C/T^n.",
    inputs=[Input("taylor_n", "1", "Taylor exponent n", gt=0, lt=1, aliases=("n",)),
            Input("taylor_c", "m/min", "Taylor constant C", gt=0, aliases=("c",)),
            Input("tool_change_time", "min", "time to change a tool / index an insert Tt", gt=0,
                  aliases=("tt",)),
            Input("tool_cost", "USD", "cost per cutting edge Ct (insert cost / edges + grinding)", min=0,
                  aliases=("ct",)),
            Input("machine_rate", "USD/h", "machine + operator rate Co", gt=0, aliases=("co",))],
    outputs=[Output("tool_life_max_production", "min", "tool life for maximum production rate"),
             Output("speed_max_production", "m/min", "cutting speed for maximum production rate"),
             Output("tool_life_min_cost", "min", "tool life for minimum cost"),
             Output("speed_min_cost", "m/min", "cutting speed for minimum cost")],
    formula=[("T_maxP = (1/n - 1) * Tt;  T_minC = (1/n - 1) * (Tt + Ct/Co);  v = C / T^n",
              groover("Sec. 24.3.2 (optimizing cutting speed: maximum production rate and minimum cost)"))],
    assumptions=["Taylor equation valid over the speed range", "tool change time and cost per edge are constant",
                 "handling time does not depend on the cutting speed"],
    citations=[groover("Sec. 24.3.2 (optimizing cutting speed)"), _TAYLOR],
    confidence="high",
    tags=["machining economics", "optimum cutting speed", "minimum cost", "maximum production", "tool life",
          "gilbert"],
    golden=[
        Golden({"taylor_n": 0.25, "taylor_c": "500 m/min", "tool_change_time": "2 min", "tool_cost": "4 USD",
                "machine_rate": "60 USD/h"},
               {"tool_life_max_production": 6.0, "speed_max_production": 319.4715521, "tool_life_min_cost": 18.0,
                "speed_min_cost": 242.7458859}, rel_tol=1e-8,
               source="hand: (1/0.25 - 1) = 3; T_maxP = 3*2 = 6 min, v = 500/6^0.25 = 319.47 m/min; Co = 1 USD/min, "
                      "T_minC = 3*(2 + 4/1) = 18 min, v = 500/18^0.25 = 242.75 m/min", kind="hand"),
        Golden({"taylor_n": 0.5, "taylor_c": "100 m/min", "tool_change_time": "1 min", "tool_cost": "0 USD",
                "machine_rate": "30 USD/h"},
               {"tool_life_min_cost": 1.0, "speed_min_cost": 100.0}, rel_tol=1e-9,
               source="hand: (1/0.5 - 1) = 1; T = 1*(1 + 0) = 1 min; v = 100/1^0.5 = 100 m/min", kind="hand"),
    ],
)
def economic_cutting_speed(taylor_n, taylor_c, tool_change_time, tool_cost, machine_rate):
    k = 1.0 / taylor_n - 1.0
    t_p = k * tool_change_time
    t_c = k * (tool_change_time + tool_cost / (machine_rate / 60.0))
    return {"tool_life_max_production": t_p, "speed_max_production": taylor_c / t_p ** taylor_n,
            "tool_life_min_cost": t_c, "speed_min_cost": taylor_c / t_c ** taylor_n}


# ------------------------------------------------------------------------------------------------------------
_MERCHANT = cite(MERCHANT1945, "orthogonal cutting model; shear angle relation phi = 45 + alpha/2 - beta/2")
_ORTHO = groover("Secs. 21.2-21.3 (orthogonal cutting model, chip thickness ratio, forces, Merchant equation)")


@calculator(
    id="merchant_orthogonal_cutting",
    title="Orthogonal cutting (Merchant): shear angle, friction, shear stress from test data",
    description="Orthogonal metal-cutting analysis from a test: chip ratio r = t0/tc, shear plane angle, shear "
                "strain, friction force and coefficient on the rake face, shear force and shear stress on the shear "
                "plane, specific cutting energy, and the Merchant-predicted shear angle 45 + alpha/2 - beta/2.",
    inputs=[Input("rake_angle", "deg", "tool rake angle alpha", min=-30, max=45, aliases=("alpha",)),
            Input("uncut_thickness", "mm", "uncut chip thickness t0 (feed in orthogonal turning)", gt=0,
                  aliases=("t0", "feed")),
            Input("chip_thickness", "mm", "measured chip thickness tc", gt=0, aliases=("tc",)),
            Input("width", "mm", "width of cut w", gt=0, aliases=("w",)),
            Input("cutting_force", "N", "cutting force Fc (in the cutting direction)", gt=0, aliases=("fc",)),
            Input("thrust_force", "N", "thrust force Ft (normal to the cutting direction)", aliases=("ft",))],
    outputs=[Output("chip_ratio", "1", "chip thickness ratio r = t0/tc"),
             Output("shear_angle", "deg", "shear plane angle phi"),
             Output("shear_strain", "1", "shear strain tan(phi - alpha) + cot(phi)"),
             Output("friction_force", "N", "friction force on the rake face F"),
             Output("normal_force", "N", "normal force on the rake face N"),
             Output("friction_coefficient", "1", "mu = F/N"), Output("friction_angle", "deg", "beta = atan(mu)"),
             Output("shear_force", "N", "shear force on the shear plane Fs"),
             Output("shear_stress", "MPa", "shear stress tau = Fs/As, As = t0*w/sin(phi)"),
             Output("merchant_shear_angle", "deg", "Merchant prediction 45 + alpha/2 - beta/2"),
             Output("specific_energy", "J/mm^3", "specific cutting energy u = Fc/(t0*w)")],
    formula=[("tan(phi) = r*cos(alpha) / (1 - r*sin(alpha))", _ORTHO), ("gamma = tan(phi - alpha) + cot(phi)", _ORTHO),
             ("F = Fc*sin(alpha) + Ft*cos(alpha);  N = Fc*cos(alpha) - Ft*sin(alpha);  mu = F/N", _ORTHO),
             ("Fs = Fc*cos(phi) - Ft*sin(phi);  tau = Fs*sin(phi)/(t0*w)", _ORTHO),
             ("phi_M = 45 deg + alpha/2 - beta/2", _MERCHANT), "u = Fc / (t0 * w)"],
    assumptions=["orthogonal (2-D) cutting, sharp tool, continuous chip", "shear on a single thin shear plane"],
    citations=[_ORTHO, _MERCHANT],
    confidence="high",
    tags=["merchant", "orthogonal cutting", "shear angle", "chip ratio", "cutting force", "friction angle",
          "shear stress", "metal cutting theory"],
    constraints=[Constraint("chip_thickness > uncut_thickness", lambda v: v["chip_thickness"] > v["uncut_thickness"],
                            fix="a metal chip is thicker than the uncut layer (r < 1); check the two thicknesses")],
    golden=[
        Golden({"rake_angle": "10 deg", "uncut_thickness": "0.5 mm", "chip_thickness": "1.125 mm",
                "width": "3 mm", "cutting_force": "1559 N", "thrust_force": "1271 N"},
               {"chip_ratio": 0.444444444, "shear_angle": 25.3748522, "shear_strain": 2.3833566,
                "friction_force": 1522.40816, "normal_force": 1314.60845, "friction_coefficient": 1.15806966,
                "friction_angle": 49.1891975, "shear_force": 863.920520, "shear_stress": 246.815531,
                "merchant_shear_angle": 25.4054013, "specific_energy": 1.03933333}, rel_tol=1e-7,
               source="hand: r = 0.5/1.125 = 0.444444; tan(phi) = 0.444444*cos10/(1 - 0.444444*sin10) = 0.4742972 "
                      "-> phi = 25.37485 deg; gamma = tan(15.37485) + cot(25.37485) = 0.2749737 + 2.1083829 = "
                      "2.3833566; F = 1559*sin10 + 1271*cos10 = 1522.408 N; N = 1559*cos10 - 1271*sin10 = "
                      "1314.608 N; mu = 1.158070, beta = 49.18920 deg; Fs = 1559*cos(phi) - 1271*sin(phi) = "
                      "863.9205 N; As = 0.5*3/sin(phi) = 3.500268 mm^2; tau = 246.8155 MPa; "
                      "phi_M = 45 + 5 - 24.5946 = 25.4054 deg; u = 1559/1.5 = 1039.33 N/mm^2", kind="hand"),
        Golden({"rake_angle": "0 deg", "uncut_thickness": "0.2 mm", "chip_thickness": "0.4 mm", "width": "2 mm",
                "cutting_force": "400 N", "thrust_force": "200 N"},
               {"chip_ratio": 0.5, "shear_angle": 26.56505118, "friction_coefficient": 0.5,
                "friction_force": 200.0, "normal_force": 400.0, "specific_energy": 1.0}, rel_tol=1e-8,
               source="hand: alpha = 0: tan(phi) = r = 0.5 -> phi = 26.565 deg; F = Ft = 200 N, N = Fc = 400 N, "
                      "mu = 0.5; u = 400/(0.2*2) = 1000 N/mm^2 = 1000 N*mm/mm^3 = 1 J/mm^3", kind="hand"),
    ],
)
def merchant_orthogonal_cutting(rake_angle, uncut_thickness, chip_thickness, width, cutting_force, thrust_force):
    a = math.radians(rake_angle)
    r = uncut_thickness / chip_thickness
    phi = math.atan(r * math.cos(a) / (1.0 - r * math.sin(a)))
    f = cutting_force * math.sin(a) + thrust_force * math.cos(a)
    nf = cutting_force * math.cos(a) - thrust_force * math.sin(a)
    if nf <= 0:
        raise RangeError("the normal force on the rake face is not positive for these forces and rake angle",
                         fix="check the force directions (Fc along the cut, Ft normal to it) and the rake angle")
    mu = f / nf
    beta = math.atan(mu)
    fs = cutting_force * math.cos(phi) - thrust_force * math.sin(phi)
    tau = fs * math.sin(phi) / (uncut_thickness * width)
    return {"chip_ratio": r, "shear_angle": math.degrees(phi), "shear_strain": math.tan(phi - a) + 1.0 / math.tan(phi),
            "friction_force": f, "normal_force": nf, "friction_coefficient": mu, "friction_angle": math.degrees(beta),
            "shear_force": fs, "shear_stress": tau,
            "merchant_shear_angle": 45.0 + rake_angle / 2.0 - math.degrees(beta) / 2.0,
            "specific_energy": cutting_force / (uncut_thickness * width) / 1000.0}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="tapping_feed_rate",
    title="Tapping / thread feed rate: feed = pitch x rpm (rigid tapping, threading)",
    description="Feed rate for rigid tapping, thread milling along the axis, or single-point threading: the tool "
                "advances one pitch (lead) per revolution, vf = P*n. Give the pitch in mm (metric) or as a length "
                "per thread for inch threads (e.g. 1/20 in for 20 TPI = '1.27 mm').",
    inputs=[Input("pitch", "mm", "thread pitch (lead for multi-start threads) per revolution", gt=0, max=50,
                  aliases=("p", "lead")),
            Input("spindle_speed", "rpm", "spindle speed n", gt=0, max=100000, aliases=("n", "rpm"))],
    outputs=[Output("feed_rate", "mm/min", "axial feed rate vf = P*n"),
             Output("feed_per_rev", "mm/rev", "feed per revolution = pitch")],
    formula=[("vf = fn * n with fn = pitch (one lead per revolution)", SANDVIK_DRILL)],
    assumptions=["synchronised (rigid) tapping; floating holders tolerate small mismatch"],
    citations=[SANDVIK_DRILL],
    confidence="high",
    tags=["tapping", "rigid tapping", "thread feed", "pitch", "g84", "threading", "feed rate", "tap"],
    golden=[
        Golden({"pitch": "1.5 mm", "spindle_speed": "600 rpm"}, {"feed_rate": 900.0, "feed_per_rev": 1.5},
               rel_tol=1e-9, source="hand: vf = 1.5*600 = 900 mm/min (M10 coarse)", kind="hand"),
        Golden({"pitch": "0.05 in", "spindle_speed": "500 rpm"}, {"feed_rate": 635.0}, rel_tol=1e-9,
               source="hand: 20 TPI -> P = 1/20 in = 1.27 mm; vf = 1.27*500 = 635 mm/min = 25 in/min", kind="hand"),
    ],
)
def tapping_feed_rate(pitch, spindle_speed):
    return {"feed_rate": pitch * spindle_speed, "feed_per_rev": pitch}


# ------------------------------------------------------------------------------------------------------------
_SAGITTA = cite("E. W. Weisstein, Sagitta, MathWorld - A Wolfram Web Resource, accessed 2026",
                "h = R - sqrt(R^2 - a^2/4) for chord a", url="https://mathworld.wolfram.com/Sagitta.html")


@calculator(
    id="ballnose_scallop",
    title="Ball-nose end mill scallop (cusp) height <-> stepover, effective cutting diameter",
    description="Scallop (cusp) height left between parallel passes of a ball-nose (or bull-nose corner radius) "
                "cutter on a flat surface: h = R - sqrt(R^2 - (ae/2)^2), or the stepover ae = 2*sqrt(h*(2R - h)) "
                "for a wanted scallop; plus the effective cutting diameter at axial depth ap (for the cutting "
                "speed of a ball nose).",
    inputs=[Input("tool_diameter", "mm", "ball diameter (2 x corner radius for a bull-nose)", gt=0, max=200,
                  aliases=("diameter", "dc")),
            Input("stepover", "mm", "stepover between passes ae", optional=True, gt=0, aliases=("ae",)),
            Input("scallop_height", "mm", "wanted scallop (cusp) height h", optional=True, gt=0,
                  aliases=("cusp", "scallop", "h")),
            Input("axial_depth", "mm", "axial depth of cut ap of the ball (for the effective diameter)",
                  default="0 mm", default_note="0 = only the scallop is calculated (effective diameter = 0)",
                  min=0, aliases=("ap",))],
    outputs=[Output("stepover", "mm", "stepover ae"), Output("scallop_height", "mm", "scallop height h"),
             Output("effective_diameter", "mm", "effective cutting diameter 2*sqrt(ap*(D - ap)) (0 if ap = 0)")],
    formula=[("h = R - sqrt(R^2 - (ae/2)^2)  (sagitta of the ball arc over chord ae)", _SAGITTA),
             "ae = 2*sqrt(h*(2R - h))", ("D_eff = 2*sqrt(ap*(D - ap))  (chord of the ball at depth ap)", _SAGITTA)],
    assumptions=["flat surface, tool axis normal to it", "perfect ball profile, no runout"],
    citations=[_SAGITTA],
    confidence="high",
    tags=["scallop", "cusp height", "stepover", "ball nose", "ball end mill", "surface finish", "3d milling",
          "finishing", "effective diameter"],
    constraints=[Constraint.exactly(1, ["stepover", "scallop_height"]),
                 Constraint("stepover < tool_diameter", lambda v: v["stepover"] is None
                            or v["stepover"] < v["tool_diameter"], fix="the stepover must be below the diameter"),
                 Constraint("scallop_height < tool radius", lambda v: v["scallop_height"] is None
                            or v["scallop_height"] < v["tool_diameter"] / 2.0, fix="the scallop must be below R"),
                 Constraint("axial_depth <= tool radius", lambda v: v["axial_depth"] <= v["tool_diameter"] / 2.0,
                            fix="beyond ap = R the ball cuts with its full diameter")],
    golden=[
        Golden({"tool_diameter": "10 mm", "stepover": "1 mm"}, {"scallop_height": 0.0250628145}, rel_tol=1e-8,
               source="hand: h = 5 - sqrt(25 - 0.25) = 5 - 4.9749372 = 0.0250628 mm", kind="hand"),
        Golden({"tool_diameter": "6 mm", "scallop_height": "0.005 mm", "axial_depth": "0.5 mm"},
               {"stepover": 0.346265794, "effective_diameter": 3.316624790}, rel_tol=1e-8,
               source="hand: ae = 2*sqrt(0.005*(6 - 0.005)) = 2*sqrt(0.029975) = 0.3462658 mm; D_eff = "
                      "2*sqrt(0.5*5.5) = 2*1.6583124 = 3.3166248 mm", kind="hand"),
    ],
)
def ballnose_scallop(tool_diameter, stepover, scallop_height, axial_depth):
    r = tool_diameter / 2.0
    if scallop_height is None:
        scallop_height = r - math.sqrt(r * r - (stepover / 2.0) ** 2)
    else:
        stepover = 2.0 * math.sqrt(scallop_height * (2.0 * r - scallop_height))
    deff = 2.0 * math.sqrt(axial_depth * (tool_diameter - axial_depth)) if axial_depth > 0 else 0.0
    return {"stepover": stepover, "scallop_height": scallop_height, "effective_diameter": deff}
