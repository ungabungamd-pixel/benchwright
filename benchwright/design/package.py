"""The organized project folder and zip every run ends with: one numbered folder per kind of file, and an index.

    00_README.md          what was asked, what came out, which models made it, where everything is
    01_writeup/           project report (PDF), requirements trace, design record
    02_bom/               bill of materials (CSV), carts, distributor and service lists
    03_assembly/          the brick-style build book (PDF and HTML)
    04_3d/                STEP and STL for every part, the board's STEP, renders
    05_electronics/       fab files, schematics and board report (custom path), or what to buy (bought path)
    06_firmware/          flight controller parameters
    07_calculations/      every engcalc calculation in order, and every model call

The files are copies, so the folder can be zipped and sent on its own. Only the chosen variant goes in; the others
stay in the run folder.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import zipfile
from pathlib import Path

from .state import Design

FOLDERS = {
    "01_writeup": "project report, requirements trace and the design record",
    "02_bom": "bill of materials, carts and order lists",
    "03_assembly": "the step-by-step build book",
    "04_3d": "STEP and STL files for every part, and renders",
    "05_electronics": "circuit boards: fab files, schematics, board report",
    "06_firmware": "flight controller parameters",
    "07_calculations": "every calculation and every model call, in order",
}




def slug(text: str, n: int = 6) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())
    stop = {"a", "an", "the", "that", "with", "for", "up", "to", "of", "and", "under", "in", "on", "at", "dollars"}
    return "-".join([w for w in words if w not in stop][:n]) or "design"


def _cp(src, dst: Path) -> Path | None:
    if not src:
        return None
    src = Path(src)
    if not src.exists():
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)
    return dst


def _bom_csv(design: Design, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ref", "part", "qty", "unit_price_usd", "total_usd", "mass_g_each", "kind", "price_source",
                    "note"])
        for b in design.bom:
            src = b.source or ""
            if "typical" in src:
                src = "estimate: " + src + ", not searched"
            w.writerow([b.ref, b.name, b.qty, f"{b.unit_price:.2f}", f"{b.total:.2f}", round(b.mass_g, 2), b.kind,
                        src, b.note])
        w.writerow(["", "TOTAL", "", "", f"{design.cost():.2f}", round(design.mass_g(), 1), "", "", ""])


def _models(events: list[dict]) -> list[str]:
    seen = []
    for e in events:
        if e.get("kind") == "model" and e.get("model"):
            m = str(e["model"]).replace("replay of ", "").replace("-GGUF", "")
            if m not in seen and m != "replay" and not m.startswith("not answered"):
                seen.append(m)
    return seen
