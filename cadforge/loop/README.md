# cadforge.loop: the CAD LLM loops (P3) and the `cadforge check` engine (P2)

HARNESS_DESIGN §3.3.2 to §3.3.9, §3.0 (retry table), §6.1 P2/P3. Phase 1 is **plumbing**: 8-9B Ollama models are
not expected to build parts. The gate is that every run terminates correctly with 0 false "clean".

## Stages (`pipeline.py`)

`run_stage(stage, layout, llm, params) -> dict` is what `forge.lanes.cad` wraps as one StepRecord per stage.
`run_pipeline(layout, llm, params)` runs every stage that is not done yet.

| Stage | Module | Exit |
|---|---|---|
| s0_intake | `intake.py` | brief.json. If there are open questions: `{"terminal": "needs_owner", "options": [...]}` |
| s1_plan | `planner.py` | project.yaml. `finalize_tree` is accepted only after a validated proposal |
| s2_interfaces | `interface_designer.py` | node.yaml (`locked: true`) and the contracts |
| s3_parts | `builder.py` | one builder loop per part. Instances (`contract.meta.instance_of`) reuse their prototype |
| s4_integrate / s5_root | `integrator.py` | node `frozen`, or `needs_owner` with lettered options |
| s6_export | engine `export()` | runs only when the root is frozen; exits clean only on its own A15/A16 verdict |
| s7_look | none | skipped in Phase 1 ("visual review skipped") |
| s8_report | `report.py` | out/report.md and job_result.json. Numbers come from the job JSON only |

A stage output carrying `"terminal"` ends the job with that status. S0 turns an intake that never validates
(`IntakeFailed`) into `needs_owner` ("rephrase the request").

**S6 verdict.** The engine's `export()` returns the written paths AND the verdict of `export_checks.json`
(`cadforge.export.export_node`: meta.status `clean` | `clean-no-fcstd` | `not-clean`, A15 EXP-STEP-01 and A16
EXP-FCSTD-01 findings). S6 is clean only for status `clean` (or `clean-no-fcstd`) with no blocking finding and no
CHECK-FAIL; otherwise `needs_owner` (A15/A16 failed or not evaluated) or `failed` (no STEP, or the export raised).
The job's final status is computed from the root node AND that S6 verdict, never from which files exist.

**Checkpoint.** `projects/<p>/pipeline/state.json` holds every stage's state and output, and every part and node
outcome.
- A crash leaves the stage `running`. The next run resumes it, and parts that already have an outcome are not
  rebuilt.
- `BackendDown` produces status `paused_backend`. The job is resumable.

## Engines (`engines.py`)

`select_engines("auto")` picks `hybrid` when the core stamping, part checks and assembler answer, otherwise
`plumbing`. It never picks `core` on its own: that adapter is coded to the `cadforge.runner` / `cadforge.sandbox`
stub signatures and is UNVERIFIED until a test against the real runner passes (then set
`engines.CORE_ADAPTER_VERIFIED = True`). `--engine core` still selects it explicitly.

| Engine | Part build | Assembly / export / freeze | complete |
|---|---|---|---|
| core | cadforge.runner in cadforge.sandbox, then the hybrid's trusted subprocess (UNVERIFIED adapter) | cadforge.assemble, export_node, freeze_node | yes |
| hybrid | LLM body in the Phase-1 sandbox, then core features and checks in a trusted subprocess | cadforge.assemble, export_node, freeze_node | yes |
| plumbing | LLM body in the Phase-1 sandbox, then the `subset.py` rules on real geometry | own A0/A1/A2/A3 | **no** |

Both complete part engines write the STAMPED solid to `history/<n>/part.brep` and `parts/<p>/part.brep` (what the
core scene loader assembles). A timeout or a missing runner report is a PART-EXEC-01 exec failure, never an
exception.

**Acceptance (`acceptance.py`).** `parts/<p>/accepted.json` = {build, content_hash, engine, complete, summary,
volume_mm3, contract_hash, brep_sha256}; accepting copies the accepted build's solid to `parts/<p>/part.brep` and
to every instance. Anything that rebuilds a part (a builder loop, a ChangeOrder, a deterministic re-run) first
RETIRES the acceptance to `accepted_prev.json`, which keeps PART-SPEC-02's "volume < 0.5 x the last accepted
build" alive across `rebuild_part` re-entries: the hybrid/core engines pass that volume only when the contract and
its param values hash the same. The integrator trusts a part only if `acceptance.verify` passes: the contract and
params are unchanged, the accepted build's report is clean, its content hash still matches, and
`parts/<p>/part.brep` IS the accepted solid.

