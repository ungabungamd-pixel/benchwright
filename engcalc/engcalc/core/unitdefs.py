"""Unit definitions (data only). Every factor carries a source key + locator into SOURCES.

Each UNITS row: (name, factor, base_expr, aliases, flags, source_key, locator)
    value_in_SI = factor * (base_expr evaluated with previously defined units)
    flags: "p" = accepts SI prefixes (kN, mA, uF ...), "b" = also accepts binary prefixes (KiB),
           "abs" = absolute temperature with an offset (degC, degF), "neutral" = absolute-or-difference
           temperature without offset (K, degR), "delta" = temperature difference, "base" = base unit.
Rows are evaluated in order, so base_expr may only use units defined above it.

Exactness: factors written as exact decimals or exact ratios are exact by definition in the cited source
(e.g. 1 in = 0.0254 m, 1 lb = 0.45359237 kg). NIST SP 811 prints most of them rounded to 7 digits;
the exact values follow from the definitions it states (international inch/pound of 1959, g_n, etc.).
"""
from __future__ import annotations

import math

SOURCES: dict[str, dict[str, str]] = {
    "SI9": {"citation": "BIPM, The International System of Units (SI Brochure), 9th ed. (2019)",
            "url": "https://www.bipm.org/en/publications/si-brochure"},
    "CGPM2022": {"citation": "27th CGPM (2022), Resolution 3: SI prefixes ronna, quetta, ronto, quecto",
                 "url": ""},
    "NIST811": {"citation": "A. Thompson and B. N. Taylor, Guide for the Use of the International System of "
                            "Units (SI), NIST Special Publication 811, 2008 ed.",
                "url": "https://www.nist.gov/pml/special-publication-811"},
    "IEC80000-13": {"citation": "IEC 80000-13:2008, Quantities and units - Part 13: Information science and "
                                "technology (byte = 8 bit; binary prefixes Ki, Mi, Gi ...)",
                    "url": ""},
    "IEC80000-6": {"citation": "IEC 80000-6:2008, Quantities and units - Part 6: Electromagnetism "
                               "(apparent power in V*A, reactive power in var)",
                   "url": ""},
    "IEC60027-3": {"citation": "IEC 60027-3:2002, Letter symbols to be used in electrical technology - Part 3: "
                               "Logarithmic and related quantities, and their units",
                   "url": ""},
    "ISO1683": {"citation": "ISO 1683:2015, Acoustics - Preferred reference values for acoustical and "
                            "vibratory levels (p0 = 20 uPa in gases)",
                "url": ""},
    "IEC60050": {"citation": "IEC 60050 International Electrotechnical Vocabulary (Electropedia), entry 'baud' "
                             "(1 Bd = one signal element per second), accessed 2026",
                 "url": "https://www.electropedia.org/"},
    "IAU1989": {"citation": "G. A. Wilkins, The IAU Style Manual (1989): Julian year a = 365.25 d exactly",
                "url": ""},
    "CODATA2018": {"citation": "E. Tiesinga, P. J. Mohr, D. B. Newell, B. N. Taylor, CODATA Recommended Values "
                               "of the Fundamental Physical Constants: 2018, Rev. Mod. Phys. 93, 025010 (2021)",
                   "url": "https://physics.nist.gov/cuu/Constants/"},
    "DEF": {"citation": "Definition (exact by construction from the units it is built from; see NIST SP 811, "
                        "2008 ed., Sec. 7)",
            "url": "https://www.nist.gov/pml/special-publication-811"},
}

# SI prefixes: SI Brochure 9th ed. Table 7; R, Q, r, q added by CGPM 2022 Res. 3.
# 'u' is the ASCII spelling of micro; '\u00b5' / '\u03bc' are normalised to 'u' before parsing.
SI_PREFIXES: dict[str, float] = {
    "Q": 1e30, "R": 1e27, "Y": 1e24, "Z": 1e21, "E": 1e18, "P": 1e15, "T": 1e12, "G": 1e9, "M": 1e6,
    "k": 1e3, "h": 1e2, "da": 1e1, "d": 1e-1, "c": 1e-2, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12,
    "f": 1e-15, "a": 1e-18, "z": 1e-21, "y": 1e-24, "r": 1e-27, "q": 1e-30,
}
# Binary prefixes: IEC 80000-13:2008. Only for information units (bit, B).
BINARY_PREFIXES: dict[str, float] = {
    "Ki": 2.0 ** 10, "Mi": 2.0 ** 20, "Gi": 2.0 ** 30, "Ti": 2.0 ** 40, "Pi": 2.0 ** 50, "Ei": 2.0 ** 60,
}
PREFIX_SOURCES = {"SI": ("SI9", "Table 7 (prefixes); R, Q, r, q per CGPM 2022 Res. 3"),
                  "binary": ("IEC80000-13", "prefixes for binary multiples (Ki, Mi, Gi, ...)")}

