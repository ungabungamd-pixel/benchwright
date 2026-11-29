"""Host paths and endpoints, all overridable by environment variables (the seam between the Windows PC and the
Linux box). Read-only references: local-harness, carrier-forge (never modified by this repo).

  FORGE_HOME        runtime data (jobs.db, projects/, outbox/, refs/)   PC: <repo>/var        box: /srv/forge
  LOCAL_HARNESS     read-only local-harness checkout (harness.core)      PC: ~/Documents/Claude/Projects/local-harness
  CARRIER_FORGE     read-only carrier-forge checkout                     PC: ~/Documents/Claude/Projects/carrier-forge
  FREECADCMD        freecadcmd executable                                PC: C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe
  OLLAMA_BASE       Ollama OpenAI-compatible base (no /v1)               http://127.0.0.1:11434
  FORGE_LLM_BASE    llama-swap base on the box (no /v1)                  http://127.0.0.1:8080
  HARNESS_RESULTS   where harness.core writes results; forced under FORGE_HOME so nothing lands in local-harness
"""
from __future__ import annotations

import importlib
import os
import shutil
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent
_PROJECTS = Path.home() / "Documents" / "Claude" / "Projects"


def _p(var: str, default: Path) -> Path:
    v = os.environ.get(var)
    return Path(v) if v else default


def forge_home() -> Path:
    return _p("FORGE_HOME", REPO_ROOT / "var")


def local_harness() -> Path:
    return _p("LOCAL_HARNESS", _PROJECTS / "local-harness")


def carrier_forge() -> Path:
    return _p("CARRIER_FORGE", _PROJECTS / "carrier-forge")


def freecadcmd() -> str | None:
    """Path to freecadcmd, or None if not found."""
    v = os.environ.get("FREECADCMD")
    if v:
        return v
    win = Path("C:/Program Files/FreeCAD 1.0/bin/freecadcmd.exe")
    if win.exists():
        return str(win)
    return shutil.which("freecadcmd")


def ollama_base() -> str:
    return os.environ.get("OLLAMA_BASE", "http://127.0.0.1:11434").rstrip("/")


def llm_base() -> str:
    return os.environ.get("FORGE_LLM_BASE", "http://127.0.0.1:8080").rstrip("/")


def import_harness_core() -> ModuleType:
    """Import local-harness `harness.core` READ-ONLY: its directory goes on sys.path, bytecode writing is disabled
    during the import (so no new __pycache__ files appear in local-harness), and HARNESS_RESULTS defaults to
    FORGE_HOME/harness_results because core.py reads it at import time (core.py L18)."""
    if "harness.core" in sys.modules:
        return sys.modules["harness.core"]
    os.environ.setdefault("HARNESS_RESULTS", str(forge_home() / "harness_results"))
    root = local_harness()
    if not (root / "harness" / "core.py").is_file():
        raise FileNotFoundError(f"local-harness not found at {root} (set LOCAL_HARNESS)")
    if str(root) not in sys.path:
        sys.path.append(str(root))       # appended: never shadows this repo's packages
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        return importlib.import_module("harness.core")
    finally:
        sys.dont_write_bytecode = old
