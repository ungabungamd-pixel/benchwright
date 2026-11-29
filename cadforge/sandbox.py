"""Run untrusted (LLM-written) code: contract in forge_interfaces.sandbox.

Phase 1 backend 'subprocess' (Windows): fresh temp workdir, scrubbed environment (allowlist only - no API keys or
tokens, no PYTHONPATH), `python -I`, hard timeout with process-TREE kill, stdout/stderr tails. Reports
enforced=['timeout','tempdir','env_scrub'] - it does not isolate the network or cap memory, and must not claim to.
Box backend 'bwrap': the HARNESS_DESIGN §3.0 wrapper (systemd-run MemoryMax/CPUQuota, bwrap --unshare-all,
read-only venv and cadforge, `timeout -k 5`). Same SandboxSpec in, same SandboxResult out.
Until this is implemented, cadforge.loop.sandbox_compat runs untrusted code. On Windows it runs it at Low integrity
with ro_fs. Elsewhere it refuses to run it. Whatever backend replaces it must keep FORGE_HOME out of the sandbox's
writable paths: jobs.db there holds forge's cad_waive ledger, which is what cadforge trusts to apply a waiver
(SECURITY_FIXES 1b)."""
from __future__ import annotations

from forge_interfaces.sandbox import SandboxResult, SandboxSpec


def scrubbed_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Minimal environment for the child (allowlist), plus `extra`."""
    raise NotImplementedError("P1")


def run_sandboxed(spec: SandboxSpec, backend: str | None = None) -> SandboxResult:
    """backend None = 'bwrap' if available (Linux) else 'subprocess'."""
    raise NotImplementedError("P1")
