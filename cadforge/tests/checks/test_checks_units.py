"""Per-rule fixtures on the production rule rows: each rule has a passing and a failing part, and the numbers the
research reproduced (CAD_RULES §15) come out exactly. Geometry is built here by hand; nothing comes from an LLM."""
from __future__ import annotations

import copy
import math

import cadquery as cq
import numpy as np
import pytest

from forge_interfaces.cad import NodeSpec
from forge_interfaces.findings import Severity

from cadforge.checks import AsmContext, run_asm_checks
from cadforge.checks import geom as G
from cadforge.checks.refs.refs import box, cyl, fuse, port, prism_xz, prism_yz


def _f(rep, rule):
    return [f for f in rep.findings if f.rule == rule]


def sev(rep, rule):
    """Severities of a rule's findings, e.g. ['ERROR']. A CHECK-FAIL of that rule fails the test: a check that could
    not evaluate has no findings, and [] must never read as 'clean'."""
    cf = [c for c in rep.check_fail if c.startswith(rule)]
    assert not cf, f"{rule} CHECK-FAIL: {cf}"
    return sorted(f.severity.value for f in _f(rep, rule))


def wedge(theta, h=10.0):
    dx = h * math.tan(math.radians(theta))
    return cq.Workplane("XZ").polyline([(0, 0), (10, 0), (10 + dx, h), (0, h)]).close().extrude(-10).val()


# --------------------------------------------------------------------------------------------- FDM-OVH-01
@pytest.mark.parametrize("theta,flag", [(30, False), (44.9, False), (45, False), (45.5, True), (60, True)])
def test_overhang_minus_sin_formula_on_solids(part_ctx, run_rules, theta, flag):
    """CAD_RULES §15 C0: at max 45 deg only faces steeper than 45 from vertical fail (-sin, not -cos)."""
    rep = run_rules(part_ctx(wedge(theta)), "FDM-OVH-01")
    assert bool(_f(rep, "FDM-OVH-01")) is flag


def test_overhang_follows_the_profile_limit(part_ctx, run_rules, prod_profile):
    prof = copy.deepcopy(prod_profile)
    prof["overhang_max_deg"] = 60
    ok, bad = part_ctx(wedge(60)), part_ctx(wedge(62))
    ok.profile = bad.profile = prof
    assert not _f(run_rules(ok, "FDM-OVH-01"), "FDM-OVH-01")
    assert _f(run_rules(bad, "FDM-OVH-01"), "FDM-OVH-01")


def test_negative_control_8mm_lip_is_240_mm2(part_ctx, run_rules):
    lip = fuse(box(-15, 15, -10, 10, 0, 10), box(-15, 15, 10, 18, 8, 10))
    f = _f(run_rules(part_ctx(lip), "FDM-OVH-01"), "FDM-OVH-01")
    assert len(f) == 1 and f[0].severity is Severity.ERROR
    assert f[0].measured["area_mm2"] == pytest.approx(240.0, abs=1e-6)


def test_cantilever_ceiling_supported_on_two_adjacent_sides_is_overhang(part_ctx, run_rules):
    s = fuse(box(0, 20, 0, 3, 0, 10), box(0, 3, 0, 20, 0, 10), box(0, 20, 0, 20, 8, 10))    # L walls + roof
    rep = run_rules(part_ctx(s), "FDM-OVH-01", "FDM-BRG-01")
    assert _f(rep, "FDM-OVH-01") and not _f(rep, "FDM-BRG-01")


def test_horizontal_hole_roof_is_not_an_overhang(part_ctx, run_rules):
    s = cut_x_hole(box(-10, 10, -10, 10, 0, 20), 3.4, z=10)
    assert not _f(run_rules(part_ctx(s), "FDM-OVH-01"), "FDM-OVH-01")


# --------------------------------------------------------------------------------------------- FDM-BRG-01
def bridge_part(span):
    return fuse(box(-30, 30, -10, 10, 0, 2), box(0, 3, -4, 4, 2, 10), box(3 + span, 6 + span, -4, 4, 2, 10),
                box(0, 6 + span, -4, 4, 7, 10))


