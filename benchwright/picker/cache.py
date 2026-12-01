"""Where the picker's reads are kept.

- The run log (RUN_DIR/lookups.jsonl): every search and product page this run read, in order. A replay of the run
  (mode "replay") answers only from it, so a rerun gives the same design with no network.
- The shared cache (~/.cache/benchwright/listings): a page read in the last 24 hours is not read again by the next
  run, so one part is searched at most once a day per shop. Prices and stock older than that are read again.

The shared cache never stands in for a search a run did not do: a new design reads its own listings (or reuses one
read today) and records them in its own run log.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
from pathlib import Path

TTL_S = 24 * 3600


def shared_dir() -> Path:
    base = os.environ.get("BENCHWRIGHT_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "benchwright")
    p = Path(base) / "listings"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _key(shop: str, kind: str, key: str) -> str:
    return f"{shop}|{kind}|{key.strip().lower()}"


class Cache:
    """mode: 'live' (shared cache, then the network), 'replay' (the run log only), 'offline' (shared cache only)."""

    def __init__(self, run_dir: Path | None = None, mode: str = "live", replay_from: Path | None = None):
        self.mode = mode
        self.run_dir = Path(run_dir) if run_dir else None
        self.log: dict[str, object] = {}
        src = replay_from or (self.run_dir if mode == "replay" else None)
        self.replay: dict[str, object] = {}
        if src is not None:
            plain, packed = Path(src) / "lookups.jsonl", Path(src) / "lookups.jsonl.gz"
            text = (plain.read_text(encoding="utf-8") if plain.exists() else
                    gzip.decompress(packed.read_bytes()).decode("utf-8") if packed.exists() else "")
            for line in text.splitlines():
                if line.strip():
                    e = json.loads(line)
                    self.replay[e["k"]] = e["data"]
        if self.run_dir is not None and mode != "replay":
            self.run_dir.mkdir(parents=True, exist_ok=True)
            (self.run_dir / "lookups.jsonl").write_text("", encoding="utf-8")

    def get(self, shop: str, kind: str, key: str):
        k = _key(shop, kind, key)
        if self.mode == "replay":
            return self.replay.get(k)
        f = shared_dir() / (hashlib.sha1(k.encode()).hexdigest()[:20] + ".json")
        if f.exists():
            try:
                e = json.loads(f.read_text(encoding="utf-8"))
                if self.mode == "offline" or time.time() - e.get("t", 0) < TTL_S:
                    self._record(k, e["data"])
                    return e["data"]
            except (ValueError, KeyError):
                pass
        return None

    def put(self, shop: str, kind: str, key: str, data) -> None:
        k = _key(shop, kind, key)
        f = shared_dir() / (hashlib.sha1(k.encode()).hexdigest()[:20] + ".json")
        f.write_text(json.dumps({"k": k, "t": time.time(), "data": data}), encoding="utf-8")
        self._record(k, data)

    def _record(self, k: str, data) -> None:
        if self.run_dir is None or self.mode == "replay" or k in self.log:
            return
        self.log[k] = data
        with open(self.run_dir / "lookups.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"k": k, "data": data}) + "\n")

    @property
    def online(self) -> bool:
        return self.mode == "live"
