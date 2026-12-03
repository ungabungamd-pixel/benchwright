# Benchwright inside Lemonade

Benchwright lives in Lemonade's own model list. Install it once; from then on, whenever Lemonade is open, pick
**benchwright.Benchwright** in its chat and type what you want built. There is no other window to open: the design
runs while you watch, and the answer is the finished package.

```
pip install "benchwright[all] @ https://github.com/ungabungamd-pixel/benchwright/archive/main.zip"
benchwright install
```

```
ok    Lemonade at http://localhost:13305
ok    Qwen3.5-4B-GGUF
ok    3D toolkit (CadQuery)
ok    starts at log-in
ok    Benchwright started on 127.0.0.1:13306
ok    benchwright.Benchwright is in Lemonade's model list

Open Lemonade, pick benchwright.Benchwright in the model list, and describe something to build.
It starts with your computer from now on. Designs are saved in C:\Users\you\benchwright-runs.
To take it out: benchwright uninstall
```

`install` does four things, each once:

1. picks the profile that fits your GPU memory (`-p NAME` to choose one, `-m MODEL` for one model in every role);
2. pulls the profile's models into Lemonade, the first time only (`--no-pull` skips it);
3. adds a log-in entry that starts the Benchwright server in the background, with no window and no administrator
   rights: the per-user Run entry on Windows (started with `pythonw`), a systemd user service on Linux (an XDG
   autostart entry without systemd), a LaunchAgent on macOS;
4. starts that server now, which registers **benchwright.Benchwright** with Lemonade.

The background server logs to `~/.benchwright/serve.log`. `benchwright doctor` says whether it is running and set to
start at log-in. `benchwright uninstall` removes the log-in entry, stops the server and takes
**benchwright.Benchwright** off Lemonade's list; Benchwright and the models stay installed.

To watch the server's log in a console instead, run it there: `benchwright -p gpu-8gb serve`. While the background
server is running, `serve` says so and leaves it be.

## What happens when you type

| You type | Benchwright does |
|---|---|
| a thing to build: "a camera slider under 80 dollars", "design a WiFi weather station" | runs the full pipeline. Its live view (each stage, each model call, each engcalc calculation and check) streams into the chat as the model's thinking, so Lemonade shows it in the collapsible thinking panel. The answer is the package: cost, every requirement with pass or gap, the assembly renders, and links to the build book, the project report, the firmware and the whole zip |
| anything else: "what's PETG good for?" | passes the conversation to the profile's general model on the same Lemonade server and streams its answer back, so the Benchwright entry is a normal chat model too |

The same intent check the MCP server uses (`benchwright/intent.py`) decides which: a request has to name something
physical and ask for it to be made. "What is a stepper motor?" is chat; "build me a stepper-driven turntable" is a
design.

Every model call the pipeline makes goes back to the same Lemonade server, with the profile's models, backend and
context size, exactly as `benchwright design` does. One design runs at a time; a second request while one is running
gets a short "busy" answer.

## How it plugs into Lemonade

Lemonade can serve models from any OpenAI-compatible provider next to its local ones (`lemonade cloud`).
`benchwright serve` is that provider, running on your own machine (`benchwright install` starts it at log-in):

1. It starts an OpenAI-compatible server on `127.0.0.1:13306` (`--port` to change it) with one model, `Benchwright`.
2. It runs `lemonade cloud install benchwright --base-url http://127.0.0.1:13306/v1` and gives Lemonade a fresh
   token with `lemonade cloud auth`. Lemonade then lists `benchwright.Benchwright` in `/api/v1/models`, in the
   chat's model picker and under "Loaded now".
3. Every 30 s it checks the entry is still there, and registers again if Lemonade was restarted.

The chat stays on the machine: the models run in Lemonade here, and the provider listens on `127.0.0.1` only and
answers only requests addressed to a loopback name, so a web page can't reach it by pointing its own hostname at 127.0.0.1. Chat and model calls need
the token it gave Lemonade at start-up; the token travels in a request body, never on a command line. Run files are
served without the token so the chat can show the renders, but every run folder name ends in 16 random hex
characters, so a run's files can only be fetched with its link. The `http://` warning Lemonade prints is about
that local hop.

What a design looks up online: each part's listing in the shops' catalogs (Shop and Amazon, `BENCHWRIGHT_SHOPS`), and
the project's title on Wikipedia to check the sub-assemblies. `--offline` leaves the model out and still looks up
parts; a replay (`benchwright verify --replay`) reads only the listings a run recorded.

Endpoints:

| | |
|---|---|
| `GET /v1/models` | the one model, `Benchwright` |
| `POST /v1/chat/completions` | OpenAI chat, streaming or not; the live view arrives as `reasoning_content`, the package as `content` |
| `GET /runs/<run>/<file>` | a finished run's files, for the images and links in the answer (only files under the runs folder) |
| `GET /health` | up, and whether a design is running |

