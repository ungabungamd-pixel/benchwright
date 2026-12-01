# How to change things

This page covers the parts of Benchwright you are most likely to change: which model plays which role, the
functions a build is made of (blocks and their rules), what a bought part must be, engcalc calculators, checks, the
build book, and the shops. Each section names the file to edit and a command that shows the change took.

Most of what a design does is data. A request is described by its functions, not its name: blocks in
`benchwright/design/general/blocks.py`, what each function implies in `benchwright/rules/functions.json`, what each
bought part's listing must be in `benchwright/rules/roles.json`, and the lift and firmware rules in
`benchwright/rules/lift.json`, `firmware.json` and `fc_config.json`. See [The design path](general-path.md) for how
they fit together.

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
| `ctx_size` | 16384 | the context window sent with every `/load` (also accepted under `[lemonade]`). It is sized so the model and its cache fit in the profile's GPU memory. `BENCHWRIGHT_CTX_SIZE` overrides it; 0 leaves it to Lemonade |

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

What each role does in a design run is in [how-it-works.md](how-it-works.md). In short: `general` reads the
request, names the sub-assemblies and their parts, and proposes each block's tool arguments; `mechanical` picks the
enclosure layout; `vision` scores the renders. `ask` and `check` reach the `pcb`, `coding`, `mechanical` and `vision`
models through the router. `helper` is a small second model a profile can keep loaded; `--npu` moves it to the NPU.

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
| `BENCHWRIGHT_SHOPS` | `design/general/pipeline.py` | where the part picker looks: `shop`, `amazon` or both (default `shop,amazon`; `design --shops` sets it) |
| `BENCHWRIGHT_CACHE` | `picker/cache.py`, `picker/amazon.py` | folder for the shared listing cache and the Amazon browser profile (default `~/.cache/benchwright`) |
| `BENCHWRIGHT_AMAZON_PACE` | `picker/amazon.py` | seconds between Amazon pages (default 3.0) |
| `MOUSER_API_KEY` | `design/general/shop.py` | adds Mouser's search to the one-time catalog lookups |
| `BENCHWRIGHT_MCP_ALL` | `mcp_server.py` | `1` shows every MCP tool from the start instead of after the first design |
| `ENGCALC_EXTRA_PACKAGES` | `engcalc/engcalc/core/registry.py` | comma-separated extra domain packages to load, for example `engcalc.domains._template` |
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

## Adding to the design

Five things can be added without touching the pipeline: a function rule, a block, a part role, a requirement set
and a catalog part. Each is data or one function, and a request picks it up by its words, never by a project name.
`tests/test_one_path.py` fails if code routes a request by what the thing is called.

### A function rule

What a function implies is data in `benchwright/rules/functions.json`, under `implies`. Each rule fires on the blocks
already in the build and adds a block, a structure shape or a setting. The rules run until nothing changes, so one
rule's addition can fire the next.

| key | meaning |
|---|---|
| `when` | blocks that must all be in the build (`[]`: any build) |
| `words` | optional regex the request must match |
| `flags`, `flags_absent` | feature flags the request must have, or must not have (`wall`, `outdoor`, `wifi`, `app` ...) |
| `measures` | `["temperature"]`: only when a sensor in the build measures it |
| `add` | the block to add, if the build lacks it |
| `shape` | the shape the build's structure takes (`y_fork`, `camera_tower`, `rail_ends`, `radiation_shield`, `scale_platform`, `wall_bracket`, `hopper`, `chassis_plate`) |
| `params`, `params_on` | settings for the added block, or for the block named in `params_on` |
| `required` | `false` makes the addition optional (default `true`) |
| `why` | the reason, shown in the report next to the sub-assembly |

Example: a camera that works in the dark gets its own light.

```json
{"when": ["imaging"], "words": "\\b(?:night|dark|low light)\\b", "add": "illumination",
 "why": "a camera that works in the dark needs its own light"}
```

Check the breakdown without running a design:

```
python -c "from benchwright.design.general.spec import build_spec; from benchwright.design.general.breakdown import rule_breakdown; s, _ = build_spec('a camera that watches the yard at night', None); print([(i['block'], i['origin']) for i in rule_breakdown(s)])"
```

The MCP tool `design_spec` returns the same list. `shape_words` in the same file maps words that describe a
structure by its form ("hook", "stand", "tower") to a shape. Write each rule in terms of the function, so every
project with that function gets it.

