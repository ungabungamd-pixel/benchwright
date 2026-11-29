"""Template calculators. Each one shows a part of the contract; read them top to bottom."""
from __future__ import annotations

from engcalc.core import Golden, Input, Output, calculator, cite, get_table

# One Citation object per source, reused by every calculator that relies on it.
INCROPERA7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass "
              "Transfer, 7th ed., John Wiley & Sons (2011)")
FOURIER = cite(INCROPERA7, "Sec. 1.2.1, Eqs. 1.1-1.2 (Fourier's law); Sec. 3.1.1, Eqs. 3.4 and 3.6 "
                           "(plane wall, conduction resistance)")


# 1) A plain closed-form calculator ---------------------------------------------------------------
@calculator(
    id="plane_wall_conduction",
    title="Steady 1-D conduction through a plane wall",
    description="Heat rate, heat flux and thermal resistance of a flat wall with fixed surface temperatures "
                "(Fourier's law).",
    inputs=[
        Input("k", "W/(m*K)", "thermal conductivity of the wall material", gt=0, max=5000,
              range_note="no engineering solid exceeds ~5000 W/(m*K)"),
        Input("area", "m^2", "wall area normal to the heat flow", gt=0),
        Input("thickness", "m", "wall thickness in the direction of heat flow", gt=0,
              fix="thickness must be positive; check the unit (e.g. '150 mm')"),
        # A temperature DIFFERENCE: declare delta_K. '250 degC' given here is read as a 250 K difference.
        Input("delta_t", "delta_K", "temperature difference between the two wall surfaces (hot minus cold)",
              min=0),
    ],
    outputs=[
        Output("q", "W", "heat rate through the wall"),
        Output("heat_flux", "W/m^2", "heat flux q'' = q / A"),
        Output("r_th", "K/W", "conduction thermal resistance L/(k A)"),
    ],
    formula=["q'' = k * dT / L", "q = q'' * A", "R_th = L / (k * A)"],
    assumptions=["steady state", "one-dimensional conduction through the thickness", "constant conductivity k",
                 "no internal heat generation", "surface temperatures are known"],
    citations=[FOURIER],
    confidence="high",
    tags=["heat", "conduction", "fourier", "wall", "insulation", "thermal resistance", "heat loss"],
    golden=[
        Golden({"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0.15 m", "delta_t": "250 K"},
               {"q": "1700 W", "heat_flux": "2833 W/m^2"}, rel_tol=2e-4,
               source="Incropera 7e Example 1.1 (furnace wall, fireclay brick, 0.5 m x 1.2 m, 1400 K / 1150 K): "
                      "q'' = 2833 W/m^2, q = 1700 W", kind="published"),
        Golden({"k": "0.04 W/(m*K)", "area": "2 m^2", "thickness": "50 mm", "delta_t": "20 K"},
               {"q": 32.0, "heat_flux": 16.0, "r_th": 0.625},
               source="hand: q = 0.04*2*20/0.05 = 32 W; q'' = 32/2 = 16 W/m^2; R = 0.05/(0.04*2) = 0.625 K/W",
               kind="hand"),
        Golden({"k": "1.7 W/mK", "area": "0.6 m^2", "thickness": "150 mm", "delta_t": "250 degC"},
               {"q": 1700.0}, rel_tol=1e-9,
               source="hand: same as Incropera Ex. 1.1; '250 degC' on a delta_K input is a 250 K difference, "
                      "q = 1.7*0.6*250/0.15 = 1700 W", kind="hand"),
        Golden({"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0 mm", "delta_t": "250 K"},
               raises="RangeError", source="thickness must be > 0", kind="hand",
               note="error golden: refusal of a zero thickness = invalid geometry"),
        Golden({"k": 1.7, "area": "0.6 m^2", "thickness": "0.15 m", "delta_t": "250 K"},
               raises="InputError", source="a bare number for a dimensional input is refused (k = 1.7 has no unit)",
               kind="hand"),
    ],
)
def plane_wall_conduction(k, area, thickness, delta_t):
    """q = k A dT / L (Incropera 7e Eq. 3.4)."""
    flux = k * delta_t / thickness
    return {"q": flux * area, "heat_flux": flux, "r_th": thickness / (k * area)}


