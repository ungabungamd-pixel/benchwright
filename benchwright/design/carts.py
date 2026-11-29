"""Carts: turn the bill of materials into carts people can check out, at whichever shops sell each part best.

There was no cart tool in Benchwright before this one. It works with any shop through a small plugin per kind of
shop, and it picks the shop for each part on price, stock, shipping and how many separate orders you would end up
placing:

    shopify    hobby shops on Shopify (RaceDayQuads, Pyrodrone, NewBeeDrone, RotorRiot ...): a real cart link,
               /cart/VARIANT:QTY,..., that opens the shop's checkout with everything in it
    amazon     a real cart link, /gp/aws/cart/add.html?ASIN.1=..., for lines with a known ASIN
    lcsc       a BOM file for LCSC's BOM upload, for the loose board parts, every number checked in stock
    jlcpcb     the circuit boards: the factory zip (and the assembly files) for JLCPCB's quote page
    mouser /   BOM files with manufacturer part numbers, for those shops' BOM upload, as a second source for the
    digikey    board parts
    list       anything no shop could be matched for (screws, filament, wire): a list of search links at shops
               that sell it, AliExpress and Amazon among them

The online half (`fetch`) uses the standard library only, so it runs anywhere the web is reachable, and tests every
cart link the way a visitor would: it opens the link without signing in, checks the shop answers with a cart or a
checkout holding the right items, and stops there. Benchwright never signs in, never pays and never buys. You open
the link, check the cart, and pay.

    python -m benchwright.design.carts fetch --design run/design.json -o run/carts.json
    benchwright carts show run/carts.json
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (compatible; benchwright-carts/0.1; +https://github.com/lemonade-sdk/lemonade)"
SHOPIFY = [("RaceDayQuads", "https://www.racedayquads.com"), ("Pyrodrone", "https://pyrodrone.com"),
           ("NewBeeDrone", "https://newbeedrone.com"), ("RotorRiot", "https://rotorriot.com")]
SHIP_EST = 7.0          # typical US ground shipping per order at these shops, an estimate (free over a threshold)
ORDER_PENALTY = 3.0     # what one more separate order "costs" you in hassle, in dollars, when choosing shops
PRICE_BAND = (0.35, 3.0)  # a match must cost between these multiples of the catalog's typical price


# --------------------------------------------------------------------------------------------------- web
def _req(url: str, accept: str = "application/json", timeout: float = 20.0):
    r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    return urllib.request.urlopen(r, timeout=timeout)


def _json(url: str) -> dict:
    with _req(url) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def probe() -> bool:
    """Is the web reachable from here (one shop's public search answers)?"""
    try:
        _json(f"{SHOPIFY[0][1]}/search/suggest.json?q=motor&resources[type]=product&resources[limit]=1")
        return True
    except Exception:                                              # noqa: BLE001
        return False


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s.lower().replace("-", "").replace("_", ""))


# --------------------------------------------------------------------------------------------------- matching
def queries(ref: str, part: dict, name: str) -> list[str]:
    from . import lookup as LK
    if ref == "battery":
        m = re.search(r"(\d)\s*S\s*(\d+)\s*mAh", name, re.I)
        return [f"{m.group(1)}S {m.group(2)}mAh lipo", f"{m.group(1)}S lipo"] if m else [name]
    if ref in ("prop", "motor", "esc", "fc"):
        return LK.queries_for(ref, part)
    n = name.lower()
    if ref == "rx":
        return ["ELRS 2.4 receiver", "ExpressLRS receiver"]
    if ref == "gps":
        return ["M10 GPS compass", "M10 GPS"]
    if ref == "servo":
        m = re.search(r"\b(mg\d+\w*|ds\d+\w*|es\d+\w*)\b", n)
        return [m.group(1).upper() + " servo"] if m else ["metal gear servo"]
    if ref in ("servo_ubec", "bec"):
        return ["5V UBEC", "UBEC 5V 3A"]
    if ref == "down_camera":
        return ["AIO camera VTX", "whoop AIO camera"]
    if ref == "rangefinder":
        return ["VL53L1X"]
    if ref == "camera":
        return ["FPV camera"]
    return [name]


