"""Regression tests for the SECURITY_TODO.md #5 re-flag: the guard on fcrun output staging could be raced.

guards.copy_out_regular_file lstat-ed the staged path (which follows the intermediate out/ directory), resolved it
for the containment check AFTER the lstat, and then opened it by path (following out/ again). If out/ is a junction
to a host dir at lstat time, a real dir at resolve time and the junction again at open time, lstat and fstat both
see the HOST file, the (dev, ino) and nlink checks pass, and the host file is copied out. The attacker did it
deterministically and with a real cross-process racer (2 wins / 30 s). Precondition: a sandbox process still alive at
copy-out time (fcrun's local runner only killed the tree on timeout).

Now: the path is checked lexically and every directory below the workdir is lstat-ed (a link there is refused, never
followed); the decision is taken on the OPENED file (its real path from the handle must be inside the workdir); and
the local runner kills the whole Job object / process group after a normal exit too, before anything is copied out.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from cadforge import guards
from cadforge.assembly import fcrun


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


@pytest.fixture
def box(tmp_path):
    """wd/out (the staging dir), a host dir with a secret of the same name, a parked link wd/out_j -> host."""
    wd = tmp_path / "wd"
    (wd / "out").mkdir(parents=True)
    host = tmp_path / "host"
    host.mkdir()
    secret = host / "assembly.FCStd"
    secret.write_bytes(b"HOST SECRET")
    _dir_link(host, wd / "out_j")
    return {"wd": wd, "host": host, "secret": secret, "junc": wd / "out_j", "park": wd / "out_real",
            "staged": wd / "out" / "assembly.FCStd", "dest": tmp_path / "proj" / "out" / "assembly.FCStd"}


def _to_junction(b) -> None:           # out/ -> the host dir (the real out/ parked aside)
    os.rename(b["wd"] / "out", b["park"])
    os.rename(b["junc"], b["wd"] / "out")


def _to_real(b) -> None:               # out/ -> the real (empty) staging dir again
    os.rename(b["wd"] / "out", b["junc"])
    os.rename(b["park"], b["wd"] / "out")


def _safe(b) -> bool:
    return (not b["dest"].exists() or b["dest"].read_bytes() != b"HOST SECRET") and \
        b["secret"].read_bytes() == b"HOST SECRET"


def test_the_reported_interleaving_is_refused(box, monkeypatch):
    """The attacker's deterministic proof (a5_staging.py part A): out/ is the junction at lstat time, a real dir
    while the containment check resolves the path, and the junction again for the open."""
    _to_junction(box)
    real_is_inside = guards.is_inside

    def racing_is_inside(path, base):
        _to_real(box)
        try:
            return real_is_inside(path, base)
        finally:
            _to_junction(box)
    monkeypatch.setattr(guards, "is_inside", racing_is_inside)
    with pytest.raises(guards.UnsafePath):
        guards.copy_out_regular_file(box["staged"], box["dest"], box["wd"])
    with pytest.raises(guards.UnsafePath):
        guards.read_regular_file(box["staged"], box["wd"])
    assert not box["dest"].exists() and _safe(box)


def test_the_opened_file_is_judged_even_if_every_path_check_was_won(box, monkeypatch):
    """However the path-level checks were raced, the open went through the junction to the host file: lstat and
    fstat agree (same file, one link), so only the handle's real path can tell. That decides."""
    _to_junction(box)
    monkeypatch.setattr(guards, "_plain_file_stat", lambda path, root: os.stat(path))   # every pre-check "won"
    # Windows: the open goes through the junction and the handle's real path decides. POSIX: the open itself
    # refuses to follow the directory link (O_NOFOLLOW on every component), so it is refused one step earlier.
    refused = "opened file .* outside the sandbox|cannot be opened as a plain file"
    with pytest.raises(guards.UnsafePath, match=refused):
        guards.copy_out_regular_file(box["staged"], box["dest"], box["wd"])
    with pytest.raises(guards.UnsafePath, match=refused):
        guards.read_regular_file(box["staged"], box["wd"])
    assert not box["dest"].exists() and _safe(box)


def test_a_link_on_the_way_is_refused_before_it_is_followed(box):
    _to_junction(box)
    with pytest.raises(guards.UnsafePath, match="on the way is a link"):
        guards.copy_out_regular_file(box["staged"], box["dest"], box["wd"])
    assert _safe(box)


