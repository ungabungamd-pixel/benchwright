# End-to-end evidence

Request: "a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | bcd1656 |
| Wall time, whole run | 330.9 s |
| Model calls | 8 made, 8 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 72.2 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 31718 MiB of 31850 MiB |
| Peak pipeline process | 618 MiB |
| Peak model server (Lemonade, llama.cpp) | 11898 MiB |
| RAM samples | 215, one a second (psutil) |
| Result | $26.35, 256 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
