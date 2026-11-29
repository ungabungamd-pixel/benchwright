"""engcalc as an MCP server, so any MCP client (Lemonade-backed chat apps, Claude Desktop, VS Code, Continue,
Open WebUI with MCP) can use the same 853 cited calculators.

    benchwright mcp                         # stdio (what most desktop clients launch)
    benchwright mcp --http --port 8765      # Streamable HTTP at http://127.0.0.1:8765/mcp

Tools: calc_search, calc_run (the same two the agent uses) and bracket_check (the photo demo's chain, from numbers),
and the drone design pipeline: design_spec, design_run, design_why, design_carts, design_checks, design_bom,
design_explain. The client's own
model (any Lemonade model) reads the request and sets the spec; the pipeline does the engineering.
Needs the `mcp` package (pip install "benchwright[mcp]"). Works with mcp 1.x (FastMCP) and 2.x (MCPServer).
"""
from __future__ import annotations

import json
from typing import Any

from . import tools, vision

INSTRUCTIONS = ("Benchwright designs physical hardware projects. Call design_hardware only when the user asks for "
                "something physical to be designed or built (a drone, a slingshot, a weather station ...); for "
                "anything else answer as normal chat and call no tool. design_hardware checks the intent itself and "
                "builds nothing for plain chat. After a design runs, more tools appear: calc_search and calc_run "
                "for any calculation (give every input as a string with its unit; never do arithmetic yourself), "
                "and design_why, design_checks, design_bom, design_explain for the finished run.")


class _Collect:
    """Stands in for the server while the hidden tools are defined, so they can be registered later."""

    def __init__(self):
        self.items = []

    def tool(self, description: str = ""):
        def deco(fn):
            self.items.append((fn, description))
            return fn
        return deco


def _server_class():
    try:
        from mcp.server.mcpserver import MCPServer  # mcp >= 2
        return MCPServer
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP  # mcp 1.x
            return FastMCP
        except ImportError as e:
            raise SystemExit('The MCP server needs the mcp package: pip install "benchwright[mcp]"') from e


def build_server(reveal_all: bool | None = None):
    """One entry tool (design_hardware) until a design request comes in; then every other tool. With Benchwright
    switched off (`benchwright bench off`) no tool at all. BENCHWRIGHT_MCP_ALL=1 shows every tool from the start."""
    import os
    from . import intent
    Server = _server_class()
    server = Server("benchwright", instructions=INSTRUCTIONS)
    if not intent.enabled():
        return server
    hidden = _Collect()
    _hidden_tools(hidden)
    state = {"open": False}

    def reveal() -> bool:
        if state["open"]:
            return False
        for fn, desc in hidden.items:
            server.tool(description=desc)(fn)
        state["open"] = True
        return True

    @server.tool(description="Design a physical hardware project from one plain-English sentence (a drone, an RC car, "
                 "a slingshot, a 3D scanner, a weather station, a kitchen scale ...). Returns the cost, every stated "
                 "requirement with pass or fail, the failed checks and the package folder (report, bill of "
                 "materials, build book, STEP/STL, wiring, firmware, calculations). It first checks the message is a "
                 "request to design something physical; if it is not, it builds nothing and says so: answer it as "
                 "normal chat. electronics / mechanical apply to drones only: auto, custom or buy / auto, print, "
                 "service or buy.")
    async def design_hardware(request: str, electronics: str = "auto", mechanical: str = "auto") -> str:
        ok, why = intent.is_design_request(request)
        if not ok:
            return json.dumps({"intent": "chat", "why": why, "built": False,
                               "note": "Not a request to design something physical: answer it as normal chat."})
        out = _design_any(request, electronics, mechanical)
        if reveal():
            try:                                       # tell the client the tool list grew
                await server.get_context().session.send_tool_list_changed()
            except Exception:
                pass
        return out

    if reveal_all or os.environ.get("BENCHWRIGHT_MCP_ALL", "") in ("1", "true"):
        reveal()
    return server


