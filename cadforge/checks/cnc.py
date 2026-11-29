"""CNC machining checks (CAD_RULES §7).

Rule ids owned here: CNC-WALL-01, CNC-POCKET-01, CNC-CORNER-01, CNC-HOLE-01, CNC-TOL-01.

Tool axis: the part's local +Z (3-axis machining from the top) unless contract.meta['tool_axis'] gives another
(method assumption: the contract has no machining-setup field). Concave edges come from OCCT BRepOffset_Analyse
(ChFiDS_Concave) - the API CAD_RULES §17 lists as unverified; verified on OCP 7.9.3.1 by
cadforge/tests/checks/test_checks_units.py (an L-profile has exactly one concave edge).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import Finding

from cadforge.checks import geom as G
from cadforge.checks.base import cached, check, part_cyls, part_name
from cadforge.checks.fdm import MIN_ARC_DEG, thin_clusters

_METALS = ("aluminium", "aluminum", "alu", "steel", "stainless", "brass", "bronze", "copper", "titanium")
MATERIAL_CLASSES = ("metal", "plastic")       # CNC-WALL-01 material_class values (pinned against the row's enum)


def material_class(ctx) -> str:
    m = ctx.contract.material.lower()
    return "metal" if any(k in m for k in _METALS) else "plastic"


def wall(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs t (thin-cluster median thickness, same sampling and per-level clustering as FDM-WALL-01: hard_min
    then warn_min), material_class (MATERIAL_CLASSES, from contract.material). params metal_hard_min,
    metal_warn_min, plastic_hard_min, plastic_warn_min."""
    from cadforge.checks.base import thresholds
    th = thresholds(ctx, rule)
    mc = material_class(ctx)
    out = []
    for cl in thin_clusters(ctx, rule, [float(th[f"{mc}_hard_min"]), float(th[f"{mc}_warn_min"])]):
        out += check(ctx, rule, {"t": cl["t"], "material_class": mc}, f"{mc} wall {cl['t']:.2f} mm (min "
                     f"{cl['t_min']:.2f}, {cl['n']} samples below {cl['level']:g})", targets=[part_name(ctx)],
                     measured={"t_mm": cl["t"], "t_min_mm": cl["t_min"], "samples": cl["n"], "level": cl["level"]},
                     at=cl["at"], at_bbox=(cl["lo"], cl["hi"]), method="trimesh ray+max_sphere")
    return out


