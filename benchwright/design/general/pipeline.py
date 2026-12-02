"""The general path: one request for any hardware project in, a build package out, through the same five stages for
every project (see __init__.py). Dispatched from design.pipeline.run for anything that is not a drone or an RC car.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

from ..ledger import Ledger
from ..state import BomLine, Design
from . import breakdown as BD
from . import stock as K
from . import electrical as EL
from . import housing as HS
from . import requirements as RQ
from . import review as RV
from . import select as SL
from .spec import build_spec

STAGES = ["requirements", "breakdown", "parts", "selection", "housing", "review", "package"]


def stage(ledger: Ledger, name: str, title: str = "") -> None:
    ledger.stage = name
    ledger.emit("stage", name=name, index=STAGES.index(name) + 1, of=len(STAGES), title=title or name)


def _bom(design: Design, subs: list[dict], info: dict, ctx=None) -> None:
    design.bom = []
    seen = {}
    for s in subs:
        for p in s["parts"]:
            key = (p["id"], p["role"])
            if key in seen:                          # a part two sub-assemblies both list is bought once
                continue
            seen[key] = True
            price = p["unit_price"]
            note = p["why"]
            if price is None:
                note = "price not found on a page; " + note
            design.bom.append(BomLine(p["role"], p["name"], p["qty"], price or 0.0, p.get("mass_g") or 0.0,
                                      p.get("source") or "catalog", "run" if p.get("to_run") else p.get("kind", "buy"),
                                      note))
    for p in info.get("parts", []):
        design.bom.append(BomLine(p["name"], p["title"] + f" ({p['material'].upper()}, {p['mass_g']:.0f} g)", p["qty"],
                                  p["price_each"], p["mass_g"],
                                  "printed: filament mass x the stock filament price", "print",
                                  f"{p['infill'] * 100:.0f} % infill"))
    # fasteners for what the CAD has: lid screws and inserts, board screws, feet
    hw = []
    box = next((p for p in info.get("parts", []) if p["name"].endswith("_box")), None)
    if box:
        so = [s for s in box.get("standoffs", []) if s.get("screw")]
        n3 = sum(1 for s in so if s["screw"] == "M3")
        hw += [("m3 heat-set insert", 4, "lid screw inserts in the box corners"),
               ("m3x8", 4 + n3, f"4 lid screws" + (f" and {n3} board screws" if n3 else ""))]
        for size in sorted({s["screw"] for s in so if s["screw"] != "M3"}):
            n = sum(1 for s in so if s["screw"] == size)
            hw.append((f"{size.lower()}x6", n, f"board screws into the standoffs' {size} pilot holes"))
        if info["layout"].get("mount") == "feet":
            hw.append(("rubber feet", 4, "under the box"))
    if any(p["name"] == "carriage" for p in info.get("parts", [])):
        hw += [("m5", 8, "rail end and wheel bolts"), ("m3x12", 4, "motor screws")]
    if any(p["name"] == "camera_tower" for p in info.get("parts", [])):
        hw.append(("m3x12", 2, "tower foot to the base"))
    if any(p["name"] == "scale_base" for p in info.get("parts", [])):
        hw.append(("m4", 4, "load cell bolts (check the cell's thread)"))
    for words, n, why in hw:
        norm = lambda x: x.lower().replace("-", "").replace(" ", "")
        cands = [p for p in K.family("fastener", "hardware") if all(norm(w) in norm(p["id"] + p["name"])
                                                                   for w in words.split())]
        p = K.cheapest(cands)
        if p:
            pack = (p.get("specs") or {}).get("pack_qty") or 1
            design.bom.append(BomLine(words.upper(), p["name"], 1, K.price(p), p.get("mass_g") or 0,
                                      p.get("price_source") or "stock", "hardware",
                                      f"{n} used ({why}); a pack of {pack}"))
            continue
        pk = _buy_hardware(ctx, words, n) if ctx is not None else None
        if pk is not None and pk.listing:
            design.bom.append(BomLine(words.upper(), f"{pk.listing['title']} ({pk.listing['shop']})", pk.packs,
                                      pk.unit_price or 0.0, 0, pk.listing["url"], "hardware",
                                      f"{n} used ({why}); bought live"))
        else:
            design.bom.append(BomLine(words.upper(), words + " (any)", n, 0.0, 0, "no listing found", "hardware",
                                      f"price not found; {why}"))


def _buy_hardware(ctx, words: str, n: int):
    """A fastener the stock file does not carry, bought live: its thread and length must be stated."""
    import re
    from ...picker import Req, ReqSet
    m = re.match(r"m(\d(?:\.\d)?)(?:x(\d+))?", words.replace(" ", ""))
    if not m:
        return None
    reqs = [Req("thread_m", "==", float(m.group(1)), "mm", "the thread the design's holes are drawn for", "housing")]
    if m.group(2):
        reqs.append(Req("length_mm", "==", float(m.group(2)), "mm", "the length the design's holes are drawn for",
                        "housing"))
    q = f"M{m.group(1)} x {m.group(2)}mm screws" if m.group(2) else f"M{m.group(1)} screws assortment"
    return ctx.buy(None, ReqSet("screws", q, reqs, qty=n, does=f"{n} {words} screws"))


def make_picker(out: Path, llm, online: bool, ledger: Ledger, shops: list | None = None):
    """The part picker for this run: the shops (Shop's catalog, then Amazon unless BENCHWRIGHT_SHOPS leaves it out),
    recorded in the run's lookups.jsonl. A replay of a recorded run answers from that run's lookups only."""
    import os
    from ...picker import Picker
    from ...picker.cache import Cache
    from ...picker.shopcat import ShopCatalog
    import json as _json
    from ...picker.pick import shop_rules
    cassette = getattr(llm, "cassette", None)
    if getattr(llm, "mode", "") == "replay" and cassette is not None:
        cache = Cache(None, "replay", replay_from=Path(cassette).parent)
        # a replay buys where the recorded run did: the shop rules saved with it, or none for a run recorded before
        # rules/shops.json existed
        saved = Path(cassette).parent / "shops.json"
        shop_rules_used = _json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {"prefer": ""}
    else:
        cache = Cache(out, "live" if online else "offline")
        shop_rules_used = shop_rules()
        if online:                         # saved with the recording, so a replay buys the same way
            out.mkdir(parents=True, exist_ok=True)
            (out / "shops.json").write_text(_json.dumps(shop_rules_used, indent=1), encoding="utf-8")
    want = [w.strip().lower() for w in os.environ.get("BENCHWRIGHT_SHOPS", "shop,amazon").split(",") if w.strip()]
    if cache.mode == "replay":
        want = ["shop", "amazon"]          # a replay answers from the recorded reads of every source, never the network
    shop = ShopCatalog()
    sources = [shop] if "shop" in want else []
    if "amazon" in want:
        from ...picker.amazon import Amazon
        sources.append(Amazon(notify=lambda m: ledger.emit("note", msg=m)))
    if shops is not None:                 # the shops a caller gives (a test's stub shops)
        return Picker(list(shops), cache, ledger, proof_source=shops[0] if shops else None)
    return Picker(sources, cache, ledger, proof_source=shop, shops=shop_rules_used)


def save(design: Design, ledger: Ledger, out: Path, extra: dict) -> None:
    data = {"spec": design.spec.to_dict(), "parts": design.parts, "numbers": design.numbers,
            "bom": [asdict(b) | {"total": b.total} for b in design.bom], "cost_usd": design.cost(),
            "checks": [asdict(c) for c in design.checks], "files": design.files, **extra}
    (out / "design.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    (out / "calculations.md").write_text(ledger.trace_markdown(), encoding="utf-8")
    ledger.save(out / "calculations.jsonl")


def run(text: str, out: Path, llm=None, sink: Callable[[dict], None] | None = None, online: bool | None = None,
        shops: list | None = None,
        **_ignored) -> tuple[Design, Ledger, dict]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(sink)
    if online is None:
        online = llm is not None and getattr(llm, "mode", "") == "live"
    if llm is not None:
        llm.on_call = lambda c: ledger.emit("model", name=c.get("name"), role=c.get("role"), model=c.get("model"),
                                            seconds=c.get("seconds"), error=c.get("error"),
                                            answer=(c.get("answer") or "")[:400], sent=(c.get("sent") or "")[:400],
                                            loaded=c.get("loaded"), load_seconds=c.get("load_seconds"),
                                            evicted=c.get("evicted"))
    t0 = time.time()
    prof = getattr(llm, "profile", None)
    ledger.emit("run", request=text, mode=getattr(llm, "mode", "offline"), path="general",
                profile=getattr(prof, "name", None),
                roles={r: prof.model_for(r) for r in ("general", "mechanical", "vision")} if prof else None)
    stage(ledger, "requirements", "reading the request")
    spec, notes = build_spec(text, llm)
    for n in notes:
        ledger.emit("note", msg=n)
    ledger.emit("spec", spec={k: v for k, v in spec.to_dict().items() if k != "request"})
    design = Design(spec=spec, variant="general")

    stage(ledger, "breakdown", "sub-assemblies, checked against sources")
    bd = BD.breakdown(spec, llm, ledger, online)
    BD.plan_args(spec, bd["items"], llm, ledger)   # the planner fills each tool's arguments (gated)
    stage(ledger, "parts", "parts and what each does")
    pf = BD.parts_and_functions(spec, bd, llm, ledger, online)

    stage(ledger, "selection", "actuators, sensors, controller and power")
    ctx = SL.Ctx(spec, ledger, design, llm, online)
    ctx.picker = make_picker(out, llm, True, ledger, shops)   # every part looked up live (a replay reads its own)
    subs = SL.run(ctx, bd["items"])

    stage(ledger, "housing", "enclosure and frame in CadQuery")
    info = HS.build(ctx, subs, llm, out / "cad")
    fx = next((s for s in subs if s["block"] == "fixings"), None)
    if fx and info.get("pullout_n"):
        SL.size_fixings(ctx, fx, info["pullout_n"])

    stage(ledger, "review", "geometry checks and the vision review")
    RV.check(ctx, info, subs)
    from . import vib as VB
    VB.check(ctx, info, subs)                     # stiffness near a vibration source (rules/vibration.json)
    renders = RV.render(info, out / "renders")
    design.files.update({f"render_{k}": v for k, v in renders.items()})
    RV.vision(ctx, llm, renders)

    pp = EL.plan(subs)
    from . import erc as ERC
    erc = ERC.check(ctx, subs, pp)                 # the electrical rule check (rules/electrical.json)
    _bom(design, subs, info, ctx)
    design.parts = {s["name"]: [{k: p[k] for k in ("role", "id", "name", "qty", "unit_price", "why")} for p in s["parts"]]
                    for s in subs}
    design.numbers.update({"subassemblies": {s["name"]: s["numbers"] for s in subs},
                           "breakdown_items": [{"name": s["name"], "block": s["block"]} for s in subs],
                           "assumptions": ctx.assumptions, "not_grounded": ctx.not_grounded,
                           "layout": {k: v for k, v in info["layout"].items()}, "pins": pp,
                           "printed": [{k: v for k, v in p.items() if k != "shape"} for p in info["parts"]],
                           "learned_used": sorted(getattr(ledger, "learned_used", set()))})
    reqs = RQ.evaluate(design, subs, info)
    design.numbers["requirements"] = reqs
    unmet = [r for r in reqs if not r["ok"] and "gap" not in r]
    if unmet:
        L = ["# Requirements not met", "", "Benchwright built the closest design it could and says which stated "
             "requirement it misses, by how much and why. The full table is in the project report.", "",
             "| ID | Requirement | Rule | Measured | What decides it |", "|---|---|---|---|---|"]
        L += [f"| {r['id']} | {r['label']} | {r['rule']} | {r['measured'] if r['measured'] is not None else 'not measured'} "
              f"| {r['by']} |" for r in unmet]
        L += ["", "Checks that failed:", ""] + [f"- {c.id}: {c.message}" for c in design.failed] + [""]
        (out / "requirements_not_met.md").write_text("\n".join(L), encoding="utf-8")
        design.files["requirements_not_met"] = str(out / "requirements_not_met.md")
    unpriced = [b.name for b in design.bom if "price not found" in b.note]
    design.numbers["unpriced"] = unpriced
    ledger.emit("requirements_trace", rows=[{k: r.get(k) for k in ("id", "label", "ok", "measured", "gap")}
                                            for r in reqs])

    stage(ledger, "package", "report, build book, wiring, firmware")
    from . import outputs as GO
    GO.write_all(design, ctx, bd, pf, subs, info, pp, ledger, out)
    GO.parts_md(design, subs, out / "parts.md", getattr(ctx, "fit", None))
    design.numbers["fit"] = getattr(ctx, "fit", [])
    design.files["parts"] = str(out / "parts.md")
    from . import fcconfig as FC
    fcw = FC.write(ctx, subs, out)
    if fcw:
        design.files.update({"firmware": fcw["file"], "firmware_setup": fcw["setup"]})
        ledger.emit("note", msg=f"flight controller settings for {fcw['firmware']}: {fcw['settings']} settings")
    design.numbers["erc"] = erc
    from . import verify as VF                     # every stage for every sub-assembly: the hardware CI gates
    vr = VF.run(design, ctx, subs, info, pp, erc, out)
    ledger.emit("verification", verified=vr["verified"], table=vr["table"])
    ledger.emit("done", seconds=round(time.time() - t0, 1), cost_usd=design.cost(),
                failed=[c.id for c in design.failed], unmet=[r["id"] for r in reqs if not r["ok"] and "gap" not in r], files=design.files)
    from .. import trace as TR
    TR.write(ledger.events, out)
    save(design, ledger, out, {"breakdown": [{k: v for k, v in i.items()} for i in bd["items"]],
                               "parts_functions": pf["rows"]})
    (out / "events.jsonl").write_text("\n".join(json.dumps(e, default=str) for e in ledger.events) + "\n",
                                      encoding="utf-8")
    pk = GO.package(design, ledger.events, out)
    ledger.emit("package", dir=str(pk["dir"]), zip=str(pk["zip"]))
    return design, ledger, {"chosen": design, "subs": subs, "info": info, "breakdown": bd}
