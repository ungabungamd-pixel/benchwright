# The live run behind this package

Request: *a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 1200 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 521 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/drone-claw-litter/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 8 of 8 stated requirements met; verification passes every stage for every sub-assembly; cost to build $373.90.

## Model calls (6)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 56.44 | yes |
| breakdown | general | 3.83 | yes |
| args_power | general | 1.10 | yes |
| parts_functions | general | 11.69 | yes |
| housing_layout | mechanical | 1.12 | yes |
| review_vision | vision | 2.97 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| motor | MAD BSC 3120 500KV 700KV 1000KV 6S-12S Brushless Motor (Amazon) | $31.19 |
| propeller | Gemfan 1045 Propeller CW CCW (Dronehint.com (Shop)) | $3.40 |
| flight battery | 22.2V 6000mAh 65C 6S LiPo Battery XT60 Plug (OntProduct (Shop)) | $68.39 |
| speed controller | 4 In 1 Brushless ESC 3-6S 30.5X30.5 M4 BLHELI_S Dshot600 ESC (NIS Tech Store (Shop)) | $31.84 |
| frame | DarwinFPV X10 Long Range FPV Drone Frame (DarwinFPV - Official Store (Shop)) | $59.99 |
| flight controller | MicoAir F405 V2 Flight Controller with BMI088 SPL06, Support Ardupilot INAV (RoboFusion (S | $39.99 |
| battery charger | ISDT E625 6 Channels Lipo Battery Charger Discharger DC USB C Smart Charger (ISDT Shop (Sh | $26.90 |
| GNSS receiver | MicoAir M10G-5883 M10 GPS with Compass QMC5883L Module (RoboFusion (Shop)) | $15.00 |
| gripper servo | MG996R 55g Metal Gear Torque Digital Servo 15KG (DIYMORE (Shop)) | $7.99 |
| radio receiver | RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver (NewBeeDrone (Shop)) | $12.34 |
| radio transmitter | RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2 (FpvFaster (Shop)) | $43.00 |

## What the gates did with the model's answers

- power: the planner proposed duty = 1 1, which the request does not state; not used (the design keeps its listed default)
- power: the planner proposed runtime_h = 0.25 h, which the request does not state; not used (the design keeps its listed default)
