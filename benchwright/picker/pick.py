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
   shipping when the shop states it), then the most requirements proved, then shop name and URL. Then one cart
   (rules/shops.json): the preferred shop's passing listing is bought unless another shop saves more than $10 on
   the part, or the preferred shop's delivery is more than two weeks away.

No listing passes: the pick is "generic, unverified", says which requirement failed at which shop, and the design
goes on.
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable

from . import extract as X
from .cache import Cache
from .model import Listing, Pick, Req, ReqSet, Value, product_name

TOL = 1e-6
PROOF_SEARCHES = 8          # searches for other listings of the same product, per part per source
PROOF_PAGES = 2             # product pages read per proof search at a paced source


SHOPS = Path(__file__).resolve().parents[1] / "rules" / "shops.json"
_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}


@lru_cache(maxsize=1)
def shop_rules() -> dict:
    return json.loads(SHOPS.read_text(encoding="utf-8"))


def lead_days(L: Listing) -> int | None:
    """Days from reading the page to the latest date of the first delivery estimate it states ("FREE delivery
    Sunday, December 6", "December 17 - 24"), or None when it states none."""
    text = str((L.fields or {}).get("Delivery") or "")
    m = re.search(r"\b(" + "|".join(_MONTHS) + r")\s+(\d{1,2})(?:\s*-\s*(?:(" + "|".join(_MONTHS) + r")\s+)?(\d{1,2}))?",
                  text, re.I)
    if not m or not L.read_at:
        return None
    try:
        read = datetime.fromisoformat(L.read_at.replace("Z", "+00:00")).date()
    except ValueError:
        return None
    month = _MONTHS[(m.group(3) or m.group(1)).lower()]
    day = int(m.group(4) or m.group(2))
    year = read.year + (1 if month < read.month else 0)        # a December read, a January delivery
    try:
        return (date(year, month, day) - read).days
    except ValueError:
        return None


def shop_country(item, rules: dict | None = None) -> str | None:
    """The country a shop sells from, by its web address (rules/shops.json country_domains: "fpvfaster.com.au" is
    Australia), or None for one in the buyer's country or whose address names no country (".com")."""
    r = shop_rules() if rules is None else rules
    doms = r.get("country_domains") or {}
    if not doms or not r.get("buyer_country"):
        return None
    L, d = item[0], (item[1] if len(item) > 1 and isinstance(item[1], dict) else {})
    for url in (d.get("seller_url") or "", L.url or ""):
        host = re.sub(r"^[a-z]+://", "", url.lower()).split("/")[0].split(":")[0]
        if not host:
            continue
        for suffix in sorted(doms, key=len, reverse=True):          # "com.au" before "au"
            if host.endswith("." + suffix):
                return doms[suffix]
        return None
    return None


def prefer_one_cart(ranked: list, cost: Callable, rules: dict | None = None,
                    cart: list | tuple = ()) -> tuple[list, str]:
    """rules/shops.json (or the rules a recorded run was made with): the preferred shop's passing listing comes first
    unless another shop saves more than switch_saving_usd on this part, or the preferred shop's delivery is more than
    long_lead_days away. With cart_shops, a shop the build already buys from counts as preferred too. No preferred
    shop: the cheapest wins."""
    r = shop_rules() if rules is None else rules
    pref = r.get("prefer") or ""
    if not ranked or not pref:
        return ranked, ""
    prefs = [pref] + ([s for s in cart if s != pref] if r.get("cart_shops") else [])
    best = ranked[0]
    if best[0].shop in prefs:
        return ranked, ""
    mine = [it for it in ranked if it[0].shop in prefs and it[0].in_stock is not False
            and (shop_country(it, r) is None or shop_country(best, r) is not None)]
    if not mine:
        return ranked, ""
    p = mine[0]
    name = p[0].shop if p[0].shop == pref else f"{p[0].shop} (already in this build's cart)"
    days = lead_days(p[0])
    saving = cost(p) - cost(best)
    if days is not None and days > r["long_lead_days"]:
        return ranked, (f"{best[0].shop} over {p[0].shop}: {p[0].shop}'s listing arrives in {days} days "
                        f"(more than {r['long_lead_days']})")
    if saving > r["switch_saving_usd"]:
        return ranked, (f"{best[0].shop} over {p[0].shop}: ${saving:.2f} less "
                        f"(more than ${r['switch_saving_usd']:.0f})")
    return [p] + [it for it in ranked if it is not p], (
        f"{name}, for one cart: {best[0].shop} was ${saving:.2f} less (under ${r['switch_saving_usd']:.0f})"
        if saving > 0 else "")


