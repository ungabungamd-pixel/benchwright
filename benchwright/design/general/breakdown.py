"""Stages 1 and 2: the project's sub-assemblies, then each sub-assembly's parts and what each part does.

The rules build a breakdown from the block trigger words in the request and what those functions imply
(rules/functions.json; anything with a motor or a sensor needs a controller, power and a box). A planner model
proposes its own breakdown from the block vocabulary; each sub-assembly it names is kept when the request's words,
the archetype or a source online back it, and each required one it leaves out is added back with a note. Both lists
are checked against sources online (sources.py).
"""
from __future__ import annotations

import re

from . import blocks as BK
from . import sources as SRC

BREAKDOWN_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["subassemblies"],
    "properties": {"subassemblies": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
        "type": "object", "additionalProperties": False, "required": ["name", "block", "purpose"],
        "properties": {"name": {"type": "string"}, "block": {"type": "string", "enum": sorted(BK.BLOCKS)},
                       "purpose": {"type": "string"}}}}}}
BREAKDOWN_SYSTEM = (
    "You are the planner for a DIY hardware build. Break the project into its sub-assemblies. Answer only JSON. "
    "For each sub-assembly give a short name, the block type that fits it best, and its purpose in one sentence. "
    "Block types: " + "; ".join(f"{k}: {v['does']}" for k, v in BK.BLOCKS.items()) + ". Use the fewest "
    "sub-assemblies that make a working build. Do not add features the request does not need.")
PARTS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["subassemblies"],
    "properties": {"subassemblies": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["name", "parts"],
        "properties": {"name": {"type": "string"}, "parts": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["part", "function"],
            "properties": {"part": {"type": "string"}, "function": {"type": "string"}}}}}}}}}
PARTS_SYSTEM = ("You list the parts of each sub-assembly of a DIY hardware build and what each part does. Answer only "
                "JSON. Name generic parts (\"stepper motor\", \"load cell\"), not brands, and no numbers.")


def _item(name, block, purpose, origin, required=False, shape=None, params=None) -> dict:
    return {"name": name, "block": block, "purpose": purpose, "origin": origin, "required": required,
            "shape": shape, "params": dict(params or {})}


def _implications() -> dict:
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / "rules" / "functions.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _measures_temperature(items: list[dict], text: str) -> bool:
    sens = [i for i in items if i["block"] == "sensing"]
    named = any("temperature" in (i.get("params") or {}).get("measures", []) for i in sens)
    return named or bool(re.search(r"\btemperature|thermo|weather\b", text))


def apply_implications(spec, items: list[dict]) -> list[dict]:
    """What the build's functions imply (rules/functions.json), applied until nothing changes: blocks to add, the
    shape a structure takes and settings a block needs. Every addition says which rule and why."""
    text = spec.request.lower()
    rules = _implications()["implies"]
    for _ in range(4):
        changed = False
        have = {i["block"] for i in items}
        for r in rules:
            if not all(b in have for b in r.get("when", [])):
                continue
            if r.get("words") and not re.search(r["words"], text):
                continue
            if r.get("unless_words") and re.search(r["unless_words"], text):
                continue                       # words that make it another thing (a soap dispenser pumps)
            if any(not spec.has(f) for f in r.get("flags", [])) or any(spec.has(f) for f in r.get("flags_absent", [])):
                continue
            if r.get("measures") == ["temperature"] and not _measures_temperature(items, text):
                continue
            add, shape, params = r.get("add"), r.get("shape"), r.get("params")
            if add and add != "structure" and add not in have:
                items.append(_item(BK.BLOCKS[add]["title"], add, BK.BLOCKS[add]["does"], "rules: " + r["why"],
                                   r.get("required", True), params=params if not r.get("params_on") else None))
                have.add(add)
                changed = True
            if shape:
                st = next((i for i in items if i["block"] == "structure"), None)
                if st is None and (add == "structure" or "structure" in r.get("when", [])):
                    items.append(_item(BK.BLOCKS["structure"]["title"], "structure", BK.BLOCKS["structure"]["does"],
                                       "rules: " + r["why"], True, shape))
                    have.add("structure")
                    changed = True
                elif st is not None and st.get("shape") in (None, "generic"):
                    st["shape"] = shape
                    st["origin"] += "; shape: " + r["why"]
                    changed = True
            if params:
                target = r.get("params_on") or (r["when"][0] if r.get("when") and not add else add)
                it = next((i for i in items if i["block"] == target), None)
                if it is not None:
                    for k, v in params.items():
                        if k not in it["params"]:
                            it["params"][k] = v
                            changed = True
                        elif isinstance(v, list) and isinstance(it["params"][k], list) and \
                                any(x not in it["params"][k] for x in v):
                            # a list (what a sensor measures): the rule's entries join the ones already named
                            it["params"][k] = it["params"][k] + [x for x in v if x not in it["params"][k]]
                            changed = True
        if not changed:
            break
    return items


