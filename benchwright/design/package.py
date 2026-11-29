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


ELE = {"custom": "Benchwright-designed power board", "buy": "bought 5 V supply, no custom board"}
MEC = {"print": "you print them", "service": "sent to a print or machining service", "buy": "bought frame"}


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


def organize(design: Design, events: list[dict], out: Path, name: str | None = None) -> dict:
    """Write out/<name>/ with the numbered folders and out/<name>.zip. Returns the two paths."""
    out = Path(out)
    name = name or f"benchwright_{slug(design.spec.request)}"
    root = out / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    F = design.files
    # the base is built in out/base; the other variants in out/<variant>/<material>
    var = next((v for v in (Path(F["firmware"]).parent.parent if F.get("firmware") else None,
                            out / design.variant / design.spec.frame_material, out / design.variant, out / "base")
                if v is not None and v.exists()), out / "base")

    w = root / "01_writeup"
    _cp(out / "project_report.pdf", w / "project_report.pdf")
    _cp(out / "requirements_not_met.md", w / "requirements_not_met.md")
    _cp(out / "design.json", w / "design.json")
    _cp(out / "variants.json", w / "variants.json")

    b = root / "02_bom"
    _bom_csv(design, b / "bom.csv")
    for f in ("carts.md", "carts.json", "bom_digikey.csv", "bom_mouser.csv", "cart_lcsc.csv"):
        _cp(out / f, b / f)
    _cp(F.get("print_service_quote") or var / "fab" / "print_service_quote.csv", b / "print_service_quote.csv")

    a = root / "03_assembly"
    _cp(out / "manual" / "build_book.pdf", a / "build_book.pdf")
    if (out / "manual" / "index.html").exists():
        _cp(out / "manual", a / "build_book_html")
        bp = a / "build_book_html" / "build_book.pdf"
        if bp.exists():
            bp.unlink()                                   # already one level up

    d3 = root / "04_3d"
    for p in sorted((var / "cad").glob("*")):
        if p.suffix.lower() in (".step", ".stp"):
            _cp(p, d3 / "step" / p.name)
        elif p.suffix.lower() == ".stl":
            _cp(p, d3 / "stl" / p.name)
    for k in ("board_step",):
        _cp(F.get(k), d3 / "step" / Path(F.get(k, "x")).name)
    _cp(out / "renders", d3 / "renders")
    _cp(next((p for p in (var / "look.png", out / design.variant / "look.png") if p.exists()), None),
        d3 / "renders" / "look.png")

    e = root / "05_electronics"
    bd = design.board or {}
    if bd.get("kind") == "bought":
        e.mkdir(parents=True, exist_ok=True)
        rec = design.numbers.get("sourcing", {}).get("electronics", {})
        (e / "README.md").write_text(
            "# Electronics: bought, no custom board\n\n"
            f"You chose not to have a custom circuit board ({rec.get('why', 'bought electronics')}). The 5 V supply "
            f"is a bought module, {bd.get('title', 'a 5 V BEC')}, soldered to the 4-in-1 ESC's battery pads. "
            "The build book shows where each wire goes, and `02_bom/bom.csv` lists what to buy.\n\n"
            "To get a custom power board instead, run the same request with `--electronics custom`.\n",
            encoding="utf-8")
    else:
        _cp(var / "fab", e / "fab")
        for k, sub in (("board_kicad_pcb", "kicad"), ("board_netlist", "kicad"), ("board_png", "kicad"),
                       ("esc_kicad_pcb", "kicad"), ("esc_png", "kicad")):
            if F.get(k):
                _cp(F[k], e / sub / Path(F[k]).name)
        rp = e / "fab" / "board_report.pdf"
        if rp.exists():
            shutil.move(str(rp), str(e / "board_report.pdf"))

    _cp(var / "firmware", root / "06_firmware")

    c = root / "07_calculations"
    for f in ("calculations.md", "calculations.jsonl", "model_trace.md"):
        _cp(out / f, c / f)

    _readme(design, events, root)
    z = out / f"{name}.zip"
    if z.exists():
        z.unlink()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                zf.write(p, Path(name) / p.relative_to(root))
    design.files["package_dir"] = str(root)
    design.files["package_zip"] = str(z)
    return {"dir": root, "zip": z}


