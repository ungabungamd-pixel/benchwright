"""cadforge.place: closed-form placement (HARNESS_DESIGN §3.3.4, CAD_RULES §10 A0)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from forge_interfaces.cad import Contract, NodeSpec
from forge_interfaces.geometry import Frame

from cadforge import place as P


def F(o, z, x) -> Frame:
    return Frame(origin=o, z=z, x=x)


def _np(m):
    return np.asarray(m, float)


def test_port_matrix_columns_are_x_y_z_origin():
    m = _np(P.port_matrix(F((1, 2, 3), (0, 0, 1), (1, 0, 0))))
    assert np.allclose(m[:3, 0], [1, 0, 0]) and np.allclose(m[:3, 1], [0, 1, 0])
    assert np.allclose(m[:3, 2], [0, 0, 1]) and np.allclose(m[:3, 3], [1, 2, 3])
    m2 = _np(P.port_matrix(F((0, 0, 0), (-1, 0, 0), (0, 1, 0))))
    assert np.allclose(m2[:3, 1], np.cross([-1, 0, 0], [0, 1, 0]))     # y = z cross x
    assert np.isclose(np.linalg.det(m2[:3, :3]), 1.0)


def test_mated_ports_coincide_and_are_antiparallel():
    """[LOCAL] in the design: mated port distance 0.0, z dot -1.0 - here for an arbitrary non-trivial pair."""
    T_a = P.mate_transform(P.port_matrix(F((0, 0, 0), (0, 0, 1), (1, 0, 0))),
                           F((0, 0, 0), (0, 0, 1), (1, 0, 0)), F((0, 0, 0), (0, 0, 1), (1, 0, 0)), 0, 30)
    Pa = F((5, -3, 7), (0, 0.6, 0.8), (1, 0, 0))
    Pb = F((1, 2, 0), (0, 0, -1), (0, 1, 0))
    T_b = P.mate_transform(T_a, Pa, Pb)
    oa, za, _ = P.world_frame(T_a, Pa)
    ob, zb, _ = P.world_frame(T_b, Pb)
    assert np.linalg.norm(oa - ob) < 1e-12
    assert np.isclose(za.dot(zb), -1.0, atol=1e-12)


def test_offset_and_alpha():
    Pa = F((0, 0, 5), (0, 0, 1), (1, 0, 0))
    Pb = F((0, 0, 0), (0, 0, -1), (1, 0, 0))
    I = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
    T = _np(P.mate_transform(I, Pa, Pb, offset=2.0, alpha_deg=90))
    assert np.allclose(T[:3, 3], [0, 0, 7])
    # Rz(alpha) acts in the flipped joint frame (z = -z_a): +90 deg turns b's x from +X to -Y about -Z
    assert np.allclose(T[:3, :3] @ [1, 0, 0], [0, -1, 0], atol=1e-12)


def test_inverse_mate_transform_round_trip():
    Pa = F((3, 1, 2), (1, 0, 0), (0, 0, 1))
    Pb = F((-2, 0, 1), (0, -1, 0), (1, 0, 0))
    T_a = P.mate_transform([[1.0, 0, 0, 4], [0, 1.0, 0, 5], [0, 0, 1.0, 6], [0, 0, 0, 1.0]],
                           F((0, 0, 0), (0, 0, 1), (1, 0, 0)), F((0, 0, 0), (0, 0, -1), (1, 0, 0)), 0, 17)
    T_b = P.mate_transform(T_a, Pa, Pb, 1.5, 33)
    back = P.inverse_mate_transform(T_b, Pa, Pb, 1.5, 33)
    assert np.allclose(_np(back), _np(T_a), atol=1e-12)


def _contract(name, ports):
    return Contract.model_validate({"part": name, "envelope": {"min": [-10, -10, 0], "max": [10, 10, 10]},
                                    "ports": ports})


def _p(t, o, z, x, **kw):
    return {"type": t, "origin": list(o), "z": list(z), "x": list(x), **kw}


@pytest.fixture
def stack():
    c = {"base": _contract("base", {"top": _p("face", (0, 0, 5), (0, 0, 1), (1, 0, 0)),
                                    "side": _p("face", (10, 0, 2), (1, 0, 0), (0, 1, 0))}),
         "mid": _contract("mid", {"bot": _p("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                  "top": _p("face", (0, 0, 3), (0, 0, 1), (1, 0, 0))}),
         "lid": _contract("lid", {"bot": _p("face", (0, 0, 0), (0, 0, -1), (1, 0, 0))}),
         "lone": _contract("lone", {"bot": _p("face", (0, 0, 0), (0, 0, -1), (1, 0, 0))})}
    node = NodeSpec.model_validate({"project": "t", "parts": ["base", "mid", "lid", "lone"],
                                    "assembly": {"ground": "base", "mates": [
                                        {"id": "m2", "type": "seat", "a": "mid.top", "b": "lid.bot"},
                                        {"id": "m1", "type": "seat", "a": "base.top", "b": "mid.bot"}]}})
    return node, c


def test_bfs_places_chain_regardless_of_mate_order(stack):
    node, c = stack
    pl, f = P.place_node(node, c)
    assert np.allclose(_np(pl["base"]), np.eye(4))
    assert np.allclose(_np(pl["mid"])[:3, 3], [0, 0, 5])
    assert np.allclose(_np(pl["lid"])[:3, 3], [0, 0, 8])
    assert [x.rule for x in f] == ["ASM-PLACE-01"] and f[0].targets == ["lone"]   # unreachable -> A0 ERROR
    assert f[0].severity.value == "ERROR"


def test_reverse_direction_mate_places_a_from_b(stack):
    node, c = stack
    node.assembly.mates[1] = node.assembly.mates[1].model_copy(update={"a": "mid.bot", "b": "base.top"})
    pl, _ = P.place_node(node, c)
    assert np.allclose(_np(pl["mid"])[:3, 3], [0, 0, 5])


def test_unknown_port_is_reported(stack):
    node, c = stack
    node.assembly.mates.append(node.assembly.mates[0].model_copy(update={"id": "m3", "b": "lid.nope"}))
    _pl, f = P.place_node(node, c)
    assert any("unknown port" in x.msg for x in f)


def test_loop_closing_mate_is_verified_not_used(stack):
    node, c = stack
    # a second route base.side -> lid.bot that disagrees with the tree placement
    node.assembly.mates.append(node.assembly.mates[0].model_copy(update={"id": "m4", "a": "base.side",
                                                                         "b": "lid.bot"}))
    pl, f, tree = P.place_with_tree(node, c)
    # BFS from ground: lid is one hop away through m4, so m4 is the tree edge and m2 closes the loop
    assert tree["lid"] == "m4" and tree["mid"] == "m1"
    assert np.allclose(_np(pl["lid"])[:3, 3], [10, 0, 2])
    loops = [x for x in f if "loop-closing" in x.msg]
    assert len(loops) == 1 and "m2" in loops[0].msg and loops[0].measured["origin_dist_mm"] > 1


def test_agreeing_loop_is_silent(stack):
    node, c = stack
    c["base"].ports["top2"] = c["base"].ports["top"].model_copy(update={"origin": (0, 0, 8)})
    node.assembly.mates.append(node.assembly.mates[0].model_copy(update={"id": "m5", "a": "base.top2",
                                                                         "b": "lid.bot"}))
    _pl, f = P.place_node(node, c)
    assert not any("loop-closing" in x.msg for x in f)


def test_revolute_pose_and_subtree():
    c = {"base": _contract("base", {"post": _p("shaft", (0, 0, 5), (0, 0, 1), (1, 0, 0), d=6)}),
         "arm": _contract("arm", {"pivot": _p("bore", (0, 0, 0), (0, 0, -1), (1, 0, 0), d=6),
                                  "tip": _p("face", (30, 0, 5), (0, 0, 1), (1, 0, 0))}),
         "cap": _contract("cap", {"bot": _p("face", (0, 0, 0), (0, 0, -1), (1, 0, 0))})}
    node = NodeSpec.model_validate({"project": "t", "parts": ["base", "arm", "cap"],
                                    "assembly": {"ground": "base", "mates": [
                                        {"id": "h", "type": "revolute", "a": "base.post", "b": "arm.pivot",
                                         "range": [0, 120]},
                                        {"id": "c", "type": "seat", "a": "arm.tip", "b": "cap.bot"}]}})
    pl0, f0 = P.place_node(node, c)
    pl90, _ = P.place_node(node, c, poses={"h": 90})
    assert not f0
    tip0 = _np(pl0["cap"])[:3, 3]
    tip90 = _np(pl90["cap"])[:3, 3]
    assert np.allclose(tip0, [30, 0, 10])
    assert np.allclose(tip90, [0, -30, 10], atol=1e-9)              # +pose rotates about -Z (joint frame z)
    _pl, _f, tree = P.place_with_tree(node, c)
    assert P.subtree(tree, node, "h") == {"arm", "cap"}


def test_default_pose_clamped_into_range():
    from forge_interfaces.cad import Mate
    m = Mate(id="h", type="revolute", a="a.p", b="b.p", range=(10, 90))
    assert P.default_pose(m) == 10
    m2 = Mate(id="s", type="slider", a="a.p", b="b.p", range=(-5, 5))
    assert P.default_pose(m2) == 0
    assert P.mate_scalars(m2, {"s": 3}) == (3.0, 0.0)
    m3 = Mate(id="c", type="coaxial", a="a.p", b="b.p", offset=1, axial_offset=2)
    assert P.mate_scalars(m3) == (3.0, 0.0)


def test_ground_not_member():
    node = NodeSpec.model_validate({"project": "t", "parts": ["a"], "assembly": {"ground": "zzz"}})
    pl, f = P.place_node(node, {"a": _contract("a", {})})
    assert pl == {} and f[0].rule == "ASM-PLACE-01"


def test_fixed_ref_ports_from_ref_ports():
    c = {"tray": _contract("tray", {"seat": _p("face", (0, 0, 4), (0, 0, 1), (1, 0, 0))})}
    node = NodeSpec.model_validate({"project": "t", "parts": ["tray"],
                                    "fixed_refs": {"pcb": {"ref": "pcb:demo"}},
                                    "assembly": {"ground": "tray", "mates": [
                                        {"id": "m", "type": "seat", "a": "tray.seat", "b": "pcb.bottom"}]}})
    pl, f = P.place_node(node, c, {"pcb": {"bottom": F((0, 0, 0), (0, 0, -1), (1, 0, 0))}})
    assert not f and np.allclose(_np(pl["pcb"])[:3, 3], [0, 0, 4])
    assert math.isclose(_np(pl["pcb"])[2, 2], 1.0)
