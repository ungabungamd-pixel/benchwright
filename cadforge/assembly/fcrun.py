"""Run a FreeCAD job script in freecadcmd (HARNESS_DESIGN §3.0 Sandbox: "freecadcmd runs with the same wrapper ...
and a 180 s timeout"; §3.3.11: "freecadcmd crash: retry once with a fresh process").

The job goes through cadforge.sandbox.run_sandboxed (the shared untrusted-code seam: subprocess + temp workdir +
scrubbed env on the PC, bwrap on the box). Until that component is implemented, a local runner with the same
contract is used (fresh temp workdir, allowlisted environment, hard timeout with process-tree kill) and the result
says so (`backend`). FreeCAD's user/config directories are pointed into the workdir, so a run never touches the
owner's FreeCAD settings.

Outputs (SECURITY_TODO #5): when a run returns, no process it started is alive (the local runner kills its whole
Job object / process group after a normal exit as well as on timeout; run_sandboxed must do the same: PID namespace
or cgroup kill), and every file read from the workdir goes through cadforge.guards, which judges the OPENED file, so
even a process that survived could not swap a host file in under the copy.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from forge_interfaces import env

from cadforge import guards

SCRIPTS = Path(__file__).resolve().parent / "fcscripts"
TIMEOUT_S = 180.0
MEM_MAX_MB = 8192            # HARNESS_DESIGN §3.0 wrapper: MemoryMax=8G
CPU_QUOTA_PCT = 400          # CPUQuota=400%
STAGE_IN = ("step", "fcstd")         # job keys naming input files: copied INTO the workdir before the run
STAGE_OUT = ("out",)                 # job keys naming output files: written in the workdir, copied out after
_ALLOW = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
          "OS", "LANG", "LC_ALL", "TZ")


def _env(workdir: Path, freecadcmd: str) -> dict[str, str]:
    e = {k: os.environ[k] for k in os.environ if k.upper() in _ALLOW}
    bindir = str(Path(freecadcmd).resolve().parent)
    base_path = [bindir]
    if os.name == "nt":
        sysroot = os.environ.get("SYSTEMROOT", r"C:\Windows")
        base_path += [str(Path(sysroot) / "System32"), sysroot]
    else:
        base_path += ["/usr/bin", "/bin"]
    home = workdir / "home"
    home.mkdir(exist_ok=True)
    e.update({"PATH": os.pathsep.join(base_path), "HOME": str(home), "USERPROFILE": str(home),
              "APPDATA": str(home), "LOCALAPPDATA": str(home), "TEMP": str(workdir), "TMP": str(workdir),
              "TMPDIR": str(workdir), "FREECAD_USER_HOME": str(home), "FREECAD_QT_QPA_PLATFORM": "offscreen",
              "QT_QPA_PLATFORM": "offscreen"})
    return e


def _kill_tree(p: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, 9)
        except Exception:  # noqa: BLE001
            p.kill()


def _local_run(argv: list[str], workdir: Path, extra_env: dict[str, str], timeout: float) -> dict[str, Any]:
    """SECURITY_TODO #5: nothing the job started may still be running when run_job reads result.json and copies the
    outputs out (a leftover process could swap out/ for a junction under the copy). Windows: the child starts
    suspended inside a Job object (KILL_ON_JOB_CLOSE, no breakaway) and the job is terminated when the run ends,
    normally or on timeout; POSIX: the new session's process group is killed after a normal exit too."""
    e = _env(workdir, argv[0])
    e.update(extra_env)
    t0 = time.monotonic()
    kw: dict[str, Any] = {"cwd": str(workdir), "env": e, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    job = None
    if os.name != "nt":
        kw["start_new_session"] = True
    else:
        from cadforge.loop.sandbox_compat import _WinJob
        try:
            job = _WinJob()
            kw["creationflags"] = _WinJob.CREATE_SUSPENDED
        except OSError:
            job = None                     # no Job API: the tree is still taskkill-ed after the run (below)
    p = subprocess.Popen(argv, **kw)
    if job is not None:
        try:
            job.adopt(p)
        except OSError:
            _kill_tree(p)                  # never leave a suspended or unconfined child behind
            p.communicate()
            job.close()
            raise
    try:
        try:
            out, err = p.communicate(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            if job is not None:
                job.close()                # first, so a grandchild holding the pipes cannot keep communicate waiting
            _kill_tree(p)
            out, err = p.communicate()
            timed_out = True
    finally:
        if job is not None:
            job.close()                    # every process the job started dies here, before any output is read
        else:
            _kill_tree(p)
    return {"returncode": None if timed_out else p.returncode, "timed_out": timed_out,
            "stdout": out.decode("utf-8", "replace")[-20000:], "stderr": err.decode("utf-8", "replace")[-20000:],
            "wall_s": round(time.monotonic() - t0, 3), "backend": "local-subprocess",
            "enforced": ["timeout", "tempdir", "env_scrub"]}


def _sandbox_run(argv: list[str], workdir: Path, extra_env: dict[str, str], timeout: float) -> dict[str, Any] | None:
    """The shared seam. Returns None if cadforge.sandbox is not implemented yet."""
    try:
        from cadforge.sandbox import run_sandboxed
        from forge_interfaces.sandbox import SandboxSpec
        e = _env(workdir, argv[0])
        e.update(extra_env)
        # HARNESS_DESIGN §3.0: freecadcmd runs with the same wrapper as untrusted code (MemoryMax=8G,
        # CPUQuota=400%): the SandboxSpec defaults, never switched off here
        r = run_sandboxed(SandboxSpec(argv=argv, timeout_s=timeout, workdir=str(workdir), env=e,
                                      mem_max_mb=MEM_MAX_MB, cpu_quota_pct=CPU_QUOTA_PCT))
    except NotImplementedError:
        return None
    return {"returncode": r.returncode, "timed_out": r.timed_out, "stdout": r.stdout, "stderr": r.stderr,
            "wall_s": r.wall_s, "backend": r.backend, "enforced": list(r.enforced)}


def stage_job(job: dict[str, Any], workdir: Path) -> tuple[dict[str, Any], list[tuple[Path, Path]]]:
    """The job as the sandboxed process sees it: every path is INSIDE the workdir (a bwrap layout that binds only
    the workdir must still find its files). Input files (STAGE_IN keys) are copied in; outputs (STAGE_OUT keys)
    are written in the workdir and copied to the caller's path after a successful run, only if each is a plain
    regular file inside the workdir (guards.copy_out_regular_file, SECURITY_TODO #5). Returns (job, outputs)."""
    j = dict(job)
    j["workdir"] = str(workdir)
    j["result"] = str(workdir / "result.json")
    (workdir / "in").mkdir(exist_ok=True)
    (workdir / "out").mkdir(exist_ok=True)
    outputs: list[tuple[Path, Path]] = []
    for k in STAGE_IN:
        if j.get(k):
            src = Path(j[k])
            dst = workdir / "in" / src.name
            shutil.copyfile(src, dst)
            j[k] = str(dst)
    for k in STAGE_OUT:
        if j.get(k):
            dest = Path(j[k])
            staged = workdir / "out" / dest.name
            j[k] = str(staged)
            outputs.append((staged, dest))
    return j, outputs


def freecadcmd_path() -> str:
    p = env.freecadcmd()
    if not p or not Path(p).exists():
        raise FileNotFoundError("freecadcmd not found (set FREECADCMD)")
    return p


def run_job(job: dict[str, Any], *, timeout: float = TIMEOUT_S, retries: int = 1,
            freecadcmd: str | None = None, keep: bool = False) -> dict[str, Any]:
    """Run fc_build.py with `job` (mode import|build|check). Returns the script's result dict plus a `_run` record.
    A crash / missing result is retried once with a fresh process (§3.3.11)."""
    exe = freecadcmd or freecadcmd_path()
    attempts = []
    for attempt in range(retries + 1):
        workdir = Path(tempfile.mkdtemp(prefix="cadforge_fc_"))
        try:
            script = workdir / "fc_build.py"
            shutil.copyfile(SCRIPTS / "fc_build.py", script)
            j, outputs = stage_job(job, workdir)
            (workdir / "job.json").write_text(json.dumps(j), encoding="utf-8")
            extra = {"FC_JOB": str(workdir / "job.json")}
            run = _sandbox_run([exe, str(script)], workdir, extra, timeout) or _local_run(
                [exe, str(script)], workdir, extra, timeout)
            res_path = workdir / "result.json"
            result: dict[str, Any] = {}
            run["attempt"] = attempt + 1
            attempts.append({k: run[k] for k in ("returncode", "timed_out", "wall_s", "backend", "attempt")})
            try:
                # SECURITY_TODO #5: everything in the workdir was written by the sandboxed process. Never follow
                # a symlink / junction / hard link it planted: result.json is read and each output COPIED out
                # only if it is a plain regular file inside the workdir (cadforge.guards), never moved.
                if os.path.lexists(res_path):
                    result = json.loads(guards.read_regular_file(res_path, workdir).decode("utf-8"))
                if result and not run["timed_out"]:
                    for staged, dest in outputs:
                        if os.path.lexists(staged):
                            guards.copy_out_regular_file(staged, dest, workdir)
            except guards.UnsafePath as e:
                return {"ok": False, "error": f"sandbox output refused: {e}", "unsafe_output": True,
                        "_run": {"attempts": attempts}}
            if result and not run["timed_out"]:
                result["_run"] = {**{k: run[k] for k in ("returncode", "wall_s", "backend", "enforced")},
                                  "attempts": attempts, "workdir": str(workdir) if keep else None,
                                  "stdout_tail": run["stdout"][-2000:]}
                if job.get("mode") == "import":
                    # BREP leaves live in the workdir; the caller loads them before cleanup
                    result["_run"]["workdir"] = str(workdir)
                    keep = True
                return result
        finally:
            if not keep:
                shutil.rmtree(workdir, ignore_errors=True)
    return {"ok": False, "error": "freecadcmd produced no result (crash or timeout) after "
                                  f"{len(attempts)} attempt(s)", "_run": {"attempts": attempts}}


def cleanup(result: dict[str, Any]) -> None:
    wd = (result.get("_run") or {}).get("workdir")
    if wd:
        shutil.rmtree(wd, ignore_errors=True)


def python_exe() -> str:
    return sys.executable
