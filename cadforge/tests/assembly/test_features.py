"""cadforge.features: stamped interface features (HARNESS_DESIGN §3.3.5, AF-1). Sizes come from the table
values of CAD_RULES §12.1 (fixture `cad_sizes`); every check measures the stamped B-rep, not the tags."""
from __future__ import annotations

import math

import cadquery as cq
import pytest

from forge_interfaces.cad import Contract

from cadforge.assembly import occ
from cadforge.features import stamp_features


def _c(ports: dict, process: str = "fdm", up: str = "+Z", env=((-30, -20, 0), (30, 20, 20))) -> Contract:
    return Contract.model_validate({"part": "p", "process": process, "print_orientation": {"up": up},
                                    "envelope": {"min": list(env[0]), "max": list(env[1])}, "ports": ports})


def _p(t, o, z=(0, 0, 1), x=(1, 0, 0), **kw):
    return {"type": t, "origin": list(o), "z": list(z), "x": list(x), **kw}


def _block(h=10.0):
    return cq.Workplane().box(60, 40, h, centered=(True, True, False))


def _holes(shape, origin, axis):
    return [c for c in occ.cylinders(shape) if c.concave and occ.line_offset(origin, c.point, c.direction) < 1e-6
            and occ.angle_deg(c.direction, axis) < 1e-6]


def stamp(body, ports, profile, sizes, **kw):
    s, tags = stamp_features(body, _c(ports, **kw), {}, profile, sizes=sizes)
    assert s.isValid() and len(s.Solids()) == 1
    return s, {t["port"]: t for t in tags}


def test_clearance_series_from_iso273(cad_sizes, fdm_profile):
    s, tags = stamp(_block(), {"f": _p("hole_clear", (-20, 0, 10), thread="M3", series="fine"),
                               "m": _p("hole_clear", (0, 0, 10), thread="M3"),
                               "c": _p("hole_clear", (20, 0, 10), thread="M3", series="coarse")},
                    fdm_profile, cad_sizes)
    for name, x, d in (("f", -20, 3.2), ("m", 0, 3.4), ("c", 20, 3.6)):       # iso273 via mh31 p285
        h = _holes(s, (x, 0, 10), (0, 0, 1))
        assert len(h) == 1 and h[0].d == pytest.approx(d, abs=1e-9), name
        assert tags[name]["d"] == pytest.approx(d) and tags[name]["through"] is True
    removed = 60 * 40 * 10 - occ.volume(s)
    assert removed == pytest.approx(math.pi / 4 * (3.2 ** 2 + 3.4 ** 2 + 3.6 ** 2) * 10, rel=1e-6)


def test_cbore_depth_is_k_plus_0_4(cad_sizes, fdm_profile):
    s, tags = stamp(_block(), {"cb": _p("cbore", (0, 0, 10), thread="M3")}, fdm_profile, cad_sizes)
    ds = sorted(c.d for c in _holes(s, (0, 0, 10), (0, 0, 1)))
    assert ds == pytest.approx([3.4, 6.5])                       # FAST-CBORE-01: max(DIN 974-1, MH) = 6.5
    assert tags["cb"]["cbore_depth"] == pytest.approx(3.4)       # k 3.0 + 0.4 (AF-4)
    # the counterbore floor sits 3.4 below the surface: ray from above hits material at depth 3.4 off-axis
    hit = occ.first_hit(s, (2.5, 0, 12), (0, 0, -1))
    assert hit == pytest.approx(2 + 3.4, abs=1e-6)
    removed = 60 * 40 * 10 - occ.volume(s)
    assert removed == pytest.approx(math.pi / 4 * (6.5 ** 2 * 3.4 + 3.4 ** 2 * (10 - 3.4)), rel=1e-6)


def test_tap_selftap_and_insert_sizes(cad_sizes, fdm_profile):
    s, tags = stamp(_block(15), {"t": _p("hole_tap", (-20, 0, 15), thread="M3", depth=8),
                                 "s": _p("hole_selftap", (0, 0, 15), thread="M3", depth=8),
                                 "i": _p("hole_insert", (20, 0, 15), insert="CNCK-M3x5.7")},
                    fdm_profile, cad_sizes)
    assert [c.d for c in _holes(s, (-20, 0, 15), (0, 0, 1))] == pytest.approx([2.5])     # D - P
    assert [c.d for c in _holes(s, (0, 0, 15), (0, 0, 1))] == pytest.approx([2.4])       # 0.8 d
    assert [c.d for c in _holes(s, (20, 0, 15), (0, 0, 1))] == pytest.approx([4.0])      # cnck hole
    assert tags["i"]["depth"] == pytest.approx(6.7)                                      # L + 1.0
    assert occ.first_hit(s, (20, 0, 16), (0, 0, -1)) == pytest.approx(1 + 6.7)           # blind bottom
    assert occ.first_hit(s, (-20, 0, 16), (0, 0, -1)) == pytest.approx(1 + 8)