_PI = math.pi
_LB = 0.45359237          # kg, exact (international pound, 1959)
_GN = 9.80665             # m/s^2, exact (3rd CGPM 1901)
_IN = 0.0254              # m, exact (international inch, 1959)
_LBF = _LB * _GN          # N, exact product
_GAL = 231 * _IN ** 3     # m^3, US gallon = 231 in^3 exactly

UNITS: list[tuple] = [
    # ---- base units (SI Brochure 9th ed. Table 2, plus the three extra tracked dimensions) ----
    ("m", 1.0, "<length>", ("meter", "meters", "metre", "metres"), "p base", "SI9", "Table 2 (metre)"),
    ("kg", 1.0, "<mass>", ("kilogram", "kilograms"), "base", "SI9", "Table 2 (kilogram)"),
    ("s", 1.0, "<time>", ("sec", "secs", "second", "seconds"), "p base", "SI9", "Table 2 (second)"),
    ("A", 1.0, "<current>", ("amp", "amps", "ampere", "amperes"), "p base", "SI9", "Table 2 (ampere)"),
    ("K", 1.0, "<temperature>", ("kelvin", "kelvins", "degK"), "p base neutral", "SI9", "Table 2 (kelvin)"),
    ("mol", 1.0, "<amount>", ("mole", "moles"), "p base", "SI9", "Table 2 (mole)"),
    ("cd", 1.0, "<luminous_intensity>", ("candela",), "p base", "SI9", "Table 2 (candela)"),
    ("rad", 1.0, "<angle>", ("radian", "radians"), "p base", "SI9", "Table 4 (radian; tracked as a dimension here)"),
    ("bit", 1.0, "<information>", ("bits",), "p b base", "IEC80000-13", "bit (unit of information)"),
    ("USD", 1.0, "<currency>", ("$", "usd", "dollar", "dollars"), "base", "DEF",
     "currency unit; no exchange rates are defined"),

    # ---- SI derived units with special names (SI Brochure 9th ed. Table 4) ----
    ("g", 1e-3, "kg", ("gram", "grams", "gramme"), "p", "SI9", "Table 2 / Sec. 3.2 (prefixes attach to gram)"),
    ("Hz", 1.0, "1/s", ("hertz",), "p", "SI9", "Table 4 (hertz)"),
    ("N", 1.0, "kg*m/s^2", ("newton", "newtons"), "p", "SI9", "Table 4 (newton)"),
    ("Pa", 1.0, "N/m^2", ("pascal", "pascals"), "p", "SI9", "Table 4 (pascal)"),
    ("J", 1.0, "N*m", ("joule", "joules"), "p", "SI9", "Table 4 (joule)"),
    ("W", 1.0, "J/s", ("watt", "watts"), "p", "SI9", "Table 4 (watt)"),
    ("C", 1.0, "A*s", ("coulomb", "coulombs"), "p", "SI9", "Table 4 (coulomb)"),
    ("V", 1.0, "W/A", ("volt", "volts"), "p", "SI9", "Table 4 (volt)"),
    ("F", 1.0, "C/V", ("farad", "farads"), "p", "SI9", "Table 4 (farad)"),
    ("ohm", 1.0, "V/A", ("ohms", "Ohm", "Ohms"), "p", "SI9", "Table 4 (ohm)"),
    ("S", 1.0, "A/V", ("siemens",), "p", "SI9", "Table 4 (siemens)"),
    ("Wb", 1.0, "V*s", ("weber", "webers"), "p", "SI9", "Table 4 (weber)"),
    ("T", 1.0, "Wb/m^2", ("tesla", "teslas"), "p", "SI9", "Table 4 (tesla)"),
    ("H", 1.0, "Wb/A", ("henry", "henries", "henrys"), "p", "SI9", "Table 4 (henry)"),
    ("sr", 1.0, "rad^2", ("steradian", "steradians"), "", "SI9", "Table 4 (steradian)"),
    ("lm", 1.0, "cd*sr", ("lumen", "lumens"), "p", "SI9", "Table 4 (lumen)"),
    ("lx", 1.0, "lm/m^2", ("lux",), "p", "SI9", "Table 4 (lux)"),
    ("degC", 1.0, "K", ("celsius", "deg_C", "degree_Celsius"), "abs", "SI9",
     "Sec. 2.3.1 / Table 4 (t/degC = T/K - 273.15)"),

    # ---- non-SI units accepted for use with the SI (SI Brochure 9th ed. Table 8) ----
    ("min", 60.0, "s", ("minute", "minutes", "mins"), "", "SI9", "Table 8 (minute)"),
    ("h", 3600.0, "s", ("hr", "hrs", "hour", "hours"), "", "SI9", "Table 8 (hour)"),
    ("d", 86400.0, "s", ("day", "days"), "", "SI9", "Table 8 (day)"),
    ("au", 149597870700.0, "m", ("astronomical_unit",), "", "SI9", "Table 8 (astronomical unit)"),
    ("deg", _PI / 180.0, "rad", ("degree", "degrees"), "", "SI9", "Table 8 (degree = pi/180 rad)"),
    ("arcmin", _PI / 10800.0, "rad", (), "", "SI9", "Table 8 (minute of arc)"),
    ("arcsec", _PI / 648000.0, "rad", (), "", "SI9", "Table 8 (second of arc)"),
    ("ha", 1e4, "m^2", ("hectare", "hectares"), "", "SI9", "Table 8 (hectare)"),
    ("L", 1e-3, "m^3", ("l", "liter", "liters", "litre", "litres"), "p", "SI9", "Table 8 (litre)"),
    ("t", 1e3, "kg", ("tonne", "tonnes", "metric_ton"), "", "SI9", "Table 8 (tonne)"),
    ("Da", 1.66053906660e-27, "kg", ("dalton",), "p", "SI9",
     "Table 8 (dalton; CODATA 2018 value 1.66053906660(50)e-27 kg)"),
    ("eV", 1.602176634e-19, "J", ("electronvolt",), "p", "SI9", "Table 8 (electronvolt, exact since 2019)"),

    # ---- other units (NIST SP 811, 2008 ed., Appendix B.8 unless noted) ----
    ("in", 1.0, f"{_IN!r} m", ("inch", "inches"), "", "NIST811", "App. B.8 (inch = 2.54 E-02 m, exact)"),
    ("ft", 0.3048, "m", ("foot", "feet"), "", "NIST811", "App. B.8 (foot = 3.048 E-01 m, exact)"),
    ("yd", 0.9144, "m", ("yard", "yards"), "", "NIST811", "App. B.8 (yard = 9.144 E-01 m, exact)"),
    ("mi", 1609.344, "m", ("mile", "miles"), "", "NIST811",
     "App. B.8 (mile, based on international foot = 1.609344 E+03 m, exact)"),
    ("nmi", 1852.0, "m", ("nautical_mile",), "", "NIST811", "App. B.8 (mile, nautical = 1.852 E+03 m)"),
    ("mil", 1e-3, "in", ("thou", "mils"), "", "NIST811", "App. B.8 (mil, 0.001 in = 2.54 E-05 m)"),
    ("micron", 1e-6, "m", ("microns",), "", "NIST811", "App. B.8 (micron = 1.0 E-06 m)"),
    ("angstrom", 1e-10, "m", ("angstroms",), "", "NIST811", "App. B.8 (angstrom = 1.0 E-10 m)"),
    ("lb", 1.0, f"{_LB!r} kg", ("lbm", "lbs", "pound", "pounds"), "", "NIST811",
     "App. B.8 (pound avoirdupois = 4.5359237 E-01 kg, exact)"),
    ("oz", 1.0 / 16.0, "lb", ("ounce", "ounces"), "", "NIST811",
     "App. B.8 (ounce avoirdupois = 1/16 lb = 2.834952 E-02 kg)"),
    ("short_ton", 2000.0, "lb", (), "", "NIST811", "App. B.8 (ton, short = 2000 lb)"),
    ("long_ton", 2240.0, "lb", (), "", "NIST811", "App. B.8 (ton, long = 2240 lb)"),
    ("gn", _GN, "m/s^2", ("g0", "g_n", "gee"), "", "NIST811",
     "App. B.8 (standard acceleration of gravity = 9.80665 m/s^2, exact; 3rd CGPM 1901)"),
    ("lbf", 1.0, "lb*gn", ("pound_force", "lbsf"), "", "NIST811", "App. B.8 (pound-force = 4.448222 E+00 N)"),
    ("kgf", 1.0, "kg*gn", ("kilogram_force", "kp"), "", "NIST811", "App. B.8 (kilogram-force = 9.80665 E+00 N)"),
    ("ozf", 1.0 / 16.0, "lbf", (), "", "NIST811", "App. B.8 (ounce-force = 2.780139 E-01 N)"),
    ("kip", 1000.0, "lbf", ("kips",), "", "NIST811", "App. B.8 (kip = 1000 lbf = 4.448222 E+03 N)"),
    ("dyn", 1e-5, "N", ("dyne", "dynes"), "", "NIST811", "App. B.8 (dyne = 1.0 E-05 N)"),
    ("slug", 1.0, "lbf*s^2/ft", ("slugs",), "", "NIST811", "App. B.8 (slug = 1.459390 E+01 kg)"),
    ("psi", 1.0, "lbf/in^2", ("psia",), "", "NIST811", "App. B.8 (pound-force per square inch = 6.894757 E+03 Pa)"),
    ("ksi", 1000.0, "psi", (), "", "NIST811", "App. B.8 (kip per square inch = 6.894757 E+06 Pa)"),
    ("bar", 1e5, "Pa", ("bars", "bara"), "p", "NIST811", "App. B.8 (bar = 1.0 E+05 Pa)"),
    ("atm", 101325.0, "Pa", ("atmosphere",), "", "NIST811", "App. B.8 (atmosphere, standard = 1.01325 E+05 Pa)"),
    ("torr", 101325.0 / 760.0, "Pa", ("Torr",), "", "NIST811", "App. B.8 (torr = 101325/760 Pa)"),
    ("mmHg", 13595.1 * _GN * 1e-3, "Pa", (), "", "NIST811",
     "App. B.8 (millimeter of mercury, conventional = 1.333224 E+02 Pa)"),
    ("inHg", 13595.1 * _GN * _IN, "Pa", (), "", "NIST811",
     "App. B.8 (inch of mercury, conventional = 3.386389 E+03 Pa)"),
    ("inH2O", 1000.0 * _GN * _IN, "Pa", (), "", "NIST811",
     "App. B.8 (inch of water, conventional = 2.490889 E+02 Pa)"),
    ("mmH2O", 1000.0 * _GN * 1e-3, "Pa", (), "", "NIST811",
     "App. B.8 (millimeter of water, conventional = 9.80665 E+00 Pa)"),
    ("erg", 1e-7, "J", ("ergs",), "", "NIST811", "App. B.8 (erg = 1.0 E-07 J)"),
    ("cal", 4.184, "J", ("cal_th", "calorie", "calories"), "p", "NIST811",
     "App. B.8 (calorie, thermochemical = 4.184 J, exact)"),
    ("cal_IT", 4.1868, "J", (), "", "NIST811", "App. B.8 (calorie, International Table = 4.1868 J, exact)"),
    ("BTU", 1055.05585262, "J", ("Btu", "btu", "BTU_IT", "Btu_IT"), "", "NIST811",
     "App. B.8 (British thermal unit, IT = 1.055056 E+03 J; exact 1055.05585262 J)"),
    ("Wh", 3600.0, "J", ("watt_hour",), "p", "NIST811", "App. B.8 (watt hour = 3.6 E+03 J)"),
    ("Ah", 3600.0, "C", ("amp_hour",), "p", "NIST811", "App. B.8 (ampere hour = 3.6 E+03 C)"),
    ("hp", 550.0, "ft*lbf/s", ("horsepower",), "", "NIST811",
     "App. B.8 (horsepower, 550 ft*lbf/s = 7.456999 E+02 W)"),
    ("hp_metric", 75.0, "kgf*m/s", ("PS",), "", "NIST811", "App. B.8 (horsepower, metric = 7.354988 E+02 W)"),
    ("TR", 12000.0, "BTU/h", ("ton_refrigeration",), "", "NIST811",
     "App. B.8 (ton of refrigeration, 12000 Btu_IT/h = 3.516853 E+03 W)"),
    ("VA", 1.0, "V*A", ("volt_ampere",), "p", "IEC80000-6", "apparent power S, unit V*A"),
    ("var", 1.0, "V*A", ("VAr", "VAR"), "p", "IEC80000-6", "reactive power Q, unit var"),
    ("gauss", 1e-4, "T", (), "", "NIST811", "App. B.8 (gauss = 1.0 E-04 T)"),
    ("P", 0.1, "Pa*s", ("poise",), "p", "NIST811", "App. B.8 (poise = 1.0 E-01 Pa*s)"),
    ("St", 1e-4, "m^2/s", ("stokes",), "p", "NIST811", "App. B.8 (stokes = 1.0 E-04 m^2/s)"),
    ("gal", 1.0, f"{_GAL!r} m^3", ("gallon", "gallons", "gal_US"), "", "NIST811",
     "App. B.8 (gallon, U.S. = 231 in^3 = 3.785412 E-03 m^3)"),
    ("qt", 0.25, "gal", ("quart", "quarts"), "", "NIST811", "App. B.8 (quart, U.S. liquid = 9.463529 E-04 m^3)"),
    ("pint", 0.125, "gal", ("pints",), "", "NIST811", "App. B.8 (pint, U.S. liquid = 4.731765 E-04 m^3)"),
    ("floz", 1.0 / 128.0, "gal", ("fl_oz",), "", "NIST811",
     "App. B.8 (ounce, U.S. fluid = 2.957353 E-05 m^3)"),
    ("gal_imp", 4.54609e-3, "m^3", ("gal_UK",), "", "NIST811",
     "App. B.8 (gallon, Canadian and U.K. Imperial = 4.54609 E-03 m^3)"),
    ("mph", 1.0, "mi/h", (), "", "NIST811", "App. B.8 (mile per hour = 4.4704 E-01 m/s)"),
    ("knot", 1.0, "nmi/h", ("knots",), "", "NIST811", "App. B.8 (knot = 5.144444 E-01 m/s)"),
    ("rev", 2.0 * _PI, "rad", ("revolution", "revolutions", "turn", "turns"), "", "NIST811",
     "App. B.8 (revolution per minute = 1.047198 E-01 rad/s, i.e. 1 r = 2*pi rad)"),
    ("rpm", 1.0, "rev/min", ("RPM",), "", "NIST811", "App. B.8 (revolution per minute = 1.047198 E-01 rad/s)"),
    ("gon", _PI / 200.0, "rad", ("grad", "grade"), "", "NIST811", "App. B.8 (gon = 1.570796 E-02 rad)"),
    ("degF", 5.0 / 9.0, "K", ("fahrenheit", "deg_F", "degree_Fahrenheit"), "abs", "NIST811",
     "App. B.9 (T/K = (t/degF + 459.67)/1.8)"),
    ("degR", 5.0 / 9.0, "K", ("rankine", "deg_R"), "neutral", "NIST811", "App. B.9 (T/K = (T/degR)/1.8)"),
    ("delta_K", 1.0, "K", ("dK",), "delta", "SI9", "Sec. 2.3.1 (a temperature difference in kelvin)"),
    ("delta_degC", 1.0, "K", ("ddegC", "delta_C"), "delta", "SI9",
     "Sec. 2.3.1 (a Celsius temperature difference equals the same difference in kelvin)"),
    ("delta_degF", 5.0 / 9.0, "K", ("ddegF", "delta_F"), "delta", "NIST811", "App. B.9 (1 degF interval = 5/9 K)"),
    ("delta_degR", 5.0 / 9.0, "K", (), "delta", "NIST811", "App. B.9 (1 degR interval = 5/9 K)"),
    ("M", 1000.0, "mol/m^3", ("molar",), "p", "DEF", "1 M = 1 mol/L = 1000 mol/m^3 (IUPAC symbol for mol/dm^3)"),
    ("B", 8.0, "bit", ("byte", "bytes"), "p b", "IEC80000-13", "byte (B = 8 bit)"),
    ("bps", 1.0, "bit/s", (), "p", "IEC80000-13", "bit per second"),
    ("Bd", 1.0, "1/s", ("baud",), "p", "IEC60050", "baud (symbols per second)"),
    ("%", 0.01, "1", ("percent", "pct"), "", "NIST811", "Sec. 7.10.2 (percent = 0.01)"),
    ("ppm", 1e-6, "1", (), "", "NIST811", "Sec. 7.10.3 (ppm = 1e-6)"),
    ("ppb", 1e-9, "1", (), "", "NIST811", "Sec. 7.10.3 (ppb = 1e-9)"),
    ("cent", 0.01, "USD", ("cents",), "", "DEF", "1 cent = 0.01 USD"),
    ("week", 7.0, "d", ("weeks", "wk"), "", "DEF", "1 week = 7 d"),
    ("yr", 365.25, "d", ("year", "years", "julian_year"), "", "IAU1989",
     "Julian year = 365.25 d exactly (finance: prefer counting periods explicitly)"),
    ("month", 1.0 / 12.0, "yr", ("months", "mo"), "", "DEF",
     "conventional 1/12 Julian year; finance calculators should count periods explicitly"),
    ("cc", 1.0, "cm^3", (), "", "DEF", "1 cc = 1 cm^3"),
    ("cfm", 1.0, "ft^3/min", ("CFM",), "", "DEF", "cubic foot per minute"),
    ("gpm", 1.0, "gal/min", ("GPM",), "", "DEF", "US gallon per minute"),
    ("lpm", 1.0, "L/min", ("LPM",), "", "DEF", "litre per minute"),
]

