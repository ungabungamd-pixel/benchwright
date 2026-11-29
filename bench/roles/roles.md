# Role bake-off

Each candidate answered the same Benchwright jobs through Lemonade; the run's own gates scored the answers (passed = the answer would have gone into the design). Times are answer times with the model already loaded.

Run: one rented 48 GB cloud GPU, Lemonade 2026.48.3 with llama.cpp, 2026-11-28, answers in `bench/roles/answers.jsonl`. Rescoring the same answers with the current gates (`python bench/roles.py score`) gives these tables; the CAD gate gained its "an arm, not a block" check after this run, when a passing answer turned out to be a solid block. The profile timings below are the mixes as they stood during the run; the shipped profiles dropped the specialists that didn't beat the general model. Load times come from an NVMe disk cache on a rented cloud box, so a home PC's first load may take longer.

## CAD code (claw finger, CadQuery)

| Model | Passed | Median answer time |
|---|---|---|
| Qwen3.8-27B-GGUF | 1/6 | 22.4 s |
| Qwen3.5-4B-GGUF | 0/6 | 0.8 s |
| user.CadQuery-Coder-7B | 0/6 | 1.1 s |
| Qwen3-Coder-30B-A3B-Instruct-GGUF | 0/6 | 1.3 s |
| Qwen3.5-9B-GGUF | 0/6 | 40.2 s |

## Board review (IPC-2221 widths)

| Model | Passed | Median answer time |
|---|---|---|
| Qwen3.5-4B-GGUF | 0/6 | 1.0 s |
| Qwen3.5-9B-GGUF | 0/6 | 1.3 s |
| Qwen3.8-27B-GGUF | 0/6 | 1.4 s |

## Firmware (ArduPilot claw parameters)

| Model | Passed | Median answer time |
|---|---|---|
| Qwen3-Coder-30B-A3B-Instruct-GGUF | 0/6 | 0.7 s |
| Qwen3.5-4B-GGUF | 0/6 | 1.0 s |
| Qwen3.5-9B-GGUF | 0/6 | 1.5 s |
| Qwen3.8-27B-GGUF | 0/6 | 2.1 s |

## Planner (reading the request)

| Model | Passed | Median answer time |
|---|---|---|
| Qwen3.5-4B-GGUF | 3/3 | 1.9 s |
| Qwen3.5-9B-GGUF | 3/3 | 2.1 s |
| Qwen3.8-27B-GGUF | 3/3 | 2.8 s |

## Helper (objective weights)

| Model | Passed | Median answer time |
|---|---|---|
| Qwen3-4B-Instruct-2507-GGUF | 3/3 | 0.2 s |
| Qwen3.5-4B-GGUF | 3/3 | 0.3 s |
| Qwen3.5-9B-GGUF | 3/3 | 0.5 s |
| Qwen3.8-27B-GGUF | 3/3 | 0.7 s |
| LFM3-1.7B-GGUF | 2/3 | 0.2 s |

## Vision (scoring renders)

| Model | Passed | Median answer time |
|---|---|---|
| MiniCPM-V-4.6-GGUF | 4/4 | 0.4 s |
| Qwen3.5-4B-GGUF | 4/4 | 0.9 s |
| Qwen3.5-9B-GGUF | 4/4 | 1.0 s |
| Qwen3.8-27B-GGUF | 4/4 | 1.8 s |

## Load times (cold, from disk cache)

| Model | Load |
|---|---|
| Qwen3.5-4B-GGUF | 3.0 s |
| Qwen3.8-27B-GGUF | 5.4 s |
| LFM3-1.7B-GGUF | 1.5 s |
| Qwen3-4B-Instruct-2507-GGUF | 1.6 s |
| MiniCPM-V-4.6-GGUF | 2.2 s |
| user.CadQuery-Coder-7B | 2.4 s |
| Qwen3.5-9B-GGUF | 4.2 s |
| Qwen3-Coder-30B-A3B-Instruct-GGUF | 5.3 s |

## Profiles in pipeline order

| Profile | Calls | Model loads | Load time | Answer time | Total |
|---|---|---|---|---|---|
| gpu-8gb | 9 | 3 | 11.3 s | 11.0 s | 22.4 s |
| gpu-16gb | 9 | 3 | 6.0 s | 12.9 s | 18.9 s |
| gpu-24gb | 9 | 4 | 9.2 s | 11.9 s | 21.2 s |
| gpu-24gb-single | 9 | 1 | 6.9 s | 34.3 s | 41.2 s |
| gpu-32gb | 9 | 3 | 8.2 s | 16.8 s | 25.0 s |
| gpu-64gb | 9 | 4 | 12.5 s | 16.8 s | 29.3 s |
