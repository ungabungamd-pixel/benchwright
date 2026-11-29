"""Runs the role bake-off on a GPU box next to Lemonade. Stdlib only; needs benchwright/lemonade.py beside it.

    python3 role_box.py jobs.json answers.jsonl [--lemonade /path/to/lemonade] [--only-seq] [--no-seq]

Writes one JSON line per event, so a cut connection loses nothing already done:
  {"kind": "load", ...}      cold load time of each candidate (everything else unloaded first)
  {"kind": "answer", ...}    one answer: job, model, repeat, seconds, text or error
  {"kind": "sequence", ...}  one profile's pipeline-order run: loads, evictions, load and answer time
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lemonade import Lemonade as LemonadeClient, LemonadeError  # noqa: E402

BACKEND = "cuda"


def log(f, row):
    f.write(json.dumps(row) + "\n")
    f.flush()
    print(json.dumps({k: (v if k != "text" else (v or "")[:60]) for k, v in row.items()}), flush=True)


def messages(job):
    content = job["user"]
    if job["images"]:
        content = [{"type": "text", "text": job["user"]}] + [{"type": "image_url", "image_url": {"url": u}}
                                                            for u in job["images"]]
    return [{"role": "system", "content": job["system"]}, {"role": "user", "content": content}]


def ask(c, model, job):
    extra = {"chat_template_kwargs": {"enable_thinking": False},
             "response_format": {"type": "json_schema",
                                 "json_schema": {"name": job["name"], "schema": job["schema"], "strict": True}}}
    t0 = time.perf_counter()
    try:
        r = c.chat(model, messages(job), temperature=0.2, max_tokens=4096, extra=extra)
        return {"text": (r.message or {}).get("content"), "seconds": round(r.seconds, 2), "usage": r.usage,
                "finish": r.finish_reason}
    except LemonadeError as e:
        return {"text": None, "error": str(e)[:400], "seconds": round(time.perf_counter() - t0, 2)}


def set_max_loaded(lemonade, n):
    if lemonade:
        subprocess.run([lemonade, "config", "set", f"max_loaded_models={n}"], capture_output=True, timeout=60)
        time.sleep(1)


def unload_all(c):
    try:
        c.unload()
    except LemonadeError:
        pass
    time.sleep(2)


def matrix(c, jobs, f, lemonade):
    set_max_loaded(lemonade, 1)
    order = []
    for j in jobs:
        for m in j["models"]:
            if m not in order:
                order.append(m)
    for m in order:
        unload_all(c)
        try:
            _, secs = c.load(m, llamacpp_backend=BACKEND)
            log(f, {"kind": "load", "model": m, "seconds": round(secs, 2)})
        except LemonadeError as e:
            log(f, {"kind": "load", "model": m, "seconds": 0, "error": str(e)[:400]})
            continue
        for j in jobs:
            if m not in j["models"]:
                continue
            for rep in range(j["repeats"]):
                log(f, {"kind": "answer", "job": j["id"], "role": j["role"], "model": m, "rep": rep, **ask(c, m, j)})


def sequences(c, jobs, seqs, f, lemonade):
    by_id = {j["id"]: j for j in jobs}
    for name, s in seqs.items():
        set_max_loaded(lemonade, s["max_loaded_models"])
        unload_all(c)
        t_all = time.perf_counter()
        steps, load_s, answer_s, loads = [], 0.0, 0.0, 0
        for call in s["calls"]:
            m = call["model"]
            before = c.loaded()
            step = {"role": call["role"], "model": m, "loaded": "warm"}
            if m not in before:
                try:
                    _, secs = c.load(m, llamacpp_backend=BACKEND)
                except LemonadeError as e:
                    step.update(loaded="load failed", error=str(e)[:200])
                    steps.append(step)
                    continue
                after = c.loaded()
                step.update(loaded="cold", load_seconds=round(secs, 2), evicted=[x for x in before if x not in after])
                load_s += secs
                loads += 1
            a = ask(c, m, by_id[call["job"]])
            step.update(answer_seconds=a["seconds"], ok=a.get("text") is not None)
            answer_s += a["seconds"]
            steps.append(step)
        log(f, {"kind": "sequence", "profile": name, "max_loaded_models": s["max_loaded_models"],
                "calls": len(steps), "loads": loads, "load_s": round(load_s, 2), "answer_s": round(answer_s, 2),
                "wall_s": round(time.perf_counter() - t_all, 2), "steps": steps})


def main():
    a = sys.argv[1:]
    lemonade = a[a.index("--lemonade") + 1] if "--lemonade" in a else None
    d = json.loads(Path(a[0]).read_text())
    c = LemonadeClient("http://127.0.0.1:13305", timeout=1800)
    with open(a[1], "a", encoding="utf-8") as f:
        if "--only-seq" not in a:
            matrix(c, d["jobs"], f, lemonade)
        if "--no-seq" not in a:
            sequences(c, d["jobs"], d["sequences"], f, lemonade)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
