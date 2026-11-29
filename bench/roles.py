"""Which model should play each role? Every candidate answers the same Benchwright jobs, and the harness's own
gates score the answers. Also times model loads and swaps for each profile, in pipeline order.

    python bench/roles.py jobs -o bench/roles/jobs.json             # the prompts (no model needed)
    python bench/role_box.py bench/roles/jobs.json answers.jsonl    # on the GPU box, next to Lemonade (stdlib only)
    python bench/roles.py score bench/roles/jobs.json answers.jsonl -o bench/roles/

The jobs are the exact prompts the pipeline sends (same system text, JSON schema and inputs), for three requests
or geometries each. Scoring runs the same gate code a real run uses (specialists.py, spec.build_spec), so "passes"
here means the answer would have gone into a design.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchwright.design import optimise as O, specialists as SP, spec as S  # noqa: E402
from benchwright.design.ledger import Ledger  # noqa: E402

CANDIDATES = {
    "mechanical": ["user.CadQuery-Coder-7B", "Qwen3.5-4B-GGUF", "Qwen3.5-9B-GGUF", "Qwen3.8-27B-GGUF",
                   "Qwen3-Coder-30B-A3B-Instruct-GGUF"],
    "pcb": ["Qwen3.5-4B-GGUF", "Qwen3.5-9B-GGUF", "Qwen3.8-27B-GGUF"],
    "coding": ["Qwen3.5-4B-GGUF", "Qwen3.5-9B-GGUF", "Qwen3.8-27B-GGUF", "Qwen3-Coder-30B-A3B-Instruct-GGUF"],
    "general": ["Qwen3.5-4B-GGUF", "Qwen3.5-9B-GGUF", "Qwen3.8-27B-GGUF"],
    "helper": ["LFM3-1.7B-GGUF", "Qwen3-4B-Instruct-2507-GGUF", "Qwen3.5-4B-GGUF", "Qwen3.5-9B-GGUF",
               "Qwen3.8-27B-GGUF"],
    "vision": ["MiniCPM-V-4.6-GGUF", "Qwen3.5-4B-GGUF", "Qwen3.5-9B-GGUF", "Qwen3.8-27B-GGUF"],
}
REPEATS = {"mechanical": 2, "pcb": 2, "coding": 2, "general": 1, "helper": 1, "vision": 2}
PULLS = {"user.CadQuery-Coder-7B": "yuvit-batra/qwen2.5-coder-7b-cadquery-gguf:Q4_K_M"}

REQUESTS = [  # (request, what a right reading has)
    ("a drone with a claw that picks up litter up to 150 g, flies 15 minutes, under 450 dollars",
     {"payload_g": 150, "flight_time_min": 15, "budget_usd": 450}),
    ("a quadcopter that carries a 300 g camera for 20 minutes under 400 dollars",
     {"payload_g": 300, "flight_time_min": 20, "budget_usd": 400}),
    ("I want a hexacopter that can lift 1.2 kg of survey gear for 25 min with GPS",
     {"payload_g": 1200, "flight_time_min": 25, "rotors": 6, "gps": True}),
]
WEIGHT_REQUESTS = [("the cheapest drone you can make that flies 10 minutes", "cost"),
                   ("a really sleek, good looking camera drone for showing off", "looks"),
                   ("the lightest possible drone that carries a 100 g sensor", "mass")]
# claw geometries: (pivot radius, finger length, hold angle) around the run's own
GEOMETRIES = [(10.0, 62.0, 16.0), (10.0, 75.0, 12.0), (12.0, 55.0, 22.0)]
SERVO_TRAVEL = [60, 75, 45]
COPPER = [  # the board's copper table as board_review sends it: the claw carrier, a camera PDB, a heavy 5 V load
    {"i_5v_a": 0.871, "w_5v_needed_mm": None, "i_feed_a": 0.259, "w_feed_needed_mm": None},
    {"i_5v_a": 1.2, "w_5v_needed_mm": None, "i_feed_a": 0.36, "w_feed_needed_mm": None, "i_tap_a": 18.0},
    {"i_5v_a": 6.0, "w_5v_needed_mm": None, "i_feed_a": 1.8, "w_feed_needed_mm": None},
]


class Recorder:
    """Stands in for the model: records the exact call and answers with whatever it is handed."""
    mode = "live"
    on_call = None

    def __init__(self, answer=None):
        self.answer, self.sent, self.calls = answer, [], []

    def ask_json(self, role, system, user, schema, *, name, images=None):
        self.sent.append({"name": name, "role": role, "system": system, "user": user, "schema": schema,
                          "images": images or []})
        return self.answer


def _ipc(i):
    return Ledger().calc("trace_current_ipc2221", {"current": f"{min(i, 35.0):.3f} A", "temp_rise": "30.0 K",
                                                   "copper_weight": "2.0 oz/ft^2", "layer": "external"})["width"]


def _copper(c):
    c = dict(c)
    c["w_5v_needed_mm"], c["w_feed_needed_mm"] = round(_ipc(c["i_5v_a"]), 3), round(_ipc(c["i_feed_a"]), 3)
    return c


def _design(k: int):
    g = GEOMETRIES[k % 3]
    return SimpleNamespace(
        numbers={"gripper": {"geometry": {"r_mm": g[0], "L_mm": g[1], "hold_deg": g[2]},
                             "servo_travel_deg": SERVO_TRAVEL[k % 3]}},
        parts={"rangefinder": {"name": "VL53L1X time-of-flight rangefinder (I2C, 4 m)"}},
        board={"copper": _copper(COPPER[k % 3])}, files={})


def _rules_fw(d):
    us = round(1500 + d.numbers["gripper"]["servo_travel_deg"] / 90 * 500)
    return {"GRIP_ENABLE": 1, "GRIP_TYPE": 1, "SERVO9_FUNCTION": 28, "GRIP_GRAB": us, "GRIP_RELEASE": 1000,
            "GRIP_NEUTRAL": 1000, "GRIP_REGRAB": 0, "RNGFND1_TYPE": 16, "RNGFND1_ADDR": 41, "RNGFND1_MAX_CM": 400,
            "RNGFND1_ORIENT": 25}


def _capture(fn, *a):
    rec = Recorder()
    SP.bind(rec, Ledger(), ROOT / "bench" / "roles" / "tmp")
    fn(*a, rec)
    return rec.sent


def make_jobs(renders: list[Path]) -> list[dict]:
    from benchwright.design import gripper as GR
    from benchwright.design.llm import _data_url
    jobs = []
    for k in range(3):
        d = _design(k)
        for s in _capture(lambda d, r: GR.jaw_part(d), d):
            jobs.append(dict(s, id=f"cad{k}"))
        for s in _capture(lambda d, r: SP.board_review(d), d):
            jobs.append(dict(s, id=f"pcb{k}"))
        for s in _capture(lambda d, r: SP.firmware_params(d, _rules_fw(d)), d):
            jobs.append(dict(s, id=f"fw{k}"))
    for k, (text, _) in enumerate(REQUESTS):
        jobs.append({"id": f"req{k}", "name": "requirements", "role": "general", "system": S.SYSTEM, "user": text,
                     "schema": S.SCHEMA, "images": []})
    for k, (text, _) in enumerate(WEIGHT_REQUESTS):
        jobs.append({"id": f"wt{k}", "name": "objective_weights", "role": "helper", "system": O.WEIGHTS_SYSTEM,
                     "user": text, "schema": O.WEIGHTS_SCHEMA, "images": []})
    for k, p in enumerate(renders[:2]):
        jobs.append({"id": f"look{k}", "name": "looks", "role": "vision", "system": O.LOOKS_SYSTEM,
                     "user": "Score this quadcopter.", "schema": O.LOOKS_SCHEMA,
                     "images": [_data_url(p, 512)]})
    for j in jobs:
        j["models"] = CANDIDATES[j["role"]]
        j["repeats"] = REPEATS[j["role"]]
    return jobs


def profile_sequences() -> dict:
    """Each profile's role models, in the order a claw run calls them, to time loads and swaps."""
    from benchwright.config import load_profile
    order = [("general", "req0"), ("general", "req1"), ("helper", "wt0"), ("mechanical", "cad0"), ("coding", "fw0"),
             ("pcb", "pcb0"), ("vision", "look0"), ("vision", "look1"), ("general", "req2")]
    out = {}
    for name in ("gpu-8gb", "gpu-16gb", "gpu-24gb", "gpu-24gb-single", "gpu-32gb", "gpu-64gb"):
        p = load_profile(name)
        out[name] = {"max_loaded_models": p.max_loaded_models,
                     "calls": [{"role": r, "job": j, "model": p.model_for(r)} for r, j in order]}
    return out


