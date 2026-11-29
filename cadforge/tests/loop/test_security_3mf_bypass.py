"""Regression tests for the SECURITY_TODO.md #6 re-flags (the attacker broke the first 3MF fix twice):

1. DTD / tag-cap bypass by encoding. The DTD guard was a byte regex and the tag cap counted raw b'<': both are
   blind to a UTF-16 model part (expat detects it from the BOM). Internal entities then expanded into far more
   elements than the '<' count saw: a 2.4 KB zip made ElementTree build 20M elements (2.43 GiB) and was ACCEPTED.
   Now the part is streamed through guards.parse_xml: any DOCTYPE / entity declaration is refused AT THE PARSER
   whatever the encoding, only UTF-8 / UTF-16 are accepted, and elements are counted as they are parsed.
2. The loader budget was far above what `cadforge check` can measure: a 12 KB 3MF (one 1280-triangle object placed
   200x, 5% of the triangle budget) needed > 9 GiB in the ray thin-wall test, 9.9M <vertex> under the tag cap used
   6.6 GiB before the vertex budget refused it (the whole ElementTree was built first), and 10k build items took
   minutes. Now the check has its own budget (guards.CheckBudget: solids, triangles, instances; ray and section work
   spent across the file, batched), the thin-wall rays are cast in bounded batches, the section-loop nesting and the
   ceiling support tests are no longer quadratic, and vertices / triangles are counted while streaming.
"""
from __future__ import annotations

import time
import tracemalloc
import zipfile
from pathlib import Path

import pytest

from cadforge import guards
from cadforge.loop import checkfile
from cadforge.loop.checkfile import check_file_builtin, load_3mf

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
FAST_S = 10.0


def _zip(path: Path, data: bytes) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", data)
    return path


def _mesh_xml(m) -> str:
    vs = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in m.vertices)
    ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
    return f"<mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh>"


def _model(objects: str, build: str, decl: str = '<?xml version="1.0" encoding="UTF-8"?>') -> str:
    return f'{decl}<model unit="millimeter" xmlns="{NS}"><resources>{objects}</resources><build>{build}</build></model>'


def _entity_bomb(levels: int, encoding: str = "UTF-16") -> str:
    """a6_utf16_dtd.py: e0 = '&#60;x/>' (an element), eN = 10 x e(N-1): 10**levels elements from a few hundred
    bytes, and a byte regex never sees '<!DOCTYPE' in UTF-16."""
    ents = ['<!ENTITY e0 "&#60;x/>">'] + [f'<!ENTITY e{i} "{("&e%d;" % (i - 1)) * 10}">' for i in range(1, levels + 1)]
    return (f'<?xml version="1.0" encoding="{encoding}"?>\n<!DOCTYPE model [' + "".join(ents) + ']>\n'
            f'<model unit="millimeter" xmlns="{NS}"><resources>&e{levels};</resources><build/></model>')


@pytest.fixture(scope="module")
def sphere():
    import trimesh
    s = trimesh.creation.icosphere(subdivisions=3)
    assert len(s.faces) == 1280
    return s


# ------------------------------------------------------------------------------------------- 1. DTD by encoding
@pytest.mark.parametrize("enc,codec", [("UTF-16", "utf-16"), ("UTF-16", "utf-16-be"), ("UTF-16", "utf-16-le")])
def test_utf16_entity_bomb_is_refused_at_the_parser(tmp_path, capsys, enc, codec):
    data = _entity_bomb(5, enc).encode(codec)
    import re
    assert not re.search(rb"<!(DOCTYPE|ENTITY)", data, re.I)               # the old guard is blind to it
    assert data.count(b"<") < 50                                            # ... and so is the raw tag count
    f = _zip(tmp_path / "bomb16.3mf", data)
    t0 = time.monotonic()
    with pytest.raises(ValueError, match="DTD"):
        load_3mf(f)
    assert time.monotonic() - t0 < FAST_S
    from cadforge.cli import main
    assert main(["check", str(f), "--engine", "builtin"]) == 2           # refused, not "CHECK-FAIL no solids"
    assert "DTD" in capsys.readouterr().err


