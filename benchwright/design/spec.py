"""Stage 1, requirements: turn one sentence into a DesignSpec.

The model (general role) fills a JSON schema. The rule parser reads the same sentence independently. Then every
number the model gave is checked against the sentence: a payload, flight time, budget or size that does not appear
in the request is dropped back to the rule value or the default, so a small model cannot invent a requirement.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .llm import DesignLLM

USES = ("camera", "racing", "freestyle", "long_range", "delivery", "mapping", "pickup", "general")


@dataclass
class DesignSpec:
    request: str
    kind: str = "multirotor"
    rotors: int = 4
    use: str = "general"
    payload_g: float = 0.0
    payload_desc: str = ""
    payload_size_mm: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    flight_time_min: float = 10.0
    tw_target: float = 2.0
    budget_usd: float | None = None
    max_diagonal_mm: float | None = None      # motor-to-motor diagonal limit (frame "size")
    prop_class_in: float | None = None        # user asked for a prop / frame class, e.g. 5 (inch)
    gps: bool = False
    fpv_camera: str = "none"                   # none | analog | hd
    frame_material: str = "pa-cf"              # pa-cf | petg | asa
    printer_bed_mm: list[float] = field(default_factory=lambda: [256.0, 256.0, 256.0])
    altitude_m: float = 0.0
    cells: int | None = None                   # battery cell count the request fixes ("on 4S"), else free
    style: str = ""                            # "sleek" when the request asks for looks: smooth, covered chassis
    gripper: bool = False                      # a claw that grabs things (trash, litter, objects) from the ground
    payload_min_g: float = 0.0                 # lightest item the claw must still hold (a gripper's range)
    grip_open_mm: float = 0.0                  # widest item the open jaws must pass around
    down_camera: bool = False                  # a camera looking straight down (targeting what the claw grabs)
    electronics: str = "auto"                  # auto | custom (Benchwright's PCB) | buy (off-the-shelf boards only)
    mechanical: str = "auto"                   # auto | print (yourself) | service (send the files out) | buy
    allow: list[str] = field(default_factory=list)   # requirement ids the user explicitly let go (--allow)
    rejected: list[dict] = field(default_factory=list)  # features the model added with no words for them (scope guard)
    notes: list[str] = field(default_factory=list)
    source: dict = field(default_factory=dict)   # field -> "request" | "rules" | "model" | "default"

    def to_dict(self) -> dict:
        return asdict(self)


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "rotors": {"type": "integer", "enum": [3, 4, 6, 8]},
        "use": {"type": "string", "enum": list(USES)},
        "payload_g": {"type": "number"},
        "payload_desc": {"type": "string"},
        "flight_time_min": {"type": "number"},
        "budget_usd": {"type": ["number", "null"]},
        "max_diagonal_mm": {"type": ["number", "null"]},
        "prop_class_in": {"type": ["number", "null"]},
        "gps": {"type": "boolean"},
        "fpv_camera": {"type": "string", "enum": ["none", "analog", "hd"]},
        "frame_material": {"type": "string", "enum": ["pa-cf", "petg", "asa"]},
        "notes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["rotors", "use", "payload_g", "payload_desc", "flight_time_min", "budget_usd", "max_diagonal_mm",
                 "prop_class_in", "gps", "fpv_camera", "frame_material", "notes"],
}

SYSTEM = """You turn a request for a drone (multirotor) into a design specification as JSON.
Rules:
- Copy numbers exactly from the request, converted to the field's unit (grams, minutes, USD, millimetres, inches).
  Never invent a number. If the request gives no payload, payload_g = 0. If it gives no flight time, use 10.
  If it gives no budget or size, use null.
- use: racing or freestyle if the request says race, racing, freestyle, acro or FPV fun; camera for filming;
  long_range for long range or cruising far; delivery for carrying or dropping things; mapping for surveying.
