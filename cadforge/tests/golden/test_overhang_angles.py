"""C0: FDM-OVH-01 facet test n_z < -sin(theta_max) (CAD_RULES §4 + §15: "overhang at 30/45/60 deg from vertical:
only 60 deg fails at max 45"). Sources `hubs_fdm`, `uzh_fdm` (45 deg), `prusa_kb` (45-60), `hydra_fff` (< 50); V limit /
D method. The research prototype used -cos(theta), which equals -sin(theta) only at 45 deg - pinned below so it can't
come back."""
from __future__ import annotations

import math

import numpy as np
import pytest

from cadforge import rules as R
from forge_interfaces.findings import Conf, Severity


def _normal_z(theta_deg: float) -> float:
    """Unit normal z of a down-facing face tilted theta from vertical: (cos t, 0, -sin t)."""
    return -math.sin(math.radians(theta_deg))


@pytest.fixture(scope="module")
def ovh(rules):
    return rules["FDM-OVH-01"]


def test_row_params(ovh):
    # CAD_RULES §18 example row, verbatim
    assert ovh.params == {"max_deg_from_vertical": "${profile.overhang_max_deg}", "min_area_mm2": 1.0,
                          "bed_tol": 0.05, "ceiling_nz": -0.985}
    assert R.thresholds(ovh)["max_deg_from_vertical"] == 45
    assert ovh.check == "cadforge.checks.fdm.overhang"


@pytest.mark.parametrize("max_deg,limit", [(45, -0.7071067811865475), (30, -0.5), (60, -0.8660254037844386)])
def test_limit_is_minus_sin(max_deg, limit):
    assert R.overhang_nz_limit(max_deg) == pytest.approx(limit, abs=1e-15)


@pytest.mark.parametrize("theta,flagged", [(30, False), (45, False), (60, True)])
def test_30_45_60_at_max_45_analytic(ovh, theta, flagged):
    th = R.thresholds(ovh)
    mask = R.overhang_facets([_normal_z(theta)], [5.0], 0.0, th)
    assert bool(mask[0]) is flagged


def test_exactly_45_passes_even_with_float_noise(ovh):
    th = R.thresholds(ovh)
    nz = np.array([-math.sqrt(0.5), -0.7071067811865476, -0.7071067811865475, np.nextafter(-math.sqrt(0.5), -1)])
    assert not R.overhang_facets(nz, np.full(4, 5.0), 0.0, th).any()
    assert R.overhang_facets([_normal_z(45.01)], [5.0], 0.0, th)[0]          # 0.01 deg past the limit is caught


def test_ceilings_and_bed_facets_are_not_overhangs(ovh):
    th = R.thresholds(ovh)
    # n_z = -1 ceiling (FDM-BRG-01's job), n_z = -0.985 exactly is still an overhang facet (not a ceiling)
    assert not R.overhang_facets([-1.0, -0.99], [5.0, 5.0], 0.0, th).any()
    assert R.overhang_facets([-0.985], [5.0], 0.0, th)[0]
    # a 60 deg facet whose centroid is within bed_tol of the bed is on the bed
    assert not R.overhang_facets([_normal_z(60)], [0.05], 0.0, th)[0]
    assert R.overhang_facets([_normal_z(60)], [0.051], 0.0, th)[0]


@pytest.mark.parametrize("max_deg,theta,flagged", [
    (60, 45, False), (60, 60, False), (60, 70, True),      # calibrated "overhang ok 60": 45 must pass
    (30, 45, True), (30, 30, False), (50, 55, True),
])
def test_calibrated_limit(ovh, max_deg, theta, flagged):
    th = {**R.thresholds(ovh), "max_deg_from_vertical": max_deg}
    assert bool(R.overhang_facets([_normal_z(theta)], [5.0], 0.0, th)[0]) is flagged


@pytest.mark.parametrize("max_deg,theta", [(60, 45), (30, 45)])
def test_minus_cos_prototype_formula_would_be_wrong(max_deg, theta):
    """The scratch dfm_check.py flagged n_z < -cos(max): at max 60 it would flag a legal 45 deg face, at max 30 it
    would miss an illegal 45 deg face. -sin gets both right."""
    nz = _normal_z(theta)
    right = nz < R.overhang_nz_limit(max_deg) - R.EPS
    wrong = nz < -math.cos(math.radians(max_deg))
    assert right == (theta > max_deg) and wrong != right