def _design_any(request: str, electronics: str, mechanical: str) -> str:
    """Any project, through whichever path its words call for (drone, ground vehicle, general)."""
    import io
    import re
    import time
    from contextlib import redirect_stdout
    from .design import pipeline
    name = time.strftime("%Y%m%d-%H%M%S-") + re.sub(r"[^a-z0-9]+", "-", request.lower())[:40].strip("-")
    out = _runs_root() / name
    with redirect_stdout(io.StringIO()):               # stdio transport: nothing may reach stdout but MCP
        d, ledger, _ = pipeline.run(request, out, llm=None, sink=None,
                                    electronics=None if electronics == "auto" else electronics,
                                    mechanical=None if mechanical == "auto" else mechanical)
    reqs = d.numbers.get("requirements") or []
    return json.dumps({
        "intent": "design", "built": True, "run": str(out), "cost_usd": round(d.cost(), 2),
        "requirements": [{k: r.get(k) for k in ("id", "label", "rule", "want", "measured", "ok", "gap")} for r in reqs],
        "failed_checks": [{"id": c.id, "message": c.message} for c in d.failed],
        "package": d.files.get("package_dir"), "zip": d.files.get("package_zip"),
        "calculations": sum(1 for e in ledger.events if e.get("kind") == "calc")}, default=str)


def _hidden_tools(server) -> None:
    @server.tool(description=tools.schemas()[0]["function"]["description"])
    def calc_search(query: str, domain: str | None = None) -> str:
        args: dict[str, Any] = {"query": query}
        if domain:
            args["domain"] = domain
        return json.dumps(tools.dispatch("calc_search", args))

    @server.tool(description=tools.schemas()[1]["function"]["description"])
    def calc_run(id: str, inputs: dict[str, Any]) -> str:
        return json.dumps(tools.dispatch("calc_run", {"id": id, "inputs": inputs}))

    @server.tool(description="Strength check of a rectangular cantilever bracket with an end load: material, "
                             "section, deflection, bending stress and safety factor, every step cited. Dimensions "
                             "as strings with units, e.g. length='120 mm', load='150 N'.")
    def bracket_check(material: str, length: str, width: str, thickness: str, load: str,
                      required_safety_factor: float = 2.0) -> str:
        def q(s: str) -> dict:
            num, _, unit = s.strip().partition(" ")
            return {"value": float(num), "unit": unit.strip() or "mm", "confidence": 1.0}
        ex = {"material": material, "length": q(length), "width": q(width), "thickness": q(thickness),
              "load": q(load)}
        chk = vision.check_bracket(ex, required_safety_factor)
        return json.dumps({"verdict": chk.verdict, "summary": chk.summary, "numbers": chk.numbers,
                           "trace": [t.render() for t in chk.trace]})

    _design_tools(server)


def _runs_root():
    import os
    from pathlib import Path
    return Path(os.environ.get("BENCHWRIGHT_RUNS", Path.home() / "benchwright-runs"))


def _run_dir(run: str):
    from pathlib import Path
    p = Path(run)
    if not p.is_absolute():
        p = _runs_root() / run
    if not (p / "design.json").exists():
        raise ValueError(f"no finished design at {p}; run design_run first")
    return p


