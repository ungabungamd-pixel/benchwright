"""Rule library: cadforge/rules/*.yaml, one RuleRow per CAD_RULES id (schema CAD_RULES §18), generated from
CAD_RULES.md in build step P0. Checks read thresholds ONLY from these rows; U rows can only WARN (RuleRow enforces).

A row's `sev` maps ERROR / WARN / INFO to a small Python-subset expression over the row's `params` (thresholds,
`${profile.x}` / `${tables.x}` references resolved at check time) and its declared `inputs` (what the check
measures). `classify()` evaluates them in the order ERROR, WARN, INFO and returns the first that holds.

Inputs are validated before anything is judged (each failure raises RuleEvalError, i.e. CHECK-FAIL, never a pass):
an undeclared input name; a NaN anywhere in a value, nested lists/tuples/dicts included (every comparison with NaN
is False, so a failed measurement would otherwise read as "rule satisfied"; +-inf is allowed and used on purpose,
e.g. axis_offset = inf when no cylinder exists); a value of an enumerated input outside the row's `enums`. A NaN
produced inside an expression (inf - inf, 0 * inf) and a division by zero raise too.

Confidence (CAD_RULES §0) is tracked through the evaluation: every threshold has a conf (the row's leading conf
letter, a `param_conf` entry, or the profile/table value's own conf); measured inputs carry none unless the check
passes `value_conf` (e.g. a table value it looked up). The conf of a fired condition is the weakest conf among the
thresholds that decided it. **An ERROR whose governing conf is U is capped to WARN** - so a U threshold can never
block, whether it is U in the row (static check at load), in the profile (default build_volume, press gap) or in a
table (M8 insert row, ISO 286 s6 outside 10-18 mm).

Expression grammar: numbers, strings, True/False/None, names, + - * / ** %, comparisons (incl. chained, in, not in,
`is None`), and/or/not, `a if c else b`, subscripts, tuples/lists, and the functions abs min max sin cos tan asin
acos radians degrees sqrt len any all. Constants: pi, eps (= EPS, the 1e-6 mm numerical noise floor). Nothing else
(no attributes, no lambdas, no comprehensions, no keyword args): rows are data, never code.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import numbers
import operator as op
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from forge_interfaces.cad import RuleRow
from forge_interfaces.findings import UNWAIVABLE_RULES, Conf, Finding, Level, Severity

RULES_DIR = Path(__file__).resolve().parent / "rules"
RULES_VERSION = "rules-2026.11.26-draft1"          # CAD_RULES.md header
EPS = 1.0e-6        # mm. Numerical noise floor (OCCT Precision::Confusion is 1e-7); NOT a design tolerance.

FAMILIES = {"PART": "part", "FDM": "fdm", "FAST": "fasteners", "FIT": "fits", "CNC": "cnc", "SM": "sheet",
            "IM": "im", "ASM": "asm", "EXP": "export"}
SEV_ORDER = (Severity.ERROR, Severity.WARN, Severity.INFO)
_CONF_RANK = {Conf.U: 0, Conf.D: 1, Conf.S: 2, Conf.V: 3}
_REF_RE = re.compile(r"^\$\{(profile|tables)\.([A-Za-z0-9_.]+)\}$")


class RuleError(ValueError):
    """A rule row is invalid (raised by load_rules / validate_rule)."""


class RuleEvalError(RuntimeError):
    """A sev expression could not be evaluated (missing input, bad value). Never a silent pass."""


def nan_path(value: Any, path: str = "") -> str | None:
    """Dotted path of the first NaN inside `value` (scalars, numpy scalars/arrays, lists, tuples, sets, dicts), or
    None. Booleans and +-inf are not NaN."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return None
    if isinstance(value, numbers.Real):            # float, int, numpy floating/integer (registered as Real)
        return path if value != value else None
    if isinstance(value, numbers.Complex):
        return path if value != value else None
    if isinstance(value, Mapping):
        for k, v in value.items():
            p = nan_path(v, f"{path}.{k}" if path else str(k))
            if p is not None:
                return p
        return None
    if isinstance(value, (list, tuple, set, frozenset)):
        for i, v in enumerate(value):
            p = nan_path(v, f"{path}[{i}]")
            if p is not None:
                return p
        return None
    if hasattr(value, "dtype") and hasattr(value, "shape"):     # numpy array
        import numpy as np
        a = np.asarray(value)
        if a.dtype.kind in "fc" and np.isnan(a).any():
            return f"{path}[{np.argwhere(np.isnan(a))[0].tolist()}]"
        if a.dtype.kind == "O":
            return nan_path(a.tolist(), path)
    return None