def test_facet_tilt_helper():
    for theta in (0, 30, 45, 60, 90):
        assert R.facet_deg_from_vertical(_normal_z(theta)) == pytest.approx(theta, abs=1e-9)


# --------------------------------------------------------------------------- real tessellated geometry
@pytest.fixture(scope="module")
def cq():
    return pytest.importorskip("cadquery", reason="cadquery missing: mesh golden tests need the cad extra")


def _prism(cq, theta: float, h: float = 10.0, width: float = 10.0, depth: float = 10.0):
    """Block on the bed (z = 0) whose +X face leans out by theta from vertical: an overhang face of area
    (h / cos theta) x depth."""
    run = h * math.tan(math.radians(theta))
    sketch = cq.Workplane("XZ").polyline([(0, 0), (width, 0), (width + run, h), (0, h)]).close()
    return sketch.extrude(depth).val()


def _mesh(shape):
    import trimesh
    vs, tris = shape.tessellate(0.01, 0.1)
    return trimesh.Trimesh(np.array([v.toTuple() for v in vs]), np.array(tris), process=True)


@pytest.mark.parametrize("theta,area", [(30, 0.0), (45, 0.0), (60, 200.0)])
def test_30_45_60_on_a_cadquery_mesh(cq, ovh, theta, area):
    m = _mesh(_prism(cq, theta))
    assert m.is_watertight and m.volume > 0
    th = R.thresholds(ovh)
    mask = R.overhang_facets(m.face_normals[:, 2], m.triangles_center[:, 2], m.bounds[0][2], th)
    flagged = float(m.area_faces[mask].sum())
    assert flagged == pytest.approx(area, abs=1e-6)       # 60 deg: (10 / cos 60) x 10 = 200 mm2
    v = R.classify(ovh, {"overhang_area_mm2": flagged})
    if area:
        assert v.severity is Severity.ERROR and v.conf is Conf.V
    else:
        assert v.ok


def test_mesh_sloped_face_normal_matches_minus_sin(cq):
    m = _mesh(_prism(cq, 60))
    down = m.face_normals[:, 2] < -0.1
    side = down & (m.triangles_center[:, 2] > 0.05)
    assert np.allclose(m.face_normals[side, 2], -math.sin(math.radians(60)), atol=1e-9)


@pytest.mark.parametrize("area,sev", [(1.0, None), (1.0001, Severity.ERROR), (240.0, Severity.ERROR)])
def test_region_area_threshold(ovh, area, sev):
    # "connected region area > 1 mm2 -> ERROR"; the 8 mm lip negative control is 240 mm2 (CAD_RULES §15)
    assert R.classify(ovh, {"overhang_area_mm2": area}).severity is sev


# --------------------------------------------------------------------------- cantilevered ceilings (FDM-BRG-01 text)
def test_cantilever_mask_adds_ceilings_above_the_bed(ovh):
    """CAD_RULES FDM-BRG-01: 'A ceiling held on fewer than 2 opposite sides is judged as an overhang (FDM-OVH-01)'."""
    th = R.thresholds(ovh)
    nz, cz = [-1.0, -1.0, -1.0, _normal_z(60)], [5.0, 5.0, 0.01, 5.0]
    assert R.overhang_facets(nz, cz, 0.0, th).tolist() == [False, False, False, True]          # no mask: ceilings out
    got = R.overhang_facets(nz, cz, 0.0, th, cantilever=[True, False, True, False])
    assert got.tolist() == [True, False, False, True]          # the bed facet stays out; non-ceilings are unaffected
    with pytest.raises(ValueError, match="shape"):
        R.overhang_facets(nz, cz, 0.0, th, cantilever=[True])


