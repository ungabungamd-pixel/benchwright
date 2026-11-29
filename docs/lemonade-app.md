# Benchwright inside Lemonade

`benchwright serve` puts Benchwright in Lemonade's own model list. Open Lemonade's chat, pick
**benchwright.Benchwright**, and type what you want built. There is no other window to open and no command to
learn: the design runs while you watch, and the answer is the finished package.

```
benchwright -p gpu-8gb serve
```

```
Benchwright serving Benchwright at http://127.0.0.1:13306/v1 (profile gpu-8gb, model Qwen3.5-4B-GGUF, context 16384)
runs saved in C:\Users\you\benchwright-runs
registered in Lemonade as benchwright.Benchwright
Open Lemonade's chat, pick benchwright.Benchwright, and describe something to build. Ctrl+C stops.
```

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
`benchwright serve` is that provider, running on your own machine:

1. It starts an OpenAI-compatible server on `127.0.0.1:13306` (`--port` to change it) with one model, `Benchwright`.
2. It runs `lemonade cloud install benchwright --base-url http://127.0.0.1:13306/v1` and gives Lemonade a fresh
   token with `lemonade cloud auth`. Lemonade then lists `benchwright.Benchwright` in `/api/v1/models`, in the
   chat's model picker and under "Loaded now".
3. Every 30 s it checks the entry is still there, and registers again if Lemonade was restarted.

Nothing leaves the machine. The provider listens on `127.0.0.1` only, and answers only requests addressed to a
loopback name, so a web page can't reach it by pointing its own hostname at 127.0.0.1. Chat and model calls need
the token it gave Lemonade at start-up; the token travels in a request body, never on a command line. Run files are
served without the token so the chat can show the renders, but every run folder name ends in 16 random hex
characters, so a run's files can only be fetched with its link. The `http://` warning Lemonade prints is about
that local hop.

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

| | |
|---|---|
| `-p PROFILE` | the machine profile, as for every command (`-p auto` reads your GPU memory) |
| `--port N`, `--host H` | where the provider listens (default `127.0.0.1:13306`) |
| `--no-register` | serve only, and print the token, to register by hand or from another Lemonade |
| `BENCHWRIGHT_THINK=1` | let Qwen think before plain chat answers (off by default so short answers stay short) |

To remove the entry from Lemonade: `lemonade cloud uninstall benchwright`.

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
benchwright -p strix-halo-128gb doctor --fix      # pulls the 122B and the helper
benchwright -p strix-halo-128gb serve
```

**2. One model for every role: `-m`.** Keeps the profile's context size, backend and vision model, and puts the model
you name in every text role:

```
benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF doctor --fix
benchwright -p gpu-8gb -m Qwen3.6-35B-A3B-GGUF serve
```

`BENCHWRIGHT_MODEL` does the same as `-m`; `BENCHWRIGHT_VISION_MODEL` swaps the vision model too (keep a model that
can read images there). The name is any model in `lemonade list`, or one in Lemonade's Models tab. The answer in the
chat says which model designed it.

What fits where (the model's file size against your GPU memory, with the rest in system RAM):

- **Mixture-of-experts models** (names ending `-A3B`, `-A10B`, and gpt-oss) only run a few billion parameters per
  token, so they stay usable when part of the model sits in system RAM. On an 8 GB card with 32 GB of RAM,
  Qwen3.6-35B-A3B (23 GB) and gpt-oss-20b (12 GB) are the realistic step up from the 4B.
- **Dense 27B models** (Qwen3.8-27B, 19 GB) want the whole model in GPU memory: a 24 GB card or more, or Strix Halo.
  On a smaller card they run, but slowly.
- **122B-class models** (Qwen3.5-122B-A10B, gpt-oss-120b) need about 70 GB or more: Strix Halo with 128 GB or a 96 GB
  card.

A model Lemonade doesn't list can be added from Hugging Face first, then named with `-m`:

```
lemonade pull user.gpt-oss-120b --checkpoint <hugging-face-repo>:<file.gguf> --recipe llamacpp
benchwright -p strix-halo-128gb -m user.gpt-oss-120b serve
```

**3. Your own profile.** For a different model per role (a coder model for firmware, a vision model for the
renders), copy a profile from `benchwright/configs/` into a `configs/` folder where you run Benchwright, change the
`model =` lines and `ctx_size`, and pick it with `-p NAME`. Your own profiles win over the shipped ones with the same
name. [How to change things](tweaking.md) has the profile format.

The shipped profiles' model picks come from the role bake-off (`bench/roles/roles.md`). A model you pick with `-m` has
not been through it: every number and check still comes from engcalc and the rule gates, so a weaker model gives a
plainer design, not a wrong number.

## Troubleshooting

- **No benchwright.Benchwright in the list.** Check the `serve` console said "registered in Lemonade". If the
  `lemonade` CLI isn't on PATH, `serve` prints the two `lemonade cloud` commands to run yourself.
- **The first design sits on "[ 1/7] reading the request".** Lemonade is loading the model, or the general path is
  looking up parts online for a project it has not seen before. Both take a minute or so the first time.
- **Slow model calls on an 8 GB card.** Check the profile's context size reached Lemonade: `lemonade status` or
  `/api/v1/health` shows `recipe_options.ctx_size` for each loaded model, and it should match the profile (16384 for
  `gpu-8gb`). Benchwright reloads a model it finds loaded with a different window, such as one Lemonade loaded on its
  own from its chat with the model's full window.