# --------------------------------------------------------------------------------------------- confidence
def weakest(*confs: Conf | str | None) -> Conf | None:
    cs = [Conf(c) for c in confs if c is not None]
    return min(cs, key=_CONF_RANK.__getitem__) if cs else None


def base_conf(rule: RuleRow) -> Conf:
    """The row's leading confidence letter: 'V limit / D method' -> V, 'U (from memory)' -> U."""
    m = re.match(r"\s*([VSDU])\b", rule.conf)
    if not m:
        raise RuleError(f"{rule.id}: conf {rule.conf!r} does not start with V, S, D or U")
    return Conf(m.group(1))


def cap_severity(sev: Severity, conf: Conf | None) -> Severity:
    """CAD_RULES §0: a U threshold may only WARN or INFO."""
    return Severity.WARN if sev is Severity.ERROR and conf is Conf.U else sev


# --------------------------------------------------------------------------------------------- expressions
_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod}
_CMP = {ast.Lt: op.lt, ast.LtE: op.le, ast.Gt: op.gt, ast.GtE: op.ge, ast.Eq: op.eq, ast.NotEq: op.ne,
        ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b, ast.Is: op.is_, ast.IsNot: op.is_not}
FUNCS: dict[str, Callable] = {"abs": abs, "min": min, "max": max, "sin": math.sin, "cos": math.cos, "tan": math.tan,
                              "asin": math.asin, "acos": math.acos, "radians": math.radians, "degrees": math.degrees,
                              "sqrt": math.sqrt, "len": len, "any": any, "all": all}
CONSTANTS: dict[str, float] = {"pi": math.pi, "eps": EPS}
_ALLOWED = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.UAdd, ast.BinOp,
            ast.Compare, ast.Name, ast.Load, ast.Constant, ast.Call, ast.IfExp, ast.Subscript, ast.Tuple, ast.List,
            *_BIN, *_CMP)