- gps is true for return-to-home, waypoints, autonomous, mapping, delivery or long range.
- fpv_camera: hd for digital or HD FPV, analog for analog FPV, otherwise none.
- use: pickup when the drone grabs or picks things up with a claw or gripper (trash, litter, objects).
- notes: short phrases for any other requirement in the request (colour, style, noise, weather).
Answer with the JSON object only."""

_NUM = r"(\d+(?:\.\d+)?)"


def _numbers(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]


def parse_rules(text: str) -> dict:
    """Deterministic reading of the request. Returns only the fields it found."""
    t = text.lower()
    out: dict = {}
    if re.search(r"\bhex(a)?(copter|rotor)?\b|six rotors|6 rotors", t):
        out["rotors"] = 6
    elif re.search(r"\bocto(copter|rotor)?\b|eight rotors|8 rotors", t):
        out["rotors"] = 8
    elif re.search(r"\btri(copter|rotor)\b", t):
        out["rotors"] = 3
    elif re.search(r"\bquad|four rotors|4 rotors|drone|multirotor", t):
        out["rotors"] = 4
    m = re.search(_NUM + r"\s*(kg|kilo|g|gram|grams|oz|lb|lbs)\b", t)
    if m:
        v, u = float(m.group(1)), m.group(2)
        out["payload_g"] = v * {"kg": 1000, "kilo": 1000, "oz": 28.3495, "lb": 453.592, "lbs": 453.592}.get(u, 1)
        tail = t[m.end():m.end() + 60]
        dm = re.match(r"\s*(?:of\s+)?([a-z0-9 \-]+?)(?:\s+for|\s+and|\s+with|\s+under|\s+that|,|\.|$)", tail)
        if dm:
            out["payload_desc"] = dm.group(1).strip()
    m = re.search(_NUM + r"\s*(min|mins|minute|minutes|h|hr|hour|hours)\b", t)
    if m:
        v = float(m.group(1))
        out["flight_time_min"] = v * 60 if m.group(2).startswith("h") else v
    m = re.search(r"(?:\$\s*" + _NUM + r"|" + _NUM + r"\s*(?:usd|dollars|bucks))", t)
    if m:
        out["budget_usd"] = float(m.group(1) or m.group(2))
    m = re.search(_NUM + r"\s*(?:-|\s)?(?:inch|in|\")\b", t)
    if m:
        out["prop_class_in"] = float(m.group(1))
    m = re.search(_NUM + r"\s*mm\b", t)
    if m and re.search(r"(frame|size|diagonal|wheelbase|span|wide|across)", t):
        out["max_diagonal_mm"] = float(m.group(1))
    grab = re.search(r"\bclaws?\b|\bgripp?er|\bgrab|pick(s|ing)? (things |stuff |it |them |objects )?up|"
                     r"pick(s|ing)? up|\btrash\b|\blitter\b|\brubbish\b|\bgarbage\b", t)
    if grab:
        out["gripper"] = True
        out["use"] = "pickup"
        if re.search(r"trash|litter|rubbish|garbage", t):
            out["payload_desc"] = "litter" if "litter" in t else "trash"
    if re.search(r"(down(ward)?[- ](facing|looking)?\s*camera|camera (looking |pointing )?down|belly camera)", t):
        out["down_camera"] = True
    for use, pat in (("pickup", r"\bclaws?\b|gripp?er|\bgrab|pick(s|ing)? up|trash|litter"), ("racing", r"\brac(e|ing)|\bracer\b"), ("freestyle", r"freestyle|acro"),
                     ("camera", r"camera|film|video|gopro|cinematic|photo"),
                     ("delivery", r"deliver|drop|carry|parcel|package"),
                     ("mapping", r"map(ping)?\b|survey|photogrammetry"),
                     ("long_range", r"long[- ]range|cruise|far away")):
        if re.search(pat, t):
            out["use"] = use
            break
    if out.get("use") == "pickup" and grab:
        pass
    if re.search(r"gps|return[- ]to[- ]home|rth|waypoint|autonom|mission", t) or \
            out.get("use") in ("delivery", "mapping", "long_range"):
        out["gps"] = True
    if re.search(r"\b(hd|digital) fpv|\bdji o\d|walksnail|hdzero", t):
        out["fpv_camera"] = "hd"
    elif re.search(r"\bfpv\b|analog", t):
        out["fpv_camera"] = "analog"
    if re.search(r"\bpetg\b", t):
        out["frame_material"] = "petg"
    elif re.search(r"\basa\b", t):
        out["frame_material"] = "asa"
    if re.search(r"(sleek|sexy|beautiful|stealth|aggressive|cool)[- ]?(look|looking)?", t):
        out.setdefault("notes", []).append("looks matter")
    m = re.search(r"\b([1-8])\s?s\b(?![a-z])", t)
    if m:
        out["cells"] = int(m.group(1))
    if re.search(r"\bsleek|stealth|aerodynamic|streamlin|beautiful|gorgeous|sexy|premium|good[- ]looking", t):
        out["style"] = "sleek"
    if re.search(r"off[- ]the[- ]shelf (power )?(board|boards|electronics|pcb)|no custom (pcb|board|electronics)|"
                 r"(buy|bought) (the |an? )?(power )?(board|electronics)|without (a )?custom (pcb|board)", t):
        out["electronics"] = "buy"
    elif re.search(r"custom (pcb|board|power board)|design (a|the|my own|its own) (pcb|power board|board)", t):
        out["electronics"] = "custom"
    if re.search(r"(print|printing|machining|cnc) service|send (it|them|the parts|the files) out|"
                 r"(don'?t|do not) (have|own) a (3d )?printer|no (3d )?printer", t):
        out["mechanical"] = "service"
    elif re.search(r"off[- ]the[- ]shelf frame|(buy|bought) (a |the )?frame", t):
        out["mechanical"] = "buy"
    elif re.search(r"(i|we)('ll| will)? print (it|the parts) (myself|ourselves)|my (own )?(3d )?printer", t):
        out["mechanical"] = "print"
    return out


def _grounded(value: float | None, text_numbers: list[float], factors=(1.0,)) -> bool:
    """A model's number counts only if it equals a number in the request, allowing a unit conversion."""
    if value is None:
        return True
    for n in text_numbers:
        for f in factors:
            if n > 0 and abs(value - n * f) <= 0.02 * max(abs(n * f), 1e-9):
                return True
    return False


