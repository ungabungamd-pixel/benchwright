"""Regression tests for SECURITY_TODO.md #4 and #5 (each reproduces the original attack and checks it now fails safely):

#4 path traversal on export: part/member/spec names read from a frozen child's interface.json were joined into
   parts/<name>.<ext>, so `../../x` wrote outside the export folder. Now LeafInfo refuses unsafe names on load and
   export_node refuses any part file that resolves outside parts/ (cadforge.guards).
#5 symlink following on fcrun output staging: `staged.is_file()` followed a planted link and `shutil.move` then
   moved whatever it pointed to. Now an output is copied out only if it is a plain regular file inside the workdir
   (no symlink, junction or extra hard link), and never into a dest that is a symlink.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from cadforge import guards
from cadforge.assembly import fcrun, refs
from cadforge.assembly.scene import LeafInfo, NodeInterface, load_scene
from cadforge.export import export_node, freeze_node, out_dir

TRAVERSAL = ["../../../evil", "..\\..\\..\\evil", "sub/evil", "sub\\evil", "..", ".", "...", "", "C:evil",
             "/abs/evil", "C:/abs/evil", "ev il", "evil\x00"]


def _can_symlink(tmp: Path) -> bool:
    try:
        (tmp / "_probe_t").write_text("x", encoding="utf-8")
        os.symlink(tmp / "_probe_t", tmp / "_probe_l")
        return True
    except (OSError, NotImplementedError):
        return False


def _dir_link(target: Path, link: Path) -> None:
    """A directory link the sandboxed process could make without privileges: a junction on Windows, else a
    symlink."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi
        _winapi.CreateJunction(str(target), str(link))


# ------------------------------------------------------------------------------------------------ #4 unit
@pytest.mark.parametrize("bad", TRAVERSAL + [None, 3])
def test_safe_name_refuses_traversal_and_separators(bad):
    with pytest.raises(guards.UnsafePath):
        guards.safe_name(bad)


@pytest.mark.parametrize("ok", ["base", "so0", "fp1_insert", "ISO4762-M3", "part.v2", "a..b"])
def test_safe_name_keeps_real_names(ok):
    assert guards.safe_name(ok) == ok


def test_safe_spec_allows_ref_ids_but_no_paths():
    for ok in ("ISO4762-M3", "CNCK-M3x5.7", "ISO4032-M3", "pcb:carrier", "nema17"):
        assert guards.safe_spec(ok) == ok
    for bad in ("../../x", "a/b", "a\\b", "..", "x y"):
        with pytest.raises(guards.UnsafePath):
            guards.safe_spec(bad)


@pytest.mark.parametrize("field", ["part", "member", "spec"])
@pytest.mark.parametrize("bad", ["../../../evil", "..\\..\\evil", "a/b", ".."])
def test_leafinfo_refuses_unsafe_names_on_load(field, bad):
    good = {"member": "kid", "part": "base", "kind": "part", "spec": "ISO4762-M3"}
    LeafInfo.model_validate(good)
    with pytest.raises(ValueError, match="unsafe"):
        LeafInfo.model_validate({**good, field: bad})


def test_node_interface_refuses_an_unsafe_swept_name():
    NodeInterface.model_validate({"node": "kid", "content_hash": "h", "swept": "swept.step"})
    for bad in ("../../../secret.step", "..\\secret.step", "/etc/secret.step"):
        with pytest.raises(ValueError, match="unsafe"):
            NodeInterface.model_validate({"node": "kid", "content_hash": "h", "swept": bad})


def test_contained_path_refuses_escape(tmp_path):
    base = tmp_path / "parts"
    base.mkdir()
    assert guards.contained_path(base, "base.stl") == base / "base.stl"
    for bad in ("../evil.stl", "..\\evil.stl", "a/b.stl", str(tmp_path / "abs.stl")):
        with pytest.raises(guards.UnsafePath):
            guards.contained_path(base, bad)


def test_contained_path_refuses_a_planted_symlink_out(tmp_path):
    if not _can_symlink(tmp_path):
        pytest.skip("this account cannot create symlinks (Windows without developer mode)")
    base = tmp_path / "parts"
    base.mkdir()
    os.symlink(tmp_path / "outside.stl", base / "base.stl")
    with pytest.raises(guards.UnsafePath, match="outside"):
        guards.contained_path(base, "base.stl")


# ------------------------------------------------------------------------------------------------ #4 end to end
@pytest.fixture(scope="module")
def frozen(asm_ctx, tmp_path_factory):
    """E1 frozen as child `kid` of a deck root `top` (the real export path of a frozen child's parts)."""
    root = tmp_path_factory.mktemp("sec4")
    lay = refs.write_e1(root, asm_ctx["S"], asm_ctx["P"], name="kid")
    files = freeze_node(lay, "kid", profile=asm_ctx["P"], sizes=asm_ctx["S"])
    refs.write_deck(lay, asm_ctx["S"], asm_ctx["P"], child="kid", head_pockets=True, name="top")
    return {"lay": lay, "iface": files["interface"], "pristine": files["interface"].read_text(encoding="utf-8"),
            "ctx": asm_ctx}


