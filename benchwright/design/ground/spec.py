"""Read a ground-vehicle request into a spec. A model reads it first when one is there (schema-locked); every field
it gives is checked against the words of the request, and the rules below decide wherever it is silent or wrong."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "rc_vehicles.json"

GROUND_WORDS = r"\b(rc car|r/c car|rc truck|car|truck|buggy|rover|monster truck|crawler|vehicle on wheels|wheeled|ugv)\b"
AIR_WORDS = r"\b(drone|quad|quadcopter|hexacopter|multirotor|fly|flies|flight|plane|aircraft)\b"


def is_ground(text: str) -> bool:
    t = text.lower()
    return bool(re.search(GROUND_WORDS, t)) and not re.search(AIR_WORDS, t)


def catalog() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


@dataclass
class GroundSpec:
    request: str
    kind: str = "car"
    control: str = "remote"                 # remote | autonomous | either
    terrain: str = "field"                  # field | pavement | mixed
    outrun: str | None = None               # "dog", "sighthound", or None
    min_speed_kmh: float | None = None      # on the terrain asked for
    speed_basis: str = ""                   # where the speed target came from
    budget_usd: float | None = None
    toy: bool = False
    dog_safe: bool = False
    commercial_parts: bool = True
    grass_mm: float = 50.0
    source: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["kind", "control", "terrain", "outrun", "speed_kmh", "budget_usd", "toy"],
          "properties": {"kind": {"type": "string", "enum": ["car", "truck", "buggy", "rover"]},
                         "control": {"type": "string", "enum": ["remote", "autonomous", "either"]},
                         "terrain": {"type": "string", "enum": ["field", "pavement", "mixed"]},
                         "outrun": {"type": ["string", "null"]},
                         "speed_kmh": {"type": ["number", "null"]},
                         "budget_usd": {"type": ["number", "null"]},
                         "toy": {"type": "boolean"}}}
SYSTEM = ("You read requests for small ground vehicles (RC cars, trucks, rovers). Answer only JSON. kind: the vehicle. "
          "control: remote, autonomous, or either if the request allows both. terrain: field (grass, dirt, off-road), "
          "pavement, or mixed. outrun: what it must be faster than, if anything (for example 'dog'), else null. "
          "speed_kmh: a top speed only if the request states a number, else null. budget_usd: only if stated, else "
          "null. toy: true if it is a toy or for play.")


def _rules(text: str, cat: dict) -> dict:
    t = text.lower()
    out = {}
    out["kind"] = next((k for k in ("buggy", "rover", "truck") if k in t), "car")
    auto = bool(re.search(r"\bautonomous|self[- ]driving|drives itself\b", t))
    remote = bool(re.search(r"\bremote|rc\b|r/c|radio", t))
    out["control"] = "either" if (auto and remote and re.search(r"\bor\b", t)) else ("autonomous" if auto and not remote
                                                                                      else "remote")
    if re.search(r"\bfield|grass|lawn|park|off[- ]road|dirt|yard|meadow", t):
        out["terrain"] = "field"
    elif re.search(r"\bstreet|road|pavement|asphalt|parking", t):
        out["terrain"] = "pavement"
    else:
        out["terrain"] = "field"
    breeds = [k for k in cat["dog_speeds_kmh"] if not k.startswith("_") and k != "most dogs"] + cat["sighthounds"]
    if re.search(r"\b(dog|dogs|puppy|puppies)\b", t) or any(re.search(rf"\b{b}s?\b", t) for b in breeds):
        out["outrun"] = "sighthound" if any(s in t for s in cat["sighthounds"]) else "dog"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(km/?h|kph|mph)", t)
    out["speed_kmh"] = (float(m.group(1)) * (1.609344 if m.group(2) == "mph" else 1)) if m else None
    m = re.search(r"\$\s*(\d[\d,]*)|(\d[\d,]*)\s*(?:dollars?|usd|bucks)", t)
    out["budget_usd"] = float((m.group(1) or m.group(2)).replace(",", "")) if m else None
    out["toy"] = bool(re.search(r"\btoy|play|fun|kids?\b", t))
    out["dog_safe"] = out.get("outrun") is not None or "dog-safe" in t or "pet" in t
    out["grass_mm"] = 100.0 if re.search(r"long grass|tall grass|meadow|rough", t) else cat["assumptions"]["grass_mm"]["value"]
    return out


def build_spec(text: str, llm=None) -> tuple[GroundSpec, list[str]]:
    cat = catalog()
    r = _rules(text, cat)
    notes = []
    src = {k: "rules" for k in r}
    if llm is not None:
        m = llm.ask_json("general", SYSTEM, text, SCHEMA, name="ground_requirements")
        if isinstance(m, dict):
            t = text.lower()
            for k in ("kind", "control", "terrain", "toy"):
                v = m.get(k)
                if v is None or v == r.get(k):
                    if v is not None:
                        src[k] = "model (agrees with the rules)"
                    continue
                # a model's word moves a field only when the request has words for it
                words = {"kind": str(v), "control": {"autonomous": "autonomous", "either": " or ",
                                                     "remote": "remote"}.get(str(v), str(v)),
                         "terrain": {"field": "field", "pavement": "road", "mixed": "and"}.get(str(v), str(v)),
                         "toy": "toy" if v else "not a toy"}[k]
                if words and words in t:
                    r[k], src[k] = v, "model"
                else:
                    notes.append(f"the model said {k} = {v!r}, which the request has no words for; kept {r[k]!r}")
            for k in ("speed_kmh", "budget_usd"):
                v = m.get(k)
                if isinstance(v, (int, float)) and v != r.get(k):
                    if re.search(rf"\b{int(v)}\b", t):
                        r[k], src[k] = float(v), "model"
                    else:
                        notes.append(f"the model gave {k} = {v}, which is not in the request; kept {r.get(k)}")
            if m.get("outrun") and not r.get("outrun"):
                notes.append(f"the model said it must outrun {m['outrun']!r}; the request's words decide, kept none")
    s = GroundSpec(text, kind=r["kind"], control=r["control"], terrain=r["terrain"], outrun=r.get("outrun"),
                   budget_usd=r.get("budget_usd"), toy=r["toy"], dog_safe=r["dog_safe"], grass_mm=r["grass_mm"],
                   source=src)
    dogs = cat["dog_speeds_kmh"]
    if r.get("speed_kmh"):
        s.min_speed_kmh = r["speed_kmh"]
        s.speed_basis = "the speed in the request"
    if s.outrun:
        if s.outrun == "sighthound":
            fast, who = dogs["greyhound"], "a greyhound"
        else:
            fast = max(v for k, v in dogs.items() if not k.startswith("_") and isinstance(v, (int, float))
                       and k not in cat["sighthounds"])
            who = "the fastest common breeds (border collie, German shepherd, boxer)"
        need = round(fast * 1.10, 1)
        if not s.min_speed_kmh or need > s.min_speed_kmh:
            s.min_speed_kmh = need
            s.speed_basis = (f"faster than {who}: {fast:g} km/h, plus 10 %, on the terrain asked for"
                             + ("" if s.outrun == "sighthound" else "; greyhounds (72 km/h), vizslas (64 km/h) and "
                                "other sighthound-fast breeds are not covered unless the request names them"))
    if s.min_speed_kmh is None:
        s.speed_basis = "no speed asked for"
    if s.control == "either":
        s.notes.append("remote control or autonomous were both allowed; remote control is used, because every "
                       "ready-to-run car comes with its radio and autonomy adds a computer, GPS and obstacle "
                       "sensing, which cost more and don't make it run faster")
        s.control = "remote"
    return s, notes