def test_insert_boss_auto_grows_to_the_body(cad_sizes, fdm_profile):
    # a floor at z 0..2 with the insert port floating at z = 8: the boss must grow down to the floor
    floor = cq.Workplane().box(60, 40, 2, centered=(True, True, False))
    s, tags = stamp(floor, {"i": _p("hole_insert", (0, 0, 8), insert="CNCK-M3x5.7", boss="auto")},
                    fdm_profile, cad_sizes)
    t = tags["i"]
    assert t["boss_od"] == pytest.approx(4.0 + 2 * 1.6)          # hole + 2 x min_wall (FAST-BOSS-01)
    assert t["boss_h"] == pytest.approx(6.0)
    bosses = [c for c in occ.cylinders(s) if not c.concave and abs(c.d - 7.2) < 1e-6]
    assert bosses, "no convex boss cylinder"
    assert occ.bbox(s)[1][2] == pytest.approx(8.0, abs=1e-6)
    assert [c.d for c in _holes(s, (0, 0, 8), (0, 0, 1))] == pytest.approx([4.0])
    assert t["base_fillet"] is True


def test_nut_trap_across_flats_and_clearance(cad_sizes, fdm_profile):
    s, tags = stamp(_block(), {"n": _p("nut_trap", (0, 0, 0), z=(0, 0, -1), thread="M3")}, fdm_profile, cad_sizes)
    t = tags["n"]
    assert t["af"] == pytest.approx(5.5 + 2 * 0.10)              # s + 2 x tight (FAST-NUT-01)
    assert t["depth"] == pytest.approx(2.4)                       # >= m
    removed = 60 * 40 * 10 - occ.volume(s)
    hexa = math.sqrt(3) / 2 * 5.7 ** 2 * 2.4
    assert removed == pytest.approx(hexa + math.pi / 4 * 3.4 ** 2 * (10 - 2.4), rel=1e-6)
    # flats face +-port x (AF along x), corners on port y at AF / sqrt(3)
    assert not occ.point_inside(s, (5.7 / 2 - 0.02, 0, 1.0))
    assert occ.point_inside(s, (5.7 / 2 + 0.02, 0, 1.0))
    assert not occ.point_inside(s, (0, 5.7 / math.sqrt(3) - 0.02, 1.0))
    assert occ.point_inside(s, (0, 5.7 / math.sqrt(3) + 0.02, 1.0))


def test_bore_gap_fdm_vs_cnc_nominal(cad_sizes, fdm_profile):
    s, _ = stamp(_block(), {"b": _p("bore", (0, 0, 10), d=8, fit="slip", depth=6)}, fdm_profile, cad_sizes)
    assert [c.d for c in _holes(s, (0, 0, 10), (0, 0, 1))] == pytest.approx([8.4])       # d + 2 x 0.20
    s2, t2 = stamp(_block(), {"b": _p("bore", (0, 0, 10), d=8, fit="H7/g6", depth=6)}, fdm_profile, cad_sizes,
                   process="cnc")
    assert [c.d for c in _holes(s2, (0, 0, 10), (0, 0, 1))] == pytest.approx([8.0])      # nominal + class metadata
    assert t2["b"]["fit"] == "H7/g6"


def test_horizontal_large_hole_gets_teardrop_toward_print_up(cad_sizes, fdm_profile):
    body = cq.Workplane().box(40, 30, 30, centered=(True, True, False))
    s, tags = stamp(body, {"h": _p("hole_clear", (20, 0, 15), z=(1, 0, 0), x=(0, 1, 0), thread="M8")},
                    fdm_profile, cad_sizes, env=((-20, -15, 0), (20, 15, 30)))
    assert tags["h"]["teardrop"] is True and tags["h"]["d"] == pytest.approx(9.0)
    r = 4.5
    # roof apex at r * sqrt(2) above the axis (print up = +Z): empty just below it, material just above
    assert not occ.point_inside(s, (0, 0, 15 + r * math.sqrt(2) - 0.05))
    assert occ.point_inside(s, (0, 0, 15 + r * math.sqrt(2) + 0.05))
    assert occ.point_inside(s, (0, 0, 15 - r - 0.05))                 # round below
    small, t2 = stamp(body, {"h": _p("hole_clear", (20, 0, 15), z=(1, 0, 0), x=(0, 1, 0), thread="M4")},
                      fdm_profile, cad_sizes, env=((-20, -15, 0), (20, 15, 30)))
    assert t2["h"]["teardrop"] is False                               # d 4.5 <= 8: round


