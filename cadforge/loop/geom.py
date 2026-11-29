"""Trusted geometry measurement (CadQuery 2.8 / OCP 7.9 / trimesh / manifold3d / shapely) shared by the Phase-1
plumbing engines (run inside cadforge.loop.measure subprocesses) and `cadforge check` (in-process, owner's files).

NEVER imported by code that runs LLM-written scripts: this module only reads shapes (BREP/STEP) and returns plain
numbers. Methods follow CAD_RULES (each function names the rule it serves). Thresholds are passed in by the caller.

Known limits (reported by the callers as method notes, never hidden):
- OCCT 7.9's Python binding exposes no HasErrors() on BRepAlgoAPI_Common; IsDone() + a non-null result is checked
  instead, then the manifold3d mesh fallback, then CHECK-FAIL;
- wall thickness uses trimesh ray thickness only (CAD_RULES FDM-WALL-01 asks for ray AND max_sphere);
- bridge span uses the inscribed-circle proxy (can mistake a cantilever for a bridge, CAD_RULES FDM-BRG-01)."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cadquery as cq
import numpy as np

Mat = list[list[float]]


class CheckFailed(RuntimeError):
    """Neither OCCT nor the mesh fallback could evaluate: the caller records CHECK-FAIL (never a pass)."""


# --------------------------------------------------------------------------------------------- load / transform
def load_brep(path: str | Path) -> cq.Shape:
    return cq.Shape.importBrep(str(path))


def leaf_solids_from_step(path: str | Path) -> list[tuple[str, cq.Solid]]:
    """(name, solid in file/world frame) for every leaf solid. Names come from the STEP assembly tree when present;
    repeated names get a #n suffix. Falls back to importers.importStep (solid_<i>) when the file has no tree."""
    out: list[tuple[str, cq.Solid]] = []
    try:
        asm = cq.Assembly.importStep(str(path))
    except Exception:   # noqa: BLE001 - plain (non-assembly) STEP files
        asm = None

    def walk(a: cq.Assembly, loc: cq.Location | None, prefix: str) -> None:
        loc = a.loc if loc is None else loc * a.loc
        if a.obj is not None:
            shp = a.obj if isinstance(a.obj, cq.Shape) else a.obj.val()
            sols = shp.Solids()
            for i, s in enumerate(sols):
                nm = prefix + a.name + (f"#{i}" if len(sols) > 1 else "")
                out.append((nm, s.moved(loc)))
        for c in a.children:
            walk(c, loc, prefix + a.name + "/")

    if asm is not None:
        walk(asm, None, "")
    if not out:
        wp = cq.importers.importStep(str(path))
        sols = [s for v in wp.vals() for s in (v.Solids() if hasattr(v, "Solids") else [])]
        out = [(f"solid_{i}", s) for i, s in enumerate(sols)]
    seen: dict[str, int] = {}
    uniq = []
    for nm, s in out:
        short = nm.split("/", 1)[1] if "/" in nm else nm      # drop the root assembly name
        k = seen.get(short, 0)
        seen[short] = k + 1
        uniq.append((short if k == 0 else f"{short}#{k}", s))
    return uniq


def location(m: Mat) -> cq.Location:
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    t.SetValues(m[0][0], m[0][1], m[0][2], m[0][3],
                m[1][0], m[1][1], m[1][2], m[1][3],
                m[2][0], m[2][1], m[2][2], m[2][3])
    return cq.Location(t)


def transformed(shape: cq.Shape, m: Mat) -> cq.Shape:
    return shape.moved(location(m))


def bbox(shape: cq.Shape) -> list[list[float]]:
    b = shape.BoundingBox()
    return [[b.xmin, b.ymin, b.zmin], [b.xmax, b.ymax, b.zmax]]


# --------------------------------------------------------------------------------------------- PART-VALID-01
def validity(shape: cq.Shape) -> dict[str, Any]:
    sols = shape.Solids()
    vol = float(sum(s.Volume() for s in sols)) if sols else 0.0
    try:
        valid = bool(shape.isValid())
    except Exception:   # noqa: BLE001
        valid = False
    watertight = None
    if sols:
        try:
            watertight = bool(to_trimesh(shape, tol=0.1).is_watertight)
        except Exception:   # noqa: BLE001
            watertight = None
    return {"valid": valid, "n_solids": len(sols), "volume_mm3": vol, "watertight": watertight,
            "bbox": bbox(shape) if sols else None}


