"""Error types. Every error carries a plain-English message and, where possible, a fix-it hint.

The single-tool API (engcalc.core.api.handle) never raises: it converts these into
{"ok": false, "error": {"type", "message", "fix", "field"}} so a weak LLM can read and retry.
"""
from __future__ import annotations

from typing import Any


class EngCalcError(Exception):
    """Base class. `message` says what is wrong, `fix` says what to do about it."""

    def __init__(self, message: str, *, fix: str | None = None, field: str | None = None,
                 details: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.fix = fix
        self.field = field
        self.details = dict(details or {})

    def __str__(self) -> str:
        return self.message + (f" Fix: {self.fix}" if self.fix else "")

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": type(self).__name__, "message": self.message}
        if self.fix:
            d["fix"] = self.fix
        if self.field:
            d["field"] = self.field
        if self.details:
            d["details"] = self.details
        return d


class UnitError(EngCalcError):
    """A unit string could not be parsed, or a value could not be read as '<number> <unit>'."""


class DimensionError(UnitError):
    """Two quantities (or a quantity and an expected unit) have incompatible dimensions."""


class InputError(EngCalcError):
    """A calculator input is missing, unknown, of the wrong type, or violates a constraint."""


class RangeError(InputError):
    """A value is outside the range where the formula / table / standard is valid."""


class TableError(EngCalcError):
    """A lookup table is malformed, or a lookup asked for a key/value the table does not contain."""


class NotFoundError(EngCalcError):
    """Unknown calculator id, table id, constant or action."""


class CalculationError(EngCalcError):
    """The formula failed numerically (division by zero, overflow, non-finite result)."""


class RegistrationError(EngCalcError):
    """A calculator or table definition breaks the library contract (a builder bug, raised at import/load time)."""


ERROR_TYPES: dict[str, type[EngCalcError]] = {
    cls.__name__: cls
    for cls in (EngCalcError, UnitError, DimensionError, InputError, RangeError, TableError,
                NotFoundError, CalculationError, RegistrationError)
}