def check(req: Req, val: Value | None) -> tuple[bool, str]:
    """(ok, note). A list value (variants) passes when one variant passes; the note names it."""
    if val is None:
        return (True, "none named") if req.op == "has_none" else (False, "not stated")
    v = val.v
    if req.op == "stated":                       # a value a block's own check reads: it must be on the listing
        return True, ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    if req.op in ("has_any", "has_all", "has_none", "in") and (isinstance(v, list) and v and isinstance(v[0], str)
                                                   or isinstance(v, str)):
        got = {str(x).lower() for x in (v if isinstance(v, list) else [v])}
        want = {str(x).lower() for x in req.value}
        ok = (bool(got & want) if req.op in ("has_any", "in") else not (got & want) if req.op == "has_none"
              else want <= got)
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


def proven(pk, key: str):
    """The number a pick's proof gives for a spec (from its own listing or another listing of the same product),
    else what its own listing states; None when neither states it."""
    rows = pk.proof if pk is not None else []
    own = next((r for r in rows if r.get("key") == key and r.get("num") is not None), None)
    v = [x for x in (own.get("vals") or []) if isinstance(x, (int, float))] if own else []
    if not own and pk is not None and pk.listing:
        v = X.number(X.read(Listing.from_dict(pk.listing)).get(key))
    chose = lambda r: r.get("ok") and r.get("chooses")
    if own and chose(own):
        return own["num"]                                   # this requirement chose the variant
    if len(v) > 1:
        # a spec listed once per variant follows the variant another requirement chose ("choose the 3300 option":
        # the 3300 mAh pack's weight, not the first one listed)
        for r in rows:
            vals = [x for x in (r.get("vals") or []) if isinstance(x, (int, float))]
            if r is not own and chose(r) and len(vals) == len(v) and r.get("num") in vals:
                return v[vals.index(r["num"])]
        if key == "mass_g":
            return max(v)                                   # no variant chosen: the heaviest, for the mass budget
    if own:
        return own["num"]
    return v[0] if v else None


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
        # digits ("2207", "X10"), all capitals ("XING"), or a capital after a small letter, the way makers write
        # their names ("DarwinFPV", "iFlight", "RadioMaster")
        if re.search(r"\d", w) or (w[0].isupper() and w[1:].isupper()) or re.search(r"[a-z][A-Z]", w):
            if lw not in (x.lower() for x in out):
                out.append(w)
    return out[:5]


COMMODITY = re.compile(
    # chip and standard part names many different products are built on: they never identify one product
    r"^(?:ws28\d\d\w*|sk68\d\d\w*|apa10\d|hx711|tp4056|lm2596\w*|mt3608|xl\d{4}|mini560|a4988|drv\d{4}\w*|tmc\d{4}\w*|"
    r"uln2003|l298n?|tb6612\w*|bme\d{3}|bmp\d{3}|sht\d\w*|aht\d\d|dht\d\d|ds18b20|ds3231|ds1307|ssd1306|sh1106|"
    r"vl53l\dx?|hc-?sr04|mpu-?\d{4}|ina2\d\d|ads1\d{3}|esp32\w*|esp8266|rp2040|atmega\w*|stm32\w*|ov\d{4}|imx\d{3}|"
    r"28byj-?48|nema-?\d\d|\d{3,4}zz|\d{3,4}-?2rs|gt2|2gt|2020|2040|m\d|rgb|led|leds|usb|usb-c|dc|ac|i2c|iic|spi|uart|"
    r"\d+(?:\.\d+)?(?:v|a|w|mah|mm|cm|kg|g|pcs|pc|kv|mhz|ghz|db|rpm)|\d+x\d+(?:mm)?)$", re.I)


SPEC_WORDS = re.compile(
    # ratings and standards many products share: they say what a product does, never which product it is
    r"^(?:\d+(?:-\d+)?s|dshot\d*|blheli\w*|bluejay|am32|escs?|lihv|lipo|li-?ion|lifepo4|nimh|"
    r"\d+(?:\.\d+)?x\d+(?:\.\d+)?(?:mm)?|\d+-?in-?1|pwm|oled|lcd|tft|ips|fpv|hd|4k|\d{3,4}p|ac|dc|ul|ce|fcc)$", re.I)


