# Contributing a domain to engcalc

engcalc is called by small local LLMs through ONE tool. The model never does arithmetic: every number it reports
must come out of a calculator, a table lookup or a unit conversion in this library. So every calculator has to be
correct, cited, range-checked and tested, and it has to refuse bad input with a message that tells the model how
to fix the call.

This document is the contract. `engcalc/domains/_template/` is a complete, tested example of everything below.
Copy it.

---

## 1. Ground rules (non-negotiable)

1. **Python standard library only.** No pip/npm/GitHub packages, no numpy/scipy/sympy/pint, no vendored binaries.
   `tests/test_repo_rules.py` fails the build on any non-stdlib import.
2. **ASCII only** in every `.py` and `.json` file under `engcalc/` (write `um`, `ohm`, `degC`, `deg`, `^2`).
   Users may type unicode (micro sign, Omega, degree sign, superscripts); the units engine normalises it.
3. **Every equation and every table value carries a citation** (section 5) **and a confidence tag** (section 6).
4. **Never invent numbers.** If you are not sure a value or formula is right, mark it `"unverified"`. Unverified
   rows/calculators are excluded from defaults (search results, choices, lookups) and never used silently.
5. **>= 2 golden tests per calculator** from published worked examples or hand-verified arithmetic, each citing
   where its expected value comes from (section 7).
6. **Only touch your own domain.** Builders work in parallel. You may create/modify only:
   - `engcalc/domains/<your_domain>/**` (code + `tables/*.json`)
   - `tests/domains/test_<your_domain>.py` (optional extra tests)
   Do NOT edit `engcalc/core/`, other domains, or shared files. If you need a core change (a missing unit, a new
   input kind), stop and report it instead.
7. Treat `local-engineer` (an earlier, private calculator set; not included) as a read-only reference.

---

## 2. File layout

```
engcalc/domains/<domain>/          # lowercase snake_case package name = the domain id
    __init__.py                    # DOMAIN_INFO = {"title": ..., "description": ...}
    <topic>.py                     # calculators (any number of modules, sub-packages allowed)
    _helpers.py                    # private helpers (still imported; keep calculators out of it if you like)
    tables/<name>.json             # lookup tables -> table id "<domain>.<name>"
tests/domains/test_<domain>.py     # optional: extra unit tests (property checks, edge cases)
```

Discovery is automatic: every package under `engcalc/domains/` whose name does not start with `_` is imported,
every module in it is imported, every `Calculator` object found at module level is registered, and every
`tables/*.json` is loaded. There is no central list to edit.

Ids: a calculator id is `<domain>.<name>` (you write only `<name>`; the domain comes from the package).
Use descriptive names that a search can find: `pcb.trace_width_ipc2221`, `fasteners.bolt_preload_torque`.

---

## 3. Writing a calculator

```python
from engcalc.core import (Constraint, Golden, Input, Output, RangeError, calculator, cite, constants,
                          get_table)

INCROPERA7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass "
              "Transfer, 7th ed., John Wiley & Sons (2011)")
FOURIER = cite(INCROPERA7, "Sec. 1.2.1, Eqs. 1.1-1.2; Sec. 3.1.1, Eqs. 3.4 and 3.6")

@calculator(
    id="plane_wall_conduction",
    title="Steady 1-D conduction through a plane wall",                 # <= 90 chars
    description="Heat rate, heat flux and thermal resistance of a flat wall with fixed surface temperatures.",
    inputs=[
        Input("k", "W/(m*K)", "thermal conductivity of the wall material", gt=0, max=5000,
              range_note="no engineering solid exceeds ~5000 W/(m*K)"),
        Input("area", "m^2", "wall area normal to the heat flow", gt=0),
        Input("thickness", "m", "wall thickness in the direction of heat flow", gt=0),
        Input("delta_t", "delta_K", "temperature difference between the two surfaces", min=0),
    ],
    outputs=[Output("q", "W", "heat rate through the wall"),
             Output("heat_flux", "W/m^2", "heat flux q'' = q / A"),
             Output("r_th", "K/W", "conduction thermal resistance L/(k A)")],
    formula=["q'' = k * dT / L", "q = q'' * A", "R_th = L / (k * A)"],
    assumptions=["steady state", "one-dimensional conduction", "constant k", "no heat generation"],
    citations=[FOURIER],
    confidence="high",
    tags=["heat", "conduction", "fourier", "wall", "insulation", "heat loss"],
    golden=[
        Golden({"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0.15 m", "delta_t": "250 K"},
               {"q": "1700 W", "heat_flux": "2833 W/m^2"}, rel_tol=2e-4,
               source="Incropera 7e Example 1.1: q'' = 2833 W/m^2, q = 1700 W", kind="published"),
        Golden({"k": "0.04 W/(m*K)", "area": "2 m^2", "thickness": "50 mm", "delta_t": "20 K"},
               {"q": 32.0, "r_th": 0.625},
               source="hand: q = 0.04*2*20/0.05 = 32 W; R = 0.05/(0.04*2) = 0.625 K/W", kind="hand"),
        Golden({"k": "1.7 W/(m*K)", "area": "0.6 m^2", "thickness": "0 mm", "delta_t": "250 K"},
               raises="RangeError", source="zero thickness is refused", kind="hand"),
    ],
)
def plane_wall_conduction(k, area, thickness, delta_t):
    flux = k * delta_t / thickness
    return {"q": flux * area, "heat_flux": flux, "r_th": thickness / (k * area)}
```

