# End-to-end evidence

Request: "a 3D scanner for small objects"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | e8b6f4c |
| Wall time, whole run | 78.8 s |
| Model calls | 11 made, 11 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 24.9 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 28591 MiB of 31850 MiB |
| Peak pipeline process | 572 MiB |
| Peak model server (Lemonade, llama.cpp) | 11833 MiB |
| RAM samples | 56, one a second (psutil) |
| Result | $65.75, 644 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
