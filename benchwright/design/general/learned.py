"""The learned formula table: calculations engcalc's hand-checked tables do not have, found in sources and checked
before any design uses them.

An entry stores only the formula and where it came from: the expression, each variable with its unit and the range
it is valid over, the output and its unit, the source links (and the standard texts that give it), never copied page
text or whole data tables. It is used only when it passes two checks:

  units      the expression evaluated with every variable in its stated unit gives the stated output unit
             (engcalc's dimension engine, units_constants_math.evaluate_expression), and
  agreement  a second, independent source's form of the same relation agrees at three points across the valid range
             (within 1 %), or a worked example from a source is reproduced (within its stated tolerance).

An entry that fails either check stays in learned_quarantine.json and is never used; a design that needed it says
which calculation it could not ground. engcalc's own tables are not touched.

When a run needs a formula that is in neither table, `learn` searches the web (reputable sources only; pirate
textbook hosts are skipped), asks the model to extract the formula as JSON from the page it read, extracts the same
relation from a second page, and checks the pair as above. Offline, or with no model, nothing is learned and the
design reports the calculation as not grounded.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from pathlib import Path

from ... import tools as T
from . import sources as SRC

DATA = Path(__file__).resolve().parent.parent / "data"
TABLE = DATA / "learned_formulas.json"
QUARANTINE = DATA / "learned_quarantine.json"
REL_TOL = 0.01


class NotGrounded(RuntimeError):
    """A calculation the design needs that no table has and no source could be checked for."""

    def __init__(self, topic: str, why: str):
        super().__init__(f"{topic}: {why}")
        self.topic, self.why = topic, why


def _load(p: Path) -> dict:
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"_about": "", "formulas": []}


_CHECKED: dict = {}


def table() -> list[dict]:
    """The usable entries: validated, and passing their checks when this process re-runs them."""
    out = []
    for f in _load(TABLE).get("formulas", []):
        if f.get("status") != "validated":
            continue
        if f["id"] not in _CHECKED:
            _CHECKED[f["id"]] = check(f)
        if _CHECKED[f["id"]]["ok"]:
            out.append(dict(f, check=_CHECKED[f["id"]]))
    return out


def quarantined() -> list[dict]:
    return _load(QUARANTINE).get("formulas", [])


def get(fid: str) -> dict | None:
    return next((f for f in table() if f["id"] == fid), None)


def _vars(entry: dict, values: dict) -> list[str]:
    return [f"{v['name']} = {values[v['name']]} {v['unit'] if v['unit'] not in ('1', '') else ''}".strip()
            for v in entry["variables"]]


def evaluate(entry: dict, values: dict, expression: str | None = None) -> float:
    """values: variable -> number in the variable's stated unit. Returns the output in its stated unit."""
    r = T.run("units_constants_math.evaluate_expression",
              {"expression": expression or entry["expression"], "variables": _vars(entry, values),
               "result_unit": entry["output"]["unit"] if entry["output"]["unit"] not in ("1", "") else None}
              if entry["output"]["unit"] not in ("1", "") else
              {"expression": expression or entry["expression"], "variables": _vars(entry, values)})
    if not r.get("ok"):
        raise ValueError((r.get("error") or {}).get("message", "evaluation failed"))
    return float(r["outputs"]["value"]["value"])


def _points(entry: dict) -> list[dict]:
    """Three test points across each variable's valid range (low quarter, middle, high quarter)."""
    pts = []
    for f in (0.25, 0.5, 0.75):
        p = {}
        for v in entry["variables"]:
            lo, hi = entry["valid_range"][v["name"]]
            p[v["name"]] = lo + f * (hi - lo)
        pts.append(p)
    return pts


