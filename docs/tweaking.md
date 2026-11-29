# How to change things

This page covers the parts of Benchwright you are most likely to change: which model plays which role, the parts
catalog, engcalc calculators, checks and gates, the build book, and the shops. Each section names the file to edit
and a command that shows the change took.

Commands are written as `benchwright ...`. From a source checkout without the console script, `python -m benchwright
...` is the same. Commands marked "needs Lemonade" talk to a running Lemonade server; everything else runs offline.

## Config files and profiles

A profile is a TOML file that says which Lemonade model plays each role, and how much memory the models may use.
The shipped ones are in `benchwright/configs/`; the loader is `benchwright/config.py`.

### How a profile is chosen

In this order:

1. `-p NAME` before the command, for example `benchwright -p gpu-8gb doctor`. `design` also takes
   `--profile NAME` after the command. Every other command only takes `-p` before it.
2. The `BENCHWRIGHT_PROFILE` environment variable.
3. The default, `gpu-24gb` (`DEFAULT_PROFILE` in `config.py`).

`NAME` can be:

- a profile name. Benchwright looks for `./configs/NAME.toml` in the directory you run from first, then
  `benchwright/configs/NAME.toml`. Your own file wins over a shipped one with the same name.
- a path to a `.toml` file, for example `-p configs/my-rig.toml`.
- `auto`. Benchwright reads GPU memory from `amd-smi`, then `rocm-smi` (or the vendor tool on other GPUs), and on a Ryzen AI Max
  APU takes 75 % of system RAM. It picks the largest of `gpu-8gb`, `gpu-16gb`, `gpu-24gb`, `gpu-32gb`, `gpu-64gb`,
  `gpu-96gb` whose size is at most the memory found plus 0.5 GB. If nothing fits it takes `gpu-8gb`; if no memory
  could be read it takes `gpu-24gb`. `auto` never picks `gpu-24gb-single`, `strix-halo-128gb` or `tiny`.

An unknown name stops with `no profile 'NAME'; available: ...` and the list of names it found.

### One model for every role

