"""The picker's records: what a part must meet (Req, ReqSet), what a shop's listing says (Listing), a value read from
a listing with the field it came from (Value), and the outcome for one part (Pick).

Requirements are data. A block's rules build a ReqSet from calculator outputs; the picker never needs code per part
type, only the spec keys in extract.SPECS.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field


@dataclass
class Req:
    key: str                     # a spec key from extract.SPECS ("kv", "current_a", "mount_mm", "words", ...)
    op: str                      # ">=", "<=", "between", "==", "in", "has_any", "has_all", "has_none", "stated"
    value: object                # number, [lo, hi], list of allowed values or words
    unit: str = ""               # the unit of value, for display
    why: str = ""                # one plain sentence: why the part needs this (shown in the BOM)
    by: str = ""                 # where the number came from: a calculator id or a rule id
    must: bool = True            # False: preferred, not required (counts toward completeness only)

    def text(self) -> str:
        v = self.value
        if self.op == "stated":
            return f"{self.key} stated"
        if self.op == "between":
            return f"{self.key} {v[0]:g}-{v[1]:g} {self.unit}".strip()
        if self.op in ("in", "has_any"):
            return f"{self.key} one of {', '.join(map(str, v))}"
        if self.op == "has_all":
            return f"{self.key} all of {', '.join(map(str, v))}"
        return f"{self.key} {self.op} {v:g} {self.unit}".strip() if isinstance(v, (int, float)) else \
            f"{self.key} {self.op} {v}"


@dataclass
class ReqSet:
    role: str                    # "motor", "propeller", "flight battery", ...
    query: str                   # search words, built by the block's rules from the requirements
    reqs: list                   # list[Req]
    qty: int = 1                 # how many the build needs
    does: str = ""               # one plain sentence: what this part does
    alt_queries: list = field(default_factory=list)
    max_items: int = 8           # product pages read per search

    def to_dict(self) -> dict:
        return {"role": self.role, "query": self.query, "qty": self.qty, "does": self.does,
                "reqs": [asdict(r) for r in self.reqs]}


@dataclass
class Value:
    v: object                    # a number, a list of numbers (variants), or a string
    field: str                   # where on the listing: "title", "Technical Details: Item Weight", ...
    text: str                    # the words it was read from
    listing: str = ""            # the listing url when it came from another listing of the same product


@dataclass
class Listing:
    shop: str
    url: str
    title: str
    price_usd: float | None = None
    shipping_usd: float | None = None      # None: not stated
    in_stock: bool | None = None           # None: not stated
    brand: str = ""
    part_number: str = ""
    fields: dict = field(default_factory=dict)   # field name -> text, everything the page states
    read_at: str = ""
    item_id: str = ""                      # ASIN, Shopify handle, ...

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Listing":
        return Listing(**{k: d.get(k) for k in Listing.__dataclass_fields__ if k in d})


@dataclass
class Pick:
    role: str
    reqset: dict
    listing: dict | None                   # the chosen Listing as a dict, or None
    proof: list                            # per requirement: {req, ok, value, field, text, listing}
    qty: int
    packs: int = 1                         # how many listings to buy (a 4-pack covers 4)
    unit_price: float | None = None        # price of one listing
    total: float | None = None
    status: str = "verified"               # verified | generic, unverified
    screened: list = field(default_factory=list)   # every candidate: shop, title, url, price, ok, failed reqs
    notes: list = field(default_factory=list)
    searched: list = field(default_factory=list)   # (shop, query, how) the search went to
    stated: dict = field(default_factory=dict)     # every spec the chosen listing (or one of the same product) states

    def to_dict(self) -> dict:
        return asdict(self)


def product_name(title: str) -> str:
    """A listing's product name for the bill: its title without the compatibility tail shops add ("... Camera Module
    for X and Y", "... Motor Compatible with Z"), when what is left still names the product (three words or more)."""
    import re
    t = re.sub(r"\s+", " ", title or "").strip()
    m = re.search(r"\s(?:for|compatible with|fits|works with)\s", t, re.I)
    if m:
        head = t[:m.start()].rstrip(" ,-–|/")
        if len(head.split()) >= 3:
            return head
    return t


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
