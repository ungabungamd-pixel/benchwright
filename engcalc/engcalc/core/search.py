"""Keyword search: BM25 (Robertson & Zaragoza, 'The Probabilistic Relevance Framework: BM25 and Beyond',
Foundations and Trends in IR 3(4), 2009, Eq. 3.15 with k1 = 1.2, b = 0.75) over weighted fields, plus an
IDF-weighted coverage score so that out-of-scope queries are reported as 'weak' or 'none' instead of
returning a confident but irrelevant calculator.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORDS = frozenset("""a an and are as at be by calc calculate calculation calculator compute do does find for from
get give how i in into is it me my of on or over per please the through to tool use using what when which with
you your across between""".split())
_TOKEN = re.compile(r"[a-z0-9]+")
# Abbreviations a user (or a small LLM) types for words the descriptions spell out. A query term matches if it
# OR one of its synonyms matches; an empty value marks a filler word that is dropped.
SYNONYMS = {
    "temp": "temperature", "dia": "diameter", "res": "resistance", "resistor": "resistance",
    "cap": "capacitor", "capacitance": "capacitor", "inductance": "inductor", "freq": "frequency",
    "volt": "voltage", "amp": "current", "accel": "acceleration", "vel": "velocity", "speed": "velocity",
    "dist": "distance", "thk": "thickness", "len": "length", "hx": "exchanger", "heatsink": "sink",
    "approx": "", "approximately": "", "value": "", "values": "",
    "should": "", "would": "", "could": "",
}
STRONG_COVERAGE = 0.6


def stem(tok: str) -> str:
    """Light plural folding only (no aggressive stemming, so 'bearing' and 'bear' stay distinct)."""
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("sses"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith(("ss", "us", "is")):
        return tok[:-1]
    return tok


def tokenize(text: str) -> list[str]:
    """Document tokens: lowercase alphanumeric runs, stopwords removed, plurals folded."""
    out = []
    for t in _TOKEN.findall(text.lower().replace("_", " ")):
        if t in STOPWORDS or (len(t) == 1 and not t.isdigit()):
            continue
        out.append(stem(t))
    return out


def query_groups(text: str) -> list[list[str]]:
    """Query tokens as groups [term, synonyms...]; a group counts as matched if any member matches."""
    groups: list[list[str]] = []
    for t in _TOKEN.findall(text.lower().replace("_", " ")):
        if t in STOPWORDS or (len(t) == 1 and not t.isdigit()):
            continue
        if t in SYNONYMS and not SYNONYMS[t]:
            continue
        g = [stem(t)] + [stem(x) for x in SYNONYMS.get(t, "").split()]
        g = list(dict.fromkeys(g))
        if g not in groups:
            groups.append(g)
    return groups


@dataclass
class Hit:
    key: str
    score: float
    coverage: float
    matched: list[str]


class BM25:
    def __init__(self, docs: dict[str, list[str]], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = {k: Counter(v) for k, v in docs.items()}
        self.len = {k: sum(c.values()) for k, c in self.docs.items()}
        self.n = len(docs)
        self.avg = (sum(self.len.values()) / self.n) if self.n else 0.0
        df: Counter = Counter()
        for c in self.docs.values():
            df.update(c.keys())
        self.df = df

    def idf(self, term: str) -> float:
        n = self.df.get(term, 0)
        return math.log((self.n - n + 0.5) / (n + 0.5) + 1.0)

    def search(self, groups: list[list[str]], keys: list[str] | None = None) -> list[Hit]:
        if not groups or not self.n:
            return []
        terms = list(dict.fromkeys(t for g in groups for t in g))
        gidf = [max(self.idf(t) for t in g) for g in groups]
        total = sum(gidf) or 1.0
        hits = []
        for k in (keys if keys is not None else self.docs):
            c = self.docs[k]
            dl = self.len[k] or 1
            s = 0.0
            for t in terms:
                f = c.get(t, 0)
                if f:
                    s += self.idf(t) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avg or 1)))
            if s <= 0:
                continue
            matched_groups = [i for i, g in enumerate(groups) if any(c.get(t, 0) for t in g)]
            cov = sum(gidf[i] for i in matched_groups) / total
            hits.append(Hit(k, s, cov, [groups[i][0] for i in matched_groups]))
        hits.sort(key=lambda h: (-h.score, h.key))
        return hits


def match_quality(hits: list[Hit]) -> str:
    if not hits:
        return "none"
    best = max(h.coverage for h in hits[:5])
    return "strong" if best >= STRONG_COVERAGE else "weak"
