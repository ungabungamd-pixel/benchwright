"""engcalc core: units, calculators, tables, registry, single-tool API. Standard library only.

Domain builders import everything they need from here:

    from engcalc.core import (calculator, Input, Output, Golden, Constraint, cite, get_table,
                              RangeError, InputError, constants)
"""
from __future__ import annotations

from . import constants
from .api import ACTIONS, handle, handle_json, tool_schema
from .calculator import (GOLDEN_KINDS, Calculator, Constraint, Golden, GoldenOutcome, Input, Output,
                         calculator)
from .citations import CONFIDENCE_LEVELS, CONFIDENCE_MEANING, Citation, cite
from .dims import Dim
from .errors import (CalculationError, DimensionError, EngCalcError, InputError, NotFoundError, RangeError,
                     RegistrationError, TableError, UnitError)
from .registry import Registry, default_registry, reset_default_registry
from .tables import Table, get_table, load_table_file
from .testing import Report, check_registry
from .units import (Quantity, Unit, convert, convert_to, fmt_number, fmt_quantity, from_si, parse_unit,
                    parse_value, to_si, unit_citations)

__all__ = [
    "constants", "ACTIONS", "handle", "handle_json", "tool_schema",
    "GOLDEN_KINDS", "Calculator", "Constraint", "Golden", "GoldenOutcome", "Input", "Output", "calculator",
    "CONFIDENCE_LEVELS", "CONFIDENCE_MEANING", "Citation", "cite", "Dim",
    "CalculationError", "DimensionError", "EngCalcError", "InputError", "NotFoundError", "RangeError",
    "RegistrationError", "TableError", "UnitError",
    "Registry", "default_registry", "reset_default_registry", "Table", "get_table", "load_table_file",
    "Report", "check_registry",
    "Quantity", "Unit", "convert", "convert_to", "fmt_number", "fmt_quantity", "from_si", "parse_unit",
    "parse_value", "to_si", "unit_citations",
]
