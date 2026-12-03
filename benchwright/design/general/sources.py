"""Check a breakdown against sources online: does a reference on the kind of project name each sub-assembly?

The reference is the project's Wikipedia article (found by search when no archetype names one) plus any sources
the archetype lists. Only the verdicts are kept (which terms each page named, the URL and the date), never the page
text. Verdicts are cached in data/source_cache/ so an offline run reproduces the last online check and says when
it was made; with no network and no cache, each sub-assembly says "not checked".
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "data" / "source_cache"
UA = "Benchwright/0.1 (open-source hardware design tool; https://github.com/ungabungamd-pixel/benchwright)"
API = "https://en.wikipedia.org/w/api.php"
BLOCK_TERMS = {
    "structure": ["frame", "housing", "mount", "stand"],
    "enclosure": ["enclosure", "housing", "case", "box"],
    "controller": ["microcontroller", "controller", "computer", "electronic", "software"],
    "power": ["battery", "power", "supply"],
    "rotary_axis": ["motor", "rotat", "turntable"],
    "linear_axis": ["rail", "track", "linear", "slide"],
    "wheel_drive": ["wheel", "motor"],
    "positioner": ["servo", "actuator"],
    "sensing": ["sensor"],
    "weighing": ["load cell", "strain gauge"],
    "imaging": ["camera", "image"],
    "illumination": ["light", "led"],
    "display": ["display", "screen"],
    "user_input": ["button", "control"],
    "alert": ["alarm", "alert", "buzzer"],
    "timekeeping": ["clock", "timer"],
    "storage": ["memory", "storage", "log"],
    "fluid_pump": ["pump"],
    "fan": ["fan"],
    "elastic_launcher": ["elastic", "rubber", "band"],
    "ammo": ["ammunition", "projectile", "shot"],
    "fixings": ["screw", "bolt", "anchor"],
}
SKIP_HOSTS = ("libgen", "z-lib", "zlibrary", "pdfdrive", "vdoc.pub", "dokumen.pub", "epdf.pub", "doku.pub",
              "scribd.com", "studocu.com", "coursehero.com")


def _get(url: str, timeout: float = 12.0) -> str | None:
    host = urllib.parse.urlparse(url).netloc.lower()
    if any(h in host for h in SKIP_HOSTS):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def _wiki_title(url: str) -> str | None:
    m = re.search(r"wikipedia\.org/wiki/([^#?]+)", url)
    return urllib.parse.unquote(m.group(1)).replace("_", " ") if m else None


def wiki_text(title: str) -> str | None:
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                "titles": title, "format": "json"})
    raw = _get(f"{API}?{q}")
    if not raw:
        return None
    try:
        pages = json.loads(raw)["query"]["pages"]
        txt = next(iter(pages.values())).get("extract")
        return txt or None
    except (KeyError, ValueError, StopIteration):
        return None


def wiki_search(query: str) -> str | None:
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query, "srlimit": 1,
                                "format": "json"})
    raw = _get(f"{API}?{q}")
    try:
        hits = json.loads(raw)["query"]["search"] if raw else []
        return hits[0]["title"] if hits else None
    except (KeyError, ValueError):
        return None


def page_text(url: str) -> str | None:
    t = _wiki_title(url)
    if t:
        return wiki_text(t)
    raw = _get(url)
    if not raw:
        return None
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw))


def _key(project: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", project.lower()).strip("-")[:60] or "project"


# The verdicts one run used, kept with its recording so a replay reads exactly them: a live run writes every
# project's verdicts to its folder's sources.json; a replay of a recording that has one reads only that file and
# never the shared cache (whose contents change with every live run on the machine), and never writes it.
_RUN: dict = {"read": None, "write": None, "used": {}}


def begin_run(write: Path | None, read: Path | None = None) -> None:
    """Start a run's verdict store: `write` is the run's own sources.json, `read` a recording's (a replay)."""
    stored = None
    if read is not None and Path(read).exists():
        try:
            stored = json.loads(Path(read).read_text(encoding="utf-8"))
        except ValueError:
            stored = None
    _RUN.update({"read": stored, "write": Path(write) if write else None, "used": {}})


def end_run() -> None:
    _RUN.update({"read": None, "write": None, "used": {}})


def _used(project: str, data: dict) -> None:
    _RUN["used"][_key(project)] = data
    if _RUN["write"] is not None:
        _RUN["write"].parent.mkdir(parents=True, exist_ok=True)
        _RUN["write"].write_text(json.dumps(_RUN["used"], indent=1, sort_keys=True), encoding="utf-8")


def _load_cache(project: str) -> dict:
    if _RUN["read"] is not None:                 # a replay with its own recorded verdicts
        return dict(_RUN["read"].get(_key(project)) or {})
    p = CACHE / f"{_key(project)}.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def _save_cache(project: str, data: dict) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"{_key(project)}.json").write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")


def terms_for(item: dict, archetype: dict | None, block_only: bool = False) -> list[str]:
    block = item.get("block", "")
    t = list((archetype or {}).get("terms", {}).get(block, [])) + BLOCK_TERMS.get(block, [])
    if block_only:                 # a sub-assembly's own name ("sling motor") cannot vouch for itself
        return list(dict.fromkeys(t))
    t += [w for w in re.findall(r"[a-z]{4,}", str(item.get("name", "")).lower())
          if w not in ("and", "with", "electronics", "box", "plates")]
    return list(dict.fromkeys(t))


def validate(project: str, items: list[dict], archetype: dict | None, online: bool = True) -> dict:
    """For each item ({name, block, ...}): which sources name it. Returns {"sources": [...], "items": {name: {...}},
    "checked": date or None, "mode": "online" | "cache" | "none"}."""
    cache = _load_cache(project)
    srcs = [s["url"] for s in (archetype or {}).get("sources", [])]
    texts: dict[str, str] = {}
    mode = "none"
    if online:
        if not srcs:
            t = wiki_search(project)
            if t:
                srcs = ["https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_"))]
        for u in srcs:
            txt = page_text(u)
            if txt:
                texts[u] = txt.lower()
        if texts:
            mode = "online"
    out = {"sources": srcs or cache.get("sources", []), "items": {}, "mode": mode,
           "checked": time.strftime("%Y-%m-%d") if mode == "online" else cache.get("checked")}
    hits_cache = cache.get("hits", {})
    for it in items:
        terms = terms_for(it, archetype, block_only=it.get("origin") == "model")
        found = {}
        if texts:
            for u, txt in texts.items():
                hit = [w for w in terms if re.search(r"\b" + re.escape(w) + (r"" if len(w) > 5 else r"s?\b"), txt)]
                if hit:
                    found[u] = hit
            hits_cache[it["name"]] = {"terms": terms, "found": found}
        elif it["name"] in hits_cache:
            found = hits_cache[it["name"]].get("found", {})
            out["mode"] = "cache"
        status = ("named in source" if found else
                  ("not named in the sources read" if (texts or it["name"] in hits_cache) else "not checked (offline)"))
        out["items"][it["name"]] = {"status": status, "found": found, "terms": terms}
    if texts:
        data = {"sources": list(texts), "checked": out["checked"], "hits": hits_cache}
        if _RUN["read"] is None:
            _save_cache(project, data)
        _used(project, data)
    else:
        _used(project, cache)                    # what this run read: the cache's verdicts, or none
    return out