def test_a_real_cross_process_racer_never_wins(box):
    """a5_race_proc.py, shortened: a separate process flips out/ between the real dir and the junction as fast as it
    can (what a sandbox process left running could do) while outputs are copied out. Before the fix it copied the
    host file out 2 times in 30 s; now it must never win, and every refusal is an UnsafePath."""
    stop = box["wd"].parent / "STOP"
    racer = ("import os, sys\nfrom pathlib import Path\nwd = Path(sys.argv[1])\n"
             "j, park, stop = wd / 'out_j', wd / 'out_real', wd.parent / 'STOP'\n"
             "while not stop.exists():\n"
             "    try:\n"
             "        os.rename(wd / 'out', park); os.rename(j, wd / 'out')\n"
             "        os.rename(wd / 'out', j); os.rename(park, wd / 'out')\n"
             "    except OSError:\n"
             "        pass\n")
    p = subprocess.Popen([sys.executable, "-I", "-c", racer, str(box["wd"])])
    wins = tries = 0
    try:
        t0 = time.monotonic()
        while time.monotonic() - t0 < 4.0:
            tries += 1
            try:
                guards.copy_out_regular_file(box["staged"], box["dest"], box["wd"])
                if box["dest"].read_bytes() == b"HOST SECRET":
                    wins += 1
                box["dest"].unlink()
            except guards.UnsafePath:
                pass
    finally:
        stop.write_text("x")
        p.wait(timeout=30)
    assert tries > 1000 and wins == 0
    assert box["secret"].read_bytes() == b"HOST SECRET"


_WIN_ONLY = pytest.mark.skipif(os.name != "nt", reason="a backslash path is a plain file name on POSIX")


@pytest.mark.parametrize("bad", [pytest.param(r"\\127.0.0.1\share\x.brep", marks=_WIN_ONLY),
                                 "//127.0.0.1/share/x.brep",
                                 pytest.param(r"\\?\C:\x.brep", marks=_WIN_ONLY),
                                 pytest.param(r"\\.\C:\x.brep", marks=_WIN_ONLY),
                                 "../escape.brep", "out/../../escape.brep"])
def test_paths_outside_the_workdir_are_refused_without_touching_the_filesystem(tmp_path, monkeypatch, bad):
    """A UNC path named by sandbox output must not even be stat-ed (on Windows that alone makes the host
    authenticate over SMB): the containment check is lexical and comes first."""
    wd = tmp_path / "wd"
    wd.mkdir()
    touched = []
    for fn in ("lstat", "stat", "open"):
        real = getattr(os, fn)

        def spy(p, *a, _real=real, **k):
            s = str(p) if isinstance(p, (str, os.PathLike)) else ""
            if s.startswith(("\\\\", "//")) or "escape" in s:
                touched.append(s)
            return _real(p, *a, **k)
        monkeypatch.setattr(os, fn, spy)
    rooted = bad.startswith(("\\", "/"))
    assert not guards.lexically_inside(bad if rooted else wd / bad, wd)
    with pytest.raises(guards.UnsafePath, match="outside the sandbox"):
        guards.sandbox_file(bad, wd)
    with pytest.raises(guards.UnsafePath, match="outside the sandbox"):
        guards.read_regular_file(bad if rooted else wd / bad, wd)
    monkeypatch.undo()
    assert touched == []


def test_lexically_inside_keeps_real_children(tmp_path):
    wd = tmp_path / "wd"
    assert guards.lexically_inside(wd / "out" / "a.FCStd", wd)
    assert guards.lexically_inside(str(wd / "out" / "x" / ".." / "a.FCStd"), wd)
    assert not guards.lexically_inside(tmp_path / "wd2" / "a", wd)          # a sibling with the same prefix
    assert guards.sandbox_file(str(wd / "leaf_0.brep"), wd) == wd / "leaf_0.brep"
    assert guards.sandbox_file("leaf_0.brep", wd) == wd / "leaf_0.brep"


