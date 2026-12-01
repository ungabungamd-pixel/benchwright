# End-to-end evidence

Request: "a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | 39e6760 |
| Wall time, whole run | 109.3 s |
| Model calls | 9 made, 9 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 74.4 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 30742 MiB of 31850 MiB |
| Peak pipeline process | 577 MiB |
| Peak model server (Lemonade, llama.cpp) | 11280 MiB |
| RAM samples | 72, one a second (psutil) |
| Result | $41.79, 404 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