# 2) A calculator whose input is a row of a lookup table -------------------------------------------
@calculator(
    id="wall_conduction_material",
    title="Plane-wall conduction for a tabulated material (300 K)",
    description="Plane-wall heat rate using the thermal conductivity of a material from table "
                "template.solids_300k (properties at 300 K).",
    inputs=[
        Input("material", description="wall material (a row of template.solids_300k)",
              table="template.solids_300k"),
        Input("area", "m^2", "wall area normal to the heat flow", gt=0),
        Input("thickness", "m", "wall thickness", gt=0),
        Input("delta_t", "delta_K", "temperature difference across the wall", min=0, soft_max=100,
              soft_note="k is evaluated at 300 K; large temperature spans change k"),
    ],
    outputs=[Output("q", "W", "heat rate through the wall"),
             Output("k_used", "W/(m*K)", "thermal conductivity taken from the table")],
    formula=["k = table(template.solids_300k, material).k", "q = k * A * dT / L"],
    assumptions=["steady 1-D conduction", "k evaluated at 300 K and taken as constant",
                 "pure / nominal material as tabulated"],
    citations=[FOURIER, cite(INCROPERA7, "Appendix A, Table A.1 (properties of metallic solids at 300 K)")],
    confidence="high",
    tags=["conduction", "material", "copper", "aluminum", "stainless", "wall"],
    golden=[
        Golden({"material": "copper_pure", "area": "1 m^2", "thickness": "10 mm", "delta_t": "1 K"},
               {"q": 40100.0, "k_used": 401.0},
               source="hand: k(copper, 300 K) = 401 W/(m*K) (Incropera 7e Table A.1); q = 401*1*1/0.01 = 40100 W",
               kind="hand"),
        Golden({"material": "Aluminum Pure", "area": "0.5 m^2", "thickness": "2 cm", "delta_t": "10 K"},
               {"q": 59250.0, "k_used": 237.0},
               source="hand: k(aluminum, 300 K) = 237 W/(m*K) (Incropera 7e Table A.1); "
                      "q = 237*0.5*10/0.02 = 59250 W", kind="hand"),
        Golden({"material": "unobtainium", "area": "1 m^2", "thickness": "1 m", "delta_t": "1 K"},
               raises="InputError", source="material not in table -> refused with the list of rows", kind="hand"),
    ],
)
def wall_conduction_material(material, area, thickness, delta_t):
    """Look up k in the table (the row's citation is attached to the result automatically)."""
    k = get_table("template.solids_300k").value("k", {"material": material})
    return {"q": k * area * delta_t / thickness, "k_used": k}


# 3) A calculator that interpolates a table along an axis -------------------------------------------
@calculator(
    id="air_properties",
    title="Air properties at 1 atm (interpolated, 250-400 K)",
    description="Kinematic viscosity, thermal conductivity and Prandtl number of dry air at atmospheric "
                "pressure, linearly interpolated in table template.air_1atm.",
    inputs=[Input("t", "K", "air temperature (absolute)", min=250, max=400,
                  range_note="range covered by the template table; no extrapolation")],
    outputs=[Output("nu", "m^2/s", "kinematic viscosity"),
             Output("k", "W/(m*K)", "thermal conductivity"),
             Output("pr", "1", "Prandtl number")],
    formula=["y(T) = y1 + (T - T1) * (y2 - y1) / (T2 - T1)  (linear interpolation between tabulated rows)"],
    assumptions=["dry air at 1 atm", "linear interpolation between adjacent rows is adequate"],
    citations=[cite(INCROPERA7, "Appendix A, Table A.4 (thermophysical properties of gases at atmospheric "
                                "pressure: air)")],
    confidence="medium",
    accuracy="interpolation error well below the table's own uncertainty for 50 K row spacing",
    tags=["air", "properties", "viscosity", "conductivity", "prandtl", "interpolation"],
    golden=[
        Golden({"t": "300 K"}, {"nu": 15.89e-6, "k": 0.0263, "pr": 0.707}, rel_tol=1e-9,
               source="Incropera 7e Table A.4, air at 300 K: nu = 15.89e-6 m^2/s, k = 26.3e-3 W/(m*K), Pr = 0.707",
               kind="published"),
        Golden({"t": "77 degF"}, {"nu": 15.72535e-6, "k": 0.026152, "pr": 0.707481}, rel_tol=1e-9,
               source="hand: 77 degF = 298.15 K; f = (298.15-250)/50 = 0.963; nu = 11.44 + 0.963*(15.89-11.44) = "
                      "15.72535e-6; k = 22.3 + 0.963*4.0 = 26.152e-3; Pr = 0.720 - 0.963*0.013 = 0.707481",
               kind="hand"),
        Golden({"t": "500 K"}, raises="RangeError", source="above the 400 K table limit -> refused", kind="hand"),
    ],
)
def air_properties(t):
    tbl = get_table("template.air_1atm")
    row = tbl.lookup({}, t, ["nu", "k", "pr"])["values"]
    return {"nu": row["nu"]["value"], "k": row["k"]["value"], "pr": row["pr"]["value"]}
