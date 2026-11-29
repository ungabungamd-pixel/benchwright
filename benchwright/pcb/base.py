"""Block port type, ported from carrier-forge (cforge/blocks/base.py)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .ir import Netlist


@dataclass(frozen=True)
class Port:
    name: str            # global-style signal name for SoM-facing ports, rail name for rails, or a free name
    kind: str            # "power" | "gnd" | "signal" | "diff_p" | "diff_n"
    netclass: str = "Default"
    current_a: float | None = None   # M12 (G4): declared current on a power port; None = unknown (budget default)


class Block(Protocol):
    name: str                                   # registry id
    ports: tuple[Port, ...]
    requires: tuple[str, ...]                   # ids of support blocks auto-included with this block

    def build(self, inst: str, params: dict, bind: dict[str, str]) -> Netlist: ...


REGISTRY: dict[str, Block] = {}
