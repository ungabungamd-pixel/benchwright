"""Netlist IR, ported unchanged from carrier-forge (cforge/ir.py). The original docstring follows. Netlist IR (FROZEN contract, docs/architecture.md)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NETCLASSES = ("Default", "Power", "USB2_90", "USB3_90", "ETH_100", "PCIE_90", "HDMI_100", "MIPI_100")
NETCLASS_GEOMETRY_MM = {  # provisional, L1 of JLC04161H-7628 (field solver); M-SI milestone refines
    "Default": {"track": 0.15, "clearance": 0.127}, "Power": {"track": 0.15, "clearance": 0.127},  # D-7, D-8
    "USB2_90": {"track": 0.217, "clearance": 0.15, "dp_gap": 0.15},
    "USB3_90": {"track": 0.217, "clearance": 0.15, "dp_gap": 0.15},
    "PCIE_90": {"track": 0.217, "clearance": 0.15, "dp_gap": 0.15},
    "ETH_100": {"track": 0.156, "clearance": 0.15, "dp_gap": 0.15},
    "HDMI_100": {"track": 0.156, "clearance": 0.15, "dp_gap": 0.15},
    "MIPI_100": {"track": 0.156, "clearance": 0.15, "dp_gap": 0.15},
}


@dataclass(frozen=True, order=True)
class PinRef:
    ref: str        # "R3", "Module1"
    pad: str        # footprint pad number as string: "1", "77", "A4"


@dataclass
class Component:
    ref: str                                   # unique after annotate(); blocks use "R?" placeholders
    footprint: str                             # "Lib:Name", e.g. "Resistor_SMD:R_0402_1005Metric"
    value: str
    kind: str                                  # R C L FB D LED U J SW Y TP MH SOM
    fields: dict[str, str] = field(default_factory=dict)       # "LCSC","MPN","Block","Instance","SrcRef"
    pin_names: dict[str, str] = field(default_factory=dict)    # EVERY known pad -> pin function ("" if none)


@dataclass
class Net:
    name: str
    pins: set[PinRef] = field(default_factory=set)
    netclass: str = "Default"                  # must be in NETCLASSES


def _is_placeholder(ref: str) -> bool:
    return ref.endswith("?")


@dataclass
class Netlist:
    components: dict[str, Component] = field(default_factory=dict)
    nets: dict[str, Net] = field(default_factory=dict)
    diff_pairs: list[tuple[str, str]] = field(default_factory=list)   # (P net, N net)

    def add(self, comp: Component) -> Component:
        """Add a component. Placeholder refs ("R?") may repeat: stored under a unique internal key."""
        if _is_placeholder(comp.ref):
            n = 0
            while f"{comp.ref}#{n}" in self.components:
                n += 1
            self.components[f"{comp.ref}#{n}"] = comp
            return comp
        if comp.ref in self.components:
            raise ValueError(f"duplicate component ref {comp.ref!r}")
        self.components[comp.ref] = comp
        return comp

    def connect(self, net: str, ref: str, pad: str, netclass: str | None = None) -> None:
        n = self.nets.get(net)
        if n is None:
            n = self.nets[net] = Net(net)
        n.pins.add(PinRef(ref, str(pad)))
        if netclass is not None:
            n.netclass = netclass

    def merge(self, other: Netlist) -> None:
        """Union of components, nets and diff pairs. Placeholder pins are re-keyed so they stay distinct."""
        for c in other.components.values():
            if not _is_placeholder(c.ref) and c.ref in self.components:
                raise ValueError(f"ref collision on merge: {c.ref!r}")
        rekey: dict[str, str] = {}
        for key, c in other.components.items():
            if _is_placeholder(c.ref):
                before = set(self.components)
                self.add(c)
                (new_key,) = set(self.components) - before
                rekey[key] = new_key
            else:
                self.add(c)
        for n in other.nets.values():
            for p in n.pins:
                self.connect(n.name, rekey.get(p.ref, p.ref), p.pad, None)
            if n.netclass != "Default":
                self.nets[n.name].netclass = n.netclass
        for pair in other.diff_pairs:
            if tuple(pair) not in self.diff_pairs:
                self.diff_pairs.append(tuple(pair))

    def annotate(self) -> None:
        """'X?' -> lowest free X<n>; components ordered by (fields['Instance'], insertion index)."""
        taken: dict[str, set[int]] = {}
        for c in self.components.values():
            if not _is_placeholder(c.ref):
                m = re.match(r"^(.*?)(\d+)$", c.ref)
                if m:
                    taken.setdefault(m.group(1), set()).add(int(m.group(2)))
        order = sorted(((c.fields.get("Instance", ""), i, key) for i, (key, c) in enumerate(self.components.items())
                        if _is_placeholder(c.ref)))
        rename: dict[str, str] = {}
        for _inst, _i, key in order:
            prefix = self.components[key].ref[:-1]
            used = taken.setdefault(prefix, set())
            n = 1
            while n in used:
                n += 1
            used.add(n)
            rename[key] = f"{prefix}{n}"
        if not rename:
            return
        comps: dict[str, Component] = {}
        for key, c in self.components.items():
            if key in rename:
                c.ref = rename[key]
                comps[c.ref] = c
            else:
                comps[key] = c
        self.components = comps
        for n in self.nets.values():
            n.pins = {PinRef(rename.get(p.ref, p.ref), p.pad) for p in n.pins}

    def pins_of(self, ref: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for n in self.nets.values():
            for p in n.pins:
                if p.ref == ref:
                    out[p.pad] = n.name
        return out

    def validate(self) -> list[str]:
        problems: list[str] = []
        seen: dict[PinRef, str] = {}
        for n in self.sorted_nets():
            if n.netclass not in NETCLASSES:
                problems.append(f"unknown netclass {n.netclass!r} on net {n.name!r}")
            for p in sorted(n.pins):
                if p.ref not in self.components:
                    problems.append(f"dangling ref {p.ref!r} on net {n.name!r}")
                if p in seen:
                    problems.append(f"pin {p.ref}.{p.pad} on two nets: {seen[p]!r}, {n.name!r}")
                else:
                    seen[p] = n.name
        for pn, nn in self.diff_pairs:
            for name in (pn, nn):
                if name not in self.nets:
                    problems.append(f"diff-pair net missing: {name!r}")
        return problems

    def sorted_nets(self) -> list[Net]:
        return [self.nets[k] for k in sorted(self.nets)]
