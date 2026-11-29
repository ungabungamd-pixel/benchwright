"""Property lookups for heat-transfer work (thin calculators over the cited tables): air thermophysical properties
at 1 atm (incl. cp, alpha, Pr), solids at room temperature (incl. insulation and building materials), and typical
surface emissivities. Saturated-water properties: use fluids.water_properties (NIST data); the thermal domain's own
Incropera Table A.6 copy (table thermal.water_saturated) feeds the convection correlations."""
from __future__ import annotations

from engcalc.core import Golden, Input, Output, calculator, cite, get_table

from ._helpers import C_TABLE_A1, C_TABLE_A4, INC7, solid_props


@calculator(
    id="air_properties",
    title="Air heat-transfer properties at 1 atm (rho, cp, mu, nu, k, alpha, Pr), 100-1200 K",
    description="Thermophysical properties of dry air at atmospheric pressure, linearly interpolated in table "
                "thermal.air_1atm (Incropera 7e Table A.4). Use the film temperature for convection problems.",
    inputs=[Input("t", "K", "air temperature (absolute)", min=100, max=1200,
                  range_note="range of the tabulated data; no extrapolation")],
    outputs=[Output("rho", "kg/m^3", "density"), Output("cp", "J/(kg*K)", "specific heat"),
             Output("mu", "Pa*s", "dynamic viscosity"), Output("nu", "m^2/s", "kinematic viscosity"),
             Output("k", "W/(m*K)", "thermal conductivity"), Output("alpha", "m^2/s", "thermal diffusivity"),
             Output("pr", "1", "Prandtl number"), Output("beta", "1/K", "expansion coefficient 1/T (ideal gas)")],
    formula=["y(T) = linear interpolation between tabulated rows", "beta = 1/T (ideal gas)"],
    assumptions=["dry air", "p = 1 atm (rho, nu, alpha scale with 1/p for other pressures)"],
    citations=[C_TABLE_A4],
    confidence="medium",
    accuracy="table transcription cross-checked to <0.5 %; interpolation error << 1 % at 50 K spacing",
    tags=["air properties", "air density", "viscosity", "thermal conductivity of air", "prandtl", "film "
          "temperature"],
    golden=[
        Golden({"t": "300 K"}, {"rho": 1.1614, "cp": 1007.0, "mu": 184.6e-7, "nu": 15.89e-6, "k": 0.0263,
                                "alpha": 22.5e-6, "pr": 0.707}, rel_tol=1e-9,
               source="Incropera 7e Table A.4, air at 300 K: rho = 1.1614, cp = 1.007 kJ/(kg*K), mu = 184.6e-7, "
                      "nu = 15.89e-6, k = 26.3e-3, alpha = 22.5e-6, Pr = 0.707", kind="published"),
        Golden({"t": "1000 K"}, {"rho": 0.3482, "k": 0.0667, "pr": 0.726}, rel_tol=1e-9,
               source="Incropera 7e Table A.4, air at 1000 K: rho = 0.3482, k = 66.7e-3, Pr = 0.726",
               kind="published"),
        Golden({"t": "77 degF"}, {"nu": 15.72535e-6, "k": 0.026152, "pr": 0.707481}, rel_tol=1e-6,
               source="hand: 77 degF = 298.15 K; f = (298.15 - 250)/50 = 0.963; nu = 11.44 + 0.963*4.45 = 15.72535e-6; "
                      "k = 22.3 + 0.963*4.0 = 26.152e-3; Pr = 0.720 - 0.963*0.013 = 0.707481", kind="hand"),
        Golden({"t": "50 K"}, raises="RangeError", source="below the 100 K table limit -> refused", kind="hand"),
    ],
)
def air_properties(t):
    v = get_table("thermal.air_1atm").lookup({}, t, ["rho", "cp", "mu", "nu", "k", "alpha", "pr"])["values"]
    out = {c: v[c]["value"] for c in v}
    out["beta"] = 1.0 / t
    return out


