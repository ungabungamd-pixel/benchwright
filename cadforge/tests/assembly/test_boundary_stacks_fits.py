"""Regression tests for the 2026-11-26 assembly review (C1-style: every known-good reference is fully clean, every
mutation triggers its named rule):

- sub-assembly boundary: a PCB inside a FROZEN child is judged exactly like the flat node (A2/A3/A10/A14), and a
  mate to a child port declares only the leaf that carries that port;
- fastener stacks: heat-set insert, through bolt + far-face nut, nut traps on both faces, an intermediate clamped
  part (A2/A3/A4/A6/A7);
- A3 for PCB pairs that A14 does not judge (a machined part near a board);
- asm-level fits: FIT-FDM-01 (printed gap), FIT-ISO286-01 (machined nominal / category), FIT-PRESS-01 (reported);
- A11 node budget read in the PARENT frame; A6 serial chains;
- root exports list everything inside frozen children; deterministic frozen-node hash;
- fcrun keeps the sandbox caps and stages files inside the workdir; multi-root STEP files.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
import pytest

from forge_interfaces.cad import NodeSpec
from forge_interfaces.findings import Severity
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import load_model, save_model

from cadforge.assemble import accept_clean, assemble
from cadforge.assembly import dof, fcrun, occ, refs
from cadforge.assembly.scene import load_scene, load_shape
from cadforge.export import export_node, freeze_node, run


@pytest.fixture
def ctx(asm_ctx):
    return asm_ctx


def errs(rep, rule=None):
    return [f for f in rep.findings if f.severity is Severity.ERROR and not f.waived
            and (rule is None or f.rule == rule)]


def why(rep):
    return [(f.rule, f.targets, f.msg[:140]) for f in errs(rep)] + rep.check_fail


def A(ctx, lay, node):
    return assemble(lay, node, profile=ctx["P"], sizes=ctx["S"])


# ------------------------------------------------------------------------------------------------ boundary
@pytest.mark.parametrize("gap,rules", [(1.5, set()), (0.5, {"ASM-PCB-01"}), (0.0, {"ASM-CONTACT-01", "ASM-PCB-01"})])
def test_pcb_inside_a_frozen_child_is_judged_like_the_flat_node(ctx, gap, rules):
    """HARNESS §3.3.2 S5: checks still run on leaf solids across sub-assembly boundaries. A lid snapped to the tray
    rim with a post `gap` above the USB connector: the frozen tray must not exempt its PCB from A2/A14."""
    tag = str(gap).replace(".", "")
    flat = refs.write_lidded_tray(ctx["root"], ctx["S"], ctx["P"], gap=gap, name=f"lt_flat{tag}")
    rf = A(ctx, flat, f"lt_flat{tag}")
    hier = refs.write_lidded_tray(ctx["root"], ctx["S"], ctx["P"], gap=gap, hierarchical=True, name=f"lt_hier{tag}")
    freeze_node(hier, f"lt_hier{tag}_elec", profile=ctx["P"], sizes=ctx["S"])
    rh = A(ctx, hier, f"lt_hier{tag}")
    assert {f.rule for f in errs(rf)} == rules, why(rf)
    assert {f.rule for f in errs(rh)} == rules, why(rh)
    assert rf.is_clean is rh.is_clean is (not rules) and rh.check_fail == []
    if "ASM-PCB-01" in rules:
        pf = errs(rf, "ASM-PCB-01")[0].measured["distance_mm"]
        ph = errs(rh, "ASM-PCB-01")[0].measured["distance_mm"]
        assert pf == pytest.approx(gap, abs=1e-6) and ph == pytest.approx(gap, abs=1e-6)
        assert errs(rh, "ASM-PCB-01")[0].targets == [f"lt_hier{tag}_elec/pcb", "lid"]
    # only the leaf that carries the mated port (tray.rim) is declared against the lid
    child_contacts = [c for c in rh.meta.get("contacts", []) if "lid" in c]
    assert child_contacts == [sorted([f"lt_hier{tag}_elec/tray", "lid"])]


def test_frozen_child_keeps_per_leaf_identity(ctx):
    lay = refs.write_lidded_tray(ctx["root"], ctx["S"], ctx["P"], hierarchical=True, name="lt_id")
    freeze_node(lay, "lt_id_elec", profile=ctx["P"], sizes=ctx["S"])
    sc = load_scene(lay, "lt_id")
    m = sc.members["lt_id_elec"]
    assert not sc.load_errors and m.port_leaves == {"rim": ["lt_id_elec/tray"]}
    li = m.leaf_info
    assert li["lt_id_elec/pcb"].is_pcb and li["lt_id_elec/pcb"].kind == "ref"
    assert li["lt_id_elec/tray"].process == "fdm" and li["lt_id_elec/tray"].print_up == "+Z"
    assert {li[f"lt_id_elec/fp{i}"].kind for i in range(1, 5)} == {"screw"}
    assert set(li["lt_id_elec/pcb"].keepouts) == {"usb"} and set(li["lt_id_elec/tray"].keepouts) == {"usb"}
    rep, eng = run(lay, "lt_id", profile=ctx["P"], sizes=ctx["S"])
    assert rep.is_clean, why(rep)
    assert eng.leaves["lt_id_elec/pcb"].is_pcb and eng.leaves["lt_id_elec/tray"].process == "fdm"
    assert {"lt_id_elec/pcb.usb", "lt_id_elec/tray.usb"} <= set(rep.meta["keepouts"])


def test_child_internal_keepouts_stay_empty_at_the_parent(ctx):
    """A10 across the boundary: a parent lid flange that covers the frozen tray's USB opening enters the PCB
    connector keepout and the tray opening keepout, flat and hierarchical alike."""
    flat = refs.write_lidded_tray(ctx["root"], ctx["S"], ctx["P"], skirt=True, name="lt_sk_flat")
    rf = A(ctx, flat, "lt_sk_flat")
    hier = refs.write_lidded_tray(ctx["root"], ctx["S"], ctx["P"], skirt=True, hierarchical=True, name="lt_sk_h")
    freeze_node(hier, "lt_sk_h_elec", profile=ctx["P"], sizes=ctx["S"])
    rh = A(ctx, hier, "lt_sk_h")
    kf = sorted(f.targets[1] for f in errs(rf, "ASM-KEEPOUT-01"))
    kh = sorted(f.targets[1] for f in errs(rh, "ASM-KEEPOUT-01"))
    assert kf == ["pcb.usb", "tray.usb"] and kh == ["lt_sk_h_elec/pcb.usb", "lt_sk_h_elec/tray.usb"]
    assert {f.rule for f in errs(rf)} == {f.rule for f in errs(rh)} == {"ASM-KEEPOUT-01"}


# ------------------------------------------------------------------------------------------------ fastener stacks
def test_insert_stack_reference_is_clean(ctx):
    lay = refs.write_insert_stack(ctx["root"], ctx["S"], ctx["P"], name="c1_insert")
    rep = A(ctx, lay, "c1_insert")
    assert rep.is_clean, why(rep)
    assert rep.meta["fasteners"]["f1"]["length"] == 10
    assert ["f1_insert", "lid"] in rep.meta["contacts"] and ["base", "f1_insert"] in rep.meta["contacts"]
    golden = refs.write_insert_stack(ctx["root"], ctx["S"], ctx["P"], grip=3.0, name="c1_insert3")
    rep = A(ctx, golden, "c1_insert3")
    assert {f.rule for f in errs(rep)} == {"FAST-ENG-01"}, why(rep)     # the C0 golden case, and nothing else


@pytest.mark.parametrize("mode,nut_z,length,kind", [("through", (-2.4, 0.0), 16, "far_face"),
                                                    ("through_near", (-2.4, 0.0), 16, "far_face"),
                                                    ("trap_bottom", (0.0, 2.4), 16, "trap"),
                                                    ("trap_top", (7.6, 10.0), 6, "trap")])
def test_nut_stack_references_are_clean(ctx, mode, nut_z, length, kind):
    lay = refs.write_nut_stack(ctx["root"], ctx["S"], ctx["P"], mode=mode, name=f"c1_nut_{mode}")
    rep, eng = run(lay, f"c1_nut_{mode}", profile=ctx["P"], sizes=ctx["S"])
    assert rep.is_clean, why(rep)
    lo, hi = occ.bbox(eng.leaves["f1_nut"].world)
    assert (lo[2], hi[2]) == pytest.approx(nut_z, abs=1e-6)
    fz = rep.meta["fasteners"]["f1"]
    assert fz["length"] == length and fz["nut"] == kind and fz["engaged_mm"] == pytest.approx(2.4)
    # a trap nut rides with its trap part; a far-face nut is its own item, taken off the screw tip first
    assert eng.leaves["f1_nut"].group == ("base" if kind == "trap" else "f1_nut")


def test_through_bolt_nut_is_on_the_bom(ctx, tmp_path):
    lay = refs.write_nut_stack(ctx["root"], ctx["S"], ctx["P"], mode="through", name="c1_nut_bom")
    paths = export_node(lay, "c1_nut_bom", ["bom"], profile=ctx["P"], sizes=ctx["S"], verify=False)
    rows = {(r["kind"], r["item"]): r for r in csv.DictReader(paths["bom"].open(encoding="utf-8"))}
    assert rows[("screw", "ISO4762-M3x16")]["qty"] == "1" and rows[("nut", "ISO4032-M3")]["qty"] == "1"


def test_intermediate_clamped_part_is_part_of_the_stack(ctx):
    lay = refs.write_stack3(ctx["root"], ctx["S"], ctx["P"], name="c1_stack3")
    rep = A(ctx, lay, "c1_stack3")
    assert rep.is_clean, why(rep)
    f1 = rep.meta["fasteners"]["f1"]
    assert f1["through"] == ["spacer"] and f1["length"] == 10 and f1["engaged_mm"] == pytest.approx(4.0)
    assert not [d for d in rep.meta["dof"] if d["cluster"] == ["spacer"]]          # clamped rigidly


def test_intermediate_part_hole_off_axis_is_caught(ctx):
    lay = refs.write_stack3(ctx["root"], ctx["S"], ctx["P"], spacer_shift=0.2, name="c1_stack3_shift")
    rep = A(ctx, lay, "c1_stack3_shift")
    coax = errs(rep, "ASM-COAX-01")
    assert len(coax) == 1 and "through spacer.h" in coax[0].msg
    assert coax[0].measured["axis_offset_mm"] == pytest.approx(0.2, abs=1e-6)


def test_a_hole_without_a_port_is_not_silently_declared(ctx):
    """The stack is found from PORTS: a spacer whose hole has no port stays an undeclared neighbour (A3 0.2 < 0.3)
    and an unclamped part (A6) - the declaration is not a blanket exemption."""
    lay = refs.write_stack3(ctx["root"], ctx["S"], ctx["P"], spacer_port=False, name="c1_stack3_noport")
    rep = A(ctx, lay, "c1_stack3_noport")
    clr = errs(rep, "ASM-CLR-01")
    assert len(clr) == 1 and set(clr[0].targets) == {"spacer", "f1"}
    assert clr[0].measured["distance_mm"] == pytest.approx(0.2, abs=1e-6)
    assert [f.targets for f in errs(rep, "ASM-DOF-01")] == [["spacer"]]


# ------------------------------------------------------------------------------------------------ A3 / A14
@pytest.mark.parametrize("process,material,gap,rule", [("cnc", "aluminium 6061", 0.1, "ASM-CLR-01"),
                                                       ("cnc", "aluminium 6061", 0.5, None),
                                                       ("fdm", "PETG", 0.1, "ASM-PCB-01"),
                                                       ("fdm", "PETG", 0.5, "ASM-PCB-01")])
def test_pcb_clearance_to_machined_and_printed_parts(ctx, process, material, gap, rule):
    """A14 judges a PCB against PRINTED parts (1.0); every other PCB neighbour keeps A3's c_req (0.30 static)."""
    name = f"lt_{process}_{str(gap).replace('.', '')}"
    lay = refs.write_lidded_tray(ctx["root"], ctx["S"], ctx["P"], gap=gap, process=process, material=material,
                                 name=name)
    rep = A(ctx, lay, name)
    assert {f.rule for f in errs(rep)} == ({rule} if rule else set()), why(rep)
    if rule:
        assert errs(rep, rule)[0].measured["distance_mm"] == pytest.approx(gap, abs=1e-6)


