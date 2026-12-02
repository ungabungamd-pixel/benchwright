# End-to-end evidence

Request: "a 3D scanner for small objects"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | 4b1f9ad |
| Wall time, whole run | 206.7 s |
| Model calls | 12 made, 12 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 86.1 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 23588 MiB of 31850 MiB |
| Peak pipeline process | 666 MiB |
| Peak model server (Lemonade, llama.cpp) | 8209 MiB |
| RAM samples | 156, one a second (psutil) |
| Result | $104.48, 645 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
