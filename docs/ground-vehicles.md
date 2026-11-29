# Ground vehicles: the RC car path

Benchwright is not only for drones. A request for an RC car, truck, buggy or rover takes the ground path
(`benchwright/design/ground/`), and ends in the same numbered folders as a drone: report, bill, build book, 3D files,
wiring, set-up sheet and every calculation.

```
benchwright design "a small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase in fields; it has to be faster than a dog"
```

The worked example is in [examples/rc-car-dog-chase](../examples/rc-car-dog-chase/00_README.md).

## What the path does

| Stage | What happens |
|---|---|
| 1 requirements | The request becomes a `GroundSpec`: kind, remote or autonomous, terrain, what it must outrun, a speed target, a budget if one is stated. A model reads it first when one is running; a field it gives counts only when the request has words for it. |
| 2 concept | A ready-to-run vehicle, bought whole, plus printed parts. "Commercially available parts" makes a bought car the cheapest way to get a matched motor, ESC, servo, radio and chassis. |
| 3 chassis | The printed parts in CadQuery, sized from each vehicle's published track: a TPU bumper cover with a 25 mm crush space and rounded edges, and TPU tethers for the body pins. |
| 4 verify | Every vehicle in `data/rc_vehicles.json` through the same engcalc checks (below). |
| 5 optimise | The pick. With no budget in the request, the cheapest design that meets every requirement. With a budget, the fastest that meets every requirement within it. |
| 6 manual | Renders, an 8-step build book, the wiring page and the radio set-up sheet. |

## The checks

| Check | How | Calculators |
|---|---|---|
| Speed on the terrain asked for | A test speed if a page gave one, else the maker's claim times 0.908 (the one measured-to-claimed ratio found). That pavement speed gives the wheel power; the same power gives the speed on grass, solved and then checked. | `power_motors.wheel_drive_sizing`, `fluids.drag_force` |
| Field | Tyres at least twice the grass height, clearance at least 0.8 times it (50 mm grass unless the request says long grass). | |
| Launch | Time and distance to the target speed at grass grip. | `dynamics_vibration.linear_motion_constant_acceleration` |
| Turning | Whether it slides or tips first in a hard turn. | `dynamics_vibration.tip_over_stability` |
| Battery | Current at full speed against 80 % of the pack's C rating; run time. | |
| Dog impact | Energy and force at full speed and at the transmitter's lowest throttle limit. Always a warning: drive away from dogs. | `dynamics_vibration.impact_stopping_force`, `dynamics_vibration.kinetic_energy` |
| Dog safety | Hard-case pack (an error if the case isn't stated), tethered body pins, the bumper cover, a throttle limit for play. | |
| Printed parts | Mass and cost. | `materials.filament_properties`, `manufacturing.fdm_part_mass_estimate` |
| Priced | The whole bill in US dollars: vehicle, a battery and a charger that fit if they aren't in the box. A design that isn't fully priced can't be chosen. | |

No new engcalc calculators were needed; the ones above already existed.

## Rules added

- **The no-budget rule** (both paths): with no budget in the request, the engine picks the cheapest design that meets
  every requirement, whatever the scoring weights say. The drone optimiser (`optimise.py`) follows it too.
- **Faster than a dog:** the target is the fastest common breed (border collie, German shepherd, boxer, 48.3 km/h)
  plus 10 %, 53.1 km/h. Naming a greyhound or another sighthound-fast breed in the request uses the greyhound, 72.4
  km/h, plus 10 %. Speeds from rover.com's breed table (no study cited) and dogster.com for the collie.
- **Remote or autonomous:** when both are allowed, remote control is used: every ready-to-run car comes with its
  radio, and autonomy adds a computer, GPS and obstacle sensing that cost more and don't make it faster.
- **A value no page gave fails the check that needs it** ("not shown"). Benchwright never guesses a pass.

## Assumptions

Each is in `data/rc_vehicles.json` under `assumptions`, with its reason: the 0.908 claim derate, rolling resistance
0.015 on asphalt and 0.1 on grass (no published grass value was found), drag coefficient 0.9 on width times height,
grass grip 0.6, centre of mass at 40 % of the height, 70 % battery-to-wheel efficiency, 50 mm grass and a 25 mm
bumper crush depth. The report repeats them and shows how the grass speed moves with half the drag coefficient.

## Adding a vehicle

Add an entry to `vehicles` in `benchwright/design/data/rc_vehicles.json` with every number its pages give and `null`
for the rest, each with where it was read and when. Add a battery or charger the same way if the vehicle doesn't come
with one. Run `pytest tests/test_ground.py`.
