# Motorized camera slider

Request: *a motorized camera slider with 60 cm travel for a 1.5 kg camera*

## What came out

- Cost: $168.16, the cheapest design found that does the job (no budget given)
- Requirements: 5 of 5 met
- Checks: 21 of 23 pass
- Calculations: 8 engcalc calculations

## Sub-assemblies

Breakdown checked against: https://en.wikipedia.org/wiki/Camera_dolly, https://en.wikipedia.org/wiki/Motion_control_photography (cache, 2026-11-29).

| Sub-assembly | Block | Why it is there | Source check |
|---|---|---|---|
| rail and carriage | linear_axis | archetype: camera slider; model agrees | named in source |
| end plates and feet | structure | archetype: camera slider; model agrees | named in source |
| controller | controller | archetype: camera slider; model agrees | named in source |
| controls | user_input | archetype: camera slider | named in source |
| power | power | archetype: camera slider; model agrees | named in source |
| electronics box | enclosure | archetype: camera slider | not named in the sources read |

## Parts and what each does

| Sub-assembly | Part | Chosen | Function | Why this one |
|---|---|---|---|---|
| rail and carriage | motor | STEPPERONLINE/OYOSTEPPER 17HS08-1004S NEMA 17 pancake stepper, 42x42x20 mm, 1.0 A, 13 N*cm | the force and speed the carriage needs | cheapest stepper giving 4.93 N*cm |
| rail and carriage | motor driver | Pololu #1182 A4988 Stepper Motor Driver Carrier | switches the motor current | drives the stepper |
| rail and carriage | rail | V-Slot 2020 aluminium extrusion, 1.5 m, silver (Printed Solid V-Rail, EOL) | guides the carriage straight | 696 mm of rail |
| rail and carriage | carriage wheels | OpenBuilds Solid V Wheel Kit, Delrin (MakerTechStore, 1 kit) |  | carriage rolls on four wheels |
| rail and carriage | eccentric spacers | OpenBuilds Eccentric Spacer, Mini size, 6 mm height (MakerTechStore) |  | two wheels on eccentrics take up the play |
| rail and carriage | belt | GT2 2 mm pitch timing belt, 6 mm wide, 5 m cut length (ServoCity 3426-0006-0005) |  | closed loop round the pulley and the idler |
| rail and carriage | pulley | GT2 pinion pulley 20T, 5 mm bore (ServoCity 3422-0005-0020) |  | 20 teeth on the motor shaft |
| rail and carriage | idler | GT2 timing belt idler pulley for 6 mm belt, 4-pack (ServoCity 3427-0002-0001) |  | returns the belt at the far end |
| controller | controller board | Seeed Studio XIAO ESP32C3 |  | cheapest board with the pins, buses and radio needed |
| controls | buttons | Tactile Button switch (6mm) x 20 pack (Adafruit #367) | one per action | 2 push buttons |
| power | wall supply | Adafruit 12V DC 1000mA regulated switching power adapter, UL listed (#798) |  | 12 V for the motor; the logic runs from a 5 V buck |
| power | DC jack | Adafruit Panel Mount 2.1mm DC barrel jack (#610) |  | the supply plugs in here |
| power | 5 V regulator | Pololu 5V, 3.2A Step-Down Voltage Regulator D36V28F5 (#3782) |  | 5 V for the logic from the 12 V supply |

## Requirements traceability

Every stated requirement is a must-pass rule.

| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |
|---|---|---|---|---|---|---|
| REQ-TRAVEL | Travel | 60 cm travel for a 1.5 kg camera | >= 600 mm | rail length less the carriage and end plates | 600.0 mm | PASS |
| REQ-LOAD | Load it carries or holds | 60 cm travel for a 1.5 kg camera | >= 1.5 kg | linear axis motor sized for this load (SEL torque check) | 1.5 kg | PASS |
| FUNC-RAIL-AND-CARRIAGE | Function: rail and carriage | a straight rail the camera carriage rolls along, driven by a belt | a part that does it, passing its checks | linear_axis | STEPPERONLINE/OYOSTEPPER 17HS08-1004S NEMA 17 pancake stepper, 42x42x20 mm, 1.0 A, 13 N*cm, Pololu #1182 A4988 Stepper Motor Driver Carrier | PASS |
| FUNC-END-PLATES-AND-FEET | Function: end plates and feet | hold the motor and the idler at the rail ends and stand the slider on a table or tripods | printed parts that pass their strength and print checks | structure | printed motor end plate, printed idler end plate, printed carriage plate with 1/4-20 camera hole | PASS |
| FUNC-CONTROLS | Function: controls | start, stop and speed | a part that does it, passing its checks | user_input | Tactile Button switch (6mm) x 20 pack (Adafruit #367) | PASS |

## Key numbers

- **rail and carriage**: travel_mm = 600, load_kg = 1.5, force_n = 3.483, speed_mps = 0.5, torque_need_sf_ncm = 4.927, motor_rpm = 750.1, vertical = False, resolution_mm = 0.0125, steps_per_mm = 80, rail_len_mm = 696
- **controller**: pins_needed = 5, adc_needed = 0, wifi = False, ble = False, controller = Seeed Studio XIAO ESP32C3, logic_v = 3.3
- **power**: peak_w = 8.607

## Printed parts

| Part | Material | Mass | Bounding box | Thinnest wall (measured) |
|---|---|---|---|---|
| printed enclosure box | PETG | 29 g | 96.4 x 26.6 x 26.4 mm | 2.0 mm |
| printed enclosure lid | PETG | 8 g | 96.4 x 26.6 x 5.4 mm | 2.4 mm |
| printed motor end plate | PETG | 35 g | 80 x 30 x 108 mm | 2.48 mm |
| printed idler end plate | PETG | 24 g | 80 x 30 x 60 mm | 2.1 mm |
| printed carriage plate with 1/4-20 camera hole | PETG | 25 g | 80 x 70 x 6 mm | 6.0 mm |

## Checks

| Check | Result | Detail |
|---|---|---|
| SEL-RAIL-AND-CARRI-TORQUE | pass | rail and carriage: STEPPERONLINE/OYOSTEPPER 17HS08-1004S NEMA 17 pancake stepper, 42x42x20 mm, 1.0 A, 13 N*cm meets 4.93 N*cm |
| SEL-CONTROLLER | pass | Seeed Studio XIAO ESP32C3: 5 GPIO and 0 ADC needed |
| SEL-POWER | pass | wall supply for 8.6 W peak |
| REV-SIZE-ADAFRUIT PANEL MOU | WARN | Adafruit Panel Mount 2.1mm DC barrel jack (#610): no page gave its size, so the box was drawn without it; measure the board and add its size to the catalog |
| REV-BED-ENCLOSURE_BOX | pass | printed enclosure box: 96.4 x 26.6 x 26.4 mm, fits on a 220 x 220 x 250 mm bed |
| REV-SOLID-ENCLOSURE_BOX | pass | printed enclosure box: 1 solid, valid B-rep |
| REV-WALL-ENCLOSURE_BOX | pass | printed enclosure box: thinnest measured wall 2.00 mm (2nd percentile of 1500 rays) against 1.35 mm (3 line widths) |
| REV-BED-ENCLOSURE_LID | pass | printed enclosure lid: 96.4 x 26.6 x 5.4 mm, fits on a 220 x 220 x 250 mm bed |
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
| REV-VISION | WARN | vision model scored the renders 3/10: The motor mount (orange plate) is positioned too close to the center, creating a large unsupported span on either side which will cause significant deflection a; The blue block appears to be a separate component floating in the air with no visible mounting holes or connection points to the rail.; The blue L-brackets at the ends are extremely thin and lack any visible mounting holes or thickness, making them highly susceptible to bending under load.; The overall scale of the rail and brackets seems inconsistent; the brackets appear disproportionately small for a 60cm travel rail.; There is no visible mechanism shown for how the motorized slider moves along the rail (e.g., a carriage, rail, or track). |

## Assumptions

Values the request and the catalog did not give, with the reason for each.

| Value | Used | Why |
|---|---|---|
| carriage_mass | 0.25 kg | carriage plate, wheels and camera mount |
| linear_speed | 0.5 m/s | the planner model's estimate for this project (moderate speed for smooth panning) (planner (estimate)) |
| linear_accel | 1.5 m/s^2 | the planner model's estimate for this project (smooth motion for camera stability) (planner (estimate)) |
| rail_rolling_mu | 0.05 1 | rolling resistance of V-slot wheels on an aluminium rail, taken high to cover wheel preload and the belt |
| motor_torque_sf | 2.0 1 | torque margin over the worked-out need |

## Vision review

Score 3/10. The motor mount (orange plate) is positioned too close to the center, creating a large unsupported span on either side which will cause significant deflection a; The blue block appears to be a separate component floating in the air with no visible mounting holes or connection points to the rail.; The blue L-brackets at the ends are extremely thin and lack any visible mounting holes or thickness, making them highly susceptible to bending under load.; The overall scale of the rail and brackets seems inconsistent; the brackets appear disproportionately small for a 60cm travel rail.; There is no visible mechanism shown for how the motorized slider moves along the rail (e.g., a carriage, rail, or track).

## How you check it

Every part lists the page its price and size came from, every calculated value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows what satisfies it. Confirm each part against its own listing before you order.