@pytest.mark.parametrize("span,want", [(5, []), (7, ["WARN"]), (10, ["WARN"]), (12, ["ERROR"])])
def test_bridge_span_bands(part_ctx, run_rules, span, want):
    rep = run_rules(part_ctx(bridge_part(span)), "FDM-BRG-01", "FDM-OVH-01")
    assert sev(rep, "FDM-BRG-01") == want and not _f(rep, "FDM-OVH-01")
    for f in _f(rep, "FDM-BRG-01"):
        assert f.measured["span_mm"] == pytest.approx(span, abs=0.01)


def test_bridge_supported_on_short_sides_reads_the_long_span(part_ctx, run_rules):
    """A 20 x 8 roof held on its two 8 mm ends spans 20 (the inscribed circle would say 8)."""
    s = fuse(box(-20, 20, -10, 10, 0, 2), box(-13, -10, -4, 4, 2, 10), box(10, 13, -4, 4, 2, 10),
             box(-13, 13, -4, 4, 7, 10))
    f = _f(run_rules(part_ctx(s), "FDM-BRG-01"), "FDM-BRG-01")
    assert f and f[0].measured["span_mm"] == pytest.approx(20.0, abs=0.01) and f[0].severity is Severity.ERROR


# --------------------------------------------------------------------------------------------- holes / pins / walls
def test_negative_control_hole_1_5_and_fin_0_6(part_ctx, run_rules):
    hole = cq.Workplane("XY").box(30, 20, 10, centered=(True, True, False)).cut(
        cq.Workplane("XY").center(10, 0).circle(0.75).extrude(10)).val()
    fin = fuse(box(-15, 15, -10, 10, 0, 10), box(-0.3, 0.3, -5, 5, 10, 16))
    h = run_rules(part_ctx(hole), "FDM-HOLE-01")
    w = run_rules(part_ctx(fin), "FDM-WALL-01", "FDM-FEAT-01")
    assert sev(h, "FDM-HOLE-01") == ["ERROR"] and _f(h, "FDM-HOLE-01")[0].measured["d"] == pytest.approx(1.5)
    assert sev(w, "FDM-WALL-01") == ["ERROR"] and _f(w, "FDM-WALL-01")[0].measured["t_mm"] == pytest.approx(0.6, abs=0.02)
    assert sev(w, "FDM-FEAT-01") == ["WARN"]


@pytest.mark.parametrize("t,want", [(0.6, ["ERROR"]), (1.0, ["WARN"]), (1.5, [])])
def test_wall_bands(part_ctx, run_rules, t, want):
    s = cut(box(-20, 20, -20, 20, 0, 15), box(-20 + t, 20 - t, -20 + t, 20 - t, t, 16))       # open box, wall t
    assert sev(run_rules(part_ctx(s), "FDM-WALL-01"), "FDM-WALL-01") == want


def cut(s, *tools):
    for t in tools:
        s = s.cut(t)
    return s.clean()


def cut_x_hole(s, d, z=10.0, teardrop=False):
    r = d / 2
    s = s.cut(cyl(r, -20, 20, 0, z, axis="x"))
    if teardrop:
        k = r * math.sqrt(0.5)
        s = s.cut(prism_yz([(-k, z + k), (0, z + r * math.sqrt(2)), (k, z + k), (0, z)], -20, 20))
    return s.clean()


@pytest.mark.parametrize("d,td,want", [(5.0, False, []), (6.0, False, ["WARN"]), (9.0, False, ["ERROR"]),
                                       (9.0, True, [])])
def test_horizontal_holes_and_teardrop(part_ctx, run_rules, d, td, want):
    s = cut_x_hole(box(-10, 10, -10, 10, 0, 20), d, teardrop=td)
    assert sev(run_rules(part_ctx(s), "FDM-HOLE-02"), "FDM-HOLE-02") == want


@pytest.mark.parametrize("d,want", [(1.5, ["ERROR"]), (2.5, ["WARN"]), (4.0, [])])
def test_pin_bands(part_ctx, run_rules, d, want):
    s = fuse(box(-10, 10, -10, 10, 0, 3), cyl(d / 2, 3, 10))
    assert sev(run_rules(part_ctx(s), "FDM-PIN-01"), "FDM-PIN-01") == want


