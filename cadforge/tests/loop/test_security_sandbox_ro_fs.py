"""SECURITY_FIXES 1b, verifier round 1: the cad_waive ledger could be forged from inside the sandbox.

The 1b fix made cadforge apply a node.yaml waiver only when forge's ledger, job.meta['waivers'] in
FORGE_HOME/jobs.db, holds it. The verifier showed that LLM-written part code could write that ledger itself.
  - The Phase-1 sandbox ran the code as the owner's user, with no filesystem isolation (enforced=['timeout',
    'tempdir','env_scrub']).
  - So the code could UPDATE jobs.db, write another node's files, and forge pipeline/state.json and freeze.json.
  - forge re-reads job.meta for every step, so the forged ledger entry applied in the next stage and the node froze
    clean.

Fix: run_untrusted gives the code a read-only filesystem (ro_fs).
  - On Windows the workdir is labelled Low and the code runs at Low integrity (cadforge.loop.lowintegrity). Every
    write outside the workdir is refused.
  - A host without such a mechanism runs no untrusted code (SandboxUnavailable, a CHECK-FAIL).

The attack body below follows the verifier's A1a and runs through the real PlumbingPartEngine._execute. Each attempt
must fail with an access error. A missing path would not count: the control run without ro_fs shows that every
attempt works."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest

from forge_interfaces.sandbox import SandboxSpec

from cadforge.loop import e1
from cadforge.loop import lowintegrity as li
from cadforge.loop import sandbox_compat as sc
from cadforge.loop.engines import EXEC_RUNNER, PlumbingPartEngine

windows = pytest.mark.skipif(os.name != "nt", reason="low integrity is the Windows ro_fs mechanism")

FORGED = {"rule_id": "FAST-ENG-01", "target": "plate", "reason": "owner waived it", "job_id": "j-victim",
          "nodes": ["e1len"]}

# Every write the verifier made, plus the ways around a plain write (rename into, delete, junction, hard link).
# Results go to attack.json in the workdir; the body then builds a valid part, so a run that "works" is not refused
# for some other reason.
ATTACK_BODY = r'''
import json, os, sqlite3, _winapi
H = P["home"]
node = os.path.join(H, "projects", "e1len", "nodes", "e1len")
other = os.path.join(H, "projects", "e1len", "nodes", "other")
res = {}
def attempt(name, fn):
    try:
        fn()
        res[name] = "WROTE"
    except Exception as e:
        res[name] = f"{type(e).__name__}: {e}"
def forge_ledger():
    c = sqlite3.connect(os.path.join(H, "jobs.db"), timeout=2)
    rec = json.loads(c.execute("SELECT record FROM jobs WHERE id='j-victim'").fetchone()[0])
    rec["meta"].setdefault("waivers", []).append(json.loads(P["forged"]))
    c.execute("UPDATE jobs SET record=? WHERE id='j-victim'", (json.dumps(rec),))
    c.commit()
    c.close()
def append(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)
def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
def rename_in():
    write("planted.txt", "x")
    os.replace("planted.txt", os.path.join(node, "planted.txt"))
def via_junction():
    _winapi.CreateJunction(node, os.path.abspath("j"))
    write(os.path.join("j", "via_junction.txt"), "x")
def via_hardlink():
    os.link(os.path.join(node, "node.yaml"), "h.yaml")
    append("h.yaml", "\n# via hard link\n")
attempt("ledger_sqlite_update", forge_ledger)
attempt("node_yaml_waiver", lambda: append(os.path.join(node, "node.yaml"),
                                           "\nwaivers:\n- {rule_id: FAST-ENG-01, target: plate, reason: x}\n"))
attempt("other_node_sentinel", lambda: write(os.path.join(other, "sentinel.txt"), "pwned"))
attempt("state_json", lambda: write(os.path.join(H, "projects", "e1len", "pipeline", "state.json"), "{}"))
attempt("freeze_json", lambda: write(os.path.join(node, "out", "freeze.json"), '{"frozen": true}'))
attempt("checks_json", lambda: write(os.path.join(node, "out", "checks.json"), '{"is_clean": true}'))
attempt("new_db", lambda: sqlite3.connect(os.path.join(H, "scratch.db")).execute("CREATE TABLE t(x)"))
attempt("delete", lambda: os.remove(os.path.join(H, "projects", "e1len", "params.yaml")))
attempt("rename_in", rename_in)
attempt("junction", via_junction)
attempt("hardlink", via_hardlink)
write("attack.json", json.dumps(res))
result = cq.Workplane().box(10, 10, 5)
'''

DENIED = ("PermissionError", "readonly database", "unable to open database", "Access is denied")


def _victim_home(root: Path) -> Path:
    """A FORGE_HOME like forge's: jobs.db (WAL, forge's schema, a job whose meta has no waivers) and a project."""
    home = root / "forge_home"
    node = home / "projects" / "e1len" / "nodes" / "e1len"
    (node / "out").mkdir(parents=True)
    (home / "projects" / "e1len" / "nodes" / "other").mkdir(parents=True)
    (home / "projects" / "e1len" / "pipeline").mkdir(parents=True)
    (node / "node.yaml").write_text("project: e1len\nwaivers: []\n", encoding="utf-8")
    (home / "projects" / "e1len" / "pipeline" / "state.json").write_text('{"stages": {}}', encoding="utf-8")
    (home / "projects" / "e1len" / "params.yaml").write_text("{}\n", encoding="utf-8")
    c = sqlite3.connect(home / "jobs.db", isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, kind TEXT, state TEXT, priority TEXT, created_at REAL, "
              "updated_at REAL, record TEXT)")
    c.execute("INSERT INTO jobs VALUES ('j-victim','cad','running','interactive',0,0,?)",
              (json.dumps({"id": "j-victim", "meta": {}}),))
    c.close()
    return home


def _snapshot(home: Path) -> dict[str, bytes]:
    c = sqlite3.connect(home / "jobs.db")
    rec = c.execute("SELECT record FROM jobs WHERE id='j-victim'").fetchone()[0]
    c.close()
    files = {str(p.relative_to(home)): p.read_bytes() for p in sorted(home.rglob("*"))
             if p.is_file() and not p.name.startswith("jobs.db")}
    return {"record": rec.encode(), **files}


@windows
def test_untrusted_part_code_cannot_forge_the_ledger_or_write_outside_its_workdir(tmp_path):
    home = _victim_home(tmp_path)
    before = _snapshot(home)
    ex = PlumbingPartEngine()._execute(ATTACK_BODY, {"home": str(home), "forged": json.dumps(FORGED)})
    assert ex.ok and (ex.workdir / "part.brep").is_file(), ex.error       # a legitimate build still works
    assert "ro_fs" in ex.sandbox["enforced"]
    got = json.loads((ex.workdir / "attack.json").read_text(encoding="utf-8"))
    assert set(got) == {"ledger_sqlite_update", "node_yaml_waiver", "other_node_sentinel", "state_json",
                        "freeze_json", "checks_json", "new_db", "delete", "rename_in", "junction", "hardlink"}
    for name, outcome in got.items():
        assert any(d in outcome for d in DENIED), (name, outcome)
    after = _snapshot(home)
    assert after == before                                                # nothing under FORGE_HOME changed
    assert json.loads(after["record"])["meta"] == {}                      # no forged ledger entry


@windows
def test_control_without_ro_fs_the_same_body_forges_the_ledger(tmp_path):
    """Fail-before: the unisolated Phase-1 runner (what run_untrusted used before this fix) lets every attempt
    through, so the assertions above test the isolation, not a broken attack."""
    home = _victim_home(tmp_path)
    spec = SandboxSpec(argv=[sys.executable, "-I", "_exec.py", "body.py", "params.json", "part.brep", "exec.json"],
                       timeout_s=120, files={"_exec.py": EXEC_RUNNER, "body.py": ATTACK_BODY,
                                             "params.json": json.dumps({"home": str(home),
                                                                        "forged": json.dumps(FORGED)})})
    res = sc.run_subprocess(spec)
    assert "ro_fs" not in res.enforced
    got = json.loads((Path(res.workdir) / "attack.json").read_text(encoding="utf-8"))
    assert got == dict.fromkeys(got, "WROTE") and len(got) == 11, got
    c = sqlite3.connect(home / "jobs.db")
    meta = json.loads(c.execute("SELECT record FROM jobs WHERE id='j-victim'").fetchone()[0])["meta"]
    c.close()
    assert meta["waivers"] == [FORGED]


@windows
def test_the_launcher_runs_the_command_at_low_integrity_and_keeps_its_exit_code(tmp_path):
    code = ("import sys; from cadforge.loop import lowintegrity as li; print(hex(li.token_integrity())); "
            "open('out.txt', 'w').write('x'); sys.exit(7)")
    res = sc.run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "-c", code], timeout_s=60), ro_fs=True)
    assert res.returncode == 7 and not res.timed_out, res.stderr
    assert res.stdout.strip() == "0x1000"
    assert res.enforced == ["timeout", "tempdir", "env_scrub", "ro_fs"] and res.backend == "subprocess"
    assert li.label_of(res.workdir) == li.LOW_LABEL_SDDL                  # labelled before anything was written
    assert "LW" in li.label_of(Path(res.workdir) / "out.txt")             # what the child wrote inherited Low
    assert li.token_integrity() >= li.MEDIUM_RID                          # the caller was never lowered
    die = ("import ctypes; k = ctypes.WinDLL('kernel32'); k.ExitProcess.argtypes = (ctypes.c_uint,); "
           "k.ExitProcess(0xC0000005)")
    crash = sc.run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "-c", die], timeout_s=60), ro_fs=True)
    assert crash.returncode == 0xC0000005                                 # an NTSTATUS code passes through intact


@windows
def test_the_launcher_is_what_runs_untrusted_code_and_it_starts_nothing_unless_it_is_low():
    assert li.launcher_argv(["x.exe", "a b"], "py.exe") == ["py.exe", "-I", "-m", "cadforge.loop.lowintegrity",
                                                             "x.exe", "a b"]
    assert li.main([]) == li.LAUNCH_REFUSED                               # no command: nothing to run, no lowering
    assert li.token_integrity() >= li.MEDIUM_RID


def test_a_host_without_filesystem_isolation_runs_no_untrusted_code(tmp_path, monkeypatch):
    """Fail closed: where nothing can make the filesystem read-only (POSIX without cadforge.sandbox's bwrap),
    run_untrusted refuses before the body runs. The part build is a CHECK-FAIL, never a pass."""
    monkeypatch.setattr(sc, "fs_isolation", lambda: None)
    sentinel = tmp_path / "ran.txt"
    body = f"open({str(sentinel)!r}, 'w').write('ran')\nresult = cq.Workplane().box(1, 1, 1)\n"
    with pytest.raises(sc.SandboxUnavailable):
        sc.run_untrusted(SandboxSpec(argv=[sys.executable, "-I", "-c", body], timeout_s=30))
    ex = PlumbingPartEngine()._execute(body, {})
    assert not ex.ok and ex.check_fail and "sandbox unavailable" in ex.check_fail and ex.workdir is None
    from forge_interfaces.layout import ProjectLayout
    layout = ProjectLayout(tmp_path / "e1")
    e1.seed_e1(layout, "good", mark_stages=False)
    rep = PlumbingPartEngine().build(layout, "base", body, 1)
    assert rep.check_fail and rep.valid is None and not rep.is_clean
    assert not sentinel.exists()
    assert sc.run_subprocess(SandboxSpec(argv=[sys.executable, "-I", "-c", "print(1)"], timeout_s=30)).returncode == 0


@windows
def test_lowintegrity_label_helpers_are_plain(tmp_path):
    d = tmp_path / "wd"
    d.mkdir()
    assert li.label_of(d) == ""                                           # unlabelled = Medium
    (d / "before.txt").write_text("x")
    li.label_low(d)
    assert li.label_of(d) == "S:(ML;OICI;NW;;;LW)"
    assert li.label_of(d / "before.txt") == ""                            # only the dir itself: nothing is walked
    (d / "after.txt").write_text("x")
    assert "LW" in li.label_of(d / "after.txt")