# Whole-string aliases for common engineering spellings that a strict grammar would misread.
# Key is matched exactly (after unicode normalisation); value is the canonical expression.
COMPOUND_ALIASES: dict[str, str] = {
    "Nm": "N*m", "N.m": "N*m", "kNm": "kN*m", "Ncm": "N*cm", "Nmm": "N*mm", "mNm": "mN*m",
    "lb-ft": "lbf*ft", "lbft": "lbf*ft", "lb*ft": "lbf*ft", "ft-lb": "lbf*ft", "ftlb": "lbf*ft",
    "ft*lb": "lbf*ft", "ft-lbs": "lbf*ft", "lb-in": "lbf*in", "in-lb": "lbf*in", "in-lbs": "lbf*in",
    "lbin": "lbf*in", "inlb": "lbf*in",
    "kg-cm": "kgf*cm", "kgcm": "kgf*cm", "kgf-cm": "kgf*cm", "kgfcm": "kgf*cm",
    "oz-in": "ozf*in", "ozin": "ozf*in", "ozf-in": "ozf*in",
    "W/mK": "W/(m*K)", "W/m-K": "W/(m*K)", "W/m.K": "W/(m*K)",
    "W/m2K": "W/(m^2*K)", "W/m^2K": "W/(m^2*K)", "W/m2.K": "W/(m^2*K)", "W/m2-K": "W/(m^2*K)",
    "J/kgK": "J/(kg*K)", "J/kg.K": "J/(kg*K)", "J/kg-K": "J/(kg*K)",
    "kJ/kgK": "kJ/(kg*K)", "kJ/kg.K": "kJ/(kg*K)", "kJ/kg-K": "kJ/(kg*K)",
    "sqft": "ft^2", "sq_ft": "ft^2", "sqin": "in^2", "sq_in": "in^2", "sqm": "m^2", "sqmm": "mm^2",
    "r/min": "rpm", "kph": "km/h", "kmh": "km/h", "kmph": "km/h", "fps": "ft/s",
}

