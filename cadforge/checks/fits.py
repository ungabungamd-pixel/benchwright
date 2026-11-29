"""Fit checks (CAD_RULES §6).

Rule ids owned here: FIT-FDM-01, FIT-ISO286-01, FIT-PRESS-01.

FIT-FDM-01 (declared `fit` / revolute / slider mates with an FDM gap name, at least one printed member):
  cylinder pair (bore/hole port vs shaft/boss port): per-side gap = r_bore - r_shaft of the actual cylinders at
  the two ports (BRepAdaptor); coaxiality is ASM-COAX-01's;
  lip/groove pair: per-side gap = min distance (BRepExtrema) between the lip - the lip part's material beyond the
  lip port plane along +z - and the groove part. D: this assumes the groove's floor gap is larger than its side
  gaps (otherwise the floor gap is what is measured).
FIT-ISO286-01 (ISO 286 pairs on machined members): shared nominal (bore d == shaft d), coaxial, and the class
  category from §12.4 (c_min = EI - es, c_max = ES - ei) must match the declared one: press_fit -> interference,
  revolute/slider -> clearance, otherwise the table's declared category for the class.
FIT-PRESS-01 (`press_fit_stress`): `lame_pressure` / `hoop_stress_hub` implement the Shigley ch. 3 formula; the
  check needs E, nu and S_y of both members, which CAD_RULES does not tabulate: it raises CHECK-FAIL for every
  machined press fit until a materials table exists (UNVERIFIED, never a silent pass).
"""
from __future__ import annotations

from typing import Any

from forge_interfaces.cad import FDM_FITS, ISO286_FIT_RE, MateType, PortType, Process, RuleRow
from forge_interfaces.findings import Finding

from cadforge.checks import geom as G
from cadforge.checks import std
from cadforge.checks.asm import split_ref, world_port
from cadforge.checks.base import cached, check, find_coaxial, profile_conf
from cadforge.checks.geom import CheckFail

_HOLES = (PortType.bore, PortType.hole_clear, PortType.hole_tap, PortType.hole_insert, PortType.hole_selftap)
SEARCH_OFFSET, SEARCH_ANGLE = 1.0, 1.0      # method: cylinder at a mated port


def _cyl_at(ctx, ref: str, concave: bool):
    p, member, o, z, _ = world_port(ctx, ref)
    cy = cached(ctx, ("wcyl", member), lambda: G.cylinder_features(ctx.solids[member]))
    cand = find_coaxial(cy, o, z, concave=concave, max_offset=SEARCH_OFFSET, max_angle_deg=SEARCH_ANGLE, near=1.0)
    return (cand[0][0] if cand else None), member, o, z


def _printed(ctx, *names) -> bool:
    return any(n in ctx.contracts and ctx.contracts[n].process is Process.fdm for n in names)


def _machined(ctx, *names) -> bool:
    return any(n in ctx.contracts and ctx.contracts[n].process is Process.cnc for n in names)


