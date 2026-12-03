# Design path: the test spread

Seven unlike requests, one sentence each, through the one design path (`docs/general-path.md`). Each ran live with Qwen3.5-4B answering every model call through Lemonade on one desktop, the `gpu-8gb` profile, and every bought part was looked up live in Shop's catalog and on Amazon during the run. The packages in `examples/` are those runs, rebuilt by the current code from their recordings. Run date 2026-12-01; recorded again with the Phase 3 parts list and checks.

| Project | Request | Cost | Requirements | Verification | Parts read live | What came out |
|---|---|---|---|---|---|---|
| Slingshot (mechanical) | a slingshot | $15.83 | 2 of 2 | verified (1 warning) | 4 | printed Y-frame, 1745 latex tube bands, pouch, 3/8 in steel shot (the listing's 3/8 in option), ANSI Z87.1 glasses; 60 m/s at the planner's draw length and stretch |
| 3D scanner (motorized + imaging) | a 3D scanner for small objects | $100.54 | 5 of 5 | verified (7 warnings) | 14 | NEMA 17 pancake turntable with a DRV8825 on a 6000 bearing, Pi Zero W with an 8 MP IMX219 camera (0.052 mm per pixel at 61 mm), 8-LED ring with a level shifter, a laser distance sensor, 12 V supply and 5 V buck, most of it in one Amazon cart; the lid carrying the motor is clear of its step rate |
| Bike hook (mechanical) | a wall-mounted bike hook that holds a 15 kg bike | $4.44 | 3 of 3 | verified (1 warning) | 0 | printed hook sized for the bike dropped on it, #8 x 1-1/2 in wood screws bought live, long enough to reach the stud: 237 N withdrawal against 227 N pull-out |
| Weather station (electronics + data) | a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week | $43.42 | 7 of 7 | verified (6 warnings) | 7 | ESP32 in deep sleep, BME280 for all three readings, 2500 mAh 18650 cell with a TP4056 charger and 5 V boost: 216 h against 168 h with the development board drawing 6 mA asleep, printed radiation shield; a USB-C cable to run it |
| Camera slider (motorized) | a motorized camera slider with 60 cm travel for a 1.5 kg camera | $106.15 | 5 of 5 | verified (5 warnings) | 14 | NEMA 17 and TMC2208 (silent, for video), 700 mm 2020 V-slot rail, V-wheels, GT2 belt and 20-tooth pulley (0.013 mm per step), 12 V supply with a 5 V buck; the motor plate (35 Hz) is clear of its 250 Hz step rate |
| Kitchen scale (sensor + data) | a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display | $37.59 | 8 of 8 | verified (6 warnings) | 7 | 5 kg load cell and HX711 (0.38 g noise-free against 1 g), 0.96 in OLED, tare button, Pico, USB supply, printed pan and base |
| Litter drone (flight + gripper) | a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars | $377.37 | 8 of 8 | verified (2 warnings) | 11 | 10 in propellers on 6S, 3120 motors, a DarwinFPV X10 frame, a 6000 mAh pack, ELRS radio, M10 GPS with compass, MG996R claw servo; thrust-to-weight 2.6, 15.5 min (the handheld transmitter no longer counted as lifted) |

"Requirements" counts every stated requirement and every sub-assembly's function as a must-pass row. "Verification" runs every stage for every sub-assembly (`01_writeup/verification.md`); a warning names something to check by hand, such as a value a listing leaves out, and `01_writeup/design_review.md` lists each one as an open item.

## What the runs taught the rules

Each fix is general: a rule or a listing pattern, tested, never a project's own case.

- A shop's variant page sells the option it names: an 8000 mAh pack's page listing 1550, 3300 and 8000 mAh sizes is the 8000 mAh pack, with that pack's weight.
- A listing that names several sizes tells the buyer which option to choose; a choice of sizes ("1mm-10mm") states no size.
- A chip or standard name never identifies a product: a 180-pixel strip does not prove a single LED's count.
- A heatsink case for a board is not the board; a bare chip is not the board a design wires up.
- A motor behind a driver is fed through the driver's input range; a supply's plug carries its input current.
- A lift closes its design once per candidate motor, and the mass it is sized for settles.

## Buildable from the package

Each package has the bill with every part's listing, the words that prove each value and the option to choose, STEP and STL for every printed part, renders, a build book with a picture per step, a wiring sheet and firmware for the electronic ones, and the design review's open items to check by hand before ordering.
