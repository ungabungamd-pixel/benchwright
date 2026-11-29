"""Netlist checks, ported from carrier-forge (cforge/checks/base.py and checks/electrical.py).

The electrical check is unchanged apart from RAILS, which takes the board's own rail names.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Finding:
    check: str                  # "pin_map.gnd", "erc.lib_symbol_issues", "drc.clearance"
    severity: str               # "error" | "warning" | "info"
    message: str
    refs: tuple[str, ...] = ()


@dataclass
class CheckReport:
    findings: list[Finding]

    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    def ok(self) -> bool:
        return not self.errors()

    def to_json(self) -> dict:
        counts: dict[str, int] = {}
        for f in self.findings:
            counts[f.check] = counts.get(f.check, 0) + 1
        return {"ok": self.ok(), "errors": len(self.errors()), "counts": dict(sorted(counts.items())),
                "findings": [{**asdict(f), "refs": list(f.refs)} for f in self.findings]}


import re

from .ir import Netlist, PinRef

RAILS = ("GND", "+5V", "+3V3", "+1V8")
_NC = re.compile(r"(?i)^(NC|N\.C\.|DNC)$")
_GND = re.compile(r"(?i)^(GND|VSS|EP|PAD|GND_.*)$")


def base_name(name: str, pad: str) -> str:
    """Pin function without KiCad's trailing `_<pad>` suffix (e.g. "+5v_(Input)_77" -> "+5v_(Input)")."""
    return name[: -len(f"_{pad}")] if name.endswith(f"_{pad}") else name


def check_electrical(nl: Netlist, rails: tuple[str, ...] = RAILS) -> CheckReport:
    f: list[Finding] = []
    for n in nl.sorted_nets():
        if len(n.pins) == 1:
            (p,) = n.pins
            f.append(Finding("electrical.single_pin_net", "warning", f"net {n.name!r} has one pin",
                             (f"{p.ref}.{p.pad}",)))
    on_net = {p for n in nl.nets.values() for p in n.pins}
    for key in sorted(nl.components):
        c = nl.components[key]
        pads = nl.pins_of(key)
        if c.kind == "U":
            for pad, fn in sorted(c.pin_names.items()):
                if PinRef(key, pad) not in on_net and not _NC.match(base_name(fn, pad)):
                    f.append(Finding("electrical.floating_ic_pin", "error", f"{c.ref}.{pad} ({fn}) is on no net",
                                     (f"{c.ref}.{pad}",)))
        if c.kind in ("U", "J"):
            for pad, fn in sorted(c.pin_names.items()):
                if _GND.match(base_name(fn, pad)) and pads.get(pad) not in (None, "GND"):
                    f.append(Finding("electrical.missing_gnd", "error",
                                     f"{c.ref}.{pad} ({fn}) is on {pads.get(pad)!r}, not GND", (f"{c.ref}.{pad}",)))
    for p_net, n_net in nl.diff_pairs:
        a, b = nl.nets.get(p_net), nl.nets.get(n_net)
        why = None
        if a is None or b is None:
            why = "net missing"
        elif a.netclass != b.netclass:
            why = f"classes differ ({a.netclass} / {b.netclass})"
        elif len(a.pins) < 2 or len(b.pins) < 2:
            why = "a leg has fewer than 2 pins"
        if why:
            f.append(Finding("electrical.diff_pair_complete", "error", f"pair ({p_net}, {n_net}): {why}",
                             (p_net, n_net)))
    seen: dict[PinRef, str] = {}
    for r in rails:
        for p in sorted(nl.nets[r].pins) if r in nl.nets else []:
            if p in seen:
                f.append(Finding("electrical.rail_short", "error", f"{p.ref}.{p.pad} on both {seen[p]} and {r}",
                                 (seen[p], r)))
            seen.setdefault(p, r)
    return CheckReport(f)
