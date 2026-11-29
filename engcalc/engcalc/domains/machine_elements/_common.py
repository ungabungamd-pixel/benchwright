"""Shared helpers and citations for the machine_elements domain (this module defines no calculators)."""
from __future__ import annotations

import math
import re
from fractions import Fraction

from engcalc.core import InputError, RangeError, cite, get_table

# ------------------------------------------------------------------------------------------------
# Sources (one string per work; cite(...) adds the locator)
# ------------------------------------------------------------------------------------------------
SHIGLEY10 = ("R. G. Budynas, J. K. Nisbett, Shigley's Mechanical Engineering Design, 10th ed., "
             "McGraw-Hill Education (2015)")
ISO68 = "ISO 68-1:1998, ISO general purpose screw threads - Basic profile - Part 1: Metric screw threads"
ISO724 = "ISO 724:1993, ISO general-purpose metric screw threads - Basic dimensions"
ISO898 = ("ISO 898-1:2013, Mechanical properties of fasteners made of carbon steel and alloy steel - Part 1: "
          "Bolts, screws and studs with specified property classes")
ASME_B11 = "ASME B1.1-2003, Unified Inch Screw Threads (UN and UNR Thread Form)"
MH31 = "E. Oberg et al., Machinery's Handbook, 31st ed., Industrial Press (2020)"
ISO286_1 = ("ISO 286-1:2010, Geometrical product specifications (GPS) - ISO code system for tolerances on linear "
            "sizes - Part 1: Basis of tolerances, deviations and fits")
ISO286_2 = ("ISO 286-2:2010, Geometrical product specifications (GPS) - ISO code system for tolerances on linear "
            "sizes - Part 2: Tables of standard tolerance classes and limit deviations for holes and shafts")
ISO281 = "ISO 281:2007, Rolling bearings - Dynamic load ratings and rating life"


def shig(locator: str, note: str = ""):
    """Citation of Shigley 10e at a locator."""
    return cite(SHIGLEY10, locator, note=note)


# ------------------------------------------------------------------------------------------------
# Table helpers
# ------------------------------------------------------------------------------------------------
def visible_rows(tbl) -> list[dict]:
    """Rows that are not 'unverified' (the same rows the table API shows by default)."""
    return [r for r in tbl.rows if r.get("confidence", tbl.confidence) != "unverified"]


def band_values(table_id: str, size: float, columns: list[str], *, what: str = "size",
                over: str = "over", to: str = "to", first_inclusive: bool = False) -> dict:
    """Look up the row whose band satisfies over < size <= to (first band: over <= size if first_inclusive).
    The read is recorded (citations attached to the result). Returns {column: value}."""
    tbl = get_table(table_id)
    rows = visible_rows(tbl)
    key = tbl.key[0]
    lo_all = min(r[over] for r in rows)
    hi_all = max(r[to] for r in rows)
    for r in rows:
        lower_ok = (r[over] <= size) if (first_inclusive and r[over] == lo_all) else (r[over] < size)
        if lower_ok and size <= r[to]:
            res = tbl.lookup({key: r[key]}, None, columns)
            return {c: res["values"][c]["value"] for c in columns}
    raise RangeError(f"{what} = {size:g} mm is outside the table {table_id} ({lo_all:g} .. {hi_all:g} mm)",
                     fix=f"use a {what} within {lo_all:g} .. {hi_all:g} mm")


def lookup_row(table_id: str, where: dict, columns: list[str]) -> dict:
    res = get_table(table_id).lookup(where, None, columns)
    return {c: res["values"][c]["value"] for c in columns}


# ------------------------------------------------------------------------------------------------
# Screw-thread parsing and basic-profile geometry
# ------------------------------------------------------------------------------------------------
_MULT = chr(0xD7)          # multiplication sign typed by users ("M10 x 1.5" with a unicode times)


def _fmt(x: float) -> str:
    return f"{x:.6g}"