# --------------------------------------------------------------------------------------------- meshes
def to_trimesh(shape: cq.Shape, tol: float = 0.05, ang: float = 0.2):
    import trimesh
    vs, ts = shape.tessellate(tol, ang)
    m = trimesh.Trimesh(np.array([[v.x, v.y, v.z] for v in vs], dtype=float), np.array(ts, dtype=np.int64),
                        process=True)
    m.merge_vertices()
    return m


def _manifold(shape: cq.Shape, tol: float):
    import manifold3d
    m = to_trimesh(shape, tol=tol, ang=0.1)
    mf = manifold3d.Manifold(manifold3d.Mesh(vert_properties=np.asarray(m.vertices, dtype=np.float32),
                                             tri_verts=np.asarray(m.faces, dtype=np.uint32)))
    if mf.status() != manifold3d.Error.NoError:
        raise CheckFailed(f"mesh not manifold: {mf.status()}")
    return mf


# --------------------------------------------------------------------------------------------- ASM-INT-01 / A1
def aabb_overlap(a: list[list[float]], b: list[list[float]], grow: float = 0.0) -> bool:
    return all(a[0][i] - grow <= b[1][i] and b[0][i] - grow <= a[1][i] for i in range(3))


def common_volume(a: cq.Shape, b: cq.Shape, fuzzy: float = 1e-5, mesh_tol: float = 0.01) -> dict[str, Any]:
    """Common volume of two solids. OCCT BRepAlgoAPI_Common (fuzzy, parallel) first; on an exception or a failed
    build, manifold3d at `mesh_tol` (method 'mesh-checked'); both failing raises CheckFailed."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopTools import TopTools_ListOfShape
    occt_err = None
    try:
        op = BRepAlgoAPI_Common()
        la, lb = TopTools_ListOfShape(), TopTools_ListOfShape()
        la.Append(a.wrapped)
        lb.Append(b.wrapped)
        op.SetArguments(la)
        op.SetTools(lb)
        op.SetFuzzyValue(fuzzy)
        op.SetRunParallel(True)
        op.Build()
        if not op.IsDone() or op.Shape().IsNull():
            raise RuntimeError("BRepAlgoAPI_Common not done")
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(op.Shape(), props)
        vol = float(props.Mass())
        res = {"volume_mm3": max(vol, 0.0), "method": "occt", "bbox": None, "centroid": None}
        if vol > 1e-9:
            common = cq.Shape.cast(op.Shape())
            res["bbox"] = bbox(common)
            c = props.CentreOfMass()
            res["centroid"] = [c.X(), c.Y(), c.Z()]
        return res
    except Exception as e:   # noqa: BLE001 - fall back to the mesh boolean
        occt_err = f"{type(e).__name__}: {e}"
    try:
        inter = _manifold(a, mesh_tol) ^ _manifold(b, mesh_tol)
        vol = float(inter.volume())
        res = {"volume_mm3": max(vol, 0.0), "method": "mesh-checked", "occt_error": occt_err,
               "bbox": None, "centroid": None}
        if vol > 1e-9:
            lo, hi = inter.bounding_box()[:3], inter.bounding_box()[3:]
            res["bbox"] = [list(lo), list(hi)]
            res["centroid"] = [(lo[i] + hi[i]) / 2 for i in range(3)]
        return res
    except Exception as e:   # noqa: BLE001
        raise CheckFailed(f"OCCT failed ({occt_err}); mesh fallback failed ({type(e).__name__}: {e})") from e


def min_distance(a: cq.Shape, b: cq.Shape) -> dict[str, Any]:
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    d = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped)
    if not d.IsDone():
        raise CheckFailed("BRepExtrema_DistShapeShape not done")
    p1, p2 = d.PointOnShape1(1), d.PointOnShape2(1)
    return {"d": float(d.Value()), "p1": [p1.X(), p1.Y(), p1.Z()], "p2": [p2.X(), p2.Y(), p2.Z()]}


# --------------------------------------------------------------------------------------------- FDM-OVH-01 / BRG-01
def _regions(mesh, mask: np.ndarray) -> list[np.ndarray]:
    import trimesh
    idx = np.nonzero(mask)[0]
    if len(idx) == 0:
        return []
    sel = np.zeros(len(mesh.faces), dtype=bool)
    sel[idx] = True
    fa = np.asarray(mesh.face_adjacency, dtype=np.int64).reshape(-1, 2)
    adj = [(int(a), int(b)) for a, b in fa[sel[fa[:, 0]] & sel[fa[:, 1]]]]    # both faces selected (vectorized)
    groups = trimesh.graph.connected_components(adj, nodes=idx, min_len=1) if adj else [[i] for i in idx]
    return [np.asarray(sorted(g), dtype=np.int64) for g in groups]


def _region_summary(mesh, g: np.ndarray) -> dict:
    n, c = mesh.face_normals, mesh.triangles_center
    area = float(mesh.area_faces[g].sum())
    w = mesh.area_faces[g] / area if area > 0 else np.full(len(g), 1 / len(g))
    at = (c[g] * w[:, None]).sum(axis=0)
    nz = float((n[g, 2] * w).sum())
    return {"area_mm2": round(area, 3), "at": [round(float(x), 3) for x in at],
            "deg_from_vertical": round(math.degrees(math.asin(max(-1.0, min(1.0, -nz)))), 2)}


def _ceilings(mesh, zmin: float, ceiling_nz: float, bed_eps: float) -> list[tuple[np.ndarray, bool]]:
    """Ceiling regions (n_z < ceiling_nz, above the bed) and whether each is held on two OPPOSITE sides: a boundary
    edge is 'supported' when the neighbouring facet is a wall (|n_z| < 0.3) lying below the ceiling. Supported
    edge midpoints must span directions >= 120 deg apart around the region centroid (CAD_RULES FDM-BRG-01: a ceiling
    held on fewer than 2 opposite sides is judged as an overhang).

    Linear work (SECURITY_TODO #6 re-flag: this was regions x all adjacency edges, plus all pairs of directions per
    region): each adjacency edge is assigned to the region on its one ceiling side once, and 'two directions >= 120
    deg apart' is decided per direction against its nearest neighbour of the opposite direction (sorted)."""
    import bisect
    n, c = mesh.face_normals, mesh.triangles_center
    mask = (n[:, 2] < ceiling_nz) & (c[:, 2] > zmin + bed_eps)
    regions = _regions(mesh, mask)
    if not regions:
        return []
    adj = np.asarray(mesh.face_adjacency, dtype=np.int64).reshape(-1, 2)
    edges = np.asarray(mesh.face_adjacency_edges, dtype=np.int64).reshape(-1, 2)
    verts = mesh.vertices
    label = np.full(len(mesh.faces), -1, dtype=np.int64)
    for k, g in enumerate(regions):
        label[g] = k
    la, lb = label[adj[:, 0]], label[adj[:, 1]]
    a_side = (la >= 0) & (la != lb)          # fa in region la, fb outside it: the neighbour is fb
    b_side = (lb >= 0) & (lb != la)          # fb in region lb, fa outside it: the neighbour is fa
    reg = np.concatenate([la[a_side], lb[b_side]])
    other = np.concatenate([adj[a_side, 1], adj[b_side, 0]])
    eidx = np.concatenate([np.nonzero(a_side)[0], np.nonzero(b_side)[0]])
    czs = [float(c[g, 2].mean()) for g in regions]
    cxys = [c[g, :2].mean(axis=0) for g in regions]
    dirs: list[list[float]] = [[] for _ in regions]
    for k, o, e in zip(reg.tolist(), other.tolist(), eidx.tolist()):
        if abs(n[o, 2]) < 0.3 and c[o, 2] < czs[k] - 1e-3:
            mid = verts[edges[e]].mean(axis=0)[:2] - cxys[k]
            if np.linalg.norm(mid) > 1e-6:
                dirs[k].append(math.atan2(mid[1], mid[0]))
    lim = math.radians(120)

    def opposite_pair(ds: list[float]) -> bool:
        """Some pair of directions >= 120 deg apart: for each direction only the directions nearest to its
        opposite can be farthest from it (the same dd formula as the all-pairs test)."""
        if len(ds) < 2:
            return False
        a = sorted(ds)
        for x in a:
            t = x + math.pi
            if t > math.pi:
                t -= 2 * math.pi
            k = bisect.bisect_left(a, t)
            for y in (a[(k - 1) % len(a)], a[k % len(a)]):
                if abs((x - y + math.pi) % (2 * math.pi) - math.pi) >= lim:
                    return True
        return False
    return [(g, opposite_pair(dirs[k])) for k, g in enumerate(regions)]


