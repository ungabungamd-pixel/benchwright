"""Electronics cooling: junction temperature through a thermal resistance chain, required heat-sink resistance,
junction temperature from a measured case/top/board temperature (theta/psi metrics), series/parallel thermal
networks, PCB copper lateral resistance and effective board conductivity, constriction/spreading resistance of a
heat source on a plate, and Foster-network transient thermal impedance.

(IPC-2221 trace current/temperature rise and via thermal resistance live in the pcb_signal domain:
pcb_signal.trace_current_ipc2221 and pcb_signal.via_resistance_thermal.)"""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite

from ._helpers import (C_FOURIER, DLMF, INC7, INFINEON_AN2008_03, JESD51_12, YOVANOVICH1998, bessel_j,
                       bessel_j1_zeros)

C_SERIES = cite(INC7, "Sec. 3.1.2-3.1.3, Eq. 3.12 (series resistances) and Fig. 3.3 (parallel paths)")
C_THETA = cite(JESD51_12, "Sec. 3-4 (definitions of theta_JA, theta_JC and the characterization parameters psi_JT, "
                          "psi_JB; T_J = T_ref + P * theta or psi)")
_K_CU_DEFAULT = 401.0     # pure copper, 300 K, Incropera 7e Table A.1


# =================================================================================================
@calculator(
    id="junction_temperature",
    title="Junction temperature through a thermal resistance chain (Tj = Ta + P * sum R)",
    description="Junction (or hot-spot) temperature of a device dissipating P through series thermal "
                "resistances to ambient, e.g. [R_jc, R_cs (TIM), R_sa (heat sink)] or a single theta_JA, with the "
                "temperature at every node and the margin to a maximum junction temperature.",
    inputs=[Input("power", "W", "dissipated power", min=0),
            Input("t_ambient", "K", "ambient (or coolant / reference) temperature"),
            Input("resistances", "K/W", "series thermal resistances from the junction outward, e.g. [R_jc, R_cs, "
                                        "R_sa] or [theta_JA]", many=True, min_items=1, max_items=50, min=0),
            Input("t_junction_max", "K", "maximum allowed junction temperature (for the margin; optional)",
                  optional=True)],
    outputs=[Output("t_junction", "K", "junction temperature"),
             Output("r_total", "K/W", "total junction-to-ambient resistance"),
             Output("node_temperatures", "K", "temperatures from the junction down through each node (junction, "
                                             "after R1, after R2, ...), ambient excluded", many=True),
             Output("margin", "delta_K", "t_junction_max - t_junction (negative = over the limit); only meaningful "
                                         "when t_junction_max is given - without it the value is a placeholder 0 "
                                         "and within_limit says 'not checked'"),
             Output("within_limit", "text", "'yes' if t_junction <= t_junction_max, 'no' if it exceeds it, 'not "
                                            "checked (t_junction_max not given)' if no maximum was given")],
    formula=["T_j = T_a + P * (R_1 + R_2 + ... + R_n)", "T_node,i = T_a + P * sum_{m>i} R_m",
             "margin = T_j,max - T_j (only with T_j,max)"],
    assumptions=["steady state", "all heat flows through the single series path", "resistances independent of "
                 "temperature", "no limit is assumed: without t_junction_max the limit check is NOT done "
                 "(within_limit = 'not checked')"],
    citations=[C_SERIES, C_THETA],
    confidence="high",
    tags=["junction temperature", "tj", "theta ja", "thermal resistance", "heat sink", "mosfet", "regulator",
          "ic temperature", "case temperature", "electronics cooling"],
    golden=[
        Golden({"power": "10 W", "t_ambient": "25 degC", "resistances": ["1 K/W", "0.5 K/W", "3.5 K/W"],
                "t_junction_max": "125 degC"},
               {"t_junction": "75 degC", "r_total": 5.0, "node_temperatures": ["75 degC", "65 degC", "60 degC"],
                "margin": 50.0, "within_limit": "yes"}, rel_tol=1e-9,
               source="hand: Tj = 25 + 10*(1 + 0.5 + 3.5) = 75 degC; Tcase = 75 - 10*1 = 65 degC; Tsink = 65 - 5 = "
                      "60 degC; margin = 125 - 75 = 50 K", kind="hand"),
        Golden({"power": "1.5 W", "t_ambient": "40 degC", "resistances": ["62 degC/W"]},
               {"t_junction": "133 degC", "within_limit": "not checked (t_junction_max not given)"}, rel_tol=1e-9,
               source="hand: theta_JA = 62 K/W: Tj = 40 + 1.5*62 = 133 degC; no t_junction_max -> not checked",
               kind="hand"),
        Golden({"power": "3 W", "t_ambient": "40 degC", "resistances": ["62 K/W"], "t_junction_max": "125 degC"},
               {"t_junction": "226 degC", "margin": -101.0, "within_limit": "no"}, rel_tol=1e-9,
               source="hand: Tj = 40 + 3*62 = 226 degC > 125 degC; margin = 125 - 226 = -101 K", kind="hand"),
    ],
)
def junction_temperature(power, t_ambient, resistances, t_junction_max):
    rt = sum(resistances)
    tj = t_ambient + power * rt
    nodes, t = [], tj
    for r in resistances:
        nodes.append(t)
        t -= power * r
    w = []
    if t_junction_max is None:
        margin, status = 0.0, "not checked (t_junction_max not given)"
        w.append("t_junction_max not given: the junction temperature was NOT checked against any limit "
                 "(within_limit = 'not checked'; margin = 0 is a placeholder, not a margin). Give the data-sheet "
                 "maximum junction temperature as t_junction_max to check it")
    else:
        margin = t_junction_max - tj
        status = "yes" if tj <= t_junction_max else "no"
        if status == "no":
            w.append(f"junction temperature exceeds t_junction_max by {-margin:.3g} K: reduce power or the thermal "
                     "resistance (better heat sink / interface), or lower the ambient temperature")
    return {"t_junction": tj, "r_total": rt, "node_temperatures": nodes, "margin": margin, "within_limit": status,
            "_warnings": w}


