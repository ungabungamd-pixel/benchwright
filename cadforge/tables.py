"""Cited standard tables (CAD_RULES §12: fasteners, self-tap, iso286, iso2768) and lookup_standard
(HARNESS_DESIGN §3.3.6). The ONLY source of sizes: builders and integrators read sizes through lookup_standard,
features.py stamps from these tables (AF-1), and every value has a golden test (C0, cadforge/tests/golden).

Every value carries a confidence (CAD_RULES §0). A lookup reports the WEAKEST confidence of the values it returns
(V > S > D > U); a check that feeds a U value into an ERROR condition must pass that conf to cadforge.rules.classify,
which caps the finding at WARN (e.g. the suspect M8 insert row, ISO 286 s6 outside 10-18 mm).

Catalog seeds (CAD_RULES §12.6, cadforge/catalog/) need STEP geometry and ports and are not served from here.
"""
from __future__ import annotations

import copy
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from forge_interfaces.cad import LookupResult, StandardTable
from forge_interfaces.findings import Conf

TABLES_DIR = Path(__file__).resolve().parent / "tables"
CATALOG_DIR = Path(__file__).resolve().parent / "catalog"
TABLE_FILES = ("fasteners", "self_tap", "iso286", "iso2768")

SIZE_RE = re.compile(r"^M\d+(\.\d+)?$")
_CONF_RANK = {Conf.U: 0, Conf.D: 1, Conf.S: 2, Conf.V: 3}
_ND = 6          # decimals kept on computed mm values (µm table data -> exact to 1e-6 mm)


class TableError(ValueError):
    """A table file is malformed (raised at load time, never at check time)."""


def weakest(*confs: Conf | str | None) -> Conf:
    """Weakest confidence (V > S > D > U); None entries are ignored. No entries -> V."""
    cs = [Conf(c) for c in confs if c is not None]
    return min(cs, key=_CONF_RANK.__getitem__) if cs else Conf.V


def _r(x: float) -> float:
    return round(float(x), _ND)


# --------------------------------------------------------------------------------------------- loading
@lru_cache(maxsize=8)
def _load(tables_dir: str) -> dict:
    d = Path(tables_dir)
    out = {}
    for name in TABLE_FILES:
        p = d / f"{name}.yaml"
        if not p.is_file():
            raise TableError(f"missing table file {p}")
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TableError(f"{p}: top level must be a mapping")
        out[name] = data
    _validate(out)
    return out


def load_tables(tables_dir: Path | None = None) -> dict:
    """All tables keyed by file stem: fasteners, self_tap, iso286, iso2768 (a deep copy; edit freely)."""
    return copy.deepcopy(_load(str((tables_dir or TABLES_DIR).resolve())))


