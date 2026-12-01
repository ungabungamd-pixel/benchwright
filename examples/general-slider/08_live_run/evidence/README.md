# End-to-end evidence

Request: "a motorized camera slider with 60 cm travel for a 1.5 kg camera"

**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and Lemonade with every model ran on this one machine (AMD Ryzen 5 7600X 6-Core Processor, 12 logical cores, 31850 MiB RAM, Windows 11). Lemonade's base URL was http://localhost:13305.

| | |
|---|---|
| Profile | gpu-8gb |
| Benchwright commit | bcd1656 |
| Wall time, whole run | 534.3 s |
| Model calls | 9 made, 9 answered, by Qwen3.5-4B-GGUF |
| Time in model calls | 82.1 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 30587 MiB of 31850 MiB |
| Peak pipeline process | 722 MiB |
| Peak model server (Lemonade, llama.cpp) | 11894 MiB |
| RAM samples | 359, one a second (psutil) |
| Result | $112.93, 630 g, every requirement met |

Files: `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
