"""Command line: benchwright <command>

    doctor                     check Lemonade is up, the profile's models exist, the router is registered
    router build [-o DIR]      write the router policies (rules + llm) for a profile as JSON
    router install             register the router with Lemonade (POST /pull) and load the pinned model
    router test "PROMPT"       show which model a prompt routes to (server /routing/validate, or --local)
    ask "QUESTION"             run the agent (router mode; --swap for explicit load/unload)
    check IMAGE                photo or drawing of a bracket -> cited strength check
    design "REQUEST"           one request -> a buildable design: parts, CAD, power board, harness, build book
    replay RUN_DIR             play a recorded run's live view back (for screen captures; no model needed)
    record RUN_DIR -o demo.mp4 turn a recorded run into a sped-up demo video (needs ffmpeg)
    install                    put benchwright.Benchwright in Lemonade's model list, started at every log-in
    install --target AGENT     add the Benchwright MCP server to a coding agent `lemonade launch` starts
    uninstall                  take it off Lemonade's list and stop starting it at log-in
    serve                      run Benchwright as a model in Lemonade in this console (what install starts)
    mcp [--http]               serve engcalc and the design pipeline as an MCP server
    demo [--mock]              the scripted demo; --mock runs it against a built-in fake Lemonade
"""
from __future__ import annotations

import argparse
import os
import json
import sys
from pathlib import Path

from . import __version__
from .config import REPO_ROOT, load_profile
from .lemonade import Lemonade, LemonadeError
from .router import build_policy, route_locally, write_policies


def _client(profile) -> Lemonade:
    return Lemonade(profile.base, profile.api_key())


def _models(prof, c, fix: bool) -> int:
    """Each model the profile uses: present, or pulled into Lemonade when fix. Returns how many are missing."""
    names = c.model_names()
    bad = 0
    pulls = {r.model: r for r in prof.roles.values() if r.pull}
    for m in prof.distinct_models():
        ok = m in names
        if not ok and fix:
            r = pulls.get(m)
            print(f"pull  {m} (first time only; a few GB) ...", flush=True)
            if r:
                c.pull_model(m, r.pull)
            else:
                c.post("/pull", {"model_name": m}, timeout=7200)
            ok = m in c.model_names()
        bad += not ok
        hint = (f"lemonade pull {m} --checkpoint main {pulls[m].pull} --recipe llamacpp" if m in pulls
                else f"lemonade pull {m}")
        lic = f"   ({pulls[m].license})" if m in pulls and pulls[m].license else ""
        print(f"{'ok  ' if ok else 'MISS'}  {m}{lic}" + ("" if ok else f"   -> {hint}  (or benchwright doctor --fix)"))
    return bad


def cmd_doctor(a) -> int:
    prof = load_profile(a.profile)
    print(f"profile {prof.name}: {len(prof.distinct_models())} models, {prof.total_gb()} GB, "
          f"budget {prof.memory_budget_gb or '-'} GB, max_loaded_models {prof.max_loaded_models}")
    c = _client(prof)
    try:
        health = c.health()
    except LemonadeError as e:
        print(f"FAIL  {e}")
        return 1
    print(f"ok    Lemonade at {prof.base} ({health.get('status', 'ok')})")
    bad = _models(prof, c, getattr(a, "fix", False))
    names = c.model_names()
    from . import autostart
    at_login = autostart.enabled()
    up = autostart.running(13306)
    print(f"{'ok  ' if up else 'note'}  benchwright.Benchwright in Lemonade: "
          f"{'running' if up else 'not running'}, {'starts at log-in' if at_login else 'not set to start at log-in'}"
          + ("" if up and at_login else "   -> benchwright install"))
    r = prof.router_name in names
    print(f"{'ok  ' if r else 'MISS'}  router {prof.router_name}" + ("" if r else "   -> benchwright router install"))
    from . import extras
    gone = extras.missing()
    print(f"{'ok  ' if not gone else 'MISS'}  3D toolkit (CadQuery)" + (f": {', '.join(gone)} missing   -> "
                                                                         "benchwright install" if gone else ""))
    bad = bad or bool(gone)
    mx = (health.get("max_models") or {}).get("llm")
    if mx is not None and mx < prof.max_loaded_models:
        print(f"note  Lemonade keeps {mx} LLMs loaded; the profile wants {prof.max_loaded_models}: "
              f"lemonade config set max_loaded_models={prof.max_loaded_models}")
    return 1 if bad else 0


