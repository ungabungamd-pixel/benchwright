# Benchwright

**Describe a hardware project in one sentence. Get a build you can check, made on your own machine with AMD Lemonade.**

```
$ benchwright design "a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 600 dollars" --offline
...
  PASS REQ-BUDGET: Total cost: you asked for at most $600 ("under 600 dollars"); this design has $525
  PASS REQ-PAYLOAD: Payload: you asked for at least 150 g ("litter up to 150 g"); this design has room for 170 g
  PASS REQ-FLIGHT-TIME: Flight time: you asked for at least 15 min ("flies 15 minutes"); this design has 27.4 min
DONE: 620 engcalc calculations: sexier variant, $519, 1491 g, 27.3 min
```

**How you check it.** Every calculated value comes from an engcalc calculator, every model answer passes Benchwright's rule gates, and every package lists each part's source, each calculation with its formula, and each check it passed, so you can confirm every part against its own listing before you order.

Benchwright is an open-source hardware project builder. Its first worked example is a drone: from a plain-English request it works out the requirements, sizes
the motors, props and battery, draws every printed part in CAD, lays out a KiCad power board that passes its design
rule checks, plans the wiring, writes the ArduPilot settings, builds one shopping cart per store, and prints a
project report and a step-by-step build book styled like a brick-toy manual. Then it makes a cheaper, a better and a
better-looking variant, scores them, and tells you which it picked and why.

You choose how much it makes and how much you buy: it asks whether to design the circuit board and print the parts
itself, or to use bought boards and send the parts to a service, and takes the cheapest path when you don't mind.
Every run ends with one organized folder and zip: the write-up, the bill of materials and carts, the build book, the
3D files, the board files, the firmware and every calculation.

It runs entirely on your computer. One Lemonade server runs every model, and a machine profile says which model
plays each role, from a 4B model on an 8 GB graphics card to a 122B model on a Ryzen AI Max+ 395 with 128 GB.

The part that makes it trustworthy: **no model decides a number that can be checked.** Small local models are good
at reading a request, planning and writing code, and bad at arithmetic. So every calculated value comes from **engcalc**, a
library of 857 engineering calculators and 126 reference tables, each carrying its formula, valid range and source.
Each model gets one narrow job (read the request, draw a claw finger, pick copper widths, write firmware settings,
score a render), its answer comes back as strict JSON, and a gate of rules checks it. A passing answer is used. A
failing one is logged and the rule result is used instead, so every value in a design rests on a checked answer.
When a budget can't meet the spec, it picks the cheapest design that does and shows the gap.
If it can't meet anything else, it stops and tells you which requirement failed and by how much.

The run above is offline, with no model at all, so anyone can reproduce it. In live runs through Lemonade, with
Qwen3.5-4B answering every text call on a rented cloud GPU capped at 8 GB, "a sleek drone with a claw that picks up
litter up to 200 g, with GPS, for 15 minutes, under 500 dollars" came out at $595 of parts and 24.2 minutes of flight
with Benchwright's own power board, or $575 and 24.3 minutes with bought boards. The camera drone (300 g for 20
minutes under $450) came out at $687 and 32.3 minutes with bought boards. Those budgets were
tighter than the parts allow, so each run built the cheapest design that meets the payload, flight time and GPS and
showed the gap: with motors matched to their props, nothing in the catalog does it for less.
Qwen3.5-2B, Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B, run the same way, gave exactly the same three designs. The
three [examples](examples/) are the 4B's answers replayed on the current code (`--replay`), with the recorded calls
and Lemonade version in each.

It is not only for drones. "A small RC car toy, remote controlled or autonomous, made from commercially available
parts, that dogs chase in fields; it has to be faster than a dog" goes down a ground-vehicle path: with no budget
given, it picks the cheapest bought truck that does the job (an ARRMA Granite 4X4 V3, $469 with battery, charger and
printed dog-safety parts, 68 km/h on grass against a 53 km/h target) after ruling out three cheaper ones, and says
which rules decided it. See [Ground vehicles](docs/ground-vehicles.md) and the
[RC car example](examples/rc-car-dog-chase/00_README.md).

