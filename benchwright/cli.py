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
    install                    add the Benchwright MCP server to the coding agents `lemonade launch` starts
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
    names = c.model_names()
    bad = 0
    pulls = {r.model: r for r in prof.roles.values() if r.pull}
    for m in prof.distinct_models():
        ok = m in names
        if not ok and getattr(a, "fix", False):
            r = pulls.get(m)
            print(f"pull  {m} ...", flush=True)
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
    r = prof.router_name in names
    print(f"{'ok  ' if r else 'MISS'}  router {prof.router_name}" + ("" if r else "   -> benchwright router install"))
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


def ask_build_or_buy() -> tuple[str | None, str | None]:
    """Asked once before a design starts, when someone is at the terminal. Enter keeps the cheapest path."""
    def ask(q, opts):
        try:
            ans = input(f"{q} [{'/'.join(opts)}, Enter = auto]: ").strip().lower()
        except EOFError:
            return None
        return ans if ans in opts else None
    ele = ask("Electronics: design a custom PCB, or buy off-the-shelf boards?", ["custom", "buy"])
    mech = ask("Mechanical parts: print them yourself, or send the files to a print or machining service?",
               ["print", "service"])
    return ele, mech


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
        if a.profile == "auto":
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
    ele, mech = a.electronics, a.mechanical
    from .design.general.spec import is_drone
    if (ele is None and mech is None and not a.json and not a.replay and sys.stdin.isatty() and sys.stdout.isatty()
            and is_drone(a.request)):
        ele, mech = ask_build_or_buy()
    ev = None
    if getattr(a, "evidence", False):
        from .evidence import Evidence
        ev = Evidence(out, prof if not (a.replay or a.offline) else a.profile,
                      getattr(llm, "client", None), a.request).start()
    live = None if a.json else Live(calcs=not a.quiet)
    design, ledger, _ = pipeline.run(a.request, out, llm=llm, sink=live, optimise=not a.no_optimise,
                                     manual=not a.no_manual, allow=a.allow or None, carts=a.carts,
                                     electronics=ele, mechanical=mech, lookup=getattr(a, "lookup", False))
    if design.variant == "general":
        blocked = [r for r in design.numbers.get("requirements", []) if not r["ok"] and "gap" not in r]
    else:
        from .design import requirements as RQ
        blocked = RQ.unmet(design)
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
    return 0 if not design.failed else 2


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
    from .install import install
    return install(a.target, dry_run=a.dry_run, command=a.command)


def cmd_mcp(a) -> int:
    from .mcp_server import main
    main(http=a.http, host=a.host, port=a.port)
    return 0


def cmd_serve(a) -> int:
    from .serve import serve
    return serve(a.profile, host=a.host, port=a.port, do_register=not a.no_register, evidence=a.evidence)


def cmd_demo(a) -> int:
    sys.path.insert(0, str(REPO_ROOT / "demo"))
    import run_demo  # type: ignore
    return run_demo.main(["--mock"] if a.mock else [])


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
    g.add_argument("--lookup", action="store_true",
                   help="general path: look up at shops any part the catalog lacks (one search per part the design "
                        "will buy; on by default when a model runs live)")
    g.add_argument("--router", action="store_true", help="send every call through the Lemonade Router")
    g.add_argument("--no-optimise", action="store_true")
    g.add_argument("--no-manual", action="store_true")
    g.add_argument("--quiet", action="store_true", help="hide the engcalc lines in the live view")
    g.add_argument("--json", action="store_true", help="print a JSON summary instead of the live view")
    g.add_argument("--allow", action="append", metavar="REQ-ID",
                   help="let one stated requirement go (e.g. REQ-BUDGET, or SCOPE for unrequested parts); "
                        "the report says you did. Without it, a run that can't meet everything stops (exit 4)")
    g.add_argument("--profile", dest="profile", default=argparse.SUPPRESS,
                   help="same as -p before the command")
    g.add_argument("--npu", action="store_true", help="run the helper role on a Ryzen AI NPU (Windows)")
    g.add_argument("--evidence", action="store_true",
                   help="record the machine, peak RAM (pipeline and Lemonade) and every call's timing in <out>/evidence")
    g.add_argument("--electronics", choices=["auto", "custom", "buy"], default=None,
                   help="custom: Benchwright designs the power board; buy: off-the-shelf boards only; auto (default): "
                        "the cheapest that meets the request")
    g.add_argument("--mechanical", choices=["auto", "print", "service", "buy"], default=None,
                   help="print the parts yourself, send them to a service, or buy a frame where one fits "
                        "(auto: cheapest)")
    g.add_argument("--carts", nargs="?", const=True, default=False, metavar="DIR",
                   help="build one checked cart per shop (needs the web; never signs in or buys); with DIR, use "
                        "carts already fetched and tested by `benchwright carts fetch` elsewhere")
    g.set_defaults(fn=cmd_design)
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
    ins = sub.add_parser("install")
    ins.add_argument("--target", action="append", choices=["claude", "opencode", "codex", "junie", "print"],
                     help="which agent configs to write (default: every one found)")
    ins.add_argument("--dry-run", action="store_true")
    ins.add_argument("--command", default=None, help="the command that starts the server (default: this Python)")
    ins.set_defaults(fn=cmd_install)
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
    sv.set_defaults(fn=cmd_serve)
    d = sub.add_parser("demo")
    d.add_argument("--mock", action="store_true")
    d.set_defaults(fn=cmd_demo)
    lk = sub.add_parser("lookup", help="check board parts at JLCPCB and price bought parts at hobby shops")
    lk.add_argument("rest", nargs=argparse.REMAINDER, help="fetch [--design D] [-o OUT] | apply LOOKUP.json")
    lk.set_defaults(fn=lambda a: __import__("benchwright.design.lookup", fromlist=["main"]).main(a.rest))
    ct = sub.add_parser("carts", help="one cart per shop for a finished run, links checked when online (never buys)")
    ct.add_argument("rest", nargs=argparse.REMAINDER, help="fetch --design D [-o OUT] [--offline] | show CARTS.json")
    ct.set_defaults(fn=lambda a: __import__("benchwright.design.carts", fromlist=["main"]).main(a.rest))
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
