<p align="center"><img src="assets/logo/logo-256.png" width="128" alt="Benchwright logo"></p>

# Benchwright

**Describe a hardware project in one sentence. Get a build you can check, made on your own machine with AMD Lemonade.**

<p align="center"><a href="#examples"><img src="assets/examples-grid.png" width="800" alt="Six designs Benchwright made from one sentence each: a litter-picking drone with a claw ($391.01), a motorized camera slider ($109.87), a 3D scanner ($97.65), a WiFi weather station ($43.99), a kitchen scale ($38.78) and a slingshot ($15.83)"></a></p>

<p align="center">Each one from a single sentence, with every part priced from a real listing. <a href="https://youtu.be/YhqVBp-W6IU">Watch a run (video)</a></p>

Benchwright is an open-source hardware project designer. From a plain-English request it works out the requirements,
breaks the project into the functions it needs, sizes each one, picks a specific in-stock product for every bought
part, draws every printed part in CAD, plans the wiring, writes the firmware, and prints a step-by-step build book.
Every model runs locally through one [Lemonade](https://lemonade-server.ai) server, and every calculated value comes
from a cited engineering calculator.

Tested down to 4B parameter models, and fits on GPUs with as little as 8 GB of VRAM.

Benchwright lives in Lemonade's model list. Install it once, and every time you open Lemonade you can pick
**benchwright.Benchwright** and describe something to build:

```
$ pip install "benchwright[all] @ https://github.com/ungabungamd-pixel/benchwright/archive/main.zip"
$ benchwright install
ok    Qwen3.5-4B-GGUF
ok    3D toolkit (CadQuery)
ok    starts at log-in
ok    benchwright.Benchwright is in Lemonade's model list
```

Then in Lemonade's chat, pick **benchwright.Benchwright** and type *"a wall-mounted bike hook that holds a 15 kg
bike"*. Each stage streams into the chat as it runs, and the reply is the finished design: $4.44, 54 engcalc
calculations, every stated requirement met, with the render, parts list, build book and files.

**Contents:** [Quick start](#quick-start) ·
[How it works](#how-it-works) ·
[Install](#install) ·
[Usage](#usage) ·
[What a run looks like](#what-a-run-looks-like) ·
[Configs and profiles](#configs-and-profiles) ·
[Modify and extend](#modify-and-extend) ·
[MCP server](#mcp-server) ·
[Examples](#examples) ·
[Documentation](#documentation)

---

## Quick start

1. **Install Lemonade Server** from [lemonade-server.ai](https://lemonade-server.ai) and open it.

2. **Download Benchwright** (Python 3.11 to 3.14):

   ```
   pip install "benchwright[all] @ https://github.com/ungabungamd-pixel/benchwright/archive/main.zip"
   ```

3. **Add it to Lemonade:**

   ```
   benchwright install
   ```

   This picks the profile that fits your GPU, downloads its models into Lemonade (the first time only), installs
   the 3D toolkit (CadQuery) the parts are drawn with if it is not there yet, adds
   **benchwright.Benchwright** to Lemonade's model list, and starts Benchwright in the background with your computer
   from now on. No window stays open.

4. **Design something.** Open Lemonade, choose **benchwright.Benchwright** in the model list, and type a request such
   as *"a camera slider under 80 dollars"*. Progress streams into the chat, and the reply is the finished design with
   its render, parts list, build book and files. Designs are saved in `~/benchwright-runs`.

`benchwright uninstall` takes it off Lemonade's list and stops starting it with your computer.

The same design also runs from a terminal, with `benchwright design "a WiFi weather station that logs temperature
every 5 minutes"`; the finished package is in `runs/latest/`. To try it before setting up Lemonade, add `--offline`:
the built-in rules make every choice.

---

## How it works

```mermaid
flowchart LR
    U[One sentence] --> S[Requirements]
    S --> F[Functions: blocks and rules]
    F --> D[Size each function]
    D --> P[Part picker: one listing per part, with proof]
    P --> B[CAD, wiring, firmware]
    B --> V{Verification: every stage, every sub-assembly}
    V --> O[Build book, report, parts list, design review]
    F & B -.->|each role's question| L[Lemonade: the profile's model for that role]
    L -.->|JSON answer| G{Gate}
    G -.->|checked answer| F
    D & P & V -.-> E[(engcalc<br/>862 calculators<br/>125 cited tables)]
```

**Models plan, calculators compute.** Each model has one narrow job: read the request, name the sub-assemblies, pick
a layout, score a render. Its answer comes back as strict JSON and passes through a gate of rules before it is used.
A number reaches a tool only when the request states it. Every other number (a motor's thrust, a screw's pull-out
strength, a battery's runtime) comes from **engcalc**, a library of 862 engineering calculators and 125 reference
tables, each carrying its formula, valid range and source. When a request asks for more than the parts allow,
Benchwright builds the closest design and reports the gap for each requirement.

**One design path, built from functions.** Every request goes through the same stages. A project is described by
what it does, not by what it is called:

| Step | What happens |
|---|---|
| Functions | Trigger words in the request call for blocks (`benchwright/design/general/blocks.py`): a rotary axis, a load cell, a camera, lift, navigation, a radio link, a gripper and more. Words that name the thing itself (drone, quadcopter, UAV) count only as the head noun of the request's title |
| Implications | `benchwright/rules/functions.json` adds what each function needs: a launcher implies ammunition and a fork; a load cell implies a platform, a display and a tare button; outdoor air temperature implies a radiation shield; wheel drive implies a chassis. Anything that lifts itself gets a radio control link |
| Sizing | each block's sizer turns the requirements into numbers with engcalc. The lift block designs each standard propeller class and pack voltage from measured UIUC propeller data and keeps the cheapest option that passes |
| Parts | every bought part is looked up live: the part picker turns each requirement set into one in-stock listing, with the value the listing states for every requirement and where it states it. There is no parts catalog; only standard fasteners and stock material are kept as stock |
| Rules | bought parts must fit each other (`rules/compat.json`), every actuator is sized with the margins in `rules/actuators.json`, and the electrical rule check (`rules/electrical.json`) covers supply ranges, rail current, logic levels, switching stages, I2C addresses and lithium protection |
| CAD and checks | the enclosure or frame is drawn in CadQuery around the real part sizes, then checked for geometry and scored by a vision model |
| Verification | every sub-assembly and the design pass the same stages (requirements, sizing, parts, fit, electrical, mechanical, firmware, record); `benchwright verify` gates CI on them ([details](docs/hardware-ci.md)) |

**What it designs, and what it names instead.** The blocks cover what most hobby builds are made of: motors and
axes, servos and arms, pumps and valves, relays, lights, sensors, displays, sound, power, flight and the printed
frame or box. A request that also needs a function no block designs (walking on legs, moving on water, a mains
heating appliance, an arm adjusted by hand; `benchwright/rules/scope.json`) still gets a design of the rest, and a
requirement for that function that fails, so the run says exactly what it left out.

**What a run produces** (one folder and one zip):

- **Build book**: PDF with the parts per step and a picture of each step.
- **CAD**: every printed part as STEP and STL, with iso, front, top and exploded renders.
- **Parts list**: `parts.md` names each picked part's shop, link, price and read date, what it does, and the specs
  that matter with why and where the listing states them. It gives the cost to build and the cost to run (items such
  as a transmitter or charger, listed apart so you can skip any you own), and an Amazon add-to-cart link for Amazon
  parts. `bom.csv` has every line.
- **Wiring and firmware**: a wiring sheet and a microcontroller sketch, or flight controller settings (an ArduPilot
  parameter file or a Betaflight CLI script, with `setup.md`) for builds that fly.
- **Verification and review**: `verification.md` with every stage for every sub-assembly, and `design_review.md` to
  sign the design off, with its open items as a checklist.
- **Report and traces**: `project_report.pdf`, `calculations.md` with every formula, `model_trace.md` with every model
  call and gate result, `lookups.jsonl` with every shop page read, and `events.jsonl` to replay the run.

**What it uses in Lemonade:**

| Lemonade feature | Benchwright use |
|---|---|
| `/load`, `/unload`, `max_loaded_models` | per-role model loads, with the profile's context size and backend |
| `/chat/completions` with `json_schema` | every role's answer arrives as strict JSON for its gate |
| Tool calling | engcalc's `calc_search` and `calc_run` reach all 862 calculators through two small schemas |
| `collection.router` policies | one router per profile (`routers/*.json`): images to vision, PCB to the board model, code to the coding model, CAD to the mechanical model |
| `x-lemonade-route`, `/routing/validate` | every routed call logs which rule fired; `benchwright router test` previews a decision |
| Vision models | scoring renders, and reading dimensions from a drawing in `benchwright check` |
| Cloud providers (`lemonade cloud`) | `benchwright install` registers Benchwright as a model in Lemonade's chat |
| `/stats`, `/system-stats`, `/health` | timings and memory in every trace, and `benchwright doctor` |

[docs/how-it-works.md](docs/how-it-works.md) follows one call end to end with real model answers.

---

## Install

**Requirements**

- Python 3.11 to 3.14
- [Lemonade Server](https://lemonade-server.ai) 2026.48 or later, on the same machine or reachable over the network
- A GPU with 8 GB or more, or a Ryzen AI APU. Lemonade runs llama.cpp on ROCm, Vulkan, CUDA, Metal or CPU.
- Optional: `ffmpeg` for run videos, `arduino-cli` for firmware compile checks

**1. Lemonade.** Install Lemonade Server and start it. Lemonade listens on `http://localhost:13305`. Install a
llama.cpp backend for your GPU if Lemonade has not already:

```
lemonade backends                       # what your machine supports
lemonade backends install llamacpp:vulkan
```

**2. Benchwright.**

```
pip install "benchwright[all] @ https://github.com/ungabungamd-pixel/benchwright/archive/main.zip"
```

`pipx install` or `uv tool install` with the same argument keep it in its own environment. To work on the code
instead, clone it and install it editable:

```
git clone https://github.com/ungabungamd-pixel/benchwright
cd benchwright
python -m venv .venv
.venv\Scripts\activate                  # Windows;  source .venv/bin/activate  on Linux and macOS
python -m pip install -e ".[all]"
```

| Extra | Adds |
|---|---|
| `all` | `cad`, `mcp` and `amazon`: everything a design uses |
| `cad` | CadQuery, for the CAD parts, renders and STEP files |
| `mcp` | the MCP server (`benchwright mcp`) |
| `amazon` | Playwright, to read Amazon's public pages in the installed Edge (Shop's catalog needs nothing) |
| `evidence` | machine and timing records for `design --evidence` |

**3. Into Lemonade.**

```
benchwright install
```

```
ok    Lemonade at http://localhost:13305
ok    Qwen3.5-4B-GGUF
ok    starts at log-in
ok    Benchwright started on 127.0.0.1:13306
ok    benchwright.Benchwright is in Lemonade's model list
```

`install` picks the profile that fits your GPU (`-p NAME` picks one, `-m MODEL` puts one model in every role), pulls
the models it names into Lemonade, adds **benchwright.Benchwright** to Lemonade's model list, and starts Benchwright
in the background at every log-in, so it is in the list whenever Lemonade is open:

| Machine | Starts at log-in through |
|---|---|
| Windows | the per-user Run entry, with `pythonw` (no window) |
| Linux | a systemd user service, `benchwright.service` (an XDG autostart entry where there is no systemd) |
| macOS | a LaunchAgent, `ai.benchwright.serve` |

No administrator rights are needed. The background server writes its log to `~/.benchwright/serve.log`.
`benchwright doctor` says whether it is running, and `benchwright uninstall` takes it off Lemonade's list, stops it
and removes the log-in entry.

On Windows, set `PYTHONUTF8=1` for the cleanest console output. [docs/getting-started.md](docs/getting-started.md)
has the full walkthrough, and [docs/hardware-run.md](docs/hardware-run.md) the Windows steps on AMD hardware.

---

## Usage

### Design in Lemonade's chat

After `benchwright install`, **benchwright.Benchwright** is in Lemonade's model list whenever Lemonade is open. Pick
it in the chat and type:

| You type | Benchwright does |
|---|---|
| something to build: *"a kitchen scale that weighs up to 5 kg"* | runs the full design. Each stage streams into Lemonade's thinking panel; the reply shows the cost, every requirement, the render, and links to the build book, report, firmware and zip |
| anything else: *"what is PETG good for?"* | answers with the profile's general model, as a normal chat |

Designs are saved in `~/benchwright-runs` (`BENCHWRIGHT_RUNS` to change it). `benchwright install` starts a small
local OpenAI-compatible server at log-in and registers it with Lemonade as a model provider; `benchwright serve` runs
the same server in a console instead, to watch its log (options `--port`, default 13306, `--host`, `--no-register`).
Full guide: [docs/lemonade-app.md](docs/lemonade-app.md).

### Design in the terminal

```
benchwright design "a motorized camera slider with 60 cm travel for a 1.5 kg camera"
```

| Option | What it does |
|---|---|
| `-o DIR` | where to write the run (default `runs/latest`) |
| `--offline` | no model: the rules make every choice |
| `--replay CASSETTE` | answer from a recorded run's `cassette.jsonl` |
| `--router` | send every call through the profile's Lemonade router |
| `--shops LIST` | where to look for parts: `shop` (Shop's catalog across Shopify stores), `amazon` (Amazon read in a browser); default `shop,amazon` |
| `--evidence` | record the machine, peak memory and each call's timing |
| `--quiet` | hide the engcalc lines in the live view |
| `--json` | print a JSON summary instead of the live view |
| `--npu` | run the helper role on a Ryzen AI NPU (Windows) |

**Part lookups.** Every bought part the picker chooses is a specific listing. Shop's catalog is searched anonymously
([shop.com/SKILL.md](https://shop.com/SKILL.md)); Amazon's public pages are read in a browser, and when Amazon shows
a robot check the run pauses for a person to clear it. Benchwright only reads: you sign in and buy. Every page read
is cached and written to the run's `lookups.jsonl`, so `--replay` gives the identical design offline.

**One cart.** When Amazon sells a part that passes every requirement, the part is bought there, so the build is one Amazon cart (`parts.md` links it) instead of a package from each small store. Another shop wins only when it saves more than $10 on that part, or when Amazon's own delivery date is more than two weeks away. Both numbers are in `rules/shops.json`, and each part says which way it went and why. A run saves the shop rules it used
(`shops.json`) next to its recording, and a replay buys by those, so a recording rebuilds the same design after the
rules change; the examples were recorded before this rule and replay with the cheapest listing winning.

### Choose a model: `-m`

Every profile names a model for each role. `-m` puts one Lemonade model in every text role instead, and keeps the
profile's context size, backend and vision model:

```
benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF install
```

`install` pulls the model and starts Benchwright with it at every log-in from then on.

`-m` takes any name from `lemonade list`. `BENCHWRIGHT_MODEL` does the same, and `BENCHWRIGHT_VISION_MODEL` sets the
vision model. Which model sizes suit which machines: [docs/lemonade-app.md](docs/lemonade-app.md#use-a-bigger-or-different-model).

### Ask questions and check drawings

The same calculators answer engineering questions and check drawings, and every number names its calculator and
source:

```
benchwright ask "What tightening torque for a zinc-plated M8 bolt at 12 kN preload?"
benchwright check examples/photo-check/bracket.png
```

```
FAIL: Aluminum 6061-T6 bracket, 40 mm x 5 mm section, 120 mm long, 150 N at the tip: bending stress 108 MPa,
safety factor 2.5556 on yield (need 2), tip deflection 3.0096 mm (limit L/100 = 1.2 mm).
Trace:
  calc_run(mechanics_solids.beam_cantilever_point_load: ...) -> m_max=18 N*m, delta_tip=3.0096 mm   [Gere, Roark]
  calc_run(mechanics_solids.bending_stress: ...) -> stress=108 MPa                                    [Gere]
```

### Replay, record and other commands

| Command | What it does |
|---|---|
| `benchwright verify runs/latest [--replay]` | the design's verification; exits 1 when it does not pass, for CI |
| `benchwright replay runs/latest --speed 4` | plays a run back in the terminal |
| `benchwright record runs/latest -o demo.mp4` | makes a sped-up video with renders and build book pages (ffmpeg) |
| `benchwright profiles` | lists the profiles, each role's model, and the `auto` pick |
| `benchwright doctor [--fix]` | checks Lemonade and the profile's models, and pulls missing ones |
| `benchwright router install\|test` | registers the profile's router in Lemonade, or previews a routing decision |
| `benchwright install` | puts benchwright.Benchwright in Lemonade's model list, started at every log-in, and installs the 3D toolkit (CadQuery) if it is missing (`--no-cad` skips it) |
| `benchwright uninstall` | takes it off Lemonade's list and stops starting it at log-in |
| `benchwright install --target claude` | adds the MCP server to a coding agent: `claude`, `opencode`, `codex`, `junie`, or `print` |
| `python demo/run_demo.py --mock` | runs the ask flow against a built-in mock server |

---

## What a run looks like

These blocks come from one offline run of the bike hook, made with:

```
benchwright design --offline "a wall-mounted bike hook that holds a 15 kg bike"
```

**The live view.** Each of the seven stages prints what it decided and every calculator call it made. Here the
bracket's section grows 0.5 mm at a time, from 6 mm to 20 mm, until its bending stress is under the PLA's strength
divided by the safety factor:

```
BENCHWRIGHT  mode: offline
> a wall-mounted bike hook that holds a 15 kg bike

   0.0s  [ 1/7] reading the request
         wall-mounted bike hook: load it carries or holds >= 15 kg; features: wall

   0.0s  [ 2/7] sub-assemblies, checked against sources
         frame or structure (structure)  rules: request words; shape: a load hung on a wall needs a bracket and fixings into the wall; source: not checked (offline)
         wall fixings (fixings)  rules: a load hung on a wall needs a bracket and fixings into the wall; source: named in source

   0.0s  [ 3/7] parts and what each does
         3 parts with their functions

   0.0s  [ 4/7] actuators, sensors, controller and power

   0.0s  [ 5/7] enclosure and frame in CadQuery
         layout: PLA, screws lid, ports back, wall
         engcalc materials.filament_properties: name Bambu Lab PLA Basic (TDS V2.0), density 1240 kg/m^3
         engcalc mechanics_solids.section_rectangle: area 0.00024 m^2, i_x 7.2e-10 m^4
         engcalc mechanics_solids.bending_stress: stress 8.5808e7 Pa, section_modulus_used 2.4e-7 m^3
         ...
         engcalc mechanics_solids.bending_stress: stress 7.7227e6 Pa, section_modulus_used 2.6667e-6 m^3
         engcalc manufacturing.fdm_part_mass_estimate: deposited_volume 149.55 cm^3, mass 185.44 g
         engcalc units_constants_math.evaluate_expression: value 82.53644882, unit lbf/in
         learned formula learned.wood_screw_withdrawal_nds: 82.54 lbf/in
         engcalc units_constants_math.evaluate_expression: value 82.53644882, unit lbf/in
         learned formula learned.wood_screw_withdrawal_nds: 82.54 lbf/in

   0.7s  [ 6/7] geometry checks and the vision review
         PASS REQ-LOAD: Load it carries or holds = 15.0
         PASS REQ-WALL: Feature: wall = yes
         PASS FUNC-FRAME-OR-STRUCTURE: Function: frame or structure = printed wall hook (print on its side)

   2.2s  [ 7/7] report, build book, wiring, firmware

DONE: 62 engcalc calculations, $4.67, every stated requirement met
```

**The run folder.** Everything lands in `runs/latest/`, and the zip packs the same files in numbered folders:

```
runs/latest/
  report.md                  the design, its requirements and how each one passed
  project_report.pdf         the same, as a printable report
  calculations.md            every calculator call, with formula, inputs, outputs and source
  calculations.jsonl         the same calls, one JSON record per line
  design.json                the full design: parts, layout, checks and costs
  events.jsonl               the live view as events, for replay and record
  model_trace.md             each model call, its prompt and its checked answer
  parts.md                   each picked part: shop, link, price, read date and the specs that matter
  lookups.jsonl              every shop search and product page the run read, for an identical replay
  cad/                       bracket.step, bracket.stl
  renders/                   assembly_iso, assembly_front, assembly_top, assembly_exploded, part_bracket
  manual/                    build_book.pdf and its step pictures
  benchwright_wall-mounted-bike-hook-holds-15/   the package, in numbered folders
  benchwright_wall-mounted-bike-hook-holds-15.zip
```

**One calculation record.** Each line of `calculations.jsonl` is one call, with the time it ran, the stage that made
it, and its inputs and outputs in units:

```json
{
  "t": 0.789,
  "stage": "housing",
  "kind": "calc",
  "calc": "mechanics_solids.section_rectangle",
  "inputs": {
    "width": "40.0 mm",
    "height": "6 mm"
  },
  "outputs": {
    "area": "0.00024 m^2",
    "i_x": "7.2e-10 m^4",
    "i_y": "3.2e-8 m^4",
    "s_x": "2.4e-7 m^3",
    "s_y": "1.6e-6 m^3",
    "z_x": "3.6e-7 m^3"
  }
}
```

<details>
<summary>The calculation trace</summary>

Values from the run's calculator calls. One printed hook rests on all of these numbers:

```
filament_properties density=1240kg/m^3 tensile_modulus_xy=2680MPa 39MPa 35MPa 0.89744 40.0mm
height=6mm area=0.00024m^2 i_x=7.2e-10m^4 i_y=3.2e-8m^4 s_x=2.4e-7m^3 s_y=1.6e-6m^3 20.59397
40  height=6mm    3e-8  21  3e-7    7.31e7  2.8e-7  40mm    7 21  40    21  3.7e-7 8  0.0003
21  4.267e-7  4e-7  40  21  40  9 21  5e-7  3.81e7  40  10mm  21    3.42e7  6.017e-7  40.0mm
10      3e-9        21  40  10  4e-9  6e-8  21  40  11  4e-9  21  8.067e-7  8e-7      40.0mm
12  5e-9  21  8.817e-7  40  12  6e-9  6e-8  21  40  12  7e-9  21  1.042e-6  40  13mm  21  40
14  8e-9  7e-8      21  40  14.0    9.147e-9  21  1.3e-6    1e-6  40mm 1e7  1e-6      40  15
area=0.0006m^2 i_x=1.125e-8m^4 i_y=8e-8m^4 s_x=1.5e-6m^3 s_y=4e-6m^3 z_x=2.25e-6m^3 20.59397
1.5e-6m^3 1e7  1.5e-6    40mm        15.5mm  0.0006  21  40    16mm 1e7        1.71e-6m^3 40
height=16.5mm 0.00066 1e7  40  17  21  2e-6    40    18    0.0007m^2 21  2.041667e-6m^3 2e-6
width=40mm 18  0.0007      21  40  18  2e-8  21  40  19  area=0.0008m^2      i_x=2.286e-8m^4
1.01e-7m^4 21  2e-6  2e-6  40  20  21  3e-6  8.12e6  40  height=20mm 21  2.666667e-6m^3 3e-6
149.545cm^3 1  1.0 62      40  83  83  1240  2680 6  21  2.4e-7 6  3e-8        s_x=2.8e-7m^3
s_y=1.7333e-6m^3 z_x=4.225e-7m^3 bending_stress moment=20.593965N*m 2.8166666666666674e-07 7
area=0.00028m^2 i_x=1.1433e-9m^4 i_y=3.7333e-8m^4 s_x=3.2667e-7m^3 s_y=1.8667e-6m^3 4.9e-7 8
```

</details>

---

## Configs and profiles

A **profile** is a TOML file in `benchwright/configs/` that names the Lemonade model for each role, the context size,
the backend and the memory budget.

| Profile | Machine | Planner, CAD, PCB, code, vision | Helper | Resident |
|---|---|---|---|---|
| `gpu-8gb` | 8 GB card | Qwen3.5-4B | same | one, ~3.6 GB |
| `gpu-16gb` | 16 GB card | Qwen3.5-9B | same | one, ~6.9 GB |
| `gpu-24gb` | 24 GB card | Qwen3.5-9B | Qwen3-4B-Instruct | two, ~9.4 GB |
| `gpu-24gb-single` | 24 GB card | Qwen3.8-27B | same | one, ~18.8 GB |
| `gpu-32gb` | 32 GB card | Qwen3.8-27B | Qwen3-4B-Instruct | two, ~21 GB |
| `gpu-64gb` | 64 GB | Qwen3.8-27B | Qwen3-4B-Instruct | two, ~21 GB |
| `gpu-96gb` | 96 GB | Qwen3.5-122B-A10B | Qwen3-4B-Instruct | two, ~80 GB |
| `strix-halo-128gb` | Ryzen AI Max+ 395, 128 GB | Qwen3.5-122B-A10B | Qwen3-4B-Instruct (NPU with `--npu`) | two, ~80 GB |
| `tiny` | any | Qwen3.5-0.8B | same | one, <1 GB |

**Choosing a profile:** `-p NAME` before the command, the `BENCHWRIGHT_PROFILE` variable, or `-p auto`, which reads
your GPU memory and takes the largest `gpu-*gb` profile that fits. On AMD, profiles use ROCm where it is installed
and Vulkan elsewhere.

**Your own profile:** copy a profile into a `configs/` folder where you run Benchwright, edit it, and select it with
`-p NAME`. Your own file takes precedence over a shipped one with the same name.

```toml
name = "my-rig"
ctx_size = 16384                  # context window sent with every model load
max_loaded_models = 1

[lemonade]
base = "http://localhost:13305"
llamacpp_backend = "auto"         # rocm, vulkan, cuda, metal, cpu

[roles.general]
model = "Qwen3.5-9B-GGUF"

[roles.coding]
model = "Qwen3-Coder-30B-A3B-Instruct-GGUF"

[roles.vision]
model = "Qwen3.5-9B-GGUF"
```

Roles a profile leaves out use the `general` model. After changing a shipped profile, regenerate its router with
`benchwright -p NAME router build`.

**Environment variables**

| Variable | Effect |
|---|---|
| `BENCHWRIGHT_PROFILE` | profile when `-p` is not given |
| `BENCHWRIGHT_MODEL`, `BENCHWRIGHT_VISION_MODEL` | one model for every text role, or for vision (same as `-m`) |
| `BENCHWRIGHT_CTX_SIZE` | context size sent with each load; `0` uses Lemonade's own setting |
| `BENCHWRIGHT_LLAMACPP_BACKEND` | llama.cpp backend: `rocm`, `vulkan`, `cuda`, `metal`, `cpu` |
| `LEMONADE_BASE`, `LEMONADE_API_KEY` | Lemonade's address, and its key if it requires one |
| `BENCHWRIGHT_THINK` | `1` turns model thinking on |
| `BENCHWRIGHT_RUNS` | where `serve` and the MCP tools save runs |
| `BENCHWRIGHT_VISION_PX` | longest side of renders sent to the vision model (default 640) |
| `NO_COLOR` | plain live view |

Every profile key and variable is described in [docs/tweaking.md](docs/tweaking.md#config-files-and-profiles).

---

## Modify and extend

Benchwright is built to be extended with data first and code second. Each area below has a full walkthrough in
[docs/tweaking.md](docs/tweaking.md).

| To | Edit | Guide |
|---|---|---|
| Use other models | a profile in `configs/`, or `-m` | [Config files and profiles](docs/tweaking.md#config-files-and-profiles) |
| Teach it what a function needs | a rule in `benchwright/rules/functions.json` | [A function rule](docs/tweaking.md#a-function-rule) |
| Add a new function | a block in `benchwright/design/general/blocks.py` and a sizer in `select.py` | [A block](docs/tweaking.md#a-block) |
| Say what a bought part must be | a role in `benchwright/rules/roles.json`, or a requirement set in a sizer | [Part roles and requirement sets](docs/tweaking.md#part-roles-and-requirement-sets) |
| Say which parts must fit each other | a rule in `benchwright/rules/compat.json` | [Part roles and requirement sets](docs/tweaking.md#part-roles-and-requirement-sets) |
| Teach the listing reader a spec | `benchwright/picker/extract.py` | [A spec a listing states](docs/tweaking.md#a-spec-a-listing-states) |
| Change an electrical rule, an actuator margin or a standard size | `benchwright/rules/electrical.json`, `actuators.json`, `components.json` | [Design verification](docs/hardware-ci.md) |
| Add a stock fastener or material | `benchwright/design/data/stock.json` | [A stock item](docs/tweaking.md#a-stock-item) |
| Add an engineering calculator | a domain module in `engcalc/engcalc/domains/` | [Adding a calculator](docs/tweaking.md#adding-a-calculator-to-engcalc), [engcalc/README.md](engcalc/README.md) |
| Add a design check | `design.check` in a sizer or in `benchwright/design/general/review.py` | [Adding a check](docs/tweaking.md#adding-a-check) |
| Restyle the build book | `benchwright/design/doc.py`, `benchwright/design/general/outputs.py` | [Build book style](docs/tweaking.md#build-book-style) |
| Change the vision role or NPU use | a profile's `[roles.vision]` and `[amd]` | [The vision role and the NPU flag](docs/tweaking.md#the-vision-role-and-the-npu-flag) |

**Example: a function rule.** To give every camera that works in the dark its own light, add one entry to `implies`
in `benchwright/rules/functions.json`:

```json
{"when": ["imaging"], "words": "\\b(?:night|dark|low light)\\b", "add": "illumination",
 "why": "a camera that works in the dark needs its own light"}
```

The next run adds a lighting sub-assembly to any request that calls for a camera and mentions the dark, sizes it, and
shows the rule's `why` in the report as the reason. No project name appears in the rule. The full walkthrough is in
[docs/tweaking.md](docs/tweaking.md#a-function-rule).

**Tests.** Run the suite before a pull request:

```
python -m pytest -q                               # everything; -m "not slow" for the quick set
cd engcalc && python -m unittest discover -s tests -t . && cd ..
python -m engcalc test                            # engcalc self-check, ends with RESULT: OK
python bench/tool_eval/run_eval.py --mock
```

Tests use a mock Lemonade server, recorded model answers and recorded part lookups, so they need no GPU and no web.
`tests/test_one_path.py` checks that every request reaches the same pipeline, `tests/test_picker.py` the part
picker, `tests/test_no_model_numbers.py` that a model's invented numbers never reach a design, and
`tests/test_examples_replay.py` (with the `cad` extra) that every example replays identically. Development setup and
code layout are in [CONTRIBUTING.md](CONTRIBUTING.md).

---

## MCP server

Benchwright's tools work in any MCP client: Claude Code, OpenCode, Codex, Junie, Cursor or VS Code.

```
benchwright install --target claude   # adds the server to an agent (opencode, codex, junie; print to paste)
benchwright mcp                       # stdio
benchwright mcp --http --port 8765    # Streamable HTTP at http://127.0.0.1:8765/mcp
```

```json
{ "mcpServers": { "benchwright": { "command": "benchwright", "args": ["mcp"] } } }
```

The agent first sees one tool, `design_hardware(request)`, which builds only for requests to design something
physical. After a design runs, the full set appears:

| Tool | What it does |
|---|---|
| `design_hardware` | designs any project from a request |
| `calc_search`, `calc_run` | find and run any of the 862 engcalc calculators |
| `bracket_check` | checks a bracket for stress and deflection |
| `design_spec` | reads a request into its stated requirements and the sub-assemblies the rules break it into |
| `design_run` | designs any project from a request |
| `design_why`, `design_checks`, `design_bom`, `design_explain` | explain a finished run: choices, checks, parts list |

`benchwright bench off` hides every tool and `benchwright bench on` shows them again (`/bench off` in Claude Code).
Inputs and outputs: [docs/mcp-tools.md](docs/mcp-tools.md).

---

## Examples

Every folder in [examples/](examples/) is a complete package, exactly as a run writes it. Open `00_README.md` in each.

| Example | Request | Result |
|---|---|---|
| [general-slingshot](examples/general-slingshot/) | a slingshot | $15.83: printed frame, latex tube bands, pouch, shot; 60 m/s |
| [general-scanner](examples/general-scanner/) | a 3D scanner for small objects | $97.65: stepper turntable, Pi Zero W and an 8 MP camera at 0.052 mm per pixel, bought mostly in one Amazon cart |
| [general-bikehook](examples/general-bikehook/) | a wall-mounted bike hook that holds a 15 kg bike | $4.44: printed hook, #8 x 1-1/2 in screws long enough to reach the stud, checked for withdrawal |
| [general-weather](examples/general-weather/) | a WiFi weather station that logs every 5 minutes and runs a week on battery | $43.99: ESP32, BME280, 216 h on a 2500 mAh 18650 cell, counting the development board's 6 mA asleep |
| [general-slider](examples/general-slider/) | a motorized camera slider with 60 cm travel for a 1.5 kg camera | $109.87: NEMA 17 and TMC2208 belt axis on 2020 rail |
| [general-scale](examples/general-scale/) | a kitchen scale up to 5 kg with 1 g resolution and a display | $38.78: 5 kg load cell, HX711 (0.38 g), OLED |
| [drone-claw-litter](examples/drone-claw-litter/) | a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars | $391.01: 10 in propellers on 6S, 6000 mAh; thrust-to-weight 2.6, 15.5 min |

Every bought part is a listing read live from Shop's catalog or Amazon during the run. The model answers came from
Qwen3.5-4B through Lemonade on one desktop. Every example meets every stated requirement and verifies: each stage
passes for every sub-assembly, with a design review to sign it off. `08_live_run/` in each folder holds the recorded
model answers and every listing read; the `designs` CI job rebuilds each example twice from them with
`benchwright verify --replay` and fails when a rebuild does not verify or the two differ. [examples/](examples/) also
has prompts for the photo check, PCB review, CAD and coding roles.

---

## Benchmarks

| Benchmark | What it measures | Results |
|---|---|---|
| Role bake-off | every candidate model for every role, on Benchwright's own gates | [bench/roles/roles.md](bench/roles/roles.md) |
| Small models on 8 GB | Qwen3.5-4B, Qwen3.5-2B, Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B running every call | [bench/results/small-models-8gb.md](bench/results/small-models-8gb.md) |
| Design-path spread | seven unlike requests end to end, every part live | [bench/results/general-spread.md](bench/results/general-spread.md) |
| Tool-calling eval (`bench/tool_eval/`) | 40 questions across 14 domains: calculator, inputs and answer | `python bench/tool_eval/run_eval.py` |
| Speed (`bench/speed.py`) | load time, time to first token, tokens per second and memory per model | `python bench/speed.py` |

---

## Documentation

| Page | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | install, pick a profile, first design, reading the outputs |
| [Benchwright inside Lemonade](docs/lemonade-app.md) | `benchwright install`, and choosing bigger or different models |
| [How it works](docs/how-it-works.md) | the pipeline, roles, models and gates, with real model answers |
| [The design path](docs/general-path.md) | the stages every project takes, blocks, function rules, the lift block and the part picker |
| [Design verification](docs/hardware-ci.md) | the stages every sub-assembly passes, the electrical, actuator and building-block rules, the design review, CI |
| [End-to-end run on one machine](docs/laptop-run.md) | the whole pipeline and Lemonade on one machine, with timings |
| [Run on AMD hardware](docs/hardware-run.md) | Windows steps, the eval and load measurements |
| [How to change things](docs/tweaking.md) | profiles, blocks, function and role rules, requirement sets, calculators, checks, build book |
| [Calculators](docs/calculators.md) | every calculator a design uses, with formulas and sources |
| [Value sources](docs/value-sources.md) | where every constant, limit, part and price comes from |
| [MCP tools](docs/mcp-tools.md) | every MCP tool, with inputs and outputs |
| [Troubleshooting](docs/troubleshooting.md) | common questions and fixes |
| [Contributing](CONTRIBUTING.md) | development setup, tests, code layout |

## Repository

```
benchwright/          Lemonade client, profiles, router builder, serve, MCP server, CLI
benchwright/design/   the design pipeline: requirements, functions, sizing, CAD, checks, wiring, firmware, build book
benchwright/picker/   the part picker: requirement sets in, one proven in-stock listing out (Shop's catalog, Amazon)
benchwright/rules/    data rules: what functions imply, part roles, lift, firmware and flight controller settings
benchwright/configs/  machine profiles (TOML)
engcalc/              the calculator library (standard library only)
cadforge/             CadQuery rule checks, assembly and exports
forge_interfaces/     shared CAD and PCB interfaces
routers/              collection.router policies per profile
bench/                role bake-off, tool-calling eval, speed benchmark
assets/logo/          the Benchwright logo (SVG and PNG) and the script that draws it
demo/                 demo scripts and videos
docs/                 documentation
examples/             complete design packages
tests/                tests against a mock Lemonade server
```

## License

Apache-2.0. See [LICENSE](LICENSE). Formulas and table data in engcalc carry their sources in every result.
