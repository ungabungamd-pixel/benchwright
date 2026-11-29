"""Bridge between the agent and engcalc: the two tool schemas, dispatch, and a readable trace of every call.

engcalc exposes its ~850 calculators and 121 cited tables through two tools (calc_search, calc_run), so a small
local model sees two tight schemas instead of hundreds. Every number in an answer must come from a calc_run result.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Any

from .config import REPO_ROOT

_ENGCALC_DIR = REPO_ROOT / "engcalc"
# From a checkout, the repo's engcalc/ folder (which holds the engcalc package) would import as an empty namespace
# package, so put the real package directory first and drop any namespace stub before importing.
if (_ENGCALC_DIR / "engcalc" / "tool.py").exists():
    if str(_ENGCALC_DIR) not in sys.path:
        sys.path.insert(0, str(_ENGCALC_DIR))
    _stub = sys.modules.get("engcalc")
    if _stub is not None and getattr(_stub, "__file__", None) is None:
        del sys.modules["engcalc"]
from engcalc import tool as _tool  # noqa: E402

TOOL_NAMES = _tool.TOOL_NAMES


def schemas() -> list[dict]:
    """OpenAI 'tools' list for Lemonade's /chat/completions."""
    return _tool.tool_schemas()


def dispatch(name: str, arguments: Any) -> dict:
    """Run one tool call. Arguments may be a JSON string (as models send them) or a dict. Never raises."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError as e:
            return {"ok": False, "error": {"code": "BAD_REQUEST",
                                           "message": f"tool arguments are not valid JSON: {e}",
                                           "fix": "send the arguments as one JSON object"}}
    return _tool.dispatch(name, arguments)


def run(calc_id: str, inputs: dict, output_units: dict | None = None) -> dict:
    """calc_run from Python (not from a model), optionally asking for outputs in given units, e.g. {"stress": "MPa"}."""
    return _tool.calc_run(calc_id, inputs, output_units=output_units)


@dataclass
class TraceStep:
    """One tool call as a human (or a judge) would want to read it."""
    tool: str
    arguments: dict
    ok: bool
    calc_id: str | None = None
    inputs_used: dict = field(default_factory=dict)
    outputs: dict = field(default_factory=dict)
    formula: list = field(default_factory=list)
    citations: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    error: dict | None = None
    top_results: list = field(default_factory=list)

    @classmethod
    def from_call(cls, name: str, arguments: Any, result: dict) -> "TraceStep":
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {"_raw": arguments}
        step = cls(tool=name, arguments=arguments or {}, ok=bool(result.get("ok")), error=result.get("error"))
        if name == "calc_run" and step.ok:
            step.calc_id = result.get("id")
            # what the caller gave (choice inputs such as a material carry their value, not a 'given' string)
            step.inputs_used = {k: (v.get("given") if v.get("given") is not None else v.get("value"))
                                for k, v in (result.get("inputs_used") or {}).items()
                                if v.get("given") is not None or isinstance(v.get("value"), str)}
            step.outputs = {k: v.get("text") for k, v in (result.get("outputs") or {}).items()}
            step.formula = result.get("formula") or []
            step.citations = result.get("citations") or []
            step.warnings = result.get("warnings") or []
        elif name == "calc_search" and step.ok:
            step.top_results = [r.get("id") for r in (result.get("results") or [])[:3]]
        return step

    def render(self) -> str:
        if self.tool == "calc_search":
            q = self.arguments.get("query", "")
            return f"calc_search({q!r}) -> {', '.join(self.top_results) or 'no match'}"
        if not self.ok:
            code = (self.error or {}).get("code", "ERROR")
            return f"calc_run({self.arguments.get('id')}) -> {code}: {(self.error or {}).get('fix', '')}"
        ins = ", ".join(f"{k}={v}" for k, v in self.inputs_used.items())
        items = list(self.outputs.items())
        outs = ", ".join(f"{k}={v}" for k, v in items[:5]) + (f", +{len(items) - 5} more" if len(items) > 5 else "")
        cite = self.citations[0].split(",")[0] if self.citations else "uncited"
        return f"calc_run({self.calc_id}: {ins}) -> {outs}  [{cite}]"


def compact_result(result: dict, max_chars: int = 6000) -> str:
    """The JSON a model sees as the tool message. Trims long search results so small context windows survive."""
    text = json.dumps(result, ensure_ascii=False)
    if len(text) <= max_chars:
        return text
    slim = dict(result)
    for key in ("citations", "assumptions"):
        if isinstance(slim.get(key), list):
            slim[key] = slim[key][:1]
    if isinstance(slim.get("results"), list):
        slim["results"] = slim["results"][:3]
    text = json.dumps(slim, ensure_ascii=False)
    return text[:max_chars]
