"""Other processes: arc-welding heat input and casting solidification time (Chvorinov's rule)."""
from __future__ import annotations

from engcalc.core import (Constraint, DimensionError, EngCalcError, Golden, Input, InputError, Output, Quantity,
                          RangeError, calculator, cite, get_table)

from ._refs import CHVORINOV1940, EN1011_1, ISO_TR18491, SSAB_HEAT, groover


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="weld_heat_input",
    title="Arc welding heat input (kJ/mm) from voltage, current, travel speed and process",
    description="Arc energy E = U*I/v and heat input Q = k*E with the thermal efficiency k of the process "
                "(SAW 1.0, MMA/MIG/MAG/FCAW 0.8, TIG/plasma 0.6, table manufacturing.weld_thermal_efficiency) "
                "or an explicit k. Travel speed accepts mm/min, mm/s or in/min.",
    inputs=[Input("voltage", "V", "arc voltage U", gt=0, max=100, aliases=("u",)),
            Input("current", "A", "welding current I", gt=0, max=2000, aliases=("i", "amps")),
            Input("travel_speed", "mm/min", "travel speed v", gt=0, max=20000, aliases=("speed", "v")),
            Input("process", description="welding process (row of manufacturing.weld_thermal_efficiency)",
                  table="manufacturing.weld_thermal_efficiency", optional=True),
            Input("k", "1", "thermal efficiency factor (or give process)", optional=True, gt=0, max=1,
                  aliases=("efficiency", "thermal_efficiency"))],
    outputs=[Output("arc_energy", "kJ/mm", "arc energy U*I/v"), Output("heat_input", "kJ/mm", "heat input k*U*I/v"),
             Output("k_used", "1", "thermal efficiency factor used")],
    formula=[("E = U * I / v  (arc energy)", cite(ISO_TR18491, "arc energy and heat input definitions")),
             ("Q = k * U * I / v * 10^-3  [kJ/mm, v in mm/s]", cite(EN1011_1, "heat input clause")),
             ("k: SAW 1.0; MMA, MAG 0.8; TIG 0.6", SSAB_HEAT)],
    assumptions=["constant (average) voltage and current; for pulsed/waveform-controlled welding use the "
                 "instantaneous energy method of ISO/TR 18491", "k values are approximate process averages"],
    citations=[cite(EN1011_1, "heat input clause (thermal efficiency factor k)"), SSAB_HEAT],
    confidence="high",
    tags=["heat input", "welding", "arc energy", "kj/mm", "mig", "mag", "tig", "stick", "saw", "wps",
          "travel speed"],
    constraints=[Constraint.exactly(1, ["process", "k"])],
    golden=[
        Golden({"voltage": "25 V", "current": "200 A", "travel_speed": "300 mm/min", "process": "mag"},
               {"arc_energy": 1.0, "heat_input": 0.8, "k_used": 0.8}, rel_tol=1e-9,
               source="hand: E = 25*200*60/(300*1000) = 1.0 kJ/mm; Q = 0.8*1.0 = 0.8 kJ/mm (k MAG = 0.8, SSAB)",
               kind="hand"),
        Golden({"voltage": "12 V", "current": "120 A", "travel_speed": "100 mm/min", "process": "tig"},
               {"arc_energy": 0.864, "heat_input": 0.5184}, rel_tol=1e-9,
               source="hand: E = 12*120*60/(100*1000) = 0.864 kJ/mm; Q = 0.6*0.864 = 0.5184 kJ/mm", kind="hand"),
        Golden({"voltage": "30 V", "current": "500 A", "travel_speed": "10 mm/s", "k": 1.0},
               {"heat_input": 1.5}, rel_tol=1e-9, source="hand: Q = 1.0*30*500/10*1e-3 = 1.5 kJ/mm", kind="hand"),
    ],
)
def weld_heat_input(voltage, current, travel_speed, process, k):
    if k is None:
        k = get_table("manufacturing.weld_thermal_efficiency").value("k", {"process": process})
    e = voltage * current * 60.0 / (travel_speed * 1000.0)
    return {"arc_energy": e, "heat_input": k * e, "k_used": k}


# ------------------------------------------------------------------------------------------------------------
_CHV = cite(CHVORINOV1940, "solidification time proportional to (V/A)^2")
_CHV_G = groover("Sec. 10.3 (solidification time: Chvorinov's rule TTS = Cm*(V/A)^n, n = 2 usually)")
_G3_SLIDES = ("Groover, Fundamentals of Modern Manufacturing 3e (Wiley 2007), Ch. 10 problem solutions as reproduced "
              "in the slide deck 'ch10-math', https://www.slideshare.net/slideshow/ch10-math/9297631 (accessed 2026)")