def parse_metric(text: str) -> dict:
    """'M10' (coarse), 'M10x1.25', 'm 8 x 1' -> {d, p, designation, series, standard, row}."""
    s = str(text).strip().lower().replace(_MULT, "x").replace("*", "x").replace(" ", "")
    s = re.sub(r"(mm)$", "", s)
    m = re.match(r"^m(\d+(?:\.\d+)?)(?:x(\d+(?:\.\d+)?))?$", s)
    if not m:
        raise InputError(f"thread {text!r} is not an ISO metric designation",
                         fix="write e.g. 'M10' (coarse pitch) or 'M10x1.25' (fine pitch); for inch threads "
                             "use e.g. '1/4-20'", field="thread")
    d = float(m.group(1))
    tbl = get_table("machine_elements.metric_threads")
    size = "M" + _fmt(d)
    rows = [r for r in visible_rows(tbl) if r["size"] == size]
    if m.group(2) is None:
        coarse = [r for r in rows if r["series"] == "coarse"]
        if not coarse:
            raise InputError(f"no coarse-pitch row for {size} in machine_elements.metric_threads",
                             fix="give the pitch explicitly, e.g. 'M%sx1.5'" % _fmt(d), field="thread")
        p = float(coarse[0]["p"])
    else:
        p = float(m.group(2))
    if not (0 < p <= 0.3 * d):
        raise RangeError(f"pitch {p:g} mm is not plausible for a {d:g} mm thread (ISO pitches are <= 0.25 d)",
                         fix="check the designation, e.g. 'M10x1.5'", field="thread")
    des = f"{size}x{_fmt(p)}"
    match = [r for r in rows if math.isclose(r["p"], p, rel_tol=1e-9)]
    row = None
    if match:
        tbl.lookup({"designation": match[0]["designation"]}, None, ["d", "p", "series"])   # records the citation
        row = {k: match[0][k] for k in ("d", "p", "series", "at", "ar")}
    return {"system": "metric", "d": d, "p": p, "designation": des,
            "series": row["series"] if row else "non-standard", "standard": row is not None, "row": row}


_SERIES_WORDS = ("unef", "unc", "unf", "unr", "un")


def parse_unified(text: str) -> dict:
    """'1/4-20', '1/4-20 UNC', '#10-32', '10-24', '1 1/4-7', '1-1/4-7' -> {d_in, tpi, size, series, standard}."""
    s = str(text).strip().lower()
    s = re.sub(r"-?\s*[123][ab]\s*$", "", s)                  # class of fit suffix (2A, 3B)
    for w in _SERIES_WORDS:
        if s.endswith(w):
            s = s[: -len(w)].strip(" -")
            break
    s = s.replace("no.", "#").replace("no ", "#").strip()
    m = re.match(r"^(.*\S)\s*-\s*(\d+)$", s)
    if not m:
        raise InputError(f"thread {text!r} is not a unified inch designation",
                         fix="write e.g. '1/4-20', '#10-32' or '1 1/4-7'", field="thread")
    size_txt, tpi = m.group(1).strip(), int(m.group(2))
    size_txt = re.sub(r"^(\d+)-(\d+/\d+)$", r"\1 \2", size_txt)    # 1-1/4 -> 1 1/4
    numbered = None
    if size_txt.startswith("#"):
        numbered = int(size_txt[1:].strip())
    elif re.fullmatch(r"\d+", size_txt):
        n = int(size_txt)
        if n == 1 and tpi not in (64, 72):
            numbered = None                                    # '1-8' is 1 inch
        elif n <= 12:
            numbered = n
    if numbered is not None:
        if not 0 <= numbered <= 12:
            raise InputError(f"numbered size #{numbered} does not exist", fix="numbered sizes are #0 to #12",
                             field="thread")
        d_in = 0.060 + 0.013 * numbered
        key = f"#{numbered}"
    else:
        try:
            parts = size_txt.split()
            val = sum(Fraction(x) for x in parts)
        except (ValueError, ZeroDivisionError):
            raise InputError(f"cannot read the size {size_txt!r} in {text!r}",
                             fix="write e.g. '1/4-20' or '1 1/4-7'", field="thread") from None
        d_in = float(val)
        whole = int(val)
        frac = val - whole
        key = (f"{whole} {frac}" if whole and frac else (str(frac) if frac else str(whole)))
    if not (0 < d_in <= 6):
        raise RangeError(f"size {d_in:g} in is outside 0 .. 6 in", fix="check the designation", field="thread")
    if not (1.0 / tpi <= 0.3 * d_in):
        raise RangeError(f"{tpi} threads per inch is not plausible for a {d_in:g} in thread",
                         fix="check the designation, e.g. '1/4-20'", field="thread")
    tbl = get_table("machine_elements.unified_threads")
    rows = [r for r in visible_rows(tbl) if r["size"] == key]
    series = "UN"
    standard = False
    if rows:
        r = rows[0]
        tbl.lookup({"size": key}, None, ["d", "unc_tpi", "unf_tpi"])
        if r["unc_tpi"] == tpi:
            series, standard = "UNC", True
        elif r["unf_tpi"] == tpi:
            series, standard = "UNF", True
    return {"system": "unified", "d_in": d_in, "tpi": tpi, "size": key, "series": series, "standard": standard,
            "designation": f"{key}-{tpi} {series}"}