# things people own that a build holds: "a camera mount", "a stand for my phone"
OWNED = r"cameras?|gopros?|dslrs?|phones?|smartphones?|tablets?|ipads?|laptops?|speakers?|monitors?"


def payload(spec) -> tuple[str, set]:
    """A thing the request says the build carries, with its mass ("carries a 300 g camera"), is the payload: the
    buyer's own object, not a part to design. Returns the request text with the payload's noun taken out (what the
    word triggers read) and the blocks that only that noun called for, which no one (rules or model) adds."""
    text = spec.request.lower()
    trig_text = text
    for n in spec.needs:
        if n.kind == "load_kg":
            m = re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|grams?|lbs?|pounds?|oz)\b\s+(?:of\s+)?(?:a |an |the )?([a-z-]+)",
                          n.text.lower())
            if m and m.group(1) not in ("bike", "load", "payload", "weight", "max", "maximum"):
                trig_text = re.sub(r"\b" + re.escape(m.group(1)) + r"s?\b", " ", trig_text)
    holds = r"(?:mounts?|holders?|stands?|rigs?|gimbals?|brackets?|sliders?|dolly|docks?|cradles?|tripods?)"
    for m in re.finditer(r"\b(" + OWNED + r")\s+" + holds + r"\b|\b" + holds + r"\s+for\s+(?:my|a|an|the|your)\s+"
                         r"(?:[\w-]+\s+){0,3}?(" + OWNED + r")\b", text):
        trig_text = re.sub(r"\b" + re.escape(m.group(1) or m.group(2)) + r"\b", " ", trig_text)
    only = set(BK.triggered(text, spec.title)) - set(BK.triggered(trig_text, spec.title))
    return trig_text, only


def rule_breakdown(spec, archetype=None) -> list[dict]:
    """The sub-assemblies the request's words call for, then what those functions imply (rules/functions.json),
    then a controller, power and a box for anything electronic. The same for every project."""
    text = spec.request.lower()
    items: list[dict] = []
    have: set = set()
    trig_text, _ = payload(spec)
    for b in BK.triggered(trig_text, spec.title):
        if b in have:
            continue
        if b == "structure" and BK.needs_electronics(list(have) + BK.triggered(trig_text, spec.title)) and not re.search(
                r"\b(stand|lamp|arm|frame|chassis|tower|hopper|feeder|rack|hook|bracket|tripod)\b", text):
            continue                                   # an electronics project's structure is its enclosure
        items.append(_item(BK.BLOCKS[b]["title"], b, BK.BLOCKS[b]["does"], "rules: request words", True))
        have.add(b)
    flag_blocks = {"display": "display", "alert": "alert"}
    for f, b in flag_blocks.items():
        if spec.has(f) and b not in have and not (b == "alert" and spec.has("wifi")):
            items.append(_item(BK.BLOCKS[b]["title"], b, BK.BLOCKS[b]["does"], f"rules: the request asks for {f}", True))
            have.add(b)
    if spec.has("logging") and not spec.has("wifi") and "storage" not in have:
        items.append(_item("data storage", "storage", BK.BLOCKS["storage"]["does"],
                           "rules: logging asked for with no network", True))
        have.add("storage")
    if spec.need("per_day") and "timekeeping" not in have:
        items.append(_item("clock", "timekeeping", BK.BLOCKS["timekeeping"]["does"],
                           "rules: it runs at set times of day", True))
        have.add("timekeeping")
    items = apply_implications(spec, items)
    have = {i["block"] for i in items}
    if "lift" in have:                                 # general rules for anything that lifts itself
        if "radio_link" not in have:
            items.append(_item(BK.BLOCKS["radio_link"]["title"], "radio_link", BK.BLOCKS["radio_link"]["does"],
                               "rules: anything that flies needs a manual control link (ArduPilot: an RC transmitter "
                               "is required for safe flight)", True))
            have.add("radio_link")
        # its frame is the lift's bought frame and its electronics sit on the frame's stack: no printed structure
        # or enclosure unless the request asks for one by name
        items = [i for i in items if i["block"] not in ("structure", "enclosure") or i["origin"] != "rules: request words"]
        have = {i["block"] for i in items}
    if BK.needs_electronics(list(have)):
        for b, why in (("controller", "something reads the sensors and drives the motors"),
                       ("power", "the electronics need a supply"), ("enclosure", "the electronics need a box")):
            if b == "enclosure" and "lift" in have:
                continue
            if b not in have:
                items.append(_item(BK.BLOCKS[b]["title"], b, BK.BLOCKS[b]["does"], f"rules: {why}", True))
                have.add(b)
    if not items:
        items.append(_item("frame", "structure", BK.BLOCKS["structure"]["does"], "rules: every build has a structure",
                           True, "generic"))
    for it in items:
        if it["block"] == "structure" and not it.get("shape"):
            it["shape"] = _shape_from_words(text)
    return items


