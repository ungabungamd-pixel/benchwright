"""The part picker for a run: which shops it reads, how a recording is replayed and which shop rules apply. Kept
apart from the design stages so it loads without the CAD toolkit."""
from __future__ import annotations

from pathlib import Path


def make_picker(out: Path, llm, online: bool, ledger, shops: list | None = None):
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
