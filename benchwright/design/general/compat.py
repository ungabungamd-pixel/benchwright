"""Bought parts that fit each other: the plug on the battery and on the speed controller, the mount pattern of a
board and its stack, a pack's voltage and what each board is rated for, a radio's protocol and band, a supply's output
and a board's input range. The rules are data (rules/compat.json). Two picks that do not fit are fixed by buying one
of them again with the other's value as one more requirement (the block's own requirements and checks still apply),
then by an adapter where the rule allows one. A value neither listing states is reported as not shown."""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

from ...picker import Listing, Req
from ...picker import extract as X

RULES = Path(__file__).resolve().parents[2] / "rules" / "compat.json"
TOL = 0.03                      # numbers within 3% are the same value (30 vs 30.5 mm stacks are aliased already)


def rules() -> list[dict]:
    return json.loads(RULES.read_text(encoding="utf-8"))["rules"]


def values(pk, key: str) -> list:
    """What a pick's listing (or its proof from another listing of the same product) states for a spec: a list of
    numbers, or of words."""
    if pk is None or not pk.listing:
        return []
    v = X.read(Listing.from_dict(pk.listing)).get(key)            # everything its own listing states
    if v is not None and v.v is not None:
        return [x for x in (v.v if isinstance(v.v, list) else [v.v]) if x is not None]
    for r in pk.proof or []:                                       # else what another listing of it states
        if r.get("key") == key and r.get("ok") and (r.get("vals") or r.get("num") is not None):
            return [x for x in (r.get("vals") or [r["num"]]) if x is not None]
    return []


def _same(x, y) -> bool:
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return abs(x - y) <= TOL * max(abs(x), abs(y), 1e-9)
    return str(x).lower() == str(y).lower()


def _keys(side: dict) -> list[str]:
    k = side["key"]
    return k if isinstance(k, list) else [k]


def _vals(pk, side: dict) -> list:
    ks = _keys(side)
    if len(ks) == 1:
        return values(pk, ks[0])
    lo, hi = values(pk, ks[0]), values(pk, ks[1])           # a range stated as two specs
    return [min(lo), max(hi)] if lo and hi else []


def relate(op: str, av: list, bv: list) -> bool:
    nums = lambda xs: [x for x in xs if isinstance(x, (int, float))]
    if op == "share":
        return any(_same(x, y) for x in av for y in bv)
    a, b = nums(av), nums(bv)
    if op == "le":
        return bool(a and b) and min(a) <= max(b) * (1 + 1e-9)
    if op == "ge":
        return bool(a and b) and max(a) >= max(b) * (1 - 1e-9)
    if op == "within":
        return bool(a and len(b) == 2) and any(b[0] <= x <= b[1] for x in a)
    raise ValueError(op)


def requirement(rule: dict, side: str, other: list) -> list[Req]:
    """The requirement(s) that make the part on `side` fit the other part's stated values."""
    op, me = rule["op"], rule[side]
    ks = _keys(me)
    nums = [x for x in other if isinstance(x, (int, float))]
    why, by = rule["what"], "rules/compat.json " + rule["id"]
    if op == "share":
        words = not nums
        return [Req(ks[0], "has_any" if words else "in", sorted(set(other)) if words else sorted(set(nums)), "",
                    why, by)]
    if not nums:
        return []
    if op == "le":
        return [Req(ks[0], "<=", max(nums), "", why, by)] if side == "a" else [Req(ks[0], ">=", min(nums), "", why, by)]
    if op == "ge":
        return [Req(ks[0], ">=", max(nums), "", why, by)] if side == "a" else [Req(ks[0], "<=", max(nums), "", why, by)]
    if op == "within":
        if side == "a":
            return [Req(ks[0], "between", [nums[0], nums[-1]], "V", why, by)] if len(nums) >= 2 else []
        return [Req(ks[0], "<=", min(nums), "V", why, by), Req(ks[1], ">=", max(nums), "V", why, by)]
    return []