# =================================================================================================
@calculator(
    id="heatsink_required_resistance",
    title="Maximum heat-sink thermal resistance R_sa to keep a junction below its limit",
    description="Largest sink-to-ambient thermal resistance that keeps T_j <= T_j,max at power P, given the "
                "device R_jc and the interface R_cs. Refuses if even an ideal heat sink cannot meet the limit.",
    inputs=[Input("power", "W", "dissipated power", gt=0),
            Input("t_ambient", "K", "ambient temperature"),
            Input("t_junction_max", "K", "maximum allowed junction temperature (with your design margin)"),
            Input("r_jc", "K/W", "junction-to-case resistance (data sheet)", min=0),
            Input("r_cs", "K/W", "case-to-sink (interface / TIM) resistance", default=0.0, min=0,
                  default_note="0 = perfect interface (optimistic); use thermal_interface_resistance")],
    outputs=[Output("r_sa_max", "K/W", "maximum allowed sink-to-ambient resistance"),
             Output("r_ja_budget", "K/W", "total junction-to-ambient budget (Tj,max - Ta)/P")],
    formula=["R_ja,budget = (T_j,max - T_a) / P", "R_sa,max = R_ja,budget - R_jc - R_cs"],
    assumptions=["steady state", "single series heat path"],
    citations=[C_SERIES, C_THETA],
    constraints=[Constraint("t_junction_max > t_ambient", lambda v: v["t_junction_max"] > v["t_ambient"],
                            fix="the junction limit must exceed ambient")],
    confidence="high",
    tags=["heat sink", "heatsink selection", "r_sa", "theta sa", "sink to ambient", "junction temperature",
          "cooling", "required thermal resistance"],
    golden=[
        Golden({"power": "10 W", "t_ambient": "25 degC", "t_junction_max": "150 degC", "r_jc": "1 K/W",
                "r_cs": "0.5 K/W"}, {"r_sa_max": 11.0, "r_ja_budget": 12.5}, rel_tol=1e-9,
               source="hand: (150 - 25)/10 = 12.5 K/W; R_sa = 12.5 - 1 - 0.5 = 11 K/W", kind="hand"),
        Golden({"power": "20 W", "t_ambient": "40 degC", "t_junction_max": "125 degC", "r_jc": "0.5 K/W",
                "r_cs": "0.25 K/W"}, {"r_sa_max": 3.5}, rel_tol=1e-9,
               source="hand: 85/20 = 4.25 K/W; 4.25 - 0.75 = 3.5 K/W", kind="hand"),
        Golden({"power": "100 W", "t_ambient": "25 degC", "t_junction_max": "125 degC", "r_jc": "1.5 K/W"},
               raises="RangeError", source="budget 1.0 K/W < R_jc 1.5 K/W: no heat sink can work -> refused",
               kind="hand"),
    ],
)
def heatsink_required_resistance(power, t_ambient, t_junction_max, r_jc, r_cs):
    budget = (t_junction_max - t_ambient) / power
    r_sa = budget - r_jc - r_cs
    if r_sa <= 0:
        raise RangeError(f"no heat sink can work: the budget {budget:.4g} K/W is used up by R_jc + R_cs = "
                         f"{r_jc + r_cs:.4g} K/W", fix="reduce power, lower ambient, improve the interface, use a "
                                                    "device with lower R_jc, or liquid cooling")
    return {"r_sa_max": r_sa, "r_ja_budget": budget}


