"""Parts lookup: checks the board parts against JLCPCB's own part search (stock, basic/extended, LCSC number) and
prices the drone's bought parts (prop, motor, battery, ESC, FC) at a few hobby shops.

The fetch half uses the standard library only, so it can run anywhere the web is reachable:

    python -m benchwright.design.lookup fetch --design run/design.json -o lookup.json
    python benchwright/design/lookup.py fetch --design design.json -o lookup.json     # no install needed

and the apply half merges the result back (LCSC numbers marked verified only when JLCPCB returned that exact number
in stock; shop prices recorded with the page and the time they were read):

    benchwright lookup apply lookup.json

Nothing here buys, adds to a cart or signs in. Shop searches use each shop's public product-search endpoint.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "benchwright-lookup/0.1 (+https://github.com/lemonade-sdk/lemonade)"
JLC_SEARCH = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
# Shopify stores expose /search/suggest.json; each entry: (shop name, base URL)
SHOPS = [("RaceDayQuads", "https://www.racedayquads.com", "USD"), ("Pyrodrone", "https://pyrodrone.com", "USD"),
         ("NewBeeDrone", "https://newbeedrone.com", "USD"), ("RotorRiot", "https://rotorriot.com", "USD"),
         ("Unmanned Tech", "https://www.unmannedtechshop.co.uk", "GBP")]


def _get(url: str, data: dict | None = None, timeout: float = 20.0) -> dict:
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Accept": "application/json",
                                                          **({"Content-Type": "application/json"} if body else {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


# ------------------------------------------------------------------------------------------------- JLCPCB parts
def jlc_search(keyword: str) -> list[dict]:
    """JLCPCB part search -> [{lcsc, mpn, package, stock, basic, price, desc}]"""
    d = _get(JLC_SEARCH, {"keyword": keyword, "currentPage": 1, "pageSize": 25, "searchSource": "search"})
    lst = (((d or {}).get("data") or {}).get("componentPageInfo") or {}).get("list") or []
    out = []
    for c in lst:
        prices = c.get("componentPrices") or []
        out.append({"lcsc": c.get("componentCode", ""), "mpn": c.get("componentModelEn", ""),
                    "package": c.get("componentSpecificationEn", ""), "stock": int(c.get("stockCount") or 0),
                    "basic": (c.get("componentLibraryType") or "").lower() == "base",
                    "price": prices[0].get("productPrice") if prices else None,
                    "desc": (c.get("describe") or "")[:140]})
    return out


def _pkg_ok(want: str, got: str) -> bool:
    w = re.sub(r"[^0-9a-z]", "", want.lower())
    g = re.sub(r"[^0-9a-z]", "", got.lower())
    return not w or w in g or g in w


def _num(pat: str, text: str) -> list[float]:
    return [float(x) for x in re.findall(pat, text)]


def meets(need: dict, hit: dict) -> bool:
    """Does a JLCPCB result meet the ratings the design asks for? Read from its own description and package."""
    desc = hit.get("desc", "") + " " + hit.get("mpn", "")
    if need.get("pkg") and not _pkg_ok(need["pkg"], hit.get("package", "") + " " + desc):
        return False
    if need.get("v_min") is not None:
        vs = _num(r"(\d+(?:\.\d+)?)\s*V(?![a-z])", desc)
        if not vs or max(vs) < need["v_min"]:
            return False
    if need.get("rds_max") is not None:
        rs = _num(r"(\d+(?:\.\d+)?)\s*m(?:Ω|ohm)", desc)
        if not rs or min(rs) > need["rds_max"]:
            return False
    if need.get("mpn_prefix") and not hit.get("mpn", "").upper().startswith(need["mpn_prefix"].upper()):
        return False
    if need.get("nch") and not re.search(r"N[- ]?Channel|N-MOS", desc, re.I):
        return False
    for key in ("cap", "res"):
        if need.get(key) and need[key].lower().replace(" ", "") not in desc.lower().replace(" ", ""):
            return False
    return True


def check_board_part(value: str, rec: dict) -> dict:
    """Confirm a known LCSC number, or find one that meets the part's ratings. verified only when JLCPCB returned
    it with stock; for a found part, also only when its own description shows the ratings the design needs."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        if rec.get("lcsc"):
            hits = [h for h in jlc_search(rec["lcsc"]) if h["lcsc"] == rec["lcsc"]]
            if hits and hits[0]["stock"] > 0:
                return {**hits[0], "verified": True, "how": "number confirmed", "at": now}
            why = "number out of stock" if hits else "number not found"
            if not rec.get("queries"):
                return {**(hits[0] if hits else {"lcsc": rec["lcsc"]}), "verified": False, "how": why, "at": now}
        need = rec.get("need") or {"pkg": rec.get("package", "")}
        tried = []
        for q in rec.get("queries") or [rec.get("spec") or value]:
            res = jlc_search(q)
            ok = [h for h in res if h["stock"] > 0 and meets(need, h)]
            tried.append(f"{q} ({len(res)} results, {len(ok)} fit)")
            if ok:
                ok.sort(key=lambda h: (not h["basic"], -h["stock"]))
                return {**ok[0], "verified": True, "how": f"found by search '{q}', ratings read from its listing",
                        "at": now, "others": [h["lcsc"] for h in ok[1:4]]}
            time.sleep(0.3)
        return {"lcsc": "", "verified": False, "how": "no in-stock part met the ratings; tried " + "; ".join(tried),
                "at": now}
    except Exception as e:                                            # noqa: BLE001 - recorded, never fatal
        return {"lcsc": rec.get("lcsc", ""), "verified": False, "how": f"search failed: {type(e).__name__}", "at": now}


