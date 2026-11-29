# Running it on a Ryzen AI Max+ 395 (Windows)

This run puts the whole pipeline and Lemonade on one AMD machine, with the machine, the
peak memory and every call's timing written down by the run itself (`--evidence`). It uses the `gpu-8gb` profile, the
one the published examples were made with, so the results can be compared one to one.

Type each block into PowerShell. Most of the time goes to downloads.

## 1. Lemonade

Install Lemonade Server with the Windows MSI installer from <https://lemonade-server.ai> and open Lemonade once it is
installed. Then check that it is running and install a GPU backend:

```
lemonade status                            # should report the server on port 13305
lemonade backends install llamacpp:rocm    # ROCm for the Radeon 8060S; if this fails, use llamacpp:vulkan
```

The profile's `llamacpp_backend = "auto"` uses ROCm where it is installed and Vulkan otherwise.

## 2. Python and Benchwright

CadQuery needs Python 3.11 to 3.14 on Windows; the examples used 3.12.

```
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
git clone https://github.com/ungabungamd-pixel/benchwright
cd benchwright
py -3.12 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # only if the next line is blocked
.venv\Scripts\Activate.ps1
python -m pip install -e ".[cad,mcp,evidence]"
```

`evidence` installs psutil, which `--evidence` needs on Windows to read memory.

## 3. Check and pull the models

```
benchwright -p gpu-8gb doctor --fix        # pulls Qwen3.5-4B-GGUF and checks Lemonade; "MISS router" is fine
```

## 4. The design runs

The same requests as the three examples, with the same choices:

```
benchwright -p gpu-8gb design "a sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars" --electronics custom --evidence -o runs\strix-claw-custom
benchwright -p gpu-8gb design "a sleek drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars" --electronics buy --evidence -o runs\strix-claw-buy
benchwright -p gpu-8gb design "I want a drone that carries a 300 g camera for 20 minutes, with GPS, for under 450 dollars" --electronics auto --evidence -o runs\strix-camera
```

The six general-path requests (any project that is not a drone or an RC car), the same as `examples/general-*`:

```
benchwright -p gpu-8gb design "a slingshot" --evidence -o runs\strix-slingshot
benchwright -p gpu-8gb design "a 3D scanner for small objects" --evidence -o runs\strix-scanner
benchwright -p gpu-8gb design "a wall-mounted bike hook that holds a 15 kg bike" --evidence -o runs\strix-bikehook
benchwright -p gpu-8gb design "a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week" --evidence -o runs\strix-weather
benchwright -p gpu-8gb design "a motorized camera slider with 60 cm travel for a 1.5 kg camera" --evidence -o runs\strix-slider
benchwright -p gpu-8gb design "a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display" --evidence -o runs\strix-scale
```

A live run looks up online any part the catalog lacks (one search per part it will buy) and checks the breakdown
against Wikipedia, so keep the machine online. To check the firmware compiles, install arduino-cli with the ESP32 core
and run `python demo/compile_firmware.py runs\strix-weather runs\strix-slider runs\strix-scale`.

Each run folder holds the whole design package and `evidence\README.md`: the machine, wall time, peak RAM for the
pipeline and for Lemonade, and every model call's time. The README says plainly if Lemonade was not on this machine
or if no model answered. Zip the `runs\strix-*` folders and send them back.

If a step fails, keep the error text; `benchwright doctor` and [troubleshooting.md](troubleshooting.md) cover the common
ones.

## More to try

- `-p strix-halo-128gb` uses Qwen3.5-122B-A10B (about 78 GB to download) with a Qwen3-4B helper. It was picked from
  published results.
- `--npu` moves the helper role to the NPU. It needs Lemonade's FastFlowLM backend
  (`lemonade backends install flm:npu`) and an NPU model whose name matches the profile's `npu_helper` (check the
  NPU model names your Lemonade offers first).
- The benchmarks: `python bench/speed.py -p gpu-8gb` (load time, first token, tokens per second, memory) and
  `python bench/tool_eval/run_eval.py -p gpu-8gb` (40 calculator cases).