# =================================================================================================
@calculator(
    id="junction_from_measurement",
    title="Junction temperature from a measured case-top or board temperature (psi_JT, psi_JB)",
    description="Estimate T_j from a thermocouple / IR reading on the package top or the board next to the part "
                "using the data-sheet characterization parameter psi_JT or psi_JB (or theta_JC with a case "
                "temperature when essentially all heat leaves through the case).",
    inputs=[Input("power", "W", "device power dissipation", min=0),
            Input("t_reference", "K", "measured reference temperature (package top, board, or case)"),
            Input("parameter", "K/W", "psi_JT, psi_JB or theta_JC from the data sheet", min=0),
            Input("reference", description="what was measured", choices={
                "package_top_psi_jt": "package top centre, use psi_JT",
                "board_psi_jb": "board near the package, use psi_JB",
                "case_theta_jc": "case (exposed pad / tab) with essentially all heat through it, use theta_JC"})],
    outputs=[Output("t_junction", "K", "estimated junction temperature")],
    formula=["T_j = T_ref + P * psi (or theta_JC)"],
    assumptions=["psi values are characterization parameters valid near the data-sheet test condition "
                 "(JEDEC board, similar airflow)", "measured temperature not disturbed by the sensor"],
    citations=[C_THETA],
    confidence="high",
    tags=["psi jt", "psi jb", "theta jc", "junction temperature", "case temperature", "thermocouple", "ic"],
    golden=[
        Golden({"power": "2 W", "t_reference": "80 degC", "parameter": "1.5 K/W", "reference": "package_top_psi_jt"},
               {"t_junction": "83 degC"}, rel_tol=1e-9, source="hand: Tj = 80 + 2*1.5 = 83 degC", kind="hand"),
        Golden({"power": "3 W", "t_reference": "70 degC", "parameter": "12 K/W", "reference": "board_psi_jb"},
               {"t_junction": "106 degC"}, rel_tol=1e-9, source="hand: Tj = 70 + 3*12 = 106 degC", kind="hand"),
    ],
)
def junction_from_measurement(power, t_reference, parameter, reference):
    w = []
    if reference == "case_theta_jc":
        w.append("theta_JC is only valid when (nearly) all heat leaves through the measured case surface")
    return {"t_junction": t_reference + power * parameter, "_warnings": w}