def build_spec(text: str, llm: DesignLLM | None = None) -> tuple[DesignSpec, list[str]]:
    """Returns the spec and the notes about what was taken from where (shown in the run log)."""
    rules = parse_rules(text)
    model = None
    log: list[str] = []
    if llm is not None:
        model = llm.ask_json("general", SYSTEM, text, SCHEMA, name="requirements")
        if model is None and llm.mode != "offline":
            log.append("the model's requirements answer was not valid JSON; using the rule parser")
    spec = DesignSpec(request=text)
    nums = _numbers(text)
    conv = {"payload_g": (1.0, 1000.0, 28.3495, 453.592), "flight_time_min": (1.0, 60.0),
            "budget_usd": (1.0,), "max_diagonal_mm": (1.0, 25.4, 10.0), "prop_class_in": (1.0, 1 / 25.4)}
    for f in ("rotors", "use", "payload_g", "payload_desc", "flight_time_min", "budget_usd", "max_diagonal_mm",
              "prop_class_in", "gps", "fpv_camera", "frame_material", "notes"):
        mv = model.get(f) if isinstance(model, dict) else None
        rv = rules.get(f)
        chosen, src = None, "default"
        if f in conv and mv is not None:
            if f == "flight_time_min" and mv == 10 and rv is None:
                mv = None            # the schema's own default, not a reading
            elif not _grounded(float(mv), nums, conv[f]) or (f == "payload_g" and mv == 0 and rv):
                log.append(f"model gave {f}={mv}, which is not in the request; ignored")
                mv = None
        if f == "payload_g" and mv == 0 and rv is None:
            mv = None
        if f == "use" and mv in ("racing", "freestyle") and rules.get("use") not in ("racing", "freestyle"):
            log.append(f"model gave use={mv}, but the request has no racing or freestyle words; ignored")
            mv = None
        if f == "rotors" and mv is not None and rv is not None and int(mv) != int(rv) and \
                not re.search(r"\b(hex|octo|tri)|rotors\b", text.lower()):
            log.append(f"model gave rotors={mv}, but the request names no rotor count; using {rv}")
            mv = None
        if mv is not None and mv != [] and mv != "":
            chosen, src = mv, "model"
            if rv is not None and f in conv and abs(float(rv) - float(mv)) > 0.02 * max(abs(float(rv)), 1):
                log.append(f"model read {f}={mv}, rules read {rv}: using the model's reading")
        elif rv is not None:
            chosen, src = rv, "rules"
        if chosen is not None:
            setattr(spec, f, chosen)
            spec.source[f] = src
    spec.rotors = int(spec.rotors)
    for f in ("cells", "style", "gripper", "down_camera", "electronics", "mechanical"):
        if rules.get(f):
            setattr(spec, f, rules[f])
            spec.source[f] = "rules"
    if spec.gripper:
        spec.use = "pickup"
        spec.source["use"] = spec.source.get("gripper", "rules")
        if rules.get("payload_desc") and spec.payload_desc in ("", "payload"):
            spec.payload_desc = rules["payload_desc"]
        if not spec.payload_g:
            spec.payload_g = 150.0                 # typical litter ceiling: a half-full can or bottle
            spec.source["payload_g"] = "default"
        # The lightest item still matters: a bottle cap or crushed can must not slip. 2 g = a bottle cap.
        spec.payload_min_g = 2.0
        spec.source["payload_min_g"] = "default"
        spec.grip_open_mm = 80.0                   # a 500 ml bottle is ~65 mm across; 80 mm open leaves room to aim
        spec.source["grip_open_mm"] = "default"
        if not spec.down_camera:
            spec.down_camera = True
            spec.source["down_camera"] = "derived"
    # Thrust target from the use the request's own words give (the rules), after the gripper rule has had its say (a
    # pickup drone is not a racer). The model's use is kept as a label but never moves this number: a thrust target
    # is a requirement, and two models reading the same request must get the same one.
    tw_use = "pickup" if spec.gripper else (rules.get("use") or spec.use)
    if tw_use in ("racing", "freestyle"):
        spec.tw_target = 4.0
        if spec.fpv_camera == "none":
            spec.fpv_camera = "analog"
    elif tw_use == "camera":
        spec.tw_target = 2.5
    if spec.payload_g and not spec.payload_desc:
        spec.payload_desc = "payload"
    if spec.payload_g:
        # A box the payload needs on the frame: from density ~1 g/cm^3 (typical of cameras / parcels), cube root.
        side = max(20.0, (spec.payload_g / 1.0) ** (1 / 3) * 10)
        spec.payload_size_mm = [round(side * 1.4, 1), round(side, 1), round(side * 0.8, 1)]
    return spec, log