def _shape_from_words(t: str) -> str:
    """A structure the request describes by its form (a hook, a stand, a tower)."""
    for rx, shape in _implications()["shape_words"]:
        if re.search(rx, t):
            return shape
    return "generic"


def _same(a: dict, b: dict) -> bool:
    if a["block"] != b["block"]:
        return False
    if a["block"] in ("structure", "sensing"):
        wa, wb = set(re.findall(r"[a-z]{4,}", a["name"].lower())), set(re.findall(r"[a-z]{4,}", b["name"].lower()))
        return bool(wa & wb) or True
    return True


def breakdown(spec, llm, ledger, online: bool = True) -> dict:
    archetype = None
    rules = rule_breakdown(spec)
    notes: list[str] = []
    final = [dict(r) for r in rules]
    model_items = None
    if llm is not None:
        ctx = (f"Project: {spec.request}\nStated requirements: "
               + ("; ".join(f"{n.label} {n.op} {n.value:g} {n.unit}" if isinstance(n.value, (int, float)) else n.label
                            for n in spec.needs) or "none") + "\nFeatures asked for: " + (", ".join(spec.flags) or "none"))
        m = llm.ask_json("general", BREAKDOWN_SYSTEM, ctx, BREAKDOWN_SCHEMA, name="breakdown")
        if isinstance(m, dict) and isinstance(m.get("subassemblies"), list):
            model_items = [x for x in m["subassemblies"] if isinstance(x, dict) and x.get("block") in BK.BLOCKS]
    validation = None
    if model_items is not None:
        trig = {i["block"] for i in rules if i["origin"] == "rules: request words"}
        arch_blocks = {r["block"] for r in rules if str(r.get("origin", "")).startswith("rules:")}
        cand = [_item(str(x.get("name") or x["block"])[:60], x["block"], str(x.get("purpose") or "")[:200], "model")
                for x in model_items]
        for c in cand:                   # the name says what it is: "gps_module" is navigation, not a sensor
            named = BK.block_named(c["name"])
            if named and named != c["block"]:
                notes.append(f"the model named {c['name']!r} as {c['block']}; its name is {named} "
                             f"({BK.BLOCKS[named]['title']}), so it is sized as that")
                c["block"] = named
        validation = SRC.validate(spec.title, cand, archetype, online)
        kept, matched = [], set()
        _, carried = payload(spec)
        for c in cand:
            if c["block"] in carried and c["block"] not in {r["block"] for r in final}:
                notes.append(f"the model named {c['name']!r} ({c['block']}); the request says the build carries one "
                             "(the payload), so it is not a part to buy; left out")
                continue
            if c["block"] in ("structure", "enclosure") and any(r["block"] == "lift" for r in final) and \
                    c["block"] not in trig:
                notes.append(f"the model named {c['name']!r} ({c['block']}); a build that flies sits on its bought "
                             "frame with its electronics on the frame's stack, and the request does not ask for one; "
                             "left out")
                continue
            words = re.sub(r"[_\-]+", " ", c["name"]).lower()
            part_of = next((r for r in final if any(re.search(rf"\b{re.escape(role)}s?\b", words)
                                                    for role, _ in BK.BLOCKS[r["block"]].get("parts", []))
                            or (BK.BLOCKS[r["block"]].get("covers") and
                                re.search(BK.BLOCKS[r["block"]]["covers"], words))), None)
            if part_of is not None and c["block"] != part_of["block"]:
                notes.append(f"the model named {c['name']!r} ({c['block']}); it is a part of {part_of['name']!r} "
                             f"({part_of['block']}), bought there; left out")
                continue
            by = next((r for r in final if c["block"] in BK.BLOCKS[r["block"]].get("replaces", [])), None)
            if by is not None:
                notes.append(f"the model named {c['name']!r} ({c['block']}); {by['name']!r} ({by['block']}) does that "
                             "job; left out")
                continue
            if c["block"] == "storage" and spec.has("wifi") and "storage" not in {r["block"] for r in final} and \
                    not re.search(r"\bsd\b|micro ?sd|memory card|\bcard\b|offline|without (?:wi-?fi|internet)",
                                  spec.request.lower()):
                notes.append(f"the model named {c['name']!r} (storage); the readings go over Wi-Fi and the request "
                             "names no card; left out")
                continue
            if c["block"] == "imaging" and any(r["block"] == "fpv_video" for r in final) and \
                    not re.search(r"\bphoto|picture|image|scan|photogrammetry", spec.request.lower()):
                notes.append(f"the model named {c['name']!r} (imaging); the FPV camera is the build's camera and the "
                             "request asks for no photos; left out")
                continue
            twin = next((i for i, r in enumerate(final) if i not in matched and _same(r, c)), None)
            if twin is not None:
                matched.add(twin)
                final[twin]["origin"] = final[twin]["origin"] + "; model agrees"
                final[twin]["model_name"] = c["name"]
                continue
            v = validation["items"].get(c["name"], {})
            why = ("the request's words call for it" if c["block"] in trig else
                   "a rule implies it" if c["block"] in arch_blocks else
                   "a source names it" if v.get("status") == "named in source" else None)
            extra_ok = c["block"] not in ("structure",) or not any(r["block"] == "enclosure" for r in final)
            if why and extra_ok and c["block"] not in {r["block"] for r in final} | {k["block"] for k in kept}:
                c["origin"] = f"model ({why})"
                if c["block"] == "structure":
                    c["shape"] = _shape_from_words(spec.request.lower())
                kept.append(c)
            else:
                notes.append(f"the model named {c['name']!r} ({c['block']}); "
                             + ("it repeats a sub-assembly already there" if why else
                                "nothing in the request, the rules or the sources read backs it")
                             + "; left out")
        for i, r in enumerate(final):
            if i not in matched:
                notes.append(f"the model left out {r['name']!r} ({r['block']}); kept from the {r['origin']}"
                             + ("" if r.get("required") else " notes"))
        final += kept
        if BK.needs_electronics([r["block"] for r in final]):     # what the model added needs a controller too
            have = {r["block"] for r in final}
            for b, why in (("controller", "the model's electronics need a controller"),
                           ("power", "the electronics need a supply"), ("enclosure", "the electronics need a box")):
                if b == "enclosure" and "lift" in have:
                    continue
                if b not in have:
                    final.append(_item(BK.BLOCKS[b]["title"], b, BK.BLOCKS[b]["does"], f"rules: {why}", True))
    check = SRC.validate(spec.title, final, archetype, online)
    for it in final:
        it["validation"] = check["items"].get(it["name"], {"status": "not checked (offline)"})
    ledger.emit("breakdown", archetype=(archetype or {}).get("id"), items=[{k: it[k] for k in ("name", "block", "origin")}
                                                                       | {"source": it["validation"]["status"]}
                                                                       for it in final],
                sources=check["sources"], checked=check["checked"], mode=check["mode"])
    for n in notes:
        ledger.emit("note", msg=n)
    return {"archetype": archetype, "items": final, "sources": check["sources"], "checked": check["checked"],
            "mode": check["mode"], "notes": notes, "model_items": model_items}


