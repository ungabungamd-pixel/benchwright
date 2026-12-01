# End-to-end evidence

Request: "a slingshot"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | b097825 |
| Wall time, whole run | 269.5 s |
| Model calls | 8 made, 8 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 68.5 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 30759 MiB of 31850 MiB |
| Peak pipeline process | 805 MiB |
| Peak model server (Lemonade, llama.cpp) | 9705 MiB |
| RAM samples | 175, one a second (psutil) |
| Result | $15.85, 97 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
