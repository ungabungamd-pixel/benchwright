"""C0 golden tests (CAD_RULES §15, HARNESS_DESIGN §6.1 P0, target 100 %): every table value, profile value and rule
threshold is typed here a second time, by hand, with its source, and compared with the YAML the checks read.
These tests never read CAD_RULES.md (the drift guards in ../rules/ do), so they also run on the box without it."""
from __future__ import annotations

from typing import Any, Iterator

import pytest

from cadforge import rules as R


@pytest.fixture(scope="session")
def rules():
    return R.load_rules()


def numeric_leaves(obj: Any, prefix: str = "") -> Iterator[tuple[str, float]]:
    """(dotted path, number) for every int/float leaf; bools, strings and None are not numbers."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from numeric_leaves(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from numeric_leaves(v, f"{prefix}.{i}")
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        yield prefix, obj


@pytest.fixture(scope="session")
def leaves():
    """numeric_leaves as a fixture (test modules cannot import conftest under --import-mode=importlib)."""
    return lambda obj: dict(numeric_leaves(obj))
