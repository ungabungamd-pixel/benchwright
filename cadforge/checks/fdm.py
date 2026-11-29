"""FDM checks in the declared print orientation (CAD_RULES §4).

Rule ids owned here: FDM-WALL-01, FDM-OVH-01 (n_z < -sin(max_deg); golden 30/45/60 deg), FDM-BRG-01, FDM-HOLE-01..03,
FDM-PIN-01, FDM-FEAT-01, FDM-TEXT-01, FDM-BASE-01, FDM-THR-01, FDM-INS-01, FDM-BED-01, FDM-SNAP-01.

Orientation: the part is rotated so the contract's print `up` axis is +Z, bed at its min z. Findings report LOCAL
part coordinates. Each function measures its row's declared `inputs`; cadforge.rules.classify judges them.

Method decisions (D) taken here, each stated in its function:
- FDM-OVH-01 uses cadforge.rules.overhang_facets (n_z < -sin(max_deg) - eps), counts a horizontal ceiling held
  on fewer than 2 opposite sides as overhang (CAD_RULES text), and exempts the roofs of horizontal round holes:
  those are judged by FDM-HOLE-02 (otherwise every M3 horizontal hole would fail).
- FDM-BRG-01 span = 2 x the largest distance from any ceiling point to a SUPPORTED boundary piece (not the
  inscribed circle of the whole outline, which under-reads a bridge supported only on its short sides).
- FDM-WALL-01 flags a sample only when BOTH trimesh methods (ray and max_sphere) read below the limit: the sphere
  reads low at convex edges, the ray reads high in complex regions (thick_art); clusters of >= min_cluster points.
- FDM-FEAT-01 counts only protruding removed clusters, and defers fastener-boss walls to the maker's table.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from forge_interfaces.cad import PortType, RuleRow
from forge_interfaces.findings import Finding

from cadforge.checks import geom as G
from cadforge.checks import std
from cadforge.checks.base import (axial_extent_from, cached, check, each, find_coaxial, method, notice,
                                  oriented_shape, param,
                                  part_cyls, part_mesh, part_name, port_frame, thresholds, to_local, to_local_bbox,
                                  to_oriented)
from cadforge.checks.geom import CheckFail

MIN_ARC_DEG = 260.0            # method: a "round hole/pin" covers >= 260 deg of its axis (teardrops cover 270)
AXIS_TOL_DEG = 0.5             # method: a hole/pin "parallel to Z" within this
HORIZ_TOL = 0.01               # method (= FDM-HOLE-02 perp_dot_max): |axis . Z| below this is horizontal


# --------------------------------------------------------------------------------------------- FDM-WALL-01
def thickness_samples(ctx: Any, rule: RuleRow) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(points, thickness, local sample spacing) on the part surface (local frame), shared by FDM-WALL-01 and
    CNC-WALL-01. thickness = max(trimesh ray, max_sphere): BOTH methods must read thin.
    Sampling is allocated PER B-REP FACE so a small face never goes unsampled on a big part:
      budget N = clamp(total area / sample_spacing^2, samples, max_samples);
      every face wants area / sample_spacing^2 samples; under the budget all faces are scaled up to N; over it a
      per-face cap C is water-filled so sum(min(want, C)) = N - small faces keep the full density, only the big
      faces get sparser;
      within each face the samples are thinned to an even spacing (trimesh rejection radius sqrt(A / 3n)).
    The local spacing sqrt(A_face / n_face) of each sample is returned: the cluster radius scales with it.
    Method knobs (row param or default): samples 4000, max_samples 20000, sample_spacing 1.0, seed 0."""
    import trimesh
    from trimesh.points import remove_close
    fm = part_mesh(ctx, oriented=False)
    m = fm.mesh
    spacing = float(method(ctx, rule, "sample_spacing", 1.0))
    n_min = float(method(ctx, rule, "samples", 4000))
    n_max = float(method(ctx, rule, "max_samples", 20000))
    seed = int(method(ctx, rule, "seed", 0))

    def mk():
        nf = int(fm.face_ids.max()) + 1 if len(fm.face_ids) else 0
        areas = np.bincount(fm.face_ids, weights=m.area_faces, minlength=nf)
        want = areas / spacing ** 2
        total = float(want.sum())
        if total <= 0:
            raise CheckFail(f"{rule.id}: part has no surface area to sample")
        budget = min(n_max, max(n_min, total))
        if total <= budget:
            alloc = want * (budget / total)
        else:
            lo_c, hi_c = 0.0, float(want.max())
            for _ in range(100):                                    # water-filling: sum(min(want, C)) = budget
                c = 0.5 * (lo_c + hi_c)
                if float(np.minimum(want, c).sum()) > budget:
                    hi_c = c
                else:
                    lo_c = c
            alloc = np.minimum(want, lo_c)
        dens = np.where(areas > 0, alloc / np.maximum(areas, 1e-300), 0.0)
        w = m.area_faces * dens[fm.face_ids]
        pts, tri = trimesh.sample.sample_surface(m, int(math.ceil(3 * alloc.sum())) + 3 * nf, face_weight=w,
                                                 seed=seed)
        bf = fm.face_ids[tri]
        keep_p, keep_t, keep_s = [], [], []
        for f in np.unique(bf):
            sel = np.where(bf == f)[0]
            n_f = max(1, int(math.ceil(alloc[f])))
            r_f = math.sqrt(areas[f] / (3.0 * max(alloc[f], 1e-12)))
            if len(sel) > 1 and r_f > 0:
                _, mask = remove_close(pts[sel], r_f)
                sel = sel[mask]
            sel = sel[:n_f]
            keep_p.append(pts[sel])
            keep_t.append(tri[sel])
            keep_s.append(np.full(len(sel), math.sqrt(areas[f] / max(alloc[f], 1e-12))))
        P = np.concatenate(keep_p)
        T = np.concatenate(keep_t)
        S = np.concatenate(keep_s)
        if len(P) == 0:
            raise CheckFail(f"{rule.id}: no surface samples")
        nrm = m.face_normals[T]
        t_ray = trimesh.proximity.thickness(m, P, normals=nrm, method="ray")
        t_sph = trimesh.proximity.thickness(m, P, normals=nrm, method="max_sphere")
        return P, np.maximum(t_ray, t_sph), S
    return cached(ctx, ("thick2", spacing, n_min, n_max, seed), mk)


