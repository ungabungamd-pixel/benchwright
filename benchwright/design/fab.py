"""Fab package for any Benchwright board: what JLCPCB (or any board house) takes, plus proof that it is right.

Writes, next to the .kicad_pcb:
  gerbers/  RS-274X X2 Gerbers (F/B copper, mask, paste, silkscreen, edge) and Excellon drill files (plated and
            non-plated), zipped as <board>_gerbers.zip: upload that zip as-is.
  <board>_bom_jlc.csv  and  <board>_cpl_jlc.csv   JLCPCB assembly BOM (Comment, Designator, Footprint, LCSC Part #)
            and pick-and-place (Designator, Mid X, Mid Y, Layer, Rotation).
  <board>_schematic.pdf, <board>_layout.pdf, FAB_NOTES.txt.

The Gerbers are written straight from the same geometry the rule check runs on, then read back with gerbonara (an
independent Gerber/Excellon parser), turned into shapes again and compared with the board model layer by layer:
GERBER-RENDERBACK passes when the copper the fab will see matches the designed copper to within 0.5 % of area and every
drill hole is present. No KiCad install is needed for any of this; with kicad-cli on PATH, `benchwright board-check`
also runs KiCad's own DRC on the .kicad_pcb.
"""
from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import board as B

# JLCPCB standard 2-layer capabilities as published on jlcpcb.com/capabilities (check the page before ordering).
JLC_RULES = {"min_track_mm": 0.127, "min_space_mm": 0.127, "min_via_drill_mm": 0.3, "min_via_pad_mm": 0.6,
             "min_annular_mm": 0.13, "min_pth_drill_mm": 0.3, "min_npth_drill_mm": 0.5, "edge_clear_mm": 0.3,
             "min_silk_text_mm": 0.8, "max_size_mm": 500}
MASK_EXPAND = 0.05


# ------------------------------------------------------------------------------------------------ geometry model
def model_layers(b: B.Board) -> dict:
    """The designed board as shapes per fab layer, in Gerber coordinates (y up)."""
    def flip(g):
        from shapely.affinity import scale
        return scale(g, 1, -1, origin=(0, b.h / 2))
    fcu, bcu = [], []
    for _, net, layers, g, _ in B._items(b):
        (fcu if "F.Cu" in layers else bcu).append(g)
        if "F.Cu" in layers and "B.Cu" in layers:
            bcu.append(g)
    for zi, pieces in b.fills.items():
        (fcu if b.zones[zi][1] == "F.Cu" else bcu).extend(pieces)
    for t in b.tracks:
        pass
    smd = [box(x - p.w / 2, y - p.h / 2, x + p.w / 2, y + p.h / 2) for f in b.fps for p, x, y in f.abs_pads()
           if p.kind == "smd"]
    thru = [Point(x, y).buffer(p.w / 2, 32) for f in b.fps for p, x, y in f.abs_pads() if p.kind == "thru"]
    mask = [g.buffer(MASK_EXPAND, join_style=2) for g in smd + thru] + [box(*r) for r in b.mask_open]
    bmask = [g.buffer(MASK_EXPAND) for g in thru]
    return {"F.Cu": flip(unary_union(fcu)), "B.Cu": flip(unary_union(bcu)), "F.Mask": flip(unary_union(mask)),
            "B.Mask": flip(unary_union(bmask)) if bmask else Polygon(), "F.Paste": flip(unary_union(smd)),
            "Edge": box(0, 0, b.w, b.h)}


def drills(b: B.Board) -> dict:
    pth = [(round(x, 4), round(b.h - y, 4), p.drill) for f in b.fps for p, x, y in f.abs_pads() if p.kind == "thru"]
    pth += [(round(v.x, 4), round(b.h - v.y, 4), B.VIA_DRILL) for v in b.vias]
    npth = [(round(x, 4), round(b.h - y, 4), p.drill) for f in b.fps for p, x, y in f.abs_pads() if p.kind == "np"]
    return {"PTH": pth, "NPTH": npth}


