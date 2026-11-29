"""Material-level mechanics: specific stiffness/strength and Ashby indices, lightweight material comparison,
rule of mixtures for fibre composites, UTS from Brinell hardness, part mass.

(Elastic-constant conversion E/G/nu/K lives in mechanics_solids.elastic_constants_isotropic.)"""
from __future__ import annotations

import math

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, constants,
                          convert, fmt_number)

from ._helpers import ASHBY4, CALLISTER9, MATERIAL_CHOICES, SHIGLEY10, _norm, material_props, materials_with

ASHBY_IDX = cite(ASHBY4, "Ch. 5 (material indices for minimum mass: tie E/rho and sigma_f/rho, beam E^(1/2)/rho "
                         "and sigma_f^(2/3)/rho, panel E^(1/3)/rho and sigma_f^(1/2)/rho)")
CALL_ROM = cite(CALLISTER9, "Sec. 16.5 (continuous aligned fibre composites): longitudinal isostrain modulus "
                            "Ecl = Em*Vm + Ef*Vf, load ratio Ff/Fm = Ef*Vf/(Em*Vm), transverse isostress modulus "
                            "Ect = Em*Ef/(Vm*Ef + Vf*Em); Example Problems 16.1 and 16.2")
SHIG_HB = cite(SHIGLEY10, "Sec. 2-4 (hardness), Eq. 2-21 (steel: Su = 3.4 HB MPa = 0.5 HB kpsi) and Eq. 2-22 "
                          "(cast iron: Su = 1.58 HB - 86 MPa = 0.23 HB - 12.5 kpsi)")
ISO6506 = cite("ISO 6506-1:2014, Metallic materials - Brinell hardness test - Part 1: Test method",
               "Clause 7.4 (test force chosen so that the indentation diameter d lies between 0.24 D and 0.6 D) and "
               "Table 3 (recommended force-diameter index 0.102*F/D^2: steel, nickel and titanium alloys 30; cast "
               "iron 10 below 140 HBW and 30 at 140 HBW and above); Table 1 (HBW = 0.102*2F/(pi*D^2*(1 - "
               "sqrt(1 - d^2/D^2))))",
               url="https://cdn.standards.iteh.ai/samples/59671/94c5c89b88c04eafb3a8e551070a0474/ISO-6506-1-2014.pdf")
ASTM_A48 = cite("ASTM A48/A48M-03 (Reapproved 2016), Standard Specification for Gray Iron Castings",
                "Table 1 (tensile strength requirements: the lowest inch-pound class, No. 20, has a minimum tensile "
                "strength of 20 ksi = 138 MPa in separately cast test bars)")
MASS = cite("BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
            "Table 4 (derived units: density kg/m^3); weight W = m * g_n with standard gravity g_n = 9.80665 m/s^2 "
            "(3rd CGPM 1901)")

_MAT = dict(choices=MATERIAL_CHOICES, optional=True)


def _get3(material, youngs_modulus, density, strength):
    need = {"youngs_modulus": youngs_modulus, "density": density, "strength": strength}
    missing = [k for k, v in need.items() if v is None]
    vals, warns = ({}, [])
    if missing:
        if material is None:
            raise InputError(f"give a material or explicit values for: {', '.join(missing)}",
                             fix="pass material (e.g. al_6061_t6) or youngs_modulus, density and strength")
        vals, warns = material_props(material, missing)
    return {k: (v if v is not None else vals[k]) for k, v in need.items()}, warns


def _gcc(rho_kgm3: float) -> float:
    return convert(rho_kgm3, "kg/m^3", "g/cm^3")