`-m MODEL` before the command (or `BENCHWRIGHT_MODEL`) puts one Lemonade model in the general, helper, coding,
mechanical and pcb roles of whichever profile is chosen, and keeps the profile's vision model, context size and
backend: `benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF design "..."`. `BENCHWRIGHT_VISION_MODEL` replaces the
vision model too. The profile's name gets `+MODEL` appended in traces. Which models fit which machines is in
[Benchwright inside Lemonade](lemonade-app.md#use-a-bigger-or-different-model).

### Every key in a profile

Top level:

| key | default | what it does |
|---|---|---|
| `name` | file name | the profile's name, used in logs, traces and router file names |
| `vram_gb` | 0 | the card size the profile is meant for. Informational; `-p auto` picks by file name, not by this key |
| `memory_budget_gb` | 0 (no limit) | what the models may use. `ask --swap` unloads models to stay under it; `doctor` prints it |
| `max_loaded_models` | 1 | how many models Lemonade should keep loaded. `doctor` warns when Lemonade's own limit is lower; `ask --swap` keeps at most this many |
| `router_name` | `user.Benchwright` | the name the `collection.router` policy is registered under. The LLM-router variant gets `-LLM` appended |
| `tested` | empty | what was measured for this profile. Empty means "picked from published results", which `benchwright profiles` prints |
| `ctx_size` | 16384 | the context window sent with every `/load` (also accepted under `[lemonade]`). Lemonade's own default loads the model's full window, which on a small card spills out of GPU memory. `BENCHWRIGHT_CTX_SIZE` overrides it; 0 leaves it to Lemonade |

`[lemonade]`:

| key | default | what it does |
|---|---|---|
| `base` | `http://localhost:13305` | Lemonade's address, without `/v1` or `/api/v1`. The `LEMONADE_BASE` environment variable overrides it |
| `api_key_env` | `LEMONADE_API_KEY` | the name of the environment variable that holds a bearer token, if your Lemonade needs one |
| `llamacpp_backend` | none | passed on `/load`: `auto`, `rocm`, `vulkan`, `metal`, `cpu` or another backend Lemonade offers. `auto` means: on AMD, `[amd] backend_rocm` where ROCm tools are installed, else `[amd] backend_other`; Metal on macOS; the vendor backend on other GPUs. `BENCHWRIGHT_LLAMACPP_BACKEND` overrides it |

`[amd]` (optional):

| key | what it does |
|---|---|
| `backend_rocm` | backend used under `auto` on AMD when `rocm-smi` or `hipinfo` is found (shipped value `rocm`) |
| `backend_other` | backend used under `auto` on AMD otherwise (shipped value `vulkan`) |
| `npu_helper` | the model the helper role switches to with `design --npu` |
| `npu_helper_gb` | that model's size in GB, for the memory totals. No shipped profile sets it |

`[roles.ROLE]`, one table per role. Roles are `general`, `helper`, `coding`, `mechanical`, `pcb` and `vision`; any
other name is refused with `unknown role`. `general` is required (it is the router's default model). A role you
leave out uses the general model.

| key | required | what it does |
|---|---|---|
| `model` | yes | the Lemonade model name, as Lemonade lists it |
| `size_gb` | no | the model's size, used for the totals in `doctor` and `profiles` and by `ask --swap` |
| `pinned` | no | `router install` loads pinned models with `pinned: true`; `ask --swap` never unloads them |
| `notes` | no | free text for people reading the file |
| `pull` | no | a Hugging Face checkpoint for a model Lemonade does not list (a `user.*` name). `doctor` prints the pull command with it and `doctor --fix` registers and downloads it |
| `license` | no | shown next to the model in `doctor` when `pull` is set |

What each role does in a design run is in [how-it-works.md](how-it-works.md). In short: `general` reads the request
and writes the concept note, `helper` reads the objective weights, `mechanical` writes the claw finger, `pcb`
reviews copper widths, `coding` writes the claw's ArduPilot parameters, `vision` scores renders.

The design pipeline loads each role's model itself with `/load` and lets Lemonade evict the least recently used one
when `max_loaded_models` is reached. It does not read `memory_budget_gb` or `pinned`; those matter for `ask --swap`
and `router install`.

### Environment variables

| variable | read by | effect |
|---|---|---|
| `BENCHWRIGHT_PROFILE` | `config.py` | profile to use when `-p` is not given (a name, a path or `auto`) |
| `LEMONADE_BASE` | `config.py` | overrides `[lemonade] base` |
| `LEMONADE_API_KEY` | `config.py` | the bearer token (or whatever variable `api_key_env` names) |
| `BENCHWRIGHT_LLAMACPP_BACKEND` | `config.py` | overrides `[lemonade] llamacpp_backend` |
| `BENCHWRIGHT_THINK` | `design/llm.py` | `1` or `true` turns model thinking on for every design call (off by default) |
| `BENCHWRIGHT_NO_PRELOAD` | `design/llm.py` | any value: skip the harness's own `/load` before each call and let Lemonade load on demand |
| `BENCHWRIGHT_VISION_PX` | `design/llm.py` | longest side, in pixels, of the render sent to the vision model (default 640; needs Pillow, otherwise the PNG is sent as is) |
| `BENCHWRIGHT_RUNS` | `mcp_server.py` | where the MCP design tools keep runs (default `~/benchwright-runs`) |
| `BENCHWRIGHT_HOME` | `install.py` | the home directory `benchwright install` writes agent configs under (default your home) |
| `BENCHWRIGHT_CACHE`, `BENCHWRIGHT_SEARCH_URL` | `design/catalog.py` | cache folder and search endpoint for `WebSource`, the live-listing part source. No command uses `WebSource` yet |
| `ENGCALC_EXTRA_PACKAGES` | `engcalc/core/registry.py` | comma-separated extra domain packages to load, for example `engcalc.domains._template` |
| `NO_COLOR` | `design/console.py` | any value turns off colour in the live view |

`forge_interfaces/env.py` also reads `FORGE_HOME`, `LOCAL_HARNESS`, `CARRIER_FORGE`, `FREECADCMD`, `OLLAMA_BASE`
and `FORGE_LLM_BASE`; those are for the `cadforge` package and its tests, not for `benchwright design`.

### Make your own profile

Copy the shipped profile closest to your card into a `configs/` folder in the directory you run Benchwright from,
rename it, and edit it. For example `configs/my-rig.toml` for a 12 GB card:

```toml
name = "my-rig"
vram_gb = 12
memory_budget_gb = 11
max_loaded_models = 2
router_name = "user.Benchwright"

[lemonade]
base = "http://localhost:13305"
api_key_env = "LEMONADE_API_KEY"
llamacpp_backend = "auto"

[roles.general]
model = "Qwen3.5-9B-GGUF"
size_gb = 6.88
pinned = true

[roles.helper]
model = "Qwen3.5-4B-GGUF"
size_gb = 3.58
```

Roles left out (`coding`, `mechanical`, `pcb`, `vision` here) use the general model. Then check it:

```
benchwright -p my-rig doctor          # needs Lemonade
benchwright -p my-rig router build -o routers
benchwright -p my-rig router test "draw me a schematic" --local
```

To swap the model for one role, change that role's `model` (and `size_gb`), then run `doctor` again. If the new
model is not in Lemonade's list, either `lemonade pull NAME` yourself or add `pull = "org/repo-GGUF:file.gguf"` to
the role and run `doctor --fix`. Then rebuild the router, since the router's candidates and rules name the models.

If you change a shipped profile in `benchwright/configs/`, regenerate its committed router JSON (a test compares
them):

```
benchwright -p gpu-24gb router build
```

### Commands for profiles and models

```
benchwright profiles                  # the shipped gpu-* and strix profiles, the model per role, and the auto pick
benchwright doctor                    # needs Lemonade: is it up, are the models there, is the router registered
benchwright doctor --fix              # needs Lemonade: also pull every missing model
benchwright router build -o DIR       # write NAME.json (rules) and NAME.llm.json (LLM router) for the profile
benchwright router install            # needs Lemonade: register the rules router (POST /pull), load pinned models
benchwright router install --kind llm # needs Lemonade: register the LLM-router variant instead
benchwright router test "PROMPT"      # needs Lemonade: ask /routing/validate which model the prompt goes to
benchwright router test "PROMPT" --local          # same decision, worked out here without Lemonade
benchwright router test "PROMPT" --local --image  # as if the request carried an image
```

`profiles` lists the eight `gpu-*` and `strix-halo-128gb` profiles by name; it does not show `tiny` or your own
profiles. Use `-p NAME doctor` to see one of those. `router build` without `-o` writes into the repository's
`routers/` folder.

`doctor` exits 1 when a model is missing or Lemonade cannot be reached, and 0 otherwise (a missing router is
printed as `MISS` but does not change the exit code).

The router rules (`benchwright/router.py`): an image goes to `vision`; PCB words go to `pcb`; code words, code
fences or tracebacks go to `coding`; mechanical words go to `mechanical`; everything else goes to `general`. The
word lists are `PCB_KEYWORDS`, `CODE_KEYWORDS` and `MECH_TERMS` in `router.py`. A rule is only added when the
profile has that role. The design pipeline calls each role's model directly; it goes through the router only with
`design --router`. `ask` and `check` use the router by default, so run `router install` first.

## Adding parts to the catalog

The offline parts catalog is `benchwright/design/data/drone_parts.json`. `LocalCatalog` in
`benchwright/design/catalog.py` loads it and adds `"source": "catalog (typical)"` to every record. It does not
check the records: a missing field fails later, as a `KeyError` in the stage that reads it. The tables below list the
fields the code reads, so every new record needs at least those.

Units throughout: mass g, price USD, current A, power W, dimensions mm, kv rpm/V, diameter and pitch in inches,
capacity mAh.

### Families and their fields

`props`, read by `propulsion.py`, `chassis.py`, `verify.py`, `carts.py`, `lookup.py`:

| field | use |
|---|---|
| `id`, `name` | key and the name on the BOM |
| `diameter_in`, `pitch_in` | thrust model, layout, shop matching |
| `blades` | shop matching (a 3-blade listing never matches a 2-blade prop) |
| `ct`, `cp` | thrust and power coefficients for the screen and engcalc |
| `mass_g`, `price` | mass and cost |
| `frame_class_in` | a single number; must appear in a motor's `frame_class_in` list for the pair to be screened |
| `hub_bore_mm` | stored, not read by the pipeline |

`motors`, read by `propulsion.py`, `chassis.py`, `render.py`, `verify.py`, `fasteners.py`, `lookup.py`:

| field | use |
|---|---|
| `id`, `name`, `stator`, `kv` | key, BOM name, shop matching (`stator` and `kv` must appear in a listing title) |
| `cells` | list of battery cell counts the motor runs on |
| `mass_g`, `price` | mass and cost |
| `max_power_w`, `max_current_a`, `eff` | full-throttle limits and efficiency in the screen and the current checks |
| `mount.pattern_mm`, `mount.screw` | motor mount holes in the arm CAD and the fastener plan |
| `shaft_mm` | prop nut and tool size (default 5.0 if missing) |
| `bell_d_mm`, `height_mm` | motor pad size, renders, prop height for the clearance check |
| `frame_class_in` | list of prop classes this motor is screened with |

`batteries`: `id`, `name` (shop matching reads "4S 1500 mAh" from it), `chem` (`lipo` or `liion`; anything else
fails, since the cell voltages and usable fraction are keyed by it in `propulsion.py`), `cells`, `capacity_mah`,
`c_rating`, `mass_g`, `price`, `size_mm` (length, width, height: battery bay and clearance). `connector` is stored
only.

`escs`: `id`, `name`, `per_motor_a`, `cells_max`, `mount_mm` (20.0 or 30.5, or `null` for single ESCs), `mass_g`,
`price`, `size_mm`. `single: true` marks one-ESC-per-arm units, which are used for any rotor count other than 4;
4-in-1 units are used only for quads. `burst_a` is stored only.

`flight_controllers`: `id`, `name`, `mcu` (a GPS request needs `STM32H743`; without GPS the H743 is skipped),
`mount_mm` (20.0 pairs with props of 3.5 in or less, 30.5 with larger), `uarts`, `cells_max`, `mass_g`, `price`,
`size_mm`. `baro` is stored only.

`receivers`, `gps`: only the first record of each list is used. `mass_g`, `price`, `name`, `size_mm`.

`cameras`: picked by id, `cam-fpv-analog` or `cam-hd-digital` (`propulsion.py`). A new camera is used only if you
change those ids in the code. Fields `mass_g`, `price`, `name`, `size_mm`.

`servos` (claw), read by `gripper.py`: `torque_kgcm`, `stall_a`, `hold_a`, `mass_g`, `price`, `size_mm`, `name`
(shop matching reads a model number like MG996R from it). The lightest servo with enough torque wins.

`down_cameras`: `focal_mm`, `sensor_w_mm`, `px` (width, height), `i_a`, `mass_g`, `price`, `size_mm`. The widest
view that still resolves a bottle cap wins.

`rangefinders` and `ubecs`: only the first record is used. Rangefinder: `range_m`, `i_a`, `mass_g`, `price`,
`size_mm`. UBEC: `vout`, `i_max_a`, `vin_max`, `mass_g`, `price`, `size_mm`.

`tubes` (carbon arms): `id`, `od_mm`, `id_mm`, `price_per_m`. `wire`: `awg`, `od_mm`, `g_per_m`, `price_per_m`.
`hardware`: `id`, `name`, `mass_g`, `price`; the code looks hardware up by id (`fasteners.py`), so a new id is only
used where the code names it. `filaments` maps a material name to `engcalc` (a row of engcalc's materials table)
and `price_per_kg`; the frame material a request can ask for is limited to `pa-cf`, `petg` and `asa` by the
requirements schema in `spec.py`.

Any record may carry `asin`. The cart builder uses it to make an Amazon cart line for that part.

How parts are combined (`propulsion.candidates`): every prop, motor, battery, ESC and flight controller is tried
together, and a combination is kept only when the prop class is in the motor's list, the battery's cell count is in
the motor's `cells` and within the ESC's and FC's `cells_max`, the ESC type fits the rotor count, the mount sizes
fit the prop size, and the FC fits the GPS rule above. Each kept combination is screened for thrust-to-weight,
flight time, C-rate, motor and ESC current, size and budget, and the best is rechecked through engcalc.

### Worked example: add a motor

Add a record to the `motors` list in `drone_parts.json`. The numbers below are placeholders in the shape the code
needs; take yours from the motor's own datasheet.

```json
{"id": "mot-4006-620", "name": "4006 620 kv brushless motor", "stator": "4006", "kv": 620, "cells": [6],
 "mass_g": 68.0, "max_power_w": 400, "max_current_a": 18, "eff": 0.85,
 "mount": {"pattern_mm": 25.0, "screw": "M3"}, "shaft_mm": 5.0, "bell_d_mm": 46.0, "height_mm": 22,
 "price": 34, "frame_class_in": [13]}
```

`frame_class_in: [13]` pairs it with the 13 in prop, and `cells: [6]` with the 6S packs. Check the catalog reads it:

```
python -c "from benchwright.design.catalog import LocalCatalog; print([m['id'] for m in LocalCatalog().parts('motors')])"
```

Then run a design that should use it, without a model:

```
benchwright design "a drone that carries a 300 g camera for 20 minutes with GPS under 450 dollars" --offline --no-optimise --no-manual --json -o /tmp/bw-motor
```

When we tried exactly this record, the propulsion screen went from 64 to 76 combinations (the `screen` line in
`/tmp/bw-motor/events.jsonl`), the design picked `mot-4006-620`, and the run met the $450 budget it had missed
before. The motor chosen for each run is in `design.json` under `parts.motor`, and the runners-up are in
`numbers.screen_top`.

A prop is added the same way in `props`; give it a `frame_class_in` that at least one motor lists.

If a request now stops with `no compatible parts in the catalog for this request`, no combination passed the
compatibility rules above: usually a cell count, prop class or mount size that nothing else in the catalog shares.

## Adding a new kind of project

Benchwright is a general hardware project builder. Any request that is not a drone or an RC car takes the general
path (`benchwright/design/general/`; see [The general path](general-path.md)): the same five stages for every project,
with block types, an archetype file, a sourced parts catalog and a learned formula table you extend with data rather
than code. That is the place to add most new kinds of project: a part, an archetype or a block (the general-path page
says how). Drones (the first worked example) and bought ground vehicles (`benchwright/design/ground/`; see
[Ground vehicles](ground-vehicles.md)) keep their own dedicated paths. A new dedicated path, for a type that needs
more than the blocks give, plugs in the same way: `pipeline.run` hands any request that `ground.is_ground` recognises
to `ground/pipeline.py`, which has its own spec, checks, CAD, build book and package writer and reuses the ledger,
`Design`, the trace writer and engcalc.

What is drone-specific:

- `spec.py`: the `DesignSpec` fields (rotors, flight time, props, cells, FPV camera, frame material), the JSON schema
  and system prompt the planner model fills, and the rule parser `parse_rules`.
- `requirements.py`: the requirement list (`EVIDENCE`, `LABEL`, `REQ_ID`) and how each one is measured
  (`measure`), for example flight time and payload at a thrust-to-weight ratio.
- `pipeline.py`: `concept` names airframes by rotor count, and `build` runs propulsion, layout, board, ESC, chassis,
  harness and verify in a loop that sizes again when the bill of materials is heavier than the parts were sized
  for, or over the budget once the board, frame and wiring are priced. When the bill comes out lighter, the parts
  are kept and their numbers refreshed at the real weight (`propulsion.rerate`).
- `propulsion.py`, `chassis.py`, `gripper.py`, `harness.py`, `board.py`, `esc.py`, `verify.py`, `firmware.py`
  (ArduPilot or Betaflight), `optimise.py` (variants), `render.py` and `manual.py` (step constants such as
  `STEP_ARMS` and `STEP_PROPS`), `workshop.py` (skill pages), and the parts families in `drone_parts.json`.

What is not drone-specific and can be reused as is:

- `ledger.py` (every engcalc call, recorded), `state.py` (`Design`, `Check`, `BomLine`), `llm.py` (live, offline
  and replay model access), `specialists.py`'s `_gate` and the trace writer `trace.py`, `cadsandbox.py`,
  `console.py` (the live view), `report.py`'s and `carts.py`'s use of the BOM, and engcalc itself.
- `benchwright/pcb/` (netlist IR, KiCad reader and writer, checks) and `fab.py` (Gerbers and JLCPCB files).
- `sourcing.py` (build or buy per subsystem, the print-service quote list) and `package.py` (the organized folder
  and zip every run ends with).

The seams a new type would need, as the code stands:

1. A spec: a dataclass like `DesignSpec`, a schema and prompt for the planner, a rule parser, and a
   `build_spec(text, llm)` that checks every model number against the request the way `spec.build_spec` does.
2. Requirements: entries in `requirements.py` for what the new type's requests state, with a `measure` branch
   for each.
3. A `build(design, cat, ledger, out)` for the type that fills `design.parts`, `design.numbers`, `design.layout`,
   `design.chassis`, `design.bom` and `design.checks`, using `ledger.calc` for every number.
4. A dispatch at the top of `pipeline.run`, the way the ground path is dispatched, since below that it calls
   `build_spec`, `concept` and `build` directly. `optimise.optimise` and `manual.write_manual` also assume drone fields, so either skip them
   (`--no-optimise`, `--no-manual`) or give the type its own.
5. A parts file in `design/data/` and the catalog families it needs.

## Adding a calculator to engcalc

engcalc is in `engcalc/`. Its own contract is `engcalc/CONTRIBUTING.md`, and `engcalc/engcalc/domains/_template/`
is a complete working example. The short version:

1. Pick a domain under `engcalc/engcalc/domains/` (list them with `python -m engcalc domains`), or make a new one
   by copying `_template/` to `engcalc/engcalc/domains/<new_domain>/`. A domain is a package with:

   ```
   <domain>/
       __init__.py        DOMAIN_INFO = {"title": ..., "description": ...}
       <topic>.py         calculators, any number of modules
       tables/<name>.json lookup tables, id "<domain>.<name>"
   ```

   Every package whose name does not start with `_` is imported, and every `Calculator` at module level is
   registered. There is no list to edit.

2. Write the calculator with the `@calculator` decorator from `engcalc.core` (defined in
   `engcalc/engcalc/core/calculator.py`): `id`, `title`, `description`, `inputs` (each `Input(name, unit,
   description, ...)` with bounds such as `gt=0`, `max=`, `range_note=`, `fix=`), `outputs`, `formula`,
   `assumptions`, `citations`, `confidence` (`high`, `medium`, `low`, `unverified`) and `golden` tests. The function
   gets each input as a float in its declared unit and returns a dict of outputs in their declared units.

3. Declare citations with `cite(source, locator)`. The source names the work and has a year or a URL; the locator
   points inside it:

   ```python
   INCROPERA7 = ("F. P. Incropera, D. P. DeWitt, T. L. Bergman, A. S. Lavine, Fundamentals of Heat and Mass "
                 "Transfer, 7th ed., John Wiley & Sons (2011)")
   FOURIER = cite(INCROPERA7, "Sec. 1.2.1, Eqs. 1.1-1.2; Sec. 3.1.1, Eqs. 3.4 and 3.6")
   ```

   Pass them as `citations=[FOURIER]`. A formula line from a different source can carry its own:
   `formula=[("I = k dT^0.44 A^0.725", IPC2221), ...]`. Table rows carry `source` (a key of the table's
   `sources`) and `locator`.

4. Add at least two value goldens per calculator, from a published worked example (`kind="published"`), a standard
   (`kind="standard"`) or arithmetic shown in full (`kind="hand"`, `source` must contain `=`). Error goldens
   (`raises="RangeError"`) are welcome but do not count toward the two. Never paste the code's own output as a
   golden.

5. Run the checks (from any directory once Benchwright is installed; the unittest line runs from `engcalc/`):

   ```
   python -m engcalc test                                   # contract, every golden, every table check
   python -m engcalc search "heat through a wall"           # your calculator should come up as a strong match
   python -m engcalc run thermal.plane_wall_conduction k="1.7 W/(m*K)" area="0.6 m^2" thickness="0.15 m" delta_t="250 K"
   cd engcalc && python -m unittest discover -s tests -t .
   ```

   `python -m engcalc test` must end with `RESULT: OK`. To try the template domain itself, which is not loaded by
   default:

   ```
   ENGCALC_EXTRA_PACKAGES=engcalc.domains._template python -m engcalc run template.plane_wall_conduction k="1.7 W/(m*K)" area="0.6 m^2" thickness="0.15 m" delta_t="250 K"
   ```

engcalc stays standard library only and ASCII only; `tests/test_repo_rules.py` fails on anything else.

To use a new calculator in a design, call it through the ledger so it is recorded in `calculations.md`:

```python
r = ledger.calc("thermal.plane_wall_conduction", {"k": "1.7 W/(m*K)", "area": "0.6 m^2",
                                                  "thickness": "0.15 m", "delta_t": "250 K"})
q_watts = r["q"]              # values come back in the calculator's declared units
```

A refused input raises `CalcFailed` with engcalc's message and its fix.

## Adding a check or gate

### A check (`verify.py` and the other stages)

A check is one call to `design.check` (`benchwright/design/state.py`):

```python
design.check(id, ok, message, stage, severity="error", value=None, limit=None)
```

Calling it again with the same `id` replaces the earlier result. A passing check is stored as `info`. A failing
`error` check counts in `design.failed`, which makes `benchwright design` exit 2 and keeps a variant from being
chosen; a failing `warn` check is reported but does not fail the run. `value` and `limit` go into the report.

The stage-8 checks live in `benchwright/design/verify.py` as plain functions (`mass_check`, `clearance`,
`printability`) with their limits as module constants (`MASS_TOL`, `PROP_GAP`, `MIN_WALL`, `BED_MARGIN`,
`MAX_LOOPS`). Change a limit by changing the constant. To add a check, write a function and call it from
`pipeline.build` next to the others (after `V.clearance(design)`):

```python
MAX_AUW_G = 2000.0       # g; say in a comment where the limit comes from

def weight_limit(design: Design) -> None:
    m = design.mass_g()
    design.check("MASS-LIMIT", m <= MAX_AUW_G, f"all-up weight {m:.0f} g (limit {MAX_AUW_G:g} g)", "verify",
                 value=m, limit=MAX_AUW_G)
```

Get every number in a check from `ledger.calc` or from values the design already holds, never from arithmetic on
assumed constants without saying so in the message.

### A gate (`specialists.py`)

A gate is the rule check on one model answer. The pattern, as in `model_jaw`, `board_review` and
`firmware_params`:

1. Return the rule result at once when there is no model (`CTX.get("llm") is None`).
2. Ask with `llm.ask_json(role, SYSTEM, user, SCHEMA, name="job_name")`. `name` labels the call in
   `model_trace.md` and keys it in `cassette.jsonl`, so keep it stable.
3. Build `checks`, a list of `(check name, ok, detail)` tuples, comparing the answer with engcalc or the rules.
4. `used = "model" if checks and all(c[1] for c in checks) else "rules"`.
5. Call `_gate(name, role, checks, used, sent, note)`. That emits the `gate` event that the trace and the bake-off
   read.
6. Return the model's answer if `used == "model"`, else the rule result. Cache it in `_CACHE` so the optimiser's
   variants reuse one answer.

A short example of a new job:

```python
def model_margin(design, rule_value: float) -> float:
    llm = CTX.get("llm")
    if llm is None:
        return rule_value
    sent = json.dumps({"value": rule_value})
    ans = llm.ask_json("general", "Reply with JSON {\"margin\": number}.", sent,
                       {"type": "object", "properties": {"margin": {"type": "number"}},
                        "required": ["margin"], "additionalProperties": False}, name="margin")
    m = (ans or {}).get("margin") if isinstance(ans, dict) else None
    checks = [("answer", isinstance(m, (int, float)), f"{m!r}"),
              ("in range", isinstance(m, (int, float)) and 0 <= m <= 1, "0 to 1")]
    used = "model" if all(c[1] for c in checks) else "rules"
    _gate("margin", "general", checks, used, sent, "model margin used" if used == "model" else "rule margin used")
    return float(m) if used == "model" else rule_value
```

A model call with no gate event should get a line in `CHECKED_BY` in `benchwright/design/trace.py`, so the trace
says how it was checked.

### Testing it

Tests are in `tests/`. `tests/fake_specialists.py` is a stand-in model: `FakeSpecialists.ask_json` answers by
`name` with right, wrong or unsafe answers. Add a branch there for a new job's `name`. Then follow
`tests/test_specialists.py`: run the pipeline offline into `tmp_path` with the fake model and read the gate events.

```python
@pytest.mark.slow
def test_wrong_margin_falls_back(tmp_path):
    from benchwright.design import pipeline as PL
    d, led, _ = PL.run(REQ, tmp_path, llm=FakeSpecialists(), optimise=False, manual=False)
    gates = {e["name"]: e for e in led.events if e["kind"] == "gate"}
    assert gates["margin"]["used"] == "rules"
```

Mark anything that runs the pipeline (and so CadQuery) with `@pytest.mark.slow`. A check that needs no CAD can be
tested on its own, the way `tests/test_requirements_carts.py` tests `build_spec` and the scope guard.

## Build book style

The build book is drawn with matplotlib in `benchwright/design/manual.py`; the line drawings on the skill pages are
in `benchwright/design/skillart.py`. Run a design (`--offline` is enough) to see a change: the PDF is
`manual/build_book.pdf`, with `manual/page_NN.png` and `manual/index.html` beside it.

| what | where |
|---|---|
| page colours: text, accent, paper, callout box | `INK`, `ACCENT`, `PAPER`, `CALLOUT` at the top of `manual.py` |
| part colours | `BOOK_PALETTE` in `manual.py`. Each new part in a step gets the next colour not yet used in that step. Keep greys and blacks out, so a beginner can point at "the teal one" |
| wire colours | fixed to the insulation colour: `WIRE` in `render.py` (red and black for polarity) |
| render colours (frame, TPU, canopy, motor) | `PALETTE` in `render.py` |
| good, bad, warning marks | `GOOD`, `BAD`, `WARN` in `manual.py` |
| skill drawing colours | `INK`, `COPPER`, `TIN`, `PCB`, `GOLD`, `HOT`, `RED`, `BLACK`, `BLUE`, `GREEN`, `STEEL`, `YELLOW` at the top of `skillart.py` |
| page size | `W, H = 11.69, 8.27` (A4 landscape, inches) in `write_manual`. `_zoom_inset` also uses 11.69 and 8.27 to keep its bubbles square, so change both |
| PNG resolution | `dpi=110` in `finish()` inside `write_manual` |
| fonts | none set: matplotlib's default sans-serif (DejaVu Sans unless your matplotlib config says otherwise). Sizes are set per call, for example 34 and 17 in `_badge`, 11 and 8 in `_callout`, 8.8 for step text. To change the family everywhere, set `matplotlib.rcParams["font.family"]` at the start of `write_manual` |
| step order and titles | the `STEP_*` constants in `render.py` and `STEP_TITLES` in `manual.py` |
| what each step's callout lists | `_step_parts` in `manual.py` (at most 11 rows, then "+ n more") |
| each step's text | `_step_text` in `manual.py`, wrapped at 52 characters |
| step page layout | the step-page block in `write_manual`: step badge top left, callout and text in the left column, two 3D views ("Place" with the new parts lifted, "Done"), and close-ups of fasteners (`ZOOM_KINDS`, `_zoom_groups`) along the bottom |
| page order | cover; carts (when the run has them); what you need; tools; wire cut list; wiring diagram and connection table; then each step, with each skill page just before the first step that needs it and the meter page before the battery step; last, "Before the first flight" |

Skill pages: each one is a `Skill(id, title, intro, frames, tools, steps)` made in `skills()` in
`benchwright/design/workshop.py`. `frames` is a list of `{"caption", "draw", "mark", "safety"}`: `draw` names a
function in `skillart.py`, `mark` is `None`, `"good"` or `"bad"`, and `safety` adds a yellow warning box. `steps` is
the set of `STEP_*` values the skill is for; the page is printed before the first of them. Shipped skills: strip,
solder, xt60, shrink, meter, screws, insert, servo, props, power (some only when the build needs them).

To add a drawing, write `def my_frame(ax, c):` in `skillart.py`. Every public function there is registered in
`DRAW` by name, except the helper drawings listed in the `DRAW` line. It draws in a 10 x 6 box, and `c` carries the
build's own numbers (wire gauges, strip lengths, heat-shrink sizes, motor layout, hex sizes, prop wrench, pinion
teeth; see `_skill_ctx` in `manual.py`). The skill page lays frames out three per row up to six, then four per row.

`benchwright design ... --no-manual` skips the build book entirely.

## Cart vendors and lookups

Two modules talk to shops, and both only read public pages. Neither signs in, adds to a signed-in cart, or pays.

### Carts (`benchwright/design/carts.py`)

One cart per shop for a finished run. Run it with the design, or afterwards on a run's `design.json`:

```
benchwright design "..." --carts                              # needs the web
benchwright carts fetch --design RUN/design.json -o OUT       # needs the web
benchwright carts fetch --design RUN/design.json -o OUT --offline
benchwright carts show OUT/carts.json
```

`--offline` plans without the web: no shop is searched, no link is made, and `carts.md` says so.

How a shop is defined: each kind of shop is a plugin class with a `kind`, a `name`, and three methods.

- `search(ref, part, line)` returns offers: `{shop, kind, title, price, url, available, ...}`.
- `cart(picks)` returns `{"url": ...}`, the cart link.
- `test(cart, picks)` returns `(ok, message)`.

The shipped plugins:

- `Shopify(name, base)` for the shops in the `SHOPIFY` list (RaceDayQuads, Pyrodrone, NewBeeDrone, RotorRiot).
  Search uses the shop's `/search/suggest.json`, then reads the product's `.js` for the first in-stock variant.
  The cart link is `BASE/cart/VARIANT:QTY,...`.
- `Amazon` for parts whose catalog record has an `asin`. The cart link is Amazon's `/gp/aws/cart/add.html`.
- LCSC, JLCPCB, Mouser and DigiKey are files, not links: `cart_lcsc.csv` for LCSC's BOM upload (only parts whose
  record in `data/lcsc_parts.json` has `verified: true`), the Gerber zip for JLCPCB, and `bom_mouser.csv` and
  `bom_digikey.csv` as second sources.
- Anything no shop matched goes to "Search links", with Amazon and AliExpress search URLs.

How cart links are tested (`Shopify.test`): every chosen variant is read again (still in stock, same price), then the
cart link is opened as a first-time visitor with a cookie jar, and the shop's own `/cart.js` must hold exactly the
right variants and quantities. Redirects are followed only while they stay on the shop's own host (the `Stay`
handler compares the redirect's host with the shop's), so the test never follows a hand-off to a wallet or sign-in
page on another site. `Amazon.test` only checks that the link opens.