def overhang_regions(mesh, max_deg: float = 45.0, z_min: float | None = None, min_area: float = 1.0,
                     ceiling_nz: float = -0.985, bed_eps: float = 0.05) -> list[dict]:
    """CAD_RULES FDM-OVH-01: facets with n_z < -sin(max_deg) (tilted more than max_deg from vertical), not ceilings
    (n_z >= ceiling_nz), centroid above z_min + bed_eps; connected regions with area > min_area. Ceilings NOT held on
    two opposite sides (cantilevered lips) are added as overhang regions (kind 'unsupported_ceiling')."""
    n = mesh.face_normals
    c = mesh.triangles_center
    zmin = float(mesh.bounds[0][2]) if z_min is None else z_min
    lim = -math.sin(math.radians(max_deg)) - 1e-9   # 'more than max_deg': exactly max_deg is printable on every libm
    mask = (n[:, 2] < lim) & (n[:, 2] >= ceiling_nz) & (c[:, 2] > zmin + bed_eps)
    out = []
    for g in _regions(mesh, mask):
        r = _region_summary(mesh, g)
        if r["area_mm2"] > min_area:
            out.append({**r, "kind": "slope"})
    for g, opposite in _ceilings(mesh, zmin, ceiling_nz, bed_eps):
        r = _region_summary(mesh, g)
        if not opposite and r["area_mm2"] > min_area:
            out.append({**r, "kind": "unsupported_ceiling"})
    return sorted(out, key=lambda r: -r["area_mm2"])