# ------------------------------------------------------------------------------------------------ fits
def test_running_fit_gap_is_measured_on_the_arm(ctx):
    lay = refs.write_arm(ctx["root"], ctx["S"], ctx["P"], name="fit_arm_ok")
    rep = A(ctx, lay, "fit_arm_ok")
    assert rep.is_clean, why(rep)
    assert rep.meta["fits"]["m_hinge"] == {"fit": "running", "gap_mm": pytest.approx(0.3, abs=1e-6),
                                           "required_mm": 0.3}


@pytest.mark.parametrize("post_d,gap", [(6.5, 0.05), (5.9, 0.35)])
def test_fit_gap_wrong_is_fit_fdm_01(ctx, post_d, gap):
    """C1 'fit gap wrong': each part matches its own port, only the asm-level gap is wrong."""
    name = f"fit_arm_{str(post_d).replace('.', '')}"
    lay = refs.write_arm(ctx["root"], ctx["S"], ctx["P"], post_d=post_d, name=name)
    rep = A(ctx, lay, name)
    hit = errs(rep, "FIT-FDM-01")
    assert len(hit) == 1 and hit[0].measured["gap_mm"] == pytest.approx(gap, abs=1e-6)
    assert hit[0].limit == {"gap_mm": 0.3, "tol_mm": 0.02} and not rep.is_clean