def compile_expr(expr: str) -> ast.Expression:
    """Parse and whitelist-check one sev expression. Raises RuleError."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise RuleError(f"bad expression {expr!r}: {e.msg}") from None
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise RuleError(f"{type(node).__name__} is not allowed in rule expressions: {expr!r}")
        if isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in FUNCS) or node.keywords:
                raise RuleError(f"only {sorted(FUNCS)} may be called (positional args): {expr!r}")
        if isinstance(node, ast.Compare):
            for o, right in zip(node.ops, node.comparators):
                if isinstance(o, (ast.Is, ast.IsNot)) and not (isinstance(right, ast.Constant) and right.value is None):
                    raise RuleError(f"'is' only compares with None: {expr!r}")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float, str, bool, type(None))):
            raise RuleError(f"constant {node.value!r} not allowed: {expr!r}")
    return tree


def expr_names(expr: str) -> set[str]:
    """Variable names an expression reads (functions and constants excluded)."""
    tree = compile_expr(expr)
    funcs = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and id(n) not in funcs} - set(CONSTANTS)


class _Eval:
    """Evaluates a whitelisted expression, returning (value, conf). conf_of(path) gives a threshold's confidence
    (None = a measured input, which does not count)."""

    def __init__(self, env: Mapping[str, Any], conf_of: Callable[[str], Conf | None]):
        self.env, self.conf_of = env, conf_of

    def run(self, tree: ast.Expression) -> tuple[Any, Conf | None]:
        v, c, _ = self.ev(tree.body)
        return v, c

    def ev(self, n: ast.AST) -> tuple[Any, Conf | None, str | None]:
        """_ev, refusing a NaN result at every node (an input, a threshold, or one made by inf - inf / 0 * inf):
        NaN compares False with everything, so it would silently satisfy the rule."""
        v, c, p = self._ev(n)
        bad = nan_path(v)
        if bad is not None:
            where = (p or ast.unparse(n)) + (bad if not bad or bad.startswith("[") else "." + bad)
            raise RuleEvalError(f"NaN in {where} (a failed measurement is CHECK-FAIL, never a pass)")
        return v, c, p

    def _ev(self, n: ast.AST) -> tuple[Any, Conf | None, str | None]:
        if isinstance(n, ast.Constant):
            return n.value, None, None
        if isinstance(n, ast.Name):
            if n.id in self.env:
                return self.env[n.id], self.conf_of(n.id), n.id
            if n.id in CONSTANTS:
                return CONSTANTS[n.id], None, None
            raise RuleEvalError(f"missing input {n.id!r}")
        if isinstance(n, ast.Subscript):
            bv, bc, bp = self.ev(n.value)
            iv, ic, _ = self.ev(n.slice)
            try:
                v = bv[iv]
            except (KeyError, IndexError, TypeError) as e:
                raise RuleEvalError(f"cannot index {bp or bv!r} with {iv!r}: {e}") from None
            path = f"{bp}.{iv}" if bp is not None else None
            c = self.conf_of(path) if path is not None else bc
            return v, weakest(c, ic), path
        if isinstance(n, ast.UnaryOp):
            v, c, _ = self.ev(n.operand)
            try:
                return (not v if isinstance(n.op, ast.Not) else -v if isinstance(n.op, ast.USub) else +v), c, None
            except TypeError as e:
                raise RuleEvalError(f"{ast.unparse(n)}: {e}") from None
        if isinstance(n, ast.BinOp):
            lv, lc, _ = self.ev(n.left)
            rv, rc, _ = self.ev(n.right)
            try:
                return _BIN[type(n.op)](lv, rv), weakest(lc, rc), None
            except (TypeError, ZeroDivisionError, OverflowError, ValueError) as e:
                raise RuleEvalError(f"{ast.unparse(n)}: {type(e).__name__}: {e}") from None
        if isinstance(n, ast.BoolOp):
            acc: Conf | None = None
            v: Any = None
            for sub in n.values:
                v, c, _ = self.ev(sub)
                if isinstance(n.op, ast.And):
                    if not v:
                        return v, c, None          # the false operand decided it
                    acc = weakest(acc, c)
                else:
                    if v:
                        return v, c, None          # the first true operand decided it
                    acc = weakest(acc, c)
            return v, acc, None
        if isinstance(n, ast.Compare):
            lv, acc, _ = self.ev(n.left)
            for o, comp in zip(n.ops, n.comparators):
                rv, rc, _ = self.ev(comp)
                acc = weakest(acc, rc)
                try:
                    ok = _CMP[type(o)](lv, rv)
                except TypeError as e:
                    raise RuleEvalError(f"cannot compare {lv!r} and {rv!r}: {e}") from None
                if not ok:
                    return False, acc, None
                lv = rv
            return True, acc, None
        if isinstance(n, ast.IfExp):
            tv, tc, _ = self.ev(n.test)
            v, c, _ = self.ev(n.body if tv else n.orelse)
            return v, weakest(tc, c), None
        if isinstance(n, ast.Call):
            args = [self.ev(a) for a in n.args]
            try:
                return FUNCS[n.func.id](*(a[0] for a in args)), weakest(*(a[1] for a in args)), None
            except (TypeError, ValueError, OverflowError) as e:
                raise RuleEvalError(f"{n.func.id}(): {e}") from None
        if isinstance(n, (ast.Tuple, ast.List)):
            items = [self.ev(e) for e in n.elts]
            seq = [i[0] for i in items]
            return (tuple(seq) if isinstance(n, ast.Tuple) else seq), weakest(*(i[1] for i in items)), None
        raise RuleEvalError(f"unsupported node {type(n).__name__}")   # pragma: no cover - compile_expr filters


# --------------------------------------------------------------------------------------------- params
def param_refs(rule: RuleRow) -> dict[str, tuple[str, str]]:
    """{param: (namespace, path)} for every ${profile.x} / ${tables.x} param of the row."""
    out = {}
    for k, v in rule.params.items():
        if isinstance(v, str) and v.startswith("${"):
            m = _REF_RE.match(v)
            if not m:
                raise RuleError(f"{rule.id}.params.{k}: bad reference {v!r} (use ${{profile.x}} or ${{tables.x}})")
            out[k] = (m.group(1), m.group(2))
    return out


def resolve_params(rule: RuleRow, profile: dict | None = None,
                   tables: Any = None) -> tuple[dict[str, Any], dict[str, Conf]]:
    """Resolved thresholds and the conf of each referenced value (dotted sub-paths included, e.g.
    'gap_per_side.press' -> U). profile defaults to the default FDM profile."""
    from cadforge import profiles as P
    from cadforge import tables as T
    vals = dict(rule.params)
    confs: dict[str, Conf] = {}
    refs = param_refs(rule)
    if refs and profile is None and any(ns == "profile" for ns, _ in refs.values()):
        profile = P.load_profile()
    for k, (ns, path) in refs.items():
        if ns == "profile":
            v = P.profile_value(profile, path)
            confs[k] = P.profile_conf(profile, path)
            if isinstance(v, dict):
                for sub in v:
                    confs[f"{k}.{sub}"] = P.profile_conf(profile, f"{path}.{sub}")
        else:
            v, c, _ = T.table_value(path)
            confs[k] = c
        vals[k] = v
    return vals, confs


def thresholds(rule: RuleRow, profile: dict | None = None) -> dict[str, Any]:
    """The row's params with references resolved (what a check uses as its limits)."""
    return resolve_params(rule, profile)[0]


