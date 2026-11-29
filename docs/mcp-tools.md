# MCP tools reference

`benchwright mcp` serves engcalc (857 cited calculators and 126 lookup tables) and the drone design pipeline as an
MCP server. Any MCP client can call these tools: a chat app backed by a Lemonade model, Claude Code, OpenCode,
Codex, Junie, Cursor or VS Code. The client's own model reads the request and decides which tool to call. The
tools do the engineering. **None of the tools calls Lemonade or needs a GPU.** One tool, `design_carts`, needs the
web.

**One entry tool.** At connect the server shows only `design_hardware(request, electronics="auto",
mechanical="auto")`. It first asks whether the message is a request to design something physical
(`benchwright/intent.py`: it must name a physical thing and ask for one to be made; questions and plain chat are not):
if not, it returns `{"intent": "chat", "built": false}` at once and builds nothing. If it is, it designs the project
through whichever path its words call for (drone, RC vehicle or the general path), returns the cost, every requirement
with pass or fail, the failed checks and the package folder, and then registers the tools below and tells the client the
tool list changed. Set `BENCHWRIGHT_MCP_ALL=1` to show every tool from the start.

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
| [`calc_search`](#calc_search) | Find calculators and lookup tables for a task in plain words | nothing |
| [`calc_run`](#calc_run) | Run one calculator or table lookup with inputs given as `"value unit"` strings | nothing |
| [`bracket_check`](#bracket_check) | Strength and deflection check of a rectangular cantilever bracket with an end load | nothing |
| [`design_spec`](#design_spec) | Read a drone request into a design spec with fixed rules | nothing |
| [`design_run`](#design_run) | Design a buildable drone: parts, CAD, power board, harness, checks, build book | CadQuery and the design extras; the web only with `carts: true` |
| [`design_why`](#design_why) | Why each bought part of a finished run was chosen, and the requirement trace | a finished run |
| [`design_carts`](#design_carts) | One checked cart link or upload file per shop for a finished run | a finished run and the web |
| [`design_checks`](#design_checks) | Every check of a finished run with pass or fail, value and limit | a finished run |
| [`design_bom`](#design_bom) | Bill of materials of a finished run with totals | a finished run |
| [`design_explain`](#design_explain) | The engcalc calculations behind a finished run, filtered by topic | a finished run |

Other sections: [Starting the server](#starting-the-server), [Registering it with clients](#registering-it-with-clients-benchwright-install),
[Client config example](#client-config-example), [Listing the tools yourself](#listing-the-tools-yourself),
[Calling tools from a script](#calling-tools-from-a-script), [How results and errors come back](#how-results-and-errors-come-back),
[engcalc calculator domains](#engcalc-calculator-domains), [Environment variables](#environment-variables),
[Known issues](#known-issues).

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

> Engineering calculators with citations, and a drone design pipeline. For a calculation, call calc_search first,
> then calc_run with the id it returns, giving every input as a string with its unit; never do arithmetic yourself.
> For 'design me a drone that ...': call design_spec with the request, correct any field the request states
> differently, then design_run with that spec. Read the result's checks; design_explain shows the calculation
> behind any number.

To change the name, the instructions or the defaults, edit `INSTRUCTIONS`, `build_server()` and `main()` in
`benchwright/mcp_server.py`, and the `mcp` parser in `benchwright/cli.py`.

## Registering it with clients: `benchwright install`

`benchwright install` merges one server entry named `benchwright` into each coding agent's MCP config file. It
keeps every other entry, backs a file up once as `<file>.bak-benchwright` before the first change, and changes
nothing when the entry is already there.

```
$ benchwright install --help
usage: benchwright install [-h] [--target {claude,opencode,codex,junie,print}]
                           [--dry-run] [--command COMMAND]

options:
  -h, --help            show this help message and exit
  --target {claude,opencode,codex,junie,print}
                        which agent configs to write (default: every one
                        found)
  --dry-run
  --command COMMAND     the command that starts the server (default: this
                        Python)
```

| Option | Meaning |
|---|---|
| `--target NAME` | Write only this agent's config. Repeat it for more than one. Without it, every target whose file or folder exists is written (see [Known issues](#known-issues) for `claude`). |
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

Dry run on a machine where only `~/.claude.json` exists:

```
$ benchwright install --dry-run
server: ~/cadenv/bin/python3 -m benchwright mcp
would add      claude    ~/.claude.json
Then: lemonade launch <agent>, and ask it to design something with the benchwright tools.
```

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
$ benchwright install --dry-run --command "benchwright mcp"
server: benchwright mcp
would add      claude    ~/.claude.json
would update   opencode  ~/.config/opencode/opencode.json
would update   codex     ~/.codex/config.toml
Then: lemonade launch <agent>, and ask it to design something with the benchwright tools.
```

A file that is not valid JSON is skipped with `skip  <target> <path>: could not read it (...)` and the others are
still written. The command exits 0, or 1 when no target is chosen and none is found.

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

Names only:

```
$ python -c '
import asyncio
from benchwright.mcp_server import build_server
print([t.name for t in asyncio.run(build_server().list_tools())])
'
['calc_search', 'calc_run', 'bracket_check', 'design_spec', 'design_run', 'design_why', 'design_carts', 'design_checks', 'design_bom', 'design_explain']
```

`tests/test_mcp.py` checks this same list, so a new tool needs a line there too.

## Calling tools from a script

In-process, without a transport (this is how the examples below were made):

```python
# call.py: python call.py TOOL 'JSON ARGS'
import asyncio, json, sys
from benchwright.mcp_server import build_server

async def main():
    s = build_server()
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
                                   env=dict(os.environ), cwd=os.getcwd())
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
['calc_search', 'calc_run', 'bracket_check', 'design_spec', 'design_run', 'design_why', 'design_carts', 'design_checks', 'design_bom', 'design_explain']
{"ok": true, "tool": "calc_search", "query": "bolt torque for M8 preload", "match": "strong", "results": [{"id": "ma
```

## How results and errors come back

Every tool returns one text content item holding a JSON string. (mcp 2.x also wraps it as structured output
`{"result": "<that string>"}`; parse the string either way.)

There are three kinds of failure:

1. **Tool-level error inside a normal result.** `calc_search` and `calc_run` never raise. They return
   `{"ok": false, "error": {"code": ..., "message": ..., "fix": ...}, "next": ...}`. `bracket_check` returns
   `"verdict": "NEEDS INPUT"`. `design_run` returns `{"error": ...}` for unknown spec fields. The MCP result is
   not marked as an error in these cases, so the client's model reads the fix and calls again.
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
   [Known issues](#known-issues).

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

Read a drone request in plain English into a design spec, using fixed rules (no model). The client's model should
check each field against the request and pass corrections to `design_run` as `spec`.

**Needs Lemonade:** no. **Needs the web:** no. Took about 1 s.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `request` | string | yes | | The request, e.g. `"a quadcopter that carries a 300 g camera for 20 minutes under $400"`. |

### Returns

`{"spec": {...}, "notes": [str]}`. `spec` holds every field `design_run` accepts. `spec.source` says where each
field came from (`"rules"` here; `"client"` after a `design_run` override).

Example: `{"request": "a quadcopter that carries a 300 g camera for 20 minutes under $400"}`

```json
{
  "spec": {
    "request": "a quadcopter that carries a 300 g camera for 20 minutes under $400",
    "kind": "multirotor",
    "rotors": 4,
    "use": "camera",
    "payload_g": 300.0,
    "payload_desc": "camera",
    "payload_size_mm": [93.7, 66.9, 53.6],
    "flight_time_min": 20.0,
    "tw_target": 2.5,
    "budget_usd": 400.0,
    "max_diagonal_mm": null,
    "prop_class_in": null,
    "gps": false,
    "fpv_camera": "none",
    "frame_material": "pa-cf",
    "printer_bed_mm": [256.0, 256.0, 256.0],
    "altitude_m": 0.0,
    "cells": null,
    "style": "",
    "gripper": false,
    "payload_min_g": 0.0,
    "grip_open_mm": 0.0,
    "down_camera": false,
    "allow": [],
    "rejected": [],
    "notes": [],
    "source": {
      "rotors": "rules",
      "use": "rules",
      "payload_g": "rules",
      "payload_desc": "rules",
      "flight_time_min": "rules",
      "budget_usd": "rules"
    }
  },
  "notes": []
}
```

The rules live in `benchwright/design/spec.py` (`build_spec`).

### Errors

None of its own beyond argument validation.

---

## design_run

Design a buildable drone from a request. It sizes motors, props, ESCs and battery from the parts catalog with
engcalc, places everything, draws a KiCad power board, models the printed frame in CadQuery, plans the wiring
harness, loops on the real mass, checks balance, clearances and printability, writes firmware settings, can make
variants, and writes a build book PDF. Through MCP it runs with no model (`llm=None`): the rule fallbacks make
every choice that a Lemonade model would make in `benchwright design`.

Every requirement stated in the request is a hard rule. If no design meets them all, the run stops before the
build book and says which one fails, by how much, and the closest options.

**Needs Lemonade:** no. **Needs the web:** only with `carts: true`. **Needs:** CadQuery and the design extras
(`pip install -e ".[cad]"`). **Time:** the tool description says about 30 seconds; the example below, with
`optimise` and `manual` off, took 16 s on CPU.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `request` | string | yes | | The request in plain English. |
| `spec` | object or null | no | `null` | Fields to override from `design_spec`, e.g. `{"payload_g": 250, "gps": true}`. Any key other than the `design_spec` fields (except `request` and `source`) is refused. |
| `optimise` | boolean | no | `true` | Also make and score the cheaper / better / sexier variants. |
| `manual` | boolean | no | `true` | Write the step-by-step build book PDF. |
| `run` | string or null | no | `null` | Name of the run folder under `$BENCHWRIGHT_RUNS`. Default: a timestamp plus the request, e.g. `20261128-101500-a-quadcopter-that-carries-a-300-g-camera`. An absolute path is used as is. |
| `allow` | array of strings or null | no | `null` | Requirement ids to let go anyway, e.g. `["REQ-BUDGET"]`, or `"SCOPE"` for unrequested parts. Logged in the report. |
| `carts` | boolean | no | `false` | Also build one cart per shop (each link checked when online). Needs the web. Never signs in or buys. |

Allowed `spec` keys: `allow`, `altitude_m`, `budget_usd`, `cells`, `down_camera`, `flight_time_min`,
`fpv_camera`, `frame_material`, `gps`, `grip_open_mm`, `gripper`, `kind`, `max_diagonal_mm`, `notes`,
`payload_desc`, `payload_g`, `payload_min_g`, `payload_size_mm`, `printer_bed_mm`, `prop_class_in`, `rejected`,
`rotors`, `style`, `tw_target`, `use`.

### Returns

```
{"run": str (folder; the handle for the other design_ tools), "variant": str, "cost_usd": number,
 "mass_g": number, "flight_min": number, "thrust_to_weight": number,
 "parts": {role: part id}, "failed_checks": [{"id", "message"}] (severity "error" only),
 "scores": object or null (variant scores when optimise ran), "files": {key: path},
 "calculations": int (number of engcalc calls),
 "requirements": [{"id", "label", "source_text", "want", "measured", "ok", "allowed"}],
 "stopped": bool, "requirements_not_met": str (Markdown) or null,
 "out_of_scope": [{"field", "requirement", "was", "why"}],
 "carts": [{"shop", "total", "url", "file", "ok", "checked"}]}
```

Example: `{"request": "a quadcopter that carries a 300 g camera for 20 minutes", "run": "doc-example",
"optimise": false, "manual": false}` (`files` cut to three of its 29 keys):

```json
{
  "run": "$BENCHWRIGHT_RUNS/doc-example",
  "variant": "base",
  "cost_usd": 412.26,
  "mass_g": 1584,
  "flight_min": 22.5268,
  "thrust_to_weight": 5.2437,
  "parts": {"prop": "prop-13x4.4-cf", "motor": "mot-3508-580", "battery": "bat-6s-3000-lipo",
            "esc": "esc-4in1-45a-30", "fc": "fc-f405-30"},
  "failed_checks": [],
  "scores": null,
  "files": {
    "board_kicad_pcb": "$BENCHWRIGHT_RUNS/doc-example/base/board/power_board.kicad_pcb",
    "board_gerbers_zip": "$BENCHWRIGHT_RUNS/doc-example/base/fab/power_board/power_board_gerbers.zip",
    "project_report_pdf": "..."
  },
  "calculations": 107,
  "requirements": [
    {"id": "REQ-PAYLOAD", "label": "Payload", "source_text": "that carries a 300 g camera",
     "want": "at least 300 g", "measured": 2183.0, "ok": true, "allowed": false},
    {"id": "REQ-FLIGHT-TIME", "label": "Flight time", "source_text": "g camera for 20 minutes",
     "want": "at least 20 min", "measured": 22.5, "ok": true, "allowed": false},
    {"id": "REQ-ROTORS", "label": "Number of rotors", "source_text": "a quadcopter",
     "want": "4 rotors", "measured": 4, "ok": true, "allowed": false}
  ],
  "stopped": false,
  "requirements_not_met": null,
  "out_of_scope": [
    {"field": "arm_tube", "requirement": "carbon fibre tube 16 x 14 mm, cut to 235 mm", "was": "$11",
     "why": "on the bill of materials, but no requirement or physical need calls for it"}
  ],
  "carts": []
}
```

The other `files` keys were: `board_netlist`, `board_png`, `board_step`, `esc_kicad_pcb`, `esc_png`,
`board_bom_jlc`, `board_cpl_jlc`, `board_schematic_pdf`, `board_layout_pdf`, `board_renderback_png`,
`board_fab_notes`, `esc_gerbers_zip`, `esc_bom_jlc`, `esc_cpl_jlc`, `esc_schematic_pdf`, `esc_layout_pdf`,
`esc_renderback_png`, `esc_fab_notes`, `board_report_pdf`, `firmware`, `design_json`, `render_iso`, `render_top`,
`render_side`, `render_exploded`, `model_trace`. The run folder held `base/`, `calculations.jsonl`,
`calculations.md`, `design.json`, `events.jsonl`, `model_trace.md`, `project_report.pdf` and `renders/`.

A request it cannot meet, `"... for 20 minutes under $150"`, returns `"stopped": true` with:

```json
"failed_checks": [
  {"id": "BUDGET", "message": "bill of materials $338 against the $150 budget in the request"},
  {"id": "REQ-BUDGET", "message": "Total cost: you asked for at most $150 (\"under $150\"); this design has $338"}
]
```

and `requirements_not_met` starting:

```
# No design meets every requirement

Benchwright stopped before writing the build book, because it will not ship a design that breaks something you asked for. These are the requirements no design met:

- **Total cost**: you asked for at most $150 ("under $150"). The closest design has $338, $188 over.
```

To keep that design anyway, call again with `"allow": ["REQ-BUDGET"]`. (The Markdown suggests the CLI flag
`--allow REQ-BUDGET`, which is the same thing.)

### Errors

- Unknown `spec` key: a normal result, e.g.
  `{"error": "unknown spec fields ['payload']; allowed: ['allow', 'altitude_m', ...]"}`.
- Any exception inside the pipeline reaches the client as `Error executing tool design_run` (see
  [How results and errors come back](#how-results-and-errors-come-back)).

---

## design_why

Why each bought part of a finished run was chosen: what it is for, which stated requirement it serves (or which
physical need), the alternatives and why they lost, and its margin. Also the requirement traceability table and
anything dropped as out of scope.

**Needs Lemonade:** no. **Needs the web:** no. Reads `design.json` in the run folder.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`: a folder name under `$BENCHWRIGHT_RUNS` or an absolute path. |

### Returns

`{"parts": [{"ref", "part", "why", "serves", "derived", "alternatives", "margin"}], "requirements": [...same as
design_run...], "derived_needs": [{"need", "why"}], "out_of_scope": [...]}`

Example: `{"run": "doc-example"}` (two of the parts kept):

```json
{
  "parts": [
    {"ref": "motor", "part": "3508 580 kv brushless motor",
     "why": "With the 13 in carbon two-blade prop (13x4.4) and the 6S 3000 mAh LiPo 50C, the best-scoring set in the propulsion screen: it lifts the whole drone 5.2 times over and hovers 22.5 min.",
     "serves": ["REQ-FLIGHT-TIME", "REQ-PAYLOAD"], "derived": null, "alternatives": [],
     "margin": "+2.5 min over the 20 min asked"},
    {"ref": "prop", "part": "13 in carbon two-blade prop (13x4.4)",
     "why": "Matched to the motor in the same screen: the biggest prop the frame and the motor's current limit allow, because a bigger prop moving air slowly hovers on less power.",
     "serves": ["REQ-FLIGHT-TIME", "REQ-PAYLOAD"], "derived": null, "alternatives": [], "margin": ""}
  ],
  "derived_needs": [
    {"need": "airframe, motors, props, ESC, flight controller, battery", "why": "the minimum that flies"},
    {"need": "receiver", "why": "you need a radio link to fly it and to stop it"},
    {"need": "power board with a 5 V supply", "why": "the flight controller and accessories run on 5 V, the battery is 6S"},
    {"need": "payload cradle", "why": "something to hang the payload from"}
  ]
}
```

### Errors

A `run` with no `design.json` raises; the client gets `isError: true` with `Error executing tool design_why`. The
server's stderr says `no finished design at <path>; run design_run first`.

---

## design_carts

Carts for a finished run: picks a shop for each part on price, stock, shipping and the number of orders, builds one
cart link or upload file per shop (Shopify hobby shops, Amazon, LCSC, JLCPCB, Mouser and DigiKey files, search
links for the rest), and opens every link as a visitor to check it. Never signs in, never pays, never buys.

**Needs Lemonade:** no. **Needs the web:** yes. It first probes one shop's public search; with no web it still
returns, with `"online": false` and lines marked `not looked up: no web from here` (from the code). It writes `carts.json`,
`carts.md`, `cart_lcsc.csv` and second-source BOM files into the run folder.

This tool was not called for this doc because it makes web requests. The shape below is read from
`fetch()` in `benchwright/design/carts.py`.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`. |

### Returns

```
{"tool": "benchwright carts", "at": str, "online": bool, "errors": [str] (up to 20),
 "shops": [{"shop", "kind": "shopify"|"amazon"|"jlcpcb"|"lcsc"|"list", "lines", "total", "items": [...],
            "url" or "file", "how" (upload shops), "ok": bool or null, "checked": str}],
 "total": number, "orders": int}
```

### Errors

Same missing-run behaviour as `design_why`.

---

## design_checks

Every check of a finished run: mass match, thrust, endurance, ESC current, board DRC/ERC and traces, arm strength,
sag and resonance, wiring drop and bends, balance, prop clearance, print bed fit.

**Needs Lemonade:** no. **Needs the web:** no.

### Inputs

| Name | Type | Required | Default | Meaning |
|---|---|---|---|---|
| `run` | string | yes | | The `run` value from `design_run`. |
| `failed_only` | boolean | no | `false` | Return only checks with `ok: false`, of any severity. |

### Returns

A list of `{"id", "ok", "message", "stage", "severity", "value", "limit"}`. A passing check has severity `info`.
A failing one has `error`, `warn` or `warning`. Only `error` failures count in `design_run`'s `failed_checks`, so
`failed_only: true` can list warnings while `failed_checks` is empty.

Example: `{"run": "doc-example"}` returned 42 checks; the first two:

```json
[
  {"id": "FC-UARTS", "ok": true, "message": "1 of 6 UARTs used", "stage": "power", "severity": "info",
   "value": null, "limit": null},
  {"id": "BOARD-5V-TRACE", "ok": true,
   "message": "5 V bus 0.8 mm wide carries 0.52 A; IPC-2221 needs 0.03 mm at 30 K rise, 2 oz",
   "stage": "board", "severity": "info", "value": 0.8, "limit": 0.030794557428988165}
]
```

`{"run": "doc-example", "failed_only": true}`:

```json
[
  {"id": "BOARD-LCSC", "ok": false, "message": "power_board: 1 of 2 assembled lines verified in stock at LCSC; 1 carry a part number (run `benchwright lookup` to check stock)", "stage": "dfm", "severity": "warning", "value": 1, "limit": 2},
  {"id": "ESC-LCSC", "ok": false, "message": "esc_power_stage: 7 of 8 assembled lines verified in stock at LCSC; 7 carry a part number (run `benchwright lookup` to check stock)", "stage": "dfm", "severity": "warning", "value": 7, "limit": 8},
  {"id": "SCOPE", "ok": false, "message": "not asked for and not needed: carbon fibre tube 16 x 14 mm, cut to 235 mm (taken off the bill)", "stage": "requirements", "severity": "warn", "value": null, "limit": null}
]
```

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
"mass_g": number}`. Prices are from the parts catalog (`source: "catalog (typical)"`), not live quotes.

Example: `{"run": "doc-example"}` returned 36 lines, `cost_usd` 412.26 and `mass_g` 1584.5. The first two lines:

```json
[
  {"ref": "motor", "name": "3508 580 kv brushless motor", "qty": 4, "unit_price": 45, "mass_g": 103.0,
   "source": "catalog (typical)", "kind": "buy", "note": "", "total": 180},
  {"ref": "prop", "name": "13 in carbon two-blade prop (13x4.4) (2 CW + 2 CCW per 4)", "qty": 4,
   "unit_price": 9.0, "mass_g": 18.0, "source": "catalog (typical)", "kind": "buy", "note": "", "total": 36.0}
]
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
| `topic` | string | no | `""` | Case-insensitive text matched anywhere in a calculation record: a calculator id or a stage, e.g. `"propeller"`, `"battery"`, `"wire"`, `"arm"`. Empty returns the sorted list of calculator ids used. |
| `limit` | integer | no | `12` | Most records to return when `topic` is set. |

### Returns

With no topic, a sorted list of calculator ids. With a topic, a list of records
`{"t", "stage", "kind": "calc", "calc", "inputs", "outputs", "warnings"}` in run order. Records come in the order
the run made them, so early hits can be for candidates screened out later.

Example: `{"run": "doc-example"}` returned 26 ids, starting:

```json
["capacitor_standard_value", "dynamics_vibration.beam_point_mass_frequency", "dynamics_vibration.center_of_mass",
 "edge_rate_rules", "junction_temperature", "manufacturing.fdm_part_mass_estimate", "materials.filament_properties",
 "mechanics_solids.beam_cantilever_point_load", "mechanics_solids.bending_stress", "mechanics_solids.section_circle",
 "mechanics_solids.section_rectangle", "microstrip_impedance"]
```

`{"run": "doc-example", "topic": "battery", "limit": 1}` (the first hit is a 5000 mAh candidate from the
propulsion screen; the chosen pack is 3000 mAh):

```json
[
  {
    "t": 0.004,
    "stage": "propulsion",
    "kind": "calc",
    "calc": "power_motors.battery_runtime_power",
    "inputs": {"voltage": "22.200000000000003 V", "capacity": "5000 mAh", "load_power": "238.66139336 W",
               "usable_fraction": "0.8"},
    "outputs": {"energy": "111 Wh", "usable_energy": "88.8 Wh", "runtime": "0.37208 h", "battery_current": "10.751 A"},
    "warnings": []
  }
]
```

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
| `machine_elements` | 62 | 26 |
| `manufacturing` | 40 | 6 |
| `materials` | 18 | 6 |
| `mechanics_solids` | 68 | 7 |
| `optics_cameras` | 67 | 6 |
| `pcb_signal` | 37 | 5 |
| `power_motors` | 54 | 6 |
| `thermal` | 60 | 9 |
| `units_constants_math` | 93 | 7 |
| total | 857 | 126 |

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
  electrical_circuits    73 calculators   7 tables  Electrical circuits
  ...
  units_constants_math   93 calculators   7 tables  Units, constants and engineering math
```

Its other subcommands are `search`, `describe`, `run`, `convert`, `tables`, `table`, `constants`, `units`,
`schema`, `call`, `tool` and `test`; see `python -m engcalc --help` and `engcalc/README.md`. To add a calculator or
domain, follow `engcalc/CONTRIBUTING.md`; new ones show up in `calc_search` with no change to the MCP server.

## Environment variables

| Variable | Used by | Default | Meaning |
|---|---|---|---|
| `BENCHWRIGHT_RUNS` | all `design_*` tools | `~/benchwright-runs` | Folder that holds design runs. A relative `run` is looked up here. |
| `BENCHWRIGHT_HOME` | `benchwright install` | your home folder | Folder in which the agent config files are looked for and written. |

`design_run` captures the pipeline's printed output so nothing but MCP traffic reaches stdout on the stdio
transport.

## Known issues

These were seen while writing this doc, on mcp 2.3.0:

- **Exception messages are hidden from the client.** With mcp 2.x, an exception that is not an MCP `ToolError`
  reaches the client only as `Error executing tool <name>`. This hits `_run_dir()` (`mcp_server.py:83`, a missing
  run for any `design_*` tool except `design_spec` and `design_run`) and `q()` in `bracket_check`
  (`mcp_server.py:59-60`, a dimension like `"120mm"`). The real message is only in the server's stderr.
- **`benchwright install` with no `--target` always picks `claude`.** It chooses a target when its file or its
  parent folder exists (`install.py:108`). The parent of `~/.claude.json` is the home folder, which always exists,
  so the "No coding agent configs found" message (`install.py:110`) never shows, and a plain install creates
  `~/.claude.json` even where Claude Code is not installed. Use `--target` to be explicit.
- The README (`README.md:162-163`) and the module docstring (`mcp_server.py:7-8`) list eight tools; the server
  also has `design_why` and `design_carts`.
- Check severities are documented as `error | warn | info` (`benchwright/design/state.py:32`), but the LCSC stock
  checks use `warning` (`benchwright/design/fab.py:553`).
