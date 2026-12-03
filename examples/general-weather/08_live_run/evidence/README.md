# End-to-end evidence

Request: "a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | ea62e28 |
| Wall time, whole run | 107.5 s |
| Model calls | 8 made, 8 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 29.5 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 28225 MiB of 31850 MiB |
| Peak pipeline process | 638 MiB |
| Peak model server (Lemonade, llama.cpp) | 1688 MiB |
| RAM samples | 36, one a second (psutil) |
| Result | $43.42, 183 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
