"""Energy balances: sensible heat, heating time, heat carried by a fluid stream (fan / pump cooling), latent heat,
heating water through its phase changes, adiabatic mixing temperature and Carnot limits.
(Thermal expansion lives in the materials domain: materials.thermal_expansion, materials.cte_mismatch.)"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, get_table

from ._helpers import CB8, CENGEL5, C_TABLE_A4, C_TABLE_A6, SERWAY9, fluid_props

C_SENSIBLE = cite(CENGEL5, "Sec. 1-3, Eq. 1-7 (Q = m cp dT) and Eq. 1-17 (Q_dot = m_dot cp dT); Example 1-1")
C_SERWAY_HEAT = cite(SERWAY9, "Sec. 20.2, Eq. 20.4 (Q = m c dT) and Table 20.1; Sec. 20.3, Eq. 20.7 (Q = L dm) and "
                              "Table 20.2")


# =================================================================================================
@calculator(
    id="sensible_heat",
    title="Sensible heat Q = m cp dT (solve for Q, mass, cp or dT)",
    description="Heat needed to change the temperature of a mass without phase change. Give any three of q, mass, "
                "cp, delta_t to get the fourth.",
    inputs=[Input("q", "J", "heat added (negative if removed)", optional=True),
            Input("mass", "kg", "mass", optional=True, gt=0),
            Input("cp", "J/(kg*K)", "specific heat", optional=True, gt=0),
            Input("delta_t", "delta_K", "temperature change (final minus initial)", optional=True)],
    outputs=[Output("q", "J", "heat"), Output("mass", "kg", "mass"), Output("cp", "J/(kg*K)", "specific heat"),
             Output("delta_t", "delta_K", "temperature change")],
    formula=["Q = m * cp * dT"],
    assumptions=["no phase change", "constant cp over the temperature range"],
    citations=[C_SENSIBLE, C_SERWAY_HEAT],
    constraints=[Constraint.exactly(3, ["q", "mass", "cp", "delta_t"])],
    confidence="high",
    tags=["sensible heat", "specific heat", "heat capacity", "energy", "heating", "calorimetry"],
    golden=[
        Golden({"mass": "1.2 kg", "cp": "4.18 kJ/(kg*K)", "delta_t": "80 K"}, {"q": 401280.0}, rel_tol=1e-12,
               source="hand: Q = 1.2*4180*80 = 401280 J (the water term alone of Cengel & Ghajar 5e Example 1-1; the "
                      "book's total 429.3 kJ also includes the 0.5 kg teapot, see thermal.heating_time)", kind="hand"),
        Golden({"q": "41.86 kJ", "mass": "1 kg", "delta_t": "10 K"}, {"cp": 4186.0}, rel_tol=1e-12,
               source="hand: cp = 41860/(1*10) = 4186 J/(kg*K) (water, Serway 9e Table 20.1)", kind="hand"),
        Golden({"q": "-9 kJ", "mass": "0.5 kg", "cp": "900 J/(kg*K)"}, {"delta_t": -20.0}, rel_tol=1e-12,
               source="hand: dT = -9000/(0.5*900) = -20 K", kind="hand"),
    ],
)
def sensible_heat(q, mass, cp, delta_t):
    if (mass is None or cp is None) and delta_t == 0:
        raise RangeError("delta_t = 0: mass or cp cannot be found from a zero temperature change",
                         fix="give a non-zero temperature change")
    if q is None:
        q = mass * cp * delta_t
    elif mass is None:
        mass = q / (cp * delta_t)
    elif cp is None:
        cp = q / (mass * delta_t)
    else:
        delta_t = q / (mass * cp)
    if mass <= 0 or cp <= 0:
        raise RangeError("the inputs give a non-positive mass or cp", fix="q and delta_t must have the same sign")
    return {"q": q, "mass": mass, "cp": cp, "delta_t": delta_t}


# =================================================================================================
@calculator(
    id="heating_time",
    title="Time to heat (or required power) for a mass: t = m cp dT / (eta P)",
    description="Time a heater of power P needs to raise a mass by dT (kettles, 3D-printer beds, hot ends, tanks), "
                "or the power needed for a given time. A container / vessel / bed plate heated along with the "
                "contents can be added (container_mass, container_cp). Losses during heating are not modelled; "
                "include them with the efficiency.",
    inputs=[Input("mass", "kg", "heated mass (the contents, e.g. the water)", gt=0),
            Input("cp", "J/(kg*K)", "specific heat of the heated mass", gt=0),
            Input("delta_t", "delta_K", "temperature rise", gt=0),
            Input("power", "W", "heater power (omit to solve for it)", optional=True, gt=0),
            Input("time", "s", "heating time (omit to solve for it)", optional=True, gt=0),
            Input("efficiency", "1", "fraction of heater power that ends up in the mass", default=1.0, gt=0, max=1,
                  default_note="ideal, lossless heating"),
            Input("container_mass", "kg", "mass of a container / vessel / bed plate heated by the same dT "
                                          "(optional; give with container_cp)", optional=True, gt=0),
            Input("container_cp", "J/(kg*K)", "specific heat of the container (optional; give with "
                                              "container_mass)", optional=True, gt=0)],
    outputs=[Output("time_out", "s", "heating time"), Output("power_out", "W", "heater power"),
             Output("energy", "J", "energy stored (m cp + m_c cp_c) dT, container included if given")],
    formula=["E = (m cp + m_c cp_c) dT  (m_c cp_c = 0 without a container)", "t = E / (eta P)", "P = E / (eta t)"],
    assumptions=["no phase change", "constant cp", "container (if given) reaches the same temperature rise as the "
                 "contents", "losses lumped into a constant efficiency"],
    citations=[C_SENSIBLE],
    constraints=[Constraint.exactly(1, ["power", "time"], fix="give power (to get the time) or time (to get the "
                                                              "power)"),
                 Constraint("container_mass and container_cp given together",
                            lambda v: (v["container_mass"] is None) == (v["container_cp"] is None),
                            fix="give both container_mass and container_cp (or neither)")],
    confidence="high",
    tags=["heating time", "heater power", "warm up time", "kettle", "teapot", "heated bed", "tank heating",
          "energy"],
    golden=[
        Golden({"mass": "1.2 kg", "cp": "4.18 kJ/(kg*K)", "delta_t": "80 K", "power": "1200 W",
                "container_mass": "0.5 kg", "container_cp": "0.7 kJ/(kg*K)"},
               {"time_out": 358.0, "energy": 429.3e3}, tol={"time_out": 1.5e-3, "energy": 2e-4},
               source="Cengel & Ghajar 5e Example 1-1 'Heating of Water in an Electric Teapot' (1.2 kg water, cp = "
                      "4.18 kJ/(kg*K), 15 -> 95 degC, in a 0.5 kg teapot with cp = 0.7 kJ/(kg*K), 1200 W element): "
                      "dE = 429.3 kJ, t = 429.3 kJ / 1.2 kJ/s = 358 s = 6.0 min", kind="published"),
        Golden({"mass": "1.2 kg", "cp": "4.18 kJ/(kg*K)", "delta_t": "80 K", "power": "1.2 kW"},
               {"time_out": 334.4, "energy": 401280.0}, rel_tol=1e-12,
               source="hand (water only, teapot omitted): E = 1.2*4180*80 = 401280 J; t = 401280/1200 = 334.4 s",
               kind="hand"),
        Golden({"mass": "1.5 kg", "cp": "4186 J/(kg*K)", "delta_t": "80 K", "time": "10 min", "efficiency": 0.9},
               {"power_out": 930.22222}, rel_tol=1e-7,
               source="hand: E = 1.5*4186*80 = 502320 J; P = 502320/(0.9*600) = 930.2222 W", kind="hand"),
        Golden({"mass": "1.2 kg", "cp": "4.18 kJ/(kg*K)", "delta_t": "80 K", "power": "1200 W",
                "container_mass": "0.5 kg"}, raises="InputError",
               source="container_mass without container_cp -> refused with a fix", kind="hand"),
    ],
)
def heating_time(mass, cp, delta_t, power, time, efficiency, container_mass, container_cp):
    heat_capacity = mass * cp + (container_mass * container_cp if container_mass is not None else 0.0)
    e = heat_capacity * delta_t
    if time is None:
        time = e / (efficiency * power)
    else:
        power = e / (efficiency * time)
    return {"time_out": time, "power_out": power, "energy": e}


# =================================================================================================
@calculator(
    id="fluid_stream_heat",
    title="Heat carried by a fluid stream q = m_dot cp dT (fan airflow, coolant flow sizing)",
    description="Energy balance on a flowing fluid: heat picked up by air through an enclosure or by coolant "
                "through a cold plate. Give two of heat rate q, flow (mass or volumetric) and temperature rise; air "
                "and water properties come from the tables at t_mean, or give density and cp (custom).",
    inputs=[Input("q", "W", "heat rate absorbed by the fluid", optional=True, gt=0),
            Input("mass_flow", "kg/s", "mass flow rate", optional=True, gt=0),
            Input("volumetric_flow", "m^3/s", "volumetric flow rate (e.g. '20 cfm', '2 lpm')", optional=True, gt=0),
            Input("delta_t", "delta_K", "fluid temperature rise outlet minus inlet", optional=True, gt=0),
            Input("fluid", description="fluid", choices={"air": "air at 1 atm (Incropera Table A.4)",
                                                          "water": "liquid water (Incropera Table A.6)",
                                                          "custom": "give density and cp"},
                  default="air", default_note="air cooling is the most common case"),
            Input("t_mean", "K", "mean fluid temperature for the property lookup", default=300.0,
                  default_note="300 K (27 degC) room-temperature air or water"),
            Input("density", "kg/m^3", "fluid density (fluid = custom)", optional=True, gt=0),
            Input("cp", "J/(kg*K)", "fluid specific heat (fluid = custom)", optional=True, gt=0)],
    outputs=[Output("q_out", "W", "heat rate"), Output("mass_flow_out", "kg/s", "mass flow rate"),
             Output("volumetric_flow_out", "m^3/s", "volumetric flow rate"),
             Output("delta_t_out", "delta_K", "temperature rise")],
    formula=["q = m_dot cp dT", "m_dot = rho V_dot"],
    assumptions=["steady flow", "constant cp", "all heat goes into the fluid (no other losses)",
                 "density at t_mean (1 atm for air)"],
    citations=[C_SENSIBLE, C_TABLE_A4, C_TABLE_A6],
    constraints=[Constraint("exactly one of q / flow / delta_t unknown",
                            lambda v: ((v["q"] is None) + ((v["mass_flow"] is None) and (v["volumetric_flow"] is None))
                                       + (v["delta_t"] is None)) == 1
                            and not (v["mass_flow"] is not None and v["volumetric_flow"] is not None),
                            fix="give two of: q, a flow (mass_flow OR volumetric_flow), delta_t")],
    confidence="high",
    tags=["airflow", "cfm", "fan sizing", "coolant flow", "energy balance", "temperature rise", "enclosure "
          "cooling", "water cooling", "mass flow"],
    golden=[
        Golden({"mass_flow": "0.1 kg/s", "delta_t": "40 K", "fluid": "custom", "density": "854 kg/m^3",
                "cp": "2131 J/(kg*K)"}, {"q_out": 8524.0}, rel_tol=1e-9,
               source="Incropera 7e Example 11.1 (engine oil 0.1 kg/s, cp = 2131, cooled 100 -> 60 degC): "
                      "q = 0.1*2131*40 = 8524 W", kind="published"),
        Golden({"q": "100 W", "delta_t": "10 K"},
               {"mass_flow_out": 9.9304866e-3, "volumetric_flow_out": 8.5504448e-3}, rel_tol=1e-6,
               source="hand: air at 300 K (Incropera Table A.4: rho = 1.1614, cp = 1007): m_dot = 100/(1007*10) = "
                      "9.93049e-3 kg/s; V_dot = 9.93049e-3/1.1614 = 8.55044e-3 m^3/s", kind="hand"),
        Golden({"q": "500 W", "volumetric_flow": "2 L/min", "fluid": "water", "t_mean": "300 K"},
               {"delta_t_out": 3.6001436, "mass_flow_out": 0.033233632}, rel_tol=1e-6,
               source="hand: water 300 K (Incropera Table A.6: v_f = 1.003e-3 m^3/kg, cp = 4179): rho = 997.0090; "
                      "m_dot = 997.0090*3.333333e-5 = 0.03323363 kg/s; dT = 500/(0.03323363*4179) = 3.600144 K",
               kind="hand"),
    ],
)
def fluid_stream_heat(q, mass_flow, volumetric_flow, delta_t, fluid, t_mean, density, cp):
    if fluid == "custom":
        if cp is None:
            raise InputError("fluid = custom needs cp", fix="give cp (and density if a volumetric flow is used)",
                             field="cp")
        if volumetric_flow is not None and density is None:
            raise InputError("fluid = custom with a volumetric flow needs density", field="density")
        rho = density
        w = []
    else:
        if density is not None or cp is not None:
            raise InputError("density/cp are taken from the table for air/water", fix="omit them or use custom")
        p, w = fluid_props(fluid, t_mean, {}, ("rho", "cp"))
        rho, cp = p["rho"], p["cp"]
    if mass_flow is None and volumetric_flow is not None:
        mass_flow = rho * volumetric_flow
    if q is None:
        q = mass_flow * cp * delta_t
    elif mass_flow is None:
        mass_flow = q / (cp * delta_t)
    else:
        delta_t = q / (mass_flow * cp)
    vol = mass_flow / rho if rho else 0.0
    if rho is None:
        w.append("density not given: volumetric flow reported as 0")
    return {"q_out": q, "mass_flow_out": mass_flow, "volumetric_flow_out": vol, "delta_t_out": delta_t,
            "_warnings": w}


# =================================================================================================
@calculator(
    id="latent_heat",
    title="Latent heat of melting or boiling Q = m L (tabulated substances or given L)",
    description="Heat to melt/freeze or boil/condense a mass at its phase-change temperature. L from table "
                "thermal.latent_heats (water, metals, cryogens, ethanol) or given explicitly.",
    inputs=[Input("mass", "kg", "mass changing phase", gt=0),
            Input("phase_change", description="which transition", choices={
                "fusion": "melting / freezing (L_f)", "vaporization": "boiling / condensing (L_v)"}),
            Input("substance", description="substance (row of thermal.latent_heats)", table="thermal.latent_heats",
                  optional=True),
            Input("latent_heat", "J/kg", "latent heat (omit if substance is given)", optional=True, gt=0)],
    outputs=[Output("q", "J", "heat absorbed (melting/boiling) or released (freezing/condensing)"),
             Output("latent_heat_used", "J/kg", "latent heat used"),
             Output("transition_temperature", "text", "phase-change temperature at 1 atm from the table, e.g. "
                                                      "'0 degC = 273.15 K at 1 atm'; 'not known ...' when latent_heat "
                                                      "is given directly (no substance)")],
    formula=["Q = m L"],
    assumptions=["phase change at constant temperature and 1 atm", "pure substance",
                 "with latent_heat given directly the transition temperature is unknown and is reported as text "
                 "'not known', never as a number"],
    citations=[C_SERWAY_HEAT],
    constraints=[Constraint.exactly(1, ["substance", "latent_heat"], fix="give substance or latent_heat")],
    confidence="high",
    tags=["latent heat", "melting", "boiling", "freezing", "condensation", "phase change", "ice", "steam"],
    golden=[
        Golden({"mass": "1 g", "phase_change": "fusion", "substance": "water"},
               {"q": 333.0, "transition_temperature": "0 degC = 273.15 K at 1 atm"}, rel_tol=1e-9,
               source="Serway & Jewett 9e Sec. 20.3 (melting 1.00 g of ice, L_f = 3.33e5 J/kg): Q = 333 J; melting "
                      "point 0 degC (Table 20.2)", kind="published"),
        Golden({"mass": "2 kg", "phase_change": "vaporization", "substance": "water"},
               {"q": 4.52e6, "transition_temperature": "100 degC = 373.15 K at 1 atm"}, rel_tol=1e-9,
               source="hand: L_v(water) = 2.26e6 J/kg (Serway 9e Table 20.2); Q = 2*2.26e6 = 4.52e6 J; boiling "
                      "point 100 degC = 373.15 K", kind="hand"),
        Golden({"mass": "0.5 kg", "phase_change": "fusion", "latent_heat": "100 kJ/kg"},
               {"q": 50000.0, "transition_temperature": "not known (latent_heat given directly; no substance)"},
               rel_tol=1e-12, source="hand: Q = 0.5*1e5 = 5e4 J; no substance -> transition temperature not known",
               kind="hand"),
    ],
)
def latent_heat(mass, phase_change, substance, latent_heat):
    w = []
    if substance is not None:
        tbl = get_table("thermal.latent_heats")
        col, tcol = ("l_fusion", "melting_point") if phase_change == "fusion" else ("l_vaporization", "boiling_point")
        v = tbl.lookup({"substance": substance}, None, [col, tcol])["values"]
        lh, tc = v[col]["value"], v[tcol]["value"]
        tt = f"{tc:g} degC = {tc + 273.15:.2f} K at 1 atm"
    else:
        lh, tt = latent_heat, "not known (latent_heat given directly; no substance)"
        w.append("latent_heat given directly: the phase-change temperature is not known to this calculator "
                 "(give substance instead of latent_heat to get it from table thermal.latent_heats)")
    return {"q": mass * lh, "latent_heat_used": lh, "transition_temperature": tt, "_warnings": w}


# =================================================================================================
_C_ICE, _C_WATER, _C_STEAM = 2090.0, 4186.0, 2010.0      # J/(kg K), Serway 9e Table 20.1 / Sec. 20.3
_L_F, _L_V = 3.33e5, 2.26e6                              # J/kg, Serway 9e Table 20.2
_T_MELT, _T_BOIL = 273.15, 373.15                        # K: 0 degC and 100 degC at 1 atm (Serway 9e Table 20.2)
_T_BOUNDARY_TOL = 1e-6                                   # K: a temperature this close to 0 / 100 degC is "on" it
_PHASES = {"solid": "ice", "liquid": "liquid water", "vapor": "steam"}
_PHASE_CHOICES = {**_PHASES, "ice": "same as solid", "water": "same as liquid", "steam": "same as vapor"}
_PHASE_SYNONYM = {"ice": "solid", "water": "liquid", "steam": "vapor"}
_PHASE_INDEX = {"solid": 0, "liquid": 1, "vapor": 2}


def _water_state(t: float, phase: str | None, which: str) -> tuple[float, str]:
    """(temperature, phase) of one end point. On 0 degC / 100 degC the phase must be given (both are possible);
    elsewhere it follows from the temperature at 1 atm and a given phase must agree with it."""
    field = which.replace("t_", "") + "_phase"
    phase = _PHASE_SYNONYM.get(phase, phase)
    for tb, label, allowed in ((_T_MELT, "0 degC", ("solid", "liquid")), (_T_BOIL, "100 degC", ("liquid", "vapor"))):
        if abs(t - tb) <= _T_BOUNDARY_TOL:
            what = "ice or liquid water" if tb == _T_MELT else "liquid water or steam"
            if phase is None:
                raise InputError(f"{which} = {label} is exactly on a phase boundary: the water there can be {what}, "
                                 "and the answer differs by the whole latent heat",
                                 fix=f"say whether the water at {label} is {what}: give {field} = "
                                     f"'{allowed[0]}' or '{allowed[1]}'", field=field)
            if phase not in allowed:
                raise InputError(f"{field} = {phase!r} is impossible at {label} and 1 atm",
                                 fix=f"at {label} give {field} = '{allowed[0]}' or '{allowed[1]}'", field=field)
            return tb, phase
    natural = "solid" if t < _T_MELT else ("liquid" if t < _T_BOIL else "vapor")
    if phase is not None and phase != natural:
        raise InputError(f"water at {t - 273.15:.6g} degC and 1 atm is {_PHASES[natural]}, not {_PHASES[phase]} "
                         "(supercooled / superheated states are not modelled)",
                         fix=f"omit {field} (it is only needed at exactly 0 degC or 100 degC) or correct the "
                             "temperature", field=field)
    return t, natural


def _water_sensible(t: float, phase: str) -> float:
    """Sensible enthalpy per kg relative to ice at 0 degC, latent heats excluded (J/kg)."""
    if phase == "solid":
        return _C_ICE * (t - _T_MELT)
    if phase == "liquid":
        return _C_WATER * (t - _T_MELT)
    return _C_WATER * (_T_BOIL - _T_MELT) + _C_STEAM * (t - _T_BOIL)


def _water_latent(phase: str) -> float:
    """Latent heat per kg absorbed going from ice to this phase (J/kg)."""
    i = _PHASE_INDEX[phase]
    return (_L_F if i >= 1 else 0.0) + (_L_V if i >= 2 else 0.0)


@calculator(
    id="water_heating_energy",
    title="Energy to heat or cool water through ice / liquid / steam phases (1 atm)",
    description="Total heat to take water from a start to an end state at 1 atm, including melting at 0 degC and "
                "boiling at 100 degC (ice -> water -> steam, or back), with Serway's nominal property values. "
                "Negative for cooling. A temperature EXACTLY at 0 degC or 100 degC is ambiguous (ice or water? "
                "water or steam?): then start_phase / end_phase must say which, otherwise the call is refused.",
    inputs=[Input("mass", "kg", "mass of water", gt=0),
            Input("t_start", "K", "start temperature", min="-100 degC", max="300 degC"),
            Input("t_end", "K", "end temperature", min="-100 degC", max="300 degC"),
            Input("start_phase", description="phase at t_start: REQUIRED when t_start is exactly 0 degC (solid or "
                                             "liquid) or 100 degC (liquid or vapor); optional elsewhere (must "
                                             "match the temperature)", choices=_PHASE_CHOICES, optional=True),
            Input("end_phase", description="phase at t_end: REQUIRED when t_end is exactly 0 degC (solid or "
                                           "liquid) or 100 degC (liquid or vapor); optional elsewhere (must match "
                                           "the temperature)", choices=_PHASE_CHOICES, optional=True)],
    outputs=[Output("q_total", "J", "total heat (negative = removed)"),
             Output("q_sensible", "J", "sensible part (ice, liquid, steam)"),
             Output("q_latent", "J", "latent part (melting / freezing and/or boiling / condensing)")],
    formula=["h(T, phase) per kg from ice at 0 degC: ice c_ice (T - 0 degC); liquid L_f + c_water (T - 0 degC); "
             "steam L_f + c_water (100 K) + L_v + c_steam (T - 100 degC)",
             "Q = m [h(T_end, end_phase) - h(T_start, start_phase)]",
             "c_ice = 2090, c_water = 4186, c_steam = 2010 J/(kg K); L_f = 3.33e5, L_v = 2.26e6 J/kg"],
    assumptions=["1 atm (melting 0 degC, boiling 100 degC)", "constant specific heats in each phase",
                 "no superheating / supercooling: below 0 degC the water is ice, between 0 and 100 degC liquid, "
                 "above 100 degC steam",
                 "exactly at 0 degC or 100 degC the phase is NOT assumed: start_phase / end_phase say which (e.g. "
                 "'ice at 0 degC' = start_phase solid, 'water at 100 degC to steam at 100 degC' = start_phase "
                 "liquid, end_phase vapor)"],
    citations=[cite(SERWAY9, "Sec. 20.3, Fig. 20.2 (ice to steam), Table 20.1 (specific heats), Table 20.2 (latent "
                             "heats)")],
    confidence="medium",
    accuracy="about 1 % (nominal constant properties)",
    tags=["water", "ice", "steam", "boil", "melt", "freeze", "phase change", "kettle", "energy to boil"],
    golden=[
        Golden({"mass": "1 g", "t_start": "-30 degC", "t_end": "120 degC"}, {"q_total": 3.11e3}, rel_tol=2e-3,
               source="Serway & Jewett 9e Sec. 20.3 / Fig. 20.2 (1.00 g of ice at -30 degC to steam at 120 degC): "
                      "total energy 3.11e3 J", kind="published"),
        Golden({"mass": "1 kg", "t_start": "20 degC", "t_end": "80 degC"},
               {"q_total": 251160.0, "q_latent": 0.0}, rel_tol=1e-12,
               source="hand: 1*4186*60 = 251160 J, no phase change", kind="hand"),
        Golden({"mass": "2 kg", "t_start": "0 degC", "t_end": "30 degC", "start_phase": "solid"},
               {"q_total": 917160.0, "q_latent": 666000.0, "q_sensible": 251160.0}, rel_tol=1e-12,
               source="hand: ice at 0 degC melted and warmed to 30 degC: 2*(3.33e5 + 4186*30) = 2*(333000 + 125580) = "
                      "917160 J (latent 666000 J, sensible 251160 J)", kind="hand"),
        Golden({"mass": "2 kg", "t_start": "0 degC", "t_end": "30 degC", "start_phase": "liquid"},
               {"q_total": 251160.0, "q_latent": 0.0}, rel_tol=1e-12,
               source="hand: liquid water at 0 degC warmed to 30 degC: 2*4186*30 = 251160 J", kind="hand"),
        Golden({"mass": "1 kg", "t_start": "100 degC", "t_end": "100 degC", "start_phase": "liquid",
                "end_phase": "vapor"},
               {"q_total": 2.26e6, "q_latent": 2.26e6, "q_sensible": 0.0}, rel_tol=1e-12,
               source="hand: water at 100 degC boiled to steam at 100 degC: Q = m L_v = 1*2.26e6 = 2.26e6 J "
                      "(Serway 9e Table 20.2)", kind="hand"),
        Golden({"mass": "1 kg", "t_start": "20 degC", "t_end": "0 degC", "end_phase": "liquid"},
               {"q_total": -83720.0, "q_latent": 0.0}, rel_tol=1e-12,
               source="hand: cooling liquid water to 0 degC, still liquid: -4186*20 = -83720 J", kind="hand"),
        Golden({"mass": "1 kg", "t_start": "20 degC", "t_end": "0 degC", "end_phase": "ice"},
               {"q_total": -416720.0, "q_latent": -333000.0}, rel_tol=1e-12,
               source="hand: cooling water to 0 degC and freezing it (end_phase 'ice' = 'solid'): -(4186*20 + 3.33e5) "
                      "= -(83720 + 333000) = -416720 J", kind="hand"),
        Golden({"mass": "2 kg", "t_start": "0 degC", "t_end": "30 degC"}, raises="InputError",
               source="t_start exactly 0 degC without start_phase is ambiguous (ice or water) -> refused with "
                      "'say whether the water at 0 degC is ice or liquid water'", kind="hand"),
        Golden({"mass": "1 kg", "t_start": "20 degC", "t_end": "50 degC", "start_phase": "vapor"},
               raises="InputError", source="steam at 20 degC and 1 atm is impossible here -> refused", kind="hand"),
    ],
)
def water_heating_energy(mass, t_start, t_end, start_phase, end_phase):
    t0, p0 = _water_state(t_start, start_phase, "t_start")
    t1, p1 = _water_state(t_end, end_phase, "t_end")
    sens = mass * (_water_sensible(t1, p1) - _water_sensible(t0, p0))
    lat = mass * (_water_latent(p1) - _water_latent(p0))
    return {"q_total": sens + lat, "q_sensible": sens, "q_latent": lat}


# =================================================================================================
@calculator(
    id="mixing_temperature",
    title="Final temperature when bodies or fluids are mixed (adiabatic, no phase change)",
    description="Equilibrium temperature of several masses with given specific heats and initial temperatures "
                "in thermal contact or mixed, with no heat loss and no phase change (calorimetry, quenching a "
                "part in a bucket, mixing water).",
    inputs=[Input("masses", "kg", "masses", many=True, min_items=2, max_items=50, gt=0),
            Input("cps", "J/(kg*K)", "specific heats (same order)", many=True, min_items=2, max_items=50, gt=0),
            Input("temperatures", "K", "initial temperatures (same order)", many=True, min_items=2, max_items=50)],
    outputs=[Output("t_final", "K", "final equilibrium temperature"),
             Output("heat_exchanged", "J", "heat given up by the hotter bodies")],
    formula=["T_f = sum(m_i c_i T_i) / sum(m_i c_i)"],
    assumptions=["adiabatic system", "no phase change", "constant specific heats"],
    citations=[cite(SERWAY9, "Sec. 20.2, Eq. 20.5 (calorimetry energy balance) and Example 20.2")],
    constraints=[Constraint("lists of equal length", lambda v: len(v["masses"]) == len(v["cps"]) ==
                            len(v["temperatures"]), fix="give one mass, cp and temperature per body")],
    confidence="high",
    tags=["mixing", "calorimetry", "equilibrium temperature", "quench", "final temperature", "energy balance"],
    golden=[
        Golden({"masses": ["0.050 kg", "0.400 kg"], "cps": ["453 J/(kg*K)", "4186 J/(kg*K)"],
                "temperatures": ["200 degC", "20 degC"]},
               {"t_final": "22.4 degC"}, rel_tol=0, abs_tol=0.05,
               source="Serway & Jewett 9e Example 20.2 (0.050 kg ingot at 200 degC into 0.400 kg water at 20 degC "
                      "reaches 22.4 degC with c_x = 453 J/(kg*K))", kind="published"),
        Golden({"masses": ["1 kg", "2 kg"], "cps": ["4186 J/(kg*K)", "4186 J/(kg*K)"],
                "temperatures": ["80 degC", "20 degC"]},
               {"t_final": "40 degC", "heat_exchanged": 167440.0}, rel_tol=1e-9,
               source="hand: (1*80 + 2*20)/3 = 40 degC; heat = 1*4186*40 = 167440 J", kind="hand"),
    ],
)
def mixing_temperature(masses, cps, temperatures):
    cs = [m * c for m, c in zip(masses, cps)]
    tf = sum(c * t for c, t in zip(cs, temperatures)) / sum(cs)
    return {"t_final": tf, "heat_exchanged": sum(c * (t - tf) for c, t in zip(cs, temperatures) if t > tf)}


# =================================================================================================
@calculator(
    id="carnot_limits",
    title="Carnot limits: maximum heat-engine efficiency and refrigerator / heat-pump COP",
    description="Upper bounds set by the second law for any device operating between a hot and a cold reservoir "
                "(Peltier coolers, heat pumps, refrigerators, engines).",
    inputs=[Input("t_hot", "K", "hot reservoir temperature", gt=0),
            Input("t_cold", "K", "cold reservoir temperature", gt=0)],
    outputs=[Output("efficiency_max", "1", "Carnot heat-engine efficiency 1 - Tc/Th"),
             Output("cop_refrigerator_max", "1", "Carnot refrigerator COP Tc/(Th - Tc)"),
             Output("cop_heat_pump_max", "1", "Carnot heat-pump COP Th/(Th - Tc)")],
    formula=["eta = 1 - T_c/T_h", "COP_R = T_c/(T_h - T_c)", "COP_HP = T_h/(T_h - T_c)"],
    assumptions=["reversible cycle", "reservoir temperatures in kelvin"],
    citations=[cite(CB8, "Sec. 6-10 / 6-11, Eqs. 6-18, 6-20, 6-21 (Carnot efficiency and COPs); Examples 6-5, 6-8")],
    constraints=[Constraint("t_hot > t_cold", lambda v: v["t_hot"] > v["t_cold"], fix="t_hot must exceed t_cold")],
    confidence="high",
    tags=["carnot", "cop", "efficiency limit", "heat pump", "refrigerator", "peltier", "second law"],
    golden=[
        Golden({"t_hot": "652 degC", "t_cold": "30 degC"}, {"efficiency_max": 0.672}, rel_tol=1e-3,
               source="Cengel & Boles 8e Example 6-5 (Carnot engine between 652 degC and 30 degC): eta = 0.672",
               kind="published"),
        Golden({"t_hot": "21 degC", "t_cold": "-5 degC"}, {"cop_heat_pump_max": 11.3}, rel_tol=2e-3,
               source="Cengel & Boles 8e Example 6-8 (house at 21 degC, outdoors -5 degC): COP_HP,rev = 11.3",
               kind="published"),
        Golden({"t_hot": "400 K", "t_cold": "300 K"}, {"cop_refrigerator_max": 3.0, "efficiency_max": 0.25},
               rel_tol=1e-12, source="hand: COP_R = 300/(400 - 300) = 3; eta = 1 - 300/400 = 0.25", kind="hand"),
    ],
)
def carnot_limits(t_hot, t_cold):
    d = t_hot - t_cold
    return {"efficiency_max": 1.0 - t_cold / t_hot, "cop_refrigerator_max": t_cold / d, "cop_heat_pump_max": t_hot / d}


_ = math
