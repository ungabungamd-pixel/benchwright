"""Read any hardware request into a GeneralSpec: what the thing is, and every requirement the request states.

Each stated requirement becomes a must-pass rule (`Need`) tied to the words it came from, so the traceability table
can show the request clause, the rule, what satisfies it and the measured value. A planner model reads the request
first when one is running (schema-locked); a value it gives counts only when the request has that number, and a
feature it adds counts only when the request has a word for it. The rules below decide wherever it is silent or
wrong, so the same request gives the same spec with or without a model.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

# what each requirement kind means: unit, the comparison, a label, and the words that tie a number to it
KINDS = {
    "budget_usd":   ("USD", "<=", "Total cost"),
    "load_kg":      ("kg", ">=", "Load it carries or holds"),
    "capacity_kg":  ("kg", ">=", "Weighing capacity"),
    "resolution_g": ("g", "<=", "Weighing resolution"),
    "accuracy_mm":  ("mm", "<=", "Accuracy"),
    "object_mm":    ("mm", ">=", "Largest object size"),
    "travel_mm":    ("mm", ">=", "Travel"),
    "runtime_h":    ("h", ">=", "Battery runtime"),
    "interval_s":   ("s", "<=", "Reading interval"),
    "range_m":      ("m", ">=", "Range"),
    "reach_mm":     ("mm", ">=", "Reach"),
    "speed_mps":    ("m/s", ">=", "Speed"),
    "ammo_mm":      ("mm", "==", "Ammunition size"),
    "max_mass_g":   ("g", "<=", "Mass"),
    "max_size_mm":  ("mm", "<=", "Largest dimension"),
    "per_day":      ("1/day", ">=", "Times per day"),
    "flow_l_min":   ("L/min", ">=", "Flow"),
    "temp_c":       ("degC", "==", "Temperature"),
}

# feature words: flag -> regex of request words that state it
FLAGS = {
    "wifi": r"\b(?:wi-?fi|wireless|internet|online|cloud|mqtt|home assistant)\b",
    "bluetooth": r"\b(?:bluetooth|ble)\b",
    "battery": r"\bbattery|batteries|cordless|portable|runs? for (?:a|\d)",
    "solar": r"\bsolar\b",
    "handheld": r"\bhand-?held|pocket|handheld\b",
    "outdoor": r"\boutdoors?|outside|weather-?proof|garden|yard|rain\b",
    "display": r"\b(?:display|screen|shows?|readout|lcd|oled)\b",
    "logging": r"\blogs?|logging|records?|history|data ?logger\b",
    "alert": r"\balerts?|notif(?:y|ies|ication)|warns?|alarm|beeps?|text(?:s)? me|messages? me|tells? me\b",
    "quiet": r"\bquiet|silent|silently\b",
    # mounted on a wall: "wall-mounted", "on the wall", "a wall hook"; not "close to the wall" or "hits a wall"
    "wall": r"\bwall[- ]?mount\w*|\b(?:on|onto) (?:the|a|my) wall\b|\b(?:mounts?|mounted|hangs?|hung|screws?|fixed|"
            r"attach\w*) (?:\w+ ){0,2}to (?:the|a|my) wall\b|\bwall (?:hooks?|hangers?|brackets?|shel(?:f|ves)|racks?|"
            r"holders?|lamps?|lights?|clocks?|displays?|panels?|planters?|units?)\b",
    "waterproof": r"\bwaterproof|submersible|underwater\b",
    "app": r"\bapp\b|smartphone|(?:from|with|on|via|over|using|by|through|when) (?:my|a|your|the|their) (?:smart)?phones?\b",
    "automatic": r"\bautomatic(?:ally)?|auto\b|by itself|scheduled?\b",
    "standalone": r"\bstandalone|stand-alone|without a (?:pc|computer)\b",
    "usb_c": r"\busb[- ]?c\b|\btype[- ]?c\b",
}

_UNIT = {
    "mm": ("mm", 1), "millimet": ("mm", 1), "cm": ("mm", 10), "centimet": ("mm", 10), "m": ("mm", 1000),
    "met": ("mm", 1000), "in": ("mm", 25.4), "inch": ("mm", 25.4), '"': ("mm", 25.4), "ft": ("mm", 304.8),
    "feet": ("mm", 304.8), "foot": ("mm", 304.8),
    "kg": ("kg", 1), "kilo": ("kg", 1), "g": ("g", 1), "gram": ("g", 1), "lb": ("kg", 0.45359237),
    "pound": ("kg", 0.45359237), "oz": ("g", 28.349523125),
    "s": ("s", 1), "sec": ("s", 1), "second": ("s", 1), "min": ("s", 60), "minute": ("s", 60), "h": ("s", 3600),
    "hr": ("s", 3600), "hour": ("s", 3600), "day": ("s", 86400), "week": ("s", 604800), "month": ("s", 2592000),
    "km/h": ("m/s", 1 / 3.6), "kph": ("m/s", 1 / 3.6), "mph": ("m/s", 0.44704), "m/s": ("m/s", 1),
    "l/min": ("L/min", 1), "lpm": ("L/min", 1), "degc": ("degC", 1), "°c": ("degC", 1),
}
_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIT_RX = (r"(km/h|kph|mph|m/s|l/min|lpm|°c|degc|millimet\w*|centimet\w*|met(?:er|re)s?|mm|cm|m|inch(?:es)?|in|\"|ft|feet|"
            r"foot|kilo\w*|kg|grams?|g|lbs?|pounds?|oz|seconds?|secs?|s|minutes?|mins?|hours?|hrs?|h|days?|weeks?|"
            r"months?)\b")
_WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
            "ten": 10, "twelve": 12, "twenty": 20, "thirty": 30, "few": 3}


@dataclass
class Need:
    id: str
    kind: str
    value: float | str
    unit: str
    op: str
    label: str
    text: str                 # the request words it came from
    source: str = "rules"     # rules | model | assumption

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class GeneralSpec:
    request: str
    title: str = "project"
    needs: list = field(default_factory=list)        # list[Need]
    flags: list = field(default_factory=list)        # feature words the request states
    budget_usd: float | None = None
    source: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    def need(self, kind: str) -> Need | None:
        return next((n for n in self.needs if n.kind == kind), None)

    def value(self, kind: str, default=None):
        n = self.need(kind)
        return n.value if n is not None else default

    def has(self, flag: str) -> bool:
        return flag in self.flags

    def to_dict(self) -> dict:
        d = asdict(self)
        d["needs"] = [n.to_dict() if isinstance(n, Need) else n for n in self.needs]
        return d


def _clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[,;]|\.(?!\d)|\band\b|\bthat\b|\bwhich\b|\bwith\b", text) if c.strip()]


def _unit(u: str) -> tuple[str, float] | None:
    u = u.lower().strip()
    if u in _UNIT:
        return _UNIT[u]
    for k in sorted(_UNIT, key=len, reverse=True):
        if len(k) > 2 and u.startswith(k):
            return _UNIT[k]
    if u.rstrip("s") in _UNIT:
        return _UNIT[u.rstrip("s")]
    return None


def title_of(text: str) -> str:
    t = text.strip().rstrip(".")
    t = re.sub(r"^(?:please\s+)?(?:i\s+(?:want|need|would like)(?:\s+to\s+(?:build|make))?|build(?:\s+me)?|make(?:\s+me)?|"
               r"design(?:\s+me)?|help me (?:build|make))\s+", "", t, flags=re.I)
    t = re.sub(r"^(?:a|an|the|my|some)\s+", "", t, flags=re.I)
    head = re.split(r"\s+(?:that|which|who|with|for|to|so|under|from|using|made|and|in|on|of|holding|holds)\b|[,;(]",
                    t, maxsplit=1, flags=re.I)[0]
    words = head.split()
    # drop leading sizes and adjectives that are numbers ("60 cm camera slider" keeps "camera slider")
    while len(words) > 2 and re.match(r"^\d+(?:\.\d+)?$", words[0]) and _unit(words[1]):
        words = words[2:]
    return " ".join(words[:5]) or "project"


def _quantities(text: str) -> list[tuple]:
    """Every number with a unit: (value in base unit, base unit, raw number, raw unit, clause, words after, words
    before). The words right after a number name what it is ("15 kg bike", "60 cm travel"); the words before it
    say what is done with it ("shoots ... 50 m")."""
    out = []
    for clause in _clauses(text):
        c = clause.lower()
        prev_end = 0
        for m in re.finditer(rf"{_NUM}\s*-?\s*{_UNIT_RX}", c):
            raw = float(m.group(1).replace(",", "."))
            u = _unit(m.group(2))
            if not u:
                continue
            after = " ".join(c[m.end():].split()[:3])
            before = c[prev_end:m.start()]
            prev_end = m.end()
            out.append((raw * u[1], u[0], raw, m.group(2), clause, after, before))
        for m in re.finditer(r"\b(a|an|one|two|three|four|five|six|seven|ten|twelve|twenty|thirty|few)\s+"
                             r"(seconds?|minutes?|hours?|days?|weeks?|months?)\b", c):
            if re.search(r"(?:hours?|hrs?|minutes?|mins?|times|\d\s*h)\s*$", c[:m.start()]):
                continue                             # "12 hours a day", "twice a day": a rate, not a duration
            u = _unit(m.group(2))
            out.append((_WORDNUM[m.group(1)] * u[1], u[0], _WORDNUM[m.group(1)], m.group(2), clause,
                        " ".join(c[m.end():].split()[:3]), c[:m.start()]))
    return out


def _budget(text: str) -> tuple[float, str] | None:
    t = text.lower()
    m = (re.search(r"(?:under|below|less than|at most|max(?:imum)?|budget(?: of)?|for|within|cheaper than|up to)\s*"
                   r"(?:about\s*)?\$\s*(\d[\d,]*(?:\.\d+)?)", t)
         or re.search(r"\$\s*(\d[\d,]*(?:\.\d+)?)", t)
         or re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(?:dollars?|usd|bucks)\b", t))
    if not m:
        return None
    return float(m.group(1).replace(",", "")), m.group(0)


def _kind_for(q: tuple, t: str, taken: set = frozenset()) -> str | None:
    """Which requirement a number is, from its unit and the words next to it: the words after it first ("15 kg
    bike"), then the words before it ("shoots ... 50 m"), then the whole clause. A kind an earlier number already
    took is skipped, and a mass with no other words is a load only at the clause level."""
    if q[1] == "s" and re.match(r"\s*(?:a|per|each|every) (?:day|night)\b|\s*daily\b", q[5].lower()):
        return None                                  # "12 hours a day" is a schedule (a light's photoperiod), not a runtime
    for i, c in enumerate((q[5], q[6], q[4])):
        for k in _kinds_in(q, t, c.lower(), last=i == 2):
            if k not in taken:
                return k
    return None


def _kinds_in(q: tuple, t: str, c: str, last: bool) -> list[str]:
    v, unit = q[0], q[1]
    out = []
    weigh = re.search(r"\bscale|weigh", t)
    if unit in ("kg", "g"):
        mass_g = v * (1000 if unit == "kg" else 1)
        if re.search(r"resolution|accura|precis|readab|increments?|to the|nearest|steps? of", c):
            out.append("resolution_g")
        if weigh and re.search(r"up to|capacity|max|weigh|holds?|\bscale\b", c) and mass_g >= 100:
            out.append("capacity_kg")
        if re.search(r"weighs? (?:less|under|no more)|lighter than|at most", c) and not re.search(
                r"hold|carr|lift|support|load", c):
            out.append("max_mass_g")
        if re.search(r"hold|carr|lift|support|load|bike|camera|payload|person|weight", c):
            out.append("load_kg")
        if last and not re.search(r"ball|ammo|shot|pellet|marble", c):
            out.append("capacity_kg" if weigh and mass_g >= 100 else "load_kg")
    elif unit == "mm":
        if re.search(r"ball|ammo|shot|pellet|marble|\bbbs?\b", c):
            out.append("ammo_mm")
        if re.search(r"accura|resolution|precis|detail|tolerance", c):
            out.append("accuracy_mm")
        if re.search(r"object|item|things?|parts?|figurine|scan", c) or (re.search(r"scan", t) and "up to" in c):
            out.append("object_mm")
        if re.search(r"travel|slide|rail|stroke|long|length|track", c):
            out.append("travel_mm")
        if re.search(r"\breach", c) and re.search(r"\barms?\b|lift|hold|grab|pick|carr|joint|grip", t):
            out.append("reach_mm")     # an arm's reach, not a throw
        if re.search(r"shoots?|range|throws?|launch|reach|away|distance|far", c):
            out.append("range_m")
        if re.search(r"fits? in|smaller than|at most|no bigger|max", c):
            out.append("max_size_mm")
    elif unit == "s":
        if re.search(r"every|each|interval|once an?|readings?", c):
            out.append("interval_s")
        if re.search(r"\bfor\b|lasts?|runtime|run time|on a (?:single )?charge|battery|runs?", c):
            out.append("runtime_h")
    elif unit == "m/s":
        out.append("speed_mps")
    elif unit == "L/min":
        out.append("flow_l_min")
    elif unit == "degC":
        out.append("temp_c")
    return out


def parse_rules(text: str) -> tuple[list[Need], list[str], float | None]:
    t = text.lower()
    needs: list[Need] = []
    seen = set()

    def add(kind, value, words, src="rules"):
        if kind in seen:
            return
        seen.add(kind)
        unit, op, label = KINDS[kind]
        needs.append(Need(f"REQ-{kind.split('_')[0].upper()}", kind, round(value, 6), unit, op, label, words, src))

    b = _budget(text)
    if b:
        add("budget_usd", b[0], b[1])
    for q in _quantities(text):
        k = _kind_for(q, t, seen)
        if not k:
            continue
        v, unit = q[0], q[1]
        conv = {"load_kg": (lambda: v if unit == "kg" else v / 1000), "capacity_kg": (lambda: v if unit == "kg" else v / 1000),
                "resolution_g": (lambda: v * 1000 if unit == "kg" else v),
                "max_mass_g": (lambda: v * 1000 if unit == "kg" else v),
                "runtime_h": (lambda: v / 3600), "interval_s": (lambda: v),
                "range_m": (lambda: v / 1000)}.get(k, lambda: v)
        add(k, conv(), q[4].strip())
    m = re.search(r"\b(once|twice|thrice|\d+ times)\s+(?:a|per|each)\s+day\b", t)
    if m:
        n = {"once": 1, "twice": 2, "thrice": 3}.get(m.group(1)) or float(m.group(1).split()[0])
        add("per_day", n, m.group(0))
    flags = sorted(f for f, rx in FLAGS.items() if re.search(rx, t))
    if "runtime_h" in seen and "battery" not in flags:
        flags.append("battery")
    return needs, sorted(flags), (b[0] if b else None)


SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["title", "requirements", "features"],
    "properties": {
        "title": {"type": "string", "maxLength": 60},
        # bounded lists: a small model that starts repeating a word ("display", "display", ...) stops at the bound
        # instead of running to the token cap
        "requirements": {"type": "array", "maxItems": 8, "items": {
            "type": "object", "additionalProperties": False, "required": ["kind", "value", "words"],
            "properties": {"kind": {"type": "string", "enum": sorted(KINDS)}, "value": {"type": "number"},
                           "words": {"type": "string"}}}},
        "features": {"type": "array", "maxItems": 6, "uniqueItems": True,
                     "items": {"type": "string", "enum": sorted(FLAGS)}}}}
SYSTEM = ("You read requests for DIY hardware projects. Answer only JSON. title: the thing to build, 1 to 4 words. "
          "requirements: each number the request states, as kind (pick the closest), value in the kind's unit "
          "(budget_usd in US dollars, load_kg and capacity_kg in kg, resolution_g in g, lengths in mm except range_m "
          "in m, runtime_h in hours, interval_s in seconds, speed_mps in m/s), and the exact words it came from. "
          "Leave out any number the request does not state. features: only features the request asks for.")


def build_spec(text: str, llm=None) -> tuple[GeneralSpec, list[str]]:
    needs, flags, budget = parse_rules(text)
    notes: list[str] = []
    src = {"title": "rules", "needs": "rules", "flags": "rules"}
    title = title_of(text)
    if llm is not None:
        m = llm.ask_json("general", SYSTEM, text, SCHEMA, name="general_requirements")
        if isinstance(m, dict):
            t = text.lower()
            mt = str(m.get("title") or "").strip().lower()
            if mt and mt in t and mt != title.lower():
                notes.append(f"the model calls it {mt!r}; the rules read {title!r}; kept {title!r} (same words)"
                             if title.lower() in mt else f"the model calls it {mt!r} (in the request); used it")
                if title.lower() not in mt:
                    title, src["title"] = mt, "model"
            elif mt == title.lower():
                src["title"] = "model (agrees with the rules)"
            have = {n.kind for n in needs}
            for r in m.get("requirements") or []:
                k, v, w = r.get("kind"), r.get("value"), str(r.get("words") or "")
                if k not in KINDS or not isinstance(v, (int, float)):
                    continue
                nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", w)]
                if not w or w.lower() not in t or not nums:
                    notes.append(f"the model gave {k} = {v:g} from words that are not in the request ({w!r}); dropped")
                    continue
                # the value must be in those words with a unit of the same kind (a length is not a runtime)
                unit = KINDS[k][0]
                if unit == "USD":
                    ok = bool(re.search(r"\$|dollar|usd|bucks", w.lower())) and float(v) in nums
                elif unit == "1/day":
                    ok = True
                else:
                    from .params import _in_request
                    ok = _in_request(float(v), {"m": "m", "L/min": "L/min"}.get(unit, unit), w, text)
                if not ok:
                    notes.append(f"the model gave {k} = {v:g} {unit}; {w!r} does not state that with a {unit} "
                                 "unit; dropped")
                    continue
                if k in have:
                    mine = next(n for n in needs if n.kind == k)
                    if abs(float(mine.value) - float(v)) > 1e-6 * max(1, abs(v)):
                        notes.append(f"the model read {k} = {v:g}; the rules read {mine.value:g} from the same request; "
                                     "kept the rules' unit-checked value")
                    else:
                        mine.source = "model (agrees with the rules)"
                    continue
                unit, op, label = KINDS[k]
                needs.append(Need(f"REQ-{k.split('_')[0].upper()}", k, float(v), unit, op, label, w, "model"))
                have.add(k)
                notes.append(f"the model found {k} = {v:g} in {w!r}, which the rules missed; used it")
            for f in dict.fromkeys(m.get("features") or []):
                if f in FLAGS and f not in flags:
                    if re.search(FLAGS[f], t):
                        flags.append(f)
                    else:
                        notes.append(f"the model added the feature {f!r}, which the request has no words for; dropped")
            if budget is None:
                b = next((n for n in needs if n.kind == "budget_usd"), None)
                budget = float(b.value) if b else None
    ids = {}
    for n in needs:                                   # unique ids in request order
        base = n.id
        ids[base] = ids.get(base, 0) + 1
        if ids[base] > 1:
            n.id = f"{base}-{ids[base]}"
    s = GeneralSpec(text, title=title, needs=needs, flags=sorted(set(flags)), budget_usd=budget, source=src)
    return s, notes
