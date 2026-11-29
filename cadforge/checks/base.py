"""Helpers every check module uses: thresholds and verdicts through cadforge.rules, Finding construction,
per-context caches, print orientation. Kept apart from cadforge.checks.__init__ so check modules never import the
runner (no cycles).

The contract with the rule library (cadforge.rules, build step P0):
- a check MEASURES the row's declared `inputs` and calls `judge(ctx, rule, values)`; the row's `sev` expressions
  (cadforge.rules.classify) decide the severity, and a U threshold (row param_conf, profile conf, table conf, or a
  U method) caps an ERROR to WARN. Checks never compare against a threshold of their own;
- `param(ctx, rule, key)` reads a resolved threshold (`${profile.x}` / `${tables.x}` resolved by cadforge.rules);
  `method(ctx, rule, key, default)` reads a METHOD knob (sampling density, numeric probe) that a row may override -
  these are measuring parameters, not thresholds, and each default is stated where it is used;
- an input the check cannot measure, an unknown input name, or a missing table value raises CheckFail (the runner
  records CHECK-FAIL: never a pass).
"""
from __future__ import annotations

from typing import Any

import numpy as np

from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import Conf, Finding, Level, Severity

from cadforge.checks import geom as G
from cadforge.checks.geom import CheckFail

_MISSING = object()


# --------------------------------------------------------------------------------------------- caches
def cache(ctx: Any) -> dict:
    c = getattr(ctx, "cache", None)
    if c is None:
        c = {}
        try:
            ctx.cache = c
        except Exception:  # noqa: BLE001
            pass
    return c


def cached(ctx: Any, key: Any, fn):
    c = cache(ctx)
    if key not in c:
        c[key] = fn()
    return c[key]


# --------------------------------------------------------------------------------------------- rule rows
def thresholds(ctx: Any, rule: RuleRow) -> dict:
    """The row's params with ${profile.x} / ${tables.x} resolved (cadforge.rules.resolve_params)."""
    def mk():
        from cadforge import rules as R
        try:
            return R.resolve_params(rule, getattr(ctx, "profile", None))[0]
        except Exception as e:  # noqa: BLE001
            raise CheckFail(f"{rule.id}: cannot resolve params: {type(e).__name__}: {e}") from e
    return cached(ctx, ("thresholds", rule.id, id(rule)), mk)


def param(ctx: Any, rule: RuleRow, key: str, default: Any = _MISSING) -> Any:
    """A resolved threshold of the row. Missing -> CheckFail (row and check disagree)."""
    th = thresholds(ctx, rule)
    if key not in th:
        if default is not _MISSING:
            return default
        raise CheckFail(f"{rule.id}: rule row has no param {key!r} (check {rule.check})")
    return th[key]


def method(ctx: Any, rule: RuleRow, key: str, default: Any) -> Any:
    """A measuring-method knob: the row's value if it has one, else the documented default."""
    return thresholds(ctx, rule).get(key, default)


def other_row(ctx: Any, rid: str) -> RuleRow | None:
    """Another row of the same rule set (the runner shares it in ctx.cache['rules'])."""
    return (cache(ctx).get("rules") or {}).get(rid)


def each(rule: RuleRow, items, fn, *, label=None) -> list[Finding]:
    """Run fn(item) -> list[Finding] for every item (port, stack, stub). An item that cannot be evaluated does not
    drop the other items' findings: the failures are collected and raised once at the end as a CheckFail that
    carries every finding established (the runner reports both). A non-CheckFail exception is a failure too."""
    out: list[Finding] = []
    fails: list[str] = []
    for it in items:
        name = label(it) if label is not None else str(it)
        try:
            r = fn(it)
            if r is None:
                raise CheckFail("check returned None")
            out += r
        except CheckFail as e:
            out += e.findings
            fails.append(f"{name}: {e}")
        except Exception as e:  # noqa: BLE001 - an item that crashes is CHECK-FAIL, never a pass
            fails.append(f"{name}: {type(e).__name__}: {e}")
    if fails:
        raise CheckFail(f"{rule.id}: " + "; ".join(fails), findings=out)
    return out


