"""`benchwright install`: add the Benchwright MCP server to the coding agents that `lemonade launch` starts.

Each agent keeps its MCP servers in its own config file. This merges one entry named "benchwright" into each
file it finds (or the ones named with --target), keeps every other entry, and backs the file up first as
<file>.bak-benchwright. Running it twice changes nothing the second time.

    claude    ~/.claude.json                         {"mcpServers": {"benchwright": {"command": ..., "args": [...]}}}
    opencode  ~/.config/opencode/opencode.json       {"mcp": {"benchwright": {"type": "local", "command": [...]}}}
    codex     ~/.codex/config.toml                   [mcp_servers.benchwright]  command = ...  args = [...]
    junie     ~/.junie/mcp/mcp.json                  {"mcpServers": {"benchwright": {...}}}
    print     prints the entries to paste anywhere else (Cursor, VS Code, Lemonade's own app once it hosts MCP)

The server is started as `<this python> -m benchwright mcp`, so it works inside a virtual environment without
needing `benchwright` on PATH. Any Lemonade model the profile names is used; the server itself needs no GPU.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

NAME = "benchwright"


def _home() -> Path:
    return Path(os.environ.get("BENCHWRIGHT_HOME") or Path.home())


def targets() -> dict[str, Path]:
    h = _home()
    return {
        "claude": h / ".claude.json",
        "opencode": h / ".config" / "opencode" / "opencode.json",
        "codex": h / ".codex" / "config.toml",
        "junie": h / ".junie" / "mcp" / "mcp.json",
    }


def server_command(command: str | None = None) -> list[str]:
    if command:
        return command.split()
    return [sys.executable, "-m", "benchwright", "mcp"]


def _backup(p: Path) -> None:
    if p.exists():
        b = p.with_name(p.name + ".bak-benchwright")
        if not b.exists():
            shutil.copy2(p, b)


def _load_json(p: Path) -> dict:
    if not p.exists() or not p.read_text(encoding="utf-8").strip():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def _json_entry(kind: str, cmd: list[str]) -> tuple[str, dict]:
    if kind == "opencode":
        return "mcp", {"type": "local", "command": cmd, "enabled": True}
    return "mcpServers", {"command": cmd[0], "args": cmd[1:], "type": "stdio"} if kind == "claude" else \
        {"command": cmd[0], "args": cmd[1:]}


def _toml_block(cmd: list[str]) -> str:
    q = lambda s: json.dumps(s)                  # TOML basic strings use the same escapes as JSON
    return (f"[mcp_servers.{NAME}]\ncommand = {q(cmd[0])}\nargs = [" + ", ".join(q(a) for a in cmd[1:]) + "]\n")


def plan(kind: str, path: Path, cmd: list[str]) -> tuple[str, str | None]:
    """(what happens, new file text or None when nothing changes)."""
    if kind == "codex":
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        block = _toml_block(cmd)
        pat = re.compile(rf"^\[mcp_servers\.{NAME}\]\n(?:(?!\[).*\n?)*", re.M)
        if pat.search(old):
            new = pat.sub(block, old, count=1)
            verb = "updated"
        else:
            new = old + ("" if not old or old.endswith("\n") else "\n") + ("\n" if old else "") + block
            verb = "added"
        return (verb, new) if new != old else ("already set", None)
    data = _load_json(path)
    key, entry = _json_entry(kind, cmd)
    cur = data.get(key, {}).get(NAME)
    if cur == entry:
        return "already set", None
    data.setdefault(key, {})[NAME] = entry
    return ("updated" if cur else "added"), json.dumps(data, indent=2) + "\n"


def install(targets_: list[str] | None = None, dry_run: bool = False, command: str | None = None) -> int:
    cmd = server_command(command)
    all_t = targets()
    if targets_ and "print" in targets_:
        print(json.dumps({"mcpServers": {NAME: {"command": cmd[0], "args": cmd[1:]}}}, indent=2))
        print()
        print(_toml_block(cmd))
        targets_ = [t for t in targets_ if t != "print"]
        if not targets_:
            return 0
    if targets_:
        chosen = {k: all_t[k] for k in targets_}
    else:                                          # every agent whose config folder exists
        chosen = {k: p for k, p in all_t.items() if p.exists() or p.parent.exists()}
        if not chosen:
            print("No coding agent configs found. Name one with --target (claude, opencode, codex, junie), "
                  "or --target print for the entry to paste.")
            return 1
    print(f"server: {' '.join(cmd)}")
    for kind, path in chosen.items():
        try:
            verb, text = plan(kind, path, cmd)
        except (json.JSONDecodeError, OSError) as e:
            print(f"skip  {kind:<9} {path}: could not read it ({e})")
            continue
        if text is None or dry_run:
            shown = {"added": "would add", "updated": "would update"}.get(verb, verb) if dry_run and text else verb
            print(f"{shown:<14} {kind:<9} {path}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        _backup(path)
        path.write_text(text, encoding="utf-8")
        print(f"{verb:<14} {kind:<9} {path}")
    if "claude" in chosen and not dry_run:            # a /bench slash command for Claude Code
        cmdf = _home() / ".claude" / "commands" / "bench.md"
        cmdf.parent.mkdir(parents=True, exist_ok=True)
        cmdf.write_text("---\ndescription: Switch the Benchwright hardware-design tools on or off (on, off, "
                        "status)\nallowed-tools: Bash\n---\nRun this and report its output in one line:\n\n"
                        f"`{' '.join(cmd[:-1])} bench $ARGUMENTS`\n", encoding="utf-8")
        print(f"{'added':<14} {'claude':<9} {cmdf} (/bench on, /bench off, /bench status)")
    print("Then: lemonade launch <agent>, and ask it to design something. The agent sees one tool, design_hardware, "
          "until a design request comes in; `benchwright bench off` hides it.")
    return 0
