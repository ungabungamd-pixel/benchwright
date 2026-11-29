"""Plan-time validators that return Findings with rule ids (never raise on bad LLM input):
- validate_tree:          propose_tree  -> R-DEC-1..7, bed fit, envelope sanity, DFMA answers, coarse clash gate
                          (ASM-ENV-01 at plan time), fixed refs exist (HARNESS_DESIGN §3.3.3, §3.3.8)
- validate_interfaces:    propose_interfaces -> I1-I8 (HARNESS_DESIGN §3.3.4 table)
- validate_change_orders: ChangeOrder policy 1-6 (HARNESS_DESIGN §3.3.7)"""
from __future__ import annotations

from forge_interfaces.cad import ChangeOrder, Contract, NodeSpec, ProjectTree
from forge_interfaces.findings import ValidationResult


def validate_tree(tree: ProjectTree, profile: dict, known_refs: set[str]) -> ValidationResult:
    raise NotImplementedError("P1/P3")


def validate_interfaces(node: NodeSpec, contracts: dict[str, Contract]) -> ValidationResult:
    raise NotImplementedError("P1/P3")


def validate_change_orders(orders: list[ChangeOrder], node: NodeSpec, contracts: dict[str, Contract],
                           failing_rules: set[str]) -> ValidationResult:
    raise NotImplementedError("P3")
