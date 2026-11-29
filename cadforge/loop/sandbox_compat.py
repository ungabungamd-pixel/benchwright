"""Run untrusted (LLM-written) code through the forge_interfaces.sandbox contract.

Uses cadforge.sandbox.run_sandboxed when the core implements it (build step P1, bwrap on the box). Until then this
module's Phase-1 subprocess backend is used - same SandboxSpec in, same SandboxResult out (the seam):
fresh temp workdir, scrubbed environment (allowlist; HOME/USERPROFILE/TEMP point INTO the workdir), argv list (no
shell), and the timeout covers the WHOLE process tree:
  Windows  the child is created suspended, put in a Job object (KILL_ON_JOB_CLOSE, an active-process cap, no
           breakaway, die on unhandled exception = no WER dialog) and resumed; when the run ends - normally or on
           timeout - the job is terminated and closed, so a grandchild the script started (even DETACHED_PROCESS)
           cannot outlive the build. If the Job API is unavailable the run falls back to a process-group taskkill on
           timeout and says so in stderr.
  POSIX    a new session; the process group is killed on timeout AND after a normal exit (bwrap --unshare-pid on
           the box is the real containment: a setsid grandchild escapes a process group).
It reports enforced=['timeout','tempdir','env_scrub'] (plus 'ro_fs' for untrusted code, below): no network
isolation, no memory cap.

Untrusted code (run_untrusted, i.e. LLM-written part bodies) also gets a read-only filesystem, ro_fs (SECURITY_FIXES
1b). Without it, the code can write FORGE_HOME/jobs.db, where forge keeps the cad_waive ledger that cadforge trusts.
  Windows  the workdir is labelled Low and the code runs at Low integrity (cadforge.loop.lowintegrity). It can write
           in its workdir and other Low-labelled places (AppData/LocalLow), never in FORGE_HOME, the repo or the
           venv. It can still read, and it still has the network.
  POSIX    bubblewrap (bwrap) when it is installed and user namespaces work: the whole filesystem is bound
           read-only, the workdir read-write, /tmp is a fresh tmpfs, and the code gets its own PID and network
           namespaces (no network). Without bwrap, run_untrusted refuses (SandboxUnavailable, a CHECK-FAIL) instead
           of running the code unconfined."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from forge_interfaces.sandbox import SandboxResult, SandboxSpec

from cadforge.loop import lowintegrity


class SandboxUnavailable(RuntimeError):
    """The host cannot give untrusted code the isolation it needs (a read-only filesystem), so nothing was run."""


_BWRAP_OK: bool | None = None


def _bwrap() -> str | None:
    """bwrap's path if it can actually start a read-only sandbox on this host (probed once)."""
    global _BWRAP_OK
    import shutil
    exe = shutil.which("bwrap")
    if not exe or os.name == "nt":
        return None
    if _BWRAP_OK is None:
        try:
            r = subprocess.run([exe, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-pid",
                                "--unshare-net", "--die-with-parent", "true"], capture_output=True, timeout=10)
            _BWRAP_OK = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _BWRAP_OK = False
    return exe if _BWRAP_OK else None


def bwrap_argv(argv: list[str], workdir: str) -> list[str]:
    exe = _bwrap()
    assert exe, "bwrap unavailable"
    return [exe, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
            "--bind", workdir, workdir, "--chdir", workdir, "--unshare-pid", "--unshare-net",
            "--die-with-parent", "--new-session", "--", *argv]


def fs_isolation() -> str | None:
    """The mechanism that makes the filesystem read-only to untrusted code here, or None if there is none."""
    if lowintegrity.supported():
        return "low_integrity"
    return "bwrap" if _bwrap() else None