def _t() -> dict:
    return _load(str(TABLES_DIR.resolve()))


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _validate(t: dict) -> None:
    f = t["fasteners"]
    sizes = fastener_sizes(f)
    if not sizes:
        raise TableError("fasteners.yaml has no size rows")
    cols = {"d", "P", "tap", "clr", "head", "cbore", "nut", "insert"}
    for s in sizes:
        row = f[s]
        missing = cols - set(row)
        if missing:
            raise TableError(f"fasteners.{s}: missing columns {sorted(missing)}")
        if row["d"] != float(s[1:]):
            raise TableError(f"fasteners.{s}: d {row['d']} does not match the size name")
        if set(row["clr"]) != {"fine", "medium", "coarse"}:
            raise TableError(f"fasteners.{s}.clr needs fine/medium/coarse")
        if not row["clr"]["fine"] < row["clr"]["medium"] < row["clr"]["coarse"]:
            raise TableError(f"fasteners.{s}.clr must be fine < medium < coarse")
        for k in ("dk", "k"):
            if not _num(row["head"].get(k)):
                raise TableError(f"fasteners.{s}.head.{k} must be a number")
        for k, v in row["cbore"].items():
            if v is not None and not _num(v):
                raise TableError(f"fasteners.{s}.cbore.{k} must be a number or null")
        for c in row.get("provenance", {}).values():
            Conf(c["conf"])
    for c in f.get("provenance", {}).values():
        Conf(c["conf"])
    lens = f["iso4762_lengths"]
    if lens != sorted(set(lens)) or not all(_num(x) for x in lens):
        raise TableError("fasteners.iso4762_lengths must be strictly increasing numbers")
    i = t["iso286"]
    bands = list(i["bands"].items())
    for (n0, (lo0, hi0)), (n1, (lo1, hi1)) in zip(bands, bands[1:]):
        if not (lo0 < hi0 == lo1 < hi1):
            raise TableError(f"iso286 bands {n0}/{n1} must be contiguous and increasing")
    for group in ("holes", "shafts"):
        for zone, cells in i[group].items():
            if set(cells) != set(i["bands"]):
                raise TableError(f"iso286.{group}.{zone}: needs exactly the bands {list(i['bands'])}")
            for b, (up, low) in cells.items():
                if not up > low:
                    raise TableError(f"iso286.{group}.{zone}.{b}: upper must exceed lower")
    g = t["iso2768"]
    for cls, cells in g["classes"].items():
        if set(cells) != set(g["bands"]):
            raise TableError(f"iso2768.classes.{cls}: needs exactly the bands {list(g['bands'])}")
    Conf(t["self_tap"]["conf"]), Conf(i["conf"]), Conf(g["conf"])


def fastener_sizes(f: dict | None = None) -> list[str]:
    """Size rows in fasteners.yaml in file order (M2, M2.5, ... M8)."""
    f = _t()["fasteners"] if f is None else f
    return [k for k in f if SIZE_RE.match(k)]


# --------------------------------------------------------------------------------------------- paths + provenance
def _walk(node: Any, tokens: list[str], ref: str) -> Any:
    """Follow dotted tokens; a key may itself contain dots (M2.5), so try the longest join first."""
    i = 0
    while i < len(tokens):
        if isinstance(node, dict):
            for j in range(len(tokens), i, -1):
                cand = ".".join(tokens[i:j])
                if cand in node:
                    node, i = node[cand], j
                    break
            else:
                keys = [k for k in node if k not in ("meta", "provenance")]
                raise KeyError(f"{ref!r}: no key {tokens[i]!r}; valid here: {keys}")
        elif isinstance(node, list) and re.fullmatch(r"\d+", tokens[i]):
            idx = int(tokens[i])
            if idx >= len(node):
                raise KeyError(f"{ref!r}: index {idx} out of range")
            node, i = node[idx], i + 1
        else:
            raise KeyError(f"{ref!r}: cannot descend into {tokens[i]!r}")
    return node


def _split_ref(ref: str) -> tuple[str, list[str]]:
    toks = ref.split(".")
    if toks[0] not in TABLE_FILES:
        raise KeyError(f"{ref!r}: unknown table {toks[0]!r}; tables: {list(TABLE_FILES)}")
    return toks[0], toks[1:]


def _fastener_prov(row_key: str | None, col_path: str) -> dict:
    """Provenance of fasteners.<row>.<col_path>: row-level overrides beat file-level; longest path prefix wins."""
    f = _t()["fasteners"]
    parts = col_path.split(".")
    for table in ([f[row_key].get("provenance", {})] if row_key else []) + [f.get("provenance", {})]:
        for j in range(len(parts), 0, -1):
            p = table.get(".".join(parts[:j]))
            if p:
                return p
    raise KeyError(f"no provenance for fasteners.{row_key}.{col_path}")