@calculator(
    id="solid_properties",
    title="Thermal properties of solids incl. insulation and building materials (k, rho, cp, alpha)",
    description="Thermal conductivity, density, specific heat and thermal diffusivity of metals, ceramics, "
                "building and insulation materials from table thermal.solids (Incropera 7e Tables A.1-A.3).",
    inputs=[Input("material", description="material (row of thermal.solids)", table="thermal.solids")],
    outputs=[Output("k", "W/(m*K)", "thermal conductivity"), Output("rho", "kg/m^3", "density"),
             Output("cp", "J/(kg*K)", "specific heat"), Output("alpha", "m^2/s", "thermal diffusivity k/(rho cp)"),
             Output("t_ref", "K", "temperature of the tabulated values")],
    formula=["alpha = k / (rho cp)"],
    assumptions=["values at the reference temperature (300 K; ice 273 K)", "nominal composition"],
    citations=[C_TABLE_A1, cite(INC7, "Appendix A, Tables A.2 (nonmetallic solids) and A.3 (common materials)")],
    confidence="medium",
    tags=["material properties", "thermal conductivity", "density", "specific heat", "diffusivity", "aluminum",
          "copper", "steel", "insulation"],
    golden=[
        Golden({"material": "copper_pure"}, {"k": 401.0, "rho": 8933.0, "cp": 385.0, "alpha": 117e-6}, rel_tol=5e-3,
               source="Incropera 7e Table A.1, pure copper at 300 K: rho = 8933, cp = 385, k = 401, alpha = 117e-6",
               kind="published"),
        Golden({"material": "stainless_aisi_304"}, {"k": 14.9, "alpha": 3.95e-6}, rel_tol=2e-3,
               source="Incropera 7e Table A.1, AISI 304 at 300 K: k = 14.9, alpha = 3.95e-6 m^2/s", kind="published"),
        Golden({"material": "aluminum_pure"}, {"alpha": 9.7135e-5}, rel_tol=1e-4,
               source="hand: alpha = 237/(2702*903) = 9.7135e-5 m^2/s", kind="hand"),
        Golden({"material": "gypsum_plaster_board"}, raises="InputError",
               source="row has no tabulated cp -> refused with a fix", kind="hand"),
    ],
)
def solid_properties(material):
    p = solid_props(material)
    return {"k": p["k"], "rho": p["rho"], "cp": p["cp"], "alpha": p["k"] / (p["rho"] * p["cp"]), "t_ref": p["T_ref"]}


@calculator(
    id="surface_emissivity",
    title="Tabulated total emissivity of a surface (paints; metals, glass, water UNVERIFIED)",
    description="Total emissivity of a surface at its tabulated temperature (300 K) from table thermal.emissivity "
                "(Incropera 7e Table A.11), with whether it is the hemispherical or normal value. Only the paint "
                "rows are verified and offered by default; the polished / anodized metal, glass, water and skin "
                "rows are UNVERIFIED and refused unless include_unverified is set. LOW confidence: finish, "
                "oxidation and coating thickness dominate; measure the surface (or use the coating data sheet) "
                "for design.",
    inputs=[Input("surface", description="surface (row of thermal.emissivity)", table="thermal.emissivity")],
    outputs=[Output("emissivity", "1", "tabulated total emissivity"),
             Output("t_ref", "K", "temperature of the tabulated value"),
             Output("measure", "text", "'hemispherical' or 'normal' total emissivity, as marked in the source"),
             Output("finish", "text", "surface condition")],
    formula=["table lookup (no interpolation, no temperature correction)"],
    assumptions=["diffuse gray surface", "value valid near t_ref (300 K)",
                 "normal emissivity used as hemispherical where only the normal value is tabulated (polished "
                 "metals: hemispherical is somewhat higher)"],
    citations=[cite(INC7, "Appendix A, Table A.11 (total, normal (n) or hemispherical (h) emissivity of selected "
                          "surfaces)")],
    confidence="low",
    tags=["emissivity", "emittance", "anodized", "black paint", "white paint", "polished aluminum", "radiation",
          "ir camera"],
    golden=[
        Golden({"surface": "paint_black"},
               {"emissivity": 0.98, "t_ref": 300.0, "measure": "hemispherical", "finish": "black paint (Parsons)"},
               rel_tol=1e-12,
               source="hand (table-lookup check): row paint_black = Incropera 7e Table A.11 black (Parsons) paint, "
                      "(h), 300 K: emissivity = 0.98 (matched to a web reproduction of the table, see table notes)",
               kind="hand"),
        Golden({"surface": "paint_white_acrylic"}, {"emissivity": 0.90, "measure": "hemispherical"},
               rel_tol=1e-12,
               source="hand (table-lookup check): row paint_white_acrylic = Incropera 7e Table A.11 white acrylic "
                      "paint, (h), 300 K: emissivity = 0.90 (matched to a web reproduction of the table)",
               kind="hand"),
        Golden({"surface": "aluminum_anodized"}, raises="InputError",
               source="UNVERIFIED row (value recalled, not checked) -> refused by default", kind="hand"),
    ],
)
def surface_emissivity(surface):
    # An UNVERIFIED row only gets here if the caller passed include_unverified (the input check refuses it
    # otherwise), so the lookup may read it - with a loud warning.
    res = get_table("thermal.emissivity").lookup({"surface": surface}, None,
                                                  ["emissivity", "T_ref", "measure", "finish"],
                                                  include_unverified=True)
    v, w = res["values"], []
    if res.get("confidence") == "unverified":
        w.append(f"UNVERIFIED table row {surface!r}: the value was recalled, not checked against the printed "
                 "source; do not use it for design without an independent emissivity value")
    return {"emissivity": v["emissivity"]["value"], "t_ref": v["T_ref"]["value"], "measure": v["measure"]["value"],
            "finish": v["finish"]["value"], "_warnings": w}
