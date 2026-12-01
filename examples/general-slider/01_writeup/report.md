# Motorized camera slider

Request: *a motorized camera slider with 60 cm travel for a 1.5 kg camera*

## What came out

- Cost: $111.25, the cheapest design found that does the job (no budget given)
- Requirements: 5 of 5 met
- Checks: 31 of 37 pass
- Calculations: 8 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Form_factor_%28mobile_phones%29 (cache, 2026-12-01).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| linear axis | linear_axis | rules: request words; model agrees | named in source |
| frame or structure | structure | rules: a rail needs end supports and feet; model agrees | not named in the sources read |
| controls | user_input | rules: a motion axis a person runs needs start, stop and direction controls | named in source |
| controller | controller | rules: something reads the sensors and drives the motors | named in source |
| power | power | rules: the electronics need a supply | named in source |
| electronics enclosure | enclosure | rules: the electronics need a box | named in source |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| linear axis | motor | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) | the force and speed the carriage needs | cheapest stepper giving 1.83 N*cm |
| linear axis | motor driver | Two Trees TMC2209 V2.0 Silent UART 3D Printer Driver + Heat Sink (Zpaxo (Shop)) | switches the motor current | stepper driver for the motor's current; shipping not stated by the shop: added at checkout |
| linear axis | rail | 4Pack 2020 Aluminum Extrusion V-Slot 700mm Black (Amazon) | guides the carriage straight | 696 mm of rail guides the carriage |
| linear axis | carriage wheels | Delrin V-Wheel (Aus3D (Shop)) |  | the carriage rolls on four wheels; shipping not stated by the shop: added at checkout |
| linear axis | eccentric spacers | Aluminium Spacers (Aus3D (Shop)) |  | two wheels on eccentrics take up the play; shipping not stated by the shop: added at checkout |
| linear axis | belt | G series 2mm pitch x 6mm wide Timing Belt (sold per METER) (SeeMeCNC (Shop)) |  | closed loop round the pulley and the idler; shipping not stated by the shop: added at checkout |
| linear axis | pulley | GT2 Timing Pulley 16/20 Tooth Bore 5mm 8mm Width 6mm 7075 Aluminium Gear Teeth Wheel (Kingroon 3D (Shop)) |  | 20 teeth on the motor shaft; shipping not stated by the shop: added at checkout |
| linear axis | idler | GT2 Pulleys and Idlers (80T, 20T, 16T, 6mm, 9mm) (Tensor3D (Shop)) |  | returns the belt at the far end; shipping not stated by the shop: added at checkout |
| controls | buttons | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | one per action | 2 push buttons |
| controller | controller board | Raspberry Pi Pico (My Store (Shop)) |  | cheapest board with the pins, buses and radio needed |
| power | wall supply | 12 Volt 2A Power Adapter Supply, AC 100-240V to DC 12 V Power Supply Transformer Charger Wall Plug (Amazon) |  | 12 V for the motors; the logic runs from a 5 V buck |
| power | DC jack | 2.1mm x 5.5mm Panel Mount DC Power Socket DC-022 (Switch Electronics | Your One Stop Component Shop (Shop)) |  | the supply plugs in here; shipping not stated by the shop: added at checkout |
| power | 5 V regulator | LM2596 Step-Down Adjustable DC-DC Switching Buck Converter (Addicore (Shop)) |  | 5 V for the logic from the 12 V supply |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-TRAVEL | Travel | 60 cm travel for a 1.5 kg camera | >= 600 mm | rail length less the carriage and end plates | 600.0 mm | PASS |
| REQ-LOAD | Load it carries or holds | 60 cm travel for a 1.5 kg camera | >= 1.5 kg | linear axis motor sized for this load (SEL torque check) | 1.5 kg | PASS |
| FUNC-LINEAR-AXIS | Function: linear axis | moves a carriage along a straight line | a part that does it, passing its checks | linear_axis | Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)), Two Trees TMC2209 V2.0 Silent UART 3D Printer Driver + Heat Sink (Zpaxo (Shop)) | PASS |
| FUNC-FRAME-OR-STRUCTURE | Function: frame or structure | carries the loads and holds the other parts where they work | printed parts that pass their strength and print checks | structure | printed motor end plate, printed idler end plate, printed carriage plate with 1/4-20 camera hole | PASS |
| FUNC-CONTROLS | Function: controls | lets the user start, stop, set or zero it | a part that does it, passing its checks | user_input | SPST Tactile Dome Push Button Momentary Switch 12mm x 10mm OFF - (ON) - (Vetco Electronics (Shop)) | PASS |