_B_FIX = ("write B with its unit as time / length^n, e.g. '3.26 min/cm^2' or '2.0 s/mm^2' for n = 2, "
          "'2 min/in^1.5' for n = 1.5; or give a reference casting (ref_time, ref_volume, ref_area) instead")


def _mold_constant_min_per_cm_n(text, n):
    """B given as text with a unit of time/length^n -> plain number in min/cm^n. Refuses any other dimension,
    in particular a B in min/cm^2 used with n != 2 (its length exponent does not match n)."""
    try:
        q = Quantity.parse(str(text))
    except EngCalcError as e:
        raise InputError(f"mold_constant: {e.message}", fix=_B_FIX, field="mold_constant") from None
    if q.dim.dimensionless:
        raise InputError(f"mold_constant: {text!r} has no unit; B depends on the length and time units "
                         f"(min/cm^{n:g} differs from min/in^{n:g})", fix=_B_FIX, field="mold_constant")
    e = q.dim.e     # exponents of (m, kg, s, A, K, mol, cd, rad, bit, USD)
    p = -float(e[0])
    if not (e[2] == 1 and all(x == 0 for i, x in enumerate(e) if i not in (0, 2)) and abs(p - n) < 1e-9):
        raise DimensionError(
            f"mold_constant: {text!r} is a [{q.dim}], but with exponent n = {n:g} the mold constant must be a "
            f"time / length^{n:g} (e.g. min/cm^{n:g})",
            fix="the units of B must match the exponent: a B fitted with n = 2 (min/cm^2) cannot be used with "
                "another n. Use n = 2, give B in time/length^n, or give a reference casting (ref_time, ref_volume, "
                "ref_area) poured in the same mold so that B is fitted for this n", field="mold_constant")
    if not q.si > 0:
        raise RangeError(f"mold_constant must be > 0 (got {text!r})", fix=_B_FIX, field="mold_constant")
    return q.si / 60.0 / 100.0 ** p      # s/m^n -> min/cm^n


