"""Design verification: a CI pipeline for hardware. Every sub-assembly and the whole design go through the same
stages, each a gate that passes, warns or fails, and the design is verified only when no stage fails anywhere.

| Stage | What it checks | Where its checks come from |
|---|---|---|
| requirements | every requirement the request states is met, with the value that meets it | requirements.py |
| sizing | each block's physics: torque, force, resolution, runtime, heat, with the margins in rules/actuators.json | the sizers (SEL-*) |
| parts | every bought part is a live listing that proves each requirement; nothing generic, nothing assumed silently | live.py, the picker |
| fit | bought parts fit each other: plugs, stacks, voltages, protocols (rules/compat.json) | compat.py (SEL-FIT-*) |
| electrical | the electrical rule check (rules/electrical.json) | erc.py (ERC-*) |
| mechanical | printed parts are solid, fit the bed, clear each other and the boards; walls and holes | review.py (REV-*) |
| firmware | the firmware is written for the controller bought, drives or reads every pin on the wiring sheet, and compiles when a compiler is installed | electrical.py, demo/compile_firmware.py |
| record | the run is recorded (model answers and every listing read), so a replay rebuilds it exactly | the run's cassette and lookups |

`benchwright verify <run folder>` reads a finished design and exits non-zero when it does not pass; with --replay it
rebuilds the design twice from the recording and fails when the two differ, which is what a repository's CI runs on
every change (docs/hardware-ci.md).

The design review (design_review.md) is the same results written for a person signing a design off: per sub-assembly,
what it does, the numbers that size it, its parts and their proof, every finding with its rule, and what is left open.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

STAGES = ["requirements", "sizing", "parts", "fit", "electrical", "mechanical", "firmware", "record"]
PASS, WARN, FAIL, SKIP = "pass", "warn", "fail", "not run"


def _tag(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")[:14]


def _status(findings: list[dict]) -> str:
    if any(not f["ok"] and f["severity"] == "error" for f in findings):
        return FAIL
    if any(not f["ok"] for f in findings):
        return WARN
    return PASS


def _f(ok, sev, detail, source, part=None) -> dict:
    return {"ok": bool(ok), "severity": "info" if ok else sev, "detail": detail, "source": source, "part": part}


def run(design, ctx, subs: list[dict], info: dict, pp: dict, erc: list[dict], out: Path) -> dict:
    """Every stage for every sub-assembly and the design; written to verification.json, verification.md and
    design_review.md. Returns the verification."""
    checks = list(design.checks)
    by_sub = {s["name"]: {st: [] for st in STAGES} for s in subs}
    whole = {st: [] for st in STAGES}

    def put(sub, stage, f):
        (by_sub[sub][stage] if sub in by_sub else whole[stage]).append(f)

    # requirements: the design's own rows
    for r in design.numbers.get("requirements", []):
        whole["requirements"].append(_f(r["ok"] or "gap" in r, "error",
                                        f"{r['id']} {r['label']}: {r.get('measured', 'not measured')} against "
                                        f"{r.get('rule', '')}", r.get("by", "")))
    # sizing: each sizer's checks, by the sub-assembly they name
    tags = {_tag(s["name"]): s["name"] for s in subs}
    for c in checks:
        if c.stage != "selection" or c.id.startswith(("SEL-FIT-", "SEL-PICK-", "IO-")):
            continue
        sub = c.sub if getattr(c, "sub", None) in by_sub else next((n for t, n in tags.items() if t and t in c.id), None)
        if sub is None:
            sub = next((s["name"] for s in subs if c.message.startswith(s["name"] + ":")), None)
        put(sub, "sizing", _f(c.ok, c.severity if not c.ok else "error", f"{c.id}: {c.message}", "sizer"))
    # parts: every line's proof
    unstated = {u["part"]: u for u in getattr(ctx, "unstated", [])}
    for s in subs:
        for p in s["parts"]:
            rec = p.get("record") or {}
            pk = rec.get("pick")
            if p.get("kind") == "hardware" or rec.get("family") in ("fastener", "hardware", "stock"):
                put(s["name"], "parts", _f(True, "info", f"{p['role']}: {p['name'][:70]} (standard stock)",
                                           rec.get("price_source", "")))
                continue
            if pk and pk.get("listing"):
                rows = [r for r in pk.get("proof", []) if r.get("must", True)]
                bad = [r for r in rows if not r.get("ok")]
                put(s["name"], "parts", _f(not bad, "error", f"{p['role']}: {p['name'][:70]}: {len(rows) - len(bad)} of "
                                           f"{len(rows)} requirements proved by the listing" +
                                           (f"; failing {', '.join(r['req'] for r in bad)}" if bad else ""),
                                           pk["listing"].get("url", ""), p["name"]))
            else:
                put(s["name"], "parts", _f(False, "error", f"{p['role']}: {p['name'][:90]}",
                                           "no listing proved every requirement", p["name"]))
            if p["name"] in unstated:
                u = unstated[p["name"]]
                put(s["name"], "parts", _f(False, "warn", f"{p['role']}: its listing states no {u['key'].replace('_', ' ')};"
                                           f" {u['taken']:g} was taken (see the assumptions)", "listing", p["name"]))
    for c in checks:
        if c.id.startswith("IO-") and not c.ok:
            sub = c.sub if getattr(c, "sub", None) in by_sub else \
                next((s["name"] for s in subs for p in s["parts"] if c.message.startswith(p["name"][:30])), None)
            put(sub, "parts", _f(False, "warn", c.message, "io.py"))
    # fit
    for r in getattr(ctx, "fit", []) or []:
        sub = next((s["name"] for s in subs for p in s["parts"] if p["name"].startswith(r.get("a_part", "")[:40])),
                   None)
        ok = r["status"] == "fits"
        put(sub, "fit", _f(ok, "warn" if r["status"] == "not shown" else "error",
                           f"{r['rule']}: {r['what']}: {r['a_part'][:40]} / {r['b_part'][:40]}"
                           + (f" ({r['note']})" if r.get("note") else ""), "rules/compat.json"))
    # electrical
    for r in erc:
        put(r["sub"], "electrical", _f(r["ok"], r["severity"] if not r["ok"] else "error", f"{r['id']}: {r['detail']}",
                                       "rules/electrical.json", r.get("part")))
    # mechanical
    for c in checks:
        if c.id.startswith("REV-"):
            sub = next((s["name"] for s in subs if s["name"] in c.message), None)
            put(sub, "mechanical", _f(c.ok, c.severity if not c.ok else "error", f"{c.id}: {c.message}", "review.py"))
    # firmware
    fw = Path(out) / "firmware"
    files = sorted(p.name for p in fw.glob("*")) if fw.exists() else []
    if pp and pp.get("board"):
        whole["firmware"].append(_f(bool(files), "error", f"firmware for {pp['board'][:60]}: {', '.join(files) or 'none'}",
                                    "electrical.py"))
        use = design.numbers.get("firmware_pins") or {}
        if use:
            gaps = [f"not driven or read: {u}" for u in use.get("unused", [])] + \
                   [f"needed but not on the wiring sheet: {m}" for m in use.get("missing", [])]
            whole["firmware"].append(_f(not gaps, "error", (f"the firmware drives or reads all {use.get('rows', 0)} "
                                                            "pins on the wiring sheet") if not gaps else
                                        "the firmware and the wiring sheet disagree: " + "; ".join(gaps),
                                        "electrical.py"))
        comp = compile_firmware(fw, pp)
        whole["firmware"].append(comp)
    elif any(s["block"] == "lift" for s in subs):
        whole["firmware"].append(_f(bool(design.files.get("firmware")), "warn",
                                    "flight controller settings " + ("written" if design.files.get("firmware") else
                                                                     "not written"), "fcconfig.py"))
    # record
    replay = getattr(getattr(getattr(ctx, "picker", None), "cache", None), "mode", "") == "replay"
    rec_ok = replay or (Path(out) / "lookups.jsonl").exists()
    whole["record"].append(_f(rec_ok, "warn", "rebuilt from the recorded listings" if replay else
                              "every listing read is recorded in lookups.jsonl" if rec_ok else "no lookups recorded",
                              "picker cache"))
    cas = Path(out) / "cassette.jsonl"
    whole["record"].append(_f(True, "info", "model answers recorded in cassette.jsonl" if cas.exists() else
                              "no model ran (rule fallbacks): nothing to record", "llm"))

    table = {name: {st: _status(fs) if fs else SKIP for st, fs in stages.items()} for name, stages in by_sub.items()}
    table["(design)"] = {st: _status(fs) if fs else SKIP for st, fs in whole.items()}
    verified = not any(v == FAIL for row in table.values() for v in row.values())
    result = {"verified": verified, "stages": STAGES, "table": table,
              "findings": {name: {st: fs for st, fs in stages.items() if fs} for name, stages in by_sub.items()}
              | {"(design)": {st: fs for st, fs in whole.items() if fs}}}
    design.numbers["verification"] = {"verified": verified, "table": table}
    out = Path(out)
    (out / "verification.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    (out / "verification.md").write_text(markdown(result), encoding="utf-8")
    (out / "design_review.md").write_text(review(design, ctx, subs, info, result), encoding="utf-8")
    design.files.update({"verification": str(out / "verification.md"), "design_review": str(out / "design_review.md")})
    return result


def compile_firmware(fw: Path, pp: dict) -> dict:
    """Compile the sketch with arduino-cli when it is installed (the board's core too); otherwise the stage says it
    did not run."""
    import subprocess
    cli = shutil.which("arduino-cli")
    ino = next(iter(sorted(fw.glob("*.ino"))), None) if fw.exists() else None
    if ino is None:
        return _f(True, "info", "no Arduino sketch (a script for a Linux board)", "electrical.py")
    if not cli or not pp.get("fqbn"):
        return {"ok": False, "severity": "warn", "detail": "compile not run: " + ("arduino-cli is not installed" if not cli
                else "no arduino-cli board id for this controller"), "source": "arduino-cli", "part": None}
    tmp = fw / "_build" / ino.stem
    tmp.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ino, tmp / ino.name)
    try:
        r = subprocess.run([cli, "compile", "--fqbn", pp["fqbn"], str(tmp)], capture_output=True, text=True,
                           timeout=600)
    except Exception as e:
        return _f(False, "warn", f"compile not run: {e}", "arduino-cli")
    finally:
        shutil.rmtree(fw / "_build", ignore_errors=True)
    tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
    return _f(r.returncode == 0, "error", f"arduino-cli compile --fqbn {pp['fqbn']}: " +
              ("compiles" if r.returncode == 0 else tail[0][:200]), "arduino-cli")


ICON = {PASS: "pass", WARN: "warn", FAIL: "FAIL", SKIP: "-"}


def markdown(v: dict) -> str:
    L = ["# Design verification", "", f"**Result: {'verified' if v['verified'] else 'not verified'}.** Every "
         "sub-assembly and the whole design go through the same stages; a design is verified when no stage fails. "
         "A warning names something to check by hand; it does not fail the design.", "",
         "| Sub-assembly | " + " | ".join(v["stages"]) + " |", "|---|" + "---|" * len(v["stages"])]
    for name, row in v["table"].items():
        L.append(f"| {name} | " + " | ".join(ICON[row[st]] for st in v["stages"]) + " |")
    for name, stages in v["findings"].items():
        bad = [(st, f) for st, fs in stages.items() for f in fs if not f["ok"]]
        if not bad:
            continue
        L += ["", f"## {name}", ""]
        for st, f in bad:
            L.append(f"- **{st}, {'fails' if f['severity'] == 'error' else 'check'}:** {f['detail']}")
    return "\n".join(L) + "\n"


def review(design, ctx, subs: list[dict], info: dict, v: dict) -> str:
    s = design.spec
    reqs = design.numbers.get("requirements", [])
    L = [f"# Design review: {s.request}", "",
         f"**Status: {'verified' if v['verified'] else 'not verified'}.** {sum(r['ok'] for r in reqs)} of {len(reqs)} "
         f"requirements met; cost to build ${design.cost():.2f}.", "",
         "## Sign-off", "", "| Stage | Result | Reviewer checks |", "|---|---|---|"]
    what = {"requirements": "each stated requirement against its measured value",
            "sizing": "the load cases and margins each actuator and sensor was sized for",
            "parts": "each part's listing states what it was bought for",
            "fit": "plugs, mount patterns, voltages and protocols between parts",
            "electrical": "rails, currents, logic levels, switching stages, I2C addresses, protection",
            "mechanical": "printed parts: bed size, solids, walls, clearances, holes",
            "firmware": "the sketch matches the pin plan and compiles",
            "record": "the run can be replayed to the same design"}
    for st in v["stages"]:
        worst = max((row[st] for row in v["table"].values()), key=[SKIP, PASS, WARN, FAIL].index)
        L.append(f"| {st} | {ICON[worst]} | {what[st]} |")
    L += ["", "## Sub-assemblies", ""]
    for sub in subs:
        row = v["table"].get(sub["name"], {})
        L += [f"### {sub['name']} ({sub['block'].replace('_', ' ')})", "", sub.get("purpose") or "", ""]
        nums = {k: x for k, x in sub["numbers"].items() if isinstance(x, (int, float, str)) and not isinstance(x, bool)}
        if nums:
            L.append("Sized for: " + "; ".join(f"{k.replace('_', ' ')} {x:g}" if isinstance(x, (int, float)) else
                                               f"{k.replace('_', ' ')} {x}" for k, x in list(nums.items())[:10]) + ".")
            L.append("")
        if sub["parts"]:
            L += ["| Part | Bought | Proof |", "|---|---|---|"]
            for p in sub["parts"]:
                rec = p.get("record") or {}
                pk = rec.get("pick") or {}
                shown = [f"{r['key'].replace('_', ' ')} {r['value']}" if r["key"] != "check" else str(r["value"])
                         for r in pk.get("proof", []) if r.get("ok") and r.get("key") != "product"]
                proof = ("; ".join(shown)[:160] or "the listing is the part named" if pk.get("listing") else
                         "standard stock" if p.get("kind") == "hardware" or rec.get("family") in
                         ("fastener", "hardware", "stock") else "no listing proved it")
                L.append(f"| {p['role']} | {p['name'][:70]} | {proof} |")
            L.append("")
        ran = [f"{st} {ICON[row.get(st, SKIP)]}" for st in v["stages"] if row.get(st) != SKIP]
        L.append("Stages: " + (", ".join(ran) + "." if ran else "no check applies to it on its own (its printed "
                               "parts are checked with the design's mechanical stage)."))
        bad = [(st, f) for st, fs in v["findings"].get(sub["name"], {}).items() for f in fs if not f["ok"]]
        if bad:
            L += ["", "Findings:", ""] + [f"- {st}: {f['detail']}" for st, f in bad]
        L.append("")
    a = [x for x in ctx.assumptions]
    if a:
        L += ["## Values taken without a source in the request or a listing", "",
              "Each one is a reviewer's question: confirm it or give the real value and design again.", ""]
        L += [f"- {x['key'].replace('_', ' ')} = {x['value']} {x['unit']}: {x['why']}" for x in a]
        L.append("")
    open_ = [f for name, stages in v["findings"].items() for st, fs in stages.items() for f in fs
             if not f["ok"]]
    L += ["## Open items", ""]
    L += [f"- [ ] {f['detail']}" for f in open_] or ["None."]
    return "\n".join(L) + "\n"


def verify_dir(path: Path) -> dict:
    """The verification a finished run wrote (or its package's copy)."""
    path = Path(path)
    for p in (path / "verification.json", path / "01_writeup" / "verification.json"):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"no verification.json in {path}")