def test_utf8_dtd_and_external_entities_are_still_refused(tmp_path):
    for i, x in enumerate([_entity_bomb(3, "UTF-8"),
                           '<?xml version="1.0"?><!DOCTYPE model SYSTEM "http://127.0.0.1/x.dtd"><model/>',
                           '<?xml version="1.0"?><!DOCTYPE model [<!ENTITY x SYSTEM "file:///C:/Windows/win.ini">]>'
                           '<model>&x;</model>']):
        with pytest.raises(ValueError, match="DTD"):
            load_3mf(_zip(tmp_path / f"d{i}.3mf", x.encode("utf-8")))


def test_parse_xml_refuses_a_dtd_whatever_the_byte_checks_see():
    """The reusable guard on its own (no byte pre-check in front): DOCTYPE in UTF-16 is refused before any entity
    is expanded - no element callback ever runs."""
    seen = []
    with pytest.raises(guards.UnsafePath, match="DTD"):
        guards.parse_xml(_entity_bomb(6).encode("utf-16"), lambda t, a: seen.append(t), max_elements=10 ** 9)
    assert seen == []


def test_parse_xml_counts_elements_and_depth_while_parsing():
    n = []
    data = b"<r>" + b"<a/>" * 50 + b"</r>"
    assert guards.parse_xml(data, lambda t, a: n.append(t), max_elements=51) == 51
    with pytest.raises(guards.UnsafePath, match="more than 50 XML elements"):
        guards.parse_xml(data, lambda t, a: None, max_elements=50)
    with pytest.raises(guards.UnsafePath, match="deeper than 8"):
        guards.parse_xml(b"<a>" * 9 + b"</a>" * 9, lambda t, a: None, max_elements=100, max_depth=8)
    with pytest.raises(guards.UnsafePath, match="encoding"):
        guards.parse_xml('<?xml version="1.0" encoding="ISO-8859-1"?><r/>'.encode("latin-1"), lambda t, a: None,
                         max_elements=10)
    with pytest.raises(ValueError, match="well-formed"):
        guards.parse_xml(b"<r><a></r>", lambda t, a: None, max_elements=10)


def test_a_utf16_model_without_a_dtd_still_loads(tmp_path):
    """Positive control: UTF-16 is a legal OPC encoding, and the streaming reader keeps the same geometry."""
    import trimesh
    box = trimesh.creation.box((10, 10, 10))
    x = _model(f'<object id="1" name="cube" type="model">{_mesh_xml(box)}</object>',
               '<item objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 5"/>', '<?xml version="1.0" encoding="UTF-16"?>')
    sols = load_3mf(_zip(tmp_path / "u16.3mf", x.encode("utf-16")))
    assert [n for n, _ in sols] == ["cube"] and len(sols[0][1].faces) == 12
    assert list(sols[0][1].bounds[0]) == pytest.approx([-5, -5, 0])


# ------------------------------------------------------------------------------------------- 2. parse memory
def test_a_flat_vertex_flood_is_parsed_into_compact_arrays(tmp_path):
    """a6_bigflat.py, scaled: 1M <vertex> elements (27 MB of XML, under every cap). The old reader built an
    ElementTree plus per-vertex Python lists first (6.6 GiB for 9.9M); the streaming reader keeps 24 B per vertex."""
    v = b'<vertex x="0" y="0" z="0"/>'
    head = f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}"><resources>'.encode()
    data = (head + b'<object id="1" type="model"><mesh><vertices>' + v * 1_000_000 +
            b'</vertices><triangles/></mesh></object></resources><build><item objectid="1"/></build></model>')
    f = _zip(tmp_path / "flat.3mf", data)
    del data
    tracemalloc.start()
    try:
        load_3mf(f)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 200 * 1024 ** 2, f"{peak / 2 ** 20:.0f} MiB"             # 27 MB of XML + 24 MB of floats + copies