def _readme(design: Design, events: list[dict], root: Path) -> None:
    N = design.numbers
    failed = design.failed
    warns = [c for c in design.checks if not c.ok and c.severity != "error"]
    src = N.get("sourcing", {})
    models = _models(events)
    n_calc = sum(1 for e in events if e.get("kind") == "calc")
    n_est = sum(1 for b in design.bom if "typical" in (b.source or "") or "estimate" in (b.source or ""))
    L = [f"# {design.spec.request[:1].upper() + design.spec.request[1:]}", "",
         "Designed by Benchwright from that one sentence"
         + (f", with {', '.join(models)} answering the model questions through Lemonade" if models else
            ", with the rule fallbacks answering every model question (no model)") + ".", "",
         "## What came out", "",
         f"- **Cost:** ${design.cost():.0f} of parts"
         + (f" ({n_est} of {len(design.bom)} prices from the parts catalog)" if n_est else ""),
         *[f"- **Budget:** your ${r['limit']:.0f} ask is tighter than the parts allow, so this is the cheapest design "
           f"that meets every other requirement, ${r['measured'] - r['limit']:.0f} above it"
           for r in N.get("requirements", []) if r.get("over_budget")],
         f"- **Mass:** {design.mass_g():.0f} g ready to fly"
         + (" (flight time and currents worked out at this weight)" if abs(N.get("auw_g", 0) - design.mass_g())
            <= 0.002 * design.mass_g() else f" (parts were sized at {N.get('auw_g', 0):.0f} g)"),
         *( [f"- **Flight time:** {N['flight_min']:.1f} min hovering"] if N.get("flight_min") else []),
         f"- **Variant:** {design.variant}",
         f"- **Electronics:** {ELE.get(src.get('electronics', {}).get('choice', 'custom'))}: "
         f"{src.get('electronics', {}).get('why', '')}",
         f"- **Mechanical parts:** {MEC.get(src.get('mechanical', {}).get('choice', 'print'))}: "
         f"{src.get('mechanical', {}).get('why', '')}",
         f"- **Checks:** {sum(c.ok for c in design.checks)} of {len(design.checks)} pass"
         + (f"; failing: {', '.join(c.id for c in failed)}" if failed else "")
         + (f"; warnings: {', '.join(c.id for c in warns)}" if warns else ""),
         f"- **Calculations:** {n_calc} engcalc calculations, each with its formula and sources", ""]
    if failed:
        L += ["Some checks fail: the project report says which requirement isn't met and the closest designs. "
              "Read it before you build.", ""]
    elif warns:
        L += ["Every check that can stop a build passes. The warnings, with the reason for each, are in the "
              "project report.", ""]
    L += ["## Folders", "", "| Folder | What's in it |", "|---|---|"]
    for f, what in FOLDERS.items():
        if (root / f).exists():
            L.append(f"| `{f}/` | {what} |")
    L += ["", "Start with `01_writeup/project_report.pdf`"
          + (", then `03_assembly/build_book.pdf`" if (root / "03_assembly").exists() else
             (" (no build book: a requirement isn't met, so there is nothing to build yet)" if failed else
              " (this run was made without the build book)"))
          + ". `07_calculations/calculations.md` shows how each calculated value was worked out.", "",
          "**How you check it.** Every part lists its source and every calculation its formula. Confirm each part against "
          "its own listing and datasheet, and board placement in the fab's preview, before you order.", ""]
    (root / "00_README.md").write_text("\n".join(L), encoding="utf-8")