# Qualified spellings: accepted as the plain unit; the note (if any) is passed to the user as a warning.
_GAUGE = ("a GAUGE pressure was used as given, with no atmospheric pressure added; check whether this input "
          "wants gauge or absolute pressure")
_RMS = "an AC/RMS voltage or current was used as given (RMS); check that this input expects an RMS value"
_PEAK = "a PEAK value was used as given; check that this input expects a peak value (not RMS)"
_PP = "a PEAK-TO-PEAK value was used as given; check that this input expects peak-to-peak (not RMS or peak)"
QUALIFIED_ALIASES: dict[str, tuple[str, str | None]] = {
    "psig": ("psi", _GAUGE), "barg": ("bar", _GAUGE), "kPag": ("kPa", _GAUGE),
    "VDC": ("V", None), "Vdc": ("V", None), "mVDC": ("mV", None), "kVDC": ("kV", None),
    "VAC": ("V", _RMS), "Vac": ("V", _RMS), "Vrms": ("V", _RMS), "V_rms": ("V", _RMS), "mVrms": ("mV", _RMS),
    "kVAC": ("kV", _RMS), "Arms": ("A", _RMS), "A_rms": ("A", _RMS), "mArms": ("mA", _RMS),
    "Vpk": ("V", _PEAK), "Vp": ("V", _PEAK), "Apk": ("A", _PEAK), "mVpk": ("mV", _PEAK),
    "Vpp": ("V", _PP), "Vp-p": ("V", _PP), "mVpp": ("mV", _PP), "App": ("A", _PP),
}