How a shop is chosen per line (`choose`): the cheapest in-stock offer first, then small orders are folded into
shops already used whenever one more order's shipping estimate and hassle (`SHIP_EST` and `ORDER_PENALTY`) cost
more than the price difference. An offer is dropped when its cost is outside `PRICE_BAND` (0.35 to 3 times the
catalog's typical price), since it is then probably a different part.

Matching is strict on purpose: `fits` and `lookup.title_fits` require the listing title to name the same size,
pitch, blade count, stator, kV or capacity. `pack_size` reads "2CW+2CCW", "10pcs" and similar so quantities are
right.

To add a Shopify shop, add `("Name", "https://shop.example")` to `SHOPIFY` in `carts.py` (and to `SHOPS` in
`lookup.py` for price lookups). To add another kind of shop, write a class with the three methods, add it to the
`plugins` list in `fetch`, add its `kind` branch where `fetch` builds each shop's entry, and give it an order in the
`order` dict. Test the planning parts without the web, the way `tests/test_requirements_carts.py` tests
`pack_size`, `fits`, `choose` and an offline `fetch`.

### Lookups (`benchwright/design/lookup.py`)

```
benchwright lookup fetch --design RUN/design.json -o lookup.json   # needs the web
benchwright lookup apply lookup.json
```

`fetch` checks every board part in `data/lcsc_parts.json` against JLCPCB's own part search (marking it verified
only when JLCPCB returns that number in stock, or a part found by search whose listing shows the ratings the design
needs), and prices the run's prop, motor, battery, ESC and FC at the shops in `SHOPS`. `apply` writes the results
into `data/lcsc_parts.json` and `data/shop_prices.json` in the installed package. `shop_prices.json` is a record of
what the shops listed and when; the design pipeline does not read it, and the catalog's own prices stay as they are.

