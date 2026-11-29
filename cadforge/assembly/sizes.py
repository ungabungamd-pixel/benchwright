"""Table sizes used by feature stamping (AF-1) and the synthetic fasteners (A5, AF-2).

CAD_RULES §12 / HARNESS_DESIGN §3.3.5: the cited tables are the ONLY size source. Production code reads them through
`cadforge.tables.lookup_standard` (build step P0, another component). This module adapts that API to the handful
of numbers the assembly side needs, and records where each number came from (src, conf) so tags and findings can
cite it.

`DictSizes` takes the same numbers from an explicit mapping. It exists for tests and for callers that inject a
profile-specific table; it is never a silent fallback for TableSizes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Protocol

THREAD_RE = re.compile(r"M(\d+(?:\.\d+)?)")


def thread_of(spec: str) -> str:
    """'ISO4762-M3' -> 'M3', 'CNCK-M3x5.7' -> 'M3', 'M2.5' -> 'M2.5'."""
    m = THREAD_RE.search(spec)
    if not m:
        raise KeyError(f"no metric thread size in {spec!r}")
    return "M" + m.group(1)


def nominal_d(thread: str) -> float:
    return float(thread_of(thread)[1:])


@dataclass
class Cite:
    src: list[str]
    conf: str


class Sizes(Protocol):
    """What the assembly side reads from the tables. Every call may raise KeyError for an unknown size."""
    def clearance(self, thread: str, series: str = "medium") -> float: ...     # ISO 273 (FAST-CLR-01)
    def tap_drill(self, thread: str) -> float: ...                            # D - P (FAST-TAP-01)
    def pitch(self, thread: str) -> float: ...
    def head(self, thread: str) -> tuple[float, float]: ...                   # ISO 4762 (dk, k)
    def lengths(self, thread: str) -> list[float]: ...                        # ISO 4762 preferred lengths
    def cbore(self, thread: str) -> tuple[float, float]: ...                  # (diameter, depth) FAST-CBORE-01
    def nut(self, thread: str) -> tuple[float, float]: ...                    # ISO 4032 (s, m)
    def insert(self, spec: str) -> tuple[float, float, float]: ...            # (hole, min_wall, L) FDM-INS-01
    def selftap(self, thread: str) -> tuple[float, float, float]: ...         # (pilot, boss_od_min, engagement_min)
    def iso2768(self, cls: str, size: float) -> float: ...                    # +- tolerance (mm)
    def iso286_fit(self, fit: str, d: float) -> dict[str, Any]: ...           # FIT-ISO286-01 (c_min, c_max mm,
                                                                              # category, declared_category, conf)
    def cite(self, what: str) -> Cite: ...


def _iso286_category(c_min: float, c_max: float) -> str:
    """CAD_RULES §6 FIT-ISO286-01: c_min = EI - es, c_max = ES - ei."""
    if c_min >= 0:
        return "clearance"
    if c_max <= 0:
        return "interference"
    return "transition"


def _pick(values: dict[str, Any], *names: str) -> Any:
    for n in names:
        if n in values and values[n] is not None:
            return values[n]
    raise KeyError(f"none of {names} in table values {sorted(values)}")


class TableSizes:
    """Reads cadforge.tables (lookup_standard). Value-key names follow CAD_RULES §12 column names; a few aliases are
    accepted because the P0 table builder owns the exact spelling."""

    def __init__(self) -> None:
        from cadforge import tables
        self._t = tables
        self._cites: dict[str, Cite] = {}

    def _look(self, table: str, key: str, what: str) -> dict[str, Any]:
        r = self._t.lookup_standard(table, key)
        self._cites[what] = Cite(list(r.src), r.conf.value if hasattr(r.conf, "value") else str(r.conf))
        return dict(r.values)

    def clearance(self, thread: str, series: str = "medium") -> float:
        v = self._look("iso273_clearance", f"{thread_of(thread)}:{series}", "clearance")
        return float(_pick(v, "d", series, "clr"))

    def tap_drill(self, thread: str) -> float:
        v = self._look("tap_drill", thread_of(thread), "tap_drill")
        return float(_pick(v, "d", "tap", "drill"))

    def pitch(self, thread: str) -> float:
        v = self._look("tap_drill", thread_of(thread), "pitch")
        return float(_pick(v, "P", "pitch", "p"))

    def head(self, thread: str) -> tuple[float, float]:
        v = self._look("iso4762_shcs", thread_of(thread), "head")
        return float(_pick(v, "dk", "head_d")), float(_pick(v, "k", "head_h"))

    def lengths(self, thread: str) -> list[float]:
        try:
            v = self._look("iso4762_lengths", thread_of(thread), "lengths")
        except KeyError:
            v = self._look("iso4762_lengths", "all", "lengths")
        return [float(x) for x in _pick(v, "lengths", "l", "values")]

    def cbore(self, thread: str) -> tuple[float, float]:
        v = self._look("cbore", thread_of(thread), "cbore")
        if "d" in v:
            d = float(v["d"])
        else:                                     # FDM default = max(DIN 974-1, Machinery's Handbook)
            cands = [float(v[k]) for k in ("din974", "mh") if v.get(k) is not None]
            if not cands:
                raise KeyError(f"cbore {thread}: no diameter in {sorted(v)}")
            d = max(cands)
        return d, float(_pick(v, "depth"))

    def nut(self, thread: str) -> tuple[float, float]:
        v = self._look("iso4032_nut", thread_of(thread), "nut")
        return float(_pick(v, "s")), float(_pick(v, "m"))

    def insert(self, spec: str) -> tuple[float, float, float]:
        # the exact spec only: never substitute another insert for an unknown one
        v = self._look("heat_set_insert", spec, "insert")
        return (float(_pick(v, "hole")), float(_pick(v, "min_wall")),
                float(_pick(v, "L", "L_std", "length")))

    def selftap(self, thread: str) -> tuple[float, float, float]:
        v = self._look("self_tap", thread_of(thread), "selftap")
        d = nominal_d(thread)
        pilot = v.get("pilot")
        if pilot is None:
            pilot = float(_pick(v, "pilot_factor")) * d
        boss = v.get("boss_od_min")
        if boss is None:
            boss = float(_pick(v, "boss_od_factor")) * d
        eng = v.get("engagement_min")
        if eng is None:
            eng = float(_pick(v, "engagement_factor")) * d
        return float(pilot), float(boss), float(eng)

    def iso2768(self, cls: str, size: float) -> float:
        v = self._look("iso2768", f"{cls}@{size:g}", "iso2768")
        return float(_pick(v, "tol", "t", "value"))

    def iso286_fit(self, fit: str, d: float) -> dict[str, Any]:
        r = dict(self._t.iso286_fit(fit, d))
        conf = r.get("conf")
        self._cites["iso286"] = Cite(["iso286"], conf.value if hasattr(conf, "value") else str(conf or "S"))
        r["conf"] = conf.value if hasattr(conf, "value") else str(conf or "S")
        return r

    def cite(self, what: str) -> Cite:
        return self._cites.get(what, Cite(["harness"], "D"))


@dataclass
class DictSizes:
    """Sizes from an explicit mapping (tests / injected tables). Layout mirrors CAD_RULES §12.1:
    {"M3": {"P": .5, "tap": 2.5, "clr": [3.2, 3.4, 3.6], "head": [5.5, 3.0], "cbore": [6.5, 6.5, 3.4],
            "nut": [5.5, 2.4]}, ...}, inserts {"CNCK-M3x5.7": [4.0, 1.6, 5.7]}, lengths [..], iso2768 bands."""
    fasteners: dict[str, dict[str, Any]]
    inserts: dict[str, tuple[float, float, float]]
    preferred_lengths: list[float]
    selftap_factors: tuple[float, float, float] = (0.8, 2.0, 2.0)
    iso2768_bands: dict[str, list[tuple[float, float, float]]] = field(default_factory=dict)
    src: dict[str, Cite] = field(default_factory=dict)
    # ISO 286 zones: zone -> [(over_mm, up_to_mm, upper_um, lower_um, conf)], preferred fit -> declared category
    iso286_zones: dict[str, list[tuple[float, float, float, float, str]]] = field(default_factory=dict)
    iso286_preferred: dict[str, str] = field(default_factory=dict)

    def _row(self, thread: str) -> dict[str, Any]:
        t = thread_of(thread)
        if t not in self.fasteners:
            raise KeyError(f"unknown thread {t!r}; known {sorted(self.fasteners)}")
        return self.fasteners[t]

    def clearance(self, thread: str, series: str = "medium") -> float:
        i = {"fine": 0, "medium": 1, "coarse": 2}[series]
        return float(self._row(thread)["clr"][i])

    def tap_drill(self, thread: str) -> float:
        return float(self._row(thread)["tap"])

    def pitch(self, thread: str) -> float:
        return float(self._row(thread)["P"])

    def head(self, thread: str) -> tuple[float, float]:
        dk, k = self._row(thread)["head"]
        return float(dk), float(k)

    def lengths(self, thread: str) -> list[float]:
        return list(self.preferred_lengths)

    def cbore(self, thread: str) -> tuple[float, float]:
        din, mh, depth = self._row(thread)["cbore"]
        d = max(x for x in (din, mh) if x is not None)
        return float(d), float(depth)

    def nut(self, thread: str) -> tuple[float, float]:
        s, m = self._row(thread)["nut"]
        return float(s), float(m)

    def insert(self, spec: str) -> tuple[float, float, float]:
        if spec in self.inserts:
            return tuple(map(float, self.inserts[spec]))        # type: ignore[return-value]
        raise KeyError(f"unknown insert {spec!r}; known {sorted(self.inserts)}")

    def selftap(self, thread: str) -> tuple[float, float, float]:
        d = nominal_d(thread)
        p, b, e = self.selftap_factors
        return p * d, b * d, e * d

    def iso286_fit(self, fit: str, d: float) -> dict[str, Any]:
        m = re.fullmatch(r"([A-Z]+\d+)/([a-z]+\d+)", fit.strip())
        if not m:
            raise KeyError(f"bad ISO 286 fit {fit!r}; e.g. H7/g6")

        def zone(z: str) -> tuple[float, float, str]:
            for lo, hi, up, low, conf in self.iso286_zones.get(z, []):
                if lo < d <= hi:
                    return float(up), float(low), conf
            raise KeyError(f"ISO 286 zone {z} not tabulated at d {d:g}")
        ES, EI, c1 = zone(m.group(1))
        es, ei, c2 = zone(m.group(2))
        c_min, c_max = round((EI - es) / 1000, 6), round((ES - ei) / 1000, 6)
        return {"fit": fit.strip(), "d": d, "hole": [ES, EI], "shaft": [es, ei], "c_min": c_min, "c_max": c_max,
                "category": _iso286_category(c_min, c_max),
                "declared_category": self.iso286_preferred.get(fit.strip()),
                "conf": "U" if "U" in (c1, c2) else "S"}

    def iso2768(self, cls: str, size: float) -> float:
        for lo, hi, tol in self.iso2768_bands.get(cls, []):
            if lo < size <= hi or (lo == 0.5 and size >= lo and size <= hi):
                return float(tol)
        raise KeyError(f"iso2768 {cls} has no band for {size}")

    def cite(self, what: str) -> Cite:
        return self.src.get(what, Cite(["harness"], "D"))


def default_sizes() -> Sizes:
    """The production size source: cadforge.tables. Raises if the tables are not available (never guesses)."""
    return TableSizes()