def fdm_gap(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs gap (modelled per side), fit (FDM gap name). params gap_per_side (profile; press is U), tol."""
    out = []
    for m in ctx.node.assembly.mates:
        if m.fit not in FDM_FITS or m.type not in (MateType.fit, MateType.revolute, MateType.slider):
            continue
        pa, a, _, _, _ = world_port(ctx, m.a)
        pb, b, _, _, _ = world_port(ctx, m.b)
        if not _printed(ctx, a, b):
            continue
        tg = [a, b, m.id]
        if {pa.type, pb.type} == {PortType.lip, PortType.groove}:
            lip_ref, gr_ref = (m.a, m.b) if pa.type is PortType.lip else (m.b, m.a)
            gap, at = _lip_gap(ctx, lip_ref, gr_ref)
            how = "lip/groove BRepExtrema"
        else:
            hole_ref, shaft_ref = (m.a, m.b) if pa.type in _HOLES else (m.b, m.a)
            ch, _, oh, _ = _cyl_at(ctx, hole_ref, True)
            cs, _, _, _ = _cyl_at(ctx, shaft_ref, False)
            if ch is None or cs is None:
                raise CheckFail(f"FIT-FDM-01: fit {m.id} has no {'bore' if ch is None else 'shaft'} cylinder at "
                                "its port (PART-PORT-01 evidence missing)")
            gap, at, how = ch.radius - cs.radius, oh, "cylinder radii"
        out += check(ctx, rule, {"gap": gap, "fit": m.fit}, f"fit {m.id} ({m.fit}): modelled per-side gap {gap:.3f}",
                     targets=tg, measured={"gap_mm": gap, "fit": m.fit}, at=at, method=how,
                     value_conf={"gap": None})
    return out


def _lip_gap(ctx, lip_ref: str, groove_ref: str):
    import numpy as np
    p, lip_part, o, z, x = world_port(ctx, lip_ref)
    _, gpart, _, _, _ = world_port(ctx, groove_ref)
    lo, hi = G.bbox(ctx.solids[lip_part])
    big = float(np.linalg.norm(hi - lo)) + 10
    half = G.box_in_frame(G.frame_matrix(o, z, x), -big, big, -big, big, 1e-4, big)
    lip = G.as_cq(ctx.solids[lip_part]).intersect(half)
    if G.volume(lip) <= 0:
        raise CheckFail(f"FIT-FDM-01: no lip material beyond the {lip_ref} port plane")
    d, p1, p2 = G.distance(lip, ctx.solids[gpart])
    return d, 0.5 * (p1 + p2)


def iso286_category(c_min: float, c_max: float) -> str:
    if c_min >= 0:
        return "clearance"
    if c_max <= 0:
        return "interference"
    return "transition"


def iso286(ctx: Any, rule: RuleRow) -> list[Finding]:
    """inputs nominal_mismatch, axis_offset, axis_angle_deg, declared_category, computed_category. params
    coax_offset_max, coax_angle_max_deg. Only mates with an ISO 286 class on a machined member."""
    out = []
    for m in ctx.node.assembly.mates:
        if not m.fit or not ISO286_FIT_RE.match(m.fit):
            continue
        pa, a, _, _, _ = world_port(ctx, m.a)
        pb, b, _, _, _ = world_port(ctx, m.b)
        if not _machined(ctx, a, b):
            continue
        hole_ref, shaft_ref = (m.a, m.b) if pa.type in _HOLES else (m.b, m.a)
        ch, _, oh, _ = _cyl_at(ctx, hole_ref, True)
        cs, _, _, _ = _cyl_at(ctx, shaft_ref, False)
        if ch is None or cs is None:
            raise CheckFail(f"FIT-ISO286-01: fit {m.id} has no bore/shaft cylinders at its ports")
        off, ang = G.line_offset_angle(ch.point, ch.axis, cs.point, cs.axis, at=(ch.centre, cs.centre))
        d = round(ch.d, 3)
        (ES, EI), (es, ei) = std.iso286(ctx, m.fit, d)
        c_min, c_max = EI - es, ES - ei
        cat = iso286_category(c_min, c_max)
        table_decl = None
        try:
            table_decl = std.get(ctx, "iso286_fit", f"{m.fit}@{d:g}", "declared_category")
        except CheckFail:
            pass
        decl = {MateType.press_fit: "interference", MateType.revolute: "clearance",
                MateType.slider: "clearance"}.get(m.type, table_decl or cat)
        vals = {"nominal_mismatch": abs(ch.d - cs.d), "axis_offset": off, "axis_angle_deg": ang,
                "declared_category": decl, "computed_category": cat}
        out += check(ctx, rule, vals, f"fit {m.id} ({m.fit} at d{d:g}): computed {cat} "
                     f"({c_min * 1000:+.0f}..{c_max * 1000:+.0f} um), declared {decl}; bore {ch.d:.3f} / shaft "
                     f"{cs.d:.3f}; coax {off:.3f} mm {ang:.3f} deg", targets=[a, b, m.id], at=oh,
                     measured={**vals, "c_min": c_min, "c_max": c_max},
                     value_conf={"computed_category": std.conf(ctx, "iso286_fit", f"{m.fit}@{d:g}")})
    return out


# --------------------------------------------------------------------------------------------- FIT-PRESS-01
def lame_pressure(delta: float, R: float, r_o: float, r_i: float, E_o: float, nu_o: float, E_i: float,
                  nu_i: float) -> float:
    """Interface pressure of a press fit (Shigley ch. 3): delta = RADIAL interference, R = nominal interface
    radius, r_o = hub outer radius, r_i = shaft inner radius (0 for a solid shaft)."""
    hub = R / E_o * ((r_o ** 2 + R ** 2) / (r_o ** 2 - R ** 2) + nu_o)
    shaft = R / E_i * ((R ** 2 + r_i ** 2) / (R ** 2 - r_i ** 2) - nu_i)
    return delta / (hub + shaft)


def hoop_stress_hub(p: float, R: float, r_o: float) -> float:
    """Tangential stress at the hub bore: sigma_t = p (r_o^2 + R^2) / (r_o^2 - R^2)."""
    return p * (r_o ** 2 + R ** 2) / (r_o ** 2 - R ** 2)


def press_fit_stress(ctx: Any, rule: RuleRow) -> list[Finding]:
    """FIT-PRESS-01 (WARN). inputs hoop_stress, yield_strength. params safety_factor. Machined press_fit mates
    only. Needs E, nu, S_y of hub and shaft and the hub outer radius: no such table exists in CAD_RULES, so any
    machined press fit is a CHECK-FAIL (the owner must supply the material data: UNVERIFIED)."""
    for m in ctx.node.assembly.mates:
        if m.type is not MateType.press_fit:
            continue
        a, b = split_ref(m.a)[0], split_ref(m.b)[0]
        if not _machined(ctx, a, b):
            continue
        raise CheckFail(f"FIT-PRESS-01: press fit {m.id} needs E / nu / S_y for both members and the hub outer "
                        "radius; CAD_RULES has no materials table (lame_pressure is implemented, its inputs are not)")
    return []
