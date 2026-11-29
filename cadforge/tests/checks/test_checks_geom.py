"""The measuring kernel (cadforge.checks.geom) against analytic values."""
from __future__ import annotations

import math

import cadquery as cq
import numpy as np
import pytest

from cadforge.checks import geom as G
from cadforge.checks.geom import CheckFail


def box(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, pnt=cq.Vector(x0, y0, z0))


def test_common_volume_occt_is_exact():
    ov = G.common(box(0, 10, 0, 10, 0, 10), box(8, 18, 0, 10, 0, 10))
    assert ov.method == "occt" and ov.volume == pytest.approx(200.0, abs=1e-6)
    assert ov.bbox[0][0] == pytest.approx(8.0) and ov.centroid[0] == pytest.approx(9.0)


def test_touching_solids_have_no_common_volume():
    ov = G.common(box(0, 10, 0, 10, 0, 10), box(10, 20, 0, 10, 0, 10))
    assert ov.volume <= 1e-6


def test_mesh_fallback_agrees_and_is_marked():
    a, b = box(0, 10, 0, 10, 0, 10), box(8, 18, 0, 10, 0, 10)
    ov = G.common(a, b, force_mesh=True)
    assert ov.method == "mesh-checked" and ov.volume == pytest.approx(200.0, rel=1e-3)


def test_mesh_fallback_on_curved_overlap_is_close():
    a = cq.Solid.makeCylinder(3, 10)
    b = box(0, 10, -10, 10, 0, 10)
    exact = G.common(a, b).volume
    mesh = G.common(a, b, force_mesh=True, mesh_tol=0.01).volume
    assert exact == pytest.approx(math.pi * 9 * 10 / 2, rel=1e-9)
    assert mesh == pytest.approx(exact, rel=5e-3)


def test_both_boolean_paths_failing_is_check_fail(monkeypatch):
    def nope(*a, **k):
        raise RuntimeError("manifold says no")
    monkeypatch.setattr(G, "_mesh_common", nope)
    with pytest.raises(CheckFail):
        G.common(box(0, 1, 0, 1, 0, 1), box(0, 1, 0, 1, 0, 1), force_mesh=True)


def test_distance_and_closest_points():
    d, pa, pb = G.distance(box(0, 10, 0, 10, 0, 10), box(10.5, 20, 0, 10, 0, 10))
    assert d == pytest.approx(0.5) and pa[0] == pytest.approx(10) and pb[0] == pytest.approx(10.5)


def test_bbox_is_exact_not_triangulation_padded():
    s = cq.Workplane().box(10, 10, 10).edges("|Z").fillet(2).val()
    lo, hi = G.bbox(s)
    assert np.allclose(lo, [-5, -5, -5], atol=1e-7) and np.allclose(hi, [5, 5, 5], atol=1e-7)


def test_tessellation_is_watertight_with_face_map():
    s = cq.Workplane().box(20, 10, 5).faces(">Z").workplane().hole(3).val()
    fm = G.tessellate(s)
    assert fm.mesh.is_watertight and len(fm.face_ids) == len(fm.mesh.faces)
    assert fm.mesh.volume == pytest.approx(G.volume(s), rel=2e-3)
    assert set(fm.face_ids.tolist()) == set(range(len(G.faces(s))))


def test_cylinder_features_hole_vs_fillet_vs_pin():
    s = (cq.Workplane().box(20, 20, 10).edges("|Z").fillet(2).faces(">Z").workplane().hole(4)
         .faces(">Z").workplane().center(6, 6).circle(1).extrude(5)).val()
    feats = G.cylinder_features(s)
    holes = [f for f in feats if f.concave and f.is_full(260)]
    pins = [f for f in feats if not f.concave and f.is_full(260)]
    fillets = [f for f in feats if not f.concave and f.coverage_deg < 180]
    assert len(holes) == 1 and holes[0].d == pytest.approx(4.0)
    assert len(pins) == 1 and pins[0].d == pytest.approx(2.0)
    assert len(fillets) == 4 and all(f.d == pytest.approx(4.0) for f in fillets)
    assert abs(holes[0].axis[2]) == pytest.approx(1.0)


def test_circle_axes_collapse_both_rims_cad_py_method():
    s = cq.Workplane().box(20, 20, 10).faces(">Z").workplane().hole(4).val()
    axes = G.circle_axes(s)
    assert len(axes) == 1 and axes[0][0] == pytest.approx(2.0)
    assert np.allclose(axes[0][1], [0, 0, 1]) and np.allclose(axes[0][2], [0, 0, 0], atol=1e-9)


def test_canonical_axis_and_projected_point():
    d = G.canonical_axis([0, 0, -1])
    assert np.allclose(d, [0, 0, 1])
    assert np.allclose(G.axis_point([3, 4, 7], d), [3, 4, 0])


def test_line_offset_angle():
    off, ang = G.line_offset_angle((0, 0, 0), (0, 0, 1), (0.2, 0, 5), (0, 0, 1))
    assert off == pytest.approx(0.2) and ang == pytest.approx(0.0)
    off, ang = G.line_offset_angle((0, 0, 0), (0, 0, 1), (0, 0, 0), (math.sin(math.radians(2)), 0,
                                                                       math.cos(math.radians(2))))
    assert ang == pytest.approx(2.0)


def test_exact_ray_ligament_is_not_tessellation_limited():
    """A boss OD 7.2 around a 4.0 hole has a 1.6 ligament to 1e-6, not 1.55 like a 0.05 mm tessellation."""
    from cadforge.checks.fdm import ligament
    s = cq.Workplane().circle(3.6).circle(2.0).extrude(8).val()
    hole = [f for f in G.cylinder_features(s) if f.concave][0]
    lig, _ = ligament(s, hole)
    assert lig == pytest.approx(1.6, abs=1e-6)


def test_classifier_and_raycaster():
    s = box(0, 10, 0, 10, 0, 10)
    c = G.Classifier(s)
    assert c.inside((5, 5, 5)) and not c.inside((11, 5, 5))
    assert G.RayCaster(s).first((5, 5, 5), (1, 0, 0)) == pytest.approx(5.0)


def test_transforms_round_trip():
    m = G.rot_about((1, 2, 3), (0, 0, 1), 90) @ G.translation((1, 0, 0))
    t = G.mat_to_trsf(m)
    assert np.allclose(G.trsf_to_mat(t), m, atol=1e-12)
    moved = G.move(box(0, 1, 0, 1, 0, 1), m)
    assert G.volume(moved) == pytest.approx(1.0)
