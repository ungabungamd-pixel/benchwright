"""What a build needs before it can be used (rules/needs.json): parts bought live like any other (a USB cable that
fits the board's socket, pin headers for a board sold without them) and the tools for the bench (a printer for the
printed parts, a soldering iron for the headers). Each is keyed on what a part is, never on a project."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import live as LV
from . import stock as K

RULES = Path(__file__).resolve().parents[2] / "rules" / "needs.json"
PORTS = ("usb-c", "micro-usb", "mini-usb")


@lru_cache(maxsize=1)
def rules() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _matches(when: dict, line: dict) -> bool:
    if "role" in when and not re.search(when["role"], line.get("role", "")):
        return False
    if "title" in when and not re.search(when["title"], line.get("name", ""), re.I):
        return False
    return True


def _port(line: dict, key: str) -> str | None:
    rec = line.get("record") or {}
    words = str(K.spec(rec, key) or "") + " " + str(K.spec(rec, "connector") or "")
    return next((p for p in PORTS if p in words.lower()), None)


def buy(ctx, subs: list[dict]) -> None:
    """Buy what the bought parts need to be used; one of each (one USB-C cable serves every USB-C socket)."""
    from ...picker import Req
    have = {(p["role"], p.get("need_key")) for s in subs for p in s["parts"]}
    for rule in rules()["buy"]:
        for s in list(subs):
            for line in list(s["parts"]):
                if not (line.get("record") or {}).get("pick", {}).get("listing") or not _matches(rule["when"], line):
                    continue
                port = _port(line, rule["port_from"]) if rule.get("port_from") else None
                if rule.get("port_from") and port is None:
                    continue                          # the listing does not state its socket: nothing to match
                key = port or rule["id"]
                if (rule["role"], key) in have:
                    continue
                have.add((rule["role"], key))
                fill = lambda x: x.replace("{port}", port or "")
                r = rule["req"]
                req = Req(r["key"], r["op"], [fill(v) for v in r["value"]], "", fill(r["why"]), "rules/needs.json")
                ln = LV.need(ctx, s, rule["role"], fill(rule["query"]), [req], why=fill(rule["why"]),
                             to_run=rule.get("to_run", False))
                ln["need_key"] = key


def tools(design, subs: list[dict]) -> list[dict]:
    """The tools the build asks for on the bench, each once."""
    lines = [p for s in subs for p in s["parts"]]
    out, seen = [], set()
    for t in rules()["tools"]:
        w = t["when"]
        hit = ((w.get("printed") and any(b.kind == "print" for b in design.bom)) or
               ("role" in w and any(re.search(w["role"], p.get("role", "")) for p in lines)) or
               ("kind" in w and any(b.kind == w["kind"] for b in design.bom)) or
               ("ref" in w and any(b.ref == w["ref"] for b in design.bom)))
        if hit and t["item"] not in seen:
            seen.add(t["item"])
            out.append({"item": t["item"], "why": t["why"]})
    return out