# =================================================================================================
@calculator(
    id="thermal_resistance_network",
    title="Combine thermal resistances in series or parallel; temperature drop or heat rate",
    description="Equivalent resistance of a list of thermal resistances in series (sum) or parallel (reciprocal "
                "sum), with the temperature difference for a given heat rate or the heat rate for a given "
                "temperature difference.",
    inputs=[Input("resistances", "K/W", "thermal resistances", many=True, min_items=1, max_items=200, gt=0),
            Input("arrangement", description="how they are connected", choices={"series": "R = sum R_i",
                                                                               "parallel": "1/R = sum 1/R_i"}),
            Input("q", "W", "heat rate through the network (optional)", optional=True),
            Input("delta_t", "delta_K", "temperature difference across the network (optional)", optional=True)],
    outputs=[Output("r_equivalent", "K/W", "equivalent thermal resistance"),
             Output("q_out", "W", "heat rate (given, or delta_t / R; 0 if neither given)"),
             Output("delta_t_out", "delta_K", "temperature difference (given, or q R; 0 if neither given)")],
    formula=["series: R = sum R_i", "parallel: R = 1 / sum(1/R_i)", "dT = q R"],
    assumptions=["steady state", "one-dimensional paths (parallel paths at common end temperatures)"],
    citations=[C_SERIES],
    constraints=[Constraint("not both q and delta_t", lambda v: v["q"] is None or v["delta_t"] is None,
                            fix="give q or delta_t (or neither), not both")],
    confidence="high",
    tags=["thermal resistance", "series", "parallel", "thermal circuit", "network", "combine"],
    golden=[
        Golden({"resistances": ["0.08333 K/W", "0.00855 K/W", "0.02083 K/W"], "arrangement": "series",
                "delta_t": "30 K"}, {"r_equivalent": 0.1127, "q_out": 266.0}, rel_tol=2e-3,
               source="Cengel & Ghajar 5e Ch. 3 example 'Heat Loss through a Single-Pane Window': R_i = 0.08333, "
                      "R_glass = 0.00855, R_o = 0.02083 degC/W -> R_total = 0.1127 degC/W, Q = 30/0.1127 = 266 W",
               kind="published"),
        Golden({"resistances": ["2 K/W", "3 K/W"], "arrangement": "parallel", "q": "10 W"},
               {"r_equivalent": 1.2, "delta_t_out": 12.0}, rel_tol=1e-12,
               source="hand: 1/(1/2 + 1/3) = 1.2 K/W; dT = 10*1.2 = 12 K", kind="hand"),
    ],
)
def thermal_resistance_network(resistances, arrangement, q, delta_t):
    r = sum(resistances) if arrangement == "series" else 1.0 / sum(1.0 / x for x in resistances)
    w = []
    if q is not None:
        dt = q * r
    elif delta_t is not None:
        dt, q = delta_t, delta_t / r
    else:
        q, dt = 0.0, 0.0
        w.append("neither q nor delta_t given: only the equivalent resistance is meaningful")
    return {"r_equivalent": r, "q_out": q, "delta_t_out": dt, "_warnings": w}


