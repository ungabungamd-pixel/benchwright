<p align="center"><img src="assets/logo/logo-256.png" width="128" alt="Benchwright logo"></p>

# Benchwright

**Describe a hardware project in one sentence. Get a build you can check, made on your own machine with AMD Lemonade.**

Benchwright is an open-source hardware project designer. From a plain-English request it works out the requirements,
chooses and sizes the parts, draws every printed part in CAD, lays out the circuit board, plans the wiring, writes the
firmware, prices the parts list, and prints a step-by-step build book. Every model runs locally through one
[Lemonade](https://lemonade-server.ai) server, and every calculated value comes from a cited engineering calculator.

Tested down to 4B parameter models, and fits on GPUs with as little as 8 GB of VRAM.

```
$ benchwright design "a wall-mounted bike hook that holds a 15 kg bike"
  [1/7] reading the request
  ...
  PASS REQ-LOAD: Load it carries or holds
DONE: 47 engcalc calculations, $16.01, every stated requirement met
```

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

1. **Install Lemonade Server** from [lemonade-server.ai](https://lemonade-server.ai) and start it. Check it is up:

   ```
   lemonade status
   ```

2. **Install Benchwright** (Python 3.11 to 3.14):

   ```
   git clone https://github.com/ungabungamd-pixel/benchwright
   cd benchwright
   python -m pip install -e ".[cad,mcp]"
   ```

3. **Pull the models** for your machine. `-p auto` picks the profile that fits your GPU memory:

   ```
   benchwright -p auto doctor --fix
   ```

4. **Design something**, in Lemonade's chat or in the terminal.

   In Lemonade's chat:

   ```
   benchwright -p auto serve
   ```

   Open Lemonade, choose **benchwright.Benchwright** in the model list, and type a request such as
   *"a camera slider under 80 dollars"*. Progress streams into the chat, and the reply is the finished design with its
   render, parts list, build book and files.

   In the terminal:

   ```
   benchwright -p auto design "a WiFi weather station that logs temperature every 5 minutes"
   ```

   The finished package is in `runs/latest/`.

To try it before setting up Lemonade, add `--offline`: the built-in rules make every choice.

---

## How it works

```mermaid
flowchart LR
    U[One sentence] --> S[Requirements]
    S --> D[Choose and size parts]
    D --> B[CAD, board, wiring, firmware]
    B --> V{Checks}
    V -->|fail| D
    V -->|pass| X[Variants]
    X --> O[Build book, report, parts list]
    D & B -.->|each role's question| L[Lemonade: the profile's model for that role]
    L -.->|JSON answer| G{Gate}
    G -.->|checked answer| D
    D & B & V -.-> E[(engcalc<br/>857 calculators<br/>126 cited tables)]
```

**Models plan, calculators compute.** Each model has one narrow job: read the request, pick a layout, write a CAD
part, review a board, score a render. Its answer comes back as strict JSON and passes through a gate of rules before
it is used. Every number (a motor's thrust, a screw's pull-out strength, a battery's runtime) comes from
**engcalc**, a library of 857 engineering calculators and 126 reference tables, each carrying its formula, valid
range and source. When a request asks for more than the parts allow, Benchwright builds the closest design and
reports the gap for each requirement.

**Three design paths:**

| Path | For | What it does |
|---|---|---|
| Drones | multirotors | sizes motors, props and battery; draws the frame and claw; lays out a KiCad power board; writes ArduPilot settings |
| Ground vehicles | RC cars, trucks, rovers | picks a bought chassis that meets the speed and terrain, and adds printed parts |
| General | everything else | splits the project into sub-assemblies, lists each part's function, sizes parts with engcalc, draws the enclosure in CadQuery around the real part sizes, and reviews the CAD with geometry checks and a vision score |

**What a run produces** (one folder and one zip):

- **Build book**: PDF and HTML, parts per step, tools, skill pages (soldering, connectors, heat-shrink) and safety notes.
- **CAD**: every printed part as STEP and STL, with iso, front, top and exploded renders.
- **Boards**: KiCad power board with Gerbers, BOM and placement files, schematic and layout PDFs, and a copper review.
- **Firmware**: ArduPilot parameters, or a microcontroller sketch or script for the general path.
- **Parts list and carts**: priced bill of materials with each part's source; `--carts` builds one cart per shop.
- **Report and traces**: `project_report.pdf`, `calculations.md` with every formula, `model_trace.md` with every model
  call and gate result, and `events.jsonl` to replay the run.

**What it uses in Lemonade:**

| Lemonade feature | Benchwright use |
|---|---|
| `/load`, `/unload`, `max_loaded_models` | per-role model loads, with the profile's context size and backend |
| `/chat/completions` with `json_schema` | every role's answer arrives as strict JSON for its gate |
| Tool calling | engcalc's `calc_search` and `calc_run` reach all 857 calculators through two small schemas |
| `collection.router` policies | one router per profile (`routers/*.json`): images to vision, PCB to the board model, code to the coding model, CAD to the mechanical model |
| `x-lemonade-route`, `/routing/validate` | every routed call logs which rule fired; `benchwright router test` previews a decision |
| Vision models | scoring renders, and reading dimensions from a drawing in `benchwright check` |
| Cloud providers (`lemonade cloud`) | `benchwright serve` registers Benchwright as a model in Lemonade's chat |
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
git clone https://github.com/ungabungamd-pixel/benchwright
cd benchwright
python -m venv .venv
.venv\Scripts\activate                  # Windows;  source .venv/bin/activate  on Linux and macOS
python -m pip install -e ".[cad,mcp]"
```

| Extra | Adds |
|---|---|
| `cad` | CadQuery, for the CAD parts, renders and STEP files |
| `mcp` | the MCP server (`benchwright mcp`) |
| `evidence` | machine and timing records for `design --evidence` |

**3. Models.** `doctor` checks Lemonade and pulls each model your profile names:

```
benchwright -p auto doctor --fix
```

```
profile gpu-8gb: 1 models, 3.58 GB, budget 7.0 GB, max_loaded_models 1
ok    Lemonade at http://localhost:13305 (ok)
ok    Qwen3.5-4B-GGUF
```

On Windows, set `PYTHONUTF8=1` for the cleanest console output. [docs/getting-started.md](docs/getting-started.md)
has the full walkthrough, and [docs/hardware-run.md](docs/hardware-run.md) the Windows steps on AMD hardware.

---

## Usage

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
| `--electronics custom\|buy` | design the power board, or use bought modules only |
| `--mechanical print\|service` | print the parts yourself, or get a quote list for a print service |
| `--carts [DIR]` | build one checked cart per shop |
| `--allow REQ-ID` | accept a named requirement as a gap |
| `--evidence` | record the machine, peak memory and each call's timing |
| `--no-optimise`, `--no-manual` | skip the variants or the build book |
| `--json` | print a JSON summary instead of the live view |
| `--npu` | run the helper role on a Ryzen AI NPU (Windows) |

Before a drone run, Benchwright asks whether to design the board and print the parts, or to use bought boards and a
print service. Press Enter for the cheapest path, or answer ahead of time with `--electronics` and `--mechanical`.

### Design in Lemonade's chat: `benchwright serve`

```
benchwright -p auto serve
```

`serve` starts a local OpenAI-compatible server and registers it with Lemonade as a model provider, so
**benchwright.Benchwright** appears in Lemonade's model list and chat.

| You type | Benchwright does |
|---|---|
| something to build: *"a kitchen scale that weighs up to 5 kg"* | runs the full design. Each stage streams into Lemonade's thinking panel; the reply shows the cost, every requirement, the render, and links to the build book, report, firmware and zip |
| anything else: *"what is PETG good for?"* | answers with the profile's general model, as a normal chat |

Runs are saved in `~/benchwright-runs` (`BENCHWRIGHT_RUNS` to change it). Options: `--port` (default 13306),
`--host`, `--no-register`. To remove the entry from Lemonade: `lemonade cloud uninstall benchwright`.
Full guide: [docs/lemonade-app.md](docs/lemonade-app.md).

### Choose a model: `-m`

Every profile names a model for each role. `-m` puts one Lemonade model in every text role instead, and keeps the
profile's context size, backend and vision model:

```
benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF doctor --fix
benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF serve
```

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
| `benchwright replay runs/latest --speed 4` | plays a run back in the terminal |
| `benchwright record runs/latest -o demo.mp4` | makes a sped-up video with renders and build book pages (ffmpeg) |
| `benchwright profiles` | lists the profiles, each role's model, and the `auto` pick |
| `benchwright doctor [--fix]` | checks Lemonade and the profile's models, and pulls missing ones |
| `benchwright router install\|test` | registers the profile's router in Lemonade, or previews a routing decision |
| `benchwright carts fetch --design DIR` | builds and checks one cart per shop for a finished run |
| `benchwright lookup fetch` | prices bought parts and checks board parts at JLCPCB |
| `benchwright install` | adds the MCP server to Claude Code, OpenCode, Codex and Junie |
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
         bracket (structure)  archetype: wall bracket; source: named in source
         wall fixings (fixings)  archetype: wall bracket; source: named in source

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
         wall fixings: wood screws for the pull-out force: 1 of 2 pass

   1.0s  [ 6/7] geometry checks and the vision review
         PASS REQ-LOAD: Load it carries or holds = 15.0
         PASS REQ-WALL: Feature: wall = yes
         PASS FUNC-BRACKET: Function: bracket = printed wall hook (print on its side)

   9.0s  [ 7/7] report, build book, wiring, firmware

DONE: 61 engcalc calculations, $16.44, every stated requirement met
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
  cad/                       bracket.step, bracket.stl
  renders/                   assembly_iso, assembly_front, assembly_top, assembly_exploded, part_bracket
  manual/                    build_book.pdf and its step pictures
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

**The calculation trace.** Values from the run's calculator calls, packed edge to edge. One printed hook rests on
all of these numbers:

```
filament_properties,density=1240kg/m^3,tensile_modulus_xy=2680MPa,39MPa,35MPa,0.89744,40.0mm
height=6mm,area=0.00024m^2,i_x=7.2e-10m^4,i_y=3.2e-8m^4,s_x=2.4e-7m^3,s_y=1.6e-6m^3,20.59397
2.4e-07m^3,8.5808e7   2.4e-7m^3,40,21      2.8e-7   7e7   2.8e-7      section_rectangle,40mm
height=7.0mm,0.0003   i_x=1.143e-9m^4      3.7e-8   6e7   3.3e-7      section_rectangle,40mm
height=7.5mm,0.0003   1.4062e-9m^4   4e-8,8   5e7   8mm   4e7   4.8e-7   section_rectangle,9
area=0.00036m^2,4e7   5.4e-7m^3,40   9.5,21   3e7   3e7   3e7   7.3e-7   width=40.0mm,11.0mm
area=0.00044m^2,3e7         8.1e-7            2e7   2e7   2e7   40.0mm   height=13mm,0.00052
i_x=7.3233e-9m^4,21         1.1e-6            2e7   2e7   2e7   1.3e-6   width=40.0mm,14.5mm
area=0.00058m^2,1e7   1.4e-6   1e7   1.5e-6m^3,40   1e7   1e7   1.7e-6   width=40.0mm,16.5mm
area=0.00066m^2,1e7   1.8e-6   1e7   1.9267e-6m^3   1e7   1e7   2.2e-6   width=40.0mm,18.5mm
area=0.00074m^2,9e6   2.3e-6   40.0mm         9e6   8e6   2.5e-6      section_rectangle,40mm
height=20mm,3e-8m^4   1.1e-7   2.7e-6         8e6   150   330.25      shell_thickness=1mm,62
shell_volume=39.63cm^3,solid_fraction=1,evaluate_expression,value=82.53644882,82.53645lbf/in
14454.35   1240,2680   39,0.9      40.0mm   6mm      9e7   2.4e-7m^3,40   height=6.5mm,9e-10
3.467e-8   2.8e-7m^3   1.7e-6      4.2e-7   7e7      7mm   0.00028m^2,8   area=0.0003m^2,5e7
3.8e-7,8   0.0003m^2   5e7   4.3e-7   8mm      0.0003m^2   2.0471e-9m^4   i_y=4.5333e-8m^4,9
2e-9,4e7   5.4e-7m^3   9.5   0.0004   3e7      6.0167e-7   width=40.0mm   height=10.0mm,3e-9
5.333e-8   3e7   3e7   3e7   8.1e-7   2e7   8.8167e-7m^3   40.0mm         height=12.0mm,6e-9
6e-8,2e7   2e7   2e7   2e7   1.2e-6   2e7   1.3067e-6m^3   40.0mm         height=14.5mm,1e-8
7.733e-8   1e7   1e7   1e7   1.6e-6   1e7   1.7067e-6m^3   1e7   1.8e-6   40.0mm   17.0mm,21
1.927e-6   1e7   1e7   1e7   2.2e-6   9e6   2.2817e-6m^3   9e6   2.4e-6   40.0mm   19.5mm,21
2.535e-6m^3   8e6   2.5e-6m^3      40.0mm   20mm,3e-8m^4   1.1e-7         8e6   2.6667e-6m^3
149.545cm^3   330   1.2mm,1.0      1.2400   149.55cm^3,1   82.536         0.9   width=40.0mm
height=6mm,area=0.00024m^2,i_x=7.2e-10m^4,i_y=3.2e-8m^4,s_x=2.4e-7m^3,s_y=1.6e-6m^3,20.59397
section_modulus=2.4e-07m^3   8.581e7Pa      2.4e-7            section_rectangle,width=40.0mm
height=6.5mm,0.00026m^2,21   2.8167e-7      7.31e7            section_modulus_used=2.8e-7m^3
section_rectangle,width=40.0mm,height=7mm,21   6e7   7.5   5e7   3.75e-7m^3,width=40.0mm,8.0
area=0.00032m^2,i_x=1.7067e-9m^4,i_y=4e-8m^4   5e7   8mm   4e7   4.8167e-7m^3,width=40.0mm,9
area=0.00036m^2,2.43e-9m^4   4.8e-8m^4         4e7   9.5   3e7   6.0167e-7m^3,width=40mm,3e7
6.6667e-7m^3,width=40mm,10   0.0004m^2         3e7   3e7   2e7   8.8167e-7m^3,width=40mm,2e7
9.6e-7m^3,width=40.0mm,2e7   40.0mm   13.0mm   2e7   2e7   2e7   1.3067e-6m^3,width=40mm,1e7
1.4017e-6m^3,width=40mm,15   0.0006   1.1e-8   1e7   1e7   1e7   1.7067e-6m^3,width=40mm,1e7
1.815e-6m^3,width=40mm,1e7   1.9e-6m^3         1e7   1e7   9e6   2.2817e-6m^3,width=40mm,9e6
2.4067e-6m^3,width=40mm,20   0.0008m^2         8e6   8e6   150   surface_area=330.250823cm^2
shell_thickness=1.2mm,infill=1.0,density=1.2400g/cm^3,deposited_volume=149.55cm^3,185.44g,62
shell_volume=40cm^3   1,82.5364   0.9   6mm      0.00024m^2,6            area=0.00026m^2,7e7
2.8167e-7m^3,40.0mm   7.0mm,6e7   7.5   5e7      3.75e-7m^3,8            area=0.00032m^2,5e7
4.2667e-7m^3,40.0mm      8mm      4e7      4.8167e-7m^3,40,21   section_modulus=5.4e-7m^3,40
height=9.5mm,0.0004      3e7      3e7      6.6667e-7m^3,40,10   area=0.00042m^2,3.8588e-9m^4
i_y=5.6e-8m^4,20.59   3e7   3e7   2e7   8.8167e-7m^3,40mm,2e7         9.6e-7m^3,width=40.0mm
height=12mm,7e-9m^4   2e7   2e7   2e7   1.215e-6m^3,40.0mm,14         area=0.00056m^2,9.1e-9
i_y=7.4667e-8m^4,21   1.3e-6m^3   2e7   1.3067e-6m^3,40mm,1e7   section_modulus_used=1e-6m^3
width=40.0mm,15.0mm   0.0006m^2   1e7   1.5e-6m^3,40.0mm,15.5   area=0.00062m^2,1.2413e-8m^4
i_y=8.2667e-8m^4,21   1.6e-6m^3   1e7   1.6017e-6m^3   40.0mm            height=16mm,0.00064
i_x=1.3653e-8m^4,21   1.7e-6m^3   1e7   1.7067e-6m^3   40.0mm            height=16mm,0.00066
i_x=1.4974e-8m^4,i_y=8.8e-8m^4,s_x=1.815e-6m^3,s_y=4.4e-6m^3,z_x=2.7225e-6m^3,bending_stress
moment=20.593965N*m,section_modulus=1.8150000000000002e-06m^3,stress=1.1347e7Pa,1.8e-6m^3,40
```

---

## Configs and profiles

A **profile** is a TOML file in `benchwright/configs/` that names the Lemonade model for each role, the context size,
the backend and the memory budget.

| Profile | Machine | Planner, CAD, PCB, code, vision | Helper | Resident |
|---|---|---|---|---|
| `gpu-8gb` | 8 GB card | Qwen3.5-4B | same | one, ~3.6 GB |
| `gpu-16gb` | 16 GB card | Qwen3.5-9B | same | one, ~6.9 GB |
| `gpu-24gb` (default) | 24 GB card | Qwen3.5-9B | Qwen3-4B-Instruct | two, ~9.4 GB |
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
| Add a part (motor, battery, sensor, board) | `benchwright/design/data/*.json` | [Adding parts to the catalog](docs/tweaking.md#adding-parts-to-the-catalog) |
| Support a new kind of project | an archetype or block in `benchwright/design/general/` | [Adding a new kind of project](docs/tweaking.md#adding-a-new-kind-of-project), [The general path](docs/general-path.md) |
| Add an engineering calculator | a domain module in `engcalc/engcalc/domains/` | [Adding a calculator](docs/tweaking.md#adding-a-calculator-to-engcalc), [engcalc/README.md](engcalc/README.md) |
| Add a design check or model gate | `benchwright/design/verify.py`, `benchwright/design/specialists.py` | [Adding a check or gate](docs/tweaking.md#adding-a-check-or-gate) |
| Restyle the build book | `benchwright/design/manual.py` | [Build book style](docs/tweaking.md#build-book-style) |
| Add a shop for carts and prices | `benchwright/design/carts.py`, `lookup.py` | [Cart vendors and lookups](docs/tweaking.md#cart-vendors-and-lookups) |
| Change the vision role or NPU use | a profile's `[roles.vision]` and `[amd]` | [The vision role and the NPU flag](docs/tweaking.md#the-vision-role-and-the-npu-flag) |

**Example: add a motor.** Append a record to the motors list in `benchwright/design/data/drone_parts.json` with its
mass, price, kv, current and thrust table. The next design run considers it alongside the others, sizes it with
engcalc, and lists it in the parts table with its source. The full field list is in
[docs/tweaking.md](docs/tweaking.md#worked-example-add-a-motor).

**Tests.** Run the suite before a pull request:

```
python -m pytest -q                               # everything; -m "not slow" for the quick set
cd engcalc && python -m unittest discover -s tests -t . && cd ..
python -m engcalc test                            # engcalc self-check, ends with RESULT: OK
python bench/tool_eval/run_eval.py --mock
```

Tests use a mock Lemonade server and recorded model answers, so they need no GPU. Development setup and code layout
are in [CONTRIBUTING.md](CONTRIBUTING.md).

---

## MCP server

Benchwright's tools work in any MCP client: Claude Code, OpenCode, Codex, Junie, Cursor or VS Code.

```
benchwright install                   # adds the server to the agents it finds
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
| `calc_search`, `calc_run` | find and run any of the 857 engcalc calculators |
| `bracket_check` | checks a bracket for stress and deflection |
| `design_spec`, `design_run` | read a drone request into a spec, then build it |
| `design_why`, `design_checks`, `design_bom`, `design_explain` | explain a finished run: choices, checks, parts list |
| `design_carts` | build the shop carts for a run |

`benchwright bench off` hides every tool and `benchwright bench on` shows them again (`/bench off` in Claude Code).
Inputs and outputs: [docs/mcp-tools.md](docs/mcp-tools.md).

---

## Examples

Every folder in [examples/](examples/) is a complete package, exactly as a run writes it. Open `00_README.md` in each.

**General path**

| Example | Request | Result |
|---|---|---|
| [general-slingshot](examples/general-slingshot/) | a slingshot | $21.22: printed frame, latex bands, pouch; 40 m/s |
| [general-scanner](examples/general-scanner/) | a 3D scanner for small objects | $151.26: stepper turntable, Pi Zero 2 WH and Camera Module 3, capture script |
| [general-bikehook](examples/general-bikehook/) | a wall-mounted bike hook that holds a 15 kg bike | $16.01: printed hook, screws checked for withdrawal |
| [general-weather](examples/general-weather/) | a WiFi weather station that logs every 5 minutes and runs a week on battery | $59.02: ESP32-C3, BME280, 350 h on a 1200 mAh cell |
| [general-slider](examples/general-slider/) | a motorized camera slider with 60 cm travel for a 1.5 kg camera | $168.16: NEMA 17 belt axis on 2020 rail |
| [general-scale](examples/general-scale/) | a kitchen scale up to 5 kg with 1 g resolution and a display | $57.87: load cell, HX711, LCD, printed pan |

**Drones and ground vehicles**

| Example | Request | Result |
|---|---|---|
| [claw-drone-custom-board](examples/claw-drone-custom-board/) | a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes | $595, 24.2 min, Benchwright's own power board |
| [claw-drone-bought-boards](examples/claw-drone-bought-boards/) | the same, with `--electronics buy` | $575, 24.3 min |
| [camera-drone-300g](examples/camera-drone-300g/) | a drone that carries a 300 g camera for 20 minutes, with GPS | $687, 32.3 min |
| [rc-car-dog-chase](examples/rc-car-dog-chase/) | an RC car that dogs chase in fields, faster than a dog | $469: ARRMA Granite 4X4 V3 with printed dog-safety parts, 68 km/h on grass |

The model answers in every example came from Qwen3.5-4B through Lemonade, and `08_live_run/` in each folder holds the
recorded calls. [examples/](examples/) also has prompts for the photo check, PCB review, CAD and coding roles.

---

## Benchmarks

| Benchmark | What it measures | Results |
|---|---|---|
| Role bake-off (`bench/roles.py`) | every candidate model for every role, on Benchwright's own gates | [bench/roles/roles.md](bench/roles/roles.md) |
| Small models on 8 GB | Qwen3.5-4B, Qwen3.5-2B, Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B running every call | [bench/results/small-models-8gb.md](bench/results/small-models-8gb.md) |
| General-path spread | six unlike requests end to end | [bench/results/general-spread.md](bench/results/general-spread.md) |
| Tool-calling eval (`bench/tool_eval/`) | 40 questions across 14 domains: calculator, inputs and answer | `python bench/tool_eval/run_eval.py` |
| Speed (`bench/speed.py`) | load time, time to first token, tokens per second and memory per model | `python bench/speed.py` |

---

## Documentation

| Page | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | install, pick a profile, first design, reading the outputs |
| [Benchwright inside Lemonade](docs/lemonade-app.md) | `benchwright serve`, and choosing bigger or different models |
| [How it works](docs/how-it-works.md) | the pipeline, roles, models and gates, with real model answers |
| [The general path](docs/general-path.md) | the five stages for any project, blocks, archetypes and part lookups |
| [Ground vehicles](docs/ground-vehicles.md) | the RC car path and its checks |
| [End-to-end run on one machine](docs/laptop-run.md) | the whole pipeline and Lemonade on one machine, with timings |
| [Run on AMD hardware](docs/hardware-run.md) | Windows steps, the eval and load measurements |
| [How to change things](docs/tweaking.md) | profiles, parts, project types, calculators, checks, build book, shops |
| [Calculators](docs/calculators.md) | every calculator a design uses, with formulas and sources |
| [Value sources](docs/value-sources.md) | where every constant, limit, part and price comes from |
| [MCP tools](docs/mcp-tools.md) | every MCP tool, with inputs and outputs |
| [Troubleshooting](docs/troubleshooting.md) | common questions and fixes |
| [Contributing](CONTRIBUTING.md) | development setup, tests, code layout |

## Repository

```
benchwright/          Lemonade client, profiles, router builder, serve, MCP server, CLI
benchwright/design/   the design pipeline: requirements, parts, CAD, boards, wiring, firmware, carts, build book
benchwright/configs/  machine profiles (TOML)
engcalc/              the calculator library (standard library only)
cadforge/             CadQuery rule checks, assembly and exports
forge_interfaces/     shared CAD and PCB interfaces
routers/              collection.router policies per profile
bench/                role bake-off, tool-calling eval, speed benchmark
assets/logo/          the Benchwright logo (SVG and PNG) and the script that draws it
demo/                 demo scripts, videos and the submission builder
docs/                 documentation
examples/             complete design packages
tests/                tests against a mock Lemonade server
```

## License

Apache-2.0. See [LICENSE](LICENSE). Formulas and table data in engcalc carry their sources in every result.
