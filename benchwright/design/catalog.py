"""Stage 3's part search: where purchasable parts come from.

Sources are pluggable and all return the same records (the shapes in data/drone_parts.json):
    LocalCatalog   the bundled class-typical catalog (offline, deterministic; every record says "typical")
    WebSource      searches the web for live listings of a part class, asks the model to read specs off each
                   listing into the same schema, and caches the result (~/.cache/benchwright/parts). Numbers the
                   model reads must appear in the listing text; anything else is dropped.
A design records which source each chosen part came from, and the BOM says "typical, verify" for catalog parts.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
KINDS = ("props", "motors", "escs", "flight_controllers", "batteries", "receivers", "gps", "cameras")


class LocalCatalog:
    name = "catalog"

    def __init__(self, path: Path | None = None):
        self.path = path or DATA / "drone_parts.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8"))
        self.about = self.data.get("_about", "")

    def parts(self, kind: str) -> list[dict]:
        return [dict(p, source="catalog (typical)") for p in self.data.get(kind, [])]

    def get(self, kind: str, pid: str) -> dict:
        for p in self.parts(kind):
            if p["id"] == pid:
                return p
        raise KeyError(f"no {kind} part {pid!r}")

    def hardware(self, hid: str) -> dict:
        return self.get("hardware", hid)

    def wire(self, awg: str) -> dict:
        for w in self.data["wire"]:
            if w["awg"] == str(awg):
                return w
        raise KeyError(awg)

    def filament(self, name: str) -> dict:
        return self.data["filaments"][name]


QUERIES = {"motors": "{stator} brushless motor {kv}kv specs weight", "props": "{d} inch drone propeller",
           "batteries": "{cells}S {mah}mAh lipo battery weight", "escs": "4 in 1 ESC {a}A 30.5x30.5",
           "flight_controllers": "F405 flight controller 30.5x30.5"}


class WebSource:
    """Live listings. Needs network and a search endpoint: BENCHWRIGHT_SEARCH_URL (a SearXNG instance's
    /search?format=json, which you can run locally) or DuckDuckGo's HTML results page by default."""
    name = "web"

    def __init__(self, llm=None, cache_dir: Path | None = None, timeout: float = 15):
        self.llm = llm
        self.cache = cache_dir or Path(os.environ.get("BENCHWRIGHT_CACHE", Path.home() / ".cache" / "benchwright")) / "parts"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.base = os.environ.get("BENCHWRIGHT_SEARCH_URL")

    def _get(self, url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": "benchwright-parts/0.2"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read().decode("utf-8", errors="replace")

    def search(self, query: str, n: int = 5) -> list[dict]:
        key = hashlib.sha1(query.encode()).hexdigest()[:16]
        cp = self.cache / f"search-{key}.json"
        if cp.exists():
            return json.loads(cp.read_text())
        if self.base:
            d = json.loads(self._get(self.base + ("&" if "?" in self.base else "?") + "format=json&q="
                                     + urllib.parse.quote(query)))
            hits = [{"title": h.get("title", ""), "url": h.get("url", ""), "text": h.get("content", "")}
                    for h in d.get("results", [])[:n]]
        else:
            html = self._get("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query))
            hits = []
            for m in re.finditer(r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>'
                                 r'(.*?)</a>', html, re.S):
                hits.append({"url": urllib.parse.unquote(m.group(1)), "title": re.sub("<.*?>", "", m.group(2)),
                             "text": re.sub("<.*?>", "", m.group(3))})
                if len(hits) >= n:
                    break
        cp.write_text(json.dumps(hits))
        return hits

    def read_listing(self, kind: str, hit: dict, template: dict) -> dict | None:
        """The model reads one listing into the catalog schema; numbers not in the listing are dropped."""
        if self.llm is None:
            return None
        schema = {"type": "object", "properties": {k: {"type": ["number", "string", "null"]} for k in template},
                  "required": list(template), "additionalProperties": False}
        sys = ("Read the product listing into JSON with exactly these fields. Copy numbers from the text; use null "
               "for anything the text does not state. Never estimate.")
        d = self.llm.ask_json("helper", sys, json.dumps(hit)[:3000], schema, name=f"parts_{kind}")
        if not d:
            return None
        nums = set(re.findall(r"\d+(?:\.\d+)?", hit["title"] + " " + hit["text"]))
        clean = {k: (v if not isinstance(v, (int, float)) or str(v).rstrip("0").rstrip(".") in
                     {n.rstrip("0").rstrip(".") if "." in n else n for n in nums} else None) for k, v in d.items()}
        clean.update(source=f"web: {hit['url']}", id="web-" + hashlib.sha1(hit["url"].encode()).hexdigest()[:8])
        return clean
