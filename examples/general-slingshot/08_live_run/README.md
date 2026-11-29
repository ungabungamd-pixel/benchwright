# The live run behind this package

Request: *a slingshot*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off.
- **Lemonade:** 2026.48.3 (Linux embeddable build), llama.cpp CUDA backend, one model loaded.
- **Machine:** Lemonade on a rented cloud GPU (48 GB); the Benchwright pipeline on a separate 16 GB laptop, sending each model request to it over a private network. The CAD, checks and lookups ran on the laptop.
- **Replay:** this package is the live run's own output; `benchwright design "<request>" --replay 08_live_run/cassette.jsonl` gives the same design again with no model.

## Calls (8)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 2.3 | yes |
| breakdown | general | 2.38 | yes |
| args_structure | general | 2.61 | yes |
| args_elastic_launcher | general | 2.27 | yes |
| args_ammo | general | 2.15 | yes |
| parts_functions | general | 3.4 | yes |
| housing_layout | mechanical | 1.75 | yes |
| review_vision | vision | 4.6 | yes |

## Tool calls the model filled (after the gate)

| Tool | Sub-assembly | Arguments |
|---|---|---|
| size_structure | frame and fork | height_mm = 150.0 (estimate), load_kg = 5.0 (estimate), reach_mm = 200.0 (estimate), safety_factor = 3.0 (estimate) |
| size_elastic_launcher | bands and pouch | draw_length_m = 0.8 (estimate), pouch_g = 3.0 (estimate), stretch = 3.0 (estimate) |
| size_ammo | ammunition | ammo_mm = 10.0 (estimate) |

## What the gates did with the model's answers

- the model calls it 'a slingshot'; the rules read 'slingshot'; kept 'slingshot' (same words)
- the model gave budget_usd = 0 from words that are not in the request ('a'); dropped
- the model added the feature 'alert', which the request has no words for; dropped
- the model left out 'frame and fork' (structure); kept from the archetype: slingshot
- frame and fork: the model also listed fork; selection fills the block's own roles
- ammunition: the model also listed projectile; selection fills the block's own roles
