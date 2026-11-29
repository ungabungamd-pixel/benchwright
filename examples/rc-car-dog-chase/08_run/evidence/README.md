# End-to-end evidence

Request: "a small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase in fields; it has to be faster than a dog"

**Where it ran:** offline, with no model: the pipeline ran on this machine (Intel(R) Xeon(R) Processor @ 2.30GHz, Linux 6.18.44-fc-v880) and the rule fallbacks answered every model question. It shows the pipeline's own time and memory, not a model's.

| | |
|---|---|
| Profile | None |
| Benchwright commit | b48c818 |
| Wall time, whole run | 4.1 s |
| Model calls | 0 made, 0 answered, by none |
| Time in model calls | 0.0 s, of which 0.0 s loading models from cold |
| Peak system RAM in use | 1210 MiB of 16087 MiB |
| Peak pipeline process | 699 MiB |
| Peak model server (Lemonade, llama.cpp) | 0 MiB |
| RAM samples | 4, one a second (/proc) |
| Result | $468.71, 3310 g, every requirement met |

Files: `host.json` (the machine and Lemonade's own /health and /system-stats before and after), `ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).
