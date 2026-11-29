"""Extended surfaces: straight rectangular and pin fins (Incropera Table 3.4 tip conditions), annular fins (Bessel
function efficiency, Table 3.5) and plate-fin heat sinks (overall surface efficiency, Eqs. 3.102-3.108)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, calculator, cite

from ._helpers import AS1964, DLMF, INC7, bessel_i_scaled, bessel_k_scaled, solid_k

C_FIN = cite(INC7, "Sec. 3.6.2-3.6.4, Table 3.4 (fins of uniform cross section, cases A, B, D); Eq. 3.81 "
                   "(fin effectiveness); Eq. 3.86 (fin efficiency); Eq. 3.89 (corrected length L_c)")
C_FIN_ANNULAR = cite(INC7, "Sec. 3.6.5, Table 3.5 (efficiency of an annular fin of rectangular profile, "
                           "r_2c = r_2 + t/2, m = sqrt(2h/(k t)))")
C_FIN_ARRAY = cite(INC7, "Sec. 3.6.5, Eqs. 3.102-3.108 (fin arrays: overall surface efficiency eta_o and "
                         "R_t,o = 1/(eta_o h A_t))")
C_BESSEL = cite(DLMF, "Sec. 10.25 (modified Bessel functions I, K) and Eq. 10.32.9 (K integral)",
                url="https://dlmf.nist.gov/10.25")

_K_IN = Input("k", "W/(m*K)", "fin thermal conductivity (omit if 'material' is given)", optional=True, gt=0,
              max=5000)
_MAT_IN = Input("material", description="fin material from table thermal.solids (omit if 'k' is given)",
                table="thermal.solids", optional=True)
_K_OR_MAT = Constraint.exactly(1, ["k", "material"], fix="give either k or material (e.g. 'aluminum_pure')")


# =================================================================================================
@calculator(
    id="fin_straight",
    title="Straight fin or pin fin heat rate, efficiency and effectiveness (uniform cross section)",
    description="Heat rate from a rectangular straight fin (thickness t, width w) or a circular pin fin "
                "(diameter D) of uniform cross section, for a convective, adiabatic or corrected-length tip. Also "
                "returns the infinite-fin heat rate and the length beyond which the fin acts as infinite.",
    inputs=[Input("profile", description="fin cross section", choices={
                "rectangular": "straight rectangular fin: give thickness and width",
                "pin": "circular pin fin: give diameter"}),
            _K_IN, _MAT_IN,
            Input("h", "W/(m^2*K)", "convection coefficient on the fin surface", gt=0),
            Input("length", "m", "fin length from base to tip", gt=0),
            Input("delta_t_base", "delta_K", "base temperature minus fluid temperature, theta_b", min=0),
            Input("thickness", "m", "rectangular fin thickness t", optional=True, gt=0),
            Input("width", "m", "rectangular fin width w (dimension along the base)", optional=True, gt=0),
            Input("diameter", "m", "pin fin diameter D", optional=True, gt=0),
            Input("tip", description="tip boundary condition", choices={
                "convective": "Table 3.4 case A: convection from the tip",
                "adiabatic": "Table 3.4 case B: insulated tip",
                "corrected_length": "adiabatic tip with L_c = L + t/2 (rectangular) or L + D/4 (pin), Eq. 3.89"},
                default="convective", default_note="the physically complete case (Incropera case A)")],
    outputs=[Output("q_fin", "W", "fin heat rate"),
             Output("efficiency", "1", "fin efficiency q_f / (h A_f theta_b)"),
             Output("effectiveness", "1", "fin effectiveness q_f / (h A_c theta_b)"),
             Output("m", "1/m", "fin parameter m = sqrt(h P / (k A_c))"),
             Output("tip_excess_ratio", "1", "theta(L)/theta_b, tip excess temperature over base excess"),
             Output("q_infinite", "W", "heat rate of an infinitely long fin, M = sqrt(h P k A_c) theta_b"),
             Output("length_infinite", "m", "length beyond which the fin is effectively infinite, 2.65/m "
                                            "(tanh(mL) > 0.99)")],
    formula=["m = sqrt(h P/(k A_c)), M = sqrt(h P k A_c) theta_b",
             "A: q = M (sinh mL + (h/mk) cosh mL)/(cosh mL + (h/mk) sinh mL); A_f = P L + A_c",
             "B: q = M tanh(mL); A_f = P L", "corrected: q = M tanh(m L_c); A_f = P L_c",
             "efficiency = q/(h A_f theta_b); effectiveness = q/(h A_c theta_b)"],
    assumptions=["steady state", "one-dimensional conduction along the fin", "constant k and uniform h",
                 "no heat generation", "negligible radiation (or include it in h)"],
    citations=[C_FIN, cite(INC7, "Example 3.9 (long pin fins, infinite-fin heat rate and L_inf = 2.65/m)")],
    constraints=[_K_OR_MAT],
    confidence="high",
    tags=["fin", "pin fin", "heat sink", "extended surface", "fin efficiency", "fin effectiveness",
          "rectangular fin", "spine"],
    golden=[
        Golden({"profile": "pin", "k": "398 W/(m*K)", "h": "100 W/(m^2*K)", "length": "1 m", "delta_t_base": "75 K",
                "diameter": "5 mm"}, {"q_infinite": 8.3, "length_infinite": 0.19}, rel_tol=1e-2, abs_tol=0.005,
               source="Incropera 7e Example 3.9 (5 mm copper rod, k = 398, h = 100, 100 degC base in 25 degC air): "
                      "q_f = 8.3 W, L_inf = 0.19 m", kind="published"),
        Golden({"profile": "pin", "k": "180 W/(m*K)", "h": "100 W/(m^2*K)", "length": "1 m", "delta_t_base": "75 K",
                "diameter": "5 mm"}, {"q_infinite": 5.6, "length_infinite": 0.13}, rel_tol=1e-2, abs_tol=0.005,
               source="Incropera 7e Example 3.9 (2024 aluminum, k = 180): q_f = 5.6 W, L_inf = 0.13 m",
               kind="published"),
        Golden({"profile": "rectangular", "k": "200 W/(m*K)", "h": "50 W/(m^2*K)", "length": "30 mm",
                "delta_t_base": "50 K", "thickness": "2 mm", "width": "0.1 m", "tip": "adiabatic"},
               {"m": 15.968719, "q_fin": 14.227865, "efficiency": 0.92992585, "effectiveness": 28.455731,
                "tip_excess_ratio": 0.89528604}, rel_tol=1e-5,
               source="hand: P = 2(0.1+0.002) = 0.204 m, A_c = 2e-4 m^2, m = sqrt(50*0.204/(200*2e-4)) = sqrt(255) = "
                      "15.968719; mL = 0.4790616, tanh = 0.4454884; M = sqrt(50*0.204*200*2e-4)*50 = 31.937412; "
                      "q = 14.227865 W; eta = 0.4454884/0.4790616 = 0.9299259; eff = 14.227865/(50*2e-4*50) = "
                      "28.455731; theta_L/theta_b = 1/cosh(0.4790616) = 1/1.1169616 = 0.8952860", kind="hand"),
        Golden({"profile": "rectangular", "k": "200 W/(m*K)", "h": "50 W/(m^2*K)", "length": "30 mm",
                "delta_t_base": "50 K", "thickness": "2 mm", "width": "0.1 m"},
               {"q_fin": 14.625858, "efficiency": 0.92568723, "tip_excess_ratio": 0.88908517}, rel_tol=1e-6,
               source="hand (Table 3.4 case A): h/(mk) = 50/(15.968719*200) = 0.0156555; q = 31.937412*(sinh "
                      "0.4790616 + 0.0156555 cosh 0.4790616)/(cosh 0.4790616 + 0.0156555 sinh 0.4790616) = "
                      "14.625858 W; A_f = 0.204*0.03 + 2e-4 = 0.00632 m^2; eta = 14.625858/(50*0.00632*50) = "
                      "0.9256872", kind="hand"),
        Golden({"profile": "rectangular", "k": "200 W/(m*K)", "h": "50 W/(m^2*K)", "length": "30 mm",
                "delta_t_base": "50 K", "thickness": "2 mm", "width": "0.1 m", "tip": "corrected_length"},
               {"q_fin": 14.633728, "efficiency": 0.92559947}, rel_tol=1e-6,
               source="hand (Eq. 3.89): L_c = 0.03 + 0.001 = 0.031 m; q = 31.937412*tanh(15.968719*0.031) = "
                      "14.633728 W; eta = tanh(m L_c)/(m L_c) = 0.9255995", kind="hand"),
        Golden({"profile": "pin", "k": "398 W/(m*K)", "h": "100 W/(m^2*K)", "length": "1 m", "delta_t_base": "75 K"},
               raises="InputError", source="pin profile without diameter -> refused", kind="hand"),
    ],
)
def fin_straight(profile, k, material, h, length, delta_t_base, thickness, width, diameter, tip):
    kk, w = solid_k(k, material)
    if profile == "rectangular":
        if thickness is None or width is None:
            raise InputError("a rectangular fin needs thickness and width", fix="give thickness and width",
                             field="thickness" if thickness is None else "width")
        p, ac, lc_add = 2.0 * (width + thickness), width * thickness, thickness / 2.0
        if width < 5 * thickness:
            w.append("width is not >> thickness: perimeter includes the edges (P = 2(w + t)), still 1-D model")
    else:
        if diameter is None:
            raise InputError("a pin fin needs diameter", fix="give diameter", field="diameter")
        p, ac, lc_add = math.pi * diameter, math.pi * diameter ** 2 / 4.0, diameter / 4.0
    m = math.sqrt(h * p / (kk * ac))
    unit_m = math.sqrt(h * p * kk * ac)          # M per kelvin of base excess temperature
    ml = m * length
    ml_eff = min(ml, 700.0)                      # cosh/sinh overflow guard; ratios are converged by then
    sech = 2.0 * math.exp(-ml_eff) / (1.0 + math.exp(-2.0 * ml_eff))
    if tip == "convective":
        a = h / (m * kk)
        th = math.tanh(ml)
        q_unit = unit_m * (th + a) / (1.0 + a * th)     # = (sinh + a cosh)/(cosh + a sinh), overflow-free
        af = p * length + ac
        tip_ratio = sech / (1.0 + a * th)
    elif tip == "adiabatic":
        q_unit = unit_m * math.tanh(ml)
        af = p * length
        tip_ratio = sech
    else:
        lc = length + lc_add
        q_unit = unit_m * math.tanh(m * lc)
        af = p * lc
        x = min(m * lc, 700.0)
        tip_ratio = 2.0 * math.exp(-x) / (1.0 + math.exp(-2.0 * x))
    q = q_unit * delta_t_base
    big_m = unit_m * delta_t_base
    eta = q_unit / (h * af)
    eff = q_unit / (h * ac)
    if eff < 2.0:
        w.append(f"fin effectiveness {eff:.2f} < 2: the fin is hardly worthwhile (Incropera Sec. 3.6.4)")
    return {"q_fin": q, "efficiency": eta, "effectiveness": eff, "m": m, "tip_excess_ratio": tip_ratio,
            "q_infinite": big_m, "length_infinite": 2.65 / m, "_warnings": w}


# =================================================================================================
def annular_fin_efficiency(m: float, r1: float, r2c: float) -> float:
    """Incropera 7e Table 3.5 annular-fin efficiency, evaluated with exponentially scaled Bessel functions so
    that large arguments do not overflow (all factors of exp(+-x) cancel analytically)."""
    a, b = m * r1, m * r2c
    e = math.exp(2.0 * (a - b))     # < 1 since b > a
    k1a, i1b = bessel_k_scaled(1, a), bessel_i_scaled(1, b)
    i1a, k1b = bessel_i_scaled(1, a), bessel_k_scaled(1, b)
    i0a, k0a = bessel_i_scaled(0, a), bessel_k_scaled(0, a)
    num = k1a * i1b - e * i1a * k1b
    den = e * i0a * k1b + k0a * i1b
    c2 = (2.0 * r1 / m) / (r2c ** 2 - r1 ** 2)
    return c2 * num / den


@calculator(
    id="fin_annular",
    title="Annular (circumferential) fin efficiency and heat rate (rectangular profile)",
    description="Efficiency and heat rate of an annular fin of constant thickness on a tube or cylinder (motor "
                "housings, finned tubes, cylinder heads), from the exact Bessel-function solution with a "
                "corrected tip radius r2c = r2 + t/2.",
    inputs=[_K_IN, _MAT_IN,
            Input("h", "W/(m^2*K)", "convection coefficient on the fin", gt=0),
            Input("r_inner", "m", "fin base radius r1 (tube outer radius)", gt=0),
            Input("r_outer", "m", "fin tip radius r2", gt=0),
            Input("thickness", "m", "fin thickness t", gt=0),
            Input("delta_t_base", "delta_K", "base temperature minus fluid temperature", min=0)],
    outputs=[Output("efficiency", "1", "fin efficiency"),
             Output("q_fin", "W", "heat rate of one fin"),
             Output("area_fin", "m^2", "fin surface area 2 pi (r2c^2 - r1^2)"),
             Output("m", "1/m", "fin parameter sqrt(2h/(k t))")],
    formula=["m = sqrt(2 h/(k t)), r2c = r2 + t/2, A_f = 2 pi (r2c^2 - r1^2)",
             "eta = C2 [K1(m r1) I1(m r2c) - I1(m r1) K1(m r2c)] / [I0(m r1) K1(m r2c) + K0(m r1) I1(m r2c)], "
             "C2 = (2 r1/m)/(r2c^2 - r1^2)", "q = eta h A_f theta_b"],
    assumptions=["steady state", "one-dimensional radial conduction in a thin fin (t << r2 - r1)",
                 "constant k, uniform h", "tip convection via the corrected radius"],
    citations=[C_FIN_ANNULAR, C_BESSEL],
    constraints=[_K_OR_MAT, Constraint("r_outer > r_inner", lambda v: v["r_outer"] > v["r_inner"],
                                       fix="r_outer is the fin tip radius, larger than the base radius")],
    confidence="high",
    tags=["annular fin", "circular fin", "finned tube", "circumferential fin", "motor housing", "fin efficiency",
          "bessel"],
    golden=[
        Golden({"k": "200 W/(m*K)", "h": "1000 W/(m^2*K)", "r_inner": "10 mm", "r_outer": "19.5 mm",
                "thickness": "1 mm", "delta_t_base": "50 K"},
               {"m": 100.0, "efficiency": 0.69153977, "area_fin": 0.0018849556, "q_fin": 65.176088}, rel_tol=1e-6,
               source="hand with Bessel values printed in Abramowitz & Stegun Table 9.8: m = sqrt(2*1000/(200*0.001)) "
                      "= 100, m r1 = 1, m r2c = 2; K1(1) = 0.6019072, I1(2) = 1.5906369, I1(1) = 0.5651591, "
                      "K1(2) = 0.1398659, I0(1) = 1.2660659, K0(1) = 0.4210244; C2 = (0.02/100)/(4e-4 - 1e-4) = "
                      "0.6666667; eta = 0.6666667*(0.9574158 - 0.0790465)/(0.1770794 + 0.6696970) = 0.6915398; "
                      "A_f = 2 pi (4e-4 - 1e-4) = 0.0018850; q = 0.6915398*1000*0.0018850*50 = 65.176 W",
               kind="hand"),
        Golden({"k": "200 W/(m*K)", "h": "1000 W/(m^2*K)", "r_inner": "10 mm", "r_outer": "14.5 mm",
                "thickness": "1 mm", "delta_t_base": "50 K"},
               {"efficiency": 0.90852731}, rel_tol=1e-6,
               source="hand with A&S Table 9.8 values I1(1.5) = 0.9816664, K1(1.5) = 0.2773878: m r2c = 1.5; "
                      "C2 = (0.02/100)/(2.25e-4 - 1e-4) = 1.6; eta = 1.6*(0.6019072*0.9816664 - 0.5651591*0.2773878)"
                      "/(1.2660659*0.2773878 + 0.4210244*0.9816664) = 1.6*0.4341039/0.7644968 = 0.9085273",
               kind="hand"),
    ],
)
def fin_annular(k, material, h, r_inner, r_outer, thickness, delta_t_base):
    kk, w = solid_k(k, material)
    m = math.sqrt(2.0 * h / (kk * thickness))
    r2c = r_outer + thickness / 2.0
    eta = annular_fin_efficiency(m, r_inner, r2c)
    af = 2.0 * math.pi * (r2c ** 2 - r_inner ** 2)
    if thickness > 0.2 * (r_outer - r_inner):
        w.append("fin is thick relative to its height: the thin-fin (1-D) assumption is marginal")
    return {"efficiency": eta, "q_fin": eta * h * af * delta_t_base, "area_fin": af, "m": m, "_warnings": w}


# =================================================================================================
@calculator(
    id="plate_fin_heatsink",
    title="Plate-fin heat sink thermal resistance (fin array, overall surface efficiency)",
    description="Sink-to-ambient thermal resistance of a straight plate-fin heat sink with N fins on a base, "
                "from the fin efficiency (corrected length) and the overall surface efficiency of the array. "
                "h must be supplied (natural convection ~3-10, forced air ~10-100 W/(m^2*K)); see the "
                "convection calculators.",
    inputs=[Input("n_fins", "1", "number of fins", integer=True, min=1, max=1000),
            Input("fin_height", "m", "fin height from base to tip L", gt=0, max="2 m", range_note="heat-sink scale"),
            Input("fin_thickness", "m", "fin thickness t", gt=0),
            Input("fin_length", "m", "fin length along the flow / base depth w", gt=0),
            Input("base_width", "m", "base width W across the fins (>= N t)", gt=0),
            _K_IN, _MAT_IN,
            Input("h", "W/(m^2*K)", "average convection coefficient on fins and exposed base", gt=0),
            Input("delta_t_base", "delta_K", "base temperature minus ambient (for the heat rate)", optional=True,
                  min=0)],
    outputs=[Output("r_sink", "K/W", "sink-to-ambient thermal resistance 1/(eta_o h A_t)"),
             Output("fin_efficiency", "1", "efficiency of one fin (tanh(m L_c)/(m L_c))"),
             Output("overall_efficiency", "1", "overall surface efficiency eta_o"),
             Output("area_total", "m^2", "total heat transfer area N A_f + A_b"),
             Output("fin_gap", "m", "clear gap between adjacent fins"),
             Output("q", "W", "heat rate at delta_t_base (0 if not given)")],
    formula=["m = sqrt(2 h/(k t)), L_c = L + t/2, eta_f = tanh(m L_c)/(m L_c)", "A_f = 2 w L_c",
             "A_b = (W - N t) w, A_t = N A_f + A_b", "eta_o = 1 - (N A_f/A_t)(1 - eta_f)",
             "R = 1/(eta_o h A_t), q = theta_b / R"],
    assumptions=["uniform h on fins and base (supply a value appropriate to the fin gap and flow)",
                 "fins thin: w >> t, perimeter 2w", "isothermal base (no spreading resistance; add it separately)",
                 "steady state", "no radiation"],
    citations=[C_FIN_ARRAY, C_FIN],
    constraints=[_K_OR_MAT,
                 Constraint("base_width >= n_fins * fin_thickness",
                            lambda v: v["base_width"] >= v["n_fins"] * v["fin_thickness"],
                            fix="the fins do not fit on the base: reduce n_fins or fin_thickness")],
    confidence="high",
    accuracy="as good as the supplied h; the array model itself is standard (Incropera Sec. 3.6.5)",
    tags=["heat sink", "heatsink", "plate fin", "fin array", "extruded heat sink", "sink to ambient",
          "thermal resistance", "cooling"],
    golden=[
        Golden({"n_fins": 10, "fin_height": "30 mm", "fin_thickness": "1.5 mm", "fin_length": "50 mm",
                "base_width": "60 mm", "k": "200 W/(m*K)", "h": "10 W/(m^2*K)", "delta_t_base": "40 K"},
               {"fin_efficiency": 0.97950415, "area_total": 0.033, "overall_efficiency": 0.98090159,
                "r_sink": 3.0893038, "q": 12.947901, "fin_gap": 0.005}, rel_tol=1e-6,
               source="hand: m = sqrt(2*10/(200*0.0015)) = 8.1649658; L_c = 0.03075; mL_c = 0.2510727; "
                      "eta_f = tanh(0.2510727)/0.2510727 = 0.9795041; A_f = 2*0.05*0.03075 = 0.003075; "
                      "A_b = (0.06 - 0.015)*0.05 = 0.00225; A_t = 0.03075 + 0.00225 = 0.033 m^2; eta_o = 1 - "
                      "(0.03075/0.033)(1 - 0.9795041) = 0.9809016; R = 1/(0.9809016*10*0.033) = 3.0893 K/W; "
                      "q = 40/3.0893 = 12.948 W; gap = (0.06 - 0.015)/9 = 0.005 m", kind="hand"),
        Golden({"n_fins": 1, "fin_height": "30 mm", "fin_thickness": "2 mm", "fin_length": "0.1 m",
                "base_width": "2 mm", "k": "200 W/(m*K)", "h": "50 W/(m^2*K)"},
               {"fin_efficiency": 0.92693068, "fin_gap": 0.0}, rel_tol=1e-6,
               source="hand: single fin (thin-fin perimeter 2w): m = sqrt(2*50/(200*0.002)) = sqrt(250) = "
                      "15.811388; L_c = 0.03 + 0.001 = 0.031 m; m L_c = 0.4901530; eta_f = tanh(0.4901530)/0.4901530 "
                      "= 0.4543379/0.4901530 = 0.9269307", kind="hand"),
    ],
)
def plate_fin_heatsink(n_fins, fin_height, fin_thickness, fin_length, base_width, k, material, h, delta_t_base):
    kk, w = solid_k(k, material)
    lc = fin_height + fin_thickness / 2.0
    m = math.sqrt(2.0 * h / (kk * fin_thickness))
    eta_f = math.tanh(m * lc) / (m * lc)
    af = 2.0 * fin_length * lc
    ab = (base_width - n_fins * fin_thickness) * fin_length
    at = n_fins * af + ab
    eta_o = 1.0 - n_fins * af / at * (1.0 - eta_f)
    r = 1.0 / (eta_o * h * at)
    gap = (base_width - n_fins * fin_thickness) / (n_fins - 1) if n_fins > 1 else 0.0
    if n_fins > 1 and gap < 2e-3:
        w.append(f"fin gap {gap * 1e3:.2f} mm is very small: boundary layers merge and h drops sharply, "
                 "especially in natural convection")
    if delta_t_base is None:
        w.append("delta_t_base not given: q reported as 0")
    return {"r_sink": r, "fin_efficiency": eta_f, "overall_efficiency": eta_o, "area_total": at, "fin_gap": gap,
            "q": (delta_t_base or 0.0) / r, "_warnings": w}


_ = AS1964
