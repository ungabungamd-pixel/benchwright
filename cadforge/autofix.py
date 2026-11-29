"""Deterministic auto-fixes AF-1..AF-7 (CAD_RULES §14), logged as rule-cited ChangeOrders. clearance_cut and
waivers are NEVER automatic (owner options only)."""
from __future__ import annotations

from forge_interfaces.cad import AssemblyReport, ChangeOrder, Contract, NodeSpec


def auto_fix(report: AssemblyReport, node: NodeSpec, contracts: dict[str, Contract]) -> list[ChangeOrder]:
    """ChangeOrders the engine applies on its own before asking the integrator LLM (empty = nothing to fix)."""
    raise NotImplementedError("P1")
