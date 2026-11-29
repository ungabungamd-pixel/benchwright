"""One-time part lookups: when a design intends to buy a part its catalog does not have, look it up at shops, read
each offer's structured data, and take the cheapest offer whose stated specs pass the need. Deterministic: no model.

    need  = {"role": "level shifter", "query": "level shifter 3V 5V", "family": "misc",
             "require": [["text", "has", "3v"], ["text", "has", "5v"]]}
    offer = shop.lookup(need, project="a 3D scanner ...")

How an offer is judged:
  1. Each shop adapter returns offers with structured fields only: name, URL, price and currency, availability (from
     the shop's own JSON or the page's schema.org Product data), and the description text the shop gives.
  2. `specs_of` reads numbers out of those fields by rule (volts, amps, mAh, millimetres, a standard like Z87.1,
     a connector), each with the field it came from.
  3. `check` applies every requirement. A spec the offer does not state fails ("not shown"); it is never guessed.
  4. Among passing, in-stock, US-dollar offers the cheapest wins; ties break on the URL, so the same responses always
     give the same pick.

Every lookup's parsed result is cached under data/lookup_cache/ (the query, the URLs, prices, availability and
the parsed specs; no page text), so a rerun of the same project gives the same answer offline. Only a winning part
is written to data/found_parts.json, with the project it was found for and the rules it passed; the catalog loads it
like any other part. Nothing is bought, no cart is touched and no account is used.

Shops: Adafruit and Pololu (search page + schema.org Product data), Shopify shops that sell in US dollars
(/search/suggest.json), and Mouser's search API when MOUSER_API_KEY is set. Amazon is not a source: its conditions of
use forbid automated access outside its Product Advertising API, which needs the owner's own API keys.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
CACHE = DATA / "lookup_cache"
FOUND = DATA / "found_parts.json"
UA = "Mozilla/5.0 (compatible; benchwright-lookup/0.1; one-time part lookup for a design)"
SHOPIFY_USD = [("MakerTechStore", "https://www.makertechstore.com"), ("Printed Solid", "https://www.printedsolid.com")]
MAX_PER_SHOP = 4


def _get(url: str, timeout: float = 20.0, data: bytes | None = None, headers: dict | None = None) -> str | None:
    try:
        req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def _jsonld_product(html: str) -> dict | None:
    for m in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html or "", re.S):
        try:
            d = json.loads(m.strip())
        except ValueError:
            continue
        for x in (d if isinstance(d, list) else [d]):
            if isinstance(x, dict) and x.get("@type") == "Product":
                return x
    return None


def _offer_from_jsonld(shop: str, url: str, html: str) -> dict | None:
    p = _jsonld_product(html)
    if not p:
        return None
    off = p.get("offers") or {}
    off = off[0] if isinstance(off, list) and off else off
    price = off.get("price") if isinstance(off, dict) else None
    m = re.search(r'itemprop="price"[^>]*content="([0-9.]+)"', html or "")
    price = price or (m.group(1) if m else None)
    avail = str((off or {}).get("availability", "")) if isinstance(off, dict) else ""
    if not avail:
        avail = "InStock" if re.search(r"\bIn stock\b", html or "", re.I) else (
            "OutOfStock" if re.search(r"out of stock|sold out", html or "", re.I) else "")
    text = " ".join(str(p.get(k) or "") for k in ("name", "description", "sku", "mpn"))
    tech = re.search(r"Technical Details(.{0,1500})", re.sub(r"<[^>]+>", " ", html or ""), re.S)
    if tech:
        text += " " + re.sub(r"\s+", " ", tech.group(1))
    return {"shop": shop, "name": p.get("name"), "url": url, "price": float(price) if price else None,
            "currency": (off or {}).get("priceCurrency", "USD") if isinstance(off, dict) else "USD",
            "in_stock": "instock" in avail.lower().replace(" ", "") if avail else None, "text": text}


def adafruit(query: str) -> list[dict]:
    h = _get("https://www.adafruit.com/search?q=" + urllib.parse.quote_plus(query))
    out = []
    for pid in list(dict.fromkeys(re.findall(r'href="/product/(\d+)', h or "")))[:MAX_PER_SHOP]:
        url = f"https://www.adafruit.com/product/{pid}"
        o = _offer_from_jsonld("Adafruit", url, _get(url) or "")
        if o:
            out.append(o)
    return out


def pololu(query: str) -> list[dict]:
    h = _get("https://www.pololu.com/search/compare/0?query=" + urllib.parse.quote_plus(query))
    out = []
    for pid in list(dict.fromkeys(re.findall(r'href="/product/(\d+)"', h or "")))[:MAX_PER_SHOP]:
        url = f"https://www.pololu.com/product/{pid}"
        o = _offer_from_jsonld("Pololu", url, _get(url) or "")
        if o:
            out.append(o)
    return out


def shopify(name: str, base: str, query: str) -> list[dict]:
    raw = _get(f"{base}/search/suggest.json?" + urllib.parse.urlencode(
        {"q": query, "resources[type]": "product", "resources[limit]": MAX_PER_SHOP}))
    try:
        prods = json.loads(raw)["resources"]["results"]["products"] if raw else []
    except (ValueError, KeyError):
        return []
    out = []
    for p in prods[:MAX_PER_SHOP]:
        text = re.sub(r"<[^>]+>", " ", str(p.get("body") or ""))
        out.append({"shop": name, "name": p.get("title"), "url": base + str(p.get("url", "")).split("?")[0],
                    "price": float(p["price"]) if p.get("price") not in (None, "") else None, "currency": "USD",
                    "in_stock": bool(p.get("available")), "text": f"{p.get('title', '')} {text}"})
    return out


def mouser(query: str) -> list[dict]:
    key = os.environ.get("MOUSER_API_KEY")
    if not key:
        return []
    body = json.dumps({"SearchByKeywordRequest": {"keyword": query, "records": MAX_PER_SHOP, "startingRecord": 0,
                                                  "searchOptions": "InStock"}}).encode()
    raw = _get("https://api.mouser.com/api/v1/search/keyword?apiKey=" + key, data=body,
               headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        parts = json.loads(raw)["SearchResults"]["Parts"] if raw else []
    except (ValueError, KeyError, TypeError):
        return []
    out = []
    for p in parts:
        pb = p.get("PriceBreaks") or [{}]
        pr = re.sub(r"[^0-9.]", "", str(pb[0].get("Price", "")))
        attrs = " ".join(f"{a.get('AttributeName')}: {a.get('AttributeValue')}" for a in p.get("ProductAttributes") or [])
        out.append({"shop": "Mouser", "name": p.get("Description"), "url": p.get("ProductDetailUrl"),
                    "price": float(pr) if pr else None, "currency": pb[0].get("Currency", "USD"),
                    "in_stock": bool(re.search(r"\d", str(p.get("Availability", "")))),
                    "text": f"{p.get('ManufacturerPartNumber')} {p.get('Description')} {attrs}"})
    return out


# ------------------------------------------------------------------------------------------------ reading specs
_NUM = r"(\d+(?:\.\d+)?)"


def specs_of(text: str) -> dict:
    """Numbers and facts stated in an offer's fields, by rule. Each value is every reading found (a range or a list);
    a check passes if any stated value passes."""
    t = " " + (text or "").replace(" ", " ") + " "
    low = t.lower()
    out: dict = {}

    def grab(key, pat, scale=1.0):
        vals = [float(x) * scale for x in re.findall(pat, t, re.I)]
        if vals:
            out.setdefault(key, []).extend(vals)
    grab("volts", _NUM + r"\s*(?:V|VDC|volts?)\b")
    grab("amps", _NUM + r"\s*(?:A|amps?)\b(?!h)")
    grab("amps", _NUM + r"\s*mA\b(?!h)", 0.001)
    grab("mah", _NUM + r"\s*mAh\b")
    grab("watts", _NUM + r"\s*W(?:atts?)?\b")
    grab("mm", _NUM + r"\s*mm\b")
    grab("gb", _NUM + r"\s*GB\b")
    grab("pins", _NUM + r"[- ]?(?:pin|position)s?\b")
    for word, key in (("z87", "z87"), ("micro usb", "micro_usb"), ("microusb", "micro_usb"), ("micro-usb", "micro_usb"),
                      ("usb-c", "usb_c"), ("usb c", "usb_c"), ("type c", "usb_c"), ("type-c", "usb_c"),
                      ("5.5", "barrel_55"), ("2.1mm", "barrel_21"), ("2.1 mm", "barrel_21"), ("lipo", "lipo"),
                      ("li-ion", "liion"), ("lithium", "lithium"), ("protection", "protection"),
                      ("level shift", "level_shifter"), ("level-shift", "level_shifter"), ("mosfet", "mosfet")):
        if word in low:
            out[key] = True
    out["_text"] = low
    return out


def merged_specs(name: str, text: str) -> dict:
    """Specs from the product name take precedence: a page often mentions other products ("also see the 2500 mAh
    pack"), so when the name states a quantity, only the name's value counts for it."""
    a, b = specs_of(name), specs_of(text)
    out = dict(b)
    out.update({k: v for k, v in a.items() if k != "_text"})
    out["_name"] = (name or "").lower()
    out["_text"] = (b.get("_text", "") + " " + out["_name"])[:800]
    return out


def check(need: dict, specs: dict) -> tuple[bool, list[str]]:
    """Apply every requirement: ["volts", "~", 5, 0.3], ["amps", ">=", 2.2], ["text", "has", "pouch"], ["flag", "z87"]."""
    why = []
    for r in need.get("require", []):
        kind = r[0]
        if kind == "text":
            ok = r[2].lower() in specs.get("_text", "")
            why.append(f"{'has' if ok else 'does not say'} '{r[2]}'")
        elif kind == "name":                          # the product's own name must say it (any of the words)
            words = r[2] if isinstance(r[2], list) else [r[2]]
            ok = any(w.lower() in specs.get("_name", "") for w in words)
            why.append(f"name {'says' if ok else 'does not say'} {' or '.join(words)}")
        elif kind == "flag":
            ok = bool(specs.get(r[1]))
            why.append(f"{r[1]}: {'stated' if ok else 'not stated'}")
        else:
            vals = specs.get(kind)
            if not vals:
                ok = False
                why.append(f"{kind}: not shown")
            else:
                op, want = r[1], r[2]
                tol = r[3] if len(r) > 3 else 0
                ok = any((v >= want) if op == ">=" else (v <= want) if op == "<=" else abs(v - want) <= tol
                         for v in vals)
                why.append(f"{kind} {sorted(set(vals))[:4]} {op} {want:g}: {'pass' if ok else 'fail'}")
        if not ok:
            return False, why
    return True, why


# ------------------------------------------------------------------------------------------------ the lookup
def _key(query: str) -> str:
    return hashlib.sha1(query.lower().encode()).hexdigest()[:16]


def search(query: str, online: bool = True) -> tuple[list[dict], str]:
    """Offers for a query: from the cache when it has this query, else from the shops (and then cached)."""
    p = CACHE / f"{_key(query)}.json"
    if p.exists():
        d = json.loads(p.read_text(encoding="utf-8"))
        return d["offers"], f"cache ({d['read']})"
    if not online:
        return [], "offline, not cached"
    offers = []
    for fn in (adafruit, pololu, mouser):
        offers += fn(query)
    for name, base in SHOPIFY_USD:
        offers += shopify(name, base, query)
    for o in offers:                                  # keep the parsed facts, not the page text
        o["specs"] = merged_specs(o.get("name") or "", o.pop("text", ""))
    CACHE.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"query": query, "read": time.strftime("%Y-%m-%d"), "offers": offers}, indent=1),
                 encoding="utf-8")
    return offers, "shops (" + time.strftime("%Y-%m-%d") + ")"