def cmd_router(a) -> int:
    prof = load_profile(a.profile)
    if a.action == "build":
        for p in write_policies(prof, Path(a.out)):
            print(p)
        return 0
    if a.action == "install":
        c = _client(prof)
        print(json.dumps(c.register_router(build_policy(prof, a.kind))))
        for r in prof.roles.values():
            if r.pinned:
                _, secs = c.load(r.model, pinned=True, llamacpp_backend=prof.llamacpp_backend,
                                 ctx_size=prof.ctx_size)
                print(f"loaded {r.model} (pinned) in {secs:.1f}s")
        return 0
    if a.action == "test":
        pol = build_policy(prof, "rules")
        d = route_locally(pol, a.prompt, a.image) if a.local else _client(prof).validate_route(
            pol, a.prompt, has_images=a.image)
        print(json.dumps(d, indent=2))
        return 0
    return 2


def cmd_ask(a) -> int:
    from .agent import Agent, result_to_json
    prof = load_profile(a.profile)
    res = Agent(prof, mode="swap" if a.swap else "router").run(a.question)
    if a.json:
        print(result_to_json(res))
    else:
        print(res.answer)
        print("\n" + res.render_trace(), file=sys.stderr)
    return 0


def cmd_check(a) -> int:
    from .vision import photo_check
    prof = load_profile(a.profile)
    chk = photo_check(_client(prof), prof, a.image, hint=a.note or "", required_sf=a.sf,
                      deflection_limit=a.deflection_limit)
    print(chk.render())
    return 0 if chk.verdict == "PASS" else 3


def cmd_profiles(a) -> int:
    from .config import CONFIG_DIR, auto_profile, VRAM_PROFILES
    pick, why = auto_profile()
    print(f"auto: {why}\n")
    roles = ("general", "helper", "coding", "mechanical", "pcb", "vision")
    names = [f"gpu-{v}gb" for v in VRAM_PROFILES] + ["gpu-24gb-single", "strix-halo-128gb"]
    for n in names:
        p = load_profile(n)
        mark = "*" if n == pick else " "
        print(f"{mark} {n:17} {p.total_gb():6.1f} GB, {p.max_loaded_models} loaded  "
              f"{'tested: ' + p.tested if p.tested else 'picked from published results, untested'}")
        for r in roles:
            print(f"      {r:10} {p.model_for(r)}")
    return 0


def cmd_design(a) -> int:
    from .design import pipeline
    from .design.console import Live
    from .design.llm import DesignLLM, LemonadeDesignLLM, ReplayLLM
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.replay:
        llm = ReplayLLM(Path(a.replay))
    elif a.offline:
        llm = None
    else:
        prof = load_profile(a.profile)
        if a.npu:
            from .config import with_npu_helper
            prof = with_npu_helper(prof)
        if (a.profile or os.environ.get("BENCHWRIGHT_PROFILE") or "auto") == "auto":
            from .config import auto_profile
            print(f"profile: {auto_profile()[1]}", file=sys.stderr)
        cassette = out / "cassette.jsonl"
        cassette.write_text("", encoding="utf-8")
        llm = LemonadeDesignLLM(prof, use_router=a.router, cassette=cassette)
        try:
            llm.client.health()
        except Exception as e:
            print(f"Lemonade is not reachable at {prof.base} ({e}). Start it, or run with --offline.", file=sys.stderr)
            return 1
    ev = None
    if getattr(a, "evidence", False):
        from .evidence import Evidence
        ev = Evidence(out, prof if not (a.replay or a.offline) else a.profile,
                      getattr(llm, "client", None), a.request).start()
    live = None if a.json else Live(calcs=not a.quiet)
    if a.shops is not None:
        os.environ["BENCHWRIGHT_SHOPS"] = a.shops
    design, ledger, _ = pipeline.run(a.request, out, llm=llm, sink=live)
    blocked = [r for r in design.numbers.get("requirements", []) if not r["ok"] and "gap" not in r]
    if ev:
        d = ev.finish(llm, design)
        print(f"evidence: {d / 'README.md'}", file=sys.stderr)
    if a.json:
        print(json.dumps({"variant": design.variant, "cost_usd": design.cost(), "mass_g": design.mass_g(),
                          "numbers": {k: v for k, v in design.numbers.items() if not isinstance(v, (dict, list))},
                          "failed": [c.id for c in design.failed], "files": design.files,
                          "requirements_not_met": [r["id"] for r in blocked]}, indent=1, default=str))
    elif blocked:
        print((out / "requirements_not_met.md").read_text(encoding="utf-8"), file=sys.stderr)
    if blocked:
        return 4                       # stopped: a stated requirement can't be met (see requirements_not_met.md)
    v = design.numbers.get("verification") or {}
    if design.failed or (v and not v.get("verified")):
        return 2                       # built, but a check or a verification stage fails (see verification.md)
    return 0


