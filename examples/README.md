# Examples

**How you check it.** Every calculated value comes from an engcalc calculator, every model answer passes Benchwright's rule gates, and every package lists each part's source, each calculation with its formula, and each check it passed, so you can confirm every part against its own listing before you order.

## Six projects, every file

Each of these folders is exactly what one `benchwright design` run writes: the write-up, the bill of materials,
the build book, STEP and STL for every printed part, the wiring sheet and firmware where the build has electronics,
and every calculation. Open `00_README.md` in each first.

| folder | the request | what came out |
|---|---|---|
| `general-slingshot/` | a slingshot | $21.22: printed frame, latex tube bands, pouch, shot, glasses; 40 m/s, 104 m with air drag |
| `general-scanner/` | a 3D scanner for small objects | $151.26: stepper turntable, Pi Zero 2 WH + Camera Module 3 at 0.049 mm per pixel, VL53L0X laser distance sensor, capture script |
| `general-bikehook/` | a wall-mounted bike hook that holds a 15 kg bike | $16.01: printed hook, #8 screws checked for withdrawal (NDS 2018) |
| `general-weather/` | a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week | $59.02: ESP32-C3, BME280, 350 h on a 1200 mAh cell, radiation shield |
| `general-slider/` | a motorized camera slider with 60 cm travel for a 1.5 kg camera | $168.16: NEMA 17 belt axis on 2020 rail, printed ends and carriage |
| `general-scale/` | a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display | $57.87: 5 kg load cell + HX711 (0.38 g), LCD, printed pan and base |

Every stated requirement is met in all six. The model answers came from Qwen3.5-4B through Lemonade 2026.48.3 on a
rented cloud GPU; `08_live_run/` in each holds the recorded answers, the tool calls the model filled and what the
gates did with them. Results and what each leaves to the builder: [bench/results/general-spread.md](../bench/results/general-spread.md).

Each folder is also a regression test. `tests/test_examples_replay.py` (the `designs` CI job, with the `cad` extra)
regenerates every example through the one design path from its `08_live_run/` recordings (model answers, and part
lookups where it bought parts), checks that it meets every requirement its request states, and checks that a second
replay gives the identical design:

```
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
