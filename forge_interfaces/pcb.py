"""PCB -> CAD fixed reference: iface.json written by pcb_agent `pcb_export_step` next to board.step, uploaded to
forge as `pcb:<name>`, consumed by cadforge as a fixed_ref (HARNESS_DESIGN §3.4, CAD_RULES §12.6).

Board frame (harness convention, conf D; both pcb_agent and cadforge must use it):
- origin = centre of the board outline bbox, on the board's BOTTOM face;
- +Z = component side (top), +X = the KiCad +X direction, mm;
- port `bottom` (type face, z = [0,0,-1]) is always present, so a node can `seat` the board (mate b: pcb.bottom).
Derived ports (CAD_RULES §12.6): mounting holes H1-H4 (MountingHole_3.2mm_M3) -> `hole_clear` M3 ports;
connectors -> `keepout` ports extruded `keepout_extrude_mm` (15) outward through the wall.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from forge_interfaces.cad import Port, PortType
from forge_interfaces.geometry import BBox, Vec3

_Strict = ConfigDict(extra="forbid")


class PcbMountingHole(BaseModel):
    model_config = _Strict
    id: str = Field(pattern=r"^[A-Za-z0-9_]{1,20}$")       # H1..H4
    center: Vec3
    d: float = Field(gt=0)                                  # drilled diameter, e.g. 3.2
    footprint: str = ""                                     # e.g. MountingHole_3.2mm_M3


class PcbConnector(BaseModel):
    model_config = _Strict
    ref: str = Field(pattern=r"^[A-Za-z0-9_]{1,20}$")       # J1, USB1
    kind: str = Field(description="usb_c, ethernet, hdmi, header, ... (free text from carrier-forge)")
    center: Vec3                                            # body centre, board frame
    size: Vec3                                              # body bbox size
    facing: Vec3                                            # outward unit vector of the mating opening
    keepout_extrude_mm: float = 15.0


class PcbIface(BaseModel):
    model_config = _Strict
    name: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    ref: str = Field(pattern=r"^pcb:[a-z0-9_-]{1,40}$")
    units: str = "mm"
    outline_bbox_mm: BBox
    thickness_mm: float = Field(gt=0)
    mounting_holes: list[PcbMountingHole] = Field(default_factory=list)
    connectors: list[PcbConnector] = Field(default_factory=list)
    ports: dict[str, Port]
    step: str = "board.step"                                # path relative to iface.json
    step_sha256: str | None = None
    spec_sha256: str | None = None                          # carrier-forge spec + flags hash (dedupe key)
    source: dict[str, Any] = Field(default_factory=dict)    # carrier-forge commit, KiCad version, ...

    @model_validator(mode="after")
    def _bottom_port(self) -> "PcbIface":
        if self.ref != f"pcb:{self.name}":
            raise ValueError("ref must be 'pcb:<name>'")
        b = self.ports.get("bottom")
        if b is None or b.type is not PortType.face:
            raise ValueError("iface.json must define a 'bottom' face port")
        return self
