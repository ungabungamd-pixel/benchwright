"""Geometry kernel shared by every check: OCP/OCCT B-rep queries plus a trimesh view of the same solid.

Everything here MEASURES; nothing here judges. Thresholds live in the rule rows (cadforge.checks.<family>).

Methods (CAD_RULES §1 "Geometry APIs used by the checks"):
- tessellation with a per-triangle B-rep face index (so a mesh region maps back to its face);
- cylinders via BRepAdaptor_Surface (never the private `_geomAdaptor`), concave vs convex from the ORIENTED
  face normal (BRepGProp_Face) dotted with the radial vector;
- hole axes: the local-harness `harness/evals/cad.py` hole-axis method - canonical axis direction (sign-normalised)
  and the axis point = centre projected onto the plane through the origin normal to the axis - so both rims of
  one hole and split faces of one cylinder collapse to ONE axis, whatever direction the hole runs;
- interference: BRepAlgoAPI_Common, SetFuzzyValue(1e-5), SetRunParallel, IsDone() (HasErrors() is not bound
  in OCP 7.9.3.1; IsDone is its equivalent) + a validity check of the result; manifold3d mesh fallback
  (0.01 mm tessellation, marked 'mesh-checked'); both failing raises CheckFail (never a pass);
- distance: BRepExtrema_DistShapeShape; point classification: BRepClass3d_SolidClassifier;
- exact ray casts on the B-rep: IntCurvesFace_ShapeIntersector (used for ligaments, so a tessellated chord never
  reads a 1.6 mm wall as 1.55).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

import numpy as np

EPS = 1e-6            # numeric noise allowance in comparisons (NOT a rule threshold)
FUZZY = 1e-5          # OCCT boolean fuzzy value (CAD_RULES §10 A1)


class CheckFail(Exception):
    """A check could not evaluate (e.g. OCCT and the mesh boolean both failed, a required param is missing).
    The runner records it in CheckReport.check_fail: never a pass.
    `findings`: what the check DID establish before an item (one port, one stack) failed - a per-item failure
    must not throw away the findings of the other items (cadforge.checks.base.each)."""

    def __init__(self, msg: str = "", findings: list | None = None):
        super().__init__(msg)
        self.findings = list(findings or [])


# --------------------------------------------------------------------------------------------- shapes / transforms
def wrapped(shape: Any):
    """TopoDS_Shape of a cq.Shape / cq.Workplane / TopoDS_Shape."""
    if hasattr(shape, "val") and callable(shape.val):          # cq.Workplane
        vals = shape.vals()
        if len(vals) != 1:
            import cadquery as cq
            return cq.Compound.makeCompound([v for v in vals if hasattr(v, "wrapped")]).wrapped
        shape = vals[0]
    return shape.wrapped if hasattr(shape, "wrapped") else shape


def as_cq(shape: Any):
    import cadquery as cq
    if isinstance(shape, cq.Shape):
        return shape
    return cq.Shape.cast(wrapped(shape))


def identity() -> list[list[float]]:
    return [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]


def mat_np(m: Sequence[Sequence[float]] | None) -> np.ndarray:
    return np.eye(4) if m is None else np.asarray(m, dtype=float).reshape(4, 4)


def mat_to_trsf(m):
    from OCP.gp import gp_Trsf
    a = mat_np(m)
    t = gp_Trsf()
    t.SetValues(a[0, 0], a[0, 1], a[0, 2], a[0, 3],
                a[1, 0], a[1, 1], a[1, 2], a[1, 3],
                a[2, 0], a[2, 1], a[2, 2], a[2, 3])
    return t


def trsf_to_mat(t) -> list[list[float]]:
    return [[t.Value(r, c) for c in range(1, 5)] for r in range(1, 4)] + [[0.0, 0.0, 0.0, 1.0]]


def move(shape: Any, m) -> Any:
    """cq.Shape placed by the row-major Mat4 `m` (new located copy; geometry is shared)."""
    import cadquery as cq
    s = as_cq(shape)
    if m is None:
        return s
    return s.moved(cq.Location(mat_to_trsf(m)))


def transformed(shape: Any, m) -> Any:
    """cq.Shape with the transform applied to its geometry (BRepBuilderAPI_Transform, copy)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    import cadquery as cq
    op = BRepBuilderAPI_Transform(wrapped(shape), mat_to_trsf(m), True)
    return cq.Shape.cast(op.Shape())