# index name -> (function of E [GPa], rho [kg/m^3], sigma_f [MPa]; only the needed ones are used), unit, expression
_INDEX_FN = {
    "specific_modulus": (lambda e, rho, s: convert(convert(e, "GPa", "Pa") / rho, "J/kg", "MJ/kg"),
                         "MJ/kg", "E/rho"),
    "specific_strength": (lambda e, rho, s: convert(convert(s, "MPa", "Pa") / rho, "J/kg", "kJ/kg"),
                          "kJ/kg", "sigma_f/rho"),
    "beam_stiffness_index": (lambda e, rho, s: math.sqrt(e) / _gcc(rho), "GPa^0.5/(g/cm^3)", "E^(1/2)/rho"),
    "plate_stiffness_index": (lambda e, rho, s: e ** (1.0 / 3.0) / _gcc(rho), "GPa^(1/3)/(g/cm^3)", "E^(1/3)/rho"),
    "beam_strength_index": (lambda e, rho, s: s ** (2.0 / 3.0) / _gcc(rho), "MPa^(2/3)/(g/cm^3)",
                            "sigma_f^(2/3)/rho"),
    "plate_strength_index": (lambda e, rho, s: math.sqrt(s) / _gcc(rho), "MPa^0.5/(g/cm^3)", "sigma_f^(1/2)/rho"),
}


def _indices(e_gpa: float, rho_kgm3: float, s_mpa: float) -> dict[str, float]:
    return {k: f(e_gpa, rho_kgm3, s_mpa) for k, (f, _u, _x) in _INDEX_FN.items()}


@calculator(
    id="specific_stiffness_strength",
    title="Specific stiffness, specific strength and Ashby lightweight indices of a material",
    description="Stiffness-to-weight E/rho, strength-to-weight sigma/rho and Ashby material indices for minimum "
                "mass beams (E^1/2/rho, sigma^2/3/rho) and plates/panels (E^1/3/rho, sigma^1/2/rho). Tabulated "
                "material (metals use yield strength, filaments X-Y tensile strength) or explicit E, rho, strength.",
    inputs=[
        Input("material", description="tabulated material key (or give youngs_modulus, density, strength)", **_MAT),
        Input("youngs_modulus", "GPa", "Young's modulus E", gt=0, max="1200 GPa", optional=True, aliases=("e",)),
        Input("density", "kg/m^3", "density rho", gt=0, max=25000, optional=True, aliases=("rho",)),
        Input("strength", "MPa", "failure strength sigma_f (yield for metals, tensile for polymers)", gt=0,
              optional=True, aliases=("yield_strength", "sigma")),
    ],
    outputs=[
        Output("specific_modulus", "MJ/kg", "E/rho (1 MJ/kg = 1 GPa/(g/cm^3) = 1e6 m^2/s^2)"),
        Output("specific_strength", "kJ/kg", "sigma_f/rho (1 kJ/kg = 1 MPa/(g/cm^3))"),
        Output("beam_stiffness_index", "GPa^0.5/(g/cm^3)", "E^(1/2)/rho: light stiff beam"),
        Output("plate_stiffness_index", "GPa^(1/3)/(g/cm^3)", "E^(1/3)/rho: light stiff plate/panel"),
        Output("beam_strength_index", "MPa^(2/3)/(g/cm^3)", "sigma_f^(2/3)/rho: light strong beam"),
        Output("plate_strength_index", "MPa^0.5/(g/cm^3)", "sigma_f^(1/2)/rho: light strong plate/panel"),
    ],
    formula=[("tie: E/rho, sigma_f/rho; beam: E^(1/2)/rho, sigma_f^(2/3)/rho; plate: E^(1/3)/rho, "
              "sigma_f^(1/2)/rho (larger index = lighter part for the same stiffness/strength)", ASHBY_IDX)],
    assumptions=["isotropic material (printed and fibre parts are anisotropic)",
                 "indices compare shapes of the same geometry class (beam section scaled self-similarly, plate of "
                 "fixed area with free thickness)"],
    citations=[ASHBY_IDX],
    confidence="high",
    tags=["specific stiffness", "specific strength", "stiffness to weight", "strength to weight", "ashby",
          "material index", "lightweight", "weight saving", "material selection", "specific modulus"],
    constraints=[Constraint("material or all of youngs_modulus, density, strength",
                            lambda v: v["material"] is not None or None not in (v["youngs_modulus"], v["density"],
                                                                                v["strength"]),
                            fix="give a tabulated material, or youngs_modulus, density and strength")],
    golden=[
        Golden({"material": "al_6061_t6"},
               {"specific_modulus": 25.518519, "specific_strength": 102.222222, "beam_stiffness_index": 3.074297,
                "plate_stiffness_index": 1.518364, "beam_strength_index": 15.700336,
                "plate_strength_index": 6.153055}, rel_tol=1e-6,
               source="hand (6061-T6: E 68.9 GPa, rho 2.7 g/cm3, Sy 276 MPa): 68.9/2.7 = 25.518519 MJ/kg; "
                      "276/2.7 = 102.2222 kJ/kg; sqrt(68.9)/2.7 = 8.300602/2.7 = 3.074297; 68.9^(1/3)/2.7 = "
                      "4.099584/2.7 = 1.518364; 276^(2/3)/2.7 = 42.390908/2.7 = 15.700336; sqrt(276)/2.7 = "
                      "16.613248/2.7 = 6.153055", kind="hand"),
        Golden({"youngs_modulus": "207 GPa", "density": "7850 kg/m^3", "strength": "370 MPa"},
               {"specific_modulus": 26.369427, "specific_strength": 47.133758}, rel_tol=1e-6,
               source="hand (1018 CD steel): 207/7.85 = 26.369427 MJ/kg; 370/7.85 = 47.133758 kJ/kg", kind="hand"),
        Golden({"material": "pla_bambu_basic"}, {"specific_modulus": 2.161290, "specific_strength": 31.451613},
               rel_tol=1e-6, source="hand (PLA Basic: E 2680 MPa, rho 1.24, X-Y strength 39 MPa): 2.68/1.24 = "
                                    "2.161290 MJ/kg; 39/1.24 = 31.451613 kJ/kg", kind="hand"),
    ],
)
def specific_stiffness_strength(material, youngs_modulus, density, strength):
    p, warns = _get3(material, youngs_modulus, density, strength)
    out = _indices(p["youngs_modulus"], p["density"], p["strength"])
    out["_warnings"] = warns
    return out


