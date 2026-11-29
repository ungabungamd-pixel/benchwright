"""Regressions for the P1 checks review (fast, not `slow`): each reviewer scenario is rebuilt by hand and run on the
PRODUCTION rule rows, profile and tables. A CHECK-FAIL of the rule under test fails the test unless the test is
about the CHECK-FAIL."""
from __future__ import annotations

import copy
import math

import cadquery as cq
import numpy as np
import pytest

from forge_interfaces.cad import Contract
from forge_interfaces.findings import Severity

from cadforge.checks import AsmContext, run_asm_checks, run_part_checks
from cadforge.checks import geom as G
from cadforge.checks.refs.refs import box, contract, cut, cyl, fuse, node, port


def _f(rep, rule):
    return [f for f in rep.findings if f.rule == rule]


def sev(rep, rule):
    cf = [c for c in rep.check_fail if c.startswith(rule)]
    assert not cf, f"{rule} CHECK-FAIL: {cf}"
    return sorted(f.severity.value for f in _f(rep, rule))


# =============================================================================================== row/check contracts
def test_enumerated_inputs_the_checks_emit_are_in_the_rows_enums(prod_rules):
    """A check that emits a value its row's enum does not list is a CHECK-FAIL on every part (the FAST-ENG-01
    'tap' vs 'tapped' drift). Pinned here so it fails in seconds, not only in the 4-minute C1 run."""
    from cadforge.checks import cnc, fasteners
    emitted = {
        ("FAST-ENG-01", "hole_kind"): set(fasteners.ENG_HOLE_KIND.values()),
        ("CNC-WALL-01", "material_class"): set(cnc.MATERIAL_CLASSES),
        ("PART-PORT-01", "port_kind"): {"face", "hole", "shaft", "keepout"},
        ("ASM-CLR-01", "pair_class"): {"static", "moving", "pcb", "machined"},
        ("FAST-EDGE-01", "edge_class"): {"fdm", "steel", "other"},
        ("FDM-TEXT-01", "text_kind"): {"embossed", "engraved"},
    }
    for (rid, inp), vals in emitted.items():
        allowed = set(prod_rules[rid].enums[inp])
        assert vals <= allowed, (rid, inp, vals - allowed)


def test_insert_check_supplies_every_input_of_its_row(prod_rules, part_ctx, run_rules):
    """FDM-INS-01's WARN branch reads insert_od: a port that passes the ERROR test must reach a verdict, not a
    'missing input' CHECK-FAIL."""
    from cadforge.tests.checks.test_checks_units import INS_PORT, insert_part
    rep = run_rules(part_ctx(insert_part(od=7.2), ports=INS_PORT), "FDM-INS-01")
    assert sev(rep, "FDM-INS-01") == ["WARN"]
    assert set(prod_rules["FDM-INS-01"].inputs) <= set(_f(rep, "FDM-INS-01")[0].measured)


# =============================================================================================== FDM-INS-01
def two_inserts(hole0=4.0, od=7.8):
    s = fuse(box(-20, 20, -10, 10, 0, 2), cyl(od / 2, 2, 10, -10, 0), cyl(od / 2, 2, 10, 10, 0))
    return s.cut(cyl(hole0 / 2, 3.3, 11, -10, 0)).cut(cyl(2.0, 3.3, 11, 10, 0)).clean()


def test_one_ports_check_fail_keeps_the_other_ports_error(part_ctx, run_rules):
    """E4-M02 shape: the 3.6 hole is an ERROR even when ANOTHER insert port cannot be evaluated."""
    ports = {"bad": port("hole_insert", (-10, 0, 10), (0, 0, 1), insert="CNCK-M3x5.7"),
             "odd": port("hole_insert", (10, 0, 10), (0, 0, 1), insert="CNCK-M3x9.9")}     # no such insert
    rep = run_rules(part_ctx(two_inserts(hole0=3.6), ports=ports), "FDM-INS-01")
    f = _f(rep, "FDM-INS-01")
    assert [x.severity for x in f] == [Severity.ERROR] and "bad" in f[0].targets
    assert any("FDM-INS-01" in c and "odd" in c for c in rep.check_fail)
    assert not rep.is_clean


