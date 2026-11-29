"""Photo (or sketch) of a part -> a cited strength check.

Step 1, vision: the image goes to Lemonade with a strict JSON prompt. A collection.router policy sends any request
        that carries an image to the vision model. The model only *reads* the picture: dimensions, material, load,
        and a confidence per dimension. It does no maths.
Step 2, numbers: engcalc runs the whole chain (material properties, section properties, beam deflection, bending
        stress, safety factor). Each step is a calc_run with units, formula and citation.
Step 3, verdict: pass or fail against the required safety factor and deflection limit, with every number traced,
        and any dimension the model was unsure of flagged so the user checks it before trusting the verdict.

v0.1 covers the case the demo needs: a rectangular cantilever bracket with an end load.
"""
from __future__ import annotations

import base64
import difflib
import json
import mimetypes
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import tools
from .config import Profile
from .lemonade import Lemonade

EXTRACT_PROMPT = """Read this engineering drawing or photo of a part. Do not calculate anything.
Return ONLY a JSON object with these keys:
{"part": "cantilever bracket",
 "material": "<material named on the drawing, e.g. 6061-T6 aluminium>",
 "length":    {"value": <number>, "unit": "mm", "confidence": <0..1>},
 "width":     {"value": <number>, "unit": "mm", "confidence": <0..1>},
 "thickness": {"value": <number>, "unit": "mm", "confidence": <0..1>},
 "load":      {"value": <number>, "unit": "N",  "confidence": <0..1>},
 "notes": "<anything unclear>"}
length is from the fixed edge (wall / bolt line) to the load point. Use null for anything you cannot read.
Confidence is how sure you are that you read the number correctly from the image."""

DIMENSIONS = ("length", "width", "thickness", "load")
UNSURE_BELOW = 0.7


@dataclass
class Check:
    verdict: str                       # "PASS", "FAIL" or "NEEDS INPUT"
    summary: str
    extraction: dict
    trace: list[tools.TraceStep] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)
    numbers: dict = field(default_factory=dict)

    def render(self) -> str:
        lines = [f"{self.verdict}: {self.summary}"]
        if self.unsure:
            lines.append("Check these readings first (low confidence): " + ", ".join(self.unsure))
        lines.append("Trace:")
        lines.extend("  " + t.render() for t in self.trace)
        return "\n".join(lines)


def image_part(path: str | Path) -> dict:
    p = Path(path)
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    data = base64.b64encode(p.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}


def parse_json_object(text: str) -> dict:
    """Pull the first JSON object out of a model reply (models like to wrap it in prose or ``` fences)."""
    text = re.sub(r"```(json)?", "", text or "")
    start = text.find("{")
    depth = 0
    for i in range(start, len(text)) if start >= 0 else []:
        depth += text[i] == "{"
        depth -= text[i] == "}"
        if depth == 0:
            return json.loads(text[start:i + 1])
    raise ValueError("no JSON object in the vision model's reply")


def _materials() -> list[str]:
    r = tools.dispatch("calc_run", {"id": "materials.metal_properties", "inputs": {"material": "?"}})
    return (r.get("error") or {}).get("allowed", [])


def match_material(name: str | None) -> str | None:
    """Map free text like '6061-T6 aluminium' to an engcalc material id, or None if nothing is close."""
    if not name:
        return None
    allowed = _materials()
    key = re.sub(r"[^a-z0-9]+", "_", name.lower())
    key = key.replace("aluminium", "al").replace("aluminum", "al").replace("stainless", "ss")
    for a in allowed:
        core = a.split("_", 1)[1] if "_" in a else a
        if core in key or a in key:
            return a
    nums = re.findall(r"\d{3,4}", key)
    for a in allowed:
        if nums and nums[0] in a:
            return a
    close = difflib.get_close_matches(key, allowed, n=1, cutoff=0.5)
    return close[0] if close else None


def _q(d: dict | None) -> str | None:
    if not d or d.get("value") is None:
        return None
    return f"{d['value']} {d.get('unit', '')}".strip()


def _run(trace: list, calc_id: str, inputs: dict, output_units: dict | None = None) -> dict:
    args = {"id": calc_id, "inputs": inputs}
    res = tools.run(calc_id, inputs, output_units)
    trace.append(tools.TraceStep.from_call("calc_run", args, res))
    if not res.get("ok"):
        raise RuntimeError(f"{calc_id}: {res.get('error', {}).get('code')}: {res.get('error', {}).get('message')}")
    return res["outputs"]


