"""What a general run writes: the project report, the requirements traceability table, the bill and where to buy,
the brick-style build book, the 3D files and renders, the wiring sheet, the firmware and every calculation, in the
same numbered folders as the drone and RC car paths."""
from __future__ import annotations

import csv
import re
import shutil
import zipfile
from pathlib import Path

from ..doc import ACCENT, BAD, GOOD, MUTED, WARN, Doc
from ..render import Item, _box, _mesh, draw
from . import electrical as EL
from . import review as RV
from ...picker.model import product_name  # noqa: F401
from . import plain as PL

COLORS = ["#e2553b", "#2f6fd6", "#f2b134", "#1f8f4e", "#9b51e0", "#ff8a1f", "#2d9cdb", "#c0392b"]


def _money(x) -> str:
    return f"${x:,.2f}"


# ------------------------------------------------------------------------------------------------ build steps
def steps(design, subs, info, pp) -> list[dict]:
    by = {s["block"]: s for s in subs}
    parts = {p["name"]: p for p in info["parts"]}
    S = []
    printed = [p for p in info["parts"]]
    if printed:
        S.append({"title": "Print the parts", "scene_steps": None, "img": None,
                  "need": [f"{p['title']} x{p['qty']} ({p['material'].upper()}, {p['mass_g']:.0f} g, "
                           f"{p['infill'] * 100:.0f} % infill)" for p in printed],
                  "text": ["Print in the material listed, 0.2 mm layers, 5 perimeters (the walls are drawn 2.4 mm "
                           "thick: 5 lines of 0.45 mm).",
                           "Print each part flat on its largest face, at the infill listed for it above. No part needs "
                           "supports except the overhangs your slicer flags.",
                           "Check every part against the bed size in the report before slicing: each was checked "
                           "against a 220 x 220 x 250 mm bed."]})
    lau, ammo = by.get("elastic_launcher"), by.get("ammo")
    if "frame" in parts and lau:
        n = lau["numbers"]
        band = next((p for p in lau["parts"] if p["role"] == "elastic bands"), None)
        S += [{"title": "Cut the bands", "scene_steps": None, "img": None,
               "need": [band["name"] if band else "flat band", "sharp scissors or a rotary cutter, a ruler"],
               "text": [f"Cut two strips, each {n.get('band_l0_mm', 150):.0f} mm of active length plus 25 mm at each "
                        "end for the wraps: cut them the same length to the millimetre.",
                        "Cut with one clean stroke: a nick in the edge is where a band tears."]},
              {"title": "Tie the pouch", "scene_steps": None, "img": None,
               "need": ["pouch", "the two bands", "thin elastic thread or a strip cut from the band"],
               "text": ["Fold 25 mm of each band through a pouch hole and bind it with thread, tight wraps over the "
                        "fold, finished with a constrictor knot."]},
              {"title": "Fit the bands to the fork", "scene_steps": {1}, "img": "iso", "need": ["frame", "the band set"],
               "text": [f"Pass each band end through the slot in a fork tip ({parts['frame']['slot_w_mm']:g} mm for "
                        f"{parts['frame']['band_w_mm']:g} mm bands), fold it back on itself and bind it like the pouch.",
                        "Both bands must be the same active length between fork and pouch; measure before tying off."]},
              {"title": "Check, then shoot", "scene_steps": {1}, "img": "front",
               "need": ["safety glasses", f"shot ({(ammo or {}).get('numbers', {}).get('ammo_mm', 9.5):g} mm)",
                        "a backstop (a box of old cloth or a catch box)"],
               "text": [f"At full draw each band pulls {n.get('force_per_band_n', 0):.0f} N; the shot leaves at about "
                        f"{n.get('speed_mps', 0):.0f} m/s with {n.get('shot_energy_j', 0) or 0:.1f} J.",
                        "Before every session look for nicks, cracks or a white, stretched look near the fork and "
                        "the pouch; replace the bands at the first sign.",
                        "Shoot only at a backstop, never at people or animals, with glasses on."]}]
    if "bracket" in parts:
        fx = by.get("fixings")
        br = parts["bracket"]
        S += [{"title": "Find a stud and mark the holes", "scene_steps": None, "img": None,
               "need": ["stud finder or a small nail", "level", "pencil"],
               "text": ["The hook must go into a wall stud (or solid masonry with the right plugs), not into drywall "
                        "alone: the screws were sized for withdrawal from a spruce-pine-fir stud.",
                        f"Hold the bracket level and mark both holes; the hook reaches {br['reach_mm']:g} mm off the "
                        "wall."]},
              {"title": "Drill and screw", "scene_steps": {1}, "img": "iso",
               "need": [((fx or {}).get("parts") or [{"name": "wood screws"}])[0]["name"], "drill, 3 mm pilot bit"],
               "text": ["Drill 3 mm pilot holes 30 mm deep, then drive both screws until the plate is snug; do not "
                        "crush the plastic.",
                        f"Hang the load gently the first time; the hook was checked at {br['load_n'] / 9.80665:.0f} kg "
                        "including a drop factor."]}]
    if "scale_base" in parts:
        S.append({"title": "Bolt the load cell between base and pan", "scene_steps": {1, 2, 5}, "img": "exploded",
                  "need": ["scale base", "load cell", "weighing pan", "4 bolts"],
                  "text": ["Bolt the load cell's fixed end to the base spacer and its free end to the pan spacer, "
                           "with the arrow on the cell pointing down (the load direction).",
                           "Nothing but the cell may touch both the base and the pan: check the gap all round."]})
    if "motor_end" in parts:
        S.append({"title": "Build the rail", "scene_steps": {1, 2}, "img": "iso",
                  "need": ["2020 V-slot rail", "motor end plate", "idler end plate", "M5 bolts"],
                  "text": ["Bolt an end plate to each end of the rail through the plate's centre hole into the rail's "
                           "core (tap the core M5 if it is not threaded)."]})
        S.append({"title": "Carriage and belt", "scene_steps": {1, 2, 4}, "img": "exploded",
                  "need": ["carriage plate", "4 V-slot wheels", "GT2 belt", "pulley", "idler"],
                  "text": ["Fit the wheels to the carriage, two on fixed spacers and two on eccentric spacers; turn the "
                           "eccentrics until the carriage rolls with no play.",
                           "Fit the pulley on the motor shaft and the motor to the motor end; run the belt round the "
                           "pulley and the idler and clamp both ends in the carriage slots, snug, not tight."]})
    if any(p["name"].endswith("_box") for p in info["parts"]):
        box = next(p for p in info["parts"] if p["name"].endswith("_box"))
        S.append({"title": "Inserts into the box", "scene_steps": {2}, "img": "iso",
                  "need": ["enclosure box", "4 M3 heat-set inserts", "soldering iron at about 220 degC"],
                  "text": [f"Press an insert into each corner boss with the iron ({box['insert']}), square to the "
                           "boss, until it sits flush."]})
        inside = [b for b in info["placed"] if b["step"] == 3]
        S.append({"title": "Mount the boards", "scene_steps": {2, 3}, "img": "iso",
                  "need": [b["name"] for b in inside] + ["M3 x 8 screws"],
                  "text": [(f"Screw each board with mounting holes onto its standoffs "
                            f"({sum(1 for x in box.get('standoffs', []) if x.get('screw'))} screws); boards without "
                            "holes sit on a strip of foam tape.") if any(x.get("screw") for x in box.get("standoffs", []))
                           else "None of these boards has mounting holes a table screw fits: stick each one down on a "
                                "strip of double-sided foam tape where the picture shows it.",
                           "Keep the controller's USB port lined up with the opening in the wall."]})
        S.append({"title": "Wire it", "scene_steps": {2, 3}, "img": "top",
                  "need": ["jumper wires (Dupont)", "the wiring sheet (05_electronics/wiring.md)"],
                  "text": [f"Connect every line in the wiring sheet: {len(pp.get('pins', []))} signal connections plus "
                           "power and ground to each board.",
                           "Join every ground. Do not connect the motor supply until the firmware is on."]})
        S.append({"title": "Flash the firmware and test", "scene_steps": {2, 3}, "img": None,
                  "need": ["USB cable", "a computer with the Arduino IDE" if pp.get("board_id") != "raspberry-pi"
                           else "a microSD card with Raspberry Pi OS"],
                  "text": ["Open 06_firmware, install the libraries its header names, set the values marked 'set', and "
                           "flash it." if pp.get("board_id") != "raspberry-pi" else
                           "Copy the script in 06_firmware to the Pi, install what its first lines name, set the "
                           "values marked 'set', and run it with python3.",
                           "Test each part on the bench before closing the box: the serial monitor prints each "
                           "reading."]})
    rot = by.get("rotary_axis")
    if rot and "platter" in parts:
        S.append({"title": "Motor under the lid", "scene_steps": {2, 3, 4, 6}, "img": "exploded",
                  "need": [next((p["name"] for p in rot["parts"] if p["role"] == "motor"), "motor"), "2 M4 screws"],
                  "text": ["Screw the motor to the underside of the lid with its shaft up through the centre hole."]})
    if any(p["name"].endswith("_lid") for p in info["parts"]):
        S.append({"title": "Close the box", "scene_steps": {2, 3, 4, 6}, "img": "iso", "need": ["lid", "4 M3 x 8 screws"],
                  "text": ["Fit the lid's lip inside the box and screw it down into the inserts."]})
    if rot and "platter" in parts:
        S.append({"title": "Bearing and platter", "scene_steps": {2, 3, 4, 6, 7}, "img": "exploded",
                  "need": [next((p["name"] for p in rot["parts"] if p["role"] == "bearing"), "bearing"), "platter"],
                  "text": ["Seat the bearing on the lid, then press the platter's hub onto the motor shaft until the "
                           "platter rides on the bearing, not on the shaft."]})
    if "camera_tower" in parts:
        img = by.get("imaging", {}).get("numbers", {})
        S.append({"title": "Camera arm", "scene_steps": {2, 3, 4, 6, 7, 8}, "img": "iso",
                  "need": ["camera arm", by["imaging"]["parts"][0]["name"] if by.get("imaging") and by["imaging"]["parts"]
                           else "camera"],
                  "text": [f"Screw the arm's foot to the base so the camera sits {img.get('distance_mm', 0)} mm from the "
                           f"turntable axis at {parts['camera_tower']['camera_height_mm']:g} mm height.",
                           "Mount the camera on the arm's plate, lens on the object's centre."]})
    if "radiation_shield" in parts:
        sens = [p["name"] for x in subs if x["block"] == "sensing" for p in x["parts"]] or ["sensor"]
        S.append({"title": "Sensor in the shield", "scene_steps": {5}, "img": "iso", "need": ["radiation shield"] + sens,
                  "text": ["Mount the sensor in the middle of the plate stack, away from the plates, with its cable "
                           "out through the bottom; hang the shield in the shade, about 1.5 m above the ground."]})
    if by.get("power"):
        S.append({"title": "Power up and use it", "scene_steps": None, "img": "iso",
                  "need": [p["name"] for p in by["power"]["parts"]],
                  "text": [("Fit the charged battery" if any("battery" in str(p.get("family", "")) and "charger" not in
                                                              str(p.get("family", "")) for p in by["power"]["parts"])
                            else "Plug in the supply") + "; the firmware starts on power-up."]
                  + (["Scan: put the object in the middle of the platter, light it evenly, run the scan, and load the "
                      "photos into Meshroom (open source) or any photogrammetry tool."]
                     if "imaging" in by and rot and "platter" in parts else [])
                  + (["Calibrate: tare with the pan empty, put a known weight on (a 500 g pack of something), and set "
                      "CAL in the firmware to reading / grams."] if "weighing" in by else [])})
    return S