def test_short_insert_has_no_tabulated_od(part_ctx, run_rules):
    """CAD_RULES §12.3 gives only the M3x5.7 OD: the short M3x3.0 insert gets insert_od None (no WARN from it)."""
    s = fuse(box(-10, 10, -10, 10, 0, 2), cyl(3.6, 2, 10)).cut(cyl(2.0, 6.0, 11)).clean()       # depth 4 = 3 + 1
    rep = run_rules(part_ctx(s, ports={"i": port("hole_insert", (0, 0, 10), (0, 0, 1), insert="CNCK-M3x3.0")}),
                    "FDM-INS-01")
    assert sev(rep, "FDM-INS-01") == []


def test_insert_od_lookup_agrees_with_the_transcription():
    from cadforge.checks.refs import tables_ref as T
    from cadforge.tables import lookup_standard
    assert lookup_standard("heat_set_insert", "M3:od").values["od"] == T.lookup("heat_set_insert", "M3:od")["od"]
    assert lookup_standard("heat_set_insert", "M3:od").conf.value == "U"
    for size in ("M2", "M4"):
        with pytest.raises(KeyError):
            lookup_standard("heat_set_insert", f"{size}:od")
        with pytest.raises(KeyError):
            T.lookup("heat_set_insert", f"{size}:od")


# =============================================================================================== FAST-ENG-01 tapped
def tapped_stack(length, prod_profile):
    """A printed plate (6 mm) screwed with ISO4762-M4 into a CNC aluminium base, tapped M4 x 13 (D - P = 3.3)."""
    base = box(-20, 20, -20, 20, 0, 15).cut(cyl(3.3 / 2, 2, 16)).clean()
    plate = box(-20, 20, -20, 20, 0, 6).cut(cyl(4.5 / 2, -1, 7)).clean()
    c = {"base": contract("base", (-20, -20, 0), (20, 20, 15),
                          {"top": port("face", (0, 0, 15), (0, 0, 1)),
                           "t0": port("hole_tap", (0, 0, 15), (0, 0, 1), thread="M4", depth=13.0)},
                          process="cnc", material="aluminium 6061", dfma=(False, True, False)),
         "plate": contract("plate", (-20, -20, 0), (20, 20, 6),
                           {"bottom": port("face", (0, 0, 0), (0, 0, -1)),
                            "f0": port("hole_clear", (0, 0, 6), (0, 0, 1), thread="M4", series="medium")})}
    nd = node("tap", ["base", "plate"], [{"id": "m", "type": "face_to_face", "a": "base.top", "b": "plate.bottom"}],
              ground="base", order=["base", "plate", "f0"], insertion={"plate": [0, 0, -1]},
              fasteners=[{"id": "f0", "spec": "ISO4762-M4", "head_on": "plate.f0", "thread_in": "base.t0",
                          "length": length}])
    pl = {"base": np.eye(4), "plate": G.translation((0, 0, 15))}
    return AsmContext(node=nd, contracts=c, solids={"base": base, "plate": G.move(plate, pl["plate"])},
                      placements={k: v.tolist() for k, v in pl.items()}, profile=prod_profile)


@pytest.mark.parametrize("length,want", [(16.0, []), (10.0, ["ERROR"])])
def test_tapped_stack_engagement_is_evaluated(prod_rules, prod_profile, length, want):
    """engagement = L - grip 6 vs 2 d = 8 in aluminium: M4x16 passes, M4x10 (4 mm) is an ERROR (E2-M05)."""
    rep = run_asm_checks(tapped_stack(length, prod_profile), prod_rules, only={"FAST-ENG-01", "ASM-FAST-01"})
    assert sev(rep, "FAST-ENG-01") == want and sev(rep, "ASM-FAST-01") == want
    if want:
        assert _f(rep, "FAST-ENG-01")[0].measured["hole_kind"] == "tapped"
        assert _f(rep, "FAST-ENG-01")[0].measured["engagement"] == pytest.approx(4.0, abs=1e-6)