SOLD_BY_LENGTH = re.compile(r"\b(?:sold|priced|price|price is|charged)\s+(?:by|per)\s+(?:the\s+)?(?:(meter|metre|m)|(foot|feet|ft)|"
                            r"(yard|yd))\b|\(\s*per\s+(?:(meter|metre)|(foot|ft))\s*\)", re.I)


def sold_by_length_mm(L: Listing) -> tuple[float, str] | None:
    """The length one unit of a listing sold by length is ("sold per METER" -> 1000 mm), with the words that say so;
    None for a listing sold by the piece. Ordering 1 of a per-metre belt gets 1 m, whatever length its description
    uses as an example."""
    texts = [("title", L.title or "")] + [(k, str(v)) for k, v in (L.fields or {}).items()
                                           if k.lower().startswith(("description", "about", "product description"))]
    for field, text in texts:
        m = SOLD_BY_LENGTH.search(text)
        if m:
            unit = 1000.0 if (m.group(1) or m.group(4)) else 304.8 if (m.group(2) or m.group(5)) else 914.4
            return unit, f"{field}: {text[max(0, m.start() - 20):m.end() + 20].strip()}"
    return None


def _per_length(rs: ReqSet, L: Listing, specs: dict) -> int:
    """For a listing sold by length: the length the build gets is whole units of it, so its length spec is that,
    and the number of units to order is enough for the longest length requirement. 1 for anything else."""
    sold = sold_by_length_mm(L)
    if not sold:
        return 1
    unit, words = sold
    if not words.startswith("title"):
        # only the description says it is sold by length: whether the price is for a metre, a cut or a sample
        # variant is not known, so the listing states no length the build can count on
        specs.pop("length_mm", None)
        return 1
    need = max([float(r.value) for r in rs.reqs if r.key == "length_mm" and r.op in (">=", ">")
                and isinstance(r.value, (int, float))] or [unit])
    units = max(1, math.ceil(round(need / unit, 6)))
    specs["length_mm"] = Value(units * unit, "sold by length", f"{units} x {unit:g} mm ({words[:100]})")
    return units


def same_product(a: Listing, b: Listing) -> bool:
    """Two listings of one product: they share its maker and model words, and every model number one names (a word
    with a digit, "E625", "KO50A") is in the other. Ratings many products share ("3-6S", "Dshot600") never count."""
    wa = [w.lower() for w in model_words(a) if not COMMODITY.match(w) and not SPEC_WORDS.match(w)]
    tb = (b.title + " " + b.brand).lower()
    hits = [w for w in wa if w in tb]
    if not (len(wa) >= 2 and len(hits) >= max(2, len(wa) - 1)):
        return False
    if any(re.search(r"\d", w) and w not in tb for w in wa):
        return False                                     # a different model number is a different product
    wb = [w.lower() for w in model_words(b) if not COMMODITY.match(w) and not SPEC_WORDS.match(w)]
    ta = (a.title + " " + a.brand).lower()
    if any(re.search(r"\d", w) and w not in ta for w in wb):
        return False
    # the same kind of product too: a frame's values never come from the complete drone built on it
    ka = (X.read(Listing(shop="", url="", title=a.title)).get("product") or Value([], "", "")).v or []
    kb = (X.read(Listing(shop="", url="", title=b.title)).get("product") or Value([], "", "")).v or []
    ka, kb = set(ka if isinstance(ka, list) else [ka]), set(kb if isinstance(kb, list) else [kb])
    return not ka or bool(ka & kb)


# specs whose listed values are settings of the one product, switched after it arrives, not variants to pick on
# the page: a video transmitter's "25/200/400/600mW" output power
SETTINGS = {"tx_power_mw"}