def table_value(ref: str) -> tuple[Any, Conf, list[str]]:
    """'fasteners.M3.insert.hole' -> (4.0, Conf.V, ['cnck']). Raises KeyError on an unknown path."""
    name, toks = _split_ref(ref)
    t = _t()[name]
    value = _walk(t, toks, ref)
    if value is None:
        raise KeyError(f"{ref!r} has no value in CAD_RULES (blank cell)")
    if name == "fasteners":
        tail = ".".join(toks)
        row = next((s for s in sorted(fastener_sizes(), key=len, reverse=True)       # M2.5 before M2
                    if tail == s or tail.startswith(s + ".")), None)
        col = tail[len(row) + 1:] if row else tail
        if row and not col:
            raise KeyError(f"{ref!r}: name a column of the {row} row")
        prov = _fastener_prov(row, col)
        return value, Conf(prov["conf"]), list(prov["src"])
    if name == "iso286":
        conf = Conf(t["conf"])
        if len(toks) >= 3 and toks[0] in ("holes", "shafts"):
            if toks[2] in t.get("unverified", {}).get(toks[1], []):
                conf = Conf.U
        elif len(toks) == 2 and toks[0] in ("holes", "shafts"):
            conf = weakest(conf, *(Conf.U for _ in t.get("unverified", {}).get(toks[1], [])))
        return value, conf, list(t["src"])
    return value, Conf(t["conf"]), list(t["src"])


def resolve_table_ref(ref: str) -> float:
    """Param `table:` reference -> value, e.g. 'fasteners.M3.insert.hole' -> 4.0 (CAD_RULES §12.1).
    Use table_value() when the confidence matters (a U value may only drive WARN findings)."""
    v, _, _ = table_value(ref)
    if not _num(v):
        raise KeyError(f"{ref!r} is not a single number ({type(v).__name__}); name a leaf")
    return float(v)


# --------------------------------------------------------------------------------------------- fasteners
def _size(key: str) -> str:
    s = key.strip()
    s = re.sub(r"^(ISO\s*4762|ISO\s*4032|DIN\s*974|CNCK)[-_ ]?", "", s, flags=re.I)
    s = s[0].upper() + s[1:] if s else s
    if not SIZE_RE.match(s):
        raise KeyError(f"bad thread size {key!r}; sizes: {fastener_sizes()}")
    if s not in _t()["fasteners"]:
        raise KeyError(f"size {s} not tabulated; sizes: {fastener_sizes()}")
    return s


def _series(series: str) -> str:
    f = _t()["fasteners"]
    s = f["series_alias"].get(series.upper(), series.lower())
    if s not in ("fine", "medium", "coarse"):
        raise KeyError(f"bad ISO 273 series {series!r}; use fine|medium|coarse or H12|H13|H14")
    return s


def clearance_hole(size: str, series: str = "medium") -> float:
    """ISO 273 clearance hole diameter (FAST-CLR-01)."""
    return _t()["fasteners"][_size(size)]["clr"][_series(series)]


def tap_drill(size: str) -> float:
    return _t()["fasteners"][_size(size)]["tap"]


def shcs(size: str) -> dict:
    row = _t()["fasteners"][_size(size)]
    return {"d": row["d"], "P": row["P"], "dk": row["head"]["dk"], "k": row["head"]["k"]}


def counterbore(size: str, which: str = "fdm") -> dict:
    """FAST-CBORE-01 counterbore: which = fdm (max of DIN 974-1 and MH, CAD_RULES §12.1) | din974 | mh."""
    c = _t()["fasteners"][_size(size)]["cbore"]
    if which == "fdm":
        d = max(v for v in (c["din974"], c["mh"]) if v is not None)
    elif which in ("din974", "mh"):
        d = c[which]
        if d is None:
            raise KeyError(f"{size}: no {which} counterbore value in CAD_RULES §12.1")
    else:
        raise KeyError(f"bad counterbore source {which!r}; use fdm|din974|mh")
    return {"d": d, "depth": c["depth"]}


def hex_nut(size: str) -> dict:
    n = _t()["fasteners"][_size(size)]["nut"]
    return {"s": n["s"], "m": n["m"]}


_INSERT_RE = re.compile(r"^(?:CNCK[-_ ]?)?(M\d+(?:\.\d+)?)(?:x(\d+(?:\.\d+)?)|:(std|short|od))?$", re.I)