def check(entry: dict) -> dict:
    """Run the units and agreement checks. Returns {"units": ..., "agreement": ..., "ok": bool}."""
    out = {"units": None, "agreement": None, "ok": False}
    try:
        mid = _points(entry)[1]
        evaluate(entry, mid)
        out["units"] = "pass: the expression gives " + entry["output"]["unit"] + " from the stated variable units"
    except Exception as e:
        out["units"] = f"fail: {e}"
        return out
    alt = entry.get("second_source", {})
    if alt.get("expression"):
        worst = 0.0
        try:
            for p in _points(entry):
                a, b = evaluate(entry, p), evaluate(entry, p, alt["expression"])
                worst = max(worst, abs(a - b) / max(abs(a), 1e-12))
        except Exception as e:
            out["agreement"] = f"fail: the second source's form does not evaluate ({e})"
            return out
        ok = worst <= REL_TOL
        out["agreement"] = (f"{'pass' if ok else 'fail'}: the second source's form agrees within {worst * 100:.3g} % "
                            f"at three points across the valid range")
        out["ok"] = ok
        return out
    ex = entry.get("worked_example")
    if ex:
        try:
            got = evaluate(entry, ex["inputs"])
        except Exception as e:
            out["agreement"] = f"fail: the worked example does not evaluate ({e})"
            return out
        tol = float(ex.get("rel_tol", REL_TOL))
        err = abs(got - ex["output"]) / max(abs(ex["output"]), 1e-12)
        ok = err <= tol
        out["agreement"] = (f"{'pass' if ok else 'fail'}: reproduces the worked example in {ex['source']} "
                            f"({got:.4g} against {ex['output']:.4g} {entry['output']['unit']}, {err * 100:.2g} %)")
        out["ok"] = ok
        return out
    out["agreement"] = "fail: no second source and no worked example"
    return out


def use(ledger, fid: str, values: dict, topic: str = "") -> float:
    """Evaluate a validated learned formula inside a design: range-checked, recorded in the calculation ledger
    (through evaluate_expression, so the arithmetic is engcalc's) and in the event log with its sources."""
    e = get(fid)
    if e is None:
        bad = next((q for q in quarantined() if q.get("id") == fid), None)
        raise NotGrounded(topic or fid, "in quarantine: " + "; ".join(str(x) for x in (bad or {}).get("check", {}).values())
                          if bad else "not in the learned table")
    for v in e["variables"]:
        lo, hi = e["valid_range"][v["name"]]
        x = values[v["name"]]
        if not (lo <= x <= hi):
            raise NotGrounded(topic or fid, f"{v['name']} = {x:g} {v['unit']} is outside the formula's valid range "
                                            f"{lo:g} to {hi:g}")
    inputs = {"expression": e["expression"], "variables": _vars(e, values)}
    if e["output"]["unit"] not in ("1", ""):
        inputs["result_unit"] = e["output"]["unit"]
    r = ledger.calc("units_constants_math.evaluate_expression", inputs)
    ledger.emit("learned", id=fid, title=e["title"], sources=[s["url"] for s in e["sources"]],
                check=e.get("check"), value=r["value"], unit=e["output"]["unit"])
    ledger.learned_used = getattr(ledger, "learned_used", set()) | {fid}
    return float(r["value"])


# ------------------------------------------------------------------------------------------------ learning online
EXTRACT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["found", "expression", "output_name", "output_unit", "variables", "quote_locator"],
    "properties": {
        "found": {"type": "boolean"},
        "expression": {"type": "string"},
        "output_name": {"type": "string"}, "output_unit": {"type": "string"},
        "variables": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "unit", "description", "low", "high"],
            "properties": {"name": {"type": "string"}, "unit": {"type": "string"}, "description": {"type": "string"},
                           "low": {"type": "number"}, "high": {"type": "number"}}}},
        "quote_locator": {"type": "string"}}}
EXTRACT_SYSTEM = (
    "You extract one engineering formula from a page. Answer only JSON. found: true only if the page states the "
    "formula. expression: the formula's right-hand side in Python syntax (** for powers, sqrt(), pi), using only the "
    "variable names you list. Units like 'N', 'm', 'Pa', 'kg', 's', 'mm', 'in', 'lbf'; '1' for dimensionless. "
    "low and high: the range the page says the formula holds over, or a sensible physical range. quote_locator: the "
    "section or equation number where the page gives it. Do not copy page text.")


