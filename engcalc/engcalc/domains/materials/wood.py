"""Wood: clear-wood property lookup, moisture-content adjustment (Wood Handbook Eq. 5-3) and density."""
from __future__ import annotations

from engcalc.core import (Constraint, Golden, Input, InputError, Output, RangeError, calculator, cite, convert,
                          get_table)

from ._helpers import WOOD_SPECIES, WOODHB, WOODHB_URL, get_row

TABLE_53A = cite(WOODHB, "Table 5-3a (strength properties of some commercially important woods grown in the "
                         "United States, metric) and its footnotes a-e", url=WOODHB_URL)
EQ_53 = cite(WOODHB, "Sec. 'Effects of Manufacturing and Service Environments - Moisture Content', Eq. (5-3) and "
                     "Table 5-13 (intersection moisture content Mp; Mp = 25 % may be assumed for other species)",
             url=WOODHB_URL)
SG_DEF = cite(WOODHB, "Table 5-3a footnote b (specific gravity based on ovendry weight and volume at the stated "
                      "moisture content)", url=WOODHB_URL)
WOODHB_CH4 = ("S. V. Glass, S. L. Zelinka, Moisture Relations and Physical Properties of Wood, Ch. 4 in: Wood "
              "Handbook - Wood as an Engineering Material, General Technical Report FPL-GTR-190, USDA Forest Service, "
              "Forest Products Laboratory (2010)")
DENSITY_EQ = cite(WOODHB_CH4, "Sec. 'Density and Specific Gravity': definition of G with rho_w = 1,000 kg/m^3 "
                              "(water at 4 degC); 'Methods for Calculating Density', Method 1, Eq. (4-12): density "
                              "of wood including water at moisture content x from G_x (volume at x); Table 4-6a "
                              "(density vs G_x and moisture content, SI, 'based on Eq. (4-12)'); white-ash example "
                              "G12 = 0.605 -> 678 kg/m^3 at 12 % MC. (Eq. 4-12 is typeset as an image; its form "
                              "rho_x = rho_w*G_x*(1 + x/100) was confirmed against 575 Table 4-6a entries: all agree "
                              "to rounding except one apparent misprint, 832 printed for 882 at 110 % MC, G 0.42)",
                  url="https://research.fs.usda.gov/download/treesearch/37428.pdf")

MOISTURE = {"12%": "air-dry, 12 % moisture content", "green": "green (unseasoned, above fiber saturation)",
            "dry": "same as 12%"}
_MOISTURE_ALIASES = {"dry": "12%", "12": "12%", "12_%": "12%", "12pct": "12%", "air_dry": "12%", "kiln_dry": "12%"}

# Table 5-13 lists Douglas-fir and redwood without sub-type
_MP_KEY = {"douglas_fir_coast": "douglas_fir", "redwood_young_growth": "redwood"}
_MP_DEFAULT = 25.0

ADJUSTABLE = {
    "mor": "modulus of rupture (bending strength)",
    "moe": "modulus of elasticity (bending)",
    "compression_parallel": "compression parallel to grain (max crushing strength)",
    "compression_perpendicular": "compression perpendicular to grain (proportional limit)",
    "shear_parallel": "shear parallel to grain (max shearing strength)",
}
_COL_UNIT = {"mor": "kPa", "moe": "MPa", "compression_parallel": "kPa", "compression_perpendicular": "kPa",
             "shear_parallel": "kPa"}


def _moisture(m: str) -> str:
    return _MOISTURE_ALIASES.get(m, m)


