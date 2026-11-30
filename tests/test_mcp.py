import asyncio
import json
import unittest

try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False

import importlib.util
HAVE_CAD = all(importlib.util.find_spec(m) for m in ("cadquery", "shapely", "matplotlib", "trimesh"))


@unittest.skipUnless(HAVE_MCP, "mcp package not installed")
class McpServer(unittest.TestCase):
    def test_tools_and_call(self):
        from benchwright.mcp_server import build_server
        s = build_server(reveal_all=True)

        async def go():
            names = [t.name for t in await s.list_tools()]
            r = await s.call_tool("bracket_check", {"material": "6061-T6", "length": "120 mm", "width": "40 mm",
                                                    "thickness": "10 mm", "load": "150 N"})
            return names, r
        names, r = asyncio.run(go())
        self.assertEqual(names, ["design_hardware", "calc_search", "calc_run", "bracket_check", "design_spec",
                                 "design_run", "design_why", "design_carts", "design_checks", "design_bom",
                                 "design_explain"])
        content = r.content if hasattr(r, "content") else r[0] if isinstance(r, tuple) else r
        text = content[0].text
        self.assertEqual(json.loads(text)["verdict"], "PASS")


    def test_one_entry_tool_and_intent(self):
        import os
        import tempfile
        from benchwright.mcp_server import build_server
        s = build_server()

        async def names():
            return [t.name for t in await s.list_tools()]

        async def call(text):
            r = await s.call_tool("design_hardware", {"request": text})
            content = r.content if hasattr(r, "content") else r[0] if isinstance(r, tuple) else r
            return json.loads(content[0].text)
        self.assertEqual(asyncio.run(names()), ["design_hardware"])         # one tool until a design is asked for
        r = asyncio.run(call("how do slingshots work?"))
        self.assertEqual((r["intent"], r["built"]), ("chat", False))
        self.assertEqual(asyncio.run(names()), ["design_hardware"])
        if not HAVE_CAD:                                                       # a design run needs the cad extra
            self.skipTest("design run needs CadQuery, shapely, matplotlib and trimesh (pip install -e .[cad])")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BENCHWRIGHT_RUNS"] = tmp
            try:
                r = asyncio.run(call("a phone stand"))
            finally:
                del os.environ["BENCHWRIGHT_RUNS"]
        self.assertTrue(r["built"])
        self.assertIn("calc_run", asyncio.run(names()))                       # the rest appear after a design

    def test_off_switch(self):
        import os
        import tempfile
        from benchwright import intent
        from benchwright.mcp_server import build_server
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BENCHWRIGHT_SETTINGS"] = os.path.join(tmp, "settings.json")
            try:
                intent.set_enabled(False)
                self.assertEqual(asyncio.run(build_server().list_tools()), [])
                intent.set_enabled(True)
                self.assertEqual(len(asyncio.run(build_server().list_tools())), 1)
            finally:
                del os.environ["BENCHWRIGHT_SETTINGS"]


class Intent(unittest.TestCase):
    def test_design_or_chat(self):
        from benchwright.intent import is_design_request as d
        for t in ("a slingshot", "build me a weather station", "I want a drone that carries 300 g",
                  "design a kitchen scale up to 5 kg", "can you make a desk lamp with a dimmer"):
            self.assertTrue(d(t)[0], t)
        for t in ("how do drones fly?", "what is a load cell", "thanks!", "tell me about slingshots",
                  "summarise this email", "the slingshot I built broke"):
            self.assertFalse(d(t)[0], t)


if __name__ == "__main__":
    unittest.main()
