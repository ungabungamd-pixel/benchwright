# Getting started

This page takes you from nothing to a finished drone design on your own machine: install Lemonade and Benchwright,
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
git clone https://github.com/ungabungamd-pixel/benchwright
cd benchwright
python -m pip install -e ".[cad,mcp]"
```

The agent and engcalc use only the standard library. The `cad` extra adds CadQuery and the mesh tools for the CAD
parts, renders and build book; `mcp` adds the MCP server. Without `cad` you can still use `ask`, `check` and the
calculators.

## 3. Pick a profile

A profile says which model plays each role. See them all with:

```
benchwright profiles
```

| Your machine | Profile | Models |
|---|---|---|
| 8 GB card (RX 7600) | `gpu-8gb` | Qwen3.5-4B for every role |
| 16 GB card (RX 9070 XT) | `gpu-16gb` | Qwen3.5-9B for every role |
| 24 GB card (RX 7900 XTX) | `gpu-24gb`, the default | Qwen3.5-9B, plus Qwen3-4B-Instruct for small reads |
| 32 GB or more | `gpu-32gb`, `gpu-64gb` | Qwen3.8-27B, plus Qwen3-4B-Instruct |
| 96 GB | `gpu-96gb` | Qwen3.5-122B-A10B, plus Qwen3-4B-Instruct |
| Ryzen AI Max+ 395, 128 GB | `strix-halo-128gb` | the same, with `--npu` for the helper on the NPU |
| no GPU | none, use `--offline` | rules only |

`-p auto` picks the largest profile that fits your GPU memory. Put the profile before the command:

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
benchwright design "a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 450 dollars"
```

The live view walks through 11 stages: reading the request; choosing the airframe and sizing the claw; sizing the
propulsion (looping until the mass settles); power and control; placing everything; the power
board; arms, plates and wiring; mass, balance and clearances; printability, bill of materials and firmware; the
cheaper, better and sexier variants; and the assembly instructions. Every
calculation prints as it runs (`--quiet` hides them). It ends with a line like:

```
DONE: 1165 engcalc calculations: cheaper variant, $339, 1069 g, 15.3 min
```

That one is from `--offline`, where no model is called and the rules decide every step. It is a good first run if
Lemonade isn't set up yet, and it is what the tests use.

If the design can't meet everything you asked for, it stops (exit code 4) and says which requirement failed and by
how much. To accept a miss on purpose, name it: `--allow REQ-BUDGET`. The report then says you did.

**Build or buy.** Before the run, Benchwright asks whether you want it to design the circuit board and print the
parts, or to use bought boards and send the parts out. Press Enter for the cheapest path that meets the request.
The flags below answer it ahead of time, and so do words in the request ("no custom pcb", "I have no printer").
The report and the requirements trace say which path was taken and why.

Other useful options (`benchwright design --help` lists them all):

| Option | What it does |
|---|---|
| `-o DIR` | where to write the run (default `runs/latest`) |
| `--offline` | no model, rules only |
| `--replay CASSETTE` | answer from a recorded run's `cassette.jsonl`, so you can repeat a run without a GPU |
| `--router` | send every call through the Lemonade Router instead of per-role loads |
| `--electronics custom\|buy` | custom: Benchwright designs the power board; buy: bought modules only, no custom PCB |
| `--mechanical print\|service` | print the parts yourself, or get a quote list to send the files to a print or machining service |
| `--carts [DIR]` | build one checked cart per shop (needs the web; never signs in or buys); with DIR, use carts fetched elsewhere |
| `--no-optimise`, `--no-manual` | skip the variants or the build book to save time |
| `--json` | print a JSON summary instead of the live view |
| `--npu` | run the helper role on a Ryzen AI NPU (Windows) |

## 5. Read the outputs

Every run ends with one folder ready to send, `benchwright_<request>/`, and the same thing zipped next to it:

| Folder | What's in it |
|---|---|
| `00_README.md` | the request, what came out, which models made it, where everything is |
| `01_writeup/` | project report, design record, variants |
| `02_bom/` | `bom.csv`, carts, distributor and print-service lists |
| `03_assembly/` | the build book, PDF and HTML |
| `04_3d/` | STEP and STL for every part, renders |
| `05_electronics/` | Gerbers, JLCPCB files, schematics, KiCad boards, board report (or what to buy on the bought path) |
| `06_firmware/` | ArduPilot parameters |
| `07_calculations/` | every calculation and every model call |

The full run folder has more (all variants, events for replay). It looks like this (`runs/latest/` by default):

| Path | What it is |
|---|---|
| `manual/build_book.pdf` | the step-by-step build book, also as `index.html` and one PNG per page |
| `project_report.pdf` | the design report: requirements, choices and why, checks, costs |
| `design.json` | the whole design as data |
| `calculations.md`, `calculations.jsonl` | every engcalc calculation: calculator, inputs, outputs |
| `model_trace.md` | every model call: role, model, request, answer, each gate check, and whether the model or the rule was used |
| `events.jsonl` | the run as it happened, for `benchwright replay` and `benchwright record` |
| `variants.json` | the variants scored (base, cheaper, better, sexier) and which was chosen |
| `renders/` | iso, side, top and exploded renders of the assembly |
| `<variant>/<material>/cad/` | every printed part as STEP and STL |
| `<variant>/<material>/board/` | the KiCad power board (`.kicad_pcb`), its netlist and a picture |
| `<variant>/<material>/fab/` | Gerbers, JLCPCB BOM and placement files, schematic and layout PDFs, the board review |
| `<variant>/<material>/firmware/ardupilot.param` | ArduPilot parameters for this wiring |

With `--carts` the run also has `carts.md` and `carts.json`: one cart per shop. Online, each link is opened without signing in and its items checked; offline, the links are unchecked.

## 6. Replay, record and share

```
benchwright replay runs/latest --speed 4      # play the run back in the terminal
benchwright record runs/latest -o demo.mp4    # a sped-up video with renders and build book pages (needs ffmpeg)
```

## 7. Use the tools from a coding agent

```
benchwright install --dry-run     # shows what it would add
benchwright install               # adds the MCP server to Claude Code, OpenCode, Codex and Junie
```

The tools are listed in [mcp-tools.md](mcp-tools.md).

## Next

- [How it works](how-it-works.md): the roles, the gates and real model answers.
- [Value sources](value-sources.md): where every number and limit comes from.
- [Calculators](calculators.md): every formula a design runs, its sources and the check it feeds.
- [How to change things](tweaking.md): profiles, parts, checks, the build book and shops.
- [Troubleshooting](troubleshooting.md).