# =================================================================================================
@calculator(
    id="pcb_copper_lateral_resistance",
    title="Lateral (in-plane) thermal resistance of a PCB copper trace, pour or plane strip",
    description="Conduction resistance along a copper strip of thickness t (copper weight), width w and length L: "
                "how well a copper pour spreads heat away from a component. 1 oz/ft^2 copper is about 35 um "
                "(see pcb_signal.copper_weight_thickness).",
    inputs=[Input("length", "m", "path length along the copper", gt=0),
            Input("width", "m", "copper width", gt=0),
            Input("copper_thickness", "m", "copper thickness", gt=0, max="1 mm"),
            Input("k_copper", "W/(m*K)", "copper conductivity", default=_K_CU_DEFAULT, gt=50, max=420,
                  default_note="pure copper at 300 K, Incropera 7e Table A.1 (electrodeposited foil can be ~5-15 % "
                               "lower)"),
            Input("layers", "1", "number of identical copper layers in parallel (thermally tied by vias)",
                  integer=True, default=1, min=1, max=64, default_note="a single layer")],
    outputs=[Output("r_th", "K/W", "lateral conduction resistance"),
             Output("conductance", "W/K", "thermal conductance 1/R")],
    formula=["R = L / (k t w n)"],
    assumptions=["one-dimensional conduction along the strip", "no heat loss from the surfaces along the path "
                 "(conservative for spreading)", "uniform thickness"],
    citations=[C_FOURIER],
    confidence="high",
    tags=["pcb", "copper pour", "copper plane", "heat spreading", "lateral conduction", "trace", "thermal "
          "resistance", "copper weight"],
    golden=[
        Golden({"length": "10 mm", "width": "10 mm", "copper_thickness": "35 um", "k_copper": "385 W/(m*K)"},
               {"r_th": 74.211503}, rel_tol=1e-7,
               source="hand: R = 0.01/(385*35e-6*0.01) = 0.01/1.3475e-4 = 74.2115 K/W", kind="hand"),
        Golden({"length": "50 mm", "width": "20 mm", "copper_thickness": "70 um"}, {"r_th": 89.063057},
               rel_tol=1e-7, source="hand: R = 0.05/(401*70e-6*0.02) = 0.05/5.614e-4 = 89.0631 K/W", kind="hand"),
        Golden({"length": "50 mm", "width": "20 mm", "copper_thickness": "70 um", "layers": 2},
               {"r_th": 44.531528}, rel_tol=1e-7, source="hand: 89.063057/2 = 44.5315 K/W", kind="hand"),
    ],
)
def pcb_copper_lateral_resistance(length, width, copper_thickness, k_copper, layers):
    r = length / (k_copper * copper_thickness * width * layers)
    return {"r_th": r, "conductance": 1.0 / r}


# =================================================================================================
@calculator(
    id="pcb_effective_conductivity",
    title="Effective in-plane and through-plane conductivity of a PCB layer stack",
    description="Equivalent thermal conductivity of a laminate of layers (copper planes and FR-4 / prepreg): "
                "in-plane (layers in parallel) and through-plane (layers in series). Give each layer's thickness "
                "and conductivity (for a partially filled copper layer use coverage * k_cu as a first estimate).",
    inputs=[Input("thicknesses", "m", "layer thicknesses", many=True, min_items=1, max_items=100, gt=0),
            Input("conductivities", "W/(m*K)", "layer conductivities (copper ~385-401, FR-4 ~0.3 through-plane)",
                  many=True, min_items=1, max_items=100, gt=0, max=5000)],
    outputs=[Output("k_in_plane", "W/(m*K)", "in-plane conductivity sum(k_i t_i)/sum(t_i)"),
             Output("k_through_plane", "W/(m*K)", "through-plane conductivity sum(t_i)/sum(t_i/k_i)"),
             Output("total_thickness", "m", "stack thickness")],
    formula=["k_in = sum(k_i t_i) / sum(t_i)", "k_through = sum(t_i) / sum(t_i / k_i)"],
    assumptions=["continuous layers (parallel paths in-plane, series through-plane)", "isotropic layers",
                 "vias ignored (they raise k_through)"],
    citations=[C_SERIES],
    constraints=[Constraint("len(thicknesses) == len(conductivities)",
                            lambda v: len(v["thicknesses"]) == len(v["conductivities"]),
                            fix="give one conductivity per layer")],
    confidence="high",
    tags=["pcb", "effective conductivity", "stackup", "fr4", "copper layers", "in-plane", "through-plane",
          "thermal conductivity", "laminate"],
    golden=[
        Golden({"thicknesses": ["1.53 mm", "35 um", "35 um"],
                "conductivities": ["0.3 W/(m*K)", "385 W/(m*K)", "385 W/(m*K)"]},
               {"k_in_plane": 17.130625, "k_through_plane": 0.31371431, "total_thickness": 0.0016}, rel_tol=1e-7,
               source="hand: k_in = (0.3*1.53e-3 + 2*385*35e-6)/1.6e-3 = (4.59e-4 + 0.02695)/1.6e-3 = 17.1306; "
                      "k_through = 1.6e-3/(1.53e-3/0.3 + 2*35e-6/385) = 1.6e-3/(5.1e-3 + 1.818e-7) = 0.313714",
               kind="hand"),
        Golden({"thicknesses": ["35 um", "35 um", "35 um", "35 um", "1.46 mm"],
                "conductivities": ["385 W/(m*K)", "385 W/(m*K)", "385 W/(m*K)", "385 W/(m*K)", "0.3 W/(m*K)"]},
               {"k_in_plane": 33.96125, "k_through_plane": 0.32874256}, rel_tol=1e-7,
               source="hand: k_in = (4*385*35e-6 + 0.3*1.46e-3)/1.6e-3 = (0.0539 + 4.38e-4)/1.6e-3 = 33.96125; "
                      "k_through = 1.6e-3/(4*35e-6/385 + 1.46e-3/0.3) = 0.328743", kind="hand"),
    ],
)
def pcb_effective_conductivity(thicknesses, conductivities):
    tt = sum(thicknesses)
    return {"k_in_plane": sum(t * k for t, k in zip(thicknesses, conductivities)) / tt,
            "k_through_plane": tt / sum(t / k for t, k in zip(thicknesses, conductivities)),
            "total_thickness": tt}