# =============================================================================================== FDM-WALL-01 / CNC
def plate_with_pocket(size, pocket, t=3.0, floor=0.5):
    c = size / 2
    return cut(box(0, size, 0, size, 0, t), box(c - pocket / 2, c + pocket / 2, c - pocket / 2, c + pocket / 2,
                                                floor, t + 1))


@pytest.mark.parametrize("size,pocket", [(60, 10), (150, 10), (250, 10), (250, 20), (250, 5)])
def test_thin_region_is_found_on_a_bed_sized_plate(part_ctx, run_rules, size, pocket):
    """The 0.5 mm floor of a pocket is an ERROR at any part size up to the 256 mm bed: the sampling is allocated per
    B-rep face and the cluster radius follows the local sample spacing (was: silent pass at 250 mm)."""
    rep = run_rules(part_ctx(plate_with_pocket(size, pocket)), "FDM-WALL-01")
    assert sev(rep, "FDM-WALL-01") == ["ERROR"]
    assert _f(rep, "FDM-WALL-01")[0].measured["t_mm"] == pytest.approx(0.5, abs=0.02)


def test_plain_bed_sized_plate_is_clean(part_ctx, run_rules):
    assert sev(run_rules(part_ctx(box(0, 250, 0, 250, 0, 3)), "FDM-WALL-01"), "FDM-WALL-01") == []


def test_hard_minimum_region_inside_a_warn_wall_is_an_error(part_ctx, run_rules):
    """A 0.5 mm pocket floor in a 1.15 mm plate: >= 5 samples below 0.8 are their own ERROR cluster (not the median
    of the whole sub-1.2 plate), and the plate itself is a WARN."""
    rep = run_rules(part_ctx(plate_with_pocket(40, 10, t=1.15)), "FDM-WALL-01")
    assert sev(rep, "FDM-WALL-01") == ["ERROR", "WARN"]
    err = next(f for f in _f(rep, "FDM-WALL-01") if f.severity is Severity.ERROR)
    warn = next(f for f in _f(rep, "FDM-WALL-01") if f.severity is Severity.WARN)
    assert err.measured["t_mm"] == pytest.approx(0.5, abs=0.02)
    assert warn.measured["t_mm"] == pytest.approx(1.15, abs=0.02)


def test_cnc_thin_floor_on_a_large_metal_plate(part_ctx, run_rules):
    rep = run_rules(part_ctx(plate_with_pocket(250, 10, floor=0.4), process="cnc", material="aluminium 6061"),
                    "CNC-WALL-01")
    assert sev(rep, "CNC-WALL-01") == ["ERROR"]


# =============================================================================================== PART-PORT-01 face
def l_part():
    return fuse(box(-20, 20, -10, 10, 0, 5), box(-20, 0, -10, 10, 5, 10))      # z = 10 top only over x <= 0


@pytest.mark.parametrize("origin,want", [((15, 0, 10), ["ERROR"]), ((-10, 0, 10), []), ((10, 0, 5), [])])
def test_face_port_needs_a_face_at_its_origin(part_ctx, run_rules, origin, want):
    rep = run_rules(part_ctx(l_part(), ports={"f": port("face", origin, (0, 0, 1))}), "PART-PORT-01")
    assert sev(rep, "PART-PORT-01") == want


def test_face_port_seat_around_a_hole_and_on_a_boss_datum(part_ctx, run_rules):
    """A seat around a clearance hole (origin in the hole: E1) and a datum on 4 boss tops (origin between them:
    the HARNESS_DESIGN §3.3.4 pcb_seat) are supported; a point beyond the bosses' hull is not."""
    holed = box(-10, 10, -10, 10, 0, 5).cut(cyl(1.7, -1, 6)).clean()
    assert sev(run_rules(part_ctx(holed, ports={"m": port("face", (0, 0, 5), (0, 0, 1))}), "PART-PORT-01"),
               "PART-PORT-01") == []
    bosses = fuse(box(-30, 30, -20, 20, 0, 2), *[cyl(3.9, 2, 10, x, y) for x in (-26, 26) for y in (-16, 16)])
    ok = run_rules(part_ctx(bosses, ports={"seat": port("face", (0, 0, 10), (0, 0, 1))}), "PART-PORT-01")
    out = run_rules(part_ctx(bosses, ports={"seat": port("face", (0, 25, 10), (0, 0, 1))}), "PART-PORT-01")
    assert sev(ok, "PART-PORT-01") == [] and sev(out, "PART-PORT-01") == ["ERROR"]