def xform_point(m, p) -> np.ndarray:
    a = mat_np(m)
    return a[:3, :3] @ np.asarray(p, float) + a[:3, 3]


def xform_dir(m, d) -> np.ndarray:
    v = mat_np(m)[:3, :3] @ np.asarray(d, float)
    return v / np.linalg.norm(v)


def rot_about(axis_point, axis_dir, angle_deg) -> np.ndarray:
    """4x4 rotation by angle about the line (point, dir) - Rodrigues."""
    k = np.asarray(axis_dir, float)
    k = k / np.linalg.norm(k)
    a = math.radians(angle_deg)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * (K @ K)
    p = np.asarray(axis_point, float)
    out = np.eye(4)
    out[:3, :3] = R
    out[:3, 3] = p - R @ p
    return out


def translation(v) -> np.ndarray:
    out = np.eye(4)
    out[:3, 3] = np.asarray(v, float)
    return out


# --------------------------------------------------------------------------------------------- basic properties
def solids(shape: Any) -> list:
    from OCP.TopAbs import TopAbs_SOLID
    return _subshapes(wrapped(shape), TopAbs_SOLID)


def faces(shape: Any) -> list:
    """Faces in TopTools_IndexedMapOfShape order (the same order as cq Shape.Faces())."""
    from OCP.TopAbs import TopAbs_FACE
    return _subshapes(wrapped(shape), TopAbs_FACE)


def _subshapes(w, kind) -> list:
    from OCP.TopExp import TopExp
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID
    m = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(w, kind, m)
    fn = {TopAbs_FACE: TopoDS.Face_s, TopAbs_SOLID: TopoDS.Solid_s, TopAbs_EDGE: TopoDS.Edge_s}.get(kind)
    return [fn(m.FindKey(i)) if fn else m.FindKey(i) for i in range(1, m.Extent() + 1)]


def edges(shape: Any) -> list:
    from OCP.TopAbs import TopAbs_EDGE
    return _subshapes(wrapped(shape), TopAbs_EDGE)


def is_valid(shape: Any) -> bool:
    from OCP.BRepCheck import BRepCheck_Analyzer
    return bool(BRepCheck_Analyzer(wrapped(shape)).IsValid())


def volume(shape: Any) -> float:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(wrapped(shape), g)
    return float(g.Mass())


def centroid(shape: Any) -> np.ndarray:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(wrapped(shape), g)
    c = g.CentreOfMass()
    return np.array([c.X(), c.Y(), c.Z()])


def face_area(face) -> float:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    g = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, g)
    return float(g.Mass())