# =================================================================================================
def _spreading_series(eps: float, tau: float, bi: float) -> float:
    """Dimensionless sum S such that R_s = S / (pi k a eps); exact Fourier-Bessel series for an isoflux circular
    source on a coaxial circular disk, adiabatic top and sides, convection on the bottom; tail estimated with the
    large-argument forms J1^2(x) ~ 1/(pi x), J0^2 at J1 zeros ~ 2/(pi delta)."""
    n_terms = max(200, min(20000, int(30.0 / (math.pi * eps)) + 1))
    s = 0.0
    zeros = bessel_j1_zeros(n_terms)
    for d in zeros:
        th = math.tanh(d * tau)
        x = d / bi
        phi = (th + x) / (1.0 + x * th)
        s += 4.0 * bessel_j(1, d * eps) ** 2 * phi / (d ** 3 * bessel_j(0, d) ** 2)
    d_end = zeros[-1] + math.pi / 2.0
    return s + 1.0 / (math.pi * eps * d_end ** 2)


@calculator(
    id="spreading_resistance",
    title="Spreading (constriction) resistance of a small heat source on a plate / heat-sink base",
    description="Extra thermal resistance when heat from a small source (chip, LED, transistor die or package) "
                "spreads into a larger plate or heat-sink base cooled on the far side with coefficient h. Exact "
                "series solution for a circular source on a coaxial circular plate; square / rectangular sources "
                "and plates use equal-area circles.",
    inputs=[Input("source_radius", "m", "heat source radius a (omit and give source_area)", optional=True, gt=0),
            Input("source_area", "m^2", "heat source area (equivalent radius sqrt(A/pi))", optional=True, gt=0),
            Input("plate_radius", "m", "plate radius b (omit and give plate_area)", optional=True, gt=0),
            Input("plate_area", "m^2", "plate area (equivalent radius sqrt(A/pi))", optional=True, gt=0),
            Input("thickness", "m", "plate thickness t", gt=0),
            Input("k", "W/(m*K)", "plate conductivity", gt=0, max=5000),
            Input("h", "W/(m^2*K)", "effective heat transfer coefficient on the cooled face (for a finned sink: "
                                    "1/(R_fins * plate area))", gt=0)],
    outputs=[Output("r_spreading", "K/W", "spreading resistance (source mean temperature basis)"),
             Output("r_one_dimensional", "K/W", "1-D resistance t/(k A_plate) + 1/(h A_plate)"),
             Output("r_total", "K/W", "total source-to-fluid resistance r_spreading + r_one_dimensional"),
             Output("epsilon", "1", "relative source size a/b"),
             Output("tau", "1", "relative thickness t/b"),
             Output("biot", "1", "Biot number h b / k")],
    formula=["eps = a/b, tau = t/b, Bi = h b/k; delta_n: J1(delta_n) = 0",
             "Phi_n = (tanh(delta_n tau) + delta_n/Bi) / (1 + (delta_n/Bi) tanh(delta_n tau))",
             "R_s = (1/(pi k a eps)) sum_n 4 J1^2(delta_n eps) Phi_n / (delta_n^3 J0^2(delta_n))",
             "R_1D = t/(k pi b^2) + 1/(h pi b^2); R_total = R_s + R_1D"],
    assumptions=["uniform heat flux over the source, adiabatic elsewhere on the source side",
                 "adiabatic plate edge", "uniform h on the cooled face", "isotropic constant k",
                 "square/rectangular shapes approximated by equal-area circles (aspect ratios near 1)"],
    citations=[cite(YOVANOVICH1998, "isoflux circular source on a circular flux tube / disk with a convective "
                                    "sink: Fourier-Bessel series solution and the half-space limit "
                                    "R = 8/(3 pi^2 k a)"),
               cite(INC7, "Sec. 4.3 (two-dimensional conduction), Sec. 3.1 (series 1-D resistances)"),
               cite(DLMF, "Sec. 10.2 and 10.21 (Bessel functions J0, J1 and zeros of J1)",
                    url="https://dlmf.nist.gov/10.21")],
    constraints=[Constraint.exactly(1, ["source_radius", "source_area"]),
                 Constraint.exactly(1, ["plate_radius", "plate_area"])],
    confidence="medium",
    accuracy="series converged to ~1e-4 relative; geometry idealization (equal-area circles) usually within 10 %",
    notes=["series solution derived for this library from the governing equations (separation of variables); "
           "checked against the exact 1-D limit (eps = 1) and the half-space limit 8/(3 pi^2 k a)"],
    tags=["spreading resistance", "constriction resistance", "heat spreader", "hot spot", "heat sink base",
          "chip", "led", "copper spreader", "base thickness"],
    golden=[
        Golden({"source_radius": "10 mm", "plate_radius": "10 mm", "thickness": "2 mm", "k": "200 W/(m*K)",
                "h": "1000 W/(m^2*K)"},
               {"r_spreading": 0.0, "r_one_dimensional": 3.2149299, "r_total": 3.2149299}, rel_tol=1e-6,
               abs_tol=1e-9,
               source="hand: source covers the plate (eps = 1), so every J1(delta_n) = 0 and R_s = 0; R_1D = "
                      "0.002/(200*pi*1e-4) + 1/(1000*pi*1e-4) = 0.0318310 + 3.1830989 = 3.2149299 K/W",
               kind="hand"),
        Golden({"source_radius": "1 mm", "plate_radius": "100 mm", "thickness": "100 mm", "k": "100 W/(m*K)",
                "h": "10000 W/(m^2*K)"},
               {"r_spreading": 2.7018982}, rel_tol=1.6e-2,
               source="published half-space limit (Yovanovich, Culham & Teertstra 1998; Carslaw & Jaeger): isoflux "
                      "disk on a half space, mean-temperature resistance R = 8/(3 pi^2 k a) = 8/(3*pi^2*100*0.001) = "
                      "2.70190 K/W; at eps = 0.01 the finite flux tube lowers it by about 1.3 % -> tolerance 1.6 %",
               kind="published"),
    ],
)
def spreading_resistance(source_radius, source_area, plate_radius, plate_area, thickness, k, h):
    a = source_radius if source_radius is not None else math.sqrt(source_area / math.pi)
    b = plate_radius if plate_radius is not None else math.sqrt(plate_area / math.pi)
    if a > b * (1 + 1e-12):
        raise RangeError("the source is larger than the plate", fix="source radius/area must not exceed the plate's")
    eps, tau, bi = min(a / b, 1.0), thickness / b, h * b / k
    if eps < 0.005:
        raise RangeError(f"eps = a/b = {eps:.3g} < 0.005", fix="for a very small source use the half-space limit "
                         "R = 8/(3 pi^2 k a)")
    w = []
    if eps >= 1.0 - 1e-12:
        rs = 0.0
    else:
        rs = _spreading_series(eps, tau, bi) / (math.pi * k * a * eps)
    area_p = math.pi * b * b
    r1 = thickness / (k * area_p) + 1.0 / (h * area_p)
    if source_area is not None or plate_area is not None:
        w.append("equal-area circles used for the source and/or plate (Yovanovich / Lee et al. approach)")
    return {"r_spreading": rs, "r_one_dimensional": r1, "r_total": rs + r1, "epsilon": eps, "tau": tau,
            "biot": bi, "_warnings": w}


