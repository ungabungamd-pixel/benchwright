"""Fixtures for the checks tests (build step P1, CAD_RULES §15). Everything runs on the PRODUCTION rule library,
profile and tables (cadforge.rules / cadforge.profiles / cadforge.tables), never on test-local copies."""
from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def prod_rules():
    from cadforge import rules
    return rules.load_rules()


@pytest.fixture(scope="session")
def prod_profile():
    from cadforge import profiles
    return profiles.load_profile()


@pytest.fixture
def part_ctx(prod_profile):
    """part_ctx(shape, env=((x0,y0,z0),(x1,y1,z1)), **contract fields) -> PartContext on the production profile."""
    from forge_interfaces.cad import Contract
    from cadforge.checks import PartContext
    from cadforge.checks import geom as G

    def make(shape, env=None, ports=None, **kw):
        if env is None:
            lo, hi = G.bbox(shape)
            env = (tuple(lo), tuple(hi))
        c = Contract.model_validate({"part": kw.pop("part", "p"), "envelope": {"min": list(env[0]), "max": list(env[1])},
                                     "ports": ports or {}, **kw})
        return PartContext(shape=G.as_cq(shape), contract=c, params=kw.pop("params", {}), profile=prod_profile)
    return make


@pytest.fixture
def run_rules(prod_rules):
    """run_rules(ctx, *ids) -> CheckReport with only those production rows (plus the cross-read rows)."""
    from cadforge.checks import run_part_checks

    def run(ctx, *ids):
        return run_part_checks(ctx, prod_rules, only=set(ids))
    return run
