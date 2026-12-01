# The live run behind this package

Request: *a motorized camera slider with 60 cm travel for a 1.5 kg camera*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 196 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 120 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-slider/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 5 of 5 stated requirements met; verification passes every stage for every sub-assembly; cost to build $119.96.

## Model calls (9)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 56.86 | yes |
| breakdown | general | 1.73 | yes |
| args_linear_axis | general | 2.29 | yes |
| args_structure | general | 2.04 | yes |
| args_user_input | general | 0.92 | yes |
| args_power | general | 1.04 | yes |
| parts_functions | general | 24.58 | yes |
| housing_layout | mechanical | 0.95 | yes |
| review_vision | vision | 2.99 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloud | $10.00 |
| motor driver | TMC2209 V2.0 Silent Stepper Driver UART 2.5A (PRIMED (Shop)) | $21.94 |
| rail | 4Pack 2020 Aluminum Extrusion V-Slot 700mm Black (Amazon) | $35.99 |
| carriage wheels | Delrin V-Wheel (Aus3D (Shop)) | $2.00 |
| eccentric spacers | Aluminium Spacers (Aus3D (Shop)) | $1.00 |
| belt | G series 2mm pitch x 6mm wide Timing Belt (sold per METER) (SeeMeCNC (Shop)) | $6.50 |
| pulley | GT2 Timing Pulley 16/20 Tooth Bore 5mm 8mm Width 6mm 7075 Aluminium Gear Teeth Wheel (King | $3.57 |
| idler | GT2 Pulleys and Idlers (80T, 20T, 16T, 6mm, 9mm) (Tensor3D (Shop)) | $1.29 |
| buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics | $0.69 |
| controller board | Raspberry Pi Pico (My Store (Shop)) | $2.74 |
| USB cable | Yahboom Micro USB data cable 50cm/100cm (Yahboom (Shop)) | $0.99 |
| wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger W | $7.90 |
| DC jack | Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) | $0.50 |
| 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) | $2.48 |

## What the gates did with the model's answers

- linear_axis: the planner proposed accel_mps2 = 1.5 m/s^2, which the request does not state; not used (the design keeps its listed default)
- linear_axis: the planner proposed speed_mps = 0.5 m/s, which the request does not state; not used (the design keeps its listed default)
- linear_axis: the planner proposed vertical = 0 1, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner gave reach_mm = 600, outside 10 to 500 mm; dropped
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- user_input: the planner gave buttons = ['1', '2'], outside 1 to 8 1; dropped
- power: the planner proposed duty = 0.5 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed runtime_h = 1 h, which the request does not state; not used (the design keeps its listed default)