def build_book(design, subs, info, pp, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    items = RV.scene(info)
    rd = Path(design.files.get("render_iso", "")).parent
    S = steps(design, subs, info, pp)
    d = Doc(out / "build_book.pdf", f"Build book: {design.spec.title}")
    d.h1(f"Build book: {design.spec.title}")
    d.text(design.spec.request, 10, MUTED)
    d.text(f"{len(S)} steps. Each page shows what you need and where it goes; new parts are in colour, parts already "
           "built are grey.", 10)
    d.image(rd / "assembly_iso.png", 0.42, 0.8)
    d.new()
    d.h1("Everything in the box")
    rows = [[f"{b.qty:g}", b.name, b.kind] for b in design.bom]
    d.table(["qty", "part", "kind"], rows, [0.08, 0.62, 0.16])
    for i, s in enumerate(S, 1):
        d.new()
        d.h1(f"{i}   {s['title']}")
        if s["need"]:
            d.text("You need:", 10, ACCENT, bold=True)
            for n in s["need"]:
                d.bullet(n)
        if s.get("scene_steps"):
            sc = s["scene_steps"]
            newest = max(sc)
            img = out / f"step_{i:02d}.png"
            draw(items, img, highlight={newest}, ghost=sc - {newest}, explode={newest: 25.0}, size=(7, 5), merge=True)
            d.image(img, 0.4, 0.75)
        elif s.get("img") and (rd / f"assembly_{s['img']}.png").exists():
            d.image(rd / f"assembly_{s['img']}.png", 0.36, 0.7)
        for t in s["text"]:
            d.bullet(t)
    d.close()
    design.files["build_book"] = str(out / "build_book.pdf")
    return out / "build_book.pdf"


# ------------------------------------------------------------------------------------------------ the report
def report(design, ctx, bd, pf, subs, info, ledger, out: Path) -> None:
    s = design.spec
    reqs = design.numbers["requirements"]
    unmet = [r for r in reqs if not r["ok"]]
    over = s.budget_usd is not None and design.cost() > s.budget_usd
    L = [f"# {s.title[:1].upper() + s.title[1:]}", "", f"Request: *{s.request}*", ""]
    L += ["## What came out", ""]
    L.append(f"- Cost: {_money(design.cost())}"
             + (f", the cheapest design that meets the spec, {_money(design.cost() - s.budget_usd)} above the "
                f"{_money(s.budget_usd)} asked" if over else (f" against {_money(s.budget_usd)} asked" if s.budget_usd
                                                                else ", the cheapest design found that does the job "
                                                                     "(no budget given)")))
    if design.numbers.get("unpriced"):
        L.append(f"- Not priced (no page gave a price): {', '.join(design.numbers['unpriced'])}")
    gaps = [r for r in unmet if "gap" in r]
    unmet = [r for r in unmet if "gap" not in r]
    L.append(f"- Requirements: {sum(r['ok'] for r in reqs)} of {len(reqs)} met"
             + (f"; the budget is the gap shown above" if gaps else "")
             + (f"; not met: {', '.join(r['id'] for r in unmet)}" if unmet else ""))
    L.append(f"- Checks: {sum(c.ok for c in design.checks)} of {len(design.checks)} pass"
             + (f"; failing: {', '.join(c.id for c in design.failed)}" if design.failed else ""))
    n_calc = len(ledger.calcs)
    L.append(f"- Calculations: {n_calc} engcalc calculations"
             + (f", {len(design.numbers.get('learned_used', []))} learned formulas"
                if design.numbers.get("learned_used") else ""))
    if ctx.not_grounded:
        L.append("- Could not ground: " + "; ".join(f"{g['topic']} ({g['why']})" for g in ctx.not_grounded[:6]))
    L += ["", "## Sub-assemblies", "", f"Breakdown checked against: {', '.join(bd['sources']) or 'no source'}"
          f" ({bd['mode']}{', ' + str(bd['checked']) if bd.get('checked') else ''}).", "",
          "| Sub-assembly | Block | Why it is there | Source check |", "|---|---|---|---|"]
    for it in bd["items"]:
        L.append(f"| {it['name']} | {it['block']} | {it['origin']} | {it['validation']['status']} |")
    L += ["", "## Parts and what each does", "", "| Sub-assembly | Part | Chosen | Function | Why this one |",
          "|---|---|---|---|---|"]
    for sub in subs:
        for p in sub["parts"]:
            L.append(f"| {sub['name']} | {p['role']} | {p['name']} | "
                     f"{next((r['function'] for r in pf['rows'] if r['subassembly'] == sub['name'] and r['part'] in (p['role'], )), '')} "
                     f"| {p['why']} |")
    L += ["", "## Requirements traceability", "", "Every stated requirement is a must-pass rule.", "",
          "| ID | Requirement | Request words | Rule | Satisfied by | Measured | Result |", "|---|---|---|---|---|---|---|"]
    for r in reqs:
        m = r["measured"]
        L.append(f"| {r['id']} | {r['label']} | {r['words']} | {r['rule']} | {r['by']} | "
                 f"{m if m is not None else 'not measured'}{(' ' + r['unit']) if isinstance(m, (int, float)) else ''} | "
                 f"{'PASS' if r['ok'] else ('GAP' if 'gap' in r else 'FAIL')} |")
    L += ["", "## Key numbers", ""]
    for sub in subs:
        nums = {k: v for k, v in sub["numbers"].items() if isinstance(v, (int, float, str)) and not k.startswith("_")}
        if nums:
            L.append(f"- **{sub['name']}**: " + ", ".join(f"{k} = {v:.4g}" if isinstance(v, float) else f"{k} = {v}"
                                                         for k, v in list(nums.items())[:10]))
    L += ["", "## Printed parts", "", "| Part | Material | Mass | Bounding box | Thinnest wall (measured) |",
          "|---|---|---|---|---|"]
    for p in info["parts"]:
        L.append(f"| {p['title']} | {p['material'].upper()} | {p['mass_g']:.0f} g | "
                 f"{' x '.join(f'{x:g}' for x in p['bbox_mm'])} mm | {p.get('wall_measured_mm') or '-'} mm |")
    L += ["", "## Checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    for c in design.checks:
        L.append(f"| {c.id} | {'pass' if c.ok else ('WARN' if c.severity == 'warn' else 'FAIL')} | {c.message} |")
    if design.numbers.get("learned_used"):
        from . import learned as LR
        L += ["", "## Learned formulas used", "", "Formulas engcalc's hand-checked tables do not have, from the learned "
              "table (benchwright/design/data/learned_formulas.json). Each passed a units check and a second-source "
              "or worked-example check before use.", ""]
        for fid in design.numbers["learned_used"]:
            e = LR.get(fid)
            if e:
                L.append(f"- **{e['title']}** (`{e['expression']}` -> {e['output']['name']} in {e['output']['unit']}): "
                         + "; ".join(s["url"] for s in e["sources"]) + f". Check: {e['check'].get('agreement')}")
    L += ["", "## Assumptions", "", "Values the request and the catalog did not give, with the reason for each.", "",
          "| Value | Used | Why |", "|---|---|---|"]
    for a in ctx.assumptions:
        L.append(f"| {a['key']} | {a['value']} {a['unit']} | {a['why']}{(' (' + a['source'] + ')') if a['source'] else ''} |")
    vis = design.numbers.get("vision")
    if vis:
        L += ["", f"## Vision review", "", f"Score {vis['score']:g}/10. " + "; ".join(vis["issues"])]
    L += ["", "## How you check it", "", "Every part lists the page its price and size came from, every calculated "
          "value names its engcalc calculator (07_calculations/calculations.md) and every requirement above shows "
          "what satisfies it. Confirm each part against its own listing before you order.", ""]
    text = "\n".join(L)
    (out / "report.md").write_text(text, encoding="utf-8")
    # the same content as a PDF
    d = Doc(out / "project_report.pdf", f"Benchwright: {s.title}")
    for line in L:
        if line.startswith("# "):
            d.h1(line[2:])
        elif line.startswith("## "):
            d.h2(line[3:])
        elif line.startswith("|---"):
            continue
        elif line.startswith("| "):
            cells = [c.strip() for c in line.strip("|").split("|")]
            n = len(cells)
            d.table(None, [cells], [0.86 / n] * n)
        elif line.startswith("- "):
            d.bullet(line[2:].replace("**", ""))
        elif line.strip():
            d.text(line.replace("*", ""), 9.5)
    if Path(design.files.get("render_iso", "")).exists():
        d.new()
        d.h2("Renders")
        for k in ("iso", "exploded"):
            d.image(design.files.get(f"render_{k}"), 0.36, 0.75)
    d.close()
    design.files["report"] = str(out / "project_report.pdf")


def bom_csv(design, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ref", "part", "qty", "unit_price_usd", "total_usd", "mass_g_each", "kind", "price_source", "note"])
        for b in design.bom:
            w.writerow([b.ref, b.name, b.qty, f"{b.unit_price:.2f}", f"{b.total:.2f}", round(b.mass_g or 0, 2), b.kind,
                        b.source, b.note])
        w.writerow(["", "TOTAL", "", "", f"{design.cost():.2f}", round(design.mass_g(), 1), "", "", ""])


def carts_md(design, path: Path) -> None:
    L = ["# Where to buy", "", "The shop page each price was read from. Benchwright does not sign in or buy: open each "
         "page, check the price and stock, and order there. Any shop selling the same part works.", "",
         "| Part | Qty | Price | Page |", "|---|---|---|---|"]
    for b in design.bom:
        if b.kind in ("buy", "hardware"):
            L.append(f"| {b.name} | {b.qty:g} | {_money(b.unit_price) if b.unit_price else 'not priced'} | {b.source} |")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def parts_md(design, subs, path: Path, fit: list | None = None) -> None:
    """The parts list a beginner can buy from: each bought part is a specific product with its shop, link, price and
    the date it was read; what it does in one sentence; and the specs that matter, each with why and the listing
    field that states it. Items needed only to operate the build are listed apart (skip if you already own one)."""
    from ...picker.amazon import cart_link
    build, run, generic, amazon = [], [], [], []
    for s in subs:
        for p in s["parts"]:
            pk = (p.get("record") or {}).get("pick")
            if not pk:
                continue
            (run if p.get("to_run") else build).append((s, p, pk))
    L = ["# Parts to buy", "",
         f"Cost to build: **{_money(design.cost())}**. Cost to run it (things you need to use it, skip any you "
         f"already own): **{_money(design.cost_to_run())}**.", "",
         "Every part below is a specific product read from the shop on the date shown. Each spec that matters says "
         "why the build needs it and which part of the listing states it, so you can judge a substitute.", ""]

    def one(s, p, pk):
        rs = pk["reqset"]
        lst = pk.get("listing")
        role = rs["role"] if p["role"] == rs["role"] else p["role"]
        does = PL.role_does(rs["role"], rs.get("does", ""))
        cap = lambda t: (t[:1].upper() + t[1:]) if t else t
        if not lst:
            generic.append(role)
            L.append(f"### {cap(role)}: not found yet")
            L.append("")
            L.append(f"{cap(does)}. No listing the shops returned states everything it needs, so look for one "
                     "yourself with:")
            L.append("")
            for r in rs["reqs"]:
                if r.get("must", True) and r["key"] != "product":
                    L.append(f"- {PL.requirement_text(r)}" + (f": {r['why']}" if r.get("why") else ""))
            L.append("")
            return
        if "amazon.com" in (lst.get("url") or "") and lst.get("item_id"):
            amazon.append((lst["item_id"], int(p["qty"])))
        buy = lst.get("checkout_url") or lst.get("url")
        maker = (lst.get("brand") or "").strip()
        L.append(f"### {cap(role)}: {PL.short_name(lst['title'])}")
        L.append("")
        here = p.get("why") or ""
        for n in pk.get("notes", []):                 # the pick's notes get their own lines below
            here = here.replace("; " + n, "").replace(n, "")
        here = here.strip("; ")
        L.append(f"- **What it does:** {cap(does)}." + (f" Here: {here}." if here and here != does else ""))
        L.append(f"- **Buy:** {p['qty']:g} x {_money(lst.get('price_usd'))} at {lst['shop']}"
                 + (f" (made by {maker})" if maker and maker.lower() not in ("generic", "unbranded") else "")
                 + f", price read {(lst.get('read_at') or '')[:10]}: [product page]({lst['url']})"
                 + (f" · [checkout]({buy})" if buy and buy != lst.get("url") else ""))
        # why this one: the block's own check first (the number the part was sized for), then the specs the listing
        # states, in plain words with units; what kind of product it is is not repeated
        proof = [r for r in pk.get("proof", []) if r.get("ok") and r.get("key") not in ("product",)]
        checks = [r for r in proof if r.get("key") in ("check", "thrust", "current", "hover_power")]
        specs = [r for r in proof if r not in checks and r.get("key") != "dims_mm"]
        stated = pk.get("stated") or {}
        rows = []
        for r in checks[:2]:
            rows.append(f"Checked: {str(r['value']).split('; ')[0]}"
                        + (f" ({r['req']})" if r.get("key") in ("thrust", "current", "hover_power") else ""))
        for r in specs[:3 - len(rows)]:
            sv = stated.get(r["key"], {}).get("v", r.get("num"))
            other = r.get("listing") and r["listing"] != lst.get("url")
            why = re.sub(r"\s*\((?:ERC|SEL|REV)-[A-Z0-9-]+\)", "", r.get("why") or "")
            rows.append(f"{cap(PL.spec_name(r['key']))}: **{PL.value_text(r['key'], sv)}**"
                        + (f". {cap(why)}" if why and r.get("by") != "the block's check" else "")
                        + f" ({PL.where(r.get('field', ''))}"
                        + (f", on [another listing of the same product]({r['listing']})" if other else "") + ")")
        if rows:
            L.append("- **Why this one:**")
            L.extend(f"  - {x}" for x in rows)
        for n in pk.get("notes", []):
            if "choose the" in n:
                key, _, rest = n.partition(": ")
                m = re.search(r"choose the (.+?) option", rest)
                L.append(f"- **Choose:** the {m.group(1) if m else rest} {PL.spec_unit(key) or PL.spec_name(key)} "
                         "option on the page")
            elif n.startswith("shipping not stated"):
                L.append("- **Shipping:** not stated by the shop; added at checkout")
            elif ", for one cart:" in n or re.match(r".+ over \w+: ", n):
                L.append(f"- **Shop:** {n}")
            else:
                L.append(f"- Note: {n}")
        L.append("")
    L.append("## To build it")
    L.append("")
    for x in build:
        one(*x)
    if run:
        L.append("## To run it (skip any you already own)")
        L.append("")
        for x in run:
            one(*x)
    from . import needs as ND
    tl = ND.tools(design, subs)
    if tl:
        L.append("## Tools you need (rules/needs.json)")
        L.append("")
        L.extend(f"- **{t['item'][0].upper() + t['item'][1:]}:** {t['why']}" for t in tl)
        L.append("")
    if fit:
        L.append("## How the parts fit together")
        L.append("")
        L.append("Each pair of bought parts that connect was checked against what both listings state "
                 "(rules/compat.json).")
        L.append("")
        mark = {"fits": "fits", "not shown": "check before buying", "does not fit": "does not fit"}
        for f in fit:
            vals = lambda v: ", ".join(str(x).upper() if isinstance(x, str) else f"{x:g}" for x in v) or "not stated"
            L.append(f"- **{f['what'][0].upper() + f['what'][1:]}:** {mark.get(f['status'], f['status'])}. "
                     f"{f['a']} {vals(f['a_values'])}; {f['b']} {vals(f['b_values'])}"
                     + (f". {f['note'][0].upper() + f['note'][1:]}." if f.get("note") else "."))
        L.append("")
    hardware = [b for b in design.bom if b.kind == "hardware"]
    if hardware:                                       # screws, inserts and feet the box and frame are drawn for
        L.append("## Screws and small hardware")
        L.append("")
        for b in hardware:
            src = f" ([page]({b.source}))" if str(b.source).startswith("http") else ""
            L.append(f"- {b.name}: {b.qty:g} x {_money(b.unit_price)}{src}. {b.note[:1].upper() + b.note[1:]}"
                     if b.note else f"- {b.name}: {b.qty:g} x {_money(b.unit_price)}{src}")
        L.append("")
    printed = [b for b in design.bom if b.kind == "print"]
    if printed:
        L.append("## Printed parts")
        L.append("")
        for b in printed:
            L.append(f"- {b.name}: {_money(b.unit_price)} of filament")
        L.append("")
    if amazon:
        L.append("## Amazon cart")
        L.append("")
        L.append(f"[Add every Amazon part to your cart]({cart_link(amazon)}). Open it signed in to Amazon and "
                 "confirm; you buy, Benchwright never does.")
        L.append("")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def write_all(design, ctx, bd, pf, subs, info, pp, ledger, out: Path) -> None:
    power = next((s for s in subs if s["block"] == "power"), None)
    if pp.get("board"):
        (out / "wiring.md").write_text(EL.wiring_md(design, subs, pp, power), encoding="utf-8")
        name, fw, use = EL.firmware_plan(design, subs, pp, design.spec)
        design.numbers["firmware_pins"] = use
        (out / "firmware").mkdir(exist_ok=True)
        (out / "firmware" / name).write_text(fw, encoding="utf-8")
        design.files["firmware"] = str(out / "firmware" / name)
    report(design, ctx, bd, pf, subs, info, ledger, out)
    build_book(design, subs, info, pp, out / "manual")


def _cp(src, dst: Path) -> None:
    if not src or not Path(src).exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if Path(src).is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)


def package(design, events: list[dict], out: Path, name: str | None = None) -> dict:
    from ..package import FOLDERS, _models, slug
    name = name or f"benchwright_{slug(design.spec.request)}"
    root = out / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for f in ("project_report.pdf", "report.md", "design.json", "requirements_not_met.md", "design_review.md",
              "verification.md", "verification.json"):
        _cp(out / f, root / "01_writeup" / f)
    bom_csv(design, root / "02_bom" / "bom.csv")
    carts_md(design, root / "02_bom" / "carts.md")
    if design.files.get("parts"):
        _cp(design.files["parts"], root / "02_bom" / "parts.md")
    _cp(out / "manual" / "build_book.pdf", root / "03_assembly" / "build_book.pdf")
    for p in (out / "cad").glob("*"):
        _cp(p, root / "04_3d" / ("step" if p.suffix == ".step" else "stl") / p.name)
    _cp(out / "renders", root / "04_3d" / "renders")
    _cp(out / "wiring.md", root / "05_electronics" / "wiring.md")
    _cp(out / "firmware", root / "06_firmware")
    for f in ("calculations.md", "calculations.jsonl", "model_trace.md"):
        _cp(out / f, root / "07_calculations" / f)
    models = _models(events)
    reqs = design.numbers.get("requirements", [])
    folders = dict(FOLDERS, **{"05_electronics": "wiring sheet: every connection and the power rails",
                               "06_firmware": "firmware starting point for the controller"})
    s = design.spec
    over = s.budget_usd is not None and design.cost() > s.budget_usd
    L = [f"# {s.request[:1].upper() + s.request[1:]}", "",
         "Designed by Benchwright from that one sentence"
         + (f", with {', '.join(models)} answering the model questions through Lemonade" if models else
            ", with the rule fallbacks answering every model question (no model)") + ".", "",
         "## What came out", "",
         f"- **Cost:** {_money(design.cost())}" + (f", the cheapest design that meets the spec, "
                                                   f"{_money(design.cost() - s.budget_usd)} above the ask" if over else ""),
         f"- **Requirements:** {sum(r['ok'] for r in reqs)} of {len(reqs)} met",
         f"- **Verification:** " + ("verified: every stage passes for every sub-assembly"
                                    if (design.numbers.get("verification") or {}).get("verified") else
                                    "not verified: see `01_writeup/verification.md`"),
         f"- **Checks:** {sum(c.ok for c in design.checks)} of {len(design.checks)} pass"
         + (f"; failing: {', '.join(c.id for c in design.failed)}" if design.failed else ""), "",
         "## Folders", "", "| Folder | What's in it |", "|---|---|"]
    for f, what in folders.items():
        if (root / f).exists():
            L.append(f"| `{f}/` | {what} |")
    L += ["", "Start with `01_writeup/project_report.pdf`, then `03_assembly/build_book.pdf`.", "",
          "**How you check it.** Every part lists the page its price came from, every calculation its formula and "
          "sources, and every requirement what satisfies it. Confirm each part against its own listing before you "
          "order.", ""]
    (root / "00_README.md").write_text("\n".join(L), encoding="utf-8")
    z = out / f"{name}.zip"
    if z.exists():
        z.unlink()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                zf.write(p, Path(name) / p.relative_to(root))
    design.files["package_dir"], design.files["package_zip"] = str(root), str(z)
    return {"dir": root, "zip": z}
