# The live run behind this package

Request: *a wall-mounted bike hook that holds a 15 kg bike*

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile's model), thinking off, served by Lemonade on the same desktop as the pipeline.
- **Parts:** every bought part looked up live during the run, in Shop's catalog across Shopify stores and on Amazon; the 6 searches and product pages read are recorded in `lookups.jsonl.gz`.
- **Time:** 129 s for the live design.
- **This package:** rebuilt by the current code from this recording (the model's answers and the listings read live), with no network and no model. `benchwright verify --replay examples/general-bikehook/08_live_run` rebuilds it twice and checks the two match and verify.
- **Result:** 3 of 3 stated requirements met; verification passes every stage for every sub-assembly; cost to build $4.44.

## Model calls (6)

| Call | Role | Seconds | Answered |
|---|---|---|---|
| general_requirements | general | 76.81 | yes |
| breakdown | general | 2.29 | yes |
| args_structure | general | 2.98 | yes |
| parts_functions | general | 3.14 | yes |
| housing_layout | mechanical | 1.24 | yes |
| review_vision | vision | 3.75 | yes |

## Parts bought

| Part | Listing | Price |
|---|---|---|
| wood screws | #8 x 1-1/2" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop)) | $0.11 |

## What the gates did with the model's answers

- structure: the planner proposed height_mm = 200 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed load_kg = 15 kg, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed reach_mm = 300 mm, which the request does not state; not used (the design keeps its listed default)
- structure: the planner proposed safety_factor = 3 1, which the request does not state; not used (the design keeps its listed default)