def threshold_conf(rule: RuleRow, path: str, ref_conf: Mapping[str, Conf] | None = None) -> Conf:
    """Confidence of one threshold by dotted path: param_conf beats a reference's own conf beats the row's
    leading letter."""
    p = path
    while True:
        if p in rule.param_conf:
            return Conf(rule.param_conf[p])
        if ref_conf and p in ref_conf:
            return ref_conf[p]
        if "." not in p:
            break
        p = p.rsplit(".", 1)[0]
    return base_conf(rule)


# --------------------------------------------------------------------------------------------- classify
def _in_enum(value: Any, allowed: list) -> bool:
    """Exact membership: a str (or str Enum member equal to its value) or None that is listed. A bool or number never
    matches a string entry."""
    if value is not None and not isinstance(value, str):
        return False
    return any(value == a and (value is None) == (a is None) for a in allowed)


@dataclass(frozen=True)
class Verdict:
    rule: str
    severity: Severity | None          # None = the rule is satisfied
    conf: Conf                         # governing confidence of the condition that fired (row conf if none fired)
    condition: str | None = None       # the sev expression that fired
    capped: bool = False               # an ERROR was capped to WARN because its threshold is U

    @property
    def ok(self) -> bool:
        return self.severity is None


def classify(rule: RuleRow, values: Mapping[str, Any], *, profile: dict | None = None,
             value_conf: Mapping[str, Conf | str] | None = None, method_conf: Conf | str | None = None) -> Verdict:
    """Evaluate the row's sev expressions on measured `values`.

    value_conf: confidence of inputs that are really looked-up thresholds (e.g. {'table_hole': lookup.conf}).
    method_conf: confidence of the measuring method itself on this host (e.g. U for EXP-FCSTD-01 on an unverified
    FreeCAD version); it caps the result like a U threshold.
    Unknown input names raise (a typo must never pass); an input the fired path needs but that is missing raises;
    a NaN anywhere in `values` raises (+-inf is allowed); a value of an enumerated input (row `enums`) outside its
    allowed values raises - all as RuleEvalError, which the checks turn into CHECK-FAIL."""
    unknown = set(values) - set(rule.inputs)
    if unknown:
        raise RuleEvalError(f"{rule.id}: unknown inputs {sorted(unknown)}; declared: {sorted(rule.inputs)}")
    for k in sorted(values):
        bad_at = nan_path(values[k], k)
        if bad_at is not None:
            raise RuleEvalError(f"{rule.id}: input {bad_at} is NaN (a failed measurement is CHECK-FAIL, never a pass)")
    for k, allowed in rule.enums.items():
        if k in values and not _in_enum(values[k], allowed):
            raise RuleEvalError(f"{rule.id}: input {k}={values[k]!r} is not one of {allowed}")
    vc = {k: Conf(v) for k, v in (value_conf or {}).items()}
    bad = set(vc) - set(rule.inputs)
    if bad:
        raise RuleEvalError(f"{rule.id}: value_conf for undeclared inputs {sorted(bad)}")
    params, ref_conf = resolve_params(rule, profile)
    bad_at = nan_path(params)
    if bad_at is not None:
        raise RuleEvalError(f"{rule.id}: threshold {bad_at} is NaN (check the profile / tables)")
    env = {**params, **values}
    base = base_conf(rule)

    def conf_of(path: str) -> Conf | None:
        top = path.split(".", 1)[0]
        if top in values:
            p = path
            while True:
                if p in vc:
                    return vc[p]
                if "." not in p:
                    return None
                p = p.rsplit(".", 1)[0]
        if top in params:
            return threshold_conf(rule, path, ref_conf)
        return None

    ev = _Eval(env, conf_of)
    for sev in SEV_ORDER:
        expr = rule.sev.get(sev)
        if expr is None:
            continue
        try:
            fired, c = ev.run(compile_expr(expr))
        except RuleEvalError as e:
            raise RuleEvalError(f"{rule.id} {sev.value}: {e}") from None
        if fired:
            conf = weakest(c if c is not None else base, method_conf)
            out = cap_severity(sev, conf)
            return Verdict(rule.id, out, conf, expr, capped=out is not sev)
    return Verdict(rule.id, None, weakest(base, method_conf))