def bridge_regions(mesh, z_min: float | None = None, ceiling_nz: float = -0.985, bed_eps: float = 0.05) -> list[dict]:
    """CAD_RULES FDM-BRG-01 proxy: ceilings held on two opposite sides -> XY polygon -> span = 2 x radius of the
    maximum inscribed circle (shapely)."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    zmin = float(mesh.bounds[0][2]) if z_min is None else z_min
    out = []
    for g, opposite in _ceilings(mesh, zmin, ceiling_nz, bed_eps):
        if not opposite:
            continue
        tris = mesh.triangles[g][:, :, :2]
        polys = [Polygon(t) for t in tris]
        poly = unary_union([p for p in polys if p.area > 1e-9]).buffer(1e-4).buffer(-1e-4)
        if poly.is_empty or poly.area < 1e-6:
            continue
        r = float(shapely.maximum_inscribed_circle(poly, tolerance=0.01).length)
        at = mesh.triangles_center[g].mean(axis=0)
        out.append({"span_mm": round(2 * r, 3), "area_mm2": round(float(mesh.area_faces[g].sum()), 3),
                    "at": [round(float(x), 3) for x in at]})
    return sorted(out, key=lambda r: -r["span_mm"])


# --------------------------------------------------------------------------------------------- cylinders / holes
def cylinders(shape: cq.Shape) -> list[dict]:
    """Every cylindrical face: kind 'hole' (concave) or 'boss' (convex), diameter, unit axis, a point on the axis,
    and the face's extent along the axis. Concave = the outward normal points toward the axis."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    out = []
    for f in shape.Faces():
        s = BRepAdaptor_Surface(f.wrapped)
        if s.GetType() != GeomAbs_Cylinder:
            continue
        cyl = s.Cylinder()
        ax = cyl.Axis()
        loc = np.array(ax.Location().Coord())
        d = np.array(ax.Direction().Coord())
        d = d / np.linalg.norm(d)
        u0, u1, v0, v1 = f._uvBounds()
        nrm, pos = f.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        p = np.array(pos.toTuple())
        radial = (p - loc) - d * np.dot(p - loc, d)
        concave = float(np.dot(np.array(nrm.toTuple()), radial)) < 0
        if tuple(d) < (0, 0, 0):
            d = -d
        foot = loc - d * np.dot(loc, d)            # axis point closest to the origin (canonical)
        verts = np.array([v.toTuple() for v in f.Vertices()]) if f.Vertices() else np.array([p])
        ts = (verts - loc) @ d
        out.append({"kind": "hole" if concave else "boss", "d": round(2 * cyl.Radius(), 4),
                    "axis": [round(float(x), 6) for x in d], "point": [round(float(x), 4) for x in foot],
                    "center": [round(float(x), 4) for x in p - radial],
                    "length": round(float(ts.max() - ts.min()) if len(ts) > 1 else abs(v1 - v0), 4)})
    return out