_WIN_KEEP = ("SYSTEMROOT", "WINDIR", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS")
_POSIX_KEEP = ("LANG", "LC_ALL", "TZ")
ACTIVE_PROCESS_LIMIT = 32          # Windows job: processes alive at once (fork-bomb cap; a body needs 1)


def scrubbed_env(workdir: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    env: dict[str, str] = {}
    if os.name == "nt":
        for k in _WIN_KEEP:
            if k in os.environ:
                env[k] = os.environ[k]
        sysroot = os.environ.get("SYSTEMROOT", r"C:\Windows")
        env["PATH"] = os.path.join(sysroot, "System32")
        env["USERPROFILE"] = workdir
    else:
        for k in _POSIX_KEEP:
            if k in os.environ:
                env[k] = os.environ[k]
        env["PATH"] = "/usr/bin:/bin"
    tmp = os.path.join(workdir, "tmp")
    os.makedirs(tmp, exist_ok=True)
    env.update({"HOME": workdir, "TEMP": tmp, "TMP": tmp, "TMPDIR": tmp, "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg"})
    env.update(extra or {})
    return env


# --------------------------------------------------------------------------------------------- Windows job object
class _WinJob:
    """A Job object holding one child and every process it starts. close() terminates them all."""
    CREATE_SUSPENDED = 0x00000004
    JobObjectExtendedLimitInformation = 9
    LIMIT_ACTIVE_PROCESS = 0x00000008
    LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
    LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

    def __init__(self, active_limit: int = ACTIVE_PROCESS_LIMIT):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt = ctypes, wintypes
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k32.CreateJobObjectW.restype = wintypes.HANDLE
        self.k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        self.k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        self.k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        self.k32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        self.k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.handle = self.k32.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                                                       "OtherOperationCount", "ReadTransferCount",
                                                       "WriteTransferCount", "OtherTransferCount")]

        class EXTENDED(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = EXTENDED()
        info.BasicLimitInformation.LimitFlags = (self.LIMIT_KILL_ON_JOB_CLOSE | self.LIMIT_ACTIVE_PROCESS
                                                 | self.LIMIT_DIE_ON_UNHANDLED_EXCEPTION)
        info.BasicLimitInformation.ActiveProcessLimit = int(active_limit)
        if not self.k32.SetInformationJobObject(self.handle, self.JobObjectExtendedLimitInformation,
                                                ctypes.byref(info), ctypes.sizeof(info)):
            err = ctypes.get_last_error()
            self.k32.CloseHandle(self.handle)
            raise OSError(err, "SetInformationJobObject failed")

    def adopt(self, p: subprocess.Popen) -> None:
        """Assign the (suspended) child, then resume it: it can start nothing before it is inside the job."""
        h = self.wt.HANDLE(int(p._handle))          # noqa: SLF001 - Popen keeps the process handle here on Windows
        if not self.k32.AssignProcessToJobObject(self.handle, h):
            raise OSError(self.ct.get_last_error(), "AssignProcessToJobObject failed")
        ntdll = self.ct.WinDLL("ntdll")
        ntdll.NtResumeProcess.argtypes = (self.wt.HANDLE,)
        if ntdll.NtResumeProcess(h) != 0:
            raise OSError("NtResumeProcess failed")

    def close(self) -> None:
        if self.handle:
            self.k32.TerminateJobObject(self.handle, 1)
            self.k32.CloseHandle(self.handle)
            self.handle = None


def _kill_tree(p: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        import signal
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    try:
        p.kill()
    except OSError:
        pass


def run_subprocess(spec: SandboxSpec, *, ro_fs: bool = False) -> SandboxResult:
    """ro_fs=True (untrusted code): the filesystem is read-only to the child except its workdir, or nothing runs
    (SandboxUnavailable)."""
    isolation = fs_isolation() if ro_fs else None
    if ro_fs and isolation is None:
        raise SandboxUnavailable("this host has no read-only filesystem for untrusted code (Windows low integrity, "
                                 "or cadforge.sandbox's bwrap backend on the box); nothing was run")
    for rel in spec.files:
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError(f"sandbox file path escapes the workdir: {rel}")
    workdir = spec.workdir or tempfile.mkdtemp(prefix="cf_sbx_")
    Path(workdir).mkdir(parents=True, exist_ok=True)
    if isolation == "low_integrity":
        try:
            lowintegrity.label_low(workdir)      # before any file is written: what is created in it inherits Low
        except OSError as e:
            raise SandboxUnavailable(f"could not label the sandbox workdir Low ({e}); nothing was run") from None
    for rel, text in spec.files.items():
        p = Path(workdir) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    env = scrubbed_env(workdir, spec.env)
    kw: dict = {}
    job: _WinJob | None = None
    notes: list[str] = []
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            job = _WinJob()
            kw["creationflags"] |= _WinJob.CREATE_SUSPENDED
        except OSError as e:
            notes.append(f"[sandbox] Windows job object unavailable ({e}): descendants are only killed on timeout")
    else:
        kw["start_new_session"] = True
    if isolation == "low_integrity":
        argv = lowintegrity.launcher_argv(spec.argv, python())
    elif isolation == "bwrap":
        workdir = str(Path(workdir).resolve())
        argv = bwrap_argv(list(spec.argv), workdir)
    else:
        argv = spec.argv
    t0 = time.monotonic()
    p = subprocess.Popen(argv, cwd=workdir, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, **kw)
    if job is not None:
        try:
            job.adopt(p)
        except OSError:
            _kill_tree(p)            # never leave a suspended or unconfined child behind
            p.communicate()
            job.close()
            raise
    timed_out = False
    try:
        try:
            out, err = p.communicate(timeout=spec.timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            if job is not None:
                job.close()
            _kill_tree(p)
            try:
                out, err = p.communicate(timeout=max(spec.kill_grace_s, 1))
            except subprocess.TimeoutExpired:
                out, err = b"", b""
    finally:
        if job is not None:
            job.close()              # whatever the script started dies with the run
        elif os.name != "nt":
            import signal
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    lim = spec.capture_limit
    dec = lambda b: (b or b"").decode("utf-8", "replace")[-lim:]   # noqa: E731
    stderr = dec(err) + ("\n" + "\n".join(notes) if notes else "")
    return SandboxResult(returncode=None if timed_out else p.returncode, timed_out=timed_out, stdout=dec(out),
                         stderr=stderr[-lim:], wall_s=round(time.monotonic() - t0, 3), workdir=workdir,
                         backend="subprocess",
                         enforced=["timeout", "tempdir", "env_scrub", *(["ro_fs"] if isolation else []),
                                   *(["no_network"] if isolation == "bwrap" else [])])


def run_untrusted(spec: SandboxSpec) -> SandboxResult:
    """LLM-written code. cadforge.sandbox when the core implements it (bwrap on the box: it must not bind FORGE_HOME),
    else run_subprocess with ro_fs, which raises SandboxUnavailable rather than run the code unconfined."""
    try:
        from cadforge.sandbox import run_sandboxed
        return run_sandboxed(spec)
    except NotImplementedError:
        return run_subprocess(spec, ro_fs=True)


def python() -> str:
    """The interpreter for sandboxed CadQuery runs (this venv; on the box the core passes /venv/bin/python)."""
    return sys.executable