@calculator(
    id="wood_properties",
    title="Wood strength properties by species (clear wood, green or 12 % moisture)",
    description="Specific gravity, modulus of rupture, modulus of elasticity, compression parallel and "
                "perpendicular to grain, shear strength and side hardness of clear (defect-free) wood of common US "
                "species (oak, maple, ash, birch, cherry, walnut, poplar, pine, Douglas-fir, spruce, cedar, ...), "
                "USDA Wood Handbook Table 5-3a (table materials.wood_clear).",
    inputs=[Input("species", description="wood species key (e.g. douglas_fir_coast, oak_white, maple_sugar)",
                  choices=WOOD_SPECIES, aliases=("wood",)),
            Input("moisture", description="moisture condition: '12%' (air-dry) or 'green'",
                  choices=MOISTURE, default="12%", default_note="12 % is the standard dry condition of Table 5-3a")],
    outputs=[
        Output("name", "text", "Wood Handbook common name"),
        Output("specific_gravity", "1", "specific gravity (ovendry weight, volume at the stated moisture)"),
        Output("mor", "MPa", "modulus of rupture (static bending strength)"),
        Output("moe", "MPa", "modulus of elasticity (static bending)"),
        Output("compression_parallel", "MPa", "compression parallel to grain, maximum crushing strength"),
        Output("compression_perpendicular", "MPa", "compression perpendicular to grain, proportional limit"),
        Output("shear_parallel", "MPa", "shear parallel to grain, maximum shearing strength"),
        Output("side_hardness", "N", "side hardness (Janka-type, load perpendicular to grain)"),
        Output("other", "text", "work to maximum load, impact bending and tension perpendicular to grain"),
    ],
    formula=["values = row(materials.wood_clear, species, moisture)", "stresses converted kPa -> MPa"],
    assumptions=["small clear straight-grained specimens at about 21 degC (not lumber grades with knots)",
                 "MOE from a center-loaded beam with span/depth 14 (add 10 % to correct for shear deflection)"],
    citations=[TABLE_53A],
    confidence="high",
    accuracy="averages of clear specimens; individual pieces vary (coefficient of variation ~10-20 %)",
    tags=["wood", "timber", "lumber", "oak", "maple", "pine", "douglas fir", "spruce", "cedar", "walnut", "ash",
          "birch", "modulus of rupture", "bending strength", "stiffness", "hardness", "janka", "species"],
    golden=[
        Golden({"species": "douglas_fir_coast", "moisture": "12%"},
               {"specific_gravity": 0.48, "mor": 85.0, "moe": 13400.0, "compression_parallel": 49.9,
                "compression_perpendicular": 5.5, "shear_parallel": 7.8, "side_hardness": 3200.0},
               source="Wood Handbook 2010 Table 5-3a, Douglas-fir Coast 12 %: SG 0.48, MOR 85,000 kPa, MOE 13,400 "
                      "MPa, compression parallel 49,900 kPa, perpendicular 5,500 kPa, shear 7,800 kPa, side "
                      "hardness 3,200 N", kind="published"),
        Golden({"species": "maple sugar", "moisture": "green"},
               {"specific_gravity": 0.56, "mor": 65.0, "moe": 10700.0, "compression_parallel": 27.7},
               source="Wood Handbook 2010 Table 5-3a, Maple Sugar Green: SG 0.56, MOR 65,000 kPa, MOE 10,700 MPa, "
                      "compression parallel 27,700 kPa", kind="published"),
        Golden({"species": "oak_white", "moisture": "dry"}, {"mor": 105.0, "side_hardness": 6000.0},
               source="Wood Handbook 2010 Table 5-3a, Oak White 12 % ('dry'): MOR 105,000 kPa, side "
                      "hardness 6,000 N", kind="published"),
        Golden({"species": "balsa"}, raises="InputError", source="species not tabulated -> refused", kind="hand"),
    ],
)
def wood_properties(species, moisture):
    r = get_row("materials.wood_clear", {"species": species, "moisture": _moisture(moisture)})
    other = "; ".join([
        "work to max load " + ("n/a" if r["work_max_load"] is None else f"{r['work_max_load']:g} kJ/m^3"),
        "impact bending " + ("n/a" if r["impact_bending"] is None else f"{r['impact_bending']:g} mm drop"),
        "tension perpendicular to grain " + ("n/a" if r["tension_perpendicular"] is None
                                             else f"{r['tension_perpendicular'] / 1000:g} MPa"),
        f"group {r['group']}"])
    if r.get("note"):
        other += f"; note: {r['note']}"
    k2m = lambda v: convert(v, "kPa", "MPa")  # noqa: E731
    return {"name": r["name"], "specific_gravity": r["specific_gravity"], "mor": k2m(r["mor"]), "moe": r["moe"],
            "compression_parallel": k2m(r["compression_parallel"]),
            "compression_perpendicular": k2m(r["compression_perpendicular"]),
            "shear_parallel": k2m(r["shear_parallel"]), "side_hardness": r["side_hardness"], "other": other,
            "_warnings": ["clear-wood values: knots, slope of grain and checks in real lumber reduce strength a lot; "
                          "use graded-lumber design values for structures"]}


