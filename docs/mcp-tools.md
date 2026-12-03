# MCP tools reference

`benchwright mcp` serves engcalc (862 cited calculators and 125 lookup tables) and the design pipeline as an MCP
server. Any MCP client can call these tools: a chat app backed by a Lemonade model, Claude Code, OpenCode, Codex,
Junie, Cursor or VS Code. The client's own model reads the request and decides which tool to call. The tools do the
engineering. **None of the tools calls Lemonade, needs a GPU or needs the web.**

**One entry tool.** At connect the server shows only `design_hardware(request)`. It first asks whether the message
is a request to design something physical (`benchwright/intent.py`: it must name a physical thing and ask for one to
be made; questions and plain chat are not): if not, it returns `{"intent": "chat", "built": false}` at once and
builds nothing. If it is, it designs the project through the one design path, returns the cost, every requirement
with pass or fail, the failed checks and the package folder, and then registers the tools below and tells the client
the tool list changed. Set `BENCHWRIGHT_MCP_ALL=1` to show every tool from the start.

**Off switch.** `benchwright bench off` writes `{"enabled": false}` to `~/.benchwright/settings.json`
(`BENCHWRIGHT_SETTINGS` overrides the path); the server then shows no tools at all. `benchwright bench on` turns them
back on, `benchwright bench status` says which. `benchwright install` also adds a `/bench` command to Claude Code that
runs it. Restart the agent's MCP servers after switching.

The server is defined in `benchwright/mcp_server.py`. The two calculator tools are thin wrappers over engcalc's
harness API in `engcalc/engcalc/tool.py`, reached through `benchwright/tools.py`.

Everything below was run on mcp 2.3.0 with Python 3.13. Absolute paths in outputs are shortened to `~`, and design
run folders are shown as `$BENCHWRIGHT_RUNS/...`.

## Index

