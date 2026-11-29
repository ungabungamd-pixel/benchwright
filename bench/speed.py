"""Speed and memory on your machine, through Lemonade: load time, time to first token, tokens/s, memory.

    python bench/speed.py                 # every model in the default profile
    python bench/speed.py -p gpu-16gb --runs 3
    python bench/speed.py --mock          # harness check only (numbers are fake)

For each model: unload everything, /load it (timed), then run the same prompt `--runs` times and read Lemonade's
own /stats after each (time_to_first_token, tokens_per_second). Reports the median. Memory comes from
/system-stats after the load. Also times one router round trip (route decision + answer) per role.
Writes bench/results/speed-<profile>.md and .csv.
"""
from __future__ import annotations

import argparse
import csv
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchwright.config import load_profile  # noqa: E402
from benchwright.lemonade import Lemonade  # noqa: E402
from benchwright.router import build_policy  # noqa: E402

PROMPT = ("In three short sentences, explain why a bolted joint is preloaded, and what happens to the clamp force "
          "when an external tensile load is applied.")
ROLE_PROMPTS = {
    "general": "Give me three tips for naming files in a shared project folder.",
    "mechanical": "What deflection should I worry about on a 120 mm aluminium bracket?",
    "coding": "Write a Python function that converts a list of mm values to inches.",
    "pcb": "What trace width should I use for 2 A on 1 oz copper?",
}


def med(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.median(xs), 2) if xs else None


def bench_model(c: Lemonade, model: str, runs: int, max_tokens: int) -> dict:
    c.unload()
    _, load_s = c.load(model)
    mem = {}
    try:
        mem = c.system_stats()
    except Exception:
        pass
    ttft, tps, wall = [], [], []
    for _ in range(runs):
        t0 = time.perf_counter()
        c.chat(model, [{"role": "user", "content": PROMPT}], temperature=0.0, max_tokens=max_tokens)
        wall.append(time.perf_counter() - t0)
        s = c.stats()
        ttft.append(s.get("time_to_first_token"))
        tps.append(s.get("tokens_per_second"))
    return {"model": model, "load_s": round(load_s, 2), "ttft_s": med(ttft), "tokens_per_s": med(tps),
            "wall_s": med(wall), "memory_gb": mem.get("memory_gb"), "vram_gb": mem.get("vram_gb")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-p", "--profile", default=None)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--max-tokens", type=int, default=200)
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args(argv)
    prof = load_profile(a.profile)
    mock = None
    if a.mock:
        from benchwright.mock_server import MockLemonade
        mock = MockLemonade().__enter__()
        c = Lemonade(mock.base)
    else:
        c = Lemonade(prof.base, prof.api_key())
    try:
        rows = [bench_model(c, m, a.runs, a.max_tokens) for m in prof.distinct_models()]
        c.unload()
        policy = build_policy(prof, "rules")
        c.register_router(policy)
        route_rows = []
        for role, p in ROLE_PROMPTS.items():
            t0 = time.perf_counter()
            r = c.chat(prof.router_name, [{"role": "user", "content": p}], max_tokens=a.max_tokens, route_trace=True)
            route_rows.append({"role": role, "route": r.route, "model": r.model,
                               "first_call_s": round(time.perf_counter() - t0, 2)})
    finally:
        if mock:
            mock.__exit__(None, None, None)

    out = ROOT / "bench" / "results"
    out.mkdir(parents=True, exist_ok=True)
    name = f"speed-{prof.name}{'-mock' if a.mock else ''}"
    with open(out / f"{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    md = [f"# Speed: {prof.name}{' (MOCK, not real numbers)' if a.mock else ''}", "",
          f"Machine: {platform.platform()}, {platform.processor() or platform.machine()}. Median of {a.runs} runs, "
          f"{a.max_tokens} max tokens.", "",
          "| model | load (s) | TTFT (s) | tokens/s | memory (GB) |", "|---|---|---|---|---|"]
    md += [f"| {r['model']} | {r['load_s']} | {r['ttft_s']} | {r['tokens_per_s']} | {r['memory_gb']} |" for r in rows]
    md += ["", "Router, first request per role (includes loading the chosen model if it was not resident):", "",
           "| role | rule | model | seconds |", "|---|---|---|---|"]
    md += [f"| {r['role']} | {r['route']} | {r['model']} | {r['first_call_s']} |" for r in route_rows]
    (out / f"{name}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
