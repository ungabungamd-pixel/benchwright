"""Geometry kernel for the assembly engine (CAD_RULES §10 A1-A4, §1 "Geometry APIs").

- Mat4 (row-major nested lists, forge_interfaces.geometry) <-> gp_Trsf / cq.Location.
- interference(): A1 narrow phase. OCCT BOPAlgo_BOP COMMON with SetFuzzyValue(1e-5), SetRunParallel(True) and a
  HasErrors() check (BRepAlgoAPI_Common in OCP 7.9 does not expose HasErrors, so the BOPAlgo_BOP it wraps is used
  directly - same algorithm). On a boolean error or exception: manifold3d mesh boolean on a 0.01 mm tessellation,
  marked 'mesh-checked'. If both fail the result has method=None and error set: the caller records CHECK-FAIL.
- min_distance(): BRepExtrema_DistShapeShape (closest points). Failure -> None (caller records CHECK-FAIL).
- cylinders(): cylindrical faces with axis, radius and concave/convex (normal . radial vector; the routine from
  the dfm research, using BRepAdaptor_Surface - no private _geomAdaptor).
- ray_params(): line/shape intersection parameters (IntCurvesFace_ShapeIntersector), used for boss auto-growth
  and keepout wall depth in features.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import numpy as np

import cadquery as cq
from OCP.BOPAlgo import BOPAlgo_BOP, BOPAlgo_Operation
from OCP.Bnd import Bnd_Box
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepGProp import BRepGProp
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt, gp_Trsf
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_IN, TopAbs_ON

from forge_interfaces.geometry import Mat4, Vec3

FUZZY = 1e-5                 # CAD_RULES §10 A1
MESH_TOL = 0.01              # A1 mesh fallback tessellation (mm)
OVERLAP_EPS = 1e-3           # A1 threshold (mm^3)


# --------------------------------------------------------------------------------------------- matrices
def identity() -> Mat4:
    return [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]


def np4(m: Mat4) -> np.ndarray:
    return np.asarray(m, dtype=float).reshape(4, 4)


def to_mat(a: np.ndarray) -> Mat4:
    a = np.asarray(a, dtype=float)
    out = [[float(a[i, j]) for j in range(4)] for i in range(4)]
    out[3] = [0.0, 0.0, 0.0, 1.0]
    return out


def matmul(*ms: Mat4) -> Mat4:
    acc = np.eye(4)
    for m in ms:
        acc = acc @ np4(m)
    return to_mat(acc)


def inverse(m: Mat4) -> Mat4:
    a = np4(m)
    r, t = a[:3, :3], a[:3, 3]
    out = np.eye(4)
    out[:3, :3] = r.T
    out[:3, 3] = -r.T @ t
    return to_mat(out)


def transform_point(m: Mat4, p: Sequence[float]) -> Vec3:
    a = np4(m)
    v = a[:3, :3] @ np.asarray(p, float) + a[:3, 3]
    return (float(v[0]), float(v[1]), float(v[2]))


def transform_dir(m: Mat4, d: Sequence[float]) -> Vec3:
    v = np4(m)[:3, :3] @ np.asarray(d, float)
    return (float(v[0]), float(v[1]), float(v[2]))


def mat_to_trsf(m: Mat4) -> gp_Trsf:
    a = np4(m)
    t = gp_Trsf()
    t.SetValues(a[0, 0], a[0, 1], a[0, 2], a[0, 3],
                a[1, 0], a[1, 1], a[1, 2], a[1, 3],
                a[2, 0], a[2, 1], a[2, 2], a[2, 3])
    return t


def mat_to_loc(m: Mat4) -> cq.Location:
    return cq.Location(mat_to_trsf(m))


def loc_to_mat(loc: cq.Location) -> Mat4:
    t = loc.wrapped.Transformation()
    rows = [[t.Value(i, j) for j in range(1, 5)] for i in range(1, 4)]
    return to_mat(np.array(rows + [[0, 0, 0, 1]]))


def mat_close(a: Mat4, b: Mat4, tol: float = 1e-4) -> bool:
    return float(np.max(np.abs(np4(a) - np4(b)))) <= tol


def mat_delta(a: Mat4, b: Mat4) -> float:
    return float(np.max(np.abs(np4(a) - np4(b))))


def moved(shape: cq.Shape, m: Mat4) -> cq.Shape:
    return shape.moved(mat_to_loc(m))


# --------------------------------------------------------------------------------------------- properties
def volume(shape: Any) -> float:
    s = _occ(shape)
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, p)
    return float(p.Mass())


def centroid(shape: Any) -> Vec3:
    s = _occ(shape)
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, p)
    c = p.CentreOfMass()
    return (c.X(), c.Y(), c.Z())


def bbox(shape: Any, optimal: bool = True) -> tuple[Vec3, Vec3]:
    s = _occ(shape)
    b = Bnd_Box()
    if optimal:
        BRepBndLib.AddOptimal_s(s, b, True, False)
    else:
        BRepBndLib.Add_s(s, b, True)
    x0, y0, z0, x1, y1, z1 = b.Get()
    return (x0, y0, z0), (x1, y1, z1)


def bbox_gap(a: tuple[Vec3, Vec3], b: tuple[Vec3, Vec3]) -> float:
    """Largest axis separation between two boxes (<= 0 when they overlap or touch)."""
    return max(b[0][i] - a[1][i] if b[0][i] > a[1][i] else a[0][i] - b[1][i] for i in range(3))


def _occ(shape: Any):
    return shape.wrapped if hasattr(shape, "wrapped") else shape


def solids_of(shape: Any) -> list[cq.Solid]:
    s = shape if isinstance(shape, cq.Shape) else cq.Shape.cast(shape)
    return list(s.Solids())


# --------------------------------------------------------------------------------------------- A1 narrow phase
@dataclass
class Interference:
    volume: float | None                       # None = could not be evaluated
    method: str | None                         # 'occt' | 'mesh-checked' | None
    bbox: tuple[Vec3, Vec3] | None = None
    centroid: Vec3 | None = None
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    eps: float = OVERLAP_EPS

    @property
    def overlaps(self) -> bool:
        return self.volume is not None and self.volume > self.eps


def _occt_common(a: Any, b: Any, fuzzy: float) -> Interference:
    op = BOPAlgo_BOP()
    op.AddArgument(_occ(a))
    op.AddTool(_occ(b))
    op.SetOperation(BOPAlgo_Operation.BOPAlgo_COMMON)
    op.SetFuzzyValue(fuzzy)
    op.SetRunParallel(True)
    op.Perform()
    if op.HasErrors():
        raise RuntimeError("OCCT COMMON HasErrors()")
    res = op.Shape()
    vol = volume(res)
    if not math.isfinite(vol) or vol < -1e-6:
        raise RuntimeError(f"OCCT COMMON returned a bad volume {vol}")
    out = Interference(volume=max(vol, 0.0), method="occt")
    if vol > OVERLAP_EPS:
        out.bbox = bbox(res, optimal=False)
        out.centroid = centroid(res)
    return out


def tessellate(shape: Any, tol: float = MESH_TOL, angular: float = 0.1):
    """(vertices float64 (n,3), faces uint64 (m,3)) with duplicate vertices merged (needed for a manifold mesh)."""
    import trimesh
    s = shape if isinstance(shape, cq.Shape) else cq.Shape.cast(shape)
    vs, ts = s.tessellate(tol, angular)
    v = np.array([p.toTuple() for p in vs], dtype=float)
    f = np.array(ts, dtype=np.int64)
    m = trimesh.Trimesh(v, f, process=True, validate=False)
    m.merge_vertices(digits_vertex=7)
    return np.ascontiguousarray(m.vertices, dtype=float), np.ascontiguousarray(m.faces, dtype=np.uint64)


def _mesh_common(a: Any, b: Any) -> Interference:
    import manifold3d as m3
    mans = []
    for s in (a, b):
        v, f = tessellate(s)
        man = m3.Manifold(m3.Mesh64(vert_properties=v, tri_verts=f))
        if man.status() != m3.Error.NoError:
            raise RuntimeError(f"manifold3d rejected the mesh: {man.status()}")
        mans.append(man)
    inter = mans[0] ^ mans[1]
    vol = float(inter.volume())
    out = Interference(volume=max(vol, 0.0), method="mesh-checked")
    if vol > OVERLAP_EPS:
        lo, hi = np.asarray(inter.bounding_box()).reshape(2, 3) if np.asarray(inter.bounding_box()).size == 6 \
            else (None, None)
        if lo is not None:
            out.bbox = (tuple(map(float, lo)), tuple(map(float, hi)))     # type: ignore[assignment]
            out.centroid = tuple(float((x + y) / 2) for x, y in zip(lo, hi))  # type: ignore[assignment]
    return out


# test seams: tests may replace these to exercise the fallback and the CHECK-FAIL path (never used to pass checks)
OCCT_COMMON: Callable[[Any, Any, float], Interference] = _occt_common
MESH_COMMON: Callable[[Any, Any], Interference] = _mesh_common


def interference(a: Any, b: Any, fuzzy: float = FUZZY, eps: float = OVERLAP_EPS) -> Interference:
    """Common volume of two solids. OCCT first, mesh fallback, else an unevaluated result (CHECK-FAIL)."""
    notes = []
    try:
        r = OCCT_COMMON(a, b, fuzzy)
        r.eps = eps
        return r
    except Exception as e:  # noqa: BLE001 - any OCCT failure goes to the fallback
        notes.append(f"occt: {type(e).__name__}: {e}"[:200])
    try:
        r = MESH_COMMON(a, b)
        r.notes = notes + r.notes
        r.eps = eps
        return r
    except Exception as e:  # noqa: BLE001
        notes.append(f"mesh: {type(e).__name__}: {e}"[:200])
    return Interference(volume=None, method=None, error="; ".join(notes), notes=notes, eps=eps)


# --------------------------------------------------------------------------------------------- distance
@dataclass
class Distance:
    value: float
    p_a: Vec3
    p_b: Vec3


def min_distance(a: Any, b: Any) -> Distance | None:
    try:
        d = BRepExtrema_DistShapeShape(_occ(a), _occ(b))
        if not d.IsDone() or d.NbSolution() < 1:
            return None
        pa, pb = d.PointOnShape1(1), d.PointOnShape2(1)
        return Distance(float(d.Value()), (pa.X(), pa.Y(), pa.Z()), (pb.X(), pb.Y(), pb.Z()))
    except Exception:  # noqa: BLE001
        return None


def _classify(shape: Any, p: Sequence[float], tol: float, states: tuple) -> bool:
    """BRepClass3d works per solid: a compound is classified solid by solid (inside any = inside)."""
    s = shape if isinstance(shape, cq.Shape) else cq.Shape.cast(shape)
    solids = list(s.Solids()) or [s]
    pt = gp_Pnt(*map(float, p))
    return any(BRepClass3d_SolidClassifier(so.wrapped, pt, tol).State() in states for so in solids)


def point_inside(shape: Any, p: Sequence[float], tol: float = 1e-6) -> bool:
    return _classify(shape, p, tol, (TopAbs_IN, TopAbs_ON))


def point_strictly_inside(shape: Any, p: Sequence[float], tol: float = 1e-6) -> bool:
    return _classify(shape, p, tol, (TopAbs_IN,))


def single(shape: Any) -> Any:
    """A compound holding exactly one solid -> that solid (boolean results come back as compounds)."""
    s = shape if isinstance(shape, cq.Shape) else cq.Shape.cast(shape)
    if isinstance(s, cq.Compound):
        sol = list(s.Solids())
        if len(sol) == 1:
            return sol[0]
    return s


# --------------------------------------------------------------------------------------------- rays
def ray_params(shape: Any, origin: Sequence[float], direction: Sequence[float], tol: float = 1e-7) -> list[float]:
    """Sorted parameters t (distance along the unit direction) where the infinite line crosses the shape faces."""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    si = IntCurvesFace_ShapeIntersector()
    si.Load(_occ(shape), tol)
    si.Perform(gp_Lin(gp_Pnt(*map(float, origin)), gp_Dir(*map(float, d))), -1e9, 1e9)
    if not si.IsDone():
        raise RuntimeError("ray intersection failed")
    ts = sorted(float(si.WParameter(i)) for i in range(1, si.NbPnt() + 1))
    out: list[float] = []
    for t in ts:                                   # collapse duplicates on shared edges
        if not out or abs(t - out[-1]) > 1e-6:
            out.append(t)
    return out


def first_hit(shape: Any, origin: Sequence[float], direction: Sequence[float], min_t: float = 1e-6) -> float | None:
    ts = [t for t in ray_params(shape, origin, direction) if t > min_t]
    return ts[0] if ts else None


def material_run(shape: Any, origin: Sequence[float], direction: Sequence[float],
                 max_len: float) -> tuple[float, float] | None:
    """First interval [t0, t1] (t0 >= 0) along the ray that lies inside the material, or None."""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    o = np.asarray(origin, float)
    ts = [0.0] + [t for t in ray_params(shape, o, d) if 1e-7 < t <= max_len] + [max_len]
    for t0, t1 in zip(ts, ts[1:]):
        if t1 - t0 < 1e-6:
            continue
        mid = o + d * (t0 + t1) / 2
        if point_strictly_inside(shape, mid):
            return (t0, t1)
    return None


# --------------------------------------------------------------------------------------------- cylinders
@dataclass
class Cyl:
    radius: float
    point: Vec3            # a point on the axis
    direction: Vec3        # unit axis
    concave: bool          # True = hole / bore, False = shaft / boss
    v_range: tuple[float, float]     # axial extent of the face along `direction` from `point`

    @property
    def d(self) -> float:
        return 2 * self.radius


def cylinders(shape: Any) -> list[Cyl]:
    s = shape if isinstance(shape, cq.Shape) else cq.Shape.cast(shape)
    out = []
    for f in s.Faces():
        ad = BRepAdaptor_Surface(f.wrapped)
        if ad.GetType() != GeomAbs_Cylinder:
            continue
        cyl = ad.Cylinder()
        ax = cyl.Axis()
        al, dr = ax.Location(), ax.Direction()
        p0 = np.array([al.X(), al.Y(), al.Z()])
        u = np.array([dr.X(), dr.Y(), dr.Z()])
        um = (ad.FirstUParameter() + ad.LastUParameter()) / 2
        vm = (ad.FirstVParameter() + ad.LastVParameter()) / 2
        pt = ad.Value(um, vm)
        pv = np.array([pt.X(), pt.Y(), pt.Z()])
        # surface normal of the FACE (orientation aware): cylinder normal is radial outward on the surface
        w = pv - p0
        radial = w - u * w.dot(u)
        nrad = np.linalg.norm(radial)
        if nrad < 1e-12:
            continue
        radial /= nrad
        n = f.normalAt(cq.Vector(*pv))          # orientation-aware face normal (points out of the material)
        concave = float(np.dot([n.x, n.y, n.z], radial)) < 0   # normal toward the axis -> a hole / bore
        v0, v1 = ad.FirstVParameter(), ad.LastVParameter()
        out.append(Cyl(radius=float(cyl.Radius()), point=tuple(map(float, p0)), direction=tuple(map(float, u)),
                       concave=bool(concave), v_range=(float(min(v0, v1)), float(max(v0, v1)))))
    return out


def line_offset(p: Sequence[float], q: Sequence[float], d: Sequence[float]) -> float:
    """Distance of point p from the line through q with unit direction d."""
    w = np.asarray(p, float) - np.asarray(q, float)
    dd = np.asarray(d, float)
    dd = dd / np.linalg.norm(dd)
    return float(np.linalg.norm(w - dd * w.dot(dd)))


def angle_deg(a: Sequence[float], b: Sequence[float], undirected: bool = True) -> float:
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    c = float(np.clip(a.dot(b), -1.0, 1.0))
    if undirected:
        c = abs(c)
    return math.degrees(math.acos(c))


def find_cylinder(cyls: list[Cyl], origin: Sequence[float], axis: Sequence[float], max_offset: float = 0.5,
                  max_angle: float = 5.0, concave: bool | None = None, d: float | None = None,
                  d_tol: float | None = None) -> Cyl | None:
    """The cylinder whose axis passes closest to `origin` with a direction near `axis`."""
    best, best_key = None, None
    for c in cyls:
        if concave is not None and c.concave != concave:
            continue
        if d is not None and d_tol is not None and abs(c.d - d) > d_tol:
            continue
        ang = angle_deg(c.direction, axis)
        if ang > max_angle:
            continue
        off = line_offset(origin, c.point, c.direction)
        if off > max_offset:
            continue
        key = (round(off, 4), ang)
        if best_key is None or key < best_key:
            best, best_key = c, key
    return best


def check_valid(shape: Any) -> bool:
    s = shape if isinstance(shape, cq.Shape) else cq.Shape.cast(shape)
    return bool(s.isValid())
