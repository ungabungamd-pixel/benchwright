"""Pumps, fans and fluid power: pump/fan power, pump and fan affinity (similarity) laws, specific speed, NPSH
available, pump-system operating point, hydraulic cylinder force and speed."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from ._refs import CENGEL4, CIMBALA_08E, CIMBALA_08F, CIMBALA_NOTES, ESPOSITO7, SI_G0, WHITE8

PUMP_POWER = cite(WHITE8, "Ch. 11, pump power: water horsepower P_w = rho g Q H, brake power P = P_w / eta")
CIM_E = cite(CIMBALA_NOTES, "Lesson 08E example: aquarium pump electrical power 2.09 W", CIMBALA_08E)
CIM_F = cite(CIMBALA_NOTES, "Lesson 08F example: same pump with calculated minor losses, 2.05 W", CIMBALA_08F)
AFFINITY = cite(WHITE8, "Ch. 11, similarity rules for geometrically similar pumps/fans: Q2/Q1 = (n2/n1)(D2/D1)^3, "
                        "H2/H1 = (n2/n1)^2 (D2/D1)^2, P2/P1 = (rho2/rho1)(n2/n1)^3 (D2/D1)^5")
SPEC_SPEED = cite(WHITE8, "Ch. 11, pump specific speed at the best-efficiency point and its use to choose radial, "
                          "mixed- or axial-flow pumps")
WASSGREN = ("C. Wassgren, Notes on Thermodynamics, Fluid Mechanics, and Gas Dynamics, Purdue University ME 308 course "
            "notes (version 2021-12-15)")
WASSGREN_URL = ("https://engineering.purdue.edu/~wassgren/teaching/ME30800/NotesAndReading/"
                "Pumps_SpecificSpeed_Reading.pdf")
SPEC_SPEED_W = cite(WASSGREN, "Sec. 12.7, Eq. 12.42 N_s = omega Q^1/2/(g H)^3/4 (dimensionless, omega in rad/s), "
                              "Eq. 12.43 N_sd = omega[rpm] Q[gpm]^1/2/H[ft]^3/4, Eq. 12.44 N_sd = 2733 N_s; worked "
                              "problem pump_06 (p. 1135)", WASSGREN_URL)
SPEC_SPEED_KSB = cite("KSB SE & Co. KGaA, Centrifugal Pump Lexicon, article 'Specific speed'",
                      "n_s = n Q_opt^1/2 / H_opt^3/4 with n in rpm, Q_opt in m^3/s, H_opt in m; H per stage, Q per "
                      "impeller half for double-entry impellers",
                      "https://www.ksb.com/en-global/centrifugal-pump-lexicon/article/specific-speed-1116898")
NPSH = cite(CENGEL4, "Ch. 14 (Turbomachinery), pump cavitation and net positive suction head: NPSH = (p/(rho g) + "
                     "V^2/(2g))_inlet - p_v/(rho g); with a reservoir: (p_surface - p_v)/(rho g) + z_s - h_L,suction")
NPSH_W = cite(WHITE8, "Ch. 11, net positive suction head and cavitation")
OPERATING = cite(WHITE8, "Ch. 11, matching pumps to system characteristics (operating point = intersection of the "
                         "pump head curve and the system curve H_s + K Q^2)")
CYLINDER = cite(ESPOSITO7, "Ch. 6 (hydraulic cylinders): F = p A, v = Q / A for extension (piston area) and "
                           "retraction (annulus area)")

G_IN = dict(default="9.80665 m/s^2", default_note=SI_G0, gt=0, max=300,
            range_note="local gravity: 9.78-9.83 m/s^2 on Earth")


@calculator(
    id="pump_fan_power",
    title="Pump or fan power: hydraulic power, shaft power, input power (rho g Q H / eta)",
    description="Power to move a flow rate Q against a head H (pumps) or a pressure rise dp (fans, blowers, "
                "compressors at small pressure ratio): fluid power, shaft power with the pump/fan efficiency, and "
                "electrical input with the motor/drive efficiency. Give exactly one of head and pressure_rise.",
    inputs=[Input("flow_rate", "m^3/s", "volumetric flow rate Q (e.g. '10 L/min', '500 cfm')", gt=0),
            Input("head", "m", "total head delivered H (needs density)", optional=True, gt=0),
            Input("pressure_rise", "Pa", "total pressure rise dp (e.g. '1 inH2O', '2 bar')", optional=True, gt=0),
            Input("density", "kg/m^3", "fluid density (required with head)", optional=True, gt=0, max=25000),
            Input("efficiency", "1", "pump/fan efficiency (or the overall wire-to-water efficiency, then leave "
                  "motor_efficiency at 1)", gt=0, max=1),
            Input("motor_efficiency", "1", "motor + drive efficiency", gt=0, max=1, default=1,
                  default_note="1 = report shaft power as input power (motor losses not included)"),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("hydraulic_power", "W", "fluid (water/air) power rho g Q H = Q dp"),
             Output("shaft_power", "W", "power at the pump/fan shaft"),
             Output("input_power", "W", "electrical input power"),
             Output("head", "m", "head (0 if only pressure_rise and no density given)"),
             Output("pressure_rise", "Pa", "pressure rise")],
    formula=["P_fluid = rho g Q H = Q dp", "P_shaft = P_fluid / eta", "P_in = P_shaft / eta_motor",
             "H = dp / (rho g)"],
    assumptions=["steady flow", "incompressible fluid (fans: pressure rise below ~5% of absolute pressure)",
                 "H is the total head the pump must deliver (static lift + all losses)"],
    citations=[PUMP_POWER, CIM_E, CIM_F],
    confidence="high",
    constraints=[Constraint.exactly(1, ["head", "pressure_rise"])],
    tags=["pump", "fan", "blower", "power", "pump power", "hydraulic power", "motor", "efficiency", "watts",
          "horsepower", "aquarium pump"],
    golden=[
        Golden({"flow_rate": "2.06 L/min", "head": "4.76309 m", "density": "998.0 kg/m^3", "efficiency": "76.7 %"},
               {"input_power": 2.09}, rel_tol=2.5e-3, kind="published",
               source="Cimbala ME 320 Lesson 08E: aquarium pump, Q = 2.06 L/min, H = 4.13 + 0.112 + 0.52109 m, "
                      "eta = 76.7%: W_elec = 2.09 W"),
        Golden({"flow_rate": "2.06 L/min", "head": "4.6789492 m", "density": "998.0 kg/m^3", "efficiency": 0.767},
               {"input_power": 2.05}, rel_tol=2.5e-3, kind="published",
               source="Cimbala ME 320 Lesson 08F: same pump with sum K = 3.35 (H = 4.13 + 0.52105 + 0.02790 m): "
                      "W_elec = 2.05 W"),
        Golden({"flow_rate": "1000 cfm", "pressure_rise": "1 inH2O", "efficiency": 0.6},
               {"hydraulic_power": 117.556874, "shaft_power": 195.928124}, rel_tol=1e-8, kind="hand",
               source="hand: 1000 cfm = 0.47194744 m^3/s; 1 inH2O = 249.08891 Pa; P = 0.47194744*249.08891 = "
                      "117.5569 W; shaft = 117.5569/0.6 = 195.9281 W"),
        Golden({"flow_rate": "1 L/s", "head": "10 m", "efficiency": 0.7}, raises="InputError", kind="hand",
               source="head without density -> refused"),
    ],
)
def pump_fan_power(flow_rate, head, pressure_rise, density, efficiency, motor_efficiency, g):
    if head is not None:
        if density is None:
            raise InputError("head needs the fluid density", field="density",
                             fix="give density (water ~998 kg/m^3), or give pressure_rise instead of head")
        pressure_rise = density * g * head
    elif density is not None:
        head = pressure_rise / (density * g)
    else:
        head = 0.0
    p = flow_rate * pressure_rise
    return {"hydraulic_power": p, "shaft_power": p / efficiency, "input_power": p / efficiency / motor_efficiency,
            "head": head, "pressure_rise": pressure_rise}


SPEED_IN = [Input("speed_1", "rpm", "original rotational speed n1", gt=0),
            Input("speed_2", "rpm", "new rotational speed n2", gt=0),
            Input("diameter_1", "m", "original impeller diameter D1 (with diameter_2)", optional=True, gt=0),
            Input("diameter_2", "m", "new impeller diameter D2 (geometrically similar machine)", optional=True, gt=0)]
DIAM_CONSTRAINT = Constraint("diameter_1 and diameter_2 are given together (or both omitted = same size)",
                             lambda v: (v["diameter_1"] is None) == (v["diameter_2"] is None),
                             fix="give both diameters or neither")


def _ratios(speed_1, speed_2, diameter_1, diameter_2):
    n = speed_2 / speed_1
    d = 1.0 if diameter_1 is None else diameter_2 / diameter_1
    warns = []
    if d != 1.0:
        warns.append("diameter scaling assumes geometric similarity; trimming the impeller of the SAME pump "
                     "follows these laws only approximately")
    return n, d, warns


@calculator(
    id="pump_affinity_laws",
    title="Pump affinity laws: new flow, head and power at another speed or impeller size",
    description="Scales a pump operating point (flow, head, power) to a new speed and/or a geometrically similar "
                "impeller diameter with the similarity (affinity) laws, e.g. for a VFD speed change.",
    inputs=[Input("flow_rate_1", "m^3/s", "flow rate at the original condition", gt=0),
            Input("head_1", "m", "head at the original condition", gt=0),
            Input("power_1", "W", "shaft power at the original condition", gt=0),
            *SPEED_IN],
    outputs=[Output("flow_rate_2", "m^3/s", "flow at the new condition"), Output("head_2", "m", "head at the new condition"),
             Output("power_2", "W", "shaft power at the new condition")],
    formula=["Q2 = Q1 (n2/n1) (D2/D1)^3", "H2 = H1 (n2/n1)^2 (D2/D1)^2", "P2 = P1 (n2/n1)^3 (D2/D1)^5"],
    assumptions=["geometrically similar machines at homologous (same-efficiency) points", "same fluid",
                 "Reynolds-number and size effects on efficiency neglected"],
    citations=[AFFINITY],
    confidence="high",
    accuracy="exact for similar points; efficiency changes slightly with size and speed (a few %)",
    constraints=[DIAM_CONSTRAINT],
    tags=["affinity laws", "pump", "similarity", "vfd", "speed change", "impeller", "scaling", "pump laws"],
    golden=[
        Golden({"flow_rate_1": "10 L/s", "head_1": "20 m", "power_1": "3 kW", "speed_1": "1450 rpm",
                "speed_2": "2900 rpm"}, {"flow_rate_2": 0.02, "head_2": 80.0, "power_2": 24000.0}, rel_tol=1e-12,
               kind="hand", source="hand: n2/n1 = 2: Q2 = 10*2 = 20 L/s; H2 = 20*4 = 80 m; P2 = 3*8 = 24 kW"),
        Golden({"flow_rate_1": "10 L/s", "head_1": "20 m", "power_1": "3 kW", "speed_1": "1450 rpm",
                "speed_2": "1450 rpm", "diameter_1": "200 mm", "diameter_2": "220 mm"},
               {"flow_rate_2": 0.01331, "head_2": 24.2, "power_2": 4831.53}, rel_tol=1e-9, kind="hand",
               source="hand: D2/D1 = 1.1: Q2 = 10*1.331 = 13.31 L/s; H2 = 20*1.21 = 24.2 m; P2 = 3000*1.1^5 = "
                      "4831.53 W"),
    ],
)
def pump_affinity_laws(flow_rate_1, head_1, power_1, speed_1, speed_2, diameter_1, diameter_2):
    n, d, warns = _ratios(speed_1, speed_2, diameter_1, diameter_2)
    return {"flow_rate_2": flow_rate_1 * n * d ** 3, "head_2": head_1 * n ** 2 * d ** 2,
            "power_2": power_1 * n ** 3 * d ** 5, "_warnings": warns}


@calculator(
    id="fan_affinity_laws",
    title="Fan laws: new airflow, pressure and power at another speed, size or air density",
    description="Scales a fan or blower operating point (airflow, pressure rise, power) to a new speed, a "
                "geometrically similar size and/or a different air density (altitude, temperature).",
    inputs=[Input("flow_rate_1", "m^3/s", "airflow at the original condition (e.g. '200 cfm')", gt=0),
            Input("pressure_1", "Pa", "fan pressure rise at the original condition", gt=0),
            Input("power_1", "W", "shaft power at the original condition", gt=0),
            *SPEED_IN,
            Input("density_1", "kg/m^3", "air density at the original condition (with density_2)", optional=True,
                  gt=0, max=50),
            Input("density_2", "kg/m^3", "air density at the new condition", optional=True, gt=0, max=50)],
    outputs=[Output("flow_rate_2", "m^3/s", "volumetric airflow at the new condition"),
             Output("pressure_2", "Pa", "pressure rise at the new condition"),
             Output("power_2", "W", "shaft power at the new condition")],
    formula=["Q2 = Q1 (n2/n1) (D2/D1)^3", "dp2 = dp1 (rho2/rho1) (n2/n1)^2 (D2/D1)^2",
             "P2 = P1 (rho2/rho1) (n2/n1)^3 (D2/D1)^5"],
    assumptions=["geometrically similar fans at homologous points", "incompressible flow (pressure ratio < ~1.05)",
                 "efficiency unchanged"],
    citations=[AFFINITY],
    confidence="high",
    constraints=[DIAM_CONSTRAINT,
                 Constraint("density_1 and density_2 are given together (or both omitted = same density)",
                            lambda v: (v["density_1"] is None) == (v["density_2"] is None),
                            fix="give both densities or neither")],
    tags=["fan laws", "fan", "blower", "affinity", "airflow", "cfm", "fan speed", "altitude", "pwm fan"],
    golden=[
        Golden({"flow_rate_1": "0.1 m^3/s", "pressure_1": "100 Pa", "power_1": "20 W", "speed_1": "1000 rpm",
                "speed_2": "1200 rpm"}, {"flow_rate_2": 0.12, "pressure_2": 144.0, "power_2": 34.56}, rel_tol=1e-12,
               kind="hand", source="hand: n2/n1 = 1.2: Q2 = 0.12; dp2 = 100*1.44 = 144 Pa; P2 = 20*1.728 = 34.56 W"),
        Golden({"flow_rate_1": "0.1 m^3/s", "pressure_1": "100 Pa", "power_1": "20 W", "speed_1": "1000 rpm",
                "speed_2": "1200 rpm", "density_1": "1.2 kg/m^3", "density_2": "1.0 kg/m^3"},
               {"flow_rate_2": 0.12, "pressure_2": 120.0, "power_2": 28.8}, rel_tol=1e-12, kind="hand",
               source="hand: rho2/rho1 = 1/1.2: dp2 = 144/1.2 = 120 Pa; P2 = 34.56/1.2 = 28.8 W; Q unchanged 0.12"),
    ],
)
def fan_affinity_laws(flow_rate_1, pressure_1, power_1, speed_1, speed_2, diameter_1, diameter_2, density_1,
                      density_2):
    n, d, warns = _ratios(speed_1, speed_2, diameter_1, diameter_2)
    r = 1.0 if density_1 is None else density_2 / density_1
    return {"flow_rate_2": flow_rate_1 * n * d ** 3, "pressure_2": pressure_1 * r * n ** 2 * d ** 2,
            "power_2": power_1 * r * n ** 3 * d ** 5, "_warnings": warns}


@calculator(
    id="pump_specific_speed",
    title="Pump specific speed (dimensionless, US gpm-ft, metric) at the best-efficiency point",
    description="Specific speed of a pump from its speed, flow and head at the best-efficiency point, in "
                "dimensionless form and the common US (rpm, gpm, ft) and metric (rpm, m^3/s, m) forms; low values "
                "mean radial (centrifugal) impellers, high values mixed/axial flow.",
    inputs=[Input("speed", "rpm", "rotational speed", gt=0),
            Input("flow_rate", "m^3/s", "flow rate at best efficiency (per impeller eye)", gt=0),
            Input("head", "m", "head at best efficiency (per stage)", gt=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("specific_speed", "1", "dimensionless N_s = omega Q^0.5 / (g H)^0.75 (omega in rad/s)"),
             Output("specific_speed_us", "1", "US customary N_s = n[rpm] Q[gpm]^0.5 / H[ft]^0.75"),
             Output("specific_speed_metric", "1", "metric n_q = n[rpm] Q[m^3/s]^0.5 / H[m]^0.75")],
    formula=[("N_s = omega sqrt(Q) / (g H)^0.75 (omega in rad/s)", SPEC_SPEED_W),
             ("N_s,US = n sqrt(Q_gpm) / H_ft^0.75 (= 2733 N_s)", SPEC_SPEED_W),
             ("n_q = n sqrt(Q_m3/s) / H_m^0.75", SPEC_SPEED_KSB)],
    assumptions=["values at the best-efficiency point", "single-suction, single-stage values (per eye, per stage)"],
    citations=[SPEC_SPEED_W, SPEC_SPEED_KSB, SPEC_SPEED],
    confidence="high",
    tags=["specific speed", "pump", "impeller type", "centrifugal", "axial", "mixed flow", "pump selection"],
    golden=[
        Golden({"speed": "1750 rpm", "flow_rate": "500 gpm", "head": "100 ft"},
               {"specific_speed_us": 1237.43687, "specific_speed": 0.45277337, "specific_speed_metric": 23.9603285},
               rel_tol=1e-7, kind="hand",
               source="hand: N_s,US = 1750*sqrt(500)/100^0.75 = 1237.437; omega = 183.2596 rad/s, Q = 0.0315451 "
                      "m^3/s, gH = 298.9067 m^2/s^2 -> N_s = 0.452773; n_q = 1750*sqrt(0.0315451)/30.48^0.75 = 23.960"),
        Golden({"speed": "2875 rpm", "flow_rate": "252 gpm", "head": "138 ft"},
               {"specific_speed_us": 1130.0, "specific_speed": 0.414}, tol={"specific_speed_us": 5e-3,
                                                                             "specific_speed": 5e-3},
               kind="published",
               source="Wassgren, Purdue ME 308 notes, worked problem pump_06 (p. 1135): small centrifugal pump at "
                      "2875 rpm, 252 gpm, 138 ft (BEP): N_sd = 1130 rpm gpm^1/2/ft^3/4, N_s = 0.414 (radial); "
                      "printed to 3 significant digits (exact 1133.52 and 0.414750), hence the 0.5% tolerance"),
    ],
)
def pump_specific_speed(speed, flow_rate, head, g):
    omega = speed * 2.0 * math.pi / 60.0
    q_gpm = flow_rate / (0.0254 ** 3 * 231.0) * 60.0          # US gallon = 231 in^3 exactly
    h_ft = head / 0.3048
    return {"specific_speed": omega * math.sqrt(flow_rate) / (g * head) ** 0.75,
            "specific_speed_us": speed * math.sqrt(q_gpm) / h_ft ** 0.75,
            "specific_speed_metric": speed * math.sqrt(flow_rate) / head ** 0.75}


@calculator(
    id="npsh_available",
    title="NPSH available at a pump inlet (cavitation check, suction lift)",
    description="Net positive suction head available for a pump drawing from a reservoir: surface pressure minus "
                "vapour pressure, plus the liquid level above the pump inlet (negative for a suction lift), minus "
                "suction-line losses. For water, give the temperature and the vapour pressure and density come "
                "from the NIST table; otherwise give density and vapor_pressure. Compare with the pump's NPSHr "
                "(keep a margin).",
    inputs=[Input("liquid_level", "m", "height of the liquid surface ABOVE the pump inlet (negative = suction lift)"),
            Input("surface_pressure", "Pa", "absolute pressure on the liquid surface", gt=0,
                  default="101325 Pa", default_note="open tank at standard atmosphere (101325 Pa)"),
            Input("suction_head_loss", "m", "friction + fitting head loss in the suction line", min=0,
                  default="0 m", default_note="0 = no suction losses (optimistic)"),
            Input("water_temperature", "degC", "water temperature (uses fluids.water_saturated)", optional=True,
                  min=0.01, max=350),
            Input("density", "kg/m^3", "liquid density (if not water)", optional=True, gt=0, max=25000),
            Input("vapor_pressure", "Pa", "liquid vapour pressure at the pumping temperature (if not water)",
                  optional=True, min=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("npsh_available", "m", "NPSH available"),
             Output("vapor_pressure", "Pa", "vapour pressure used"), Output("density", "kg/m^3", "density used")],
    formula=["NPSH_A = (p_surface - p_v) / (rho g) + z_level - h_L,suction"],
    assumptions=["reservoir surface velocity negligible", "steady flow", "liquid properties at the pumping "
                 "temperature"],
    citations=[NPSH, NPSH_W],
    confidence="high",
    constraints=[Constraint("give water_temperature OR (density and vapor_pressure)",
                            lambda v: (v["water_temperature"] is not None and v["density"] is None
                                       and v["vapor_pressure"] is None)
                            or (v["water_temperature"] is None and v["density"] is not None
                                and v["vapor_pressure"] is not None),
                            fix="for water pass water_temperature; for other liquids pass density and vapor_pressure")],
    tags=["npsh", "cavitation", "pump", "suction lift", "vapor pressure", "suction", "pump inlet"],
    golden=[
        Golden({"liquid_level": "-3 m", "suction_head_loss": "0.5 m", "water_temperature": "20 degC"},
               {"npsh_available": 6.61233902, "vapor_pressure": 2339.3}, rel_tol=1e-8, kind="hand",
               source="hand: NIST p_v(20 degC) = 2.3393 kPa, rho = 998.16; NPSH = (101325 - 2339.3)/(998.16*"
                      "9.80665) - 3 - 0.5 = 6.612339 m"),
        Golden({"liquid_level": "2 m", "suction_head_loss": "0.3 m", "water_temperature": "80 degC"},
               {"npsh_available": 7.35709178}, rel_tol=1e-8, kind="hand",
               source="hand: NIST p_v(80 degC) = 47.414 kPa, rho = 971.77; NPSH = (101325 - 47414)/(971.77*"
                      "9.80665) + 2 - 0.3 = 7.357092 m"),
        Golden({"liquid_level": "-3 m", "water_temperature": "20 degC", "density": "1000 kg/m^3"},
               raises="InputError", kind="hand", source="water_temperature and density together -> refused"),
    ],
)
def npsh_available(liquid_level, surface_pressure, suction_head_loss, water_temperature, density, vapor_pressure, g):
    if water_temperature is not None:
        row = get_table("fluids.water_saturated").lookup({}, water_temperature, ["rho_l", "p_sat"])["values"]
        density = row["rho_l"]["value"]
        vapor_pressure = row["p_sat"]["value"] * 1000.0
    if vapor_pressure >= surface_pressure:
        raise RangeError("the vapour pressure is at or above the surface pressure: the liquid boils in the tank",
                         fix="check the temperature and that surface_pressure is ABSOLUTE")
    npsh = (surface_pressure - vapor_pressure) / (density * g) + liquid_level - suction_head_loss
    warns = ["NPSH available is negative or zero: the pump will cavitate"] if npsh <= 0 else []
    return {"npsh_available": npsh, "vapor_pressure": vapor_pressure, "density": density, "_warnings": warns}


@calculator(
    id="pump_operating_point",
    title="Pump operating point: intersection of a parabolic pump curve and the system curve",
    description="Approximates the pump curve as H = H0 - a Q^2 (through the shut-off head and one rated point) and "
                "the system as H = H_static + b Q^2 (through the static head and one known duty point), and returns "
                "the flow and head where they meet.",
    inputs=[Input("shutoff_head", "m", "pump head at zero flow H0", gt=0),
            Input("rated_flow", "m^3/s", "flow at a known point on the pump curve", gt=0),
            Input("rated_head", "m", "pump head at rated_flow", gt=0),
            Input("static_head", "m", "system static head (elevation + pressure difference), may be 0", min=0),
            Input("system_flow", "m^3/s", "flow at a known point of the system curve", gt=0),
            Input("system_head", "m", "system head (static + losses) at system_flow", gt=0)],
    outputs=[Output("flow_rate", "m^3/s", "operating flow rate"), Output("head", "m", "operating head"),
             Output("pump_coefficient", "s^2/m^5", "a in H = H0 - a Q^2"),
             Output("system_coefficient", "s^2/m^5", "b in H = Hs + b Q^2")],
    formula=["a = (H0 - H_r) / Q_r^2", "b = (H_sys - H_static) / Q_sys^2", "Q* = sqrt((H0 - H_static) / (a + b))",
             "H* = H0 - a Q*^2"],
    assumptions=["pump curve approximated by a parabola (good near the rated point, poor far from it)",
                 "fully turbulent system losses (proportional to Q^2)", "single pump, steady operation"],
    citations=[OPERATING],
    confidence="medium",
    accuracy="parabolic curve fit: use the manufacturer's curve for final selection",
    constraints=[Constraint("rated_head < shutoff_head", lambda v: v["rated_head"] < v["shutoff_head"],
                            fix="a pump curve falls with flow: rated_head must be below shutoff_head"),
                 Constraint("system_head > static_head", lambda v: v["system_head"] > v["static_head"],
                            fix="system head rises with flow: system_head must exceed static_head"),
                 Constraint("static_head < shutoff_head", lambda v: v["static_head"] < v["shutoff_head"],
                            fix="the pump cannot overcome the static head at all")],
    tags=["pump curve", "system curve", "operating point", "duty point", "pump selection", "pump matching"],
    golden=[
        Golden({"shutoff_head": "40 m", "rated_flow": "20 L/s", "rated_head": "30 m", "static_head": "10 m",
                "system_flow": "20 L/s", "system_head": "20 m"},
               {"flow_rate": 0.024494897, "head": 25.0, "pump_coefficient": 25000.0, "system_coefficient": 25000.0},
               rel_tol=1e-7, kind="hand",
               source="hand: a = (40-30)/0.02^2 = 25000; b = (20-10)/0.02^2 = 25000; Q = sqrt(30/50000) = "
                      "0.0244949 m^3/s; H = 40 - 25000*0.0006 = 25 m"),
        Golden({"shutoff_head": "50 m", "rated_flow": "0.1 m^3/s", "rated_head": "40 m", "static_head": "0 m",
                "system_flow": "0.1 m^3/s", "system_head": "40 m"}, {"flow_rate": 0.1, "head": 40.0},
               rel_tol=1e-12, kind="hand",
               source="hand: the given system point lies on the pump curve, so Q = 0.1 m^3/s, H = 40 m"),
    ],
)
def pump_operating_point(shutoff_head, rated_flow, rated_head, static_head, system_flow, system_head):
    a = (shutoff_head - rated_head) / rated_flow ** 2
    b = (system_head - static_head) / system_flow ** 2
    q = math.sqrt((shutoff_head - static_head) / (a + b))
    return {"flow_rate": q, "head": shutoff_head - a * q * q, "pump_coefficient": a, "system_coefficient": b}


@calculator(
    id="hydraulic_cylinder",
    title="Hydraulic/pneumatic cylinder: push and pull force, extend and retract speed",
    description="Force and speed of a double-acting cylinder from bore, rod diameter, (gauge) pressure and supply "
                "flow: extension acts on the full bore area, retraction on the annulus (bore minus rod).",
    inputs=[Input("bore", "m", "piston (bore) diameter", gt=0),
            Input("rod_diameter", "m", "piston-rod diameter", min=0),
            Input("pressure", "Pa", "working (gauge) pressure on the active side, e.g. '100 bar'", gt=0),
            Input("flow_rate", "m^3/s", "supply flow rate, e.g. '10 L/min'", gt=0)],
    outputs=[Output("extend_force", "N", "theoretical push force p A_bore"),
             Output("retract_force", "N", "theoretical pull force p (A_bore - A_rod)"),
             Output("extend_speed", "m/s", "extension speed Q / A_bore"),
             Output("retract_speed", "m/s", "retraction speed Q / A_annulus"),
             Output("hydraulic_power", "W", "fluid power p Q")],
    formula=["A_bore = pi D^2/4; A_ann = pi (D^2 - d^2)/4", "F = p A", "v = Q / A", "P = p Q"],
    assumptions=["no back pressure on the return side", "friction and seal losses neglected (real force ~90-95%)",
                 "incompressible fluid, no leakage"],
    citations=[CYLINDER],
    confidence="high",
    constraints=[Constraint("rod_diameter < bore", lambda v: v["rod_diameter"] < v["bore"],
                            fix="the rod must be thinner than the bore")],
    tags=["hydraulic cylinder", "pneumatic cylinder", "actuator", "piston", "force", "fluid power", "ram"],
    golden=[
        Golden({"bore": "50 mm", "rod_diameter": "28 mm", "pressure": "100 bar", "flow_rate": "10 L/min"},
               {"extend_force": 19634.954085, "retract_force": 13477.432484, "extend_speed": 0.0848826363,
                "retract_speed": 0.123663514, "hydraulic_power": 1666.6666667}, rel_tol=1e-8, kind="hand",
               source="hand: A = pi/4*0.05^2 = 1.963495e-3 m^2 -> F = 1e7*1.963495e-3 = 19634.95 N; A_ann = pi/4*"
                      "(0.05^2-0.028^2) = 1.347743e-3 -> 13477.43 N; v = 1.666667e-4/1.963495e-3 = 0.0848826 m/s; "
                      "v_ret = 0.1236635 m/s; P = 1e7*1.666667e-4 = 1666.67 W"),
        Golden({"bore": "2 in", "rod_diameter": "0 in", "pressure": "100 psi", "flow_rate": "1 L/s"},
               {"extend_force": 1397.450034}, rel_tol=1e-8, kind="hand",
               source="hand: 100 psi * pi*(2 in)^2/4 = 314.15927 lbf = 314.159265*4.44822162 N = 1397.45003 N"),
    ],
)
def hydraulic_cylinder(bore, rod_diameter, pressure, flow_rate):
    ab = math.pi * bore ** 2 / 4.0
    aa = math.pi * (bore ** 2 - rod_diameter ** 2) / 4.0
    return {"extend_force": pressure * ab, "retract_force": pressure * aa, "extend_speed": flow_rate / ab,
            "retract_speed": flow_rate / aa, "hydraulic_power": pressure * flow_rate}