# =============================================================================================== hole compensation
@pytest.mark.parametrize("d,want", [(3.6, []), (3.4, ["ERROR"])])
def test_clearance_hole_expectation_is_shared(part_ctx, prod_rules, prod_profile, d, want):
    """With hole_comp_radius 0.1 the FDM clearance hole is ISO 273 3.4 + 0.2 = 3.6 for BOTH FAST-CLR-01 and
    PART-PORT-01 (features.py stamps the same): 3.6 passes both, 3.4 fails both."""
    prof = copy.deepcopy(prod_profile)
    prof["hole_comp_radius"] = 0.1
    s = box(-10, 10, -10, 10, 0, 5).cut(cyl(d / 2, -1, 6)).clean()
    ctx = part_ctx(s, ports={"h": port("hole_clear", (0, 0, 5), (0, 0, 1), thread="M3", series="medium")})
    ctx.profile = prof
    rep = run_part_checks(ctx, prod_rules, only={"FAST-CLR-01", "PART-PORT-01"})
    assert sev(rep, "FAST-CLR-01") == want and sev(rep, "PART-PORT-01") == want
    if want:
        assert "comp 0.2 = 3.6" in _f(rep, "FAST-CLR-01")[0].msg


# =============================================================================================== PART-SPEC-02
def shell(lip=True):
    s = cut(box(-30, 30, -20, 20, 0, 20), box(-27, 27, -17, 17, 2, 21))
    if lip:
        s = s.fuse(cut(box(-27, 27, -17, 17, 20, 23), box(-25, 25, -15, 15, 19, 24))).clean()
    return s


@pytest.mark.parametrize("lip,want", [(True, []), (False, ["ERROR"])])
def test_lip_is_counted_from_geometry_not_from_its_port(part_ctx, run_rules, lip, want):
    """features_required lip x1 with the lip port still declared: deleting the lip is an ERROR even when min_fill
    (0.85) does not catch the lower part."""
    ctx = part_ctx(shell(lip), env=((-30, -20, 0), (30, 20, 23)), ports={"lip": port("lip", (0, 0, 20), (0, 0, 1))},
                   features_required=[{"kind": "lip", "count": 1}], min_fill=[0.85, 0.85, 0.85])
    assert sev(run_rules(ctx, "PART-SPEC-02"), "PART-SPEC-02") == want


def test_stamped_port_holes_are_not_body_features(part_ctx, run_rules, prod_profile):
    """Production: features.py stamps two insert holes; features_required hole x2 is NOT satisfied by them."""
    from cadforge import features
    ports = {f"i{k}": port("hole_insert", (x, 0, 10), (0, 0, 1), insert="CNCK-M3x5.7")
             for k, x in enumerate((-10, 10))}
    for body_holes, want in ((0, ["ERROR"]), (2, [])):
        body = box(-20, 20, -10, 10, 0, 10)
        for x in (-15, 15)[:body_holes]:
            body = body.cut(cyl(1.5, -1, 11, x, 5))
        ctx = part_ctx(body, ports=ports, features_required=[{"kind": "hole", "count": 2}])
        stamped, tags = features.stamp_features(body, ctx.contract, {}, prod_profile)
        ctx.shape, ctx.tags = G.as_cq(stamped), tags
        assert sev(run_rules(ctx, "PART-SPEC-02"), "PART-SPEC-02") == want, body_holes