def _design_tools(server) -> None:
    from dataclasses import fields

    @server.tool(description="Read a drone request (plain English) into a design spec: rotors, use, payload grams, "
                 "flight minutes, thrust-to-weight target, budget, size limit, GPS, FPV camera, frame material. Uses "
                 "fixed rules; check each field against the request and pass corrections to design_run. "
                 "'source' says where each field came from.")
    def design_spec(request: str) -> str:
        from .design.spec import build_spec
        spec, notes = build_spec(request, None)
        return json.dumps({"spec": spec.to_dict(), "notes": notes})

    @server.tool(description="Design a buildable drone from a request: sizes motors, props, ESCs and battery from a "
                 "parts catalog with engcalc, places everything, draws a KiCad power board, models the printed "
                 "frame in CadQuery, plans the wiring harness, loops on the real mass, checks balance, clearances "
                 "and printability, writes firmware settings, optionally makes cheaper / better / sexier variants, "
                 "and writes a step-by-step build book (PDF). spec: fields to override from design_spec. "
                 "electronics: custom (Benchwright designs the PCB), buy (off-the-shelf boards only) or auto; "
                 "mechanical: print, service (send the files out), buy (a frame, where one fits) or auto. auto takes "
                 "the cheapest path that meets the request; ask the user which they prefer before the first run. "
                 "Every requirement stated in the request is a hard rule: if no design meets "
                 "them all, the run stops before the build book and says which one fails, by how much, and the "
                 "closest options. allow: requirement ids to let go anyway (e.g. ['REQ-BUDGET']), logged in the "
                 "report. carts: also build one cart per shop, links checked when online (needs the web; never signs in or buys). "
                 "Returns the summary, failed checks and file paths; run is the handle for the other design_ "
                 "tools.")
    def design_run(request: str, spec: dict[str, Any] | None = None, optimise: bool = True, manual: bool = True,
                   run: str | None = None, allow: list[str] | None = None, carts: bool = False,
                   electronics: str = "auto", mechanical: str = "auto") -> str:
        import io
        import re
        import time
        from contextlib import redirect_stdout
        from .design import pipeline
        from .design.spec import build_spec
        base, _ = build_spec(request, None)
        allowed = {f.name for f in fields(base)} - {"request", "source"}
        bad = sorted(set(spec or {}) - allowed)
        if bad:
            return json.dumps({"error": f"unknown spec fields {bad}; allowed: {sorted(allowed)}"})
        for k, v in (spec or {}).items():
            setattr(base, k, v)
            base.source[k] = "client"
        for k, v, opts in (("electronics", electronics, ("auto", "custom", "buy")),
                           ("mechanical", mechanical, ("auto", "print", "service", "buy"))):
            if v not in opts:
                return json.dumps({"error": f"{k} must be one of {list(opts)}"})
            if v != "auto":
                setattr(base, k, v)
                base.source[k] = "client"
        name = run or time.strftime("%Y%m%d-%H%M%S-") + re.sub(r"[^a-z0-9]+", "-", request.lower())[:40].strip("-")
        out = _runs_root() / name
        with redirect_stdout(io.StringIO()):           # stdio transport: nothing may reach stdout but MCP
            d, ledger, res = pipeline.run(request, out, llm=None, sink=None, optimise=optimise, manual=manual,
                                          spec=base, allow=allow, carts=carts)
        n = d.numbers
        from .design import requirements as RQ
        blocked = RQ.unmet(d)
        return json.dumps({
            "run": str(out), "variant": d.variant, "cost_usd": round(d.cost(), 2), "mass_g": round(d.mass_g()),
            "flight_min": n.get("flight_min"), "thrust_to_weight": n.get("tw"),
            "parts": {k: v.get("id", v.get("name")) for k, v in d.parts.items() if isinstance(v, dict)},
            "failed_checks": [{"id": c.id, "message": c.message} for c in d.failed],
            "scores": (res.get("scores") if isinstance(res, dict) else None),
            "sourcing": {k: {kk: v.get(kk) for kk in ("choice", "why")} for k, v in n.get("sourcing", {}).items()},
            "files": d.files, "calculations": sum(1 for e in ledger.events if e.get("kind") == "calc"),
            "requirements": [{k: r.get(k) for k in ("id", "label", "source_text", "want", "measured", "ok", "allowed")}
                             for r in n.get("requirements", [])],
            "stopped": bool(blocked),
            "requirements_not_met": (out / "requirements_not_met.md").read_text(encoding="utf-8") if blocked
            else None,
            "out_of_scope": n.get("out_of_scope", []),
            "carts": [{k: c.get(k) for k in ("shop", "total", "url", "file", "ok", "checked")}
                      for c in (n.get("carts") or {}).get("shops", [])]},
            default=str)

    @server.tool(description="Why each bought part of a finished design run was chosen: what it is for, which "
                 "stated requirement it serves (or which physical need), the alternatives and why they lost, and "
                 "its margin. Also the requirement traceability table and anything dropped as out of scope.")
    def design_why(run: str) -> str:
        d = json.loads((_run_dir(run) / "design.json").read_text(encoding="utf-8"))
        n = d.get("numbers", {})
        return json.dumps({"parts": n.get("rationale", []), "requirements": n.get("requirements", []),
                           "derived_needs": n.get("derived_needs", []), "out_of_scope": n.get("out_of_scope", [])},
                          default=str)

    @server.tool(description="Carts for a finished design run: picks a shop for each part on price, stock, "
                 "shipping and the number of orders, builds one cart link or upload file per shop (Shopify hobby "
                 "shops, Amazon, LCSC, JLCPCB, Mouser and DigiKey files, search links for the rest), and opens "
                 "every link as a visitor to check it. Needs the web. Never signs in, never pays, never buys.")
    def design_carts(run: str) -> str:
        from .design import carts as CT
        rd = _run_dir(run)
        d = json.loads((rd / "design.json").read_text(encoding="utf-8"))
        res = CT.fetch(d, rd, online=CT.probe())
        return json.dumps(res, default=str)

    @server.tool(description="Every check of a finished design run (mass match, thrust, endurance, ESC current, "
                 "board DRC/ERC and traces, arm strength, sag and resonance, wiring drop and bends, balance, prop "
                 "clearance, print bed fit): id, pass or fail, severity, message, value and limit.")
    def design_checks(run: str, failed_only: bool = False) -> str:
        d = json.loads((_run_dir(run) / "design.json").read_text(encoding="utf-8"))
        cs = [c for c in d["checks"] if not (failed_only and c["ok"])]
        return json.dumps(cs, default=str)

    @server.tool(description="Bill of materials of a finished design run: each line's kind, part, quantity, unit "
                 "price, total and mass, plus the totals.")
    def design_bom(run: str) -> str:
        d = json.loads((_run_dir(run) / "design.json").read_text(encoding="utf-8"))
        return json.dumps({"bom": d["bom"], "cost_usd": d["cost_usd"], "mass_g": d["mass_g"]}, default=str)

    @server.tool(description="The engcalc calculations behind a finished design run, with inputs, outputs and "
                 "citations. topic filters by calculator id or stage (e.g. 'propeller', 'battery', 'wire', 'arm'); "
                 "empty returns the list of calculator ids used.")
    def design_explain(run: str, topic: str = "", limit: int = 12) -> str:
        lines = next(p for p in (_run_dir(run) / "calculations.jsonl", _run_dir(run) / "calculations.json")
                     if p.exists()).read_text(encoding="utf-8").splitlines()
        items = [e for e in (json.loads(l) for l in lines if l.strip()) if e.get("kind") == "calc"]
        if not topic:
            return json.dumps(sorted({str(c.get("calc") or c.get("id")) for c in items if isinstance(c, dict)}))
        t = topic.lower()
        hit = [c for c in items if isinstance(c, dict) and t in json.dumps(c, default=str).lower()]
        return json.dumps(hit[:limit], default=str)


def main(http: bool = False, host: str = "127.0.0.1", port: int = 8765) -> None:
    server = build_server()
    if http:
        try:
            server.run("streamable-http", host=host, port=port)
        except TypeError:  # mcp 1.x takes host/port from settings
            server.settings.host, server.settings.port = host, port
            server.run("streamable-http")
    else:
        server.run("stdio")
