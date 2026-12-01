# The live run behind this package

Request: *a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 99 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 195 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-weather/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 7 of 7 stated requirements met; verification passes every stage for every sub-assembly; cost to build $27.13.

## Model calls (8)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 56.47 | yes |
| breakdown | general | 4.87 | yes |
| args_sensing | general | 0.77 | yes |
| args_structure | general | 2.00 | yes |
| args_power | general | 1.10 | yes |
| parts_functions | general | 4.50 | yes |
| housing_layout | mechanical | 1.04 | yes |
| review_vision | vision | 2.73 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| sensor | BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric Pressure Sensor Module I2C S | $1.91 |
| controller board | Waveshare ESP32-C3 Mini Dev Board, Based on ESP32-C3FN4, 160MHz, 2.4GHz Wi-Fi & Bluetooth  | $3.69 |
| USB cable | USB C to USB A 3.1 Gen 2 Data Cable, 3ft, 1-Pack, Black (Amazon) | $5.99 |
| header | Yellow 40Pin 1x40P Male Pin Header Strip Connector Row 2.54mm AT (Aideepen (Shop)) | $0.99 |
| battery | 3.7V 102050 1000mAh Lithium Polymer Battery (YDL Battery (Shop)) | $2.80 |
| charger | TP4056 USB-C 1A Li-Ion Charger & Protection Board (DIY500AMP.COM (Shop)) | $2.99 |
| 5 V boost | Mini Dc-Dc 1.2A 3V 3.3V 3.7V 4.5V To 5V 9V 12V Step-Up Current Mode Pwm Converter Dc Volta | $1.23 |

## What the gates did with the model's answers

- structure: the planner proposed height_mm = 150 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 2 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed duty = 0.02 1, which the request does not state; not used (the design keeps its listed default)
