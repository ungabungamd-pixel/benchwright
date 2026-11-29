"""Audit mode / `cadforge check` / forge cad_check_file (HARNESS_DESIGN §3.3.10, §6.1 P2): import STEP/FCStd, map
FreeCAD joints to mates, allow contacts, overlap > 1e-3 mm3 is an ERROR unless the owner answers 'press fit';
DFM for the stated process; STL/3MF get DFM only. Read-only on the input file."""
from __future__ import annotations

from pathlib import Path

from forge_interfaces.cad import Process
from forge_interfaces.findings import CheckReport


def check_file(path: Path, process: Process = Process.fdm) -> CheckReport:
    raise NotImplementedError("P2")
