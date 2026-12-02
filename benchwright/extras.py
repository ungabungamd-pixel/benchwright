"""The parts of a design that need more than the core install: the 3D toolkit (CadQuery and the libraries the
models, renders and build book are made with). `benchwright install` puts them in the Python that runs Benchwright,
from the pins in Benchwright's own package metadata (the `cad` extra in pyproject.toml), so there is one list."""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

# what a design imports from the cad extra; any one missing means the extra is not installed
CAD_IMPORTS = ["cadquery", "OCP", "trimesh", "matplotlib", "manifold3d", "shapely", "scipy", "yaml", "pydantic"]


def requirements(extra: str) -> list[str]:
    """The requirement lines of one extra ("cadquery==2.8.0"), as Benchwright's installed metadata states them, or,
    when Benchwright runs from a source folder, as the pyproject.toml beside it states them."""
    try:
        reqs = metadata.requires("benchwright") or []
    except metadata.PackageNotFoundError:
        reqs = []
    out = []
    for r in reqs:
        spec, _, marker = r.partition(";")
        if re.search(r"""extra\s*==\s*["']""" + re.escape(extra) + r"""["']""", marker):
            out.append(spec.strip())
    return out or _from_pyproject(extra)


def _from_pyproject(extra: str) -> list[str]:
    import tomllib
    p = Path(__file__).resolve().parent.parent / "pyproject.toml"
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return []
    if data.get("project", {}).get("name") != "benchwright":
        return []
    return list(data["project"].get("optional-dependencies", {}).get(extra, []))


def missing(modules: list[str] = CAD_IMPORTS) -> list[str]:
    return [m for m in modules if importlib.util.find_spec(m) is None]


def cad_works(timeout: float = 300) -> bool:
    """CadQuery imports in a fresh interpreter (its geometry kernel loads native libraries, which only an import
    proves). -P keeps the current folder off the import path, so a file there cannot stand in for a package."""
    try:
        return subprocess.run([sys.executable, "-P", "-c", "import cadquery"], capture_output=True,
                              timeout=timeout).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def install(extra: str, run=None) -> tuple[bool, str]:
    """pip-installs one extra's requirements into this Python. Returns (ok, the end of pip's output)."""
    reqs = requirements(extra)
    if not reqs:
        return False, f"Benchwright's package metadata lists no '{extra}' extra"
    r = (run or subprocess.run)([sys.executable, "-P", "-m", "pip", "install", *reqs], capture_output=True, text=True)
    return r.returncode == 0, ((r.stderr or "") + (r.stdout or "")).strip()[-800:]
