# The live run behind this package

Request: *a slingshot*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 53 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 265 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-slingshot/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 2 of 2 stated requirements met; verification passes every stage for every sub-assembly; cost to build $15.85.

## Model calls (8)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 56.70 | yes |
| breakdown | general | 1.51 | yes |
| args_elastic_launcher | general | 1.55 | yes |
| args_ammo | general | 0.69 | yes |
| args_structure | general | 2.00 | yes |
| parts_functions | general | 2.68 | yes |
| housing_layout | mechanical | 0.98 | yes |
| review_vision | vision | 2.41 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| elastic bands | 1745 High Performance Latex Slingshot Looped Tube Band with Bowstring Natural (Armament Mf | $6.00 |
| pouch | Slingshots Pouches, Ultra Fiber Leather Slingshots Ball Pouch (Amazon) | $5.69 |
| safety glasses | Anti-Scratch Safety Glasses, ANSI Z87.1 — Clear or Yellow (CARGO CONTROL CENTER (Shop)) | $3.75 |
| shot | 1mm-10mm Carbon Steel Ball Bearings Catapult/Slingshot Ammo Smooth Solid Balls (HomeDIYer  | $1.84 |

## What the gates did with the model's answers

- elastic_launcher: the planner proposed draw_length_m = 0.6 m, which the request does not state; not used (the design keeps its listed default)
- elastic_launcher: the planner proposed pouch_g = 1.5 g, which the request does not state; not used (the design keeps its listed default)
- elastic_launcher: the planner proposed stretch = 3 1, which the request does not state; not used (the design keeps its listed default)
- ammo: the planner proposed ammo_mm = 10 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed height_mm = 100 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 5 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 300 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 2 1, which the request does not state; not used (the design keeps its listed default)