def test_counterbore_and_its_clearance_hole_are_one_hole(part_ctx, run_rules):
    s = box(-20, 20, -10, 10, 0, 10)
    for x in (-10, 10):
        s = s.cut(cyl(3.25, 6.6, 11, x, 0)).cut(cyl(1.7, -1, 6.61, x, 0))
    s = s.clean()
    for n, want in ((2, []), (4, ["ERROR"])):
        rep = run_rules(part_ctx(s, features_required=[{"kind": "hole", "count": n}]), "PART-SPEC-02")
        assert sev(rep, "PART-SPEC-02") == want, n


def test_uncountable_kind_is_check_fail_and_keeps_other_findings(part_ctx, run_rules):
    ctx = part_ctx(box(0, 10, 0, 10, 0, 10), features_required=[{"kind": "rib", "count": 1},
                                                                {"kind": "hole", "count": 1}])
    rep = run_rules(ctx, "PART-SPEC-02")
    assert any("PART-SPEC-02" in c and "rib" in c for c in rep.check_fail)
    assert [f.severity for f in _f(rep, "PART-SPEC-02")] == [Severity.ERROR]       # the hole count still reported


# =============================================================================================== FDM-SNAP-01
def test_missing_snap_hook_is_an_error_and_is_not_counted(part_ctx, run_rules):
    p = {"hook": port("snap_hook", (0, 0, 5), (0, 0, 1), snap={"l": 10.0, "h": 2.0, "y": 1.0})}
    ctx = part_ctx(box(-5, 5, -5, 5, 0, 5), ports=p, material="PC", features_required=[{"kind": "snap_hook",
                                                                                         "count": 1}])
    rep = run_rules(ctx, "FDM-SNAP-01", "PART-SPEC-02")
    assert sev(rep, "FDM-SNAP-01") == ["ERROR"] and "no snap hook" in _f(rep, "FDM-SNAP-01")[0].msg
    assert sev(rep, "PART-SPEC-02") == ["ERROR"]


def test_snap_hook_geometry_must_match_the_contract(part_ctx, run_rules):
    from cadforge.tests.checks.test_checks_units import hook_part
    p = {"hook": port("snap_hook", (0, 0, 5), (0, 0, 1), snap={"l": 10.0, "h": 2.0, "y": 0.5})}
    good = run_rules(part_ctx(hook_part(), ports=p, material="PC"), "FDM-SNAP-01")
    short = run_rules(part_ctx(hook_part(l=6.0), ports=p, material="PC"), "FDM-SNAP-01")
    thick = run_rules(part_ctx(hook_part(h=3.0), ports=p, material="PC"), "FDM-SNAP-01")
    assert sev(good, "FDM-SNAP-01") == ["INFO"]
    for rep in (short, thick):
        assert "ERROR" in sev(rep, "FDM-SNAP-01")
        assert any("differs from the contract" in f.msg for f in _f(rep, "FDM-SNAP-01"))
    # strain from the MEASURED beam: l 6 -> 1.5 * 2 * 0.5 / 36
    info = next(f for f in _f(short, "FDM-SNAP-01") if "strain" in f.measured)
    assert info.measured["strain"] == pytest.approx(1.5 * 2.0 * 0.5 / 36.0, abs=1e-4)


def test_snap_beam_merged_into_a_wall_is_not_a_hook(part_ctx, run_rules):
    """A 'hook' that is a 10 mm wall reads a 10 mm chord, not h 2: a geometry ERROR (and its real strain)."""
    s = fuse(box(-5, 5, -5, 5, 0, 5), box(-1, 1, -2, 2, 5, 15), box(-5, -1, -2, 2, 5, 15), box(1, 5, -2, 2, 5, 15))
    p = {"hook": port("snap_hook", (0, 0, 5), (0, 0, 1), snap={"l": 10.0, "h": 2.0, "y": 0.5})}
    rep = run_rules(part_ctx(s, ports=p, material="PC"), "FDM-SNAP-01")
    assert "ERROR" in sev(rep, "FDM-SNAP-01")
    assert any("thickness 10.000" in f.msg for f in _f(rep, "FDM-SNAP-01"))