@calculator(
    id="wood_moisture_adjustment",
    title="Wood property at any moisture content (Wood Handbook Eq. 5-3)",
    description="Adjusts a clear-wood property (MOR, MOE, compression, shear) from the tabulated green and 12 % "
                "values to another moisture content M below the intersection moisture content Mp: "
                "P = P12 (P12/Pg)^((12 - M)/(Mp - 12)).",
    inputs=[Input("species", description="wood species key (e.g. ash_white, douglas_fir_coast)",
                  choices=WOOD_SPECIES, aliases=("wood",)),
            Input("property", description="property to adjust", choices=ADJUSTABLE),
            Input("moisture_content", "%", "wood moisture content M (percent of ovendry weight)", gt=0, max=200,
                  soft_min=8, soft_note="the Wood Handbook advises care below 12 %; properties may peak and "
                                        "fall again at very low moisture (Table 5-14)",
                  aliases=("mc", "m"))],
    outputs=[Output("value", "MPa", "property at moisture content M"),
             Output("value_12", "MPa", "tabulated value at 12 % moisture"),
             Output("value_green", "MPa", "tabulated green value"),
             Output("mp", "%", "intersection moisture content Mp used")],
    formula=["P = P12 * (P12 / Pg)^((12 - M) / (Mp - 12))   for M < Mp", "P = Pg   for M >= Mp",
             "Mp from Table 5-13 (Douglas-fir 24, redwood 21, ...), otherwise 25 %"],
    assumptions=["clear wood at about 21 degC (70 degF)", "M below the fiber saturation region",
                 "not valid for work to maximum load, impact bending or tension perpendicular to grain"],
    citations=[EQ_53, TABLE_53A],
    confidence="medium",
    accuracy="Wood Handbook trend equation; the published formula image could not be re-read, the form was checked "
             "against the handbook's definitions (P = P12 at M = 12 %, P = Pg at M = Mp)",
    tags=["wood", "moisture content", "moisture", "dry", "green", "seasoned", "humidity", "mor", "moe",
          "strength adjustment", "timber"],
    golden=[
        Golden({"species": "ash_white", "property": "mor", "moisture_content": "8 %"},
               {"value": 124.135, "value_12": 106.0, "value_green": 66.0, "mp": 24.0}, rel_tol=2e-5,
               source="hand: Mp = 24 (Table 5-13); P = 106*(106/66)^((12-8)/(24-12)) = 106*1.171082 = 124.135 MPa "
                      "(Table 5-3a white ash: 106,000 / 66,000 kPa)", kind="hand"),
        Golden({"species": "douglas_fir_coast", "property": "moe", "moisture_content": "18 %"},
               {"value": 12029.96, "mp": 24.0}, rel_tol=1e-5,
               source="hand: Mp = 24; P = 13400*(13400/10800)^((12-18)/(24-12)) = 13400*0.8977633 = 12029.96 MPa",
               kind="hand"),
        Golden({"species": "maple_sugar", "property": "mor", "moisture_content": 20},
               {"value": 79.2984, "mp": 25.0}, rel_tol=1e-5,
               source="hand: sugar maple not in Table 5-13 -> Mp = 25; P = 109*(109/65)^((12-20)/(25-12)) = "
                      "109*0.727512 = 79.2984 MPa", kind="hand"),
        Golden({"species": "douglas_fir_coast", "property": "mor", "moisture_content": "12 %"}, {"value": 85.0},
               source="hand: at M = 12 the exponent is 0, P = P12 = 85,000 kPa = 85 MPa", kind="hand"),
        Golden({"species": "douglas_fir_coast", "property": "mor", "moisture_content": "30 %"}, {"value": 53.0},
               source="hand: M = 30 >= Mp = 24 -> green value Pg = 53,000 kPa = 53 MPa", kind="hand"),
    ],
)
def wood_moisture_adjustment(species, property, moisture_content):
    p12 = get_row("materials.wood_clear", {"species": species, "moisture": "12%"})[property]
    pg = get_row("materials.wood_clear", {"species": species, "moisture": "green"})[property]
    if p12 is None or pg is None:
        raise InputError(f"{property} is not tabulated for {species}", fix="choose another property")
    u = _COL_UNIT[property]
    p12, pg = convert(p12, u, "MPa"), convert(pg, u, "MPa")
    mp_key = _MP_KEY.get(species, species)
    warns = []
    if mp_key in get_table("materials.wood_mp").choices():
        mp = get_row("materials.wood_mp", {"species": mp_key})["mp"]
    else:
        mp = _MP_DEFAULT
        warns.append(f"{species} is not in Wood Handbook Table 5-13; Mp = 25 % assumed as the handbook allows")
    m = moisture_content
    if m >= mp:
        warns.append(f"M = {m:g} % is at or above Mp = {mp:g} %: the green value applies")
        value = pg
    else:
        value = p12 * (p12 / pg) ** ((12.0 - m) / (mp - 12.0))
    if m < 12:
        warns.append("below 12 % moisture the handbook advises caution: some properties stop increasing "
                     "(Table 5-14 gives the moisture content of maximum property)")
    return {"value": value, "value_12": p12, "value_green": pg, "mp": mp, "_warnings": warns}