def make_finding(rule: RuleRow, verdict: Verdict, **kw: Any) -> Finding:
    """A Finding from a fired verdict, carrying the row's id, src, level and the verdict's (capped) severity/conf.
    kw: msg, measured, limit, at, at_bbox, targets, method, fix_hint (defaults to the row's)."""
    if verdict.severity is None:
        raise ValueError(f"{rule.id}: the rule is satisfied; there is no finding to make")
    kw.setdefault("fix_hint", rule.fix_hint)
    return Finding(rule=rule.id, severity=verdict.severity, src=list(rule.src), conf=verdict.conf,
                   level=Level(rule.level.value if hasattr(rule.level, "value") else rule.level), **kw)


# --------------------------------------------------------------------------------------------- FDM-OVH-01 math
def overhang_nz_limit(max_deg_from_vertical: float) -> float:
    """A facet tilted more than max_deg from vertical (facing down) has n_z < -sin(max_deg). CAD_RULES §4 FDM-OVH-01:
    -sin, not -cos (the scratch prototype's -cos only agrees at 45 deg)."""
    return -math.sin(math.radians(max_deg_from_vertical))


def facet_deg_from_vertical(n_z: float) -> float:
    """Tilt from vertical of a down-facing facet with unit normal z-component n_z (0 = vertical wall, 90 = ceiling)."""
    return math.degrees(math.asin(max(-1.0, min(1.0, -n_z))))


def overhang_facets(n_z, centroid_z, z_min: float, params: Mapping[str, Any], cantilever=None):
    """Boolean mask of FDM-OVH-01 overhang facets (numpy arrays in, numpy bool array out):
    n_z < -sin(max_deg_from_vertical) - EPS with centroid above the bed (z > z_min + bed_tol), and not a ceiling
    (n_z >= ceiling_nz) - UNLESS the ceiling facet is in `cantilever`: CAD_RULES FDM-BRG-01 "a ceiling held on fewer
    than 2 opposite sides is judged as an overhang (FDM-OVH-01)", so a cantilevered ceiling (the §15 8 mm lip) is an
    overhang; ceilings held on 2 opposite sides are bridges (FDM-BRG-01). `cantilever` = bool mask of the ceiling
    facets of such regions (cantilever_ceiling_facets() computes it from a mesh; None = no ceiling counted).
    `params` = thresholds(FDM-OVH-01 row). A facet exactly at the limit angle passes (CAD_RULES §15: at max 45 only
    the 60 deg face fails); EPS only absorbs float noise in the normal."""
    import numpy as np
    nz = np.asarray(n_z, dtype=float)
    cz = np.asarray(centroid_z, dtype=float)
    lim = overhang_nz_limit(float(params["max_deg_from_vertical"]))
    above = cz > z_min + float(params["bed_tol"])
    ceiling = nz < float(params["ceiling_nz"])
    out = (nz < lim - EPS) & ~ceiling & above
    if cantilever is not None:
        cl = np.asarray(cantilever, dtype=bool)
        if cl.shape != nz.shape:
            raise ValueError(f"cantilever mask shape {cl.shape} != n_z shape {nz.shape}")
        out |= cl & ceiling & above
    return out


def _face_components(mesh, faces) -> list:
    """Connected components (edge adjacency) of the given face indices of a trimesh mesh, largest area first."""
    import numpy as np
    import trimesh
    faces = np.asarray(faces, dtype=np.int64)
    if faces.size == 0:
        return []
    sel = np.zeros(len(mesh.faces), dtype=bool)
    sel[faces] = True
    adj = mesh.face_adjacency
    edges = adj[sel[adj[:, 0]] & sel[adj[:, 1]]]
    comps = trimesh.graph.connected_components(edges, nodes=faces, min_len=1)
    comps = [np.sort(np.asarray(c, dtype=np.int64)) for c in comps]
    return sorted(comps, key=lambda c: -float(mesh.area_faces[c].sum()))