def thin_clusters(ctx: Any, rule: RuleRow, limits) -> list[dict]:
    """Thin-wall clusters, one LEVEL per limit (ascending, e.g. [hard_min, warn_min]): at each level the samples
    reading below the limit that are not already in a cluster of a lower level are clustered - two samples join when
    they are within max(r_a, r_b), r = max(cluster_radius 1.5, cluster_radius_factor 1.5 x the sample's local
    spacing) - and every cluster of >= min_cluster_points samples is returned with its level. So >= 5 samples under
    hard_min are an ERROR cluster even inside a larger region that is only under warn_min (CAD_RULES: 'clusters of
    >= 5 points below the limit'), and on a big part the radius follows the sparser sampling instead of breaking
    one thin region into sub-minimum fragments.
    -> [{level, t (median of the cluster), t_min, n, at, lo, hi}]"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    pts, t, sp = thickness_samples(ctx, rule)
    r0 = float(method(ctx, rule, "cluster_radius", 1.5))
    fac = float(method(ctx, rule, "cluster_radius_factor", 1.5))
    mc = int(method(ctx, rule, "min_cluster_points", 5))
    rad = np.maximum(r0, fac * sp)
    taken = np.zeros(len(pts), bool)
    out = []
    for lim in sorted(float(x) for x in limits):
        thin = np.where(np.isfinite(t) & (t < lim - G.EPS) & ~taken)[0]
        if len(thin) == 0:
            continue
        k = len(thin)
        pairs = cKDTree(pts[thin]).query_pairs(float(rad[thin].max()), output_type="ndarray")
        if len(pairs):
            d = np.linalg.norm(pts[thin][pairs[:, 0]] - pts[thin][pairs[:, 1]], axis=1)
            pairs = pairs[d <= np.maximum(rad[thin][pairs[:, 0]], rad[thin][pairs[:, 1]])]
        if len(pairs):
            g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(k, k))
            _, lab = connected_components(g, directed=False)
        else:
            lab = np.arange(k)
        for c in np.unique(lab):
            sel = thin[lab == c]
            if len(sel) < mc:
                continue
            taken[sel] = True
            out.append({"level": lim, "t": float(np.median(t[sel])), "t_min": float(np.min(t[sel])), "n": len(sel),
                        "at": pts[sel].mean(0), "lo": pts[sel].min(0), "hi": pts[sel].max(0)})
    return out


def wall(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-WALL-01. inputs t (median thickness of a thin cluster of one level), on_load_path
    (contract.meta['load_path']). params hard_min, warn_min, load_path_min, samples, min_cluster_points, methods.
    Levels: hard_min, warn_min (and load_path_min on a load path), see thin_clusters."""
    lp = bool(ctx.contract.meta.get("load_path"))
    th = thresholds(ctx, rule)
    levels = [float(th["hard_min"]), float(th["warn_min"])] + ([float(th["load_path_min"])] if lp else [])
    out = []
    for cl in thin_clusters(ctx, rule, levels):
        out += check(ctx, rule, {"t": cl["t"], "on_load_path": lp},
                     f"wall {cl['t']:.2f} mm thick (min {cl['t_min']:.2f}, {cl['n']} samples below {cl['level']:g})",
                     targets=[part_name(ctx)],
                     measured={"t_mm": cl["t"], "t_min_mm": cl["t_min"], "samples": cl["n"], "level": cl["level"]},
                     limit={"hard_min": th["hard_min"], "warn_min": th["warn_min"]}, at=cl["at"],
                     at_bbox=(cl["lo"], cl["hi"]), method="trimesh ray+max_sphere")
    return out


# --------------------------------------------------------------------------------------------- overhang / bridge
def _components(m, sel: np.ndarray) -> list[np.ndarray]:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if len(sel) == 0:
        return []
    idx = {int(f): i for i, f in enumerate(sel)}
    adj = m.face_adjacency
    mask = np.isin(adj[:, 0], sel) & np.isin(adj[:, 1], sel)
    e = adj[mask]
    k = len(sel)
    if len(e):
        a = np.array([idx[int(x)] for x in e[:, 0]])
        b = np.array([idx[int(x)] for x in e[:, 1]])
        g = coo_matrix((np.ones(len(a)), (a, b)), shape=(k, k))
        _, lab = connected_components(g, directed=False)
    else:
        lab = np.arange(k)
    return [sel[lab == c] for c in np.unique(lab)]


def _horizontal_hole_faces(ctx) -> set[int]:
    out: set[int] = set()
    for c in part_cyls(ctx, oriented=True):
        if c.concave and abs(float(c.axis[2])) < HORIZ_TOL and c.coverage_deg >= MIN_ARC_DEG - 1e-6:
            out.update(c.face_ids)
    return out


