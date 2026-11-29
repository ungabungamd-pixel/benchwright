"""Calibration coupon (CAD_RULES §2): pegs/holes at per-side gaps 0..0.50, M2-M5 clearance/tap/insert holes,
overhangs 40-60 deg, bridges 5-20 mm, as one 3MF. The owner's reply becomes profiles/printers/<printer>-<filament>.yaml."""
from __future__ import annotations

from pathlib import Path


def make_coupon(filament: str, out: Path) -> Path:
    raise NotImplementedError("P1")
