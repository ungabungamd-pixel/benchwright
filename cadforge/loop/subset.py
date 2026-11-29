"""The Phase-1 BUILTIN rule subset: turns plain measurements (cadforge.loop.geom, run in a trusted subprocess or
in-process for `cadforge check`) into forge_interfaces Findings with CAD_RULES ids, sources and confidence.

This is NOT the rule library (cadforge.rules / cadforge.checks, build step P0/P1). It exists so the P2 check CLI and
the P3 loop plumbing can run on real geometry before the core lands. Every report produced from it says so:
meta.engine = 'builtin-subset' and meta.rules_not_evaluated lists what the core would add. A subset report is
therefore never allowed to make a part/node/job 'clean' (see engines.Engine.complete).

Thresholds: CAD_RULES.md text (rules-2026.11.26-draft1), profile values from CAD_RULES §2 fdm_default.yaml unless
cadforge.profiles.load_profile() is implemented (then the profile wins). A drift test checks these numbers against
CAD_RULES.md."""
from __future__ import annotations

import math
from typing import Any

from forge_interfaces.findings import Conf, Finding, Level, Severity

# CAD_RULES §2 cadforge/profiles/fdm_default.yaml (copied; drift-tested).
DEFAULT_PROFILE: dict[str, Any] = {
    "id": "fdm_default", "calibrated": False, "line_width": 0.45, "overhang_max_deg": 45, "bridge_warn": 5,
    "bridge_max": 10, "accuracy": 0.2,
    "gap_per_side": {"press": 0.05, "tight": 0.10, "slip": 0.20, "running": 0.30, "print_in_place": 0.50},
    "hole_comp_radius": 0.0, "build_volume": [256, 256, 256], "clearance_static": 0.30, "clearance_pcb": 1.00,
}

# rule id -> (src keys from CAD_RULES §1, conf of the threshold that fires). Values from the CAD_RULES rows.
RULES: dict[str, tuple[list[str], Conf]] = {
    "PART-EXEC-01": (["harness"], Conf.D),       # harness failure class 'exec' (forge_interfaces.failure_class)
    "PART-VALID-01": (["harness"], Conf.D),
    "PART-SPEC-01": (["harness"], Conf.D),
    "PART-SPEC-02": (["harness"], Conf.D),
    "PART-PORT-01": (["harness", "assemcad"], Conf.D),
    "FDM-WALL-01": (["hubs_fdm", "uzh_fdm", "xometry_fdm", "prusa_kb"], Conf.V),
    "FDM-OVH-01": (["hubs_fdm", "uzh_fdm", "prusa_kb", "hydra_fff"], Conf.V),
    "FDM-BRG-01": (["hubs_fdm", "hydra_fff"], Conf.V),
    "FDM-HOLE-01": (["hydra_fff", "uzh_fdm"], Conf.V),
    "FDM-BED-01": (["harness"], Conf.U),         # build_volume is a U placeholder until the owner sets it -> WARN
    "ASM-PLACE-01": (["assemcad", "harness"], Conf.V),
    "ASM-INT-01": (["harness", "assemcad"], Conf.V),
    "ASM-CONTACT-01": (["harness", "prusa_kb"], Conf.D),
    "ASM-CLR-01": (["prusa_kb", "uzh_fdm", "iso2768"], Conf.D),
}

LIMITS = {
    "wall_error": 0.8, "wall_warn": 1.2, "wall_cluster": 5,          # FDM-WALL-01
    "ovh_min_area": 1.0, "ceiling_nz": -0.985, "bed_eps": 0.05,      # FDM-OVH-01
    "hole_min_d": 2.0,                                                # FDM-HOLE-01
    "envelope_tol": 0.05,                                             # PART-SPEC-01
    "overlap_mm3": 1e-3,                                              # ASM-INT-01
    "contact_dist": 0.01, "contact_dot": -0.99996,                    # ASM-CONTACT-01
    "fuzzy": 1e-5,
}

# What the core adds on top of this subset (reported as not evaluated, never as passed).
NOT_EVALUATED_PART = [
    "PART-PORT-01 (stamped hole/insert/keepout ports, lip/groove/snap)", "PART-SPEC-02 (feature counts, volume "
    "drop)", "PART-HYG-01", "FDM-HOLE-02", "FDM-HOLE-03", "FDM-PIN-01", "FDM-FEAT-01", "FDM-TEXT-01", "FDM-BASE-01",
    "FDM-THR-01", "FDM-INS-01", "FDM-SNAP-01", "FAST-*", "FIT-*", "CNC-*", "SM-*", "local fit vs stubs",
    "feature stamping (features.py AF-1)", "AF-3 orientation search"]