def bbox(shape: Any) -> tuple[np.ndarray, np.ndarray]:
    """Tight axis-aligned box (BRepBndLib.AddOptimal, no shape tolerance gap)."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(wrapped(shape), b, False, False)
    if b.IsVoid():
        raise CheckFail("empty shape has no bounding box")
    x0, y0, z0, x1, y1, z1 = b.Get()
    return np.array([x0, y0, z0]), np.array([x1, y1, z1])


def bbox_gap(a: tuple, b: tuple) -> float:
    """Largest axis separation between two AABBs (<= 0 means they overlap or touch)."""
    (a0, a1), (b0, b1) = a, b
    return float(max(np.max(b0 - a1), np.max(a0 - b1)))


# --------------------------------------------------------------------------------------------- mesh view
@dataclass
class FaceMesh:
    """trimesh of a shape plus, per triangle, the index of the B-rep face it came from (faces(shape) order)."""
    mesh: Any
    face_ids: np.ndarray
    faces: list


def tessellate(shape: Any, tol: float = 0.05, ang: float = 0.2) -> FaceMesh:
    import trimesh
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location
    w = wrapped(shape)
    BRepMesh_IncrementalMesh(w, tol, False, ang, True)
    fl = faces(w)
    verts, tris, fids = [], [], []
    off = 0
    for i, f in enumerate(fl):
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is None:
            continue
        tr = loc.Transformation()
        nn = tri.NbNodes()
        for k in range(1, nn + 1):
            p = tri.Node(k).Transformed(tr)
            verts.append((p.X(), p.Y(), p.Z()))
        rev = f.Orientation() == TopAbs_REVERSED
        for k in range(1, tri.NbTriangles() + 1):
            a, b, c = tri.Triangle(k).Get()
            tris.append((off + a - 1, off + c - 1, off + b - 1) if rev else (off + a - 1, off + b - 1, off + c - 1))
            fids.append(i)
        off += nn
    if not tris:
        raise CheckFail("tessellation produced no triangles")
    m = trimesh.Trimesh(np.asarray(verts, float), np.asarray(tris, np.int64), process=False)
    fid = np.asarray(fids, np.int64)
    # merge coincident vertices (shared edge nodes) without dropping faces, keep the face map aligned
    m.merge_vertices()
    keep = m.nondegenerate_faces(height=1e-12)
    if not keep.all():
        m.update_faces(keep)
        fid = fid[keep]
    m.remove_unreferenced_vertices()
    return FaceMesh(m, fid, fl)


# --------------------------------------------------------------------------------------------- planes
@dataclass
class PlaneFace:
    idx: int
    face: Any
    normal: np.ndarray        # OUTWARD (orientation-aware) unit normal
    point: np.ndarray         # a point on the face
    area: float


def _face_normal_at_mid(face) -> tuple[np.ndarray, np.ndarray]:
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.BRepTools import BRepTools
    from OCP.gp import gp_Pnt, gp_Vec
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
    p, n = gp_Pnt(), gp_Vec()
    BRepGProp_Face(face).Normal((u0 + u1) / 2, (v0 + v1) / 2, p, n)
    nv = np.array([n.X(), n.Y(), n.Z()])
    ln = np.linalg.norm(nv)
    return np.array([p.X(), p.Y(), p.Z()]), (nv / ln if ln > 0 else nv)


def planar_faces(shape: Any) -> list[PlaneFace]:
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_REVERSED
    out = []
    for i, f in enumerate(faces(shape)):
        s = BRepAdaptor_Surface(f, True)
        if s.GetType() != GeomAbs_Plane:
            continue
        pl = s.Plane()
        d = pl.Axis().Direction()
        n = np.array([d.X(), d.Y(), d.Z()])
        if f.Orientation() == TopAbs_REVERSED:
            n = -n
        loc = pl.Location()
        out.append(PlaneFace(i, f, n, np.array([loc.X(), loc.Y(), loc.Z()]), face_area(f)))
    return out


# --------------------------------------------------------------------------------------------- cylinders / axes
def canonical_axis(d) -> np.ndarray:
    """Unit direction with a canonical sign (cad.py: same axis whichever way the normal points)."""
    d = np.asarray(d, float)
    d = d / np.linalg.norm(d)
    r = np.round(d, 9)
    for c in r:
        if c > 0:
            return d
        if c < 0:
            return -d
    return d


def axis_point(p, d) -> np.ndarray:
    """cad.py: the point projected onto the plane through the origin normal to the axis."""
    p = np.asarray(p, float)
    return p - d * float(np.dot(p, d))


def _perp_basis(d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ref = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(d, ref)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(d, e1)


@dataclass
class CylFace:
    idx: int
    face: Any
    radius: float
    axis: np.ndarray          # canonical unit direction
    point: np.ndarray         # canonical axis point (cad.py projection)
    concave: bool             # True = hole/bore (material outside the cylinder)
    angles: np.ndarray        # sampled angles (rad) of the face around the axis, in the axis basis
    t_range: tuple[float, float]   # extent along the axis: parameter t of point + t*axis


@dataclass
class CylFeature:
    """Coaxial same-radius same-sense cylinder faces merged into one feature (a hole, a bore, a pin, a boss)."""
    radius: float
    axis: np.ndarray
    point: np.ndarray
    concave: bool
    coverage_deg: float
    gap_dir: np.ndarray | None     # unit vector (perpendicular to axis) at the centre of the largest uncovered arc
    gap_deg: float
    t_range: tuple[float, float]
    face_ids: list[int] = field(default_factory=list)

    @property
    def d(self) -> float:
        return 2.0 * self.radius

    @property
    def length(self) -> float:
        return self.t_range[1] - self.t_range[0]

    def at(self, t: float) -> np.ndarray:
        return self.point + self.axis * t

    @property
    def centre(self) -> np.ndarray:
        return self.at(0.5 * (self.t_range[0] + self.t_range[1]))

    def is_full(self, min_arc_deg: float) -> bool:
        return self.coverage_deg >= min_arc_deg - 1e-6


def cylinder_faces(shape: Any, samples: int = 24) -> list[CylFace]:
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.BRepTools import BRepTools
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.gp import gp_Pnt, gp_Vec
    out = []
    for i, f in enumerate(faces(shape)):
        s = BRepAdaptor_Surface(f, True)
        if s.GetType() != GeomAbs_Cylinder:
            continue
        cyl = s.Cylinder()
        ax = cyl.Axis()
        loc, dr = ax.Location(), ax.Direction()
        p0 = np.array([loc.X(), loc.Y(), loc.Z()])
        d = canonical_axis([dr.X(), dr.Y(), dr.Z()])
        pt = axis_point(p0, d)
        r = float(cyl.Radius())
        u0, u1, v0, v1 = BRepTools.UVBounds_s(f)
        gp = BRepGProp_Face(f)
        pnt, nrm = gp_Pnt(), gp_Vec()
        gp.Normal((u0 + u1) / 2, (v0 + v1) / 2, pnt, nrm)
        P = np.array([pnt.X(), pnt.Y(), pnt.Z()])
        radial = (P - pt) - d * float(np.dot(P - pt, d))
        concave = float(np.dot([nrm.X(), nrm.Y(), nrm.Z()], radial)) < 0.0
        e1, e2 = _perp_basis(d)
        us = np.linspace(u0, u1, samples)
        vs = (v0, v1)
        angs, ts = [], []
        for u in us:
            for v in vs:
                q = s.Value(u, v)
                Q = np.array([q.X(), q.Y(), q.Z()]) - pt
                ts.append(float(np.dot(Q, d)))
                rq = Q - d * ts[-1]
                angs.append(math.atan2(float(np.dot(rq, e2)), float(np.dot(rq, e1))))
        out.append(CylFace(i, f, r, d, pt, concave, np.asarray(angs), (min(ts), max(ts))))
    return out


def _coverage(angles: np.ndarray, u_span_deg: float, bins: int = 72) -> tuple[float, np.ndarray]:
    covered = np.zeros(bins, bool)
    idx = np.floor((np.mod(angles, 2 * math.pi)) / (2 * math.pi) * bins).astype(int) % bins
    covered[idx] = True
    return float(covered.sum()) * 360.0 / bins, covered


def cylinder_features(shape: Any, tol: float = 1e-3) -> list[CylFeature]:
    """Group cylinder faces into features: same sense, same radius (±tol), same axis line (±tol, ±1e-4 rad)."""
    cf = cylinder_faces(shape)
    groups: list[list[CylFace]] = []
    for c in cf:
        for g in groups:
            h = g[0]
            if (h.concave == c.concave and abs(h.radius - c.radius) <= tol
                    and abs(abs(float(np.dot(h.axis, c.axis))) - 1.0) <= 1e-8
                    and float(np.linalg.norm(h.point - c.point)) <= tol):
                g.append(c)
                break
        else:
            groups.append([c])
    feats = []
    bins = 72
    for g in groups:
        h = g[0]
        e1, e2 = _perp_basis(h.axis)
        covered = np.zeros(bins, bool)
        for c in g:
            # re-express each face's sampled angles in the group's basis (faces of one feature share the axis)
            ce1, ce2 = _perp_basis(c.axis)
            vecs = np.stack([np.cos(c.angles), np.sin(c.angles)], 1)
            world = vecs[:, :1] * ce1 + vecs[:, 1:] * ce2
            a = np.arctan2(world @ e2, world @ e1)
            # fill between consecutive samples (samples are ordered along u, alternating v)
            a_sorted = a[::2]
            for k in range(len(a_sorted) - 1):
                x0, x1 = a_sorted[k], a_sorted[k + 1]
                dx = (x1 - x0 + math.pi) % (2 * math.pi) - math.pi
                for s in np.linspace(0, 1, 6):
                    ang = x0 + dx * s
                    covered[int(math.floor((ang % (2 * math.pi)) / (2 * math.pi) * bins)) % bins] = True
        cov = float(covered.sum()) * 360.0 / bins
        gap_dir, gap_deg = None, 0.0
        if not covered.all():
            # largest run of uncovered bins (circular)
            run, best, best_end = 0, 0, -1
            arr = np.concatenate([~covered, ~covered])
            for k, v in enumerate(arr):
                run = run + 1 if v else 0
                if run > best:
                    best, best_end = run, k
            best = min(best, bins)
            mid_bin = (best_end - best / 2.0 + 0.5) % bins
            ang = mid_bin / bins * 2 * math.pi
            gap_dir = math.cos(ang) * e1 + math.sin(ang) * e2
            gap_deg = best * 360.0 / bins
        t0 = min(c.t_range[0] for c in g)
        t1 = max(c.t_range[1] for c in g)
        feats.append(CylFeature(h.radius, h.axis, h.point, h.concave, cov, gap_dir, gap_deg, (t0, t1),
                                [c.idx for c in g]))
    return feats


def circle_axes(shape: Any, min_radius: float = 0.01) -> list[tuple[float, np.ndarray, np.ndarray, np.ndarray]]:
    """The cad.py hole-axis method on circular edges: distinct (radius, canonical normal, projected centre) axes.
    Returns [(radius, axis, axis_point, a rim centre)]. Both rims of one hole collapse to one entry."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle
    seen: dict[tuple, tuple] = {}
    for e in edges(shape):
        c = BRepAdaptor_Curve(e)
        if c.GetType() != GeomAbs_Circle:
            continue
        circ = c.Circle()
        r = float(circ.Radius())
        if r < min_radius:
            continue
        ax = circ.Axis()
        d = canonical_axis([ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()])
        ctr = np.array([ax.Location().X(), ax.Location().Y(), ax.Location().Z()])
        p = axis_point(ctr, d)
        key = (round(r, 2), *np.round(d, 2), *np.round(p, 1))
        seen.setdefault(key, (r, d, p, ctr))
    return list(seen.values())