def test_snap_hook_without_room_to_deflect(part_ctx, run_rules):
    """Walls 0.3 mm away on both sides of the beam leave no room for y = 0.5."""
    from cadforge.tests.checks.test_checks_units import hook_part
    s = fuse(hook_part(), box(1.3, 5, -2, 2, 5, 15), box(-5, -1.3, -2, 2, 5, 15))
    p = {"hook": port("snap_hook", (0, 0, 5), (0, 0, 1), snap={"l": 10.0, "h": 2.0, "y": 0.5})}
    rep = run_rules(part_ctx(s, ports=p, material="PC"), "FDM-SNAP-01")
    assert "ERROR" in sev(rep, "FDM-SNAP-01")
    assert any("room to deflect 0.300" in f.msg for f in _f(rep, "FDM-SNAP-01"))


# =============================================================================================== ASM-COAX-01
def test_fixed_reference_hole_far_off_its_port_is_not_read_as_coaxial(prod_rules):
    """E2 with the NEMA17 stand-in's tapped hole 0 moved 3 mm: no cylinder within the 2 mm search -> the axis is
    unknown -> infinite offset (ERROR), never the declared port axis."""
    from cadforge.checks import asm as A
    from cadforge.checks.refs import refs_more as M
    r = M.e2()
    m = fuse(box(-21.15, 21.15, -21.15, 21.15, -40, 0), cyl(11.0, 0, 2.0), cyl(2.5, 0, 24.0))
    for i, (x, y) in enumerate(M.E2_M3):
        m = m.cut(cyl(M.M3["tap"] / 2, -4.5, 0.5, x + (3.0 if i == 0 else 0.0), y))
    r.shapes["motor"] = m.clean()
    actx = r.asm_ctx()
    off, ang, _at, how = A.coax_measure(actx, "bracket.mh0", "motor.m3_0")
    assert math.isinf(off) and "no hole cylinder" in how
    rep = run_asm_checks(actx, prod_rules, only={"ASM-COAX-01"})
    bad = [f for f in _f(rep, "ASM-COAX-01") if "c_m0" in f.targets]
    assert sev(rep, "ASM-COAX-01") == ["ERROR"] and bad


# =============================================================================================== local fit
def _lf(ctx, prod_rules):
    return run_part_checks(ctx, prod_rules, only={"ASM-INT-01", "ASM-CONTACT-01", "ASM-CLR-01", "ASM-COAX-01"})


def _T(x=0.0, y=0.0, z=0.0):
    return G.translation((x, y, z)).tolist()


@pytest.mark.parametrize("gap,contact,clr", [(0.0, ["ERROR"], []), (0.05, [], ["ERROR"]), (0.5, [], [])])
def test_local_fit_undeclared_contact_and_clearance(part_ctx, prod_rules, gap, contact, clr):
    """A stub beside the part where the part has no port: touching is an undeclared contact, 0.05 mm is under the
    static clearance 0.3, 0.5 mm is fine."""
    ctx = part_ctx(box(0, 10, 0, 10, 0, 10))
    ctx.stubs = {"stub:lid": (box(0, 4, 0, 4, 0, 4), _T(x=10 + gap))}
    rep = _lf(ctx, prod_rules)
    assert sev(rep, "ASM-CONTACT-01") == contact and sev(rep, "ASM-CLR-01") == clr and sev(rep, "ASM-INT-01") == []
    for f in _f(rep, "ASM-CONTACT-01") + _f(rep, "ASM-CLR-01"):
        assert f.level.value == "part" and "stub:lid" in f.targets


def test_local_fit_contact_on_a_declared_face_port_is_allowed(part_ctx, prod_rules):
    ctx = part_ctx(box(0, 10, 0, 10, 0, 10), ports={"side": port("face", (10, 5, 5), (1, 0, 0), x=(0, 1, 0))})
    ctx.stubs = {"stub:lid": (box(0, 1, -5, 15, -5, 15), _T(x=10))}       # 1 mm face plate, bigger than the face
    rep = _lf(ctx, prod_rules)
    assert sev(rep, "ASM-CONTACT-01") == [] and sev(rep, "ASM-CLR-01") == []


