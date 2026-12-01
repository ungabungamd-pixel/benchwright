# End-to-end evidence

Request: "a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | bbedfec |
| Wall time, whole run | 299.5 s |
| Model calls | 6 made, 6 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 78.1 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 28686 MiB of 31850 MiB |
| Peak pipeline process | 833 MiB |
| Peak model server (Lemonade, llama.cpp) | 11818 MiB |
| RAM samples | 210, one a second (psutil) |
| Result | $376.85, 1429 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