NOT_EVALUATED_ASM = [
    "ASM-COAX-01", "ASM-HOLEPAT-01", "ASM-FAST-01 (synthetic screws)", "ASM-DOF-01", "ASM-SEQ-01", "ASM-ACCESS-01",
    "ASM-MOTION-01", "ASM-KEEPOUT-01", "ASM-ENV-01", "ASM-STACK-01", "ASM-DFA-01", "ASM-PCB-01", "EXP-STEP-01",
    "EXP-FCSTD-01"]


def profile() -> dict:
    """cadforge.profiles.load_profile() when implemented, else the CAD_RULES §2 default (marked as such)."""
    try:
        from cadforge.profiles import load_profile
        p = load_profile()
        if isinstance(p, dict) and "overhang_max_deg" in p:
            return {**DEFAULT_PROFILE, **p}
    except NotImplementedError:
        pass
    return dict(DEFAULT_PROFILE)


def profile_label(p: dict) -> str:
    return f"{p.get('id', 'fdm_default')} ({'calibrated' if p.get('calibrated') else 'default'})"


def finding(rule: str, severity: Severity, msg: str, *, level: Level = Level.part, targets: list[str] | None = None,
            measured: dict | None = None, limit: dict | None = None, at=None, at_bbox=None,
            fix_hint: str | None = None, method: str | None = None) -> Finding:
    src, conf = RULES[rule]
    if conf is Conf.U and severity is Severity.ERROR:
        severity = Severity.WARN            # CAD_RULES §0: U thresholds may only WARN
    return Finding(rule=rule, severity=severity, src=src, conf=conf, level=level, targets=targets or [],
                   msg=msg, measured=measured or {}, limit=limit or {}, at=at, at_bbox=at_bbox, fix_hint=fix_hint,
                   method=method)


def _r(x, n=3):
    return None if x is None else round(float(x), n)


