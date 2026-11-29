# Lemonade Developer Challenge entry

**Project:** Benchwright

**One line:** Describe a hardware project in one sentence and get a build you can check (CAD, a KiCad power board, wiring,
firmware, shop carts and a step-by-step build book), designed on your own machine with AMD Lemonade.

**How you check it.** Every calculated value comes from an engcalc calculator, every model answer passes Benchwright's rule gates, and every package lists each part's source, each calculation with its formula, and each check it passed, so you can confirm every part against its own listing before you order.

**Description:** the text in [docs/submission-overview.md](docs/submission-overview.md) (about 570 words), ready to
paste into the form.

**How it uses Lemonade:**
- One Lemonade server runs every model; per-role `/load` and `/unload` with `max_loaded_models` keep one or two
  models resident per machine profile, from an 8 GB card to Strix Halo 128 GB (ROCm, Vulkan, NPU helper with `--npu`)
- `/chat/completions` with a `json_schema` response format for every role's answer, which a gate of rules then checks
- Tool calling for engcalc's `calc_search` and `calc_run` (857 cited calculators, 126 tables)
- `collection.router` policies per profile, with `x-lemonade-route` / `route_trace` logged and `/routing/validate`
  behind `benchwright router test`
- Vision models scoring renders and reading drawings; `/stats` and `/system-stats` in every trace

**Who it's for:** makers, students and engineers who want a first design they can verify, on their own machine.

**Any project, one path:** a request that is not a drone or an RC car goes through the same five stages: sub-assemblies
(checked against sources online), parts and functions, part selection with engcalc, CadQuery housing drawn around the
chosen parts' real sizes, and a review with hard geometry checks and a vision score. The model's only job is to
translate the request into tool calls (blocks and their arguments, gated by unit and bounds); the tools do the rest.
Six unlike requests (a slingshot, a 3D scanner, a wall bike hook, a WiFi weather station, a camera slider, a kitchen
scale) ran live with Qwen3.5-4B through Lemonade on a rented cloud GPU; every stated requirement is met in all six,
each a full package in `examples/general-*` ([results](bench/results/general-spread.md)).

**Results (drones):** live Lemonade runs on a rented cloud GPU capped at 8 GB, with five models each answering every text call:
Qwen3.5-4B, Qwen3.5-2B, Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B. Every model gave the same designs: the claw drone at
$595 and 24.2 min with its own power board ($575 and 24.3 min with bought boards), and the camera drone at $687 and
32.3 min with bought boards. Those budgets were tighter than the parts allow, so each run built the cheapest design
that meets payload, flight time and GPS and showed the gap. The examples are the 4B's answers
replayed on the current code, with the recorded calls in each. A role bake-off of every candidate model is in
`bench/roles/roles.md`.

**Links to include:** the repo (once public), the ad video, the explainer video, and this overview. The README links
all of the documentation.

**License:** Apache-2.0