_DESIGN = {
    "tie_stiffness": "tension member, given stiffness: index E/rho",
    "tie_strength": "tension member, given strength: index sigma_f/rho",
    "beam_stiffness": "beam in bending, given stiffness: index E^(1/2)/rho",
    "beam_strength": "beam in bending, given strength: index sigma_f^(2/3)/rho",
    "plate_stiffness": "plate/panel in bending, given stiffness: index E^(1/3)/rho",
    "plate_strength": "plate/panel in bending, given strength: index sigma_f^(1/2)/rho",
}
_IDX_KEY = {"tie_stiffness": "specific_modulus", "tie_strength": "specific_strength",
            "beam_stiffness": "beam_stiffness_index", "beam_strength": "beam_strength_index",
            "plate_stiffness": "plate_stiffness_index", "plate_strength": "plate_strength_index"}

# materials with a density and at least a modulus or a strength (FR-4 has no tabulated density -> not offered)
LIGHTWEIGHT_CHOICES = materials_with(["density"], any_of=("youngs_modulus", "strength"))


def _design_props(material: str, design: str, strength, which: str) -> tuple[dict, list[str]]:
    """Only the properties the design case needs: density + E (stiffness) or density + strength (strength)."""
    if design.endswith("_stiffness"):
        fix = (f"choose a *_strength design, or a material_{which} with a tabulated Young's modulus "
               "(metals, filaments, bulk polymers, glass)")
        p, w = material_props(material, ["density", "youngs_modulus"], fix=fix, field=f"material_{which}")
        if strength is not None:
            w.append(f"strength_{which} is not used for a stiffness design and was ignored")
        return p, w
    if strength is not None:
        p, w = material_props(material, ["density"], field=f"material_{which}")
        p["strength"] = strength
        w.append(f"material_{which}: explicit strength_{which} = {strength:g} MPa used instead of the table")
        return p, w
    fix = (f"pass strength_{which} (the failure/design strength of {_norm(material)} in MPa, e.g. from the "
           f"supplier) or choose a *_stiffness design case; glass and laminate strength depends on surface flaws, "
           f"edges and load duration, so this library tabulates none")
    return material_props(material, ["density", "strength"], fix=fix, field=f"material_{which}")


