# Benchwright: describe a hardware project in one sentence, get a build you can check

Benchwright is an open-source hardware project builder that runs on your own machine through AMD Lemonade. Every
number comes from engcalc, a library of cited engineering calculators; each model gets one narrow job and its answer
passes a gate of rules before it is used.

| Folder | What's in it |
|---|---|
| `01_overview/` | the repo README, the submission summary and the one-page overview |
| `02_claw-drone_custom-board/` | "a sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars", with Benchwright's own power board: the cheapest design that meets the spec, $95 above the ask |
| `03_claw-drone_bought-boards/` | the same request with bought boards: $75 above the ask |
| `04_camera-drone-300g/` | a drone that carries a 300 g camera for 20 minutes: $237 above the $450 ask |
| `07_rc-car-dog-chase/` | an RC car dogs chase in fields, faster than a dog: a bought truck with printed dog-safety parts, $469 |
| `09_general/` | six other projects on the general path, one sentence each: a slingshot, a 3D scanner, a wall bike hook, a WiFi weather station, a camera slider and a kitchen scale; every stated requirement met in all six |
| `05_videos/` | the explainer and the short demo (made from the claw drone's earlier design, so they show its earlier numbers) |
| `06_docs/` | how it works, the general path, getting started, where every value comes from, every calculator, the results |
| `08_source/` | the source code, so it runs before the repository is public |

The drone answers came from Qwen3.5-4B through Lemonade on a rented cloud GPU capped at 8 GB; the general-path answers
from Qwen3.5-4B through Lemonade on a rented cloud GPU. Each design folder holds its recorded model answers, so the
same design can be rebuilt with no model (`benchwright design "<request>" --replay <cassette>`).

Each design folder is what `benchwright design` writes for any run: `00_README.md`, then the write-up with the
requirements traceability table, the bill of materials with the page each price came from, the build book, the 3D
files (STEP and STL), the wiring or circuit board files, the firmware and every calculation.