### A block

A block is one function a build can have. It takes up to three edits:

1. **The definition** in `BLOCKS` in `benchwright/design/general/blocks.py`: `title`, `does` (one sentence), `parts`
   (each part role and what it does) and `trigger` (a regex of request words that call for it, or `None` when only
   rules add it). A block for the thing itself also gets `head`, a regex matched only against the head noun of the
   request's title, the way `lift` matches drone, quadcopter and UAV. Add it to `CONTROL_NEEDED` if it needs a
   controller and power.
2. **The sizer** in `benchwright/design/general/select.py`: a function `size_<block>(ctx, sub)` added to `SIZERS`.
   It reads the request with `ctx.spec.value(...)`, takes any value the request does not give from
   `ctx.assume(key, default, unit, why)` (listed in the report as an assumption), runs every number through
   `ctx.calc(calculator_id, inputs)`, adds parts with `add_part` (catalog) or `add_pick(ctx, sub, ctx.buy(sub, rs))`
   (part picker), and records the result with `ctx.design.check(...)`. A block whose tool arguments the planner may
   fill also gets an entry in `PARAMS` in `params.py` (unit, bounds, default, meaning).
3. **The geometry**, only if it needs a printed shape: a generator in `benchwright/design/general/housing.py` and a
   branch for its shape name in `build`.

The block is then in the planner's schema (the breakdown's `block` enum is `sorted(BLOCKS)`), in the rule breakdown
whenever its trigger words appear, and in the report's traceability table as a `FUNC-...` row.

### Part roles and requirement sets

A bought part the picker chooses starts as a requirement set (`ReqSet` in `benchwright/picker/model.py`), built in
a sizer from the calculators' results:

```python
from benchwright.picker import Req, ReqSet

rs = ReqSet("radio receiver", "ELRS 2.4GHz receiver",
            [Req("protocol", "has_any", ["elrs", "crsf"], "", "a serial (CRSF) link the flight controller reads",
                 "listing"),
             Req("mass_g", ">=", 0.1, "g", "its mass goes into the all-up mass", "mass loop", must=False)],
            qty=1, does="receives the pilot's stick commands")
add_pick(ctx, sub, ctx.buy(sub, rs))
```

- `role`: the part's role, also the key into `rules/roles.json`.
- `query`: the search words; `alt_queries` are tried as well.
- Each `Req`: a spec key the extractor reads (`benchwright/picker/extract.py`), an operator (`>=`, `<=`,
  `between`, `==`, `in`, `has_any`, `has_all`, `has_none`), a value, a unit, why the build needs it (shown in
  `parts.md`) and where the number came from (a calculator id or a rule). `must=False` makes it preferred, not
  required.
- `extra`, the optional second argument to `ctx.buy`, is a function run on each candidate's stated values; it adds
  computed proof rows, the way the lift block checks each motor's thrust and current with
  `power_motors.motor_propeller_operating_point`.
- `add_pick(..., to_run=True)` lists the part under "To run it" in `parts.md` (a transmitter, a charger), apart
  from the cost to build.

A spec the listing does not state fails. To read a new spec, add its key and the patterns that read it to
`extract.py`, with a case in `tests/test_picker.py`.

`benchwright/rules/roles.json` says, per role, which product words the listing's title must name (`is`, any one) and
must not name (`not`). They are added to every requirement set for that role, so a search for a charger cannot
return a charger adapter:

```json
"battery charger": {"is": ["charger"], "not": ["adapter", "cable", "board"]}
```

`benchwright/rules/compat.json` says which bought parts must fit each other. Each rule names two roles (a regular
expression), the spec each listing states, and how they relate:

```json
{"id": "battery-lead", "what": "the battery plugs into the speed controller's power lead",
 "a": {"roles": "^flight battery$", "key": "connector"}, "b": {"roles": "^speed controller$", "key": "connector"},
 "op": "share", "repick": ["a", "b"], "adapter": true}
```

