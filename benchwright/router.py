"""Build the Benchwright collection.router policy for a profile, and evaluate it locally.

Two policies per profile:
    rules  (default): deterministic, explainable rules. First match wins, fail-open to the general model.
           1. image input         -> vision model      (has_images)
           2. PCB / electronics   -> pcb model         (keywords + regex for footprints, impedance, IPC-2221 ...)
           3. code                -> coding model      (keywords + code fences / tracebacks)
           4. mechanical / CAD    -> mechanical model  (keywords: stress, deflection, bolt, press fit, ...)
           default                -> general model
    llm: Lemonade's LLM-as-router (routing.router): the general model reads each request and picks a candidate.

The local evaluator (route_locally) mirrors Lemonade's documented semantics for the deterministic conditions,
so swap mode (explicit /load and /unload, for Lemonade versions without the Router) routes the same way, and the
tests can check the policy without a server.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import Profile

PCB_KEYWORDS = [
    "pcb", "trace width", "trace current", "copper weight", "oz copper", "ipc-2221", "ipc-2152", "impedance",
    "microstrip", "stripline", " via ", " vias", "footprint", "kicad", "gerber", "netlist", "schematic",
    "decoupling", "ground plane", "creepage", "clearance on the board", "solder mask", "stackup", "differential pair",
]

def _ci(pattern: str) -> str:
    """Lemonade's regex condition is ECMAScript std::regex with no flags: case-sensitive, ^ = start of input.
    Spell letters as [aA] so the rules match whatever case the user typed."""
    out, in_class, esc = [], False, False
    for ch in pattern:
        if esc:
            out.append(ch)
            esc = False
        elif ch == "\\":
            out.append(ch)
            esc = True
        elif ch == "[":
            in_class = True
            out.append(ch)
        elif ch == "]":
            in_class = False
            out.append(ch)
        elif ch.isalpha() and not in_class:
            out.append(f"[{ch.lower()}{ch.upper()}]")
        else:
            out.append(ch)
    return "".join(out)


PCB_REGEX = _ci(r"\b(\d+(\.\d+)?\s?(oz|mil)\b|\b0402\b|\b0603\b|\b0805\b|ohms?\s(single[- ]ended|differential))")
CODE_KEYWORDS = [
    "def ", "function", "python", "script", "refactor", "unit test", "stack trace", "traceback", "compile",
    "typescript", "javascript", "c++", "rust ", "bug in", "regex", "api endpoint", "json schema", "cadquery",
    "openscad", "g-code", "gcode", "firmware", "arduino", "esp32",
]
CODE_REGEX = r"(```|Traceback \(most recent call last\)|(^|\n)\s*(import|from|def|class)\s)"
# Whole-word regex for the mechanical rule: plain substrings would send "download" (load), "workflow" (flow) or
# "decade" (cad) to the mechanical model.
MECH_TERMS = [
    "stress(es)?", "deflections?", "bolts?", "torque", "preload", "press[- ]fit", "interference", "bearings?",
    "shafts?", "beams?", "brackets?", "buckling", "fatigue", "safety factor", "tolerances?", "springs?", "gears?",
    "welds?", "inserts?", "boss(es)?", "wall thickness", "3d[- ]print(ed|ing)?", "fdm", "cnc", "sheet metal",
    "bend(ing)?", "loads?", "loaded", "modulus", "yield", "heat ?sinks?", "thermal", "pressure", "flow rate",
    "cad", "step file", "machined", "machining", "aluminium", "aluminum", "steel",
]
MECH_REGEX = _ci(r"\b(" + "|".join(MECH_TERMS) + r")\b")

ROLE_DESCRIPTIONS = {
    "coding": "writing, fixing or explaining code, including CadQuery scripts and firmware",
    "pcb": "PCB layout, traces, vias, impedance, footprints and electronics",
    "mechanical": "mechanical design, CAD, stress, fits, fasteners, materials, thermal and fluids",
    "general": "everything else",
}


def llm_router_prompt(profile: Profile) -> str:
    """The prompt for Lemonade's LLM router. Its labels are the candidate model names, so name them here."""
    lines = ["You route an engineering assistant's requests to one model. Answer with the model name only."]
    seen = set()
    for role in ("coding", "pcb", "mechanical", "general"):
        if role in profile.roles:
            m = profile.roles[role].model
            uses = [r for r in ("coding", "pcb", "mechanical", "general")
                    if r in profile.roles and profile.roles[r].model == m]
            if m in seen:
                continue
            seen.add(m)
            lines.append(f"- {m}: " + "; ".join(ROLE_DESCRIPTIONS[u] for u in uses))
    return "\n".join(lines)


def _candidates(profile: Profile) -> list[str]:
    seen: list[str] = []
    for role in ("general", "mechanical", "coding", "pcb", "vision"):
        if role in profile.roles and profile.roles[role].model not in seen:
            seen.append(profile.roles[role].model)
    return seen