# --------------------------------------------------------------------------------------------- inserts / fasteners
def insert_part(od=7.8, hole=4.0, depth=6.7):
    """Boss OD 7.8 = the real M3x5.7 insert OD 4.6 (CAD_RULES §12.3, U) + 2 x min_wall 1.6 (cnck)."""
    s = fuse(box(-10, 10, -10, 10, 0, 2), cyl(od / 2, 2, 10))
    return s.cut(cyl(hole / 2, 10 - depth, 11)).clean()


INS_PORT = {"ins": port("hole_insert", (0, 0, 10), (0, 0, 1), insert="CNCK-M3x5.7", boss="auto")}


@pytest.mark.parametrize("kw,want", [({}, []), ({"hole": 3.6}, ["ERROR"]), ({"od": 6.8}, ["ERROR"]),
                                     ({"od": 7.2}, ["WARN"]), ({"depth": 6.0}, ["WARN"])])
def test_insert_hole_wall_depth(part_ctx, run_rules, kw, want):
    """od 7.2 = hole + 2 x min_wall passes the §4 hole-wall ERROR but leaves (7.2 - 4.6) / 2 = 1.3 < 1.6 around the
    real insert OD: the §12.3 / §13 boss-wall WARN (insert_od is U, so never an ERROR)."""
    rep = run_rules(part_ctx(insert_part(**kw), ports=INS_PORT), "FDM-INS-01")
    assert sev(rep, "FDM-INS-01") == want
    if kw.get("depth") or kw.get("od") == 7.2:
        assert _f(rep, "FDM-INS-01")[0].conf.value == "U"                # depth margin / insert OD are U
    if kw.get("od") == 7.2:
        assert _f(rep, "FDM-INS-01")[0].measured["insert_od"] == pytest.approx(4.6)


@pytest.mark.parametrize("od,want", [(7.8, []), (7.2, []), (6.8, ["ERROR"])])
def test_boss_od(part_ctx, run_rules, od, want):
    rep = run_rules(part_ctx(insert_part(od=od), ports=INS_PORT), "FAST-BOSS-01")
    assert sev(rep, "FAST-BOSS-01") == want


def cbore_part(d=6.5, depth=3.4, hole=3.4):
    s = box(-10, 10, -10, 10, 0, 10)
    return s.cut(cyl(d / 2, 10 - depth, 11)).cut(cyl(hole / 2, -1, 10 - depth + 0.01)).clean()


CB_PORT = {"cb": port("cbore", (0, 0, 10), (0, 0, 1), thread="M3", series="medium")}


@pytest.mark.parametrize("kw,cb,clr", [({}, [], []), ({"depth": 3.0}, ["ERROR"], []), ({"d": 6.0}, ["ERROR"], []),
                                       ({"hole": 3.1}, [], ["ERROR"])])
def test_counterbore_and_its_clearance_hole(part_ctx, run_rules, kw, cb, clr):
    rep = run_rules(part_ctx(cbore_part(**kw), ports=CB_PORT), "FAST-CBORE-01", "FAST-CLR-01", "PART-PORT-01")
    assert sev(rep, "FAST-CBORE-01") == cb and sev(rep, "FAST-CLR-01") == clr
    assert bool(_f(rep, "PART-PORT-01")) is bool(clr)


def hex_pocket(af, depth=2.4):
    s = box(-10, 10, -10, 10, 0, 8)
    hexa = cq.Workplane("XY").workplane(offset=8 - depth).polygon(6, af / math.cos(math.pi / 6)).extrude(depth + 1)
    return s.cut(hexa.val()).cut(cyl(1.7, -1, 9)).clean()


NUT_PORT = {"nut": port("nut_trap", (0, 0, 8), (0, 0, 1), thread="M3")}


@pytest.mark.parametrize("af,depth,want", [(5.7, 2.4, []), (5.5, 2.4, ["ERROR"]), (5.7, 2.0, ["ERROR"])])
def test_nut_trap_across_flats_and_depth(part_ctx, run_rules, af, depth, want):
    """AF = s + 2 x tight gap = 5.5 + 0.2 (ISO 4032 M3 s 5.5, m 2.4)."""
    rep = run_rules(part_ctx(hex_pocket(af, depth), ports=NUT_PORT), "FAST-NUT-01")
    assert sev(rep, "FAST-NUT-01") == want