def heat_set_insert(spec: str) -> dict:
    """CNC Kitchen insert: 'M3' / 'M3:std' / 'CNCK-M3x5.7' -> standard length; 'M3:short' / 'M3x3' -> short.
    Returns hole, min_wall, L (the chosen length), L_std, L_short."""
    m = _INSERT_RE.match(spec.strip())
    if not m:
        raise KeyError(f"bad insert spec {spec!r}; e.g. M3, M3:short, CNCK-M3x5.7")
    size, length, mode = _size(m.group(1)), m.group(2), (m.group(3) or "").lower()
    ins = _t()["fasteners"][size]["insert"]
    if mode == "od":
        raise KeyError("use insert_od() for the outer diameter (U)")
    if length is not None:
        want = float(length)
        L = next((ins[k] for k in ("L_std", "L_short") if ins[k] is not None and math.isclose(ins[k], want)), None)
        if L is None:
            raise KeyError(f"no {size} insert of length {want}; lengths: {[ins[k] for k in ('L_std', 'L_short') if ins[k]]}")
    elif mode == "short":
        L = ins["L_short"]
        if L is None:
            raise KeyError(f"no short {size} insert in CAD_RULES §12.1")
    else:
        L = ins["L_std"]
    return {"hole": ins["hole"], "min_wall": ins["min_wall"], "L": L, "L_std": ins["L_std"], "L_short": ins["L_short"]}


def insert_od(spec: str) -> float:
    """Real insert outer diameter for the ligament check (CAD_RULES §12.3, conf U: only 'M3x5.7 ≈ 4.6' is known)."""
    m = _INSERT_RE.match(spec.strip())
    if not m:
        raise KeyError(f"bad insert spec {spec!r}")
    size = _size(m.group(1))
    ins = _t()["fasteners"][size]["insert"]
    if "od_std" not in ins or (m.group(2) is not None and not math.isclose(float(m.group(2)), ins["L_std"])):
        raise KeyError(f"no insert OD known for {spec!r} (CAD_RULES §12.3 gives only M3x5.7)")
    return ins["od_std"]


def standard_lengths() -> list[float]:
    return list(_t()["fasteners"]["iso4762_lengths"])


def next_standard_length(min_length: float) -> float:
    """Smallest ISO 4762 preferred length >= min_length (FAST-LEN-01 / AF-2). KeyError if none."""
    for l in standard_lengths():
        if l >= min_length - 1e-9:
            return l
    raise KeyError(f"no ISO 4762 preferred length >= {min_length}; series ends at {standard_lengths()[-1]}")


def self_tap(d: float) -> dict:
    """CAD_RULES §12.2 for a screw of nominal diameter d (mm). d must be the nominal diameter of a tabulated size
    (M2 ... M8, §12.1); anything else - NaN, inf, <= 0, an untabulated diameter - raises KeyError (never a made-up
    pilot or boss)."""
    s = _t()["self_tap"]
    try:
        d = float(d)
    except (TypeError, ValueError):
        raise KeyError(f"bad self-tap diameter {d!r}; sizes: {fastener_sizes()}") from None
    sizes = {_t()["fasteners"][k]["d"]: k for k in fastener_sizes()}
    if not (math.isfinite(d) and d > 0) or not any(math.isclose(d, x, rel_tol=0, abs_tol=1e-9) for x in sizes):
        raise KeyError(f"self-tap diameter {d!r} is not a tabulated size; sizes: {fastener_sizes()}")
    return {"d": d, "pilot": _r(s["pilot_factor"] * d), "pilot_high_strength": _r(s["pilot_factor_high_strength"] * d),
            "boss_od_min": _r(s["boss_od_factor"] * d), "engagement_min": _r(s["engagement_factor"] * d)}