## Key numbers

- **linear axis**: travel_mm = 600, load_kg = 1.5, force_n = 1.296, speed_mps = 0.05, torque_need_sf_ncm = 1.833, motor_rpm = 75, vertical = False, resolution_mm = 0.0125, steps_per_mm = 80, rail_len_mm = 696
- **controller**: pins_needed = 5, adc_needed = 0, wifi = False, ble = False, controller = Raspberry Pi Pico (My Store (Shop)), logic_v = 3.3
- **power**: peak_w = 18.28, supply_draw_a = 1.532

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 48 g | 99.8 x 56.8 x 30.4 mm | 2.0 mm |
| printed enclosure lid | PETG | 18 g | 99.8 x 56.8 x 5.4 mm | 2.4 mm |
| printed motor end plate | PETG | 35 g | 80 x 30 x 108 mm | 2.48 mm |
| printed idler end plate | PETG | 24 g | 80 x 30 x 60 mm | 2.1 mm |
| printed carriage plate with 1/4-20 camera hole | PETG | 25 g | 80 x 70 x 6 mm | 6.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-LINEAR-AXIS-TORQUE | pass | linear axis: Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper Motor With 4-lead Cable (Cloudray Laser (Shop)) meets 1.83 N*cm |
| SEL-CONTROLLER | pass | Raspberry Pi Pico (My Store (Shop)): 5 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 18.3 W peak |
| SEL-FIT-DRIVER-SUPPLY-1 | pass | the motor supply is inside the motor driver's input range: wall supply [12.0] / motor driver [5.5, 28.0] (another listing of the same motor driver states it) |
| REV-HEIGHT-RASPBERRY PI PIC | WARN | Raspberry Pi Pico (My Store (Shop)): its listing gives 51 x 21 mm but no height; the box allows 10 mm for it: check it fits under the lid |
| REV-HEIGHT-2.1MM X 5.5MM PA | WARN | 2.1mm x 5.5mm Panel Mount DC Power Socket DC-022 (Switch Electronics | Your One Stop Component Shop (Shop)): its listing gives 18 x 13.6 mm but no height; the box allows 10 mm for it: check it fits under the lid |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 99.8 x 56.8 x 30.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 99.8 x 56.8 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_LID | pass | printed enclosure lid: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_LID | pass | printed enclosure lid: thinnest measured wall 2.40 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-MOTOR_END | pass | printed motor end plate: 80 x 30 x 108 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-MOTOR_END | pass | printed motor end plate: 1 solid, valid B-rep |
| REV-WALL-MOTOR_END | pass | printed motor end plate: thinnest measured wall 2.48 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-IDLER_END | pass | printed idler end plate: 80 x 30 x 60 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-IDLER_END | pass | printed idler end plate: 1 solid, valid B-rep |
| REV-WALL-IDLER_END | pass | printed idler end plate: thinnest measured wall 2.10 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-CARRIAGE | pass | printed carriage plate with 1/4-20 camera hole: 80 x 70 x 6 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-CARRIAGE | pass | printed carriage plate with 1/4-20 camera hole: 1 solid, valid B-rep |
| REV-WALL-CARRIAGE | pass | printed carriage plate with 1/4-20 camera hole: thinnest measured wall 6.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-FIT-BOARDS | pass | every board inside the box has 1 mm or more to the walls and lid |
| REV-HOLES | pass | no board with published mounting holes; boards sit on the floor on foam tape |
| REV-INT | pass | no two placed parts overlap |
| REV-VISION | WARN | vision model scored the renders 2/10: The motor and control box are not physically connected to the slider rail; they appear to be floating or loosely attached, which would cause instability and pot; There is no visible mounting mechanism for the camera itself. The orange plate is disconnected from the blue rail and has no attachment point for the camera bod; The motor is positioned too close to the center of the long rail, creating a significant imbalance that could cause the slider to tip or vibrate excessively.; The rail lacks any visible guide rails, bearings, or linear motion components. A 60cm travel distance with a 1.5kg load requires robust mechanical guidance to p; The overall proportions are unrealistic for the stated load and travel distance; the rail appears too thin and the motor too small to safely support the camera  |
| ERC-SUPPLY-RANGE-1 | WARN | linear axis: Two Trees TMC2209 V2.0 Silent UART 3D Printer Driver + Heat : its listing states no supply voltage; it is wired to the 12 V rail: check its page |
| ERC-SUPPLY-RANGE-2 | WARN | controller: Raspberry Pi Pico (My Store (Shop)): its listing states no supply voltage; it is wired to the 5 V rail: check its page |
| ERC-RAIL-CURRENT-3 | pass | power: 12 Volt 2A Power Adapter Supply, AC 100-240V to DC: 1.53 A peak against 2 A x 0.8 |
| ERC-RAIL-CURRENT-4 | pass | power: LM2596 Step-Down Adjustable DC-DC Switching Buck C: 0.12 A on the low rails against 3 A x 0.8 |
| ERC-INDUCTIVE-SWITCH-5 | pass | linear axis: Cloudray 40mm 0.42N.m 1.7A 2 Phase Nema17 Open Loop Stepper : a driver or switch stage in this sub-assembly |
| ERC-DRIVER-CURRENT-6 | WARN | linear axis: Two Trees TMC2209 V2.0 Silent UART 3D Printer Driv: current not stated |
| ERC-PIN-BUDGET-7 | pass | controller: 5 signals, each on its own pin of the Raspberry Pi Pico (My Store (Shop)) |
| ERC-CONNECTOR-CURRENT-8 | pass | power: 12 Volt 2A Power Adapter Supply, AC 100-: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 1.53 A |
| ERC-CONNECTOR-CURRENT-9 | pass | power: 2.1mm x 5.5mm Panel Mount DC Power Socke: barrel-5.5x2.1 rated 2.5 A (CUI PJ-002A 5.5 x 2.1 mm DC jack: 2.5 A rated); the build draws 1.53 A |
| ERC-WIRE-GAUGE-10 | pass | power: 3.3 V rail, 0.00 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-11 | pass | power: 5 V rail, 0.12 A peak: 28 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |
| ERC-WIRE-GAUGE-12 | pass | power: 12 V rail, 1.47 A peak: 26 AWG or thicker (chassis wiring ratings (Handbook of Electronic Tables and Formulas; PowerStream wire gauge table, chassis wiring column)) |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| carriage_mass | 0.25 kg | carriage plate, wheels and camera mount |
| linear_speed | 0.05 m/s | no speed in the request; 50 mm/s covers smooth video moves (a timelapse runs far slower) |
| linear_accel | 0.25 m/s^2 | gentle start and stop so the camera does not shake |
| rail_rolling_mu | 0.05 1 | rolling resistance of V-slot wheels on an aluminium rail, taken high to cover wheel preload and the belt |
| motor_torque_sf | 2.0 1 | torque margin over the worked-out need: stepper torque falls with speed, supply voltage and temperature, and a stepper that stalls loses its position |
| stepper_torque_at_speed | 0.5 1 | a hybrid stepper's pull-out torque falls with speed; at the low speeds of a slider or turntable about half the holding torque is available (makers' torque-speed curves, e.g. Oriental Motor PKP series) |
| microsteps | 16 1 | 1/16 microstepping, the setting most driver boards ship with (A4988, TMC2209 default MS pins) |
| controller_active_ma | 120 mA | Raspberry Pi Pico (My Store (Shop)): its listing states no active ma; an ESP32 board draws 80 to 240 mA with its radio on; a Pi Zero 2 W about 350 mA (makers' datasheets) |
| controller_sleep_ua | 150 A | Raspberry Pi Pico (My Store (Shop)): its listing states no sleep ua; a development board's regulator and USB chip keep drawing in deep sleep |

## Vision review

Score 2/10. The motor and control box are not physically connected to the slider rail; they appear to be floating or loosely attached, which would cause instability and pot; There is no visible mounting mechanism for the camera itself. The orange plate is disconnected from the blue rail and has no attachment point for the camera bod; The motor is positioned too close to the center of the long rail, creating a significant imbalance that could cause the slider to tip or vibrate excessively.; The rail lacks any visible guide rails, bearings, or linear motion components. A 60cm travel distance with a 1.5kg load requires robust mechanical guidance to p; The overall proportions are unrealistic for the stated load and travel distance; the rail appears too thin and the motor too small to safely support the camera 

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
