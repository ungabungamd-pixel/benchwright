# The live run behind this package

Request: *a 3D scanner for small objects*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off.
- **Lemonade:** 2026.48.3 (Linux embeddable build), llama.cpp CUDA backend, one model loaded.
- **Machine:** Lemonade on a rented cloud GPU (48 GB); the Benchwright pipeline on a separate 16 GB laptop, sending each model request to it over a private network. The CAD, checks and lookups ran on the laptop.
- **Replay:** this package was built by replaying these answers on the final code (`benchwright design "<request>" --replay 08_live_run/cassette.jsonl`); the replay gives the same design with no model.

## Calls (12)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 2.6 | yes |
| breakdown | general | 4.07 | yes |
| args_rotary_axis | general | 3.01 | yes |
| args_imaging | general | 2.19 | yes |
| args_structure | general | 2.73 | yes |
| args_illumination | general | 2.77 | yes |
| args_power | general | 2.66 | yes |
| args_sensing | general | 2.42 | yes |
| args_user_input | general | 2.12 | yes |
| parts_functions | general | 9.14 | yes |
| housing_layout | mechanical | 1.9 | yes |
| review_vision | vision | 5.75 | yes |

## Tool calls the model filled (after the gate)

| Tool | Sub-assembly | Arguments |
|---|---|---|
| size_rotary_axis | turntable | accel_s = 0.5 (estimate), continuous = 1.0 (estimate), load_kg = 0.5 (estimate), object_mm = 50.0 (estimate), platter_mm = 150.0 (estimate), rpm = 30.0 (estimate), view_step_deg = 15.0 (estimate) |
| size_imaging | camera | accuracy_mm = 0.1 (estimate), object_mm = 100.0 (estimate) |
| size_structure | camera mount | height_mm = 150.0 (estimate), load_kg = 2.0 (estimate), reach_mm = 200.0 (estimate), safety_factor = 2.0 (estimate) |
| size_illumination | lighting | lux = 1000.0 (estimate) |
| size_power | power | duty = 0.5 (estimate), runtime_h = 4.0 (estimate) |
| size_sensing | laser_sensor | measures = ['distance'] (estimate) |
| size_user_input | button |  |

## What the gates did with the model's answers

- the model gave resolution_g = 3 from words that are not in the request ('a'); dropped
- the model added the feature 'alert', which the request has no words for; dropped
- the model left out 'turntable' (rotary_axis); kept from the archetype: 3D scanner
- the model left out 'lighting' (illumination); kept from the archetype: 3D scanner notes
- the model left out 'base' (enclosure); kept from the archetype: 3D scanner
- user_input: the planner gave buttons = ['1', '2'], outside 1 to 8 1; dropped
- turntable: the model also listed encoder, drive belt, plastic disc; selection fills the block's own roles
- camera: the model also listed lens; selection fills the block's own roles
- camera mount: the model also listed metal bracket, adjustable arm, screw; selection fills the block's own roles
- lighting: the model also listed LED panel, diffuser; selection fills the block's own roles
- controller: the model also listed relay, cable; selection fills the block's own roles
- power: the model also listed cable; selection fills the block's own roles
- base: the model also listed metal box, screw; selection fills the block's own roles
- laser_sensor: the model also listed cable; selection fills the block's own roles
- screen: the model also listed cable; selection fills the block's own roles
- button: the model also listed push button, cable; selection fills the block's own roles

## Since the live run

The live run's breakdown named a *laser sensor*; the code at that time bought an HC-SR04 (ultrasonic) for it, as
`events.jsonl` shows. A general rule added afterwards makes a part sense the way its function says (laser,
ultrasonic, PIR, infrared, capacitive ...: read from the part's own name or data), so the replay on the final code buys
the VL53L0X laser time-of-flight sensor instead. Same model answers, $151.26, 7 of 7.