# ------------------------------------------------------------------------------------------------------ score
class Answer:
    mode = "live"
    on_call = None

    def __init__(self, text, model):
        self.text, self._calls = text, [{"model": model}]

    @property
    def calls(self):
        return self._calls

    def ask_json(self, role, system, user, schema, *, name, images=None):
        from benchwright.design.llm import _parse_json
        return _parse_json(self.text)

    def say(self, *a, **k):
        return None


def gate(job: dict, text: str | None, model: str, tmp: Path) -> tuple[bool, list[dict], str]:
    """(passed, checks, note) for one answer, through the run's own gate code."""
    k = int(job["id"][-1])
    led = Ledger()
    llm = Answer(text, model)
    (tmp / "cad").mkdir(parents=True, exist_ok=True)
    SP.bind(llm, led, tmp)
    if job["name"] in ("cad_jaw", "board_review", "firmware_claw"):
        d = _design(k)
        if job["name"] == "cad_jaw":
            from benchwright.design import gripper as GR
            GR.jaw_part(d)
        elif job["name"] == "board_review":
            SP.board_review(d)
        else:
            SP.firmware_params(d, _rules_fw(d))
        g = next((e for e in led.events if e["kind"] == "gate"), None)
        return (bool(g and g["used"] == "model"), g["checks"] if g else [], g.get("note", "") if g else "")
    if job["name"] == "requirements":
        spec, log = S.build_spec(job["user"], llm)
        truth = REQUESTS[k][1]
        checks = [{"check": f, "ok": getattr(spec, f) == v and spec.source.get(f) == "model",
                   "detail": f"{getattr(spec, f)} from {spec.source.get(f)}, want {v}"} for f, v in truth.items()]
        return all(c["ok"] for c in checks), checks, "; ".join(log)
    from benchwright.design.llm import _parse_json
    m = _parse_json(text)
    if job["name"] == "objective_weights":
        ok = isinstance(m, dict) and all(isinstance(m.get(x), (int, float)) and 0 <= m[x] <= 3
                                         for x in ("cost", "performance", "mass", "looks"))
        want = WEIGHT_REQUESTS[k][1]
        top = ok and m[want] >= max(m[x] for x in ("cost", "performance", "mass", "looks"))
        return bool(ok and top), [{"check": "valid weights", "ok": ok, "detail": str(m)[:120]},
                                  {"check": f"{want} weighs most", "ok": bool(top), "detail": ""}], ""
    ok = isinstance(m, dict) and isinstance(m.get("score"), (int, float)) and 0 <= m["score"] <= 10 and \
        len(str(m.get("why", ""))) > 10
    return ok, [{"check": "score 0 to 10 with a reason", "ok": ok, "detail": str(m)[:160]}], \
        str(m.get("score")) if isinstance(m, dict) else ""