Anything else goes down the general path, the same five stages for every project: break it into sub-assemblies
(checked against sources online), list each one's parts and what they do, size and choose the parts with engcalc,
draw the enclosure or frame in CadQuery around the chosen parts' real dimensions, and review the CAD with hard
geometry checks and a vision score. The model's only job there is to translate the request into tool calls: which
blocks, and each block's arguments, every number gated by unit and bounds; the tools do everything else, the same way
every time. A part the catalog lacks is looked up once at shops that publish structured product data and checked
spec by spec, or named on the bill as the spec to buy. Six unlike requests, run live with Qwen3.5-4B:

| Request | Cost | Requirements met |
|---|---|---|
| a slingshot | $21.22 | 2 of 2 |
| a 3D scanner for small objects | $151.26 | 7 of 7 |
| a wall-mounted bike hook that holds a 15 kg bike | $16.01 | 3 of 3 |
| a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week | $59.02 | 7 of 7 |
| a motorized camera slider with 60 cm travel for a 1.5 kg camera | $168.16 | 5 of 5 |
| a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display | $57.87 | 7 of 7 |

Each is a full package in [examples](examples/) (`general-*`), with what came out and what each still leaves to the
builder in [bench/results/general-spread.md](bench/results/general-spread.md). See
[The general path](docs/general-path.md).

Those live runs split the work across two computers: the pipeline on one, Lemonade on the rented card. For a run with
the pipeline and every model on one machine, with its own record of the machine, peak RAM and each call's timing, see
[End-to-end run on one machine](docs/laptop-run.md).

## Documentation

| Page | What's in it |
|---|---|
| [Benchwright inside Lemonade](docs/lemonade-app.md) | `benchwright serve`: pick benchwright.Benchwright in Lemonade's own chat and type what to build |
| [End-to-end run on one machine](docs/laptop-run.md) | `design --evidence`: the whole pipeline and Lemonade on one machine, with peak RAM and timings |
| [The general path](docs/general-path.md) | any other project: the five stages, the tool calls the model fills, one-time part lookups, the learned formula table |
| [Ground vehicles](docs/ground-vehicles.md) | the RC car path: the checks, the rules added for cars, the no-budget rule, the assumptions |
| [Getting started](docs/getting-started.md) | install Lemonade and Benchwright, pick a profile, run a first design, read the outputs |
| [How it works](docs/how-it-works.md) | the pipeline, the roles and models, the gates, with real model answers from the bake-off |
| [Value sources](docs/value-sources.md) | where every constant, limit, part and price comes from, and which are assumptions |
| [Calculators](docs/calculators.md) | every engcalc calculator a design uses: formula, sources, the check it feeds; plus all 168 electrical calculators you can call yourself |
| [How to change things](docs/tweaking.md) | profiles and model picks, the parts catalog, new calculators and checks, the build book, shops |
| [MCP tools](docs/mcp-tools.md) | every tool the MCP server exposes, with inputs and outputs |
| [Troubleshooting](docs/troubleshooting.md) | common failures and what to do |
| [Contributing](CONTRIBUTING.md) | dev setup, tests, code layout |
| [Bake-off results](bench/roles/roles.md) | every model tried for every role, and why each profile looks the way it does |

## What you get from one run

- **Build book** (PDF, HTML and one picture per page): parts laid out per step in rotating colours, the tools for
  each step, beginner skill pages (soldering, XT60, heat-shrink, threadlocker, props) and safety notes.
- **CAD:** every printed part as STEP and STL, plus iso, side, top and exploded renders.
- **Boards:** a KiCad power board (the motors run on bought ESCs), with Gerbers, JLCPCB BOM and placement files, schematic and
  layout PDFs, and a board review against engcalc's IPC-2221 widths.
- **Firmware:** ArduPilot parameters for this exact wiring.
- **Carts** (`--carts`): one cart per shop. Online, `benchwright carts fetch` opens each link without signing in and checks the items; the example carts were planned offline, and `benchwright carts fetch` checks each link live. Benchwright never signs in or buys.
- **Report and traces:** `project_report.pdf`, `calculations.md` (every calculation), `model_trace.md` (every model
  call, answer and check), and `events.jsonl` to replay or record the run as a video.