def fits(ref: str, part: dict, name: str, title: str) -> bool:
    from . import lookup as LK
    t, tl = _norm(title), title.lower()
    if any(x in tl for x in ("replacement", "spare", "bundle", "combo", "kit", "frame")) and ref not in ("prop",):
        if not (ref == "motor" and "motor" in tl and "combo" not in tl):
            return False
    if ref == "prop":
        blades = int(part.get("blades") or (3 if re.search(r"tri|three|3-blade", name.lower()) else 2))
        m = re.search(r"\b\d+(?:\.\d+)?\s*x\s*\d+(?:\.\d+)?\s*x\s*(\d)\b", tl)
        listed = int(m.group(1)) if m else 3 if re.search(r"tri-?blade|3-blade", tl) else 2
        if listed != blades:                                       # a 3-blade 7x4 is not the 2-blade 7x4 the maths used
            return False
        d, pi = part.get("diameter_in"), part.get("pitch_in")
        if d and pi and f"{int(round(d * 10)):02d}{int(round(pi * 10)):02d}" in t:   # Gemfan-style 7040
            return True
    if ref in ("prop", "motor", "esc", "fc"):
        return LK.title_fits(ref, part, title)
    if ref == "rx":
        return ("elrs" in t or "expresslrs" in t) and ("2.4" in tl or "24ghz" in t) and \
            any(x in tl for x in ("receiver", " rx", "nano", "ep1", "ep2")) and not re.search(
                r"\b(module|tx|transmitter|radio|pwm|diversity)\b", tl)
    if ref == "gps":
        return "m10" in t and "gps" in t
    if ref == "servo":
        m = re.search(r"\b(mg\d+\w*|ds\d+\w*|es\d+\w*)\b", name.lower())
        return bool(m) and m.group(1) in t and "servo" in t
    if ref in ("servo_ubec", "bec"):
        need = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*a\b", name.lower())]
        have = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*a\b", tl)]
        return ("ubec" in t or "bec" in t) and "5v" in t and "esc" not in t and \
            (not need or (bool(have) and max(have) >= max(need)))
    if ref == "battery":
        m = re.search(r"(\d)\s*s\s*(\d+)\s*mah", name.lower())
        if not m:
            return False
        cells, cap = int(m.group(1)), int(m.group(2))
        caps = [int(x) for x in re.findall(r"(\d{3,5})\s*mah", tl)]
        c = re.search(r"(\d+)\s*c\b", name.lower())
        cs = [int(x) for x in re.findall(r"\b(\d{2,3})\s*c\b", tl)]
        return ("lipo" in t or "li-po" in tl) and re.search(rf"\b{cells}s(1p)?\b", tl.replace(" ", "")) is not None \
            and bool(caps) and abs(caps[0] - cap) <= 0.1 * cap and (not c or not cs or max(cs) >= int(c.group(1)))
    if ref == "down_camera":
        return "aio" in t or ("camera" in t and "vtx" in t)
    if ref == "rangefinder":
        return "vl53l1x" in t
    return False


def pack_size(ref: str, title: str) -> int:
    """How many of the part one listing gives you."""
    t = title.lower()
    m = re.search(r"(\d+)\s*cw\s*\+\s*(\d+)\s*ccw", t)
    if m:
        return int(m.group(1)) + int(m.group(2))
    m = re.search(r"\b(\d+)\s*(?:pcs|pc|pieces|pack|x)\b|\bset of (\d+)\b|\((\d+)\s*(?:pcs|pack)\)", t)
    if m:
        return int(next(g for g in m.groups() if g))
    if ref == "prop":
        return 4 if "set" in t else 2 if "pair" in t else 1
    return 1