def cmd_replay(a) -> int:
    from .design.console import replay
    return replay(Path(a.run), speed=a.speed, calcs=not a.quiet)


def cmd_record(a) -> int:
    from .design.record import record
    out = record(Path(a.run), Path(a.out), speed=a.speed, title=a.title, model_note=a.note)
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


def cmd_bench(a) -> int:
    """benchwright bench on|off|status: switch the MCP tools on or off for every agent."""
    from . import intent
    if a.state in ("on", "off"):
        p = intent.set_enabled(a.state == "on")
        print(f"Benchwright tools {'on' if a.state == 'on' else 'off'} ({p}). Restart the agent's MCP servers "
              "(or the agent) for it to take effect.")
    else:
        print(f"Benchwright tools are {'on' if intent.enabled() else 'off'}.")
    return 0


def cmd_install(a) -> int:
    """`benchwright install`: Benchwright in Lemonade's model list from now on. Pulls the models this machine's
    profile needs, adds benchwright.Benchwright to Lemonade, and starts it at every log-in. With --target, adds the
    MCP server to coding agents instead (claude, opencode, codex, junie, print)."""
    targets = list(a.target or [])
    agents = [t for t in targets if t != "lemonade"]
    rc = 0
    if not targets or "lemonade" in targets:
        rc = _install_lemonade(a)
    if agents:
        from .install import install
        rc = install(agents, dry_run=a.dry_run, command=a.command) or rc
    return rc


def _install_lemonade(a) -> int:
    import time
    from . import autostart
    from .config import auto_profile
    name = a.profile or os.environ.get("BENCHWRIGHT_PROFILE") or "auto"
    if name == "auto":
        name, why = auto_profile()
        print(f"profile {name} ({why})")
    prof = load_profile(name)
    c = _client(prof)
    try:
        c.health()
    except LemonadeError:
        print(f"Lemonade is not running at {prof.base}. Install it from https://lemonade-server.ai, open it, and run "
              "`benchwright install` again.")
        return 1
    print(f"ok    Lemonade at {prof.base}")
    if a.dry_run:
        from . import extras
        if not getattr(a, "no_cad", False) and extras.missing():
            print("would install the 3D toolkit: " + " ".join(extras.requirements("cad")))
        print(autostart.enable(name, a.port, a.model, dry_run=True))
        return 0
    if not a.no_pull and _models(prof, c, fix=True):
        print("Some models did not download; run `benchwright install` again to retry.")
        return 1
    if not getattr(a, "no_cad", False) and not _ensure_cad():
        return 1
    import importlib.util
    if importlib.util.find_spec("playwright") is None:
        print("note  Amazon is skipped until Playwright is installed (pip install playwright); Shop's catalog is "
              "searched either way")
    print(f"ok    {autostart.enable(name, a.port, a.model)}")       # -m carries over to the background server
    print(f"ok    Benchwright {autostart.start_service(name, a.port, a.model)}")
    for _ in range(40):
        if "benchwright.Benchwright" in c.model_names():
            print("ok    benchwright.Benchwright is in Lemonade's model list")
            break
        time.sleep(0.5)
    else:
        print(f"note  not in Lemonade's model list yet; it registers once Lemonade answers. Log: {autostart.log_path()}")
    print("\nOpen Lemonade, pick benchwright.Benchwright in the model list, and describe something to build.\n"
          f"It starts with your computer from now on. Designs are saved in {Path.home() / 'benchwright-runs'}.\n"
          "To take it out: benchwright uninstall")
    return 0


