# The live run behind this package

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 96 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 144 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-weather/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 7 of 7 stated requirements met; verification passes every stage for every sub-assembly; cost to build $52.51.

## Model calls (8)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 58.22 | yes |
| breakdown | general | 3.51 | yes |
| args_sensing | general | 0.74 | yes |
| args_structure | general | 1.93 | yes |
| args_power | general | 1.11 | yes |
| parts_functions | general | 4.49 | yes |
| housing_layout | mechanical | 1.05 | yes |
| review_vision | vision | 2.88 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| sensor | BME280 Sensor Module with Jumper Wires, 3-in-1 Temperature Humidity Barometric Pressure En | $9.99 |
| controller board | ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores  | $8.99 |
| battery | 3.7V 1000mAh 803040 Lipo Battery Pack with JST PH2.0mm Connector (Amazon) | $7.99 |
| charger | HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger Module Charging Board w | $5.99 |
| 5 V boost | AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC Boost Step up Converter M | $5.99 |
| USB cable | JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack Braided (Amazon) | $3.99 |

## What the gates did with the model's answers

- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 2 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed duty = 0.05 1, which the request does not state; not used (the design keeps its listed default)