def _iso_pin(ctx, name, *, pin_d=8.0, fit="H7/g6"):
    """A machined pin (revolute) in a machined block bore: ISO 286 class as metadata at a shared nominal."""
    lay = ProjectLayout(ctx["root"] / name)
    dfma = {"moves_relative": True, "different_material": True, "separate_for_service": False}
    refs.write_part(lay, {"part": "block", "process": "cnc", "material": "steel", "function": "bearing block",
                          "envelope": {"min": [-15, -15, 0], "max": [15, 15, 15]},
                          "ports": {"seat": refs._port("bore", (0, 0, 15), (0, 0, 1), (1, 0, 0), d=8.0, fit=fit,
                                                       depth=10.0)},
                          "dfma": {**dfma, "moves_relative": False}},
                    cq.Workplane().box(30, 30, 15, centered=(True, True, False)), ctx["S"], ctx["P"])
    refs.write_part(lay, {"part": "pin", "process": "cnc", "material": "steel", "function": "pivot pin",
                          "envelope": {"min": [-5, -5, 0], "max": [5, 5, 20]},
                          "ports": {"end": refs._port("shaft", (0, 0, 0), (0, 0, -1), (1, 0, 0), d=8.0, fit=fit)},
                          "dfma": dfma}, cq.Workplane().circle(pin_d / 2).extrude(20), ctx["S"], ctx["P"])
    refs.write_node(lay, name, {"project": name, "parts": ["block", "pin"],
                                "assembly": {"ground": "block",
                                             "mates": [{"id": "m_pin", "type": "revolute", "a": "block.seat",
                                                        "b": "pin.end", "offset": -10.0, "range": [0, 90]}],
                                             "order": ["block", "pin"], "insertion_axes": {"pin": [0, 0, -1]}}})
    return A(ctx, lay, name)