@calculator(
    id="lightweight_material_comparison",
    title="Which material is lighter for the same stiffness or strength? (mass ratio B/A)",
    description="Mass of a part made of material B relative to the same part in material A at equal stiffness "
                "or strength, for ties, beams or plates (Ashby indices): e.g. aluminium vs steel beam, PETG vs PLA "
                "bracket, titanium vs aluminium link, glass vs acrylic panel (stiffness). For *_strength designs "
                "of materials without a tabulated strength (glass), pass strength_a / strength_b.",
    inputs=[Input("material_a", description="reference material A (tabulated key)", choices=LIGHTWEIGHT_CHOICES),
            Input("material_b", description="alternative material B (tabulated key)", choices=LIGHTWEIGHT_CHOICES),
            Input("design", description="loading case and requirement", choices=_DESIGN),
            Input("strength_a", "MPa", "explicit failure strength of A for *_strength designs (overrides the "
                                       "table; required for glass)", gt=0, max="20000 MPa", optional=True),
            Input("strength_b", "MPa", "explicit failure strength of B for *_strength designs (overrides the "
                                       "table; required for glass)", gt=0, max="20000 MPa", optional=True)],
    outputs=[Output("mass_ratio_b_to_a", "1", "mass of the B part / mass of the A part (< 1: B is lighter)"),
             Output("lighter", "text", "which material gives the lighter part"),
             Output("index_a", "text", "material index of A with its unit and expression (same units as "
                                       "specific_stiffness_strength)"),
             Output("index_b", "text", "material index of B with its unit and expression")],
    formula=[("mass_B / mass_A = M_A / M_B, with M the material index of the design case", ASHBY_IDX),
             ("tie: M = E/rho or sigma_f/rho; beam: E^(1/2)/rho or sigma_f^(2/3)/rho; plate: E^(1/3)/rho or "
              "sigma_f^(1/2)/rho", ASHBY_IDX)],
    assumptions=["same geometry class and same stiffness/strength requirement", "isotropic materials",
                 "metals: yield strength; filaments: X-Y tensile strength; bulk polymers: low end of range; glass: "
                 "no tabulated strength (give strength_a / strength_b for strength designs)"],
    citations=[ASHBY_IDX],
    confidence="high",
    tags=["lightweight", "weight saving", "material selection", "compare materials", "aluminum vs steel",
          "lighter", "mass ratio", "ashby", "stiffness to weight", "strength to weight"],
    constraints=[Constraint("material_a != material_b", lambda v: v["material_a"] != v["material_b"],
                            fix="choose two different materials")],
    golden=[
        Golden({"material_a": "al_6061_t6", "material_b": "steel_1020_hr", "design": "beam_stiffness"},
               {"mass_ratio_b_to_a": 1.677376, "lighter": "al_6061_t6",
                "index_a": "3.0743 GPa^0.5/(g/cm^3) (E^(1/2)/rho)",
                "index_b": "1.8328 GPa^0.5/(g/cm^3) (E^(1/2)/rho)"}, rel_tol=1e-6,
               source="hand: M_al = sqrt(68.9)/2.7 = 3.074297; M_steel = sqrt(207)/7.85 = 1.832802; "
                      "m_steel/m_al = 3.074297/1.832802 = 1.677376", kind="hand"),
        Golden({"material_a": "al_6061_t6", "material_b": "ti_6al4v_annealed", "design": "tie_strength"},
               {"mass_ratio_b_to_a": 0.514596, "lighter": "ti_6al4v_annealed"}, rel_tol=1e-6,
               source="hand: M_al = 276/2.7 = 102.2222; M_ti = 880/4.43 = 198.6456; ratio = 102.2222/198.6456 = "
                      "0.514596", kind="hand"),
        Golden({"material_a": "al_6061_t6", "material_b": "glass_soda_lime", "design": "plate_stiffness"},
               {"mass_ratio_b_to_a": 0.921050, "lighter": "glass_soda_lime"}, rel_tol=1e-6,
               source="hand: M_al = 68.9^(1/3)/2.7 = 4.099584/2.7 = 1.518364; M_glass = 70^(1/3)/2.5 = "
                      "4.121285/2.5 = 1.648514; ratio = 1.518364/1.648514 = 0.921050", kind="hand"),
        Golden({"material_a": "al_6061_t6", "material_b": "glass_soda_lime", "design": "tie_strength",
                "strength_b": "30 MPa"}, {"mass_ratio_b_to_a": 8.518519, "lighter": "al_6061_t6"}, rel_tol=1e-6,
               source="hand: M_al = 276/2.7 = 102.2222; M_glass = 30/2.5 = 12 (explicit strength); ratio = "
                      "102.2222/12 = 8.518519", kind="hand"),
        Golden({"material_a": "al_6061_t6", "material_b": "glass_soda_lime", "design": "plate_strength"},
               raises="InputError", source="glass has no tabulated strength and strength_b is not given -> refused "
                                           "with a fix naming strength_b", kind="hand"),
        Golden({"material_a": "al_6061_t6", "material_b": "fr4_isola_370hr", "design": "plate_stiffness"},
               raises="InputError", source="FR-4 has no tabulated density -> not offered as a choice", kind="hand"),
    ],
)
def lightweight_material_comparison(material_a, material_b, design, strength_a, strength_b):
    pa, wa = _design_props(material_a, design, strength_a, "a")
    pb, wb = _design_props(material_b, design, strength_b, "b")
    k = _IDX_KEY[design]
    fn, unit, expr = _INDEX_FN[k]
    ma = fn(pa.get("youngs_modulus"), pa["density"], pa.get("strength"))
    mb = fn(pb.get("youngs_modulus"), pb["density"], pb.get("strength"))
    ratio = ma / mb
    lighter = material_b if ratio < 1 else (material_a if ratio > 1 else "equal")
    return {"mass_ratio_b_to_a": ratio, "lighter": lighter, "index_a": f"{fmt_number(ma)} {unit} ({expr})",
            "index_b": f"{fmt_number(mb)} {unit} ({expr})",
            "_warnings": wa + wb + [f"design case: {_DESIGN[design]}"]}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="rule_of_mixtures",
    title="Fibre composite modulus by rule of mixtures (longitudinal and transverse)",
    description="Elastic modulus of a continuous aligned fibre composite (carbon/glass fibre in epoxy, CF/GF "
                "filament) along the fibres (isostrain, Voigt) and across them (isostress, Reuss), plus the share "
                "of the load carried by the fibres.",
    inputs=[Input("fiber_modulus", "GPa", "fibre Young's modulus Ef", gt=0, aliases=("ef",)),
            Input("matrix_modulus", "GPa", "matrix Young's modulus Em", gt=0, aliases=("em",)),
            Input("fiber_volume_fraction", "1", "fibre volume fraction Vf (e.g. 0.4 or '40 %')", gt=0, lt=1,
                  aliases=("vf",), soft_max=0.7, soft_note="practical composites rarely exceed Vf = 0.7")],
    outputs=[Output("longitudinal_modulus", "GPa", "E along the fibres, Ecl = Em*Vm + Ef*Vf"),
             Output("transverse_modulus", "GPa", "E across the fibres, Ect = Em*Ef/(Vm*Ef + Vf*Em)"),
             Output("fiber_to_matrix_load_ratio", "1", "Ff/Fm = Ef*Vf/(Em*Vm) for longitudinal loading"),
             Output("fiber_load_fraction", "1", "fraction of a longitudinal load carried by the fibres")],
    formula=[("Ecl = Em*Vm + Ef*Vf,  Vm = 1 - Vf", CALL_ROM), ("Ect = Em*Ef / (Vm*Ef + Vf*Em)", CALL_ROM),
             ("Ff/Fm = Ef*Vf / (Em*Vm)", CALL_ROM), "fiber_load_fraction = Ef*Vf / Ecl"],
    assumptions=["continuous, aligned fibres perfectly bonded to the matrix", "linear elastic phases",
                 "the transverse (isostress) value is a lower bound; real transverse moduli are somewhat higher"],
    citations=[CALL_ROM],
    confidence="high",
    accuracy="longitudinal: close for continuous aligned fibres; transverse: lower bound",
    tags=["composite", "rule of mixtures", "fiber", "fibre", "carbon fiber", "glass fiber", "epoxy",
          "volume fraction", "voigt", "reuss", "cfrp", "gfrp"],
    golden=[
        Golden({"fiber_modulus": "69 GPa", "matrix_modulus": "3.4 GPa", "fiber_volume_fraction": 0.4},
               {"longitudinal_modulus": 30.0, "fiber_to_matrix_load_ratio": 13.5}, tol={"longitudinal_modulus": 0.02,
                                                                                     "fiber_to_matrix_load_ratio": 5e-3},
               source="Callister 9e Example Problem 16.1 (40 vol% glass fibre E = 69 GPa in polyester E = 3.4 GPa): "
                      "Ecl = 30 GPa, Ff/Fm = 13.5", kind="published"),
        Golden({"fiber_modulus": "69 GPa", "matrix_modulus": "3.4 GPa", "fiber_volume_fraction": "40 %"},
               {"transverse_modulus": 5.5}, rel_tol=0.01,
               source="Callister 9e Example Problem 16.2 (same composite, transverse direction): Ect = 5.5 GPa",
               kind="published"),
        Golden({"fiber_modulus": "230 GPa", "matrix_modulus": "3.5 GPa", "fiber_volume_fraction": 0.6},
               {"longitudinal_modulus": 139.4, "transverse_modulus": 8.554729}, rel_tol=1e-6,
               source="hand: Ecl = 0.6*230 + 0.4*3.5 = 139.4 GPa; Ect = 3.5*230/(0.4*230 + 0.6*3.5) = 805/94.1 = "
                      "8.554729 GPa", kind="hand"),
    ],
)
def rule_of_mixtures(fiber_modulus, matrix_modulus, fiber_volume_fraction):
    ef, em, vf = fiber_modulus, matrix_modulus, fiber_volume_fraction
    vm = 1.0 - vf
    ecl = em * vm + ef * vf
    return {"longitudinal_modulus": ecl, "transverse_modulus": em * ef / (vm * ef + vf * em),
            "fiber_to_matrix_load_ratio": ef * vf / (em * vm), "fiber_load_fraction": ef * vf / ecl}


