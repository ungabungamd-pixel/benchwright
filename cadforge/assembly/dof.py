"""A6 ASM-DOF-01: degree-of-freedom bookkeeping per mate type (CAD_RULES §10).

Small-motion (twist) model. A twist is (omega, v) in world coordinates, v = velocity of the world origin, so the
velocity of a point x is v + omega x x. Each mate or fastener stack allows a subspace of RELATIVE twists:

  rigid        press_fit, snap, fastener stack (clamped screw)                       {}
  planar       face_to_face, seat (normal u through o)          rot(u @ o), trans(t1), trans(t2)
  cylindrical  coaxial, fastened, fit on bore/shaft/hole ports   rot(u @ o), trans(u)
  prismatic    fit on lip/groove ports, slider                   trans(u)
  revolute     revolute                                          rot(u @ o)

Members joined by rigid constraints form one rigid cluster (union-find). The mobility count is done on the WHOLE
mechanism: the unknowns are the twists of every non-ground cluster relative to ground (6 each), and every
non-rigid constraint between clusters a and b adds the rows N_c (t_a - t_b) = 0, where N_c spans the complement
of its allowed subspace. The null space M of the stacked Jacobian is every small motion the mechanism can make.
Each declared motion (revolute / slider) has a joint rate lambda_c = v_c . (t_a - t_b) / |v_c|^2 on M.

  contradictory   a declared motion whose rate is identically zero on M: the other mates lock it
  under-constrained  motions in M with EVERY declared joint at rest (M  ∩  ker D): a cluster that moves in that
                  residual space is "an under-constrained part with no declared motion"

A serial chain (base -> link1 hinge -> link2 hinge) therefore has mobility 2 = 2 declared motions; a closed chain
(four-bar) has dependent declared motions, which is not a contradiction. Twists are scaled by a characteristic
length (translations / L) so rank decisions do not depend on where the parts sit."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from forge_interfaces.cad import MateType, PortType

RIGID, PLANAR, CYLINDRICAL, PRISMATIC, REVOLUTE = "rigid", "planar", "cylindrical", "prismatic", "revolute"
CYL_PORTS = {PortType.bore, PortType.shaft, PortType.hole_clear, PortType.hole_tap, PortType.hole_selftap,
             PortType.hole_insert, PortType.cbore, PortType.csk, PortType.boss}
RANK_TOL = 1e-8


@dataclass
class Constraint:
    a: str
    b: str
    kind: str
    origin: np.ndarray
    axis: np.ndarray
    label: str
    declared_motion: bool = False


def mate_kind(mtype: MateType, pa_type: PortType | None, pb_type: PortType | None) -> str:
    if mtype in (MateType.press_fit, MateType.snap):
        return RIGID
    if mtype in (MateType.face_to_face, MateType.seat):
        return PLANAR
    if mtype in (MateType.coaxial, MateType.fastened):
        return CYLINDRICAL
    if mtype is MateType.fit:
        if pa_type in CYL_PORTS or pb_type in CYL_PORTS:
            return CYLINDRICAL
        return PRISMATIC
    if mtype is MateType.slider:
        return PRISMATIC
    if mtype is MateType.revolute:
        return REVOLUTE
    return RIGID


def basis(c: Constraint, scale: float = 1.0) -> np.ndarray:
    """6 x k basis of the allowed relative twists (translation components divided by `scale`)."""
    u = c.axis / np.linalg.norm(c.axis)
    o = np.asarray(c.origin, float)
    rot = np.concatenate([u, np.cross(o, u) / scale])
    tr = np.concatenate([np.zeros(3), u / scale])
    if c.kind == RIGID:
        return np.zeros((6, 0))
    if c.kind == REVOLUTE:
        return rot.reshape(6, 1)
    if c.kind == PRISMATIC:
        return tr.reshape(6, 1)
    if c.kind == CYLINDRICAL:
        return np.stack([rot, tr], axis=1)
    if c.kind == PLANAR:
        t1 = np.cross(u, [1.0, 0, 0])
        if np.linalg.norm(t1) < 1e-6:
            t1 = np.cross(u, [0, 1.0, 0])
        t1 /= np.linalg.norm(t1)
        t2 = np.cross(u, t1)
        return np.stack([rot, np.concatenate([np.zeros(3), t1 / scale]),
                         np.concatenate([np.zeros(3), t2 / scale])], axis=1)
    raise ValueError(c.kind)


def _null(m: np.ndarray, tol: float = RANK_TOL) -> np.ndarray:
    if m.size == 0:
        return np.eye(m.shape[1])
    _u, s, vt = np.linalg.svd(m)
    rank = int((s > tol * max(1.0, s.max() if s.size else 1.0)).sum())
    return vt[rank:].T


def _rank(m: np.ndarray, tol: float = RANK_TOL) -> int:
    if m.size == 0:
        return 0
    s = np.linalg.svd(m, compute_uv=False)
    return int((s > tol * max(1.0, s.max() if s.size else 1.0)).sum())


def _orth(m: np.ndarray, tol: float = RANK_TOL) -> np.ndarray:
    """Orthonormal basis of col(m)."""
    if m.size == 0 or m.shape[1] == 0:
        return np.zeros((m.shape[0], 0))
    u, s, _vt = np.linalg.svd(m, full_matrices=False)
    r = int((s > tol * max(1.0, s.max())).sum())
    return u[:, :r]


def complement(b: np.ndarray) -> np.ndarray:
    """Rows spanning the orthogonal complement of col(b): x in col(b) <=> N x = 0."""
    if b.shape[1] == 0:
        return np.eye(6)
    return _null(b.T).T


def intersect(bases: list[np.ndarray]) -> np.ndarray:
    if not bases:
        return np.eye(6)
    rows = np.vstack([complement(b) for b in bases])
    return _null(rows)


def in_space(v: np.ndarray, space: np.ndarray, tol: float = 1e-6) -> bool:
    if space.shape[1] == 0:
        return bool(np.linalg.norm(v) < tol)
    coef, *_ = np.linalg.lstsq(space, v, rcond=None)
    return bool(np.linalg.norm(space @ coef - v) < tol * max(1.0, np.linalg.norm(v)))


@dataclass
class DofResult:
    cluster: list[str]
    free: int                       # dimension of the cluster's motion (relative to ground) over the mechanism
    declared: int                   # free - undeclared: the part of that motion the declared joints account for
    contradictory: list[str]        # declared motions (labels) of this cluster's constraints that cannot move
    free_twists: list[list[float]]
    undeclared: int = 0             # dimension of the cluster's motion with every declared joint at rest
    undeclared_twists: list[list[float]] = field(default_factory=list)


def analyse(constraints: list[Constraint], members: list[str], ground: str) -> list[DofResult]:
    parent = {m: m for m in members}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in constraints:
        if c.kind == RIGID and c.a in parent and c.b in parent:
            ra, rb = find(c.a), find(c.b)
            if ra != rb:
                parent[ra] = rb
    clusters: dict[str, list[str]] = {}
    for m in members:
        clusters.setdefault(find(m), []).append(m)
    g = find(ground) if ground in parent else None
    free_roots = [r for r in clusters if r != g]
    if not free_roots:
        return []
    col = {r: i for i, r in enumerate(free_roots)}
    n = 6 * len(free_roots)
    scale = max([1.0] + [float(np.linalg.norm(c.origin)) for c in constraints])

    def selector(ra: str | None, rb: str | None) -> np.ndarray:
        """6 x n matrix S with S t = t_a - t_b (ground twist = 0)."""
        s = np.zeros((6, n))
        if ra in col:
            s[:, 6 * col[ra]:6 * col[ra] + 6] += np.eye(6)
        if rb in col:
            s[:, 6 * col[rb]:6 * col[rb] + 6] -= np.eye(6)
        return s

    rows, joints = [], []
    for c in constraints:
        if c.kind == RIGID or c.a not in parent or c.b not in parent:
            continue
        ra, rb = find(c.a), find(c.b)
        if ra == rb:
            continue                                   # inside one rigid cluster: no relative motion left
        sel = selector(ra, rb)
        rows.append(complement(basis(c, scale)) @ sel)
        if c.declared_motion:
            v = basis(c, scale)[:, 0]
            joints.append((c, ra, rb, (v @ sel) / float(v @ v)))
    J = np.vstack(rows) if rows else np.zeros((0, n))
    M = _null(J)                                       # n x m: every small motion of the mechanism
    D = np.vstack([j[3] for j in joints]) @ M if joints else np.zeros((0, M.shape[1]))
    resid = M @ _null(D) if M.shape[1] else M          # motions with every declared joint at rest
    locked = {id(c) for c, _ra, _rb, rate in joints if np.linalg.norm(rate @ M) < 1e-9}
    out = []
    for root in free_roots:
        i = col[root]
        Pm = M[6 * i:6 * i + 6, :]
        Pr = resid[6 * i:6 * i + 6, :]
        free = _rank(Pm)
        und = _rank(Pr)
        contra = [c.label for c, ra, rb, _r in joints if id(c) in locked and root in (ra, rb)]
        unscale = np.array([1, 1, 1, scale, scale, scale], float)

        def tw(b: np.ndarray) -> list[list[float]]:
            o = _orth(b)
            return [[round(float(x), 6) for x in (o[:, k] * unscale)] for k in range(o.shape[1])]
        out.append(DofResult(cluster=sorted(clusters[root]), free=free, declared=free - und, contradictory=contra,
                             free_twists=tw(Pm), undeclared=und, undeclared_twists=tw(Pr)))
    return out