def ceiling_regions(mesh, ceiling_nz: float, bed_tol: float, *, opposite_dot: float = -0.7,
                    drop_tol: float = 1e-3) -> list[dict]:
    """Connected ceiling regions of a trimesh mesh in print orientation (facets with n_z < ceiling_nz, centroid above
    z_min + bed_tol), each with its support count for FDM-BRG-01 / FDM-OVH-01 (method D, mesh only):
    a boundary edge of the region is SUPPORTED when the neighbouring facet across it runs DOWN from the edge (its
    third vertex lies more than drop_tol below the edge: a wall or slope under the ceiling edge, i.e. material printed
    before the ceiling); a free edge has its neighbour running up (the lip's front and side faces). The support
    direction is the edge's outward XY normal; two supported edges whose directions have dot < opposite_dot are
    opposite sides. Returns [{faces, area, opposite_supports (0 | 1 | 2), supported_len}], largest area first.
    opposite_supports: 2 = held on two opposite sides (a bridge), 1 = held on one side only (a cantilever), 0 = none."""
    import numpy as np
    nz = mesh.face_normals[:, 2]
    cz = mesh.triangles_center[:, 2]
    zmin = float(mesh.bounds[0][2])
    ceil = (nz < ceiling_nz) & (cz > zmin + bed_tol)
    regions = _face_components(mesh, np.where(ceil)[0])
    if not regions:
        return []
    region_of = np.full(len(mesh.faces), -1, dtype=np.int64)
    for i, r in enumerate(regions):
        region_of[r] = i
    adj, edges, unshared = mesh.face_adjacency, mesh.face_adjacency_edges, mesh.face_adjacency_unshared
    v = mesh.vertices
    dirs: list[list] = [[] for _ in regions]
    sup_len = [0.0] * len(regions)
    for k in np.where(ceil[adj[:, 0]] ^ ceil[adj[:, 1]])[0]:
        side = 0 if ceil[adj[k, 0]] else 1                 # which face of the pair is the ceiling facet
        reg = int(region_of[adj[k, side]])
        a, b = v[edges[k, 0]], v[edges[k, 1]]
        z_edge = 0.5 * (a[2] + b[2])
        third_out = v[unshared[k, 1 - side]]               # the neighbour's vertex off the shared edge
        if not third_out[2] < z_edge - drop_tol:
            continue                                       # neighbour runs up (free edge) or stays level
        t = (b - a)[:2]
        L = float(np.linalg.norm(t))
        if L < 1e-12:
            continue
        nrm = np.array([t[1], -t[0]]) / L
        inside = v[unshared[k, side]][:2] - 0.5 * (a + b)[:2]   # towards the ceiling facet's own third vertex
        if float(nrm @ inside) > 0:
            nrm = -nrm                                     # point OUT of the region
        dirs[reg].append(nrm)
        sup_len[reg] += L
    out = []
    for i, r in enumerate(regions):
        d = np.asarray(dirs[i]).reshape(-1, 2)
        opposite = bool(len(d) >= 2 and ((d @ d.T) < opposite_dot).any())
        out.append({"faces": r, "area": float(mesh.area_faces[r].sum()),
                    "opposite_supports": 2 if opposite else (1 if len(d) else 0), "supported_len": sup_len[i]})
    return out


def cantilever_ceiling_facets(mesh, ovh_params: Mapping[str, Any], min_opposite_supports: int):
    """Bool mask (per facet) of the ceilings FDM-OVH-01 must judge: ceiling regions (ceiling_regions) held on fewer
    than `min_opposite_supports` (FDM-BRG-01 row) opposite sides. Feed it to overhang_facets(cantilever=...)."""
    import numpy as np
    mask = np.zeros(len(mesh.faces), dtype=bool)
    for reg in ceiling_regions(mesh, float(ovh_params["ceiling_nz"]), float(ovh_params["bed_tol"])):
        if reg["opposite_supports"] < int(min_opposite_supports):
            mask[reg["faces"]] = True
    return mask


def overhang_regions(mesh, ovh_params: Mapping[str, Any], min_opposite_supports: int) -> list[dict]:
    """FDM-OVH-01 on a trimesh mesh in print orientation, the shared path end to end: overhang_facets with the
    cantilevered ceilings included, split into connected regions. Returns [{faces, area}] largest first; each area is
    one `overhang_area_mm2` input. ovh_params = thresholds(FDM-OVH-01), min_opposite_supports from FDM-BRG-01."""
    import numpy as np
    cl = cantilever_ceiling_facets(mesh, ovh_params, min_opposite_supports)
    mask = overhang_facets(mesh.face_normals[:, 2], mesh.triangles_center[:, 2], float(mesh.bounds[0][2]),
                           ovh_params, cantilever=cl)
    return [{"faces": c, "area": float(mesh.area_faces[c].sum())} for c in _face_components(mesh, np.where(mask)[0])]


# --------------------------------------------------------------------------------------------- loading
def _sources(rules_dir: Path) -> dict:
    p = rules_dir / "_sources.yaml"
    if not p.is_file():
        raise RuleError(f"missing {p}")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