# ------------------------------------------------------------------------------------------------
_HB_CLASS = {"steel": "steels: Su = 3.4 HB MPa (Shigley Eq. 2-21)",
             "cast_iron": "gray cast iron: Su = 1.58 HB - 86 MPa (Shigley Eq. 2-22)"}


def _hbw(index: float, d_over_d: float) -> float:
    """HBW = 0.102*2F/(pi*D^2*(1 - sqrt(1 - (d/D)^2))) written with the force-diameter index 0.102*F/D^2
    (ISO 6506-1 Table 1)."""
    return 2.0 * index / (math.pi * (1.0 - math.sqrt(1.0 - d_over_d ** 2)))


# steel: recommended index 30 (ISO 6506-1 Table 3) and 0.24 D <= d <= 0.6 D (Clause 7.4) -> 95.49 .. 653.45 HBW
HB_MIN_STEEL = _hbw(30.0, 0.6)
HB_MAX_STEEL = _hbw(30.0, 0.24)
SU_MIN_GRAY_IRON = convert(20.0, "ksi", "MPa")        # ASTM A48 class No. 20 minimum tensile strength


@calculator(
    id="uts_from_brinell_hardness",
    title="Estimate ultimate tensile strength from Brinell hardness (steel, cast iron)",
    description="Empirical tensile strength estimate from a Brinell hardness reading: steel Su = 3.4 HB MPa "
                "(0.5 HB kpsi); gray cast iron Su = 1.58 HB - 86 MPa (0.23 HB - 12.5 kpsi). Steel readings below "
                "HBW 95.5 (outside the ISO 6506-1 steel test range) are refused; cast-iron readings that give less "
                "than the lowest ASTM A48 class strength are flagged.",
    inputs=[Input("hardness_brinell", "1", "Brinell hardness number HB (HBW)", gt=0, max=650,
                  aliases=("hb", "brinell", "hbw"),
                  range_note="steel: with the force-diameter index 30 recommended by ISO 6506-1 Table 3 and "
                             "0.24 D <= d <= 0.6 D (Clause 7.4) a valid reading lies between HBW 95.5 and 653"),
            Input("material_class", description="steel or cast_iron", choices=_HB_CLASS, default="steel",
                  default_note="the steel correlation is the common case (Shigley Eq. 2-21)")],
    outputs=[Output("tensile_strength", "MPa", "estimated ultimate tensile strength Su")],
    formula=[("steel: Su = 3.4 * HB  [MPa]", SHIG_HB), ("cast iron: Su = 1.58 * HB - 86  [MPa]", SHIG_HB),
             ("steel reading range: HBW = 2*30/(pi*(1 - sqrt(1 - (d/D)^2))) for 0.24 <= d/D <= 0.6 gives "
              "95.5 .. 653; below 95.5 the reading is refused", ISO6506),
             ("cast iron: flagged when Su < 20 ksi = 138 MPa (ASTM A48 class No. 20), i.e. HB < (137.9 + 86)/1.58 "
              "= 141.7; refused when Su <= 0 (HB <= 54.4)", ASTM_A48)],
    assumptions=["empirical correlation; hardness measured on representative material (not a case-hardened skin)",
                 "steel: HBW tested with the ISO 6506-1 steel force-diameter index 30 (readings below 95.5 refused)",
                 "cast iron: gray iron; estimates below the ASTM A48 class 20 minimum (138 MPa) are flagged as "
                 "outside the gray-iron range"],
    citations=[SHIG_HB, ISO6506, ASTM_A48],
    confidence="medium",
    accuracy="empirical estimate; individual results scatter by roughly 10 % or more",
    tags=["hardness", "brinell", "hb", "tensile strength", "uts", "estimate", "steel", "cast iron", "conversion"],
    golden=[
        Golden({"hardness_brinell": 200}, {"tensile_strength": 680.0},
               source="hand: Su = 3.4*200 = 680 MPa", kind="hand"),
        Golden({"hardness_brinell": 200, "material_class": "cast_iron"}, {"tensile_strength": 230.0},
               source="hand: Su = 1.58*200 - 86 = 316 - 86 = 230 MPa", kind="hand"),
        Golden({"hardness_brinell": 126}, {"tensile_strength": 428.4},
               source="hand: Su = 3.4*126 = 428.4 MPa (1018 CD, HB 126 per Shigley Table A-20; tabulated min Su "
                      "440 MPa)", kind="hand"),
        Golden({"hardness_brinell": 96}, {"tensile_strength": 326.4},
               source="hand: Su = 3.4*96 = 326.4 MPa (just above the steel reading limit 95.5)", kind="hand"),
        Golden({"hardness_brinell": 150, "material_class": "cast_iron"}, {"tensile_strength": 151.0},
               source="hand: Su = 1.58*150 - 86 = 237 - 86 = 151 MPa", kind="hand"),
        Golden({"hardness_brinell": 5}, raises="RangeError",
               source="hand: steel limit HBW = 2*30/(pi*(1 - sqrt(1 - 0.6^2))) = 60/(pi*0.2) = 95.49 (ISO 6506-1 "
                      "Clause 7.4 / Table 3); HB 5 < 95.49 -> refused", kind="hand"),
        Golden({"hardness_brinell": 50, "material_class": "cast_iron"}, raises="RangeError",
               source="hand: 1.58*50 - 86 = -7 < 0: below the range of the cast-iron correlation", kind="hand"),
    ],
)
def uts_from_brinell_hardness(hardness_brinell, material_class):
    hb = hardness_brinell
    if material_class == "steel":
        if hb < HB_MIN_STEEL:
            raise RangeError(f"HB {hb:g} is below the steel range of a valid Brinell test: with the force-diameter "
                             f"index 30 that ISO 6506-1 Table 3 recommends for steel and d between 0.24 D and 0.6 D "
                             f"(Clause 7.4), HBW lies between {HB_MIN_STEEL:.1f} and {HB_MAX_STEEL:.0f}",
                             fix="check the reading (an HRB, HV or HRC number is not HB), the test force and that the "
                                 "part is steel; Eq. 2-21 applies to steels only - for other metals use a measured "
                                 "tensile strength", field="hardness_brinell")
        return {"tensile_strength": 3.4 * hb}
    su = 1.58 * hb - 86.0
    hb_class20 = (SU_MIN_GRAY_IRON + 86.0) / 1.58
    if su <= 0:
        raise RangeError(f"HB {hb:g} gives a non-positive strength with the cast-iron correlation (Su <= 0 below "
                         f"HB {86.0 / 1.58:.1f})",
                         fix=f"check the reading, the scale and the material class: the lowest ASTM A48 gray-iron "
                             f"class (No. 20, 138 MPa) corresponds to about HB {hb_class20:.0f} by this correlation",
                         field="hardness_brinell")
    warns = []
    if su < SU_MIN_GRAY_IRON:
        warns.append(f"estimate {su:.4g} MPa is below the 138 MPa (20 ksi) minimum of the lowest ASTM A48 gray-iron "
                     f"class (No. 20): HB {hb:g} is outside the gray-iron range of Eq. 2-22 (about HB "
                     f"{hb_class20:.0f} and up) - check the reading and the material class; the estimate is "
                     "unreliable")
    return {"tensile_strength": su, "_warnings": warns}


