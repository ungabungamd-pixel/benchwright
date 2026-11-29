"""Standard-table access for the checks: the ONE place that knows lookup_standard's table/key/value names.

Checks never hard-code a table value (CAD_RULES §16 item 6: "checks read only the YAML"). They call these helpers,
which call a backend `lookup(table, key) -> dict` - by default `cadforge.tables.lookup_standard(...).values`
(build step P0). A context may inject another backend (tests use the CAD_RULES §12 transcription in
cadforge.checks.refs.tables_ref until P0 lands; a test cross-checks the two whenever cadforge.tables works).

Value-key conventions assumed of the backend (documented contract for P0; tables.py documents the first):
  iso273_clearance 'M3:medium'   -> {'d': 3.4}
  tap_drill        'M3'          -> {'d': 2.5, 'pitch': 0.5}
  iso4762_shcs     'M3'          -> {'dk': 5.5, 'k': 3.0}
  iso4762_lengths  'all'         -> {'lengths': [4, 5, ...]}
  cbore            'M3'          -> {'d': max(din974, mh), 'din974': 6.5|None, 'mh': 6.5, 'depth': k + 0.4}
  iso4032_nut      'M3'          -> {'s': 5.5, 'm': 2.4}
  heat_set_insert  'CNCK-M3x5.7' -> {'hole': 4.0, 'min_wall': 1.6, 'L': 5.7, 'thread': 'M3'}
  self_tap         'M3'          -> {'pilot': 2.4, 'boss_od_min': 6.0, 'engagement_min': 6.0}
  iso286_fit       'H7/g6@8'     -> {'hole': [ES, EI], 'shaft': [es, ei]} in micrometres
  iso2768          'm:25'        -> {'tol': 0.2}
"""
from __future__ import annotations

import re
from typing import Any, Callable

from cadforge.checks.geom import CheckFail

Lookup = Callable[[str, str], dict]


def default_lookup(table: str, key: str) -> dict:
    """cadforge.tables.lookup_standard values plus '_conf' (the looked-up value's confidence)."""
    try:
        from cadforge.tables import lookup_standard
        r = lookup_standard(table, key)
        return {**dict(r.values), "_conf": r.conf}
    except NotImplementedError as e:
        raise CheckFail(f"cadforge.tables not available yet ({e}); inject a lookup") from e


def _lk(ctx: Any) -> Lookup:
    fn = getattr(ctx, "lookup", None)
    return fn or default_lookup


def get(ctx: Any, table: str, key: str, field: str) -> Any:
    try:
        vals = _lk(ctx)(table, key)
    except CheckFail:
        raise
    except Exception as e:  # noqa: BLE001 - unknown key etc.: the check cannot evaluate
        raise CheckFail(f"lookup_standard({table!r}, {key!r}) failed: {type(e).__name__}: {e}") from e
    if field not in vals or vals[field] is None:
        raise CheckFail(f"lookup_standard({table!r}, {key!r}) has no value {field!r}")
    return vals[field]


def conf(ctx: Any, table: str, key: str):
    """Confidence of a looked-up table row (None if the backend does not say)."""
    try:
        return _lk(ctx)(table, key).get("_conf")
    except Exception:  # noqa: BLE001
        return None


def thread_d(thread: str) -> float:
    m = re.match(r"^M(\d+(?:\.\d+)?)$", thread)
    if not m:
        raise CheckFail(f"bad thread {thread!r}")
    return float(m.group(1))


def clearance(ctx, thread: str, series: str) -> float:
    return float(get(ctx, "iso273_clearance", f"{thread}:{series}", "d"))


def tap(ctx, thread: str) -> float:
    return float(get(ctx, "tap_drill", thread, "d"))


def head(ctx, thread: str) -> tuple[float, float]:
    return float(get(ctx, "iso4762_shcs", thread, "dk")), float(get(ctx, "iso4762_shcs", thread, "k"))


def cbore(ctx, thread: str) -> tuple[float, float]:
    return float(get(ctx, "cbore", thread, "d")), float(get(ctx, "cbore", thread, "depth"))


def nut(ctx, thread: str) -> tuple[float, float]:
    return float(get(ctx, "iso4032_nut", thread, "s")), float(get(ctx, "iso4032_nut", thread, "m"))


def insert(ctx, spec: str) -> dict:
    return {k: get(ctx, "heat_set_insert", spec, k) for k in ("hole", "min_wall", "L", "thread")}


def insert_od(ctx, spec: str) -> tuple[float | None, Any]:
    """(real insert OD, its conf) for the FDM-INS-01 boss-wall WARN, or (None, None) where CAD_RULES tabulates
    none. Backend key '<thread>:od' (cadforge.tables: the OD of the STANDARD-length insert, §12.3 'M3x5.7 ≈ 4.6',
    conf U). The OD belongs to the standard length only, so a short insert (or any other length) has none.
    Only a KeyError (nothing tabulated) means None; any other backend failure is a CHECK-FAIL."""
    ins = insert(ctx, spec)
    thread = str(ins["thread"])
    std_L = get(ctx, "heat_set_insert", thread, "L")             # no suffix = the standard length
    if abs(float(ins["L"]) - float(std_L)) > 1e-9:
        return None, None
    try:
        vals = _lk(ctx)("heat_set_insert", f"{thread}:od")
    except KeyError:
        return None, None
    except CheckFail:
        raise
    except Exception as e:  # noqa: BLE001
        raise CheckFail(f"lookup_standard('heat_set_insert', '{thread}:od') failed: {type(e).__name__}: {e}") from e
    if vals.get("od") is None:
        return None, None
    return float(vals["od"]), vals.get("_conf")


def self_tap(ctx, thread: str) -> dict:
    return {k: float(get(ctx, "self_tap", thread, k)) for k in ("pilot", "boss_od_min", "engagement_min")}


def lengths(ctx) -> list[float]:
    return [float(x) for x in get(ctx, "iso4762_lengths", "all", "lengths")]


def iso286(ctx, fit: str, d: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """((ES, EI), (es, ei)) in mm."""
    key = f"{fit}@{d:g}"
    h = get(ctx, "iso286_fit", key, "hole")
    s = get(ctx, "iso286_fit", key, "shaft")
    return (h[0] / 1000.0, h[1] / 1000.0), (s[0] / 1000.0, s[1] / 1000.0)


def iso2768(ctx, cls: str, length: float) -> float:
    return float(get(ctx, "iso2768", f"{cls}:{length:g}", "tol"))


def screw_spec_thread(spec: str) -> str:
    """'ISO4762-M3' -> 'M3'."""
    m = re.search(r"(M\d+(?:\.\d+)?)", spec)
    if not m:
        raise CheckFail(f"fastener spec {spec!r} has no thread size")
    return m.group(1)