def parts_and_functions(spec, bd: dict, llm, ledger, online: bool = True) -> dict:
    """Each sub-assembly's part roles and their functions (from the block), compared with the model's list and
    checked against the sources."""
    table = []
    for it in bd["items"]:
        for role, fn in BK.BLOCKS[it["block"]]["parts"]:
            table.append({"subassembly": it["name"], "block": it["block"], "part": role, "function": fn})
    model = None
    notes = []
    if llm is not None:
        ctx = "Project: " + spec.request + "\nSub-assemblies: " + "; ".join(f"{i['name']} ({i['purpose']})"
                                                                            for i in bd["items"])
        m = llm.ask_json("general", PARTS_SYSTEM, ctx, PARTS_SCHEMA, name="parts_functions")
        if isinstance(m, dict) and isinstance(m.get("subassemblies"), list):
            model = m["subassemblies"]
            by = {str(s.get("name", "")).lower(): s.get("parts") or [] for s in model if isinstance(s, dict)}
            for it in bd["items"]:
                mp = by.get(it["name"].lower()) or by.get(str(it.get("model_name", "")).lower())
                if mp is None:
                    continue
                words = " ".join(str(p.get("part", "")) for p in mp if isinstance(p, dict)).lower()
                for row in table:
                    if row["subassembly"] == it["name"]:
                        key = [w for w in re.findall(r"[a-z]{4,}", row["part"]) if w not in ("printed", "bought")]
                        row["model"] = "named by the model" if any(w in words for w in key) else "not in the model's list"
                extra = [p.get("part") for p in mp if isinstance(p, dict) and not any(
                    w in str(p.get("part", "")).lower() for r in table if r["subassembly"] == it["name"]
                    for w in re.findall(r"[a-z]{4,}", r["part"]))]
                if extra:
                    notes.append(f"{it['name']}: the model also listed {', '.join(map(str, extra[:4]))}; "
                                 "selection fills the block's own roles")
    v = SRC.validate(spec.title + " parts", [{"name": r["part"], "block": r["block"]} for r in table],
                     bd.get("archetype"), online)
    for r in table:
        r["validation"] = v["items"].get(r["part"], {}).get("status", "not checked (offline)")
    ledger.emit("parts_functions", rows=[{k: r.get(k) for k in ("subassembly", "part", "function", "validation", "model")}
                                         for r in table])
    for n in notes:
        ledger.emit("note", msg=n)
    return {"rows": table, "notes": notes, "model": model}