# --------------------------------------------------------------------------------------------- ISO 286 / ISO 2768
def _band(bands: dict, d: float, first_includes_lower: bool, what: str) -> str:
    items = list(bands.items())
    for n, (lo, hi) in items:
        if lo < d <= hi or (first_includes_lower and n == items[0][0] and d == lo):
            return n
    lo, hi = items[0][1][0], items[-1][1][1]
    raise KeyError(f"{what}: {d} mm is outside the tabulated bands (over {lo} up to {hi}); "
                   f"fill the row from an owned copy of the standard first")


def iso286_zone(zone: str, d: float) -> dict:
    """Limit deviations of one tolerance zone (H7 hole, g6 shaft, ...) at nominal d.
    Returns band, dev_um [upper, lower] in um, limits_mm [min, max], conf."""
    t = _t()["iso286"]
    zone = zone.strip()
    group = "holes" if zone[:1].isupper() else "shafts"
    if zone not in t[group]:
        raise KeyError(f"ISO 286 zone {zone!r} not tabulated; holes {list(t['holes'])}, shafts {list(t['shafts'])}")
    band = _band(t["bands"], d, False, f"ISO 286 {zone}")
    up, low = t[group][zone][band]
    conf = Conf.U if band in t.get("unverified", {}).get(zone, []) else Conf(t["conf"])
    return {"zone": zone, "band": band, "dev_um": [up, low], "limits_mm": [_r(d + low / 1000), _r(d + up / 1000)],
            "conf": conf}


def iso286_fit(fit: str, d: float) -> dict:
    """Hole/shaft fit at nominal d (FIT-ISO286-01): c_min = EI - es, c_max = ES - ei (mm).
    category: clearance (c_min >= 0) | interference (c_max <= 0) | transition.
    hole / shaft = [upper, lower] deviations in um (ES, EI / es, ei - the contract cadforge.checks.std reads);
    hole_mm / shaft_mm = [min, max] limits in mm."""
    t = _t()["iso286"]
    fit = fit.strip()                                 # 'H7/g6 ' must find the same preferred-fit row as 'H7/g6'
    m = re.fullmatch(r"([A-Z]+\d+)/([a-z]+\d+)", fit)
    if not m:
        raise KeyError(f"bad fit {fit!r}; e.g. H7/g6")
    hole, shaft = iso286_zone(m.group(1), d), iso286_zone(m.group(2), d)
    ES, EI = hole["dev_um"]
    es, ei = shaft["dev_um"]
    c_min, c_max = (EI - es) / 1000, (ES - ei) / 1000
    cat = "clearance" if c_min >= 0 else "interference" if c_max <= 0 else "transition"
    pref = t["preferred_fits"].get(fit)
    return {"fit": fit, "d": d, "band": hole["band"], "hole": hole["dev_um"], "shaft": shaft["dev_um"],
            "hole_mm": hole["limits_mm"], "shaft_mm": shaft["limits_mm"], "c_min": _r(c_min), "c_max": _r(c_max),
            "category": cat, "preferred": pref["name"] if pref else None,
            "declared_category": pref["category"] if pref else None,
            "conf": weakest(hole["conf"], shaft["conf"])}


def iso2768_tol(cls: str, d: float) -> dict:
    """ISO 2768-1 general tolerance ± mm for a linear dimension d in class f or m."""
    t = _t()["iso2768"]
    if cls not in t["classes"]:
        raise KeyError(f"ISO 2768 class {cls!r} not tabulated; classes {list(t['classes'])}")
    band = _band(t["bands"], d, bool(t.get("first_band_includes_lower")), f"ISO 2768-{cls}")
    return {"class": cls, "band": band, "tol": t["classes"][cls][band], "conf": Conf(t["conf"])}


# --------------------------------------------------------------------------------------------- lookup_standard
def _res(table: StandardTable, key: str, values: dict, src: list[str], conf: Conf | str) -> LookupResult:
    return LookupResult(table=table, key=key, values=values, src=src, conf=Conf(conf))


def _fprov(size: str, *cols: str) -> tuple[list[str], Conf]:
    src: list[str] = []
    confs = []
    for c in cols:
        p = _fastener_prov(size, c)
        src += [s for s in p["src"] if s not in src]
        confs.append(p["conf"])
    return src, weakest(*confs)


