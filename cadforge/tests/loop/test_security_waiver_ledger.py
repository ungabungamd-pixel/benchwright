"""SECURITY_FIXES 1b (waiver TOCTOU inside a stage). forge's sync_waivers drops unapproved node.yaml waivers only
between stages, while S4/S5 re-read node.yaml for every integrator round, and model-driven code (an S2 interface
model, LLM-generated part code during a rebuild) can write node.yaml in the middle of a stage. The fix is at the point
of use: cadforge applies a node.yaml waiver only if forge's owner-approved cad_waive ledger (params['waivers']) holds
the same (rule_id, target, node). It is applied in every assemble() round, in freeze, in export and in the change-order
validator. Ignored waivers are reported in AssemblyReport.meta['waivers_ignored']. With no ledger (the owner runs
cadforge himself) node.yaml waivers are the owner's own and still apply.

Fixture: the E1 stack with 6 mm screws, the real core assembly engine and production tables. FAST-ENG-01 (waivable)
fails on each of the 4 stacks and nothing else fails. The owner's cad_waive covers stack 0 (target `so0`). A waiver
on `plate` would cover all 4 stacks and make the node clean."""
from __future__ import annotations

import json

import pytest

from forge_interfaces.approval import ignored_waiver_notes, split_waivers, waiver_is_approved
from forge_interfaces.cad import ChangeOrder, NodeStatus, PartStatus, Waiver
from forge_interfaces.findings import Severity
from forge_interfaces.layout import ProjectLayout

from cadforge.assemble import _profile_for, assemble
from cadforge.assembly import refs
from cadforge.assembly.sizes import default_sizes
from cadforge.loop import pipeline
from cadforge.loop import project as prj
from cadforge.loop.engines import CoreAssemblyEngine, effective_spec
from cadforge.loop.integrator import run_integrator
from cadforge.loop.llm import ScriptedLLM, tool_reply
from cadforge.loop.testing import accept

NODE = "e1len"
STACKS = ["ft0|plate|so0", "ft1|plate|so1", "ft2|plate|so2", "ft3|plate|so3"]


def ledger(*entries: tuple[str, str, list[str]]) -> list[dict]:
    """params['waivers'] as forge sends it (forge.security.approved_waivers of the cad_waive records)."""
    return [{"rule_id": r, "target": t, "reason": "owner checked it", "job_id": "job1", "nodes": n}
            for r, t, n in entries]


APPROVED = ledger(("FAST-ENG-01", "so0", [NODE]))


def add_waiver(layout: ProjectLayout, target: str, reason: str) -> None:
    spec = prj.load_node(layout, NODE)
    prj.save_node(layout, NODE, spec.model_copy(update={"waivers": [
        *spec.waivers, Waiver(rule_id="FAST-ENG-01", target=target, reason=reason)]}))


@pytest.fixture
def short_screws(tmp_path) -> ProjectLayout:
    """E1 with 6 mm screws (FAST-ENG-01 on every stack) and the owner's cad_waive waiver on stack 0 in node.yaml."""
    lay = refs.write_e1(tmp_path, default_sizes(), _profile_for("default"), name=NODE, screw_length=6)
    add_waiver(lay, "so0", "owner checked stack 0")
    return lay


def blocking(rep) -> list[str]:
    return sorted(f.target_key for f in rep.findings if f.rule == "FAST-ENG-01" and f.blocking)


def waived(rep) -> list[str]:
    return sorted(f.target_key for f in rep.findings if f.rule == "FAST-ENG-01" and f.waived)


