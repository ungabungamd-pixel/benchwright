"""Run context: which registry a calculator run uses, and which table rows it read (for provenance)."""
from __future__ import annotations

import contextvars
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator


@dataclass
class RunContext:
    registry: Any
    tables_used: list[dict[str, Any]] = field(default_factory=list)


_CURRENT: contextvars.ContextVar[RunContext | None] = contextvars.ContextVar("engcalc_run", default=None)


@contextmanager
def run_context(registry: Any) -> Iterator[RunContext]:
    ctx = RunContext(registry)
    token = _CURRENT.set(ctx)
    try:
        yield ctx
    finally:
        _CURRENT.reset(token)


def current_registry() -> Any:
    """The registry of the running calculator, else the process-wide default registry."""
    ctx = _CURRENT.get()
    if ctx is not None and ctx.registry is not None:
        return ctx.registry
    from .registry import default_registry
    return default_registry()


def record_table_use(entry: dict[str, Any]) -> None:
    ctx = _CURRENT.get()
    if ctx is not None:
        ctx.tables_used.append(entry)