@pytest.mark.parametrize("d,want", [(2.4, []), (2.7, ["ERROR"])])
def test_self_tap_pilot(part_ctx, run_rules, d, want):
    s = box(-10, 10, -10, 10, 0, 10).cut(cyl(d / 2, 2, 11)).clean()
    rep = run_rules(part_ctx(s, ports={"st": port("hole_selftap", (0, 0, 10), (0, 0, 1), thread="M3")}),
                    "FAST-SELFTAP-01")
    assert sev(rep, "FAST-SELFTAP-01") == want


def test_countersink_is_warn_only(part_ctx, run_rules):
    rep = run_rules(part_ctx(box(-5, 5, -5, 5, 0, 5), ports={"c": port("csk", (0, 0, 5), (0, 0, 1), thread="M3")}),
                    "FAST-CSK-01")
    assert sev(rep, "FAST-CSK-01") == ["WARN"]


def test_edge_distance_fdm(part_ctx, run_rules):
    s = box(0, 20, 0, 10, 0, 5).cut(cyl(1.7, -1, 6, 2.2, 5)).clean()           # 0.5 ligament to x = 0
    rep = run_rules(part_ctx(s, ports={"h": port("hole_clear", (2.2, 5, 5), (0, 0, 1), thread="M3",
                                                 series="medium")}), "FAST-EDGE-01")
    assert sev(rep, "FAST-EDGE-01") == ["ERROR"]
    assert _f(rep, "FAST-EDGE-01")[0].measured["ligament"] == pytest.approx(0.5, abs=1e-5)


# --------------------------------------------------------------------------------------------- snap / bed / base
def hook_part(l=10.0, h=2.0):
    """A base with a free cantilever: root centre (0, 0, 5), beam along +z, thickness h along x, width 4."""
    return fuse(box(-5, 5, -5, 5, 0, 5), box(-h / 2, h / 2, -2, 2, 5, 5 + l))


@pytest.mark.parametrize("mat,y,want", [("PC", 1.0, ["INFO"]), ("PC", 2.0, ["ERROR"]), ("PETG", 2.0, ["WARN"])])
def test_snap_strain(part_ctx, run_rules, mat, y, want):
    """eps = 1.5 h y / l^2 (Bayer) on the MEASURED beam; PC 0.04 is V, PETG 0.015 is a U placeholder -> WARN only."""
    p = {"hook": port("snap_hook", (0, 0, 5), (0, 0, 1), snap={"l": 10.0, "h": 2.0, "y": y})}
    rep = run_rules(part_ctx(hook_part(), ports=p, material=mat), "FDM-SNAP-01")
    assert sev(rep, "FDM-SNAP-01") == want
    f = _f(rep, "FDM-SNAP-01")[0]
    assert f.measured["l_mm"] == pytest.approx(10.0, abs=1e-6) and f.measured["h_mm"] == pytest.approx(2.0, abs=1e-6)
    assert f.measured["strain"] == pytest.approx(1.5 * 2.0 * y / 100.0, rel=1e-6)


def test_base_edge_fillet_and_sharp_mating_face(part_ctx, run_rules):
    filleted = cq.Workplane().box(20, 20, 10, centered=(True, True, False)).edges("<Z").fillet(1).val()
    assert sev(run_rules(part_ctx(filleted), "FDM-BASE-01"), "FDM-BASE-01") == ["WARN"]
    sharp = box(-10, 10, -10, 10, 0, 10)
    face = {"side": port("face", (10, 0, 5), (1, 0, 0), x=(0, 1, 0))}
    assert sev(run_rules(part_ctx(sharp, ports=face), "FDM-BASE-01"), "FDM-BASE-01") == ["WARN"]
    assert sev(run_rules(part_ctx(sharp), "FDM-BASE-01"), "FDM-BASE-01") == []


