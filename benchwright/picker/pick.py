"""Turn a requirement set into one specific product, with the proof for every requirement.

1. Search each source once (cached). A result whose title already states a value that fails a requirement is set
   aside without opening its page.
2. Read each remaining listing's stated specs (extract.py) and check every requirement: a spec the listing does not
   state fails ("not stated"), never guessed.
3. For a listing that fails only on unstated specs, look for other listings of the same product (same maker and
   model words) and take the missing values from them, naming that listing as the source.
4. Extra checks the block supplies (a calculator run on the listing's values, e.g. thrust at full throttle) add proof
   rows the same way.
5. Choose: passes every requirement, then in stock, then the lowest total for the quantity (whole packs, plus
   shipping when the shop states it), then the most requirements proved, then shop name and URL.

No listing passes: the pick is "generic, unverified", says which requirement failed at which shop, and the design
goes on.
"""
from __future__ import annotations

import math
import re
from typing import Callable

from . import extract as X
from .cache import Cache
from .model import Listing, Pick, Req, ReqSet, Value

TOL = 1e-6
PROOF_SEARCHES = 4          # searches for other listings of the same product, per part


def check(req: Req, val: Value | None) -> tuple[bool, str]:
    """(ok, note). A list value (variants) passes when one variant passes; the note names it."""
    if val is None:
        return False, "not stated"
    v = val.v
    if req.op in ("has_any", "has_all", "in") and (isinstance(v, list) and v and isinstance(v[0], str)
                                                   or isinstance(v, str)):
        got = {str(x).lower() for x in (v if isinstance(v, list) else [v])}
        want = {str(x).lower() for x in req.value}
        ok = bool(got & want) if req.op in ("has_any", "in") else want <= got
        return ok, ", ".join(sorted(got))
    nums = X.number(val)
    if not nums:
        return False, f"stated as {v!r}, not a number"

    def one(x: float) -> bool:
        if req.op == ">=":
            return x >= req.value - TOL * max(1, abs(req.value))
        if req.op == "<=":
            return x <= req.value + TOL * max(1, abs(req.value))
        if req.op == "between":
            return req.value[0] - TOL <= x <= req.value[1] + TOL
        if req.op == "==":
            return abs(x - req.value) <= max(TOL, 1e-3 * abs(req.value))
        if req.op == "in":
            return any(abs(x - float(a)) <= max(TOL, 1e-3 * abs(float(a))) for a in req.value)
        raise ValueError(f"unknown op {req.op}")
    passing = [x for x in nums if one(x)]
    if not passing:
        return False, ", ".join(f"{x:g}" for x in nums)
    if len(nums) > 1:
        return True, f"choose the {passing[0]:g} option (listed: {', '.join(f'{x:g}' for x in nums)})"
    return True, f"{nums[0]:g}"


def _title_rejects(rs: ReqSet, title: str) -> list[str]:
    specs = X.read(Listing(shop="", url="", title=title))
    out = []
    for r in rs.reqs:
        if r.must and r.key in specs:
            ok, note = check(r, specs[r.key])
            if not ok:
                out.append(f"{r.text()}: title states {note}")
    return out


MODEL_STOP = {"motor", "brushless", "fpv", "drone", "for", "with", "and", "the", "racing", "freestyle", "quadcopter",
              "rc", "inch", "new", "pcs", "set", "pack", "version", "edition", "series", "black", "red", "blue"}