# ------------------------------------------------------------------------------------------------- plain functions
def test_split_waivers_is_plain_and_matches_rule_target_and_node_exactly():
    ws = [Waiver(rule_id="FAST-ENG-01", target="so0", reason="r"), Waiver(rule_id="FAST-ENG-01", target="plate",
                                                                          reason="r")]
    applied, ignored = split_waivers(NODE, ws, APPROVED)
    assert [w.target for w in applied] == ["so0"] and [w.target for w in ignored] == ["plate"]
    assert split_waivers(NODE, ws, None) == (ws, [])                  # no ledger: the owner's own cadforge run
    assert split_waivers(NODE, ws, []) == ([], ws)                    # forge's empty ledger approves nothing
    assert split_waivers("other", ws, APPROVED) == ([], ws)           # approved for NODE only
    assert split_waivers(NODE, ws, ledger(("FAST-LEN-01", "so0", [NODE]))) == ([], ws)       # other rule
    assert split_waivers(NODE, ws, ledger(("FAST-ENG-01", "so0|plate", [NODE]))) == ([], ws)  # other target
    for nodes in ([], None, NODE):                                    # an entry must LIST the node
        assert not waiver_is_approved(NODE, "FAST-ENG-01", "so0", [{**APPROVED[0], "nodes": nodes}])
    assert waiver_is_approved(NODE, "FAST-ENG-01", "so0", APPROVED)
    assert ignored_waiver_notes(NODE, ignored) == [
        f"unapproved waiver ignored: FAST-ENG-01 on plate (node {NODE}; not in the owner-approved cad_waive ledger)"]
    # forge's sync (forge.security.keep_waiver) uses the same exact match
    security = pytest.importorskip("forge.security")   # forge (the owner's orchestrator) is not shipped here
    for node, rule, target, entries in ((NODE, "FAST-ENG-01", "so0", APPROVED), ("other", "FAST-ENG-01", "so0",
                                        APPROVED), (NODE, "FAST-ENG-01", "so0", [{**APPROVED[0], "nodes": []}])):
        assert security.keep_waiver(node, rule, target, entries) == waiver_is_approved(node, rule, target, entries)


def test_pipeline_hands_the_ledger_to_the_assembly_engine(tmp_path):
    lay = ProjectLayout(tmp_path / "p")
    ctx = pipeline.make_ctx(lay, None, {"waivers": APPROVED, "engine": "core"})
    assert ctx.cfg.approved_waivers == APPROVED and ctx.asm_engine.approved_waivers == APPROVED
    cfg = pipeline.PipelineConfig.from_params({"waivers": APPROVED})          # forge passes it as _config too
    assert pipeline.make_ctx(lay, None, {"_config": cfg, "engine": "core"}).asm_engine.approved_waivers == APPROVED
    assert pipeline.make_ctx(lay, None, {"_config": pipeline.PipelineConfig(), "waivers": []}
                             ).asm_engine.approved_waivers == []
    assert pipeline.make_ctx(lay, None, {"waivers": "junk"}).asm_engine.approved_waivers == []
    assert pipeline.make_ctx(lay, None, {"engine": "core"}).asm_engine.approved_waivers is None   # standalone


# ------------------------------------------------------------------------------------------------- the engine
def test_the_engine_applies_only_ledger_waivers_and_reports_the_rest(short_screws):
    add_waiver(short_screws, "plate", "model: screws are fine")        # not approved: would waive every stack
    rep = assemble(short_screws, NODE, approved_waivers=APPROVED)
    assert waived(rep) == STACKS[:1] and blocking(rep) == STACKS[1:] and not rep.is_clean
    assert rep.meta["waivers_ignored"] == ignored_waiver_notes(NODE, [Waiver(rule_id="FAST-ENG-01", target="plate",
                                                                             reason="x")])
    saved = json.loads((short_screws.node_out(NODE) / "checks.json").read_text(encoding="utf-8"))
    assert sorted(f["targets"][-1] for f in saved["findings"] if f.get("waived")) == ["so0"]
    rep = assemble(short_screws, NODE, approved_waivers=ledger(("FAST-ENG-01", "so0", ["another_node"])))
    assert waived(rep) == [] and blocking(rep) == STACKS and len(rep.meta["waivers_ignored"]) == 2
    rep = assemble(short_screws, NODE, approved_waivers=[])
    assert waived(rep) == [] and blocking(rep) == STACKS
    rep = assemble(short_screws, NODE)                                # owner's own run: node.yaml is his
    assert waived(rep) == STACKS and rep.is_clean and "waivers_ignored" not in rep.meta


