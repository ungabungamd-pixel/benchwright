"""A0-A14 engine (cadforge.assemble / cadforge.assembly.engine) on the hand-written references (C1-style):
the known-good references must have 0 ERROR and 0 CHECK-FAIL, every mutation must trigger its named rule, and the
analytic negative controls must reproduce their numbers (CAD_RULES §15)."""
from __future__ import annotations

import math

import cadquery as cq
import numpy as np
import pytest

from forge_interfaces.cad import Waiver
from forge_interfaces.findings import Severity

from cadforge.assemble import accept_clean, assemble
from cadforge.assembly import dof, occ, refs
from cadforge.assembly.scene import load_scene


@pytest.fixture
def ctx(asm_ctx):
    return asm_ctx


def run_e1(ctx, name, **kw):
    lay = refs.write_e1(ctx["root"], ctx["S"], ctx["P"], name=name, **kw)
    return assemble(lay, name, profile=ctx["P"], sizes=ctx["S"]), lay


def errs(rep, rule):
    return [f for f in rep.findings if f.rule == rule and f.severity is Severity.ERROR]


# ------------------------------------------------------------------------------------------------ references
def test_e1_reference_is_clean(ctx):
    rep, lay = run_e1(ctx, "e1_ok")
    assert rep.is_clean, [(f.rule, f.msg) for f in rep.errors] + rep.check_fail
    assert rep.check_fail == [] and not errs(rep, "ASM-INT-01")
    parts = {"base", "plate", "so0", "so1", "so2", "so3"}
    part_contacts = [c for c in rep.meta["contacts"] if set(c) <= parts]
    assert len(part_contacts) == 8                                   # E1: 8 contacts
    assert np.allclose(np.asarray(rep.placements["plate"])[:3, 3], [0, 0, 15])   # plate at z = 15
    fz = rep.meta["fasteners"]
    assert len(fz) == 8 and all(v["length"] == 8 and v["length_source"] == "AF-2" for v in fz.values())
    assert rep.pairs_checked > 0 and rep.mesh_checked_pairs == []
    assert (lay.node_out("e1_ok") / "checks.json").is_file()
    assert rep.meta["rules_source"] == "cadforge.rules"              # thresholds from the P0 rule rows
    ok, _ = accept_clean(lay, "e1_ok", profile=ctx["P"], sizes=ctx["S"])
    assert ok


def test_arm_and_press_references_are_clean(ctx):
    lay = refs.write_arm(ctx["root"], ctx["S"], ctx["P"], name="arm_ok")
    rep = assemble(lay, "arm_ok", profile=ctx["P"], sizes=ctx["S"])
    assert rep.is_clean, [(f.rule, f.msg) for f in rep.errors]
    assert rep.meta["motion_poses"]["m_hinge"] == 25                # 0..120 every 5 deg
    assert rep.meta["dof"][0]["free"] == 1 and rep.meta["dof"][0]["declared"] == 1
    lay = refs.write_press(ctx["root"], ctx["S"], ctx["P"], name="press_ok")
    rep = assemble(lay, "press_ok", profile=ctx["P"], sizes=ctx["S"])
    assert rep.is_clean, [(f.rule, f.msg) for f in rep.errors]
    info = [f for f in rep.findings if f.rule == "ASM-INT-01" and f.severity is Severity.INFO]
    expected = math.pi * (4.025 ** 2 - 4.0 ** 2) * 10                # declared 8.05 pin, 8.000 bore, 10 deep
    assert len(info) == 1 and info[0].limit["expected_mm3"] == pytest.approx(expected, rel=1e-3)
    assert info[0].measured["press_overlap_mm3"] == pytest.approx(expected, rel=1e-3)


