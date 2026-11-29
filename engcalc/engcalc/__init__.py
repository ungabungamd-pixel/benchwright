"""engcalc - cited engineering calculators for a local-AI harness. Python standard library only.

Two-tool harness interface (engcalc/tool.py):

    from engcalc import calc_search, calc_run, dispatch, tool_schemas
    tools = tool_schemas()                              # register with the LLM runtime
    dispatch("calc_search", '{"query": "plane wall conduction"}')
    dispatch("calc_run", {"id": "thermal.plane_wall_conduction", "inputs": {"k": "1.7 W/(m*K)", ...}})

Single-tool interface (engcalc/core/api.py): handle({"action": "search", "query": "..."}), tool_schema().
"""
from __future__ import annotations

__version__ = "0.1.0"

from .core.api import handle, handle_json, tool_schema  # noqa: E402
from .tool import calc_run, calc_search, dispatch, dispatch_json, tool_schemas  # noqa: E402

__all__ = ["handle", "handle_json", "tool_schema", "calc_search", "calc_run", "dispatch", "dispatch_json",
           "tool_schemas", "__version__"]
