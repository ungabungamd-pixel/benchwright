# Design verification: CI for hardware

Every design Benchwright makes goes through the same verification as code goes through CI: a fixed set of stages,
run for every sub-assembly and for the whole design, each one a gate that passes, warns or fails. A design is
**verified** only when no stage fails anywhere. A warning names something to check by hand, such as a value a part's
listing leaves out; it does not fail the design.

The results are written with every design:

| File | What it is |
|---|---|
| `verification.md` | the stage table, one row per sub-assembly, and every finding that is not a pass |
| `verification.json` | the same, for tools: `verified`, `table` and `findings` |
| `design_review.md` | the results written for a person signing the design off: per sub-assembly what it does, the numbers that size it, its parts and their proof, every finding, the values taken without a source, and the open items as a checklist |

All three are in the package's `01_writeup/` folder too.

## The stages

| Stage | What it checks | Where its checks come from |
|---|---|---|
| requirements | every requirement the request states is met, with the value that meets it; a function the request names that no building block designs (`rules/scope.json`) is a requirement that fails | `design/general/requirements.py` |
| sizing | each block's physics: torque, force, resolution, runtime, heat, with the margins in `rules/actuators.json` | each block's sizer (`SEL-*` checks) |
| parts | every bought part is a live listing that proves each requirement it was bought for; a part no listing proves is a failure, and a value the design needed that the listing does not state is a warning | `design/general/live.py` and the part picker |
| fit | bought parts fit each other: plugs, stack patterns, pack voltage, radio protocol, driver current, supply range, sensor bus | `rules/compat.json` (`SEL-FIT-*`) |
| electrical | the electrical rule check: supply range, rail current against the source derated, logic levels both ways, a switching stage for every motor, pump, fan, solenoid and heater, driver current, pins, I2C addresses, lithium protection, connector and wire ratings, runtime | `rules/electrical.json` (`ERC-*`) |
| mechanical | printed parts are single solids, fit the printer bed, keep their walls, clear the boards and each other; holes land on standoffs; a printed part that carries a motor, fan or pump stays clear of every frequency it excites; every mechanism block (arm, servo positioner, gripper, conveyor, blinds) has its printed parts drawn (`REV-CAD-*`) | `design/general/review.py`, `vib.py` and `rules/vibration.json` (`REV-*`) |
| firmware | the firmware is written for the controller bought, drives or reads every pin on the wiring sheet (a row it leaves untouched, or a pin it needs that the sheet does not wire, fails), and compiles when `arduino-cli` and the board's core are installed (otherwise the stage says it did not run) | `design/general/electrical.py` |
| record | every listing the run read is recorded, and the model's answers, so a replay rebuilds the same design | the run's `lookups.jsonl` and `cassette.jsonl` |

## Running it in CI

`benchwright verify` reads a finished design's verification and exits 1 when it does not pass:

```
benchwright verify runs/my-design
```

With `--replay` it rebuilds each design twice from its recording, with no network and no model, and fails when either
rebuild does not verify or the two differ. This is the check to run on every change to a repository of designs:

```
benchwright verify --replay designs/*/08_live_run
```

A GitHub Actions job for a repository that keeps its designs' recordings:

```yaml
name: hardware
on: [push, pull_request]
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install "benchwright[cad] @ git+https://github.com/ungabungamd-pixel/benchwright"
      - run: benchwright verify --replay designs/*/08_live_run
```

To compile the firmware in CI too, install `arduino-cli` and the cores your controllers use before the verify step
(for example `arduino-cli core install arduino:avr esp32:esp32`); the firmware stage then compiles each sketch for
the board it was written for.

## The rules behind the gates

| File | What it holds |
|---|---|
| `rules/electrical.json` | each electrical rule: what it checks, the limit and where the limit comes from |
| `rules/actuators.json` | how each actuator kind is sized (stepper, geared stepper, DC gear motor, servo, linear actuator, solenoid, pump, fan, heater, brushless with propeller) and the margins, with reasons |
| `rules/components.json` | building blocks a standard sets: ball bearing series and their static ratings, wood screw diameters, clearance holes, wire ampacity, connector ratings, GT2 belt pitch, the I2C address each common chip answers at, LED current |
| `rules/compat.json` | how two bought parts must fit each other |
| `rules/roles.json` | what each bought part's listing must and must not be (a load-cell amplifier is a board, not a bare chip), and the plain sentence the parts list gives for it |
| `rules/vibration.json` | what each vibration source excites (shaft speed, a stepper's full-step rate, a fan's blade-pass) and the separation margin |
| `rules/needs.json` | what the build needs before it can be used: parts bought to run it (the USB cable that fits the board's socket) and the tools for the bench |
| `rules/fpv.json` | first-person video: the video systems, the default (analog), and how the transmitter is powered |
| `rules/shops.json` | one cart: the preferred shop (Amazon) unless another saves more than $10 on a part or the preferred shop's delivery is over two weeks |

Each is data: a rule changes by editing its file, and every design after that is checked against the change.