def judge(ctx: Any, rule: RuleRow, values: dict, *, value_conf: dict | None = None, method_conf=None):
    """cadforge.rules.classify on measured values -> Verdict (severity None = satisfied)."""
    from cadforge import rules as R
    try:
        return R.classify(rule, values, profile=getattr(ctx, "profile", None),
                          value_conf={k: v for k, v in (value_conf or {}).items() if v is not None},
                          method_conf=method_conf)
    except R.RuleEvalError as e:
        raise CheckFail(str(e)) from e


def emit(rule: RuleRow, verdict, msg: str, *, targets: list[str] | None = None, measured: dict | None = None,
         limit: dict | None = None, at: Any = None, at_bbox: Any = None, fix_hint: str | None = None,
         method: str | None = None, level: Level | str | None = None) -> Finding:
    """A Finding from a fired verdict: severity and conf are the verdict's (already capped for U)."""
    m = msg + (" [U threshold: WARN only]" if getattr(verdict, "capped", False) else "")
    return Finding(rule=rule.id, severity=verdict.severity, src=list(rule.src), conf=verdict.conf,
                   level=Level(level) if level is not None else rule.level, targets=list(targets or []), msg=m,
                   measured=_clean(measured or {}), limit=_clean(limit or {}), at=_vec(at), at_bbox=_bb(at_bbox),
                   fix_hint=fix_hint if fix_hint is not None else rule.fix_hint, method=method)


def check(ctx: Any, rule: RuleRow, values: dict, msg: str, *, value_conf: dict | None = None, method_conf=None,
          **kw) -> list[Finding]:
    """judge + emit: [] when satisfied, else one Finding."""
    v = judge(ctx, rule, values, value_conf=value_conf, method_conf=method_conf)
    if v.severity is None:
        return []
    kw.setdefault("measured", {k: x for k, x in values.items() if isinstance(x, (int, float, bool, str))})
    return [emit(rule, v, msg, **kw)]


def notice(rule: RuleRow, msg: str, *, severity: Severity = Severity.INFO, targets: list[str] | None = None,
           measured: dict | None = None, at: Any = None, conf: Conf | None = None, method: str | None = None) -> Finding:
    """A finding the row's sev does not express (an INFO 'not evaluated' notice). U never becomes ERROR."""
    from cadforge import rules as R
    c = conf or R.base_conf(rule)
    sev = severity if not (c is Conf.U and severity is Severity.ERROR) else Severity.WARN
    return Finding(rule=rule.id, severity=sev, src=list(rule.src), conf=c, level=rule.level,
                   targets=list(targets or []), msg=msg, measured=_clean(measured or {}), at=_vec(at),
                   fix_hint=rule.fix_hint, method=method)


def _r(x: float, nd: int = 4) -> float:
    return float(round(float(x), nd))


def _vec(v):
    if v is None:
        return None
    a = np.asarray(v, float).reshape(3)
    return (_r(a[0]), _r(a[1]), _r(a[2]))


def _bb(b):
    if b is None:
        return None
    return (_vec(b[0]), _vec(b[1]))


def _clean(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, bool):
            out[k] = v
        elif isinstance(v, (np.floating, float)):
            out[k] = _r(v) if np.isfinite(v) else (None if np.isnan(v) else ("inf" if v > 0 else "-inf"))
        elif isinstance(v, (np.integer,)):
            out[k] = int(v)
        elif isinstance(v, np.ndarray):
            out[k] = [_r(x) for x in v.reshape(-1)]
        elif isinstance(v, (list, tuple)):
            out[k] = [_r(x) if isinstance(x, (float, np.floating)) else x for x in v]
        else:
            out[k] = v
    return out


# --------------------------------------------------------------------------------------------- tables / profile
def profile_value(ctx: Any, path: str) -> Any:
    from cadforge import profiles as P
    try:
        return P.profile_value(ctx.profile, path)
    except Exception as e:  # noqa: BLE001
        raise CheckFail(f"profile has no {path!r}: {e}") from e