# ------------------------------------------------------------------------------------------------
@calculator(
    id="part_mass",
    title="Mass and weight of a part from its volume and material",
    description="Mass m = rho * V and weight W = m * g of a part of known volume, using a tabulated material "
                "density (metal, filament, glass) or an explicit density. For a printed part, V is the volume of "
                "plastic actually deposited (shells + infill), not the bounding volume.",
    inputs=[Input("material", description="tabulated material key (or give density)", **_MAT),
            Input("density", "kg/m^3", "density rho", gt=0, max=25000, optional=True, aliases=("rho",)),
            Input("volume", "m^3", "solid volume of material V (e.g. '12 cm^3', '1 L')", gt=0, aliases=("v",))],
    outputs=[Output("mass", "kg", "mass m = rho*V"), Output("weight", "N", "weight W = m*g_n"),
             Output("density_used", "kg/m^3", "density used")],
    formula=[("m = rho * V", MASS), ("W = m * g_n, g_n = 9.80665 m/s^2", MASS)],
    assumptions=["homogeneous solid (no porosity unless included in V)", "standard gravity"],
    citations=[MASS],
    confidence="high",
    tags=["mass", "weight", "how heavy", "density", "volume", "part weight", "material"],
    constraints=[Constraint.exactly(1, ["material", "density"], fix="give a tabulated material OR a density")],
    golden=[
        Golden({"material": "al_6061_t6", "volume": "100 cm^3"}, {"mass": 0.27, "weight": 2.6477955},
               source="hand: m = 2700*1e-4 = 0.27 kg; W = 0.27*9.80665 = 2.6477955 N", kind="hand"),
        Golden({"material": "pla_bambu_basic", "volume": "50 cm^3"}, {"mass": 0.062},
               source="hand: m = 1240*5e-5 = 0.062 kg", kind="hand"),
        Golden({"density": "7850 kg/m^3", "volume": "1 L"}, {"mass": 7.85},
               source="hand: m = 7850*1e-3 = 7.85 kg", kind="hand"),
    ],
)
def part_mass(material, density, volume):
    warns = []
    if material is not None:
        p, warns = material_props(material, ["density"])
        rho = p["density"]
    else:
        rho = density
    m = rho * volume
    return {"mass": m, "weight": m * constants.G0, "density_used": rho, "_warnings": warns}