def test_local_fit_screw_proxy_in_a_clearance_hole_is_declared(part_ctx, prod_rules):
    """M3 head (dk 5.5 x 3) on the top face, d3 shank in the 3.4 hole (0.2 radial gap) - the hole port's zone."""
    s = box(-10, 10, -10, 10, 0, 5).cut(cyl(1.7, -1, 6)).clean()
    screw = fuse(cyl(2.75, 5, 8), cyl(1.5, -5, 5))
    ctx = part_ctx(s, ports={"h": port("hole_clear", (0, 0, 5), (0, 0, 1), thread="M3", series="medium")})
    ctx.stubs = {"stub:f1": (screw, None)}
    rep = _lf(ctx, prod_rules)
    assert sev(rep, "ASM-CONTACT-01") == [] and sev(rep, "ASM-CLR-01") == [] and sev(rep, "ASM-COAX-01") == []
    # the same screw 0.3 off the hole axis: the part's hole and the proxy are not coaxial
    ctx2 = part_ctx(s, ports={"h": port("hole_clear", (0, 0, 5), (0, 0, 1), thread="M3", series="medium")})
    ctx2.stubs = {"stub:f1": (screw, _T(x=0.15))}
    assert sev(_lf(ctx2, prod_rules), "ASM-COAX-01") == ["ERROR"]


def test_local_fit_keepout_stub_is_only_an_overlap_check(part_ctx, prod_rules):
    ctx = part_ctx(box(0, 10, 0, 10, 0, 10))
    ctx.stubs = {"stub:pcb": (box(0, 4, 0, 4, 0, 4), _T(x=10))}
    ctx.stub_meta = {"stub:pcb": {"keepout": True}}
    rep = _lf(ctx, prod_rules)
    assert sev(rep, "ASM-CONTACT-01") == [] and sev(rep, "ASM-CLR-01") == []


# =============================================================================================== ligament
@pytest.mark.parametrize("wall,want", [(1.57, ["ERROR"]), (1.95, [])])
def test_ligament_to_a_wall_between_two_coarse_rays(part_ctx, run_rules, wall, want):
    """The outer face's normal sits 7.5 deg off the nearest of the 24 coarse rays: the refined search reads the
    exact 1.57 (the coarse minimum read 1.6008 and let the ERROR through)."""
    cutter = cq.Solid.makeBox(40, 80, 30, pnt=cq.Vector(2.0 + wall, -40, -10)).rotate(
        cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 7.5)
    s = box(-20, 20, -20, 20, 0, 10).cut(cutter).cut(cyl(2.0, 3.3, 11)).clean()
    rep = run_rules(part_ctx(s, ports={"i": port("hole_insert", (0, 0, 10), (0, 0, 1), insert="CNCK-M3x5.7")}),
                    "FDM-INS-01")
    assert sev(rep, "FDM-INS-01") == want
    if want:
        assert _f(rep, "FDM-INS-01")[0].measured["ligament"] == pytest.approx(wall, abs=1e-4)


# =============================================================================================== EXP-STEP-01
def test_leaf_turned_about_its_own_centroid_is_a_placement_error(prod_rules):
    from cadforge.checks import ExportContext, run_export_checks
    from cadforge.checks.refs import refs as R
    asm = R.e1().asm_ctx()
    back = {f"e1/{n}": G.move(s, np.eye(4)) for n, s in asm.solids.items()}
    k = "e1/top"
    back[k] = G.move(back[k], G.rot_about(G.centroid(back[k]), (0, 0, 1), 90))
    rows = {k_: v for k_, v in prod_rules.items() if k_ in ("EXP-STEP-01", "ASM-INT-01", "ASM-CONTACT-01",
                                                            "ASM-CLR-01")}
    rep = run_export_checks(ExportContext(asm=asm, reimported=back), rows)
    f = [x for x in rep.findings if x.rule == "EXP-STEP-01"]
    assert f and f[0].severity is Severity.ERROR and f[0].measured["max_placement_err"] >= 9.9