def model_words(listing: Listing) -> list[str]:
    """Words that name this exact product: the maker, then tokens that carry digits or capitals ("XING2", "2207",
    "1750KV", "H743")."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9.\-]*", listing.title or "")
    out = []
    brand = (listing.brand or "").strip()
    if brand and brand.lower() not in ("generic", "unbranded"):
        out.append(brand.split()[0])
    for w in words:
        lw = w.lower()
        if lw in MODEL_STOP or len(lw) < 3:
            continue
        if re.search(r"\d", w) or (w[0].isupper() and w[1:].isupper()):
            if lw not in (x.lower() for x in out):
                out.append(w)
    return out[:5]


def same_product(a: Listing, b: Listing) -> bool:
    wa = [w.lower() for w in model_words(a)]
    tb = (b.title + " " + b.brand).lower()
    hits = [w for w in wa if w in tb]
    return len(wa) >= 2 and len(hits) >= max(2, len(wa) - 1)


def evaluate(rs: ReqSet, L: Listing, specs: dict, extra: Callable | None) -> list[dict]:
    rows = []
    for r in rs.reqs:
        val = specs.get(r.key)
        ok, note = check(r, val)
        rows.append({"req": r.text(), "key": r.key, "must": r.must, "ok": ok, "value": note,
                     "field": val.field if val else "", "text": val.text if val else "",
                     "listing": (val.listing or L.url) if val else "", "why": r.why, "by": r.by})
    if extra is not None:
        for row in extra(L, specs) or []:
            rows.append(row)
    return rows


class Picker:
    def __init__(self, sources: list, cache: Cache, ledger=None, proof_source=None):
        self.sources, self.cache, self.ledger = sources, cache, ledger
        self.proof_source = proof_source           # the source searched for other listings of the same product

    def _emit(self, kind: str, **kw) -> None:
        if self.ledger is not None:
            self.ledger.emit(kind, **kw)

    def _search(self, src, query: str) -> list[dict] | None:
        hit = self.cache.get(src.name, "search", query)
        if hit is not None:
            return hit
        if not self.cache.online:
            return None
        try:
            res = src.search(query)
        except Exception as e:
            self._emit("note", msg=f"{src.name}: search for {query!r} failed ({type(e).__name__}: {str(e)[:120]})")
            return None
        self.cache.put(src.name, "search", query, res)
        return res

    def _item(self, src, summary: dict) -> dict | None:
        if not hasattr(src, "item"):
            return summary                          # the search already gave the whole listing
        hit = self.cache.get(src.name, "item", summary["item_id"])
        if hit is not None:
            return hit
        if not self.cache.online:
            return None
        try:
            d = src.item(summary["item_id"])
        except Exception as e:
            self._emit("note", msg=f"{src.name}: product page {summary['item_id']} failed ({type(e).__name__})")
            return None
        self.cache.put(src.name, "item", summary["item_id"], d)
        return d

    def _fill_from_same_product(self, rs: ReqSet, L: Listing, specs: dict) -> list[str]:
        """Missing specs from other listings of the same product (the proof source), named as their source."""
        missing = [r.key for r in rs.reqs if r.key not in specs]
        if not missing or self.proof_source is None:
            return []
        q = " ".join(model_words(L))
        if len(q.split()) < 2:
            return []
        res = self._search(self.proof_source, q) or []
        used = []
        for d in res:
            other = Listing.from_dict(d)
            if other.url == L.url or not same_product(L, other):
                continue
            o = X.read(other)
            for k in list(missing):
                if k in o:
                    v = o[k]
                    specs[k] = Value(v.v, f"{other.shop}: {v.field}", v.text, listing=other.url)
                    missing.remove(k)
                    used.append(other.url)
            if not missing:
                break
        return sorted(set(used))

    def pick(self, rs: ReqSet, extra: Callable | None = None, sources: list | None = None) -> Pick:
        screened, searched, cands = [], [], []
        for src in (self.sources if sources is None else sources):
            for q in [rs.query] + list(rs.alt_queries[:2]):
                res = self._search(src, q)
                searched.append({"shop": src.name, "query": q, "results": None if res is None else len(res)})
                if not res:
                    continue
                opened = 0
                for s in res:
                    rej = _title_rejects(rs, s.get("title", ""))
                    if rej:
                        screened.append({"shop": src.name, "title": s.get("title"), "url": s.get("url"),
                                         "price": s.get("price_usd"), "ok": False, "failed": rej})
                        continue
                    if hasattr(src, "item") and opened >= rs.max_items:
                        break                        # page reads are paced; a search result needs no page read
                    if any(c[0].url == s.get("url") for c in cands):
                        continue
                    d = self._item(src, s)
                    opened += 1
                    if d is None:
                        continue
                    L = Listing.from_dict(d)
                    specs = X.read(L)
                    cands.append((L, specs, d))
                if hasattr(src, "item") and res and cands:
                    break                            # one search per part at a paced source
        rows_by = []
        proofs_left = PROOF_SEARCHES
        # the cheapest candidates first, so the proof searches (a few per part) go where they can win
        for L, specs, d in sorted(cands, key=lambda c: (c[0].price_usd is None, c[0].price_usd or 0, c[0].url)):
            rows = evaluate(rs, L, specs, extra)
            if proofs_left > 0 and any(not r["ok"] and r["value"] == "not stated" for r in rows if r["must"]) and \
                    all(r["ok"] or r["value"] == "not stated" for r in rows if r["must"]):
                proofs_left -= 1
                used = self._fill_from_same_product(rs, L, specs)
                if used:
                    rows = evaluate(rs, L, specs, extra)
            rows_by.append((L, d, rows))
        passing = []
        for L, d, rows in rows_by:
            failed = [f"{r['req']}: {r['value']}" for r in rows if r["must"] and not r["ok"]]
            usable = L.price_usd is not None and L.in_stock is not False and \
                not any(c for c in (d.get("condition") or []) if c not in ("new",))
            if not failed and not usable:
                failed.append("no price" if L.price_usd is None else "out of stock" if L.in_stock is False
                              else "not sold new")
            screened.append({"shop": L.shop, "title": L.title, "url": L.url, "price": L.price_usd,
                             "ok": not failed, "failed": failed})
            if not failed:
                passing.append((L, d, rows))
        pk = Pick(role=rs.role, reqset=rs.to_dict(), listing=None, proof=[], qty=rs.qty, screened=screened,
                  searched=searched)
        if not passing:
            pk.status = "generic, unverified"
            by_req: dict[str, list[str]] = {}
            for s in screened:
                for f in s.get("failed") or []:
                    by_req.setdefault(f.split(":")[0], []).append(s["shop"])
            pk.notes.append("no listing proved every requirement" + (
                "; " + "; ".join(f"{k} failed at {', '.join(sorted(set(v))[:4])}" for k, v in by_req.items())
                if by_req else ("; no source answered" if not cands else "")))
            self._emit("pick", role=rs.role, status=pk.status, searched=searched, candidates=len(cands))
            return pk

        def total(item):
            L = item[0]
            pack = int(max(X.number(X.read(Listing(shop="", url="", title=L.title)).get("pack_qty")) or [1]))
            packs = math.ceil(rs.qty / pack)
            return packs * (L.price_usd + (L.shipping_usd or 0.0)), packs
        ranked = sorted(passing, key=lambda it: (0 if it[0].in_stock is True else 1, round(total(it)[0], 2),
                                                 -sum(1 for r in it[2] if r["ok"]), it[0].shop, it[0].url))
        L, d, rows = ranked[0]
        t, packs = total(ranked[0])
        pk.listing, pk.proof, pk.packs, pk.unit_price, pk.total = d, rows, packs, L.price_usd, round(t, 2)
        if L.shipping_usd is None:
            pk.notes.append("shipping not stated by the shop: added at checkout")
        for r in rows:
            if r["ok"] and str(r["value"]).startswith("choose the"):
                pk.notes.append(f"{r['key']}: {r['value']}")
        self._emit("pick", role=rs.role, status=pk.status, shop=L.shop, title=L.title, price=L.price_usd,
                   packs=packs, total=pk.total, url=L.url, candidates=len(cands), passed=len(passing))
        return pk