def hole(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs depth (cylinder length), d of every round concave hole. params warn_depth_d, max_depth_d, min_d,
    special_tooling_depth_d."""
    out = []
    for c in part_cyls(ctx):
        if c.concave and c.is_full(MIN_ARC_DEG):
            out += check(ctx, rule, {"depth": c.length, "d": c.d}, f"drilled hole d{c.d:.2f} x {c.length:.1f} deep "
                         f"({c.length / c.d:.1f} D)", targets=[part_name(ctx)], at=c.centre)
    return out


def tolerance(ctx: Any, rule: RuleRow) -> list[Finding]:
    """Advice only (sev INFO: True)."""
    from cadforge.checks.base import param
    return check(ctx, rule, {}, f"untoleranced dimensions follow ISO 2768-{param(ctx, rule, 'default_class')}; "
                 "call out tighter ones", targets=[part_name(ctx)])


def _tool_axis(ctx) -> np.ndarray:
    a = np.asarray(ctx.contract.meta.get("tool_axis", (0, 0, 1)), float)
    return a / np.linalg.norm(a)


def concave_edges(ctx) -> list[dict]:
    """Concave edges (BRepOffset_Analyse, ChFiDS_Concave): {edge, line (bool), dir, length, mid, faces}."""
    def mk():
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.BRepOffset import BRepOffset_Analyse
        from OCP.ChFiDS import ChFiDS_Concave
        from OCP.GCPnts import GCPnts_AbscissaPoint
        from OCP.GeomAbs import GeomAbs_Line
        an = BRepOffset_Analyse(G.wrapped(ctx.shape), 0.01)
        out = []
        for e in G.edges(ctx.shape):
            types = [it.Type() for it in an.Type(e)]
            if not types or ChFiDS_Concave not in types:
                continue
            c = BRepAdaptor_Curve(e)
            u0, u1 = c.FirstParameter(), c.LastParameter()
            p0, p1, pm = c.Value(u0), c.Value(u1), c.Value(0.5 * (u0 + u1))
            d = np.array([p1.X() - p0.X(), p1.Y() - p0.Y(), p1.Z() - p0.Z()])
            ln = float(GCPnts_AbscissaPoint.Length_s(c))
            out.append({"edge": e, "line": c.GetType() == GeomAbs_Line,
                        "dir": d / np.linalg.norm(d) if np.linalg.norm(d) > 0 else d, "length": ln,
                        "mid": np.array([pm.X(), pm.Y(), pm.Z()])})
        return out
    return cached(ctx, "concave_edges", mk)


def internal_corner(ctx: Any, rule: RuleRow) -> list[Finding]:
    """CNC-CORNER-01. inputs sharp (a straight concave edge parallel to the tool axis), fillet_r (concave partial
    cylinder || tool axis), depth (its length along the axis). params depth_divisor."""
    ax = _tool_axis(ctx)
    out = []
    for e in concave_edges(ctx):
        if e["line"] and abs(float(np.dot(e["dir"], ax))) > 0.9999:
            out += check(ctx, rule, {"sharp": True, "fillet_r": 0.0, "depth": e["length"]},
                         f"sharp internal vertical corner ({e['length']:.1f} deep): a milling tool cannot cut it",
                         targets=[part_name(ctx)], at=e["mid"], fix_hint="fillet r >= depth/3 (tool radius)")
    for c in part_cyls(ctx):
        if c.concave and c.coverage_deg < 180 and abs(float(np.dot(c.axis, ax))) > 0.9999:
            out += check(ctx, rule, {"sharp": False, "fillet_r": c.radius, "depth": c.length},
                         f"internal corner r{c.radius:.2f} for {c.length:.1f} deep", targets=[part_name(ctx)],
                         at=c.centre)
    return out


def pocket_depth(ctx: Any, rule: RuleRow) -> list[Finding]:
    """CNC-POCKET-01 (WARN). inputs depth, width of every pocket: a planar floor facing the tool axis, below the
    part top, whose outer boundary edges are ALL concave (walls rise on every side); depth = part top along the
    tool axis - floor (D: conservative, assumes the surrounding walls reach the top), width = 2 x maximum
    inscribed circle of the floor (shapely). Floors bounded only by circles are drilled holes (CNC-HOLE-01).
    params depth_width_max."""
    import shapely
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    ax = _tool_axis(ctx)
    conc = concave_edges(ctx)
    lo, hi = G.bbox(ctx.shape)
    top = float(np.dot(hi, ax)) if ax[2] > 0 else float(np.dot(lo, ax))
    fm = None
    out = []
    for pf in G.planar_faces(ctx.shape):
        if float(np.dot(pf.normal, ax)) < 0.9999 or float(np.dot(pf.point, ax)) >= top - G.EPS:
            continue
        ex = TopExp_Explorer(BRepTools.OuterWire_s(pf.face), TopAbs_EDGE)
        edges, all_conc, all_lines_or_arcs = [], True, False
        while ex.More():
            e = TopoDS.Edge_s(ex.Current())
            ex.Next()
            hit = next((c for c in conc if c["edge"].IsSame(e)), None)
            if hit is None:
                all_conc = False
                break
            edges.append(hit)
            all_lines_or_arcs = all_lines_or_arcs or hit["line"]
        if not all_conc or not edges or not all_lines_or_arcs:
            continue                                   # an open step, or a round hole bottom
        fm = fm or G.tessellate(ctx.shape)
        tris = fm.mesh.triangles[fm.face_ids == pf.idx]
        e1, e2 = G._perp_basis(ax)
        poly = unary_union([Polygon([(float(np.dot(p, e1)), float(np.dot(p, e2))) for p in t]) for t in tris]).buffer(0)
        if poly.is_empty:
            continue
        width = 2.0 * float(shapely.maximum_inscribed_circle(poly, 0.01).length)
        depth = top - float(np.dot(pf.point, ax))
        out += check(ctx, rule, {"depth": depth, "width": width}, f"pocket {depth:.1f} deep x {width:.1f} wide",
                     targets=[part_name(ctx)], at=pf.point)
    return out