def _ceiling_regions(ctx, ceiling_nz: float, bed_tol: float, probe: float = 0.05):
    """Connected down-facing horizontal regions (n_z < ceiling_nz) above the bed, each with its supported
    boundary: the region outline is cut into <= 1 mm pieces; a piece is supported when the solid continues just
    outside and just below it (BRepClass3d probe `probe` mm out and down). bridge = supported on 2 opposite sides."""
    def mk():
        import shapely
        from shapely.geometry import MultiLineString, Polygon
        from shapely.ops import unary_union
        fm = part_mesh(ctx, oriented=True)
        m = fm.mesh
        zmin = float(m.bounds[0][2])
        nz = m.face_normals[:, 2]
        cz = m.triangles_center[:, 2]
        keep = (nz < ceiling_nz) & (cz > zmin + bed_tol)
        ex = _horizontal_hole_faces(ctx)
        if ex:                                        # the roof top of a round horizontal hole is FDM-HOLE-02's
            keep &= ~np.isin(fm.face_ids, list(ex))
        regions = _components(m, np.where(keep)[0])
        cls = G.Classifier(oriented_shape(ctx))
        out = []
        for reg in regions:
            tris = m.triangles[reg]
            poly = unary_union([Polygon(t[:, :2]) for t in tris if Polygon(t[:, :2]).area > 1e-12]).buffer(0)
            if poly.is_empty:
                continue
            z = float(np.mean(tris[:, :, 2]))
            sup_pts, sup_dirs, sup_segs = [], [], []
            for pg in (list(poly.geoms) if hasattr(poly, "geoms") else [poly]):
                for ring in [pg.exterior] + list(pg.interiors):
                    cs = np.asarray(ring.coords)[:, :2]
                    for a, b in zip(cs[:-1], cs[1:]):
                        L = float(np.linalg.norm(b - a))
                        if L < 1e-9:
                            continue
                        tvec = (b - a) / L
                        nrm = np.array([tvec[1], -tvec[0]])
                        if pg.contains(shapely.geometry.Point(*(0.5 * (a + b) + nrm * 1e-3))):
                            nrm = -nrm                          # point OUT of the region
                        n_p = max(1, int(math.ceil(L / 1.0)))
                        for k in range(n_p):
                            pa, pb = a + (b - a) * k / n_p, a + (b - a) * (k + 1) / n_p
                            mid = 0.5 * (pa + pb)
                            if cls.inside((mid[0] + nrm[0] * probe, mid[1] + nrm[1] * probe, z - probe)):
                                sup_pts.extend([pa, mid, pb])
                                sup_dirs.append(nrm)
                                sup_segs.append((tuple(pa), tuple(pb)))
            d = np.asarray(sup_dirs)
            opposite = bool(len(d) >= 2 and ((d @ d.T) < -0.7).any())
            out.append({"tris": reg, "poly": poly, "z": z, "area": float(m.area_faces[reg].sum()),
                        "opposite_supports": 2 if opposite else (1 if len(d) else 0),
                        "sup_pts": np.asarray(sup_pts), "sup_geom": MultiLineString(sup_segs) if sup_segs else None})
        return out
    return cached(ctx, ("ceilings", ceiling_nz, bed_tol, probe), mk)