def _search(query: str, n: int = 5) -> list[str]:
    raw = SRC._get("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query}))
    urls = []
    for m in re.finditer(r'href="//duckduckgo\.com/l/\?uddg=([^&"]+)', raw or ""):
        u = urllib.parse.unquote(m.group(1))
        if u.startswith("http") and not any(h in u for h in SRC.SKIP_HOSTS) and u not in urls:
            urls.append(u)
    if not urls:                                     # Wikipedia's own search as the fallback
        t = SRC.wiki_search(query)
        if t:
            urls.append("https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")))
    return urls[:n]


def _excerpt(txt: str, words: list[str], n: int = 6000) -> str:
    low = txt.lower()
    at = min([low.find(w) for w in words if low.find(w) >= 0] or [0])
    return txt[max(0, at - 1500): max(0, at - 1500) + n]


def learn(topic: str, query: str, output_unit: str, llm, ledger=None) -> dict:
    """Try to learn a formula for `topic` online. Returns the entry (validated or quarantined)."""
    if llm is None:
        raise NotGrounded(topic, "no model is running to read a source, so nothing could be learned")
    urls = _search(query)
    if not urls:
        raise NotGrounded(topic, "the search found no source (offline?)")
    got = []
    for u in urls:
        txt = SRC.page_text(u)
        if not txt:
            continue
        m = llm.ask_json("general", EXTRACT_SYSTEM, f"Formula wanted: {topic} (output in {output_unit}).\n\nPage "
                         f"({u}):\n" + _excerpt(txt, query.lower().split()), EXTRACT_SCHEMA, name="learn_extract")
        if isinstance(m, dict) and m.get("found") and m.get("expression") and m.get("variables"):
            got.append((u, m))
        if len(got) == 2:
            break
    if not got:
        entry = {"id": "learned." + re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_"), "title": topic,
                 "status": "quarantined", "query": query, "sources": [{"url": u} for u in urls],
                 "check": {"extraction": "fail: no page read gave the formula"}, "added": time.strftime("%Y-%m-%d")}
        _store(entry)
        raise NotGrounded(topic, "no source read gave the formula")
    u1, m1 = got[0]
    entry = {"id": "learned." + re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_"), "title": topic,
             "expression": m1["expression"], "output": {"name": m1["output_name"], "unit": m1["output_unit"]},
             "variables": [{k: v[k] for k in ("name", "unit", "description")} for v in m1["variables"]],
             "valid_range": {v["name"]: [v["low"], v["high"]] for v in m1["variables"]},
             "sources": [{"url": u1, "locator": m1.get("quote_locator", "")}], "added": time.strftime("%Y-%m-%d"),
             "found_by": "a Benchwright run: web search, model extraction"}
    if len(got) > 1:
        u2, m2 = got[1]
        entry["sources"].append({"url": u2, "locator": m2.get("quote_locator", "")})
        names = {v["name"] for v in m1["variables"]}
        if names == {v["name"] for v in m2["variables"]}:
            entry["second_source"] = {"url": u2, "expression": m2["expression"]}
    entry["check"] = check(entry) if entry.get("second_source") or entry.get("worked_example") else \
        {"units": None, "agreement": "fail: only one source gave it", "ok": False}
    entry["status"] = "validated" if entry["check"].get("ok") else "quarantined"
    _store(entry)
    if ledger is not None:
        ledger.emit("learn", id=entry["id"], status=entry["status"], sources=[s["url"] for s in entry["sources"]],
                    check=entry["check"])
    if entry["status"] != "validated":
        raise NotGrounded(topic, "found but failed its checks: " + str(entry["check"].get("agreement")))
    return entry


def _store(entry: dict) -> None:
    path = TABLE if entry.get("status") == "validated" else QUARANTINE
    d = _load(path)
    d["formulas"] = [f for f in d.get("formulas", []) if f.get("id") != entry["id"]] + [entry]
    path.write_text(json.dumps(d, indent=1), encoding="utf-8")


def recheck_all() -> list[tuple[str, dict]]:
    """Re-run every entry's checks (the test suite does this); an entry that fails moves to quarantine."""
    out = []
    d = _load(TABLE)
    keep = []
    for e in d.get("formulas", []):
        c = check(e)
        out.append((e["id"], c))
        if c["ok"]:
            keep.append(e)
        else:
            e["status"], e["check"] = "quarantined", c
            _store(e)
    return out