# --------------------------------------------------------------------------------------------- part integrity
def test_valid_two_solids_is_error(part_ctx, run_rules):
    two = cq.Compound.makeCompound([box(0, 1, 0, 1, 0, 1), box(3, 4, 0, 1, 0, 1)])
    assert sev(run_rules(part_ctx(two), "PART-VALID-01"), "PART-VALID-01") == ["ERROR"]


@pytest.mark.parametrize("excess,want", [(0.04, []), (0.1, ["ERROR"])])
def test_envelope_tolerance(part_ctx, run_rules, excess, want):
    ctx = part_ctx(box(0, 10 + excess, 0, 10, 0, 10), env=((0, 0, 0), (10, 10, 10)))
    assert sev(run_rules(ctx, "PART-SPEC-01"), "PART-SPEC-01") == want


def test_face_port_evidence(part_ctx, run_rules):
    s = box(-5, 5, -5, 5, 0, 10)
    good = run_rules(part_ctx(s, ports={"t": port("face", (0, 0, 10), (0, 0, 1))}), "PART-PORT-01")
    bad = run_rules(part_ctx(s, ports={"t": port("face", (0, 0, 9), (0, 0, 1))}), "PART-PORT-01")
    flipped = run_rules(part_ctx(s, ports={"t": port("face", (0, 0, 10), (0, 0, -1))}), "PART-PORT-01")
    assert sev(good, "PART-PORT-01") == [] and sev(bad, "PART-PORT-01") == ["ERROR"]
    assert sev(flipped, "PART-PORT-01") == ["ERROR"]


def test_hygiene_literal_and_deprecated_api(part_ctx, run_rules):
    ctx = part_ctx(box(0, 1, 0, 1, 0, 1), params=["shell.wall"])
    ctx.params = {"shell.wall": 2.0}
    ctx.body_src = "r = cq.Workplane().box(10, 10, 2.0)\nassy.save('x.step')\n"
    f = _f(run_rules(ctx, "PART-HYG-01"), "PART-HYG-01")
    assert len(f) == 1 and f[0].severity is Severity.WARN and "P['shell.wall']" in f[0].msg and ".save()" in f[0].msg
    ctx2 = part_ctx(box(0, 1, 0, 1, 0, 1), params=["shell.wall"])
    ctx2.params, ctx2.body_src = {"shell.wall": 2.0}, "r = cq.Workplane().box(10, 10, P['shell.wall'])\n"
    assert _f(run_rules(ctx2, "PART-HYG-01"), "PART-HYG-01") == []


# --------------------------------------------------------------------------------------------- CNC
def l_block(fillet=None):
    s = cq.Workplane("XY").polyline([(0, 0), (30, 0), (30, 10), (10, 10), (10, 30), (0, 30)]).close().extrude(10)
    if fillet:
        s = s.edges("|Z").edges(cq.selectors.NearestToPointSelector((10, 10, 5))).fillet(fillet)
    return s.val()


@pytest.mark.parametrize("fillet,want", [(None, ["ERROR"]), (1.0, ["WARN"]), (4.0, [])])
def test_cnc_internal_corner(part_ctx, run_rules, fillet, want):
    """BRepOffset_Analyse / ChFiDS_Concave (CAD_RULES §17 open item) finds the one internal vertical corner."""
    rep = run_rules(part_ctx(l_block(fillet), process="cnc", material="aluminium 6061"), "CNC-CORNER-01")
    assert sev(rep, "CNC-CORNER-01") == want


@pytest.mark.parametrize("w,depth,want", [(10, 5, []), (4, 25, ["WARN"])])
def test_cnc_pocket_depth(part_ctx, run_rules, w, depth, want):
    s = box(-20, 20, -20, 20, 0, 30).cut(box(-w / 2, w / 2, -10, 10, 30 - depth, 31)).clean()
    rep = run_rules(part_ctx(s, process="cnc", material="aluminium 6061"), "CNC-POCKET-01")
    assert sev(rep, "CNC-POCKET-01") == want


@pytest.mark.parametrize("d,depth,want", [(3.0, 9.0, []), (2.0, 12.0, ["WARN"]), (1.2, 15.0, ["ERROR"]),
                                          (0.8, 2.0, ["ERROR"])])
