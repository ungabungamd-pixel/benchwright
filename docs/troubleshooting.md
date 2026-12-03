# Troubleshooting

Each section starts with the message you see, then the cause and the fix. Commands marked "needs Lemonade" talk
to a running Lemonade server.

## Lemonade is not running, or is on another port

`benchwright design` without `--offline` stops at once, with exit code 1:

```
Lemonade is not reachable at http://localhost:13305 (...). Start it, or run with --offline.
```

Other commands (`ask`, `check`, `router install`, `router test`) print the line below; `doctor` prints it after `FAIL` and exits 1:

```
error: Lemonade HTTP 0: cannot reach Lemonade at http://localhost:13305 ([Errno 111] Connection refused). Is Lemonade running? Check with `lemonade status`.
```

Fixes:

- Start Lemonade (on Windows, open the Lemonade app you installed), check it with `lemonade status`, and run
  `benchwright doctor` again.
- If Lemonade listens somewhere else, point Benchwright at it. Either set the environment variable for one shell:

  ```
  export LEMONADE_BASE=http://localhost:8000        # Linux and macOS
  $env:LEMONADE_BASE = "http://localhost:8000"      # Windows PowerShell
  set LEMONADE_BASE=http://localhost:8000           # Windows Command Prompt
  benchwright doctor
  ```

  or set `base` under `[lemonade]` in your own profile (see [tweaking.md](tweaking.md#config-files-and-profiles)).
  Give the address without `/v1` or `/api/v1`; Benchwright adds `/api/v1` itself.
- If your Lemonade needs a key, put it in `LEMONADE_API_KEY` (or the variable your profile's `api_key_env` names).

To work without Lemonade at all, see [No GPU](#no-gpu-or-no-lemonade).

## A model is missing

`benchwright doctor` (needs Lemonade) prints a line per missing model and exits 1:

```
MISS  general  Qwen3.5-9B-GGUF   -> lemonade pull Qwen3.5-9B-GGUF  (or benchwright doctor --fix)
```

Fix: `benchwright doctor --fix` pulls every missing model for the profile. Pass the profile before the command:

```
benchwright -p gpu-8gb doctor --fix
```

`benchwright doctor -p gpu-8gb` fails with `unrecognized arguments`, because `-p` belongs before the command.

A model whose name starts with `user.` is not in Lemonade's own list. Give its role a `pull = "org/repo-GGUF:file"`
line in the profile and `doctor --fix` registers and downloads it.

If `doctor` prints `MISS  router user.Benchwright`, run `benchwright router install`. `design` does not need the
router (unless you pass `--router`); `ask` and `check` do.

If `doctor` warns that Lemonade keeps fewer models loaded than the profile wants, it prints a `note` line with the command
to change that, `lemonade config set max_loaded_models=N`. Without it Lemonade unloads one model to load the next, which
works but is slower.

## A model will not load: "llama-server failed to start" (Windows)

Every `/load` fails with `Lemonade HTTP 500: Failed to load model ...: llama-server failed to start`, and running
`llama-server.exe --version` from `%USERPROFILE%\.cache\lemonade\bin\llamacpp\<backend>\` exits at once with code
`-1073741819` (0xC0000005). Check the Visual C++ runtime:

```
(Get-Item C:\Windows\System32\msvcp140.dll).VersionInfo.FileVersion
```

A 14.2x version is too old for current llama.cpp builds. Install the current Microsoft Visual C++ 2015-2022
redistributable (`winget install Microsoft.VCRedist.2015+.x64`) and load again. On a laptop with an Intel i5-1245U that
took the runtime from 14.28 to 14.52, after which both the CPU and the Vulkan backends started.

## Out of GPU memory

The symptoms are a failed load or a very slow run. In a design run a failed load does not stop the run: the call is
recorded in `model_trace.md` with `load failed: ...` and the rules answer for that step.

Fixes, in order:

1. Use a smaller profile: `benchwright -p gpu-8gb design "..."`, or `design --profile gpu-8gb`. `benchwright profiles`
   marks with `*` the profile that `-p auto` would pick for your card.
2. Close other programs that hold GPU memory.
3. Lower `max_loaded_models` to 1 in your own profile, so only one model is loaded at a time, and match it in
   Lemonade with `lemonade config set max_loaded_models=1`.
4. Put a smaller model in the heavy roles of your own profile (see [tweaking.md](tweaking.md#make-your-own-profile)).
   Leaving a role out makes it use the general model, so fewer different models are loaded.

`benchwright profiles` lists each profile's total model size in GB. A profile needs roughly that much memory plus room
for the context.

## CadQuery or OCP will not install or import

`benchwright design` needs the `cad` extra. Without it the run stops with an import error such as:

```
ModuleNotFoundError: No module named 'shapely'
ModuleNotFoundError: No module named 'cadquery'
```

Fix: install the extra, which pins the versions that work together:

```
python -m pip install -e ".[cad]"
```

The pins are in `pyproject.toml`: `cadquery==2.8.0` and `cadquery-ocp==7.9.3.1.1`. CadQuery 2.8 needs an OCP below
8, so do not upgrade `cadquery-ocp` on its own. If pip cannot find a wheel for `cadquery-ocp`, your Python version
has none; use a Python version that OCP publishes wheels for (a fresh virtual environment is the easiest way).

Everything else (`doctor`, `profiles`, `router`, `ask`, `mcp`, `demo --mock`, engcalc) runs without the `cad`
extra.

## A gate fell back to the rules

Not an error: when a model's answer fails its checks, the rule answer is used and the run goes on. To see why, open
`model_trace.md` in the run's output folder. Each call has a section with what was sent, what came back, and the
checks:

- "Harness: used the model answer" means the model's answer passed every check and was used.
- "Harness: used the rule result" is followed by the checks, each marked PASS or FAIL with a reason (for example
  a copper width more than 25 % away from engcalc's IPC-2221 value, a CadQuery finger that did not build, or an
  ArduPilot parameter outside its range).
- A "Lemonade:" line with `load failed: ...`, or a failed check such as "no review came back", means the model did
  not answer at all: see the Lemonade and memory sections.

The summary table at the top counts "Gated answers used" per role. `events.jsonl` has the same gates as `gate`
lines, for scripts.

What helps: a larger model for that role, or thinking turned on with `BENCHWRIGHT_THINK=1` (slower). Both are
profile or environment changes; see [tweaking.md](tweaking.md).

## A requirement is not met (exit code 4)

The run stops before the build book and writes `requirements_not_met.md`, which names each requirement it missed,
the closest design, and what to change. For example, the request "I want a drone that carries a 300 g camera for 20
minutes, with GPS, for under 450 dollars" with `--offline` stops here: the closest design costs $463.

Fixes: raise the limit in the request, relax another one, or accept the miss with `--allow`:

```
benchwright design "..." --allow REQ-BUDGET
```

`--allow` lets the run finish and write the book. The checks that the miss breaks (here `BUDGET`) still fail, so the
run then exits 2 instead of 4.

## A check failed (exit code 2)

The run finished, but one or more checks are `FAIL` in the live view and in `project_report.pdf`, or a verification
stage fails: the done line ends "not verified", and `verification.md` lists each failing stage with what failed. Each
check line says what was measured and the limit. `design.json` has every check under `checks`.

## A part is "generic, unverified"

No listing the shops returned states every requirement that part was bought for, or passes the block's check. The
parts sheet (`parts.md`) lists every listing screened and the requirement each one failed. Usually the listings leave
a value out: another listing of the same product is searched for it, and when none states it, the part is named with
what it must meet. Try `--shops amazon` or `--shops shop` to compare sources, or teach the listing reader how shops
write that value ([tweaking.md](tweaking.md#a-spec-a-listing-states)).

## Replaying a run

There are two kinds of replay.

Watch a finished run again (no models, no CAD):

```
benchwright replay runs/latest --speed 4
```

It reads `events.jsonl` from the run folder and plays it back in the terminal.

Run the whole pipeline again with the model answers of an earlier live run, without Lemonade:

```
benchwright design "same request" --replay runs/latest/cassette.jsonl -o runs/replayed
```

`cassette.jsonl` is written by every live run. The answers are matched by call name in order, so use the same
request; a call the cassette has no answer for gets the rule answer. Write the replay to another `-o` folder: a live
run starts by writing an empty `cassette.jsonl` into its output folder, so a new live run into the same folder
replaces the old cassette. Copy the cassette somewhere safe before running live again into `runs/latest`.

`benchwright record RUN -o demo.mp4` turns a run into a video and needs `ffmpeg` on PATH; without it you get
`ffmpeg is not on PATH`.

## No GPU or no Lemonade

Two ways to run without models:

```
benchwright design "a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 450 dollars" --offline
```

`--offline` makes the rules answer every model step. Every number still comes from engcalc, and the outputs are the
same set of files.

```
benchwright design "..." --replay path/to/cassette.jsonl
```

`--replay` uses the answers of a run recorded on a machine that had the models (see above).

For the agent tools, `benchwright demo --mock` runs against a built-in mock Lemonade, and `benchwright router test
"PROMPT" --local` shows the routing decision without a server.

## Unknown profile

```
error: no profile 'my-rig'; available: gpu-16gb, gpu-24gb, ...
```

Benchwright looked for `./configs/my-rig.toml` in the directory you ran it from and in the shipped
`benchwright/configs/`. Run from the folder that holds your `configs/`, or pass the file's path:
`benchwright -p path/to/my-rig.toml doctor`. `benchwright profiles` lists only the shipped `gpu-*` and
`strix-halo-128gb` profiles, so your own profile not being in that list is expected.
