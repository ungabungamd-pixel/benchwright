# The live run behind this package

This folder is the record of the live run that produced the model answers in this package. The rest of the package was
rebuilt by replaying those same answers (`benchwright design --replay 08_live_run/cassette.jsonl`) on the same code,
so the files match the answers the model actually gave.

## What ran

- **Model:** Qwen3.5-4B-GGUF for every role (the `gpu-8gb` profile).
- **Lemonade:** 2026.48.3, embeddable build, llama.cpp backend, context 16384, one model loaded at a time.
- **Machine:** a rented cloud GPU capped at 8 GB, to stand in for an 8 GB card. Peak
  GPU memory in use was 4858 MiB, so the cap was never reached. That peak covers all 15 runs on the machine: these
  three drones and the same requests with Qwen3.5-2B, Llama-3.2-1B, Qwen3.5-0.8B and Qwen3-0.6B, which gave the same
  designs (see `small-models-8gb.md`: in the source under `bench/results/`, in the submission zip under `06_docs/`).
- **How the calls got there:** the Benchwright pipeline ran on a separate computer and sent each model request to
  Lemonade on the rented machine, then fed the answer back.
- **Not sent:** the 4 vision calls (scoring the look of each render). Pictures could not be passed this way, so the
  stated looks rule scored them, and the trace in `07_calculations/model_trace.md` says so.

## Calls

10 model calls; 6 answered by the model.

| Call | Role | Answered |
|---|---|---|
| requirements | general | yes |
| concept | general | yes |
| cad_jaw | mechanical | yes |
| board_review | pcb | yes |
| firmware_claw | coding | yes |
| objective_weights | helper | yes |
| looks_base | vision | not sent |
| looks_cheaper | vision | not sent |
| looks_better | vision | not sent |
| looks_sexier | vision | not sent |

## What the checks did with the answers

- **cad_jaw:** the CadQuery finger was rejected by the CAD gate; the rule-drawn finger used
- **board_review:** the answer was rejected (its copper widths disagreed with engcalc); engcalc widths used
- **firmware_claw:** the claw settings were rejected (wrong or missing parameter names); the rule settings used
- **requirements, concept, objective_weights:** used, after the scope guard dropped anything the request never
  asked for (see `07_calculations/model_trace.md`).

`cassette.jsonl` is every recorded answer, one per line, exactly as the model gave it.
