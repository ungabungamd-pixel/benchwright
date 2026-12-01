# The live run behind this package

Request: *a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 108 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 94 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-scale/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 8 of 8 stated requirements met; verification passes every stage for every sub-assembly; cost to build $40.36.

## Model calls (9)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 2.26 | yes |
| breakdown | general | 2.00 | yes |
| args_weighing | general | 1.54 | yes |
| args_structure | general | 1.92 | yes |
| args_user_input | general | 1.16 | yes |
| args_power | general | 1.14 | yes |
| parts_functions | general | 5.76 | yes |
| housing_layout | mechanical | 0.94 | yes |
| review_vision | vision | 2.48 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| load cell | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)) | $6.00 |
| load-cell amplifier | Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) | $1.59 |
| display | 0.96 Inch OLED (LILYGO® (Shop)) | $2.50 |
| buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics | $0.69 |
| controller board | Raspberry Pi Pico (My Store (Shop)) | $2.74 |
| USB cable | Yahboom Micro USB data cable 50cm/100cm (Yahboom (Shop)) | $0.99 |
| USB supply | ALITOVE 5V 2A Power Adapter - 5V Power Supply with Tips (ALITOVE-Add Vivid Color to Life ( | $8.99 |

## What the gates did with the model's answers

- the model gave resolution_g = 1 g; '1 g' does not state that with a g unit; dropped
- the model added the feature 'automatic', which the request has no words for; dropped
- weighing: the planner proposed capacity_kg = 5 kg, which the request does not state; not used (the design keeps its listed default)
- weighing: the planner proposed resolution_g = 1 g, which the request does not state; not used (the design keeps its listed default)
- weighing: the planner proposed platform_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 200 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- user_input: the planner gave buttons = ['start', 'stop', 'zero', 'unit', 'tare'], outside 1 to 8 1; dropped
- power: the planner proposed duty = 0.1 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed runtime_h = 10 h, which the request does not state; not used (the design keeps its listed default)
