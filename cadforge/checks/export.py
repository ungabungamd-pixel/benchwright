"""Export integrity A15/A16 (CAD_RULES §11).

Rule ids owned here: EXP-STEP-01, EXP-FCSTD-01.

These checks JUDGE results produced elsewhere: cadforge.export writes the STEP and re-imports it
(cq.Assembly.importStep and freecadcmd Import.insert), cadforge.freecad builds the FCStd and runs solve() plus the
perturbation self-test (freecad.fcstd_summary). The ExportContext carries the re-imported leaves and that summary.

EXP-STEP-01: leaves are matched by volume and centroid, never by label (FreeCAD renames repeats so0, so001, ...);
the placement error of a match is the larger of the centroid distance and the surface deviation (so a leaf turned
about its own centroid is caught, CAD_RULES A15 'placements (<= 1e-4)'); then A1-A3 (ASM-INT-01, ASM-CONTACT-01,
ASM-CLR-01) are re-run on the re-imported solids and their ERROR verdicts must equal the verified assembly's.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import Conf, Finding

from cadforge.checks import geom as G
from cadforge.checks.base import check, param
from cadforge.checks.geom import CheckFail

_A1_A3 = ("ASM-INT-01", "ASM-CONTACT-01", "ASM-CLR-01")


def match_leaves(orig: dict[str, Any], back: dict[str, Any], vol_tol: float, pos_tol: float):
    """original name -> (re-imported name, volume rel. error, placement error); unmatched originals; extras.
    Greedy by centroid distance among leaves whose volume is within vol_tol x 10. The placement error of a match
    is the larger of the centroid distance and the SURFACE deviation (placement_deviation): a leaf rotated about
    its own centroid keeps its centroid and volume but not its surface. The errors are reported, the rule judges."""
    po = {n: (G.volume(s), G.centroid(s)) for n, s in orig.items()}
    pb = {n: (G.volume(s), G.centroid(s)) for n, s in back.items()}
    used, mapping, misses = set(), {}, []
    for n, (v, c) in po.items():
        best = None
        for m, (vb, cb) in pb.items():
            if m in used:
                continue
            rel = abs(vb - v) / max(abs(v), 1e-9)
            d = float(np.linalg.norm(cb - c))
            if rel <= 10 * vol_tol and d <= 1.0 and (best is None or (d, rel) < best[:2]):
                best = (d, rel, m)
        if best is None:
            misses.append(n)
        else:
            used.add(best[2])
            mapping[n] = (best[2], best[1], max(best[0], placement_deviation(orig[n], back[best[2]])))
    return mapping, misses, [m for m in back if m not in used]


def placement_deviation(a: Any, b: Any, max_points: int = 96) -> float:
    """Symmetric surface deviation (mm) between two solids that should coincide: the largest distance from a
    sample point of one boundary (B-rep vertices + edge midpoints) to the other boundary
    (BRepExtrema_DistShapeShape). 0 for an exact round trip; a rotation or a mirrored leaf moves its surface even
    when the centroid and the volume stay put. A shape symmetric under the change (a cylinder spun about its axis)
    occupies the same space and reads 0, which is the right answer."""
    return max(G.boundary_deviation(a, b, max_points), G.boundary_deviation(b, a, max_points))


def _verdicts(actx, rules) -> set[tuple[str, frozenset]]:
    from cadforge.checks import resolve
    actx.cache["rules"] = rules
    out = set()
    for rid in _A1_A3:
        if rid not in rules:
            raise CheckFail(f"EXP-STEP-01 needs the {rid} row to re-run A1-A3")
        for f in resolve(rules[rid].check)(actx, rules[rid]):
            if f.blocking:
                out.add((f.rule, frozenset(f.targets)))
    return out


def step_roundtrip(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs leaf_count_diff, max_volume_rel_err, max_placement_err (max of centroid distance and surface
    deviation, mm: match_leaves), verdict_changed.
    params volume_rel_tol, placement_tol. ctx.cache['rules'] (set by the runner) supplies the A1-A3 rows."""
    from cadforge.checks import AsmContext
    if not ctx.reimported:
        raise CheckFail("EXP-STEP-01: no re-imported leaves (export round trip not run)")
    vt, pt = float(param(ctx, rule, "volume_rel_tol")), float(param(ctx, rule, "placement_tol"))
    orig = ctx.asm.solids
    mapping, misses, extra = match_leaves(orig, ctx.reimported, vt, pt)
    vol_err = max((v[1] for v in mapping.values()), default=0.0)
    plc_err = max((v[2] for v in mapping.values()), default=0.0)
    if misses:
        vol_err, plc_err = max(vol_err, float("inf")), max(plc_err, float("inf"))
    changed = False
    detail = ""
    if not misses and not extra:
        rules = ctx.cache.get("rules") or {}
        before = _verdicts(ctx.asm, rules)
        back = AsmContext(node=ctx.asm.node, contracts=ctx.asm.contracts,
                          solids={n: ctx.reimported[mapping[n][0]] for n in orig}, placements=ctx.asm.placements,
                          profile=ctx.asm.profile, keepouts=ctx.asm.keepouts, lookup=ctx.asm.lookup,
                          ref_ports=ctx.asm.ref_ports, keepout_owner=ctx.asm.keepout_owner, frozen=ctx.asm.frozen)
        after = _verdicts(back, rules)
        changed = before != after
        if changed:
            detail = (f"; A1-A3 verdict changed: only before {sorted(map(str, before - after))[:4]}, only after "
                      f"{sorted(map(str, after - before))[:4]}")
    vals = {"leaf_count_diff": len(ctx.reimported) - len(orig), "max_volume_rel_err": vol_err,
            "max_placement_err": plc_err, "verdict_changed": changed}
    return check(ctx, rule, vals, f"STEP round trip: {len(ctx.reimported)} leaves vs {len(orig)}, unmatched {misses}, "
                 f"extra {extra}, volume err {vol_err:.2e}, placement err {plc_err:.2e}{detail}",
                 targets=misses + extra)


def fcstd_solve(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs solve_rc, max_move, perturbation_ok from ctx.fcstd (cadforge.freecad.fcstd_summary). params move_tol,
    verified_freecad: on a FreeCAD version not in that list the method itself is U (an ERROR caps to WARN)."""
    r = ctx.fcstd
    if r is None:
        raise CheckFail("EXP-FCSTD-01: no FreeCAD solve result")
    ver = str(r.get("version") or "")
    verified = any(ver == v or ver.startswith(str(v) + ".") for v in param(ctx, rule, "verified_freecad"))
    vals = {"solve_rc": r.get("solve_rc"), "max_move": float(r.get("max_move") or 0.0),
            "perturbation_ok": bool(r.get("perturbation_ok", False))}
    return check(ctx, rule, vals, f"FreeCAD {ver}: solve() = {vals['solve_rc']}, max move {vals['max_move']:.3g}, "
                 f"perturbation {'ok' if vals['perturbation_ok'] else 'FAILED (wrong joint Reference format?)'}",
                 method_conf=None if verified else Conf.U)