# ------------------------------------------------------------------------------------------------- shop prices
def shop_search(base: str, query: str, limit: int = 6) -> list[dict]:
    q = urllib.parse.urlencode({"q": query, "resources[type]": "product", "resources[limit]": limit})
    d = _get(f"{base}/search/suggest.json?{q}")
    prods = (((d or {}).get("resources") or {}).get("results") or {}).get("products") or []
    out = []
    for p in prods:
        try:
            price = float(p.get("price") or p.get("price_min") or 0)
        except (TypeError, ValueError):
            price = None
        out.append({"title": p.get("title", ""), "price": price, "available": bool(p.get("available", True)),
                    "url": base + (p.get("url") or "").split("?")[0]})
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s.lower().replace("-", "").replace("_", ""))


def title_fits(kind: str, part: dict, title: str) -> bool:
    """Strict: the shop's product title has to name the same size, pitch, stator, kV or capacity."""
    t = _norm(title)
    if kind == "prop":
        d, p = part.get("diameter_in"), part.get("pitch_in")
        forms = {f"{d:g}x{p:g}", f"{d:g}{int(round(p * 10)):02d}"}
        return any(f.replace(".", "") in t.replace(".", "") for f in forms)
    if kind == "motor":
        return str(part.get("stator", "")) in t and f"{part.get('kv')}kv" in t
    if kind == "battery":
        m = re.search(r"(\d)S\s*(\d+)\s*mAh", part.get("name", ""), re.I)
        return bool(m) and f"{m.group(1)}s" in t and f"{m.group(2)}mah" in t and "lipo" in t
    if kind == "esc":
        amps = _num(r"(\d+)a", t)
        return ("4in1" in t) and ("30x30" in t or "30.5" in t) and any(a >= 40 for a in amps)
    if kind == "fc":
        return ("h7" in t or "h743" in t) and ("flightcontroller" in t or " fc" in title.lower()) and \
            not any(x in t for x in ("slim", "20x20", "mini", "wing"))
    return True


def queries_for(kind: str, part: dict) -> list[str]:
    if kind == "prop":
        d, p = part.get("diameter_in"), part.get("pitch_in")
        return [f"{d:g}x{p:g}", f"{d:g}{int(round(p * 10)):02d} prop", f"{d:g} inch prop"]
    if kind == "motor":
        return [f"{part.get('stator', '')} {part.get('kv', '')}kv", f"{part.get('stator', '')} motor"]
    if kind == "battery":
        m = re.search(r"(\d)S\s*(\d+)\s*mAh", part.get("name", ""), re.I)
        return [f"{m.group(1)}S {m.group(2)}mAh"] if m else [part.get("name", "")]
    if kind == "esc":
        return ["4in1 ESC 30x30", "4-in-1 ESC"]
    if kind == "fc":
        return ["H743 flight controller", "H7 flight controller"]
    return [part.get("name", "")]