def test_cnc_hole_depth(part_ctx, run_rules, d, depth, want):
    s = box(-10, 10, -10, 10, 0, 20).cut(cyl(d / 2, 20 - depth, 21)).clean()
    rep = run_rules(part_ctx(s, process="cnc", material="aluminium 6061"), "CNC-HOLE-01")
    assert sev(rep, "CNC-HOLE-01") == want


@pytest.mark.parametrize("mat,t,want", [("aluminium 6061", 0.6, ["WARN"]), ("aluminium 6061", 0.4, ["ERROR"]),
                                        ("POM", 1.2, ["WARN"]), ("POM", 2.0, [])])
def test_cnc_wall_metal_vs_plastic(part_ctx, run_rules, mat, t, want):
    s = cut(box(-15, 15, -15, 15, 0, 12), box(-15 + t, 15 - t, -15 + t, 15 - t, 2, 13))
    assert sev(run_rules(part_ctx(s, process="cnc", material=mat), "CNC-WALL-01"), "CNC-WALL-01") == want


# --------------------------------------------------------------------------------------------- fits (pure)
def test_iso286_golden_examples():
    """CAD_RULES §12.4: d8 H7/g6 clearance +0.005..+0.029; d8 H7/p6 -0.024..0.000 (interference)."""
    from cadforge.checks import std
    from cadforge.checks.fits import iso286_category

    class Ctx:
        lookup = None
    (ES, EI), (es, ei) = std.iso286(Ctx(), "H7/g6", 8)
    assert (EI - es, ES - ei) == (pytest.approx(0.005), pytest.approx(0.029))
    assert iso286_category(EI - es, ES - ei) == "clearance"
    (ES, EI), (es, ei) = std.iso286(Ctx(), "H7/p6", 8)
    assert (EI - es, ES - ei) == (pytest.approx(-0.024), pytest.approx(0.0, abs=1e-12))
    assert iso286_category(EI - es, ES - ei) == "interference"


def test_lame_pressure_matches_shigley_same_material_form():
    """Same material, solid shaft: p = E delta (r_o^2 - R^2) / (2 R r_o^2) (Shigley eq. 3-57 with r_i = 0)."""
    from cadforge.checks.fits import hoop_stress_hub, lame_pressure
    E, nu, d, R, ro = 207000.0, 0.3, 0.01, 10.0, 20.0
    p = lame_pressure(d, R, ro, 0.0, E, nu, E, nu)
    assert p == pytest.approx(E * d * (ro ** 2 - R ** 2) / (2 * R * ro ** 2), rel=1e-12)
    assert hoop_stress_hub(p, R, ro) == pytest.approx(p * 500 / 300)


# --------------------------------------------------------------------------------------------- tiny assemblies
def tiny_asm(gap, prod_profile, mates=()):
    nd = NodeSpec.model_validate({"project": "t", "parts": ["a", "b"], "assembly": {"ground": "a",
                                                                                   "mates": list(mates)}})
    a, b = box(0, 10, 0, 10, 0, 10), box(10 + gap, 20, 0, 10, 0, 10)
    from forge_interfaces.cad import Contract
    c = {n: Contract.model_validate({"part": n, "envelope": {"min": [0, 0, 0], "max": [20, 10, 10]}}) for n in "ab"}
    return AsmContext(node=nd, contracts=c, solids={"a": a, "b": b}, placements={"a": np.eye(4).tolist(),
                                                                               "b": np.eye(4).tolist()},
                      profile=prod_profile)


@pytest.mark.parametrize("gap,clr,contact", [(0.0, [], ["ERROR"]), (0.2, ["ERROR"], []), (0.35, [], [])])
def test_unmated_neighbours_clearance_and_contact(prod_rules, prod_profile, gap, clr, contact):
    rep = run_asm_checks(tiny_asm(gap, prod_profile), prod_rules, only={"ASM-CLR-01", "ASM-CONTACT-01"})
    assert sev(rep, "ASM-CLR-01") == clr and sev(rep, "ASM-CONTACT-01") == contact
    if clr:
        assert _f(rep, "ASM-CLR-01")[0].measured["shortfall_mm"] == pytest.approx(0.1, abs=1e-9)
