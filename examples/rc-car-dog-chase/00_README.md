# A small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase in fields; it has to be faster than a dog

Designed by Benchwright from that one sentence, with the rule fallbacks answering every model question (no model).

## What came out

- **Vehicle:** ARRMA Granite 4X4 V3 3S BLX 1/10 brushless monster truck, RTR (ARA4302V3T2), bought ready to run, plus printed TPU dog-safety parts
- **Cost:** $468.71 for everything (no budget in the request: the cheapest design that meets every requirement)
- **Speed:** 68.4 km/h on grass against the 53.1 km/h target (faster than the fastest common breeds (border collie, German shepherd, boxer): 48.3 km/h, plus 10 %, on the terrain asked for; greyhounds (72 km/h), vizslas (64 km/h) and other sighthound-fast breeds are not covered unless the request names them)
- **Mass:** 3310 g with the battery
- **Checks:** 12 of 14 pass; warnings: FAILSAFE, DOG-IMPACT
- **Calculations:** 33 engcalc calculations, each with its formula and sources

## Folders

| Folder | What's in it |
|---|---|
| `01_writeup/` | project report, requirements trace and the design record |
| `02_bom/` | bill of materials, carts and order lists |
| `03_assembly/` | the step-by-step build book |
| `04_3d/` | STEP and STL files for every part, and renders |
| `05_electronics/` | wiring: what comes wired and the one plug you connect |
| `06_firmware/` | radio and ESC set-up sheet (no firmware to flash) |
| `07_calculations/` | every calculation and every model call, in order |

Start with `01_writeup/project_report.pdf`, then `03_assembly/build_book.pdf`.

**How you check it.** Every part lists its source and every calculation its formula. Confirm each part against its own listing and datasheet before you order.
