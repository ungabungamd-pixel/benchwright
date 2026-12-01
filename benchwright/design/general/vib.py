"""Stiffness near a vibration source (rules/vibration.json): every printed part that carries a motor, fan or pump
has its first natural frequency worked out with engcalc, with the carried mass and the filament's as-printed modulus,
and checked against each frequency the source excites at its running speed. A part too close to one fails the
mechanical stage and names a stiffer filament that would clear it."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import stock as K

RULES = Path(__file__).resolve().parents[2] / "rules" / "vibration.json"


@lru_cache(maxsize=1)
def rules() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _speed_rpm(sub: dict, line: dict) -> float | None:
    """The source's running speed: what its block worked out (shaft rpm), else what its listing states."""
    n = sub.get("numbers") or {}
    for k in ("motor_rpm", "rpm", "wheel_rpm_need"):
        if isinstance(n.get(k), (int, float)) and n[k] > 0:
            return float(n[k])
    v = K.spec(line.get("record") or {}, "no_load_rpm")
    return float(v) if isinstance(v, (int, float)) else None


def excitations(sub: dict, line: dict) -> list[tuple[str, float]]:
    fam = line.get("family") or ""
    ex = rules()["excitations"].get(fam)
    rpm = _speed_rpm(sub, line)
    if not ex or not rpm:
        return []
    rec = line.get("record") or {}
    out = []
    if ex.get("shaft"):
        out.append(("shaft speed", rpm / 60.0))
    if ex.get("full_step"):
        if ex.get("geared"):
            spr = K.spec(rec, "steps_per_rev_output") or (sub.get("numbers") or {}).get("steps_per_rev")
            if spr:
                out.append(("full-step rate", rpm / 60.0 * float(spr) / 2.0))   # half-step tables count twice
        else:
            step = K.spec(rec, "step_deg") or 1.8
            out.append(("full-step rate", rpm / 60.0 * 360.0 / float(step)))
    if ex.get("blade_pass"):
        blades = K.spec(rec, "blades") or ex.get("blades", 7)
        out.append(("blade-pass", rpm / 60.0 * float(blades)))
    return out


def _fn(ctx, mat_key: str, c: dict, mass_kg: float, part_mass_kg: float) -> float | None:
    fil = K.filaments()                             # the filament's as-printed values from engcalc's table
    eng = fil.get(mat_key, fil["petg"])["engcalc"]
    e = (ctx.calc("materials.filament_properties", {"material": eng}) or {}).get("tensile_modulus_xy")
    if not e:
        return None
    i = c["width_mm"] * c["thickness_mm"] ** 3 / 12.0
    r = ctx.calc("dynamics_vibration.beam_point_mass_frequency",
                 {"support": c["case"], "youngs_modulus": f"{e} MPa", "second_moment": f"{i} mm^4",
                  "length": f"{c['length_mm']} mm", "point_mass": f"{mass_kg} kg", "beam_mass": f"{part_mass_kg} kg"})
    return (r or {}).get("natural_frequency")


def check(ctx, info: dict, subs: list[dict]) -> list[dict]:
    d = ctx.design
    sep = rules()["separation"]
    results = []
    for part in info.get("parts", []):
        c = part.get("carries")
        if not c:
            continue
        sub = next((s for s in subs if s["name"] == c["sub"]), None)
        line = next((p for p in (sub or {}).get("parts", []) if p["role"] == c["role"]), None)
        if sub is None or line is None:
            continue
        ex = excitations(sub, line)
        if not ex:
            continue
        mass = K.spec(line.get("record") or {}, "mass_g") or line.get("mass_g")
        if not isinstance(mass, (int, float)):
            mass = ctx.assume(f"{c['role'].replace(' ', '_')}_mass_g", 300.0, "g",
                              f"{line['name'][:50]}: its listing states no weight; 300 g taken (a NEMA 17 weighs "
                              "about 280 g) for the vibration check")
        qty = c.get("count", 1)
        fn = _fn(ctx, part["material"], c, mass * qty / 1000.0, (part.get("mass_g") or 0) / 1000.0)
        if fn is None:
            continue
        close = [(name, f) for name, f in ex if abs(fn - f) < sep * f]
        row = {"part": part["name"], "source": line["name"], "natural_hz": round(fn, 1),
               "excitations": [(name, round(f, 2)) for name, f in ex], "ok": not close}
        better = None
        if close:
            from .stock import filaments
            for mat in sorted(filaments(), key=lambda k: filaments()[k].get("price_per_kg", 99)):
                if mat == part["material"]:
                    continue
                f2 = _fn(ctx, mat, c, mass * qty / 1000.0, (part.get("mass_g") or 0) / 1000.0)
                if f2 and not any(abs(f2 - f) < sep * f for _, f in ex):
                    better = (mat, f2)
                    break
            row["stiffer"] = better
        results.append(row)
        exs = ", ".join(f"{name} {f:.3g} Hz" for name, f in ex)
        msg = (f"{part['title']}: first natural frequency {fn:.3g} Hz carrying {line['name'][:40]} "
               f"({mass * qty:.0f} g, {c['case'].replace('_', ' ')}); excitations {exs}")
        if close:
            msg += (f"; within {sep:.0%} of the {', '.join(n for n, _ in close)}"
                    + (f": in {better[0].upper()} it would be {better[1]:.3g} Hz, clear of them" if better else
                       ": no listed filament clears it, make it stiffer (thicker or ribbed) or use a metal bracket"))
        d.check(f"REV-VIB-{part['name'].upper()[:16]}", not close, msg, "review")
    if any(s["block"] == "lift" for s in subs):
        d.check("REV-VIB-IMU", True, "flight controller: " + rules()["imu_isolation"], "review")
    info["vibration"] = results
    return results
