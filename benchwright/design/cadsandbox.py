"""Runs CadQuery code that a model wrote, in a separate process, with only cadquery and math.

The harness never trusts model code: it is parsed first (no imports beyond cadquery and math, no file, process or
attribute tricks), then run in a child Python with a time limit and a memory cap, and the child only hands back a
STEP file. The parent reads the STEP and checks the geometry itself.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ALLOWED_IMPORTS = {"cadquery", "math"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "getattr", "setattr",
                "delattr", "input", "breakpoint", "help", "exit", "quit", "memoryview", "type", "object", "super",
                "os", "sys", "subprocess", "socket", "shutil", "pathlib", "importlib", "builtins"}
TIMEOUT_S = 40

RUNNER = r'''
import json, math, sys
try:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (3 * 2**30, 3 * 2**30))
    resource.setrlimit(resource.RLIMIT_CPU, (35, 35))
except Exception:
    pass
import cadquery as cq
src, args, fn, out = sys.argv[1], json.loads(sys.argv[2]), sys.argv[3], sys.argv[4]
code = open(src, encoding="utf-8").read()
SAFE = {k: __builtins__[k] if isinstance(__builtins__, dict) else getattr(__builtins__, k) for k in (
    "abs", "min", "max", "range", "len", "float", "int", "round", "list", "tuple", "dict", "zip", "enumerate", "sum",
    "sorted", "reversed", "bool", "isinstance", "ValueError", "map", "filter", "any", "all", "print")}
def _imp(name, *a, **k):
    if name in ("cadquery", "math"):
        return cq if name == "cadquery" else math
    raise ImportError(name)
SAFE["__import__"] = _imp
g = {"__builtins__": SAFE, "cq": cq, "math": math}
exec(compile(code, "<model>", "exec"), g)
res = g[fn](**args)
shape = res.val() if hasattr(res, "val") else res
if hasattr(res, "vals") and len(res.vals()) > 1:
    shape = cq.Compound.makeCompound([v for v in res.vals() if hasattr(v, "Volume")])
cq.exporters.export(cq.Workplane().add(shape), out)
print("ok")
'''


def problems(src: str, fn: str) -> list[str]:
    """Why this source may not run, or [] when it passes."""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [f"does not parse: {e.msg} (line {e.lineno})"]
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else \
                [(node.module or "").split(".")[0]]
            bad = [n for n in names if n not in ALLOWED_IMPORTS]
            if bad:
                out.append(f"imports {', '.join(bad)} (only cadquery and math)")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            out.append(f"uses {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            out.append(f"touches .{node.attr}")
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await)):
            out.append(f"uses {type(node).__name__.lower()}")
    if not any(isinstance(n, ast.FunctionDef) and n.name == fn for n in tree.body):
        out.append(f"defines no {fn}()")
    return sorted(set(out))


def run(src: str, fn: str, args: dict, workdir: Path) -> tuple[Path | None, str]:
    """(STEP path or None, error text). Only call after problems() came back empty."""
    workdir.mkdir(parents=True, exist_ok=True)
    srcf = workdir / "model_code.py"
    srcf.write_text(src, encoding="utf-8")
    out = workdir / "model_part.step"
    if out.exists():
        out.unlink()
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LD_LIBRARY_PATH")}
    with tempfile.TemporaryDirectory() as tmp:
        # some CadQuery imports look up a home directory; give the child the empty temp folder, not the user's home
        env.update({"HOME": tmp, "USERPROFILE": tmp})
        try:
            r = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(srcf), json.dumps(args), fn, str(out)],
                               capture_output=True, text=True, timeout=TIMEOUT_S, cwd=tmp, env=env)
        except subprocess.TimeoutExpired:
            return None, f"ran past {TIMEOUT_S} s"
    if r.returncode != 0 or not out.exists():
        err = (r.stderr or r.stdout or "").strip().splitlines()
        return None, (err[-1] if err else f"exit {r.returncode}")[:300]
    return out, ""