def vertical_cylinders(shape: cq.Shape, kind: str, tol_deg: float = 0.5) -> list[dict]:
    lim = math.cos(math.radians(tol_deg))
    return [c for c in cylinders(shape) if c["kind"] == kind and abs(c["axis"][2]) >= lim]


def section_loops(segs, tol: float = 1e-6) -> list[list[tuple[float, float]]]:
    """Closed XY loops from plane-section segments (n, 2, 3): endpoints are joined when they agree to `tol` mm
    (a section's segment ends are computed per triangle, so they never match bit for bit). Open chains (a
    non-watertight mesh) are dropped."""
    from collections import defaultdict

    def key(p):
        return (round(float(p[0]) / tol), round(float(p[1]) / tol))
    adj: dict = defaultdict(list)
    xy: dict = {}
    for a, b in segs:
        ka, kb = key(a), key(b)
        if ka == kb:
            continue
        adj[ka].append(kb)
        adj[kb].append(ka)
        xy.setdefault(ka, (float(a[0]), float(a[1])))
        xy.setdefault(kb, (float(b[0]), float(b[1])))
    used: set = set()
    loops = []
    for start in list(adj):
        for first in adj[start]:
            if frozenset((start, first)) in used:
                continue
            used.add(frozenset((start, first)))
            ring, cur = [start], first
            while cur != start:
                ring.append(cur)
                nxt = next((n for n in adj[cur] if frozenset((cur, n)) not in used), None)
                if nxt is None:
                    break
                used.add(frozenset((cur, nxt)))
                cur = nxt
            if cur == start and len(ring) >= 3:
                loops.append([xy[k] for k in ring])
    return loops