# Logarithmic level units: name -> (aliases, reference unit expr or None for a pure ratio,
#                                   reference value in that unit, multiplier 10 (power) or 20 (root-power),
#                                   source key, locator)
LEVEL_UNITS: dict[str, tuple] = {
    "dB": (("decibel", "decibels", "dBi", "dBc"), None, None, 10.0, "IEC60027-3",
           "Sec. 4 (decibel; dBi/dBc are dB ratios re isotropic antenna / carrier)"),
    "dBm": (("dBmW",), "W", 1e-3, 10.0, "IEC60027-3", "power level re 1 mW"),
    "dBW": ((), "W", 1.0, 10.0, "IEC60027-3", "power level re 1 W"),
    "dBm/Hz": ((), "W/Hz", 1e-3, 10.0, "IEC60027-3", "power spectral density level re 1 mW/Hz"),
    "dBV": ((), "V", 1.0, 20.0, "IEC60027-3", "voltage level re 1 V"),
    "dBuV": (("dBmicroV",), "V", 1e-6, 20.0, "IEC60027-3", "voltage level re 1 uV"),
    "dBSPL": (("dB_SPL", "dB(SPL)", "dB SPL", "dBspl"), "Pa", 20e-6, 20.0, "ISO1683",
              "Table 1 (sound pressure level re p0 = 20 uPa)"),
}

