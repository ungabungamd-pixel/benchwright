"""C1 mutation suite (CAD_RULES §15, HARNESS_DESIGN §6.1 P1 gate): hand-written known-good references E1-E7 must
be clean on the PRODUCTION rule library (0 false positives), and every mutation must be caught by the rule it names
(100 % recall). Exact negative controls also check the measured number (46.73 mm3 = pi (3^2 - 1.25^2) 2)."""
from __future__ import annotations

import pytest

from cadforge.checks.refs import harness as H
from cadforge.checks.refs.refs import mutations, references

REFS = references()
MUTS = mutations()


@pytest.fixture(scope="module")
def rules():
    return H.production_rules()


@pytest.mark.slow
@pytest.mark.parametrize("name", sorted(REFS))
def test_reference_is_clean(name, rules):
    r = H.run(REFS[name](), rules)
    assert r.clean, f"{name} false positives:\n" + "\n".join(r.problems())
    # a declared CHECK-FAIL is reported and makes the report not clean: it is a known blocker, never a pass
    for rid in REFS[name]().expected_check_fail:
        assert any(rid in c for c in r.blocked()), f"{name}: declared CHECK-FAIL {rid} did not occur"
        assert not all(rep.is_clean for rep in r.reports)


@pytest.mark.slow
@pytest.mark.parametrize("m", MUTS, ids=[m.id for m in MUTS])
def test_mutation_is_caught(m, rules):
    r = H.run(m.build(), rules)
    ok, why = H.caught(m, r)
    assert ok, f"{m.id} ({m.what}) missed: {why}"


def test_suite_covers_the_cad_rules_mutation_list():
    """The CAD_RULES §15 C1 list (and the task's five classes) each have at least one mutation."""
    named = {rule for m in MUTS for rule in m.expect}
    for rule in ("ASM-INT-01", "ASM-CONTACT-01", "ASM-COAX-01", "FAST-CLR-01", "FDM-WALL-01", "FDM-OVH-01",
                 "PART-PORT-01", "PART-SPEC-02", "FDM-INS-01", "FAST-LEN-01", "ASM-MOTION-01", "ASM-KEEPOUT-01",
                 "ASM-ENV-01", "FIT-FDM-01", "FDM-BRG-01", "ASM-PCB-01", "FAST-ENG-01", "FAST-BLIND-01",
                 "ASM-FAST-01", "FIT-ISO286-01"):
        assert rule in named, rule
    assert len(MUTS) >= 40 and set(REFS) == {f"E{i}" for i in range(1, 8)}


def test_exact_negative_controls_are_in_the_suite():
    vals = {m.id: m.value for m in MUTS if m.value}
    assert vals["E1-M03"][2] == pytest.approx(46.73, abs=0.005)     # CAD_RULES §15 negative control 1
    assert vals["E1-M02"][2] == pytest.approx(38.39, abs=0.005)     # the same standoff over its 3.4 hole