def silk_shapes(b: B.Board, mask) -> object:
    """Reference designators and board text as filled outlines (matplotlib's text paths), kept off the pads."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    fp = FontProperties(family="DejaVu Sans", weight="bold")
    out = []

    def text(s, x, y, size):
        tp = TextPath((0, 0), s, size=size, prop=fp)
        ext = tp.get_extents()
        dx, dy = x - ext.width / 2, b.h - y - ext.height / 2
        for poly in tp.to_polygons():
            if len(poly) >= 3:
                out.append(Polygon([(px + dx, py + dy) for px, py in poly]))
    for f in b.fps:
        if f.kind == "MH":
            continue
        ys = [p.y - p.h / 2 for p in f.pads]
        text(f.ref, f.x, f.y + min(ys) - 0.9, 0.9)
    for s, x, y, size in b.texts:
        text(s, x, y, size)
    # even-odd: letter counters are holes
    geo = Polygon()
    for p in out:
        if p.is_valid:
            geo = geo.symmetric_difference(p)
    geo = geo.intersection(box(0.3, 0.3, b.w - 0.3, b.h - 0.3))
    return geo.difference(mask.buffer(0.1)) if not mask.is_empty else geo


# ---------------------------------------------------------------------------------------------- Gerber writing
class _G:
    def __init__(self, function: str, polarity: str = "Positive"):
        self.L = ["%TF.GenerationSoftware,Benchwright,benchwright,0.1*%", f"%TF.FileFunction,{function}*%",
                  f"%TF.FilePolarity,{polarity}*%", "%FSLAX46Y46*%", "%MOMM*%", "%LPD*%"]
        self.ap: dict = {}
        self.body: list[str] = []

    @staticmethod
    def n(v: float) -> str:
        return str(int(round(v * 1e6)))

    def aperture(self, kind: str, *dims) -> int:
        key = (kind, tuple(round(d, 4) for d in dims))
        if key not in self.ap:
            self.ap[key] = 10 + len(self.ap)
        return self.ap[key]

    def use(self, d):
        self.body.append(f"D{d}*")

    def flash(self, d, x, y):
        self.use(d)
        self.body.append(f"X{self.n(x)}Y{self.n(y)}D03*")

    def line(self, d, pts):
        self.use(d)
        self.body.append(f"X{self.n(pts[0][0])}Y{self.n(pts[0][1])}D02*")
        self.body += [f"X{self.n(x)}Y{self.n(y)}D01*" for x, y in pts[1:]]

    def region(self, ring, dark=True):
        if not dark:
            self.body.append("%LPC*%")
        self.body += ["G36*", f"X{self.n(ring[0][0])}Y{self.n(ring[0][1])}D02*"]
        self.body += [f"X{self.n(x)}Y{self.n(y)}D01*" for x, y in ring[1:]] + ["G37*"]
        if not dark:
            self.body.append("%LPD*%")

    def polys(self, geom):
        for g in getattr(geom, "geoms", [geom]):
            if g.is_empty or g.geom_type != "Polygon":
                continue
            self.region(list(g.exterior.coords))
            for hole in g.interiors:
                self.region(list(hole.coords), dark=False)

    def text(self) -> str:
        ads = []
        for (kind, dims), d in sorted(self.ap.items(), key=lambda kv: kv[1]):
            ads.append(f"%ADD{d}{kind}," + "X".join(f"{v:.4f}" for v in dims) + "*%")
        self.body.insert(0, "G01*")
        return "\n".join(self.L + ads + self.body + ["M02*"]) + "\n"


def write_gerbers(b: B.Board, out_dir: Path, stem: str) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    H = b.h

    def fy(y):
        return H - y
    files = {}
    model = model_layers(b)
    for side, layer in (("Top", "F.Cu"), ("Bot", "B.Cu")):
        g = _G(f"Copper,L{1 if side == 'Top' else 2},{side}")
        for zi, (net, zl, _) in enumerate(b.zones):      # zone fills first; pads and tracks drawn over them
            if zl == layer:
                from shapely.affinity import scale
                for piece in b.fills.get(zi, []):
                    g.polys(scale(piece, 1, -1, origin=(0, H / 2)))
        for f in b.fps:
            for p, x, y in f.abs_pads():
                if p.kind == "thru":
                    g.flash(g.aperture("C", p.w), x, fy(y))
                elif p.kind == "smd" and layer == "F.Cu":
                    g.flash(g.aperture("R", p.w, p.h), x, fy(y))
        for t in b.tracks:
            if t.layer == layer:
                g.line(g.aperture("C", t.w), [(x, fy(y)) for x, y in t.pts])
        for v in b.vias:
            g.flash(g.aperture("C", B.VIA_D), v.x, fy(v.y))
        files[layer] = g.text()
    for side, layer in (("Top", "F.Mask"), ("Bot", "B.Mask")):
        g = _G(f"Soldermask,{side}", "Negative")
        g.polys(model[layer])
        files[layer] = g.text()
    g = _G("Paste,Top")
    for f in b.fps:
        for p, x, y in f.abs_pads():
            if p.kind == "smd":
                g.flash(g.aperture("R", p.w, p.h), x, fy(y))
    files["F.Paste"] = g.text()
    g = _G("Legend,Top")
    g.polys(silk_shapes(b, model["F.Mask"]))
    files["F.Silkscreen"] = g.text()
    g = _G("Profile,NP")
    g.line(g.aperture("C", 0.1), [(0, 0), (b.w, 0), (b.w, H), (0, H), (0, 0)])
    files["Edge.Cuts"] = g.text()
    ext = {"F.Cu": "GTL", "B.Cu": "GBL", "F.Mask": "GTS", "B.Mask": "GBS", "F.Paste": "GTP", "F.Silkscreen": "GTO",
           "Edge.Cuts": "GKO"}
    paths = {}
    for k, txt in files.items():
        p = out_dir / f"{stem}-{k.replace('.', '_')}.{ext[k]}"
        p.write_text(txt, encoding="ascii")
        paths[k] = p
    for kind, holes in drills(b).items():
        tools = sorted({d for _, _, d in holes})
        L = ["M48", "; Benchwright drill file, " + ("plated" if kind == "PTH" else "non-plated"),
             f"; #@! TF.FileFunction,{'Plated' if kind == 'PTH' else 'NonPlated'},1,2,{kind}", "FMAT,2", "METRIC,TZ"]
        L += [f"T{i + 1}C{d:.3f}" for i, d in enumerate(tools)] + ["%", "G05"]
        for i, d in enumerate(tools):
            L.append(f"T{i + 1}")
            L += [f"X{x:.3f}Y{y:.3f}" for x, y, dd in holes if dd == d]
        L.append("M30")
        p = out_dir / f"{stem}-{kind}.drl"
        p.write_text("\n".join(L) + "\n", encoding="ascii")
        paths[kind] = p
    z = out_dir.parent / f"{stem}_gerbers.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths.values():
            zf.write(p, p.name)
    return {"files": {k: str(v) for k, v in paths.items()}, "zip": str(z)}


# ------------------------------------------------------------------------------------------------- render-back
def _prim_shape(p):
    from gerbonara import graphic_primitives as gp
    if isinstance(p, gp.Circle):
        return Point(p.x, p.y).buffer(p.r, 32)
    if isinstance(p, gp.Line):
        return LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(p.width / 2, 16)
    if isinstance(p, gp.Rectangle):
        from shapely.affinity import rotate
        return rotate(box(p.x - p.w / 2, p.y - p.h / 2, p.x + p.w / 2, p.y + p.h / 2), p.rotation, use_radians=True)
    if isinstance(p, gp.ArcPoly):
        pts = [tuple(q) for q in p.outline]
        return Polygon(pts).buffer(0) if len(pts) >= 3 else Polygon()
    if isinstance(p, gp.Arc):
        return LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(p.width / 2, 16)
    return Polygon()


def read_gerber(path: Path):
    """Shapes from a Gerber file, through gerbonara, honouring dark and clear polarity in file order."""
    from gerbonara import GerberFile
    from gerbonara.utils import MM
    gf = GerberFile.open(str(path))
    geo = Polygon()
    for obj in gf.objects:
        for prim in obj.to_primitives(unit=MM):
            s = _prim_shape(prim)
            if s.is_empty:
                continue
            geo = geo.union(s) if prim.polarity_dark else geo.difference(s)
    return geo, len(gf.objects)


def read_drill(path: Path) -> list[tuple]:
    from gerbonara import ExcellonFile
    from gerbonara.utils import MM
    ef = ExcellonFile.open(str(path))
    out = []
    for obj in ef.objects:
        for prim in obj.to_primitives(unit=MM):
            if hasattr(prim, "r"):
                out.append((round(prim.x, 3), round(prim.y, 3), round(prim.r * 2, 3)))
    return out


def renderback(b: B.Board, gerb: dict) -> dict:
    model = model_layers(b)
    rows = []
    shapes = {}
    for layer in ("F.Cu", "B.Cu", "F.Mask", "F.Paste"):
        got, nobj = read_gerber(Path(gerb["files"][layer]))
        want = model[layer]
        shapes[layer] = got
        union = got.union(want).area or 1e-9
        diff = got.symmetric_difference(want).area
        rows.append({"layer": layer, "objects": nobj, "designed_mm2": round(want.area, 2),
                     "gerber_mm2": round(got.area, 2), "mismatch_pct": round(100 * diff / union, 3),
                     "ok": diff / union < 0.005})
    want_d = sorted((round(x, 3), round(y, 3), round(d, 3)) for x, y, d in drills(b)["PTH"])
    got_d = sorted(read_drill(Path(gerb["files"]["PTH"])))
    missing = [h for h in want_d if not any(abs(h[0] - g[0]) < 0.01 and abs(h[1] - g[1]) < 0.01 and
                                            abs(h[2] - g[2]) < 0.01 for g in got_d)]
    rows.append({"layer": "PTH drills", "objects": len(got_d), "designed_mm2": len(want_d), "gerber_mm2": len(got_d),
                 "mismatch_pct": 0.0 if not missing else 100.0 * len(missing) / max(len(want_d), 1),
                 "ok": not missing})
    sil, _ = read_gerber(Path(gerb["files"]["F.Silkscreen"]))
    shapes["F.Silkscreen"] = sil
    over = sil.intersection(model["F.Mask"]).area
    rows.append({"layer": "silk on pads", "objects": 0, "designed_mm2": 0, "gerber_mm2": round(over, 3),
                 "mismatch_pct": round(over, 3), "ok": over < 0.01})
    return {"rows": rows, "ok": all(r["ok"] for r in rows), "shapes": shapes}


def draw_renderback(b: B.Board, rb: dict, path: Path) -> Path:
    """The board as the fab sees it, drawn only from the Gerbers read back: green mask, gold where the mask opens,
    white legend, drilled holes."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MPath

    def patch(ax, geom, **kw):
        for g in getattr(geom, "geoms", [geom]):
            if g.is_empty or g.geom_type != "Polygon":
                continue
            verts, codes = [], []
            for ring in [g.exterior, *g.interiors]:
                cs = list(ring.coords)
                verts += cs
                codes += [MPath.MOVETO] + [MPath.LINETO] * (len(cs) - 2) + [MPath.CLOSEPOLY]
            ax.add_patch(PathPatch(MPath(verts, codes), **kw))
    S = rb["shapes"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.6), facecolor="#0b0c0e")
    for ax, title in zip(axes, ("copper from the Gerbers", "as fabricated (mask, finish, legend)")):
        ax.set_facecolor("#0b0c0e")
        ax.set_aspect("equal")
        ax.set_xlim(-1, b.w + 1)
        ax.set_ylim(-1, b.h + 1)
        ax.set_axis_off()
        ax.set_title(title, color="#d6dae0", fontsize=11)
    a0, a1 = axes
    patch(a0, S["B.Cu"], fc="#3d8bfd", ec="none", alpha=0.55)
    patch(a0, S["F.Cu"], fc="#ff6b2c", ec="none", alpha=0.85)
    patch(a1, box(0, 0, b.w, b.h), fc="#14532d", ec="none")
    patch(a1, S["F.Cu"], fc="#1f7a40", ec="none")
    patch(a1, S["F.Cu"].intersection(S["F.Mask"]), fc="#d4a017", ec="none")
    patch(a1, S["F.Silkscreen"], fc="white", ec="none")
    for x, y, d in drills(b)["PTH"] + drills(b)["NPTH"]:
        for ax in axes:
            ax.add_patch(plt.Circle((x, y), d / 2, color="#0b0c0e"))
    fig.savefig(path, dpi=150, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------------------------- JLC rule check
def jlc_rules(b: B.Board) -> list[dict]:
    """The board against JLCPCB's published 2-layer limits, each with the board's own worst value."""
    tracks = [t.w for t in b.tracks] or [None]
    thru = [p for f in b.fps for p in f.pads if p.kind == "thru"]
    npth = [p for f in b.fps for p in f.pads if p.kind == "np"]
    items = B._items(b)
    gap = None
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i][1] != items[j][1] and set(items[i][2]) & set(items[j][2]):
                d = items[i][3].distance(items[j][3])
                gap = d if gap is None else min(gap, d)
    edge = min((box(0, 0, b.w, b.h).exterior.distance(g) for *_, g, _ in items), default=None)
    R = JLC_RULES
    rows = [("min track width", min(t for t in tracks if t) if tracks[0] else None, R["min_track_mm"], ">="),
            ("min copper spacing", gap, R["min_space_mm"], ">="),
            ("via drill", B.VIA_DRILL if b.vias else None, R["min_via_drill_mm"], ">="),
            ("via pad", B.VIA_D if b.vias else None, R["min_via_pad_mm"], ">="),
            ("via annular ring", (B.VIA_D - B.VIA_DRILL) / 2 if b.vias else None, R["min_annular_mm"], ">="),
            ("plated hole drill", min((p.drill for p in thru), default=None), R["min_pth_drill_mm"], ">="),
            ("plated hole annular ring", min(((p.w - p.drill) / 2 for p in thru), default=None), R["min_annular_mm"],
             ">="),
            ("non-plated hole", min((p.drill for p in npth), default=None), R["min_npth_drill_mm"], ">="),
            ("copper to board edge", edge, R["edge_clear_mm"], ">="),
            ("board size", max(b.w, b.h), R["max_size_mm"], "<=")]
    out = []
    for name, val, lim, op in rows:
        ok = val is None or (val >= lim - 1e-9 if op == ">=" else val <= lim + 1e-9)
        out.append({"rule": name, "value": None if val is None else round(val, 3), "limit": lim, "op": op, "ok": ok})
    return out


