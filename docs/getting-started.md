# Getting started

This page takes you from nothing to a finished design on your own machine: install Lemonade and Benchwright,
pick a profile, run a design, and read what comes out. About 20 minutes plus model downloads.

## 1. Install Lemonade

Benchwright talks to [Lemonade Server](https://lemonade-server.ai), AMD's local model server. Install it for your
system from its site (on Windows, the MSI installer) and start it. Check that it is running:

```
lemonade status
```

Benchwright expects it at `http://localhost:13305` (the `[lemonade] base` key in every profile). If you set an API
key in Lemonade, put it in the `LEMONADE_API_KEY` environment variable.

On AMD hardware Lemonade's llama.cpp backend runs on ROCm where ROCm is installed and on Vulkan everywhere else; the
profiles set `llamacpp_backend = "auto"` for that. On a minimal Linux install Lemonade needs `xz-utils` to
unpack its llama.cpp backends (`apt install xz-utils`).

## 2. Install Benchwright

Python 3.11 to 3.14 (3.12 is what the examples used; CadQuery has no Windows builds past 3.14).

```
pip install "benchwright[all] @ https://github.com/ungabungamd-pixel/benchwright/archive/main.zip"
benchwright install
```

`benchwright install` picks the profile that fits your GPU, pulls its models into Lemonade, installs the 3D toolkit
(the `cad` extra: CadQuery and the mesh tools) into the same Python when it is missing, adds
**benchwright.Benchwright** to Lemonade's model list and starts Benchwright at every log-in, so it is there whenever
you open Lemonade. Pick it in Lemonade's chat and describe something to build. `benchwright uninstall` takes it out.
The rest of this page is for the terminal and for choosing your own profile.

To work on the code, clone it and install it editable instead:

```
git clone https://github.com/ungabungamd-pixel/benchwright
cd benchwright
python -m pip install -e ".[all]"
```

The agent and engcalc use only the standard library. The `cad` extra adds CadQuery and the mesh tools for the CAD
parts, renders and build book; `mcp` adds the MCP server; `amazon` adds Playwright to read Amazon's pages; `all` is
the three. Without `cad` you can still use `ask`, `check` and the calculators; `benchwright install` adds it, and
`benchwright doctor` says whether it is there.

## 3. Pick a profile

A profile says which model plays each role. See them all with:

```
benchwright profiles
```

| Your machine | Profile | Models |
|---|---|---|
| 8 GB card (RX 7600) | `gpu-8gb` | Qwen3.5-4B for every role |
| 16 GB card (RX 9070 XT) | `gpu-16gb` | Qwen3.5-9B for every role |
| 24 GB card (RX 7900 XTX) | `gpu-24gb` | Qwen3.5-9B, plus Qwen3-4B-Instruct for small reads |
| 32 GB or more | `gpu-32gb`, `gpu-64gb` | Qwen3.8-27B, plus Qwen3-4B-Instruct |
| 96 GB | `gpu-96gb` | Qwen3.5-122B-A10B, plus Qwen3-4B-Instruct |
| Ryzen AI Max+ 395, 128 GB | `strix-halo-128gb` | the same, with `--npu` for the helper on the NPU |
| no GPU | none, use `--offline` | rules only |

Without `-p`, every command picks the largest profile that fits your GPU memory (`-p auto`). To choose one, put it before the command:

```
benchwright -p gpu-8gb doctor
```

Then let `doctor` pull what the profile needs and check that Lemonade can serve it:

```
benchwright doctor --fix
```

`doctor` prints `FAIL ... Is Lemonade running?` if it can't reach Lemonade. See
[troubleshooting](troubleshooting.md) for that and other failures.

## 4. Run your first design

```
benchwright design "a wall-mounted bike hook that holds a 15 kg bike"
```

The live view walks through 7 stages: reading the request; the sub-assemblies, checked against sources; the parts
and what each does; actuators, sensors, controller and power; the enclosure and frame in CadQuery; geometry checks
and the vision review; and the report, build book, wiring and firmware. Every calculation prints as it runs
(`--quiet` hides them). It ends with a line like:

```
DONE: 62 engcalc calculations, $4.67, every stated requirement met
```

That one is from `--offline`, where no model is called and the rules decide every step. It is a good first run if
Lemonade isn't set up yet, and it is what the tests use.

Any project takes the same path, from a hook or a scale to a drone:

```
benchwright design "a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes"
```

Here the request's words call for lift, navigation and a gripper; the rules add a radio control link, a controller
and power. The lift block designs each standard propeller class and pack voltage with real listings and keeps the
cheapest that passes, and the firmware folder gets the flight controller's settings.

If the design can't meet everything you asked for, it still builds the closest design, writes
`requirements_not_met.md` saying which requirement failed and by how much, and exits with code 4. A failed check
or a verification stage that fails (`verification.md`) gives exit code 2.

**Verification.** Every design is verified stage by stage for each sub-assembly (requirements, sizing, parts, fit,
electrical, mechanical, firmware, record) in `verification.md`, with a `design_review.md` to sign it off.
`benchwright verify <run>` exits 1 when a design does not pass, for CI ([details](hardware-ci.md)).

**Parts.** Every bought part is a specific in-stock listing from Shop's catalog or Amazon, looked up live, with the
value the listing states for each requirement; only standard fasteners and stock material come from the stock file.
`--shops shop` or `--shops amazon` limits the sources. Amazon pages are read in a browser (install
`playwright` and have Microsoft Edge, or run `python -m playwright install chromium`); if Amazon shows a robot check,
the run pauses until you clear it in the window it opens. Benchwright never signs in or buys.

Other useful options (`benchwright design --help` lists them all):

| Option | What it does |
|---|---|
| `-o DIR` | where to write the run (default `runs/latest`) |
| `--offline` | no model, rules only |
| `--replay CASSETTE` | answer from a recorded run's `cassette.jsonl` (and its `lookups.jsonl`), so you can repeat a run without a GPU or the web |
| `--router` | send every call through the Lemonade Router instead of per-role loads |
| `--shops LIST` | `shop`, `amazon` or both (default `shop,amazon`) |
| `--evidence` | record the machine, peak memory and every call's timing in `evidence/` |
| `--quiet` | hide the engcalc lines in the live view |
| `--json` | print a JSON summary instead of the live view |
| `--npu` | run the helper role on a Ryzen AI NPU (Windows) |

## 5. Read the outputs

Every run ends with one folder ready to send, `benchwright_<request>/`, and the same thing zipped next to it:

| Folder | What's in it |
|---|---|
| `00_README.md` | the request, what came out, which models made it, where everything is |
| `01_writeup/` | project report (PDF and Markdown), design record, and `requirements_not_met.md` when there is a gap |
| `02_bom/` | `parts.md` (each picked part with shop, link, price, read date and the specs that matter), `bom.csv`, and `carts.md` with the page each price came from |
| `03_assembly/` | the build book PDF |
| `04_3d/` | STEP and STL for every printed part, renders |
| `05_electronics/` | the wiring sheet: every connection and the power rails |
| `06_firmware/` | a microcontroller sketch, or the flight controller's settings (`ardupilot.param` or `betaflight_cli.txt`) and `setup.md` |
| `07_calculations/` | every calculation and every model call |

Folders a project has no use for (no electronics, no firmware) are left out.

`parts.md` gives two totals: the cost to build, and the cost to run it, for items you need to use the build (a
radio transmitter, a battery charger), listed apart so you can skip any you already own. Amazon parts get one
add-to-cart link; you open it signed in and confirm.

The full run folder has more. It looks like this (`runs/latest/` by default):

| Path | What it is |
|---|---|
| `manual/build_book.pdf` | the step-by-step build book, with one picture per step |
| `project_report.pdf`, `report.md` | the design report: requirements, choices and why, checks, costs |
| `parts.md` | the parts list described above |
| `design.json` | the whole design as data |
| `calculations.md`, `calculations.jsonl` | every engcalc calculation: calculator, inputs, outputs |
| `model_trace.md` | every model call: role, model, request, answer, each gate check, and whether the model or the rule was used |
| `events.jsonl` | the run as it happened, for `benchwright replay` and `benchwright record` |
| `lookups.jsonl` | every shop search and product page the run read, in order, for an identical replay |
| `cassette.jsonl` | every model answer in a live run, for `--replay` |
| `renders/` | iso, front, top and exploded renders of the assembly, and one per printed part |
| `cad/` | every printed part as STEP and STL |
| `wiring.md`, `firmware/` | the wiring sheet and the firmware |

## 6. Replay, record and share

```
benchwright replay runs/latest --speed 4      # play the run back in the terminal
benchwright record runs/latest -o demo.mp4    # a sped-up video with renders and build book pages (needs ffmpeg)
```

## 7. Use the tools from a coding agent

```
benchwright install --target claude --dry-run   # shows what it would add
benchwright install --target claude             # adds the MCP server to Claude Code (or opencode, codex, junie)
```

The tools are listed in [mcp-tools.md](mcp-tools.md).

## Next

- [How it works](how-it-works.md): the roles, the gates and real model answers.
- [Value sources](value-sources.md): where every number and limit comes from.
- [Calculators](calculators.md): every formula a design runs, its sources and the check it feeds.
- [The design path](general-path.md): the stages, blocks, function rules, the lift block and the part picker.
- [How to change things](tweaking.md): profiles, blocks, function and role rules, calculators, checks and the build book.
- [Troubleshooting](troubleshooting.md).
