"""Tool-calling eval: can a local model on Lemonade pick the right engcalc calculator, fill its inputs correctly
and report the number it returns?

    python bench/tool_eval/run_eval.py                       # router mode, default profile
    python bench/tool_eval/run_eval.py --model Qwen3.5-4B-GGUF  # one model for every case (no router)
    python bench/tool_eval/run_eval.py --mock                # harness self-check with scripted 'perfect' turns

Three scores per case (cases.json, expected values computed by engcalc):
    tool    a successful calc_run used the expected calculator id
    inputs  re-running that calculator with the model's own inputs reproduces the expected output within 1 %
            (so '0.3 m' for '300 mm' counts; a wrong number or unit does not)
    answer  the final answer contains the expected number within 1 %, in the graded unit or the calculator's
            default unit (the model never converts units itself)
Writes bench/results/tool_eval-<label>.json and .md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from benchwright import tools  # noqa: E402
from benchwright.agent import Agent  # noqa: E402
from benchwright.config import load_profile  # noqa: E402
from benchwright.lemonade import Lemonade  # noqa: E402

TOL = 0.01
NUM = re.compile(r"[-+]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?|[-+]?\.\d+(?:[eE][-+]?\d+)?")


def numbers_in(text: str) -> list[float]:
    out = []
    for m in NUM.findall(text or ""):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    # "x 10^5" style
    for a, b in re.findall(r"(\d+\.?\d*)\s*[x×]\s*10\^?\s*([-+]?\d+)", text or ""):
        out.append(float(a) * 10 ** int(b))
    return out


def close(a: float, b: float) -> bool:
    return abs(a - b) <= TOL * max(abs(b), 1e-12)


def grade(case: dict, res) -> dict:
    runs = [t for t in res.tool_trace if t.tool == "calc_run" and t.ok and t.calc_id == case["id"]]
    tool_ok = bool(runs)
    inputs_ok = False
    if runs:
        args = runs[-1].arguments
        unit = case["expected"]["unit"]
        rerun = tools.run(case["id"], args.get("inputs") or {}, {case["output"]: unit} if unit not in ("", "1") else None)
        v = ((rerun.get("outputs") or {}).get(case["output"]) or {}).get("value")
        inputs_ok = isinstance(v, (int, float)) and close(v, case["expected"]["value"])
    targets = [case["expected"]["value"], case["expected_default"]["value"]]
    answer_ok = any(close(n, t) for n in numbers_in(res.answer) for t in targets if isinstance(t, (int, float)))
    return {"tool": tool_ok, "inputs": inputs_ok, "answer": answer_ok,
            "calls": len([t for t in res.tool_trace]), "used": [t.calc_id for t in res.tool_trace if t.calc_id]}


def oracle_script(case: dict) -> list[dict]:
    return [{"tool_calls": [{"name": "calc_search", "arguments": {"query": case["prompt"][:120]}}]},
            {"tool_calls": [{"name": "calc_run", "arguments": {"id": case["id"], "inputs": case["reference_inputs"]}}]},
            {"content": f"{case['output']} = {{last:outputs.{case['output']}.text}}"}]


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):            # Windows consoles default to a code page without ×, ±, Ω
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("-p", "--profile", default=None)
    ap.add_argument("--model", help="send every case to this model instead of the router")
    ap.add_argument("--swap", action="store_true", help="swap mode instead of the Lemonade Router")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--label", default=None)
    a = ap.parse_args(argv)
    cases = json.loads((HERE / "cases.json").read_text())
    if a.limit:
        cases = cases[: a.limit]
    prof = load_profile(a.profile)
    if a.model:  # a one-model profile: every role is this model
        for r in prof.roles.values():
            r.model = a.model
    label = a.label or ("mock" if a.mock else (a.model or f"{prof.name}-{'swap' if a.swap else 'router'}"))

    mock = None
    if a.mock:
        from benchwright.mock_server import MockLemonade
        mock = MockLemonade().__enter__()
        for c in cases:
            mock.add_script(c["prompt"], oracle_script(c))
        client = Lemonade(mock.base)
    else:
        client = Lemonade(prof.base, prof.api_key())
    try:
        mode = "swap" if (a.swap or a.model) else "router"
        if mode == "router":
            from benchwright.router import build_policy
            client.register_router(build_policy(prof, "rules"))
        agent = Agent(prof, client, mode=mode)
        rows = []
        for c in cases:
            t0 = time.perf_counter()
            try:
                res = agent.run(c["prompt"])
                g = grade(c, res)
                g.update(route=res.steps[0].route if res.steps else None,
                         model=res.steps[0].model if res.steps else None, answer_text=res.answer)
            except Exception as e:  # a crash is a failed case, not a failed run
                g = {"tool": False, "inputs": False, "answer": False, "error": str(e)}
            g.update(n=c["n"], id=c["id"], seconds=round(time.perf_counter() - t0, 2))
            rows.append(g)
            mark = "".join("✓" if g[k] else "✗" for k in ("tool", "inputs", "answer"))
            print(f"{c['n']:>3} {mark} {c['id']:<52} {g['seconds']:>6}s", flush=True)
    finally:
        if mock:
            mock.__exit__(None, None, None)

    n = len(rows)
    score = {k: sum(r[k] for r in rows) for k in ("tool", "inputs", "answer")}
    out_dir = ROOT / "bench" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"tool_eval-{label}.json").write_text(json.dumps({"label": label, "n": n, "score": score,
                                                                 "rows": rows}, indent=1) + "\n")
    by_domain: dict[str, list] = {}
    for r in rows:
        by_domain.setdefault(r["id"].split(".")[0], []).append(r)
    md = [f"# Tool-calling eval: {label}", "", f"{n} cases. Right calculator **{score['tool']}/{n}**, right inputs "
          f"**{score['inputs']}/{n}**, right number in the answer **{score['answer']}/{n}**.", "",
          "| domain | cases | tool | inputs | answer |", "|---|---|---|---|---|"]
    for d, rs in sorted(by_domain.items()):
        md.append(f"| {d} | {len(rs)} | {sum(r['tool'] for r in rs)} | {sum(r['inputs'] for r in rs)} | "
                  f"{sum(r['answer'] for r in rs)} |")
    (out_dir / f"tool_eval-{label}.md").write_text("\n".join(md) + "\n")
    print("\n" + "\n".join(md[:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