def price_part(kind: str, part: dict) -> dict:
    """Search each shop; keep only products whose title names the same part; cheapest in stock wins.
    No match means the catalog's typical price stands, and the result says so."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    seen, found, tried = set(), [], []
    for shop, base, cur in SHOPS:
        for q in queries_for(kind, part):
            try:
                res = shop_search(base, q, limit=10)
                tried.append({"shop": shop, "query": q, "results": len(res)})
            except Exception as e:                                    # noqa: BLE001
                tried.append({"shop": shop, "query": q, "error": type(e).__name__})
                break
            for r in res:
                if r["url"] in seen or not r["price"] or not title_fits(kind, part, r["title"]):
                    continue
                seen.add(r["url"])
                found.append({**r, "shop": shop, "query": q, "currency": cur})
    stock = sorted([f for f in found if f["available"]], key=lambda f: (f["currency"] != "USD", f["price"]))
    usd = [f for f in stock if f["currency"] == "USD"]
    return {"kind": kind, "part": part.get("id"), "name": part.get("name"), "catalog_price": part.get("price"),
            "at": now, "tried": tried, "best": usd[0] if usd else None, "options": stock[:5]}


# ------------------------------------------------------------------------------------------------- fetch / apply
def fetch(design_json: Path | None, table_json: Path | None) -> dict:
    here = Path(__file__).resolve()
    table_path = table_json or here.with_name("data") / "lcsc_parts.json"
    table = json.loads(Path(table_path).read_text(encoding="utf-8"))
    out = {"tool": "benchwright lookup", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "board_parts": {}, "shop_prices": []}
    for val, rec in table.items():
        if val.startswith("_") or val in ("BULK",):
            continue
        out["board_parts"][val] = check_board_part(val, rec)
        time.sleep(0.4)                                               # polite: one search at a time
    if design_json:
        parts = json.loads(Path(design_json).read_text(encoding="utf-8")).get("parts", {})
        for kind in ("prop", "motor", "battery", "esc", "fc"):
            if kind in parts:
                out["shop_prices"].append(price_part(kind, parts[kind]))
    return out


def apply(lookup: dict, table_path: Path | None = None) -> dict:
    """Merge a lookup into the shipped LCSC table. Returns counts."""
    table_path = table_path or Path(__file__).with_name("data") / "lcsc_parts.json"
    table = json.loads(table_path.read_text(encoding="utf-8"))
    n_ver = 0
    for val, r in lookup.get("board_parts", {}).items():
        if val not in table:
            continue
        t = table[val]
        if r.get("verified") and r.get("lcsc"):
            t.update({"lcsc": r["lcsc"], "mpn": r.get("mpn") or t.get("mpn", ""), "verified": True,
                      "stock": r.get("stock"), "basic": r.get("basic"), "checked": r.get("at"),
                      "source": "JLCPCB part search, " + r.get("how", "")})
            n_ver += 1
        else:
            t.update({"verified": False, "checked": r.get("at"), "note": r.get("how", "")})
    table_path.write_text(json.dumps(table, indent=1), encoding="utf-8")
    prices = Path(table_path).with_name("shop_prices.json")
    prices.write_text(json.dumps({"at": lookup.get("at"), "items": lookup.get("shop_prices", [])}, indent=1),
                      encoding="utf-8")
    return {"verified": n_ver, "board_parts": len(lookup.get("board_parts", {})),
            "priced": sum(1 for s in lookup.get("shop_prices", []) if s.get("best"))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="benchwright lookup")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="search JLCPCB and the shops (needs the web)")
    f.add_argument("--design", type=Path, help="a run's design.json, to price its prop, motor, battery, ESC, FC")
    f.add_argument("--table", type=Path, help="LCSC table to check (default: the shipped one)")
    f.add_argument("-o", "--out", type=Path, default=Path("lookup.json"))
    a = sub.add_parser("apply", help="merge a lookup.json into the shipped tables")
    a.add_argument("lookup", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "fetch":
        res = fetch(args.design, args.table)
        args.out.write_text(json.dumps(res, indent=1), encoding="utf-8")
        v = sum(1 for r in res["board_parts"].values() if r.get("verified"))
        print(f"board parts verified in stock: {v} of {len(res['board_parts'])}; "
              f"bought parts priced: {sum(1 for s in res['shop_prices'] if s.get('best'))} of {len(res['shop_prices'])}"
              f" -> {args.out}")
    else:
        print(json.dumps(apply(json.loads(args.lookup.read_text(encoding='utf-8')))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