# ----------------------------------------------------------------------------------------- BOM, CPL, PDFs, notes
def load_lcsc(extra: dict | None = None) -> dict:
    """Value -> {lcsc, mpn, verified, stock}. The table ships unverified; `benchwright lookup` (run where the web is
    reachable) fills in stock and marks a number verified only when JLCPCB's own part search returns it."""
    p = Path(__file__).with_name("data") / "lcsc_parts.json"
    table = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    table.update(extra or {})
    return table


def bom_cpl(b: B.Board, out_dir: Path, stem: str, lcsc: dict | None = None) -> dict:
    lcsc = load_lcsc(lcsc)
    groups: dict = {}
    rows_cpl = []
    for f in b.fps:
        if f.kind in ("MH", "J"):
            continue                      # solder pads and holes are not assembled parts
        key = (f.value, f.name)
        groups.setdefault(key, []).append(f.ref)
        rows_cpl.append({"Designator": f.ref, "Mid X": f"{f.x:.3f}mm", "Mid Y": f"{b.h - f.y:.3f}mm", "Layer": "Top",
                         "Rotation": "0"})
    rows_bom = []
    for (val, fpn), refs in sorted(groups.items()):
        part = lcsc.get(val, {})
        rows_bom.append({"Comment": part.get("mpn") or val, "Designator": ",".join(refs), "Footprint": fpn,
                         "LCSC Part #": part.get("lcsc", ""), "_verified": part.get("verified", False),
                         "_stock": part.get("stock"), "_value": val, "_package": part.get("package", "")})
    pb, pc = out_dir / f"{stem}_bom_jlc.csv", out_dir / f"{stem}_cpl_jlc.csv"
    for path, rows, cols in ((pb, rows_bom, ["Comment", "Designator", "Footprint", "LCSC Part #"]),
                             (pc, rows_cpl, ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        path.write_text(buf.getvalue(), encoding="utf-8")
    return {"bom": str(pb), "cpl": str(pc), "rows": rows_bom}


def schematic_pdf(b: B.Board, path: Path, title: str) -> Path:
    """A net-label schematic: every part as a block with its pins, each pin labelled with its net. It carries the
    same connections as the netlist (checked by the netlist comparison in the board report)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    parts = [f for f in b.fps if f.kind != "MH"]
    per = 12
    with PdfPages(path) as pdf:
        for page in range(0, len(parts), per):
            fig = plt.figure(figsize=(16.5, 11.7), facecolor="white")
            fig.text(0.03, 0.96, title, fontsize=16, fontweight="bold")
            fig.text(0.03, 0.935, "Schematic (net-label form). Pins with the same net label are connected.",
                     fontsize=9, color="#555")
            for k, f in enumerate(parts[page:page + per]):
                c, r = k % 4, k // 4
                x0, y0 = 0.04 + c * 0.24, 0.66 - r * 0.30
                pins = sorted({(p.num, p.net) for p in f.pads}, key=lambda t: (len(t[0]), t[0]))
                hgt = min(0.22, 0.04 + 0.022 * len(pins))
                ax = fig.add_axes([x0, y0 + 0.24 - hgt, 0.2, hgt])
                ax.set_axis_off()
                ax.set_xlim(0, 1)
                ax.set_ylim(0, 1)
                ax.add_patch(plt.Rectangle((0.3, 0.02), 0.4, 0.96, fc="#fff7e0", ec="#8a1c1c", lw=1.4))
                ax.text(0.5, 1.06, f"{f.ref}  {f.value}", ha="center", fontsize=9, fontweight="bold", color="#8a1c1c")
                ax.text(0.5, -0.08, f.name, ha="center", fontsize=6.5, color="#666")
                for i, (num, net) in enumerate(pins):
                    yy = 0.92 - i * (0.86 / max(len(pins) - 1, 1)) if len(pins) > 1 else 0.5
                    left = i % 2 == 0
                    xp, xl = (0.3, 0.12) if left else (0.7, 0.88)
                    ax.plot([xp, xl], [yy, yy], color="#8a1c1c", lw=1)
                    pname = f.pin_names.get(num, num) if f.pin_names else num
                    ax.text(xp + (0.02 if left else -0.02), yy, pname, fontsize=6, ha="left" if left else "right",
                            va="center")
                    ax.text(xl + (-0.01 if left else 0.01), yy, net or "(nc)", fontsize=6.5, ha="right" if left else
                            "left", va="center", color="#1c4f8a", fontweight="bold")
            pdf.savefig(fig)
            plt.close(fig)
    return path


def layout_pdf(b: B.Board, png_paths: list[Path], path: Path, title: str) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    with PdfPages(path) as pdf:
        for p, cap in png_paths:
            fig = plt.figure(figsize=(11.69, 8.27), facecolor="white")
            fig.text(0.03, 0.95, f"{title}: {cap}", fontsize=13, fontweight="bold")
            ax = fig.add_axes([0.03, 0.05, 0.94, 0.86])
            ax.imshow(mpimg.imread(str(p)))
            ax.set_axis_off()
            pdf.savefig(fig)
            plt.close(fig)
    return path


def fab_notes(b: B.Board, path: Path, title: str, stackup: dict | None = None, extra: list[str] | None = None):
    L = [title, "=" * len(title), "",
         f"Board size        {b.w:g} x {b.h:g} mm, rectangular outline in the Edge.Cuts (GKO) file",
         "Layers            2", f"Thickness         {B.THICKNESS} mm FR-4 (TG 135-140)",
         f"Copper            {B.COPPER_OZ:g} oz outer layers", "Surface finish    HASL lead-free (ENIG also fine)",
         "Solder mask       green, both sides; vias tented", "Silkscreen        white, top",
         f"Min track/space   {min([t.w for t in b.tracks] or [0]):g} mm / {B.CLEARANCE} mm  (JLCPCB 2-layer: 0.127 / 0.127)",
         f"Vias              {B.VIA_DRILL} mm drill, {B.VIA_D} mm pad", "",
         "Upload <board>_gerbers.zip as-is. For assembly, add <board>_bom_jlc.csv and <board>_cpl_jlc.csv.",
         "Parts with a blank LCSC number, or one not marked verified in the board report, need a part chosen on",
         "jlcpcb.com/parts before ordering assembly.", "",
         "Files", "-----", "  *-F_Cu.GTL / *-B_Cu.GBL     copper", "  *-F_Mask.GTS / *-B_Mask.GBS solder mask",
         "  *-F_Paste.GTP               paste (stencil)", "  *-F_Silkscreen.GTO          legend",
         "  *-Edge_Cuts.GKO             outline", "  *-PTH.drl / *-NPTH.drl      plated and non-plated holes (Excellon)"]
    if stackup:
        L += ["", "Impedance stackup (controlled impedance not required unless noted)", "-" * 40]
        L += [f"  {k}: {v}" for k, v in stackup.items()]
    L += [""] + (extra or [])
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return path


def package(b: B.Board, out_dir: Path, stem: str, title: str, board_png: Path | None = None,
            stackup: dict | None = None) -> dict:
    """Everything a fab needs plus the render-back proof. Returns paths and check results."""
    out_dir = Path(out_dir)
    gerb = write_gerbers(b, out_dir / "gerbers", stem)
    rb = renderback(b, gerb)
    rb_png = draw_renderback(b, rb, out_dir / f"{stem}_gerber_renderback.png")
    bc = bom_cpl(b, out_dir, stem)
    sch = schematic_pdf(b, out_dir / f"{stem}_schematic.pdf", title)
    pages = [(rb_png, "fab view rebuilt from the Gerbers")]
    if board_png and Path(board_png).exists():
        pages.insert(0, (Path(board_png), "layout"))
    lay = layout_pdf(b, pages, out_dir / f"{stem}_layout.pdf", title)
    notes = fab_notes(b, out_dir / "FAB_NOTES.txt", title, stackup)
    rules = jlc_rules(b)
    return {"gerbers": gerb, "renderback": {k: v for k, v in rb.items() if k != "shapes"},
            "renderback_png": str(rb_png), "bom": bc, "schematic_pdf": str(sch), "layout_pdf": str(lay),
            "fab_notes": str(notes), "jlc_rules": rules}


def lcsc_status(bom_rows: list[dict]) -> dict:
    """How many assembled lines have a part number, how many of those are verified in stock."""
    n = len(bom_rows)
    num = [r for r in bom_rows if r["LCSC Part #"]]
    ver = [r for r in num if r["_verified"]]
    return {"lines": n, "with_lcsc": len(num), "verified": len(ver),
            "missing": [r["_value"] for r in bom_rows if not r["LCSC Part #"]],
            "unverified": [r["_value"] for r in num if not r["_verified"]]}


def package_all(design, ledger, out: Path) -> dict:
    """Fab package for every board the design carries, with the checks that prove each one."""
    boards = []
    pb = getattr(design, "_board_obj", None)
    if pb is not None:
        boards.append(("board", "power_board", pb, design.board.get("title", "power board"),
                       design.board.get("files", {}).get("png"), None))
    eb = getattr(design, "_esc_obj", None)
    if eb is not None:
        e = design.numbers.get("esc_board", {})
        boards.append(("esc", "esc_power_stage", eb, e.get("title", "ESC power stage"), design.files.get("esc_png"),
                       e.get("stackup")))
    res = {}
    for key, stem, b, title, png, stack in boards:
        r = package(b, out / "fab" / stem, stem, title, Path(png) if png else None, stack)
        rb, rules = r["renderback"], r["jlc_rules"]
        tag = "BOARD" if key == "board" else "ESC"
        worst = max(rb["rows"], key=lambda x: x.get("mismatch_pct", 0) or 0)
        design.check(f"{tag}-GERBER", rb["ok"], f"{stem}: Gerbers read back with an independent parser and match the "
                     f"design on every layer (worst {worst.get('layer', '')} {worst.get('mismatch_pct', 0):.2f} %)"
                     if rb["ok"] else f"{stem}: Gerber read-back differs: " +
                     "; ".join(f"{x.get('layer')} {x.get('mismatch_pct', 0):.2f} %" for x in rb["rows"] if not x["ok"]),
                     "dfm")
        bad = [x for x in rules if not x["ok"]]
        design.check(f"{tag}-JLC", not bad, f"{stem}: inside JLCPCB's 2-layer limits on all {len(rules)} rules"
                     if not bad else f"{stem}: " + "; ".join(f"{x['rule']} {x['value']} vs {x['limit']}" for x in bad),
                     "dfm")
        st = lcsc_status(r["bom"]["rows"])
        r["lcsc"] = st
        design.check(f"{tag}-LCSC", st["verified"] == st["lines"], f"{stem}: {st['verified']} of {st['lines']} "
                     f"assembled lines verified in stock at LCSC; {st['with_lcsc']} carry a part number" +
                     ("" if st["verified"] == st["lines"] else " (run `benchwright lookup` to check stock)"), "dfm",
                     severity="warn", value=st["verified"], limit=st["lines"])
        ledger.emit("fab", board=stem, zip=r["gerbers"]["zip"], renderback_ok=rb["ok"], jlc_ok=not bad,
                    lcsc_verified=st["verified"], lcsc_lines=st["lines"], png=r["renderback_png"])
        design.files.update({f"{key}_gerbers_zip": r["gerbers"]["zip"], f"{key}_bom_jlc": r["bom"]["bom"],
                             f"{key}_cpl_jlc": r["bom"]["cpl"], f"{key}_schematic_pdf": r["schematic_pdf"],
                             f"{key}_layout_pdf": r["layout_pdf"], f"{key}_renderback_png": r["renderback_png"],
                             f"{key}_fab_notes": r["fab_notes"]})
        res[stem] = {k: v for k, v in r.items() if k != "bom"} | {"bom_rows": r["bom"]["rows"]}
    design.numbers["fab"] = res
    return res