def lookup(need: dict, project: str = "", online: bool = True, ledger=None) -> dict | None:
    offers, how = search(need["query"], online)
    screened = []
    for o in offers:
        ok, why = check(need, o.get("specs") or {})
        usable = ok and o.get("price") is not None and o.get("currency", "USD") == "USD" and o.get("in_stock") is not False
        if ok and not usable:
            why.append("not usable: " + ("no price" if o.get("price") is None else
                                         "not in US dollars" if o.get("currency") != "USD" else "out of stock"))
        screened.append({"shop": o["shop"], "name": o["name"], "url": o["url"], "price": o.get("price"),
                         "in_stock": o.get("in_stock"), "ok": usable, "why": why})
    passing = sorted([s for s in screened if s["ok"]], key=lambda s: (s["price"], s["url"]))
    if ledger is not None:
        ledger.emit("lookup", role=need["role"], query=need["query"], source=how, offers=len(offers),
                    passed=[f"{s['shop']}: {s['name']} ${s['price']}" for s in passing][:4])
    if not passing:
        return None
    best = passing[0]
    o = next(x for x in offers if x["url"] == best["url"])
    rec = {"id": "found-" + re.sub(r"[^a-z0-9]+", "-", (o["shop"] + " " + (o["name"] or "")).lower()).strip("-")[:60],
           "name": f"{o['name']} ({o['shop']})", "family": need.get("family", "misc"), "dims_mm": None,
           "mount_holes": None, "mass_g": None, "price_usd": o["price"], "price_source": o["url"],
           "datasheet": o["url"], "read": time.strftime("%Y-%m"),
           "specs": {k: v for k, v in (need.get("specs_out") or {}).items()},
           "notes": f"found by a one-time lookup for '{project[:80]}': {'; '.join(best['why'])}; "
                    f"{'in stock' if o.get('in_stock') else 'stock not stated'} when read ({how})",
           "found": {"project": project, "role": need["role"], "query": need["query"], "rules": best["why"],
                     "screened": len(screened), "source": how}}
    _remember(rec)
    return rec


def _remember(rec: dict) -> None:
    """Add a part that passed a project's need to found_parts.json (replacing an earlier find of the same id)."""
    d = json.loads(FOUND.read_text(encoding="utf-8")) if FOUND.exists() else {
        "_about": "Parts found by one-time lookups while designing a project (benchwright/design/general/shop.py). "
                  "Each passed that project's need by rule; each keeps the page, price and date it was read.",
        "parts": []}
    d["parts"] = [p for p in d["parts"] if p["id"] != rec["id"]] + [rec]
    FOUND.write_text(json.dumps(d, indent=1), encoding="utf-8")
