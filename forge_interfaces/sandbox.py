"""Contract for running UNTRUSTED (LLM-written) code. Implemented by cadforge.sandbox (CAD body.py, freecadcmd)
and reused by any lane that executes model output.

Phase 1 (Windows PC) backend `subprocess`: a child process with a hard timeout (process-tree kill), a fresh temp
working directory, and a SCRUBBED environment (allowlist only: no API keys, tokens, HOME secrets, PYTHONPATH).
It does NOT isolate the network or cap memory: `SandboxResult.enforced` must say exactly what was enforced.
For LLM-written code it also makes the filesystem read-only outside the workdir (`ro_fs`: Windows low integrity,
SECURITY_FIXES 1b), because FORGE_HOME holds forge's cad_waive ledger. A host that cannot do that runs no such code.

Box backend `bwrap` (HARNESS_DESIGN §3.0 "Sandbox"): systemd-run MemoryMax/CPUQuota + bwrap --unshare-all
(no network), read-only /usr and venv, `timeout -k 5`; FORGE_HOME is never bound. Same SandboxSpec in, same
SandboxResult out: that is the seam.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

_Strict = ConfigDict(extra="forbid")

Limit = Literal["timeout", "tempdir", "env_scrub", "no_network", "mem_max", "cpu_quota", "ro_fs"]


class SandboxSpec(BaseModel):
    model_config = _Strict
    argv: list[str] = Field(min_length=1, description="fixed argv list; never a shell string")
    timeout_s: float = Field(default=120, gt=0)          # build_part 120 s, inspect_part 60 s, freecadcmd 180 s
    kill_grace_s: float = Field(default=5, ge=0)
    workdir: str | None = Field(default=None, description="None = create a fresh temp dir")
    files: dict[str, str] = Field(default_factory=dict, description="relative path -> text written before run")
    env: dict[str, str] = Field(default_factory=dict, description="explicit vars added AFTER scrubbing")
    mem_max_mb: int | None = 8192
    cpu_quota_pct: int | None = 400
    capture_limit: int = Field(default=20000, description="max chars kept from each of stdout/stderr (tail)")
    keep_workdir: bool = True                            # outputs (report.json, part.brep) are read from it


class SandboxResult(BaseModel):
    model_config = _Strict
    returncode: int | None                               # None if killed on timeout
    timed_out: bool
    stdout: str
    stderr: str
    wall_s: float
    workdir: str
    backend: Literal["subprocess", "bwrap"]
    enforced: list[Limit] = Field(description="limits actually enforced by the backend - never overstate")