def parse_thread(text: str) -> dict:
    """Metric if the text starts with 'M', else unified. Adds d and p in mm for both systems."""
    s = str(text).strip()
    if s[:1] in ("M", "m"):
        t = parse_metric(s)
    else:
        t = parse_unified(s)
        t["d"] = t["d_in"] * 25.4
        t["p"] = 25.4 / t["tpi"]
    return t


SQRT3_2 = math.sqrt(3.0) / 2.0


def basic_profile(d: float, p: float) -> dict:
    """ISO 68-1 / unified basic profile (60 deg): H, d2, D1, d3 (ISO bolt root), At, Ar (ISO), same units."""
    h = SQRT3_2 * p
    d2 = d - 0.75 * h            # = d - 0.649519 P
    d1 = d - 1.25 * h            # = d - 1.082532 P  (basic minor diameter of the internal thread)
    d3 = d - (17.0 / 12.0) * h   # = d - 1.226869 P  (minor diameter of the external thread, ISO)
    at = math.pi / 4.0 * ((d2 + d3) / 2.0) ** 2
    ar = math.pi / 4.0 * d3 ** 2
    return {"h": h, "d2": d2, "d1": d1, "d3": d3, "at": at, "ar": ar}


def thread_at_mm2(t: dict) -> float:
    """Tensile stress area in mm^2 for a parsed thread (metric: ISO formula; unified: Shigley Table 8-2 rule)."""
    if t["system"] == "metric":
        return basic_profile(t["d"], t["p"])["at"]
    d, n = t["d_in"], t["tpi"]
    return math.pi / 4.0 * (d - 0.9742785 / n) ** 2 * 645.16


# ------------------------------------------------------------------------------------------------
# Small numeric helpers
# ------------------------------------------------------------------------------------------------
def bisect(f, lo: float, hi: float, tol: float = 1e-12, maxit: int = 300) -> float:
    """Root of f on [lo, hi] by bisection (f(lo) and f(hi) must differ in sign)."""
    flo, fhi = f(lo), f(hi)
    if flo == 0:
        return lo
    if fhi == 0:
        return hi
    if (flo > 0) == (fhi > 0):
        raise RangeError("no solution in the physical range for these inputs",
                         fix="check that the inputs are consistent")
    for _ in range(maxit):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm == 0 or (hi - lo) <= tol * max(1.0, abs(mid)):
            return mid
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)
