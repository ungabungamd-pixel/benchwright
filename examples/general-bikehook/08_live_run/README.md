# The live run behind this package

Request: *a wall-mounted bike hook that holds a 15 kg bike*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off.
- **Lemonade:** 2026.48.3 (Linux embeddable build), llama.cpp CUDA backend, one model loaded.
- **Machine:** Lemonade on a rented cloud GPU (48 GB); the Benchwright pipeline on a separate 16 GB laptop, sending each model request to it over a private network. The CAD, checks and lookups ran on the laptop.
- **Replay:** this package is the live run's own output; `benchwright design "<request>" --replay 08_live_run/cassette.jsonl` gives the same design again with no model.

## Calls (6)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 28.39 | yes |
| breakdown | general | 3.13 | yes |
| args_structure | general | 1.98 | yes |
| parts_functions | general | 2.78 | yes |
| housing_layout | mechanical | 1.99 | yes |
| review_vision | vision | 5.12 | yes |

## Tool calls the model filled (after the gate)

| Tool | Sub-assembly | Arguments |
|---|---|---|
| size_structure | bracket | load_kg = 15.0 (estimate), safety_factor = 2.0 (estimate) |

## What the gates did with the model's answers

- structure: load_kg = 15 kg is not in the request with that unit; kept as the planner's estimate
- bracket: the model also listed cantilever arm, wall plate; selection fills the block's own roles
- wall fixings: the model also listed wall screw, wall anchor; selection fills the block's own roles
