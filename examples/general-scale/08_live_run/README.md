# The live run behind this package

Request: *a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off.
- **Lemonade:** 2026.48.3 (Linux embeddable build), llama.cpp CUDA backend, one model loaded.
- **Machine:** Lemonade on a rented cloud GPU (48 GB); the Benchwright pipeline on a separate 16 GB laptop, sending each model request to it over a private network. The CAD, checks and lookups ran on the laptop.
- **Replay:** this package was built by replaying these answers on the final code (`benchwright design "<request>" --replay 08_live_run/cassette.jsonl`, with `--lookup` for one part the catalog lacks); the replay gives the same design with no model once that lookup is cached.

## Calls (9)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 28.25 | yes |
| breakdown | general | 2.29 | yes |
| args_weighing | general | 3.06 | yes |
| args_structure | general | 2.34 | yes |
| args_user_input | general | 2.07 | yes |
| args_power | general | 2.73 | yes |
| parts_functions | general | 4.2 | yes |
| housing_layout | mechanical | 1.94 | yes |
| review_vision | vision | 5.06 | yes |

## Tool calls the model filled (after the gate)

| Tool | Sub-assembly | Arguments |
|---|---|---|
| size_weighing | load cell | capacity_kg = 5.0 (request), resolution_g = 1.0 (estimate), platform_mm = 150.0 (estimate) |
| size_structure | platform and base | height_mm = 100.0 (estimate), load_kg = 5.0 (request), reach_mm = 150.0 (estimate), safety_factor = 2.0 (estimate) |
| size_user_input | tare button |  |
| size_power | power | duty = 0.05 (estimate), runtime_h = 100.0 (estimate) |

## What the gates did with the model's answers

- the model left out 'platform and base' (structure); kept from the archetype: scale
- the model left out 'controller' (controller); kept from the archetype: scale
- the model left out 'tare button' (user_input); kept from the archetype: scale
- the model left out 'power' (power); kept from the archetype: scale
- the model left out 'electronics box' (enclosure); kept from the archetype: scale
- weighing: resolution_g = 1 g is not in the request with that unit; kept as the planner's estimate
- user_input: the planner gave buttons = ['tare button', 'power button', 'unit switch', 'on/off'], outside 1 to 8 1; dropped
- platform and base: the model also listed platform, base; selection fills the block's own roles
- tare button: the model also listed push button; selection fills the block's own roles
- electronics box: the model also listed enclosure; selection fills the block's own roles