def test_keepout_cuts_only_the_near_wall(cad_sizes, fdm_profile):
    shell = (cq.Workplane().box(60, 40, 20, centered=(True, True, False))
             .faces(">Z").shell(-2))                                 # open-top box, 2 mm walls
    s, tags = stamp(shell, {"k": _p("keepout", (-30, 0, 10), z=(-1, 0, 0), x=(0, 1, 0), size=(9, 3.5),
                                    clearance=0.5)}, fdm_profile, cad_sizes)
    assert tags["k"]["size"] == pytest.approx([10.0, 4.5])
    assert tags["k"]["depth"] == pytest.approx(2.0 + 0.2, abs=1e-6)  # through the wall at the port only
    assert not occ.point_inside(s, (-29, 0, 10))                     # opening in the -X wall
    assert occ.point_inside(s, (29, 0, 10))                          # +X wall untouched
    removed = occ.volume(shell.val()) - occ.volume(s)
    assert removed == pytest.approx(10.0 * 4.5 * 2.0, rel=1e-6)


def test_through_hole_on_a_shell_does_not_drill_the_floor(cad_sizes, fdm_profile):
    shell = cq.Workplane().box(60, 40, 20, centered=(True, True, False)).faces(">Z").shell(-2)
    lid = cq.Workplane().box(60, 40, 20, centered=(True, True, False)).faces("<Z").shell(-2)   # closed top
    s, tags = stamp(lid, {"h": _p("hole_clear", (0, 0, 20), thread="M3")}, fdm_profile, cad_sizes)
    assert tags["h"]["depth"] == pytest.approx(2.2, abs=1e-6)
    assert occ.point_inside(s, (0, 0, 21)) is False
    assert shell is not None


def test_csk_is_disabled_until_iso10642(cad_sizes, fdm_profile):
    s, tags = stamp(_block(), {"c": _p("csk", (0, 0, 10), thread="M3")}, fdm_profile, cad_sizes)
    assert tags["c"]["csk_disabled"] is True
    assert [c.d for c in _holes(s, (0, 0, 10), (0, 0, 1))] == pytest.approx([3.4])


def test_unknown_size_is_a_failed_tag_not_a_guess(cad_sizes, fdm_profile):
    s, tags = stamp(_block(), {"x": _p("hole_insert", (0, 0, 10), insert="ACME-M3x9")}, fdm_profile, cad_sizes)
    assert tags["x"]["ok"] is False and "size lookup" in tags["x"]["error"]
    assert occ.volume(s) == pytest.approx(60 * 40 * 10)             # nothing stamped


def test_order_independent(cad_sizes, fdm_profile):
    ports = {"a": _p("hole_clear", (0, 0, 10), thread="M3"),
             "b": _p("keepout", (-30, 0, 5), z=(-1, 0, 0), x=(0, 1, 0), size=(4, 3))}
    s1, _ = stamp(_block(), ports, fdm_profile, cad_sizes)
    s2, _ = stamp(_block(), {"z": ports["a"], "b": ports["b"]}, fdm_profile, cad_sizes)
    assert occ.volume(s1) == pytest.approx(occ.volume(s2), rel=1e-9)


def test_body_ports_are_not_stamped(cad_sizes, fdm_profile):
    s, tags = stamp(_block(), {"f": _p("face", (0, 0, 10)), "sh": _p("shaft", (0, 0, 10), d=5)},
                    fdm_profile, cad_sizes)
    assert tags == {} and occ.volume(s) == pytest.approx(60 * 40 * 10)


def test_default_sizes_come_from_cadforge_tables(fdm_profile):
    """Without an explicit size source the stamper reads cadforge.tables (P0); skip only if P0 is missing."""
    try:
        from cadforge import tables
        tables.lookup_standard("iso273_clearance", "M3:medium")
    except NotImplementedError:
        pytest.skip("cadforge.tables not implemented yet (P0 component)")
    s, tags = stamp_features(_block(), _c({"m": _p("hole_clear", (0, 0, 10), thread="M3")}), {}, fdm_profile)
    assert tags[0]["d"] == pytest.approx(3.4) and tags[0]["src"] == ["iso273", "mh31"]