def line_offset_angle(p1, d1, p2, d2, at=None) -> tuple[float, float]:
    """(offset mm, angle deg) between two axis lines. Offset = the larger of the distances from each line's
    reference point to the other line (`at` = (point on 1, point on 2) to measure near the features)."""
    d1 = np.asarray(d1, float) / np.linalg.norm(d1)
    d2 = np.asarray(d2, float) / np.linalg.norm(d2)
    c = min(1.0, abs(float(np.dot(d1, d2))))
    ang = math.degrees(math.acos(c))
    q1, q2 = (np.asarray(p1, float), np.asarray(p2, float)) if at is None else (np.asarray(at[0]), np.asarray(at[1]))

    def dist(q, p, d):
        w = q - p
        return float(np.linalg.norm(w - d * np.dot(w, d)))
    return max(dist(q2, np.asarray(p1, float), d1), dist(q1, np.asarray(p2, float), d2)), ang


def point_line_distance(q, p, d) -> float:
    d = np.asarray(d, float) / np.linalg.norm(d)
    w = np.asarray(q, float) - np.asarray(p, float)
    return float(np.linalg.norm(w - d * np.dot(w, d)))


# --------------------------------------------------------------------------------------------- booleans / distance
@dataclass
class Overlap:
    volume: float
    bbox: tuple[tuple[float, float, float], tuple[float, float, float]] | None
    centroid: tuple[float, float, float] | None
    method: str                        # 'occt' | 'mesh-checked'
    note: str = ""