`share` needs a value in common, `le` a's value at most b's, `ge` at least b's, and `within` a's value inside b's range
(b's key is then two specs, low and high). Two parts that do not fit are bought again in the `repick` order, with the
other part's value as one more requirement; `adapter` allows an adapter between two plugs as the last fix.
`tests/test_compat.py` covers a re-pick, an adapter and an unstated plug.

`tests/test_picker.py` runs the picker on stub sources, offline: requirement checks, unstated specs, the
deterministic choice, replay from the run log, and proof from another listing of the same product.

### The lift rules

`benchwright/rules/lift.json` holds every value the lift block uses that is not a calculator result, each with where
it comes from: the rotor count, the minimum thrust-to-weight, the propeller classes and pack voltages tried, the
usable share of the pack, the tip gap, the speed controller efficiency, the avionics power and the hardware
allowance. Values marked "assumed" are listed in the report. `firmware.json` lists what each flight-controller
firmware can do, from its own documentation, and which to prefer; `fc_config.json` lists each firmware's settings,
keyed by what the build has. Values in `{braces}` come from the design.

### A catalog part

The catalog sizers (axes, sensors, controllers, power, fasteners) read `benchwright/design/data/general_parts.json`
plus `general_parts_additions.json`. Add a part to `add` in the additions file, with the page its price and every
value came from, and `null` for anything no page gives; correct an existing part with a `patch` entry. Check it
loads:

```
python -c "from benchwright.design.general import catalog as K; print([p['id'] for p in K.family('sensor')])"
```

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

engcalc stays standard library only and ASCII only; `engcalc/tests/test_repo_rules.py` fails on anything else.

To use a new calculator in a design, call it through the ledger so it is recorded in `calculations.md`:

```python
r = ledger.calc("thermal.plane_wall_conduction", {"k": "1.7 W/(m*K)", "area": "0.6 m^2",
                                                  "thickness": "0.15 m", "delta_t": "250 K"})
q_watts = r["q"]              # values come back in the calculator's declared units
```

A refused input raises `CalcFailed` with engcalc's message and its fix.

## Adding a check

A check is one call to `design.check` (`benchwright/design/state.py`):

```python
design.check(id, ok, message, stage, severity="error", value=None, limit=None)
```

Calling it again with the same `id` replaces the earlier result. A passing check is stored as `info`. A failing
`error` check counts in `design.failed`, which makes `benchwright design` exit 2; a failing `warn` check is reported
but does not fail the run. `value` and `limit` go into the report. A stated requirement the design misses makes the
run exit 4 and writes `requirements_not_met.md`.

Checks live where their numbers are made: a sizer in `select.py` checks its own sizing (`SEL-...`, through
`ctx.design.check`), `housing.py` checks printed structure (`STRUCT-...`), and `benchwright/design/general/review.py`
checks the finished CAD (`REV-...`: bed fit, valid solids, wall thickness, interference), with its limits as module
constants such as `MIN_WALL`. To add a review check, add it to `check(ctx, info, subs)` in `review.py`:

```python
MAX_PART_MASS_G = 500.0       # g; say in a comment where the limit comes from

for p in info["parts"]:
    ctx.design.check(f"REV-MASS-{p['name'].upper()}", p["mass_g"] <= MAX_PART_MASS_G,
                     f"{p['title']}: {p['mass_g']:.0f} g printed (limit {MAX_PART_MASS_G:g} g)", "review",
                     value=p["mass_g"], limit=MAX_PART_MASS_G)
```

Get every number in a check from `ctx.calc` or from values the design already holds.

### A model call and its gate

Every model call is `llm.ask_json(role, SYSTEM, user, SCHEMA, name="job_name")` with a strict JSON schema, and the
code that asks checks the answer before using it, with the rule result as the fallback. `name` labels the call in
`model_trace.md` and keys it in `cassette.jsonl`, so keep it stable. Add a line for it to `CHECKED_BY` in
`benchwright/design/trace.py`, so the trace says how it was checked. `choose_layout` in `housing.py` is a short
example: each field the model gives is kept only when it passes the rules, and each refusal is logged as a note.

A model never supplies a number to a tool. Numbers go through `gate` in `params.py`, which keeps one only when the
request states it with a unit of the same kind.

### Testing it

Tests are in `tests/`. A stand-in model is a class with a `mode` attribute and an `ask_json(role, system, user,
schema, *, name, images=None)` method that answers by `name`; `tests/test_no_model_numbers.py` has one that answers
every call with invented numbers. Run the pipeline into a temporary folder with it and read `design.checks` or the
ledger's events:

```python
from benchwright.design import pipeline
design, ledger, _ = pipeline.run("a slingshot", tmp_path, llm=MyModel())
assert not design.failed
```

Skip anything that runs the pipeline when CadQuery is missing, as `tests/test_general.py` does.
`tests/test_examples_replay.py` replays every example from its recordings; run it after a change that should not
move any example's design:

```
BENCHWRIGHT_EXAMPLES=all python -m pytest -q tests/test_examples_replay.py
```

## Build book style

The build book and the project report are PDFs drawn with matplotlib by `Doc` in `benchwright/design/doc.py`. The
build book's pages and steps are written in `benchwright/design/general/outputs.py`. Run a design (`--offline` is
enough) to see a change: the PDF is `manual/build_book.pdf`, with each step's picture beside it.