def _adapter_bridges(slots: list[dict], av: list, bv: list) -> dict | None:
    for s in slots:
        if s["role"] == "adapter" and s["pk"] is not None and s["pk"].listing:
            got = values(s["pk"], "connector")
            if any(_same(x, y) for x in got for y in av) and any(_same(x, y) for x in got for y in bv):
                return s
    return None


def fit(ctx, slots: list[dict], record: bool = False) -> list[dict]:
    """Check every rule over the picked parts and fix what does not fit. A slot is {"role", "pk", "set"}: set(new_pick)
    puts a re-picked part in place (the caller's dict or BOM line). Returns one result per pair of parts checked."""
    results = []
    for rule in rules():
        for sa in [s for s in slots if re.search(rule["a"]["roles"], s["role"])]:
            for sb in [s for s in slots if s is not sa and re.search(rule["b"]["roles"], s["role"])]:
                if not (sa["pk"] is not None and sa["pk"].listing and sb["pk"] is not None and sb["pk"].listing):
                    continue
                r = _one(ctx, rule, sa, sb, slots)
                if r is not None:
                    results.append(r)
    if record:
        _record(ctx, results)
    return results


def _name(pk) -> str:
    return f"{pk.listing.get('title', '')[:70]} ({pk.listing.get('shop', '')})"


def _one(ctx, rule, sa, sb, slots) -> dict:
    av, bv = _vals(sa["pk"], rule["a"]), _vals(sb["pk"], rule["b"])
    sides = rule.get("only_if_stated") or []
    if any(not (av if s == "a" else bv) for s in (sides if isinstance(sides, list) else [sides])):
        return None                                    # a limit the part may state; when it does not, nothing to fit
    res = {"rule": rule["id"], "what": rule["what"], "a": sa["role"], "b": sb["role"], "a_part": _name(sa["pk"]),
           "b_part": _name(sb["pk"]), "a_values": av, "b_values": bv, "key": rule["a"]["key"]}
    if av and bv and relate(rule["op"], av, bv):
        return res | {"status": "fits"}
    if rule["op"] == "share" and rule.get("adapter") and av and bv:
        ad = _adapter_bridges(slots, av, bv)
        if ad is not None:
            return res | {"status": "fits", "note": "through " + _name(ad["pk"])}
    # buy one side again with the other side's value as one more requirement
    for side in rule["repick"]:
        me, other = (sa, bv) if side == "a" else (sb, av)
        if not other:
            continue                                   # nothing stated on the other side to fit to
        new = rebuy(ctx, me["pk"], requirement(rule, side, other))
        if new is None:
            continue
        nv = _vals(new, rule[side])
        if not (relate(rule["op"], nv, bv) if side == "a" else relate(rule["op"], av, nv)):
            continue                                   # the re-pick does not state a fitting value either
        before = _name(me["pk"])
        same = new.listing.get("url") == me["pk"].listing.get("url")
        me["set"](new)
        me["pk"] = new
        ctx.ledger.emit("note", msg=f"fit {rule['id']}: {me['role']} {before} -> {_name(new)}")
        av2, bv2 = _vals(sa["pk"], rule["a"]), _vals(sb["pk"], rule["b"])
        return res | {"status": "fits", "a_part": _name(sa["pk"]), "b_part": _name(sb["pk"]), "a_values": av2,
                      "b_values": bv2, "note": (f"another listing of the same {me['role']} states it" if same else
                                                f"the {me['role']} was bought again to fit (was {before})")}
    if rule["op"] == "share" and rule.get("adapter") and av and bv:
        ad = buy_adapter(ctx, rule, sa, sb, av, bv, slots)
        if ad is not None:
            return res | {"status": "fits", "note": "through " + _name(ad)}
    if not av or not bv:
        missing = [r for r, v in ((sa["role"], av), (sb["role"], bv)) if not v]
        return res | {"status": "not shown",
                      "note": " and ".join(missing) + " listing does not state its " + str(rule["a"]["key"]).strip("[]'")
                      + "; check it matches before buying"}
    return res | {"status": "does not fit", "note": "no listing that fits was found, and no adapter"}