def test_vertices_past_the_budget_are_refused_while_parsing(tmp_path):
    v = b'<vertex x="0" y="0" z="0"/>'
    head = f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}"><resources>'.encode()
    data = (head + b'<object id="1" type="model"><mesh><vertices>' + v * 20_001 +
            b'</vertices><triangles/></mesh></object></resources><build><item objectid="1"/></build></model>')
    lim = guards.MeshLimits(triangles=20_000, vertices=20_000, instances=100)
    with pytest.raises(ValueError, match="more than 20,000 vertices"):
        load_3mf(_zip(tmp_path / "v.3mf", data), lim)
    many = _model('<object id="1" type="model"><mesh><vertices/><triangles/></mesh></object>',
                  '<item objectid="1"/>' * 1001)
    with pytest.raises(ValueError, match="more than 1,000 objects / meshes / components / build items"):
        load_3mf(_zip(tmp_path / "items.3mf", many.encode()), lim)


def test_a_padded_transform_attribute_is_not_split_into_millions(tmp_path):
    """Same class, inside the byte cap: one transform attribute of 5M numbers (10 MB) used to be split() into
    5M strings and floats before its length was checked."""
    x = _model('<object id="1" type="model"><mesh><vertices/><triangles/></mesh></object>',
               f'<item objectid="1" transform="{"1 " * 5_000_000}"/>')
    f = _zip(tmp_path / "pad.3mf", x.encode())
    del x
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="bad transform"):
            load_3mf(f)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 120 * 1024 ** 2, f"{peak / 2 ** 20:.0f} MiB"


# ------------------------------------------------------------------------------------------- 2. check budget
def _instanced(tmp_path: Path, m, k: int, name: str) -> Path:
    """a6_bigsolid.py: one object placed k times by <components> in ONE build item (one solid)."""
    comps = "".join(f'<component objectid="1" transform="1 0 0 0 1 0 0 0 1 {3 * i} 0 0"/>' for i in range(k))
    x = _model(f'<object id="1" type="model">{_mesh_xml(m)}</object>'
               f'<object id="2" type="model"><components>{comps}</components></object>', '<item objectid="2"/>')
    return _zip(tmp_path / name, x.encode())


def test_instanced_solid_thin_wall_check_memory_is_bounded(tmp_path, sphere):
    """The attack shape at 1/8 scale (10 x 1280 triangles; the attacker's 80x used 6.0 GiB, 200x > 9 GiB): the
    unbatched ray test held every ray x triangle candidate at once (~670 MiB traced here). Batched it stays small,
    and the result per point is unchanged."""
    f = _instanced(tmp_path, sphere, 10, "inst10.3mf")
    tracemalloc.start()
    try:
        rep = check_file_builtin(f)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 300 * 1024 ** 2, f"{peak / 2 ** 20:.0f} MiB"
    assert rep.meta["n_solids"] == 1 and not rep.check_fail                 # within budget: fully measured


def test_thin_wall_points_not_paid_for_are_reported_never_passed(tmp_path, sphere):
    """Past the check's ray budget the remaining sample points are NOT measured, and the report says so (CHECK-FAIL,
    NOT CLEAN) instead of counting them as thick enough."""
    f = _instanced(tmp_path, sphere, 10, "inst10b.3mf")
    budget = guards.CheckBudget(ray_pairs=50_000, ray_batch_pairs=10_000)
    t0 = time.monotonic()
    rep = check_file_builtin(f, budget=budget)
    assert time.monotonic() - t0 < 60
    assert any("FDM-WALL-01 thin-wall rays cast at" in c and "NOT verified" in c for c in rep.check_fail)
    assert not rep.is_clean


def test_hole_sections_not_paid_for_are_reported_never_passed(tmp_path, sphere):
    f = _instanced(tmp_path, sphere, 4, "inst4.3mf")
    rep = check_file_builtin(f, budget=guards.CheckBudget(hole_segments=500))
    assert any("FDM-HOLE-01 mesh sections examined at" in c and "NOT verified" in c for c in rep.check_fail)
    assert not rep.is_clean


