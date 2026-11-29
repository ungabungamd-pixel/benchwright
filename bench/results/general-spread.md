# General path: the test spread

Six unlike requests, one sentence each, through the general path (`docs/general-path.md`). Each ran live through
Lemonade 2026.48.3 with Qwen3.5-4B answering every model call (planner, tool arguments, layout, vision), on a rented
cloud GPU (48 GB), with the pipeline on a separate laptop sending each request to it over a private network. The
packages in `examples/general-*` are those runs; four were rebuilt by replaying the recorded answers on the final code
after the fixes listed below (each package's `08_live_run/README.md` says which). Run date 2026-11-29.

| Project | Request | Cost | Requirements | Hard checks | What came out |
|---|---|---|---|---|---|
| Slingshot (mechanical) | a slingshot | $21.22 | 2 of 2 | all pass | printed PLA Y-frame (arm and grip sections sized by bending at 3 x the band pull), 1745 latex tube bands, pouch, ANSI Z87.1 glasses, 9.5 mm steel shot; 40.2 m/s, 103.8 m range with air drag, at the planner's estimated draw length and stretch |
| 3D scanner (motorized + imaging) | a 3D scanner for small objects | $151.26 | 7 of 7 | all pass | 28BYJ-48 turntable on a 4 in lazy-susan bearing, Raspberry Pi Zero 2 WH + Camera Module 3 at 170 mm (0.049 mm per pixel), VL53L0X laser time-of-flight sensor for its laser-sensor function, LED ring with a 3.3-to-5 V shifter, printed base, platter and camera arm, a capture script for photogrammetry |
| Bike hook (mechanical) | a wall-mounted bike hook that holds a 15 kg bike | $16.01 | 3 of 3 | all pass | printed hook sized for 15 kg x 2 (dropping the bike on) at half the plastic's strength (creep), #8 wood screws: 367 N withdrawal in a spruce stud (NDS 2018) against 231 N pull-out on the top screw |
| Weather station (electronics + data) | a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week | $59.02 | 7 of 7 | all pass | XIAO ESP32C3 in deep sleep, BME280 (one sensor for all three), 1200 mAh LiPo: 350 h at 2.7 mA average against 168 h, charger and 5 V boost, PETG box and printed radiation shield, firmware that wakes, reads, sends and sleeps |
| Camera slider (motorized) | a motorized camera slider with 60 cm travel for a 1.5 kg camera | $168.16 | 5 of 5 | all pass | NEMA 17 pancake stepper + A4988, 2020 V-slot rail (cut from 1.5 m), V-wheels, GT2 belt, 12 V supply with a 5 V buck, printed end plates and carriage with a 1/4-20 hole, firmware for 48,000 steps (600 mm at 80 steps/mm) |
| Kitchen scale (sensor + data) | a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display | $57.87 | 7 of 7 | all pass | 5 kg bar load cell + HX711: 0.38 g noise-free resolution against 1 g (learned formula, ADI MT-004 / TI), XIAO ESP32C3 with an I2C-safe level shifter (found by a one-time lookup), 16x2 LCD, tare button, printed pan, base and box |

"Requirements" counts every stated requirement and every sub-assembly's function as a must-pass row in the package's
traceability table. "Hard checks" are the geometry, selection and structure checks; the warnings left are the vision
model's scores (advice only) and two boards whose pages give no size (the slider's barrel jack, the scale's HX711
board), which the box was drawn without.

## Buildable from the package?

Each package has the bill with the page each price came from, STEP and STL for every printed part, renders, a build
book with a picture per step, and (for the electronic ones) a wiring sheet and firmware. The firmware for the
microcontroller builds compiles with arduino-cli for the board chosen (`demo/compile_firmware.py`). None of these
designs has been built and tested physically.

What each still leaves to the builder:
- **Slingshot:** the band speed rests on a rubber modulus taken from published natural-rubber data (0.3 to 0.5 MPa); the
  report shows the speed at both ends.
- **3D scanner:** the 3D model is made on a computer from the photos (Meshroom or any photogrammetry tool). The
  planner added a distance sensor and a display that a scanner does not need; the gates kept them because the
  sources name them, so the bill is higher than the minimum.
- **Bike hook:** the screws must go into a stud.
- **Weather station:** the firmware leaves the server it sends to for the builder to set.
- **Camera slider:** the barrel jack's panel size is not published; check its hole.
- **Kitchen scale:** the load cell's hole positions come from the maker's drawing, which does not dimension the end
  holes from the bar ends (taken as centred); the M4 bolts are unpriced.

## Offline (no model)

The same six requests run with `--offline`, the rules making every call, and give designs that meet every stated
requirement (with the defaults listed as assumptions in each report instead of the planner's estimates).

## Fixes the spread forced

All general rules, none written for one project:
- a model number counts only with a unit of the same kind in its words ("60 cm travel" had become a 60 h runtime)
- the planner's tool arguments are bounds-checked and labelled request or estimate before a tool sees them
- a part the catalog lacks is looked up once or becomes a spec line; 5 V lines into 3.3 V pins add a level shifter,
  and an I2C-safe one when any of them is I2C; the cheapest sensor set is chosen exactly, so none is redundant
- vent slots keep two walls of plastic between them; cable holes keep clear of the lid bosses; the platter bore
  stops at its underside
- stepper resolution is read in the unit asked for (engcalc gives micrometres)