## The vision role and the NPU flag

The vision role is used in two places:

- In a design run, the optimiser sends each variant's render (`look.png`, shrunk to `BENCHWRIGHT_VISION_PX`) to
  the vision role's model and asks for a looks score from 0 to 10 with a reason. The gate only checks that shape.
  The score feeds the looks weight when variants are ranked. Offline, or when the answer fails, `looks_rule` in
  `optimise.py` scores the render by stated rules (canopy, compact motor circle, tube arms, material, balance).
- `benchwright check IMAGE` (needs Lemonade and the router) sends the drawing to the router name, so the router's
  image rule picks the vision model. The model only reads dimensions, material and load; engcalc does the check.

`--npu` exists only on `design`. It calls `with_npu_helper` in `config.py`, which replaces the helper role with the
profile's `[amd] npu_helper` model (shipped value `Qwen3-4B-Instruct-2507-NPU`, which Lemonade runs on a Ryzen AI
NPU under Windows). Profiles without `npu_helper` (`gpu-24gb-single`, `tiny`) are left unchanged. The helper role is
the one that reads the objective weights. `doctor` checks the profile as written, without the NPU swap, so pull the
NPU model yourself. Lemonade runs NPU models through its FastFlowLM backend
(`lemonade backends install flm:npu`). Check the NPU model names your Lemonade offers
and put the right one in your profile's `npu_helper`.

```
benchwright design "..." --profile strix-halo-128gb --npu    # needs Lemonade with the NPU model
```
