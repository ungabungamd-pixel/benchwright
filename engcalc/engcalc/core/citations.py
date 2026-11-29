"""Citations and confidence tags.

Every equation, table row and conversion factor in engcalc carries a Citation. A citation must be specific:
the `source` names the work INCLUDING a year (and edition for books), and `locator` points inside it
(chapter / section / table / equation / example / page). A public authoritative URL may replace the locator.

Confidence tags (calculators, table rows, constants):
    high        exact definition, standard value, or textbook formula/value checked against the source
    medium      published empirical correlation with stated scatter, or a transcription not yet double-checked
    low         rule of thumb, typical/datasheet value, or a source of limited authority
    unverified  NOT checked. Excluded from default search results, choices and lookups; never used silently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

CONFIDENCE_LEVELS = ("high", "medium", "low", "unverified")
CONFIDENCE_MEANING = {
    "high": "exact definition, standard value, or textbook formula/value checked against the cited source",
    "medium": "published empirical correlation with known scatter, or a transcription not yet double-checked",
    "low": "rule of thumb, typical/datasheet value, or a source of limited authority",
    "unverified": "NOT checked against a source; excluded from defaults and never used silently",
}
_YEAR = re.compile(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)")
_URL = re.compile(r"^https?://\S+$")


def check_confidence(value: Any, where: str = "") -> str:
    if value not in CONFIDENCE_LEVELS:
        raise ValueError(f"{where}confidence must be one of {CONFIDENCE_LEVELS}, got {value!r}")
    return value


def confidence_rank(value: str) -> int:
    """0 = high ... 3 = unverified (higher is weaker)."""
    return CONFIDENCE_LEVELS.index(value)


def weakest(levels) -> str:
    levels = list(levels)
    return max(levels, key=confidence_rank) if levels else "high"


def is_ascii(s: str) -> bool:
    return all(ord(c) < 128 for c in s)


@dataclass(frozen=True)
class Citation:
    """A specific reference.

    source  : "Incropera, DeWitt, Bergman & Lavine, Fundamentals of Heat and Mass Transfer, 7th ed., Wiley (2011)"
              or "IPC-2221B (2012), Generic Standard on Printed Board Design"
    locator : "Sec. 3.1, Eq. 3.6; Example 1.1"  (chapter / section / table / equation / example / page)
    url     : public authoritative URL (optional; may replace the locator)
    note    : anything a reader must know (e.g. "chart curve-fit, conservative")
    """

    source: str
    locator: str = ""
    url: str = ""
    note: str = ""

    def problems(self) -> list[str]:
        p = []
        if not isinstance(self.source, str) or not self.source.strip():
            return ["citation source is empty"]
        if not _YEAR.search(self.source) and not _URL.match(self.url or ""):
            p.append(f"citation {self.source!r} has no year and no URL (books need edition + year, standards "
                     "need their designation + year)")
        if not (self.locator or "").strip() and not (self.url or "").strip():
            p.append(f"citation {self.source!r} needs a locator (chapter/section/table/equation/page) or a URL")
        if self.url and not _URL.match(self.url):
            p.append(f"citation url {self.url!r} is not an http(s) URL")
        for f in (self.source, self.locator, self.url, self.note):
            if f and not is_ascii(f):
                p.append(f"citation text must be ASCII: {f!r}")
        return p

    def text(self) -> str:
        s = self.source.strip()
        if self.locator:
            s += f", {self.locator.strip()}"
        if self.url:
            s += f" <{self.url.strip()}>"
        if self.note:
            s += f" [{self.note.strip()}]"
        return s

    def to_dict(self) -> dict[str, str]:
        d = {"source": self.source, "locator": self.locator}
        if self.url:
            d["url"] = self.url
        if self.note:
            d["note"] = self.note
        return d


def cite(source: str, locator: str = "", url: str = "", note: str = "") -> Citation:
    """Shorthand constructor: cite("Shigley's Mechanical Engineering Design, 10th ed., McGraw-Hill (2015)",
    "Sec. 8-8, Eq. 8-27")."""
    return Citation(source, locator, url, note)


def as_citation(x: Any) -> Citation:
    if isinstance(x, Citation):
        return x
    if isinstance(x, dict):
        return Citation(x.get("source", ""), x.get("locator", ""), x.get("url", ""), x.get("note", ""))
    raise TypeError(f"expected a Citation (use cite(source, locator)), got {type(x).__name__}: {x!r}")