# Spellings that are ambiguous or wrong, with the reason given to the user instead of a guess.
AMBIGUOUS: dict[str, str] = {
    "ton": "'ton' is ambiguous: use 'short_ton' (2000 lb), 'long_ton' (2240 lb), 't' (metric tonne) "
           "or 'TR' (ton of refrigeration)",
    "tons": "'tons' is ambiguous: use 'short_ton', 'long_ton', 't' (metric tonne) or 'TR'",
    "Cal": "'Cal' (food Calorie) is a kilocalorie: write 'kcal'",
    "KB": "'KB' is ambiguous: write 'kB' (1000 bytes) or 'KiB' (1024 bytes)",
    "Kb": "'Kb' is ambiguous: write 'kbit' (1000 bits) or 'Kibit' (1024 bits)",
    "b": "'b' is ambiguous (bit or barn): write 'bit'",
    "pt": "'pt' is ambiguous (pint or typographic point): write 'pint' (US liquid pint)",
    "G": "'G' alone is not a unit here: for gauss write 'gauss'; 'G' is also the giga prefix (e.g. 'GHz')",
    "a": "'a' alone is not a unit here: for years write 'yr'",
    "k": "'k' is only a prefix: add a unit, e.g. 'kohm', 'kN', 'kW'",
    "u": "'u' is the micro prefix: add a unit, e.g. 'uF', 'um'; for the atomic mass unit write 'Da'",
}

# Offsets of the absolute temperature scales: SI kelvin = value * factor + offset.
# degC: T/K = t/degC + 273.15 (SI Brochure 9th ed., Sec. 2.3.1); degF: T/K = (t/degF + 459.67)/1.8
# (NIST SP 811, 2008 ed., App. B.9).
TEMPERATURE_OFFSETS: dict[str, float] = {"degC": 273.15, "degF": 459.67 * 5.0 / 9.0}