def _escaped(pdir: Path, name: str) -> list[Path]:
    """Every place a traversal name could have landed (as written by the old export loop)."""
    hits = []
    for ext in ("stl", "3mf", "step"):
        try:
            p = (pdir / f"{name}.{ext}").resolve()
        except (OSError, ValueError):
            continue
        if p.exists() and pdir.resolve() not in p.parents:
            hits.append(p)
    return hits


@pytest.mark.parametrize("bad", ["../../../evil4", "..\\..\\..\\evil4w", "deep/../../../../evil4d"])
def test_traversal_part_name_in_interface_json_is_refused_and_writes_nothing_outside(frozen, bad):
    lay, ctx = frozen["lay"], frozen["ctx"]
    d = json.loads(frozen["pristine"])
    assert d["leaf_info"]["base"]["kind"] == "part"
    d["leaf_info"]["base"]["part"] = bad                           # the attack: a crafted child interface.json
    frozen["iface"].write_text(json.dumps(d), encoding="utf-8")
    pdir = out_dir(lay, "top") / "parts"
    try:
        with pytest.raises(ValueError, match="unsafe"):
            export_node(lay, "top", ["stl", "3mf", "step"], profile=ctx["P"], sizes=ctx["S"], verify=False)
        with pytest.raises(ValueError, match="unsafe"):
            load_scene(lay, "top")                                 # refused on load, before any engine run
        assert _escaped(pdir, bad) == []
        assert not list(lay.root.parent.glob("evil4*")) and not list(lay.root.glob("evil4*"))
    finally:
        frozen["iface"].write_text(frozen["pristine"], encoding="utf-8")


def test_export_refuses_an_escaping_part_name_even_past_the_loader(frozen, monkeypatch):
    """Defence in depth: a name that reaches export_node by any other route is checked again before ANY part file
    is written, and every file must resolve inside parts/."""
    import cadforge.export as X
    lay, ctx = frozen["lay"], frozen["ctx"]
    real = X.part_leaves

    def evil(eng):
        out = real(eng)
        return [("../../../evil4x" if n == "plate" else n, l) for n, l in out]
    monkeypatch.setattr(X, "part_leaves", evil)
    pdir = out_dir(lay, "top") / "parts"
    before = {p: p.stat().st_mtime_ns for p in pdir.glob("*")} if pdir.is_dir() else {}
    with pytest.raises(guards.UnsafePath, match="part name"):
        export_node(lay, "top", ["stl", "3mf", "step"], profile=ctx["P"], sizes=ctx["S"], verify=False)
    assert _escaped(pdir, "../../../evil4x") == []
    after = {p: p.stat().st_mtime_ns for p in pdir.glob("*")} if pdir.is_dir() else {}
    assert after == before                                          # nothing written at all for this export


def test_clean_frozen_child_still_exports(frozen):
    lay, ctx = frozen["lay"], frozen["ctx"]
    paths = export_node(lay, "top", ["stl", "step"], profile=ctx["P"], sizes=ctx["S"], verify=False)
    pdir = (out_dir(lay, "top") / "parts").resolve()
    assert {"stl/base", "stl/plate", "stl/deck", "step/so0"} <= set(paths)
    assert all(pdir in Path(p).resolve().parents for k, p in paths.items() if k.startswith(("stl/", "step/")))


# ------------------------------------------------------------------------------------------------ #5 unit
@pytest.fixture
def box(tmp_path):
    wd = tmp_path / "wd"
    (wd / "out").mkdir(parents=True)
    host = tmp_path / "host"
    host.mkdir()
    secret = host / "assembly.FCStd"
    secret.write_bytes(b"HOST SECRET")
    return {"wd": wd, "host": host, "secret": secret, "dest": tmp_path / "proj" / "out" / "assembly.FCStd"}


def _secret_intact(box) -> bool:
    return box["secret"].is_file() and box["secret"].read_bytes() == b"HOST SECRET"


def test_copy_out_copies_a_plain_file(box):
    staged = box["wd"] / "out" / "assembly.FCStd"
    staged.write_bytes(b"PK fcstd")
    guards.copy_out_regular_file(staged, box["dest"], box["wd"])
    assert box["dest"].read_bytes() == b"PK fcstd"
    assert not list(box["dest"].parent.glob(".*.part"))             # no temp file left behind


