# End-to-end evidence

Request: "a 3D scanner for small objects"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | 505852e |
| Wall time, whole run | 134.7 s |
| Model calls | 11 made, 11 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 79.6 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 28868 MiB of 31850 MiB |
| Peak pipeline process | 638 MiB |
| Peak model server (Lemonade, llama.cpp) | 11940 MiB |
| RAM samples | 99, one a second (psutil) |
| Result | $70.59, 644 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