The decorator validates everything at import time and raises `RegistrationError` listing ALL problems at once.
Run `python -m engcalc test` after every change.

### 3.1 The unit you declare is the unit you get

The function receives every quantity as a plain float **in the Input's declared unit**, and must return every
output **in the Output's declared unit**. Users may pass any compatible unit ("150 mm", "6 in", "0.5 ft"); the
framework converts, range-checks, and refuses dimension mismatches. Declare whatever unit the formula is written
in: SI for textbook physics, `mil`/`oz`-based for IPC-2221, `psi`/`kpsi` for a US design chart, `degF` for an
empirical correlation in Fahrenheit. Never convert units by hand inside the function.

Unit syntax: `mm`, `kN`, `MPa`, `W/(m^2*K)`, `m/s^2`, `N*m`, `lbf*in`, `kg/m^3`, `V/sqrt(Hz)`, `1` (pure number),
`%`. A `/` divides by the whole following product (`J/kg*K` == `J/(kg*K)`), but write parentheses anyway.
List every unit: `python -m engcalc units`. Check one: `python -m engcalc units "W/mK"`.

### 3.2 Input options

| option | meaning |
|---|---|
| `Input(name, unit, description)` | name: lowercase snake_case; unit: declared unit, or `"text"`, `"bool"`; description required |
| `min=`, `max=` | inclusive bounds; `gt=`, `lt=` exclusive bounds. Numbers are in the declared unit, or strings with units (`max="35 A"`) |
| `range_note=` | WHY the bounds exist ("IPC-2221 chart envelope", "correlation fitted for 0.6 < Pr < 160") - shown in the error |
| `fix=` | what the user should do when out of range ("split the current over parallel traces") |
| `soft_min=`, `soft_max=`, `soft_note=` | outside these the run succeeds but adds a warning |
| `default=`, `default_note=` | a default needs a note saying where its value comes from (cite physical constants: use `constants`) |
| `choices=["a", "b"]` or `{"a": "meaning", ...}` | categorical input (matching is case/space/hyphen-insensitive) |
| `table="<domain>.<table>"` | the allowed values are the row keys of a table (verified rows only) |
| `integer=True` | whole number, unit must be `"1"` |
| `optional=True` | may be omitted; the function receives `None`. Use with `Constraint.exactly(...)` |
| `many=True`, `min_items`, `max_items` | a JSON list of values (each converted and range-checked); the function gets a list |
| `aliases=("I", "amps")` | extra names users may pass |
| `example="12 mm"` | example shown in the schema (defaults to the first golden's value) |
| `abs_temp_ok=True` | silence the temperature-difference name check (see 3.3) when the value really is absolute |

Bare numbers: a number without a unit is REFUSED for any dimensional input (the model must say "4.7 kohm", not
4.7). Dimensionless inputs (`"1"`, `"%"`) accept bare numbers. Booleans are `"bool"` inputs, never 1.0/0.0.
Categories are `choices`, never numeric codes.

### 3.3 Temperatures, angles, levels, money

- `K`, `degC`, `degF`, `degR` are ABSOLUTE temperatures. Differences MUST be declared `delta_K` (or
  `delta_degC` / `delta_degF`). On a `delta_*` input, a user value "25 degC" is read as a 25 K difference (with
  a warning), never as 298.15 K. Registration refuses an absolute temperature unit on inputs named like a
  difference (`delta_*`, `dt`, `*_rise`, `*_drop`, `lmtd`, `superheat`, ...).
- Angles are a tracked dimension: declare `deg` or `rad`; "45" alone is refused, "45 deg" is converted.
  Angular speed is `rad/s` or `rpm`; it does NOT convert to `Hz` (that hides a factor 2*pi) - declare whichever
  your formula uses.
- Logarithmic levels: declare `dB` (pure ratio/gain), `dBm`, `dBW`, `dBV`, `dBuV`, `dBSPL`, `dBm/Hz`. Users may
  give levels or linear values ("1 W" for a dBm input). `dB/m` style compounds treat dB as a label.
- Money: `USD` (alias `$`), `cent`. There are no exchange rates. Battery capacity: `Ah`/`mAh`; energy `Wh`/`kWh`.
- Mass vs force: `kg`/`lb` are mass, `kgf`/`lbf` are force; servo torque "kg-cm" is read as `kgf*cm`.

### 3.4 Outputs

`Output(name, unit, description)`; unit may be `"text"` (e.g. a regime "laminar"/"turbulent" - never numeric
codes) or `"bool"`. Options: `integer=True`, `many=True` (a list, e.g. a payment schedule), `min=`/`max=` sanity
bounds (`warn_only=True` to warn instead of refusing), `bound_note=`, `sig=` (significant figures of the
human-readable `text`; default 5, USD outputs default to 2 decimals). The `value` field always carries full
precision.

The function returns a dict with exactly the declared output names. It may add `"_warnings": [...]` (strings)
for conditions the user must see ("Re = 2400 is in the transition region; result uncertain").

### 3.5 Refusing inside the formula

Check validity that depends on computed values inside the function and raise with a fix-it message:

```python
from engcalc.core import RangeError
re_d = rho * v * d / mu
if re_d < 1e4:
    raise RangeError(f"Re = {re_d:.0f} is below the Dittus-Boelter range (Re >= 1e4)",
                     fix="use a laminar-flow correlation for Re < 2300")
```

`ZeroDivisionError`, `OverflowError`, math-domain errors and non-finite outputs are converted to
`CalculationError` automatically, but explicit checks give far better messages.

### 3.6 Constraints across inputs

```python
constraints=[Constraint("r_outer > r_inner", lambda v: v["r_outer"] > v["r_inner"],
                        fix="r_outer is the larger radius")]
```

Solve-for-the-missing-one (one calculator instead of three):

```python
inputs=[Input("v", "V", "voltage", optional=True), Input("i", "A", "current", optional=True),
        Input("r", "ohm", "resistance", optional=True, gt=0)],
constraints=[Constraint.exactly(2, ["v", "i", "r"])],
```

### 3.7 Tables and constants inside a calculator

```python
from engcalc.core import constants, get_table
k = get_table("thermal.solids_300k").value("k", {"material": material})       # exact row
nu = get_table("thermal.air_1atm").value("nu", {}, t)                           # interpolated at t (axis unit)
g = constants.G0                                                                # 9.80665 m/s^2, cited
```

Call `get_table` INSIDE the function, never at import time. Rows read during a run are attached to the result
(`tables_used`, with their citations) automatically. Available constants: `python -m engcalc constants`.

### 3.8 Reusing another calculator

`other_calc.compute(name=value, ...)` takes values in the OTHER calculator's declared units and returns its outputs
in its declared units, with its range checks applied. Import it from its module; the registry registers each
calculator only in its own domain.

### 3.9 Avoid duplicates

Search first (`python -m engcalc search ...`). Do not re-implement another domain's calculator. Do not make one
tool per solved-for variable (use `optional` + `Constraint.exactly`). Use lists (`many=True`) instead of
`series_2`/`series_3` variants. Put good search words in `title` and `tags`.

---

## 4. Lookup tables (JSON)

`engcalc/domains/<domain>/tables/<name>.json`, id `"<domain>.<name>"`:

```json
{
  "id": "thermal.air_1atm",
  "title": "Air at atmospheric pressure: properties vs temperature",
  "description": "What the table contains and its scope.",
  "confidence": "high",
  "key": ["material"],
  "axis": "T",
  "interpolation": "linear",
  "valid_range": "100-3000 K, 1 atm",
  "columns": {
    "material": {"type": "text", "description": "row key"},
    "T":  {"unit": "K", "description": "temperature"},
    "nu": {"unit": "m^2/s", "description": "kinematic viscosity", "interp": "log"},
    "pr": {"unit": "1", "description": "Prandtl number"}
  },
  "sources": {
    "inc7": {"citation": "Incropera, DeWitt, Bergman, Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., Wiley (2011)",
             "url": ""}
  },
  "notes": ["anything a user must know"],
  "rows": [
    {"material": "air", "T": 300, "nu": 15.89e-6, "pr": 0.707, "source": "inc7", "locator": "Table A.4"},
    {"material": "air", "T": 350, "nu": 20.92e-6, "pr": 0.700, "source": "inc7", "locator": "Table A.4",
     "confidence": "medium", "note": "re-check digits",
     "cell_sources": {"pr": {"source": "inc7", "locator": "Table A.4 footnote"}}}
  ],
  "checks": [{"where": {"material": "air"}, "at": "325 K", "column": "nu", "expected": 18.405e-6,
              "rel_tol": 1e-9, "source": "hand: (15.89 + 20.92)/2 = 18.405e-6"}]
}
```

Rules (enforced at load):
- `columns`: `type` is `number` (default; needs `unit`), `int`, `text` or `bool`; every column has a description.
  Numbers are stored IN THE COLUMN UNIT. `null` means "not available" (lookups of it are refused).
- Every row has `source` (a key of `sources`) and a non-empty `locator` (table / page / figure / equation).
  `cell_sources` overrides the citation for individual cells. Each `sources` citation needs a year or a URL.
- `confidence` (table default, row override): `high` | `medium` | `low` | `unverified`. Unverified rows are hidden
  from choices and lookups unless the caller passes `include_unverified`.
- `key`: zero or more `text`/`int` columns matched exactly (case/space/hyphen-insensitive). `axis`: one `number`
  column. `interpolation`: `none` (exact rows only: thread tables, AWG, standard sizes), `linear`, or `log`
  (linear in ln y). A column may override with `"interp"`. Only declare interpolation where the source says
  interpolation is valid. Values outside the tabulated axis range are always REFUSED (no extrapolation).
- Unique (key, axis) per row. ASCII only. Optional `checks` run in `python -m engcalc test`.

Lookup API: `t.lookup(where, at, columns)` -> dict with values, method, citations, confidence;
`t.value(column, where, at)` -> float; `t.row(where)` -> dict; `t.choices()` -> row keys.

---

## 5. Citation format

```python
cite(source, locator, url="", note="")
```
- `source` names the work precisely and MUST contain a year (or give a URL):
  - book: `"R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill (2015)"`
  - standard: `"IPC-2221B (2012), Generic Standard on Printed Board Design"`
  - paper: `"Churchill & Chu, Int. J. Heat Mass Transfer 18, 1323-1329 (1975)"`
  - app note / datasheet: `"Texas Instruments SLVA477B (2015), Basic Calculation of a Buck Converter's Power Stage"`
- `locator` points inside it: `"Sec. 8-8, Eq. 8-27"`, `"Table A-22"`, `"Fig. 6-4"`, `"Example 6.6, p. 380"`.
- `url` only for public authoritative pages (standards bodies, NIST, manufacturer app notes). Do not invent URLs.
- Formula lines that come from different sources: `formula=[("I = k dT^0.44 A^0.725", IPC2221), ...]` - the
  citation is appended to `citations` and the line is tagged `[n]`.

Never cite a third-party software library as the source of a formula; cite the book/paper/standard it implements.

---

## 6. Confidence tags

| tag | use for |
|---|---|
| `high` | exact definitions, standard values, textbook formulas, values checked digit-by-digit against the source |
| `medium` | published empirical correlations with known scatter (state it in `accuracy=`), transcriptions not yet double-checked |
| `low` | rules of thumb, "typical" / datasheet values, sources of limited authority (results carry a LOW warning) |
| `unverified` | anything you could not check. Excluded from defaults; results carry an UNVERIFIED warning |

Use `accuracy="+/-25% (Incropera 7e Sec. 8.5)"` for correlations.

---

## 7. Golden tests

```python
Golden(inputs, expected, source="...", kind="published" | "standard" | "hand",
       rel_tol=1e-6, abs_tol=0.0, tol={"q": 2e-3}, raises=None, policy="strict", note="")
```
- `inputs`: what a user would pass - strings WITH units ("150 mm"); this exercises the unit parser.
  Dimensionless inputs may be numbers. Omit optional inputs; lists for `many=True` inputs.
- `expected`: output name -> number in the OUTPUT'S DECLARED unit, or a string with a unit ("1700 W"), or the exact
  text/bool; lists for `many=True` outputs. Check only outputs the source actually gives.
- `source`: where the expected values come from - REQUIRED:
  - `published`: book/paper/app-note worked example or tabulated result, with edition and example number:
    `"Shigley 10e Example 8-4: Fi = 9.6 kip"`. Set `rel_tol` to the printed precision (4 significant figures
    -> `rel_tol=5e-4`).
  - `standard`: a value printed in a standard: `"ISO 724:1993 Table 1: d2 = 9.026 mm for M10x1.5"`.
  - `hand`: your own arithmetic, shown in full in `source` (must contain `=`):
    `"hand: q = 0.04*2*20/0.05 = 32 W"`. Hand values check the implementation, so ALSO include a published one
    whenever a published worked example exists.
- `raises="RangeError"` (or `InputError`, `DimensionError`, `TableError`, ...): an error golden proving that bad
  input is refused. Error goldens are encouraged but do not count towards the minimum of 2.
- Golden values must never be produced by running this code (or a third-party library) and pasting the output.

All goldens of all calculators run in `tests/test_golden_all.py` and `python -m engcalc test`. You do not write
test code for them.

---

## 8. Porting from local-engineer (read-only reference)

`local-engineer/engtools/` (private, not in this repository) has ~230 closed-form calculators that use
only `math`. When porting:
- Its functions take SI floats; here you may declare SI units and keep the math, or declare the units the source
  formula uses.
- Replace `external: 1.0/0.0`, `heating`, `counterflow` floats with `bool` or `choices` inputs.
- Replace numeric result codes (`regime` 1/2/3, `spontaneous` 1/0) with `text`/`bool` outputs.
- Temperature differences (lmtd, delta_t, rise) -> `delta_K`. dBm -> `dBm`. Money -> `USD`. Battery capacity ->
  `Ah`. Reactive power -> `var`. Vector magnitudes -> a real unit, not dimensionless.
- Merge per-variable and 2/3-element variants (ohms_law_v/i/r, series_2/_3) into one calculator.
- Re-source every expected value that local-engineer took from numpy/scipy/CoolProp/pint/fluids/ht: use the book,
  the standard, or hand arithmetic.
- Take its `reference` strings as leads, then verify them; its embedded `example=` values were often computed from
  its own code and are NOT golden sources.

---

## 9. Checklist before you commit

1. `python -m engcalc test` prints `RESULT: OK` (contract + all goldens + table checks).
2. `python -m unittest discover -s tests -t .` passes.
3. `python -m engcalc search "<how a user would ask>"` finds your calculator with `match: strong`.
4. `python -m engcalc run <id> name="value unit" ...` gives the published answer.
5. Every calculator: >= 2 cited value goldens, citations with edition/year + locator, assumptions, ranges with
   `range_note` where the source has limits, correct confidence.
6. Only files in your domain folder (and your optional test file) changed.
7. Commit with a clear message.

---

## 10. API reference (what the harness and the model see)

Single tool: `engcalc.handle(request: dict | str) -> dict` (never raises). Actions:
`search {query, domain?, limit?}`, `describe {id}`, `run {id, inputs, output_units?, policy?}`,
`convert {value, to}`, `tables {domain?}`, `table {id, where?, at?, columns?}`, `constants {name?}`, `domains`,
`units {unit?}`, `help`. Function-calling definition: `engcalc.tool_schema()`. Per-calculator JSON schemas:
`python -m engcalc schema`.

A successful `run` returns `ok, id, title, outputs{name: {value, unit, text, description}}, inputs (normalised),
formula, assumptions, citations, confidence, accuracy?, tables_used?, warnings?`. A failed one returns
`ok: false, error{type, message, fix, field}, expected_inputs`.