def common(a: Any, b: Any, fuzzy: float = FUZZY, force_mesh: bool = False, mesh_tol: float = 0.01) -> Overlap:
    """Common volume of two solids. OCCT first; on a boolean error/exception, manifold3d on a mesh_tol
    tessellation ('mesh-checked'); if both fail -> CheckFail."""
    occt_err = "forced mesh path" if force_mesh else ""
    if not force_mesh:
        try:
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
            from OCP.TopTools import TopTools_ListOfShape
            op = BRepAlgoAPI_Common()
            la, lb = TopTools_ListOfShape(), TopTools_ListOfShape()
            la.Append(wrapped(a))
            lb.Append(wrapped(b))
            op.SetArguments(la)
            op.SetTools(lb)
            op.SetFuzzyValue(fuzzy)
            op.SetRunParallel(True)
            op.Build()
            # OCP 7.9.3.1 does not bind BOPAlgo_Options.HasErrors() on BRepAlgoAPI_*; IsDone() is equivalent
            # (OCCT BRepAlgoAPI_BooleanOperation::Build only calls Done() when HasErrors() is false).
            if not op.IsDone():
                raise RuntimeError("BRepAlgoAPI_Common not done (boolean errors)")
            res = op.Shape()
            v = volume(res)
            if v > 0 and not is_valid(res):
                raise RuntimeError("BRepAlgoAPI_Common result is not a valid shape")
            if v > 0:
                lo, hi = bbox(res)
                c = centroid(res)
                return Overlap(v, (tuple(lo), tuple(hi)), tuple(c), "occt")
            return Overlap(max(v, 0.0), None, None, "occt")
        except Exception as e:  # noqa: BLE001 - any OCCT failure goes to the mesh fallback
            occt_err = f"{type(e).__name__}: {e}"
    try:
        return _mesh_common(a, b, mesh_tol, occt_err)
    except Exception as e:  # noqa: BLE001
        raise CheckFail(f"interference: OCCT failed ({occt_err}) and mesh boolean failed ({e})") from e