_EQ_OPS = (ast.Eq, ast.NotEq, ast.In, ast.NotIn)


def _str_consts(node: ast.AST) -> list[str] | None:
    """The string constants of a str Constant or a tuple/list of them (None if it is neither)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List)) and node.elts and all(
            isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
        return [e.value for e in node.elts]
    return None


def string_comparisons(expr: str) -> tuple[list[tuple[str, list[str]]], list[tuple[str, str]]]:
    """([(name, [string constants it is compared with by == != in / not in])], [(name, name) compared with each
    other by == / !=]) for one sev expression."""
    consts: list[tuple[str, list[str]]] = []
    pairs: list[tuple[str, str]] = []
    for node in ast.walk(compile_expr(expr)):
        if not isinstance(node, ast.Compare):
            continue
        operands = [node.left, *node.comparators]
        for o, a, b in zip(node.ops, operands, operands[1:]):
            if not isinstance(o, _EQ_OPS):
                continue
            for x, y in ((a, b), (b, a)):
                s = _str_consts(y)
                if isinstance(x, ast.Name) and s is not None:
                    consts.append((x.id, s))
            if isinstance(o, (ast.Eq, ast.NotEq)) and isinstance(a, ast.Name) and isinstance(b, ast.Name):
                pairs.append((a.id, b.id))
    return consts, pairs


def _validate_enums(rule: RuleRow) -> None:
    """Every input a sev expression compares with a string constant declares `enums`, and every such constant is one
    of its values (a typo like 'embosed' would make the branch dead); inputs compared with each other declare the
    same enum; enum keys name declared inputs; enum values are unique."""
    for k, allowed in rule.enums.items():
        if k not in rule.inputs:
            raise RuleError(f"{rule.id}: enums.{k} names no declared input")
        if not allowed or len(set(allowed)) != len(allowed):
            raise RuleError(f"{rule.id}: enums.{k} must be a non-empty list of distinct values")
    for sev, expr in rule.sev.items():
        consts, pairs = string_comparisons(expr)
        for name, ss in consts:
            if name not in rule.inputs:
                continue                                  # a param compared with a string is the row's own data
            if name not in rule.enums:
                raise RuleError(f"{rule.id} {sev.value}: input {name!r} is compared with {ss}; declare "
                                f"enums.{name} (its allowed values) so any other value is refused")
            missing = [s for s in ss if s not in rule.enums[name]]
            if missing:
                raise RuleError(f"{rule.id} {sev.value}: {missing} compared with {name!r} are not in "
                                f"enums.{name} {rule.enums[name]}")
        for a, b in pairs:
            if a in rule.inputs and b in rule.inputs and (a in rule.enums or b in rule.enums):
                if rule.enums.get(a) is None or rule.enums.get(b) is None or \
                        set(rule.enums[a]) != set(rule.enums[b]):
                    raise RuleError(f"{rule.id} {sev.value}: inputs {a!r} and {b!r} are compared with each other "
                                    f"and need the same enums")


def validate_rule(rule: RuleRow, family: str | None = None, sources: Mapping[str, Any] | None = None) -> None:
    """Static checks beyond the pydantic shape (raises RuleError):
    family/check module agree with the id prefix; every src key is a known citation; ASM-INT-01 is the only
    non-waivable rule; sev expressions parse under the whitelist and read only params, declared inputs and constants;
    params and inputs are disjoint; every input is read; param_conf keys name params; no ERROR expression reads a
    param whose conf is U; every input compared with a string constant has `enums` containing that constant;
    references resolve against the default profile and the tables."""
    fam = FAMILIES.get(rule.id.split("-")[0])
    if fam is None:
        raise RuleError(f"{rule.id}: unknown rule family prefix")
    if family is not None and fam != family:
        raise RuleError(f"{rule.id}: belongs in {fam}.yaml, found in {family}.yaml")
    module = rule.check.split(".")[2]
    if module != fam:
        raise RuleError(f"{rule.id}: check {rule.check} must live in cadforge.checks.{fam}")
    if sources is not None:
        unknown = [s for s in rule.src if s not in sources]
        if unknown:
            raise RuleError(f"{rule.id}: unknown source keys {unknown} (add them to rules/_sources.yaml)")
    if not rule.waivable and rule.id not in UNWAIVABLE_RULES:
        raise RuleError(f"{rule.id}: only {sorted(UNWAIVABLE_RULES)} may be non-waivable (CAD_RULES §18)")
    if not rule.sev:
        raise RuleError(f"{rule.id}: no sev conditions")
    base = base_conf(rule)
    overlap = set(rule.params) & set(rule.inputs)
    if overlap:
        raise RuleError(f"{rule.id}: names are both params and inputs: {sorted(overlap)}")
    used: set[str] = set()
    for sev, expr in rule.sev.items():
        names = expr_names(expr)
        stray = names - set(rule.params) - set(rule.inputs)
        if stray:
            raise RuleError(f"{rule.id} {sev.value}: unknown names {sorted(stray)} in {expr!r}")
        used |= names
        if sev is Severity.ERROR:
            if base is Conf.U:
                raise RuleError(f"{rule.id}: a U rule may only WARN or INFO")
            u = sorted(n for n in names if n in rule.params and Conf(rule.param_conf.get(n, base)) is Conf.U)
            if u:
                raise RuleError(f"{rule.id}: ERROR reads U thresholds {u}; move them to WARN (CAD_RULES §0)")
    unused = set(rule.inputs) - used
    if unused:
        raise RuleError(f"{rule.id}: declared inputs never read: {sorted(unused)}")
    for k in rule.param_conf:
        if k.split(".", 1)[0] not in rule.params:
            raise RuleError(f"{rule.id}: param_conf {k!r} names no param")
    _validate_enums(rule)
    try:
        resolve_params(rule)
    except (KeyError, FileNotFoundError) as e:
        raise RuleError(f"{rule.id}: unresolvable reference: {e}") from None


def load_rules(rules_dir: Path | None = None) -> dict[str, RuleRow]:
    """All rule rows keyed by id. Raises on a duplicate id or an invalid row."""
    d = rules_dir or RULES_DIR
    sources = _sources(d)
    rules: dict[str, RuleRow] = {}
    aliases: dict[str, str] = {}
    files = sorted(p for p in d.glob("*.yaml") if not p.name.startswith("_"))
    if not files:
        raise RuleError(f"no rule files in {d}")
    for path in files:
        fam = path.stem
        if fam not in FAMILIES.values():
            raise RuleError(f"{path.name}: not a rule family file ({sorted(FAMILIES.values())})")
        rows = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise RuleError(f"{path.name}: must be a list of rule rows")
        for raw in rows:
            try:
                row = RuleRow.model_validate(raw)
            except Exception as e:  # noqa: BLE001 - re-raised with the file name
                rid = raw.get("id") if isinstance(raw, dict) else raw
                raise RuleError(f"{path.name}: invalid row {rid!r}: {e}") from None
            if row.id in rules:
                raise RuleError(f"duplicate rule id {row.id} ({path.name})")
            validate_rule(row, fam, sources)
            if row.alias:
                if row.alias in aliases:
                    raise RuleError(f"alias {row.alias} used by {aliases[row.alias]} and {row.id}")
                aliases[row.alias] = row.id
            rules[row.id] = row
    return rules


def by_alias(rules: Mapping[str, RuleRow]) -> dict[str, RuleRow]:
    """{'A0': ASM-PLACE-01 row, 'A1': ASM-INT-01 row, ... 'A16': EXP-FCSTD-01 row}."""
    return {r.alias: r for r in rules.values() if r.alias}


def rules_for(rules: Mapping[str, RuleRow], level: str, process: str) -> list[RuleRow]:
    """Rows that apply at a level ('part' | 'asm' | 'exp') to a process ('fdm', 'cnc', ...), in id order."""
    out = []
    for r in rules.values():
        lv = r.level.value if hasattr(r.level, "value") else r.level
        procs = {p.value if hasattr(p, "value") else p for p in r.process}
        if lv == level and ("all" in procs or process in procs):
            out.append(r)
    return sorted(out, key=lambda r: r.id)


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def rules_lock(rules: dict[str, RuleRow], tables: dict | None = None, profile: dict | None = None) -> str:
    """'<RULES_VERSION> sha256:<hash>' - written to projects/<p>/rules.lock.
    The hash covers the canonical rule rows AND the tables (a table fix changes check results, so it must invalidate
    the part-build cache); with a profile, ' profile:<id> sha256:<hash>' is appended (a project keeps the profile
    version it was built with, CAD_RULES §2)."""
    from cadforge import profiles as P
    from cadforge import tables as T
    rows = [rules[k].model_dump(mode="json") for k in sorted(rules)]
    tab = T.load_tables() if tables is None else tables
    h = hashlib.sha256(_canon({"rules": rows, "tables": tab}).encode()).hexdigest()
    out = f"{RULES_VERSION} sha256:{h}"
    if profile is not None:
        out += f" profile:{profile['id']} sha256:{P.profile_hash(profile)}"
    return out
