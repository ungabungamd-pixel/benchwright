"""Regression tests for the unfixed sibling of SECURITY_TODO.md #5: sandbox outputs read without the guards.

`cadforge check` on an uploaded FCStd (checkfile.load_fcstd) runs freecadcmd in a cf_fc_* workdir, then read
fc_manifest.json with Path.is_file()/read_text() (which follow symlinks and hard links) and called
cq.Shape.importBrep(lf['brep']) on whatever path the manifest named - a host file outside the workdir, or a UNC path
(\\\\host\\share\\x.brep) that makes Windows authenticate to that host over SMB. The same class: fcrun import mode
(export.verify_step_roundtrip) imported result['leaves'][i]['brep'] from result.json.

Now the manifest and every BREP are read only as plain regular files inside the workdir (cadforge.guards), the BREP
path is checked lexically before anything touches the filesystem, and the bytes are parsed from memory.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from cadforge import guards
from cadforge.loop import checkfile

cq = pytest.importorskip("cadquery")


@pytest.fixture
def host(tmp_path):
    """A host directory holding a real BREP and a JSON 'secret' (what a planted path or link would reach)."""
    h = tmp_path / "host"
    h.mkdir()
    cq.Workplane().box(7, 7, 7).val().exportBrep(str(h / "secret.brep"))
    (h / "settings.json").write_text(json.dumps({"leaves": [{"name": "HOST", "brep": str(h / "secret.brep")}]}),
                                     encoding="utf-8")
    return h


def _dir_link(target: Path, link: Path) -> None:
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi
        _winapi.CreateJunction(str(target), str(link))


def _fake_freecad(monkeypatch, plant):
    """load_fcstd with freecadcmd replaced by `plant(workdir)` (what the sandboxed export wrote)."""
    import forge_interfaces.env as env
    from forge_interfaces.sandbox import SandboxResult

    import cadforge.loop.sandbox_compat as sc
    monkeypatch.setattr(env, "freecadcmd", lambda: "freecadcmd-fake")

    def run(spec):
        plant(Path(spec.workdir))
        return SandboxResult(returncode=0, timed_out=False, stdout="", stderr="", wall_s=0.0, workdir=spec.workdir,
                             backend="subprocess", enforced=["timeout"])
    monkeypatch.setattr(sc, "run_subprocess", run)


def _manifest(wd: Path, leaves: list[dict]) -> None:
    (wd / "fc_manifest.json").write_text(json.dumps({"leaves": leaves, "joints": [], "skipped": [],
                                                     "link_targets": [], "notes": []}), encoding="utf-8")


def _no_path_import(monkeypatch) -> list:
    """Record every cq.Shape.importBrep call made with a PATH (the old code's way of reading a leaf)."""
    calls: list = []
    real = cq.Shape.importBrep.__func__

    def spy(cls, f):
        if not hasattr(f, "read"):
            calls.append(str(f))
        return real(cls, f)
    monkeypatch.setattr(cq.Shape, "importBrep", classmethod(spy))
    return calls


def test_a_real_leaf_inside_the_workdir_still_loads(tmp_path, monkeypatch):
    def plant(wd):
        cq.Workplane().box(2, 3, 4).val().exportBrep(str(wd / "leaf_0.brep"))
        _manifest(wd, [{"name": "part", "brep": str(wd / "leaf_0.brep")}])
    _fake_freecad(monkeypatch, plant)
    leaves, meta = checkfile.load_fcstd(tmp_path / "doc.FCStd")
    assert [n for n, _ in leaves] == ["part"] and leaves[0][1].Volume() == pytest.approx(24.0)


def test_a_manifest_naming_a_host_brep_is_refused(tmp_path, monkeypatch, host):
    calls = _no_path_import(monkeypatch)
    _fake_freecad(monkeypatch, lambda wd: _manifest(wd, [{"name": "x", "brep": str(host / "secret.brep")}]))
    with pytest.raises(guards.UnsafePath, match="outside the sandbox"):
        checkfile.load_fcstd(tmp_path / "doc.FCStd")
    assert calls == []


@pytest.mark.skipif(os.name != "nt", reason="UNC paths are a Windows thing")
def test_a_manifest_naming_a_unc_brep_is_refused_without_touching_it(tmp_path, monkeypatch):
    """\\\\host\\share\\x.brep would make the host authenticate over SMB the moment anything opens or stats it."""
    calls = _no_path_import(monkeypatch)
    unc = r"\\127.0.0.1\forge-test-share\x.brep"
    touched = []
    _fake_freecad(monkeypatch, lambda wd: _manifest(wd, [{"name": "x", "brep": unc}]))
    for fn in ("lstat", "stat", "open"):
        real = getattr(os, fn)

        def spy(p, *a, _real=real, **k):
            if isinstance(p, (str, os.PathLike)) and str(p).startswith("\\\\"):
                touched.append(str(p))
            return _real(p, *a, **k)
        monkeypatch.setattr(os, fn, spy)
    with pytest.raises(guards.UnsafePath, match="outside the sandbox"):
        checkfile.load_fcstd(tmp_path / "doc.FCStd")
    assert touched == [] and calls == []


def test_a_brep_hard_linked_to_a_host_file_is_refused(tmp_path, monkeypatch, host):
    def plant(wd):
        os.link(host / "secret.brep", wd / "leaf_0.brep")
        _manifest(wd, [{"name": "x", "brep": str(wd / "leaf_0.brep")}])
    _fake_freecad(monkeypatch, plant)
    with pytest.raises(guards.UnsafePath, match="hard link"):
        checkfile.load_fcstd(tmp_path / "doc.FCStd")


def test_a_brep_behind_a_planted_junction_is_refused(tmp_path, monkeypatch, host):
    def plant(wd):
        _dir_link(host, wd / "sub")
        _manifest(wd, [{"name": "x", "brep": str(wd / "sub" / "secret.brep")}])
    _fake_freecad(monkeypatch, plant)
    with pytest.raises(guards.UnsafePath, match="link"):
        checkfile.load_fcstd(tmp_path / "doc.FCStd")


def test_a_manifest_hard_linked_to_a_host_file_is_refused(tmp_path, monkeypatch, host):
    calls = _no_path_import(monkeypatch)
    _fake_freecad(monkeypatch, lambda wd: os.link(host / "settings.json", wd / "fc_manifest.json"))
    with pytest.raises(guards.UnsafePath, match="hard link"):
        checkfile.load_fcstd(tmp_path / "doc.FCStd")
    assert calls == []


def test_a_manifest_behind_a_junction_is_refused(tmp_path, monkeypatch, host):
    """The manifest name itself can only be a file or a link in the workdir: a directory junction named
    fc_manifest.json is not a regular file."""
    _fake_freecad(monkeypatch, lambda wd: _dir_link(host, wd / "fc_manifest.json"))
    with pytest.raises(guards.UnsafePath):
        checkfile.load_fcstd(tmp_path / "doc.FCStd")


def test_check_cli_refuses_the_planted_manifest(tmp_path, monkeypatch, host, capsys):
    """Through `cadforge check`: an unsafe sandbox output is an error (exit 2), never a report on a host file."""
    _fake_freecad(monkeypatch, lambda wd: _manifest(wd, [{"name": "x", "brep": str(host / "secret.brep")}]))
    doc = tmp_path / "doc.FCStd"
    doc.write_bytes(b"PK")
    from cadforge.cli import main
    assert main(["check", str(doc), "--engine", "builtin"]) == 2
    assert "outside the sandbox" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------- fcrun import mode
def test_fcrun_import_leaves_are_read_through_the_guards(tmp_path, host):
    """export.verify_step_roundtrip imports result['leaves'][i]['brep'] (written by the sandboxed freecadcmd into
    result.json): only a plain file inside that run's workdir is read."""
    from cadforge.export import fc_leaf_shape
    wd = tmp_path / "cadforge_fc_x"
    wd.mkdir()
    cq.Workplane().box(1, 2, 3).val().exportBrep(str(wd / "leaf_000.brep"))
    res = {"ok": True, "_run": {"workdir": str(wd)}}
    assert fc_leaf_shape({"brep": str(wd / "leaf_000.brep")}, res).Volume() == pytest.approx(6.0)
    for bad in (str(host / "secret.brep"), r"\\127.0.0.1\share\x.brep", "../host/secret.brep", None, 3):
        with pytest.raises(guards.UnsafePath):
            fc_leaf_shape({"brep": bad}, res)
    os.link(host / "secret.brep", wd / "leaf_001.brep")
    with pytest.raises(guards.UnsafePath, match="hard link"):
        fc_leaf_shape({"brep": str(wd / "leaf_001.brep")}, res)
    with pytest.raises(guards.UnsafePath, match="workdir"):
        fc_leaf_shape({"brep": str(wd / "leaf_000.brep")}, {"ok": True})