def test_a_waiver_written_into_node_yaml_mid_stage_has_no_effect_in_that_stage(short_screws):
    """The finding's required test, on the real S5 integrator and core engine. forge's stage params carry the ledger
    (the owner's so0 waiver). In round 1 the integrator rebuilds `plate`, and the LLM-generated part code writes a
    FAST-ENG-01 waiver on `plate` into node.yaml. That waiver would cover every stack. Before the fix, round 2 applied
    it, the node came out clean and was frozen in the same stage. Now it is ignored in every later round and in
    finish(clean)'s re-verification. The approved so0 waiver still applies throughout."""
    lay = short_screws
    for p in prj.load_node(lay, NODE).parts:
        accept(lay, p)
    ctx = pipeline.make_ctx(lay, None, {"waivers": APPROVED, "engine": "core"})    # forge's stage_params shape
    engine = ctx.asm_engine
    engine.auto_fix = lambda *a, **k: []          # keep the run on the waiver question (no screw-length auto-fix)
    rebuilt = []

    def rebuild(part, instruction):               # the builder re-runs LLM-generated part code, which can write files
        rebuilt.append(part)
        add_waiver(lay, "plate", "owner waived the screw engagement")
        accept(lay, part)
        return PartStatus.accepted

    llm = ScriptedLLM([
        tool_reply("apply_change_orders", {"orders": [{"op": "rebuild_part", "target": "plate", "value": "rebuild",
                                                       "reason": "engagement", "rule_id": "FAST-ENG-01"}]}),
        tool_reply("finish", {"status": "clean", "summary": "the owner waived it"}),
        tool_reply("finish", {"status": "needs_owner", "summary": "screws too short", "options": ["A) M3x8"]})])
    out = run_integrator(lay, NODE, llm, "m", max_rounds=2, engine=engine, rebuild=rebuild)

    assert rebuilt == ["plate"]
    assert [w.target for w in prj.load_node(lay, NODE).waivers] == ["so0", "plate"]   # written mid-stage
    assert out.status is NodeStatus.needs_owner, (out.status, out.summary)
    assert not (lay.node_out(NODE) / "freeze.json").exists()
    assert waived(out.report) == STACKS[:1] and blocking(out.report) == STACKS[1:]
    assert any("unapproved waiver ignored: FAST-ENG-01 on plate" in n for n in out.report.meta["waivers_ignored"])
    log = [json.loads(x) for x in (lay.node_out(NODE) / "integrator_log.jsonl").read_text().splitlines()]
    rounds = [e for e in log if e["ev"] == "assemble"]
    assert [r["round"] for r in rounds] == [1, 2] and not any(r["clean"] for r in rounds)
    recheck = [e for e in log if e["ev"] == "finish_clean_reverify"]
    assert recheck and not recheck[0]["clean"]
    assert any("finish(clean) rejected" in m["content"] for r in llm.requests for m in r["messages"]
               if m.get("role") == "tool")


def test_freeze_export_and_the_change_validator_apply_only_ledger_waivers(short_screws):
    from cadforge.export import export_node, freeze_node
    add_waiver(short_screws, "plate", "model: screws are fine")
    with pytest.raises(RuntimeError, match="not clean"):
        freeze_node(short_screws, NODE, approved_waivers=APPROVED)
    assert freeze_node(short_screws, NODE)["interface"].is_file()            # owner's own run: his waivers
    eng = CoreAssemblyEngine(approved_waivers=APPROVED)
    res = eng.export(short_screws, NODE, ["bom"])
    assert res["status"] == "not-clean", res
    checks = json.loads((short_screws.out_dir / "export_checks.json").read_text(encoding="utf-8"))
    assert checks["meta"]["assembly_clean"] is False
    assert CoreAssemblyEngine().export(short_screws, NODE, ["bom"])["status"] == "clean"
    # policy 1 (waived items are never edited) counts only waivers that take effect
    spec = effective_spec(prj.load_node(short_screws, NODE), NODE, APPROVED)
    assert [w.target for w in spec.waivers] == ["so0"]
    order = ChangeOrder.model_validate({"op": "rebuild_part", "target": "plate", "value": "thicker",
                                        "reason": "engagement", "rule_id": "FAST-ENG-01"})
    assert eng.validate_orders(short_screws, NODE, [order], {"FAST-ENG-01"}).ok
    assert not CoreAssemblyEngine().validate_orders(short_screws, NODE, [order], {"FAST-ENG-01"}).ok
    so0 = order.model_copy(update={"target": "so0"})
    assert not eng.validate_orders(short_screws, NODE, [so0], {"FAST-ENG-01"}).ok      # the approved one holds
    assert [f.rule for f in assemble(short_screws, NODE, approved_waivers=APPROVED).findings
            if f.severity is Severity.ERROR and not f.waived] == ["FAST-ENG-01"] * 3
