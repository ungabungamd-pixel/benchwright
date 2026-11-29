"""Is this message a request to design something physical? Decides whether the MCP entry tool builds anything.

Deterministic: a message is a design request when it names a physical thing to make (a drone, an RC car, an
archetype such as a slingshot or a 3D scanner, or any block's trigger words: a motor, a sensor, a frame, a stand ...)
AND asks for one (a build verb such as build, make, design, I want, I need, or the bare noun phrase "a slingshot").
Questions about the world ("what is a slingshot?", "how do drones fly?") and plain chat are not. When it is not a
design request the entry tool returns at once and nothing is built.

The on/off switch lives here too: `benchwright bench off` writes {"enabled": false} to ~/.benchwright/settings.json
(or BENCHWRIGHT_SETTINGS), and the MCP server then shows no tools at all until `benchwright bench on`.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

ASK = r"^\s*(?:please\s+)?(?:can you\s+|could you\s+|would you\s+)?(?:build|make|design|create|draw up|spec(?: out)?|" \
      r"come up with|help me (?:build|make|design))\b|\b(?:i want|i need|i'd like|we need|we want|build me|make me|" \
      r"design me|design an?|build an?|make an?)\b"
QUESTION = r"^\s*(?:what|why|how|when|where|who|which|is|are|does|do|did|can|could|should|explain|tell me)\b"
THING = (r"\b(?:drone|quad\w*|rc car|rover|robot|slingshot|scanner|feeder|scale|station|slider|hook|bracket|shelf|"
         r"lamp|alarm|doorbell|fan|heater|warmer|waterer|watering|pump|stand|mount|holder|enclosure|box|device|gadget|"
         r"turntable|launcher|clock|monitor|logger|sensor|tracker|dispenser|machine|rig|jig|fixture|tool)\b")


def is_design_request(text: str) -> tuple[bool, str]:
    t = (text or "").strip().lower()
    if not t:
        return False, "empty message"
    thing = re.search(THING, t)
    if not thing:
        from .design.general import blocks as BK
        if BK.match_archetype(t) or BK.triggered(t):
            thing = True
    if not thing:
        return False, "names nothing physical to make"
    asks = re.search(ASK, t) or re.match(r"^\s*(?:an?|one)\s+\w", t)
    if re.search(QUESTION, t) and not re.search(r"\b(?:can|could|would) you (?:build|make|design|create)\b", t):
        return False, "a question, not a request to build"
    if not asks:
        return False, "names a thing but does not ask for one to be made"
    return True, "asks for a physical thing to be designed"


def _settings_path() -> Path:
    return Path(os.environ.get("BENCHWRIGHT_SETTINGS", Path.home() / ".benchwright" / "settings.json"))


def enabled() -> bool:
    if os.environ.get("BENCHWRIGHT_MCP", "").lower() in ("off", "0", "false"):
        return False
    p = _settings_path()
    try:
        return bool(json.loads(p.read_text(encoding="utf-8")).get("enabled", True))
    except (OSError, ValueError):
        return True


def set_enabled(on: bool) -> Path:
    p = _settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    d = {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    d["enabled"] = bool(on)
    p.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return p