@calculator(
    id="chvorinov_solidification",
    title="Casting solidification time (Chvorinov's rule), mold constant from a reference casting",
    description="Total solidification time t = B*(V/A)^n of a casting (or riser) with volume V and cooling surface "
                "area A, with the mold constant B given (with its unit, time/length^n) or determined from a "
                "reference casting poured in the same mold material and metal. Useful to check that a riser "
                "freezes after the casting it feeds.",
    inputs=[Input("volume", "cm^3", "casting (or riser) volume V", gt=0, aliases=("v",)),
            Input("surface_area", "cm^2", "cooling surface area A", gt=0, aliases=("area", "a")),
            Input("mold_constant", "text", "mold constant B WITH its unit, time/length^n: e.g. '3.26 min/cm^2' or "
                  "'2.0 s/mm^2' (n = 2), '2 min/in^1.5' (n = 1.5); or give a reference casting instead",
                  optional=True, example="3.26 min/cm^2", aliases=("b", "cm")),
            Input("ref_time", "min", "solidification time of the reference casting", optional=True, gt=0),
            Input("ref_volume", "cm^3", "volume of the reference casting", optional=True, gt=0),
            Input("ref_area", "cm^2", "surface area of the reference casting", optional=True, gt=0),
            Input("exponent", "1", "exponent n", default=2.0, default_note="n = 2 (Chvorinov; Groover 4e Sec. "
                                                                           "10.3)", min=1.0, max=3.0,
                  range_note="n = 2 is the classic value; use another n only if it was fitted to your castings")],
    outputs=[Output("solidification_time", "min", "total solidification time"),
             Output("modulus", "cm", "casting modulus V/A"),
             Output("mold_constant", "1", "mold constant B as a plain number in min/cm^n (minutes and "
                                          "centimetres, n = exponent); its unit is given in mold_constant_unit"),
             Output("mold_constant_unit", "text", "unit of the mold_constant number (min/cm^n)")],
    formula=[("t = B * (V/A)^n", _CHV_G), ("B = t_ref / (V_ref/A_ref)^n", _CHV_G),
             "B has the unit time / length^n (min/cm^2 only when n = 2); with a reference casting "
             "t = t_ref * (M/M_ref)^n, M = V/A, which needs no B units"],
    assumptions=["same metal, pouring temperature and mold material as used for B", "1-D heat flow into the mold",
                 "B and n belong together: a B fitted with one n is not valid with another n"],
    citations=[_CHV, _CHV_G],
    confidence="medium",
    accuracy="empirical rule; good for comparing casting and riser freezing times",
    tags=["casting", "chvorinov", "solidification time", "riser", "sand casting", "modulus", "foundry"],
    constraints=[Constraint("give mold_constant, or ref_time + ref_volume + ref_area",
                            lambda v: (v["mold_constant"] is not None) != all(
                                v[k] is not None for k in ("ref_time", "ref_volume", "ref_area"))
                            and (v["mold_constant"] is None or all(v[k] is None for k in ("ref_time", "ref_volume",
                                                                                           "ref_area"))),
                            fix="give either the mold constant B or all three reference-casting values")],
    golden=[
        Golden({"volume": "1000 cm^3", "surface_area": "600 cm^2", "mold_constant": "2 min/cm^2"},
               {"modulus": 1.666666667, "solidification_time": 5.555555556, "mold_constant": 2.0,
                "mold_constant_unit": "min/cm^2"}, rel_tol=1e-9,
               source="hand: V/A = 1000/600 = 1.66667 cm; t = 2*1.66667^2 = 5.5556 min", kind="hand"),
        Golden({"volume": "500 cm^3", "surface_area": "400 cm^2", "ref_time": "1.5 min", "ref_volume": "100 cm^3",
                "ref_area": "150 cm^2"},
               {"mold_constant": 3.375, "solidification_time": 5.2734375}, rel_tol=1e-9,
               source="hand: B = 1.5/(100/150)^2 = 1.5/0.44444 = 3.375 min/cm^2; t = 3.375*(500/400)^2 = 5.2734 min",
               kind="hand"),
        Golden({"volume": "3926990.817 mm^3", "surface_area": "424115.008 mm^2", "mold_constant": "2.0 s/mm^2"},
               {"solidification_time": "171.5 s"}, rel_tol=1e-3,
               source=_G3_SLIDES + ", Problem 10.17 (Al disk D = 500 mm, t = 20 mm, Cm = 2.0 s/mm^2): "
                      "V = 3,926,991 mm^3, A = 424,115 mm^2, TTS = 171.5 s; hand check: V/A = 9.259259 mm, "
                      "2.0*9.259259^2 = 171.468 s", kind="published"),
        Golden({"volume": "1000 cm^3", "surface_area": "600 cm^2", "mold_constant": "3.5 min/cm^2"},
               {"solidification_time": 9.72}, rel_tol=1e-3,
               source=_G3_SLIDES + ", Problem 10.21 (10 cm cube, Cm = 3.5 min/cm^2): TTS = 9.72 min; hand check: "
                      "3.5*(1000/600)^2 = 9.7222 min", kind="published"),
        Golden({"volume": "10 in^3", "surface_area": "20 in^2", "mold_constant": "2 min/in^1.5", "exponent": 1.5},
               {"solidification_time": 0.707106781, "modulus": 1.27, "mold_constant": 0.494059689,
                "mold_constant_unit": "min/cm^1.5"}, rel_tol=1e-8,
               source="hand: V/A = 0.5 in = 1.27 cm; t = 2*0.5^1.5 = 0.70711 min; B = 2/2.54^1.5 = 0.49406 "
                      "min/cm^1.5 (check 0.49406*1.27^1.5 = 0.70711 min)", kind="hand"),
        Golden({"volume": "500 cm^3", "surface_area": "400 cm^2", "ref_time": "1.5 min", "ref_volume": "100 cm^3",
                "ref_area": "150 cm^2", "exponent": 1.5},
               {"solidification_time": 3.851174232, "mold_constant": 2.755675961,
                "mold_constant_unit": "min/cm^1.5"}, rel_tol=1e-8,
               source="hand: B = 1.5/(100/150)^1.5 = 1.5/0.544331 = 2.75568 min/cm^1.5; t = 2.75568*1.25^1.5 "
                      "= 3.85117 min = 1.5*(1.25/0.66667)^1.5", kind="hand"),
        Golden({"volume": "10 in^3", "surface_area": "20 in^2", "mold_constant": "2 min/in^2", "exponent": 1.5},
               raises="DimensionError", source="B in time/length^2 used with n = 1.5: the units do not match the "
                                               "exponent -> refused (was silently converted with the n = 2 factor)",
               kind="hand"),
        Golden({"volume": "1000 cm^3", "surface_area": "600 cm^2", "mold_constant": "2"},
               raises="InputError", source="B without a unit is ambiguous (min/cm^2 vs min/in^2) -> refused",
               kind="hand"),
    ],
)
def chvorinov_solidification(volume, surface_area, mold_constant, ref_time, ref_volume, ref_area, exponent):
    if mold_constant is None:
        b = ref_time / (ref_volume / ref_area) ** exponent
    else:
        b = _mold_constant_min_per_cm_n(mold_constant, exponent)
    m = volume / surface_area
    return {"solidification_time": b * m ** exponent, "modulus": m, "mold_constant": b,
            "mold_constant_unit": f"min/cm^{exponent:g}"}
