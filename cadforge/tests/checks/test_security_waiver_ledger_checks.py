"""SECURITY_FIXES 1b at the check runner: run_asm_checks / _apply_waivers apply a node.yaml waiver only if forge's
cad_waive ledger (approved_waivers) holds the same (rule_id, target, node), and report the others in
meta['waivers_ignored']. With no ledger (approved_waivers=None: the owner's own cadforge run) node.yaml waivers apply
as before. The engine side is in cadforge/tests/loop/test_security_waiver_ledger.py."""
from __future__ import annotations

from forge_interfaces.cad import Waiver
from forge_interfaces.findings import Finding

from cadforge.checks import _apply_waivers, run_asm_checks
from cadforge.checks.refs import refs as R


def test_the_check_runner_applies_only_ledger_waivers(prod_rules):
    ref = R.e1(place_kw={"so0": R.T_(z=-0.5)})
    ref.node.waivers.append(Waiver(rule_id="ASM-CONTACT-01", target="*", reason="model wrote this"))
    only = {"ASM-CONTACT-01"}

    def contact(rep):
        return [f for f in rep.findings if f.rule == "ASM-CONTACT-01"]

    rep = run_asm_checks(ref.asm_ctx(), prod_rules, only=only, approved_waivers=[])        # forge, empty ledger
    assert contact(rep) and not any(f.waived for f in contact(rep)) and not rep.is_clean
    assert rep.meta["waivers_ignored"] == [f"unapproved waiver ignored: ASM-CONTACT-01 on * (node {ref.name}; not "
                                           "in the owner-approved cad_waive ledger)"]
    approved = [{"rule_id": "ASM-CONTACT-01", "target": "*", "reason": "ok", "job_id": "j", "nodes": [ref.name]}]
    rep = run_asm_checks(ref.asm_ctx(), prod_rules, only=only, approved_waivers=approved)
    assert contact(rep) and all(f.waived for f in contact(rep)) and "waivers_ignored" not in rep.meta
    rep = run_asm_checks(ref.asm_ctx(), prod_rules, only=only, approved_waivers=approved, node_name="other")
    assert not any(f.waived for f in contact(rep))                                          # approved elsewhere
    rep = run_asm_checks(ref.asm_ctx(), prod_rules, only=only)                              # owner's own run
    assert all(f.waived for f in contact(rep))


def test_apply_waivers_keeps_its_standalone_call_and_filters_with_a_ledger():
    f = Finding(rule="ASM-CLR-01", severity="ERROR", src=["harness"], conf="V", msg="gap 0.1 mm",
                targets=["base", "top_plate"])
    ref = R.e1()
    node = ref.node.model_copy(update={"waivers": [Waiver(rule_id="ASM-CLR-01", target="base|top_plate",
                                                          reason="r")]})
    assert _apply_waivers([f], node)[0].waived                                              # no ledger
    assert not _apply_waivers([f], node, [], "stack")[0].waived
    ok = [{"rule_id": "ASM-CLR-01", "target": "base|top_plate", "nodes": ["stack"]}]
    assert _apply_waivers([f], node, ok, "stack")[0].waived
    assert not _apply_waivers([f], node, ok, "other")[0].waived
