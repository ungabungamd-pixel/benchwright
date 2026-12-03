"""Amazon: read its public search and product pages in a browser (Playwright driving the installed Edge).

What it does and does not do:
- reads only public pages: the search results and each product page's title, price, availability, byline, bullet
  points and the "Technical Details" / "Product information" / overview tables;
- one search per part per run, a few seconds between pages, everything cached (cache.py);
- no log-in, no cart, no purchase: the buyer does those in their own browser (carts.py builds the add-to-cart link);
- no CAPTCHA solving and no disguising the browser. When Amazon shows a robot check, the run pauses, opens the page
  in a visible window, asks the person to clear it, and goes on when the results appear.

Needs `pip install playwright` and Microsoft Edge (or `python -m playwright install chromium`).
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from .model import Listing, now

BASE = "https://www.amazon.com"
PACE_S = float(os.environ.get("BENCHWRIGHT_AMAZON_PACE", "3.0"))
HUMAN_WAIT_S = 600


def profile_dir() -> Path:
    base = os.environ.get("BENCHWRIGHT_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "benchwright")
    p = Path(base) / "amazon-browser"
    p.mkdir(parents=True, exist_ok=True)
    return p


def is_robot_check(html: str, title: str) -> bool:
    h = html[:60000].lower()
    return ("validatecaptcha" in h or "enter the characters you see below" in h
            or "make sure you're not a robot" in h or "to discuss automated access to amazon data" in h
            or title.strip().lower() in ("robot check",))


def _price(text: str | None) -> float | None:
    if not text:
        return None
    m = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", text)
    return float(m.group(1).replace(",", "")) if m else None


class Amazon:
    name = "Amazon"

    def __init__(self, notify=None):
        self._pw = None
        self._ctx = None
        self._headed = False
        self._last = 0.0
        self.notify = notify or (lambda msg: print(msg, file=sys.stderr, flush=True))

    # ------------------------------------------------------------------------------------------- browser
    def _open(self, headed: bool = False):
        if self._ctx is not None and headed == self._headed:
            return
        self.close()
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        kw = dict(headless=not headed, viewport={"width": 1366, "height": 900}, locale="en-US")
        # Edge first (installed with Windows); its profile folder can still be held for a moment by a browser that
        # is closing, so it gets a second try before Playwright's own Chromium is used
        errors = []
        for wait in (0.0, 3.0):
            time.sleep(wait)
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(str(profile_dir()), channel="msedge", **kw)
                break
            except Exception as e:
                errors.append(f"Edge: {str(e).splitlines()[0][:160]}")
        else:
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(str(profile_dir()), **kw)
            except Exception as e:
                errors.append(f"Chromium: {str(e).splitlines()[0][:160]}")
                self._pw.stop()
                self._pw = None
                raise RuntimeError("Amazon's browser did not start. " + " | ".join(errors) + ". Close any browser "
                                   "window using the Benchwright profile, or run `playwright install chromium`.")
        self._headed = headed

    def close(self) -> None:
        try:
            if self._ctx is not None:
                self._ctx.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._ctx = self._pw = None

    def _get(self, url: str, ready: str):
        """Open a page at a polite pace. A robot check pauses the run for the person to clear it."""
        self._open(self._headed)
        wait = PACE_S - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        self._last = time.time()
        try:
            page.wait_for_selector(ready, timeout=8000)
        except Exception:
            pass
        if is_robot_check(page.content(), page.title()):
            self.notify("Amazon is asking to confirm a person is browsing. Clear the check in the browser window "
                        "that just opened; the design goes on by itself when the page loads.")
            self._open(headed=True)
            page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            try:
                page.wait_for_selector(ready, timeout=HUMAN_WAIT_S * 1000)
            except Exception:
                raise RuntimeError("Amazon's check was not cleared in time")
            self._last = time.time()
        return page

    # ------------------------------------------------------------------------------------------- reads
    def search(self, query: str) -> list[dict]:
        """The search results page: one summary per result (no sponsored placements)."""
        words = re.sub(r"\s+", "+", query.strip())        # outside the f-string: Python 3.11 allows no backslash there
        page = self._get(f"{BASE}/s?k={words}",
                         "div[data-component-type='s-search-result']")
        out = []
        for c in page.query_selector_all("div[data-component-type='s-search-result']"):
            asin = c.get_attribute("data-asin") or ""
            if not asin:
                continue
            if c.query_selector(".puis-sponsored-label-text, .s-sponsored-label-text"):
                continue
            h = c.query_selector("h2")
            title = re.sub(r"\s+", " ", h.inner_text()).strip() if h else ""
            pr = c.query_selector("span.a-price > span.a-offscreen")
            out.append({"item_id": asin, "title": title, "url": f"{BASE}/dp/{asin}",
                        "price_usd": _price(pr.inner_text() if pr else None)})
        return out

    def item(self, asin: str) -> dict:
        """A product page as a Listing dict: every field the page states."""
        page = self._get(f"{BASE}/dp/{asin}", "#productTitle")

        def txt(sel):
            el = page.query_selector(sel)
            return re.sub(r"\s+", " ", el.inner_text()).strip() if el else ""
        fields: dict[str, str] = {}
        for sel, label in (("#productOverview_feature_div tr", "Overview"),
                           ("#productDetails_techSpec_section_1 tr", "Technical Details"),
                           ("#productDetails_detailBullets_sections1 tr", "Product information"),
                           ("#prodDetails table tr", "Product details"),
                           ("#tech table tr", "Technical Details")):
            for r in page.query_selector_all(sel):
                cells = [re.sub(r"\s+", " ", x.inner_text()).strip() for x in r.query_selector_all("th, td")]
                cells = [x for x in cells if x]
                if len(cells) >= 2:
                    fields.setdefault(f"{label}: {cells[0]}", cells[1][:300])
        for li in page.query_selector_all("#detailBullets_feature_div li"):
            t = re.sub(r"[‎‏]", "", re.sub(r"\s+", " ", li.inner_text())).strip()
            if ":" in t:
                k, v = t.split(":", 1)
                fields.setdefault(f"Product information: {k.strip()}", v.strip()[:300])
        bullets = [re.sub(r"\s+", " ", li.inner_text()).strip() for li in
                   page.query_selector_all("#feature-bullets li, #featurebullets_feature_div li")]
        for i, b in enumerate(b for b in bullets if b and not b.lower().startswith("see more")):
            fields[f"About this item {i + 1}"] = b[:400]
        desc = txt("#productDescription")
        if desc:
            fields["Product description"] = desc[:6000]
        avail = txt("#availability")
        price = _price(txt("#corePrice_feature_div span.a-offscreen") or txt("#corePriceDisplay_desktop_feature_div "
                                                                            "span.a-offscreen")
                       or txt("#apex_desktop span.a-offscreen") or txt("span.a-price span.a-offscreen"))
        ship = txt("#mir-layout-DELIVERY_BLOCK") or txt("#deliveryBlockMessage")
        ship_usd = 0.0 if re.search(r"\bfree\b", ship, re.I) else _price(ship) if "$" in ship else None
        brand = re.sub(r"^(?:Visit the|Brand:)\s*|\s*Store$", "", txt("#bylineInfo")).strip()
        pn = next((v for k, v in fields.items() if re.search(r"part number|model number", k, re.I)), "")
        in_stock = (None if not avail else False if re.search(r"unavailable|out of stock|currently unavailable",
                                                               avail, re.I)
                    else True if re.search(r"in stock|left in stock|ships|usually", avail, re.I) else None)
        if avail:
            fields["Availability"] = avail
        if ship:
            fields["Delivery"] = ship[:200]
        return Listing(shop=self.name, url=f"{BASE}/dp/{asin}", title=txt("#productTitle"), price_usd=price,
                       shipping_usd=ship_usd, in_stock=in_stock, brand=brand, part_number=pn, fields=fields,
                       read_at=now(), item_id=asin).to_dict()


def cart_link(items: list[tuple[str, int]]) -> str:
    """Amazon's add-to-cart form for several items at once: the buyer opens it signed in and confirms."""
    q = "&".join(f"ASIN.{i}={a}&Quantity.{i}={n}" for i, (a, n) in enumerate(items, 1))
    return f"{BASE}/gp/aws/cart/add.html?{q}"