def rebuy(ctx, pk, extra_reqs: list[Req]):
    """The same purchase as before (same requirement set, same block checks, same shops) with more requirements;
    None when nothing passes them all."""
    b = getattr(ctx, "bought", {}).get(id(pk))
    if b is None or not extra_reqs:
        return None
    rs = dataclasses.replace(b["rs"], reqs=list(b["rs"].reqs) + list(extra_reqs),
                             alt_queries=list(b["rs"].alt_queries))
    old = ctx.pick_sources
    ctx.pick_sources = b["sources"]
    try:
        new = ctx.buy(b["sub"], rs, b["extra"])
    finally:
        ctx.pick_sources = old
    return new if new.listing and new.status == "verified" else None


def buy_adapter(ctx, rule, sa, sb, av, bv, slots):
    from ...picker import ReqSet
    a, b = str(av[0]), str(bv[0])
    rs = ReqSet("adapter", f"{a} to {b} adapter",
                [Req("connector", "has_any", [a], "", f"takes the {sa['role']}'s {a.upper()} plug", "rules/compat.json"),
                 Req("connector", "has_any", [b], "", f"plugs into the {sb['role']}'s {b.upper()} plug",
                     "rules/compat.json")],
                qty=1, does=f"joins the {sa['role']}'s {a.upper()} plug to the {sb['role']}'s {b.upper()}",
                alt_queries=[f"{a} {b} adapter cable", f"{b} to {a} adapter"])
    pk = ctx.buy(sa.get("sub"), rs)
    if not (pk.listing and pk.status == "verified"):
        return None
    slots.append({"role": "adapter", "pk": pk, "set": lambda new: None, "added": True, "sub": sa.get("sub")})
    if sa.get("add"):
        sa["add"](pk)
    return pk


def _record(ctx, results):
    for i, r in enumerate(results, 1):
        tag = re.sub(r"[^A-Z0-9]+", "-", r["rule"].upper())
        ok = r["status"] == "fits"
        sev = "warn" if r["status"] == "not shown" else "error"
        detail = (f"{r['what']}: {r['a']} {r['a_values'] or 'not stated'} / {r['b']} {r['b_values'] or 'not stated'}"
                  + (f" ({r['note']})" if r.get("note") else ""))
        ctx.design.check(f"SEL-FIT-{tag}-{i}", ok, detail, "selection", severity=sev)
    ctx.fit = results


def build_slots(ctx) -> list[dict]:
    """Every bought part in the build as a slot whose set() swaps its BOM line for the re-picked part."""
    from .select import add_pick
    slots = []
    for b in getattr(ctx, "bought", {}).values():
        if b.get("line") is None:                 # a part a sizer bought through live.choose: its line holds the pick
            for s in getattr(ctx, "subs", []) or []:
                for ln in s["parts"]:
                    if (ln.get("record") or {}).get("_pk") is b["pk"]:
                        b.update({"line": ln, "sub": s, "inside": ln in s.get("inside", []),
                                  "to_run": ln.get("to_run", False)})
        line, sub = b.get("line"), b.get("sub")
        if line is None or sub is None or line not in sub["parts"]:
            continue

        def setter(new, b=b):
            sub, old = b["sub"], b["line"]
            i = sub["parts"].index(old)
            sub["parts"].remove(old)
            if old in sub.get("inside", []):
                sub["inside"].remove(old)
            nl = add_pick(ctx, sub, new, b.get("inside", False), b.get("to_run", False))
            sub["parts"].remove(nl)
            sub["parts"].insert(i, nl)

        def adder(pk, b=b):
            add_pick(ctx, b["sub"], pk)
        slots.append({"role": b["rs"].role, "pk": b["pk"], "set": setter, "add": adder, "sub": sub})
    return slots