| what | where |
|---|---|
| page colours: text, muted text, accent, good, bad, warning | `INK`, `MUTED`, `ACCENT`, `GOOD`, `BAD`, `WARN` at the top of `doc.py` |
| page size | `W_IN, H_IN = 8.27, 11.69` (A4 portrait, inches) in `doc.py` |
| fonts and sizes | none set: matplotlib's default sans-serif. Sizes are set per call; `text` defaults to 9.5 |
| headings, bullets, tables, pictures | the `h1`, `h2`, `bullet`, `table` and `image` methods of `Doc` |
| step order, titles and what each step needs | `steps(design, subs, info, pp)` in `outputs.py`: one dict per step with `title`, `need`, `text` and the scene or render it shows |
| page order | `build_book` in `outputs.py`: cover with the iso render, everything in the box, then one page per step |
| step pictures | `draw` in `benchwright/design/render.py`: new parts in colour, parts already built in grey |
| render and wire colours | `PALETTE` and `WIRE` in `render.py` |

## Shops and the part picker

The part picker only reads public pages. It never signs in, adds to a signed-in cart, or pays.

- **Sources** are classes in `benchwright/picker/` with a `name` and a `search(query)` that returns listings, plus an
  optional `item(item_id)` that reads one product page: `ShopCatalog` in `shopcat.py` (Shop's catalog across Shopify
  stores) and `Amazon` in `amazon.py` (public pages in a browser, with a person clearing any robot check).
  `make_picker` in `benchwright/design/general/pipeline.py` chooses them from `BENCHWRIGHT_SHOPS`. To add a source,
  write a class with the same shape and add it there.
- **Reading specs** is `extract.py`: each spec key, the patterns that read it from a title or a field, and its unit.
- **The cache** is `cache.py`: each run's `lookups.jsonl` (what a replay answers from) and the shared cache, which
  keeps a page for 24 hours.
- **The choice** is `Picker.pick` in `pick.py`: passes every requirement, in stock, lowest total for whole packs,
  most proved, then shop and URL.

The one-time catalog lookups for parts the catalog sizers need (`benchwright/design/general/shop.py`) search
Adafruit, Pololu, the US-dollar Shopify shops in `SHOPIFY_USD` and, with `MOUSER_API_KEY`, Mouser. Add a Shopify
shop to `SHOPIFY_USD`.

## The vision role and the NPU flag

The vision role is used in two places:

- In a design run, the review stage (`vision` in `benchwright/design/general/review.py`) sends the iso and exploded
  renders, shrunk to `BENCHWRIGHT_VISION_PX`, to the vision role's model and asks for a score from 0 to 10 and the
  issues it sees. The gate checks the range. A score under 5 is a `warn` check (`REV-VISION`): advice only, since
  the geometry checks decide. Offline, the geometry checks alone decide.
- `benchwright check IMAGE` (needs Lemonade and the router) sends the drawing to the router name, so the router's
  image rule picks the vision model. The model only reads dimensions, material and load; engcalc does the check.

`--npu` exists only on `design`. It calls `with_npu_helper` in `config.py`, which replaces the helper role with the
profile's `[amd] npu_helper` model (shipped value `Qwen3-4B-Instruct-2507-NPU`, which Lemonade runs on a Ryzen AI
NPU under Windows). Profiles without `npu_helper` (`gpu-24gb-single`, `tiny`) are left unchanged. `doctor` checks the profile as written, without the NPU swap, so pull the
NPU model yourself. Lemonade runs NPU models through its FastFlowLM backend
(`lemonade backends install flm:npu`). Check the NPU model names your Lemonade offers
and put the right one in your profile's `npu_helper`.

```
benchwright design "..." --profile strix-halo-128gb --npu    # needs Lemonade with the NPU model
```