def check_bracket(ex: dict, required_sf: float = 2.0, deflection_limit: str | None = None) -> Check:
    """Run the engcalc chain on an extraction dict (the vision model's JSON, or one you write by hand)."""
    unsure = [k for k in DIMENSIONS if isinstance(ex.get(k), dict)
              and float(ex[k].get("confidence") or 0) < UNSURE_BELOW]
    missing = [k for k in DIMENSIONS if _q(ex.get(k)) is None]
    material = match_material(ex.get("material"))
    if missing or material is None:
        what = missing + ([] if material else ["material (one engcalc knows)"])
        return Check("NEEDS INPUT", "I couldn't read " + ", ".join(what) + " from the image.", ex, unsure=unsure)
    trace: list[tools.TraceStep] = []
    mat = _run(trace, "materials.metal_properties", {"material": material})
    sec = _run(trace, "mechanics_solids.section_rectangle",
               {"width": _q(ex["width"]), "height": _q(ex["thickness"])})
    beam = _run(trace, "mechanics_solids.beam_cantilever_point_load",
                {"load": _q(ex["load"]), "length": _q(ex["length"]),
                 "youngs_modulus": mat["youngs_modulus"]["text"], "i": sec["i_x"]["text"]},
                {"delta_tip": "mm", "delta_load": "mm"})
    stress = _run(trace, "mechanics_solids.bending_stress",
                  {"moment": beam["m_max"]["text"], "section_modulus": sec["s_x"]["text"]}, {"stress": "MPa"})
    sf = _run(trace, "mechanics_solids.yield_safety_factor_ductile",
              {"sigma_x": stress["stress"]["text"], "yield_strength": mat["yield_strength"]["text"]})
    n = sf["n_von_mises"]["value"]
    delta_mm = beam["delta_tip"]["value"]
    # Deflection limit: user value, else L/100 (a common default for brackets that only need to stay put).
    if deflection_limit is None:
        length_value_m = float(ex["length"]["value"]) * {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "in": 0.0254}.get(
            ex["length"].get("unit", "mm"), 1e-3)
        limit_mm = length_value_m * 1000 / 100.0   # rule of thumb for a bracket that only has to stay put
        limit_text = f"L/100 = {limit_mm:.3g} mm"
    else:
        limit_mm = float(re.findall(r"[\d.]+", deflection_limit)[0]) * (1.0 if "mm" in deflection_limit else 1000.0)
        limit_text = deflection_limit
    ok_sf = n >= required_sf
    ok_defl = delta_mm <= limit_mm
    verdict = "PASS" if ok_sf and ok_defl else "FAIL"
    why = [w for w, bad in (("safety factor below the requirement", not ok_sf),
                            ("deflects more than the limit", not ok_defl)) if bad]
    summary = (f"{mat['name']['text']} bracket, {_q(ex['width'])} x {_q(ex['thickness'])} section, "
               f"{_q(ex['length'])} long, {_q(ex['load'])} at the tip: bending stress {stress['stress']['text']}, "
               f"safety factor {sf['n_von_mises']['text']} on yield (need {required_sf:g}), tip deflection "
               f"{beam['delta_tip']['text']} (limit {limit_text})." + (f" Fails: {'; '.join(why)}." if why else ""))
    numbers = {"stress": stress["stress"]["text"], "safety_factor": n, "deflection_mm": round(delta_mm, 4),
               "limit_mm": round(limit_mm, 4), "material": material}
    return Check(verdict, summary, ex, trace, unsure, numbers)


def extract(client: Lemonade, profile: Profile, image: str | Path, model: str | None = None,
            hint: str = "") -> tuple[dict, str | None]:
    """Ask the vision model (through the Router by default) to read the drawing. Returns (extraction, route)."""
    content = [{"type": "text", "text": EXTRACT_PROMPT + (f"\nUser note: {hint}" if hint else "")}, image_part(image)]
    res = client.chat(model or profile.router_name, [{"role": "user", "content": content}],
                      temperature=0.0, max_tokens=800, route_trace=model is None)
    return parse_json_object(res.message.get("content") or ""), res.route


def photo_check(client: Lemonade, profile: Profile, image: str | Path, hint: str = "", required_sf: float = 2.0,
                deflection_limit: str | None = None, model: str | None = None) -> Check:
    ex, route = extract(client, profile, image, model=model, hint=hint)
    chk = check_bracket(ex, required_sf, deflection_limit)
    chk.extraction = {**ex, "_route": route}
    return chk