def test_machined_fit_iso286(ctx):
    rep = _iso_pin(ctx, "iso_ok")
    assert rep.is_clean, why(rep)
    assert rep.meta["fits"]["m_pin"]["computed"] == "clearance" == rep.meta["fits"]["m_pin"]["declared"]
    assert rep.meta["fits"]["m_pin"]["c_min_mm"] == pytest.approx(0.005)       # CAD_RULES §12.4 golden: 8 H7/g6
    assert rep.meta["fits"]["m_pin"]["c_max_mm"] == pytest.approx(0.029)
    rep = _iso_pin(ctx, "iso_nominal", pin_d=7.98)
    hit = errs(rep, "FIT-ISO286-01")
    assert len(hit) == 1 and "shared nominal" in hit[0].msg
    assert hit[0].measured["nominal_mismatch_mm"] == pytest.approx(0.02, abs=1e-9)
    rep = _iso_pin(ctx, "iso_category", fit="H7/p6")
    hit = errs(rep, "FIT-ISO286-01")
    assert len(hit) == 1 and "revolute needs clearance" in hit[0].msg and "interference" in hit[0].msg


def test_machined_press_fit_class_and_unevaluated_stress_are_reported(ctx):
    lay = refs.write_press(ctx["root"], ctx["S"], ctx["P"], name="fit_press")
    rep = A(ctx, lay, "fit_press")
    assert rep.is_clean, why(rep)
    assert rep.meta["fits"]["m_press"]["computed"] == "interference"          # 8 H7/p6: -0.024 .. 0.000
    warn = [f for f in rep.findings if f.rule == "FIT-PRESS-01"]
    assert len(warn) == 1 and warn[0].severity is Severity.WARN and "NOT evaluated" in warn[0].msg
    assert rep.meta["not_evaluated"] == ["FIT-PRESS-01 m_press: no materials table"]