# ------------------------------------------------------------------------------------------- the precondition
def _grandchild_body(marker: Path) -> str:
    """A job that starts a detached grandchild (it would outlive a plain parent kill) and exits normally."""
    child = ("import time, sys\n"
             "for i in range(60):\n"
             f"    open({str(marker)!r}, 'w').write(str(i)); time.sleep(0.25)\n")
    flags = "0x00000008 | 0x00000200" if os.name == "nt" else "0"       # DETACHED_PROCESS | NEW_PROCESS_GROUP
    return ("import subprocess, sys, time\n"
            f"subprocess.Popen([sys.executable, '-I', '-c', {child!r}], creationflags={flags}, close_fds=True,"
            " stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            "time.sleep(1.0)\nprint('job done')\n")


def test_local_runner_kills_what_the_job_started_before_outputs_are_read(tmp_path):
    """fcrun._local_run used to kill the process tree only on timeout; after a normal exit a process the job
    started kept running while run_job copied the outputs out (the race above needs exactly that)."""
    wd = tmp_path / "wd"
    wd.mkdir()
    marker = tmp_path / "gc.txt"
    script = wd / "job.py"
    script.write_text(_grandchild_body(marker), encoding="utf-8")
    run = fcrun._local_run([sys.executable, "-I", str(script)], wd, {}, 30.0)
    assert not run["timed_out"] and run["returncode"] == 0 and "job done" in run["stdout"]
    v1 = marker.read_text() if marker.exists() else None
    time.sleep(1.5)
    v2 = marker.read_text() if marker.exists() else None
    assert v1 is not None and v1 == v2                     # it ran inside the job, then died with the run


_FAKE_FC = '''import json, os, subprocess, sys, time
from pathlib import Path
job = json.loads(Path(os.environ["FC_JOB"]).read_text())
wd = Path(job["workdir"])
Path(job["out"]).write_bytes(b"PK real output")
HOST = __HOST__
if os.name == "nt":
    import _winapi
    _winapi.CreateJunction(HOST, str(wd / "out_j"))
else:
    os.symlink(HOST, wd / "out_j", target_is_directory=True)
FLIP = __FLIP__
subprocess.Popen([sys.executable, "-I", "-c", FLIP, str(wd), __BEAT__], creationflags=__FLAGS__, close_fds=True,
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.5)
Path(job["result"]).write_text(json.dumps({"ok": True}))
'''
_FLIP = '''import os, sys, time
from pathlib import Path
wd, beat = Path(sys.argv[1]), Path(sys.argv[2])
i = 0
t0 = time.monotonic()
while time.monotonic() - t0 < 20:
    i += 1
    beat.write_text(str(i))
    try:
        os.rename(wd / "out", wd / "out_real"); os.rename(wd / "out_j", wd / "out")
        os.rename(wd / "out", wd / "out_j"); os.rename(wd / "out_real", wd / "out")
    except OSError:
        pass
'''


def test_run_job_copies_out_only_after_the_job_tree_is_dead(tmp_path, monkeypatch):
    """End to end through run_job and the local runner: the fake freecadcmd writes its output, then leaves a
    detached process that keeps flipping out/ to a junction to a host dir, and reports success. That process must
    be dead before the copy-out (its heartbeat stops when run_job returns), and the host file never reaches dest."""
    host = tmp_path / "host"
    host.mkdir()
    (host / "assembly.FCStd").write_bytes(b"HOST SECRET")
    dest = tmp_path / "proj" / "out" / "assembly.FCStd"
    flags = "0x00000008 | 0x00000200" if os.name == "nt" else "0"
    beat = tmp_path / "flipper.beat"
    (tmp_path / "fc_build.py").write_text(_FAKE_FC.replace("__HOST__", repr(str(host))).replace(
        "__FLIP__", repr(_FLIP)).replace("__FLAGS__", flags).replace("__BEAT__", repr(str(beat))), encoding="utf-8")
    monkeypatch.setattr(fcrun, "_sandbox_run", lambda *a, **k: None)          # the local runner, as on the PC
    monkeypatch.setattr(fcrun, "SCRIPTS", tmp_path)
    r = fcrun.run_job({"mode": "build", "out": str(dest)}, freecadcmd=sys.executable, retries=0)
    b1 = beat.read_text() if beat.exists() else None
    time.sleep(1.0)
    b2 = beat.read_text() if beat.exists() else None
    assert (host / "assembly.FCStd").read_bytes() == b"HOST SECRET"
    assert not dest.exists() or dest.read_bytes() == b"PK real output"
    assert r.get("ok") is True or r.get("unsafe_output"), r
    assert b1 is not None and b1 == b2                     # the flipper ran, then died with the job, before copy-out
