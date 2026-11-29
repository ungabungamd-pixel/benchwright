"""Part build cache (HARNESS_DESIGN §3.3.2): key = sha256(contract + used param values + body.py + rules.lock +
cadquery version). Finished parts are never rebuilt after a crash/reboot (gate S4)."""
from __future__ import annotations

from forge_interfaces.cad import Contract


def build_key(contract: Contract, params: dict[str, float], body_py: str, rules_lock: str, cq_version: str) -> str:
    raise NotImplementedError("P1")