| Tool | What it does | Needs |
|---|---|---|
| [`design_hardware`](#design_hardware) | The entry tool: checks the message asks for something physical, then designs it | CadQuery and the design extras |
| [`calc_search`](#calc_search) | Find calculators and lookup tables for a task in plain words | nothing |
| [`calc_run`](#calc_run) | Run one calculator or table lookup with inputs given as `"value unit"` strings | nothing |
| [`bracket_check`](#bracket_check) | Strength and deflection check of a rectangular cantilever bracket with an end load | nothing |
| [`design_spec`](#design_spec) | Read a request into its stated requirements and the sub-assemblies the rules break it into | nothing |
| [`design_run`](#design_run) | Design any project from a request: requirements, sizing, parts, CAD, checks, wiring, firmware, build book | CadQuery and the design extras |
| [`design_why`](#design_why) | The parts of a finished run, the requirement trace and the assumptions | a finished run |
| [`design_checks`](#design_checks) | Every check of a finished run with pass or fail, value and limit | a finished run |
| [`design_bom`](#design_bom) | Bill of materials of a finished run with totals | a finished run |
| [`design_explain`](#design_explain) | The engcalc calculations behind a finished run, filtered by topic | a finished run |

Other sections: [Starting the server](#starting-the-server), [Registering it with clients](#registering-it-with-clients-benchwright-install),
[Client config example](#client-config-example), [Listing the tools yourself](#listing-the-tools-yourself),
[Calling tools from a script](#calling-tools-from-a-script), [How results and errors come back](#how-results-and-errors-come-back),
[engcalc calculator domains](#engcalc-calculator-domains), [Environment variables](#environment-variables),
[Notes](#notes).

## Starting the server

The server needs the `mcp` package (`pip install -e ".[mcp]"` from the repo root). It works with mcp 1.x (FastMCP)
and 2.x (MCPServer); `_server_class()` in `mcp_server.py` picks whichever is installed. Without the package the
command exits with an install hint.

```
$ benchwright mcp --help
usage: benchwright mcp [-h] [--http] [--host HOST] [--port PORT]

options:
  -h, --help   show this help message and exit
  --http
  --host HOST
  --port PORT
```

| Option | Default | Meaning |
|---|---|---|
| (none) | stdio | Speak MCP over stdin and stdout. This is what desktop clients and coding agents launch. |
| `--http` | off | Serve Streamable HTTP instead of stdio. The endpoint is `http://<host>:<port>/mcp`. |
| `--host` | `127.0.0.1` | Address to bind in HTTP mode. Only this machine can reach the default. |
| `--port` | `8765` | Port in HTTP mode. |

stdio:

```
benchwright mcp
```

The process waits for a client on stdin. You normally do not run this by hand; the client starts it.

HTTP:

```
$ benchwright mcp --http --port 8765
INFO:     Started server process [2854]
INFO:     Waiting for application startup.
StreamableHTTP session manager started
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8765 (Press CTRL+C to quit)
```

Stop it with Ctrl+C. The server name it reports to clients is `benchwright-engcalc`, and it sends these
instructions to the client at startup:

> Benchwright designs physical hardware projects. Call design_hardware only when the user asks for something
> physical to be designed or built (a drone, a slingshot, a weather station ...); for anything else answer as normal
> chat and call no tool. design_hardware checks the intent itself and builds nothing for plain chat. After a design
> runs, more tools appear: calc_search and calc_run for any calculation (give every input as a string with its unit;
> never do arithmetic yourself), and design_why, design_checks, design_bom, design_explain for the finished run.

To change the name, the instructions or the defaults, edit `INSTRUCTIONS`, `build_server()` and `main()` in
`benchwright/mcp_server.py`, and the `mcp` parser in `benchwright/cli.py`.

## Registering it with clients: `benchwright install`

`benchwright install --target AGENT` merges one server entry named `benchwright` into that coding agent's MCP
config file. It keeps every other entry, backs a file up once as `<file>.bak-benchwright` before the first change,
and changes nothing when the entry is already there. (`benchwright install` with no `--target` puts Benchwright in
Lemonade's model list instead: [lemonade-app.md](lemonade-app.md).)

```
$ benchwright install --help
usage: benchwright install [-h]
                           [--target {lemonade,claude,opencode,codex,junie,print}]
                           [--port PORT] [--no-pull] [--dry-run]
                           [--command COMMAND]

options:
  -h, --help            show this help message and exit
  --target {lemonade,claude,opencode,codex,junie,print}
                        lemonade (the default), or a coding agent to add the
                        MCP server to; repeat for several
  --port PORT           where the background server listens
  --no-pull             don't download the profile's models
  --dry-run
  --command COMMAND     the command that starts the server (default: this
                        Python)
```

| Option | Meaning |
|---|---|
| `--target NAME` | Write this agent's config. Repeat it for more than one. Without it, `install` sets Benchwright up in Lemonade and writes no agent config. |
| `--target print` | Print a JSON entry and a TOML block to paste into any other client. Writes nothing. |
| `--dry-run` | Say what would change and write nothing. |
| `--command "CMD"` | The command line the client runs to start the server. Default: the Python running `benchwright install`, with `-m benchwright mcp`, so it works inside a virtual environment without `benchwright` on `PATH`. |

| Target | File | Entry written |
|---|---|---|
| `claude` | `~/.claude.json` | `"mcpServers": {"benchwright": {"command": ..., "args": [...], "type": "stdio"}}` |
| `opencode` | `~/.config/opencode/opencode.json` | `"mcp": {"benchwright": {"type": "local", "command": [...], "enabled": true}}` |
| `codex` | `~/.codex/config.toml` | `[mcp_servers.benchwright]` with `command` and `args` |
| `junie` | `~/.junie/mcp/mcp.json` | `"mcpServers": {"benchwright": {"command": ..., "args": [...]}}` |

The file locations are in `targets()` in `benchwright/install.py`. Set `BENCHWRIGHT_HOME` to use another folder in
place of your home folder, for example to try it out first.

Dry run for named targets:

```
$ benchwright install --target claude --target codex --dry-run
server: ~/cadenv/bin/python3 -m benchwright mcp
would add      claude    ~/.claude.json
would add      codex     ~/.codex/config.toml
Then: lemonade launch <agent>, and ask it to design something with the benchwright tools.
```

A real install, then the same command again (run with `BENCHWRIGHT_HOME` pointing at a test folder that held a
Codex config):

```
$ benchwright install --target codex --target opencode
server: ~/cadenv/bin/python3 -m benchwright mcp
added          codex     ~/.codex/config.toml
added          opencode  ~/.config/opencode/opencode.json
Then: lemonade launch <agent>, and ask it to design something with the benchwright tools.

$ benchwright install --target codex --target opencode
server: ~/cadenv/bin/python3 -m benchwright mcp
already set    codex     ~/.codex/config.toml
already set    opencode  ~/.config/opencode/opencode.json
Then: lemonade launch <agent>, and ask it to design something with the benchwright tools.
```

The Codex file kept its other table and got a backup, `config.toml.bak-benchwright`:

```toml
[model]
name = "x"

[mcp_servers.benchwright]
command = "~/cadenv/bin/python3"
args = ["-m", "benchwright", "mcp"]
```

Changing the start command reports `would update` (or `updated`) for entries that differ:

```
$ benchwright install --target claude --target opencode --target codex --dry-run --command "benchwright mcp"
server: benchwright mcp
would add      claude    ~/.claude.json
would update   opencode  ~/.config/opencode/opencode.json
would update   codex     ~/.codex/config.toml
Then: lemonade launch <agent>, and ask it to design something with the benchwright tools.
```

A file that is not valid JSON is skipped with `skip  <target> <path>: could not read it (...)` and the others are
still written. The command exits 0.

## Client config example

`benchwright install --target print` prints an entry for clients that read the common `mcpServers` JSON shape
(Claude Desktop, Cursor, VS Code style) and a TOML block:

```
$ benchwright install --target print
{
  "mcpServers": {
    "benchwright": {
      "command": "~/cadenv/bin/python3",
      "args": [
        "-m",
        "benchwright",
        "mcp"
      ]
    }
  }
}

[mcp_servers.benchwright]
command = "~/cadenv/bin/python3"
args = ["-m", "benchwright", "mcp"]
```

Use the full path that your own run prints; `~` here is only shortened for the doc. This is what the `claude`
target wrote into an existing `~/.claude.json` that held `{"theme": "dark"}`:

```json
{
  "theme": "dark",
  "mcpServers": {
    "benchwright": {
      "command": "~/cadenv/bin/python3",
      "args": [
        "-m",
        "benchwright",
        "mcp"
      ],
      "type": "stdio"
    }
  }
}
```

For a client that speaks Streamable HTTP, start `benchwright mcp --http` and give the client the URL
`http://127.0.0.1:8765/mcp`.

Once the client has the server, a call is the tool name plus a JSON object of arguments, for example
`calc_run` with `{"id": "pcb_signal.trace_current_ipc2221", "inputs": {"current": "2 A", "temp_rise": "10 K",
"copper_weight": "1 oz/ft^2", "layer": "external"}}`.

## Listing the tools yourself

Run from the repo root with the Python that has Benchwright and `mcp` installed. This builds the server in-process
and prints each tool's name, description, input schema and output schema as JSON. It starts no transport.

```
python -c '
import asyncio, json
from benchwright.mcp_server import build_server
async def main():
    tools = await build_server().list_tools()
    print(json.dumps([t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools], indent=2))
asyncio.run(main())
'
```

Names only, at connect and with every tool shown (`reveal_all=True` does what `BENCHWRIGHT_MCP_ALL=1` does):

```
$ python -c '
import asyncio
from benchwright.mcp_server import build_server
print([t.name for t in asyncio.run(build_server().list_tools())])
print([t.name for t in asyncio.run(build_server(reveal_all=True).list_tools())])
'
['design_hardware']
['design_hardware', 'calc_search', 'calc_run', 'bracket_check', 'design_spec', 'design_run', 'design_why', 'design_checks', 'design_bom', 'design_explain']
```

`tests/test_mcp.py` checks this same list, so a new tool needs a line there too.

## Calling tools from a script

In-process, without a transport (this is how the examples below were made):

```python
# call.py: python call.py TOOL 'JSON ARGS'
import asyncio, json, sys
from benchwright.mcp_server import build_server

async def main():
    s = build_server(reveal_all=True)
    r = await s.call_tool(sys.argv[1], json.loads(sys.argv[2]))
    content = r.content if hasattr(r, "content") else r[0] if isinstance(r, tuple) else r
    print(content[0].text)

asyncio.run(main())
```

```
python call.py calc_search '{"query": "pcb trace width for 2 A"}'
```

Over stdio, the way a real client does it (starts `python -m benchwright mcp` as a child process and stops it at
the end):

```python
# stdio_client.py
import asyncio, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "benchwright", "mcp"],
                                   env=dict(os.environ, BENCHWRIGHT_MCP_ALL="1"), cwd=os.getcwd())
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            print([t.name for t in (await s.list_tools()).tools])
            r = await s.call_tool("calc_search", {"query": "bolt torque for M8 preload"})
            print(r.content[0].text[:120])

asyncio.run(main())
```

```
$ python stdio_client.py
['design_hardware', 'calc_search', 'calc_run', 'bracket_check', 'design_spec', 'design_run', 'design_why', 'design_checks', 'design_bom', 'design_explain']
{"ok": true, "tool": "calc_search", "query": "bolt torque for M8 preload", "match": "strong", "results": [{"id": "ma
```

## How results and errors come back

Every tool returns one text content item holding a JSON string. (mcp 2.x also wraps it as structured output
`{"result": "<that string>"}`; parse the string either way.)

There are three kinds of failure:

1. **Tool-level error inside a normal result.** `calc_search` and `calc_run` never raise. They return
   `{"ok": false, "error": {"code": ..., "message": ..., "fix": ...}, "next": ...}`. `bracket_check` returns
   `"verdict": "NEEDS INPUT"`. `design_hardware` returns `{"intent": "chat", "built": false}` for a message that is
   not a design request. The MCP result is not marked as an error in these cases, so the client's model reads the fix and calls again.
2. **Argument validation error.** A missing required argument or a wrong type is rejected by the MCP layer before
   the tool runs. The client gets `isError: true` and a message such as:
   ```
   Error executing tool calc_run: 1 validation error for calc_runArguments
   inputs
     Field required [type=missing, input_value={'id': 'x.y'}, input_type=dict]
   ```
3. **Exception in the tool.** For example a design tool given a run that does not exist, or `bracket_check` given
   `"120mm"` with no space. With mcp 2.x the client gets `isError: true` and only
   `Error executing tool <name>`; the real message and traceback go to the server's stderr. See
   [Notes](#notes).

### engcalc error codes

`calc_search` and `calc_run` use these codes (from `ERROR_CODES` in `engcalc/engcalc/tool.py`). The extra fields
in `error` say how to repair the call.

| Code | Meaning | Extra fields |
|---|---|---|
| `BAD_REQUEST` | The call is malformed: arguments not an object, `query` or `id` missing or empty, wrong types | `example_call`, `expected_inputs` |
| `UNKNOWN_TOOL` | Tool name is not `calc_search` or `calc_run` (only reachable through `dispatch`, not through MCP) | `allowed` |
| `UNKNOWN_DOMAIN` | The `domain` filter is not a known domain | `allowed`, `did_you_mean` |
| `UNKNOWN_ID` | No calculator or table has this id | `did_you_mean` |
| `MISSING_INPUT` | Required inputs were not given | `missing`, `expected_inputs` |
| `UNKNOWN_INPUT` | An input name is not valid for this calculator | `did_you_mean` |
| `DUPLICATE_INPUT` | The same input was given twice (by name and by alias) | |
| `MISSING_UNIT` | A dimensional input was a bare number | `accepted_units`, `declared_unit`, `example` |
| `WRONG_UNIT` | The unit measures the wrong quantity | `accepted_units` |
| `UNKNOWN_UNIT` | The unit spelling is not recognised (units are case-sensitive) | `did_you_mean`, `accepted_units` |
| `BAD_VALUE` | The value cannot be read (thousands commas, words, wrong type) | `example` |
| `BAD_CHOICE` | The value is not one of the allowed options | `allowed`, `did_you_mean` |
| `UNVERIFIED_EXCLUDED` | The chosen table row is UNVERIFIED and excluded | `allowed` |
| `OUT_OF_RANGE` | An input is outside the range where the method is valid | `valid_range` |
| `OUTSIDE_VALIDITY` | The calculator refused this combination of inputs | |
| `RESULT_OUT_OF_RANGE` | The result falls outside the calculator's validity range | |
| `CONSTRAINT_VIOLATED` | A rule across inputs is broken, e.g. "exactly 2 of current, width, temp_rise" | `rule`, `rules`, `expected_inputs` |
| `TABLE_LOOKUP_FAILED` | The table has no row for these key values or axis value | |
| `CALCULATION_FAILED` | The formula failed numerically (division by zero, overflow) | |
| `INTERNAL_ERROR` | A bug in engcalc | `trace` |

---

## calc_search

Find engineering calculators and lookup tables for a task described in plain words. Call it before `calc_run`.

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `query` | string | yes | | The task in a few plain words, e.g. `"bolt torque for M8 preload"`. Cut to 500 characters. |
| `domain` | string or null | no | `null` | Search only one domain (see [domains](#engcalc-calculator-domains)). `""`, `"all"`, `"any"`, `"none"` and `"*"` mean every domain. Spaces, `-` and `/` are read as `_`. |

The MCP schema types `domain` as a plain string. engcalc's own schema (used by the Benchwright agent on Lemonade)
lists the domain names as an enum; the MCP wrapper does not carry that over. The MCP tool also does not expose
engcalc's `limit` argument, so it always returns up to 5 calculators.

### Returns

```
{"ok": true, "tool": "calc_search", "query": str, "match": "strong" | "weak" | "none",
 "domain": str (only when filtered),
 "results": [ {id, description, domain, confidence, inputs: [...], outputs: ["name [unit]", ...], rules: [...]} ],
 "tables":  [ {id: "table:<domain>.<name>", kind: "table", description, domain, confidence, inputs, outputs} ]
            (only when a table matches),
 "note": str (sometimes), "next": str}
```

Each input lists `name`, `unit`, `quantity`, `optional` or `required`, `range`, `example` and `description`; a
choice input lists `type: "choice"` and `choices`. When `match` is `none` or `weak`, `next` tells the model to say
the library may not cover the question.

Example: `{"query": "pcb trace width for 2 A", "domain": "pcb_signal"}` (first result shown, two of its six
inputs kept):

```json
{
  "ok": true,
  "tool": "calc_search",
  "query": "pcb trace width for 2 A",
  "match": "strong",
  "results": [
    {
      "id": "pcb_signal.trace_current_ipc2221",
      "description": "PCB trace current capacity, width or temperature rise (IPC-2221)",
      "domain": "pcb_signal",
      "confidence": "medium",
      "inputs": [
        {"name": "current", "unit": "A", "quantity": "electric current", "optional": true,
         "range": "> 0 A and <= 35 A", "example": "1 A",
         "description": "DC (or RMS) current in the trace; omit to calculate it"},
        {"name": "layer", "type": "choice", "choices": ["external", "internal"], "required": true,
         "example": "external", "description": "external (outer layer) or internal (inner layer)"}
      ],
      "outputs": ["current [A]", "width [mm]", "width_mil [mil]", "temp_rise [delta_K]", "area [mil^2]",
                  "thickness_used [um]", "k_used [1]"],
      "rules": ["exactly 2 of current, width, temp_rise must be given",
                "exactly 1 of thickness, copper_weight must be given"]
    }
  ],
  "domain": "pcb_signal",
  "next": "Pick the result that answers the question, then call calc_run with its id and inputs written as 'value unit' strings, e.g. {\"thickness\": \"12 mm\"}. Use only numbers the user gave; ask for missing ones."
}
```

The other four ids returned were `pcb_signal.microstrip_impedance`, `pcb_signal.trace_inductance`,
`pcb_signal.trace_fusing_current` and `pcb_signal.stripline_impedance`.

A query that matches a table, `{"query": "air properties at 350 K"}`, also returns:

```json
"tables": [{"id": "table:thermal.air_1atm", "kind": "table",
  "description": "Air at 1 atm: density, cp, viscosity, conductivity, diffusivity, Prandtl (100-1200 K)",
  "domain": "thermal", "confidence": "medium",
  "inputs": [{"name": "T", "unit": "K", "quantity": "temperature", "required": true,
              "range": "100 .. 1200 K (table range; interpolated, never extrapolated)", "example": "100 K",
              "description": "temperature"}],
  "outputs": ["rho [kg/m^3]", "cp [J/(kg*K)]", "mu [Pa*s]", "nu [m^2/s]", "k [W/(m*K)]", "alpha [m^2/s]", "pr [1]"]}]
```

### Errors

`BAD_REQUEST` (empty query), `UNKNOWN_DOMAIN`, `INTERNAL_ERROR`. Examples:

```json
{"ok": false, "tool": "calc_search", "error": {"code": "BAD_REQUEST", "message": "calc_search needs 'query': a short description of the task in plain words", "fix": "call calc_search with e.g. {\"query\": \"pcb trace width for 2 A\"}", "example_call": {"query": "pcb trace width for 2 A"}}, "next": "Fix the call as error.fix says and call again."}
```

```json
{"ok": false, "tool": "calc_search", "error": {"code": "UNKNOWN_DOMAIN", "message": "unknown domain 'structures'", "fix": "leave 'domain' out to search everything, or use one of 'allowed'", "allowed": ["acoustics", "dynamics_vibration", "electrical_circuits", "eng_economics", "fatigue_fracture", "fluids", "machine_elements", "manufacturing", "materials", "mechanics_solids", "optics_cameras", "pcb_signal", "power_motors", "thermal", "units_constants_math"], "did_you_mean": ["fatigue_fracture", "manufacturing", "acoustics"]}, "next": "Fix the call as error.fix says and call again."}
```

---

## calc_run

Run one calculator, or a `table:<domain>.<name>` lookup, found by `calc_search`. Every number in an answer should
come from a `calc_run` result; the model should not do arithmetic itself.

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Calculator id from `calc_search`, e.g. `"thermal.plane_wall_conduction"`, or a table id, e.g. `"table:thermal.air_1atm"`. Case, a leading `engcalc.` and a bare name without the domain are tolerated. |
| `inputs` | object | yes | | Input name to value. Give dimensional values as strings with units: `"12 mm"`, `"3.5 kN"`, `"25 degC"`, a temperature difference as `"10 K"`. Plain numbers only for ratios and counts. Choice inputs take one of the listed choices. Lists as JSON arrays. Send `{}` to get a `MISSING_INPUT` error that lists the expected inputs. |

engcalc also tolerates looser shapes from small models: `inputs` as a JSON string, as a list of
`{name, value, unit}` objects or `"name=value"` strings, and `{"value": 150, "unit": "mm"}` values. engcalc's
`output_units` option is not exposed through MCP.

### Returns

```
{"ok": true, "tool": "calc_run", "id": str, "title": str,
 "outputs": {name: {"value": number|str, "text": "value unit", "unit": str, "description": str}},
 "inputs_used": {name: {"value": ..., "unit": str, "given": "what you sent"}},
 "formula": [str], "assumptions": [str], "citations": [str],
 "confidence": "high" | "medium" | "low", "confidence_meaning": str, "accuracy": str (some calculators),
 "warnings": [str], "summary": str, "next": str}
```

Example: `{"id": "pcb_signal.trace_current_ipc2221", "inputs": {"current": "2 A", "temp_rise": "10 K",
"copper_weight": "1 oz/ft^2", "layer": "external"}}` (four of seven outputs kept, `summary` cut):

```json
{
  "ok": true,
  "tool": "calc_run",
  "id": "pcb_signal.trace_current_ipc2221",
  "title": "PCB trace current capacity, width or temperature rise (IPC-2221)",
  "outputs": {
    "current": {"value": 2.0, "text": "2 A", "unit": "A", "description": "trace current"},
    "width": {"value": 0.7691313611305395, "text": "0.76913 mm", "unit": "mm", "description": "trace width"},
    "width_mil": {"value": 30.280762249233838, "text": "30.281 mil", "unit": "mil", "description": "trace width in mil"},
    "thickness_used": {"value": 35.56, "text": "35.56 um", "unit": "um", "description": "copper thickness used"}
  },
  "inputs_used": {
    "current": {"value": 2.0, "unit": "A", "given": "2 A"},
    "temp_rise": {"value": 10.0, "unit": "delta_K", "given": "10 K"},
    "copper_weight": {"value": 1.0, "unit": "oz/ft^2", "given": "1 oz/ft^2"},
    "layer": {"value": "external"}
  },
  "formula": [
    "I = k * dT^0.44 * A^0.725   (I in A, dT in degC, A in mil^2)",
    "k = 0.048 (external layer), 0.024 (internal layer)",
    "A = w * t;  w = A / t;  dT = (I / (k * A^0.725))^(1/0.44);  A = (I / (k * dT^0.44))^(1/0.725)",
    "t = 1.4 mil per oz/ft^2 when copper_weight is given  [2]"
  ],
  "assumptions": [
    "steady DC (or RMS) current in a single isolated trace",
    "IPC-2221 chart conditions (still air, standard FR-4 board; no nearby heat-sinking planes or adjacent hot traces)",
    "temperature rise is above the local ambient / board temperature",
    "copper thickness is the finished thickness (plating included)"
  ],
  "citations": [
    "IPC-2221B (2012), Generic Standard on Printed Board Design, IPC, Bannockburn IL, Sec. 6.2 (conductor current-carrying capacity) and Fig. 6-4 (conductor sizing charts); chart fit I = k * dT^0.44 * A^0.725 with A in mil^2, k = 0.048 for external and 0.024 for internal conductors",
    "J. A. Mears, National Semiconductor Application Note AN-905, Transmission Line RAPIDESIGNER Operation and Applications Guide (May 1996), Microstrip and stripline Z0 (Side Two): standard copper cladding thicknesses 1/2 oz = 1.78e-3 cm (0.7 mil), 1 oz = 3.556e-3 cm (1.4 mil) <https://www.ti.com/lit/pdf/snla035>"
  ],
  "confidence": "medium",
  "confidence_meaning": "published empirical correlation with known scatter, or a transcription not yet double-checked",
  "accuracy": "IPC-2221 is a conservative empirical chart fit; IPC-2152 (2009) data show real boards with planes often run cooler. Treat as a design guideline, not a prediction.",
  "warnings": [],
  "summary": "pcb_signal.trace_current_ipc2221 (PCB trace current capacity, width or temperature rise (IPC-2221)): current = 2 A; width = 0.76913 mm; ...",
  "next": "Report every output with its unit, name the citation, and repeat every warning. Do not round, convert or recompute the numbers yourself."
}
```

A table lookup, `{"id": "table:thermal.air_1atm", "inputs": {"T": "350 K"}}`, returns the same shape. Its outputs
were `rho 0.995 kg/m^3`, `cp 1009 J/(kg*K)`, `mu 2.082e-5 Pa*s`, `nu 2.092e-5 m^2/s`, `k 0.03 W/(m*K)`,
`alpha 2.99e-5 m^2/s`, `pr 0.7`, cited to Incropera et al., Fundamentals of Heat and Mass Transfer, 7th ed.,
Table A.4.

### Errors

Any code in the [table above](#engcalc-error-codes) except `UNKNOWN_DOMAIN` and `UNKNOWN_TOOL`. Failed calls also
carry `"id"` and, where useful, `"expected_inputs"` and `"rules"`. Examples from real calls:

```json
{"ok": false, "tool": "calc_run", "error": {"code": "MISSING_UNIT", "message": "current: '2' has no unit, but this input is an electric current (declared in A)", "fix": "add the unit the user gave to the number; never guess it. Example format: '1 A'", "input": "current", "given": "2", "expected_quantity": "electric current", "declared_unit": "A", "accepted_units": ["A", "mA", "uA", "kA"], "units_note": "any electric current unit is converted; SI prefixes (n, u, m, c, k, M, G) work on SI units", "example": "1 A"}, "id": "pcb_signal.trace_current_ipc2221", "next": "Repair ONLY what error.fix says and call calc_run again with the same id. Use the user's own numbers and units; never invent an input. If you cannot repair it, tell the user what is missing."}
```

```json
{"ok": false, "tool": "calc_run", "error": {"code": "UNKNOWN_ID", "message": "no calculator or table has id 'pcb.trace_width'", "fix": "use one of did_you_mean if it fits the task, otherwise call calc_search with a description of the task to get a valid id", "did_you_mean": ["pcb_signal.trace_inductance", "pcb_signal.trace_current_ipc2221", "pcb_signal.microstrip_impedance"]}, "next": "..."}
```

```json
{"ok": false, "tool": "calc_run", "error": {"code": "OUT_OF_RANGE", "message": "table:thermal.air_1atm: T = 2000 K is outside the table range 100 .. 1200 K; extrapolation is not allowed", "fix": "use a T inside valid_range, or tell the user the table does not cover it", "input": "T", "given": "2000 K", "given_in_declared_unit": 2000.0, "valid_range": {"min": 100.0, "max": 1200.0, "unit": "K", "text": ">= 100 K and <= 1200 K"}}, "id": "table:thermal.air_1atm", "next": "..."}
```

Giving all three of `current`, `width` and `temp_rise` (or only one) returns `CONSTRAINT_VIOLATED` with
`"rule": "exactly 2 of current, width, temp_rise must be given"`. Leaving `inputs` out entirely is an argument
validation error from the MCP layer, not an engcalc error.

---

## bracket_check

Strength and deflection check of a rectangular cantilever bracket with a point load at the free end. It runs the
same engcalc chain as the photo demo (`benchwright check IMAGE`), but from numbers instead of a vision model:
material properties, section properties, cantilever deflection and moment, bending stress, von Mises safety
factor on yield.

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `material` | string | yes | | Free text matched to an engcalc metal, e.g. `"6061-T6"`, `"aluminium 7075"`, `"304 stainless"`. |
| `length` | string | yes | | Arm length from support to load, `"<number> <unit>"`, e.g. `"120 mm"`. |
| `width` | string | yes | | Section width, e.g. `"40 mm"`. |
| `thickness` | string | yes | | Section thickness in the bending direction, e.g. `"10 mm"`. |
| `load` | string | yes | | End load, e.g. `"150 N"`. |
| `required_safety_factor` | number | no | `2.0` | Minimum safety factor on yield for a PASS. |

Each dimension must be a number, one space, then a unit. A missing unit is read as `mm`. The deflection limit is
L/100; the default limit converts `mm`, `cm`, `m` and `in` lengths.

The materials it matches (from `materials.metal_properties`): `al_6061_t6`, `al_6063_t6`, `al_7075_t6`,
`al_2024_t3`, `al_5052_h32`, `ss_304`, `ss_316_annealed`, `ss_430_annealed`, `ti_6al4v_annealed`,
`steel_1018_hr`, `steel_1018_cd`, `steel_1020_hr`, `steel_1020_cd`, `steel_1045_hr`, `steel_1045_cd`,
`steel_a36`, `steel_4140_annealed`, `steel_4140_normalized`, `copper_c11000_hr`, `copper_c11000_h04`,
`brass_c26000_h04`, `brass_c36000_h02`.

### Returns

```
{"verdict": "PASS" | "FAIL" | "NEEDS INPUT", "summary": str,
 "numbers": {"stress": str, "safety_factor": number, "deflection_mm": number, "limit_mm": number, "material": str},
 "trace": [one line per engcalc call: id, inputs, outputs, first citation]}
```

PASS needs both the safety factor at or above `required_safety_factor` and the tip deflection at or below the
limit.

Example: `{"material": "6061-T6", "length": "120 mm", "width": "40 mm", "thickness": "10 mm", "load": "150 N"}`

```json
{
  "verdict": "PASS",
  "summary": "Aluminum 6061-T6 / T651 bracket, 40.0 mm x 10.0 mm section, 120.0 mm long, 150.0 N at the tip: bending stress 27 MPa, safety factor 10.222 on yield (need 2), tip deflection 0.3762 mm (limit L/100 = 1.2 mm).",
  "numbers": {
    "stress": "27 MPa",
    "safety_factor": 10.222222222222221,
    "deflection_mm": 0.3762,
    "limit_mm": 1.2,
    "material": "al_6061_t6"
  },
  "trace": [
    "calc_run(materials.metal_properties: material=al_6061_t6) -> name=Aluminum 6061-T6 / T651, basis=typical, density=2700 kg/m^3, youngs_modulus=68.9 GPa, yield_strength=276 MPa, +6 more  [ASM Aerospace Specification Metals Inc.]",
    "calc_run(mechanics_solids.section_rectangle: width=40.0 mm, height=10.0 mm) -> area=0.0004 m^2, i_x=3.3333e-9 m^4, i_y=5.3333e-8 m^4, s_x=6.6667e-7 m^3, s_y=2.6667e-6 m^3, +5 more  [J. M. Gere]",
    "calc_run(mechanics_solids.beam_cantilever_point_load: load=150.0 N, length=120.0 mm, youngs_modulus=68.9 GPa, i=3.3333e-9 m^4) -> reaction=150 N, m_max=18 N*m, delta_tip=0.3762 mm, delta_load=0.3762 mm, slope_tip=0.0047025 rad  [J. M. Gere]",
    "calc_run(mechanics_solids.bending_stress: moment=18 N*m, section_modulus=6.6667e-7 m^3) -> stress=27 MPa, section_modulus_used=6.6667e-7 m^3  [J. M. Gere]",
    "calc_run(mechanics_solids.yield_safety_factor_ductile: sigma_x=27 MPa, yield_strength=276 MPa) -> von_mises=2.7e7 Pa, tau_max=1.35e7 Pa, n_von_mises=10.222, n_tresca=10.222, yields=false  [R. G. Budynas]"
  ]
}
```

A failing case, 300 mm x 20 mm x 3 mm with 150 N, returns `"verdict": "FAIL"` and a summary ending
`Fails: safety factor below the requirement; deflects more than the limit.` (stress 1500 MPa, safety factor 0.184,
deflection 435.41 mm against a 3 mm limit).

### Errors

- Unknown material: a normal result, `{"verdict": "NEEDS INPUT", "summary": "I couldn't read material (one engcalc knows) from the image.", "numbers": {}, "trace": []}`.
  The wording mentions an image because it is shared with the photo check.
- A dimension that is not `"<number> <unit>"` (for example `"120mm"`): the tool raises, and the client gets
  `isError: true` with `Error executing tool bracket_check`.

---

## design_spec

Read a request in plain English into its stated requirements, using fixed rules (no model): each number the request
gives, with the words it came from, the feature words, and the sub-assemblies the rules break it into, each with the
rule behind it. It runs no sizing and builds nothing, so the client can read what a design will contain first.

**Needs Lemonade:** no. **Needs the web:** no. Takes well under a second.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `request` | string | yes | | The request, e.g. `"a wall-mounted bike hook that holds a 15 kg bike"`. |

### Returns

`{"spec": {...}, "notes": [str], "subassemblies": [{"name", "block", "origin"}]}`. `spec.needs` holds each stated
requirement (`id`, `kind`, `value`, `unit`, `op`, `label`, the request words in `text`, and `source`); `spec.flags`
holds the features asked for. `origin` says which rule put each sub-assembly in: the request's words, or a rule from
`benchwright/rules/functions.json` with its reason.

Example: `{"request": "a wall-mounted bike hook that holds a 15 kg bike"}`

```json
{
  "spec": {
    "request": "a wall-mounted bike hook that holds a 15 kg bike",
    "title": "wall-mounted bike hook",
    "needs": [
      {"id": "REQ-LOAD", "kind": "load_kg", "value": 15.0, "unit": "kg", "op": ">=",
       "label": "Load it carries or holds", "text": "holds a 15 kg bike", "source": "rules"}
    ],
    "flags": ["wall"],
    "budget_usd": null,
    "source": {"title": "rules", "needs": "rules", "flags": "rules"},
    "notes": []
  },
  "notes": [],
  "subassemblies": [
    {"name": "frame or structure", "block": "structure",
     "origin": "rules: request words; shape: a load hung on a wall needs a bracket and fixings into the wall"},
    {"name": "wall fixings", "block": "fixings",
     "origin": "rules: a load hung on a wall needs a bracket and fixings into the wall"}
  ]
}
```

`{"request": "a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes"}` gives `REQ-LOAD`
(0.2 kg) and `REQ-RUNTIME` (0.25 h), the `battery` flag, and these sub-assemblies:

```json
[
  {"name": "lift", "block": "lift", "origin": "rules: request words"},
  {"name": "navigation", "block": "navigation", "origin": "rules: request words"},
  {"name": "gripper", "block": "grip", "origin": "rules: request words"},
  {"name": "radio control link", "block": "radio_link",
   "origin": "rules: anything that flies needs a manual control link (ArduPilot: an RC transmitter is required for safe flight)"},
  {"name": "controller", "block": "controller", "origin": "rules: something reads the sensors and drives the motors"},
  {"name": "power", "block": "power", "origin": "rules: the electronics need a supply"}
]
```

The rules live in `benchwright/design/general/spec.py` (`build_spec`) and `breakdown.py` (`rule_breakdown`).

### Errors

None of its own beyond argument validation.

---

## design_hardware

The entry tool, and the only one shown at connect. It checks the message first (`intent.is_design_request`): a
message that names nothing physical to make returns at once and builds nothing:

```json
{"intent": "chat", "why": "names nothing physical to make", "built": false,
 "note": "Not a request to design something physical: answer it as normal chat."}
```

A design request runs exactly as [`design_run`](#design_run) and returns the same result, then registers every other
tool and tells the client the tool list changed.

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `request` | string | yes | | The message, in plain English. |

---

## design_run

Design any hardware project from a request, through the one design path: the stated requirements, the
sub-assemblies the request's functions call for, sizing with engcalc, a part for every bought role, CAD for the
printed parts, geometry checks, wiring, firmware and a build book, packed into numbered folders and a zip.

Through MCP it runs with no model (`llm=None`): the rule fallbacks make every choice that a Lemonade model would make
in `benchwright design`, and every number comes from the request, engcalc or a listed default. Bought parts the part
picker chooses are read from the shared listing cache (pages read in the last 24 hours, `BENCHWRIGHT_CACHE`); a role
with no cached listing that proves every requirement is listed as "generic, unverified", with what to buy. Run
`benchwright design` for live part lookups.

Every requirement stated in the request is a must-pass rule. When the design misses one, it still builds the closest
design and reports the gap in `requirements` and in the run's `requirements_not_met.md`.

**Needs Lemonade:** no. **Needs the web:** no. **Needs:** CadQuery and the design extras (`pip install -e ".[cad]"`).
**Time:** the example below took about 5 s on CPU.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `request` | string | yes | | The request in plain English. |

The run folder is `$BENCHWRIGHT_RUNS/<timestamp>-<request words>`, e.g.
`20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15`.

### Returns

```
{"intent": "design", "built": true,
 "run": str (folder; the handle for the other design_ tools), "cost_usd": number,
 "requirements": [{"id", "label", "rule", "want", "measured", "ok", "gap"}],
 "failed_checks": [{"id", "message"}] (severity "error" only),
 "package": str (the numbered folders), "zip": str, "calculations": int (number of engcalc calls)}
```

Example: `{"request": "a wall-mounted bike hook that holds a 15 kg bike"}`

```json
{
  "intent": "design",
  "built": true,
  "run": "$BENCHWRIGHT_RUNS/20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15",
  "cost_usd": 4.67,
  "requirements": [
    {"id": "REQ-LOAD", "label": "Load it carries or holds", "rule": ">= 15 kg", "want": null, "measured": 15.0,
     "ok": true, "gap": null},
    {"id": "REQ-WALL", "label": "Feature: wall", "rule": "present", "want": null, "measured": "yes", "ok": true,
     "gap": null},
    {"id": "FUNC-FRAME-OR-STRUCTURE", "label": "Function: frame or structure",
     "rule": "printed parts that pass their strength and print checks", "want": null,
     "measured": "printed wall hook (print on its side)", "ok": true, "gap": null}
  ],
  "failed_checks": [],
  "package": "$BENCHWRIGHT_RUNS/20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15/benchwright_wall-mounted-bike-hook-holds-15",
  "zip": "$BENCHWRIGHT_RUNS/20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15/benchwright_wall-mounted-bike-hook-holds-15.zip",
  "calculations": 61
}
```

The run folder held `benchwright_wall-mounted-bike-hook-holds-15/` and its zip, `cad/`, `calculations.jsonl`,
`calculations.md`, `design.json`, `events.jsonl`, `lookups.jsonl`, `manual/`, `model_trace.md`, `parts.md`,
`project_report.pdf`, `renders/` and `report.md`. A build with electronics also gets `wiring.md` and `firmware/`;
a build that flies gets its flight controller settings in `firmware/` with `setup.md`.

### Errors

Any exception inside the pipeline reaches the client as `Error executing tool design_run` (see
[How results and errors come back](#how-results-and-errors-come-back)).

---

## design_why

What a finished run is made of and why: each sub-assembly's parts (role, part, quantity, unit price and what it does),
the requirement traceability table, and every value the design assumed with its reason.

**Needs Lemonade:** no. **Needs the web:** no. Reads `design.json` in the run folder.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`: a folder name under `$BENCHWRIGHT_RUNS` or an absolute path. |

### Returns

`{"parts": {sub-assembly: [{"role", "id", "name", "qty", "unit_price", "why"}]}, "requirements": [{"id", "label",
"words", "rule", "measured", "unit", "by", "ok", "source"}], "assumptions": [{"key", "value", "unit", "why",
"source"}]}`. `by` says what in the design satisfies the requirement. For a part the picker chose, `name` names the
listing and its shop; the value each listing states for each requirement, and the field it came from, are in the
run's `parts.md`.

Example: `{"run": "20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15"}` (the first requirement and two of the
seven assumptions):

```json
{
  "parts": {
    "frame or structure": [],
    "wall fixings": [
      {"role": "wood screws", "id": "pick-us-bolt-kits-shop-8-x-1-1-2-flat-head-phillips-wood-screw-zi",
       "name": "#8 x 1-1/2\" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop))",
       "qty": 2, "unit_price": 0.11,
       "why": "two into the stud, through 5 mm of plate and 12.5 mm of drywall; #8 x 1-1/2 in"}
    ]
  },
  "requirements": [
    {"id": "REQ-LOAD", "label": "Load it carries or holds", "words": "holds a 15 kg bike", "rule": ">= 15 kg",
     "measured": 15.0, "unit": "kg", "by": "printed structure sized by beam bending; screws by withdrawal",
     "ok": true, "source": "rules"}
  ],
  "assumptions": [
    {"key": "bracket_dynamic_factor", "value": 2.0, "unit": "1",
     "why": "hanging a bike or bag drops it onto the hook: twice the static load", "source": ""},
    {"key": "stud_specific_gravity", "value": 0.42, "unit": "1",
     "why": "spruce-pine-fir stud, the lowest common framing species (NDS Table 12.3.3A)", "source": ""}
  ]
}
```

The printed hook itself is in `design_bom` (kind `print`).

### Errors

A `run` with no `design.json` raises; the client gets `isError: true` with `Error executing tool design_why`. The
server's stderr says `no finished design at <path>; run design_run first`.

---

## design_checks

Every check of a finished run: sizing and part selection (`SEL-...`), printed structure (`STRUCT-...`), the CAD
review (`REV-...`: bed fit, valid solids, wall thickness, interference, the vision score) and any calculator that
refused its inputs (`CALC-...`).

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`. |
| `failed_only` | boolean | no | `false` | Return only checks with `ok: false`, of any severity. |

### Returns

A list of `{"id", "ok", "message", "stage", "severity", "value", "limit"}`. A passing check has severity `info`.
A failing one has `error` or `warn`. Only `error` failures count in `design_run`'s `failed_checks`, so
`failed_only: true` can list warnings while `failed_checks` is empty.

Example: `{"run": "20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15"}` returned 7 checks; the first two:

```json
[
  {"id": "STRUCT-HOOK ARM", "ok": true,
   "message": "hook arm: 40 x 20 mm section, 7.7 MPa at 20.59 N*m against 7.8 MPa (39 MPa / 5)",
   "stage": "housing", "severity": "info", "value": null, "limit": null},
  {"id": "SEL-FIXINGS", "ok": true,
   "message": "#8 x 1-1/2\" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop)): 0.65 in of thread in the stud, so the top screw holds 237 N in withdrawal against the 223 N it takes",
   "stage": "selection", "severity": "info", "value": null, "limit": null}
]
```

`failed_only: true` returned `[]`. For a build that flies, the lift block's check reads like
`"10 in propellers on 4S: thrust-to-weight 2.724, hover throttle 0.555, flight time 16.3 min, all-up mass 2404.1 g"`
(`SEL-LIFT`).

### Errors

Same missing-run behaviour as `design_why`.

---

## design_bom

Bill of materials of a finished run: each line's kind, part, quantity, unit price, total and mass, plus the totals.

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`. |

### Returns

`{"bom": [{"ref", "name", "qty", "unit_price", "mass_g", "source", "kind", "note", "total"}], "cost_usd": number,
"mass_g": number or null}`. `source` is the page the price came from: the picked listing, the stock entry's
`price_source`, or the printed-part rule. `kind` is `buy`, `hardware`, `print` or `run` (needed to use the build,
such as a transmitter or charger).

Example: `{"run": "20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15"}`:

```json
{
  "bom": [
    {"ref": "wood screws", "name": "#8 x 1-1/2\" Flat Head Phillips Wood Screw Zinc (US Bolt Kits (Shop))",
     "qty": 2, "unit_price": 0.11, "mass_g": 0.0,
     "source": "https://www.usboltkits.com/products/8-x-1-1-2-flat-head-phil-wood-screw-zinc",
     "kind": "buy", "note": "two into the stud, through 5 mm of plate and 12.5 mm of drywall; #8 x 1-1/2 in",
     "total": 0.22},
    {"ref": "bracket", "name": "printed wall hook (print on its side) (PLA, 185 g)", "qty": 1, "unit_price": 4.45,
     "mass_g": 185.4, "source": "printed: filament mass x the stock filament price", "kind": "print",
     "note": "100 % infill", "total": 4.45}
  ],
  "cost_usd": 4.67,
  "mass_g": null
}
```

### Errors

Same missing-run behaviour as `design_why`. Checked over stdio: `{"run": "nope"}` gave `isError: true` and
`Error executing tool design_bom`.

---

## design_explain

The engcalc calculations behind a finished run, with inputs, outputs and citations. Reads `calculations.jsonl` in
the run folder.

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`. |
| `topic` | string | no | `""` | Case-insensitive text matched anywhere in a calculation record: a calculator id or a stage, e.g. `"propeller"`, `"battery"`, `"bending"`. Empty returns the sorted list of calculator ids used. |
| `limit` | integer | no | `12` | Most records to return when `topic` is set. |

### Returns

With no topic, a sorted list of calculator ids. With a topic, a list of records
`{"t", "stage", "kind": "calc", "calc", "inputs", "outputs", "warnings"}` in run order. Records come in the order
the run made them, so early hits can be for options tried and passed over later (a section the sizer grew, a
propeller class the lift block did not keep).

Example: `{"run": "20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15"}`:

```json
["manufacturing.fdm_part_mass_estimate", "materials.filament_properties", "mechanics_solids.bending_stress",
 "mechanics_solids.section_rectangle", "units_constants_math.evaluate_expression"]
```

`{"run": "20261201-000051-a-wall-mounted-bike-hook-that-holds-a-15", "topic": "bending", "limit": 1}` (the first
section tried; the sizer grows it until the stress passes):

```json
[
  {"t": 0.637, "stage": "housing", "kind": "calc", "calc": "mechanics_solids.bending_stress",
   "inputs": {"moment": "20.593965 N*m", "section_modulus": "2.4e-07 m^3"},
   "outputs": {"stress": "8.5808e7 Pa", "section_modulus_used": "2.4e-7 m^3"}, "warnings": []}
]
```

A run of the drone request used `machine_elements.friction_grip_force`, `materials.filament_properties`,
`power_motors.battery_c_rate`, `power_motors.battery_runtime_power`,
`power_motors.motor_propeller_operating_point`, `power_motors.multirotor_thrust_to_weight`,
`power_motors.propeller_static_coefficients` and `power_motors.rotor_tip_clearance`.

### Errors

A `run` with no `design.json` behaves as for `design_why`.

---

## engcalc calculator domains

`calc_search` and `calc_run` reach every engcalc calculator and table; there is no MCP tool per calculator. Counts
in this checkout:

| Domain | Calculators | Tables |
|---|---:|---:|
| `acoustics` | 53 | 8 |
| `dynamics_vibration` | 86 | 6 |
| `electrical_circuits` | 77 | 10 |
| `eng_economics` | 57 | 5 |
| `fatigue_fracture` | 36 | 11 |
| `fluids` | 49 | 6 |
| `machine_elements` | 63 | 26 |
| `manufacturing` | 40 | 6 |
| `materials` | 18 | 6 |
| `mechanics_solids` | 68 | 7 |
| `optics_cameras` | 67 | 6 |
| `pcb_signal` | 37 | 5 |
| `power_motors` | 58 | 7 |
| `thermal` | 60 | 9 |
| `units_constants_math` | 93 | 7 |
| total | 862 | 125 |

The table was made with this command from the repo root:

```
python -c '
from collections import Counter
from benchwright import tools  # puts the checkout engcalc package on sys.path
from engcalc.core.registry import default_registry
r = default_registry()
c = Counter(x.domain for x in r.calculators.values())
t = Counter(x.id.split(".")[0] for x in r.tables.values())
print("| Domain | Calculators | Tables |")
print("|---|---:|---:|")
for d in sorted(r.domains):
    print(f"| `{d}` | {c[d]} | {t[d]} |")
print(f"| total | {sum(c.values())} | {sum(t.values())} |")
'
```

engcalc's own CLI lists and describes them. Run it from the `engcalc/` folder (from the repo root, `engcalc` would
import as an empty namespace package):

```
$ cd engcalc
$ python -m engcalc domains
  acoustics              53 calculators   8 tables  Acoustics, noise control and soundproofing
  dynamics_vibration     86 calculators   6 tables  Dynamics and vibration
  electrical_circuits    77 calculators  10 tables  Electrical circuits
  ...
  units_constants_math   93 calculators   7 tables  Units, constants and engineering math
```

Its other subcommands are `search`, `describe`, `run`, `convert`, `tables`, `table`, `constants`, `units`,
`schema`, `call`, `tool` and `test`; see `python -m engcalc --help` and `engcalc/README.md`. To add a calculator or
domain, follow `engcalc/CONTRIBUTING.md`; new ones show up in `calc_search` with no change to the MCP server.

## Environment variables

| Variable | Used by | Default | Meaning |
|---|---|---|---|
| `BENCHWRIGHT_RUNS` | `design_hardware`, all `design_*` tools | `~/benchwright-runs` | Folder that holds design runs. A relative `run` is looked up here. |
| `BENCHWRIGHT_MCP_ALL` | the server | off | `1` shows every tool from the start instead of after the first design. |
| `BENCHWRIGHT_SETTINGS` | `benchwright bench`, the server | `~/.benchwright/settings.json` | Where the on/off switch is kept. |
| `BENCHWRIGHT_CACHE` | `design_hardware`, `design_run` | `~/.cache/benchwright` | The shared listing cache the part picker reads. |
| `BENCHWRIGHT_HOME` | `benchwright install` | your home folder | Folder in which the agent config files are looked for and written. |

`design_hardware` and `design_run` capture the pipeline's printed output so nothing but MCP traffic reaches stdout on the stdio
transport.

## Notes

Seen on mcp 2.3.0:

- **Exception messages stay on the server.** With mcp 2.x, an exception that is not an MCP `ToolError` reaches the
  client as `Error executing tool <name>`, and the full message goes to the server's stderr. This applies to
  `_run_dir()` in `mcp_server.py` (a missing run for `design_why`, `design_checks`, `design_bom` or
  `design_explain`) and to `q()` in `bracket_check` (a dimension like `"120mm"` with no space).
- **Agent configs are written only for the `--target`s named.** `benchwright install` with no `--target` sets
  Benchwright up in Lemonade and leaves every agent config alone.
