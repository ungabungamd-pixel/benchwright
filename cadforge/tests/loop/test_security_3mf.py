"""Regression tests for SECURITY_TODO.md #6: resource exhaustion in the `cadforge check` 3MF reader.

The original reader expanded <components> recursively with only a nesting-depth cap (16), so a small crafted file
(16 levels x 10 components) expanded to 10**16 instances; the later fix capped the wrong dimension (depth / file
size) and left the EXPANDED instance / vertex / triangle count unbounded. Now the whole file's expanded size is
counted per object once (cadforge.guards.expanded_totals) and refused before anything is built; each object's mesh
is parsed once and reused per instance; the decompressed model size and its tag count are capped before parsing.
Every bomb here must be refused quickly with a clear error (and exit 2 from `cadforge check`), never expanded.
"""
from __future__ import annotations

import time
import zipfile
from pathlib import Path

import pytest

from cadforge import guards
from cadforge.loop import checkfile
from cadforge.loop.checkfile import load_3mf

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
FAST_S = 10.0          # generous for a loaded CI box; the unpatched reader never finishes (10**16 instances)


def _mesh_xml(m) -> str:
    vs = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in m.vertices)
    ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
    return f"<mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh>"


def _write(path: Path, objects: list[str], build: list[str]) -> Path:
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}"><resources>'
           f'{"".join(objects)}</resources><build>{"".join(build)}</build></model>')
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", xml)
    return path


def _components(oid: int, refs: list[tuple[int, str | None]], name: str | None = None) -> str:
    cs = "".join(f'<component objectid="{r}"' + (f' transform="{t}"' if t else "") + "/>" for r, t in refs)
    nm = f' name="{name}"' if name else ""
    return f'<object id="{oid}"{nm} type="model"><components>{cs}</components></object>'


def _refused(f: Path, match: str):
    t0 = time.monotonic()
    with pytest.raises(ValueError, match=match):
        load_3mf(f)
    assert time.monotonic() - t0 < FAST_S


@pytest.fixture(scope="module")
def tri():
    import trimesh
    return trimesh.creation.box((10, 10, 10))


def test_billion_laughs_16_levels_x_10_components_is_refused_quickly(tmp_path, tri, capsys):
    """The SECURITY_TODO test: 16 levels x 10 components each (a few KB) must not expand 10**16 instances."""
    objs = [f'<object id="0" type="model">{_mesh_xml(tri)}</object>']
    for lvl in range(1, 17):
        objs.append(_components(lvl, [(lvl - 1, None)] * 10))
    f = _write(tmp_path / "laughs.3mf", objs, ['<item objectid="16"/>'])
    assert f.stat().st_size < 10_000
    _refused(f, r"expands to .* instances")
    from cadforge.cli import main
    t0 = time.monotonic()
    assert main(["check", str(f), "--engine", "builtin"]) == 2
    assert time.monotonic() - t0 < FAST_S
    assert "expands to" in capsys.readouterr().err


def test_shallow_small_file_over_the_triangle_budget_is_refused(tmp_path):
    """The re-flag: depth 1 and well under every byte cap, yet 4000 x 1280 = 5.12M triangles once placed. A cap on
    depth / file size alone lets this through; the expanded-triangle budget does not."""
    import trimesh
    sph = trimesh.creation.icosphere(subdivisions=3)
    assert len(sph.faces) == 1280
    objs = [f'<object id="1" type="model">{_mesh_xml(sph)}</object>', _components(2, [(1, None)] * 4000)]
    f = _write(tmp_path / "wide.3mf", objs, ['<item objectid="2"/>'])
    assert f.stat().st_size < 1_000_000
    assert 4000 * 1280 > checkfile.MESH_LIMITS.triangles and 4001 <= checkfile.MESH_LIMITS.instances
    _refused(f, r"expands to 5,120,000 triangles")


