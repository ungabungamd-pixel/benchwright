"""Stage 5: review the CAD. Hard geometry checks decide; a vision model's score on the renders is advice.

  REV-BED-*      every printed part fits the printer bed (220 x 220 x 250 mm, the smallest common bed)
  REV-SOLID-*    every printed part is one valid solid
  REV-WALL-*     measured wall thickness: rays from sampled surface points, inward, to the far wall (trimesh);
                 the thinnest 2 % must be at least 3 line widths (1.35 mm)
  REV-FIT-*      every board inside the box has 1 mm or more to the walls and the lid; nothing overlaps
  REV-INT-*      no two placed parts overlap (printed solids and the bought parts' published boxes)
  REV-HOLES-*    each board's mounting holes land on a standoff with the right pilot hole for its screw
  REV-SHAFT      the platter's bore clears the motor shaft with a running fit
  REV-SLOT       the slingshot's band slots clear the band width
  REV-VISION     the vision model's score of the renders (0-10) with the issues it names: a warning, never a pass
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ..render import Item, _box, _cyl, _mesh, draw
from . import housing as HS

VISION_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["score", "issues"],
                 "properties": {"score": {"type": "number", "minimum": 0, "maximum": 10},
                                "issues": {"type": "array", "items": {"type": "string"}, "maxItems": 5}}}
VISION_SYSTEM = ("You review renders of a DIY hardware build drawn in CAD. Score from 0 to 10 how buildable and "
                 "well laid out it looks (parts supported, nothing floating, sensible proportions) and list up to five "
                 "concrete issues you can see. Answer only JSON.")
MIN_WALL = 3 * 0.45


def _rotz(t: np.ndarray, deg: float) -> np.ndarray:
    if not deg:
        return t
    a = math.radians(deg)
    R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    return t @ R.T


def scene(info: dict) -> list[Item]:
    items = []
    for p in info["parts"]:
        t = _mesh(p["shape"].val(), 0.4)
        t = _rotz(t, p.get("rot", 0)) + np.array(p["pos"])
        items.append(Item(p["name"], "printed", p["color"], p["step"], t, tags={"part": p["name"]}))
    for b in info["placed"]:
        L, W, H = b["dims"]
        if b.get("round"):                            # a propeller's swept disc, a motor bell
            t = _cyl(b["pos"][0], b["pos"][1], b["pos"][2], L / 2, H, n=48)
        else:
            t = _rotz(_box(0, 0, 0, L, W, H), b.get("rot", 0)) + np.array(b["pos"])
        items.append(Item(b["name"], "bought", b["color"], b["step"], t, alpha=b.get("alpha", 1.0),
                          tags={"part": b["name"]}))
    return items


def _wall_thickness(shape) -> float | None:
    try:
        import trimesh
    except ImportError:
        return None
    vs, fs = shape.val().tessellate(0.2, 0.2)
    m = trimesh.Trimesh(np.array([[v.x, v.y, v.z] for v in vs]), np.array(fs), process=True)
    if len(m.faces) == 0:
        return None
    rng = np.random.default_rng(7)
    n = min(1500, len(m.faces))
    idx = rng.choice(len(m.faces), n, replace=False)
    pts = m.triangles_center[idx]
    nrm = m.face_normals[idx]
    origins = pts - nrm * 1e-3
    try:
        loc, ray_i, _ = m.ray.intersects_location(origins, -nrm, multiple_hits=False)
    except Exception:
        return None
    if len(loc) == 0:
        return None
    d = np.linalg.norm(loc - origins[ray_i], axis=1)
    d = d[d > 0.05]
    return float(np.percentile(d, 2)) if len(d) else None


def _box_solid(b):
    import cadquery as cq
    L, W, H = b["dims"]
    if b.get("ring"):                                 # a bearing: round (or square) outside, a bore through it
        od, bore, square = b["ring"]
        outer = (cq.Workplane("XY").box(L, W, H, centered=(True, True, False)) if square else
                 cq.Workplane("XY").circle(od / 2).extrude(H))
        return outer.cut(cq.Workplane("XY").circle(bore / 2).extrude(H)).translate(tuple(b["pos"])).val()
    return cq.Workplane("XY").box(L, W, H, centered=(True, True, False)).translate(tuple(b["pos"])).val()


def _placed_solid(p):
    s = p["shape"]
    if p.get("rot"):
        s = s.rotate((0, 0, 0), (0, 0, 1), p["rot"])
    return s.translate(tuple(p["pos"])).val()


def check(ctx, info: dict, subs: list[dict]) -> None:
    d = ctx.design
    for p in info["parts"]:
        bb = sorted(p["bbox_mm"], reverse=True)
        bed = sorted(HS.BED, reverse=True)
        fits = all(a <= b for a, b in zip(bb, bed))
        diag = math.hypot(HS.BED[0], HS.BED[1])
        if not fits and bb[0] <= diag - 10 and bb[1] <= 40 and bb[2] <= HS.BED[2]:
            fits, how = True, "fits diagonally"
        else:
            how = "fits" if fits else "too big"
        d.check(f"REV-BED-{p['name'].upper()}", fits, f"{p['title']}: {p['bbox_mm'][0]:g} x {p['bbox_mm'][1]:g} x "
                f"{p['bbox_mm'][2]:g} mm, {how} on a {HS.BED[0]:g} x {HS.BED[1]:g} x {HS.BED[2]:g} mm bed", "review")
        v = p["shape"].val()
        n_sol = len(p["shape"].solids().vals())
        d.check(f"REV-SOLID-{p['name'].upper()}", v.isValid() and n_sol == 1,
                f"{p['title']}: {n_sol} solid{'s' if n_sol != 1 else ''}, {'valid' if v.isValid() else 'invalid'} B-rep",
                "review")
        wt = _wall_thickness(p["shape"])
        p["wall_measured_mm"] = round(wt, 2) if wt else None
        d.check(f"REV-WALL-{p['name'].upper()}", wt is not None and wt >= MIN_WALL,
                f"{p['title']}: thinnest measured wall {wt:.2f} mm (2nd percentile of {1500} rays) against "
                f"{MIN_WALL:.2f} mm (3 line widths)" if wt else f"{p['title']}: wall thickness could not be measured",
                "review")
    base = info.get("base")
    if base:
        il, iw, ih = base["inner"]
        bad = []
        for b in info["placed"]:
            if b.get("line") is None or b["step"] != 3:
                continue
            L, W, H = b["dims"]
            x, y, z = b["pos"]
            y -= base.get("offset_y", 0.0)
            gx = il / 2 - (abs(x) + L / 2)
            gy = iw / 2 - (abs(y) + W / 2)
            gz = HS.FLOOR + ih - (z + H)
            gap = min(gx, gy, gz)
            if gap < 1.0:
                bad.append(f"{b['name']} ({gap:.1f} mm)")
        d.check("REV-FIT-BOARDS", not bad, "every board inside the box has 1 mm or more to the walls and lid"
                if not bad else "too close to a wall or the lid: " + ", ".join(bad), "review")
        allh = [s for p in info["parts"] for s in p.get("standoffs", [])]
        taped = sorted({s["part"] for s in allh if s.get("screw") is None})
        holes = [s for s in allh if s.get("screw")]
        miss = []
        for so in holes:
            want = HS.FASTENERS.get(so["screw"], HS.FASTENERS["M3"])
            if abs(so["pilot_mm"] - want["tap"]) > 0.05 or so["board_hole_mm"] < want["d"]:
                miss.append(f"{so['part']} hole {so['board_hole_mm']} mm")
        boards = [b for b in info["placed"] if b.get("line") and b["line"].get("mount_holes") and b["step"] == 3
                  and b["name"] not in taped]
        d.check("REV-HOLES", not miss and (bool(holes) or not boards),
                f"{len(holes)} board mounting holes land on standoffs with {holes[0]['screw'] if holes else 'M3'} pilot "
                f"holes ({HS.FASTENERS['M3']['tap']} mm, cadforge fastener table)" if not miss and holes else
                ("no board with published mounting holes; boards sit on the floor on foam tape" if not miss else
                 "holes that do not match their screw: " + ", ".join(miss))
                + (f"; {', '.join(taped)}: holes smaller than any table screw, so it sits on foam tape" if taped else ""),
                "review")
    # interference: printed solids against each other and against the bought boxes
    try:
        sol = [(p["name"], _placed_solid(p)) for p in info["parts"]] + \
              [(b["name"], _box_solid(b)) for b in info["placed"] if not b.get("layout")]
        clash = []
        for i in range(len(sol)):
            for j in range(i + 1, len(sol)):
                a, b = sol[i][1], sol[j][1]
                ba, bb = a.BoundingBox(), b.BoundingBox()
                if (ba.xmax < bb.xmin or bb.xmax < ba.xmin or ba.ymax < bb.ymin or bb.ymax < ba.ymin
                        or ba.zmax < bb.zmin or bb.zmax < ba.zmin):
                    continue
                v = a.intersect(b).Volume()
                if v > 1.0:
                    clash.append(f"{sol[i][0]} / {sol[j][0]} ({v:.0f} mm3)")
        d.check("REV-INT", not clash, "no two placed parts overlap" if not clash else
                "overlap: " + "; ".join(clash[:6]), "review")
        info["interference"] = clash
    except Exception as e:                                   # never stop a run for the check machinery
        d.check("REV-INT", False, f"interference check could not run: {type(e).__name__}", "review", severity="warn")
    plat = next((p for p in info["parts"] if p["name"] == "platter"), None)
    rot = next((s for s in subs if s["block"] == "rotary_axis"), None)
    if plat and rot:
        m = next((p for p in rot["parts"] if p["role"] == "motor"), None)
        sd = HS.K.spec(m["record"], "shaft_d_mm", 5) if m else 5
        gap = (plat["bore_mm"] - sd) / 2
        d.check("REV-SHAFT", 0.05 <= gap <= 0.3, f"platter bore {plat['bore_mm']:.2f} mm on a {sd:g} mm shaft: "
                f"{gap:.2f} mm per side (FDM slip fit 0.10-0.20 mm, cadforge profile)", "review")
    mechanisms_drawn(ctx, info, subs)
    frame = next((p for p in info["parts"] if p["name"] == "frame" and "slot_w_mm" in p), None)
    if frame:
        d.check("REV-SLOT", frame["slot_w_mm"] >= frame["band_w_mm"] + 0.5,
                f"band slots {frame['slot_w_mm']:g} mm for {frame['band_w_mm']:g} mm bands", "review")
        d.check("REV-GAP", frame["gap_mm"] >= 4 * (ctx.spec.value("ammo_mm") or 9.5),
                f"fork gap {frame['gap_mm']:g} mm against 4 x the shot ({4 * (ctx.spec.value('ammo_mm') or 9.5):g} mm)",
                "review")


# blocks whose working part is something printed or built that holds and moves the bought parts: a design that has
# one of these but draws nothing for it is a list of parts, not a build. 'fail' stops verification; 'warn' names it
UNDRAWN = {
    "arm": ("the arm's links and the brackets that hold each joint servo", "fail"),
    "positioner": ("the bracket that holds the servo and the part it turns (a pan-tilt yoke, a flap, a latch)", "fail"),
    "conveyor": ("the belt frame, its rollers and the motor mount", "fail"),
    "linear_actuator": ("the mounts at both ends of the actuator and the part it pushes", "warn"),
    "blinds": ("the roller tube, its end brackets and the motor coupling", "fail"),
    "grip": ("the gripper's jaws and the servo mount", "fail"),
}


def mechanisms_drawn(ctx, info: dict, subs: list[dict]) -> None:
    """REV-CAD-<block>: every block in UNDRAWN has at least one printed or placed part drawn for it; otherwise the
    build has bought parts with nothing designed to hold or move them, and the design says so."""
    d = ctx.design
    drawn = {p.get("sub") for p in info.get("parts", [])} | {b.get("sub") for b in info.get("placed", [])}
    generic = [p["title"] for p in info.get("parts", []) if p.get("title") == "printed base plate"]
    for s in subs:
        if s["block"] not in UNDRAWN:
            continue
        what, sev = UNDRAWN[s["block"]]
        ok = s["name"] in drawn
        d.check(f"REV-CAD-{s['block'].upper()}", ok,
                f"{s['name']}: " + ("drawn" if ok else f"{what} are not designed; the CAD has "
                                    + ("only a flat placeholder base plate" if generic else "no part for it")
                                    + ", so these must be designed by hand before building"),
                "review", **({"severity": "warn"} if sev == "warn" and not ok else {}))


def render(info: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    items = scene(info)
    steps = sorted({i.step for i in items})
    f = {"iso": draw(items, out / "assembly_iso.png", merge=True),
         "front": draw(items, out / "assembly_front.png", elev=10, azim=-90, merge=True),
         "top": draw(items, out / "assembly_top.png", elev=88, azim=-90, merge=True),
         "exploded": draw(items, out / "assembly_exploded.png", explode={s: (k) * 18.0 for k, s in enumerate(steps)},
                          elev=22, merge=True)}
    for p in info["parts"]:
        t = _mesh(p["shape"].val(), 0.25)
        f["part_" + p["name"]] = draw([Item(p["name"], "printed", p["color"], 1, t)], out / f"part_{p['name']}.png",
                                      size=(5, 4))
    return {k: str(v) for k, v in f.items()}


def vision(ctx, llm, renders: dict) -> None:
    d = ctx.design
    if llm is None:
        d.check("REV-VISION", True, "no vision model running: the hard checks above decide", "review", severity="info")
        return
    imgs = [renders[k] for k in ("iso", "exploded") if k in renders]
    m = llm.ask_json("vision", VISION_SYSTEM, "Project: " + ctx.spec.request, VISION_SCHEMA, name="review_vision",
                     images=imgs)
    if isinstance(m, dict) and isinstance(m.get("score"), (int, float)) and 0 <= m["score"] <= 10:
        issues = [str(x)[:160] for x in (m.get("issues") or [])][:5]
        ctx.design.numbers["vision"] = {"score": m["score"], "issues": issues}
        d.check("REV-VISION", m["score"] >= 5, f"vision model scored the renders {m['score']:g}/10"
                + (": " + "; ".join(issues) if issues else ""), "review", severity="warn")
    else:
        d.check("REV-VISION", True, "the vision model gave no usable score; the hard checks decide", "review",
                severity="info")