def mesh_vertical_holes(mesh, n_levels: int = 24, max_mid_levels: int = 400, min_vertices: int = 6,
                        round_tol: float = 0.05, min_area_ratio: float = 0.8, max_segments: int | None = None,
                        stats: dict | None = None) -> list[dict]:
    """FDM-HOLE-01 on a MESH (STL/3MF have no cylinder faces): round vertical holes from horizontal sections.

    Sections are taken at `n_levels` even heights plus every mid-height between distinct vertex z values (so a
    hole through a thin layer is not missed and no section lies on a facet plane). The section segments
    (trimesh.intersections.mesh_plane) are chained into closed loops by their (1e-6 mm) endpoints; a loop inside an ODD
    number of other loops bounds empty space inside material, i.e. it is a hole boundary (even-odd rule). A hole is
    round when its vertices lie on a circle around the loop centroid (radial spread <= round_tol x mean radius;
    tessellation vertices lie ON the true cylinder) and its area is at least min_area_ratio x pi r^2 (a 6-segment
    tessellation passes, a slot or a square does not). d = 2 x mean vertex radius. Holes found at several heights
    are merged by centre and diameter; z_min/z_max give the extent seen. Same output keys as vertical_cylinders
    (d, center, axis) plus method. Geometry errors propagate (the caller turns them into a CHECK-FAIL).

    Bounded work (SECURITY_TODO #6 re-flag): the loop nesting depth comes from one STRtree query per level (the
    same test as `other.buffer(1e-9).contains(point)` for every pair, which was quadratic in the loops of a level),
    and with max_segments the levels stop before the section segments of all levels together would pass it.
    `stats` (if given) gets 'levels', 'levels_done', 'segments' and 'complete' (False: levels above were NOT
    examined, and the caller must report it)."""
    from shapely import STRtree
    from shapely.geometry import Point, Polygon
    from trimesh.intersections import mesh_plane
    st = stats if stats is not None else {}
    st.update(levels=0, levels_done=0, segments=0, complete=True)
    lo, hi = float(mesh.bounds[0][2]), float(mesh.bounds[1][2])
    if hi - lo <= 1e-6:
        return []
    zs = {round(lo + (hi - lo) * (i + 0.5) / n_levels, 6) for i in range(n_levels)}
    vz = np.unique(np.round(np.asarray(mesh.vertices)[:, 2], 5))
    mids = (vz[:-1] + vz[1:]) / 2.0
    if len(mids) > max_mid_levels:
        mids = mids[np.linspace(0, len(mids) - 1, max_mid_levels).astype(int)]
    zs |= {round(float(z), 6) for z in mids}
    levels = [z for z in sorted(zs) if lo < z < hi]
    st["levels"] = len(levels)
    found: list[dict] = []
    for z in levels:
        segs = mesh_plane(mesh, plane_normal=[0.0, 0.0, 1.0], plane_origin=[0.0, 0.0, z])
        n_seg = 0 if segs is None else len(segs)
        if max_segments is not None and st["segments"] + n_seg > max_segments:
            st["complete"] = False
            break
        st["segments"] += n_seg
        st["levels_done"] += 1
        if n_seg == 0:
            continue
        loops = [Polygon(r) for r in section_loops(segs)]
        areas = [lp.area for lp in loops]
        reps = [Point(lp.exterior.coords[0]) for lp in loops]
        depths = [0] * len(loops)
        if loops:
            hit = STRtree([lp.buffer(1e-9) for lp in loops]).query(reps, predicate="within")
            for i, j in zip(hit[0].tolist(), hit[1].tolist()):
                if i != j and areas[j] > areas[i]:
                    depths[i] += 1
        for i, lp in enumerate(loops):
            depth = depths[i]
            if depth % 2 == 0:
                continue                                  # outer boundary of material, not a hole
            pts = np.asarray(lp.exterior.coords)[:-1]
            if len(pts) < min_vertices:
                continue
            c = np.array(lp.centroid.coords[0])
            r = np.linalg.norm(pts - c, axis=1)
            rm = float(r.mean())
            if rm <= 1e-6 or float(r.max() - r.min()) > round_tol * rm:
                continue
            if lp.area < min_area_ratio * math.pi * rm * rm:
                continue
            d = round(2.0 * rm, 4)
            ctr = [round(float(c[0]), 4), round(float(c[1]), 4)]
            for h in found:
                if abs(h["d"] - d) <= 0.02 + 0.01 * d and math.dist(h["center"][:2], ctr) <= 0.05 + 0.05 * d:
                    h["z_min"], h["z_max"] = min(h["z_min"], z), max(h["z_max"], z)
                    break
            else:
                found.append({"kind": "hole", "d": d, "center": [ctr[0], ctr[1], round(float(z), 4)],
                              "axis": [0.0, 0.0, 1.0], "z_min": float(z), "z_max": float(z),
                              "method": "mesh horizontal sections"})
    return found


# --------------------------------------------------------------------------------------------- FDM-WALL-01
THIN_BATCH_PAIRS = 250_000      # ray x triangle candidate pairs cast at once (~400 B each in trimesh's ray test)


