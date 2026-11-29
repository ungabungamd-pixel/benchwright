"""Command line: python -m engcalc <command> ...

  search <words...> [--domain D] [--limit N]       find calculators
  describe <id>                                    full specification of a calculator
  run <id> --input name=value [--input ...] [name=value ...] [--out name=unit] [--lenient]
  convert <value-with-unit> <to-unit>              e.g. convert "3.5 kN" lbf
  tables [--domain D] | table <id> [--where k=v] [--at VALUE] [--column C]
  constants [name] | domains | units [unit]
  schema [--id ID | --domain D | --tool]           JSON schema export (function calling)
  call '<json>' | call -                           the single-tool API (JSON in, JSON out)
  tool calc_search|calc_run '<json>' | tool --schemas   the two-tool harness API (engcalc/tool.py)
  test [--domain D] [--verbose] [--unittest]       run golden tests + table checks (+ repo unit tests)

Add --json to most commands for machine-readable output. Output is ASCII only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from .units import fmt_number


def _out(text: str) -> None:
    sys.stdout.write(text.encode("ascii", "backslashreplace").decode("ascii") + "\n")


def _dump(obj: Any) -> None:
    _out(json.dumps(obj, indent=2, ensure_ascii=True, default=str))


def _kv(items: list[str] | None, what: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"error: {what} must look like name=value, got {it!r}")
        k, v = it.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _print_error(res: dict) -> int:
    e = res.get("error", {})
    _out(f"ERROR ({e.get('type', '?')}): {e.get('message', '')}")
    if e.get("fix"):
        _out(f"  fix: {e['fix']}")
    if res.get("expected_inputs"):
        _out("  expected inputs:")
        for i in res["expected_inputs"]:
            _out(f"    {i['name']}" + (f" [{i['unit']}]" if i.get("unit") else "")
                 + ("" if i.get("required") else f" (default {i.get('default')})")
                 + (f"  e.g. {i['example']}" if i.get("example") else ""))
    return 2


def _print_run(res: dict) -> None:
    _out(f"{res['id']} - {res['title']}")
    w = max(len(k) for k in res["outputs"]) if res["outputs"] else 1
    for k, o in res["outputs"].items():
        _out(f"  {k.ljust(w)} = {o['text']:<22} {o.get('description', '')}")
    def show(v: Any) -> str:
        if isinstance(v, float):
            return fmt_number(v, 8)
        if isinstance(v, list):
            return "[" + ", ".join(show(x) for x in v) + "]"
        return repr(v)
    _out("inputs: " + ", ".join(f"{k}={show(v['value'])}" + (f" {v['unit']}" if 'unit' in v else "")
                                + (" (default)" if v.get("default_used") else "")
                                + (" (omitted)" if v.get("omitted") else "") for k, v in res["inputs"].items()))
    _out("formula:")
    for f in res["formula"]:
        _out(f"  {f}")
    _out("assumptions:")
    for a in res["assumptions"]:
        _out(f"  - {a}")
    _out("citations:")
    for i, c in enumerate(res["citations"], 1):
        _out(f"  [{i}] {c}")
    for t in res.get("tables_used", []):
        _out(f"  table {t['table']} {t.get('where', {})} ({t['method']}): " + "; ".join(t["citations"]))
    _out(f"confidence: {res['confidence']}" + (f"   accuracy: {res['accuracy']}" if res.get("accuracy") else ""))
    for x in res.get("warnings", []):
        _out(f"WARNING: {x}")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m engcalc", description="Cited engineering calculators (stdlib only).")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("search", help="find calculators")
    s.add_argument("query", nargs="+")
    s.add_argument("--domain")
    s.add_argument("--limit", type=int, default=8)
    s.add_argument("--all", action="store_true", help="include UNVERIFIED calculators")
    s.add_argument("--json", action="store_true")
    d = sub.add_parser("describe", help="show a calculator's full specification")
    d.add_argument("id")
    d.add_argument("--json", action="store_true")
    r = sub.add_parser("run", help="run a calculator")
    r.add_argument("id")
    r.add_argument("pairs", nargs="*", help="name=value pairs (same as --input)")
    r.add_argument("--input", "-i", action="append", help="name=value, value with unit, e.g. thickness='12 mm'")
    r.add_argument("--out", "-o", action="append", help="output=unit, e.g. width=mil")
    r.add_argument("--lenient", action="store_true", help="take bare numbers in the declared unit (with a warning)")
    r.add_argument("--json", action="store_true")
    c = sub.add_parser("convert", help="convert a quantity")
    c.add_argument("value")
    c.add_argument("to")
    c.add_argument("--json", action="store_true")
    t = sub.add_parser("tables", help="list tables")
    t.add_argument("--domain")
    t.add_argument("--json", action="store_true")
    tb = sub.add_parser("table", help="show / look up a table")
    tb.add_argument("id")
    tb.add_argument("--where", "-w", action="append", help="key=value")
    tb.add_argument("--at", help="axis value to interpolate at, e.g. '350 K'")
    tb.add_argument("--column", "-c", action="append")
    tb.add_argument("--json", action="store_true")
    k = sub.add_parser("constants", help="physical constants")
    k.add_argument("name", nargs="?")
    k.add_argument("--json", action="store_true")
    dm = sub.add_parser("domains", help="list domains")
    dm.add_argument("--json", action="store_true")
    u = sub.add_parser("units", help="check a unit or list units")
    u.add_argument("unit", nargs="?")
    u.add_argument("--json", action="store_true")
    sc = sub.add_parser("schema", help="JSON schema export")
    sc.add_argument("--id")
    sc.add_argument("--domain")
    sc.add_argument("--tool", action="store_true", help="the single engcalc tool definition")
    sc.add_argument("--all", action="store_true", help="include UNVERIFIED calculators")
    cl = sub.add_parser("call", help="single-tool API: JSON request in, JSON response out ('-' = stdin)")
    cl.add_argument("request")
    tl = sub.add_parser("tool", help="two-tool harness API: calc_search / calc_run (JSON in, JSON out)")
    tl.add_argument("name", nargs="?", help="calc_search or calc_run")
    tl.add_argument("arguments", nargs="?", default=None, help="JSON arguments ('-' = read stdin)")
    tl.add_argument("--schemas", action="store_true", help="print the two tool definitions")
    te = sub.add_parser("test", help="golden tests + table checks")
    te.add_argument("--domain")
    te.add_argument("--verbose", "-v", action="store_true")
    te.add_argument("--unittest", action="store_true", help="also run the repository's unittest suite")
    return p


def main(argv: list[str] | None = None) -> int:
    from .api import handle, tool_schema
    from .registry import Registry, default_registry

    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "run":
        # bare name=value pairs anywhere after the id are inputs (older argparse cannot intermix them)
        fixed, prev = argv[:2], argv[1] if len(argv) > 1 else ""
        for tok in argv[2:]:
            if "=" in tok and not tok.startswith("-") and prev not in ("--input", "-i", "--out", "-o"):
                fixed += ["--input", tok]
            else:
                fixed.append(tok)
            prev = tok
        argv = fixed
    args = _parser().parse_args(argv)
    if not args.cmd:
        _parser().print_help()
        return 1
    if args.cmd == "test":
        return _test(args)
    if args.cmd == "tool":
        from ..tool import dispatch, tool_schemas
        if args.schemas or not args.name:
            _dump(tool_schemas())
            return 0
        text = sys.stdin.read() if args.arguments == "-" else args.arguments
        res = dispatch(args.name, text)
        _dump(res)
        return 0 if res.get("ok") else 2
    if args.cmd == "call":
        text = sys.stdin.read() if args.request == "-" else args.request
        res = handle(text)
        _dump(res)
        return 0 if res.get("ok") else 2
    if args.cmd == "schema":
        if args.tool:
            _dump(tool_schema())
            return 0
        reg = default_registry()
        if args.id:
            _dump(reg.get(args.id).json_schema(reg))
            return 0
        _dump(reg.export_schemas(include_unverified=args.all, domain=args.domain))
        return 0

    req: dict[str, Any]
    if args.cmd == "search":
        req = {"action": "search", "query": " ".join(args.query), "domain": args.domain, "limit": args.limit,
               "include_unverified": args.all}
    elif args.cmd == "describe":
        req = {"action": "describe", "id": args.id}
    elif args.cmd == "run":
        inputs = _kv(args.pairs, "input")
        inputs.update(_kv(args.input, "--input"))
        req = {"action": "run", "id": args.id, "inputs": inputs, "output_units": _kv(args.out, "--out"),
               "policy": "declared" if args.lenient else "strict"}
    elif args.cmd == "convert":
        req = {"action": "convert", "value": args.value, "to": args.to}
    elif args.cmd == "tables":
        req = {"action": "tables", "domain": args.domain}
    elif args.cmd == "table":
        req = {"action": "table", "id": args.id, "where": _kv(args.where, "--where"), "at": args.at,
               "columns": args.column}
    elif args.cmd == "constants":
        req = {"action": "constants", "name": args.name}
    elif args.cmd == "domains":
        req = {"action": "domains"}
    else:
        req = {"action": "units", "unit": args.unit}
    res = handle(req)
    if getattr(args, "json", False):
        _dump(res)
        return 0 if res.get("ok") else 2
    if not res.get("ok"):
        return _print_error(res)
    _ = Registry
    if args.cmd == "run":
        _print_run(res)
    elif args.cmd == "search":
        _out(f"match: {res['match']}" + (f"  ({res['note']})" if res.get("note") else ""))
        for h in res["results"]:
            _out(f"  {h['id']:<45} {h['title']}")
            _out(f"      inputs: {h['inputs']}")
    elif args.cmd == "convert":
        _out(f"{res['given']} = {res['text']}")
        for w in res.get("warnings", []):
            _out(f"WARNING: {w}")
        for c in res["citations"]:
            _out(f"  {c['unit']}: {c['source']}, {c['locator']}")
    elif args.cmd == "domains":
        for d in res["domains"]:
            _out(f"  {d['domain']:<20} {d['calculators']:>4} calculators {d['tables']:>3} tables  {d['title']}")
        for k, v in res.get("load_errors", {}).items():
            _out(f"LOAD ERROR [{k}]: {v}")
    elif args.cmd == "tables":
        for tt in res["tables"]:
            _out(f"  {tt['id']:<40} {tt['rows']:>4} rows  {tt['title']}")
    else:
        _dump({k: v for k, v in res.items() if k not in ("ok", "action")})
    return 0


def _test(args: argparse.Namespace) -> int:
    from .registry import Registry
    from .testing import check_registry
    reg = Registry()
    try:
        reg.load_all(strict=True)
    except Exception as e:  # report contract problems clearly instead of a traceback
        _out(f"LOAD FAILED: {type(e).__name__}: {e}")
        return 1
    rep = check_registry(reg, args.domain)
    _out(rep.text(verbose=args.verbose))
    code = 0 if rep.ok else 1
    if args.unittest:
        import unittest
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        tests = os.path.join(root, "tests")
        if not os.path.isdir(tests):
            _out(f"no tests directory at {tests}")
            return 1
        suite = unittest.defaultTestLoader.discover(start_dir=tests, top_level_dir=root)
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(suite)
        if not result.wasSuccessful():
            code = 1
    return code