**Instances.** A ChangeOrder on an instance dirties its prototype (one rebuild per prototype per apply). The
prototype's solid is mirrored to every instance after each build/acceptance (S3, integrator rebuilds,
`cadforge rebuild`). `move_port` on an instance is rejected; on a prototype it is applied to the instances'
contracts too.

**Restore.** The integrator's best-round snapshot holds node.yaml and, per part, contract.yaml, accepted.json,
accepted_prev.json, part.brep and body.py. Restoring removes any of those files created after the snapshot.

**Freeze.** A clean node is frozen through the engine: for a sub-assembly the core engines call
`cadforge.export.freeze_node` (assembly.step + the NodeInterface interface.json + swept.step its parent's scene
loader needs). The loop's own record is `nodes/<n>/out/freeze.json`. An engine without `freeze()` (test fakes)
gets only that record, so a parent cannot load such a child and CHECK-FAILs it.

- An incomplete engine can accept a part "on the subset", but it can never make a node or a job clean. Those end
  `needs_owner` with option A, "re-run with the full core check engine".
- Any NotImplementedError from the core becomes a CHECK-FAIL. It is never a pass.

**Sandbox (`sandbox_compat.py`).** It uses `cadforge.sandbox.run_sandboxed` when that is implemented. Otherwise it
runs a subprocess:
- the environment is scrubbed to an allowlist;
- HOME, USERPROFILE and TEMP point into a fresh temp workdir;
- on Windows the child starts suspended inside a Job object (kill on close, at most 32 live processes, no
  breakaway, no error dialogs); the job is terminated when the run ends, normally or on timeout, so nothing the
  script started (even a DETACHED_PROCESS grandchild) outlives the build;
- on POSIX the process group is killed on timeout and after exit (bwrap on the box is the real containment).

It reports `enforced = [timeout, tempdir, env_scrub]` only.

**Retries.** Every loop gets `TurnPolicy(health=llm.healthy)` when the client has a health probe (OllamaClient);
a refused connection waits for the backend (`poll_s`, up to `poll_max_s`, both pipeline params) before its one
retry. forge's StepLLM has no probe: it waits out a backend restart itself.

**Measurement.** It always runs in a separate trusted subprocess (`python -I -m cadforge.loop.measure`), so
LLM-written code never runs in the same process as the measurement.

## Mock-LLM mode

- `llm.ScriptedLLM(replies)` replays fixed replies. A reply can also be an exception, which tests crashes and
  connection failures.
- `llm.PolicyLLM(policy)` answers each turn from a function of (role, messages).
- `e1.mock_policy()` is a deterministic "perfect" LLM for every role:
  - for E1 parts, the reference bodies;
  - for any other part, a box that fills its envelope.
- The E1 fixture's standoffs are bought-in steel (cnc), like the core reference: `cadforge e1 --llm mock` ends clean
  on the complete engines. `seed_e1(..., standoffs='petg')` is the old FDM variant, which CAD_RULES makes
  unbuildable (the two self-tap screws need 2 x 6 mm in a 10 mm standoff): a screw-collision negative control.
- `testing.py` has scripted engines and report factories, for other packages' tests as well.

## CLI

```
cadforge check <file.step|.stp|.FCStd|.brep|.stl|.3mf> [--process fdm] [--json] [--press-fit A,B] [--engine auto|core|builtin]
cadforge build <project|project/nodes/<n>|project/parts/<p>> [--llm ollama|mock] [--model ID] [--engine auto|core|hybrid|plumbing] [--request TEXT]
cadforge rebuild <project> [--engine ...]       # re-verify from files, cached parts skipped, no LLM
cadforge e1 <dir> [--variant good|neg] [--llm ollama|mock] [--model ID] [--engine ...]
```

`check` exit codes: 0 is clean on the evaluated rules, 1 is not clean, 2 is an error. The `builtin` engine lists in
every report the rules THIS run evaluated and the ones it did not (by file kind, process and solid count: an STL
gets FDM-HOLE-01 from mesh sections, no pair rules; `--process cnc` gets no FDM rules). FCStd files are walked
from their top-level objects through containers and App::Link objects (FreeCAD 1.0 Assembly components) with
global placements; link targets outside any container count only through their links. 3MF is read with a stdlib
reader (no DTDs, components and transforms applied, units to mm).

## Tests

```
.venv\Scripts\python.exe -m pytest cadforge/tests/loop -m "not ollama"      # offline, ~7 min
.venv\Scripts\python.exe -m pytest cadforge/tests/loop -m ollama            # live Ollama plumbing, slow
```