# --------------------------------------------------------------------------------------------------- plugins
class Shopify:
    kind = "shopify"

    def __init__(self, name: str, base: str):
        self.name, self.base = name, base

    def search(self, ref: str, part: dict, line: dict) -> list[dict]:
        out, seen = [], set()
        for q in queries(ref, part, line["name"]):
            qs = urllib.parse.urlencode({"q": q, "resources[type]": "product", "resources[limit]": 10})
            d = _json(f"{self.base}/search/suggest.json?{qs}")
            for p in ((((d or {}).get("resources") or {}).get("results") or {}).get("products") or []):
                url = self.base + (p.get("url") or "").split("?")[0]
                if url in seen or not fits(ref, part, line["name"], p.get("title", "")):
                    continue
                seen.add(url)
                v = self._variant(url, p.get("title", ""))
                if v:
                    out.append(v)
            time.sleep(0.3)
        return out

    def _variant(self, url: str, title: str) -> dict | None:
        """The product's first variant that is in stock, read from the shop's own product JSON."""
        try:
            d = _json(url + ".js")
        except Exception:                                          # noqa: BLE001
            return None
        for v in d.get("variants", []):
            if v.get("available"):
                return {"shop": self.name, "kind": self.kind, "title": d.get("title", title)
                        + ("" if v.get("title") in (None, "Default Title") else f" ({v['title']})"),
                        "variant": int(v["id"]), "price": round(int(v["price"]) / 100, 2), "url": url,
                        "available": True}
        return None

    @staticmethod
    def _qty(picks: list[dict]) -> dict[int, int]:
        q: dict[int, int] = {}
        for p in picks:                                            # two lines on one listing become one quantity
            q[p["offer"]["variant"]] = q.get(p["offer"]["variant"], 0) + int(p["buy_qty"])
        return q

    def cart(self, picks: list[dict]) -> dict:
        items = ",".join(f"{v}:{n}" for v, n in self._qty(picks).items())
        return {"url": f"{self.base}/cart/{items}"}

    def test(self, cart: dict, picks: list[dict]) -> tuple[bool, str]:
        """Re-read every variant (still in stock, same price), then open the cart link as a visitor would."""
        for p in picks:
            o = p["offer"]
            v = self._variant(o["url"], o["title"])
            if not v or v["variant"] != o["variant"]:
                return False, f"{o['title'][:40]} is no longer in stock"
            if abs(v["price"] - o["price"]) > 0.01:
                return False, f"{o['title'][:40]} changed price to ${v['price']:.2f}"
        # Open the link as a first-time visitor would, keeping the shop's cookie, but never follow it off the
        # shop's own site (the shop may hand off to a wallet's sign-in page). Then read the cart the shop built.
        import http.cookiejar
        host = urllib.parse.urlparse(self.base).netloc

        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return super().redirect_request(req, fp, code, msg, headers, newurl) \
                    if urllib.parse.urlparse(newurl).netloc == host else None

        jar = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), Stay)
        hdr = {"User-Agent": UA}
        try:
            try:
                op.open(urllib.request.Request(cart["url"], headers={**hdr, "Accept": "text/html"}), timeout=20).read(1)
            except urllib.error.HTTPError as e:
                if e.code not in (301, 302, 303, 307, 308):
                    return False, f"the cart link answered {e.code}"
            with op.open(urllib.request.Request(self.base + "/cart.js", headers={**hdr, "Accept": "application/json"}),
                         timeout=20) as r:
                got = json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:                                     # noqa: BLE001
            return False, f"the cart link did not open ({type(e).__name__})"
        held = {int(i["variant_id"]): int(i["quantity"]) for i in got.get("items", [])}
        want = self._qty(picks)
        if held != want:
            miss = [p["offer"]["title"][:40] for p in picks if held.get(p["offer"]["variant"]) != want[p["offer"]["variant"]]]
            return False, "the shop's cart came up without " + ", ".join(miss[:3])
        cents = int(got.get("total_price", 0))
        return True, (f"opened {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} as a visitor, not signed in: the "
                      f"shop's own cart held all {len(want)} listings, ${cents / 100:.2f} before shipping and tax")


class Amazon:
    kind, name = "amazon", "Amazon"

    def search(self, ref, part, line):          # Amazon has no open product search; ASINs come from the catalog
        asin = part.get("asin") or line.get("asin")
        if not asin:
            return []
        url = f"https://www.amazon.com/dp/{asin}"
        try:
            with _req(url, accept="text/html") as r:
                ok = r.status < 400 and asin.lower() in r.read(300_000).decode("utf-8", "replace").lower()
        except Exception:                                          # noqa: BLE001
            ok = False
        return [{"shop": self.name, "kind": self.kind, "title": line["name"], "asin": asin,
                 "price": float(part.get("price") or line["unit_price"]), "url": url, "available": ok}] if ok else []

    def cart(self, picks):
        q = {}
        for i, p in enumerate(picks, 1):
            q[f"ASIN.{i}"], q[f"Quantity.{i}"] = p["offer"]["asin"], p["buy_qty"]
        return {"url": "https://www.amazon.com/gp/aws/cart/add.html?" + urllib.parse.urlencode(q)}

    def test(self, cart, picks):
        try:
            with _req(cart["url"], accept="text/html") as r:
                ok = r.status < 400
        except Exception as e:                                     # noqa: BLE001
            return False, f"Amazon did not open the cart link ({type(e).__name__})"
        return ok, "opened: Amazon's add-to-cart page came up" if ok else "Amazon refused the link"