def evaluate(rs: ReqSet, L: Listing, specs: dict, extra: Callable | None) -> list[dict]:
    rows = []
    for r in rs.reqs:
        val = specs.get(r.key)
        ok, note = check(r, val)
        nums = X.number(val) if val is not None else []
        good = [x for x in nums if check(Req(r.key, r.op, r.value), Value(x, "", ""))[0]] if ok else []
        setting = r.key in SETTINGS and len(nums) > 1
        if setting and ok:
            note = f"up to {max(nums):g} (set on the part: {', '.join(f'{x:g}' for x in nums)})"
        rows.append({"req": r.text(), "key": r.key, "must": r.must, "ok": ok, "value": note,
                     "num": max(good) if setting and good else (good or nums or [None])[0],
                     "chooses": not setting and bool(good) and len(good) < len(nums),   # some variants fail: this row picks one
                     "vals": (val.v if isinstance(val.v, list) else [val.v]) if val is not None else [],
                     "field": val.field if val else "",
                     "text": val.text if val else "", "listing": (val.listing or L.url) if val else "", "why": r.why,
                     "by": r.by})
    if extra is not None:
        for row in extra(L, specs) or []:
            rows.append(row)
    return rows


class Picker:
    def __init__(self, sources: list, cache: Cache, ledger=None, proof_source=None, shops: dict | None = None):
        self.sources, self.cache, self.ledger = sources, cache, ledger
        self.shops = shops                         # where to buy (rules/shops.json, or a recorded run's own)
        self.cart: list[str] = []                  # the shops this build buys from so far, in order
        self.proof_source = proof_source           # the source searched for other listings of the same product
        self.proof_sources = None                  # several, when set (the final comparison also asks Amazon)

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

    def _fill_from_same_product(self, rs: ReqSet, L: Listing, specs: dict, srcs: list) -> list[str]:
        """Missing specs from other listings of the same product (same maker and model words), named as their
        source."""
        missing = [r.key for r in rs.reqs if r.key not in specs]
        if not srcs:
            return []
        q = " ".join(model_words(L))
        if len(q.split()) < 2:
            return []
        found = []
        for src in srcs:
            res = self._search(src, q) or []
            pages = 0
            for d in res:
                if not same_product(L, Listing.from_dict({"shop": src.name, "url": d.get("url", ""),
                                                          "title": d.get("title", "")})):
                    continue
                if hasattr(src, "item"):
                    if pages >= PROOF_PAGES:
                        break
                    pages += 1
                    d = self._item(src, d)
                    if d is None:
                        continue
                found.append(d)
        used = []
        for d in found:
            other = Listing.from_dict(d)
            if other.url == L.url or not same_product(L, other):
                continue
            o = X.read(other)
            # the requirements' specs first, then anything else it states that this listing does not (a block's
            # own checks read those, such as what a frame can carry)
            for k in list(missing) + [k for k in o if k not in specs and k not in missing and k not in ("product",
                                                                                                    "pack_qty")]:
                if k in o and k not in specs:
                    v = o[k]
                    specs[k] = Value(v.v, f"{other.shop}: {v.field}", v.text, listing=other.url)
                    if k in missing:
                        missing.remove(k)
                    used.append(other.url)
        return sorted(set(used))

    def pick(self, rs: ReqSet, extra: Callable | None = None, sources: list | None = None,
             rank: Callable | None = None, alternates: int = 0) -> Pick:
        """rank(listing, specs) -> a number to choose by in place of the listing's total for the quantity: a block
        that buys a part with what it needs (a motor with its driver) ranks on the whole cost."""
        screened, searched, cands = [], [], []
        units_of: dict[str, int] = {}              # units to order of a listing sold by length (a belt per metre)
        for src in (self.sources if sources is None else sources):
            for q in [rs.query] + list(rs.alt_queries[:4]):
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
                    units_of[L.url] = _per_length(rs, L, specs)
                    cands.append((L, specs, d))
                if hasattr(src, "item") and res and cands:
                    break                            # one search per part at a paced source
        rows_by = []
        specs_of = {L.url: specs for L, specs, _ in cands}
        specs_by: dict = {}
        proofs_left = PROOF_SEARCHES
        srcs = self.proof_sources if self.proof_sources is not None else \
            ([self.proof_source] if self.proof_source is not None else [])
        evaluated = [(L, specs, d, evaluate(rs, L, specs, extra)) for L, specs, d in cands]

        def unstated(rows):
            return sum(1 for r in rows if r["must"] and not r["ok"] and r["value"] == "not stated")
        # proof searches go to the listings closest to passing: fewest unstated specs, then the cheapest
        order = sorted(evaluated, key=lambda e: (unstated(e[3]), e[0].price_usd is None, e[0].price_usd or 0,
                                                 e[0].url))
        proofed: set = set()                 # one proof search per product: its variants share it
        for L, specs, d, rows in order:
            key = " ".join(model_words(L))
            if (key in proofed or proofs_left > 0) and unstated(rows) and \
                    all(r["ok"] or r["value"] == "not stated" for r in rows if r["must"]):
                if key not in proofed:
                    proofs_left -= 1
                    proofed.add(key)
                if self._fill_from_same_product(rs, L, specs, srcs):
                    rows = evaluate(rs, L, specs, extra)
            rows_by.append((L, d, rows))
        passing = []
        for L, d, rows in rows_by:
            failed = [f"{r['req']}: {r['value']}" for r in rows if r["must"] and not r["ok"]]
            gone = bool(re.search(r"\bdiscontinued\b|\bno longer (?:available|sold|made)\b", L.title or "", re.I))
            usable = L.price_usd is not None and L.in_stock is not False and not gone and \
                not any(c for c in (d.get("condition") or []) if c not in ("new",))
            if not failed and not usable:
                failed.append("no price" if L.price_usd is None else "out of stock" if L.in_stock is False
                              else "discontinued" if gone else "not sold new")
            screened.append({"shop": L.shop, "title": L.title, "url": L.url, "price": L.price_usd,
                             "ok": not failed, "failed": failed})
            if not failed:
                passing.append((L, d, rows))
                specs_by[L.url] = specs_of.get(L.url)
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
            packs = math.ceil(rs.qty / pack) * units_of.get(L.url, 1)
            return packs * (L.price_usd + (L.shipping_usd or 0.0)), packs
        def cost(it):
            if rank is not None:
                try:
                    return round(float(rank(it[0], specs_by.get(it[0].url) or X.read(it[0]))), 2)
                except (TypeError, ValueError, KeyError, ZeroDivisionError):
                    pass
            return round(total(it)[0], 2)
        rules = shop_rules() if self.shops is None else self.shops
        # a shop in another country only when no shop in the buyer's country passes (rules/shops.json abroad_why)
        ranked = sorted(passing, key=lambda it: (0 if it[0].in_stock is True else 1,
                                                 0 if shop_country(it, rules) is None else 1, cost(it),
                                                 -sum(1 for r in it[2] if r["ok"]), it[0].shop, it[0].url))
        ranked, why_shop = prefer_one_cart(ranked, cost, rules, self.cart)
        L, d, rows = ranked[0]
        abroad = shop_country(ranked[0], rules)
        if abroad:
            why_shop = ((why_shop + "; ") if why_shop else "") + (
                f"ships from {abroad}: no shop in {rules.get('buyer_country')} sells one that passes. The price is "
                f"the shop catalog's US-dollar figure; the store may charge in its own currency, and international "
                f"shipping and any import charges are added at checkout")
        if L.shop not in self.cart:
            self.cart.append(L.shop)
        t, packs = total(ranked[0])
        pk.listing, pk.proof, pk.packs, pk.unit_price, pk.total = d, rows, packs, L.price_usd, round(t, 2)
        sp = specs_by.get(L.url) or {}
        pk.stated = {k: {"v": v.v, "field": v.field, "text": v.text, "listing": v.listing or L.url}
                     for k, v in sp.items()}
        # the next cheapest listings that also pass, for a block that closes its design once per candidate
        pk.alternates = []
        for it in ranked[1:1 + alternates]:
            t2, packs2 = total(it)
            sp2 = specs_by.get(it[0].url) or {}
            pk.alternates.append(Pick(role=rs.role, reqset=rs.to_dict(), listing=it[1], proof=it[2], qty=rs.qty,
                                      packs=packs2, unit_price=it[0].price_usd, total=round(t2, 2),
                                      stated={k: {"v": v.v, "field": v.field, "text": v.text,
                                                  "listing": v.listing or it[0].url} for k, v in sp2.items()}))
        if why_shop:
            pk.notes.append(why_shop)
        if L.shipping_usd is None:
            pk.notes.append("shipping not stated by the shop: added at checkout")
        for r in rows:
            if r["ok"] and str(r["value"]).startswith("choose the") and r.get("chooses", True):
                pk.notes.append(f"{r['key']}: {r['value']}")
        self._emit("pick", role=rs.role, status=pk.status, shop=L.shop, title=product_name(L.title), price=L.price_usd,
                   packs=packs, total=pk.total, url=L.url, candidates=len(cands), passed=len(passing))
        return pk
