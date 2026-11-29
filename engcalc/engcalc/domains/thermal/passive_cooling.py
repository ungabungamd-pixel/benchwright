"""Passive cooling and phase change: surface temperature of a part / enclosure that sheds a given power by natural
convection plus radiation, pin-fin heat sinks, and the pool-boiling critical heat flux."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, constants

from ._helpers import C_FILM, C_TABLE_A4, INC7, bisect, fluid_props, solid_k
from .convection import _nc_correlation
from .extended_surfaces import C_FIN, C_FIN_ARRAY

_GEOM = {
    "vertical_plate": "vertical wall / plate; length = height",
    "horizontal_plate_facing_up": "horizontal plate, convecting face up; length = A/P",
    "horizontal_plate_facing_down": "horizontal plate, convecting face down; length = A/P",
    "horizontal_cylinder": "horizontal cylinder; length = diameter",
    "sphere": "sphere; length = diameter",
}
_RA_RANGE = {"vertical_plate": (0.1, 1e13), "horizontal_plate_facing_up": (1e4, 1e11),
             "horizontal_plate_facing_down": (1e4, 1e9), "horizontal_cylinder": (1e-5, 1e12), "sphere": (1e-9, 1e11)}


@calculator(
    id="passive_surface_temperature",
    title="Enclosure / part surface temperature for a given power (natural convection + radiation)",
    description="Steady surface temperature of a box, plate, pipe or housing that must dissipate a given power to "
                "still air by natural convection (Churchill-Chu and related correlations, air table at the film "
                "temperature) plus radiation to the surroundings. Solves the nonlinear energy balance.",
    inputs=[Input("power", "W", "power to be dissipated from the surface", gt=0),
            Input("area", "m^2", "surface area shedding the heat", gt=0),
            Input("geometry", description="surface orientation / shape", choices=_GEOM),
            Input("length", "m", "characteristic length (height, A/P, or diameter; see geometry)", gt=0),
            Input("emissivity", "1", "surface emissivity (0 for convection only; see table thermal.emissivity)",
                  min=0, max=1),
            Input("t_ambient", "K", "ambient air temperature", min=150, max=900),
            Input("t_surroundings", "K", "radiation surroundings temperature (default: equal to t_ambient)",
                  optional=True, gt=0)],
    outputs=[Output("t_surface", "K", "steady surface temperature"),
             Output("h_conv", "W/(m^2*K)", "natural-convection coefficient at the solution"),
             Output("h_rad", "W/(m^2*K)", "linearized radiation coefficient at the solution"),
             Output("q_conv", "W", "power removed by convection"),
             Output("q_rad", "W", "power removed by radiation"),
             Output("r_surface", "K/W", "effective surface-to-ambient resistance (Ts - Ta)/P")],
    formula=["P = h_c(Ts) A (Ts - Ta) + eps sigma A (Ts^4 - Tsur^4), solved for Ts by bisection",
             "h_c from natural_convection (air, properties at T_f = (Ts + Ta)/2)",
             "h_r = eps sigma (Ts + Tsur)(Ts^2 + Tsur^2)"],
    assumptions=["isothermal surface", "quiescent air at 1 atm", "large surroundings (small-body radiation)",
                 "no conduction to mounts / other paths", "steady state"],
    citations=[cite(INC7, "Sec. 9.6 (external natural-convection correlations, Eqs. 9.26-9.35); Sec. 1.2.3, Eq. 1.7 "
                          "(radiation to large surroundings); Sec. 1.3 (surface energy balance)"), C_FILM, C_TABLE_A4],
    confidence="medium",
    accuracy="+/-20 % typical (natural-convection correlation scatter, emissivity uncertainty)",
    tags=["enclosure temperature", "enclosure", "passive cooling", "how hot", "how hot will it get", "get",
          "surface temperature", "temperature rise", "natural convection", "radiation", "box", "housing", "case",
          "heat dissipation", "dissipate", "watts inside", "electronics enclosure", "still air", "aluminum"],
    golden=[
        Golden({"power": "58.67035 W", "area": "0.1 m^2", "geometry": "vertical_plate", "length": "0.3 m",
                "emissivity": 0.9, "t_ambient": "300 K"},
               {"t_surface": 350.0, "h_conv": 4.6850855, "h_rad": 7.0489842, "q_conv": 23.425428, "q_rad": 35.244921},
               rel_tol=1e-6,
               source="hand (constructed backwards): at Ts = 350 K, Ta = 300 K, L = 0.3 m: air at 325 K gives "
                      "h_c = 4.685086 (Eq. 9.27, see natural_convection golden) -> q_c'' = 234.2543 W/m^2; "
                      "q_r'' = 0.9*5.670374e-8*(350^4 - 300^4) = 352.4492 W/m^2; P = (234.2543 + 352.4492)*0.1 = "
                      "58.67035 W -> Ts = 350 K", kind="hand"),
        Golden({"power": "27.152761 W", "area": "0.2 m^2", "geometry": "vertical_plate", "length": "0.3 m",
                "emissivity": 0.05, "t_ambient": "300 K"},
               {"t_surface": 330.0, "h_conv": 4.1701914}, rel_tol=1e-6,
               source="hand (constructed backwards): Ts = 330 K, Tf = 315 K: air nu = 17.399e-6, alpha = 24.72e-6, "
                      "k = 0.02741, Pr = 0.7049 (Table A.4 interpolation); Ra = 5.86303e7; Nu = 45.64237; h_c = "
                      "4.170191; q_c'' = 125.1057; q_r'' = 0.05*sigma*(330^4 - 300^4) = 10.65806; P = 135.7638*0.2 = "
                      "27.15276 W", kind="hand"),
    ],
)
def passive_surface_temperature(power, area, geometry, length, emissivity, t_ambient, t_surroundings):
    tsur = t_ambient if t_surroundings is None else t_surroundings
    sigma = constants.SIGMA

    def h_conv(ts):
        tf = 0.5 * (ts + t_ambient)
        p, _ = fluid_props("air", tf, {}, ("k", "nu", "alpha", "pr", "beta"))
        ra = constants.G0 * p["beta"] * abs(ts - t_ambient) * length ** 3 / (p["nu"] * p["alpha"])
        nu_l, _ = _nc_correlation(geometry, ra, p["pr"], ts > t_ambient)
        return nu_l * p["k"] / length

    def balance(ts):
        return h_conv(ts) * area * (ts - t_ambient) + emissivity * sigma * area * (ts ** 4 - tsur ** 4) - power

    # bracket the surface temperature inside the correlation's Rayleigh range and the air table (T_f <= 1200 K)
    ra_lo, ra_hi = _RA_RANGE[geometry]
    p0, _ = fluid_props("air", t_ambient, {}, ("nu", "alpha", "beta"))
    ra_per_k = constants.G0 * p0["beta"] * length ** 3 / (p0["nu"] * p0["alpha"])
    lo = t_ambient + max(1e-6, 1.5 * ra_lo / ra_per_k)
    hi = min(2.0 * 1200.0 - t_ambient - 1.0, t_ambient + 0.5 * ra_hi / ra_per_k)
    if not hi > lo:
        raise RangeError("no temperature rise keeps the Rayleigh number inside the correlation range for this size",
                         fix="check the characteristic length")
    if tsur > t_ambient:
        raise RangeError("t_surroundings above t_ambient is not supported (the surface would absorb radiation)",
                         fix="use t_surroundings <= t_ambient")
    if balance(lo) > 0:
        raise RangeError(f"the power is too small: the surface rise would be below {lo - t_ambient:.3g} K, under "
                         "the natural-convection correlation range", fix="for tiny powers use h ~ 2-5 W/(m^2*K) "
                         "(typical_convection_coefficient) with convection_heat_rate")
    if balance(hi) < 0:
        raise RangeError(f"passive cooling cannot shed {power:.4g} W from {area:.4g} m^2 within the correlation / air "
                         f"table range (surface would exceed {hi:.0f} K)",
                         fix="add area or fins, or use forced air (plate_fin_heatsink with a forced-convection h)")
    ts = bisect(balance, lo, hi, tol=1e-12)
    hc = h_conv(ts)
    hr = emissivity * sigma * (ts + tsur) * (ts ** 2 + tsur ** 2)
    qc = hc * area * (ts - t_ambient)
    qr = emissivity * sigma * area * (ts ** 4 - tsur ** 4)
    w = []
    if ts > 400.0:
        w.append(f"surface temperature {ts - 273.15:.0f} degC is very high: check touch / material limits; passive "
                 "cooling is probably inadequate")
    return {"t_surface": ts, "h_conv": hc, "h_rad": hr, "q_conv": qc, "q_rad": qr,
            "r_surface": (ts - t_ambient) / power, "_warnings": w}


# =================================================================================================
@calculator(
    id="pin_fin_heatsink",
    title="Pin-fin heat sink thermal resistance (array of circular pins on a base)",
    description="Sink-to-ambient resistance of N circular pin fins on a base of given area, from the pin efficiency "
                "(corrected length L + D/4) and the overall surface efficiency. h must be supplied (natural "
                "convection ~5-10, forced air ~20-100 W/(m^2*K)).",
    inputs=[Input("n_pins", "1", "number of pins", integer=True, min=1, max=100000),
            Input("pin_diameter", "m", "pin diameter D", gt=0),
            Input("pin_height", "m", "pin height L", gt=0, max="2 m", range_note="heat-sink scale"),
            Input("base_area", "m^2", "base plate area (footprint)", gt=0),
            Input("k", "W/(m*K)", "pin conductivity (omit if material is given)", optional=True, gt=0, max=5000),
            Input("material", description="material from table thermal.solids", table="thermal.solids",
                  optional=True),
            Input("h", "W/(m^2*K)", "average convection coefficient on pins and exposed base", gt=0),
            Input("delta_t_base", "delta_K", "base minus ambient temperature (for the heat rate)", optional=True,
                  min=0)],
    outputs=[Output("r_sink", "K/W", "sink-to-ambient thermal resistance"),
             Output("fin_efficiency", "1", "single pin efficiency"),
             Output("overall_efficiency", "1", "overall surface efficiency"),
             Output("area_total", "m^2", "total area N A_f + A_b"),
             Output("q", "W", "heat rate at delta_t_base (0 if not given)")],
    formula=["m = sqrt(4 h/(k D)), L_c = L + D/4, eta_f = tanh(m L_c)/(m L_c)", "A_f = pi D L_c",
             "A_b = A_base - N pi D^2/4, A_t = N A_f + A_b", "eta_o = 1 - (N A_f/A_t)(1 - eta_f)",
             "R = 1/(eta_o h A_t)"],
    assumptions=["uniform h (choose it for the pin spacing and flow)", "isothermal base", "1-D pins", "steady state"],
    citations=[C_FIN_ARRAY, C_FIN],
    constraints=[Constraint.exactly(1, ["k", "material"]),
                 Constraint("pins fit on the base", lambda v: v["n_pins"] * math.pi * v["pin_diameter"] ** 2 / 4
                            < v["base_area"], fix="the pin footprints exceed the base area")],
    confidence="high",
    accuracy="as good as the supplied h",
    tags=["pin fin heat sink", "pin fin", "heat sink", "heatsink", "fin array", "cooling", "thermal resistance"],
    golden=[
        Golden({"n_pins": 25, "pin_diameter": "3 mm", "pin_height": "20 mm", "base_area": "16 cm^2",
                "k": "200 W/(m*K)", "h": "20 W/(m^2*K)", "delta_t_base": "50 K"},
               {"fin_efficiency": 0.98129334, "area_total": 6.3123890e-3, "overall_efficiency": 0.98551122,
                "r_sink": 8.0373832, "q": 6.2209302}, rel_tol=1e-6,
               source="hand: m = sqrt(4*20/(200*0.003)) = 11.547005; L_c = 0.02075; m L_c = 0.2396004; eta_f = "
                      "0.9812933; A_f = pi*0.003*0.02075 = 1.955641e-4; A_b = 1.6e-3 - 25*pi*0.003^2/4 = 1.423285e-3; "
                      "A_t = 6.312389e-3; eta_o = 0.9855112; R = 1/(0.9855112*20*6.312389e-3) = 8.03738 K/W; "
                      "q = 50/8.03738 = 6.22093 W", kind="hand"),
        Golden({"n_pins": 1, "pin_diameter": "5 mm", "pin_height": "1 m", "base_area": "1 m^2",
                "k": "398 W/(m*K)", "h": "100 W/(m^2*K)"}, {"fin_efficiency": 0.070445623}, rel_tol=1e-7,
               source="hand: very long copper pin (Incropera Example 3.9 data): m = sqrt(4*100/(398*0.005)) = "
                      "14.177624; L_c = 1.00125 m; m L_c = 14.195346; tanh = 1 (to 1e-12); eta_f = 1/14.195346 = "
                      "0.0704456", kind="hand"),
    ],
)
def pin_fin_heatsink(n_pins, pin_diameter, pin_height, base_area, k, material, h, delta_t_base):
    kk, w = solid_k(k, material)
    lc = pin_height + pin_diameter / 4.0
    m = math.sqrt(4.0 * h / (kk * pin_diameter))
    eta_f = math.tanh(m * lc) / (m * lc)
    af = math.pi * pin_diameter * lc
    ab = base_area - n_pins * math.pi * pin_diameter ** 2 / 4.0
    at = n_pins * af + ab
    eta_o = 1.0 - n_pins * af / at * (1.0 - eta_f)
    r = 1.0 / (eta_o * h * at)
    if delta_t_base is None:
        w.append("delta_t_base not given: q reported as 0")
    return {"r_sink": r, "fin_efficiency": eta_f, "overall_efficiency": eta_o, "area_total": at,
            "q": (delta_t_base or 0.0) / r, "_warnings": w}


# =================================================================================================
@calculator(
    id="boiling_critical_heat_flux",
    title="Critical heat flux of pool boiling (Zuber / Lienhard-Dhir, large horizontal surface)",
    description="Maximum nucleate pool-boiling heat flux before burnout (film boiling) on a large horizontal "
                "heater, from the fluid's saturation properties (immersion cooling, boilers, heaters).",
    inputs=[Input("h_fg", "J/kg", "latent heat of vaporization at T_sat", gt=0),
            Input("rho_liquid", "kg/m^3", "saturated liquid density", gt=0),
            Input("rho_vapor", "kg/m^3", "saturated vapor density", gt=0),
            Input("surface_tension", "N/m", "liquid-vapor surface tension", gt=0),
            Input("g", "m/s^2", "gravitational acceleration", default=constants.G0, gt=0,
                  default_note="standard gravity g_n = 9.80665 m/s^2 (CGPM 1901, exact)"),
            Input("coefficient", "1", "leading constant C", default=0.149, gt=0, max=0.2,
                  default_note="C = 0.149 for a large horizontal surface (Lienhard and Dhir; Incropera Eq. 10.7); "
                               "Zuber's original value is pi/24 = 0.131")],
    outputs=[Output("q_max", "W/m^2", "critical (maximum) heat flux")],
    formula=["q''_max = C h_fg rho_v [sigma g (rho_l - rho_v)/rho_v^2]^(1/4)"],
    assumptions=["saturated pool boiling", "large horizontal heater (characteristic length >> capillary length)",
                 "clean, wetted surface"],
    citations=[cite(INC7, "Sec. 10.4.3, Eq. 10.7 (critical heat flux, C = 0.149); Example 10.1")],
    constraints=[Constraint("rho_liquid > rho_vapor", lambda v: v["rho_liquid"] > v["rho_vapor"],
                            fix="liquid density must exceed vapor density")],
    confidence="medium",
    accuracy="+/-20 % typical for CHF correlations",
    tags=["critical heat flux", "chf", "pool boiling", "burnout", "immersion cooling", "boiling", "zuber"],
    golden=[
        Golden({"h_fg": "2257 kJ/kg", "rho_liquid": "957.9 kg/m^3", "rho_vapor": "0.5955 kg/m^3",
                "surface_tension": "58.9e-3 N/m"}, {"q_max": 1.26e6}, rel_tol=2e-3,
               source="Incropera 7e Example 10.1 (water boiling at 1 atm: h_fg = 2257 kJ/kg, rho_l = 957.9, "
                      "rho_v = 0.5955, sigma = 58.9e-3 N/m): q''_max = 1.26 MW/m^2", kind="published"),
        Golden({"h_fg": "1000 kJ/kg", "rho_liquid": "1000 kg/m^3", "rho_vapor": "1 kg/m^3",
                "surface_tension": "0.05 N/m", "g": "10 m/s^2"}, {"q_max": 704401.29}, rel_tol=1e-7,
               source="hand: 0.149*1e6*1*[0.05*10*999/1]^(1/4) = 149000*(499.5)^0.25 = 149000*4.7275254 = "
                      "704401.3 W/m^2", kind="hand"),
    ],
)
def boiling_critical_heat_flux(h_fg, rho_liquid, rho_vapor, surface_tension, g, coefficient):
    return {"q_max": coefficient * h_fg * rho_vapor * (surface_tension * g * (rho_liquid - rho_vapor)
                                                       / rho_vapor ** 2) ** 0.25}


_ = RangeError
