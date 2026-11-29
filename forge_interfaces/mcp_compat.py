"""FastMCP import shim. mcp 2.x renamed FastMCP -> MCPServer (same decorator / run / streamable_http_app API);
the venv pins mcp==2.3.0 (same as local-engineer). Used by forge.server and pcb_agent.server."""
from __future__ import annotations

try:
    from mcp.server.fastmcp import FastMCP  # mcp 1.x
except ModuleNotFoundError:  # pragma: no cover - depends on installed mcp version
    from mcp.server.mcpserver import MCPServer as FastMCP  # mcp 2.x

__all__ = ["FastMCP"]
