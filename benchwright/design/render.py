"""Drawing helpers for renders: a scene is a list of items, each a set of triangles (or a polyline for a wire),
tagged with the assembly step that adds it. Printed parts come from their CadQuery solids; bought parts are simple
stand-ins at their real size. Drawn with matplotlib, flat-shaded from one light.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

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