@calculator(
    id="wood_density",
    title="Wood density from specific gravity and moisture content",
    description="Density of wood (mass of wood + water per volume) at moisture content M from its specific gravity "
                "G_M (ovendry weight, volume at M): rho = rho_w * G_M * (1 + M/100). Give a tabulated species "
                "(uses its 12 % specific gravity) or an explicit specific gravity.",
    inputs=[Input("species", description="wood species key (uses the 12 % specific gravity of Table 5-3a)",
                  choices=WOOD_SPECIES, optional=True, aliases=("wood",)),
            Input("specific_gravity", "1", "specific gravity G_M based on ovendry weight and volume AT moisture M",
                  gt=0.04, lt=1.6, optional=True,
                  range_note="generous bounds: Wood Handbook Ch. 4 gives ovendry densities from about 160 kg/m^3 "
                             "(balsa) to more than 1,040 kg/m^3 (some imported woods)"),
            Input("moisture_content", "%", "moisture content M of the wood", min=0, max=200, default="12 %",
                  default_note="12 % is the reference air-dry condition of Wood Handbook Table 5-3a")],
    outputs=[Output("density", "kg/m^3", "density including moisture"),
             Output("specific_gravity_used", "1", "specific gravity used")],
    formula=[("rho = rho_w * G_M * (1 + M/100),  rho_w = 1000 kg/m^3 (reference density of water for G)",
              DENSITY_EQ),
             ("tabulated species: G_M = G12 of Table 5-3a (ovendry weight, volume at 12 % MC)", SG_DEF)],
    assumptions=["G_M is based on volume at the SAME moisture content M (tabulated species: M must be 12 %)",
                 "reference water density 1000 kg/m^3"],
    citations=[DENSITY_EQ, SG_DEF],
    confidence="high",
    tags=["wood", "density", "weight", "specific gravity", "moisture", "timber", "mass"],
    constraints=[Constraint.exactly(1, ["species", "specific_gravity"],
                                    fix="give either a tabulated species or an explicit specific_gravity")],
    golden=[
        Golden({"species": "douglas_fir_coast"}, {"density": 537.6, "specific_gravity_used": 0.48},
               source="hand: G12 = 0.48 (Table 5-3a); rho = 1000*0.48*(1 + 12/100) = 537.6 kg/m^3", kind="hand"),
        Golden({"specific_gravity": 0.63, "moisture_content": "12 %"}, {"density": 705.6},
               source="hand: rho = 1000*0.63*1.12 = 705.6 kg/m^3", kind="hand"),
        Golden({"specific_gravity": 0.40, "moisture_content": "0 %"}, {"density": 400.0},
               source="hand: ovendry, rho = 1000*0.40*(1 + 0) = 400 kg/m^3", kind="hand"),
        Golden({"specific_gravity": 0.40, "moisture_content": "20 %"}, {"density": 480.0}, rel_tol=1e-3,
               source="Wood Handbook 2010 Ch. 4 Table 4-6a (SI): G_x = 0.40 at 20 % moisture content -> 480 kg/m^3",
               kind="published"),
        Golden({"specific_gravity": 0.70, "moisture_content": "40 %"}, {"density": 980.0}, rel_tol=1e-3,
               source="Wood Handbook 2010 Ch. 4 Table 4-6a (SI): G_x = 0.70 at 40 % moisture content -> 980 kg/m^3",
               kind="published"),
        Golden({"specific_gravity": 0.605, "moisture_content": "12 %"}, {"density": 678.0}, rel_tol=1e-3,
               source="Wood Handbook 2010 Ch. 4 'Methods for Calculating Density' white-ash example: G12 = 0.605 "
                      "-> density at 12 % MC 678 kg/m^3 (exact 1000*0.605*1.12 = 677.6)", kind="published"),
        Golden({"species": "oak_white", "moisture_content": "20 %"}, raises="RangeError",
               source="tabulated G is at 12 %; another M with a species is refused", kind="hand"),
    ],
)
def wood_density(species, specific_gravity, moisture_content):
    if species is not None:
        if abs(moisture_content - 12.0) > 1e-9:
            raise RangeError(f"the tabulated specific gravity of {species} is based on volume at 12 % moisture; "
                             f"it cannot be used at M = {moisture_content:g} %",
                             fix="use moisture_content '12 %', or pass specific_gravity measured at your M")
        g = get_row("materials.wood_clear", {"species": species, "moisture": "12%"})["specific_gravity"]
    else:
        g = specific_gravity
    return {"density": 1000.0 * g * (1.0 + moisture_content / 100.0), "specific_gravity_used": g}
