"""Physical constants (CODATA 2022 table), extended unit conversion (NIST SP 811 Appendix B.8 table, covering
units the core converter lacks), fuel economy, photon/wave and mass-energy equivalents, local gravity (WGS 84),
decibel/neper ratios and gas volume reduction to reference conditions."""
from __future__ import annotations

import difflib
import math
import re

from engcalc.core import (Constraint, DimensionError, Golden, Input, InputError, Output, RangeError, UnitError,
                          calculator, cite, constants, fmt_number, get_table, parse_unit)
from engcalc.core.unitdefs import AMBIGUOUS as _AMBIGUOUS
from engcalc.core.units import si_unit_text

from ._refs import (C_CODATA, C_CODATA_REL, C_IEC60027_3, C_NIST811_B8, C_SI9_CONST, C_TR8350_GRAVITY,
                    ISO80000_3, NIST811, NIST811_B8_URL, SI9, SI9_URL)

CODATA_TABLE = "units_constants_math.codata_2022"
B8_TABLE = "units_constants_math.nist_sp811_factors"
REF_TABLE = "units_constants_math.reference_conditions"


def snake(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


# ================================================================================================ constants
CONSTANT_ALIASES = {
    "c": "speed_of_light_in_vacuum", "c0": "speed_of_light_in_vacuum", "speed_of_light": "speed_of_light_in_vacuum",
    "h": "planck_constant", "hbar": "reduced_planck_constant", "h_bar": "reduced_planck_constant",
    "k": "boltzmann_constant", "k_b": "boltzmann_constant", "kb": "boltzmann_constant",
    "boltzmann": "boltzmann_constant", "n_a": "avogadro_constant", "na": "avogadro_constant",
    "avogadro": "avogadro_constant", "avogadro_number": "avogadro_constant",
    "gravitational_constant": "newtonian_constant_of_gravitation",
    "big_g": "newtonian_constant_of_gravitation", "e": "elementary_charge", "electron_charge": "elementary_charge",
    "m_e": "electron_mass", "me": "electron_mass", "m_p": "proton_mass", "mp": "proton_mass",
    "m_n": "neutron_mass", "mn": "neutron_mass", "mu0": "vacuum_mag_permeability", "mu_0": "vacuum_mag_permeability",
    "permeability_of_free_space": "vacuum_mag_permeability", "magnetic_constant": "vacuum_mag_permeability",
    "eps0": "vacuum_electric_permittivity", "epsilon0": "vacuum_electric_permittivity",
    "epsilon_0": "vacuum_electric_permittivity", "permittivity_of_free_space": "vacuum_electric_permittivity",
    "electric_constant": "vacuum_electric_permittivity", "sigma": "stefan_boltzmann_constant",
    "stefan_boltzmann": "stefan_boltzmann_constant", "r": "molar_gas_constant", "gas_constant": "molar_gas_constant",
    "universal_gas_constant": "molar_gas_constant", "f": "faraday_constant", "faraday": "faraday_constant",
    "alpha": "fine_structure_constant",
    "g_n": "standard_acceleration_of_gravity", "gn": "standard_acceleration_of_gravity",
    "standard_gravity": "standard_acceleration_of_gravity", "atm": "standard_atmosphere",
    "a0": "bohr_radius", "r_inf": "rydberg_constant", "rydberg": "rydberg_constant", "mu_b": "bohr_magneton",
    "u": "atomic_mass_constant", "amu": "atomic_mass_constant",
    "da": "atomic_mass_constant", "dalton": "atomic_mass_constant", "z0": "characteristic_impedance_of_vacuum",
    "impedance_of_free_space": "characteristic_impedance_of_vacuum",
    "wien": "wien_wavelength_displacement_law_constant", "b_wien": "wien_wavelength_displacement_law_constant",
    "k_j": "josephson_constant", "r_k": "von_klitzing_constant", "phi0": "mag_flux_quantum",
    "flux_quantum": "mag_flux_quantum", "magnetic_flux_quantum": "mag_flux_quantum",
    "c1": "first_radiation_constant", "c2": "second_radiation_constant", "v_m": "molar_volume_of_ideal_gas_273_15_k_101_325_kpa",
    "molar_volume": "molar_volume_of_ideal_gas_273_15_k_101_325_kpa", "loschmidt": "loschmidt_constant_273_15_k_101_325_kpa",
    "ev": "electron_volt", "electronvolt": "electron_volt", "r_e": "classical_electron_radius",
}

# Symbols whose meaning depends on letter case (CODATA 2022 symbols: G = Newtonian constant of gravitation,
# G_0 = conductance quantum, mu_N = nuclear magneton, mu_n = neutron magnetic moment, g_n = standard acceleration
# of gravity; NIST SP 811 App. B.8 'acceleration of free fall, standard (g_n)'). They are matched BEFORE the
# query is lower-cased; a lower-cased spelling that fits more than one of them ('MU_N') is refused.
CASE_SENSITIVE_SYMBOLS = {
    "G": "newtonian_constant_of_gravitation", "g": "standard_acceleration_of_gravity",
    "g0": "standard_acceleration_of_gravity", "g_0": "standard_acceleration_of_gravity",
    "G0": "conductance_quantum", "G_0": "conductance_quantum",
    "mu_N": "nuclear_magneton", "mu_n": "neutron_mag_mom",
}
_SYMBOL_NOTES = {
    "g": "'g' is read as the standard acceleration of gravity g_n = 9.80665 m/s^2 (conventional exact value); "
         "the local acceleration of free fall varies from about 9.78 to 9.83 m/s^2 (WGS 84 normal gravity 9.7803 at "
         "the equator to 9.8322 at the poles, NIMA TR8350.2 Table 3.4; use local_gravity). The Newtonian constant "
         "of gravitation is 'G' (capital).",
    "G": "'G' is the Newtonian constant of gravitation; for the acceleration of gravity write 'g' or 'g_n'.",
}
_SYMBOL_NOTES["g0"] = _SYMBOL_NOTES["g_0"] = _SYMBOL_NOTES["g"].replace("'g' is", "'g0' is")
_SYMBOL_NOTES["G0"] = _SYMBOL_NOTES["G_0"] = ("'G0' / 'G_0' is the conductance quantum G_0 = 2 e^2/h; for the "
                                              "standard acceleration of gravity write 'g0' or 'g_n'.")
_SYMBOL_NOTES["mu_N"] = "'mu_N' (capital N) is the nuclear magneton; 'mu_n' is the neutron magnetic moment."
_SYMBOL_NOTES["mu_n"] = "'mu_n' (small n) is the neutron magnetic moment; the nuclear magneton is 'mu_N'."


def _case_folds() -> dict[str, list[str]]:
    folds: dict[str, list[str]] = {}
    for sym in CASE_SENSITIVE_SYMBOLS:
        folds.setdefault(snake(sym), []).append(sym)
    return {f: syms for f, syms in folds.items() if len({CASE_SENSITIVE_SYMBOLS[x] for x in syms}) > 1}


def _resolve_constant(query: str) -> tuple[str, list[str]]:
    tbl = get_table(CODATA_TABLE)
    keys = [r["quantity"] for r in tbl.rows]
    if not isinstance(query, str):
        query = str(query)
    exact = query.strip().replace(" ", "")
    if exact in CASE_SENSITIVE_SYMBOLS:
        note = _SYMBOL_NOTES.get(exact)
        return CASE_SENSITIVE_SYMBOLS[exact], [note] if note else []
    q = snake(query)
    if not q:
        raise InputError("quantity is empty", fix="give a CODATA quantity name, e.g. 'electron mass' or 'c'")
    folds = _case_folds()
    if q in folds:
        names = {r["quantity"]: r["name"] for r in tbl.rows}
        opts = "; ".join(f"'{x}' = {names[CASE_SENSITIVE_SYMBOLS[x]]}" for x in folds[q])
        raise InputError(f"quantity {query!r} is ambiguous: these symbols differ only in letter case ({opts})",
                         fix="write the symbol with the exact case, or the full CODATA name", field="quantity")
    if q in keys:
        return q, []
    if q in CONSTANT_ALIASES or query.strip().lower() in CONSTANT_ALIASES:
        return CONSTANT_ALIASES.get(q) or CONSTANT_ALIASES[query.strip().lower()], []
    toks = set(q.split("_"))
    cands = [k for k in keys if toks <= set(k.split("_"))]
    if cands:
        cands.sort(key=lambda k: (len(k), k))
        w = []
        if len(cands) > 1:
            w.append(f"'{query}' matches {len(cands)} CODATA quantities; using the shortest, '{cands[0]}'. Others: "
                     + ", ".join(cands[1:6]) + (" ..." if len(cands) > 6 else ""))
        return cands[0], w
    close = difflib.get_close_matches(q, keys + list(CONSTANT_ALIASES), n=5, cutoff=0.5)
    raise InputError(f"no CODATA 2022 quantity matches {query!r}",
                     fix=("did you mean " + ", ".join(repr(CONSTANT_ALIASES.get(c, c)) for c in close) + "? "
                          if close else "") + "use action 'table' with id units_constants_math.codata_2022 to list "
                                              "all 355 quantities", field="quantity")


@calculator(
    id="physical_constant",
    title="Physical constant lookup (CODATA 2022): value, unit, uncertainty",
    description="Recommended value of any fundamental physical constant from the complete CODATA 2022 listing "
                "(355 quantities: c, h, hbar, k_B, N_A, e, G, mu0, eps0, sigma, R, F, alpha, m_e, m_p, m_n, a0, "
                "Rydberg, Bohr magneton, energy equivalents ...). Accepts the CODATA name or a common symbol. "
                "Symbols are case-sensitive where case matters: 'G' = gravitational constant, 'g' = standard "
                "gravity 9.80665 m/s^2.",
    inputs=[Input("quantity", "text", "CODATA quantity name ('electron mass', 'Planck constant') or symbol "
                                      "('c', 'h', 'k_B', 'N_A', 'G', 'g', 'mu0', 'eps0', 'sigma', 'R', 'm_e'); "
                                      "'G' (gravitational constant) and 'g' (standard gravity) differ",
                  aliases=("constant", "name", "symbol"))],
    outputs=[Output("name", "text", "CODATA quantity name as printed by NIST"),
             Output("value", "1", "numerical value in the unit given in 'unit'", sig=12),
             Output("unit", "text", "unit as printed by CODATA (space = multiplication)"),
             Output("uncertainty", "1", "standard uncertainty in the same unit (0 = exact)"),
             Output("relative_uncertainty", "1", "relative standard uncertainty (0 = exact)"),
             Output("exact", "bool", "true if the value is exact by definition (SI 2019)"),
             Output("printed", "text", "value string exactly as printed by NIST ('...' = truncated exact value)")],
    formula=["value = row(codata_2022, quantity)"],
    assumptions=["CODATA 2022 adjustment (published 2024); the engcalc core constants use CODATA 2018 for the "
                 "measured constants (differences of parts in 1e10)",
                 "case-sensitive symbols are matched before the query is lower-cased: G = Newtonian constant of "
                 "gravitation, g / g0 / g_n = standard acceleration of gravity, G0 / G_0 = conductance quantum, "
                 "mu_N = nuclear magneton, mu_n = neutron magnetic moment; other symbols ignore case"],
    citations=[C_CODATA, C_SI9_CONST,
               cite(NIST811, "Appendix B.8, entry 'acceleration of free fall, standard (g_n)' = 9.806 65 m/s^2 "
                             "(exact)", url=NIST811_B8_URL)],
    confidence="high",
    tags=["constant", "physical constant", "CODATA", "speed of light", "Planck", "Boltzmann", "Avogadro",
          "gravitational constant", "electron mass", "proton mass", "permeability", "permittivity",
          "Stefan-Boltzmann", "gas constant", "Faraday", "fine structure", "elementary charge", "NIST"],
    golden=[
        Golden({"quantity": "electron mass"},
               {"value": 9.1093837139e-31, "unit": "kg", "exact": False, "relative_uncertainty": 3.1e-10},
               tol={"relative_uncertainty": 0.02}, rel_tol=1e-12,
               source="CODATA 2022 (NIST allascii.txt): electron mass 9.109 383 7139(28) e-31 kg", kind="published"),
        Golden({"quantity": "c"}, {"value": 299792458.0, "exact": True, "name": "speed of light in vacuum"},
               source="SI Brochure 9th ed. Table 1 / CODATA 2022: c = 299 792 458 m s^-1 (exact)", kind="standard"),
        Golden({"quantity": "Newtonian constant of gravitation"},
               {"value": 6.67430e-11, "unit": "m^3 kg^-1 s^-2", "uncertainty": 0.00015e-11},
               rel_tol=1e-10, source="CODATA 2022: G = 6.674 30(15) e-11 m^3 kg^-1 s^-2", kind="published"),
        Golden({"quantity": "g"}, {"name": "standard acceleration of gravity", "value": 9.80665, "unit": "m s^-2",
                                   "exact": True}, rel_tol=1e-12,
               source="CODATA 2022: standard acceleration of gravity g_n = 9.806 65 m s^-2 (exact); NIST SP 811 App. "
                      "B.8: acceleration of free fall, standard (g_n) = 9.806 65 m/s^2", kind="standard"),
        Golden({"quantity": "G"}, {"name": "Newtonian constant of gravitation", "value": 6.67430e-11},
               rel_tol=1e-10, source="CODATA 2022: Newtonian constant of gravitation, symbol G, 6.674 30(15) e-11 "
                                     "m^3 kg^-1 s^-2", kind="published"),
        Golden({"quantity": "mu_n"}, {"name": "neutron mag. mom.", "value": -9.6623653e-27}, rel_tol=1e-10,
               source="CODATA 2022: neutron magnetic moment, symbol mu_n, -9.662 3653(23) e-27 J T^-1 (the nuclear "
                      "magneton is mu_N)", kind="published"),
        Golden({"quantity": "MU_N"}, raises="InputError",
               source="'MU_N' could be mu_N (nuclear magneton) or mu_n (neutron magnetic moment): refused", kind="hand"),
        Golden({"quantity": "flux capacitor constant"}, raises="InputError",
               source="unknown quantities are refused with suggestions", kind="hand"),
    ],
)
def physical_constant(quantity):
    key, warnings = _resolve_constant(quantity)
    row = get_table(CODATA_TABLE).row({"quantity": key})
    return {"name": row["name"], "value": row["value"], "unit": row["unit"], "uncertainty": row["uncertainty"],
            "relative_uncertainty": row["relative_uncertainty"], "exact": row["exact"], "printed": row["printed"],
            "_warnings": warnings}


# ================================================================================================ extended units
def _b8_rows() -> list[dict]:
    return get_table(B8_TABLE).rows


def _base_name(name: str) -> str:
    return re.sub(r"\s*[\(\[].*$", "", name)


def _split_symbols(sym: str) -> list[str]:
    return [s.strip().replace(" ", "") for s in sym.split("|") if s.strip()] if sym else []


def _core_unit(text: str):
    """The engcalc core reading of a unit text, or None if the core parser does not accept it."""
    try:
        return parse_unit(text)
    except UnitError:
        return None


def _b8_agrees(row: dict, u) -> bool:
    """True if core unit u is the same unit as B.8 row `row`: same dimension and the same factor to the precision
    NIST prints (exact rows: 1e-12)."""
    to = parse_unit(row["to_unit"])
    if u.level is not None or u.temp == "abs" or u.dim != to.dim:
        return False
    if row["exact"]:
        tol = 1e-12
    else:
        mant = row["printed"].split("E")[0].replace(" ", "")
        dec = len(mant.split(".")[1]) if "." in mant else 0
        tol = 0.5 * 10.0 ** (-dec) / float(mant) + 1e-12
    return math.isclose(u.factor, row["factor"] * to.factor, rel_tol=tol)


def _core_result(u, s: str, field: str, warnings: list[str]) -> tuple[float, object, str, str, list[str]]:
    if u.level is not None:
        raise InputError(f"{field}: '{s}' is a logarithmic level unit", fix="use decibel_ratio_conversion or "
                         "the core 'convert' action for dB levels", field=field)
    if u.temp == "abs":
        raise InputError(f"{field}: '{s}' is an absolute temperature scale with an offset",
                         fix="use the core 'convert' action for temperatures, or delta_degC / delta_degF "
                             "for temperature differences", field=field)
    return u.factor, u.dim, u.text, f"1 {u.text} = {fmt_number(u.factor, 10)} {si_unit_text(u.dim)} " \
                                    "(engcalc core unit table)", list(u.notes) + warnings


def resolve_unit(text: str, field: str) -> tuple[float, object, str, str, list[str]]:
    """Unit text -> (SI factor, Dim, display label, definition text, warnings).

    Order: a B.8 row key that means the SAME unit as the core reading (or that the core does not know), then the
    core unit parser, then NIST B.8 names / symbols. A text the core reads as a DIFFERENT unit always keeps its
    core meaning (so this calculator agrees with the core 'convert' action: 'gal' = U.S. gallon), and a B.8 match
    found only by ignoring letter case is refused when the lower-case text is a different core unit ('GAL':
    gallon or galileo?)."""
    if not isinstance(text, str) or not text.strip():
        raise InputError(f"{field} is empty", fix="give a unit such as 'acre', 'grain', 'troy ounce', 'psi'",
                         field=field)
    s = text.strip()
    k = snake(s)
    rows = _b8_rows()
    by_key = {r["unit"]: r for r in rows}
    warnings: list[str] = []
    core = _core_unit(s)
    row = by_key.get(k)
    if row is not None and core is not None and not _b8_agrees(row, core):
        warnings.append(f"{field}: '{s}' is read as the engcalc core unit {core.text} ({core.quantity}); the NIST "
                        f"SP 811 unit '{row['name']}' is a different unit")
        row = None
    if row is None:
        if core is None and s in _AMBIGUOUS:
            raise InputError(f"{field}: {_AMBIGUOUS[s]}", field=field)
        if core is not None:
            return _core_result(core, s, field, warnings)
        toks = set(k.split("_"))
        for rule in (lambda r: snake(_base_name(r["name"])) == k,
                     lambda r: s.replace(" ", "") in _split_symbols(r["symbol"]),
                     lambda r: toks <= set(r["unit"].split("_"))):
            cands = [r for r in rows if rule(r)]
            if cands:
                break
        if not cands:
            close = difflib.get_close_matches(k, list(by_key), n=5, cutoff=0.6)
            raise InputError(f"{field}: unknown unit {s!r} (not in the engcalc unit table nor in NIST SP 811 "
                             "Appendix B.8)", fix=("did you mean " + ", ".join(repr(c) for c in close) + "? "
                                                   if close else "") + "list them with action 'table', id "
                                                                       + B8_TABLE, field=field)
        if len(cands) > 1:
            raise InputError(f"{field}: '{s}' is ambiguous: it matches {len(cands)} NIST SP 811 units",
                             fix="use one of the keys: " + ", ".join(r["unit"] for r in cands[:10])
                                 + (" ..." if len(cands) > 10 else ""), field=field)
        row = cands[0]
    # a match that ignored letter case must not hide a different core unit ('GAL', 'Rad'): refuse, name both
    if s.replace(" ", "") not in _split_symbols(row["symbol"]) and s != row["unit"]:
        for alt_text in (k, s.lower()):
            alt = _core_unit(alt_text)
            if alt is not None and not _b8_agrees(row, alt):
                safe = [row["unit"]] + [y for y in _split_symbols(row["symbol"]) if _core_unit(y) is None]
                raise InputError(f"{field}: '{s}' is ambiguous: '{alt.text}' is the engcalc unit {alt.text} "
                                 f"({alt.quantity}), but '{s}' also matches the NIST SP 811 unit '{row['name']}' "
                                 f"({parse_unit(row['to_unit']).quantity})",
                                 fix=f"write '{alt.text}' for the first, or " + " / ".join(f"'{y}'" for y in safe)
                                     + " for the second (unit symbols are case-sensitive)", field=field)
    get_table(B8_TABLE).row({"unit": row["unit"]})          # records the cited row in tables_used
    to = parse_unit(row["to_unit"])
    si = row["factor"] * to.factor
    definition = (f"1 {row['name']} = {row['printed'].replace(' E', 'E').replace(' ', '')} {row['to_unit']}"
                  + (" (exact)" if row["exact"] else "") + " [NIST SP 811 App. B.8]")
    return si, to.dim, row["name"], definition, warnings


@calculator(
    id="convert_units_extended",
    title="Unit conversion incl. units the core lacks (acre, grain, carat, troy oz, therm, ...)",
    description="Converts a number between any two units, using the engcalc unit table plus all 367 NIST SP 811 "
                "Appendix B.8 units (acre, are, barrel, bushel, carat, grain, troy ounce, pennyweight, stone-free "
                "US/UK units, therm, quad, Btu variants, horsepower variants, light year, parsec, oersted, gauss, "
                "maxwell, curie, rad, rem, roentgen, darcy, denier, tex, poundal, statvolt ...).",
    inputs=[Input("value", "1", "number to convert, expressed in from_unit"),
            Input("from_unit", "text", "unit of the value: an engcalc unit ('psi', 'ft^3/min') or a NIST B.8 name "
                                       "or key ('acre', 'grain', 'troy ounce', 'therm_u_s', 'horsepower_boiler')",
                  aliases=("from",)),
            Input("to_unit", "text", "target unit (engcalc unit or NIST B.8 name); omitted = coherent SI unit",
                  optional=True, aliases=("to",))],
    outputs=[Output("result", "1", "converted number, in to_unit", sig=7),
             Output("result_text", "text", "result with its unit"),
             Output("factor", "1", "multiply a value in from_unit by this to get to_unit", sig=10),
             Output("to_unit", "text", "unit of the result"),
             Output("from_definition", "text", "definition of the source unit and where it comes from"),
             Output("si_value", "1", "the value in coherent SI units", sig=10),
             Output("si_unit", "text", "coherent SI unit of the quantity")],
    formula=["result = value * factor(from_unit -> SI) / factor(to_unit -> SI)",
             ("factor(NIST unit -> SI) = B.8 factor * SI factor of its listed target unit", C_NIST811_B8)],
    assumptions=["linear (multiplicative) units only: absolute temperature scales and dB levels are refused",
                 "non-bold NIST factors are rounded to the digits printed (7 significant digits or fewer)",
                 "'U.S. survey foot' based units differ from international-foot units by 2 ppm",
                 "a unit text the engcalc core knows keeps its core meaning, as in the core 'convert' action: 'gal' "
                 "is the U.S. gallon; the NIST unit 'gal (Gal)' of acceleration is written 'Gal' or 'galileo'",
                 "unit symbols are case-sensitive; a NIST name matched only by ignoring case is refused when the "
                 "lower-case text is a different core unit ('GAL': gallon or galileo; 'Rad': radian or rad dose)"],
    citations=[C_NIST811_B8, cite(SI9, "Sec. 2.3 and Table 4 (coherent derived units)", url=SI9_URL)],
    confidence="high",
    tags=["unit conversion", "convert", "units", "square meters", "imperial units", "acre", "grain", "carat", "troy ounce", "therm", "horsepower", "boiler",
          "light year", "parsec", "oersted", "gauss", "curie", "rem", "roentgen", "barrel", "bushel", "darcy",
          "denier", "tex", "Btu", "calorie", "NIST SP 811", "imperial", "US customary"],
    golden=[
        Golden({"value": 1, "from_unit": "acre", "to_unit": "m^2"}, {"result": 4046.873},
               rel_tol=1e-9, source="NIST SP 811 App. B.8: acre (based on U.S. survey foot) -> m^2 4.046 873 E+03",
               kind="standard"),
        Golden({"value": 10, "from_unit": "grain", "to_unit": "mg"}, {"result": 647.9891},
               rel_tol=1e-9, source="NIST SP 811 App. B.8: grain -> kg 6.479 891 E-05, so 10 gr = 10*6.479891e-5 kg "
                                    "= 647.9891 mg", kind="standard"),
        Golden({"value": 1, "from_unit": "therm (U.S.)", "to_unit": "kWh"}, {"result": 29.30011111},
               rel_tol=1e-8, source="NIST SP 811 App. B.8: therm (U.S.) -> J 1.054 804 E+08; hand: 1.054804e8 J / "
                                    "3.6e6 J/kWh = 29.300111 kWh", kind="hand"),
        Golden({"value": 2, "from_unit": "troy ounce", "to_unit": "g"}, {"result": 62.20696},
               rel_tol=1e-9, source="NIST SP 811 App. B.8: ounce (troy or apothecary) -> kg 3.110 348 E-02; 2 oz t "
                                    "= 2*31.10348 g = 62.20696 g", kind="standard"),
        Golden({"value": 3, "from_unit": "horsepower_boiler", "to_unit": "kW"}, {"result": 29.4285},
               rel_tol=1e-9, source="NIST SP 811 App. B.8: horsepower (boiler) -> W 9.809 50 E+03; 3*9.8095 kW = "
                                    "29.4285 kW", kind="standard"),
        Golden({"value": 10, "from_unit": "gal", "to_unit": "L"}, {"result": 37.85411784}, rel_tol=1e-12,
               source="NIST SP 811 App. B.8: gallon (U.S.) = 231 in^3 (3.785 412 E-03 m^3); hand: 10*231*0.0254^3 "
                      "m^3 = 10*3.785411784e-3 m^3 = 37.85411784 L", kind="hand"),
        Golden({"value": 250, "from_unit": "Gal", "to_unit": "m/s^2"}, {"result": 2.5}, rel_tol=1e-12,
               source="NIST SP 811 App. B.8: gal (Gal) -> m/s^2 1.0 E-02 (exact); 250*0.01 = 2.5 m/s^2",
               kind="standard"),
        Golden({"value": 1, "from_unit": "GAL", "to_unit": "L"}, raises="InputError",
               source="'GAL' could be the U.S. gallon (gal) or the galileo (Gal): refused", kind="hand"),
        Golden({"value": 1, "from_unit": "acre", "to_unit": "kg"}, raises="DimensionError",
               source="an area cannot be converted to a mass", kind="hand"),
        Golden({"value": 1, "from_unit": "degF", "to_unit": "degC"}, raises="InputError",
               source="offset temperature scales are refused (use the core convert action)", kind="hand"),
    ],
)
def convert_units_extended(value, from_unit, to_unit):
    f1, d1, l1, def1, w = resolve_unit(from_unit, "from_unit")
    if to_unit is None or not str(to_unit).strip():
        to_label = si_unit_text(d1)
        f2, d2 = parse_unit(to_label).factor, d1
    else:
        f2, d2, to_label, _, w2 = resolve_unit(to_unit, "to_unit")
        w += w2
    if d1 != d2:
        raise DimensionError(f"cannot convert {l1} ({d1.name()}) to {to_label} ({d2.name()})",
                             fix="both units must measure the same kind of quantity", field="to_unit")
    factor = f1 / f2
    res = value * factor
    si_u = si_unit_text(d1)
    return {"result": res, "result_text": f"{fmt_number(res, 7)} {to_label}", "factor": factor, "to_unit": to_label,
            "from_definition": def1, "si_value": value * f1, "si_unit": si_u, "_warnings": w}


# ================================================================================================ fuel economy
_KM_PER_L_PER_MPG = 1.609344 / 3.785411784          # mi -> km over gal -> L, both exact
_MPG_IMP_PER_MPG_US = 4.54609 / 3.785411784          # imperial gallon / US gallon, both exact


@calculator(
    id="fuel_economy_conversion",
    title="Fuel economy conversion: mpg (US), mpg (UK), km/L, L/100 km",
    description="Converts between miles per US gallon, miles per imperial gallon, kilometres per litre and litres "
                "per 100 km (a reciprocal scale, which the plain unit converter cannot do). Give exactly one.",
    inputs=[Input("mpg_us", "1", "miles per US gallon", optional=True, gt=0, max=1000),
            Input("mpg_imperial", "1", "miles per imperial (UK) gallon", optional=True, gt=0, max=1000,
                  aliases=("mpg_uk",)),
            Input("km_per_liter", "1", "kilometres per litre", optional=True, gt=0, max=500, aliases=("km_per_l",)),
            Input("liters_per_100km", "1", "litres per 100 km", optional=True, gt=0, max=1000,
                  aliases=("l_per_100km",))],
    outputs=[Output("mpg_us", "1", "miles per US gallon"), Output("mpg_imperial", "1", "miles per imperial gallon"),
             Output("km_per_liter", "1", "kilometres per litre"),
             Output("liters_per_100km", "1", "litres per 100 km")],
    formula=["km/L = mpg_US * 1.609344 / 3.785411784 (= 0.4251437 * mpg_US)",
             "mpg_UK = mpg_US * 4.54609 / 3.785411784", "L/100km = 100 / (km/L) (= 235.2146 / mpg_US)"],
    assumptions=["1 mi = 1.609344 km, 1 US gal = 3.785411784 L, 1 UK gal = 4.54609 L (exact definitions)"],
    citations=[C_NIST811_B8],
    confidence="high",
    constraints=[Constraint.exactly(1, ["mpg_us", "mpg_imperial", "km_per_liter", "liters_per_100km"])],
    tags=["fuel economy", "mpg", "miles per gallon", "liters per 100 km", "L/100km", "km/L", "consumption", "car"],
    golden=[
        Golden({"mpg_us": 1}, {"km_per_liter": 0.4251437, "liters_per_100km": 235.215}, tol={"liters_per_100km": 2e-6},
               rel_tol=1e-6, source="NIST SP 811 App. B.8: mile per gallon (U.S.) -> km/L 4.251 437 E-01; footnote: "
                                    "for L/100 km divide 235.215 by the number of miles per gallon", kind="standard"),
        Golden({"liters_per_100km": 8}, {"mpg_us": 29.401823, "mpg_imperial": 35.310117, "km_per_liter": 12.5},
               rel_tol=1e-6, source="hand: km/L = 100/8 = 12.5; mpg_US = 12.5/0.425143707 = 29.401823; mpg_UK = "
                                    "29.401823*1.200949926 = 35.310117", kind="hand"),
    ],
)
def fuel_economy_conversion(mpg_us, mpg_imperial, km_per_liter, liters_per_100km):
    if mpg_us is not None:
        kml = mpg_us * _KM_PER_L_PER_MPG
    elif mpg_imperial is not None:
        kml = mpg_imperial / _MPG_IMP_PER_MPG_US * _KM_PER_L_PER_MPG
    elif km_per_liter is not None:
        kml = km_per_liter
    else:
        kml = 100.0 / liters_per_100km
    us = kml / _KM_PER_L_PER_MPG
    return {"mpg_us": us, "mpg_imperial": us * _MPG_IMP_PER_MPG_US, "km_per_liter": kml,
            "liters_per_100km": 100.0 / kml}


# ================================================================================================ photon / wave
@calculator(
    id="photon_wave_conversion",
    title="Photon / EM wave: frequency, wavelength, wavenumber, photon energy (J, eV), temperature",
    description="Converts between frequency, vacuum wavelength, wavenumber and photon energy (E = h f = h c / "
                "lambda) of light or any electromagnetic wave, with the temperature equivalent E/k. Give exactly "
                "one (e.g. '532 nm', '2.4 GHz', '1.5 eV', '1000 1/cm').",
    inputs=[Input("frequency", "Hz", "frequency f", optional=True, gt=0),
            Input("wavelength", "m", "wavelength in vacuum lambda", optional=True, gt=0),
            Input("wavenumber", "1/m", "wavenumber 1/lambda (spectroscopic, e.g. '1000 1/cm')", optional=True, gt=0),
            Input("photon_energy", "J", "photon energy (e.g. '1.5 eV')", optional=True, gt=0, aliases=("energy",))],
    outputs=[Output("frequency", "Hz", "frequency f"), Output("wavelength", "nm", "vacuum wavelength"),
             Output("wavenumber", "1/cm", "wavenumber (per centimetre)"),
             Output("photon_energy", "J", "photon energy E = h f"), Output("photon_energy_ev", "eV", "photon energy"),
             Output("temperature_equivalent", "K", "E / k_B"),
             Output("angular_frequency", "rad/s", "omega = 2 pi f"), Output("period", "s", "1 / f")],
    formula=["lambda = c / f", "sigma = 1 / lambda", "E = h f", "T = E / k_B", "omega = 2 pi f"],
    assumptions=["propagation in vacuum (in a medium of index n the wavelength is lambda / n; f and E unchanged)"],
    citations=[C_SI9_CONST, C_CODATA_REL],
    confidence="high",
    constraints=[Constraint.exactly(1, ["frequency", "wavelength", "wavenumber", "photon_energy"])],
    tags=["photon energy", "wavelength", "frequency", "wavenumber", "electron volt", "eV", "light", "laser",
          "LED", "spectrum", "Planck", "E = h f", "nm to eV", "color"],
    golden=[
        Golden({"photon_energy": "1 eV"}, {"frequency": 2.417989242e14, "wavenumber": 8065.543937,
                                           "temperature_equivalent": 11604.51812}, rel_tol=1e-9,
               source="CODATA 2022: electron volt-hertz 2.417 989 242e14 Hz; electron volt-inverse meter "
                      "8.065 543 937e5 m^-1; electron volt-kelvin 1.160 451 812e4 K", kind="published"),
        Golden({"wavenumber": "1 1/m"}, {"photon_energy_ev": 1.239841984e-6}, rel_tol=1e-9,
               source="CODATA 2022: inverse meter-electron volt relationship 1.239 841 984e-6 eV", kind="published"),
        Golden({"wavelength": "500 nm"}, {"frequency": 5.99584916e14, "photon_energy_ev": 2.479683968},
               rel_tol=1e-9, source="hand: f = 299792458/500e-9 = 5.99584916e14 Hz; E = 1.239841984e-6 eV m / "
                                    "500e-9 m = 2.479683968 eV", kind="hand"),
    ],
)
def photon_wave_conversion(frequency, wavelength, wavenumber, photon_energy):
    h, c, k = constants.H, constants.C, constants.K_B
    if frequency is not None:
        f = frequency
    elif wavelength is not None:
        f = c / wavelength
    elif wavenumber is not None:
        f = c * wavenumber
    else:
        f = photon_energy / h
    e = h * f
    return {"frequency": f, "wavelength": c / f * 1e9, "wavenumber": f / c / 100.0, "photon_energy": e,
            "photon_energy_ev": e / constants.E_CHARGE, "temperature_equivalent": e / k,
            "angular_frequency": 2.0 * math.pi * f, "period": 1.0 / f}


@calculator(
    id="mass_energy_equivalence",
    title="Mass-energy equivalence E = m c^2 (J, MeV, kWh)",
    description="Energy equivalent of a mass or mass equivalent of an energy (rest energy, nuclear binding "
                "energy, mass defect). Give exactly one of mass or energy.",
    inputs=[Input("mass", "kg", "mass m (e.g. '1 g', '1 Da')", optional=True, gt=0),
            Input("energy", "J", "energy E (e.g. '1 MeV', '1 kWh')", optional=True, gt=0)],
    outputs=[Output("mass", "kg", "mass"), Output("energy", "J", "energy E = m c^2"),
             Output("energy_mev", "MeV", "energy in MeV"), Output("energy_kwh", "kWh", "energy in kWh")],
    formula=["E = m c^2"],
    assumptions=["rest mass; c exact (SI 2019)"],
    citations=[C_SI9_CONST, C_CODATA_REL],
    confidence="high",
    constraints=[Constraint.exactly(1, ["mass", "energy"])],
    tags=["mass energy", "E=mc2", "rest energy", "mass defect", "binding energy", "MeV", "relativity"],
    golden=[
        Golden({"mass": "1 kg"}, {"energy": 8.987551787e16}, rel_tol=1e-9,
               source="CODATA 2022: kilogram-joule relationship 8.987 551 787...e16 J (exact)", kind="published"),
        Golden({"mass": "1 Da"}, {"energy_mev": 931.49410372}, rel_tol=1e-8,
               source="CODATA 2022: atomic mass unit-electron volt relationship 9.314 941 0372e8 eV (core Da is the "
                      "CODATA 2018 value, 1.4e-9 lower)", kind="published"),
    ],
)
def mass_energy_equivalence(mass, energy):
    c2 = constants.C ** 2
    m = mass if mass is not None else energy / c2
    e = m * c2
    return {"mass": m, "energy": e, "energy_mev": e / (constants.E_CHARGE * 1e6), "energy_kwh": e / 3.6e6}


# ================================================================================================ gravity
_GE = 9.7803253359          # m/s^2, normal gravity at the equator (WGS 84)
_KS = 0.00193185265241      # Somigliana constant k
_E2 = 0.00669437999013      # first eccentricity squared
_A = 6378137.0              # m, semi-major axis
_F = 1.0 / 298.257223563    # flattening
_M = 0.00344978650684       # omega^2 a^2 b / GM


@calculator(
    id="local_gravity",
    title="Local acceleration of gravity from latitude and height (WGS 84 normal gravity)",
    description="Normal gravity on and above the WGS 84 ellipsoid (Somigliana closed formula plus the second-order "
                "height correction). Use it to correct load-cell / scale readings or g-based force calculations "
                "for location (g varies 0.5 % from equator to pole).",
    inputs=[Input("latitude", "deg", "geodetic latitude (north positive)", min=-90, max=90),
            Input("height", "m", "height above the ellipsoid (about the same as above sea level)", default="0 m",
                  default_note="on the ellipsoid (sea level)", min=-1000, max=100000, soft_max=20000,
                  soft_note="the second-order height series is intended for the lower atmosphere")],
    outputs=[Output("g", "m/s^2", "normal gravity at the given height", sig=9),
             Output("g_ellipsoid", "m/s^2", "normal gravity on the ellipsoid at this latitude", sig=9),
             Output("ratio_to_standard", "1", "g / g_n (g_n = 9.80665 m/s^2)", sig=7),
             Output("weight_change_percent", "%", "(g / g_n - 1): change of the weight of a mass vs standard g",
                    sig=4)],
    formula=["gamma = gamma_e (1 + k sin^2 phi) / sqrt(1 - e^2 sin^2 phi)",
             "gamma_h = gamma [1 - (2/a)(1 + f + m - 2 f sin^2 phi) h + (3/a^2) h^2]",
             "gamma_e = 9.7803253359 m/s^2, k = 0.00193185265241, e^2 = 0.00669437999013, a = 6378137 m, "
             "f = 1/298.257223563, m = 0.00344978650684"],
    assumptions=["normal (ellipsoidal) gravity: ignores local anomalies (mountains, density), typically < 0.03 %",
                 "includes the centrifugal effect of Earth rotation"],
    citations=[C_TR8350_GRAVITY],
    confidence="medium",
    accuracy="model of Earth's normal field; local gravity differs by typically < 3e-4 relative",
    notes=["Constants written from NIMA TR8350.2 as remembered; they reproduce the published pole value "
           "gamma_p = 9.8321849378 m/s^2 from gamma_e, k and e^2, which is an independent consistency check."],
    tags=["gravity", "local g", "acceleration of gravity", "latitude", "altitude", "WGS84", "geodesy",
          "load cell", "scale calibration", "weight"],
    golden=[
        Golden({"latitude": "90 deg"}, {"g_ellipsoid": 9.8321849378}, rel_tol=1e-9,
               source="NIMA TR8350.2 Table 3.4: normal gravity at the pole gamma_p = 9.8321849378 m/s^2",
               kind="published"),
        Golden({"latitude": "0 deg"}, {"g": 9.7803253359}, rel_tol=1e-10,
               source="NIMA TR8350.2 Table 3.4: normal gravity at the equator gamma_e = 9.7803253359 m/s^2",
               kind="published"),
        Golden({"latitude": "45 deg", "height": "1000 m"}, {"g": 9.8031129},
               rel_tol=1e-7, source="hand: gamma(45) = 9.7803253359*(1 + 0.00193185265*0.5)/sqrt(1 - "
                                    "0.00669438*0.5) = 9.8061978; factor 1 - 2/6378137*(1 + 0.0033528 + 0.0034498 - "
                                    "0.0033528)*1000 + 3/6378137^2*1e6 = 0.99968542 -> 9.8031129", kind="hand"),
    ],
)
def local_gravity(latitude, height):
    s2 = math.sin(math.radians(latitude)) ** 2
    g = _GE * (1.0 + _KS * s2) / math.sqrt(1.0 - _E2 * s2)
    gh = g * (1.0 - 2.0 / _A * (1.0 + _F + _M - 2.0 * _F * s2) * height + 3.0 / _A ** 2 * height ** 2)
    return {"g": gh, "g_ellipsoid": g, "ratio_to_standard": gh / constants.G0,
            "weight_change_percent": (gh / constants.G0 - 1.0) * 100.0}


# ================================================================================================ decibels
@calculator(
    id="decibel_ratio_conversion",
    title="Decibel / neper / ratio conversion for power and field (root-power) quantities",
    description="Converts a ratio to dB and Np and back, applying 10 lg for POWER quantities (W, intensity, "
                "energy) and 20 lg for FIELD / root-power quantities (V, A, Pa, m/s, displacement). Give exactly "
                "one of ratio, level_db, level_np.",
    inputs=[Input("quantity_type", "text", "power quantity or field (root-power) quantity",
                  choices={"power": "W, intensity, energy, PSD: L = 10 lg(P/P0) dB = 0.5 ln(P/P0) Np",
                           "field": "V, A, Pa, velocity, displacement: L = 20 lg(F/F0) dB = ln(F/F0) Np"},
                  aliases=("kind",)),
            Input("ratio", "1", "linear ratio P/P0 or F/F0", optional=True, gt=0),
            Input("level_db", "dB", "level in decibels (e.g. '6 dB', '-3 dB')", optional=True, min=-400, max=400,
                  aliases=("db",)),
            Input("level_np", "1", "level in nepers", optional=True, min=-50, max=50, aliases=("neper",))],
    outputs=[Output("ratio", "1", "linear ratio of the stated quantity type", sig=8),
             Output("level_db", "dB", "level in dB", sig=8), Output("level_np", "1", "level in Np", sig=8),
             Output("level_bel", "1", "level in bel (B = 10 dB)", sig=8),
             Output("power_ratio", "1", "equivalent power ratio (field ratio squared)", sig=8),
             Output("field_ratio", "1", "equivalent field / amplitude ratio (sqrt of power ratio)", sig=8)],
    formula=[("power: L = 10 lg(P/P0) dB = (1/2) ln(P/P0) Np", C_IEC60027_3),
             ("field: L = 20 lg(F/F0) dB = ln(F/F0) Np", C_IEC60027_3), "1 Np = 20 / ln 10 dB = 8.685889638 dB"],
    assumptions=["field quantities are measured in the same impedance, so that power ratio = (field ratio)^2"],
    citations=[C_IEC60027_3, cite(ISO80000_3, "items 3-21 and 3-22 (level of a field / power quantity)")],
    confidence="high",
    constraints=[Constraint.exactly(1, ["ratio", "level_db", "level_np"])],
    tags=["decibel", "dB", "neper", "bel", "ratio", "gain", "attenuation", "power ratio", "voltage ratio",
          "amplitude", "20 log", "10 log", "SPL"],
    golden=[
        Golden({"quantity_type": "power", "ratio": 2}, {"level_db": 3.0103000, "level_np": 0.34657359},
               rel_tol=1e-7, source="hand: 10*lg(2) = 10*0.30103 = 3.0103 dB; 0.5*ln 2 = 0.346574 Np", kind="hand"),
        Golden({"quantity_type": "field", "level_np": 1}, {"level_db": 8.685889638, "ratio": 2.718281828,
                                                            "power_ratio": 7.389056099},
               rel_tol=1e-9, source="IEC 60027-3: 1 Np corresponds to (20/ln 10) dB = 8.685 889 638 dB; F/F0 = e",
               kind="standard"),
        Golden({"quantity_type": "field", "level_db": "-6 dB"}, {"ratio": 0.5011872336, "power_ratio": 0.2511886432},
               rel_tol=1e-9, source="hand: 10^(-6/20) = 0.501187; 10^(-6/10) = 0.251189", kind="hand"),
    ],
)
def decibel_ratio_conversion(quantity_type, ratio, level_db, level_np):
    mult = 10.0 if quantity_type == "power" else 20.0
    if ratio is not None:
        r = ratio
    elif level_db is not None:
        r = 10.0 ** (level_db / mult)
    else:
        r = math.exp(level_np * (2.0 if quantity_type == "power" else 1.0))
    db = mult * math.log10(r)
    np_ = math.log(r) * (0.5 if quantity_type == "power" else 1.0)
    pr = r if quantity_type == "power" else r * r
    return {"ratio": r, "level_db": db, "level_np": np_, "level_bel": db / 10.0, "power_ratio": pr,
            "field_ratio": math.sqrt(pr)}


# ================================================================================================ reference gas
@calculator(
    id="gas_flow_reference_conditions",
    title="Gas flow/volume at actual conditions <-> standard/normal conditions (Nm^3, SLPM, ANR)",
    description="Converts an actual gas volume flow (at line pressure and temperature) to the flow at a named "
                "reference condition (DIN 1343 normal / Nm^3, IUPAC STP, ISA sea level, ISO 8778 ANR ...) and back, "
                "with the ideal-gas law (same molar flow). Give exactly one of actual_flow, reference_flow.",
    inputs=[Input("reference", "text", "reference condition (row of units_constants_math.reference_conditions)",
                  table=REF_TABLE, aliases=("condition", "standard")),
            Input("pressure", "Pa", "actual ABSOLUTE gas pressure (gauge + atmospheric), e.g. '7 bar' absolute",
                  gt=0, max="1000 bar", range_note="ideal-gas reduction; at high pressure use a compressibility factor"),
            Input("temperature", "K", "actual gas temperature", gt="50 K", max="2000 K"),
            Input("actual_flow", "m^3/s", "volume flow at the actual conditions (e.g. '100 L/min', '10 cfm')",
                  optional=True, gt=0),
            Input("reference_flow", "m^3/s", "volume flow at the reference conditions (e.g. '50 L/min' standard)",
                  optional=True, gt=0)],
    outputs=[Output("actual_flow", "L/min", "volume flow at the actual pressure and temperature"),
             Output("reference_flow", "L/min", "volume flow at the reference conditions"),
             Output("ratio", "1", "reference_flow / actual_flow = (p / p_ref) (T_ref / T)"),
             Output("reference_temperature", "K", "reference temperature used"),
             Output("reference_pressure", "Pa", "reference pressure used")],
    formula=["Q_ref = Q_act * (p / p_ref) * (T_ref / T)   (ideal gas, equal molar flow, Z = 1)"],
    assumptions=["ideal gas (compressibility Z = 1)", "pressure is ABSOLUTE", "humidity effects ignored"],
    citations=[cite(SI9, "Sec. 2.3.1 (thermodynamic temperature)", url=SI9_URL), C_SI9_CONST],
    confidence="medium",
    constraints=[Constraint.exactly(1, ["actual_flow", "reference_flow"])],
    tags=["normal cubic meter", "Nm3", "standard liter", "SLPM", "SCCM", "ANR", "STP", "gas flow", "compressed air",
          "reference conditions", "standard conditions"],
    golden=[
        Golden({"reference": "din1343_normal", "pressure": "200 kPa", "temperature": "20 degC",
                "actual_flow": "100 L/min"}, {"reference_flow": 183.918192},
               rel_tol=1e-6, source="hand: 100*(200000/101325)*(273.15/293.15) = 100*1.973846534*0.931775541 = "
                                    "183.918192 L/min", kind="hand"),
        Golden({"reference": "iupac_stp", "pressure": "1 bar", "temperature": "0 degC",
                "reference_flow": "60 L/min"}, {"actual_flow": 60.0, "ratio": 1.0}, rel_tol=1e-12,
               source="hand: at the IUPAC STP conditions themselves ratio = (1e5/1e5)*(273.15/273.15) = 1", kind="hand"),
        Golden({"reference": "iso1_dimensional", "pressure": "1 bar", "temperature": "20 degC",
                "actual_flow": "1 L/min"}, raises="RangeError",
               source="ISO 1 defines a temperature only (no pressure) and is refused", kind="hand"),
    ],
)
def gas_flow_reference_conditions(reference, pressure, temperature, actual_flow, reference_flow):
    tbl = get_table(REF_TABLE)
    raw = next(r for r in tbl.rows if r["condition"] == reference)
    if raw.get("pressure") is None:
        raise RangeError(f"reference condition {reference!r} defines no pressure ({raw['name']})",
                         fix="choose a gas reference condition such as din1343_normal, iupac_stp or iso8778_anr")
    vals = tbl.lookup({"condition": reference}, None, ["temperature", "pressure"])["values"]
    t_ref, p_ref = vals["temperature"]["value"], vals["pressure"]["value"]
    ratio = (pressure / p_ref) * (t_ref / temperature)
    qa = actual_flow if actual_flow is not None else reference_flow / ratio
    return {"actual_flow": qa * 60000.0, "reference_flow": qa * ratio * 60000.0, "ratio": ratio,
            "reference_temperature": t_ref, "reference_pressure": p_ref}
