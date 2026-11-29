"""cadforge CLI: `cadforge build|check|coupon|rebuild|e1` (HARNESS_DESIGN §3.0 layout, §3.3.3 Independence, §6.1 P2).

  check <file>     audit a STEP/FCStd/BREP/STL/3MF read-only; prints the findings report (exit 0 clean on the
                   evaluated rules, 1 not clean, 2 error). --json prints the CheckReport.
  build <dir>      run the pipeline on a project dir (all stages not done yet), a node dir (its parts' builder loops
                   + that node's integrator) or a part dir (one builder loop). --llm ollama|mock.
  rebuild <dir>    re-verify a project from its files WITHOUT an LLM: every part's body.py is re-run (skipped when
                   its accepted content hash still matches - the cache), then every node is assembled and checked.
  e1 <dir>         seed the E1 standoff stack (HARNESS_DESIGN §7.3) under <dir> and run it from S3.
  coupon           calibration coupon 3MF (cadforge.coupon, build step P1).
Exit codes for build/e1: 0 clean, 1 needs_owner or failed, 3 paused_backend (model server down; resumable)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _llm(args: argparse.Namespace):
    if args.llm == "mock":
        from cadforge.loop.e1 import mock_policy
        from cadforge.loop.llm import PolicyLLM
        return PolicyLLM(mock_policy())
    if args.llm == "ollama":
        from cadforge.loop.llm import OllamaClient
        return OllamaClient(args.base)
    from cadforge.loop.llm import LemonadeClient
    return LemonadeClient(args.base)


def _params(args: argparse.Namespace) -> dict:
    from cadforge.loop.pipeline import default_models
    p: dict = {"engine": args.engine}
    if getattr(args, "model", None):
        m = default_models()
        p["models"] = {**m, "cad_planner": args.model, "cad_builder": args.model, "cad_integrator": args.model}
    if getattr(args, "request", None):
        p["request"] = args.request
    if getattr(args, "force", False):
        p["force"] = True
    if getattr(args, "no_report_llm", False):
        p["report_llm"] = False
    return p


def _print_result(res: dict) -> int:
    print(json.dumps(res, indent=1, default=str))
    st = res.get("status")
    return 0 if st in ("clean", "clean-no-fcstd") else (3 if st == "paused_backend" else 1)


def cmd_build(args: argparse.Namespace) -> int:
    """Build + verify one node or part sub-project on its own, e.g. `cadforge build projects/pawbot/nodes/shell`."""
    from forge_interfaces.layout import ProjectLayout

    from cadforge.loop import pipeline
    from cadforge.loop.integrator import run_integrator
    path = Path(args.path).resolve()
    llm = _llm(args)
    if (path / "nodes").is_dir() or (path / "project.yaml").is_file() or getattr(args, "request", None):
        return _print_result(pipeline.run_pipeline(ProjectLayout(path), llm, _params(args)))
    if path.parent.name in ("nodes", "parts"):
        layout = ProjectLayout(path.parent.parent)
        ctx = pipeline.make_ctx(layout, llm, _params(args))
        if path.parent.name == "parts":
            rec = pipeline.build_part(ctx, path.name)
            return _print_result({"status": rec.get("status"), "part": path.name, "record": rec})
        from cadforge.loop import project as prj
        spec = prj.load_node(layout, path.name)
        parts = {p: pipeline.build_part(ctx, p).get("status") for p in spec.parts}
        out = run_integrator(layout, path.name, llm, ctx.cfg.models["cad_integrator"], ctx.cfg.integrator_rounds,
                             engine=ctx.asm_engine, rebuild=pipeline.make_rebuild(ctx), turn_policy=ctx.policy())
        status = "clean" if out.status.value == "frozen" and out.complete else "needs_owner"
        return _print_result({"status": status, "node": path.name, "parts": parts, "node_status": out.status.value,
                              "options": out.options, "summary": out.summary})
    print(f"cadforge build: {path} is not a project, node or part directory", file=sys.stderr)
    return 2


def cmd_check(args: argparse.Namespace) -> int:
    """Audit an existing STEP/FCStd/STL/3MF read-only: DFM for its process + interference/clearance (§3.3.10)."""
    from forge_interfaces.cad import Process

    from cadforge.loop.checkfile import check_file, format_report
    path = Path(args.path)
    if not path.is_file():
        print(f"cadforge check: no such file {path}", file=sys.stderr)
        return 2
    pf = [tuple(x.split(",", 1)) for x in (args.press_fit or []) if "," in x]
    try:
        rep = check_file(path, Process(args.process), pf, engine=args.engine)
    except Exception as e:   # noqa: BLE001 - a file the tool cannot read is an error, never a pass
        print(f"cadforge check: cannot check {path}: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(rep.model_dump_json(indent=1) if args.json else format_report(rep))
    return 0 if rep.is_clean else 1


def cmd_coupon(args: argparse.Namespace) -> int:
    """Generate the calibration coupon 3MF (CAD_RULES §2)."""
    from cadforge.coupon import make_coupon
    print(make_coupon(args.filament, Path(args.out)))
    return 0


def cmd_rebuild(args: argparse.Namespace) -> int:
    """Rebuild a project from its files, re-using cached part builds (§3.3.2 Caching). No LLM.

    A part is cached only if its accepted record still verifies against the files (contract + params, content hash,
    clean report, parts/<p>/part.brep = the accepted solid) and the engine is the same. Every rebuilt prototype's
    solid is mirrored to its instances; an instance is OK only when its prototype is."""
    from forge_interfaces.layout import ProjectLayout

    from cadforge.loop import acceptance
    from cadforge.loop import pipeline
    from cadforge.loop import project as prj
    from cadforge.loop.engines import content_hash, select_engines
    layout = ProjectLayout(Path(args.path).resolve())
    pe, ae = select_engines(args.engine)
    parts: dict[str, str] = {}
    ok_parts: set[str] = set()
    instances: dict[str, str] = {}
    for p in pipeline.all_parts(layout):
        c = prj.load_contract(layout, p)
        if c.meta.get("instance_of"):
            instances[p] = c.meta["instance_of"]
            continue
        if not layout.body(p).is_file():
            parts[p] = "no body.py"
            continue
        code = layout.body(p).read_text(encoding="utf-8")
        params, _ = prj.resolve_params(layout, p, c)
        rec, why = acceptance.verify(layout, p)
        h = content_hash(c, params, code)
        if rec and rec.get("content_hash") == h and rec.get("engine") == pe.name:
            parts[p] = f"cached (build {rec['build']})"
            ok_parts.add(p)
            acceptance.sync_instances(layout, p)
            continue
        acceptance.retire(layout, p)
        n = pipeline.next_history_index(layout, p) + 1
        rep = pe.build(layout, p, code, n)
        if rep.is_clean:
            acceptance.accept_build(layout, p, rep, pe.name, pe.complete, "cadforge rebuild")
            ok_parts.add(p)
            parts[p] = "accepted"
        else:
            acceptance.sync_instances(layout, p)
            parts[p] = f"not clean ({len(rep.errors)} ERROR, {len(rep.check_fail)} CF)"
    for p, proto in instances.items():
        acceptance.sync_instances(layout, proto)
        parts[p] = f"instance of {proto}: " + ("ok" if proto in ok_parts else f"prototype {parts.get(proto, 'missing')}")
        if proto in ok_parts:
            ok_parts.add(p)
    nodes = {}
    for n in prj.post_order(layout):            # children first: a clean child is re-frozen before its parent loads it
        r = ae.assemble(layout, n)
        nodes[n] = {"clean_on_engine": r.is_clean, "errors": len(r.errors), "check_fail": r.check_fail[:3],
                    "engine": ae.name, "complete": ae.complete}
        if prj.parent_of(layout, n) is not None:
            fresh = False
            if r.is_clean and ae.complete and set(prj.load_node(layout, n).parts) <= ok_parts and \
                    hasattr(ae, "freeze"):
                try:
                    fresh = bool(ae.freeze(layout, n, r).get("core"))
                except Exception as e:   # noqa: BLE001 - a child that cannot be frozen is not clean
                    nodes[n]["freeze_error"] = f"{type(e).__name__}: {e}"[:300]
            nodes[n]["frozen_now"] = fresh       # False: the parent may have judged a stale frozen copy
    ok = all(v["clean_on_engine"] and v.get("frozen_now", True) for v in nodes.values()) and set(parts) <= ok_parts
    status = "clean" if ok and pe.complete and ae.complete else "needs_owner"
    return _print_result({"status": status, "parts": parts, "nodes": nodes,
                          "note": None if pe.complete else "plumbing subset: never reported clean"})


def cmd_e1(args: argparse.Namespace) -> int:
    from forge_interfaces.layout import ProjectLayout

    from cadforge.loop import pipeline
    from cadforge.loop.e1 import seed_e1
    root = Path(args.path).resolve() / f"e1_{args.variant}"
    layout = ProjectLayout(root)
    if not (root / "pipeline" / "state.json").is_file():
        seed_e1(layout, args.variant)
    return _print_result(pipeline.run_pipeline(layout, _llm(args), _params(args)))


def _llm_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--llm", choices=["lemonade", "ollama", "mock"], default="lemonade")
    p.add_argument("--base", default=None, help="Lemonade base URL (default LEMONADE_BASE or http://localhost:13305); Ollama base with --llm ollama")
    p.add_argument("--model", default=None, help="model id for every CAD role (planner, builder, integrator)")
    p.add_argument("--engine", choices=["auto", "core", "hybrid", "plumbing"], default="auto")
    p.add_argument("--force", action="store_true", help="re-run a job that already reached a terminal state")
    p.add_argument("--no-report-llm", action="store_true", help="deterministic S8 report (no LLM prose)")


def make_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cadforge", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build + verify a project / node / part directory")
    b.add_argument("path")
    b.add_argument("--request", default=None, help="owner request text for S0 when there is no brief.json")
    _llm_args(b)
    b.set_defaults(func=cmd_build)
    c = sub.add_parser("check", help="audit a STEP/FCStd/STL/3MF file")
    c.add_argument("path")
    c.add_argument("--process", choices=["fdm", "cnc", "sheet"], default="fdm")
    c.add_argument("--json", action="store_true", help="print the CheckReport as JSON")
    c.add_argument("--press-fit", action="append", metavar="A,B",
                   help="declare the solid pair A,B an intended press fit (overlap -> WARN, not ERROR)")
    c.add_argument("--engine", choices=["auto", "core", "builtin"], default="auto")
    c.set_defaults(func=cmd_check)
    k = sub.add_parser("coupon", help="calibration coupon 3MF")
    k.add_argument("--filament", default="PETG")
    k.add_argument("--out", default="coupon.3mf")
    k.set_defaults(func=cmd_coupon)
    r = sub.add_parser("rebuild", help="re-verify a project from its files (cached parts reused, no LLM)")
    r.add_argument("path")
    r.add_argument("--engine", choices=["auto", "core", "hybrid", "plumbing"], default="auto")
    r.set_defaults(func=cmd_rebuild)
    e = sub.add_parser("e1", help="seed + run the E1 standoff stack (plumbing gate)")
    e.add_argument("path", help="directory that will hold e1_<variant>/")
    e.add_argument("--variant", choices=["good", "neg"], default="good")
    _llm_args(e)
    e.set_defaults(func=cmd_e1)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    return int(args.func(args) or 0)