def overhang(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-OVH-01. inputs overhang_area_mm2 (one connected region). params max_deg_from_vertical, min_area_mm2,
    bed_tol, ceiling_nz. Steep facets by cadforge.rules.overhang_facets; ceilings held on < 2 opposite sides are
    added (cantilevers); roofs of round horizontal holes are exempt (FDM-HOLE-02)."""
    from cadforge import rules as R
    th = thresholds(ctx, rule)
    fm = part_mesh(ctx, oriented=True)
    m = fm.mesh
    zmin = float(m.bounds[0][2])
    nz = m.face_normals[:, 2]
    steep = np.asarray(R.overhang_facets(nz, m.triangles_center[:, 2], zmin, th), bool)
    ex = _horizontal_hole_faces(ctx)
    if ex:
        steep &= ~np.isin(fm.face_ids, list(ex))
    cand = set(np.where(steep)[0].tolist())
    for reg in _ceiling_regions(ctx, float(th["ceiling_nz"]), float(th["bed_tol"])):
        if reg["opposite_supports"] < 2:
            cand.update(reg["tris"].tolist())
    out = []
    for reg in _components(m, np.array(sorted(cand), dtype=np.int64)):
        area = float(m.area_faces[reg].sum())
        w = m.area_faces[reg]
        c = (m.triangles_center[reg] * w[:, None]).sum(0) / w.sum()
        deg = float(R.facet_deg_from_vertical(float(nz[reg].min())))
        pts = m.triangles[reg].reshape(-1, 3)
        llo, lhi = to_local_bbox(ctx, pts.min(0), pts.max(0))
        out += check(ctx, rule, {"overhang_area_mm2": area},
                     f"unsupported overhang {area:.1f} mm2 tilted up to {deg:.0f} deg from vertical "
                     f"(limit {th['max_deg_from_vertical']:g})", targets=[part_name(ctx)],
                     measured={"area_mm2": area, "deg_from_vertical": deg},
                     limit={"deg": th["max_deg_from_vertical"], "area_mm2": th["min_area_mm2"]},
                     at=to_local(ctx, c), at_bbox=(llo, lhi), method="trimesh face normals")
    return out


def bridge(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-BRG-01. inputs span_mm, opposite_supports. params warn_span, max_span, ceiling_nz,
    min_opposite_supports. span = 2 x max distance from the ceiling to its supported boundary (coarse 0.25 mm grid,
    then a refined grid with EXACT distances to the supported segments around the 5 best points)."""
    import shapely
    from scipy.spatial import cKDTree
    th = thresholds(ctx, rule)
    ovh_bed = 0.05                   # method: bed contact tolerance (= FDM-OVH-01 bed_tol)
    grid = float(method(ctx, rule, "grid", 0.25))
    out = []
    for reg in _ceiling_regions(ctx, float(th["ceiling_nz"]), ovh_bed):
        if reg["opposite_supports"] < int(th["min_opposite_supports"]) or len(reg["sup_pts"]) == 0:
            continue
        poly, sup, geom = reg["poly"], reg["sup_pts"], reg["sup_geom"]
        x0, y0, x1, y1 = poly.bounds
        gx, gy = np.meshgrid(np.arange(x0 + grid / 2, x1, grid), np.arange(y0 + grid / 2, y1, grid))
        gx, gy = gx.ravel(), gy.ravel()
        if len(gx) == 0:
            continue
        ins = shapely.contains_xy(poly, gx, gy)
        P = np.stack([gx[ins], gy[ins]], 1)
        if len(P) == 0:
            continue
        tree = cKDTree(sup)
        dist, _ = tree.query(P)
        best_d, best_p = -1.0, None
        for k in np.argsort(-dist)[:5]:
            c0 = P[int(k)]
            fx, fy = np.meshgrid(np.linspace(c0[0] - grid, c0[0] + grid, 21), np.linspace(c0[1] - grid, c0[1] + grid, 21))
            fx, fy = fx.ravel(), fy.ravel()
            ii = shapely.contains_xy(poly, fx, fy)
            if not ii.any():
                continue
            fd = shapely.distance(shapely.points(fx[ii], fy[ii]), geom)
            j = int(np.argmax(fd))
            if fd[j] > best_d:
                best_d, best_p = float(fd[j]), np.array([fx[ii][j], fy[ii][j]])
        if best_p is None:
            best_d, best_p = float(dist.max()), P[int(np.argmax(dist))]
        span = 2.0 * best_d
        out += check(ctx, rule, {"span_mm": span, "opposite_supports": reg["opposite_supports"]},
                     f"bridge span {span:.2f} mm", targets=[part_name(ctx)],
                     measured={"span_mm": span, "area_mm2": reg["area"]},
                     limit={"warn_span": th["warn_span"], "max_span": th["max_span"]},
                     at=to_local(ctx, [best_p[0], best_p[1], reg["z"]]), method="ceiling support analysis")
    return out


# --------------------------------------------------------------------------------------------- holes / pins
def _vertical(c: G.CylFeature) -> bool:
    return abs(float(c.axis[2])) >= math.cos(math.radians(AXIS_TOL_DEG))


def hole_min(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-HOLE-01. inputs d of every round concave hole with axis || Z (print frame). params min_d."""
    out = []
    for c in part_cyls(ctx, oriented=True):
        if c.concave and _vertical(c) and c.is_full(MIN_ARC_DEG):
            out += check(ctx, rule, {"d": c.d}, f"vertical hole d{c.d:.2f} (drill after printing)",
                         targets=[part_name(ctx)], limit={"min_d": param(ctx, rule, "min_d")},
                         at=to_local(ctx, c.centre), method="BRepAdaptor cylinder")
    return out


def _has_teardrop(ctx, c: G.CylFeature, roof_deg: float) -> bool:
    for t in ctx.tags or []:
        if t.get("teardrop") and t.get("origin") is not None:
            if G.point_line_distance(to_oriented(ctx, t["origin"]), c.point, c.axis) < 0.05:
                return True
    # geometric: the round hole's uncovered arc (>= 60 deg, method) is centred on +Z within 15 deg (the roof
    # planes replaced its top); roof_deg is the features.py teardrop angle the tag path states
    return c.gap_dir is not None and c.gap_deg >= 60 and float(c.gap_dir[2]) >= math.cos(math.radians(15))


def hole_horizontal(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-HOLE-02. inputs d, teardrop of every round concave hole with |axis . Z| < perp_dot_max. params
    perp_dot_max, warn_d, max_d, teardrop_deg. teardrop = a features.py tag on the axis, or the hole's missing arc
    centred on +Z."""
    pd = float(param(ctx, rule, "perp_dot_max"))
    roof = float(param(ctx, rule, "teardrop_deg"))
    out = []
    for c in part_cyls(ctx, oriented=True):
        if not (c.concave and abs(float(c.axis[2])) < pd and c.is_full(MIN_ARC_DEG)):
            continue
        td = _has_teardrop(ctx, c, roof)
        out += check(ctx, rule, {"d": c.d, "teardrop": td}, f"horizontal hole d{c.d:.2f} without a {roof:g} deg "
                     "teardrop roof", targets=[part_name(ctx)], at=to_local(ctx, c.centre),
                     limit={"warn_d": param(ctx, rule, "warn_d"), "max_d": param(ctx, rule, "max_d")},
                     method="BRepAdaptor cylinder")
    return out


_FIT_CRITICAL = {PortType.hole_clear, PortType.cbore, PortType.hole_tap, PortType.hole_selftap,
                 PortType.hole_insert, PortType.bore, PortType.nut_trap}


def hole_undersize(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-HOLE-03 (advice). inputs fit_critical. params hole_comp_radius."""
    ports = sorted(n for n, p in ctx.contract.ports.items() if p.type in _FIT_CRITICAL)
    if not ports:
        return []
    comp = param(ctx, rule, "hole_comp_radius")
    return check(ctx, rule, {"fit_critical": True}, f"printed fit-critical holes come out undersize: apply the "
                 f"profile hole_comp_radius ({comp:g}) in the slicer or drill: {', '.join(ports)}",
                 targets=[part_name(ctx)] + ports, measured={"ports": len(ports)})


def pin(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-PIN-01. inputs d, on_load_path of every round convex cylinder || Z. params hard_min_d, warn_min_d,
    load_path_min_d."""
    lp = bool(ctx.contract.meta.get("load_path"))
    out = []
    for c in part_cyls(ctx, oriented=True):
        if (not c.concave) and _vertical(c) and c.is_full(MIN_ARC_DEG):
            out += check(ctx, rule, {"d": c.d, "on_load_path": lp}, f"vertical pin d{c.d:.2f} prints as perimeters "
                         "only", targets=[part_name(ctx)], at=to_local(ctx, c.centre), method="BRepAdaptor cylinder")
    return out


# --------------------------------------------------------------------------------------------- FDM-FEAT-01
def small_feature(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-FEAT-01 (WARN). inputs feature_size = thickness (2 x largest inscribed radius) of a voxel cluster that a
    morphological opening removes. params min_feature, opening_radius [lo, hi] (the mean is used), voxel_pitch.
    Opening = EDT erosion + EDT dilation (scipy) of a slice-rasterized voxel grid. A removed cluster counts only if
    it PROTRUDES: depth (max distance from the opened solid) > min_depth 1.0 mm AND >= min_aspect 2 x its thickness
    (method) - so a thin plate region is left to FDM-WALL-01 and edge-rounding residue is ignored. The walls of
    fastener bosses (hole_insert / hole_selftap ports) are governed by the maker's table (FDM-INS-01 cnck min_wall,
    FAST-BOSS-01), which outranks this generic guide value (CAD_RULES §0 source order), so clusters on a fastener
    boss axis are skipped. The pitch is coarsened above max_voxels 6e6 (reported)."""
    from scipy import ndimage
    rr = param(ctx, rule, "opening_radius")
    r = float(np.mean(rr)) if isinstance(rr, (list, tuple)) else float(rr)
    pitch = float(param(ctx, rule, "voxel_pitch"))
    max_vox = float(method(ctx, rule, "max_voxels", 6.0e6))
    min_depth = float(method(ctx, rule, "min_depth", 1.0))
    min_vox = int(method(ctx, rule, "min_voxels", 8))
    min_aspect = float(method(ctx, rule, "min_aspect", 2.0))
    bosses = []
    for p in ctx.contract.ports.values():
        if p.type in (PortType.hole_insert, PortType.hole_selftap):
            o, z, _ = port_frame(p)
            if p.type is PortType.hole_insert:
                ins = std.insert(ctx, p.insert)
                rmax = float(ins["hole"]) / 2 + float(ins["min_wall"]) + 0.5
            else:
                rmax = std.self_tap(ctx, p.thread)["boss_od_min"] / 2 + 0.5
            bosses.append((to_oriented(ctx, o), to_oriented(ctx, z), rmax))
    m = part_mesh(ctx, oriented=True).mesh
    lo, hi = m.bounds
    n_est = float(np.prod((hi - lo) / pitch + 2 * (r / pitch + 2)))
    if n_est > max_vox:
        pitch = pitch * (n_est / max_vox) ** (1 / 3)
    vox, origin = _voxelize(m, pitch, pad=int(math.ceil(r / pitch)) + 2)
    if vox.sum() == 0:
        raise CheckFail("FDM-FEAT-01: voxelization empty")
    d_in = ndimage.distance_transform_edt(vox) * pitch
    eroded = d_in > r
    opened = (ndimage.distance_transform_edt(~eroded) * pitch <= r) if eroded.any() else np.zeros_like(vox)
    removed = vox & ~opened
    if not removed.any():
        return []
    lab, nlab = ndimage.label(removed)
    dist_to_open = ndimage.distance_transform_edt(~opened) * pitch if opened.any() else np.full(vox.shape, np.inf)
    out = []
    for k in range(1, nlab + 1):
        sel = lab == k
        cnt = int(sel.sum())
        if cnt < min_vox:
            continue
        depth = float(dist_to_open[sel].max())
        thick = 2.0 * float(d_in[sel].max())
        if depth <= min_depth + G.EPS or depth < min_aspect * thick - G.EPS:
            continue
        idx = np.argwhere(sel)
        c = origin + (idx.mean(0) + 0.5) * pitch
        if any(G.point_line_distance(c, bo, bz) <= br for bo, bz, br in bosses):
            continue
        llo, lhi = to_local_bbox(ctx, origin + idx.min(0) * pitch, origin + (idx.max(0) + 1) * pitch)
        out += check(ctx, rule, {"feature_size": thick}, f"small feature {thick:.2f} mm thick, sticks out "
                     f"{depth:.1f} mm ({cnt * pitch ** 3:.1f} mm3)", targets=[part_name(ctx)],
                     measured={"feature_size": thick, "depth_mm": depth, "volume_mm3": cnt * pitch ** 3,
                               "pitch": pitch},
                     limit={"min_feature": param(ctx, rule, "min_feature")}, at=to_local(ctx, c),
                     at_bbox=(llo, lhi), method="voxel opening")
    return out


def _voxelize(m, pitch: float, pad: int) -> tuple[np.ndarray, np.ndarray]:
    """Solid voxel grid by z-slices: triangle/plane segments (trimesh.intersections.mesh_plane) filled with an
    even-odd scanline per grid row. Slices and scanlines carry a sub-micron offset so they never pass exactly
    through a vertex (two triangles rounding a shared crossing differently would otherwise drop it)."""
    from trimesh.intersections import mesh_plane
    lo, hi = m.bounds
    origin = lo - pad * pitch
    shape = np.ceil((hi - lo) / pitch).astype(int) + 2 * pad
    vox = np.zeros(shape, bool)
    ys = origin[1] + (np.arange(shape[1]) + 0.5) * pitch
    jitter = 1.2345e-5 * math.pi
    for k in range(shape[2]):
        z = origin[2] + (k + 0.5) * pitch + jitter
        if z <= lo[2] or z >= hi[2]:
            continue
        segs = mesh_plane(m, plane_normal=[0, 0, 1], plane_origin=[0, 0, z])
        if len(segs) == 0:
            continue
        x0, y0, x1, y1 = segs[:, 0, 0], segs[:, 0, 1], segs[:, 1, 0], segs[:, 1, 1]
        ylo, yhi = np.minimum(y0, y1), np.maximum(y0, y1)
        for j, yc in enumerate(ys):
            y = yc + jitter
            hit = (ylo <= y) & (y < yhi)
            if not hit.any():
                continue
            xa, ya, xb, yb = x0[hit], y0[hit], x1[hit], y1[hit]
            xc = np.sort(xa + (y - ya) * (xb - xa) / (yb - ya))
            if len(xc) % 2:
                xc = xc[:-1]
            for a, b in zip(xc[0::2], xc[1::2]):
                i0 = int(np.ceil((a - origin[0]) / pitch - 0.5))
                i1 = int(np.floor((b - origin[0]) / pitch - 0.5))
                if i1 >= i0:
                    vox[max(i0, 0):min(i1, shape[0] - 1) + 1, j, k] = True
    return vox, origin


# --------------------------------------------------------------------------------------------- tag-based rules
def text(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-TEXT-01 (WARN). inputs text_kind (embossed|engraved), stroke, on_vertical_face, height - from `text`
    feature tags {kind: text, mode, stroke, height, vertical}. No tag -> no text to judge."""
    out = []
    for t in ctx.tags or []:
        if t.get("kind") != "text":
            continue
        vals = {"text_kind": "engraved" if str(t.get("mode", "emboss")).startswith("engrav") else "embossed",
                "stroke": float(t.get("stroke", math.inf)), "on_vertical_face": bool(t.get("vertical", False)),
                "height": float(t.get("height", math.inf))}
        out += check(ctx, rule, vals, f"{vals['text_kind']} text stroke {vals['stroke']} / height {vals['height']}",
                     targets=[part_name(ctx)], at=t.get("origin"))
    return out


def thread(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-THR-01 (WARN). inputs thread_d from `thread` feature tags {kind: thread, d}. Helical faces are not
    detected geometrically (UNVERIFIED); threads are cosmetic by convention (CAD_RULES §13)."""
    out = []
    for t in ctx.tags or []:
        if t.get("kind") == "thread" and t.get("d") is not None:
            out += check(ctx, rule, {"thread_d": float(t["d"])}, f"modelled thread M{t['d']:g}: use a tap (0.90 D), "
                         "a self-tap (0.96 D) or a heat-set insert", targets=[part_name(ctx)], at=t.get("origin"))
    return out


# --------------------------------------------------------------------------------------------- FDM-BASE-01
def to_local_bbox_oriented(ctx, lo, hi):
    """Local-frame box -> its axis-aligned box in the print orientation."""
    pts = np.array([[x, y, zz] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for zz in (lo[2], hi[2])])
    o = np.array([to_oriented(ctx, q) for q in pts])
    return o.min(0), o.max(0)


def base_edges(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-BASE-01 (WARN/INFO). inputs unchamfered_mating_bed_edges (face ports whose face reaches the bed with no
    chamfer), bed_or_down_fillets (convex partial horizontal cylinders whose lowest line is on the bed),
    large_part (footprint > 100 mm, method), base_corner_r (smallest convex vertical corner radius touching the
    bed). params chamfer_min, chamfer_max, chamfer_deg, base_corner_r_min."""
    bed_tol = 0.05
    sh = oriented_shape(ctx)
    lo, hi = G.bbox(sh)
    zmin = float(lo[2])
    cyl = part_cyls(ctx, oriented=True)
    fillets = [c for c in cyl if not c.concave and abs(float(c.axis[2])) < HORIZ_TOL and c.coverage_deg < 180
               and abs((float(c.point[2]) - c.radius) - zmin) <= bed_tol]
    sharp = []
    from cadforge.checks.part import FACE_PLANE_TOL, face_support
    for name, p in ctx.contract.ports.items():
        if p.type is not PortType.face:
            continue
        o, z, _ = port_frame(p)
        zo = to_oriented(ctx, z)
        if abs(float(zo[2])) > 0.01:
            continue                    # only vertical mating faces have a bed edge
        nd, faces, _how = face_support(ctx, o, z, FACE_PLANE_TOL)   # the face(s) the port actually sits on
        if nd < 0.9999:
            continue                    # no mating face at the port: PART-PORT-01's finding
        for f in faces:
            flo, fhi = G.bbox(f.face)
            olo, _ohi = to_local_bbox_oriented(ctx, flo, fhi)
            if float(olo[2]) <= zmin + bed_tol:
                sharp.append(name)
                break
    large = bool(max(hi[0] - lo[0], hi[1] - lo[1]) > float(method(ctx, rule, "large_part_mm", 100.0)))
    corners = [c.radius for c in cyl if (not c.concave) and _vertical(c) and c.coverage_deg < 180
               and min(c.point[2] + c.axis[2] * c.t_range[0], c.point[2] + c.axis[2] * c.t_range[1]) <= zmin + bed_tol]
    rmin = min(corners) if corners else math.inf
    vals = {"unchamfered_mating_bed_edges": len(sharp), "bed_or_down_fillets": len(fillets), "large_part": large,
            "base_corner_r": rmin}
    msg = []
    if sharp:
        msg.append(f"mating faces {sharp} reach the bed with a sharp edge: add a 0.3-0.5 x 45 deg chamfer")
    if fillets:
        msg.append(f"{len(fillets)} fillet(s) on bed edges (elephant foot / overhang)")
    if large and rmin < math.inf:
        msg.append(f"large part base corner r{rmin:.1f}")
    return check(ctx, rule, vals, "; ".join(msg) or "bed edges", targets=[part_name(ctx)] + sharp)


# --------------------------------------------------------------------------------------------- FDM-INS-01
def insert(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-INS-01 for every hole_insert port. inputs hole_d, table_hole, ligament (min hole wall to outer face,
    exact B-rep rays, refined: see `ligament`), table_min_wall, depth (from the port mouth), table_L, insert_od
    (the real insert OD for the §12.3/§13 boss-wall WARN: std.insert_od, conf U, None where CAD_RULES has none).
    params hole_tol, depth_margin (U). A port with no coaxial hole is PART-PORT-01's finding (hole_d = inf here
    too). Each port is judged on its own: a port that cannot be evaluated is a CHECK-FAIL that does not drop the
    other ports' findings."""
    cyls = part_cyls(ctx)

    def one(item):
        name, p = item
        ins = std.insert(ctx, p.insert)
        tconf = std.conf(ctx, "heat_set_insert", p.insert)
        od, od_conf = std.insert_od(ctx, p.insert)
        o, z, _ = port_frame(p)
        cand = find_coaxial(cyls, o, z, concave=True, max_offset=0.5, max_angle_deg=1.0, near=0.5)
        if cand:
            c = cand[0][0]
            lig, at = ligament(ctx, c)
            vals = {"hole_d": c.d, "ligament": math.inf if lig is None else lig, "depth": axial_extent_from(c, o, z)}
        else:
            vals, at = {"hole_d": math.inf, "ligament": math.inf, "depth": 0.0}, o
        vals.update(table_hole=float(ins["hole"]), table_min_wall=float(ins["min_wall"]), table_L=float(ins["L"]),
                    insert_od=od)
        boss = ("" if od is None or not math.isfinite(vals["hole_d"]) else
                f", wall around the insert OD {od:g}: {vals['ligament'] - (od - vals['hole_d']) / 2:.2f}")
        return check(ctx, rule, vals, f"{name}: insert hole d{vals['hole_d']:.3f} (table {ins['hole']}), wall "
                     f"{vals['ligament']:.3f} (min {ins['min_wall']}){boss}, depth {vals['depth']:.2f} "
                     f"(L {ins['L']} + margin)", targets=[part_name(ctx), name], at=at,
                     measured={k: v for k, v in vals.items() if v is not None},
                     value_conf={"table_hole": tconf, "table_min_wall": tconf, "table_L": tconf, "insert_od": od_conf})
    ports = [(n, p) for n, p in ctx.contract.ports.items() if p.type is PortType.hole_insert]
    return each(rule, ports, one, label=lambda it: it[0])


def ligament(ctx_or_shape: Any, c: G.CylFeature, n_rays: int = 24, n_levels: int = 5) -> tuple[float | None, Any]:
    """Minimum material thickness from a hole wall to the outer skin, through material, on exact B-rep rays
    (IntCurvesFace). None if no sample point lies in material.
    1. coarse: radial rays at n_levels heights x n_rays angles, starting 1e-5 outside the hole wall (in material);
    2. refine (Nelder-Mead, from the best coarse samples): (a) radial rays over (angle, height) - converges on the
       exact distance to an outer face parallel to the axis whatever its angle to the coarse rays; (b) rays tilted
       up to 60 deg along the axis over (angle, height, tilt) - the perpendicular distance to an outer face inclined
       to the axis (draft, chamfer), counted only when the ray leaves the material through a face that is NOT one
       of the hole's own faces or their neighbours (mouth / floor), so a tilted ray never reads the rim as a wall.
    Memoised per context and hole (FDM-INS-01 and FAST-EDGE-01 share it)."""
    is_ctx = hasattr(ctx_or_shape, "contract")
    shape = ctx_or_shape.shape if is_ctx else ctx_or_shape
    if is_ctx:
        key = ("ligament", tuple(c.face_ids), round(c.radius, 9), n_rays, n_levels)
        return cached(ctx_or_shape, key, lambda: _ligament(ctx_or_shape, shape, c, n_rays, n_levels))
    return _ligament(None, shape, c, n_rays, n_levels)


def _ligament(ctx, shape, c: G.CylFeature, n_rays: int, n_levels: int):
    from scipy.optimize import minimize
    if ctx is not None:
        caster = cached(ctx, "raycaster", lambda: G.RayCaster(shape))
        cls = cached(ctx, "classifier", lambda: G.Classifier(shape))
    else:
        caster, cls = G.RayCaster(shape), G.Classifier(shape)
    fidx = caster.face_index
    own = set(c.face_ids)
    near_faces = own | fidx.neighbours(own)          # the hole's faces and the faces sharing an edge with them
    e1, e2 = G._perp_basis(c.axis)
    t0, t1 = c.t_range
    pad = min(0.2, (t1 - t0) / 4)
    lo_t, hi_t = t0 + pad, t1 - pad
    eps = 1e-5
    max_tilt = math.radians(60.0)

    def ray(a: float, t: float, tilt: float = 0.0, skip_near: bool = False):
        t = min(max(t, lo_t), hi_t)
        rad = math.cos(a) * e1 + math.sin(a) * e2
        start = c.at(t) + rad * (c.radius + eps)
        if not cls.inside(start):
            return None
        d = math.cos(tilt) * rad + math.sin(tilt) * c.axis
        hit = caster.first_hit(start, d, tmin=1e-9)
        if hit is None:
            return None
        dist, face = hit
        if face in own or (skip_near and face in near_faces):
            return None
        return dist + eps, start + d * dist

    samples = []
    for t in np.linspace(lo_t, hi_t, max(1, n_levels)):
        for a in np.linspace(0, 2 * math.pi, n_rays, endpoint=False):
            r = ray(float(a), float(t))
            if r is not None:
                samples.append((r[0], float(a), float(t), r[1]))
    if not samples:
        return None, None
    samples.sort(key=lambda s: s[0])
    best, best_at = samples[0][0], samples[0][3]
    da = 2 * math.pi / n_rays
    dt = (hi_t - lo_t) / max(1, n_levels - 1) if n_levels > 1 else 0.0
    starts = []
    for s in samples:                                   # the best coarse samples that are not neighbours
        if all(abs(((s[1] - q[1] + math.pi) % (2 * math.pi)) - math.pi) > 1.5 * da or abs(s[2] - q[2]) > 1.5 * dt
               for q in starts):
            starts.append(s)
        if len(starts) >= 3:
            break
    big = 1e9

    def f_rad(x):
        r = ray(float(x[0]), float(x[1]))
        return big if r is None else r[0]

    def f_tilt(x):
        tilt = float(x[2])
        if abs(tilt) > max_tilt:
            return big
        r = ray(float(x[0]), float(x[1]), tilt, skip_near=True)
        return big if r is None else r[0]

    opts = {"xatol": 1e-7, "fatol": 1e-8, "maxiter": 400}
    for s in starts:
        x0 = np.array([s[1], s[2]])
        res = minimize(f_rad, x0, method="Nelder-Mead",
                       options={**opts, "initial_simplex": [x0, x0 + [da / 2, 0], x0 + [0, max(dt / 2, 1e-3)]]})
        cands = [(res.fun, res.x[0], res.x[1], 0.0)]
        x1 = np.array([res.x[0], res.x[1], 0.0])
        res2 = minimize(f_tilt, x1, method="Nelder-Mead",
                        options={**opts, "initial_simplex": [x1, x1 + [da / 2, 0, 0], x1 + [0, max(dt / 2, 1e-3), 0],
                                                             x1 + [0, 0, math.radians(20)]]})
        cands.append((res2.fun, res2.x[0], res2.x[1], res2.x[2]))
        for val, a, t, tilt in cands:
            if val < best - 1e-12 and val < big:
                r = ray(float(a), float(t), float(tilt), skip_near=abs(tilt) > 0)
                if r is not None:
                    best, best_at = r[0], r[1]
    return best, best_at


# --------------------------------------------------------------------------------------------- FDM-BED-01
def bed(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-BED-01. inputs bbox_x, bbox_y, bbox_z in the print orientation (XY swapped when that fits the bed
    better: a part may be rotated 90 deg on the bed). params build_volume (U placeholder until set: caps to WARN)."""
    bv = [float(x) for x in param(ctx, rule, "build_volume")]
    lo, hi = G.bbox(oriented_shape(ctx))
    sx, sy, sz = (hi - lo).tolist()
    if max(sx - bv[0], sy - bv[1]) > max(sy - bv[0], sx - bv[1]):
        sx, sy = sy, sx
    return check(ctx, rule, {"bbox_x": sx, "bbox_y": sy, "bbox_z": sz}, f"part {[round(sx, 1), round(sy, 1), round(sz, 1)]}"
                 f" does not fit the build volume {bv} in its print orientation: the planner must split it",
                 targets=[part_name(ctx)])


# --------------------------------------------------------------------------------------------- FDM-SNAP-01
SNAP_STATIONS = (0.25, 0.5, 0.75)    # method: thickness stations along the measured beam (fractions of l)
SNAP_TOL_ABS, SNAP_TOL_REL = 0.1, 0.10   # method: measured l / h may differ from snap {l, h} by max(abs, rel x value)


def snap_beam(ctx: Any, p) -> dict:
    """Measure the cantilever at a snap_hook port on exact B-rep rays (local frame). Port convention (D, the design
    does not fix one): origin = centre of the beam's ROOT section (where it leaves the body), z = along the beam
    from root to tip, x = the thickness direction (h is measured along x, the beam deflects along x).
      l = from the root along +z to where the material ends (the tip);
      thickness t(s) at SNAP_STATIONS x l = the chord along +-x through the beam centreline;
      room = the free space beside the beam along +x or -x (the larger side, the smallest over the stations): the
      beam needs room to deflect (a beam merged into a wall shows up as a chord far thicker than h).
    -> {present, why, l, h (root thickness: t(0.25 l), de-tapered for a tapered beam), stations [(s, t)], room}."""
    def mk():
        caster = cached(ctx, "raycaster", lambda: G.RayCaster(ctx.shape))
        cls = cached(ctx, "classifier", lambda: G.Classifier(ctx.shape))
        o, z, x = port_frame(p)
        x = x - z * float(np.dot(x, z))
        x = x / np.linalg.norm(x)
        eps = 1e-4
        absent = {"present": False, "l": 0.0, "h": 0.0, "stations": []}
        if not cls.inside(o + z * eps):
            return {**absent, "why": "no material just beyond the root along the port +z"}
        lz = caster.first(o + z * eps, z)
        if lz is None:
            return {**absent, "why": "the material along +z never ends (not a beam)"}
        length = lz + eps
        stations, room = [], math.inf
        for frac in SNAP_STATIONS:
            c = o + z * (frac * length)
            if not cls.inside(c):
                return {**absent, "l": length, "why": f"no material on the beam centreline at {frac:.0%} of l"}
            ap, am = caster.first(c, x), caster.first(c, -x)
            if ap is None or am is None:
                return {**absent, "l": length, "why": f"no beam surface along +-x at {frac:.0%} of l"}
            gp = caster.first(c + x * (ap + 1e-4), x)
            gm = caster.first(c - x * (am + 1e-4), -x)
            room = min(room, max(math.inf if gp is None else gp, math.inf if gm is None else gm))
            stations.append((frac * length, ap + am))
        tapered = bool(p.meta.get("tapered", False))
        s0, t0 = stations[0]
        h = t0 / (1.0 - 0.5 * s0 / length) if tapered else t0
        return {"present": True, "why": "", "l": length, "h": h, "stations": stations, "room": room}
    return cached(ctx, ("snap_beam", tuple(p.origin), tuple(p.z), tuple(p.x), bool(p.meta.get("tapered", False))), mk)


def snap(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FDM-SNAP-01 for snap_hook ports with snap {l, h, y}. inputs h, l (MEASURED: snap_beam), y (snap: the
    deflection cannot be measured on the unloaded part), tapered (port.meta), material (contract), repeated
    (port.meta). The strain is judged on the measured h and l. Not expressible in the row's sev, so built here as
    ERROR notices (CAD_RULES §4: the contract parameters are 'checked against measured geometry'): the hook is
    absent (no cantilever at the port), its measured l / h differ from snap {l, h} by more than
    max(SNAP_TOL_ABS, SNAP_TOL_REL x value), or it has less free space than y beside it on both sides. A material
    without a permissible strain is a CHECK-FAIL (missing key). Each port on its own (one port's CHECK-FAIL keeps
    the others' findings)."""
    from forge_interfaces.findings import Severity
    mat = ctx.contract.material.upper()

    def one(item):
        name, p = item
        if not p.snap or not all(k in p.snap for k in ("l", "h", "y")):
            raise CheckFail(f"port {name} has no snap {{l, h, y}}")
        tg = [part_name(ctx), name]
        decl = {"h": float(p.snap["h"]), "y": float(p.snap["y"]), "l": float(p.snap["l"])}
        tapered = bool(p.meta.get("tapered", False))
        b = snap_beam(ctx, p)
        if not b["present"]:
            return [notice(rule, f"{name}: no snap hook at the port ({b['why']}); contract snap l {decl['l']:g}, "
                           f"h {decl['h']:g}", severity=Severity.ERROR, targets=tg, at=p.origin,
                           measured={"l_mm": b["l"], "present": False}, method="snap beam rays")]
        out = []
        bad = []
        if abs(b["l"] - decl["l"]) > max(SNAP_TOL_ABS, SNAP_TOL_REL * decl["l"]):
            bad.append(f"l {b['l']:.3f} vs {decl['l']:g}")
        for s_, t_ in b["stations"]:
            want = decl["h"] * ((1.0 - 0.5 * s_ / decl["l"]) if tapered else 1.0)
            if abs(t_ - want) > max(SNAP_TOL_ABS, SNAP_TOL_REL * want):
                bad.append(f"thickness {t_:.3f} at {s_:.2f} mm vs {want:.3f}")
                break
        if b["room"] < decl["y"] - G.EPS:
            bad.append(f"room to deflect {b['room']:.3f} < y {decl['y']:g} on both sides")
        if bad:
            out.append(notice(rule, f"{name}: snap hook geometry differs from the contract snap {{l, h, y}}: "
                              + "; ".join(bad), severity=Severity.ERROR, targets=tg, at=p.origin,
                              measured={"l_mm": b["l"], "h_mm": b["h"]}, method="snap beam rays"))
        vals = {"h": b["h"], "y": decl["y"], "l": b["l"], "tapered": tapered, "material": mat,
                "repeated": bool(p.meta.get("repeated", False))}
        eps = (vals["h"] * vals["y"] / (float(param(ctx, rule, "deflection_coeff_tapered")) * vals["l"] ** 2)
               if tapered else float(param(ctx, rule, "strain_coeff")) * vals["h"] * vals["y"] / vals["l"] ** 2)
        out += check(ctx, rule, vals, f"{name}: snap strain {eps:.4f} on the measured beam l {b['l']:.2f}, h "
                     f"{b['h']:.2f} ({ctx.contract.material})", targets=tg, at=p.origin,
                     measured={"strain": eps, "l_mm": b["l"], "h_mm": b["h"], "y_mm": decl["y"]},
                     method="snap beam rays")
        return out
    ports = [(n, p) for n, p in ctx.contract.ports.items() if p.type is PortType.snap_hook]
    return each(rule, ports, one, label=lambda it: it[0])