def _manifold(shape, tol):
    import manifold3d
    fm = tessellate(shape, tol=tol, ang=0.1)
    m = fm.mesh
    mesh = manifold3d.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                           tri_verts=np.asarray(m.faces, np.uint32))
    mf = manifold3d.Manifold(mesh)
    if str(mf.status()).split(".")[-1] not in ("NoError", "0"):
        raise RuntimeError(f"manifold status {mf.status()}")
    return mf


def _mesh_common(a, b, tol, note) -> Overlap:
    ma, mb = _manifold(a, tol), _manifold(b, tol)
    r = ma ^ mb
    v = float(r.volume())
    if v <= 0:
        return Overlap(0.0, None, None, "mesh-checked", note)
    out = r.to_mesh()
    pts = np.asarray(out.vert_properties)[:, :3]
    lo, hi = pts.min(0), pts.max(0)
    return Overlap(v, (tuple(lo), tuple(hi)), tuple(pts.mean(0)), "mesh-checked", note)


def distance(a: Any, b: Any) -> tuple[float, np.ndarray, np.ndarray]:
    """Minimum distance and the closest points (BRepExtrema_DistShapeShape)."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    dss = BRepExtrema_DistShapeShape(wrapped(a), wrapped(b))
    if not dss.IsDone():
        raise CheckFail("BRepExtrema_DistShapeShape failed")
    p1, p2 = dss.PointOnShape1(1), dss.PointOnShape2(1)
    return (float(dss.Value()), np.array([p1.X(), p1.Y(), p1.Z()]), np.array([p2.X(), p2.Y(), p2.Z()]))


def surface_points(shape: Any, max_points: int = 96) -> list[np.ndarray]:
    """Points on a shape's boundary: every B-rep vertex and the parameter midpoint of every edge (always ON the
    shape, unlike a face's UV-box centre), thinned evenly to at most max_points."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    pts = []
    for v in _subshapes(wrapped(shape), TopAbs_VERTEX):
        q = BRep_Tool.Pnt_s(TopoDS.Vertex_s(v))
        pts.append(np.array([q.X(), q.Y(), q.Z()]))
    for e in edges(shape):
        cv = BRepAdaptor_Curve(e)
        q = cv.Value(0.5 * (cv.FirstParameter() + cv.LastParameter()))
        pts.append(np.array([q.X(), q.Y(), q.Z()]))
    if len(pts) > max_points:
        idx = np.linspace(0, len(pts) - 1, max_points).round().astype(int)
        pts = [pts[i] for i in sorted(set(idx.tolist()))]
    return pts


