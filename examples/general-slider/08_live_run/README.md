# The live run behind this package

Request: *a motorized camera slider with 60 cm travel for a 1.5 kg camera*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off.
- **Lemonade:** 2026.48.3 (Linux embeddable build), llama.cpp CUDA backend, one model loaded.
- **Machine:** Lemonade on a rented cloud GPU (48 GB); the Benchwright pipeline on a separate 16 GB laptop, sending each model request to it over a private network. The CAD, checks and lookups ran on the laptop.
- **Replay:** this package was built by replaying these answers on the final code (`benchwright design "<request>" --replay 08_live_run/cassette.jsonl`); the replay gives the same design with no model.

## Calls (9)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 27.86 | yes |
| breakdown | general | 3.29 | yes |
| args_linear_axis | general | 2.96 | yes |
| args_structure | general | 2.34 | yes |
| args_user_input | general | 1.93 | yes |
| args_power | general | 2.19 | yes |
| parts_functions | general | 5.85 | yes |
| housing_layout | mechanical | 2.74 | yes |
| review_vision | vision | 3.84 | yes |

## Tool calls the model filled (after the gate)

| Tool | Sub-assembly | Arguments |
|---|---|---|
| size_linear_axis | rail and carriage | accel_mps2 = 1.5 (estimate), load_kg = 1.5 (estimate), speed_mps = 0.5 (estimate), travel_mm = 600.0 (request), vertical = 0.0 (estimate) |
| size_structure | end plates and feet | height_mm = 50.0 (estimate), load_kg = 1.5 (estimate), safety_factor = 2.0 (estimate) |
| size_user_input | controls |  |
| size_power | power | duty = 0.5 (estimate), runtime_h = 2.0 (estimate) |

## What the gates did with the model's answers

- the model left out 'controls' (user_input); kept from the archetype: camera slider
- the model left out 'electronics box' (enclosure); kept from the archetype: camera slider
- linear_axis: load_kg = 1.5 kg is not in the request with that unit; kept as the planner's estimate
- structure: load_kg = 1.5 kg is not in the request with that unit; kept as the planner's estimate
- structure: the planner gave reach_mm = 600, outside 10 to 500 mm; dropped
- user_input: the planner gave buttons = ['start', 'stop', 'speed'], outside 1 to 8 1; dropped
- rail and carriage: the model also listed camera mount plate; selection fills the block's own roles
- end plates and feet: the model also listed end plate, feet, idler mount; selection fills the block's own roles
- controller: the model also listed stepper motor driver; selection fills the block's own roles
- controls: the model also listed start button, stop button, speed control knob; selection fills the block's own roles
- electronics box: the model also listed enclosure; selection fills the block's own roles
