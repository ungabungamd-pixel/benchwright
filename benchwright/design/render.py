"""Renders for the report, the optimiser's looks score and the assembly manual.

A scene is a list of items, each a set of triangles (or a polyline for a wire) in the drone frame, tagged with the
assembly step that adds it. Printed parts come from their CadQuery solids; bought parts are simple stand-ins at
their real size (motor bell, prop disc, battery, stack boards). Drawn with matplotlib, flat-shaded from one light.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .chassis import PLATE_T
from .state import Design

PALETTE = {"frame": "#2b2f36", "frame_alt": "#3a4150", "tpu": "#e2553b", "canopy": "#f2b134", "motor": "#9aa3ad",
           "motor_bell": "#c7362f", "prop": "#57b8ff", "battery": "#2f6fd6", "board": "#1f8f4e", "esc": "#252525",
           "fc": "#164d8f", "payload": "#7d5bd6", "tube": "#151515", "gps": "#e9e9e9", "camera": "#ff8a1f",
           "rx": "#d9d9d9"}
WIRE = {"phase": "#f0c419", "battery": "#d7263d", "esc_power": "#d7263d", "feed": "#d7263d", "fc": "#e8e8e8",
        "rx": "#a259ff", "gps": "#22c3a6", "camera": "#ff8a1f", "claw": "#ff5fa2", "claw_power": "#d7263d"}


@dataclass
class Item:
    name: str
    group: str
    color: str
    step: int
    tris: np.ndarray | None = None          # (n, 3, 3)
    line: list | None = None               # polyline for a wire
    width: float = 1.5
    alpha: float = 1.0
    tags: dict = field(default_factory=dict)


def _box(cx, cy, cz, sx, sy, sz) -> np.ndarray:
    x0, x1, y0, y1, z0, z1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz, cz + sz
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]])
    f = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7),
         (2, 7, 3), (3, 7, 4), (3, 4, 0)]
    return np.array([[v[a], v[b], v[c]] for a, b, c in f])


def _cyl(cx, cy, z0, r, h, n=24) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, n + 1)
    tri = []
    for a, b in zip(t, t[1:]):
        p0 = [cx + r * math.cos(a), cy + r * math.sin(a)]
        p1 = [cx + r * math.cos(b), cy + r * math.sin(b)]
        tri += [[[*p0, z0], [*p1, z0], [*p1, z0 + h]], [[*p0, z0], [*p1, z0 + h], [*p0, z0 + h]],
                [[cx, cy, z0 + h], [*p0, z0 + h], [*p1, z0 + h]], [[cx, cy, z0], [*p1, z0], [*p0, z0]]]
    return np.array(tri)


def _disc(cx, cy, z, r, n=36) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, n + 1)
    return np.array([[[cx, cy, z], [cx + r * math.cos(a), cy + r * math.sin(a), z],
                      [cx + r * math.cos(b), cy + r * math.sin(b), z]] for a, b in zip(t, t[1:])])


def _mesh(shape, tol=0.4) -> np.ndarray:
    vs, fs = shape.tessellate(tol, 0.3)
    v = np.array([[p.x, p.y, p.z] for p in vs])
    return v[np.array(fs)]


def _place(tris: np.ndarray, pos, rot_deg) -> np.ndarray:
    a = math.radians(rot_deg)
    R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    return tris @ R.T + np.array(pos)


# step numbers for the manual (and the order things appear in a build)
STEP_FRAME, STEP_ARMS, STEP_BOARD, STEP_ESC, STEP_FC, STEP_MOTORS, STEP_PHASE, STEP_PERIPH, STEP_TOP, \
    STEP_CLAW, STEP_CLAW_WIRE, STEP_BATTERY, STEP_PROPS = range(1, 14)


def item_key(it: Item) -> str:
    """The build book's colour key for a scene item: the printed part's name, the bought part, or the wire group."""
    if it.group == "wire":
        return "wire:" + it.tags.get("group", "")
    return it.tags.get("part", it.group)


def scene(design: Design) -> list[Item]:
    L, P, N = design.layout, design.parts, design.numbers
    items: list[Item] = []
    zb = L["z_bottom_plate"]
    for name, p in design.chassis.items():
        shape = p.get("shape")
        if shape is None:
            continue
        tris = _mesh(shape)
        sleek = getattr(design.spec, "style", "") == "sleek"
        color = {"canopy": "#d9dde3" if sleek else PALETTE["canopy"], "leg": "#2b2f36" if sleek else PALETTE["tpu"],
                 "top_plate": PALETTE["frame_alt"], "jaw": "#ff8a1f", "claw_frame": "#3a4150",
                 "grip_pad": PALETTE["tpu"]}.get(name, PALETTE["frame"])
        step = {"bottom_plate": STEP_FRAME, "arm": STEP_ARMS, "arm_clamp": STEP_ARMS, "motor_mount": STEP_ARMS,
                "leg": STEP_ARMS, "payload_cradle": STEP_FRAME, "top_plate": STEP_TOP, "canopy": STEP_TOP,
                "claw_frame": STEP_CLAW, "jaw": STEP_CLAW, "grip_pad": STEP_CLAW}.get(name, 1)
        for k, pl in enumerate(p["placements"]):
            tags = {"part": name, "index": k}
            if name == "canopy":                            # slides in from the front, so the top plate never hides it
                tags["lift"] = [70.0, 0.0, 4.0]
            items.append(Item(f"{name}", "printed", color, step, _place(tris, pl["pos"], pl["rot"]), tags=tags))
    if N.get("arm_kind") == "tube":
        r0 = L["core_radius_mm"] - 6 + 4
        z = zb + PLATE_T + N["arm_h_mm"] / 2
        od = float(N["arm_tube"].split(" x ")[0])
        for m in L["motors"]:
            rm = math.hypot(m["x"], m["y"]) - 8
            seg = _box((r0 + rm) / 2, 0, z - od / 2, rm - r0, od, od)
            items.append(Item("carbon tube", "tube", PALETTE["tube"], STEP_ARMS, _place(seg, [0, 0, 0], m["angle"]),
                              tags={"part": "arm_tube"}))
    z_arm = zb + PLATE_T + N.get("arm_h_mm", 8)
    mot = P["motor"]
    for m in L["motors"]:
        items.append(Item("motor", "motor", PALETTE["motor_bell"], STEP_MOTORS,
                          _cyl(m["x"], m["y"], z_arm, mot["bell_d_mm"] / 2, mot["height_mm"]), tags={"part": "motor"}))
        rp = P["prop"]["diameter_in"] * 25.4 / 2
        items.append(Item("prop", "prop", PALETTE["prop"], STEP_PROPS,
                          _disc(m["x"], m["y"], z_arm + mot["height_mm"] + 3, rp), alpha=0.28,
                          tags={"part": "prop", "spin": m["spin"]}))
    if design.board:
        bw, bh, bt = design.board["size_mm"]
        items.append(Item("5 V BEC" if design.board.get("kind") == "bought" else "power board", "board", PALETTE["board"], STEP_BOARD,
                          _box(0, 0, design.board["z_mm"], bw, bh, bt), tags={"part": "pcb"}))
    st = L.get("stack", {})
    esc = P["esc"]
    if esc.get("single"):
        for m in L["motors"]:
            a = math.radians(m["angle"])
            r = L["core_half_mm"] + 0.4 * (math.hypot(m["x"], m["y"]) - L["core_half_mm"])
            items.append(Item("ESC", "esc", PALETTE["esc"], STEP_ESC,
                              _place(_box(0, 0, z_arm, 36, 16, 6), [r * math.cos(a), r * math.sin(a), 0], m["angle"]),
                              tags={"part": "esc"}))
    else:
        s = esc["size_mm"]
        items.append(Item("ESC", "esc", PALETTE["esc"], STEP_ESC, _box(0, 0, st.get("esc", zb + 9), s[0], s[1], s[2]),
                          tags={"part": "esc"}))
    fc = P["fc"]
    fs = fc.get("size_mm", [36, 36, 5])
    items.append(Item("flight controller", "fc", PALETTE["fc"], STEP_FC, _box(0, 0, st.get("fc", zb + 18), fs[0], fs[1],
                                                                               fs[2]), tags={"part": "fc"}))
    b = L["battery"]
    items.append(Item("battery", "battery", PALETTE["battery"], STEP_BATTERY,
                      _box(b["x"], b["y"], b["z"], *b["size"]), tags={"part": "battery"}))
    C = L.get("claw") if design.spec.gripper else None
    if C:                       # the claw's bought parts: servo, its UBEC, the downward camera and the rangefinder
        sv = P["servo"]["size_mm"]
        s_ = C["servo"]
        items.append(Item("claw servo", "module", "#1d1d1d", STEP_CLAW,
                          _box(s_["x"], s_["y"], s_["z"] - sv[1] / 2, sv[0], sv[2], sv[1]), tags={"part": "servo"}))
        for key, ref, name, dims, col in (("ubec", "servo_ubec", "servo UBEC", (25, 13, 5), "#2f6fd6"),
                                          ("camera", "down_camera", "downward camera", (14, 14, 12), PALETTE["camera"]),
                                          ("rangefinder", "rangefinder", "rangefinder", (13, 18, 3), "#22c3a6")):
            if key == "ubec" or P.get(ref):
                c_ = C[key]
                items.append(Item(name, "module", col, STEP_CLAW_WIRE, _box(c_["x"], c_["y"], c_["z"] - dims[2], *dims),
                                  tags={"part": ref}))
    if L.get("payload") and not C:
        p = L["payload"]
        items.append(Item("payload", "payload", PALETTE["payload"], STEP_BATTERY,
                          _box(p["x"], p["y"], p["z"], *p["size"]), tags={"part": "payload"}))
    items += hardware_items(design)
    # small bought modules sit where their wires end: receiver and GPS puck (the camera is the payload)
    dims = {"rx": ((20, 14, 4), "#1fa2ff"), "gps": ((25, 25, 8), "#2ec27e")}
    for w in design.harness.get("wires", []):
        if w["group"] in dims and w.get("path"):
            (sx, sy, sz), col = dims[w["group"]]
            x, y, z = w["path"][-1]
            items.append(Item(w["group"], "module", col, STEP_PERIPH, _box(x, y, z, sx, sy, sz),
                              tags={"part": w["group"]}))
    for w in design.harness.get("wires", []):
        step = {"phase": STEP_PHASE, "battery": STEP_ESC, "esc_power": STEP_ESC, "feed": STEP_ESC, "fc": STEP_FC,
                "rx": STEP_PERIPH, "gps": STEP_PERIPH, "camera": STEP_PERIPH, "claw": STEP_CLAW_WIRE,
                "claw_power": STEP_CLAW_WIRE}.get(w["group"], STEP_PERIPH)
        items.append(Item(w["name"], "wire", WIRE.get(w["group"], "#cccccc"), step, line=w["path"],
                          width=max(1.0, w["od_mm"] * 0.9), tags={"group": w["group"], "awg": w["awg"]}))
    return items


def _rot_z(tris: np.ndarray, ang: float, about) -> np.ndarray:
    c, s = math.cos(ang), math.sin(ang)
    Rm = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    p = np.array(about)
    return (tris - p) @ Rm.T + p


def hardware_items(design: Design) -> list[Item]:
    """Every screw, nut, standoff, spacer, grommet, tie, sleeve, strap, plug and capacitor, where it goes."""
    from . import fasteners as FS
    out: list[Item] = []
    for f in FS.plan(design):
        x, y, z = f["pos"]
        ax = f["axis"]
        d, ln = f["size"]
        k = f["kind"]
        up = ax[2] >= 0
        if k == "screw":
            hh = 1.65 if "button" in f["label"] else 3.0
            if ax[2] != 0:
                head = _cyl(x, y, z if up else z - hh, d / 2, hh, 12)
                shaft = _cyl(x, y, z - ln if up else z, 1.5, ln, 8)
                t = np.concatenate([head, shaft])
            else:
                t = _rot_z(_box(x + ax[0] * ln / 2, y + ax[1] * ln / 2, z - 1.5, ln, 3, 3),
                           math.atan2(ax[1], ax[0]), (x + ax[0] * ln / 2, y + ax[1] * ln / 2, z))
        elif k == "nut":
            t = _cyl(x, y, z if up else z - ln, d / 2, ln, 6)
        elif k in ("standoff", "spacer", "grommet"):
            t = _cyl(x, y, z, d / 2, ln, 6 if k == "standoff" else 14)
        elif k == "tie":
            ang = math.atan2(ax[1], ax[0])
            w, h = d, ln
            parts = [_box(x, y + w / 2, z - h / 2, 2.5, 1.0, h), _box(x, y - w / 2, z - h / 2, 2.5, 1.0, h),
                     _box(x, y, z + h / 2 - 1, 2.5, w, 1.0), _box(x, y, z - h / 2, 2.5, w, 1.0),
                     _box(x, y + w / 2 + 1.5, z + h / 2 - 3, 3.0, 3.0, 3.0)]
            t = _rot_z(np.concatenate(parts), ang, (x, y, z))
        elif k == "shrink":
            ang = math.atan2(ax[1], ax[0])
            t = _rot_z(_box(x, y, z - d / 2, ln, d, d), ang, (x, y, z))
        elif k == "xt60":
            t = _box(x, y, z - ln / 2, d, ln * 1.9, ln)
        elif k == "cap":
            t = _cyl(x, y, z, d / 2, ln * 0.75, 16)
        elif k == "strap":
            w, h = d, ln
            t = np.concatenate([_box(x, y + w / 2, z - 2, 20, 1.2, h), _box(x, y - w / 2, z - 2, 20, 1.2, h),
                                _box(x, y, z + h - 2.6, 20, w, 1.2), _box(x, y, z - 2.6, 20, w, 1.2)])
        else:
            t = _box(x, y, z, d, d, ln)
        lift = [c * 26.0 for c in ax] if k not in ("strap", "tie", "shrink") else [0, 0, 26.0]
        out.append(Item(f["label"], "hw", f["color"], f["step"], t,
                        tags={"part": "hw:" + f["id"], "lift": lift, "note": f["note"], "kind": k}))
    return out


def _shade(tris: np.ndarray, color: str, alpha: float) -> np.ndarray:
    from matplotlib.colors import to_rgb
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    ln[ln == 0] = 1
    n = n / ln
    light = np.array([0.35, -0.45, 0.82])
    k = 0.45 + 0.55 * np.abs(n @ light)
    rgb = np.clip(np.array(to_rgb(color))[None, :] * k[:, None], 0, 1)
    return np.concatenate([rgb, np.full((len(k), 1), alpha)], axis=1)


def draw(items: list[Item], path: Path | None = None, *, elev=28, azim=-58, highlight: set | None = None,
         ghost: set | None = None, explode: dict | None = None, ax=None, size=(8, 6), bg="#ffffff",
         dpi=130, title: str | None = None, zoom: float = 1.45, wire_scale: float = 1.0, recolor=None,
         focus: tuple | None = None, explode_only=None, xray=None, merge: bool = False):
    """highlight: steps drawn in full colour; ghost: steps drawn faded (already built); others skipped.
    With both None, everything is drawn in colour. explode: step -> z offset in mm. recolor(item) -> colour or
    None overrides an item's colour (the build book gives each step's new parts their own colours)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
    own = ax is None
    if own:
        fig = plt.figure(figsize=size, dpi=dpi, facecolor=bg)
        ax = fig.add_subplot(111, projection="3d", facecolor=bg)
    pts = []
    merged_t, merged_c = [], []
    for it in items:
        if highlight is not None or ghost is not None:
            if highlight is not None and it.step in highlight:
                fade = False
            elif ghost is not None and it.step in ghost:
                fade = True
            else:
                continue
        else:
            fade = False
        dz = (explode or {}).get(it.step, 0.0) if (explode_only is None or explode_only(it)) else 0.0
        off = np.array(it.tags["lift"]) * (abs(dz) / 22.0) if dz and "lift" in it.tags else np.array([0, 0, dz])
        col = (recolor(it) if recolor else None) or it.color
        if it.tris is not None:
            t = it.tris + off
            if focus is not None:                     # drop triangles wholly outside the view box (close-ups)
                lo, hi = np.array(focus[0]) - focus[1] * 1.15, np.array(focus[0]) + focus[1] * 1.15
                keep = np.all(t.max(1) >= lo, axis=1) & np.all(t.min(1) <= hi, axis=1)
                if not keep.any():
                    continue
                t = t[keep]
            see = (xray(it) or 1.0) if (xray and not fade) else 1.0
            fc = _shade(t, "#c9ced6" if fade else col, (0.35 if fade else see) * it.alpha)
            if merge:                                 # one collection for every part: faces sort by depth together
                merged_t.append(t)
                merged_c.append(fc)
            else:
                pc = Poly3DCollection(t, facecolors=fc, edgecolors="none", linewidths=0)
                ax.add_collection3d(pc)
            pts.append(t.reshape(-1, 3))
        elif it.line:
            ln = np.array(it.line)                    # wires stay on their routes; parts lift around them
            segs = np.stack([ln[:-1], ln[1:]], axis=1)
            ax.add_collection3d(Line3DCollection(segs, colors="#c9ced6" if fade else col,
                                                 linewidths=it.width * (1 if fade else wire_scale),
                                                 alpha=0.5 if fade else 1.0))
            pts.append(ln)
    if merged_t:
        ax.add_collection3d(Poly3DCollection(np.concatenate(merged_t), facecolors=np.concatenate(merged_c),
                                             edgecolors="none", linewidths=0))
    if focus is not None:
        mid, r = np.array(focus[0]), focus[1]
        ax.set_xlim(mid[0] - r, mid[0] + r)
        ax.set_ylim(mid[1] - r, mid[1] + r)
        ax.set_zlim(mid[2] - r, mid[2] + r)
    elif pts:
        a = np.concatenate(pts)
        mid = (a.max(0) + a.min(0)) / 2
        r = (a.max(0) - a.min(0)).max() / 2 * 0.95
        ax.set_xlim(mid[0] - r, mid[0] + r)
        ax.set_ylim(mid[1] - r, mid[1] + r)
        ax.set_zlim(mid[2] - r, mid[2] + r)
    ax.set_box_aspect((1, 1, 1), zoom=zoom)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    if title:
        ax.set_title(title, fontsize=13, fontweight="bold")
    if own:
        fig.subplots_adjust(0, 0, 1, 1)
        if path:
            fig.savefig(path, facecolor=bg)
            plt.close(fig)
            return path
        return fig
    return ax


def render_all(design: Design, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    items = scene(design)
    files = {"iso": draw(items, out_dir / "assembly_iso.png"),
             "top": draw(items, out_dir / "assembly_top.png", elev=88, azim=-90),
             "side": draw(items, out_dir / "assembly_side.png", elev=4, azim=-90),
             "exploded": draw(items, out_dir / "assembly_exploded.png",
                              explode={s: (s - 1) * 14.0 for s in range(1, 14)}, elev=22)}
    files = {k: str(v) for k, v in files.items()}
    design.files.update({f"render_{k}": v for k, v in files.items()})
    return files