Runs are saved under `~/benchwright-runs` (`BENCHWRIGHT_RUNS` to change it), one folder per request, the same layout
as `benchwright design -o`.

## Options

`install` takes `-p`, `-m`, `--port`, `--no-pull` and `--dry-run`; `serve` takes:

| | |
|---|---|
| `-p PROFILE` | the machine profile, as for every command (`-p auto` reads your GPU memory) |
| `--port N`, `--host H` | where the provider listens (default `127.0.0.1:13306`) |
| `--evidence` | each design also records the machine, memory and timings in `evidence/`, as `design --evidence` does |
| `--no-register` | serve only, and print the token, to register by hand or from another Lemonade |
| `--log FILE` | write the console to a file (the log-in server uses `~/.benchwright/serve.log`) |
| `BENCHWRIGHT_THINK=1` | let Qwen think before plain chat answers (off by default so short answers stay short) |

To remove the entry from Lemonade: `benchwright uninstall` (or `lemonade cloud uninstall benchwright` for a
`serve` you started yourself).

## Use a bigger or different model

Benchwright works with any chat model Lemonade can serve. Three ways to pick one, from quickest to most control:

**1. Let the profile pick for your machine.** `-p auto` reads your GPU memory and takes the largest profile that
fits. The bigger profiles already use bigger models:

| Profile | Machine | Planner and code roles | Helper |
|---|---|---|---|
| `gpu-8gb` | 8 GB card | Qwen3.5-4B | same |
| `gpu-16gb` | 16 GB card | Qwen3.5-9B | same |
| `gpu-24gb` | 24 GB card | Qwen3.5-9B | Qwen3-4B-Instruct-2507 |
| `gpu-32gb`, `gpu-64gb` | 32 / 64 GB | Qwen3.8-27B | Qwen3-4B-Instruct-2507 |
| `gpu-96gb`, `strix-halo-128gb` | 96 GB, Ryzen AI Max+ 395 with 128 GB | Qwen3.5-122B-A10B | Qwen3-4B-Instruct-2507 |

```
benchwright -p strix-halo-128gb install      # pulls the 122B and the helper, and starts it at log-in
```

**2. One model for every role: `-m`.** Keeps the profile's context size, backend and vision model, and puts the model
you name in every text role:

```
benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF install
```

`BENCHWRIGHT_MODEL` does the same as `-m`; `BENCHWRIGHT_VISION_MODEL` swaps the vision model too (keep a model that
can read images there). The name is any model in `lemonade list`, or one in Lemonade's Models tab. The answer in the
chat says which model designed it.

What fits where (the model's file size against your GPU memory, with the rest in system RAM):

- **Mixture-of-experts models** (names ending `-A3B`, `-A10B`, and gpt-oss) only run a few billion parameters per
  token, so they stay usable when part of the model sits in system RAM. On an 8 GB card with 32 GB of RAM,
  Qwen3.6-35B-A3B (23 GB) and gpt-oss-20b (12 GB) are the realistic step up from the 4B.
- **Dense 27B models** (Qwen3.8-27B, 19 GB) want the whole model in GPU memory: a 24 GB card or more, or Strix Halo.
  They run best with the whole model in GPU memory.
- **122B-class models** (Qwen3.5-122B-A10B, gpt-oss-120b) need about 70 GB or more: Strix Halo with 128 GB or a 96 GB
  card.

A model Lemonade doesn't list can be added from Hugging Face first, then named with `-m`:

```
lemonade pull user.gpt-oss-120b --checkpoint <hugging-face-repo>:<file.gguf> --recipe llamacpp
benchwright -p strix-halo-128gb -m user.gpt-oss-120b install
```

**3. Your own profile.** For a different model per role (a coder model for firmware, a vision model for the
renders), copy a profile from `benchwright/configs/` into a `configs/` folder where you run Benchwright, change the
`model =` lines and `ctx_size`, and pick it with `-p NAME`. Your own profiles win over the shipped ones with the same
name. [How to change things](tweaking.md) has the profile format.

The shipped profiles' model picks come from the role bake-off (`bench/roles/roles.md`). Whichever model you pick,
every number and check comes from engcalc and the rule gates.

## Troubleshooting

- **No benchwright.Benchwright in the list.** Run `benchwright doctor`: it says whether the background server is
  running. Its log, `~/.benchwright/serve.log`, says "registered in Lemonade" once it is in the list. If the
  `lemonade` CLI isn't on PATH, the log gives the two `lemonade cloud` commands to run yourself. Running
  `benchwright install` again restarts it.
- **The first design stays on "[ 1/7] reading the request" for a minute.** Lemonade is loading the model, or the
  general path is looking up parts online for a new kind of project. Later runs start straight away.
- **Checking the context size.** `/api/v1/health` shows `recipe_options.ctx_size` for each loaded model; it matches
  the profile (16384 for `gpu-8gb`). Benchwright reloads a model it finds loaded with a different window.
