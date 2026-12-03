# The live run behind this package

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 74 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 98 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-weather/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 7 of 7 stated requirements met; verification passes every stage for every sub-assembly; cost to build $43.42.

## Model calls (8)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 3.55 | yes |
| breakdown | general | 5.03 | yes |
| args_sensing | general | 1.32 | yes |
| args_structure | general | 3.55 | yes |
| args_power | general | 1.66 | yes |
| parts_functions | general | 9.18 | yes |
| housing_layout | mechanical | 1.20 | yes |
| review_vision | vision | 4.05 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| sensor | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C S | $1.91 |
| controller board | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores  | $8.99 |
| battery | IMREN 25RS 18650 2500mAh 20A Battery (18650Battery (Shop)) | $4.99 |
| battery holder | 18650 Battery Holder with Leads (Alpha 3D Lab (Shop)) | $2.95 |
| charger | HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger Module Charging Board w | $5.99 |
| 5 V boost | AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC Boost Step up Converter M | $5.99 |
| USB cable | JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack Braided (Amazon) | $3.99 |

## What the gates did with the model's answers

- the model gave runtime_h = 168 from words that are not in the request ('a week'); dropped
- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 2 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed duty = 0.05 1, which the request does not state; not used (the design keeps its listed default)