def test_more_build_items_than_a_check_measures_are_refused_quickly(tmp_path, capsys):
    """a6_manyitems.py: 10k one-box build items took ~6 min (36 ms per solid). A check now refuses more instances /
    solids than it measures, before building or measuring anything."""
    import trimesh
    box = _mesh_xml(trimesh.creation.box((10, 10, 10)))
    for n, match in ((checkfile.CHECK_BUDGET.instances + 1, "instances"), (checkfile.CHECK_BUDGET.solids + 1,
                                                                            "solids")):
        items = "".join(f'<item objectid="1" transform="1 0 0 0 1 0 0 0 1 {20 * (i % 100)} {20 * (i // 100)} 0"/>'
                        for i in range(n))
        f = _zip(tmp_path / f"items{n}.3mf", _model(f'<object id="1" type="model">{box}</object>', items).encode())
        t0 = time.monotonic()
        with pytest.raises(ValueError, match=match):
            check_file_builtin(f)
        assert time.monotonic() - t0 < FAST_S
        from cadforge.cli import main
        assert main(["check", str(f), "--engine", "builtin"]) == 2
        assert match in capsys.readouterr().err


def test_more_triangles_than_a_check_measures_are_refused_before_building(tmp_path, sphere):
    """The loader's 5M-triangle budget is far above what one check can measure: a check refuses past its own
    (budget.mesh_limits()) from the expanded count, before any mesh is built."""
    k = checkfile.CHECK_BUDGET.triangles // 1280 + 1
    assert k <= checkfile.CHECK_BUDGET.instances
    f = _instanced(tmp_path, sphere, k, "inst_many.3mf")
    t0 = time.monotonic()
    with pytest.raises(ValueError, match="triangles"):
        check_file_builtin(f)
    assert time.monotonic() - t0 < FAST_S


def test_check_budget_is_well_below_the_loader_budget():
    b, lim = checkfile.CHECK_BUDGET, checkfile.MESH_LIMITS
    assert b.triangles <= lim.triangles // 5 and b.instances <= lim.instances // 5
    assert b.mesh_limits().triangles == b.triangles and b.mesh_limits().instances == b.instances


def test_plan_ray_batches_is_a_plain_bounded_planner():
    assert guards.plan_ray_batches([3, 3, 3, 3], None, 6) == ([(0, 2), (2, 4)], 12)
    assert guards.plan_ray_batches([3, 3, 3, 3], 7, 6) == ([(0, 2)], 6)        # stops before the cap, says so
    assert guards.plan_ray_batches([10, 1, 1], None, 5) == ([(0, 1), (1, 3)], 12)   # one big ray: its own batch
    assert guards.plan_ray_batches(iter([5, 5, 5]), 4, 5) == ([], 0)


def test_bounded_measures_match_the_unbounded_ones(sphere):
    """Batching the rays and the linear section / ceiling tests change only the cost, never a result."""
    import numpy as np
    import trimesh

    from cadforge.loop import geom as G

    def unbatched(m, limit, n=1500, seed=1):            # the previous implementation: every ray in one call
        pts, fidx = trimesh.sample.sample_surface_even(m, n, seed=seed)
        th = np.asarray(trimesh.proximity.thickness(m, pts, exterior=False, normals=m.face_normals[fidx],
                                                    method="ray"), dtype=float)
        ok = np.isfinite(th)
        return (float(th[ok].min()) if ok.any() else None,
                [{"t": round(float(th[i]), 3), "at": [round(float(x), 3) for x in pts[i]]}
                 for i in np.nonzero(ok & (th < limit))[0]])
    ring = trimesh.creation.annulus(r_min=4.5, r_max=5, height=10)
    for m in (sphere, ring, trimesh.creation.box((20, 5, 1.0))):
        a = G.thin_wall_points(m, 1.2)
        b = G.thin_wall_points(m, 1.2, batch_pairs=50)
        assert (a["min"], a["below"]) == (b["min"], b["below"]) == unbatched(m, 1.2)
        assert a["n_measured"] == b["n_measured"] == a["n_sampled"]
