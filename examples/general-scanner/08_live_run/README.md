# The live run behind this package

Request: *a 3D scanner for small objects*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 234 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 69 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-scanner/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 5 of 5 stated requirements met; verification passes every stage for every sub-assembly; cost to build $65.75.

## Model calls (11)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 1.50 | yes |
| breakdown | general | 3.35 | yes |
| args_imaging | general | 1.28 | yes |
| args_rotary_axis | general | 3.62 | yes |
| args_structure | general | 2.05 | yes |
| args_illumination | general | 0.77 | yes |
| args_power | general | 1.19 | yes |
| args_user_input | general | 0.86 | yes |
| parts_functions | general | 6.59 | yes |
| housing_layout | mechanical | 0.92 | yes |
| review_vision | vision | 2.76 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| camera module | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | $10.52 |
| motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloud | $10.00 |
| motor driver | A4988 Stepper Driver (Filastruder (Shop)) | $1.50 |
| bearing | 6000-ZZ Ball Bearing - C3 Clearance - 10x26x8 (PGN (Shop)) | $0.98 |
| LEDs | Stealthmax V2 WS2812 7-Bit 5050 LED RGB Ring With Integrated Drivers (Central 3D Printing  | $1.99 |
| controller board | 52Pi Raspberry Pi Zero 2 W Quad-core 64-bit Cortex-A53 Bluetooth BLE & WiFi (52Pi Store (S | $5.09 |
| microSD card | KINGSTON MICRO-SD MEMORY CARD -32GB (Downtown Cellular (Shop)) | $5.99 |
| camera cable | Camera Cable Adapter (Pimoroni Ltd (Shop)) | $2.00 |
| level shifter | 10pcs 2 Channels IIC I2C Logic Level Converter Bi-Directional Module 3.3V to 5V Shifter (S | $1.18 |
| USB cable | USB C to USB A 3.1 Gen 2 Data Cable, 3ft, 1-Pack, Black (Amazon) | $5.99 |
| wall supply | ALITOVE 12V 3A Power Supply Adapter - DC 12V, 10 Tips (ALITOVE-Add Vivid Color to Life (Sh | $12.99 |
| DC jack | Panel Mount DC Barrel Jack: 5.5* 2.5 / 5.5*2.1 (Firgelli Robots (Shop)) | $0.50 |
| 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) | $2.48 |
| buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics | $0.69 |

## What the gates did with the model's answers

- the model gave object_mm = 3 mm; 'a 3D scanner for small objects' does not state that with a mm unit; dropped
- the model added the feature 'alert', which the request has no words for; dropped
- imaging: the planner proposed accuracy_mm = 0.1 mm, which the request does not state; not used (the design keeps its listed default)
- imaging: the planner proposed object_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed accel_s = 0.5 s, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed continuous = 0 1, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed load_kg = 0.5 kg, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed object_mm = 50 mm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed platter_mm = 65 mm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed rpm = 30 rpm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed view_step_deg = 10 deg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 20 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 200 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- illumination: the planner proposed lux = 1000 lx, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed duty = 0.5 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed runtime_h = 8 h, which the request does not state; not used (the design keeps its listed default)
- user_input: the planner gave buttons = ['1', '2'], outside 1 to 8 1; dropped