# =================================================================================================
@calculator(
    id="foster_thermal_impedance",
    title="Transient thermal impedance Z_th(t) of a Foster RC network (pulsed power, MOSFETs)",
    description="Junction temperature rise for a power step of duration t using the Foster network (R_i, tau_i "
                "pairs) published in power-device data sheets: Z_th(t) = sum R_i (1 - exp(-t/tau_i)).",
    inputs=[Input("r_values", "K/W", "Foster thermal resistances R_i", many=True, min_items=1, max_items=20, gt=0),
            Input("tau_values", "s", "Foster time constants tau_i (same order)", many=True, min_items=1,
                  max_items=20, gt=0),
            Input("time", "s", "time since the start of the power step (pulse length)", min=0),
            Input("power", "W", "step power", default=0.0, min=0, default_note="0 = report Z_th only")],
    outputs=[Output("z_th", "K/W", "transient thermal impedance at the given time"),
             Output("r_th_steady", "K/W", "steady-state value sum R_i"),
             Output("delta_t", "delta_K", "temperature rise P Z_th(t)")],
    formula=["Z_th(t) = sum_i R_i (1 - exp(-t / tau_i))", "dT(t) = P Z_th(t)"],
    assumptions=["single rectangular power step from thermal equilibrium", "linear (temperature-independent) "
                 "network", "Foster parameters from the data sheet / curve fit (they are not physical layers)"],
    citations=[cite(INFINEON_AN2008_03, "Sec. 2 (Foster network: Z_th(t) = sum r_i (1 - exp(-t/tau_i)))")],
    constraints=[Constraint("len(r_values) == len(tau_values)",
                            lambda v: len(v["r_values"]) == len(v["tau_values"]),
                            fix="give one tau per R")],
    confidence="high",
    tags=["transient thermal impedance", "zth", "foster", "pulse", "mosfet", "igbt", "single pulse", "rc network",
          "thermal impedance"],
    golden=[
        Golden({"r_values": ["0.1 K/W", "0.3 K/W", "0.6 K/W"], "tau_values": ["1 ms", "10 ms", "100 ms"],
                "time": "10 ms", "power": "50 W"},
               {"z_th": 0.34672918, "r_th_steady": 1.0, "delta_t": 17.336459}, rel_tol=1e-7,
               source="hand: Z = 0.1(1 - e^-10) + 0.3(1 - e^-1) + 0.6(1 - e^-0.1) = 0.0999955 + 0.1896362 + "
                      "0.0570975 = 0.3467292 K/W; dT = 50*0.3467292 = 17.33646 K", kind="hand"),
        Golden({"r_values": ["0.1 K/W", "0.3 K/W", "0.6 K/W"], "tau_values": ["1 ms", "10 ms", "100 ms"],
                "time": "1 s"}, {"z_th": 0.99997276}, rel_tol=1e-7,
               source="hand: Z = 0.1(1 - e^-1000) + 0.3(1 - e^-100) + 0.6(1 - e^-10) = 0.1 + 0.3 + 0.6*0.9999546 = 0.9999728",
               kind="hand"),
    ],
)
def foster_thermal_impedance(r_values, tau_values, time, power):
    z = sum(r * -math.expm1(-time / t) for r, t in zip(r_values, tau_values))
    return {"z_th": z, "r_th_steady": sum(r_values), "delta_t": power * z}


_ = InputError
