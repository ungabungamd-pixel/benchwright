"""PCB trace current capacity (IPC-2221), DC resistance, copper weight, fusing current and trace inductance."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, convert

from ._common import (ALPHA_CU_20C, CITE_AN905_COPPER, CITE_CU_K, CITE_IEC60028, CITE_OHM,
                      GROVER1946, IPC2221B, MIL_PER_OZ, RHO_CU_20C, RHO_MASS_CU, STAUFFACHER1928,
                      copper_resistivity, thickness_from)

IPC2221_CURRENT = cite(IPC2221B, "Sec. 6.2 (conductor current-carrying capacity) and Fig. 6-4 (conductor sizing "
                                 "charts); chart fit I = k * dT^0.44 * A^0.725 with A in mil^2, k = 0.048 for "
                                 "external and 0.024 for internal conductors")

_LAYER = {"external": "outer-layer trace (IPC-2221 k = 0.048)",
          "internal": "inner-layer trace (IPC-2221 k = 0.024, half the external current for equal rise)"}
_K = {"external": 0.048, "internal": 0.024}

_THICKNESS_HELP = ("copper thickness (give this OR copper_weight); 1 oz/ft^2 copper = 1.4 mil = 35.56 um "
                   "nominal, 0.5 oz = 0.7 mil, 2 oz = 2.8 mil")
_WEIGHT_HELP = ("copper weight per area (give this OR thickness), e.g. '1 oz/ft^2' for '1 oz copper'; converted "
                "at 1.4 mil per oz/ft^2 (AN-905 standard cladding)")
_WEIGHT_FIX = "write the copper weight per area, e.g. '1 oz/ft^2', or give thickness instead (e.g. '35 um')"
_ONE_COPPER = Constraint.exactly(1, ["thickness", "copper_weight"],
                                 fix="give exactly one of thickness (e.g. '35 um') or copper_weight (e.g. '1 oz/ft^2')")


# ================================================================================================
@calculator(
    id="trace_current_ipc2221",
    title="PCB trace current capacity, width or temperature rise (IPC-2221)",
    description="IPC-2221 conductor sizing: give any two of current, trace width and allowed temperature rise "
                "(plus copper thickness or weight and the layer) and the third is calculated. Use it for "
                "'how wide a trace for 3 A', 'how much current can a 20 mil trace carry', 'how hot will this "
                "trace get'. Conservative legacy method; IPC-2152 (2009) charts supersede it.",
    inputs=[
        Input("current", "A", "DC (or RMS) current in the trace; omit to calculate it", optional=True, gt=0,
              max=35, range_note="IPC-2221 Fig. 6-4 charts end at 35 A",
              fix="split the current over parallel traces or a copper pour"),
        Input("width", "mil", "trace width; omit to calculate it", optional=True, gt=0),
        Input("temp_rise", "delta_K", "allowed temperature rise of the trace above ambient (a DIFFERENCE, e.g. "
              "'10 K' or '10 delta_degC'); omit to calculate it", optional=True, gt=0, max=100, soft_min=10,
              soft_note="the lowest IPC-2221 chart curve is a 10 degC rise; below it the fit is extrapolated",
              range_note="IPC-2221 charts cover temperature rises up to 100 degC"),
        Input("thickness", "mil", _THICKNESS_HELP, optional=True, min=0.7, max=4.2,
              range_note="IPC-2221 charts cover 0.5 to 3 oz/ft^2 copper = 0.7 to 4.2 mil (17.78 to 106.68 um) at "
                         "1.4 mil per oz/ft^2, the same limits as copper_weight",
              fix="IPC-2221 does not cover thinner or heavier copper: use IPC-2152 data or thermal simulation"),
        Input("copper_weight", "oz/ft^2", _WEIGHT_HELP, optional=True, min=0.5, max=3,
              range_note="IPC-2221 charts cover 0.5 to 3 oz/ft^2 copper", fix=_WEIGHT_FIX),
        Input("layer", description="external (outer layer) or internal (inner layer)", choices=_LAYER),
    ],
    outputs=[
        Output("current", "A", "trace current"),
        Output("width", "mm", "trace width"),
        Output("width_mil", "mil", "trace width in mil"),
        Output("temp_rise", "delta_K", "temperature rise above ambient"),
        Output("area", "mil^2", "copper cross-section A = width * thickness"),
        Output("thickness_used", "um", "copper thickness used"),
        Output("k_used", "1", "IPC-2221 constant k used (0.048 external, 0.024 internal)"),
    ],
    formula=["I = k * dT^0.44 * A^0.725   (I in A, dT in degC, A in mil^2)",
             "k = 0.048 (external layer), 0.024 (internal layer)",
             "A = w * t;  w = A / t;  dT = (I / (k * A^0.725))^(1/0.44);  A = (I / (k * dT^0.44))^(1/0.725)",
             ("t = 1.4 mil per oz/ft^2 when copper_weight is given", CITE_AN905_COPPER)],
    assumptions=["steady DC (or RMS) current in a single isolated trace", "IPC-2221 chart conditions (still "
                 "air, standard FR-4 board; no nearby heat-sinking planes or adjacent hot traces)",
                 "temperature rise is above the local ambient / board temperature",
                 "copper thickness is the finished thickness (plating included)"],
    citations=[IPC2221_CURRENT],
    confidence="medium",
    accuracy="IPC-2221 is a conservative empirical chart fit; IPC-2152 (2009) data show real boards with planes "
             "often run cooler. Treat as a design guideline, not a prediction.",
    constraints=[Constraint.exactly(2, ["current", "width", "temp_rise"],
                                    fix="give exactly two of current, width, temp_rise; the third is calculated"),
                 _ONE_COPPER],
    tags=["pcb", "trace width", "trace current", "ampacity", "current capacity", "ipc-2221", "ipc2221",
          "temperature rise", "copper weight", "oz copper", "how wide", "track width", "power trace"],
    golden=[
        Golden({"current": "1 A", "temp_rise": "10 K", "copper_weight": "1 oz/ft^2", "layer": "external"},
               {"width_mil": 11.640001, "area": 16.296001}, rel_tol=1e-6,
               source="hand: 10^0.44 = 2.7542287; A = (1/(0.048*2.7542287))^(1/0.725) = 16.296001 mil^2; "
                      "t = 1.4 mil (1 oz); w = 16.296001/1.4 = 11.640001 mil (= 0.29566 mm)", kind="hand"),
        Golden({"width": "100 mil", "temp_rise": "20 K", "thickness": "2.8 mil", "layer": "external"},
               {"current": 10.663113}, rel_tol=1e-6,
               source="hand: A = 100*2.8 = 280 mil^2; 20^0.44 = 3.7363986; 280^0.725 = 59.455163; "
                      "I = 0.048*3.7363986*59.455163 = 10.663113 A", kind="hand"),
        Golden({"current": "0.5 A", "width": "20 mil", "copper_weight": "1 oz/ft^2", "layer": "internal"},
               {"temp_rise": 4.0988049}, rel_tol=1e-6,
               source="hand: A = 20*1.4 = 28 mil^2; 28^0.725 = 11.199266; dT = (0.5/(0.024*11.199266))^(1/0.44) "
                      "= 4.0988049 K", kind="hand"),
        Golden({"current": "3 A", "temp_rise": "10 delta_degC", "thickness": "35 um", "layer": "external"},
               {"width": 1.3670321, "width_mil": 53.820163}, rel_tol=1e-6,
               source="hand: t = 35 um = 1.3779528 mil; A = (3/(0.048*2.7542287))^(1/0.725) = 74.161642 mil^2; "
                      "w = 74.161642/1.3779528 = 53.820163 mil = 1.3670321 mm", kind="hand"),
        Golden({"current": "40 A", "temp_rise": "10 K", "thickness": "35 um", "layer": "external"},
               raises="RangeError", source="40 A is above the 35 A IPC-2221 chart limit", kind="hand"),
        Golden({"current": "1 A", "width": "10 mil", "temp_rise": "10 K", "thickness": "35 um",
                "layer": "external"}, raises="InputError",
               source="all three of current, width, temp_rise given: exactly two are allowed", kind="hand"),
        Golden({"current": "1 A", "temp_rise": "10 K", "copper_weight": "1 oz", "layer": "external"},
               raises="DimensionError", source="'1 oz' is a mass; copper weight is per area ('1 oz/ft^2')",
               kind="hand"),
    ],
)
def trace_current_ipc2221(current, width, temp_rise, thickness, copper_weight, layer):
    k = _K[layer]
    t = thickness_from(thickness, copper_weight, per_oz=MIL_PER_OZ)       # mil
    warnings = []
    if width is None:
        area = (current / (k * temp_rise ** 0.44)) ** (1.0 / 0.725)
        width = area / t
    elif current is None:
        area = width * t
        current = k * temp_rise ** 0.44 * area ** 0.725
        if current > 35.0 * (1 + 1e-9):
            raise RangeError(f"the resulting current {current:.4g} A is above the 35 A IPC-2221 chart limit",
                             fix="IPC-2221 does not cover this trace; use IPC-2152 data or thermal simulation")
    else:
        area = width * t
        temp_rise = (current / (k * area ** 0.725)) ** (1.0 / 0.44)
        if temp_rise > 100.0 * (1 + 1e-9):
            raise RangeError(f"the temperature rise would be {temp_rise:.4g} K, above the 100 degC IPC-2221 chart "
                             "limit: the trace is too narrow for this current",
                             fix="widen the trace, use heavier copper, or reduce the current")
        if temp_rise < 10.0:
            warnings.append(f"temperature rise {temp_rise:.3g} K is below the lowest (10 degC) IPC-2221 chart "
                            "curve; the fit is extrapolated")
    return {"current": current, "width": convert(width, "mil", "mm"), "width_mil": width,
            "temp_rise": temp_rise, "area": area, "thickness_used": convert(t, "mil", "um"), "k_used": k,
            "_warnings": warnings}


# ================================================================================================
@calculator(
    id="trace_resistance",
    title="PCB trace DC resistance, voltage drop and power loss (copper, temperature corrected)",
    description="DC resistance of a rectangular copper trace R = rho(T) * L / (w * t), with the IEC 60028 "
                "annealed-copper resistivity and temperature coefficient; also sheet resistance (ohm per "
                "square), and the voltage drop and I^2 R loss for a given current.",
    inputs=[
        Input("width", "mm", "trace width", gt=0),
        Input("length", "mm", "trace length", gt=0),
        Input("thickness", "um", _THICKNESS_HELP, optional=True, gt=0, max="1 mm"),
        Input("copper_weight", "oz/ft^2", _WEIGHT_HELP, optional=True, gt=0, max=20, fix=_WEIGHT_FIX),
        Input("temperature", "K", "copper temperature (absolute, e.g. '20 degC', '85 degC')", default="20 degC",
              default_note="20 degC is the IEC 60028 reference temperature", min="-100 degC", max="250 degC",
              soft_min="-55 degC", soft_max="150 degC",
              soft_note="linear resistivity model referenced to 20 degC; accuracy falls far from 20 degC",
              range_note="linear copper resistivity model"),
        Input("current", "A", "DC current through the trace (for voltage drop and loss)", default="0 A",
              default_note="no current given: only the resistance is meaningful (drop and loss are 0)", min=0),
        Input("resistivity_20c", "ohm*m", "copper resistivity at 20 degC", default=RHO_CU_20C,
              default_note="IEC 60028 annealed copper 1/58 ohm*mm^2/m; electrodeposited PCB copper can be a few "
                           "percent higher", gt="1e-9 ohm*m", lt="1e-6 ohm*m"),
    ],
    outputs=[
        Output("r", "ohm", "trace resistance at the given temperature"),
        Output("r_per_length", "ohm/m", "resistance per unit length"),
        Output("sheet_resistance", "ohm", "sheet resistance rho/t (ohm per square)"),
        Output("squares", "1", "number of squares L / w"),
        Output("v_drop", "V", "voltage drop I * R"),
        Output("p_loss", "W", "power dissipated I^2 * R"),
        Output("resistivity", "ohm*m", "copper resistivity at the given temperature"),
        Output("thickness_used", "um", "copper thickness used"),
    ],
    formula=[("rho(T) = rho20 * (1 + 0.00393/K * (T - 20 degC))", CITE_IEC60028),
             ("R = rho(T) * L / (w * t);  R_sheet = rho(T) / t;  squares = L / w", CITE_OHM),
             "V = I * R;  P = I^2 * R",
             ("t = 1.4 mil (35.56 um) per oz/ft^2 when copper_weight is given", CITE_AN905_COPPER)],
    assumptions=["uniform DC current over the rectangular cross-section (no skin effect)",
                 "copper resistivity varies linearly with temperature",
                 "the trace temperature is uniform along its length"],
    citations=[CITE_IEC60028, CITE_OHM],
    confidence="high",
    constraints=[_ONE_COPPER],
    tags=["pcb", "trace resistance", "copper resistance", "voltage drop", "ir drop", "milliohm",
          "sheet resistance", "ohms per square", "power loss", "i2r"],
    golden=[
        Golden({"width": "1 mm", "length": "100 mm", "thickness": "35 um", "current": "2 A"},
               {"r": 0.049261084, "v_drop": 0.098522167, "p_loss": 0.19704433, "sheet_resistance": 4.9261084e-4},
               rel_tol=1e-7,
               source="hand: rho20 = 1/58e6 = 1.7241379e-8 ohm*m; R = 1.7241379e-8*0.1/(1e-3*35e-6) = 0.049261084 "
                      "ohm; V = 2*R = 0.098522167 V; P = 4*R = 0.19704433 W; Rs = rho/t = 4.9261084e-4 ohm",
               kind="hand"),
        Golden({"width": "1 mm", "length": "100 mm", "thickness": "35 um", "temperature": "75 degC"},
               {"r": 0.059908867, "resistivity": 2.0968103e-8}, rel_tol=1e-7,
               source="hand: rho(75 C) = 1.7241379e-8*(1 + 0.00393*55) = 2.0968103e-8 ohm*m; "
                      "R = 2.0968103e-8*0.1/3.5e-8 = 0.059908867 ohm", kind="hand"),
        Golden({"width": "0.5 mm", "length": "50 mm", "copper_weight": "1 oz/ft^2"},
               {"r": 0.048485319, "squares": 100.0, "thickness_used": 35.56}, rel_tol=1e-7,
               source="hand: t = 1.4 mil = 35.56 um; R = 1.7241379e-8*0.05/(0.5e-3*35.56e-6) = 0.048485319 ohm; "
                      "squares = 50/0.5 = 100", kind="hand"),
        Golden({"width": "1 mm", "length": "10 mm", "thickness": "35 um", "temperature": "400 degC"},
               raises="RangeError", source="400 degC is outside the linear copper model range", kind="hand"),
    ],
)
def trace_resistance(width, length, thickness, copper_weight, temperature, current, resistivity_20c):
    t_um = thickness_from(thickness, copper_weight, per_oz=convert(MIL_PER_OZ, "mil", "um"))
    rho = copper_resistivity(temperature, resistivity_20c, ALPHA_CU_20C)
    w_m, l_m, t_m = convert(width, "mm", "m"), convert(length, "mm", "m"), convert(t_um, "um", "m")
    r = rho * l_m / (w_m * t_m)
    return {"r": r, "r_per_length": r / l_m, "sheet_resistance": rho / t_m, "squares": length / width,
            "v_drop": current * r, "p_loss": current * current * r, "resistivity": rho, "thickness_used": t_um}


# ================================================================================================
@calculator(
    id="copper_weight_thickness",
    title="PCB copper weight (oz/ft^2) to thickness and back",
    description="Converts PCB copper weight ('1 oz copper' = 1 oz/ft^2) to thickness and back, two ways: the "
                "industry nominal convention (1 oz = 1.4 mil = 35.56 um, AN-905) and the mass-based value "
                "t = areal mass / copper density.",
    inputs=[
        Input("copper_weight", "oz/ft^2", "copper weight per area, e.g. '1 oz/ft^2' (give this OR thickness)",
              optional=True, gt=0, max=20, fix=_WEIGHT_FIX),
        Input("thickness", "um", "copper thickness (give this OR copper_weight)", optional=True, gt=0,
              max="1 mm"),
        Input("density", "kg/m^3", "copper density for the mass-based conversion", default=RHO_MASS_CU,
              default_note="pure copper at 300 K, Incropera 7e Table A.1", min=8000, max=9500),
    ],
    outputs=[
        Output("thickness_nominal", "um", "thickness by the 1.4 mil per oz/ft^2 convention"),
        Output("thickness_mass_based", "um", "thickness = areal mass / density"),
        Output("copper_weight_nominal", "oz/ft^2", "copper weight by the 1.4 mil per oz/ft^2 convention"),
        Output("copper_weight_mass_based", "oz/ft^2", "copper weight = thickness * density"),
        Output("areal_mass", "g/m^2", "copper mass per area (mass-based)"),
    ],
    formula=[("t_nominal = 1.4 mil * (weight / (1 oz/ft^2))", CITE_AN905_COPPER),
             "t_mass = (weight in kg/m^2) / density;  weight_mass = t * density",
             "1 oz/ft^2 = 0.028349523125 kg / 0.09290304 m^2 = 305.15 g/m^2 (exact unit definitions)"],
    assumptions=["solid copper foil of uniform thickness", "nominal convention as used by PCB vendors and "
                 "AN-905; actual finished copper varies with plating and etching"],
    citations=[CITE_AN905_COPPER, CITE_CU_K],
    confidence="high",
    constraints=[Constraint.exactly(1, ["copper_weight", "thickness"],
                                    fix="give exactly one of copper_weight (e.g. '1 oz/ft^2') or thickness")],
    tags=["pcb", "copper weight", "oz copper", "copper thickness", "1 oz", "2 oz", "mil", "um", "foil"],
    golden=[
        Golden({"copper_weight": "1 oz/ft^2"},
               {"thickness_nominal": 35.56, "thickness_mass_based": 34.160050, "areal_mass": 305.15173},
               rel_tol=1e-6,
               source="hand: 1 oz/ft^2 = 0.028349523125/0.09290304 = 0.30515173 kg/m^2; t = 0.30515173/8933 = "
                      "34.160050 um; nominal 1.4 mil = 1.4*25.4 = 35.56 um", kind="hand"),
        Golden({"copper_weight": "0.5 oz/ft^2"}, {"thickness_nominal": 17.8}, rel_tol=3e-3,
               source="AN-905 (Mears 1996), Side Two example 1: 1/2 oz copper cladding = 1.78e-3 cm (0.7 mil)",
               kind="published"),
        Golden({"thickness": "70 um"}, {"copper_weight_nominal": 1.9685039, "copper_weight_mass_based": 2.0491773},
               rel_tol=1e-6,
               source="hand: nominal 70/35.56 = 1.9685039 oz/ft^2; mass 70e-6*8933 = 0.62531 kg/m^2 / "
                      "0.30515173 = 2.0491773 oz/ft^2", kind="hand"),
    ],
)
def copper_weight_thickness(copper_weight, thickness, density):
    per_oz_um = convert(MIL_PER_OZ, "mil", "um")
    one_oz_si = convert(1.0, "oz/ft^2", "kg/m^2")
    if thickness is None:
        w_si = copper_weight * one_oz_si
        t_nom = copper_weight * per_oz_um
        t_mass = convert(w_si / density, "m", "um")
        return {"thickness_nominal": t_nom, "thickness_mass_based": t_mass, "copper_weight_nominal": copper_weight,
                "copper_weight_mass_based": copper_weight, "areal_mass": convert(w_si, "kg/m^2", "g/m^2")}
    w_si = convert(thickness, "um", "m") * density
    return {"thickness_nominal": thickness, "thickness_mass_based": thickness,
            "copper_weight_nominal": thickness / per_oz_um, "copper_weight_mass_based": w_si / one_oz_si,
            "areal_mass": convert(w_si, "kg/m^2", "g/m^2")}


# ================================================================================================
ONDERDONK = cite(STAUFFACHER1928, "Onderdonk's equation for the fusing current of copper: "
                                  "I = A * sqrt(log10(1 + (Tm - Ta)/(234 + Ta)) / (33 * s)), A in circular mils")


@calculator(
    id="trace_fusing_current",
    title="Trace fusing (melting) current for a short pulse (Onderdonk equation)",
    description="Current that melts a copper conductor of the given cross-section in a given time, by "
                "Onderdonk's adiabatic equation. Use it to judge whether a trace survives a short-circuit "
                "pulse or to rough-size a PCB 'fuse trace'. Estimate only.",
    inputs=[
        Input("width", "mil", "trace width", gt=0),
        Input("thickness", "mil", _THICKNESS_HELP, optional=True, gt=0, max="1 mm"),
        Input("copper_weight", "oz/ft^2", _WEIGHT_HELP, optional=True, gt=0, max=20, fix=_WEIGHT_FIX),
        Input("time", "s", "pulse duration until melting", gt=0, max=60,
              range_note="adiabatic (short-time) equation; long pulses lose heat to the board"),
        Input("ambient", "degC", "starting (ambient) temperature of the copper", default="25 degC",
              default_note="room temperature assumption; give the real board temperature", min="-55 degC",
              max="200 degC"),
    ],
    outputs=[Output("fusing_current", "A", "current that melts the conductor in the given time"),
             Output("area_cmil", "1", "cross-section in circular mils (1 cmil = pi/4 mil^2)")],
    formula=[("I = A_cmil * sqrt(log10(1 + (Tm - Ta)/(234 + Ta)) / (33 * s)),  Tm = 1083 degC", ONDERDONK),
             "A_cmil = w * t * 4 / pi  (w, t in mil)"],
    assumptions=["adiabatic heating: no heat flows into the laminate or along the trace (pessimistic for "
                 "long pulses, so real traces usually survive longer)", "copper melting point 1083 degC",
                 "uniform current density"],
    citations=[ONDERDONK],
    confidence="low",
    accuracy="order-of-magnitude estimate for PCB traces (the laminate sinks heat)",
    constraints=[_ONE_COPPER],
    tags=["pcb", "fusing current", "fuse trace", "melt", "short circuit", "onderdonk", "trace burn"],
    golden=[
        Golden({"width": "10 mil", "copper_weight": "1 oz/ft^2", "time": "1 s"},
               {"fusing_current": 2.6077832, "area_cmil": 17.825354}, rel_tol=1e-6,
               source="hand: A = 10*1.4*4/pi = 17.825354 cmil; log10(1 + 1058/259) = 0.70628601; "
                      "I = 17.825354*sqrt(0.70628601/33) = 2.6077832 A", kind="hand"),
        Golden({"width": "20 mil", "thickness": "2.8 mil", "time": "0.1 s", "ambient": "40 degC"},
               {"fusing_current": 32.410139}, rel_tol=1e-6,
               source="hand: A = 20*2.8*4/pi = 71.301415 cmil; log10(1 + 1043/274) = 0.68183521; "
                      "I = 71.301415*sqrt(0.68183521/3.3) = 32.410139 A", kind="hand"),
    ],
)
def trace_fusing_current(width, thickness, copper_weight, time, ambient):
    t = thickness_from(thickness, copper_weight, per_oz=MIL_PER_OZ)
    a_cmil = width * t * 4.0 / math.pi
    i = a_cmil * math.sqrt(math.log10(1.0 + (1083.0 - ambient) / (234.0 + ambient)) / (33.0 * time))
    return {"fusing_current": i, "area_cmil": a_cmil}


# ================================================================================================
GROVER_BAR = cite(GROVER1946, "straight conductor of rectangular cross-section (Rosa/Grover bar formula): "
                              "L = 0.002 l [ln(2l/(B + C)) + 1/2 + 0.2235 (B + C)/l] uH, l in cm")


@calculator(
    id="trace_inductance",
    title="Partial self-inductance of a straight PCB trace (Grover bar formula)",
    description="Self-inductance of a straight rectangular copper trace with no nearby return plane (partial "
                "inductance), e.g. a long power or ground trace or a component lead.",
    inputs=[
        Input("length", "mm", "trace length", gt=0),
        Input("width", "mm", "trace width", gt=0),
        Input("thickness", "mm", "copper thickness (e.g. '35 um' for 1 oz)", default="35 um",
              default_note="about 1 oz/ft^2 copper; the result depends only weakly on thickness", gt=0),
    ],
    outputs=[Output("inductance", "nH", "partial self-inductance"),
             Output("inductance_per_length", "nH/mm", "average inductance per mm")],
    formula=[("L = 0.2 * l * [ln(2 l / (w + t)) + 0.5 + 0.2235 * (w + t) / l]  (L in nH, l, w, t in mm)",
              GROVER_BAR)],
    assumptions=["straight isolated conductor; no ground plane or return path nearby (with a plane underneath "
                 "the loop inductance is much lower: use the microstrip L per length instead)",
                 "low frequency (uniform current)", "length much larger than width + thickness"],
    citations=[GROVER_BAR],
    confidence="medium",
    accuracy="a few percent for l > 10 (w + t) (thin straight bar formula)",
    constraints=[Constraint("length > width + thickness", lambda v: v["length"] > v["width"] + v["thickness"],
                            fix="the bar formula needs a conductor longer than its cross-section")],
    tags=["pcb", "trace inductance", "partial inductance", "self inductance", "nh per inch", "wire inductance"],
    golden=[
        Golden({"length": "1 in", "width": "10 mil", "thickness": "1.4 mil"}, {"inductance": 28.802772},
               rel_tol=1e-6,
               source="hand: l = 25.4 mm, w + t = 0.254 + 0.03556 = 0.28956 mm; ln(50.8/0.28956) = 5.1672891; "
                      "L = 0.2*25.4*(5.1672891 + 0.5 + 0.2235*0.28956/25.4) = 28.802772 nH", kind="hand"),
        Golden({"length": "10 mm", "width": "1 mm"}, {"inductance": 6.9689262}, rel_tol=1e-6,
               source="hand: w + t = 1.035 mm; ln(20/1.035) = 2.9613308; L = 0.2*10*(2.9613308 + 0.5 + "
                      "0.2235*1.035/10) = 6.9689262 nH", kind="hand"),
        Golden({"length": "0.5 mm", "width": "1 mm"}, raises="InputError",
               source="a 0.5 mm long, 1 mm wide strip is not a bar: refused", kind="hand"),
    ],
)
def trace_inductance(length, width, thickness):
    s = width + thickness
    lnh = 0.2 * length * (math.log(2.0 * length / s) + 0.5 + 0.2235 * s / length)
    warnings = []
    if length < 10.0 * s:
        warnings.append("length is less than 10x (width + thickness): the bar formula is approximate here")
    return {"inductance": lnh, "inductance_per_length": lnh / length, "_warnings": warnings}