def test_iso_class_on_printed_parts_is_rejected(ctx):
    lay = refs.write_arm(ctx["root"], ctx["S"], ctx["P"], fit="H7/g6", name="fit_arm_iso")
    rep = A(ctx, lay, "fit_arm_iso")
    hit = errs(rep, "FIT-FDM-01")
    assert len(hit) == 1 and "tolerance callout" in hit[0].msg


# ------------------------------------------------------------------------------------------------ A11 budget frame
@pytest.mark.parametrize("zmin,excess", [(1.5, None), (2.5, 0.5)])
def test_child_budget_is_checked_in_the_parent_frame(ctx, zmin, excess):
    """E1 sits on the deck top (z 5): its leaves span z -3..23 in its own frame, z 2..28 in the PARENT frame.
    node.budget is a parent-frame envelope, so the child itself must stay freezable and the parent judges it."""
    name = f"kid_b{str(zmin).replace('.', '')}"
    lay = refs.write_e1(ctx["root"], ctx["S"], ctx["P"], name=name,
                        budget={"min": [-31, -21, zmin], "max": [31, 21, 28.5]})
    refs.write_deck(lay, ctx["S"], ctx["P"], child=name, head_pockets=True, name="top")
    kid = A(ctx, lay, name)
    assert kid.is_clean, why(kid)                                  # its own frame is not the budget frame
    assert kid.meta["budget_checked_by"] == "top"
    freeze_node(lay, name, profile=ctx["P"], sizes=ctx["S"])
    top = A(ctx, lay, "top")
    env = errs(top, "ASM-ENV-01")
    if excess is None:
        assert top.is_clean, why(top)
    else:
        assert {f.targets[0] for f in env} == {f"{name}/fb{i}" for i in range(4)}
        assert all(f.measured["excess_mm"] == pytest.approx(excess, abs=1e-6) for f in env)
        assert all(f"node budget of {name}" in f.msg for f in env)


def test_root_budget_is_still_checked_in_its_own_frame(ctx):
    lay = refs.write_e1(ctx["root"], ctx["S"], ctx["P"], name="e1_rootbudget",
                        budget={"min": [-30, -20, -5], "max": [30, 20, 19]})
    rep = A(ctx, lay, "e1_rootbudget")
    assert [f for f in errs(rep, "ASM-ENV-01") if f.targets == ["plate"]][0].measured["excess_mm"] == \
        pytest.approx(1.0, abs=1e-6)


# ------------------------------------------------------------------------------------------------ A6 chains
def _c(a, b, kind, o=(0, 0, 0), u=(0, 0, 1), label="m", motion=False):
    return dof.Constraint(a, b, kind, np.asarray(o, float), np.asarray(u, float), label, motion)


def test_dof_serial_chain_and_partial_declaration():
    chain = [_c("link1", "base", dof.REVOLUTE, label="h1", motion=True),
             _c("link2", "link1", dof.REVOLUTE, o=(30, 0, 0), label="h2", motion=True)]
    r = {tuple(x.cluster): x for x in dof.analyse(chain, ["base", "link1", "link2"], "base")}
    assert (r[("link1",)].free, r[("link1",)].declared, r[("link1",)].contradictory) == (1, 1, [])
    assert (r[("link2",)].free, r[("link2",)].declared, r[("link2",)].contradictory) == (2, 2, [])
    # link2 on an undeclared pin: link2 is under-constrained (spin + slide), link1 is not
    loose = [chain[0], _c("link2", "link1", dof.CYLINDRICAL, o=(30, 0, 0), label="pin")]
    r = {tuple(x.cluster): x for x in dof.analyse(loose, ["base", "link1", "link2"], "base")}
    assert r[("link1",)].free == r[("link1",)].declared == 1
    assert r[("link2",)].free == 3 and r[("link2",)].undeclared == 2 and r[("link2",)].free > r[("link2",)].declared
    # a declared motion the other mates lock is still contradictory
    locked = [_c("link1", "base", dof.REVOLUTE, label="h1", motion=True),
              _c("link1", "base", dof.CYLINDRICAL, o=(10, 0, 0), label="pin2")]
    assert dof.analyse(locked, ["base", "link1"], "base")[0].contradictory == ["h1"]