def lookup_standard(table: StandardTable | str, key: str, *, profile: dict | None = None) -> LookupResult:
    """e.g. lookup_standard('iso273_clearance', 'M3:medium') -> values {'d': 3.4}, src ['iso273','mh31'], conf S.
    Unknown table/key raises KeyError with the valid keys (the LLM tool turns it into an error payload).

    Keys per table (HARNESS_DESIGN §3.3.6 style 'M3', 'M3:medium', 'slip', 'H7/g6@8'):
      iso273_clearance  M3 | M3:fine|medium|coarse|H12|H13|H14      tap_drill        M3
      iso4762_shcs      M3 | ISO4762-M3                             iso4762_lengths  all | M3 | M3:8.2 (next >= 8.2)
      cbore             M3 | M3:fdm|din974|mh                       iso4032_nut      M3
      heat_set_insert   M3 | M3:short | CNCK-M3x5.7 | M3:od (U)     self_tap         M3 | 3 (nominal d)
      fdm_fit           press|tight|slip|running|print_in_place     iso286_fit       H7/g6@8 | g6@8 | H7@8
      iso2768           m@25 | m:25                                 printer_profile  overhang_max_deg | gap_per_side.slip | all
    Value keys follow the contract cadforge.checks.std documents: tap_drill 'pitch', heat_set_insert 'thread',
    iso286_fit 'hole'/'shaft' = [upper, lower] deviations in um (mm limits are 'hole_mm'/'shaft_mm').
    """
    try:
        tab = StandardTable(table)
    except ValueError:
        raise KeyError(f"unknown table {table!r}; tables: {[t.value for t in StandardTable]}") from None
    k = key.strip()
    base, _, opt = k.partition(":")

    if tab is StandardTable.iso273_clearance:
        size = _size(base)
        src, conf = _fprov(size, "clr")
        if opt:
            return _res(tab, key, {"d": clearance_hole(size, opt), "series": _series(opt)}, src, conf)
        return _res(tab, key, dict(_t()["fasteners"][size]["clr"]), src, conf)
    if tab is StandardTable.tap_drill:
        size = _size(base)
        src, conf = _fprov(size, "tap", "P")
        pitch = _t()["fasteners"][size]["P"]
        return _res(tab, key, {"d": tap_drill(size), "P": pitch, "pitch": pitch}, src, conf)
    if tab is StandardTable.iso4762_shcs:
        size = _size(base)
        src, conf = _fprov(size, "head", "P")
        return _res(tab, key, shcs(size), src, conf)
    if tab is StandardTable.iso4762_lengths:
        if base.lower() not in ("all", "series", ""):
            _size(base)                               # validates the size; the preferred series is common to all
        src, conf = _fprov(None, "iso4762_lengths")
        vals: dict = {"lengths": standard_lengths()}
        if opt:
            try:
                vals["l"] = next_standard_length(float(opt))
            except ValueError:
                raise KeyError(f"bad minimum length {opt!r}; e.g. M3:8.2") from None
        return _res(tab, key, vals, src, conf)
    if tab is StandardTable.cbore:
        size = _size(base)
        which = opt or "fdm"
        c = counterbore(size, which)
        src, conf = _fprov(size, "cbore", "cbore.depth")
        c0 = _t()["fasteners"][size]["cbore"]
        return _res(tab, key, {**c, "source": which, "din974": c0["din974"], "mh": c0["mh"]}, src, conf)
    if tab is StandardTable.iso4032_nut:
        size = _size(base)
        src, conf = _fprov(size, "nut")
        return _res(tab, key, hex_nut(size), src, conf)
    if tab is StandardTable.heat_set_insert:
        m = _INSERT_RE.match(k)
        if m and (m.group(3) or "").lower() == "od":
            size = _size(m.group(1))
            src, conf = _fprov(size, "insert.od_std")
            return _res(tab, key, {"od": insert_od(f"{size}x{_t()['fasteners'][size]['insert']['L_std']}")}, src, conf)
        vals = heat_set_insert(k)
        size = _size(m.group(1)) if m else _size(base)
        src, conf = _fprov(size, "insert")
        return _res(tab, key, {**vals, "thread": size}, src, conf)
    if tab is StandardTable.self_tap:
        b = base.strip()
        if b[:1] in ("M", "m"):
            d = _t()["fasteners"][_size(b)]["d"]       # a tabulated size, or KeyError naming the sizes
        else:
            try:
                d = float(b)
            except ValueError:
                raise KeyError(f"bad self-tap size {key!r}; e.g. M3 or 3") from None
        s = _t()["self_tap"]
        return _res(tab, key, self_tap(d), list(s["src"]), s["conf"])
    if tab in (StandardTable.fdm_fit, StandardTable.printer_profile):
        from cadforge.profiles import load_profile, profile_conf, profile_src
        prof = profile or load_profile()
        if tab is StandardTable.fdm_fit:
            gaps = prof["gap_per_side"]
            if k not in gaps:
                raise KeyError(f"unknown FDM fit {k!r}; fits: {list(gaps)}")
            path = f"gap_per_side.{k}"
            g = gaps[k]
            return _res(tab, key, {"fit": k, "gap_per_side": g, "bore_add": _r(2 * g), "profile": prof["id"],
                                   "calibrated": prof["calibrated"]},
                        profile_src(prof, path), profile_conf(prof, path))
        if k in ("", "all"):
            fields = [f for f in prof if f not in ("id", "version", "calibrated", "conf", "src")]
            vals = {f: copy.deepcopy(prof[f]) for f in fields}
            src = sorted({s for f in fields for s in profile_src(prof, f)})
            conf = weakest(*(profile_conf(prof, f) for f in fields))
        else:
            v = prof
            for tok in k.split("."):
                if not isinstance(v, dict) or tok not in v or tok in ("conf", "src"):
                    raise KeyError(f"unknown profile field {k!r}; fields: "
                                   f"{[f for f in prof if f not in ('conf', 'src')]}")
                v = v[tok]
            vals, src, conf = {k: copy.deepcopy(v)}, profile_src(prof, k), profile_conf(prof, k)
        vals.update({"profile": prof["id"], "calibrated": prof["calibrated"]})
        return _res(tab, key, vals, src or ["harness"], conf)
    if tab is StandardTable.iso286_fit:
        spec, _, d_s = k.partition("@")
        spec = spec.strip()
        try:
            d = float(d_s)
        except ValueError:
            raise KeyError(f"bad ISO 286 key {key!r}; e.g. H7/g6@8, g6@8, H7@8") from None
        if not (math.isfinite(d) and d > 0):
            raise KeyError(f"bad ISO 286 nominal {d_s.strip()!r} in {key!r}: must be a positive finite size (mm)")
        t = _t()["iso286"]
        if "/" in spec:
            fit = iso286_fit(spec, d)
            conf = fit.pop("conf")
        else:
            fit = iso286_zone(spec, d)
            conf = fit.pop("conf")
        return _res(tab, key, fit, list(t["src"]), conf)
    if tab is StandardTable.iso2768:
        cls, _, d_s = k.partition("@") if "@" in k else k.partition(":")
        try:
            d = float(d_s)
        except ValueError:
            raise KeyError(f"bad ISO 2768 key {key!r}; e.g. m@25 or m:25") from None
        if not (math.isfinite(d) and d > 0):
            raise KeyError(f"bad ISO 2768 size {d_s.strip()!r} in {key!r}: must be a positive finite length (mm)")
        r = iso2768_tol(cls.strip(), d)
        conf = r.pop("conf")
        return _res(tab, key, r, list(_t()["iso2768"]["src"]), conf)
    raise KeyError(f"table {tab.value} has no lookup")       # pragma: no cover - every enum member is handled above
