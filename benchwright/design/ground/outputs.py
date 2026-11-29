"""What a ground run writes, in the same numbered folders as a drone: the project report, the bill and the shop
pages read, the build book, the printed parts, the wiring, the radio set-up sheet and every calculation."""
from __future__ import annotations

import csv
import math
import shutil
import zipfile
from pathlib import Path

import numpy as np

from ..render import Item, _box, _cyl, _mesh, _place, draw
from ..state import Design

INK, MUTED, ACCENT, GOOD, BAD, WARN = "#1d2433", "#6b7280", "#ff6b2c", "#1a7f37", "#b42318", "#9a6700"
W_IN, H_IN = 8.27, 11.69
CAPTION = ("The truck is a stand-in drawn at its published size (a box and four wheels), not the maker's model; the "
           "printed parts, in orange and blue, are drawn from their CAD.")


# ------------------------------------------------------------------------------------------------ pictures
def _wheel(x, y, z, r, w) -> np.ndarray:
    t = _cyl(0, 0, -w / 2, r, w, n=28)
    t = t[..., [0, 2, 1]]                       # axis along y
    return t + np.array([x, y, z])


def scene(design: Design) -> list[Item]:
    """A stand-in drawn at the vehicle's published size (box body, four wheels), not the maker's model, with the
    printed parts placed where they go. Step numbers follow the build book."""
    v = design.parts["vehicle"]
    L, Wd, H = v["size_mm"]
    tyre = v.get("tyre_mm") or 0.3 * H
    tr = v.get("track_mm") or Wd
    gc = v.get("ground_clearance_mm") or 0.2 * H
    r = tyre / 2
    wb = 0.62 * L
    items = [Item("chassis", "vehicle", "#3b4252", 1, _box(0, 0, gc, 0.8 * L, 0.38 * tr, 0.12 * H)),
             Item("body", "vehicle", "#c0392b", 7, _box(0, 0, gc + 0.12 * H, 0.86 * L, 0.7 * Wd, 0.6 * (H - gc - 0.12 * H)),
                  alpha=0.92)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            items.append(Item(f"wheel_{sx}{sy}", "vehicle", "#20232a", 1,
                              _wheel(sx * wb / 2, sy * (tr / 2 - 0.15 * tyre), r, r, 0.3 * tyre)))
    bc = design.chassis.get("bumper_cover")
    if bc and bc.get("shape") is not None:
        t = _mesh(bc["shape"].val(), 0.3)
        items.append(Item("bumper_cover", "printed", ACCENT, 4,
                          _place(t, (0.43 * L + bc["depth_mm"] / 2, 0, gc + 20), -90)))
    top = gc + 0.12 * H + 0.6 * (H - gc - 0.12 * H)
    pt = design.chassis.get("pin_tether")
    if pt and pt.get("shape") is not None:
        t = _mesh(pt["shape"].val(), 0.3)
        for sx in (-1, 1):
            for sy in (-1, 1):
                items.append(Item(f"tether_{sx}{sy}", "printed", "#2d9cdb", 5,
                                  _place(t, (sx * 0.3 * L, sy * 0.36 * Wd, top + 2), 0)))
    return items


def render(design: Design, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    items = scene(design)
    f = {"iso": draw(items, out / "assembly_iso.png", title=None),
         "front": draw(items, out / "assembly_front.png", elev=12, azim=0)}
    for name in ("bumper_cover", "pin_tether"):
        p = design.chassis.get(name)
        if p and p.get("shape") is not None:
            t = _mesh(p["shape"].val(), 0.25)
            f[name] = draw([Item(name, "printed", ACCENT if name == "bumper_cover" else "#2d9cdb", 1, t)],
                           out / f"{name}.png", size=(5, 4))
    design.files.update({f"render_{k}": str(v) for k, v in f.items()})
    return f


# ------------------------------------------------------------------------------------------------ a text PDF
class Doc:
    """Paragraphs, headings, bullets, tables and pictures flowed onto A4 pages with matplotlib."""

    def __init__(self, path: Path, title: str):
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.backends.backend_pdf import PdfPages
        self.plt = __import__("matplotlib.pyplot", fromlist=["x"])
        self.pdf = PdfPages(path)
        self.title, self.page, self.fig, self.y = title, 0, None, 0.0
        self.new()

    def new(self):
        if self.fig is not None:
            self._foot()
            self.pdf.savefig(self.fig)
            self.plt.close(self.fig)
        self.page += 1
        self.fig = self.plt.figure(figsize=(W_IN, H_IN), facecolor="white")
        self.y = 0.95

    def _foot(self):
        self.fig.text(0.07, 0.025, self.title, fontsize=7, color=MUTED)
        self.fig.text(0.93, 0.025, str(self.page), fontsize=7, color=MUTED, ha="right")

    def need(self, h):
        if self.y - h < 0.06:
            self.new()

    def text(self, s, size=9.5, color=INK, bold=False, indent=0.0, width=None, gap=0.004):
        n = width or int(90 * 9.5 / size * (1 - indent))
        for line in _wrap(s, n):
            lh = size / 72 / H_IN * 1.35
            self.need(lh)
            self.fig.text(0.07 + indent, self.y, line, fontsize=size, color=color,
                          fontweight="bold" if bold else "normal", va="top", family="DejaVu Sans")
            self.y -= lh
        self.y -= gap

    def h1(self, s):
        self.need(0.06)
        self.text(s, 17, bold=True, gap=0.01)

    def h2(self, s):
        self.need(0.05)
        self.y -= 0.006
        self.text(s, 12, ACCENT, bold=True, gap=0.006)

    def bullet(self, s, color=INK):
        self.text("•  " + s, 9.2, color, indent=0.015)

    def table(self, head, rows, widths):
        size, lh = 8, 8 / 72 / H_IN * 1.4
        cols = [0.07 + sum(widths[:i]) for i in range(len(widths))]
        def row(cells, bold=False):
            wrapped = [_wrap(str(c), max(6, int(w * 128))) for c, w in zip(cells, widths)]
            h = lh * max(len(x) for x in wrapped) + 0.004
            self.need(h)
            for x, lines in zip(cols, wrapped):
                for i, ln in enumerate(lines):
                    self.fig.text(x, self.y - i * lh, ln, fontsize=size, va="top", color=INK,
                                  fontweight="bold" if bold else "normal")
            self.y -= h
        if head:
            row(head, True)
        for r in rows:
            row(r)
        self.y -= 0.008

    def image(self, path, h=0.3, w=0.86, caption=None):
        if not path or not Path(path).exists():
            return
        self.need(h + 0.01)
        img = self.plt.imread(str(path))
        ax = self.fig.add_axes([0.07 + (0.86 - w) / 2, self.y - h, w, h])
        ax.imshow(img)
        ax.set_axis_off()
        self.y -= h + 0.01
        if caption:
            self.text(caption, 7.5, MUTED)

    def close(self):
        self._foot()
        self.pdf.savefig(self.fig)
        self.plt.close(self.fig)
        self.pdf.close()


def _wrap(text: str, n: int) -> list[str]:
    out, line = [], ""
    for w in str(text).split():
        if len(line) + len(w) + 1 > n and line:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + ([line] if line else [""])


# ------------------------------------------------------------------------------------------------ the build book
def steps(design: Design) -> list[dict]:
    v, N = design.parts["vehicle"], design.numbers
    bat, chg = design.parts.get("battery") or {}, design.parts.get("charger") or {}
    lim = N.get("limited") or {}
    low = min(lim, key=lambda k: lim[k]) if lim else None
    bc, pt = design.chassis.get("bumper_cover", {}), design.chassis.get("pin_tether", {})
    radio = v.get("radio") or "the transmitter"
    S = [{"title": "Unbox and check", "img": "assembly_iso", "parts": [v["name"]],
          "text": [f"Check the box against the maker's contents list: the {v['scale']} {v['drive']} truck, "
                   f"{radio}, and the body pins.",
                   "The transmitter needs AA cells; the maker's page says how many. Fit them now.",
                   "Look under the body for loose screws before the first run: a run in a field shakes them out."]},
         {"title": "Charge the battery", "img": None,
          "parts": [bat.get("name", "battery"), chg.get("name", "charger")],
          "text": [f"Charge the {bat.get('cells', '?')}S pack on the {chg.get('name', 'charger')} in balance mode, on "
                   "a hard surface you can see, and stay with it.",
                   "A puffed, dented or chewed pack is not charged or used again: a chewed lithium cell can burn.",
                   "Store packs out of a dog's reach, in a LiPo bag or a metal box."]},
         {"title": "Print the TPU parts", "img": "bumper_cover",
          "parts": [f"{bc.get('title', 'bumper cover')} x1, {bc.get('mass_g', 0):.0f} g",
                    f"{pt.get('title', 'pin tether')} x{pt.get('qty', 4)}, {pt.get('mass_g', 0):.1f} g each"],
          "text": ["Print in TPU 95A at 100 % infill (the masses here are worked out at 100 %), 0.2 mm layers, "
                   "slow (about 25 mm/s) with the cooling fan low.",
                   f"The bumper cover is {bc.get('width_mm', 0):g} mm wide, {bc.get('depth_mm', 0):.0f} mm deep with "
                   f"{bc.get('crush_mm', 0):g} mm of crush space and {bc.get('edge_r_mm', 0):g} mm rounded edges. "
                   "Print it nose down; it needs no supports.",
                   "Print the tethers flat."]},
         {"title": "Fit the bumper cover", "img": "assembly_front", "parts": ["bumper cover", "4 zip ties"],
          "text": ["Slide the cover over the truck's front bumper, open side to the truck. Bumper sizes aren't "
                   "published, so check the fit first: it should sit square and cover every hard edge at the front.",
                   "If it is loose, add a strip of foam tape inside. If it doesn't fit, scale the STEP to the "
                   "bumper you measure and print again.",
                   "Thread a zip tie through each slot and round the bumper, pull them tight, and cut the tails "
                   "flush so no sharp end sticks out."]},
         {"title": "Fit the pin tethers", "img": "pin_tether", "parts": [f"pin tether x{pt.get('qty', 4)}"],
          "text": ["Push each tether's large ring over a body post, under the body.",
                   "Pass the body pin through the small eye before you pin the body on. A pin that drops out stays "
                   "on its tether instead of in the grass, where a dog can swallow it."]},
         {"title": "Set up the radio and test the failsafe", "img": None, "parts": [radio],
          "text": [f"Set the transmitter's throttle limit to {low}" + (f" ({lim[low]:g} km/h on grass) for every run "
                   "near dogs" if low else "") + ". Full throttle is only for running away from a dog in open space."
                   if low else "This transmitter's throttle limit isn't stated: turn the throttle end-point down as "
                   "far as it goes for runs near dogs.",
                   "Failsafe test, every day before you run: wheels off the ground, throttle on a little, switch the "
                   "transmitter off. The wheels must stop. If they don't, don't run it until the receiver is "
                   "rebound and they do." + ("" if v.get("failsafe") else " The pages read don't say how this "
                   "receiver's failsafe is set, so this test is the only proof."),
                   "Turn the ESC's low-voltage cutoff on for LiPo, as its manual says (the manual wasn't read "
                   "here), so the pack is never run flat."]},
         {"title": "Battery in, body on", "img": "assembly_iso", "parts": [bat.get("name", "battery")],
          "text": ["Strap the pack into its tray so it can't move, plug it in with the truck's switch off, then "
                   "switch on the transmitter first and the truck second.",
                   "Fit the body and pin it with the tethered pins."]},
         {"title": "Field rules", "img": None, "parts": [],
          "text": [f"Start every session at the {low} limit." if low else "Start every session slow.",
                   "Drive away from dogs, never at them, and stop before it reaches people.",
                   f"Full speed on grass is about {N.get('v_field_kmh', 0):g} km/h; at that speed it carries "
                   f"{(N.get('impact') or {}).get('energy_j', 0):.0f} J, enough to hurt a dog."
                   + (f" At the {low} limit it is {(N.get('impact') or {}).get('limited', {}).get('energy_j', 0):.0f}"
                      " J." if low else ""),
                   f"A full pack gives about {(N.get('battery') or {}).get('minutes_full', 0):g} min at full speed, "
                   "more at play speed. Stop when it slows and let the pack cool before charging.",
                   "Check the bumper cover, the ties and the pins after every run, and look for anything a dog "
                   "has chewed."]}]
    return S


def build_book(design: Design, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    rd = Path(design.files.get("render_iso", "")).parent
    v = design.parts["vehicle"]
    d = Doc(out / "build_book.pdf", f"Build book: {v['name']}")
    d.h1("Build book")
    d.text(f"{design.spec.request}", 10, MUTED)
    d.text(f"The design: {v['name']}, with a printed TPU bumper cover and pin tethers. "
           f"{len(steps(design))} steps.", 10)
    d.image(rd / "assembly_iso.png", 0.42, 0.8, CAPTION)
    for i, s in enumerate(steps(design), 1):
        d.new()
        d.h1(f"{i}  {s['title']}")
        if s["parts"]:
            d.text("You need: " + "; ".join(s["parts"]), 9, MUTED)
        if s.get("img"):
            d.image(rd / f"{s['img']}.png", 0.36, 0.7, CAPTION if s["img"].startswith("assembly") else None)
        for t in s["text"]:
            d.bullet(t)
    d.close()
    design.files["build_book"] = str(out / "build_book.pdf")
    return out / "build_book.pdf"


# ------------------------------------------------------------------------------------------------ wiring, radio
def setup_sheets(design: Design, out: Path) -> None:
    v = design.parts["vehicle"]
    bat = design.parts.get("battery") or {}
    N = design.numbers
    lim = N.get("limited") or {}
    (out / "wiring.md").write_text(
        "# Wiring\n\n"
        f"The {v['name']} comes wired: the ESC ({v.get('esc', 'in the box')}), the motor ({v['motor']}), the "
        f"steering servo and the receiver ({v.get('radio', 'in the box')}) are connected at the factory.\n\n"
        f"The one connection you make is the battery: {bat.get('name', 'the pack')} plugs into the ESC's "
        f"{bat.get('connector', (v.get('battery_need') or {}).get('connector', ''))} lead.\n\n"
        "```\nbattery (" + f"{bat.get('cells', '?')}S {bat.get('mah', '?')} mAh, "
        f"{bat.get('connector', '')})" + " ── ESC ── motor (3 phase wires, pre-wired)\n"
        "                                ESC ── receiver (throttle channel, pre-wired)\n"
        "                           receiver ── steering servo (pre-wired)\n```\n\n"
        f"Current at full speed on grass: about {(N.get('battery') or {}).get('amps_full', 0):g} A "
        "(worked out from the wheel power, with 70 % battery-to-wheel efficiency).\n", encoding="utf-8")
    low = min(lim, key=lambda k: lim[k]) if lim else None
    (out / "radio_setup.md").write_text(
        "# Radio and ESC set-up sheet\n\n"
        "No firmware to flash: this vehicle runs the maker's ESC and receiver as they come. Set these before the "
        "first run near dogs.\n\n"
        "| Setting | Value | Why |\n|---|---|---|\n"
        + (f"| Throttle limit | {low} | {lim[low]:g} km/h on grass for play near dogs |\n" if low else
           "| Throttle end-point | as low as it goes | no throttle limit is stated for this transmitter |\n")
        + "| Full throttle | only to run away from a dog in open space | "
          f"{N.get('v_field_kmh', 0):g} km/h on grass, {(N.get('impact') or {}).get('energy_j', 0):.0f} J |\n"
          "| Failsafe | wheels stop with the transmitter off | test it every day (build book step 6) |\n"
          "| ESC low-voltage cutoff | on, for LiPo | per the ESC manual (not read here) |\n"
        + "\nThe throttle-limited speed is taken as the limit times the full top speed: a limit scales the motor's "
          "top speed, and at the top end the truck runs close to it.\n", encoding="utf-8")
    design.files["wiring_md"] = str(out / "wiring.md")
    design.files["radio_setup_md"] = str(out / "radio_setup.md")


# ------------------------------------------------------------------------------------------------ the report
def _assumption_rows(cat_a: dict) -> list[list[str]]:
    return [[k, f"{v['value']:g}", v["why"]] for k, v in cat_a.items()]


def report(design: Design, designs: dict, ledger, out: Path) -> None:
    from .spec import catalog
    cat = catalog()
    v, N, sp = design.parts["vehicle"], design.numbers, design.spec
    feasible = not design.failed
    imp = N.get("impact") or {}
    lim = N.get("limited") or {}
    bat = N.get("battery") or {}
    calcs = sorted({e["calc"] for e in ledger.events if e.get("kind") == "calc" and e.get("calc")})
    md = [f"# {sp.request[:1].upper() + sp.request[1:]}", "",
          (f"**The design:** {v['name']}, bought ready to run, with a printed TPU bumper "
           f"cover and pin tethers. ${design.cost():.2f} for everything, "
           f"{N.get('v_field_kmh', 0):g} km/h on grass against the {sp.min_speed_kmh:g} km/h target."
           if feasible else "**No vehicle in the catalog meets every requirement.** The closest is "
           f"{v['name']}; `requirements_not_met.md` says what each one misses."), "",
          "## What was asked", "",
          f"- Request: \"{sp.request}\"",
          f"- Read as: a {sp.kind}, {sp.control} control, {sp.terrain} ({sp.grass_mm:g} mm grass), "
          + (f"faster than {sp.outrun}s: at least {sp.min_speed_kmh:g} km/h ({sp.speed_basis})"
             if sp.min_speed_kmh else "no speed asked for"),
          f"- Budget: " + (f"${sp.budget_usd:g}" if sp.budget_usd else
                           "none given, so the rule is the cheapest design that meets every requirement"),
          *[f"- {n}" for n in sp.notes], "",
          "## Every vehicle checked", "",
          "| Vehicle | Whole bill | Grass speed | Result |", "|---|---|---|---|"]
    for c in N.get("candidates", []):
        res = "chosen" if c["chosen"] and feasible else ("passes" if not c["failed"] else
                                                         "fails: " + ", ".join(f["id"] for f in c["failed"]))
        price = (f"${c['cost_usd']:.2f}" if c["priced"] else
                 (f"{c['currency']} {c['list_price']:.2f} for the vehicle; no US price read" if c["currency"] != "USD"
                  else f"${c['cost_usd']:.2f} so far; missing " + ", ".join(g for g in c["price_gaps"]
                                                                        if "assumed" not in g)))
        md.append(f"| {c['name']} | {price}"
                  + f" | {c['v_field_kmh'] if c['v_field_kmh'] is not None else 'not shown'}"
                  + (" km/h" if c["v_field_kmh"] is not None else "") + f" | {res} |")
    md += ["", "Why the others don't do the job:", ""]
    for c in N.get("candidates", []):
        if c["failed"]:
            md.append(f"- **{c['name']}**: " + " ".join(f["message"][:1].upper() + f["message"][1:].rstrip(".") + "." for f in c["failed"]))
    chosen_cost = design.cost() if feasible else None
    own = {"REQ-FIELD": "tyres at least twice the grass height and clearance at least 0.8 times it",
           "DOG-BATTERY": "a hard-case pack"}
    for c in N.get("candidates", []):
        ids = {f["id"] for f in c["failed"]}
        if (feasible and c["failed"] and c["priced"] and c["cost_usd"] < chosen_cost and ids <= set(own)
                and (c["v_field_kmh"] or 0) >= (sp.min_speed_kmh or 0)):
            md += ["", f"The {c['name']} is cheaper and fast enough by the power balance. It loses only on "
                   "Benchwright's own rules, not on a published number: " + "; ".join(own[i] for i in sorted(ids))
                   + ". On short-mown grass with a hard-case pack swapped in, it could do the job for less; that "
                   "swap wasn't priced or checked."]
    md += ["", "## Requirements", "", "| Requirement | Wanted | This design | Met |", "|---|---|---|---|"]
    for r in N.get("requirements", []):
        md.append(f"| {r['label']} | {r['want']} {r['unit']} | "
                  f"{r['measured'] if r['measured'] is not None else 'not shown'} {r['unit']} | "
                  f"{'yes' if r['ok'] else 'no'} |")
    md += ["", "## How the numbers were worked out", "",
           f"- **Speed:** {N.get('speed_basis', '')}. That pavement speed takes {N.get('wheel_power_w', 0):g} W at "
           f"the wheels ({int(100 * N.get('drag_share', 0))} % of it air drag), from `power_motors.wheel_drive_sizing` "
           "and `fluids.drag_force`. The same power on grass (rolling resistance 0.1 against 0.015 on asphalt) "
           f"gives {N.get('v_grass_kmh', 0):g} km/h, solved and then checked with the same two calculators "
           f"({N.get('grass_power_check_w', 0):g} W). Air drag is most of the load at that speed, so the grass speed "
           f"leans on the drag estimate: with half the drag coefficient it is {N.get('v_grass_half_drag_kmh', 0):g} "
           "km/h.",
           f"- **Field:** tyres {N.get('field', {}).get('tyre_mm')} mm against {N.get('field', {}).get('tyre_need_mm')} "
           f"mm needed, clearance {N.get('field', {}).get('clearance_mm')} mm against "
           f"{N.get('field', {}).get('clearance_need_mm')} mm, for {sp.grass_mm:g} mm grass.",
           f"- **Launch:** 0 to {sp.min_speed_kmh:g} km/h in {N.get('launch_s', 0):g} s over "
           f"{N.get('launch_m', 0):g} m at grass grip (`dynamics_vibration.linear_motion_constant_acceleration`).",
           f"- **Turns:** tips at {N.get('tip_g', 0):g} g against 0.6 g of grass grip, so it slides before it rolls "
           "(`dynamics_vibration.tip_over_stability`).",
           f"- **Battery:** about {bat.get('amps_full', 0):g} A at full speed, "
           f"{bat.get('minutes_full', 0):g} min of full speed per pack.",
           f"- **A dog hit:** {imp.get('energy_j', 0):g} J at {imp.get('speed_kmh', 0):g} km/h, about "
           f"{imp.get('force_n', 0) / 1000:.1f} kN through the 25 mm bumper "
           "(`dynamics_vibration.impact_stopping_force`)"
           + (f"; {imp['limited']['energy_j']:g} J at the {imp['limited']['limit']} throttle limit "
              f"({imp['limited']['speed_kmh']:g} km/h)" if imp.get("limited") else "") + ".",
           f"- **Printed parts:** mass from `materials.filament_properties` and "
           "`manufacturing.fdm_part_mass_estimate` at 100 % infill.", "",
           f"{len([e for e in ledger.events if e.get('kind') == 'calc'])} engcalc calculations in all "
           f"({', '.join(calcs)}); `07_calculations/calculations.md` has each with its inputs and formula.", "",
           "## Dog safety", "",
           "- It is a toy fast enough to hurt a dog. Drive it away from dogs, never at them.",
           (f"- At the {min(lim, key=lambda k: lim[k])} throttle limit it does {min(lim.values()):g} km/h on grass, "
            f"slower than the {sp.min_speed_kmh:g} km/h target: it outruns most dogs, not a collie. Full throttle is "
            "needed to stay ahead of the fastest breeds." if lim and min(lim.values()) < (sp.min_speed_kmh or 0)
            else ""),
           "- Hard-case pack, a TPU bumper cover with rounded edges, and body pins on tethers so none is left in "
           "the grass to be swallowed.",
           "- Test the failsafe every day: transmitter off, wheels must stop.", "",
           "## What couldn't be checked", ""]
    gaps = list(N.get("price_gaps", []))
    gaps += ["the gear ratio isn't published, so the speed comes from the maker's claim and a power balance, not "
             "from the motor's kV and the gearing",
             "the maker's claim is for 'optimum conditions'; it is taken down by 0.908, the one ratio of a measured "
             "speed to a claim that was found (WLtoys 144010)",
             "rolling resistance on grass (0.1) has no published source; drag coefficient, grass grip, centre of "
             "mass height and drive efficiency are estimates"]
    b_ = design.parts.get("battery") or {}
    if b_.get("mass_note"):
        gaps.append("the battery's weight: " + b_["mass_note"])
    sold = [b.name.split(",")[0] for b in design.bom if "sold out" in (b.source or "")]
    if sold:
        gaps.append("stock: a shop page read showed sold out for " + "; ".join(sold) + " (see 02_bom/carts.md)")
    if not v.get("failsafe"):
        gaps.append("how the receiver's failsafe behaves isn't stated; the build book's test is the check")
    if "label" in (v.get("size_source") or ""):
        gaps.append("the length and height labels on the spec table were lost when read; 476 mm is taken as the "
                    "length and 207 mm as the height")
    gaps.append("bumper sizes aren't published; the cover is sized from the track, and the build book has you "
                "check the fit")
    md += [f"- {g}" for g in gaps]
    md += ["", "## Assumptions", "", "| Name | Value | Why |", "|---|---|---|",
           *[f"| {a} | {b} | {c} |" for a, b, c in _assumption_rows(cat["assumptions"])], "",
           "## Rules and calculators added for ground vehicles", "",
           "- The request reader for ground vehicles (`ground/spec.py`): kind, control, terrain, what it must "
           "outrun, a dog-speed table, and the speed target as the fastest common breed plus 10 %.",
           "- The no-budget rule: with no budget, the cheapest design that meets every requirement.",
           "- Field rules: tyres at least twice the grass height, clearance at least 0.8 times it.",
           "- Dog rules: hard-case battery (an error if not shown), tethered pins, a soft bumper, a throttle limit "
           "for play, and the impact energy always reported.",
           "- No new engcalc calculators were needed: the existing wheel-drive, drag, motion, tipping and impact "
           "calculators cover it.", ""]
    (out / "report.md").write_text("\n".join(x for x in md if x is not None), encoding="utf-8")
    # the PDF from the same content
    d = Doc(out / "project_report.pdf", "Benchwright project report")
    for line in md:
        if line.startswith("# "):
            d.h1(line[2:])
        elif line.startswith("## "):
            d.h2(line[3:])
            if line == "## Every vehicle checked":
                d.image(Path(design.files.get("render_iso", "")), 0.3, 0.6, CAPTION)
        elif line.startswith("| ---") or line.startswith("|---"):
            continue
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            n = len(cells)
            widths = {4: [0.36, 0.16, 0.14, 0.2], 3: [0.2, 0.08, 0.58]}.get(n, [0.86 / n] * n)
            d.table([], [cells], widths) if not line.startswith("| Vehicle |") and not line.startswith(
                "| Requirement") and not line.startswith("| Name") else d.table(cells, [], widths)
        elif line.startswith("- "):
            d.bullet(line[2:].replace("**", "").replace("`", ""))
        elif line.strip():
            d.text(line.replace("**", "").replace("`", ""))
    d.close()
    design.files["project_report"] = str(out / "project_report.pdf")
    design.files["report_md"] = str(out / "report.md")


# ------------------------------------------------------------------------------------------------ bill and package
def bom_csv(design: Design, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ref", "name", "qty", "unit_price_usd", "total_usd", "mass_g_each", "kind", "source", "note"])
        for b in design.bom:
            w.writerow([b.ref, b.name, b.qty, f"{b.unit_price:.2f}", f"{b.total:.2f}", b.mass_g, b.kind, b.source,
                        b.note])
        w.writerow(["", "total", "", "", f"{design.cost():.2f}", round(design.mass_g()), "", "", ""])


def carts_md(design: Design, path: Path) -> None:
    L = ["# Where to buy", "",
         "These are the shop pages Benchwright read, with the price and stock each showed on the day. It does not "
         "build carts or buy anything: open each shop yourself, check the price and stock, and order there.", "",
         "| Part | Price | Page read (price, stock, date) |", "|---|---|---|"]
    for b in design.bom:
        if b.kind == "buy":
            L.append(f"| {b.name} | {'in the box' if b.note == 'included' else f'${b.unit_price:.2f}'} | {b.source} |")
    L += ["", "TPU filament for the printed parts (about "
          f"{sum(b.mass_g * b.qty for b in design.bom if b.kind == 'print'):.0f} g) and 4 zip ties are counted at "
          "catalog prices.", "",
          "Stock changes daily. If a page showed 'sold out', any shop selling the same part number works.", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def _cp(src, dst: Path) -> None:
    if not src or not Path(src).exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if Path(src).is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)


def package(design: Design, events: list[dict], out: Path, name: str | None = None) -> dict:
    from ..package import FOLDERS, _models, slug
    name = name or f"benchwright_{slug(design.spec.request)}"
    root = out / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    w = root / "01_writeup"
    for f in ("project_report.pdf", "report.md", "requirements_not_met.md", "design.json", "variants.json"):
        _cp(out / f, w / f)
    b = root / "02_bom"
    bom_csv(design, b / "bom.csv")
    carts_md(design, b / "carts.md")
    _cp(out / "manual" / "build_book.pdf", root / "03_assembly" / "build_book.pdf")
    for n, p in design.chassis.items():
        _cp(p.get("step"), root / "04_3d" / "step" / Path(p.get("step", "x")).name)
        _cp(p.get("stl"), root / "04_3d" / "stl" / Path(p.get("stl", "x")).name)
    _cp(out / "renders", root / "04_3d" / "renders")
    _cp(out / "wiring.md", root / "05_electronics" / "wiring.md")
    _cp(out / "radio_setup.md", root / "06_firmware" / "radio_setup.md")
    for f in ("calculations.md", "calculations.jsonl", "model_trace.md"):
        _cp(out / f, root / "07_calculations" / f)
    v, N = design.parts["vehicle"], design.numbers
    models = _models(events)
    n_calc = sum(1 for e in events if e.get("kind") == "calc")
    warns = [c for c in design.checks if not c.ok and c.severity != "error"]
    folders = dict(FOLDERS, **{"05_electronics": "wiring: what comes wired and the one plug you connect",
                               "06_firmware": "radio and ESC set-up sheet (no firmware to flash)"})
    L = [f"# {design.spec.request[:1].upper() + design.spec.request[1:]}", "",
         "Designed by Benchwright from that one sentence"
         + (f", with {', '.join(models)} answering the model questions through Lemonade" if models else
            ", with the rule fallbacks answering every model question (no model)") + ".", "",
         "## What came out", "",
         f"- **Vehicle:** {v['name']}, bought ready to run, plus printed TPU dog-safety parts",
         f"- **Cost:** ${design.cost():.2f} for everything ({N.get('selection_rule', '')})",
         f"- **Speed:** {N.get('v_field_kmh', 0):g} km/h on grass against the {design.spec.min_speed_kmh:g} km/h "
         f"target ({design.spec.speed_basis})" if design.spec.min_speed_kmh else "",
         f"- **Mass:** {design.mass_g():.0f} g with the battery",
         f"- **Checks:** {sum(c.ok for c in design.checks)} of {len(design.checks)} pass"
         + (f"; failing: {', '.join(c.id for c in design.failed)}" if design.failed else "")
         + (f"; warnings: {', '.join(c.id for c in warns)}" if warns else ""),
         f"- **Calculations:** {n_calc} engcalc calculations, each with its formula and sources", "",
         "## Folders", "", "| Folder | What's in it |", "|---|---|"]
    for f, what in folders.items():
        if (root / f).exists():
            L.append(f"| `{f}/` | {what} |")
    L += ["", "Start with `01_writeup/project_report.pdf`"
          + (", then `03_assembly/build_book.pdf`." if (root / "03_assembly").exists() else
             " (no build book: a requirement isn't met).") + "", "",
          "**How you check it.** Every part lists its source and every calculation its formula. Confirm each part "
          "against its own listing and datasheet before you order.", ""]
    (root / "00_README.md").write_text("\n".join(x for x in L if x != "" or True), encoding="utf-8")
    z = out / f"{name}.zip"
    if z.exists():
        z.unlink()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                zf.write(p, Path(name) / p.relative_to(root))
    design.files["package_dir"], design.files["package_zip"] = str(root), str(z)
    return {"dir": root, "zip": z}