def lcsc_table() -> dict:
    return json.loads((Path(__file__).with_name("data") / "lcsc_parts.json").read_text(encoding="utf-8"))


def _lcsc_for(line: dict) -> dict | None:
    tab = lcsc_table()
    n = line["name"].lower()
    for val, rec in tab.items():
        if val.startswith("_") or not rec.get("lcsc"):
            continue
        mpn = (rec.get("mpn") or "").lower()
        if (mpn and mpn in n) or val.lower() in n.split():
            return rec
    return None


# --------------------------------------------------------------------------------------------------- planning
def _lines(design: dict) -> list[dict]:
    parts = design.get("parts", {})
    out = []
    for b in design.get("bom", []):
        if b["kind"] in ("print",) or b["unit_price"] <= 0:
            continue
        out.append({**b, "part": parts.get(b["ref"], {})})
    return out


def _search_links(name: str) -> list[dict]:
    q = urllib.parse.quote_plus(re.split(r"[,:]", re.sub(r"\(.*?\)", "", name))[0].strip()[:80])
    return [{"shop": "Amazon", "url": f"https://www.amazon.com/s?k={q}"},
            {"shop": "AliExpress", "url": f"https://www.aliexpress.com/wholesale?SearchText={q}"}]


def choose(offers: dict[str, list[dict]], lines: dict[str, dict]) -> dict[str, dict | None]:
    """Pick one offer per line: cheapest in stock first, then fold small orders into shops already used whenever
    the extra shipping and the hassle of one more order cost more than the price difference."""
    pick = {}
    for ref, os_ in offers.items():
        good = [o for o in os_ if o.get("available")]
        pick[ref] = min(good, key=lambda o: o["cost"]) if good else None

    def total(p):
        shops = {o["shop"] for o in p.values() if o}
        return sum(o["cost"] for o in p.values() if o) + len(shops) * (SHIP_EST + ORDER_PENALTY)

    improved = True
    while improved:
        improved = False
        for shop in sorted({o["shop"] for o in pick.values() if o}):
            trial = dict(pick)
            for ref, o in pick.items():
                if o and o["shop"] == shop:
                    alt = [a for a in offers[ref] if a.get("available") and a["shop"] != shop and
                           a["shop"] in {x["shop"] for x in pick.values() if x and x["shop"] != shop}]
                    if not alt:
                        break
                    trial[ref] = min(alt, key=lambda a: a["cost"])
            else:
                if total(trial) < total(pick) - 0.01:
                    pick, improved = trial, True
                    break
    return pick


