# A sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars

Designed by Benchwright from that one sentence, with Qwen3.5-4B answering the model questions through Lemonade.

## What came out

- **Cost:** $595 of parts (34 of 43 prices from the parts catalog)
- **Budget:** your $500 ask is tighter than the parts allow, so this is the cheapest design that meets every other requirement, $95 above it
- **Mass:** 1604 g ready to fly (flight time and currents worked out at this weight)
- **Flight time:** 24.2 min hovering
- **Variant:** cheaper
- **Electronics:** Benchwright-designed power board: you asked for custom
- **Mechanical parts:** you print them: printing them yourself costs only the material; a service adds its own price
- **Checks:** 58 of 62 pass; warnings: BOARD-LCSC, BUS-CAP-RIPPLE, BUDGET, REQ-BUDGET
- **Calculations:** 886 engcalc calculations, each with its formula and sources

Every check that can stop a build passes. The warnings, with the reason for each, are in the project report.

## Folders

| Folder | What's in it |
|---|---|
| `01_writeup/` | project report, requirements trace and the design record |
| `02_bom/` | bill of materials, carts and order lists |
| `03_assembly/` | the step-by-step build book |
| `04_3d/` | STEP and STL files for every part, and renders |
| `05_electronics/` | circuit boards: fab files, schematics, board report |
| `06_firmware/` | flight controller parameters |
| `07_calculations/` | every calculation and every model call, in order |

Start with `01_writeup/project_report.pdf`, then `03_assembly/build_book.pdf`. `07_calculations/calculations.md` shows how each calculated value was worked out.

**How you check it.** Every part lists its source and every calculation its formula. Confirm each part against its own listing and datasheet, and board placement in the fab's preview, before you order.