def thin_wall_points(mesh, limit: float, n: int = 1500, seed: int = 1, max_pairs: int | None = None,
                     batch_pairs: int = THIN_BATCH_PAIRS) -> dict[str, Any]:
    """trimesh ray thickness on ~n evenly sampled surface points (inward rays). Returns points below `limit`.

    The work is bounded (SECURITY_TODO #6 re-flag: one 1280-triangle object placed 200 times needed > 9 GiB here):
    each ray's broad-phase candidate count is read from the triangle r-tree first (counted, never materialized),
    the rays are cast in batches of at most batch_pairs candidate pairs (memory), and with max_pairs the casting
    stops before that total (CPU; the rays are then taken in a seeded random order so the measured points spread
    over the surface). A point that was not cast is left out - 'n_measured' < 'n_sampled' - and never counts as
    thick enough; the caller must report it. Per ray the result is the same as one unbatched call."""
    import trimesh
    from trimesh.ray.ray_triangle import ray_bounds

    from cadforge import guards
    pts, fidx = trimesh.sample.sample_surface_even(mesh, n, seed=seed)
    if len(pts) == 0:
        return {"n_sampled": 0, "n_measured": 0, "pairs": 0, "below": [], "min": None}
    normals = mesh.face_normals[fidx]
    tree = mesh.triangles_tree
    order = np.arange(len(pts)) if max_pairs is None else np.random.default_rng(seed).permutation(len(pts))
    rb = ray_bounds(pts[order], -normals[order], tree.bounds)       # the boxes trimesh's broad phase will query
    batches, pairs = guards.plan_ray_batches((tree.count(b) for b in rb), max_pairs, batch_pairs)
    th = np.full(len(pts), np.inf)
    cast = np.zeros(len(pts), dtype=bool)
    for a, b in batches:
        idx = order[a:b]
        th[idx] = np.asarray(trimesh.proximity.thickness(mesh, pts[idx], exterior=False, normals=normals[idx],
                                                         method="ray"), dtype=float)
        cast[idx] = True
    ok = cast & np.isfinite(th)
    below = np.nonzero(ok & (th < limit))[0]
    return {"n_sampled": int(len(pts)), "n_measured": int(cast.sum()), "pairs": int(pairs),
            "min": float(th[ok].min()) if ok.any() else None,
            "below": [{"t": round(float(th[i]), 3), "at": [round(float(x), 3) for x in pts[i]]} for i in below]}


# --------------------------------------------------------------------------------------------- PART-PORT-01
def face_port_evidence(shape: cq.Shape, origin, z, dot_min: float = 0.9999, dist_tol: float = 0.01) -> bool:
    """CAD_RULES PART-PORT-01 (face): a planar face whose plane passes through `origin` (<= dist_tol), whose outward
    normal . z >= dot_min, and whose OUTER boundary contains the origin (an annular seat around a bore counts)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    zv = np.array(z, dtype=float)
    zv = zv / np.linalg.norm(zv)
    o = np.array(origin, dtype=float)
    vtx = cq.Vertex.makeVertex(*origin)
    for f in shape.Faces():
        if f.geomType() != "PLANE":
            continue
        nrm = np.array(f.normalAt().toTuple())
        if float(np.dot(nrm, zv)) < dot_min:
            continue
        if abs(float(np.dot(nrm, o - np.array(f.Center().toTuple())))) > dist_tol:
            continue
        try:
            outer = cq.Face.makeFromWires(f.outerWire())
        except Exception:   # noqa: BLE001 - fall back to the face itself
            outer = f
        d = BRepExtrema_DistShapeShape(vtx.wrapped, outer.wrapped)
        if d.IsDone() and d.Value() <= dist_tol:
            return True
    return False


def cylinder_port_evidence(shape: cq.Shape, origin, z, d: float | None, kind: str, offset_tol: float = 0.02,
                           angle_tol_deg: float = 0.25, d_tol: float = 0.05) -> bool:
    """A concave ('hole') or convex ('boss') cylinder whose axis passes `origin` (offset <= 0.02, angle <= 0.25 deg)
    with diameter d +- 0.05 (any diameter when d is None)."""
    zv = np.array(z, dtype=float)
    zv = zv / np.linalg.norm(zv)
    o = np.array(origin, dtype=float)
    cos_lim = math.cos(math.radians(angle_tol_deg))
    for c in cylinders(shape):
        if c["kind"] != kind:
            continue
        ax = np.array(c["axis"])
        if abs(float(np.dot(ax, zv))) < cos_lim:
            continue
        p = np.array(c["point"])
        off = np.linalg.norm((o - p) - ax * np.dot(o - p, ax))
        if off > offset_tol:
            continue
        if d is not None and abs(c["d"] - d) > d_tol:
            continue
        return True
    return False