def score(jobs_path: Path, answers_path: Path, out: Path) -> dict:
    jobs = {j["id"]: j for j in json.loads(jobs_path.read_text())}
    rows = [json.loads(x) for x in answers_path.read_text().splitlines() if x.strip()]
    tmp = out.resolve() / "tmp"
    res: dict = {}
    for r in rows:
        if r.get("kind") != "answer":
            continue
        j = jobs[r["job"]]
        ok, checks, note = gate(j, r.get("text"), r["model"], tmp / f"{r['job']}-{r['model']}-{r.get('rep', 0)}")
        d = res.setdefault(j["role"], {}).setdefault(r["model"], {"n": 0, "pass": 0, "seconds": [], "fails": [],
                                                                    "scores": {}})
        d["n"] += 1
        d["pass"] += ok
        d["seconds"].append(r.get("seconds") or 0)
        if j["name"] == "looks" and note:
            d["scores"].setdefault(r["job"], []).append(note)
        if not ok:
            d["fails"].append({"job": r["job"], "why": [c["check"] + ": " + str(c["detail"])[:100]
                                                         for c in checks if not c["ok"]][:3] or [r.get("error", "")]})
    timing = [r for r in rows if r.get("kind") == "sequence"]
    loads = [r for r in rows if r.get("kind") == "load"]
    summary = {"roles": {role: {m: {"passed": f"{d['pass']}/{d['n']}", "rate": round(d["pass"] / d["n"], 2),
                                    "median_s": sorted(d["seconds"])[len(d["seconds"]) // 2], "fails": d["fails"][:4],
                                    "looks_scores": d["scores"]}
                                for m, d in ms.items()} for role, ms in res.items()},
               "profiles": timing, "loads": loads}
    out.mkdir(parents=True, exist_ok=True)
    (out / "roles.json").write_text(json.dumps(summary, indent=1))
    (out / "roles.md").write_text(markdown(summary), encoding="utf-8")
    return summary


def markdown(s: dict) -> str:
    L = ["# Role bake-off", "",
         "Each candidate answered the same Benchwright jobs through Lemonade; the run's own gates scored the answers "
         "(passed = the answer would have gone into the design). Times are answer times with the model already "
         "loaded.", "",
         "Run: one rented 48 GB cloud GPU, Lemonade 2026.48.3 with llama.cpp, 2026-11-28, answers in "
         "`bench/roles/answers.jsonl`. Rescoring the same answers with the current gates (`python bench/roles.py score`) "
         "gives these tables; the CAD gate gained its \"an arm, not a block\" check after this run, when a passing "
         "answer turned out to be a solid block. The profile timings below are the mixes as they stood during the run; "
         "the shipped profiles dropped the specialists that didn't beat the general model. Load times come from an NVMe "
         "disk cache on a rented cloud box, so a home PC's first load may take longer.", ""]
    names = {"mechanical": "CAD code (claw finger, CadQuery)", "pcb": "Board review (IPC-2221 widths)",
             "coding": "Firmware (ArduPilot claw parameters)", "general": "Planner (reading the request)",
             "helper": "Helper (objective weights)", "vision": "Vision (scoring renders)"}
    for role, ms in s["roles"].items():
        L += [f"## {names.get(role, role)}", "", "| Model | Passed | Median answer time |", "|---|---|---|"]
        for m, d in sorted(ms.items(), key=lambda kv: (-kv[1]["rate"], kv[1]["median_s"])):
            L.append(f"| {m} | {d['passed']} | {d['median_s']:.1f} s |")
        L.append("")
    if s.get("loads"):
        L += ["## Load times (cold, from disk cache)", "", "| Model | Load |", "|---|---|"]
        for r in s["loads"]:
            L.append(f"| {r['model']} | {r['seconds']:.1f} s |")
        L.append("")
    if s.get("profiles"):
        L += ["## Profiles in pipeline order", "", "| Profile | Calls | Model loads | Load time | Answer time | Total |",
              "|---|---|---|---|---|---|"]
        for p in s["profiles"]:
            L.append(f"| {p['profile']} | {p['calls']} | {p['loads']} | {p['load_s']:.1f} s | {p['answer_s']:.1f} s | "
                     f"{p['wall_s']:.1f} s |")
        L.append("")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("jobs")
    j.add_argument("-o", "--out", default=str(ROOT / "bench" / "roles" / "jobs.json"))
    j.add_argument("--render", action="append", default=[], help="renders for the vision job")
    s = sub.add_parser("score")
    s.add_argument("jobs")
    s.add_argument("answers")
    s.add_argument("-o", "--out", default=str(ROOT / "bench" / "roles"))
    a = ap.parse_args(argv)
    if a.cmd == "jobs":
        jobs = make_jobs([Path(p) for p in a.render])
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"jobs": jobs, "sequences": profile_sequences(), "pulls": PULLS}))
        print(f"{len(jobs)} jobs, {sum(len(x['models']) * x['repeats'] for x in jobs)} answers to collect")
    else:
        d = json.loads(Path(a.jobs).read_text())
        Path(a.out, "jobs_only.json").parent.mkdir(parents=True, exist_ok=True)
        Path(a.out, "jobs_only.json").write_text(json.dumps(d["jobs"] if isinstance(d, dict) else d))
        print(markdown(score(Path(a.out, "jobs_only.json"), Path(a.answers), Path(a.out))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
