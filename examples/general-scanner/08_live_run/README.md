# The live run behind this package

Request: *a 3D scanner for small objects*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 251 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 204 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-scanner/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 6 of 6 stated requirements met; verification passes every stage for every sub-assembly; cost to build $107.03.

## Model calls (12)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 57.58 | yes |
| breakdown | general | 3.45 | yes |
| args_imaging | general | 1.39 | yes |
| args_rotary_axis | general | 3.28 | yes |
| args_structure | general | 2.12 | yes |
| args_illumination | general | 0.71 | yes |
| args_power | general | 1.13 | yes |
| args_sensing | general | 0.75 | yes |
| args_user_input | general | 0.64 | yes |
| parts_functions | general | 11.05 | yes |
| housing_layout | mechanical | 1.09 | yes |
| review_vision | vision | 2.87 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| camera module | ArduCam 8MP IMX219 Wide-Angle Camera Module (RobotShop USA (Shop)) | $10.52 |
| motor | STEPPERONLINE Nema 17 Pancake Stepper Motor 1A 17Ncm Bipolar 1.8 Degree 4-Lead 23mm Body L | $10.50 |
| motor driver | DRV8825 Stepper Motor Driver Module 3D Printer RAMPS1.4 RepRap StepStick (DIYMORE (Shop)) | $1.39 |
| bearing | 6000ZZ Budget Metal Shielded Deep Groove Ball Bearing 10x26x8mm (Simply Bearings Ltd (Shop | $3.54 |
| LEDs | 2pcs 8 LEDs WS2812B 5050 RGB Pixel LED Ring Light DC 5V Full Magic Color Lamp Individually | $8.90 |
| controller board | Raspberry Pi Zero W (My Store (Shop)) | $8.78 |
| microSD card | Micro SD Card 32GB High-Speed Performance (90MB/s Read, 25MB/s Write) (Amazon) | $9.99 |
| camera cable | 30cm/11.8inch Raspberry Pi Zero Camera Cable Ribbon FFC 11.8 inch Extension Cable Specific | $4.99 |
| level shifter | Teyleten Robot 4 Channels Logic Level Converter Bi-Directional Module Shifter I2C IIC 3.3V | $6.99 |
| USB cable | USB-A to Micro USB Cable, Micro USB Charging Cable. (Amazon) | $3.99 |
| wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger W | $7.90 |
| DC jack | 10 Pack DC Power Jack Panel Mount Connector, 5.5mm x 2.1mm DC Power Supply Jack Socket Fem | $5.79 |
| 5 V regulator | 6 Packs 5V Buck Converter Module, 5V-30V to 5V DC DC Voltage Regulator Mini MP1584EN DC-DC | $7.98 |
| sensor | GY-530 VL53L0X ToF Laser Ranging Sensor Module (Zpaxo (Shop)) | $4.96 |
| buttons | uxcell 20 Pcs Momentary Tact Tactile Push Button Switch 12x12x8mm (Amazon) | $6.49 |

## What the gates did with the model's answers

- imaging: the planner proposed accuracy_mm = 0.01 mm, which the request does not state; not used (the design keeps its listed default)
- imaging: the planner proposed object_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed accel_s = 0.5 s, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed continuous = 0 1, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed load_kg = 1 kg, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed object_mm = 50 mm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed platter_mm = 65 mm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed rpm = 10 rpm, which the request does not state; not used (the design keeps its listed default)
- rotary_axis: the planner proposed view_step_deg = 15 deg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 20 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 200 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- illumination: the planner proposed lux = 1000 lx, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed duty = 0.5 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed runtime_h = 4 h, which the request does not state; not used (the design keeps its listed default)
- user_input: the planner proposed buttons = 1 1, which the request does not state; not used (the design keeps its listed default)