def profile_conf(ctx: Any, path: str):
    from cadforge import profiles as P
    try:
        return P.profile_conf(ctx.profile, path)
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------------------------- part helpers
# print orientation: the contract's `up` axis is rotated onto +Z (CAD_RULES §0: +Z up, bed at the envelope's min z)
_UP_ROT = {
    "+Z": np.eye(3),
    "-Z": np.array([[1, 0, 0], [0, -1, 0], [0, 0, -1]], float),      # 180 deg about X
    "+X": np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float),       # -90 deg about Y: +X -> +Z
    "-X": np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float),       # +90 deg about Y: -X -> +Z
    "+Y": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),       # +90 deg about X: +Y -> +Z
    "-Y": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),       # -90 deg about X: -Y -> +Z
}


def orientation_matrix(ctx: Any) -> np.ndarray:
    up = ctx.contract.print_orientation.up
    up = up.value if hasattr(up, "value") else str(up)
    m = np.eye(4)
    m[:3, :3] = _UP_ROT[up]
    return m


def oriented_shape(ctx: Any):
    """The part rotated into its print orientation (local frame for +Z)."""
    def mk():
        m = orientation_matrix(ctx)
        return ctx.shape if np.allclose(m, np.eye(4)) else G.transformed(ctx.shape, m)
    return cached(ctx, "oriented_shape", mk)


def to_local(ctx: Any, p) -> np.ndarray:
    """Oriented-frame point -> part local frame (findings report LOCAL coordinates)."""
    return orientation_matrix(ctx)[:3, :3].T @ np.asarray(p, float)


def to_oriented(ctx: Any, p) -> np.ndarray:
    return orientation_matrix(ctx)[:3, :3] @ np.asarray(p, float)


def to_local_bbox(ctx: Any, lo, hi):
    pts = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    loc = np.array([to_local(ctx, p) for p in pts])
    return loc.min(0), loc.max(0)


def part_mesh(ctx: Any, oriented: bool = True, tol: float = 0.05) -> G.FaceMesh:
    key = ("mesh", oriented, tol)
    return cached(ctx, key, lambda: G.tessellate(oriented_shape(ctx) if oriented else ctx.shape, tol=tol))


def part_cyls(ctx: Any, oriented: bool = False) -> list[G.CylFeature]:
    return cached(ctx, ("cyls", oriented),
                  lambda: G.cylinder_features(oriented_shape(ctx) if oriented else ctx.shape))


def part_name(ctx: Any) -> str:
    return ctx.contract.part


def port_frame(port) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (np.asarray(port.origin, float), np.asarray(port.z, float) / np.linalg.norm(port.z),
            np.asarray(port.x, float) / np.linalg.norm(port.x))


def find_coaxial(cyls: list[G.CylFeature], origin, axis, *, concave: bool | None, max_offset: float,
                 max_angle_deg: float, near: float | None = None) -> list[tuple[G.CylFeature, float, float]]:
    """Cylinder features whose axis passes `origin` along `axis` within (offset, angle). Sorted by offset.
    `near`: only features whose axial extent comes within `near` mm of the origin (so a coaxial hole at the
    other end of a long part is not taken as this port's evidence); None = anywhere on the axis."""
    out = []
    o = np.asarray(origin, float)
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    for c in cyls:
        if concave is not None and c.concave != concave:
            continue
        ang = float(np.degrees(np.arccos(min(1.0, abs(float(np.dot(c.axis, a)))))))
        off = G.point_line_distance(o, c.point, c.axis)      # the port origin's distance from the axis line
        if off > max_offset or ang > max_angle_deg:
            continue
        if near is not None:
            t = float(np.dot(o - c.point, c.axis))
            if t < c.t_range[0] - near or t > c.t_range[1] + near:
                continue
        out.append((c, off, ang))
    return sorted(out, key=lambda x: (x[1], x[2]))


def axial_extent_from(c: G.CylFeature, origin, axis) -> float:
    """Length of the cylinder measured from the port origin INTO the part (along -port z)."""
    o = np.asarray(origin, float)
    z = np.asarray(axis, float) / np.linalg.norm(axis)
    s = 1.0 if float(np.dot(c.axis, z)) > 0 else -1.0
    t0 = float(np.dot(o - c.point, c.axis))
    depths = (t0 - np.array(c.t_range)) * s            # distance from origin going along -z
    return float(max(0.0, depths.max()))
