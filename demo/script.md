# Benchwright demo (about 2 minutes)

Record with the Windows Snipping Tool screen recorder (Win + Shift + R) or OBS. Terminal font 18 pt or larger,
dark theme, window about 1600 x 900. Before recording: start Lemonade (`lemonade status` shows it running), `benchwright router install`, and run the
demo once so all four models are warm.

Run: `python demo/run_demo.py`

| time | on screen | say |
|---|---|---|
| 0:00 | `examples/photo-check/bracket.png` beside the terminal | "This is Benchwright. I give it a drawing of a part and it tells me whether the part holds, using models that all run on this laptop through AMD's Lemonade." |
| 0:10 | Scene 1: the routing table | "No one local model is best at code, mechanical design, electronics and reading drawings. One Lemonade server runs four of them, and a Lemonade Router policy picks the right one for every request." |
| 0:25 | Scene 2: the bolt question, trace scrolling | "The mechanical model looks up the right calculator and calls it. Its first call is missing the thread condition, the calculator says exactly what's wrong, and the model fixes it. The torque comes from the calculator, with the source." |
| 0:45 | Scene 3: the PCB question | "A PCB question goes to a different model, same calculators: IPC-2221 trace width." |
| 0:55 | Scene 4: the drawing check | "Now the drawing. It has an image, so the Router sends it to the vision model. That model only reads the numbers off the drawing, and says how sure it is. Then five cited calculators do the maths: material, section, deflection, stress, safety factor." |
| 1:20 | the FAIL line and the low-confidence flag | "Strong enough, but it bends three millimetres, so it fails a stiffness limit. And it tells me to double-check the thickness it wasn't sure about." |
| 1:35 | `routers/strix-halo-128gb.json`, then `bench/results/` tables | "It's all standard Lemonade: a Router policy, OpenAI tool calling, stats for benchmarks. Here's the speed of each model on Strix Halo, and the tool-calling score over 40 engineering questions." |
| 1:50 | GitHub repo page | "The same 850 calculators also run as an MCP server for any client. It's open source under Apache 2.0." |