def _box(cq, x0, y0, z0, x1, y1, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def _lip(cq, chamfer: bool = False):
    """CAD_RULES §15 negative control: a 10 x 30 x 20 block on the bed with an 8 mm lip (30 mm wide, 3 thick) at the
    top of its +X face. Underside = 8 x 30 = 240 mm2 of n_z = -1, held on ONE side only. chamfer: the same lip with a
    45 deg support under it (the FDM-OVH-01 fix hint) - nothing left to flag."""
    body = _box(cq, 0, 0, 0, 10, 30, 20).union(_box(cq, 10, 0, 17, 18, 30, 20))
    if chamfer:
        wedge = cq.Workplane("XZ").polyline([(10, 17), (18, 17), (10, 9)]).close().extrude(-30)
        body = body.union(wedge)
    return body.val()


def _bridge(cq):
    """Two 5 x 30 pillars 10 mm apart under a 2 mm slab: a 10 x 30 ceiling held on two opposite sides."""
    return _box(cq, 0, 0, 0, 5, 30, 10).union(_box(cq, 15, 0, 0, 20, 30, 10)).union(
        _box(cq, 0, 0, 10, 20, 30, 12)).val()


def test_8mm_lip_gives_240mm2_and_error_through_the_shared_path(cq, rules, ovh):
    """§15 numbers through cadforge.rules end to end: mesh -> ceiling support -> overhang_facets(cantilever=...) ->
    connected regions -> classify. Before the fix the shared helper dropped the ceiling and returned 0 mm2."""
    m = _mesh(_lip(cq))
    assert m.is_watertight and m.volume == pytest.approx(10 * 30 * 20 + 8 * 30 * 3, rel=1e-9)
    th = R.thresholds(ovh)
    min_sup = R.thresholds(rules["FDM-BRG-01"])["min_opposite_supports"]
    plain = R.overhang_facets(m.face_normals[:, 2], m.triangles_center[:, 2], m.bounds[0][2], th)
    assert float(m.area_faces[plain].sum()) == 0.0                   # the old path: the lip is invisible
    ceil = R.ceiling_regions(m, th["ceiling_nz"], th["bed_tol"])
    assert len(ceil) == 1 and ceil[0]["area"] == pytest.approx(240.0, abs=1e-9)
    assert ceil[0]["opposite_supports"] == 1 and ceil[0]["supported_len"] == pytest.approx(30.0, abs=1e-9)
    assert R.classify(rules["FDM-BRG-01"], {"span_mm": 8.0, "opposite_supports": 1}).ok     # BRG hands it to OVH
    regions = R.overhang_regions(m, th, min_sup)
    assert [round(r["area"], 9) for r in regions] == [240.0]
    v = R.classify(ovh, {"overhang_area_mm2": regions[0]["area"]})
    assert v.severity is Severity.ERROR and v.conf is Conf.V


def test_bridge_ceiling_is_not_an_overhang(cq, rules, ovh):
    m = _mesh(_bridge(cq))
    assert m.is_watertight
    th = R.thresholds(ovh)
    ceil = R.ceiling_regions(m, th["ceiling_nz"], th["bed_tol"])
    assert len(ceil) == 1 and ceil[0]["area"] == pytest.approx(300.0, abs=1e-9)
    assert ceil[0]["opposite_supports"] == 2 and ceil[0]["supported_len"] == pytest.approx(60.0, abs=1e-9)
    assert R.overhang_regions(m, th, R.thresholds(rules["FDM-BRG-01"])["min_opposite_supports"]) == []


def test_45_deg_supported_lip_passes(cq, rules, ovh):
    m = _mesh(_lip(cq, chamfer=True))
    assert m.is_watertight
    th = R.thresholds(ovh)
    assert R.ceiling_regions(m, th["ceiling_nz"], th["bed_tol"]) == []
    assert R.overhang_regions(m, th, R.thresholds(rules["FDM-BRG-01"])["min_opposite_supports"]) == []


def test_60_deg_prism_regions_match_the_facet_test(cq, rules, ovh):
    m = _mesh(_prism(cq, 60))
    regions = R.overhang_regions(m, R.thresholds(ovh), R.thresholds(rules["FDM-BRG-01"])["min_opposite_supports"])
    assert [round(r["area"], 6) for r in regions] == [200.0]
