"""Shared pytest fixtures for every package's tests. Owned by the skeleton: add new shared fixtures here only
additively. A fixture that skips does so with an explicit reason - a skip is never reported as a pass."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest

from forge_interfaces import env


@pytest.fixture
def forge_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An isolated FORGE_HOME (jobs.db, projects/, outbox/) under tmp_path."""
    home = tmp_path / "forge_home"
    home.mkdir()
    monkeypatch.setenv("FORGE_HOME", str(home))
    return home


@pytest.fixture(scope="session")
def ollama_base() -> str:
    """OLLAMA_BASE if Ollama answers GET /api/tags within 3 s, else skip."""
    base = env.ollama_base()
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=3) as r:
            json.loads(r.read())
    except Exception as e:  # noqa: BLE001 - any failure means "not available"
        pytest.skip(f"Ollama not reachable at {base}: {type(e).__name__}")
    return base


@pytest.fixture(scope="session")
def freecadcmd_path() -> str:
    p = env.freecadcmd()
    if not p or not Path(p).exists():
        pytest.skip("freecadcmd not found (set FREECADCMD)")
    return p


@pytest.fixture(scope="session")
def carrier_forge_dir() -> Path:
    d = env.carrier_forge()
    if not (d / "cforge").is_dir():
        pytest.skip(f"carrier-forge not found at {d} (set CARRIER_FORGE)")
    return d
