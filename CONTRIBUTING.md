# Contributing

Thanks for helping. Two parts, two rules:

- **engcalc/** is Python standard library only, and every equation, table row and constant carries a citation and a
  confidence tag. A new calculator needs typed inputs with units and valid ranges, and at least two golden tests from
  a published worked example, a standard, or hand-checked arithmetic. See `engcalc/CONTRIBUTING.md`.
- **benchwright/** (the agent) talks to models only through Lemonade's API. The agent, router, engcalc tools and MCP
  server are standard library only, apart from the optional `mcp` package for the MCP server. The design pipeline
  (`benchwright/design/`) also needs the `cad` extra (CadQuery, OCP, trimesh, shapely, matplotlib and the rest listed
  in `pyproject.toml`).

## Set up a development environment

From the repository root, in a fresh virtual environment:

```
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -e ".[cad,mcp,dev]"
python -m pip install pytest
```

The `dev` extra only adds Pillow; pytest is not in any extra, so install it as above. The `cad` extra pins
`cadquery==2.8.0` and `cadquery-ocp==7.9.3.1.1`, which must stay together (CadQuery 2.8 needs OCP below 8).

Check it works without a GPU:

```
benchwright profiles
benchwright router test "draw me a schematic" --local
benchwright design "a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 450 dollars" --offline -o /tmp/bw-check
```

Lemonade is only needed for live model runs (`benchwright doctor`, `design` without `--offline`, `ask`, `check`).

## Run the tests

```
python -m pytest -q -m "not slow"        # fast tests, a few seconds
python -m pytest -q -m slow              # full pipeline runs with CadQuery, about a minute
python -m pytest -q                      # everything
```

Tests that run the whole design pipeline are marked `@pytest.mark.slow` (the marker is declared in
`pyproject.toml`). Mark any new test that builds CAD the same way. Shared fixtures are in `conftest.py`;
`tests/fake_specialists.py` is a stand-in model for testing gates without Lemonade.

engcalc has its own tests and self-check:

```
cd engcalc && python -m unittest discover -s tests -t . && cd ..
python -m engcalc test                   # must end with RESULT: OK
```

Before a pull request:

```
cd engcalc && python -m unittest discover -s tests -t . && cd ..
python -m pytest -q
python bench/tool_eval/run_eval.py --mock
```

CI runs `python -m unittest discover -s tests -t .` at the root, which picks up only the unittest-style tests;
pytest runs those and the pytest-style ones, so use pytest locally. `run_eval.py --mock` writes its results into
`bench/results/`.

If you change a profile in `benchwright/configs/`, regenerate its router with `benchwright -p <name> router build`
(a test checks the committed JSON in `routers/` matches).

## Code layout

Top level:

| path | what it is |
|---|---|
| `benchwright/` | the agent, the command line, profiles, the router, the MCP server, and the design pipeline |
| `benchwright/configs/` | shipped machine profiles (TOML), one per memory size |
| `benchwright/design/` | the design pipeline: one sentence in, a checked drone design and build book out |
| `benchwright/design/data/` | the general parts catalog, materials, learned formulas |
| `benchwright/rules/` | function rules, part roles, lift, firmware and flight-controller settings |
| `benchwright/picker/` | the part picker: requirement sets, Shop's catalog and Amazon, proof, run cache |
| `benchwright/pcb/` | netlist IR, KiCad S-expression reader and writer, netlist checks and the buck block, ported from carrier-forge |
| `engcalc/` | the cited engineering calculators (standard library only), with their own tests and `CONTRIBUTING.md` |
| `cadforge/` | CadQuery part and assembly tools from the earlier forge stack; the design pipeline does not import it |
| `forge_interfaces/` | shared interfaces and environment settings used by `cadforge` and the test fixtures |
| `routers/` | the committed router JSON for each profile (`NAME.json` rules, `NAME.llm.json` LLM router) |
| `bench/` | benchmarks: per-role bake-off (`roles.py`, `role_box.py`, `roles/`), speed (`speed.py`), tool-call eval (`tool_eval/`), results |
| `demo/` | the scripted demo (`run_demo.py`, mock scripts, shot list) |
| `examples/` | example inputs and outputs for the agent (cad, coding, pcb, photo check, mock demo output) |
| `tests/` | the test suite (pytest) |
| `docs/` | the documentation (below) |

`benchwright/` modules:

| module | what it does |
|---|---|
| `cli.py` | the `benchwright` command and its subcommands |
| `config.py` | loads profiles, picks one for `-p auto`, resolves the llama.cpp backend |
| `lemonade.py` | a small standard-library client for the Lemonade Server API |
| `router.py` | builds the `collection.router` policy for a profile and evaluates it locally |
| `agent.py` | the `ask` agent: one Lemonade server, the router, engcalc for every number |
| `tools.py` | the engcalc tool schemas, dispatch and call trace for the agent |
| `vision.py` | `check`: a photo or sketch of a part to a cited strength check |
| `mcp_server.py` | engcalc and the design tools as an MCP server |
| `install.py` | `install`: adds the MCP server to coding agents' configs |
| `mock_server.py` | a standard-library stand-in for Lemonade, for tests, CI and `demo --mock` |

`benchwright/design/` modules:

| module | what it does |
|---|---|
| `pipeline.py` | runs the stages in order and writes the outputs |
| `spec.py` | stage 1: one sentence to a `DesignSpec` |
| `requirements.py` | what the person asked for, held to the letter, and how each requirement is measured |
| `propulsion.py` | stages 2 to 4: concept, propulsion sizing, power and control architecture |
| `catalog.py` | where parts come from (the offline catalog) |
| `gripper.py` | the claw, sized from the heaviest item it must hold |
| `chassis.py` | stages 5 and 7: layout and the printed chassis in CadQuery |
| `board.py` | stage 6: the power board |
| `esc.py` | a per-motor ESC power stage, not generated and not for fabrication (high-side gate pad on the wrong pin) |
| `board_report.py` | the board validation PDF |
| `fab.py` | Gerbers, drill, BOM and placement files for JLCPCB, read back and checked |
| `harness.py` | stage 7b: every wire as a routed path with gauge, length and mass |
| `wiring.py` | the wiring diagram, connection table and cut list for the builder |
| `fasteners.py` | every screw, nut, standoff and small part, placed |
| `verify.py` | stage 8: mass, centre of gravity, clearance and printability checks |
| `firmware.py` | stage 9b: an ArduPilot or Betaflight starting point that matches the wiring |
| `specialists.py` | the three specialist model jobs and the gate each answer must pass |
| `optimise.py` | stage 10: cheaper, better and sexier variants, scored the same way |
| `rationale.py` | why each part is in the build, and the scope check |
| `ledger.py` | every engcalc call a design makes, in order, and the event stream |
| `llm.py` | the pipeline's view of Lemonade: live, offline and replay modes |
| `state.py` | the design as it moves through the stages: parts, numbers, checks, BOM |
| `render.py` | renders for the report, the looks score and the build book |
| `manual.py` | the build book PDF |
| `skillart.py` | line drawings for the build book's technique pages |
| `workshop.py` | the tools the build needs, and the skill pages |
| `report.py` | the project report PDF |
| `trace.py` | `model_trace.md`: every model call in a run |
| `cadsandbox.py` | runs model-written CadQuery in a separate, restricted process |
| `carts.py` | turns the BOM into shop carts and tests the cart links |
| `lookup.py` | checks board parts at JLCPCB and prices parts at shops |
| `console.py` | the live view, for runs and replays |
| `record.py` | `record`: a run to a demo video (needs ffmpeg) |

## Where the docs live

| file | for |
|---|---|
| `README.md` | what Benchwright is and the quick start |
| `docs/README.md` | the index of the docs folder |
| `docs/getting-started.md` | install Lemonade and Benchwright, first run |
| `docs/how-it-works.md` | what each model does in a run, and the gate that checks it |
| `docs/value-sources.md` | where every number Benchwright uses comes from |
| `docs/tweaking.md` | how to change profiles, parts, calculators, checks, the build book and shops |
| `docs/troubleshooting.md` | error messages and their fixes |
| `docs/mcp-tools.md` | the MCP server's tools |
| `docs/hardware-run.md` | the benchmark run on real hardware |
| `docs/overview.md` | the one-page overview |
| `engcalc/CONTRIBUTING.md` | the calculator contract |
| `bench/roles/roles.md` | the per-role bake-off results |

Write docs in plain Markdown, in short sections, and check that every command in them runs.

## Good first contributions

A profile for your machine (with `bench/speed.py` results), parts for the catalog (see `docs/tweaking.md`), new
tool-eval cases (expected values must come from engcalc via `bench/tool_eval/build_cases.py`), router rules for a
domain we route badly, and more photo-check part types (plates, shafts, bolt groups).