def _ensure_cad() -> bool:
    """The 3D toolkit every design draws its parts with (the `cad` extra): installed into this Python when missing,
    then proven by importing CadQuery in a fresh interpreter."""
    import sys
    from . import extras
    if not extras.missing() and extras.cad_works():
        print("ok    3D toolkit (CadQuery)")
        return True
    print("...   installing the 3D toolkit (CadQuery and the libraries the models and build book are drawn with); "
          "a few minutes the first time")
    ok, tail = extras.install("cad")
    if ok and not extras.missing() and extras.cad_works():
        print("ok    3D toolkit (CadQuery) installed")
        return True
    print("FAIL  the 3D toolkit did not install, and every design needs it to draw its parts:")
    for line in tail.splitlines()[-6:]:
        print(f"      {line}")
    print(f'      Install it yourself with: "{sys.executable}" -m pip install "benchwright[cad]"')
    print("      then run `benchwright install` again.")
    return False


def cmd_uninstall(a) -> int:
    from . import autostart
    from .serve import PROVIDER, _cli, lemonade_exe
    if (autostart.running(a.port) or {}).get("busy") and not a.force:
        print("Benchwright is working on a design right now. Run `benchwright uninstall` again when it is done, or "
              "add --force to stop it anyway.")
        return 1
    for line in autostart.disable():
        print(f"ok    {line}")
    print(f"ok    background server {autostart.stop_now(a.port)}")
    exe = lemonade_exe()
    if exe:
        r = _cli(exe, load_profile(a.profile or os.environ.get("BENCHWRIGHT_PROFILE") or "gpu-8gb"),
                 "cloud", "uninstall", PROVIDER)
        print("ok    benchwright.Benchwright removed from Lemonade" if r.returncode == 0 else
              f"note  lemonade cloud uninstall {PROVIDER}: {(r.stderr or r.stdout).strip()[:200]}")
    else:
        print(f"note  run `lemonade cloud uninstall {PROVIDER}` to take it off Lemonade's list")
    print("Benchwright itself is still installed; `pip uninstall benchwright` removes it. The models stay in Lemonade.")
    return 0


def cmd_mcp(a) -> int:
    from .mcp_server import main
    main(http=a.http, host=a.host, port=a.port)
    return 0


def cmd_serve(a) -> int:
    from .serve import serve
    return serve(a.profile, host=a.host, port=a.port, do_register=not a.no_register, evidence=a.evidence,
                 log=a.log)


def cmd_demo(a) -> int:
    sys.path.insert(0, str(REPO_ROOT / "demo"))
    import run_demo  # type: ignore
    return run_demo.main(["--mock"] if a.mock else [])


