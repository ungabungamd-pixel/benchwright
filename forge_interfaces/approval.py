"""What the owner's approval card can show of a waiver (SECURITY_TODO #7, second review round).

forge__cad_waive is approval-gated by deploy/openclaw/approval-gate/index.ts: the owner sees a card and allows or
denies. The card shows the free-text reason IN FULL or is deny-only, never a cut version, so for every approved call
the reason forge stores (node.yaml waivers, job.meta waivers) and passes on (cadforge Finding.waiver_reason, the S8
report model) is exactly the text the owner saw. This module is the server side of that contract: a reason longer
than the card can carry is refused, so text beyond what the owner was shown can never be persisted.

It also holds which waivers may take effect (SECURITY_FIXES 1b): split_waivers / waiver_is_approved, used by
cadforge's assembly engine and check runner at the point of use. forge's sync_waivers applies the same exact match
(forge.security.keep_waiver, kept there so that module stays free of pydantic).

Standard library only (no pydantic / starlette / mcp): forge_interfaces.cad.Waiver calls check_waiver_reason, and the
planned stdlib port of forge reuses it unchanged. The plugin's REASON_MAX must equal WAIVER_REASON_MAX
(tests/test_approval_gate.py checks it).
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

# Code points (Python len(), JSON Schema maxLength and the plugin's [...s].length all count the same way). With
# typical job_id / rule_id / target values a reason this long still fits the gateway's 512-code-point card.
WAIVER_REASON_MAX = 300


def check_waiver_reason(reason: Any) -> str:
    """`reason` if it is a non-empty string of at most WAIVER_REASON_MAX code points, else ValueError."""
    if not isinstance(reason, str):
        raise ValueError("waiver reason must be a string")
    if not reason:
        raise ValueError("waiver reason is empty")
    if len(reason) > WAIVER_REASON_MAX:
        raise ValueError(f"waiver reason is {len(reason)} chars, at most {WAIVER_REASON_MAX}: the owner's approval "
                         "card shows the reason in full or not at all")
    return reason


# --------------------------------------------------------------------------------------------- approved waivers (1b)
# A waiver takes effect only where it is USED (cadforge's assembly engine and check runner), against the owner-
# approved ledger forge passes in (params['waivers'] = forge.security.approved_waivers(job.meta), written only by the
# approval-gated cad_waive). node.yaml is writable by model-driven stages, so a node.yaml waiver that is not in the
# ledger is ignored - also in the middle of a stage, before forge's next sync_waivers. `approved=None` means there is
# no ledger: cadforge was run by the owner directly (the cadforge CLI), and node.yaml waivers are his own.

def _field(w: Any, key: str) -> str | None:
    v = w.get(key) if isinstance(w, Mapping) else getattr(w, key, None)
    return v if isinstance(v, str) else None


def waiver_is_approved(node: str, rule_id: str, target: str, approved: Iterable[Any]) -> bool:
    """True only if a ledger entry has exactly this rule_id and target and lists `node` among its nodes."""
    for a in approved:
        nodes = a.get("nodes") if isinstance(a, Mapping) else getattr(a, "nodes", None)
        if (_field(a, "rule_id") == rule_id and _field(a, "target") == target
                and isinstance(nodes, (list, tuple)) and node in nodes):
            return True
    return False


def split_waivers(node: str, waivers: Iterable[Any], approved: Iterable[Any] | None) -> tuple[list, list]:
    """(applied, ignored): the node.yaml `waivers` of `node` that may take effect, and those that may not.
    approved=None (no ledger, an owner's own cadforge run) applies them all."""
    waivers = list(waivers or [])
    if approved is None:
        return waivers, []
    approved = list(approved)
    applied, ignored = [], []
    for w in waivers:
        rule_id, target = _field(w, "rule_id"), _field(w, "target")
        ok = rule_id is not None and target is not None and waiver_is_approved(node, rule_id, target, approved)
        (applied if ok else ignored).append(w)
    return applied, ignored


def ignored_waiver_notes(node: str, ignored: Iterable[Any]) -> list[str]:
    """One report line per node.yaml waiver that was not applied."""
    return [f"unapproved waiver ignored: {_field(w, 'rule_id')} on {_field(w, 'target')} (node {node}; not in the "
            f"owner-approved cad_waive ledger)" for w in ignored]