## How it works

```mermaid
flowchart LR
    U[One sentence] --> S[Requirements]
    S --> D[Airframe, claw, propulsion, power, layout]
    D --> B[CAD parts, power board, wiring, firmware]
    B --> V{Checks}
    V -->|fail| D
    V -->|pass| X[Variants: cheaper, better, sexier]
    X --> O[Build book, report, carts]
    D & B -.->|each role's question| L[Lemonade: the profile's model for that role]
    L -.->|JSON answer| G{Gate}
    G -.->|pass: model's answer<br/>fail: rule result| D
    D & B & V -.-> E[(engcalc<br/>857 calculators<br/>126 cited tables)]
```

[docs/how-it-works.md](docs/how-it-works.md) walks through one call end to end and shows what the gates did with
real answers.

### What it uses in Lemonade

| Lemonade feature | Benchwright use |
|---|---|
| `/load`, `/unload`, `max_loaded_models` | per-role model loads in a design run; the profile keeps one or two models resident |
| `/chat/completions` with a `json_schema` response format | every role's answer comes back as strict JSON for its gate |
| Tool calling on `/chat/completions` | engcalc's `calc_search` and `calc_run` reach all 857 calculators through two small schemas that a 4B model handles |
| `collection.router` policies (`POST /api/v1/pull`) | `routers/*.json`, one per profile, for `ask`, `check` and `design --router`: image to vision, PCB to the PCB model, code to the coding model, CAD to the mechanical model, else the general model; an LLM-router variant (`*.llm.json`) too |
| `x-lemonade-route`, `route_trace`, `POST /api/v1/routing/validate` | every routed step logs which rule fired; `benchwright router test "..."` shows the decision before you run it |
| Vision models | scoring renders in a design run; reading dimensions off a drawing or photo in `benchwright check` |
| `/stats`, `/system-stats`, `/health` | timings and memory in every trace, `bench/speed.py`, and `benchwright doctor` |

### Machine profiles

`benchwright/configs/*.toml` say which model plays which role. `-p auto` picks the largest profile that fits your GPU
memory, and without `-p` it uses `gpu-24gb`; drop your own in `./configs/`. Each profile was picked from a bake-off on
Benchwright's own gates ([how the harness works with each model](docs/how-it-works.md), [results](bench/roles/roles.md)).

| profile | general, mechanical, PCB, coding, vision | helper (small reads) | resident | tested |
|---|---|---|---|---|
| `gpu-8gb` (RX 7600) | Qwen3.5-4B | same | one, ~3.6 GB | roles measured |
| `gpu-16gb` (RX 9070 XT) | Qwen3.5-9B | same | one, ~6.9 GB | roles measured |
| `gpu-24gb` (default: RX 7900 XTX) | Qwen3.5-9B | Qwen3-4B-Instruct | two, ~9.4 GB | roles measured |
| `gpu-24gb-single` | Qwen3.8-27B | same | one, ~18.8 GB | roles measured |
| `gpu-32gb` (W7800) | Qwen3.8-27B | Qwen3-4B-Instruct | two, ~21 GB | roles measured |
| `gpu-64gb` | Qwen3.8-27B | Qwen3-4B-Instruct | two, ~21 GB, rest for context | roles measured |
| `gpu-96gb` | Qwen3.5-122B-A10B | Qwen3-4B-Instruct | two, ~80 GB | picked from published results |
| `strix-halo-128gb` (Ryzen AI Max+ 395) | Qwen3.5-122B-A10B on ROCm or Vulkan | Qwen3-4B-Instruct, on the NPU with `--npu` | two, ~80 GB | picked from published results |
| `tiny` | Qwen3.5-0.8B | same | one, <1 GB | smoke tests only |

"Roles measured" means each role's model was tested on Benchwright's gates through Lemonade on a rented 48 GB
cloud GPU (2026-11-28). On AMD the profiles use ROCm where it's installed and
Vulkan everywhere else, and `--npu` moves the helper to a Ryzen AI NPU.

What the bake-off found:

