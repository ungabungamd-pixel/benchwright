"""Shop's catalog: one search across the Shopify stores in Shop (shop.com), the source Shopify publishes for shopping
agents (https://shop.com/SKILL.md). Anonymous, no key. Each result carries the seller, the price, availability, the
product page and a checkout link the buyer opens to buy.

Benchwright only searches and reads. It never creates a checkout or completes a purchase: the BOM lists each part's
checkout link and the buyer opens it.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.request

from .model import Listing, now

ENDPOINT = "https://mcp.shop.com/"
PROTOCOL = "2026-07-28"
UA = "benchwright-partpicker/0.1 (+https://github.com/ungabungamd-pixel/benchwright)"
PACE_S = 1.0


def html_text(s: str) -> str:
    """Product HTML as text, keeping table rows as 'cell | cell' lines so specs stay next to their labels."""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s or "")
    s = re.sub(r"(?i)</t[dh]>\s*<t[dh][^>]*>", " | ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</tr>|</h\d>|</div>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace(" ", " ")
    s = re.sub(r"[ \t]+", " ", s)
    return "\n".join(x.strip() for x in s.splitlines() if x.strip())


class ShopCatalog:
    name = "Shop catalog"

    def __init__(self, country: str = "US", currency: str = "USD"):
        self.country, self.currency = country, currency
        self._last = 0.0

    def _call(self, tool: str, arguments: dict) -> dict:
        wait = PACE_S - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": tool, "arguments": arguments,
                           "_meta": {"io.modelcontextprotocol/protocolVersion": PROTOCOL,
                                     "io.modelcontextprotocol/clientInfo": {"name": "benchwright", "version": "0.1"},
                                     "io.modelcontextprotocol/clientCapabilities": {}}}}
        req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(), method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL, "Mcp-Method": "tools/call", "Mcp-Name": tool, "User-Agent": UA})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    raw = r.read().decode("utf-8")
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 2:
                    time.sleep(float(e.headers.get("Retry-After") or 5))
                    continue
                raise
        self._last = time.time()
        if raw.startswith("event:") or "\ndata:" in raw:        # an SSE frame
            raw = next(l[5:].strip() for l in raw.splitlines() if l.startswith("data:"))
        d = json.loads(raw)
        if "error" in d:
            raise RuntimeError(f"Shop catalog: {d['error'].get('message')}")
        res = d.get("result") or {}
        if res.get("isError"):
            raise RuntimeError("Shop catalog: " + json.dumps(res.get("content"))[:300])
        return res.get("structuredContent") or {}

    def search(self, query: str, limit: int = 40, max_price_usd: float | None = None) -> list[dict]:
        cat = {"query": query, "context": {"address_country": self.country, "currency": self.currency},
               "filters": {"ships_to": {"country": self.country}}, "pagination": {"limit": limit}}
        if max_price_usd:
            cat["filters"]["price"] = {"max": int(max_price_usd * 100)}
        sc = self._call("search_catalog", {"catalog": cat})
        out = []
        for p in sc.get("products") or []:
            for v in (p.get("variants") or [])[:1]:              # the featured option; others need get_product
                out.append(self._listing(p, v))
        return out

    def _listing(self, p: dict, v: dict) -> dict:
        price = (v.get("price") or {})
        cur = price.get("currency")
        seller = v.get("seller") or {}
        desc = html_text((p.get("description") or {}).get("plain") or (p.get("description") or {}).get("html") or "")
        fields = {"Description": desc[:8000]}
        if v.get("title") and v.get("title") != p.get("title"):
            fields["Option"] = v["title"]
        for o in v.get("options") or v.get("selected_options") or []:
            if isinstance(o, dict) and o.get("name"):
                fields[f"Option: {o['name']}"] = str(o.get("label") or o.get("value") or "")
        if seller.get("name"):
            fields["Seller"] = seller["name"]
        return Listing(shop=f"{seller.get('name') or 'Shopify store'} (Shop)", url=v.get("url") or "",
                       title=p.get("title") or "",
                       price_usd=(price.get("amount") / 100.0) if cur == "USD" and price.get("amount") is not None
                       else None,
                       shipping_usd=None, in_stock=(v.get("availability") or {}).get("available"),
                       brand=str(p.get("vendor") or ""), part_number=str(v.get("sku") or ""), fields=fields,
                       read_at=now(), item_id=v.get("id") or p.get("id") or "").to_dict() | {
            "checkout_url": v.get("checkout_url") or "", "seller_url": seller.get("url") or "",
            "condition": v.get("condition") or []}