ARGS_SYSTEM = ("You translate a hardware request into a call to a sizing tool. Answer only JSON: a list of arguments, "
               "each with name, value (a number in the argument's unit, or a list of words for a list argument), "
               "source and words. source is 'request' only when the request itself states that number, and words "
               "then quotes the request's words that state it; otherwise source is 'estimate' and words says in a "
               "few words why that value suits this project. Leave out any argument you have no basis for.")


def plan_args(spec, items: list[dict], llm, ledger) -> None:
    """The planner's only numeric job: fill each sub-assembly's tool arguments (params.PARAMS). Every value passes
    params.gate (name, bounds, unit-checked request words) before a tool sees it."""
    from . import params as PR
    if llm is None:
        return
    for it in items:
        sch = PR.schema(it["block"])
        if sch is None:
            continue
        user = (f"Request: {spec.request}\nSub-assembly: {it['name']} ({it['purpose']})\n"
                f"Tool: size_{it['block']}. Arguments: {PR.describe(it['block'])}")
        m = llm.ask_json("general", ARGS_SYSTEM, user, sch, name=f"args_{it['block']}")
        if not isinstance(m, dict):
            continue
        args, notes = PR.gate(it["block"], m.get("args") or [], spec.request)
        it["args"] = args
        for n in notes:
            ledger.emit("note", msg=n)
        ledger.emit("tool_call", tool=f"size_{it['block']}", subassembly=it["name"],
                    args={k: {"value": v["value"], "source": v["source"]} for k, v in args.items()})