def test_staged_hard_link_to_a_host_file_is_refused(box):
    staged = box["wd"] / "out" / "assembly.FCStd"
    os.link(box["secret"], staged)
    with pytest.raises(guards.UnsafePath, match="hard link"):
        guards.copy_out_regular_file(staged, box["dest"], box["wd"])
    assert not box["dest"].exists() and _secret_intact(box)


def test_staged_dir_junction_out_of_the_workdir_is_refused(box):
    os.rmdir(box["wd"] / "out")
    _dir_link(box["host"], box["wd"] / "out")                      # out/ -> a host directory
    staged = box["wd"] / "out" / "assembly.FCStd"
    assert staged.is_file()                                         # what the old loop checked: it follows the link
    with pytest.raises(guards.UnsafePath, match="outside the sandbox"):
        guards.copy_out_regular_file(staged, box["dest"], box["wd"])
    assert not box["dest"].exists() and _secret_intact(box)


def test_staged_symlink_to_a_host_file_is_refused(box):
    if not _can_symlink(box["wd"]):
        pytest.skip("this account cannot create symlinks (Windows without developer mode); junction case covered")
    staged = box["wd"] / "out" / "assembly.FCStd"
    os.symlink(box["secret"], staged)
    with pytest.raises(guards.UnsafePath, match="not a regular file"):
        guards.copy_out_regular_file(staged, box["dest"], box["wd"])
    assert not box["dest"].exists() and _secret_intact(box)


def test_dest_that_is_a_symlink_is_refused(box):
    if not _can_symlink(box["wd"]):
        pytest.skip("this account cannot create symlinks (Windows without developer mode)")
    staged = box["wd"] / "out" / "assembly.FCStd"
    staged.write_bytes(b"PK fcstd")
    box["dest"].parent.mkdir(parents=True)
    os.symlink(box["secret"], box["dest"])
    with pytest.raises(guards.UnsafePath, match="destination"):
        guards.copy_out_regular_file(staged, box["dest"], box["wd"])
    assert _secret_intact(box)


def test_staged_directory_is_refused(box):
    staged = box["wd"] / "out" / "assembly.FCStd"
    staged.mkdir()
    with pytest.raises(guards.UnsafePath, match="not a regular file"):
        guards.copy_out_regular_file(staged, box["dest"], box["wd"])


# ------------------------------------------------------------------------------------------------ #5 through run_job
def _fake_sandbox(plant):
    """A stand-in for the sandboxed freecadcmd: it runs `plant(workdir)` (the attack) and reports success."""
    def run(argv, workdir, extra_env, timeout):
        plant(Path(workdir))
        return {"returncode": 0, "timed_out": False, "stdout": "", "stderr": "", "wall_s": 0.0,
                "backend": "fake", "enforced": []}
    return run


def _run(monkeypatch, box, plant):
    monkeypatch.setattr(fcrun, "_sandbox_run", _fake_sandbox(plant))
    return fcrun.run_job({"mode": "build", "out": str(box["dest"])}, freecadcmd="freecadcmd-fake", retries=0)


def test_run_job_copies_a_real_output(monkeypatch, box):
    def plant(wd):
        (wd / "out" / "assembly.FCStd").write_bytes(b"PK fcstd")
        (wd / "result.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    r = _run(monkeypatch, box, plant)
    assert r["ok"] is True and box["dest"].read_bytes() == b"PK fcstd"


def test_run_job_does_not_move_a_host_file_through_a_junction(monkeypatch, box):
    """The original attack: out/ (or out/<name>) points at a host file; the old loop moved the HOST file into the
    project. Now the job fails, the host file stays where it is and nothing reaches dest."""
    def plant(wd):
        os.rmdir(wd / "out")
        _dir_link(box["host"], wd / "out")
        (wd / "result.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    r = _run(monkeypatch, box, plant)
    assert r["ok"] is False and r.get("unsafe_output") and "refused" in r["error"]
    assert not box["dest"].exists() and _secret_intact(box)


def test_run_job_refuses_a_hard_linked_output(monkeypatch, box):
    def plant(wd):
        os.link(box["secret"], wd / "out" / "assembly.FCStd")
        (wd / "result.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    r = _run(monkeypatch, box, plant)
    assert r["ok"] is False and "hard link" in r["error"]
    assert not box["dest"].exists() and _secret_intact(box)


def test_run_job_refuses_a_result_json_linked_to_a_host_file(monkeypatch, box):
    """result.json is sandbox output too: a link to a host JSON file must not be read into the result."""
    host_json = box["host"] / "settings.json"
    host_json.write_text(json.dumps({"ok": True, "token": "HOST-TOKEN"}), encoding="utf-8")

    def plant(wd):
        os.link(host_json, wd / "result.json")
    r = _run(monkeypatch, box, plant)
    assert r["ok"] is False and "HOST-TOKEN" not in json.dumps(r)
    assert json.loads(host_json.read_text(encoding="utf-8"))["token"] == "HOST-TOKEN"
