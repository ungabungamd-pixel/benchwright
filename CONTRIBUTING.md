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
| `benchwright/design/data/` | standard stock (fasteners and material), materials, learned formulas |
| `benchwright/rules/` | function rules, part roles, fit, electrical, actuator and building-block rules, lift, firmware and flight-controller settings |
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
| `pipeline.py` | one request in, a build package out, through the one design path in `general/` |
| `ledger.py` | every engcalc call a design makes, in order, and the event stream |
| `llm.py` | the pipeline's view of Lemonade: live, offline and replay modes |
| `state.py` | the design as it moves through the stages: parts, numbers, checks, BOM |
| `render.py`, `doc.py`, `package.py` | renders, PDF building blocks and the package folders |
| `trace.py` | `model_trace.md`: every model call in a run |
| `console.py` | the live view, for runs and replays |
| `record.py` | `record`: a run to a demo video (needs ffmpeg) |

`benchwright/design/general/` modules:

| module | what it does |
|---|---|
| `pipeline.py` | the stages in order: request, breakdown, parts, selection, housing, review, package |
| `spec.py` | the request read into needs, numbers only from the request's words |
| `blocks.py`, `breakdown.py` | the block vocabulary and the breakdown into sub-assemblies |
| `select.py` | each block's sizer: physics from engcalc, then the part bought live |
| `live.py` | buying a part live the same way for every kind: role rules, stated specs, the block's check |
| `lift.py` | the lift block: propeller class, pack voltage, motors closed one by one against the all-up mass |
| `compat.py` | bought parts fitting each other (`rules/compat.json`) |
| `erc.py` | the electrical rule check (`rules/electrical.json`) |
| `verify.py` | the verification stages for every sub-assembly and the design review |
| `stock.py` | standard fasteners and stock material (`data/stock.json`) and the part-record helpers |
| `housing.py`, `review.py` | the printed enclosure and frame in CadQuery, and their geometry checks |
| `mechanisms.py` | printed mechanisms: pan-tilt yoke and camera bracket, lever banks, arm links, gripper jaws, conveyor rails and rollers, blind motor bracket |
| `electrical.py`, `io.py`, `fcconfig.py` | pin plan, wiring, firmware and flight controller settings |
| `requirements.py` | each stated requirement and how it is measured |
| `outputs.py` | the report, build book, parts sheet and package |
| `learned.py`, `sources.py`, `params.py` | the learned formula table, the breakdown's sources, the planner's gated arguments |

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

A profile for your machine (with `bench/speed.py` results), listing patterns and rules (see `docs/tweaking.md`), new
tool-eval cases (expected values must come from engcalc via `bench/tool_eval/build_cases.py`), router rules for a
domain we route badly, and more photo-check part types (plates, shafts, bolt groups).
