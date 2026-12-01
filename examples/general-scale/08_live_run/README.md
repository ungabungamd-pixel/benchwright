# The live run behind this package

Request: *a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 102 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 106 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-scale/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 7 of 7 stated requirements met; verification passes every stage for every sub-assembly; cost to build $40.61.

## Model calls (9)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 57.39 | yes |
| breakdown | general | 1.57 | yes |
| args_weighing | general | 1.22 | yes |
| args_structure | general | 2.06 | yes |
| args_user_input | general | 1.28 | yes |
| args_power | general | 1.16 | yes |
| parts_functions | general | 5.83 | yes |
| housing_layout | mechanical | 1.04 | yes |
| review_vision | vision | 2.88 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| load cell | Electronic Balance Weighing Load Cell Sensor 5Kg (Everything Pi (Shop)) | $6.00 |
| load-cell amplifier | Weighing Sensor AD Module Dual-channel 24-bit A/D Conversion HX711 Shied (DIYMORE (Shop)) | $1.59 |
| display | 0.96 Inch OLED (LILYGO® (Shop)) | $2.50 |
| buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics | $0.69 |
| controller board | Raspberry Pi Pico (My Store (Shop)) | $2.74 |
| USB supply | ALITOVE 5V 2A Power Adapter - 5V Power Supply with Tips (ALITOVE-Add Vivid Color to Life ( | $8.99 |

## What the gates did with the model's answers

- weighing: the planner proposed capacity_kg = 5 kg, which the request does not state; not used (the design keeps its listed default)
- weighing: the planner proposed resolution_g = 1 g, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- user_input: the planner gave buttons = ['1 to 8', 'standard kitchen scales typically have 1 to 8 buttons for start, stop, tare, and unit selection'], outside 1 to 8 1; dropped
- power: the planner proposed duty = 0.01 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed runtime_h = 100 h, which the request does not state; not used (the design keeps its listed default)
