# End-to-end run on one machine

The published examples were made by a pipeline on one computer sending its model calls to Lemonade on another. This
page is for the run that settles the question: the whole pipeline and Lemonade with every model on the same machine,
with the machine, the peak memory and every call's timing written down by the run itself.

`benchwright design ... --evidence` writes `evidence/` next to the design:

| file | what it holds |
|---|---|
| `README.md` | where it ran, wall time, peak RAM (whole system, the pipeline, Lemonade and llama.cpp), every call's total, the result |
| `host.json` | OS, CPU, cores, total RAM, Python, the Benchwright commit, and Lemonade's own `/health` and `/system-stats` before and after |
| `ram.csv` | one sample a second |
| `calls.csv` | every model call: role, model, Lemonade's seconds, cold or warm load, any error |

The README says plainly when Lemonade's address was not this machine, or when no model answered, so a run that was not
end to end can't pass for one.

## On a Windows laptop with no GPU (16 GB RAM)

The `cpu-2b` profile runs Qwen3.5-2B for every role on the CPU through Lemonade. Paste this into Claude Code on the
laptop:

```
Set up and run Benchwright end to end on this machine, and keep everything local.
1. Install Python 3.12 and Git for Windows with winget if they are missing. Install Lemonade Server from
   https://lemonade-server.ai (the Windows installer), start it, and check it with `lemonade status` (port 13305).
2. git clone https://github.com/ungabungamd-pixel/benchwright
   cd benchwright; py -3.12 -m venv .venv; .venv\Scripts\activate; pip install -e ".[cad,mcp,evidence]"
3. benchwright -p cpu-2b doctor --fix   (pulls Qwen3.5-2B-GGUF; "MISS router" is fine, the design doesn't need it)
4. benchwright -p cpu-2b design "a sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars" --electronics buy --evidence -o runs/laptop-claw
5. Zip runs/laptop-claw (it holds evidence/, the cassette and the whole design package) and tell me where the zip is.
If a step fails, show me the error and stop; don't work around it.
```

The repository is private until it goes public, so step 2 needs a GitHub sign-in on the laptop with access to it.

## Anywhere else

The same flag works on any profile: `benchwright -p strix-halo-128gb design "<request>" --evidence -o runs/x`. On
Linux it reads memory from `/proc`; on Windows and macOS install the `evidence` extra (psutil).