def test_instance_budget_is_on_the_expanded_count(tmp_path):
    objs = ['<object id="1" type="model"><mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/>'
            '<vertex x="0" y="1" z="0"/></vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh>'
            '</object>', _components(2, [(1, None)] * 10_001)]
    _refused(_write(tmp_path / "many.3mf", objs, ['<item objectid="2"/>']), r"expands to 10,002 instances")


def test_component_cycle_is_refused(tmp_path, tri):
    objs = [f'<object id="1" type="model">{_mesh_xml(tri)}</object>', _components(2, [(1, None), (3, None)]),
            _components(3, [(2, None)])]
    _refused(_write(tmp_path / "cycle.3mf", objs, ['<item objectid="2"/>']), r"cycle|deeper than 16")


def test_nesting_deeper_than_16_is_still_refused(tmp_path, tri):
    objs = [f'<object id="0" type="model">{_mesh_xml(tri)}</object>']
    objs += [_components(i, [(i - 1, None)]) for i in range(1, 18)]
    _refused(_write(tmp_path / "deep.3mf", objs, ['<item objectid="17"/>']), r"nesting deeper than 16")
    objs16 = objs[:17]                                                 # exactly 16 levels: allowed
    sols = load_3mf(_write(tmp_path / "deep16.3mf", objs16, ['<item objectid="16"/>']))
    assert len(sols) == 1 and len(sols[0][1].faces) == 12


def test_tag_flood_is_refused_before_parsing(tmp_path):
    """Parse memory: within the byte cap, a flood of tiny elements is refused by counting tags, not parsed."""
    flood = b"<a/>" * (checkfile.MAX_3MF_XML_TAGS + 1)
    xml = b'<?xml version="1.0"?><model unit="millimeter"><resources>' + flood + b"</resources><build/></model>"
    assert len(xml) < checkfile.MAX_3MF_MODEL_BYTES
    f = tmp_path / "flood.3mf"
    with zipfile.ZipFile(f, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", xml)
    _refused(f, r"XML tags")


def test_model_byte_cap_is_realistic():
    assert checkfile.MAX_3MF_MODEL_BYTES <= 256 * 1024 ** 2         # was 2 GiB


def test_instanced_components_still_load_with_their_transforms(tmp_path, tri):
    """Positive control for the per-object mesh cache: one object placed twice by components, plus a build-item
    transform, gives one solid with both copies in place."""
    objs = [f'<object id="1" name="cube" type="model">{_mesh_xml(tri)}</object>',
            _components(2, [(1, None), (1, "1 0 0 0 1 0 0 0 1 20 0 0")], name="pair")]
    sols = load_3mf(_write(tmp_path / "pair.3mf", objs, ['<item objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 5"/>',
                                                         '<item objectid="1"/>']))
    assert [n for n, _ in sols] == ["pair", "cube"]
    m = sols[0][1]
    assert len(m.faces) == 24
    assert list(m.bounds[0]) == pytest.approx([-5, -5, 0]) and list(m.bounds[1]) == pytest.approx([25, 5, 10])
    assert list(sols[1][1].bounds[0]) == pytest.approx([-5, -5, -5])


def test_expanded_totals_is_a_plain_memoized_count():
    """The reusable guard: 30 levels x 10 references costs 30 own() calls, never 10**30 expansions."""
    calls = []

    def own(o):
        calls.append(o)
        return (8, 12) if o == "0" else (0, 0)
    comps = {str(i): [str(i - 1)] * 10 for i in range(1, 31)}
    tot = guards.expanded_totals(["30"], own, lambda o: comps.get(o, []), max_depth=40)
    assert tot["triangles"] == 12 * 10 ** 30 and tot["instances"] == sum(10 ** k for k in range(31))
    assert sorted(calls, key=int) == [str(i) for i in range(31)]
    with pytest.raises(guards.UnsafePath, match="triangles"):
        guards.check_mesh_budget({"instances": 1, "vertices": 8, "triangles": 5_000_001})