- Every model planned, read weights and scored renders correctly, so the smallest that fits does those jobs.
- Copper widths, ArduPilot settings and the claw finger come from engcalc, the wiring rules and the parametric jaw,
  so a 4B model on an 8 GB card finishes the whole design.
- On a 24 GB card the 9B mix passed the same checks as the single 27B except one claw finger, so the mix is the
  default there. The specialists tried and dropped (a CadQuery-tuned 7B, MiniCPM-V, LFM3, Qwen3-Coder-30B) are in
  the results.

## Quick start

The full walkthrough is in [docs/getting-started.md](docs/getting-started.md).

1. Install [Lemonade Server](https://lemonade-server.ai) and start it; `lemonade status` should show it on port 13305.
2. Get Benchwright (Python 3.11 to 3.14):

   ```
   git clone https://github.com/ungabungamd-pixel/benchwright
   cd benchwright
   python -m pip install -e ".[cad,mcp]"
   ```

3. Pull the models for your profile and check Lemonade can serve them (the default, `gpu-24gb`, uses Qwen3.5-9B and
   Qwen3-4B-Instruct-2507):

   ```
   benchwright doctor --fix
   ```

   Use another profile with `-p` before the command, for example `benchwright -p gpu-8gb doctor --fix`, or any
   Lemonade model in every role with `-m`, for example `benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF doctor --fix`
   ([which models fit where](docs/lemonade-app.md#use-a-bigger-or-different-model)).

4. Design something, from one sentence:

   ```
   benchwright design "a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 450 dollars"
   ```

   No GPU or Lemonade yet? Add `--offline` and the rules decide every step.

   Or do it from Lemonade's own chat: run `benchwright serve`, pick **benchwright.Benchwright** in Lemonade's model
   list, and type the request there. The run streams into the chat and the answer is the finished package with its
   renders and files ([docs/lemonade-app.md](docs/lemonade-app.md)).

5. Play it back, make a video, and put the tools in your coding agent:

   ```
   benchwright replay runs/latest --speed 4        # play the run back in the terminal
   benchwright record runs/latest -o demo.mp4      # sped-up video with renders and build book pages (ffmpeg)
   benchwright install                             # adds the MCP server to Claude Code, OpenCode, Codex, Junie
   ```

## Ask engineering questions

The same calculators answer questions and check drawings, and each calculated number names its calculator and source:

```
$ benchwright check examples/photo-check/bracket.png
FAIL: Aluminum 6061-T6 bracket, 40 mm x 5 mm section, 120 mm long, 150 N at the tip: bending stress 108 MPa,
safety factor 2.5556 on yield (need 2), tip deflection 3.0096 mm (limit L/100 = 1.2 mm). Fails: deflects more
than the limit.
Trace:
  calc_run(mechanics_solids.beam_cantilever_point_load: ...) -> m_max=18 N*m, delta_tip=3.0096 mm   [Gere, Roark]
  calc_run(mechanics_solids.bending_stress: ...) -> stress=108 MPa                                    [Gere]
  calc_run(mechanics_solids.yield_safety_factor_ductile: ...) -> n_von_mises=2.5556                   [Shigley]
```

```
benchwright ask "What tightening torque for a zinc-plated M8 bolt at 12 kN preload?"
```

No Lemonade yet? `python demo/run_demo.py --mock` runs this flow against a built-in fake server with scripted model
turns and real engcalc numbers.

## Use the tools from any MCP client

```
benchwright mcp                    # stdio
benchwright mcp --http --port 8765 # Streamable HTTP at http://127.0.0.1:8765/mcp
```

```json
{ "mcpServers": { "engcalc": { "command": "benchwright", "args": ["mcp"] } } }
```

It stays quiet in normal chat. At first the agent sees one tool, `design_hardware(request)`; it checks the message is
a request to design something physical (a deterministic intent check) and builds nothing for plain chat. After a design
runs, the other tools appear: `calc_search`, `calc_run`, `bracket_check`, `design_spec`, `design_run`, `design_why`,
`design_carts`, `design_checks`, `design_bom`, `design_explain`. `benchwright bench off` switches every tool off
(`/bench off` in Claude Code after `benchwright install`), `benchwright bench on` back on. Inputs and outputs for each are
in [docs/mcp-tools.md](docs/mcp-tools.md).

## Benchmarks

**Role bake-off** (`bench/roles.py`, `bench/role_box.py`): every candidate model for every role, run through Lemonade
against the same gates a design run uses. Results and every answer are in `bench/roles/`.

**Tool-calling eval** (`bench/tool_eval/`): 40 plain-English questions across 14 engineering domains, with expected
answers computed by engcalc. Each case is graded on the calculator picked, the inputs, and the final number.

```
python bench/tool_eval/run_eval.py                         # through the Router
python bench/tool_eval/run_eval.py --model Qwen3.5-4B-GGUF # one model for every case
```

**Speed** (`bench/speed.py`): load time, time to first token, tokens/s and memory for each model in a profile.

### Results

- Role bake-off: run through Lemonade 2026.48.3 on a rented 48 GB cloud GPU, 2026-11-28. Summary above, tables in
  [bench/roles/roles.md](bench/roles/roles.md).
- Live 8 GB runs, 2026-11-28: five models, Qwen3.5-4B, Qwen3.5-2B, Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B, each
  answered every text call in its own run of the three example requests, through Lemonade 2026.48.3 on a rented cloud
  GPU capped at 8 GB; peak use was 4858 MiB. Model calls were relayed to that machine from a separate computer; the 4
  vision calls per run were not sent and were scored by rule. Every model gave the same three designs: claw drone
  $595, 24.2 min (own board) or $575, 24.3 min (bought boards); camera drone $707 with its own board, or $687 with the
  bought boards the example package uses. Each is the cheapest design that meets payload, flight time and GPS, with its gap to
  the budget shown. The smallest models misread parts of the request (a payload of 0, no budget, a "racing" label) and the
  guard dropped or replaced those answers. In every run the claw, firmware and board-review values came from the rules
  ([bench/results/small-models-8gb.md](bench/results/small-models-8gb.md)). Files in [examples/](examples/).
- An earlier live claw-drone run with Qwen3.8-27B on a 48 GB card, on older code, came out at $405 and 15.8 min. The design
  code has changed since, so its numbers aren't comparable with the runs above.
- Tool-calling eval: the harness is checked in CI, where a scripted perfect model must score 40/40.
  [Run on an AMD machine](docs/hardware-run.md) records the same eval and load measurements on one box.

## Repository

```
benchwright/          the agent: Lemonade client, profiles, router builder, tool loop, vision check, MCP server, CLI
benchwright/design/   the design pipeline: requirements, propulsion, CAD, boards, wiring, firmware, carts, build book
benchwright/configs/  machine profiles (TOML)
engcalc/              the calculator library (standard library only); see engcalc/README.md
cadforge/             CadQuery rule checks, assembly and exports carried over from carrier-forge (the drone parts are drawn in benchwright/design)
forge_interfaces/     shared CAD and PCB interfaces
routers/              generated collection.router policies per profile
bench/                role bake-off, tool-calling eval, speed benchmark
demo/                 demo script, shot list, runnable mock demo
docs/                 the documentation above
examples/             three complete drone designs and one RC car (every file), plus photo check, PCB, CAD and coding prompts
tests/                tests against a mock Lemonade server and fake model answers
```

## Scope (v0.1)

- Project types: drones and bought RC trucks on their own paths, and any other project on the general path, through
  the block types in [The general path](docs/general-path.md). There is no block yet for some things (an electrical
  generator, for one): such a request is built from the blocks that exist, so read the breakdown table in its report.
- A part the catalog lacks is looked up once at shops with structured product data; when none passes, the bill names
  the spec to buy, unpriced.
- Board copper widths and firmware parameters come from engcalc and the wiring rules.
- engcalc's property tables give typical values unless marked minimum, for design estimates.
  [Value sources](docs/value-sources.md) marks every value that rests on an assumption.
- `benchwright lookup` and `benchwright carts` refresh shop prices.
- Before ordering board assembly, confirm the pick-and-place rotations in the fab's preview.
- The photo check reads a rectangular cantilever with an end load.

## License

Apache-2.0. See `LICENSE`. Formulas and table data in engcalc carry their sources in every result.
