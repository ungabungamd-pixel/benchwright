# Examples

**How you check it.** Every calculated value comes from an engcalc calculator, every model answer passes Benchwright's rule gates, and every package lists each part's source, each calculation with its formula, and each check it passed, so you can confirm every part against its own listing before you order.

## Three drones, every file

Each of these folders is exactly what one `benchwright design` run writes: the write-up, the bill of materials and
carts, the build book, STEP and STL for every part, the circuit board files, the firmware and every calculation. Open
`00_README.md` in each first.

| folder | the request | what came out |
|---|---|---|
| `claw-drone-custom-board/` | a sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars | $595, 1604 g, 24.2 min, with Benchwright's own power board; $95 above the $500 ask |
| `claw-drone-bought-boards/` | the same request, run with `--electronics buy` | $575, 1596 g, 24.3 min, no custom circuit board; $75 above the $500 ask |
| `camera-drone-300g/` | I want a drone that carries a 300 g camera for 20 minutes, with GPS, for under 450 dollars | $687, 2754 g, 32.3 min, with bought boards (`--electronics auto`); $237 above the $450 ask |

Those budgets were tighter than the parts allow: with motors matched to their props, nothing in the catalog meets the
payload and flight time for less. So Benchwright built the cheapest design that meets every other requirement, and
each package shows the gap.

The model answers in all three came from Qwen3.5-4B through Lemonade 2026.48.3 on a rented cloud GPU capped at 8 GB,
recorded, then replayed with `--replay` on the same code to build the full packages.
`08_live_run/` in each holds the recorded answers, the Lemonade version and what ran where. Qwen3.5-2B,
Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B gave the same three designs
([bench/results/small-models-8gb.md](../bench/results/small-models-8gb.md)).

## Six other projects, every file (the general path)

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

## An RC car, every file

`rc-car-dog-chase/` is the run for "a small RC car toy, remote controlled or autonomous, made from commercially
available parts, that dogs chase in fields; it has to be faster than a dog". No budget was given, so the engine picked
the cheapest design that meets every requirement: an ARRMA Granite 4X4 V3 3S, $468.71 with battery, charger and
printed TPU bumper cover and pin tethers, 68.4 km/h on grass against a 53.1 km/h target. The three cheaper trucks
each fail a requirement; the report says which and why. This one ran offline (rule fallbacks, no model), with its
`evidence/` folder. See [Ground vehicles](../docs/ground-vehicles.md).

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
