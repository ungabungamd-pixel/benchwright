# End-to-end evidence

Request: "a wall-mounted bike hook that holds a 15 kg bike"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | 39e6760 |
| Wall time, whole run | 77.1 s |
| Model calls | 6 made, 6 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 65.7 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 29772 MiB of 31850 MiB |
| Peak pipeline process | 516 MiB |
| Peak model server (Lemonade, llama.cpp) | 10327 MiB |
| RAM samples | 52, one a second (psutil) |
| Result | $16.21, 176 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