# --------------------------------------------------------------------------------------------- part level
def part_findings(name: str, meas: dict, *, envelope: dict | None = None, min_fill=None,
                  process: str = "fdm", prof: dict | None = None) -> list[Finding]:
    """Findings for one part from a `measure part` JSON (keys: validity, overhangs, bridges, vholes, thin, ports).
    `envelope` {min,max} and `min_fill` come from the contract (absent in audit mode)."""
    prof = prof or profile()
    F: list[Finding] = []
    v = meas.get("validity") or {}
    if not v.get("valid") or v.get("n_solids") != 1 or not (v.get("volume_mm3") or 0) > 0 \
            or v.get("watertight") is False:
        F.append(finding("PART-VALID-01", Severity.ERROR,
                         f"not exactly one valid closed solid (solids={v.get('n_solids')}, valid={v.get('valid')}, "
                         f"watertight={v.get('watertight')}, volume={_r(v.get('volume_mm3'))})",
                         targets=[name], measured={"n_solids": v.get("n_solids"), "valid": v.get("valid"),
                                                   "watertight": v.get("watertight"),
                                                   "volume_mm3": _r(v.get("volume_mm3"))},
                         limit={"n_solids": 1}, fix_hint="union everything into ONE solid; check for zero-thickness "
                                                         "or self-intersecting geometry"))
    bb = v.get("bbox")
    if envelope and bb:
        tol = LIMITS["envelope_tol"]
        emin, emax = envelope["min"], envelope["max"]
        out = {ax: (round(emin[i] - bb[0][i], 3), round(bb[1][i] - emax[i], 3)) for i, ax in enumerate("xyz")}
        worst = max(max(lo, hi) for lo, hi in out.values())
        if worst > tol:
            ax = max(out, key=lambda k: max(out[k]))
            F.append(finding("PART-SPEC-01", Severity.ERROR,
                             f"bbox leaves the envelope by {worst:.3f} mm on {ax}",
                             targets=[name], measured={"bbox": bb, "excess_mm": worst},
                             limit={"envelope": [emin, emax], "tol": tol},
                             fix_hint=f"keep every coordinate inside the envelope (excess on {ax})"))
        if min_fill:
            size = [emax[i] - emin[i] for i in range(3)]
            span = [bb[1][i] - bb[0][i] for i in range(3)]
            for i, ax in enumerate("xyz"):
                if size[i] > 0 and span[i] < min_fill[i] * size[i] - 1e-6:
                    F.append(finding("PART-SPEC-02", Severity.ERROR,
                                     f"span on {ax} is {span[i]:.2f} mm < min_fill {min_fill[i]} x envelope "
                                     f"{size[i]:.2f} mm",
                                     targets=[name], measured={"axis": ax, "span_mm": round(span[i], 3)},
                                     limit={"min_span_mm": round(min_fill[i] * size[i], 3)},
                                     fix_hint=f"fill the envelope on {ax}: the part must span at least "
                                              f"{min_fill[i] * size[i]:.2f} mm"))
    for port, st in sorted((meas.get("ports") or {}).items()):
        if st == "missing":
            F.append(finding("PART-PORT-01", Severity.ERROR, f"port {port}: no geometric evidence at its origin",
                             targets=[f"{name}.{port}"], measured={"port": port},
                             at=(meas.get("port_origins") or {}).get(port),
                             fix_hint="face port: a planar face exactly through the port origin with outward "
                                      "normal = port z; shaft/boss: a cylinder on the port axis with diameter d"))
    if process == "fdm":
        lim_deg = float(prof.get("overhang_max_deg", 45))
        for o in meas.get("overhangs") or []:
            F.append(finding("FDM-OVH-01", Severity.ERROR,
                             f"{o.get('kind', 'slope')} overhang {o['area_mm2']} mm2 at "
                             f"{o['deg_from_vertical']} deg from vertical (max {lim_deg})",
                             targets=[name], measured={"area_mm2": o["area_mm2"],
                                                       "deg_from_vertical": o["deg_from_vertical"]},
                             limit={"deg": lim_deg, "area_mm2": LIMITS["ovh_min_area"]}, at=o["at"],
                             fix_hint="chamfer the underside 45 deg (or support it from below / re-orient)",
                             method="trimesh n_z < -sin(max_deg); ceilings held on < 2 opposite sides included"))
        for b in meas.get("bridges") or []:
            span = b["span_mm"]
            sev = (Severity.ERROR if span > prof.get("bridge_max", 10) else
                   Severity.WARN if span > prof.get("bridge_warn", 5) else None)
            if sev:
                F.append(finding("FDM-BRG-01", sev, f"bridge span {span} mm", targets=[name],
                                 measured={"span_mm": span}, limit={"warn": prof.get("bridge_warn", 5),
                                                                    "max": prof.get("bridge_max", 10)},
                                 at=b["at"], fix_hint="shorten the bridge or add a support wall",
                                 method="2 x maximum inscribed circle radius (proxy)"))
        for h in meas.get("vholes") or []:
            if h["d"] < LIMITS["hole_min_d"]:
                F.append(finding("FDM-HOLE-01", Severity.ERROR, f"vertical hole d={h['d']} < {LIMITS['hole_min_d']}",
                                 targets=[name], measured={"d": h["d"]}, limit={"d_min": LIMITS["hole_min_d"]},
                                 at=h.get("center"), fix_hint="drill it after printing instead"))
        th = meas.get("thin") or {}
        below = th.get("below") or []
        err = [p for p in below if p["t"] < LIMITS["wall_error"]]
        warn = [p for p in below if p["t"] < LIMITS["wall_warn"]]
        for pts, sev, lim in ((err, Severity.ERROR, LIMITS["wall_error"]), (warn, Severity.WARN, LIMITS["wall_warn"])):
            if len(pts) >= LIMITS["wall_cluster"]:
                at = [round(sum(p["at"][i] for p in pts) / len(pts), 3) for i in range(3)]
                F.append(finding("FDM-WALL-01", sev, f"wall {min(p['t'] for p in pts):.2f} mm thick "
                                                     f"({len(pts)} sample points < {lim})",
                                 targets=[name], measured={"t_min_mm": min(p["t"] for p in pts), "points": len(pts)},
                                 limit={"t_min_mm": lim}, at=at, fix_hint=f"thicken the wall to >= {LIMITS['wall_warn']}",
                                 method=f"trimesh ray thickness, {th.get('n_sampled')} points (ray only)"))
                break
        bv = prof.get("build_volume")
        if bb and bv:
            span = sorted(bb[1][i] - bb[0][i] for i in range(3))
            if any(s > lim + 1e-6 for s, lim in zip(span, sorted(bv))):
                F.append(finding("FDM-BED-01", Severity.ERROR, f"bbox {['%.1f' % s for s in span]} exceeds build "
                                                               f"volume {bv}", targets=[name],
                                 measured={"bbox_sorted": span}, limit={"build_volume": bv},
                                 fix_hint="split the part (planner)"))
    return F