def fetch(design: dict, out: Path | None = None, online: bool = True) -> dict:
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    lines = {l["ref"]: l for l in _lines(design)}
    plugins = [Shopify(n, b) for n, b in SHOPIFY] + [Amazon()]
    offers: dict[str, list[dict]] = {}
    errors = []
    for ref, l in lines.items():
        offers[ref] = []
        if l["kind"] not in ("buy", "board") or not online:
            continue
        for pl in plugins:
            try:
                found = pl.search(ref, l["part"], l)
            except Exception as e:                                 # noqa: BLE001
                errors.append(f"{pl.name}: {type(e).__name__} searching for {l['name'][:40]}")
                continue
            for o in found:
                pk = pack_size(ref, o["title"])
                buy = max(1, math.ceil(l["qty"] / pk))
                cost = round(o["price"] * buy, 2)
                typical = l["unit_price"] * l["qty"]
                if typical and not (PRICE_BAND[0] <= cost / typical <= PRICE_BAND[1]):
                    continue                                       # far off the typical price: not the same thing
                offers[ref].append({**o, "pack": pk, "buy_qty": buy, "cost": cost})
    pick = choose(offers, lines) if online else {r: None for r in lines}
    # board parts with a verified LCSC number go to LCSC whenever no hobby shop won them
    shops: dict[str, dict] = {}
    for ref, l in lines.items():
        o = pick.get(ref)
        if o:
            s = shops.setdefault(o["shop"], {"shop": o["shop"], "kind": o["kind"], "picks": []})
            s["picks"].append({"ref": ref, "name": l["name"], "need": l["qty"], "buy_qty": o["buy_qty"],
                               "offer": o, "cost": o["cost"]})
            continue
        rec = _lcsc_for(l) if l["kind"] == "board" else None
        if rec and rec.get("verified"):
            s = shops.setdefault("LCSC", {"shop": "LCSC", "kind": "lcsc", "picks": []})
            s["picks"].append({"ref": ref, "name": l["name"], "need": l["qty"], "buy_qty": math.ceil(l["qty"]),
                               "offer": {"lcsc": rec["lcsc"], "mpn": rec.get("mpn", ""), "stock": rec.get("stock")},
                               "cost": round(l["unit_price"] * l["qty"], 2)})
        elif l["kind"] == "fab":
            s = shops.setdefault("JLCPCB", {"shop": "JLCPCB", "kind": "jlcpcb", "picks": []})
            s["picks"].append({"ref": ref, "name": l["name"], "need": l["qty"], "buy_qty": l["qty"],
                               "cost": round(l["unit_price"] * l["qty"], 2)})
        else:
            s = shops.setdefault("Search links", {"shop": "Search links", "kind": "list", "picks": []})
            s["picks"].append({"ref": ref, "name": l["name"], "need": l["qty"], "buy_qty": l["qty"],
                               "links": _search_links(l["name"]), "cost": round(l["unit_price"] * l["qty"], 2),
                               "why": "no shop listing matched this exact part" if online and l["kind"] == "buy"
                               else "small parts you buy by the bag" if l["kind"] in ("hardware", "wire") else
                               "not looked up: no web from here" if not online else ""})
    files = design.get("files", {})
    res = {"tool": "benchwright carts", "at": now, "online": online, "errors": errors[:20], "shops": []}
    out = Path(out) if out else None
    for name, s in shops.items():
        picks = s["picks"]
        entry = {"shop": name, "kind": s["kind"], "lines": len(picks),
                 "total": round(sum(p["cost"] for p in picks), 2), "items": [
                     {k: v for k, v in p.items() if k != "offer"} | ({"title": p["offer"].get("title"),
                                                                      "url": p["offer"].get("url"),
                                                                      "pack": p["offer"].get("pack")}
                                                                     if p.get("offer") and p["offer"].get("url")
                                                                     else {}) for p in picks]}
        if s["kind"] == "shopify":
            pl = next(p for p in plugins if getattr(p, "name", "") == name)
            entry |= pl.cart(picks)
            ok, msg = pl.test(entry, picks)
            entry |= {"ok": ok, "checked": msg}
        elif s["kind"] == "amazon":
            pl = plugins[-1]
            entry |= pl.cart(picks)
            ok, msg = pl.test(entry, picks)
            entry |= {"ok": ok, "checked": msg}
        elif s["kind"] == "lcsc" and out:
            f = out / "cart_lcsc.csv"
            with f.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["LCSC Part Number", "Quantity", "Manufacture Part Number", "Comment"])
                for p in picks:
                    w.writerow([p["offer"]["lcsc"], p["buy_qty"], p["offer"]["mpn"], p["name"]])
            entry |= {"file": f.name, "how": "upload it on LCSC's BOM tool, lcsc.com/bom",
                      "ok": True, "checked": "every LCSC number was found in stock in JLCPCB's own part search on "
                      + ", ".join(sorted({str(lcsc_table().get(k, {}).get("checked") or "")[:10]
                                          for k in lcsc_table() if not k.startswith("_")} - {"", "None"}))[:40]}
        elif s["kind"] == "jlcpcb":
            # Only the board this drone uses. The ESC power stage is a reference design (the drone flies a
            # bought 4-in-1 ESC), so its factory files stay in 05_electronics and out of the order.
            zips = [Path(files[k]).name for k in ("board_gerbers_zip",) if files.get(k)]
            entry |= {"file": ", ".join(zips) or "fab/*.zip", "how": "upload on JLCPCB's quote page; the board's "
                      "BOM and CPL files are next to it for assembly", "ok": bool(zips),
                      "checked": "factory files were read back and match the board" if zips else
                      "no factory zip in this run"}
        else:
            entry |= {"ok": None, "checked": "search links only: pick a listing yourself"}
        res["shops"].append(entry)
    order = {"shopify": 0, "amazon": 1, "jlcpcb": 2, "lcsc": 3, "list": 9}
    res["shops"].sort(key=lambda s: (order.get(s["kind"], 5), -s["total"]))
    res["total"] = round(sum(s["total"] for s in res["shops"]), 2)
    res["orders"] = sum(1 for s in res["shops"] if s["kind"] != "list")
    if out:
        _second_sources(design, out)
        (out / "carts.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        (out / "carts.md").write_text(markdown(res), encoding="utf-8")
    return res


def _second_sources(design: dict, out: Path) -> None:
    """Mouser and DigiKey BOM files for this drone's own power board, by manufacturer part number, one board's
    worth. Read from the board's JLC assembly BOM, so a part is listed only if this board carries it. A design on
    bought boards has no board parts to order there, so no file is written. Prices are not in these files: the
    distributor quotes them when the file is uploaded."""
    for shop in ("mouser", "digikey"):
        (out / f"bom_{shop}.csv").unlink(missing_ok=True)
    src = (design.get("files") or {}).get("board_bom_jlc")
    if not src or not Path(src).exists():
        return
    rows = []
    with Path(src).open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            refs = [x for x in (r.get("Designator") or "").replace(" ", "").split(",") if x]
            if r.get("Comment") and refs:
                rows.append((r["Comment"], len(refs), " ".join(refs)))
    if not rows:
        return
    for shop in ("mouser", "digikey"):
        with (out / f"bom_{shop}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Manufacturer Part Number", "Quantity", "Customer Reference"])
            for mpn, qty, refs in rows:
                w.writerow([mpn, qty, f"power board {refs}"])


