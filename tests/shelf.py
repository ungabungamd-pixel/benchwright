"""A shop for tests: listings from a fixture file, searched by their words, so the one design path runs offline and
the same every time. Each listing is written the way shops write them (title, price, a description that states the
specs), and the design must read every value from those words, as it does from a live listing."""
import json
import re
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "listings.json"
STOP = {"for", "with", "and", "the", "a", "of", "to", "in", "mm", "v", "kg", "board", "module"}


class Shelf:
    def __init__(self, path: Path = FIXTURES, name: str = "Test shelf", drop: tuple = (), extra: list = ()):
        self.name = name
        self.items = [x for x in json.loads(Path(path).read_text(encoding="utf-8"))["listings"]
                      if not any(d in x["title"].lower() for d in drop)] + list(extra)

    def search(self, query: str) -> list[dict]:
        words = [w for w in re.findall(r"[a-z0-9.]+", query.lower()) if w not in STOP and len(w) > 1]
        scored = []
        for i, x in enumerate(self.items):
            hay = (x["title"] + " " + " ".join(x.get("tags", []))).lower()
            n = sum(1 for w in words if w in hay)
            if n >= max(1, min(2, len(words))):
                scored.append((-n, i, x))
        out = []
        for _, i, x in sorted(scored)[:12]:
            out.append({"shop": x.get("shop", self.name), "url": f"https://shelf.test/{i}", "title": x["title"],
                        "price_usd": x["price"], "in_stock": True, "brand": x.get("brand", ""),
                        "fields": {"Description": x.get("description", "")}, "read_at": "2026-12-01T00:00:00Z",
                        "item_id": str(i)})
        return out
