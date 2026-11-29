# How Benchwright works with each model

Benchwright never trusts a model with a number or a shape it can check. Each model gets one narrow job, its answer
comes back as JSON against a strict schema, and a gate made of rules checks it. A passing answer goes into the
design. A failing one is logged and the rule result is used instead, so the run always finishes with a design that
passes every check.

```mermaid
flowchart LR
    P[Your prompt] --> H[Benchwright harness]
    H -->|which model plays this role?<br/>configs/gpu-*.toml| L{Lemonade<br/>/load, /unload, max_loaded_models}
    L --> M1[general: plans, reads the request]
    L --> M2[helper: small reads, objective weights]
    L --> M3[mechanical: CadQuery for the claw finger]
    L --> M4[pcb: copper widths]
    L --> M5[coding: ArduPilot parameters]
    L --> M6[vision: scores the renders]
    M1 & M2 & M3 & M4 & M5 & M6 -->|JSON answer| G{Gate}
    G -->|every check passes| D[Design uses the model's answer]
    G -->|any check fails| R[Design uses the rule result<br/>engcalc, parametric CAD, wiring rules]
    D & R --> O[CAD, board, firmware, carts, build book]
    G -.-> T[model_trace.md: model, request, answer, each check]
```

## One call, end to end

For every call the harness does the same five things, and `model_trace.md` in each run folder records all of them.

1. **Picks the model.** The profile says which model plays the role, for example `gpu-24gb` gives `mechanical` to
   Qwen3.5-9B. If it isn't loaded, the harness calls Lemonade's `/load` and Lemonade evicts the least recently used
   model once `max_loaded_models` is reached.
2. **Sends a narrow request.** A short system prompt, the exact inputs (numbers already worked out by engcalc), and a
   strict JSON schema in `response_format`, with thinking off and temperature 0.2.
3. **Gets JSON back** through `/api/v1/chat/completions`.
4. **Runs the gate** for that role (below). Every check is logged with its result and the detail behind it.
5. **Uses the answer or the rule.** The trace records `used: model` or `used: rules` with the reason.

## The gates, with real answers from the bake-off

These are answers the models gave through Lemonade on a rented 48 GB cloud GPU on 2026-11-28 (`bench/roles/answers.jsonl`).

### Planner: reading the request

Request: *a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 450 dollars*.
Qwen3.5-4B answered with `payload_g 150`, `flight_time_min 15`, `budget_usd 450`, `use delivery`.

| Check | Result |
|---|---|
| payload_g | pass: 150 from the model, request says 150 |
| flight_time_min | pass: 15 |
| budget_usd | pass: 450 |
| numbers not in the request | ignored: the model added a 220 mm diagonal and 4.7 in props, which the request never gave |

### Mechanical: CadQuery for the claw finger

The harness sends the pivot, tip, thickness and arm width, and asks for `finger()` drawn on the XZ plane. The code
runs in a sandbox (only `cadquery` and `math`, no files, a time limit), the STEP comes back, and the harness joins it
to its own gear hub. Then it checks one solid, a valid B-rep, thickness, that it stays in its envelope, reaches the
tip, has a continuous arm, is an arm rather than a block, and has a sane volume.

The CadQuery-tuned 7B answered with a rectangle from the pivot to the tip:

```python
def finger(r, tip_x, tip_z, t, w):
    p = cq.Workplane('XZ').moveTo(r, 0)
    p = p.lineTo(tip_x, 0).lineTo(tip_x, tip_z).lineTo(r, tip_z).lineTo(r, 0)
    p = p.close().extrude(t / 2, both=True)
    return p
```

| Check | Result |
|---|---|
| safe to run | pass: only cadquery and math, no files |
| runs, one solid, valid solid, thickness | pass |
| stays in its envelope, reaches the tip, continuous arm | pass |
| an arm, not a block | **fail**: solid 10 mm off the arm at (24, -16) |
| volume | pass: 8.2 cm3 against 5.8 cm3 parametric |

Used: the parametric jaw. This answer passed the first version of the gate, which is why the "arm, not a block"
check exists now (`tests/test_specialists.py::test_block_is_not_a_finger`).

Qwen3.8-27B wrote the only finger that passed every check (an arm polygon plus a hook, unioned), but
failed five of six tries: it wrote `import cq` when the prompt says `cq` is already there, unioned onto an empty
workplane, or ran past its envelope.

### PCB: copper widths

The harness sends each power net's current, the copper weight and the allowed temperature rise. engcalc's
IPC-2221 calculator works out the same widths, and the gate compares them (within 25 % counts as the same chart
reading).

Qwen3.5-4B said the +5 V net at 0.87 A needs 0.32 mm. engcalc says 0.06 mm. Both say the 0.8 mm routed trace is
enough, but the width is five times off, so the gate fails it and the board review uses engcalc's numbers. No model
passed this gate: board widths always come from engcalc.

### Coding: ArduPilot parameters for the claw

Qwen3.8-27B answered with `SERVO9_FUNCTION 100`, `GRIPPER_GRAB 1833`, `RANGEFINDER0_TYPE 1` and others.

| Check | Result |
|---|---|
| SERVO9_FUNCTION | fail: 100, must be 28 (gripper) |
| GRIPPER_GRAB, RANGEFINDER0_TYPE and 8 more | fail: not parameters this wiring uses |
| complete | fail: missing GRIP_ENABLE, GRIP_TYPE, GRIP_GRAB, RNGFND1_TYPE, RNGFND1_ADDR, RNGFND1_ORIENT |

Used: the rule parameters (`GRIP_GRAB 1833`, `RNGFND1_TYPE 16` and the rest). Every model made up parameter names,
so firmware always comes from the rules.

### Vision: scoring the renders

MiniCPM-V-4.6 scored the claw drone's render 8 out of 10: "proportionally correct parts, tidy wire
routing, and a finished look". The gate only checks for a score from 0 to 10 with a reason, because looks are a
judgement and only steer the optimiser's looks weight.

## What the bake-off decided

`bench/roles.py` builds the jobs from these same gates, `bench/role_box.py` runs them next to Lemonade, and
`bench/roles/roles.md` has every table. A specialist stays in a profile only if it passes at least as many checks as
that profile's general model and saves more time than its load costs.

- **Planner, helper, vision:** every Qwen model passed every check, so the smallest that fits plays them. LFM3-1.7B
  missed one weight read, so Qwen3-4B-Instruct took the helper role where there is room for a second model.
- **Mechanical:** no specialist beat the generalist. The CadQuery-tuned 7B (CC-BY-NC-SA, non-commercial) wrote blocks.
  The parametric jaw covers every miss.
- **PCB and coding:** engcalc and the wiring rules decide. Qwen3-Coder-30B-A3B did no better
  than the 27B and is not loaded.
- **24 GB:** the 9B mix passed the same checks as the single 27B except one claw finger. The mix is the default; `gpu-24gb-single` is there for the stronger CAD try.

Load times were 1.5 to 5.4 s per model from an NVMe disk cache. A home PC's first load reads from its own disk. The
later 8 GB runs peaked at 4858 MiB of GPU memory.
