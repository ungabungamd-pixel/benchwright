# End-to-end evidence

Request: "a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | e8b6f4c |
| Wall time, whole run | 97.0 s |
| Model calls | 9 made, 9 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 19.2 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 29701 MiB of 31850 MiB |
| Peak pipeline process | 627 MiB |
| Peak model server (Lemonade, llama.cpp) | 11834 MiB |
| RAM samples | 69, one a second (psutil) |
| Result | $40.36, 431 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
