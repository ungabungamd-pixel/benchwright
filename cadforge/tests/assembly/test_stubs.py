"""cadforge.stubs: neighbour interface stubs for independent part builds (HARNESS_DESIGN §3.3.3 Independence).
A part is checked against its stubs BEFORE its neighbours exist; a good part has zero overlap with every stub,
a part with a missing / wrong interface feature overlaps the matching stub."""
from __future__ import annotations

import math

import pytest

from cadforge.assembly import occ, refs
from cadforge.assembly.scene import load_scene
from cadforge.stubs import make_stubs


def _overlaps(scene, part, sizes):
    st = make_stubs(scene.node, part, scene.contracts, sizes=sizes)
    shape = scene.members[part].leaves[part]
    return {k: occ.interference(shape, occ.moved(s, T)).volume for k, (s, T) in st.items()}, st


def test_e1_parts_pass_their_stubs(asm_ctx):
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="st_ok")
    sc = load_scene(lay, "st_ok")
    vols, st = _overlaps(sc, "plate", asm_ctx["S"])
    assert set(st) == {f"stub:so{i}" for i in range(4)} | {f"stub:ft{i}" for i in range(4)}
    assert all(v < 1e-3 for v in vols.values()), vols
    vols, st = _overlaps(sc, "so1", asm_ctx["S"])
    assert set(st) == {"stub:base", "stub:plate", "stub:ft1", "stub:fb1"} and all(v < 1e-3 for v in vols.values())
    # the stub sits exactly on the plate's face: contact, not a gap
    shape = sc.members["plate"].leaves["plate"]
    s, T = st_plate = make_stubs(sc.node, "plate", sc.contracts, sizes=asm_ctx["S"])["stub:so0"]
    assert occ.min_distance(shape, occ.moved(s, T)).value < 1e-6


def test_missing_hole_overlaps_the_screw_stub(asm_ctx):
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="st_del", delete_plate_hole=0)
    sc = load_scene(lay, "st_del")
    vols, _ = _overlaps(sc, "plate", asm_ctx["S"])
    assert vols["stub:ft0"] == pytest.approx(math.pi * 1.5 ** 2 * 5, rel=1e-4)
    assert all(v < 1e-3 for k, v in vols.items() if k != "stub:ft0")


def test_shaft_stub_and_running_fit_bore(asm_ctx):
    lay = refs.write_arm(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="st_arm")
    sc = load_scene(lay, "st_arm")
    vols, st = _overlaps(sc, "arm", asm_ctx["S"])
    assert set(st) == {"stub:base"} and vols["stub:base"] < 1e-3
    s, T = st["stub:base"]
    d = occ.min_distance(sc.members["arm"].leaves["arm"], occ.moved(s, T)).value
    assert d == pytest.approx(0.3, abs=1e-6)                      # 6.6 bore around the 6.0 shaft stub


def test_face_plate_omitted_when_features_cross_the_plane(asm_ctx):
    """A lip/groove fit between the same pair would make a full face plate a false clash: it is omitted and
    reported in make_stubs.notes instead."""
    from forge_interfaces.cad import NodeSpec
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="st_fit")
    sc = load_scene(lay, "st_fit")
    data = sc.node.model_dump(by_alias=True)
    data["assembly"]["mates"].append({"id": "m_fit", "type": "coaxial", "a": "so0.t_top", "b": "plate.h_0"})
    node = NodeSpec.model_validate(data)
    st = make_stubs(node, "plate", sc.contracts, sizes=asm_ctx["S"])
    assert "stub:so0" not in st and any("omitted" in n for n in make_stubs.notes)
    assert "stub:so1" in st


def test_unreachable_part_has_no_stubs(asm_ctx):
    from forge_interfaces.cad import NodeSpec
    lay = refs.write_e1(asm_ctx["root"], asm_ctx["S"], asm_ctx["P"], name="st_unreach")
    sc = load_scene(lay, "st_unreach")
    data = sc.node.model_dump(by_alias=True)
    data["assembly"]["mates"] = [m for m in data["assembly"]["mates"] if m["id"] not in ("m_so3", "m_pl3")]
    node = NodeSpec.model_validate(data)
    assert make_stubs(node, "so3", sc.contracts, sizes=asm_ctx["S"]) == {}
    assert make_stubs.notes and "not reachable" in make_stubs.notes[0]