# --------------------------------------------------------------------------------------------- assembly level
def pair_findings(a: str, b: str, rec: dict, *, mated: bool, press_fit: bool = False,
                  c_req: float = 0.30, audit: bool = False) -> list[Finding]:
    """A1/A2/A3 for one pair from a `measure asm` pair record {volume_mm3, method, bbox, centroid, d, check_fail}."""
    F: list[Finding] = []
    lvl = Level.asm
    vol = rec.get("volume_mm3")
    if vol is not None and vol > LIMITS["overlap_mm3"]:
        if press_fit:
            F.append(finding("ASM-INT-01", Severity.WARN,
                             f"declared press fit {a}/{b}: interference {vol:.4f} mm3 NOT verified against the "
                             f"engine-computed expected overlap (0.8-1.2x band needs the core)",
                             level=lvl, targets=[a, b], measured={"overlap_mm3": round(vol, 4)},
                             at=rec.get("centroid"), method=rec.get("method")))
        else:
            F.append(finding("ASM-INT-01", Severity.ERROR, f"{a} and {b} overlap by {vol:.4f} mm3",
                             level=lvl, targets=[a, b], measured={"overlap_mm3": round(vol, 4)},
                             limit={"overlap_mm3": LIMITS["overlap_mm3"]}, at=rec.get("centroid"),
                             at_bbox=rec.get("bbox"), method=rec.get("method"),
                             fix_hint="move one part out along the smallest penetration axis or add clearance"))
    d = rec.get("d")
    if d is None or (vol is not None and vol > LIMITS["overlap_mm3"]):
        return F
    if mated:
        return F
    if audit:
        if 0 < d < c_req:
            F.append(finding("ASM-CLR-01", Severity.WARN, f"{a} and {b} are {d:.3f} mm apart (< {c_req}); with "
                                                          f"FDM accuracy +-0.2 this may print as an overlap",
                             level=lvl, targets=[a, b], measured={"d_mm": round(d, 4),
                                                                  "shortfall_mm": round(c_req - d, 4)},
                             limit={"c_req": c_req}, at=rec.get("p1")))
        return F
    if d <= LIMITS["contact_dist"]:
        F.append(finding("ASM-CONTACT-01", Severity.ERROR, f"undeclared contact between {a} and {b}",
                         level=lvl, targets=[a, b], measured={"d_mm": round(d, 4)}, at=rec.get("p1"),
                         fix_hint="declare a mate or keep the clearance"))
    elif d < c_req:
        F.append(finding("ASM-CLR-01", Severity.ERROR, f"{a} and {b} are {d:.3f} mm apart (< {c_req})",
                         level=lvl, targets=[a, b], measured={"d_mm": round(d, 4),
                                                              "shortfall_mm": round(c_req - d, 4)},
                         limit={"c_req": c_req}, at=rec.get("p1"), fix_hint=f"keep >= {c_req} mm"))
    return F


def mate_findings(mate_id: str, a: str, b: str, frames: dict, d: float | None) -> list[Finding]:
    """A2 for a declared face mate: port origins within 0.01, z axes antiparallel, solids touching."""
    F = []
    oa, ob = frames["a_origin"], frames["b_origin"]
    za, zb = frames["a_z"], frames["b_z"]
    dist = math.dist(oa, ob)
    dot = sum(x * y for x, y in zip(za, zb))
    if dist >= LIMITS["contact_dist"] or dot >= LIMITS["contact_dot"] or (d is not None and d >= LIMITS["contact_dist"]):
        F.append(finding("ASM-CONTACT-01", Severity.ERROR,
                         f"mate {mate_id} not realised (port distance {dist:.4f}, z dot {dot:.5f}, solid gap "
                         f"{'n/a' if d is None else round(d, 4)})", level=Level.asm, targets=[a, b],
                         measured={"port_distance": round(dist, 5), "z_dot": round(dot, 6),
                                   "gap_mm": None if d is None else round(d, 5)},
                         limit={"port_distance": LIMITS["contact_dist"], "z_dot": LIMITS["contact_dot"]},
                         at=list(oa), fix_hint="the face port needs a planar face exactly at its origin"))
    return F
