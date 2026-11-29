import asyncio
import json
import unittest

try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "mcp package not installed")
class McpServer(unittest.TestCase):
    def test_tools_and_call(self):
        from benchwright.mcp_server import build_server
        s = build_server()

        async def go():
            names = [t.name for t in await s.list_tools()]
            r = await s.call_tool("bracket_check", {"material": "6061-T6", "length": "120 mm", "width": "40 mm",
                                                    "thickness": "10 mm", "load": "150 N"})
            return names, r
        names, r = asyncio.run(go())
        self.assertEqual(names, ["calc_search", "calc_run", "bracket_check", "design_spec", "design_run",
                                 "design_why", "design_carts", "design_checks", "design_bom", "design_explain"])
        content = r.content if hasattr(r, "content") else r[0] if isinstance(r, tuple) else r
        text = content[0].text
        self.assertEqual(json.loads(text)["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