def test_dof_closed_four_bar_is_not_contradictory():
    """A four-bar: 4 declared revolutes, mobility 1. Dependent declared motions are not contradictions."""
    o = {"A": (0, 0, 0), "B": (0, 20, 0), "C": (40, 25, 0), "D": (40, 0, 0)}
    cons = [_c("crank", "g", dof.REVOLUTE, o=o["A"], label="A", motion=True),
            _c("coupler", "crank", dof.REVOLUTE, o=o["B"], label="B", motion=True),
            _c("rocker", "coupler", dof.REVOLUTE, o=o["C"], label="C", motion=True),
            _c("rocker", "g", dof.REVOLUTE, o=o["D"], label="D", motion=True)]
    res = dof.analyse(cons, ["g", "crank", "coupler", "rocker"], "g")
    assert all(r.contradictory == [] and r.undeclared == 0 for r in res)
    assert {tuple(r.cluster): r.free for r in res} == {("crank",): 1, ("coupler",): 1, ("rocker",): 1}


def test_two_link_chain_reference_is_clean(ctx):
    lay = refs.write_chain(ctx["root"], ctx["S"], ctx["P"], name="chain_ok")
    rep = A(ctx, lay, "chain_ok")
    assert rep.is_clean, why(rep)
    assert {tuple(d["cluster"]): (d["free"], d["declared"]) for d in rep.meta["dof"]} == {("link1",): (1, 1),
                                                                                           ("link2",): (2, 2)}
    assert rep.meta["motion_poses"] == {"h1": 7, "h2": 7}


# ------------------------------------------------------------------------------------------------ exports / freeze
def test_root_exports_include_everything_inside_frozen_children(ctx):
    lay = refs.write_e1(ctx["root"], ctx["S"], ctx["P"], name="kid_exp")
    freeze_node(lay, "kid_exp", profile=ctx["P"], sizes=ctx["S"])
    refs.write_deck(lay, ctx["S"], ctx["P"], child="kid_exp", head_pockets=True, name="top")
    paths = export_node(lay, "top", ["bom", "stl", "3mf"], profile=ctx["P"], sizes=ctx["S"], verify=False)
    rows = list(csv.DictReader(paths["bom"].open(encoding="utf-8")))
    screws = [r for r in rows if r["kind"] == "screw"]
    assert [(r["item"], r["qty"]) for r in screws] == [("ISO4762-M3x8", "8")]
    parts = {r["item"]: r for r in rows if r["kind"] == "part"}
    assert set(parts) == {"deck", "base", "plate", "so0", "so1", "so2", "so3"}
    assert parts["so0"]["note"] == "in kid_exp" and parts["so0"]["process"] == "cnc"
    assert parts["base"]["material"] == "PETG"
    pl = {r["part"]: r for r in csv.DictReader(paths["print_list"].open(encoding="utf-8"))}
    assert set(pl) == {"deck", "base", "plate"} and pl["base"]["bbox_mm"] == "60x40x5"
    assert {k for k in paths if k.startswith(("stl/", "3mf/"))} == {"stl/deck", "stl/base", "stl/plate",
                                                                     "3mf/deck", "3mf/base", "3mf/plate"}
    assert all(paths[k].stat().st_size > 0 for k in ("stl/base", "stl/plate", "3mf/base"))