# ------------------------------------------------------------------------------------------------ negative controls
def test_standoff_2mm_low_on_solid_base_is_46_73(ctx):
    """CAD_RULES §15 negative control 1: pi (3^2 - 1.25^2) * 2 = 46.73 mm3."""
    rep, _ = run_e1(ctx, "e1_x", extra_low_standoff=True)
    hits = [f for f in errs(rep, "ASM-INT-01") if set(f.targets) == {"base", "so_x"}]
    assert len(hits) == 1
    assert hits[0].measured["overlap_mm3"] == pytest.approx(math.pi * (3 ** 2 - 1.25 ** 2) * 2, abs=0.01)
    assert hits[0].measured["overlap_mm3"] == pytest.approx(46.73, abs=0.005)
    assert hits[0].method == "occt" and hits[0].at_bbox is not None and not rep.is_clean


@pytest.mark.parametrize("drop,expected", [(2.0, math.pi * (3 ** 2 - 1.7 ** 2) * 2),
                                           (0.5, math.pi * (3 ** 2 - 1.7 ** 2) * 0.5)])
def test_standoff_moved_into_base_over_a_clearance_hole(ctx, drop, expected):
    """C1 'part moved 0.5 / 2 mm into a neighbour' -> A1 with the analytic annulus (base has a 3.4 hole there)."""
    rep, _ = run_e1(ctx, f"e1_low{drop:g}".replace(".", "_"), standoff_offset={1: -drop})
    hit = [f for f in errs(rep, "ASM-INT-01") if set(f.targets) == {"base", "so1"}]
    assert len(hit) == 1 and hit[0].measured["overlap_mm3"] == pytest.approx(expected, rel=1e-4)
    assert errs(rep, "ASM-PLACE-01") and errs(rep, "ASM-CONTACT-01")    # the plate seat loop no longer closes


def test_standoff_tilted_2deg(ctx):
    """C1 'part rotated 2 deg' -> A2/A4 (and A0 for the loop, A1 for the dug-in edge)."""
    rep, _ = run_e1(ctx, "e1_tilt", tilt_seat_deg=2.0)
    coax = errs(rep, "ASM-COAX-01")
    assert coax and max(f.measured["angle_deg"] for f in coax) == pytest.approx(2.0, abs=1e-6)
    assert errs(rep, "ASM-PLACE-01") and errs(rep, "ASM-CONTACT-01")
    holepat = [f for f in rep.findings if f.rule == "ASM-HOLEPAT-01"]
    assert holepat and all(f.severity is Severity.WARN and f.conf.value == "U" for f in holepat)   # U: WARN only


def test_hole_pattern_off_by_0_2(ctx):
    rep, _ = run_e1(ctx, "e1_shift", plate_shift=(0.2, 0.0))
    coax = errs(rep, "ASM-COAX-01")
    assert len(coax) == 4 and all(f.measured["axis_offset_mm"] == pytest.approx(0.2, abs=1e-6) for f in coax)


def test_deleted_plate_hole_makes_the_screw_overlap(ctx):
    rep, _ = run_e1(ctx, "e1_del", delete_plate_hole=0)
    hit = [f for f in errs(rep, "ASM-INT-01") if set(f.targets) == {"plate", "ft0"}]
    assert len(hit) == 1 and hit[0].measured["overlap_mm3"] == pytest.approx(math.pi * 1.5 ** 2 * 5, rel=1e-4)


@pytest.mark.parametrize("length,rules", [(6, {"FAST-ENG-01"}), (7, {"FAST-LEN-01", "FAST-ENG-01"})])
def test_wrong_screw_length(ctx, length, rules):
    rep, _ = run_e1(ctx, f"e1_len{length}", screw_length=length)
    got = {f.rule for f in rep.errors}
    assert rules <= got
    eng = [f for f in errs(rep, "FAST-ENG-01") if "ft0" in f.targets][0]
    assert eng.measured["engaged_mm"] == pytest.approx(length - 5.0)


def test_too_long_screws_clash_in_the_standoff(ctx):
    rep, _ = run_e1(ctx, "e1_len16", screw_length=16)
    pairs = {frozenset(f.targets) for f in errs(rep, "ASM-INT-01")}
    assert {frozenset({f"ft{i}", f"fb{i}"}) for i in range(4)} <= pairs


