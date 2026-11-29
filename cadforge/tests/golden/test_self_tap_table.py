"""C0: CAD_RULES §12.2 self_tap.yaml (sources `ejot_pt`, `trf`, conf V)."""
from __future__ import annotations

import pytest

from cadforge import rules as R
from cadforge import tables as T
from forge_interfaces.findings import Conf

PINS = {
    "pilot_factor": 0.8,                    # pilot = 0.8 d (EJOT DELTA PT)
    "pilot_factor_high_strength": 0.88,     # option 0.88 d for high-strength plastics
    "boss_od_factor": 2.0,                  # boss_od_min = 2.0 d (EJOT)
    "boss_od_factor_trf_pilot": [2.5, 3.0], # TR Fastenings: 2.5-3 x pilot
    "engagement_factor": 2.0,               # engagement_min = 2 d
}


@pytest.fixture(scope="module")
def st():
    return T.load_tables()["self_tap"]


@pytest.mark.parametrize("key,value", PINS.items())
def test_pinned(st, key, value):
    assert st[key] == value


def test_every_value_is_pinned(st, leaves):
    assert leaves({k: v for k, v in st.items() if k not in ("meta",)}) == leaves(PINS)


def test_provenance(st):
    assert st["src"] == ["ejot_pt", "trf"] and Conf(st["conf"]) is Conf.V


@pytest.mark.parametrize("d,pilot,pilot_hs,boss,eng", [(3, 2.4, 2.64, 6.0, 6.0), (2.5, 2.0, 2.2, 5.0, 5.0),
                                                       (4, 3.2, 3.52, 8.0, 8.0)])
def test_derived_sizes(d, pilot, pilot_hs, boss, eng):
    s = T.self_tap(d)
    assert (s["pilot"], s["pilot_high_strength"], s["boss_od_min"], s["engagement_min"]) == (pilot, pilot_hs, boss, eng)


def test_fast_selftap_rule_reads_the_table(rules):
    th = R.thresholds(rules["FAST-SELFTAP-01"])
    assert (th["pilot_factor"], th["pilot_factor_high_strength"], th["boss_od_factor"], th["engagement_factor"]) == \
        (0.8, 0.88, 2.0, 2.0)
