# The live run behind this package

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off.
- **Lemonade:** 2026.48.3 (Linux embeddable build), llama.cpp CUDA backend, one model loaded.
- **Machine:** Lemonade on a rented cloud GPU (48 GB); the Benchwright pipeline on a separate 16 GB laptop, sending each model request to it over a private network. The CAD, checks and lookups ran on the laptop.
- **Replay:** this package was built by replaying these answers on the final code (`benchwright design "<request>" --replay 08_live_run/cassette.jsonl`); the replay gives the same design with no model.

## Calls (8)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 28.33 | yes |
| breakdown | general | 4.54 | yes |
| args_sensing | general | 2.29 | yes |
| args_structure | general | 2.62 | yes |
| args_power | general | 2.49 | yes |
| parts_functions | general | 4.75 | yes |
| housing_layout | mechanical | 2.22 | yes |
| review_vision | vision | 5.08 | yes |

## Tool calls the model filled (after the gate)

| Tool | Sub-assembly | Arguments |
|---|---|---|
| size_sensing | sensors | measures = ['temperature', 'humidity', 'pressure'] (estimate) |
| size_structure | radiation shield | height_mm = 100.0 (estimate), load_kg = 0.5 (estimate), reach_mm = 50.0 (estimate), safety_factor = 2.0 (estimate) |
| size_power | power | duty = 0.05 (estimate), runtime_h = 168.0 (estimate) |

## What the gates did with the model's answers

- the model left out 'electronics box' (enclosure); kept from the archetype: weather station
- power: runtime_h = 168 h is not in the request with that unit; kept as the planner's estimate
- radiation shield: the model also listed weatherproof enclosure; selection fills the block's own roles
- controller: the model also listed WiFi module; selection fills the block's own roles
- electronics box: the model also listed IP-rated enclosure; selection fills the block's own roles
