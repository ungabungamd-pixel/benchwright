"""Fixtures for the rules/tables library tests (loader, evaluator, lookup_standard, drift guards vs CAD_RULES.md)."""
from __future__ import annotations

import pytest

from cadforge import rules as R


@pytest.fixture(scope="session")
def rules():
    return R.load_rules()