def boundary_deviation(a: Any, b: Any, max_points: int = 96) -> float:
    """Largest distance from a's boundary sample points (surface_points) to b's BOUNDARY (its faces, so a point
    inside b is not distance 0). BRepExtrema_DistShapeShape per point."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Pnt
    skin = cq.Compound.makeCompound([cq.Shape.cast(f) for f in faces(b)]).wrapped
    worst = 0.0
    for p in surface_points(a, max_points):
        v = BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex()
        dss = BRepExtrema_DistShapeShape(v, skin)
        if not dss.IsDone():
            raise CheckFail("BRepExtrema_DistShapeShape failed (surface deviation)")
        worst = max(worst, float(dss.Value()))
    return worst


class Classifier:
    """Point-in-solid with BRepClass3d_SolidClassifier (states: 'in', 'out', 'on')."""

    def __init__(self, shape: Any, tol: float = 1e-6):
        from OCP.BRepClass3d import BRepClass3d_SolidClassifier
        self._c = BRepClass3d_SolidClassifier(wrapped(shape))
        self._tol = tol

    def state(self, p) -> str:
        from OCP.gp import gp_Pnt
        from OCP.TopAbs import TopAbs_IN, TopAbs_ON
        self._c.Perform(gp_Pnt(*map(float, p)), self._tol)
        s = self._c.State()
        return "in" if s == TopAbs_IN else ("on" if s == TopAbs_ON else "out")

    def inside(self, p) -> bool:
        return self.state(p) == "in"


class RayCaster:
    """Exact ray/B-rep intersections (IntCurvesFace_ShapeIntersector)."""

    def __init__(self, shape: Any, tol: float = 1e-7):
        from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
        self._si = IntCurvesFace_ShapeIntersector()
        self._si.Load(wrapped(shape), tol)
        self._fidx = FaceIndex(shape)

    @property
    def face_index(self) -> "FaceIndex":
        return self._fidx

    def hits(self, origin, direction, tmin: float = 0.0, tmax: float = 1e9) -> list[float]:
        from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
        self._si.Perform(gp_Lin(gp_Pnt(*map(float, origin)), gp_Dir(*map(float, direction))), tmin, tmax)
        if not self._si.IsDone():
            return []
        return sorted(float(self._si.WParameter(i)) for i in range(1, self._si.NbPnt() + 1))

    def first(self, origin, direction, tmin: float = 1e-9) -> float | None:
        h = [t for t in self.hits(origin, direction, tmin) if t > tmin]
        return h[0] if h else None

    def first_hit(self, origin, direction, tmin: float = 1e-9):
        """(distance, face index in faces(shape) order) of the first intersection beyond tmin, or None."""
        from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
        self._si.Perform(gp_Lin(gp_Pnt(*map(float, origin)), gp_Dir(*map(float, direction))), tmin, 1e9)
        if not self._si.IsDone():
            return None
        best = None
        for i in range(1, self._si.NbPnt() + 1):
            t = float(self._si.WParameter(i))
            if t > tmin and (best is None or t < best[0]):
                best = (t, i)
        if best is None:
            return None
        return best[0], self._fidx.index(self._si.Face(best[1]))


class FaceIndex:
    """Face -> index in faces(shape) order (TopTools_IndexedMapOfShape) and edge adjacency between faces."""

    def __init__(self, shape: Any):
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
        from OCP.TopExp import TopExp
        from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape, TopTools_IndexedMapOfShape
        w = wrapped(shape)
        self._map = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(w, TopAbs_FACE, self._map)
        self._ef = TopTools_IndexedDataMapOfShapeListOfShape()
        TopExp.MapShapesAndAncestors_s(w, TopAbs_EDGE, TopAbs_FACE, self._ef)
        self._nb: dict[int, set[int]] = {}

    def index(self, face) -> int:
        """0-based index (faces(shape) order); -1 if the face is not in the shape."""
        return int(self._map.FindIndex(face)) - 1

    def neighbours(self, idx: Iterable[int]) -> set[int]:
        """Faces sharing an edge with any of the given faces (the given faces excluded)."""
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopExp import TopExp_Explorer
        out: set[int] = set()
        for i in idx:
            if i not in self._nb:
                nb: set[int] = set()
                ex = TopExp_Explorer(self._map.FindKey(i + 1), TopAbs_EDGE)
                while ex.More():
                    k = self._ef.FindIndex(ex.Current())
                    if k > 0:
                        for f in self._ef.FindFromIndex(k):
                            j = self.index(f)
                            if j >= 0 and j != i:
                                nb.add(j)
                    ex.Next()
                self._nb[i] = nb
            out |= self._nb[i]
        return out - set(idx)


# --------------------------------------------------------------------------------------------- builders
def frame_matrix(origin, z, x) -> np.ndarray:
    """4x4 of a port frame (columns x, y = z cross x, z, origin) - row-major."""
    z = np.asarray(z, float) / np.linalg.norm(z)
    x = np.asarray(x, float)
    x = x - z * np.dot(x, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, np.asarray(origin, float)
    return m


def box_in_frame(frame: np.ndarray, x0, x1, y0, y1, z0, z1):
    """Solid box [x0,x1]x[y0,y1]x[z0,z1] in the given frame (4x4)."""
    import cadquery as cq
    b = cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, pnt=cq.Vector(x0, y0, z0))
    return move(b, frame)


def cylinder_solid(base, axis, radius: float, length: float):
    import cadquery as cq
    return cq.Solid.makeCylinder(radius, length, pnt=cq.Vector(*map(float, base)), dir=cq.Vector(*map(float, axis)))


def compound(shapes: Iterable[Any]):
    import cadquery as cq
    return cq.Compound.makeCompound([as_cq(s) for s in shapes])