def test_screws_before_the_plate_cannot_be_assembled(ctx):
    order = ["base", "so0", "so1", "so2", "so3", "fb0", "fb1", "fb2", "fb3", "ft0", "ft1", "ft2", "ft3", "plate"]
    rep, _ = run_e1(ctx, "e1_order", order=order)
    seq = errs(rep, "ASM-SEQ-01")
    assert len(seq) == 1 and seq[0].targets[0] == "plate"


def test_af5_finds_an_order_when_none_is_given(ctx):
    rep, _ = run_e1(ctx, "e1_noorder", order=[])
    assert not errs(rep, "ASM-SEQ-01")
    order = rep.meta["af5_order"]
    assert order[0] == "base" and set(order) == {"base", "plate", *(f"so{i}" for i in range(4)),
                                                 *(f"ft{i}" for i in range(4)), *(f"fb{i}" for i in range(4))}
    assert order.index("plate") < min(order.index(f"ft{i}") for i in range(4))


def test_budget_exceeded(ctx):
    rep, _ = run_e1(ctx, "e1_budget", budget={"min": [-30, -20, -5], "max": [30, 20, 19]})
    env = errs(rep, "ASM-ENV-01")
    assert {f.targets[0] for f in env} >= {"plate", "ft0"}
    assert [f for f in env if f.targets == ["plate"]][0].measured["excess_mm"] == pytest.approx(1.0, abs=1e-6)


def test_motion_clash_is_found_at_100_deg(ctx):
    lay = refs.write_arm(ctx["root"], ctx["S"], ctx["P"], name="arm_x", obstacle=True)
    rep = assemble(lay, "arm_x", profile=ctx["P"], sizes=ctx["S"])
    mot = errs(rep, "ASM-MOTION-01")
    assert len(mot) == 1 and 100.0 in mot[0].measured["poses"]
    assert 0.0 not in mot[0].measured["poses"] and not errs(rep, "ASM-INT-01")   # nominal pose is clear


@pytest.mark.parametrize("kw,rule_msg", [({"pin_d": 8.2}, "outside"), ({"declare_expected": False}, "overlap by"),
                                         ({"pin_d": 8.06}, "outside")])
def test_press_fit_must_match_the_declared_interference(ctx, kw, rule_msg):
    name = ("press_" + "_".join(f"{k}{v}" for k, v in kw.items()).replace(".", "_")).lower()
    lay = refs.write_press(ctx["root"], ctx["S"], ctx["P"], name=name, **kw)
    rep = assemble(lay, name, profile=ctx["P"], sizes=ctx["S"])
    hit = errs(rep, "ASM-INT-01")
    assert len(hit) == 1 and rule_msg in hit[0].msg


def test_unbolted_standoff_is_under_constrained(ctx):
    rep, _ = run_e1(ctx, "e1_x2", extra_low_standoff=True)
    d = errs(rep, "ASM-DOF-01")
    assert len(d) == 1 and d[0].targets == ["so_x"] and d[0].measured["free_dof"] == 3   # planar seat only