def cmd_verify(a) -> int:
    """Read (or, with --replay, rebuild) each design's verification and fail the command when one does not pass."""
    import hashlib
    import tempfile
    from .design.general import verify as VF
    results, ok_all = [], True
    for run in a.runs:
        run = Path(run)
        if a.replay:
            from .design import pipeline
            from .design.llm import ReplayLLM
            cas = run / "cassette.jsonl"
            req = run / "request.txt"
            text = req.read_text(encoding="utf-8").strip() if req.exists() else \
                json.loads((run / "design.json").read_text(encoding="utf-8"))["spec"]["request"]
            os.environ["BENCHWRIGHT_SHOPS"] = ""              # a replay never goes online
            digests, v = [], None
            for _ in range(2):
                with tempfile.TemporaryDirectory() as t:
                    import shutil
                    rec = Path(t) / "recording"              # the model answers and every listing the run read
                    rec.mkdir()
                    for f in ("cassette.jsonl", "lookups.jsonl.gz", "lookups.jsonl", "events.jsonl", "shops.json"):
                        if (run / f).exists():
                            shutil.copy2(run / f, rec / f)
                    if not cas.exists():                      # a run with no model: the rule fallbacks answer
                        (rec / "cassette.jsonl").write_text("", encoding="utf-8")
                    d, _, _ = pipeline.run(text, Path(t) / "out", llm=ReplayLLM(rec / "cassette.jsonl"))
                    v = VF.verify_dir(Path(t) / "out")
                    keep = {"bom": [(b.ref, b.name, b.qty, round(b.unit_price, 2)) for b in d.bom],
                            "verification": v["table"], "requirements": [(r["id"], r["ok"]) for r in
                                                                         d.numbers.get("requirements", [])]}
                    digests.append(hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest())
            same = digests[0] == digests[1]
            ok = bool(v and v["verified"]) and same
            results.append({"run": str(run), "verified": bool(v and v["verified"]), "replays_identical": same,
                            "table": (v or {}).get("table")})
        else:
            v = VF.verify_dir(run)
            ok = v["verified"]
            results.append({"run": str(run), "verified": ok, "table": v["table"]})
        ok_all &= ok
    if a.json:
        print(json.dumps(results, indent=1))
    else:
        for r in results:
            print(f"{'PASS' if r['verified'] and r.get('replays_identical', True) else 'FAIL'}  {r['run']}"
                  + ("" if r.get("replays_identical", True) else "  (two replays differ)"))
            for name, row in (r.get("table") or {}).items():
                bad = [st for st, x in row.items() if x in ("fail", "warn")]
                if bad:
                    print(f"      {name}: " + ", ".join(f"{st} {row[st]}" for st in bad))
    return 0 if ok_all else 1


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):            # Windows consoles default to a code page without ×, ±, Ω
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="benchwright", description="Local engineering agent on AMD Lemonade")
    ap.add_argument("--version", action="version", version=f"benchwright {__version__}")
    ap.add_argument("-m", "--model", default=None,
                    help="a Lemonade model to play every text role instead of the profile's (BENCHWRIGHT_MODEL), "
                         "e.g. -m Qwen3.6-35B-A3B-GGUF; the profile still sets context, backend and the vision model")
    ap.add_argument("-p", "--profile", default=None,
                    help="profile in configs/ (gpu-8gb ... gpu-96gb, gpu-24gb-single, strix-halo-128gb), a .toml "
                         "path, or auto: the largest gpu-*gb profile that fits this GPU's memory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    dr = sub.add_parser("doctor")
    dr.add_argument("--fix", action="store_true", help="pull every model the profile needs that Lemonade lacks")
    dr.set_defaults(fn=cmd_doctor)
    sub.add_parser("profiles", help="the shipped profiles, which model plays each role, and the auto pick"
                   ).set_defaults(fn=cmd_profiles)
    r = sub.add_parser("router")
    r.add_argument("action", choices=["build", "install", "test"])
    r.add_argument("prompt", nargs="?", default="")
    r.add_argument("-o", "--out", default=str(REPO_ROOT / "routers"))
    r.add_argument("--kind", choices=["rules", "llm"], default="rules")
    r.add_argument("--image", action="store_true", help="pretend the request carries an image")
    r.add_argument("--local", action="store_true", help="evaluate here instead of asking Lemonade")
    r.set_defaults(fn=cmd_router)
    q = sub.add_parser("ask")
    q.add_argument("question")
    q.add_argument("--swap", action="store_true", help="explicit /load and /unload instead of the Router")
    q.add_argument("--json", action="store_true")
    q.set_defaults(fn=cmd_ask)
    c = sub.add_parser("check")
    c.add_argument("image")
    c.add_argument("--note", help="anything the drawing doesn't show, e.g. 'load is 150 N'")
    c.add_argument("--sf", type=float, default=2.0, help="required safety factor on yield")
    c.add_argument("--deflection-limit", default=None, help="e.g. '1 mm' (default L/100)")
    c.set_defaults(fn=cmd_check)
    g = sub.add_parser("design")
    g.add_argument("request", help='e.g. "a quadcopter that carries a 300 g camera for 20 minutes"')
    g.add_argument("-o", "--out", default="runs/latest")
    g.add_argument("--offline", action="store_true", help="no model: the rule fallbacks decide (CI, no GPU)")
    g.add_argument("--replay", metavar="CASSETTE", help="answer from a recorded run's cassette.jsonl")
    g.add_argument("--shops", default=None, metavar="LIST",
                   help="where to look for parts: shop (Shop's catalog across Shopify stores), amazon (read in a "
                        "browser; you clear any robot check, log in and buy). Default: shop,amazon")
    g.add_argument("--router", action="store_true", help="send every call through the Lemonade Router")
    g.add_argument("--quiet", action="store_true", help="hide the engcalc lines in the live view")
    g.add_argument("--json", action="store_true", help="print a JSON summary instead of the live view")
    g.add_argument("--profile", dest="profile", default=argparse.SUPPRESS,
                   help="same as -p before the command")
    g.add_argument("--npu", action="store_true", help="run the helper role on a Ryzen AI NPU (Windows)")
    g.add_argument("--evidence", action="store_true",
                   help="record the machine, peak RAM (pipeline and Lemonade) and every call's timing in <out>/evidence")
    g.set_defaults(fn=cmd_design)
    vf = sub.add_parser("verify", help="design verification for CI: every stage for every sub-assembly; exits 1 when "
                                        "a design does not pass")
    vf.add_argument("runs", nargs="+", help="run folders, packages, or examples/*/08_live_run recordings")
    vf.add_argument("--replay", action="store_true",
                    help="rebuild each design twice from its recording (model answers and every listing read) and "
                         "fail when the two differ or the rebuild does not verify")
    vf.add_argument("--json", action="store_true")
    vf.set_defaults(fn=cmd_verify)
    rp = sub.add_parser("replay")
    rp.add_argument("run", help="a run directory (or its events.jsonl)")
    rp.add_argument("--speed", type=float, default=4.0)
    rp.add_argument("--quiet", action="store_true")
    rp.set_defaults(fn=cmd_replay)
    rc = sub.add_parser("record")
    rc.add_argument("run", help="a run directory")
    rc.add_argument("-o", "--out", default="benchwright-demo.mp4")
    rc.add_argument("--speed", type=float, default=2.0)
    rc.add_argument("--title", default="")
    rc.add_argument("--note", default="", help="a line for the title card, e.g. the model and GPU")
    rc.set_defaults(fn=cmd_record)
    ins = sub.add_parser("install", help="put benchwright.Benchwright in Lemonade's model list for good: pulls the "
                                         "models, adds it to Lemonade and starts it at every log-in")
    ins.add_argument("--target", action="append",
                     choices=["lemonade", "claude", "opencode", "codex", "junie", "print"],
                     help="lemonade (the default), or a coding agent to add the MCP server to; repeat for several")
    ins.add_argument("--port", type=int, default=13306, help="where the background server listens")
    ins.add_argument("--no-pull", action="store_true", help="don't download the profile's models")
    ins.add_argument("--dry-run", action="store_true")
    ins.add_argument("--no-cad", action="store_true", help="don't install the 3D toolkit (CadQuery); designs need it")
    ins.add_argument("--command", default=None, help="the command that starts the server (default: this Python)")
    ins.set_defaults(fn=cmd_install)
    un = sub.add_parser("uninstall", help="take benchwright.Benchwright off Lemonade's list and stop starting it at "
                                          "log-in")
    un.add_argument("--port", type=int, default=13306)
    un.add_argument("--force", action="store_true", help="stop it even while it is working on a design")
    un.set_defaults(fn=cmd_uninstall)
    bn = sub.add_parser("bench", help="switch the MCP tools on or off for every agent (off: the server shows no tools)")
    bn.add_argument("state", nargs="?", choices=["on", "off", "status"], default="status")
    bn.set_defaults(fn=cmd_bench)
    m = sub.add_parser("mcp")
    m.add_argument("--http", action="store_true")
    m.add_argument("--host", default="127.0.0.1")
    m.add_argument("--port", type=int, default=8765)
    m.set_defaults(fn=cmd_mcp)
    sv = sub.add_parser("serve", help="Benchwright as a model in Lemonade: pick benchwright.Benchwright in Lemonade's "
                                      "chat and describe something to build")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=13306)
    sv.add_argument("--no-register", action="store_true", help="serve only; don't add the provider to Lemonade")
    sv.add_argument("--evidence", action="store_true", help="each design also records the machine, memory and timings")
    sv.add_argument("--log", default=None, help="write the console to this file (the log-in server uses "
                                               "~/.benchwright/serve.log)")
    sv.set_defaults(fn=cmd_serve)
    d = sub.add_parser("demo")
    d.add_argument("--mock", action="store_true")
    d.set_defaults(fn=cmd_demo)
    a = ap.parse_args(argv)
    if a.model:
        os.environ["BENCHWRIGHT_MODEL"] = a.model
    try:
        return a.fn(a)
    except LemonadeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        if not str(e).startswith("no profile"):
            raise
        print(f"error: {e}", file=sys.stderr)
        return 2
