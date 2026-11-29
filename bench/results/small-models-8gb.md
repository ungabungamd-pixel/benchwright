# Five small models on the three example requests (2026-11-28)

Models run and tested: Qwen3.5-4B, Qwen3.5-2B, Llama-3.2-1B-Instruct, Qwen3.5-0.8B and Qwen3-0.6B, all GGUF, each
playing every role in its own run. Lemonade 2026.48.3 embeddable, llama.cpp backend, context 16384, one model loaded
at a time, on a rented cloud GPU capped at 8 GB. Peak GPU memory over all 15 runs was
4858 MiB. The pipeline ran on a separate computer and relayed each model call to Lemonade on the rented machine; the
four render-scoring (vision) calls per run were not sent and were scored by rule. No speed figures are given.

Requests: the camera drone (300 g, 20 min, GPS, under $450) and the claw drone (200 g, 15 min, GPS, under $500), the
claw drone with Benchwright's own board and with bought boards. All 15 runs used the current code, so the numbers
below are the live runs themselves, not replays. The Qwen3.5-4B runs are the three [examples](../../examples/).

## What came out

| model | camera drone | claw drone, bought boards | claw drone, own board |
|---|---|---|---|
| Qwen3.5-4B | $707.31, 2760 g, 32.1 min | $574.97, 1596 g, 24.3 min | $594.97, 1604 g, 24.2 min |
| Qwen3.5-2B | $707.31, 2760 g, 32.1 min | $574.97, 1596 g, 24.3 min | $594.97, 1604 g, 24.2 min |
| Llama-3.2-1B | $707.31, 2760 g, 32.1 min | $574.97, 1596 g, 24.3 min | $594.97, 1604 g, 24.2 min |
| Qwen3.5-0.8B | $707.31, 2760 g, 32.1 min | $574.97, 1596 g, 24.3 min | $594.97, 1604 g, 24.2 min |
| Qwen3-0.6B | $707.31, 2760 g, 32.1 min | $574.97, 1596 g, 24.3 min | $594.97, 1604 g, 24.2 min |

Every model gave the same three designs. The budgets were tighter than the parts allow: with motors matched to
their props, nothing in the catalog lifts the payload for the flight time under the budget, so Benchwright built the
cheapest design that meets every other requirement and showed the gap ($257, $75 and $95). Payload, flight time
and GPS are met in every run. The camera drone here ran with `--electronics custom`; the example package uses the
default `--electronics auto`, which picks bought boards and comes to $687.

## What each model did

| model | read from the request | where its answers broke |
|---|---|---|
| Qwen3.5-4B | payload, flight time, budget, GPS in all three | made-up prop size and diagonal (dropped by the scope guard) |
| Qwen3.5-2B | payload, flight time, budget, GPS in all three | camera drone labelled "delivery"; six rotors on one claw drone |
| Llama-3.2-1B | flight time and GPS | payload 0 and no budget in all three; claw drones labelled "freestyle" |
| Qwen3.5-0.8B | flight time, budget, GPS in all three; payload in two | camera drone "racing" with three rotors; objective weights out of range |
| Qwen3-0.6B | payload, flight time, budget, GPS in all three | "delivery" and "freestyle" labels; objective weights out of range |

The guard keeps only what the request's own words say: a use, rotor count, size or camera the request never mentions
is dropped, and a payload or budget the model missed comes from the rule reading of the request. In every run the
claw-finger, claw-firmware and board-review values came from the rules. The one answer that can choose between passing designs is "how much do cost, performance, mass and looks
matter"; here it picked between variants that cost the same, so it changed nothing.

That is the finding: the rules decide the design, and a 0.6B model is enough to drive them.

## Earlier runs, and the fixes they led to

An earlier round of the same 15 runs, on older code, found three bugs: a claw drone a model called "racing" kept a
racer's thrust target; a `use` or rotor count the request never stated was kept; and all-zero objective weights
crashed the optimiser. All three are fixed, and the runs above are on the fixed code.