def test_insert_golden_length_and_the_zero_width_window(ctx):
    """CAD_RULES §15 C0: 'an M3 into a CNCK M3x5.7 insert with a 3 mm grip gives 8 mm'. AF-2 picks 8 (the longest
    length that does not bottom out); the engine still reports FAST-ENG-01 because the draft rules leave a
    zero-width window: 'engaged >= L - 0.5 = 5.2' and 'tip >= 0.5 d above the L + 1.0 = 6.7 bottom' (engaged <= 5.2)
    only hold together when the screw length is exactly grip + 5.2 - never for a 3 mm grip and a series length."""
    from forge_interfaces.layout import ProjectLayout
    lay = ProjectLayout(ctx["root"] / "ins")
    refs.write_part(lay, {"part": "base", "envelope": {"min": [-15, -15, 0], "max": [15, 15, 10]},
                          "ports": {"top": refs._port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0)),
                                    "ins": refs._port("hole_insert", (0, 0, 10), (0, 0, 1), (1, 0, 0),
                                                      insert="CNCK-M3x5.7")},
                          "dfma": {"moves_relative": False, "different_material": False,
                                   "separate_for_service": True}},
                    cq.Workplane().box(30, 30, 10, centered=(True, True, False)), ctx["S"], ctx["P"])
    refs.write_part(lay, {"part": "lid", "envelope": {"min": [-15, -15, 0], "max": [15, 15, 3]},
                          "ports": {"bot": refs._port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                    "h": refs._port("hole_clear", (0, 0, 3), (0, 0, 1), (1, 0, 0), thread="M3")},
                          "dfma": {"moves_relative": False, "different_material": False,
                                   "separate_for_service": True}},
                    cq.Workplane().box(30, 30, 3, centered=(True, True, False)), ctx["S"], ctx["P"])
    refs.write_node(lay, "ins", {"project": "ins", "parts": ["base", "lid"],
                                 "assembly": {"ground": "base",
                                              "mates": [{"id": "m", "type": "seat", "a": "base.top", "b": "lid.bot"}],
                                              "fasteners": [{"id": "f1", "spec": "ISO4762-M3", "head_on": "lid.h",
                                                             "thread_in": "base.ins", "via": "CNCK-M3x5.7"}],
                                              "order": ["base", "lid", "f1"]}})
    rep = assemble(lay, "ins", profile=ctx["P"], sizes=ctx["S"])
    f1 = rep.meta["fasteners"]["f1"]
    assert f1["length"] == 8 and f1["grip_mm"] == pytest.approx(3.0)
    eng = errs(rep, "FAST-ENG-01")
    assert len(eng) == 1 and eng[0].measured["engaged_mm"] == pytest.approx(5.0)
    assert eng[0].limit["engaged_min_mm"] == pytest.approx(5.2) and eng[0].conf.value == "D"
    assert not errs(rep, "FAST-BLIND-01") and not errs(rep, "ASM-INT-01")    # insert proxy: zero-volume contacts


# ------------------------------------------------------------------------------------------------ fallback paths
def test_occt_failure_falls_back_to_the_mesh_boolean(ctx, monkeypatch):
    def boom(a, b, fuzzy):
        raise RuntimeError("forced OCCT failure (test)")
    monkeypatch.setattr(occ, "OCCT_COMMON", boom)
    rep, _ = run_e1(ctx, "e1_mesh", extra_low_standoff=True)
    hit = [f for f in errs(rep, "ASM-INT-01") if set(f.targets) == {"base", "so_x"}]
    assert len(hit) == 1 and hit[0].method == "mesh-checked"
    assert hit[0].measured["overlap_mm3"] == pytest.approx(46.73, rel=0.01)   # 0.01 mm tessellation
    assert rep.mesh_checked_pairs and rep.check_fail == []


