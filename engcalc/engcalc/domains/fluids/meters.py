"""Flow measurement: ISO 5167 orifice plates (Reader-Harris/Gallagher), classical Venturi tubes and ISA 1932 /
long-radius nozzles, a generic differential-pressure meter with a user discharge coefficient, and sharp-crested
weirs."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite

from ._refs import CENGEL4, ISO5167_1, ISO5167_2, ISO5167_3, ISO5167_4, SI_G0

BASIC = cite(ISO5167_1, "Sec. 4 (principle of the method): q_m = C/sqrt(1 - beta^4) eps (pi/4) d^2 sqrt(2 dp rho1)")
RHG = cite(ISO5167_2, "Sec. 5.3.2.1: Reader-Harris/Gallagher (1998) equation for C with tapping terms L1, L2' and the "
                      "D < 71.12 mm term; Sec. 5.3.2.2: expansibility eps = 1 - (0.351 + 0.256 beta^4 + 0.93 beta^8)"
                      "[1 - (p2/p1)^(1/kappa)]; Sec. 5.3.1: limits of use",
           note="equation form cross-checked against the NeqSim flow-meter documentation; auxiliary definitions "
                "transcribed from memory of the standard")
VENTURI = cite(ISO5167_4, "Sec. 5.5: discharge coefficients of classical Venturi tubes (as-cast 0.984, machined "
                          "0.995, rough-welded sheet-iron 0.985) and their limits of use; Sec. 5.6: expansibility")
NOZZLES = cite(ISO5167_3, "Sec. 5.1 (ISA 1932 nozzle: C = 0.9900 - 0.2262 beta^4.1 - (0.00175 beta^2 - 0.0033 "
                          "beta^4.15)(1e6/Re_D)^1.15) and Sec. 5.2 (long radius nozzle: C = 0.9965 - 0.00653 "
                          "beta^0.5 (1e6/Re_D)^0.5), limits of use, expansibility")
WEIRS = cite(CENGEL4, "Ch. 13 (open-channel flow), sharp-crested weirs: rectangular Q = Cd (2/3) b sqrt(2g) H^1.5; "
                      "triangular (V-notch) Q = Cd (8/15) tan(theta/2) sqrt(2g) H^2.5")

TAPPINGS = {"corner": "corner tappings (L1 = L2' = 0)", "flange": "flange tappings (L1 = L2' = 25.4 mm / D)",
            "d_and_d2": "D and D/2 tappings (L1 = 1, L2' = 0.47)"}


def _rhg_c(beta: float, re: float, d_mm: float, taps: str) -> float:
    if taps == "corner":
        l1 = l2 = 0.0
    elif taps == "d_and_d2":
        l1, l2 = 1.0, 0.47
    else:
        l1 = l2 = 25.4 / d_mm
    m2 = 2.0 * l2 / (1.0 - beta)
    a = (19000.0 * beta / re) ** 0.8
    c = (0.5961 + 0.0261 * beta ** 2 - 0.216 * beta ** 8 + 0.000521 * (1e6 * beta / re) ** 0.7
         + (0.0188 + 0.0063 * a) * beta ** 3.5 * (1e6 / re) ** 0.3
         + (0.043 + 0.080 * math.exp(-10.0 * l1) - 0.123 * math.exp(-7.0 * l1)) * (1.0 - 0.11 * a)
         * beta ** 4 / (1.0 - beta ** 4)
         - 0.031 * (m2 - 0.8 * m2 ** 1.1) * beta ** 1.3)
    if d_mm < 71.12:
        c += 0.011 * (0.75 - beta) * (2.8 - d_mm / 25.4)
    return c


def _iterate(c_of_re, beta, d, pipe_d, dp, rho, mu, eps):
    """Fixed-point iteration q_m -> Re_D -> C (C depends weakly on Re)."""
    c = c_of_re(1e6)
    k = eps * math.pi / 4.0 * d * d * math.sqrt(2.0 * dp * rho) / math.sqrt(1.0 - beta ** 4)
    for _ in range(200):
        re = 4.0 * c * k / (math.pi * mu * pipe_d)
        c_new = c_of_re(re)
        if abs(c_new - c) < 1e-14:
            c = c_new
            break
        c = c_new
    qm = c * k
    return c, qm, 4.0 * qm / (math.pi * mu * pipe_d)


GAS_INPUTS = [Input("upstream_pressure", "Pa", "ABSOLUTE upstream static pressure p1 (gas only, with "
                    "isentropic_exponent)", optional=True, gt=0),
              Input("isentropic_exponent", "1", "isentropic exponent kappa (air ~1.4; gas only)", optional=True,
                    gt=1, max=1.7)]
GAS_CONSTRAINT = Constraint("upstream_pressure and isentropic_exponent are given together (gas) or both omitted "
                            "(liquid, eps = 1)",
                            lambda v: (v["upstream_pressure"] is None) == (v["isentropic_exponent"] is None),
                            fix="for a gas give both; for a liquid give neither")


def _tau(dp, p1):
    if p1 is None:
        return None
    tau = (p1 - dp) / p1
    if tau < 0.75:
        raise RangeError(f"pressure ratio p2/p1 = {tau:.3f} is below 0.75, the limit of the ISO 5167 expansibility "
                         "equations", fix="reduce the differential pressure or use a larger bore", field="upstream_pressure")
    return tau


# =====================================================================================================================
@calculator(
    id="orifice_flow_iso5167",
    title="Orifice plate flow meter (ISO 5167-2, Reader-Harris/Gallagher): flow from dp",
    description="Mass and volume flow through a concentric square-edged orifice plate from the measured "
                "differential pressure, with the ISO 5167-2 discharge coefficient (iterated on Reynolds number) for "
                "corner, flange or D-D/2 tappings, and the gas expansibility factor when the upstream pressure and "
                "isentropic exponent are given. Refuses geometries outside the standard's limits.",
    inputs=[Input("pipe_diameter", "m", "pipe inside diameter D upstream of the plate", min="50 mm", max="1000 mm",
                  range_note="ISO 5167-2 limits 50 mm <= D <= 1000 mm",
                  fix="outside this range use fluids.dp_flowmeter_generic with a calibrated C"),
            Input("orifice_diameter", "m", "orifice bore d", min="12.5 mm", range_note="ISO 5167-2: d >= 12.5 mm"),
            Input("differential_pressure", "Pa", "measured differential pressure dp = p1 - p2", gt=0),
            Input("density", "kg/m^3", "fluid density at the upstream tapping", gt=0, max=25000),
            Input("dynamic_viscosity", "Pa*s", "fluid dynamic viscosity", gt=0),
            Input("tapping", description="pressure-tapping arrangement", choices=TAPPINGS),
            *GAS_INPUTS],
    outputs=[Output("mass_flow", "kg/s", "mass flow rate q_m"), Output("flow_rate", "m^3/s", "volume flow at upstream "
                                                                                          "density"),
             Output("discharge_coefficient", "1", "discharge coefficient C"),
             Output("expansibility", "1", "expansibility factor eps (1 for liquids)"),
             Output("beta", "1", "diameter ratio d/D"), Output("reynolds", "1", "pipe Reynolds number Re_D")],
    formula=[("q_m = C / sqrt(1 - beta^4) * eps * (pi/4) d^2 * sqrt(2 dp rho)", BASIC),
             ("C = 0.5961 + 0.0261 b^2 - 0.216 b^8 + 0.000521 (1e6 b/Re_D)^0.7 + (0.0188 + 0.0063 A) b^3.5 "
              "(1e6/Re_D)^0.3 + (0.043 + 0.080 e^(-10 L1) - 0.123 e^(-7 L1)) (1 - 0.11 A) b^4/(1 - b^4) "
              "- 0.031 (M2' - 0.8 M2'^1.1) b^1.3 [+ 0.011 (0.75 - b)(2.8 - D/25.4 mm) if D < 71.12 mm]", RHG),
             ("A = (19000 b / Re_D)^0.8, M2' = 2 L2' / (1 - b)", RHG),
             ("eps = 1 - (0.351 + 0.256 b^4 + 0.93 b^8) [1 - (p2/p1)^(1/kappa)]", RHG),
             "Re_D = 4 q_m / (pi mu D), iterated with C to convergence"],
    assumptions=["installation per ISO 5167 (straight lengths, plate geometry, sharp edge, roughness)",
                 "single-phase, fully developed, subsonic flow", "density and viscosity at upstream conditions"],
    citations=[RHG, BASIC],
    confidence="medium",
    accuracy="ISO 5167-2 C uncertainty about 0.5% for 0.2 <= beta <= 0.6, larger at the extremes; plus dp, rho "
             "uncertainties",
    constraints=[Constraint("0.1 <= beta = d/D <= 0.75",
                            lambda v: 0.1 <= v["orifice_diameter"] / v["pipe_diameter"] <= 0.75,
                            fix="ISO 5167-2 requires 0.1 <= d/D <= 0.75; choose another bore"), GAS_CONSTRAINT],
    tags=["orifice", "orifice plate", "flow meter", "iso 5167", "differential pressure", "flow measurement",
          "discharge coefficient", "reader-harris gallagher", "expansibility"],
    golden=[
        Golden({"pipe_diameter": "100 mm", "orifice_diameter": "50 mm", "differential_pressure": "25 kPa",
                "density": "998.16 kg/m^3", "dynamic_viscosity": "1.0016e-3 Pa*s", "tapping": "flange"},
               {"discharge_coefficient": 0.6059823, "mass_flow": 8.6813902, "reynolds": 110358.32}, rel_tol=1e-6,
               kind="hand",
               source="hand (independent script of the ISO 5167-2 equations): water 20 degC, beta = 0.5, flange taps "
                      "L1 = L2' = 0.254, M2' = 1.016; converged Re_D = 110358, A = (9500/110358)^0.8 = 0.1402, "
                      "C = 0.605982; q_m = 0.605982/sqrt(0.9375)*(pi/4)(0.05^2)*sqrt(2*25000*998.16) = 8.68139 kg/s"),
        Golden({"pipe_diameter": "100 mm", "orifice_diameter": "60 mm", "differential_pressure": "20 kPa",
                "density": "5.9417983 kg/m^3", "dynamic_viscosity": "1.8134e-5 Pa*s", "tapping": "corner",
                "upstream_pressure": "500 kPa", "isentropic_exponent": 1.4},
               {"expansibility": 0.98851078, "discharge_coefficient": 0.6060539, "mass_flow": 0.88514525},
               rel_tol=1e-6, kind="hand",
               source="hand (independent script): air at 500 kPa abs, 20 degC (rho = 5.9418), beta = 0.6, corner "
                      "taps; eps = 1 - (0.351 + 0.256*0.1296 + 0.93*0.016796)(1 - 0.96^(1/1.4)) = 0.988511; "
                      "Re_D = 621486; C = 0.606054; q_m = 0.885145 kg/s"),
        Golden({"pipe_diameter": "60 mm", "orifice_diameter": "30 mm", "differential_pressure": "30 kPa",
                "density": "998.16 kg/m^3", "dynamic_viscosity": "1.0016e-3 Pa*s", "tapping": "d_and_d2"},
               {"discharge_coefficient": 0.6081769, "flow_rate": 0.0034423277}, rel_tol=1e-6, kind="hand",
               source="hand (independent script): D = 60 mm < 71.12 mm adds 0.011*(0.75-0.5)*(2.8-60/25.4) = "
                      "0.0012039; D-D/2 taps L1 = 1, L2' = 0.47; Re_D = 72798; C = 0.608177; Q = 3.44233e-3 m^3/s"),
        Golden({"pipe_diameter": "100 mm", "orifice_diameter": "80 mm", "differential_pressure": "25 kPa",
                "density": "998 kg/m^3", "dynamic_viscosity": "1e-3 Pa*s", "tapping": "flange"},
               raises="InputError", kind="standard", source="beta = 0.8 > 0.75 is outside ISO 5167-2 -> refused"),
        Golden({"pipe_diameter": "25 mm", "orifice_diameter": "13 mm", "differential_pressure": "25 kPa",
                "density": "998 kg/m^3", "dynamic_viscosity": "1e-3 Pa*s", "tapping": "flange"},
               raises="RangeError", kind="standard", source="D = 25 mm < 50 mm is outside ISO 5167-2 -> refused"),
    ],
)
def orifice_flow_iso5167(pipe_diameter, orifice_diameter, differential_pressure, density, dynamic_viscosity, tapping,
                         upstream_pressure, isentropic_exponent):
    beta = orifice_diameter / pipe_diameter
    d_mm = pipe_diameter * 1000.0
    tau = _tau(differential_pressure, upstream_pressure)
    eps = 1.0 if tau is None else 1.0 - (0.351 + 0.256 * beta ** 4 + 0.93 * beta ** 8) * \
        (1.0 - tau ** (1.0 / isentropic_exponent))
    c, qm, re = _iterate(lambda r: _rhg_c(beta, r, d_mm, tapping), beta, orifice_diameter, pipe_diameter,
                         differential_pressure, density, dynamic_viscosity, eps)
    re_min = 5000.0
    if tapping == "flange":
        re_min = max(5000.0, 170.0 * beta ** 2 * d_mm)
    elif beta > 0.56:
        re_min = 16000.0 * beta ** 2
    if re < re_min:
        raise RangeError(f"Re_D = {re:.0f} is below the ISO 5167-2 minimum {re_min:.0f} for these tappings/beta",
                         fix="the RHG coefficient is not valid at this low flow; use a calibrated meter or "
                             "fluids.dp_flowmeter_generic")
    return {"mass_flow": qm, "flow_rate": qm / density, "discharge_coefficient": c, "expansibility": eps,
            "beta": beta, "reynolds": re}


# =====================================================================================================================
DEVICES = {
    "venturi_as_cast": "classical Venturi tube, as-cast convergent (C = 0.984)",
    "venturi_machined": "classical Venturi tube, machined convergent (C = 0.995)",
    "venturi_rough_welded": "classical Venturi tube, rough-welded sheet-iron convergent (C = 0.985)",
    "isa1932_nozzle": "ISA 1932 nozzle (C from ISO 5167-3)",
    "long_radius_nozzle": "long radius nozzle (C from ISO 5167-3)",
}
# (D_min mm, D_max mm, beta_min, beta_max, Re_min, Re_max)
_LIMITS = {"venturi_as_cast": (100, 800, 0.3, 0.75, 2e5, 2e6), "venturi_machined": (50, 250, 0.4, 0.75, 2e5, 1e6),
           "venturi_rough_welded": (200, 1200, 0.4, 0.7, 2e5, 2e6), "isa1932_nozzle": (50, 500, 0.3, 0.8, 2e4, 1e7),
           "long_radius_nozzle": (50, 630, 0.2, 0.8, 1e4, 1e7)}
_C_FIXED = {"venturi_as_cast": 0.984, "venturi_machined": 0.995, "venturi_rough_welded": 0.985}


@calculator(
    id="venturi_nozzle_flow_iso5167",
    title="Venturi tube / flow nozzle meter (ISO 5167-3/-4): flow from dp",
    description="Mass and volume flow through a classical Venturi tube (as-cast, machined or rough-welded "
                "convergent) or an ISA 1932 / long-radius nozzle from the differential pressure, with the ISO "
                "discharge coefficient and the gas expansibility factor. Refuses sizes, beta and Reynolds numbers "
                "outside the standard's limits.",
    inputs=[Input("device", description="primary device", choices=DEVICES),
            Input("pipe_diameter", "m", "pipe (entrance) inside diameter D", gt=0),
            Input("throat_diameter", "m", "throat diameter d", gt=0),
            Input("differential_pressure", "Pa", "measured differential pressure p1 - p2", gt=0),
            Input("density", "kg/m^3", "fluid density at the upstream tapping", gt=0, max=25000),
            Input("dynamic_viscosity", "Pa*s", "fluid dynamic viscosity", gt=0),
            *GAS_INPUTS],
    outputs=[Output("mass_flow", "kg/s", "mass flow rate"), Output("flow_rate", "m^3/s", "volume flow at upstream density"),
             Output("discharge_coefficient", "1", "discharge coefficient C"),
             Output("expansibility", "1", "expansibility factor (1 for liquids)"),
             Output("beta", "1", "diameter ratio d/D"), Output("reynolds", "1", "pipe Reynolds number")],
    formula=[("q_m = C / sqrt(1 - beta^4) * eps * (pi/4) d^2 * sqrt(2 dp rho)", BASIC),
             ("Venturi: C = 0.984 (as cast), 0.995 (machined), 0.985 (rough welded)", VENTURI),
             ("ISA 1932: C = 0.9900 - 0.2262 b^4.1 - (0.00175 b^2 - 0.0033 b^4.15)(1e6/Re_D)^1.15", NOZZLES),
             ("long radius: C = 0.9965 - 0.00653 b^0.5 (1e6/Re_D)^0.5", NOZZLES),
             ("eps = sqrt( kappa tau^(2/kappa)/(kappa-1) * (1-b^4)/(1-b^4 tau^(2/kappa)) * (1-tau^((kappa-1)/kappa))"
              "/(1-tau) ), tau = p2/p1", VENTURI)],
    assumptions=["installation per ISO 5167 (straight lengths, geometry)", "single-phase subsonic flow",
                 "p2/p1 >= 0.75 for gases"],
    citations=[VENTURI, NOZZLES, BASIC],
    confidence="medium",
    accuracy="ISO: C uncertainty ~0.7% (machined Venturi) to ~1.5% (as-cast/welded); nozzles 0.8-2%",
    constraints=[GAS_CONSTRAINT],
    tags=["venturi", "venturi meter", "flow nozzle", "isa 1932", "long radius nozzle", "flow meter", "iso 5167",
          "differential pressure", "flow measurement"],
    golden=[
        Golden({"device": "venturi_machined", "pipe_diameter": "100 mm", "throat_diameter": "50 mm",
                "differential_pressure": "40 kPa", "density": "998.16 kg/m^3", "dynamic_viscosity": "1.0016e-3 Pa*s"},
               {"mass_flow": 18.0306925, "reynolds": 229207.18}, rel_tol=1e-7, kind="hand",
               source="hand: q_m = 0.995/sqrt(1-0.0625)*(pi/4)(0.05^2)*sqrt(2*40000*998.16) = 18.03069 kg/s; "
                      "Re_D = 4*18.03069/(pi*1.0016e-3*0.1) = 229207 (inside 2e5..1e6)"),
        Golden({"device": "isa1932_nozzle", "pipe_diameter": "100 mm", "throat_diameter": "60 mm",
                "differential_pressure": "20 kPa", "density": "998.16 kg/m^3", "dynamic_viscosity": "1.0016e-3 Pa*s"},
               {"discharge_coefficient": 0.96090116, "mass_flow": 18.4010131}, rel_tol=1e-7, kind="hand",
               source="hand (independent script): beta = 0.6, iterated Re_D = 233915: C = 0.9900 - 0.2262*0.6^4.1 - "
                      "(0.00175*0.36 - 0.0033*0.6^4.15)(1e6/233915)^1.15 = 0.960901; q_m = 18.40101 kg/s"),
        Golden({"device": "long_radius_nozzle", "pipe_diameter": "100 mm", "throat_diameter": "50 mm",
                "differential_pressure": "10 kPa", "density": "998.16 kg/m^3", "dynamic_viscosity": "1.0016e-3 Pa*s"},
               {"discharge_coefficient": 0.98277592, "flow_rate": 0.0089210028}, rel_tol=1e-7, kind="hand",
               source="hand (independent script): Re_D = 113196; C = 0.9965 - 0.00653*sqrt(0.5)*sqrt(1e6/113196) "
                      "= 0.982776; Q = 8.92100e-3 m^3/s"),
        Golden({"device": "venturi_as_cast", "pipe_diameter": "200 mm", "throat_diameter": "100 mm",
                "differential_pressure": "10 kPa", "density": "5 kg/m^3", "dynamic_viscosity": "1.8e-5 Pa*s",
                "upstream_pressure": "100 kPa", "isentropic_exponent": 1.4}, {"expansibility": 0.94054877},
               rel_tol=1e-7, kind="hand",
               source="hand: tau = 0.9, kappa = 1.4, beta = 0.5: eps = sqrt(1.4*0.9^(1/0.7)/0.4 * 0.9375/(1-0.0625*"
                      "0.9^(1/0.7)) * (1-0.9^(0.4/1.4))/0.1) = 0.940549"),
        Golden({"device": "venturi_machined", "pipe_diameter": "100 mm", "throat_diameter": "50 mm",
                "differential_pressure": "25 kPa", "density": "998.16 kg/m^3", "dynamic_viscosity": "1.0016e-3 Pa*s"},
               raises="RangeError", kind="standard",
               source="Re_D = 181,000 < 2e5, below the ISO 5167-4 range for a machined Venturi -> refused"),
    ],
)
def venturi_nozzle_flow_iso5167(device, pipe_diameter, throat_diameter, differential_pressure, density,
                                dynamic_viscosity, upstream_pressure, isentropic_exponent):
    beta = throat_diameter / pipe_diameter
    d_mm = pipe_diameter * 1000.0
    dmin, dmax, bmin, bmax, re_lo, re_hi = _LIMITS[device]
    if not dmin <= d_mm <= dmax:
        raise RangeError(f"D = {d_mm:.1f} mm is outside {dmin}-{dmax} mm for {device} (ISO 5167)",
                         field="pipe_diameter", fix="use fluids.dp_flowmeter_generic with a calibrated C")
    if not bmin <= beta <= bmax:
        raise RangeError(f"beta = {beta:.3f} is outside {bmin}-{bmax} for {device} (ISO 5167)",
                         field="throat_diameter", fix="use fluids.dp_flowmeter_generic with a calibrated C")
    if device == "isa1932_nozzle" and beta < 0.44:
        re_lo = 7e4
    tau = _tau(differential_pressure, upstream_pressure)
    if tau is None:
        eps = 1.0
    else:
        k = isentropic_exponent
        eps = math.sqrt(k * tau ** (2.0 / k) / (k - 1.0) * (1.0 - beta ** 4) / (1.0 - beta ** 4 * tau ** (2.0 / k))
                        * (1.0 - tau ** ((k - 1.0) / k)) / (1.0 - tau))
    if device in _C_FIXED:
        c_of = lambda r: _C_FIXED[device]  # noqa: E731
    elif device == "isa1932_nozzle":
        c_of = lambda r: 0.9900 - 0.2262 * beta ** 4.1 - (0.00175 * beta ** 2 - 0.0033 * beta ** 4.15) * (1e6 / r) ** 1.15  # noqa: E731,E501
    else:
        c_of = lambda r: 0.9965 - 0.00653 * beta ** 0.5 * (1e6 / r) ** 0.5  # noqa: E731
    c, qm, re = _iterate(c_of, beta, throat_diameter, pipe_diameter, differential_pressure, density,
                         dynamic_viscosity, eps)
    if not re_lo <= re <= re_hi:
        raise RangeError(f"Re_D = {re:.3g} is outside {re_lo:.3g}-{re_hi:.3g} for {device} (ISO 5167)",
                         fix="the standard coefficient is not valid at this flow; use a calibrated C with "
                             "fluids.dp_flowmeter_generic")
    return {"mass_flow": qm, "flow_rate": qm / density, "discharge_coefficient": c, "expansibility": eps,
            "beta": beta, "reynolds": re}


# =====================================================================================================================
@calculator(
    id="dp_flowmeter_generic",
    title="Differential-pressure flow meter / restriction with a known Cd (orifice, nozzle, jet)",
    description="Incompressible flow through any restriction with a known (calibrated or handbook) discharge "
                "coefficient: flow from differential pressure, or the differential pressure for a flow. With no "
                "pipe diameter it is a free orifice/nozzle (beta = 0), e.g. a hole in a tank or a 3D-printed jet.",
    inputs=[Input("throat_diameter", "m", "orifice/throat diameter d", gt=0),
            Input("discharge_coefficient", "1", "discharge coefficient C (1 = ideal; use a calibrated or handbook "
                  "value for your device)", gt=0, max=1.05),
            Input("density", "kg/m^3", "fluid density", gt=0, max=25000),
            Input("pipe_diameter", "m", "upstream pipe diameter D (omit for a free orifice)", optional=True, gt=0),
            Input("flow_rate", "m^3/s", "volume flow rate (to get the dp)", optional=True, gt=0),
            Input("differential_pressure", "Pa", "differential pressure (to get the flow)", optional=True, gt=0)],
    outputs=[Output("flow_rate", "m^3/s", "volume flow rate"),
             Output("differential_pressure", "Pa", "differential pressure"),
             Output("throat_velocity", "m/s", "mean velocity in the throat Q / (pi d^2/4)"),
             Output("beta", "1", "d/D (0 for a free orifice)")],
    formula=[("Q = C / sqrt(1 - beta^4) * (pi/4) d^2 * sqrt(2 dp / rho)", BASIC),
             "dp = (rho/2) (Q (pi d^2/4)^-1 sqrt(1 - beta^4) / C)^2"],
    assumptions=["incompressible flow (gases: dp < ~2-5% of absolute pressure)", "C is valid for this geometry and "
                 "Reynolds number"],
    citations=[BASIC],
    confidence="high",
    accuracy="as good as the discharge coefficient supplied",
    constraints=[Constraint.exactly(1, ["flow_rate", "differential_pressure"]),
                 Constraint("throat_diameter < pipe_diameter",
                            lambda v: v["pipe_diameter"] is None or v["throat_diameter"] < v["pipe_diameter"],
                            fix="the throat must be smaller than the pipe")],
    tags=["orifice", "flow coefficient", "discharge coefficient", "nozzle", "jet", "restrictor", "differential "
          "pressure", "flow measurement", "hole flow"],
    golden=[
        Golden({"throat_diameter": "10 mm", "discharge_coefficient": 0.61, "density": "998.16 kg/m^3",
                "differential_pressure": "10 kPa"}, {"flow_rate": 2.14454238e-4, "beta": 0.0}, rel_tol=1e-8,
               kind="hand", source="hand: Q = 0.61*(pi/4)(0.01^2)*sqrt(2*10000/998.16) = 2.144542e-4 m^3/s"),
        Golden({"throat_diameter": "25 mm", "discharge_coefficient": 0.61, "density": "998.16 kg/m^3",
                "pipe_diameter": "50 mm", "differential_pressure": "5 kPa"}, {"flow_rate": 9.78845198e-4},
               rel_tol=1e-8, kind="hand",
               source="hand: Q = 0.61/sqrt(1-0.0625)*(pi/4)(0.025^2)*sqrt(2*5000/998.16) = 9.788452e-4 m^3/s"),
        Golden({"throat_diameter": "10 mm", "discharge_coefficient": 0.61, "density": "998.16 kg/m^3",
                "flow_rate": "2.14454238e-4 m^3/s"}, {"differential_pressure": 10000.0}, rel_tol=1e-7, kind="hand",
               source="hand: inverse of the first case -> dp = 10 kPa"),
    ],
)
def dp_flowmeter_generic(throat_diameter, discharge_coefficient, density, pipe_diameter, flow_rate,
                         differential_pressure):
    beta = 0.0 if pipe_diameter is None else throat_diameter / pipe_diameter
    a = math.pi / 4.0 * throat_diameter ** 2
    k = discharge_coefficient / math.sqrt(1.0 - beta ** 4) * a
    if flow_rate is None:
        flow_rate = k * math.sqrt(2.0 * differential_pressure / density)
    else:
        differential_pressure = density / 2.0 * (flow_rate / k) ** 2
    return {"flow_rate": flow_rate, "differential_pressure": differential_pressure, "throat_velocity": flow_rate / a,
            "beta": beta}


# =====================================================================================================================
@calculator(
    id="weir_flow",
    title="Sharp-crested weir flow: rectangular or V-notch (triangular)",
    description="Open-channel flow over a sharp-crested rectangular weir of crest width b, or a triangular "
                "(V-notch) weir of notch angle theta, from the head H measured upstream above the crest.",
    inputs=[Input("weir_type", description="weir shape", choices={"rectangular": "give crest_width",
                                                                  "v_notch": "give notch_angle"}),
            Input("head", "m", "head H above the crest (or notch vertex), measured upstream", gt=0),
            Input("discharge_coefficient", "1", "weir discharge coefficient Cd (sharp-crested weirs are typically "
                  "about 0.6; use a calibrated value)", gt=0, max=1),
            Input("crest_width", "m", "crest width b (rectangular weir)", optional=True, gt=0),
            Input("notch_angle", "deg", "included notch angle theta (V-notch, 90 deg common)", optional=True,
                  gt=0, lt=180),
            Input("g", "m/s^2", "acceleration of gravity", default="9.80665 m/s^2", default_note=SI_G0, gt=0,
                  max=300)],
    outputs=[Output("flow_rate", "m^3/s", "volume flow over the weir")],
    formula=["rectangular: Q = Cd (2/3) b sqrt(2 g) H^1.5", "V-notch: Q = Cd (8/15) tan(theta/2) sqrt(2 g) H^2.5"],
    assumptions=["sharp crest, fully ventilated nappe", "negligible approach velocity", "Cd appropriate for the "
                 "weir (contractions, head range)"],
    citations=[WEIRS],
    confidence="medium",
    accuracy="depends on Cd; calibrated V-notch weirs ~1-2%",
    tags=["weir", "v-notch", "open channel", "flow measurement", "spillway", "rectangular weir", "triangular weir"],
    golden=[
        Golden({"weir_type": "rectangular", "head": "0.1 m", "discharge_coefficient": 0.62, "crest_width": "0.5 m"},
               {"flow_rate": 0.0289431483}, rel_tol=1e-8, kind="hand",
               source="hand: Q = 0.62*(2/3)*sqrt(2*9.80665)*0.5*0.1^1.5 = 0.0289431 m^3/s"),
        Golden({"weir_type": "v_notch", "head": "0.15 m", "discharge_coefficient": 0.58, "notch_angle": "90 deg"},
               {"flow_rate": 0.0119379623}, rel_tol=1e-8, kind="hand",
               source="hand: Q = 0.58*(8/15)*tan(45 deg)*sqrt(2*9.80665)*0.15^2.5 = 0.0119380 m^3/s"),
        Golden({"weir_type": "v_notch", "head": "0.15 m", "discharge_coefficient": 0.58}, raises="InputError",
               kind="hand", source="V-notch without notch_angle -> refused"),
    ],
)
def weir_flow(weir_type, head, discharge_coefficient, crest_width, notch_angle, g):
    if weir_type == "rectangular":
        if crest_width is None:
            raise InputError("a rectangular weir needs crest_width", field="crest_width", fix="give crest_width")
        q = discharge_coefficient * 2.0 / 3.0 * crest_width * math.sqrt(2.0 * g) * head ** 1.5
    else:
        if notch_angle is None:
            raise InputError("a V-notch weir needs notch_angle", field="notch_angle", fix="give notch_angle, e.g. '90 deg'")
        q = discharge_coefficient * 8.0 / 15.0 * math.tan(math.radians(notch_angle) / 2.0) * math.sqrt(2.0 * g) * head ** 2.5
    return {"flow_rate": q}
