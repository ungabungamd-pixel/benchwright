"""Geometry primitives shared by every component. Pure data: no CadQuery/OCP import, so this module is safe to
load anywhere (forge daemon, MCP servers, validators).

Conventions (HARNESS_DESIGN §3.3.3-§3.3.4, CAD_RULES §0):
- units: millimetres and degrees;
- a port frame is (origin, z, x): z = outward face normal or axis, x perpendicular to z, y = z cross x;
- Mat4 is a 4x4 homogeneous transform, ROW-MAJOR nested lists: [[r00,r01,r02,tx],[...],[...],[0,0,0,1]];
- placement of b from a mate: T_b = T_a * P_a * Tz(offset) * Rx(180 deg) * Rz(alpha) * P_b^-1 (closed form, BFS from
  the ground part; implemented in cadforge.place).
"""
from __future__ import annotations

import math
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]
BBox = tuple[Vec3, Vec3]          # (min corner, max corner)
Mat4 = Annotated[list[list[float]], Field(min_length=4, max_length=4)]

_TOL = 1e-6


def _norm(v: Vec3) -> float:
    return math.sqrt(sum(c * c for c in v))


def _dot(a: Vec3, b: Vec3) -> float:
    return sum(x * y for x, y in zip(a, b))


class Envelope(BaseModel):
    """Axis-aligned box {min, max}. A part envelope is in the part's LOCAL frame (origin at the natural datum,
    bottom centre for printed parts); a budget envelope is in the PARENT node frame (ASM-ENV-01)."""
    model_config = ConfigDict(extra="forbid")

    min: Vec3
    max: Vec3

    @model_validator(mode="after")
    def _ordered(self) -> "Envelope":
        if any(lo >= hi for lo, hi in zip(self.min, self.max)):
            raise ValueError(f"envelope min {self.min} must be < max {self.max} on every axis")
        return self

    @property
    def size(self) -> Vec3:
        return tuple(hi - lo for lo, hi in zip(self.min, self.max))  # type: ignore[return-value]

    def contains(self, other: "Envelope", tol: float = 0.05) -> bool:
        """True if `other` lies inside this envelope within `tol` (PART-SPEC-01 / ASM-ENV-01 use 0.05)."""
        return (all(o >= s - tol for o, s in zip(other.min, self.min))
                and all(o <= s + tol for o, s in zip(other.max, self.max)))

    def overlaps(self, other: "Envelope") -> bool:
        """Strict interior overlap (touching faces do not count)."""
        return all(a_lo < b_hi and b_lo < a_hi
                   for a_lo, a_hi, b_lo, b_hi in zip(self.min, self.max, other.min, other.max))


class Frame(BaseModel):
    """A right-handed frame: origin, z (unit), x (unit, perpendicular to z)."""
    model_config = ConfigDict(extra="forbid")

    origin: Vec3
    z: Vec3
    x: Vec3

    @model_validator(mode="after")
    def _orthonormal(self) -> "Frame":
        for name in ("z", "x"):
            n = _norm(getattr(self, name))
            if abs(n - 1.0) > _TOL:
                raise ValueError(f"frame {name} must be a unit vector (|{name}| = {n:.6g})")
        if abs(_dot(self.z, self.x)) > _TOL:
            raise ValueError("frame x must be perpendicular to z")
        return self