def test_both_booleans_failing_is_check_fail_never_a_pass(ctx, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("forced failure (test)")
    monkeypatch.setattr(occ, "OCCT_COMMON", boom)
    monkeypatch.setattr(occ, "MESH_COMMON", boom)
    rep, lay = run_e1(ctx, "e1_cf")
    assert rep.check_fail and not rep.is_clean
    assert all(f.rule != "ASM-INT-01" or f.severity is not Severity.ERROR for f in rep.findings)
    ok, _ = accept_clean(lay, "e1_cf", profile=ctx["P"], sizes=ctx["S"])
    assert ok is False


def test_missing_part_solid_is_check_fail(ctx):
    rep, lay = run_e1(ctx, "e1_missing")
    (lay.part_dir("so2") / "part.brep").unlink()
    rep = assemble(lay, "e1_missing", profile=ctx["P"], sizes=ctx["S"])
    assert any("so2" in c for c in rep.check_fail) and not rep.is_clean


def test_waivers_apply_to_other_rules_but_never_asm_int_01(ctx):
    rep, lay = run_e1(ctx, "e1_waive", extra_low_standoff=True)
    from forge_interfaces.yamlio import load_model, save_model
    from forge_interfaces.cad import NodeSpec
    node = load_model(lay.node_yaml("e1_waive"), NodeSpec)
    node.waivers.append(Waiver(rule_id="ASM-DOF-01", target="so_x", reason="owner: glued in place"))
    save_model(lay.node_yaml("e1_waive"), node)
    rep = assemble(lay, "e1_waive", profile=ctx["P"], sizes=ctx["S"])
    dofs = [f for f in rep.findings if f.rule == "ASM-DOF-01"]
    assert dofs and all(f.waived for f in dofs)
    assert errs(rep, "ASM-INT-01") and not rep.is_clean             # the overlap still blocks
    with pytest.raises(ValueError):
        Waiver(rule_id="ASM-INT-01", target="base|so_x", reason="no")


# ------------------------------------------------------------------------------------------------ DOF unit checks
def _c(a, b, kind, o=(0, 0, 0), u=(0, 0, 1), label="m", motion=False):
    return dof.Constraint(a, b, kind, np.asarray(o, float), np.asarray(u, float), label, motion)


def test_dof_counts():
    g = "g"
    r = dof.analyse([_c("p", g, dof.PLANAR)], ["g", "p"], g)
    assert r[0].free == 3
    r = dof.analyse([_c("p", g, dof.PLANAR), _c("p", g, dof.CYLINDRICAL, o=(5, 0, 0))], ["g", "p"], g)
    assert r[0].free == 1                                           # one pin: spins about it
    r = dof.analyse([_c("p", g, dof.PLANAR), _c("p", g, dof.CYLINDRICAL, o=(5, 0, 0)),
                     _c("p", g, dof.CYLINDRICAL, o=(-5, 0, 0))], ["g", "p"], g)
    assert r[0].free == 0                                           # two pins: fixed
    r = dof.analyse([_c("p", g, dof.REVOLUTE, motion=True)], ["g", "p"], g)
    assert r[0].free == 1 and r[0].declared == 1 and not r[0].contradictory
    r = dof.analyse([_c("p", g, dof.REVOLUTE, motion=True), _c("p", g, dof.RIGID)], ["g", "p"], g)
    assert r == []                                                  # rigid joins the ground cluster
    r = dof.analyse([_c("p", g, dof.REVOLUTE, motion=True, label="hinge"),
                     _c("p", g, dof.PRISMATIC, u=(1, 0, 0), label="slot")], ["g", "p"], g)
    assert r[0].contradictory == ["hinge"]
    r = dof.analyse([_c("a", g, dof.PLANAR), _c("a", "b", dof.RIGID)], ["g", "a", "b"], g)
    assert r[0].cluster == ["a", "b"] and r[0].free == 3            # a rigid pair that only rests on ground


def test_scene_loader_reads_the_design_layout(ctx):
    rep, lay = run_e1(ctx, "e1_scene")
    sc = load_scene(lay, "e1_scene")
    assert set(sc.members) == {"base", "plate", "so0", "so1", "so2", "so3"} and not sc.load_errors
    assert sc.contracts["so0"].process.value == "cnc"


# ------------------------------------------------------------------------------------------------ PCB (A10 / A14)
def run_tray(ctx, name, **kw):
    lay = refs.write_pcb_tray(ctx["root"], ctx["S"], ctx["P"], name=name, **kw)
    return assemble(lay, name, profile=ctx["P"], sizes=ctx["S"])


def test_pcb_tray_reference_is_clean(ctx):
    rep = run_tray(ctx, "pt_ok")
    assert rep.is_clean, [(f.rule, f.msg) for f in rep.errors] + rep.check_fail
    assert {v["length"] for v in rep.meta["fasteners"].values()} == {8}       # self-tap: 2 d = 6 engaged
    assert np.allclose(np.asarray(rep.placements["pcb"])[:3, 3], [0, 0, 10])


def test_blocked_pcb_keepout(ctx):
    """C1 'PCB keepout blocked -> A10': no USB opening in the wall = the full 10 x 4.2 x 2 mm wall section."""
    rep = run_tray(ctx, "pt_noopen", opening=False)
    k = errs(rep, "ASM-KEEPOUT-01")
    assert len(k) == 1 and k[0].measured["overlap_mm3"] == pytest.approx(10.0 * 4.2 * 2.0, rel=1e-6)


def test_usb_opening_off_centre(ctx):
    rep = run_tray(ctx, "pt_shift", opening_shift=0.5)
    pcb = errs(rep, "ASM-PCB-01")
    assert len(pcb) == 1 and pcb[0].measured["offset_mm"] == pytest.approx(0.5, abs=1e-6)
    assert errs(rep, "ASM-KEEPOUT-01")[0].measured["overlap_mm3"] == pytest.approx(0.5 * 4.2 * 2.0, rel=1e-6)


def test_pcb_too_close_to_the_wall(ctx):
    rep = run_tray(ctx, "pt_narrow", inner_half_x=31.5)                       # connector 0.5 mm from the wall
    pcb = errs(rep, "ASM-PCB-01")
    assert len(pcb) == 1 and "within 1.0 mm" in pcb[0].msg
    assert not errs(rep, "ASM-INT-01")


def test_insert_stack_is_clean_when_the_grip_hits_the_window(ctx):
    """The same stack with a 4.8 mm grip: 10 - 4.8 = 5.2 engaged, tip exactly 1.5 above the 6.7 bottom -> clean.
    (Documents that the window is a single point, not empty.)"""
    from forge_interfaces.layout import ProjectLayout
    lay = ProjectLayout(ctx["root"] / "ins48")
    refs.write_part(lay, {"part": "base", "envelope": {"min": [-15, -15, 0], "max": [15, 15, 10]},
                          "ports": {"top": refs._port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0)),
                                    "ins": refs._port("hole_insert", (0, 0, 10), (0, 0, 1), (1, 0, 0),
                                                      insert="CNCK-M3x5.7")}},
                    cq.Workplane().box(30, 30, 10, centered=(True, True, False)), ctx["S"], ctx["P"])
    refs.write_part(lay, {"part": "lid", "envelope": {"min": [-15, -15, 0], "max": [15, 15, 4.8]},
                          "ports": {"bot": refs._port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                    "h": refs._port("hole_clear", (0, 0, 4.8), (0, 0, 1), (1, 0, 0), thread="M3")}},
                    cq.Workplane().box(30, 30, 4.8, centered=(True, True, False)), ctx["S"], ctx["P"])
    refs.write_node(lay, "ins48", {"project": "ins48", "parts": ["base", "lid"],
                                   "assembly": {"ground": "base",
                                                "mates": [{"id": "m", "type": "seat", "a": "base.top",
                                                           "b": "lid.bot"}],
                                                "fasteners": [{"id": "f1", "spec": "ISO4762-M3", "head_on": "lid.h",
                                                               "thread_in": "base.ins", "via": "CNCK-M3x5.7"}],
                                                "order": ["base", "lid", "f1"]}})
    rep = assemble(lay, "ins48", profile=ctx["P"], sizes=ctx["S"])
    assert rep.meta["fasteners"]["f1"]["length"] == 10
    # the WHOLE stack is clean, not only its FAST-* rows: the insert sits flush under the lid it clamps, so the
    # insert proxy is declared against the head member too (no false ASM-CONTACT-01)
    assert rep.is_clean, [(f.rule, f.targets, f.msg) for f in rep.errors] + rep.check_fail
    assert ["f1_insert", "lid"] in rep.meta["contacts"]
    assert accept_clean(lay, "ins48", profile=ctx["P"], sizes=ctx["S"])[0]