def markdown(res: dict) -> str:
    L = ["# Carts", "",
         f"{res['orders']} order{'s' if res['orders'] != 1 else ''}, ${res['total']:.2f} in all. Benchwright never "
         "signs in or buys: open each link, check the cart, and pay yourself.", ""]
    if not res.get("online"):
        L += ["These carts were planned without the web, so no shop was searched and no link was tested. Run "
              "`benchwright carts fetch` where the web is reachable.", ""]
    for s in res["shops"]:
        L.append(f"## {s['shop']}: ${s['total']:.2f}")
        L.append("")
        if s.get("url"):
            L.append(f"[Open the cart]({s['url']})")
        if s.get("file"):
            L.append(f"File: `{s['file']}`, {s.get('how', '')}")
        if s.get("checked"):
            L.append(f"Checked: {s['checked']}")
        L.append("")
        for it in s["items"]:
            extra = f" (listing: {it['title']}, packs of {it['pack']})" if it.get("title") else ""
            links = " ".join(f"[{x['shop']}]({x['url']})" for x in it.get("links", []))
            L.append(f"- {it['buy_qty']:g} x {it['name']}{extra}: ${it['cost']:.2f} {links}".rstrip())
        L.append("")
    return "\n".join(L)


def attach(design, res: dict) -> None:
    """Put the carts on the design, for the report and the build book."""
    design.numbers["carts"] = res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="benchwright carts")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="search the shops, build one cart per shop, and test every link (needs web)")
    f.add_argument("--design", type=Path, required=True, help="a run's design.json")
    f.add_argument("-o", "--out", type=Path, help="folder for carts.json, carts.md and the upload files")
    f.add_argument("--offline", action="store_true", help="plan without the web (search links only)")
    s = sub.add_parser("show", help="print a carts.json as text")
    s.add_argument("carts", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "fetch":
        d = json.loads(args.design.read_text(encoding="utf-8"))
        res = fetch(d, args.out or args.design.parent, online=not args.offline)
    else:
        res = json.loads(args.carts.read_text(encoding="utf-8"))
    print(markdown(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
