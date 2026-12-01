"""Benchwright's design pipeline: one request in, a build package out, through the one design path
(design/general/). Every project takes the same stages; they differ only in the requirements the calculators and rules
produce from the request."""
from __future__ import annotations

from pathlib import Path
from typing import Callable


def run(text: str, out: Path, llm=None, sink: Callable[[dict], None] | None = None, lookup: bool = False, **_ignored):
    """Design whatever the request describes. Returns (design, ledger, details)."""
    from .general.pipeline import run as general_run
    return general_run(text, out, llm=llm, sink=sink, lookup=lookup)