def test_frozen_child_hash_is_deterministic_and_tracks_changes(ctx):
    lay = refs.write_e1(ctx["root"], ctx["S"], ctx["P"], name="kid_hash")
    h = [json.loads(freeze_node(lay, "kid_hash", profile=ctx["P"], sizes=ctx["S"])["interface"]
                    .read_text(encoding="utf-8"))["content_hash"] for _ in range(2)]
    assert h[0] == h[1]

    def refreeze() -> str:
        return json.loads(freeze_node(lay, "kid_hash", profile=ctx["P"], sizes=ctx["S"])["interface"]
                          .read_text(encoding="utf-8"))["content_hash"]
    n = load_model(lay.node_yaml("kid_hash"), NodeSpec)
    assert n.assembly.mates[1].id == "m_so1"
    n.assembly.mates[1] = n.assembly.mates[1].model_copy(update={"alpha": 90.0})   # so1 turned 90 deg on its axis
    save_model(lay.node_yaml("kid_hash"), n)
    h2 = refreeze()
    assert h2 != h[0]
    from forge_interfaces.cad import Contract
    c = load_model(lay.contract("plate"), Contract)
    save_model(lay.contract("plate"), c.model_copy(update={"function": "E1 top plate (revised)"}))
    assert refreeze() not in (h[0], h2)                                           # contracts are covered too


def test_old_interface_without_leaf_identity_is_a_load_error(ctx):
    lay = refs.write_e1(ctx["root"], ctx["S"], ctx["P"], name="kid_old")
    files = freeze_node(lay, "kid_old", profile=ctx["P"], sizes=ctx["S"])
    d = json.loads(files["interface"].read_text(encoding="utf-8"))
    d.pop("leaf_info")
    d.pop("port_leaves")
    files["interface"].write_text(json.dumps(d), encoding="utf-8")
    refs.write_deck(lay, ctx["S"], ctx["P"], child="kid_old", head_pockets=True, name="top")
    rep = A(ctx, lay, "top")
    assert not rep.is_clean and any("per-leaf identity" in c for c in rep.check_fail)
    assert any("does not name the leaf" in c for c in rep.check_fail)


# ------------------------------------------------------------------------------------------------ fcrun
def test_fcrun_keeps_the_sandbox_caps(monkeypatch, tmp_path):
    import cadforge.sandbox as sb
    seen = {}

    def fake(spec, backend=None):
        seen["spec"] = spec
        raise NotImplementedError("P1")
    monkeypatch.setattr(sb, "run_sandboxed", fake)
    r = fcrun._sandbox_run(["freecadcmd", str(tmp_path / "fc_build.py")], tmp_path, {"FC_JOB": "x"}, 180.0)
    assert r is None                                              # stub -> local runner
    assert (seen["spec"].mem_max_mb, seen["spec"].cpu_quota_pct) == (8192, 400)


def test_fcrun_stages_every_file_inside_the_workdir(tmp_path):
    src = tmp_path / "proj" / "assembly.step"
    src.parent.mkdir()
    src.write_text("ISO-10303-21;", encoding="utf-8")
    wd = tmp_path / "wd"
    wd.mkdir()
    dest = tmp_path / "proj" / "out" / "assembly.FCStd"
    job, outputs = fcrun.stage_job({"mode": "build", "step": str(src), "out": str(dest)}, wd)
    for k in ("step", "out", "result", "workdir"):
        assert Path(job[k]) == wd or wd in Path(job[k]).parents, k
    assert Path(job["step"]).read_text(encoding="utf-8") == "ISO-10303-21;"
    assert outputs == [(Path(job["out"]), dest)]


# ------------------------------------------------------------------------------------------------ STEP roots
def test_multi_root_step_loads_every_root(tmp_path):
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    w = STEPControl_Writer()
    for s in (cq.Workplane().box(10, 10, 1).val(), cq.Workplane().box(2, 2, 5).translate((20, 0, 0)).val()):
        w.Transfer(s.wrapped, STEPControl_AsIs)
    p = tmp_path / "two.step"
    w.Write(str(p))
    shp = load_shape(p)
    assert len(shp.Solids()) == 2 and occ.volume(shp) == pytest.approx(120.0)
    w = STEPControl_Writer()
    w.Transfer(cq.Workplane().box(10, 10, 1).val().wrapped, STEPControl_AsIs)
    w.Transfer(cq.Workplane().rect(5, 5).val().wrapped, STEPControl_AsIs)        # a wire: no solid
    p2 = tmp_path / "bad.step"
    w.Write(str(p2))
    with pytest.raises(ValueError, match="hold no solid"):
        load_shape(p2)
