"""model_trace.md: every model call in a run, in order, as the harness saw it.

For each call: which role asked, which model Lemonade had loaded for it (and whether it had to be loaded, what that
cost and what it pushed out), what was sent, what came back, and what the harness did with it: the checks it ran
and whether the answer or the rule result went into the design.
"""
from __future__ import annotations

from pathlib import Path

# what the harness checks for each kind of call (calls without a gate event are checked where they are used)
CHECKED_BY = {
    "requirements": "every number must appear in the request; units parsed; scope guard drops features nobody asked for",
    "concept": "free text, shown to the user only; nothing in the design comes from it",
    "objective_weights": "each weight a number from 0 to 3, else the rule weights",
    "looks": "a score from 0 to 10 with a reason, else the stated looks rule",
    "parts": "numbers not written in the listing are dropped; the part must exist in the catalog to be bought",
}


def _short(s, n=220):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def rows(events: list[dict]) -> list[dict]:
    out, by_name = [], {}
    for e in events:
        if e.get("kind") == "model":
            r = {"n": len(out) + 1, "name": e.get("name"), "role": e.get("role") or "general",
                 "model": e.get("model"), "seconds": e.get("seconds"), "loaded": e.get("loaded"),
                 "load_seconds": e.get("load_seconds"), "evicted": e.get("evicted") or [],
                 "sent": e.get("sent"), "answer": e.get("answer"), "error": e.get("error"), "gate": None}
            out.append(r)
            by_name[r["name"]] = r
        elif e.get("kind") == "gate":
            r = by_name.get(e.get("name"))
            if r is not None and r["gate"] is None:
                r["gate"] = e
    return out


def summary(events: list[dict]) -> dict:
    rs = rows(events)
    roles: dict[str, dict] = {}
    for r in rs:
        d = roles.setdefault(r["role"], {"model": r["model"], "calls": 0, "seconds": 0.0, "accepted": 0,
                                         "gated": 0, "loads": 0, "load_seconds": 0.0})
        d["calls"] += 1
        d["seconds"] += r["seconds"] or 0
        if r["loaded"] == "cold":
            d["loads"] += 1
            d["load_seconds"] += r["load_seconds"] or 0
        if r["gate"]:
            d["gated"] += 1
            d["accepted"] += r["gate"]["used"] == "model"
    return {"calls": len(rs), "roles": roles,
            "load_seconds": round(sum(r["load_seconds"] or 0 for r in rs if r["loaded"] == "cold"), 1),
            "model_seconds": round(sum(r["seconds"] or 0 for r in rs), 1)}


def write(events: list[dict], out: Path) -> Path:
    rs = rows(events)
    run = next((e for e in events if e.get("kind") == "run"), {})
    s = summary(events)
    L = ["# Model trace", "",
         "Every model call in this run, in order. The harness sends each role's question to the model the profile "
         "names for that role, through Lemonade, and checks the answer before anything uses it.", ""]
    if run.get("profile"):
        L.append(f"Profile **{run['profile']}**. Roles: " + ", ".join(f"{k} = {v}" for k, v in
                                                                         (run.get("roles") or {}).items()) + ".")
        L.append("")
    if run.get("mode"):
        L.append(f"Mode **{run['mode']}**" + (f", Lemonade {run['lemonade_version']}" if run.get("lemonade_version")
                                             else "") + (f", llama.cpp backend {run['llamacpp_backend']}"
                                                        if run.get("llamacpp_backend") else "") + ".")
        L.append("")
    if not rs:
        L += ["No model calls: this run used the rule results throughout (offline mode).", ""]
    L += [f"{s['calls']} calls, {s['model_seconds']} s answering, {s['load_seconds']} s loading models.", "",
          "| Role | Model | Calls | Answer time | Loads (time) | Gated answers used |", "|---|---|---|---|---|---|"]
    for role, d in s["roles"].items():
        L.append(f"| {role} | {d['model']} | {d['calls']} | {d['seconds']:.1f} s | {d['loads']} "
                 f"({d['load_seconds']:.1f} s) | " + (f"{d['accepted']} of {d['gated']}" if d["gated"] else "n/a")
                 + " |")
    L.append("")
    for r in rs:
        load = {"warm": "already loaded", "cold": f"loaded in {r['load_seconds']} s"}.get(r["loaded"] or "",
                                                                                         r["loaded"] or "")
        if r["evicted"]:
            load += ", pushed out " + ", ".join(r["evicted"])
        L += [f"## {r['n']}. {r['name']}: {r['role']} → {r['model']}", "",
              f"- **Lemonade:** {load or 'n/a'}; answered in {r['seconds']} s" if r["seconds"] is not None else
              f"- **Lemonade:** {load or 'n/a'}",
              f"- **Sent:** {_short(r['sent'])}",
              f"- **Came back:** " + (f"error: {_short(r['error'])}" if r["error"] else _short(r["answer"]))]
        g = r["gate"]
        if g:
            L.append(f"- **Harness:** {'used the model answer' if g['used'] == 'model' else 'used the rule result'}"
                     + (f" ({g['note']})" if g.get("note") else ""))
            for c in g["checks"]:
                L.append(f"  - {'pass' if c['ok'] else 'FAIL'}: {c['check']}: {c['detail']}")
        else:
            L.append(f"- **Harness:** {CHECKED_BY.get(r['name']) or CHECKED_BY.get(str(r['name']).split('_')[0], 'checked where it is used')}")
        L.append("")
    p = Path(out) / "model_trace.md"
    p.write_text("\n".join(L), encoding="utf-8")
    return p