def build_policy(profile: Profile, mode: str = "rules") -> dict:
    cands = _candidates(profile)
    m = profile.model_for
    policy: dict = {
        "version": "1",
        "model_name": profile.router_name if mode == "rules" else profile.router_name + "-LLM",
        "recipe": "collection.router",
        "components": cands,
        "routing": {"candidates": cands, "default_model": m("general")},
    }
    if mode == "rules":
        rules = []
        if "vision" in profile.roles:
            rules.append({"id": "image-to-vision", "match": {"has_images": True}, "route_to": m("vision"),
                          "outputs": {"role": "vision"}})
        if "pcb" in profile.roles:
            rules.append({"id": "pcb-to-pcb", "match": {"any": [{"keywords_any": PCB_KEYWORDS},
                                                                 {"regex": PCB_REGEX}]},
                          "route_to": m("pcb"), "outputs": {"role": "pcb"}})
        if "coding" in profile.roles:
            rules.append({"id": "code-to-coding", "match": {"any": [{"keywords_any": CODE_KEYWORDS},
                                                                     {"regex": CODE_REGEX}]},
                          "route_to": m("coding"), "outputs": {"role": "coding"}})
        if "mechanical" in profile.roles:
            rules.append({"id": "mech-to-mechanical", "match": {"regex": MECH_REGEX},
                          "route_to": m("mechanical"), "outputs": {"role": "mechanical"}})
        policy["routing"]["rules"] = rules
    elif mode == "llm":
        policy["routing"]["router"] = {"type": "llm", "model": m("general"), "prompt": llm_router_prompt(profile)}
    else:
        raise ValueError("mode must be 'rules' or 'llm'")
    return policy


def write_policies(profile: Profile, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for mode in ("rules", "llm"):
        p = out_dir / f"{profile.name}{'' if mode == 'rules' else '.llm'}.json"
        p.write_text(json.dumps(build_policy(profile, mode), indent=2) + "\n", encoding="utf-8")
        paths.append(p)
    return paths


# ---- local evaluation (deterministic conditions only) ---------------------------------------------------------
def _eval(match: dict, text: str, has_images: bool, has_tools: bool) -> bool:
    results = []
    for key, val in match.items():
        if key == "any":
            results.append(any(_eval(c, text, has_images, has_tools) for c in val))
        elif key == "all":
            results.append(all(_eval(c, text, has_images, has_tools) for c in val))
        elif key == "not":
            results.append(not _eval(val, text, has_images, has_tools))
        elif key == "keywords_any":
            low = text.lower()
            results.append(any(k.lower() in low for k in val))
        elif key == "keywords_all":
            low = text.lower()
            results.append(all(k.lower() in low for k in val))
        elif key == "regex":
            results.append(re.search(val, text) is not None)   # no flags, like Lemonade's std::regex
        elif key == "min_chars":
            results.append(len(text.encode()) >= val)
        elif key == "max_chars":
            results.append(len(text.encode()) <= val)
        elif key == "has_images":
            results.append(bool(has_images) == bool(val))
        elif key == "has_tools":
            results.append(bool(has_tools) == bool(val))
        else:
            raise ValueError(f"route_locally cannot evaluate condition {key!r} (model-backed); use the server")
    return all(results)


def route_locally(policy: dict, prompt: str, has_images: bool = False, has_tools: bool = False) -> dict:
    """Same decision shape as Lemonade's /routing/validate: {route_to, matched_rule, default_used, outputs}."""
    routing = policy["routing"]
    for rule in routing.get("rules", []):
        if _eval(rule["match"], prompt, has_images, has_tools):
            return {"route_to": rule["route_to"], "matched_rule": rule["id"], "default_used": False,
                    "outputs": rule.get("outputs", {})}
    return {"route_to": routing["default_model"], "matched_rule": "default", "default_used": True,
            "outputs": {"role": "general"}}


def reject_catastrophic_regex(pattern: str) -> None:
    """Python port of Lemonade's policy-load check (routing_policy.cpp): no unbounded quantifier on a group that
    itself holds one, e.g. (a+)+. Lets the tests catch a pattern Lemonade would refuse."""
    stack: list[bool] = []
    prev_closed = closed_unbounded = False
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            i += 2
            prev_closed = False
            continue
        if c == "[":
            i += 1
            if i < len(pattern) and pattern[i] == "^":
                i += 1
            if i < len(pattern) and pattern[i] == "]":
                i += 1
            while i < len(pattern) and pattern[i] != "]":
                i += 2 if pattern[i] == "\\" else 1
            prev_closed = False
            i += 1
            continue
        if c == "(":
            stack.append(False)
            prev_closed = False
            i += 1
            continue
        if c == ")":
            closed_unbounded = bool(stack) and stack[-1]
            if stack:
                stack.pop()
            if closed_unbounded and stack:
                stack[-1] = True
            prev_closed = True
            i += 1
            continue
        unbounded = c in "*+"
        if c == "{":
            j = pattern.find("}", i)
            inner = pattern[i + 1:j]
            unbounded = "," in inner and inner.endswith(",")
            i = j
        if unbounded:
            if prev_closed and closed_unbounded:
                raise ValueError("regex has a nested unbounded quantifier; Lemonade will reject it")
            if stack:
                stack[-1] = True
        prev_closed = False
        i += 1


def role_for(policy: dict, prompt: str, has_images: bool = False) -> str:
    return route_locally(policy, prompt, has_images).get("outputs", {}).get("role", "general")


def last_user_text(messages: list[dict]) -> tuple[str, bool]:
    """The routing input Lemonade uses (last user message) and whether any image part is present."""
    has_images = False
    text = ""
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, list):
            for part in content:
                if part.get("type") == "image_url":
                    has_images = True
    for msg in reversed(messages):
        if msg.get("role") == "user":
            c = msg.get("content")
            if isinstance(c, str):
                text = c
            elif isinstance(c, list):
                text = " ".join(p.get("text", "") for p in c if p.get("type") == "text")
            break
    return text, has_images
