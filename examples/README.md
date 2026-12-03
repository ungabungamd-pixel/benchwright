# Examples

**How you check it.** Every calculated value comes from an engcalc calculator, every model answer passes Benchwright's rule gates, and every package lists each part's source, each calculation with its formula, and each check it passed, so you can confirm every part against its own listing before you order.

## Seven projects, every file

Each of these folders is exactly what one `benchwright design` run writes: the write-up with its design review and
verification, the bill of materials with every part's listing, the build book, STEP and STL for every printed part,
the wiring sheet and firmware where the build has electronics, and every calculation. Open `00_README.md` in each
first.

| folder | the request | what came out |
|---|---|---|
| `general-slingshot/` | a slingshot | $15.83: printed frame, 1745 latex tube bands, pouch, 3/8 in steel shot, safety glasses; 60 m/s |
| `general-scanner/` | a 3D scanner for small objects | $100.54: NEMA 17 pancake turntable on a 6000 bearing, Pi Zero W with an 8 MP IMX219 camera at 0.052 mm per pixel, an 8-LED ring and a laser distance sensor; most parts in one Amazon cart |
| `general-bikehook/` | a wall-mounted bike hook that holds a 15 kg bike | $4.44: printed hook, #8 x 1-1/2 in wood screws checked for withdrawal (NDS 2018) with 0.65 in of thread in the stud: 237 N each against 227 N |
| `general-weather/` | a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week | $43.42: ESP32, BME280, 216 h on a 2500 mAh 18650 cell with a charger and a 5 V boost, counting the development board's regulator and LED (6 mA) while it sleeps; radiation shield |
| `general-slider/` | a motorized camera slider with 60 cm travel for a 1.5 kg camera | $108.53: NEMA 17 and a TMC2208 (silent, for video) on a 700 mm 2020 V-slot rail, GT2 belt, 0.013 mm per step |
| `general-scale/` | a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display | $37.59: 5 kg load cell and HX711 (0.38 g noise-free), OLED, printed pan and base |
| `drone-claw-litter/` | a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars | $378.21: 10 in propellers on 6S, an X10 frame, a 6000 mAh pack; thrust-to-weight 2.6, 15.5 min (the handheld transmitter is not counted as lifted) |

Every bought part is a specific listing read live from Shop's catalog or Amazon during the run, with the value the
listing states for each requirement; only fasteners and stock material come from the stock file. Every stated
requirement is met and every design verifies: each stage passes for every sub-assembly (`01_writeup/verification.md`),
and `01_writeup/design_review.md` lists what is left to check by hand. The model answers came from Qwen3.5-4B
through Lemonade on one desktop; `08_live_run/` in each holds the recorded answers, every listing read and the source verdicts the run used (`sources.json`), so a replay depends on nothing outside the folder.

Each folder is also a regression test. CI rebuilds every example twice from its `08_live_run/` recording, with no
network and no model, and fails when a rebuild does not verify or the two differ:

```
benchwright verify --replay examples/*/08_live_run
BENCHWRIGHT_EXAMPLES=all python -m pytest -q tests/test_examples_replay.py
```

## Prompts for `benchwright ask`

Each folder has prompts to try with `benchwright ask` once Lemonade is running and the router is installed
(`benchwright router install`). The outputs of live runs on real hardware go next to each prompt file as
`<name>.out.md` (produced with `benchwright ask --json ... > out.json`).

| folder | what it shows | routed to (Strix Halo profile) |
|---|---|---|
| `photo-check/` | a dimensioned drawing in, a cited pass/fail strength check out | vision model, then engcalc |
| `pcb/` | trace width, via current, LED resistor, heat sink sizing | PCB model |
| `cad/` | fits, fasteners, deflection, sheet-metal bends | mechanical model |
| `coding/` | CadQuery and firmware code, with engcalc for the numbers in it | coding model |

`mock-demo-output.txt` is the full demo run against the built-in mock server (scripted model turns, real engcalc
numbers). It shows the flow, not model quality; the live numbers come from `bench/`.

## Photo check

```
benchwright check examples/photo-check/bracket.png
```

`bracket.png` is drawn by `make_drawing.py` (no third-party image). A 6061-T6 aluminium bracket, 40 x 5 mm,
120 mm long, 150 N at the tip. engcalc's answer: bending stress 108 MPa, safety factor 2.56 on yield, tip deflection
3.01 mm, so it **fails** an L/100 stiffness limit (1.2 mm) though it is strong enough. A 10 mm thick bar passes.
