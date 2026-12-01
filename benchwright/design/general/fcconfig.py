"""The firmware stage for a flight controller: settings for whichever controller and firmware were picked.

Values come from the design (the picked battery's stated capacity, the pack's cell count, the reserve the flight
time was sized with, the rotor count) and from each firmware's own documented settings (rules/fc_config.json).
Ports depend on how the builder wires the board, so they are written as instructions per part, not guessed.
"""
from __future__ import annotations

import json
from pathlib import Path

from ...picker import Listing
from ...picker import extract as X

RULES = Path(__file__).resolve().parents[2] / "rules"


def _firmware(fc_listing: dict, candidates: list[str]) -> str | None:
    stated = X.read(Listing.from_dict(fc_listing)).get("firmware")
    have = set(stated.v if stated and isinstance(stated.v, list) else [])
    return next((f for f in candidates if f in have), None)


def write(ctx, subs: list[dict], out: Path) -> dict | None:
    lift = next((s for s in subs if s["block"] == "lift"), None)
    if not lift or not ctx.lift:
        return None
    picks = ctx.lift["picks"]
    fc, bat, esc = picks.get("flight controller"), picks.get("flight battery"), picks.get("speed controller")
    if not (fc and fc.listing and bat and bat.listing):
        return None
    cands = (lift.get("firmware_choice") or {}).get("candidates") or []
    fw = _firmware(fc.listing, cands)
    table = json.loads((RULES / "fc_config.json").read_text(encoding="utf-8"))
    if fw not in table:
        return None
    lift_rules = json.loads((RULES / "lift.json").read_text(encoding="utf-8"))
    cells = ctx.lift["cells"]
    cap = (X.number(X.read(Listing.from_dict(bat.listing)).get("capacity_mah")) or [0])[0]
    usable = lift_rules["usable_fraction"]["value"]
    rotors = lift_rules["rotors"]["value"]
    vals = {"frame_class": {4: 1, 6: 2, 8: 3}.get(rotors, 1), "capacity_mah": int(cap),
            "reserve_mah": int(round(cap * (1 - usable))), "low_volt": round(3.5 * cells, 2),
            "crit_volt": round(3.3 * cells, 2),
            "low_action": 2 if "position_hold" in (lift.get("firmware_choice") or {}).get("needs", []) else 1}
    needs = set((lift.get("firmware_choice") or {}).get("needs", []))
    esc_proto = X.read(Listing.from_dict(esc.listing)).get("protocol") if esc and esc.listing else None
    if esc_proto and "dshot" in (esc_proto.v if isinstance(esc_proto.v, list) else []):
        needs.add("dshot")
    if any(p["role"] == "radio receiver" for s in subs for p in s["parts"]):
        needs.add("crsf")
    t = table[fw]
    rows = []
    for name, v, why in t["always"]:
        rows.append((name, vals[v[1:-1]] if isinstance(v, str) and v.startswith("{") else v, why))
    for key, items in t.get("when", {}).items():
        if key in needs:
            rows += [(n, v, w) for n, v, w in items]
    ports = []
    for s in subs:
        for p in s["parts"]:
            if p["role"] in t.get("ports", {}):
                ports.append((p["role"],) + tuple(t["ports"][p["role"]]))
    (out / "firmware").mkdir(parents=True, exist_ok=True)
    if fw == "ardupilot":
        body = "\n".join(f"{n},{v}" for n, v, _ in rows) + "\n"
        name = "ardupilot.param"
    else:
        body = "\n".join(f"set {n} = {v}" for n, v, _ in rows) + "\nsave\n"
        name = "betaflight_cli.txt"
    (out / "firmware" / name).write_text(body, encoding="utf-8")
    L = [f"# Flight controller setup ({fw})", "",
         f"Load `{name}` into {fw} (ArduPilot: Mission Planner > Config > Full Parameter List > Load from file). "
         "Each setting, its value and why:", "", "| Setting | Value | Why |", "|---|---|---|"]
    L += [f"| {n} | {v} | {w} |" for n, v, w in rows]
    if ports:
        L += ["", "## Ports: set these for the port you wire each part to", "",
              "| Part | Setting | Value | |", "|---|---|---|---|"]
        L += [f"| {r} | {n} | {v} | {w} |" for r, n, v, w in ports]
    L += ["", f"Settings reference: {t['docs']}"]
    (out / "firmware" / "setup.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"firmware": fw, "file": str(out / "firmware" / name), "setup": str(out / "firmware" / "setup.md"),
            "settings": len(rows)}
